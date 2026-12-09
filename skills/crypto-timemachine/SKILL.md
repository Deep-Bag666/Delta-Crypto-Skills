---
name: crypto-timemachine
description: >
  Crypto Time Machine. Replays every possible outcome of a trade before you
  risk a dollar: 10,000 simulated sessions plus every past time the setup fired.
  Takes the plan from crypto-exit (entry, stop, target), rebuilds the rest of
  the session 10,000 times from the contract's own 5-minute candles over the
  last 60 days, and re-runs the same rule on every past session. Prints the
  odds of target first, stop first, or neither by the flat-by time, where the
  price sits at the flat-by time, the average R, the history, and one honest
  verdict, then hands off to /crypto-budget. Use when the user says "run the
  time machine", "replay this trade", "what are the odds", "simulate this
  trade", "monte carlo", "backtest this setup", "how often does this hit the
  target", "is this a coin flip", or after /crypto-exit writes a plan, before
  /crypto-budget.
argument-hint: "[path to plan.json, or SYMBOL]"
---

# crypto-timemachine

The Crypto Time Machine sits between the plan and the money. crypto-exit has
set the entry, the stop and the target. Before anything is sized or sent, this
skill asks one question: if today plays out like the contract's own last 60
days, how often does this plan hit the target first, the stop first, or
neither? It answers with 10,000 replays and with the real record of the same
rule on every past session. It is a simulation built from the contract's own
recent candles, not a prediction. Day trading loses most people money, and a
good-looking replay does not change that.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run                    # trader/plan.json, 10,000 replays, seed 19
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --write            # also save trader/timemachine.json
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --until-hours 24   # end each replay at flat-by hours
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --json
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --symbol BTCUSD --date 2026-12-07 \
    --entry 47234 --stop 46800 --target 48000 --entry-time "16:05 UTC"
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" chart --from           # ASCII fan chart of the saved run
```

Other flags: `--replays N`, `--seed N` (default 19), `--window N` (default 2
candles), `--offline FILE` (a saved Delta candles JSON, `.json` or `.json.gz`),
`--now "2026-12-07 16:00"` (UTC) to pin the clock.

## What it reads and writes

| file | what |
| --- | --- |
| `trader/plan.json` | the plan from crypto-exit: symbol, date, entry, entry_time, stop, stop_rule, target, target_r, session range |
| Delta candles API | one request: 60 days of 5m candles (`resolution=5m`), free and public |
| `trader/timemachine.json` | with `--write`: `{plan, mc, history}` plus the verdict. `mc` holds the odds, percentiles, the fan-chart bands, 160 sample paths and a 24-bin histogram of the price at flat-by |

## How it works

1. **The pool.** It keeps only FULL sessions before the plan's date: all
   candles in the session (e.g., 48 5m candles for a 4h session). Partial
   sessions, gaps and today are left out. Every candle becomes four ratios to
   the candle before it: open, high, low and close over the previous close.
2. **One replay.** Start at the entry price. For each candle left in the
   session, pick a past candle from the same time of session (plus or minus 2
   candles) at random, and scale it to the current price. Candle by candle,
   it checks the stop first, then the target. A candle that touches both
   counts as the stop.
3. **10,000 replays** give four odds. Target first. Stop first. Neither,
   which means the trade was still open at `--until-hours` (default 24h, the
   flat-by time). Green, which means target first or above the entry at
   flat-by. R is +1 at a 1R target, -1 at the stop, and otherwise the
   distance from the entry at flat-by divided by the risk. A gap through the
   stop still counts as -1R here. A real fill can be worse.
4. **Funding costs.** Each replay deducts estimated funding payments every 8h
   based on the funding rate at the time of the replay.
5. **The history.** The plan's own rule (the same session range, stop rule
   and target R) runs again on every one of those past sessions. That is
   what really happened, not a simulation.
6. **The verdict** is one line from the numbers. It looks only at the
   replays that hit one side, and asks how often the target came first. A
   bigger target needs to win less often to break even: 1 in (1 + R). That
   is 50% at 1R, 33% at 2R, 25% at 3R. Less than 5 points from break-even:
   "Close to a coin flip" at 1R, "Close to break-even" at any other R. 5 to
   15 points: "Leans toward the target" or "Leans toward the stop". 15 or
   more: "Strongly toward" one of them. So a 2R plan with target first 24.1%
   and stop first 50.5% is close to break-even (it needs 33% of the 74.6%
   that hit a side, and got 32%), not a loser.
7. **Below the verdict**, when it applies: a line when more than 40% of the
   replays hit neither (the price at flat-by decides those), and the average
   R when its sign goes against the lean. Those can only point the other way
   because of the replays that hit neither.

**The seed.** The draws come from Python's `random.Random(seed)`, seed 19 by
default. Same plan, same data, same seed: the same numbers, on any machine.
Say the seed with every result so the user can repeat it.

**5-minute candles only.** Delta keeps 60+ days of 5m candles. It refuses, in
one plain line, when there are fewer than 20 full sessions, when the entry
candle is not in the data (wrong date, not closed yet, a future day), or when
the plan does not make sense (a stop above a buy's entry, an entry off the
5m grid). A live in-progress candle is never used.

## Steps

1. Make sure `trader/plan.json` is today's plan from `/crypto-exit`. If there
   is none, run that first, or pass the plan as flags.
2. Run `timemachine.py run --write`. Add `--until-hours 24` when the plan has
   a flat-by time, so "neither" means still open at the time you would get out.
3. Tell the user, in this order: the four odds, the median and the 5 to 95
   range of the price at flat-by, the average R, the history line, then the
   verdict line and any line under it exactly as printed. Say the seed.
4. If the verdict is a coin flip or close to break-even, say so plainly. Do
   not dress it up. If the history and the replays disagree, say that too.
5. Say once that this is built from the last 60 days and is not a prediction.
   Funding changes, news and halts can do things those 60 days never did.
   Check `/crypto-news` for the contract before going on.
6. If the user still wants the trade, hand off to `/crypto-budget` to size it.

## Example

SOLUSD, Tuesday Dec 7 2026. The 4h session range is 210.00 to 213.00. The
17:00 candle closes above it: entry 214.50 at 17:05 UTC (candle 13), stop
211.50 (the range midpoint), target 217.50 (1R, risk 3.00 per contract).

```
10,000 replays of the rest of the session, 17:05 UTC to 17:05 UTC next day (287 5m candles), seed 19.
  target first   31.2 %
  stop first     28.7 %
  neither        40.1 %   still open at 24h
  green          52.3 %   target first, or above entry at 24h
  Price at 24h: median 215.20, 90% of replays between 208.40 and 222.80.
  Average R: +0.045 (after funding costs)
