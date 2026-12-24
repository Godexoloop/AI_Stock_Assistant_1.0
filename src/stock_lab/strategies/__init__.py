"""Pluggable quantitative strategies for Stock Lab."""

from stock_lab.strategies.base import BaseStrategy
from stock_lab.strategies.registry import (
    get_strategy,
    list_strategies,
    register_strategy,
)
from stock_lab.strategies.trend_rsi_risk import TrendRsiRiskStrategy

__all__ = [
    "BaseStrategy",
    "TrendRsiRiskStrategy",
    "get_strategy",
    "list_strategies",
    "register_strategy",
]
