"""Optional BYOK Gemini narrator with deterministic zero-key fallback."""

from __future__ import annotations

import json
from typing import Any

import httpx

from stock_lab.config import (
    DISCLAIMER_TEXT,
    get_gemini_api_key,
    get_gemini_model,
)
from stock_lab.exceptions import NarratorConfigError, NarratorUpstreamError
from stock_lab.schemas import (
    AnalyzeResponse,
    BacktestResult,
    NarrativeRequest,
    NarrativeResponse,
)

_GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

_SYSTEM_PROMPT = (
    "You are an objective quantitative equity educator. "
    "Use ONLY the computed JSON metrics provided in the user prompt. "
    "NEVER invent, extrapolate, or modify any numbers. "
    "Cite exact metrics (price, MAs, RSI-14, volatility, returns, drawdown, Sharpe) where present, "
    "clearly note missing/null values, highlight risk caveats, and explicitly state this is "
    "educational analysis and not financial advice. "
    "Respond strictly as JSON with keys: "
    '{"summary": string, "key_points": string[], "risk_notes": string[]}.'
)


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.2f}%"


def _fmt_num(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return "N/A"
    return f"{value:.{decimals}f}"


def _fmt_currency(value: float | None, currency: str, decimals: int = 2) -> str:
    if value is None:
        return "N/A"
    return f"{currency}{value:,.{decimals}f}"


def _redact_secret(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


def _build_compact_metrics_payload(
    analysis: AnalyzeResponse,
    backtest: BacktestResult | None,
) -> dict[str, Any]:
    """Serialize ONLY compact computed metrics (never raw candle arrays)."""
    payload: dict[str, Any] = {
        "ticker": analysis.ticker.model_dump(mode="json"),
        "timeframe": analysis.timeframe,
        "bar_count": analysis.bar_count,
        "snapshot": analysis.snapshot.model_dump(mode="json"),
        "signal": analysis.signal.model_dump(mode="json"),
        "warnings": analysis.warnings,
    }
    if backtest is not None:
        payload["backtest_summary"] = {
            "strategy_name": backtest.strategy_name,
            "timeframe": backtest.timeframe,
            "benchmark_symbol": backtest.benchmark_symbol,
            "initial_capital": backtest.initial_capital,
            "transaction_cost_bps": backtest.transaction_cost_bps,
            "slippage_bps": backtest.slippage_bps,
            "risk_free_rate": backtest.risk_free_rate,
            "strategy_metrics": backtest.strategy_metrics.model_dump(mode="json"),
            "buy_hold_metrics": backtest.buy_hold_metrics.model_dump(mode="json"),
            "benchmark_metrics": (
                backtest.benchmark_metrics.model_dump(mode="json")
                if backtest.benchmark_metrics is not None
                else None
            ),
            "trade_count": len(backtest.trades),
            "warnings": backtest.warnings,
        }
    return payload


def _parse_llm_json(raw_text: str) -> tuple[str, list[str], list[str]]:
    """Extract structured summary/key_points/risk_notes from Gemini text output."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NarratorUpstreamError("LLM returned malformed JSON content.") from exc

    if not isinstance(parsed, dict):
        raise NarratorUpstreamError("LLM response JSON must be an object.")

    summary = parsed.get("summary")
    key_points = parsed.get("key_points")
    risk_notes = parsed.get("risk_notes")

    if not isinstance(summary, str) or not summary.strip():
        raise NarratorUpstreamError("LLM response missing valid 'summary' string.")
    if not isinstance(key_points, list) or not all(isinstance(x, str) for x in key_points):
        raise NarratorUpstreamError("LLM response missing valid 'key_points' string list.")
    if not isinstance(risk_notes, list) or not all(isinstance(x, str) for x in risk_notes):
        raise NarratorUpstreamError("LLM response missing valid 'risk_notes' string list.")

    return summary.strip(), [p.strip() for p in key_points if p.strip()], [
        n.strip() for n in risk_notes if n.strip()
    ]


class EquityNarrator:
    """Generates grounded educational briefs deterministically or via BYOK Gemini."""

    def __init__(
        self,
        *,
        model: str | None = None,
        timeout_seconds: float = 20.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.model = model.strip() if model and model.strip() else get_gemini_model()
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def generate_deterministic_brief(
        self,
        analysis: AnalyzeResponse,
        backtest: BacktestResult | None = None,
    ) -> NarrativeResponse:
        """Build a grounded narrative strictly from computed analysis and backtest data."""
        snap = analysis.snapshot
        sig = analysis.signal
        cur = analysis.ticker.currency
        symbol = analysis.ticker.symbol

        rsi_text = f"{snap.rsi_14:.1f}" if snap.rsi_14 is not None else "unavailable (<15 bars)"
        ann_vol_text = _fmt_pct(snap.annualized_volatility)
        daily_vol_text = _fmt_pct(snap.daily_volatility)

        summary = (
            f"{symbol} ({analysis.timeframe}, as of {snap.as_of_date}) shows a "
            f"{sig.signal.value} signal (composite score {sig.composite_score:+.2f}) "
            f"under strategy '{sig.strategy_name}'. Latest adjusted close is "
            f"{_fmt_currency(snap.latest_close, cur)}, trend is {sig.trend.value}, "
            f"and risk level is {sig.risk_level.value}."
        )

        # Avoid repeating the same MA / RSI / volatility metrics when factor bullets already explain them.
        key_points: list[str] = []
        if sig.factors:
            for factor in sig.factors:
                key_points.append(f"{factor.name} ({factor.impact}): {factor.explanation}")
        else:
            key_points.append(
                f"Snapshot: MA{snap.ma_short_window}={_fmt_currency(snap.ma_short, cur)}, "
                f"MA{snap.ma_long_window}={_fmt_currency(snap.ma_long, cur)}, "
                f"Wilder RSI-14={rsi_text}, 5-bar trend={snap.short_trend.value}."
            )

        risk_notes: list[str] = []
        if snap.annualized_volatility is None:
            risk_notes.append(
                "Volatility risk: UNKNOWN (requires at least 3 price bars to estimate daily and annualized volatility)."
            )
        else:
            risk_notes.append(
                f"Volatility context: {sig.risk_level.value} risk — daily σ {daily_vol_text}, "
                f"annualized σ {ann_vol_text}."
            )

        if backtest is not None:
            sm = backtest.strategy_metrics
            bh = backtest.buy_hold_metrics
            key_points.append(
                f"Backtest ({backtest.strategy_name}, {backtest.timeframe}): strategy total return "
                f"{_fmt_pct(sm.total_return)} vs Buy-and-Hold {_fmt_pct(bh.total_return)} "
                f"across {sm.trade_count} trade(s) (exposure {sm.exposure_pct:.1f}%)."
            )
            risk_notes.append(
                f"Drawdown & tail risk: max drawdown {_fmt_pct(sm.max_drawdown)} "
                f"({sm.max_drawdown_days} trading days), Sharpe {_fmt_num(sm.sharpe_ratio)}, "
                f"Sortino {_fmt_num(sm.sortino_ratio)}, 95% daily VaR {_fmt_pct(sm.var_95_daily)}, "
                f"CVaR {_fmt_pct(sm.cvar_95_daily)}."
            )
            if sm.beta is not None:
                risk_notes.append(
                    f"Benchmark-relative ({backtest.benchmark_symbol or 'N/A'}): "
                    f"beta {_fmt_num(sm.beta)}, annualized alpha {_fmt_pct(sm.alpha)}."
                )
            for warning in backtest.warnings:
                risk_notes.append(f"Backtest note: {warning}")
        else:
            risk_notes.append(
                "Backtest context: No backtest attached yet — open the Backtest & Risk Lab tab "
                "to include historical drawdown, Sharpe, and trade-cost diagnostics."
            )

        for warning in analysis.warnings:
            risk_notes.append(f"Data note: {warning}")

        return NarrativeResponse(
            mode_used="deterministic",
            model=None,
            summary=summary,
            key_points=key_points,
            risk_notes=risk_notes,
            disclaimer=DISCLAIMER_TEXT,
        )

    def _call_gemini(
        self,
        metrics_payload: dict[str, Any],
        api_key: str,
    ) -> NarrativeResponse:
        endpoint = _GEMINI_ENDPOINT_TEMPLATE.format(model=self.model)
        request_body = {
            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "Explain the following computed quantitative metrics strictly "
                                "without inventing any numbers:\n"
                                + json.dumps(metrics_payload, separators=(",", ":"))
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }

        try:
            if self._http_client is not None:
                response = self._http_client.post(endpoint, headers=headers, json=request_body)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    response = client.post(endpoint, headers=headers, json=request_body)
        except httpx.TimeoutException as exc:
            raise NarratorUpstreamError("Gemini request timed out.") from exc
        except httpx.RequestError as exc:
            safe_msg = _redact_secret(str(exc), api_key)
            raise NarratorUpstreamError(
                f"Gemini network request failed: {safe_msg}"
            ) from exc

        if response.status_code in (401, 403):
            raise NarratorUpstreamError(
                "Gemini API rejected the supplied key (401/403 unauthorized)."
            )
        if response.status_code == 429:
            raise NarratorUpstreamError(
                "Gemini API rate limit exceeded (429). Please retry later."
            )
        if response.status_code >= 400:
            raise NarratorUpstreamError(
                f"Gemini API returned HTTP error {response.status_code}."
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise NarratorUpstreamError("Gemini API returned invalid JSON envelope.") from exc

        try:
            candidate_text = body["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise NarratorUpstreamError(
                "Gemini API response did not contain expected candidate text."
            ) from exc

        summary, key_points, risk_notes = _parse_llm_json(candidate_text)
        return NarrativeResponse(
            mode_used="llm",
            model=self.model,
            summary=_redact_secret(summary, api_key),
            key_points=[_redact_secret(item, api_key) for item in key_points],
            risk_notes=[_redact_secret(item, api_key) for item in risk_notes],
            disclaimer=DISCLAIMER_TEXT,
        )

    def narrate(
        self,
        request: NarrativeRequest,
        *,
        api_key: str | None = None,
    ) -> NarrativeResponse:
        """Generate narrative using deterministic mode or BYOK Gemini per request mode."""
        supplied_key = api_key.strip() if api_key else ""
        effective_key = supplied_key or get_gemini_api_key()

        if request.mode == "deterministic":
            return self.generate_deterministic_brief(request.analysis, request.backtest)

        if request.mode == "auto" and not effective_key:
            return self.generate_deterministic_brief(request.analysis, request.backtest)

        if not effective_key:
            raise NarratorConfigError(
                "LLM narrative mode requires a Gemini API key via X-Gemini-API-Key "
                "header or GEMINI_API_KEY environment variable."
            )

        metrics_payload = _build_compact_metrics_payload(request.analysis, request.backtest)
        return self._call_gemini(metrics_payload, effective_key)
