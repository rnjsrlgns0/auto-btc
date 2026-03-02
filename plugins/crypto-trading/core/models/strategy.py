"""전략 모델."""

from datetime import datetime

from pydantic import BaseModel, Field

from core.models.enums import Exchange, SignalAction


class Signal(BaseModel):
    action: SignalAction
    strength: float = Field(ge=0, le=1)
    reason: str
    suggested_price: float | None = None
    suggested_quantity: float | None = None


class StrategyConfig(BaseModel):
    strategy_id: str
    name: str
    strategy_type: str
    exchange: Exchange
    symbol: str
    parameters: dict
    is_active: bool = False
    created_at: datetime


class StrategyResult(BaseModel):
    strategy_id: str
    signal: Signal
    analyzed_at: datetime
    candles_used: int
    metadata: dict = {}
