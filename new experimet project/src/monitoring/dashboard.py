"""Plot equity curve, drawdown and regime coverage."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src.backtest.event_engine import BacktestResult  # noqa: F401


def save_dashboard(result, out_path: str | Path) -> Path | None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not result.equity_curve:
        return None
    curve = pd.Series(
        [eq for _, eq in result.equity_curve], name="equity"
    )
    running_max = curve.cummax()
    dd = (running_max - curve) / running_max.replace(0.0, pd.NA) * 100.0

    fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=True,
                             gridspec_kw={"height_ratios": [3, 2, 1]})
    axes[0].plot(curve.values, lw=1.2)
    axes[0].set_title("Equity curve")
    axes[0].set_ylabel("equity ($)")
    axes[0].grid(alpha=0.3)

    axes[1].plot(dd.fillna(0).values, color="#d62728", lw=1.0)
    axes[1].set_title("Drawdown (%)")
    axes[1].grid(alpha=0.3)

    if result.regime_counts:
        labels = list(result.regime_counts.keys())
        values = list(result.regime_counts.values())
        axes[2].bar(labels, values, color="#1f77b4")
        axes[2].set_title("Regime coverage (bars)")
        axes[2].tick_params(axis="x", labelrotation=45, labelsize=7)
    fig.tight_layout()
    fig.savefig(out_path, dpi=110)
    plt.close(fig)
    return out_path