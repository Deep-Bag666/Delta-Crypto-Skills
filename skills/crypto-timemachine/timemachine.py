#!/usr/bin/env python3
"""
Crypto Time Machine for Delta Exchange perpetual futures.
"""

import os
import sys
import json
import argparse
import random
import gzip
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from delta_client import DeltaClient, create_client_from_config, load_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'trader'
PLAN_FILE = DATA_DIR / 'plan.json'
TM_FILE = DATA_DIR / 'timemachine.json'


def load_plan() -> Optional[Dict]:
    if PLAN_FILE.exists():
        with open(PLAN_FILE) as f:
            return json.load(f)
    return None


def save_tm(data: Dict):
    with open(TM_FILE, 'w') as f:
        json.dump(data, f, indent=2)


def load_tm() -> Optional[Dict]:
    if TM_FILE.exists():
        with open(TM_FILE) as f:
            return json.load(f)
    return None


def fetch_candles(client: DeltaClient, symbol: str, start: int, end: int,
                  interval: str = '5m') -> List[Dict]:
    """Fetch candles from Delta Exchange."""
    try:
        return client.get_candles(symbol, interval, start=start, end=end)
    except Exception as e:
        print(f"Error fetching candles: {e}", file=sys.stderr)
        return []


def get_session_candles(client: DeltaClient, symbol: str, session_date: datetime,
                        session: str = 'us', session_hours: int = 4) -> List[Dict]:
    """Get all 5m candles for a session on a given date."""
    if session == 'asian':
        start = session_date.replace(hour=0, minute=0, second=0, microsecond=0)
    elif session == 'european':
        start = session_date.replace(hour=8, minute=0, second=0, microsecond=0)
    else:  # us
        start = session_date.replace(hour=16, minute=0, second=0, microsecond=0)

    end = start + timedelta(hours=session_hours)
    start_ts = int(start.timestamp())
    end_ts = int(end.timestamp())

    return fetch_candles(client, symbol, start_ts, end_ts)


def build_session_pool(client: DeltaClient, symbol: str, plan_date: datetime,
                       session: str, session_hours: int = 4,
                       lookback_days: int = 60) -> List[List[Dict]]:
    """Build pool of past full sessions."""
    pool = []
    end_date = plan_date - timedelta(days=1)

    for i in range(lookback_days):
        check_date = end_date - timedelta(days=i)
        candles = get_session_candles(client, symbol, check_date, session, session_hours)

        # Check if session is complete (all expected candles present)
        expected = (session_hours * 60) // 5  # 5m candles
        if len(candles) >= expected * 0.95:  # Allow 5% missing
            pool.append(candles)

    return pool


def candles_to_ratios(candles: List[Dict]) -> List[Dict]:
    """Convert candles to ratio format (relative to previous close)."""
    if len(candles) < 2:
        return []

    ratios = []
    for i in range(1, len(candles)):
        prev_close = float(candles[i-1]['close'])
        if prev_close == 0:
            continue
        ratios.append({
            'open': float(candles[i]['open']) / prev_close,
            'high': float(candles[i]['high']) / prev_close,
            'low': float(candles[i]['low']) / prev_close,
            'close': float(candles[i]['close']) / prev_close,
        })
    return ratios


