from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import (
    AuthenticatedContext,
    get_current_context,
    is_token_revoked,
    revoke_token_jti,
)
from app.core.config import settings
from app.core.database import bypass_rls_session
from app.core.email import send_password_reset_email, send_verification_email
from app.core.rate_limit import limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.db.seed import seed_plans, seed_rbac
from app.models import Company, Role, RolePermission, SubscriptionPlan, User
from app.models.enums import CompanyStatus, RoleName
from app.schemas.auth import (
    AuthSessionResponse,
    CompanyBrief,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    TokenPairResponse,
    UserSummary,
    VerifyEmailRequest,
)
from app.schemas.common import APIResponse, ok
from app.services.audit import record_audit_log
from app.services.industries import INDUSTRY_TEMPLATES, slugify_company_name

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_summary(user: User, role_name: str, permissions: list[str]) -> UserSummary:
    return UserSummary(
        id=user.id,
        company_id=user.company_id,
        email=user.email,
        full_name=user.full_name,
        department=user.department,
        role=role_name,
        is_verified=user.is_verified,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        permissions=sorted(permissions),
    )


def _to_company_brief(company: Company) -> CompanyBrief:
    return CompanyBrief(
        id=company.id,
        name=company.name,
        slug=company.slug,
        industry=company.industry,
        status=company.status,
    )


@router.post("/register", response_model=APIResponse[RegisterResponse], status_code=201)
@limiter.limit("10/minute")
async def register(request: Request, payload: RegisterRequest) -> APIResponse[RegisterResponse]:
    normalized_email = payload.email.lower().strip()
    raw_verify_token = generate_opaque_token()

    async with bypass_rls_session() as session:
        existing = await session.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        starter_plan = await session.scalar(
            select(SubscriptionPlan).where(SubscriptionPlan.name == "Starter")
        )
        admin_role = await session.scalar(
            select(Role)
            .where(Role.company_id.is_(None), Role.name == RoleName.ADMIN.value)
            .options(
                selectinload(Role.permission_links).selectinload(RolePermission.permission)
            )
        )
        if starter_plan is None or admin_role is None:
            plans = await seed_plans(session)
            roles = await seed_rbac(session)
            starter_plan = plans["Starter"]
            admin_role = await session.scalar(
                select(Role)
                .where(Role.id == roles[RoleName.ADMIN.value].id)
                .options(
                    selectinload(Role.permission_links).selectinload(RolePermission.permission)
                )
            )
            assert admin_role is not None

        base_slug = slugify_company_name(payload.company_name)
        slug = base_slug
        suffix = 1
        while await session.scalar(select(Company.id).where(Company.slug == slug)) is not None:
            suffix += 1
            slug = f"{base_slug}-{suffix}"

        template = INDUSTRY_TEMPLATES[payload.industry]
        company = Company(
            name=payload.company_name.strip(),
            slug=slug,
            industry=payload.industry,
            plan_id=starter_plan.id,
            status=CompanyStatus.ONBOARDING,
            settings_json={
                "currency": "USD",
                "timezone": "UTC",
                "default_kpis": template.default_kpis,
                "recommended_ml_tasks": template.recommended_ml_tasks,
            },
        )
        session.add(company)
        await session.flush()

        user = User(
            company_id=company.id,
            role_id=admin_role.id,
            email=normalized_email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name.strip(),
            department=payload.department.strip(),
            is_verified=False,
            is_active=True,
            verification_token_hash=hash_opaque_token(raw_verify_token),
        )
        session.add(user)
        await session.flush()

        await record_audit_log(
            session,
            action="auth.register",
            resource_type="users",
            company_id=company.id,
            user_id=user.id,
            resource_id=str(user.id),
            details={"email": normalized_email, "company_slug": slug},
            request=request,
        )

        permissions = [link.permission.code for link in admin_role.permission_links]
        user_summary = _to_user_summary(user, admin_role.name, permissions)
        company_brief = _to_company_brief(company)

    email_sent = await send_verification_email(
        normalized_email, payload.full_name.strip(), raw_verify_token
    )
    return ok(
        RegisterResponse(
            user=user_summary,
            company=company_brief,
            verification_email_sent=email_sent,
            message="Workspace registered. Check your inbox (or Mailpit in dev) to verify your email.",
        )
    )


@router.post("/verify-email", response_model=APIResponse[dict[str, str]])
@limiter.limit("10/minute")
async def verify_email(request: Request, payload: VerifyEmailRequest) -> APIResponse[dict[str, str]]:
    token_hash = hash_opaque_token(payload.token)
    async with bypass_rls_session() as session:
        user = await session.scalar(
            select(User).where(User.verification_token_hash == token_hash)
        )
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or already-used email verification token.",
            )

        user.is_verified = True
        user.verification_token_hash = None
        await record_audit_log(
            session,
            action="auth.verify_email",
            resource_type="users",
            company_id=user.company_id,
            user_id=user.id,
            resource_id=str(user.id),
            request=request,
        )

    return ok({"message": "Email verified successfully."})


