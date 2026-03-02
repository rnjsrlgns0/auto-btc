"""거래소 커넥터 추상 기본 클래스 및 Rate Limiter."""

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Any

from core.models.enums import Exchange
from core.models.market import Candle, ExchangeInfo, OrderBook, Ticker, Trade
from core.models.portfolio import Balance
from core.models.trading import Order, OrderRequest


class TokenBucketRateLimiter:
    """Token Bucket 기반 Rate Limiter."""

    def __init__(self, rate: float, capacity: int) -> None:
        self.rate = rate  # tokens per second
        self.capacity = capacity
        self.tokens = float(capacity)
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """토큰을 하나 소비한다. 토큰이 없으면 대기."""
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_refill
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self._last_refill = now

            if self.tokens < 1:
                wait_time = (1 - self.tokens) / self.rate
                await asyncio.sleep(wait_time)
                self.tokens = 0
            else:
                self.tokens -= 1


class ExchangeConnector(ABC):
    """거래소 커넥터 추상 기본 클래스."""

    def __init__(self, exchange: Exchange, api_key: str, secret_key: str, testnet: bool = True) -> None:
        self.exchange = exchange
        self.api_key = api_key
        self.secret_key = secret_key
        self.testnet = testnet
        self.rate_limiter = TokenBucketRateLimiter(rate=10, capacity=20)
        self._connected = False

    @abstractmethod
    async def connect(self) -> None:
        """거래소 API에 연결한다."""
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        """거래소 API 연결을 해제한다."""
        ...

    @abstractmethod
    async def request(self, method: str, endpoint: str, **kwargs: Any) -> Any:
        """REST API 요청을 보낸다."""
        ...

    @abstractmethod
    async def subscribe(self, channels: list[str], symbol: str) -> str:
        """WebSocket 채널을 구독한다. subscription_id를 반환."""
        ...

    @abstractmethod
    async def unsubscribe(self, subscription_id: str) -> None:
        """WebSocket 구독을 해제한다."""
        ...

    @abstractmethod
    async def get_ticker(self, symbol: str) -> Ticker:
        """현재가 정보를 조회한다."""
        ...

    @abstractmethod
    async def get_candles(self, symbol: str, interval: str = "1h", limit: int = 200) -> list[Candle]:
        """캔들 데이터를 조회한다."""
        ...

    @abstractmethod
    async def get_orderbook(self, symbol: str, limit: int = 20) -> OrderBook:
        """호가창을 조회한다."""
        ...

    @abstractmethod
    async def get_trades(self, symbol: str, limit: int = 100) -> list[Trade]:
        """최근 체결 내역을 조회한다."""
        ...

    @abstractmethod
    async def get_balances(self, hide_zero: bool = True) -> list[Balance]:
        """보유 자산을 조회한다."""
        ...

    @abstractmethod
    async def place_order(self, request: OrderRequest) -> Order:
        """주문을 생성한다."""
        ...

    @abstractmethod
    async def cancel_order(self, symbol: str, order_id: str) -> Order:
        """주문을 취소한다."""
        ...

    @abstractmethod
    async def get_order(self, symbol: str, order_id: str) -> Order:
        """주문 상태를 조회한다."""
        ...

    @abstractmethod
    async def get_open_orders(self, symbol: str | None = None) -> list[Order]:
        """미체결 주문 목록을 조회한다."""
        ...

    @abstractmethod
    async def get_exchange_info(self, symbol: str | None = None) -> ExchangeInfo:
        """거래소 심볼 정보를 조회한다."""
        ...

    @property
    def is_connected(self) -> bool:
        return self._connected
