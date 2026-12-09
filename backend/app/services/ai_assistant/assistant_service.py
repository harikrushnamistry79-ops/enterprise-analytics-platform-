from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.mongodb import get_mongo_db
from app.core.redis_client import get_redis
from app.models import Company, Dataset, MLModel, Notification, Prediction
from app.models.enums import NotificationCategory
from app.schemas.assistant import AssistantChartSpec, AssistantQueryResponse
from app.services.ai_assistant.llm_provider import generate_sql_with_llm
from app.services.ai_assistant.sql_guard import execute_safe_readonly_sql, validate_readonly_sql
from app.services.analytics.engine import (
    compute_comparative_and_prescriptive,
    compute_correlation_analysis,
    compute_descriptive_stats,
    compute_diagnostic_analysis,
    compute_trend_and_predictive,
    load_dataset_dataframe,
)


async def _enforce_daily_ai_quota(db: AsyncSession, company_id: UUID) -> None:
    company = await db.scalar(
        select(Company).where(Company.id == company_id).options(selectinload(Company.plan))
    )
    if company is None:
        return
    daily_limit = int(company.plan.ai_queries_per_day)

    try:
        redis = get_redis()
        day_key = datetime.now(UTC).strftime("%Y-%m-%d")
        quota_key = f"ai_quota:company:{company_id}:{day_key}"
        used = int(await redis.incr(quota_key))
        if used == 1:
            await redis.expire(quota_key, 86400)
        if used > daily_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Daily AI query quota ({daily_limit}/day) reached for '{company.plan.name}' plan.",
            )
    except RuntimeError:
        pass


async def _save_chat_turn(
    company_id: UUID,
    user_id: UUID,
    session_id: str,
    question: str,
    resp: AssistantQueryResponse,
) -> None:
    try:
        mongo = get_mongo_db()
        now_iso = datetime.now(UTC).isoformat()
        turns = [
            {"role": "user", "text": question, "timestamp": now_iso},
            {
                "role": "assistant",
                "text": resp.answer,
                "sql": resp.generated_sql,
                "chart": resp.chart.model_dump() if resp.chart else None,
                "timestamp": now_iso,
            },
        ]
        await mongo["ai_chat_sessions"].update_one(
            {
                "company_id": str(company_id),
                "user_id": str(user_id),
                "session_id": session_id,
            },
            {
                "$set": {"updated_at": now_iso},
                "$push": {"messages": {"$each": turns}},
            },
            upsert=True,
        )
    except RuntimeError:
        pass


def _json_safe_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for row in rows:
        item: dict[str, Any] = {}
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                item[k] = v.isoformat()
            elif isinstance(v, UUID):
                item[k] = str(v)
            else:
                item[k] = v
        cleaned.append(item)
    return cleaned


