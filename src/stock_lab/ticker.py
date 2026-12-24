"""Ticker normalization and benchmark auto-mapping."""

from __future__ import annotations

import re

from stock_lab.config import (
    BENCHMARK_BY_MARKET,
    BSE_INDEX_SYMBOLS,
    CURRENCY_BY_MARKET,
    INDIAN_INDEX_SYMBOLS,
    SUFFIX_BY_MARKET,
)
from stock_lab.exceptions import InvalidTickerError
from stock_lab.schemas import Market, TickerSpec

_INDEX_PATTERN = re.compile(r"^\^[A-Z0-9][A-Z0-9._-]{0,19}$")
_INDIA_BASE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9&-]{0,24}$")
_US_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,15}(?:\.[A-Z0-9]{1,4})?$")
_DOUBLE_SUFFIX_PATTERN = re.compile(r"(?:\.(?:NS|BO)){2,}$")


def _build_spec(raw: str, symbol: str, market: Market, *, is_index: bool = False) -> TickerSpec:
    market_key = market.value
    return TickerSpec(
        raw=raw,
        symbol=symbol,
        market=market,
        benchmark_symbol=BENCHMARK_BY_MARKET[market_key],
        currency=CURRENCY_BY_MARKET[market_key],
        is_index=is_index,
    )


def resolve_ticker(raw: str, default_market: Market = Market.NSE) -> TickerSpec:
    """Normalize a raw ticker string into a validated ``TickerSpec``.

    Rules:
    - Trims surrounding whitespace and uppercases the symbol.
    - Rejects empty strings, internal whitespace, malformed punctuation, and
      repeated exchange suffixes such as ``TCS.NS.NS``.
    - Respects explicit ``.NS`` (NSE) and ``.BO`` (BSE) suffixes without doubling.
    - Supports index symbols starting with ``^`` and maps Indian indices to
      ``^NSEI`` and global/US indices to ``^GSPC``.
    - For bare symbols, applies ``default_market`` (``.NS`` for NSE, ``.BO`` for
      BSE, unchanged for US).
    """
    if not isinstance(raw, str):
        raise InvalidTickerError(f"Ticker must be a string, got {type(raw).__name__}.")

    if not isinstance(default_market, Market):
        try:
            default_market = Market(str(default_market).strip().upper())
        except ValueError as exc:
            raise InvalidTickerError(
                f"Unsupported default market: {default_market!r}."
            ) from exc

    cleaned = raw.strip().upper()
    if not cleaned:
        raise InvalidTickerError("Ticker symbol cannot be empty.")

    if any(ch.isspace() for ch in cleaned):
        raise InvalidTickerError(
            f"Ticker symbol cannot contain internal whitespace: {raw!r}."
        )

    if _DOUBLE_SUFFIX_PATTERN.search(cleaned):
        raise InvalidTickerError(
            f"Ticker symbol contains repeated exchange suffixes: {raw!r}."
        )

    # Index symbols (e.g., ^NSEI, ^BSESN, ^GSPC)
    if cleaned.startswith("^"):
        if not _INDEX_PATTERN.match(cleaned):
            raise InvalidTickerError(f"Malformed index symbol: {raw!r}.")
        if cleaned in BSE_INDEX_SYMBOLS:
            market = Market.BSE
        elif cleaned in INDIAN_INDEX_SYMBOLS or cleaned.startswith("^CNX"):
            market = Market.NSE
        else:
            market = Market.US
        return _build_spec(raw, cleaned, market, is_index=True)

    # Explicit NSE / BSE suffixes
    if cleaned.endswith(".NS") or cleaned.endswith(".BO"):
        suffix = cleaned[-3:]
        base = cleaned[:-3]
        if not base or not _INDIA_BASE_PATTERN.match(base):
            raise InvalidTickerError(f"Malformed exchange-qualified ticker: {raw!r}.")
        market = Market.NSE if suffix == ".NS" else Market.BSE
        return _build_spec(raw, f"{base}{suffix}", market)

    # Reject unsupported dotted suffixes outside US share-class notation
    if default_market in (Market.NSE, Market.BSE):
        if not _INDIA_BASE_PATTERN.match(cleaned):
            raise InvalidTickerError(
                f"Invalid ticker symbol {raw!r} for market {default_market.value}."
            )
        suffix = SUFFIX_BY_MARKET[default_market.value]
        return _build_spec(raw, f"{cleaned}{suffix}", default_market)

    # US / global market bare symbol (supports e.g. AAPL, BRK-B, BRK.B)
    if not _US_SYMBOL_PATTERN.match(cleaned):
        raise InvalidTickerError(
            f"Invalid ticker symbol {raw!r} for market {default_market.value}."
        )
    return _build_spec(raw, cleaned, Market.US)
