#!/usr/bin/env python3
"""
Crypto Order Executor for Delta Exchange.
"""

import os
import sys
import json
import argparse
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
STATE_DIR = DATA_DIR / 'state'
STATE_DIR.mkdir(exist_ok=True)

ORDERS_FILE = DATA_DIR / 'orders.json'
RISK_STATE_FILE = STATE_DIR / 'crypto-risk.json'
BROKER_LOG_FILE = STATE_DIR / 'broker.json'
PORTFOLIO_FILE = DATA_DIR / 'portfolio.json'
PLAN_FILE = DATA_DIR / 'plan.json'


def load_orders() -> List[Dict]:
    if ORDERS_FILE.exists():
        with open(ORDERS_FILE) as f:
            data = json.load(f)
            return data if isinstance(data, list) else [data]
    return []


def load_risk_state() -> Dict:
    if RISK_STATE_FILE.exists():
        with open(RISK_STATE_FILE) as f:
            return json.load(f)
    return {'verdicts': {}}


def load_broker_log() -> Dict:
    if BROKER_LOG_FILE.exists():
        with open(BROKER_LOG_FILE) as f:
            return json.load(f)
    return {'orders': [], 'fills': []}


def save_broker_log(log: Dict):
    with open(BROKER_LOG_FILE, 'w') as f:
        json.dump(log, f, indent=2)


def load_portfolio() -> Dict:
    if PORTFOLIO_FILE.exists():
        with open(PORTFOLIO_FILE) as f:
            return json.load(f)
    return {'equity': 0, 'positions': [], 'free_equity': 0}


def save_portfolio(portfolio: Dict):
    with open(PORTFOLIO_FILE, 'w') as f:
        json.dump(portfolio, f, indent=2)


def load_plan() -> Optional[Dict]:
    if PLAN_FILE.exists():
        with open(PLAN_FILE) as f:
            return json.load(f)
    return None


def load_config_file() -> Dict:
    config_file = DATA_DIR / 'config.json'
    if config_file.exists():
        with open(config_file) as f:
            return json.load(f)
    return {}


def order_fingerprint(order: Dict) -> str:
    import hashlib
    key_parts = [
        order.get('symbol', ''),
        order.get('side', ''),
        str(order.get('size', '')),
        order.get('order_type', ''),
        order.get('limit_price', ''),
        order.get('stop_loss_price', ''),
        order.get('take_profit_price', ''),
        order.get('leverage', ''),
        order.get('margin_mode', '')
    ]
    key = '|'.join(key_parts)
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def is_ready(order: Dict, risk_state: Dict) -> bool:
    """Check if order has a PASS verdict from today."""
    fp = order_fingerprint(order)
    verdict = risk_state['verdicts'].get(fp)
    if not verdict:
        return False
    if verdict.get('verdict') != 'PASS':
        return False
    if verdict.get('date') != datetime.now(timezone.utc).date().isoformat():
        return False
    return True


def format_ticket(order: Dict, index: int, ready: bool, config: Dict) -> str:
    """Format order as a ticket."""
    lines = []
    symbol = order.get('symbol', '')
    side = order.get('side', '').upper()
    size = order.get('size', '')
    order_type = order.get('order_type', 'market')
    limit_price = order.get('limit_price', '')
    stop_loss = order.get('stop_loss_price', '')
    take_profit = order.get('take_profit_price', '')
    leverage = order.get('leverage', '')
    margin_mode = order.get('margin_mode', '')
    why = order.get('why', '')

    env = 'TESTNET' if config.get('exchange_env') == 'testnet' else 'MAINNET'
    account_type = 'paper' if config.get('paper', True) else 'live'

    lines.append(f"ORDER {index} of 1, {account_type.upper()} account, Delta Exchange ({env})")
    lines.append(f"  {side} {size} {symbol}, {order_type}, GTC")
    if limit_price:
        lines.append(f"  limit price {limit_price}")
    if stop_loss:
        lines.append(f"  stop-loss {stop_loss}")
    if take_profit:
        lines.append(f"  take-profit {take_profit}")
    if leverage:
        lines.append(f"  leverage {leverage}x {margin_mode}")

    # Calculate max loss
    plan = order.get('plan', {})
    risk_per = plan.get('risk_per_contract', 0)
    size_int = int(size)
    if risk_per and stop_loss:
        max_loss = size_int * risk_per
        lines.append(f"  max loss about ${max_loss:.2f} if the stop fills at {stop_loss} (it can fill worse in a fast market)")

    if why:
        lines.append(f"  why: {why}")

    status = "READY" if ready else "NOT READY"
    if ready:
        lines.append(f"  {status}: crypto-risk PASS, waiting for your yes")
        # Show the exact JSON
        order_json = {
            'symbol': symbol,
            'side': order.get('side', ''),
            'size': size,
            'order_type': order_type,
            'time_in_force': 'gtc',
            'stop_loss_price': stop_loss,
            'take_profit_price': take_profit,
            'leverage': leverage,
            'margin_mode': margin_mode
        }
        if limit_price:
            order_json['limit_price'] = limit_price
        lines.append(f"  Delta Exchange place_order JSON:")
        lines.append(f"    {json.dumps(order_json)}")
    else:
        lines.append(f"  {status}: crypto-risk BLOCK or no verdict")

    return '\n'.join(lines)


