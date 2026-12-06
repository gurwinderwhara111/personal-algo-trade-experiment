"""Map regime -> which strategy engines are allowed to act.

Opposing signals are never averaged: at most one engine owns a given bar/symbol.
"""

from __future__ import annotations

from src.core.models import Regime

REGIME_STRATEGIES: dict[str, list[str]] = {
    Regime.STRONG_TREND.value: ["trend_pullback"],
    Regime.WEAK_TREND.value: ["trend_pullback", "breakout_retest"],
    Regime.RANGE.value: ["vwap_reversion"],
    Regime.EXPANSION.value: ["breakout_retest", "liquidity_sweep"],
    Regime.EXTREME_VOL.value: [],
    Regime.ILLIQUID.value: [],
    Regime.UNCLEAR.value: [],
}


def allowed_strategies(regime: str) -> list[str]:
    return list(REGIME_STRATEGIES.get(regime, []))