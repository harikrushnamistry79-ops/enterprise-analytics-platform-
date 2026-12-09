from __future__ import annotations

import argparse
import asyncio
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_engine, bypass_rls_session
from app.core.security import hash_password
from app.models import (
    Company,
    Permission,
    Role,
    RolePermission,
    SubscriptionPlan,
    User,
)
from app.models.enums import CompanyStatus, IndustryType, RoleName

SUBSCRIPTION_PLANS: list[dict[str, Any]] = [
    {
        "name": "Starter",
        "description": "Entry tier for small analytics teams and student portfolios.",
        "max_storage_mb": 2048,
        "max_rows_per_dataset": 500_000,
        "max_users": 10,
        "streaming_enabled": True,
        "ai_queries_per_day": 100,
        "price_monthly": 0.00,
    },
    {
        "name": "Growth",
        "description": "Mid-market tier for multi-department PySpark & ML automation.",
        "max_storage_mb": 20480,
        "max_rows_per_dataset": 5_000_000,
        "max_users": 50,
        "streaming_enabled": True,
        "ai_queries_per_day": 1000,
        "price_monthly": 199.00,
    },
    {
        "name": "Enterprise",
        "description": "Full-scale multi-million row distributed analytics and governance.",
        "max_storage_mb": 204800,
        "max_rows_per_dataset": 50_000_000,
        "max_users": 500,
        "streaming_enabled": True,
        "ai_queries_per_day": 10000,
        "price_monthly": 999.00,
    },
]

PERMISSIONS: list[tuple[str, str, str, str]] = [
    ("dataset:read", "dataset", "read", "View company datasets and schemas"),
    ("dataset:upload", "dataset", "upload", "Upload files and register data sources"),
    ("dataset:delete", "dataset", "delete", "Delete company datasets"),
    ("job:trigger", "job", "trigger", "Start PySpark batch or sync jobs"),
    ("job:read", "job", "read", "Monitor processing job status and metrics"),
    ("analytics:read", "analytics", "read", "View dashboards and analytics summaries"),
    ("ml:read", "ml", "read", "View ML models and prediction logs"),
    ("ml:train", "ml", "train", "Train, evaluate, and activate ML models"),
    ("stream:read", "stream", "read", "View real-time streaming KPIs and alerts"),
    ("stream:manage", "stream", "manage", "Start or stop real-time stream simulators/jobs"),
    ("assistant:query", "assistant", "query", "Ask natural-language questions to AI BI Assistant"),
    ("report:read", "report", "read", "View and download generated PDF/Excel reports"),
    ("report:manage", "report", "manage", "Create and schedule automated reports"),
    ("user:manage", "user", "manage", "Invite users and assign company roles"),
    ("company:manage", "company", "manage", "Update company onboarding and settings"),
    ("admin:audit", "admin", "audit", "Inspect company or platform audit logs"),
    ("admin:platform", "admin", "platform", "Manage all tenants and subscription plans"),
]

ROLE_MATRIX: dict[RoleName, tuple[str, list[str]]] = {
    RoleName.SUPER_ADMIN: (
        "Platform-wide administrator across all companies and subscriptions.",
        [code for code, _, _, _ in PERMISSIONS],
    ),
    RoleName.ADMIN: (
        "Company administrator with full control over tenant users, data, and settings.",
        [code for code, _, _, _ in PERMISSIONS if code != "admin:platform"],
    ),
    RoleName.MANAGER: (
        "Department manager focused on dashboards, AI insights, ML outputs, and reports.",
        [
            "dataset:read",
            "job:read",
            "analytics:read",
            "ml:read",
            "stream:read",
            "assistant:query",
            "report:read",
            "report:manage",
            "admin:audit",
        ],
    ),
    RoleName.ANALYST: (
        "Data engineer / scientist able to ingest data, run Spark jobs, and train ML models.",
        [
            "dataset:read",
            "dataset:upload",
            "dataset:delete",
            "job:trigger",
            "job:read",
            "analytics:read",
            "ml:read",
            "ml:train",
            "stream:read",
            "stream:manage",
            "assistant:query",
            "report:read",
            "report:manage",
        ],
    ),
    RoleName.EMPLOYEE: (
        "Read-only business consumer viewing approved dashboards and reports.",
        [
            "dataset:read",
            "analytics:read",
            "ml:read",
            "stream:read",
            "report:read",
        ],
    ),
}


