"""crypto-strategy 스킬 실행 스크립트.

Usage:
    python run.py list [--active]
    python run.py run STRATEGY_ID [--dry-run]
    python run.py create TYPE SYMBOL [--params '{}'] [--exchange binance|upbit]
    python run.py delete STRATEGY_ID
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from core.bootstrap import bootstrap
bootstrap()

from core.config import TradingConfig
from core.connector import create_connector, get_exchange
from core.symbol import normalize_symbol
from core.mcp.market_data import MarketDataMCP
from core.mcp.strategy import StrategyMCP
from core.models.strategy import StrategyConfig

# 전략 레지스트리 등록
import core.strategies.rsi_strategy  # noqa: F401
import core.strategies.bollinger_strategy  # noqa: F401
import core.strategies.dca_strategy  # noqa: F401
import core.strategies.grid_strategy  # noqa: F401
import core.strategies.sltp_strategy  # noqa: F401


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="전략 관리")
    parser.add_argument("action", choices=["list", "run", "create", "delete"])
    parser.add_argument("target", nargs="?", default=None)
    parser.add_argument("symbol", nargs="?", default=None)
    parser.add_argument("--active", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--params", default="{}")
    parser.add_argument("--exchange", "-e", default=None, choices=["binance", "upbit"])
    return parser


def format_strategy_config(config) -> dict:
    return {
        "strategy_id": config.strategy_id, "name": config.name,
        "strategy_type": config.strategy_type, "exchange": config.exchange.value,
        "symbol": config.symbol, "is_active": config.is_active,
        "parameters": config.parameters, "created_at": config.created_at.isoformat(),
    }


def format_strategy_result(result) -> dict:
    return {
        "strategy_id": result.strategy_id,
        "signal": {
            "action": result.signal.action.value, "strength": result.signal.strength,
            "reason": result.signal.reason, "suggested_price": result.signal.suggested_price,
            "suggested_quantity": result.signal.suggested_quantity,
        },
        "analyzed_at": result.analyzed_at.isoformat(),
        "candles_used": result.candles_used, "metadata": result.metadata,
    }


async def main():
    args = build_parser().parse_args()
    config = TradingConfig()
    exchange = get_exchange(args.exchange)

    connector = await create_connector(exchange, config)
    try:
        market_mcp = MarketDataMCP({exchange: connector})
        strategy_mcp = StrategyMCP({exchange: connector}, market_mcp)
        result = {}

        if args.action == "list":
            strategies = await strategy_mcp.list_strategies(active_only=args.active)
            result["strategies"] = [format_strategy_config(s) for s in strategies]
        elif args.action == "run":
            if not args.target:
                print(json.dumps({"error": "전략 ID를 지정하세요."}, ensure_ascii=False)); return
            sr = await strategy_mcp.run_strategy(args.target)
            result["result"] = format_strategy_result(sr)
            result["dry_run"] = args.dry_run
        elif args.action == "create":
            if not args.target or not args.symbol:
                print(json.dumps({"error": "전략 타입과 심볼을 지정하세요."}, ensure_ascii=False)); return
            symbol = normalize_symbol(args.symbol, exchange)
            new_config = StrategyConfig(
                strategy_id=f"{args.target}_{args.symbol.lower()}", name=f"{args.target.upper()} {args.symbol.upper()}",
                strategy_type=args.target, exchange=exchange, symbol=symbol,
                parameters=json.loads(args.params), is_active=False, created_at=datetime.now(timezone.utc),
            )
            created = await strategy_mcp.add_strategy(new_config)
            result["created"] = format_strategy_config(created)
        elif args.action == "delete":
            if not args.target:
                print(json.dumps({"error": "전략 ID를 지정하세요."}, ensure_ascii=False)); return
            result["deleted"] = await strategy_mcp.remove_strategy(args.target)

        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        await connector.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
