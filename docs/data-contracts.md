# Data Contracts

JSON schemas for all files in `trader/` and `trader/state/`.

## trader/crypto-universe.json

Written by: `crypto-scanner universe`
Read by: `crypto-scanner daily/session`, `crypto-entry`

```json
[
  {
    "id": 15042,
    "symbol": "BNBUSD",
    "contract_type": "perpetual_futures",
    "settling_asset": {"symbol": "USDT", "id": 14},
    "underlying_asset": {"symbol": "BNB", "id": 24},
    "quoting_asset": {"symbol": "USDT", "id": 14},
    "tick_size": "0.001",
    "contract_value": "0.1",
    "contract_unit_currency": "BNB",
    "max_leverage_notional": "100000",
    "maintenance_margin": "0.5",
    "initial_margin": "1",
    "default_leverage": "100.000000000000000000",
    "volume_24h": 1234567.89,
    "turnover_24h": 98765432.10,
    "mark_price": 409.95,
    "index_price": 409.80
  }
]
```

## trader/watchlist.json

Written by: `crypto-scanner daily/session`
Read by: `crypto-news`, `crypto-entry`, `crypto-analyst`

```json
{
  "mode": "daily|session",
  "as_of": "2024-12-07T16:00:00+00:00",
  "session": "us",
  "session_start": "2024-12-07T16:00:00+00:00",
  "session_end": "2024-12-08T00:00:00+00:00",
  "cutoff": "2024-12-07T17:00:00+00:00",
  "universe": 250,
  "scanned": 245,
  "failed": 5,
  "hits": [
    {
      "symbol": "SOLUSD",
      "setup": "session_breakout",
      "detail": "close 214.50 > range high 213.00 (+0.70%)",
      "time": 1701999600,
      "range_high": 213.00,
      "range_low": 210.00,
      "breakout_price": 214.50,
      "mark_price": 214.50,
      "volume_24h": 50000000
    }
  ]
}
```

## trader/entry.json

Written by: `crypto-entry check --write` or `watch`
Read by: `crypto-exit`, `crypto-timemachine`, `crypto-budget`, `crypto-alerts`

```json
{
  "symbol": "SOLUSD",
  "setup": "session",
  "status": "triggered",
  "time": "2024-12-07T17:05:00+00:00",
  "price": 214.50,
  "level": 213.00,
  "level_desc": "range high 213.00",
  "candle": {
    "timestamp": 1701999300,
    "open": 212.80,
    "high": 215.00,
    "low": 212.50,
    "close": 214.50,
    "volume": 12345.67
  },
  "session": "us",
  "session_range": {
    "high": 213.00,
    "low": 210.00,
    "start": "2024-12-07T16:00:00+00:00",
    "end": "2024-12-07T20:00:00+00:00"
  },
  "interval": "5m",
  "entry_time": "2024-12-07T17:05:00+00:00"
}
```

## trader/plan.json

Written by: `crypto-exit plan --write`
Read by: `crypto-timemachine`, `crypto-budget`, `crypto-risk`, `crypto-alerts`, `crypto-broker`

```json
{
  "symbol": "SOLUSD",
  "side": "long",
  "setup": "session",
  "entry": 214.50,
  "entry_time": "2024-12-07T17:05:00+00:00",
  "stop": 211.50,
  "stop_rule": "session-mid",
  "stop_desc": "session-range midpoint: (213.00 + 210.00) / 2 = 211.50",
  "target": 217.50,
  "target_rule": "1R",
  "target_desc": "1R: 214.50 + 1 x 3.00 = 217.50",
  "risk_per_contract": 3.00,
  "reward_risk": 1.0,
  "flat_by_hours": 24,
  "flat_by_time": "2024-12-08T17:05:00+00:00",
  "est_funding_per_contract": 0.0012,
  "funding_rate": 0.0001
}
```

## trader/orders.json

Written by: `crypto-budget size --write` or `crypto-broker flatten`
Read by: `crypto-risk`, `crypto-broker`

```json
{
  "symbol": "SOLUSD",
  "side": "buy",
  "size": "33",
  "order_type": "market",
  "time_in_force": "gtc",
  "stop_loss_price": "211.50",
  "take_profit_price": "217.50",
  "leverage": "10",
  "margin_mode": "cross",
  "why": "session-range breakout on SOLUSD: 33 contracts, bound by your $100 max loss per trade (33 x 3.00 = $99.00 at the stop)",
  "plan": {
    "entry": 214.50,
    "stop": 211.50,
    "target": 217.50,
    "risk_per_contract": 3.00,
    "max_loss": 99.00,
    "setup": "session",
    "entry_time": "17:05 UTC",
    "flat_by_hours": 24
  }
}
```

Note: `why` and `plan` are metadata for risk/broker, never sent to Delta Exchange.

## trader/prices.json

Written by: `crypto-alerts quote --write`
Read by: `crypto-budget`, `crypto-risk`

```json
{
  "as_of": "2024-12-07T17:25:00+00:00",
  "prices": {
    "SOLUSD": 216.00,
    "BTCUSD": 47234.50,
    "ETHUSD": 3421.80
  }
}
```

