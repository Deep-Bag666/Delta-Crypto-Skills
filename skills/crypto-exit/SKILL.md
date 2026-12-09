---
name: crypto-exit
description: >
  Crypto Exit Planner. Sets your stop and your target before you enter, so you
  know when to get out. Reads the entry from crypto-entry (or a price you
  give), puts the stop at the session-range midpoint by default (or the range
  low, your price, a percent, or a multiple of the ATR), rounds it to the tick
  size, and sets the target at 2R (or 1R, or your price). Refuses a stop at
  or above the entry, a target at or below it, or a stop too tight to survive
  the spread, and says why. Writes trader/plan.json for the Time Machine, the
  Budget Manager and Price Alerts. Long side only. Use when the user says
  "where's my stop", "set my stop and target", "plan the exit", "when do I get
  out", "stop loss", "what's my R", "risk reward", or right after
  /crypto-entry triggers, before /crypto-timemachine.
argument-hint: "[--stop session-mid|session-low|price:X|pct:X|atr:K] [--target 2R|1R|price:X]"
---

# crypto-exit

The Crypto Exit Planner decides how a trade ends before it starts. The stop is
where the setup has failed. The target is where you take what you came for.
Both are set BEFORE the entry, written down and handed on, so nobody has to
decide anything in the middle of a fast move. A stop is a plan, not a
guarantee: a gap or a fast market can fill past it. Day trading loses most
people money, and a neat plan does not change that.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan                          # trader/entry.json: midpoint stop, 2R target
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --stop session-mid --target 1R --write
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --stop atr:1.5           # needs the session's candles (Delta or --offline)
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --symbol BTCUSD --entry 47234 --session-high 47150 --session-low 46800
python3 "${CLAUDE_SKILL_DIR}/exit.py" show                          # the current trader/plan.json
```

Other flags: `--flat-by-hours 24`, `--json`, `--now "2026-12-07 16:00"` (UTC),
`--entry PRICE` with a waiting entry.json to plan ahead, `--setup level`,
`--offline FILE` (a saved Delta candles JSON for an ATR stop).

## What it reads and writes

| file | what |
| --- | --- |
| `trader/entry.json` | the trigger from crypto-entry: symbol, entry price, time, candle, session range |
| `trader/config.json` | `flat_by_hours` (24) and `min_reward_risk` (1.5: a note here, crypto-risk enforces it) |
| Delta candles API | only for an `atr:K` stop: the session's candles up to the entry candle, free and public |
| `trader/plan.json` | with `--write`: entry, stop and its rule, target and its R, risk a contract, reward:risk, flat by hours. crypto-timemachine, crypto-budget and crypto-alerts read it |

## Stops and targets

| stop | where it goes |
| --- | --- |
| `session-mid` | the session-range midpoint (the default for a session-range breakout) |
| `session-low` | the session-range low: wider, so fewer contracts for the same max loss |
| `price:X` | your price |
| `pct:X` | X percent under the entry |
| `atr:K` | K times the 14-candle ATR under the entry, on the session's candles up to the entry candle. With fewer than 14 candles by then it averages all of them and says so |

A level setup has no session range to lean on, so it needs a stop you name.

- **Rounding.** The stop rounds AWAY from the entry to the tick size (down, for a
  long). Risk = entry minus stop. Target = entry + R x risk, rounded half up
  to the tick size. `2R` by default; `1R`, `1.5R` or `price:X` also work.
- **Refused, with the reason.** A stop at or above the entry. A target at or
  below it. A risk under 0.05% of the price: too tight to survive the
  spread, normal wiggle would stop you out. An entry.json that has not
  triggered (unless you give `--entry`). A short: v2 plans longs only.
- **Flat by.** 24 hours by default (or `flat_by_hours` in the config). Out by
  then, win or lose, no overnight hold in the traditional sense. An entry at
  or after the flat-by time is refused.

## Funding considerations

Holding a perpetual futures position incurs funding payments every 8 hours
(00:00, 08:00, 16:00 UTC). If funding is positive (longs pay shorts), a long
position costs money to hold. The planner shows estimated funding cost for the
expected hold time. This is NOT a guarantee - funding rates change.

## Steps

1. Run it right after `/crypto-entry` triggers. Before that, `--entry PRICE`
   plans ahead at the level you expect.
2. Use the default stop for a session-range breakout unless the user names
   another. A level setup needs one: ask.
3. Run `exit.py plan --write`. Read back the entry, the stop and its rule,
   the target and its rule, the risk a contract, reward:risk and flat by hours.
4. If it refuses, say the reason and the fix (a wider stop, a farther
   target). Never loosen anything on your own.
5. Say once that the stop is a plan, not a guarantee.
6. Hand off to `/crypto-timemachine` to replay the plan, then `/crypto-budget`
   to size it to the max loss per trade. Offer `/crypto-alerts` for the stop,
   the target and the flat-by time.

## Example

SOLUSD, Tuesday Dec 7 2026. The entry is 214.50 at 17:05 UTC (the 17:00 candle,
candle 13) and the session range is 210.00 to 213.00. `exit.py plan --stop
session-mid --target 1R --write`:

```
Exit plan: SOLUSD long, Tue 2026-12-07, session-range breakout on 5m candles
  Entry         $214.50 at 17:05 UTC (candle 13)
  Stop          $211.50  session-range midpoint: ($213.00 + $210.00) / 2 = $211.50
  Target        $217.50  1R (one times the risk)
  Risk a contract $3.00 (1.40% of the entry)
  Reward:risk   1.0
  Flat by       24 hours (17:05 UTC Wed), win or lose
  Est. funding  ~$0.50 per $100k position per 8h at current rate (0.005%)
```

The default 2R target would be 214.50 + 2 x 3.00 = 220.50. crypto-budget then
sizes it: a $100 max loss per trade buys floor(100 / 3.00) = 33 contracts.

## Rules

- The stop and the target are set before the entry, never after.
- Never move a stop further from the entry once the trade is on.
- Plain numbers only: entry, stop, target, risk a contract, reward:risk. It
  never prints a P&L or a return.
- Nothing here promises winning trades or money. A 1R target is not a
  prediction that the price gets there.
- Long side only. v2 plans longs only.

## What it never does

It never places an order, never sizes a position, never widens a stop to
make a plan pass, and never calls a stop a guarantee.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.