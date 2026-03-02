"""crypto-portfolio 스킬 실행 스크립트.

Usage:
    python run.py [binance|upbit] [--history SYMBOL] [--quote USDT|KRW]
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="포트폴리오 조회")
    parser.add_argument("exchange", nargs="?", default=None, choices=["binance", "upbit"])
    parser.add_argument("--history", "-H", default=None, help="거래 이력 조회 심볼")
    parser.add_argument("--quote", "-q", default=None, help="기준 통화 (USDT, KRW)")
    return parser


def format_portfolio_summary(summary) -> dict:
    return {
        "exchange": summary.exchange.value,
        "quote_currency": summary.quote_currency,
        "total_value": summary.total_value,
        "total_cost": summary.total_cost,
        "total_pnl": summary.total_pnl,
        "pnl_rate": round(summary.pnl_rate * 100, 2) if summary.pnl_rate else None,
        "assets": [
            {
                "asset": a.asset,
                "quantity": a.quantity,
                "current_price": a.current_price,
                "current_value": a.current_value,
                "pnl": a.pnl,
                "pnl_rate": round(a.pnl_rate * 100, 2) if a.pnl_rate else None,
                "weight_pct": round(a.weight_pct, 2),
            }
            for a in summary.assets
        ],
        "timestamp": summary.timestamp.isoformat(),
    }


def format_trade_record(record) -> dict:
    return {
        "timestamp": record.timestamp.isoformat(),
        "symbol": record.symbol,
        "side": record.side.value,
        "price": record.price,
        "quantity": record.quantity,
        "quote_amount": record.quote_amount,
        "commission": record.commission,
        "commission_asset": record.commission_asset,
    }


async def main():
    args = build_parser().parse_args()
    config = TradingConfig()
    exchange = get_exchange(args.exchange)

    connector = await create_connector(exchange, config)
    try:
        market_mcp = MarketDataMCP({exchange: connector})
        portfolio_mcp = PortfolioMCP({exchange: connector}, market_mcp)
        result = {}

        if args.history:
            symbol = normalize_symbol(args.history, exchange)
            records = await portfolio_mcp.get_trade_history(exchange, symbol)
            result["trade_history"] = [format_trade_record(r) for r in records]
        else:
            summary = await portfolio_mcp.get_portfolio_summary(exchange, quote_currency=args.quote)
            result["portfolio"] = format_portfolio_summary(summary)

        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        await connector.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
