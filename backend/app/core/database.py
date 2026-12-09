from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

async_engine: AsyncEngine = create_async_engine(
    settings.effective_database_url,
    echo=settings.DEBUG and settings.APP_ENV == "development",
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session without tenant RLS context set (fail-closed by default)."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def tenant_rls_session(company_id: UUID) -> AsyncGenerator[AsyncSession, None]:
    """
    Open a transaction-scoped PostgreSQL session bound to a single tenant UUID.
    Uses parameterized set_config(..., is_local=true) so RLS isolates every query.
    """
    validated_id = str(UUID(str(company_id)))
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_company_id', :cid, true)"),
                {"cid": validated_id},
            )
            yield session


@asynccontextmanager
async def bypass_rls_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Explicitly opt out of tenant RLS ONLY for authentication lookups, seeding,
    and platform SuperAdmin tasks.
    """
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.bypass_rls', 'on', true)"),
            )
            yield session


async def ping_postgres() -> bool:
    """Verify PostgreSQL connectivity for healthchecks."""
    async with async_engine.connect() as conn:
        result = await conn.execute(text("SELECT 1"))
        return result.scalar_one() == 1
