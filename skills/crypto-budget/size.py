#!/usr/bin/env python3
"""
Crypto Budget Manager for Delta Exchange perpetual futures.
"""

import os
import sys
import json
import argparse
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config, format_price, get_mark_price

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
CONFIG_FILE = DATA_DIR / 'config.json'
PLAN_FILE = DATA_DIR / 'plan.json'
PRICES_FILE = DATA_DIR / 'prices.json'
PORTFOLIO_FILE = DATA_DIR / 'portfolio.json'
ORDERS_FILE = DATA_DIR / 'orders.json'


def load_config_file() -> Dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def load_plan() -> Optional[Dict]:
    if PLAN_FILE.exists():
        with open(PLAN_FILE) as f:
            return json.load(f)
    return None


def load_prices() -> Dict:
    if PRICES_FILE.exists():
        with open(PRICES_FILE) as f:
            return json.load(f)
    return {}


def load_portfolio() -> Dict:
    if PORTFOLIO_FILE.exists():
        with open(PORTFOLIO_FILE) as f:
            return json.load(f)
    return {}


def save_order(order: Dict):
    with open(ORDERS_FILE, 'w') as f:
        json.dump(order, f, indent=2)


def get_entry_price(plan: Dict, args, prices: Dict) -> float:
    """Determine the entry price for sizing."""
    # Limit order price takes precedence
    if args.limit_price:
        return args.limit_price

    # For market order, use higher of plan entry and fresh mark price
    entry = plan['entry']
    mark_price = prices.get('prices', {}).get(plan['symbol'])
    if mark_price:
        mark_ts = prices.get('as_of')
        if mark_ts:
            mark_time = datetime.fromisoformat(mark_ts.replace('Z', '+00:00'))
            age = (datetime.now(timezone.utc) - mark_time).total_seconds() / 60
            if age <= 15 and mark_price > entry:
                print(f"Using fresh mark price ${mark_price:.4f} (plan entry ${entry:.4f}, {age:.0f} min old)")
                return mark_price

    return entry


def calculate_size(entry: float, stop: float, target: float,
                   config: Dict, portfolio: Dict, args) -> Dict:
    """Calculate position size based on config limits."""

    symbol = plan['symbol']
    risk_per_contract = entry - stop
    if risk_per_contract <= 0:
        raise ValueError("Stop must be below entry")

    reward_risk = (target - entry) / risk_per_contract
    min_rr = config.get('min_reward_risk', 1.5)
    if reward_risk < min_rr:
        raise ValueError(f"Reward:risk {reward_risk:.2f} under minimum {min_rr}")

    budget = config.get('budget', 10000)
    cash_buffer_pct = config.get('cash_buffer_pct', 10)
    max_loss_per_trade = config.get('max_loss_per_trade_usd', config.get('max_loss_per_trade_usdt', 100))
    max_position_pct = config.get('max_position_pct', 50) / 100
    max_order_usdt = config.get('max_order_usdt', 5000)
    min_order_usdt = config.get('min_order_usdt', 10)
    allow_leverage = config.get('allow_leverage', True)
    max_leverage = config.get('max_leverage', 20)
    margin_mode = config.get('margin_mode', 'cross')

    # Determine leverage
    leverage = args.leverage
    if leverage is None and allow_leverage:
        leverage = max_leverage
    elif not allow_leverage:
        leverage = 1

    # Four limits
    # 1. Max loss limit
    max_loss_contracts = int(max_loss_per_trade / risk_per_contract)

    # 2. Position cap (notional)
    position_cap_notional = budget * max_position_pct
    position_cap_contracts = int(position_cap_notional / entry)

    # 3. Max order notional
    max_order_contracts = int(max_order_usdt / entry)

    # 4. Equity limit
    equity_after_buffer = budget * (1 - cash_buffer_pct / 100)
    free_equity = portfolio.get('free_equity', equity_after_buffer)
    equity_contracts = int(min(equity_after_buffer, free_equity) / entry)

    limits = {
        'max_loss': {'contracts': max_loss_contracts, 'desc': f'max loss ${max_loss_per_trade} / ${risk_per_contract:.4f} risk'},
        'position_cap': {'contracts': position_cap_contracts, 'desc': f'{max_position_pct*100:.0f}% of ${budget} = ${position_cap_notional:.0f} / ${entry:.4f}'},
        'max_order': {'contracts': max_order_contracts, 'desc': f'max order ${max_order_usdt} / ${entry:.4f}'},
        'equity': {'contracts': equity_contracts, 'desc': f'equity ${min(equity_after_buffer, free_equity):.0f} / ${entry:.4f}'}
    }

    # Find minimum
    valid_limits = {k: v for k, v in limits.items() if v['contracts'] > 0}
    if not valid_limits:
        raise ValueError("All limits result in zero contracts")

    deciding_limit = min(valid_limits.items(), key=lambda x: x[1]['contracts'])
    size = deciding_limit[1]['contracts']
    deciding_name = deciding_limit[0]

    # Check minimums
    notional = size * entry
    if notional < min_order_usdt:
        raise ValueError(f"Order notional ${notional:.2f} under minimum ${min_order_usdt}")

    # Check blocked
    blocked = config.get('blocked', [])
    if symbol in blocked:
        raise ValueError(f"Symbol {symbol} is blocked")

    # Calculate margin required
    if leverage > 1:
        margin_required = notional / leverage
    else:
        margin_required = notional

    max_loss_at_stop = size * risk_per_contract

    return {
        'size': size,
        'deciding_limit': deciding_name,
        'limits': limits,
        'entry': entry,
        'stop': stop,
        'target': target,
        'risk_per_contract': risk_per_contract,
        'reward_risk': reward_risk,
        'notional': notional,
        'margin_required': margin_required,
        'leverage': leverage,
        'margin_mode': margin_mode,
        'max_loss_at_stop': max_loss_at_stop
    }


