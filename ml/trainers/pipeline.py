from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier, XGBRegressor

from ml.evaluation.metrics import (
    compute_classification_metrics,
    compute_clustering_metrics,
    compute_regression_metrics,
    render_evaluation_chart_png,
)

TASK_CONFIG: dict[str, dict[str, Any]] = {
    "sales_forecast": {
        "kind": "regression",
        "algorithm": "XGBoost Regressor",
        "target_candidates": ("net_revenue", "revenue", "sales", "amount", "amount_usd", "total"),
    },
    "demand_forecast": {
        "kind": "regression",
        "algorithm": "XGBoost Regressor",
        "target_candidates": ("quantity", "demand", "units", "order_qty", "volume"),
    },
    "employee_performance": {
        "kind": "regression",
        "algorithm": "XGBoost Regressor",
        "target_candidates": ("performance_score", "rating", "sprint_velocity", "productivity", "score"),
    },
    "churn": {
        "kind": "classification",
        "algorithm": "XGBoost Classifier",
        "target_candidates": ("churned", "churn", "is_churn", "attrition", "left"),
    },
    "fraud_anomaly": {
        "kind": "anomaly",
        "algorithm": "Isolation Forest",
        "target_candidates": ("is_fraud_flag", "is_anomaly", "is_fraud", "fraud"),
    },
    "segmentation": {
        "kind": "clustering",
        "algorithm": "K-Means Clustering",
        "target_candidates": (),
    },
    "recommendation": {
        "kind": "recommendation",
        "algorithm": "Item Cosine Similarity",
        "target_candidates": (),
    },
}


@dataclass
class TrainedArtifact:
    task_type: str
    algorithm: str
    feature_columns: list[str]
    target_column: str | None
    metrics: dict[str, float]
    feature_importances: list[dict[str, Any]]
    bundle: dict[str, Any]
    chart_png: bytes


def _expand_date_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in list(out.columns):
        if str(col).startswith("_"):
            continue
        if any(k in str(col).lower() for k in ("date", "timestamp")):
            parsed = pd.to_datetime(out[col], errors="coerce")
            if parsed.notna().sum() >= max(2, int(len(out) * 0.5)):
                out[f"{col}_month"] = parsed.dt.month.fillna(1).astype(int)
                out[f"{col}_dayofweek"] = parsed.dt.dayofweek.fillna(0).astype(int)
                out = out.drop(columns=[col])
    return out


def _drop_identifier_columns(df: pd.DataFrame, target_col: str | None = None) -> list[str]:
    kept: list[str] = []
    for col in df.columns:
        name = str(col)
        if name == target_col or name.startswith("_"):
            continue
        low = name.lower()
        if low == "id" or low.endswith("_id"):
            continue
        kept.append(name)
    return kept


def _infer_target_column(df: pd.DataFrame, task_type: str, explicit_target: str | None) -> str | None:
    if explicit_target and explicit_target in df.columns:
        return explicit_target
    candidates = TASK_CONFIG[task_type]["target_candidates"]
    lower_map = {str(c).lower(): str(c) for c in df.columns}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]

    kind = TASK_CONFIG[task_type]["kind"]
    numeric_cols = [
        str(c)
        for c in df.select_dtypes(include=[np.number]).columns
        if not str(c).startswith("_") and not str(c).lower().endswith("_id")
    ]
    if kind == "regression" and numeric_cols:
        return numeric_cols[-1]
    if kind == "classification":
        for c in numeric_cols:
            if df[c].dropna().nunique() == 2:
                return c
    return None


def _build_preprocessor(X: pd.DataFrame) -> ColumnTransformer:
    num_cols = list(X.select_dtypes(include=[np.number, "bool"]).columns)
    cat_cols = [c for c in X.columns if c not in num_cols]

    transformers: list[tuple[str, Any, list[str]]] = []
    if num_cols:
        transformers.append(
            (
                "num",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                num_cols,
            )
        )
    if cat_cols:
        transformers.append(
            (
                "cat",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                cat_cols,
            )
        )
    return ColumnTransformer(transformers=transformers, remainder="drop")


