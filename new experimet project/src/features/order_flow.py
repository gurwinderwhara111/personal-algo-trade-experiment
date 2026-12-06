"""Order-flow and volume features.

Volume on a single candle feed is *not* global buying pressure. FX spot volume
is often broker/tick volume. Everything here is feed-specific and must be
re-generated for the actual data source of each market.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-12


def add_order_flow(df: pd.DataFrame, rvol_window: int = 96) -> pd.DataFrame:
    out = df.copy()
    c, h, l, o, vol = out["close"], out["high"], out["low"], out["open"], out["volume"]

    # --- relative volume ---
    baseline = vol.rolling(rvol_window, min_periods=1).mean()
    out["rvol"] = vol / (baseline + EPS)

    # --- OBV ---
    direction = np.sign(c.diff()).fillna(0.0)
    out["obv"] = (direction * vol).fillna(0.0).cumsum()

    # --- MFI ---
    typical = (h + l + c) / 3.0
    money = typical * vol
    delta = typical.diff()
    pos = money.where(delta > 0, 0.0)
    neg = money.where(delta < 0, 0.0)
    pos_sum = pos.rolling(14, min_periods=14).sum()
    neg_sum = neg.rolling(14, min_periods=14).sum()
    out["mfi14"] = 100.0 - (100.0 / (1.0 + pos_sum / (neg_sum + EPS)))

    # --- Chaikin Money Flow ---
    rng = (h - l).replace(0.0, np.nan)
    mfm = ((c - l) - (h - c)) / rng
    cmf = (mfm * vol).rolling(20, min_periods=20).sum() / vol.rolling(20, min_periods=20).sum()
    out["cmf20"] = cmf

    # --- close-location directional volume (a taker-side proxy, not true CVD) ---
    close_loc = ((c - l) / rng).fillna(0.5)
    out["buy_volume_proxy"] = vol * close_loc
    out["sell_volume_proxy"] = vol * (1.0 - close_loc)
    out["delta_volume"] = out["buy_volume_proxy"] - out["sell_volume_proxy"]
    out["cvd_proxy"] = out["delta_volume"].cumsum()

    # --- volume expansion flags ---
    out["volume_expanding"] = (out["rvol"] > 1.5).astype("int8")
    out["volume_contracting"] = (out["rvol"] < 0.7).astype("int8")
    return out