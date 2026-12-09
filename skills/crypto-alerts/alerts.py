#!/usr/bin/env python3
"""
Crypto Price Alerts for Delta Exchange perpetual futures.
"""

import os
import sys
import json
import argparse
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config, get_current_session

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
STATE_DIR = DATA_DIR / 'state'
STATE_DIR.mkdir(exist_ok=True)

ALERTS_FILE = DATA_DIR / 'alerts.json'
ALERTS_STATE_FILE = STATE_DIR / 'alerts.json'
PRICES_FILE = DATA_DIR / 'prices.json'
PLAN_FILE = DATA_DIR / 'plan.json'
PORTFOLIO_FILE = DATA_DIR / 'portfolio.json'


def load_alerts() -> List[Dict]:
    if ALERTS_FILE.exists():
        with open(ALERTS_FILE) as f:
            return json.load(f)
    return []


def save_alerts(alerts: List[Dict]):
    with open(ALERTS_FILE, 'w') as f:
        json.dump(alerts, f, indent=2)


def load_alerts_state() -> Dict:
    if ALERTS_STATE_FILE.exists():
        with open(ALERTS_STATE_FILE) as f:
            return json.load(f)
    return {'rung': {}}


def save_alerts_state(state: Dict):
    with open(ALERTS_STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)


def load_plan() -> Optional[Dict]:
    if PLAN_FILE.exists():
        with open(PLAN_FILE) as f:
            return json.load(f)
    return None


def load_portfolio() -> Dict:
    if PORTFOLIO_FILE.exists():
        with open(PORTFOLIO_FILE) as f:
            return json.load(f)
    return {}


def load_prices() -> Dict:
    if PRICES_FILE.exists():
        with open(PRICES_FILE) as f:
            return json.load(f)
    return {'as_of': None, 'prices': {}}


def save_prices(prices: Dict):
    with open(PRICES_FILE, 'w') as f:
        json.dump(prices, f, indent=2)


def load_config_file() -> Dict:
    config_file = DATA_DIR / 'config.json'
    if config_file.exists():
        with open(config_file) as f:
            return json.load(f)
    return {}


def fetch_mark_price(client: DeltaClient, symbol: str) -> Optional[float]:
    """Fetch mark price for a symbol."""
    try:
        tickers = client.get_tickers()
        for t in tickers:
            if t['symbol'] == symbol and t.get('mark_price'):
                return float(t['mark_price'])
    except Exception as e:
        print(f"Error fetching price for {symbol}: {e}", file=sys.stderr)
    return None


def fetch_funding_rate(client: DeltaClient, symbol: str) -> Optional[float]:
    """Fetch latest funding rate for a symbol."""
    try:
        history = client.get_funding_rate_history(symbol, start=int(time.time()) - 86400)
        if history:
            latest = max(history, key=lambda x: x.get('timestamp', 0))
            return float(latest.get('funding_rate', 0))
    except Exception as e:
        print(f"Error fetching funding for {symbol}: {e}", file=sys.stderr)
    return None


def get_session_open_price(client: DeltaClient, symbol: str, session: str = None) -> Optional[float]:
    """Get session open price (first candle of session)."""
    if session is None:
        from delta_client import get_current_session
        session = get_current_session()

    now = datetime.now(timezone.utc)
    date = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if session == 'asian':
        start = date.replace(hour=0)
    elif session == 'european':
        start = date.replace(hour=8)
    else:
        start = date.replace(hour=16)

    start_ts = int(start.timestamp())
    end_ts = start_ts + 300

    try:
        candles = client.get_candles(symbol, '5m', start=start_ts, end=end_ts)
        if candles:
            return float(candles[0]['open'])
    except Exception:
        pass
    return None


def cmd_clock(args):
    """Show UTC clock and next session."""
    now = datetime.now(timezone.utc)
    if args.now:
        now = datetime.fromisoformat(args.now.replace('Z', '+00:00'))

    print(f"UTC: {now.strftime('%Y-%m-%d %H:%M:%S')}")

    # Next session
    hour = now.hour
    if hour < 8:
        next_sess = 'asian'
        next_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if next_time <= now:
            next_time = next_time + timedelta(days=1)
    elif hour < 16:
        next_sess = 'european'
        next_time = now.replace(hour=8, minute=0, second=0, microsecond=0)
        if next_time <= now:
            next_time = next_time + timedelta(days=1)
    else:
        next_sess = 'us'
        next_time = now.replace(hour=16, minute=0, second=0, microsecond=0)
        if next_time <= now:
            next_time = next_time + timedelta(days=1)

    print(f"Next session: {next_sess} at {next_time.strftime('%H:%M UTC')}")