def build_delta_order(symbol: str, side: str, size: int, entry: float,
                      stop: float, target: float, order_type: str,
                      leverage: int, margin_mode: str, plan: Dict,
                      deciding_limit: str, max_loss: float) -> Dict:
    """Build Delta Exchange order format."""

    # Format prices to tick size
    stop_fmt = format_price(symbol, stop)
    target_fmt = format_price(symbol, target)
    entry_fmt = format_price(symbol, entry) if order_type == 'limit' else None

    order = {
        'symbol': symbol,
        'side': side,
        'size': str(size),
        'order_type': order_type,  # 'market' or 'limit'
        'time_in_force': 'gtc',
        'stop_loss_price': stop_fmt,
        'take_profit_price': target_fmt,
        'leverage': str(leverage),
        'margin_mode': margin_mode,
        'why': f"{plan.get('setup', 'session')}-range breakout on {symbol}: {size} contracts, bound by your ${config.get('max_loss_per_trade_usdt', config.get('max_loss_per_trade_usd', 100))} max loss per trade ({size} x {plan['risk_per_contract']:.4f} = ${max_loss:.2f} at the stop)",
        'plan': {
            'entry': entry,
            'stop': stop,
            'target': target,
            'risk_per_contract': plan['risk_per_contract'],
            'max_loss': max_loss,
            'setup': plan.get('setup', 'session'),
            'entry_time': plan.get('entry_time', ''),
            'flat_by_hours': plan.get('flat_by_hours', 24)
        }
    }

    if order_type == 'limit':
        order['limit_price'] = entry_fmt

    return order


def cmd_status(args):
    """Return portfolio status for risk management."""
    config = load_config_file()
    portfolio = load_portfolio()
    prices = load_prices()

    # Calculate equity from portfolio
    equity = config.get('budget', 10000)
    positions = portfolio.get('positions', [])
    unrealized_pnl = 0
    used_margin = 0

    for pos in positions:
        sym = pos.get('symbol')
        size = float(pos.get('size', 0))
        entry = float(pos.get('entry_price', 0))
        lev = int(pos.get('leverage', 1))
        side = pos.get('side', 'long')

        mark = get_mark_price(sym)
        if mark:
            if side == 'long':
                unrealized_pnl += size * (mark - entry)
            else:
                unrealized_pnl += size * (entry - mark)

        used_margin += (size * entry) / lev if lev > 1 else size * entry

    equity += unrealized_pnl
    free_margin = equity - used_margin
    free_margin_pct = (free_margin / equity * 100) if equity > 0 else 0

    # Load risk state for daily/weekly PnL
    risk_state_file = Path(__file__).resolve().parent.parent.parent / 'trader' / 'state' / 'crypto-risk.json'
    daily_pnl_pct = 0
    weekly_pnl_pct = 0
    consecutive_losses = 0
    if risk_state_file.exists():
        try:
            with open(risk_state_file) as f:
                rs = json.load(f)
            # Calculate from recent trades
            verdicts = rs.get('verdicts', {})
            today = datetime.now(timezone.utc).date().isoformat()
            week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).date().isoformat()
            daily_loss = 0
            weekly_loss = 0
            losses_today = 0
            for v in verdicts.values():
                v_date = v.get('date', '')
                if v_date == today and v.get('verdict') == 'BLOCK':
                    losses_today += 1
                if v_date >= week_ago and v.get('verdict') == 'BLOCK':
                    weekly_loss += 1
            consecutive_losses = losses_today
        except Exception:
            pass

    # Get daily/weekly PnL from portfolio if available
    daily_pnl_pct = portfolio.get('daily_pnl_pct', daily_pnl_pct)
    weekly_pnl_pct = portfolio.get('weekly_pnl_pct', weekly_pnl_pct)

    status = {
        'equity': round(equity, 2),
        'free_margin_pct': round(free_margin_pct, 1),
        'daily_pnl_pct': round(daily_pnl_pct, 1),
        'weekly_pnl_pct': round(weekly_pnl_pct, 1),
        'consecutive_losses': consecutive_losses,
        'open_positions': positions,
        'unrealized_pnl': round(unrealized_pnl, 2),
        'used_margin': round(used_margin, 2),
        'free_margin': round(free_margin, 2),
    }
    print(json.dumps(status, indent=2))


