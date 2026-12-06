"""Bar anatomy. All features are functions of the bar at time ``t`` only."""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_bar_anatomy(df: pd.DataFrame) -> pd.DataFrame:
    """Add structural candle measurements (body, wicks, close location)."""
    out = df.copy()
    rng = (out["high"] - out["low"]).replace(0.0, np.nan)
    body = (out["close"] - out["open"]).abs()
    upper = out["high"] - out[["open", "close"]].max(axis=1)
    lower = out[["open", "close"]].min(axis=1) - out["low"]

    atr = out["atr14"] if "atr14" in out.columns else rng.rolling(14, min_periods=1).mean()

    out["bar_range"] = rng
    out["bar_body"] = body
    out["body_pct"] = body / rng
    out["upper_wick"] = upper
    out["lower_wick"] = lower
    out["upper_wick_pct"] = upper / rng
    out["lower_wick_pct"] = lower / rng
    out["close_loc"] = (out["close"] - out["low"]) / rng          # 0 = at low, 1 = at high
    out["is_bullish"] = (out["close"] > out["open"]).astype("int8")
    out["body_atr"] = body / (atr + 1e-12)
    out["range_atr"] = rng / (atr + 1e-12)
    return out