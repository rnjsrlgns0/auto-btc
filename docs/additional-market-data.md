# 추가 마켓 데이터 소스 조사

현재 아키텍처에 포함된 기본 데이터(Ticker, OHLCV, Orderbook, Trades, 24h Stats) 외에
자동매매 시스템에서 활용 가능한 추가 데이터 소스를 정리한 문서입니다.

---

## 1. Binance 추가 데이터 (Spot)

### 1.1 Exchange Info

- **엔드포인트**: `GET /api/v3/exchangeInfo`
- **Weight**: 20
- **제공 데이터**:
  - `symbols[]`: symbol, status, baseAsset, quoteAsset, baseAssetPrecision, quoteAssetPrecision
  - `orderTypes`: 지원 주문 유형 (LIMIT, MARKET, STOP_LOSS_LIMIT 등)
  - `filters[]`: PRICE_FILTER(minPrice, maxPrice, tickSize), LOT_SIZE(minQty, maxQty, stepSize), MIN_NOTIONAL, NOTIONAL 등
  - `isSpotTradingAllowed`, `isMarginTradingAllowed`
  - `permissions`, `permissionSets`
  - `defaultSelfTradePreventionMode`
- **Rate Limit**: IP weight 20 per request
- **활용 방안**:
  - 주문 전 최소 주문량/가격 단위 검증 (필수)
  - 거래쌍 상태(TRADING/HALT) 확인
  - 동적 필터 값 캐싱 (시작 시 1회 호출 + 주기적 갱신)

### 1.2 Aggregate Trades (집계 체결)

- **엔드포인트**: `GET /api/v3/aggTrades`
- **Weight**: 1 (단일 요청 기준, 2 for limited)
- **파라미터**: symbol(필수), fromId, startTime, endTime, limit(default 500, max 1000)
- **제공 데이터**:
  - `a`: Aggregate tradeId
  - `p`: Price
  - `q`: Quantity
  - `f`: First tradeId
  - `l`: Last tradeId
  - `T`: Timestamp
  - `m`: Was the buyer the maker? (매수자가 maker인지)
  - `M`: Best price match
- **Rate Limit**: IP weight 2 (startTime/endTime 사용 시), 그 외 1
- **활용 방안**:
  - 개별 체결 대비 압축된 데이터로 효율적 분석
  - Taker 방향 분석 (매수/매도 압력 판단)
  - 대량 체결(고래 거래) 감지: q 값이 평균 대비 큰 거래 필터링

### 1.3 Rolling Window 통계

- **엔드포인트**: `GET /api/v3/ticker`
- **Weight**: 단일 심볼 4, 전체 200 (windowSize 미지정 시)
- **파라미터**: symbol, symbols, windowSize (1m~7d, 예: "1h", "4h")
- **제공 데이터**:
  - priceChange, priceChangePercent
  - weightedAvgPrice
  - openPrice, highPrice, lowPrice, lastPrice
  - volume, quoteVolume
  - openTime, closeTime
  - firstId, lastId, count (체결 건수)
- **Rate Limit**: IP weight 4 per symbol
- **활용 방안**:
  - 1시간/4시간 단위 실시간 변동성 추적
  - 24시간 통계 외 다양한 시간 프레임 분석
  - 단기 모멘텀 지표 계산

### 1.4 UI Klines

- **엔드포인트**: `GET /api/v3/uiKlines`
- **Weight**: 2
- **제공 데이터**: 표준 Klines와 동일하나 최적화된 표현 (수정된 캔들 데이터)
- **활용 방안**: 차트 UI 렌더링 최적화 (자동매매에서는 표준 Klines로 충분)

---

## 2. Binance Futures 전용 데이터

### 2.1 Mark Price & Funding Rate

- **엔드포인트**: `GET /fapi/v1/premiumIndex`
- **Weight**: 1 (symbol 지정), 10 (전체)
- **제공 데이터**:
  - `symbol`, `markPrice`, `indexPrice`
  - `estimatedSettlePrice` (결제 1시간 전 유용)
  - `lastFundingRate` (최근 펀딩비율)
  - `interestRate`
  - `nextFundingTime`
- **Rate Limit**: IP weight 1~10
- **활용 방안**:
  - 펀딩비율 기반 방향성 판단 (높은 양수 = 롱 과열)
  - Spot-Futures 차익거래 (basis trade)
  - Mark Price vs Last Price 괴리율 모니터링

### 2.2 Funding Rate History

