# Quick Start - auto-btc

## 사전 요구사항
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (패키지 매니저)
- Binance API Key/Secret (Spot Trading 권한)
- Upbit API Key/Secret (선택)

## 1. 환경 설정

### 가상환경 생성 및 의존성 설치
```bash
cd auto-btc
uv venv .venv --python 3.12
source .venv/bin/activate   # Mac/Linux
uv sync
```

### 환경 변수 설정
```bash
cp .env.example .env
```

`.env` 파일 편집:
```env
BINANCE_API_KEY=your_binance_api_key
BINANCE_SECRET_KEY=your_binance_secret_key
UPBIT_ACCESS_KEY=your_upbit_access_key
UPBIT_SECRET_KEY=your_upbit_secret_key
```

## 2. 테스트 실행

```bash
# 전체 테스트 (135개)
python -m pytest

# 특정 모듈 테스트
python -m pytest tests/test_mcp/          # MCP 모듈
python -m pytest tests/test_connectors/   # 커넥터
python -m pytest tests/test_strategies/   # 전략
python -m pytest tests/test_skills/       # 스킬
python -m pytest tests/test_commands/     # 커맨드

# 커버리지 포함
python -m pytest --cov=src
```

## 3. 주요 컴포넌트 사용법

### 거래소 커넥터 초기화
```python
import asyncio
from src.connectors.binance_connector import BinanceConnector
from src.connectors.upbit_connector import UpbitConnector
from src.models.enums import Exchange

# Binance
binance = BinanceConnector(
    exchange=Exchange.BINANCE,
    api_key="YOUR_KEY",
    secret_key="YOUR_SECRET",
    testnet=True,  # 테스트넷 사용
)

# Upbit
upbit = UpbitConnector(
    exchange=Exchange.UPBIT,
    api_key="YOUR_KEY",
    secret_key="YOUR_SECRET",
)
```

### MCP 모듈 초기화
```python
from src.mcp.market_data import MarketDataMCP
from src.mcp.trading import TradingMCP
from src.mcp.portfolio import PortfolioMCP
from src.mcp.strategy import StrategyMCP
from src.mcp.risk import RiskManagementMCP

connectors = {Exchange.BINANCE: binance}

market_mcp = MarketDataMCP(connectors)
trading_mcp = TradingMCP(connectors)
portfolio_mcp = PortfolioMCP(connectors)
strategy_mcp = StrategyMCP(connectors, market_mcp)
risk_mcp = RiskManagementMCP(connectors, trading_mcp, portfolio_mcp)
```

### 자동매매 스킬 실행
```python
from src.skills.auto_trade import AutoTradeSkill

skill = AutoTradeSkill(strategy_mcp, risk_mcp, trading_mcp, portfolio_mcp)

# 단일 전략 실행
decision = await skill.execute_strategy("rsi_btc", dry_run=True)
print(decision.to_dict())

# 전체 활성 전략 실행
decisions = await skill.run_all(exchange=Exchange.BINANCE)

# 자동매매 루프 시작 (60초 간격)
await skill.start_auto_trade(interval_seconds=60)
```

## 4. 개발 워크플로우

### 새 전략 추가 방법
1. `src/strategies/` 에 파일 생성
2. `BaseStrategy` 상속, `name` 클래스 변수 설정
3. `initialize()`, `analyze()`, `get_order_params()` 구현
4. `__init_subclass__` 로 자동 레지스트리 등록됨

```python
# src/strategies/my_strategy.py
from src.strategies.base import BaseStrategy

class MyStrategy(BaseStrategy):
    name = "my_strategy"
    description = "커스텀 전략"
    parameters = {"period": 20}

    def initialize(self, config):
        self.period = config.get("period", 20)

    def analyze(self, candles, ticker):
        # 분석 로직 구현
        ...

    def get_order_params(self, signal, balance):
        # 주문 파라미터 생성
        ...
```

### 코드 린팅
```bash
ruff check src/ tests/
ruff format src/ tests/
```

## 5. 주의사항
- **Testnet 우선**: 실 거래 전 반드시 `testnet=True`로 검증
- **API 키 보안**: `.env` 파일은 `.gitignore`에 포함, 절대 커밋 금지
- **Rate Limit**: Binance 1200 req/min, Upbit 30 req/sec 자동 관리됨
- **Risk Limits**: 기본값 - 최대 포지션 크기 10%, 일일 손실 한도 5%
- **긴급 정지**: `risk_mcp.emergency_stop(exchange)` 로 전 주문 취소 + 포지션 청산
