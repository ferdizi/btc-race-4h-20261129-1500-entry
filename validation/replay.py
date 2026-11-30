"""Exact replay of the bars-replay/v1 engine for btc-race-4h-20261129-1500.

Reimplements sim/bars/engine.ts fill math in Python integers (truncating
division, same as BigInt `/` on non-negative values) and drives the REAL
main.py on_batch through the REAL vendor shim (BarsState). Used for fast
parameter search + split/walk-forward validation. The official numbers come
from grade-local --driver process afterwards; this replay is trusted only
once its full-dev PnL/trades/DD match grade-local exactly.

Usage:
  python3 validation/replay.py --mode full            # full 1440-bar dev window
  python3 validation/replay.py --mode split           # first 12h vs last 12h
  python3 validation/replay.py --mode walk             # 20 x 4h blocks, step 1h
  python3 validation/replay.py --mode stats            # indicator distributions
  python3 validation/replay.py --mode full --params '{"k": 1}'   # param override
"""
import argparse
import gzip
import importlib.util
import json
import math
import os
import sys
from math import gcd

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.dirname(HERE)
KIT = os.path.expanduser(
    "~/workspace/makefun/btc-race-4h-20261129-1500-kit/btc-race-4h-20261129-1500-kit"
)
BARS = os.path.join(KIT, "dataset/bars/CBBTC.ndjson.gz")

BPS = 10_000
FEE_BPS = 4
SLIP_BPS = 2
QUOTE_SCALE = 6
PRICE_SCALE = 5
QTY_SCALE = 8
MIN_NOTIONAL = 100_000_000  # $100 in quote units
START_CASH = 1_000_000_000  # $1000 in quote units
MAX_ORDERS = 16
MAX_WEIGHT_BPS = 10_000
MAX_POSITIONS = 1


def load_bars():
    bars = []
    with gzip.open(BARS, "rt") as f:
        for line in f:
            b = json.loads(line)
            bars.append(
                {
                    "t": int(b["t"]),
                    "o": int(b["o"]),
                    "h": int(b["h"]),
                    "l": int(b["l"]),
                    "c": int(b["c"]),
                    "o_depth": [int(d) for d in b["o_depth"]],
                    "c_depth": [int(d) for d in b["c_depth"]],
                }
            )
    return bars


class BarsPool:
    """Exact port of sim/bars/engine.ts BarsPool (integer arithmetic)."""

    def __init__(self, yn, yd, kn, kd, unit=10**6):
        g = gcd(yn, yd)
        self.yn, self.yd = yn // g, yd // g
        self.kn, self.kd = kn, kd
        self.unit = unit

    @staticmethod
    def of(depth, quote_scale=QUOTE_SCALE):
        d = [x * 10**quote_scale for x in depth]
        prod = 1
        for x in d:
            prod *= x
        total = 0
        for i in range(len(d)):
            other = 1
            for j, x in enumerate(d):
                if j != i:
                    other *= x
            total += other
        g = gcd(prod, total)
        yn, yd = prod // g, total // g
        return BarsPool(yn, yd, yn * yn, yd * yd)

    def buy(self, spend):
        yn2 = self.yn + spend * self.unit * self.yd
        num = self.yn * yn2 * self.kd
        den = self.yd * self.yd * self.kn
        return num, den, BarsPool(yn2, self.yd, self.kn, self.kd, self.unit)

    def sell(self, value):
        t = self.kn * self.yd + value * self.unit * self.yn * self.kd
        num = t * self.yd
        den = self.kd * self.yn * self.yn
        return num, den, BarsPool(self.kn * self.yn, t, self.kn, self.kd, self.unit)


def value(qty, price):
    return qty * price * 10**QUOTE_SCALE // 10 ** (QTY_SCALE + PRICE_SCALE)


def buy_fill(notional, open_price, pool):
    spend = notional * (BPS - FEE_BPS) // BPS
    num, den, after = pool.buy(spend)
    price = open_price * (BPS + SLIP_BPS) * num // (BPS * den)
    qty = spend * 10 ** (QTY_SCALE + PRICE_SCALE) // (price * 10**QUOTE_SCALE)
    return {"price": price, "spend": spend, "fee": notional - spend, "qty": qty, "after": after}


