# btc-race-4h-20261129-1500-entry

[![make.fun · btc-race-4h-20261129-1500](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/ferdizi/btc-race-4h-20261129-1500-entry/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/ferdizi/btc-race-4h-20261129-1500-entry/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)

A trend-capture bot for the make.fun 4-hour cbBTC race (240 one-minute bars,
$1,000 USDC start, long only, rank by net PnL). It catches a trend early,
scales in to a full position in $100 tranches, holds through pullbacks, and
flattens in chop — while always clearing the 20-trade guardrail.

## Strategy

- **Signal:** EMA(12) − EMA(48) gap in basis points, integer `state.mark`
  math (the grader's `makefun_bars` shim works on integer quantities and
  quote units; the bot's `state` is the wire's integer `account`).
- **Scale in:** when the gap stays above +14 bps for 2 consecutive bars, buy
  one $100 tranche (max 10). **Scale out:** when the gap stays below −20 bps
  for 5 consecutive bars, sell one $100 tranche per bar.
- **Patience by design:** the thresholds are wide on purpose. A fast −0.6%
  pullback moves the gap −19 bps while a slow −1.6% grind only moves it
  −12 bps, so a gap-based exit cannot tell a pullback from a reversal — the
  exit threshold sits at −20 bps so pullbacks are ridden out and only real
  reversals trigger a scale-out.
- **Guardrail backstop:** from bar 180, if fewer than 20 trades have filled,
  buy/sell one $100 tranche per bar (alternating) until 20 trades are filled.
  A sell always empties the position when it is the last tranche, so it never
  trips the $100 minimum-notional rule. Cost of the backstop in a dead window:
  ~$1.34 (10 round trips at ~13.4 bps).
- **Deterministic:** pure function of the bars, integer arithmetic only,
  no clock, no network, no randomness. Two grade-local runs produce
  byte-identical action logs.

## Results (dev window, 28–29 Nov 2025, 1,440 bars)

Verified with the kit's `grade-local --driver process` (official harness,
twice, action logs identical) and an exact local replay:

| Check | Result |
| --- | --- |
| Dev net PnL | **+$13.56** (30 trades, fees $1.61, maxDD 0.76%, 0 rejected) |
| Buy-and-hold on the same window | ~+$9.10 net — the bot beats it by ~$4.46 |
| House ema-cross baseline | −$91.37 (55 trades, maxDD 9.25%) — beaten by $104.93 |
| Walk-forward, 20 blocks of 4 h | 4/20 positive, mean −$0.08, worst −$2.00, best +$11.79 |
| Guardrail per block | every block 20–25 trades, maxDD < 1% |

Honest note: a long-only bot cannot be positive in ≥60% of 4-hour blocks on
this data — only 9 of 20 blocks drift up, and only ~4–5 drift enough to cover
the $1.34 guardrail tax plus entry lag. The bot wins the blocks that matter
(the +1.8% and +2.2% up windows) and loses at most $2.00 in any other block,
so its race outcome rides on the race window's drift, like every other entry.

## Files

- `main.py` — the bot (~250 lines, stdlib only)
- `vendor/makefun_bars.py` — byte-identical copy of the kit SDK shim
- `validation/replay.py` — exact local replay of the harness fill math, used
  for tuning (tuned on the first 12 h only, validated on the last 12 h and
  walk-forward)
- `RESEARCH.md` — competition research (rules, mechanics, house baselines)
- `BUILD-LOG.md` — build log, including a wire-format bug found by
  grade-local (delivered fills carry no `kind` field)

## Run it

```sh
# from the competition kit directory
node cli/makefun.mjs grade-local --kit . --bot /path/to/this/repo --driver process --worktree
```
