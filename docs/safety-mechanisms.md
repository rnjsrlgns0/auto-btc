# 안전장치 (Safety Mechanisms) 조사 보고서

자동매매 시스템에서 자산을 보호하기 위한 안전장치의 구현 가능성을 Binance와 Upbit 거래소별로 조사한 결과입니다.

---

## 1. Binance 안전장치 (네이티브 API 지원)

### 1.1 STOP_LOSS / STOP_LOSS_LIMIT 주문

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 API (`POST /api/v3/order`) |
| **구현 난이도** | 하 |
| **우선순위** | 필수 |

**동작 방식:**
- **STOP_LOSS (시장가):** stopPrice에 도달하면 즉시 시장가 주문으로 전환. 실행이 거의 보장되지만 슬리피지 발생 가능
- **STOP_LOSS_LIMIT (지정가):** stopPrice에 도달하면 지정가 주문을 오더북에 등록. 가격 통제 가능하나 체결 미보장

**트리거 규칙:**
- STOP_LOSS SELL: `stopPrice` < 현재 시장가
- STOP_LOSS BUY: `stopPrice` > 현재 시장가

**제약사항 및 주의점:**
- STOP_LOSS_LIMIT은 급격한 가격 변동 시 체결되지 않을 수 있음 (가격이 limit price를 빠르게 관통)
- stopPrice와 limit price 간 적절한 갭 설정 필요
- 거래량이 적은 심볼에서는 시장가 주문도 큰 슬리피지 발생 가능

### 1.2 TAKE_PROFIT / TAKE_PROFIT_LIMIT 주문

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 API (`POST /api/v3/order`) |
| **구현 난이도** | 하 |
| **우선순위** | 권장 |

**동작 방식:**
- STOP_LOSS와 반대 방향으로 동작
- TAKE_PROFIT SELL: `stopPrice` > 현재 시장가 (이익 실현)
- 목표 수익에 도달하면 자동으로 포지션 청산

**제약사항:**
- STOP_LOSS와 동일한 슬리피지 리스크 적용
- 단독으로는 손실 방어 불가 (OCO와 결합 필요)

### 1.3 OCO (One-Cancels-the-Other) 주문

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 API (`POST /api/v3/order/oco`) |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**동작 방식:**
- 두 개의 주문을 동시에 배치: LIMIT_MAKER (이익 실현) + STOP_LOSS/STOP_LOSS_LIMIT (손절)
- 한 쪽이 체결되면 다른 쪽은 자동 취소

**제약사항:**
- 양 쪽 주문의 수량(quantity)이 동일해야 함
- OCO 주문은 EXCHANGE_MAX_ORDERS 및 MAX_NUM_ORDERS 필터에 2개로 카운트
- trailingDelta는 STOP_LOSS 레그에만 적용 가능 (TAKE_PROFIT 레그에는 적용 불가)
- 심볼별 가격 필터(PERCENT_PRICE, MIN_NOTIONAL 등) 준수 필요

**실패 케이스:**
- 양쪽 가격이 모두 현재가 범위 내에 있지 않으면 주문 거부
- 급격한 갭 하락 시 STOP_LOSS_LIMIT이 체결되지 않을 수 있음

### 1.4 Trailing Stop (trailingDelta)

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 API (trailingDelta 파라미터) |
| **구현 난이도** | 중 |
| **우선순위** | 권장 |

**동작 방식:**
- trailingDelta: BPS(basis points) 단위로 지정 (100 BPS = 1%)
- 가격이 유리한 방향으로 움직이면 stop price가 자동으로 따라감
- stopPrice 파라미터는 선택사항: 지정 시 해당 가격 도달 후부터 추적 시작

**제약사항:**
- TRAILING_DELTA 필터 범위 내 값만 허용
- OCO와 결합 시 STOP_LOSS 레그에만 적용 가능
- 네트워크 지연으로 인한 실제 체결 가격 차이 발생 가능

### 1.5 Futures 주문 타입

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 API (`POST /fapi/v1/order`) |
| **구현 난이도** | 중 |
| **우선순위** | 필수 (선물 거래 시) |