def cmd_size(args):
    """Size the trade."""
    global config, plan
    config = load_config_file()
    plan = load_plan()

    if not plan:
        print("No plan.json found. Run crypto-exit first.", file=sys.stderr)
        sys.exit(1)

    # Check plan date
    entry_time = datetime.fromisoformat(plan['entry_time'].replace('Z', '+00:00'))
    plan_date = entry_time.date()
    today = datetime.now(timezone.utc).date()
    if plan_date != today:
        print(f"Plan is for {plan_date}, today is {today}. Make a new plan with crypto-exit.", file=sys.stderr)
        sys.exit(1)

    symbol = plan['symbol']
    stop = plan['stop']
    target = plan['target']

    # Get entry price
    prices = load_prices()
    portfolio = load_portfolio()
    entry = get_entry_price(plan, args, prices)

    print(f"Sizing {symbol}: entry ${entry:.4f}, stop ${stop:.4f}, target ${target:.4f}")

    try:
        size_info = calculate_size(entry, stop, target, config, portfolio, args)
    except ValueError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        sys.exit(1)

    size = size_info['size']
    deciding = size_info['deciding_limit']
    notional = size_info['notional']
    margin = size_info['margin_required']
    leverage = size_info['leverage']
    max_loss = size_info['max_loss_at_stop']

    # Show limits
    print(f"\nLimits at entry ${entry:.4f}:")
    for name, info in size_info['limits'].items():
        marker = " <- DECIDES" if name == deciding else ""
        print(f"  {name:15s} {info['contracts']:>4d} contracts  ({info['desc']}){marker}")

    print(f"\nResult: {size} contracts = ${notional:.2f} notional")
    print(f"  Margin required: ${margin:.2f} ({leverage}x {size_info['margin_mode']})")
    print(f"  Max loss at stop: ${max_loss:.2f} ({size} x ${size_info['risk_per_contract']:.4f})")
    print(f"  Reward:risk: {size_info['reward_risk']:.2f}")

    # Build order
    order_type = 'limit' if args.limit else 'market'
    order = build_delta_order(symbol, 'buy', size, entry, stop, target,
                               order_type, leverage, size_info['margin_mode'],
                               plan, deciding, max_loss)

    if args.write:
        save_order(order)
        print(f"\nSaved order to {ORDERS_FILE}")

    if args.json:
        print(json.dumps(order, indent=2))


def main():
    parser = argparse.ArgumentParser(description='Crypto Budget Manager')
    sub = parser.add_subparsers(dest='command', required=True)

    p_size = sub.add_parser('size', help='Size a trade from plan')
    p_size.add_argument('--write', action='store_true', help='Write trader/orders.json')
    p_size.add_argument('--limit', action='store_true', help='Use limit order at plan entry')
    p_size.add_argument('--limit-price', type=float, help='Limit order price')
    p_size.add_argument('--leverage', type=int, help='Leverage to use')
    p_size.add_argument('--json', action='store_true', help='JSON output')
    p_size.add_argument('--now', help='Pin clock (UTC ISO)')

    p_status = sub.add_parser('status', help='Portfolio status for risk management')
    p_status.add_argument('--json', action='store_true', help='JSON output')

    args = parser.parse_args()

    if args.command == 'size':
        cmd_size(args)
    elif args.command == 'status':
        cmd_status(args)


if __name__ == '__main__':
    main()