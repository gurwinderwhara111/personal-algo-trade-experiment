"""Timeframe resampling for multi-timeframe analysis."""

from __future__ import annotations

import pandas as pd

RESAMPLE_MAP = {
    "1m": "1min", "3m": "3min", "5m": "5min", "15m": "15min",
    "30m": "30min", "1h": "1h", "4h": "4h", "1d": "1d",
}


def resample(df: pd.DataFrame, target: str) -> pd.DataFrame:
    """Aggregate a lower timeframe to ``target`` with correct OHLCV rules."""
    rule = RESAMPLE_MAP[target]
    out = df.resample(rule, label="left", closed="left").agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    ).dropna()
    return out


def build_timeframes(base: pd.DataFrame, timeframes: list[str]) -> dict[str, pd.DataFrame]:
    """Return a dict of timeframe -> frame for all requested timeframes."""
    base_interval = _infer_interval(base)
    results = {}
    for tf in timeframes:
        if tf == base_interval:
            results[tf] = base.copy()
        else:
            results[tf] = resample(base, tf)
    return results


def _infer_interval(df: pd.DataFrame) -> str:
    if len(df) < 3:
        return "1m"
    diff = df.index.to_series().diff().dropna().median()
    minutes = max(1, int(diff.total_seconds() // 60))
    return f"{minutes}m"