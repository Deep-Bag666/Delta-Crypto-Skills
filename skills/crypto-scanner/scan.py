#!/usr/bin/env python3
"""
Crypto Chart Scanner for Delta Exchange perpetual futures.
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
from delta_client import DeltaClient, load_config, get_perpetual_symbols, create_client_from_config


# Use the project root's trader directory (not skills/trader)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
DATA_DIR.mkdir(exist_ok=True)

UNIVERSE_FILE = DATA_DIR / 'crypto-universe.json'
WATCHLIST_FILE = DATA_DIR / 'watchlist.json'
CONFIG_FILE = DATA_DIR / 'config.json'


def load_universe() -> List[Dict]:
    """Load universe from file."""
    if UNIVERSE_FILE.exists():
        with open(UNIVERSE_FILE) as f:
            return json.load(f)
    return []


def save_universe(universe: List[Dict]):
    """Save universe to file."""
    with open(UNIVERSE_FILE, 'w') as f:
        json.dump(universe, f, indent=2)


def load_watchlist() -> Dict:
    """Load watchlist from file."""
    if WATCHLIST_FILE.exists():
        with open(WATCHLIST_FILE) as f:
            return json.load(f)
    return {}


def save_watchlist(watchlist: Dict):
    """Save watchlist to file."""
    with open(WATCHLIST_FILE, 'w') as f:
        json.dump(watchlist, f, indent=2)


def load_config_file() -> Dict:
    """Load config from trader/config.json."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def fetch_universe(client: DeltaClient, args) -> List[Dict]:
    """Fetch perpetual futures universe from Delta Exchange."""
    products = client.get_products()
    perps = [p for p in products if p.get('contract_type') == 'perpetual_futures']

    # Filter by quote currency if specified
    config = load_config()
    quote = config.get('quote_currency', 'USDT')
    perps = [p for p in perps if p.get('quoting_asset', {}).get('symbol') == quote]

    # Add 24h volume from tickers
    tickers = {t['symbol']: t for t in client.get_tickers()}
    for p in perps:
        t = tickers.get(p['symbol'], {})
        p['volume_24h'] = float(t.get('volume', 0))
        p['turnover_24h'] = float(t.get('turnover', 0))
        p['mark_price'] = float(t.get('mark_price', 0)) if t.get('mark_price') else 0
        p['index_price'] = float(t.get('index_price', 0)) if t.get('index_price') else 0

    # Sort by 24h turnover descending
    perps.sort(key=lambda x: x.get('turnover_24h', 0), reverse=True)
    return perps


def fetch_daily_candles(client: DeltaClient, symbols: List[str],
                        lookback_days: int = 60) -> Dict[str, List[Dict]]:
    """Fetch 1D candles for multiple symbols.
    Note: Delta Exchange requires end timestamp to be at day boundary (23:59:59 UTC)
    for daily candles to return data.
    """
    now = datetime.now(timezone.utc)
    # Align end to day boundary (23:59:59 UTC)
    end = int(now.replace(hour=23, minute=59, second=59).timestamp())
    start = end - (lookback_days * 86400)
    results = {}

    for sym in symbols:
        try:
            candles = client.get_candles(sym, '1d', start=start, end=end)
            if candles:
                results[sym] = candles
            time.sleep(0.1)  # Rate limit
        except Exception as e:
            print(f"Warning: failed to fetch daily candles for {sym}: {e}", file=sys.stderr)
    return results


def fetch_session_candles(client: DeltaClient, symbols: List[str],
                          session_start: int, session_end: int) -> Dict[str, List[Dict]]:
    """Fetch 5m candles for a session."""
    results = {}
    for sym in symbols:
        try:
            candles = client.get_candles(sym, '5m', start=session_start, end=session_end)
            if candles:
                results[sym] = candles
            time.sleep(0.1)
        except Exception as e:
            print(f"Warning: failed to fetch session candles for {sym}: {e}", file=sys.stderr)
    return results


