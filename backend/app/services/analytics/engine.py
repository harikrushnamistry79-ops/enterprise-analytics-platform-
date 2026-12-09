from __future__ import annotations

import asyncio
import io
import math
from typing import Any

import numpy as np
import pandas as pd

from app.core.storage import download_bytes, get_s3_client, parse_s3a_uri
from app.models import Dataset
from app.services.ingestion.profiler import _load_dataframe


def _safe_float(val: Any, digits: int = 4) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(f) or math.isinf(f):
        return 0.0
    return round(f, digits)


def _business_numeric_cols(df: pd.DataFrame) -> list[str]:
    cols: list[str] = []
    for col in df.select_dtypes(include=[np.number]).columns:
        name = str(col)
        if not name.startswith("_"):
            cols.append(name)
    return cols


def _detect_primary_metric(df: pd.DataFrame, numeric_cols: list[str]) -> str | None:
    preferred = ("net_revenue", "revenue", "sales", "amount", "amount_usd", "total", "price")
    lower_map = {c.lower(): c for c in numeric_cols}
    for candidate in preferred:
        if candidate in lower_map:
            return lower_map[candidate]
    return numeric_cols[0] if numeric_cols else None


def _detect_date_column(df: pd.DataFrame) -> str | None:
    preferred = ("order_date", "date", "timestamp", "created_at", "event_date")
    lower_map = {str(c).lower(): str(c) for c in df.columns if not str(c).startswith("_")}
    for cand in preferred:
        if cand in lower_map:
            parsed = pd.to_datetime(df[lower_map[cand]], errors="coerce")
            if parsed.notna().sum() >= max(2, int(len(df) * 0.5)):
                return lower_map[cand]

    for col in df.select_dtypes(include=["object", "datetime64[ns]", "datetime64[ns, UTC]"]).columns:
        if str(col).startswith("_"):
            continue
        parsed = pd.to_datetime(df[col], errors="coerce")
        if parsed.notna().sum() >= max(2, int(len(df) * 0.7)):
            return str(col)
    return None


def _read_parquet_prefix_sync(silver_uri: str) -> pd.DataFrame:
    bucket, prefix = parse_s3a_uri(silver_uri)
    client = get_s3_client()
    resp = client.list_objects_v2(Bucket=bucket, Prefix=prefix.rstrip("/") + "/")
    parquet_frames: list[pd.DataFrame] = []
    for obj in resp.get("Contents", []):
        key = str(obj["Key"])
        if key.endswith(".parquet"):
            body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
            parquet_frames.append(pd.read_parquet(io.BytesIO(body)))
    if not parquet_frames:
        return pd.DataFrame()
    return pd.concat(parquet_frames, ignore_index=True)


async def load_dataset_dataframe(dataset: Dataset) -> pd.DataFrame:
    """Load Silver Parquet if available; otherwise fall back to Bronze raw object."""
    if dataset.silver_uri:
        try:
            df = await asyncio.to_thread(_read_parquet_prefix_sync, dataset.silver_uri)
            if not df.empty:
                return df
        except Exception:
            pass

    raw_bytes = await download_bytes(dataset.raw_uri)
    return await asyncio.to_thread(_load_dataframe, raw_bytes, dataset.file_format)


def compute_descriptive_stats(df: pd.DataFrame) -> dict[str, Any]:
    num_cols = _business_numeric_cols(df)
    numeric_stats: dict[str, dict[str, float]] = {}

    for col in num_cols[:12]:
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if series.empty:
            continue
        numeric_stats[col] = {
            "count": float(len(series)),
            "mean": _safe_float(series.mean()),
            "median": _safe_float(series.median()),
            "std": _safe_float(series.std(ddof=1) if len(series) > 1 else 0.0),
            "min": _safe_float(series.min()),
            "q25": _safe_float(series.quantile(0.25)),
            "q75": _safe_float(series.quantile(0.75)),
            "max": _safe_float(series.max()),
            "skewness": _safe_float(series.skew() if len(series) > 2 else 0.0),
        }

    categorical_top: dict[str, list[dict[str, Any]]] = {}
    obj_cols = [
        str(c)
        for c in df.select_dtypes(include=["object", "category"]).columns
        if not str(c).startswith("_") and not str(c).lower().endswith("_id")
    ]
    for col in obj_cols[:4]:
        vc = df[col].fillna("Unknown").astype(str).value_counts().head(6)
        categorical_top[col] = [
            {"value": str(k), "count": int(v)} for k, v in vc.items()
        ]

    return {
        "row_count": int(len(df)),
        "column_count": int(len([c for c in df.columns if not str(c).startswith("_")])),
        "numeric_stats": numeric_stats,
        "categorical_top": categorical_top,
    }


