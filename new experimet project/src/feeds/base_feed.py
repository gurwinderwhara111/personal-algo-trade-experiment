"""Feed interface shared by every market adapter."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

import pandas as pd

from src.core.models import Bar


class BaseFeed(ABC):
    """A feed delivers bars in strict chronological order."""

    name: str = "base"

    @abstractmethod
    def bars(self) -> pd.DataFrame:
        """Return a UTC-indexed OHLCV(+bid/ask) DataFrame."""

    @staticmethod
    def to_bars(df: pd.DataFrame) -> list[Bar]:
        out: list[Bar] = []
        for ts, row in df.iterrows():
            ts = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts
            out.append(Bar(
                timestamp=ts,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row.get("volume", 0.0)),
                bid=float(row["bid"]) if pd.notna(row.get("bid")) else None,
                ask=float(row["ask"]) if pd.notna(row.get("ask")) else None,
            ))
        return out