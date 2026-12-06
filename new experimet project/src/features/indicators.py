"""Vectorised, causal (no look-ahead) technical indicators.

Every function only uses data up to and including the current row, so a value
at index ``t`` is a valid input for a decision made at the close of bar ``t``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-12


# --------------------------------------------------------------------------- #
# Trend / momentum
# --------------------------------------------------------------------------- #
def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False).mean()


def sma(series: pd.Series, length: int) -> pd.Series:
    return series.rolling(length, min_periods=length).mean()


def rsi(series: pd.Series, length: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    roll_up = gain.ewm(alpha=1.0 / length, adjust=False).mean()
    roll_down = loss.ewm(alpha=1.0 / length, adjust=False).mean()
    rs = roll_up / (roll_down + EPS)
    return 100.0 - (100.0 / (1.0 + rs))


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    line = ema(series, fast) - ema(series, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def roc(series: pd.Series, length: int = 5) -> pd.Series:
    return (series / series.shift(length) - 1.0) * 100.0


# --------------------------------------------------------------------------- #
# Volatility / range
# --------------------------------------------------------------------------- #
def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift(1)
    ranges = pd.concat([
        (df["high"] - df["low"]).abs(),
        (df["high"] - prev_close).abs(),
        (df["low"] - prev_close).abs(),
    ], axis=1)
    return ranges.max(axis=1)


def atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
    tr = true_range(df)
    return tr.ewm(alpha=1.0 / length, adjust=False).mean()


def bollinger(series: pd.Series, length: int = 20, mult: float = 2.0):
    mid = sma(series, length)
    std = series.rolling(length, min_periods=length).std(ddof=0)
    return mid, mid + mult * std, mid - mult * std


def keltner(df: pd.DataFrame, length: int = 20, atr_mult: float = 1.5):
    basis = ema(df["close"], length)
    band = atr(df, length) * atr_mult
    return basis, basis + band, basis - band


def historical_volatility(df: pd.DataFrame, length: int = 20) -> pd.Series:
    ret = np.log(df["close"]).diff()
    return ret.rolling(length, min_periods=length).std(ddof=0)


def atr_percentile(atr_series: pd.Series, lookback: int = 100) -> pd.Series:
    """Percentile rank (0-1) of ATR vs its trailing window. Causal."""
    def _pct(window: np.ndarray) -> float:
        if len(window) < 2:
            return np.nan
        return float((window <= window[-1]).mean())
    return atr_series.rolling(lookback, min_periods=lookback).apply(_pct, raw=True)


def choppiness_index(df: pd.DataFrame, length: int = 14) -> pd.Series:
    tr = true_range(df)
    range_sum = tr.rolling(length, min_periods=length).sum()
    highest = df["high"].rolling(length, min_periods=length).max()
    lowest = df["low"].rolling(length, min_periods=length).min()
    rng = (highest - lowest).replace(0.0, np.nan)
    scale = 100.0 / np.log10(length)
    return scale * np.log10(range_sum / rng)


# --------------------------------------------------------------------------- #
# Trend strength
# --------------------------------------------------------------------------- #
def adx(df: pd.DataFrame, length: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    up_move = high.diff()
    down_move = (-low).diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    plus_dm = pd.Series(plus_dm, index=df.index)
    minus_dm = pd.Series(minus_dm, index=df.index)
    tr = true_range(df)
    alpha = 1.0 / length
    atr_s = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_di = 100.0 * (plus_dm.ewm(alpha=alpha, adjust=False).mean() / (atr_s + EPS))
    minus_di = 100.0 * (minus_dm.ewm(alpha=alpha, adjust=False).mean() / (atr_s + EPS))
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di + EPS)
    return dx.ewm(alpha=alpha, adjust=False).mean()


def supertrend(df: pd.DataFrame, length: int = 10, mult: float = 3.0):
    """Returns (supertrend, direction) where direction=+1 long, -1 short, causal."""
    hl2 = (df["high"] + df["low"]) / 2.0
    atr_v = atr(df, length)
    upper = hl2 + mult * atr_v
    lower = hl2 - mult * atr_v
    close = df["close"]

    st = np.full(len(df), np.nan)
    direction = np.full(len(df), 0.0)
    final_upper = upper.to_numpy().copy()
    final_lower = lower.to_numpy().copy()
    close_np = close.to_numpy()

    for i in range(1, len(df)):
        prev_upper = final_upper[i - 1]
        prev_lower = final_lower[i - 1]
        if close_np[i - 1] <= prev_lower:
            final_lower[i] = max(lower.to_numpy()[i], prev_lower)
        else:
            final_lower[i] = lower.to_numpy()[i]
        if close_np[i - 1] >= prev_upper:
            final_upper[i] = min(upper.to_numpy()[i], prev_upper)
        else:
            final_upper[i] = upper.to_numpy()[i]

        if not np.isnan(st[i - 1]):
            if st[i - 1] == final_upper[i - 1] and close_np[i] > final_upper[i]:
                st[i], direction[i] = final_lower[i], 1.0
            elif st[i - 1] == final_lower[i - 1] and close_np[i] < final_lower[i]:
                st[i], direction[i] = final_upper[i], -1.0
            else:
                st[i], direction[i] = st[i - 1], direction[i - 1]
        else:
            if close_np[i] > upper.to_numpy()[i]:
                st[i], direction[i] = final_lower[i], 1.0
            else:
                st[i], direction[i] = final_upper[i], -1.0

    return (
        pd.Series(st, index=df.index, name="supertrend"),
        pd.Series(direction, index=df.index, name="supertrend_dir"),
    )


# --------------------------------------------------------------------------- #
# Volume-weighted / VWAP
# --------------------------------------------------------------------------- #
def vwap_anchored(df: pd.DataFrame, freq: str = "D") -> pd.Series:
    """Cumulative VWAP anchored at the start of each period (causal)."""
    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    pv = typical * df["volume"]
    group = df.index  # default single group
    if freq:
        group = df.index.floor(freq)
    cum_pv = pv.groupby(pd.Series(group, index=df.index)).cumsum()
    cum_v = df["volume"].groupby(pd.Series(group, index=df.index)).cumsum()
    return cum_pv / (cum_v + EPS)


def vwap_rolling(df: pd.DataFrame, window: int = 60) -> pd.Series:
    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    pv = (typical * df["volume"]).rolling(window, min_periods=1).sum()
    vol = df["volume"].rolling(window, min_periods=1).sum()
    return pv / (vol + EPS)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add the full default indicator set. Returns a new frame."""
    out = df.copy()
    close = out["close"]

    out["ema9"] = ema(close, 9)
    out["ema20"] = ema(close, 20)
    out["ema50"] = ema(close, 50)
    out["ema200"] = ema(close, 200)
    out["rsi14"] = rsi(close, 14)
    macd_line, macd_sig, macd_hist = macd(close)
    out["macd"], out["macd_signal"], out["macd_hist"] = macd_line, macd_sig, macd_hist
    out["adx14"] = adx(out, 14)
    out["atr14"] = atr(out, 14)
    bb_mid, bb_up, bb_lo = bollinger(close, 20, 2.0)
    out["bb_mid"], out["bb_upper"], out["bb_lower"] = bb_mid, bb_up, bb_lo
    kc_mid, kc_up, kc_lo = keltner(out, 20, 1.5)
    out["kc_mid"], out["kc_upper"], out["kc_lower"] = kc_mid, kc_up, kc_lo
    out["roc5"] = roc(close, 5)
    out["roc10"] = roc(close, 10)
    out["hv20"] = historical_volatility(out, 20)
    out["atr_pct100"] = atr_percentile(out["atr14"], 100)
    out["chop14"] = choppiness_index(out, 14)
    st_val, st_dir = supertrend(out, 10, 3.0)
    out["supertrend"], out["supertrend_dir"] = st_val, st_dir
    out["vwap_d"] = vwap_anchored(out, "D")
    out["vwap_60"] = vwap_rolling(out, 60)
    out["ema50_slope"] = out["ema50"].diff(5)
    out["ema200_slope"] = out["ema200"].diff(5)
    return out