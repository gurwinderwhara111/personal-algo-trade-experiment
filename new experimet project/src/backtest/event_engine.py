"""Event-driven backtest engine.

Order of operations per bar (all decisions use only data up to that bar):

1. Fill any pending signal at this bar's OPEN (signal was made on the prior
   close, so no look-ahead).
2. If a position is open, check stop/target on the closed bar with the
   conservative stop-first conflict rule.
3. Tighten the stop via the trailing state machine (never widen).
4. Mark equity and update daily controls.
5. If flat, let the strategy engines propose; the risk manager approves or
   vetoes. Approved signals become pending for the next bar.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from src.backtest.accounting import gross_pnl
from src.backtest.performance import Metrics, compute_metrics
from src.core.logger import get_logger
from src.core.models import ExitReason, Position, Regime, Signal, Side, Trade
from src.execution.cost_model import CostModel
from src.execution.fill_simulator import check_exit
from src.intelligence.regime_detector import RegimeThresholds
from src.intelligence.session_detector import add_session
from src.risk.risk_manager import RiskManager
from src.risk.portfolio_limits import PortfolioLimits
from src.risk.stop_manager import StopManager
from src.strategies.base import Strategy

logger = get_logger("backtest.engine")


@dataclass
class BacktestResult:
    trades: list[Trade] = field(default_factory=list)
    metrics: Metrics = field(default_factory=Metrics)
    equity_curve: list[tuple] = field(default_factory=list)
    signals: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    regime_counts: dict = field(default_factory=dict)
    n_bars: int = 0
    notes: list[str] = field(default_factory=list)


class BacktestEngine:
    def __init__(
        self,
        features: pd.DataFrame,
        strategies: list[Strategy],
        market: dict,
        execution: dict,
        risk: dict,
        starting_equity: float = 100.0,
        warmup_bars: int = 260,
        cost_multiplier: float = 1.0,
        max_trades_per_day: int | None = None,
        latency_bars: int = 1,
        assume_stop_first: bool = True,
        strategy_filter: set[str] | None = None,
    ) -> None:
        self.f = features
        self.market = market
        self.execution_cfg = dict(execution)
        self.risk_cfg = dict(risk)
        self.latency_bars = max(1, int(latency_bars))
        self.assume_stop_first = assume_stop_first
        self.strategies = list(strategies)
        if strategy_filter:
            self.strategies = [s for s in self.strategies if s.name in strategy_filter]

        risk_cfg = risk.get("risk", risk)
        self.limits = PortfolioLimits(
            daily_loss_pct=float(risk_cfg["daily_loss_limit_pct"]),
            max_consecutive_losses=int(risk_cfg["max_consecutive_losses"]),
            max_trades_per_day=int(max_trades_per_day or risk_cfg["max_trades_per_day"]),
            max_concurrent_per_symbol=int(risk_cfg["max_concurrent_positions_per_symbol"]),
            max_allocation_pct=float(risk_cfg["max_allocation_pct"]),
            allow_martingale=bool(risk_cfg.get("allow_martingale", False)),
        )
        cost = CostModel(
            maker_fee_bps=float(execution["maker_fee_bps"]) * cost_multiplier,
            taker_fee_bps=float(execution["taker_fee_bps"]) * cost_multiplier,
            slippage_bps=float(execution["slippage_bps"]) * cost_multiplier,
            spread_bps=float(execution["spread_bps"]) * cost_multiplier,
        )
        self.costs = cost
        self.min_net_rr = float(risk_cfg.get("min_net_reward_risk", 1.2))
        self.min_score = float(risk_cfg.get("min_signal_score", 0.0))
        from src.intelligence.news_filter import NewsFilter

        self.risk_manager = RiskManager(
            market=market,
            execution=execution,
            limits=self.limits,
            news=NewsFilter(execution.get("news_calendar")),
            min_net_reward_risk=self.min_net_rr,
            min_expected_net_profit=float(risk_cfg.get("min_expected_net_profit", 0.0)),
            min_signal_score=self.min_score,
            risk_cfg=risk_cfg,
            require_profit_after_costs=bool(risk_cfg.get("require_profit_after_costs", True)),
            min_net_cents_after_costs=float(risk_cfg.get("min_net_cents_after_costs", 2.0)),
            max_breakeven_wr=float(risk_cfg.get("max_breakeven_wr", 0.62)),
        )
        self.stops = StopManager()
        from src.risk.target_manager import TargetManager
        self.targets = TargetManager(
            mode=getattr(strategies[0], "target_mode", "r_multiple") if strategies else "r_multiple",
            cost_buffer_atr=0.25,
        )
        self.target_mode = getattr(strategies[0], "target_mode", "r_multiple") if strategies else "r_multiple"
        self.starting_equity = float(starting_equity)
        self.warmup = int(warmup_bars)

    # ------------------------------------------------------------------ #
    def _spread_bps(self, row: pd.Series) -> float:
        bid, ask = row.get("bid"), row.get("ask")
        if pd.notna(bid) and pd.notna(ask) and bid > 0:
            mid = (bid + ask) / 2.0
            return float((ask - bid) / mid * 10_000.0)
        return float(self.costs.spread_bps)

    def _liquidity(self, row: pd.Series) -> float:
        vol, price = row.get("volume", 0.0), row.get("close", 0.0)
        try:
            return float(vol) * float(price)
        except (TypeError, ValueError):
            return 0.0

    def _evaluate_strategies(self, symbol: str, i: int) -> Signal | None:
        """Engines are evaluated in order; the first valid signal owns the bar."""
        for strategy in self.strategies:
            try:
                sig = strategy.generate(symbol, self.f, i, self.min_net_rr)
            except Exception as exc:  # noqa: BLE001
                logger.debug("strategy %s error: %s", strategy.name, exc)
                continue
            if sig is not None:
                return sig
        return None

    # ------------------------------------------------------------------ #
    def run(self) -> BacktestResult:
        from src.backtest.portfolio import Portfolio

        result = BacktestResult()
        symbol = self.market["symbol"]
        n = len(self.f)
        result.n_bars = n
        portfolio = Portfolio(starting_equity=self.starting_equity)
        pending: Signal | None = None
        pending_sizing = None
        pending_age = 0

        if "regime" not in self.f.columns:
            raise ValueError("features must contain a 'regime' column")
        if "session" not in self.f.columns:
            self.f = add_session(self.f, self.market.get("session_calendar", "crypto_24_7"))

        sessions = self.f["session"] if "session" in self.f.columns else None

        for i in range(n):
            ts = self.f.index[i]
            row = self.f.iloc[i]
            equity = portfolio.equity({symbol: row["close"]})
            self.limits.roll_day_if_needed(ts, equity)
            self.limits.tick()

            # ---- 1. fill pending signal at the OPEN of this bar ---------- #
            if pending is not None:
                pending_age += 1
                if pending_age >= self.latency_bars:
                    fill_price = float(row["open"])
                    side = 1 if pending.side == Side.LONG else -1
                    fill = fill_price * (1.0 + side * self.costs.slippage_bps / 10_000.0)
                    fee = self.costs.cost_of_fill(fill, pending_sizing.quantity)
                    trade = Trade(
                        symbol=symbol,
                        strategy=pending.strategy,
                        side=pending.side,
                        entry_time=ts,
                        entry_price=fill,
                        quantity=pending_sizing.quantity,
                        initial_quantity=pending_sizing.quantity,
                        stop_loss=pending.stop_loss,
                        take_profit=pending.take_profit,
                        fees=fee,
                        regime=row.get("regime"),
                        initial_stop=pending.stop_loss,
                        target_mode=pending.target_mode,
                        partial_cents=pending.partial_cents,
                        partial_fraction=pending.partial_fraction,
                    )
                    portfolio.open_position(Position(trade=trade), fee)
                    self.limits.register_entry()
                    pending, pending_sizing, pending_age = None, None, 0
                else:
                    pending = None  # stale, drop
                    pending_age = 0

            # ---- 2. exit check ------------------------------------------- #
            pos = portfolio.positions.get(symbol)
            if pos is not None:
                pos.trade.bars_held += 1
                self.targets.attach_partial_level(pos)

                # 2a. PARTIAL PROFIT: book the slice, then cover costs and run.
                if self.targets.should_take_partial(pos, row):
                    partial_price = pos.partial_price
                    fraction = pos.trade.partial_fraction or 0.5
                    portfolio.close_position(
                        symbol, partial_price, ts, ExitReason.TARGET,
                        self.costs.cost_of_fill(partial_price,
                                                pos.trade.quantity * fraction),
                        fraction=fraction,
                    )
                    pos.partial_done = True
                    # Move the stop to cover round-trip costs on what remains.
                    self.stops._move_to_cost_cover(pos, row)
                    pos = portfolio.positions.get(symbol)
                    if pos is None:
                        pos = None

                event = check_exit(pos, row, self.assume_stop_first) if pos is not None else None
                reason = event.reason if event is not None else None
                if event is not None and reason is not None and reason.value == "stop":
                    # Was this the initial protection, or a moved stop?
                    if pos.breakeven_moved or pos.trail_active:
                        reason = ExitReason.TRAIL
                if reason == ExitReason.TIME:
                    self.stops._extend_extremes(pos, row)
                    trade = portfolio.close_position(
                        symbol, float(row["close"]), ts, ExitReason.TIME, 0.0
                    )
                    self.limits.register_exit(
                        trade.net_pnl, portfolio.equity({symbol: row["close"]})
                    )
                    pos = None
                elif reason is not None:
                    self.stops._extend_extremes(pos, row)
                    trade = portfolio.close_position(
                        symbol, event.price, ts, reason,
                        self.costs.cost_of_fill(event.price, pos.trade.quantity),
                    )
                    self.limits.register_exit(
                        trade.net_pnl, portfolio.equity({symbol: row["close"]})
                    )
                    pos = None
                elif pos is not None:
                    # ---- 3. trailing stop ----------------------------------- #
                    self.stops.update(pos, row)

            # ---- 4. equity / daily controls ------------------------------- #
            equity = portfolio.equity({symbol: row["close"]})
            portfolio.record_equity(ts, {symbol: row["close"]})

            # ---- 5. signal generation when flat --------------------------- #
            flat = symbol not in portfolio.positions
            if i >= self.warmup and flat:
                # Evaluate the setup on the bar that just closed (bar i).
                signal = self._evaluate_strategies(symbol, i)
                if signal is not None:
                    spread = self._spread_bps(row)
                    verdict = self.risk_manager.evaluate(
                        signal=signal,
                        equity=equity,
                        ts=ts,
                        spread_bps=spread,
                        liquidity_notional=self._liquidity(row),
                        open_position_count=0,
                    )
                    record = {
                        "time": str(ts), "strategy": signal.strategy,
                        "side": signal.side.value, "score": signal.score,
                        "regime": row.get("regime"), "reason": signal.reason,
                    }
                    if verdict.approved and verdict.sizing:
                        pending, pending_sizing, pending_age = signal, verdict.sizing, 0
                        record["status"] = "approved"
                    else:
                        record["status"] = f"rejected: {verdict.reason}"
                        result.rejected.append(record)
                    result.signals.append(record)

        result.trades = portfolio.trades
        result.equity_curve = portfolio.equity_curve
        result.metrics = compute_metrics(
            portfolio.trades, portfolio.equity_curve, self.starting_equity,
            interval=self.market.get("base_timeframe", "1m"),
            sessions=sessions,
        )
        result.regime_counts = self.f["regime"].value_counts().to_dict()
        return result