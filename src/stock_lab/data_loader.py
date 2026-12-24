"""Resilient market data loader backed by yfinance and DuckDB/Parquet caching."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

from stock_lab.cache import OHLCVCache
from stock_lab.config import PRICE_COLUMNS, REQUIRED_OHLCV_COLUMNS, SUPPORTED_TIMEFRAMES
from stock_lab.exceptions import (
    DataProviderError,
    MarketDataNotFoundError,
    StockLabError,
)
from stock_lab.schemas import Market, MarketDataPayload, OHLCVBar, TickerSpec
from stock_lab.ticker import resolve_ticker


@dataclass(frozen=True)
class PairedMarketData:
    """Aligned asset and benchmark OHLCV DataFrames with provenance metadata."""

    asset_df: pd.DataFrame
    benchmark_df: pd.DataFrame
    asset_payload: MarketDataPayload
    benchmark_payload: MarketDataPayload


def _validate_period(period: str) -> str:
    if not isinstance(period, str):
        raise ValueError(f"Period must be a string, got {type(period).__name__}.")
    norm = period.strip().lower()
    if norm not in SUPPORTED_TIMEFRAMES:
        raise ValueError(
            f"Unsupported timeframe {period!r}. Choose from {SUPPORTED_TIMEFRAMES}."
        )
    return norm


def _flatten_multiindex(raw_df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Extract a single ticker's flat OHLCV frame from a MultiIndex DataFrame."""
    symbol_upper = symbol.upper()
    cols = raw_df.columns
    if cols.nlevels != 2:
        raise DataProviderError(
            f"Unexpected MultiIndex column depth ({cols.nlevels}) for {symbol}."
        )

    level0_upper = [str(v).upper() for v in cols.get_level_values(0)]
    level1_upper = [str(v).upper() for v in cols.get_level_values(1)]

    if symbol_upper in level1_upper:
        mask = [val == symbol_upper for val in level1_upper]
        sliced = raw_df.loc[:, mask].copy()
        sliced.columns = sliced.columns.droplevel(1)
        return sliced

    if symbol_upper in level0_upper:
        mask = [val == symbol_upper for val in level0_upper]
        sliced = raw_df.loc[:, mask].copy()
        sliced.columns = sliced.columns.droplevel(0)
        return sliced

    raise MarketDataNotFoundError(
        f"Ticker {symbol!r} not present in MultiIndex response columns."
    )


def _extract_date_column(df: pd.DataFrame) -> pd.DataFrame:
    """Move date/datetime index into an explicit ``date`` column when needed."""
    normalized_cols = {str(col).strip().lower(): col for col in df.columns}
    if "date" in normalized_cols:
        return df
    if "datetime" in normalized_cols:
        return df.rename(columns={normalized_cols["datetime"]: "date"})

    # Promote the index into a column.
    reset_df = df.reset_index()
    first_col = reset_df.columns[0]
    first_col_norm = str(first_col).strip().lower()
    if first_col_norm in ("date", "datetime", "index", ""):
        return reset_df.rename(columns={first_col: "date"})
    return reset_df.rename(columns={first_col: "date"})


