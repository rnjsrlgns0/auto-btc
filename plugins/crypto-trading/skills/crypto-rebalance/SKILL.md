---
name: crypto-rebalance
description: "거래량 기반 스캔 + 5분봉 30분 추세 비교를 통한 포트폴리오 리밸런싱 도구. 보유 종목보다 추세가 좋은 후보를 발굴하고 교체를 제안합니다. 다음 상황에서 사용하세요: (1) 거래량 상위 코인 목록이 필요할 때, (2) 특정 종목들의 단기 추세를 비교할 때, (3) 손실 없는 보유 종목 중 더 나은 후보로 리밸런싱할 때, (4) 스카우트 에이전트가 5분마다 자동 리밸런싱을 수행할 때."
allowed-tools: Bash
---

# crypto-rebalance

리밸런싱 후보 스캔 및 추세 비교 스킬. 거래량 필터 → 30분 추세 비교 → 교체 제안의 3단계 워크플로우를 제공합니다.

## 실행 방법

```bash
PROJECT_ROOT=$(git rev-parse --show-toplevel)
PYTHONPATH="$PROJECT_ROOT/plugins/crypto-trading" \
  "$PROJECT_ROOT/.venv/bin/python" \
  "$PROJECT_ROOT/plugins/crypto-trading/skills/crypto-rebalance/scripts/run.py" [COMMAND] [OPTIONS]
```

## 명령어

### scan — 거래량 상위 종목 스캔

KRW 마켓 전체를 조회해 거래대금 기준으로 상위 N개 종목을 추출합니다.

```bash
python run.py scan [--exchange upbit] [--exclude KRW-XXX ...] [--volume-min 10000000000] [--top 15]
```

출력 예시:
```json
[
  {"market": "KRW-XXX", "price": 1234, "change_pct": 2.5, "volume_krw": 150000000000},
  ...
]
```

### compare — 5분봉 30분 추세 비교

지정한 종목들의 5분봉 6개를 기반으로 30분 추세(%)를 계산해 비교합니다.

```bash
python run.py compare KRW-AAA KRW-BBB KRW-CCC [--exchange upbit]
```

출력 예시:
```json
[
  {"symbol": "KRW-AAA", "trend_30m": 1.8},
  {"symbol": "KRW-BBB", "trend_30m": 0.3}
]
```

### suggest — 리밸런싱 통합 제안 *(핵심 명령어)*

보유 종목과 스캔 후보를 비교해 교체 제안을 생성합니다.

**교체 조건**:
- 보유 종목의 현재 수익률 ≥ 0% (손실 종목은 교체 제외)
- 후보 종목의 30분 추세 - 보유 종목의 30분 추세 ≥ threshold (기본 1.0%)
- 24시간 급등 종목 제외 (기본 pump-max 10%)

```bash
python run.py suggest \
  --holding KRW-AAA:1000 KRW-BBB:500 \
  [--exchange upbit] \
  [--threshold 1.0] \
  [--volume-min 10000000000] \
  [--pump-max 10.0]
```

출력 예시:
```json
{
  "holdings": [
    {"symbol": "KRW-AAA", "pnl": 2.1, "trend_30m": 0.5, "tradable": true},
    {"symbol": "KRW-BBB", "pnl": -1.2, "trend_30m": 1.2, "tradable": false}
  ],
  "suggestions": [
    {
      "sell": "KRW-AAA",
      "sell_pnl": 2.1,
      "sell_trend_30m": 0.5,
      "buy": "KRW-CCC",
      "buy_trend_30m": 3.2,
      "buy_volume_krw": 80000000000,
      "trend_diff": 2.7
    }
  ],
  "threshold": 1.0
}
```

## 스카우트 에이전트 패턴

5분마다 리밸런싱을 자동 수행하는 스카우트 루프 구현:

```python
import subprocess, json, time

HOLDING = ["KRW-AAA:1000", "KRW-BBB:500"]
import os
PROJECT_ROOT = subprocess.run(
    ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True
).stdout.strip()
RUN_PY = os.path.join(PROJECT_ROOT, "plugins/crypto-trading/skills/crypto-rebalance/scripts/run.py")
PYTHON = os.path.join(PROJECT_ROOT, ".venv/bin/python")

while True:
    result = subprocess.run(
        [PYTHON, RUN_PY, "suggest", "--holding"] + HOLDING + ["--threshold", "1.0"],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": os.path.join(PROJECT_ROOT, "plugins/crypto-trading")},
    )
        shell=True, capture_output=True, text=True
    )
    data = json.loads(result.stdout)
    if data["suggestions"]:
        top = data["suggestions"][0]
        # 교체 실행: crypto-trade 스킬로 매도/매수
        print(f"리밸런싱 제안: {top['sell']} → {top['buy']} (추세 차이: {top['trend_diff']}%)")
    time.sleep(300)  # 5분
```

## 주의사항

- Upbit API는 초당 요청 제한이 있으므로 종목 수가 많을 경우 속도 저하 발생
- `--holding` 인자는 반드시 `KRW-심볼:매수가` 형식으로 전달
- 전략적 장기 보유 종목(예: 시총 상위)은 `--exclude`로 스캔에서 제외 권장
- `tradable: false`인 손실 종목은 제안에서 자동 제외됨
