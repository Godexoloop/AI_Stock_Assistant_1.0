"""Offline unit tests for leakage-free BacktestEngine."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from stock_lab.backtester import BacktestEngine
from stock_lab.exceptions import InsufficientDataError
from stock_lab.schemas import IndicatorSnapshot, RiskLevel, SignalAssessment, SignalLabel, TrendLabel
from stock_lab.strategies import BaseStrategy, TrendRsiRiskStrategy


def _make_ohlcv_df(closes: list[float], start: str = "2025-01-01") -> pd.DataFrame:
    dates = pd.bdate_range(start=start, periods=len(closes))
    return pd.DataFrame(
        {
            "date": dates,
            "open": closes,
            "high": [c * 1.01 for c in closes],
            "low": [c * 0.99 for c in closes],
            "close": closes,
            "volume": [10_000.0] * len(closes),
        }
    )


class _AlwaysFlatStrategy(BaseStrategy):
    name = "always_flat"
    description = "Never enters the market."

    def generate_positions(self, df: pd.DataFrame) -> pd.Series:
        return pd.Series(0.0, index=df.index)

    def assess_latest(self, df: pd.DataFrame, snapshot: IndicatorSnapshot) -> SignalAssessment:
        return SignalAssessment(
            signal=SignalLabel.HOLD,
            composite_score=0.0,
            trend=TrendLabel.SIDEWAYS,
            risk_level=RiskLevel.UNKNOWN,
            strategy_name=self.name,
            factors=[],
            disclaimer="test",
        )


class _AlternatingStrategy(BaseStrategy):
    name = "alternating"
    description = "Enters when close rises above previous close."

    def generate_positions(self, df: pd.DataFrame) -> pd.Series:
        return (df["close"] > df["close"].shift(1)).astype("float64").fillna(0.0)

    def assess_latest(self, df: pd.DataFrame, snapshot: IndicatorSnapshot) -> SignalAssessment:
        return SignalAssessment(
            signal=SignalLabel.HOLD,
            composite_score=0.0,
            trend=TrendLabel.SIDEWAYS,
            risk_level=RiskLevel.UNKNOWN,
            strategy_name=self.name,
            factors=[],
            disclaimer="test",
        )


def test_zero_lookahead_future_mutation_cannot_alter_past_signals_or_equity() -> None:
    rng = np.random.default_rng(7)
    steps = rng.normal(0.002, 0.008, size=140)
    closes = (100.0 * np.cumprod(1.0 + steps)).tolist()
    full_df = _make_ohlcv_df(closes)

    cutoff = 95
    mutated_closes = closes.copy()
    for i in range(cutoff + 1, len(mutated_closes)):
        # Extreme future shock (10x spike then crash).
        mutated_closes[i] = mutated_closes[i] * (10.0 if i % 2 == 0 else 0.1)
    mutated_df = _make_ohlcv_df(mutated_closes)

    strategy = TrendRsiRiskStrategy(ma_short_window=10, ma_long_window=25, vol_lookback=15)

    # 1. Verify raw strategy signals on 0..cutoff are bit-for-bit identical.
    pos_full = strategy.generate_positions(full_df)
    pos_mut = strategy.generate_positions(mutated_df)
    pd.testing.assert_series_equal(pos_full.iloc[: cutoff + 1], pos_mut.iloc[: cutoff + 1])

    # 2. Verify backtester equity and executed positions on 0..cutoff are bit-for-bit identical.
    engine = BacktestEngine(initial_capital=100_000.0, transaction_cost_bps=10.0, slippage_bps=5.0)
    res_full = engine.run(full_df, strategy=strategy, ticker="TEST.NS", timeframe="6mo")
    res_mut = engine.run(mutated_df, strategy=strategy, ticker="TEST.NS", timeframe="6mo")

    for i in range(cutoff + 1):
        assert res_full.equity_curve[i].position == res_mut.equity_curve[i].position
        assert res_full.equity_curve[i].strategy_equity == res_mut.equity_curve[i].strategy_equity


def test_transaction_cost_and_slippage_drag_equity() -> None:
    closes = [100.0, 102.0, 101.0, 104.0, 103.0, 106.0, 105.0, 108.0, 107.0, 110.0]
    df = _make_ohlcv_df(closes)
    strategy = _AlternatingStrategy()

    zero_cost = BacktestEngine(initial_capital=100_000.0, transaction_cost_bps=0.0, slippage_bps=0.0)
    with_cost = BacktestEngine(initial_capital=100_000.0, transaction_cost_bps=15.0, slippage_bps=10.0)

    res_zero = zero_cost.run(df, strategy=strategy, ticker="DEMO.NS", timeframe="1mo")
    res_cost = with_cost.run(df, strategy=strategy, ticker="DEMO.NS", timeframe="1mo")

    assert len(res_zero.trades) > 0
    assert res_cost.equity_curve[-1].strategy_equity < res_zero.equity_curve[-1].strategy_equity


def test_zero_trade_flat_strategy_preserves_capital() -> None:
    df = _make_ohlcv_df([100.0, 105.0, 98.0, 112.0, 95.0, 115.0])
    engine = BacktestEngine(initial_capital=50_000.0)
    res = engine.run(df, strategy=_AlwaysFlatStrategy(), ticker="FLAT.NS", timeframe="1mo")

    assert res.trades == []
    assert res.strategy_metrics.trade_count == 0
    assert res.strategy_metrics.max_drawdown == pytest.approx(0.0)
    assert res.strategy_metrics.total_return == pytest.approx(0.0)
    assert res.strategy_metrics.exposure_pct == pytest.approx(0.0)
    assert all(pt.strategy_equity == pytest.approx(50_000.0) for pt in res.equity_curve)


def test_benchmark_absent_mode_and_json_serialization_safety() -> None:
    closes = [100.0 + i * 0.4 + (0.8 if i % 3 == 0 else -0.3) for i in range(90)]
    df = _make_ohlcv_df(closes)
    engine = BacktestEngine(initial_capital=100_000.0)

    res = engine.run(
        df,
        strategy="trend_rsi_risk",
        ticker="TCS.NS",
        timeframe="6mo",
        benchmark_df=None,
    )
    assert res.benchmark_metrics is None
    assert res.strategy_metrics.beta is None
    assert res.strategy_metrics.alpha is None
    assert all(pt.benchmark_equity is None for pt in res.equity_curve)
    assert any("no benchmark" in w.lower() for w in res.warnings)

    raw_json = res.model_dump_json()
    assert "NaN" not in raw_json
    assert "Infinity" not in raw_json
    parsed = json.loads(raw_json)
    assert parsed["ticker"] == "TCS.NS"
    assert parsed["strategy_name"] == "trend_rsi_risk"


def test_benchmark_present_computes_beta_and_alpha() -> None:
    rng = np.random.default_rng(123)
    bench_rets = rng.normal(0.0005, 0.008, size=100)
    asset_rets = 1.5 * bench_rets + 0.0002
    bench_df = _make_ohlcv_df((5000.0 * np.cumprod(1.0 + bench_rets)).tolist())
    asset_df = _make_ohlcv_df((200.0 * np.cumprod(1.0 + asset_rets)).tolist())

    engine = BacktestEngine(initial_capital=100_000.0)
    res = engine.run(
        asset_df,
        strategy="trend_rsi_risk",
        ticker="AAPL",
        timeframe="6mo",
        benchmark_df=bench_df,
        benchmark_symbol="^GSPC",
        risk_free_rate=0.0445,
    )
    assert res.benchmark_metrics is not None
    assert res.buy_hold_metrics.beta == pytest.approx(1.5, abs=1e-6)
    assert res.buy_hold_metrics.alpha is not None and res.buy_hold_metrics.alpha > 0.0
    assert res.equity_curve[0].benchmark_equity == pytest.approx(100_000.0)


def test_backtester_rejects_fewer_than_2_bars() -> None:
    df = _make_ohlcv_df([100.0])
    engine = BacktestEngine()
    with pytest.raises(InsufficientDataError):
        engine.run(df)