History: the same rule on each of those 59 real sessions fired 35 times:
14 target, 16 stop, 5 neither. Average R -0.021.
Close to a coin flip: target first 31.2% vs stop first 28.7%.
40.1% of the replays hit neither by 24h; the price at 24h decides those.
```

At 1R the target has to come first in half of the replays that hit one
side. It did in 52.1%. The replays came out close to a coin flip, and the
real history was slightly worse than even. That is the honest answer for this
setup, and it is what the user should hear before `/crypto-budget` sizes 33
contracts.

## Rules

- Every number comes from the run. Never round a coin flip up into an edge.
- The verdict line and the lines under it are printed by the tool. Repeat
  them, do not rewrite them. Never judge a 2R or 3R plan by target first vs
  stop first alone: the verdict already weighs the target's R.
- Simulated odds are not predictions and not promises. Say it once, plainly.
- Free Delta data is public but can lag. Candles are 5-minute candles, checked
  candle by candle, never tick by tick and never real time.
- Always say the seed, so any run can be repeated.
- One plan per run. A changed entry, stop, target or date is a new run.

## What it never does

It never places an order, never sizes a position, never changes the plan,
and never calls a result a sure thing. It never prints a P&L or a profit.
It never uses a candle that has not closed yet, and never mixes today's
candles into the pool.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.