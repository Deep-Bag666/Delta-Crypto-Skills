# Complete Trading Workflow

This guide walks through a full trading day using all 11 skills.

## Prerequisites

1. Delta Exchange account (testnet recommended to start)
2. API keys added to `trader/config.json`
3. Python 3.8+

```bash
# Verify setup
python3 -m py_compile skills/delta_client.py
for f in skills/crypto-*/*.py; do python3 -m py_compile "$f"; done
```

---

## Morning Routine (Before US Session)

### 1. Update Universe (Once per week)
```bash
python3 skills/crypto-scanner/scan.py universe
```
Output: `trader/crypto-universe.json` with ~250 perpetual futures

### 2. Pre-Session Scan (15:00 UTC for US session)
```bash
python3 skills/crypto-scanner/scan.py daily --session us --show 20
```
Output: `trader/watchlist.json` with hits like:
```
SOLUSD     session_breakout        close 214.50 > range high 213.00 (+0.70%)
BTCUSD     breakout_20d            close 47234 > 20d high 47100
ETHUSD     funding_extreme_long    funding 0.08% (shorts pay longs)
```

### 3. Morning News Brief
```bash
python3 skills/crypto-news/news.py --hours 12
```
Output: Brief per symbol with sources
```
SOLUSD:
  14:32 UTC [funding] SOLUSD funding 0.08% (longs pay)
  15:15 UTC [whale] Binance Cold Wallet -> Unknown: 500K SOL ($107M) withdrawn

BTCUSD:
  13:45 UTC [macro] Fed minutes signal rate pause
```

### 4. Check Analyst Metrics (Optional)
```bash
python3 skills/crypto-analyst/metrics.py SOLUSD BTCUSD --metrics trader/protocol-metrics.json
```

### 5. Check Whale Activity (Optional)
```bash
python3 skills/crypto-whales/whales.py check --symbols SOLUSD,BTCUSD --hours 24 --min-usd 500000
```

---

## During Session (Entry Phase)

### 6. Watch for Entry
```bash
# Check current status
python3 skills/crypto-entry/entry.py check SOLUSD --write

# Or watch continuously (in background)
python3 skills/crypto-entry/entry.py watch SOLUSD --until 20:00
```
Output when triggered:
```
SOLUSD  Sat 2024-12-07 17:05 UTC  session-range breakout on 5m candles
Session range 16:00-20:00: high $213.00, low $210.00
TRIGGERED 17:05 UTC at $214.50: the 17:00 candle closed above the range high (+0.70%)
```

### 7. Plan Exit Immediately
```bash
python3 skills/crypto-exit/exit.py plan --from-entry --write
```
Output:
```
Exit plan: SOLUSD long, Sat 2024-12-07, session-range breakout
  Entry         $214.50 at 17:05 UTC
  Stop          $211.50  session-range midpoint
  Target        $217.50  1R
  Risk a contract $3.00 (1.40%)
  Reward:risk   1.0
  Flat by       24 hours (17:05 UTC Sun)
  Est. funding  ~$0.0012 per contract per 8h
```

### 8. Run Time Machine
```bash
python3 skills/crypto-timemachine/timemachine.py run --from-plan --write
```
Output:
```
10,000 replays, 17:05 to 17:05 next day, seed 19.
  target first   31.2 %
  stop first     28.7 %
  neither        40.1 %
  green          52.3 %
  Price at flat-by: median 215.20, 90% between 208.40 and 222.80.
  Average R: +0.045 (after funding)
History: 59 sessions, 14 target, 16 stop, 5 neither. Avg R -0.021.
Close to a coin flip: target first 31.2% vs stop first 28.7%.
```

### 9. Size the Trade
```bash
python3 skills/crypto-budget/size.py --write
```
Output:
```
Limits at entry $214.50:
  max_loss        33 contracts  (max loss $100 / $3.00 risk)
  position_cap    23 contracts  (50% of $10000 = $5000 / $214.50)
  max_order       23 contracts  (max order $5000 / $214.50)
  equity          41 contracts  (equity $9000 / $214.50)

Result: 33 contracts = $7078.50 notional
  Margin required: $707.85 (10x cross)
  Max loss at stop: $99.00
  Reward:risk: 1.00
```

