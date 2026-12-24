"""Deterministic, index-aligned technical indicators."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from stock_lab.config import (
    HIGH_VOLATILITY_THRESHOLD,
    LOW_VOLATILITY_THRESHOLD,
    TRADING_DAYS_PER_YEAR,
)
from stock_lab.exceptions import InsufficientDataError
from stock_lab.schemas import (
    IndicatorPoint,
    IndicatorSnapshot,
    RiskLevel,
    TrendLabel,
    sanitize_optional_float,
)


def select_ma_windows(period: str | None = None) -> tuple[int, int]:
    """Return adaptive ``(short_window, long_window)`` moving-average lengths."""
    if period is None:
        return (20, 50)
    norm = period.strip().lower()
    if norm == "5d":
        return (3, 5)
    if norm == "1mo":
        return (5, 10)
    return (20, 50)


def compute_wilder_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Compute Wilder's smoothed RSI with strict edge-case handling.

    Rules:
    - Fewer than ``period + 1`` bars returns all ``NaN`` (serialized as ``None``).
    - Positive average gain with zero average loss returns ``100.0``.
    - Zero average gain with zero average loss (flat prices) returns ``50.0``.
    - Zero average gain with positive average loss returns ``0.0``.
    """
    if period < 1:
        raise ValueError(f"RSI period must be >= 1, got {period}.")

    result = pd.Series(np.nan, index=close.index, dtype="float64", name=f"rsi_{period}")
    numeric_close = pd.to_numeric(close, errors="coerce").astype("float64")
    if len(numeric_close) < period + 1:
        return result

    delta = numeric_close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

    valid = avg_gain.notna() & avg_loss.notna()
    both_zero = valid & (avg_gain == 0.0) & (avg_loss == 0.0)
    zero_loss_only = valid & (avg_loss == 0.0) & (avg_gain > 0.0)
    zero_gain_only = valid & (avg_gain == 0.0) & (avg_loss > 0.0)
    normal = valid & (avg_gain > 0.0) & (avg_loss > 0.0)

    result.loc[both_zero] = 50.0
    result.loc[zero_loss_only] = 100.0
    result.loc[zero_gain_only] = 0.0
    if normal.any():
        rs = avg_gain.loc[normal] / avg_loss.loc[normal]
        result.loc[normal] = 100.0 - (100.0 / (1.0 + rs))
    return result