- **엔드포인트**: `GET /fapi/v1/fundingRate`
- **파라미터**: symbol, startTime, endTime, limit(default 100, max 1000)
- **제공 데이터**: symbol, fundingRate, fundingTime, markPrice
- **활용 방안**:
  - 펀딩비율 추세 분석
  - 과거 패턴과 현재 비교 (과열/침체 판단)

### 2.3 Open Interest (미결제약정)

- **엔드포인트**:
  - `GET /fapi/v1/openInterest` (현재값, Weight 1)
  - `GET /futures/data/openInterestHist` (히스토리, Weight 1)
- **파라미터**: symbol(필수), period("5m","15m","30m","1h","2h","4h","6h","12h","1d"), limit(default 30, max 500)
- **제공 데이터**: symbol, sumOpenInterest, sumOpenInterestValue, timestamp
- **활용 방안**:
  - OI 증가 + 가격 상승 = 강한 상승 추세 확인
  - OI 증가 + 가격 하락 = 하락 추세 강화 신호
  - 급격한 OI 변화 = 대규모 포지션 청산/진입 감지

### 2.4 Long/Short Ratio

- **엔드포인트**:
  - `GET /futures/data/topLongShortAccountRatio` (상위 트레이더 계좌 기준)
  - `GET /futures/data/topLongShortPositionRatio` (상위 트레이더 포지션 기준)
  - `GET /futures/data/globalLongShortAccountRatio` (전체 시장)
- **파라미터**: symbol(필수), period("5m"~"1d"), limit(default 30, max 500)
- **제공 데이터**: symbol, longShortRatio, longAccount, shortAccount, timestamp
- **활용 방안**:
  - 시장 센티먼트 지표 (극단적 편향 = 반전 신호)
  - 상위 트레이더 vs 전체 시장 비교 (스마트 머니 추적)

### 2.5 Taker Buy/Sell Volume

- **엔드포인트**: `GET /futures/data/takerlongshortRatio`
- **파라미터**: symbol(필수), period("5m"~"1d"), limit(default 30, max 500)
- **제공 데이터**: buySellRatio, buyVol, sellVol, timestamp
- **활용 방안**:
  - 실시간 매수/매도 압력 판단
  - 가격 대비 Taker 방향 다이버전스 감지

### 2.6 Liquidation Data

- **엔드포인트**:
  - WebSocket: `wss://fstream.binance.com/ws/<symbol>@forceOrder` (실시간)
  - REST: `GET /fapi/v1/allForceOrders` (최근 7일, Weight 20/50)
- **제공 데이터**: symbol, side, orderType, timeInForce, origQty, price, avgPrice, status, time
- **활용 방안**:
  - 대규모 청산 이벤트 = 가격 급변 신호
  - 청산 캐스케이드 감지 (연속 청산 발생 시 추가 변동성 예상)

### 2.7 Composite Index Info

- **엔드포인트**: `GET /fapi/v1/indexInfo`
- **Weight**: 1
- **제공 데이터**: symbol, baseAssetList(구성 자산, 가중치)
- **활용 방안**: 인덱스 구성 자산 분석, 리밸런싱 기반 차익거래

---

## 3. Upbit 추가 데이터

### 3.1 마켓 유의종목 정보

- **엔드포인트**: `GET /v1/market/all?isDetails=true`
- **제공 데이터**:
  - `market`: 마켓 코드 (예: "KRW-BTC")
  - `korean_name`, `english_name`: 한글/영문 이름
  - `market_warning`: 유의종목 여부 ("NONE" / "CAUTION")
  - `market_event`: 이벤트 정보
    - `warning`: 유의종목 세부 사유 (true/false)
    - `caution`: 주의 항목 상세
      - `PRICE_FLUCTUATIONS`: 가격 급등락
      - `TRADING_VOLUME_SOARING`: 거래량 급등
      - `DEPOSIT_AMOUNT_SOARING`: 입금량 급증
      - `GLOBAL_PRICE_DIFFERENCES`: 글로벌 가격 차이
      - `CONCENTRATION_OF_SMALL_ACCOUNTS`: 소액 계좌 집중
- **Rate Limit**: 초당 10회 (Exchange API 기준)
- **활용 방안**:
  - 유의종목 자동 필터링 (거래 제외 목록 관리)
  - 가격 급등락/거래량 급등 주의 종목 조기 감지
  - 리스크 관리 자동화 (유의종목 진입 시 경고/차단)

### 3.2 캔들 데이터 (다양한 시간 프레임)