def _extract_feature_importances(pipeline: Pipeline) -> list[dict[str, Any]]:
    model = pipeline.named_steps.get("model")
    prep = pipeline.named_steps.get("prep")
    if model is None or prep is None or not hasattr(model, "feature_importances_"):
        return []
    try:
        names = list(prep.get_feature_names_out())
        importances = list(model.feature_importances_)
        pairs = [
            {"feature": str(n).split("__", 1)[-1], "importance": round(float(v), 4)}
            for n, v in zip(names, importances, strict=False)
        ]
        pairs.sort(key=lambda item: item["importance"], reverse=True)
        return pairs[:10]
    except Exception:
        return []


def _train_recommender(df: pd.DataFrame, task_type: str) -> TrainedArtifact:
    user_col = next(
        (c for c in df.columns if any(k in str(c).lower() for k in ("customer", "user", "client"))),
        df.columns[0],
    )
    item_col = next(
        (
            c
            for c in df.columns
            if c != user_col and any(k in str(c).lower() for k in ("category", "product", "item", "sku"))
        ),
        df.columns[1] if len(df.columns) > 1 else df.columns[0],
    )
    val_col = next(
        (c for c in df.select_dtypes(include=[np.number]).columns if c not in (user_col, item_col)),
        None,
    )

    work = df[[user_col, item_col]].copy()
    work["_score"] = pd.to_numeric(df[val_col], errors="coerce").fillna(1.0) if val_col else 1.0
    pivot = work.pivot_table(
        index=str(item_col),
        columns=str(user_col),
        values="_score",
        aggfunc="sum",
        fill_value=0.0,
    )
    sim_matrix = cosine_similarity(pivot.values)
    sim_df = pd.DataFrame(sim_matrix, index=pivot.index, columns=pivot.index)
    popularity = work.groupby(str(item_col))["_score"].sum().sort_values(ascending=False)

    metrics = {
        "unique_items": float(len(pivot.index)),
        "unique_users": float(len(pivot.columns)),
        "density_pct": round(float((pivot.values > 0).mean() * 100), 2),
    }
    chart_png = render_evaluation_chart_png("Item Recommendation Coverage", metrics)
    bundle = {
        "task_type": task_type,
        "kind": "recommendation",
        "algorithm": TASK_CONFIG[task_type]["algorithm"],
        "feature_columns": [str(item_col), str(user_col)],
        "target_column": str(item_col),
        "similarity_dict": sim_df.to_dict(),
        "top_items": [str(i) for i in popularity.index.tolist()[:10]],
    }
    return TrainedArtifact(
        task_type=task_type,
        algorithm=TASK_CONFIG[task_type]["algorithm"],
        feature_columns=[str(item_col), str(user_col)],
        target_column=str(item_col),
        metrics=metrics,
        feature_importances=[],
        bundle=bundle,
        chart_png=chart_png,
    )


