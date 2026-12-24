"""Offline unit tests for deterministic and BYOK Gemini EquityNarrator."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone

import httpx
import pytest

from stock_lab.config import DISCLAIMER_TEXT
from stock_lab.exceptions import NarratorConfigError, NarratorUpstreamError
from stock_lab.narrator import EquityNarrator
from stock_lab.schemas import (
    AnalyzeResponse,
    BacktestResult,
    IndicatorSnapshot,
    Market,
    NarrativeRequest,
    RiskLevel,
    RiskMetrics,
    SignalAssessment,
    SignalFactor,
    SignalLabel,
    TickerSpec,
    TrendLabel,
)


def _sample_analysis() -> AnalyzeResponse:
    return AnalyzeResponse(
        ticker=TickerSpec(
            raw="TCS",
            symbol="TCS.NS",
            market=Market.NSE,
            benchmark_symbol="^NSEI",
            currency="₹",
        ),
        timeframe="6mo",
        cache_hit=True,
        hydrated_at=datetime(2026, 3, 1, 10, 0, tzinfo=timezone.utc),
        bar_count=90,
        snapshot=IndicatorSnapshot(
            as_of_date=date(2026, 3, 1),
            latest_close=3850.5,
            ma_short=3780.0,
            ma_long=3650.0,
            ma_short_window=20,
            ma_long_window=50,
            rsi_14=58.4,
            daily_volatility=0.011,
            annualized_volatility=0.1746,
            short_trend=TrendLabel.UPTREND,
            warnings=[],
        ),
        signal=SignalAssessment(
            signal=SignalLabel.BUY,
            composite_score=2.75,
            trend=TrendLabel.UPTREND,
            risk_level=RiskLevel.LOW,
            strategy_name="trend_rsi_risk",
            factors=[
                SignalFactor(
                    name="MA Trend Alignment",
                    impact="bullish",
                    value=0.0356,
                    explanation="Close > MA20 > MA50.",
                )
            ],
            disclaimer=DISCLAIMER_TEXT,
        ),
        series=[],
        warnings=[],
        disclaimer=DISCLAIMER_TEXT,
    )


def _sample_backtest() -> BacktestResult:
    metrics = RiskMetrics(
        total_return=0.125,
        cagr=0.25,
        annualized_volatility=0.17,
        sharpe_ratio=1.1,
        sortino_ratio=1.5,
        max_drawdown=-0.06,
        max_drawdown_days=12,
        var_95_daily=-0.018,
        cvar_95_daily=-0.025,
        beta=0.92,
        alpha=0.04,
        win_rate=0.6,
        profit_factor=1.8,
        trade_count=5,
        exposure_pct=55.0,
    )
    return BacktestResult(
        ticker="TCS.NS",
        benchmark_symbol="^NSEI",
        strategy_name="trend_rsi_risk",
        timeframe="6mo",
        initial_capital=100_000.0,
        transaction_cost_bps=10.0,
        slippage_bps=5.0,
        risk_free_rate=0.061,
        strategy_metrics=metrics,
        buy_hold_metrics=metrics,
        benchmark_metrics=metrics,
        equity_curve=[],
        trades=[],
        warnings=[],
    )


def test_deterministic_brief_with_and_without_backtest() -> None:
    narrator = EquityNarrator()
    analysis = _sample_analysis()

    brief_only = narrator.generate_deterministic_brief(analysis)
    assert brief_only.mode_used == "deterministic"
    assert brief_only.model is None
    assert "TCS.NS" in brief_only.summary
    assert "BUY" in brief_only.summary
    assert "₹3,850.50" in brief_only.summary
    assert "not financial advice" in brief_only.disclaimer.lower()
    # Avoids duplicating MA factor metrics in extra top bullets.
    assert len(brief_only.key_points) == len(analysis.signal.factors)
    joined_risk_only = " ".join(brief_only.risk_notes).lower()
    assert "low risk" in joined_risk_only
    assert "no backtest attached" in joined_risk_only

    brief_bt = narrator.generate_deterministic_brief(analysis, backtest=_sample_backtest())
    joined = " ".join(brief_bt.key_points + brief_bt.risk_notes)
    assert "12.50%" in joined
    assert "-6.00%" in joined
    assert "beta 0.92" in joined.lower()
    assert "no backtest attached" not in joined.lower()


def test_auto_mode_without_key_falls_back_to_deterministic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    narrator = EquityNarrator()
    resp = narrator.narrate(NarrativeRequest(analysis=_sample_analysis(), mode="auto"))
    assert resp.mode_used == "deterministic"
    assert resp.model is None


def test_llm_mode_without_key_raises_config_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    narrator = EquityNarrator()
    with pytest.raises(NarratorConfigError, match="API key"):
        narrator.narrate(NarrativeRequest(analysis=_sample_analysis(), mode="llm"))


def test_byok_gemini_success_uses_header_not_query_param() -> None:
    secret = "AIzaDUMMY_SECRET_KEY_12345"
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["header_key"] = request.headers.get("x-goog-api-key")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        llm_json = {
            "summary": "TCS.NS shows a BUY signal at ₹3850.50 (educational only, not financial advice).",
            "key_points": ["RSI-14 is 58.4", "Annualized volatility is 17.46%"],
            "risk_notes": ["Past performance does not guarantee future results."],
        }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(llm_json)}]}}
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    narrator = EquityNarrator(model="gemini-2.5-flash", http_client=client)
    resp = narrator.narrate(
        NarrativeRequest(analysis=_sample_analysis(), backtest=_sample_backtest(), mode="llm"),
        api_key=secret,
    )
    client.close()

    assert resp.mode_used == "llm"
    assert resp.model == "gemini-2.5-flash"
    assert secret not in str(captured["url"])
    assert captured["header_key"] == secret
    assert secret not in resp.model_dump_json()


@pytest.mark.parametrize(
    "status_code,expected_msg",
    [
        (401, "401/403"),
        (429, "429"),
    ],
)
def test_byok_gemini_http_errors_never_leak_secret(
    status_code: int, expected_msg: str
) -> None:
    secret = "AIzaSUPER_SECRET_SHOULD_NOT_LEAK"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, text=f"error mentioning {secret}")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    narrator = EquityNarrator(http_client=client)

    with pytest.raises(NarratorUpstreamError, match=expected_msg) as exc_info:
        narrator.narrate(
            NarrativeRequest(analysis=_sample_analysis(), mode="llm"),
            api_key=secret,
        )
    client.close()
    assert secret not in str(exc_info.value)


def test_byok_gemini_timeout_never_leaks_secret() -> None:
    secret = "AIzaTIMEOUT_SECRET_XYZ"

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"timeout with {secret}")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    narrator = EquityNarrator(http_client=client)

    with pytest.raises(NarratorUpstreamError, match="timed out") as exc_info:
        narrator.narrate(
            NarrativeRequest(analysis=_sample_analysis(), mode="llm"),
            api_key=secret,
        )
    client.close()
    assert secret not in str(exc_info.value)
