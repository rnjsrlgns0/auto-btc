---
description: 일일 암호화폐 포트폴리오 보고서를 생성합니다. 매일 아침 포트폴리오 현황을 확인할 때 사용합니다.
---

# 일일 포트폴리오 보고 워크플로우

보고 대상: `$ARGUMENTS`

**아래 7단계를 순차적으로 실행합니다. 각 단계는 Skill tool을 사용하여 기존 스킬을 호출합니다.**

---

## Step 1: 포트폴리오 코인 목록 확인

`.env` 파일에서 `PORTFOLIO` 환경변수를 읽어 보유 코인 목록을 확인합니다.

---

## Step 2: 시세 조회

PORTFOLIO의 모든 코인에 대해 시세를 조회합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-price"
- args: "<PORTFOLIO 코인들, 예: BTC ETH SOL XRP>"
```

---

## Step 3: 포트폴리오 현황

포트폴리오 요약을 조회합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-portfolio"
- args: ""
```

Upbit 계정이 있다면 추가 조회:
```
Use Skill tool:
- skill: "auto-btc:crypto-portfolio"
- args: "upbit"
```

---

## Step 4: 리스크 상태

리스크 상태를 확인합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-risk"
- args: "status"
```

---

## Step 5: 관심 종목 시세 (선택)

`.env`에서 `WATCHING_DEFI`, `WATCHING_L2` 등 관심 그룹이 있으면 시세를 조회합니다:

```
Use Skill tool:
- skill: "auto-btc:crypto-price"
- args: "<WATCHING 코인들>"
```

---

## Step 6: 보고서 작성

아래 형식으로 마크다운 보고서를 작성합니다:

```markdown
# 일간 암호화폐 포트폴리오 보고서

**날짜**: {YYYY-MM-DD}
**기준 시간**: {HH:MM KST}

## 시장 현황
| 코인 | 현재가 (USDT) | 24h 변동률 | 24h 거래량 |
|------|-------------|-----------|-----------|

## 포트폴리오 현황
| 자산 | 보유량 | 평가금액 | 비중 | 손익률 |
|------|--------|---------|------|--------|

**총 평가금액**: $X,XXX.XX
**총 손익**: +$XXX.XX (+X.XX%)

## 리스크 상태
- 리스크 등급: {LOW/MEDIUM/HIGH}
- 최대 포지션 비중: X%
- 일일 손익: $XXX.XX

## 관심 종목
### DeFi
| 코인 | 현재가 | 24h 변동률 |
|------|--------|-----------|

### Layer 2
| 코인 | 현재가 | 24h 변동률 |
|------|--------|-----------|
```

---

## Step 7: Obsidian 저장

보고서를 Obsidian 볼트에 저장합니다:
- 경로: `2.Resource/Economics/주식투자/2.일간보고/{YYYY-MM-DD}-morning-brief.md`
- Obsidian MCP 도구 (`obsidian_append_content`)를 사용합니다.
