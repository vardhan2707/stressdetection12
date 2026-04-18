from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline


@dataclass(frozen=True)
class ForecastResult:
    hourly: pd.DataFrame
    feature_cols: list[str]
    model: Pipeline


def _ensure_df(stress_log: list[dict] | pd.DataFrame) -> pd.DataFrame:
    if isinstance(stress_log, pd.DataFrame):
        df = stress_log.copy()
    else:
        df = pd.DataFrame(stress_log or [])
    if df.empty:
        return df
    if "timestamp" not in df.columns:
        return pd.DataFrame()
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    return df


def prepare_hourly_series(
    stress_log: list[dict] | pd.DataFrame,
    *,
    lookback_days: int = 45,
    freq: str = "1H",
) -> pd.DataFrame:
    """
    Convert irregular stress events into an hourly time series.

    Aggregation per hour:
    - use the last recorded values in the hour for numeric fields
    - keep gaps as NaN (later imputed in the model)
    """
    df = _ensure_df(stress_log)
    if df.empty:
        return df

    cutoff = df["timestamp"].max() - pd.Timedelta(days=lookback_days)
    df = df[df["timestamp"] >= cutoff].copy()

    cols = [c for c in ["hr", "rmssd", "scl", "stress_prob", "prediction"] if c in df.columns]
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df = df.set_index("timestamp").sort_index()
    hourly = df[cols].resample(freq).last()
    hourly.index = hourly.index.tz_localize(None)
    return hourly


def make_features(hourly: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    """
    Create lag/rolling features to predict stress class (0/1/2) at time t.
    Features at time t use only information from <= t-1 (via shift(1)).
    """
    if hourly.empty:
        return pd.DataFrame(), pd.Series(dtype=float), []

    df = hourly.copy()
    idx = df.index

    out = pd.DataFrame(index=idx)

    # Time features
    out["hour"] = idx.hour
    out["dow"] = idx.dayofweek
    out["is_weekend"] = (idx.dayofweek >= 5).astype(int)
    out["sin_hour"] = np.sin(2 * np.pi * out["hour"] / 24.0)
    out["cos_hour"] = np.cos(2 * np.pi * out["hour"] / 24.0)

    # Lag features
    lags = [1, 2, 3, 6, 12, 24]
    if "stress_prob" in df.columns:
        sp = df["stress_prob"].astype(float)
        for k in lags:
            out[f"sp_lag_{k}h"] = sp.shift(k)
        for win in [3, 6, 12, 24]:
            out[f"sp_roll_mean_{win}h"] = sp.shift(1).rolling(win, min_periods=1).mean()
            out[f"sp_roll_max_{win}h"] = sp.shift(1).rolling(win, min_periods=1).max()

    if "prediction" in df.columns:
        yraw = df["prediction"].astype(float)
        for k in lags:
            out[f"y_lag_{k}h"] = yraw.shift(k)

    # Optional physiology rolling means
    for sig in ["hr", "rmssd", "scl"]:
        if sig in df.columns:
            s = df[sig].astype(float)
            out[f"{sig}_roll_mean_6h"] = s.shift(1).rolling(6, min_periods=1).mean()
            out[f"{sig}_roll_mean_24h"] = s.shift(1).rolling(24, min_periods=1).mean()

    if "prediction" not in df.columns:
        return pd.DataFrame(), pd.Series(dtype=float), []
    y = df["prediction"].astype("Int64")

    feature_cols = list(out.columns)
    return out, y, feature_cols


def train_forecaster(X: pd.DataFrame, y: pd.Series) -> Pipeline:
    mask = y.notna() & y.isin([0, 1, 2])
    X_train = X.loc[mask]
    y_train = y.loc[mask].astype(int)

    model = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "rf",
                RandomForestClassifier(
                    n_estimators=350,
                    max_depth=10,
                    min_samples_leaf=2,
                    random_state=42,
                    class_weight="balanced_subsample",
                    n_jobs=-1,
                ),
            ),
        ]
    )
    model.fit(X_train, y_train)
    return model


def _tomorrow_hourly_index(now: datetime | None = None) -> pd.DatetimeIndex:
    now = now or datetime.now()
    start = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=23)
    return pd.date_range(start=start, end=end, freq="1H")


def forecast_tomorrow(hourly: pd.DataFrame, model: Pipeline, feature_cols: list[str]) -> pd.DataFrame:
    """
    Recursive forecast for tomorrow at hourly resolution.
    Uses predicted class probabilities to synthesize `stress_prob` for next steps.
    """
    if hourly.empty:
        return pd.DataFrame()

    series = hourly.copy().asfreq("1H")
    tomorrow_idx = _tomorrow_hourly_index()

    preds: list[dict] = []
    for ts in tomorrow_idx:
        if ts not in series.index:
            series.loc[ts, :] = np.nan
        series = series.sort_index()

        X_all, _, _ = make_features(series)
        x = X_all.loc[[ts], feature_cols]

        proba = None
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(x)[0]
        y_hat = int(model.predict(x)[0])

        if proba is not None and len(proba) >= 3:
            sp_hat = float((float(proba[0]) * 20.0) + (float(proba[1]) * 55.0) + (float(proba[2]) * 85.0))
            p0, p1, p2 = float(proba[0]), float(proba[1]), float(proba[2])
        else:
            sp_hat = float({0: 25.0, 1: 55.0, 2: 85.0}.get(y_hat, 55.0))
            p0 = p1 = p2 = np.nan

        series.loc[ts, "prediction"] = y_hat
        series.loc[ts, "stress_prob"] = sp_hat

        preds.append(
            {
                "timestamp": ts,
                "pred_class": y_hat,
                "pred_prob_low": p0,
                "pred_prob_moderate": p1,
                "pred_prob_high": p2,
                "pred_stress_prob": sp_hat,
            }
        )

    return pd.DataFrame(preds)


def run_tomorrow_forecast(
    stress_log: list[dict] | pd.DataFrame,
    *,
    lookback_days: int = 45,
) -> ForecastResult | None:
    hourly = prepare_hourly_series(stress_log, lookback_days=lookback_days, freq="1H")
    if hourly.empty or "prediction" not in hourly.columns:
        return None

    X, y, feature_cols = make_features(hourly)
    y_clean = y.dropna()
    if y_clean.shape[0] < 48:
        return None
    if y_clean.nunique() < 2:
        # Can't train a classifier with a single class; treat as insufficient history.
        return None

    model = train_forecaster(X, y)
    tomorrow = forecast_tomorrow(hourly, model, feature_cols)
    return ForecastResult(hourly=tomorrow, feature_cols=feature_cols, model=model)

