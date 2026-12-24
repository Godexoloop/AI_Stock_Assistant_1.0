"""Offline unit tests for standardized technical indicators."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from stock_lab.indicators import (
    classify_risk_level,
    classify_short_trend,
    compute_annualized_volatility,
    compute_daily_volatility,
    compute_indicator_snapshot,
    compute_wilder_rsi,
    select_ma_windows,
)
from stock_lab.schemas import RiskLevel, TrendLabel


def _make_price_df(closes: list[float], start: str = "2026-01-01") -> pd.DataFrame:
    dates = pd.bdate_range(start=start, periods=len(closes))
    return pd.DataFrame(
        {
            "date": dates,
            "open": closes,
            "high": [c * 1.01 for c in closes],
            "low": [c * 0.99 for c in closes],
            "close": closes,
            "volume": [1000.0] * len(closes),
        }
    )


def test_select_ma_windows_by_period() -> None:
    assert select_ma_windows("5d") == (3, 5)
    assert select_ma_windows("1mo") == (5, 10)
    assert select_ma_windows("3mo") == (20, 50)
    assert select_ma_windows("1y") == (20, 50)
    assert select_ma_windows(None) == (20, 50)


def test_wilder_rsi_less_than_15_bars_returns_all_nan_and_snapshot_none() -> None:
    closes = [100.0 + i for i in range(14)]
    df = _make_price_df(closes)
    rsi = compute_wilder_rsi(df["close"], period=14)
    assert rsi.isna().all()

    _, snap = compute_indicator_snapshot(df, period="3mo")
    assert snap.rsi_14 is None
    assert any("RSI-14" in w for w in snap.warnings)


def test_wilder_rsi_all_gains_returns_100() -> None:
    closes = [100.0 + i * 2.0 for i in range(20)]
    rsi = compute_wilder_rsi(pd.Series(closes), period=14)
    assert rsi.iloc[:14].isna().all()
    assert rsi.iloc[-1] == pytest.approx(100.0)


def test_wilder_rsi_all_losses_returns_0() -> None:
    closes = [200.0 - i * 2.0 for i in range(20)]
    rsi = compute_wilder_rsi(pd.Series(closes), period=14)
    assert rsi.iloc[-1] == pytest.approx(0.0)


def test_wilder_rsi_flat_series_returns_50_and_sideways() -> None:
    closes = [150.0] * 25
    df = _make_price_df(closes)
    _, snap = compute_indicator_snapshot(df, period="1mo")
    assert snap.rsi_14 == pytest.approx(50.0)
    assert snap.short_trend == TrendLabel.SIDEWAYS
    assert snap.daily_volatility == pytest.approx(0.0)
    assert snap.annualized_volatility == pytest.approx(0.0)


def test_wilder_rsi_matches_manual_ewm_formula() -> None:
    closes = [
        44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08,
        45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64,
    ]
    s = pd.Series(closes)
    delta = s.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    loss = (-delta).clip(lower=0.0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    expected = 100.0 - (100.0 / (1.0 + gain / loss))

    actual = compute_wilder_rsi(s, period=14)
    pd.testing.assert_series_equal(actual.iloc[14:], expected.iloc[14:], check_names=False)


def test_volatility_under_3_bars_is_none_and_unknown_risk() -> None:
    df = _make_price_df([100.0, 102.0])
    _, snap = compute_indicator_snapshot(df, period="5d")
    assert snap.daily_volatility is None
    assert snap.annualized_volatility is None
    assert classify_risk_level(snap.annualized_volatility) == RiskLevel.UNKNOWN
    assert classify_risk_level(float("nan")) == RiskLevel.UNKNOWN
    assert any("volatility" in w.lower() for w in snap.warnings)


def test_annualized_volatility_scaling() -> None:
    closes = [100.0, 101.0, 100.0, 102.0, 101.0, 103.0]
    s = pd.Series(closes)
    daily_vol = compute_daily_volatility(s.pct_change())
    ann_vol = compute_annualized_volatility(daily_vol)
    assert daily_vol is not None and ann_vol is not None
    assert ann_vol == pytest.approx(daily_vol * math.sqrt(252))


def test_short_5d_series_does_not_crash_on_dropna() -> None:
    df = _make_price_df([100.0, 101.0, 102.0])
    ind_df, snap = compute_indicator_snapshot(df, period="5d")
    assert len(ind_df) == 3
    assert snap.latest_close == pytest.approx(102.0)
    assert snap.ma_short_window == 3
    assert snap.ma_short == pytest.approx(101.0)
    assert snap.ma_long_window == 5
    assert snap.ma_long is None
    assert snap.rsi_14 is None
    assert snap.short_trend == TrendLabel.UPTREND


def test_short_trend_handles_single_row_and_ties() -> None:
    assert classify_short_trend(pd.Series([100.0])) == TrendLabel.INSUFFICIENT_DATA
    assert classify_short_trend(pd.Series([100.0, 105.0, 100.0])) == TrendLabel.SIDEWAYS
    assert classify_short_trend(pd.Series([100.0, 99.0, 98.0])) == TrendLabel.DOWNTREND


def test_indicator_alignment_preserves_latest_close_date() -> None:
    closes = [100.0 + i * 0.5 for i in range(60)]
    df = _make_price_df(closes)
    ind_df, snap = compute_indicator_snapshot(df, period="3mo")
    assert snap.as_of_date == df["date"].iloc[-1].date()
    assert snap.latest_close == pytest.approx(closes[-1])
    assert snap.ma_short == pytest.approx(np.mean(closes[-20:]))
    assert snap.ma_long == pytest.approx(np.mean(closes[-50:]))
    assert len(ind_df) == len(df)
