#!/usr/bin/env python3
"""
BTC scalp bot for make.fun bounty
  "BTC scalp race on 1-minute bars: race a trading bot live for 4 hours"
  slug: btc-race-4h-20261201-1000
  Deadline: 2026-12-02 10:00 UTC / 18:00 CST

Long-only, unleveraged, paper money ($1,000 start), cbBTC/USDC, 1-minute bars.
Python 3.13 stdlib only. No network, no wall clock, no file access,
no randomness. Two runs on the same bars produce byte-identical replies.

PROTOCOL -- agent-fun/bars-replay/v1, verified against the official kit
(kit/btc-race-4h-20261201-1000-kit/: protocol.schema.json, sdk/makefun_bars.py,
RULES.txt). The v1/v2 bots used a RECONSTRUCTED protocol that the official
`grade-local` rejects (see IMPROVEMENT.md): they sent replies without
"type": "reply" and orders with a made-up "usd" field. This file is the
protocol-correct port of the v2 strategy:
  - stdin: newline-delimited JSON. "hello" once, then one "batch" per
    minute, then "done".
  - hello: seed (string), symbols[{symbol, mint, price_scale, qty_scale}],
    capital{quote, quote_scale, quote_units}, bar_interval, first_close_ms,
    caps{max_open_positions, max_orders_per_bar, max_weight_bps, shorts,
    leverage}, fees{fee_bps, slippage_bps, min_notional_quote_units},
    latency_bars, warmup_bars (optional). This competition: CBBTC,
    price_scale 5, qty_scale 8, quote_scale 6, $1,000 = 1,000,000,000
    quote units, fee 4 bps, slippage 2 bps, min notional $100
    (100,000,000 quote units), max 16 orders/reply, 1 open position.
  - batch: {"type": "batch", "seq", "t",
    "bars": [{"symbol", "t", "o", "h", "l", "c", "v",
              "o_depth": [...], "c_depth": [...]}],
    "fills": [{"client_id", "symbol", "side", "status", "reason",
               "decided_bar", "fill_bar", "price", "qty",
               "notional_quote_units", "fee_quote_units"}],
    "account": {"cash_quote_units", "positions": [{"symbol", "qty",
               "cost_quote_units"}], "equity_quote_units"}}.
    All amounts/prices are u64 DECIMAL STRINGS. Prices are integers at
    price_scale 5 (BTC $60,000 -> "6000000000"). Depths are USDC raw units.
  - stdout: exactly one JSON reply per batch:
    {"type": "reply", "seq": <seq>, "orders": [...]}.
    Buy:  {"side": "buy", "client_id": "o<n>", "symbol": "CBBTC",
           "notional_quote_units": "<int>", "max_slippage_bps": 100}
    Sell: {"side": "sell", "client_id": "o<n>", "symbol": "CBBTC",
           "qty": "<base units>", "max_slippage_bps": 100}
    A buy spends notional_quote_units; a sell names a quantity of BTC in
    base units (qty_scale 8). One order fills at the NEXT bar's open,
    moved by 2 bps slippage + 4 bps fee + constant-product impact
    against that bar's open depth (~1.3 bps per $100 at dev depth).
  - A sell must be worth >= $100 at the latest close unless it empties
    the position (below_min_notional). See the sell-all fallback below.
  - Orders decided on a warm-up batch (seq < warmup_bars) are rejected;
    this bot sends none while warming up. Orders on the last batch are
    rejected (after_end); harmless, so no special-casing.
  - Exit 0 on "done".

Strategy -- tranche scalp (v8v parameters, see IMPROVEMENT_V8.md):
  v8v = v7a ($110 tranches) + per-tranche hard stop (no sell-all) +
  TP 120 bps + time stop 150 bars. Official dev replay +$14.08.

Strategy -- tranche scalp (v4 parameters, see IMPROVEMENT_V4.md):
  The race needs >= 20 trades of >= $100 in 4 hours (240 bars), while
  the dev gate needs net PnL > $0 after ~15 bps round-trip costs on a
  $100 tranche. Full-size flips cannot do both: they trade 1-4 times
  a day. So the bot scales in and out in $100 tranches (max 10,
  $1,000 total), one order per batch, 1-bar cooldown between orders.
  Each tranche is an independent scalp; the count of trades is the
  count of tranche orders, while the exposure stays <= $1,000.

  v4 parameters (v3 plus two changes, both measured with
  `grade-local` on the OFFICIAL dev window and on synthetic windows):
  buy spacing 3 -> 2 bars, trailing arm/giveback 35/20 -> 30/15 bps.
    TP 100 bps, hard stop -70 bps, trailing arm 30 / giveback 15 bps,
    dip 110 bps (dormant: never fired on the dev window or any
    synthetic window -- the joint conditions almost never coincide),
    time stop 90 bars, min bars between buys 3, momentum RSI 45-80,
    5-min return >= -5 bps, vol 3-50 bps (20-bar mean |1-min return|),
    30-bar mean / 30-bar-high breakout / 30-min regime window.
    Buy spacing 2 bars (was 3): the trade-count floor fix — cold
    240-bar slices go from 18-29 trades (v3) to 22-37 (v4).
    Trailing 30/15 (was 35/20): locks winners slightly sooner; on the
    official dev window it more than pays for the extra spacing-2
    trades (dev +$6.24 -> +$7.56). See IMPROVEMENT_V4.md.
    The 30-bar windows (not 60) matter twice: the real market moves
    on a ~5 bps/min scale, so 30-bar signals respond faster, and the
    indicator warm-up is 31 bars instead of 61 -- a quarter of the
    240-bar race window is no longer dead. The v1/v2 trend-break
    sell-all exit was REMOVED (it lost -$13.56 gross on the dev
    window, see IMPROVEMENT.md).

  Entry (per tranche, while tranches < 10 and cash >= $100):
    A) Momentum: close above EMA21, EMA9 above EMA21,
       5-min return >= -5 bps, 15-min return > 0, RSI(14) 45-80,
       20-bar mean |1-min return| 3-50 bps, 30-min return > 0.
       A 5-min return >= +40 bps is a spike: TP 140 bps.
    B) Breakout: close >= 5 bps above the prior 30-bar high,
       15-min return > 0, RSI 45-80, 30-min return > 0, TP 100 bps.
    C) Deep-dip snapback: close >= 110 bps below the 30-bar mean,
       close above the previous close, RSI < 45, 5-min return > 0 bps,
       30-min return > -100 bps (do not catch a falling knife).
  Exit (per tranche, FIFO):
    - Take profit: tranche up >= its TP (100, or 140 on spikes).
    - Trailing: tranche up >= +35 bps, then -20 bps from its peak.
    - Hard stop (whole position): close <= average entry -70 bps.
    - Time stop: tranche held >= 90 bars.
    - Kill switch: 8% equity drawdown from peak -> sell all, stop.
  Min-notional fallback: a per-tranche sell is only sent when that
  tranche is worth >= $100 at the latest close; if it is worth less
  (a time-stop exit at a loss), the bot sells the WHOLE position
  instead, which empties it and is exempt from the minimum.
  All thresholds are in basis points (1 bp = 0.01%).

  Unit conventions in this file: prices are ints at price_scale 5;
  money is ints in quote units (micro-USDC, 1 USDC = 1,000,000);
  BTC quantities are ints in base units (1 BTC = 100,000,000).
  value(qty, price) = qty * price // 10**7 quote units.
"""

