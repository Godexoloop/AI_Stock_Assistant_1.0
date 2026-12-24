"""Unified orchestration facade shared by FastAPI routes and CLI."""

from __future__ import annotations

from stock_lab.backtester import BacktestEngine
from stock_lab.config import (
    DISCLAIMER_TEXT,
    SUPPORTED_MARKETS,
    SUPPORTED_TIMEFRAMES,
    get_gemini_api_key,
    get_risk_free_rate,
)
from stock_lab.data_loader import MarketDataLoader
from stock_lab.indicators import build_indicator_series, compute_indicator_snapshot
from stock_lab.schemas import (
    AnalyzeResponse,
    BacktestRequest,
    BacktestResponse,
    HealthResponse,
    Market,
    StrategyInfo,
)
from stock_lab.strategies import get_strategy, list_strategies as registry_list_strategies

_PACKAGE_VERSION = "1.0.0"


class StockLabService:
    """Single orchestration entry point for analysis, backtesting, and health."""

    def __init__(self, loader: MarketDataLoader | None = None) -> None:
        self.loader = loader if loader is not None else MarketDataLoader()

    def list_strategies(self) -> list[StrategyInfo]:
        """Return metadata for all registered quantitative strategies."""
        return [
            StrategyInfo(name=item["name"], description=item["description"])
            for item in registry_list_strategies()
        ]

    def health(self) -> HealthResponse:
        """Return service status, capabilities, cache size, and env LLM flag."""
        cache_entries = len(self.loader.cache.list_entries())
        return HealthResponse(
            status="ok",
            version=_PACKAGE_VERSION,
            markets=list(SUPPORTED_MARKETS),
            timeframes=list(SUPPORTED_TIMEFRAMES),
            strategies=self.list_strategies(),
            cache_entries=cache_entries,
            env_llm_configured=bool(get_gemini_api_key()),
        )

    def analyze(
        self,
        raw_ticker: str,
        *,
        market: Market = Market.NSE,
        timeframe: str = "1y",
        strategy_name: str = "trend_rsi_risk",
        force_refresh: bool = False,
    ) -> AnalyzeResponse:
        """Fetch/hydrate data, compute aligned indicators, and score latest signal."""
        # Validate strategy up front before touching cache or upstream provider.
        strategy = get_strategy(strategy_name)

        df, payload = self.loader.load_dataframe(
            raw_ticker,
            timeframe,
            default_market=market,
            force_refresh=force_refresh,
        )
        ind_df, snapshot = compute_indicator_snapshot(df, period=payload.period)
        signal = strategy.assess_latest(ind_df, snapshot)
        series = build_indicator_series(ind_df)
        warnings = list(payload.warnings) + list(snapshot.warnings)

        return AnalyzeResponse(
            ticker=payload.ticker,
            timeframe=payload.period,
            cache_hit=payload.cache_hit,
            hydrated_at=payload.hydrated_at,
            bar_count=payload.bar_count,
            snapshot=snapshot,
            signal=signal,
            series=series,
            warnings=warnings,
            disclaimer=DISCLAIMER_TEXT,
        )

    def backtest(self, request: BacktestRequest) -> BacktestResponse:
        """Run a leakage-free historical backtest against Buy-and-Hold and benchmark."""
        strategy = get_strategy(request.strategy)

        if request.include_benchmark:
            paired = self.loader.load_paired_with_metadata(
                request.ticker,
                request.timeframe,
                default_market=request.market,
                force_refresh=request.force_refresh,
            )
            asset_df = paired.asset_df
            benchmark_df = paired.benchmark_df
            asset_payload = paired.asset_payload
            benchmark_symbol = paired.benchmark_payload.ticker.symbol
            benchmark_cache_hit: bool | None = paired.benchmark_payload.cache_hit
            load_warnings = list(asset_payload.warnings) + list(paired.benchmark_payload.warnings)
        else:
            asset_df, asset_payload = self.loader.load_dataframe(
                request.ticker,
                request.timeframe,
                default_market=request.market,
                force_refresh=request.force_refresh,
            )
            benchmark_df = None
            benchmark_symbol = None
            benchmark_cache_hit = None
            load_warnings = list(asset_payload.warnings)

        risk_free_rate = (
            request.risk_free_rate
            if request.risk_free_rate is not None
            else get_risk_free_rate(asset_payload.ticker.market.value)
        )

        engine = BacktestEngine(
            initial_capital=request.initial_capital,
            transaction_cost_bps=request.transaction_cost_bps,
            slippage_bps=request.slippage_bps,
        )
        result = engine.run(
            asset_df,
            strategy=strategy,
            ticker=asset_payload.ticker.symbol,
            timeframe=asset_payload.period,
            benchmark_df=benchmark_df,
            benchmark_symbol=benchmark_symbol,
            risk_free_rate=risk_free_rate,
        )

        if load_warnings:
            result = result.model_copy(
                update={"warnings": load_warnings + list(result.warnings)}
            )

        return BacktestResponse(
            cache_hit=asset_payload.cache_hit,
            benchmark_cache_hit=benchmark_cache_hit,
            result=result,
            disclaimer=DISCLAIMER_TEXT,
        )