def cmd_show(args):
    """Show all tickets."""
    config = load_config_file()
    orders = load_orders()
    risk_state = load_risk_state()

    if not orders:
        print("No orders in trader/orders.json. Run crypto-budget first.")
        return

    for i, order in enumerate(orders):
        ready = is_ready(order, risk_state)
        print(format_ticket(order, i + 1, ready, config))
        print()


def cmd_approve(args):
    """Approve an order with user's yes."""
    orders = load_orders()
    risk_state = load_risk_state()

    if args.index < 1 or args.index > len(orders):
        print(f"Invalid index {args.index}. Orders: 1-{len(orders)}", file=sys.stderr)
        sys.exit(1)

    order = orders[args.index - 1]

    if not is_ready(order, risk_state):
        print("Order is not READY (no PASS from crypto-risk today).", file=sys.stderr)
        sys.exit(1)

    reply = args.reply.strip().lower()
    if reply != 'yes':
        print("Not recorded. Reply must be exactly 'yes' for this order.")
        sys.exit(1)

    # Record the yes
    log = load_broker_log()
    log['orders'].append({
        'time': datetime.now(timezone.utc).isoformat(),
        'order': order,
        'status': 'approved',
        'reply': args.reply,
        'fingerprint': order_fingerprint(order)
    })
    save_broker_log(log)

    print("Recorded your yes. Now call the Delta Exchange place_order tool with the JSON shown above.")


def cmd_result(args):
    """Record order result."""
    orders = load_orders()
    log = load_broker_log()

    if args.index < 1 or args.index > len(orders):
        print(f"Invalid index {args.index}", file=sys.stderr)
        sys.exit(1)

    order = orders[args.index - 1]
    fp = order_fingerprint(order)

    # Find the approved order in log
    approved = None
    for o in reversed(log['orders']):
        if o.get('fingerprint') == fp and o.get('status') == 'approved':
            approved = o
            break

    if not approved:
        print("No approved order found for this fingerprint.", file=sys.stderr)
        sys.exit(1)

    # Update status
    approved['status'] = args.status
    approved['result_time'] = datetime.now(timezone.utc).isoformat()
    if args.exchange_id:
        approved['exchange_id'] = args.exchange_id
    if args.filled_qty:
        approved['filled_qty'] = int(args.filled_qty)
    if args.filled_price:
        approved['filled_price'] = float(args.filled_price)
    if args.note:
        approved['note'] = args.note

    # If placed with fill, update portfolio
    if args.status == 'placed' and args.filled_qty and args.filled_price:
        portfolio = load_portfolio()
        config = load_config_file()
        budget = config.get('budget', 10000)

        if portfolio.get('equity', 0) == 0:
            portfolio['equity'] = budget
            portfolio['free_equity'] = budget * (1 - config.get('cash_buffer_pct', 10) / 100)

        symbol = order.get('symbol', '')
        side = order.get('side', '')
        qty = int(args.filled_qty)
        price = float(args.filled_price)
        leverage = int(order.get('leverage', '1'))

        # Update positions
        found = False
        for pos in portfolio['positions']:
            if pos.get('symbol') == symbol:
                if side == 'buy':
                    # Add to long
                    old_qty = float(pos.get('size', 0))
                    old_entry = float(pos.get('entry_price', price))
                    new_qty = old_qty + qty
                    pos['entry_price'] = str((old_qty * old_entry + qty * price) / new_qty)
                    pos['size'] = str(new_qty)
                else:
                    # Reduce long
                    pos['size'] = str(float(pos.get('size', 0)) - qty)
                    if float(pos['size']) <= 0:
                        portfolio['positions'].remove(pos)
                found = True
                break

        if not found and side == 'buy':
            portfolio['positions'].append({
                'symbol': symbol,
                'side': 'long',
                'size': str(qty),
                'entry_price': str(price),
                'leverage': str(leverage)
            })

        # Update equity (simplified - in reality would track P&L)
        portfolio['last_update'] = datetime.now(timezone.utc).isoformat()
        save_portfolio(portfolio)

    save_broker_log(log)
    print(f"Recorded result: {args.status}")


