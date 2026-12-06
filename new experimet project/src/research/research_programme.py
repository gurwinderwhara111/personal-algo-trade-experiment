"""The staged research programme from the build plan.

Each gate must pass before the next one is meaningful:

  Stage 3  Individual strategy tests      (per engine, net of costs)
  Stage 5  Chronological validation       (walk-forward, OOS only)
  Stage 7  Stress testing                (worse costs/latency)
  Stage 8  Trade-frequency configurations (quality-first vs 10/25/50/100)
  Capital  What equity a measured edge would need for a given income target

Nothing here optimises win rate. Net expectancy after costs is the objective.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.backtest.event_engine import BacktestEngine, BacktestResult
from src.backtest.performance import Metrics
from src.core.logger import get_logger

logger = get_logger("research")


@dataclass
class StrategyResult:
    name: str
    trades: int
    net_pnl: float
    win_rate: float
    expectancy: float
    expectancy_r: float
    max_drawdown_pct: float
    profit_factor: float


@dataclass
class ResearchReport:
    strategy_results: list[StrategyResult] = field(default_factory=list)
    stress_results: list[dict] = field(default_factory=list)
    frequency_results: list[dict] = field(default_factory=list)
    benchmark: dict = field(default_factory=dict)
    capital: dict = field(default_factory=dict)
    verdict: str = ""


def _run(features, strategies_arg, market, execution, risk, equity, warmup=260, **kw) -> BacktestResult:
    # Accept either a single strategy or a list of them.
    if hasattr(strategies_arg, "name"):
        strategies_arg = [strategies_arg]
    engine = BacktestEngine(
        features=features, strategies=list(strategies_arg), market=market, execution=execution,
        risk=risk, starting_equity=equity, warmup_bars=warmup, **kw,
    )
    return engine.run()


def strategy_comparison(features, strategies, market, execution, risk,
                        equity: float = 100.0, warmup: int = 260) -> list[StrategyResult]:
    """Stage 3: test each engine independently. Never judge them combined first."""
    out = []
    for strategy in strategies:
        res = _run(features, strategy, market, execution, risk, equity, warmup)
        m: Metrics = res.metrics
        out.append(StrategyResult(
            name=strategy.name, trades=m.n_trades, net_pnl=m.total_net_pnl,
            win_rate=m.win_rate, expectancy=m.expectancy, expectancy_r=m.avg_r,
            max_drawdown_pct=m.max_drawdown_pct, profit_factor=m.profit_factor,
        ))
    return out


def stress_tests(features, strategies, market, execution, risk, equity: float = 100.0,
                 multipliers=(0.5, 1.0, 2.0, 3.0), warmup: int = 260) -> list[dict]:
    """Stage 7: the same strategy must survive worse costs, not just base costs."""
    out = []
    for mult in multipliers:
        res = _run(features, strategies, market, execution, risk, equity, warmup,
                   cost_multiplier=mult)
        m = res.metrics
        out.append({
            "cost_multiplier": mult, "trades": m.n_trades,
            "net_pnl": m.total_net_pnl, "expectancy": m.expectancy,
            "expectancy_r": m.avg_r, "win_rate": m.win_rate,
            "max_drawdown_pct": m.max_drawdown_pct,
        })
    return out


def frequency_configs(features, strategies, market, execution, risk,
                      configs: list[dict], equity: float = 100.0,
                      warmup: int = 260) -> list[dict]:
    """Compare operating configurations instead of forcing a trade quota."""
    out = []
    for cfg in configs:
        res = _run(features, strategies, market, execution, risk, equity, warmup,
                   max_trades_per_day=int(cfg["max_trades_per_day"]))
        m = res.metrics
        out.append({
            "name": cfg["name"], "cap": cfg["max_trades_per_day"],
            "trades": m.n_trades, "trades_per_day": m.trades_per_day,
            "net_pnl": m.total_net_pnl, "expectancy": m.expectancy,
            "expectancy_r": m.avg_r, "max_drawdown_pct": m.max_drawdown_pct,
        })
    return out


def random_entry_benchmark(
    features: pd.DataFrame,
    n_trades: int = 200,
    stop_atr_mult: float = 1.0,
    reward_risk: float = 2.0,
    equity: float = 100.0,
    risk_pct: float = 0.25,
    seed: int = 12345,
    cost_bps: float = 26.0,
) -> dict:
    """Null hypothesis: same geometry, entries at random.

    A strategy engine only has edge if it beats this. On a random walk it
    should be within noise of it; anything below it is worse than chance.
    """
    rng = np.random.default_rng(seed)
    close = features["close"].to_numpy()
    atr = features["atr14"].to_numpy()
    high = features["high"].to_numpy()
    low = features["low"].to_numpy()
    volume = features["volume"].to_numpy() if "volume" in features else np.ones(len(close))

    results = []
    start = 300
    n = len(close)
    horizon = 30
    for _ in range(n_trades):
        i = int(rng.integers(start, max(start + 1, n - horizon)))
        entry = close[i]
        a = atr[i] if np.isfinite(atr[i]) and atr[i] > 0 else entry * 0.001
        stop = entry - stop_atr_mult * a
        target = entry + reward_risk * (entry - stop)
        qty = (equity * risk_pct / 100.0) / (entry - stop + entry * cost_bps / 10_000.0)
        if qty <= 0:
            continue
        exit_px, reason = _walk_exit(low, high, n, entry, stop, target, i + 1, horizon)
        if exit_px is None:
            continue
        gross = (exit_px - entry) * qty
        fee = qty * (entry + exit_px) * cost_bps / 10_000.0
        results.append({
            "net_pnl": gross - fee,
            "mfe_r": _mfe_r(high, entry, stop, i, horizon, n),
            "exit_reason": reason,
        })
    nets = np.array([r["net_pnl"] for r in results]) if results else np.array([0.0])
    mfe = np.array([r["mfe_r"] for r in results]) if results else np.array([0.0])
    return {
        "trades": len(results),
        "win_rate": float((nets > 0).mean()) if len(results) else 0.0,
        "expectancy": float(nets.mean()) if len(results) else 0.0,
        "avg_mfe_r": float(mfe.mean()),
        "pct_reaching_1r": float((mfe >= 1.0).mean()),
    }


def _walk_exit(low, high, close_len, entry, stop, target, start, horizon):
    for j in range(start, min(start + horizon, close_len)):
        stop_hit = low[j] <= stop
        target_hit = high[j] >= target
        if stop_hit and target_hit:
            return stop, "stop"          # conservative stop-first assumption
        if stop_hit:
            return stop, "stop"
        if target_hit:
            return target, "target"
    return None, None


def _mfe_r(high, entry, stop, i, horizon, close_len):
    best = entry
    for j in range(i + 1, min(i + 1 + horizon, close_len)):
        best = max(best, high[j])
    r = entry - stop
    return (best - entry) / r if r > 0 else 0.0


def parameter_sweep(
    features,
    strategy_factory,
    grid: list[dict],
    market, execution, risk, equity: float = 100.0, warmup: int = 260,
) -> list[dict]:
    """Grid search over trade geometry.

    Reported honestly: these are IN-SAMPLE numbers for each configuration. The
    chosen configuration must then pass the walk-forward test on untouched
    data before anyone believes it.
    """
    out: list[dict] = []
    for params in grid:
        strategies = strategy_factory(params)
        res = _run(features, strategies, market, execution, risk, equity, warmup)
        m = res.metrics
        out.append({
            "params": dict(params), "trades": m.n_trades,
            "net_pnl": m.total_net_pnl, "expectancy_r": m.avg_r,
            "win_rate": m.win_rate, "profit_factor": m.profit_factor,
            "max_drawdown_pct": m.max_drawdown_pct,
            "pct_2r": m.pct_reaching_2r, "trades_per_day": m.trades_per_day,
        })
    out.sort(key=lambda r: r["expectancy_r"], reverse=True)
    return out


def format_sweep(rows: list[dict]) -> str:
    lines = [" PARAMETER SWEEP (in-sample; must be confirmed out-of-sample)",
             f"   {'reward:risk':>11}{'stop ATR':>10}{'n':>6}{'win%':>8}{'exp R':>9}"
             f"{'net PnL':>11}{'2R%':>7}{'maxDD%':>8}"]
    for r in rows:
        p = r["params"]
        lines.append(
            f"   {p.get('reward_risk', float('nan')):>11}{p.get('stop_atr_buffer', float('nan')):>10}"
            f"{r['trades']:>6}{r['win_rate'] * 100:>8.1f}{r['expectancy_r']:>+9.3f}"
            f"{r['net_pnl']:>11.2f}{r['pct_2r'] * 100:>7.0f}{r['max_drawdown_pct']:>8.2f}"
        )
    return "\n".join(lines)


def capital_analysis(
    result: BacktestResult,
    starting_equity: float,
    risk_per_trade_pct: float,
    target_daily_usd: float = 10.0,
    horizon_days: int = 60,
) -> dict:
    """Honest capital arithmetic for an income target.

    ``avg_r`` is net expectancy per trade in units of initial risk, so the
    edge per dollar of risk is measured directly on the test data. If
    ``avg_r <= 0`` there is NO edge and no amount of capital makes this
    strategy produce income — that is reported as such.
    """
    m: Metrics = result.metrics
    out = {
        "measured_trades": m.n_trades,
        "measured_expectancy_r": m.avg_r,
        "measured_trades_per_day": m.trades_per_day,
        "risk_per_trade_pct": risk_per_trade_pct,
        "target_daily_usd": target_daily_usd,
        "has_edge": bool(m.avg_r > 0),
    }
    if not m.avg_r > 0:
        out.update({
            "required_equity": None,
            "message": (
                f"Measured expectancy is {m.avg_r:+.4f}R per trade on "
                f"{m.n_trades} trades: no demonstrated edge after costs, so NO "
                "amount of capital would make this setup reliably produce "
                f"${target_daily_usd:.0f}/day. Fix the edge before adding capital."
            ),
        })
        return out

    risk_fraction = risk_per_trade_pct / 100.0
    # Daily $ edge per $1 of equity.
    edge_per_day_per_equity = m.trades_per_day * risk_fraction * m.avg_r
    if edge_per_day_per_equity <= 0:
        out.update({"required_equity": None,
                    "message": "Positive per-trade edge but no trades/day measured."})
        return out
    required = target_daily_usd / edge_per_day_per_equity
    projected_daily = starting_equity * edge_per_day_per_equity
    out.update({
        "required_equity": required,
        "projected_daily_at_start": projected_daily,
        "return_multiple_needed": required / starting_equity if starting_equity else None,
        "message": (
            f"At {m.trades_per_day:.1f} trades/day and {m.avg_r:+.3f}R expectancy with "
            f"{risk_per_trade_pct:.2f}% risk per trade, $1 of equity earns "
            f"${edge_per_day_per_equity:.4f}/day. On ${starting_equity:.0f} that is "
            f"${projected_daily:.4f}/day — to reach ${target_daily_usd:.0f}/day you would need "
            f"~${required:,.0f} of equity ({required / max(starting_equity, 1e-9):,.0f}x the "
            "current account), assuming the edge survives out-of-sample."
        ),
    })
    return out


def format_research_report(report: ResearchReport, market: dict, timeframe: str) -> str:
    lines: list[str] = []
    add = lines.append
    add("=" * 78)
    add(" RESEARCH PROGRAMME · " + str(market.get("symbol")) + " " + str(timeframe))
    add("=" * 78)
    add(" Objective: net expectancy after fees, spread and slippage. Not win rate.")
    add("-" * 78)
    add(" STAGE 3 — individual strategy engines")
    add(f"   {'strategy':<20}{'n':>5}{'net PnL':>12}{'win%':>8}{'exp/trade':>11}{'exp R':>9}{'maxDD%':>8}")
    for r in report.strategy_results:
        add(f"   {r.name:<20}{r.trades:>5}{r.net_pnl:>12.2f}{r.win_rate * 100:>8.1f}"
            f"{r.expectancy:>11.5f}{r.expectancy_r:>+9.3f}{r.max_drawdown_pct:>8.2f}")
    add("-" * 78)
    add(" STAGE 7 — cost stress tests")
    add(f"   {'multiplier':>12}{'n':>5}{'net PnL':>12}{'exp R':>9}{'maxDD%':>9}")
    for r in report.stress_results:
        add(f"   {r['cost_multiplier']:>11.1f}x{r['trades']:>5}{r['net_pnl']:>12.2f}"
            f"{r['expectancy_r']:>+9.3f}{r['max_drawdown_pct']:>9.2f}")
    add("-" * 78)
    add(" TRADE-FREQUENCY CONFIGURATIONS")
    add(f"   {'config':>14}{'cap':>6}{'n':>6}{'/day':>8}{'net PnL':>12}{'exp R':>9}")
    for r in report.frequency_results:
        add(f"   {r['name']:>14}{r['cap']:>6}{r['trades']:>6}{r['trades_per_day']:>8.2f}"
            f"{r['net_pnl']:>12.2f}{r['expectancy_r']:>+9.3f}")
    add("-" * 78)
    add(" NULL-HYPOTHESIS BENCHMARK (random entry, identical geometry)")
    bench = report.benchmark
    if bench:
        add(f"   random-entry trades : {bench.get('trades')}")
        add(f"   win rate            : {bench.get('win_rate', 0):.2%}")
        add(f"   expectancy          : ${bench.get('expectancy', 0):.5f}")
        add(f"   avg MFE             : {bench.get('avg_mfe_r', 0):.2f}R")
        for strat in report.strategy_results:
            label = f"   vs {strat.name:<18}"
            add(f"{label} n={strat.trades:<4} win={strat.win_rate:.2%} "
                f"expR={strat.expectancy_r:+.3f}")
    add("-" * 78)
    add(" CAPITAL / INCOME ANALYSIS")
    capital = report.capital
    add(f"   edge demonstrated : {capital.get('has_edge')}")
    add(f"   expectancy         : {capital.get('measured_expectancy_r', 0):+.4f}R")
    add(f"   trades/day         : {capital.get('measured_trades_per_day', 0):.2f}")
    for key in ("message",):
        if capital.get(key):
            for line in _wrap(capital[key], 74):
                add(f"   {line}")
    add("-" * 78)
    add(f" VERDICT: {report.verdict}")
    add("=" * 78)
    return "\n".join(lines)


def _wrap(text: str, width: int) -> list[str]:
    words, lines, current = text.split(), [], ""
    for word in words:
        if len(current) + len(word) + 1 > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines