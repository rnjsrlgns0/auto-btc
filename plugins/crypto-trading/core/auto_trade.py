"""전략 기반 자동매매 스킬.

워크플로우: 전략 실행 → 신호 분석 → 리스크 체크 → 주문 실행
"""

import asyncio
from datetime import datetime, timezone

import structlog

from core.mcp.portfolio import PortfolioMCP
from core.mcp.risk import RiskManagementMCP
from core.mcp.strategy import StrategyMCP
from core.mcp.trading import TradingMCP
from core.models.enums import Exchange, OrderSide, OrderType, SignalAction
from core.models.strategy import StrategyResult
from core.models.trading import Order

logger = structlog.get_logger("auto_trade")


class TradeDecision:
    """전략 신호 → 리스크 검증 → 주문 결과를 담는 컨테이너."""

    def __init__(
        self,
        strategy_id: str,
        signal_action: SignalAction,
        signal_strength: float,
        signal_reason: str,
        risk_approved: bool,
        risk_warnings: list[str],
        risk_score: float,
        order: Order | None = None,
        skipped_reason: str | None = None,
    ) -> None:
        self.strategy_id = strategy_id
        self.signal_action = signal_action
        self.signal_strength = signal_strength
        self.signal_reason = signal_reason
        self.risk_approved = risk_approved
        self.risk_warnings = risk_warnings
        self.risk_score = risk_score
        self.order = order
        self.skipped_reason = skipped_reason
        self.timestamp = datetime.now(timezone.utc)

    @property
    def executed(self) -> bool:
        return self.order is not None

    def to_dict(self) -> dict:
        return {
            "strategy_id": self.strategy_id,
            "signal": {
                "action": self.signal_action.value,
                "strength": self.signal_strength,
                "reason": self.signal_reason,
            },
            "risk": {
                "approved": self.risk_approved,
                "warnings": self.risk_warnings,
                "score": self.risk_score,
            },
            "order": {
                "order_id": self.order.order_id,
                "symbol": self.order.symbol,
                "side": self.order.side.value,
                "quantity": self.order.quantity,
                "price": self.order.price,
            }
            if self.order
            else None,
            "skipped_reason": self.skipped_reason,
            "executed": self.executed,
            "timestamp": self.timestamp.isoformat(),
        }


# 기본 설정
_DEFAULT_STRENGTH_THRESHOLD = 0.3
_DEFAULT_ORDER_PCT = 5.0  # 총 자산의 5%


