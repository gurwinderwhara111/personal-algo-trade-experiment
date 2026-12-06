"""Order management: builds orders and fills them into trades."""

from __future__ import annotations

from src.core.models import Order, Position, Signal, Trade
from src.execution.cost_model import CostModel
from src.execution.fill_simulator import fill_price
from src.execution.exchange_filters import validate_order


class OrderManager:
    def __init__(self, cost_model: CostModel, market: dict) -> None:
        self.costs = cost_model
        self.market = market

    def market_order(self, signal: Signal, quantity: float, ts) -> Order:
        return Order(
            symbol=signal.symbol,
            side=signal.side,
            quantity=quantity,
            order_type="market",
            price=signal.entry_price,
            timestamp=ts,
            tag=signal.strategy,
        )

    def execute_market(
        self, order: Order, market_price: float, ts
    ) -> tuple[Trade, float] | tuple[None, None]:
        side = 1 if order.side.value == "long" else -1
        ok, reason = validate_order(order, self.market, market_price)
        if not ok:
            return None, None
        fill = fill_price(market_price, side, self.costs.slippage_bps)
        side_direction = order.side
        trade = Trade(
            symbol=order.symbol,
            strategy=order.tag or "manual",
            side=side_direction,
            entry_time=ts,
            entry_price=fill,
            quantity=order.quantity,
            stop_loss=0.0,
            take_profit=0.0,
            fees=self.costs.cost_of_fill(fill, order.quantity),
        )
        return trade, fill