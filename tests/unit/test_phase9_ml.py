from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.main import app  # noqa: E402
from ml.trainers.pipeline import run_bundle_prediction, train_ml_task  # noqa: E402


def test_all_seven_ml_tasks_train_evaluate_and_predict() -> None:
    sales_df = pd.read_csv(REPO_ROOT / "datasets" / "sample_retail_sales.csv")
    churn_df = pd.read_csv(REPO_ROOT / "datasets" / "sample_customer_churn.csv")

    # 1. Sales Forecasting
    sales_art = train_ml_task(sales_df, "sales_forecast")
    assert "rmse" in sales_art.metrics
    assert sales_art.chart_png.startswith(b"\x89PNG")
    sales_pred = run_bundle_prediction(
        sales_art.bundle, [{"department": "Sales", "region": "North America", "quantity": 3, "unit_price": 400.0}]
    )
    assert "predicted_value" in sales_pred[0]

    # 2. Customer Churn Prediction
    churn_art = train_ml_task(churn_df, "churn")
    assert "accuracy" in churn_art.metrics
    churn_pred = run_bundle_prediction(
        churn_art.bundle, [{"tenure_months": 3, "monthly_spend": 60.0, "support_tickets": 5, "contract_type": "Monthly"}]
    )
    assert churn_pred[0]["predicted_class"] in (0, 1)

    # 3. Fraud & Anomaly Detection
    anom_art = train_ml_task(sales_df, "fraud_anomaly")
    assert "anomalies_flagged" in anom_art.metrics
    anom_pred = run_bundle_prediction(anom_art.bundle, [{"quantity": 99, "unit_price": 9999.0}])
    assert isinstance(anom_pred[0]["is_anomaly"], bool)

    # 4. Customer Segmentation
    seg_art = train_ml_task(churn_df, "segmentation")
    assert "silhouette" in seg_art.metrics
    seg_pred = run_bundle_prediction(seg_art.bundle, [{"tenure_months": 24, "monthly_spend": 300.0}])
    assert "cluster_id" in seg_pred[0]

    # 5. Demand Forecasting
    demand_art = train_ml_task(sales_df, "demand_forecast")
    assert "rmse" in demand_art.metrics
    demand_pred = run_bundle_prediction(demand_art.bundle, [{"category": "Electronics", "unit_price": 300.0}])
    assert "predicted_value" in demand_pred[0]

    # 6. Product Recommendation
    rec_art = train_ml_task(sales_df, "recommendation")
    assert rec_art.metrics["unique_items"] >= 2
    rec_pred = run_bundle_prediction(rec_art.bundle, [{"category": "Electronics"}])
    assert len(rec_pred[0]["recommendations"]) >= 1

    # 7. Employee Performance Analysis
    hr_df = pd.DataFrame(
        {
            "hours_training": [10, 20, 35, 12, 40, 28, 15, 32, 22, 45, 18, 38],
            "projects_delivered": [2, 4, 7, 3, 8, 5, 3, 6, 4, 9, 4, 7],
            "department": ["Eng", "Eng", "Sales", "Ops", "Eng", "Sales", "Ops", "Eng", "Sales", "Eng", "Ops", "Sales"],
            "performance_score": [68, 76, 88, 71, 94, 83, 73, 89, 79, 96, 75, 91],
        }
    )
    hr_art = train_ml_task(hr_df, "employee_performance")
    assert "rmse" in hr_art.metrics
    hr_pred = run_bundle_prediction(hr_art.bundle, [{"hours_training": 30, "projects_delivered": 6, "department": "Eng"}])
    assert "predicted_value" in hr_pred[0]


@pytest.mark.asyncio
async def test_ml_endpoints_require_authentication() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        models_res = await client.get("/api/v1/ml/models")
        assert models_res.status_code == 401
