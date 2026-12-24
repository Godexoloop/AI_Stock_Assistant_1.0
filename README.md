# Quantitative Equity & Backtesting Lab (`v1.0`)

A full-stack **deterministic technical analysis, leakage-free backtesting, and risk diagnostics platform** built on Python (`FastAPI`, `DuckDB`, `Parquet`, `pandas`, `pydantic v2`) and React (`Vite`, `TypeScript`, `Tailwind CSS`, `Recharts`).

> **Honest positioning:** Core analytics, signals, and backtests are **100% deterministic quantitative methods** that run with **zero API keys**. This project does **not** claim to predict stock prices using black-box AI. An optional **BYOK (Bring-Your-Own-Key) Gemini** narrative layer translates *already computed JSON metrics* into plain-English educational briefs and never invents figures.

---

## Key Capabilities

- **Multi-Market Ticker Resolution:** Supports bare Indian equities defaulting to NSE (`.NS`), explicit `.NS` / `.BO` (BSE), US equities (`AAPL`, `BRK-B`, `BRK.B`), and indices (`^NSEI`, `^BSESN`, `^GSPC`). Rejects malformed inputs and prevents double suffixes (e.g., `TCS.NS.NS`).
- **Local DuckDB + Parquet OHLCV Cache:** Atomic Parquet writes with a DuckDB metadata catalog under `data/cache/`, configurable TTL freshness checks, `force_refresh`, and automatic schema validation.
- **Standardized Technical Indicators:** Adaptive MA windows (`5d`: 3/5, `1mo`: 5/10, `3mo+`: 20/50), **Wilder's smoothed RSI-14** with strict edge-case handling, daily & annualized volatility (`σ_daily × √252`), and index-aligned snapshots (zero `dropna()` row mismatch).
- **Composite Safety-Gated Signals:** Implements a pluggable `BaseStrategy` interface and registry (`trend_rsi_risk` default). Overbought RSI (`> 70`) and `HIGH` annualized volatility actively downgrade bullish MA `BUY` signals to `HOLD` or `AVOID`, with structured factor explanations ("Why This Signal?").
- **Leakage-Free Historical Backtester:** Strictly enforces bar `t` close signal → bar `t + 1` execution (`shift(1)`), deducts configurable transaction cost and slippage (bps) per turnover, extracts round-trip/open mark-to-market trades, and compares Strategy vs. Buy-and-Hold vs. Benchmark (`^NSEI` for India, `^GSPC` for US).
- **Risk Diagnostics Suite:** Total Return, CAGR, Annualized Volatility, Sharpe Ratio, Sortino Ratio, Max Drawdown & duration (trading days), Calmar Ratio, 95% Historical Daily VaR & CVaR (Expected Shortfall), CAPM Beta & annualized Alpha, Win Rate, Profit Factor, Trade Count, and Market Exposure %.
- **Dual Interfaces:** Polished React/TypeScript web dashboard (`frontend/`) and a thin, import-safe `argparse` CLI (`stock_assistant.py`) with `--json` output and headless multi-panel PNG export (`--save-plot`).
- **Deterministic + Optional BYOK Narrator:** Instant zero-key deterministic research brief grounded in computed metrics, plus optional Gemini narration via the `X-Gemini-API-Key` header (held strictly in React memory — never logged, URL-passed, or persisted).

---

## Architecture Overview

