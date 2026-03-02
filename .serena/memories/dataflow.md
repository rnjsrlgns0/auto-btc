# Data Flow - auto-btc

## Current System Architecture

```
Claude Code / User Input
    ↓
Claude Code Skill (plugins/crypto-trading/skills/<name>/scripts/run.py)
    ↓
Core Library (core/)
    ├─ MCP Modules (market_data, trading, portfolio, strategy, risk)
    ├─ Strategies (RSI, Bollinger, DCA, Grid, SLTP)
    └─ Exchange Connectors (Binance, Upbit, WebSocket)
    ↓
Exchange APIs / WebSocket Streams
    ↓
Response → Formatter (if exists) → Claude Code / User
```

## Skill Execution Flow (Example: crypto-price)

```
User Input: /crypto-price BTC --interval 1h

↓

plugins/crypto-trading/skills/crypto-price/scripts/run.py
├─ Parse arguments (symbol=BTC, interval=1h)
├─ Normalize symbol (BTC → BTCUSDT for Binance)
├─ sys.path.insert 0 (5 levels up to project root)
└─ from core.mcp import MarketDataMCP

↓

core/mcp/market_data.py (MarketDataMCP)
├─ Determine exchange (DEFAULT_EXCHANGE from .env)
└─ Call BinanceConnector.get_candles(BTCUSDT, 1h)

↓

core/connectors/binance_connector.py
├─ Build request to api.binance.com/api/v3/klines
├─ Apply HMAC-SHA256 signature
├─ TokenBucketRateLimiter (1200 req/min)
└─ aiohttp async HTTP GET

↓

Binance API Response (JSON OHLCV data)

↓

Pydantic Candle model validation

↓

plugins/crypto-trading/skills/crypto-price/scripts/formatter.py
└─ Format for Claude Code display

↓

User sees formatted price data
```

## Command Workflow (Example: auto-trade)

```
User Input: /auto-trade --symbol BTC --amount 0.01

↓

plugins/crypto-trading/commands/auto-trade.md
├─ Invoke crypto-strategy
├─ Validate result with crypto-risk
└─ Execute crypto-trade if approved

↓

Each skill follows individual skill flow
└─ Combines results from multiple MCPs
```

## Order Placement Flow (crypto-trade skill)

```
User Input: /crypto-trade BTC BUY LIMIT 0.01 45000

↓

plugins/crypto-trading/skills/crypto-trade/scripts/run.py
├─ Parse: symbol=BTC, side=BUY, order_type=LIMIT, quantity=0.01, price=45000
├─ Normalize symbol → BTCUSDT
└─ from core.mcp import TradingMCP, RiskManagementMCP

↓

core/mcp/risk.py (RiskManagementMCP.validate)
├─ Check balance sufficiency
├─ Check position size limits
├─ Check daily loss limits
├─ Check circuit breaker
└─ Return validation result

↓

If validation PASSES:
    core/mcp/trading.py (TradingMCP.place_order)
    └─ Call BinanceConnector.place_order()

If validation FAILS:
    Return error reason to user

↓

core/connectors/binance_connector.py
├─ Build request to api.binance.com/api/v3/order
├─ Apply HMAC-SHA256 signature
├─ TokenBucketRateLimiter
└─ aiohttp async HTTP POST

↓

Binance API Response (Order confirmation)

↓

Pydantic Order model validation

↓

Return Order with order_id, status, filled_quantity to user
```

## Portfolio Query Flow (crypto-portfolio skill)

```
User Input: /crypto-portfolio

↓

plugins/crypto-trading/skills/crypto-portfolio/scripts/run.py
├─ Optional: parse exchange parameter
└─ from core.mcp import PortfolioMCP

↓

core/mcp/portfolio.py (PortfolioMCP.get_portfolio_summary)
├─ Determine exchange (DEFAULT_EXCHANGE or parameter)
└─ Call connector.get_account()

↓

core/connectors/binance_connector.py (or upbit_connector.py)
├─ Build request to account endpoint
├─ Apply authentication (HMAC or JWT)
├─ TokenBucketRateLimiter
└─ aiohttp async HTTP GET

↓

Exchange API Response (Account balances)

↓

Pydantic Balance + PortfolioSummary model validation

↓

plugins/crypto-trading/skills/crypto-portfolio/scripts/formatter.py
└─ Format portfolio summary for display

↓

User sees portfolio with balances and holdings
```

## Strategy Execution Flow (crypto-strategy skill)

