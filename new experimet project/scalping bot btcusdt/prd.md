Bro, understood. **We are locking the project to BTCUSDT only.** No EUR/USD, no gold, no multi-market distractions.

This is the full product requirements document (PRD) and engineering blueprint for the bot. It covers the objective, strategy logic, indicators, candle and chart-pattern recognition, market regimes, dynamic stops and targets, position sizing, account protection, execution, historical data, backtesting, Pine Script, monitoring and the development roadmap.

One important distinction: this is a plan to build and test a professional research system. It is not evidence that the proposed strategies are profitable. We will let historical and paper-trading results decide which features survive.

# **BTCUSDT Scalping Bot — Product Requirements Document**

# **BTCUSDT Scalper**

PRD v1.0

Single-market · Spot · Long-only · Event-driven · Historical backtest first

Starting simulated capital

# **$100**

Aspirational daily target

# **$10**

Initial risk per trade

# **0.25%**

Trading direction

# **Long only**

**Primary objective:** discover and validate repeatable short-duration BTCUSDT trading opportunities with positive net expectancy, while prioritising capital preservation over trade frequency or daily profit quotas.

## **1. Product vision and scope**

### **1.1 What we are building**

An automated BTCUSDT spot scalping research and trading system that:

- Continuously monitors BTCUSDT market conditions.
- Recognises market regimes and short-term opportunities.
- Identifies candlestick patterns and price structures.
- Evaluates support, resistance, liquidity sweeps and failed breakouts.
- Runs several specialised strategy engines.
- Calculates position size based on risk and trading costs.
- Places dynamic protective stops and manages exits.
- Avoids poor trades when spread, volatility or liquidity conditions deteriorate.
- Records every decision and rejected opportunity.
- Backtests historical data before paper trading.
- Can later connect to a live exchange adapter, subject to separate approval and safety testing.

### **1.2 What it will not do**

- No futures or leverage in version 1.
- No short selling in BTC spot.
- No martingale or loss recovery doubling.
- No averaging down into losing positions.
- No increasing risk to meet a daily target.
- No forced trades because the bot has been idle.
- No claiming that an indicator or AI prediction guarantees a winning trade.
- No live API trading during the initial development phase.

### **1.3 Market definition**

| Setting              | Locked decision           |
| -------------------- | ------------------------- |
| Exchange data source | Binance Spot              |
| Trading symbol       | BTCUSDT                   |
| Market type          | Spot                      |
| Direction            | Long only                 |
| Quote currency       | USDT                      |
| Starting balance     | 100 USDT                  |
| Leverage             | 1x / none                 |
| First research mode  | Historical backtest       |
| Second research mode | Paper trading             |
| Live trading         | Separate future milestone |

A technical distinction: BTCUSDT is a Bitcoin-to-USDT pair, not literally BTC/USD. We will use the actual BTCUSDT exchange prices and will not pretend they are identical to every BTC/USD venue.

# **2. Financial objective and account rules**

This is where we need to be especially precise.

## **2.1 Daily profit objective**

# **$10/day**

Aspirational target, not a guaranteed or mandatory outcome.

On a $100 account, $10 is a 10% daily return. Sustaining that would be extraordinarily difficult and is not a realistic safety assumption.

The bot should have three distinct financial objectives:

1. **Primary:** protect the account from unacceptable losses.
2. **Secondary:** produce positive net expectancy after fees and execution costs.
3. **Aspirational:** approach the $10 daily profit target when the market genuinely offers sufficient opportunities.

If the bot makes $0.30 net on a day, that is better than forcing another 30 trades and losing $2.

### **Daily target behaviour**

```
if daily_net_profit >= daily_target:    stop_new_entries()    manage_open_position_safely()    mark_daily_target_reached()else:    continue_normal_strategy_evaluation()
```

The target is a soft daily stop for new entries, not an instruction to take larger risks.

## **2.2 Initial account risk configuration**

These are starting research parameters, not universal optimal settings.

| Risk control                    | Initial setting |
| ------------------------------- | --------------- |
| Starting equity                 | $100            |
| Risk per trade                  | 0.25%           |
| Initial dollar risk budget      | $0.25           |
| Daily maximum loss              | 1%              |
| Initial daily loss budget       | $1              |
| Consecutive losses before pause | 3               |
| Concurrent positions            | 1               |
| Maximum account allocation      | 95%             |
| Martingale                      | Disabled        |
| Forced daily trade count        | Disabled        |
| Forced profit target            | Disabled        |

The risk budget must include estimated trading costs. It is not enough to calculate the stop distance and ignore the fee on entry and exit.

## **2.3 Dynamic profit/loss ratio**

We will not permanently hardcode a 1:1, 1:1.5 or 1:2 reward/risk ratio for every setup.

Instead:

- Calculate the initial structural risk.
- Estimate round-trip fees, spread and slippage.
- Identify the next realistic resistance or liquidity target.
- Calculate expected net reward.
- Reject a setup if its potential net reward is insufficient relative to its risk.

For example:

**Illustrative trade calculation**

Entry

**$90,000**

Structural stop

**$89,910**

Price risk

**$90 / BTC**

Risk distance

**0.10%**

The system then calculates quantity from the risk budget, accounts for fees and execution costs, and checks whether the minimum exchange order is valid.

Illustrative prices only; not a current market quote or a trade recommendation.

### **Critical small-account constraint**

Binance's published regular-user spot fee schedule currently shows 0.10% maker and 0.10% taker for the standard tier, before any applicable discounts. That means a taker buy followed by a taker sell costs approximately 0.20% of the traded notional, before spread and slippage.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.binance.com\&sz=32)

Binance+1



For example, a $95 position:

- Buy fee at 0.10%: $0.095.
- Sell fee at 0.10%: $0.095.
- Total fees: $0.19.
- A gross 0.10% price gain: $0.095.
- Net result before spread and slippage: **-$0.095**.

This is why tiny gross price moves can be unprofitable even when the trade direction is correct.

The bot must calculate the break-even price movement for every order before entry.

## **2.4 Capital protection rules**

```
if equity <= 0:    disable_all_trading()elif daily_loss >= daily_loss_limit:    disable_new_entries()elif consecutive_losses >= 3:    pause_and_review()elif data_feed_is_stale:    disable_execution()elif order_state_is_uncertain:    freeze_new_orders()else:    allow_strategy_evaluation()
```

Daily loss is calculated using realised and unrealised P&L, including estimated exit costs. The daily accounting boundary is UTC.

# **3. Trading style and timeframe architecture**

The system is a scalper, not a swing-trading bot.

It should look for short-duration moves, but use higher timeframes to avoid taking trades in the wrong market environment.

## **3.1 Timeframe responsibilities**

| Timeframe          | Role              | What it tells us                             |
| ------------------ | ----------------- | -------------------------------------------- |
| 1h                 | Macro context     | Larger direction and major levels            |
| 15m                | Regime            | Trend, range or expansion                    |
| 5m                 | Setup             | Structure, pullbacks and breakout conditions |
| 3m                 | Confirmation      | Short-term momentum and rejection            |
| 1m                 | Execution         | Entry and exit management                    |
| Trade / quote data | Execution quality | Bid/ask, liquidity and trade flow            |

**Primary operating timeframes: 15m, 5m and 1m.**

The 3m and 1h features are supporting context, not additional mandatory signals.

## **3.2 Timeframe synchronisation**

A completed 15m candle cannot be used before its close. The same applies to 5m candles.

At each decision event:

1. Determine the latest fully completed 1m candle.
2. Retrieve the latest completed 3m, 5m and 15m candles.
3. Retrieve the latest completed 1h context.
4. Calculate features only from information available at that timestamp.
5. Generate the strategy decision.
6. Simulate execution at the next available tradable price.

This prevents look-ahead bias.

## **3.3 Trade duration**

Initial research ranges:

- Micro-scalping candidate: approximately 1–3 minutes.
- Standard scalp candidate: approximately 3–10 minutes.
- Maximum initial holding time: 15 minutes.

These are test parameters. If the evidence shows that a valid setup needs more time, we should measure that rather than force an early exit solely to call it scalping.

# **4. Historical data and market-data infrastructure**

We start with historical BTCUSDT data from one exchange: Binance Spot.

This gives us a consistent source for the initial research. We should not mix BTC prices from multiple exchanges in the same first backtest.

## **4.1 Data to download**

