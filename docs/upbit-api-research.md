# Upbit API Research Document

> 자동매매 시스템 구현을 위한 Upbit API 조사 문서
> 공식 문서: https://docs.upbit.com/

---

## 1. REST API 구조

### 기본 정보
- **Base URL**: `https://api.upbit.com`
- **API 버전**: v1
- **프로토콜**: HTTPS (TLS 1.2 이상, TLS 1.3 권장)
- **Content-Type**: `application/json` (Form 방식 미지원, 2022.03.01~)
- **WebSocket URL**: `wss://api.upbit.com/websocket/v1`

### API 분류
| 분류 | 설명 | 인증 필요 |
|------|------|-----------|
| Quotation API | 시세 조회 (마켓, 캔들, 체결, 티커, 호가) | X |
| Exchange API | 자산 조회, 주문, 주문 조회/취소 | O |

---

## 2. 인증 방식 (JWT)

### 개요
Exchange API 호출 시 JWT(JSON Web Token)을 생성하여 `Authorization` 헤더에 포함해야 한다.

### JWT 구조
- **Header**: `{"alg": "HS512", "typ": "JWT"}`
- **Signature**: HMAC-SHA512, Secret Key로 서명

### Payload - 파라미터 없는 요청
```json
{
  "access_key": "your-access-key",
  "nonce": "unique-uuid-v4"
}
```

### Payload - 파라미터 있는 요청
```json
{
  "access_key": "your-access-key",
  "nonce": "unique-uuid-v4",
  "query_hash": "sha512-hash-of-query-string",
  "query_hash_alg": "SHA512"
}
```

### Query Hash 생성 규칙
- **GET/DELETE**: 쿼리 스트링을 그대로 SHA512 해싱 (파라미터 순서 유지, URL 인코딩 X)
- **POST**: JSON body를 `key1=value1&key2=value2` 형태로 변환 후 해싱
- 배열 파라미터: `states[]=wait&states[]=watch` 형식

### Python 구현 예시
```python
import hashlib
import uuid
import jwt
import requests
from urllib.parse import urlencode, unquote

access_key = "your-access-key"
secret_key = "your-secret-key"

# 파라미터 없는 요청 (예: 계좌 조회)
payload = {
    "access_key": access_key,
    "nonce": str(uuid.uuid4())
}
token = jwt.encode(payload, secret_key, algorithm="HS512")
headers = {"Authorization": f"Bearer {token}"}
res = requests.get("https://api.upbit.com/v1/accounts", headers=headers)

# 파라미터 있는 요청 (예: 주문 생성)
params = {"market": "KRW-BTC", "side": "bid", "volume": "0.001", "price": "50000000", "ord_type": "limit"}
query_string = unquote(urlencode(params, doseq=True))

payload = {
    "access_key": access_key,
    "nonce": str(uuid.uuid4()),
    "query_hash": hashlib.sha512(query_string.encode("utf-8")).hexdigest(),
    "query_hash_alg": "SHA512"
}
token = jwt.encode(payload, secret_key, algorithm="HS512")
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}
res = requests.post("https://api.upbit.com/v1/orders", json=params, headers=headers)
```

### 보안 주의사항
- Secret Key는 Base64 인코딩되어 있지 않음 (디코딩 불필요)
- 매 요청마다 새로운 nonce(UUID) 생성 필수
- API 관리 대시보드에서 호출 IP 등록 권장

---

## 3. 시장 데이터 API (Quotation API)

> 인증 불필요. IP 기반 Rate Limit 적용.

### 3.1 마켓 코드 조회
- **Endpoint**: `GET /v1/market/all`
- **파라미터**: `isDetails` (boolean, 유의 종목 필드 포함 여부)
- **응답 예시**:
```json
[
  {
    "market": "KRW-BTC",
    "korean_name": "비트코인",
    "english_name": "Bitcoin",
    "market_warning": "NONE"
  }
]
```

### 3.2 캔들 조회

#### 분(Minutes) 캔들
- **Endpoint**: `GET /v1/candles/minutes/{unit}`
- **unit**: 1, 3, 5, 15, 10, 30, 60, 240
- **파라미터**:

