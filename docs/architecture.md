# Architecture Overview

## System Design

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DELTA CRYPTO TRADING SKILLS                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐       │
│  │   SCANNER   │──│    NEWS     │──│    ENTRY    │──│    EXIT     │       │
│  │             │  │             │  │             │  │             │       │
│  │ • Universe  │  │ • Headlines │  │ • Session   │  │ • Stop/     │       │
│  │ • Daily     │  │ • On-chain  │  │   range     │  │   Target    │       │
│  │ • Session   │  │ • Funding   │  │ • Volume    │  │ • R-mult    │       │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘       │
│         │                │                │                │               │
│         ▼                ▼                ▼                ▼               │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                        SHARED DATA LAYER (trader/)                   │   │
│  │  crypto-universe.json  watchlist.json  entry.json  plan.json       │   │
│  │  orders.json  prices.json  portfolio.json  protocol-metrics.json   │   │
│  │  state/alerts.json  state/crypto-risk.json  state/broker.json      │   │
│  │  state/whales.json  state/timemachine.json                          │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│         │                │                │                │               │
│         ▼                ▼                ▼                ▼               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐       │
│  │ TIME MACHINE│  │   BUDGET    │  │    RISK     │  │   BROKER    │       │
│  │             │  │             │  │             │  │             │       │
│  │ • 10k MC    │  │ • 4 limits  │  │ • 24h roll  │  │ • 3 gates   │       │
│  │ • History   │  │ • Leverage  │  │ • Fingerprint│  │ • Delta API │       │
│  │ • Funding   │  │ • Contracts │  │ • Exits OK  │  │ • Brackets  │       │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘       │
│         │                │                │                │               │
│         ▼                ▼                ▼                ▼               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐       │
│  │   ALERTS    │  │  ANALYST    │  │   WHALES    │  │  DELTA CLI  │       │
│  │             │  │             │  │             │  │             │       │
│  │ • Price     │  │ • TVL/Rev   │  │ • ERC-20    │  │ • REST API  │       │
│  │ • Stop/TP   │  │ • Unlocks   │  │ • OI Delta  │  │ • Auth      │       │
│  │ • Funding   │  │ • Quarterly │  │ • Labels    │  │ • Sessions  │       │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘       │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Data Flow

### 1. Scan Phase
```
Delta Exchange /v2/products → crypto-universe.json
Delta Exchange /v2/history/candles (1D) → watchlist.json (hits)
Delta Exchange /v2/tickers (24h vol) → liquidity filter
```

### 2. News Phase
```
RSS (CoinDesk, The Block, Decrypt) → headlines
WhaleAlert API → large transfers
Delta Exchange funding rates → funding alerts
Session open prices → pct move alerts
```

### 3. Entry Phase
```
Delta Exchange /v2/history/candles (5m) → session range
Wait for closed candle > range high → entry.json
```

### 4. Exit Phase
```
entry.json + config → plan.json (stop, target, risk, R:R, flat-by)
```

### 5. Time Machine Phase
```
Delta Exchange 60d 5m candles → session pool
Monte Carlo (10k) + Historical backtest → timemachine.json
```

### 6. Budget Phase
```
plan.json + config + prices.json + portfolio.json → orders.json (Delta format)
```

### 7. Risk Phase
```
orders.json + config + portfolio + prices + broker log → crypto-risk.json (PASS/BLOCK)
```

### 8. Broker Phase
```
orders.json (PASS only) + user "yes" + Claude Allow → Delta place_order
Fills → portfolio.json + broker.json
```

## Shared Client (delta_client.py)

Single source of truth for Delta Exchange API:

- **Public endpoints**: products, tickers, candles, funding rates, OI
- **Private endpoints**: wallet, positions, orders, fills
- **Authentication**: HMAC-SHA256 with timestamp
- **Environment**: testnet/mainnet switch
- **Utilities**: session times, funding times, price formatting

## Session Model (UTC)

```
00:00 ────────────────── 08:00 ────────────────── 16:00 ────────────────── 24:00
│        ASIAN          │       EUROPEAN        │         US           │
│    (Tokyo, Sydney)    │    (London, Frankfurt)│    (New York)       │
│                                                                       │
│  Session range: 00-04  │  Session range: 08-12  │  Session range: 16-20
│  Scan at 23:00 prev    │  Scan at 07:00         │  Scan at 15:00      
```

## Risk Model

### 24-Hour Rolling Window (not calendar day)
- Max loss: sum of max losses at stops for all entries in last 24h
- Max trades: count of entries in last 24h
- Max orders: count of all orders in last 24h
- Exits never count against limits

### Entry Price for Risk
```
Market order: max(plan_entry, fresh_mark_price) if mark < 15 min old
Limit order: limit_price
```

### Fingerprint Verification
- Order fingerprint = SHA256(key fields)[:16]
- Verdict cached by fingerprint + date
- Any order change = new fingerprint = re-check required

## Configuration Hierarchy

```
trader/config.json (user, gitignored)
    │
    ├── Budget & Risk Limits
    ├── Exchange Settings (API keys, testnet/mainnet)
    ├── Session Config (active_sessions, flat_by_hours)
    ├── Leverage & Margin (allow_leverage, max_leverage, margin_mode)
    └── Symbol Filters (blocked, perpetual_symbols)
```

## File Contracts

Each skill reads/writes specific JSON files. See [DATA_CONTRACTS.md](DATA_CONTRACTS.md) for schemas.

## Safety Invariants

1. **Paper default**: `config.json` must have `"paper": true` by default
2. **Three gates**: Risk PASS + User "yes" + Claude Allow once
3. **Keys in config only**: Never in code, chat, or logs
4. **Exits always allowed**: No 24h limit on position-closing orders
5. **No predictions**: All outputs labeled as unofficial/delayed
6. **No leverage by default**: `allow_leverage: false` unless user enables