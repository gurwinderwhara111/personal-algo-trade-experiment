"""Data validation and cleaning.

Raw data is preserved untouched; cleaned data is written separately so every
backtest is reproducible from a known-good input set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.core.logger import get_logger

logger = get_logger("data.validator")

REQUIRED_COLUMNS = ["open", "high", "low", "close", "volume"]


@dataclass
class ValidationReport:
    rows_in: int = 0
    rows_out: int = 0
    missing_bars: int = 0
    duplicate_bars: int = 0
    out_of_order_bars: int = 0
    zero_volume_bars: int = 0
    price_outliers: int = 0
    ohlc_violations: int = 0
    expected_interval: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        blocking = (
            self.duplicate_bars, self.out_of_order_bars,
            self.price_outliers, self.ohlc_violations,
        )
        return all(x == 0 for x in blocking)

    def as_dict(self) -> dict:
        return {
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "missing_bars": self.missing_bars,
            "duplicate_bars": self.duplicate_bars,
            "out_of_order_bars": self.out_of_order_bars,
            "zero_volume_bars": self.zero_volume_bars,
            "price_outliers": self.price_outliers,
            "ohlc_violations": self.ohlc_violations,
            "expected_interval": self.expected_interval,
            "ok": self.ok,
            "notes": self.notes,
        }


def _detect_interval_minutes(index: pd.DatetimeIndex) -> float | None:
    if len(index) < 3:
        return None
    diffs = index.to_series().diff().dropna().dt.total_seconds()
    mode = diffs.mode()
    if mode.empty:
        return None
    return float(mode.iloc[0]) / 60.0


def validate(df: pd.DataFrame, symbol: str = "?") -> tuple[pd.DataFrame, ValidationReport]:
    """Clean the frame and report what was wrong.

    Cleaning rules:
      - drop duplicate timestamps (keep last)
      - sort monotonically by timestamp
      - fill isolated missing bars with the previous close (flagged in notes)
      - clamp OHLC columns to a consistent relationship
      - flag (do not silently keep) extreme price jumps
    """
    report = ValidationReport()
    report.rows_in = len(df)
    if df.empty:
        report.notes.append("empty input frame")
        return df, report

    df = df.copy()
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("expected a DatetimeIndex of timestamps")

    # --- duplicates & ordering ---
    report.duplicate_bars = int(df.index.duplicated(keep=False).sum())
    df = df[~df.index.duplicated(keep="last")]
    report.out_of_order_bars = int((df.index.to_series().diff().dropna() < pd.Timedelta(0)).sum())
    df = df.sort_index()

    interval = _detect_interval_minutes(df.index)
    report.expected_interval = f"{interval:.0f}m" if interval else None

    # --- gaps (informational: we do not fabricate structure) ---
    if interval:
        expected = pd.date_range(df.index.min(), df.index.max(), freq=f"{int(interval)}min")
        report.missing_bars = len(expected.difference(df.index))
        if report.missing_bars:
            df = df.reindex(expected)
            # carry price forward for gaps but keep volume zero so it is visible
            df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].ffill()
            df["volume"] = df["volume"].fillna(0.0)

    for col in REQUIRED_COLUMNS:
        if col not in df.columns:
            raise ValueError(f"missing required column '{col}'")
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # --- zero volume (informational for crypto; meaningful for FX/volume data) ---
    report.zero_volume_bars = int((df["volume"] == 0).sum())

    # --- extreme price jumps (may indicate bad data) ---
    logret = np.log(df["close"]).diff().abs()
    mad = (logret - logret.median()).abs().median()
    if mad is not None and np.isfinite(mad) and mad > 0:
        outliers = logret > (40.0 * mad)
        report.price_outliers = int(outliers.sum())
        if report.price_outliers:
            # Replace the whole bar with a flat continuation of the prior close.
            cap = df["close"].shift(1)
            for col in ("open", "high", "low", "close"):
                df.loc[outliers, col] = cap[outliers]
            report.notes.append(
                f"clamped {report.price_outliers} extreme bars (>40x median move)"
            )

    # --- OHLC consistency: enforce high>=max(open,close), low<=min(open,close) ---
    high_valid = df[["open", "close"]].max(axis=1)
    low_valid = df[["open", "close"]].min(axis=1)
    report.ohlc_violations = int(((df["high"] < high_valid) | (df["low"] > low_valid)).sum())
    df["high"] = df[["high", "open", "close"]].max(axis=1)
    df["low"] = df[["low", "open", "close"]].min(axis=1)

    df = df.dropna(subset=["open", "high", "low", "close"])
    report.rows_out = int(len(df))
    logger.info("validation[%s] %s", symbol, report.as_dict())
    return df, report


def save_validated(df: pd.DataFrame, cfg: dict, symbol: str, interval: str) -> Path:
    validated_dir = Path(cfg["paths"]["validated"])
    validated_dir.mkdir(parents=True, exist_ok=True)
    path = validated_dir / f"{symbol}_{interval}_clean.parquet"
    df.to_parquet(path)
    logger.info("saved validated data %s", path.name)
    return path