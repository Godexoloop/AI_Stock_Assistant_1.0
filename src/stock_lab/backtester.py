"""Leakage-free historical strategy backtesting engine."""

from __future__ import annotations

import numpy as np
import pandas as pd

from stock_lab.config import (
    DEFAULT_INITIAL_CAPITAL,
    DEFAULT_RISK_FREE_RATE,
    DEFAULT_SLIPPAGE_BPS,
    DEFAULT_TRANSACTION_COST_BPS,
    TRADING_DAYS_PER_YEAR,
)
from stock_lab.exceptions import InsufficientDataError
from stock_lab.risk import compute_drawdown_series, compute_risk_metrics
from stock_lab.schemas import (
    BacktestResult,
    EquityPoint,
    TradeRecord,
    sanitize_optional_float,
)
from stock_lab.strategies.base import BaseStrategy
from stock_lab.strategies.registry import get_strategy


def _extract_trades(
    dates: pd.Series,
    closes: pd.Series,
    executed_positions: pd.Series,
    strategy_net_returns: pd.Series,
) -> list[TradeRecord]:
    """Extract simulated long trades aligned to shifted ``executed_positions``."""
    trades: list[TradeRecord] = []
    n = len(dates)
    in_trade = False
    entry_idx = 0  # Index of execution reference bar (close[entry_idx] / signal bar).
    hold_start_idx = 0

    for i in range(1, n):
        prev_pos = float(executed_positions.iloc[i - 1])
        curr_pos = float(executed_positions.iloc[i])

        if not in_trade and prev_pos == 0.0 and curr_pos > 0.0:
            in_trade = True
            entry_idx = i - 1
            hold_start_idx = i
        elif in_trade and prev_pos > 0.0 and curr_pos == 0.0:
            exit_idx = i - 1
            entry_price = float(closes.iloc[entry_idx])
            exit_price = float(closes.iloc[exit_idx])
            gross_ret = (exit_price / entry_price) - 1.0
            # Include both entry cost (hold_start_idx) and exit turnover cost (bar i).
            net_slice = strategy_net_returns.iloc[hold_start_idx : i + 1]
            net_ret = float(np.prod(1.0 + net_slice.to_numpy(dtype="float64")) - 1.0)
            entry_date = dates.iloc[entry_idx].date()
            exit_date = dates.iloc[exit_idx].date()
            trades.append(
                TradeRecord(
                    entry_date=entry_date,
                    exit_date=exit_date,
                    entry_price=entry_price,
                    exit_price=exit_price,
                    gross_return=gross_ret,
                    net_return=net_ret,
                    holding_days=max(0, exit_idx - entry_idx),
                    is_open=False,
                )
            )
            in_trade = False

    # Mark-to-market open trade at final bar.
    if in_trade:
        exit_idx = n - 1
        entry_price = float(closes.iloc[entry_idx])
        exit_price = float(closes.iloc[exit_idx])
        gross_ret = (exit_price / entry_price) - 1.0
        net_slice = strategy_net_returns.iloc[hold_start_idx : n]
        net_ret = float(np.prod(1.0 + net_slice.to_numpy(dtype="float64")) - 1.0)
        entry_date = dates.iloc[entry_idx].date()
        exit_date = dates.iloc[exit_idx].date()
        trades.append(
            TradeRecord(
                entry_date=entry_date,
                exit_date=exit_date,
                entry_price=entry_price,
                exit_price=exit_price,
                gross_return=gross_ret,
                net_return=net_ret,
                holding_days=max(0, exit_idx - entry_idx),
                is_open=True,
            )
        )

    return trades


