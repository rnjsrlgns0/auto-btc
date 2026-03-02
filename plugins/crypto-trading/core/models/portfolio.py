"""포트폴리오 모델."""

from datetime import datetime

from pydantic import BaseModel

from core.models.enums import Exchange, OrderSide


class Balance(BaseModel):
    asset: str
    free: float
    locked: float
    total: float
    avg_buy_price: float | None = None


class AssetSummary(BaseModel):
    asset: str
    quantity: float
    current_price: float
    current_value: float
    cost_basis: float | None = None
    pnl: float | None = None
    pnl_rate: float | None = None
    weight_pct: float


class PortfolioSummary(BaseModel):
    exchange: Exchange
    quote_currency: str
    total_value: float
    total_cost: float | None = None
    total_pnl: float | None = None
    pnl_rate: float | None = None
    assets: list[AssetSummary]
    timestamp: datetime


class TradeRecord(BaseModel):
    exchange: Exchange
    symbol: str
    side: OrderSide
    price: float
    quantity: float
    quote_amount: float
    commission: float
    commission_asset: str
    timestamp: datetime