def cmd_add(args):
    """Add an alert rule."""
    alerts = load_alerts()
    plan = load_plan()

    rule = {
        'id': '',
        'type': '',
        'symbol': '',
        'price': 0,
        'pct': 0,
        'direction': '',
        'ref': '',
        'at': '',
        'hours': 0,
        'label': '',
        'date': '',
        'session': '',
        'rate': 0,
        'rearm': False,
        'created': datetime.now(timezone.utc).isoformat()
    }

    if args.from_plan:
        if not plan:
            print("No plan.json found. Run crypto-exit first.", file=sys.stderr)
            sys.exit(1)

        symbol = plan['symbol']
        entry = plan['entry']
        stop = plan['stop']
        target = plan['target']
        flat_by_hours = plan.get('flat_by_hours', 24)
        entry_time = datetime.fromisoformat(plan['entry_time'].replace('Z', '+00:00'))

        # Stop alert
        alerts.append({
            'id': f"{symbol.lower()}-plan-stop",
            'type': 'stop',
            'symbol': symbol,
            'price': stop,
            'label': f'plan stop for {symbol}',
            'date': entry_time.date().isoformat(),
            'rearm': False
        })

        # Target alert
        alerts.append({
            'id': f"{symbol.lower()}-plan-target",
            'type': 'target',
            'symbol': symbol,
            'price': target,
            'label': f'plan target for {symbol}',
            'date': entry_time.date().isoformat(),
            'rearm': False
        })

        # Flat by alert
        flat_by_time = entry_time + timedelta(hours=flat_by_hours)
        alerts.append({
            'id': f"{symbol.lower()}-flat-by",
            'type': 'time',
            'symbol': symbol,
            'at': flat_by_time.strftime('%H:%M'),
            'label': f'flat by {flat_by_hours}h from entry',
            'date': entry_time.date().isoformat(),
            'rearm': False
        })

        save_alerts(alerts)
        print(f"Added 3 alerts from plan for {symbol}:")
        print(f"  Stop: {stop}")
        print(f"  Target: {target}")
        print(f"  Flat by: {flat_by_time.strftime('%H:%M UTC')} ({flat_by_hours}h)")
        return

    if args.symbol:
        rule['symbol'] = args.symbol.upper()

    if args.stop is not None:
        rule['type'] = 'stop'
        rule['price'] = args.stop
        rule['label'] = args.label or f'stop for {rule["symbol"]}'

    elif args.target is not None:
        rule['type'] = 'target'
        rule['price'] = args.target
        rule['label'] = args.label or f'target for {rule["symbol"]}'

    elif args.above is not None:
        rule['type'] = 'above'
        rule['price'] = args.above
        rule['label'] = args.label or f'above {args.above} for {rule["symbol"]}'

    elif args.below is not None:
        rule['type'] = 'below'
        rule['price'] = args.below
        rule['label'] = args.label or f'below {args.below} for {rule["symbol"]}'

    elif args.pct is not None:
        rule['type'] = 'pct_move'
        rule['pct'] = args.pct
        rule['direction'] = args.direction or 'up'
        rule['ref'] = args.ref or 'open'
        rule['label'] = args.label or f'{args.pct}% move from {rule["ref"]}'

    elif args.at:
        rule['type'] = 'time'
        rule['at'] = args.at
        rule['label'] = args.label or f'time alert at {args.at}'
        if args.hours:
            rule['hours'] = args.hours

    elif args.session_start:
        rule['type'] = 'session_start'
        rule['session'] = args.session_start
        rule['label'] = args.label or f'{args.session_start} session start'

    elif args.funding is not None:
        rule['type'] = 'funding'
        rule['rate'] = args.funding
        rule['label'] = args.label or f'funding rate {args.funding*100:.2f}%'
        if args.symbol:
            rule['symbol'] = args.symbol.upper()

    else:
        print("Must specify one of: --stop, --target, --above, --below, --pct, --at, --session-start, --funding, or --from-plan", file=sys.stderr)
        sys.exit(1)

    if args.date:
        rule['date'] = args.date
    elif plan:
        entry_time = datetime.fromisoformat(plan['entry_time'].replace('Z', '+00:00'))
        rule['date'] = entry_time.date().isoformat()

    rule['rearm'] = args.rearm

    # Generate ID if not set
    if not rule['id']:
        base = f"{rule['symbol'].lower()}-{rule['type']}"
        if rule['type'] in ('stop', 'target', 'above', 'below'):
            base += f"-{rule['price']}"
        elif rule['type'] == 'pct_move':
            base += f"-{rule['pct']}{rule['direction']}"
        elif rule['type'] == 'time':
            base += f"-{rule['at'].replace(':', '')}"
        rule['id'] = base

    # Check for duplicate
    for a in alerts:
        if a['id'] == rule['id']:
            print(f"Alert with id {rule['id']} already exists. Use reset first.", file=sys.stderr)
            sys.exit(1)

    alerts.append(rule)
    save_alerts(alerts)
    print(f"Added alert: {rule['id']} ({rule['type']})")


