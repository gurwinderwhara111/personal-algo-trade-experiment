"""Liquidity features: sweeps, equal highs/lows, ranges, failed breakouts.

A "stop hunt" cannot be proven from candles. What we *can* record is an
observable liquidity sweep / failed breakout candidate. These are testable
features, not proof of intent, and must earn their place in the backtest.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-12


def add_liquidity(df: pd.DataFrame, range_lookback: int = 20) -> pd.DataFrame:
    out = df.copy()
    h, l, c, o = out["high"], out["low"], out["close"], out["open"]
    atr = out["atr14"] if "atr14" in out.columns else (h - l).rolling(14, min_periods=1).mean()

    # --- recent range boundaries ---
    out["range_high"] = h.rolling(range_lookback, min_periods=range_lookback).max().shift(1)
    out["range_low"] = l.rolling(range_lookback, min_periods=range_lookback).min().shift(1)
    out["range_width_atr"] = (out["range_high"] - out["range_low"]) / (atr + EPS)
    out["in_range"] = (
        (c < out["range_high"]) & (c > out["range_low"])
    ).astype("int8")

    # --- wick sweep of prior swing levels then reclaim (causal) ---
    swept_low = (l < out["swing_low"].shift(1)) if "swing_low" in out else (l < l.shift(1))
    reclaimed = c > out["swing_low"].shift(1) if "swing_low" in out else (c > l.shift(1))
    sweep_bull = swept_low & reclaimed if hasattr(swept_low, "__and__") else pd.Series(
        False, index=out.index
    )
    swept_high = (h > out["swing_high"].shift(1)) if "swing_high" in out else (h > h.shift(1))
    reclaimed_high = c < out["swing_high"].shift(1) if "swing_high" in out else (c < h.shift(1))
    sweep_bear = swept_high & reclaimed_high

    lower_wick = out[["open", "close"]].min(axis=1) - l
    upper_wick = h - out[["open", "close"]].max(axis=1)
    body0 = (c - o).abs()

    # a sweep is a candidate only when the rejection is decisive
    out["sweep_low_reclaim"] = (
        sweep_bull & (lower_wick > 0.8 * body0) & (out["close_loc"] > 0.6)
    ).astype("int8")
    out["sweep_high_reject"] = (
        sweep_bear & (upper_wick > 0.8 * body0) & (out["close_loc"] < 0.4)
    ).astype("int8")

    # --- breakout states ---
    out["breakout_up"] = (c > out["range_high"]).fillna(False).astype("int8")
    out["breakout_dn"] = (c < out["range_low"]).fillna(False).astype("int8")
    out["range_retest_from_above"] = (
        (out["range_high"].shift(1) < c.shift(1)) & (l <= out["range_high"]) & (c > out["range_high"])
    ).fillna(False).astype("int8")
    out["range_retest_from_below"] = (
        (out["range_low"].shift(1) > c.shift(1)) & (h >= out["range_low"]) & (c < out["range_low"])
    ).fillna(False).astype("int8")

    # --- extension vs the range (avoid chasing) ---
    out["extension_atr"] = (c - out["range_high"]) / (atr + EPS)
    out["room_to_range_mid_atr"] = (
        (c - (out["range_high"] + out["range_low"]) / 2.0) / (atr + EPS)
    )
    return out