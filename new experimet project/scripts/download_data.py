"""Download and validate BTCUSDT historical data from Binance public endpoints.

Public market data requires no API credentials.

    python scripts/download_data.py --interval 1m --start 2024-01-01 --end 2024-01-08
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import get_market_config, load_config, project_path
from src.core.logger import get_logger
from src.data.downloader import download_binance_klines
from src.data.validator import save_validated, validate
from src.data.storage import file_checksum


def main() -> int:
    parser = argparse.ArgumentParser(description="download BTCUSDT klines")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="1m")
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--market", default="btc")
    args = parser.parse_args()

    logger = get_logger("download")
    cfg = load_config()
    market = get_market_config(cfg, args.market)
    market["symbol"] = args.symbol

    logger.info("downloading %s %s %s..%s", args.symbol, args.interval, args.start, args.end)
    df = download_binance_klines(
        symbol=args.symbol.upper(), interval=args.interval, start=args.start, end=args.end,
        base_url=market.get("data", {}).get("base_url", "https://api.binance.com"),
    )
    if df.empty:
        logger.error("no data returned")
        return 1
    logger.info("fetched %d bars", len(df))

    clean, report = validate(df, args.symbol)
    logger.info("validation ok=%s notes=%s", report.ok, report.notes)

    raw_dir = project_path(cfg, "raw")
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / f"{args.symbol}_{args.interval}_raw.parquet"
    df.to_parquet(raw_path)
    logger.info("raw  -> %s (sha256 %s)", raw_path, file_checksum(raw_path)[:16])

    clean_path = save_validated(clean, cfg, args.symbol, args.interval)
    logger.info("clean -> %s (sha256 %s)", clean_path, file_checksum(clean_path)[:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())