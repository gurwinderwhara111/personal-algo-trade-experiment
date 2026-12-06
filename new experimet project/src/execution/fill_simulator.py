"""Fill simulation, including conservative intrabar stop/target handling.

Ordinary OHLCV cannot tell us whether the high or the low came first. When a
stop and a target both fall inside the same bar we assume the *stop* touched
first unless configured otherwise. That is the pessimistic assumption, and it is
the one that keeps a backtest honest.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.core.models import ExitReason, Position


@dataclass
class ExitEvent:
    price: float
    reason: ExitReason
    worse_than_stop: bool = False


def _apply_gap(level: float, bar_open: float, side: int) -> tuple[float, bool]:
    """If the bar opened beyond the level, fill at the open (gap risk)."""
    if side > 0 and bar_open < level:
        return bar_open, True
    if side < 0 and bar_open > level:
        return bar_open, True
    return level, False


def check_exit(pos: Position, bar: pd.Series, assume_stop_first: bool = True) -> ExitEvent | None:
    """Return an exit event for ``pos`` given a closed bar, or None."""
    side = 1 if pos.trade.side.value == "long" else -1
    stop = pos.trade.stop_loss
    target = pos.trade.take_profit
    bar_open = float(bar["open"])
    high = float(bar["high"])
    low = float(bar["low"])

    stop_hit = low <= stop if side > 0 else high >= stop
    target_hit = high >= target if side > 0 else low <= target

    if stop_hit and target_hit:
        if assume_stop_first:
            price, worse = _apply_gap(stop, bar_open, side)
            return ExitEvent(price, ExitReason.STOP, worse)
        price, worse = _apply_gap(target, bar_open, side)
        return ExitEvent(price, ExitReason.TARGET, worse)

    if stop_hit:
        price, worse = _apply_gap(stop, bar_open, side)
        return ExitEvent(price, ExitReason.STOP, worse)

    if target_hit:
        price, worse = _apply_gap(target, bar_open, side)
        return ExitEvent(price, ExitReason.TARGET, worse)

    return None


def fill_price(price: float, side: int, slippage_bps: float) -> float:
    """Market orders move against you; slippage is always adverse."""
    if side > 0:
        return price * (1.0 + slippage_bps / 10_000.0)
    return price * (1.0 - slippage_bps / 10_000.0)