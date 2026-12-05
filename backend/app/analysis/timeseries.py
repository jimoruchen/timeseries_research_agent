"""Core time-series analysis. All numbers here are real computations."""

from __future__ import annotations

import numpy as np
import pandas as pd

_TIME_HINTS = ("time", "date", "timestamp", "datetime", "日期", "时间")


def load_dataframe(path: str, fmt: str) -> tuple[pd.DataFrame, list[str]]:
    warnings: list[str] = []
    fmt = (fmt or "").lower()
    if fmt == "csv":
        try:
            df = pd.read_csv(path, sep=None, engine="python")
        except UnicodeDecodeError:
            df = pd.read_csv(path, sep=None, engine="python", encoding="gbk")
        except Exception:
            df = pd.read_csv(path)
    elif fmt in ("xlsx", "xls", "excel"):
        df = pd.read_excel(path, engine="openpyxl")
    elif fmt == "parquet":
        df = pd.read_parquet(path)
    elif fmt == "npz":
        data = np.load(path, allow_pickle=False)
        key = "data" if "data" in data.files else data.files[0]
        arr = np.asarray(data[key])
        if arr.ndim == 1:
            df = pd.DataFrame({key: arr})
        elif arr.ndim == 2:
            df = pd.DataFrame(arr, columns=[f"{key}_{i}" for i in range(arr.shape[1])])
        else:
            # 3D+ (time, nodes, features...): keep dimensional metadata, flatten
            # only for numeric analysis (the UI reports time/nodes/features).
            nodes = int(arr.shape[1]) if arr.ndim >= 2 else 1
            features = int(np.prod(arr.shape[2:])) if arr.ndim >= 3 else 1
            flat = arr.reshape(arr.shape[0], -1)
            df = pd.DataFrame(flat, columns=[f"n{i//features}_f{i%features}" for i in range(flat.shape[1])])
            df.attrs["source_ndim"] = int(arr.ndim)
            df.attrs["array_shape"] = [int(x) for x in arr.shape]
            df.attrs["n_nodes"] = nodes
            df.attrs["n_features"] = features
            warnings.append(
                f"3D array {arr.shape} interpreted as time×nodes×features = "
                f"{arr.shape[0]}×{nodes}×{features}"
            )
    else:
        raise ValueError(f"unsupported format: {fmt}")
    if df.empty:
        warnings.append("dataset is empty")
    return df, warnings


def _is_datetime_like(s: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(s):
        return True
    if s.dtype == object:
        try:
            parsed = pd.to_datetime(s, errors="coerce")
            return float(parsed.notna().mean()) > 0.9
        except Exception:
            return False
    return False


def detect_schema(
    df: pd.DataFrame,
    time_col: str | None = None,
    target_cols: list[str] | None = None,
) -> dict:
    cols = [str(c) for c in df.columns]
    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]

    tc = time_col
    if tc is None:
        for c in df.columns:
            lowered = str(c).lower()
            if any(h in lowered for h in _TIME_HINTS) and _is_datetime_like(df[c]):
                tc = str(c)
                break
        if tc is None:
            for c in df.columns:
                if _is_datetime_like(df[c]) and df[c].is_monotonic_increasing:
                    tc = str(c)
                    break

    if target_cols:
        targets = [str(c) for c in target_cols if str(c) in cols]
    else:
        targets = [str(c) for c in numeric if str(c) != tc]

    interval = None
    regular = True
    if tc and tc in df.columns:
        try:
            ts = pd.to_datetime(df[tc], errors="coerce").dropna().sort_values()
            if len(ts) > 2:
                diffs = ts.diff().dropna().dt.total_seconds()
                med = float(diffs.median())
                interval = med if med > 0 else None
                mean = float(diffs.mean()) or 1.0
                regular = bool(abs(float(diffs.std()) / mean) < 0.05)
        except Exception:
            pass

    schema = {
        "columns": cols,
        "dtypes": {str(c): str(df[c].dtype) for c in df.columns},
        "shape": {"rows": int(df.shape[0]), "cols": int(df.shape[1])},
        "time_col": tc,
        "target_cols": targets,
        "nodes": len(targets),
        "features": len(cols),
        "interval_seconds": None if interval is None else round(interval, 3),
        "regular": regular,
        "missing_rate": float(df.isna().mean().mean()) if df.size else 0.0,
    }

    ndim = int(df.attrs.get("source_ndim") or 0)
    if ndim >= 3:
        schema["ndim"] = ndim
        schema["array_shape"] = df.attrs.get("array_shape")
        schema["time_steps"] = int(df.shape[0])
        schema["nodes"] = int(df.attrs.get("n_nodes") or schema["nodes"])
        schema["features"] = int(df.attrs.get("n_features") or 1)
        schema["target_cols"] = []
        schema["layout"] = "time×nodes×features"

    return schema


