"""Binance spot feed adapter (BTCUSDT)."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from src.data.downloader import download_binance_klines
from src.feeds.base_feed import BaseFeed


class BinanceFeed(BaseFeed):
    name = "binance"

    def __init__(
        self,
        symbol: str = "BTCUSDT",
        interval: str = "1m",
        start: str | datetime | None = None,
        end: str | datetime | None = None,
        eurusd_note: str | None = None,
        base_url: str = "https://api.binance.com",
    ) -> None:
        self.symbol = symbol.upper()
        self.interval = interval
        self.start = start
        self.end = end
        self.base_url = base_url

    def bars(self) -> pd.DataFrame:
        return download_binance_klines(
            symbol=self.symbol,
            interval=self.interval,
            start=self.start,
            end=self.end,
            base_url=self.base_url,
        )