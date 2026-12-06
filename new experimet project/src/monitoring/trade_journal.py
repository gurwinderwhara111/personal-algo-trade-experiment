"""Append-only trade journal (JSONL)."""

from __future__ import annotations

import json
from pathlib import Path

from src.core.models import Trade


class TradeJournal:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def write(self, trades: list[Trade]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            for t in trades:
                if not t.exit_time:
                    continue
                handle.write(json.dumps({
                    "entry_time": str(t.entry_time), "exit_time": str(t.exit_time),
                    "symbol": t.symbol, "strategy": t.strategy, "side": t.side.value,
                    "entry_price": t.entry_price, "exit_price": t.exit_price,
                    "quantity": t.quantity, "fees": t.fees, "net_pnl": t.net_pnl,
                    "exit_reason": str(t.exit_reason), "regime": t.regime,
                }) + "\n")