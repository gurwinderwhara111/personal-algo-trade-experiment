"""Execution and cost model tests."""

from __future__ import annotations

import pandas as pd

from src.execution.cost_model import CostModel
from src.execution.fill_simulator import ExitReason, check_exit, fill_price
from src.core.models import Position, Side, Trade


def _pos(side: Side, entry: float, stop: float, target: float) -> Position:
    trade = Trade(
        symbol="BTCUSDT", strategy="t", side=side, entry_time=None, entry_price=entry,
        quantity=0.001, stop_loss=stop, take_profit=target, initial_stop=stop,
    )
    return Position(trade=trade, initial_stop=stop)


def _bar(open_, high, low, close) -> pd.Series:
    return pd.Series({"open": open_, "high": high, "low": low, "close": close})


def test_stop_first_when_both_touched():
    """The conservative rule: assume the stop fills before the target."""
    pos = _pos(Side.LONG, 100.0, stop=99.0, target=103.0)
    bar = _bar(101.0, high=103.5, low=98.5, close=102.0)
    event = check_exit(pos, bar, assume_stop_first=True)
    assert event is not None
    assert event.reason == ExitReason.STOP
    assert event.price == 99.0


def test_target_first_when_configured():
    pos = _pos(Side.LONG, 100.0, stop=99.0, target=103.0)
    bar = _bar(101.0, high=103.5, low=98.5, close=102.0)
    event = check_exit(pos, bar, assume_stop_first=False)
    assert event.reason == ExitReason.TARGET


def test_gap_fill_is_worse_than_stop():
    """If the bar opens through the stop, we fill at the open, not the stop."""
    pos = _pos(Side.LONG, 100.0, stop=98.0, target=103.0)
    bar = _bar(open_=96.0, high=97.0, low=95.0, close=96.5)
    event = check_exit(pos, bar)
    assert event.reason == ExitReason.STOP
    assert event.price == 96.0 and event.worse_than_stop


def test_short_side_stop_above():
    pos = _pos(Side.SHORT, 100.0, stop=101.0, target=97.0)
    event = check_exit(pos, _bar(100.0, high=101.5, low=99.0, close=100.2))
    assert event.reason == ExitReason.STOP
    target_event = check_exit(pos, _bar(100.0, high=100.2, low=96.5, close=97.0))
    assert target_event.reason == ExitReason.TARGET


def test_no_exit_when_inside_range():
    pos = _pos(Side.LONG, 100.0, stop=99.0, target=103.0)
    assert check_exit(pos, _bar(100.2, high=101.0, low=99.5, close=100.8)) is None


def test_slippage_is_always_adverse():
    assert fill_price(100.0, side=1, slippage_bps=5.0) > 100.0
    assert fill_price(100.0, side=-1, slippage_bps=5.0) < 100.0


def test_cost_model_round_trip():
    costs = CostModel(maker_fee_bps=10, taker_fee_bps=10, slippage_bps=1, spread_bps=2)
    rt = costs.round_trip_bps("market")
    assert rt == 2 * (10 + 2 + 1) * 1.0      # entry + exit
    assert costs.cost_of_fill(100.0, 2.0) > 0


def test_maker_is_cheaper_than_taker():
    costs = CostModel(maker_fee_bps=1, taker_fee_bps=10, slippage_bps=1, spread_bps=2)
    assert costs.round_trip_bps("limit") < costs.round_trip_bps("market")