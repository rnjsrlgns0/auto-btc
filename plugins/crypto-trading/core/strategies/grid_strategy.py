"""그리드 트레이딩 전략."""

from typing import Any

from core.models.market import Candle, Ticker
from core.models.enums import SignalAction
from core.models.portfolio import Balance
from core.models.strategy import Signal
from core.models.trading import OrderRequest
from core.strategies.base import BaseStrategy


class GridStrategy(BaseStrategy):
    """그리드 트레이딩 전략.

    설정된 가격 범위를 균등 분할하여 그리드를 생성하고,
    가격이 그리드 라인 아래로 내려가면 매수,
    위로 올라가면 매도 신호를 생성한다.
    """

    name = "grid"
    description = "가격 범위 내 그리드 주문 전략"
    parameters = {
        "upper_price": 0,         # 상한가
        "lower_price": 0,         # 하한가
        "grid_count": 10,         # 그리드 수
        "quantity_per_grid": 0,   # 그리드당 수량
    }

    def __init__(self) -> None:
        self.upper_price: float = self.parameters["upper_price"]
        self.lower_price: float = self.parameters["lower_price"]
        self.grid_count: int = self.parameters["grid_count"]
        self.quantity_per_grid: float = self.parameters["quantity_per_grid"]
        self._grid_levels: list[float] = []
        self._last_grid_index: int | None = None

    def initialize(self, config: dict[str, Any]) -> None:
        """전략 파라미터를 초기화한다."""
        self.upper_price = config.get("upper_price", self.parameters["upper_price"])
        self.lower_price = config.get("lower_price", self.parameters["lower_price"])
        self.grid_count = config.get("grid_count", self.parameters["grid_count"])
        self.quantity_per_grid = config.get("quantity_per_grid", self.parameters["quantity_per_grid"])
        self._build_grid()

    def _build_grid(self) -> None:
        """그리드 레벨을 계산한다."""
        step = (self.upper_price - self.lower_price) / self.grid_count
        self._grid_levels = [
            self.lower_price + step * i for i in range(self.grid_count + 1)
        ]

    def _find_grid_index(self, price: float) -> int:
        """현재 가격이 위치한 그리드 인덱스를 반환한다."""
        for i, level in enumerate(self._grid_levels):
            if price < level:
                return max(i - 1, 0)
        return len(self._grid_levels) - 1

    def analyze(self, candles: list[Candle], ticker: Ticker) -> Signal:
        """그리드 기반 매매 신호를 생성한다."""
        current_price = ticker.price

        # 가격이 범위 밖이면 HOLD
        if current_price > self.upper_price:
            return Signal(
                action=SignalAction.HOLD,
                strength=0.0,
                reason=f"가격 {current_price:.2f} > 상한 {self.upper_price:.2f} - 그리드 범위 초과",
            )

        if current_price < self.lower_price:
            return Signal(
                action=SignalAction.HOLD,
                strength=0.0,
                reason=f"가격 {current_price:.2f} < 하한 {self.lower_price:.2f} - 그리드 범위 미달",
            )

        current_index = self._find_grid_index(current_price)

        # 첫 실행 시 기준점 설정
        if self._last_grid_index is None:
            self._last_grid_index = current_index
            return Signal(
                action=SignalAction.HOLD,
                strength=0.0,
                reason=f"그리드 초기화: 현재 레벨 {current_index}/{self.grid_count}",
            )

        # 그리드 레벨 변화 감지
        if current_index < self._last_grid_index:
            # 하락 → 매수
            strength = min((self._last_grid_index - current_index) / self.grid_count, 1.0)
            self._last_grid_index = current_index
            return Signal(
                action=SignalAction.BUY,
                strength=strength,
                reason=f"그리드 하향 이탈: 레벨 {current_index}/{self.grid_count}",
                suggested_price=current_price,
                suggested_quantity=self.quantity_per_grid if self.quantity_per_grid > 0 else None,
            )

        if current_index > self._last_grid_index:
            # 상승 → 매도
            strength = min((current_index - self._last_grid_index) / self.grid_count, 1.0)
            self._last_grid_index = current_index
            return Signal(
                action=SignalAction.SELL,
                strength=strength,
                reason=f"그리드 상향 이탈: 레벨 {current_index}/{self.grid_count}",
                suggested_price=current_price,
                suggested_quantity=self.quantity_per_grid if self.quantity_per_grid > 0 else None,
            )

        return Signal(
            action=SignalAction.HOLD,
            strength=0.0,
            reason=f"그리드 유지: 레벨 {current_index}/{self.grid_count}",
        )

    def get_order_params(self, signal: Signal, balance: Balance) -> OrderRequest | None:
        """신호를 기반으로 주문 파라미터를 생성한다."""
        return None
