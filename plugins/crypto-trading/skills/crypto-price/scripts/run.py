"""crypto-price 스킬 실행 스크립트.

Usage:
    python run.py BTC [ETH SOL ...] [--exchange binance|upbit] [--candles 1h] [--orderbook]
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="암호화폐 시세 조회")
    parser.add_argument("symbols", nargs="+", help="조회할 심볼 (예: BTC ETH)")
    parser.add_argument("--exchange", "-e", default=None, choices=["binance", "upbit"])
    parser.add_argument("--candles", "-c", default=None, help="캔들 인터벌 (예: 1h, 4h, 1d)")
    parser.add_argument("--orderbook", "-o", action="store_true", help="호가창 조회")
    parser.add_argument("--limit", "-l", type=int, default=20, help="캔들/호가 개수")
    return parser


def format_ticker(ticker) -> dict:
    return {
        "exchange": ticker.exchange.value,
        "symbol": ticker.symbol,
        "price": ticker.price,
        "bid": ticker.bid,
        "ask": ticker.ask,
        "volume_24h": ticker.volume_24h,
        "change_rate_24h": round(ticker.change_rate_24h * 100, 2),
    }


def format_candle(candle) -> dict:
    return {
        "timestamp": candle.timestamp.isoformat(),
        "open": candle.open,
        "high": candle.high,
        "low": candle.low,
        "close": candle.close,
        "volume": candle.volume,
    }


def format_orderbook(orderbook) -> dict:
    return {
        "exchange": orderbook.exchange.value,
        "symbol": orderbook.symbol,
        "bids": [{"price": e.price, "quantity": e.quantity} for e in orderbook.bids[:10]],
        "asks": [{"price": e.price, "quantity": e.quantity} for e in orderbook.asks[:10]],
    }


async def main():
    args = build_parser().parse_args()
    config = TradingConfig()
    exchange = get_exchange(args.exchange)

    connector = await create_connector(exchange, config)
    try:
        mcp = MarketDataMCP({exchange: connector})
        results = {}

        for raw_symbol in args.symbols:
            symbol = normalize_symbol(raw_symbol, exchange)
            symbol_results = {}

            if args.candles:
                candles = await mcp.get_candles(exchange, symbol, interval=args.candles, limit=args.limit)
                symbol_results["candles"] = [format_candle(c) for c in candles]
            elif args.orderbook:
                ob = await mcp.get_orderbook(exchange, symbol, limit=args.limit)
                symbol_results["orderbook"] = format_orderbook(ob)
            else:
                ticker = await mcp.get_ticker(exchange, symbol)
                symbol_results["ticker"] = format_ticker(ticker)

            results[raw_symbol.upper()] = symbol_results

        print(json.dumps(results, indent=2, ensure_ascii=False))
    finally:
        await connector.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
