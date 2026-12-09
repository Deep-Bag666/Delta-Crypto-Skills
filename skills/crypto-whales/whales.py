#!/usr/bin/env python3
"""
Crypto Whale Tracker - tracks large on-chain movements and perp position changes.
"""

import os
import sys
import json
import argparse
import time
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path
from urllib import request, error

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
STATE_DIR = DATA_DIR / 'state'
STATE_DIR.mkdir(exist_ok=True)

WHALE_STATE_FILE = STATE_DIR / 'whales.json'
WHALE_ADDRESSES_FILE = DATA_DIR / 'whale-addresses.json'
CONFIG_FILE = DATA_DIR / 'config.json'
PORTFOLIO_FILE = DATA_DIR / 'portfolio.json'


def load_whale_state() -> Dict:
    if WHALE_STATE_FILE.exists():
        with open(WHALE_STATE_FILE) as f:
            return json.load(f)
    return {'seen': {}}


def save_whale_state(state: Dict):
    # Keep last 30 days
    cutoff = time.time() - 30 * 86400
    state['seen'] = {k: v for k, v in state['seen'].items() if v.get('time', 0) > cutoff}
    with open(WHALE_STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)


def load_whale_addresses() -> Dict:
    """Load known whale addresses with labels."""
    if WHALE_ADDRESSES_FILE.exists():
        with open(WHALE_ADDRESSES_FILE) as f:
            return json.load(f)
    return {}


def save_whale_addresses(addresses: Dict):
    with open(WHALE_ADDRESSES_FILE, 'w') as f:
        json.dump(addresses, f, indent=2)


def load_config_file() -> Dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def load_portfolio() -> Dict:
    if PORTFOLIO_FILE.exists():
        with open(PORTFOLIO_FILE) as f:
            return json.load(f)
    return {}


def fetch_json(url: str, headers: Dict = None, timeout: int = 30) -> Optional[Dict]:
    """Fetch JSON from URL."""
    req_headers = {'User-Agent': 'crypto-trader-skill/1.0'}
    if headers:
        req_headers.update(headers)

    req = request.Request(url, headers=req_headers)
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except error.HTTPError as e:
        print(f"HTTP {e.code} for {url}: {e.read().decode()}", file=sys.stderr)
    except Exception as e:
        print(f"Error fetching {url}: {e}", file=sys.stderr)
    return None


def get_whale_label(address: str, addresses: Dict) -> str:
    """Get label for an address."""
    addr_lower = address.lower()
    for label, addrs in addresses.items():
        if isinstance(addrs, list):
            if addr_lower in [a.lower() for a in addrs]:
                return label
        elif isinstance(addrs, str):
            if addr_lower == addrs.lower():
                return label
    return "Unknown Whale"


def fetch_erc20_transfers(symbol: str, hours: int, min_usd: float,
                          api_key: str) -> List[Dict]:
    """Fetch large ERC-20 transfers from Etherscan."""
    # This is a simplified implementation
    # Real implementation would use Etherscan API with token contract address
    items = []

    # Token contract addresses (simplified)
    contracts = {
        'SOLUSD': 'So11111111111111111111111111111111111111112',  # Not ERC-20, Solana native
        'BTCUSD': '0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599',  # WBTC
        'ETHUSD': '0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2',  # WETH
        'USDT': '0xdAC17F958D2ee523a2206206994597C13D831ec7',
        'USDC': '0xA0b86a33E6441b8c4C8C0e4b8b8b8b8b8b8b8b8b8',
    }

    contract = contracts.get(symbol.upper())
    if not contract:
        return items

    if not api_key:
        return items

    cutoff = int(time.time()) - hours * 3600

    # Etherscan API for token transfers
    url = (f"https://api.etherscan.io/api?module=account&action=tokentx"
           f"&contractaddress={contract}&startblock=0&endblock=99999999"
           f"&sort=desc&apikey={api_key}")

    data = fetch_json(url)
    if not data or data.get('status') != '1':
        return items

    addresses = load_whale_addresses()
    config = load_config_file()
    price = config.get('prices', {}).get(symbol.upper(), 0)

    for tx in data.get('result', [])[:100]:  # Limit
        ts = int(tx.get('timeStamp', 0))
        if ts < cutoff:
            break

        value = int(tx.get('value', 0))
        decimals = int(tx.get('tokenDecimal', 18))
        amount = value / (10 ** decimals)
        usd_value = amount * price

        if usd_value < min_usd:
            continue

        from_addr = tx.get('from', '').lower()
        to_addr = tx.get('to', '').lower()
        from_label = get_whale_label(from_addr, addresses)
        to_label = get_whale_label(to_addr, addresses)

        # Determine direction
        exchange_labels = ['binance', 'coinbase', 'kraken', 'bybit', 'okx', 'huobi', 'kucoin', 'gate']
        from_exchange = any(e in from_label.lower() for e in exchange_labels)
        to_exchange = any(e in to_label.lower() for e in exchange_labels)

        if from_exchange and not to_exchange:
            direction = "withdrawal"
        elif to_exchange and not from_exchange:
            direction = "deposit"
        else:
            direction = "transfer"

        tx_hash = tx.get('hash', '')
        uid = hashlib.md5(f"whale:{tx_hash}".encode()).hexdigest()[:16]

        items.append({
            'id': uid,
            'type': 'erc20_transfer',
            'symbol': symbol.upper(),
            'protocol': 'Ethereum',
            'from_label': from_label,
            'to_label': to_label,
            'from_addr': from_addr,
            'to_addr': to_addr,
            'amount': amount,
            'usd_value': usd_value,
            'direction': direction,
            'time': ts,
            'tx_hash': tx_hash,
            'link': f"https://etherscan.io/tx/{tx_hash}",
            'important': usd_value > 10_000_000
        })

    return items


