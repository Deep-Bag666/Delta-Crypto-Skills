#!/usr/bin/env python3
"""
Crypto Risk Manager for Delta Exchange perpetual futures.
"""

import os
import sys
import json
import argparse
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
STATE_DIR = DATA_DIR / 'state'
STATE_DIR.mkdir(exist_ok=True)

CONFIG_FILE = DATA_DIR / 'config.json'
ORDERS_FILE = DATA_DIR / 'orders.json'
PORTFOLIO_FILE = DATA_DIR / 'portfolio.json'
PRICES_FILE = DATA_DIR / 'prices.json'
BROKER_LOG_FILE = STATE_DIR / 'broker.json'
RISK_STATE_FILE = STATE_DIR / 'crypto-risk.json'


def load_config_file() -> Dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def load_orders() -> List[Dict]:
    if ORDERS_FILE.exists():
        with open(ORDERS_FILE) as f:
            data = json.load(f)
            return data if isinstance(data, list) else [data]
    return []


def load_portfolio() -> Dict:
    if PORTFOLIO_FILE.exists():
        with open(PORTFOLIO_FILE) as f:
            return json.load(f)
    return {}


def load_prices() -> Dict:
    if PRICES_FILE.exists():
        with open(PRICES_FILE) as f:
            return json.load(f)
    return {}


def load_broker_log() -> Dict:
    if BROKER_LOG_FILE.exists():
        with open(BROKER_LOG_FILE) as f:
            return json.load(f)
    return {'orders': [], 'fills': []}


def load_risk_state() -> Dict:
    if RISK_STATE_FILE.exists():
        with open(RISK_STATE_FILE) as f:
            return json.load(f)
    return {'verdicts': {}}


def save_risk_state(state: Dict):
    with open(RISK_STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)


def order_fingerprint(order: Dict) -> str:
    """Create a fingerprint of the order for matching verdicts."""
    # Key fields that define the order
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


def is_exit_order(order: Dict, portfolio: Dict) -> bool:
    """Determine if this is an exit (reducing position) vs entry."""
    symbol = order.get('symbol', '')
    side = order.get('side', '')
    size = int(order.get('size', '0'))

    positions = portfolio.get('positions', [])
    for pos in positions:
        if pos.get('symbol') == symbol:
            pos_size = float(pos.get('size', 0))
            pos_side = pos.get('side', 'long')
            if pos_side == 'long' and side == 'sell' and size <= pos_size:
                return True
            if pos_side == 'short' and side == 'buy' and size <= pos_size:
                return True
    return False


def get_fresh_entry_price(order: Dict, plan: Dict, prices: Dict) -> Tuple[float, str]:
    """Get the entry price to measure risk from."""
    order_type = order.get('order_type', 'market')
    symbol = order.get('symbol', '')

    if order_type == 'limit':
        limit_price = order.get('limit_price')
        if limit_price:
            return float(limit_price), 'limit_price'

    # Market order: higher of plan entry and fresh mark price
    plan_entry = plan.get('entry', 0) if plan else 0
    mark_price = prices.get('prices', {}).get(symbol)
    mark_ts = prices.get('as_of')

    if mark_price and mark_ts:
        mark_time = datetime.fromisoformat(mark_ts.replace('Z', '+00:00'))
        age = (datetime.now(timezone.utc) - mark_time).total_seconds() / 60
        if age <= 15:
            fresh_price = float(mark_price)
            if fresh_price > plan_entry:
                return fresh_price, f'mark_price ({age:.0f} min old)'

    return plan_entry, 'plan_entry'


