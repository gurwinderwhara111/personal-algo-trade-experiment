"""Strategy B — VWAP / range mean reversion.

Only fires when the market is actually ranging. Never averages down.
"""

from __future__ import annotations

import pandas as pd

from src.core.models import Regime, Signal, Side
from src.intelligence.signal_scorer import ScoreContext, score_setup
from src.strategies.base import Strategy, regime_gate


class VWAPReversionStrategy(Strategy):
    name = "vwap_reversion"
    allowed_regimes = regime_gate(Regime.RANGE)

    def __init__(self, stop_atr_buffer: float = 0.3, rsi_buy: float = 40.0,
                 rsi_sell: float = 60.0, use_vwap_anchor: str = "vwap_d") -> None:
        self.stop_atr_buffer = stop_atr_buffer
        self.rsi_buy = rsi_buy
        self.rsi_sell = rsi_sell
        self.vwap_col = use_vwap_anchor

    def generate(self, symbol, features: pd.DataFrame, i: int, min_rr: float) -> Signal | None:
        row = self._row(features, i)
        if not self.regime_ok(features, i):
            return None
        if row.get("market_open", 1) != 1:
            return None

        ts = features.index[i]
        close = row["close"]
        atr = row["atr14"]
        vwap = row.get(self.vwap_col)
        rsi = row["rsi14"]
        adx = row["adx14"]

        if pd.isna(vwap) or pd.isna(rsi) or adx is None or pd.isna(adx):
            return None
        # Never buy oversold in a strong sell-off.
        if adx > 20.0:
            return None

        in_lower_band = close <= row["bb_lower"] + 0.15 * atr
        reclaim = close > row["open"]
        near_support = row.get("distance_to_support_atr", 99) < 2.0
        room_up = (vwap - close) / (atr + 1e-12)

        if in_lower_band and reclaim and near_support and room_up > 0.3 and rsi < self.rsi_buy:
            has_rej = any(row.get(k, 0) for k in ("hammer", "pin_bull", "rejection_low", "engulf_bull"))
            stop = row["low"] - self.stop_atr_buffer * atr
            risk = close - stop
            if risk <= 0:
                return None
            target = vwap
            score, _ = score_setup(ScoreContext(row=row, side=1))
            return self._build_signal(
                symbol, row, self.name, Side.LONG, ts, close, stop, target, score,
                "range reversion long: lower band + support + reclaim toward VWAP", min_rr,
            )

        in_upper_band = close >= row["bb_upper"] - 0.15 * atr
        reject_down = close < row["open"]
        near_res = row.get("distance_to_resistance_atr", 99) < 2.0
        room_dn = (close - vwap) / (atr + 1e-12)

        if in_upper_band and reject_down and near_res and room_dn > 0.3 and rsi > self.rsi_sell:
            has_rej = any(row.get(k, 0) for k in ("shooting_star", "pin_bear", "rejection_high", "engulf_bear"))
            stop = row["high"] + self.stop_atr_buffer * atr
            risk = stop - close
            if risk <= 0:
                return None
            target = vwap
            score, _ = score_setup(ScoreContext(row=row, side=-1))
            return self._build_signal(
                symbol, row, self.name, Side.SHORT, ts, close, stop, target, score,
                "range reversion short: upper band + resistance + reject toward VWAP", min_rr,
            )
        return None