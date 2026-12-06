"""Data validation tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.data.validator import validate


def _base(n: int = 500) -> pd.DataFrame:
    rng = np.random.default_rng(11)
    close = 100 + np.cumsum(rng.normal(0, 0.1, n))
    return pd.DataFrame(
        {
            "open": close * 0.999,
            "high": close * 1.002,
            "low": close * 0.998,
            "close": close,
            "volume": np.abs(rng.normal(10, 2, n)),
        },
        index=pd.date_range("2024-01-01", periods=n, freq="1min", tz="UTC"),
    )


def test_clean_frame_passes():
    df, report = validate(_base(), "T")
    assert report.ok, report.notes
    assert report.rows_out == len(df)


def test_duplicates_detected_and_removed():
    df = _base()
    dup = pd.concat([df, df.iloc[[100]]])
    cleaned, report = validate(dup, "T")
    assert report.duplicate_bars > 0
    assert not cleaned.index.duplicated().any()


def test_out_of_order_is_sorted():
    df = _base()
    shuffled = df.sample(frac=1.0, random_state=0)
    cleaned, report = validate(shuffled, "T")
    assert cleaned.index.is_monotonic_increasing
    assert report.out_of_order_bars > 0


def test_ohlc_violations_clamped():
    df = _base()
    df.loc[df.index[50], "high"] = df.loc[df.index[50], "low"] - 5.0  # high below low
    cleaned, report = validate(df, "T")
    row = cleaned.loc[df.index[50]]
    assert row["high"] >= row["low"]
    assert report.ohlc_violations >= 1


def test_gaps_are_detected():
    df = _base()
    dropped = df.drop(df.index[100:106])
    _, report = validate(dropped, "T")
    assert report.missing_bars == 6


def test_extreme_spike_is_clamped():
    df = _base()
    df.loc[df.index[200], "close"] = 1_000_000.0
    df.loc[df.index[200], ["open", "high", "low"]] = 1_000_000.0
    cleaned, report = validate(df, "T")
    assert report.price_outliers >= 1
    assert cleaned.loc[df.index[200], "close"] < 1_000_000.0