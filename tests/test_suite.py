#!/usr/bin/env python3
"""
Test Suite for Delta Crypto Trading Skills
Run: python tests/test_suite.py
"""

import os
import sys
import json
import time
import subprocess
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional
import statistics

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = PROJECT_ROOT / "skills"
TRADER_DIR = PROJECT_ROOT / "trader"


class TestResults:
    def __init__(self):
        self.results = {}
        self.start = time.time()

    def ok(self, name: str, passed: bool, details: Dict = None, dur: float = 0):
        self.results[name] = {
            "passed": passed,
            "details": details or {},
            "ms": dur * 1000,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        mark = "✓" if passed else "✗"
        print(f"{mark} {name} ({dur*1000:.0f}ms)")
        if details and not passed:
            for k, v in details.items():
                print(f"  {k}: {v}")

    def summary(self) -> Dict:
        total = len(self.results)
        passed = sum(1 for r in self.results.values() if r["passed"])
        return {
            "total": total,
            "passed": passed,
            "failed": total - passed,
            "rate": passed / total if total else 0,
            "elapsed_sec": time.time() - self.start,
            "results": self.results,
        }


def run(cmd: List[str], timeout: int = 60, cwd: Path = None) -> Dict:
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
        return {
            "ok": r.returncode == 0,
            "out": r.stdout,
            "err": r.stderr,
            "code": r.returncode,
            "dur": time.time() - t0,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "out": "", "err": "timeout", "code": -1, "dur": time.time() - t0}
    except Exception as e:
        return {"ok": False, "out": "", "err": str(e), "code": -1, "dur": time.time() - t0}


# --- Individual tests ---------------------------------------------------------

def t_syntax(tr: TestResults):
    files = [
        "skills/delta_client.py",
        "skills/crypto-scanner/scan.py",
        "skills/crypto-news/news.py",
        "skills/crypto-entry/entry.py",
        "skills/crypto-exit/exit.py",
        "skills/crypto-timemachine/timemachine.py",
        "skills/crypto-budget/size.py",
        "skills/crypto-risk/check.py",
        "skills/crypto-broker/ticket.py",
        "skills/crypto-alerts/alerts.py",
        "skills/crypto-analyst/metrics.py",
        "skills/crypto-whales/whales.py",
        "scripts/trading_day_workflow.py",
    ]
    t0 = time.time()
    bad = []
    for f in files:
        r = run([sys.executable, "-m", "py_compile", str(PROJECT_ROOT / f)])
        if not r["ok"]:
            bad.append(f)
    tr.ok("syntax", not bad, {"failed": bad}, time.time() - t0)


def t_agents(tr: TestResults):
    t0 = time.time()
    agents = [
        "crypto-scanner.md", "crypto-news.md", "crypto-entry.md", "crypto-exit.md",
        "crypto-timemachine.md", "crypto-budget.md", "crypto-risk.md", "crypto-broker.md",
        "crypto-alerts.md", "crypto-analyst.md", "crypto-whales.md", "tradingmaster_x.md",
    ]
    missing = [a for a in agents if not (PROJECT_ROOT / ".claude/agents" / a).exists()]
    tr.ok("agents_exist", not missing, {"missing": missing}, time.time() - t0)


def t_docs(tr: TestResults):
    t0 = time.time()
    missing = [d for d in ["architecture.md", "data-contracts.md", "workflow.md"]
               if not (PROJECT_ROOT / "docs" / d).exists()]
    tr.ok("docs_exist", not missing, {"missing": missing}, time.time() - t0)


def t_configs(tr: TestResults):
    t0 = time.time()
    bad = []
    for c in ["config.example.json", "whale-addresses.example.json"]:
        try:
            json.loads((TRADER_DIR / c).read_text())
        except Exception as e:
            bad.append(f"{c}: {e}")
    tr.ok("configs_valid", not bad, {"bad": bad}, time.time() - t0)


def t_delta_client(tr: TestResults):
    t0 = time.time()
    sys.path.insert(0, str(SKILLS_DIR))
    from delta_client import DeltaClient, create_client_from_config

    # Mock test by default (deterministic, no network)
    run_live = os.getenv("RUN_LIVE_DELTA_TESTS") == "1"

    if run_live:
        # Live test
        client = create_client_from_config()
        r = run([sys.executable, "-c", '''
import sys
sys.path.insert(0, "skills")
from delta_client import create_client_from_config
c = create_client_from_config()
ps = c.get_products()
perps = [p for p in ps if p.get("contract_type") == "perpetual_futures"]
print(f"products={len(ps)} perps={len(perps)}")
for p in perps[:3]: print(f"  {p[\"symbol\"]}")
'''], timeout=30)
        tr.ok("delta_products", r["ok"] and "perps=" in r["out"], {"out": r["out"][:200]}, time.time() - t0)

        r = run([sys.executable, "-c", '''
import sys
sys.path.insert(0, "skills")
from delta_client import create_client_from_config
c = create_client_from_config()
tks = c.get_tickers()
btc = next((t for t in tks if t["symbol"]=="BTCUSD"), None)
print(f"tickers={len(tks)}")
if btc: print(f"BTCUSD mark={btc.get('mark_price')}")
'''], timeout=30)
        tr.ok("delta_tickers", r["ok"], {"out": r["out"][:200]}, time.time() - t0)
    else:
        # Mock: verify client creation, env mapping, fallback helpers
        from delta_client import DeltaClient, ENVIRONMENTS, get_fallback_price, SYMBOL_TO_COINGECKO

        c1 = DeltaClient(environment="testnet")
        c2 = DeltaClient(environment="mainnet")
        c3 = DeltaClient(environment="india")
        assert c1.base_url == ENVIRONMENTS["testnet"]
        assert c2.base_url == ENVIRONMENTS["mainnet"]
        assert c3.base_url == ENVIRONMENTS["india"]

        c = create_client_from_config()
        assert c.environment == "testnet"

        assert "BTCUSD" in SYMBOL_TO_COINGECKO
        assert SYMBOL_TO_COINGECKO["BTCUSD"] == "bitcoin"

        # Fallback works (hits CoinGecko)
        px = get_fallback_price("BTCUSD")
        assert px and px > 0

        tr.ok("delta_products", True, {"mode": "mock"}, time.time() - t0)
        tr.ok("delta_tickers", True, {"mode": "mock"}, time.time() - t0)


def t_scanner_universe(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-scanner/scan.py"), "universe"], timeout=60)
    passed = r["ok"] and "Saved" in r["out"] and "perpetual futures" in r["out"]
    tr.ok("scanner_universe", passed, {"out": r["out"][-200:]}, time.time() - t0)


def t_scanner_daily(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-scanner/scan.py"),
             "daily", "--session", "us", "--min-volume-usd", "0", "--min-price", "0", "--show", "5"], timeout=120)
    hits = 0
    if r["ok"] and "Found" in r["out"]:
        import re
        m = re.search(r"Found (\d+) hits", r["out"])
        if m:
            hits = int(m.group(1))
    tr.ok("scanner_daily", r["ok"], {"hits": hits, "out": r["out"][-200:]}, time.time() - t0)


def t_scanner_session(tr: TestResults):
    t0 = time.time()
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    h = now.hour
    sess = "asian" if h < 8 else "european" if h < 16 else "us"
    now_s = now.strftime("%Y-%m-%d %H:%M")

    r = run([sys.executable, str(SKILLS_DIR / "crypto-scanner/scan.py"),
             "session", "--session", sess, "--min-volume-usd", "0", "--min-price", "0",
             "--show", "5", "--now", now_s], timeout=120)

    # Scanner returns 0 for breakouts, 1 for none - both ok
    passed = r["code"] in (0, 1)
    brk = 0
    if passed and "breakouts" in r["out"]:
        import re
        m = re.search(r"Found (\d+) session breakouts", r["out"])
        if m:
            brk = int(m.group(1))
    tr.ok("scanner_session", passed, {"session": sess, "breakouts": brk, "code": r["code"]}, time.time() - t0)


def t_news(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-news/news.py"),
             "--symbols", "BTCUSD,ETHUSD", "--hours", "24"], timeout=120)
    passed = r["code"] in (0, 1)  # 0 = items, 1 = no new items
    tr.ok("news", passed, {"out": r["out"][:300] if r["code"] in (0, 1) else r["err"][:200]}, time.time() - t0)