def check_format(order: Dict) -> Optional[str]:
    """Check order format."""
    if not order.get('symbol'):
        return "missing symbol"
    if order.get('side') not in ('buy', 'sell'):
        return "side must be buy or sell"
    if not order.get('size') and not order.get('notional'):
        return "missing size or notional"
    if order.get('size') and order.get('notional'):
        return "both size and notional provided"

    # Bracket checks
    if order.get('stop_loss_price') or order.get('take_profit_price'):
        if not order.get('stop_loss_price'):
            return "bracket missing stop_loss_price"
        if not order.get('take_profit_price'):
            return "bracket missing take_profit_price"
        try:
            int(order.get('size', '0'))
        except ValueError:
            return "bracket size must be whole contracts"
        if order.get('time_in_force') != 'gtc':
            return "bracket time_in_force must be gtc"

    if order.get('order_type') == 'limit' and not order.get('limit_price'):
        return "limit order missing limit_price"

    return None


def check_asset(order: Dict, config: Dict) -> Optional[str]:
    """Check asset type."""
    symbol = order.get('symbol', '')

    # Check if it's a perpetual future (ends with USD or USDT typically)
    if not (symbol.endswith('USD') or symbol.endswith('USDT')):
        # Could be an option (C-BTC-... or P-BTC-...)
        if symbol.startswith('C-') or symbol.startswith('P-') or symbol.startswith('MV-'):
            if not config.get('allow_options', False):
                return f"options not allowed (symbol: {symbol})"
        elif symbol.endswith('_INR'):
            return f"spot INR pairs not allowed (symbol: {symbol})"
        else:
            return f"unknown asset type: {symbol}"

    return None


def check_short(order: Dict, portfolio: Dict, config: Dict) -> Optional[str]:
    """Check short selling."""
    if order.get('side') != 'sell':
        return None
    if config.get('allow_short', False):
        return None

    symbol = order.get('symbol', '')
    size = int(order.get('size', '0'))

    positions = portfolio.get('positions', [])
    for pos in positions:
        if pos.get('symbol') == symbol and pos.get('side') == 'long':
            pos_size = float(pos.get('size', 0))
            if size <= pos_size:
                return None  # Closing long position

    return "short selling not allowed"


def check_blocked(order: Dict, config: Dict, is_exit: bool) -> Optional[str]:
    """Check blocked symbols."""
    if is_exit:
        return None
    symbol = order.get('symbol', '')
    blocked = config.get('blocked', [])
    if symbol in blocked:
        return f"symbol {symbol} is blocked"
    return None


def check_size(order: Dict, config: Dict, is_exit: bool) -> Optional[str]:
    """Check order size limits."""
    if is_exit:
        return None

    symbol = order.get('symbol', '')
    size = int(order.get('size', '0'))
    entry_price = float(order.get('limit_price', 0)) or 0

    # Need a price to check notional
    if entry_price == 0:
        # Try to get from plan or prices
        pass  # Will be checked in loss check

    min_order = config.get('min_order_usdt', config.get('min_order_usd', 10))
    max_order = config.get('max_order_usdt', config.get('max_order_usd', 5000))

    if entry_price > 0:
        notional = size * entry_price
        if notional < min_order:
            return f"order notional ${notional:.2f} under minimum ${min_order}"
        if notional > max_order:
            return f"order notional ${notional:.2f} over maximum ${max_order}"

    return None


def check_position(order: Dict, portfolio: Dict, config: Dict, is_exit: bool) -> Optional[str]:
    """Check position cap."""
    if is_exit:
        return None

    symbol = order.get('symbol', '')
    side = order.get('side', '')
    size = int(order.get('size', '0'))
    entry_price = float(order.get('limit_price', 0)) or 0

    max_pct = config.get('max_position_pct', 50) / 100
    budget = config.get('budget', 10000)
    max_notional = budget * max_pct

    # Current position notional
    current_notional = 0
    for pos in portfolio.get('positions', []):
        if pos.get('symbol') == symbol:
            pos_size = float(pos.get('size', 0))
            pos_entry = float(pos.get('entry_price', entry_price or 0))
            current_notional += pos_size * pos_entry

    if entry_price > 0:
        new_notional = current_notional + (size * entry_price)
        if new_notional > max_notional:
            return f"position notional ${new_notional:.2f} would exceed {max_pct*100:.0f}% cap (${max_notional:.2f})"

    return None


