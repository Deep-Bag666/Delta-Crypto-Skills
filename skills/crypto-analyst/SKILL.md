---
name: crypto-analyst
description: >
  Crypto Protocol Analyst. Reads a protocol's on-chain metrics and financials
  straight from public APIs (DefiLlama, CoinGecko, Glassnode-style) and sums
  up what changed: TVL, revenue, fees, token emissions, circulating supply,
  quarter by quarter, each against the same quarter a year earlier, with the
  trailing twelve months. Reads a protocol's forum/governance posts when you
  paste one. Use when the user says "how did Solana's metrics look", "analyze
  the protocol", "what changed this quarter", "is revenue growing", "check the
  TVL", "compare margins", "sum up the governance post", "does it have an
  unlock this week", or before trading a perpetual future around a protocol
  event.
argument-hint: "[symbols]"
---

# crypto-analyst

Protocol fundamentals move perpetual futures more than anything else on the
calendar, and the token unlock schedule is written to put the best number
first. This skill reads the metrics the protocol actually publishes on-chain,
lines them up quarter by quarter, and says plainly what changed. For a day
trader it answers two questions before a trade: what did the last period say,
and is the next unlock/event inside this trade?

Tool in this folder (standard library Python; optional API keys for premium
sources in trader/config.json):

```bash
python3 "${CLAUDE_SKILL_DIR}/metrics.py" --help
```

It needs API keys for premium sources (`defillama_api_key`, `coingecko_api_key`,
`glassnode_api_key` in `trader/config.json`). Without keys it uses public
endpoints with rate limits.

## What it reads and writes

- Reads DefiLlama TVL/revenue API, CoinGecko market data, token unlock
  schedules (from TokenUnlocks or similar), governance forums.
- Writes `trader/protocol-metrics.json` with `--metrics`: one row per protocol
  (TTM revenue, fees, TVL, circulating supply, inflation rate), for your
  notes or a spreadsheet. `metrics.example.json` in this folder is a real run.
- Governance posts: the tool does not fetch automatically. If the user pastes
  one (or the protocol's forum has it), read it and sum up what the team said
  changed: revenue, emissions, upgrades, anything they declined to answer.
- The next unlock/event date is in the unlock schedule. Look for it in the
  metrics output or on the protocol's dashboard, and say where it came from.

## The rules

- **On-chain numbers first.** The table comes from verifiable on-chain data.
  Use the governance post for context (guidance, roadmap), and say which
  numbers came from where.
- **Compare like with like.** Growth is against the same quarter a year
  earlier. Quarter-on-quarter changes are shown but many protocols are
  seasonal.
- **Say what is derived.** Some metrics are calculated (e.g., fully diluted
  valuation = price * max supply). Mark derived metrics clearly.
- **Say when the data lags.** API data can trail on-chain reality. When the
  newest data is older than expected, the tool prints a NOTE with the link:
  check the protocol's dashboard directly before summarising.
- **Flag tokenomics changes.** When emissions change, or a large unlock is
  coming, the tool says so. Inflation rate is highlighted.

## Steps

1. Run it for the protocols in question (or the symbols on
   `trader/watchlist.json` mapped to protocols):

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/metrics.py" SOL USD
   python3 "${CLAUDE_SKILL_DIR}/metrics.py" BTC ETH SOL --metrics trader/protocol-metrics.json
   ```

   `--quarters 8` shows two years, `--json` everything machine-readable.
2. Open the protocol's dashboard (DefiLlama, Token Terminal, etc.) and the
   governance forum when the numbers need context, and read them.
3. Write the summary: one line on the quarter (revenue, fees, TVL, growth),
   one on tokenomics (emissions, unlocks, inflation), one on anything unusual
   (a parameter change, a large unlock, data that lags), and the links. Plain
   words, real numbers, no adjectives the numbers do not support.
4. If the next unlock/event falls inside the planned trade (a 24h hold), say
   it before `/crypto-exit` sets the stop: a stop does not protect against a
   gap from an unlock, the price can open past it.

## Example

`metrics.py SOL` (run 2026-12-07): quarter ending 2026-09-30 (Q3 2026),
revenue $45.2M, +18% against a year earlier, fees $12.1M (+22%), TVL $8.4B
(+35%), circulating supply 470M (+2.1%), inflation 6.8% annualized. The tool
flags a 11M SOL unlock on Nov 15 (2.3% of supply). Summary: "Solana Q3
revenue grew 18% YoY to $45M. TVL at $8.4B. 11M SOL unlock Nov 15 is days
away; a day trade that closes within 24h is not exposed to it; anything held
longer is."

## What it never does

- Never says a token is cheap, expensive, a buy or a sell. It reports what
  the on-chain data shows.
- Never invents a number the data does not have, or estimates a quarter it
  cannot derive.
- Never calls an API without the User-Agent, and stays well under rate limits.

## Safety

Education and tooling, not financial advice. This skill only reads public
data. Nothing places an order except `/crypto-broker`, after `/crypto-risk`
passes and the user types an explicit yes for that order.