@router.post("/login", response_model=APIResponse[AuthSessionResponse])
@limiter.limit("15/minute")
async def login(request: Request, payload: LoginRequest) -> APIResponse[AuthSessionResponse]:
    normalized_email = payload.email.lower().strip()
    async with bypass_rls_session() as session:
        stmt = (
            select(User)
            .where(User.email == normalized_email)
            .options(
                selectinload(User.company),
                selectinload(User.role)
                .selectinload(Role.permission_links)
                .selectinload(RolePermission.permission),
            )
        )
        user = await session.scalar(stmt)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This user account is deactivated.",
            )

        if user.company.status == CompanyStatus.SUSPENDED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This company workspace is suspended.",
            )

        user.last_login_at = datetime.now(UTC)
        permissions = [link.permission.code for link in user.role.permission_links]

        access_token = create_access_token(
            subject=str(user.id),
            company_id=str(user.company_id),
            role=user.role.name,
        )
        refresh_token = create_refresh_token(
            subject=str(user.id),
            company_id=str(user.company_id),
        )

        await record_audit_log(
            session,
            action="auth.login",
            resource_type="users",
            company_id=user.company_id,
            user_id=user.id,
            resource_id=str(user.id),
            request=request,
        )

        session_resp = AuthSessionResponse(
            tokens=TokenPairResponse(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            ),
            user=_to_user_summary(user, user.role.name, permissions),
            company=_to_company_brief(user.company),
        )

    return ok(session_resp)


@router.post("/refresh", response_model=APIResponse[TokenPairResponse])
@limiter.limit("20/minute")
async def refresh_tokens(
    request: Request,
    payload: RefreshTokenRequest,
) -> APIResponse[TokenPairResponse]:
    try:
        decoded = decode_token(payload.refresh_token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    if decoded.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type for refresh.",
        )

    old_jti = decoded.get("jti")
    if await is_token_revoked(old_jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has already been used or revoked.",
        )

    try:
        user_id = UUID(str(decoded["sub"]))
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed refresh token.",
        ) from exc

    async with bypass_rls_session() as session:
        user = await session.scalar(
            select(User)
            .where(User.id == user_id)
            .options(selectinload(User.company), selectinload(User.role))
        )
        if user is None or not user.is_active or user.company.status == CompanyStatus.SUSPENDED:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account inactive or company suspended.",
            )

        await revoke_token_jti(old_jti, decoded.get("exp"))
        new_access = create_access_token(
            subject=str(user.id),
            company_id=str(user.company_id),
            role=user.role.name,
        )
        new_refresh = create_refresh_token(
            subject=str(user.id),
            company_id=str(user.company_id),
        )

        await record_audit_log(
            session,
            action="auth.token_refresh",
            resource_type="users",
            company_id=user.company_id,
            user_id=user.id,
            resource_id=str(user.id),
            request=request,
        )

    return ok(
        TokenPairResponse(
            access_token=new_access,
            refresh_token=new_refresh,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
    )


@router.post("/logout", response_model=APIResponse[dict[str, str]])
async def logout(
    request: Request,
    payload: RefreshTokenRequest | None = None,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> APIResponse[dict[str, str]]:
    await revoke_token_jti(ctx.token_jti, ctx.token_exp)
    if payload and payload.refresh_token:
        try:
            decoded_refresh = decode_token(payload.refresh_token)
            await revoke_token_jti(decoded_refresh.get("jti"), decoded_refresh.get("exp"))
        except jwt.PyJWTError:
            pass

    async with bypass_rls_session() as session:
        await record_audit_log(
            session,
            action="auth.logout",
            resource_type="users",
            company_id=ctx.company.id,
            user_id=ctx.user.id,
            resource_id=str(ctx.user.id),
            request=request,
        )
    return ok({"message": "Signed out successfully."})


@router.post("/forgot-password", response_model=APIResponse[dict[str, str]])
@limiter.limit("5/minute")
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest,
) -> APIResponse[dict[str, str]]:
    normalized_email = payload.email.lower().strip()
    raw_reset_token: str | None = None
    full_name = ""

    async with bypass_rls_session() as session:
        user = await session.scalar(select(User).where(User.email == normalized_email))
        if user is not None and user.is_active:
            raw_reset_token = generate_opaque_token()
            full_name = user.full_name
            user.reset_token_hash = hash_opaque_token(raw_reset_token)
            user.reset_token_expires_at = datetime.now(UTC) + timedelta(minutes=30)
            await record_audit_log(
                session,
                action="auth.forgot_password",
                resource_type="users",
                company_id=user.company_id,
                user_id=user.id,
                resource_id=str(user.id),
                request=request,
            )

    if raw_reset_token is not None:
        await send_password_reset_email(normalized_email, full_name, raw_reset_token)

    return ok(
        {"message": "If an account with that email exists, password reset instructions have been sent."}
    )


@router.post("/reset-password", response_model=APIResponse[dict[str, str]])
@limiter.limit("10/minute")
async def reset_password(
    request: Request,
    payload: ResetPasswordRequest,
) -> APIResponse[dict[str, str]]:
    token_hash = hash_opaque_token(payload.token)
    now = datetime.now(UTC)

    async with bypass_rls_session() as session:
        user = await session.scalar(select(User).where(User.reset_token_hash == token_hash))
        if (
            user is None
            or user.reset_token_expires_at is None
            or user.reset_token_expires_at < now
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset token.",
            )

        user.password_hash = hash_password(payload.new_password)
        user.reset_token_hash = None
        user.reset_token_expires_at = None
        await record_audit_log(
            session,
            action="auth.reset_password",
            resource_type="users",
            company_id=user.company_id,
            user_id=user.id,
            resource_id=str(user.id),
            request=request,
        )

    return ok({"message": "Password updated successfully. You may now sign in."})


@router.get("/me", response_model=APIResponse[UserSummary])
async def get_me(ctx: AuthenticatedContext = Depends(get_current_context)) -> APIResponse[UserSummary]:
    return ok(_to_user_summary(ctx.user, ctx.role_name, list(ctx.permissions)))
