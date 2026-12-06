"""Trading session / calendar detection per asset class."""

from __future__ import annotations

import pandas as pd

from src.core.models import Regime


def add_session(df: pd.DataFrame, calendar: str = "crypto_24_7") -> pd.DataFrame:
    """Add hourly session and open/closed flags.

    ``crypto_24_7`` is always open. ``fx_weekday`` closes Friday 21:00 UTC to
    Sunday 21:00 UTC. Sessions use UTC hours.
    """
    out = df.copy()
    idx = pd.DatetimeIndex(out.index)
    hours = idx.hour

    if calendar == "crypto_24_7":
        out["market_open"] = 1
    elif calendar in ("fx_weekday", "commodity_weekday"):
        weekday = idx.weekday                      # Monday=0 ... Sunday=6
        closed = (weekday == 5) | (weekday == 6)
        if calendar == "fx_weekday":
            closed = closed | ((weekday == 4) & (hours >= 21))
        out["market_open"] = (~closed).astype("int8")
    else:
        out["market_open"] = 1

    session = pd.Series("asia", index=out.index, dtype=object)
    session[(hours >= 7) & (hours < 12)] = "london"
    session[(hours >= 12) & (hours < 17)] = "london_ny_overlap"
    session[(hours >= 17) & (hours < 21)] = "new_york"
    session[(hours >= 21) | (hours < 1)] = "late_ny_asia"
    out["session"] = session
    out["hour_of_day"] = hours
    out["is_weekend"] = pd.Series(idx.weekday >= 5, index=out.index).astype("int8")
    return out


def tradeable(regimes: pd.Series) -> bool:
    return regimes not in (Regime.EXTREME_VOL.value, Regime.ILLIQUID.value)