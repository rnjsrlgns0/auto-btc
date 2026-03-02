"""볼린저 밴드 기반 매매 전략."""

from typing import Any

import pandas as pd
from ta.volatility import BollingerBands

from core.models.market import Candle, Ticker
from core.models.enums import SignalAction
from core.models.portfolio import Balance
from core.models.strategy import Signal
from core.models.trading import OrderRequest
from core.strategies.base import BaseStrategy


class BollingerStrategy(BaseStrategy):
    """볼린저 밴드 기반 매매 전략."""

    name = "bollinger"
    description = "볼린저 밴드 기반 매매 전략"
    parameters = {"period": 20, "std_dev": 2.0}

    def __init__(self) -> None:
        self.period: int = self.parameters["period"]
        self.std_dev: float = self.parameters["std_dev"]

    def initialize(self, config: dict[str, Any]) -> None:
        """전략 파라미터를 초기화한다."""
        self.period = config.get("period", self.parameters["period"])
        self.std_dev = config.get("std_dev", self.parameters["std_dev"])

    def analyze(self, candles: list[Candle], ticker: Ticker) -> Signal:
        """볼린저 밴드를 계산하여 매매 신호를 생성한다."""
        closes = pd.Series([c.close for c in candles])
        bb = BollingerBands(close=closes, window=self.period, window_dev=self.std_dev)

        upper = bb.bollinger_hband().iloc[-1]
        lower = bb.bollinger_lband().iloc[-1]
        middle = bb.bollinger_mavg().iloc[-1]
        current_price = ticker.price

        if current_price < lower:
            band_width = middle - lower
            distance = lower - current_price
            strength = min(distance / band_width, 1.0) if band_width > 0 else 0.5
            return Signal(
                action=SignalAction.BUY,
                strength=strength,
                reason=f"가격 {current_price:.2f} < 하단밴드 {lower:.2f}",
                suggested_price=current_price,
            )

        if current_price > upper:
            band_width = upper - middle
            distance = current_price - upper
            strength = min(distance / band_width, 1.0) if band_width > 0 else 0.5
            return Signal(
                action=SignalAction.SELL,
                strength=strength,
                reason=f"가격 {current_price:.2f} > 상단밴드 {upper:.2f}",
                suggested_price=current_price,
            )

        return Signal(
            action=SignalAction.HOLD,
            strength=0.0,
            reason=f"가격 {current_price:.2f} - 밴드 내 중립 구간 ({lower:.2f} ~ {upper:.2f})",
        )

    def get_order_params(self, signal: Signal, balance: Balance) -> OrderRequest | None:
        """신호를 기반으로 주문 파라미터를 생성한다."""
        return None
