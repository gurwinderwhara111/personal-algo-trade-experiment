"""Explicit cost model in basis points.

All scalping conclusions are meaningless unless costs are modelled explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CostModel:
    maker_fee_bps: float = 10.0
    taker_fee_bps: float = 10.0
    slippage_bps: float = 1.0
    spread_bps: float = 2.0

    def fee_bps(self, order_type: str = "market") -> float:
        return self.maker_fee_bps if order_type == "limit" else self.taker_fee_bps

    def spread_cost_bps(self, order_type: str = "market") -> float:
        # A marketable order pays the half-spread on entry and exit (round trip).
        return self.spread_bps if order_type == "market" else max(0.0, self.spread_bps / 2.0)

    def slippage_bps_for(self, order_type: str = "market") -> float:
        return self.slippage_bps if order_type == "market" else 0.0

    def round_trip_bps(self, order_type: str = "market") -> float:
        """Total bps paid across entry AND exit."""
        return 2.0 * (
            self.fee_bps(order_type) + self.spread_cost_bps(order_type)
            + self.slippage_bps_for(order_type)
        )

    def cost_of_fill(self, price: float, quantity: float, order_type: str = "market") -> float:
        notional = price * quantity
        bps = self.fee_bps(order_type) + self.spread_cost_bps(order_type) + self.slippage_bps_for(order_type)
        return notional * bps / 10_000.0