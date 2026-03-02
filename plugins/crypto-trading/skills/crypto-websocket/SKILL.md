---
name: crypto-websocket
model: claude-sonnet-4-6
description: WebSocket 실시간 데이터 스트리밍. 구독/해제/상태 조회를 수행합니다.
argument-hint: subscribe|unsubscribe|status SYMBOL [CHANNEL] [--exchange binance|upbit] [--duration 30]
allowed-tools: Bash, Read
---

# WebSocket 실시간 데이터

**$ARGUMENTS** WebSocket 작업을 수행합니다.

## 실행 단계

1. 아래 명령을 실행합니다 (어느 디렉토리에서든 실행 가능):
   ```bash
   PROJECT_ROOT=$(git rev-parse --show-toplevel)
   "$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/plugins/crypto-trading/skills/crypto-websocket/scripts/run.py" $ARGUMENTS
   ```

2. 출력된 JSON에서 데이터를 추출하여 사용자에게 보여줍니다.

## 액션

- `subscribe SYMBOL CHANNEL` - 데이터 구독 (`--duration N`: 수신 시간(초), 기본 30)
- `unsubscribe SUBSCRIPTION_ID` - 구독 해제
- `status` - 현재 구독 상태 조회

## 채널 종류

| 채널 | 설명 |
|------|------|
| ticker | 실시간 시세 |
| trade | 체결 데이터 |
| orderbook | 호가창 업데이트 |
| candle | 캔들 업데이트 |

## 참고
- `--exchange` 미지정 시 `.env`의 `DEFAULT_EXCHANGE` 사용
- 구독 시 지정된 duration 동안 데이터를 수집한 후 결과를 반환합니다.