def fetch_funding_rates(client: DeltaClient, symbols: List[str]) -> Dict[str, float]:
    """Fetch current funding rates for symbols."""
    results = {}
    for sym in symbols:
        try:
            history = client.get_funding_rate_history(sym, start=int(time.time()) - 86400)
            if history:
                # Get most recent funding rate
                latest = max(history, key=lambda x: x.get('timestamp', 0))
                results[sym] = float(latest.get('funding_rate', 0))
            time.sleep(0.05)
        except Exception as e:
            print(f"Warning: failed to fetch funding for {sym}: {e}", file=sys.stderr)
    return results


def fetch_basis(client: DeltaClient, symbols: List[str]) -> Dict[str, float]:
    """Fetch basis (futures - spot) / spot * 100 for symbols."""
    results = {}
    tickers = {t['symbol']: t for t in client.get_tickers()}
    for sym in symbols:
        t = tickers.get(sym, {})
        mark = t.get('mark_price')
        index = t.get('index_price')
        if mark and index and float(index) > 0:
            results[sym] = ((float(mark) - float(index)) / float(index)) * 100
    return results


def compute_daily_setups(candles: List[Dict], symbol: str,
                         funding_rate: float = 0, basis_pct: float = 0) -> List[Dict]:
    """Compute setups from daily candles."""
    if len(candles) < 25:
        return []

    closes = [float(c['close']) for c in candles]
    highs = [float(c['high']) for c in candles]
    lows = [float(c['low']) for c in candles]
    volumes = [float(c['volume']) for c in candles]

    setups = []
    last_close = closes[-1]
    last_high = highs[-1]
    last_low = lows[-1]

    # 20-day breakout
    if len(closes) >= 21:
        prev_20_high = max(highs[-21:-1])
        if last_close > prev_20_high:
            setups.append({
                'setup': 'breakout_20d',
                'detail': f'close {last_close:.4f} > 20d high {prev_20_high:.4f}'
            })

    # Bull flag: up >15% over 10d before last 5, last 5 in 7% range
    if len(closes) >= 16:
        ten_before = closes[-16:-6]
        last_five = closes[-6:-1]
        if ten_before and last_five:
            low_10 = min(ten_before)
            high_5 = max(last_five)
            low_5 = min(last_five)
            if low_10 > 0 and (high_5 - low_5) / low_5 < 0.07:
                pct_up = (last_five[-1] - low_10) / low_10
                if pct_up > 0.15:
                    setups.append({
                        'setup': 'bull_flag',
                        'detail': f'{pct_up:.1%} up, 5d range {(high_5-low_5)/low_5:.1%}'
                    })

    # Reclaim MA20
    if len(closes) >= 21:
        ma20_prev = sum(closes[-21:-1]) / 20
        ma20_last = sum(closes[-20:]) / 20
        if closes[-2] < ma20_prev and last_close > ma20_last:
            setups.append({
                'setup': 'reclaim_ma20',
                'detail': f'prev close {closes[-2]:.4f} < MA20 {ma20_prev:.4f}, last close {last_close:.4f} > MA20 {ma20_last:.4f}'
            })

    # RSI 14
    if len(closes) >= 15:
        gains = []
        losses = []
        for i in range(-14, 0):
            chg = closes[i] - closes[i-1]
            gains.append(max(chg, 0))
            losses.append(max(-chg, 0))
        avg_gain = sum(gains) / 14
        avg_loss = sum(losses) / 14
        if avg_loss > 0:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))
            if rsi < 30:
                setups.append({
                    'setup': 'oversold',
                    'detail': f'RSI14 {rsi:.1f}'
                })

    # Oversold bounce
    if len(closes) >= 16:
        # RSI yesterday
        gains_y = []
        losses_y = []
        for i in range(-15, -1):
            chg = closes[i] - closes[i-1]
            gains_y.append(max(chg, 0))
            losses_y.append(max(-chg, 0))
        avg_gain_y = sum(gains_y) / 14
        avg_loss_y = sum(losses_y) / 14
        if avg_loss_y > 0:
            rs_y = avg_gain_y / avg_loss_y
            rsi_y = 100 - (100 / (1 + rs_y))
            if rsi_y < 30 and last_close > closes[-2]:
                setups.append({
                    'setup': 'oversold_bounce',
                    'detail': f'yesterday RSI {rsi_y:.1f}, today up'
                })

    # Funding extremes
    if funding_rate > 0.0005:  # > 0.05%
        setups.append({
            'setup': 'funding_extreme_long',
            'detail': f'funding {funding_rate:.4%} (shorts pay longs)'
        })
    elif funding_rate < -0.0005:  # < -0.05%
        setups.append({
            'setup': 'funding_extreme_short',
            'detail': f'funding {funding_rate:.4%} (longs pay shorts)'
        })

    # Basis divergence
    if abs(basis_pct) > 2:
        setups.append({
            'setup': 'basis_divergence',
            'detail': f'basis {basis_pct:.2f}%'
        })

    for s in setups:
        s['symbol'] = symbol
    return setups


