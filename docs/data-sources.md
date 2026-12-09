# Data Sources for Crypto Trading Skills

Alternative data providers when Delta Exchange or DefiLlama data is limited.

## Quick Reference Table

| Platform | Base URL | Keyless Access | Rate Limits | Primary Use |
|----------|----------|----------------|-------------|-------------|
| **CoinGecko** | `https://api.coingecko.com/api/v3` | ✅ Yes | Rate-limited; also `https://api.geckoterminal.com/api/v2` for on-chain DEX data | Price, market cap, volume, circulating supply, FDV,ATH/ATL, 24h/7d/30d changes, coin details |
| **CoinMarketCap** | `https://pro-api.coinmarketcap.com/public-api` | ✅ Yes (keyless routes) | Supported keyless routes | Price, market cap, volume, 24h change |
| **CoinPaprika** | `https://api.coinpaprika.com/v1` | ✅ Yes | Up to 20,000 calls/month per IP | Price, market cap, supply, descriptions |
| **CoinAPI** | `https://rest.coinapi.io/v1` | ❌ No (requires key) | Free/Paid tiers | Historical prices, forex, metadata |
| **DEX Screener** | `https://api.dexscreener.com` | ✅ Yes (all public) | 60–300 requests/min | Pair prices, volume, 24h change, pair details |

## Quick Test Endpoints

### CoinGecko
```bash
curl -s "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd"
```

### CoinPaprika
```bash
curl -s "https://api.coinpaprika.com/v1/tickers/btc-bitcoin"
```

### DEX Screener
```bash
curl -s "https://api.dexscreener.com/latest/price/btc-usd"
```

## Integration Notes for Skills

### CoinGecko in `crypto-analyst`
- Use `get_coingecko_data()` for price, market cap, volume
- `circulating_supply` and `max_supply` for FDV calculation
- `price_change_percentage_24h`, `7d`, `30d` for momentum
- Keyless access with rate limiting (polish with retry logic)

### CoinMarketCap Alternative
- Use `https://pro-api.coinmarketcap.com/public-api` for keyless routes
- Good for market cap rankings and volume data
- Requires proper User-Agent header

### CoinPaprika Alternative
- 20,000 calls/month free tier
- Good for supplementary price data
- Simple JSON format, easy to parse

### DEX Screener Alternative
- Excellent for DEX pair prices (UNI/USDC, SOL/USDC, etc.)
- Good for 24h volume and price change
- Can supplement Delta Exchange mark prices

## Migration Path

If Delta Exchange data is unavailable or outdated:

1. **Price data**: Use CoinGecko `simple/price` or DEX Screener
2. **Market cap/supply**: Use CoinGecko or CoinPaprika
3. **Volume data**: Use DEX Screener or CoinGecko
4. **Historical data**: CoinAPI has historical endpoints (requires key)

## Recommendation

**Primary**: Delta Exchange (for trading skills) + CoinGecko (for fundamentals)
**Secondary**: CoinPaprika (supplementary price data)
**Tertiary**: CoinMarketCap, CoinAPI (key required), DEX Screener (DEX pairs)

All these can be integrated into the `crypto-analyst` skill by adding new fetch functions following the pattern in `metrics.py`.