class AutoTradeSkill:
    """전략 기반 자동매매 스킬.

    워크플로우: 전략 실행 → 신호 분석 → 리스크 체크 → 주문 실행
    """

    def __init__(
        self,
        strategy_mcp: StrategyMCP,
        risk_mcp: RiskManagementMCP,
        trading_mcp: TradingMCP,
        portfolio_mcp: PortfolioMCP,
    ) -> None:
        self._strategy = strategy_mcp
        self._risk = risk_mcp
        self._trading = trading_mcp
        self._portfolio = portfolio_mcp
        self._is_running = False
        self._strength_threshold = _DEFAULT_STRENGTH_THRESHOLD
        self._order_pct = _DEFAULT_ORDER_PCT
        self._execution_log: list[TradeDecision] = []

    # ── 설정 ───────────────────────────────────────────────────

    def set_strength_threshold(self, threshold: float) -> None:
        """신호 강도 최소 기준을 설정한다 (0~1)."""
        self._strength_threshold = max(0.0, min(1.0, threshold))

    def set_order_pct(self, pct: float) -> None:
        """주문 비율을 설정한다 (총 자산 대비 %)."""
        self._order_pct = max(0.1, min(100.0, pct))

    @property
    def is_running(self) -> bool:
        return self._is_running

    # ── 단일 전략 실행 ───────────────────────────────────────────

    async def execute_strategy(
        self,
        strategy_id: str,
        dry_run: bool = False,
    ) -> TradeDecision:
        """단일 전략을 실행하고 TradeDecision을 반환한다.

        1. 전략 실행 → StrategyResult (Signal)
        2. Signal이 HOLD면 스킵
        3. Signal 강도가 기준 미달이면 스킵
        4. 포트폴리오 조회 → 수량 계산
        5. 리스크 검증
        6. approved + !dry_run 이면 주문 실행
        """
        # 전략에서 exchange/symbol 정보를 가져온다
        strategies = await self._strategy.list_strategies()
        config = next((s for s in strategies if s.strategy_id == strategy_id), None)
        exchange = config.exchange if config else Exchange.BINANCE
        symbol = config.symbol if config else "BTC/USDT"

        # 1) 전략 실행
        strategy_result = await self._strategy.run_strategy(strategy_id)
        signal = strategy_result.signal

        # 2) HOLD 신호 → 스킵
        if signal.action == SignalAction.HOLD:
            decision = TradeDecision(
                strategy_id=strategy_id,
                signal_action=signal.action,
                signal_strength=signal.strength,
                signal_reason=signal.reason,
                risk_approved=False,
                risk_warnings=[],
                risk_score=0.0,
                skipped_reason="HOLD 신호",
            )
            self._execution_log.append(decision)
            return decision

        # 3) 신호 강도 기준 미달 → 스킵
        if signal.strength < self._strength_threshold:
            reason = f"신호 강도 {signal.strength:.2f} < 기준 {self._strength_threshold:.2f}"
            decision = TradeDecision(
                strategy_id=strategy_id,
                signal_action=signal.action,
                signal_strength=signal.strength,
                signal_reason=signal.reason,
                risk_approved=False,
                risk_warnings=[],
                risk_score=0.0,
                skipped_reason=reason,
            )
            self._execution_log.append(decision)
            return decision

        # 4) 주문 수량 계산
        price = signal.suggested_price
        if price is None or price <= 0:
            ticker = await self._strategy.market_data_mcp.get_ticker(exchange, symbol)
            price = ticker.price

        summary = await self._portfolio.get_portfolio_summary(exchange)
        order_value = summary.total_value * (self._order_pct / 100)
        quantity = order_value / price if price > 0 else 0.0

        if quantity <= 0:
            decision = TradeDecision(
                strategy_id=strategy_id,
                signal_action=signal.action,
                signal_strength=signal.strength,
                signal_reason=signal.reason,
                risk_approved=False,
                risk_warnings=[],
                risk_score=0.0,
                skipped_reason="계산된 수량이 0 이하",
            )
            self._execution_log.append(decision)
            return decision

        side = OrderSide.BUY if signal.action == SignalAction.BUY else OrderSide.SELL

        # 5) 리스크 검증
        risk_check = await self._risk.check_risk(
            exchange=exchange,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
        )

        if not risk_check.approved:
            decision = TradeDecision(
                strategy_id=strategy_id,
                signal_action=signal.action,
                signal_strength=signal.strength,
                signal_reason=signal.reason,
                risk_approved=False,
                risk_warnings=risk_check.warnings,
                risk_score=risk_check.risk_score,
                skipped_reason="리스크 검증 실패",
            )
            self._execution_log.append(decision)

            await logger.awarning(
                "trade_rejected_by_risk",
                strategy_id=strategy_id,
                warnings=risk_check.warnings,
            )
            return decision

        # 6) dry_run 모드 → 주문 없이 반환
        if dry_run:
            decision = TradeDecision(
                strategy_id=strategy_id,
                signal_action=signal.action,
                signal_strength=signal.strength,
                signal_reason=signal.reason,
                risk_approved=True,
                risk_warnings=risk_check.warnings,
                risk_score=risk_check.risk_score,
                skipped_reason="dry_run 모드",
            )
            self._execution_log.append(decision)
            return decision

        # 7) 주문 실행
        order = await self._trading.place_order(
            exchange=exchange,
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET,
            quantity=quantity,
            price=price,
        )

        decision = TradeDecision(
            strategy_id=strategy_id,
            signal_action=signal.action,
            signal_strength=signal.strength,
            signal_reason=signal.reason,
            risk_approved=True,
            risk_warnings=risk_check.warnings,
            risk_score=risk_check.risk_score,
            order=order,
        )
        self._execution_log.append(decision)

        await logger.ainfo(
            "trade_executed",
            strategy_id=strategy_id,
            symbol=symbol,
            side=side.value,
            quantity=quantity,
            order_id=order.order_id,
        )

        return decision

    # ── 전체 활성 전략 실행 ──────────────────────────────────────

    async def run_all(
        self,
        exchange: Exchange | None = None,
    ) -> list[TradeDecision]:
        """모든 활성 전략을 실행하고 결과를 반환한다."""
        strategies = await self._strategy.list_strategies(active_only=True)

        if exchange is not None:
            strategies = [s for s in strategies if s.exchange == exchange]

        decisions: list[TradeDecision] = []
        for config in strategies:
            try:
                decision = await self.execute_strategy(config.strategy_id)
                decisions.append(decision)
            except Exception as e:
                await logger.awarning(
                    "auto_trade_strategy_failed",
                    strategy_id=config.strategy_id,
                    error=str(e),
                )

        executed = sum(1 for d in decisions if d.executed)
        await logger.ainfo(
            "auto_trade_cycle_complete",
            total=len(decisions),
            executed=executed,
            skipped=len(decisions) - executed,
        )

        return decisions

    # ── 자동매매 루프 (하위 호환) ──────────────────────────────

    async def run_once(
        self,
        exchange: Exchange,
        symbol: str,
        strategy_id: str,
    ) -> dict:
        """단일 전략 1회 실행 (dict 반환, 하위 호환)."""
        decision = await self.execute_strategy(strategy_id)
        return decision.to_dict()

    async def run_cycle(
        self,
        exchange: Exchange | None = None,
    ) -> list[dict]:
        """모든 활성 전략 1사이클 실행 (dict 반환, 하위 호환)."""
        decisions = await self.run_all(exchange=exchange)
        return [d.to_dict() for d in decisions]

    async def start_auto_trade(
        self,
        exchange: Exchange | None = None,
        interval_seconds: int = 60,
    ) -> None:
        """자동매매 루프를 시작한다."""
        self._is_running = True

        await logger.ainfo(
            "auto_trade_started",
            exchange=exchange.value if exchange else "all",
            interval_seconds=interval_seconds,
        )

        while self._is_running:
            try:
                await self.run_cycle(exchange=exchange)
            except Exception as e:
                await logger.awarning(
                    "auto_trade_cycle_error",
                    error=str(e),
                )

            await asyncio.sleep(interval_seconds)

        await logger.ainfo("auto_trade_stopped")

    async def stop_auto_trade(self) -> None:
        """자동매매 루프를 중지한다."""
        self._is_running = False
        await logger.ainfo("auto_trade_stop_requested")

    # ── 실행 로그 ──────────────────────────────────────────────

    def get_execution_log(self, limit: int = 50) -> list[dict]:
        """최근 실행 로그를 반환한다."""
        return [d.to_dict() for d in self._execution_log[-limit:]]

    def clear_execution_log(self) -> int:
        """실행 로그를 초기화한다."""
        count = len(self._execution_log)
        self._execution_log.clear()
        return count
