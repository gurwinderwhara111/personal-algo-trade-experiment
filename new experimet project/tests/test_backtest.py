"""Backtest engine tests: accounting identity and no-look-ahead behaviour."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.backtest.event_engine import BacktestEngine
from src.backtest.portfolio import Portfolio
from src.config import load_config, get_market_config
from src.core.models import Position, Side, Trade
from src.features.feature_builder import build_features
from src.feeds.synthetic_feed import generate_synthetic_ohlcv
from src.intelligence.regime_detector import RegimeThresholds, classify_regimes
from src.intelligence.session_detector import add_session
from src.strategies.trend_pullback import TrendPullbackStrategy
from src.strategies.vwap_reversion import VWAPReversionStrategy
from src.strategies.breakout_retest import BreakoutRetestStrategy
from src.strategies.liquidity_sweep import LiquiditySweepStrategy


CFG = load_config()
MARKET = get_market_config(CFG, "btc")
EXEC = CFG["execution"]
START_EQUITY = 100.0


def _frame(n_bars: int = 3000, seed: int = 7) -> pd.DataFrame:
    df = generate_synthetic_ohlcv(n_bars=n_bars, seed=seed)
    feats = build_features(df)
    feats["regime"] = classify_regimes(feats, RegimeThresholds())
    feats = add_session(feats, MARKET.get("session_calendar", "crypto_24_7"))
    return feats


def _strategies() -> list:
    return [
        TrendPullbackStrategy(), VWAPReversionStrategy(),
        BreakoutRetestStrategy(), LiquiditySweepStrategy(),
    ]


def _engine(features, cost_multiplier: float = 1.0, warmup: int = 260) -> BacktestEngine:
    return BacktestEngine(
        features=features, strategies=_strategies(), market=MARKET, execution=EXEC,
        risk=CFG, starting_equity=START_EQUITY, warmup_bars=warmup,
        cost_multiplier=cost_multiplier,
    )


def test_engine_runs_and_accounts_cleanly():
    result = _engine(_frame()).run()
    assert result.n_bars == 3000
    # Every closed trade must have coherent accounting.
    for t in result.trades:
        assert t.exit_time is not None
        assert t.initial_quantity > 0          # sized position at entry
        assert abs(t.net_pnl - (t.gross_pnl - t.fees)) < 1e-9
        assert t.exit_reason is not None
    # Equity curve is monotone in time.
    times = [ts for ts, _ in result.equity_curve]
    assert times == sorted(times)


def test_equity_curve_matches_trade_ledger():
    result = _engine(_frame()).run()
    realised = sum(t.net_pnl for t in result.trades)
    final_equity = result.equity_curve[-1][1]
    # Final equity equals start + all realised PnL (no position left open).
    assert abs((START_EQUITY + realised) - final_equity) < 0.5, (
        START_EQUITY + realised, final_equity
    )


def test_no_lookahead_future_bars_change_nothing():
    """Appending future bars must not alter earlier trades - proves no peeking."""
    short_frame = _frame(3000, seed=11)
    long_frame = _frame(3600, seed=11)   # same seed -> same history, more future

    a = _engine(short_frame, cost_multiplier=0.1).run()   # cheap fees -> many trades
    b = _engine(long_frame, cost_multiplier=0.1).run()

    def key(t):
        return (str(t.entry_time), t.strategy, t.side.value, round(t.entry_price, 8))

    shared = [t for t in a.trades if str(t.entry_time) < str(long_frame.index[3000])]
    assert shared, "expected some trades to exercise this test"
    for t in shared:
        match = [y for y in b.trades if key(y) == key(t)]
        assert match, f"trade {key(t)} is not reproducible in the longer run"
        assert abs(match[0].net_pnl - t.net_pnl) < 1e-9, "future bars changed past PnL"
        assert match[0].exit_price == t.exit_price, "future bars changed past exit price"


def test_doubling_costs_cannot_improve_results():
    """A stress requirement: worse costs must never look better."""
    cheap = _engine(_frame(2500, seed=5), cost_multiplier=0.1).run()
    dear = _engine(_frame(2500, seed=5), cost_multiplier=3.0).run()
    assert cheap.metrics.total_net_pnl >= dear.metrics.total_net_pnl


def test_signal_funnel_is_logged():
    result = _engine(_frame(2500, seed=13)).run()
    every = result.signals + result.rejected
    approved = [s for s in result.signals if s.get("status") == "approved"]
    assert len(every) >= len(result.trades) + len(result.rejected)
    assert len(approved) >= len(result.trades)     # every trade had a logged signal
    for s in result.rejected:
        assert "reason" in s["status"] or "rejected" in s["status"]


def test_engine_survives_zero_signals():
    features = _frame(1200, seed=21)
    engine = BacktestEngine(
        features=features, strategies=[], market=MARKET, execution=EXEC,
        risk=CFG, starting_equity=START_EQUITY, warmup_bars=260,
    )
    result = engine.run()
    assert result.trades == [] and result.n_bars == len(features)