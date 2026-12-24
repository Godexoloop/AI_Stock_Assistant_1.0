"""FastAPI /api/v1 routes delegating strictly to StockLabService and EquityNarrator."""

from __future__ import annotations

from fastapi import APIRouter, Header, Query, Request

from stock_lab.narrator import EquityNarrator
from stock_lab.schemas import (
    AnalyzeResponse,
    BacktestRequest,
    BacktestResponse,
    HealthResponse,
    Market,
    NarrativeRequest,
    NarrativeResponse,
    StrategyInfo,
)
from stock_lab.service import StockLabService

router = APIRouter(prefix="/api/v1", tags=["stock-lab"])


def _get_service(request: Request) -> StockLabService:
    return request.app.state.service


def _get_narrator(request: Request) -> EquityNarrator:
    return request.app.state.narrator


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    """Return service health, supported options, cache count, and LLM env status."""
    return _get_service(request).health()


@router.get("/strategies", response_model=list[StrategyInfo])
def list_strategies(request: Request) -> list[StrategyInfo]:
    """List registered trading strategies."""
    return _get_service(request).list_strategies()


@router.get("/analyze", response_model=AnalyzeResponse)
def analyze(
    request: Request,
    ticker: str = Query(..., min_length=1, description="Ticker symbol (e.g. TCS, AAPL)."),
    market: Market = Query(default=Market.NSE, description="Default market for bare tickers."),
    timeframe: str = Query(default="1y", description="Historical timeframe (5d..5y)."),
    strategy: str = Query(default="trend_rsi_risk", description="Strategy name."),
    force_refresh: bool = Query(default=False, description="Bypass local DuckDB/Parquet cache."),
) -> AnalyzeResponse:
    """Run deterministic technical analysis and composite signal scoring."""
    return _get_service(request).analyze(
        ticker,
        market=market,
        timeframe=timeframe,
        strategy_name=strategy,
        force_refresh=force_refresh,
    )


@router.post("/backtest", response_model=BacktestResponse)
def backtest(request: Request, payload: BacktestRequest) -> BacktestResponse:
    """Run a leakage-free historical backtest against Buy-and-Hold and benchmark."""
    return _get_service(request).backtest(payload)


@router.post("/narrate", response_model=NarrativeResponse)
def narrate(
    request: Request,
    payload: NarrativeRequest,
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-API-Key"),
) -> NarrativeResponse:
    """Generate a grounded educational brief (deterministic or BYOK Gemini)."""
    return _get_narrator(request).narrate(payload, api_key=x_gemini_api_key)