def run_one_replay(entry_price: float, stop: float, target: float,
                   pool_ratios: List[List[Dict]], entry_candle_idx: int,
                   session_candles_total: int, window: int = 2,
                   funding_rate: float = 0, funding_hours: int = 8,
                   rng: random.Random = None) -> Tuple[str, float, float]:
    """Run one Monte Carlo replay. Returns (outcome, final_price, R)."""

    if rng is None:
        rng = random.Random()

    price = entry_price
    risk = entry_price - stop
    target_r = (target - entry_price) / risk if risk > 0 else 0

    # Candles remaining after entry
    remaining = session_candles_total - entry_candle_idx - 1

    # Track funding
    candles_since_funding = 0
    funding_cost = 0

    for i in range(remaining):
        # Pick a past candle from same relative position (with window)
        rel_pos = entry_candle_idx + i
        candidates = []

        for session_ratios in pool_ratios:
            # Ensure we don't go out of bounds for this session
            if rel_pos >= len(session_ratios):
                continue
            candidates.append(session_ratios[rel_pos])
            # Also check window around it
            for w in range(1, window + 1):
                if rel_pos - w >= 0 and rel_pos - w < len(session_ratios):
                    candidates.append(session_ratios[rel_pos - w])
                if rel_pos + w < len(session_ratios):
                    candidates.append(session_ratios[rel_pos + w])

        if not candidates:
            break

        # Random pick
        chosen = rng.choice(candidates)

        # Apply ratios to current price
        high = price * chosen['high']
        low = price * chosen['low']
        close = price * chosen['close']

        # Check stop first (conservative)
        if low <= stop:
            return 'stop', stop, -1.0 - funding_cost / risk

        # Check target
        if high >= target:
            return 'target', target, target_r - funding_cost / risk

        # Move to close
        price = close

        # Funding cost every 8 hours (96 5m candles)
        candles_since_funding += 1
        if candles_since_funding >= (funding_hours * 12):  # 12 5m candles per hour
            funding_cost += price * funding_rate
            candles_since_funding = 0

    # Neither hit - return price at end
    r = (price - entry_price) / risk - funding_cost / risk if risk > 0 else 0
    return 'neither', price, r


def run_history_replay(entry_price: float, stop: float, target: float,
                       pool_ratios: List[List[Dict]], entry_candle_idx: int,
                       session_candles_total: int, funding_rate: float = 0,
                       funding_hours: int = 8) -> List[Dict]:
    """Run the plan on each historical session."""
    history = []
    risk = entry_price - stop
    target_r = (target - entry_price) / risk if risk > 0 else 0

    for session_ratios in pool_ratios:
        if entry_candle_idx >= len(session_ratios):
            continue

        price = entry_price
        candles_since_funding = 0
        funding_cost = 0
        outcome = 'neither'
        final_price = entry_price

        for i in range(entry_candle_idx + 1, min(len(session_ratios), session_candles_total)):
            if i >= len(session_ratios):
                break
            chosen = session_ratios[i]

            high = price * chosen['high']
            low = price * chosen['low']
            close = price * chosen['close']

            if low <= stop:
                outcome = 'stop'
                final_price = stop
                break
            if high >= target:
                outcome = 'target'
                final_price = target
                break

            price = close

            candles_since_funding += 1
            if candles_since_funding >= (funding_hours * 12):
                funding_cost += price * funding_rate
                candles_since_funding = 0

        if outcome == 'neither':
            final_price = price

        r = (final_price - entry_price) / risk - funding_cost / risk if risk > 0 else 0
        history.append({'outcome': outcome, 'final_price': final_price, 'r': r})

    return history