def check_equity(order: Dict, portfolio: Dict, config: Dict, is_exit: bool) -> Optional[str]:
    """Check equity buffer and margin."""
    if is_exit:
        return None

    symbol = order.get('symbol', '')
    side = order.get('side', '')
    size = int(order.get('size', '0'))
    entry_price = float(order.get('limit_price', 0)) or 0
    leverage = int(order.get('leverage', '1'))
    margin_mode = order.get('margin_mode', 'cross')

    if entry_price == 0:
        return None  # Can't check without price

    notional = size * entry_price
    margin_required = notional / leverage if leverage > 1 else notional

    # Available equity
    equity = portfolio.get('equity', config.get('budget', 10000))
    cash_buffer_pct = config.get('cash_buffer_pct', 10)
    min_equity = equity * (cash_buffer_pct / 100)
    available = equity - min_equity

    # Subtract margin used by existing positions
    used_margin = 0
    for pos in portfolio.get('positions', []):
        pos_size = float(pos.get('size', 0))
        pos_entry = float(pos.get('entry_price', 0))
        pos_lev = int(pos.get('leverage', 1))
        used_margin += (pos_size * pos_entry) / pos_lev if pos_lev > 1 else pos_size * pos_entry

    free_margin = available - used_margin

    if margin_required > free_margin:
        return f"margin required ${margin_required:.2f} exceeds free margin ${free_margin:.2f} (equity ${equity:.2f}, buffer ${min_equity:.2f}, used ${used_margin:.2f})"

    return None


def check_stop(order: Dict, plan: Dict, entry_price: float, config: Dict, is_exit: bool) -> Optional[str]:
    """Check stop loss."""
    if is_exit:
        return None

    if not config.get('require_stop', True):
        return None

    stop_price = order.get('stop_loss_price')
    plan_stop = plan.get('stop') if plan else None

    if not stop_price and not plan_stop:
        return "no stop loss (require_stop is true)"

    stop = float(stop_price) if stop_price else float(plan_stop)

    if stop >= entry_price:
        return f"stop ${stop:.4f} is at or above entry ${entry_price:.4f}"

    return None


def check_loss(order: Dict, plan: Dict, entry_price: float, config: Dict, is_exit: bool) -> Optional[str]:
    """Check max loss per trade."""
    if is_exit:
        return None

    stop_price = order.get('stop_loss_price')
    plan_stop = plan.get('stop') if plan else None

    if not stop_price and not plan_stop:
        return None  # Already caught by check_stop

    stop = float(stop_price) if stop_price else float(plan_stop)
    size = int(order.get('size', '0'))

    max_loss = config.get('max_loss_per_trade_usdt', config.get('max_loss_per_trade_usd', 100))
    loss_at_stop = size * (entry_price - stop)

    if loss_at_stop > max_loss:
        return f"max loss at stop ${loss_at_stop:.2f} exceeds limit ${max_loss} ({size} contracts x ${entry_price - stop:.4f} risk)"

    return None


def check_reward_risk(order: Dict, plan: Dict, entry_price: float, config: Dict, is_exit: bool) -> Optional[str]:
    """Check reward:risk ratio."""
    if is_exit:
        return None

    target_price = order.get('take_profit_price')
    plan_target = plan.get('target') if plan else None
    stop_price = order.get('stop_loss_price')
    plan_stop = plan.get('stop') if plan else None

    if not target_price and not plan_target:
        return "no take profit target"

    target = float(target_price) if target_price else float(plan_target)
    stop = float(stop_price) if stop_price else float(plan_stop)

    risk = entry_price - stop
    reward = target - entry_price

    if risk <= 0:
        return None  # Already caught by check_stop

    rr = reward / risk
    min_rr = config.get('min_reward_risk', 1.5)

    if rr < min_rr:
        return f"reward:risk {rr:.2f} under minimum {min_rr} (target ${target:.4f}, stop ${stop:.4f}, entry ${entry_price:.4f})"

    return None