def cmd_check(args):
    """Check all active alerts."""
    alerts = load_alerts()
    state = load_alerts_state()
    config = load_config_file()

    if not alerts:
        print("No alerts. Add some with 'add'.")
        return

    now = datetime.now(timezone.utc)
    if args.now:
        now = datetime.fromisoformat(args.now.replace('Z', '+00:00'))

    today = now.date().isoformat()
    rung = state.get('rung', {})

    # Get symbols to check
    symbols = set()
    for a in alerts:
        if a.get('date') and a['date'] != today:
            continue
        if a['symbol']:
            symbols.add(a['symbol'])

    # Fetch prices
    client = create_client_from_config()
    prices = {}
    session_opens = {}
    funding_rates = {}

    for sym in symbols:
        price = fetch_mark_price(client, sym)
        if price is not None:
            prices[sym] = price

        # Session open for pct_move
        session = get_current_session(now)
        open_price = get_session_open_price(client, sym, session)
        if open_price is not None:
            session_opens[sym] = open_price

        # Funding rate
        if any(a['type'] == 'funding' and (not a['symbol'] or a['symbol'] == sym) for a in alerts):
            fr = fetch_funding_rate(client, sym)
            if fr is not None:
                funding_rates[sym] = fr

    # Update prices.json
    price_data = {'as_of': now.isoformat(), 'prices': prices}
    existing = load_prices()
    existing_prices = existing.get('prices', {})
    existing_prices.update(prices)
    price_data['prices'] = existing_prices
    save_prices(price_data)

    # Check alerts
    hit = False
    for alert in alerts:
        aid = alert['id']
        atype = alert['type']
        symbol = alert['symbol']

        # Skip if date doesn't match
        if alert.get('date') and alert['date'] != today:
            continue

        # Skip if already rung today
        rung_key = f"{aid}:{today}"
        if rung_key in rung and not alert.get('rearm', False):
            continue

        triggered = False
        msg = ""

        if atype in ('above', 'target'):
            price = prices.get(symbol)
            level = alert['price']
            if price is not None and price >= level:
                triggered = True
                msg = f"ALERT {alert['label']}: {symbol} mark ${price:.4f} >= ${level:.4f}"

        elif atype in ('below', 'stop'):
            price = prices.get(symbol)
            level = alert['price']
            if price is not None and price <= level:
                triggered = True
                msg = f"ALERT {alert['label']}: {symbol} mark ${price:.4f} <= ${level:.4f}"

        elif atype == 'pct_move':
            price = prices.get(symbol)
            ref_price = session_opens.get(symbol) if alert['ref'] == 'open' else alert.get('ref_price')
            if price is not None and ref_price is not None and ref_price > 0:
                pct = ((price - ref_price) / ref_price) * 100
                direction = alert.get('direction', 'up')
                if direction == 'up' and pct >= alert['pct']:
                    triggered = True
                    msg = f"ALERT {alert['label']}: {symbol} up {pct:.2f}% from {alert['ref']} (${price:.4f} vs ${ref_price:.4f})"
                elif direction == 'down' and pct <= -alert['pct']:
                    triggered = True
                    msg = f"ALERT {alert['label']}: {symbol} down {abs(pct):.2f}% from {alert['ref']} (${price:.4f} vs ${ref_price:.4f})"

        elif atype == 'time':
            at_time = alert['at']
            if ':' in at_time:
                hh, mm = map(int, at_time.split(':'))
                alert_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if alert.get('hours', 0) > 0 and plan:
                    entry_time = datetime.fromisoformat(plan['entry_time'].replace('Z', '+00:00'))
                    alert_dt = entry_time + timedelta(hours=alert['hours'])
                if now >= alert_dt and (not rung.get(rung_key) or alert.get('rearm')):
                    triggered = True
                    msg = f"ALERT {alert['label']}: it is {now.strftime('%H:%M UTC')} (set for {at_time})"

        elif atype == 'session_start':
            session = alert['session']
            session_times = {'asian': 0, 'european': 8, 'us': 16}
            if session in session_times:
                sess_hour = session_times[session]
                alert_dt = now.replace(hour=sess_hour, minute=0, second=0, microsecond=0)
                if now >= alert_dt and (not rung.get(rung_key) or alert.get('rearm')):
                    triggered = True
                    msg = f"ALERT {alert['label']}: {session} session started at {sess_hour}:00 UTC"

        elif atype == 'funding':
            fr = funding_rates.get(symbol)
            threshold = alert['rate']
            if fr is not None and abs(fr) >= threshold:
                triggered = True
                direction = "longs pay shorts" if fr > 0 else "shorts pay longs"
                msg = f"ALERT {alert['label']}: {symbol} funding {fr:.4%} ({direction})"

        if triggered:
            hit = True
            print(msg)
            rung[rung_key] = now.isoformat()

    # Save state
    state['rung'] = rung
    save_alerts_state(state)

    if not hit:
        # Print status
        watched = [a for a in alerts if not a.get('date') or a['date'] == today]
        syms = set(a['symbol'] for a in watched if a['symbol'])
        price_str = ', '.join(f"{s} ${prices.get(s, 'N/A'):.4f}" for s in syms)
        session = get_current_session(now)
        print(f"UTC {now.strftime('%Y-%m-%d %H:%M')} ({session} session).")
        print(f"Nothing hit. {len(watched)} rule(s) watched today, {price_str}.")

    if hit:
        sys.exit(0)
    else:
        sys.exit(1)