def fetch_delta_oi_changes(symbol: str, hours: int) -> List[Dict]:
    """Fetch open interest changes from Delta Exchange."""
    items = []
    client = create_client_from_config()

    try:
        # Get current OI
        oi_data = client.get_open_interest(symbol)
        current_oi = float(oi_data.get('open_interest', 0))

        # We'd need historical OI - for now just report current
        items.append({
            'id': hashlib.md5(f"oi:{symbol}:{int(time.time())}".encode()).hexdigest()[:16],
            'type': 'oi_snapshot',
            'symbol': symbol,
            'protocol': 'Delta Exchange',
            'open_interest': current_oi,
            'time': int(time.time()),
            'link': f"https://www.delta.exchange/app/trade/{symbol}",
        })
    except Exception as e:
        print(f"Warning: failed to fetch OI for {symbol}: {e}", file=sys.stderr)

    return items


def fetch_solana_transfers(symbol: str, hours: int, min_usd: float) -> List[Dict]:
    """Fetch large SOL transfers from Solscan (if symbol is SOLUSD)."""
    items = []

    if symbol.upper() != 'SOLUSD':
        return items

    # Solscan public API (rate limited)
    cutoff = int(time.time()) - hours * 3600

    # Known whale addresses for Solana
    addresses = load_whale_addresses()
    solana_addresses = addresses.get('solana', {})

    # This would need Solscan API - placeholder
    print("Solana whale tracking requires Solscan API key (not implemented)", file=sys.stderr)

    return items


def check_whales(symbols: List[str], hours: int, min_usd: float, all_flag: bool) -> List[Dict]:
    """Check for whale movements."""
    config = load_config_file()
    state = load_whale_state()

    etherscan_key = config.get('etherscan_api_key', '')
    solscan_key = config.get('solscan_api_key', '')

    all_items = []

    for symbol in symbols:
        # ERC-20 transfers (Ethereum)
        if symbol.upper() in ['BTCUSD', 'ETHUSD', 'USDT', 'USDC']:
            items = fetch_erc20_transfers(symbol, hours, min_usd, etherscan_key)
            all_items.extend(items)

        # Solana transfers
        if symbol.upper() == 'SOLUSD':
            items = fetch_solana_transfers(symbol, hours, min_usd)
            all_items.extend(items)

        # Delta Exchange OI
        items = fetch_delta_oi_changes(symbol, hours)
        all_items.extend(items)

    # Filter new
    new_items = []
    for item in all_items:
        uid = item['id']
        if uid in state['seen'] and not all_flag:
            continue
        item['is_new'] = True
        state['seen'][uid] = {'time': item['time'], 'symbol': item['symbol']}
        new_items.append(item)

    # Sort by time descending
    new_items.sort(key=lambda x: x['time'], reverse=True)

    if not all_flag:
        save_whale_state(state)

    return new_items


