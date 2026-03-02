---
name: crypto-portfolio
model: claude-sonnet-4-6
description: 암호화폐 포트폴리오 조회. 잔고, 포트폴리오 요약, 거래 이력을 확인합니다.
argument-hint: [EXCHANGE] [--history SYMBOL] [--quote USDT|KRW]
allowed-tools: Bash, Read
---

# 포트폴리오 조회

**$ARGUMENTS** 에 대한 포트폴리오 현황을 조회합니다.

## 실행 단계

1. 아래 명령을 실행합니다 (어느 디렉토리에서든 실행 가능):
   ```bash
   PROJECT_ROOT=$(git rev-parse --show-toplevel)
   "$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/plugins/crypto-trading/skills/crypto-portfolio/scripts/run.py" $ARGUMENTS
   ```

2. 출력된 JSON에서 데이터를 추출하여 마크다운 테이블로 정리합니다.

## 출력 형식

### 잔고 요약 (기본)
| 자산 | 수량 | 현재가 | 평가금액 | 비중 | 손익률 |
|------|------|--------|---------|------|--------|

**총 평가금액**: $X,XXX.XX

### 거래 이력 (--history)
| 시간 | 심볼 | 매수/매도 | 가격 | 수량 | 금액 | 수수료 |
|------|------|----------|------|------|------|--------|

## 참고
- 거래소 미지정 시 `.env`의 `DEFAULT_EXCHANGE` 사용
- `--history SYMBOL`로 특정 심볼의 거래 이력 조회
