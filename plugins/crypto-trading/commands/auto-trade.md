---
description: 자동매매 실행 워크플로우. 전략 분석 → 리스크 검증 → 주문 실행을 자동으로 수행합니다.
---

# 자동매매 워크플로우

User Request: `$ARGUMENTS`

**아래 7단계를 순차적으로 실행합니다. 각 단계는 Skill tool을 사용하여 기존 스킬을 호출합니다.**

---

## Step 1: 현재 잔고 확인

포트폴리오 현황을 조회합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-portfolio"
- args: ""
```

---

## Step 2: 활성 전략 확인

활성화된 전략 목록을 가져옵니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-strategy"
- args: "list --active"
```

활성 전략이 없으면 사용자에게 안내합니다:
> 활성 전략이 없습니다. `/crypto-strategy create` 로 전략을 생성해주세요.

---

## Step 3: 전략별 시뮬레이션

각 활성 전략에 대해 dry-run으로 실행합니다:

```
Use Skill tool (각 전략마다):
- skill: "auto-btc:crypto-strategy"
- args: "run <STRATEGY_ID> --dry-run"
```

결과를 테이블로 정리합니다:
| 전략 | 신호 | 강도 | 사유 |
|------|------|------|------|

---

## Step 4: 리스크 검증

매수/매도 신호가 발생한 전략에 대해 리스크 검증을 수행합니다:

```
Use Skill tool (신호 발생 전략마다):
- skill: "auto-btc:crypto-risk"
- args: "check <SYMBOL> <SIDE> <QUANTITY> <PRICE>"
```

---

## Step 5: 사용자 확인

**반드시 사용자에게 실행 여부를 확인받습니다.**

실행할 주문 목록을 보여줍니다:
| # | 전략 | 심볼 | 방향 | 수량 | 예상가 | 리스크 |
|---|------|------|------|------|--------|--------|

"위 주문을 실행하시겠습니까? (y/n)" 확인을 받습니다.

---

## Step 6: 주문 실행

사용자가 승인한 주문만 실행합니다:

```
Use Skill tool (승인된 주문마다):
- skill: "auto-btc:crypto-trade"
- args: "<SIDE> <SYMBOL> <QUANTITY> [--price <PRICE>]"
```

---

## Step 7: 결과 요약

실행 결과를 테이블로 정리합니다:
| 전략 | 심볼 | 방향 | 수량 | 체결가 | 상태 |
|------|------|------|------|--------|------|
