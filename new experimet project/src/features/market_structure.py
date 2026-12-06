"""Market structure engine.

Swing points are *confirmed* structures, not forecasts. A pivot that needs
``right`` bars to its right is only revealed at the confirmation bar, so every
feature computed here is valid at the time it appears (no look-ahead bias).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-12


def confirmed_swings(
    df: pd.DataFrame, left: int = 2, right: int = 2
) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    """Return (swing_high_level, swing_low_level, swing_high_bar, swing_low_bar).

    Values are placed at the *confirmation* bar: a pivot at bar ``i`` appears at
    bar ``i + right``.
    """
    highs = df["high"].to_numpy()
    lows = df["low"].to_numpy()
    n = len(df)
    sh_level = np.full(n, np.nan)
    sl_level = np.full(n, np.nan)
    sh_bar = np.full(n, -1, dtype=int)
    sl_bar = np.full(n, -1, dtype=int)

    for i in range(left, n - right):
        window = slice(i - left, i + right + 1)
        if highs[i] >= highs[window].max() and highs[i] > highs[i - 1] and highs[i] > highs[i + 1]:
            confirm = i + right
            sh_level[confirm] = highs[i]
            sh_bar[confirm] = i
        if lows[i] <= lows[window].min() and lows[i] < lows[i - 1] and lows[i] < lows[i + 1]:
            confirm = i + right
            sl_level[confirm] = lows[i]
            sl_bar[confirm] = i

    return (
        pd.Series(sh_level, index=df.index, name="swing_high"),
        pd.Series(sl_level, index=df.index, name="swing_low"),
        pd.Series(sh_bar, index=df.index, name="swing_high_bar"),
        pd.Series(sl_bar, index=df.index, name="swing_low_bar"),
    )


def add_market_structure(
    df: pd.DataFrame, left: int = 2, right: int = 2, equal_tol_atr: float = 0.35
) -> pd.DataFrame:
    out = df.copy()
    sh, sl, sh_bar, sl_bar = confirmed_swings(out, left=left, right=right)
    out["swing_high"], out["swing_low"] = sh, sl
    out["swing_high_bar"], out["swing_low_bar"] = sh_bar, sl_bar
    out["has_swing_high"] = sh.notna().astype("int8")
    out["has_swing_low"] = sl.notna().astype("int8")

    atr = out["atr14"] if "atr14" in out.columns else (out["high"] - out["low"]).rolling(14, min_periods=1).mean()
    close = out["close"]

    # --- last confirmed swing levels (causal: rolled with a forward limit) ---
    out["last_swing_high"] = sh.ffill()
    out["last_swing_low"] = sl.ffill()
    out["prev_swing_high"] = sh.dropna().ffill().where(
        sh.notna().cumsum() >= 2, other=np.nan
    ).reindex(out.index).ffill()
    out["prev_swing_low"] = sl.dropna().ffill().where(
        sl.notna().cumsum() >= 2, other=np.nan
    ).reindex(out.index).ffill()

    # --- higher high / higher low structure (uses confirmed swings only) ---
    hh = (sh.dropna().shift(0) > sh.dropna().shift(1))
    hh_full = hh.reindex(out.index).fillna(False).astype("int8")
    ll_full = (sl.dropna().shift(0) < sl.dropna().shift(1)).reindex(out.index).fillna(False).astype("int8")
    lh_full = (sh.dropna().shift(0) < sh.dropna().shift(1)).reindex(out.index).fillna(False).astype("int8")
    hl_full = (sl.dropna().shift(0) > sl.dropna().shift(1)).reindex(out.index).fillna(False).astype("int8")
    out["higher_high"] = hh_full
    out["lower_high"] = lh_full
    out["higher_low"] = hl_full
    out["lower_low"] = ll_full

    tol = equal_tol_atr * atr
    equal_high = (
        (sh.dropna().shift(0) - sh.dropna().shift(1)).abs() <= tol.reindex(sh.dropna().index)
    ).reindex(out.index).fillna(False).astype("int8")
    equal_low = (
        (sl.dropna().shift(0) - sl.dropna().shift(1)).abs() <= tol.reindex(sl.dropna().index)
    ).reindex(out.index).fillna(False).astype("int8")
    out["equal_high"] = equal_high
    out["equal_low"] = equal_low

    # --- break of structure / change of character (state machine) ---
    n = len(out)
    close_np = close.to_numpy()
    sh_lvl = out["last_swing_high"].to_numpy()
    sl_lvl = out["last_swing_low"].to_numpy()
    atr_np = (tol + EPS).to_numpy()

    structure = np.zeros(n, dtype=int)   # +1 bullish structure, -1 bearish
    bos_bull = np.zeros(n, dtype=np.int8)
    bos_bear = np.zeros(n, dtype=np.int8)
    choch_bull = np.zeros(n, dtype=np.int8)
    choch_bear = np.zeros(n, dtype=np.int8)

    last_sh = np.nan
    last_sl = np.nan
    prev_structure = 0
    for i in range(1, n):
        if not np.isnan(sh_lvl[i - 1]):
            last_sh = sh_lvl[i - 1]
        if not np.isnan(sl_lvl[i - 1]):
            last_sl = sl_lvl[i - 1]
        c = close_np[i]
        prev = prev_structure
        if not np.isnan(last_sh) and c > last_sh:
            # fire only on a fresh transition into bullish structure
            if prev_structure != 1:
                if prev >= 0:
                    bos_bull[i] = 1
                else:
                    choch_bull[i] = 1
            prev_structure = 1
        elif not np.isnan(last_sl) and c < last_sl:
            if prev_structure != -1:
                if prev <= 0:
                    bos_bear[i] = 1
                else:
                    choch_bear[i] = 1
            prev_structure = -1
        # unchanged otherwise
        structure[i] = prev_structure

    out["structure"] = pd.Series(structure, index=out.index)
    out["bos_bull"] = pd.Series(bos_bull, index=out.index)
    out["bos_bear"] = pd.Series(bos_bear, index=out.index)
    out["choch_bull"] = pd.Series(choch_bull, index=out.index)
    out["choch_bear"] = pd.Series(choch_bear, index=out.index)

    # --- practical support/resistance proxies ---
    out["support_zone"] = out["last_swing_low"]
    out["resistance_zone"] = out["last_swing_high"]
    out["distance_to_support_atr"] = (close - out["last_swing_low"]) / (atr + EPS)
    out["distance_to_resistance_atr"] = (out["last_swing_high"] - close) / (atr + EPS)
    return out