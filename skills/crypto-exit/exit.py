#!/usr/bin/env python3
"""
Crypto Exit Planner for Delta Exchange perpetual futures.
"""

import os
import sys
import json
import argparse
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config, format_price, get_mark_price

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
ENTRY_FILE = DATA_DIR / 'entry.json'
PLAN_FILE = DATA_DIR / 'plan.json'
CONFIG_FILE = DATA_DIR / 'config.json'


def load_entry() -> Optional[Dict]:
    if ENTRY_FILE.exists():
        with open(ENTRY_FILE) as f:
            return json.load(f)
    return None


def load_config_file() -> Dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def save_plan(plan: Dict):
    with open(PLAN_FILE, 'w') as f:
        json.dump(plan, f, indent=2)


def load_plan() -> Optional[Dict]:
    if PLAN_FILE.exists():
        with open(PLAN_FILE) as f:
            return json.load(f)
    return None


def fetch_candles_for_atr(client: DeltaClient, symbol: str, entry_time: datetime,
                          interval: str = '5m') -> List[Dict]:
    """Fetch session candles up to entry time for ATR calculation."""
    # Session start is 4 hours before entry for US session, adjust as needed
    session_start = entry_time.replace(hour=16, minute=0, second=0, microsecond=0)
    if entry_time.hour < 16:
        session_start = entry_time.replace(hour=8, minute=0, second=0, microsecond=0)
    if entry_time.hour < 8:
        session_start = entry_time.replace(hour=0, minute=0, second=0, microsecond=0)

    start_ts = int(session_start.timestamp())
    end_ts = int(entry_time.timestamp())

    return client.get_candles(symbol, interval, start=start_ts, end=end_ts)


def calculate_atr(candles: List[Dict], period: int = 14) -> float:
    """Calculate ATR from candles."""
    if len(candles) < 2:
        return 0

    true_ranges = []
    for i in range(1, len(candles)):
        high = float(candles[i]['high'])
        low = float(candles[i]['low'])
        prev_close = float(candles[i-1]['close'])
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        true_ranges.append(tr)

    if not true_ranges:
        return 0

    # Use available periods if less than 14
    use_period = min(period, len(true_ranges))
    return sum(true_ranges[-use_period:]) / use_period


def round_to_tick(symbol: str, price: float, direction: str = 'down') -> float:
    """Round price to symbol's tick size."""
    formatted = format_price(symbol, price, direction=direction)
    return float(formatted)


def calculate_stop(entry: float, stop_type: str, entry_data: Dict,
                   symbol: str, client: DeltaClient = None) -> tuple:
    """Calculate stop price and return (stop_price, stop_rule, stop_desc)."""

    session_range = entry_data.get('session_range', {})
    range_high = session_range.get('high', 0)
    range_low = session_range.get('low', 0)

    if stop_type == 'session-mid':
        stop = (range_high + range_low) / 2
        rule = 'session-mid'
        desc = f'session-range midpoint: (${range_high:.4f} + ${range_low:.4f}) / 2 = ${stop:.4f}'

    elif stop_type == 'session-low':
        stop = range_low
        rule = 'session-low'
        desc = f'session-range low: ${range_low:.4f}'

    elif stop_type.startswith('price:'):
        stop = float(stop_type.split(':')[1])
        rule = 'price'
        desc = f'user price: ${stop:.4f}'

    elif stop_type.startswith('pct:'):
        pct = float(stop_type.split(':')[1]) / 100
        stop = entry * (1 - pct)
        rule = f'pct:{pct*100:.1f}%'
        desc = f'{pct*100:.1f}% under entry: ${entry:.4f} * (1 - {pct:.3f}) = ${stop:.4f}'

    elif stop_type.startswith('atr:'):
        k = float(stop_type.split(':')[1])
        if client and entry_data.get('entry_time'):
            entry_time = datetime.fromisoformat(entry_data['entry_time'].replace('Z', '+00:00'))
            candles = fetch_candles_for_atr(client, symbol, entry_time)
            atr = calculate_atr(candles)
            if len(candles) < 14:
                desc_note = f' (only {len(candles)} candles available)'
            else:
                desc_note = ''
            stop = entry - (k * atr)
            rule = f'atr:{k}'
            desc = f'{k}x ATR({min(14, len(candles))}) = ${atr:.4f} under entry: ${entry:.4f} - ${k*atr:.4f} = ${stop:.4f}{desc_note}'
        else:
            raise ValueError("ATR stop needs entry_time in entry.json and Delta client")
    else:
        raise ValueError(f"Unknown stop type: {stop_type}")

    # Round away from entry (down for long)
    stop = round_to_tick(symbol, stop, 'down')
    return stop, rule, desc


