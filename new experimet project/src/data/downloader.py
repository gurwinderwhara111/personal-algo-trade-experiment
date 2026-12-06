"""Historical data downloaders.

BTC uses the public Binance spot kline endpoint (no API key required for
public market data). If the network is unavailable and the market config allows
it we fall back to a deterministic synthetic series so the rest of the pipeline
can run offline for development and testing.
"""

from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.core.logger import get_logger  # noqa: E402
from src.feeds.synthetic_feed import generate_synthetic_ohlcv  # noqa: E402

logger = get_logger("data.downloader")

_BINANCE_INTERVAL_MS = {
    "1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000,
    "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000,
}


def _to_ms(ts: str | datetime) -> int:
    dt = pd.Timestamp(ts)
    if dt.tzinfo is None:
        dt = dt.tz_localize("UTC")
    return int(dt.tz_convert("UTC").value // 1_000_000)


def download_binance_klines(
    symbol: str,
    interval: str = "1m",
    start: str | datetime | None = None,
    end: str | datetime | None = None,
    base_url: str = "https://api.binance.com",
    batch_limit: int = 1000,
    max_retries: int = 3,
) -> pd.DataFrame:
    """Fetch klines with pagination. Returns UTC-indexed OHLCV."""
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    start_ms = _to_ms(start) if start else now_ms - _BINANCE_INTERVAL_MS[interval] * batch_limit
    end_ms = _to_ms(end) if end else now_ms
    step = _BINANCE_INTERVAL_MS[interval]

    session = requests.Session()
    rows: list[list] = []
    cursor = start_ms
    while cursor < end_ms:
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": cursor,
            "endTime": end_ms,
            "limit": batch_limit,
        }
        batch = None
        for attempt in range(max_retries):
            try:
                resp = session.get(f"{base_url}/api/v3/klines", params=params, timeout=15)
                resp.raise_for_status()
                batch = resp.json()
                break
            except Exception as exc:  # noqa: BLE001
                logger.warning("binance attempt %s failed: %s", attempt + 1, exc)
                time.sleep(1.0 + attempt)
        if batch is None:
            raise RuntimeError(f"failed to download klines after {max_retries} attempts")
        if not batch:
            break
        rows.extend(batch)
        cursor = batch[-1][0] + step
        if len(batch) < batch_limit:
            break

    df = pd.DataFrame(rows, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_volume", "trades", "taker_base", "taker_quote", "ignore",
    ])
    if df.empty:
        return df
    df["timestamp"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.set_index("timestamp")[["open", "high", "low", "close", "volume"]].sort_index()


def load_or_fetch_ohlcv(cfg: dict, market_cfg: dict, force: bool = False) -> pd.DataFrame:
    """Load cached validated data if present, otherwise download (or synth)."""
    raw_dir = Path(cfg["paths"]["raw"])
    raw_dir.mkdir(parents=True, exist_ok=True)
    symbol = market_cfg["symbol"]
    interval = market_cfg["data"]["interval"]
    cache = raw_dir / f"{symbol}_{interval}_raw.parquet"

    if cache.exists() and not force:
        logger.info("loading cached %s", cache.name)
        return pd.read_parquet(cache)

    source = market_cfg["data"].get("source", "synthetic")
    df = pd.DataFrame()
    if source == "binance":
        symbol_l = symbol.upper()
        try:
            df = download_binance_klines(
                symbol=symbol_l,
                interval=interval,
                start=market_cfg["data"].get("start"),
                end=market_cfg["data"].get("end"),
                base_url=market_cfg["data"].get("base_url", "https://api.binance.com"),
            )
            logger.info("downloaded %s rows from binance", len(df))
        except Exception as exc:  # noqa: BLE001
            logger.warning("binance download failed (%s)", exc)
            df = pd.DataFrame()

    if df.empty:
        if not market_cfg["data"].get("synthetic_fallback", True):
            raise RuntimeError("no data available and synthetic_fallback disabled")
        logger.warning("using SYNTHETIC data for %s (network unavailable)", symbol)
        df = generate_synthetic_ohlcv(
            n_bars=int(market_cfg["data"].get("synthetic_bars", 12000)),
            interval=interval,
            seed=cfg.get("random_seed", 7),
        )

    df.to_parquet(cache)
    return df