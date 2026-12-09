#!/usr/bin/env python3
"""
Crypto News Monitor for Delta Exchange perpetual futures.
"""

import os
import sys
import json
import argparse
import time
import hashlib
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path
from urllib import request, error

# Optional dependency - RSS feed parsing
try:
    import feedparser
    HAS_FEEDPARSER = True
except ImportError:
    HAS_FEEDPARSER = False
    feedparser = None

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
STATE_DIR = DATA_DIR / 'state'
STATE_DIR.mkdir(exist_ok=True)

STATE_FILE = STATE_DIR / 'crypto-news.json'
WATCHLIST_FILE = DATA_DIR / 'watchlist.json'
PLAN_FILE = DATA_DIR / 'plan.json'
PORTFOLIO_FILE = DATA_DIR / 'portfolio.json'
CONFIG_FILE = DATA_DIR / 'config.json'


def load_state() -> Dict:
    """Load news state."""
    if STATE_FILE.exists():
        with open(STATE_FILE) as f:
            return json.load(f)
    return {'seen': {}, 'last_check': 0}


def save_state(state: Dict):
    """Save news state."""
    # Keep only last 7 days
    cutoff = time.time() - 7 * 86400
    state['seen'] = {k: v for k, v in state['seen'].items() if v.get('time', 0) > cutoff}
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)


def load_watchlist() -> Dict:
    """Load watchlist."""
    if WATCHLIST_FILE.exists():
        with open(WATCHLIST_FILE) as f:
            return json.load(f)
    return {}


def load_plan() -> Optional[Dict]:
    """Load trade plan."""
    if PLAN_FILE.exists():
        with open(PLAN_FILE) as f:
            return json.load(f)
    return None


def load_portfolio() -> Dict:
    """Load portfolio."""
    if PORTFOLIO_FILE.exists():
        with open(PORTFOLIO_FILE) as f:
            return json.load(f)
    return {}


