"""Offline FastAPI endpoint tests using TestClient and injected fakes."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from stock_lab.api.app import create_app
from stock_lab.cache import OHLCVCache
from stock_lab.data_loader import MarketDataLoader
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


def _build_offline_service(tmp_path: Path) -> StockLabService:
    dates = pd.bdate_range("2025-01-01", periods=90)
    rng = np.random.default_rng(11)

    def make_df(base: float, slope: float) -> pd.DataFrame:
        closes = [base + i * slope + float(rng.normal(0.0, 0.3)) for i in range(90)]
        idx = dates.copy()
        idx.name = "Date"
        return pd.DataFrame(
            {
                "Open": [c - 0.2 for c in closes],
                "High": [c + 1.0 for c in closes],
                "Low": [c - 1.0 for c in closes],
                "Close": closes,
                "Volume": [10_000.0] * 90,
            },
            index=idx,
        )

    store = {
        "TCS.NS": make_df(3500.0, 3.0),
        "^NSEI": make_df(23000.0, 10.0),
    }

    def fake_dl(symbol: str, period: str, auto_adjust: bool, progress: bool) -> pd.DataFrame:
        if symbol not in store:
            raise MarketDataNotFoundError(f"No data for {symbol}")
        return store[symbol]

    loader = MarketDataLoader(
        cache=OHLCVCache(cache_dir=tmp_path, ttl_minutes=60),
        downloader=fake_dl,
    )
    return StockLabService(loader=loader)


def test_api_happy_paths_and_json_safety(tmp_path: Path) -> None:
    def gemini_handler(request: httpx.Request) -> httpx.Response:
        content = {
            "summary": "Mocked Gemini brief for TCS.NS.",
            "key_points": ["Point 1"],
            "risk_notes": ["Educational analysis, not financial advice."],
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(content)}]}}]},
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(gemini_handler))
    app = create_app(
        service=_build_offline_service(tmp_path),
        narrator=EquityNarrator(http_client=mock_http),
    )
    client = TestClient(app)

    # Health
    r_health = client.get("/api/v1/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    # Strategies
    r_strats = client.get("/api/v1/strategies")
    assert r_strats.status_code == 200
    assert any(s["name"] == "trend_rsi_risk" for s in r_strats.json())

    # Analyze
    r_analyze = client.get("/api/v1/analyze", params={"ticker": "tcs", "timeframe": "6mo"})
    assert r_analyze.status_code == 200
    assert "NaN" not in r_analyze.text
    assert "Infinity" not in r_analyze.text
    analysis_json = r_analyze.json()
    assert analysis_json["ticker"]["symbol"] == "TCS.NS"

    # Backtest
    r_bt = client.post(
        "/api/v1/backtest",
        json={"ticker": "tcs", "market": "NSE", "timeframe": "6mo"},
    )
    assert r_bt.status_code == 200
    assert "NaN" not in r_bt.text
    assert "Infinity" not in r_bt.text
    bt_json = r_bt.json()
    assert bt_json["result"]["ticker"] == "TCS.NS"

    # Narrate deterministic
    r_det = client.post(
        "/api/v1/narrate",
        json={
            "analysis": analysis_json,
            "backtest": bt_json["result"],
            "mode": "deterministic",
        },
    )
    assert r_det.status_code == 200
    assert r_det.json()["mode_used"] == "deterministic"

    # Narrate BYOK LLM via header
    r_llm = client.post(
        "/api/v1/narrate",
        headers={"X-Gemini-API-Key": "AIzaDUMMY_TEST_KEY"},
        json={"analysis": analysis_json, "mode": "llm"},
    )
    assert r_llm.status_code == 200
    assert r_llm.json()["mode_used"] == "llm"
    assert r_llm.json()["summary"] == "Mocked Gemini brief for TCS.NS."
    mock_http.close()


def test_api_cors_preflight(tmp_path: Path) -> None:
    app = create_app(service=_build_offline_service(tmp_path))
    client = TestClient(app)
    resp = client.options(
        "/api/v1/backtest",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type,X-Gemini-API-Key",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


@pytest.mark.parametrize(
    "exc,expected_status,expected_code",
    [
        (InvalidTickerError("bad ticker"), 400, "INVALID_TICKER"),
        (ValueError("unknown strategy"), 400, "INVALID_REQUEST"),
        (MarketDataNotFoundError("no bars"), 404, "MARKET_DATA_NOT_FOUND"),
        (InsufficientDataError("too short"), 422, "INSUFFICIENT_DATA"),
        (DataProviderError("provider down"), 502, "DATA_PROVIDER_ERROR"),
    ],
)
def test_api_error_status_mappings(
    exc: Exception,
    expected_status: int,
    expected_code: str,
) -> None:
    fake_service = MagicMock()
    fake_service.analyze.side_effect = exc
    app = create_app(service=fake_service)
    client = TestClient(app)

    resp = client.get("/api/v1/analyze", params={"ticker": "TCS"})
    assert resp.status_code == expected_status
    body = resp.json()
    assert body["error"]["code"] == expected_code
    assert body["error"]["message"]


def test_api_narrator_error_mappings(tmp_path: Path) -> None:
    service = _build_offline_service(tmp_path)
    analysis = service.analyze("TCS", timeframe="6mo").model_dump(mode="json")

    fake_narrator_cfg = MagicMock()
    fake_narrator_cfg.narrate.side_effect = NarratorConfigError("missing key")
    c1 = TestClient(create_app(service=service, narrator=fake_narrator_cfg))
    r1 = c1.post("/api/v1/narrate", json={"analysis": analysis, "mode": "llm"})
    assert r1.status_code == 400
    assert r1.json()["error"]["code"] == "NARRATOR_CONFIG_ERROR"

    fake_narrator_up = MagicMock()
    fake_narrator_up.narrate.side_effect = NarratorUpstreamError("upstream failed")
    c2 = TestClient(create_app(service=service, narrator=fake_narrator_up))
    r2 = c2.post("/api/v1/narrate", json={"analysis": analysis, "mode": "llm"})
    assert r2.status_code == 502
    assert r2.json()["error"]["code"] == "NARRATOR_UPSTREAM_ERROR"
