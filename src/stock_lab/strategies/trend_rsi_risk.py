"""Default v1.0 Trend + Wilder RSI-14 + Volatility Risk strategy."""

from __future__ import annotations

import math

import pandas as pd

from stock_lab.config import (
    DISCLAIMER_TEXT,
    HIGH_VOLATILITY_THRESHOLD,
    LOW_VOLATILITY_THRESHOLD,
    TRADING_DAYS_PER_YEAR,
)
from stock_lab.indicators import classify_risk_level, compute_wilder_rsi
from stock_lab.schemas import (
    IndicatorSnapshot,
    RiskLevel,
    SignalAssessment,
    SignalFactor,
    SignalLabel,
    TrendLabel,
)
from stock_lab.strategies.base import BaseStrategy


class TrendRsiRiskStrategy(BaseStrategy):
    """Deterministic trend-following strategy gated by RSI-14 and volatility risk."""

    name = "trend_rsi_risk"
    description = (
        "MA trend alignment combined with Wilder RSI-14 overbought/oversold "
        "controls and annualized volatility risk downgrades."
    )

    def __init__(
        self,
        *,
        ma_short_window: int = 20,
        ma_long_window: int = 50,
        rsi_period: int = 14,
        rsi_overbought: float = 70.0,
        rsi_oversold: float = 30.0,
        low_vol_threshold: float = LOW_VOLATILITY_THRESHOLD,
        high_vol_threshold: float = HIGH_VOLATILITY_THRESHOLD,
        vol_lookback: int = 20,
    ) -> None:
        if ma_short_window < 1 or ma_long_window < 1:
            raise ValueError("MA windows must be >= 1.")
        if ma_short_window >= ma_long_window:
            raise ValueError("ma_short_window must be strictly less than ma_long_window.")
        if rsi_period < 1:
            raise ValueError("rsi_period must be >= 1.")
        if not (0.0 < rsi_oversold < rsi_overbought < 100.0):
            raise ValueError("Require 0 < rsi_oversold < rsi_overbought < 100.")
        if not (0.0 < low_vol_threshold < high_vol_threshold):
            raise ValueError("Require 0 < low_vol_threshold < high_vol_threshold.")
        if vol_lookback < 2:
            raise ValueError("vol_lookback must be >= 2.")

        self.ma_short_window = ma_short_window
        self.ma_long_window = ma_long_window
        self.rsi_period = rsi_period
        self.rsi_overbought = rsi_overbought
        self.rsi_oversold = rsi_oversold
        self.low_vol_threshold = low_vol_threshold
        self.high_vol_threshold = high_vol_threshold
        self.vol_lookback = vol_lookback

    def generate_positions(self, df: pd.DataFrame) -> pd.Series:
        """Compute strictly causal binary target positions (0.0 flat / 1.0 long)."""
        if "close" not in df.columns:
            raise ValueError("Input DataFrame must contain a 'close' column.")

        close = pd.to_numeric(df["close"], errors="coerce").astype("float64")
        ma_short = close.rolling(
            window=self.ma_short_window, min_periods=self.ma_short_window
        ).mean()
        ma_long = close.rolling(
            window=self.ma_long_window, min_periods=self.ma_long_window
        ).mean()
        rsi = compute_wilder_rsi(close, period=self.rsi_period)
        daily_ret = close.pct_change()
        ann_vol = (
            daily_ret.rolling(window=self.vol_lookback, min_periods=self.vol_lookback).std(ddof=1)
            * math.sqrt(TRADING_DAYS_PER_YEAR)
        )

        # All conditions are evaluated purely on bar t (zero lookahead).
        bullish_ma = (close > ma_short) & (ma_short > ma_long)
        not_overbought = rsi.isna() | (rsi <= self.rsi_overbought)
        not_high_risk = ann_vol.isna() | (ann_vol < self.high_vol_threshold)

        active_long = bullish_ma & not_overbought & not_high_risk
        return active_long.astype("float64").rename("position")

    def assess_latest(
        self,
        df: pd.DataFrame,
        snapshot: IndicatorSnapshot,
    ) -> SignalAssessment:
        """Score latest indicators and apply explicit RSI/risk downgrade gates."""
        del df  # All causal latest features come strictly from IndicatorSnapshot.
        factors: list[SignalFactor] = []
        score = 0.0

        # 1. Moving-average trend alignment
        if snapshot.ma_short is None or snapshot.ma_long is None:
            trend = TrendLabel.INSUFFICIENT_DATA
            factors.append(
                SignalFactor(
                    name="MA Trend Alignment",
                    impact="neutral",
                    value=None,
                    explanation=(
                        f"Insufficient history for MA({snapshot.ma_short_window})/"
                        f"MA({snapshot.ma_long_window}) alignment."
                    ),
                )
            )
        elif snapshot.latest_close > snapshot.ma_short > snapshot.ma_long:
            trend = TrendLabel.UPTREND
            score += 2.0
            factors.append(
                SignalFactor(
                    name="MA Trend Alignment",
                    impact="bullish",
                    value=round((snapshot.ma_short - snapshot.ma_long) / snapshot.ma_long, 4),
                    explanation=(
                        f"Close ({snapshot.latest_close:.2f}) > MA{snapshot.ma_short_window} "
                        f"({snapshot.ma_short:.2f}) > MA{snapshot.ma_long_window} "
                        f"({snapshot.ma_long:.2f})."
                    ),
                )
            )
        elif snapshot.latest_close < snapshot.ma_short < snapshot.ma_long:
            trend = TrendLabel.DOWNTREND
            score -= 2.0
            factors.append(
                SignalFactor(
                    name="MA Trend Alignment",
                    impact="bearish",
                    value=round((snapshot.ma_short - snapshot.ma_long) / snapshot.ma_long, 4),
                    explanation=(
                        f"Close ({snapshot.latest_close:.2f}) < MA{snapshot.ma_short_window} "
                        f"({snapshot.ma_short:.2f}) < MA{snapshot.ma_long_window} "
                        f"({snapshot.ma_long:.2f})."
                    ),
                )
            )
        else:
            trend = TrendLabel.SIDEWAYS
            factors.append(
                SignalFactor(
                    name="MA Trend Alignment",
                    impact="neutral",
                    value=round((snapshot.ma_short - snapshot.ma_long) / snapshot.ma_long, 4),
                    explanation=(
                        f"Mixed alignment between Close ({snapshot.latest_close:.2f}), "
                        f"MA{snapshot.ma_short_window} ({snapshot.ma_short:.2f}), and "
                        f"MA{snapshot.ma_long_window} ({snapshot.ma_long:.2f})."
                    ),
                )
            )

        # 2. Short-term momentum (5-bar direction)
        if snapshot.short_trend == TrendLabel.UPTREND:
            score += 0.5
            factors.append(
                SignalFactor(
                    name="Short-Term Momentum",
                    impact="bullish",
                    value=0.5,
                    explanation="Recent 5-bar price trajectory is upward.",
                )
            )
        elif snapshot.short_trend == TrendLabel.DOWNTREND:
            score -= 0.5
            factors.append(
                SignalFactor(
                    name="Short-Term Momentum",
                    impact="bearish",
                    value=-0.5,
                    explanation="Recent 5-bar price trajectory is downward.",
                )
            )
        else:
            factors.append(
                SignalFactor(
                    name="Short-Term Momentum",
                    impact="neutral",
                    value=0.0,
                    explanation=f"Recent 5-bar trend is {snapshot.short_trend.value.lower()}.",
                )
            )

        # 3. Wilder RSI-14
        is_overbought = (
            snapshot.rsi_14 is not None and snapshot.rsi_14 > self.rsi_overbought
        )
        is_oversold = (
            snapshot.rsi_14 is not None and snapshot.rsi_14 < self.rsi_oversold
        )

        if snapshot.rsi_14 is None:
            factors.append(
                SignalFactor(
                    name="Wilder RSI-14",
                    impact="neutral",
                    value=None,
                    explanation="RSI-14 unavailable (requires at least 15 bars).",
                )
            )
        elif is_overbought:
            score -= 1.5
            factors.append(
                SignalFactor(
                    name="Wilder RSI-14",
                    impact="caution",
                    value=round(snapshot.rsi_14, 2),
                    explanation=(
                        f"RSI-14 is {snapshot.rsi_14:.1f} (> {self.rsi_overbought:.0f} overbought); "
                        "penalizes bullish entry risk."
                    ),
                )
            )
        elif is_oversold:
            score += 0.75
            factors.append(
                SignalFactor(
                    name="Wilder RSI-14",
                    impact="bullish",
                    value=round(snapshot.rsi_14, 2),
                    explanation=(
                        f"RSI-14 is {snapshot.rsi_14:.1f} (< {self.rsi_oversold:.0f} oversold); "
                        "potential mean-reversion support."
                    ),
                )
            )
        elif snapshot.rsi_14 >= 50.0:
            score += 0.25
            factors.append(
                SignalFactor(
                    name="Wilder RSI-14",
                    impact="neutral",
                    value=round(snapshot.rsi_14, 2),
                    explanation=f"RSI-14 is {snapshot.rsi_14:.1f} (healthy positive momentum).",
                )
            )
        else:
            score -= 0.25
            factors.append(
                SignalFactor(
                    name="Wilder RSI-14",
                    impact="neutral",
                    value=round(snapshot.rsi_14, 2),
                    explanation=f"RSI-14 is {snapshot.rsi_14:.1f} (soft momentum below 50).",
                )
            )

        # 4. Annualized volatility risk
        risk_level = classify_risk_level(
            snapshot.annualized_volatility,
            low_threshold=self.low_vol_threshold,
            high_threshold=self.high_vol_threshold,
        )
        is_high_risk = risk_level == RiskLevel.HIGH

        if risk_level == RiskLevel.UNKNOWN:
            factors.append(
                SignalFactor(
                    name="Volatility Risk",
                    impact="neutral",
                    value=None,
                    explanation="Volatility unavailable due to insufficient bars; risk marked UNKNOWN.",
                )
            )
        elif risk_level == RiskLevel.LOW:
            score += 0.5
            factors.append(
                SignalFactor(
                    name="Volatility Risk",
                    impact="bullish",
                    value=round(snapshot.annualized_volatility or 0.0, 4),
                    explanation=(
                        f"Annualized volatility is {(snapshot.annualized_volatility or 0.0) * 100:.1f}% "
                        f"(< {self.low_vol_threshold * 100:.0f}%, LOW risk)."
                    ),
                )
            )
        elif risk_level == RiskLevel.MEDIUM:
            factors.append(
                SignalFactor(
                    name="Volatility Risk",
                    impact="neutral",
                    value=round(snapshot.annualized_volatility or 0.0, 4),
                    explanation=(
                        f"Annualized volatility is {(snapshot.annualized_volatility or 0.0) * 100:.1f}% "
                        "(MEDIUM risk)."
                    ),
                )
            )
        else:
            score -= 1.5
            factors.append(
                SignalFactor(
                    name="Volatility Risk",
                    impact="caution",
                    value=round(snapshot.annualized_volatility or 0.0, 4),
                    explanation=(
                        f"Annualized volatility is {(snapshot.annualized_volatility or 0.0) * 100:.1f}% "
                        f"(>= {self.high_vol_threshold * 100:.0f}%, HIGH risk); penalizes entry."
                    ),
                )
            )

        # Raw label from composite score
        if score >= 1.5:
            signal = SignalLabel.BUY
        elif score <= -1.5:
            signal = SignalLabel.AVOID
        else:
            signal = SignalLabel.HOLD

        # Hard safety gates: never issue BUY under overbought RSI or HIGH volatility.
        if trend == TrendLabel.UPTREND and is_overbought and is_high_risk:
            signal = SignalLabel.AVOID
            factors.append(
                SignalFactor(
                    name="Risk Gate Override",
                    impact="bearish",
                    value=round(score, 2),
                    explanation=(
                        "Bullish MA trend downgraded to AVOID because both RSI-14 is "
                        "overbought and annualized volatility is HIGH."
                    ),
                )
            )
        elif signal == SignalLabel.BUY and (is_overbought or is_high_risk):
            signal = SignalLabel.HOLD
            reason = (
                "overbought RSI-14"
                if is_overbought
                else "HIGH annualized volatility"
            )
            factors.append(
                SignalFactor(
                    name="Risk Gate Override",
                    impact="caution",
                    value=round(score, 2),
                    explanation=f"BUY downgraded to HOLD due to {reason}.",
                )
            )

        return SignalAssessment(
            signal=signal,
            composite_score=round(score, 2),
            trend=trend,
            risk_level=risk_level,
            strategy_name=self.name,
            factors=factors,
            disclaimer=DISCLAIMER_TEXT,
        )