def load_config_file() -> Dict:
    """Load config."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def fetch_rss(url: str, source: str) -> List[Dict]:
    """Fetch and parse RSS feed."""
    if not HAS_FEEDPARSER:
        print(f"Warning: feedparser not installed, skipping {source}. Install with: pip install feedparser", file=sys.stderr)
        return []

    items = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:50]:  # Limit per feed
            # Create unique ID
            uid = hashlib.md5(f"{source}:{entry.get('link', '')}".encode()).hexdigest()[:16]
            published = entry.get('published_parsed') or entry.get('updated_parsed')
            if published:
                pub_time = int(time.mktime(published))
            else:
                pub_time = int(time.time())
            items.append({
                'id': uid,
                'source': source,
                'title': entry.get('title', ''),
                'link': entry.get('link', ''),
                'summary': entry.get('summary', '')[:500],
                'time': pub_time,
                'tags': []
            })
    except Exception as e:
        print(f"Warning: failed to fetch {source}: {e}", file=sys.stderr)
    return items


def tag_item(title: str, summary: str) -> List[str]:
    """Tag news item based on content."""
    text = (title + ' ' + summary).lower()
    tags = []

    tag_keywords = {
        'funding': ['funding', 'funding rate'],
        'liquidation': ['liquidat', 'liq '],
        'whale': ['whale', 'large transfer', 'large deposit', 'large withdrawal'],
        'regulatory': ['sec ', 'cftc', 'regulation', 'regulatory', 'enforcement', 'lawsuit'],
        'macro': ['fed ', 'interest rate', 'inflation', 'cpi', 'ppi', 'fomc', 'macro'],
        'protocol': ['upgrade', 'fork', 'hard fork', 'mainnet', 'testnet', 'release'],
        'exchange': ['binance', 'coinbase', 'kraken', 'bybit', 'okx', 'exchange', 'listing', 'delist'],
        'upgrade': ['upgrade', 'eip-', 'bip-', 'proposal'],
        'governance': ['governance', 'vote', 'proposal', 'dao'],
        'hack': ['hack', 'exploit', 'vulnerab', 'drain', 'stolen'],
        'unlock': ['unlock', 'vesting', 'cliff', 'token unlock'],
        'etf': ['etf', 'etp', 'spot bitcoin', 'spot eth'],
        'stablecoin': ['usdt', 'usdc', 'dai', 'stablecoin', 'depeg'],
    }

    for tag, keywords in tag_keywords.items():
        if any(k in text for k in keywords):
            tags.append(tag)

    return tags


def extract_symbols(text: str, known_symbols: List[str]) -> List[str]:
    """Extract mentioned symbols from text."""
    found = []
    text_upper = text.upper()
    for sym in known_symbols:
        base = sym.replace('USD', '').replace('USDT', '')
        if base in text_upper or sym in text_upper:
            found.append(sym)
    return found


def fetch_crypto_headlines(hours: int = 24) -> List[Dict]:
    """Fetch headlines from crypto news RSS feeds."""
    feeds = {
        'CoinDesk': 'https://www.coindesk.com/arc/outboundfeeds/rss/',
        'TheBlock': 'https://www.theblock.co/rss.xml',
        'Decrypt': 'https://decrypt.co/feed',
    }

    cutoff = time.time() - hours * 3600
    all_items = []

    for source, url in feeds.items():
        items = fetch_rss(url, source)
        for item in items:
            if item['time'] >= cutoff:
                item['tags'] = tag_item(item['title'], item['summary'])
                all_items.append(item)
        time.sleep(0.5)

    return all_items


def fetch_onchain_alerts(symbols: List[str], hours: int = 24,
                         api_key: str = "") -> List[Dict]:
    """Fetch on-chain alerts (whale movements, etc.)."""
    items = []
    if not api_key:
        return items

    cutoff = time.time() - hours * 3600
    # Whale Alert API example
    try:
        url = f"https://api.whale-alert.io/v1/transactions?api_key={api_key}&min_value=1000000"
        with request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            for tx in data.get('transactions', []):
                ts = tx.get('timestamp', 0)
                if ts < cutoff:
                    continue
                # Check if involves our symbols
                symbol = tx.get('symbol', '').upper()
                matched = [s for s in symbols if symbol in s or s.replace('USD', '').replace('USDT', '') == symbol]
                if not matched:
                    continue

                uid = hashlib.md5(f"whale:{tx.get('hash', '')}".encode()).hexdigest()[:16]
                amount = tx.get('amount', 0)
                amount_usd = tx.get('amount_usd', 0)
                from_owner = tx.get('from', {}).get('owner', 'unknown')
                to_owner = tx.get('to', {}).get('owner', 'unknown')

                items.append({
                    'id': uid,
                    'source': 'WhaleAlert',
                    'title': f"{amount:,.0f} {symbol} (${amount_usd:,.0f}) moved from {from_owner} to {to_owner}",
                    'link': f"https://whale-alert.io/transaction/{tx.get('hash', '')}",
                    'summary': '',
                    'time': ts,
                    'tags': ['whale'],
                    'symbols': matched,
                    'important': amount_usd > 10_000_000
                })
    except Exception as e:
        print(f"Warning: failed to fetch whale alerts: {e}", file=sys.stderr)

    return items


def fetch_funding_alerts(client: DeltaClient, symbols: List[str],
                         hours: int = 24) -> List[Dict]:
    """Fetch funding rate alerts."""
    items = []
    cutoff = time.time() - hours * 3600

    for sym in symbols:
        try:
            history = client.get_funding_rate_history(sym, start=int(cutoff))
            for fr in history:
                ts = fr.get('timestamp', 0)
                if ts < cutoff:
                    continue
                rate = float(fr.get('funding_rate', 0))
                if abs(rate) > 0.0005:  # > 0.05%
                    uid = hashlib.md5(f"funding:{sym}:{ts}".encode()).hexdigest()[:16]
                    direction = "longs pay shorts" if rate > 0 else "shorts pay longs"
                    items.append({
                        'id': uid,
                        'source': 'DeltaExchange',
                        'title': f"{sym} funding {rate:.4%} ({direction})",
                        'link': f"https://www.delta.exchange/app/trade/{sym}",
                        'summary': f"8h funding rate: {rate:.4%}. Annualized: {rate*365*3:.2%}",
                        'time': ts,
                        'tags': ['funding'],
                        'symbols': [sym],
                        'important': abs(rate) > 0.001  # > 0.1%
                    })
        except Exception as e:
            print(f"Warning: failed to fetch funding for {sym}: {e}", file=sys.stderr)

    return items


def fetch_price_moves(client: DeltaClient, symbols: List[str],
                      session_open_prices: Dict[str, float],
                      move_pct: float = 3.0) -> List[Dict]:
    """Check for significant price moves from session open."""
    items = []
    tickers = {t['symbol']: t for t in client.get_tickers()}

    for sym in symbols:
        t = tickers.get(sym, {})
        mark = t.get('mark_price')
        if not mark:
            continue
        mark = float(mark)
        open_price = session_open_prices.get(sym)
        if not open_price:
            continue

        pct = ((mark - open_price) / open_price) * 100
        if abs(pct) >= move_pct:
            uid = hashlib.md5(f"move:{sym}:{int(time.time()/300)}".encode()).hexdigest()[:16]
            direction = "up" if pct > 0 else "down"
            items.append({
                'id': uid,
                'source': 'DeltaExchange',
                'title': f"{sym} {direction} {abs(pct):.1f}% from session open",
                'link': f"https://www.delta.exchange/app/trade/{sym}",
                'summary': f"Mark: {mark:.4f}, Session open: {open_price:.4f}, Change: {pct:+.2f}%",
                'time': int(time.time()),
                'tags': ['moving'],
                'symbols': [sym],
                'important': abs(pct) >= 10
            })

    return items


def get_session_open_prices(client: DeltaClient, symbols: List[str],
                            session: str = None) -> Dict[str, float]:
    """Get session open prices (first candle of session)."""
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
    end_ts = start_ts + 300  # First 5m candle

    prices = {}
    for sym in symbols:
        try:
            candles = client.get_candles(sym, '5m', start=start_ts, end=end_ts)
            if candles:
                prices[sym] = float(candles[0]['open'])
        except Exception:
            pass
    return prices


def filter_new_items(items: List[Dict], state: Dict, all_flag: bool = False) -> List[Dict]:
    """Filter items not seen before."""
    new_items = []
    for item in items:
        uid = item['id']
        if uid in state['seen'] and not all_flag:
            continue
        item['is_new'] = True
        state['seen'][uid] = {'time': item['time'], 'title': item['title'][:100]}
        new_items.append(item)
    return new_items


def format_brief(items: List[Dict], symbols: List[str]) -> str:
    """Format news brief for user."""
    if not items:
        return "No new items."

    # Group by symbol
    by_symbol = {sym: [] for sym in symbols}
    other = []

    for item in items:
        item_symbols = item.get('symbols', [])
        matched = False
        for sym in item_symbols:
            if sym in by_symbol:
                by_symbol[sym].append(item)
                matched = True
                break
        if not matched:
            other.append(item)

    lines = []
    for sym in symbols:
        sym_items = by_symbol[sym]
        if sym_items:
            lines.append(f"\n{sym}:")
            for item in sym_items[:3]:  # Top 3 per symbol
                imp = " !" if item.get('important') else ""
                tags = " [" + ", ".join(item.get('tags', [])) + "]"
                time_str = datetime.fromtimestamp(item['time'], timezone.utc).strftime('%H:%M UTC')
                lines.append(f"  {time_str}{imp}{tags} {item['title']}")
                if item.get('link'):
                    lines.append(f"    {item['link']}")
        else:
            lines.append(f"\n{sym}: (no news)")

    if other:
        lines.append("\nOther:")
        for item in other[:5]:
            imp = " !" if item.get('important') else ""
            tags = " [" + ", ".join(item.get('tags', [])) + "]"
            time_str = datetime.fromtimestamp(item['time'], timezone.utc).strftime('%H:%M UTC')
            syms = ", ".join(item.get('symbols', ['general']))
            lines.append(f"  {time_str}{imp}{tags} [{syms}] {item['title']}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description='Crypto News Monitor')
    parser.add_argument('--symbols', help='Comma-separated symbols')
    parser.add_argument('--hours', type=int, default=12, help='Hours back to check')
    parser.add_argument('--no-onchain', action='store_true', help='Skip on-chain alerts')
    parser.add_argument('--no-headlines', action='store_true', help='Skip RSS headlines')
    parser.add_argument('--no-funding', action='store_true', help='Skip funding alerts')
    parser.add_argument('--no-moves', action='store_true', help='Skip price move alerts')
    parser.add_argument('--move-pct', type=float, default=3.0, help='Move %% threshold')
    parser.add_argument('--all', action='store_true', help='Show already-seen items')
    parser.add_argument('--json', action='store_true', help='JSON output')
    parser.add_argument('--dry-run', action='store_true', help='Do not update state')
    args = parser.parse_args()

    config = load_config_file()
    state = load_state()
    watchlist = load_watchlist()
    plan = load_plan()
    portfolio = load_portfolio()

    # Determine symbols
    symbols = []
    if args.symbols:
        symbols = [s.strip().upper() for s in args.symbols.split(',')]
    else:
        # From watchlist
        for h in watchlist.get('hits', []):
            symbols.append(h['symbol'])
        # From plan
        if plan:
            symbols.append(plan.get('symbol', ''))
        # From portfolio
        for pos in portfolio.get('positions', []):
            symbols.append(pos.get('symbol', ''))
    symbols = list(dict.fromkeys([s for s in symbols if s]))  # Unique, non-empty

    if not symbols:
        print("No symbols to check. Provide --symbols or run crypto-scanner first.", file=sys.stderr)
        sys.exit(1)

    print(f"Checking news for {len(symbols)} symbols: {', '.join(symbols)}")

    client = create_client_from_config()
    all_items = []

    # Fetch headlines
    if not args.no_headlines:
        headlines = fetch_crypto_headlines(args.hours)
        # Tag with symbols
        for item in headlines:
            item['symbols'] = extract_symbols(item['title'] + ' ' + item['summary'], symbols)
        all_items.extend(headlines)

    # Fetch on-chain alerts
    if not args.no_onchain:
        whale_key = config.get('whale_alert_api_key', '')
        onchain = fetch_onchain_alerts(symbols, args.hours, whale_key)
        all_items.extend(onchain)

    # Fetch funding alerts
    if not args.no_funding:
        funding = fetch_funding_alerts(client, symbols, args.hours)
        all_items.extend(funding)

    # Fetch price moves
    if not args.no_moves:
        session_open = get_session_open_prices(client, symbols)
        moves = fetch_price_moves(client, symbols, session_open, args.move_pct)
        all_items.extend(moves)

    # Filter new
    new_items = filter_new_items(all_items, state, args.all)

    # Sort by time descending
    new_items.sort(key=lambda x: x['time'], reverse=True)

    if args.json:
        print(json.dumps(new_items, indent=2))
    else:
        brief = format_brief(new_items, symbols)
        print(brief)

    if not args.dry_run:
        state['last_check'] = int(time.time())
        save_state(state)

    if not new_items and not args.all:
        sys.exit(1)


if __name__ == '__main__':
    main()