#!/usr/bin/env python3
"""
Crypto Entry Timer for Delta Exchange perpetual futures.
"""

import os
import sys
import json
import argparse
import time
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config, get_current_session, get_session_range

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
STATE_DIR = DATA_DIR / 'state'
STATE_DIR.mkdir(exist_ok=True)

WATCHLIST_FILE = DATA_DIR / 'watchlist.json'
ENTRY_FILE = DATA_DIR / 'entry.json'
CONFIG_FILE = DATA_DIR / 'config.json'


def load_watchlist() -> Dict:
    if WATCHLIST_FILE.exists():
        with open(WATCHLIST_FILE) as f:
            return json.load(f)
    return {}


def load_config_file() -> Dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def save_entry(entry: Dict):
    with open(ENTRY_FILE, 'w') as f:
        json.dump(entry, f, indent=2)


def load_entry() -> Optional[Dict]:
    if ENTRY_FILE.exists():
        with open(ENTRY_FILE) as f:
            return json.load(f)
    return None


def fetch_candles(client: DeltaClient, symbol: str, interval: str,
                  start: int, end: int) -> List[Dict]:
    """Fetch candles from Delta Exchange."""
    try:
        return client.get_candles(symbol, interval, start=start, end=end)
    except Exception as e:
        print(f"Error fetching candles: {e}", file=sys.stderr)
        return []


def get_session_info(symbol: str, session: str, now: datetime,
                     session_minutes: int = 240) -> Dict:
    """Get session range and current status."""
    session_start_utc, session_end_utc = get_session_range(session, now)
    range_end_utc = session_start_utc + (session_minutes * 60)

    # Fetch session candles
    client = create_client_from_config()
    candles = fetch_candles(client, symbol, '5m', session_start_utc, int(now.timestamp()) + 60)

    # Split into range and post-range
    range_bars = session_minutes // 5
    range_candles = candles[:range_bars]
    post_range = candles[range_bars:]

    # Build range
    if range_candles:
        range_high = max(float(c['high']) for c in range_candles)
        range_low = min(float(c['low']) for c in range_candles)
        range_volumes = [float(c['volume']) for c in range_candles]
        avg_range_volume = sum(range_volumes) / len(range_volumes) if range_volumes else 0
    else:
        range_high = range_low = avg_range_volume = 0

    return {
        'session': session,
        'session_start': datetime.fromtimestamp(session_start_utc, timezone.utc).isoformat(),
        'session_end': datetime.fromtimestamp(session_end_utc, timezone.utc).isoformat(),
        'range_start': datetime.fromtimestamp(session_start_utc, timezone.utc).isoformat(),
        'range_end': datetime.fromtimestamp(range_end_utc, timezone.utc).isoformat(),
        'range_high': range_high,
        'range_low': range_low,
        'avg_range_volume': avg_range_volume,
        'range_candles': len(range_candles),
        'post_range_candles': len(post_range),
        'candles': candles
    }


