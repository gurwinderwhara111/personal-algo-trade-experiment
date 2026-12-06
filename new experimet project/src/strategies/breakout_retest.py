"""Strategy C — breakout & retest.

Requires a close beyond the range and a valid retest, not the first spike.
"""

from __future__ import annotations

import pandas as pd

from src.core.models import Regime, Signal, Side
from src.intelligence.signal_scorer import ScoreContext, score_setup
from src.strategies.base import Strategy, regime_gate


class BreakoutRetestStrategy(Strategy):
    name = "breakout_retest"
    allowed_regimes = regime_gate(Regime.EXPANSION, Regime.WEAK_TREND)

    def __init__(self, stop_atr_buffer: float = 0.4, min_rvol: float = 1.3,
                 max_extension_atr: float = 1.2) -> None:
        self.stop_atr_buffer = stop_atr_buffer
        self.min_rvol = min_rvol
        self.max_extension_atr = max_extension_atr

    def generate(self, symbol, features: pd.DataFrame, i: int, min_rr: float) -> Signal | None:
        row = self._row(features, i)
        if not self.regime_ok(features, i):
            return None
        if row.get("market_open", 1) != 1:
            return None

        ts = features.index[i]
        close, atr = row["close"], row["atr14"]
        rvol = row.get("rvol", 0.0)

        # ---------------- LONG ----------------
        long_retest = (
            row.get("range_retest_from_above", 0)
            and (rvol or 0.0) >= self.min_rvol
            and row.get("distance_to_resistance_atr", 99) < 2.0
        )
        if long_retest:
            stop = row["range_high"] - self.stop_atr_buffer * atr
            risk = close - stop
            if risk <= 0:
                return None
            measured = row["range_high"] + (row["range_high"] - row["range_low"])
            target = max(measured, close + 2.0 * risk)
            if (target - close) / (atr + 1e-12) > 3 * self.max_extension_atr:
                target = close + 3 * self.max_extension_atr * atr
            score, _ = score_setup(ScoreContext(row=row, side=1))
            return self._build_signal(
                symbol, row, self.name, Side.LONG, ts, close, stop, target, score,
                "breakout long: range break + volume + retest hold", min_rr,
            )

        # ---------------- SHORT ----------------
        short_retest = (
            row.get("range_retest_from_below", 0)
            and (rvol or 0.0) >= self.min_rvol
            and row.get("distance_to_support_atr", 99) < 2.0
        )
        if short_retest:
            stop = row["range_low"] + self.stop_atr_buffer * atr
            risk = stop - close
            if risk <= 0:
                return None
            measured = row["range_low"] - (row["range_high"] - row["range_low"])
            target = min(measured, close - 2.0 * risk)
            if (close - target) / (atr + 1e-12) > 3 * self.max_extension_atr:
                target = close - 3 * self.max_extension_atr * atr
            score, _ = score_setup(ScoreContext(row=row, side=-1))
            return self._build_signal(
                symbol, row, self.name, Side.SHORT, ts, close, stop, target, score,
                "breakout short: range break + volume + retest fail", min_rr,
            )
        return None