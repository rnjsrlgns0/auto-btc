# Project Flow - auto-btc

## 1. 시스템 전체 아키텍처

```mermaid
graph TB
    subgraph Commands["Commands Layer (사용자 인터페이스)"]
        CT[crypto_trade]
        CP[crypto_portfolio]
        CM[crypto_market]
    end

    subgraph Skills["Skills Layer (워크플로우)"]
        AT[AutoTradeSkill]
        TD[TradeDecision]
    end

    subgraph MCP["MCP Layer (핵심 모듈)"]
        SM[StrategyMCP]
        RM[RiskManagementMCP]
        TM[TradingMCP]
        PM[PortfolioMCP]
        MD[MarketDataMCP]
    end

    subgraph Connectors["Exchange Connectors"]
        BC[BinanceConnector]
        UC[UpbitConnector]
        WS[WebSocketManager]
    end

    subgraph External["External APIs"]
        BA[Binance REST API]
        BWS[Binance WebSocket]
        UA[Upbit REST API]
        UWS[Upbit WebSocket]
    end

    CT --> TM
    CP --> PM
    CM --> MD

    AT --> SM
    AT --> RM
    AT --> TM
    AT --> PM
    AT --> TD

    SM --> MD
    RM --> PM
    RM --> TM

    TM --> BC
    TM --> UC
    PM --> BC
    PM --> UC
    MD --> BC
    MD --> UC

    WS --> BWS
    WS --> UWS
    BC --> BA
    UC --> UA
```

## 2. 자동매매 실행 흐름

```mermaid
sequenceDiagram
    participant User
    participant ATS as AutoTradeSkill
    participant SMCP as StrategyMCP
    participant RMCP as RiskManagementMCP
    participant TMCP as TradingMCP
    participant PMCP as PortfolioMCP
    participant EX as Exchange API

    User->>ATS: execute_strategy(strategy_id)

    ATS->>SMCP: run_strategy(strategy_id)
    SMCP->>EX: get_candles() + get_ticker()
    EX-->>SMCP: Candle[] + Ticker
    SMCP-->>ATS: StrategyResult (Signal)

    Note over ATS: HOLD 신호 -> 스킵
    Note over ATS: 강도 < 0.3 -> 스킵

    ATS->>PMCP: get_portfolio_summary()
    PMCP->>EX: get_balances()
    EX-->>PMCP: Balance[]
    PMCP-->>ATS: PortfolioSummary

    Note over ATS: 주문 수량 계산 (총 자산 5%)

    ATS->>RMCP: check_risk(symbol, side, qty, price)
    Note over RMCP: 긴급 정지 확인
    Note over RMCP: 서킷 브레이커 확인
    Note over RMCP: 포지션 크기 확인
    Note over RMCP: 일일 손실 확인
    Note over RMCP: 최대 포지션 수 확인
    RMCP-->>ATS: RiskCheckResult

    alt approved=true
        ATS->>TMCP: place_order()
        TMCP->>EX: POST /order
        EX-->>TMCP: Order
        TMCP-->>ATS: Order
        ATS-->>User: TradeDecision (executed=true)
    else approved=false
        ATS-->>User: TradeDecision (skipped_reason)
    end
```

## 3. 리스크 관리 체계

```mermaid
flowchart TD
    A[주문 요청] --> B{긴급 정지 활성?}
    B -- Yes --> REJECT1[거부: 긴급 정지]
    B -- No --> C{서킷 브레이커 발동?}

    C -- Yes --> REJECT2[거부: 서킷 브레이커]
    C -- No --> D{포지션 크기 초과?}

    D -- Yes --> W1[경고 추가]
    D -- No --> E{일일 손실 한도 초과?}

    W1 --> E
    E -- Yes --> W2[경고 추가]
    E -- No --> F{최대 포지션 수 도달?}

    W2 --> F
    F -- Yes --> W3[경고 추가]
    F -- No --> G{최대 주문 금액 초과?}

    W3 --> G
    G -- Yes --> W4[경고 추가]
    G -- No --> H{경고 존재?}

    W4 --> H
    H -- Yes --> REJECT3[거부: 리스크 한도 초과]
    H -- No --> APPROVE[승인: 주문 실행]

    subgraph Emergency["긴급 정지 프로세스"]
        ES1[미체결 주문 전체 취소]
        ES2[보유 포지션 시장가 청산]
        ES3[긴급 정지 플래그 활성화]
        ES1 --> ES2 --> ES3
    end
```

## 4. 거래소 커넥터 인증 흐름

```mermaid
flowchart LR
    subgraph Binance["Binance (HMAC-SHA256)"]
        B1[파라미터 정렬] --> B2[Query String 생성]
        B2 --> B3[HMAC-SHA256 서명]
        B3 --> B4[signature 파라미터 추가]
        B4 --> B5[X-MBX-APIKEY 헤더]
    end

    subgraph Upbit["Upbit (JWT)"]
        U1[파라미터 해싱] --> U2[SHA-512 query_hash 생성]
        U2 --> U3[JWT Payload 구성]
        U3 --> U4[HS256 토큰 서명]
        U4 --> U5[Bearer 토큰 헤더]
    end

    subgraph RateLimit["Rate Limiting"]
        RL1[TokenBucketRateLimiter]
        RL2["Binance: 20 req/sec"]
        RL3["Upbit: 30 req/sec"]
        RL4[토큰 소진 시 대기]
        RL1 --> RL2
        RL1 --> RL3
        RL1 --> RL4
    end
```
