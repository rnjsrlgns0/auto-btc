"""선물 모델."""

from datetime import datetime

from pydantic import BaseModel

from core.models.enums import MarginType, PositionSide
from core.models.trading import Order


class FuturesPosition(BaseModel):
    symbol: str
    side: PositionSide
    size: float
    entry_price: float
    mark_price: float
    unrealized_pnl: float
    leverage: int
    margin_type: MarginType
    liquidation_price: float | None = None


class FuturesOrder(Order):
    position_side: PositionSide
    stop_price: float | None = None
    callback_rate: float | None = None


class FundingRate(BaseModel):
    symbol: str
    funding_rate: float
    funding_time: datetime