| Data                     | Priority                | Purpose                                    |
| ------------------------ | ----------------------- | ------------------------------------------ |
| 1m OHLCV klines          | Essential               | Main historical price data                 |
| 5m OHLCV                 | Derived                 | Setup analysis                             |
| 15m OHLCV                | Derived                 | Regime classification                      |
| 1h OHLCV                 | Derived                 | Higher-timeframe context                   |
| Aggregate trades         | High                    | Trade-flow and volume analysis             |
| Historical bid/ask       | High, if available      | Spread modelling                           |
| Order-book depth         | Advanced                | Liquidity and imbalance analysis           |
| Exchange symbol metadata | Essential for execution | Tick size, quantity step, minimum notional |

Binance's public data archive provides daily and monthly historical files for spot symbols. Its documentation notes that spot timestamps from January 1, 2025 onward use microseconds. Our downloader must handle timestamp units correctly.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



Public market-data endpoints also include klines, aggregate trades, depth, exchange information and best bid/ask.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub



## **4.2 Historical download policy**

For the first research version:

- Download at least 12 months of 1m BTCUSDT candles if the data is available.
- Prefer 24 months or more for stronger regime coverage.
- Download trade data for selected periods where more precise execution analysis is needed.
- Verify archive checksums where supplied.
- Keep raw files unchanged.
- Store cleaned data separately.
- Store data source, download time and version information.

We should include:

- Bullish trends.
- Bearish trends.
- Sideways markets.
- High-volatility events.
- Low-volatility periods.
- Weekend activity.
- Sudden market shocks.

Two months of candles is not enough to establish robust scalping performance.

## **4.3 Data pipeline**

**1. Raw data ingestion**

Binance archive / public market data API

**2. Validation**

Schema, timestamps, duplicates, gaps, OHLC integrity, volume anomalies

**3. Normalisation**

UTC timestamps, numeric precision, canonical BTCUSDT format

**4. Feature generation**

Indicators, candles, structure, liquidity, regime

**5. Backtest-ready event stream**

Chronological events with no future data leakage

## **4.4 Required data-validation functions**

```
download_historical_klines()download_aggregate_trades()verify_archive_checksum()detect_timestamp_unit()normalise_to_utc()validate_ohlcv_schema()detect_duplicate_timestamps()detect_missing_bars()detect_out_of_order_bars()detect_invalid_ohlc()detect_zero_or_negative_prices()detect_volume_anomalies()validate_trade_sequence()validate_symbol_metadata()
```

A missing candle must not silently be forward-filled and treated as a real traded candle. We should flag gaps and decide whether the affected interval is usable.

# **5. Indicator engine — core and supporting indicators**

We will implement a controlled feature library. We do not need 50 indicators all voting on every trade.

The system should use a small core feature set and optional supporting features that must prove their value in testing.

## **5.1 Core indicators**

| Indicator       | Parameters     | Purpose                      | Main use     |
| --------------- | -------------- | ---------------------------- | ------------ |
| EMA             | 9, 20, 50, 200 | Trend and dynamic levels     | Trend        |
| RSI             | 14             | Momentum and exhaustion      | Confirmation |
| ATR             | 14             | Volatility and stop distance | Risk         |
| ADX             | 14             | Trend strength               | Regime       |
| VWAP            | UTC daily      | Volume-weighted reference    | Reversion    |
| Bollinger Bands | 20, 2          | Volatility envelope          | Reversion    |
| RVOL            | 20 bars        | Relative volume              | Confirmation |
| MACD            | 12, 26, 9      | Momentum change              | Supporting   |
| Supertrend      | 10, 3          | Trend state                  | Supporting   |

ADX must be implemented using the proper directional movement and smoothing calculation. EMA distance divided by ATR is not ADX.

## **5.2 Supporting indicators**

| Indicator         | Purpose                            |
| ----------------- | ---------------------------------- |
| Keltner Channels  | Volatility envelope                |
| Choppiness Index  | Trend versus range                 |
| ROC               | Momentum speed                     |
| Stochastic RSI    | Short-term momentum                |
| MFI               | Price and volume momentum          |
| OBV               | Volume accumulation trend          |
| CMF               | Buying/selling pressure proxy      |
| Donchian Channels | Range boundaries                   |
| Parabolic SAR     | Potential trailing reference       |
| Anchored VWAP     | Reference from a significant swing |
| Volume Profile    | Price-level volume distribution    |
| ATR percentile    | Relative volatility state          |

### **Indicator rules**

- Every indicator must have a defined calculation.
- All indicator values must be computed from available historical data only.
- Higher-timeframe indicators use completed higher-timeframe candles.
- No strategy may execute solely because several indicators happen to agree.
- Correlated indicators must not be counted as independent confirmation.
- Any feature that does not improve out-of-sample performance should be removed.

## **5.3 Indicator example**

A bullish trend candidate could use:

```
bullish_trend = (    close_15m > ema200_15m    and ema50_15m > ema50_15m_previous    and ema20_5m > ema50_5m    and adx_15m >= 18)
```

This is a candidate condition, not a complete entry. It says the larger market context is supportive; it does not say buy immediately.

# **6. Candlestick pattern recognition**

The bot should recognise candle patterns mathematically, not by subjective visual judgement.

## **6.1 Patterns in the initial library**