async def seed_plans(session: AsyncSession) -> dict[str, SubscriptionPlan]:
    plans_by_name: dict[str, SubscriptionPlan] = {}
    for plan_data in SUBSCRIPTION_PLANS:
        existing = await session.scalar(
            select(SubscriptionPlan).where(SubscriptionPlan.name == plan_data["name"])
        )
        if existing is None:
            existing = SubscriptionPlan(**plan_data)
            session.add(existing)
            await session.flush()
        plans_by_name[existing.name] = existing
    return plans_by_name


async def seed_rbac(session: AsyncSession) -> dict[str, Role]:
    perm_by_code: dict[str, Permission] = {}
    for code, resource, action, desc in PERMISSIONS:
        perm = await session.scalar(select(Permission).where(Permission.code == code))
        if perm is None:
            perm = Permission(code=code, resource=resource, action=action, description=desc)
            session.add(perm)
            await session.flush()
        perm_by_code[code] = perm

    roles_by_name: dict[str, Role] = {}
    for role_enum, (desc, perm_codes) in ROLE_MATRIX.items():
        role = await session.scalar(
            select(Role).where(Role.company_id.is_(None), Role.name == role_enum.value)
        )
        if role is None:
            role = Role(
                company_id=None,
                name=role_enum.value,
                description=desc,
                is_system=True,
            )
            session.add(role)
            await session.flush()

        existing_links = (
            await session.scalars(
                select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
            )
        ).all()
        existing_perm_ids = set(existing_links)

        for code in perm_codes:
            perm = perm_by_code[code]
            if perm.id not in existing_perm_ids:
                session.add(RolePermission(role_id=role.id, permission_id=perm.id))

        roles_by_name[role.name] = role

    await session.flush()
    return roles_by_name


async def seed_demo_tenant(
    session: AsyncSession,
    plans: dict[str, SubscriptionPlan],
    roles: dict[str, Role],
) -> None:
    """Create a clearly tagged local development demo tenant and sample accounts."""
    demo_slug = "apex-retail-demo"
    company = await session.scalar(select(Company).where(Company.slug == demo_slug))
    if company is None:
        company = Company(
            name="Apex Retail Demo Corp",
            slug=demo_slug,
            industry=IndustryType.RETAIL_ECOMMERCE,
            plan_id=plans["Enterprise"].id,
            status=CompanyStatus.ACTIVE,
            settings_json={
                "is_demo_tenant": True,
                "currency": "USD",
                "timezone": "UTC",
                "default_kpis": ["revenue", "churn_rate", "order_volume", "data_quality_score"],
            },
        )
        session.add(company)
        await session.flush()

    demo_users = [
        ("superadmin@datapulse.local", "Demo1234!", "Platform SuperAdmin", "Platform Ops", RoleName.SUPER_ADMIN.value),
        ("admin@apexdemo.local", "Demo1234!", "Aarav Sharma", "Executive", RoleName.ADMIN.value),
        ("analyst@apexdemo.local", "Demo1234!", "Maya Patel", "Data Science", RoleName.ANALYST.value),
        ("manager@apexdemo.local", "Demo1234!", "Liam Chen", "Operations", RoleName.MANAGER.value),
    ]
    for email, raw_pw, full_name, dept, role_name in demo_users:
        existing_user = await session.scalar(select(User).where(User.email == email))
        if existing_user is None:
            session.add(
                User(
                    company_id=company.id,
                    role_id=roles[role_name].id,
                    email=email,
                    password_hash=hash_password(raw_pw),
                    full_name=full_name,
                    department=dept,
                    is_verified=True,
                    is_active=True,
                )
            )


async def run_seed(with_demo: bool = False) -> None:
    try:
        async with bypass_rls_session() as session:
            plans = await seed_plans(session)
            roles = await seed_rbac(session)
            if with_demo:
                await seed_demo_tenant(session, plans, roles)
        print("Database seed completed successfully.")
        if with_demo:
            print("Demo tenant 'Apex Retail Demo Corp' seeded (dev-only sample accounts).")
    finally:
        await async_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed initial plans, RBAC roles, and optional demo tenant.")
    parser.add_argument(
        "--with-demo",
        action="store_true",
        help="Also create a local development demo company and sample user accounts.",
    )
    args = parser.parse_args()
    asyncio.run(run_seed(with_demo=args.with_demo))


if __name__ == "__main__":
    main()