### 10. Risk Check
```bash
python3 skills/crypto-risk/check.py
```
Output:
```
PASS  #1 buy SOLUSD 33 contracts, entry
          entry 214.50 (plan entry), stop 211.50, target 217.50: risk 3.00
          max loss $99.00 (limit $100), reward:risk 1.00 (min 1.5)
          last 24h: 0 of 10 trades, $0 of $300 daily loss

1 passed, 0 blocked at 2024-12-07 17:10 UTC. Equity: $10000, free: $9000 (testnet).
```

> ⚠️ If BLOCKED: fix the issue (wider stop, smaller size, higher R:R) and re-run risk check.

---

## Order Execution

### 11. Approve Order
```bash
python3 skills/crypto-broker/ticket.py show
python3 skills/crypto-broker/ticket.py approve --index 1 --reply "yes"
```
Then **Claude's Allow once card appears** - click Allow once.

### 12. Record Result
```bash
# After fill (from Delta response or get_positions)
python3 skills/crypto-broker/ticket.py result --index 1 --status placed \
  --exchange-id 12345 --filled-qty 33 --filled-price 214.55
```

---

## Position Management

### 13. Set Alerts
```bash
python3 skills/crypto-alerts/alerts.py add --from-plan
```
Creates 3 alerts: stop, target, flat-by-24h

### 14. Monitor (every 5 min via /loop or cron)
```bash
python3 skills/crypto-alerts/alerts.py check
```
Output when hit:
```
ALERT plan stop for SOLUSD: SOLUSD mark $211.50 <= $211.50
```
Or at flat-by:
```
ALERT flat by 24h: it is 17:05 UTC (set for 24h from entry). If SOLUSD still open, close it.
```

### 15. Check Fills
```bash
# When stop/target fills
python3 skills/crypto-broker/ticket.py fill --symbol SOLUSD --side sell --qty 33 --price 211.50
```

### 16. Flatten at Flat-By (if still open)
```bash
# Check position
python3 -c "
from skills.delta_client import create_client_from_config
c = create_client_from_config()
print(c.get_positions())
"

# Build flatten order
python3 skills/crypto-broker/ticket.py flatten --symbol SOLUSD --qty 33

# Risk check (exits never blocked by 24h limits)
python3 skills/crypto-risk/check.py

# Approve flatten
python3 skills/crypto-broker/ticket.py approve --index 1 --reply "yes"
# Click Allow once on Claude's card

# Record result
python3 skills/crypto-broker/ticket.py result --index 1 --status placed --exchange-id 12346 --filled-qty 33 --filled-price 215.20
```

---

## End of Day

### 17. Review Log
```bash
python3 skills/crypto-broker/ticket.py log
```

### 18. Update Config (if needed)
Adjust budget, risk limits based on performance.

---

## Automation with /loop

```bash
# Monitor alerts every 5 minutes
/loop 5m /crypto-alerts check

# Monitor news every 15 minutes
/loop 15m /crypto-news

# Monitor whale movements every 15 minutes
/loop 15m /crypto-whales watch --symbols SOLUSD,BTCUSD --min-usd 500000
```

---

## Common Patterns

### Scan Multiple Sessions
```bash
for sess in asian european us; do
  python3 skills/crypto-scanner/scan.py daily --session $sess
  python3 skills/crypto-news/news.py
done
```

### Quick Position Check
```bash
python3 skills/crypto-alerts/alerts.py quote --holdings --write
python3 skills/crypto-risk/check.py
```

### Emergency Flatten
```bash
python3 skills/crypto-broker/ticket.py flatten --symbol SOLUSD --qty 33
python3 skills/crypto-risk/check.py  # Will PASS (exits allowed)
python3 skills/crypto-broker/ticket.py approve --index 1 --reply "yes"
# Allow once on Claude card
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| "No plan.json" | Run `crypto-exit plan --from-entry --write` |
| "Risk BLOCK: reward:risk" | Use 2R target in crypto-exit, or lower stop |
| "Order not READY" | Run `crypto-risk check.py` first |
| "API 429/5xx" | Wait, delta_client retries once |
| "No fills showing" | Check `trader/portfolio.json` and `trader/state/broker.json` |
| "Flat-by alert not firing" | Check `trader/state/alerts.json` for rung status |

---

## Safety Reminders

- ✅ **Testnet first** - Verify everything on testnet.delta.exchange
- ✅ **Paper trading** - Keep `"paper": true` until consistent
- ✅ **Three gates** - Risk PASS + your "yes" + Claude Allow once
- ✅ **Exits always allowed** - Never blocked by daily limits
- ✅ **No predictions** - All data is delayed/unofficial
- ✅ **Keys in config only** - Never in chat, code, or logs