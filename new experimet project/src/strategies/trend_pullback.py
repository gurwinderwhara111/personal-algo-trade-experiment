"""Strategy A — trend pullback.

Join an existing move after a controlled pullback instead of chasing a bar that
has already extended.
"""

from __future__ import annotations

import pandas as pd

from src.core.models import Signal, Side
from src.intelligence.regime_detector import RegimeThresholds  # noqa: F401  (shared types)
from src.intelligence.signal_scorer import ScoreContext, score_setup
from src.strategies.base import Strategy, regime_gate
from src.core.models import Regime


class TrendPullbackStrategy(Strategy):
    name = "trend_pullback"
    allowed_regimes = regime_gate(Regime.STRONG_TREND, Regime.WEAK_TREND)

    def __init__(
        self,
        stop_atr_buffer: float = 0.35,
        reward_risk: float = 2.0,
        max_pullback_atr: float = 1.2,
    ) -> None:
        self.stop_atr_buffer = stop_atr_buffer
        self.reward_risk = reward_risk
        self.max_pullback_atr = max_pullback_atr

    def generate(self, symbol, features: pd.DataFrame, i: int, min_rr: float) -> Signal | None:
        row = self._row(features, i)
        if not self.regime_ok(features, i):
            return None
        if row.get("market_open", 1) != 1:
            return None

        ts = features.index[i]
        entry_zone_max = features["ema20"].iat[i]
        atr = row["atr14"]
        close = row["close"]
        # Tight invalidation: the extreme of the *pullback* itself, not the
        # entire prior swing (which would be an absurd stop for a scalper).
        lookback = slice(max(0, i - 5), i + 1)
        recent_low = float(features["low"].iloc[lookback].min())
        recent_high = float(features["high"].iloc[lookback].max())
        prior_high = features["high"].iat[i - 1]
        prior_low = features["low"].iat[i - 1]
        last_sl = row.get("last_swing_low")
        last_sh = row.get("last_swing_high")
        prior_row = features.iloc[i - 1]

        # ---------------- LONG ----------------
        long_ok = (
            close > row["ema200"] and row["ema200_slope"] > 0
            and row["ema50_slope"] > 0 and row.get("ema9", close) > entry_zone_max
            and row.get("structure", 0) >= 0
            and (row.get("higher_low", 0) or row.get("higher_high", 0) or row.get("bos_bull", 0))
            and close < entry_zone_max + self.max_pullback_atr * atr
            and close > (last_sl if pd.notna(last_sl) else prior_low)
            and (row.get("rvol", 0.0) or 0.0) > 0.6
            and (row.get("hammer", 0) or row.get("engulf_bull", 0) or row.get("rejection_low", 0)
                 or row.get("pin_bull", 0) or close > prior_high)
        )
        if long_ok:
            struct_stop = min(recent_low, prior_row["low"])
            stop = struct_stop - self.stop_atr_buffer * atr
            risk = close - stop
            if risk <= 0:
                return None
            target = close + self.reward_risk * risk
            score, parts = score_setup(ScoreContext(row=row, side=1))
            return self._build_signal(
                symbol, row, self.name, Side.LONG, ts, close, stop, target, score,
                "trend pullback long: ema-slope up + HH structure + pullback hold", min_rr,
            )

        # ---------------- SHORT ----------------
        short_ok = (
            close < row["ema200"] and row["ema200_slope"] < 0
            and row["ema50_slope"] < 0 and row.get("ema9", close) < entry_zone_max
            and row.get("structure", 0) <= 0
            and (row.get("lower_high", 0) or row.get("lower_low", 0) or row.get("bos_bear", 0))
            and close > entry_zone_max - self.max_pullback_atr * atr
            and close < (last_sh if pd.notna(last_sh) else prior_high)
            and (row.get("rvol", 0.0) or 0.0) > 0.6
            and (row.get("shooting_star", 0) or row.get("engulf_bear", 0) or row.get("rejection_high", 0)
                 or row.get("pin_bear", 0) or close < prior_low)
        )
        if short_ok:
            struct_stop = max(recent_high, prior_row["high"])
            stop = struct_stop + self.stop_atr_buffer * atr
            risk = stop - close
            if risk <= 0:
                return None
            target = close - self.reward_risk * risk
            score, _ = score_setup(ScoreContext(row=row, side=-1))
            return self._build_signal(
                symbol, row, self.name, Side.SHORT, ts, close, stop, target, score,
                "trend pullback short: ema-slope down + LH structure + pullback fail", min_rr,
            )
        return None