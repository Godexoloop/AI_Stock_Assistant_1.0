"""Pure risk and performance diagnostics for return series and backtests."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from stock_lab.config import DEFAULT_RISK_FREE_RATE, TRADING_DAYS_PER_YEAR
from stock_lab.schemas import RiskMetrics, TradeRecord, sanitize_optional_float


def compute_drawdown_series(equity: pd.Series) -> pd.Series:
    """Compute peak-to-trough fractional drawdown series (``<= 0.0``)."""
    eq = pd.to_numeric(equity, errors="coerce").astype("float64")
    if eq.empty:
        return pd.Series([], dtype="float64", name="drawdown")
    running_peak = eq.cummax()
    dd = pd.Series(0.0, index=eq.index, dtype="float64", name="drawdown")
    valid = running_peak > 0.0
    dd.loc[valid] = (eq.loc[valid] / running_peak.loc[valid]) - 1.0
    return dd.replace([np.inf, -np.inf], np.nan).fillna(0.0)


def compute_max_drawdown_and_duration(equity: pd.Series) -> tuple[float | None, int]:
    """Return ``(max_drawdown_fraction, max_duration_trading_days)``."""
    eq = pd.to_numeric(equity, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if len(eq) < 2:
        return None, 0
    dd = compute_drawdown_series(eq)
    max_dd = sanitize_optional_float(dd.min())

    longest = 0
    current = 0
    for val in dd.tolist():
        if val < 0.0:
            current += 1
            if current > longest:
                longest = current
        else:
            current = 0
    return max_dd, longest


def compute_var_cvar_95(daily_returns: pd.Series) -> tuple[float | None, float | None]:
    """Compute historical 95% daily Value-at-Risk and Conditional VaR (ES)."""
    clean = (
        pd.to_numeric(daily_returns, errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )
    if len(clean) < 2:
        return None, None
    values = clean.to_numpy(dtype="float64")
    var_95 = float(np.percentile(values, 5.0))
    tail = values[values <= var_95]
    cvar_95 = float(np.mean(tail)) if len(tail) > 0 else var_95
    return sanitize_optional_float(var_95), sanitize_optional_float(cvar_95)


def compute_beta_alpha(
    asset_returns: pd.Series,
    benchmark_returns: pd.Series | None,
    *,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    trading_days_per_year: int = TRADING_DAYS_PER_YEAR,
) -> tuple[float | None, float | None]:
    """Compute CAPM beta and annualized alpha vs. aligned benchmark returns."""
    if benchmark_returns is None:
        return None, None

    aligned = pd.concat(
        [
            pd.to_numeric(asset_returns, errors="coerce").rename("asset"),
            pd.to_numeric(benchmark_returns, errors="coerce").rename("bench"),
        ],
        axis=1,
    ).replace([np.inf, -np.inf], np.nan).dropna()

    if len(aligned) < 2:
        return None, None

    asset_vals = aligned["asset"].to_numpy(dtype="float64")
    bench_vals = aligned["bench"].to_numpy(dtype="float64")
    bench_var = float(np.var(bench_vals, ddof=1))
    if not math.isfinite(bench_var) or bench_var <= 0.0:
        return None, None

    cov = float(np.cov(asset_vals, bench_vals, ddof=1)[0, 1])
    beta = cov / bench_var
    rf_daily = risk_free_rate / trading_days_per_year
    annualized_asset_excess = (float(np.mean(asset_vals)) - rf_daily) * trading_days_per_year
    annualized_bench_excess = (float(np.mean(bench_vals)) - rf_daily) * trading_days_per_year
    alpha = annualized_asset_excess - beta * annualized_bench_excess
    return sanitize_optional_float(beta), sanitize_optional_float(alpha)


def compute_risk_metrics(
    daily_returns: pd.Series,
    equity_curve: pd.Series,
    *,
    trades: list[TradeRecord] | None = None,
    positions: pd.Series | None = None,
    benchmark_returns: pd.Series | None = None,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    trading_days_per_year: int = TRADING_DAYS_PER_YEAR,
) -> RiskMetrics:
    """Compute a complete, JSON-safe ``RiskMetrics`` summary."""
    eq = (
        pd.to_numeric(equity_curve, errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )
    rets = (
        pd.to_numeric(daily_returns, errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )

    total_return: float | None = None
    cagr: float | None = None
    if len(eq) >= 2 and float(eq.iloc[0]) > 0.0:
        start_eq = float(eq.iloc[0])
        end_eq = float(eq.iloc[-1])
        total_return = sanitize_optional_float((end_eq / start_eq) - 1.0)
        n_periods = len(rets) if len(rets) >= 1 else (len(eq) - 1)
        if n_periods >= 1:
            if end_eq <= 0.0:
                cagr = -1.0
            else:
                ratio = end_eq / start_eq
                cagr = sanitize_optional_float(
                    ratio ** (trading_days_per_year / n_periods) - 1.0
                )

    ann_vol: float | None = None
    sharpe: float | None = None
    sortino: float | None = None
    if len(rets) >= 2:
        mean_ret = float(rets.mean())
        std_ret = float(rets.std(ddof=1))
        rf_daily = risk_free_rate / trading_days_per_year

        if math.isfinite(std_ret) and std_ret > 0.0:
            ann_vol = sanitize_optional_float(std_ret * math.sqrt(trading_days_per_year))
            sharpe = sanitize_optional_float(
                ((mean_ret - rf_daily) / std_ret) * math.sqrt(trading_days_per_year)
            )
            downside = np.minimum(rets.to_numpy(dtype="float64") - rf_daily, 0.0)
            downside_dev = float(np.sqrt(np.mean(np.square(downside))))
            if math.isfinite(downside_dev) and downside_dev > 0.0:
                sortino = sanitize_optional_float(
                    ((mean_ret - rf_daily) * math.sqrt(trading_days_per_year)) / downside_dev
                )
        elif math.isfinite(std_ret) and std_ret == 0.0:
            ann_vol = 0.0
            sharpe = None
            sortino = None

    max_dd, max_dd_days = compute_max_drawdown_and_duration(eq)
    calmar: float | None = None
    if cagr is not None and max_dd is not None and max_dd < 0.0:
        calmar = sanitize_optional_float(cagr / abs(max_dd))

    var_95, cvar_95 = compute_var_cvar_95(rets)
    beta, alpha = compute_beta_alpha(
        rets,
        benchmark_returns,
        risk_free_rate=risk_free_rate,
        trading_days_per_year=trading_days_per_year,
    )

    trade_list = trades or []
    trade_count = len(trade_list)
    win_rate: float | None = None
    profit_factor: float | None = None
    if trade_count > 0:
        wins = [t.net_return for t in trade_list if t.net_return > 0.0]
        losses = [t.net_return for t in trade_list if t.net_return < 0.0]
        win_rate = sanitize_optional_float(len(wins) / trade_count)
        gross_loss = abs(sum(losses))
        if gross_loss > 0.0:
            profit_factor = sanitize_optional_float(sum(wins) / gross_loss)

    exposure_pct = 0.0
    if positions is not None and len(positions) > 0:
        pos_clean = pd.to_numeric(positions, errors="coerce").fillna(0.0)
        exposure_pct = float((pos_clean > 0.0).mean() * 100.0)
        exposure_pct = max(0.0, min(100.0, exposure_pct))

    return RiskMetrics(
        total_return=total_return,
        cagr=cagr,
        annualized_volatility=ann_vol,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        max_drawdown=max_dd,
        max_drawdown_days=max_dd_days,
        calmar_ratio=calmar,
        var_95_daily=var_95,
        cvar_95_daily=cvar_95,
        beta=beta,
        alpha=alpha,
        win_rate=win_rate,
        profit_factor=profit_factor,
        trade_count=trade_count,
        exposure_pct=round(exposure_pct, 4),
    )
