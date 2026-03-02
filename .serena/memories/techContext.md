# Technical Context - auto-btc

## Technology Stack
- **Language**: Python 3.12
- **Async**: asyncio + aiohttp (direct REST API, no libraries)
- **Validation**: Pydantic v2
- **Logging**: structlog
- **Package Manager**: UV
- **Plugin Format**: CUBIG-Plugin-Marketplace

## Architecture Patterns

### 3-Layer Design
1. **MCP Layer** (core/mcp/): Business logic MCPs
2. **Skills Layer** (plugins/crypto-trading/skills/): Claude Code integrations
3. **Commands Layer** (plugins/crypto-trading/commands/): Workflows combining skills

### Abstractions
- **ExchangeConnector**: Base class for Binance, Upbit implementations
- **BaseStrategy**: Registry pattern with `__init_subclass__` for dynamic loading

## Exchange Integration

### Binance Spot
- **API**: api.binance.com/api/v3/
- **Auth**: HMAC-SHA256 signature
- **Rate**: 1200 req/min (TokenBucketRateLimiter)
- **Features**: Spot trading, OCO orders, full market data
- **WebSocket**: stream.binance.com (ticker, depth, trades, klines)

### Upbit
- **API**: api.upbit.com/v1/
- **Auth**: JWT (HMAC-SHA256 with canonical query string)
- **Rate**: 30 req/sec
- **Features**: Spot trading (no native OCO, use software simulation)
- **WebSocket**: api.upbit.com/websocket/v1 (secure WSS)

## Core Implementations

### MCPs (5 modules, core/mcp/)
1. **market_data.py**: ticker, candles, orderbook, trades, exchange_info
2. **trading.py**: place_order, cancel_order, get_open_orders, place_oco, validation
3. **portfolio.py**: get_balances, get_portfolio_summary, get_trade_history
4. **strategy.py**: strategy CRUD, execute, signal generation
5. **risk.py**: order validation, position sizing, circuit breaker, kill switch

### Connectors (3, core/connectors/)
1. **binance_connector.py**: REST + HMAC-SHA256
2. **upbit_connector.py**: REST + JWT
3. **websocket_manager.py**: Binance + Upbit real-time streams

### Strategies (5, core/strategies/)
1. **rsi_strategy.py**: Relative Strength Index (overbought/oversold)
2. **bollinger_strategy.py**: Bollinger Bands (support/resistance)
3. **dca_strategy.py**: Dollar-Cost Averaging (accumulation)
4. **grid_strategy.py**: Grid trading (ranging markets)
5. **sltp_strategy.py**: Stop-Loss/Take-Profit (risk-reward)

### Data Models (7 files, 20+ classes, core/models/)
- **market.py**: Ticker, Candle, OrderBook, Trade, ExchangeInfo
- **trading.py**: Order, OrderStatus
- **portfolio.py**: Balance, PortfolioSummary
- **strategy.py**: Strategy, Signal, StrategySignal
- **risk.py**: RiskState, RiskLimit
- **enums.py**: OrderSide, OrderType, OrderStatus, etc.
- **futures.py**: (Phase 3 placeholder)

## Skills Structure (6 total, plugins/crypto-trading/skills/)

Each skill: `SKILL.md` + `scripts/run.py` + optional `scripts/formatter.py`

**SKILL.md Format** (CUBIG standard):
```
# Skill Name
Description

## Input Arguments
- $ARGUMENTS

## Model Requirements
- model: [type]

## Allowed Tools
- [tools]

## Output Format
[description]
```

**Skills**:
1. **crypto-price**: Market data (ticker, candles) → MarketDataMCP
2. **crypto-portfolio**: Balances & trades → PortfolioMCP
3. **crypto-trade**: Order execution (BUY/SELL) → TradingMCP + RiskManagementMCP
4. **crypto-strategy**: Strategy management → StrategyMCP
5. **crypto-risk**: Risk validation & status → RiskManagementMCP
6. **crypto-websocket**: Stream subscriptions → WebSocketManager

## Commands (3 total, plugins/crypto-trading/commands/)

Markdown workflow files using skill delegation pattern:
1. **auto-trade.md**: Strategy → Risk → Trade workflow
2. **daily-report.md**: Price + Portfolio workflow
3. **risk-overview.md**: Strategy + Risk + Portfolio workflow

## Plugin Manifest (.claude-plugin/marketplace.json)

CUBIG-Plugin-Marketplace format with:
- Single "crypto-trading" plugin
- 6 skills declarations
- 3 command declarations

## Symbol Handling

**Normalization** (automatic in skills/scripts/run.py):
- User input: BTC, ETH, SOL (user-friendly)
- Binance: BTC → BTCUSDT, ETH → ETHUSDT
- Upbit: BTC → BTC/KRW, ETH → ETH/KRW
- DEFAULT_EXCHANGE env var for fallback

## Environment Config (.env)

```
BINANCE_API_KEY=...
BINANCE_SECRET_KEY=...
UPBIT_API_KEY=...
UPBIT_SECRET_KEY=...
DEFAULT_EXCHANGE=binance
PORTFOLIO=BTC,ETH,SOL
WATCHING_DEFI=UNISWAP,AAVE
WATCHING_L2=ARB,OP
```

## Risk Management Features

- **Balance validation**: Check available balance before orders
- **Position limits**: Max position size constraints
- **Daily loss caps**: Stop trading after daily loss threshold
- **Circuit breaker**: Halt trading on extreme market conditions
- **Kill switch**: Emergency stop mechanism
- **Duplicate prevention**: Avoid redundant orders
- **Rate limiting**: TokenBucketRateLimiter per exchange

## Testing

- **Framework**: pytest
- **Total**: 135 tests (100% passing)
- **Coverage**: MCPs, Connectors, Strategies, Skills, Commands, Integration
- **Approach**: Mock exchange data, no live trading in tests

## sys.path Resolution

**Location**: `plugins/crypto-trading/skills/<name>/scripts/run.py`

**Relative Path**: `[\"..\",\"..\",\"..\",\"..\",\"..\"]` (5 levels)

**Target**: Project root `/auto-btc/`

**Import**: `from core.mcp import ...` or `from core.models import ...`

## Last Updated
2026-03-01
