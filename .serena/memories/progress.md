# Project Progress - auto-btc

## 2026-03-01: CUBIG Plugin Marketplace Structure Complete
- Reorganized to CUBIG-Plugin-Marketplace standard
- Created .claude-plugin/marketplace.json
- Moved 6 skills to plugins/crypto-trading/skills/
- Moved 3 commands to plugins/crypto-trading/commands/
- Updated all SKILL.md files to CUBIG format
- Updated all run.py sys.path calculations (5-level structure)
- Status: COMPLETE

## 2026-03-01: Phase 1+2 Core Libraries Complete
- 5 MCPs fully implemented and tested
- 2 exchange connectors (Binance, Upbit) + WebSocket
- 5 trading strategies (RSI, Bollinger, DCA, Grid, SLTP)
- 7 model files with 20+ Pydantic classes
- Risk management system with circuit breaker
- 135 unit + integration tests passing
- Status: COMPLETE

## 2026-03-02: crypto-rebalance 스킬 추가 + 절대경로 제거
- 신규 스킬: plugins/crypto-trading/skills/crypto-rebalance/
  - scripts/run.py: scan / compare / suggest 3개 서브커맨드
  - SKILL.md: 워크플로우 기반 문서화
  - marketplace.json에 등록, .skill 패키지 생성
- 7개 SKILL.md 절대경로 → 상대경로 전환
  - 방식: `PROJECT_ROOT=$(git rev-parse --show-toplevel)` 기반
  - 대상: crypto-price, portfolio, trade, risk, strategy, websocket, rebalance
- Status: COMPLETE

## Phase 3 (Planned)
- Binance Futures implementation
- Advanced Analytics MCP
- Backtesting framework
- Performance dashboard
- Historical data management
- Production deployment (Docker, CI/CD)