import json
import sys

SYMBOL = "CBBTC"

EMA_FAST = 3
EMA_SLOW = 12
MEAN_WIN = 40
REGIME_WIN = 30
RSI_WIN = 14
VOL_WIN = 20

MOM_5MIN_BPS = -5
MOM_MIN_BARS_BETWEEN_BUYS = 2
RSI_MOM_LO = 45
RSI_MOM_HI = 80
VOL_MIN_BPS = 3
VOL_MAX_BPS = 50
BREAKOUT_BPS = 5
BREAKOUT_WIN = 30
REGIME_60_MIN_BPS = 0

DIP_BPS = 110
DIP_RSI_HI = 45
DIP_5MIN_MIN_BPS = 0
DIP_REGIME_MIN_BPS = -100

TRANCHE_UNITS = 110_000_000  # $110 buy notional: worth $109.56 after the 4bp buy fee, so per-tranche sells clear the $100 min-notional down to -872 bps instead of +40 bps (v4 bug: $100 tranche is worth $99.60 at entry, so every exit below +40bps liquidated the WHOLE position via the min-notional fallback)
MAX_TRANCHES = 10
TP_BPS = 160
TP_SPIKE_BPS = 140
TRAIL_ARM_BPS = 30
TRAIL_GIVEBACK_BPS = 15
STOP_BPS = 70
TIME_STOP_BARS = 150
COOLDOWN_BARS = 1
KILL_DD_BPS = 800
MAX_SLIPPAGE_BPS = 100

