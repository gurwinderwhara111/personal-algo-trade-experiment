"""Deterministic synthetic OHLCV feed.

Real market data is preferred; this exists so the full pipeline can run and be
tested offline. The generator produces regime-switching price action (trend,
range, expansion) so indicators, regimes and strategies see non-trivial
structure. It is NOT a substitute for real data in research conclusions.

Spread/bid/ask is modelled as a stationary bps spread around the mid.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def generate_synthetic_ohlcv(
    n_bars: int = 12000,
    interval: str = "1m",
    seed: int = 7,
    start_price: float = 42000.0,
    spread_bps: float = 2.0,
) -> pd.DataFrame:
    # Independent sub-streams, each drawn EXACTLY ONCE, so a longer series keeps
    # an identical prefix (needed for honest "append future bars" no-look-ahead
    # testing). Drawing the same stream twice with different lengths would
    # shift its positions and silently break reproducibility.
    children = np.random.SeedSequence(seed).spawn(3)
    rng_state, rng_price, rng_vol = [
        np.random.Generator(np.random.PCG64(child)) for child in children
    ]
    normals = rng_price.standard_normal((n_bars, 3))
    r_close, r_range_up, r_range_dn = normals[:, 0], normals[:, 1], normals[:, 2]
    # Volume draws in one batch: col0 uniform, col1 normal -> lognormal.
    vol_draws = rng_vol.standard_normal((n_bars, 2))
    vol_uniform = np.abs(vol_draws[:, 0]) / 3.0            # mapped into ~(0,1)
    vol_normal = vol_draws[:, 1]
    vol_lognorm = np.exp(0.4 * vol_normal)                 # positive, lognormal-ish

    # --- regime switching on per-minute drift/vol ---
    # states: 0 = quiet range, 1 = trend, 2 = high-vol expansion
    states = np.zeros(n_bars, dtype=int)
    current = 0
    for i in range(n_bars):
        # Regime persistence ~ 250 bars on average.
        switch_prob = 1.0 / 250.0
        if rng_state.random() < switch_prob:
            current = rng_state.choice([0, 1, 2], p=[0.5, 0.3, 0.2])
        states[i] = current

    drift_map = {0: 0.0, 1: 0.00015, 2: 0.0}
    vol_map = {0: 0.0008, 1: 0.0020, 2: 0.0035}
    drifts = np.array([drift_map[s] for s in states])
    vols = np.array([vol_map[s] for s in states])

    # Random-walk returns with intra-bar path (open, run to hi/lo, close).
    close_ret = drifts + vols * r_close
    closes = start_price * np.exp(np.cumsum(close_ret))

    opens = np.empty(n_bars)
    highs = np.empty(n_bars)
    lows = np.empty(n_bars)
    opens[0] = closes[0] * (1.0 - close_ret[0] * 0.5)
    opens[1:] = closes[:-1]

    intrabar_range = vols * np.abs(r_range_up) * 1.2 + vols * 0.5
    highs = np.maximum(opens, closes) * (1.0 + intrabar_range * np.abs(r_range_dn))
    lows = np.minimum(opens, closes) * (1.0 - intrabar_range * np.abs(r_range_up))

    # Volume: bursts in expansion regimes and on larger bars.
    base_vol = 0.9 + 0.6 * vol_uniform
    burst = np.where(states == 2, 2.2, 1.0)
    move = np.abs(close_ret)
    volume = base_vol * burst * (1.0 + 40.0 * move) * vol_lognorm

    frac = spread_bps / 10_000.0
    spread = closes * frac
    bid = closes - spread / 2.0
    ask = closes + spread / 2.0

    freq = {"1m": "1min", "3m": "3min", "5m": "5min", "15m": "15min", "1h": "1h"}.get(interval, "1min")
    index = pd.date_range("2024-01-01", periods=n_bars, freq=freq, tz="UTC")

    df = pd.DataFrame(
        {
            "open": opens.astype("float64"),
            "high": highs.astype("float64"),
            "low": lows.astype("float64"),
            "close": closes.astype("float64"),
            "volume": volume.astype("float64"),
            "bid": bid.astype("float64"),
            "ask": ask.astype("float64"),
        },
        index=index,
    )
    # Enforce OHLC validity.
    df["high"] = df[["high", "open", "close"]].max(axis=1)
    df["low"] = df[["low", "open", "close"]].min(axis=1)
    return df