---
name: crypto-budget
description: >
  Crypto Budget Manager. Sizes every position to your budget and your max loss
  per trade. Reads the trade plan from crypto-exit (entry, stop, target), finds
  the whole contracts that fit inside four limits (max loss per trade, position
  cap, max order, equity after your buffer), says which limit decided it, and
  writes ONE bracket order (entry, stop-loss, take-profit) to trader/orders.json
  in the exact shape of Delta Exchange's place_order. A stop too far away for
  your max loss is a plain refusal, not a smaller order. Nothing is placed. Use
  when the user says "how many contracts", "size this trade", "how much should
  I buy", "I have $10,000", "I only want to risk $100 a trade", "set my rules",
  "keep 10% in equity", or after /crypto-exit writes a plan.
argument-hint: "[budget in USDT]"
---

# crypto-budget

The Crypto Budget Manager turns a plan ("buy SOLUSD at 214.50, stop 211.50")
into an exact order ("buy 33 contracts"), inside rules the user sets once. The
stop decides the size: the further away the stop, the fewer contracts. It
writes a proposal only. crypto-risk checks it and crypto-broker asks the user
yes or no. Day trading loses most people money. Sizing to a max loss keeps
each loss small; it does not make a trade win.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/size.py"                        # trader/plan.json + trader/config.json
python3 "${CLAUDE_SKILL_DIR}/size.py" --write                # write trader/orders.json
python3 "${CLAUDE_SKILL_DIR}/size.py" --limit --write        # a limit order at the plan's entry
python3 "${CLAUDE_SKILL_DIR}/size.py" --limit 214.00 --json  # a limit order at 214.00
python3 "${CLAUDE_SKILL_DIR}/size.py" --leverage 10 --json   # with 10x leverage
```

`--now "2026-12-07 16:00"` pins the clock (UTC). A plan for another day is
refused: make a new one with crypto-exit.

## What it reads and writes

| file | what |
| --- | --- |
| `trader/config.json` | the rules (start from `config.example.json` in this folder) |
| `trader/plan.json` | the trade: entry, stop, target, setup, flat-by hours (crypto-exit writes it) |
| `trader/prices.json` | optional: a fresh mark price above the plan's entry means a bigger risk (crypto-alerts writes it) |
| `trader/portfolio.json` | optional: its equity caps the size (crypto-broker keeps it) |
| `trader/orders.json` | the one proposed bracket order it writes with `--write` |

## Step 1: set the rules once

If `trader/config.json` does not exist, copy `config.example.json` into
`trader/config.json` and ask the user for each value in plain words:

- **budget**: how much money this is for. Only money they can afford to lose.
- **cash_buffer_pct**: how much equity always stays free (default 10).
- **max_loss_per_trade_usdt**: the most one trade may lose if the stop fills at the stop (default 100).
- **max_position_pct**, **max_order_usdt**, **min_order_usdt**: the biggest position (50% of the budget), the biggest order ($5,000) and the smallest order ($10).
- The 24h limits crypto-risk enforces: **max_daily_loss_usdt** (300), **max_trades_per_24h** (10), **min_reward_risk** (1.5), **require_stop** (true), **flat_by_hours** (24).
- **allow_leverage**: whether to use leverage (default true).
- **max_leverage**: maximum leverage allowed (default 20).
- **margin_mode**: cross or isolated (default cross).
- **blocked**: symbols they never want to trade.
- Keep **paper** true until they have watched it work on a testnet account.

## Step 2: size the trade

```bash
python3 "${CLAUDE_SKILL_DIR}/size.py" --write
```

Whole contracts only: Delta Exchange takes no fractions in a bracket order.
The size is the smallest of four limits:

| limit | contracts |
| --- | --- |
| max loss | `max_loss_per_trade_usdt` / risk per contract (entry minus stop) |
| position cap | budget x `max_position_pct` / entry |
| max order | `max_order_usdt` / entry |
| equity | (budget minus the cash buffer) / entry, never more than the free equity in `trader/portfolio.json` |

The entry it sizes at: the limit price with `--limit`. For a market order, the
plan's entry, or the mark price in `trader/prices.json` if it is fresh (under
15 minutes old) and higher. A price that ran up since the plan means a bigger
loss at the same stop, so fewer contracts. A lower price never shrinks the
risk.

It refuses, and writes no order, when: the size is zero contracts, the order
is under the minimum, reward:risk is under `min_reward_risk`, the stop is not
below the entry, the target is not above it (the move already happened), the
plan is for another day, the symbol is blocked, or the plan is a short. Say
the reason to the user in one line.

## Leverage and margin

If `allow_leverage` is true and `--leverage` is given (or `max_leverage` from
config), the required margin is `notional / leverage`. The equity check uses
margin required, not full notional. For cross margin, the position cap applies
to notional. For isolated margin, each position's margin is separate.

Funding costs are NOT included in the max loss calculation - they are a
separate ongoing cost shown in the plan.

## Step 3: show the user

Show the four limits, which one decided the size, the contracts, the notional
and the max loss at the stop. Say plainly that a stop is an order, not a
promise: in a fast market it can fill below the stop. Then hand over to
`/crypto-risk`.

## Example

SOLUSD on Tuesday Dec 7 2026. Session-range breakout: entry 214.50 at 17:05
UTC, stop 211.50 (the session-range midpoint), target 217.50 (1R). Risk 3.00
per contract. The example config: $10,000 budget, 10% equity buffer, $100 max
loss.

| limit | the math | contracts |
| --- | --- | --- |
| max loss | $100 / 3.00 | **33 (decides it)** |
| position cap | 50% of $10,000 = $5,000 / 214.50 | 23 |
| max order | $5,000 / 214.50 | 23 |
| equity | $10,000 minus $1,000 = $9,000 / 214.50 | 41 |

33 contracts = $7,078.50 notional. Max loss at the stop: 33 x 3.00 = $99.00.
With 10x leverage, margin required = $707.85. It writes:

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
  "plan": {"entry": 214.50, "stop": 211.50, "target": 217.50, "risk_per_contract": 3.00, "max_loss": 99.00,
           "setup": "session", "entry_time": "17:05 UTC", "flat_by_hours": 24}
}
```

`why` and `plan` are notes for crypto-risk and crypto-broker. They are never
sent to Delta Exchange. With the stop at 200.00 instead, one contract would
risk 14.50, more than the $100 max loss: no order. At 17:30 the real mark
price was 216.00, so the same plan sizes to 25 contracts at 4.50 per contract,
and reward:risk falls to 0.67: refused, because the move it was waiting for
has mostly happened.

## Rules

- Proposals only. This skill never calls an exchange tool.
- Never size money the user has not said is for this. Ask for the budget and the max loss.
- Every number comes from the config, the plan or the prices. Nothing is guessed.
- No projections: never say what a trade will make. A target is a plan, not a forecast.
- Delta Exchange prices are public but can lag. The exchange's price is the one that fills.

## What it never does

It never places, approves or schedules an order, never raises a limit on its
own, never shrinks a stop to fit more contracts, and never sizes options or
spot positions.

## Safety

- Education and tooling, not financial advice. A PASS is a rules check, not a recommendation.
- Paper trading by default (`"paper": true`). Going live is the user's own decision, in their own config.
- Nothing in this pack places an order except crypto-broker, and only when all three hold: crypto-risk
  passed that exact order today, the user typed an explicit yes for that one order in the chat, and the
  user clicked Allow once on Claude's own card because the order tool is set to "Needs approval".
- No options, margin, short selling or leverage unless the config allows it and the user confirms.
- Exchange keys live in environment variables or the config file, never in the chat.