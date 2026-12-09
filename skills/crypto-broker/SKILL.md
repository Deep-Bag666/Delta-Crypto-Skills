---
name: crypto-broker
description: >
  Crypto Order Executor. Sends approved orders to Delta Exchange, testnet by
  default, never without your yes. Shows each order as a plain ticket (a
  bracket shows its stop-loss, take-profit and the max loss at the stop) plus
  the exact JSON for Delta Exchange's place_order, records your yes word for
  word, then Claude's own Allow once / Deny card asks again. Builds the sell
  ticket that closes a day trade by your flat-by time, records fills, and logs
  each trade's max loss so crypto-risk can hold the 24h limit. Covers setting
  up Delta Exchange API keys (testnet by default, keys in env vars, never in
  chat), and setting order tools to "Needs approval". Use when the user says
  "place the order", "buy it", "execute", "send it to my exchange", "close my
  position", "flatten", "get me out", "connect Delta Exchange", "set up
  testnet", or after /crypto-risk passes.
argument-hint: "[order number]"
---

# crypto-broker

The Crypto Order Executor is the only skill in this pack that can lead to a
real order, so it is the strictest. An order reaches the market only after
three separate gates, every time, for every order:

1. **crypto-risk passed this exact order today** (matched by fingerprint).
2. **The user typed an explicit yes for this one order** in the chat.
3. **The user clicked Allow once** on Claude's own permission card, which
   appears because the order tool is set to "Needs approval".

