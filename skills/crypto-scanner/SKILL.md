---
name: crypto-scanner
description: >
  Crypto Chart Scanner. Scans Delta Exchange perpetual futures for setups:
  session breakouts, funding rate extremes, basis divergence, volume spikes.
  Fetches the list of perpetual futures from Delta Exchange, runs a pre-session
  scan of daily closes and an intraday session-breakout scan on 5-minute candles,
  then writes trader/watchlist.json for crypto-news and crypto-entry.
  Free Delta Exchange data, candle by candle. Use when the user says
  "scan the market", "find me setups", "what is breaking out", "session breakouts",
  "scan for funding extremes", "basis divergence", "pre-session scan",
  "build my watchlist", "what should I look at today", or at the start of a
  trading session before /crypto-news.
argument-hint: "[universe | daily | session] [--session asian|european|us] [--at HH:MM]"
---

# crypto-scanner

The Crypto Chart Scanner is the first step of a crypto day trade. It reads
hundreds of perpetual futures charts from Delta Exchange and lists the ones
that match a rule. That is all it does. A scan is a list of charts that match
a rule, not a list of contracts to trade, and a setup on a chart is not a
prediction. Most people who day trade lose money; the scanner does not change
that. It only saves you from flipping through charts by hand.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/scan.py" universe                       # -> trader/crypto-universe.json
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily                          # before session -> trader/watchlist.json
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily --symbols BTCUSD,ETHUSD,SOLUSD
python3 "${CLAUDE_SKILL_DIR}/scan.py" session                        # during session -> trader/watchlist.json
python3 "${CLAUDE_SKILL_DIR}/scan.py" session --session us --at 17:00  # cut the clock at 17:00 UTC
python3 "${CLAUDE_SKILL_DIR}/scan.py" session --watchlist trader/watchlist.json --json
```

Flags: `--min-price 10` and `--min-volume-usd` (daily 1,000,000, session 0),
`--session-minutes 240` (4h session), `--max-confirm 100` (session stage 2),
`--now "2026-12-07 16:00"` (UTC) to pin the clock, `--offline PATH`
to read saved Delta candle files, `--no-write`, `--show N`, `--json`. Exit code 0
when the scan found something, 1 when it found nothing or could not run (the
reason is one plain line).

## What it reads and writes

| file | what |
| --- | --- |
| `trader/crypto-universe.json` | written by `universe`: list of perpetual futures from Delta, read by `daily` and `session` |
| `trader/watchlist.json` | written by `daily` and `session`: `mode`, `as_of`, `universe`, `scanned`, `failed`, `hits[]`. crypto-news and crypto-entry read `hits[].symbol` |
| `trader/config.json` | read by `session`: `active_sessions`, `flat_by_hours` |

## The universe

`universe` fetches all products from Delta Exchange `/v2/products` and keeps
only `perpetual_futures` contracts quoted in USD/USDT. On Dec 7 2026 this gives
~250 symbols. The user can override with `perpetual_symbols` in config.json.

## The daily scan (before a session)

Delta's candle endpoint returns closes for one symbol per request. 250 symbols
take ~250 requests. Run it before a session starts (e.g., 23:00 UTC for Asian,
07:00 UTC for European, 15:00 UTC for US). The liquidity filter uses the
24h volume from the ticker: last price at least `--min-price` and 24h volume
at least `--min-volume-usd`.

The setups are computed from daily closes (1D candles):

| setup | the rule on daily closes |
| --- | --- |
| `breakout_20d` | the last close is above every close of the 20 sessions before it |
| `bull_flag` | up more than 15% over the 10 sessions before the last 5, then the last 5 closes inside a 7% range |
| `reclaim_ma20` | the close before was under its 20-day average, the last close is above it |
| `oversold` | RSI 14 (Wilder) under 30 on daily |
| `oversold_bounce` | RSI 14 was under 30 yesterday and today closed up |
| `funding_extreme_long` | 8h funding rate > 0.05% (shorts pay longs, crowded long) |
| `funding_extreme_short` | 8h funding rate < -0.05% (longs pay shorts, crowded short) |
| `basis_divergence` | futures premium/discount vs spot > 2% or < -2% |

Hits are listed by 24h volume (USDT) descending.

## The session breakout scan (during the session)

A session is 4 hours by default (`--session-minutes 240`): Asian 00:00-04:00,
European 08:00-12:00, US 16:00-20:00 UTC. The session range is the first
`--session-minutes` of the session. A hit is the first completed 5-minute
candle to CLOSE above the range high, at that candle's close time.

1. Stage 1, every symbol: 5m candles of the current session. A chart goes on
   only if a completed candle after the range closed at or above the highest
   close of the range. That is a necessary condition, so no breakout is lost.
2. Stage 2, each candidate: full 5m candles with real highs/lows. Range high =
   highest high of range candles, range low = lowest low. Stage 2 checks at
   most `--max-confirm` (100) of them, most traded first (24h volume USDT).

A chart is usable only when every 5m candle from session start to the cutoff
is there; a missing candle means a halt or thin contract.

## Data and limits

- Delta Exchange `/v2/history/candles` and `/v2/tickers` are free and public.
- Candles are 5-minute, candle by candle, never tick by tick.
- NYSE holidays don't apply; crypto trades 24/7. Sessions are UTC-based.
- Partial results are said as partial: "Fetched 240 of 250 charts (10 failed)".
  Never round a partial scan up to "the whole market".

## Steps

1. Once a day or so: `scan.py universe`.
2. Before each session: `scan.py daily --session asian|european|us`. Tell the
   user the counts (fetched, liquid, scanned, hits) and the top few by setup.
3. During the session: `scan.py session --session asian|european|us`. Tell the
   user how many usable charts broke their range and when.
4. The user picks one chart. Hand it on: `/crypto-news SYMBOL` (what is moving
   it), then `/crypto-entry SYMBOL` (the entry candle by candle). Never pick for them.

## Example

Tuesday Dec 7 2026, US session scan at 17:00 UTC:

```
python3 scan.py session --session us --now "2026-12-07 17:00" --min-price 10
Fetched 245 of 250 charts (5 failed); 240 usable; 85 candidates, 85 confirmed with real highs/lows.
18 of 240 charts closed above their session-range high by 17:00 UTC:
   16:10 UTC  BTCUSD    $47,234  range 46,800 to 47,150  +0.17% over
   16:30 UTC  ETHUSD    $3,421   range 3,380 to 3,415   +0.18% over
   ...
   17:00 UTC  SOLUSD    $214.50  range 210 to 213       +0.70% over
```

SOLUSD's range is the 16:00-16:40 5m candles, high 213, low 210; the 16:55
candle closed at 214.50, 0.70% over the high, at 17:00 UTC. The user picks
SOLUSD and Claude hands it to `/crypto-news SOLUSD`, then `/crypto-entry SOLUSD`.

## Rules

- Say what was scanned: how many symbols, how many charts came back, how many
  were usable, and the time of the data (UTC).
- Say "matched a rule", never "a buy", "a winner" or "a good trade".
- Never print a P&L, a return or a profit figure.
- A hit is stale once the price has moved on. Re-run before acting on it.

## What it never does

It never places, sizes or checks an order, never says which contract to trade,
never calls data real time, and never promises that a setup works.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.