```text
  Yahoo Finance (yfinance, auto_adjust=True)
                      │
                      ▼
       ┌─────────────────────────────┐
       │      MarketDataLoader       │  MultiIndex/flat normalization,
       │  (src/stock_lab/data_loader)│  date dedupe, sanity checks
       └──────────────┬──────────────┘
                      │
                      ▼
       ┌─────────────────────────────┐
       │   OHLCVCache (TTL Cache)    │  Atomic Parquet files +
       │    (DuckDB + PyArrow)       │  catalog.duckdb metadata
       └──────────────┬──────────────┘
                      │
                      ▼
  ┌─────────────────────────────────────────┐
  │         Pure Quantitative Core          │
  │  indicators.py  ·  strategies/ (plugin) │
  │  backtester.py  ·  risk.py              │
  └───────────────────┬─────────────────────┘
                      │
                      ▼
       ┌─────────────────────────────┐
       │       StockLabService       │  Unified facade + EquityNarrator
       │   (src/stock_lab/service)   │  (deterministic | BYOK Gemini)
       └──────┬───────────────┬──────┘
              │               │
              ▼               ▼
   ┌──────────────────┐  ┌──────────────────┐
   │  FastAPI /api/v1 │  │ stock_assistant  │
   │  (src/stock_lab/ │  │ .py (thin CLI +  │
   │   api/)          │  │ headless plots)  │
   └────────┬─────────┘  └──────────────────┘
            │
            ▼
   ┌──────────────────────────┐
   │  React + TS + Tailwind   │  Synchronized Recharts labs,
   │  Dashboard (frontend/)   │  diagnostics & brief drawer
   └──────────────────────────┘
```

---

## Methodology & Data Science Safeguards

| Safeguard | Implementation |
| --- | --- |
| **Adjusted Prices** | Fetches split- and dividend-adjusted OHLCV data (`auto_adjust=True`) for all return, indicator, and backtest calculations. |
| **Zero Lookahead Bias** | Signals generated from bar `t` close execute no earlier than bar `t + 1` (`executed_position = raw_position.shift(1).fillna(0.0)`). Verified by an automated future-mutation unit test (`tests/test_backtester.py`). |
| **Wilder's RSI-14 Edge Cases** | `< 15` bars → `None` (never silent `NaN`); positive gain & zero loss → `100.0`; zero gain & zero loss (flat series) → `50.0`; zero gain & positive loss → `0.0`. |
| **Volatility & Risk Classification** | Reports both daily `std(ddof=1)` and annualized `σ × √252`. Fewer than 3 bars returns `None` and `UNKNOWN` risk (never misclassified as `HIGH`). Thresholds: `< 18%` LOW, `18%–32%` MEDIUM, `≥ 32%` HIGH. |
| **Zero-Variance Ratios** | Flat return series return `None` for Sharpe, Sortino, Calmar, Beta, and Alpha — strictly sanitized so `NaN` or `Infinity` never appear in JSON payloads. |
| **Market Risk-Free Rates** | Auto-mapped defaults: `6.10%` (`0.061`) for `NSE`/`BSE` (India 91-day T-bill benchmark) and `4.45%` (`0.0445`) for `US` (3-month Treasury benchmark). |
| **Signal Safety Gates** | Unlike naive MA crossovers, `TrendRsiRiskStrategy` downgrades bullish MA `BUY` signals to `HOLD` when RSI-14 is overbought (`> 70`) or annualized volatility is `HIGH`, and to `AVOID` when both trigger simultaneously. |

---

## Quick Start

### 1. Prerequisites & One-Time Setup

- **Python** 3.11+ (tested on 3.13.7)
- **Node.js** 20+ (tested on v24.21.0 / npm 11.19.0)

```powershell
# Backend setup (from repository root)
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install --no-deps -e .

# Optional: copy .env.example to .env to customize cache TTL / default market / BYOK key
Copy-Item .env.example .env

# Frontend setup
cd frontend
npm install
cd ..
```

### 2. One-Click Launch (Windows)

Double-click or run:

```powershell
.\start_lab.bat
```

This checks `.venv`, `frontend\node_modules`, and ports `8000`/`5173`, starts both FastAPI (`http://127.0.0.1:8000`) and Vite (`http://127.0.0.1:5173`) in titled windows, waits for `/api/v1/health`, and opens the UI in your default browser.

### 3. Manual Launch

**Terminal 1 — Backend API:**
```powershell
.venv\Scripts\python.exe -m uvicorn stock_lab.api.app:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — Frontend UI:**
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173` (interactive API docs at `http://127.0.0.1:8000/docs`).

