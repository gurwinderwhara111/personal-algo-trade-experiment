"""Trade accounting: gross vs net PnL after fees."""

from __future__ import annotations

from src.core.models import Trade


def gross_pnl(trade: Trade) -> float:
    return trade.direction * (trade.exit_price - trade.entry_price) * trade.quantity


def net_pnl(trade: Trade) -> float:
    return gross_pnl(trade) - trade.fees