**지원 주문 타입:**
- **STOP_MARKET:** stopPrice 도달 시 시장가 주문 실행
- **TAKE_PROFIT_MARKET:** 목표가 도달 시 시장가 주문 실행
- **TRAILING_STOP_MARKET:** 콜백율(callbackRate) 기반 추적 손절
- **STOP / TAKE_PROFIT:** 지정가 버전

**가격 보호 메커니즘 (Price Protection):**
- 조건부 주문 실행 시 MARK_PRICE와 CONTRACT_PRICE의 차이가 `triggerProtect` 값을 초과하면 주문 거부
- 극단적 시장 상황에서 비정상적 가격 체결 방지

**closePosition 파라미터:**
```python
# 포지션 전체 청산
order = client.futures_create_order(
    symbol='BTCUSDT',
    side='BUY',  # SHORT 포지션 청산 시
    type='STOP_MARKET',
    closePosition='true',
    stopPrice=25000
)
```

### 1.6 강제 청산(Liquidation) 보호

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 + 소프트웨어 혼합 |
| **구현 난이도** | 상 |
| **우선순위** | 필수 (선물 거래 시) |

**주의사항:**
- Stop Loss 주문이 있어도 청산을 완전히 방지하지 못할 수 있음
- 청산가는 마진 비율에 따라 동적으로 변동
- Mark Price를 트리거로 사용하는 것이 권장됨 (청산가와 연동)
- 소프트웨어에서 마진 비율을 모니터링하고 위험 수준 접근 시 포지션 축소 로직 필요

---

## 2. Upbit 안전장치 (소프트웨어 구현 필요)

### 2.1 네이티브 주문 타입 현황

Upbit API가 지원하는 주문 타입:
- `limit`: 지정가 주문
- `price`: 시장가 매수 (총액 지정)
- `market`: 시장가 매도 (수량 지정)
- `best`: 최유리 지정가 주문

**Stop Loss / Take Profit 주문은 API에서 네이티브로 지원하지 않음.**

웹/앱에서는 "예약 주문" 기능이 있으나, 이는 모니터링 가격 도달 시 주문을 제출하는 방식이며 API로는 직접 사용 불가.

### 2.2 소프트웨어 레벨 Stop Loss 구현

#### 방법 A: WebSocket 가격 모니터링 + 시장가 주문 트리거

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 (WebSocket + REST API) |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**구현 방식:**
```python
# 개념적 구현
async def websocket_stop_loss(symbol, stop_price, quantity):
    ws = await connect_upbit_websocket()
    await ws.send(json.dumps([
        {"ticket": "stop-loss-monitor"},
        {"type": "trade", "codes": [symbol]}
    ]))

    while True:
        data = await ws.recv()
        trade = json.loads(data)
        current_price = trade['trade_price']

        if current_price <= stop_price:
            # 시장가 매도 주문 실행
            place_market_sell_order(symbol, quantity)
            break
```

**장점:**
- 실시간 가격 수신 (지연 최소화)
- 서버 부하 낮음 (Push 방식)
- 여러 심볼 동시 모니터링 가능

**단점:**
- WebSocket 연결 유지 필요 (120초 Idle Timeout)
- 연결 끊김 시 모니터링 공백 발생
- Ping/Pong 또는 주기적 메시지로 연결 유지 필요

#### 방법 B: 폴링 기반 가격 감시

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 (REST API 폴링) |
| **구현 난이도** | 하 |
| **우선순위** | 선택 (보조 수단) |

**구현 방식:**
```python
def polling_stop_loss(symbol, stop_price, quantity, interval=1):
    while True:
        ticker = get_ticker(symbol)
        current_price = ticker['trade_price']

        if current_price <= stop_price:
            place_market_sell_order(symbol, quantity)
            break

        time.sleep(interval)
```

**장점:**
- 구현 단순
- 연결 관리 불필요
- 재시작 용이

**단점:**
- 폴링 간격만큼 지연 발생 (1초 폴링 시 최대 1초 지연)
- API Rate Limit 소모 (초당 10회 제한)
- 여러 심볼 모니터링 시 Rate Limit 소진 빠름

#### 방법 비교

