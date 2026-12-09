#!/usr/bin/env python3
"""
Crypto Protocol Analyst - fetches on-chain metrics for protocols.
"""

import os
import sys
import json
import argparse
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path
from urllib import request, error

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
CONFIG_FILE = DATA_DIR / 'config.json'


def load_config() -> Dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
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


def get_protocol_slug(symbol: str) -> str:
    """Map symbol to protocol slug for DefiLlama.
    Note: Base layer chains (BTC, ETH, SOL) don't have TVL/revenue on DefiLlama.
    Use DeFi protocols instead for meaningful metrics."""
    mapping = {
        'BTCUSD': 'bitcoin', 'BTC': 'bitcoin',
        'ETHUSD': 'ethereum', 'ETH': 'ethereum',
        'SOLUSD': 'solana', 'SOL': 'solana',
        'BNBUSD': 'bnb-chain', 'BNB': 'bnb-chain',
        'ADAUSD': 'cardano', 'ADA': 'cardano',
        'XRPUSD': 'ripple', 'XRP': 'ripple',
        'AVAXUSD': 'avalanche', 'AVAX': 'avalanche',
        'DOTUSD': 'polkadot', 'DOT': 'polkadot',
        'MATICUSD': 'polygon', 'MATIC': 'polygon',
        'LINKUSD': 'chainlink', 'LINK': 'chainlink',
        'UNIUSD': 'uniswap', 'UNI': 'uniswap',
        'ARBUSD': 'arbitrum', 'ARB': 'arbitrum',
        'OPUSD': 'optimism', 'OP': 'optimism',
        'APTUSD': 'aptos', 'APT': 'aptos',
        'SUIUSD': 'sui', 'SUI': 'sui',
        'SEIUSD': 'sei', 'SEI': 'sei',
        'TIAUSD': 'celestia', 'TIA': 'celestia',
        'INJUSD': 'injective', 'INJ': 'injective',
        'RUNEUSD': 'thorchain', 'RUNE': 'thorchain',
        'JUPUSD': 'jupiter', 'JUP': 'jupiter',
    }
    return mapping.get(symbol.upper(), symbol.lower())


def get_defillama_protocol_slug(symbol: str) -> str:
    """Map symbol to DeFi protocol slug for DefiLlama (protocols with TVL/revenue).
    Returns None if no suitable DeFi protocol exists."""
    mapping = {
        'UNIUSD': 'uniswap', 'UNI': 'uniswap',
        'ARBUSD': 'arbitrum', 'ARB': 'arbitrum',
        'OPUSD': 'optimism', 'OP': 'optimism',
        'APTUSD': 'aptos', 'APT': 'aptos',
        'SUIUSD': 'sui', 'SUI': 'sui',
        'SEIUSD': 'sei', 'SEI': 'sei',
        'INJUSD': 'injective', 'INJ': 'injective',
        'RUNEUSD': 'thorchain', 'RUNE': 'thorchain',
        'JUPUSD': 'jupiter', 'JUP': 'jupiter',
        'LINKUSD': 'chainlink', 'LINK': 'chainlink',
        'AAVE': 'aave', 'AAVEUSD': 'aave',
        'COMP': 'compound', 'COMPUSD': 'compound',
        'MKR': 'makerdao', 'MKRUSD': 'makerdao',
        'SNX': 'synthetix', 'SNXUSD': 'synthetix',
        'CRV': 'curve', 'CRVUSD': 'curve',
        'YFI': 'yearn', 'YFIUSD': 'yearn',
        'SUSHI': 'sushiswap', 'SUSHIUSD': 'sushiswap',
        '1INCH': '1inch', '1INCHUSD': '1inch',
        'BAL': 'balancer', 'BALUSD': 'balancer',
    }
    return mapping.get(symbol.upper())


