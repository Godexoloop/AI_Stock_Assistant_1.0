"""Local DuckDB + Parquet OHLCV cache with atomic writes and TTL checks."""

from __future__ import annotations

import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from stock_lab.config import (
    CATALOG_DB_FILENAME,
    REQUIRED_OHLCV_COLUMNS,
    get_cache_dir,
    get_cache_ttl_minutes,
)
from stock_lab.exceptions import DataProviderError
from stock_lab.schemas import CacheEntryMetadata

_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9._-]+")

_PARQUET_SCHEMA = pa.schema(
    [
        ("date", pa.date32()),
        ("open", pa.float64()),
        ("high", pa.float64()),
        ("low", pa.float64()),
        ("close", pa.float64()),
        ("volume", pa.float64()),
    ]
)

_INIT_CATALOG_SQL = """
CREATE TABLE IF NOT EXISTS cache_metadata (
    symbol VARCHAR NOT NULL,
    period VARCHAR NOT NULL,
    file_path VARCHAR NOT NULL,
    bar_count BIGINT NOT NULL,
    start_date DATE,
    end_date DATE,
    hydrated_at_utc VARCHAR NOT NULL,
    PRIMARY KEY (symbol, period)
)
"""


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sanitize_token(value: str) -> str:
    """Convert a ticker symbol or period into a collision-free filename token."""
    token = value.strip().upper().replace("^", "IDX_")
    token = _SAFE_TOKEN_RE.sub("_", token)
    if not token:
        raise ValueError(f"Cannot build cache filename from empty token: {value!r}.")
    return token


def _parquet_sql_path(path: Path) -> str:
    return path.resolve().as_posix()