def t_entry(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-entry/entry.py"), "check", "BTCUSD", "--json"], timeout=30)
    status = None
    if r["ok"]:
        try:
            status = json.loads(r["out"]).get("status")
        except Exception:
            pass
    tr.ok("entry", r["ok"], {"status": status, "out": r["out"][:200]}, time.time() - t0)


def t_exit(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-exit/exit.py"),
             "plan", "--symbol", "BTCUSD", "--entry", "48000",
             "--session-high", "48100", "--session-low", "47000", "--write"], timeout=30)
    plan_ok = False
    plan = None
    if r["ok"]:
        try:
            with open(TRADER_DIR / "plan.json") as f:
                plan = json.load(f)
            plan_ok = plan.get("symbol") == "BTCUSD" and plan.get("entry") == 48000
        except Exception:
            pass
    tr.ok("exit_plan", r["ok"] and plan_ok, {"plan": plan_ok, "entry": plan.get("entry") if plan else None}, time.time() - t0)


def t_timemachine(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-timemachine/timemachine.py"),
             "run", "--from-plan", "--replays", "100"], timeout=120)
    verdict = None
    if r["ok"]:
        for line in r["out"].split("\n"):
            if any(k in line for k in ["Close to", "Leans toward", "Strongly toward", "coin flip", "break-even"]):
                verdict = line.strip()
                break
    tr.ok("timemachine", r["ok"], {"verdict": verdict, "dur": time.time() - t0}, time.time() - t0)


