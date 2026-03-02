---
description: 에이전트 팀을 구성하여 자동매매를 수행합니다. analyst, scout, guardian, treasurer 4개 에이전트가 협업합니다.
---

# 트레이딩 팀 워크플로우

User Request: `$ARGUMENTS`

**4-에이전트 팀을 구성하여 체계적으로 트레이딩을 수행합니다.**

---

## Step 1: 팀 생성

TeamCreate 도구로 트레이딩 팀을 생성합니다:
- team_name: "trading-team"
- description: "암호화폐 자동매매 팀"

---

## Step 2: 태스크 생성

다음 태스크들을 TaskCreate로 생성합니다:

### Task A: 시장 분석 (analyst 담당)
- subject: "시장 데이터 수집 및 전략 신호 분석"
- description: |
    1. `.env`에서 PORTFOLIO 종목 확인 (트레이딩 제외 대상)
    2. `crypto-price` 스킬로 주요 종목 시세 조회
    3. `crypto-strategy list --active`로 활성 전략 확인
    4. 활성 전략에 대해 `crypto-strategy run <ID> --dry-run`으로 신호 분석
    5. 결과를 팀 리더에게 보고

### Task B: 리밸런싱 후보 스캔 (scout 담당)
- subject: "거래량 기반 리밸런싱 후보 발굴"
- description: |
    1. `crypto-rebalance scan --exchange upbit`으로 거래량 상위 종목 스캔
    2. PORTFOLIO 종목을 `--exclude`로 제외
    3. 보유 종목과 후보 종목의 추세 비교
    4. `crypto-rebalance suggest`로 교체 제안 생성
    5. 결과를 팀 리더에게 보고

### Task C: 리스크 검증 (guardian 담당, Task A/B에 의존)
- subject: "매매 대상 리스크 검증"
- description: |
    1. `crypto-risk status`로 현재 리스크 상태 확인
    2. `crypto-portfolio`로 현재 포지션 확인
    3. analyst/scout 결과에서 도출된 매매 대상에 대해 `crypto-risk check` 실행
    4. 승인/거부 결과를 팀 리더에게 보고

### Task D: 주문 실행 (treasurer 담당, Task C에 의존)
- subject: "승인된 주문 실행"
- description: |
    1. `crypto-portfolio`로 가용 잔고 확인
    2. guardian이 승인한 주문만 대상으로 수량 산정
    3. `crypto-trade`로 주문 실행
    4. 체결 결과를 팀 리더에게 보고

---

## Step 3: 에이전트 생성 및 태스크 할당

Agent 도구로 4개 에이전트를 생성합니다. Task A/B는 병렬, Task C는 A/B 완료 후, Task D는 C 완료 후 실행합니다.

**병렬 실행 (analyst + scout):**
- Agent(subagent_type="analyst", team_name="trading-team", name="analyst") → Task A 할당
- Agent(subagent_type="scout", team_name="trading-team", name="scout") → Task B 할당

**순차 실행:**
- Task A/B 완료 후 → Agent(subagent_type="guardian", team_name="trading-team", name="guardian") → Task C 할당
- Task C 완료 후 → Agent(subagent_type="treasurer", team_name="trading-team", name="treasurer") → Task D 할당

---

## Step 4: 결과 종합 및 보고

모든 태스크 완료 후 팀 리더가 결과를 종합합니다:
- 시장 분석 요약
- 리밸런싱 제안 요약
- 리스크 검증 결과
- 주문 실행 결과
- 다음 사이클 권고사항

---

## Step 5: 팀 종료

모든 에이전트에 shutdown_request를 보내고, TeamDelete로 팀을 정리합니다.