class OHLCVCache:
    """Stores normalized OHLCV bars as Parquet files indexed by a DuckDB catalog."""

    def __init__(
        self,
        cache_dir: Path | str | None = None,
        ttl_minutes: int | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir is not None else get_cache_dir()
        self.ttl_minutes = (
            ttl_minutes if ttl_minutes is not None else get_cache_ttl_minutes()
        )
        if self.ttl_minutes < 0:
            raise ValueError(f"ttl_minutes must be >= 0, got {self.ttl_minutes}.")
        self.catalog_path = self.cache_dir / CATALOG_DB_FILENAME

    def _entry_path(self, symbol: str, period: str) -> Path:
        safe_symbol = _sanitize_token(symbol)
        safe_period = _sanitize_token(period).lower()
        return self.cache_dir / f"{safe_symbol}__{safe_period}.parquet"

    def _connect(self) -> duckdb.DuckDBPyConnection:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(str(self.catalog_path))
        con.execute(_INIT_CATALOG_SQL)
        return con

    def _validate_df_schema(self, df: pd.DataFrame) -> pd.DataFrame:
        missing = [col for col in REQUIRED_OHLCV_COLUMNS if col not in df.columns]
        if missing:
            raise DataProviderError(
                f"Cannot cache DataFrame missing required OHLCV columns: {missing}."
            )
        ordered = df.loc[:, list(REQUIRED_OHLCV_COLUMNS)].copy()
        ordered["date"] = pd.to_datetime(ordered["date"]).dt.normalize().astype("datetime64[ns]")
        for col in REQUIRED_OHLCV_COLUMNS[1:]:
            ordered[col] = ordered[col].astype("float64")
        return ordered.sort_values("date", kind="mergesort").reset_index(drop=True)

    def _to_metadata(
        self,
        row: tuple,
        *,
        now: datetime | None = None,
    ) -> CacheEntryMetadata:
        symbol, period, file_path, bar_count, start_date, end_date, hydrated_raw = row
        hydrated_at = _ensure_utc(datetime.fromisoformat(hydrated_raw))
        current = _ensure_utc(now)
        age_seconds = max(0.0, (current - hydrated_at).total_seconds())
        file_exists = Path(file_path).is_file()
        ttl_seconds = self.ttl_minutes * 60.0
        is_fresh = file_exists and (ttl_seconds > 0 and age_seconds <= ttl_seconds)
        return CacheEntryMetadata(
            symbol=symbol,
            period=period,
            path=file_path,
            bar_count=int(bar_count),
            start_date=start_date,
            end_date=end_date,
            hydrated_at=hydrated_at,
            is_fresh=is_fresh,
            age_seconds=age_seconds,
        )

    def _read_parquet_via_duckdb(self, parquet_path: Path) -> pd.DataFrame:
        sql_path = _parquet_sql_path(parquet_path)
        with duckdb.connect(database=":memory:") as con:
            described = con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)", [sql_path]
            ).fetchall()
            actual_cols = {col_row[0].lower() for col_row in described}
            missing = [col for col in REQUIRED_OHLCV_COLUMNS if col not in actual_cols]
            if missing:
                raise DataProviderError(
                    f"Cached Parquet file {parquet_path} is missing columns: {missing}."
                )
            df = con.execute(
                """
                SELECT date, open, high, low, close, volume
                FROM read_parquet(?)
                ORDER BY date ASC
                """,
                [sql_path],
            ).df()
        df["date"] = pd.to_datetime(df["date"]).dt.normalize().astype("datetime64[ns]")
        for col in REQUIRED_OHLCV_COLUMNS[1:]:
            df[col] = df[col].astype("float64")
        return df.reset_index(drop=True)

    def put(
        self,
        symbol: str,
        period: str,
        df: pd.DataFrame,
        *,
        hydrated_at: datetime | None = None,
    ) -> CacheEntryMetadata:
        """Atomically persist normalized OHLCV data as Parquet and update DuckDB catalog."""
        clean_df = self._validate_df_schema(df)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target_path = self._entry_path(symbol, period)
        norm_symbol = symbol.strip().upper()
        norm_period = period.strip().lower()
        timestamp = _ensure_utc(hydrated_at)

        table = pa.table(
            {
                "date": pa.array(clean_df["date"].dt.date.tolist(), type=pa.date32()),
                "open": pa.array(clean_df["open"].tolist(), type=pa.float64()),
                "high": pa.array(clean_df["high"].tolist(), type=pa.float64()),
                "low": pa.array(clean_df["low"].tolist(), type=pa.float64()),
                "close": pa.array(clean_df["close"].tolist(), type=pa.float64()),
                "volume": pa.array(clean_df["volume"].tolist(), type=pa.float64()),
            },
            schema=_PARQUET_SCHEMA,
        )

        # Write to a temp file in the same directory and swap atomically.
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{target_path.stem}.",
            suffix=".tmp.parquet",
            dir=str(self.cache_dir),
        )
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            pq.write_table(table, tmp_path)
            os.replace(tmp_path, target_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

        start_date = clean_df["date"].iloc[0].date() if not clean_df.empty else None
        end_date = clean_df["date"].iloc[-1].date() if not clean_df.empty else None
        bar_count = len(clean_df)

        with self._connect() as con:
            con.execute(
                """
                INSERT INTO cache_metadata (
                    symbol, period, file_path, bar_count, start_date, end_date, hydrated_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (symbol, period) DO UPDATE SET
                    file_path = EXCLUDED.file_path,
                    bar_count = EXCLUDED.bar_count,
                    start_date = EXCLUDED.start_date,
                    end_date = EXCLUDED.end_date,
                    hydrated_at_utc = EXCLUDED.hydrated_at_utc
                """,
                [
                    norm_symbol,
                    norm_period,
                    str(target_path.resolve()),
                    bar_count,
                    start_date,
                    end_date,
                    timestamp.isoformat(),
                ],
            )

        return CacheEntryMetadata(
            symbol=norm_symbol,
            period=norm_period,
            path=str(target_path.resolve()),
            bar_count=bar_count,
            start_date=start_date,
            end_date=end_date,
            hydrated_at=timestamp,
            is_fresh=self.ttl_minutes > 0,
            age_seconds=0.0,
        )

    def inspect_entry(
        self,
        symbol: str,
        period: str,
        *,
        now: datetime | None = None,
    ) -> CacheEntryMetadata | None:
        """Return cache metadata for ``(symbol, period)`` without reading Parquet bars."""
        if not self.catalog_path.is_file():
            return None
        norm_symbol = symbol.strip().upper()
        norm_period = period.strip().lower()
        with self._connect() as con:
            row = con.execute(
                """
                SELECT symbol, period, file_path, bar_count, start_date, end_date, hydrated_at_utc
                FROM cache_metadata
                WHERE symbol = ? AND period = ?
                """,
                [norm_symbol, norm_period],
            ).fetchone()
        if row is None:
            return None
        return self._to_metadata(row, now=now)

    def list_entries(self, *, now: datetime | None = None) -> list[CacheEntryMetadata]:
        """List metadata for all cached ``(symbol, period)`` entries."""
        if not self.catalog_path.is_file():
            return []
        with self._connect() as con:
            rows = con.execute(
                """
                SELECT symbol, period, file_path, bar_count, start_date, end_date, hydrated_at_utc
                FROM cache_metadata
                ORDER BY symbol ASC, period ASC
                """
            ).fetchall()
        return [self._to_metadata(row, now=now) for row in rows]

    def get(
        self,
        symbol: str,
        period: str,
        *,
        now: datetime | None = None,
    ) -> tuple[pd.DataFrame, CacheEntryMetadata] | None:
        """Return ``(df, metadata)`` when entry exists, is valid, and within TTL."""
        meta = self.inspect_entry(symbol, period, now=now)
        if meta is None or not meta.is_fresh:
            return None
        parquet_path = Path(meta.path)
        if not parquet_path.is_file():
            return None
        df = self._read_parquet_via_duckdb(parquet_path)
        return df, meta

    def invalidate(self, symbol: str, period: str) -> bool:
        """Delete a cached entry from both disk and the DuckDB catalog."""
        meta = self.inspect_entry(symbol, period)
        norm_symbol = symbol.strip().upper()
        norm_period = period.strip().lower()
        removed = False

        if meta is not None:
            removed = True
            parquet_path = Path(meta.path)
            if parquet_path.exists():
                parquet_path.unlink(missing_ok=True)
            with self._connect() as con:
                con.execute(
                    "DELETE FROM cache_metadata WHERE symbol = ? AND period = ?",
                    [norm_symbol, norm_period],
                )
        else:
            fallback_path = self._entry_path(norm_symbol, norm_period)
            if fallback_path.exists():
                fallback_path.unlink(missing_ok=True)
                removed = True
        return removed
