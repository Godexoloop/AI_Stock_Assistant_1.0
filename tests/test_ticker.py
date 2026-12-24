"""Offline unit tests for ticker normalization and benchmark auto-mapping."""

from __future__ import annotations

import pytest

from stock_lab.exceptions import InvalidTickerError
from stock_lab.schemas import Market
from stock_lab.ticker import resolve_ticker


def test_bare_indian_symbol_defaults_to_nse() -> None:
    spec = resolve_ticker("tcs")
    assert spec.raw == "tcs"
    assert spec.symbol == "TCS.NS"
    assert spec.market == Market.NSE
    assert spec.benchmark_symbol == "^NSEI"
    assert spec.currency == "₹"
    assert spec.is_index is False


def test_whitespace_and_lowercase_explicit_ns_suffix() -> None:
    spec = resolve_ticker("  tcs.ns   ")
    assert spec.symbol == "TCS.NS"
    assert spec.market == Market.NSE
    assert spec.benchmark_symbol == "^NSEI"
    assert spec.currency == "₹"


def test_explicit_bo_suffix_and_respects_override_over_us_default() -> None:
    spec_bo = resolve_ticker(" reliance.bo ", default_market=Market.US)
    assert spec_bo.symbol == "RELIANCE.BO"
    assert spec_bo.market == Market.BSE
    assert spec_bo.benchmark_symbol == "^NSEI"
    assert spec_bo.currency == "₹"

    spec_ns = resolve_ticker("infy.ns", default_market=Market.US)
    assert spec_ns.symbol == "INFY.NS"
    assert spec_ns.market == Market.NSE


def test_bare_bse_default_market() -> None:
    spec = resolve_ticker("hdfcbank", default_market=Market.BSE)
    assert spec.symbol == "HDFCBANK.BO"
    assert spec.market == Market.BSE
    assert spec.benchmark_symbol == "^NSEI"
    assert spec.currency == "₹"


def test_indian_special_characters_allowed() -> None:
    spec_amp = resolve_ticker("m&m")
    assert spec_amp.symbol == "M&M.NS"

    spec_hyphen = resolve_ticker("bajaj-auto")
    assert spec_hyphen.symbol == "BAJAJ-AUTO.NS"


@pytest.mark.parametrize(
    "raw",
    [
        "TCS.NS.NS",
        "tcs.ns.ns",
        "INFY.BO.BO",
        "RELIANCE.NS.BO",
    ],
)
def test_prevents_double_suffix(raw: str) -> None:
    with pytest.raises(InvalidTickerError, match="repeated exchange suffixes"):
        resolve_ticker(raw)


def test_us_tickers_and_share_classes() -> None:
    aapl = resolve_ticker(" aapl ", default_market=Market.US)
    assert aapl.symbol == "AAPL"
    assert aapl.market == Market.US
    assert aapl.benchmark_symbol == "^GSPC"
    assert aapl.currency == "$"

    brk_dash = resolve_ticker("brk-b", default_market=Market.US)
    assert brk_dash.symbol == "BRK-B"
    assert brk_dash.market == Market.US

    brk_dot = resolve_ticker("brk.b", default_market=Market.US)
    assert brk_dot.symbol == "BRK.B"
    assert brk_dot.market == Market.US


def test_index_benchmark_auto_mapping() -> None:
    nsei = resolve_ticker("^nsei")
    assert nsei.symbol == "^NSEI"
    assert nsei.market == Market.NSE
    assert nsei.benchmark_symbol == "^NSEI"
    assert nsei.currency == "₹"
    assert nsei.is_index is True

    bsesn = resolve_ticker("^bsesn")
    assert bsesn.symbol == "^BSESN"
    assert bsesn.market == Market.BSE
    assert bsesn.benchmark_symbol == "^NSEI"
    assert bsesn.currency == "₹"
    assert bsesn.is_index is True

    gspc = resolve_ticker("^gspc", default_market=Market.NSE)
    assert gspc.symbol == "^GSPC"
    assert gspc.market == Market.US
    assert gspc.benchmark_symbol == "^GSPC"
    assert gspc.currency == "$"
    assert gspc.is_index is True


@pytest.mark.parametrize(
    "bad_input",
    [
        "",
        "   ",
        "TCS INFY",
        "TCS$",
        "TCS;DROP TABLE",
        ".NS",
        ".BO",
        "^",
        "../TCS",
        "TCS..NS",
    ],
)
def test_invalid_tickers_raise(bad_input: str) -> None:
    with pytest.raises(InvalidTickerError):
        resolve_ticker(bad_input)


def test_non_string_ticker_raises() -> None:
    with pytest.raises(InvalidTickerError):
        resolve_ticker(None)  # type: ignore[arg-type]
