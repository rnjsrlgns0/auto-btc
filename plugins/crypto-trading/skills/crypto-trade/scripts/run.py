"""crypto-trade 스킬 실행 스크립트.

Usage:
    python run.py buy|sell BTC 0.01 [--price 50000] [--exchange binance|upbit]
    python run.py cancel BTCUSDT ORDER_ID [--exchange binance|upbit]
    python run.py open [--exchange binance|upbit]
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
from core.mcp.trading import TradingMCP
from core.models.enums import OrderSide, OrderType


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="암호화폐 주문 실행")
    parser.add_argument("action", choices=["buy", "sell", "cancel", "open"])
    parser.add_argument("symbol", nargs="?", default=None, help="심볼 (예: BTC, BTCUSDT)")
    parser.add_argument("qty_or_id", nargs="?", default=None, help="수량 또는 주문 ID")
    parser.add_argument("--price", "-p", type=float, default=None, help="지정가")
    parser.add_argument("--amount", "-a", type=float, default=None, help="시장가 매수 총액 (KRW/USDT)")
    parser.add_argument("--exchange", "-e", default=None, choices=["binance", "upbit"])
    return parser


def format_order(order) -> dict:
    return {
        "order_id": order.order_id,
        "exchange": order.exchange.value,
        "symbol": order.symbol,
        "side": order.side.value,
        "type": order.order_type.value,
        "status": order.status.value,
        "price": order.price,
        "quantity": order.quantity,
        "executed_quantity": order.executed_quantity,
        "created_at": order.created_at.isoformat(),
    }


async def main():
    args = build_parser().parse_args()
    config = TradingConfig()
    exchange = get_exchange(args.exchange)

    connector = await create_connector(exchange, config)
    try:
        trading_mcp = TradingMCP({exchange: connector})
        result = {}

        if args.action in ("buy", "sell"):
            if not args.symbol or (not args.qty_or_id and not args.amount):
                print(json.dumps({"error": "심볼과 수량을 지정하세요."}, ensure_ascii=False))
                return
            symbol = normalize_symbol(args.symbol, exchange)
            side = OrderSide.BUY if args.action == "buy" else OrderSide.SELL
            order_type = OrderType.LIMIT if args.price else OrderType.MARKET
            quantity = float(args.qty_or_id) if args.qty_or_id else None
            order = await trading_mcp.place_order(
                exchange=exchange, symbol=symbol, side=side,
                order_type=order_type, quantity=quantity, price=args.price,
                quote_amount=args.amount,
            )
            result["order"] = format_order(order)

        elif args.action == "cancel":
            if not args.symbol or not args.qty_or_id:
                print(json.dumps({"error": "심볼과 주문 ID를 지정하세요."}, ensure_ascii=False))
                return
            symbol = normalize_symbol(args.symbol, exchange)
            order = await trading_mcp.cancel_order(exchange, symbol, args.qty_or_id)
            result["cancelled"] = format_order(order)

        elif args.action == "open":
            symbol = normalize_symbol(args.symbol, exchange) if args.symbol else None
            orders = await trading_mcp.get_open_orders(exchange, symbol)
            result["open_orders"] = [format_order(o) for o in orders]

        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        await connector.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
