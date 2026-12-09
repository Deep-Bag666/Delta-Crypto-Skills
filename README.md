<<<<<<< HEAD
# Delta Exchange Crypto Trading Skills

A complete suite of 11 trading skills for systematic crypto day trading on **Delta Exchange** perpetual futures. Adapted from the original US equities trading skills for 24/7 crypto markets.

> **Created by Deep Bag**

## Overview

These skills implement a disciplined, risk-managed workflow for crypto day trading:

```
scan → news → entry → exit → timemachine → budget → risk → broker → alerts
```

Each skill is a standalone Python tool with a markdown specification. They communicate through JSON files in `trader/` and `trader/state/`.

## Skills

| Skill | Command | Purpose |
|-------|---------|---------|
| **crypto-scanner** | `/crypto-scanner` | Scan ~250 perpetual futures for session breakouts, funding extremes, basis divergence |
| **crypto-news** | `/crypto-news` | Monitor crypto headlines (CoinDesk, The Block), on-chain whale alerts, funding rates |
| **crypto-entry** | `/crypto-entry` | Candle-by-candle session range breakout entry timer |
| **crypto-exit** | `/crypto-exit` | Pre-trade stop/target planner (session-mid, ATR, %, R-multiples) |
| **crypto-timemachine** | `/crypto-timemachine` | 10,000 Monte Carlo replays + historical backtest with funding costs |
| **crypto-budget** | `/crypto-budget` | Position sizing to max loss per trade, leverage-aware, Delta bracket orders |
| **crypto-risk** | `/crypto-risk` | 24h rolling risk gate (max loss, trades, R:R, liquidation, funding) |
| **crypto-broker** | `/crypto-broker` | Delta Exchange order execution (testnet/mainnet), 3-gate approval |
| **crypto-alerts** | `/crypto-alerts` | Price/stop/target/funding/session alerts, writes prices for risk/sizing |
| **crypto-analyst** | `/crypto-analyst` | On-chain metrics (DefiLlama TVL/revenue, CoinGecko, token unlocks) |
| **crypto-whales** | `/crypto-whales` | Large ERC-20 transfers, Delta OI tracking, known whale address labels |

## Quick Start

### 1. Install Dependencies
```bash
# Standard library only - no pip packages required!
python3 --version  # 3.8+
```

### 2. Configure
```bash
cp trader/config.example.json trader/config.json
# Edit trader/config.json with your Delta Exchange API keys and risk params
```

### 3. Run the Workflow
```bash
# Fetch perpetual futures universe
python3 skills/crypto-scanner/scan.py universe

# Pre-session scan (e.g., US session)
python3 skills/crypto-scanner/scan.py daily --session us

# Check news on watchlist
python3 skills/crypto-news/news.py

# Watch for entry on a symbol
python3 skills/crypto-entry/entry.py check SOLUSD --write

# Plan exit from entry
python3 skills/crypto-exit/exit.py plan --from-entry --write

# Run time machine simulation
python3 skills/crypto-timemachine/timemachine.py run --from-plan --write

# Size the trade
python3 skills/crypto-budget/size.py --write

# Risk check
python3 skills/crypto-risk/check.py

# Approve and place order (requires Delta Exchange API keys)
python3 skills/crypto-broker/ticket.py show
python3 skills/crypto-broker/ticket.py approve --index 1 --reply "yes"
# Then call Delta Exchange place_order MCP tool

# Set alerts
python3 skills/crypto-alerts/alerts.py add --from-plan
```

## Configuration

Edit `trader/config.json`:

```json
{
  "exchange": "delta",
  "exchange_env": "testnet",
  "quote_currency": "USDT",
  "budget": 10000,
  "cash_buffer_pct": 10,
  "max_loss_per_trade_usdt": 100,
  "max_position_pct": 50,
  "max_order_usdt": 5000,
  "min_order_usdt": 10,
  "max_daily_loss_usdt": 300,
  "max_trades_per_24h": 10,
  "min_reward_risk": 1.5,
  "require_stop": true,
  "allow_leverage": true,
  "max_leverage": 20,
  "margin_mode": "cross",
  "active_sessions": ["asian", "european", "us"],
  "flat_by_hours": 24,
  "blocked_symbols": [],
  "paper": true,
  "delta_api_key": "YOUR_TESTNET_KEY",
  "delta_api_secret": "YOUR_TESTNET_SECRET",
  "delta_api_passphrase": "YOUR_TESTNET_PASSPHRASE",
  "etherscan_api_key": "YOUR_ETHERSCAN_KEY",
  "whale_alert_api_key": "YOUR_WHALEALERT_KEY"
}
```

## Delta Exchange API Setup

1. Create account at [testnet.delta.exchange](https://testnet.delta.exchange) (testnet) or [delta.exchange](https://delta.exchange) (mainnet)
2. Generate API keys in dashboard
3. Add keys to `trader/config.json`
4. Keep `exchange_env: "testnet"` and `paper: true` until verified

## Sessions (UTC)

- **Asian**: 00:00 - 08:00 UTC
- **European**: 08:00 - 16:00 UTC
- **US**: 16:00 - 24:00 UTC

## Data Files

| File | Written By | Read By |
|------|------------|---------|
| `trader/crypto-universe.json` | scanner | scanner, entry |
| `trader/watchlist.json` | scanner | news, entry |
| `trader/entry.json` | entry | exit, timemachine, budget |
| `trader/plan.json` | exit | timemachine, budget, alerts, broker |
| `trader/orders.json` | budget | risk, broker |
| `trader/prices.json` | alerts | budget, risk |
| `trader/portfolio.json` | broker | budget, risk, news |
| `trader/protocol-metrics.json` | analyst | - |
| `trader/state/alerts.json` | alerts | alerts |
| `trader/state/crypto-risk.json` | risk | broker |
| `trader/state/broker.json` | broker | risk |
| `trader/state/whales.json` | whales | whales |
| `trader/state/timemachine.json` | timemachine | - |

## Safety Features

- **Paper trading by default** - `paper: true` in config
- **Three-gate execution** - risk PASS + user "yes" + Claude Allow once
- **API keys in config only** - never in chat or code
- **Exits never blocked** - flatten orders always allowed
- **No options/spot** - perpetual futures only unless explicitly enabled
- **All prices marked unofficial** - Delta mark prices can lag

## Development

### Run Tests
```bash
python3 -m py_compile skills/delta_client.py
for f in skills/crypto-*/*.py; do python3 -m py_compile "$f"; done
```

### Add a New Skill
1. Create `skills/crypto-newskill/{SKILL.md, newskill.py}`
2. Follow existing patterns for config, data files, and CLI
3. Update this README

## License

MIT License - See [LICENSE](LICENSE)

## Disclaimer

**Education and tooling only. Not financial advice.** 

- These tools help you implement a disciplined process
- They do not predict markets or guarantee profits
- Most day traders lose money
- Paper trade extensively before using real funds
- You are responsible for your own trading decisions

## Author

**Deep Bag**

---
*Built for Delta Exchange perpetual futures trading*
=======
# delta-crypto-skills
Delta Exchange perpetual futures crypto trading skills — 12 specialized agents + TradingMaster_X master orchestrator with 9-phase workflow, deterministic tests, and comprehensive documentation
>>>>>>> 4b8b109239ab1ca6ea3ec7f6fd392f97ced22788
