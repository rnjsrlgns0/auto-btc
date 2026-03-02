---
name: crypto-trade
model: claude-sonnet-4-6
description: 암호화폐 주문 실행. 매수/매도/취소/조회를 수행합니다. 실제 자금이 사용되므로 사용자만 직접 호출 가능합니다.
argument-hint: buy|sell|cancel|open SYMBOL [QTY] [--price X] [--exchange binance|upbit]
allowed-tools: Bash, Read
user-invocable: true
disable-model-invocation: true
---

# 주문 실행

**$ARGUMENTS** 주문을 실행합니다.

## 실행 단계

1. 인자를 파싱합니다:
   - `buy SYMBOL QTY` - 시장가 매수 (`--price` 지정 시 지정가)
   - `sell SYMBOL QTY` - 시장가 매도 (`--price` 지정 시 지정가)
   - `cancel SYMBOL ORDER_ID` - 주문 취소
   - `open` - 미체결 주문 조회

2. **주문 실행 전 반드시 사용자에게 확인을 받습니다:**
   - 심볼, 방향, 수량, 예상 가격을 보여주고 승인을 요청합니다.

3. 승인 후 아래 명령을 실행합니다 (어느 디렉토리에서든 실행 가능):
   ```bash
   PROJECT_ROOT=$(git rev-parse --show-toplevel)
   "$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/plugins/crypto-trading/skills/crypto-trade/scripts/run.py" $ARGUMENTS
   ```

4. 결과를 사용자에게 보여줍니다.

## 주의사항
- 실제 자금이 사용됩니다. `BINANCE_TESTNET=true` 여부를 확인하세요.
- 주문 전 `/crypto-risk check`으로 리스크 검증을 권장합니다.
- `--exchange` 미지정 시 `.env`의 `DEFAULT_EXCHANGE` 사용
