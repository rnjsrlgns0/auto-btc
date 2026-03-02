"""전략 기본 클래스 및 레지스트리."""

from abc import ABC, abstractmethod
from typing import Any

from core.models.market import Candle, Ticker
from core.models.portfolio import Balance
from core.models.strategy import Signal
from core.models.trading import OrderRequest

# 전략 레지스트리: 이름 -> 전략 클래스 매핑
_strategy_registry: dict[str, type["BaseStrategy"]] = {}


def get_strategy_registry() -> dict[str, type["BaseStrategy"]]:
    """등록된 전략 레지스트리를 반환한다."""
    return _strategy_registry.copy()


class BaseStrategy(ABC):
    """매매 전략 기본 클래스.

    `strategies/` 디렉토리에 이 클래스를 상속한 전략을 두면 자동으로 등록된다.
    """

    name: str
    description: str
    parameters: dict[str, Any]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if hasattr(cls, "name") and cls.name:
            _strategy_registry[cls.name] = cls

    @abstractmethod
    def initialize(self, config: dict[str, Any]) -> None:
        """전략 파라미터를 초기화한다."""
        ...

    @abstractmethod
    def analyze(self, candles: list[Candle], ticker: Ticker) -> Signal:
        """시장 데이터를 분석하여 매매 신호를 생성한다."""
        ...

    @abstractmethod
    def get_order_params(self, signal: Signal, balance: Balance) -> OrderRequest | None:
        """신호를 기반으로 주문 파라미터를 생성한다."""
        ...
