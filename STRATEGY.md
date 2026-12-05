# STRATEGY.md — BTC Ledger bot (round 1)

## Idea

Crypto spends most of a 72-hour window chopping sideways and then moves hard in one
direction for a few hours. Buying every small wiggle bleeds the 0.3% fee per trade and
whipsaws; buying nothing misses the move. So this bot trades only a **real breakout**:

- **Buy** an asset when its close beats the highest close of the last 48 candles
  (12 hours) by at least **1%**, on an up candle (close above the previous close).
  Size: **50% of estimated total holdings**, so the first two assets to break out take
  the whole book. At most one position per asset; a buy is skipped if the BTC needed
  is not free (pending buys count against the balance, exactly like the engine).
- **Sell** the whole position when the close makes a new 48-candle low (below the
  lowest close of the previous 48 candles) or when it falls **4%** below the highest
  close since entry (trailing stop).
- **Drawdown guard:** no new buys while estimated equity is more than **3%** below its
  peak.

No time-of-window or timestamp fitting anywhere: the rules use only the price history
an asset has shown so far, so they apply unchanged to the final window's different
data. Nothing in the bot knows the practice window's dates, steps, or prices.

## Bookkeeping

The bot mirrors the engine's balances itself, in exact integer arithmetic on the
pBTC strings (no floats anywhere): BTC balance, quantity per asset, latest close per
asset. An order fills at the next candle's open only when that candle closes exactly
15 minutes after the decision; otherwise it is treated as rejected and changes
nothing. That mirror is what sizes buys (`spend = floor(E × 50 / 100)`) and drives the
drawdown guard.

## Parameters

| Parameter | Value | Meaning |
|---|---|---|
| `BRK_N` | 48 | breakout lookback (candles) |
| `BRK_MARGIN_BPS` | 100 | close must beat the 48-candle high by ≥1% |
| `BUY_PCT` | 50 | buy size, % of estimated total holdings |
| `EXIT_N` | 48 | exit on a new 48-candle low |
| `TRAIL_BPS` | 400 | trailing stop, 4% under the peak since entry |
| `DD_GUARD_BPS` | 300 | stop new buys when equity is >3% under its peak |

## Practice-window results (local replay, exact engine, 1–4 Dec 2026, 288 steps)

| Run | Score (BTC) | Final BTC | Worst drawdown | Trades |
|---|---|---|---|---|
| Full window | **1.0501** | 1.0725 | 2.09% | 2 |
| First half (steps 1–144) | 1.0000 | 1.0000 | 0% | 0 |
| Second half (steps 145–288) | 1.0501 | 1.0725 | 2.09% | 2 |

For comparison on the same replay: hold scores 1.0000 with 0 trades (prize-ineligible);
the house momentum baseline scores 0.6209 (final 0.7880 BTC, 21.2% drawdown, 440
trades). The bot's two buys (ETH and RAY, 50% each) were decided at step 230 and
filled at step 231, at the start of the final rally, and were held to the end.

## Robustness

- The result is **not** tuned to one lucky parameter: `BRK_N` 24 and 48, and `EXIT_N`
  24 and 48, all give the identical practice score (1.0501, same 2 trades); the
  trailing stop at 400 bps and the drawdown guard never fire on practice, so they are
  pure downside protection for the final window, not fitted gains.
- The first half of the window produces **zero trades**: in a flat market the 1%
  margin filter stays silent instead of chopping. A plain SMA trend-follower and the
  house momentum bot both lost money in that half.
- Two runs of the bot on the same candles give byte-identical decision logs.

## Honest caveats

- **Practice ≠ final.** The final window (11–14 Dec) is different data. On practice
  the whole gain came from one rally in the last 12 hours; if the final window has no
  comparable rally, this bot may trade little or nothing and score near 1.0. If it
  rallies and then reverses hard, the 4% trail and the 48-candle-low exit are the only
  protection, and they are slow by design.
- **Concentration.** 50% sizing means the book rides the first two assets to break
  out; if those two are false breakouts in the final window, the loss is bounded by
  the trailing stop but the third asset cannot enter until a slot frees up.
- **What it does not do.** No dip-buying, no mean reversion, no rotation between
  assets during a rally, no prediction of which asset will move. The dev-board
  leaders (final BTC 1.13–1.40) compounded several legs per window; this bot takes
  one leg per asset and accepts the lower, sturdier number.