def compute_daily_volatility(returns: pd.Series) -> float | None:
    """Compute sample daily return volatility (``ddof=1``), or ``None`` if < 2 returns."""
    clean = pd.to_numeric(returns, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if len(clean) < 2:
        return None
    return sanitize_optional_float(clean.std(ddof=1))


def compute_annualized_volatility(
    daily_volatility: float | None,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> float | None:
    """Scale daily return volatility to annualized volatility via ``sqrt(252)``."""
    if daily_volatility is None or not math.isfinite(daily_volatility):
        return None
    return sanitize_optional_float(daily_volatility * math.sqrt(trading_days))


def classify_risk_level(
    annualized_volatility: float | None,
    *,
    low_threshold: float = LOW_VOLATILITY_THRESHOLD,
    high_threshold: float = HIGH_VOLATILITY_THRESHOLD,
) -> RiskLevel:
    """Classify annualized volatility into LOW / MEDIUM / HIGH / UNKNOWN."""
    if annualized_volatility is None or not math.isfinite(annualized_volatility):
        return RiskLevel.UNKNOWN
    if annualized_volatility < low_threshold:
        return RiskLevel.LOW
    if annualized_volatility < high_threshold:
        return RiskLevel.MEDIUM
    return RiskLevel.HIGH


def classify_short_trend(close: pd.Series, lookback: int = 5) -> TrendLabel:
    """Classify short-term price direction, explicitly labeling flat moves SIDEWAYS."""
    clean = pd.to_numeric(close, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if len(clean) < 2:
        return TrendLabel.INSUFFICIENT_DATA
    window = clean.tail(max(2, lookback))
    start_price = float(window.iloc[0])
    end_price = float(window.iloc[-1])
    if math.isclose(end_price, start_price, rel_tol=1e-9, abs_tol=1e-12):
        return TrendLabel.SIDEWAYS
    if end_price > start_price:
        return TrendLabel.UPTREND
    return TrendLabel.DOWNTREND


def compute_indicator_frame(
    df: pd.DataFrame,
    *,
    period: str | None = None,
    ma_short_window: int | None = None,
    ma_long_window: int | None = None,
    rsi_period: int = 14,
) -> tuple[pd.DataFrame, int, int, list[str]]:
    """Compute aligned MAs, Wilder RSI-14, and daily returns on the full index."""
    if df is None or df.empty:
        raise InsufficientDataError("Cannot compute indicators on an empty DataFrame.")
    for required in ("date", "close"):
        if required not in df.columns:
            raise ValueError(f"Indicator DataFrame missing required column: {required!r}.")

    default_short, default_long = select_ma_windows(period)
    short_w = ma_short_window if ma_short_window is not None else default_short
    long_w = ma_long_window if ma_long_window is not None else default_long
    if short_w < 1 or long_w < 1:
        raise ValueError(f"MA windows must be >= 1, got ({short_w}, {long_w}).")

    work = df.copy()
    work["date"] = pd.to_datetime(work["date"]).dt.normalize()
    work = work.sort_values("date", kind="mergesort").reset_index(drop=True)
    close = pd.to_numeric(work["close"], errors="coerce").astype("float64")
    if "volume" not in work.columns:
        work["volume"] = 0.0

    work["daily_return"] = close.pct_change()
    work["ma_short"] = close.rolling(window=short_w, min_periods=short_w).mean()
    work["ma_long"] = close.rolling(window=long_w, min_periods=long_w).mean()
    work["rsi_14"] = compute_wilder_rsi(close, period=rsi_period)

    warnings: list[str] = []
    n_bars = len(work)
    if n_bars < short_w:
        warnings.append(
            f"Only {n_bars} bar(s) available; {short_w}-day short MA is unavailable."
        )
    if n_bars < long_w:
        warnings.append(
            f"Only {n_bars} bar(s) available; {long_w}-day long MA is unavailable."
        )
    if n_bars < rsi_period + 1:
        warnings.append(
            f"Only {n_bars} bar(s) available; Wilder RSI-{rsi_period} requires at least {rsi_period + 1} bars."
        )
    if n_bars < 3:
        warnings.append(
            f"Only {n_bars} bar(s) available; volatility requires at least 3 bars."
        )

    return work, short_w, long_w, warnings


def compute_indicator_snapshot(
    df: pd.DataFrame,
    *,
    period: str | None = None,
    ma_short_window: int | None = None,
    ma_long_window: int | None = None,
    rsi_period: int = 14,
    short_trend_lookback: int = 5,
) -> tuple[pd.DataFrame, IndicatorSnapshot]:
    """Return ``(aligned_indicator_df, latest_snapshot)`` without dropping latest row."""
    ind_df, short_w, long_w, warnings = compute_indicator_frame(
        df,
        period=period,
        ma_short_window=ma_short_window,
        ma_long_window=ma_long_window,
        rsi_period=rsi_period,
    )
    latest = ind_df.iloc[-1]
    daily_vol = compute_daily_volatility(ind_df["daily_return"])
    annualized_vol = compute_annualized_volatility(daily_vol)
    short_trend = classify_short_trend(ind_df["close"], lookback=short_trend_lookback)

    as_of = latest["date"].date() if hasattr(latest["date"], "date") else latest["date"]
    snapshot = IndicatorSnapshot(
        as_of_date=as_of,
        latest_close=float(latest["close"]),
        ma_short=sanitize_optional_float(latest["ma_short"]),
        ma_long=sanitize_optional_float(latest["ma_long"]),
        ma_short_window=short_w,
        ma_long_window=long_w,
        rsi_14=sanitize_optional_float(latest["rsi_14"]),
        daily_volatility=daily_vol,
        annualized_volatility=annualized_vol,
        short_trend=short_trend,
        warnings=warnings,
    )
    return ind_df, snapshot


def build_indicator_series(ind_df: pd.DataFrame) -> list[IndicatorPoint]:
    """Convert an aligned indicator DataFrame into JSON-safe ``IndicatorPoint`` models."""
    points: list[IndicatorPoint] = []
    for row in ind_df.itertuples(index=False):
        point_date = row.date.date() if hasattr(row.date, "date") else row.date
        points.append(
            IndicatorPoint(
                date=point_date,
                close=float(row.close),
                ma_short=sanitize_optional_float(row.ma_short),
                ma_long=sanitize_optional_float(row.ma_long),
                rsi_14=sanitize_optional_float(row.rsi_14),
                volume=float(row.volume),
                daily_return=sanitize_optional_float(row.daily_return),
            )
        )
    return points