def sell_fill(qty, open_price, pool):
    v = value(qty, open_price)
    num, den, after = pool.sell(v)
    slipped = open_price * (BPS - SLIP_BPS) * den // (BPS * num)
    price = slipped if slipped >= 1 else 1
    gross = value(qty, price)
    proceeds = gross * (BPS - FEE_BPS) // BPS
    return {"price": price, "gross": gross, "fee": gross - proceeds, "proceeds": proceeds, "after": after}


def make_hello(bars):
    return {
        "type": "hello",
        "protocol": "agent-fun/bars-replay/v1",
        "seed": "1",
        "symbols": [
            {
                "symbol": "CBBTC",
                "mint": "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij",
                "price_scale": PRICE_SCALE,
                "qty_scale": QTY_SCALE,
            }
        ],
        "capital": {"quote": "USDC", "quote_scale": QUOTE_SCALE, "quote_units": str(START_CASH)},
        "bar_interval": "1m",
        "first_close_ms": bars[0]["t"],
        "caps": {
            "max_open_positions": MAX_POSITIONS,
            "max_orders_per_bar": MAX_ORDERS,
            "max_weight_bps": MAX_WEIGHT_BPS,
            "shorts": False,
            "leverage": False,
        },
        "fees": {
            "fee_bps": FEE_BPS,
            "slippage_bps": SLIP_BPS,
            "min_notional_quote_units": str(MIN_NOTIONAL),
        },
    }


