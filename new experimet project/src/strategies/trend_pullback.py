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

    @staticmethod
    def _htf(row: pd.Series) -> dict:
        """Higher-timeframe context with graceful fallback to the 1m frame."""
        def pick(primary, fallback):
            value = row.get(primary)
            if value is not None and pd.notna(value):
                return value
            fallback_value = row.get(fallback)
            return fallback_value if fallback_value is not None and pd.notna(fallback_value) else None

        return {
            "ema200": pick("htf15m_ema200", "ema200"),
            "ema50_slope": pick("htf15m_ema50_slope", "ema50_slope"),
            "adx14": pick("htf15m_adx14", "adx14"),
            "ema20_5": pick("htf5m_ema20", None),
            "ema50_5": pick("htf5m_ema50", None),
            "structure": pick("htf15m_structure", None),
            "bias": pick("htf15m_bias", None),
        }

    def __init__(
        self,
        stop_atr_buffer: float = 0.35,
        reward_risk: float = 2.0,
        max_pullback_atr: float = 1.2,
        pullback_zone_atr: float | None = 0.35,
    ) -> None:
        self.stop_atr_buffer = stop_atr_buffer
        self.reward_risk = reward_risk
        self.max_pullback_atr = max_pullback_atr
        # Require price to actually retrace INTO the EMA20 zone rather than
        # merely sit somewhere below it. Buying after an extended spike is how
        # a "pullback" setup ends up entering at a local high.
        self.pullback_zone_atr = pullback_zone_atr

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

        # PRD timeframe split: 15m sets the regime/direction, 5m the setup.
        htf = self._htf(row)

        # ---------------- LONG ----------------
        long_ok = (
            htf["ema200"] is not None and close > htf["ema200"]
            and (htf["ema50_slope"] is not None and htf["ema50_slope"] > 0)
            and (htf["adx14"] is None or htf["adx14"] >= 18.0)
            and (htf["ema20_5"] is None or htf["ema20_5"] > htf["ema50_5"])
            and row.get("ema9", close) > entry_zone_max
            and row.get("structure", 0) >= 0
            and (row.get("higher_low", 0) or row.get("higher_high", 0) or row.get("bos_bull", 0))
            and close < entry_zone_max + self.max_pullback_atr * atr
            and (self.pullback_zone_atr is None
                 or abs(close - entry_zone_max) <= self.pullback_zone_atr * atr)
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

        return None