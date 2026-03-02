"""DCA (Dollar Cost Averaging) 전략."""

from datetime import datetime, timezone
from typing import Any

from core.models.market import Candle, Ticker
from core.models.enums import SignalAction
from core.models.portfolio import Balance
from core.models.strategy import Signal
from core.models.trading import OrderRequest
from core.strategies.base import BaseStrategy


class DCAStrategy(BaseStrategy):
    """정기 정액 매수(DCA) 전략.

    일정 간격마다 고정 금액으로 매수 신호를 생성한다.
    가격 하락 시 더 많은 수량을, 상승 시 더 적은 수량을 매수하게 되어
    평균 매수 단가를 낮추는 효과가 있다.
    """

    name = "dca"
    description = "정기 정액 매수 전략 (Dollar Cost Averaging)"
    parameters = {
        "invest_amount": 100000,   # 회당 투자금액
        "interval_hours": 24,      # 매수 간격 (시간)
        "max_buy_count": 0,        # 최대 매수 횟수 (0=무제한)
    }

    def __init__(self) -> None:
        self.invest_amount: float = self.parameters["invest_amount"]
        self.interval_hours: int = self.parameters["interval_hours"]
        self.max_buy_count: int = self.parameters["max_buy_count"]
        self._last_buy_time: datetime | None = None
        self._buy_count: int = 0

    def initialize(self, config: dict[str, Any]) -> None:
        """전략 파라미터를 초기화한다."""
        self.invest_amount = config.get("invest_amount", self.parameters["invest_amount"])
        self.interval_hours = config.get("interval_hours", self.parameters["interval_hours"])
        self.max_buy_count = config.get("max_buy_count", self.parameters["max_buy_count"])
        self._last_buy_time = None
        self._buy_count = 0

    def analyze(self, candles: list[Candle], ticker: Ticker) -> Signal:
        """DCA 매수 조건을 분석하여 신호를 생성한다."""
        current_price = ticker.price
        now = datetime.now(timezone.utc)

        # 최대 매수 횟수 도달 확인
        if self.max_buy_count > 0 and self._buy_count >= self.max_buy_count:
            return Signal(
                action=SignalAction.HOLD,
                strength=0.0,
                reason=f"최대 매수 횟수 도달: {self._buy_count}/{self.max_buy_count}회",
            )

        # 매수 간격 확인
        if self._last_buy_time is not None:
            elapsed = (now - self._last_buy_time).total_seconds() / 3600
            if elapsed < self.interval_hours:
                return Signal(
                    action=SignalAction.HOLD,
                    strength=0.0,
                    reason=f"다음 매수까지 {self.interval_hours - elapsed:.1f}시간 남음",
                )

        # DCA 매수 신호
        quantity = self.invest_amount / current_price
        self._last_buy_time = now
        self._buy_count += 1

        return Signal(
            action=SignalAction.BUY,
            strength=0.5,  # DCA는 항상 일정한 강도 (시장 상황 무관)
            reason=f"DCA 정기 매수 ({self._buy_count}회): {self.invest_amount:,.0f} / {current_price:,.2f} = {quantity:.8f}",
            suggested_price=current_price,
            suggested_quantity=quantity,
        )

    def get_order_params(self, signal: Signal, balance: Balance) -> OrderRequest | None:
        """신호를 기반으로 주문 파라미터를 생성한다."""
        return None
