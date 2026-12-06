# BTCUSDT Scalper — research platform

Single-market · spot · **long only** · event-driven · **historical backtest first**.

Starting simulated capital: **$100**. Aspirational daily target: **$10** (an
aspiration, not a requirement). Initial risk per trade: **0.25%**.

> **Honest positioning.** This is a research and engineering platform for
> testing whether repeatable net edges exist on BTCUSDT. It reports the truth,
> including when the truth is "no edge after costs". If the backtest loses
> after fees, the verdict is *do not deploy*, and the system says so.

---

## The one thing that dominates everything

On a $100 account with €0.25% risk per trade, **transaction costs decide the
outcome**. Binance spot regular-user fees are 10 bps per side; a round trip
therefore costs ~26 bps including spread and slippage. A 0.25% risk budget on a
$100 account is $0.25 — so fees can be 100%+ of the amount you are risking.

That is why this platform gates trades on **cost as a fraction of the reward**,
and reports the equity required for a setup to become executable. See
`reports/research_report.txt` after a run.

---

## Quick start

```bash
pip install -r requirements.txt

# Full backtest (synthetic data if the network is unavailable)
python main.py --bars 9000

# The staged research programme: per-strategy, cost stress, frequency, benchmark
python main.py --bars 9000 --research --sweep

# Walk-forward validation (out-of-sample only)
python main.py --bars 12000 --walk-forward --folds 3

# Real Binance data (public endpoints, no API key needed)
python main.py --force-download
```

Outputs land in `reports/`: `report.txt`, `metrics.json`, `trades.csv`,
`signals.csv`, `rejected_signals.csv`, `research_report.txt`, `dashboard.png`.

Run the tests:

```bash
python -m pytest tests/ -q
```

---

## Architecture

```
config/     global, btc, risk, execution (market configs for eurusd/gold are kept disabled)
src/
  core/      models (Bar/Signal/Trade/Position), logging, event bus, clock
  feeds/     Binance spot feed, deterministic synthetic feed (offline dev/testing)
  data/      downloader, validator, resampler, checksummed storage
  features/  indicators, bar anatomy, candle patterns, market structure
             (confirmed swings, BOS/CHoCH), liquidity sweeps/breakouts,
             order-flow proxies, higher-timeframe context
  intelligence/  regime classifier, session/news filters, confluence scorer,
                 regime -> strategy selector
  strategies/    trend_pullback, vwap_reversion, breakout_retest, liquidity_sweep
  risk/          position sizer, stop manager, target manager,
                 portfolio limits, vetoing risk manager
  execution/     bps cost model, conservative fill simulator, exchange filters
  backtest/      event engine, portfolio ledger, metrics, walk-forward
  research/      staged research programme, cost stress, sweep, capital analysis
  monitoring/    reports, trade journal, dashboard, alerts
pine/            Pine Script v6 companions (visualisation only)
```

## Decision order (per bar, all causal)

1. Fill pending signal at this bar's **open** (signals are made on the prior close).
2. Check stop/target with the **conservative stop-first** conflict rule and gap fills.
3. Tighten the trailing stop — it may only ever move in your favour.
4. Mark equity, roll daily controls.
5. If flat, let engines propose; the **risk manager can veto**.

An engine can never bypass risk controls, and the stop can never widen.

## Regimes and routing

`bull_trend` → trend pullback · `range` → VWAP reversion ·
`expansion` → breakout/retest · `bear_trend`, `extreme_vol`, `unclear`,
`untradeable` → **no new entries**. "No trade" is a real output of the model.

## Timeframes

15m sets regime and direction · 5m sets the setup · 1m executes.
Higher-timeframe bars are only joined once **closed** (no look-ahead).

## Honest test gates

`tests/` includes a no-look-ahead test proving appending future bars cannot
change past trades, cost-stress monotonicity, accounting identity, and the
small-account cost/min-notional behaviour.

`src/research/research_programme.py` adds the null-hypothesis **random-entry
benchmark**: a strategy only has edge if it beats random entries with the same
stop/target geometry.

## What is deliberately *not* built in

No martingale, no leverage, no revenge trading, no forced trade quota, no
target-chasing. The bot is active all the time and selective about execution.

## Disclaimers

Research and engineering work, not financial advice. No promise of returns.
Validate on out-of-sample data and paper trading before any live deployment.