def train_ml_task(
    df: pd.DataFrame,
    task_type: str,
    target_column: str | None = None,
    feature_columns: list[str] | None = None,
) -> TrainedArtifact:
    """Train, evaluate, and package any of the 7 supported enterprise ML tasks."""
    if task_type not in TASK_CONFIG:
        raise ValueError(f"Unsupported ML task '{task_type}'.")

    if len(df) < 5:
        raise ValueError("Dataset requires at least 5 rows to train an ML model.")

    spec = TASK_CONFIG[task_type]
    kind = spec["kind"]

    if kind == "recommendation":
        return _train_recommender(df, task_type)

    work_df = _expand_date_features(df)
    resolved_target = _infer_target_column(work_df, task_type, target_column)

    if kind in ("regression", "classification") and resolved_target is None:
        raise ValueError(f"Could not infer a valid target column for task '{task_type}'.")

    if feature_columns:
        feat_cols = [c for c in feature_columns if c in work_df.columns and c != resolved_target]
    else:
        feat_cols = _drop_identifier_columns(work_df, resolved_target)

    if not feat_cols:
        raise ValueError("No valid feature columns available for training.")

    X = work_df[feat_cols].copy()
    prep = _build_preprocessor(X)

    if kind == "clustering":
        n_clusters = min(4, max(2, len(X) // 4))
        pipeline = Pipeline([("prep", prep), ("model", KMeans(n_clusters=n_clusters, n_init="auto", random_state=42))])
        labels = pipeline.fit_predict(X)
        transformed = pipeline.named_steps["prep"].transform(X)
        inertia = float(pipeline.named_steps["model"].inertia_)
        metrics = compute_clustering_metrics(transformed, labels, inertia)
        chart_png = render_evaluation_chart_png(f"K-Means Clustering (k={n_clusters})", metrics)
        bundle = {
            "task_type": task_type,
            "kind": "clustering",
            "algorithm": spec["algorithm"],
            "feature_columns": feat_cols,
            "target_column": None,
            "pipeline": pipeline,
        }
        return TrainedArtifact(
            task_type=task_type,
            algorithm=spec["algorithm"],
            feature_columns=feat_cols,
            target_column=None,
            metrics=metrics,
            feature_importances=[],
            bundle=bundle,
            chart_png=chart_png,
        )

    if kind == "anomaly":
        pipeline = Pipeline(
            [("prep", prep), ("model", IsolationForest(contamination=0.1, random_state=42))]
        )
        preds = pipeline.fit_predict(X)
        anomaly_count = int((preds == -1).sum())
        metrics = {
            "samples_scanned": float(len(X)),
            "anomalies_flagged": float(anomaly_count),
            "anomaly_rate_pct": round((anomaly_count / len(X)) * 100, 2),
        }
        chart_png = render_evaluation_chart_png("Isolation Forest Anomaly Scan", metrics)
        bundle = {
            "task_type": task_type,
            "kind": "anomaly",
            "algorithm": spec["algorithm"],
            "feature_columns": feat_cols,
            "target_column": resolved_target,
            "pipeline": pipeline,
        }
        return TrainedArtifact(
            task_type=task_type,
            algorithm=spec["algorithm"],
            feature_columns=feat_cols,
            target_column=resolved_target,
            metrics=metrics,
            feature_importances=[],
            bundle=bundle,
            chart_png=chart_png,
        )

    assert resolved_target is not None
    clean_mask = work_df[resolved_target].notna()
    X = X.loc[clean_mask]
    y_raw = work_df.loc[clean_mask, resolved_target]

    if kind == "regression":
        y = pd.to_numeric(y_raw, errors="coerce").fillna(0.0).to_numpy(dtype=float)
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42)
        estimator = (
            XGBRegressor(n_estimators=80, max_depth=4, learning_rate=0.08, random_state=42)
            if len(X_train) >= 12
            else RandomForestRegressor(n_estimators=50, random_state=42)
        )
        algo_name = "XGBoost Regressor" if isinstance(estimator, XGBRegressor) else "Random Forest Regressor"
        pipeline = Pipeline([("prep", prep), ("model", estimator)])
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)
        metrics = compute_regression_metrics(y_test, y_pred)
        importances = _extract_feature_importances(pipeline)
        chart_png = render_evaluation_chart_png(algo_name, metrics, importances)
        bundle = {
            "task_type": task_type,
            "kind": "regression",
            "algorithm": algo_name,
            "feature_columns": feat_cols,
            "target_column": resolved_target,
            "pipeline": pipeline,
        }
        return TrainedArtifact(
            task_type=task_type,
            algorithm=algo_name,
            feature_columns=feat_cols,
            target_column=resolved_target,
            metrics=metrics,
            feature_importances=importances,
            bundle=bundle,
            chart_png=chart_png,
        )

    # Classification (e.g., Churn)
    y = pd.to_numeric(y_raw, errors="coerce").fillna(0).astype(int).to_numpy()
    class_counts = np.bincount(y) if len(y) > 0 else np.array([])
    stratify_arg = y if len(class_counts) >= 2 and class_counts.min() >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=stratify_arg
    )
    estimator = (
        XGBClassifier(
            n_estimators=80,
            max_depth=4,
            learning_rate=0.08,
            eval_metric="logloss",
            random_state=42,
        )
        if len(np.unique(y_train)) >= 2 and len(X_train) >= 10
        else RandomForestClassifier(n_estimators=60, random_state=42)
    )
    algo_name = "XGBoost Classifier" if isinstance(estimator, XGBClassifier) else "Random Forest Classifier"
    pipeline = Pipeline([("prep", prep), ("model", estimator)])
    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)
    y_prob = (
        pipeline.predict_proba(X_test)[:, 1]
        if hasattr(pipeline, "predict_proba") and len(np.unique(y_train)) == 2
        else None
    )
    metrics = compute_classification_metrics(y_test, y_pred, y_prob)
    importances = _extract_feature_importances(pipeline)
    chart_png = render_evaluation_chart_png(algo_name, metrics, importances)
    bundle = {
        "task_type": task_type,
        "kind": "classification",
        "algorithm": algo_name,
        "feature_columns": feat_cols,
        "target_column": resolved_target,
        "pipeline": pipeline,
    }
    return TrainedArtifact(
        task_type=task_type,
        algorithm=algo_name,
        feature_columns=feat_cols,
        target_column=resolved_target,
        metrics=metrics,
        feature_importances=importances,
        bundle=bundle,
        chart_png=chart_png,
    )


