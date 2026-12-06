"""The risk manager. A strategy proposes; this decides, and it can veto.

An indicator or strategy engine can never bypass these controls.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.core.models import Signal
from src.intelligence.news_filter import NewsFilter
from src.risk.portfolio_limits import PortfolioLimits
from src.risk.position_sizer import SizingResult, size_position


@dataclass
class RiskVerdict:
    approved: bool
    reason: str
    sizing: SizingResult | None = None
    net_reward_risk: float = 0.0
    checks: dict | None = None


class RiskManager:
    def __init__(
        self,
        market: dict,
        execution: dict,
        limits: PortfolioLimits,
        news: NewsFilter | None = None,
        min_net_reward_risk: float = 1.2,
        min_expected_net_profit: float = 0.0,
        min_signal_score: float = 0.0,
        risk_cfg: dict | None = None,
        max_breakeven_wr: float = 0.62,
    ) -> None:
        self.market = market
        self.execution = execution
        self.limits = limits
        self.news = news
        self.min_net_reward_risk = min_net_reward_risk
        self.min_expected_net_profit = min_expected_net_profit
        self.min_signal_score = min_signal_score
        self.max_breakeven_wr = max_breakeven_wr
        cfg = risk_cfg or {}
        self.risk_per_trade_pct = float(cfg.get("risk_per_trade_pct", 0.25))

    def _round_trip_cost_bps(self) -> float:
        return float(
            self.execution.get("taker_fee_bps", 10.0) * 2.0
            + self.execution.get("spread_bps", 2.0)
            + self.execution.get("slippage_bps", 1.0)
        )

    def evaluate(
        self,
        signal: Signal,
        equity: float,
        ts: pd.Timestamp,
        spread_bps: float,
        liquidity_notional: float,
        open_position_count: int,
    ) -> RiskVerdict:
        checks: dict[str, object] = {}

        # 1. event window
        if self.news and self.news.blocked(ts, signal.symbol):
            return RiskVerdict(False, "economic event blackout", checks=checks)
        checks["news_ok"] = True

        # 2. spread
        max_spread = float(self.execution.get("max_spread_bps", 15.0))
        if spread_bps > max_spread:
            return RiskVerdict(False, f"spread {spread_bps:.2f}bps > {max_spread:.2f}bps",
                               checks=checks)
        checks["spread_ok"] = True

        # 3. liquidity
        min_liq = float(self.execution.get("min_liquidity_notional", 0.0))
        if liquidity_notional < min_liq:
            return RiskVerdict(False, f"thin liquidity {liquidity_notional:.0f} < {min_liq:.0f}",
                               checks=checks)
        checks["liquidity_ok"] = True

        # 4. signal quality
        if signal.score < self.min_signal_score:
            return RiskVerdict(False, f"score {signal.score:.2f} below minimum",
                               checks=checks)

        # 5. net expectancy after costs
        cost_bps = self._round_trip_cost_bps()
        net_rr = self._net_reward_risk(signal, cost_bps)
        checks["net_reward_risk"] = round(net_rr, 3)
        if net_rr < self.min_net_reward_risk:
            return RiskVerdict(False, f"net R:R {net_rr:.2f} < {self.min_net_reward_risk:.2f}",
                               net_reward_risk=net_rr, checks=checks)

        # 6. sizing (cost-aware). A trade that cannot be sized safely is skipped.
        sizing = size_position(
            signal=signal,
            equity=equity,
            risk_per_trade_pct=self.risk_per_trade_pct,
            market=self.market,
            cost_bps=cost_bps,
        )
        checks["sizing"] = sizing.reason
        if sizing.skipped:
            return RiskVerdict(False, f"skip: {sizing.reason}", sizing=sizing,
                               net_reward_risk=net_rr, checks=checks)

        # 7. portfolio / daily limits
        allowed, reason = self.limits.can_open(
            symbol=signal.symbol,
            open_positions=open_position_count,
            equity=equity,
            notional=sizing.notional,
        )
        if not allowed:
            return RiskVerdict(False, reason, sizing=sizing,
                               net_reward_risk=net_rr, checks=checks)
        checks["portfolio_ok"] = True

        # 8. breakeven win-rate check (net of round-trip costs).
        #    p* = (risk + cost) / (risk + reward). Reject setups that need an
        #    implausibly high win rate to merely break even.
        cost_per_unit = signal.entry_price * cost_bps / 10_000.0
        denom = signal.risk_per_unit + signal.reward_per_unit
        breakeven_wr = (signal.risk_per_unit + cost_per_unit) / denom if denom > 0 else 1.0
        checks["breakeven_win_rate"] = round(breakeven_wr, 4)
        if breakeven_wr > float(self.max_breakeven_wr):
            return RiskVerdict(
                False, f"breakeven win-rate {breakeven_wr:.1%} > {self.max_breakeven_wr:.1%}",
                sizing=sizing, net_reward_risk=net_rr, checks=checks,
            )

        return RiskVerdict(True, "approved", sizing=sizing,
                           net_reward_risk=net_rr, checks=checks)

    def _net_reward_risk(self, signal: Signal, cost_bps: float) -> float:
        risk = signal.risk_per_unit
        reward = signal.reward_per_unit
        cost_per_unit = signal.entry_price * cost_bps / 10_000.0
        denom = risk + cost_per_unit
        if denom <= 0:
            return 0.0
        return reward / denom