class BacktestEngine:
    """Executes strategies with strict t -> t+1 lag and trading cost drag."""

    def __init__(
        self,
        *,
        initial_capital: float = DEFAULT_INITIAL_CAPITAL,
        transaction_cost_bps: float = DEFAULT_TRANSACTION_COST_BPS,
        slippage_bps: float = DEFAULT_SLIPPAGE_BPS,
        trading_days_per_year: int = TRADING_DAYS_PER_YEAR,
    ) -> None:
        if initial_capital <= 0.0:
            raise ValueError(f"initial_capital must be > 0, got {initial_capital}.")
        if transaction_cost_bps < 0.0:
            raise ValueError(
                f"transaction_cost_bps must be >= 0, got {transaction_cost_bps}."
            )
        if slippage_bps < 0.0:
            raise ValueError(f"slippage_bps must be >= 0, got {slippage_bps}.")
        self.initial_capital = float(initial_capital)
        self.transaction_cost_bps = float(transaction_cost_bps)
        self.slippage_bps = float(slippage_bps)
        self.trading_days_per_year = int(trading_days_per_year)

    def run(
        self,
        asset_df: pd.DataFrame,
        *,
        strategy: BaseStrategy | str = "trend_rsi_risk",
        ticker: str = "ASSET",
        timeframe: str = "1y",
        benchmark_df: pd.DataFrame | None = None,
        benchmark_symbol: str | None = None,
        risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    ) -> BacktestResult:
        """Run a causal, cost-adjusted backtest against Buy-and-Hold and benchmark."""
        if asset_df is None or len(asset_df) < 2:
            raise InsufficientDataError(
                "Backtesting requires at least 2 OHLCV bars."
            )
        for col in ("date", "close"):
            if col not in asset_df.columns:
                raise ValueError(f"asset_df is missing required column: {col!r}.")

        strategy_obj = (
            get_strategy(strategy) if isinstance(strategy, str) else strategy
        )

        work = asset_df.copy()
        work["date"] = pd.to_datetime(work["date"]).dt.normalize()
        work = work.sort_values("date", kind="mergesort").reset_index(drop=True)
        close = pd.to_numeric(work["close"], errors="coerce").astype("float64")

        if (close <= 0.0).any() or close.isna().any():
            raise ValueError("asset_df 'close' prices must be strictly positive and non-null.")

        # 1. Causal target position on bar t close.
        raw_position = strategy_obj.generate_positions(work)
        raw_position = (
            pd.to_numeric(raw_position, errors="coerce")
            .reindex(work.index)
            .fillna(0.0)
            .astype("float64")
        )
        if ((raw_position < 0.0) | (raw_position > 1.0)).any():
            raise ValueError("Strategy positions must be within [0.0, 1.0].")

        # 2. Strict zero-lookahead shift: bar t signal executes on bar t + 1.
        executed_position = raw_position.shift(1).fillna(0.0)

        asset_returns = close.pct_change().fillna(0.0)
        turnover = executed_position.diff().abs().fillna(executed_position.abs())
        cost_rate = (self.transaction_cost_bps + self.slippage_bps) / 10_000.0

        strategy_gross_returns = executed_position * asset_returns
        strategy_net_returns = strategy_gross_returns - (turnover * cost_rate)

        strategy_equity = self.initial_capital * (1.0 + strategy_net_returns).cumprod()
        buy_hold_equity = self.initial_capital * (1.0 + asset_returns).cumprod()

        strategy_dd = compute_drawdown_series(strategy_equity)
        buy_hold_dd = compute_drawdown_series(buy_hold_equity)

        warnings: list[str] = []
        benchmark_equity: pd.Series | None = None
        benchmark_returns_for_stats: pd.Series | None = None
        benchmark_metrics = None

        if benchmark_df is not None and not benchmark_df.empty:
            bench_work = benchmark_df.copy()
            bench_work["date"] = pd.to_datetime(bench_work["date"]).dt.normalize()
            bench_work = (
                bench_work.sort_values("date", kind="mergesort")
                .drop_duplicates(subset=["date"], keep="last")
            )
            bench_series = (
                bench_work.set_index("date")["close"]
                .reindex(work["date"])
            )
            bench_series = pd.to_numeric(bench_series, errors="coerce").astype("float64")
            bench_series.index = work.index

            missing_bench = int(bench_series.isna().sum())
            if missing_bench > 0:
                warnings.append(
                    f"Benchmark missing {missing_bench} trading date(s); beta/alpha use overlapping dates only."
                )

            valid_bench = bench_series.dropna()
            if len(valid_bench) >= 2:
                bench_rets_full = bench_series.pct_change()
                first_valid_idx = valid_bench.index[0]
                bench_rets_clean = bench_rets_full.copy()
                bench_rets_clean.loc[first_valid_idx] = 0.0
                # Compute equity strictly across non-null benchmark rows.
                valid_rets = valid_bench.pct_change().fillna(0.0)
                valid_eq = self.initial_capital * (1.0 + valid_rets).cumprod()
                benchmark_equity = valid_eq.reindex(work.index)
                benchmark_returns_for_stats = bench_rets_full.iloc[1:]

                benchmark_metrics = compute_risk_metrics(
                    valid_rets.iloc[1:],
                    valid_eq,
                    benchmark_returns=None,
                    risk_free_rate=risk_free_rate,
                    trading_days_per_year=self.trading_days_per_year,
                )
            else:
                warnings.append(
                    "Benchmark has fewer than 2 overlapping bars; benchmark comparison omitted."
                )
        else:
            warnings.append(
                "No benchmark data provided; benchmark equity curve, beta, and alpha omitted."
            )

        trades = _extract_trades(
            work["date"],
            close,
            executed_position,
            strategy_net_returns,
        )
        if any(t.is_open for t in trades):
            warnings.append(
                "Open position at end of backtest period was marked to market on final close."
            )

        strategy_metrics = compute_risk_metrics(
            strategy_net_returns.iloc[1:],
            strategy_equity,
            trades=trades,
            positions=executed_position.iloc[1:],
            benchmark_returns=benchmark_returns_for_stats,
            risk_free_rate=risk_free_rate,
            trading_days_per_year=self.trading_days_per_year,
        )

        buy_hold_metrics = compute_risk_metrics(
            asset_returns.iloc[1:],
            buy_hold_equity,
            positions=pd.Series(1.0, index=work.index[1:]),
            benchmark_returns=benchmark_returns_for_stats,
            risk_free_rate=risk_free_rate,
            trading_days_per_year=self.trading_days_per_year,
        )

        equity_curve = [
            EquityPoint(
                date=work["date"].iloc[i].date(),
                strategy_equity=float(strategy_equity.iloc[i]),
                buy_hold_equity=float(buy_hold_equity.iloc[i]),
                benchmark_equity=(
                    sanitize_optional_float(benchmark_equity.iloc[i])
                    if benchmark_equity is not None
                    else None
                ),
                strategy_drawdown=float(strategy_dd.iloc[i]),
                buy_hold_drawdown=float(buy_hold_dd.iloc[i]),
                position=float(executed_position.iloc[i]),
            )
            for i in range(len(work))
        ]

        return BacktestResult(
            ticker=ticker,
            benchmark_symbol=benchmark_symbol,
            strategy_name=strategy_obj.name,
            timeframe=timeframe,
            initial_capital=self.initial_capital,
            transaction_cost_bps=self.transaction_cost_bps,
            slippage_bps=self.slippage_bps,
            risk_free_rate=risk_free_rate,
            strategy_metrics=strategy_metrics,
            buy_hold_metrics=buy_hold_metrics,
            benchmark_metrics=benchmark_metrics,
            equity_curve=equity_curve,
            trades=trades,
            warnings=warnings,
        )