| 파라미터 | 필수 | 설명 |
|---------|------|------|
| market | O | 마켓 코드 (예: KRW-BTC) |
| to | X | 마지막 캔들 시각 (yyyy-MM-dd'T'HH:mm:ss) |
| count | X | 캔들 수 (최대 200) |

#### 일(Day) 캔들
- **Endpoint**: `GET /v1/candles/days`
- **파라미터**: market, to, count, convertingPriceUnit

#### 주(Week) 캔들
- **Endpoint**: `GET /v1/candles/weeks`
- **파라미터**: market, to, count

#### 월(Month) 캔들
- **Endpoint**: `GET /v1/candles/months`
- **파라미터**: market, to, count

#### 캔들 응답 예시
```json
[
  {
    "market": "KRW-BTC",
    "candle_date_time_utc": "2024-01-15T00:00:00",
    "candle_date_time_kst": "2024-01-15T09:00:00",
    "opening_price": 58000000.0,
    "high_price": 59500000.0,
    "low_price": 57800000.0,
    "trade_price": 59200000.0,
    "candle_acc_trade_price": 125000000000.0,
    "candle_acc_trade_volume": 2150.5,
    "timestamp": 1705276800000
  }
]
```

### 3.3 현재가 (Ticker) 조회
- **Endpoint**: `GET /v1/ticker`
- **파라미터**: `markets` (필수, 쉼표 구분. 예: `KRW-BTC,KRW-ETH`)
- **응답 주요 필드**:

| 필드 | 설명 |
|------|------|
| market | 마켓 코드 |
| trade_price | 현재가 |
| change | 전일 대비 (RISE/EVEN/FALL) |
| change_rate | 전일 대비 변화율 |
| change_price | 전일 대비 변화 금액 |
| trade_volume | 최근 거래량 |
| acc_trade_price_24h | 24시간 누적 거래대금 |
| acc_trade_volume_24h | 24시간 누적 거래량 |
| highest_52_week_price | 52주 최고가 |
| lowest_52_week_price | 52주 최저가 |
| timestamp | 타임스탬프 |

### 3.4 호가 (Orderbook) 조회
- **Endpoint**: `GET /v1/orderbook`
- **파라미터**: `markets` (필수, 쉼표 구분)
- **응답 예시**:
```json
[
  {
    "market": "KRW-BTC",
    "timestamp": 1705276800000,
    "total_ask_size": 12.345,
    "total_bid_size": 15.678,
    "orderbook_units": [
      {
        "ask_price": 59300000.0,
        "bid_price": 59200000.0,
        "ask_size": 0.5,
        "bid_size": 0.8
      }
    ]
  }
]
```

### 3.5 최근 체결 내역
- **Endpoint**: `GET /v1/trades/ticks`
- **파라미터**:

| 파라미터 | 필수 | 설명 |
|---------|------|------|
| market | O | 마켓 코드 |
| to | X | 마지막 체결 시각 (HH:mm:ss) |
| count | X | 체결 개수 (최대 500) |
| cursor | X | 페이지네이션 커서 |
| daysAgo | X | 최근 체결 날짜 기준 (0~7) |

---

## 4. 주문 API (Exchange API)

> JWT 인증 필수. 계정 기반 Rate Limit 적용.

### 4.1 주문 가능 정보 조회
- **Endpoint**: `GET /v1/orders/chance`
- **파라미터**: `market` (필수)
- **응답 주요 필드**:
  - `bid_fee`: 매수 수수료율
  - `ask_fee`: 매도 수수료율
  - `market`: 마켓 정보 (id, name, ask/bid 제약 등)
  - `bid_account`: 매수 시 사용할 계좌 (currency, balance, locked)
  - `ask_account`: 매도 시 사용할 계좌

### 4.2 주문 생성
- **Endpoint**: `POST /v1/orders`
- **Rate Limit**: 초당 8회

#### 파라미터

