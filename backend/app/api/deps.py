from __future__ import annotations

import logging
import time
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import bypass_rls_session, tenant_rls_session
from app.core.redis_client import get_redis
from app.core.security import decode_token
from app.models import Company, Role, RolePermission, User
from app.models.enums import CompanyStatus

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedContext:
    user: User
    company: Company
    role_name: str
    permissions: set[str]
    token_jti: str | None = None
    token_exp: int | None = None


async def is_token_revoked(jti: str | None) -> bool:
    if not jti:
        return False
    try:
        redis = get_redis()
        return bool(await redis.exists(f"revoked:jti:{jti}"))
    except Exception as exc:
        if settings.APP_ENV == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication revocation store unavailable.",
            ) from exc
        logger.debug("Redis revocation check skipped (%s)", type(exc).__name__)
        return False


async def revoke_token_jti(jti: str | None, exp: int | None) -> None:
    if not jti:
        return
    ttl = max(60, (exp or 0) - int(time.time())) if exp else 86400 * 7
    try:
        redis = get_redis()
        await redis.setex(f"revoked:jti:{jti}", ttl, "1")
    except Exception as exc:
        logger.debug("Redis token revocation skipped (%s)", type(exc).__name__)


async def get_current_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer authentication token.",
        )

    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
        )

    jti = payload.get("jti")
    if await is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked.",
        )

    try:
        user_id = UUID(str(payload["sub"]))
        token_company_id = UUID(str(payload["company_id"]))
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token subject.",
        ) from exc

    async with bypass_rls_session() as session:
        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(
                selectinload(User.company),
                selectinload(User.role)
                .selectinload(Role.permission_links)
                .selectinload(RolePermission.permission),
            )
        )
        user = await session.scalar(stmt)

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or inactive.",
        )

    if user.company_id != token_company_id or user.company.status == CompanyStatus.SUSPENDED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company tenant access denied or suspended.",
        )

    permissions = {link.permission.code for link in user.role.permission_links}
    return AuthenticatedContext(
        user=user,
        company=user.company,
        role_name=user.role.name,
        permissions=permissions,
        token_jti=jti,
        token_exp=payload.get("exp"),
    )


async def get_tenant_db(
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> AsyncGenerator[AsyncSession, None]:
    """Provide a PostgreSQL AsyncSession strictly scoped to ctx.company.id via RLS."""
    async with tenant_rls_session(ctx.company.id) as session:
        yield session


def require_permissions(*required_codes: str) -> Callable[[AuthenticatedContext], AuthenticatedContext]:
    """RBAC dependency requiring all specified permission codes."""

    def _dependency(ctx: AuthenticatedContext = Depends(get_current_context)) -> AuthenticatedContext:
        missing = [code for code in required_codes if code not in ctx.permissions]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permissions: {', '.join(missing)}",
            )
        return ctx

    return _dependency


async def get_platform_db(
    _: AuthenticatedContext = Depends(require_permissions("admin:platform")),
) -> AsyncGenerator[AsyncSession, None]:
    """Provide a cross-tenant PostgreSQL session strictly gated by SuperAdmin 'admin:platform'."""
    async with bypass_rls_session() as session:
        yield session


def require_roles(*allowed_roles: str) -> Callable[[AuthenticatedContext], AuthenticatedContext]:
    """RBAC dependency requiring the user's role to match one of allowed_roles."""

    def _dependency(ctx: AuthenticatedContext = Depends(get_current_context)) -> AuthenticatedContext:
        if ctx.role_name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{ctx.role_name}' is not authorized for this action.",
            )
        return ctx

    return _dependency
