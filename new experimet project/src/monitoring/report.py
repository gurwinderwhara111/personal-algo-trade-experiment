"""Reporting utilities."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.backtest.performance import Metrics


def format_report(result, market: dict, timeframe: str, extra: dict | None = None) -> str:
    m = result.metrics
    lines: list[str] = []
    add = lines.append
    add("=" * 66)
    add(" MULTI-MARKET SCALPER · BACKTEST REPORT")
    add("=" * 66)
    add(f" market            : {market.get('symbol')} ({market.get('asset_class')})")
    add(f" timeframe         : {timeframe}")
    add(f" bars processed    : {result.n_bars}")
    if result.regime_counts:
        add(" regime coverage   : " + ", ".join(
            f"{k}={v}" for k, v in sorted(result.regime_counts.items(), key=lambda kv: -kv[1])
        ))
    add("-" * 66)
    add(f" trades            : {m.n_trades}")
    add(f" net PnL           : ${m.total_net_pnl:,.2f}")
    add(f" gross PnL         : ${m.total_gross_pnl:,.2f}")
    add(f" fees paid         : ${m.total_fees:,.2f} ({m.fees_pct_of_gross:.1f}% of gross)")
    add(f" return            : {m.return_pct:.2f}%")
    add(f" win rate          : {m.win_rate * 100:.2f}%")
    add(f" avg win / loss    : ${m.avg_win:.4f} / ${m.avg_loss:.4f}")
    add(f" expectancy/trade  : ${m.expectancy:.5f}")
    add(f" profit factor     : {m.profit_factor:.3f}")
    add(f" max drawdown      : {m.max_drawdown_pct:.2f}%")
    add(f" sharpe / sortino  : {m.sharpe:.2f} / {m.sortino:.2f}")
    add(f" trades per day    : {m.trades_per_day:.2f}")
    add(f" avg hold (min)    : {m.avg_bars_held:.1f}")
    add(f" longest loss run  : {m.longest_loss_streak}")
    add(f" avg MFE          : {m.avg_mfe_r:.2f}R  (reached 1R: {m.pct_reaching_1r:.0%}, "
        f"2R: {m.pct_reaching_2r:.0%})")
    add(f" net expectancy   : {m.avg_r:+.4f}R per trade")
    add("-" * 66)
    if m.by_strategy:
        add(" by strategy:")
        for name, stats in m.by_strategy.items():
            add(f"   {name:<18} n={stats['n']:<5} net=${stats['net_pnl']:>9.2f} "
                f"wr={stats['win_rate'] * 100:.1f}% avg=${stats['avg']}")
    if m.by_exit_reason:
        add(" by exit reason:")
        for name, stats in m.by_exit_reason.items():
            add(f"   {name:<18} n={stats['n']:<5} net=${stats['net_pnl']:>9.2f}")
    if m.by_session:
        add(" by session:")
        for name, stats in m.by_session.items():
            add(f"   {name:<18} n={stats['n']:<5} net=${stats['net_pnl']:>9.2f}")
    add("-" * 66)
    add(f" signals generated : {len(result.signals)}")
    add(f" signals rejected  : {len(result.rejected)}")
    if extra:
        for key, value in extra.items():
            add(f" {key:<18}: {value}")
    add("=" * 66)
    return "\n".join(lines)


def write_reports(result, out_dir: str | Path, market: dict, timeframe: str) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    text = format_report(result, market, timeframe)
    (out / "report.txt").write_text(text, encoding="utf-8")
    (out / "metrics.json").write_text(
        json.dumps(result.metrics.as_dict(), indent=2, default=str), encoding="utf-8"
    )
    if result.trades:
        pd.DataFrame([{
            "entry_time": t.entry_time, "exit_time": t.exit_time,
            "symbol": t.symbol, "strategy": t.strategy, "side": t.side.value,
            "entry_price": t.entry_price, "exit_price": t.exit_price,
            "quantity": t.quantity, "stop_loss": t.stop_loss,
            "take_profit": t.take_profit, "fees": t.fees,
            "gross_pnl": t.gross_pnl, "net_pnl": t.net_pnl,
            "exit_reason": str(t.exit_reason), "bars_held": t.bars_held,
            "regime": t.regime, "mfe_r": t.mfe_r, "initial_stop": t.initial_stop,
        } for t in result.trades]).to_csv(out / "trades.csv", index=False)
    if result.signals:
        pd.DataFrame(result.signals).to_csv(out / "signals.csv", index=False)
    if result.rejected:
        pd.DataFrame(result.rejected).to_csv(out / "rejected_signals.csv", index=False)
    return {"report": out / "report.txt", "metrics": out / "metrics.json"}