from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import select, text

from app.core.database import bypass_rls_session, tenant_rls_session
from app.core.security import hash_password
from app.db.seed import seed_plans, seed_rbac
from app.models import Company, Dataset, User
from app.models.enums import CompanyStatus, DatasetStatus, IndustryType, RoleName

RUN_PG_TESTS = os.getenv("RUN_INTEGRATION_TESTS", "0") == "1"


@pytest.mark.skipif(not RUN_PG_TESTS, reason="Set RUN_INTEGRATION_TESTS=1 with Postgres running.")
@pytest.mark.asyncio
async def test_postgres_rls_isolates_two_tenants() -> None:
    async with bypass_rls_session() as session:
        plans = await seed_plans(session)
        roles = await seed_rbac(session)

        comp_a = Company(
            name="Tenant Alpha Test",
            slug=f"alpha-{uuid.uuid4().hex[:6]}",
            industry=IndustryType.IT_COMPANIES,
            plan_id=plans["Starter"].id,
            status=CompanyStatus.ACTIVE,
        )
        comp_b = Company(
            name="Tenant Beta Test",
            slug=f"beta-{uuid.uuid4().hex[:6]}",
            industry=IndustryType.HEALTHCARE,
            plan_id=plans["Starter"].id,
            status=CompanyStatus.ACTIVE,
        )
        session.add_all([comp_a, comp_b])
        await session.flush()

        user_a = User(
            company_id=comp_a.id,
            role_id=roles[RoleName.ADMIN.value].id,
            email=f"a-{uuid.uuid4().hex[:6]}@alpha.test",
            password_hash=hash_password("TestPass123!"),
            full_name="Alpha Admin",
            is_verified=True,
        )
        session.add(user_a)
        await session.flush()

        ds_a = Dataset(
            company_id=comp_a.id,
            uploaded_by=user_a.id,
            name="alpha_secret.csv",
            department="Sales",
            file_format="CSV",
            raw_uri="s3a://datalake/bronze/alpha.csv",
            status=DatasetStatus.READY,
        )
        ds_b = Dataset(
            company_id=comp_b.id,
            name="beta_secret.csv",
            department="Risk",
            file_format="CSV",
            raw_uri="s3a://datalake/bronze/beta.csv",
            status=DatasetStatus.READY,
        )
        session.add_all([ds_a, ds_b])
        await session.flush()
        comp_a_id, comp_b_id = comp_a.id, comp_b.id

    async with tenant_rls_session(comp_a_id) as session_a:
        rows_a = (await session_a.scalars(select(Dataset))).all()
        assert all(row.company_id == comp_a_id for row in rows_a)
        assert not any(row.company_id == comp_b_id for row in rows_a)

    # Confirm raw SQL without tenant setting returns zero rows (fail-closed)
    async with tenant_rls_session(comp_b_id) as session_b:
        await session_b.execute(text("SELECT set_config('app.current_company_id', '', true)"))
        rows_empty = (await session_b.scalars(select(Dataset))).all()
        assert rows_empty == []