def calculate_verdict(mc_results: List[Dict], history: List[Dict],
                      target_r: float) -> List[str]:
    """Calculate verdict lines."""
    lines = []

    total = len(mc_results)
    target_first = sum(1 for r in mc_results if r['outcome'] == 'target')
    stop_first = sum(1 for r in mc_results if r['outcome'] == 'stop')
    neither = sum(1 for r in mc_results if r['outcome'] == 'neither')
    green = sum(1 for r in mc_results if r['outcome'] in ('target', 'neither') and r['final_price'] >= mc_results[0].get('entry_price', 0))

    lines.append(f"  target first   {target_first/total*100:.1f} %")
    lines.append(f"  stop first     {stop_first/total*100:.1f} %")
    lines.append(f"  neither        {neither/total*100:.1f} %   still open at flat-by")
    lines.append(f"  green          {green/total*100:.1f} %   target first, or above entry at flat-by")

    # Price percentiles at flat-by
    final_prices = [r['final_price'] for r in mc_results]
    final_prices.sort()
    median = final_prices[len(final_prices)//2]
    p5 = final_prices[int(len(final_prices)*0.05)]
    p95 = final_prices[int(len(final_prices)*0.95)]
    lines.append(f"  Price at flat-by: median {median:.4f}, 90% of replays between {p5:.4f} and {p95:.4f}.")

    # Average R
    avg_r = sum(r['r'] for r in mc_results) / total
    lines.append(f"  Average R: {avg_r:+.3f}")

    # History
    if history:
        h_total = len(history)
        h_target = sum(1 for h in history if h['outcome'] == 'target')
        h_stop = sum(1 for h in history if h['outcome'] == 'stop')
        h_neither = sum(1 for h in history if h['outcome'] == 'neither')
        h_avg_r = sum(h['r'] for h in history) / h_total
        lines.append(f"History: the same rule on each of those {h_total} real sessions fired {h_target + h_stop + h_neither} times:")
        lines.append(f"{h_target} target, {h_stop} stop, {h_neither} neither. Average R {h_avg_r:+.3f}.")

    # Verdict
    hit_sides = target_first + stop_first
    if hit_sides > 0:
        target_pct_of_hits = target_first / hit_sides * 100
        breakeven_pct = 100 / (1 + target_r)

        diff = target_pct_of_hits - breakeven_pct

        if abs(diff) < 5:
            if target_r == 1:
                verdict = "Close to a coin flip"
            else:
                verdict = "Close to break-even"
        elif diff > 15:
            verdict = "Strongly toward the target"
        elif diff > 5:
            verdict = "Leans toward the target"
        elif diff < -15:
            verdict = "Strongly toward the stop"
        else:
            verdict = "Leans toward the stop"

        lines.append(f"{verdict}: target first {target_pct_of_hits:.1f}% vs stop first {stop_first/hit_sides*100:.1f}%.")

    # Neither line
    if neither / total > 0.4:
        lines.append(f"{neither/total*100:.1f}% of the replays hit neither by flat-by; the price at flat-by decides those.")

    # Average R against lean
    if hit_sides > 0:
        target_pct_of_hits = target_first / hit_sides * 100
        breakeven_pct = 100 / (1 + target_r)
        diff = target_pct_of_hits - breakeven_pct
        if (diff > 0 and avg_r < 0) or (diff < 0 and avg_r > 0):
            lines.append(f"Average R ({avg_r:+.3f}) points the other way because of the replays that hit neither.")

    return lines


def cmd_run(args):
    """Run the time machine."""
    plan = None

    if args.from_plan:
        plan = load_plan()
        if not plan:
            print("No plan.json found. Run crypto-exit first or provide flags.", file=sys.stderr)
            sys.exit(1)

    if plan:
        symbol = plan['symbol']
        entry = plan['entry']
        stop = plan['stop']
        target = plan['target']
        entry_time = datetime.fromisoformat(plan['entry_time'].replace('Z', '+00:00'))
        # Determine session from entry_time hour
        hour = entry_time.hour
        if 0 <= hour < 8:
            session = 'asian'
        elif 8 <= hour < 16:
            session = 'european'
        else:
            session = 'us'
        session_hours = 4  # Default
        flat_by_hours = plan.get('flat_by_hours', 24)
        funding_rate = plan.get('funding_rate', 0)
    else:
        # From flags
        if not args.symbol or not args.entry or not args.stop or not args.target:
            print("Need --symbol --entry --stop --target (or --from-plan)", file=sys.stderr)
            sys.exit(1)
        symbol = args.symbol
        entry = args.entry
        stop = args.stop
        target = args.target
        entry_time = datetime.fromisoformat(args.entry_time.replace('Z', '+00:00')) if args.entry_time else datetime.now(timezone.utc)
        session = args.session or 'us'
        session_hours = args.session_hours or 4
        flat_by_hours = args.until_hours or 24
        funding_rate = args.funding_rate or 0

    # Validate
    if stop >= entry:
        print("REFUSED: stop at or above entry", file=sys.stderr)
        sys.exit(1)
    if target <= entry:
        print("REFUSED: target at or below entry", file=sys.stderr)
        sys.exit(1)

    risk = entry - stop
    target_r = (target - entry) / risk

    print(f"Fetching {symbol} candles from Delta Exchange...")
    client = create_client_from_config()

    # Determine plan date
    plan_date = entry_time.replace(hour=0, minute=0, second=0, microsecond=0)

    # Build session pool
    pool = build_session_pool(client, symbol, plan_date, session, session_hours, 60)

    if len(pool) < 20:
        print(f"REFUSED: only {len(pool)} full sessions in last 60 days (need 20)", file=sys.stderr)
        sys.exit(1)

    print(f"Pool: {len(pool)} full {session} sessions")

    # Convert to ratios
    pool_ratios = [candles_to_ratios(c) for c in pool]

    # Find entry candle index
    session_start = entry_time
    if session == 'asian':
        session_start = session_start.replace(hour=0, minute=0, second=0, microsecond=0)
    elif session == 'european':
        session_start = session_start.replace(hour=8, minute=0, second=0, microsecond=0)
    else:
        session_start = session_start.replace(hour=16, minute=0, second=0, microsecond=0)

    entry_candle_idx = int((entry_time - session_start).total_seconds() / 300)
    session_candles_total = (session_hours * 60) // 5

    print(f"Entry at candle {entry_candle_idx} of {session_candles_total} (5m candles)")

    # Monte Carlo
    replays = args.replays or 10000
    seed = args.seed or 19
    rng = random.Random(seed)

    print(f"Running {replays} replays, seed {seed}...")

    mc_results = []
    for _ in range(replays):
        outcome, final_price, r = run_one_replay(
            entry, stop, target, pool_ratios, entry_candle_idx,
            session_candles_total, window=args.window or 2,
            funding_rate=funding_rate, funding_hours=8, rng=rng
        )
        mc_results.append({'outcome': outcome, 'final_price': final_price, 'r': r, 'entry_price': entry})

    # History
    history = run_history_replay(entry, stop, target, pool_ratios,
                                  entry_candle_idx, session_candles_total,
                                  funding_rate, 8)

    # Verdict
    verdict_lines = calculate_verdict(mc_results, history, target_r)

    # Output
    if args.json:
        output = {
            'plan': {
                'symbol': symbol, 'entry': entry, 'stop': stop, 'target': target,
                'entry_time': entry_time.isoformat(), 'session': session,
                'risk': risk, 'target_r': target_r
            },
            'mc': {
                'target_first': sum(1 for r in mc_results if r['outcome'] == 'target') / len(mc_results),
                'stop_first': sum(1 for r in mc_results if r['outcome'] == 'stop') / len(mc_results),
                'neither': sum(1 for r in mc_results if r['outcome'] == 'neither') / len(mc_results),
                'avg_r': sum(r['r'] for r in mc_results) / len(mc_results)
            },
            'history': {
                'sessions': len(history),
                'target': sum(1 for h in history if h['outcome'] == 'target'),
                'stop': sum(1 for h in history if h['outcome'] == 'stop'),
                'neither': sum(1 for h in history if h['outcome'] == 'neither'),
                'avg_r': sum(h['r'] for h in history) / len(history) if history else 0
            },
            'verdict': verdict_lines,
            'seed': seed
        }
        print(json.dumps(output, indent=2))
    else:
        print(f"\n{replays} replays of the rest of the session, "
              f"{entry_time.strftime('%H:%M UTC')} to {(entry_time + timedelta(hours=flat_by_hours)).strftime('%H:%M UTC')} "
              f"({session_candles_total - entry_candle_idx - 1} 5m candles), seed {seed}.")
        for line in verdict_lines:
            print(line)

    if args.write:
        save_tm({
            'plan': {
                'symbol': symbol, 'entry': entry, 'stop': stop, 'target': target,
                'entry_time': entry_time.isoformat(), 'session': session,
                'risk': risk, 'target_r': target_r, 'flat_by_hours': flat_by_hours
            },
            'mc': mc_results[:160],  # Save sample paths
            'history': history,
            'verdict': verdict_lines,
            'seed': seed,
            'as_of': datetime.now(timezone.utc).isoformat()
        })
        print(f"\nSaved to {TM_FILE}")


def cmd_chart(args):
    """Show ASCII fan chart from saved run."""
    tm = load_tm()
    if not tm:
        print("No timemachine.json found. Run 'run --write' first.", file=sys.stderr)
        sys.exit(1)

    mc = tm.get('mc', [])
    if not mc:
        print("No MC data in timemachine.json", file=sys.stderr)
        sys.exit(1)

    # Simple histogram of final prices
    prices = [r['final_price'] for r in mc]
    prices.sort()

    print(f"\nFan chart for {tm['plan']['symbol']} (seed {tm['seed']}):")
    print(f"Entry: ${tm['plan']['entry']:.4f}, Stop: ${tm['plan']['stop']:.4f}, Target: ${tm['plan']['target']:.4f}")

    # 24 bins
    bins = 24
    min_p, max_p = min(prices), max(prices)
    bin_width = (max_p - min_p) / bins if max_p > min_p else 1

    for i in range(bins):
        low = min_p + i * bin_width
        high = min_p + (i + 1) * bin_width
        count = sum(1 for p in prices if low <= p < high)
        if i == bins - 1:
            count = sum(1 for p in prices if low <= p <= high)
        bar = '#' * min(count // max(1, len(prices) // 80), 60)
        print(f"  ${low:>10.4f} - ${high:<10.4f}  {count:>5d}  {bar}")


def main():
    parser = argparse.ArgumentParser(description='Crypto Time Machine')
    sub = parser.add_subparsers(dest='command', required=True)

    # run
    p_r = sub.add_parser('run', help='Run Monte Carlo simulation')
    p_r.add_argument('--from-plan', action='store_true', help='Read from trader/plan.json')
    p_r.add_argument('--symbol', help='Symbol (e.g., BTCUSD)')
    p_r.add_argument('--entry', type=float, help='Entry price')
    p_r.add_argument('--stop', type=float, help='Stop price')
    p_r.add_argument('--target', type=float, help='Target price')
    p_r.add_argument('--entry-time', help='Entry time (UTC ISO)')
    p_r.add_argument('--session', choices=['asian', 'european', 'us'], default='us')
    p_r.add_argument('--session-hours', type=int, default=4)
    p_r.add_argument('--until-hours', type=int, help='Hours until flat-by')
    p_r.add_argument('--funding-rate', type=float, help='Funding rate per 8h')
    p_r.add_argument('--replays', type=int, help='Number of replays')
    p_r.add_argument('--seed', type=int, help='Random seed')
    p_r.add_argument('--window', type=int, help='Candle window for sampling')
    p_r.add_argument('--write', action='store_true', help='Save to trader/timemachine.json')
    p_r.add_argument('--json', action='store_true')
    p_r.add_argument('--offline', help='Offline candle file')
    p_r.add_argument('--now', help='Pin clock (UTC ISO)')

    # chart
    p_c = sub.add_parser('chart', help='Show fan chart')
    p_c.add_argument('--from', dest='from_file', action='store_true', help='From saved timemachine.json')

    args = parser.parse_args()

    if args.command == 'run':
        cmd_run(args)
    elif args.command == 'chart':
        cmd_chart(args)


if __name__ == '__main__':
    main()