def check_daily_loss(order: Dict, plan: Dict, entry_price: float, config: Dict, is_exit: bool, broker_log: Dict) -> Optional[str]:
    """Check 24h daily loss limit."""
    if is_exit:
        return None

    stop_price = order.get('stop_loss_price')
    plan_stop = plan.get('stop') if plan else None

    if not stop_price and not plan_stop:
        return None

    stop = float(stop_price) if stop_price else float(plan_stop)
    size = int(order.get('size', '0'))
    this_loss = size * (entry_price - stop)

    max_daily = config.get('max_daily_loss_usdt', config.get('max_daily_loss_usd', 300))

    # Sum max losses of entries in last 24h
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    daily_loss = 0
    for o in broker_log.get('orders', []):
        if o.get('status') == 'placed':
            o_time = datetime.fromisoformat(o.get('time', '').replace('Z', '+00:00'))
            if o_time >= cutoff:
                o_stop = float(o.get('stop_loss_price', 0))
                o_entry = float(o.get('entry_price', 0))
                o_size = int(o.get('size', '0'))
                if o_stop > 0 and o_entry > 0:
                    daily_loss += o_size * (o_entry - o_stop)

    total_loss = daily_loss + this_loss
    if total_loss > max_daily:
        return f"24h daily loss ${total_loss:.2f} would exceed limit ${max_daily} (already ${daily_loss:.2f} + this ${this_loss:.2f})"

    return None


def check_trades_24h(order: Dict, config: Dict, is_exit: bool, broker_log: Dict) -> Optional[str]:
    """Check max trades per 24h."""
    if is_exit:
        return None

    max_trades = config.get('max_trades_per_24h', 10)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    trades = 0
    for o in broker_log.get('orders', []):
        if o.get('status') == 'placed':
            o_time = datetime.fromisoformat(o.get('time', '').replace('Z', '+00:00'))
            if o_time >= cutoff:
                if not is_exit_order(o, {}):  # Simplified
                    trades += 1

    if trades >= max_trades:
        return f"{trades} trades in last 24h, limit is {max_trades}"

    return None


def check_funding_risk(order: Dict, plan: Dict, config: Dict, is_exit: bool) -> Optional[str]:
    """Check estimated funding cost."""
    if is_exit:
        return None

    max_funding_pct = config.get('max_funding_pct')
    if not max_funding_pct:
        return None

    entry_price = float(order.get('limit_price', 0)) or plan.get('entry', 0)
    size = int(order.get('size', '0'))
    flat_by_hours = plan.get('flat_by_hours', 24)
    funding_rate = plan.get('funding_rate', 0.0001)

    if entry_price == 0:
        return None

    notional = size * entry_price
    funding_periods = flat_by_hours / 8
    est_funding = notional * funding_rate * funding_periods
    funding_pct = (est_funding / notional) * 100

    if funding_pct > max_funding_pct:
        return f"estimated funding {funding_pct:.2f}% of notional exceeds limit {max_funding_pct}% (${est_funding:.2f} over {flat_by_hours}h)"

    return None


def check_liquidation_risk(order: Dict, config: Dict, is_exit: bool) -> Optional[str]:
    """Check liquidation price buffer."""
    if is_exit:
        return None

    liq_buffer_pct = config.get('liq_buffer_pct')
    if not liq_buffer_pct:
        return None

    # This would need position info from Delta Exchange
    # Simplified: warn if leverage is high
    leverage = int(order.get('leverage', '1'))
    if leverage > 20:
        return f"high leverage {leverage}x: liquidation price close to entry"

    return None