| 기준 | WebSocket | 폴링 |
|------|-----------|------|
| 지연시간 | ~10ms | ~1000ms |
| Rate Limit 소모 | 없음 | 높음 |
| 구현 복잡도 | 중 | 하 |
| 안정성 | 연결 관리 필요 | 높음 |
| 멀티 심볼 | 우수 | 제한적 |
| 권장 용도 | 주요 모니터링 | 백업/폴백 |

**권장 전략: WebSocket을 주요 수단으로, 폴링을 폴백으로 이중화 구현**

### 2.3 슬리피지 리스크 및 대응

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**리스크:**
- 시장가 주문 시 오더북 깊이에 따라 예상보다 낮은 가격에 체결
- 급락 시 호가 스프레드 확대로 슬리피지 증가
- 대량 주문 시 가격 충격(Price Impact) 발생

**대응 방안:**
1. **주문 분할:** 대량 주문을 여러 소량 주문으로 분할 실행
2. **슬리피지 한도 설정:** 예상 체결가 대비 허용 범위 초과 시 주문 보류
3. **지정가 주문 활용:** 시장가 대신 현재가 근처 지정가 주문 (체결 미보장 트레이드오프)
4. **오더북 깊이 확인:** 주문 전 오더북 조회하여 충분한 유동성 확인

### 2.4 네트워크 장애 시 안전장치

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 상 |
| **우선순위** | 필수 |

**보장 방법:**
1. **이중화 연결:** 다중 네트워크 경로 (WiFi + 유선 + 모바일)
2. **재연결 로직:** 지수 백오프(Exponential Backoff)로 자동 재연결
3. **상태 복구:** 재연결 후 현재 포지션/가격 확인 및 필요 시 즉시 Stop Loss 실행
4. **Heartbeat 감시:** 일정 시간 데이터 미수신 시 연결 끊김 감지
5. **포지션 크기 제한:** 네트워크 장애 대비 최대 포지션 크기를 보수적으로 설정
6. **보수적 진입:** 모니터링 불가 시 신규 진입 차단

---

## 3. 공통 안전장치

### 3.1 Circuit Breaker (서킷 브레이커)

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**구현 내용:**
- 단기간(예: 1분) 내 가격 변동률이 임계치(예: 5%) 초과 시 거래 중단
- 거래소 연결 실패 시 자동 거래 중단
- 비정상적 시장 데이터 감지 시 거래 중단 (예: 가격이 0이거나 비정상적으로 큰 값)

**트리거 조건 예시:**
```python
CIRCUIT_BREAKER_CONFIG = {
    'price_change_threshold': 0.05,  # 5% 급변
    'price_change_window': 60,        # 60초 이내
    'consecutive_losses': 3,          # 연속 3회 손실
    'max_spread_pct': 0.02,          # 스프레드 2% 초과
    'cooldown_period': 300,           # 5분 쿨다운
}
```

**제약사항:**
- 정상적인 급등/급락도 차단할 수 있음
- 쿨다운 기간 동안 기회 손실 가능

### 3.2 최대 손실 한도

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**구현 내용:**
```python
LOSS_LIMITS = {
    'daily_max_loss_pct': 0.03,      # 일일 최대 손실 3%
    'weekly_max_loss_pct': 0.07,     # 주간 최대 손실 7%
    'monthly_max_loss_pct': 0.15,    # 월간 최대 손실 15%
    'per_trade_max_loss_pct': 0.02,  # 건당 최대 손실 2%
    'max_drawdown_pct': 0.20,        # 최대 낙폭 20%
}
```

- 각 기간별 누적 손실이 한도에 도달하면 자동매매 중단
- 총 자산 대비 최대 낙폭(Max Drawdown) 모니터링
- 한도 초과 시 기존 포지션 청산 + 신규 진입 차단

### 3.3 포지션 사이징 제한

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 하 |
| **우선순위** | 필수 |

**구현 내용:**
- 단일 포지션: 총 자산의 일정 비율 이내 (예: 10%)
- 총 노출: 전체 포지션 합계 제한 (예: 총 자산의 50%)
- 레버리지 제한: 최대 레버리지 상한 설정
- 주문 전 잔고 대비 주문 크기 검증