def check_entry(symbol: str, session: str = None, interval: str = '5m',
                setup: str = 'session', level: float = None,
                min_volume_x: float = 1.0, session_minutes: int = 240,
                now: datetime = None, write: bool = False,
                offline_file: str = None) -> Dict:
    """Check entry status for a symbol."""

    if now is None:
        now = datetime.now(timezone.utc)

    config = load_config_file()
    active_sessions = config.get('active_sessions', ['asian', 'european', 'us'])

    if session is None:
        session = get_current_session(now)

    if session not in active_sessions:
        return {
            'symbol': symbol,
            'setup': setup,
            'status': 'session_inactive',
            'message': f'Session {session} not in active_sessions: {active_sessions}',
            'time': now.isoformat()
        }

    session_start_utc, session_end_utc = get_session_range(session, now)
    range_end_utc = session_start_utc + (session_minutes * 60)

    # Check if we're before session
    if now.timestamp() < session_start_utc:
        return {
            'symbol': symbol,
            'setup': setup,
            'status': 'not_in_session',
            'message': f'Session {session} starts at {datetime.fromtimestamp(session_start_utc, timezone.utc).strftime("%H:%M UTC")}',
            'time': now.isoformat(),
            'session': session
        }

    # Check if past flat-by
    flat_by_hours = config.get('flat_by_hours', 24)
    # For crypto, flat_by_hours is max hold time, not a clock time

    # Fetch candles
    client = create_client_from_config()

    if offline_file:
        with open(offline_file) as f:
            all_candles = json.load(f)
        candles = [c for c in all_candles if session_start_utc <= c.get('time', c.get('timestamp', 0)) <= now.timestamp() + 60]
    else:
        candles = fetch_candles(client, symbol, interval, session_start_utc, int(now.timestamp()) + 60)

    if not candles:
        return {
            'symbol': symbol,
            'setup': setup,
            'status': 'no_data',
            'message': 'No candles available',
            'time': now.isoformat()
        }

    # Build session range
    range_bars = session_minutes // (5 if interval == '5m' else 1)
    range_candles = candles[:range_bars]
    post_range = candles[range_bars:]

    if not range_candles:
        return {
            'symbol': symbol,
            'setup': setup,
            'status': 'range_forming',
            'message': f'Range still forming ({len(candles)}/{range_bars} candles)',
            'time': now.isoformat()
        }

    range_high = max(float(c['high']) for c in range_candles)
    range_low = min(float(c['low']) for c in range_candles)
    range_volumes = [float(c['volume']) for c in range_candles]
    avg_range_volume = sum(range_volumes) / len(range_volumes) if range_volumes else 0

    # Determine level to beat
    if setup == 'level' and level is not None:
        target_level = level
        level_desc = f'level {level:.4f}'
    else:
        target_level = range_high
        level_desc = f'range high {range_high:.4f}'

    # Check completed post-range candles
    triggered = False
    trigger_candle = None
    trigger_price = None
    trigger_time = None

    for c in post_range:
        close = float(c['close'])
        volume = float(c['volume'])
        candle_time = c.get('time', c.get('timestamp', 0))
        candle_close_time = candle_time + (300 if interval == '5m' else 60)

        # Only count closed candles
        if candle_close_time > now.timestamp():
            continue

        if close > target_level:
            # Check volume filter
            if min_volume_x > 1.0 and avg_range_volume > 0:
                if volume < avg_range_volume * min_volume_x:
                    continue

            triggered = True
            trigger_candle = c
            trigger_price = close
            trigger_time = datetime.fromtimestamp(candle_close_time, timezone.utc)
            break

    if triggered:
        entry = {
            'symbol': symbol,
            'setup': setup,
            'status': 'triggered',
            'time': trigger_time.isoformat(),
            'price': trigger_price,
            'level': target_level,
            'level_desc': level_desc,
            'candle': {
                'timestamp': trigger_candle.get('time', trigger_candle.get('timestamp', 0)),
                'open': trigger_candle['open'],
                'high': trigger_candle['high'],
                'low': trigger_candle['low'],
                'close': trigger_candle['close'],
                'volume': trigger_candle['volume']
            },
            'session': session,
            'session_range': {
                'high': range_high,
                'low': range_low,
                'start': datetime.fromtimestamp(session_start_utc, timezone.utc).isoformat(),
                'end': datetime.fromtimestamp(range_end_utc, timezone.utc).isoformat()
            },
            'interval': interval,
            'entry_time': trigger_time.isoformat()
        }
        if write:
            save_entry(entry)
        return entry

    # Check if session ended
    if now.timestamp() >= session_end_utc:
        return {
            'symbol': symbol,
            'setup': setup,
            'status': 'expired',
            'message': f'Session {session} ended at {datetime.fromtimestamp(session_end_utc, timezone.utc).strftime("%H:%M UTC")}',
            'time': now.isoformat(),
            'session': session,
            'level': target_level,
            'level_desc': level_desc,
            'session_range': {'high': range_high, 'low': range_low}
        }

    # Still waiting
    last_candle = post_range[-1] if post_range else range_candles[-1]
    last_close = float(last_candle['close'])
    last_candle_time = last_candle.get('time', last_candle.get('timestamp', 0))
    last_time = datetime.fromtimestamp(last_candle_time + (300 if interval == '5m' else 60), timezone.utc)
    dist = target_level - last_close
    dist_pct = (dist / target_level) * 100 if target_level > 0 else 0

    # Check if next candle is forming
    next_candle_idx = len(range_candles) + len(post_range)
    next_candle_start = session_start_utc + (next_candle_idx * (300 if interval == '5m' else 60))
    next_candle_end = next_candle_start + (300 if interval == '5m' else 60)

    if now.timestamp() < next_candle_end:
        forming = True
        forming_price = float(candles[-1]['close']) if candles else last_close
    else:
        forming = False
        forming_price = None

    msg = f'last close ${last_close:.4f} ({last_time.strftime("%H:%M UTC")}), ${dist:.4f} under {level_desc} ({dist_pct:+.2f}%)'
    if forming:
        msg += f'. Next candle forming (${forming_price:.4f} so far, closes {datetime.fromtimestamp(next_candle_end, timezone.utc).strftime("%H:%M UTC")}); it does not count until it closes.'

    return {
        'symbol': symbol,
        'setup': setup,
        'status': 'waiting',
        'message': msg,
        'time': now.isoformat(),
        'last_close': last_close,
        'last_close_time': last_time.isoformat(),
        'level': target_level,
        'level_desc': level_desc,
        'distance': dist,
        'distance_pct': dist_pct,
        'session': session,
        'session_range': {'high': range_high, 'low': range_low},
        'forming': forming
    }