async def answer_bi_question(
    db: AsyncSession,
    company_id: UUID,
    user_id: UUID,
    question: str,
    dataset_id: UUID | None = None,
    session_id: str | None = None,
) -> AssistantQueryResponse:
    """Safely answer a business intelligence question using authorized tenant data only."""
    await _enforce_daily_ai_quota(db, company_id)
    active_session_id = session_id or f"sess-{uuid.uuid4().hex[:10]}"
    q_lower = question.lower()

    # 1. Resolve target dataset for the company (explicit or most recent)
    if dataset_id is not None:
        dataset = await db.scalar(
            select(Dataset).where(Dataset.id == dataset_id, Dataset.company_id == company_id)
        )
    else:
        dataset = await db.scalar(
            select(Dataset)
            .where(Dataset.company_id == company_id)
            .order_by(Dataset.created_at.desc())
            .limit(1)
        )

    # 2. Optional LLM NL-to-SQL query validated via sqlglot + executed under analytics_reader
    llm_sql, provider_used = await generate_sql_with_llm(question)
    if llm_sql:
        try:
            validated_sql = validate_readonly_sql(llm_sql)
            sql_rows = _json_safe_rows(await execute_safe_readonly_sql(company_id, validated_sql))
            if sql_rows:
                keys = list(sql_rows[0].keys())
                chart = None
                if len(keys) >= 2 and isinstance(sql_rows[0][keys[1]], (int, float)):
                    chart = AssistantChartSpec(
                        chart_type="bar",
                        title="Query Results",
                        x_key=keys[0],
                        y_key=keys[1],
                        data=sql_rows[:12],
                    )
                resp = AssistantQueryResponse(
                    session_id=active_session_id,
                    question=question,
                    answer=f"Executed validated read-only SQL via {provider_used} and returned {len(sql_rows)} row(s) scoped strictly to your organization.",
                    generated_sql=validated_sql,
                    rows=sql_rows[:20],
                    chart=chart,
                    provider_used=provider_used,
                )
                await _save_chat_turn(company_id, user_id, active_session_id, question, resp)
                return resp
        except HTTPException:
            # Reject unsafe LLM SQL silently and fall back to verified analytical planner
            provider_used = "analytical_planner"
        except Exception:
            provider_used = "analytical_planner"

    # 3. Deterministic Analytical & ML Planner over authorized tenant tables/datasets
    if any(k in q_lower for k in ("unusual", "anomal", "fraud", "alert", "suspicious")):
        alerts = (
            await db.scalars(
                select(Notification)
                .where(
                    Notification.company_id == company_id,
                    Notification.category == NotificationCategory.ANOMALY,
                )
                .order_by(Notification.created_at.desc())
                .limit(10)
            )
        ).all()
        safe_sql = validate_readonly_sql(
            "SELECT id, name, department, quality_score, status FROM datasets ORDER BY created_at DESC LIMIT 10"
        )
        rows = [
            {
                "title": a.title,
                "severity": a.severity.value,
                "message": a.message,
                "is_simulated": a.is_simulated,
                "timestamp": a.created_at.isoformat(),
            }
            for a in alerts
        ]
        if rows:
            answer = f"Found {len(rows)} anomaly alert(s) for your workspace. Latest: {rows[0]['title']} — {rows[0]['message']}"
        elif dataset is not None:
            df = await load_dataset_dataframe(dataset)
            diag = compute_diagnostic_analysis(df)
            rows = diag["outlier_summary"]
            answer = f"No streaming alerts logged; scanned '{dataset.name}' for statistical anomalies: " + " ".join(diag["drivers"])
        else:
            answer = "No anomaly alerts found and no datasets uploaded yet."
        resp = AssistantQueryResponse(
            session_id=active_session_id,
            question=question,
            answer=answer,
            generated_sql=safe_sql,
            rows=rows,
            provider_used=provider_used,
        )
        await _save_chat_turn(company_id, user_id, active_session_id, question, resp)
        return resp

    if any(k in q_lower for k in ("churn", "leave", "retention")):
        churn_model = await db.scalar(
            select(MLModel)
            .where(MLModel.company_id == company_id, MLModel.task_type == "churn", MLModel.is_active.is_(True))
            .order_by(MLModel.version.desc())
            .limit(1)
        )
        safe_sql = validate_readonly_sql(
            "SELECT name, algorithm, version, metrics_json FROM ml_models WHERE task_type = 'churn' ORDER BY version DESC LIMIT 5"
        )
        if churn_model is not None:
            preds = (
                await db.scalars(
                    select(Prediction)
                    .where(Prediction.company_id == company_id, Prediction.model_id == churn_model.id)
                    .order_by(Prediction.created_at.desc())
                    .limit(10)
                )
            ).all()
            rows = [
                {
                    "input": p.input_summary,
                    "predicted_class": p.prediction_output.get("predicted_class"),
                    "probability": p.prediction_output.get("probability"),
                    "confidence": p.confidence_score,
                }
                for p in preds
            ]
            answer = (
                f"Active churn model '{churn_model.name}' (v{churn_model.version}, {churn_model.algorithm}) "
                f"achieves accuracy={churn_model.metrics_json.get('accuracy', 'N/A')} and ROC-AUC={churn_model.metrics_json.get('roc_auc', 'N/A')}. "
                f"Found {len(rows)} recent prediction(s)."
            )
        else:
            rows = []
            answer = "No active customer churn model found yet. Train a Churn model in ML Studio using sample_customer_churn.csv."
        resp = AssistantQueryResponse(
            session_id=active_session_id,
            question=question,
            answer=answer,
            generated_sql=safe_sql,
            rows=rows,
            provider_used=provider_used,
        )
        await _save_chat_turn(company_id, user_id, active_session_id, question, resp)
        return resp

    if dataset is None:
        safe_sql = validate_readonly_sql("SELECT name, department, row_count, quality_score FROM datasets LIMIT 20")
        resp = AssistantQueryResponse(
            session_id=active_session_id,
            question=question,
            answer="Your company workspace has no uploaded datasets yet. Upload a CSV, Excel, or JSON dataset in Data Ingestion to unlock BI queries.",
            generated_sql=safe_sql,
            provider_used=provider_used,
        )
        await _save_chat_turn(company_id, user_id, active_session_id, question, resp)
        return resp

    df = await load_dataset_dataframe(dataset)
    desc = compute_descriptive_stats(df)
    diag = compute_diagnostic_analysis(df)
    corr = compute_correlation_analysis(df)

    if any(k in q_lower for k in ("predict", "forecast", "next month")):
        trend = compute_trend_and_predictive(df, horizon=3)
        series = trend["historical_and_forecast"]
        safe_sql = validate_readonly_sql(
            "SELECT name, row_count, quality_score, status FROM datasets ORDER BY created_at DESC LIMIT 10"
        )
        next_val = next((pt["forecast"] for pt in series if pt.get("is_forecast")), None)
        answer = (
            f"Based on linear trend analysis of '{dataset.name}' ({trend['metric_column'] or 'metric'}), "
            f"the period-over-period slope is {trend['slope_per_period']}. "
            + (f"Next projected period estimate: {next_val}." if next_val is not None else "")
        )
        chart = (
            AssistantChartSpec(
                chart_type="trend",
                title=f"{dataset.name} — Historical & Forecast",
                x_key="month",
                y_key="forecast",
                data=series,
            )
            if series
            else None
        )
        resp = AssistantQueryResponse(
            session_id=active_session_id,
            question=question,
            answer=answer,
            generated_sql=safe_sql,
            rows=series,
            chart=chart,
            provider_used=provider_used,
        )
        await _save_chat_turn(company_id, user_id, active_session_id, question, resp)
        return resp

    if any(k in q_lower for k in ("why", "decrease", "drop", "diagnostic")):
        trend = compute_trend_and_predictive(df, horizon=1)
        safe_sql = validate_readonly_sql(
            "SELECT analysis_type, metrics_json FROM analytics_results ORDER BY created_at DESC LIMIT 5"
        )
        answer = (
            f"Diagnostic review of '{dataset.name}': "
            + " ".join(diag["drivers"])
            + f" Trend slope={trend['slope_per_period']}."
        )
        resp = AssistantQueryResponse(
            session_id=active_session_id,
            question=question,
            answer=answer,
            generated_sql=safe_sql,
            rows=diag["outlier_summary"],
            provider_used=provider_used,
        )
        await _save_chat_turn(company_id, user_id, active_session_id, question, resp)
        return resp

    # Default / Sales / Highest Revenue / Report Summary
    comp = compute_comparative_and_prescriptive(df, desc, diag, corr)
    groups = comp["groups"]
    safe_sql = validate_readonly_sql(
        "SELECT name, department, row_count, quality_score FROM datasets ORDER BY created_at DESC LIMIT 20"
    )
    metric_name = comp["metric_column"] or "records"
    group_name = comp["group_column"] or "segment"
    top_summary = (
        f"Top {group_name} is '{groups[0]['group']}' ({groups[0].get('share_pct', 0)}% share, total={groups[0].get('total_metric', groups[0]['count'])})."
        if groups
        else f"Analyzed {desc['row_count']} rows across {desc['column_count']} columns."
    )
    answer = f"Summary for '{dataset.name}' ({metric_name}): {top_summary}"
    chart = (
        AssistantChartSpec(
            chart_type="bar",
            title=f"{metric_name} by {group_name}",
            x_key="group",
            y_key="total_metric" if groups and "total_metric" in groups[0] else "count",
            data=groups,
        )
        if groups
        else None
    )
    resp = AssistantQueryResponse(
        session_id=active_session_id,
        question=question,
        answer=answer,
        generated_sql=safe_sql,
        rows=groups,
        chart=chart,
        provider_used=provider_used,
    )
    await _save_chat_turn(company_id, user_id, active_session_id, question, resp)
    return resp
