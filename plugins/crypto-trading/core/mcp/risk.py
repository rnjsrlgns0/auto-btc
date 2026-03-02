"""리스크 관리 MCP 레이어."""

from datetime import datetime, timezone

import structlog

from core.connectors.base import ExchangeConnector
from core.symbol import extract_base_asset, get_portfolio_symbols
from core.mcp.portfolio import PortfolioMCP
from core.mcp.trading import TradingMCP
from core.models.enums import Exchange, OrderSide, OrderType
from core.models.risk import (
    CircuitBreakerConfig,
    Exposure,
    RiskCheckResult,
    RiskLimits,
    SafetyConfig,
)
from core.models.trading import Order

logger = structlog.get_logger("risk_mcp")


class RiskManagementMCP:
    """거래소에 독립적인 리스크 관리 레이어."""

    def __init__(
        self,
        connectors: dict[Exchange, ExchangeConnector],
        trading_mcp: TradingMCP,
        portfolio_mcp: PortfolioMCP,
    ) -> None:
        self._connectors = connectors
        self._trading_mcp = trading_mcp
        self._portfolio_mcp = portfolio_mcp
        self._risk_limits = RiskLimits()
        self._circuit_breaker = CircuitBreakerConfig()
        self._safety_configs: dict[str, SafetyConfig] = {}  # symbol -> config
        self._daily_pnl: dict[Exchange, float] = {}
        self._trade_log: list[dict] = []
        self._emergency_active = False

    def _get_connector(self, exchange: Exchange) -> ExchangeConnector:
        """거래소에 해당하는 커넥터를 반환한다."""
        connector = self._connectors.get(exchange)
        if connector is None:
            raise ValueError(f"지원하지 않는 거래소: {exchange}")
        return connector

    # ── 리스크 체크 ────────────────────────────────────────────

    async def check_risk(
        self,
        exchange: Exchange,
        symbol: str,
        side: OrderSide,
        quantity: float,
        price: float,
    ) -> RiskCheckResult:
        """주문 전 리스크를 검증한다."""
        warnings: list[str] = []
        risk_score = 0.0

        # PORTFOLIO 종목은 트레이딩 대상에서 제외
        portfolio = get_portfolio_symbols()
        base_asset = extract_base_asset(symbol)
        if base_asset in portfolio:
            return RiskCheckResult(
                approved=False,
                warnings=[f"PORTFOLIO 종목 제외: {base_asset}"],
                risk_score=0.0,
            )

        # 긴급 정지 상태이면 무조건 거부
        if self._emergency_active:
            return RiskCheckResult(
                approved=False,
                warnings=["긴급 정지 활성화 상태"],
                risk_score=1.0,
            )

        # 서킷 브레이커 체크
        if await self.check_circuit_breaker(exchange):
            return RiskCheckResult(
                approved=False,
                warnings=["서킷 브레이커 발동 상태"],
                risk_score=1.0,
            )

        order_value = quantity * price
        limits = self._risk_limits

        # 포트폴리오 조회
        summary = await self._portfolio_mcp.get_portfolio_summary(exchange)
        total_value = summary.total_value if summary.total_value > 0 else 1.0

        # 1) 포지션 크기 % 확인
        position_pct = (order_value / total_value) * 100
        if position_pct > limits.max_position_size_pct:
            warnings.append(
                f"포지션 크기 {position_pct:.1f}%가 한도 {limits.max_position_size_pct}%를 초과"
            )
            risk_score = max(risk_score, 0.9)

        # 2) 일일 손실 확인
        daily_pnl = self._daily_pnl.get(exchange, 0.0)
        daily_loss_pct = abs(min(daily_pnl, 0.0)) / total_value * 100
        if daily_loss_pct > limits.max_daily_loss_pct:
            warnings.append(
                f"일일 손실 {daily_loss_pct:.1f}%가 한도 {limits.max_daily_loss_pct}%를 초과"
            )
            risk_score = max(risk_score, 0.95)

        # 3) 최대 포지션 수 확인
        positions_count = len([a for a in summary.assets if a.quantity > 0])
        if side == OrderSide.BUY and positions_count >= limits.max_open_positions:
            warnings.append(
                f"포지션 수 {positions_count}가 한도 {limits.max_open_positions}에 도달"
            )
            risk_score = max(risk_score, 0.8)

        # 4) 최대 주문 금액 확인
        if limits.max_order_value is not None and order_value > limits.max_order_value:
            warnings.append(
                f"주문 금액 {order_value:.2f}가 한도 {limits.max_order_value:.2f}를 초과"
            )
            risk_score = max(risk_score, 0.85)

        # risk_score 기본 계산 (경고 없으면 낮은 점수)
        if not warnings:
            risk_score = min(position_pct / 100, 0.5)

        approved = len(warnings) == 0

        # 최대 허용 수량 계산
        max_allowed_value = total_value * (limits.max_position_size_pct / 100)
        if limits.max_order_value is not None:
            max_allowed_value = min(max_allowed_value, limits.max_order_value)
        max_allowed_quantity = max_allowed_value / price if price > 0 else None

        await logger.ainfo(
            "risk_check",
            exchange=exchange.value,
            symbol=symbol,
            approved=approved,
            risk_score=risk_score,
            warnings=warnings,
        )

        return RiskCheckResult(
            approved=approved,
            warnings=warnings,
            max_allowed_quantity=max_allowed_quantity,
            risk_score=risk_score,
        )

    # ── 리스크 한도 설정 ───────────────────────────────────────

    def set_risk_limits(self, limits: RiskLimits) -> RiskLimits:
        """리스크 한도를 설정한다."""
        self._risk_limits = limits
        return self._risk_limits

    # ── 노출도 조회 ────────────────────────────────────────────

    async def get_exposure(self, exchange: Exchange) -> Exposure:
        """거래소의 현재 리스크 노출도를 조회한다."""
        summary = await self._portfolio_mcp.get_portfolio_summary(exchange)

        total_value = summary.total_value
        positions_count = len([a for a in summary.assets if a.quantity > 0])

        # 가장 큰 포지션 비중
        largest_pct = 0.0
        if summary.assets:
            largest_pct = max(a.weight_pct for a in summary.assets)

        daily_pnl = self._daily_pnl.get(exchange, 0.0)

        # 최대 낙폭 (일일 PnL 기반 간소화)
        max_drawdown = abs(min(daily_pnl, 0.0))

        # 리스크 레벨 계산
        daily_loss_pct = (max_drawdown / total_value * 100) if total_value > 0 else 0.0
        if daily_loss_pct > self._risk_limits.max_daily_loss_pct:
            risk_level = "critical"
        elif daily_loss_pct > self._risk_limits.max_daily_loss_pct * 0.7:
            risk_level = "high"
        elif daily_loss_pct > self._risk_limits.max_daily_loss_pct * 0.4:
            risk_level = "medium"
        else:
            risk_level = "low"

        return Exposure(
            exchange=exchange,
            total_value=total_value,
            positions_count=positions_count,
            largest_position_pct=largest_pct,
            daily_pnl=daily_pnl,
            max_drawdown=max_drawdown,
            risk_level=risk_level,
        )

    # ── 손절 / 익절 ───────────────────────────────────────────

    async def activate_stop_loss(
        self,
        exchange: Exchange,
        symbol: str,
        stop_price: float,
        quantity: float,
    ) -> Order | dict:
        """손절 주문을 활성화한다."""
        if exchange == Exchange.BINANCE:
            # Binance: native STOP_LOSS_LIMIT 주문
            order = await self._trading_mcp.place_order(
                exchange=exchange,
                symbol=symbol,
                side=OrderSide.SELL,
                order_type=OrderType.STOP_LOSS_LIMIT,
                quantity=quantity,
                price=stop_price,
                stop_price=stop_price,
            )
            await logger.ainfo(
                "stop_loss_activated",
                exchange=exchange.value,
                symbol=symbol,
                stop_price=stop_price,
                order_id=order.order_id,
            )
            return order
        else:
            # Upbit: 소프트웨어 방식 (SafetyConfig에 등록)
            config = self._safety_configs.get(symbol, SafetyConfig())
            config.stop_loss_pct = stop_price
            self._safety_configs[symbol] = config

            await logger.ainfo(
                "stop_loss_registered_software",
                exchange=exchange.value,
                symbol=symbol,
                stop_price=stop_price,
            )
            return {
                "type": "software_stop_loss",
                "exchange": exchange.value,
                "symbol": symbol,
                "stop_price": stop_price,
                "quantity": quantity,
                "status": "registered",
            }

    async def activate_take_profit(
        self,
        exchange: Exchange,
        symbol: str,
        target_price: float,
        quantity: float,
    ) -> Order | dict:
        """익절 주문을 활성화한다."""
        if exchange == Exchange.BINANCE:
            # Binance: native TAKE_PROFIT_LIMIT 주문
            order = await self._trading_mcp.place_order(
                exchange=exchange,
                symbol=symbol,
                side=OrderSide.SELL,
                order_type=OrderType.TAKE_PROFIT_LIMIT,
                quantity=quantity,
                price=target_price,
                stop_price=target_price,
            )
            await logger.ainfo(
                "take_profit_activated",
                exchange=exchange.value,
                symbol=symbol,
                target_price=target_price,
                order_id=order.order_id,
            )
            return order
        else:
            # Upbit: 소프트웨어 방식
            config = self._safety_configs.get(symbol, SafetyConfig())
            config.take_profit_pct = target_price
            self._safety_configs[symbol] = config

            await logger.ainfo(
                "take_profit_registered_software",
                exchange=exchange.value,
                symbol=symbol,
                target_price=target_price,
            )
            return {
                "type": "software_take_profit",
                "exchange": exchange.value,
                "symbol": symbol,
                "target_price": target_price,
                "quantity": quantity,
                "status": "registered",
            }

    # ── 긴급 정지 ──────────────────────────────────────────────

    async def emergency_stop(self, exchange: Exchange) -> dict:
        """모든 주문 취소 + 포지션 청산 + 긴급 정지 활성화."""
        # 1) 미체결 주문 전부 취소
        cancelled_orders = await self._trading_mcp.cancel_all_orders(exchange)

        # 2) 보유 포지션 시장가 청산
        balances = await self._portfolio_mcp.get_balances(exchange, hide_zero=True)
        closed_positions: list[Order] = []

        quote_currencies = {"USDT", "KRW", "BUSD", "USDC"}
        for balance in balances:
            if balance.asset in quote_currencies:
                continue
            if balance.free <= 0:
                continue

            # 심볼 결정
            if exchange == Exchange.UPBIT:
                symbol = f"KRW-{balance.asset}"
            else:
                symbol = f"{balance.asset}/USDT"

            try:
                order = await self._trading_mcp.place_order(
                    exchange=exchange,
                    symbol=symbol,
                    side=OrderSide.SELL,
                    order_type=OrderType.MARKET,
                    quantity=balance.free,
                )
                closed_positions.append(order)
            except Exception as e:
                await logger.awarning(
                    "emergency_close_failed",
                    symbol=symbol,
                    error=str(e),
                )

        # 3) 긴급 정지 플래그 활성화
        self._emergency_active = True

        await logger.awarning(
            "emergency_stop_activated",
            exchange=exchange.value,
            cancelled_orders=len(cancelled_orders),
            closed_positions=len(closed_positions),
        )

        return {
            "exchange": exchange.value,
            "emergency_active": True,
            "cancelled_orders": len(cancelled_orders),
            "closed_positions": len(closed_positions),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # ── 서킷 브레이커 ─────────────────────────────────────────

    def activate_circuit_breaker(
        self, config: CircuitBreakerConfig
    ) -> CircuitBreakerConfig:
        """서킷 브레이커를 설정한다."""
        self._circuit_breaker = config
        return self._circuit_breaker

    async def check_circuit_breaker(self, exchange: Exchange) -> bool:
        """서킷 브레이커 발동 여부를 확인한다."""
        if not self._circuit_breaker.is_active:
            return False

        summary = await self._portfolio_mcp.get_portfolio_summary(exchange)
        total_value = summary.total_value if summary.total_value > 0 else 1.0

        daily_pnl = self._daily_pnl.get(exchange, 0.0)
        loss_pct = abs(min(daily_pnl, 0.0)) / total_value * 100

        if loss_pct >= self._circuit_breaker.max_loss_pct:
            await logger.awarning(
                "circuit_breaker_triggered",
                exchange=exchange.value,
                loss_pct=loss_pct,
                threshold=self._circuit_breaker.max_loss_pct,
            )
            return True

        return False

    # ── 안전장치 상태 조회 ─────────────────────────────────────

    async def get_safety_status(self, exchange: Exchange) -> dict:
        """전체 안전장치 상태를 조회한다."""
        exposure = await self.get_exposure(exchange)

        return {
            "exchange": exchange.value,
            "emergency_active": self._emergency_active,
            "circuit_breaker": {
                "is_active": self._circuit_breaker.is_active,
                "max_loss_pct": self._circuit_breaker.max_loss_pct,
                "time_window_minutes": self._circuit_breaker.time_window_minutes,
                "cooldown_minutes": self._circuit_breaker.cooldown_minutes,
            },
            "risk_limits": self._risk_limits.model_dump(),
            "safety_configs": {
                symbol: config.model_dump()
                for symbol, config in self._safety_configs.items()
            },
            "exposure": exposure.model_dump(),
        }
