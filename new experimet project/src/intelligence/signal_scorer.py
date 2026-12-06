"""Confluence scoring for a proposed setup.

Higher is better. Weights are hypotheses to be validated: change them, re-run
the walk-forward test, and keep only what improves net expectancy.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class ScoreWeights:
    trend_alignment: float = 0.20
    structure: float = 0.20
    volume_confirm: float = 0.15
    level_proximity: float = 0.15
    volatility_ok: float = 0.10
    session_ok: float = 0.10
    pattern: float = 0.10


@dataclass
class ScoreContext:
    row: pd.Series
    side: int                       # +1 long, -1 short
    weights: ScoreWeights = field(default_factory=ScoreWeights)


def score_setup(ctx: ScoreContext) -> tuple[float, dict]:
    w = ctx.weights
    r = ctx.row
    parts: dict[str, float] = {}

    # --- trend alignment: price vs EMA200 and EMA50 slope ---
    ema200 = r.get("ema200")
    ema50_slope = r.get("ema50_slope", 0.0)
    trend = 0.0
    if pd.notna(ema200):
        trend += 0.5 if (r["close"] - ema200) * ctx.side > 0 else 0.0
    if pd.notna(ema50_slope):
        trend += 0.5 if ema50_slope * ctx.side > 0 else 0.0
    parts["trend_alignment"] = trend

    # --- structure: higher-high/higher-low or the reverse ---
    structure = 0.0
    if ctx.side > 0:
        structure += 0.5 * (1 if r.get("structure", 0) >= 0 else 0)
        structure += 0.25 * (1 if r.get("higher_low", 0) else 0)
        structure += 0.25 * (1 if r.get("higher_high", 0) else 0)
    else:
        structure += 0.5 * (1 if r.get("structure", 0) <= 0 else 0)
        structure += 0.25 * (1 if r.get("lower_high", 0) else 0)
        structure += 0.25 * (1 if r.get("lower_low", 0) else 0)
    parts["structure"] = min(1.0, structure)

    # --- volume / order-flow confirmation ---
    flow = 0.0
    if r.get("volume_expanding", 0):
        flow += 0.4
    if r.get("rvol", 0.0) and r.get("rvol", 0.0) > 1.0:
        flow += 0.2
    mfi = r.get("mfi14")
    cmf = r.get("cmf20")
    if pd.notna(mfi) and (ctx.side > 0 and mfi > 50 or ctx.side < 0 and mfi < 50):
        flow += 0.2
    if pd.notna(cmf) and cmf * ctx.side > 0:
        flow += 0.2
    parts["volume_confirm"] = min(1.0, flow)

    # --- proximity to a meaningful level (fresh vs extended) ---
    dist = r.get("distance_to_resistance_atr")
    dist2 = r.get("distance_to_support_atr")
    proximity = 0.0
    vals = [d for d in (dist, dist2) if pd.notna(d)]
    if vals:
        prox = min(abs(v) for v in vals)
        proximity = 1.0 if prox < 1.0 else (0.5 if prox < 2.5 else 0.0)
    parts["level_proximity"] = proximity

    # --- volatility sanity ---
    atr_pct = r.get("atr_pct100")
    vol_ok = 0.5
    if pd.notna(atr_pct):
        if 0.2 <= atr_pct <= 0.9:
            vol_ok = 1.0
        elif atr_pct < 0.05:
            vol_ok = 0.2
    parts["volatility_ok"] = vol_ok

    # --- session ---
    parts["session_ok"] = 1.0 if r.get("market_open", 1) == 1 else 0.0

    # --- candle pattern confirmation ---
    if ctx.side > 0:
        pattern = 1.0 if any(
            r.get(k, 0)
            for k in ("hammer", "pin_bull", "engulf_bull", "displacement_bull",
                      "rejection_low", "three_bar_bull", "morning_star")
        ) else 0.0
    else:
        pattern = 1.0 if any(r.get(k, 0) for k in ("shooting_star", "pin_bear", "engulf_bear", "displacement_bear", "rejection_high", "three_bar_bear", "evening_star")) else 0.0
    parts["pattern"] = pattern

    total = sum(getattr(w, name) * value for name, value in parts.items())
    return round(max(0.0, min(1.0, total)), 4), parts