def compute_session_setups(candles: List[Dict], symbol: str,
                           session_minutes: int = 240) -> List[Dict]:
    """Compute session breakout setups from 5m candles."""
    if len(candles) < 10:
        return []

    # Session range = first session_minutes (default 240 = 48 5m candles)
    range_bars = session_minutes // 5
    range_candles = candles[:range_bars]
    post_range = candles[range_bars:]

    if not range_candles or not post_range:
        return []

    range_high = max(float(c['high']) for c in range_candles)
    range_low = min(float(c['low']) for c in range_candles)

    setups = []
    for c in post_range:
        close = float(c['close'])
        if close > range_high:
            setups.append({
                'symbol': symbol,
                'setup': 'session_breakout',
                'detail': f'close {close:.4f} > range high {range_high:.4f} ({((close-range_high)/range_high)*100:.2f}% over)',
                'time': c['time'],
                'range_high': range_high,
                'range_low': range_low,
                'breakout_price': close
            })
            break  # First breakout only

    return setups


def cmd_universe(args):
    """Fetch and save universe."""
    client = create_client_from_config()
    print("Fetching products from Delta Exchange...")
    universe = fetch_universe(client, args)
    save_universe(universe)
    print(f"Saved {len(universe)} perpetual futures to {UNIVERSE_FILE}")
    for p in universe[:10]:
        print(f"  {p['symbol']}: mark={p.get('mark_price', 0):.4f}, 24h vol=${p.get('turnover_24h', 0):,.0f}")
    if len(universe) > 10:
        print(f"  ... and {len(universe)-10} more")


def cmd_daily(args):
    """Pre-session daily scan."""
    config = load_config_file()
    universe = load_universe()

    if not universe:
        print("Universe empty. Run 'universe' first.", file=sys.stderr)
        sys.exit(1)

    # Filter symbols
    symbols = [u['symbol'] for u in universe]
    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(',')]
        symbols = [s for s in symbols if s in [u['symbol'] for u in universe]]
    if args.watchlist:
        with open(args.watchlist) as f:
            wl = json.load(f)
            symbols = [h['symbol'] for h in wl.get('hits', [])]

    # Apply filters
    min_price = args.min_price
    min_vol = args.min_volume_usd
    filtered = []
    for u in universe:
        if u['symbol'] not in symbols:
            continue
        if u.get('mark_price', 0) < min_price:
            continue
        if u.get('turnover_24h', 0) < min_vol:
            continue
        filtered.append(u)

    print(f"Scanning {len(filtered)} liquid symbols...")
    client = create_client_from_config()

    # Fetch daily candles
    daily_candles = fetch_daily_candles(client, [u['symbol'] for u in filtered])

    # Fetch funding rates
    funding_rates = fetch_funding_rates(client, [u['symbol'] for u in filtered])

    # Fetch basis
    basis = fetch_basis(client, [u['symbol'] for u in filtered])

    # Compute setups
    all_hits = []
    for u in filtered:
        sym = u['symbol']
        candles = daily_candles.get(sym, [])
        if not candles:
            continue
        setups = compute_daily_setups(candles, sym,
                                      funding_rates.get(sym, 0),
                                      basis.get(sym, 0))
        for s in setups:
            s['mark_price'] = u.get('mark_price', 0)
            s['volume_24h'] = u.get('turnover_24h', 0)
            all_hits.append(s)

    # Sort by 24h volume descending
    all_hits.sort(key=lambda x: x.get('volume_24h', 0), reverse=True)

    watchlist = {
        'mode': 'daily',
        'as_of': datetime.now(timezone.utc).isoformat(),
        'session': args.session,
        'universe': len(universe),
        'scanned': len(filtered),
        'failed': len(symbols) - len(filtered),
        'hits': all_hits[:args.max_confirm] if args.max_confirm else all_hits
    }

    if not args.no_write:
        save_watchlist(watchlist)
        print(f"Saved watchlist to {WATCHLIST_FILE}")

    print(f"Found {len(all_hits)} hits:")
    for h in watchlist['hits'][:args.show]:
        print(f"  {h['symbol']:12s} {h['setup']:25s} {h.get('detail', '')}")

    if not all_hits:
        sys.exit(1)


