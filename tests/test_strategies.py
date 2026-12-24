"""Offline unit tests for pluggable strategy engine and registry."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from stock_lab.schemas import (
    IndicatorSnapshot,
    RiskLevel,
    SignalAssessment,
    SignalLabel,
    TrendLabel,
)
from stock_lab.strategies import (
    BaseStrategy,
    TrendRsiRiskStrategy,
    get_strategy,
    list_strategies,
    register_strategy,
)


def _dummy_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2026-01-01", periods=5),
            "close": [100.0, 101.0, 102.0, 103.0, 104.0],
        }
    )


def _bullish_snapshot(
    *,
    rsi_14: float | None = 58.0,
    annualized_volatility: float | None = 0.15,
    short_trend: TrendLabel = TrendLabel.UPTREND,
) -> IndicatorSnapshot:
    return IndicatorSnapshot(
        as_of_date=date(2026, 3, 1),
        latest_close=120.0,
        ma_short=115.0,
        ma_long=105.0,
        ma_short_window=20,
        ma_long_window=50,
        rsi_14=rsi_14,
        daily_volatility=(
            annualized_volatility / (252**0.5)
            if annualized_volatility is not None
            else None
        ),
        annualized_volatility=annualized_volatility,
        short_trend=short_trend,
        warnings=[],
    )


def test_bullish_healthy_setup_returns_buy_with_factors() -> None:
    strategy = TrendRsiRiskStrategy()
    assessment = strategy.assess_latest(_dummy_df(), _bullish_snapshot())

    assert assessment.signal == SignalLabel.BUY
    assert assessment.trend == TrendLabel.UPTREND
    assert assessment.risk_level == RiskLevel.LOW
    assert assessment.composite_score > 1.5
    assert assessment.strategy_name == "trend_rsi_risk"
    assert len(assessment.factors) >= 4
    assert "not financial advice" in assessment.disclaimer.lower()


def test_overbought_rsi_downgrades_bullish_ma_buy() -> None:
    strategy = TrendRsiRiskStrategy()
    assessment = strategy.assess_latest(
        _dummy_df(),
        _bullish_snapshot(rsi_14=78.5, annualized_volatility=0.14),
    )
    assert assessment.signal == SignalLabel.HOLD
    assert assessment.signal != SignalLabel.BUY
    assert any("overbought" in f.explanation.lower() for f in assessment.factors)


def test_high_volatility_downgrades_bullish_ma_buy() -> None:
    strategy = TrendRsiRiskStrategy()
    assessment = strategy.assess_latest(
        _dummy_df(),
        _bullish_snapshot(rsi_14=56.0, annualized_volatility=0.45),
    )
    assert assessment.signal == SignalLabel.HOLD
    assert assessment.risk_level == RiskLevel.HIGH
    assert any("high" in f.explanation.lower() for f in assessment.factors)


def test_overbought_and_high_volatility_downgrade_bullish_ma_to_avoid() -> None:
    strategy = TrendRsiRiskStrategy()
    assessment = strategy.assess_latest(
        _dummy_df(),
        _bullish_snapshot(rsi_14=82.0, annualized_volatility=0.50),
    )
    assert assessment.signal == SignalLabel.AVOID
    assert any(f.name == "Risk Gate Override" for f in assessment.factors)


def test_bearish_alignment_returns_avoid() -> None:
    strategy = TrendRsiRiskStrategy()
    snap = IndicatorSnapshot(
        as_of_date=date(2026, 3, 1),
        latest_close=85.0,
        ma_short=95.0,
        ma_long=105.0,
        ma_short_window=20,
        ma_long_window=50,
        rsi_14=42.0,
        daily_volatility=0.012,
        annualized_volatility=0.19,
        short_trend=TrendLabel.DOWNTREND,
        warnings=[],
    )
    assessment = strategy.assess_latest(_dummy_df(), snap)
    assert assessment.signal == SignalLabel.AVOID
    assert assessment.trend == TrendLabel.DOWNTREND


def test_unknown_volatility_does_not_get_treated_as_high() -> None:
    strategy = TrendRsiRiskStrategy()
    assessment = strategy.assess_latest(
        _dummy_df(),
        _bullish_snapshot(rsi_14=55.0, annualized_volatility=None),
    )
    assert assessment.risk_level == RiskLevel.UNKNOWN
    assert assessment.signal == SignalLabel.BUY


def test_registry_lookup_and_custom_plugin() -> None:
    listed = list_strategies()
    assert any(item["name"] == "trend_rsi_risk" for item in listed)

    default_strategy = get_strategy("trend_rsi_risk")
    assert isinstance(default_strategy, TrendRsiRiskStrategy)

    with pytest.raises(ValueError, match="Unknown strategy"):
        get_strategy("nonexistent_strategy")

    class _DummyAlwaysFlat(BaseStrategy):
        name = "test_always_flat"
        description = "Test plugin strategy"

        def generate_positions(self, df: pd.DataFrame) -> pd.Series:
            return pd.Series(0.0, index=df.index)

        def assess_latest(
            self, df: pd.DataFrame, snapshot: IndicatorSnapshot
        ) -> SignalAssessment:
            return SignalAssessment(
                signal=SignalLabel.HOLD,
                composite_score=0.0,
                trend=TrendLabel.SIDEWAYS,
                risk_level=RiskLevel.UNKNOWN,
                strategy_name=self.name,
                factors=[],
                disclaimer="test",
            )

    register_strategy(_DummyAlwaysFlat)
    assert isinstance(get_strategy("test_always_flat"), _DummyAlwaysFlat)
