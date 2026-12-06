"""Dynamic stop management state machine.

The stop only ever tightens for an open position: it never widens to avoid a
loss, and it is never widened after entry under any condition.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.core.models import Position, Trade


@dataclass
class TrailConfig:
    # A tighter arm/be buffer caps winners; these are hypotheses to be
    # tested, and deliberately set to let trades run to their target.
    arm_r_multiple: float = 1.5        # move in favour before trailing is armed
    breakeven_r_multiple: float = 1.2
    trail_atr_mult: float = 2.5       # chandelier distance behind best price
    use_swing_trail: bool = True
    time_exit_bars: int = 120         # None/0 disables
    round_trip_cost_bps: float = 26.0  # used to cover costs after a partial


class StopManager:
    def __init__(self, cfg: TrailConfig | None = None) -> None:
        self.trail = cfg or TrailConfig()

    def update(self, pos: Position, row: pd.Series) -> None:
        """Mutate ``pos.trade.stop_loss`` using only the current closed bar."""
        self._extend_extremes(pos, row)
        r = self._r_multiple(pos)
        side = 1 if pos.trade.side.value == "long" else -1

        # State 2/3: reduce risk once the trade has proved itself.
        if r >= self.trail.breakeven_r_multiple and not pos.breakeven_moved:
            self._move_to_breakeven(pos, row)
            pos.breakeven_moved = True

        if r >= self.trail.arm_r_multiple:
            pos.trail_active = True

        if pos.trail_active:
            self._apply_trail(pos, row, side)

    # ------------------------------------------------------------------ #
    @staticmethod
    def _extend_extremes(pos: Position, row: pd.Series) -> None:
        side = 1 if pos.trade.side.value == "long" else -1
        pos.trade.max_favorable = max(
            pos.trade.max_favorable, side * (row["close"] - pos.trade.entry_price)
        )
        pos.trade.max_adverse = min(
            pos.trade.max_adverse, side * (row["close"] - pos.trade.entry_price)
        )
        pos.best_price = (
            max(pos.best_price, row["high"])
            if side > 0 else min(pos.best_price, row["low"])
        )
        initial_risk = abs(pos.trade.entry_price - pos.initial_stop)
        if initial_risk > 0:
            pos.trade.mfe_r = max(
                pos.trade.mfe_r,
                side * (pos.best_price - pos.trade.entry_price) / initial_risk,
            )

    def _r_multiple(self, pos: Position) -> float:
        trade = pos.trade
        initial_risk = abs(trade.entry_price - pos.initial_stop)
        if initial_risk <= 0:
            return 0.0
        side = 1 if trade.side.value == "long" else -1
        return side * (pos.best_price - trade.entry_price) / initial_risk

    def _move_to_breakeven(self, pos: Position, row: pd.Series) -> None:
        side = 1 if pos.trade.side.value == "long" else -1
        atr = row.get("atr14", 0.0)
        be = pos.trade.entry_price + side * 0.05 * atr   # small cost buffer
        if side > 0:
            pos.trade.stop_loss = max(pos.trade.stop_loss, be)
        else:
            pos.trade.stop_loss = min(pos.trade.stop_loss, be)

    def _apply_trail(self, pos: Position, row: pd.Series, side: int) -> None:
        atr = row.get("atr14", 0.0)
        candidate = pos.best_price - side * self.trail.trail_atr_mult * atr
        if side > 0:
            pos.trade.stop_loss = max(pos.trade.stop_loss, candidate)
        else:
            pos.trade.stop_loss = min(pos.trade.stop_loss, candidate)

    def _move_to_cost_cover(self, pos: Position, row: pd.Series) -> None:
        """After banking a partial, put the stop where the round trip is free."""
        side = 1 if pos.trade.side.value == "long" else -1
        cost_bps = self.trail.round_trip_cost_bps
        # Cover entry+exit costs already incurred on the remaining size.
        cost_distance = pos.trade.entry_price * cost_bps / 10_000.0
        cover = pos.trade.entry_price + side * cost_distance
        if side > 0:
            pos.trade.stop_loss = max(pos.trade.stop_loss, cover)
        else:
            pos.trade.stop_loss = min(pos.trade.stop_loss, cover)
        pos.breakeven_moved = True