### 3.4 Rate Limit 초과 방지

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**거래소별 Rate Limit:**

| 거래소 | 주문 요청 | 일반 요청 | 가중치 |
|--------|-----------|-----------|--------|
| Binance | 100회/10초, 200,000회/24시간 | 6,000 weight/분 | 엔드포인트별 상이 |
| Upbit | 8회/초, 200회/분 | 30회/초, 900회/분 | 없음 (횟수 기반) |

**구현 방법:**
- Token Bucket 또는 Sliding Window 알고리즘으로 요청 속도 제어
- 안전 마진 적용 (Rate Limit의 70-80%만 사용)
- 응답 헤더의 Remaining 정보 활용하여 동적 조절
- 429 응답 시 지수 백오프로 재시도
- 엔드포인트별 별도 카운터 관리

**제약사항:**
- Binance의 weight 시스템은 엔드포인트마다 다르므로 정확한 추적 필요
- 418 (IP Ban) 방지를 위해 429 수신 후 즉시 백오프 필수

### 3.5 API 연결 끊김 대응

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**구현 내용:**
1. **연결 상태 모니터링:** Heartbeat/Ping-Pong으로 연결 상태 확인
2. **자동 재연결:** 지수 백오프 (1s, 2s, 4s, 8s, ... 최대 60s)
3. **상태 동기화:** 재연결 후 미체결 주문/포지션 상태 확인
4. **안전 모드 전환:** 장시간 연결 불가 시 보수적 모드 전환 (신규 진입 차단)
5. **알림 발송:** 연결 끊김 시 관리자에게 즉시 알림

**Upbit WebSocket 특이사항:**
- 120초 Idle Timeout: 데이터 송수신 없으면 연결 종료
- Ping/Pong으로 연결 유지 필요
- WebSocket 연결: 5회/초, 100회/분 제한

### 3.6 중복 주문 방지

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**구현 내용:**
1. **주문 ID 관리:** 고유 Client Order ID 부여하여 중복 방지
2. **상태 추적:** 주문 상태 머신 (PENDING -> SUBMITTED -> FILLED/CANCELLED)
3. **동시성 제어:** Lock/Mutex로 동시 주문 방지
4. **냉각 기간:** 동일 심볼에 대해 최소 간격 설정
5. **Binance newClientOrderId:** 중복 주문 방지에 활용 가능

**제약사항:**
- 네트워크 타임아웃 시 주문 제출 여부 불확실 -> 미체결 주문 조회로 확인 필요
- Upbit는 clientOrderId를 지원하지 않으므로 자체 관리 필요

### 3.7 잔고 부족 체크

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 하 |
| **우선순위** | 필수 |

**구현 내용:**
- 주문 전 가용 잔고 조회
- 주문 금액 + 수수료 + 안전 마진 계산
- 최소 유지 잔고(Reserve) 설정 (예: 총 잔고의 5%)
- 잔고 부족 시 주문 거부 및 로깅

---

## 4. 비상 정지 (Kill Switch)

### 4.1 미체결 주문 일괄 취소

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 API + 소프트웨어 |
| **구현 난이도** | 하 |
| **우선순위** | 필수 |

**Binance:**
- Spot: `DELETE /api/v3/openOrders` (심볼별 전체 취소)
- Futures: `DELETE /fapi/v1/allOpenOrders` (심볼별 전체 취소)
- Auto-Cancel (Kill Switch): `POST /fapi/v1/countdownCancelAll` - 카운트다운 방식 자동 취소
  - Heartbeat 미전송 시 자동으로 모든 주문 취소
  - 시스템 장애 대비 최후 안전장치로 활용

**Upbit:**
- 개별 주문 취소: `DELETE /v1/order` (uuid 또는 identifier 지정)
- 일괄 취소 API 없음 -> 미체결 주문 목록 조회 후 순차 취소 필요
- Rate Limit(8회/초) 고려하여 취소 순서 최적화

### 4.2 모든 포지션 즉시 청산

| 항목 | 내용 |
|------|------|
| **구현 방법** | 네이티브 API + 소프트웨어 |
| **구현 난이도** | 중 |
| **우선순위** | 필수 |