def format_whale_alert(item: Dict) -> str:
    """Format a whale alert for display."""
    lines = []
    ts = datetime.fromtimestamp(item['time'], timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    if item['type'] == 'erc20_transfer':
        lines.append(f"NEW Whale Movement: {item['symbol']}")
        lines.append(f"  - {item['from_label']} -> {item['to_label']}")
        lines.append(f"  - {item['amount']:,.4f} ${item['usd_value']:,.0f} {item['direction']}")
        lines.append(f"  - {ts}")
        lines.append(f"  - Tx: {item['tx_hash'][:10]}... ({item['link']})")

    elif item['type'] == 'oi_snapshot':
        oi = item['open_interest']
        lines.append(f"Open Interest: {item['symbol']}")
        lines.append(f"  - OI: ${oi:,.0f}")
        lines.append(f"  - {ts}")

    return '\n'.join(lines)


def cmd_check(args):
    """Check for whale movements."""
    symbols = [s.strip().upper() for s in args.symbols.split(',')] if args.symbols else ['BTCUSD', 'ETHUSD', 'SOLUSD']
    if args.all:
        symbols = ['BTCUSD', 'ETHUSD', 'SOLUSD', 'BNBUSD', 'ADAUSD', 'XRPUSD', 'AVAXUSD', 'DOTUSD', 'MATICUSD', 'LINKUSD']

    print(f"Checking whale movements for {', '.join(symbols)} (last {args.hours}h, min ${args.min_usd:,.0f})...")

    items = check_whales(symbols, args.hours, args.min_usd, args.all)

    if args.json:
        print(json.dumps(items, indent=2))
    else:
        if not items:
            print("No new movements.")
            sys.exit(1)
        for item in items:
            print(format_whale_alert(item))
            print()


def cmd_watch(args):
    """Watch for new whale movements continuously."""
    symbols = [s.strip().upper() for s in args.symbols.split(',')] if args.symbols else ['BTCUSD', 'ETHUSD', 'SOLUSD']

    print(f"Watching {', '.join(symbols)} for movements >= ${args.min_usd:,.0f}...")
    print("Press Ctrl+C to stop.")

    try:
        while True:
            items = check_whales(symbols, 1, args.min_usd, False)  # Last 1 hour
            for item in items:
                print(f"\n{datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}")
                print(format_whale_alert(item))
            time.sleep(args.interval * 60)
    except KeyboardInterrupt:
        print("\nStopped.")


def cmd_fetch(args):
    """Fetch transaction details."""
    # Placeholder for fetching full tx details
    print(f"Fetching transaction {args.tx_hash}... (not implemented)")


def cmd_oi(args):
    """Show open interest changes."""
    client = create_client_from_config()

    print(f"Fetching open interest for {args.symbol}...")
    try:
        oi_data = client.get_open_interest(args.symbol)
        print(f"Current OI: {oi_data}")
    except Exception as e:
        print(f"Error: {e}")


def main():
    parser = argparse.ArgumentParser(description='Crypto Whale Tracker')
    sub = parser.add_subparsers(dest='command', required=True)

    # check
    p_c = sub.add_parser('check', help='Check for whale movements')
    p_c.add_argument('--symbols', help='Comma-separated symbols')
    p_c.add_argument('--all', action='store_true', help='Check all major symbols')
    p_c.add_argument('--hours', type=int, default=24, help='Hours back')
    p_c.add_argument('--min-usd', type=float, default=100000, help='Minimum USD value')
    p_c.add_argument('--json', action='store_true', help='JSON output')

    # watch
    p_w = sub.add_parser('watch', help='Watch continuously')
    p_w.add_argument('--symbols', help='Comma-separated symbols')
    p_w.add_argument('--min-usd', type=float, default=500000, help='Minimum USD value')
    p_w.add_argument('--interval', type=int, default=15, help='Check interval (minutes)')

    # fetch
    p_f = sub.add_parser('fetch', help='Fetch transaction details')
    p_f.add_argument('tx_hash', help='Transaction hash')

    # oi
    p_o = sub.add_parser('oi', help='Open interest snapshot')
    p_o.add_argument('--symbol', required=True, help='Symbol')

    args = parser.parse_args()

    if args.command == 'check':
        cmd_check(args)
    elif args.command == 'watch':
        cmd_watch(args)
    elif args.command == 'fetch':
        cmd_fetch(args)
    elif args.command == 'oi':
        cmd_oi(args)


if __name__ == '__main__':
    main()