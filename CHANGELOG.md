# Changelog

All notable changes to this project will be documented in this format.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Initial release of 11 crypto trading skills for Delta Exchange
- `crypto-scanner` - Perpetual futures scanner with session breakouts
- `crypto-news` - Crypto headlines + on-chain whale alerts + funding alerts
- `crypto-entry` - Session range breakout entry timer
- `crypto-exit` - Stop/target planner with funding cost estimation
- `crypto-timemachine` - 10k Monte Carlo replays + historical backtest
- `crypto-budget` - Position sizing with leverage-aware margin
- `crypto-risk` - 24h rolling risk gate with fingerprint verification
- `crypto-broker` - Delta Exchange order execution (testnet/mainnet)
- `crypto-alerts` - 24/7 price/stop/target/funding/session alerts
- `crypto-analyst` - On-chain metrics (DefiLlama, CoinGecko, unlocks)
- `crypto-whales` - ERC-20 whale transfers + Delta OI tracking
- `delta_client.py` - Shared Delta Exchange REST API client
- Complete configuration system (`trader/config.example.json`)
- Whale address labeling system (`trader/whale-addresses.example.json`)
- GitHub Actions CI workflow (syntax, security, markdown)
- Full documentation (README, CONTRIBUTING, LICENSE)

### Safety
- Paper trading default on all skills
- Three-gate order execution (risk + user yes + Claude Allow)
- API keys only in config (gitignored)
- Exits never blocked by risk limits
- All free data marked as unofficial/delayed

## [1.0.0] - 2024-12-07

Initial public release.