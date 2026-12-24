"""Offline unit tests for DuckDB + Parquet OHLCVCache."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from stock_lab.cache import OHLCVCache
from stock_lab.exceptions import DataProviderError


def _sample_ohlcv_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"]),
            "open": [100.0, 102.0, 104.0],
            "high": [103.0, 105.0, 106.0],
            "low": [99.0, 101.0, 103.0],
            "close": [102.0, 104.5, 105.5],
            "volume": [1000.0, 1500.0, 1200.0],
        }
    )


def test_parquet_write_and_duckdb_read_roundtrip(tmp_path: Path) -> None:
    cache = OHLCVCache(cache_dir=tmp_path, ttl_minutes=60)
    t0 = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)
    source = _sample_ohlcv_df()

    meta_put = cache.put("TCS.NS", "1mo", source, hydrated_at=t0)
    assert meta_put.symbol == "TCS.NS"
    assert meta_put.period == "1mo"
    assert meta_put.bar_count == 3
    assert Path(meta_put.path).is_file()
    assert cache.catalog_path.is_file()

    # No lingering temp files after atomic swap.
    tmp_files = list(tmp_path.glob("*.tmp.parquet"))
    assert tmp_files == []

    result = cache.get("TCS.NS", "1mo", now=t0 + timedelta(minutes=10))
    assert result is not None
    loaded_df, meta_get = result
    assert meta_get.is_fresh is True
    assert meta_get.age_seconds == pytest.approx(600.0)
    assert list(loaded_df.columns) == ["date", "open", "high", "low", "close", "volume"]
    pd.testing.assert_frame_equal(loaded_df, source)


def test_cache_miss_and_ttl_expiration(tmp_path: Path) -> None:
    cache = OHLCVCache(cache_dir=tmp_path, ttl_minutes=30)
    t0 = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)

    # Miss before write
    assert cache.get("INFY.NS", "3mo", now=t0) is None

    cache.put("INFY.NS", "3mo", _sample_ohlcv_df(), hydrated_at=t0)

    # Hit at 29 minutes
    assert cache.get("INFY.NS", "3mo", now=t0 + timedelta(minutes=29)) is not None

    # Expired at 31 minutes
    assert cache.get("INFY.NS", "3mo", now=t0 + timedelta(minutes=31)) is None

    inspected = cache.inspect_entry("INFY.NS", "3mo", now=t0 + timedelta(minutes=31))
    assert inspected is not None
    assert inspected.is_fresh is False
    assert inspected.age_seconds == pytest.approx(31 * 60.0)


def test_index_symbol_cache_sanitization_and_invalidate(tmp_path: Path) -> None:
    cache = OHLCVCache(cache_dir=tmp_path, ttl_minutes=60)
    t0 = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)

    cache.put("^NSEI", "1y", _sample_ohlcv_df(), hydrated_at=t0)
    entries = cache.list_entries(now=t0)
    assert len(entries) == 1
    assert entries[0].symbol == "^NSEI"

    assert cache.get("^NSEI", "1y", now=t0) is not None
    assert cache.invalidate("^NSEI", "1y") is True
    assert cache.invalidate("^NSEI", "1y") is False
    assert cache.get("^NSEI", "1y", now=t0) is None


def test_put_rejects_missing_columns(tmp_path: Path) -> None:
    cache = OHLCVCache(cache_dir=tmp_path, ttl_minutes=60)
    bad_df = pd.DataFrame({"date": ["2026-01-02"], "close": [100.0]})
    with pytest.raises(DataProviderError, match="missing required OHLCV columns"):
        cache.put("TCS.NS", "1mo", bad_df)
