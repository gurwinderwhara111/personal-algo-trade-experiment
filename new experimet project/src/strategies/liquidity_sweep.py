"""Strategy D — liquidity sweep / change of character.

This is a *candidate* pattern (wick through a level then reclaim), never a claim
that a broker hunted the stop. It must beat ordinary entries on net expectancy
or be removed from the system.
"""

from __future__ import annotations

import pandas as pd

from src.core.models import Regime, Signal, Side
from src.intelligence.signal_scorer import ScoreContext, score_setup
from src.strategies.base import Strategy, regime_gate


class LiquiditySweepStrategy(Strategy):
    name = "liquidity_sweep"
    allowed_regimes = regime_gate(
        Regime.EXPANSION, Regime.STRONG_TREND, Regime.RANGE, Regime.WEAK_TREND
    )

    def __init__(self, stop_atr_buffer: float = 0.25, reward_risk: float = 2.0,
                 min_rvol: float = 1.0) -> None:
        self.stop_atr_buffer = stop_atr_buffer
        self.reward_risk = reward_risk
        self.min_rvol = min_rvol

    def generate(self, symbol, features: pd.DataFrame, i: int, min_rr: float) -> Signal | None:
        row = self._row(features, i)
        if not self.regime_ok(features, i):
            return None
        if row.get("market_open", 1) != 1:
            return None

        ts = features.index[i]
        close, atr = row["close"], row["atr14"]
        rvol = row.get("rvol", 1.0)
        if (rvol or 1.0) < self.min_rvol:
            return None

        # LONG: sweep of the low, reclaim, CHoCH confirmation, room to resistance
        need_room = row.get("distance_to_resistance_atr", 0) > 0.8
        if row.get("sweep_low_reclaim", 0) and need_room:
            stop = row["low"] - self.stop_atr_buffer * atr
            risk = close - stop
            if risk <= 0:
                return None
            target = close + self.reward_risk * risk
            bonus = 1.0 if row.get("choch_bull", 0) else 0.7
            score, _ = score_setup(ScoreContext(row=row, side=1))
            score = round(min(1.0, score * bonus), 4)
            return self._build_signal(
                symbol, row, self.name, Side.LONG, ts, close, stop, target, score,
                "liquidity sweep long: equal-low sweep + reclaim + CHoCH", min_rr,
            )

        # SHORT: sweep of the high, rejection, room to support
        need_room_s = row.get("distance_to_support_atr", 0) > 0.8
        if row.get("sweep_high_reject", 0) and need_room_s:
            stop = row["high"] + self.stop_atr_buffer * atr
            risk = stop - close
            if risk <= 0:
                return None
            target = close - self.reward_risk * risk
            bonus = 1.0 if row.get("choch_bear", 0) else 0.7
            score, _ = score_setup(ScoreContext(row=row, side=-1))
            score = round(min(1.0, score * bonus), 4)
            return self._build_signal(
                symbol, row, self.name, Side.SHORT, ts, close, stop, target, score,
                "liquidity sweep short: equal-high sweep + rejection + CHoCH", min_rr,
            )
        return None