def calculate_target(entry: float, stop: float, target_type: str,
                     symbol: str) -> tuple:
    """Calculate target price and return (target_price, target_rule, target_desc)."""

    risk = entry - stop
    if risk <= 0:
        raise ValueError("Stop must be below entry for long")

    if target_type.endswith('R'):
        r_mult = float(target_type[:-1])
        target = entry + (r_mult * risk)
        rule = target_type
        desc = f'{r_mult}R: ${entry:.4f} + {r_mult} x ${risk:.4f} = ${target:.4f}'

    elif target_type.startswith('price:'):
        target = float(target_type.split(':')[1])
        rule = 'price'
        r_mult = (target - entry) / risk if risk > 0 else 0
        desc = f'user price: ${target:.4f} ({r_mult:.2f}R)'

    else:
        raise ValueError(f"Unknown target type: {target_type}")

    # Round half up to tick size
    target = round_to_tick(symbol, target, 'up')
    return target, rule, desc


def estimate_funding_cost(entry: float, contracts: int, hours: int,
                          funding_rate: float = 0.0001) -> float:
    """Estimate funding cost for holding position."""
    # Funding paid every 8 hours
    funding_periods = hours / 8
    notional = entry * contracts
    cost_per_period = notional * funding_rate
    return cost_per_period * funding_periods


def cmd_plan(args):
    """Plan the exit."""
    config = load_config_file()
    entry_data = None

    # Load entry
    if args.from_entry:
        entry_data = load_entry()
        if not entry_data:
            print("No entry.json found. Run crypto-entry first or provide --entry.", file=sys.stderr)
            sys.exit(1)
        if entry_data.get('status') != 'triggered' and not args.entry:
            print("Entry has not triggered. Use --entry PRICE to plan ahead.", file=sys.stderr)
            sys.exit(1)

    # Determine symbol and entry
    if args.symbol:
        symbol = args.symbol
    elif entry_data:
        symbol = entry_data['symbol']
    else:
        print("Symbol required (--symbol or from entry.json)", file=sys.stderr)
        sys.exit(1)

    if args.entry:
        entry = args.entry
    elif entry_data:
        entry = entry_data['price']
    else:
        print("Entry price required (--entry or from entry.json)", file=sys.stderr)
        sys.exit(1)

    # Get session range for session-mid/session-low
    if not entry_data:
        if not args.session_high or not args.session_low:
            print("For session stops, need --session-high and --session-low (or entry.json)", file=sys.stderr)
            sys.exit(1)
        entry_data = {
            'session_range': {'high': args.session_high, 'low': args.session_low}
        }

    # Determine stop type
    stop_type = args.stop or 'session-mid'
    target_type = args.target or '2R'

    # Create client for ATR if needed
    client = create_client_from_config() if 'atr:' in stop_type else None

    try:
        stop, stop_rule, stop_desc = calculate_stop(entry, stop_type, entry_data, symbol, client)
    except ValueError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        sys.exit(1)

    # Validate stop
    if stop >= entry:
        print(f"REFUSED: stop ${stop:.4f} is at or above entry ${entry:.4f}", file=sys.stderr)
        sys.exit(1)

    risk = entry - stop
    risk_pct = (risk / entry) * 100
    if risk_pct < 0.05:
        print(f"REFUSED: risk {risk_pct:.3f}% is under 0.05% (too tight for spread)", file=sys.stderr)
        sys.exit(1)

    try:
        target, target_rule, target_desc = calculate_target(entry, stop, target_type, symbol)
    except ValueError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        sys.exit(1)

    # Validate target
    if target <= entry:
        print(f"REFUSED: target ${target:.4f} is at or below entry ${entry:.4f}", file=sys.stderr)
        sys.exit(1)

    reward_risk = (target - entry) / risk

    # Check min reward:risk
    min_rr = config.get('min_reward_risk', 1.5)
    if reward_risk < min_rr:
        print(f"REFUSED: reward:risk {reward_risk:.2f} is under minimum {min_rr}", file=sys.stderr)
        sys.exit(1)

    # Flat by hours
    flat_by_hours = args.flat_by_hours or config.get('flat_by_hours', 24)
    if args.entry_time:
        entry_time = datetime.fromisoformat(args.entry_time.replace('Z', '+00:00'))
    elif entry_data and entry_data.get('entry_time'):
        entry_time = datetime.fromisoformat(entry_data['entry_time'].replace('Z', '+00:00'))
    else:
        entry_time = datetime.now(timezone.utc)

    flat_by_time = entry_time + timedelta(hours=flat_by_hours)

    # Estimate funding
    funding_rate = 0.0001  # Default 0.01% per 8h
    try:
        if client:
            funding_history = client.get_funding_rate_history(symbol, start=int(time.time()) - 86400)
            if funding_history:
                latest = max(funding_history, key=lambda x: x.get('timestamp', 0))
                funding_rate = float(latest.get('funding_rate', 0.0001))
    except Exception:
        pass

    est_funding = estimate_funding_cost(entry, 1, flat_by_hours, funding_rate)

    plan = {
        'symbol': symbol,
        'side': 'long',
        'setup': entry_data.get('setup', 'session') if entry_data else 'manual',
        'entry': entry,
        'entry_time': entry_time.isoformat(),
        'stop': stop,
        'stop_rule': stop_rule,
        'stop_desc': stop_desc,
        'target': target,
        'target_rule': target_rule,
        'target_desc': target_desc,
        'risk_per_contract': risk,
        'reward_risk': round(reward_risk, 2),
        'flat_by_hours': flat_by_hours,
        'flat_by_time': flat_by_time.isoformat(),
        'est_funding_per_contract': round(est_funding, 4),
        'funding_rate': funding_rate
    }

    if args.write:
        save_plan(plan)
        print(f"Saved plan to {PLAN_FILE}")

    if args.json:
        print(json.dumps(plan, indent=2))
    else:
        print(f"Exit plan: {symbol} long, {entry_time.strftime('%a %Y-%m-%d')}, {plan['setup']}-range breakout on {entry_data.get('interval', '5m') if entry_data else '5m'} candles")
        print(f"  Entry         ${entry:.4f} at {entry_time.strftime('%H:%M UTC')}")
        print(f"  Stop          ${stop:.4f}  {stop_desc}")
        print(f"  Target        ${target:.4f}  {target_desc}")
        print(f"  Risk a contract ${risk:.4f} ({risk_pct:.2f}% of entry)")
        print(f"  Reward:risk   {reward_risk:.2f}")
        print(f"  Flat by       {flat_by_hours} hours ({flat_by_time.strftime('%H:%M UTC %a')}), win or lose")
        if funding_rate != 0:
            print(f"  Est. funding  ~${est_funding:.4f} per contract over {flat_by_hours}h at current rate ({funding_rate:.4%}/8h)")


