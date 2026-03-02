# Project Structure - auto-btc

```
auto-btc/
├── pyproject.toml                    # 프로젝트 메타데이터 + 의존성 (uv 기반)
├── .env / .env.example               # API 키 및 환경 변수
├── .gitignore
│
├── src/                              # 애플리케이션 소스
│   ├── __init__.py
│   │
│   ├── models/                       # Pydantic v2 데이터 모델 (7개 파일, 20+ 모델)
│   │   ├── enums.py                  #   Exchange, OrderSide, OrderType, SignalAction 등
│   │   ├── market.py                 #   Ticker, Candle, OrderBook, Trade, ExchangeInfo
│   │   ├── trading.py                #   Order, OrderRequest, OCOOrder
│   │   ├── portfolio.py              #   Balance, PortfolioAsset, PortfolioSummary
│   │   ├── strategy.py               #   Signal, StrategyConfig, StrategyResult
│   │   ├── risk.py                   #   RiskLimits, RiskCheckResult, Exposure, SafetyConfig
│   │   └── futures.py                #   FuturesPosition, FundingRate (Phase 3 예약)
│   │
│   ├── connectors/                   # 거래소 커넥터 (추상화 + 구현체)
│   │   ├── base.py                   #   ExchangeConnector ABC + TokenBucketRateLimiter
│   │   ├── binance_connector.py      #   Binance Spot REST (HMAC-SHA256, 1200 req/min)
│   │   ├── upbit_connector.py        #   Upbit REST (JWT, 30 req/sec)
│   │   └── websocket_manager.py      #   멀티 거래소 WebSocket (자동 재연결, 지수 백오프)
│   │
│   ├── mcp/                          # MCP 모듈 (Modular Core Platform)
│   │   ├── market_data.py            #   시세 조회: ticker, candles, orderbook, trades
│   │   ├── trading.py                #   주문 관리: place, cancel, OCO, cancel_all
│   │   ├── portfolio.py              #   포트폴리오: balance, summary, trade_history
│   │   ├── strategy.py               #   전략 CRUD + 실행 (레지스트리 기반)
│   │   └── risk.py                   #   리스크: 주문 검증, 손절/익절, 긴급 정지, 서킷 브레이커
│   │
│   ├── strategies/                   # 매매 전략 구현체 (BaseStrategy 상속)
│   │   ├── base.py                   #   BaseStrategy ABC + __init_subclass__ 자동 등록
│   │   ├── rsi_strategy.py           #   RSI 모멘텀 전략 (과매도 <30 BUY, 과매수 >70 SELL)
│   │   ├── bollinger_strategy.py     #   볼린저 밴드 평균 회귀 전략
│   │   ├── dca_strategy.py           #   Dollar-Cost Averaging 적립식 전략
│   │   ├── grid_strategy.py          #   그리드 트레이딩 (레인지 마켓)
│   │   └── sltp_strategy.py          #   자동 손절/익절 관리
│   │
│   ├── skills/                       # 워크플로우 레이어
│   │   └── auto_trade.py             #   AutoTradeSkill + TradeDecision (자동매매 루프)
│   │
│   ├── commands/                     # 사용자 인터페이스 레이어
│   │   ├── crypto_trade.py           #   /trade: 주문 생성/취소, 미체결 조회
│   │   ├── crypto_portfolio.py       #   /portfolio: 잔고, 요약, 거래 이력
│   │   └── crypto_market.py          #   /market: 시세, 캔들, 호가창
│   │
│   └── common/                       # 공통 유틸리티
│       ├── config.py                 #   Settings (pydantic-settings, .env 로드)
│       ├── logger.py                 #   structlog 설정
│       └── exceptions.py             #   커스텀 예외 (ExchangeError, RiskLimitError 등)
│
├── tests/                            # 테스트 (135개 전체 통과)
│   ├── conftest.py                   #   공통 fixture (mock connector 등)
│   ├── test_mcp/                     #   MCP 모듈 테스트 (strategy:16, risk:14, trading, portfolio)
│   ├── test_connectors/              #   커넥터 테스트 (upbit:28, websocket:25)
│   ├── test_strategies/              #   전략 테스트 (dca, grid, sltp:16)
│   ├── test_skills/                  #   스킬 테스트 (auto_trade:9)
│   └── test_commands/                #   커맨드 테스트 (commands:11)
│
├── docs/                             # 설계 문서
│   ├── architecture.md               #   전체 아키텍처 설계 (v1.1)
│   ├── binance-api-research.md       #   Binance API 리서치
│   ├── upbit-api-research.md         #   Upbit API 리서치
│   ├── additional-market-data.md     #   추가 시장 데이터 설계
│   └── safety-mechanisms.md          #   안전장치 메커니즘 설계
│
└── .serena/memories/                 # 프로젝트 메모리 (컨텍스트 유지)
    ├── projectBrief.md               #   프로젝트 개요
    ├── techContext.md                 #   기술 스택 상세
    ├── progress.md                   #   진행 상황 추적
    ├── dataflow.md                   #   데이터 흐름 설계
    ├── activeContext.md              #   현재 작업 컨텍스트
    └── api_doc.md                    #   API 문서 참조
```

## 파일 수 요약
| 디렉토리 | 파일 수 | 설명 |
|----------|--------|------|
| src/models/ | 7 | Pydantic 데이터 모델 |
| src/connectors/ | 4 | 거래소 연결 (ABC + 구현체 3개) |
| src/mcp/ | 5 | 핵심 비즈니스 모듈 |
| src/strategies/ | 6 | 매매 전략 (ABC + 구현체 5개) |
| src/skills/ | 1 | 자동매매 워크플로우 |
| src/commands/ | 3 | CLI 커맨드 |
| src/common/ | 3 | 공통 유틸리티 |
| tests/ | 12 | 테스트 모듈 (135 tests) |
| docs/ | 5 | 설계 문서 |
