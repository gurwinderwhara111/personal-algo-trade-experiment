"""Dynamic take-profit and exit management.

Exit modes:

``cents``        absolute dollar target (e.g. 20 cents), hit and close. The
                 price level is derived from the sized quantity, so the dollar
                 amount is exactly what is booked.
``r_multiple``   price-level target at a fixed R multiple (tested via sweep).
``cents_trail``  book a first slice at a cents target, move the stop to cover
                 costs, and let the remainder run under the trailing stop
                 (PRD Mode B: partial profit plus trailing runner).
"""

from __future__ import annotations

from src.core.models import Position


class TargetManager:
    def __init__(self, mode: str = "cents", cost_buffer_atr: float = 0.25) -> None:
        self.mode = mode
        self.cost_buffer_atr = cost_buffer_atr

    def attach_partial_level(self, pos: Position) -> None:
        """Pre-compute the partial take level once the quantity is known."""
        trade = pos.trade
        cents = trade.partial_cents if hasattr(trade, "partial_cents") else None
        if not cents:
            return
        # partial_cents is in CENTS; convert to a per-unit price distance.
        price_move = (cents / 100.0) / trade.quantity if trade.quantity else 0.0
        if price_move <= 0:
            return
        pos.partial_price = (
            trade.entry_price + price_move if trade.side.value == "long"
            else trade.entry_price - price_move
        )

    def should_take_partial(self, pos: Position, row) -> bool:
        if pos.partial_done or pos.partial_price <= 0:
            return False
        if pos.trade.side.value == "long":
            return row["high"] >= pos.partial_price
        return row["low"] <= pos.partial_price

    def update(self, pos: Position, row) -> None:
        """No-op hook for adaptive exits (momentum deterioration, structure break)."""
        return None