def cmd_quote(args):
    """Fetch and save mark prices."""
    client = create_client_from_config()
    config = load_config_file()

    symbols = []
    if args.symbols:
        symbols = [s.strip().upper() for s in args.symbols.split(',')]
    elif args.holdings:
        portfolio = load_portfolio()
        plan = load_plan()
        for pos in portfolio.get('positions', []):
            symbols.append(pos['symbol'])
        if plan:
            symbols.append(plan['symbol'])
        symbols = list(set(symbols))

    if not symbols:
        print("No symbols. Provide --symbols or use --holdings.")
        return

    prices = {}
    for sym in symbols:
        price = fetch_mark_price(client, sym)
        if price is not None:
            prices[sym] = price
            print(f"  {sym}: ${price:.4f}")
        else:
            print(f"  {sym}: N/A")
        time.sleep(0.1)

    if args.write:
        price_data = {'as_of': datetime.now(timezone.utc).isoformat(), 'prices': prices}
        existing = load_prices()
        existing_prices = existing.get('prices', {})
        existing_prices.update(prices)
        price_data['prices'] = existing_prices
        save_prices(price_data)
        print(f"Saved to {PRICES_FILE}")


def cmd_list(args):
    """List all alerts."""
    alerts = load_alerts()
    state = load_alerts_state()
    rung = state.get('rung', {})

    if not alerts:
        print("No alerts.")
        return

    today = datetime.now(timezone.utc).date().isoformat()
    for a in alerts:
        status = "ACTIVE"
        if a.get('date') and a['date'] != today:
            status = f"EXPIRED ({a['date']})"
        rung_key = f"{a['id']}:{today}"
        if rung_key in rung:
            status += " [RUNG]"

        details = []
        if a['type'] in ('above', 'target', 'below', 'stop'):
            details.append(f"${a['price']:.4f}")
        if a['type'] == 'pct_move':
            details.append(f"{a['pct']}% {a.get('direction', 'up')} from {a.get('ref', 'open')}")
        if a['type'] == 'time':
            details.append(f"at {a['at']}")
        if a['type'] == 'funding':
            details.append(f"rate >= {a['rate']*100:.2f}%")

        print(f"  {a['id']:30s} [{status}] {a['type']:12s} {a['symbol']:10s} {', '.join(details)}  {a.get('label', '')}")