def run_bundle_prediction(bundle: dict[str, Any], records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run inference on input feature records using a saved model bundle."""
    kind = bundle["kind"]
    feat_cols: list[str] = bundle["feature_columns"]

    if kind == "recommendation":
        sim_dict: dict[str, dict[str, float]] = bundle["similarity_dict"]
        top_items: list[str] = bundle["top_items"]
        outputs: list[dict[str, Any]] = []
        for rec in records:
            seed_item = str(next((rec[k] for k in feat_cols if k in rec), top_items[0] if top_items else ""))
            if seed_item in sim_dict:
                ranked = sorted(
                    ((k, float(v)) for k, v in sim_dict[seed_item].items() if k != seed_item),
                    key=lambda kv: kv[1],
                    reverse=True,
                )[:3]
                recs = [{"item": item, "similarity": round(score, 3)} for item, score in ranked]
                conf = round(ranked[0][1], 4) if ranked else 0.5
            else:
                recs = [{"item": item, "similarity": 0.5} for item in top_items[:3]]
                conf = 0.5
            outputs.append({"recommendations": recs, "confidence": conf})
        return outputs

    df_in = pd.DataFrame(records)
    for col in feat_cols:
        if col not in df_in.columns:
            df_in[col] = np.nan
    df_in = df_in[feat_cols]

    pipeline: Pipeline = bundle["pipeline"]
    if kind == "regression":
        preds = pipeline.predict(df_in)
        return [{"predicted_value": round(float(p), 2), "confidence": 0.85} for p in preds]

    if kind == "classification":
        preds = pipeline.predict(df_in)
        probs = (
            pipeline.predict_proba(df_in)[:, 1]
            if hasattr(pipeline, "predict_proba")
            else np.full(len(preds), 0.75)
        )
        return [
            {
                "predicted_class": int(cls),
                "probability": round(float(prob), 4),
                "confidence": round(float(max(prob, 1.0 - prob)), 4),
            }
            for cls, prob in zip(preds, probs, strict=False)
        ]

    if kind == "clustering":
        clusters = pipeline.predict(df_in)
        return [{"cluster_id": int(c), "confidence": 0.8} for c in clusters]

    if kind == "anomaly":
        preds = pipeline.predict(df_in)
        scores = pipeline.decision_function(df_in)
        return [
            {
                "is_anomaly": bool(int(p) == -1),
                "anomaly_score": round(float(s), 4),
                "confidence": round(min(0.99, max(0.5, abs(float(s)) + 0.6)), 4),
            }
            for p, s in zip(preds, scores, strict=False)
        ]

    raise ValueError(f"Unsupported model kind '{kind}'.")