def cmd_show(args):
    """Show current plan."""
    plan = load_plan()
    if not plan:
        print("No plan found. Run 'plan' first.")
        sys.exit(1)

    if args.json:
        print(json.dumps(plan, indent=2))
    else:
        entry_time = datetime.fromisoformat(plan['entry_time'].replace('Z', '+00:00'))
        flat_by = datetime.fromisoformat(plan['flat_by_time'].replace('Z', '+00:00'))
        print(f"Exit plan: {plan['symbol']} long, {entry_time.strftime('%a %Y-%m-%d')}, {plan['setup']}-range breakout")
        print(f"  Entry         ${plan['entry']:.4f} at {entry_time.strftime('%H:%M UTC')}")
        print(f"  Stop          ${plan['stop']:.4f}  {plan['stop_desc']}")
        print(f"  Target        ${plan['target']:.4f}  {plan['target_desc']}")
        print(f"  Risk a contract ${plan['risk_per_contract']:.4f}")
        print(f"  Reward:risk   {plan['reward_risk']:.2f}")
        print(f"  Flat by       {plan['flat_by_hours']} hours ({flat_by.strftime('%H:%M UTC %a')}), win or lose")
        if plan.get('est_funding_per_contract'):
            print(f"  Est. funding  ~${plan['est_funding_per_contract']:.4f} per contract at rate {plan.get('funding_rate', 0):.4%}/8h")


def main():
    parser = argparse.ArgumentParser(description='Crypto Exit Planner')
    sub = parser.add_subparsers(dest='command', required=True)

    # plan
    p_p = sub.add_parser('plan', help='Plan exit from entry')
    p_p.add_argument('--from-entry', action='store_true', dest='from_entry', help='Read from trader/entry.json')
    p_p.add_argument('--symbol', help='Symbol (e.g., BTCUSD)')
    p_p.add_argument('--entry', type=float, help='Entry price')
    p_p.add_argument('--entry-time', help='Entry time (UTC ISO)')
    p_p.add_argument('--session-high', type=float, help='Session range high')
    p_p.add_argument('--session-low', type=float, help='Session range low')
    p_p.add_argument('--stop', choices=['session-mid', 'session-low'] + [f'atr:{k}' for k in [0.5, 1, 1.5, 2, 2.5, 3]],
                     help='Stop type')
    p_p.add_argument('--target', choices=['1R', '1.5R', '2R', '3R'] + [f'price:{p}' for p in []],
                     help='Target type')
    p_p.add_argument('--flat-by-hours', type=int, help='Hours until flat')
    p_p.add_argument('--write', action='store_true', help='Save to trader/plan.json')
    p_p.add_argument('--json', action='store_true')
    p_p.add_argument('--offline', help='Offline candle file for ATR')
    p_p.add_argument('--now', help='Pin clock (UTC ISO)')

    # show
    p_s = sub.add_parser('show', help='Show current plan')
    p_s.add_argument('--json', action='store_true')

    args = parser.parse_args()

    if args.command == 'plan':
        cmd_plan(args)
    elif args.command == 'show':
        cmd_show(args)


if __name__ == '__main__':
    main()