```
User Input: /crypto-strategy --action execute --strategy-name rsi --symbol BTC

↓

plugins/crypto-trading/skills/crypto-strategy/scripts/run.py
├─ Parse: action=execute, strategy_name=rsi, symbol=BTC
├─ Normalize symbol
└─ from core.mcp import StrategyMCP

↓

core/mcp/strategy.py (StrategyMCP.execute)
├─ Get strategy from registry (BaseStrategy.__init_subclass__)
├─ Collect market data:
│   └─ MarketDataMCP.get_candles(BTC, required intervals)
├─ Call strategy.generate_signal()
└─ Return Signal (BUY/SELL/HOLD with confidence)

↓

core/strategies/rsi_strategy.py (or others)
├─ Calculate RSI from candle data
├─ Check if overbought (>70) or oversold (<30)
├─ Generate signal with confidence score
└─ Return Signal object

↓

Signal returned to user (BUY @ price X with confidence 85%)
```

## Risk Validation Flow (crypto-risk skill)

```
User Input: /crypto-risk --action check --symbol BTC --quantity 0.01

↓

plugins/crypto-trading/skills/crypto-risk/scripts/run.py
├─ Parse parameters
└─ from core.mcp import RiskManagementMCP

↓

core/mcp/risk.py (RiskManagementMCP.validate)
├─ Check 1: Balance sufficiency
│   └─ Call PortfolioMCP.get_balances()
├─ Check 2: Position size limit
│   └─ Max single position %
├─ Check 3: Daily loss limit
│   └─ Check cumulative losses today
├─ Check 4: Circuit breaker
│   └─ Check extreme volatility flags
└─ Return RiskValidationResult

↓

User sees: APPROVED or REJECTED with details
```

## WebSocket Real-Time Flow (crypto-websocket skill)

```
User Input: /crypto-websocket --action subscribe --symbol BTC --stream-type ticker

↓

plugins/crypto-trading/skills/crypto-websocket/scripts/run.py
├─ Parse: action=subscribe, symbol=BTC, stream_type=ticker
└─ from core.connectors import WebSocketManager

↓

core/connectors/websocket_manager.py (WebSocketManager)
├─ Determine exchange (DEFAULT_EXCHANGE)
├─ Open persistent WebSocket connection
│   ├─ Binance: stream.binance.com/stream?streams=btcusdt@ticker
│   └─ Upbit: api.upbit.com/websocket/v1 (POST subscribe)
├─ Maintain connection with heartbeat
└─ Route incoming messages to subscribers

↓

Real-time updates arrive
├─ Binance ticker stream: Price updates every 1 second
├─ Upbit ticker stream: Price updates as they occur
└─ Parsed into Ticker model objects

↓

User receives stream update notifications
(Connection stays open, updates arrive in real-time)
```

## Error Handling Flow

```
API Request Error
    ↓
Exchange Connector catches error
    ├─ Rate limit (429)? → TokenBucketRateLimiter backoff + retry
    ├─ Auth error (401)? → Raise AuthenticationError (no retry)
    ├─ Network error? → Retry with exponential backoff
    └─ Other error? → Parse exchange error message
    ↓
Final failure? 
    ↓
Propagate to skill script
    ↓
Display error message to user with recommendation
```

## Symbol Normalization Logic

```
User Symbol Input (BTC, ETH, SOL)
    ↓
Load DEFAULT_EXCHANGE from .env
    ↓
For Binance:
    BTC → BTCUSDT, ETH → ETHUSDT, SOL → SOLUSDT
    ↓
For Upbit:
    BTC → BTC/KRW, ETH → ETH/KRW, SOL → SOL/KRW
    ↓
Pass normalized symbol to connector
```

## Data Model Validation Pipeline

```
Exchange API Response (JSON)
    ↓
Pydantic model validation
    ├─ Type checking
    ├─ Range validation
    └─ Required field checking
    ↓
Valid Python object
    ↓
MCP processing
    ├─ Business logic
    ├─ Aggregation
    └─ Transformation
    ↓
Skill processing
    ├─ Formatting
    └─ Presentation
    ↓
Optional formatter.py
    └─ CLI-friendly output
    ↓
User output
```

## Multi-Exchange Coordination

```
User requests balances (exchange not specified)
    ↓
Load DEFAULT_EXCHANGE from .env
    ↓
ExchangeConnector factory
    ├─ If Binance: instantiate BinanceConnector
    ├─ If Upbit: instantiate UpbitConnector
    └─ Use unified interface (get_balances, place_order, etc.)
    ↓
Call API with exchange-specific auth
    ├─ Binance: HMAC-SHA256 signature
    └─ Upbit: JWT token
    ↓
Return normalized data to MCP
```

## Last Updated
2026-03-01
