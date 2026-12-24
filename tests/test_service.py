"""Offline unit tests for StockLabService facade."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_lab.cache import OHLCVCache
from stock_lab.config import RISK_FREE_RATE_BY_MARKET
from stock_lab.data_loader import MarketDataLoader
from stock_lab.schemas import BacktestRequest, Market
from stock_lab.service import StockLabService


def _make_flat_provider_df(n: int = 90, start_price: float = 100.0, slope: float = 0.4) -> pd.DataFrame:
    dates = pd.bdate_range("2025-01-01", periods=n)
    rng = np.random.default_rng(42)
    closes = [start_price + i * slope + float(rng.normal(0.0, 0.35)) for i in range(n)]
    idx = dates.copy()
    idx.name = "Date"
    return pd.DataFrame(
        {
            "Open": [c - 0.3 for c in closes],
            "High": [c + 1.0 for c in closes],
            "Low": [c - 1.0 for c in closes],
            "Close": closes,
            "Volume": [5000.0] * n,
        },
        index=idx,
    )


def _make_service(tmp_path: Path) -> StockLabService:
    data = {
        "TCS.NS": _make_flat_provider_df(90, 3500.0, 4.0),
        "^NSEI": _make_flat_provider_df(90, 23000.0, 12.0),
        "AAPL": _make_flat_provider_df(90, 200.0, 0.5),
        "^GSPC": _make_flat_provider_df(90, 5200.0, 4.0),
    }

    def fake_dl(symbol: str, period: str, auto_adjust: bool, progress: bool) -> pd.DataFrame:
        return data[symbol]

    loader = MarketDataLoader(
        cache=OHLCVCache(cache_dir=tmp_path, ttl_minutes=60),
        downloader=fake_dl,
    )
    return StockLabService(loader=loader)


def test_analyze_and_health(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    health_before = svc.health()
    assert health_before.status == "ok"
    assert health_before.cache_entries == 0
    assert any(s.name == "trend_rsi_risk" for s in health_before.strategies)

    analysis = svc.analyze("tcs", market=Market.NSE, timeframe="6mo")
    assert analysis.ticker.symbol == "TCS.NS"
    assert analysis.cache_hit is False
    assert analysis.bar_count == 90
    assert len(analysis.series) == 90
    assert "not financial advice" in analysis.disclaimer.lower()

    # Cached on second call
    analysis2 = svc.analyze("TCS.NS", market=Market.NSE, timeframe="6mo")
    assert analysis2.cache_hit is True
    assert svc.health().cache_entries == 1


def test_backtest_with_and_without_benchmark_and_market_rf(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)

    # NSE default risk-free rate (6.1%) + benchmark
    bt_nse = svc.backtest(
        BacktestRequest(ticker="TCS", market=Market.NSE, timeframe="6mo", include_benchmark=True)
    )
    assert bt_nse.result.risk_free_rate == pytest.approx(RISK_FREE_RATE_BY_MARKET["NSE"])
    assert bt_nse.result.benchmark_symbol == "^NSEI"
    assert bt_nse.result.benchmark_metrics is not None
    assert bt_nse.benchmark_cache_hit is False

    # US default risk-free rate (4.45%) without benchmark
    bt_us = svc.backtest(
        BacktestRequest(ticker="AAPL", market=Market.US, timeframe="6mo", include_benchmark=False)
    )
    assert bt_us.result.risk_free_rate == pytest.approx(RISK_FREE_RATE_BY_MARKET["US"])
    assert bt_us.result.benchmark_symbol is None
    assert bt_us.result.benchmark_metrics is None
    assert bt_us.benchmark_cache_hit is None


def test_unknown_strategy_raises(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    with pytest.raises(ValueError, match="Unknown strategy"):
        svc.analyze("TCS", strategy_name="does_not_exist")
    with pytest.raises(ValueError, match="Unknown strategy"):
        svc.backtest(BacktestRequest(ticker="TCS", strategy="does_not_exist"))
