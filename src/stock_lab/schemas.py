"""Pydantic v2 data contracts for Stock Lab."""

from __future__ import annotations

import math
from datetime import date as DateType
from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def sanitize_optional_float(value: Any) -> float | None:
    """Convert NaN, Inf, or -Inf to None so models remain strictly JSON-safe."""
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return value  # Let Pydantic raise a clear validation error.
    if not math.isfinite(numeric):
        return None
    return numeric


SafeFloat = Annotated[float | None, BeforeValidator(sanitize_optional_float)]


class Market(str, Enum):
    """Supported equity markets."""

    NSE = "NSE"
    BSE = "BSE"
    US = "US"


class SignalLabel(str, Enum):
    """Actionable signal labels emitted by strategy assessments."""

    BUY = "BUY"
    HOLD = "HOLD"
    AVOID = "AVOID"


class TrendLabel(str, Enum):
    """Directional trend classification."""

    UPTREND = "UPTREND"
    DOWNTREND = "DOWNTREND"
    SIDEWAYS = "SIDEWAYS"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class RiskLevel(str, Enum):
    """Volatility-based risk classification."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


class TickerSpec(BaseModel):
    """Normalized ticker metadata with benchmark and currency mappings."""

    model_config = ConfigDict(frozen=True)

    raw: str = Field(..., min_length=1, description="Original caller-supplied ticker string.")
    symbol: str = Field(..., min_length=1, description="Resolved Yahoo Finance ticker symbol.")
    market: Market = Field(..., description="Resolved equity market classification.")
    benchmark_symbol: str = Field(..., min_length=1, description="Mapped market benchmark ticker.")
    currency: str = Field(..., min_length=1, description="Display currency symbol.")
    is_index: bool = Field(default=False, description="True if the resolved symbol is an index.")


class OHLCVBar(BaseModel):
    """Single validated, adjusted daily OHLCV bar."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    date: DateType
    open: float = Field(..., gt=0, description="Adjusted open price.")
    high: float = Field(..., gt=0, description="Adjusted high price.")
    low: float = Field(..., gt=0, description="Adjusted low price.")
    close: float = Field(..., gt=0, description="Adjusted close price.")
    volume: float = Field(..., ge=0, description="Trading volume (0 allowed for indices).")

    @model_validator(mode="after")
    def _validate_bar_range(self) -> OHLCVBar:
        if self.high < self.low:
            raise ValueError(
                f"OHLCV bar high ({self.high}) cannot be less than low ({self.low}) on {self.date}."
            )
        return self


class CacheEntryMetadata(BaseModel):
    """Metadata describing a cached Parquet OHLCV dataset."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    symbol: str
    period: str
    path: str
    bar_count: int = Field(..., ge=0)
    start_date: DateType | None = None
    end_date: DateType | None = None
    hydrated_at: datetime
    is_fresh: bool
    age_seconds: float = Field(..., ge=0.0)


class MarketDataPayload(BaseModel):
    """Serializable market data response including cache provenance and warnings."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    ticker: TickerSpec
    period: str
    cache_hit: bool
    hydrated_at: datetime
    bar_count: int = Field(..., ge=0)
    start_date: DateType | None = None
    end_date: DateType | None = None
    bars: list[OHLCVBar] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_bar_count(self) -> MarketDataPayload:
        if self.bar_count != len(self.bars):
            raise ValueError(
                f"bar_count ({self.bar_count}) must equal len(bars) ({len(self.bars)})."
            )
        return self


class SignalFactor(BaseModel):
    """Individual contributing factor powering signal explainability."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    name: str
    impact: str
    value: SafeFloat = None
    explanation: str


class IndicatorPoint(BaseModel):
    """Single bar of aligned technical indicator outputs."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    date: DateType
    close: float
    ma_short: SafeFloat = None
    ma_long: SafeFloat = None
    rsi_14: SafeFloat = None
    volume: float
    daily_return: SafeFloat = None


class IndicatorSnapshot(BaseModel):
    """Latest aligned technical indicator values and data-quality warnings."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    as_of_date: DateType
    latest_close: float
    ma_short: SafeFloat = None
    ma_long: SafeFloat = None
    ma_short_window: int = Field(..., ge=1)
    ma_long_window: int = Field(..., ge=1)
    rsi_14: SafeFloat = None
    daily_volatility: SafeFloat = None
    annualized_volatility: SafeFloat = None
    short_trend: TrendLabel
    warnings: list[str] = Field(default_factory=list)


class SignalAssessment(BaseModel):
    """Composite strategy assessment for the latest available bar."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    signal: SignalLabel
    composite_score: float
    trend: TrendLabel
    risk_level: RiskLevel
    strategy_name: str
    factors: list[SignalFactor] = Field(default_factory=list)
    disclaimer: str


