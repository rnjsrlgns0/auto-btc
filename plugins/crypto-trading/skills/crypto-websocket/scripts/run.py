"""crypto-websocket 스킬 실행 스크립트.

Usage:
    python run.py subscribe SYMBOL CHANNEL [--exchange binance|upbit] [--duration 30]
    python run.py unsubscribe SUBSCRIPTION_ID
    python run.py status
"""

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from core.bootstrap import bootstrap
bootstrap()

from core.connector import get_exchange
from core.symbol import normalize_symbol_ws
from core.connectors.websocket_manager import WebSocketManager
from core.models.enums import Exchange


def get_ws_url(exchange: Exchange) -> str:
    if exchange == Exchange.BINANCE:
        testnet = os.getenv("BINANCE_TESTNET", "true").lower() == "true"
        return "wss://testnet.binance.vision/ws" if testnet else "wss://stream.binance.com:9443/ws"
    return "wss://api.upbit.com/websocket/v1"


def get_binance_channel(symbol: str, channel: str) -> str:
    stream_map = {
        "ticker": f"{symbol}@ticker",
        "trade": f"{symbol}@trade",
        "orderbook": f"{symbol}@depth20@100ms",
        "candle": f"{symbol}@kline_1m",
    }
    return stream_map.get(channel, f"{symbol}@{channel}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WebSocket 실시간 데이터")
    parser.add_argument("action", choices=["subscribe", "unsubscribe", "status"])
    parser.add_argument("params", nargs="*", default=[])
    parser.add_argument("--exchange", "-e", default=None, choices=["binance", "upbit"])
    parser.add_argument("--duration", "-d", type=int, default=30)
    return parser


async def main():
    args = build_parser().parse_args()
    exchange = get_exchange(args.exchange)
    result = {}

    if args.action == "subscribe":
        if len(args.params) < 2:
            print(json.dumps({"error": "사용법: subscribe SYMBOL CHANNEL"}, ensure_ascii=False)); return

        symbol = normalize_symbol_ws(args.params[0], exchange)
        channel = args.params[1].lower()
        messages = []

        ws = WebSocketManager(url=get_ws_url(exchange), on_message=lambda d: messages.append(d))
        await ws.connect()
        try:
            stream = get_binance_channel(symbol, channel) if exchange == Exchange.BINANCE else channel
            sub_id = await ws.subscribe([stream], symbol)
            result.update({
                "subscription_id": sub_id, "symbol": args.params[0].upper(),
                "channel": channel, "exchange": exchange.value,
                "status": "subscribed", "duration": args.duration,
            })
            await asyncio.sleep(args.duration)
            result["messages_received"] = len(messages)
            if messages:
                last = messages[-1]
                result["last_message"] = last if isinstance(last, dict) else str(last)
            await ws.unsubscribe(sub_id)
        finally:
            await ws.disconnect()

    elif args.action == "unsubscribe":
        if not args.params:
            print(json.dumps({"error": "구독 ID를 지정하세요."}, ensure_ascii=False)); return
        result = {"unsubscribed": args.params[0], "status": "unsubscribed"}

    elif args.action == "status":
        result = {"status": "WebSocket 상태 조회는 활성 연결에서만 가능합니다.", "hint": "subscribe로 새 연결을 생성하세요."}

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