**Binance Futures:**
```python
# 모든 포지션 조회 후 반대 방향 시장가 주문
positions = client.futures_position_information()
for pos in positions:
    if float(pos['positionAmt']) != 0:
        side = 'SELL' if float(pos['positionAmt']) > 0 else 'BUY'
        client.futures_create_order(
            symbol=pos['symbol'],
            side=side,
            type='MARKET',
            quantity=abs(float(pos['positionAmt']))
        )
```

**Binance Spot / Upbit:**
- 보유 자산 조회 -> 각 자산별 시장가 매도 주문
- 순차 실행 필요 (Rate Limit 준수)

### 4.3 자동매매 즉시 중단

| 항목 | 내용 |
|------|------|
| **구현 방법** | 소프트웨어 |
| **구현 난이도** | 하 |
| **우선순위** | 필수 |

**구현 내용:**
1. **글로벌 플래그:** `is_trading_enabled = False` 설정
2. **신호 처리:** SIGTERM/SIGINT 핸들러에서 안전 종료 수행
3. **웹 인터페이스:** 비상 정지 버튼 제공
4. **순서:** 신규 진입 차단 -> 미체결 주문 취소 -> 포지션 청산 -> 시스템 종료

**Kill Switch 실행 순서:**
```
1. is_trading_enabled = False  (신규 주문 즉시 차단)
2. Cancel all open orders       (미체결 주문 취소)
3. Close all positions          (포지션 시장가 청산)
4. Log emergency shutdown       (비상 종료 로깅)
5. Send alert notification      (관리자 알림 발송)
```

---

## 5. 구현 우선순위 요약

### Phase 1: 핵심 안전장치 (필수)

| 안전장치 | Binance | Upbit | 구현 난이도 |
|----------|---------|-------|-------------|
| Stop Loss | 네이티브 API | 소프트웨어 (WebSocket) | 하~중 |
| OCO 주문 | 네이티브 API | 소프트웨어 | 중 |
| 잔고 부족 체크 | 소프트웨어 | 소프트웨어 | 하 |
| 중복 주문 방지 | 소프트웨어 | 소프트웨어 | 중 |
| Rate Limit 방지 | 소프트웨어 | 소프트웨어 | 중 |
| Kill Switch | 네이티브+소프트웨어 | 소프트웨어 | 하~중 |
| 최대 손실 한도 | 소프트웨어 | 소프트웨어 | 중 |
| 포지션 사이징 | 소프트웨어 | 소프트웨어 | 하 |

### Phase 2: 강화 안전장치 (권장)

| 안전장치 | Binance | Upbit | 구현 난이도 |
|----------|---------|-------|-------------|
| Take Profit | 네이티브 API | 소프트웨어 | 하~중 |
| Trailing Stop | 네이티브 API | 소프트웨어 | 중 |
| Circuit Breaker | 소프트웨어 | 소프트웨어 | 중 |
| API 연결 끊김 대응 | 소프트웨어 | 소프트웨어 | 중 |
| 네트워크 이중화 | 소프트웨어 | 소프트웨어 | 상 |

### Phase 3: 고급 안전장치 (선택)

| 안전장치 | Binance | Upbit | 구현 난이도 |
|----------|---------|-------|-------------|
| Futures 청산 보호 | 네이티브+소프트웨어 | N/A | 상 |
| Auto-Cancel Heartbeat | 네이티브 API | N/A | 중 |
| 슬리피지 최적화 | 소프트웨어 | 소프트웨어 | 상 |

---

## 6. 참고 자료

- [Binance Spot API - Trading Endpoints](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/trading-endpoints)
- [Binance Trailing Stop FAQ](https://developers.binance.com/docs/binance-spot-api-docs/faqs/trailing-stop-faq)
- [Binance Futures Auto-Cancel All Open Orders](https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/Auto-Cancel-All-Open-Orders)
- [Binance API Rate Limits](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/limits)
- [Upbit Open API 문서](https://docs.upbit.com/kr/reference/new-order)
- [Upbit Rate Limits](https://docs.upbit.com/kr/reference/rate-limits)
- [Upbit WebSocket Best Practices](https://global-docs.upbit.com/docs/websocket-best-practice)
