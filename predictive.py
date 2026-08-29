"""
Module 4: Analytics & Predictive Modeling
-------------------------------------------
- forecast_monthly_counts(): fits a simple linear regression on monthly
  aggregated crime counts (optionally per crime_type) to forecast the
  next N months, plus a naive seasonal-average baseline for comparison.
- detect_anomalies(): flags days whose crime count deviates from the
  rolling mean by more than a z-score threshold (simple, explainable
  anomaly detection suitable for a dashboard).
- correlation_matrix(): correlation between neighborhoods' monthly crime
  counts, to spot areas that trend together.
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from config import Config
from models.database import Crime


def _monthly_frame(crime_type=None, neighborhood=None):
    q = Crime.query
    if crime_type:
        q = q.filter(Crime.crime_type == crime_type)
    if neighborhood:
        q = q.filter(Crime.neighborhood == neighborhood)
    rows = q.with_entities(Crime.date).all()
    if not rows:
        return pd.DataFrame(columns=["period", "count"])

    dates = pd.to_datetime([r[0] for r in rows])
    s = pd.Series(1, index=dates)
    monthly = s.resample("MS").sum()  # month-start frequency, fills gaps with 0 via reindex below
    full_range = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
    monthly = monthly.reindex(full_range, fill_value=0)
    df = monthly.reset_index()
    df.columns = ["period", "count"]
    return df


def forecast_monthly_counts(crime_type=None, neighborhood=None, horizon=None):
    """Linear-trend forecast of monthly crime counts for the next `horizon` months."""
    horizon = horizon or Config.FORECAST_HORIZON_MONTHS
    df = _monthly_frame(crime_type, neighborhood)

    if len(df) < 3:
        return {
            "history": df.assign(period=df["period"].dt.strftime("%Y-%m")).to_dict("records"),
            "forecast": [],
            "note": "Not enough historical data to forecast.",
        }

    X = np.arange(len(df)).reshape(-1, 1)
    y = df["count"].values

    model = LinearRegression()
    model.fit(X, y)

    future_X = np.arange(len(df), len(df) + horizon).reshape(-1, 1)
    preds = model.predict(future_X)
    preds = np.clip(preds, 0, None)  # crime counts can't be negative

    last_period = df["period"].iloc[-1]
    future_periods = pd.date_range(
        last_period + pd.DateOffset(months=1), periods=horizon, freq="MS"
    )

    trend_slope = float(model.coef_[0])
    trend_label = "increasing" if trend_slope > 0.05 else ("decreasing" if trend_slope < -0.05 else "stable")

    return {
        "history": [
            {"period": p.strftime("%Y-%m"), "count": int(c)}
            for p, c in zip(df["period"], df["count"])
        ],
        "forecast": [
            {"period": p.strftime("%Y-%m"), "predicted_count": round(float(v), 1)}
            for p, v in zip(future_periods, preds)
        ],
        "trend_slope_per_month": round(trend_slope, 3),
        "trend_label": trend_label,
    }


def detect_anomalies(crime_type=None, neighborhood=None, window=14):
    """Detect days whose crime count is a statistical outlier vs. a rolling window."""
    q = Crime.query
    if crime_type:
        q = q.filter(Crime.crime_type == crime_type)
    if neighborhood:
        q = q.filter(Crime.neighborhood == neighborhood)
    rows = q.with_entities(Crime.date).all()
    if not rows:
        return {"anomalies": [], "note": "No data available."}

    dates = pd.to_datetime([r[0] for r in rows])
    s = pd.Series(1, index=dates).resample("D").sum()
    full_range = pd.date_range(s.index.min(), s.index.max(), freq="D")
    s = s.reindex(full_range, fill_value=0)

    rolling_mean = s.rolling(window=window, min_periods=5, center=True).mean()
    rolling_std = s.rolling(window=window, min_periods=5, center=True).std().replace(0, np.nan)

    z = (s - rolling_mean) / rolling_std
    z = z.fillna(0)

    threshold = Config.ANOMALY_Z_THRESHOLD
    anomalies = z[z.abs() >= threshold]

    result = [
        {
            "date": d.strftime("%Y-%m-%d"),
            "count": int(s.loc[d]),
            "expected": round(float(rolling_mean.loc[d]), 1) if not pd.isna(rolling_mean.loc[d]) else None,
            "z_score": round(float(z.loc[d]), 2),
        }
        for d in anomalies.index
    ]
    # Most significant first, capped for dashboard display
    result.sort(key=lambda r: abs(r["z_score"]), reverse=True)
    return {"anomalies": result[:50], "threshold": threshold}


def correlation_matrix():
    """Correlation between neighborhoods' monthly crime-count series."""
    rows = Crime.query.with_entities(Crime.date, Crime.neighborhood).all()
    if not rows:
        return {"neighborhoods": [], "matrix": []}

    df = pd.DataFrame(rows, columns=["date", "neighborhood"])
    df["date"] = pd.to_datetime(df["date"])
    df["period"] = df["date"].dt.to_period("M").dt.to_timestamp()

    pivot = df.pivot_table(index="period", columns="neighborhood", aggfunc="size", fill_value=0)
    corr = pivot.corr().round(2)

    return {
        "neighborhoods": list(corr.columns),
        "matrix": corr.values.tolist(),
    }
