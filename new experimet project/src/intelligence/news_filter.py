"""Event / news filter.

Uses an explicit economic calendar (CSV) with timestamps when available; if no
calendar is configured the filter is a documented no-op rather than an
invented heuristic. Instrument-specific blackout windows are applied.

Calendar CSV columns (optional): ``timestamp,currency_or_symbol,importance,event``
"""

from __future__ import annotations

from datetime import timedelta

import pandas as pd

from src.core.logger import get_logger

logger = get_logger("intelligence.news")

BLACKOUT_BEFORE = timedelta(minutes=30)
BLACKOUT_AFTER = timedelta(minutes=30)


class NewsFilter:
    def __init__(self, calendar_path: str | None = None) -> None:
        self._events: list[tuple[pd.Timestamp, str, int]] = []
        if calendar_path:
            self._load(calendar_path)

    def _load(self, path: str) -> None:
        try:
            df = pd.read_csv(path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("news calendar load failed (%s); filter is a no-op", exc)
            return
        if "timestamp" not in df.columns:
            logger.warning("news calendar missing 'timestamp' column; no-op")
            return
        ts = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        sym = df.get("currency_or_symbol", df.get("symbol", pd.Series(["*"] * len(df))))
        imp = df.get("importance", pd.Series([2] * len(df)))
        for t, s, i in zip(ts, sym, imp):
            if pd.notna(t):
                self._events.append((t, str(s).upper(), int(i) if str(i).isdigit() else 2))
        logger.info("loaded %d economic events", len(self._events))

    def blocked(self, when: pd.Timestamp, symbol: str, min_importance: int = 2) -> bool:
        if not self._events:
            return False
        symbol_u = symbol.upper()
        base = symbol_u.replace("USDT", "USD")[:3]
        for event_ts, sym, importance in self._events:
            if importance < min_importance:
                continue
            if sym not in ("*", symbol_u, base, symbol_u[:3]):
                continue
            if event_ts - BLACKOUT_BEFORE <= when <= event_ts + BLACKOUT_AFTER:
                return True
        return False