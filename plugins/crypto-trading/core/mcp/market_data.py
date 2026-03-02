"""거래소 독립적인 Market Data MCP 레이어."""

import structlog

from core.connectors.base import ExchangeConnector
from core.models.enums import Exchange
from core.models.market import Candle, ExchangeInfo, OrderBook, Ticker, Trade

logger = structlog.get_logger("market_data_mcp")


class MarketDataMCP:
    """거래소에 독립적인 마켓 데이터 조회 레이어."""

    def __init__(self, connectors: dict[Exchange, ExchangeConnector]) -> None:
        self.connectors = connectors

    def _get_connector(self, exchange: Exchange) -> ExchangeConnector:
        """거래소에 해당하는 커넥터를 반환한다."""
        connector = self.connectors.get(exchange)
        if connector is None:
            raise ValueError(f"지원하지 않는 거래소: {exchange}")
        return connector

    async def get_ticker(self, exchange: Exchange, symbol: str) -> Ticker:
        """현재가 정보를 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_ticker(symbol)

    async def get_tickers(
        self, exchange: Exchange, symbols: list[str]
    ) -> list[Ticker]:
        """여러 심볼의 현재가 정보를 조회한다."""
        connector = self._get_connector(exchange)
        return [await connector.get_ticker(s) for s in symbols]

    async def get_candles(
        self,
        exchange: Exchange,
        symbol: str,
        interval: str = "1h",
        limit: int = 200,
        start_time: int | None = None,
        end_time: int | None = None,
    ) -> list[Candle]:
        """캔들 데이터를 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_candles(symbol, interval, limit)

    async def get_orderbook(
        self, exchange: Exchange, symbol: str, limit: int = 20
    ) -> OrderBook:
        """호가창을 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_orderbook(symbol, limit)

    async def get_trades(
        self, exchange: Exchange, symbol: str, limit: int = 100
    ) -> list[Trade]:
        """최근 체결 내역을 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_trades(symbol, limit)

    async def get_exchange_info(
        self, exchange: Exchange, symbol: str | None = None
    ) -> ExchangeInfo:
        """거래소 심볼 정보를 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_exchange_info(symbol)
