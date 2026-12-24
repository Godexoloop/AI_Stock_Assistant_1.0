# GEMINI.md — AI Stock Assistant / Quantitative Equity Lab

## 1. Project Identity & Mission
Upgrade the legacy single-file `stock_assistant.py` prototype into a portfolio-grade, full-stack **Quantitative Equity & Backtesting Lab** (`v1.0`) with deterministic technical analysis, historical strategy backtesting, risk diagnostics, a FastAPI backend, a React/TypeScript frontend, a working CLI, and an optional BYOK (Bring-Your-Own-Key) LLM narrative explainer.

## 2. Hard Engineering & Architectural Boundaries
- **Backend-first separation:** All market-data ingestion, indicator math, composite scoring, backtesting, and risk metrics MUST live in pure, typed Python modules under `src/stock_lab/`.
- **Thin adapters only:** FastAPI routes (`src/stock_lab/api/`), the CLI (`stock_assistant.py`), and React components (`frontend/`) must NEVER duplicate financial formulas, signal thresholds, or backtest logic.
- **Extensibility by design:** Signal strategies must implement a clean `BaseStrategy` interface so new strategies (v2.0) plug into the backtester without modifying core engine code.
- **Public repository security:** This is a PUBLIC GitHub repository. Never commit `.env`, API keys, `.venv/`, `node_modules/`, `__pycache__/`, DuckDB database files, or cached Parquet files. Never log user-supplied API keys.
- **No silent fallbacks:** Validate schemas with Pydantic v2. Return explicit structured errors (`400`/`404`/`502`) rather than swallowing exceptions or silently mapping `NaN` values to valid labels.

## 3. Financial Math & Data Science Integrity Rules
- **Adjusted prices:** Use split- and dividend-adjusted prices (`auto_adjust=True`) for return calculations and backtesting.
- **Zero lookahead bias:** Signals generated from bar `t` close data MUST execute no earlier than bar `t + 1`. Every backtest must have an automated unit test proving future bars cannot alter past signals.
- **Standardized indicators:**
  - Use **Wilder's smoothed RSI-14** (explicitly handle: `< 15` bars → `None`; zero loss & positive gain → `100.0`; flat zero gain & zero loss → `50.0`).
  - Report **both** daily and annualized volatility ($\sigma_{daily} \times \sqrt{252}$); never classify `NaN` volatility as `"High"`.
  - Align all rolling indicators on the same index before slicing the latest row—never mix stale dropped rows with raw latest close prices.
- **Market conventions:**
  - Normalize tickers cleanly: strip whitespace, uppercase, default bare Indian symbols to `.NS` unless `.NS`, `.BO`, or an explicit US/global market selection is provided. Never produce double suffixes like `.NS.NS`.
  - Auto-map benchmark: `^NSEI` (Nifty 50) for `.NS`/`.BO` tickers; `^GSPC` (S&P 500) for US/global tickers.
- **Honest AI & disclaimer:**
  - Core analytics must work 100% deterministically with zero LLM API keys.
  - The optional BYOK LLM narrator receives ONLY computed JSON metrics, must never invent figures, and must clearly state it is educational analysis, not financial advice.

## 4. Tech Stack & Conventions
- **Python:** 3.11+ (tested on 3.13), `pydantic>=2`, `pandas`, `numpy`, `yfinance`, `duckdb`, `pyarrow`, `fastapi`, `uvicorn`, `pytest`.
- **Frontend:** Vite + React + TypeScript + Tailwind CSS (strict TypeScript; no `any` in API client contracts).
- **Caching:** Local DuckDB + Parquet OHLCV cache under `data/cache/` (gitignored) with configurable TTL and on-demand hydration.
- **CLI compatibility:** Keep `python stock_assistant.py` functional as a thin `argparse` CLI wrapper over `src/stock_lab/`.

## 5. Verification Discipline
- Execute strictly one scoped step at a time. Do not jump ahead to future phases.
- All `pytest` unit tests must run **100% offline** using synthetic fixtures (never depend on live Yahoo Finance network calls in unit tests).
- After every step, run verification commands and report exact pass/fail outputs and modified file paths.