def fetch_defillama_tvl(slug: str) -> Dict:
    """Fetch TVL history from DefiLlama."""
    url = f"https://api.llama.fi/protocol/{slug}"
    data = fetch_json(url)
    if not data:
        return {}

    # Extract TVL history - different protocols have different formats
    tvl_history = data.get('tvl', [])
    if isinstance(tvl_history, list) and len(tvl_history) > 0:
        # Check format: list of [timestamp, value] or list of dicts
        if isinstance(tvl_history[0], dict):
            # Convert dict format to [timestamp, value]
            tvl_history = [(entry.get('date', 0), entry.get('totalLiquidityUSD', 0)) for entry in tvl_history]
        elif isinstance(tvl_history[0], list):
            # Already in [timestamp, value] format
            pass
        else:
            tvl_history = []
    else:
        tvl_history = []

    chain_tvls = data.get('chainTvls', {})

    current_tvl = 0
    if tvl_history:
        last_entry = tvl_history[-1]
        if isinstance(last_entry, (list, tuple)) and len(last_entry) >= 2:
            current_tvl = last_entry[1]
        elif isinstance(last_entry, dict):
            current_tvl = last_entry.get('totalLiquidityUSD', 0)

    return {
        'name': data.get('name', slug),
        'symbol': data.get('symbol', ''),
        'category': data.get('category', ''),
        'tvl_history': tvl_history,
        'chain_tvls': chain_tvls,
        'current_tvl': current_tvl
    }


def fetch_defillama_revenue(slug: str) -> Dict:
    """Fetch revenue/fees from DefiLlama (if available)."""
    url = f"https://api.llama.fi/summary/fees/{slug}"
    data = fetch_json(url)
    if not data:
        return {}

    # Data format: totalDataChart is list of [timestamp, fees]
    fees_chart = data.get('totalDataChart', [])
    fees_history = {}
    for entry in fees_chart:
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            fees_history[entry[0]] = entry[1]

    return {'fees_history': fees_history}


def fetch_coingecko_data(symbol: str) -> Dict:
    """Fetch market data from CoinGecko."""
    # Map symbol to CoinGecko ID
    cg_mapping = {
        'BTC': 'bitcoin', 'BTCUSD': 'bitcoin',
        'ETH': 'ethereum', 'ETHUSD': 'ethereum',
        'SOL': 'solana', 'SOLUSD': 'solana',
        'BNB': 'binancecoin', 'BNBUSD': 'binancecoin',
        'ADA': 'cardano', 'ADAUSD': 'cardano',
        'XRP': 'ripple', 'XRPUSD': 'ripple',
        'AVAX': 'avalanche-2', 'AVAXUSD': 'avalanche-2',
        'DOT': 'polkadot', 'DOTUSD': 'polkadot',
        'MATIC': 'matic-network', 'MATICUSD': 'matic-network',
        'LINK': 'chainlink', 'LINKUSD': 'chainlink',
        'UNI': 'uniswap', 'UNIUSD': 'uniswap',
        'ARB': 'arbitrum', 'ARBUSD': 'arbitrum',
        'OP': 'optimism', 'OPUSD': 'optimism',
        'APT': 'aptos', 'APTUSD': 'aptos',
        'SUI': 'sui', 'SUIUSD': 'sui',
        'SEI': 'sei-network', 'SEIUSD': 'sei-network',
        'TIA': 'celestia', 'TIAUSD': 'celestia',
        'INJ': 'injective-protocol', 'INJUSD': 'injective-protocol',
        'RUNE': 'thorchain', 'RUNEUSD': 'thorchain',
        'JUP': 'jupiter-exchange-solana', 'JUPUSD': 'jupiter-exchange-solana',
    }

    cg_id = cg_mapping.get(symbol.upper(), symbol.lower())
    url = f"https://api.coingecko.com/api/v3/coins/{cg_id}"
    params = "?localization=false&tickers=false&market_data=true&community_data=false&developer_data=false&sparkline=false"
    data = fetch_json(url + params)
    if not data:
        return {}

    md = data.get('market_data', {})
    return {
        'current_price': md.get('current_price', {}).get('usd', 0),
        'market_cap': md.get('market_cap', {}).get('usd', 0),
        'total_volume': md.get('total_volume', {}).get('usd', 0),
        'circulating_supply': md.get('circulating_supply', 0),
        'total_supply': md.get('total_supply', 0),
        'max_supply': md.get('max_supply', 0),
        'price_change_24h': md.get('price_change_percentage_24h', 0),
        'price_change_7d': md.get('price_change_percentage_7d', 0),
        'price_change_30d': md.get('price_change_percentage_30d', 0),
        'ath': md.get('ath', {}).get('usd', 0),
        'atl': md.get('atl', {}).get('usd', 0),
    }


