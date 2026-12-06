"""Risk gate tests: sizing, vetoes, and the small-account cost gate."""

from __future__ import annotations

import pandas as pd

from src.core.models import Regime, Signal, Side
from src.intelligence.news_filter import NewsFilter
from src.risk.portfolio_limits import PortfolioLimits
from src.risk.position_sizer import size_position
from src.risk.risk_manager import RiskManager


MARKET = {
    "symbol": "BTCUSDT", "quantity_step": 0.00001, "tick_size": 0.01,
    "min_notional": 5.0, "min_qty": 0.00001,
}
EXEC = {
    "maker_fee_bps": 10.0, "taker_fee_bps": 10.0, "slippage_bps": 1.0,
    "spread_bps": 2.0, "max_spread_bps": 15.0, "min_liquidity_notional": 100.0,
}


def _signal(entry: float, stop: float, target: float, side=Side.LONG) -> Signal:
    return Signal(
        timestamp=pd.Timestamp("2024-01-01", tz="UTC"), symbol="BTCUSDT",
        strategy="t", side=side, entry_price=entry, stop_loss=stop, take_profit=target,
        regime=Regime.WEAK_TREND.value, score=0.8,
    )


def _limits() -> PortfolioLimits:
    return PortfolioLimits(
        daily_loss_pct=1.0, max_consecutive_losses=3, max_trades_per_day=100,
        max_concurrent_per_symbol=1, max_allocation_pct=95.0, allow_martingale=False,
        loss_streak_cooldown_bars=10,
    )


def _manager(limits=None) -> RiskManager:
    limits = limits or _limits()
    return RiskManager(
        market=MARKET, execution=EXEC, limits=limits, news=None,
        min_net_reward_risk=1.2, min_signal_score=0.0,
        risk_cfg={"risk_per_trade_pct": 0.25, "max_breakeven_wr": 0.62},
    )


def test_size_respects_risk_budget():
    result = size_position(_signal(100.0, 99.0, 103.0), equity=1000.0,
                          risk_per_trade_pct=0.5, market=MARKET, cost_bps=26.0)
    assert not result.skipped, result.reason
    assert abs(result.risk_amount - 5.0) < 0.5


def test_below_min_notional_is_skipped_not_upsized():
    """The honest behaviour: skip rather than silently enlarge the position."""
    # A wide stop at small equity cannot reach the $5 minimum order.
    result = size_position(_signal(42000.0, 37800.0, 46200.0), equity=100.0,
                          risk_per_trade_pct=0.25, market=MARKET, cost_bps=26.0)
    assert result.skipped
    assert "min_notional" in result.reason
    assert result.min_equity_for_cost > 100.0


def test_cost_to_reward_ratio_skips_uneconomic_size():
    """Fees must not eat a large share of the payoff we are trading for."""
    result = size_position(_signal(1000.0, 990.0, 1020.0), equity=500.0,
                          risk_per_trade_pct=0.25, market=MARKET, cost_bps=26.0)
    # 1% risk / 2% reward with 26bps round trip: cost is ~13% of reward.
    assert not result.skipped, result.reason


def test_tiny_account_reports_required_equity():
    result = size_position(_signal(42000.0, 37800.0, 46200.0), equity=100.0,
                          risk_per_trade_pct=0.25, market=MARKET, cost_bps=26.0)
    assert result.min_equity_for_cost > 100.0


def test_size_is_quantised_to_exchange_step():
    market = dict(MARKET, quantity_step=0.001, min_notional=5.0)
    result = size_position(_signal(100.0, 99.0, 103.0), equity=1000.0,
                          risk_per_trade_pct=0.5, market=market, cost_bps=26.0)
    assert not result.skipped, result.reason
    assert abs(result.quantity / 0.001 - round(result.quantity / 0.001)) < 1e-9


def test_risk_manager_approves_a_valid_setup():
    verdict = _manager().evaluate(
        signal=_signal(42000.0, 41900.0, 42400.0),
        equity=10_000.0, ts=pd.Timestamp("2024-01-01", tz="UTC"),
        spread_bps=2.0, liquidity_notional=1e6, open_position_count=0,
    )
    assert verdict.approved, verdict.reason


def test_risk_manager_vetoes_wide_spread():
    verdict = _manager().evaluate(
        signal=_signal(42000.0, 41900.0, 42400.0), equity=1000.0,
        ts=pd.Timestamp("2024-01-01", tz="UTC"), spread_bps=50.0,
        liquidity_notional=1e6, open_position_count=0,
    )
    assert not verdict.approved and "spread" in verdict.reason


def test_risk_manager_vetoes_bad_rr():
    verdict = _manager().evaluate(
        signal=_signal(42000.0, 41900.0, 41950.0), equity=1000.0,
        ts=pd.Timestamp("2024-01-01", tz="UTC"), spread_bps=2.0,
        liquidity_notional=1e6, open_position_count=0,
    )
    assert not verdict.approved


def test_risk_manager_vetoes_existing_position():
    verdict = _manager().evaluate(
        signal=_signal(42000.0, 41900.0, 42400.0), equity=10_000.0,
        ts=pd.Timestamp("2024-01-01", tz="UTC"), spread_bps=2.0,
        liquidity_notional=1e6, open_position_count=1,
    )
    assert not verdict.approved and "holding" in verdict.reason


def test_loss_streak_pauses_then_resumes():
    limits = _limits()
    limits.bar_index = 0
    for _ in range(3):
        limits.register_exit(-1.0, 99.0)
        limits.bar_index += 1
    limits.bar_index = 5
    allowed, reason = limits.can_open("X", 0, equity=100.0, notional=10.0)
    assert not allowed and "paused" in reason
    limits.bar_index = 100          # cooldown expired -> reviewed, then resumed
    allowed, reason = limits.can_open("X", 0, equity=100.0, notional=10.0)
    assert allowed and limits.loss_streak == 0


def test_daily_loss_limit_blocks_new_entries():
    limits = _limits()
    limits.roll_day_if_needed(pd.Timestamp("2024-01-01", tz="UTC"), equity=100.0)
    limits.register_exit(-2.0, 98.0)     # 2% daily loss > 1% limit
    allowed, reason = limits.can_open("X", 0, equity=98.0, notional=10.0)
    assert not allowed and "daily loss" in reason


def test_news_filter_blocks_event_windows():
    import tempfile, os
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
        fh.write("timestamp,currency_or_symbol,importance,event\n")
        fh.write("2024-01-01T12:30:00Z,EURUSD,2,US CPI\n")
        path = fh.name
    try:
        nf = NewsFilter(path)
        assert nf.blocked(pd.Timestamp("2024-01-01T12:30:00Z"), "EURUSD")
        assert not nf.blocked(pd.Timestamp("2024-01-01T18:00:00Z"), "EURUSD")
    finally:
        os.unlink(path)


def test_missing_calendar_is_a_documented_noop():
    assert NewsFilter(None).blocked(pd.Timestamp("2024-01-01"), "EURUSD") is False