def normalize_ohlcv_dataframe(
    raw_df: pd.DataFrame | None,
    symbol: str,
) -> tuple[pd.DataFrame, list[str]]:
    """Validate and normalize a raw provider OHLCV DataFrame.

    Handles both MultiIndex columns (yfinance >= 1.x) and flat single-level
    columns (older releases). Returns ``(clean_df, warnings)`` where ``clean_df``
    contains columns ``date, open, high, low, close, volume`` sorted ascending.
    """
    if raw_df is None or raw_df.empty:
        raise MarketDataNotFoundError(f"No market data returned for {symbol!r}.")

    warnings: list[str] = []

    if isinstance(raw_df.columns, pd.MultiIndex):
        df = _flatten_multiindex(raw_df, symbol)
    else:
        df = raw_df.copy()

    df = _extract_date_column(df)
    df.columns = [str(col).strip().lower() for col in df.columns]

    # Guard against duplicated column names after lowercasing/flattening
    if df.columns.duplicated().any():
        warnings.append("Duplicate column labels encountered; kept first occurrence.")
        df = df.loc[:, ~df.columns.duplicated(keep="first")]

    missing = [col for col in REQUIRED_OHLCV_COLUMNS if col not in df.columns]
    if missing:
        raise DataProviderError(
            f"Market data for {symbol!r} is missing required columns: {missing}."
        )

    clean = df.loc[:, list(REQUIRED_OHLCV_COLUMNS)].copy()

    # Parse dates, normalize timezone-aware timestamps to UTC naive midnight.
    parsed_dates = pd.to_datetime(clean["date"], errors="coerce")
    if isinstance(parsed_dates.dtype, pd.DatetimeTZDtype):
        parsed_dates = parsed_dates.dt.tz_convert("UTC").dt.tz_localize(None)
    elif parsed_dates.dtype == object:
        # Handle mixed tz-aware object series safely.
        parsed_dates = pd.to_datetime(clean["date"], errors="coerce", utc=True).dt.tz_localize(None)
    clean["date"] = parsed_dates.dt.normalize().astype("datetime64[ns]")

    invalid_date_count = int(clean["date"].isna().sum())
    if invalid_date_count > 0:
        warnings.append(f"Dropped {invalid_date_count} row(s) with unparseable dates.")
        clean = clean.dropna(subset=["date"])

    # Convert OHLCV columns to numeric floats and reject non-finite values.
    for col in REQUIRED_OHLCV_COLUMNS[1:]:
        clean[col] = pd.to_numeric(clean[col], errors="coerce").astype("float64")
        clean.loc[~np.isfinite(clean[col]), col] = np.nan

    nan_ohlcv_mask = clean.loc[:, list(REQUIRED_OHLCV_COLUMNS[1:])].isna().any(axis=1)
    nan_ohlcv_count = int(nan_ohlcv_mask.sum())
    if nan_ohlcv_count > 0:
        warnings.append(f"Dropped {nan_ohlcv_count} row(s) with missing/non-finite OHLCV values.")
        clean = clean.loc[~nan_ohlcv_mask]

    # Positive price and non-negative volume sanity checks.
    non_positive_price_mask = (clean.loc[:, list(PRICE_COLUMNS)] <= 0).any(axis=1)
    non_positive_price_count = int(non_positive_price_mask.sum())
    if non_positive_price_count > 0:
        warnings.append(
            f"Dropped {non_positive_price_count} row(s) with non-positive OHLC prices."
        )
        clean = clean.loc[~non_positive_price_mask]

    negative_volume_mask = clean["volume"] < 0
    negative_volume_count = int(negative_volume_mask.sum())
    if negative_volume_count > 0:
        warnings.append(f"Dropped {negative_volume_count} row(s) with negative volume.")
        clean = clean.loc[~negative_volume_mask]

    inverted_range_mask = clean["high"] < clean["low"]
    inverted_range_count = int(inverted_range_mask.sum())
    if inverted_range_count > 0:
        warnings.append(
            f"Dropped {inverted_range_count} row(s) where high < low."
        )
        clean = clean.loc[~inverted_range_mask]

    if clean.empty:
        raise MarketDataNotFoundError(
            f"No valid OHLCV bars remained after normalization for {symbol!r}."
        )

    # Sort chronologically and deduplicate by date (keep latest row).
    was_unsorted = not clean["date"].is_monotonic_increasing
    if was_unsorted:
        warnings.append("Input bars were unsorted; sorted chronologically ascending.")
    clean = clean.sort_values("date", kind="mergesort")

    dup_count = int(clean["date"].duplicated(keep="last").sum())
    if dup_count > 0:
        warnings.append(
            f"Dropped {dup_count} duplicate date bar(s); kept latest occurrence."
        )
        clean = clean.drop_duplicates(subset=["date"], keep="last")

    clean = clean.reset_index(drop=True)
    return clean, warnings


def dataframe_to_bars(df: pd.DataFrame) -> list[OHLCVBar]:
    """Convert a normalized OHLCV DataFrame into validated Pydantic ``OHLCVBar`` objects."""
    return [
        OHLCVBar(
            date=row.date.date() if hasattr(row.date, "date") else row.date,
            open=float(row.open),
            high=float(row.high),
            low=float(row.low),
            close=float(row.close),
            volume=float(row.volume),
        )
        for row in df.itertuples(index=False)
    ]


