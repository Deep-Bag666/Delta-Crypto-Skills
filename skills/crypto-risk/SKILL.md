---
name: crypto-risk
description: >
  Crypto Risk Manager. Checks every trade against your limits and stops anything
  over them, before it can reach the exchange. For a crypto day trade: a stop
  is required, the loss at the stop must fit your max loss per trade (measured
  from the higher of the plan's entry and a fresh mark price), reward:risk must
  meet your minimum, the 24h total risk must fit your daily loss limit, no more
  than your trades per 24h, and no new entries when the market is halted. It
  also keeps the basics: blocked symbols, order size, position cap, equity
  buffer, leverage, short sales, options and spot, malformed or bad bracket
  orders, duplicates and a 24h order limit. Getting out is never blocked by a
  24h limit. Prints PASS or BLOCK with the reason and records the verdicts so
  crypto-broker only shows an order that passed. Use when the user says "check
  my order", "is this safe", "risk check", "does this break my rules", "can I
  take this trade", "how much have I risked today", or before /crypto-broker,
  always.
argument-hint: "[path to orders.json]"
---

# crypto-risk

The Crypto Risk Manager is the gate between a proposal and the exchange. Every
order written by crypto-budget or crypto-broker's flatten passes through it. A
BLOCK is final for that order: it does not go to the user for a yes, and it
does not go to the exchange. Most people who day trade lose money. These limits
keep each loss and each day's losses small. They do not make a trade win.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/check.py"                           # trader/ files; writes trader/state/crypto-risk.json
python3 "${CLAUDE_SKILL_DIR}/check.py" --json
python3 "${CLAUDE_SKILL_DIR}/check.py" --no-write                # look without recording
python3 "${CLAUDE_SKILL_DIR}/check.py" --now "2026-12-07 16:00"  # pin the clock (UTC)
```

## What it reads and writes

| file | what |
| --- | --- |
| `trader/orders.json` | the proposed orders (crypto-budget, or crypto-broker's flatten) |
| `trader/config.json` | the limits (crypto-budget ships `config.example.json`) |
| `trader/portfolio.json` | equity and positions; if missing, a fresh account funded with the budget |
| `trader/prices.json` | a fresh mark price raises the entry it measures risk from; also values positions |
| `trader/state/broker.json` | what was placed in the last 24h: duplicates, trades per 24h, daily loss, day trades |
| `trader/state/crypto-risk.json` | the verdicts it writes, with a fingerprint of each exact order |

## Entries and exits

An **entry** opens or adds to a position: a buy, or a sell that would go
short. An **exit** only reduces what you already hold. Getting out must
always be possible, so an exit is checked for format, asset and short sales
only. Every other rule (24h limits, loss, reward:risk, blocked list, size,
duplicates) turns into a warning for an exit, never a BLOCK.

## The checks

Orders are checked in file order, as if each passed order had filled, so a
batch that is fine order by order but breaks a limit together is caught.

| check | blocks when |
| --- | --- |
| format | no symbol, side not buy or sell, both or neither of size and notional, a limit order with no limit price; a bracket that is not whole contracts, not `gtc`, or misses its stop_loss_price or take_profit_price |
| asset | an option symbol while `allow_options` is false; spot or anything that is not a perpetual future |
| short | a sell of more than you hold (`allow_short` false) |
| blocked | (entries) the symbol is on the `blocked` list |
| size | (entries) under `min_order_usdt` or over `max_order_usdt` |
| position | (entries) the symbol would be over `max_position_pct` of the account |
| equity | (entries) the buy would leave less than the equity buffer, or need more margin than available |
| stop | (entries) no stop while `require_stop` is true (a bracket `stop_loss_price`, or the order's plan stop); a stop on the wrong side of the entry |
| loss | (entries) size x (entry minus stop) over `max_loss_per_trade_usdt` |
| reward:risk | (entries) (target minus entry) / (entry minus stop) under `min_reward_risk` |
| daily loss | (entries) the max losses at the stops of today's entries, plus this one, over `max_daily_loss_usdt` |
| trades | (entries) `max_trades_per_24h` entries already placed in last 24h |
| funding | (entries) estimated funding cost over `max_funding_pct` of position (optional) |
| liquidation | (entries) liquidation price within `liq_buffer_pct` of entry (optional) |
| duplicate | (entries) the same symbol and side twice in one batch, or already placed in last 24h |
| daily limit | (entries) `max_orders_per_24h` orders already placed in last 24h |
| halted | (entries) the symbol is halted on Delta Exchange |

How the numbers work:

- **The entry it measures from**: the limit price for a limit order. For a
  market order, the HIGHER of the plan's entry and a fresh mark price from
  `trader/prices.json` (under 15 minutes old). A plan written at 16:05 cannot
  understate the risk at 16:30 after the price ran up. An older price is not
  used, and it says so.
- **Daily loss** counts the full max loss of every entry placed in the last
  24h, win or lose, as crypto-broker logged it. Three full-size trades use up
  a $300 day.
- **The clock** is UTC, worked out in the tool, never from the computer's
  clock zone. Crypto trades 24/7. On exchange maintenance windows, new entries
  are blocked.
- **Funding risk** (optional): if `max_funding_pct` is set in config, checks
  that estimated funding cost for flat-by hours doesn't exceed that % of
  position notional.
- **Liquidation risk** (optional): if `liq_buffer_pct` is set, checks that
  liquidation price is at least that % away from entry.

Warnings do not block, but say them to the user: a LIVE account, a number
sent as a number instead of a string, a stop that lives only in the plan and
not at the exchange, a price too old to use, exchange maintenance today.

## Steps

1. If the price may have moved since the plan, refresh it first
   (crypto-alerts: `alerts.py quote BTCUSD --write`).
2. Run `check.py`. Exit code 0 means every order passed, 1 means at least one
   was blocked.
3. Tell the user the result in plain words, order by order: the max loss at
   the stop, reward:risk, and how much of today's limits it uses. For a
   BLOCK, give the reason and the fix (fewer contracts, a closer stop from
   crypto-exit, wait for maintenance to end, or skip the trade). Never change
   a limit yourself.
4. If the order changes in any way, run the check again. crypto-broker matches
   each order to its verdict by fingerprint, so an edited order is not ready
   until it passes again, and a verdict from yesterday does not count today.

## Example

The SOLUSD bracket from crypto-budget at 17:05 UTC on Tuesday Dec 7 2026, on
a fresh $10,000 testnet account with the example config:

```
PASS  #1 buy SOLUSD 33 contracts, entry
          entry 214.50 (the plan's entry), stop 211.50, target 217.50: risk 3.00 a contract
          max loss $99.00 (limit $100), reward:risk 1.00 (min 1.5)
          last 24h before this: 0 of 10 trades, $0 of $300 daily loss

1 passed, 0 blocked at 2026-12-07 17:05 UTC. Equity after passed orders: $9,300 (testnet account).
```

Wait, reward:risk 1.00 is under minimum 1.5! That would be BLOCKED. Let me fix:

```
BLOCK #1 buy SOLUSD 33 contracts, entry
          entry 214.50 (the plan's entry), stop 211.50, target 217.50: risk 3.00 a contract
          max loss $99.00 (limit $100), reward:risk 1.00 (min 1.5)
          last 24h before this: 0 of 10 trades, $0 of $300 daily loss
        - reward:risk: 1.00 under your 1.5 minimum
```

The fix: use 2R target in crypto-exit, or lower the stop (wider risk), or
accept lower reward:risk by changing config.

The same 33 contracts checked at 17:30 with the real 17:25 mark price (216.00)
in `trader/prices.json` are blocked twice: 33 x 4.50 = $148.50 at the stop,
and reward:risk 0.67. During exchange maintenance they are blocked by the
halted check. The 17:05 UTC sell that closes the position passes, even though
it's after the session: it is an exit.

## Rules

- A PASS only means the order is allowed to be shown to the user. It is not a yes.
- Every number comes from the config, the order, the portfolio, the prices or the broker log.
- Delta Exchange prices are public but can lag; the exchange's price is the one that fills, and a
  stop can fill worse than its price in a fast market.

## What it never does

It never places an order, never edits an order to make it pass, never
loosens a limit, never blocks a sell that only gets the user out, and never
treats a PASS as the user's yes.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.