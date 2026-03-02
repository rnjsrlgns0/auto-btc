# Active Context - auto-btc Project

## Current Status
- **Date**: 2026-03-01
- **Status**: CUBIG-Plugin-Marketplace structure implementation complete
- **Next Phase**: Phase 3 (Binance Futures, Advanced Analytics, Backtesting)

## Project Structure (Current)
```
auto-btc/
├── .claude-plugin/marketplace.json      # CUBIG plugin manifest
├── core/                                # Phase 1+2 core library
│   ├── connectors/                      # Binance, Upbit, WebSocket
│   ├── mcp/                             # 5 MCPs (market_data, trading, portfolio, strategy, risk)
│   ├── models/                          # 7 model files, 20+ Pydantic classes
│   ├── strategies/                      # 5 strategies (RSI, Bollinger, DCA, Grid, SLTP)
│   ├── skills/                          # Core workflow logic
│   └── config.py, connector.py, symbol.py, auto_trade.py
├── plugins/crypto-trading/
│   ├── skills/                          # 6 skills (price, portfolio, trade, strategy, risk, websocket)
│   └── commands/                        # 3 commands (auto-trade, daily-report, risk-overview)
├── tests/                               # 135 tests (all passing)
└── docs/                                # Architecture & API research
```

## Key Implementations Complete

### MCPs (5 modules)
- **MarketDataMCP**: ticker, candles, orderbook, trades, exchange_info
- **TradingMCP**: place_order, cancel_order, get_open_orders, place_oco
- **PortfolioMCP**: get_balances, get_portfolio_summary, get_trade_history
- **StrategyMCP**: RSI, Bollinger Bands, DCA, Grid, SLTP strategies
- **RiskManagementMCP**: validation, position sizing, circuit breaker

### Exchange Connectors (2 + WebSocket)
- **BinanceConnector**: REST API (spot), HMAC-SHA256 auth, 1200 req/min rate limit
- **UpbitConnector**: REST API, JWT auth, 30 req/sec rate limit
- **WebSocketManager**: Binance + Upbit real-time streams

### Skills (6 total)
1. **crypto-price** - Market data queries (ticker, candles)
2. **crypto-portfolio** - Balance & portfolio tracking
3. **crypto-trade** - Order execution & management
4. **crypto-strategy** - Strategy execution with signals
5. **crypto-risk** - Risk validation & status
6. **crypto-websocket** - Real-time stream management

### Commands (3 total)
1. **auto-trade** - Strategy → Risk validation → Order execution
2. **daily-report** - Price snapshot + portfolio summary
3. **risk-overview** - Strategy status + risk assessment

### Test Status
- **Total Tests**: 135 (all passing)
- **Coverage**: MCPs, Connectors, Strategies, Skills, Commands, Integration

## Recent Work
- Completed CUBIG-Plugin-Marketplace structure reorganization
- All SKILL.md files updated to CUBIG standard format
- All command files use skill delegation pattern
- Plugin manifest (.claude-plugin/marketplace.json) created
- sys.path calculations fixed for proper import paths

## Next Phase (Phase 3)
- Binance Futures implementation
- Advanced Analytics MCP
- Backtesting framework
- Performance dashboard
- Production deployment preparation
