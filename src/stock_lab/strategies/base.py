"""Abstract base interface for pluggable Stock Lab trading strategies."""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from stock_lab.schemas import IndicatorSnapshot, SignalAssessment


class BaseStrategy(ABC):
    """Contract implemented by every signal and backtesting strategy."""

    name: str
    description: str

    @abstractmethod
    def generate_positions(self, df: pd.DataFrame) -> pd.Series:
        """Return target causal position (``0.0`` or ``1.0``) indexed to ``df.index``.

        Implementations MUST use only data available up to bar ``t`` close so
        future bars can never influence past signals. The backtester applies the
        one-bar execution shift (``t -> t+1``).
        """

    @abstractmethod
    def assess_latest(
        self,
        df: pd.DataFrame,
        snapshot: IndicatorSnapshot,
    ) -> SignalAssessment:
        """Produce a structured signal assessment and factor explanations."""
