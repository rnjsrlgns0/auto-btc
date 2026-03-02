"""마켓 데이터 모델."""

from datetime import datetime

from pydantic import BaseModel

from core.models.enums import Exchange, OrderSide


class Ticker(BaseModel):
    exchange: Exchange
    symbol: str
    price: float
    bid: float
    ask: float
    volume_24h: float
    change_rate_24h: float
    timestamp: datetime


class Candle(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class OrderBookEntry(BaseModel):
    price: float
    quantity: float


class OrderBook(BaseModel):
    exchange: Exchange
    symbol: str
    bids: list[OrderBookEntry]
    asks: list[OrderBookEntry]
    timestamp: datetime


class Trade(BaseModel):
    price: float
    quantity: float
    side: OrderSide
    timestamp: datetime


class ExchangeInfo(BaseModel):
    symbol: str
    base_asset: str
    quote_asset: str
    min_qty: float | None = None
    max_qty: float | None = None
    step_size: float | None = None
    tick_size: float | None = None
    min_notional: float | None = None


class MarketWarning(BaseModel):
    symbol: str
    warning_type: str
    description: str
    timestamp: datetime