Two yeses from the user, one PASS from the rules. No yes, no order.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/ticket.py" show                     # every ticket, READY or not
python3 "${CLAUDE_SKILL_DIR}/ticket.py" approve --index 1 --reply "yes"
python3 "${CLAUDE_SKILL_DIR}/ticket.py" result --index 1 --status placed --exchange-id ID --filled-qty 33 --filled-price 214.55
python3 "${CLAUDE_SKILL_DIR}/ticket.py" fill --symbol SOLUSD --side sell --qty 33 --price 217.50
python3 "${CLAUDE_SKILL_DIR}/ticket.py" flatten --symbol SOLUSD --qty 33
python3 "${CLAUDE_SKILL_DIR}/ticket.py" log
```

`ticket.py` never talks to an exchange. It renders tickets, checks that a
reply is a real yes for that order, builds the flatten ticket, and keeps the
log in `trader/state/broker.json`. `--now "2026-12-07 16:00"` pins the clock
(UTC).

## What it reads and writes

| file | what |
| --- | --- |
| `trader/orders.json` | the proposed orders (crypto-budget writes it; `flatten` replaces it) |
| `trader/state/crypto-risk.json` | crypto-risk's verdicts; only a PASS from today is READY |
| `trader/state/broker.json` | every yes, no, placed, failed and filled, with each entry's max loss |
| `trader/portfolio.json` | equity and contracts, updated by `fill` and by `result --filled-qty` |
| `trader/plan.json` | the flat-by hours for `flatten` |

## Setup: Delta Exchange API

Delta Exchange provides REST API for trading. The user creates API keys in the
Delta Exchange dashboard.

1. The user makes a Delta Exchange account and creates **testnet** API keys in
   the Delta Exchange testnet dashboard (testnet.delta.exchange). Testnet keys
   are separate from mainnet keys.
2. The user adds the keys to `trader/config.json`:
   ```json
   {
     "delta_api_key": "your_testnet_key",
     "delta_api_secret": "your_testnet_secret",
     "delta_api_passphrase": "your_testnet_passphrase",
     "exchange_env": "testnet",
     "paper": true
   }
   ```
   **Keys never go in the chat.** Never ask for them, never read this file
   back into the conversation, and if the user pastes a key anyway, tell them
   to delete that message and make new keys in the Delta dashboard.
3. In Claude Code, keep the order tool on ask in `.claude/settings.json`:
   `"permissions": {"ask": ["mcp__mushrooms__Delta_Exchange:rowxvuezrvvi"]}`,
   and never put an order tool in `allow`.

## Bracket orders on Delta Exchange

Delta Exchange's place_order takes `stop_loss_price` and `take_profit_price`.
When either is present, the exchange creates a bracket order. The stop-loss
and take-profit wait at the exchange as two orders that cancel each other.
They are GTC orders.

## Steps: the entry

1. `ticket.py show`. Only READY tickets go to the user. A ticket that is NOT
   READY or BLOCKED goes back to `/crypto-risk`.
2. Show ONE ticket and ask: "Place this order? Reply yes or no." One order
   per question. Never offer "yes to all".
3. Run `ticket.py approve --index N --reply "<the user's reply, word for word>"`.
   If it prints "Not recorded", the reply was not an explicit yes for this
   order (for example "sure", "yes to all", or a yes that names a different
   symbol or amount). Ask again. Never turn a reply into a yes yourself.
4. Only after "Recorded your yes", call the Delta Exchange place_order MCP
   tool with exactly the JSON the ticket printed. Claude's card appears:
   Allow once or Deny.
5. Record what happened: `ticket.py result --index N --status placed
   --exchange-id <id> --filled-qty Q --filled-price P` (the fill from the
   response or get_open_position), or `--status denied`, or `--status failed`
   with `--note`. A failed order is not retried without a new check and a new
   yes. The log keeps the entry's max loss for crypto-risk's 24h limit.

## Steps: while it is open, and out by flat-by

- crypto-alerts watches the stop, the target and the flat-by time
  (`alerts.py add --from-plan`). The bracket's own orders do the stopping.
- When the stop-loss or the take-profit fills, record it:
  `ticket.py fill --symbol SOLUSD --side sell --qty 33 --price 211.50`.
- By `flat_by_hours` (24h default), anything still open gets closed:
  1. Ask Delta Exchange how many contracts are held: get_positions.
  2. `ticket.py flatten --symbol SOLUSD --qty 33` writes a market sell for those
     contracts to `trader/orders.json`.
  3. `/crypto-risk`. A sell that only closes what the user holds is never
     blocked by the 24h limits.
  4. `ticket.py show`, then the user's yes for that one order, as above.
  5. The bracket's stop-loss and take-profit still hold those contracts, so
     Delta Exchange rejects a new sell until they are canceled: get_open_orders
     shows them; cancel_order each one. Then place_order with the ticket, then `result`.

## Example

```
ORDER 1 of 1, TESTNET account, Delta Exchange
  BUY 33 SOLUSD, market, GTC
  stop-loss 211.50
  take-profit 217.50
  leverage 10x cross
  max loss about $99.00 if the stop fills at 211.50 (it can fill worse in a fast market)
  why: session-range breakout on SOLUSD: 33 contracts, bound by your $100 max loss per trade (33 x 3.00 = $99.00 at the stop)
  READY: crypto-risk PASS, waiting for your yes
  Delta Exchange place_order JSON:
    {"symbol": "SOLUSD", "side": "buy", "size": "33", "order_type": "market",
     "time_in_force": "gtc", "stop_loss_price": "211.50", "take_profit_price": "217.50",
     "leverage": "10", "margin_mode": "cross"}
```

The user replies "yes". Claude records it, calls place_order, and the card
reads "Claude wants to use Delta Exchange place_order" with that JSON and two
buttons: Allow once, Deny. Allow once sends it to the testnet account. The
`why` and the plan stay in the file; they are never sent.

## What it never does

- Never places an order without all three gates, and never two orders on one yes.
- Never places orders from a scheduled or background task: nobody is there to say yes.
- Never asks for, reads, stores or repeats API keys or passwords.
- Never switches `exchange_env` or `"paper"` to mainnet. The user does that themselves.
- Never calls close_all_positions, cancel_all_orders, option or spot order tools on its own.
- Never promises a fill price: a market order and a stop fill at whatever the market gives.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.