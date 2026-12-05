# BTC Ledger bot

[![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/17T-ProGimank/makefun-btc-ledger/rank.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/17T-ProGimank/makefun-btc-ledger/reward.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the [BTC Ledger](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
competition on make.fun. It starts with 1 BTC of paper money and trades ETH, SOL and
RAY against BTC on 15-minute candles, paying a 0.3% fee per trade. Score is final BTC
times one minus the worst drawdown.

## How it trades

A Donchian breakout with a margin filter: it buys 50% of total holdings when an
asset's close beats its highest close of the last 48 candles (12 hours) by at least
1%, on an up candle. It sells the whole position on a new 48-candle low or a 4%
trailing stop, and it stops opening new positions while equity sits more than 3%
below its peak. All decisions are causal price-action rules — nothing is fitted to
the practice window's timestamps — and all arithmetic is exact integer math on the
pBTC price strings (stdlib only, deterministic).

Practice window (1–4 Dec 2026, local replay of the house engine): score **1.0501
BTC** (final 1.0725 BTC, worst drawdown 2.09%, 2 trades), versus 0.6209 for the house
momentum baseline. See [STRATEGY.md](STRATEGY.md) for the full write-up, split-half
results, and honest caveats.

## Run it

```
python3 main.py < candles.jsonl
```

One JSON candle line in, one JSON decision out, in lockstep, until stdin closes.

Referral code: `m4psg5rh` — https://make.fun/r/m4psg5rh
