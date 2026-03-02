"""트레이딩 모델."""

from datetime import datetime

from pydantic import BaseModel

from core.models.enums import Exchange, OrderSide, OrderStatus, OrderType


class Order(BaseModel):
    order_id: str
    exchange: Exchange
    symbol: str
    side: OrderSide
    order_type: OrderType
    status: OrderStatus
    price: float | None = None
    quantity: float
    executed_quantity: float = 0.0
    quote_amount: float | None = None
    commission: float = 0.0
    commission_asset: str | None = None
    created_at: datetime
    updated_at: datetime | None = None


class OCOOrder(BaseModel):
    order_list_id: str
    exchange: Exchange
    symbol: str
    orders: list[Order]
    status: OrderStatus


class OrderRequest(BaseModel):
    exchange: Exchange
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float | None = None
    price: float | None = None
    quote_amount: float | None = None
    stop_price: float | None = None
