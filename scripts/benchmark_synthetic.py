from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
for p in (str(REPO_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.analytics.engine import (  # noqa: E402
    compute_correlation_analysis,
    compute_descriptive_stats,
    compute_diagnostic_analysis,
)
from ml.trainers.pipeline import train_ml_task  # noqa: E402


def generate_synthetic_sales_dataframe(n_rows: int, seed: int = 42) -> pd.DataFrame:
    """Generate a large realistic synthetic retail dataset tagged with is_simulated=True."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2025-01-01", periods=365, freq="D")
    departments = np.array(["Sales", "Marketing", "Operations", "Enterprise"])
    regions = np.array(["North America", "Europe", "Asia Pacific", "Latin America"])

    qty = rng.integers(1, 15, size=n_rows)
    unit_price = np.round(rng.uniform(25.0, 950.0, size=n_rows), 2)
    discount_pct = rng.choice([0.0, 5.0, 10.0, 15.0], size=n_rows, p=[0.4, 0.3, 0.2, 0.1])
    net_revenue = np.round(qty * unit_price * (1.0 - discount_pct / 100.0), 2)

    return pd.DataFrame(
        {
            "order_date": rng.choice(dates, size=n_rows),
            "department": rng.choice(departments, size=n_rows),
            "region": rng.choice(regions, size=n_rows),
            "quantity": qty,
            "unit_price": unit_price,
            "discount_pct": discount_pct,
            "net_revenue": net_revenue,
            "is_simulated": np.ones(n_rows, dtype=bool),
        }
    )


def run_benchmark(n_rows: int) -> None:
    t0 = time.perf_counter()
    df = generate_synthetic_sales_dataframe(n_rows)
    gen_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    desc = compute_descriptive_stats(df)
    corr = compute_correlation_analysis(df)
    diag = compute_diagnostic_analysis(df)
    analytics_s = time.perf_counter() - t1

    t2 = time.perf_counter()
    ml_sample = df.head(min(50_000, n_rows))
    art = train_ml_task(ml_sample, "sales_forecast")
    ml_s = time.perf_counter() - t2

    print(
        f"[SIMULATED BENCHMARK] rows={n_rows:,} | gen={gen_s:.2f}s | "
        f"analytics={analytics_s:.2f}s | ml_train({len(ml_sample):,} rows)={ml_s:.2f}s | "
        f"r2={art.metrics.get('r2')} | pairs={len(corr['top_pairs'])} | cols={desc['column_count']} | outliers={len(diag['outlier_summary'])}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark analytics & ML on large synthetic datasets.")
    parser.add_argument("--rows", type=int, default=250_000, help="Number of synthetic rows to generate.")
    args = parser.parse_args()
    run_benchmark(args.rows)
