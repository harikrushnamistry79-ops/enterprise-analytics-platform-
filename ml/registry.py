from __future__ import annotations

import io
from collections import OrderedDict
from typing import Any

import joblib

from app.core.storage import download_bytes, upload_bytes

_MODEL_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_MAX_CACHED_MODELS = 16


async def save_model_artifacts(
    company_id: str,
    task_type: str,
    version: int,
    bundle: dict[str, Any],
    chart_png: bytes,
) -> tuple[str, str]:
    """Serialize model pipeline + Seaborn PNG evaluation chart to MinIO."""
    buf = io.BytesIO()
    joblib.dump(bundle, buf)
    model_key = f"models/company_{company_id}/{task_type}/v{version}/model.joblib"
    chart_key = f"models/company_{company_id}/{task_type}/v{version}/eval_chart.png"

    artifact_uri = await upload_bytes(model_key, buf.getvalue(), "application/octet-stream")
    chart_uri = await upload_bytes(chart_key, chart_png, "image/png")
    return artifact_uri, chart_uri


async def load_model_bundle(artifact_uri: str) -> dict[str, Any]:
    if artifact_uri in _MODEL_CACHE:
        _MODEL_CACHE.move_to_end(artifact_uri)
        return _MODEL_CACHE[artifact_uri]

    raw_bytes = await download_bytes(artifact_uri)
    bundle = joblib.load(io.BytesIO(raw_bytes))

    _MODEL_CACHE[artifact_uri] = bundle
    if len(_MODEL_CACHE) > _MAX_CACHED_MODELS:
        _MODEL_CACHE.popitem(last=False)
    return bundle
