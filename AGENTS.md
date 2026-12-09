# Specialized Agents & TradingMaster_X

This repository includes **12 specialized agents** (11 skill agents + 1 master orchestrator) in `.claude/agents/`.

## Skill Agents (11)

| Agent File | Skill | Primary Command |
|------------|-------|-----------------|
| `crypto-scanner.md` | Scan perps for setups | `scan.py universe/daily/session` |
| `crypto-news.md` | News, funding, whale alerts | `news.py` |
| `crypto-entry.md` | Time entry candle | `entry.py check/watch/watchlist` |
| `crypto-exit.md` | Plan stop/target | `exit.py plan/show` |
| `crypto-timemachine.md` | Monte Carlo simulation | `timemachine.py run/chart` |
| `crypto-budget.md` | Position sizing | `size.py` |
| `crypto-risk.md` | Risk gate (PASS/BLOCK) | `check.py` |
| `crypto-broker.md` | Execute orders | `ticket.py show/approve/result/fill/flatten/log` |
| `crypto-alerts.md` | Price/stop/target alerts | `alerts.py clock/add/check/quote/list/reset` |
| `crypto-analyst.md` | On-chain fundamentals | `metrics.py` |
| `crypto-whales.md` | Whale tracking | `whales.py check/watch/oi/fetch` |

## Master Orchestrator (1)

| Agent File | Role |
|------------|------|
| `tradingmaster_x.md` | **TradingMaster_X** - Supreme commander coordinating all agents through complete trading workflow |

## Agent Invocation

In Claude Code, agents are invoked automatically when you use their corresponding slash commands (e.g., `/crypto-scanner`) or when the task matches their description.

## TradingMaster_X Workflow

```
Phase 0: Initialize → Phase 1: Hunt → Phase 2: Plan → Phase 3: Execute → Phase 4: Monitor → Phase 5: Close
```

### Quick Start Commands

```bash
# Run complete workflow demonstration
python scripts/trading_day_workflow.py --full-day --session us

# Run specific phases
python scripts/trading_day_workflow.py --phase 0 --session us
python scripts/trading_day_workflow.py --phase 1 --symbol SOLUSD
python scripts/trading_day_workflow.py --phase 2
python scripts/trading_day_workflow.py --phase 3
python scripts/trading_day_workflow.py --phase 4
python scripts/trading_day_workflow.py --phase 5
```

## Agent Communication Protocol

When TradingMaster_X invokes agents, it uses structured directives:

```
"Agent: crypto-scanner, Task: daily scan for US session, Report: top 5 hits with setup and volume"
"Agent: crypto-exit, Task: plan from entry.json, Report: stop, target, risk, R:R, flat-by"
"Agent: crypto-broker, Task: execute order #1, Report: fill price and exchange ID"
```

## Safety Overrides (Enforced by TradingMaster_X)

- ✅ NEVER skip risk check
- ✅ NEVER place order without: Risk PASS + User "yes" + Claude Allow
- ✅ NEVER widen stop after entry
- ✅ NEVER trade on news/whale alone
- ✅ ALWAYS flatten at flat-by (exits never blocked)
- ✅ ALWAYS testnet until explicit mainnet switch
- ✅ ALWAYS paper trade until config change

## State Files (Shared Between Agents)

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

## Configuration

All agents read from `trader/config.json` (copy from `config.example.json`):
- Delta Exchange API keys
- Risk parameters (budget, max loss, R:R, leverage)
- Session config (active sessions, flat-by hours)
- Paper trading mode