def _numeric_frame(df: pd.DataFrame, schema: dict) -> pd.DataFrame:
    cols = [c for c in (schema.get("target_cols") or []) if c in df.columns]
    if not cols:
        cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    return df[cols].apply(pd.to_numeric, errors="coerce")


def analyze_missing(df: pd.DataFrame, schema: dict) -> dict:
    by_column = []
    for c in df.columns:
        s = df[c]
        miss = int(s.isna().sum())
        rate = float(miss / len(s)) if len(s) else 0.0
        longest = cur = 0
        for flag in s.isna().to_numpy():
            cur = cur + 1 if flag else 0
            longest = max(longest, cur)
        by_column.append(
            {"column": str(c), "missing": miss, "rate": round(rate, 4), "longest_gap": longest}
        )
    overall = float(df.isna().mean().mean()) if df.size else 0.0
    return {"overall_rate": round(overall, 4), "by_column": by_column}


def detect_outliers(df: pd.DataFrame, schema: dict, method: str = "iqr", k: float = 1.5) -> dict:
    num = _numeric_frame(df, schema)
    by_column = []
    for c in num.columns:
        s = num[c].dropna()
        if s.empty:
            continue
        if method == "zscore":
            std = s.std()
            z = (s - s.mean()) / (std if std and std > 0 else 1)
            mask = z.abs() > 3
        else:
            q1, q3 = s.quantile(0.25), s.quantile(0.75)
            iqr = q3 - q1
            mask = (s < q1 - k * iqr) | (s > q3 + k * iqr)
        indices = [int(i) for i in np.where(mask.to_numpy())[0][:20]]
        by_column.append(
            {
                "column": str(c),
                "count": int(mask.sum()),
                "rate": round(float(mask.mean()), 4),
                "indices": indices,
            }
        )
    return {"method": method, "total": int(sum(o["count"] for o in by_column)), "by_column": by_column}


def analyze_correlation(df: pd.DataFrame, schema: dict, method: str = "pearson") -> dict:
    num = _numeric_frame(df, schema).dropna(axis=1, how="all")
    if num.shape[1] < 2:
        return {"method": method, "columns": [str(c) for c in num.columns], "matrix": []}
    truncated = False
    if num.shape[1] > 20:
        num = num.iloc[:, :20]
        truncated = True
    corr = num.corr(method=method).fillna(0.0)
    matrix = [[round(float(v), 3) for v in row] for row in corr.to_numpy()]
    return {
        "method": method,
        "columns": [str(c) for c in corr.columns],
        "matrix": matrix,
        "truncated": truncated,
    }


def analyze_trend(df: pd.DataFrame, schema: dict) -> dict:
    num = _numeric_frame(df, schema)
    by_column = []
    for c in num.columns:
        s = num[c].dropna()
        if len(s) < 2:
            by_column.append({"column": str(c), "slope": None, "trend_strength": None, "direction": "n/a"})
            continue
        x = np.arange(len(s), dtype=float)
        slope = float(np.polyfit(x, s.to_numpy(dtype=float), 1)[0])
        std = float(s.std()) or 1.0
        strength = abs(slope) * len(s) / std
        by_column.append(
            {
                "column": str(c),
                "slope": round(slope, 6),
                "trend_strength": round(float(strength), 3),
                "direction": "上升" if slope > 0 else "下降",
            }
        )
    return {"by_column": by_column}