| 파라미터 | 필수 | 타입 | 설명 |
|---------|------|------|------|
| market | O | string | 마켓 코드 (예: KRW-BTC) |
| side | O | string | `bid`(매수) / `ask`(매도) |
| volume | 조건부 | string | 주문 수량 |
| price | 조건부 | string | 주문 가격 또는 총액 |
| ord_type | O | string | `limit` / `price` / `market` / `best` |
| identifier | X | string | 사용자 지정 주문 ID (재사용 불가) |
| time_in_force | X | string | `ioc` / `fok` / `post_only` |

#### 주문 유형별 파라미터

| 유형 | ord_type | side | volume | price | 설명 |
|------|----------|------|--------|-------|------|
| 지정가 매수 | `limit` | `bid` | O | O | 지정 가격에 지정 수량 매수 |
| 지정가 매도 | `limit` | `ask` | O | O | 지정 가격에 지정 수량 매도 |
| 시장가 매수 | `price` | `bid` | X | O (총액) | 총액 기준 즉시 매수 |
| 시장가 매도 | `market` | `ask` | O | X | 보유 수량 즉시 매도 |
| 최유리 매수 | `best` | `bid` | X | O | ioc/fok 필수 |
| 최유리 매도 | `best` | `ask` | O | X | ioc/fok 필수 |

#### 응답 예시 (201 Created)
```json
{
  "uuid": "cdd92199-2897-4e14-9571-f45a578b5678",
  "side": "bid",
  "ord_type": "limit",
  "price": "50000000",
  "state": "wait",
  "market": "KRW-BTC",
  "created_at": "2024-01-15T12:00:00+09:00",
  "volume": "0.001",
  "remaining_volume": "0.001",
  "executed_volume": "0",
  "trades_count": 0
}
```

### 4.3 주문 조회

#### 개별 주문 조회
- **Endpoint**: `GET /v1/orders/{order_id}`
- **파라미터**: `order_id` (path) 또는 `identifier` (query)

#### 주문 목록 조회 (ID 기반)
- **Endpoint**: `GET /v1/orders`
- **파라미터**: order_ids 배열

#### 미체결 주문 조회
- **Endpoint**: `GET /v1/orders/open`
- **파라미터**: market, state, page, limit, order_by

#### 체결 완료 주문 조회
- **Endpoint**: `GET /v1/orders/closed`
- **파라미터**: market, state, start_time, end_time, limit, order_by

### 4.4 주문 취소

#### 개별 취소
- **Endpoint**: `DELETE /v1/orders/{order_id}`

#### 다건 취소 (ID 지정)
- **Endpoint**: `DELETE /v1/orders`
- **파라미터**: order_ids 배열

#### 일괄 취소
- **Endpoint**: `DELETE /v1/orders/batch`
- **Rate Limit**: 2초당 1회

### 4.5 주문 수정 (Cancel & New)
- **Endpoint**: `POST /v1/orders/cancel-and-new`
- 기존 주문 취소 + 새 주문 생성을 원자적으로 수행

---

## 5. 계좌/자산 API

### 5.1 전체 계좌 조회
- **Endpoint**: `GET /v1/accounts`
- **응답 예시**:
```json
[
  {
    "currency": "KRW",
    "balance": "1000000.0",
    "locked": "0.0",
    "avg_buy_price": "0",
    "avg_buy_price_modified": false,
    "unit_currency": "KRW"
  },
  {
    "currency": "BTC",
    "balance": "0.005",
    "locked": "0.001",
    "avg_buy_price": "55000000",
    "avg_buy_price_modified": false,
    "unit_currency": "KRW"
  }
]
```

**주요 필드**:
| 필드 | 설명 |
|------|------|
| currency | 화폐 코드 |
| balance | 주문 가능 수량/금액 |
| locked | 주문 중 묶여 있는 수량/금액 |
| avg_buy_price | 매수 평균가 |
| unit_currency | 평단가 기준 화폐 |

---

## 6. Rate Limits (요청 수 제한)

### Quotation API (IP 기반)

| 그룹 | 초당 제한 | 분당 제한 | 대상 엔드포인트 |
|------|----------|----------|----------------|
| market | 10회 | 600회 | 마켓 코드 조회 |
| candle | 10회 | 600회 | 캔들 조회 (분/일/주/월) |
| trade | 10회 | 600회 | 최근 체결 내역 |
| ticker | 10회 | 600회 | 현재가 조회 |
| orderbook | 10회 | 600회 | 호가 조회 |

