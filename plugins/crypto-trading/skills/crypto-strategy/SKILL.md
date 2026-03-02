---
name: crypto-strategy
model: claude-sonnet-4-6
description: 트레이딩 전략 관리. 전략 목록 조회, 실행, 생성, 삭제를 수행합니다.
argument-hint: list|run|create|delete [TARGET] [SYMBOL] [--dry-run] [--active] [--params '{}']
allowed-tools: Bash, Read
---

# 전략 관리

**$ARGUMENTS** 전략 작업을 수행합니다.

## 실행 단계

1. 아래 명령을 실행합니다 (어느 디렉토리에서든 실행 가능):
   ```bash
   PROJECT_ROOT=$(git rev-parse --show-toplevel)
   "$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/plugins/crypto-trading/skills/crypto-strategy/scripts/run.py" $ARGUMENTS
   ```

2. 출력된 JSON에서 데이터를 추출하여 마크다운 테이블로 정리합니다.

## 액션

- `list` - 전략 목록 조회 (`--active`: 활성 전략만)
- `run STRATEGY_ID` - 전략 실행 (`--dry-run`: 시뮬레이션)
- `create TYPE SYMBOL` - 새 전략 생성 (TYPE: rsi, bollinger, dca, grid, sltp)
- `delete STRATEGY_ID` - 전략 삭제

## 출력 형식

### 전략 목록
| ID | 이름 | 타입 | 심볼 | 활성 | 파라미터 |
|----|------|------|------|------|---------|

### 전략 실행 결과
| 전략 | 신호 | 강도 | 사유 | 추천가 | 추천수량 |
|------|------|------|------|--------|---------|

## 참고
- `--exchange` 미지정 시 `.env`의 `DEFAULT_EXCHANGE` 사용
- 지원 전략: RSI, Bollinger Band, DCA, Grid, Stop-Loss/Take-Profit
