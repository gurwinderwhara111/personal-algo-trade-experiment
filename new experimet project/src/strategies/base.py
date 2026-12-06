"""Strategy base class.

A strategy only *proposes* trades. It never sizes, and it never bypasses the
risk manager: ownership of capital sits in ``src/risk``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from src.core.models import Regime, Signal, Side
from src.intelligence.strategy_selector import allowed_strategies


class Strategy(ABC):
    name: str = "base"
    allowed_regimes: set[str] = set()
    # A scalper cannot afford an unbounded stop. Wide structural stops are
    # rejected rather than sized into dust-sized positions.
    max_stop_atr: float = 2.5

    @abstractmethod
    def generate(self, symbol: str, features: pd.DataFrame, i: int, min_rr: float) -> Signal | None:
        """Evaluate the setup on bar ``i`` and return a Signal or None."""

    def regime_ok(self, features: pd.DataFrame, i: int) -> bool:
        if not self.allowed_regimes:
            return True
        regime = features["regime"].iat[i]
        if regime not in self.allowed_regimes:
            return False
        # The selector is the authoritative gate; keeping both in sync
        # prevents an engine from trading a regime it should ignore.
        return self.name in allowed_strategies(regime) or self.name == "liquidity_sweep"

    @staticmethod
    def _row(features: pd.DataFrame, i: int) -> pd.Series:
        return features.iloc[i]

    def _build_signal(
        self,
        symbol: str,
        row: pd.Series,
        strategy: str,
        side: Side,
        ts,
        entry: float,
        stop: float,
        target: float,
        score: float,
        reason: str,
        min_rr: float,
    ) -> Signal | None:
        """Reject malformed setups (bad stop geometry or insufficient R:R)."""
        if entry <= 0 or stop <= 0:
            return None
        if side == Side.LONG and stop >= entry:
            return None
        if side == Side.SHORT and stop <= entry:
            return None
        # Reject impractically wide stops for a scalar/timeframe.
        atr = row.get("atr14") if row is not None else None
        if atr and atr > 0:
            if abs(entry - stop) / atr > self.max_stop_atr:
                return None
        sig = Signal(
            timestamp=ts,
            symbol=symbol,
            strategy=strategy,
            side=side,
            entry_price=float(entry),
            stop_loss=float(stop),
            take_profit=float(target),
            score=float(score),
            reason=reason,
            regime=row.get("regime"),
        )
        if sig.reward_risk < min_rr:
            return None
        return sig


def regime_gate(*regimes: Regime) -> set[str]:
    return {r.value for r in regimes}