def cmd_reset(args):
    """Reset an alert (allow it to ring again)."""
    state = load_alerts_state()
    rung = state.get('rung', {})

    if args.id:
        # Reset specific alert for today
        today = datetime.now(timezone.utc).date().isoformat()
        key = f"{args.id}:{today}"
        if key in rung:
            del rung[key]
            save_alerts_state(state)
            print(f"Reset {args.id} for {today}")
        else:
            print(f"{args.id} not rung today")
    else:
        # Reset all for today
        today = datetime.now(timezone.utc).date().isoformat()
        keys = [k for k in rung if k.endswith(f":{today}")]
        for k in keys:
            del rung[k]
        save_alerts_state(state)
        print(f"Reset {len(keys)} alerts for {today}")


def main():
    parser = argparse.ArgumentParser(description='Crypto Price Alerts')
    sub = parser.add_subparsers(dest='command', required=True)

    # clock
    p_c = sub.add_parser('clock', help='Show UTC clock')
    p_c.add_argument('--now', help='Pin clock (UTC ISO)')

    # add
    p_a = sub.add_parser('add', help='Add alert rule')
    p_a.add_argument('--from-plan', action='store_true', help='Add stop/target/flat-by from plan.json')
    p_a.add_argument('--symbol', help='Symbol (e.g., BTCUSD)')
    p_a.add_argument('--stop', type=float, help='Stop price')
    p_a.add_argument('--target', type=float, help='Target price')
    p_a.add_argument('--above', type=float, help='Alert above price')
    p_a.add_argument('--below', type=float, help='Alert below price')
    p_a.add_argument('--pct', type=float, help='Percent move')
    p_a.add_argument('--direction', choices=['up', 'down'], help='Direction for pct move')
    p_a.add_argument('--ref', choices=['open', 'close'], help='Reference for pct move')
    p_a.add_argument('--at', help='Time alert (HH:MM UTC)')
    p_a.add_argument('--hours', type=int, help='Hours from entry for time alert')
    p_a.add_argument('--session-start', choices=['asian', 'european', 'us'], help='Alert at session start')
    p_a.add_argument('--funding', type=float, help='Funding rate threshold (e.g., 0.0005)')
    p_a.add_argument('--date', help='Date for alert (YYYY-MM-DD)')
    p_a.add_argument('--label', help='Label for alert')
    p_a.add_argument('--rearm', action='store_true', help='Allow re-arming after price moves back')

    # check
    p_ch = sub.add_parser('check', help='Check alerts')
    p_ch.add_argument('--now', help='Pin clock (UTC ISO)')

    # quote
    p_q = sub.add_parser('quote', help='Fetch mark prices')
    p_q.add_argument('--symbols', help='Comma-separated symbols')
    p_q.add_argument('--holdings', action='store_true', help='Portfolio + plan symbols')
    p_q.add_argument('--write', action='store_true', help='Save to trader/prices.json')

    # list
    p_l = sub.add_parser('list', help='List alerts')

    # reset
    p_r = sub.add_parser('reset', help='Reset alert')
    p_r.add_argument('id', nargs='?', help='Alert ID (omit to reset all for today)')

    args = parser.parse_args()

    if args.command == 'clock':
        cmd_clock(args)
    elif args.command == 'add':
        cmd_add(args)
    elif args.command == 'check':
        cmd_check(args)
    elif args.command == 'quote':
        cmd_quote(args)
    elif args.command == 'list':
        cmd_list(args)
    elif args.command == 'reset':
        cmd_reset(args)


if __name__ == '__main__':
    main()