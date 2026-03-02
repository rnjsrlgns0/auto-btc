"""손절/익절(Stop Loss / Take Profit) 전략."""

from typing import Any

from core.models.market import Candle, Ticker
from core.models.enums import SignalAction
from core.models.portfolio import Balance
from core.models.strategy import Signal
from core.models.trading import OrderRequest
from core.strategies.base import BaseStrategy


class SLTPStrategy(BaseStrategy):
    """손절/익절 전략.

    진입가 기준으로 손절(stop loss) 및 익절(take profit) 비율을 설정하고,
    현재 가격이 해당 비율에 도달하면 매도 신호를 생성한다.
    """

    name = "sltp"
    description = "진입가 기준 손절/익절 전략"
    parameters = {
        "entry_price": 0.0,
        "stop_loss_pct": 5.0,   # 손절 비율 (%)
        "take_profit_pct": 10.0,  # 익절 비율 (%)
        "trailing_stop": False,  # 트레일링 스탑 사용 여부
        "trailing_pct": 3.0,     # 트레일링 스탑 비율 (%)
    }

    def __init__(self) -> None:
        self.entry_price: float = self.parameters["entry_price"]
        self.stop_loss_pct: float = self.parameters["stop_loss_pct"]
        self.take_profit_pct: float = self.parameters["take_profit_pct"]
        self.trailing_stop: bool = self.parameters["trailing_stop"]
        self.trailing_pct: float = self.parameters["trailing_pct"]
        self._highest_price: float = 0.0

    def initialize(self, config: dict[str, Any]) -> None:
        """전략 파라미터를 초기화한다."""
        self.entry_price = config.get("entry_price", self.parameters["entry_price"])
        self.stop_loss_pct = config.get("stop_loss_pct", self.parameters["stop_loss_pct"])
        self.take_profit_pct = config.get("take_profit_pct", self.parameters["take_profit_pct"])
        self.trailing_stop = config.get("trailing_stop", self.parameters["trailing_stop"])
        self.trailing_pct = config.get("trailing_pct", self.parameters["trailing_pct"])
        self._highest_price = self.entry_price

    def analyze(self, candles: list[Candle], ticker: Ticker) -> Signal:
        """손절/익절 조건을 분석하여 신호를 생성한다."""
        current_price = ticker.price

        if self.entry_price <= 0:
            return Signal(
                action=SignalAction.HOLD,
                strength=0.0,
                reason="진입가가 설정되지 않음",
            )

        pnl_pct = ((current_price - self.entry_price) / self.entry_price) * 100

        # 손절 체크
        if pnl_pct <= -self.stop_loss_pct:
            return Signal(
                action=SignalAction.SELL,
                strength=1.0,
                reason=f"손절 발동: 손익 {pnl_pct:.2f}% <= -{self.stop_loss_pct:.1f}%",
                suggested_price=current_price,
            )

        # 익절 체크
        if pnl_pct >= self.take_profit_pct:
            return Signal(
                action=SignalAction.SELL,
                strength=0.8,
                reason=f"익절 도달: 손익 {pnl_pct:.2f}% >= +{self.take_profit_pct:.1f}%",
                suggested_price=current_price,
            )

        # 트레일링 스탑
        if self.trailing_stop:
            if current_price > self._highest_price:
                self._highest_price = current_price

            trailing_drop = ((self._highest_price - current_price) / self._highest_price) * 100
            if trailing_drop >= self.trailing_pct and pnl_pct > 0:
                return Signal(
                    action=SignalAction.SELL,
                    strength=0.9,
                    reason=f"트레일링 스탑: 고점 {self._highest_price:.2f}에서 {trailing_drop:.2f}% 하락",
                    suggested_price=current_price,
                )

        return Signal(
            action=SignalAction.HOLD,
            strength=0.0,
            reason=f"보유 중: 손익 {pnl_pct:.2f}% (손절 -{self.stop_loss_pct:.1f}% / 익절 +{self.take_profit_pct:.1f}%)",
        )

    def get_order_params(self, signal: Signal, balance: Balance) -> OrderRequest | None:
        """신호를 기반으로 주문 파라미터를 생성한다."""
        return None
