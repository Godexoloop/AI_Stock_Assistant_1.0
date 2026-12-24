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
