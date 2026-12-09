from __future__ import annotations

import io
from typing import Any

import matplotlib
import numpy as np
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
    silhouette_score,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    rmse = float(root_mean_squared_error(y_true, y_pred))
    mae = float(mean_absolute_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 else 0.0
    denom = np.where(np.abs(y_true) > 1e-6, np.abs(y_true), 1.0)
    mape = float(np.mean(np.abs((y_true - y_pred) / denom)) * 100.0)
    return {
        "rmse": round(rmse, 4),
        "mae": round(mae, 4),
        "r2": round(r2, 4),
        "mape": round(mape, 2),
    }


def compute_classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray | None = None,
) -> dict[str, float]:
    metrics = {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
    }
    if y_prob is not None and len(np.unique(y_true)) == 2:
        metrics["roc_auc"] = round(float(roc_auc_score(y_true, y_prob)), 4)
    return metrics


def compute_clustering_metrics(
    features: np.ndarray,
    labels: np.ndarray,
    inertia: float,
) -> dict[str, float]:
    unique_labels = len(np.unique(labels))
    sil = (
        float(silhouette_score(features, labels))
        if 1 < unique_labels < len(features)
        else 0.0
    )
    return {
        "silhouette": round(sil, 4),
        "inertia": round(float(inertia), 2),
        "clusters": float(unique_labels),
    }


def render_evaluation_chart_png(
    title: str,
    metric_dict: dict[str, float],
    feature_importances: list[dict[str, Any]] | None = None,
) -> bytes:
    """Render a clean Seaborn/Matplotlib evaluation summary image as PNG bytes."""
    sns.set_theme(style="whitegrid")
    fig, ax = plt.subplots(figsize=(7, 4), dpi=120)

    if feature_importances:
        top = feature_importances[:8]
        names = [item["feature"] for item in reversed(top)]
        scores = [float(item["importance"]) for item in reversed(top)]
        sns.barplot(x=scores, y=names, ax=ax, color="#4f46e5")
        ax.set_xlabel("Relative Importance")
        ax.set_title(f"{title} — Top Feature Importances")
    else:
        keys = list(metric_dict.keys())[:6]
        vals = [float(metric_dict[k]) for k in keys]
        sns.barplot(x=keys, y=vals, ax=ax, color="#10b981")
        ax.set_ylabel("Score")
        ax.set_title(f"{title} — Evaluation Metrics")

    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
