"""Walk-forward validation.

Each fold: tune on the training window, freeze the parameter, then evaluate the
untouched test window. Only test-window results are aggregated, so the report
never flatters itself with in-sample edges.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from src.backtest.event_engine import BacktestEngine, BacktestResult
from src.strategies.base import Strategy


@dataclass
class FoldResult:
    fold: int
    train_start: pd.Timestamp
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    best_param: tuple
    train_expectancy: float
    test_expectancy: float
    test_net_pnl: float
    test_trades: int


@dataclass
class WalkForwardResult:
    folds: list[FoldResult] = field(default_factory=list)
    out_of_sample_trades: int = 0
    out_of_sample_net_pnl: float = 0.0
    out_of_sample_expectancy: float = 0.0
    out_of_sample_win_rate: float = 0.0
    metrice_combined: dict = field(default_factory=dict)


def split_indices(n: int, folds: int, train_ratio: float = 0.6):
    """Chronological train/test splits."""
    block = n // folds
    for k in range(folds):
        start = k * block
        end = n if k == folds - 1 else (k + 1) * block
        if end - start < 200:
            continue
        cut = start + int((end - start) * train_ratio)
        yield k, start, cut, cut, end


def walk_forward(
    features: pd.DataFrame,
    strategy_factory,
    param_grid: list[tuple],
    market: dict,
    execution: dict,
    risk: dict,
    starting_equity: float = 100.0,
    folds: int = 3,
    train_ratio: float = 0.6,
    warmup_bars: int = 260,
) -> tuple[WalkForwardResult, dict]:
    """``strategy_factory(params)`` returns a fresh Strategy list per config."""
    n = len(features)
    wf = WalkForwardResult()
    fold_rows: list[FoldResult] = []
    all_test_trades = []

    for k, s_train, e_train, s_test, e_test in split_indices(n, folds, train_ratio):
        best_param, best_exp = None, -1e18
        # --- tune on the TRAIN window only ---
        for params in param_grid:
            strategies = strategy_factory(params)
            engine = BacktestEngine(
                features=features.iloc[s_train:e_test],
                strategies=strategies,
                market=market, execution=execution, risk=risk,
                starting_equity=starting_equity,
                warmup_bars=warmup_bars if s_train == 0 else 0,
            )
            res = engine.run()
            if res.trades:
                exp = res.metrics.expectancy
                # Optimise net expectancy, never win rate.
                if exp > best_exp:
                    best_param, best_exp = params, exp

        # --- frozen evaluation on the TEST window ---
        strategies = strategy_factory(best_param)
        engine = BacktestEngine(
            features=features.iloc[s_test:e_test],
            strategies=strategies, market=market, execution=execution, risk=risk,
            starting_equity=starting_equity, warmup_bars=0,
        )
        res = engine.run()
        all_test_trades.extend(res.trades)
        fold_rows.append(FoldResult(
            fold=k,
            train_start=features.index[s_train], train_end=features.index[e_train - 1],
            test_start=features.index[s_test], test_end=features.index[e_test - 1],
            best_param=best_param, train_expectancy=round(best_exp, 6),
            test_expectancy=round(res.metrics.expectancy, 6),
            test_net_pnl=round(res.metrics.total_net_pnl, 4),
            test_trades=res.n_trades if hasattr(res, "n_trades") else len(res.trades),
        ))

    wf.folds = fold_rows
    if all_test_trades:
        wf.out_of_sample_trades = len(all_test_trades)
        wf.out_of_sample_net_pnl = sum(t.net_pnl for t in all_test_trades)
        wf.out_of_sample_expectancy = wf.out_of_sample_net_pnl / len(all_test_trades)
        wins = [t for t in all_test_trades if t.net_pnl > 0]
        wf.out_of_sample_win_rate = len(wins) / len(all_test_trades)
    return wf, {"n_folds": len(fold_rows)}