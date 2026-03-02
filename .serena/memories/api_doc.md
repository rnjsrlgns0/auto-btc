# API Documentation - auto-btc

## Skills Quick Reference

### 1. crypto-price
**Purpose**: Query market prices and candles
**Input**: symbol (BTC, ETH, etc.), interval (1m, 5m, 1h, 1d), days
**Output**: Formatted price data, OHLCV candles
**Uses**: MarketDataMCP (get_ticker, get_candles)
**Example**: `/crypto-price BTC --interval 1h --days 7`

### 2. crypto-portfolio
**Purpose**: View account balances and trades
**Input**: exchange (optional: binance/upbit)
**Output**: Formatted portfolio summary, balances, P&L
**Uses**: PortfolioMCP (get_balances, get_portfolio_summary, get_trade_history)
**Example**: `/crypto-portfolio`

### 3. crypto-trade
**Purpose**: Execute orders
**Input**: symbol, side (BUY/SELL), order_type (LIMIT/MARKET), quantity, price (limit only)
**Output**: Order confirmation with order_id, status, filled_quantity
**Uses**: TradingMCP + RiskManagementMCP (validation)
**Example**: `/crypto-trade BTC BUY LIMIT 0.01 45000`
**Note**: Disabled for model invocation (user-only)

### 4. crypto-strategy
**Purpose**: Execute trading strategies
**Input**: action (execute/list), strategy_name (rsi/bollinger/dca/grid/sltp), symbol, parameters
**Output**: Strategy signal (BUY/SELL/HOLD) with confidence score
**Uses**: StrategyMCP (strategy registry, signal generation)
**Example**: `/crypto-strategy --action execute --strategy-name rsi --symbol BTC --period 14`

### 5. crypto-risk
**Purpose**: Risk management and validation
**Input**: action (check/status/set_limit), parameters
**Output**: Risk status, validation results, risk metrics
**Uses**: RiskManagementMCP (validation, position sizing)
**Example**: `/crypto-risk --action status`

### 6. crypto-websocket
**Purpose**: Real-time market stream management
**Input**: action (subscribe/unsubscribe), symbol, stream_type (ticker/depth/trades/klines)
**Output**: Stream status, real-time updates
**Uses**: WebSocketManager (Binance + Upbit streams)
**Example**: `/crypto-websocket --action subscribe --symbol BTC --stream-type ticker`

## Commands Quick Reference

### 1. auto-trade
**Workflow**: crypto-strategy → crypto-risk → crypto-trade
**Purpose**: Complete automated trading workflow
**Input**: symbol, strategy, amount/quantity
**Output**: Strategy signal + Risk validation + Order result

### 2. daily-report
**Workflow**: crypto-price + crypto-portfolio
**Purpose**: Daily market snapshot + portfolio summary
**Input**: optional symbol filter
**Output**: Current prices + Portfolio summary with P&L

### 3. risk-overview
**Workflow**: crypto-strategy + crypto-risk + crypto-portfolio
**Purpose**: Risk assessment with active positions
**Input**: strategy filter (optional)
**Output**: Active strategies + Risk status + Portfolio impact

## MCP Module Functions

### MarketDataMCP
- `get_ticker(symbol)` → Ticker
- `get_candles(symbol, interval, limit)` → List[Candle]
- `get_orderbook(symbol, limit)` → OrderBook
- `get_trades(symbol, limit)` → List[Trade]
- `get_exchange_info(symbol)` → ExchangeInfo

### TradingMCP
- `place_order(symbol, side, order_type, quantity, price)` → Order
- `cancel_order(symbol, order_id)` → Order
- `get_open_orders(symbol)` → List[Order]
- `cancel_all(symbol)` → List[Order]
- `place_oco(symbol, side, quantity, price, stop_price, stop_limit_price)` → Order (Binance only)

### PortfolioMCP
- `get_balances()` → List[Balance]
- `get_portfolio_summary()` → PortfolioSummary
- `get_trade_history(symbol, limit)` → List[Trade]

### StrategyMCP
- `execute(strategy_name, symbol, parameters)` → Signal
- `list_strategies()` → List[str]
- `get_strategy_info(strategy_name)` → StrategyInfo