### Exchange API (계정 기반)

| 그룹 | 초당 제한 | 분당 제한 | 대상 엔드포인트 |
|------|----------|----------|----------------|
| default | 30회 | 900회 | 계좌 조회, 주문 조회 등 |
| order | 8회 | 200회 | 주문 생성, 취소 후 재주문 |
| order-test | 8회 | 200회 | 주문 테스트 |
| order-cancel-all | 0.5회 (2초당 1회) | - | 일괄 주문 취소 |

### WebSocket

| 항목 | 제한 |
|------|------|
| 연결 | 5회/초 |
| 메시지 전송 | 5회/초, 100회/분 |
| 측정 단위 | 비인증: IP 기반 / 인증: 계정 기반 |

### Rate Limit 모니터링
- 응답 헤더 `Remaining-Req` 확인: `group=order; min=190; sec=7`
- 초과 시: HTTP 429 (Too Many Requests)
- 지속 초과 시: HTTP 418 (IP/계정 차단 가능)

---

## 7. WebSocket API (실시간 데이터)

### 연결
```
wss://api.upbit.com/websocket/v1
```

### 요청 형식
```json
[
  {"ticket": "unique-ticket-id"},
  {"type": "ticker", "codes": ["KRW-BTC", "KRW-ETH"]},
  {"format": "DEFAULT"}
]
```

### 구독 타입
| 타입 | 설명 |
|------|------|
| ticker | 현재가 (스냅샷 + 실시간) |
| orderbook | 호가 (스냅샷 + 실시간, 최대 15호가) |
| trade | 체결 (스냅샷 + 실시간) |

### 옵션
- `isOnlySnapshot`: true이면 스냅샷만 수신
- `isOnlyRealtime`: true이면 실시간만 수신
- 둘 다 생략 시 스냅샷 + 실시간 모두 수신

---

## 8. Python SDK - pyupbit

### 설치
```bash
pip install pyupbit
```
> 의존성: `pyjwt`, `requests`

### Quotation API (인증 불필요)

```python
import pyupbit

# 마켓 코드 조회
tickers = pyupbit.get_tickers()                    # 전체
krw_tickers = pyupbit.get_tickers(fiat="KRW")      # KRW 마켓만
btc_tickers = pyupbit.get_tickers(fiat="BTC")      # BTC 마켓만

# 현재가 조회
price = pyupbit.get_current_price("KRW-BTC")                         # 단일: float
prices = pyupbit.get_current_price(["KRW-BTC", "KRW-ETH"])           # 복수: dict (최대 100개)

# OHLCV (캔들) 데이터 - pandas DataFrame 반환
df = pyupbit.get_ohlcv("KRW-BTC")                                     # 일봉 200개
df = pyupbit.get_ohlcv("KRW-BTC", interval="minute1", count=50)       # 1분봉 50개
df = pyupbit.get_ohlcv("KRW-BTC", interval="minute60", count=100)     # 60분봉 100개
df = pyupbit.get_ohlcv("KRW-BTC", interval="week")                    # 주봉
df = pyupbit.get_ohlcv("KRW-BTC", to="20240115")                      # 특정 날짜까지
# interval 옵션: day, minute1, minute3, minute5, minute10, minute15, minute30, minute60, minute240, week, month

# 호가 조회
orderbook = pyupbit.get_orderbook("KRW-BTC")
orderbooks = pyupbit.get_orderbook(ticker=["KRW-BTC", "KRW-ETH"])

# 일봉 기준 시간 변경
df = pyupbit.get_daily_ohlcv_from_base("KRW-BTC", base=12)  # 12시 기준
```

### Exchange API (인증 필요)

