---
name: crypto-entry
description: >
  Crypto Entry Timer. Watches a setup candle by candle and tells you the moment
  to get in. Reads Delta Exchange 1-minute or 5-minute candles, builds the
  session range (first 4 hours by default) and calls the entry on the first
  completed candle that CLOSES above the range high, or above a level you give
  it (like a 20-day high from the scanner), with an optional volume check.
  Says waiting and how far, triggered with the time and the price, expired, or
  not in session yet. Long side only. It never places an order. Use when the
  user says "tell me when to get in", "watch BTCUSD", "has it broken out",
  "did it break the session range", "entry signal", "time my entry",
  "check my watchlist", or after /crypto-scanner and /crypto-news, before
  /crypto-exit.
argument-hint: "[SYMBOL] [--setup session|level] [--interval 5m|1m] [--session asian|european|us]"
---

# crypto-entry

The Crypto Entry Timer turns a setup into one moment: the candle that confirms
it. It reads candles, 1-minute or 5-minute, and waits for each one to finish.
A price that pokes above the high in the middle of a candle is not an entry.
A candle that CLOSES above it is. Then it says the time and the price, writes
them down for the Exit Planner, and stops. It never buys anything. Day trading
loses most people money, and a clean signal does not change that.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/entry.py" check BTCUSD                  # 4h session range, 5m candles
python3 "${CLAUDE_SKILL_DIR}/entry.py" check BTCUSD --write          # also save trader/entry.json
python3 "${CLAUDE_SKILL_DIR}/entry.py" check BTCUSD --setup level --level 48000
python3 "${CLAUDE_SKILL_DIR}/entry.py" check BTCUSD --interval 1m --min-volume-x 1.5
python3 "${CLAUDE_SKILL_DIR}/entry.py" watch BTCUSD --until 20:00    # one line per closed candle, stops on trigger
python3 "${CLAUDE_SKILL_DIR}/entry.py" watchlist                     # every hit in trader/watchlist.json
```

Other flags: `--session-minutes 240` (default 4h), `--session asian|european|us`,
`--json`, `--offline FILE` (saved Delta candles JSON), `--now "2026-12-07 16:00"`
(UTC) to replay a session. `watch` with `--now` or `--offline` runs on a
simulated clock and replays the session candle by candle without waiting.

## What it reads and writes

| file | what |
| --- | --- |
| `trader/watchlist.json` | the scanner's hits (`hits[].symbol`), for `watchlist` |
| `trader/config.json` | `active_sessions`, `flat_by_hours`. Optional |
| Delta Exchange candles | today's candles, `resolution=5m` (or `1m`): free, public |
| `trader/entry.json` | with `check --write`, or when `watch` triggers: symbol, setup, status, time, candle, price, level, session range |

## The rule

- **Session range.** The high and low of the first 4 hours of a session:
  Asian 00:00-04:00, European 08:00-12:00, US 16:00-20:00 UTC. The level to
  beat is the range high.
- **Level.** A price you give, like a 20-day high from `/crypto-scanner`.
- **The trigger** is the first completed candle after the range that CLOSES
  above the level. A wick above is not a trigger. A close exactly at the
  level is not above it.
- **The time** is that candle's close time (the 16:55 candle closes at 17:00
  UTC). The price is its close, to the tick size.
- **Only closed candles count.** A candle is closed when the clock passes its
  start plus 5 (or 1) minutes and Delta has caught up to that moment (it waits
  a minute at most). Delta's live tick is never a candle.
- **Volume, if you want it.** `--min-volume-x 1.5` also needs the trigger
  candle's volume at 1.5 times the range candles' average. The first candle
  holds the opening auction, so 1.0 is already strict.
- **Session limits.** No entries outside active sessions (config). Default
  all three sessions active.
- **What it says.** Waiting (and how far the last close is from the level),
  triggered, expired, or no data. Before session: not in session yet. During
  range: the range is still forming.

## Steps

1. Get the symbol from the user, or run `entry.py watchlist` after
   `/crypto-scanner`. Check `/crypto-news` for it first.
2. Run `entry.py check SYMBOL`. Tell the user the status in one line:
   waiting and how far, triggered at what time and price, or expired.
3. To wait for it, Claude can run `entry.py watch SYMBOL --until 20:00` in
   the background, or `entry.py check SYMBOL --write` on a `/loop` every 5
   minutes. `watch` wakes just after each candle closes, prints one line per
   candle, and exits 0 on the trigger (it writes `trader/entry.json`) or 1 when
   the setup expires. Keep the computer awake while it watches: a sleeping
   laptop pauses it, and it catches up, late, when it wakes.
4. When it triggers, say the time and the price, and that nothing was placed.
   If the trigger is more than a candle old, say that too: a late entry is a
   different trade.
5. Hand off to `/crypto-exit` to set the stop and the target BEFORE anything
   is bought.

## Example

SOLUSD, Tuesday Dec 7 2026, US session (16:00-20:00 UTC), 5-minute candles.
The session range is 210.00 to 213.00. At 17:02 the 17:00 candle is still
open, so it waits:

```
WAITING  last close $212.80 (16:55 candle), $0.20 under the range high $213.00 (-0.09%).
The 17:00 candle is still forming ($214.50 so far, closes 17:05 UTC); it does not count until it closes.
```

At 17:05 the candle has closed:

```
SOLUSD  Tue 2026-12-07 17:05 UTC  session-range breakout (4h range) on 5m candles (Delta, free, public)
Session range 16:00-20:00: high $213.00, low $210.00 (48 of 48 candles).
TRIGGERED 17:05 UTC at $214.50: the 17:00 candle (candle 13) closed above the range high $213.00 (+0.70%).
This is the moment to get in, if you take the trade. Nothing was placed.
Next: set the stop and target BEFORE you buy: /crypto-exit (exit.py plan --from trader/entry.json).
```

With `--min-volume-x 1` the 17:00 candle is too thin (0.60x the range's volume)
and the trigger moves to 17:25 UTC at 215.20 (the 17:20 candle, 2.1x).

## Rules

- Candle by candle, on free Delta Exchange 1-minute or 5-minute candles. They
  are public but can lag. Say so when a minute matters.
- A signal is information, not an order, and not a promise. Nothing here
  promises winning trades or money.
- Long side only. v2 plans longs only. If the user wants a short, say that.
- One trigger per setup per session: the first close above. Later closes do
  not reset it.
- Never call an entry early because a candle looks like it will close above.

## What it never does

It never places an order, never sizes a position, never sets the stop (that
is `/crypto-exit`), never moves the level after the fact, and never counts a
candle that has not closed. It never runs `/crypto-broker` from a background
watch: nobody is there to say yes.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.