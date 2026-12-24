"""Central configuration constants for Stock Lab."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[2]

SUPPORTED_MARKETS: Final[tuple[str, ...]] = ("NSE", "BSE", "US")

SUPPORTED_TIMEFRAMES: Final[tuple[str, ...]] = (
    "5d",
    "1mo",
    "3mo",
    "6mo",
    "1y",
    "2y",
    "5y",
)

BENCHMARK_BY_MARKET: Final[dict[str, str]] = {
    "NSE": "^NSEI",
    "BSE": "^NSEI",
    "US": "^GSPC",
}

CURRENCY_BY_MARKET: Final[dict[str, str]] = {
    "NSE": "₹",
    "BSE": "₹",
    "US": "$",
}

RISK_FREE_RATE_BY_MARKET: Final[dict[str, float]] = {
    "NSE": 0.061,   # India 91-day T-bill benchmark (6.1%)
    "BSE": 0.061,   # India 91-day T-bill benchmark (6.1%)
    "US": 0.0445,   # US 3-month Treasury benchmark (4.45%)
}

TRADING_DAYS_PER_YEAR: Final[int] = 252
DEFAULT_RISK_FREE_RATE: Final[float] = 0.061
DEFAULT_TRANSACTION_COST_BPS: Final[float] = 10.0
DEFAULT_SLIPPAGE_BPS: Final[float] = 5.0
DEFAULT_INITIAL_CAPITAL: Final[float] = 100_000.0

LOW_VOLATILITY_THRESHOLD: Final[float] = 0.18   # 18% annualized
HIGH_VOLATILITY_THRESHOLD: Final[float] = 0.32  # 32% annualized

DISCLAIMER_TEXT: Final[str] = (
    "Educational quantitative analysis only. Past backtest performance does not "
    "guarantee future results and this output is not financial advice."
)

SUFFIX_BY_MARKET: Final[dict[str, str]] = {
    "NSE": ".NS",
    "BSE": ".BO",
    "US": "",
}

# Known Indian benchmark/index symbols so bare index resolution maps to Indian benchmarks.
INDIAN_INDEX_SYMBOLS: Final[frozenset[str]] = frozenset(
    {
        "^NSEI",
        "^NSEBANK",
        "^CNXIT",
        "^CNXFIN",
        "^CNXAUTO",
        "^CNXPHARMA",
        "^CNXFMCG",
        "^CNXMETAL",
        "^INDIAVIX",
    }
)

BSE_INDEX_SYMBOLS: Final[frozenset[str]] = frozenset({"^BSESN"})

REQUIRED_OHLCV_COLUMNS: Final[tuple[str, ...]] = (
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
)

PRICE_COLUMNS: Final[tuple[str, ...]] = ("open", "high", "low", "close")

DEFAULT_CACHE_DIR: Final[Path] = PROJECT_ROOT / "data" / "cache"
DEFAULT_CACHE_TTL_MINUTES: Final[int] = 60
DEFAULT_MARKET: Final[str] = "NSE"
CATALOG_DB_FILENAME: Final[str] = "catalog.duckdb"
DEFAULT_GEMINI_MODEL: Final[str] = "gemini-2.5-flash"
DEFAULT_CORS_ORIGINS: Final[tuple[str, ...]] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def get_cache_dir() -> Path:
    """Return configured cache directory, honoring the CACHE_DIR env var."""
    raw = os.getenv("CACHE_DIR", "").strip()
    if not raw:
        return DEFAULT_CACHE_DIR
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path


def get_cache_ttl_minutes() -> int:
    """Return configured cache TTL in minutes, honoring CACHE_TTL_MINUTES."""
    raw = os.getenv("CACHE_TTL_MINUTES", "").strip()
    if not raw:
        return DEFAULT_CACHE_TTL_MINUTES
    try:
        ttl = int(raw)
    except ValueError as exc:
        raise ValueError(
            f"CACHE_TTL_MINUTES must be a non-negative integer, got {raw!r}."
        ) from exc
    if ttl < 0:
        raise ValueError(f"CACHE_TTL_MINUTES must be >= 0, got {ttl}.")
    return ttl


def get_default_market() -> str:
    """Return configured default market, honoring the DEFAULT_MARKET env var."""
    raw = os.getenv("DEFAULT_MARKET", "").strip().upper()
    if not raw:
        return DEFAULT_MARKET
    if raw not in SUPPORTED_MARKETS:
        raise ValueError(
            f"DEFAULT_MARKET must be one of {SUPPORTED_MARKETS}, got {raw!r}."
        )
    return raw


def get_risk_free_rate(market: str) -> float:
    """Return the default annualized risk-free rate for a market code."""
    key = market.strip().upper()
    if key not in RISK_FREE_RATE_BY_MARKET:
        raise ValueError(
            f"Unsupported market {market!r}; expected one of {SUPPORTED_MARKETS}."
        )
    return RISK_FREE_RATE_BY_MARKET[key]


def get_gemini_model() -> str:
    """Return configured Gemini model name, honoring GEMINI_MODEL env var."""
    raw = os.getenv("GEMINI_MODEL", "").strip()
    return raw if raw else DEFAULT_GEMINI_MODEL


def get_gemini_api_key() -> str | None:
    """Return GEMINI_API_KEY from environment if non-empty, without logging it."""
    raw = os.getenv("GEMINI_API_KEY", "").strip()
    return raw if raw else None


def get_cors_origins() -> list[str]:
    """Return allowed CORS origins, honoring comma-separated CORS_ORIGINS env var."""
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return list(DEFAULT_CORS_ORIGINS)
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins if origins else list(DEFAULT_CORS_ORIGINS)
