"""
Delta Exchange API Client
Shared client for all crypto trading skills.
Supports: testnet, mainnet, India (api.india.delta.exchange)
"""

import os
import json
import time
import math
import hmac
import hashlib
from datetime import datetime, timezone, timedelta
from urllib import request, parse, error
from typing import Dict, List, Optional, Any


# Environment configs - simple dict, no enum needed
ENVIRONMENTS = {
    "testnet": "https://cdn-ind.testnet.deltaex.org",
    "mainnet": "https://api.delta.exchange",
    "india": "https://api.india.delta.exchange",
}


class DeltaClient:
    """Delta Exchange REST API client."""

    def __init__(
        self,
        api_key: str = "",
        api_secret: str = "",
        api_passphrase: str = "",
        environment: str = "testnet",
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.api_passphrase = api_passphrase
        self.environment = environment.lower()
        self.base_url = ENVIRONMENTS.get(self.environment, ENVIRONMENTS["testnet"])

    def _sign(self, method: str, path: str, query: str = "", body: str = "") -> Dict[str, str]:
        """Generate auth headers for Delta Exchange."""
        ts = str(int(time.time()))
        msg = ts + method + path + query + body
        sig = hmac.new(
            self.api_secret.encode(), msg.encode(), hashlib.sha256
        ).hexdigest()
        return {
            "api-key": self.api_key,
            "timestamp": ts,
            "signature": sig,
            "passphrase": self.api_passphrase,
            "Content-Type": "application/json",
        }

    def _req(self, method: str, path: str, params: Dict = None, data: Dict = None, auth: bool = False) -> Dict:
        """Make HTTP request to Delta Exchange."""
        url = self.base_url + path
        query = ""
        if params:
            query = "?" + parse.urlencode(params)
            url += query

        body = json.dumps(data) if data else ""
        headers = {"Content-Type": "application/json"}

        if auth and self.api_key and self.api_secret:
            headers.update(self._sign(method, path, query, body))

        req = request.Request(url, data=body.encode() if body else None, headers=headers, method=method)

        try:
            with request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except error.HTTPError as e:
            raise Exception(f"API Error {e.code}: {e.read().decode()}")
        except Exception as e:
            raise Exception(f"Request failed: {e}")

    # Public endpoints
    def get_products(self) -> List[Dict]:
        r = self._req("GET", "/v2/products")
        return r.get("result", []) if isinstance(r, dict) else r

    def get_tickers(self) -> List[Dict]:
        r = self._req("GET", "/v2/tickers")
        return r.get("result", []) if isinstance(r, dict) else r

    def get_candles(self, symbol: str, resolution: str = "5m", start: int = None, end: int = None) -> List[Dict]:
        params = {"symbol": symbol, "resolution": resolution}
        if start:
            params["start"] = start
        if end:
            params["end"] = end
        r = self._req("GET", "/v2/history/candles", params=params)
        return r.get("result", []) if isinstance(r, dict) else r

    def get_l2_orderbook(self, symbol: str) -> Dict:
        return self._req("GET", "/v2/l2orderbook", params={"symbol": symbol})

    def get_funding_rate_history(self, symbol: str, start: int = None, end: int = None) -> List[Dict]:
        params = {"symbol": symbol}
        if start:
            params["start"] = start
        if end:
            params["end"] = end
        try:
            r = self._req("GET", "/v2/funding_rate_history", params=params)
            return r.get("result", []) if isinstance(r, dict) else r
        except Exception:
            return []

    def get_open_interest(self, symbol: str) -> Dict:
        try:
            r = self._req("GET", "/v2/open_interest", params={"symbol": symbol})
            return r.get("result", {}) if isinstance(r, dict) else r
        except Exception:
            return {}

    # Private endpoints
    def get_wallet_balances(self) -> Dict:
        r = self._req("GET", "/v2/wallet/balances", auth=True)
        return r.get("result", {}) if isinstance(r, dict) else r

    def get_positions(self) -> List[Dict]:
        r = self._req("GET", "/v2/positions", auth=True)
        return r.get("result", []) if isinstance(r, dict) else r

    def get_position(self, symbol: str) -> Dict:
        r = self._req("GET", "/v2/positions", params={"symbol": symbol}, auth=True)
        return r.get("result", {}) if isinstance(r, dict) else r

    def place_order(self, order: Dict) -> Dict:
        r = self._req("POST", "/v2/orders", data=order, auth=True)
        return r.get("result", {}) if isinstance(r, dict) else r

    def get_order(self, order_id: str) -> Dict:
        r = self._req("GET", f"/v2/orders/{order_id}", auth=True)
        return r.get("result", {}) if isinstance(r, dict) else r

    def cancel_order(self, order_id: str) -> Dict:
        r = self._req("DELETE", f"/v2/orders/{order_id}", auth=True)
        return r.get("result", {}) if isinstance(r, dict) else r

    def cancel_all_orders(self, symbol: str = None) -> Dict:
        params = {"symbol": symbol} if symbol else {}
        r = self._req("DELETE", "/v2/orders", params=params, auth=True)
        return r.get("result", {}) if isinstance(r, dict) else r

    def get_fills(self, start_time: int = None, end_time: int = None) -> List[Dict]:
        params = {}
        if start_time:
            params["start_time"] = start_time
        if end_time:
            params["end_time"] = end_time
        r = self._req("GET", "/v2/fills", params=params, auth=True)
        return r.get("result", []) if isinstance(r, dict) else r


def _config_path() -> str:
    return os.path.join(os.path.dirname(__file__), "..", "trader", "config.json")


def load_config() -> Dict:
    path = _config_path()
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {}


def create_client_from_config() -> DeltaClient:
    """Create DeltaClient from trader/config.json."""
    cfg = load_config()
    env = cfg.get("delta_environment", cfg.get("exchange_env", "testnet")).lower()
    return DeltaClient(
        api_key=cfg.get("delta_api_key", ""),
        api_secret=cfg.get("delta_api_secret", ""),
        api_passphrase=cfg.get("delta_api_passphrase", ""),
        environment=env,
    )


def get_perpetual_symbols() -> List[str]:
    cfg = load_config()
    if "perpetual_symbols" in cfg:
        return cfg["perpetual_symbols"]
    client = create_client_from_config()
    return [p["symbol"] for p in client.get_products() if p.get("contract_type") == "perpetual_futures"]


def get_symbol_info(symbol: str) -> Optional[Dict]:
    client = create_client_from_config()
    for p in client.get_products():
        if p["symbol"] == symbol:
            return p
    return None


def format_price(symbol: str, price: float, direction: str = "nearest") -> str:
    info = get_symbol_info(symbol)
    if info and "tick_size" in info:
        tick = float(info["tick_size"])
        if direction == "down":
            rounded = math.floor(price / tick) * tick
        elif direction == "up":
            rounded = math.ceil(price / tick) * tick
        else:
            rounded = round(price / tick) * tick
        decimals = len(str(tick).split(".")[1].rstrip("0")) if "." in str(tick) else 0
        return f"{rounded:.{decimals}f}"
    return str(price)


def get_mark_price(symbol: str) -> Optional[float]:
    client = create_client_from_config()
    for t in client.get_tickers():
        if t["symbol"] == symbol and t.get("mark_price"):
            return float(t["mark_price"])
    return None


def get_index_price(symbol: str) -> Optional[float]:
    client = create_client_from_config()
    for t in client.get_tickers():
        if t["symbol"] == symbol and t.get("index_price"):
            return float(t["index_price"])
    return None


# Session definitions (UTC)
SESSIONS = {
    "asian": {"start": 0, "end": 8},
    "european": {"start": 8, "end": 16},
    "us": {"start": 16, "end": 24},
}


def get_current_session(dt: datetime = None) -> str:
    if dt is None:
        dt = datetime.now(timezone.utc)
    h = dt.hour
    for name, s in SESSIONS.items():
        if s["start"] <= h < s["end"]:
            return name
    return "asian"


def get_session_range(session: str, dt: datetime = None) -> tuple:
    """Start/end timestamps for a session on a given date."""
    if dt is None:
        dt = datetime.now(timezone.utc)
    dt = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    s = SESSIONS.get(session, SESSIONS["asian"])
    start = int(dt.replace(hour=s["start"]).timestamp())
    end_hour = s["end"]
    if end_hour >= 24:
        end = int((dt + timedelta(days=1)).replace(hour=end_hour - 24).timestamp())
    else:
        end = int(dt.replace(hour=end_hour).timestamp())
    return start, end


# Funding times (every 8h UTC)
FUNDING_HOURS = [0, 8, 16]


def next_funding_time(from_time: datetime = None) -> datetime:
    if from_time is None:
        from_time = datetime.now(timezone.utc)
    for h in FUNDING_HOURS:
        nxt = from_time.replace(hour=h, minute=0, second=0, microsecond=0)
        if nxt > from_time:
            return nxt
    return (from_time + timedelta(days=1)).replace(hour=FUNDING_HOURS[0], minute=0, second=0, microsecond=0)


def time_to_next_funding(from_time: datetime = None) -> float:
    nxt = next_funding_time(from_time)
    if from_time is None:
        from_time = datetime.now(timezone.utc)
    return (nxt - from_time).total_seconds() / 3600


# -----------------------------------------------------------------------------
# Fallback market data (CoinGecko + CoinMarketCap)
# -----------------------------------------------------------------------------

COINGECKO = "https://api.coingecko.com/api/v3"
CMC = "https://pro-api.coinmarketcap.com/public-api/v3"

# Perpetual symbol -> CoinGecko id
SYMBOL_TO_COINGECKO = {
    "BTCUSD": "bitcoin", "BTC": "bitcoin",
    "ETHUSD": "ethereum", "ETH": "ethereum",
    "SOLUSD": "solana", "SOL": "solana",
    "XRPUSD": "ripple", "XRP": "ripple",
    "ADAUSD": "cardano", "ADA": "cardano",
    "DOGEUSD": "dogecoin", "DOGE": "dogecoin",
    "AVAXUSD": "avalanche-2", "AVAX": "avalanche-2",
    "DOTUSD": "polkadot", "DOT": "polkadot",
    "MATICUSD": "polygon", "MATIC": "polygon",
    "LINKUSD": "chainlink", "LINK": "chainlink",
    "UNIUSD": "uniswap", "UNI": "uniswap",
    "ARBUSD": "arbitrum", "ARB": "arbitrum",
    "OPUSD": "optimism", "OP": "optimism",
    "APTUSD": "aptos", "APT": "aptos",
    "SUIUSD": "sui", "SUI": "sui",
    "SEIUSD": "sei-network", "SEI": "sei-network",
    "TIAUSD": "celestia", "TIA": "celestia",
    "INJUSD": "injective", "INJ": "injective",
    "RUNEUSD": "thorchain", "RUNE": "thorchain",
    "JUPUSD": "jupiter-exchange", "JUP": "jupiter-exchange",
}

# Perpetual symbol -> CMC symbol
SYMBOL_TO_CMC = {
    "BTCUSD": "BTC", "BTC": "BTC",
    "ETHUSD": "ETH", "ETH": "ETH",
    "SOLUSD": "SOL", "SOL": "SOL",
    "XRPUSD": "XRP", "XRP": "XRP",
    "ADAUSD": "ADA", "ADA": "ADA",
    "DOGEUSD": "DOGE", "DOGE": "DOGE",
    "AVAXUSD": "AVAX", "AVAX": "AVAX",
    "DOTUSD": "DOT", "DOT": "DOT",
    "MATICUSD": "MATIC", "MATIC": "MATIC",
    "LINKUSD": "LINK", "LINK": "LINK",
    "UNIUSD": "UNI", "UNI": "UNI",
    "ARBUSD": "ARB", "ARB": "ARB",
    "OPUSD": "OP", "OP": "OP",
    "APTUSD": "APT", "APT": "APT",
    "SUIUSD": "SUI", "SUI": "SUI",
    "SEIUSD": "SEI", "SEI": "SEI",
    "TIAUSD": "TIA", "TIA": "TIA",
    "INJUSD": "INJ", "INJ": "INJ",
    "RUNEUSD": "RUNE", "RUNE": "RUNE",
    "JUPUSD": "JUP", "JUP": "JUP",
}


def _get(url: str, headers: Dict = None, timeout: int = 10) -> Optional[Dict]:
    hdrs = {"User-Agent": "delta-crypto-skills/1.0"}
    if headers:
        hdrs.update(headers)
    req = request.Request(url, headers=hdrs)
    try:
        with request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except error.HTTPError as e:
        return {"_error": f"HTTP {e.code}", "_status": e.code}
    except Exception as e:
        return {"_error": str(e), "_status": 0}


def get_coingecko_price(symbol: str) -> Optional[float]:
    cg_id = SYMBOL_TO_COINGECKO.get(symbol.upper())
    if not cg_id:
        return None
    data = _get(f"{COINGECKO}/simple/price?ids={cg_id}&vs_currencies=usd")
    if data and "_error" not in data and cg_id in data:
        return float(data[cg_id].get("usd", 0))
    return None


def get_coingecko_prices(symbols: List[str]) -> Dict[str, float]:
    if not symbols:
        return {}
    ids = []
    sym_map = {}
    for s in symbols:
        cg = SYMBOL_TO_COINGECKO.get(s.upper())
        if cg:
            ids.append(cg)
            sym_map[cg] = s
    if not ids:
        return {}
    data = _get(f"{COINGECKO}/simple/price?ids={','.join(ids)}&vs_currencies=usd")
    out = {}
    if data and "_error" not in data:
        for cg_id, px in data.items():
            sym = sym_map.get(cg_id)
            if sym and "usd" in px:
                out[sym] = float(px["usd"])
    return out


def get_cmc_price(symbol: str, api_key: str = None) -> Optional[float]:
    cmc_sym = SYMBOL_TO_CMC.get(symbol.upper())
    if not cmc_sym:
        return None
    key = api_key or os.getenv("CMC_API_KEY")
    headers = {"X-CMC_PRO_API_KEY": key} if key else {}
    data = _get(f"{CMC}/cryptocurrency/quotes/latest?symbol={cmc_sym}", headers=headers)
    if data and "_error" not in data and "data" in data and cmc_sym in data["data"]:
        return float(data["data"][cmc_sym].get("quote", {}).get("USD", {}).get("price", 0))
    return None


def get_cmc_prices(symbols: List[str], api_key: str = None) -> Dict[str, float]:
    if not symbols:
        return {}
    ids = []
    sym_map = {}
    for s in symbols:
        c = SYMBOL_TO_CMC.get(s.upper())
        if c:
            ids.append(c)
            sym_map[c] = s
    if not ids:
        return {}
    key = api_key or os.getenv("CMC_API_KEY")
    headers = {"X-CMC_PRO_API_KEY": key} if key else {}
    data = _get(f"{CMC}/cryptocurrency/quotes/latest?symbol={','.join(ids)}", headers=headers)
    out = {}
    if data and "_error" not in data and "data" in data:
        for c, info in data["data"].items():
            sym = sym_map.get(c)
            if sym:
                px = info.get("quote", {}).get("USD", {}).get("price")
                if px:
                    out[sym] = float(px)
    return out


def get_fallback_price(symbol: str, cmc_key: str = None) -> Optional[float]:
    """Try CoinGecko first, then CoinMarketCap."""
    px = get_coingecko_price(symbol)
    if px is not None:
        return px
    return get_cmc_price(symbol, cmc_key)


def get_fallback_prices(symbols: List[str], cmc_key: str = None) -> Dict[str, float]:
    """Batch fallback: CoinGecko then CoinMarketCap for missing."""
    out = {}
    remaining = list(symbols)
    if remaining:
        cg = get_coingecko_prices(remaining)
        out.update(cg)
        remaining = [s for s in remaining if s not in out]
    if remaining:
        cmc = get_cmc_prices(remaining, cmc_key)
        out.update(cmc)
    return out


def get_coingecko_market_data(symbol: str) -> Optional[Dict]:
    cg_id = SYMBOL_TO_COINGECKO.get(symbol.upper())
    if not cg_id:
        return None
    data = _get(f"{COINGECKO}/coins/{cg_id}?localization=false&tickers=false&market_data=true&community_data=false&developer_data=false&sparkline=false", timeout=15)
    if data and "_error" not in data and "market_data" in data:
        md = data["market_data"]
        return {
            "symbol": symbol,
            "price": md.get("current_price", {}).get("usd"),
            "market_cap": md.get("market_cap", {}).get("usd"),
            "volume_24h": md.get("total_volume", {}).get("usd"),
            "change_24h": md.get("price_change_24h"),
            "pct_change_24h": md.get("price_change_percentage_24h"),
            "high_24h": md.get("high_24h", {}).get("usd"),
            "low_24h": md.get("low_24h", {}).get("usd"),
            "circulating": md.get("circulating_supply"),
            "total_supply": md.get("total_supply"),
            "max_supply": md.get("max_supply"),
            "updated": data.get("last_updated"),
        }
    return None


if __name__ == "__main__":
    cfg = load_config()
    print("Config:", json.dumps(cfg, indent=2))
    client = create_client_from_config()
    print(f"\nClient: {client.base_url} ({client.environment})")
    try:
        products = client.get_products()
        perps = [p for p in products if p.get("contract_type") == "perpetual_futures"]
        print(f"Products: {len(products)}, Perps: {len(perps)}")
        print(f"First 5: {[p['symbol'] for p in perps[:5]]}")
        tickers = client.get_tickers()
        btc = next((t for t in tickers if t["symbol"] == "BTCUSD"), None)
        if btc:
            print(f"BTCUSD mark={btc.get('mark_price')}, index={btc.get('index_price')}")
    except Exception as e:
        print(f"Error: {e}")