def _acf(x: np.ndarray, nlags: int) -> list[float]:
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 3:
        return []
    x = x - x.mean()
    var = float(np.dot(x, x))
    if var == 0:
        return [0.0] * min(nlags, n - 1)
    lags = min(nlags, n - 1)
    return [round(float(np.dot(x[: n - lag], x[lag:]) / var), 3) for lag in range(lags)]


def analyze_periodicity(df: pd.DataFrame, schema: dict, max_lag: int = 48) -> dict:
    num = _numeric_frame(df, schema)
    by_column = []
    for c in list(num.columns)[:6]:
        s = num[c].dropna()
        if len(s) < 8:
            continue
        values = s.to_numpy(dtype=float)
        acf = _acf(values, max_lag)
        centered = values - values.mean()
        fft = np.abs(np.fft.rfft(centered))
        freqs = np.fft.rfftfreq(len(centered))
        periods: list[float] = []
        if len(fft) > 1:
            for i in np.argsort(fft[1:])[::-1][:3] + 1:
                if freqs[i] > 0:
                    periods.append(round(float(1.0 / freqs[i]), 2))
        strength = None
        try:
            if len(values) > 48:
                from statsmodels.tsa.seasonal import STL

                res = STL(values, period=min(24, max(2, len(values) // 2)), robust=True).fit()
                var_res = float(np.var(res.resid))
                var_tot = float(np.var(res.resid + res.seasonal))
                if var_tot > 0:
                    strength = round(max(0.0, 1.0 - var_res / var_tot), 3)
        except Exception:
            strength = None
        by_column.append(
            {
                "column": str(c),
                "acf": acf,
                "dominant_periods": periods,
                "seasonality_strength": strength,
            }
        )
    return {"max_lag": max_lag, "by_column": by_column}


def analyze_stationarity(df: pd.DataFrame, schema: dict) -> dict:
    from statsmodels.tsa.stattools import adfuller, kpss

    num = _numeric_frame(df, schema)
    by_column = []
    for c in list(num.columns)[:6]:
        s = num[c].dropna()
        if len(s) < 20:
            by_column.append(
                {"column": str(c), "adf_pvalue": None, "kpss_pvalue": None, "conclusion": "样本不足"}
            )
            continue
        try:
            adf_p = float(adfuller(s.to_numpy(dtype=float), autolag="AIC")[1])
        except Exception:
            adf_p = None
        try:
            kpss_p = float(kpss(s.to_numpy(dtype=float), regression="c", nlags="auto")[1])
        except Exception:
            kpss_p = None
        conclusion = "未知"
        if adf_p is not None and kpss_p is not None:
            if adf_p < 0.05 and kpss_p > 0.05:
                conclusion = "平稳"
            elif adf_p >= 0.05 and kpss_p <= 0.05:
                conclusion = "非平稳"
            else:
                conclusion = "不确定"
        by_column.append(
            {
                "column": str(c),
                "adf_pvalue": None if adf_p is None else round(adf_p, 4),
                "kpss_pvalue": None if kpss_p is None else round(kpss_p, 4),
                "conclusion": conclusion,
            }
        )
    return {"by_column": by_column}


def analyze_all(df: pd.DataFrame, schema: dict, kinds: list[str] | None = None) -> dict:
    kinds = kinds or ["missing", "outliers", "correlation", "trend", "periodicity", "stationarity"]
    result: dict = {}
    mapping = {
        "missing": lambda: analyze_missing(df, schema),
        "outliers": lambda: detect_outliers(df, schema),
        "correlation": lambda: analyze_correlation(df, schema),
        "trend": lambda: analyze_trend(df, schema),
        "periodicity": lambda: analyze_periodicity(df, schema),
        "stationarity": lambda: analyze_stationarity(df, schema),
    }
    for kind in kinds:
        fn = mapping.get(kind)
        if not fn:
            continue
        try:
            result[kind] = {"ok": True, "data": fn()}
        except Exception as exc:  # noqa: BLE001
            result[kind] = {"ok": False, "error": str(exc)}
    return result


def _summary(df: pd.DataFrame, cols: list[str]) -> dict:
    num = df[cols].apply(pd.to_numeric, errors="coerce")
    return {
        "missing_rate": round(float(num.isna().mean().mean()), 4) if num.size else 0.0,
        "by_column": {
            str(c): {
                "mean": None if pd.isna(num[c].mean()) else round(float(num[c].mean()), 4),
                "std": None if pd.isna(num[c].std()) else round(float(num[c].std()), 4),
                "min": None if pd.isna(num[c].min()) else round(float(num[c].min()), 4),
                "max": None if pd.isna(num[c].max()) else round(float(num[c].max()), 4),
            }
            for c in num.columns
        },
    }


def _advanced_impute(num: pd.DataFrame, targets: list[str], strategy: str, params: dict) -> list[dict]:
    applied: list[dict] = []
    miss_cols = [c for c in targets if num[c].isna().any()]
    # By default process ALL missing columns. Pass max_columns>0 to cap for speed.
    limit = params.get("max_columns")
    if limit is None or int(limit) <= 0:
        adv = miss_cols
        rest = []
    else:
        lim = int(limit)
        adv = miss_cols[:lim]
        rest = miss_cols[lim:]
    for c in rest:
        num[c] = num[c].interpolate(method="linear", limit_direction="both")
        applied.append({"method": "impute", "column": str(c), "strategy": "linear_fallback"})
    if not adv:
        return applied
    try:
        from sklearn.linear_model import LinearRegression
        from sklearn.neighbors import KNeighborsRegressor
    except Exception:
        for c in adv:
            num[c] = num[c].interpolate(method="linear", limit_direction="both")
            applied.append({"method": "impute", "column": str(c), "strategy": "linear_fallback"})
        return applied
    if strategy == "xgboost":
        try:
            import xgboost  # noqa: F401
        except Exception:
            for c in adv:
                num[c] = num[c].interpolate(method="linear", limit_direction="both")
                applied.append({"method": "impute", "column": str(c), "strategy": "linear_fallback"})
            return applied

    for c in adv:
        y = num[c]
        pred_cols = [p for p in targets if p != c][:8]
        if not pred_cols:
            num[c] = y.interpolate(method="linear", limit_direction="both")
            applied.append({"method": "impute", "column": str(c), "strategy": "linear_fallback"})
            continue
        X = num[pred_cols]
        train_mask = y.notna() & X.notna().all(axis=1)
        if int(train_mask.sum()) < 8:
            num[c] = y.interpolate(method="linear", limit_direction="both")
            applied.append({"method": "impute", "column": str(c), "strategy": "linear_fallback"})
            continue
        fill_mask = y.isna() & X.notna().all(axis=1)
        try:
            if strategy == "knn":
                model = KNeighborsRegressor(n_neighbors=min(5, int(train_mask.sum())))
            elif strategy == "linear_regression":
                model = LinearRegression()
            else:
                from xgboost import XGBRegressor

                model = XGBRegressor(
                    n_estimators=80, max_depth=3, n_jobs=-1, verbosity=0, tree_method="hist"
                )
            model.fit(X.loc[train_mask].to_numpy(), y.loc[train_mask].to_numpy())
            if bool(fill_mask.any()):
                y = y.copy()
                y.loc[fill_mask] = model.predict(X.loc[fill_mask].to_numpy())
                num[c] = y
            num[c] = num[c].interpolate(method="linear", limit_direction="both")
            applied.append({"method": "impute", "column": str(c), "strategy": strategy})
        except Exception:
            num[c] = num[c].interpolate(method="linear", limit_direction="both")
            applied.append({"method": "impute", "column": str(c), "strategy": "linear_fallback"})
    return applied


def preprocess(
    df: pd.DataFrame,
    schema: dict,
    steps: list[dict],
    train_ratio: float = 0.8,
) -> tuple[pd.DataFrame, list[dict], dict, dict]:
    cols = [c for c in (schema.get("target_cols") or []) if c in df.columns]
    if not cols:
        cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    work = df.copy()
    num = work[cols].apply(pd.to_numeric, errors="coerce")
    n = len(num)
    split = max(1, int(n * train_ratio))
    before = _summary(num, cols)
    applied: list[dict] = []

    for step in steps:
        method = step.get("method")
        selected = step.get("columns") or ["*"]
        targets = cols if "*" in selected else [c for c in selected if c in cols]
        params = step.get("params") or {}

        if method == "impute":
            strategy = str(params.get("strategy", "linear"))
            if strategy in ("knn", "linear_regression", "xgboost"):
                applied.extend(_advanced_impute(num, targets, strategy, params))
            else:
                train = num.iloc[:split]
                for c in targets:
                    if strategy == "zero":
                        num[c] = num[c].fillna(0.0)
                    elif strategy == "ffill":
                        num[c] = num[c].ffill().bfill()
                    elif strategy == "bfill":
                        num[c] = num[c].bfill().ffill()
                    elif strategy == "mean":
                        mu = train[c].mean()
                        num[c] = num[c].fillna(0.0 if pd.isna(mu) else float(mu))
                    elif strategy == "median":
                        med = train[c].median()
                        num[c] = num[c].fillna(0.0 if pd.isna(med) else float(med))
                    elif strategy == "spline" and num[c].notna().sum() > 3:
                        num[c] = num[c].interpolate(
                            method="spline", order=min(3, int(params.get("order", 3))), limit_direction="both"
                        )
                    else:
                        num[c] = num[c].interpolate(method="linear", limit_direction="both")
                    applied.append({"method": "impute", "column": str(c), "strategy": strategy})

        elif method in ("clip_outliers", "clip"):
            k = float(params.get("k", 1.5))
            for c in targets:
                train = num[c].iloc[:split]
                q1, q3 = train.quantile(0.25), train.quantile(0.75)
                iqr = q3 - q1
                lo, hi = q1 - k * iqr, q3 + k * iqr
                num[c] = num[c].clip(lo, hi)
                applied.append(
                    {
                        "method": "clip_outliers",
                        "column": c,
                        "lo": None if pd.isna(lo) else round(float(lo), 4),
                        "hi": None if pd.isna(hi) else round(float(hi), 4),
                    }
                )

        elif method == "smooth":
            from scipy.signal import savgol_filter

            window = int(params.get("window", 7))
            if window % 2 == 0:
                window += 1
            for c in targets:
                arr = num[c].to_numpy(dtype=float)
                if len(arr) > window + 2 and not np.all(np.isnan(arr)):
                    filled = pd.Series(arr).interpolate(limit_direction="both").to_numpy()
                    try:
                        num[c] = savgol_filter(filled, window, min(3, window - 1))
                    except Exception:
                        pass
                applied.append({"method": "smooth", "column": c, "window": window})

        elif method == "normalize":
            strategy = params.get("strategy", "zscore")
            for c in targets:
                train = num[c].iloc[:split]
                if strategy == "minmax":
                    lo, hi = train.min(), train.max()
                    rng = (hi - lo) or 1
                    applied.append(
                        {
                            "method": "minmax",
                            "column": c,
                            "min": None if pd.isna(lo) else round(float(lo), 4),
                            "max": None if pd.isna(hi) else round(float(hi), 4),
                        }
                    )
                    num[c] = (num[c] - lo) / rng
                else:
                    mu, sd = train.mean(), train.std()
                    applied.append(
                        {
                            "method": "zscore",
                            "column": c,
                            "mean": None if pd.isna(mu) else round(float(mu), 4),
                            "std": None if pd.isna(sd) else round(float(sd), 4),
                        }
                    )
                    num[c] = (num[c] - mu) / (sd if sd and sd > 0 else 1)

        elif method == "difference":
            order = int(params.get("order", 1))
            for c in targets:
                for _ in range(order):
                    num[c] = num[c].diff()
                applied.append({"method": "difference", "column": c, "order": order})

    for c in cols:
        work[c] = num[c]
    after = _summary(work, cols)
    return work, applied, before, after