### RiskManagementMCP
- `validate(order)` → ValidationResult
- `get_risk_status()` → RiskStatus
- `set_position_limit(symbol, limit)`
- `set_daily_loss_limit(limit)`
- `check_circuit_breaker(symbol)` → bool

## Exchange API Details

### Binance Spot
**Base URL**: api.binance.com/api/v3/
**Auth**: HMAC-SHA256 signature
**Rate**: 1200 req/min
**WebSocket**: stream.binance.com (ticker, depth, trades, klines)

**Key Endpoints**:
- `GET /ticker/price` - Last price
- `GET /klines` - Candlestick data
- `GET /depth` - Order book
- `POST /order` - Place order
- `DELETE /order` - Cancel order
- `GET /openOrders` - Open orders
- `POST /order/oco` - OCO order

### Upbit
**Base URL**: api.upbit.com/v1/
**Auth**: JWT (HMAC-SHA256 signature)
**Rate**: 30 req/sec
**WebSocket**: api.upbit.com/websocket/v1 (secure WSS)

**Key Endpoints**:
- `GET /ticker` - Ticker info
- `GET /candles/minutes/{n}` - Candle data (1,5,15,30,60,240)
- `GET /orderbook` - Order book
- `POST /orders` - Place order
- `DELETE /orders/{uuid}` - Cancel order
- `GET /orders` - Order list
- `GET /accounts` - Balances

## Data Models Summary

### Market Data
- **Ticker**: symbol, last_price, bid_price, ask_price, volume_24h, change_24h, high_24h, low_24h
- **Candle**: open_time, open, high, low, close, volume
- **OrderBook**: symbol, timestamp, bids[], asks[]
- **Trade**: id, symbol, price, quantity, timestamp, buyer_is_maker
- **ExchangeInfo**: symbol, base_asset, quote_asset, status, precision, filters, fees

### Trading
- **Order**: order_id, symbol, side, order_type, quantity, price, status, filled_quantity, timestamp
- **OrderSide**: BUY, SELL
- **OrderType**: LIMIT, MARKET
- **TimeInForce**: GTC (Good Till Cancel), IOC (Immediate Or Cancel), FOK (Fill Or Kill)

### Portfolio
- **Balance**: asset, free, locked, total
- **PortfolioSummary**: total_btc, total_usdt, timestamp, holdings[]

### Strategy
- **Signal**: signal (BUY/SELL/HOLD), confidence, entry_price, exit_price, stop_loss
- **StrategySignal**: strategy_name, symbol, signal, confidence, reasoning

### Risk
- **RiskState**: status (ACTIVE/PAUSED/HALTED), daily_loss, position_count, circuit_breaker
- **RiskLimit**: max_position_size, max_daily_loss, max_open_orders, position_limit

## Symbol Normalization

**Automatic in skill scripts**:
- Input: BTC, ETH, SOL (user-friendly)
- Binance: BTC → BTCUSDT, ETH → ETHUSDT
- Upbit: BTC → BTC/KRW, ETH → ETH/KRW
- Determined by: DEFAULT_EXCHANGE environment variable

## Configuration (.env)

```
# Exchange credentials
BINANCE_API_KEY=...
BINANCE_SECRET_KEY=...
UPBIT_API_KEY=...
UPBIT_SECRET_KEY=...

# Default exchange for symbol resolution
DEFAULT_EXCHANGE=binance

# Portfolio tracking
PORTFOLIO=BTC,ETH,SOL
WATCHING_DEFI=UNISWAP,AAVE
WATCHING_L2=ARB,OP

# Risk management
MAX_POSITION_SIZE=0.1
MAX_DAILY_LOSS=100
```

## Error Responses

All errors include:
- Error code
- Error message
- Recommendation (where applicable)

Common errors:
- `INSUFFICIENT_BALANCE`: Not enough balance for order
- `INVALID_ORDER`: Invalid order parameters
- `RATE_LIMIT`: Rate limit exceeded (automatic retry)
- `AUTH_ERROR`: Authentication failed
- `NETWORK_ERROR`: Connection issue (automatic retry)

## Last Updated
2026-03-01
