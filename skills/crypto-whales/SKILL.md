---
name: crypto-whales
description: >
  Crypto Whale Tracker. Watches on-chain whale movements for protocols you
  trade: large exchange deposits/withdrawals, known whale address activity,
  large perp position changes (open interest), and funding rate arbitrage
  positions. Alerts once per new significant movement, and turns each into
  clean rows (protocol, address label, symbol, direction, amount USD, time,
  exchange). Flags movements in symbols you hold. Use when the user says "what
  are whales doing", "track BTC whales", "large SOL movements", "whale
  alerts", "did any whale deposit BTC", "alert me on large withdrawals", or
  "run the whale tracker".
argument-hint: "[symbol] [--read]"
---

# crypto-whales

Large holders ("whales") move markets. Their deposits to exchanges often
precede sells; withdrawals often precede holds. Exchange cold wallets, foundation
wallets, and known whale addresses are public on-chain. This skill watches
those addresses, notices the moment a large movement appears, and reads it for
you.

It is fast. It is not early. A whale deposit is often hours or days before a
sell. There is no inside information here: only public on-chain data, read
quickly. Say that every time.

Tool in this folder (standard library Python; optional API keys for premium
sources in trader/config.json):

```bash
python3 "${CLAUDE_SKILL_DIR}/whales.py" --help
```

## What it reads and writes

- Reads Etherscan/BscScan/Polygonscan/etc. API for ERC-20 transfers
  (needs API key in `trader/config.json`: `etherscan_api_key`, etc.)
- Reads Delta Exchange open interest changes for perp position tracking
- Reads known whale address lists (exchange cold wallets, foundation wallets,
  VC wallets) from `trader/whale-addresses.json`
- Writes `trader/state/whales.json` (the tx hashes already shown, so each
  movement alerts once) and keeps a cache of address labels.
- Reads `trader/portfolio.json` (if it exists) to flag movements in what you hold.

## The rules

- **Quote the chain, not a tracker.** Every row comes from the on-chain
  transaction, with its hash and link to the block explorer. Third-party
  trackers are fine for browsing but can mislabel addresses. The chain wins.
- **Amounts are exact.** "1,234.56 SOL ($264,321)", never "about $260k".
- **Label matters.** "Binance Cold Wallet", "Solana Foundation", "Jump Trading",
  "Wintermute", "Unknown Whale". The tool reads labels from the address list.
- **Say the context.** Each row shows: protocol, from label, to label, symbol,
  amount, USD value, time, exchange (if deposit/withdrawal).
- **Flag perp positioning.** Large open interest changes on Delta Exchange
  with funding rate context: "BTCUSD OI +$50M, funding 0.08% (longs pay)".

## Step 1: what has moved

```bash
python3 "${CLAUDE_SKILL_DIR}/whales.py" check --symbol SOLUSD --hours 24
python3 "${CLAUDE_SKILL_DIR}/whales.py" check --all --hours 12
python3 "${CLAUDE_SKILL_DIR}/whales.py" check --symbol BTCUSD --min-usd 1_000_000
```

`--min-usd` sets the minimum USD value to alert (default $100,000).
`--hours` looks back that many hours. Exit code 1 means nothing new.

## Step 2: watch for new ones

```bash
python3 "${CLAUDE_SKILL_DIR}/whales.py" watch --symbol SOLUSD --min-usd 500000
```

Shows only movements not seen at the last check, and records them in the state
file. Run it with `/loop 15m` or a scheduled task.

## Step 3: read a transaction

```bash
python3 "${CLAUDE_SKILL_DIR}/whales.py" fetch 0xabc123...
```

Fetches full transaction details and decodes token transfers.

## Example: a real alert

```
NEW Whale Movement: Solana (SOL)
  - Binance Cold Wallet -> Unknown Whale
  - 500,000 SOL ($107,500,000) withdrawn
  - 2026-12-07 14:32 UTC
  - Tx: 5x7a9... (solscan.io/tx/5x7a9...)
```

Then: "This is a public on-chain withdrawal from Binance. Large withdrawals
can precede holding or OTC deals, not necessarily selling. Check SOLUSD
funding and OI before acting. /crypto-scanner and /crypto-entry decide if
there is a trade today; then sized by /crypto-budget, checked by
/crypto-risk, placed by /crypto-broker only after their yes."

## Perp Position Tracking (Delta Exchange)

```bash
python3 "${CLAUDE_SKILL_DIR}/whales.py" oi --symbol BTCUSD --hours 24
```

Shows open interest changes with funding context:
```
BTCUSD Open Interest Changes (24h):
  16:00 UTC  OI +$120M (now $2.4B)  funding 0.03% (longs pay)
  12:00 UTC  OI -$80M  (now $2.3B)  funding -0.02% (shorts pay)
```

## What it never does

- Never says or implies a whale has inside information, or that copying a
  whale beats the market. No return claims.
- Never presents a tracker's label as ground truth without chain verification.
- Never places an order, and never copies options trades.
- Never automates any login or API key entry.

## Safety

- Education and tooling, not financial advice. Nothing in this pack is a
  recommendation to buy or sell anything.
- Paper trading by default (`"paper": true` in `trader/config.json`).
- Nothing places an order except `/crypto-broker`, and only after
  `/crypto-risk` passes AND the user types an explicit yes for that order in
  the chat, AND the exchange tool is set to "Needs approval" in Claude
  (Customize > Connectors > tool permissions) so Claude's own "Allow once /
  Deny" card appears too. Never "Always allow" an order tool.
- No options, margin, shorting or leverage unless the config allows it and
  the user confirms.
- Whale movements are PUBLIC on-chain data. This skill reads them fast; it
  has no inside information, and it says so.