```python
import pyupbit

access = "your-access-key"
secret = "your-secret-key"
upbit = pyupbit.Upbit(access, secret)

# === 자산 조회 ===
balances = upbit.get_balances()                 # 전체 보유 자산
krw = upbit.get_balance("KRW")                  # 원화 잔고
btc = upbit.get_balance("KRW-BTC")              # BTC 보유량

# === 주문 가능 정보 ===
chance = upbit.get_chance("KRW-BTC")            # 수수료, 최소/최대 주문 등

# === 매수 주문 ===
# 지정가 매수: 10 XRP를 613원에
ret = upbit.buy_limit_order("KRW-XRP", 613, 10)

# 시장가 매수: 10,000원어치
ret = upbit.buy_market_order("KRW-XRP", 10000)

# === 매도 주문 ===
# 지정가 매도: 20 XRP를 600원에
ret = upbit.sell_limit_order("KRW-XRP", 600, 20)

# 시장가 매도: 30 XRP 전량 시장가 매도
ret = upbit.sell_market_order("KRW-XRP", 30)

# === 주문 조회 ===
orders = upbit.get_order("KRW-BTC")                           # 미체결 주문
done = upbit.get_order("KRW-BTC", state="done")               # 체결 완료
detail = upbit.get_order("50e184b3-9b4f-...-30318e3ff10a")     # UUID로 조회

# === 주문 취소 ===
upbit.cancel_order("50e184b3-9b4f-...-30318e3ff10a")
```

### WebSocket (실시간 데이터)

```python
from pyupbit import WebSocketManager

# 실시간 현재가
wm = WebSocketManager("ticker", ["KRW-BTC"])
for _ in range(10):
    data = wm.get()
    print(data)
wm.terminate()

# 실시간 호가
wm = WebSocketManager("orderbook", ["KRW-BTC", "KRW-ETH"])
data = wm.get()
wm.terminate()

# 실시간 체결
wm = WebSocketManager("trade", ["KRW-BTC"])
data = wm.get()
wm.terminate()
```

---

## 9. KRW 마켓 vs BTC 마켓

| 항목 | KRW 마켓 | BTC 마켓 |
|------|----------|----------|
| 마켓 코드 | `KRW-BTC`, `KRW-ETH` | `BTC-ETH`, `BTC-XRP` |
| 기준 통화 | 원화 (KRW) | 비트코인 (BTC) |
| 가격 단위 | 원화 | BTC (사토시) |
| 주요 용도 | 원화로 직접 매매 | BTC로 알트코인 매매 |
| 거래량 | 높음 (주력) | 상대적 낮음 |
| 자동매매 적합성 | 높음 (원화 기준 손익 계산 용이) | 중간 (BTC 가격 변동 고려 필요) |
| 수수료 | 동일 (0.05% 기본) | 동일 |

### 마켓 코드 형식
- 형식: `{기준통화}-{대상통화}`
- 예: `KRW-BTC` = 원화로 비트코인 거래
- 예: `BTC-ETH` = 비트코인으로 이더리움 거래

### 자동매매 시 고려사항
- KRW 마켓이 거래량이 풍부하여 슬리피지가 적음
- BTC 마켓은 BTC 가격 변동에 따른 이중 리스크 존재
- USDT 마켓도 일부 종목에서 지원됨

---

## 10. 자동매매 핵심 API 요약

### 필수 API (우선 구현)
1. **GET /v1/accounts** - 잔고 확인
2. **GET /v1/ticker** - 현재가 조회
3. **GET /v1/candles/minutes/{unit}** - 기술적 분석용 캔들 데이터
4. **POST /v1/orders** - 매수/매도 주문
5. **GET /v1/orders/open** - 미체결 주문 확인
6. **DELETE /v1/orders/{order_id}** - 미체결 주문 취소

### 보조 API (선택 구현)
7. **GET /v1/orderbook** - 호가 분석 (유동성 확인)
8. **GET /v1/orders/chance** - 주문 가능 정보 (수수료, 최소 주문 등)
9. **WebSocket ticker** - 실시간 가격 모니터링
10. **GET /v1/trades/ticks** - 체결 내역 분석

### Rate Limit 고려 설계
- 주문: 초당 8회 제한 -> 주문 간 최소 125ms 간격 유지
- 시세 조회: 초당 10회 제한 -> 조회 간 최소 100ms 간격 유지
- `Remaining-Req` 헤더로 잔여 요청 수 모니터링 권장
- 429 응답 시 백오프(backoff) 로직 구현 필요
