#!/usr/bin/env python3
"""
BTC/ETH/XRP 가격 모니터링 스크립트
- 5초마다 Upbit 공개 API 조회
- 5분마다 portfolio_status.json 갱신
- 3% 급등락 감지 시 portfolio_alert.txt 기록
"""

import os
import sys
import json
import time
import logging
import requests
from datetime import datetime

# 프로젝트 루트 경로 설정
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS_DIR = os.path.join(PROJECT_ROOT, "monitoring", "status")

# 경로 설정
STATUS_JSON = os.path.join(STATUS_DIR, "portfolio_status.json")
ALERT_FILE = os.path.join(STATUS_DIR, "portfolio_alert.txt")
LOG_FILE = os.path.join(STATUS_DIR, "price_monitor.log")

# 모니터링 대상
MARKETS = ["KRW-BTC", "KRW-ETH", "KRW-XRP"]
UPBIT_API_URL = "https://api.upbit.com/v1/ticker"

# 설정
FETCH_INTERVAL = 5       # 가격 조회 간격 (초)
STATUS_INTERVAL = 300    # status.json 갱신 간격 (초)
ALERT_THRESHOLD = 0.03   # 3% 급등락 임계값

os.makedirs(STATUS_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


def fetch_tickers() -> dict | None:
    """Upbit API에서 티커 조회"""
    try:
        params = {"markets": ",".join(MARKETS)}
        resp = requests.get(UPBIT_API_URL, params=params, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return {item["market"]: item for item in data}
    except Exception as e:
        logger.error(f"API 조회 실패: {e}")
        return None


def write_status(tickers: dict, start_prices: dict, start_time: datetime):
    """portfolio_status.json 갱신"""
    status = {
        "timestamp": datetime.now().isoformat(),
        "start_time": start_time.isoformat(),
        "coins": {},
    }
    for market in MARKETS:
        t = tickers.get(market)
        if not t:
            continue
        current = t["trade_price"]
        start = start_prices.get(market, current)
        change_from_start = (current - start) / start * 100 if start else 0
        status["coins"][market] = {
            "현재가": current,
            "24h_변동률(%)": round(t["signed_change_rate"] * 100, 2),
            "시작가_대비_변동률(%)": round(change_from_start, 2),
            "고가(24h)": t["high_price"],
            "저가(24h)": t["low_price"],
            "거래량(24h)": t["acc_trade_volume_24h"],
        }
    with open(STATUS_JSON, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    logger.info(f"status.json 갱신 완료")


def check_alert(tickers: dict, alert_base: dict) -> dict:
    """3% 급등락 감지 및 기록, 알림 기준가 갱신"""
    for market in MARKETS:
        t = tickers.get(market)
        if not t:
            continue
        current = t["trade_price"]
        base = alert_base.get(market, current)
        change = (current - base) / base * 100 if base else 0
        if abs(change) >= ALERT_THRESHOLD * 100:
            direction = "🚀 급등" if change > 0 else "🔻 급락"
            msg = (
                f"[{datetime.now().isoformat()}] {market} {direction} "
                f"{change:+.2f}% | 기준가: {base:,.0f} → 현재가: {current:,.0f}\n"
            )
            with open(ALERT_FILE, "a", encoding="utf-8") as f:
                f.write(msg)
            logger.warning(msg.strip())
            alert_base[market] = current  # 기준가 갱신
    return alert_base


def main():
    logger.info("=== 가격 모니터링 시작 ===")
    logger.info(f"대상: {MARKETS}")
    logger.info(f"조회 간격: {FETCH_INTERVAL}초 | status 갱신: {STATUS_INTERVAL}초 | 알림 임계값: {ALERT_THRESHOLD*100}%")

    # 초기 가격 수집
    logger.info("초기 가격 수집 중...")
    init_tickers = None
    for _ in range(3):
        init_tickers = fetch_tickers()
        if init_tickers:
            break
        time.sleep(2)

    if not init_tickers:
        logger.error("초기 가격 수집 실패. 종료.")
        sys.exit(1)

    start_time = datetime.now()
    start_prices = {m: init_tickers[m]["trade_price"] for m in MARKETS if m in init_tickers}
    alert_base = dict(start_prices)

    logger.info("시작가: " + ", ".join(f"{m}: {p:,.0f}" for m, p in start_prices.items()))

    # 즉시 status.json 갱신
    write_status(init_tickers, start_prices, start_time)

    last_status_time = time.time()

    while True:
        time.sleep(FETCH_INTERVAL)
        tickers = fetch_tickers()
        if not tickers:
            continue

        # 급등락 감지
        alert_base = check_alert(tickers, alert_base)

        # 5분마다 status.json 갱신
        now = time.time()
        if now - last_status_time >= STATUS_INTERVAL:
            write_status(tickers, start_prices, start_time)
            last_status_time = now


if __name__ == "__main__":
    main()
