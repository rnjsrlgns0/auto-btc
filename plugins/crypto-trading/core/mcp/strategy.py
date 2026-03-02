"""전략 관리 MCP 레이어."""

import uuid
from datetime import datetime, timezone

import structlog

from core.connectors.base import ExchangeConnector
from core.mcp.market_data import MarketDataMCP
from core.models.enums import Exchange
from core.models.strategy import Signal, StrategyConfig, StrategyResult
from core.strategies.base import BaseStrategy, get_strategy_registry

logger = structlog.get_logger("strategy_mcp")


class StrategyMCP:
    """대화형 전략 관리 및 실행 레이어."""

    def __init__(
        self,
        connectors: dict[Exchange, ExchangeConnector],
        market_data_mcp: MarketDataMCP,
    ) -> None:
        self.connectors = connectors
        self.market_data_mcp = market_data_mcp
        self._active_strategies: dict[str, tuple[BaseStrategy, StrategyConfig]] = {}

    # ── 대화형 전략 관리 (CRUD) ──────────────────────────────

    async def add_strategy(self, config: StrategyConfig) -> StrategyConfig:
        """전략을 등록한다."""
        registry = get_strategy_registry()
        strategy_cls = registry.get(config.strategy_type)
        if strategy_cls is None:
            raise ValueError(f"알 수 없는 전략 타입: {config.strategy_type}")

        strategy = strategy_cls()
        strategy.initialize(config.parameters)

        if not config.strategy_id:
            config = config.model_copy(update={"strategy_id": uuid.uuid4().hex[:8]})

        self._active_strategies[config.strategy_id] = (strategy, config)

        await logger.ainfo(
            "strategy_added",
            strategy_id=config.strategy_id,
            strategy_type=config.strategy_type,
            symbol=config.symbol,
        )

        return config

    async def remove_strategy(self, strategy_id: str) -> bool:
        """전략을 제거한다."""
        removed = self._active_strategies.pop(strategy_id, None)
        if removed is None:
            return False

        await logger.ainfo("strategy_removed", strategy_id=strategy_id)
        return True

    async def update_strategy(self, strategy_id: str, parameters: dict) -> StrategyConfig:
        """전략 파라미터를 업데이트한다."""
        entry = self._active_strategies.get(strategy_id)
        if entry is None:
            raise ValueError(f"전략을 찾을 수 없음: {strategy_id}")

        strategy, config = entry
        new_params = {**config.parameters, **parameters}
        strategy.initialize(new_params)
        updated_config = config.model_copy(update={"parameters": new_params})
        self._active_strategies[strategy_id] = (strategy, updated_config)

        await logger.ainfo(
            "strategy_updated",
            strategy_id=strategy_id,
            parameters=new_params,
        )

        return updated_config

    async def list_strategies(self, active_only: bool = False) -> list[StrategyConfig]:
        """등록된 전략 목록을 반환한다."""
        configs = [config for _, config in self._active_strategies.values()]
        if active_only:
            configs = [c for c in configs if c.is_active]
        return configs

    async def toggle_strategy(self, strategy_id: str, active: bool) -> StrategyConfig:
        """전략의 활성 상태를 변경한다."""
        entry = self._active_strategies.get(strategy_id)
        if entry is None:
            raise ValueError(f"전략을 찾을 수 없음: {strategy_id}")

        strategy, config = entry
        updated_config = config.model_copy(update={"is_active": active})
        self._active_strategies[strategy_id] = (strategy, updated_config)

        await logger.ainfo(
            "strategy_toggled",
            strategy_id=strategy_id,
            is_active=active,
        )

        return updated_config

    # ── 전략 실행 ─────────────────────────────────────────────

    async def run_strategy(self, strategy_id: str) -> StrategyResult:
        """단일 전략을 실행한다."""
        entry = self._active_strategies.get(strategy_id)
        if entry is None:
            raise ValueError(f"전략을 찾을 수 없음: {strategy_id}")

        strategy, config = entry

        candles = await self.market_data_mcp.get_candles(
            exchange=config.exchange,
            symbol=config.symbol,
            interval="1h",
            limit=200,
        )
        ticker = await self.market_data_mcp.get_ticker(
            exchange=config.exchange,
            symbol=config.symbol,
        )

        signal = strategy.analyze(candles, ticker)

        result = StrategyResult(
            strategy_id=strategy_id,
            signal=signal,
            analyzed_at=datetime.now(timezone.utc),
            candles_used=len(candles),
            metadata={"strategy_type": config.strategy_type, "symbol": config.symbol},
        )

        await logger.ainfo(
            "strategy_executed",
            strategy_id=strategy_id,
            action=signal.action.value,
            strength=signal.strength,
        )

        return result

    async def run_all_active(self) -> list[StrategyResult]:
        """활성화된 모든 전략을 실행한다."""
        results: list[StrategyResult] = []
        for strategy_id, (_, config) in self._active_strategies.items():
            if not config.is_active:
                continue
            try:
                result = await self.run_strategy(strategy_id)
                results.append(result)
            except Exception as e:
                await logger.awarning(
                    "strategy_execution_failed",
                    strategy_id=strategy_id,
                    error=str(e),
                )
        return results
