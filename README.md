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
| **crypto-scanner** | `scan.py universe/daily/session` | Scan perpetual futures for session breakouts, funding extremes, basis divergence |
| **crypto-news** | `news.py` | Monitor crypto headlines (CoinDesk, The Block), on-chain whale alerts, funding rates |
| **crypto-entry** | `entry.py check/watch/watchlist` | Candle-by-candle session range breakout entry timer |
| **crypto-exit** | `exit.py plan/show` | Pre-trade stop/target planner (session-mid, ATR, %, R-multiples) |
| **crypto-timemachine** | `timemachine.py run/chart` | 10,000 Monte Carlo replays + historical backtest with funding costs |
| **crypto-budget** | `size.py` | Position sizing to max loss per trade, leverage-aware, Delta bracket orders |
| **crypto-risk** | `check.py` | 24h rolling risk gate (max loss, trades, R:R, liquidation, funding) |
| **crypto-broker** | `ticket.py show/approve/result/fill/flatten/log` | Delta Exchange order execution (testnet/mainnet), 3-gate approval |
| **crypto-alerts** | `alerts.py clock/add/check/quote/list/reset` | Price/stop/target/funding/session alerts, writes prices for risk/sizing |
| **crypto-analyst** | `metrics.py` | On-chain metrics (DefiLlama TVL/revenue, CoinGecko, token unlocks) |
| **crypto-whales** | `whales.py check/watch/oi/fetch` | Large ERC-20 transfers, Delta OI tracking, known whale address labels |

## Master Orchestrator

| Agent | Command | Purpose |
|-------|---------|---------|
| **TradingMaster_X** | `scripts/trading_master_x.py` | Master orchestrator: 9-phase workflow, scan mode, 5-second trade monitor |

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

## TradingMaster_X Master Orchestrator

```bash
# Evaluate a trade
python3 scripts/trading_master_x.py BTCUSD --direction long --timeframe intraday

# Monitor an active trade (loops every 5 seconds)
python3 scripts/trading_master_x.py BTCUSD --direction long --timeframe intraday --monitor

# Scan for setups
python3 scripts/trading_master_x.py --mode scan --watchlist BTCUSD,ETHUSD
```

## Configuration

Edit `trader/config.json`:

```json
{
  "exchange": "delta",
  "exchange_env": "testnet",
  "delta_environment": "testnet",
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
| `trader/watchlist.json` | scanner | news, entry, analyst |
| `trader/entry.json` | entry | exit, timemachine, budget, alerts |
| `trader/plan.json` | exit | timemachine, budget, risk, alerts, broker |
| `trader/orders.json` | budget | risk, broker |
| `trader/prices.json` | alerts | budget, risk |
| `trader/portfolio.json` | broker | budget, risk, news, alerts |
| `trader/protocol-metrics.json` | analyst | (reference) |
| `trader/state/alerts.json` | alerts | alerts |
| `trader/state/crypto-risk.json` | risk | broker |
| `trader/state/broker.json` | broker | risk |
| `trader/state/whales.json` | whales | whales |
| `trader/state/timemachine.json` | timemachine | (reference) |

## Safety Features

- **Paper trading by default** - `paper: true` in config
- **Three-gate execution** - risk PASS + user "yes" + Claude Allow once
- **API keys in config only** - never in chat or code
- **Exits never blocked** - flatten orders always allowed
- **No options/spot** - perpetual futures only unless explicitly enabled
- **All prices marked unofficial** - Delta mark prices can lag

## TradingMaster_X 9-Phase Workflow

| Phase | Description |
|-------|-------------|
| **Phase 0** | Pre-flight: high-impact events, kill switch, free margin check |
| **Phase 1** | Market intelligence: NEWS + WHL + ANL in parallel |
| **Phase 2** | Confluence score 0-100 with weighted factors |
| **Phase 3** | Entry validation via crypto-entry |
| **Phase 4** | Risk & sizing via crypto-risk |
| **Phase 5** | Exit plan with TP ladder & time stop |
| **Phase 6** | Go/No-Go trade ticket (always produced) |
| **Phase 7** | Alerts setup via crypto-alerts |
| **Phase 8** | In-trade loop: re-check factors, tighten stop |
| **Phase 9** | Post-trade review: journal, win rate, expectancy |

## Development

### Run Tests
```bash
python3 -m py_compile skills/delta_client.py
for f in skills/crypto-*/*.py; do python3 -m py_compile "$f"; done

# Full test suite
python3 tests/test_suite.py
```

### Add a New Skill
1. Create `skills/crypto-newskill/{SKILL.md, newskill.py}`
2. Follow existing patterns for config, data files, and CLI
3. Update this README

## Documentation

- [Architecture](docs/architecture.md) - System architecture
- [Data Contracts](docs/data-contracts.md) - JSON schemas for state files
- [Data Sources](docs/data-sources.md) - External API references
- [Workflow](docs/workflow.md) - Detailed workflow documentation
- [Branding](branding.md) - Logo, colors, typography guide
- [Agents](AGENTS.md) - Agent specifications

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