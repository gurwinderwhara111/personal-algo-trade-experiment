"""Position sizing from the stop, including cost-aware risk.

    qty = allowed_risk / (per_unit_stop + per_unit_cost)

If the resulting order violates minimums, the correct action is to *skip the
trade* — never to silently increase risk.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from src.core.models import Signal


@dataclass
class SizingResult:
    quantity: float
    notional: float
    risk_amount: float
    skipped: bool = False
    reason: str = ""
    estimated_cost: float = 0.0
    min_equity_for_cost: float = 0.0


def round_to_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    n = math.floor(round(value / step, 9))
    return n * step


def size_position(
    signal: Signal,
    equity: float,
    risk_per_trade_pct: float,
    market: dict,
    cost_bps: float = 0.0,
    max_cost_ratio_of_reward: float = 0.25,
) -> SizingResult:
    """Size a trade so the stop distance plus costs fit the risk budget.

    Two honest gates decide whether a setup is tradeable at this equity:

    1. **Minimum notional** — if the risk budget cannot reach the exchange's
       smallest order, the trade is *skipped*, not upsized.
    2. **Cost as a fraction of the reward** — round-trip cost must not eat more
       than ``max_cost_ratio_of_reward`` of the target payoff. This ratio is
       scale-invariant, so it correctly stays stable as the account grows.

    ``min_equity_for_cost`` reports the equity at which gate 1 stops binding,
    which is the practical answer to "what capital does this strategy need?".
    """
    stop_distance = signal.risk_per_unit
    reward_distance = signal.reward_per_unit
    if stop_distance <= 0:
        return SizingResult(0, 0, 0, True, "invalid stop distance")

    allowed_risk = equity * risk_per_trade_pct / 100.0
    cost_per_unit = signal.entry_price * cost_bps / 10_000.0
    denom = stop_distance + cost_per_unit
    qty = round_to_step(allowed_risk / denom, float(market.get("quantity_step", 0.00001) or 0.00001))
    entry = signal.entry_price

    min_notional = float(market.get("min_notional", 0.0) or 0.0)
    # Equity needed for the risk budget to reach the minimum order size.
    min_equity = 0.0
    if entry > 0 and denom > 0 and risk_per_trade_pct > 0:
        min_equity = (min_notional * denom / entry) / (risk_per_trade_pct / 100.0)

    if qty <= 0:
        return SizingResult(0, 0, allowed_risk, True, "size rounded to zero",
                            min_equity_for_cost=min_equity)

    notional = qty * entry
    if notional < min_notional:
        return SizingResult(
            0, notional, allowed_risk, True,
            f"below min_notional (${notional:.2f} < ${min_notional:.2f}; "
            f"needs ~${min_equity:,.0f} equity)",
            min_equity_for_cost=min_equity,
        )

    risk_amount = qty * denom
    if risk_amount > allowed_risk * 1.5:
        return SizingResult(
            0, notional, risk_amount, True,
            f"risk {risk_amount:.4f} exceeds budget {allowed_risk:.4f}",
            min_equity_for_cost=min_equity,
        )

    # Cost gate: fees must not eat the payoff we are actually trading for.
    estimated_cost = notional * cost_bps / 10_000.0
    gross_reward = qty * reward_distance
    if gross_reward > 0 and estimated_cost > gross_reward * max_cost_ratio_of_reward:
        return SizingResult(
            0, notional, risk_amount, True,
            f"costs {estimated_cost:.4f} are {estimated_cost / gross_reward:.0%} of the "
            f"reward {gross_reward:.4f}",
            estimated_cost=estimated_cost, min_equity_for_cost=min_equity,
        )

    return SizingResult(qty, notional, risk_amount, False, "ok", estimated_cost=estimated_cost,
                        min_equity_for_cost=min_equity)