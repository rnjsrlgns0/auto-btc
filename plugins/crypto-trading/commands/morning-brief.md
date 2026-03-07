---
description: 매일 아침 암호화폐 포트폴리오 보고서를 생성합니다. 보유종목 현황과 변동성 상위 종목을 보고합니다.
---

# 아침 포트폴리오 보고 워크플로우

보고 대상: `$ARGUMENTS`

**아래 단계를 순차적으로 실행합니다. 각 단계는 Skill tool을 사용하여 기존 스킬을 호출합니다.**

---

## Step 1: 포트폴리오 코인 목록 확인

`.env` 파일에서 `PORTFOLIO` 환경변수를 읽어 보유 코인 목록을 확인합니다.

---

## Step 2: 보유종목 시세 조회

PORTFOLIO의 모든 코인에 대해 시세를 조회합니다:

```
Use Skill tool:
- skill: "crypto-trading:crypto-price"
- args: "<PORTFOLIO 코인들> --exchange upbit"
```

---

## Step 3: 포트폴리오 현황

포트폴리오 요약을 조회합니다 (손익비 계산용):

```
Use Skill tool:
- skill: "crypto-trading:crypto-portfolio"
- args: "upbit"
```

---

## Step 4: 변동성 상위 20 종목 조회

Upbit 거래량/변동률 기준 상위 20개 종목을 조회합니다:

```bash
PROJECT_ROOT=$(git rev-parse --show-toplevel)
"$PROJECT_ROOT/.venv/bin/python" -c "
import asyncio, json, sys, os
sys.path.insert(0, os.path.join('$PROJECT_ROOT'))
from core.bootstrap import bootstrap
bootstrap()
from core.config import TradingConfig
from core.connector import create_connector
from core.enums import Exchange

async def main():
    config = TradingConfig()
    conn = await create_connector(Exchange.UPBIT, config)
    try:
        markets = await conn.get_all_tickers()
        # 거래량 * 현재가 기준 정렬 후 상위 20개
        sorted_markets = sorted(markets, key=lambda t: abs(t.change_rate_24h), reverse=True)[:20]
        result = []
        for t in sorted_markets:
            result.append({
                'symbol': t.symbol,
                'price': t.price,
                'change_rate_24h': round(t.change_rate_24h * 100, 2),
                'volume_24h': t.volume_24h,
            })
        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        await conn.disconnect()

asyncio.run(main())
"
```

> 만약 `get_all_tickers` 메서드가 없다면, Upbit REST API를 직접 호출합니다:
> `GET https://api.upbit.com/v1/ticker?markets=<KRW 전체 마켓>`

---

## Step 5: 보고서 작성

아래 형식으로 텔레그램 전송용 텍스트를 작성합니다:

```
일일 포트폴리오 보고서
{YYYY-MM-DD} 07:30 KST

━━━━━━━━━━━━━━━━━━━━━
보유종목 현황
━━━━━━━━━━━━━━━━━━━━━
| 종목 | 현재가 | 전일대비 | 손익비 |
|------|--------|----------|--------|
| BTC | ₩xxx | +x.xx% | +x.xx% |
| ... | ... | ... | ... |

━━━━━━━━━━━━━━━━━━━━━
변동성 상위 20 종목
━━━━━━━━━━━━━━━━━━━━━
| # | 종목 | 현재가 | 변동률 | 거래량(억) |
|---|------|--------|--------|------------|
| 1 | XXX | ₩xxx | +xx.x% | xxx억 |
| ... | ... | ... | ... | ... |
```

---

## Step 6: 보고서 출력

최종 보고서를 stdout으로 출력합니다 (n8n에서 텔레그램으로 전달).
