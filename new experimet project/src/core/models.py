"""Typed data models shared across the platform."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class Side(str, Enum):
    LONG = "long"
    SHORT = "short"


class Regime(str, Enum):
    STRONG_TREND = "strong_trend"
    WEAK_TREND = "weak_trend"
    RANGE = "range"
    EXPANSION = "expansion"
    EXTREME_VOL = "extreme_vol"
    ILLIQUID = "illiquid"
    UNCLEAR = "unclear"


class ExitReason(str, Enum):
    STOP = "stop"
    TARGET = "target"
    TRAIL = "trail"
    TIME = "time"
    SIGNAL = "signal"
    INVALIDATED = "invalidated"
    EOD = "eod"
    EMERGENCY = "emergency"


@dataclass
class Bar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    bid: Optional[float] = None
    ask: Optional[float] = None

    @property
    def mid(self) -> float:
        if self.bid is not None and self.ask is not None:
            return (self.bid + self.ask) / 2.0
        return self.close


@dataclass
class Signal:
    """A strategy proposal. It still needs risk/execution approval."""

    timestamp: datetime
    symbol: str
    strategy: str
    side: Side
    entry_price: float          # reference price (close of the signal bar)
    stop_loss: float
    take_profit: float
    score: float = 1.0
    # Exit geometry. "r_multiple" uses take_profit as a price level;
    # "cents" converts an absolute dollar target into a price level AFTER
    # position sizing (the target must be per-unit to be orderable);
    # "bps" targets bps of notional, which scales with account size.
    target_mode: str = "r_multiple"
    target_cents: float | None = None
    target_bps: float | None = None
    partial_cents: float | None = None      # book this much, trail the rest
    partial_fraction: float = 0.5
    reason: str = ""
    regime: Optional[str] = None
    features: dict[str, Any] = field(default_factory=dict)

    @property
    def risk_per_unit(self) -> float:
        return abs(self.entry_price - self.stop_loss)

    @property
    def reward_per_unit(self) -> float:
        return abs(self.take_profit - self.entry_price)

    @property
    def reward_risk(self) -> float:
        r = self.risk_per_unit
        return self.reward_per_unit / r if r > 0 else 0.0


@dataclass
class Order:
    symbol: str
    side: Side
    quantity: float
    order_type: str = "market"
    price: Optional[float] = None
    timestamp: Optional[datetime] = None
    tag: str = ""


@dataclass
class Fill:
    timestamp: datetime
    price: float
    quantity: float
    fee: float
    slippage: float = 0.0


@dataclass
class Trade:
    symbol: str
    strategy: str
    side: Side
    entry_time: datetime
    entry_price: float
    quantity: float
    stop_loss: float
    take_profit: float
    initial_quantity: float = 0.0   # size at entry, before partial exits
    fees: float = 0.0
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None
    gross_pnl: float = 0.0
    net_pnl: float = 0.0
    partial_cents: Optional[float] = None
    partial_fraction: float = 0.5
    target_mode: str = "r_multiple"
    bars_held: int = 0
    max_favorable: float = 0.0
    max_adverse: float = 0.0
    mfe_r: float = 0.0            # max favourable excursion in R multiples
    initial_stop: float = 0.0
    regime: Optional[str] = None

    @property
    def is_open(self) -> bool:
        return self.exit_time is None

    @property
    def direction(self) -> int:
        return 1 if self.side == Side.LONG else -1


@dataclass
class Position:
    """An open position with dynamic stop/target state."""

    trade: Trade
    trail_active: bool = False
    best_price: float = 0.0
    initial_stop: float = 0.0
    breakeven_moved: bool = False
    partial_done: bool = False
    partial_price: float = 0.0      # price level that triggers the partial
    realized_partial: float = 0.0   # pnl (net of fees) already banked

    def __post_init__(self) -> None:
        if self.best_price == 0.0:
            self.best_price = self.trade.entry_price
        if self.initial_stop == 0.0:
            self.initial_stop = self.trade.stop_loss
