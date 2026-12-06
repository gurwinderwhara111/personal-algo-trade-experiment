"""Exchange order filters (tick size, step size, min notional).

An order rejected by these rules is logged, never silently adjusted into a
larger position.
"""

from __future__ import annotations

import math

from src.core.models import Order


def _round_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    return math.floor(round(value / step, 9)) * step


def validate_order(order: Order, market: dict, price: float) -> tuple[bool, str]:
    step = float(market.get("quantity_step", 0.0) or 0.0)
    min_qty = float(market.get("min_qty", 0.0) or 0.0)
    min_notional = float(market.get("min_notional", 0.0) or 0.0)

    if order.quantity <= 0:
        return False, "non-positive quantity"
    if step > 0:
        rounded = _round_step(order.quantity, step)
        if abs(rounded - order.quantity) > 1e-12:
            return False, f"quantity {order.quantity} not on step {step}"
    if min_qty and order.quantity < min_qty:
        return False, f"quantity below min_qty {min_qty}"
    notional = order.quantity * price
    if min_notional and notional < min_notional:
        return False, f"notional {notional:.2f} below min_notional {min_notional}"
    return True, "ok"