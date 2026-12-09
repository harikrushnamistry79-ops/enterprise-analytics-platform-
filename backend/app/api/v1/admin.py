from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import (
    AuthenticatedContext,
    get_current_context,
    get_platform_db,
    require_permissions,
)
from app.core.database import bypass_rls_session, tenant_rls_session
from app.models import (
    AuditLog,
    Company,
    Dataset,
    MLModel,
    Permission,
    ProcessingJob,
    Role,
    RolePermission,
    SubscriptionPlan,
    User,
)
from app.models.enums import CompanyStatus, JobStatus, RoleName
from app.schemas.admin import (
    AdminCompanyItem,
    AdminCompanyUpdateRequest,
    AdminDatasetItem,
    AdminJobItem,
    AuditLogSummary,
    PermissionItem,
    PlatformOverviewResponse,
    RolePermissionsUpdateRequest,
    RoleWithPermissionsItem,
    SubscriptionPlanItem,
    SubscriptionPlanUpdateRequest,
)
from app.schemas.common import APIResponse, ok
from app.services.audit import record_audit_log

router = APIRouter(prefix="/admin", tags=["Platform Administration"])


@router.get("/overview", response_model=APIResponse[PlatformOverviewResponse])
async def get_platform_overview(
    _: AuthenticatedContext = Depends(require_permissions("admin:platform")),
    db: AsyncSession = Depends(get_platform_db),
) -> APIResponse[PlatformOverviewResponse]:
    total_companies = int(await db.scalar(select(func.count()).select_from(Company)) or 0)
    active_companies = int(
        await db.scalar(
            select(func.count()).select_from(Company).where(Company.status == CompanyStatus.ACTIVE)
        )
        or 0
    )
    total_users = int(await db.scalar(select(func.count()).select_from(User)) or 0)
    total_datasets = int(await db.scalar(select(func.count()).select_from(Dataset)) or 0)
    total_storage_bytes = int(
        await db.scalar(select(func.coalesce(func.sum(Dataset.size_bytes), 0))) or 0
    )
    active_jobs = int(
        await db.scalar(
            select(func.count())
            .select_from(ProcessingJob)
            .where(ProcessingJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
        )
        or 0
    )
    total_ml_models = int(await db.scalar(select(func.count()).select_from(MLModel)) or 0)
    total_audit_logs = int(await db.scalar(select(func.count()).select_from(AuditLog)) or 0)

    return ok(
        PlatformOverviewResponse(
            total_companies=total_companies,
            active_companies=active_companies,
            total_users=total_users,
            total_datasets=total_datasets,
            total_storage_bytes=total_storage_bytes,
            active_jobs=active_jobs,
            total_ml_models=total_ml_models,
            total_audit_logs=total_audit_logs,
        )
    )


@router.get("/plans", response_model=APIResponse[list[SubscriptionPlanItem]])
async def list_subscription_plans(
    _: AuthenticatedContext = Depends(get_current_context),
) -> APIResponse[list[SubscriptionPlanItem]]:
    async with bypass_rls_session() as db:
        plans = (
            await db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.price_monthly.asc()))
        ).all()
        return ok(
            [
                SubscriptionPlanItem(
                    id=p.id,
                    name=p.name,
                    description=p.description,
                    max_storage_mb=p.max_storage_mb,
                    max_rows_per_dataset=p.max_rows_per_dataset,
                    max_users=p.max_users,
                    streaming_enabled=p.streaming_enabled,
                    ai_queries_per_day=p.ai_queries_per_day,
                    price_monthly=float(p.price_monthly),
                    is_active=p.is_active,
                )
                for p in plans
            ]
        )


