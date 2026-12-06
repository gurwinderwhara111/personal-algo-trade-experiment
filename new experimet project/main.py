"""Entry point: run the multi-market scalper research pipeline end to end.

Examples
--------
    python main.py                          # BTC on synthetic/auto data
    python main.py --market btc --bars 20000
    python main.py --stress 2.0              # double costs, slippage, spread
    python main.py --strategy trend_pullback
    python main.py --walk-forward --folds 3
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.backtest.event_engine import BacktestEngine
from src.backtest.walk_forward import walk_forward
from src.config import get_market_config, load_config, project_path
from src.core.logger import get_logger
from src.data.downloader import load_or_fetch_ohlcv
from src.data.validator import save_validated, validate
from src.features.feature_builder import build_features
from src.features.multi_timeframe import add_higher_timeframes
from src.feeds.synthetic_feed import generate_synthetic_ohlcv
from src.intelligence.regime_detector import RegimeThresholds, classify_regimes
from src.intelligence.session_detector import add_session
from src.monitoring.dashboard import save_dashboard
from src.monitoring.report import format_report, write_reports
from src.monitoring.trade_journal import TradeJournal
from src.strategies.breakout_retest import BreakoutRetestStrategy
from src.strategies.liquidity_sweep import LiquiditySweepStrategy
from src.strategies.trend_pullback import TrendPullbackStrategy
from src.strategies.vwap_reversion import VWAPReversionStrategy

logger = get_logger("main")


def build_data(cfg: dict, market_cfg: dict, args) -> tuple:
    symbol = market_cfg["symbol"]
    interval = market_cfg["data"]["interval"]

    if args.bars and args.bars > 0:
        df = generate_synthetic_ohlcv(
            n_bars=args.bars, interval=interval, seed=cfg.get("random_seed", 7)
        )
        logger.info("generated %d synthetic bars for %s", len(df), symbol)
    else:
        df = load_or_fetch_ohlcv(cfg, market_cfg, force=args.force_download)
    return df, symbol, interval


def run_pipeline(cfg, market_cfg, args) -> int:
    if getattr(args, "equity", None):
        cfg["starting_equity"] = float(args.equity)
    symbol = market_cfg["symbol"]
    interval = market_cfg["data"]["interval"]
    exec_cfg = cfg.get("execution", {})
    risk_cfg = cfg

    logger.info("loading data for %s %s", symbol, interval)
    df, _, _ = build_data(cfg, market_cfg, args)
    if df.empty:
        logger.error("no data available")
        return 1

    logger.info("validating data (%d rows)", len(df))
    from src.data.validator import validate as validate_frame
    df, report = validate_frame(df, symbol)
    if not report.ok:
        logger.warning("validation issues: %s", report.notes)

    logger.info("building features")
    feats = build_features(df)
    # Higher-timeframe context, aligned using only completed candles.
    timeframes = tuple(
        cfg.get("research", {}).get("higher_timeframes", ("5m", "15m", "1h"))
    )
    feats = add_higher_timeframes(feats, timeframes=timeframes,
                                   base_interval=market_cfg.get("base_timeframe", "1m"))
    feats["regime"] = classify_regimes(feats, RegimeThresholds())
    feats = add_session(feats, market_cfg.get("session_calendar", "crypto_24_7"))
    logger.info("features: %d bars x %d columns", len(feats), len(feats.columns))

    strategies = [
        TrendPullbackStrategy(),
        VWAPReversionStrategy(),
        BreakoutRetestStrategy(),
        LiquiditySweepStrategy(),
    ]
    # Exit geometry from config (cents target / partial runner / R-multiple).
    exits_cfg = exec_cfg.get("exits", {})
    for strategy in strategies:
        strategy.target_mode = args.exit_mode or exits_cfg.get("mode", "r_multiple")
        strategy.target_cents = args.target_cents or exits_cfg.get("target_cents")
        strategy.target_bps = args.target_bps or exits_cfg.get("target_bps")
        strategy.partial_cents = args.partial_cents or exits_cfg.get("partial_cents")
        strategy.partial_fraction = float(exits_cfg.get("partial_fraction", 0.5))
    if args.strategy:
        wanted = set(args.strategy.split(","))
        strategies = [s for s in strategies if s.name in wanted] or strategies

    if args.research:
        from src.research import research_programme as rp

        logger.info("running research programme (stage 3 / 7 / frequency / capital)")
        report = rp.ResearchReport()
        report.strategy_results = rp.strategy_comparison(
            feats, strategies, market_cfg, exec_cfg, risk_cfg,
            equity=float(cfg.get("starting_equity", 100.0)), warmup=args.warmup,
        )
        if args.sweep:
            from src.strategies.base import Strategy  # noqa: F401

            def factory(params):
                return [
                    TrendPullbackStrategy(reward_risk=params["reward_risk"],
                                          stop_atr_buffer=params["stop_atr_buffer"]),
                    LiquiditySweepStrategy(reward_risk=params["reward_risk"],
                                           stop_atr_buffer=params["stop_atr_buffer"]),
                    BreakoutRetestStrategy(stop_atr_buffer=params["stop_atr_buffer"]),
                ]

            grid = [
                {"reward_risk": rr, "stop_atr_buffer": st}
                for rr in (1.0, 1.3, 1.6, 2.0)
                for st in (0.2, 0.35, 0.5)
            ]
            sweep = rp.parameter_sweep(
                feats, factory, grid, market_cfg, exec_cfg, risk_cfg,
                equity=float(cfg.get("starting_equity", 100.0)), warmup=args.warmup,
            )
            print(rp.format_sweep(sweep))
            print()
        report.benchmark = rp.random_entry_benchmark(
            feats, n_trades=args.benchmark, seed=cfg.get("random_seed", 7),
        )
        report.stress_results = rp.stress_tests(
            feats, strategies, market_cfg, exec_cfg, risk_cfg,
            equity=float(cfg.get("starting_equity", 100.0)), warmup=args.warmup,
        )
        report.frequency_results = rp.frequency_configs(
            feats, strategies, market_cfg, exec_cfg, risk_cfg,
            configs=cfg.get("frequency_configs", []),
            equity=float(cfg.get("starting_equity", 100.0)), warmup=args.warmup,
        )
        best = max(report.strategy_results, key=lambda r: r.expectancy_r)
        has_edge = best.expectancy_r > 0

        # Capital analysis uses the full multi-engine run.
        engine = BacktestEngine(
            features=feats, strategies=strategies, market=market_cfg, execution=exec_cfg,
            risk=risk_cfg,
            starting_equity=float(cfg.get("starting_equity", 100.0)),
            warmup_bars=args.warmup, cost_multiplier=args.stress,
        )
        combined = engine.run()
        risk_block = risk_cfg.get("risk", risk_cfg)
        report.capital = rp.capital_analysis(
            result=combined,
            starting_equity=float(cfg.get("starting_equity", 100.0)),
            risk_per_trade_pct=float(risk_block.get("risk_per_trade_pct", 0.25)),
            target_daily_usd=float(getattr(args, "target_daily", 10.0)),
        )
        logger.info("combined run: %d trades, expectancy %+.4fR",
                    combined.metrics.n_trades, combined.metrics.avg_r)
        report.verdict = (
            f"best engine '{best.name}' shows {best.expectancy_r:+.3f}R per trade "
            f"on {best.trades} trades; "
            + ("edge demonstrated -> proceed to paper trading."
               if has_edge else "no engine has positive expectancy after costs -> DO NOT "
              "commit capital; iterate on the strategy, then re-test.")
        )
        print(rp.format_research_report(report, market_cfg, interval))
        (reports_dir := project_path(cfg, "reports")).mkdir(parents=True, exist_ok=True)
        (reports_dir / "research_report.txt").write_text(
            rp.format_research_report(report, market_cfg, interval), encoding="utf-8"
        )
        return 0

    if args.walk_forward:
        logger.info("walk-forward validation over %d folds", args.folds)
        param_grid = [(rr,) for rr in (1.3, 1.6, 2.0, 2.5)]

        def factory(params):
            return [TrendPullbackStrategy(reward_risk=params[0])]

        wf, meta = walk_forward(
            features=feats, strategy_factory=factory, param_grid=param_grid,
            market=market_cfg, execution=exec_cfg, risk=risk_cfg,
            starting_equity=float(cfg.get("risk", {}).get("starting_equity", 100.0)),
            folds=args.folds,
        )
        print("\n".join([
            "=" * 66,
            " WALK-FORWARD OUT-OF-SAMPLE RESULTS",
            "=" * 66,
            *(f" fold {f.fold}: params={f.best_param} train_exp={f.train_expectancy:.6f} "
              f"test_exp={f.test_expectancy:.6f} test_net=${f.test_net_pnl:.2f} "
              f"n={f.test_trades}" for f in wf.folds),
            "-" * 66,
            f" OOS trades      : {wf.out_of_sample_trades}",
            f" OOS net PnL      : ${wf.out_of_sample_net_pnl:.2f}",
            f" OOS expectancy   : ${wf.out_of_sample_expectancy:.6f}",
            f" OOS win rate     : {wf.out_of_sample_win_rate:.2%}",
            "=" * 66,
        ]))
        return 0

    logger.info("running backtest")
    engine = BacktestEngine(
        features=feats,
        strategies=strategies,
        market=market_cfg,
        execution=exec_cfg,
        risk=risk_cfg,
        starting_equity=float(cfg.get("risk", {}).get("starting_equity", 100.0)),
        warmup_bars=args.warmup,
        cost_multiplier=args.stress,
        max_trades_per_day=args.max_trades_per_day,
    )
    result = engine.run()

    reports_dir = project_path(cfg, "reports")
    extra = {
        "cost multiplier": f"{args.stress:.2f}x",
        "strategies": ", ".join(s.name for s in strategies),
    }
    report_text = format_report(result, market_cfg, interval, extra)
    print(report_text)
    write_reports(result, reports_dir, market_cfg, interval)
    TradeJournal(reports_dir / "trade_journal.jsonl").write(result.trades)
    chart = save_dashboard(result, reports_dir / "dashboard.png")
    logger.info("artefacts written to %s", reports_dir)

    if args.validate and result.signals:
        rejected = sum(1 for s in result.signals if s["status"] != "approved")
        logger.info("signal funnel: %d signals, %d rejected", len(result.signals), rejected)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="multi-market scalper research platform")
    parser.add_argument("--market", default=None, help="btc | eurusd | gold")
    parser.add_argument("--bars", type=int, default=0, help="force N synthetic bars")
    parser.add_argument("--stress", type=float, default=1.0,
                        help="multiply fees/spread/slippage (e.g. 2.0 = double costs)")
    parser.add_argument("--strategy", default=None,
                        help="comma list: trend_pullback,vwap_reversion,breakout_retest,liquidity_sweep")
    parser.add_argument("--max-trades-per-day", type=int, default=None)
    parser.add_argument("--warmup", type=int, default=260)
    parser.add_argument("--walk-forward", action="store_true")
    parser.add_argument("--exit-mode", default=None,
                        choices=["r_multiple", "cents", "cents_trail", "bps"],
                        help="exit geometry (overrides config)")
    parser.add_argument("--target-cents", type=float, default=None,
                        help="absolute dollar take-profit, e.g. 20")
    parser.add_argument("--zone", type=float, default=None,
                        help="require price within X*ATR of EMA20 (pullback zone)")
    parser.add_argument("--target-bps", type=float, default=None,
                        help="scale-free target as bps of notional")
    parser.add_argument("--partial-cents", type=float, default=None,
                        help="first slice for cents_trail")
    parser.add_argument("--sweep", action="store_true",
                        help="grid-search reward:risk x stop ATR buffer")
    parser.add_argument("--benchmark", type=int, default=200,
                        help="number of random-entry benchmark trades")
    parser.add_argument("--equity", type=float, default=None,
                        help="override starting simulated equity")
    parser.add_argument("--target-daily", type=float, default=10.0,
                        help="daily income target used for the capital analysis")
    parser.add_argument("--research", action="store_true",
                        help="run the staged research programme (per-strategy, stress, frequency, capital)")
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--validate", action="store_true", default=True)
    args = parser.parse_args()

    cfg = load_config()
    market_key = args.market or cfg.get("active_market", "btc")
    if market_key not in cfg.get("universe", {}):
        parser.error(f"market '{market_key}' is not in the universe")
    market_cfg = get_market_config(cfg, market_key)
    if not market_cfg.get("enabled", True):
        logger.warning("market '%s' is disabled; enable it once a real feed is chosen",
                       market_key)

    return run_pipeline(cfg, market_cfg, args)


if __name__ == "__main__":
    raise SystemExit(main())