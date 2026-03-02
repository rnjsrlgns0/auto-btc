# Project Brief - auto-btc

## Overview
Automated cryptocurrency trading platform for Binance & Upbit with modular architecture, risk management, and real-time market data processing.

## Architecture
- **3-Layer Structure**: MCP (core) → Skills (workflows) → Commands (CLI)
- **CUBIG-Plugin-Marketplace**: Standard plugin format with marketplace.json
- **Multi-Exchange**: Binance (spot/futures-ready), Upbit with unified interface
- **Real-Time**: WebSocket streaming for price/trade data

## Current Deliverables

### Phase 1+2 Complete (Core Libraries)
- 5 MCPs: market data, trading, portfolio, strategy, risk management
- 2 connectors: Binance (REST + HMAC), Upbit (REST + JWT), WebSocket manager
- 5 strategies: RSI, Bollinger Bands, DCA, Grid, SLTP
- Risk system: position limits, daily loss caps, circuit breaker

### Claude Code Integration Complete
- 6 skills with CUBIG-standard SKILL.md format
- 3 commands with workflow delegation pattern
- Plugin manifest for Claude Code discovery
- Symbol normalization (user-friendly → exchange format)

### Testing Complete
- 135 tests (100% passing)
- Unit + Integration coverage
- Mock exchange data for safe testing

## Phase 3 (Planned)
- Binance Futures support
- Advanced analytics MCP
- Backtesting framework
- Performance dashboard
- Production deployment

## Repository
- **Root**: `/Users/kownkihoon/Documents/0.Project/auto-btc/`
- **Plugin Manifest**: `.claude-plugin/marketplace.json`
- **Core Library**: `core/`
- **Claude Skills**: `plugins/crypto-trading/skills/`
- **Commands**: `plugins/crypto-trading/commands/`
- **Tests**: `tests/` (135 tests)
- **Docs**: `docs/`