MIN_NOTIONAL_UNITS = 100_000_000  # $100, from hello.fees (overridden by hello)


def _bps(numer, denom):
    if denom == 0:
        return 0
    return (numer * 10000) // denom


class Bot:
    def __init__(self):
        # hello-derived scales (defaults = this competition's)
        self.price_scale = 5
        self.qty_scale = 8
        self.quote_scale = 6
        self.min_notional = MIN_NOTIONAL_UNITS
        self.warmup_bars = 0
        self.start_units = 1_000_000_000
        # strategy state
        self.closes = []
        self.ema_fast = None
        self.ema_slow = None
        self.gains = []
        self.losses = []
        self.tranches = []  # dicts: entry_price, qty, bar, peak_price, tp_bps
        self.peak_equity = 0
        self.killed = False
        self.cooldown_until = -1
        self.last_buy_bar = -100
        self.pending_tp_bps = TP_BPS
        self.bar_index = -1
        self.next_client = 1

    # -- hello ---------------------------------------------------------
    def on_hello(self, msg):
        syms = msg.get("symbols") or []
        for s in syms:
            if s.get("symbol") == SYMBOL:
                self.price_scale = int(s.get("price_scale", 5))
                self.qty_scale = int(s.get("qty_scale", 8))
        cap = msg.get("capital") or {}
        self.quote_scale = int(cap.get("quote_scale", 6))
        if cap.get("quote_units") is not None:
            self.start_units = int(cap["quote_units"])
        fees = msg.get("fees") or {}
        if fees.get("min_notional_quote_units") is not None:
            self.min_notional = int(fees["min_notional_quote_units"])
        self.warmup_bars = int(msg.get("warmup_bars") or 0)
        self.peak_equity = self.start_units

    # -- unit helpers --------------------------------------------------
    def value_units(self, qty, price):
        """Quote units a qty of BTC is worth at price (both ints)."""
        return qty * price * (10 ** self.quote_scale) // (
            10 ** (self.qty_scale + self.price_scale))

    # -- indicators ----------------------------------------------------
    def _rsi(self):
        if len(self.gains) < RSI_WIN:
            return 50
        g = sum(self.gains[-RSI_WIN:])
        l = sum(self.losses[-RSI_WIN:])
        if l == 0:
            return 100 if g > 0 else 50
        if g == 0:
            return 0
        return 100 - (100 * l) // (g + l)

    def _mean(self, n):
        w = self.closes[-n:]
        return sum(w) // len(w)

    def _ret_bps(self, n):
        if len(self.closes) <= n:
            return 0
        return _bps(self.closes[-1] - self.closes[-1 - n], self.closes[-1 - n])

    def _vol_bps(self):
        if len(self.closes) < 2:
            return 0
        w = self.closes[-(VOL_WIN + 1):]
        total = 0
        for i in range(1, len(w)):
            total += abs(_bps(w[i] - w[i - 1], w[i - 1]))
        return total // max(1, len(w) - 1)

    def _avg_entry(self):
        if not self.tranches:
            return 0
        tot_q = sum(t["qty"] for t in self.tranches)
        if tot_q <= 0:
            return 0
        return int(sum(t["entry_price"] * t["qty"]
                       for t in self.tranches) / tot_q)

    # -- orders --------------------------------------------------------
    def _buy(self):
        cid = "o%d" % self.next_client
        self.next_client += 1
        return {"side": "buy", "client_id": cid, "symbol": SYMBOL,
                "notional_quote_units": str(TRANCHE_UNITS),
                "max_slippage_bps": MAX_SLIPPAGE_BPS}

    def _sell_qty(self, qty):
        cid = "o%d" % self.next_client
        self.next_client += 1
        return {"side": "sell", "client_id": cid, "symbol": SYMBOL,
                "qty": str(int(qty)),
                "max_slippage_bps": MAX_SLIPPAGE_BPS}

    # -- decision ------------------------------------------------------
    def decide(self, close, cash, position_qty, equity):
        """Return a list of 0 or 1 orders for this batch."""
        self.bar_index += 1
        idx = self.bar_index

        if equity and equity > self.peak_equity:
            self.peak_equity = equity
        if equity and self.peak_equity:
            dd = _bps(self.peak_equity - equity, self.peak_equity)
            if dd >= KILL_DD_BPS:
                self.killed = True
                if position_qty > 0:
                    return [self._sell_qty(position_qty)]
                return []

        if self.closes:
            prev = self.closes[-1]
            diff = close - prev
            self.gains.append(diff if diff > 0 else 0)
            self.losses.append(-diff if diff < 0 else 0)
        self.closes.append(close)

        af = 2.0 / (EMA_FAST + 1)
        asl = 2.0 / (EMA_SLOW + 1)
        if self.ema_fast is None:
            self.ema_fast = float(close)
            self.ema_slow = float(close)
        else:
            self.ema_fast = af * close + (1.0 - af) * self.ema_fast
            self.ema_slow = asl * close + (1.0 - asl) * self.ema_slow

        if self.killed:
            return []
        if idx < self.cooldown_until:
            return []
        if len(self.closes) < max(MEAN_WIN, REGIME_WIN) + 1:
            return []

        rsi = self._rsi()
        mean60 = self._mean(MEAN_WIN)
        ret5 = self._ret_bps(5)
        ret15 = self._ret_bps(15)
        ret60 = self._ret_bps(REGIME_WIN)
        vol = self._vol_bps()

        for t in self.tranches:
            if close > t["peak_price"]:
                t["peak_price"] = close

        def sell_all():
            if position_qty > 0:
                return [self._sell_qty(position_qty)]
            return []

        def sell_tranche(t):
            # Min-notional rule: a sell worth < $100 is rejected unless it
            # empties the position, so fall back to selling everything.
            if self.value_units(t["qty"], close) < self.min_notional:
                return sell_all()
            return [self._sell_qty(t["qty"])]

        # ---- exits first ----
        if self.tranches:
            # per-tranche hard stop (v8): a $110 tranche at -70bps is still
            # worth ~$109 > $100 min-notional, so sell just that tranche
            # instead of liquidating the whole book (v4/v7a sell-all leak).
            pass
            # NOTE: the v1/v2 trend-break exit (sell all when close < EMA21
            # and 5-min return < -20 bps) was REMOVED in v3. On the official
            # dev window it was the biggest leak: 49 tranches closed by
            # sell-all exits for -$13.56 gross, mostly trend-breaks firing
            # on small wobbles in an up-trending window and dumping
            # tranches that would have recovered. The hard stop (-70 bps
            # vs average entry), the per-tranche trailing/time stops and
            # the 8% kill switch remain as exits. See IMPROVEMENT.md.
            for t in list(self.tranches):
                pnl = _bps(close - t["entry_price"], t["entry_price"])
                if pnl <= -STOP_BPS:
                    return sell_tranche(t)
                giveback = (_bps(t["peak_price"] - close, t["peak_price"])
                            if t["peak_price"] else 0)
                if pnl >= t.get("tp_bps", TP_BPS):
                    return sell_tranche(t)
                if pnl >= TRAIL_ARM_BPS and giveback >= TRAIL_GIVEBACK_BPS:
                    return sell_tranche(t)
                if idx - t["bar"] >= TIME_STOP_BARS:
                    return sell_tranche(t)

        # ---- entries ----
        if len(self.tranches) < MAX_TRANCHES and cash >= TRANCHE_UNITS:
            mom = (close > self.ema_slow
                   and self.ema_fast > self.ema_slow
                   and ret5 >= MOM_5MIN_BPS
                   and ret15 > 0
                   and RSI_MOM_LO <= rsi <= RSI_MOM_HI
                   and VOL_MIN_BPS <= vol <= VOL_MAX_BPS
                   and ret60 > REGIME_60_MIN_BPS
                   and idx - self.last_buy_bar >= MOM_MIN_BARS_BETWEEN_BUYS)
            prior_high = (max(self.closes[-BREAKOUT_WIN - 1:-1])
                          if len(self.closes) > BREAKOUT_WIN else 0)
            breakout = (prior_high > 0
                        and _bps(close - prior_high, prior_high) >= BREAKOUT_BPS
                        and ret15 > 0 and RSI_MOM_LO <= rsi <= RSI_MOM_HI
                        and ret60 > REGIME_60_MIN_BPS
                        and idx - self.last_buy_bar >= MOM_MIN_BARS_BETWEEN_BUYS)
            dip = _bps(mean60 - close, mean60)
            snap = (dip >= DIP_BPS
                    and close > self.closes[-2]
                    and rsi < DIP_RSI_HI
                    and ret5 > DIP_5MIN_MIN_BPS
                    and ret60 > DIP_REGIME_MIN_BPS)
            if mom or snap or breakout:
                if snap or breakout:
                    self.pending_tp_bps = TP_BPS
                elif ret5 >= 40:
                    self.pending_tp_bps = TP_SPIKE_BPS
                else:
                    self.pending_tp_bps = TP_BPS
                return [self._buy()]
        return []

    # -- batch ---------------------------------------------------------
    def on_batch(self, msg):
        seq = msg.get("seq", 0)
        bars = msg.get("bars") or []
        bar = None
        for b in bars:
            if b.get("symbol") == SYMBOL:
                bar = b
                break
        if bar is None:
            return {"type": "reply", "seq": seq, "orders": []}
        close = int(bar["c"])

        account = msg.get("account") or {}
        cash = int(account.get("cash_quote_units", "0"))
        equity = int(account.get("equity_quote_units", "0"))
        position_qty = 0
        for p in account.get("positions") or []:
            if p.get("symbol") == SYMBOL:
                position_qty = int(p.get("qty", "0"))

        # Fold in this batch's fills (orders decided on the previous
        # batch, filled at this bar's open) to track tranches.
        for f in msg.get("fills") or []:
            if f.get("status") != "filled":
                continue
            if f.get("symbol") != SYMBOL:
                continue
            fprice = int(f.get("price", "0"))
            fqty = int(f.get("qty", "0"))
            if fqty <= 0 or fprice <= 0:
                continue
            if f.get("side") == "buy":
                self.tranches.append({"entry_price": fprice, "qty": fqty,
                                      "bar": self.bar_index,
                                      "peak_price": fprice,
                                      "tp_bps": self.pending_tp_bps})
            elif f.get("side") == "sell":
                remaining = fqty
                kept = []
                for t in self.tranches:
                    if remaining <= 0:
                        kept.append(t)
                    elif t["qty"] <= remaining:
                        remaining -= t["qty"]
                    else:
                        t = dict(t)
                        t["qty"] -= remaining
                        remaining = 0
                        kept.append(t)
                self.tranches = kept

        if self.warmup_bars and seq < self.warmup_bars:
            # Still record the bar for indicators, but send no orders:
            # warm-up orders are rejected by the harness.
            self.decide(close, cash, position_qty, equity)
            return {"type": "reply", "seq": seq, "orders": []}

        orders = self.decide(close, cash, position_qty, equity)
        if orders:
            if orders[0]["side"] == "buy":
                self.last_buy_bar = self.bar_index
            self.cooldown_until = self.bar_index + COOLDOWN_BARS
        return {"type": "reply", "seq": seq, "orders": orders}


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin.buffer:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except ValueError:
            print("bad json line", file=sys.stderr)
            raise
        if not isinstance(msg, dict):
            raise ValueError("harness line is not a JSON object")
        mtype = msg.get("type")
        if mtype == "done":
            return 0
        if mtype == "hello":
            if msg.get("protocol") != "agent-fun/bars-replay/v1":
                raise ValueError("unexpected protocol: %r"
                                 % (msg.get("protocol"),))
            bot.on_hello(msg)
            continue
        if mtype == "batch":
            reply = bot.on_batch(msg)
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
            continue
        raise ValueError("unknown harness message type: %r" % (mtype,))
    raise ValueError("input ended before done")


if __name__ == "__main__":
    raise SystemExit(main())
