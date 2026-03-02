---
description: 리스크 종합 현황 보고서를 생성합니다. 전 거래소 리스크 상태를 한눈에 확인할 때 사용합니다.
---

# 리스크 종합 현황 워크플로우

User Request: `$ARGUMENTS`

**아래 5단계를 순차적으로 실행합니다. 각 단계는 Skill tool을 사용하여 기존 스킬을 호출합니다.**

---

## Step 1: 거래소별 리스크 상태

각 거래소의 리스크 상태를 조회합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-risk"
- args: "status --exchange binance"
```

```
Use Skill tool:
- skill: "auto-btc:crypto-risk"
- args: "status --exchange upbit"
```

---

## Step 2: 포트폴리오 노출도

포트폴리오 현황을 조회하여 자산 노출도를 확인합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-portfolio"
- args: "binance"
```

```
Use Skill tool:
- skill: "auto-btc:crypto-portfolio"
- args: "upbit"
```

---

## Step 3: 활성 전략 리스크

활성 전략들의 리스크 프로파일을 확인합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-strategy"
- args: "list --active"
```

각 활성 전략의 최신 신호를 확인:
```
Use Skill tool (각 전략마다):
- skill: "auto-btc:crypto-strategy"
- args: "run <STRATEGY_ID> --dry-run"
```

---

## Step 4: 리스크 한도 확인

현재 설정된 리스크 한도를 조회합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-risk"
- args: "limits"
```

---

## Step 5: 종합 보고서 작성

아래 형식으로 리스크 보고서를 작성합니다:

```markdown
# 리스크 종합 현황

**시점**: {YYYY-MM-DD HH:MM KST}

## 종합 리스크 등급: {LOW/MEDIUM/HIGH/CRITICAL}

## 거래소별 노출도
| 거래소 | 총 평가금액 | 포지션 수 | 최대 비중 | 일일 손익 | 리스크 등급 |
|--------|-----------|----------|----------|----------|-----------|

## 자산별 노출도
| 자산 | Binance | Upbit | 합계 | 전체 비중 |
|------|---------|-------|------|----------|

## 리스크 한도 현황
| 항목 | 현재 | 한도 | 상태 |
|------|------|------|------|
| 최대 포지션 비중 | X% | {max_position_size_pct}% | OK/WARNING |
| 일일 최대 손실 | X% | {max_daily_loss_pct}% | OK/WARNING |
| 미체결 주문 수 | N | {max_open_positions} | OK/WARNING |

## 활성 전략 리스크
| 전략 | 심볼 | 최신 신호 | 강도 | 리스크 점수 |
|------|------|----------|------|-----------|

## 권고 사항
- (리스크 등급에 따른 자동 권고 사항)
```

리스크 등급이 HIGH 또는 CRITICAL이면 사용자에게 즉시 알립니다.
