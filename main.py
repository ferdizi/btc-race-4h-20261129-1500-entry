"""BTC scalp race bot (make.fun btc-race-4h-20261129-1500): trend-capture, long-only.

Strategy (from RESEARCH.md, validated on the dev window split):
- Detect the window's trend with an EMA fast/slow gap (bps) plus a 60-bar
  momentum filter; scale into the trend one $100 tranche at a time, only after
  the signal holds for CONFIRM consecutive bars (kills 1-minute noise whipsaw).
- Scale out the same way when the trend turns down; hold through chop.
- Guardrail backstop: if fewer than 20 filled trades by bar 180, churn $100
  round trips (one trade per bar, alternating buy/sell) until 20 are reached.
  The backstop fires at most once per run and stops the moment 20 is hit, so
  its cost is bounded at ~10 x $0.13 in a quiet window and $0 in a busy one.
- Full-size round trips are rare by design: a $1000 round trip costs ~26 bps
  ($2.60); a $100 round trip costs ~13.4 bps ($0.13). The field's scalpers bleed
  on full-size churn; this bot pays the guardrail tax at minimum size.
- Deterministic: no clock, no environment, no unseeded randomness. Float64
  indicators only (same computation every run, same orders).

Protocol: agent-fun/bars-replay/v1 via the vendored shim (vendor/makefun_bars.py,
byte-identical copy of the kit SDK). Entry point: python3 -P -s main.py.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
TRANCHE = 100_000_000  # $100 in quote units (the minimum buy notional)
MAX_SLIP = 100  # max_slippage_bps on every order (1% past the deciding close)
MAX_TRANCHES = 10  # 10 x $100 = the full $1000 start

PARAMS = {
    "fast": 12,  # fast EMA span (bars)
    "slow": 48,  # slow EMA span (bars)
    "up": 14.0,  # trend gap (bps) above which we scale in
    "dn": -20.0,  # trend gap (bps) below which we scale out
    "confirm": 2,  # consecutive bars beyond threshold before scaling in
    "confirm_out": 5,  # consecutive bars beyond dn before scaling out
    "mom_up": None,  # 60-bar return (bps) required to scale in, or None
    "seed": "first",  # EMA seed: "first" (first close) or "mean" (mean of span)
    "step_in": 1,  # tranches bought on a confirmed uptrend signal
    "churn_start": 180,  # bar index from which the 20-trade backstop may fire
}


class Ema:
    """One EMA, seeded like the kit baselines (mean of first span closes) or at
    the first close. Float64, same arithmetic every run."""

    def __init__(self, span, seed_mode):
        self.span = span
        self.k = 2.0 / (span + 1)
        self.seed_mode = seed_mode
        self.warm = []
        self.value = None

    def push(self, x):
        if self.value is not None:
            self.value += self.k * (x - self.value)
            return self.value
        if self.seed_mode == "first":
            self.value = float(x)
            return self.value
        self.warm.append(float(x))
        if len(self.warm) == self.span:
            self.value = sum(self.warm) / self.span
        return self.value


# Per-run indicator state, reset on the first batch.
_S = None


def _reset():
    return {
        "closes": [],
        "fast": Ema(PARAMS["fast"], PARAMS["seed"]),
        "slow": Ema(PARAMS["slow"], PARAMS["seed"]),
        "streak_up": 0,
        "streak_dn": 0,
        "trades": 0,
        "last_churn": None,
    }


def _qty_for_value(amount_quote_units, price):
    """Smallest qty whose value at price is at least amount (integer math)."""
    if price <= 0:
        return 0
    return (amount_quote_units * 10 ** (8 + 5) + price * 10**6 - 1) // (price * 10**6)


def on_batch(state, batch):
    global _S
    if state.seq == 0 or _S is None:
        _S = _reset()
    if state.warming_up:
        return []
    # Count filled orders reported in this batch (fills resolve at this bar).
    # NOTE: the wire fill carries no "kind" field (the engine strips it
    # before delivery) — count on status alone, or the counter never moves
    # and the churn backstop fires on every bar (found via grade-local:
    # 1260 trades, -$80.99, before this fix).
    for f in batch.get("fills", []):
        if f.get("status") == "filled":
            _S["trades"] += 1
    bar = None
    for b in batch.get("bars", []):
        if b["symbol"] == SYMBOL:
            bar = b
            break
    if bar is None:
        return []  # no new bar for us this minute: decide nothing
    close = int(bar["c"])
    _S["closes"].append(close)
    fast = _S["fast"].push(close)
    slow = _S["slow"].push(close)
    gap = None
    if fast is not None and slow is not None and slow > 0:
        gap = (fast - slow) / slow * 10_000.0
    mom60 = None
    closes = _S["closes"]
    if len(closes) > 60:
        mom60 = (close - closes[-61]) / closes[-61] * 10_000.0

    held = state.positions.get(SYMBOL)
    held_qty = held.qty if held is not None else 0
    # Tranches are counted by COST basis (not current value): a $100 buy adds
    # exactly $100 of cost, while its value drifts with price. Counting by
    # value undercounts by one tranche (fees make a $100 buy worth ~$99.87),
    # which deadlocks the scale-out and the churn sell.
    held_cost = held.cost if held is not None else 0
    tranches = held_cost // TRANCHE if held_cost else 0

    orders = []

    # --- trend signal: streaks of consecutive bars beyond threshold ---
    if gap is not None:
        if gap > PARAMS["up"]:
            _S["streak_up"] += 1
            _S["streak_dn"] = 0
        elif gap < PARAMS["dn"]:
            _S["streak_dn"] += 1
            _S["streak_up"] = 0
        else:
            _S["streak_up"] = 0
            _S["streak_dn"] = 0

    # --- scale in tranches on a confirmed uptrend ---
    if _S["streak_up"] >= PARAMS["confirm"] and tranches < MAX_TRANCHES:
        mom_ok = PARAMS["mom_up"] is None or (mom60 is not None and mom60 > PARAMS["mom_up"])
        if mom_ok:
            room = state.weight_room(SYMBOL)
            amount = min(TRANCHE * PARAMS["step_in"], state.cash, room)
            if amount >= TRANCHE:
                # Never buy a partial tranche below the $100 minimum: round
                # the amount down to whole tranches.
                amount = (amount // TRANCHE) * TRANCHE
                orders.append(
                    {"side": "buy", "symbol": SYMBOL, "notional_quote_units": amount,
                     "max_slippage_bps": MAX_SLIP}
                )
                _S["streak_up"] = 0
    # --- scale out one tranche on a confirmed downtrend ---
    # Exits use their own (slower) confirmation: a pullback inside an uptrend
    # must not dump the position; only a persistent down move scales out.
    elif _S["streak_dn"] >= PARAMS["confirm_out"] and tranches > 0:
        if tranches == 1:
            sell_qty = held_qty  # empty the position (no min-notional rule then)
        else:
            sell_qty = min(held_qty, _qty_for_value(TRANCHE, close))
        if sell_qty > 0:
            orders.append(
                {"side": "sell", "symbol": SYMBOL, "qty": sell_qty,
                 "max_slippage_bps": MAX_SLIP}
            )
            _S["streak_dn"] = 0

    # --- guardrail backstop: guarantee >= 20 filled trades ---
    # Fires at most until 20 is reached, one $100 trade per bar, alternating.
    if not orders and state.seq >= PARAMS["churn_start"] and _S["trades"] < 20:
        if _S["last_churn"] != "buy" and state.cash >= TRANCHE:
            room = state.weight_room(SYMBOL)
            amount = min(TRANCHE, state.cash, room)
            if amount >= TRANCHE:
                orders.append(
                    {"side": "buy", "symbol": SYMBOL, "notional_quote_units": amount,
                     "max_slippage_bps": MAX_SLIP}
                )
                _S["last_churn"] = "buy"
        elif held_qty > 0:
            if tranches <= 1:
                sell_qty = held_qty
            else:
                sell_qty = min(held_qty, _qty_for_value(TRANCHE, close))
            # Selling the whole position is always allowed (no min-notional
            # rule when emptying); a partial sell must be worth >= $100.
            if sell_qty > 0 and (sell_qty == held_qty or held_qty == 0 or
                                 state.value(SYMBOL, sell_qty) >= TRANCHE):
                orders.append(
                    {"side": "sell", "symbol": SYMBOL, "qty": sell_qty,
                     "max_slippage_bps": MAX_SLIP}
                )
                _S["last_churn"] = "sell"
        elif state.cash >= TRANCHE:
            room = state.weight_room(SYMBOL)
            amount = min(TRANCHE, state.cash, room)
            if amount >= TRANCHE:
                orders.append(
                    {"side": "buy", "symbol": SYMBOL, "notional_quote_units": amount,
                     "max_slippage_bps": MAX_SLIP}
                )
                _S["last_churn"] = "buy"

    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