- **엔드포인트**:
  - 분봉: `GET /v1/candles/minutes/{unit}` (unit: 1, 3, 5, 10, 15, 30, 60, 240)
  - 일봉: `GET /v1/candles/days`
  - 주봉: `GET /v1/candles/weeks`
  - 월봉: `GET /v1/candles/months`
- **파라미터**: market(필수), to(마지막 캔들 시각), count(최대 200)
- **제공 데이터**: market, candle_date_time_utc/kst, opening_price, high_price, low_price, trade_price, candle_acc_trade_price, candle_acc_trade_volume
- **Rate Limit**: 초당 10회
- **활용 방안**: 멀티 타임프레임 분석 (MTF), 장기 추세 분석

### 3.3 WebSocket 커스텀 호가 단위

- **엔드포인트**: WebSocket `wss://api.upbit.com/websocket/v1`
- **추가 기능**: 호가 단위 커스터마이징
  - 코드 포맷: `{marketCode}.{count}` (예: "KRW-BTC.5")
  - 최대 15단계까지 호가 레벨 지정 가능
- **활용 방안**:
  - 필요한 호가 깊이만 구독하여 데이터 효율성 극대화
  - 좁은 호가(5단계) = 스캘핑, 넓은 호가(15단계) = 대량 주문 분석

### 3.4 WebSocket SIMPLE 포맷

- **설명**: 기본(DEFAULT) 포맷 외 SIMPLE 포맷 지원
- **차이**: JSON 키를 축약 (예: `type` -> `ty`, `trade_price` -> `tp`)
- **활용 방안**: 데이터 전송량 감소로 저지연 처리에 유리

---

## 4. 외부 데이터 소스

### 4.1 Fear & Greed Index (Alternative.me)

- **엔드포인트**: `GET https://api.alternative.me/fng/`
- **파라미터**:
  - `limit`: 반환 결과 수 (default 1, 0=전체)
  - `format`: "json" 또는 "csv"
  - `date_format`: "us", "cn", "kr", "world"
- **제공 데이터**:
  - `value`: 0~100 (0=극단적 공포, 100=극단적 탐욕)
  - `value_classification`: "Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed"
  - `timestamp`: 측정 시각
- **Rate Limit**: 60 requests/min (10분 윈도우)
- **비용**: 완전 무료 (상업적 사용 포함)
- **활용 방안**:
  - 시장 극단 감성 시 역방향 전략 (극단적 공포 = 매수 기회)
  - 포지션 사이즈 조절 (공포/탐욕 수준에 따라)
  - 다른 기술적 지표와 결합한 종합 판단

### 4.2 CoinGecko API

- **Base URL**: `https://api.coingecko.com/api/v3/`
- **주요 엔드포인트**:
  - `/coins/{id}`: 상세 코인 정보 (시총, 거래량, 소셜 데이터)
  - `/coins/{id}/market_chart`: 가격/시총/거래량 히스토리
  - `/coins/markets`: 시총 순위 목록
  - `/global`: 전체 시장 통계 (전체 시총, BTC 도미넌스 등)
  - `/search/trending`: 트렌딩 코인
- **제공 데이터**:
  - 시가총액, 24h 거래량, 유통량/총발행량
  - 개발자 지표: GitHub stars, forks, commits
  - 소셜 지표: Twitter followers, Reddit subscribers
  - ATH/ATL 정보
  - BTC 도미넌스
- **Rate Limit**:
  - Free (Demo): 5~15 calls/min (조건에 따라 변동), Demo 등록 시 30 calls/min
  - Paid: 500~1,000 calls/min
- **활용 방안**:
  - BTC 도미넌스 추적 (알트코인 시즌 판단)
  - 소셜/개발 활동 데이터로 펀더멘탈 보조 지표
  - 트렌딩 코인 자동 모니터링

### 4.3 CoinGlass (Derivatives Data)

- **Base URL**: `https://open-api-v3.coinglass.com/api/`
- **주요 엔드포인트**:
  - Fear & Greed Index
  - Open Interest (다중 거래소 통합)
  - Liquidation 통합 데이터
  - Funding Rate 비교
- **제공 데이터**: 여러 거래소 통합 파생상품 데이터
- **활용 방안**:
  - 다중 거래소 OI/Funding Rate 비교
  - 글로벌 청산 데이터 모니터링

### 4.4 On-chain Data

#### Glassnode
- **URL**: `https://api.glassnode.com/v1/metrics/`
- **주요 메트릭**:
  - `transactions/transfers_volume_sum`: 전송 볼륨
  - `distribution/exchange_net_position_change`: 거래소 순 포지션 변화
  - `market/mvrv`: MVRV 비율
  - `mining/hash_rate_mean`: 해시레이트
