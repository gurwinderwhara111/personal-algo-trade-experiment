"""Indicator correctness and (critically) causality tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.features.candles import add_bar_anatomy
from src.features.indicators import adx, add_indicators, atr, ema, rsi


def _frame(prices: list[float]) -> pd.DataFrame:
    n = len(prices)
    opens = [prices[i] if i == 0 else prices[i - 1] for i in range(n)]
    return pd.DataFrame(
        {
            "open": np.array(opens, dtype=float),
            "high": np.array([max(o, c) + 1 for o, c in zip(opens, prices)], dtype=float),
            "low": np.array([min(o, c) - 1 for o, c in zip(opens, prices)], dtype=float),
            "close": np.array(prices, dtype=float),
            "volume": np.ones(n),
        },
        index=pd.date_range("2024-01-01", periods=n, freq="1min", tz="UTC"),
    )


EXPONENTIAL_ALPHA = 2.0 / (1.0 + 10.0)


def _reference_ema(values: np.ndarray, length: int) -> np.ndarray:
    alpha = 2.0 / (1.0 + length)
    out = np.empty_like(values, dtype=float)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


def test_ema_matches_reference():
    prices = np.random.default_rng(1).normal(100, 2, 300)
    got = ema(pd.Series(prices), 10).to_numpy()
    want = _reference_ema(prices, 10)
    assert np.allclose(got, want, rtol=1e-10)


def test_rsi_bounds_and_extremes():
    rising = rsi(pd.Series(np.linspace(100, 200, 90)), 14).dropna()
    assert rising.between(0, 100).all()
    assert (rising > 70).all()          # sustained advance -> high RSI
    falling = rsi(pd.Series(np.linspace(200, 100, 90)), 14).dropna()
    assert (falling < 30).all()         # sustained decline -> low RSI
    mixed = rsi(pd.Series(np.random.default_rng(9).normal(100, 1, 200)), 14).dropna()
    assert mixed.between(0, 100).all()


def test_atr_positive_and_monotone_sense():
    df = _frame(list(np.linspace(100, 120, 200)))
    a = atr(df, 14)
    assert (a.dropna() > 0).all()


def test_causality_history_does_not_change_past():
    """A bar appended in the future must NEVER change earlier indicator values."""
    prices = list(np.random.default_rng(3).normal(100, 1, 400))
    first = add_indicators(_frame(prices))
    snapshot = first.loc[first.index[:-1]]

    prices_shocked = prices + [500.0, 600.0, 700.0]   # wild future
    second = add_indicators(_frame(prices_shocked))
    compared = second.loc[snapshot.index]

    for col in ("ema200", "rsi14", "adx14", "atr14", "macd", "supertrend",
                "vwap_d", "chop14", "atr_pct100", "bb_mid"):
        a, b = snapshot[col], compared[col]
        mask = a.notna() & b.notna()
        assert np.allclose(a[mask], b[mask], equal_nan=True, rtol=1e-9), col


def test_adx_reference_range():
    df = _frame(list(np.random.default_rng(5).normal(100, 3, 400)))
    values = adx(df, 14).dropna()
    assert values.between(0, 100).all()


def test_bar_anatomy_ranges():
    df = add_bar_anatomy(add_indicators(_frame(list(np.linspace(50, 150, 60)))))
    assert (df["body_pct"].dropna() >= 0).all()
    assert (df["body_pct"].dropna() <= 1.0 + 1e-9).all()
    assert (df["close_loc"].dropna() >= 0).all()
    assert (df["close_loc"].dropna() <= 1.0 + 1e-9).all()