def compute_correlation_analysis(df: pd.DataFrame) -> dict[str, Any]:
    num_cols = _business_numeric_cols(df)[:8]
    if len(num_cols) < 2:
        return {
            "columns": num_cols,
            "matrix": [],
            "top_pairs": [],
            "scatter_points": [],
            "x_label": None,
            "y_label": None,
        }

    corr_df = df[num_cols].corr(method="pearson").fillna(0.0)
    matrix = [[_safe_float(corr_df.iloc[i, j], 3) for j in range(len(num_cols))] for i in range(len(num_cols))]

    pairs: list[dict[str, Any]] = []
    for i in range(len(num_cols)):
        for j in range(i + 1, len(num_cols)):
            r_val = _safe_float(corr_df.iloc[i, j], 3)
            pairs.append(
                {
                    "feature_a": num_cols[i],
                    "feature_b": num_cols[j],
                    "pearson_r": r_val,
                    "abs_r": abs(r_val),
                }
            )
    pairs.sort(key=lambda item: item["abs_r"], reverse=True)

    scatter_points: list[dict[str, Any]] = []
    x_label, y_label = None, None
    if pairs:
        x_label = pairs[0]["feature_a"]
        y_label = pairs[0]["feature_b"]
        sample_df = df[[x_label, y_label]].dropna().head(120)
        scatter_points = [
            {"spend": _safe_float(r[x_label], 2), "revenue": _safe_float(r[y_label], 2), "dept": "Sample"}
            for _, r in sample_df.iterrows()
        ]

    return {
        "columns": num_cols,
        "matrix": matrix,
        "top_pairs": pairs[:6],
        "scatter_points": scatter_points,
        "x_label": x_label,
        "y_label": y_label,
    }


def compute_diagnostic_analysis(df: pd.DataFrame) -> dict[str, Any]:
    num_cols = _business_numeric_cols(df)[:10]
    outlier_summary: list[dict[str, Any]] = []
    drivers: list[str] = []

    for col in num_cols:
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(series) < 4:
            continue
        q1, q3 = float(series.quantile(0.25)), float(series.quantile(0.75))
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        iqr_outliers = int(((series < lower) | (series > upper)).sum())

        std = float(series.std(ddof=1))
        z_outliers = (
            int((((series - float(series.mean())) / std).abs() > 3.0).sum()) if std > 0 else 0
        )
        outlier_summary.append(
            {
                "column": col,
                "iqr_outliers": iqr_outliers,
                "zscore_outliers": z_outliers,
                "lower_fence": _safe_float(lower, 2),
                "upper_fence": _safe_float(upper, 2),
            }
        )
        if iqr_outliers > 0:
            drivers.append(f"Column '{col}' contains {iqr_outliers} statistical IQR outliers.")

    null_hotspots: list[dict[str, Any]] = []
    total_rows = max(1, len(df))
    for col in df.columns:
        if str(col).startswith("_"):
            continue
        nulls = int(df[col].isna().sum())
        if nulls > 0:
            pct = round((nulls / total_rows) * 100, 2)
            null_hotspots.append({"column": str(col), "null_count": nulls, "null_pct": pct})
            if pct >= 5.0:
                drivers.append(f"Missing data hotspot in '{col}' ({pct}% nulls).")

    if not drivers:
        drivers.append("No major missing-value hotspots or severe distribution anomalies detected.")

    return {
        "outlier_summary": outlier_summary,
        "null_hotspots": null_hotspots,
        "drivers": drivers,
    }


