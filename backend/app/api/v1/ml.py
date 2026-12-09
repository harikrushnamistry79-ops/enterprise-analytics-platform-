from __future__ import annotations

import asyncio
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.core.storage import download_bytes
from app.models import Dataset, MLModel, Prediction, ProcessingJob
from app.models.enums import JobStatus, JobType, MLTaskType
from app.schemas.common import APIResponse, ok
from app.schemas.ml import (
    MLModelSummary,
    MLPredictRequest,
    MLTrainRequest,
    PredictionSummary,
)
from app.services.analytics.engine import load_dataset_dataframe
from app.services.audit import record_audit_log

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.registry import load_model_bundle, save_model_artifacts  # noqa: E402
from ml.trainers.pipeline import run_bundle_prediction, train_ml_task  # noqa: E402

router = APIRouter(prefix="/ml", tags=["Machine Learning"])


def _to_model_summary(m: MLModel) -> MLModelSummary:
    return MLModelSummary(
        id=m.id,
        company_id=m.company_id,
        dataset_id=m.dataset_id,
        name=m.name,
        task_type=m.task_type,
        algorithm=m.algorithm,
        version=m.version,
        artifact_uri=m.artifact_uri,
        metrics_json=m.metrics_json,
        feature_columns=m.feature_columns,
        is_active=m.is_active,
        created_at=m.created_at,
    )


def _to_prediction_summary(p: Prediction) -> PredictionSummary:
    return PredictionSummary(
        id=p.id,
        model_id=p.model_id,
        input_summary=p.input_summary,
        prediction_output=p.prediction_output,
        confidence_score=p.confidence_score,
        is_simulated=p.is_simulated,
        created_at=p.created_at,
    )


