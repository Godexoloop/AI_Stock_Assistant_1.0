"""Pydantic v2 data contracts for Stock Lab."""

from __future__ import annotations

from datetime import date as DateType
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Market(str, Enum):
    """Supported equity markets."""

    NSE = "NSE"
    BSE = "BSE"
    US = "US"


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

    model_config = ConfigDict(frozen=True)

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

    model_config = ConfigDict(frozen=True)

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

    model_config = ConfigDict(frozen=True)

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