class TradeRecord(BaseModel):
    """Single simulated round-trip (or end-of-period mark-to-market) trade."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    entry_date: DateType
    exit_date: DateType
    entry_price: float = Field(..., gt=0)
    exit_price: float = Field(..., gt=0)
    gross_return: float
    net_return: float
    holding_days: int = Field(..., ge=0)
    is_open: bool = False


class RiskMetrics(BaseModel):
    """Comprehensive return, risk, benchmark-relative, and trade diagnostics."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    total_return: SafeFloat = None
    cagr: SafeFloat = None
    annualized_volatility: SafeFloat = None
    sharpe_ratio: SafeFloat = None
    sortino_ratio: SafeFloat = None
    max_drawdown: SafeFloat = None
    max_drawdown_days: int = Field(default=0, ge=0)
    calmar_ratio: SafeFloat = None
    var_95_daily: SafeFloat = None
    cvar_95_daily: SafeFloat = None
    beta: SafeFloat = None
    alpha: SafeFloat = None
    win_rate: SafeFloat = None
    profit_factor: SafeFloat = None
    trade_count: int = Field(default=0, ge=0)
    exposure_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class EquityPoint(BaseModel):
    """Single point along the aligned backtest equity and drawdown curves."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    date: DateType
    strategy_equity: float
    buy_hold_equity: float
    benchmark_equity: SafeFloat = None
    strategy_drawdown: float
    buy_hold_drawdown: float
    position: float


class BacktestResult(BaseModel):
    """Complete JSON-safe backtest report including curves, trades, and metrics."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    ticker: str
    benchmark_symbol: str | None = None
    strategy_name: str
    timeframe: str
    initial_capital: float = Field(..., gt=0)
    transaction_cost_bps: float = Field(..., ge=0)
    slippage_bps: float = Field(..., ge=0)
    risk_free_rate: float
    strategy_metrics: RiskMetrics
    buy_hold_metrics: RiskMetrics
    benchmark_metrics: RiskMetrics | None = None
    equity_curve: list[EquityPoint] = Field(default_factory=list)
    trades: list[TradeRecord] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class StrategyInfo(BaseModel):
    """Public metadata for a registered trading strategy."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    name: str
    description: str


class AnalyzeResponse(BaseModel):
    """Unified technical analysis payload returned by service and API."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    ticker: TickerSpec
    timeframe: str
    cache_hit: bool
    hydrated_at: datetime
    bar_count: int = Field(..., ge=0)
    snapshot: IndicatorSnapshot
    signal: SignalAssessment
    series: list[IndicatorPoint] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str


class BacktestRequest(BaseModel):
    """Validated parameters for executing a historical backtest."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    ticker: str = Field(..., min_length=1)
    market: Market = Market.NSE
    timeframe: str = "1y"
    strategy: str = "trend_rsi_risk"
    initial_capital: float = Field(default=100_000.0, gt=0.0)
    transaction_cost_bps: float = Field(default=10.0, ge=0.0, le=500.0)
    slippage_bps: float = Field(default=5.0, ge=0.0, le=500.0)
    risk_free_rate: float | None = Field(default=None, ge=-0.1, le=0.5)
    include_benchmark: bool = True
    force_refresh: bool = False


class BacktestResponse(BaseModel):
    """Unified backtest response including cache provenance and disclaimer."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    cache_hit: bool
    benchmark_cache_hit: bool | None = None
    result: BacktestResult
    disclaimer: str


class NarrativeRequest(BaseModel):
    """Request for deterministic or BYOK LLM narrative generation."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    analysis: AnalyzeResponse
    backtest: BacktestResult | None = None
    mode: Literal["auto", "deterministic", "llm"] = "auto"


class NarrativeResponse(BaseModel):
    """Grounded educational brief derived strictly from computed metrics."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    mode_used: Literal["deterministic", "llm"]
    model: str | None = None
    summary: str
    key_points: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    disclaimer: str


class HealthResponse(BaseModel):
    """Service readiness and runtime capability summary."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    status: str
    version: str
    markets: list[str]
    timeframes: list[str]
    strategies: list[StrategyInfo]
    cache_entries: int = Field(..., ge=0)
    env_llm_configured: bool
