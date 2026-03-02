"""리스크 관리 모델."""

from pydantic import BaseModel, Field

from core.models.enums import Exchange


class RiskLimits(BaseModel):
    max_position_size_pct: float = 30.0
    max_daily_loss_pct: float = 5.0
    max_order_value: float | None = None
    max_open_positions: int = 10
    max_leverage: int = 5


class RiskCheckResult(BaseModel):
    approved: bool
    warnings: list[str] = []
    max_allowed_quantity: float | None = None
    risk_score: float = Field(ge=0, le=1)


class Exposure(BaseModel):
    exchange: Exchange
    total_value: float
    positions_count: int
    largest_position_pct: float
    daily_pnl: float
    max_drawdown: float
    risk_level: str  # "low", "medium", "high", "critical"


class SafetyConfig(BaseModel):
    stop_loss_pct: float | None = None
    take_profit_pct: float | None = None
    trailing_stop_callback_rate: float | None = None


class CircuitBreakerConfig(BaseModel):
    max_loss_pct: float = 10.0
    time_window_minutes: int = 60
    cooldown_minutes: int = 120
    is_active: bool = False