## trader/portfolio.json

Written by: `crypto-broker` (fill, result)
Read by: `crypto-budget`, `crypto-risk`, `crypto-news`, `crypto-alerts`

```json
{
  "equity": 10000.00,
  "free_equity": 9000.00,
  "positions": [
    {
      "symbol": "SOLUSD",
      "side": "long",
      "size": "33",
      "entry_price": "214.55",
      "leverage": "10",
      "unrealized_pnl": 48.15
    }
  ],
  "last_update": "2024-12-07T17:30:00+00:00"
}
```

## trader/protocol-metrics.json

Written by: `crypto-analyst --metrics`
Read by: (reference)

```json
{
  "SOLUSD": {
    "symbol": "SOLUSD",
    "slug": "solana",
    "name": "Solana",
    "category": "Layer 1",
    "defillama": {
      "current_tvl": 8400000000
    },
    "coingecko": {
      "current_price": 214.50,
      "market_cap": 100000000000,
      "circulating_supply": 470000000,
      "max_supply": 580000000
    },
    "unlocks": [
      {"date": "2024-11-15", "amount": 11000000, "pct_of_supply": 2.3, "type": "ecosystem"}
    ],
    "quarterly": [
      {
        "quarter": "Q3 2024",
        "avg_tvl": 7500000000,
        "total_fees": 12000000,
        "yoy_tvl": "+35.2%",
        "yoy_fees": "+22.1%"
      }
    ],
    "as_of": "2024-12-07T16:00:00+00:00"
  }
}
```

## trader/whale-addresses.json

User-maintained, read by: `crypto-whales`

```json
{
  "ethereum": {
    "Binance Cold Wallet": [
      "0x28C6c06298d514Db089934071355E5743bf21d60"
    ],
    "Coinbase Cold Wallet": [
      "0x503828976D22510aad0201ac7EC88293211D40Fe"
    ]
  },
  "solana": {
    "Binance Hot Wallet": [
      "5tzmwq5v5v5v5v5v5v5v5v5v5v5v5v5v5v5v5v5v5"
    ]
  }
}
```

## State Files (trader/state/)

### alerts.json

Written/read by: `crypto-alerts`

```json
{
  "rung": {
    "sol-plan-stop:2024-12-07": "2024-12-07T17:30:00+00:00",
    "sol-plan-target:2024-12-07": "2024-12-07T18:15:00+00:00"
  }
}
```

### crypto-risk.json

Written by: `crypto-risk`, read by: `crypto-broker`

```json
{
  "verdicts": {
    "a1b2c3d4e5f6g7h8": {
      "verdict": "PASS",
      "reason": "all checks passed",
      "date": "2024-12-07",
      "time": "2024-12-07T17:10:00+00:00"
    }
  }
}
```

Key: SHA256 fingerprint of order (symbol, side, size, order_type, limit_price, stop_loss, take_profit, leverage, margin_mode)[:16]

### broker.json

Written by: `crypto-broker`, read by: `crypto-risk`

```json
{
  "orders": [
    {
      "time": "2024-12-07T17:10:00+00:00",
      "order": {...},
      "status": "placed",
      "reply": "yes",
      "fingerprint": "a1b2c3d4e5f6g7h8",
      "exchange_id": "delta-12345",
      "filled_qty": 33,
      "filled_price": 214.55
    }
  ],
  "fills": [
    {
      "time": "2024-12-07T18:00:00+00:00",
      "symbol": "SOLUSD",
      "side": "sell",
      "qty": 33,
      "price": 217.50,
      "type": "fill"
    }
  ]
}
```

### whales.json

Written/read by: `crypto-whales`

```json
{
  "seen": {
    "whale:0xabc123...": {"time": 1701999600, "symbol": "SOLUSD"},
    "oi:BTCUSD:1701999600": {"time": 1701999600, "symbol": "BTCUSD"}
  }
}
```

### timemachine.json

Written by: `crypto-timemachine run --write`

```json
{
  "plan": {
    "symbol": "SOLUSD",
    "entry": 214.50,
    "stop": 211.50,
    "target": 217.50,
    "risk": 3.00,
    "target_r": 1.0,
    "flat_by_hours": 24
  },
  "mc": [...],
  "history": [...],
  "verdict": [...],
  "seed": 19,
  "as_of": "2024-12-07T17:15:00+00:00"
}
```

## trader/config.json

User configuration (gitignored)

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
  "delta_api_key": "YOUR_KEY",
  "delta_api_secret": "YOUR_SECRET",
  "delta_api_passphrase": "YOUR_PASSPHRASE",
  "etherscan_api_key": "YOUR_KEY",
  "whale_alert_api_key": "YOUR_KEY",
  "solscan_api_key": "YOUR_KEY",
  "defillama_api_key": "YOUR_KEY",
  "coingecko_api_key": "YOUR_KEY",
  "perpetual_symbols": ["BTCUSD", "ETHUSD", "SOLUSD", ...]
}
```

## Versioning

All contracts are version 1.0.0. Breaking changes will increment major version.