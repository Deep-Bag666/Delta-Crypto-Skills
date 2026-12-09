---
name: crypto-alerts
description: >
  Crypto Price Alerts. Rings when a price, a stop or the flat-by time hits.
  Turns the trade plan into three alerts in one go (the stop, the target and
  "flat by" at your flat-by hours), plus above / below / stop / target levels,
  percent moves from the session open, any time of day (UTC), and funding rate
  alerts, each ringing once so you are not spammed. Knows crypto trades 24/7
  with session times, works out UTC time itself, fetches free Delta Exchange
  mark prices one symbol at a time, and writes trader/prices.json for sizing
  and the risk check. Use when the user says "alert me when", "tell me if
  BTCUSD hits", "watch my stop", "watch my trade", "remind me to close by 24h",
  "is the market open", "get me a price", or right after /crypto-exit writes a
  plan.
argument-hint: "[symbol] [price]"
---

# crypto-alerts

Crypto Price Alerts watches the numbers so the user does not have to stare at
a chart. An alert is information, never an order: when a stop alert rings,
nothing is sold by this skill. With a bracket order the stop-loss and the
take-profit already sit at the exchange and do the work; the alerts tell the
user what happened and when it is time to be flat.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/alerts.py" clock                          # UTC time, next session
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --from-plan                # stop, target, flat by from trader/plan.json
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --session-start asian      # alert at session start
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol BTCUSD --stop 46800
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol BTCUSD --target 48000
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --at 20:00 --label "flat by 24h" --hours 24
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol ETHUSD --pct 3 --from open
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol SOLUSD --funding 0.05  # funding > 0.05%
python3 "${CLAUDE_SKILL_DIR}/alerts.py" check                          # exit 0 = something rang
python3 "${CLAUDE_SKILL_DIR}/alerts.py" quote BTCUSD --write             # -> trader/prices.json
python3 "${CLAUDE_SKILL_DIR}/alerts.py" quote --holdings --write         # portfolio + plan symbols
python3 "${CLAUDE_SKILL_DIR}/alerts.py" list
python3 "${CLAUDE_SKILL_DIR}/alerts.py" reset btc-plan-stop
```

`--now "2026-12-07 16:00"` pins the clock (UTC); `--offline DIR` reads saved
quote files instead of the network.

## What it reads and writes

| file | what |
| --- | --- |
| `trader/plan.json` | the trade from crypto-exit, for `add --from-plan` |
| `trader/alerts.json` | the rules (`alerts.example.json` in this folder) |
| `trader/state/alerts.json` | which rules rang and when, so each rings once |
| `trader/prices.json` | the latest quotes, merged in, for crypto-budget and crypto-risk |
| `trader/portfolio.json` | the symbols held, for `quote --holdings` |

## Rule types

| type | rings when | rings again |
| --- | --- | --- |
| `above` / `target` | mark price at or above `price` | after `reset`, or on its own if `"rearm": true` and the price fell back |
| `below` / `stop` | mark price at or below `price` | same |
| `pct_move` | moved `pct` percent from the session open (or `ref`), optional `direction` up or down | once per session at most |
| `time` | the UTC clock passed `at` ("20:00") | once per day |
| `session_start` | a trading session starts (asian 00:00, european 08:00, us 16:00 UTC) | once per session |
| `funding` | funding rate crosses `rate` (e.g., 0.0005 = 0.05%) | once per funding period |

A rule with `"date"` is watched on that UTC date only; `--from-plan`
rules carry the plan's date, so yesterday's stop never rings today. A `time`
rule with `"hours"` sets a relative alert from the plan's entry time.

## Quotes

- Delta Exchange `/v2/tickers` endpoint: free, public, one request per symbol.
  It identifies itself as `crypto-trader-skill/1.0`.
- On a 429 it waits and tries once more; on a 429 or a 5xx after that it
  logs the error.
- Free quotes are unofficial and can lag. They are fine for alerts and for
  checking a size, not for timing an order. The exchange's price is the one
  that fills. Each price in `trader/prices.json` keeps its quote time, and
  crypto-risk only uses one under 15 minutes old.
- If the API is down, read the price from the exchange connector and write it
  into `trader/prices.json` as `{"as_of": "...Z", "prices": {"BTCUSD": 47234}}`.

## The clock

Crypto trades 24/7 in UTC. Sessions:
- Asian: 00:00-08:00 UTC
- European: 08:00-16:00 UTC
- US: 16:00-24:00 UTC

Daylight saving time is not applicable (UTC). For any other timezone, the tool
works in UTC and the user converts.

## Steps

1. Right after crypto-exit writes the plan, run `add --from-plan`. Confirm
   the three alerts back to the user: the stop, the target and the flat-by time.
2. Run `check` while the trade is open: every few minutes from a Claude
   scheduled task or `/loop`. Each run fetches only the symbols in today's
   rules and rings each alert once. A check reads the latest mark price; it is
   not a live feed, and a price can pass a level between two checks.
3. Tell the user what rang in one line each. A stop or target alert means the
   bracket order has probably filled: check `get_positions` and record the
   fill with crypto-broker. "Flat by" means close anything still open:
   crypto-broker `flatten`, then crypto-risk, then the user's yes. Never act
   for them.

## Example

SOLUSD on Tuesday Dec 7 2026: entry 214.50 at 17:05 UTC, stop 211.50, target
217.50, flat by 24h. `add --from-plan` writes `sol-plan-stop`, `sol-plan-target`
and `sol-flat-by` for that day. A `check` at 17:30 reads the real 17:25 mark
price, 216.00, between the stop and the target:

```
UTC 2026-12-07 17:30 (US session).
Nothing hit. 3 rule(s) watched today, SOLUSD $216.00.
```

At 17:05 UTC next day (24h later):

```
ALERT Flat by 24h: it is 17:05 UTC (set for 24h from entry), the flat-by time. If SOLUSD is still
open, close it: crypto-broker flatten --symbol SOLUSD --qty 33 builds the sell ticket, then crypto-risk and your yes.
```

It rings once. The next day the plan's three alerts are no longer watched;
with `add --session-start us`, the US session alert rings at 16:00.

## Rules

- An alert is a fact about a price or the clock. Say it as a fact.
- Never present a quote as live. Free quotes are delayed and unofficial.
- Confirm every new rule back to the user: symbol, type, level, day.

## What it never does

It never places, cancels or changes an order, never claims a quote is live,
and never predicts where a price is going.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.