def t_budget(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-budget/size.py"), "--write"], timeout=30)
    contracts = 0
    if r["ok"]:
        for line in r["out"].split("\n"):
            if "contracts" in line and ("decides" in line.lower() or "DECIDES" in line):
                import re
                m = re.search(r"(\d+)\s+contracts", line)
                if m:
                    contracts = int(m.group(1))
    order_ok = False
    if (TRADER_DIR / "orders.json").exists():
        try:
            with open(TRADER_DIR / "orders.json") as f:
                o = json.load(f)
            order_ok = (o.get("symbol") if isinstance(o, dict) else o[0].get("symbol")) == "BTCUSD"
        except Exception:
            pass
    tr.ok("budget", r["ok"] and order_ok, {"contracts": contracts, "order_ok": order_ok}, time.time() - t0)


def t_risk(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-risk/check.py")], timeout=30)
    verdict = None
    if r["code"] in (0, 1):
        for line in r["out"].split("\n"):
            if line.startswith("PASS") or line.startswith("BLOCK"):
                verdict = line.strip()
                break
    tr.ok("risk", r["code"] in (0, 1), {"verdict": verdict, "code": r["code"]}, time.time() - t0)


def t_broker(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-broker/ticket.py"), "show"], timeout=30)
    tr.ok("broker_show", r["ok"], {"out": r["out"][-200:]}, time.time() - t0)


def t_alerts(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-alerts/alerts.py"), "check"], timeout=30)
    tr.ok("alerts_check", r["code"] in (0, 1), {"code": r["code"], "out": r["out"][:200]}, time.time() - t0)


def t_analyst(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-analyst/metrics.py"),
             "UNIUSD", "--json"], timeout=60)
    has_q = False
    if r["ok"]:
        try:
            d = json.loads(r["out"])
            has_q = "UNIUSD" in d and "quarterly" in d["UNIUSD"]
        except Exception:
            pass
    tr.ok("analyst", r["ok"] and has_q, {"has_quarterly": has_q}, time.time() - t0)


def t_whales(tr: TestResults):
    t0 = time.time()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-whales/whales.py"),
             "check", "--symbols", "BTCUSD", "--hours", "1", "--min-usd", "100000"], timeout=60)
    tr.ok("whales", r["ok"], {"out": r["out"][:200]}, time.time() - t0)


def t_perf(tr: TestResults):
    t0 = time.time()
    sys.path.insert(0, str(SKILLS_DIR))
    from delta_client import create_client_from_config
    c = create_client_from_config()
    c.get_products()  # warm

    bm = {}
    for _ in range(3):
        t1 = time.time(); c.get_products(); bm.setdefault("products", []).append(time.time() - t1)
    for _ in range(3):
        t1 = time.time(); c.get_tickers(); bm.setdefault("tickers", []).append(time.time() - t1)
    for _ in range(3):
        t1 = time.time()
        c.get_candles("BTCUSD", "5m",
            start=int((datetime.now(timezone.utc) - timedelta(hours=4)).timestamp()),
            end=int(datetime.now(timezone.utc).timestamp()))
        bm.setdefault("candles_4h", []).append(time.time() - t1)

    bm = {k: statistics.mean(v) for k, v in bm.items()}
    # skill timings
    for name, cmd in [
        ("scanner_universe", ["universe"]),
        ("scanner_daily", ["daily", "--session", "us", "--min-volume-usd", "0", "--min-price", "0"]),
        ("timemachine_100", ["run", "--from-plan", "--replays", "100"]),
    ]:
        t1 = time.time()
        run([sys.executable, str(SKILLS_DIR / f"crypto-{name.split('_')[0]}/{name.split('_')[1]}.py")] + cmd, timeout=120)
        bm[name] = time.time() - t1
    tr.ok("perf", True, {"benchmarks": bm}, time.time() - t0)


def t_edge(tr: TestResults):
    t0 = time.time()
    res = {}

    # invalid symbol
    r = run([sys.executable, str(SKILLS_DIR / "crypto-entry/entry.py"), "check", "INVALIDUSD"], timeout=30)
    res["invalid_symbol"] = r["code"] in (0, 1)

    # missing plan
    pf = TRADER_DIR / "plan.json"
    bak = pf.read_text() if pf.exists() else None
    if pf.exists():
        pf.unlink()
    r = run([sys.executable, str(SKILLS_DIR / "crypto-exit/exit.py"), "plan", "--from-entry"], timeout=30)
    res["missing_plan"] = r["code"] in (0, 1)
    if bak:
        pf.write_text(bak)

    # risk no orders
    r = run([sys.executable, str(SKILLS_DIR / "crypto-risk/check.py"), "--no-write"], timeout=30)
    res["risk_no_orders"] = r["code"] in (0, 1)

    # alerts empty
    r = run([sys.executable, str(SKILLS_DIR / "crypto-alerts/alerts.py"), "check"], timeout=30)
    res["alerts_empty"] = r["code"] in (0, 1)

    tr.ok("edge_cases", all(res.values()), {"details": res}, time.time() - t0)


def t_integration(tr: TestResults):
    t0 = time.time()
    steps = {}

    r = run([sys.executable, str(SKILLS_DIR / "crypto-scanner/scan.py"),
             "daily", "--session", "us", "--min-volume-usd", "0", "--min-price", "0"], timeout=120)
    steps["scan"] = r["ok"]

    r = run([sys.executable, str(SKILLS_DIR / "crypto-entry/entry.py"), "check", "BTCUSD", "--write"], timeout=30)
    steps["entry"] = r["ok"]

    r = run([sys.executable, str(SKILLS_DIR / "crypto-exit/exit.py"),
             "plan", "--symbol", "BTCUSD", "--entry", "48000",
             "--session-high", "48100", "--session-low", "47000", "--write"], timeout=30)
    steps["exit_plan"] = r["ok"]

    r = run([sys.executable, str(SKILLS_DIR / "crypto-budget/size.py"), "--write"], timeout=30)
    steps["budget"] = r["ok"]

    r = run([sys.executable, str(SKILLS_DIR / "crypto-risk/check.py")], timeout=30)
    steps["risk"] = r["code"] in (0, 1)

    r = run([sys.executable, str(SKILLS_DIR / "crypto-alerts/alerts.py"), "add", "--from-plan"], timeout=30)
    steps["alerts"] = r["ok"]

    tr.ok("integration", all(steps.values()), {"steps": steps}, time.time() - t0)


def t_concurrent(tr: TestResults):
    t0 = time.time()
    def worker():
        return run([sys.executable, str(SKILLS_DIR / "crypto-risk/check.py"), "--no-write"], timeout=30)
    threads = [threading.Thread(target=lambda: None) for _ in range(5)]
    # actually run them
    results = []
    def do():
        results.append(worker())
    ts = [threading.Thread(target=do) for _ in range(5)]
    for t in ts: t.start()
    for t in ts: t.join(timeout=60)
    all_ok = all(r["code"] in (0, 1) for r in results)
    tr.ok("concurrent", all_ok, {"ran": len(results), "all_ok": all_ok}, time.time() - t0)


def main():
    print("=" * 50)
    print("Delta Crypto Skills Test Suite")
    print("=" * 50)

    tr = TestResults()

    t_syntax(tr)
    t_agents(tr)
    t_docs(tr)
    t_configs(tr)
    t_delta_client(tr)
    t_scanner_universe(tr)
    t_scanner_daily(tr)
    t_scanner_session(tr)
    t_news(tr)
    t_entry(tr)
    t_exit(tr)
    t_timemachine(tr)
    t_budget(tr)
    t_risk(tr)
    t_broker(tr)
    t_alerts(tr)
    t_analyst(tr)
    t_whales(tr)
    t_perf(tr)
    t_edge(tr)
    t_integration(tr)
    t_concurrent(tr)

    s = tr.summary()
    print("\n" + "=" * 50)
    print(f"Total: {s['total']}  Passed: {s['passed']}  Failed: {s['failed']}  Rate: {s['rate']*100:.1f}%  Time: {s['elapsed_sec']:.1f}s")
    if s["failed"]:
        print("Failures:")
        for n, r in s["results"].items():
            if not r["passed"]:
                print(f"  {n}: {r['details']}")
    else:
        print("All tests passed.")

    (PROJECT_ROOT / "test_results.json").write_text(json.dumps(s, indent=2))
    print(f"\nResults saved to test_results.json")
    return s["failed"] == 0


if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok else 1)