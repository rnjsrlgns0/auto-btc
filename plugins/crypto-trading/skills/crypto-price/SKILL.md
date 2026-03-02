---
name: crypto-price
model: claude-sonnet-4-6
description: 암호화폐 시세 조회 (Binance / Upbit). 티커, 캔들, 호가창 데이터를 조회합니다.
argument-hint: [TICKER...] [--exchange binance|upbit] [--candles 1h] [--orderbook]
allowed-tools: Bash, Read
---

# 암호화폐 시세 조회

**$ARGUMENTS** 에 대한 시세 데이터를 조회합니다.

## 실행 단계

1. 아래 명령을 실행합니다 (어느 디렉토리에서든 실행 가능):
   ```bash
   PROJECT_ROOT=$(git rev-parse --show-toplevel)
   "$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/plugins/crypto-trading/skills/crypto-price/scripts/run.py" $ARGUMENTS
   ```

2. 출력된 JSON에서 데이터를 추출하여 사용자에게 마크다운 테이블로 정리합니다.

## 출력 형식

### 티커 (기본)
| 심볼 | 거래소 | 현재가 | 24h 변동률 | 24h 거래량 | 매수호가 | 매도호가 |
|------|--------|--------|-----------|-----------|---------|---------|

### 캔들 (--candles)
최근 20개 캔들 데이터와 간단한 추세 요약

| 시간 | 시가 | 고가 | 저가 | 종가 | 거래량 |
|------|------|------|------|------|--------|

### 호가창 (--orderbook)
상위 10개 매수/매도 호가

| 매수호가 | 매수량 | 매도호가 | 매도량 |
|---------|--------|---------|--------|

## 참고
- `--exchange` 미지정 시 `.env`의 `DEFAULT_EXCHANGE` 사용 (기본: binance)
- 심볼은 BTC, ETH 등 약어로 입력 (자동으로 BTCUSDT 등으로 변환)
