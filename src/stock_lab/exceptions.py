"""Typed domain exceptions for Stock Lab."""

from __future__ import annotations


class StockLabError(Exception):
    """Base exception for all Stock Lab domain errors."""


class InvalidTickerError(StockLabError):
    """Raised when a ticker symbol is empty, malformed, or unsupported."""


class MarketDataNotFoundError(StockLabError):
    """Raised when no usable market data is returned for a symbol and period."""


class DataProviderError(StockLabError):
    """Raised when an upstream market data provider fails or violates schema."""


class InsufficientDataError(StockLabError):
    """Raised when a series contains too few bars for a requested computation."""


class NarratorConfigError(StockLabError):
    """Raised when LLM narration is requested without valid API configuration."""


class NarratorUpstreamError(StockLabError):
    """Raised when the upstream LLM provider fails, times out, or returns invalid JSON."""
