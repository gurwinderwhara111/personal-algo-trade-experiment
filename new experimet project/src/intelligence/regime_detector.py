"""Market regime classification.

Thresholds are starting hypotheses, not laws of the market. They are tuned on
training data, frozen, then assessed on unseen data (see walk_forward.py).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.core.models import Regime


@dataclass
class RegimeThresholds:
    strong_trend_adx: float = 25.0
    weak_trend_adx: float = 20.0
    range_adx: float = 18.0
    range_chop: float = 61.5
    trending_chop_max: float = 50.0
    expansion_atr_pct: float = 0.70
    extreme_atr_pct: float = 0.92


def classify_regimes(df: pd.DataFrame, thr: RegimeThresholds | None = None) -> pd.Series:
    """Causal per-bar regime label."""
    thr = thr or RegimeThresholds()
    adx = df.get("adx14")
    chop = df.get("chop14")
    atr_pct = df.get("atr_pct100")
    ema50_slope = df.get("ema50_slope")
    ema200 = df.get("ema200")
    close = df["close"]

    if adx is None or chop is None or atr_pct is None:
        return pd.Series(Regime.UNCLEAR.value, index=df.index, dtype=object)

    trend_bias = np.sign(ema50_slope) if ema50_slope is not None else 0
    if ema200 is not None:
        above = (close > ema200)
        trend_bias = np.where(above, 1, -1) if ema50_slope is None else trend_bias

    labels: list[str] = []
    for a, ch, ap, bias in zip(
        adx.to_numpy(), chop.to_numpy(), atr_pct.to_numpy(), np.broadcast_to(trend_bias, (len(df),))
    ):
        if np.isnan(a) or np.isnan(ch):
            labels.append(Regime.UNCLEAR.value)
            continue
        if not np.isnan(ap) and ap >= thr.extreme_atr_pct:
            labels.append(Regime.EXTREME_VOL.value)
        elif not np.isnan(ap) and ap >= thr.expansion_atr_pct and ch < thr.trending_chop_max:
            labels.append(Regime.EXPANSION.value)
        elif a >= thr.strong_trend_adx and ch < thr.trending_chop_max:
            labels.append(Regime.STRONG_TREND.value)
        elif a >= thr.weak_trend_adx and ch < thr.trending_chop_max:
            labels.append(Regime.WEAK_TREND.value)
        elif a <= thr.range_adx and ch >= thr.range_chop:
            labels.append(Regime.RANGE.value)
        elif a >= thr.weak_trend_adx:
            labels.append(Regime.WEAK_TREND.value)
        elif ch >= thr.range_chop:
            labels.append(Regime.RANGE.value)
        else:
            labels.append(Regime.UNCLEAR.value)
    return pd.Series(labels, index=df.index, dtype=object)


def regime_counts(regimes: pd.Series) -> dict[str, int]:
    return regimes.value_counts().to_dict()