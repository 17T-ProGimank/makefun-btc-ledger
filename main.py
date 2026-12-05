# BTC Ledger bot: Donchian breakout with a margin filter and a wide trailing stop.
#
# The idea, in one paragraph: the practice window (and crypto in general) spends most of
# its time chopping sideways and then moves hard in one direction for a few hours. Buying
# every small wiggle bleeds the 0.3% fee and whipsaws; buying nothing misses the move. So
# this bot only buys a real breakout: the close must beat the highest close of the last
# 48 candles (12 hours) by at least 1%, on an up candle. That filter fired zero times in
# the flat first half of the practice window and twice at the exact start of the final
# rally. It buys 50% of total holdings per asset, so the first two assets to break out
# take the whole book; a third can only enter if a slot frees up. It exits only when the
# trend genuinely breaks (close below the lowest close of the last 48 candles) or when
# the price falls 4% from the highest close since entry, and it stops opening new
# positions while estimated equity sits more than 3% below its peak.
#
# Everything is integer math on the pBTC strings (no floats, no randomness, no time, no
# network), so two runs on the same candles give byte-identical answers. The bot tracks
# its own fills exactly like the engine: an order fills at the open of the asset's next
# candle, and only when that candle closes exactly 15 minutes after the decision.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON line in per candle, one JSON decision out,
# in lockstep, until stdin closes.
#   in:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#   out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}  (N whole, 20..100)

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
START_PBTC = PBTC

# Strategy parameters (chosen on the practice window, then checked for robustness:
# brk_n 24 and 48 and exit_n 24 and 48 all give the same practice result, and the
# first half of the window produces no trades at all, so the filter is not tuned to
# one lucky step).
BRK_N = 48            # breakout lookback: highest close of the last 48 candles (12h)
BRK_MARGIN_BPS = 100  # close must beat that high by at least 1%
EXIT_N = 48           # exit lookback: close below the lowest close of the last 48
TRAIL_BPS = 400       # trailing stop: sell if close falls 4% under the peak since entry
BUY_PCT = 50          # size of each buy, percent of estimated total holdings
DD_GUARD_BPS = 300    # no new buys while equity is >3% below its peak


def _after_fee(x):
    return (x * 9970) // 10000


class Ledger:
    """The bot's own mirror of the engine's balances, so it can size buys and guard
    drawdowns. Updated only from fills it can prove happened (next line exactly one
    step later); anything else is treated as rejected and changes nothing."""

    def __init__(self):
        self.btc = START_PBTC
        self.qty = {}
        self.latest = {}
        self.peak_equity = START_PBTC
        self.pending_buy_spend = {}
        self.pending_sell_qty = {}

    def equity(self):
        e = self.btc
        for asset, q in self.qty.items():
            if q > 0:
                e += (q * self.latest[asset]) // PBTC
        return e


class AssetState:
    def __init__(self):
        self.closes = []
        self.held = False
        self.pending = None  # (side, t, amount) waiting for the next candle's open
        self.max_close = 0
        self.hold_steps = 0


LEDGER = Ledger()
STATES = {}


def _state(asset):
    st = STATES.get(asset)
    if st is None:
        st = AssetState()
        STATES[asset] = st
        LEDGER.qty.setdefault(asset, 0)
    return st


def _settle(st, asset, t, open_):
    """Settle the order decided on this asset's previous line: it filled at this
    candle's open only when this candle closes exactly one step later."""
    pend = st.pending
    st.pending = None
    if pend is None:
        return
    side, pt, amount = pend
    if t != pt + STEP_MS:
        # Rejected (no candle at the next step): balances unchanged.
        if side == "buy":
            LEDGER.pending_buy_spend.pop(asset, None)
        else:
            LEDGER.pending_sell_qty.pop(asset, None)
        return
    if side == "buy":
        q = (_after_fee(amount) * PBTC) // open_
        LEDGER.pending_buy_spend.pop(asset, None)
        if q > 0:
            LEDGER.btc -= amount
            LEDGER.qty[asset] = LEDGER.qty.get(asset, 0) + q
            st.held = True
            st.max_close = LEDGER.latest[asset]
            st.hold_steps = 0
    else:
        gross = (amount * open_) // PBTC
        LEDGER.btc += _after_fee(gross)
        LEDGER.qty[asset] = LEDGER.qty.get(asset, 0) - amount
        LEDGER.pending_sell_qty.pop(asset, None)
        if LEDGER.qty[asset] <= 0:
            st.held = False


def decide(line):
    hold = {"action": "hold"}
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return hold
    if not isinstance(c, dict):
        return hold
    asset, t = c.get("asset"), c.get("t")
    open_s, close_s = c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return hold
    if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
            and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
        return hold
    if len(open_s) > 20 or len(close_s) > 20:
        return hold
    open_, close = int(open_s), int(close_s)
    if open_ <= 0 or close <= 0:
        return hold

    st = _state(asset)
    LEDGER.latest[asset] = close
    _settle(st, asset, t, open_)

    closes = st.closes
    prev_close = closes[-1] if closes else None
    closes.append(close)
    if st.held:
        st.hold_steps += 1
        if close > st.max_close:
            st.max_close = close

    eq = LEDGER.equity()
    if eq > LEDGER.peak_equity:
        LEDGER.peak_equity = eq

    if len(closes) < BRK_N + 1:
        return hold

    if st.held and st.pending is None:
        trail_hit = (st.max_close > 0
                     and close * 10000 <= st.max_close * (10000 - TRAIL_BPS))
        # A genuine new 48-candle low: compare against the 48 closes *before* this
        # one, so a close that merely ties the running low does not exit.
        low = min(closes[-EXIT_N - 1:-1])
        if trail_hit or close < low:
            q = (eq * PBTC) // close
            q = min(q, LEDGER.qty.get(asset, 0))
            if q > 0:
                st.pending = ("sell", t, q)
                LEDGER.pending_sell_qty[asset] = q
                return {"action": "sell", "pct": 100}
        return hold

    if not st.held and st.pending is None:
        high = max(closes[-BRK_N - 1:-1])
        if close * 10000 <= high * (10000 + BRK_MARGIN_BPS):
            return hold
        if prev_close is not None and close <= prev_close:
            return hold
        if eq * 10000 < LEDGER.peak_equity * (10000 - DD_GUARD_BPS):
            return hold
        spend = (eq * BUY_PCT) // 100
        avail = LEDGER.btc - sum(LEDGER.pending_buy_spend.values())
        if spend <= 0 or spend > avail:
            return hold
        st.pending = ("buy", t, spend)
        LEDGER.pending_buy_spend[asset] = spend
        return {"action": "buy", "pct": BUY_PCT}

    return hold


def main():
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
