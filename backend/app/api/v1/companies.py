from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_context, get_tenant_db, require_permissions
from app.models import Company
from app.models.enums import CompanyStatus
from app.schemas.common import APIResponse, ok
from app.schemas.company import (
    CompanyOnboardRequest,
    CompanySummary,
    CompanyUpdateRequest,
    IndustryTemplateItem,
)
from app.services.audit import record_audit_log
from app.services.industries import INDUSTRY_TEMPLATES

router = APIRouter(prefix="/companies", tags=["Companies"])


def _to_company_summary(company: Company) -> CompanySummary:
    return CompanySummary(
        id=company.id,
        name=company.name,
        slug=company.slug,
        industry=company.industry,
        plan_id=company.plan_id,
        status=company.status,
        settings_json=company.settings_json,
        created_at=company.created_at,
    )


@router.get("/industries", response_model=APIResponse[list[IndustryTemplateItem]])
async def list_industries() -> APIResponse[list[IndustryTemplateItem]]:
    return ok(list(INDUSTRY_TEMPLATES.values()))


@router.get("/current", response_model=APIResponse[CompanySummary])
async def get_current_company(
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[CompanySummary]:
    company = await db.scalar(select(Company).where(Company.id == ctx.company.id))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    return ok(_to_company_summary(company))


@router.post("/onboard", response_model=APIResponse[CompanySummary])
async def complete_onboarding(
    request: Request,
    payload: CompanyOnboardRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("company:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[CompanySummary]:
    company = await db.scalar(select(Company).where(Company.id == ctx.company.id))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

    template = INDUSTRY_TEMPLATES[payload.industry]
    if payload.name:
        company.name = payload.name.strip()
    company.industry = payload.industry
    company.status = CompanyStatus.ACTIVE
    company.settings_json = {
        **(company.settings_json or {}),
        "currency": payload.currency.upper(),
        "timezone": payload.timezone,
        "departments": payload.departments,
        "default_kpis": template.default_kpis,
        "recommended_ml_tasks": template.recommended_ml_tasks,
    }
    await db.flush()

    await record_audit_log(
        db,
        action="company.onboarded",
        resource_type="companies",
        company_id=company.id,
        user_id=ctx.user.id,
        resource_id=str(company.id),
        details={"industry": payload.industry.value, "currency": payload.currency},
        request=request,
    )
    return ok(_to_company_summary(company))


@router.patch("/current", response_model=APIResponse[CompanySummary])
async def update_current_company(
    request: Request,
    payload: CompanyUpdateRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("company:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[CompanySummary]:
    company = await db.scalar(select(Company).where(Company.id == ctx.company.id))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

    if payload.name is not None:
        company.name = payload.name.strip()
    if payload.industry is not None:
        company.industry = payload.industry
    if payload.settings_json is not None:
        company.settings_json = {**(company.settings_json or {}), **payload.settings_json}

    await db.flush()
    await record_audit_log(
        db,
        action="company.updated",
        resource_type="companies",
        company_id=company.id,
        user_id=ctx.user.id,
        resource_id=str(company.id),
        request=request,
    )
    return ok(_to_company_summary(company))
