"""Registry for discovering and instantiating pluggable strategies."""

from __future__ import annotations

from typing import Any

from stock_lab.strategies.base import BaseStrategy
from stock_lab.strategies.trend_rsi_risk import TrendRsiRiskStrategy

_STRATEGY_REGISTRY: dict[str, type[BaseStrategy]] = {
    TrendRsiRiskStrategy.name: TrendRsiRiskStrategy,
}


def register_strategy(strategy_cls: type[BaseStrategy]) -> None:
    """Register a custom ``BaseStrategy`` subclass by its unique ``name``."""
    name = getattr(strategy_cls, "name", "").strip().lower()
    if not name:
        raise ValueError("Strategy class must define a non-empty 'name' attribute.")
    if not issubclass(strategy_cls, BaseStrategy):
        raise TypeError("Strategy class must inherit from BaseStrategy.")
    _STRATEGY_REGISTRY[name] = strategy_cls


def get_strategy(name: str, **kwargs: Any) -> BaseStrategy:
    """Instantiate a registered strategy by name."""
    key = name.strip().lower()
    if key not in _STRATEGY_REGISTRY:
        available = sorted(_STRATEGY_REGISTRY)
        raise ValueError(
            f"Unknown strategy {name!r}. Available strategies: {available}."
        )
    return _STRATEGY_REGISTRY[key](**kwargs)


def list_strategies() -> list[dict[str, str]]:
    """Return metadata for all registered strategies."""
    return [
        {"name": cls.name, "description": cls.description}
        for cls in _STRATEGY_REGISTRY.values()
    ]