def check_duplicate(order: Dict, config: Dict, is_exit: bool, broker_log: Dict) -> Optional[str]:
    """Check duplicate orders."""
    if is_exit:
        return None

    # Check if order fingerprint matches recent orders
    fp = order_fingerprint(order)

    # Check in current batch (orders.json)
    orders = load_orders()
    for o in orders:
        if o.get('status') == 'placed':
            if order_fingerprint(o) == fp:
                return f"duplicate: order with same fingerprint already in orders.json"

    # Check in last 24h
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    for o in broker_log.get('orders', []):
        if o.get('status') == 'placed':
            o_time = datetime.fromisoformat(o.get('time', '').replace('Z', '+00:00'))
            if o_time >= cutoff:
                if order_fingerprint(o) == fp:
                    return f"duplicate: order with same fingerprint placed in last 24h"

    return None


def check_halted(order: Dict, config: Dict, is_exit: bool) -> Optional[str]:
    """Check if symbol is halted."""
    # Would need to query Delta Exchange for trading status
    # Simplified: skip for now
    return None


def check_daily_limit(order: Dict, config: Dict, is_exit: bool, broker_log: Dict) -> Optional[str]:
    """Check max orders per 24h."""
    if is_exit:
        return None

    max_orders = config.get('max_orders_per_24h', 20)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    orders_count = 0
    for o in broker_log.get('orders', []):
        if o.get('status') == 'placed':
            o_time = datetime.fromisoformat(o.get('time', '').replace('Z', '+00:00'))
            if o_time >= cutoff:
                orders_count += 1

    if orders_count >= max_orders:
        return f"{orders_count} orders in last 24h, limit is {max_orders}"

    return None


def run_checks(orders: List[Dict], config: Dict, portfolio: Dict, prices: Dict,
               plan: Dict, broker_log: Dict, no_write: bool = False) -> List[Dict]:
    """Run all checks on orders."""
    results = []
    risk_state = load_risk_state() if not no_write else {'verdicts': {}}

    for i, order in enumerate(orders):
        fp = order_fingerprint(order)

        # Check if already has verdict today
        existing = risk_state['verdicts'].get(fp)
        if existing and existing.get('date') == datetime.now(timezone.utc).date().isoformat():
            results.append({
                'index': i + 1,
                'order': order,
                'verdict': existing['verdict'],
                'reason': existing.get('reason', ''),
                'cached': True
            })
            continue

        is_exit = is_exit_order(order, portfolio)
        symbol = order.get('symbol', '')

        # Get entry price for risk measurement
        entry_price, price_source = get_fresh_entry_price(order, plan, prices)

        # Run checks
        checks = [
            ('format', lambda: check_format(order)),
            ('asset', lambda: check_asset(order, config)),
            ('short', lambda: check_short(order, portfolio, config)),
            ('blocked', lambda: check_blocked(order, config, is_exit)),
            ('size', lambda: check_size(order, config, is_exit)),
            ('position', lambda: check_position(order, portfolio, config, is_exit)),
            ('equity', lambda: check_equity(order, portfolio, config, is_exit)),
            ('stop', lambda: check_stop(order, plan, entry_price, config, is_exit)),
            ('loss', lambda: check_loss(order, plan, entry_price, config, is_exit)),
            ('reward:risk', lambda: check_reward_risk(order, plan, entry_price, config, is_exit)),
            ('daily_loss', lambda: check_daily_loss(order, plan, entry_price, config, is_exit, broker_log)),
            ('trades_24h', lambda: check_trades_24h(order, config, is_exit, broker_log)),
            ('funding', lambda: check_funding_risk(order, plan, config, is_exit)),
            ('liquidation', lambda: check_liquidation_risk(order, config, is_exit)),
            ('duplicate', lambda: check_duplicate(order, config, is_exit, broker_log)),
            ('daily_limit', lambda: check_daily_limit(order, config, is_exit, broker_log)),
            ('halted', lambda: check_halted(order, config, is_exit)),
        ]

        blocked_reasons = []

        for check_name, check_fn in checks:
            result = check_fn()
            if result is None:
                continue
            elif result == True:
                blocked_reasons.append(check_name)
            else:
                blocked_reasons.append(result)

        if blocked_reasons:
            # Order is blocked
            verdict = 'BLOCK'
            reason = '; '.join(blocked_reasons)
        else:
            # Order passes all checks
            verdict = 'PASS'
            reason = 'all checks passed'

        # Save verdict
        if not no_write:
            risk_state['verdicts'][fp] = {
                'verdict': verdict,
                'reason': reason,
                'date': datetime.now(timezone.utc).date().isoformat(),
                'time': datetime.now(timezone.utc).isoformat()
            }

        results.append({
            'index': i + 1,
            'order': order,
            'verdict': verdict,
            'reason': reason,
            'entry_price': entry_price,
            'price_source': price_source,
            'is_exit': is_exit
        })

    if not no_write:
        save_risk_state(risk_state)

    return results


