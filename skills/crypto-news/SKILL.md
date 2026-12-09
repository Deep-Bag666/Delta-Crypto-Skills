---
name: crypto-news
description: >
  Crypto News Monitor. Tracks breaking news on every perpetual future you watch
  and flags what moves it: crypto headlines (CoinDesk, The Block, Decrypt),
  on-chain alerts (whale movements, exchange flows, large liquidations),
  funding rate changes, and how far each contract is from yesterday's close.
  Shows only what is new since the last check, newest first, in UTC, tags each
  item (funding, liquidation, whale, regulatory, macro, protocol, exchange...)
  and never repeats one. Use when the user says "any news on BTCUSD", "why is
  this moving", "what's the news on my watchlist", "session briefing",
  "pre-session news", "monitor the news", "did anything break", "check funding",
  "check liquidations", or after /crypto-scanner finds setups.
argument-hint: "[symbols]"
---

# crypto-news

A chart can look perfect and still gap on a protocol upgrade, a whale deposit,
or a funding rate spike. Before a setup becomes a trade, this skill reads the
feeds that carry those first, for every contract on the watchlist, and tells
you only what is new. It also prints how far each contract has moved since the
session open, so a headline and a move sit side by side.

Tool in this folder (standard library Python; optional API keys for premium
sources in trader/config.json):

```bash
python3 "${CLAUDE_SKILL_DIR}/news.py"                         # watchlist + plan + portfolio
python3 "${CLAUDE_SKILL_DIR}/news.py" --symbols BTCUSD ETHUSD --hours 12
python3 "${CLAUDE_SKILL_DIR}/news.py" --no-onchain --json
```

## What it reads and writes

| file / feed | what |
| --- | --- |
| `--symbols`, else `trader/watchlist.json` | the scanner's hits (crypto-scanner) |
| `trader/plan.json` | the trade you are planning (crypto-exit) |
| `trader/portfolio.json` | what you hold (crypto-broker records fills there) |
| CoinDesk RSS | `https://www.coindesk.com/arc/outboundfeeds/rss/` |
| The Block RSS | `https://www.theblock.co/rss.xml` |
| Decrypt RSS | `https://decrypt.co/feed` |
| Delta Exchange funding rates | via delta_client |
| Delta Exchange liquidations | via delta_client (if available) |
| Whale Alert API | `https://api.whale-alert.io/v1/transactions` (needs key) |
| `trader/state/crypto-news.json` | what has been shown (kept 7 days) |

## The rules

- **Headlines are leads, not facts.** Before telling the user something
  happened, open the story and read it. Quote the source and link it. Never
  summarise a paywalled story you could not read: say so.
- **On-chain beats headlines.** If a whale deposit and a headline disagree,
  the on-chain data is what actually happened.
- **Say what it touches.** Every item lists the symbols it touches and its
  tags: funding, liquidation, whale, regulatory, macro, protocol, exchange,
  upgrade, governance, hack, exploit. Items marked `!` carry high importance:
  large liquidation cascade, exchange halt, protocol emergency, regulatory
  action.
- **MOVING** marks a contract 3% or more from session open (`--move-pct`).
  A move with no headline is worth saying out loud too.
- **Funding context.** If funding is extreme (>0.05% or <-0.05%), say so:
  "funding at 0.08% means longs pay $80 per $100k position per 8h".
- **No predictions.** Report what was published and how far the price is from
  session open. Never say what the contract will do next.

## Steps

1. Run the check: `python3 "${CLAUDE_SKILL_DIR}/news.py"`. Exit code 1 means
   nothing new. `--all` shows items already seen, `--json` gives everything
   machine readable, `--dry-run` leaves the state alone.
2. Read the items that matter: every `!` item, anything tagged liquidation,
   whale, regulatory, protocol, hack, and every MOVING symbol first.
3. Write a short brief, per symbol: what happened, the source and link, the
   move, and one line on why it matters to the setup (for example "funding
   spike to 0.1%: holding long costs $100/8h per $100k, consider shorter hold").
4. If a story changes the picture, say so before `/crypto-entry` and
   `/crypto-exit`: a protocol upgrade inside the trade, an exchange halt, a
   large unlock. Never act on a headline alone.

During the session: `/loop 15m /crypto-news`, or a scheduled task each
session before the open.

## Example

Tuesday Dec 7 2026, SOLUSD broke its US session range at 17:00 UTC. The check
at 17:00 leads with: "Solana Foundation unlocks 11M SOL Nov 15" (Protocol,
16:45 UTC), "Binance SOLUSDT open interest hits ATH" (Exchange, 15:30 UTC),
"Funding rate spikes to 0.08% on SOLUSD" (Funding, 16:55 UTC). The brief:
"SOLUSD funding at 0.08% (longs pay); 11M SOL unlock Nov 15 is days away so
not an overnight gap risk for a day trade. Binance OI at ATH suggests
speculative froth. No whale alerts." At 17:20 the price line reads
`SOLUSD 214.50 +2.1% vs session open 210.00 at 17:20 UTC  MOVING`. When a
symbol has no news, say so rather than padding the brief.

## What it never does

- Never invents or embellishes a story, a quote or a number.
- Never trades on news, and never tells the user to buy or sell because of a
  headline.
- Never hammers a server: one request per feed per symbol, a pause between
  calls, stays well under rate limits.

## Safety

Education and tooling, not financial advice. This skill only reads and
reports. Nothing places an order except `/crypto-broker`, after
`/crypto-risk` passes and the user types an explicit yes for that order.