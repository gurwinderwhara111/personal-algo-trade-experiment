"""Batch runner for repeated research runs (stress, frequency, seeds).

    python scripts/run_backtest.py --bars 9000 --seeds 5 --stress 1,2,3
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.backtest.event_engine import BacktestEngine
from src.config import load_config, project_path
from src.features.feature_builder import build_features
from src.features.multi_timeframe import add_higher_timeframes
from src.intelligence.regime_detector import RegimeThresholds, classify_regimes
from src.intelligence.session_detector import add_session
from src.monitoring.report import write_reports
from src.strategies.breakout_retest import BreakoutRetestStrategy
from src.strategies.liquidity_sweep import LiquiditySweepStrategy
from src.strategies.trend_pullback import TrendPullbackStrategy
from src.strategies.vwap_reversion import VWAPReversionStrategy


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bars", type=int, default=9000)
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--stress", default="1,2")
    parser.add_argument("--equity", type=float, default=100.0)
    args = parser.parse_args()

    cfg = load_config()
    from src.feeds.synthetic_feed import generate_synthetic_ohlcv

    multipliers = [float(x) for x in args.stress.split(",") if x]
    strategies = [
        TrendPullbackStrategy(), VWAPReversionStrategy(),
        BreakoutRetestStrategy(), LiquiditySweepStrategy(),
    ]
    reports_dir = project_path(cfg, "reports")

    for seed in range(1, args.seeds + 1):
        df = generate_synthetic_ohlcv(n_bars=args.bars, seed=seed)
        feats = build_features(df)
        feats = add_higher_timeframes(feats, ("5m", "15m", "1h"))
        feats["regime"] = classify_regimes(feats, RegimeThresholds())
        feats = add_session(feats, "crypto_24_7")
        for mult in multipliers:
            out_dir = reports_dir / f"seed{seed}_stress{mult:g}x"
            result = BacktestEngine(
                features=feats, strategies=strategies,
                market=cfg["universe"]["btc"], execution=cfg["execution"], risk=cfg,
                starting_equity=args.equity, cost_multiplier=mult,
            ).run()
            write_reports(result, out_dir, cfg["universe"]["btc"], "1m")
            print(f"seed={seed} stress={mult:g}x trades={result.metrics.n_trades} "
                  f"net=${result.metrics.total_net_pnl:.2f} "
                  f"expR={result.metrics.avg_r:+.3f} wr={result.metrics.win_rate:.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())