"""Daily portfolio controls.

The trade counter is a research cap, not a quota. If the market offers fewer
valid setups the system simply trades fewer times.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd


class PortfolioLimits:
    def __init__(self, daily_loss_pct: float, max_consecutive_losses: int,
                 max_trades_per_day: int, max_concurrent_per_symbol: int,
                 max_allocation_pct: float, allow_martingale: bool,
                 loss_streak_cooldown_bars: int = 240) -> None:
        self.daily_loss_pct = daily_loss_pct
        self.max_consecutive_losses = max_consecutive_losses
        self.max_trades_per_day = max_trades_per_day
        self.max_concurrent_per_symbol = max_concurrent_per_symbol
        self.max_allocation_pct = max_allocation_pct
        self.allow_martingale = allow_martingale
        # After hitting the streak limit we PAUSE (cooldown) then resume.
        # Without this, a barred system can never prove itself again.
        self.loss_streak_cooldown_bars = int(loss_streak_cooldown_bars)

        self.day: pd.Timestamp | None = None
        self.start_of_day_equity = 0.0
        self.trades_today = 0
        self.daily_pnl = 0.0
        self.loss_streak = 0
        self.daily_loss_hit = False
        self.bars_since_exit = 0
        self.pause_until_bar = 0
        self.bar_index = 0

    def roll_day_if_needed(self, ts: pd.Timestamp, equity: float) -> None:
        day = pd.Timestamp(ts).normalize()
        if self.day is None or day != self.day:
            self.day = day
            self.start_of_day_equity = equity
            self.trades_today = 0
            self.daily_pnl = 0.0
            self.daily_loss_hit = False

    def can_open(self, symbol: str, open_positions: int, equity: float,
                 notional: float) -> tuple[bool, str]:
        if self.daily_loss_hit:
            return False, "daily loss limit hit"
        if self.trades_today >= self.max_trades_per_day:
            return False, f"daily trade cap ({self.max_trades_per_day}) reached"
        if open_positions >= self.max_concurrent_per_symbol:
            return False, f"already holding {self.max_concurrent_per_symbol} position(s)"
        if equity > 0 and (notional / equity) * 100.0 > self.max_allocation_pct:
            return False, "max allocation exceeded"
        if self.loss_streak >= self.max_consecutive_losses:
            if self.bar_index < self.pause_until_bar:
                return False, f"paused after {self.max_consecutive_losses} consecutive losses"
            # Cooldown expired: resume with a clean slate (reviewed, not martingaled).
            self.loss_streak = 0
        return True, "ok"

    def register_entry(self) -> None:
        self.trades_today += 1

    def tick(self) -> None:
        self.bar_index += 1
        self.bars_since_exit += 1

    def register_exit(self, net_pnl: float, equity: float) -> None:
        self.daily_pnl += net_pnl
        self.bars_since_exit = 0
        if net_pnl < 0:
            self.loss_streak += 1
            if self.loss_streak >= self.max_consecutive_losses:
                self.pause_until_bar = self.bar_index + self.loss_streak_cooldown_bars
        else:
            self.loss_streak = 0
        if self.start_of_day_equity > 0:
            dd = (equity - self.start_of_day_equity) / self.start_of_day_equity
            if dd <= -self.daily_loss_pct / 100.0:
                self.daily_loss_hit = True