"""FastAPI application factory with CORS and structured error handlers."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from stock_lab.api.routes import router
from stock_lab.config import get_cors_origins
from stock_lab.exceptions import (
    DataProviderError,
    InsufficientDataError,
    InvalidTickerError,
    MarketDataNotFoundError,
    NarratorConfigError,
    NarratorUpstreamError,
)
from stock_lab.narrator import EquityNarrator
from stock_lab.service import StockLabService


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def create_app(
    *,
    service: StockLabService | None = None,
    narrator: EquityNarrator | None = None,
) -> FastAPI:
    """Construct and configure the Stock Lab FastAPI application."""
    application = FastAPI(
        title="Quantitative Equity & Backtesting Lab API",
        version="0.1.0",
        description=(
            "Deterministic technical analysis, leakage-free backtesting, "
            "risk diagnostics, and optional BYOK Gemini narration."
        ),
    )

    application.state.service = service if service is not None else StockLabService()
    application.state.narrator = narrator if narrator is not None else EquityNarrator()

    application.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Gemini-API-Key"],
    )

    @application.exception_handler(InvalidTickerError)
    async def _invalid_ticker_handler(_: Request, exc: InvalidTickerError) -> JSONResponse:
        return _error_response(400, "INVALID_TICKER", str(exc))

    @application.exception_handler(NarratorConfigError)
    async def _narrator_config_handler(_: Request, exc: NarratorConfigError) -> JSONResponse:
        return _error_response(400, "NARRATOR_CONFIG_ERROR", str(exc))

    @application.exception_handler(ValueError)
    async def _value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
        return _error_response(400, "INVALID_REQUEST", str(exc))

    @application.exception_handler(MarketDataNotFoundError)
    async def _not_found_handler(_: Request, exc: MarketDataNotFoundError) -> JSONResponse:
        return _error_response(404, "MARKET_DATA_NOT_FOUND", str(exc))

    @application.exception_handler(InsufficientDataError)
    async def _insufficient_data_handler(_: Request, exc: InsufficientDataError) -> JSONResponse:
        return _error_response(422, "INSUFFICIENT_DATA", str(exc))

    @application.exception_handler(DataProviderError)
    async def _provider_error_handler(_: Request, exc: DataProviderError) -> JSONResponse:
        return _error_response(502, "DATA_PROVIDER_ERROR", str(exc))

    @application.exception_handler(NarratorUpstreamError)
    async def _narrator_upstream_handler(_: Request, exc: NarratorUpstreamError) -> JSONResponse:
        return _error_response(502, "NARRATOR_UPSTREAM_ERROR", str(exc))

    application.include_router(router)
    return application


app = create_app()