def cmd_session(args):
    """Intraday session breakout scan."""
    config = load_config_file()
    universe = load_universe()

    if not universe:
        print("Universe empty. Run 'universe' first.", file=sys.stderr)
        sys.exit(1)

    # Determine session times
    now = datetime.now(timezone.utc)
    if args.now:
        now = datetime.fromisoformat(args.now.replace('Z', '+00:00'))

    session_name = args.session or get_current_session(now)
    session_start_utc, session_end_utc = get_session_range_utc(session_name, now)

    if args.at:
        # Parse HH:MM as UTC time today
        hh, mm = map(int, args.at.split(':'))
        cutoff = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if cutoff > now:
            cutoff = cutoff - timedelta(days=1)
    else:
        cutoff = now

    # Ensure cutoff is within session
    if cutoff.timestamp() < session_start_utc:
        print(f"Cutoff {cutoff} is before session start", file=sys.stderr)
        sys.exit(1)
    if cutoff.timestamp() > session_end_utc:
        cutoff = datetime.fromtimestamp(session_end_utc, timezone.utc)

    # Symbols to scan
    symbols = [u['symbol'] for u in universe]
    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(',')]
    if args.watchlist:
        with open(args.watchlist) as f:
            wl = json.load(f)
            symbols = [h['symbol'] for h in wl.get('hits', [])]

    # Apply min price/volume filter
    min_price = args.min_price
    min_vol = args.min_volume_usd
    filtered = []
    for u in universe:
        if u['symbol'] not in symbols:
            continue
        if u.get('mark_price', 0) < min_price:
            continue
        if u.get('turnover_24h', 0) < min_vol:
            continue
        filtered.append(u)

    print(f"Scanning {len(filtered)} symbols for {session_name} session "
          f"({datetime.fromtimestamp(session_start_utc, timezone.utc).strftime('%H:%M')} - "
          f"{datetime.fromtimestamp(session_end_utc, timezone.utc).strftime('%H:%M')} UTC) "
          f"up to {cutoff.strftime('%H:%M')} UTC...")

    client = create_client_from_config()

    # Fetch session candles
    session_candles = fetch_session_candles(client, [u['symbol'] for u in filtered],
                                             session_start_utc, int(cutoff.timestamp()))

    # Compute session breakouts
    all_hits = []
    for u in filtered:
        sym = u['symbol']
        candles = session_candles.get(sym, [])
        if not candles:
            continue
        setups = compute_session_setups(candles, sym, args.session_minutes)
        for s in setups:
            s['mark_price'] = u.get('mark_price', 0)
            s['volume_24h'] = u.get('turnover_24h', 0)
            all_hits.append(s)

    # Sort by breakout time
    all_hits.sort(key=lambda x: x.get('time', 0))

    watchlist = {
        'mode': 'session',
        'as_of': datetime.now(timezone.utc).isoformat(),
        'session': session_name,
        'session_start': datetime.fromtimestamp(session_start_utc, timezone.utc).isoformat(),
        'session_end': datetime.fromtimestamp(session_end_utc, timezone.utc).isoformat(),
        'cutoff': cutoff.isoformat(),
        'universe': len(universe),
        'scanned': len(filtered),
        'failed': len(symbols) - len(filtered),
        'hits': all_hits[:args.max_confirm] if args.max_confirm else all_hits
    }

    if not args.no_write:
        save_watchlist(watchlist)
        print(f"Saved watchlist to {WATCHLIST_FILE}")

    print(f"Found {len(all_hits)} session breakouts:")
    for h in watchlist['hits'][:args.show]:
        bt = datetime.fromtimestamp(h['time'], timezone.utc).strftime('%H:%M UTC')
        print(f"  {bt}  {h['symbol']:12s} ${h['breakout_price']:>10.4f}  "
              f"range {h['range_low']:.4f} to {h['range_high']:.4f}  "
              f"{h['detail']}")

    if not all_hits:
        sys.exit(1)


