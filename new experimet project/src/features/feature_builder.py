"""Compose every feature module into the analysis frame."""

from __future__ import annotations

import pandas as pd

from src.features.candles import add_bar_anatomy
from src.features.indicators import add_indicators
from src.features.liquidity import add_liquidity
from src.features.market_structure import add_market_structure
from src.features.order_flow import add_order_flow
from src.features.patterns import add_patterns


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add the full feature set to a validated OHLCV frame.

    Order matters: ATR is required by later modules, so indicators come first.
    """
    out = add_indicators(df)
    out = add_bar_anatomy(out)
    out = add_patterns(out)
    out = add_market_structure(out)
    out = add_liquidity(out)
    out = add_order_flow(out)
    return out