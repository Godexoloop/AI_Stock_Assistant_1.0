"""Offline unit tests for risk and performance diagnostic functions."""

from __future__ import annotations

import json
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from stock_lab.risk import (
    compute_beta_alpha,
    compute_max_drawdown_and_duration,
    compute_risk_metrics,
    compute_var_cvar_95,
)
from stock_lab.schemas import TradeRecord


def test_max_drawdown_and_duration() -> None:
    # Peak 100 -> 80 (-20%) -> 90 -> 75 (-25%) -> 100 (recovered, 4 bars underwater)
    equity = pd.Series([100.0, 80.0, 90.0, 75.0, 100.0, 110.0])
    max_dd, max_days = compute_max_drawdown_and_duration(equity)
    assert max_dd == pytest.approx(-0.25)
    assert max_days == 3


def test_var_and_cvar_95() -> None:
    returns = pd.Series(np.linspace(-0.10, 0.10, 21))
    var_95, cvar_95 = compute_var_cvar_95(returns)
    assert var_95 is not None and cvar_95 is not None
    assert var_95 == pytest.approx(np.percentile(returns.to_numpy(), 5.0))
    assert cvar_95 <= var_95


def test_beta_and_alpha_correlated_2x_benchmark() -> None:
    rng = np.random.default_rng(42)
    bench = pd.Series(rng.normal(0.0005, 0.01, size=200))
    asset = 2.0 * bench + 0.0002  # Exact beta = 2.0, positive alpha

    beta, alpha = compute_beta_alpha(asset, bench, risk_free_rate=0.0445)
    assert beta == pytest.approx(2.0, abs=1e-9)
    assert alpha is not None and alpha > 0.0


def test_zero_variance_returns_clean_none_without_nan_or_inf() -> None:
    flat_returns = pd.Series([0.0] * 30)
    flat_equity = pd.Series([100_000.0] * 30)
    metrics = compute_risk_metrics(
        flat_returns,
        flat_equity,
        benchmark_returns=flat_returns,
        risk_free_rate=0.061,
    )
    assert metrics.annualized_volatility == pytest.approx(0.0)
    assert metrics.sharpe_ratio is None
    assert metrics.sortino_ratio is None
    assert metrics.calmar_ratio is None
    assert metrics.beta is None
    assert metrics.alpha is None
    assert metrics.max_drawdown == pytest.approx(0.0)

    dumped = metrics.model_dump_json()
    assert "NaN" not in dumped
    assert "Infinity" not in dumped
    json.loads(dumped)


def test_trade_stats_win_rate_and_profit_factor() -> None:
    trades = [
        TradeRecord(
            entry_date=date(2026, 1, 1),
            exit_date=date(2026, 1, 10),
            entry_price=100.0,
            exit_price=110.0,
            gross_return=0.10,
            net_return=0.09,
            holding_days=9,
        ),
        TradeRecord(
            entry_date=date(2026, 1, 15),
            exit_date=date(2026, 1, 20),
            entry_price=110.0,
            exit_price=104.5,
            gross_return=-0.05,
            net_return=-0.06,
            holding_days=5,
        ),
        TradeRecord(
            entry_date=date(2026, 2, 1),
            exit_date=date(2026, 2, 12),
            entry_price=105.0,
            exit_price=115.5,
            gross_return=0.10,
            net_return=0.09,
            holding_days=11,
        ),
    ]
    rets = pd.Series([0.01, -0.005, 0.012, 0.008, -0.004])
    eq = 100_000.0 * (1.0 + rets).cumprod()
    eq = pd.concat([pd.Series([100_000.0]), eq], ignore_index=True)

    metrics = compute_risk_metrics(
        rets,
        eq,
        trades=trades,
        positions=pd.Series([1.0, 1.0, 0.0, 1.0, 0.0]),
        risk_free_rate=0.061,
    )
    assert metrics.trade_count == 3
    assert metrics.win_rate == pytest.approx(2.0 / 3.0)
    assert metrics.profit_factor == pytest.approx(0.18 / 0.06)
    assert metrics.exposure_pct == pytest.approx(60.0)
    assert metrics.sharpe_ratio is not None and math.isfinite(metrics.sharpe_ratio)
    assert metrics.sortino_ratio is not None and math.isfinite(metrics.sortino_ratio)
