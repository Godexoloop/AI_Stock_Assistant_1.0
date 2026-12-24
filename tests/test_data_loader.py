"""Offline unit tests for MarketDataLoader using mocked yfinance responses."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest

import stock_lab.data_loader as data_loader_module
from stock_lab.cache import OHLCVCache
from stock_lab.data_loader import MarketDataLoader, normalize_ohlcv_dataframe
from stock_lab.exceptions import DataProviderError, MarketDataNotFoundError
from stock_lab.schemas import Market


def _make_multiindex_df(
    symbol: str,
    dates: list[str],
    closes: list[float],
    volumes: list[float] | None = None,
    *,
    tz: str | None = None,
) -> pd.DataFrame:
    idx = pd.to_datetime(dates)
    if tz is not None:
        idx = idx.tz_localize(tz)
    vols = volumes if volumes is not None else [1000.0] * len(dates)
    columns = pd.MultiIndex.from_product(
        [["Open", "High", "Low", "Close", "Volume"], [symbol]]
    )
    data = {
        ("Open", symbol): [c - 1.0 for c in closes],
        ("High", symbol): [c + 2.0 for c in closes],
        ("Low", symbol): [c - 2.0 for c in closes],
        ("Close", symbol): closes,
        ("Volume", symbol): vols,
    }
    return pd.DataFrame(data, index=idx, columns=columns)


def _make_flat_df(dates: list[str], closes: list[float]) -> pd.DataFrame:
    idx = pd.to_datetime(dates)
    idx.name = "Date"
    return pd.DataFrame(
        {
            "Open": [c - 0.5 for c in closes],
            "High": [c + 1.5 for c in closes],
            "Low": [c - 1.5 for c in closes],
            "Close": closes,
            "Volume": [500.0] * len(dates),
        },
        index=idx,
    )


def test_normalize_multiindex_and_tz_aware_dates() -> None:
    raw = _make_multiindex_df(
        "TCS.NS",
        ["2026-01-05", "2026-01-06", "2026-01-07"],
        [3500.0, 3520.0, 3540.0],
        tz="Asia/Kolkata",
    )
    clean, warnings = normalize_ohlcv_dataframe(raw, "TCS.NS")
    assert warnings == []
    assert list(clean.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert clean["date"].dt.tz is None
    assert len(clean) == 3
    assert clean["close"].tolist() == [3500.0, 3520.0, 3540.0]


def test_normalize_multiindex_ticker_first_level() -> None:
    idx = pd.to_datetime(["2026-01-05", "2026-01-06"])
    columns = pd.MultiIndex.from_product(
        [["AAPL"], ["Open", "High", "Low", "Close", "Volume"]]
    )
    raw = pd.DataFrame(
        [[199.0, 202.0, 198.0, 200.0, 1000.0], [200.0, 205.0, 199.0, 204.0, 1200.0]],
        index=idx,
        columns=columns,
    )
    clean, _ = normalize_ohlcv_dataframe(raw, "AAPL")
    assert clean["close"].tolist() == [200.0, 204.0]


def test_normalize_flat_single_level_columns() -> None:
    raw = _make_flat_df(["2026-01-02", "2026-01-03"], [150.0, 152.5])
    clean, warnings = normalize_ohlcv_dataframe(raw, "AAPL")
    assert warnings == []
    assert len(clean) == 2
    assert clean["close"].tolist() == [150.0, 152.5]


@pytest.mark.parametrize("bad_raw", [None, pd.DataFrame()])
def test_none_or_empty_raises_not_found(bad_raw: pd.DataFrame | None) -> None:
    with pytest.raises(MarketDataNotFoundError):
        normalize_ohlcv_dataframe(bad_raw, "TCS.NS")


def test_missing_required_column_raises_provider_error() -> None:
    bad = pd.DataFrame(
        {"Open": [10.0], "High": [12.0], "Low": [9.0], "Close": [11.0]},
        index=pd.to_datetime(["2026-01-02"]),
    )
    with pytest.raises(DataProviderError, match="missing required columns"):
        normalize_ohlcv_dataframe(bad, "TCS.NS")


def test_unsorted_duplicate_and_invalid_rows_cleaned() -> None:
    raw = _make_flat_df(
        ["2026-01-07", "2026-01-05", "2026-01-05", "2026-01-06"],
        [107.0, 100.0, 101.0, -5.0],
    )
    clean, warnings = normalize_ohlcv_dataframe(raw, "INFY.NS")

    assert clean["date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2026-01-05",
        "2026-01-07",
    ]
    # Keeps latest duplicate (101.0) and drops negative price (-5.0)
    assert clean["close"].tolist() == [101.0, 107.0]
    joined = " ".join(warnings).lower()
    assert "non-positive" in joined
    assert "unsorted" in joined
    assert "duplicate" in joined


def test_loader_uses_monkeypatched_yfinance_and_caches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_download = MagicMock(
        return_value=_make_multiindex_df(
            "TCS.NS",
            ["2026-01-05", "2026-01-06", "2026-01-07"],
            [3500.0, 3510.0, 3525.0],
        )
    )
    monkeypatch.setattr(data_loader_module.yf, "download", fake_download)

    cache = OHLCVCache(cache_dir=tmp_path, ttl_minutes=60)
    loader = MarketDataLoader(cache=cache)
    t0 = datetime(2026, 1, 10, 9, 0, tzinfo=timezone.utc)

    # First call: cache miss -> calls yfinance.download
    df1, payload1 = loader.load_dataframe("tcs", "1mo", now=t0)
    assert payload1.cache_hit is False
    assert payload1.ticker.symbol == "TCS.NS"
    assert payload1.bar_count == 3
    assert fake_download.call_count == 1
    assert fake_download.call_args.kwargs == {
        "period": "1mo",
        "auto_adjust": True,
        "progress": False,
    }

    # Second call within TTL: cache hit -> no provider call
    df2, payload2 = loader.load_dataframe("TCS.NS", "1mo", now=t0 + timedelta(minutes=15))
    assert payload2.cache_hit is True
    assert fake_download.call_count == 1
    pd.testing.assert_frame_equal(df1, df2)

    # force_refresh=True bypasses fresh cache
    _, payload3 = loader.load_dataframe(
        "TCS.NS",
        "1mo",
        force_refresh=True,
        now=t0 + timedelta(minutes=20),
    )
    assert payload3.cache_hit is False
    assert fake_download.call_count == 2

    # Expired TTL triggers refresh automatically
    _, payload4 = loader.load_dataframe(
        "TCS.NS",
        "1mo",
        now=t0 + timedelta(minutes=90),
    )
    assert payload4.cache_hit is False
    assert fake_download.call_count == 3


def test_loader_paired_benchmark_alignment(tmp_path: Path) -> None:
    responses = {
        "AAPL": _make_flat_df(
            ["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"],
            [200.0, 202.0, 205.0, 204.0],
        ),
        "^GSPC": _make_flat_df(
            ["2026-01-05", "2026-01-06", "2026-01-08"],
            [5000.0, 5025.0, 5040.0],
        ),
    }

    def fake_downloader(symbol: str, period: str, auto_adjust: bool, progress: bool) -> pd.DataFrame:
        assert auto_adjust is True
        assert progress is False
        return responses[symbol]

    loader = MarketDataLoader(
        cache=OHLCVCache(cache_dir=tmp_path, ttl_minutes=60),
        downloader=fake_downloader,
        default_market=Market.US,
    )

    asset_df, benchmark_df = loader.load_paired("aapl", "1mo")
    assert asset_df["date"].tolist() == benchmark_df["date"].tolist()
    assert asset_df["date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2026-01-05",
        "2026-01-06",
    ]
    assert asset_df["close"].tolist() == [202.0, 205.0]
    assert benchmark_df["close"].tolist() == [5000.0, 5025.0]


def test_loader_paired_benchmark_self_does_not_refetch(tmp_path: Path) -> None:
    calls: list[str] = []

    def fake_downloader(symbol: str, period: str, auto_adjust: bool, progress: bool) -> pd.DataFrame:
        calls.append(symbol)
        return _make_flat_df(["2026-01-05", "2026-01-06"], [24000.0, 24100.0])

    loader = MarketDataLoader(
        cache=OHLCVCache(cache_dir=tmp_path, ttl_minutes=60),
        downloader=fake_downloader,
    )
    paired = loader.load_paired_with_metadata("^NSEI", "1mo")
    assert calls == ["^NSEI"]
    assert paired.asset_payload.ticker.symbol == "^NSEI"
    assert paired.benchmark_payload.ticker.symbol == "^NSEI"
    pd.testing.assert_frame_equal(paired.asset_df, paired.benchmark_df)


def test_loader_rejects_unsupported_period(tmp_path: Path) -> None:
    loader = MarketDataLoader(cache=OHLCVCache(cache_dir=tmp_path, ttl_minutes=60))
    with pytest.raises(ValueError, match="Unsupported timeframe"):
        loader.load("TCS.NS", "10d")


def test_loader_wraps_provider_exception(tmp_path: Path) -> None:
    def failing_downloader(symbol: str, period: str, auto_adjust: bool, progress: bool) -> pd.DataFrame:
        raise TimeoutError("simulated timeout")

    loader = MarketDataLoader(
        cache=OHLCVCache(cache_dir=tmp_path, ttl_minutes=60),
        downloader=failing_downloader,
    )
    with pytest.raises(DataProviderError, match="simulated timeout"):
        loader.load("TCS.NS", "1mo")
