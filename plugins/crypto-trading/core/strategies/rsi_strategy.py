"""RSI 기반 매매 전략."""

from typing import Any

import pandas as pd
from ta.momentum import RSIIndicator

from core.models.market import Candle, Ticker
from core.models.enums import SignalAction
from core.models.portfolio import Balance
from core.models.strategy import Signal
from core.models.trading import OrderRequest
from core.strategies.base import BaseStrategy


class RSIStrategy(BaseStrategy):
    """RSI 과매수/과매도 기반 매매 전략."""

    name = "rsi"
    description = "RSI 과매수/과매도 기반 매매 전략"
    parameters = {"period": 14, "overbought": 70, "oversold": 30}

    def __init__(self) -> None:
        self.period: int = self.parameters["period"]
        self.overbought: float = self.parameters["overbought"]
        self.oversold: float = self.parameters["oversold"]

    def initialize(self, config: dict[str, Any]) -> None:
        """전략 파라미터를 초기화한다."""
        self.period = config.get("period", self.parameters["period"])
        self.overbought = config.get("overbought", self.parameters["overbought"])
        self.oversold = config.get("oversold", self.parameters["oversold"])

    def analyze(self, candles: list[Candle], ticker: Ticker) -> Signal:
        """RSI를 계산하여 매매 신호를 생성한다."""
        closes = pd.Series([c.close for c in candles])
        rsi_indicator = RSIIndicator(close=closes, window=self.period)
        rsi_values = rsi_indicator.rsi()
        current_rsi = rsi_values.iloc[-1]

        if current_rsi < self.oversold:
            strength = (self.oversold - current_rsi) / self.oversold
            return Signal(
                action=SignalAction.BUY,
                strength=min(strength, 1.0),
                reason=f"RSI {current_rsi:.1f} < 과매도 기준 {self.oversold}",
                suggested_price=ticker.price,
            )

        if current_rsi > self.overbought:
            strength = (current_rsi - self.overbought) / (100 - self.overbought)
            return Signal(
                action=SignalAction.SELL,
                strength=min(strength, 1.0),
                reason=f"RSI {current_rsi:.1f} > 과매수 기준 {self.overbought}",
                suggested_price=ticker.price,
            )

        return Signal(
            action=SignalAction.HOLD,
            strength=0.0,
            reason=f"RSI {current_rsi:.1f} - 중립 구간",
        )

    def get_order_params(self, signal: Signal, balance: Balance) -> OrderRequest | None:
        """신호를 기반으로 주문 파라미터를 생성한다."""
        return None