class MarketDataLoader:
    """Loads, validates, caches, and aligns OHLCV market data."""

    def __init__(
        self,
        cache: OHLCVCache | None = None,
        downloader: Callable[..., pd.DataFrame | None] | None = None,
        default_market: Market = Market.NSE,
    ) -> None:
        self.cache = cache if cache is not None else OHLCVCache()
        self._downloader = downloader
        self.default_market = default_market

    def _fetch_raw(self, symbol: str, period: str) -> pd.DataFrame | None:
        download_fn = self._downloader if self._downloader is not None else yf.download
        try:
            return download_fn(
                symbol,
                period=period,
                auto_adjust=True,
                progress=False,
            )
        except StockLabError:
            raise
        except Exception as exc:
            raise DataProviderError(
                f"Failed to fetch market data for {symbol!r} ({period}): {exc}"
            ) from exc

    def _build_payload(
        self,
        ticker: TickerSpec,
        period: str,
        df: pd.DataFrame,
        *,
        cache_hit: bool,
        hydrated_at: datetime,
        warnings: list[str],
    ) -> MarketDataPayload:
        bars = dataframe_to_bars(df)
        return MarketDataPayload(
            ticker=ticker,
            period=period,
            cache_hit=cache_hit,
            hydrated_at=hydrated_at,
            bar_count=len(bars),
            start_date=bars[0].date if bars else None,
            end_date=bars[-1].date if bars else None,
            bars=bars,
            warnings=warnings,
        )

    def load_dataframe(
        self,
        raw_ticker: str,
        period: str,
        *,
        default_market: Market | None = None,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> tuple[pd.DataFrame, MarketDataPayload]:
        """Return ``(normalized_df, payload)`` using the cache when fresh."""
        market = default_market if default_market is not None else self.default_market
        ticker = resolve_ticker(raw_ticker, default_market=market)
        norm_period = _validate_period(period)

        if not force_refresh:
            cached = self.cache.get(ticker.symbol, norm_period, now=now)
            if cached is not None:
                cached_df, meta = cached
                payload = self._build_payload(
                    ticker=ticker,
                    period=norm_period,
                    df=cached_df,
                    cache_hit=True,
                    hydrated_at=meta.hydrated_at,
                    warnings=[],
                )
                return cached_df, payload

        raw_df = self._fetch_raw(ticker.symbol, norm_period)
        clean_df, warnings = normalize_ohlcv_dataframe(raw_df, ticker.symbol)
        hydrated_at = now if now is not None else datetime.now(timezone.utc)
        meta = self.cache.put(
            ticker.symbol,
            norm_period,
            clean_df,
            hydrated_at=hydrated_at,
        )
        payload = self._build_payload(
            ticker=ticker,
            period=norm_period,
            df=clean_df,
            cache_hit=False,
            hydrated_at=meta.hydrated_at,
            warnings=warnings,
        )
        return clean_df, payload

    def load(
        self,
        raw_ticker: str,
        period: str,
        *,
        default_market: Market | None = None,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> MarketDataPayload:
        """Load and return a JSON-serializable ``MarketDataPayload``."""
        _, payload = self.load_dataframe(
            raw_ticker,
            period,
            default_market=default_market,
            force_refresh=force_refresh,
            now=now,
        )
        return payload

    def load_paired_with_metadata(
        self,
        raw_ticker: str,
        period: str,
        *,
        default_market: Market | None = None,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> PairedMarketData:
        """Fetch asset and its auto-mapped benchmark, aligned on common trading dates."""
        asset_df, asset_payload = self.load_dataframe(
            raw_ticker,
            period,
            default_market=default_market,
            force_refresh=force_refresh,
            now=now,
        )
        benchmark_symbol = asset_payload.ticker.benchmark_symbol

        if asset_payload.ticker.symbol == benchmark_symbol:
            return PairedMarketData(
                asset_df=asset_df.copy(),
                benchmark_df=asset_df.copy(),
                asset_payload=asset_payload,
                benchmark_payload=asset_payload,
            )

        benchmark_market = asset_payload.ticker.market
        benchmark_df, benchmark_payload = self.load_dataframe(
            benchmark_symbol,
            period,
            default_market=benchmark_market,
            force_refresh=force_refresh,
            now=now,
        )

        common_dates = sorted(set(asset_df["date"]).intersection(set(benchmark_df["date"])))
        if not common_dates:
            raise MarketDataNotFoundError(
                f"No overlapping trading dates between {asset_payload.ticker.symbol!r} "
                f"and benchmark {benchmark_symbol!r} for period {asset_payload.period!r}."
            )

        aligned_asset = (
            asset_df.loc[asset_df["date"].isin(common_dates)]
            .sort_values("date", kind="mergesort")
            .reset_index(drop=True)
        )
        aligned_benchmark = (
            benchmark_df.loc[benchmark_df["date"].isin(common_dates)]
            .sort_values("date", kind="mergesort")
            .reset_index(drop=True)
        )

        return PairedMarketData(
            asset_df=aligned_asset,
            benchmark_df=aligned_benchmark,
            asset_payload=asset_payload,
            benchmark_payload=benchmark_payload,
        )

    def load_paired(
        self,
        raw_ticker: str,
        period: str,
        *,
        default_market: Market | None = None,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Fetch aligned ``(asset_df, benchmark_df)`` ready for backtesting."""
        paired = self.load_paired_with_metadata(
            raw_ticker,
            period,
            default_market=default_market,
            force_refresh=force_refresh,
            now=now,
        )
        return paired.asset_df, paired.benchmark_df
