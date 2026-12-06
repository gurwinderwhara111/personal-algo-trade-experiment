"""Higher-timeframe context, aligned without look-ahead.

A 5m bar labelled ``s`` covers ``[s, s+5m)`` and is only complete from
``s+5m`` onward. So when deciding on a 1m bar ``t``, the newest 5m bar we are
allowed to see is the one starting at ``t-5m``. We implement that by computing
features on the resampled frame and shifting it by one bar before joining, then
forward-filling onto the 1m index. Nothing from an unfinished candle ever
leaks into a decision.

This gives the PRD's timeframe responsibilities:
  15m -> regime and direction    (``htf15m_*``)
  5m  -> setup structure         (``htf5m_*``)
  1m  -> execution and triggers  (unprefixed columns)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.data.resampler import resample
from src.features.candles import add_bar_anatomy
from src.features.indicators import adx, atr, ema, rsi
from src.features.market_structure import add_market_structure


def _higher_features(tf_df: pd.DataFrame) -> pd.DataFrame:
    """Compute the compact HTF context set on a resampled frame."""
    out = tf_df.copy()
    close = out["close"]
    out["ema20"] = ema(close, 20)
    out["ema50"] = ema(close, 50)
    out["ema200"] = ema(close, 200)
    out["adx14"] = adx(out, 14)
    out["atr14"] = atr(out, 14)
    out["rsi14"] = rsi(close, 14)
    out["ema50_slope"] = out["ema50"].diff(5)
    out["ema200_slope"] = out["ema200"].diff(5)
    out = add_bar_anatomy(out)
    out = add_market_structure(out)
    out["bias"] = np.where(
        (close > out["ema200"]) & (out["ema50_slope"] > 0), 1,
        np.where((close < out["ema200"]) & (out["ema50_slope"] < 0), -1, 0),
    )
    typical = (out["high"] + out["low"] + out["close"]) / 3.0
    pv = (typical * out["volume"]).groupby(pd.Series(out.index.floor("D"), index=out.index)).cumsum()
    vol = out["volume"].groupby(pd.Series(out.index.floor("D"), index=out.index)).cumsum()
    out["vwap"] = pv / (vol + 1e-12)
    return out[[
        "close", "ema20", "ema50", "ema200", "ema50_slope", "ema200_slope",
        "adx14", "atr14", "rsi14", "structure", "bias", "vwap",
        "swing_high", "swing_low", "higher_high", "lower_low",
    ]]


def add_higher_timeframes(
    base: pd.DataFrame,
    timeframes: tuple[str, ...] = ("5m", "15m", "1h"),
    base_interval: str = "1m",
) -> pd.DataFrame:
    """Merge completed higher-timeframe context onto the base decision frame."""
    out = base.copy()
    for tf in timeframes:
        if tf == base_interval:
            continue
        resampled = resample(base, tf)
        if resampled.empty or len(resampled) < 220:
            continue
        htf = _higher_features(resampled)
        # shift(1) makes a bar visible only once it is CLOSED.
        htf = htf.shift(1)
        htf = htf.reindex(out.index, method="ffill")
        htf.columns = [f"htf_{tf}_{col}" for col in htf.columns]
        out = out.join(htf)
    return out