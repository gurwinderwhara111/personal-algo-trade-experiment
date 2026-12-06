"""Exit-geometry tests: cents targets, partial profit, cost coverage."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import load_config, get_market_config
from src.core.models import Regime, Side
from src.intelligence.news_filter import NewsFilter
from src.risk.portfolio_limits import PortfolioLimits
from src.risk.risk_manager import RiskManager
from src.risk.stop_manager import StopManager
from src.risk.target_manager import TargetManager
from src.core.models import Position, Trade


CFG = load_config()
MARKET = get_market_config(CFG, "btc")
EXEC = CFG["execution"]
EXEC["exits"] = {"mode": "cents", "target_cents": 20.0,
                 "min_net_cents_after_costs": 2.0}


def _signal(entry=42000.0, stop=41500.0, side=Side.LONG, mode="cents", cents=20.0):
    from src.core.models import Signal
    return Signal(
        timestamp=pd.Timestamp("2024-01-01", tz="UTC"), symbol="BTCUSDT",
        strategy="t", side=side, entry_price=entry, stop_loss=stop,
        take_profit=43000.0, score=0.8, target_mode=mode, target_cents=cents,
        regime=Regime.WEAK_TREND.value,
    )


def _manager():
    limits = PortfolioLimits(
        daily_loss_pct=1.0, max_consecutive_losses=3, max_trades_per_day=100,
        max_concurrent_per_symbol=1, max_allocation_pct=95.0, allow_martingale=False,
    )
    return RiskManager(
        market=MARKET, execution=EXEC, limits=limits, news=NewsFilter(None),
        min_net_reward_risk=0.05, risk_cfg={"risk_per_trade_pct": 0.25},
    )


def test_cents_target_becomes_a_price_level_above_entry():
    """A 20c target becomes a real, orderable price level above entry."""
    sig = _signal()
    verdict = _manager().evaluate(
        signal=sig, equity=100.0, ts=pd.Timestamp("2024-01-01", tz="UTC"),
        spread_bps=2.0, liquidity_notional=1e6, open_position_count=0,
    )
    assert verdict.approved, verdict.reason
    assert sig.take_profit > sig.entry_price
    move = sig.take_profit - sig.entry_price
    expected = (sig.target_cents / 100.0) / verdict.sizing.quantity
    assert abs(move - expected) / expected < 0.05


def test_cents_target_vetoed_when_position_is_too_large():
    """Fees must be a small share of what we book, or the trade is skipped."""
    sig = _signal(cents=20.0)
    verdict = _manager().evaluate(
        signal=sig, equity=50_000.0, ts=pd.Timestamp("2024-01-01", tz="UTC"),
        spread_bps=2.0, liquidity_notional=1e6, open_position_count=0,
    )
    assert not verdict.approved
    assert "not profitable after" in verdict.reason


def test_cents_target_must_survive_fees():
    """10c on a fat position is pure fee - it must be vetoed."""
    sig = _signal(cents=1.0)
    # Force a large position so fees exceed the tiny target.
    verdict = _manager().evaluate(
        signal=sig, equity=50_000.0, ts=pd.Timestamp("2024-01-01", tz="UTC"),
        spread_bps=2.0, liquidity_notional=1e6, open_position_count=0,
    )
    assert not verdict.approved
    assert "not profitable after" in verdict.reason


def test_tiny_cents_target_is_vetoed_not_upsized():
    verdict = _manager().evaluate(
        signal=_signal(cents=0.5), equity=10_000.0,
        ts=pd.Timestamp("2024-01-01", tz="UTC"), spread_bps=2.0,
        liquidity_notional=1e6, open_position_count=0,
    )
    assert not verdict.approved


def _pos() -> Position:
    trade = Trade(
        symbol="BTCUSDT", strategy="t", side=Side.LONG,
        entry_time=pd.Timestamp("2024-01-01", tz="UTC"), entry_price=100.0,
        quantity=10.0, initial_quantity=10.0, stop_loss=98.0, take_profit=102.0,
        partial_cents=10.0, partial_fraction=0.5,
    )
    return Position(trade=trade, initial_stop=98.0)


def _bar(o, h, l, c, atr=1.0) -> pd.Series:
    return pd.Series({"open": o, "high": h, "low": l, "close": c, "atr14": atr})


def test_partial_level_is_computed_from_cents():
    pos = _pos()
    TargetManager(mode="cents_trail").attach_partial_level(pos)
    # 10 cents = $0.10 across 10 units -> 1 cent per unit.
    assert abs(pos.partial_price - 100.01) < 1e-9


def test_partial_triggers_only_above_level():
    pos = _pos()
    TargetManager(mode="cents_trail").attach_partial_level(pos)
    assert not TargetManager(mode="cents_trail").should_take_partial(pos, _bar(100, 100.005, 99.9, 100.0))
    assert TargetManager(mode="cents_trail").should_take_partial(pos, _bar(100, 100.02, 99.9, 100.015))


def test_cost_cover_stop_never_widens():
    """After a partial, the stop must move UP (never back down)."""
    stops = StopManager()
    pos = _pos()
    pos.trade.stop_loss = 98.0
    stops._move_to_cost_cover(pos, _bar(100, 100.5, 99.8, 100.2))
    covered = pos.trade.stop_loss
    assert covered > 98.0                       # it tightened
    pos.trade.stop_loss = 99.0                  # a later, better stop
    stops._move_to_cost_cover(pos, _bar(100, 100.5, 99.9, 100.2))
    assert pos.trade.stop_loss >= covered       # still never lower


def test_stop_manager_never_widens_a_stop():
    stops = StopManager()
    trade = Trade(
        symbol="X", strategy="t", side=Side.LONG,
        entry_time=pd.Timestamp("2024-01-01", tz="UTC"), entry_price=100.0,
        quantity=1.0, initial_quantity=1.0, stop_loss=95.0, take_profit=110.0,
    )
    pos = Position(trade=trade, initial_stop=95.0)
    # Long sequence of falling bars: the stop may only stay or tighten, never move down.
    previous = pos.trade.stop_loss
    for price in (99, 98.5, 97, 96, 96.5, 95.5):
        row = _bar(close_price := price, price, price, price)
        del close_price
        stops.update(pos, row)
        assert pos.trade.stop_loss >= previous - 1e-9
        previous = pos.trade.stop_loss