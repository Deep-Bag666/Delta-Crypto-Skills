#!/usr/bin/env python3
"""
TradingMaster_X - Master Trading Day Workflow Orchestrator
Demonstrates the complete workflow from scan to exit.
This is a demonstration script showing the orchestration logic.
"""

import os
import sys
import json
import subprocess
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = PROJECT_ROOT / 'skills'
TRADER_DIR = PROJECT_ROOT / 'trader'
STATE_DIR = TRADER_DIR / 'state'

class TradingMasterX:
    """Master trading orchestrator."""

    def __init__(self):
        self.phase = 0
        self.active_symbol = None
        self.session = None
        self.position = None
        self.trades_today = 0

    def run_cmd(self, cmd: List[str], description: str = "") -> Dict:
        """Run a skill command and return parsed result."""
        full_cmd = [sys.executable] + [str(SKILLS_DIR / cmd[0])] + cmd[1:]
        print(f"\n{'='*60}")
        print(f"TradingMaster_X: {description}")
        print(f"Command: {' '.join(full_cmd)}")
        print(f"{'='*60}")

        try:
            result = subprocess.run(full_cmd, capture_output=True, text=True, timeout=120, cwd=PROJECT_ROOT)
            print(result.stdout)
            if result.stderr and "Warning" not in result.stderr:
                print(f"STDERR: {result.stderr}", file=sys.stderr)
            return {
                'success': result.returncode == 0,
                'stdout': result.stdout,
                'stderr': result.stderr,
                'returncode': result.returncode
            }
        except subprocess.TimeoutExpired:
            print(f"TIMEOUT: {description}")
            return {'success': False, 'error': 'timeout'}
        except Exception as e:
            print(f"ERROR: {e}")
            return {'success': False, 'error': str(e)}

    def load_state(self) -> Dict:
        """Load current state from files."""
        state = {}

        # Watchlist
        watchlist_file = TRADER_DIR / 'watchlist.json'
        if watchlist_file.exists():
            with open(watchlist_file) as f:
                state['watchlist'] = json.load(f)

        # Entry
        entry_file = TRADER_DIR / 'entry.json'
        if entry_file.exists():
            with open(entry_file) as f:
                state['entry'] = json.load(f)

        # Plan
        plan_file = TRADER_DIR / 'plan.json'
        if plan_file.exists():
            with open(plan_file) as f:
                state['plan'] = json.load(f)

        # Orders
        orders_file = TRADER_DIR / 'orders.json'
        if orders_file.exists():
            with open(orders_file) as f:
                state['orders'] = json.load(f)

        # Portfolio
        portfolio_file = TRADER_DIR / 'portfolio.json'
        if portfolio_file.exists():
            with open(portfolio_file) as f:
                state['portfolio'] = json.load(f)

        # Broker log
        broker_log = STATE_DIR / 'broker.json'
        if broker_log.exists():
            with open(broker_log) as f:
                state['broker_log'] = json.load(f)

        # Risk state
        risk_state = STATE_DIR / 'crypto-risk.json'
        if risk_state.exists():
            with open(risk_state) as f:
                state['risk_state'] = json.load(f)

        return state

    def get_current_session(self) -> str:
        """Determine current trading session."""
        hour = datetime.now(timezone.utc).hour
        if 0 <= hour < 8:
            return 'asian'
        elif 8 <= hour < 16:
            return 'european'
        else:
            return 'us'

    def phase_0_initialize(self, session: str = None):
        """Phase 0: Initialize trading day."""
        self.phase = 0
        self.session = session or self.get_current_session()

        print(f"\n{'#'*60}")
        print(f"TRADINGMASTER_X: PHASE 0 - INITIALIZE ({self.session.upper()} SESSION)")
        print(f"{'#'*60}")

        # 1. Universe (if needed)
        universe_file = TRADER_DIR / 'crypto-universe.json'
        if not universe_file.exists():
            self.run_cmd(['crypto-scanner/scan.py', 'universe'], "Fetch perpetual futures universe")
        else:
            print("Universe already exists, skipping.")

        # 2. Daily scan
        self.run_cmd(['crypto-scanner/scan.py', 'daily', '--session', self.session, '--show', '20'],
                     f"Pre-{self.session} session daily scan")

        # 3. News check
        self.run_cmd(['crypto-news/news.py', '--hours', '12'], "Morning news briefing")

        # 4. Weekly analyst (check if Monday)
        if datetime.now(timezone.utc).weekday() == 0:  # Monday
            self.run_cmd(['crypto-analyst/metrics.py', 'UNIUSD', 'ARBUSD', 'OPUSD', 'JUPUSD', '--metrics', 'trader/protocol-metrics.json'],
                         "Weekly protocol fundamentals")

        # 5. Daily whale check
        self.run_cmd(['crypto-whales/whales.py', 'check', '--symbols', 'BTCUSD,ETHUSD,SOLUSD', '--hours', '24', '--min-usd', '500000'],
                     "Daily whale movement check")

        self.phase = 1
        print(f"\nPhase 0 complete. Ready for {self.session} session.")

    def phase_1_hunt(self, symbol: str = None):
        """Phase 1: Hunt for entry."""
        self.phase = 1

        print(f"\n{'#'*60}")
        print(f"TRADINGMASTER_X: PHASE 1 - HUNT")
        print(f"{'#'*60}")

        # Session scan
        self.run_cmd(['crypto-scanner/scan.py', 'session', '--session', self.session, '--show', '20'],
                     f"Intraday {self.session} session breakout scan")

        # If user provides symbol, watch it
        if symbol:
            self.active_symbol = symbol
            # This would block - in real usage, run in background or use /loop
            print(f"\nWatching {symbol} for entry... (run 'entry.py watch {symbol} --until 20:00' in background)")
            # For demo, just check once
            result = self.run_cmd(['crypto-entry/entry.py', 'check', symbol, '--write'], f"Check entry for {symbol}")
            if result.get('success') and 'triggered' in result.get('stdout', ''):
                return self.phase_2_plan()
        else:
            # Check all watchlist symbols
            result = self.run_cmd(['crypto-entry/entry.py', 'watchlist'], "Check all watchlist entries")

        return None

    def phase_2_plan(self):
        """Phase 2: Plan the trade after entry trigger."""
        self.phase = 2

        print(f"\n{'#'*60}")
        print(f"TRADINGMASTER_X: PHASE 2 - PLAN ({self.active_symbol})")
        print(f"{'#'*60}")

        # 1. Exit plan
        self.run_cmd(['crypto-exit/exit.py', 'plan', '--from-entry', '--write'], "Plan stop/target from entry")

        # 2. Time machine
        tm_result = self.run_cmd(['crypto-timemachine/timemachine.py', 'run', '--from-plan', '--write'],
                                 "Run Monte Carlo simulation")

        # Check verdict (simplified - in real would parse output)
        stdout = tm_result.get('stdout', '')
        if 'Strongly toward stop' in stdout or 'Close to a coin flip' in stdout:
            print("\n❌ DECISION: ABORT - Timemachine verdict unfavorable")
            return False

        # 3. Size position
        self.run_cmd(['crypto-budget/size.py', '--write'], "Size position to max loss")

        # 4. Risk check
        risk_result = self.run_cmd(['crypto-risk/check.py'], "Risk gate check")

        if not risk_result.get('success'):
            print("\n❌ DECISION: BLOCKED - Risk check failed")
            return False

        print("\n✅ DECISION: PROCEED - All checks passed")
        return True

    def phase_3_execute(self):
        """Phase 3: Execute the trade."""
        self.phase = 3

        print(f"\n{'#'*60}")
        print(f"TRADINGMASTER_X: PHASE 3 - EXECUTE")
        print(f"{'#'*60}")

        # Show tickets
        self.run_cmd(['crypto-broker/ticket.py', 'show'], "Show ready tickets")

        # In real usage: user says "yes", then approve, then place_order MCP
        print("\n⏳ Waiting for user 'yes' then Claude Allow once...")
        print("Run: ticket.py approve --index 1 --reply \"yes\"")
        print("Then call Delta place_order MCP with the JSON shown")

        # Set alerts
        self.run_cmd(['crypto-alerts/alerts.py', 'add', '--from-plan'], "Set stop/target/flat-by alerts")

        # Update prices
        self.run_cmd(['crypto-alerts/alerts.py', 'quote', '--holdings', '--write'], "Update prices for risk/sizing")

        self.phase = 4

    def phase_4_monitor(self):
        """Phase 4: Monitor open position."""
        self.phase = 4

        print(f"\n{'#'*60}")
        print(f"TRADINGMASTER_X: PHASE 4 - MONITOR (every 5 min)")
        print(f"{'#'*60}")

        # Check alerts
        alert_result = self.run_cmd(['crypto-alerts/alerts.py', 'check'], "Check price alerts")

        if alert_result.get('returncode') == 0:  # Alert fired
            stdout = alert_result.get('stdout', '')
            if 'stop' in stdout.lower() or 'target' in stdout.lower():
                print("🛑 STOP/TARGET ALERT - Recording fill...")
                # In real: ticket.py fill + ticket.py result
            elif 'flat' in stdout.lower():
                print("⏰ FLAT-BY ALERT - Flattening position...")
                # In real: ticket.py flatten -> risk -> approve -> place

        # Update prices for risk
        self.run_cmd(['crypto-alerts/alerts.py', 'quote', '--holdings', '--write'], "Update prices")

        # Check news/whales every 15 min
        # (In real: check timestamp, only run every 15 min)
        self.run_cmd(['crypto-news/news.py', '--hours', '1'], "News check")
        self.run_cmd(['crypto-whales/whales.py', 'check', '--symbols', 'BTCUSD,ETHUSD,SOLUSD', '--hours', '1', '--min-usd', '500000'], "Whale check")

        # Risk re-check if orders changed
        self.run_cmd(['crypto-risk/check.py', '--no-write'], "Risk re-check")

    def phase_5_close(self):
        """Phase 5: Close and review."""
        self.phase = 5

        print(f"\n{'#'*60}")
        print(f"TRADINGMASTER_X: PHASE 5 - CLOSE & REVIEW")
        print(f"{'#'*60}")

        self.run_cmd(['crypto-broker/ticket.py', 'log'], "Show trade log")

        # Calculate daily stats
        portfolio_file = TRADER_DIR / 'portfolio.json'
        if portfolio_file.exists():
            with open(portfolio_file) as f:
                portfolio = json.load(f)
            print(f"\nFinal Equity: ${portfolio.get('equity', 0):,.2f}")

        print(f"\nSession complete. Trades today: {self.trades_today}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description='TradingMaster_X - Master Trading Orchestrator')
    parser.add_argument('--phase', type=int, choices=[0,1,2,3,4,5], default=0, help='Run specific phase')
    parser.add_argument('--symbol', help='Symbol to watch for entry')
    parser.add_argument('--session', choices=['asian', 'european', 'us'], help='Trading session')
    parser.add_argument('--full-day', action='store_true', help='Run complete day workflow')
    args = parser.parse_args()

    master = TradingMasterX()

    if args.full_day:
        # Run complete workflow
        master.phase_0_initialize(args.session)
        master.phase_1_hunt(args.symbol)
        # Phases 2-5 would run based on triggers
        print("\nFull day workflow initiated. Run phases 1-5 as events occur.")
    elif args.phase == 0:
        master.phase_0_initialize(args.session)
    elif args.phase == 1:
        master.phase_1_hunt(args.symbol)
    elif args.phase == 2:
        master.phase_2_plan()
    elif args.phase == 3:
        master.phase_3_execute()
    elif args.phase == 4:
        master.phase_4_monitor()
    elif args.phase == 5:
        master.phase_5_close()
    else:
        print("TradingMaster_X - Master Trading Orchestrator")
        print("Usage: python trading_day_workflow.py --phase N [--symbol SYM] [--session SESS]")
        print("Phases: 0=Init, 1=Hunt, 2=Plan, 3=Execute, 4=Monitor, 5=Close")
        print("       --full-day for complete workflow")


if __name__ == '__main__':
    main()