def compute_trend_and_predictive(df: pd.DataFrame, horizon: int = 3) -> dict[str, Any]:
    num_cols = _business_numeric_cols(df)
    metric_col = _detect_primary_metric(df, num_cols)
    date_col = _detect_date_column(df)

    if metric_col is None or date_col is None:
        return {
            "date_column": date_col,
            "metric_column": metric_col,
            "historical_and_forecast": [],
            "slope_per_period": 0.0,
        }

    work = df[[date_col, metric_col]].copy()
    work["_dt"] = pd.to_datetime(work[date_col], errors="coerce")
    work["_val"] = pd.to_numeric(work[metric_col], errors="coerce")
    work = work.dropna(subset=["_dt", "_val"])
    if work.empty:
        return {
            "date_column": date_col,
            "metric_column": metric_col,
            "historical_and_forecast": [],
            "slope_per_period": 0.0,
        }

    work["_period"] = work["_dt"].dt.to_period("M").astype(str)
    grouped = work.groupby("_period", as_index=False)["_val"].sum().sort_values("_period")
    if len(grouped) < 2:
        work["_period"] = work["_dt"].dt.strftime("%Y-%m-%d")
        grouped = work.groupby("_period", as_index=False)["_val"].sum().sort_values("_period")

    y_vals = grouped["_val"].to_numpy(dtype=float)
    x_idx = np.arange(len(y_vals), dtype=float)
    if len(x_idx) >= 2:
        slope, intercept = np.polyfit(x_idx, y_vals, 1)
    else:
        slope, intercept = 0.0, float(y_vals[0])

    series: list[dict[str, Any]] = []
    for idx, row in grouped.iterrows():
        i = len(series)
        series.append(
            {
                "month": str(row["_period"]),
                "revenue": _safe_float(row["_val"], 2),
                "forecast": _safe_float(slope * i + intercept, 2),
                "is_forecast": False,
            }
        )

    for step in range(1, horizon + 1):
        fut_x = len(y_vals) - 1 + step
        series.append(
            {
                "month": f"Forecast +{step}",
                "revenue": None,
                "forecast": _safe_float(max(0.0, slope * fut_x + intercept), 2),
                "is_forecast": True,
            }
        )

    return {
        "date_column": date_col,
        "metric_column": metric_col,
        "historical_and_forecast": series,
        "slope_per_period": _safe_float(slope, 2),
    }


def compute_comparative_and_prescriptive(
    df: pd.DataFrame,
    descriptive: dict[str, Any],
    diagnostic: dict[str, Any],
    correlations: dict[str, Any],
) -> dict[str, Any]:
    num_cols = _business_numeric_cols(df)
    metric_col = _detect_primary_metric(df, num_cols)
    group_candidates = [
        str(c)
        for c in df.select_dtypes(include=["object", "category"]).columns
        if not str(c).startswith("_") and not str(c).lower().endswith("_id")
    ]
    preferred_groups = ("department", "region", "category", "contract_type", "merchant_category")
    group_col = next(
        (c for pref in preferred_groups for c in group_candidates if c.lower() == pref),
        group_candidates[0] if group_candidates else None,
    )

    groups: list[dict[str, Any]] = []
    if group_col:
        if metric_col:
            agg = (
                df.assign(_grp=df[group_col].fillna("Unknown").astype(str))
                .groupby("_grp")[metric_col]
                .agg(["count", "sum", "mean"])
                .sort_values("sum", ascending=False)
                .head(10)
            )
            total_sum = float(agg["sum"].sum()) or 1.0
            for grp_name, row in agg.iterrows():
                groups.append(
                    {
                        "group": str(grp_name),
                        "count": int(row["count"]),
                        "total_metric": _safe_float(row["sum"], 2),
                        "avg_metric": _safe_float(row["mean"], 2),
                        "share_pct": _safe_float((float(row["sum"]) / total_sum) * 100, 1),
                    }
                )
        else:
            vc = df[group_col].fillna("Unknown").astype(str).value_counts().head(10)
            for grp_name, cnt in vc.items():
                groups.append({"group": str(grp_name), "count": int(cnt)})

    recommendations: list[dict[str, str]] = []
    if groups and metric_col:
        top_grp = groups[0]
        recommendations.append(
            {
                "title": f"Double down on top-performing {group_col}: '{top_grp['group']}'",
                "impact": f"Accounts for {top_grp.get('share_pct', 0)}% of {metric_col} ({top_grp.get('total_metric', 0)}).",
                "confidence": "High (Data-Backed)",
            }
        )
    if correlations.get("top_pairs"):
        pair = correlations["top_pairs"][0]
        if pair["abs_r"] >= 0.6:
            recommendations.append(
                {
                    "title": f"Optimize driver '{pair['feature_a']}' linked to '{pair['feature_b']}'",
                    "impact": f"Observed strong Pearson correlation r = {pair['pearson_r']}.",
                    "confidence": "High (Statistical)",
                }
            )
    if diagnostic.get("null_hotspots"):
        hot = diagnostic["null_hotspots"][0]
        recommendations.append(
            {
                "title": f"Remediate missing values in '{hot['column']}' via PySpark Silver rules",
                "impact": f"{hot['null_pct']}% null rate lowers overall Data Quality Score.",
                "confidence": "Actionable",
            }
        )
    if not recommendations:
        recommendations.append(
            {
                "title": "Dataset ready for ML training",
                "impact": f"Validated {descriptive.get('row_count', 0)} clean records for forecasting or segmentation.",
                "confidence": "Medium",
            }
        )

    return {
        "group_column": group_col,
        "metric_column": metric_col,
        "groups": groups,
        "recommendations": recommendations,
    }
