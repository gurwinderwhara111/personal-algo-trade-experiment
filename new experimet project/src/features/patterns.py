"""Numerical candlestick / price pattern definitions.

Each detector returns an int Series (1/0/-1) computed with information
available at the close of the bar. Numerical thresholds are expressed relative
to ATR and bar range so they generalise across instruments.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-12


def _prev(col: str, n: int = 1) -> pd.Series:
    def frame(df: pd.DataFrame) -> pd.Series:
        return df[col].shift(n)
    return frame


def add_patterns(df: pd.DataFrame, atr_col: str = "atr14") -> pd.DataFrame:
    out = df.copy()
    o, h, l, c = out["open"], out["high"], out["low"], out["close"]
    o1, h1, l1, c1 = o.shift(1), h.shift(1), l.shift(1), c.shift(1)
    o2, h2, l2, c2 = o.shift(2), h.shift(2), l.shift(2), c.shift(2)
    atr = out[atr_col] if atr_col in out.columns else (h - l).rolling(14, min_periods=1).mean()

    body1 = (c1 - o1).abs()
    rng1 = (h1 - l1).replace(0.0, np.nan)

    # --- engulfing ---
    body_ratio1 = body1 / rng1
    bull_engulf = (c1 < o1) & (c > o) & (c >= o1) & (o <= c1) & (body1 / (atr + EPS) > 0.3)
    bear_engulf = (c1 > o1) & (c < o) & (c <= o1) & (o >= c1) & (body1 / (atr + EPS) > 0.3)
    out["engulf_bull"] = bull_engulf.astype("int8")
    out["engulf_bear"] = bear_engulf.astype("int8")

    # --- wick-dominated reversal candles ---
    rng0 = (h - l).replace(0.0, np.nan)
    body0 = (c - o).abs()
    lower_wick0 = out[["open", "close"]].min(axis=1) - l
    upper_wick0 = h - out[["open", "close"]].max(axis=1)
    body_ratio0 = body0 / rng0

    hammer = (lower_wick0 > 2.0 * body0) & (body_ratio0 < 0.4) & (upper_wick0 < 0.6 * body0)
    shooting = (upper_wick0 > 2.0 * body0) & (body_ratio0 < 0.4) & (lower_wick0 < 0.6 * body0)
    out["hammer"] = hammer.astype("int8")
    out["shooting_star"] = shooting.astype("int8")

    # pin bar: small body at one extreme with a long wick the other way
    close_loc = out["close_loc"] if "close_loc" in out.columns else ((c - l) / rng0)
    pin_bull = (close_loc > 0.6) & (lower_wick0 > 2.0 * body0) & ((h - c) < body0)
    pin_bear = (close_loc < 0.4) & (upper_wick0 > 2.0 * body0) & ((c - l) < body0)
    out["pin_bull"] = pin_bull.astype("int8")
    out["pin_bear"] = pin_bear.astype("int8")

    # --- inside / outside bars ---
    out["inside_bar"] = ((h < h1) & (l > l1)).astype("int8")
    out["outside_bar"] = ((h > h1) & (l < l1)).astype("int8")

    # --- doji ---
    out["doji"] = (body_ratio0 < 0.1).astype("int8")

    # --- displacement (strong directional move) ---
    out["displacement_bull"] = ((body0 / (atr + EPS) > 1.5) & (c > o) & (close_loc > 0.8)).astype("int8")
    out["displacement_bear"] = ((body0 / (atr + EPS) > 1.5) & (c < o) & (close_loc < 0.2)).astype("int8")

    # --- long-wick rejection (rejection at an extreme) ---
    out["rejection_low"] = ((lower_wick0 > 1.8 * body0) & (close_loc > 0.55)).astype("int8")
    out["rejection_high"] = ((upper_wick0 > 1.8 * body0) & (close_loc < 0.45)).astype("int8")

    # --- three-bar reversal: three bearish bars then a decisive bullish close ---
    three_bar_bull = (c < o) & (c1 < o1) & (c2 < o2) & (c > o) & (c > c1)
    three_bar_bear = (c > o) & (c1 > o1) & (c2 > o2) & (c < o) & (c < c1)
    out["three_bar_bull"] = three_bar_bull.astype("int8")
    out["three_bar_bear"] = three_bar_bear.astype("int8")

    # --- morning / evening star ---
    morning = (c2 < o2) & (body1 / (atr + EPS) < 0.4) & (c > o) & (c > (o2 + c2) / 2.0)
    evening = (c2 > o2) & (body1 / (atr + EPS) < 0.4) & (c < o) & (c < (o2 + c2) / 2.0)
    out["morning_star"] = morning.astype("int8")
    out["evening_star"] = evening.astype("int8")

    # --- failed upside breakout: wick above prior high but closes back inside ---
    upper_wick_pct = out.get(
        "upper_wick_pct", (h - out[["open", "close"]].max(axis=1)) / rng0
    )
    failed_up = (h > h1) & (c < h1) & (upper_wick_pct > 0.5)
    failed_dn = (l < l1) & (c > l1) & (
        (out[["open", "close"]].min(axis=1) - l) / rng0 > 0.5
    )
    out["failed_break_up"] = failed_up.astype("int8")
    out["failed_break_dn"] = failed_dn.astype("int8")
    return out