def get_current_session(dt: datetime = None) -> str:
    """Get current trading session."""
    if dt is None:
        dt = datetime.now(timezone.utc)
    hour = dt.hour
    if 0 <= hour < 8:
        return 'asian'
    elif 8 <= hour < 16:
        return 'european'
    else:
        return 'us'


def get_session_range_utc(session: str, dt: datetime) -> tuple:
    """Get session start/end timestamps in UTC for a given date."""
    date = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    if session == 'asian':
        start = date.replace(hour=0)
        end = date.replace(hour=8)
    elif session == 'european':
        start = date.replace(hour=8)
        end = date.replace(hour=16)
    else:  # us
        start = date.replace(hour=16)
        end = date + timedelta(days=1)  # Next day at 00:00
        end = end.replace(hour=0)
    return int(start.timestamp()), int(end.timestamp())


def main():
    parser = argparse.ArgumentParser(description='Crypto Chart Scanner for Delta Exchange')
    sub = parser.add_subparsers(dest='command', required=True)

    # universe
    p_u = sub.add_parser('universe', help='Fetch perpetual futures universe')

    # daily
    p_d = sub.add_parser('daily', help='Pre-session daily scan')
    p_d.add_argument('--session', choices=['asian', 'european', 'us'], default='us')
    p_d.add_argument('--symbols', help='Comma-separated symbols')
    p_d.add_argument('--watchlist', help='Path to watchlist.json')
    p_d.add_argument('--min-price', type=float, default=10)
    p_d.add_argument('--min-volume-usd', type=float, default=1_000_000)
    p_d.add_argument('--max-confirm', type=int, default=100)
    p_d.add_argument('--show', type=int, default=20)
    p_d.add_argument('--no-write', action='store_true')
    p_d.add_argument('--now', help='Pin clock (UTC ISO format)')
    p_d.add_argument('--json', action='store_true')

    # session
    p_s = sub.add_parser('session', help='Intraday session breakout scan')
    p_s.add_argument('--session', choices=['asian', 'european', 'us'])
    p_s.add_argument('--symbols', help='Comma-separated symbols')
    p_s.add_argument('--watchlist', help='Path to watchlist.json')
    p_s.add_argument('--min-price', type=float, default=10)
    p_s.add_argument('--min-volume-usd', type=float, default=0)
    p_s.add_argument('--session-minutes', type=int, default=240)
    p_s.add_argument('--max-confirm', type=int, default=100)
    p_s.add_argument('--show', type=int, default=20)
    p_s.add_argument('--no-write', action='store_true')
    p_s.add_argument('--now', help='Pin clock (UTC ISO format)')
    p_s.add_argument('--at', help='Cutoff time HH:MM UTC')
    p_s.add_argument('--json', action='store_true')

    args = parser.parse_args()

    if args.command == 'universe':
        cmd_universe(args)
    elif args.command == 'daily':
        if args.now:
            os.environ['SCANNER_NOW'] = args.now
        cmd_daily(args)
    elif args.command == 'session':
        if args.now:
            os.environ['SCANNER_NOW'] = args.now
        cmd_session(args)


if __name__ == '__main__':
    main()