# Binance API 리서치 문서

> 작성일: 2026-03-01
> 공식 문서: https://developers.binance.com/docs/binance-spot-api-docs

---

## 목차

1. [개요 및 기본 정보](#1-개요-및-기본-정보)
2. [인증 방식](#2-인증-방식)
3. [시장 데이터 API (Market Data)](#3-시장-데이터-api)
4. [주문 API (Trading)](#4-주문-api)
5. [계좌/자산 API (Account)](#5-계좌자산-api)
6. [WebSocket Streams](#6-websocket-streams)
7. [Rate Limits](#7-rate-limits)
8. [Python SDK](#8-python-sdk)
9. [Spot vs Futures 비교](#9-spot-vs-futures-비교)
10. [자동매매 활용 핵심 요약](#10-자동매매-활용-핵심-요약)

---

## 1. 개요 및 기본 정보

### Base URL

| 구분 | URL |
|------|-----|
| Spot REST API | `https://api.binance.com` |
| Spot REST API (백업1) | `https://api1.binance.com` |
| Spot REST API (백업2) | `https://api2.binance.com` |
| Spot REST API (백업3) | `https://api3.binance.com` |
| Public Market Data Only | `https://data-api.binance.vision` |
| WebSocket Stream | `wss://stream.binance.com:9443` 또는 `wss://stream.binance.com:443` |
| Spot Testnet REST | `https://testnet.binance.vision` |
| USDT-M Futures REST | `https://fapi.binance.com` |
| COIN-M Futures REST | `https://dapi.binance.com` |

### API 버전

- 현재 REST API: **v3** (`/api/v3/...`)
- 모든 엔드포인트는 JSON 형식으로 응답

### 보안 유형 (Security Types)

| 유형 | 설명 | API Key 필요 | 서명 필요 |
|------|------|:---:|:---:|
| NONE | 공개 데이터 | X | X |
| TRADE | 주문 생성/취소 | O | O |
| USER_DATA | 계좌 정보 조회 | O | O |
| MARKET_DATA | 시장 데이터 | O | X |

---

## 2. 인증 방식

### API Key 발급

1. Binance 계정 로그인 > API Management
2. API Key + Secret Key 발급
3. 권한 설정: Read, Spot Trading, Futures Trading 등 선택
4. IP 제한 설정 권장 (보안 강화)

### HMAC-SHA256 서명 방식

모든 SIGNED 엔드포인트는 `timestamp`와 `signature` 파라미터가 필수.

#### 서명 생성 과정

1. 쿼리 파라미터를 문자열로 조합
2. Secret Key를 키로 사용하여 HMAC-SHA256 해시 생성
3. 해시 결과를 hex 문자열로 인코딩

#### Python 예시

```python
import hashlib
import hmac
import time
import requests

API_KEY = "your_api_key"
SECRET_KEY = "your_secret_key"
BASE_URL = "https://api.binance.com"

def create_signature(params: dict) -> str:
    query_string = "&".join(f"{k}={v}" for k, v in params.items())
    signature = hmac.new(
        SECRET_KEY.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    return signature

# 예시: 계좌 정보 조회
params = {
    "timestamp": int(time.time() * 1000),
    "recvWindow": 5000
}
params["signature"] = create_signature(params)

headers = {"X-MBX-APIKEY": API_KEY}
response = requests.get(f"{BASE_URL}/api/v3/account", params=params, headers=headers)
```

#### 주요 파라미터

| 파라미터 | 설명 |
|---------|------|
| `timestamp` | 현재 시간 (밀리초 단위, Unix epoch) |
| `recvWindow` | 요청 유효 기간 (기본: 5000ms, 최대: 60000ms) |
| `signature` | HMAC-SHA256 서명값 (hex 문자열) |

#### 헤더

```
X-MBX-APIKEY: {API_KEY}
```

---

## 3. 시장 데이터 API

> 인증 불필요 (Security Type: NONE). Public Market Data 전용 URL(`https://data-api.binance.vision`) 사용 가능.

### 3.1 현재가 조회

**Symbol Price Ticker**

```
GET /api/v3/ticker/price
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | X | 거래쌍 (예: BTCUSDT). 미지정시 전체 |
| `symbols` | X | 여러 심볼 (예: ["BTCUSDT","ETHUSDT"]) |

- Weight: 2 (단일), 4 (복수/전체)

```json
// 응답 예시 (단일)
{
  "symbol": "BTCUSDT",
  "price": "65432.10000000"
}
```

### 3.2 24시간 가격 변동 통계

```
GET /api/v3/ticker/24hr
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | X | 거래쌍 |
| `symbols` | X | 여러 심볼 |
| `type` | X | FULL (기본) 또는 MINI |

- Weight: 2 (단일), 80 (전체)

```json
// 응답 예시 (FULL)
{
  "symbol": "BTCUSDT",
  "priceChange": "-94.99999800",
  "priceChangePercent": "-0.145",
  "weightedAvgPrice": "65000.00000000",
  "prevClosePrice": "65500.00000000",
  "lastPrice": "65405.00000200",
  "lastQty": "0.20000000",
  "bidPrice": "65404.00000000",
  "bidQty": "1.50000000",
  "askPrice": "65406.00000000",
  "askQty": "0.80000000",
  "openPrice": "65500.00000000",
  "highPrice": "66000.00000000",
  "lowPrice": "64800.00000000",
  "volume": "12345.67890000",
  "quoteVolume": "802469135.80000000",
  "openTime": 1709164800000,
  "closeTime": 1709251199999,
  "firstId": 28385,
  "lastId": 28460,
  "count": 76
}
```

### 3.3 호가 (Order Book)

```
GET /api/v3/depth
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `limit` | X | 깊이 (기본: 100, 최대: 5000) |

- Weight: limit에 따라 5~250

```json
// 응답 예시
{
  "lastUpdateId": 1027024,
  "bids": [
    ["65404.00", "1.500"],  // [가격, 수량]
    ["65403.00", "0.800"]
  ],
  "asks": [
    ["65406.00", "0.200"],
    ["65407.00", "1.000"]
  ]
}
```

### 3.4 캔들스틱 데이터 (Klines)

```
GET /api/v3/klines
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `interval` | O | 봉 간격 |
| `startTime` | X | 시작 시간 (ms) |
| `endTime` | X | 종료 시간 (ms) |
| `timeZone` | X | 타임존 (기본: UTC, 예: +09:00) |
| `limit` | X | 개수 (기본: 500, 최대: 1000) |

- Weight: 2

**지원 간격(interval):**
`1s`, `1m`, `3m`, `5m`, `15m`, `30m`, `1h`, `2h`, `4h`, `6h`, `8h`, `12h`, `1d`, `3d`, `1w`, `1M`

```json
// 응답 예시 (각 캔들 = 배열)
[
  [
    1709164800000,    // Open time (ms)
    "65000.00",       // Open
    "66000.00",       // High
    "64800.00",       // Low
    "65500.00",       // Close
    "1234.56789",     // Volume
    1709251199999,    // Close time (ms)
    "80246913.58",    // Quote asset volume
    148,              // Number of trades
    "617.28394",      // Taker buy base asset volume
    "40123456.79",    // Taker buy quote asset volume
    "0"               // Unused field (ignore)
  ]
]
```

### 3.5 최근 체결 내역

```
GET /api/v3/trades
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `limit` | X | 개수 (기본: 500, 최대: 1000) |

- Weight: 25

```json
// 응답 예시
[
  {
    "id": 28457,
    "price": "65405.00",
    "qty": "0.200",
    "quoteQty": "13081.00",
    "time": 1709250000000,
    "isBuyerMaker": true,
    "isBestMatch": true
  }
]
```

### 3.6 평균가

```
GET /api/v3/avgPrice
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |

- Weight: 2

```json
{
  "mins": 5,
  "price": "65432.10",
  "closeTime": 1709250300000
}
```

### 3.7 호가 베스트 (Book Ticker)

```
GET /api/v3/ticker/bookTicker
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | X | 거래쌍 |
| `symbols` | X | 여러 심볼 |

- Weight: 2 (단일), 4 (복수/전체)

```json
{
  "symbol": "BTCUSDT",
  "bidPrice": "65404.00",
  "bidQty": "1.500",
  "askPrice": "65406.00",
  "askQty": "0.800"
}
```

---

## 4. 주문 API

> 모든 주문 엔드포인트는 Security Type: TRADE (API Key + 서명 필수)

### 4.1 신규 주문 (New Order)

```
POST /api/v3/order
```

- Weight: 1
- Unfilled Order Count: 1

#### 공통 필수 파라미터

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 (예: BTCUSDT) |
| `side` | O | BUY 또는 SELL |
| `type` | O | 주문 유형 |
| `timestamp` | O | 현재 시간 (ms) |
| `signature` | O | HMAC-SHA256 서명 |

#### 주문 유형별 필수 파라미터

| Type | 추가 필수 파라미터 |
|------|-----------------|
| `LIMIT` | `timeInForce`, `quantity`, `price` |
| `MARKET` | `quantity` 또는 `quoteOrderQty` |
| `STOP_LOSS` | `quantity`, `stopPrice` 또는 `trailingDelta` |
| `STOP_LOSS_LIMIT` | `timeInForce`, `quantity`, `price`, `stopPrice` 또는 `trailingDelta` |
| `TAKE_PROFIT` | `quantity`, `stopPrice` 또는 `trailingDelta` |
| `TAKE_PROFIT_LIMIT` | `timeInForce`, `quantity`, `price`, `stopPrice` 또는 `trailingDelta` |
| `LIMIT_MAKER` | `quantity`, `price` |

#### 선택 파라미터

| 파라미터 | 설명 |
|---------|------|
| `newClientOrderId` | 사용자 정의 주문 ID |
| `quoteOrderQty` | MARKET 주문 시 quote 기준 수량 |
| `icebergQty` | 빙산 주문 수량 |
| `newOrderRespType` | 응답 형식: ACK, RESULT, FULL |
| `recvWindow` | 요청 유효 시간 (ms) |

#### timeInForce 값

| 값 | 설명 |
|---|------|
| `GTC` | Good Til Canceled - 취소할 때까지 유효 |
| `IOC` | Immediate Or Cancel - 즉시 체결 가능한 만큼만 |
| `FOK` | Fill Or Kill - 전량 체결 아니면 취소 |

#### 응답 예시 (FULL)

```json
{
  "symbol": "BTCUSDT",
  "orderId": 28,
  "orderListId": -1,
  "clientOrderId": "6gCrw2kRUAF9CvJDGP16IP",
  "transactTime": 1507725176595,
  "price": "65000.00000000",
  "origQty": "0.01000000",
  "executedQty": "0.01000000",
  "cummulativeQuoteQty": "650.00000000",
  "status": "FILLED",
  "timeInForce": "GTC",
  "type": "LIMIT",
  "side": "BUY",
  "workingTime": 1507725176595,
  "selfTradePreventionMode": "NONE",
  "fills": [
    {
      "price": "65000.00000000",
      "qty": "0.01000000",
      "commission": "0.00001000",
      "commissionAsset": "BTC",
      "tradeId": 12345
    }
  ]
}
```

### 4.2 주문 유형 상세

#### MARKET (시장가 주문)

```python
# quantity 기준 (BTC 수량 지정)
params = {
    "symbol": "BTCUSDT",
    "side": "BUY",
    "type": "MARKET",
    "quantity": 0.001,
    "timestamp": int(time.time() * 1000)
}

# quoteOrderQty 기준 (USDT 금액 지정)
params = {
    "symbol": "BTCUSDT",
    "side": "BUY",
    "type": "MARKET",
    "quoteOrderQty": 100,  # 100 USDT 어치 매수
    "timestamp": int(time.time() * 1000)
}
```

#### LIMIT (지정가 주문)

```python
params = {
    "symbol": "BTCUSDT",
    "side": "BUY",
    "type": "LIMIT",
    "timeInForce": "GTC",
    "quantity": 0.001,
    "price": 60000,
    "timestamp": int(time.time() * 1000)
}
```

#### STOP_LOSS_LIMIT (손절 주문)

```python
# 가격이 stopPrice에 도달하면 지정가 주문이 발동
params = {
    "symbol": "BTCUSDT",
    "side": "SELL",
    "type": "STOP_LOSS_LIMIT",
    "timeInForce": "GTC",
    "quantity": 0.001,
    "price": 59500,       # 지정가
    "stopPrice": 60000,   # 트리거 가격
    "timestamp": int(time.time() * 1000)
}
```

#### TAKE_PROFIT_LIMIT (이익실현 주문)

```python
# 가격이 stopPrice에 도달하면 지정가 주문이 발동
params = {
    "symbol": "BTCUSDT",
    "side": "SELL",
    "type": "TAKE_PROFIT_LIMIT",
    "timeInForce": "GTC",
    "quantity": 0.001,
    "price": 70500,       # 지정가
    "stopPrice": 70000,   # 트리거 가격
    "timestamp": int(time.time() * 1000)
}
```

### 4.3 OCO 주문 (One-Cancels-the-Other)

한 쪽이 체결되면 다른 쪽이 자동 취소되는 쌍 주문.

```
POST /api/v3/orderList/oco
```

- Weight: 1
- Unfilled Order Count: 2

OCO는 **above 주문**과 **below 주문**으로 구성:
- above: `LIMIT_MAKER`, `TAKE_PROFIT`, `TAKE_PROFIT_LIMIT` 중 하나
- below: `STOP_LOSS`, `STOP_LOSS_LIMIT` 중 하나

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `side` | O | BUY 또는 SELL |
| `quantity` | O | 주문 수량 |
| `aboveType` | O | 상단 주문 유형 |
| `belowType` | O | 하단 주문 유형 |
| `abovePrice` | 조건부 | 상단 가격 (LIMIT_MAKER인 경우) |
| `aboveStopPrice` | 조건부 | 상단 트리거 가격 |
| `belowPrice` | 조건부 | 하단 지정가 |
| `belowStopPrice` | 조건부 | 하단 트리거 가격 |
| `aboveTimeInForce` | 조건부 | 상단 TIF |
| `belowTimeInForce` | 조건부 | 하단 TIF |

#### OCO 주문 예시 (이익실현 + 손절)

```python
# BTC를 보유 중일 때, 70000에 이익실현 / 60000에 손절
params = {
    "symbol": "BTCUSDT",
    "side": "SELL",
    "quantity": 0.001,
    "aboveType": "LIMIT_MAKER",
    "abovePrice": 70000,           # 이익실현 가격
    "belowType": "STOP_LOSS_LIMIT",
    "belowStopPrice": 60000,       # 손절 트리거
    "belowPrice": 59800,           # 손절 지정가
    "belowTimeInForce": "GTC",
    "timestamp": int(time.time() * 1000)
}
```

### 4.4 주문 조회

#### 단일 주문 조회

```
GET /api/v3/order
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `orderId` | 조건부 | 주문 ID (둘 중 하나 필수) |
| `origClientOrderId` | 조건부 | 클라이언트 주문 ID |

- Weight: 4

#### 미체결 주문 조회

```
GET /api/v3/openOrders
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | X | 거래쌍 (미지정시 전체) |

- Weight: 6 (심볼 지정), 80 (전체)

#### 전체 주문 내역

```
GET /api/v3/allOrders
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `orderId` | X | 시작 주문 ID |
| `startTime` | X | 시작 시간 |
| `endTime` | X | 종료 시간 |
| `limit` | X | 개수 (기본: 500, 최대: 1000) |

- Weight: 20

### 4.5 주문 취소

#### 단일 주문 취소

```
DELETE /api/v3/order
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `orderId` | 조건부 | 주문 ID (둘 중 하나) |
| `origClientOrderId` | 조건부 | 클라이언트 주문 ID |
| `cancelRestrictions` | X | ONLY_NEW 또는 ONLY_PARTIALLY_FILLED |

- Weight: 1

#### 전체 미체결 주문 취소

```
DELETE /api/v3/openOrders
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |

- Weight: 1

### 4.6 주문 취소 및 재주문 (Cancel/Replace)

```
POST /api/v3/order/cancelReplace
```

- Weight: 1
- 기존 주문을 취소하고 새 주문을 원자적(atomic)으로 배치
- `cancelReplaceMode`: `STOP_ON_FAILURE` 또는 `ALLOW_FAILURE`

### 4.7 테스트 주문

```
POST /api/v3/order/test
```

- 실제 주문 없이 주문 파라미터 검증
- `computeCommissionRates` 파라미터로 수수료 미리 계산 가능
- Weight: 1 (기본), 20 (수수료 계산 포함)

---

## 5. 계좌/자산 API

> Security Type: USER_DATA (API Key + 서명 필수)

### 5.1 계좌 정보 조회

```
GET /api/v3/account
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `omitZeroBalances` | X | true이면 0잔고 자산 숨김 |
| `recvWindow` | X | 요청 유효 시간 (ms) |

- Weight: 20

```json
// 응답 예시
{
  "makerCommission": 10,
  "takerCommission": 10,
  "buyerCommission": 0,
  "sellerCommission": 0,
  "commissionRates": {
    "maker": "0.00100000",
    "taker": "0.00100000",
    "buyer": "0.00000000",
    "seller": "0.00000000"
  },
  "canTrade": true,
  "canWithdraw": true,
  "canDeposit": true,
  "updateTime": 123456789,
  "accountType": "SPOT",
  "balances": [
    {
      "asset": "BTC",
      "free": "0.50000000",
      "locked": "0.01000000"
    },
    {
      "asset": "USDT",
      "free": "10000.00000000",
      "locked": "500.00000000"
    }
  ],
  "permissions": ["SPOT"],
  "uid": 354937868
}
```

### 5.2 거래 내역 조회

```
GET /api/v3/myTrades
```

| 파라미터 | 필수 | 설명 |
|---------|:---:|------|
| `symbol` | O | 거래쌍 |
| `orderId` | X | 특정 주문의 체결 내역 |
| `startTime` | X | 시작 시간 (ms) |
| `endTime` | X | 종료 시간 (ms) |
| `fromId` | X | 시작 Trade ID |
| `limit` | X | 개수 (기본: 500, 최대: 1000) |

- Weight: 20 (orderId 없음), 5 (orderId 있음)

```json
// 응답 예시
[
  {
    "symbol": "BTCUSDT",
    "id": 28457,
    "orderId": 100234,
    "orderListId": -1,
    "price": "65000.00000000",
    "qty": "0.001000",
    "quoteQty": "65.00000000",
    "commission": "0.00000100",
    "commissionAsset": "BTC",
    "time": 1709250000000,
    "isBuyer": true,
    "isMaker": false,
    "isBestMatch": true
  }
]
```

### 5.3 미체결 주문 수 조회

```
GET /api/v3/rateLimit/order
```

- Weight: 40
- 현재 주문 Rate Limit 사용량 확인

---

## 6. WebSocket Streams

### 연결 정보

| 항목 | 값 |
|------|---|
| Base URL | `wss://stream.binance.com:9443` |
| 대체 URL | `wss://stream.binance.com:443` |
| 연결 유효시간 | 24시간 (이후 재연결 필요) |
| Ping/Pong | 1분 내 pong 미응답시 연결 해제 |
| 입력 메시지 제한 | 5 messages/sec |
| 스트림 제한 | 연결당 최대 1024개 |
| 연결 제한 | IP당 5분에 300개 |

### 단일 스트림 연결

```
wss://stream.binance.com:9443/ws/<streamName>
```

### 복합 스트림 연결

```
wss://stream.binance.com:9443/stream?streams=<streamName1>/<streamName2>/<streamName3>
```

### 주요 스트림 종류

#### 실시간 체결 (Trade)

```
<symbol>@trade
```

예: `btcusdt@trade`

#### 캔들스틱 (Kline)

```
<symbol>@kline_<interval>
```

예: `btcusdt@kline_1m`, `btcusdt@kline_5m`

- 250ms마다 업데이트 push

```json
// Kline 스트림 메시지
{
  "e": "kline",
  "E": 1709250000000,
  "s": "BTCUSDT",
  "k": {
    "t": 1709249940000,   // Kline start time
    "T": 1709249999999,   // Kline close time
    "s": "BTCUSDT",
    "i": "1m",            // Interval
    "o": "65000.00",      // Open
    "c": "65100.00",      // Close
    "h": "65150.00",      // High
    "l": "64980.00",      // Low
    "v": "12.345",        // Volume
    "n": 148,             // Number of trades
    "x": false,           // Is this kline closed?
    "q": "802469.13",     // Quote asset volume
    "V": "6.172",         // Taker buy base volume
    "Q": "401234.56"      // Taker buy quote volume
  }
}
```

#### 호가 (Depth)

```
<symbol>@depth<levels>         # 부분 호가 (levels: 5, 10, 20)
<symbol>@depth<levels>@100ms   # 100ms 업데이트
<symbol>@depth                 # 차분(diff) 호가
```

#### 개별 심볼 Ticker

```
<symbol>@ticker       # 24hr 전체 통계
<symbol>@miniTicker   # 24hr 축약 통계
<symbol>@bookTicker   # 최우선 호가
```

#### 전체 심볼 Ticker

```
!ticker@arr           # 전체 심볼 24hr ticker
!miniTicker@arr       # 전체 심볼 mini ticker
```

### 구독/해제 (동적 관리)

연결 후 JSON 메시지로 동적 구독 가능:

```json
// 구독
{
  "method": "SUBSCRIBE",
  "params": ["btcusdt@kline_1m", "btcusdt@depth20"],
  "id": 1
}

// 해제
{
  "method": "UNSUBSCRIBE",
  "params": ["btcusdt@depth20"],
  "id": 2
}
```

---

## 7. Rate Limits

### Rate Limit 유형

| 유형 | 설명 | 기준 |
|------|------|------|
| `RAW_REQUESTS` | 원시 요청 수 | IP 기준 |
| `REQUEST_WEIGHT` | 가중치 기반 요청 | IP 기준 |
| `ORDERS` | 주문 수 | 계정 기준 |

### 기본 제한

| 항목 | 제한 |
|------|------|
| IP Weight 제한 | 6,000 / 분 |
| 주문 수 제한 (단기) | 10회 / 10초 |
| 주문 수 제한 (장기) | 200,000회 / 24시간 |

### Weight 예시 (주요 엔드포인트)

| 엔드포인트 | Weight |
|-----------|--------|
| `GET /api/v3/ticker/price` | 2~4 |
| `GET /api/v3/ticker/24hr` | 2~80 |
| `GET /api/v3/depth` (limit<=100) | 5 |
| `GET /api/v3/depth` (limit=5000) | 250 |
| `GET /api/v3/klines` | 2 |
| `GET /api/v3/trades` | 25 |
| `POST /api/v3/order` | 1 |
| `GET /api/v3/account` | 20 |
| `GET /api/v3/myTrades` | 20 |
| `GET /api/v3/openOrders` (전체) | 80 |

### 응답 헤더로 사용량 확인

```
X-MBX-USED-WEIGHT-1m: 52         # 현재 1분 Weight 사용량
X-MBX-ORDER-COUNT-10s: 3         # 10초 주문 수
X-MBX-ORDER-COUNT-1d: 156        # 24시간 주문 수
```

### 제한 초과 시

- **429 Too Many Requests**: Rate limit 초과. 대기 후 재시도 필요
- **418 I'm a Teapot**: 반복 위반으로 IP 자동 차단 (수분~수일)

---

## 8. Python SDK

### 8.1 python-binance (비공식, 가장 인기)

> 최신 버전: 1.0.35 (2026-02-16 릴리스)
> GitHub: https://github.com/sammchardy/python-binance
> PyPI: https://pypi.org/project/python-binance/

#### 설치

```bash
pip install python-binance
# 빠른 JSON 파싱 (선택)
pip install orjson
```

#### 기본 사용법

```python
from binance.client import Client

client = Client(api_key="YOUR_API_KEY", api_secret="YOUR_SECRET_KEY")

# Testnet 사용
client = Client(api_key, api_secret, testnet=True)

# 미국 거래소 사용
client = Client(api_key, api_secret, tld="us")
```

#### 시장 데이터

```python
# 현재가
price = client.get_symbol_ticker(symbol="BTCUSDT")

# 24시간 통계
ticker = client.get_ticker(symbol="BTCUSDT")

# 호가
depth = client.get_order_book(symbol="BTCUSDT")

# 캔들스틱
klines = client.get_klines(symbol="BTCUSDT", interval=Client.KLINE_INTERVAL_1HOUR)

# 과거 캔들스틱 (날짜 문자열 지원)
klines = client.get_historical_klines("BTCUSDT", Client.KLINE_INTERVAL_1DAY, "1 Jan 2025")
```

#### 주문

```python
# 시장가 매수 (수량 기준)
order = client.order_market_buy(symbol="BTCUSDT", quantity=0.001)

# 시장가 매수 (금액 기준)
order = client.order_market_buy(symbol="BTCUSDT", quoteOrderQty=100)

# 시장가 매도
order = client.order_market_sell(symbol="BTCUSDT", quantity=0.001)

# 지정가 매수
order = client.order_limit_buy(
    symbol="BTCUSDT",
    quantity=0.001,
    price="60000"
)

# 지정가 매도
order = client.order_limit_sell(
    symbol="BTCUSDT",
    quantity=0.001,
    price="70000"
)

# OCO 매도 주문
order = client.create_oco_order(
    symbol="BTCUSDT",
    side="SELL",
    quantity=0.001,
    price="70000",            # 이익실현
    stopPrice="60000",        # 손절 트리거
    stopLimitPrice="59800",   # 손절 지정가
    stopLimitTimeInForce="GTC"
)
```

#### 주문 관리

```python
# 주문 조회
order = client.get_order(symbol="BTCUSDT", orderId=12345)

# 미체결 주문
orders = client.get_open_orders(symbol="BTCUSDT")

# 주문 취소
result = client.cancel_order(symbol="BTCUSDT", orderId=12345)

# 전체 주문 내역
all_orders = client.get_all_orders(symbol="BTCUSDT", limit=10)
```

#### 계좌 정보

```python
# 계좌 정보
account = client.get_account()

# 자산 잔고
balance = client.get_asset_balance(asset="BTC")

# 거래 내역
trades = client.get_my_trades(symbol="BTCUSDT")
```

#### WebSocket (비동기)

```python
import asyncio
from binance import AsyncClient, BinanceSocketManager

async def main():
    client = await AsyncClient.create(api_key, api_secret)
    bm = BinanceSocketManager(client)

    # Kline 스트림
    ks = bm.kline_socket("BTCUSDT", interval=Client.KLINE_INTERVAL_1MINUTE)
    async with ks as stream:
        while True:
            msg = await stream.recv()
            print(msg)

    await client.close_connection()

asyncio.run(main())
```

### 8.2 binance-connector-python (공식)

> GitHub: https://github.com/binance/binance-connector-python
> Binance 공식 Python connector

```bash
pip install binance-connector
```

```python
from binance.spot import Spot

client = Spot(api_key="YOUR_API_KEY", api_secret="YOUR_SECRET_KEY")

# 현재가
print(client.ticker_price("BTCUSDT"))

# 캔들스틱
print(client.klines("BTCUSDT", "1h"))

# 시장가 주문
print(client.new_order(symbol="BTCUSDT", side="BUY", type="MARKET", quantity=0.001))
```

### 라이브러리 비교

| 항목 | python-binance | binance-connector |
|------|:---:|:---:|
| 공식 여부 | 비공식 (커뮤니티) | 공식 |
| 인기도 | 높음 (8k+ stars) | 중간 |
| WebSocket 지원 | O (AsyncIO) | O |
| Futures 지원 | O | 별도 패키지 |
| 편의 메서드 | 풍부 | 기본적 |
| 문서화 | 양호 | 양호 |

---

## 9. Spot vs Futures 비교

| 항목 | Spot (현물) | USDT-M Futures (선물) |
|------|------------|---------------------|
| Base URL | `https://api.binance.com` | `https://fapi.binance.com` |
| API 경로 | `/api/v3/...` | `/fapi/v1/...`, `/fapi/v2/...` |
| WebSocket | `wss://stream.binance.com:9443` | `wss://fstream.binance.com` |
| 거래 방식 | 실물 자산 매수/매도 | 계약(Contract) 기반 |
| 레버리지 | 없음 (1x) | 1x ~ 125x |
| 공매도 | 불가 | 가능 (Short) |
| 포지션 개념 | 없음 (잔고 기반) | Long/Short 포지션 |
| 마진 | 해당 없음 | Cross / Isolated |
| 펀딩비 | 없음 | 8시간마다 발생 |
| 주문 유형 | 동일 기본 유형 | 추가 유형 (TRAILING_STOP_MARKET 등) |
| 계좌 엔드포인트 | `GET /api/v3/account` | `GET /fapi/v2/account` |
| 주문 엔드포인트 | `POST /api/v3/order` | `POST /fapi/v1/order` |
| 청산 | 없음 | 강제 청산 가능 |
| Python 패키지 | python-binance / binance-connector | binance-futures-connector |

### Futures 전용 주요 엔드포인트

| 엔드포인트 | 설명 |
|-----------|------|
| `POST /fapi/v1/leverage` | 레버리지 설정 |
| `POST /fapi/v1/marginType` | 마진 모드 변경 (Cross/Isolated) |
| `GET /fapi/v2/positionRisk` | 포지션 정보 조회 |
| `GET /fapi/v1/fundingRate` | 펀딩비 내역 |
| `GET /fapi/v1/premiumIndex` | Mark Price, 펀딩비율 |

---

## 10. 자동매매 활용 핵심 요약

### 필수 엔드포인트 (자동매매 봇 최소 구성)

| 기능 | 엔드포인트 | 용도 |
|------|-----------|------|
| 현재가 조회 | `GET /api/v3/ticker/price` | 실시간 가격 모니터링 |
| 캔들스틱 | `GET /api/v3/klines` | 기술적 분석용 OHLCV 데이터 |
| 시장가 주문 | `POST /api/v3/order` (MARKET) | 빠른 진입/청산 |
| 지정가 주문 | `POST /api/v3/order` (LIMIT) | 원하는 가격에 주문 |
| 손절/익절 | `POST /api/v3/orderList/oco` | 리스크 관리 |
| 주문 조회 | `GET /api/v3/order` | 주문 상태 확인 |
| 주문 취소 | `DELETE /api/v3/order` | 전략 변경시 주문 철회 |
| 미체결 주문 | `GET /api/v3/openOrders` | 활성 주문 관리 |
| 계좌 잔고 | `GET /api/v3/account` | 잔고 확인, 포지션 사이징 |
| 거래 내역 | `GET /api/v3/myTrades` | 성과 분석 |

### 실시간 데이터 (WebSocket 추천)

| 스트림 | 용도 |
|--------|------|
| `<symbol>@kline_<interval>` | 실시간 캔들 업데이트 (기술적 분석) |
| `<symbol>@trade` | 실시간 체결가 모니터링 |
| `<symbol>@depth20@100ms` | 호가 변화 모니터링 |
| `<symbol>@bookTicker` | 최우선 매수/매도 호가 |

### Rate Limit 관리 전략

1. **Weight 모니터링**: 응답 헤더 `X-MBX-USED-WEIGHT-1m` 확인
2. **효율적 폴링**: REST 대신 WebSocket 활용 (Weight 소모 없음)
3. **배치 요청**: 가능한 경우 여러 심볼을 한 번에 조회
4. **캐싱**: 자주 변하지 않는 데이터 (exchangeInfo 등) 캐시
5. **안전 마진**: 6000/분 제한의 70~80%만 사용 (여유 확보)

### 권장 아키텍처 패턴

```
[WebSocket] --> 실시간 가격/캔들 수신
     |
[전략 엔진] --> 매매 신호 생성
     |
[REST API] --> 주문 실행 (POST /api/v3/order)
     |
[모니터링] --> 주문 상태/잔고 확인 (GET)
```

---

## 참고 자료

- [Binance Spot API 공식 문서](https://developers.binance.com/docs/binance-spot-api-docs)
- [Binance API GitHub](https://github.com/binance/binance-spot-api-docs)
- [python-binance 문서](https://python-binance.readthedocs.io/en/latest/)
- [binance-connector-python GitHub](https://github.com/binance/binance-connector-python)
- [Binance API 서명 예시](https://github.com/binance/binance-signature-examples)
- [Binance Futures API](https://developers.binance.com/docs/derivatives)
