"""Portfolio / ledger state for the backtester."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from src.backtest.accounting import gross_pnl, net_pnl
from src.core.models import Position, Trade


@dataclass
class Portfolio:
    starting_equity: float
    cash: float = 0.0
    positions: dict[str, Position] = field(default_factory=dict)
    trades: list[Trade] = field(default_factory=list)
    equity_curve: list[tuple[pd.Timestamp, float]] = field(default_factory=list)
    peak_equity: float = 0.0
    max_drawdown: float = 0.0

    def __post_init__(self) -> None:
        self.cash = self.starting_equity
        self.peak_equity = self.starting_equity

    # ---------------------------------------------------------------- #
    def unrealized(self, mark: dict[str, float]) -> float:
        total = 0.0
        for symbol, pos in self.positions.items():
            price = mark.get(symbol)
            if price is None:
                continue
            total += pos.trade.direction * (price - pos.trade.entry_price) * pos.trade.quantity
        return total

    def equity(self, mark: dict[str, float]) -> float:
        return self.cash + self.unrealized(mark)

    def record_equity(self, ts: pd.Timestamp, mark: dict[str, float]) -> float:
        eq = self.equity(mark)
        self.equity_curve.append((ts, eq))
        if eq > self.peak_equity:
            self.peak_equity = eq
        if self.peak_equity > 0:
            dd = (self.peak_equity - eq) / self.peak_equity
            self.max_drawdown = max(self.max_drawdown, dd)
        return eq

    def open_position(self, pos: Position, fee: float) -> None:
        """Fees are paid on entry; realised cash only moves on exit."""
        self.cash -= fee
        self.positions[pos.trade.symbol] = pos

    def close_position(self, symbol: str, price: float, exit_ts, reason: str, fee: float,
                       fraction: float = 1.0) -> Trade:
        """Close ``fraction`` of a position. Partial exits bank PnL immediately.

        ``trade.gross_pnl`` and ``trade.fees`` accumulate across partial and
        final exits, so the final ``net_pnl`` is the whole-trade result.
        """
        pos = self.positions.get(symbol)
        if pos is None:
            raise KeyError(f"no open position for {symbol}")
        trade = pos.trade
        quantity = trade.quantity * fraction
        side = trade.direction

        gross = side * (price - trade.entry_price) * quantity
        net = gross - fee
        self.cash += net
        trade.gross_pnl += gross
        trade.fees += fee
        trade.quantity = max(0.0, trade.quantity - quantity)
        pos.realized_partial += net

        if trade.quantity <= 0.0:
            self.positions.pop(symbol, None)
            trade.exit_price = price
            trade.exit_time = exit_ts
            trade.exit_reason = reason.value if hasattr(reason, "value") else str(reason)
            trade.net_pnl = trade.gross_pnl - trade.fees
            self.trades.append(trade)
        return trade

    @property
    def realised_pnl(self) -> float:
        return self.cash - self.starting_equity