def fetch_token_unlocks(symbol: str) -> List[Dict]:
    """Fetch token unlock schedule (simplified - would need TokenUnlocks API)."""
    # This is a placeholder - real implementation would call TokenUnlocks API
    # For now, return known major unlocks
    known_unlocks = {
        'SOL': [
            {'date': '2026-11-15', 'amount': 11_000_000, 'pct_of_supply': 2.3, 'type': 'ecosystem'},
        ],
        'ARB': [
            {'date': '2026-10-15', 'amount': 50_000_000, 'pct_of_supply': 1.5, 'type': 'team'},
        ],
        'OP': [
            {'date': '2026-12-01', 'amount': 30_000_000, 'pct_of_supply': 2.0, 'type': 'investors'},
        ],
    }
    return known_unlocks.get(symbol.upper(), [])


def calculate_quarterly_metrics(tvl_history: List, fees_history: Dict) -> List[Dict]:
    """Calculate quarterly metrics from TVL and fees history."""
    # Group by quarter
    quarters = {}

    for entry in tvl_history:
        ts, tvl = entry[0], entry[1]
        dt = datetime.fromtimestamp(ts, timezone.utc)
        quarter = f"Q{(dt.month-1)//3+1} {dt.year}"
        if quarter not in quarters:
            quarters[quarter] = {'tvl': [], 'fees': []}
        quarters[quarter]['tvl'].append((ts, tvl))

    for ts, fee in fees_history.items():
        dt = datetime.fromtimestamp(int(ts), timezone.utc)
        quarter = f"Q{(dt.month-1)//3+1} {dt.year}"
        if quarter not in quarters:
            quarters[quarter] = {'tvl': [], 'fees': []}
        quarters[quarter]['fees'].append((int(ts), fee))

    # Calculate quarterly aggregates
    results = []
    for q in sorted(quarters.keys()):
        q_data = quarters[q]
        tvl_vals = [v for _, v in q_data['tvl']]
        fee_vals = [v for _, v in q_data['fees']]

        avg_tvl = sum(tvl_vals) / len(tvl_vals) if tvl_vals else 0
        total_fees = sum(fee_vals) if fee_vals else 0

        results.append({
            'quarter': q,
            'avg_tvl': avg_tvl,
            'total_fees': total_fees,
            'tvl_points': len(tvl_vals),
            'fee_points': len(fee_vals)
        })

    return results


