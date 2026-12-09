from __future__ import annotations

import re

from app.models.enums import IndustryType
from app.schemas.company import IndustryTemplateItem

INDUSTRY_TEMPLATES: dict[IndustryType, IndustryTemplateItem] = {
    IndustryType.BANKING_FINANCE: IndustryTemplateItem(
        id=IndustryType.BANKING_FINANCE,
        label="Banking & Finance",
        default_kpis=["fraud_rate", "net_interest_margin", "loan_default_risk", "tx_volume"],
        recommended_ml_tasks=["fraud_anomaly", "churn", "segmentation"],
    ),
    IndustryType.HEALTHCARE: IndustryTemplateItem(
        id=IndustryType.HEALTHCARE,
        label="Healthcare",
        default_kpis=["readmission_rate", "bed_utilization", "claim_turnaround_hours"],
        recommended_ml_tasks=["demand_forecast", "fraud_anomaly", "segmentation"],
    ),
    IndustryType.RETAIL_ECOMMERCE: IndustryTemplateItem(
        id=IndustryType.RETAIL_ECOMMERCE,
        label="Retail & E-Commerce",
        default_kpis=["gross_revenue", "average_order_value", "customer_ltv", "churn_rate"],
        recommended_ml_tasks=["sales_forecast", "churn", "recommendation", "segmentation"],
    ),
    IndustryType.MANUFACTURING: IndustryTemplateItem(
        id=IndustryType.MANUFACTURING,
        label="Manufacturing",
        default_kpis=["oee_efficiency", "defect_rate", "equipment_downtime_hours"],
        recommended_ml_tasks=["demand_forecast", "fraud_anomaly", "employee_performance"],
    ),
    IndustryType.EDUCATION: IndustryTemplateItem(
        id=IndustryType.EDUCATION,
        label="Education",
        default_kpis=["student_retention", "course_completion_rate", "enrollment_growth"],
        recommended_ml_tasks=["churn", "segmentation", "recommendation"],
    ),
    IndustryType.LOGISTICS_SUPPLY_CHAIN: IndustryTemplateItem(
        id=IndustryType.LOGISTICS_SUPPLY_CHAIN,
        label="Logistics & Supply Chain",
        default_kpis=["on_time_delivery", "inventory_turnover", "freight_cost_per_unit"],
        recommended_ml_tasks=["demand_forecast", "fraud_anomaly", "sales_forecast"],
    ),
    IndustryType.IT_COMPANIES: IndustryTemplateItem(
        id=IndustryType.IT_COMPANIES,
        label="IT & SaaS Companies",
        default_kpis=["mrr_growth", "net_revenue_retention", "ticket_resolution_time"],
        recommended_ml_tasks=["churn", "sales_forecast", "employee_performance"],
    ),
    IndustryType.TELECOMMUNICATIONS: IndustryTemplateItem(
        id=IndustryType.TELECOMMUNICATIONS,
        label="Telecommunications",
        default_kpis=["arpu", "subscriber_churn", "network_drop_rate"],
        recommended_ml_tasks=["churn", "fraud_anomaly", "segmentation"],
    ),
}


def slugify_company_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "company"
