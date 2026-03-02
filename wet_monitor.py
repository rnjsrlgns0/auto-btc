"""WET 가격 감시 스크립트 - 170.0원 도달 시 전량 매도."""

import asyncio
import json
import os
import sys
import time
from datetime import datetime

# 프로젝트 루트를 sys.path에 추가
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "plugins/crypto-trading"))

from dotenv import load_dotenv

load_dotenv()

from core.connectors.upbit_connector import UpbitConnector
from core.models.enums import Exchange, OrderSide, OrderType
from core.models.trading import OrderRequest

TARGET_PRICE = 165.0
SYMBOL = "WET/KRW"
CHECK_INTERVAL = 5  # 5초마다 조회
REPORT_INTERVAL = 60  # 1분마다 로그 보고
STATUS_INTERVAL = 300  # 5분마다 status.json 기록
ALERT_THRESHOLD = 0.03  # ±3% 급변 알림


async def main():
    access_key = os.getenv("UPBIT_ACCESS_KEY")
    secret_key = os.getenv("UPBIT_SECRET_KEY")

    if not access_key or not secret_key:
        print("[ERROR] UPBIT_ACCESS_KEY, UPBIT_SECRET_KEY 환경변수가 없습니다.")
        sys.exit(1)

    connector = UpbitConnector(api_key=access_key, secret_key=secret_key)
    await connector.connect()

    print(f"[{datetime.now().strftime('%H:%M:%S')}] WET 가격 감시 시작 - 목표가: {TARGET_PRICE}원")

    last_report_time = time.time()
    last_status_time = time.time()
    check_count = 0
    base_price: float | None = None  # 급변 감지용 기준가

    try:
        while True:
            now = datetime.now().strftime("%H:%M:%S")
            now_iso = datetime.now().isoformat()

            # 현재가 조회
            ticker = await connector.get_ticker(SYMBOL)
            current_price = ticker.price
            check_count += 1

            # 기준가 초기화
            if base_price is None:
                base_price = current_price

            change_pct = (current_price - base_price) / base_price * 100
            dist_to_target = TARGET_PRICE - current_price

            print(f"[{now}] KRW-WET 현재가: {current_price:,.1f}원 (목표: {TARGET_PRICE}원, 잔여: {dist_to_target:+.1f}원)")

            # 1분마다 로그 보고
            if time.time() - last_report_time >= REPORT_INTERVAL:
                last_report_time = time.time()
                print(f"[{now}] [정기 보고] 현재가: {current_price:,.1f}원 / 목표: {TARGET_PRICE}원 / 조회횟수: {check_count}회")

            # 시작 즉시 + 5분마다 status.json 기록
            if check_count == 1 or time.time() - last_status_time >= STATUS_INTERVAL:
                last_status_time = time.time()
                status = {
                    "timestamp": now_iso,
                    "symbol": SYMBOL,
                    "current_price": current_price,
                    "target_price": TARGET_PRICE,
                    "distance": round(dist_to_target, 2),
                    "change_pct_from_base": round(change_pct, 2),
                    "base_price": base_price,
                    "check_count": check_count,
                    "script_alive": True,
                }
                with open("/tmp/wet_status.json", "w") as f:
                    json.dump(status, f, ensure_ascii=False, indent=2)
                print(f"[{now}] [STATUS] /tmp/wet_status.json 업데이트 완료")

            # ±3% 급변 감지
            if abs(change_pct) >= ALERT_THRESHOLD * 100:
                direction = "급등" if change_pct > 0 else "급락"
                alert_msg = (
                    f"[{now_iso}] WET {direction} 감지!\n"
                    f"  기준가: {base_price:,.1f}원 → 현재가: {current_price:,.1f}원\n"
                    f"  변동률: {change_pct:+.2f}%\n"
                    f"  목표가: {TARGET_PRICE}원\n"
                )
                with open("/tmp/wet_alert.txt", "a") as f:
                    f.write(alert_msg + "\n")
                print(f"[{now}] [ALERT] {direction} {change_pct:+.2f}% → /tmp/wet_alert.txt 기록")
                # 알림 후 기준가 갱신 (연속 알림 방지)
                base_price = current_price

            # 170.0원 도달 시 매도
            if current_price >= TARGET_PRICE:
                print(f"\n[{now}] !!! 목표가 {TARGET_PRICE}원 도달! 현재가: {current_price:,.1f}원 !!!")
                print(f"[{now}] 매도 절차 시작...")

                # 1. 미체결 주문 취소
                open_orders = await connector.get_open_orders(SYMBOL)
                if open_orders:
                    print(f"[{now}] 미체결 주문 {len(open_orders)}건 취소 중...")
                    for order in open_orders:
                        try:
                            cancelled = await connector.cancel_order(SYMBOL, order.order_id)
                            print(f"[{now}] 주문 취소 완료: {order.order_id}")
                        except Exception as e:
                            print(f"[{now}] 주문 취소 실패 ({order.order_id}): {e}")
                else:
                    print(f"[{now}] 미체결 주문 없음")

                # 2. WET 보유 수량 조회
                balances = await connector.get_balances()
                wet_balance = next((b for b in balances if b.asset == "WET"), None)

                if not wet_balance or wet_balance.free <= 0:
                    print(f"[{now}] WET 보유 수량이 없습니다. 매도 불가.")
                    break

                wet_volume = wet_balance.free
                print(f"[{now}] WET 보유 수량: {wet_volume} WET (매도 가능: {wet_balance.free})")

                # 3. 시장가 전량 매도
                sell_request = OrderRequest(
                    exchange=Exchange.UPBIT,
                    symbol=SYMBOL,
                    side=OrderSide.SELL,
                    order_type=OrderType.MARKET,
                    quantity=wet_volume,
                )

                print(f"[{now}] 시장가 매도 주문 실행: {wet_volume} WET")
                sell_order = await connector.place_order(sell_request)

                print(f"\n{'='*50}")
                print(f"[{now}] 매도 주문 완료!")
                print(f"  주문 ID: {sell_order.order_id}")
                print(f"  종목: {sell_order.symbol}")
                print(f"  방향: 매도 (시장가)")
                print(f"  수량: {sell_order.quantity} WET")
                print(f"  체결 수량: {sell_order.executed_quantity} WET")
                print(f"  상태: {sell_order.status}")
                print(f"{'='*50}\n")

                # 결과 저장 (파일로)
                result_msg = (
                    f"[매도 완료] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"  트리거 가격: {current_price:,.1f}원 (목표: {TARGET_PRICE}원)\n"
                    f"  주문 ID: {sell_order.order_id}\n"
                    f"  수량: {sell_order.quantity} WET\n"
                    f"  상태: {sell_order.status}\n"
                )
                print(result_msg)

                # 결과 파일 저장
                with open("/tmp/wet_sell_result.txt", "w") as f:
                    f.write(result_msg)

                break

            await asyncio.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 사용자에 의해 감시 중단")
    except Exception as e:
        print(f"\n[ERROR] 오류 발생: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        await connector.disconnect()
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 커넥터 연결 종료")


if __name__ == "__main__":
    asyncio.run(main())
