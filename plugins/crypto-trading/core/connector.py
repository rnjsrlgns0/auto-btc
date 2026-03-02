"""거래소 커넥터 생성 유틸리티."""

import os

from core.connectors.binance_connector import BinanceConnector
from core.connectors.upbit_connector import UpbitConnector
from core.models.enums import Exchange


def get_exchange(exchange_arg: str | None = None) -> Exchange:
    """거래소 결정: 인자 > DEFAULT_EXCHANGE 환경변수 > binance."""
    if exchange_arg:
        return Exchange(exchange_arg)
    default = os.getenv("DEFAULT_EXCHANGE", "binance")
    return Exchange(default)


async def create_connector(exchange: Exchange, config) -> BinanceConnector | UpbitConnector:
    """거래소 커넥터를 생성하고 연결."""
    ex_config = config.get_exchange_config(exchange)
    if exchange == Exchange.BINANCE:
        connector = BinanceConnector(
            api_key=ex_config.api_key,
            secret_key=ex_config.secret_key,
            testnet=ex_config.testnet,
        )
    else:
        connector = UpbitConnector(
            api_key=ex_config.api_key,
            secret_key=ex_config.secret_key,
        )
    await connector.connect()
    return connector