@router.get("/models", response_model=APIResponse[list[MLModelSummary]])
async def list_models(
    task_type: MLTaskType | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(require_permissions("ml:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[MLModelSummary]]:
    conditions = [MLModel.company_id == ctx.company.id]
    if task_type:
        conditions.append(MLModel.task_type == task_type)
    rows = (
        await db.scalars(
            select(MLModel).where(*conditions).order_by(MLModel.created_at.desc())
        )
    ).all()
    return ok([_to_model_summary(m) for m in rows])


@router.post("/train", response_model=APIResponse[MLModelSummary], status_code=201)
async def train_model(
    request: Request,
    payload: MLTrainRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("ml:train")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[MLModelSummary]:
    dataset = await db.scalar(
        select(Dataset).where(
            Dataset.id == payload.dataset_id,
            Dataset.company_id == ctx.company.id,
        )
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail="Training dataset not found.")

    started_at = datetime.now(UTC)
    t0 = time.perf_counter()
    df = await load_dataset_dataframe(dataset)

    try:
        trained = await asyncio.to_thread(
            train_ml_task,
            df,
            payload.task_type.value,
            payload.target_column,
            payload.feature_columns,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    max_version = int(
        await db.scalar(
            select(func.coalesce(func.max(MLModel.version), 0)).where(
                MLModel.company_id == ctx.company.id,
                MLModel.task_type == payload.task_type,
            )
        )
        or 0
    )
    next_version = max_version + 1

    artifact_uri, chart_uri = await save_model_artifacts(
        company_id=str(ctx.company.id),
        task_type=payload.task_type.value,
        version=next_version,
        bundle=trained.bundle,
        chart_png=trained.chart_png,
    )

    # Deactivate prior versions for this tenant + task
    await db.execute(
        update(MLModel)
        .where(
            MLModel.company_id == ctx.company.id,
            MLModel.task_type == payload.task_type,
        )
        .values(is_active=False)
    )

    model_name = (
        payload.name
        or f"{payload.task_type.value.replace('_', ' ').title()} ({dataset.name})"
    )[:160]

    model_record = MLModel(
        company_id=ctx.company.id,
        dataset_id=dataset.id,
        created_by=ctx.user.id,
        name=model_name,
        task_type=payload.task_type,
        algorithm=trained.algorithm,
        version=next_version,
        artifact_uri=artifact_uri,
        metrics_json={
            **trained.metrics,
            "chart_uri": chart_uri,
            "target_column": trained.target_column,
            "feature_importances": trained.feature_importances,
        },
        feature_columns=trained.feature_columns,
        is_active=True,
    )
    db.add(model_record)

    duration_ms = int((time.perf_counter() - t0) * 1000)
    db.add(
        ProcessingJob(
            company_id=ctx.company.id,
            dataset_id=dataset.id,
            triggered_by=ctx.user.id,
            job_type=JobType.ML_TRAIN,
            engine="scikit-learn/xgboost",
            status=JobStatus.SUCCEEDED,
            records_in=len(df),
            records_out=len(df),
            records_dropped=0,
            duration_ms=duration_ms,
            started_at=started_at,
            completed_at=datetime.now(UTC),
        )
    )
    await db.flush()

    await record_audit_log(
        db,
        action="ml.model.trained",
        resource_type="ml_models",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(model_record.id),
        details={
            "task_type": payload.task_type.value,
            "version": next_version,
            "algorithm": trained.algorithm,
            "metrics": trained.metrics,
        },
        request=request,
    )
    return ok(_to_model_summary(model_record))


@router.post("/models/{model_id}/activate", response_model=APIResponse[MLModelSummary])
async def activate_model_version(
    model_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_permissions("ml:train")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[MLModelSummary]:
    target = await db.scalar(
        select(MLModel).where(MLModel.id == model_id, MLModel.company_id == ctx.company.id)
    )
    if target is None:
        raise HTTPException(status_code=404, detail="ML model not found.")

    await db.execute(
        update(MLModel)
        .where(MLModel.company_id == ctx.company.id, MLModel.task_type == target.task_type)
        .values(is_active=False)
    )
    target.is_active = True
    await db.flush()

    await record_audit_log(
        db,
        action="ml.model.activated",
        resource_type="ml_models",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(target.id),
        request=request,
    )
    return ok(_to_model_summary(target))


@router.post("/models/{model_id}/predict", response_model=APIResponse[list[PredictionSummary]])
async def predict_with_model(
    model_id: UUID,
    payload: MLPredictRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("ml:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[PredictionSummary]]:
    model = await db.scalar(
        select(MLModel).where(MLModel.id == model_id, MLModel.company_id == ctx.company.id)
    )
    if model is None:
        raise HTTPException(status_code=404, detail="ML model not found.")

    bundle = await load_model_bundle(model.artifact_uri)
    outputs = await asyncio.to_thread(run_bundle_prediction, bundle, payload.records)

    saved: list[Prediction] = []
    for rec, out in zip(payload.records, outputs, strict=False):
        pred_row = Prediction(
            company_id=ctx.company.id,
            model_id=model.id,
            dataset_id=model.dataset_id,
            input_summary=rec,
            prediction_output=out,
            confidence_score=float(out.get("confidence", 0.0)),
            is_simulated=payload.is_simulated,
        )
        db.add(pred_row)
        saved.append(pred_row)

    await db.flush()
    return ok([_to_prediction_summary(p) for p in saved])


@router.get("/predictions", response_model=APIResponse[list[PredictionSummary]])
async def list_predictions(
    limit: int = Query(default=25, ge=1, le=100),
    ctx: AuthenticatedContext = Depends(require_permissions("ml:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[PredictionSummary]]:
    rows = (
        await db.scalars(
            select(Prediction)
            .where(Prediction.company_id == ctx.company.id)
            .order_by(Prediction.created_at.desc())
            .limit(limit)
        )
    ).all()
    return ok([_to_prediction_summary(p) for p in rows])


@router.get("/models/{model_id}/chart")
async def get_model_evaluation_chart(
    model_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("ml:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> Response:
    model = await db.scalar(
        select(MLModel).where(MLModel.id == model_id, MLModel.company_id == ctx.company.id)
    )
    if model is None:
        raise HTTPException(status_code=404, detail="ML model not found.")
    chart_uri = model.metrics_json.get("chart_uri")
    if not chart_uri:
        raise HTTPException(status_code=404, detail="Evaluation chart not available for this model.")
    png_bytes = await download_bytes(str(chart_uri))
    return Response(content=png_bytes, media_type="image/png")