def watch_entry(symbol: str, session: str = None, interval: str = '5m',
                setup: str = 'session', level: float = None,
                min_volume_x: float = 1.0, session_minutes: int = 240,
                until: str = None, now: datetime = None,
                offline_file: str = None):
    """Watch for entry trigger, printing each candle."""

    if now is None:
        now = datetime.now(timezone.utc)

    if until:
        hh, mm = map(int, until.split(':'))
        until_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if until_dt <= now:
            until_dt += timedelta(days=1)
    else:
        # Default to session end
        session = session or get_current_session(now)
        _, session_end_utc = get_session_range_utc(session, now)
        until_dt = datetime.fromtimestamp(session_end_utc, timezone.utc)

    print(f"Watching {symbol} for {setup} entry until {until_dt.strftime('%H:%M UTC')}...")

    last_printed_candle = -1

    while datetime.now(timezone.utc) < until_dt:
        now = datetime.now(timezone.utc)
        result = check_entry(symbol, session, interval, setup, level,
                             min_volume_x, session_minutes, now, False, offline_file)

        status = result['status']
        if status == 'triggered':
            print(f"\nTRIGGERED {result['time']} at ${result['price']:.4f}: "
                  f"candle closed above {result['level_desc']}")
            save_entry(result)
            return 0
        elif status == 'expired':
            print(f"\nEXPIRED: {result['message']}")
            return 1
        elif status == 'waiting':
            # Print only on new closed candle
            last_candle_time = result.get('last_close_time')
            if last_candle_time != last_printed_candle:
                print(f"WAITING  {result['message']}")
                last_printed_candle = last_candle_time
        else:
            print(f"{status.upper()}: {result.get('message', '')}")
            if status in ('no_data', 'not_in_session', 'session_inactive'):
                time.sleep(60)
                continue

        # Sleep until next candle close
        if interval == '5m':
            sleep_to = ((int(now.timestamp()) // 300) + 1) * 300 + 10
        else:
            sleep_to = ((int(now.timestamp()) // 60) + 1) * 60 + 5
        sleep_sec = max(1, sleep_to - int(time.time()))
        time.sleep(min(sleep_sec, 60))

    print(f"\nEXPIRED: Watch until {until_dt.strftime('%H:%M UTC')} reached")
    return 1


def main():
    parser = argparse.ArgumentParser(description='Crypto Entry Timer')
    sub = parser.add_subparsers(dest='command', required=True)

    # check
    p_c = sub.add_parser('check', help='Check entry status')
    p_c.add_argument('symbol', help='Symbol (e.g., BTCUSD)')
    p_c.add_argument('--session', choices=['asian', 'european', 'us'])
    p_c.add_argument('--interval', choices=['1m', '5m'], default='5m')
    p_c.add_argument('--setup', choices=['session', 'level'], default='session')
    p_c.add_argument('--level', type=float, help='Price level for level setup')
    p_c.add_argument('--min-volume-x', type=float, default=1.0)
    p_c.add_argument('--session-minutes', type=int, default=240)
    p_c.add_argument('--write', action='store_true', help='Save to trader/entry.json')
    p_c.add_argument('--json', action='store_true')
    p_c.add_argument('--offline', help='Offline candle file')
    p_c.add_argument('--now', help='Pin clock (UTC ISO format)')

    # watch
    p_w = sub.add_parser('watch', help='Watch for entry trigger')
    p_w.add_argument('symbol', help='Symbol (e.g., BTCUSD)')
    p_w.add_argument('--session', choices=['asian', 'european', 'us'])
    p_w.add_argument('--interval', choices=['1m', '5m'], default='5m')
    p_w.add_argument('--setup', choices=['session', 'level'], default='session')
    p_w.add_argument('--level', type=float, help='Price level for level setup')
    p_w.add_argument('--min-volume-x', type=float, default=1.0)
    p_w.add_argument('--session-minutes', type=int, default=240)
    p_w.add_argument('--until', help='Stop watching at HH:MM UTC')
    p_w.add_argument('--offline', help='Offline candle file')
    p_w.add_argument('--now', help='Pin clock (UTC ISO format)')

    # watchlist
    p_wl = sub.add_parser('watchlist', help='Check all watchlist symbols')

    args = parser.parse_args()

    if args.now:
        now = datetime.fromisoformat(args.now.replace('Z', '+00:00'))
    else:
        now = datetime.now(timezone.utc)

    if args.command == 'check':
        result = check_entry(args.symbol, args.session, args.interval, args.setup,
                             args.level, args.min_volume_x, args.session_minutes,
                             now, args.write, args.offline)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            status = result['status']
            if status == 'triggered':
                print(f"{result['symbol']}  {datetime.fromisoformat(result['time']).strftime('%a %Y-%m-%d %H:%M UTC')}  "
                      f"{args.setup}-range breakout on {args.interval} candles (Delta, free, public)")
                sr = result['session_range']
                print(f"Session range: high ${sr['high']:.4f}, low ${sr['low']:.4f}")
                print(f"TRIGGERED {datetime.fromisoformat(result['time']).strftime('%H:%M UTC')} at ${result['price']:.4f}: "
                      f"candle closed above {result['level_desc']} ({((result['price']-result['level'])/result['level'])*100:+.2f}%).")
                print(f"This is the moment to get in, if you take the trade. Nothing was placed.")
                print(f"Next: set the stop and target BEFORE you buy: /crypto-exit")
            elif status == 'waiting':
                print(f"WAITING  {result['message']}")
            elif status == 'expired':
                print(f"EXPIRED: {result['message']}")
            else:
                print(f"{result['status'].upper()}: {result.get('message', '')}")

        if result['status'] in ('triggered', 'expired'):
            sys.exit(0 if result['status'] == 'triggered' else 1)

    elif args.command == 'watch':
        sys.exit(watch_entry(args.symbol, args.session, args.interval, args.setup,
                              args.level, args.min_volume_x, args.session_minutes,
                              args.until, now, args.offline))

    elif args.command == 'watchlist':
        watchlist = load_watchlist()
        for hit in watchlist.get('hits', []):
            sym = hit['symbol']
            print(f"\n--- {sym} ---")
            result = check_entry(sym, args.session, args.interval, args.setup,
                                 args.level, args.min_volume_x, args.session_minutes,
                                 now, False, args.offline)
            status = result['status']
            if status == 'triggered':
                print(f"  TRIGGERED {datetime.fromisoformat(result['time']).strftime('%H:%M UTC')} at ${result['price']:.4f}")
            elif status == 'waiting':
                print(f"  WAITING  {result['message'][:100]}...")
            else:
                print(f"  {status.upper()}: {result.get('message', '')}")


if __name__ == '__main__':
    main()