- **Rate Limit**: Free tier 제한적 (일부 메트릭만, 24h 이전 데이터)
- **비용**: Free tier 존재, Pro $29/month~

#### CryptoQuant
- **URL**: `https://api.cryptoquant.com/v1/`
- **주요 메트릭**:
  - Exchange Inflow/Outflow (거래소 입출금량)
  - Exchange Reserve (거래소 보유량)
  - Miner Flow (채굴자 흐름)
  - Fund Flow Ratio
- **활용 방안**:
  - 거래소 대량 입금 = 매도 압력 선행 지표
  - 거래소 보유량 감소 = 장기 보유 의향 (강세 신호)
  - 채굴자 매도 패턴 추적

### 4.5 LunarCrush (소셜 미디어 감성 데이터)

- **Base URL**: `https://lunarcrush.com/api3/`
- **제공 데이터**:
  - 4,000+ 크립토 자산의 실시간 소셜 미디어 분석
  - 소셜 볼륨, 감성 스코어, 인게이지먼트
  - 인플루언서 활동 분석
  - Galaxy Score (종합 소셜 점수)
- **Rate Limit**: API Pro/Enterprise 플랜 필요 (유료)
- **활용 방안**:
  - 소셜 볼륨 급증 = 가격 변동 선행 지표
  - 감성 분석 기반 포지션 조절
  - 인플루언서 활동과 가격 상관관계 분석

---

## 5. Cross-Exchange Arbitrage 데이터

Binance와 Upbit 간 차익거래에 유용한 데이터 조합:

| 데이터 | Binance | Upbit | 용도 |
|--------|---------|-------|------|
| 실시간 가격 | WebSocket ticker | WebSocket ticker | 김치 프리미엄 계산 |
| 호가 깊이 | Orderbook (5/10/20) | Orderbook (최대 15단계) | 슬리피지 예측 |
| 체결 내역 | aggTrades | trades | 체결 속도/방향 비교 |
| 거래쌍 정보 | exchangeInfo | market/all | 거래 가능 여부 확인 |
| 유의종목 | - | market_warning | 리스크 필터링 |

**활용 전략**:
- Binance 글로벌 가격 vs Upbit KRW 가격 스프레드 모니터링
- 김치 프리미엄 실시간 추적 및 알림
- 두 거래소 간 호가 깊이 비교로 유동성 분석

---

## 6. 데이터 우선순위 및 구현 권장 순서

### 필수 (Phase 1)
1. **Binance Exchange Info** - 주문 검증에 필수
2. **Upbit 유의종목 정보** - 리스크 관리에 필수
3. **Binance Aggregate Trades** - 체결 분석 고도화

### 권장 (Phase 2)
4. **Binance Futures: Open Interest** - 시장 방향성 핵심 지표
5. **Binance Futures: Funding Rate** - 선물 시장 센티먼트
6. **Binance Futures: Long/Short Ratio** - 포지션 편향 분석
7. **Fear & Greed Index** - 무료, 간편한 센티먼트 지표

### 선택 (Phase 3)
8. **CoinGecko 시장 데이터** - BTC 도미넌스, 시총 순위
9. **Binance Rolling Window** - 다중 시간 프레임 통계
10. **On-chain 데이터** - 거래소 입출금 흐름
11. **LunarCrush 소셜 데이터** - 소셜 감성 분석

---

## 7. Rate Limit 종합 정리

| 소스 | 무료 Rate Limit | 비고 |
|------|----------------|------|
| Binance Spot | 6,000 weight/min (IP) | 엔드포인트별 weight 다름 |
| Binance Futures | 2,400 weight/min (IP) | 엔드포인트별 weight 다름 |
| Upbit REST | 초당 10회 (Exchange API) | 주문 API는 초당 8회 |
| Alternative.me | 60 req/min | 완전 무료 |
| CoinGecko Free | 5~15 calls/min | Demo 등록 시 30 calls/min |
| Glassnode Free | 제한적 | 일부 메트릭, 24h 이전 데이터만 |
| CryptoQuant | 플랜별 상이 | Free tier 제한적 |
| LunarCrush | 유료 플랜 필요 | API Pro 이상 |

---

*작성일: 2026-03-01*
*참고: 각 API의 Rate Limit 및 엔드포인트는 변경될 수 있으므로 공식 문서를 주기적으로 확인하세요.*
