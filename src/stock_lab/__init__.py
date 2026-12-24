"""Stock Lab: Quantitative Equity & Backtesting core package."""

from stock_lab.cache import OHLCVCache
from stock_lab.config import (
    BENCHMARK_BY_MARKET,
    CURRENCY_BY_MARKET,
    DEFAULT_CACHE_DIR,
    DEFAULT_CACHE_TTL_MINUTES,
    REQUIRED_OHLCV_COLUMNS,
    SUPPORTED_MARKETS,
    SUPPORTED_TIMEFRAMES,
)
from stock_lab.data_loader import (
    MarketDataLoader,
    PairedMarketData,
    normalize_ohlcv_dataframe,
)
from stock_lab.exceptions import (
    DataProviderError,
    InsufficientDataError,
    InvalidTickerError,
    MarketDataNotFoundError,
    StockLabError,
)
from stock_lab.schemas import (
    CacheEntryMetadata,
    Market,
    MarketDataPayload,
    OHLCVBar,
    TickerSpec,
)
from stock_lab.ticker import resolve_ticker

__version__ = "0.1.0"

__all__ = [
    "BENCHMARK_BY_MARKET",
    "CURRENCY_BY_MARKET",
    "DEFAULT_CACHE_DIR",
    "DEFAULT_CACHE_TTL_MINUTES",
    "REQUIRED_OHLCV_COLUMNS",
    "SUPPORTED_MARKETS",
    "SUPPORTED_TIMEFRAMES",
    "CacheEntryMetadata",
    "DataProviderError",
    "InsufficientDataError",
    "InvalidTickerError",
    "Market",
    "MarketDataLoader",
    "MarketDataNotFoundError",
    "MarketDataPayload",
    "OHLCVBar",
    "OHLCVCache",
    "PairedMarketData",
    "StockLabError",
    "TickerSpec",
    "__version__",
    "normalize_ohlcv_dataframe",
    "resolve_ticker",
]
