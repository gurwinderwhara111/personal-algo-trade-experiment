"""Performance analytics. Every report includes cost attribution."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from src.backtest.accounting import gross_pnl
from src.core.models import Trade

BARS_PER_YEAR = {"1m": 365 * 24 * 60, "5m": 365 * 24 * 12, "15m": 365 * 24 * 4,
                 "1h": 365 * 24}


@dataclass
class Metrics:
    total_net_pnl: float = 0.0
    total_gross_pnl: float = 0.0
    total_fees: float = 0.0
    return_pct: float = 0.0
    n_trades: int = 0
    win_rate: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    expectancy: float = 0.0
    profit_factor: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe: float = 0.0
    sortino: float = 0.0
    trades_per_day: float = 0.0
    avg_bars_held: float = 0.0
    fees_pct_of_gross: float = 0.0
    longest_loss_streak: int = 0
    by_strategy: dict = field(default_factory=dict)
    by_exit_reason: dict = field(default_factory=dict)
    by_session: dict = field(default_factory=dict)
    avg_mfe_r: float = 0.0
    pct_reaching_1r: float = 0.0
    pct_reaching_2r: float = 0.0
    avg_r: float = 0.0            # net PnL per trade in units of initial risk
    expectancy_r: float = 0.0     # same as avg_r; explicit name for reports

    def as_dict(self) -> dict:
        return asdict(self)


def compute_metrics(
    trades: list[Trade],
    equity_curve: list[tuple[pd.Timestamp, float]],
    starting_equity: float,
    interval: str = "1m",
    sessions: pd.Series | None = None,
) -> Metrics:
    m = Metrics()
    m.n_trades = len(trades)
    if not trades:
        return m

    net = np.array([t.net_pnl for t in trades])
    gross = np.array([gross_pnl(t) for t in trades])
    fees = np.array([t.fees for t in trades])

    m.total_net_pnl = float(net.sum())
    m.total_gross_pnl = float(gross.sum())
    m.total_fees = float(fees.sum())
    m.return_pct = float(m.total_net_pnl / starting_equity * 100.0) if starting_equity else 0.0

    wins = net[net > 0]
    losses = net[net <= 0]
    m.win_rate = float(len(wins) / len(net))
    m.avg_win = float(wins.mean()) if len(wins) else 0.0
    m.avg_loss = float(losses.mean()) if len(losses) else 0.0
    m.expectancy = float(net.mean())

    gross_win = float(wins.sum()) if len(wins) else 0.0
    gross_loss = float(-losses.sum()) if len(losses) else 0.0
    m.profit_factor = (gross_win / gross_loss) if gross_loss > 0 else float("inf")

    # ---- equity curve ---- #
    curve = pd.Series(
        [eq for _, eq in equity_curve],
        index=pd.DatetimeIndex([ts for ts, _ in equity_curve]),
        dtype="float64",
    )
    if len(curve) > 1:
        running_max = curve.cummax()
        dd = (running_max - curve) / running_max.replace(0.0, np.nan)
        m.max_drawdown_pct = float(dd.max() * 100.0)
        steps = _infer_steps_per_year(curve.index)
        rets = curve.pct_change().dropna()
        if rets.std() > 0:
            m.sharpe = float(rets.mean() / rets.std() * np.sqrt(steps))
            downside = rets[rets < 0]
            if len(downside) > 0 and downside.std() > 0:
                m.sortino = float(rets.mean() / downside.std() * np.sqrt(steps))

    # ---- frequency ---- #
    days = _trading_days([t.entry_time for t in trades])
    m.trades_per_day = float(len(trades) / days) if days else 0.0
    spans = [
        (t.exit_time - t.entry_time).total_seconds() / 60.0
        for t in trades if t.exit_time is not None
    ]
    m.avg_bars_held = float(np.mean(spans)) if spans else 0.0

    m.fees_pct_of_gross = (
        float(m.total_fees / abs(m.total_gross_pnl) * 100.0)
        if abs(m.total_gross_pnl) > 0 else 0.0
    )

    # ---- streak ---- #
    streak = best = 0
    for t in trades:
        if t.net_pnl <= 0:
            streak += 1
            best = max(best, streak)
        else:
            streak = 0
    m.longest_loss_streak = best

    m.by_strategy = _group(trades, lambda t: t.strategy)
    m.by_exit_reason = _group(trades, lambda t: str(t.exit_reason))
    if sessions is not None:
        m.by_session = _group(
            trades, lambda t: sessions.get(t.entry_time, "n/a") if sessions is not None else "n/a"
        )

    # ---- trade quality (MFE in R) ---- #
    mfe = np.array([t.mfe_r for t in trades])
    m.avg_mfe_r = float(mfe.mean())
    m.pct_reaching_1r = float((mfe >= 1.0).mean())
    m.pct_reaching_2r = float((mfe >= 2.0).mean())

    # ---- net result in R units (initial risk = 1R) ---- #
    r_units = np.array([
        t.net_pnl / (abs(t.entry_price - t.initial_stop) * t.quantity)
        for t in trades if abs(t.entry_price - t.initial_stop) * t.quantity > 0
    ])
    if len(r_units):
        m.avg_r = float(r_units.mean())
        m.expectancy_r = m.avg_r
    return m


def _group(trades: list[Trade], key) -> dict:
    out: dict[str, dict] = {}
    for group in sorted({str(key(t)) for t in trades}):
        subset = [t for t in trades if str(key(t)) == group]
        nets = np.array([t.net_pnl for t in subset])
        wins = nets[nets > 0]
        out[group] = {
            "n": len(subset),
            "net_pnl": round(float(nets.sum()), 4),
            "win_rate": round(float(len(wins) / len(subset)), 3),
            "avg": round(float(nets.mean()), 5),
        }
    return out


def _trading_days(timestamps: list) -> float:
    if not timestamps:
        return 0.0
    days = {pd.Timestamp(t).normalize() for t in timestamps}
    span_days = len(days)
    return float(max(span_days, 1))


def _infer_steps_per_year(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    median = pd.Series(index).diff().median()
    per_day = (pd.Timedelta(days=1) / median) if median and median > pd.Timedelta(0) else 1
    return float(per_day * 365)