@router.patch("/plans/{plan_id}", response_model=APIResponse[SubscriptionPlanItem])
async def update_subscription_plan(
    plan_id: UUID,
    request: Request,
    payload: SubscriptionPlanUpdateRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("admin:platform")),
    db: AsyncSession = Depends(get_platform_db),
) -> APIResponse[SubscriptionPlanItem]:
    plan = await db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id))
    if plan is None:
        raise HTTPException(status_code=404, detail="Subscription plan not found.")

    for field in (
        "max_storage_mb",
        "max_rows_per_dataset",
        "max_users",
        "streaming_enabled",
        "ai_queries_per_day",
        "price_monthly",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(plan, field, val)

    await db.flush()
    await record_audit_log(
        db,
        action="admin.plan.updated",
        resource_type="subscription_plans",
        user_id=ctx.user.id,
        resource_id=str(plan.id),
        details=payload.model_dump(exclude_none=True),
        request=request,
    )
    return ok(
        SubscriptionPlanItem(
            id=plan.id,
            name=plan.name,
            description=plan.description,
            max_storage_mb=plan.max_storage_mb,
            max_rows_per_dataset=plan.max_rows_per_dataset,
            max_users=plan.max_users,
            streaming_enabled=plan.streaming_enabled,
            ai_queries_per_day=plan.ai_queries_per_day,
            price_monthly=float(plan.price_monthly),
            is_active=plan.is_active,
        )
    )


@router.get("/companies", response_model=APIResponse[list[AdminCompanyItem]])
async def list_all_companies(
    _: AuthenticatedContext = Depends(require_permissions("admin:platform")),
    db: AsyncSession = Depends(get_platform_db),
) -> APIResponse[list[AdminCompanyItem]]:
    companies = (
        await db.scalars(
            select(Company).options(selectinload(Company.plan)).order_by(Company.created_at.desc())
        )
    ).all()

    user_counts = dict(
        (await db.execute(select(User.company_id, func.count()).group_by(User.company_id))).all()
    )
    ds_stats = {
        row[0]: (int(row[1]), int(row[2] or 0))
        for row in (
            await db.execute(
                select(
                    Dataset.company_id,
                    func.count(),
                    func.coalesce(func.sum(Dataset.size_bytes), 0),
                ).group_by(Dataset.company_id)
            )
        ).all()
    }

    items: list[AdminCompanyItem] = []
    for c in companies:
        ds_count, storage_bytes = ds_stats.get(c.id, (0, 0))
        items.append(
            AdminCompanyItem(
                id=c.id,
                name=c.name,
                slug=c.slug,
                industry=c.industry,
                plan_id=c.plan_id,
                plan_name=c.plan.name,
                status=c.status,
                user_count=int(user_counts.get(c.id, 0)),
                dataset_count=ds_count,
                storage_bytes=storage_bytes,
                created_at=c.created_at,
            )
        )
    return ok(items)


@router.patch("/companies/{company_id}", response_model=APIResponse[AdminCompanyItem])
async def admin_update_company(
    company_id: UUID,
    request: Request,
    payload: AdminCompanyUpdateRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("admin:platform")),
    db: AsyncSession = Depends(get_platform_db),
) -> APIResponse[AdminCompanyItem]:
    company = await db.scalar(
        select(Company).where(Company.id == company_id).options(selectinload(Company.plan))
    )
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found.")

    if payload.plan_id is not None:
        new_plan = await db.scalar(
            select(SubscriptionPlan).where(SubscriptionPlan.id == payload.plan_id)
        )
        if new_plan is None:
            raise HTTPException(status_code=404, detail="Subscription plan not found.")
        company.plan_id = new_plan.id
        company.plan = new_plan

    if payload.status is not None:
        if company.id == ctx.company.id and payload.status == CompanyStatus.SUSPENDED:
            raise HTTPException(status_code=400, detail="Cannot suspend your own active company.")
        company.status = payload.status

    await db.flush()
    await record_audit_log(
        db,
        action="admin.company.updated",
        resource_type="companies",
        company_id=company.id,
        user_id=ctx.user.id,
        resource_id=str(company.id),
        details={
            "status": company.status.value,
            "plan": company.plan.name,
        },
        request=request,
    )

    user_count = int(
        await db.scalar(select(func.count()).select_from(User).where(User.company_id == company.id))
        or 0
    )
    ds_count = int(
        await db.scalar(
            select(func.count()).select_from(Dataset).where(Dataset.company_id == company.id)
        )
        or 0
    )
    storage_bytes = int(
        await db.scalar(
            select(func.coalesce(func.sum(Dataset.size_bytes), 0)).where(
                Dataset.company_id == company.id
            )
        )
        or 0
    )
    return ok(
        AdminCompanyItem(
            id=company.id,
            name=company.name,
            slug=company.slug,
            industry=company.industry,
            plan_id=company.plan_id,
            plan_name=company.plan.name,
            status=company.status,
            user_count=user_count,
            dataset_count=ds_count,
            storage_bytes=storage_bytes,
            created_at=company.created_at,
        )
    )


@router.get("/jobs", response_model=APIResponse[list[AdminJobItem]])
async def list_platform_jobs(
    limit: int = Query(default=30, ge=1, le=100),
    _: AuthenticatedContext = Depends(require_permissions("admin:platform")),
    db: AsyncSession = Depends(get_platform_db),
) -> APIResponse[list[AdminJobItem]]:
    rows = (
        await db.execute(
            select(ProcessingJob, Company.name, Dataset.name)
            .join(Company, ProcessingJob.company_id == Company.id)
            .outerjoin(Dataset, ProcessingJob.dataset_id == Dataset.id)
            .order_by(ProcessingJob.created_at.desc())
            .limit(limit)
        )
    ).all()
    return ok(
        [
            AdminJobItem(
                id=job.id,
                company_id=job.company_id,
                company_name=comp_name,
                dataset_name=ds_name,
                job_type=job.job_type,
                engine=job.engine,
                status=job.status,
                records_in=job.records_in,
                records_out=job.records_out,
                duration_ms=job.duration_ms,
                created_at=job.created_at,
            )
            for job, comp_name, ds_name in rows
        ]
    )


@router.get("/datasets", response_model=APIResponse[list[AdminDatasetItem]])
async def list_platform_datasets(
    limit: int = Query(default=30, ge=1, le=100),
    _: AuthenticatedContext = Depends(require_permissions("admin:platform")),
    db: AsyncSession = Depends(get_platform_db),
) -> APIResponse[list[AdminDatasetItem]]:
    rows = (
        await db.execute(
            select(Dataset, Company.name)
            .join(Company, Dataset.company_id == Company.id)
            .order_by(Dataset.created_at.desc())
            .limit(limit)
        )
    ).all()
    return ok(
        [
            AdminDatasetItem(
                id=ds.id,
                company_id=ds.company_id,
                company_name=comp_name,
                name=ds.name,
                department=ds.department,
                file_format=ds.file_format,
                row_count=ds.row_count,
                size_bytes=ds.size_bytes,
                quality_score=ds.quality_score,
                status=ds.status.value,
                created_at=ds.created_at,
            )
            for ds, comp_name in rows
        ]
    )


@router.get("/audit-logs", response_model=APIResponse[list[AuditLogSummary]])
async def view_audit_logs(
    limit: int = Query(default=40, ge=1, le=100),
    company_id: UUID | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(require_permissions("admin:audit")),
) -> APIResponse[list[AuditLogSummary]]:
    """
    Return platform-wide audit logs for SuperAdmin (`admin:platform`),
    or strictly tenant-scoped logs via RLS for company Admins/Managers.
    """
    is_super = "admin:platform" in ctx.permissions

    async def _query(db: AsyncSession) -> list[AuditLogSummary]:
        stmt = (
            select(AuditLog, Company.name, User.email)
            .outerjoin(Company, AuditLog.company_id == Company.id)
            .outerjoin(User, AuditLog.user_id == User.id)
        )
        if not is_super:
            stmt = stmt.where(AuditLog.company_id == ctx.company.id)
        elif company_id is not None:
            stmt = stmt.where(AuditLog.company_id == company_id)

        rows = (await db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit))).all()
        return [
            AuditLogSummary(
                id=log.id,
                company_id=log.company_id,
                company_name=comp_name,
                actor_email=actor_email,
                action=log.action,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                ip_address=log.ip_address,
                details_json=log.details_json,
                created_at=log.created_at,
            )
            for log, comp_name, actor_email in rows
        ]

    if is_super:
        async with bypass_rls_session() as db:
            return ok(await _query(db))
    async with tenant_rls_session(ctx.company.id) as db:
        return ok(await _query(db))


@router.get("/permissions", response_model=APIResponse[list[PermissionItem]])
async def list_permissions(
    _: AuthenticatedContext = Depends(require_permissions("user:manage")),
) -> APIResponse[list[PermissionItem]]:
    async with bypass_rls_session() as db:
        perms = (await db.scalars(select(Permission).order_by(Permission.code.asc()))).all()
        return ok(
            [
                PermissionItem(
                    id=p.id,
                    code=p.code,
                    resource=p.resource,
                    action=p.action,
                    description=p.description,
                )
                for p in perms
            ]
        )


@router.get("/roles", response_model=APIResponse[list[RoleWithPermissionsItem]])
async def list_roles_with_permissions(
    ctx: AuthenticatedContext = Depends(require_permissions("user:manage")),
) -> APIResponse[list[RoleWithPermissionsItem]]:
    async with tenant_rls_session(ctx.company.id) as db:
        roles = (
            await db.scalars(
                select(Role)
                .options(
                    selectinload(Role.permission_links).selectinload(RolePermission.permission)
                )
                .order_by(Role.name.asc())
            )
        ).all()
        return ok(
            [
                RoleWithPermissionsItem(
                    id=r.id,
                    name=r.name,
                    description=r.description,
                    is_system=r.is_system,
                    permission_codes=sorted(link.permission.code for link in r.permission_links),
                )
                for r in roles
            ]
        )


@router.put("/roles/{role_id}/permissions", response_model=APIResponse[RoleWithPermissionsItem])
async def configure_role_permissions(
    role_id: UUID,
    request: Request,
    payload: RolePermissionsUpdateRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("admin:platform")),
    db: AsyncSession = Depends(get_platform_db),
) -> APIResponse[RoleWithPermissionsItem]:
    role = await db.scalar(select(Role).where(Role.id == role_id))
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")

    requested_codes = set(payload.permission_codes)
    if role.name == RoleName.SUPER_ADMIN.value and "admin:platform" not in requested_codes:
        raise HTTPException(
            status_code=400,
            detail="Cannot revoke 'admin:platform' permission from super_admin.",
        )

    perms = (
        await db.scalars(select(Permission).where(Permission.code.in_(requested_codes)))
    ).all()
    if len(perms) != len(requested_codes):
        raise HTTPException(status_code=400, detail="One or more permission codes are invalid.")

    await db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    for p in perms:
        db.add(RolePermission(role_id=role.id, permission_id=p.id))

    await db.flush()
    await record_audit_log(
        db,
        action="admin.role_permissions.updated",
        resource_type="roles",
        user_id=ctx.user.id,
        resource_id=str(role.id),
        details={"role": role.name, "permissions": sorted(requested_codes)},
        request=request,
    )
    return ok(
        RoleWithPermissionsItem(
            id=role.id,
            name=role.name,
            description=role.description,
            is_system=role.is_system,
            permission_codes=sorted(requested_codes),
        )
    )