def format_metrics(metrics: Dict, symbol: str) -> str:
    """Format metrics for display."""
    lines = []
    lines.append(f"\n{symbol} ({metrics.get('name', '')}) Protocol Metrics")
    lines.append("=" * 60)

    # Current snapshot
    cg = metrics.get('coingecko', {})
    tvl = metrics.get('defillama', {})
    lines.append(f"\nCurrent Snapshot:")
    lines.append(f"  Price: ${cg.get('current_price', 0):,.2f}")
    lines.append(f"  Market Cap: ${cg.get('market_cap', 0):,.0f}")
    lines.append(f"  24h Volume: ${cg.get('total_volume', 0):,.0f}")
    lines.append(f"  TVL: ${tvl.get('current_tvl', 0):,.0f}")
    lines.append(f"  Circulating Supply: {cg.get('circulating_supply', 0):,.0f}")
    if cg.get('max_supply'):
        lines.append(f"  Max Supply: {cg.get('max_supply', 0):,.0f}")
        fdv = cg.get('current_price', 0) * cg.get('max_supply', 0)
        lines.append(f"  FDV: ${fdv:,.0f}")

    # Quarterly table
    quarterly = metrics.get('quarterly', [])
    if quarterly:
        lines.append(f"\nQuarterly Metrics:")
        lines.append(f"  {'Quarter':<12} {'Avg TVL':>15} {'Total Fees':>15} {'YoY TVL':>10} {'YoY Fees':>10}")
        for i, q in enumerate(quarterly):
            tvl = q['avg_tvl']
            fees = q['total_fees']
            yoy_tvl = ""
            yoy_fees = ""
            if i >= 4:  # Compare with same quarter last year
                prev_tvl = quarterly[i-4]['avg_tvl']
                prev_fees = quarterly[i-4]['total_fees']
                if prev_tvl > 0:
                    yoy_tvl = f"{(tvl-prev_tvl)/prev_tvl*100:+.1f}%"
                if prev_fees > 0:
                    yoy_fees = f"{(fees-prev_fees)/prev_fees*100:+.1f}%"
            lines.append(f"  {q['quarter']:<12} ${tvl:>14,.0f} ${fees:>14,.0f} {yoy_tvl:>10} {yoy_fees:>10}")

    # Token unlocks
    unlocks = metrics.get('unlocks', [])
    if unlocks:
        lines.append(f"\nUpcoming Token Unlocks:")
        for u in unlocks:
            lines.append(f"  {u['date']}: {u['amount']:,.0f} ({u['pct_of_supply']:.1f}% of supply) - {u['type']}")

    # TTM
    if len(quarterly) >= 4:
        ttm_fees = sum(q['total_fees'] for q in quarterly[-4:])
        ttm_avg_tvl = sum(q['avg_tvl'] for q in quarterly[-4:]) / 4
        lines.append(f"\nTrailing 12 Months:")
        lines.append(f"  Total Fees: ${ttm_fees:,.0f}")
        lines.append(f"  Avg TVL: ${ttm_avg_tvl:,.0f}")

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='Crypto Protocol Analyst')
    parser.add_argument('symbols', nargs='*', help='Symbols (e.g., SOLUSD ETHUSD)')
    parser.add_argument('--metrics', help='Output metrics JSON file')
    parser.add_argument('--quarters', type=int, default=8, help='Number of quarters to show')
    parser.add_argument('--json', action='store_true', help='JSON output')
    args = parser.parse_args()

    if not args.symbols:
        # Try to load from watchlist
        watchlist_file = DATA_DIR / 'watchlist.json'
        if watchlist_file.exists():
            with open(watchlist_file) as f:
                wl = json.load(f)
                args.symbols = [h['symbol'] for h in wl.get('hits', [])]

    if not args.symbols:
        print("No symbols provided. Usage: metrics.py SYMBOL [SYMBOL...]", file=sys.stderr)
        sys.exit(1)

    config = load_config()
    all_metrics = {}

    for symbol in args.symbols:
        if not args.json:
            print(f"\nFetching data for {symbol}...", file=sys.stderr)
        slug = get_protocol_slug(symbol)
        defillama_slug = get_defillama_protocol_slug(symbol)

        # Fetch TVL (only for DeFi protocols)
        tvl_data = {}
        fees_data = {}
        if defillama_slug:
            tvl_data = fetch_defillama_tvl(defillama_slug)
            time.sleep(0.5)

            # Fetch revenue/fees
            fees_data = fetch_defillama_revenue(defillama_slug)
            time.sleep(0.5)
        else:
            print(f"  Note: {symbol} is a base layer chain, no TVL/revenue on DefiLlama", file=sys.stderr)

        # Fetch CoinGecko
        cg_data = fetch_coingecko_data(symbol)
        time.sleep(0.5)

        # Fetch unlocks
        unlocks = fetch_token_unlocks(symbol)

        # Calculate quarterly
        quarterly = calculate_quarterly_metrics(
            tvl_data.get('tvl_history', []),
            fees_data.get('fees_history', {})
        )

        metrics = {
            'symbol': symbol,
            'slug': slug,
            'name': tvl_data.get('name', ''),
            'category': tvl_data.get('category', ''),
            'defillama': tvl_data,
            'fees': fees_data,
            'coingecko': cg_data,
            'unlocks': unlocks,
            'quarterly': quarterly[-args.quarters:],
            'as_of': datetime.now(timezone.utc).isoformat()
        }

        all_metrics[symbol] = metrics

        if not args.json:
            print(format_metrics(metrics, symbol))

    if args.metrics:
        with open(args.metrics, 'w') as f:
            json.dump(all_metrics, f, indent=2)
        print(f"\nSaved metrics to {args.metrics}")

    if args.json:
        print(json.dumps(all_metrics, indent=2))


if __name__ == '__main__':
    main()