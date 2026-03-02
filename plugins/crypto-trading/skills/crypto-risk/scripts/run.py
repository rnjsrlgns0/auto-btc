"""crypto-risk 스킬 실행 스크립트.

Usage:
    python run.py status [--exchange binance|upbit]
    python run.py check SYMBOL SIDE QTY PRICE [--exchange binance|upbit]
    python run.py emergency [--exchange binance|upbit]
    python run.py limits [--set '{}']
"""

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from core.bootstrap import bootstrap
bootstrap()

from core.config import TradingConfig
from core.connector import create_connector, get_exchange
from core.symbol import normalize_symbol
from core.mcp.market_data import MarketDataMCP
from core.mcp.portfolio import PortfolioMCP
from core.mcp.trading import TradingMCP
from core.mcp.risk import RiskManagementMCP
from core.models.enums import OrderSide
from core.models.risk import RiskLimits


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="리스크 관리")
    parser.add_argument("action", choices=["status", "check", "emergency", "limits"])
    parser.add_argument("params", nargs="*", default=[])
    parser.add_argument("--exchange", "-e", default=None, choices=["binance", "upbit"])
    parser.add_argument("--set", default=None)
    return parser


async def main():
    args = build_parser().parse_args()
    config = TradingConfig()
    exchange = get_exchange(args.exchange)

    connector = await create_connector(exchange, config)
    try:
        market_mcp = MarketDataMCP({exchange: connector})
        portfolio_mcp = PortfolioMCP({exchange: connector}, market_mcp)
        trading_mcp = TradingMCP({exchange: connector})
        risk_mcp = RiskManagementMCP({exchange: connector}, trading_mcp, portfolio_mcp)
        result = {}

        if args.action == "status":
            exposure = await risk_mcp.get_exposure(exchange)
            safety = await risk_mcp.get_safety_status(exchange)
            result["exposure"] = {
                "exchange": exposure.exchange.value, "total_value": exposure.total_value,
                "positions_count": exposure.positions_count, "largest_position_pct": exposure.largest_position_pct,
                "daily_pnl": exposure.daily_pnl, "max_drawdown": exposure.max_drawdown,
                "risk_level": exposure.risk_level,
            }
            result["safety"] = safety
        elif args.action == "check":
            if len(args.params) < 4:
                print(json.dumps({"error": "사용법: check SYMBOL SIDE QTY PRICE"}, ensure_ascii=False)); return
            symbol = normalize_symbol(args.params[0], exchange)
            check = await risk_mcp.check_risk(
                exchange, symbol, OrderSide(args.params[1].lower()),
                float(args.params[2]), float(args.params[3]),
            )
            result["risk_check"] = {
                "approved": check.approved, "warnings": check.warnings,
                "max_allowed_quantity": check.max_allowed_quantity, "risk_score": check.risk_score,
            }
        elif args.action == "emergency":
            result["emergency"] = await risk_mcp.emergency_stop(exchange)
        elif args.action == "limits":
            if args.set:
                updated = risk_mcp.set_risk_limits(RiskLimits(**json.loads(args.set)))
                result["limits_updated"] = updated.model_dump()
            else:
                result["current_limits"] = config.risk_limits.model_dump()

        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        await connector.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
