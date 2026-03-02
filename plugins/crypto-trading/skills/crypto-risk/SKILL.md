---
name: crypto-risk
model: claude-sonnet-4-6
description: 리스크 관리. 리스크 상태 조회, 주문 검증, 긴급 정지를 수행합니다.
argument-hint: status|check|emergency|limits [PARAMS] [--exchange binance|upbit]
allowed-tools: Bash, Read
---

# 리스크 관리

**$ARGUMENTS** 리스크 작업을 수행합니다.

## 실행 단계

1. 아래 명령을 실행합니다 (어느 디렉토리에서든 실행 가능):
   ```bash
   PROJECT_ROOT=$(git rev-parse --show-toplevel)
   "$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/plugins/crypto-trading/skills/crypto-risk/scripts/run.py" $ARGUMENTS
   ```

2. 출력된 JSON에서 데이터를 추출하여 마크다운 테이블로 정리합니다.

## 액션

- `status` - 리스크 상태 조회 (노출도, 안전 상태)
- `check SYMBOL SIDE QTY PRICE` - 주문 리스크 검증
- `emergency` - 모든 미체결 주문 취소 + 포지션 정리 (**사용자 확인 필수**)
- `limits` - 현재 리스크 한도 조회 (`--set '{"key": value}'`: 변경)

## 출력 형식

### 리스크 상태
| 항목 | 값 |
|------|-----|
| 총 노출도 | $X,XXX.XX |
| 포지션 수 | N |
| 최대 포지션 비중 | X% |
| 일일 손익 | $XXX.XX |
| 리스크 등급 | LOW/MEDIUM/HIGH/CRITICAL |

### 리스크 검증
| 항목 | 결과 |
|------|------|
| 승인 | Yes/No |
| 경고 | ... |
| 최대 허용 수량 | X |
| 리스크 점수 | X/100 |
