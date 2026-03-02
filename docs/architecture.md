# Crypto Auto-Trading System Architecture

> 작성일: 2026-03-01
> 버전: 1.1 (추가 마켓 데이터, 안전장치, 전략 유연성 반영)

---

## 목차

1. [시스템 개요](#1-시스템-개요)
2. [MCP 모듈 설계](#2-mcp-모듈-설계)
3. [스킬 설계](#3-스킬-설계)
4. [커맨드 설계](#4-커맨드-설계)
5. [데이터 모델](#5-데이터-모델)
6. [기술 스택](#6-기술-스택)
7. [디렉토리 구조](#7-디렉토리-구조)
8. [구현 우선순위](#8-구현-우선순위)

---

## 1. 시스템 개요

### 1.1 전체 아키텍처 다이어그램

```
                        +--------------------------+
                        |       Commands Layer     |
                        |  /crypto-trade           |
                        |  /crypto-portfolio       |
                        |  /crypto-strategy        |
                        |  /crypto-market          |
                        |  /crypto-backtest        |
                        |  /crypto-risk            |
                        +------------+-------------+
                                     |
                        +------------v-------------+
                        |       Skills Layer       |
                        |  auto-trade              |
                        |  portfolio-report        |
                        |  strategy-backtest       |
                        |  rebalance               |
                        |  market-scan             |
                        |  risk-check              |
                        +------------+-------------+
                                     |
         +---------------------------+---------------------------+
         |               |               |               |       |
+--------v-----+ +-------v------+ +------v-------+ +----v-----+ |
| Exchange     | | Market Data  | | Trading      | | Strategy | |
| Connector MCP| | MCP          | | MCP          | | MCP      | |
+--------------+ +--------------+ +--------------+ +----------+ |
         |               |               |                       |
+--------v-----+ +-------v------+ +------v-------+ +----------+ |
| Futures MCP  | | Portfolio MCP| | Risk Mgmt MCP| | External | |
| (Binance)    | |              | | + Safety     | | Data MCP | |
+--------------+ +--------------+ +--------------+ +----------+ |
         |               |               |                       |
+--------v---------------v---------------v-----------------------v--+
|                    Common Interface Layer                          |
|              ExchangeConnector (Abstract Base)                    |
+-------------------+----------------------------+------------------+
                    |                            |
          +---------v----------+       +---------v----------+
          | BinanceConnector   |       | UpbitConnector      |
          | - REST (Spot/Fut.) |       | - REST              |
          | - WebSocket        |       | - WebSocket         |
          | - HMAC-SHA256 Auth |       | - JWT (HS512) Auth  |
          +--------------------+       +---------------------+
                    |                            |
          +---------v----------+       +---------v----------+
          | Binance API        |       | Upbit API           |
          | api.binance.com    |       | api.upbit.com       |
          | fapi.binance.com   |       | wss://api.upbit.com |
          +--------------------+       +---------------------+
```

### 1.2 핵심 설계 원칙

| 원칙 | 설명 |
|------|------|
| **공통 인터페이스 추상화** | `ExchangeConnector` 추상 클래스를 통해 거래소별 구현을 숨기고, 상위 레이어에서 거래소를 동일하게 다룸 |
| **3-계층 구조** | MCP(개별 기능) -> Skill(워크플로우) -> Command(사용자 인터페이스)로 책임 분리 |
| **모듈성** | 각 MCP는 독립적으로 동작하며, 다른 MCP에 대한 직접 의존 없이 인터페이스를 통해 소통 |
| **확장성** | 새 거래소 추가 시 `ExchangeConnector` 구현체만 추가, 새 전략 추가 시 `BaseStrategy` 상속만 필요 |
| **안전성** | 모든 주문 전 리스크 체크 필수, 충전/출금/송금 기능 완전 제외 |
| **비동기 우선** | asyncio 기반 비동기 처리로 WebSocket 실시간 데이터와 REST API 호출을 효율적으로 관리 |

### 1.3 제외 범위

- 충전(Deposit), 출금(Withdrawal), 송금(Transfer) 기능 일체
- 보유 자산 기반 트레이딩만 지원

---

## 2. MCP 모듈 설계

### 2.1 Exchange Connector MCP (거래소 연결)

거래소별 REST/WebSocket 연결과 인증을 담당하는 최하위 계층.

#### 공통 인터페이스: `ExchangeConnector`

```python
class ExchangeConnector(ABC):
    """거래소 연결 추상 인터페이스"""

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def disconnect(self) -> None: ...

    @abstractmethod
    async def request(self, method: str, endpoint: str, params: dict) -> dict: ...

    @abstractmethod
    async def subscribe(self, channels: list[str], callback: Callable) -> None: ...

    @abstractmethod
    async def unsubscribe(self, channels: list[str]) -> None: ...
```

#### Tool: `connect_exchange`

| 항목 | 내용 |
|------|------|
| **설명** | 거래소 연결 초기화 및 인증 |
| **파라미터** | `exchange: str` ("binance" / "upbit"), `market_type: str` ("spot" / "futures") |
| **반환값** | `{"status": "connected", "exchange": str, "market_type": str}` |

#### Tool: `disconnect_exchange`

| 항목 | 내용 |
|------|------|
| **설명** | 거래소 연결 해제 |
| **파라미터** | `exchange: str` |
| **반환값** | `{"status": "disconnected", "exchange": str}` |

#### Binance Connector 세부사항

- **인증**: HMAC-SHA256 서명 (API Key + Secret Key)
- **Spot Base URL**: `https://api.binance.com/api/v3/`
- **Futures Base URL**: `https://fapi.binance.com/fapi/v1/`
- **WebSocket**: `wss://stream.binance.com:9443` (Spot), `wss://fstream.binance.com` (Futures)
- **Rate Limit**: IP Weight 6,000/분, 주문 10회/10초

#### Upbit Connector 세부사항

- **인증**: JWT (HS512), 파라미터 있는 요청은 query_hash(SHA512) 포함
- **Base URL**: `https://api.upbit.com/v1/`
- **WebSocket**: `wss://api.upbit.com/websocket/v1`
- **Rate Limit**: 시세 10회/초, 주문 8회/초

---

### 2.2 Market Data MCP (시장 데이터)

시장 데이터 조회를 양 거래소에 대해 통합된 인터페이스로 제공.

#### Tool: `get_ticker`

| 항목 | 내용 |
|------|------|
| **설명** | 현재가 조회 |
| **파라미터** | `exchange: str`, `symbol: str` (예: "BTC/USDT", "BTC/KRW"), `symbols: list[str]` (선택, 복수 조회) |
| **반환값** | `Ticker` 객체 (price, volume, change_rate, bid, ask, timestamp) |
| **Binance 매핑** | `GET /api/v3/ticker/price` + `GET /api/v3/ticker/24hr` |
| **Upbit 매핑** | `GET /v1/ticker` |

#### Tool: `get_candles`

| 항목 | 내용 |
|------|------|
| **설명** | OHLCV 캔들 데이터 조회 |
| **파라미터** | `exchange: str`, `symbol: str`, `interval: str` ("1m","5m","15m","1h","4h","1d","1w"), `limit: int` (기본: 200), `start_time: datetime` (선택), `end_time: datetime` (선택) |
| **반환값** | `list[Candle]` (open, high, low, close, volume, timestamp) |
| **Binance 매핑** | `GET /api/v3/klines` |
| **Upbit 매핑** | `GET /v1/candles/minutes/{unit}`, `GET /v1/candles/days` 등 |

**Interval 매핑:**

| 통합 | Binance | Upbit |
|------|---------|-------|
| 1m | 1m | minute1 |
| 3m | 3m | minute3 |
| 5m | 5m | minute5 |
| 15m | 15m | minute15 |
| 30m | 30m | minute30 |
| 1h | 1h | minute60 |
| 4h | 4h | minute240 |
| 1d | 1d | day |
| 1w | 1w | week |
| 1M | 1M | month |

#### Tool: `get_orderbook`

| 항목 | 내용 |
|------|------|
| **설명** | 호가(매수/매도 주문 대기) 조회 |
| **파라미터** | `exchange: str`, `symbol: str`, `limit: int` (기본: 20) |
| **반환값** | `OrderBook` 객체 (bids, asks, timestamp) |
| **Binance 매핑** | `GET /api/v3/depth` |
| **Upbit 매핑** | `GET /v1/orderbook` |

#### Tool: `get_trades`

| 항목 | 내용 |
|------|------|
| **설명** | 최근 체결 내역 조회 |
| **파라미터** | `exchange: str`, `symbol: str`, `limit: int` (기본: 100) |
| **반환값** | `list[Trade]` (price, quantity, side, timestamp) |
| **Binance 매핑** | `GET /api/v3/trades` |
| **Upbit 매핑** | `GET /v1/trades/ticks` |

#### Tool: `subscribe_realtime`

| 항목 | 내용 |
|------|------|
| **설명** | WebSocket 실시간 데이터 구독 |
| **파라미터** | `exchange: str`, `symbol: str`, `channels: list[str]` ("ticker", "kline", "orderbook", "trade"), `interval: str` (kline일 때만, 예: "1m") |
| **반환값** | `{"subscription_id": str, "channels": list[str]}` |
| **Binance 매핑** | `wss://stream.binance.com:9443/ws/{stream}` (예: `btcusdt@kline_1m`, `btcusdt@depth20`) |
| **Upbit 매핑** | `wss://api.upbit.com/websocket/v1` (type: ticker/orderbook/trade) |

#### Tool: `unsubscribe_realtime`

| 항목 | 내용 |
|------|------|
| **설명** | WebSocket 구독 해제 |
| **파라미터** | `subscription_id: str` |
| **반환값** | `{"status": "unsubscribed"}` |

#### Tool: `get_exchange_info`

| 항목 | 내용 |
|------|------|
| **설명** | 거래쌍 정보 조회 (최소 주문량, 가격 필터, 호가 단위 등) |
| **파라미터** | `exchange: str`, `symbol: str` (선택, 미지정시 전체) |
| **반환값** | `ExchangeInfo` (symbol, base_asset, quote_asset, min_qty, max_qty, step_size, tick_size, min_notional) |
| **Binance 매핑** | `GET /api/v3/exchangeInfo` -> symbols[].filters |
| **Upbit 매핑** | `GET /v1/market/all` + 주문 시 에러 기반 추론 |

#### Tool: `get_aggregate_trades`

| 항목 | 내용 |
|------|------|
| **설명** | 집계 체결 데이터 조회 (Taker 방향 분석 포함) |
| **파라미터** | `exchange: str`, `symbol: str`, `limit: int` (기본: 500), `start_time: datetime` (선택), `end_time: datetime` (선택) |
| **반환값** | `list[AggregateTrade]` (price, quantity, is_buyer_maker, timestamp) |
| **Binance 매핑** | `GET /api/v3/aggTrades` |
| **Upbit 매핑** | `GET /v1/trades/ticks` (sequential_id 기반 집계) |

#### Tool: `get_rolling_stats`

| 항목 | 내용 |
|------|------|
| **설명** | Rolling Window 통계 조회 (1h/4h 등 윈도우별 가격/거래량 통계) |
| **파라미터** | `exchange: str`, `symbol: str`, `window: str` ("1h"/"4h"/"1d") |
| **반환값** | `RollingStats` (open, high, low, close, volume, quote_volume, count, weighted_avg_price) |
| **Binance 매핑** | `GET /api/v3/ticker` (windowSize 파라미터) |
| **Upbit 매핑** | 캔들 데이터 기반 자체 계산 |

#### Tool: `get_market_warnings`

| 항목 | 내용 |
|------|------|
| **설명** | 유의종목/이벤트 정보 조회 (투자 주의 종목 경고) |
| **파라미터** | `exchange: str`, `symbol: str` (선택, 미지정시 전체) |
| **반환값** | `list[MarketWarning]` (symbol, warning_type, description, timestamp) |
| **Binance 매핑** | 해당 없음 (별도 공지 기반) |
| **Upbit 매핑** | `GET /v1/market/all` -> market_warning, market_event 필드 |

---

### 2.3 Trading MCP (주문 관리)

현물 주문 생성/취소/조회를 양 거래소에 대해 통합 제공.

#### Tool: `place_order`

| 항목 | 내용 |
|------|------|
| **설명** | 주문 생성 (시장가/지정가) |
| **파라미터** | `exchange: str`, `symbol: str`, `side: str` ("buy"/"sell"), `order_type: str` ("market"/"limit"), `quantity: float` (선택), `price: float` (limit일 때 필수), `quote_amount: float` (선택, 시장가 금액 기준 매수) |
| **반환값** | `Order` 객체 |
| **Binance 매핑** | `POST /api/v3/order` (type: MARKET/LIMIT, side: BUY/SELL) |
| **Upbit 매핑** | `POST /v1/orders` (ord_type: market/limit/price, side: bid/ask) |

**거래소별 주문 유형 매핑:**

| 통합 | Binance | Upbit |
|------|---------|-------|
| market buy (수량) | type=MARKET, quantity | ord_type=market 미지원 -> ord_type=price, price=총액 |
| market buy (금액) | type=MARKET, quoteOrderQty | ord_type=price, side=bid, price=총액 |
| market sell | type=MARKET, side=SELL | ord_type=market, side=ask |
| limit buy | type=LIMIT, timeInForce=GTC | ord_type=limit, side=bid |
| limit sell | type=LIMIT, timeInForce=GTC | ord_type=limit, side=ask |

#### Tool: `cancel_order`

| 항목 | 내용 |
|------|------|
| **설명** | 주문 취소 |
| **파라미터** | `exchange: str`, `symbol: str`, `order_id: str` |
| **반환값** | `Order` 객체 (취소된 주문 정보) |
| **Binance 매핑** | `DELETE /api/v3/order` |
| **Upbit 매핑** | `DELETE /v1/orders/{order_id}` |

#### Tool: `get_order`

| 항목 | 내용 |
|------|------|
| **설명** | 개별 주문 상태 조회 |
| **파라미터** | `exchange: str`, `symbol: str`, `order_id: str` |
| **반환값** | `Order` 객체 |
| **Binance 매핑** | `GET /api/v3/order` |
| **Upbit 매핑** | `GET /v1/orders/{order_id}` |

#### Tool: `get_open_orders`

| 항목 | 내용 |
|------|------|
| **설명** | 미체결 주문 목록 조회 |
| **파라미터** | `exchange: str`, `symbol: str` (선택, 미지정시 전체) |
| **반환값** | `list[Order]` |
| **Binance 매핑** | `GET /api/v3/openOrders` |
| **Upbit 매핑** | `GET /v1/orders/open` |

#### Tool: `place_oco_order`

| 항목 | 내용 |
|------|------|
| **설명** | OCO 주문 생성 (이익실현 + 손절을 동시에 설정) |
| **파라미터** | `exchange: str`, `symbol: str`, `side: str`, `quantity: float`, `take_profit_price: float`, `stop_loss_price: float`, `stop_loss_limit_price: float` |
| **반환값** | `OCOOrder` 객체 |
| **지원** | Binance만 (`POST /api/v3/orderList/oco`). Upbit는 미지원 -> 개별 주문으로 시뮬레이션 |

#### Tool: `place_stop_loss`

| 항목 | 내용 |
|------|------|
| **설명** | 손절 주문 생성 |
| **파라미터** | `exchange: str`, `symbol: str`, `side: str`, `quantity: float`, `stop_price: float`, `limit_price: float` (선택) |
| **반환값** | `Order` 객체 |
| **Binance 매핑** | `POST /api/v3/order` (type: STOP_LOSS / STOP_LOSS_LIMIT) |
| **Upbit 매핑** | 소프트웨어 레벨에서 가격 감시 후 시장가 주문으로 구현 |

#### Tool: `place_take_profit`

| 항목 | 내용 |
|------|------|
| **설명** | 익절 주문 생성 |
| **파라미터** | `exchange: str`, `symbol: str`, `side: str`, `quantity: float`, `stop_price: float`, `limit_price: float` (선택) |
| **반환값** | `Order` 객체 |
| **Binance 매핑** | `POST /api/v3/order` (type: TAKE_PROFIT / TAKE_PROFIT_LIMIT) |
| **Upbit 매핑** | 소프트웨어 레벨에서 가격 감시 후 시장가 주문으로 구현 |

---

### 2.4 Futures MCP (선물 전용, Binance Only)

Binance USDT-M Futures 전용 기능. Upbit는 선물 미지원.

#### Tool: `set_leverage`

| 항목 | 내용 |
|------|------|
| **설명** | 레버리지 배율 설정 |
| **파라미터** | `symbol: str`, `leverage: int` (1~125) |
| **반환값** | `{"symbol": str, "leverage": int}` |
| **매핑** | `POST /fapi/v1/leverage` |

#### Tool: `set_margin_type`

| 항목 | 내용 |
|------|------|
| **설명** | 마진 모드 설정 (교차/격리) |
| **파라미터** | `symbol: str`, `margin_type: str` ("cross"/"isolated") |
| **반환값** | `{"symbol": str, "margin_type": str}` |
| **매핑** | `POST /fapi/v1/marginType` |

#### Tool: `get_position`

| 항목 | 내용 |
|------|------|
| **설명** | 현재 포지션 조회 |
| **파라미터** | `symbol: str` (선택, 미지정시 전체) |
| **반환값** | `list[FuturesPosition]` (symbol, side, size, entry_price, mark_price, unrealized_pnl, leverage, margin_type) |
| **매핑** | `GET /fapi/v2/positionRisk` |

#### Tool: `get_funding_rate`

| 항목 | 내용 |
|------|------|
| **설명** | 펀딩비 조회 |
| **파라미터** | `symbol: str`, `limit: int` (기본: 100) |
| **반환값** | `list[FundingRate]` (symbol, funding_rate, funding_time) |
| **매핑** | `GET /fapi/v1/fundingRate`, `GET /fapi/v1/premiumIndex` |

#### Tool: `place_futures_order`

| 항목 | 내용 |
|------|------|
| **설명** | 선물 주문 생성 |
| **파라미터** | `symbol: str`, `side: str` ("buy"/"sell"), `position_side: str` ("long"/"short"/"both"), `order_type: str` ("market"/"limit"/"stop_market"/"take_profit_market"/"trailing_stop_market"), `quantity: float`, `price: float` (선택), `stop_price: float` (선택), `callback_rate: float` (trailing stop일 때) |
| **반환값** | `FuturesOrder` 객체 |
| **매핑** | `POST /fapi/v1/order` |

#### Tool: `get_open_interest`

| 항목 | 내용 |
|------|------|
| **설명** | 미결제약정 조회 (현재값 + 히스토리) |
| **파라미터** | `symbol: str`, `period: str` (선택, "5m"/"15m"/"30m"/"1h"/"2h"/"4h"/"6h"/"12h"/"1d"), `limit: int` (기본: 30) |
| **반환값** | `OpenInterest` (symbol, open_interest, timestamp) 또는 `list[OpenInterest]` (히스토리) |
| **매핑** | `GET /fapi/v1/openInterest` (현재값), `GET /futures/data/openInterestHist` (히스토리) |

#### Tool: `get_long_short_ratio`

| 항목 | 내용 |
|------|------|
| **설명** | Long/Short 비율 조회 (상위 트레이더 / 전체 시장) |
| **파라미터** | `symbol: str`, `period: str` ("5m"/"15m"/"30m"/"1h"/"2h"/"4h"/"6h"/"12h"/"1d"), `limit: int` (기본: 30), `scope: str` ("top_traders"/"global", 기본: "global") |
| **반환값** | `list[LongShortRatio]` (symbol, long_ratio, short_ratio, long_short_ratio, timestamp) |
| **매핑** | `GET /futures/data/globalLongShortAccountRatio` (전체), `GET /futures/data/topLongShortPositionRatio` (상위 트레이더) |

#### Tool: `get_taker_volume`

| 항목 | 내용 |
|------|------|
| **설명** | Taker 매수/매도 볼륨 비율 조회 |
| **파라미터** | `symbol: str`, `period: str` ("5m"/"15m"/"30m"/"1h"/"2h"/"4h"/"6h"/"12h"/"1d"), `limit: int` (기본: 30) |
| **반환값** | `list[TakerVolume]` (symbol, buy_vol, sell_vol, buy_sell_ratio, timestamp) |
| **매핑** | `GET /futures/data/takerlongshortRatio` |

#### Tool: `get_liquidations`

| 항목 | 내용 |
|------|------|
| **설명** | 강제 청산 데이터 조회 |
| **파라미터** | `symbol: str` (선택), `limit: int` (기본: 100), `start_time: datetime` (선택), `end_time: datetime` (선택) |
| **반환값** | `list[Liquidation]` (symbol, side, quantity, price, timestamp) |
| **매핑** | `GET /fapi/v1/allForceOrders` |

---

### 2.5 Portfolio MCP (포트폴리오 관리)

보유 자산 현황 및 거래 이력 관리.

#### Tool: `get_balances`

| 항목 | 내용 |
|------|------|
| **설명** | 보유 자산 목록 조회 |
| **파라미터** | `exchange: str`, `hide_zero: bool` (기본: true) |
| **반환값** | `list[Balance]` (asset, free, locked, total, avg_buy_price) |
| **Binance 매핑** | `GET /api/v3/account` -> balances 필드 |
| **Upbit 매핑** | `GET /v1/accounts` |

#### Tool: `get_portfolio_summary`

| 항목 | 내용 |
|------|------|
| **설명** | 포트폴리오 요약 (총 자산 가치, 수익률 등) |
| **파라미터** | `exchange: str`, `quote_currency: str` (기본: "USDT" / "KRW") |
| **반환값** | `PortfolioSummary` (total_value, total_cost, total_pnl, pnl_rate, assets: list[AssetSummary]) |
| **로직** | `get_balances` + 각 자산의 현재가 조회 (`get_ticker`) -> 합산 계산 |

#### Tool: `get_trade_history`

| 항목 | 내용 |
|------|------|
| **설명** | 과거 거래 내역 조회 |
| **파라미터** | `exchange: str`, `symbol: str`, `start_time: datetime` (선택), `end_time: datetime` (선택), `limit: int` (기본: 100) |
| **반환값** | `list[TradeRecord]` (symbol, side, price, quantity, commission, timestamp) |
| **Binance 매핑** | `GET /api/v3/myTrades` |
| **Upbit 매핑** | `GET /v1/orders/closed` (state=done) |

---

### 2.6 Strategy MCP (전략 엔진)

매매 전략의 등록, 실행, 신호 생성을 담당.

#### 공통 전략 인터페이스: `BaseStrategy`

```python
class BaseStrategy(ABC):
    """매매 전략 기본 클래스"""

    name: str
    description: str
    parameters: dict       # 전략별 설정 파라미터

    @abstractmethod
    def initialize(self, config: dict) -> None:
        """전략 초기화 (파라미터 설정)"""
        ...

    @abstractmethod
    def analyze(self, candles: list[Candle], ticker: Ticker) -> Signal:
        """시장 데이터를 분석하여 매매 신호 생성"""
        ...

    @abstractmethod
    def get_order_params(self, signal: Signal, balance: Balance) -> OrderParams | None:
        """신호를 기반으로 구체적인 주문 파라미터 생성"""
        ...
```

#### Tool: `register_strategy`

| 항목 | 내용 |
|------|------|
| **설명** | 전략 등록 (기본 제공 또는 커스텀) |
| **파라미터** | `strategy_name: str`, `strategy_type: str` ("dca"/"grid"/"bollinger"/"rsi"/"custom"), `config: dict` (전략별 설정) |
| **반환값** | `{"strategy_id": str, "name": str, "status": "registered"}` |

#### Tool: `run_strategy`

| 항목 | 내용 |
|------|------|
| **설명** | 등록된 전략을 실행하여 분석 수행 |
| **파라미터** | `strategy_id: str`, `exchange: str`, `symbol: str`, `candle_interval: str` (기본: "1h"), `candle_count: int` (기본: 200) |
| **반환값** | `StrategyResult` (signal, confidence, reason, suggested_order) |

#### Tool: `get_strategy_signal`

| 항목 | 내용 |
|------|------|
| **설명** | 전략의 현재 매매 신호 조회 (실행 없이 캐시된 결과) |
| **파라미터** | `strategy_id: str` |
| **반환값** | `Signal` (action: "buy"/"sell"/"hold", strength: float 0~1, reason: str) |

#### 기본 제공 전략

| 전략 | 설명 | 주요 파라미터 |
|------|------|-------------|
| **DCA** (Dollar Cost Averaging) | 정기 분할 매수 | `interval_hours`, `amount_per_buy`, `max_total_investment` |
| **Grid Trading** | 가격 그리드 내 반복 매매 | `upper_price`, `lower_price`, `grid_count`, `amount_per_grid` |
| **Bollinger Band** | 볼린저 밴드 기반 매매 | `period` (기본: 20), `std_dev` (기본: 2), `buy_at` ("lower"), `sell_at` ("upper") |
| **RSI** (Relative Strength Index) | RSI 과매수/과매도 기반 | `period` (기본: 14), `overbought` (기본: 70), `oversold` (기본: 30) |
| **Stop-Loss/Take-Profit** | 고정 손절/익절 | `stop_loss_pct`, `take_profit_pct`, `trailing_stop` (bool) |

#### 대화형 전략 관리 Tool

사용자가 자연어로 전략을 관리할 수 있는 인터페이스.

#### Tool: `add_strategy`

| 항목 | 내용 |
|------|------|
| **설명** | 사용자가 자연어로 전략 조건을 설명하면 파라미터를 파싱하여 등록 |
| **파라미터** | `description: str` (자연어 전략 설명), `exchange: str`, `symbol: str` |
| **반환값** | `{"strategy_id": str, "parsed_config": dict, "name": str, "status": "registered"}` |
| **로직** | 자연어 파싱 -> 전략 유형 및 파라미터 추출 -> `register_strategy` 내부 호출 |

#### Tool: `remove_strategy`

| 항목 | 내용 |
|------|------|
| **설명** | 등록된 전략 삭제 |
| **파라미터** | `strategy_id: str` |
| **반환값** | `{"strategy_id": str, "status": "removed"}` |

#### Tool: `update_strategy`

| 항목 | 내용 |
|------|------|
| **설명** | 전략 파라미터 수정 |
| **파라미터** | `strategy_id: str`, `config: dict` (수정할 파라미터만 전달) |
| **반환값** | `{"strategy_id": str, "updated_config": dict, "status": "updated"}` |

#### Tool: `list_strategies`

| 항목 | 내용 |
|------|------|
| **설명** | 등록된 전략 목록 조회 (활성/비활성 상태 포함) |
| **파라미터** | `active_only: bool` (기본: false) |
| **반환값** | `list[StrategyConfig]` (strategy_id, name, strategy_type, is_active, exchange, symbol, parameters) |

#### Tool: `toggle_strategy`

| 항목 | 내용 |
|------|------|
| **설명** | 전략 활성화/비활성화 토글 |
| **파라미터** | `strategy_id: str`, `active: bool` |
| **반환값** | `{"strategy_id": str, "is_active": bool}` |

#### 커스텀 전략 플러그인 구조

사용자가 직접 전략을 개발하여 추가할 수 있는 플러그인 시스템.

```python
# strategies/my_custom_strategy.py
from src.strategies.base import BaseStrategy

class MyCustomStrategy(BaseStrategy):
    """커스텀 전략 예시 - BaseStrategy를 상속하여 analyze() 메서드만 구현"""

    name = "my_custom"
    description = "사용자 정의 커스텀 전략"
    parameters = {"threshold": 0.5, "lookback": 14}

    def initialize(self, config: dict) -> None:
        self.threshold = config.get("threshold", 0.5)
        self.lookback = config.get("lookback", 14)

    def analyze(self, candles: list, ticker) -> Signal:
        # 사용자 정의 분석 로직 구현
        ...

    def get_order_params(self, signal, balance):
        # 주문 파라미터 생성 로직
        ...
```

- `strategies/` 디렉토리에 `.py` 파일로 추가하면 자동 감지/등록
- `BaseStrategy`를 상속하고 `analyze()` 메서드만 구현하면 동작
- 파일명이 전략 이름으로 사용됨 (예: `my_custom_strategy.py` -> `my_custom_strategy`)
- 시스템 시작 시 `strategies/` 디렉토리를 스캔하여 자동 로드

---

### 2.7 Risk Management MCP (리스크 관리)

주문 전 리스크 점검 및 노출도 관리.

#### Tool: `check_risk`

| 항목 | 내용 |
|------|------|
| **설명** | 주문 실행 전 리스크 점검 |
| **파라미터** | `exchange: str`, `symbol: str`, `side: str`, `quantity: float`, `price: float` (선택) |
| **반환값** | `RiskCheckResult` (approved: bool, warnings: list[str], max_allowed_quantity: float, risk_score: float) |
| **점검 항목** | 최대 단일 주문 금액, 자산 대비 비중, 일일 손실 한도, 최대 포지션 수 |

#### Tool: `get_exposure`

| 항목 | 내용 |
|------|------|
| **설명** | 현재 리스크 노출도 조회 |
| **파라미터** | `exchange: str` |
| **반환값** | `Exposure` (total_value, positions: list, largest_position_pct, daily_pnl, drawdown) |

#### Tool: `set_risk_limits`

| 항목 | 내용 |
|------|------|
| **설명** | 리스크 한도 설정 |
| **파라미터** | `max_position_size_pct: float` (단일 자산 최대 비중, 기본: 30%), `max_daily_loss_pct: float` (일일 최대 손실, 기본: 5%), `max_order_value: float` (단일 주문 최대 금액), `max_open_positions: int` (최대 보유 종목 수, 기본: 10), `max_leverage: int` (최대 레버리지, 기본: 5) |
| **반환값** | `RiskLimits` 객체 |

#### 안전장치 (Safety) Tool

자동매매 운영 중 자산 보호를 위한 안전장치 기능.

#### Tool: `activate_stop_loss`

| 항목 | 내용 |
|------|------|
| **설명** | 손절 안전장치 활성화 (특정 가격 도달 시 자동 매도) |
| **파라미터** | `exchange: str`, `symbol: str`, `stop_price: float`, `quantity: float` (선택, 미지정시 전체 보유량) |
| **반환값** | `{"safety_id": str, "type": "stop_loss", "status": "active"}` |
| **Binance** | 네이티브 STOP_LOSS 주문 API 활용 (`POST /api/v3/order`, type=STOP_LOSS) |
| **Upbit** | WebSocket(주요) + REST 폴링(폴백) 이중화 가격 모니터링 -> 트리거 시 시장가 매도 |

#### Tool: `activate_take_profit`

| 항목 | 내용 |
|------|------|
| **설명** | 익절 안전장치 활성화 (목표 가격 도달 시 자동 매도) |
| **파라미터** | `exchange: str`, `symbol: str`, `target_price: float`, `quantity: float` (선택, 미지정시 전체 보유량) |
| **반환값** | `{"safety_id": str, "type": "take_profit", "status": "active"}` |
| **Binance** | 네이티브 TAKE_PROFIT 주문 API 활용 |
| **Upbit** | WebSocket + 폴링 이중화 가격 모니터링 -> 트리거 시 시장가 매도 |

#### Tool: `activate_trailing_stop`

| 항목 | 내용 |
|------|------|
| **설명** | 트레일링 스탑 활성화 (고점 대비 일정 비율 하락 시 매도) |
| **파라미터** | `exchange: str`, `symbol: str`, `callback_rate: float` (고점 대비 하락 비율, 예: 3.0 = 3%), `quantity: float` (선택) |
| **반환값** | `{"safety_id": str, "type": "trailing_stop", "status": "active", "callback_rate": float}` |
| **Binance** | 선물: 네이티브 TRAILING_STOP_MARKET / 현물: 소프트웨어 구현 |
| **Upbit** | WebSocket 기반 소프트웨어 구현 (고점 추적 + 하락 감지) |

#### Tool: `activate_circuit_breaker`

| 항목 | 내용 |
|------|------|
| **설명** | 서킷 브레이커 설정 (단기간 급격한 손실 발생 시 자동매매 일시 중단) |
| **파라미터** | `max_loss_pct: float` (임계 손실률, 예: 10.0 = 10%), `time_window_minutes: int` (감시 시간 윈도우, 기본: 60), `cooldown_minutes: int` (중단 후 재개까지 대기 시간, 기본: 120) |
| **반환값** | `{"safety_id": str, "type": "circuit_breaker", "status": "active"}` |

#### Tool: `emergency_stop` (Kill Switch)

| 항목 | 내용 |
|------|------|
| **설명** | 긴급 정지 - 전체 미체결 주문 취소 + 전체 포지션 청산 + 자동매매 중단 |
| **파라미터** | `exchange: str` (선택, 미지정시 전체 거래소), `confirm: bool` (안전 확인, 필수 true) |
| **반환값** | `EmergencyStopResult` (cancelled_orders: int, closed_positions: int, status: "stopped") |
| **Binance** | `DELETE /api/v3/openOrders` (일괄 취소) + 포지션 시장가 청산 |
| **Upbit** | 미체결 주문 순차 취소 (일괄 취소 API 없음) + 보유 자산 시장가 매도 |

#### Tool: `get_safety_status`

| 항목 | 내용 |
|------|------|
| **설명** | 현재 활성화된 안전장치 상태 조회 |
| **파라미터** | `exchange: str` (선택, 미지정시 전체) |
| **반환값** | `SafetyStatus` (active_safeguards: list[SafetyGuard], circuit_breaker_active: bool, last_emergency_stop: datetime | None) |

#### Upbit 안전장치 설계 포인트

- **Stop Loss / Take Profit**: WebSocket(주요 모니터링) + REST 폴링(폴백 모니터링) 이중화 구조
- **일괄 주문 취소 없음**: Upbit에는 일괄 주문 취소 API가 없으므로 미체결 주문을 순차적으로 취소하는 로직 필요
- **WebSocket Idle Timeout**: Upbit WebSocket은 120초 Idle Timeout이 있으므로 주기적 Ping/Pong 메시지로 연결 유지
- **안전장치 상태 영속화**: 프로세스 재시작 시에도 안전장치 설정이 유지되도록 로컬 저장 (SQLite 또는 JSON)

---

### 2.8 External Data MCP (외부 데이터, 선택적)

거래소 외부의 시장 심리/매크로 데이터를 제공하는 선택적 모듈.

#### Tool: `get_fear_greed_index`

| 항목 | 내용 |
|------|------|
| **설명** | 암호화폐 공포 & 탐욕 지수 조회 |
| **파라미터** | `limit: int` (기본: 1, 최근 N일 데이터) |
| **반환값** | `list[FearGreedIndex]` (value: int 0~100, classification: str, timestamp: datetime) |
| **데이터 소스** | Alternative.me Fear & Greed Index API |

#### Tool: `get_global_metrics`

| 항목 | 내용 |
|------|------|
| **설명** | 글로벌 암호화폐 시장 지표 조회 (총 시총, BTC 도미넌스 등) |
| **파라미터** | 없음 |
| **반환값** | `GlobalMetrics` (total_market_cap: float, btc_dominance: float, eth_dominance: float, active_cryptocurrencies: int, timestamp: datetime) |
| **데이터 소스** | CoinGecko `/api/v3/global` |

---

## 3. 스킬 설계 (MCP 기반 워크플로우)

### 3.1 auto-trade (자동매매 실행)

| 항목 | 내용 |
|------|------|
| **설명** | 전략 신호에 따라 자동으로 매매를 실행하는 핵심 워크플로우 |
| **사용 MCP** | Strategy, Risk Management, Trading, Market Data, Portfolio |

**워크플로우:**

```
1. [Market Data] get_candles, get_ticker
       |
2. [Strategy] run_strategy -> Signal 생성
       |
3. Signal == "hold"? -> 종료
       |  (buy/sell)
4. [Risk Mgmt] check_risk -> approved?
       |  (yes)              | (no) -> 경고 로그 후 종료
5. [Trading] place_order
       |
6. [Trading] get_order -> 체결 확인
       |
7. [Portfolio] get_balances -> 잔고 업데이트 확인
       |
8. 결과 로깅 및 알림
```

**반복 주기**: 설정 가능 (기본: 전략의 candle_interval에 맞춤)

### 3.2 portfolio-report (포트폴리오 현황 보고)

| 항목 | 내용 |
|------|------|
| **설명** | 전체 포트폴리오 현황을 종합 보고 |
| **사용 MCP** | Portfolio, Market Data, Risk Management |

**워크플로우:**

```
1. [Portfolio] get_balances -> 보유 자산 목록
       |
2. [Market Data] get_ticker (각 자산) -> 현재가
       |
3. [Portfolio] get_portfolio_summary -> 총 자산, 수익률 계산
       |
4. [Risk Mgmt] get_exposure -> 리스크 노출도
       |
5. [Portfolio] get_trade_history -> 최근 거래 내역
       |
6. 종합 리포트 생성 (자산 배분, 수익률, 리스크 현황)
```

### 3.3 strategy-backtest (전략 백테스트)

| 항목 | 내용 |
|------|------|
| **설명** | 과거 데이터로 전략 성능을 시뮬레이션 |
| **사용 MCP** | Strategy, Market Data |

**워크플로우:**

```
1. [Market Data] get_candles (대량 과거 데이터)
       |
2. [Strategy] register_strategy (백테스트용 전략 설정)
       |
3. 시간순 루프:
   a. 현재 시점까지의 캔들 슬라이스 생성
   b. [Strategy] run_strategy -> Signal
   c. 가상 주문 실행 (수수료 반영)
   d. 가상 포트폴리오 업데이트
       |
4. 결과 집계 (총 수익률, 최대 낙폭, 승률, 샤프 비율 등)
```

### 3.4 rebalance (포트폴리오 리밸런싱)

| 항목 | 내용 |
|------|------|
| **설명** | 목표 비중에 맞춰 포트폴리오를 자동 조정 |
| **사용 MCP** | Portfolio, Market Data, Risk Management, Trading |

**워크플로우:**

```
1. [Portfolio] get_portfolio_summary -> 현재 자산 비중
       |
2. 목표 비중과 비교 -> 매수/매도 필요량 계산
       |
3. [Risk Mgmt] check_risk (각 조정 주문)
       |
4. [Trading] place_order (비중 초과 자산 매도 -> 비중 부족 자산 매수)
       |
5. [Portfolio] get_balances -> 결과 확인
```

### 3.5 market-scan (시장 스캔)

| 항목 | 내용 |
|------|------|
| **설명** | 시장 전체를 스캔하여 이상 신호 감지 |
| **사용 MCP** | Market Data |

**워크플로우:**

```
1. [Market Data] get_ticker (전체 또는 관심 종목)
       |
2. 가격 변동률 이상치 감지 (급등/급락)
       |
3. [Market Data] get_candles (이상치 종목)
       |
4. 거래량 분석 (거래량 급증 감지)
       |
5. 결과 리포트 (급등/급락 종목, 거래량 이상 종목, 추세 변화 종목)
```

### 3.6 risk-check (리스크 점검)

| 항목 | 내용 |
|------|------|
| **설명** | 현재 포트폴리오의 리스크 상태를 종합 점검 |
| **사용 MCP** | Risk Management, Portfolio, Futures |

**워크플로우:**

```
1. [Risk Mgmt] get_exposure -> 현재 노출도
       |
2. [Portfolio] get_portfolio_summary -> 자산 현황
       |
3. [Futures] get_position (Binance Futures 사용 시) -> 선물 포지션
       |
4. 리스크 평가:
   - 자산 집중도 (단일 자산 비중)
   - 미실현 손실
   - 레버리지 수준
   - 일일/주간 손실 추이
       |
5. 리스크 리포트 및 경고 생성
```

---

## 4. 커맨드 설계 (사용자 실행 명령어)

### `/crypto-trade`

| 항목 | 내용 |
|------|------|
| **설명** | 자동매매 시작/정지/상태 조회 |
| **사용 스킬** | `auto-trade` |
| **파라미터** | `action: str` ("start"/"stop"/"status"), `exchange: str`, `symbol: str`, `strategy: str`, `config: dict` (선택) |

**사용 예시:**
```
/crypto-trade start --exchange binance --symbol BTC/USDT --strategy rsi
/crypto-trade stop --exchange binance --symbol BTC/USDT
/crypto-trade status
```

### `/crypto-portfolio`

| 항목 | 내용 |
|------|------|
| **설명** | 포트폴리오 현황 조회 및 리밸런싱 |
| **사용 스킬** | `portfolio-report`, `rebalance` |
| **파라미터** | `action: str` ("summary"/"history"/"rebalance"), `exchange: str`, `period: str` (선택, "1d"/"7d"/"30d") |

**사용 예시:**
```
/crypto-portfolio summary --exchange binance
/crypto-portfolio history --exchange upbit --period 7d
/crypto-portfolio rebalance --exchange binance --target '{"BTC": 50, "ETH": 30, "USDT": 20}'
```

### `/crypto-strategy`

| 항목 | 내용 |
|------|------|
| **설명** | 전략 관리 (등록/수정/삭제/목록) |
| **사용 스킬** | (직접 Strategy MCP 호출) |
| **파라미터** | `action: str` ("list"/"add"/"update"/"delete"), `strategy_type: str`, `config: dict` |

**사용 예시:**
```
/crypto-strategy list
/crypto-strategy add --type rsi --config '{"period": 14, "overbought": 75, "oversold": 25}'
/crypto-strategy delete --id strategy_001
```

### `/crypto-market`

| 항목 | 내용 |
|------|------|
| **설명** | 시장 현황 조회 |
| **사용 스킬** | `market-scan` |
| **파라미터** | `action: str` ("price"/"scan"/"orderbook"), `exchange: str`, `symbol: str` (선택) |

**사용 예시:**
```
/crypto-market price --exchange binance --symbol BTC/USDT
/crypto-market scan --exchange upbit
/crypto-market orderbook --exchange binance --symbol ETH/USDT
```

### `/crypto-backtest`

| 항목 | 내용 |
|------|------|
| **설명** | 전략 백테스트 실행 |
| **사용 스킬** | `strategy-backtest` |
| **파라미터** | `strategy: str`, `exchange: str`, `symbol: str`, `period: str` ("30d"/"90d"/"180d"/"1y"), `initial_capital: float` |

**사용 예시:**
```
/crypto-backtest --strategy bollinger --exchange binance --symbol BTC/USDT --period 90d --capital 10000
```

### `/crypto-risk`

| 항목 | 내용 |
|------|------|
| **설명** | 리스크 설정 및 점검 |
| **사용 스킬** | `risk-check` |
| **파라미터** | `action: str` ("check"/"set"/"status"), `config: dict` (선택) |

**사용 예시:**
```
/crypto-risk check --exchange binance
/crypto-risk set --max-position-size 25 --max-daily-loss 3
/crypto-risk status
```

---

## 5. 데이터 모델

### 5.1 핵심 모델 (Pydantic)

```python
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


# === Enums ===

class Exchange(str, Enum):
    BINANCE = "binance"
    UPBIT = "upbit"

class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"

class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP_LOSS = "stop_loss"
    STOP_LOSS_LIMIT = "stop_loss_limit"
    TAKE_PROFIT = "take_profit"
    TAKE_PROFIT_LIMIT = "take_profit_limit"
    OCO = "oco"

class OrderStatus(str, Enum):
    PENDING = "pending"
    OPEN = "open"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"

class SignalAction(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"

class MarginType(str, Enum):
    CROSS = "cross"
    ISOLATED = "isolated"

class PositionSide(str, Enum):
    LONG = "long"
    SHORT = "short"


# === Market Data Models ===

class Ticker(BaseModel):
    exchange: Exchange
    symbol: str
    price: float
    bid: float
    ask: float
    volume_24h: float
    change_rate_24h: float
    timestamp: datetime

class Candle(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

class OrderBookEntry(BaseModel):
    price: float
    quantity: float

class OrderBook(BaseModel):
    exchange: Exchange
    symbol: str
    bids: list[OrderBookEntry]
    asks: list[OrderBookEntry]
    timestamp: datetime

class Trade(BaseModel):
    price: float
    quantity: float
    side: OrderSide
    timestamp: datetime


# === Trading Models ===

class Order(BaseModel):
    order_id: str
    exchange: Exchange
    symbol: str
    side: OrderSide
    order_type: OrderType
    status: OrderStatus
    price: float | None = None
    quantity: float
    executed_quantity: float = 0.0
    quote_amount: float | None = None
    commission: float = 0.0
    commission_asset: str | None = None
    created_at: datetime
    updated_at: datetime | None = None

class OCOOrder(BaseModel):
    order_list_id: str
    exchange: Exchange
    symbol: str
    orders: list[Order]
    status: OrderStatus


# === Futures Models ===

class FuturesPosition(BaseModel):
    symbol: str
    side: PositionSide
    size: float
    entry_price: float
    mark_price: float
    unrealized_pnl: float
    leverage: int
    margin_type: MarginType
    liquidation_price: float | None = None

class FuturesOrder(Order):
    position_side: PositionSide
    stop_price: float | None = None
    callback_rate: float | None = None

class FundingRate(BaseModel):
    symbol: str
    funding_rate: float
    funding_time: datetime


# === Portfolio Models ===

class Balance(BaseModel):
    asset: str
    free: float
    locked: float
    total: float
    avg_buy_price: float | None = None

class AssetSummary(BaseModel):
    asset: str
    quantity: float
    current_price: float
    current_value: float
    cost_basis: float | None = None
    pnl: float | None = None
    pnl_rate: float | None = None
    weight_pct: float

class PortfolioSummary(BaseModel):
    exchange: Exchange
    quote_currency: str
    total_value: float
    total_cost: float | None = None
    total_pnl: float | None = None
    pnl_rate: float | None = None
    assets: list[AssetSummary]
    timestamp: datetime

class TradeRecord(BaseModel):
    exchange: Exchange
    symbol: str
    side: OrderSide
    price: float
    quantity: float
    quote_amount: float
    commission: float
    commission_asset: str
    timestamp: datetime


# === Strategy Models ===

class Signal(BaseModel):
    action: SignalAction
    strength: float = Field(ge=0, le=1)
    reason: str
    suggested_price: float | None = None
    suggested_quantity: float | None = None

class StrategyConfig(BaseModel):
    strategy_id: str
    name: str
    strategy_type: str
    exchange: Exchange
    symbol: str
    parameters: dict
    is_active: bool = False
    created_at: datetime

class StrategyResult(BaseModel):
    strategy_id: str
    signal: Signal
    analyzed_at: datetime
    candles_used: int
    metadata: dict = {}


# === Risk Models ===

class RiskLimits(BaseModel):
    max_position_size_pct: float = 30.0
    max_daily_loss_pct: float = 5.0
    max_order_value: float | None = None
    max_open_positions: int = 10
    max_leverage: int = 5

class RiskCheckResult(BaseModel):
    approved: bool
    warnings: list[str] = []
    max_allowed_quantity: float | None = None
    risk_score: float = Field(ge=0, le=1)

class Exposure(BaseModel):
    exchange: Exchange
    total_value: float
    positions_count: int
    largest_position_pct: float
    daily_pnl: float
    max_drawdown: float
    risk_level: str  # "low", "medium", "high", "critical"


# === Config Models ===

class ExchangeConfig(BaseModel):
    exchange: Exchange
    api_key: str
    api_secret: str
    testnet: bool = False

class TradingConfig(BaseModel):
    exchanges: list[ExchangeConfig]
    risk_limits: RiskLimits = RiskLimits()
    default_quote_currency: dict[Exchange, str] = {
        Exchange.BINANCE: "USDT",
        Exchange.UPBIT: "KRW",
    }
```

---

## 6. 기술 스택

| 분류 | 기술 | 용도 |
|------|------|------|
| **언어** | Python 3.11+ | 메인 개발 언어 |
| **Binance SDK** | python-binance | Binance REST/WebSocket (Spot + Futures) |
| **Upbit SDK** | pyupbit | Upbit REST/WebSocket |
| **데이터 검증** | pydantic v2 | 데이터 모델, 설정 검증 |
| **데이터 처리** | pandas, numpy | 캔들 데이터 처리, 기술적 지표 계산 |
| **기술적 지표** | ta (technical analysis) | RSI, Bollinger Band 등 지표 라이브러리 |
| **비동기** | asyncio, aiohttp | 비동기 HTTP/WebSocket 처리 |
| **설정 관리** | pydantic-settings, python-dotenv | 환경변수, 설정 파일 관리 |
| **로깅** | structlog | 구조화된 로깅 |
| **테스트** | pytest, pytest-asyncio | 단위/통합 테스트 |

---

## 7. 디렉토리 구조

```
auto-btc/
├── docs/                           # 문서
│   ├── architecture.md             # 아키텍처 설계 (본 문서)
│   ├── binance-api-research.md     # Binance API 리서치
│   └── upbit-api-research.md       # Upbit API 리서치
│
├── src/
│   ├── __init__.py
│   │
│   ├── common/                     # 공통 유틸리티
│   │   ├── __init__.py
│   │   ├── config.py               # 설정 관리 (TradingConfig 등)
│   │   ├── logger.py               # 로깅 설정
│   │   └── exceptions.py           # 커스텀 예외 클래스
│   │
│   ├── models/                     # 데이터 모델 (Pydantic)
│   │   ├── __init__.py
│   │   ├── enums.py                # Enum 정의
│   │   ├── market.py               # Ticker, Candle, OrderBook, Trade
│   │   ├── trading.py              # Order, OCOOrder
│   │   ├── futures.py              # FuturesPosition, FuturesOrder
│   │   ├── portfolio.py            # Balance, PortfolioSummary
│   │   ├── strategy.py             # Signal, StrategyConfig, StrategyResult
│   │   └── risk.py                 # RiskLimits, RiskCheckResult, Exposure
│   │
│   ├── connectors/                 # 거래소 연결 계층
│   │   ├── __init__.py
│   │   ├── base.py                 # ExchangeConnector ABC
│   │   ├── binance_connector.py    # Binance 구현체
│   │   └── upbit_connector.py      # Upbit 구현체
│   │
│   ├── mcp/                        # MCP 모듈 (개별 기능)
│   │   ├── __init__.py
│   │   ├── market_data.py          # Market Data MCP
│   │   ├── trading.py              # Trading MCP
│   │   ├── futures.py              # Futures MCP
│   │   ├── portfolio.py            # Portfolio MCP
│   │   ├── strategy.py             # Strategy MCP
│   │   ├── risk.py                 # Risk Management MCP
│   │   ├── safety.py               # Safety (안전장치) - Risk MCP 내 통합
│   │   └── external_data.py        # External Data MCP (Fear & Greed, CoinGecko)
│   │
│   ├── strategies/                 # 매매 전략 구현 (플러그인 자동 감지)
│   │   ├── __init__.py             # 디렉토리 스캔 및 전략 자동 로드
│   │   ├── base.py                 # BaseStrategy ABC
│   │   ├── dca.py                  # DCA 전략
│   │   ├── grid.py                 # Grid Trading 전략
│   │   ├── bollinger.py            # Bollinger Band 전략
│   │   ├── rsi.py                  # RSI 전략
│   │   └── stop_loss_take_profit.py # SL/TP 전략
│   │   # 커스텀 전략: .py 파일 추가 시 자동 감지/등록
│   │
│   ├── skills/                     # 스킬 (MCP 기반 워크플로우)
│   │   ├── __init__.py
│   │   ├── auto_trade.py           # auto-trade
│   │   ├── portfolio_report.py     # portfolio-report
│   │   ├── strategy_backtest.py    # strategy-backtest
│   │   ├── rebalance.py            # rebalance
│   │   ├── market_scan.py          # market-scan
│   │   └── risk_check.py           # risk-check
│   │
│   └── commands/                   # 커맨드 (사용자 인터페이스)
│       ├── __init__.py
│       ├── trade.py                # /crypto-trade
│       ├── portfolio.py            # /crypto-portfolio
│       ├── strategy.py             # /crypto-strategy
│       ├── market.py               # /crypto-market
│       ├── backtest.py             # /crypto-backtest
│       └── risk.py                 # /crypto-risk
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py                 # 공통 fixture
│   ├── test_connectors/
│   │   ├── test_binance.py
│   │   └── test_upbit.py
│   ├── test_mcp/
│   │   ├── test_market_data.py
│   │   ├── test_trading.py
│   │   └── ...
│   ├── test_strategies/
│   │   ├── test_rsi.py
│   │   ├── test_bollinger.py
│   │   └── ...
│   └── test_skills/
│       ├── test_auto_trade.py
│       └── ...
│
├── .env.example                    # 환경변수 예시
├── pyproject.toml                  # 프로젝트 설정 (dependencies, tools)
└── README.md                       # 프로젝트 소개
```

---

## 8. 구현 우선순위 (로드맵)

### Phase 1: 기반 구축 (Core Foundation)

> 목표: 단일 거래소(Binance)에서 기본 현물 거래가 가능한 상태

| 순서 | 항목 | 설명 |
|:---:|------|------|
| 1 | 프로젝트 초기화 | pyproject.toml, 디렉토리 구조, 설정 관리 |
| 2 | 데이터 모델 | Pydantic 모델 전체 정의 (models/) |
| 3 | Binance Connector | REST 인증, 기본 요청 처리 |
| 4 | Market Data MCP | get_ticker, get_candles 구현 (Binance) |
| 5 | Trading MCP | place_order, cancel_order, get_order 구현 (Binance) |
| 6 | Portfolio MCP | get_balances, get_portfolio_summary 구현 (Binance) |
| 7 | 기본 테스트 | Connector, MCP 단위 테스트 |

### Phase 2: 전략 및 자동매매 + 안전장치

> 목표: 전략 기반 자동매매, Upbit 지원, 리스크 관리, 핵심 안전장치

| 순서 | 항목 | 설명 |
|:---:|------|------|
| 8 | Strategy MCP + BaseStrategy | 전략 프레임워크 및 RSI, Bollinger 전략 구현 |
| 9 | 대화형 전략 관리 | add/remove/update/list/toggle_strategy 구현 |
| 10 | Risk Management MCP | check_risk, set_risk_limits 구현 |
| 11 | 핵심 안전장치 | activate_stop_loss, activate_take_profit, emergency_stop 구현 |
| 12 | auto-trade 스킬 | 전략 -> 리스크 체크 -> 안전장치 확인 -> 주문 워크플로우 |
| 13 | Upbit Connector | REST/JWT 인증, 기본 요청 처리 |
| 14 | Upbit MCP 통합 | Market Data, Trading, Portfolio의 Upbit 구현 |
| 15 | Upbit 안전장치 이중화 | WebSocket + 폴링 이중화 모니터링, 순차 주문 취소 |
| 16 | WebSocket 실시간 데이터 | Binance + Upbit WebSocket 구독 (Upbit 120초 Idle Timeout 대응) |
| 17 | 나머지 전략 | DCA, Grid Trading, SL/TP 전략 구현 |
| 18 | 커맨드 레이어 | /crypto-trade, /crypto-portfolio, /crypto-market |

### Phase 3: 고급 기능 + 추가 데이터

> 목표: 선물 거래, 백테스트, 추가 마켓 데이터, 전체 스킬/커맨드 완성

| 순서 | 항목 | 설명 |
|:---:|------|------|
| 19 | Futures MCP (기본) | Binance Futures 기본 구현 (레버리지, 포지션, 주문) |
| 20 | Futures MCP (고급 데이터) | get_open_interest, get_long_short_ratio, get_taker_volume, get_liquidations |
| 21 | 추가 Market Data | get_exchange_info, get_aggregate_trades, get_rolling_stats, get_market_warnings |
| 22 | 고급 안전장치 | activate_trailing_stop, activate_circuit_breaker, get_safety_status |
| 23 | strategy-backtest 스킬 | 백테스트 엔진 구현 |
| 24 | rebalance 스킬 | 포트폴리오 리밸런싱 |
| 25 | market-scan 스킬 | 시장 스캔 및 이상 감지 |
| 26 | risk-check 스킬 | 종합 리스크 점검 |
| 27 | 나머지 커맨드 | /crypto-strategy, /crypto-backtest, /crypto-risk |
| 28 | 커스텀 전략 플러그인 | strategies/ 디렉토리 자동 스캔/등록, 사용자 전략 가이드 |
| 29 | External Data MCP | Fear & Greed Index, CoinGecko 글로벌 메트릭 (선택적) |
| 30 | 통합 테스트 | 전체 워크플로우 E2E 테스트 |
