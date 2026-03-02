# Project Brief - auto-btc

## 프로젝트 개요
- **이름**: auto-btc
- **목적**: Binance + Upbit 멀티 거래소 암호화폐 자동매매 시스템
- **언어/버전**: Python 3.11+, asyncio 기반 비동기 아키텍처

## 핵심 기술 스택
- **HTTP/WS**: aiohttp (REST), websockets (실시간 스트리밍)
- **데이터 검증**: Pydantic v2 (20+ 모델)
- **인증**: HMAC-SHA256 (Binance), JWT (Upbit)
- **로깅**: structlog (구조화 로깅)
- **기술 분석**: ta 라이브러리 (RSI, Bollinger 등)

## 주요 기능 (Phase 1 + 2 완료)
- **멀티 거래소 지원**: Binance Spot + Upbit REST/WebSocket 통합
- **5가지 매매 전략**: RSI, Bollinger Bands, DCA, Grid, Stop-Loss/Take-Profit
- **리스크 관리**: 포지션 크기 제한, 일일 손실 한도, 서킷 브레이커, 긴급 정지
- **자동매매 스킬**: 전략 실행 -> 신호 분석 -> 리스크 검증 -> 주문 실행 워크플로우
- **커맨드 인터페이스**: 거래(trade), 포트폴리오(portfolio), 시장 데이터(market) 커맨드

## 아키텍처 패턴
- **3-계층 구조**: MCP (데이터) -> Skills (비즈니스 로직) -> Commands (UI)
- **추상화**: ExchangeConnector ABC + BaseStrategy 자동 레지스트리 패턴
- **안전장치**: Balance Check, Duplicate Prevention, Circuit Breaker, Kill Switch

## 현재 상태
- **Phase 1 + 2**: 완료 (135 tests passed, 0 failed)
- **Phase 3 미착수**: Futures, Backtesting, Analytics, Production 배포 대기