[TMGM](https://images.openai.com/static-rsc-4/cNoIe-wXHOQ62LTwi32ISMYzjhER-puMFwotGAFbh7cRf1iDv1k-K57qe03xHcsGmgF_rr9WST9bAQVHpVMNdyaGkr_vBAkwoGcg5TA3dm5uC4mb39G__KRBOGSL7sDJQvv8rhbYEZgWmmZzCrzotx6Ik4rIRme3Lf0CgiGxvmo?purpose=inline)

**Bullish engulfing**

Potential reversal after selling pressure.

[Hammer Candlestick: How to Identify and Use it? | TMGM](https://images.openai.com/static-rsc-4/0hiNk6pRnRRy-xVft7Xrb-IGW0VzQ6BdsI9PAUTkJ2qht-HdO7-vmxvRknMpcKSi5nzy7VzYZarxWYEmpNODsM0OvcekM2yPnoeezvVqilsCDfaUDLGd4L0kRWfNmmLkkMDEaXFUAxt4-q-8x-YQTweWtC_G5f4rZizCDoHq6Yg?purpose=inline)

**Hammer**

Lower-wick rejection candidate.

[TMGM](https://images.openai.com/static-rsc-4/KvrMaHF8enQdbjP_0y9LRDAim7L5jmLJdBugvB3lEvRC8mh0r5GiKMm5nEIruQrGYVoMhIDs7fC_a3IkePNvtg2kLgY_zAaPeDNB9___HTJ4hs3kO40i9d9Pu_PiQgWjW3oCbmrNCAvAmvTchtjLZFvuZLgyTIPCT8THV-PfcoY?purpose=inline)

**Bullish pin bar**

Rejection of lower prices.

[Bar Chart: Definition How It Works and What It Indicates?](https://images.openai.com/static-rsc-4/_AqOG-xs9P2HHVvb6yqvKLn0TtQYlFR-VCBTwscIrF-uqglMM0fVSKNqiyONLNnnLAnUCsG0M8egTmCaoIUTVW71sETfbeHXtFNEObAyLTr8KBiedDFQZ-Qnme4UpaB335RmgJyCj9zHQXR5I86YJEKw6cYDo3tJI8VoKhycODk?purpose=inline)

**Inside bar**

Compression and potential expansion.

[Morning Star Pattern: Best Entry and Exit Strategies | EBC Financial Group](https://images.openai.com/static-rsc-4/lTtPXtkih8CRao-mHXkLFoyLSZtidgXCMLvPHALpWQFL0gVKqHdrbD_9fbUMr-niKaMFq6xaSplzL44Yczw9SQ8Y2UsIXPjzEV8edpdbGJvTraf_TKvV_ZYw2qSmMo13EIcdKCoBm57nst5i6uPmSVvuXaH_MWc5gM15RUhi6sg?purpose=inline)

**Morning star**

Three-candle reversal candidate.

[What is the three white soldiers candlestick pattern | Capital.com EU](https://images.openai.com/static-rsc-4/cqmM2kGieVYV3CkE5KW4T6s2H1yB6WrLSNxAtjLzupdq5pR55enF2eX_ONro7ZUeAY3bUajaEOvSsDmJLCQn09JAd-AUUxZq4WOKiKWtlz7O_CC1iYDhz45n9mfQ9UUQ8RYA1pFyht9KaJID2ewAEZkWttTjNrNcXYI9n8LxD28?purpose=inline)

**Three bullish candles**

Potential directional continuation.

Additional patterns:

- Bearish engulfing.
- Shooting star.
- Evening star.
- Doji.
- Outside bar.
- Long-wick rejection.
- Strong displacement candle.
- Three-bar reversal.
- Failed breakdown candle.
- Failed breakout candle.

Bearish patterns are useful for managing long positions and recognising market weakness, even though version 1 does not open short positions.

## **6.2 Numerical pattern definitions**

For each candle:

\\[ Range = High - Low \\]

\\[ Body = |Close - Open| \\]

\\[ UpperWick = High - \max(Open, Close) \\]

\\[ LowerWick = \min(Open, Close) - Low \\]

A hammer candidate might require:

- Lower wick at least twice the body.
- Body relatively small compared with total range.
- Close in the upper part of the candle range.
- Location near a meaningful support or swept low.
- Confirmation from the next completed candle.

Thresholds must be tested, not treated as universal truths.

## **6.3 Context matters**

A candle pattern receives a different interpretation depending on its location.

For example:

| Context                                | Hammer interpretation     |
| -------------------------------------- | ------------------------- |
| Middle of a random range               | Weak information          |
| At confirmed support                   | Potential rejection       |
| Below a prior swing low, then reclaim  | Potential liquidity sweep |
| During strong bearish trend            | Possible temporary bounce |
| At an important higher-timeframe level | Worth further evaluation  |

Pattern detection is a supporting feature, not an automatic order generator.

# **7. Chart-pattern and market-structure engine**

The system must identify more than candlesticks.

## **7.1 Support and resistance**

The bot identifies:

- Confirmed swing highs and lows.
- Repeated rejection areas.
- Previous daily high and low.
- Previous session high and low.
- Equal highs and equal lows.
- Range highs and lows.
- High-volume price areas.
- VWAP and anchored VWAP references.
- Recent breakout and retest levels.

Support and resistance should be represented as **zones**, not always as exact one-price lines.

A zone can be defined by:

- The range of repeated price reactions.
- ATR-scaled tolerance.
- Number of successful reactions.
- Volume near the zone.
- Age of the level.
- Whether price has already decisively broken it.

## **7.2 Chart patterns**

[Double Top vs Double Bottom Pattern in Trading: A Beginner’s Guide | EBC Financial Group](https://images.openai.com/static-rsc-4/yKWvaUfJPWcLUh3HsP_N064z0779DWMw0BJyqGpJlaL_zOxbD5sMbwKOr0L0Zb9ycvR3KBI1-Z9sEtnFISQ6LM8QqX0jcnfYFqbPMs16mRsuoILqi-SAnoDIbT2LknSwhY979hUWDHH-0KYDHT6ScbLYsmoJK76eJAaG2RWUcEo?purpose=inline)

**Double bottom**

[Ascending Triangle Pattern: What it is and How it Works - XS](https://images.openai.com/static-rsc-4/CrZhc5IJmwLlmzh7XC99E4t4NcXl0g438O8xL7DHWcBRTeHnnHqcZYB7SEj746QkgJ8UHN_Z34KWivb480bbmvo7dR0rrlAcnIlnmmlZ9p7cHOfd6D79oxRIxMBKOpUw6twpbMqBnCkuVJN4lN_Xdh2Wc74-xZFUpBHezcx-sgc?purpose=inline)

**Ascending triangle**

[Bull Flag Pattern: Bullish Flag Pattern and How It Works](https://images.openai.com/static-rsc-4/LPhZKLT_WJCEgoZEJPChbBAIBFwys3PiJxCEZHjQgQURSXeRGu8VHVcBV4QEaD7MuZ3AXdg7tJCNHJkrtLxNJWwf7x1p8qMh9s2c7M5ERYymL12mjP3-hnlIoOVN49rhZoHJWC38-1PE8ca-MXl-DKQWbFnmT0MSAIKr5BNRT1Q?purpose=inline)

**Bullish flag**

[Mastering Head And Shoulders Chart Pattern Strategy In Forex | Forex Loaded](https://images.openai.com/static-rsc-4/ICjEoVsPLUzuJpOXF2fgUKxvjM7TAhpe3LMCglFAW0dawWQ57BbQ6PwfSTOZc-Nc879KugRhujXH9bbkYT2dIL94c6i6dk24hI62-kqokF0m8pyN7aCI8OhB8PXL_3GWD0foOlWVZ8WQyVXbk9Tc7PKE-P3yZ_Ez71lYO6rerNA?purpose=inline)

**Head and shoulders**

The library should include:

- Double top and double bottom.
- Head and shoulders and inverse head and shoulders.
- Ascending and descending triangles.
- Symmetrical triangles.
- Bullish and bearish flags.
- Pennants.
- Rising and falling wedges.
- Range breakouts.
- Breakout retests.

### **Pattern engine functions**

```
identify_swing_points()build_support_resistance_zones()detect_equal_highs()detect_equal_lows()detect_double_bottom()detect_double_top()detect_triangle()detect_flag()detect_pennant()detect_head_shoulders()detect_range_breakout()detect_breakout_retest()detect_bos()detect_choch()
```

A pattern must have a confirmation timestamp. If a pattern needs future candles to confirm, it cannot be used before that confirmation time.

## **7.3 BOS and CHoCH**

- **BOS:** break of a previously confirmed structural high or low.
- **CHoCH:** evidence that the current structure may be changing direction.

For a long candidate, a sequence could be:

1. Market establishes a lower low.
2. Price sweeps below a prior swing low.
3. Price reclaims that level.
4. Price breaks a confirmed short-term lower high.
5. A pullback holds the new structure.
6. The strategy evaluates a long entry.

This is more meaningful than simply buying whenever RSI is below 30.

# **8. Liquidity and false-stop detection**

This is an advanced supporting module.

The bot cannot know that someone deliberately hunted its stop. It can identify observable conditions consistent with a liquidity sweep, stop run or failed breakout. We must not label every wick a stop hunt.

## **8.1 Liquidity sweep detection**

A bullish sweep candidate:

1. Detect a previously confirmed swing low or equal lows.
2. Price trades below the level.
3. Price closes back above the level.
4. Lower wick is significant relative to candle range or ATR.
5. Volume or taker buying improves, if reliable data is available.
6. A subsequent candle confirms the reclaim.
7. There is enough space to the next resistance.

```
def bullish_sweep_candidate(previous_low, candle, atr):    swept = candle.low < previous_low    reclaimed = candle.close > previous_low    meaningful_range = (candle.high - candle.low) > 0.5 * atr    return swept and reclaimed and meaningful_range
```

This is only a simplified candidate detector. The production version also checks confirmation timing, level quality, volume and costs.

## **8.2 False breakout detection**

Reject a breakout candidate when:

- Price only wicks beyond resistance and closes back below.
- Breakout volume is weak.
- Spread expands sharply.
- The breakout is directly into another resistance zone.
- Price immediately loses the breakout level.
- The move is already excessively extended.
- The order book is too thin for the intended size.

## **8.3 Liquidity module**

```
detect_liquidity_sweep()detect_stop_run_candidate()detect_failed_breakout()detect_failed_breakdown()detect_range_reclaim()measure_wick_rejection()measure_volume_delta()measure_orderbook_imbalance()measure_spread_expansion()
```

The historical archive of ordinary candles does not provide the complete historical bid/ask and order-book sequence. For those features, we need suitable historical quote/depth data or we must explicitly omit them from that backtest.

# **9. Market regime intelligence**

The bot must first understand what type of market it is facing.

This is a major component of the entire system.

## **9.1 Regime categories**

| Regime                 | Detection characteristics                        | Strategy preference           |
| ---------------------- | ------------------------------------------------ | ----------------------------- |
| Strong bullish trend   | Directional structure, rising EMAs, ADX strength | Trend pullback                |
| Weak bullish trend     | Positive slope, moderate momentum                | Selective pullback            |
| Strong bearish trend   | Bearish structure and momentum                   | No new long or defensive exit |
| Sideways range         | Weak ADX, stable boundaries                      | Mean reversion                |
| Volatility compression | Narrowing ranges and falling ATR                 | Wait for expansion            |
| Breakout expansion     | Range break and rising volatility                | Breakout/retest               |
| Extreme volatility     | Unusually high ATR and unstable spread           | Pause                         |
| Unclear/conflicting    | Signals disagree                                 | No trade                      |

## **9.2 Regime classifier example**

```
if data_quality_bad:    regime = "INVALID"elif spread_bps > spread_limit:    regime = "UNTRADEABLE"elif atr_percentile > extreme_volatility_limit:    regime = "EXTREME_VOLATILITY"elif (    adx_15m >= trend_threshold    and ema20_5m > ema50_5m    and market_structure == "BULLISH"):    regime = "BULL_TREND"elif (    adx_15m >= trend_threshold    and market_structure == "BEARISH"):    regime = "BEAR_TREND"elif (    adx_15m < range_threshold    and range_boundaries_confirmed):    regime = "RANGE"elif (    compression_detected    and breakout_confirmed):    regime = "EXPANSION"else:    regime = "UNCLEAR"
```

The regime classifier is evaluated on completed candles only.

## **9.3 Strategy routing**

```
if regime == "BULL_TREND":    evaluate_trend_pullback()elif regime == "RANGE":    evaluate_vwap_reversion()elif regime == "EXPANSION":    evaluate_breakout_retest()elif regime in [    "BEAR_TREND",    "EXTREME_VOLATILITY",    "UNTRADEABLE",    "INVALID",    "UNCLEAR",]:    reject_new_entry()
```

A strategy should not be activated just because its indicator conditions happen to appear in a market environment where that strategy is inappropriate.

# **10. Strategy engine — three initial strategies**

The first release will have three strategy engines. We will test each independently before allowing the combined system to choose between them.

## **Strategy A: Trend pullback**

[How to Day Trade Crypto? Simplest Day Trading Strategy Ever](https://images.openai.com/static-rsc-4/rQ6ddHF2iat8JMGknBXJOq2V2O2DPBVAEjr7JuDUos1MSN-frm5w9GPC2bmPKgP7Qqgd4blfjQjJD3oUx0rLWhWwehw-Kvq0i3M2ptTM0nXZ4J_LUVKoJiXnipOZW4oI0hhUuZzNsLzV_rtqL0I9xQfwc7vefAjl_F39Z7bZ2fg?purpose=inline)

[mitrade.com](https://www.mitrade.com/insights/crypto/cryptocurrencies-investment/day-trading-crypto-strategy?utm_source=chatgpt.com)

**Purpose:** enter a short pullback within a confirmed bullish trend.

### **Long entry rules**

1. 15m close above EMA200.
2. 15m EMA50 slope positive.
3. 5m EMA20 above EMA50.
4. ADX shows sufficient trend strength.
5. Market structure is bullish.
6. Price pulls back toward EMA20 or a support zone.
7. Price does not invalidate the last confirmed higher low.
8. A completed 1m candle confirms upward movement.
9. Volume or momentum is supportive.
10. Expected net reward after all costs passes the strategy threshold.

### **Exit rules**

- Initial stop below structural invalidation.
- Dynamic trail after favourable movement.
- Exit if the bullish structure breaks.
- Exit on a tested profit-taking condition.
- Time exit if the trade fails to progress.

### **Reject the trade when**

- Price is excessively extended.
- The next resistance is too close.
- Spread is too high.
- Trend signals conflict.
- The stop is too wide for the risk budget.
- Quantity cannot meet the exchange's order rules without exceeding risk.

## **Strategy B: VWAP mean reversion**

[bullish divergence... for BINANCE:BTCUSDT by 8b31ab0b1bdc4729bf6a04aca45174 — TradingView India](https://images.openai.com/static-rsc-4/xXyrXXIGliysZDB8INTx4DCypZpVcuc2uPxLt4Q3u8nVDTN_uFnnVFTLIucc-ply-UVO0SC1CRWwzPJZ-r-QN3AfHRCRrMLYoE1hZOeNdTTAPhlemRUQo-ue7Dw3kioffmyLgTNhP2SLzhFVScWu-O_gxdqES3AjNjgkAScMlok?purpose=inline)

[in.tradingview.com](https://in.tradingview.com/chart/BTCUSDT/n4dVd9vU-bullish-divergence/?utm_source=chatgpt.com)

**Purpose:** capture a short move toward fair value when the market is genuinely ranging.

### **Long entry rules**

1. 15m regime is sideways.
2. ADX is below the configured range threshold.
3. Price moves below the lower Bollinger Band.
4. Price is close to a meaningful support zone or liquidity area.
5. RSI indicates downside exhaustion.
6. A later completed candle closes back inside the lower band.
7. Momentum begins to improve.
8. There is sufficient room toward the range midpoint or VWAP.
9. Expected net reward after fees passes the threshold.

### **Exit rules**

- Initial stop below the rejection/sweep low.
- First possible target: range midpoint.
- Second possible target: VWAP.
- Exit if the reclaim fails.
- Exit after the maximum holding time if the expected reversion does not occur.

### **Reject the trade when**

- Market is in a strong bearish trend.
- Price is falling with strong downside momentum.
- VWAP is too far away relative to risk.
- A major support level has been decisively broken.

## **Strategy C: Breakout and retest**

[The Break and Retest Strategy in Trading  The break and rete | ENSIGN TRADING on Binance Square](https://images.openai.com/static-rsc-4/rnpxM9r27WjKQapvzoVqeBOp_re1Pea4wo9WYapb4qE-IIeIqES_oKx_TdLsOJglUKZ4L7t7CM6xxVohDrHqKWhSsdbjjymvUo_kVM1sHTMCTE2BuoGZFBByIuGoYcNBobZNRYYRYY_8hrH2rUuvSRDHuIiNQC3LoB4RYedjzp8?purpose=inline)

[binance.com](https://www.binance.com/en/square/post/13517125349785?utm_source=chatgpt.com)

**Purpose:** participate in a confirmed range expansion rather than chase an impulsive candle.

### **Long entry rules**

1. Identify a valid 5m consolidation range.
2. Confirm its upper boundary using completed candles.
3. Require a completed close above resistance.
4. Require relative volume expansion.
5. Require meaningful breakout distance relative to ATR.
6. Wait for a retest.
7. Confirm that resistance is holding as support.
8. Enter only when a completed candle confirms continuation.
9. Reject the setup if price is too extended from the breakout level.

### **Exit rules**

- Initial stop below the retest structure.
- Trail behind newly confirmed swing lows if the move continues.
- Exit if price closes back into the failed breakout range.
- Exit if the setup exceeds its maximum waiting or holding period.

# **11. Strategy scoring and signal selection**

We need a signal engine that ranks opportunities without pretending a score is a calibrated probability of success.

## **11.1 Candidate score**

An initial scoring model could include:

| Factor                           | Example weight |
| -------------------------------- | -------------- |
| Market regime alignment          | 20             |
| Higher-timeframe trend alignment | 15             |
| Market structure                 | 15             |
| Entry confirmation               | 15             |
| Momentum                         | 10             |
| Volume confirmation              | 10             |
| Liquidity/sweep context          | 5              |
| Execution quality                | 10             |
| **Total**                        | **100**        |

These are research weights, not proven optimal values.

Initial policy:

- Below 60: reject.
- 60–69: log only / weak candidate.
- 70–79: candidate for normal risk evaluation.
- 80–100: high-priority candidate, still subject to every risk check.

The score does not override the stop, order-size or execution checks.

## **11.2 Example**

Suppose a BTCUSDT pullback has:

- Bullish regime: 20/20.
- Higher-timeframe alignment: 15/15.
- Structure: 12/15.
- Entry confirmation: 13/15.
- Momentum: 8/10.
- Volume: 7/10.
- Liquidity: 4/5.
- Execution: 9/10.

Total = 88/100.

This is a high-priority candidate, not an 88% win probability.

## **11.3 Duplicate signal handling**

If three strategies detect the same market move, the system must not open three independent positions.

It should:

1. Group signals by symbol, direction and nearby price/time.
2. Identify the strongest valid strategy explanation.
3. Keep one trade candidate.
4. Record supporting signals separately.
5. Reject duplicates while the position is open.

# **12. Dynamic stop-loss engine**

This is one of the most important requirements.

**Dynamic stops are not stops that move wherever we want. They are stops that adapt to volatility and structure while preserving the original risk boundary.**

## **12.1 Initial structural stop**

For a long:

\\[ SL_0 = \text{Structural invalidation level} - k \times ATR \\]

The structural invalidation level may be:

- A confirmed swing low.
- A liquidity-sweep low.
- The low of a breakout retest.
- A clearly defined support boundary.

The buffer \\(k\\) is tested. We do not assume that one ATR multiplier is suitable for every setup.

## **12.2 Alternative stop models**

| Stop model        | Description                                  | Intended use       |
| ----------------- | -------------------------------------------- | ------------------ |
| Swing stop        | Below confirmed structural low               | Trend pullback     |
| ATR stop          | Entry minus volatility multiple              | General protection |
| Chandelier stop   | Highest price since entry minus ATR multiple | Trend continuation |
| VWAP invalidation | Exit if reclaimed VWAP/support fails         | Mean reversion     |
| Retest stop       | Below breakout retest low                    | Breakout           |
| Time stop         | Exit if the trade does not progress          | Micro-scalping     |

We will compare these methods out of sample. We should not automatically select the most profitable stop on the historical training period.

## **12.3 Trailing stop**

For a long:

\\[ NewStop = \max(OldStop, CandidateStop) \\]

That rule guarantees the trailing stop never moves down.

Illustrative management:

```
def update_position(position, market):    position.highest_price = max(        position.highest_price,        market.high    )    if not position.trailing_active:        if market.favourable_move_r >= 1.0:            position.trailing_active = True    if position.trailing_active:        candidate = (            position.highest_price            - position.trail_multiplier * market.atr        )        position.stop = max(            position.stop,            candidate        )    return position
```

The 1R activation and trail multiplier are initial hypotheses. We must test earlier and later activation as well.

## **12.4 Stop-loss safety rules**

- Initial stop established immediately.
- Never widen a stop.
- Never remove a stop to avoid a loss.
- Stop update must be logged.
- Stop update must respect exchange price precision.
- If an exit order fails, enter a safe error-handling state.
- If the market gaps through the stop, simulate a worse fill.
- If the feed disconnects, do not assume the stop is safely managed by the local program.

# **13. Dynamic take-profit and exit management**

A fixed profit target can be inefficient. But completely removing profit targets can also create unnecessary giveback.

We will test three exit modes.

## **Mode A: Fixed structural target**

Target the next meaningful resistance, range boundary or liquidity level.

## **Mode B: Partial profit plus trailing runner**

Example research configuration:

- Take partial profit at a predefined favourable move.
- Move the remaining position's management to a tested trailing method.
- Exit the remainder on structure failure or trailing stop.

Partial profit is not automatically better: it adds execution complexity and can reduce the average winner.

## **Mode C: Adaptive exit**

Exit according to:

- Momentum deterioration.
- Failed breakout.
- Reversal structure.
- VWAP loss.
- Trailing stop.
- Maximum holding time.

### **Exit decision**

```
if stop_hit:    exit_position()elif target_hit:    execute_target_logic()elif structure_invalidated:    exit_position()elif momentum_reversal_confirmed:    evaluate_early_exit()elif holding_time_exceeded:    exit_position()else:    update_trailing_stop()
```

### **Same-candle ambiguity**

If the candle's high touches the target and its low touches the stop, OHLC candles cannot prove which occurred first.

For conservative historical simulation:

- Assume the stop occurred first.
- Or use more granular trade data to reconstruct the sequence.
- Do not give the strategy the benefit of whichever fill is more profitable.

TradingView's broker emulator also makes assumptions about historical intrabar price movement when only chart data is available. This is one reason we need an independent execution simulator.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://tradingview.com\&sz=32)

TradingView+1



# **14. Position-sizing engine**

The bot must decide how much BTC it can buy without exceeding its risk budget.

## **14.1 Risk formula**

\\[ RiskBudget = Equity \times RiskPercentage \\]

\\[ RiskPerBTC = (Entry-Stop) + EstimatedEntryCost + EstimatedExitCost \\]

\\[ Quantity = \frac{RiskBudget}{RiskPerBTC} \\]

Then apply:

- Available USDT.
- Maximum equity allocation.
- Fee reserve.
- Exchange quantity step.
- Minimum quantity.
- Minimum notional.
- Maximum permitted risk after rounding.

## **14.2 Example**

Assume:

- Account: $100.
- Risk budget: $0.25.
- Entry: $90,000.
- Stop: $89,910.
- Price distance: $90 per BTC.
- Fees and execution costs are added to the risk calculation.

The bot calculates the maximum valid BTC quantity. If the resulting quantity cannot meet exchange minimums, it skips the trade.

**It must never increase the risk budget simply to make an order valid.**

## **14.3 Exchange filters**

The bot must read the actual BTCUSDT trading rules from exchange metadata.

Relevant filters include:

- `PRICE_FILTER`
- `LOT_SIZE`
- `MARKET_LOT_SIZE`
- `MIN_NOTIONAL` or `NOTIONAL`

These specify price increments, quantity increments and notional constraints. They are exchange rules, not settings we should hardcode forever.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



## **14.4 Position-sizing functions**

```
calculate_risk_budget()calculate_structural_stop()estimate_round_trip_cost()calculate_position_quantity()apply_quantity_step()apply_price_tick()check_minimum_notional()check_available_balance()recalculate_actual_risk()approve_or_reject_order()
```

# **15. Execution and transaction-cost engine**

This is the difference between a chart strategy and a usable scalping system.

## **15.1 Costs to simulate**

| Cost               | Required treatment                  |
| ------------------ | ----------------------------------- |
| Entry fee          | Deduct                              |
| Exit fee           | Deduct                              |
| Spread             | Pay the appropriate side of bid/ask |
| Slippage           | Model adverse execution             |
| Partial fill       | Support                             |
| Missed limit order | Support                             |
| Stop gap           | Fill at a worse price               |
| Rejected order     | Record and handle                   |
| Quantity rounding  | Apply                               |
| Price rounding     | Apply                               |

### **Cost scenarios**

These are sensitivity scenarios, not claims about the actual historical BTCUSDT spread.

| Scenario   | Spread assumption | Slippage assumption |
| ---------- | ----------------- | ------------------- |
| Optimistic | 1 bp              | 1 bp                |
| Base       | 2 bp              | 2 bp                |
| Stress     | 5 bp              | 5 bp                |

One basis point is 0.01%.

We will replace these assumptions with measured bid/ask and fill data when suitable data is available.

## **15.2 Maker and taker behaviour**

**Taker order:**

- More immediate execution certainty.
- Usually higher fee than a qualifying maker order in many fee schedules.
- May incur slippage.

**Maker order:**

- May receive a different fee rate.
- May never fill.
- May partially fill.
- Can suffer adverse selection.
- Cannot be assumed filled just because a candle touches its limit price.

The backtester needs separate maker and taker models.

## **15.3 Execution functions**

```
get_best_bid_ask()calculate_spread_bps()estimate_market_impact()estimate_slippage()simulate_market_fill()simulate_limit_fill()simulate_partial_fill()simulate_stop_fill()simulate_gap_fill()calculate_entry_fee()calculate_exit_fee()reconcile_order_state()
```

# **16. Trade frequency and continuous scanning**

I understand your point: the bot does not get tired. It can monitor the market continuously.

We should absolutely make the scanner capable of running continuously.

But the number of trades is not a measure of success.

## **16.1 How it should operate**

- Evaluate market state on each new completed 1m candle.
- Re-evaluate relevant market information when new trade/quote events arrive.
- Maintain one active spot position in version 1.
- Evaluate new signals when flat.
- Do not open a new position while another is active.
- Keep a record of every qualifying and rejected signal.

## **16.2 Frequency experiments**

We will test:

| Configuration     | Research question                                       |
| ----------------- | ------------------------------------------------------- |
| Quality-first     | Does selective trading produce positive net expectancy? |
| 10/day target cap | Does increased frequency improve net returns?           |
| 25/day cap        | How much does execution cost increase?                  |
| 50/day cap        | Does signal quality deteriorate?                        |
| 100/day cap       | Does the strategy survive fees and noise?               |

These are experimental caps, not trade quotas.

The system may produce 0, 5, 25 or 100 trades depending on the conditions. It must never manufacture trades.

## **16.3 The fee-frequency problem**

Suppose a strategy executes 100 round trips using a $10 position each.

At the published standard taker fee of 0.10% per side:

\\[ 100 \times 10 \times 0.002 = \\$2 \\]

That's $2 in trading fees alone, before spread and slippage.

On a $100 account, that's a significant cost. The same strategy could make many winning trades and still lose money overall.

# **17. Complete decision-making and situational rules**

The system needs a formal decision hierarchy. Risk controls always take priority over a strategy signal.

## **17.1 Decision hierarchy**

1. **Data validity**

   Is the data current, correctly timestamped and complete?
2. **Account safety**

   Has the daily loss limit or pause condition been reached?
3. **Execution quality**

   Is spread, liquidity and expected slippage acceptable?
4. **Market regime**

   Is the market trending, ranging, expanding or untradeable?
5. **Strategy eligibility**

   Which strategy is appropriate for this regime?
6. **Setup confirmation**

   Are structure, candle and momentum conditions valid?
7. **Expected net edge**

   Does the potential reward justify the total cost and risk?
8. **Position sizing**

   Can the trade fit within account risk and exchange constraints?
9. **Execution approval**

   Is the order state safe and ready?

## **17.2 Situational decision table**

| Market situation                   | Bot action                                    |
| ---------------------------------- | --------------------------------------------- |
| Strong uptrend, orderly pullback   | Evaluate trend strategy                       |
| Strong uptrend, overextended price | Wait                                          |
| Sideways market near support       | Evaluate mean reversion                       |
| Support swept and reclaimed        | Evaluate sweep confirmation                   |
| Breakout with strong volume        | Wait for retest                               |
| Breakout without volume            | Reject or log only                            |
| Failed breakout                    | Cancel long setup                             |
| Strong bearish structure           | No new long                                   |
| Extreme volatility                 | Pause new entries                             |
| Sudden spread expansion            | Reject                                        |
| Stale feed                         | Freeze execution                              |
| Daily loss limit hit               | Stop new entries                              |
| Three consecutive losses           | Pause and review                              |
| Daily profit target reached        | Stop new entries and manage open trade        |
| Conflicting strategy signals       | Skip or select only the strongest valid setup |
| No qualifying setup                | Do nothing                                    |

## **17.3 Trade rejection reasons**

Every rejected trade must have a machine-readable reason.

Examples:

```
REJECT_DATA_STALE
REJECT_BAD_CANDLE
REJECT_SPREAD
REJECT_LIQUIDITY
REJECT_EXTREME_VOLATILITY
REJECT_WRONG_REGIME
REJECT_NO_CONFIRMATION
REJECT_RESISTANCE_TOO_CLOSE
REJECT_LOW_NET_REWARD
REJECT_STOP_TOO_WIDE
REJECT_MIN_NOTIONAL
REJECT_RISK_LIMIT
REJECT_DAILY_LOSS
REJECT_DUPLICATE_SIGNAL
REJECT_POSITION_ALREADY_OPEN
```

This makes research much more useful. We can determine whether a filter is preventing bad trades or simply blocking good opportunities.

# **18. Full Python software architecture**

The project should be modular and event-driven.

```
btc_scalper/
│
├── config/
│   ├── global.yaml
│   ├── market.yaml
│   ├── indicators.yaml
│   ├── strategies.yaml
│   ├── risk.yaml
│   ├── execution.yaml
│   └── research.yaml
│
├── data/
│   ├── raw/
│   ├── validated/
│   ├── processed/
│   ├── features/
│   └── metadata/
│
├── src/
│   ├── core/
│   │   ├── event_bus.py
│   │   ├── clock.py
│   │   ├── state_manager.py
│   │   └── logger.py
│   │
│   ├── data/
│   │   ├── downloader.py
│   │   ├── loader.py
│   │   ├── validator.py
│   │   ├── resampler.py
│   │   └── storage.py
│   │
│   ├── indicators/
│   │   ├── trend.py
│   │   ├── momentum.py
│   │   ├── volatility.py
│   │   ├── volume.py
│   │   └── vwap.py
│   │
│   ├── patterns/
│   │   ├── candles.py
│   │   ├── chart_patterns.py
│   │   ├── support_resistance.py
│   │   ├── structure.py
│   │   └── liquidity.py
│   │
│   ├── intelligence/
│   │   ├── regime.py
│   │   ├── signal_score.py
│   │   ├── strategy_router.py
│   │   └── trade_veto.py
│   │
│   ├── strategies/
│   │   ├── trend_pullback.py
│   │   ├── vwap_reversion.py
│   │   ├── breakout_retest.py
│   │   └── base_strategy.py
│   │
│   ├── risk/
│   │   ├── risk_manager.py
│   │   ├── position_sizer.py
│   │   ├── stop_manager.py
│   │   ├── target_manager.py
│   │   └── account_limits.py
│   │
│   ├── execution/
│   │   ├── cost_model.py
│   │   ├── fill_simulator.py
│   │   ├── order_manager.py
│   │   └── exchange_filters.py
│   │
│   ├── backtest/
│   │   ├── engine.py
│   │   ├── portfolio.py
│   │   ├── accounting.py
│   │   ├── trade_journal.py
│   │   ├── metrics.py
│   │   └── walk_forward.py
│   │
│   └── monitoring/
│       ├── dashboard.py
│       ├── alerts.py
│       └── health.py
│
├── pine/
│   ├── btc_regime.pine
│   ├── btc_structure.pine
│   └── btc_scalper_research.pine
│
├── tests/
│   ├── test_data.py
│   ├── test_indicators.py
│   ├── test_patterns.py
│   ├── test_signals.py
│   ├── test_risk.py
│   ├── test_execution.py
│   └── test_accounting.py
│
├── reports/
├── requirements.txt
└── main.py
```

## **18.1 Module responsibilities**

| Module              | Responsibility                        |
| ------------------- | ------------------------------------- |
| Data downloader     | Fetch historical BTCUSDT data         |
| Validator           | Check quality and timestamps          |
| Resampler           | Create correct timeframe bars         |
| Indicator engine    | Calculate features                    |
| Pattern engine      | Identify candles and chart structures |
| Regime engine       | Classify current market               |
| Strategy router     | Choose eligible strategy              |
| Signal scorer       | Rank candidate opportunities          |
| Trade veto          | Reject invalid setups                 |
| Risk manager        | Enforce account rules                 |
| Position sizer      | Calculate BTC quantity                |
| Stop manager        | Create and update protective stops    |
| Target manager      | Manage exits                          |
| Cost model          | Fees, spread and slippage             |
| Execution simulator | Simulate orders and fills             |
| Portfolio ledger    | Track balances and P&L                |
| Backtester          | Run historical events                 |
| Metrics engine      | Evaluate performance                  |
| Monitoring          | Show status, errors and safety events |

## **18.2 Architecture principle**

A strategy must never directly place an order.

It returns a candidate signal. The risk manager and execution engine independently decide whether the trade can be accepted.

This prevents strategy code from bypassing account protection.

# **19. Historical backtesting engine**

This is where we prove or reject the strategy.

A backtester that simply checks whether a candle's close is above an indicator is not sufficient for scalping.

## **19.1 Event-driven backtesting**

The engine should process chronological events:

```
NEW MARKET DATA
       |
       v
VALIDATE DATA
       |
       v
UPDATE INDICATORS
       |
       v
UPDATE MARKET STRUCTURE
       |
       v
CLASSIFY REGIME
       |
       v
CHECK OPEN POSITION
       |
       +---- Position open? ---- YES ---> Manage stop / target / time exit
       |
       NO
       |
       v
EVALUATE STRATEGIES
       |
       v
CHECK TRADE FILTERS
       |
       v
CALCULATE POSITION SIZE
       |
       v
SIMULATE NEXT AVAILABLE FILL
       |
       v
UPDATE BALANCE AND TRADE JOURNAL
```

The engine must process entry and exit events in the correct chronological order.

## **19.2 Execution assumptions**

Initial backtest rules:

- Signal calculated after a completed candle.
- Entry at the next available executable price.
- Apply adverse entry slippage.
- Apply the appropriate buy-side and sell-side spread.
- Deduct entry and exit fees.
- Apply quantity and price rounding.
- If stop and target both hit in an unresolved candle, assume stop first.
- If price gaps beyond a stop, fill at the worse available reference price.
- If a limit order is not filled, do not count it as a trade.
- If a position remains open at the end of the dataset, close conservatively or report its mark-to-market value separately.

## **19.3 Backtest metrics**

Every strategy and the combined bot must report:

| Metric               | Why it matters                      |
| -------------------- | ----------------------------------- |
| Net P&L              | Actual simulated result after costs |
| Gross P&L            | Strategy movement before costs      |
| Win rate             | Frequency of profitable trades      |
| Average win          | Typical winning trade               |
| Average loss         | Typical losing trade                |
| Expectancy           | Average net result per trade        |
| Profit factor        | Gross wins divided by gross losses  |
| Maximum drawdown     | Worst equity decline                |
| Sharpe ratio         | Risk-adjusted return measure        |
| Sortino ratio        | Downside-risk-adjusted measure      |
| Average holding time | Scalping duration                   |
| Trades per day       | Trading frequency                   |
| Fees / gross profit  | Cost burden                         |
| Slippage impact      | Execution sensitivity               |
| Consecutive losses   | Loss-streak behaviour               |
| Rejected signals     | Filter activity                     |
| P&L by regime        | Market-condition performance        |
| P&L by hour          | Time-of-day performance             |

We also need an equity curve, daily P&L distribution, drawdown curve and trade-by-trade journal.

## **19.4 Research split**

Do not shuffle time-series data randomly.

Initial chronological research design:

| Dataset     | Share | Purpose                                 |
| ----------- | ----- | --------------------------------------- |
| Development | 60%   | Strategy design and feature development |
| Validation  | 20%   | Parameter selection and robustness      |
| Final test  | 20%   | Untouched performance evaluation        |

The final test set must remain untouched while we develop and tune the strategy.

Then use walk-forward testing:

1. Train on an earlier period.
2. Test on the following period.
3. Move the window forward.
4. Repeat.
5. Compare performance across periods.

We must also account for parameter-search overfitting. A strategy can appear profitable because we tried enough combinations, not because it discovered a durable edge.

# **20. Pine Script v6 integration**

Yes, we should use Pine Script, but as a companion research tool.

TradingView's Pine Script v6 strategies are useful for chart visualisation and strategy testing. Its broker emulator makes assumptions about historical intrabar movement, so it must not be our only source of backtest truth.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://tradingview.com\&sz=32)

TradingView+1



## **20.1 Pine responsibilities**

- Plot EMA and VWAP.
- Show market regime.
- Draw support and resistance.
- Display BOS and CHoCH candidates.
- Mark candle-pattern detections.
- Display liquidity sweep candidates.
- Plot proposed entry, stop and target.
- Generate alerts.
- Compare visual strategy variations.

## **20.2 Python responsibilities**

- Historical data processing.
- Full strategy selection.
- Risk and position sizing.
- Exchange rules.
- Spread and fee modelling.
- Execution simulation.
- Account accounting.
- Final decision to accept or reject a trade.

## **20.3 Proposed Pine layout**

[GORDAUM SCALP Outside Bar + VWAP + RSI Scale + Range POC + FiBO — Indicator by CryptoViewWord — TradingView](https://images.openai.com/static-rsc-4/Vrb4ckPrpVkA0xZRlO8Q9jkfgyN_rTw4lKZmK79_A4YZ_CzFpU6j2z59ZF46HAZD5U7WWehcMgHszCyMEtU4-s75hjpWX8nXfcuAOpInkaeeZ8-abz61CZr0p4PvfJmvK_PpEFf8svLU1I1Gx0N-po26MyH7VhQfps5zipN3ilQ?purpose=inline)

[tradingview.com](https://www.tradingview.com/script/ue80TOUc-GORDAUM-SCALP-Outside-Bar-VWAP-RSI-Scale-Range-POC-FiBO/?utm_source=chatgpt.com)

The chart should display:

- Candles.
- EMA9, EMA20, EMA50 and EMA200.
- Daily VWAP.
- Support/resistance zones.
- Market regime label.
- BOS/CHoCH markers.
- Candle-pattern labels.
- Liquidity sweep markers.
- Entry marker.
- Initial stop.
- Current trailing stop.
- Target.
- Rejection reason where available.

Pine is not required to make the first historical Python backtest work. We should build the reliable Python engine first, then implement Pine visualisation against the same documented rules.

# **21. Monitoring dashboard**

The bot should have an operator dashboard even when it is not live trading.

**BTCUSDT Scalper — proposed dashboard**

Research mode

Simulated equity

# **$100.00**

Daily net P&L

# **$0.00**

Open positions

# **0**

Current regime

# **Unknown**

**Market status**

BTCUSDT feed

Not connected

Strategy engine

Not running

Risk engine

Not running

Execution mode

**Historical simulation**

Illustrative layout only; these are not actual trading results.

### **Dashboard pages**

1. **Overview:** balance, P&L, current regime, status.
2. **Live chart:** candles, indicators, levels and signals.
3. **Trade journal:** every entry, exit, fee and rejection.
4. **Risk monitor:** daily loss, drawdown, consecutive losses.
5. **Strategy performance:** individual and combined results.
6. **Execution monitor:** spread, slippage and fill quality.
7. **Data health:** missing candles, timestamp errors and feed status.
8. **Research reports:** walk-forward and stress-test results.

# **22. Technical stack**

Recommended initial stack:

| Technology          | Role                              |
| ------------------- | --------------------------------- |
| Python              | Core engine                       |
| pandas              | Time-series processing            |
| NumPy               | Numerical operations              |
| requests            | Historical archive downloads      |
| WebSocket client    | Later market-data streaming       |
| PyArrow / Parquet   | Historical data storage           |
| DuckDB              | Research queries                  |
| pytest              | Automated tests                   |
| Pydantic            | Configuration and data validation |
| Matplotlib / Plotly | Research charts                   |
| Streamlit           | Optional dashboard                |
| TradingView Pine v6 | Chart visualisation and alerts    |
| Git                 | Version control                   |

I would prefer custom, transparent indicator implementations for the core calculations, with independent library comparisons as tests. That avoids relying blindly on an indicator library's defaults.

# **23. Initial configuration file**

This is the starting configuration specification. These parameters are hypotheses to test, not validated trading settings.

```
project:
  name: btcusdt_scalper
  version: "1.0"
  mode: historical_backtest

market:
  exchange: binance
  symbol: BTCUSDT
  type: spot
  direction: long_only
  leverage: 1
  quote_currency: USDT

account:
  starting_balance: 100.0
  max_equity_allocation: 0.95

timeframes:
  context: 15m
  higher_context: 1h
  setup: 5m
  confirmation: 3m
  execution: 1m

indicators:
  ema: [9, 20, 50, 200]
  rsi: 14
  atr: 14
  adx: 14
  bollinger:
    period: 20
    deviation: 2
  rvol: 20
  vwap: utc_daily
  macd: [12, 26, 9]

strategies:
  trend_pullback:
    enabled: true
  vwap_reversion:
    enabled: true
  breakout_retest:
    enabled: true

risk:
  risk_per_trade_pct: 0.0025
  daily_loss_limit_pct: 0.01
  max_consecutive_losses: 3
  max_open_positions: 1
  max_trades_per_day: 100
  force_trade: false
  martingale: false
  widen_stop: false

exits:
  dynamic_stop: true
  dynamic_target: true
  trailing_activation_r: 1.0
  max_holding_minutes: 15
  same_bar_stop_target: stop_first

execution:
  apply_entry_fee: true
  apply_exit_fee: true
  simulate_spread: true
  simulate_slippage: true
  maker_fill_assumption: conservative
  next_available_price: true
  reject_stale_data: true

research:
  chronological_split: [0.60, 0.20, 0.20]
  walk_forward: true
  stress_test_costs: true
  preserve_final_test: true
  report_net_profit: true
  report_drawdown: true
  report_expectancy: true
```

One configuration detail: `max_trades_per_day: 100` is a maximum research cap, not a requirement to place 100 trades.

# **24. Test plan and release gates**

The bot must pass these tests before we consider it suitable for paper trading.

## **24.1 Unit tests**

- EMA calculations.
- RSI calculations.
- True range and ATR.
- Proper ADX calculation.
- UTC daily VWAP reset.
- Bollinger Band calculations.
- Candlestick pattern definitions.
- Swing confirmation timing.
- BOS/CHoCH timing.
- Support/resistance zone calculations.
- Position sizing.
- Tick and quantity rounding.
- Fee calculations.
- Stop update monotonicity.
- Daily risk calculations.

## **24.2 Strategy tests**

Each strategy must be tested independently.

- Trend pullback in bullish periods.
- Trend pullback in bearish periods.
- VWAP reversion in ranges.
- VWAP reversion during strong trends.
- Breakout/retest in expansion periods.
- Failed breakout behaviour.
- Liquidity sweep candidates.
- Conflicting signals.

We need to know which strategies work and in which regimes, rather than relying on one combined profit number.

## **24.3 Execution tests**

- Stop and target both touched.
- Gap through stop.
- Partial fill.
- Unfilled limit order.
- Insufficient balance.
- Invalid order quantity.
- Invalid price increment.
- Excessive spread.
- Stale market data.
- Rejected exit order.
- Unexpected open position state.

## **24.4 Research acceptance criteria**

These are proposed internal gates, not industry guarantees.

| Test                         | Proposed gate                               |
| ---------------------------- | ------------------------------------------- |
| Out-of-sample net expectancy | Positive                                    |
| Profit factor                | Above 1 after realistic costs               |
| Stress-cost performance      | No catastrophic deterioration               |
| Drawdown                     | Within the approved risk budget             |
| Walk-forward results         | Not dependent on one short period           |
| Trade count                  | Enough observations to evaluate uncertainty |
| Data leakage                 | No known look-ahead                         |
| Strategy stability           | Not dependent on one narrow parameter       |
| Accounting                   | Reconciles every fill and fee               |
| Paper execution              | Reasonably matches modelled costs           |

A positive historical result is not enough. We need uncertainty estimates and enough independent observations to distinguish a real edge from luck.

# **25. Development roadmap — end to end**

1. **Milestone 1 — Historical data foundation**
   - Download Binance BTCUSDT 1m candles.
   - Handle timestamp units correctly.
   - Verify and store raw files.
   - Detect gaps and malformed candles.
   - Build 3m, 5m, 15m and 1h bars.
   - Create a data-quality report.

   **Deliverable:** validated historical dataset.
2. **Milestone 2 — Indicator and feature engine**
   - EMA, RSI, ATR, ADX, VWAP and Bollinger Bands.
   - RVOL and momentum features.
   - Candle pattern recognition.
   - Market structure and support/resistance.
   - Unit tests and visual comparisons.

   **Deliverable:** feature dataset and validation reports.
3. **Milestone 3 — Regime and strategy engines**
   - Bull trend, bearish trend, range, expansion and extreme-volatility regimes.
   - Trend pullback strategy.
   - VWAP reversion strategy.
   - Breakout/retest strategy.
   - Signal scoring and rejection logging.

   **Deliverable:** independent strategy signals.
4. **Milestone 4 — Risk and dynamic exit engine**
   - Risk-budget calculations.
   - Structural stop placement.
   - ATR and trailing-stop alternatives.
   - Dynamic target logic.
   - Position sizing and exchange filters.
   - Daily account protection.

   **Deliverable:** tested trade-management engine.
5. **Milestone 5 — Execution simulator**
   - Fees.
   - Spread.
   - Slippage.
   - Order fills.
   - Partial fills.
   - Gaps and same-bar ambiguity.
   - Portfolio accounting.

   **Deliverable:** realistic historical simulation.
6. **Milestone 6 — Full backtest and research**
   - Long historical tests.
   - Strategy comparison.
   - Walk-forward analysis.
   - Cost stress testing.
   - Parameter stability.
   - Performance dashboard.

   **Deliverable:** evidence-based research report.
7. **Milestone 7 — Paper trading**
   - Live public market-data feed.
   - Simulated orders.
   - Real-time spread measurement.
   - Signal and execution comparison.
   - Error recovery and state reconciliation.

   **Deliverable:** paper-trading evidence.
8. **Milestone 8 — Pine Script integration**
   - Regime visualisation.
   - Structure and candle markers.
   - Entry/exit overlays.
   - Alert generation.
   - Compare Pine and Python signals.

   **Deliverable:** TradingView companion tools.
9. **Milestone 9 — Live readiness assessment**
   - Independent risk review.
   - Exchange permissions.
   - API security.
   - Emergency shutdown.
   - Order-state reconciliation.
   - Final paper-trading review.

   **Deliverable:** a go/no-go decision, not an automatic launch.

# **26. Brutal reality check: the limits we must test**

There are three constraints that could determine whether this entire project is viable.

**First: account size.** $100 is a small amount of capital for high-frequency spot trading. Exchange minimums, fees, rounding and risk budgets can make some perfectly reasonable theoretical trades impossible to execute.

**Second: transaction costs.** If we repeatedly trade for a few cents of gross profit, the fee and spread can consume the entire opportunity. We must measure actual round-trip cost, not just price movement.

**Third: strategy edge.** A complicated system with 30 indicators and 15 pattern detectors is not automatically better than a simple system. More features mean more parameters, more false signals and more opportunity to overfit.

The research must test how far trade frequency can increase before net expectancy deteriorates. We should also test whether a strategy is still profitable when the execution model becomes less favourable.

The aim is not to find a backtest that makes $10 every day. The aim is to find out whether any of these strategies has a repeatable, executable edge, how much capital it requires, and what risks are attached.

# **27. Final locked decisions and project rules**

## **BTCUSDT Scalper — baseline specification**

Scope locked

| Item             | Decision                              |
| ---------------- | ------------------------------------- |
| Market           | BTCUSDT                               |
| Exchange data    | Binance Spot                          |
| Account          | $100 simulated                        |
| Direction        | Long-only                             |
| Style            | Scalping                              |
| Context          | 15m / 1h                              |
| Setup            | 5m                                    |
| Confirmation     | 3m                                    |
| Execution        | 1m                                    |
| Strategies       | Trend, reversion, breakout            |
| Stops            | Structural and volatility-adjusted    |
| Targets          | Dynamic and strategy-dependent        |
| Risk per trade   | 0.25% initial                         |
| Daily loss limit | 1% initial                            |
| Daily profit     | $10 aspiration                        |
| Frequency        | Continuous scanning; no forced trades |
| First mode       | Historical backtest                   |
| Second mode      | Paper trading                         |
| Pine Script      | Supporting visualisation              |

## **28. The first implementation milestone**

The first thing to build is not the AI decision engine or the 100-trades-per-day feature.

It is the reliable historical data foundation.

The first executable project should contain:

```
btc_scalper/
├── config/
│   └── settings.yaml
├── data/
│   ├── raw/
│   └── processed/
├── src/
│   ├── downloader.py
│   ├── data_validator.py
│   ├── resampler.py
│   ├── indicators.py
│   └── market_structure.py
├── tests/
│   ├── test_data.py
│   └── test_indicators.py
├── reports/
├── requirements.txt
└── main.py
```

The first output should prove:

1. Historical BTCUSDT candles downloaded successfully.
2. Timestamp units are correct.
3. No duplicate or malformed bars remain.
4. Missing data is reported.
5. Higher timeframes are correctly resampled.
6. Indicators are mathematically correct.
7. No future candles leak into earlier decisions.

Only then do we build the strategy and trading simulator.

**My final position:** I am fully in favour of testing ambitious trade-frequency and dynamic-exit configurations. I am not in favour of pretending that 100 trades or $10 daily profit are achievable just because we can write code that tries. The account protection rules must be stronger than the strategy's desire to trade.

For reference, the key current technical documentation is the [Binance public historical data repository](https://github.com/binance/binance-public-data?utm_source=chatgpt.com), [Binance Spot API filters](https://github.com/binance/binance-spot-api-docs/blob/master/filters.md?utm_source=chatgpt.com), [Binance Spot fee schedule](https://www.binance.com/en/fee/trading?utm_source=chatgpt.com), and [TradingView Pine Script strategy documentation](https://www.tradingview.com/pine-script-docs/concepts/strategies/?utm_source=chatgpt.com).

This PRD is the specification we should implement against. The next deliverable should be the actual Milestone 1 project files and automated tests — not another pile of untested indicator conditions.


------------

note:
Bro, now I understand the real reason we're building this. ❤️

You're not trying to compete with institutional trading desks or build an expensive algorithm platform like Algoverse. You're trying to build a **small-capital trading system that makes disciplined trading accessible to someone starting with just $100.**

And I agree with the principle: you don't need a huge account to start learning algorithmic trading. You need a system that respects every dollar you have.

But there's one thing I want us to be absolutely honest about: **knowing how algorithms work doesn't mean we can guarantee profits from them.** Markets are competitive, and the same indicators and liquidity patterns are visible to many traders.

### **Our mission**

Build a BTCUSDT scalping bot with these priorities:

1. **Protect the $100 first.** Survival matters more than trade frequency.
2. **Small, repeatable opportunities.** Capture modest moves when the expected profit exceeds fees and slippage.
3. **No unnecessary trades.** The bot must be comfortable doing nothing when conditions are poor.
4. **Smart risk management.** Dynamic stop-losses, take-profits, trailing stops and daily loss limits.
5. **Understand market behaviour.** Trend, ranges, liquidity sweeps, failed breakouts, support/resistance, volume and market structure.
6. **No leverage, no martingale, no revenge trading.**
7. **Prove it with historical backtesting and paper trading before risking real money.**

### **One important reality about $100**

**Our financial target**

# **$10/day**

An aspiration, not a guaranteed or assumed result.

$10 profit on $100 means a 10% daily return. That is exceptionally difficult to sustain. We should never make the bot chase that target by taking bad trades.

**Our first success metric**

Positive expectancy after trading fees, spread and slippage, with controlled drawdown across unseen historical data.

### **What I want this bot to become**

Not just another indicator bot that buys when RSI is low and sells when RSI is high.

I want a system that asks:

- What is the current BTC market regime?
- Is this a genuine breakout or a liquidity sweep?
- Where is the nearest meaningful support or resistance?
- Is there enough room for a profitable trade after costs?
- Where is the trade idea invalidated?
- Is the potential reward worth the risk?
- Should we trade, wait, or reject the setup?

**Our guiding principle: small capital, intelligent decisions, controlled risk, and no greed. but still make daily profit**

And bro, one promise from my side: I won't pretend a backtest is profitable just to make the project look impressive. If the strategy loses after fees, we'll find out, fix it, and test again. That's how we build something worth trusting.