def cmd_fill(args):
    """Record a fill (stop loss or take profit hit)."""
    log = load_broker_log()
    portfolio = load_portfolio()
    config = load_config_file()

    symbol = args.symbol
    side = args.side
    qty = int(args.qty)
    price = float(args.price)

    # Find matching position
    for pos in portfolio['positions']:
        if pos.get('symbol') == symbol:
            pos_qty = float(pos.get('size', 0))
            if side == 'sell' and pos.get('side') == 'long' and qty <= pos_qty:
                # Closing long
                pos['size'] = str(pos_qty - qty)
                if float(pos['size']) <= 0:
                    portfolio['positions'].remove(pos)

                # Record fill
                log['fills'].append({
                    'time': datetime.now(timezone.utc).isoformat(),
                    'symbol': symbol,
                    'side': side,
                    'qty': qty,
                    'price': price,
                    'type': 'fill'
                })
                save_portfolio(portfolio)
                save_broker_log(log)
                print(f"Recorded fill: {side} {qty} {symbol} @ {price}")
                return

    print(f"No matching position found for {side} {qty} {symbol}", file=sys.stderr)
    sys.exit(1)


def cmd_flatten(args):
    """Build a flatten order."""
    portfolio = load_portfolio()
    plan = load_plan()

    symbol = args.symbol
    qty = int(args.qty)

    # Verify position exists
    pos = None
    for p in portfolio['positions']:
        if p.get('symbol') == symbol:
            pos = p
            break

    if not pos:
        print(f"No position found for {symbol}", file=sys.stderr)
        sys.exit(1)

    pos_qty = float(pos.get('size', 0))
    if qty > pos_qty:
        print(f"Requested {qty} but position is {pos_qty}", file=sys.stderr)
        sys.exit(1)

    # Build market sell order
    order = {
        'symbol': symbol,
        'side': 'sell',
        'size': str(qty),
        'order_type': 'market',
        'time_in_force': 'gtc',
        'leverage': pos.get('leverage', '1'),
        'margin_mode': 'cross',
        'why': f'flatten by flat-by time: close {qty} {symbol}',
        'plan': plan or {}
    }

    # Save as orders.json (replaces any existing)
    with open(ORDERS_FILE, 'w') as f:
        json.dump([order], f, indent=2)

    print(f"Flatten order written to {ORDERS_FILE}")
    print("Run crypto-risk, then crypto-broker approve.")


def cmd_log(args):
    """Show broker log."""
    log = load_broker_log()

    print("ORDERS:")
    for o in log.get('orders', []):
        time_str = o.get('time', '')[:19].replace('T', ' ')
        status = o.get('status', '')
        order = o.get('order', {})
        symbol = order.get('symbol', '')
        side = order.get('side', '')
        size = order.get('size', '')
        print(f"  {time_str}  {status:10s}  {side:4s} {size:>4s} {symbol}")

    print("\nFILLS:")
    for f in log.get('fills', []):
        time_str = f.get('time', '')[:19].replace('T', ' ')
        print(f"  {time_str}  {f.get('side', ''):4s} {f.get('qty', ''):>4s} {f.get('symbol', '')} @ {f.get('price', '')}")


def main():
    parser = argparse.ArgumentParser(description='Crypto Order Executor')
    sub = parser.add_subparsers(dest='command', required=True)

    # show
    p_s = sub.add_parser('show', help='Show all tickets')

    # approve
    p_a = sub.add_parser('approve', help='Approve an order')
    p_a.add_argument('--index', type=int, required=True, help='Order index (1-based)')
    p_a.add_argument('--reply', required=True, help='User reply (must be "yes")')

    # result
    p_r = sub.add_parser('result', help='Record order result')
    p_r.add_argument('--index', type=int, required=True, help='Order index (1-based)')
    p_r.add_argument('--status', required=True, choices=['placed', 'denied', 'failed', 'canceled'])
    p_r.add_argument('--exchange-id', help='Exchange order ID')
    p_r.add_argument('--filled-qty', help='Filled quantity')
    p_r.add_argument('--filled-price', help='Filled price')
    p_r.add_argument('--note', help='Note for failed/denied')

    # fill
    p_f = sub.add_parser('fill', help='Record a fill')
    p_f.add_argument('--symbol', required=True)
    p_f.add_argument('--side', required=True, choices=['buy', 'sell'])
    p_f.add_argument('--qty', type=int, required=True)
    p_f.add_argument('--price', type=float, required=True)

    # flatten
    p_fl = sub.add_parser('flatten', help='Build flatten order')
    p_fl.add_argument('--symbol', required=True)
    p_fl.add_argument('--qty', type=int, required=True)

    # log
    p_l = sub.add_parser('log', help='Show broker log')

    args = parser.parse_args()

    if args.command == 'show':
        cmd_show(args)
    elif args.command == 'approve':
        cmd_approve(args)
    elif args.command == 'result':
        cmd_result(args)
    elif args.command == 'fill':
        cmd_fill(args)
    elif args.command == 'flatten':
        cmd_flatten(args)
    elif args.command == 'log':
        cmd_log(args)


if __name__ == '__main__':
    main()