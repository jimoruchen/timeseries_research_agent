"""MCP server exposing the module-2 dataset analysis tools (stdio transport).

Run: python -m app.mcp_servers.timeseries_data.server
All results come from real computation over a registered dataset_id.
"""

from __future__ import annotations

import json
import os
import uuid

import numpy as np

from app.analysis import timeseries as ts
from app.config import settings
from app.db.engine import SessionLocal
from app.db.models import Dataset
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("timeseries-data")


def _load(dataset_id: str):
    db = SessionLocal()
    try:
        ds = db.get(Dataset, dataset_id)
        if ds is None:
            raise ValueError(f"dataset not found: {dataset_id}")
        if not ds.path or not os.path.exists(ds.path):
            raise ValueError("dataset file missing")
        df, _ = ts.load_dataframe(ds.path, ds.format)
        if len(df) > settings.analysis_max_rows:
            df = df.head(settings.analysis_max_rows)
        schema = ds.schema_json or ts.detect_schema(df)
        return df, schema
    finally:
        db.close()


@mcp.tool()
def load_dataset(dataset_id: str) -> dict:
    """Load a registered dataset and return its schema plus a short preview."""
    df, schema = _load(dataset_id)
    preview = json.loads(df.head(10).to_json(orient="records", date_format="iso", force_ascii=False))
    return {"schema": schema, "preview": preview}


@mcp.tool()
def analyze_missing(dataset_id: str) -> dict:
    """Analyze missing values: overall rate, per-column rate and longest gap."""
    df, schema = _load(dataset_id)
    return ts.analyze_missing(df, schema)


@mcp.tool()
def detect_outliers(dataset_id: str, method: str = "iqr", k: float = 1.5) -> dict:
    """Detect outliers per numeric column using IQR or Z-score."""
    df, schema = _load(dataset_id)
    return ts.detect_outliers(df, schema, method=method, k=k)


@mcp.tool()
def analyze_correlation(dataset_id: str, method: str = "pearson") -> dict:
    """Correlation matrix of numeric columns (pearson or spearman)."""
    df, schema = _load(dataset_id)
    return ts.analyze_correlation(df, schema, method=method)


@mcp.tool()
def analyze_periodicity(dataset_id: str, max_lag: int = 48) -> dict:
    """Autocorrelation, dominant periods (FFT) and seasonality strength (STL)."""
    df, schema = _load(dataset_id)
    return ts.analyze_periodicity(df, schema, max_lag=max_lag)


@mcp.tool()
def analyze_stationarity(dataset_id: str) -> dict:
    """ADF and KPSS stationarity tests with a conclusion per column."""
    df, schema = _load(dataset_id)
    return ts.analyze_stationarity(df, schema)


@mcp.tool()
def preprocess_data(dataset_id: str, steps: list[dict], train_ratio: float = 0.8) -> dict:
    """Run a preprocessing chain (params fit on train split) and return before/after stats."""
    df, schema = _load(dataset_id)
    out_df, applied, before, after = ts.preprocess(df, schema, steps, train_ratio)
    out_dir = os.path.join(settings.dataset_dir, dataset_id, "processed")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"mcp_{uuid.uuid4().hex}.csv")
    out_df.to_csv(out_path, index=True, encoding="utf-8")
    return {
        "output_path": out_path,
        "applied": applied,
        "before_stats": before,
        "after_stats": after,
    }


@mcp.tool()
def evaluate_metrics(
    y_true: list[float], y_pred: list[float], metrics: list[str] | None = None
) -> dict:
    """Compute MAE / RMSE / MAPE / R2 from aligned arrays."""
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    if yt.shape != yp.shape:
        raise ValueError("y_true and y_pred must have the same shape")
    mask = ~(np.isnan(yt) | np.isnan(yp))
    yt, yp = yt[mask], yp[mask]
    if len(yt) == 0:
        raise ValueError("no valid pairs")
    err = yt - yp
    ss_res = float(np.sum(err**2))
    ss_tot = float(np.sum((yt - yt.mean()) ** 2)) or 1.0
    with np.errstate(divide="ignore", invalid="ignore"):
        mape = float(np.nanmean(np.abs(np.where(yt == 0, np.nan, err / yt))) * 100)
    values = {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "mape": mape,
        "r2": 1.0 - ss_res / ss_tot,
    }
    if metrics:
        values = {k: v for k, v in values.items() if k in metrics}
    return {k: round(v, 6) for k, v in values.items()}


if __name__ == "__main__":
    mcp.run()