def format_results(results: List[Dict], config: Dict, portfolio: Dict) -> str:
    """Format results for display."""
    lines = []
    passed = 0
    blocked = 0

    for r in results:
        idx = r['index']
        order = r['order']
        verdict = r['verdict']
        reason = r['reason']
        is_exit = r.get('is_exit', False)
        entry_price = r.get('entry_price', 0)
        price_source = r.get('price_source', '')

        symbol = order.get('symbol', '')
        side = order.get('side', '')
        size = order.get('size', '')
        stop = order.get('stop_loss_price', '')
        target = order.get('take_profit_price', '')
        leverage = order.get('leverage', '')

        type_str = 'exit' if is_exit else 'entry'

        if verdict == 'PASS':
            passed += 1
            lines.append(f"PASS  #{idx} {side} {symbol} {size} contracts, {type_str}")
            if entry_price:
                lines.append(f"          entry {entry_price:.4f} ({price_source})")
            if stop:
                lines.append(f"          stop {stop}")
            if target:
                lines.append(f"          target {target}")
            if leverage:
                lines.append(f"          leverage {leverage}x")
            if reason and reason != 'all checks passed':
                lines.append(f"          warnings: {reason}")
        else:
            blocked += 1
            lines.append(f"BLOCK #{idx} {side} {symbol} {size} contracts, {type_str}")
            if entry_price:
                lines.append(f"          entry {entry_price:.4f} ({price_source})")
            if stop:
                lines.append(f"          stop {stop}")
            if target:
                lines.append(f"          target {target}")
            lines.append(f"        - {reason}")

    # Equity after
    equity = portfolio.get('equity', config.get('budget', 10000))
    used_margin = 0
    for pos in portfolio.get('positions', []):
        pos_size = float(pos.get('size', 0))
        pos_entry = float(pos.get('entry_price', 0))
        pos_lev = int(pos.get('leverage', 1))
        used_margin += (pos_size * pos_entry) / pos_lev if pos_lev > 1 else pos_size * pos_entry

    free_equity = equity - used_margin
    lines.append(f"\n{passed} passed, {blocked} blocked at {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}. Equity: ${equity:.2f}, free: ${free_equity:.2f} ({'testnet' if config.get('exchange_env') == 'testnet' else 'mainnet'}).")

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='Crypto Risk Manager')
    parser.add_argument('--no-write', action='store_true', help='Don\'t save risk state')
    parser.add_argument('--config', default='trader/config.json', help='Path to config file')
    args = parser.parse_args()

    config = load_config_file() if args.config == 'trader/config.json' else {}
    if not config and args.config:
        with open(args.config) as f:
            config = json.load(f)

    orders = load_orders()
    portfolio = load_portfolio()
    prices = load_prices()
    broker_log = load_broker_log()

    # Load plan
    plan_file = DATA_DIR / 'plan.json'
    plan = None
    if plan_file.exists():
        with open(plan_file) as f:
            plan = json.load(f)

    results = run_checks(orders, config, portfolio, prices, plan, broker_log, no_write=args.no_write)
    print(format_results(results, config, portfolio))


if __name__ == '__main__':
    main()