### 4. CLI Usage (`stock_assistant.py`)

```powershell
# Analyze TCS (NSE default) over 1 year with backtest
.venv\Scripts\python.exe stock_assistant.py --ticker TCS --timeframe 1y --backtest

# Emit clean JSON (for piping / scripting)
.venv\Scripts\python.exe stock_assistant.py --ticker RELIANCE --timeframe 6mo --json

# Save a headless multi-panel diagnostic chart (Price+MA, Volume, RSI-14, Equity Curve)
.venv\Scripts\python.exe stock_assistant.py --ticker INFY --timeframe 1y --backtest --save-plot infy_report.png

# Analyze a US equity with automatic S&P 500 (^GSPC) benchmark mapping
.venv\Scripts\python.exe stock_assistant.py --ticker AAPL --market US --timeframe 1y --backtest
```

### 5. Running the Offline Test Suite

All 89 backend tests run **100% offline** using synthetic fixtures and mocked providers (zero Yahoo Finance or Gemini API calls):

```powershell
.venv\Scripts\python.exe -m pytest -v
```

Frontend typecheck & production build:

```powershell
cd frontend
npx tsc --noEmit
npm run build
```

---

## API Reference (`/api/v1`)

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service status, version, supported markets/timeframes, registered strategies, cache count, and `env_llm_configured` flag. |
| `GET` | `/api/v1/strategies` | List available strategies (`BaseStrategy` plugins) and descriptions. |
| `GET` | `/api/v1/analyze` | Query params: `ticker`, `market`, `timeframe`, `strategy`, `force_refresh`. Returns snapshot, signal, factor explanations, series, and warnings. |
| `POST` | `/api/v1/backtest` | JSON `BacktestRequest`. Runs causal backtest with cost/slippage bps and returns equity curves, drawdowns, trades, and risk metrics. |
| `POST` | `/api/v1/narrate` | JSON `NarrativeRequest` (`mode`: `auto` \| `deterministic` \| `llm`). Accepts optional `X-Gemini-API-Key` header for BYOK narration (never persisted or logged). |

Errors follow a consistent envelope: `{"error": {"code": "...", "message": "..."}}` with explicit HTTP status codes (`400` invalid ticker/strategy/narrator config, `404` data not found, `422` insufficient data/validation, `502` upstream provider/LLM error).

---

## Screenshots

<!-- Drop real UI captures into docs/screenshots/ and uncomment below after launch -->
> Screenshots placeholder — capture views after running `start_lab.bat` and save under `docs/screenshots/`:
> - `docs/screenshots/technical-lab.png` — Technical & Signal Lab (KPI strip, synchronized Price/Volume/RSI-14 charts, "Why This Signal?")
> - `docs/screenshots/backtest-lab.png` — Backtest & Risk Lab (Equity curve, Underwater Drawdown, Risk Diagnostics table, Trade Log)
> - `docs/screenshots/research-brief.png` — Deterministic & optional BYOK Gemini Narrative Brief drawer

---

## Honest Limitations & v2.0 Roadmap

**Current limitations (`v1.0`):**
- Relies on free, unofficial `yfinance` daily OHLCV feeds (subject to rate limits, occasional missing bars, or symbol renames).
- Single-asset historical backtesting without dividend reinvestment calendars beyond Yahoo Finance `auto_adjust=True`, intraday fills, tax lots, or survivorship-bias-free constituent universes.
- Static strategy parameters (no automated walk-forward optimization or cross-sectional ranking).

**Planned `v2.0` extensions (pluggable via `BaseStrategy`):**
- Additional strategies (Bollinger Band Mean Reversion, Dual Momentum, Donchian Breakout) without changing `BacktestEngine`.
- Multi-asset portfolio correlation, risk parity sizing, and watchlist comparison view.
- Walk-forward cross-validation and parameter sensitivity heatmaps.

---

## Disclaimer

> Educational quantitative analysis only. Past backtest performance does not guarantee future results and this output is not financial advice.
