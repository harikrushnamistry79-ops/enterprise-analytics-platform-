# Industry Templates & Extensibility

The platform natively supports **8 enterprise industries** defined in `backend/app/models/enums.py` (`IndustryType`) and configured in `backend/app/services/industries.py` (`INDUSTRY_TEMPLATES`):

1. **Banking & Finance (`banking_finance`)** — KPIs: `fraud_rate`, `net_interest_margin`, `loan_default_risk`, `tx_volume`
2. **Healthcare (`healthcare`)** — KPIs: `readmission_rate`, `bed_utilization`, `claim_turnaround_hours`
3. **Retail & E-Commerce (`retail_ecommerce`)** — KPIs: `gross_revenue`, `average_order_value`, `customer_ltv`, `churn_rate`
4. **Manufacturing (`manufacturing`)** — KPIs: `oee_efficiency`, `defect_rate`, `equipment_downtime_hours`
5. **Education (`education`)** — KPIs: `student_retention`, `course_completion_rate`, `enrollment_growth`
6. **Logistics & Supply Chain (`logistics_supply_chain`)** — KPIs: `on_time_delivery`, `inventory_turnover`, `freight_cost_per_unit`
7. **IT & SaaS Companies (`it_companies`)** — KPIs: `mrr_growth`, `net_revenue_retention`, `ticket_resolution_time`
8. **Telecommunications (`telecommunications`)** — KPIs: `arpu`, `subscriber_churn`, `network_drop_rate`

## Adding a New Industry

1. Add the enum key to `IndustryType` in `backend/app/models/enums.py` and create a new Alembic migration updating the `industry_type` check constraint.
2. Add its KPI and ML defaults to `INDUSTRY_TEMPLATES` in `backend/app/services/industries.py`.
3. Add the matching option to `INDUSTRIES` in `frontend/src/data/previewData.ts` and `IndustryType` in `frontend/src/types/platform.ts`.
