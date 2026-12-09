from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.core.database import bypass_rls_session
from app.core.email import send_verification_email
from app.core.security import generate_opaque_token, hash_opaque_token, hash_password
from app.models import Company, Role, SubscriptionPlan, User
from app.models.enums import RoleName
from app.schemas.common import APIResponse, PaginationMeta, ok
from app.schemas.user import UserInviteRequest, UserListItem, UserUpdateRequest
from app.services.audit import record_audit_log

router = APIRouter(prefix="/users", tags=["Users & RBAC"])


def _to_user_list_item(user: User) -> UserListItem:
    return UserListItem(
        id=user.id,
        company_id=user.company_id,
        email=user.email,
        full_name=user.full_name,
        department=user.department,
        role=user.role.name,
        is_verified=user.is_verified,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.get("", response_model=APIResponse[list[UserListItem]])
async def list_company_users(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    ctx: AuthenticatedContext = Depends(require_permissions("user:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[UserListItem]]:
    total = int(
        await db.scalar(select(func.count()).select_from(User).where(User.company_id == ctx.company.id))
        or 0
    )
    stmt = (
        select(User)
        .where(User.company_id == ctx.company.id)
        .options(selectinload(User.role))
        .order_by(User.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    users = (await db.scalars(stmt)).all()
    return ok(
        [_to_user_list_item(u) for u in users],
        meta=PaginationMeta(page=page, limit=limit, total=total),
    )


@router.post("/invite", response_model=APIResponse[UserListItem], status_code=201)
async def invite_user(
    request: Request,
    payload: UserInviteRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("user:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[UserListItem]:
    normalized_email = payload.email.lower().strip()

    # Check tenant user quota against subscription plan
    company_with_plan = await db.scalar(
        select(Company)
        .where(Company.id == ctx.company.id)
        .options(selectinload(Company.plan))
    )
    assert company_with_plan is not None
    plan: SubscriptionPlan = company_with_plan.plan
    current_count = int(
        await db.scalar(select(func.count()).select_from(User).where(User.company_id == ctx.company.id))
        or 0
    )
    if current_count >= plan.max_users:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Plan '{plan.name}' allows up to {plan.max_users} users. Upgrade to invite more.",
        )

    # Check global email uniqueness safely outside tenant RLS
    async with bypass_rls_session() as global_session:
        email_taken = await global_session.scalar(
            select(User.id).where(User.email == normalized_email)
        )
    if email_taken is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    role = await db.scalar(
        select(Role).where(Role.company_id.is_(None), Role.name == payload.role)
    )
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Role '{payload.role}' not found.",
        )

    raw_verify_token = generate_opaque_token()
    temp_password = payload.temporary_password or generate_opaque_token(16)
    new_user = User(
        company_id=ctx.company.id,
        role_id=role.id,
        email=normalized_email,
        password_hash=hash_password(temp_password),
        full_name=payload.full_name.strip(),
        department=payload.department.strip(),
        is_verified=False,
        is_active=True,
        verification_token_hash=hash_opaque_token(raw_verify_token),
    )
    db.add(new_user)
    await db.flush()
    new_user.role = role

    await record_audit_log(
        db,
        action="user.invited",
        resource_type="users",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(new_user.id),
        details={"invited_email": normalized_email, "role": payload.role},
        request=request,
    )
    await send_verification_email(normalized_email, new_user.full_name, raw_verify_token)
    return ok(_to_user_list_item(new_user))


@router.patch("/{user_id}", response_model=APIResponse[UserListItem])
async def update_user_access(
    user_id: UUID,
    request: Request,
    payload: UserUpdateRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("user:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[UserListItem]:
    target = await db.scalar(
        select(User)
        .where(User.id == user_id, User.company_id == ctx.company.id)
        .options(selectinload(User.role))
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if target.id == ctx.user.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own active account.",
        )

    if payload.role is not None and payload.role != target.role.name:
        if target.id == ctx.user.id and target.role.name == RoleName.ADMIN.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An administrator cannot demote their own role directly.",
            )
        new_role = await db.scalar(
            select(Role).where(Role.company_id.is_(None), Role.name == payload.role)
        )
        if new_role is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role.")
        target.role_id = new_role.id
        target.role = new_role

    if payload.department is not None:
        target.department = payload.department.strip()
    if payload.is_active is not None:
        target.is_active = payload.is_active

    await db.flush()
    await record_audit_log(
        db,
        action="user.updated",
        resource_type="users",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(target.id),
        details={"role": target.role.name, "is_active": target.is_active},
        request=request,
    )
    return ok(_to_user_list_item(target))


@router.delete("/{user_id}", response_model=APIResponse[dict[str, str]])
async def remove_user(
    user_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_permissions("user:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[dict[str, str]]:
    if user_id == ctx.user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot delete your own account.",
        )

    target = await db.scalar(
        select(User).where(User.id == user_id, User.company_id == ctx.company.id)
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    await record_audit_log(
        db,
        action="user.deleted",
        resource_type="users",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(target.id),
        details={"deleted_email": target.email},
        request=request,
    )
    await db.delete(target)
    return ok({"message": "User removed from company workspace."})