def load_main(params=None):
    sys.path.insert(0, ENTRY)
    spec = importlib.util.spec_from_file_location("btc4h_main", os.path.join(ENTRY, "main.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if params:
        mod.PARAMS.update(params)
    sys.path.insert(0, os.path.join(ENTRY, "vendor"))
    import makefun_bars

    return mod, makefun_bars


def run_window(bars, params=None):
    """Replay bars through the real main.py on_batch. Returns metrics dict."""
    mod, makefun_bars = load_main(params)
    hello = make_hello(bars)
    state = makefun_bars.BarsState(hello)
    n = len(bars)
    cash = START_CASH
    qty = 0
    cost = 0
    trades = 0
    fees = 0
    rejected = []
    equity_points = [START_CASH]
    pending = []  # (order dict, decided_close, seq, index)
    for k, bar in enumerate(bars):
        # Resolve pending orders at this bar's open, in reply order.
        fills = []
        pools = {}
        for (order, decided_close, seq, index) in pending:
            pool = pools.get("CBBTC")
            if pool is None:
                pool = BarsPool.of(bar["o_depth"])
                pools["CBBTC"] = pool
            if order["side"] == "buy":
                f = buy_fill(int(order["notional_quote_units"]), bar["o"], pool)
                if f["price"] * BPS > decided_close * (BPS + int(order["max_slippage_bps"])):
                    rejected.append((seq, index, "max_slippage"))
                    fills.append({**_fill_base(order, seq, index), "status": "rejected", "reason": "max_slippage"})
                    continue
                if f["qty"] == 0:
                    rejected.append((seq, index, "zero_amount"))
                    fills.append({**_fill_base(order, seq, index), "status": "rejected", "reason": "zero_amount"})
                    continue
                pools["CBBTC"] = f["after"]
                cash -= int(order["notional_quote_units"])
                qty += f["qty"]
                cost += int(order["notional_quote_units"])
                trades += 1
                fees += f["fee"]
                fills.append(
                    {**_fill_base(order, seq, index), "status": "filled", "price": str(f["price"]),
                     "qty": str(f["qty"]), "notional_quote_units": order["notional_quote_units"],
                     "fee_quote_units": str(f["fee"])}
                )
            else:
                f = sell_fill(int(order["qty"]), bar["o"], pool)
                if f["price"] * BPS < decided_close * (BPS - int(order["max_slippage_bps"])):
                    rejected.append((seq, index, "max_slippage"))
                    fills.append({**_fill_base(order, seq, index), "status": "rejected", "reason": "max_slippage"})
                    continue
                pools["CBBTC"] = f["after"]
                cash += f["proceeds"]
                cost = cost * (qty - int(order["qty"])) // qty if qty else 0
                qty -= int(order["qty"])
                trades += 1
                fees += f["fee"]
                fills.append(
                    {**_fill_base(order, seq, index), "status": "filled", "price": str(f["price"]),
                     "qty": order["qty"], "notional_quote_units": str(f["proceeds"]),
                     "fee_quote_units": str(f["fee"])}
                )
        pending = []
        # Build batch (wire form) + account, exactly as the engine does.
        equity = cash + value(qty, bar["c"])
        account = {
            "cash_quote_units": str(cash),
            "positions": (
                [{"symbol": "CBBTC", "qty": str(qty), "cost_quote_units": str(cost)}] if qty else []
            ),
            "equity_quote_units": str(equity),
        }
        wire_bar = {
            "symbol": "CBBTC", "t": bar["t"], "o": str(bar["o"]), "h": str(bar["h"]),
            "l": str(bar["l"]), "c": str(bar["c"]), "v": None,
            "o_depth": [str(d) for d in bar["o_depth"]],
            "c_depth": [str(d) for d in bar["c_depth"]],
        }
        batch = {"type": "batch", "seq": k, "t": bar["t"], "bars": [wire_bar], "fills": fills, "account": account}
        state.apply_batch(batch)
        equity_points.append(equity)
        # Bot decides.
        orders = state.to_orders(mod.on_batch(state, batch))
        # Decision checks (engine order).
        is_last = k == n - 1
        buys = 0
        bought = 0
        held_value = value(qty, bar["c"])
        open_syms = {"CBBTC"} if qty > 0 else set()
        for index, order in enumerate(orders):
            decided_close = bar["c"]
            if index >= MAX_ORDERS:
                rejected.append((k, index, "max_orders_per_bar"))
                continue
            if is_last:
                rejected.append((k, index, "after_end"))
                continue
            if order["side"] == "buy":
                amount = int(order["notional_quote_units"])
                cash_left = cash - buys
                if amount == 0:
                    rejected.append((k, index, "insufficient_cash" if cash_left <= 0 else "max_weight"))
                    continue
                if amount < MIN_NOTIONAL:
                    rejected.append((k, index, "below_min_notional"))
                    continue
                if amount > cash_left:
                    rejected.append((k, index, "insufficient_cash"))
                    continue
                if "CBBTC" not in open_syms and len(open_syms) >= MAX_POSITIONS:
                    rejected.append((k, index, "max_open_positions"))
                    continue
                if (held_value + bought + amount) * BPS > MAX_WEIGHT_BPS * equity:
                    rejected.append((k, index, "max_weight"))
                    continue
                buys += amount
                bought += amount
                open_syms.add("CBBTC")
                pending.append((order, decided_close, k, index))
            else:
                amount = int(order["qty"])
                if amount == 0 or amount > qty:
                    rejected.append((k, index, "insufficient_position"))
                    continue
                if amount != qty and value(amount, bar["c"]) < MIN_NOTIONAL:
                    rejected.append((k, index, "below_min_notional"))
                    continue
                pending.append((order, decided_close, k, index))
    # Flatten at the end: sell all at last close vs c_depth.
    if qty:
        pool = BarsPool.of(bars[-1]["c_depth"])
        f = sell_fill(qty, bars[-1]["c"], pool)
        cash += f["proceeds"]
        fees += f["fee"]
        qty = 0
    equity_points.append(cash)
    pnl = cash - START_CASH
    peak = equity_points[0]
    max_dd = 0
    for e in equity_points:
        peak = max(peak, e)
        dd = (peak - e) * 10_000 // peak if peak else 0
        max_dd = max(max_dd, dd)
    return {
        "pnl_usd": pnl / 1e6,
        "pnl_micro": pnl,
        "trades": trades,
        "fees_usd": fees / 1e6,
        "max_dd_bps": max_dd,
        "rejected": rejected,
        "final_cash_usd": cash / 1e6,
    }


def _fill_base(order, seq, index):
    # The engine strips kind/seq/index/rejected_at/position_before_qty/
    # cash_after_quote_units before delivering a fill (record() in
    # sim/bars/engine.ts) — the wire fill carries none of them.
    return {
        "client_id": order["client_id"],
        "symbol": order["symbol"],
        "side": order["side"],
        "decided_bar": 0,
        "fill_bar": 0,
        "price": "0",
        "qty": "0",
        "notional_quote_units": "0",
        "fee_quote_units": "0",
    }


def stats(bars):
    closes = [b["c"] for b in bars]
    rets = [(closes[i] - closes[i - 1]) / closes[i - 1] * 10_000 for i in range(1, len(closes))]
    print(f"bars={len(bars)} first=${closes[0]/1e5:.2f} last=${closes[-1]/1e5:.2f}")
    print(f"1m return bps: mean={sum(rets)/len(rets):+.3f} sd={(sum((r-sum(rets)/len(rets))**2 for r in rets)/len(rets))**.5:.2f} "
          f"min={min(rets):+.1f} max={max(rets):+.1f} flat={sum(1 for r in rets if r==0)/len(rets)*100:.1f}%")
    # EMA gap distributions (EMA12-EMA48 in bps), 60-bar returns.
    def ema(series, span):
        k = 2 / (span + 1)
        out = []
        v = None
        warm = []
        for x in series:
            if v is None:
                warm.append(x)
                if len(warm) == span:
                    v = sum(warm) / span
                out.append(v)
            else:
                v += k * (x - v)
                out.append(v)
        return out

    f12 = ema(closes, 12)
    s48 = ema(closes, 48)
    gaps = [((f12[i] - s48[i]) / s48[i] * 10_000) for i in range(48, len(closes)) if f12[i] and s48[i]]
    gaps_sorted = sorted(gaps)
    def pct(p):
        return gaps_sorted[int(p * len(gaps_sorted))]
    print(f"EMA12-EMA48 gap bps: p10={pct(.1):+.2f} p25={pct(.25):+.2f} p50={pct(.5):+.2f} "
          f"p75={pct(.75):+.2f} p90={pct(.9):+.2f} p95={pct(.95):+.2f} max={max(gaps):+.2f} min={min(gaps):+.2f}")
    r60 = [((closes[i] - closes[i - 60]) / closes[i - 60] * 10_000) for i in range(60, len(closes))]
    r60s = sorted(r60)
    print(f"60-bar return bps: p10={r60s[int(.1*len(r60s))]:+.1f} p25={r60s[int(.25*len(r60s))]:+.1f} "
          f"p50={r60s[int(.5*len(r60s))]:+.1f} p75={r60s[int(.75*len(r60s))]:+.1f} p90={r60s[int(.9*len(r60s))]:+.1f}")
    # 4h block returns (240 bars, step 60)
    print("4h block returns % (start idx: ret):")
    for s in range(0, 1440 - 240 + 1, 60):
        r = (closes[s + 239] - closes[s]) / closes[s] * 100
        print(f"  {s:5d}: {r:+.2f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["full", "split", "walk", "stats", "slice"], default="full")
    ap.add_argument("--params", default=None)
    ap.add_argument("--slice", default=None, help="start:end bar indices")
    args = ap.parse_args()
    bars = load_bars()
    params = json.loads(args.params) if args.params else None
    if args.mode == "stats":
        stats(bars)
        return
    if args.mode == "slice":
        a, b = (int(x) for x in args.slice.split(":"))
        m = run_window(bars[a:b], params)
        print(f"slice[{a}:{b}]: PnL=${m['pnl_usd']:+.2f} trades={m['trades']} fees=${m['fees_usd']:.2f} "
              f"maxDD={m['max_dd_bps']/100:.2f}% rejected={len(m['rejected'])} {m['rejected'][:3]}")
        return
    if args.mode == "full":
        m = run_window(bars, params)
        print(f"FULL dev: PnL=${m['pnl_usd']:+.2f} trades={m['trades']} fees=${m['fees_usd']:.2f} "
              f"maxDD={m['max_dd_bps']/100:.2f}% rejected={len(m['rejected'])} {m['rejected'][:5]}")
        return
    if args.mode == "split":
        for name, sl in (("first12h", bars[:720]), ("last12h", bars[720:])):
            m = run_window(sl, params)
            print(f"{name}: PnL=${m['pnl_usd']:+.2f} trades={m['trades']} fees=${m['fees_usd']:.2f} "
                  f"maxDD={m['max_dd_bps']/100:.2f}% rejected={len(m['rejected'])}")
        return
    if args.mode == "walk":
        pos = 0
        pnls = []
        for s in range(0, 1440 - 240 + 1, 60):
            m = run_window(bars[s:s + 240], params)
            ok = m["pnl_usd"] > 0 and m["trades"] >= 20 and m["max_dd_bps"] < 1000
            pos += 1 if m["pnl_usd"] > 0 else 0
            pnls.append(m["pnl_usd"])
            print(f"block@{s:5d}: PnL=${m['pnl_usd']:+7.2f} trades={m['trades']:3d} "
                  f"DD={m['max_dd_bps']/100:5.2f}% {'OK' if ok else 'FAIL'}")
        print(f"walk: positive {pos}/20 blocks ({pos/20*100:.0f}%), mean PnL=${sum(pnls)/len(pnls):+.2f}, "
              f"min=${min(pnls):+.2f} max=${max(pnls):+.2f}")


if __name__ == "__main__":
    main()
