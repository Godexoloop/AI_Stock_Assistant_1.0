"""Thin CLI wrapper over StockLabService (no financial formulas duplicated here)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from stock_lab.config import (
    DEFAULT_INITIAL_CAPITAL,
    DEFAULT_SLIPPAGE_BPS,
    DEFAULT_TRANSACTION_COST_BPS,
    SUPPORTED_MARKETS,
    SUPPORTED_TIMEFRAMES,
)
from stock_lab.exceptions import (
    DataProviderError,
    InsufficientDataError,
    InvalidTickerError,
    MarketDataNotFoundError,
)
from stock_lab.schemas import (
    AnalyzeResponse,
    BacktestRequest,
    BacktestResponse,
    Market,
)
from stock_lab.service import StockLabService


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="stock_assistant.py",
        description="Quantitative Equity & Backtesting Lab CLI.",
    )
    parser.add_argument(
        "--ticker",
        type=str,
        default=None,
        help="Stock ticker symbol (e.g., TCS, RELIANCE, INFY.BO, AAPL).",
    )
    parser.add_argument(
        "--market",
        type=str,
        choices=list(SUPPORTED_MARKETS),
        default="NSE",
        help="Default market for bare tickers (default: NSE).",
    )
    parser.add_argument(
        "--timeframe",
        type=str,
        choices=list(SUPPORTED_TIMEFRAMES),
        default="1y",
        help="Historical lookback period (default: 1y).",
    )
    parser.add_argument(
        "--strategy",
        type=str,
        default="trend_rsi_risk",
        help="Strategy name (default: trend_rsi_risk).",
    )
    parser.add_argument(
        "--backtest",
        action="store_true",
        help="Run a leakage-free historical backtest for the selected strategy.",
    )
    parser.add_argument(
        "--initial-capital",
        type=float,
        default=DEFAULT_INITIAL_CAPITAL,
        help=f"Initial capital for backtesting (default: {DEFAULT_INITIAL_CAPITAL:.0f}).",
    )
    parser.add_argument(
        "--cost-bps",
        type=float,
        default=DEFAULT_TRANSACTION_COST_BPS,
        help=f"Transaction cost in bps per side (default: {DEFAULT_TRANSACTION_COST_BPS}).",
    )
    parser.add_argument(
        "--slippage-bps",
        type=float,
        default=DEFAULT_SLIPPAGE_BPS,
        help=f"Slippage in bps per side (default: {DEFAULT_SLIPPAGE_BPS}).",
    )
    parser.add_argument(
        "--no-benchmark",
        action="store_true",
        help="Omit benchmark comparison during backtesting.",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Bypass local DuckDB/Parquet cache and re-fetch market data.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit clean JSON output instead of human-readable text.",
    )
    parser.add_argument(
        "--save-plot",
        type=str,
        default=None,
        metavar="PATH",
        help="Save a headless multi-panel diagnostic PNG chart to PATH.",
    )
    return parser


def _fmt_opt(value: float | None, decimals: int = 2, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    return f"{value:.{decimals}f}{suffix}"


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.2f}%"


def _print_human_report(
    analysis: AnalyzeResponse,
    backtest_resp: BacktestResponse | None,
) -> None:
    snap = analysis.snapshot
    sig = analysis.signal
    cur = analysis.ticker.currency

    print(f"\n=== {analysis.ticker.symbol} ({analysis.timeframe}) [{analysis.ticker.market.value}] ===")
    print(f"As of: {snap.as_of_date} | Bars: {analysis.bar_count} | Cache hit: {analysis.cache_hit}")
    print(f"Latest Close: {cur}{snap.latest_close:.2f}")
    print(
        f"MA{snap.ma_short_window}: {cur}{_fmt_opt(snap.ma_short)} | "
        f"MA{snap.ma_long_window}: {cur}{_fmt_opt(snap.ma_long)}"
    )
    print(f"Wilder RSI-14: {_fmt_opt(snap.rsi_14, 1)}")
    print(
        f"Volatility: {_fmt_pct(snap.daily_volatility)} daily | "
        f"{_fmt_pct(snap.annualized_volatility)} annualized"
    )
    print(f"Short-Term Trend (5-bar): {snap.short_trend.value}")

    print(f"\n--- Signal Assessment ({sig.strategy_name}) ---")
    print(
        f"Signal: {sig.signal.value} | Score: {sig.composite_score:+.2f} | "
        f"Trend: {sig.trend.value} | Risk: {sig.risk_level.value}"
    )
    for factor in sig.factors:
        print(f"  - {factor.name} [{factor.impact}]: {factor.explanation}")

    if backtest_resp is not None:
        res = backtest_resp.result
        sm = res.strategy_metrics
        bh = res.buy_hold_metrics
        print(f"\n--- Backtest Summary ({res.strategy_name}, {res.timeframe}) ---")
        print(
            f"Capital: {cur}{res.initial_capital:,.0f} | "
            f"Cost: {res.transaction_cost_bps:.1f} bps | "
            f"Slippage: {res.slippage_bps:.1f} bps | "
            f"Rf: {res.risk_free_rate * 100:.2f}%"
        )
        print(
            f"Strategy Return: {_fmt_pct(sm.total_return)} | "
            f"Buy & Hold: {_fmt_pct(bh.total_return)} | "
            f"CAGR: {_fmt_pct(sm.cagr)}"
        )
        print(
            f"Sharpe: {_fmt_opt(sm.sharpe_ratio)} | "
            f"Sortino: {_fmt_opt(sm.sortino_ratio)} | "
            f"Max DD: {_fmt_pct(sm.max_drawdown)} ({sm.max_drawdown_days}d)"
        )
        print(
            f"VaR 95%: {_fmt_pct(sm.var_95_daily)} | "
            f"CVaR 95%: {_fmt_pct(sm.cvar_95_daily)} | "
            f"Beta: {_fmt_opt(sm.beta)} | Alpha: {_fmt_pct(sm.alpha)}"
        )
        print(
            f"Trades: {sm.trade_count} | Win Rate: {_fmt_pct(sm.win_rate)} | "
            f"Profit Factor: {_fmt_opt(sm.profit_factor)} | "
            f"Exposure: {sm.exposure_pct:.1f}%"
        )

    all_warnings = list(analysis.warnings)
    if backtest_resp is not None:
        all_warnings.extend(backtest_resp.result.warnings)
    if all_warnings:
        print("\nWarnings:")
        for warning in all_warnings:
            print(f"  ! {warning}")

    print(f"\nDisclaimer: {analysis.disclaimer}")


def _save_diagnostic_plot(
    analysis: AnalyzeResponse,
    backtest_resp: BacktestResponse | None,
    output_path: str,
) -> Path:
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    dates = [pt.date for pt in analysis.series]
    closes = [pt.close for pt in analysis.series]
    ma_short = [pt.ma_short for pt in analysis.series]
    ma_long = [pt.ma_long for pt in analysis.series]
    volumes = [pt.volume for pt in analysis.series]
    rsi_vals = [pt.rsi_14 for pt in analysis.series]

    snap = analysis.snapshot
    n_panels = 4 if backtest_resp is not None else 3
    height_ratios = [3, 1, 1.5, 2] if backtest_resp is not None else [3, 1, 1.5]
    fig, axes = plt.subplots(
        n_panels,
        1,
        figsize=(11, 3.0 * n_panels),
        sharex=False,
        gridspec_kw={"height_ratios": height_ratios},
    )

    # Panel 1: Price + MAs
    ax_price = axes[0]
    ax_price.plot(dates, closes, label="Close", linewidth=1.8, color="#1f2937")
    if any(v is not None for v in ma_short):
        ax_price.plot(dates, ma_short, label=f"MA{snap.ma_short_window}", linewidth=1.3, color="#2563eb")
    if any(v is not None for v in ma_long):
        ax_price.plot(dates, ma_long, label=f"MA{snap.ma_long_window}", linewidth=1.3, color="#d97706")
    ax_price.set_title(
        f"{analysis.ticker.symbol} ({analysis.timeframe}) — {analysis.signal.signal.value} "
        f"(Score {analysis.signal.composite_score:+.2f})"
    )
    ax_price.set_ylabel(f"Price ({analysis.ticker.currency})")
    ax_price.grid(True, alpha=0.3)
    ax_price.legend(loc="best")

    # Panel 2: Volume
    ax_vol = axes[1]
    ax_vol.bar(dates, volumes, color="#64748b", alpha=0.6)
    ax_vol.set_ylabel("Volume")
    ax_vol.grid(True, alpha=0.25)

    # Panel 3: Wilder RSI-14
    ax_rsi = axes[2]
    if any(v is not None for v in rsi_vals):
        ax_rsi.plot(dates, rsi_vals, color="#7c3aed", linewidth=1.4, label="Wilder RSI-14")
    ax_rsi.axhline(70, color="#dc2626", linestyle="--", linewidth=1.0, label="Overbought (70)")
    ax_rsi.axhline(30, color="#16a34a", linestyle="--", linewidth=1.0, label="Oversold (30)")
    ax_rsi.set_ylim(0, 100)
    ax_rsi.set_ylabel("RSI-14")
    ax_rsi.grid(True, alpha=0.3)
    ax_rsi.legend(loc="best")

    # Panel 4 (optional): Equity curve
    if backtest_resp is not None:
        res = backtest_resp.result
        ax_eq = axes[3]
        eq_dates = [pt.date for pt in res.equity_curve]
        ax_eq.plot(
            eq_dates,
            [pt.strategy_equity for pt in res.equity_curve],
            label=f"Strategy ({res.strategy_name})",
            linewidth=1.6,
            color="#059669",
        )
        ax_eq.plot(
            eq_dates,
            [pt.buy_hold_equity for pt in res.equity_curve],
            label="Buy & Hold",
            linewidth=1.4,
            color="#2563eb",
        )
        if any(pt.benchmark_equity is not None for pt in res.equity_curve):
            ax_eq.plot(
                eq_dates,
                [pt.benchmark_equity for pt in res.equity_curve],
                label=f"Benchmark ({res.benchmark_symbol or 'N/A'})",
                linewidth=1.2,
                linestyle="--",
                color="#6b7280",
            )
        ax_eq.set_ylabel(f"Equity ({analysis.ticker.currency})")
        ax_eq.grid(True, alpha=0.3)
        ax_eq.legend(loc="best")

    fig.autofmt_xdate()
    fig.tight_layout()
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def main(
    argv: Sequence[str] | None = None,
    *,
    service: StockLabService | None = None,
) -> int:
    """CLI entry point returning explicit process exit codes."""
    parser = build_parser()
    args = parser.parse_args(argv)

    raw_ticker = args.ticker
    timeframe = args.timeframe

    if raw_ticker is None:
        if sys.stdin.isatty():
            raw_ticker = input("Enter stock ticker (e.g. TCS, RELIANCE, AAPL): ").strip()
            tf_input = input(
                f"Choose timeframe ({', '.join(SUPPORTED_TIMEFRAMES)}) [{timeframe}]: "
            ).strip().lower()
            if tf_input:
                if tf_input not in SUPPORTED_TIMEFRAMES:
                    print(
                        f"Error: invalid timeframe {tf_input!r}. Choose from {SUPPORTED_TIMEFRAMES}.",
                        file=sys.stderr,
                    )
                    return 2
                timeframe = tf_input
        else:
            print(
                "Error: --ticker is required in non-interactive mode. Run with --help for usage.",
                file=sys.stderr,
            )
            return 2

    svc = service if service is not None else StockLabService()
    market = Market(args.market)

    try:
        analysis = svc.analyze(
            raw_ticker,
            market=market,
            timeframe=timeframe,
            strategy_name=args.strategy,
            force_refresh=args.force_refresh,
        )
        backtest_resp: BacktestResponse | None = None
        if args.backtest:
            bt_request = BacktestRequest(
                ticker=raw_ticker,
                market=market,
                timeframe=timeframe,
                strategy=args.strategy,
                initial_capital=args.initial_capital,
                transaction_cost_bps=args.cost_bps,
                slippage_bps=args.slippage_bps,
                include_benchmark=not args.no_benchmark,
                force_refresh=args.force_refresh,
            )
            backtest_resp = svc.backtest(bt_request)
    except (InvalidTickerError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except (MarketDataNotFoundError, DataProviderError, InsufficientDataError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.save_plot:
        plot_path = _save_diagnostic_plot(analysis, backtest_resp, args.save_plot)
        if not args.as_json:
            print(f"Saved plot to: {plot_path}")

    if args.as_json:
        if backtest_resp is not None:
            payload = {
                "analysis": analysis.model_dump(mode="json"),
                "backtest": backtest_resp.model_dump(mode="json"),
            }
        else:
            payload = analysis.model_dump(mode="json")
        print(json.dumps(payload, indent=2))
    else:
        _print_human_report(analysis, backtest_resp)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
