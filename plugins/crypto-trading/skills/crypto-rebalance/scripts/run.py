"""crypto-rebalance 스킬 실행 스크립트.

Usage:
    python run.py scan [--exchange upbit]
    python run.py compare SYM1 SYM2 ... --holding SYM1:BUY_PRICE SYM2:BUY_PRICE [--exchange upbit]
    python run.py suggest --holding SYM1:BUY_PRICE SYM2:BUY_PRICE [--exchange upbit] [--threshold 1.0] [--volume-min 10000000000]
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
from core.models import Exchange


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="리밸런싱 후보 스캔 및 추세 비교")
    sub = parser.add_subparsers(dest="command")

    # scan: 거래량 상위 종목 추출
    scan_p = sub.add_parser("scan", help="거래량 상위 종목 스캔")
    scan_p.add_argument("--exchange", "-e", default="upbit", choices=["binance", "upbit"])
    scan_p.add_argument("--exclude", nargs="*", default=[], help="제외 종목 (예: KRW-BTC KRW-ETH)")
    scan_p.add_argument("--volume-min", type=float, default=10_000_000_000, help="최소 거래대금(KRW)")
    scan_p.add_argument("--top", type=int, default=15, help="상위 N개")

    # compare: 5분봉 30분 추세 비교
    compare_p = sub.add_parser("compare", help="5분봉 30분 추세 비교")
    compare_p.add_argument("symbols", nargs="+", help="비교할 심볼 목록")
    compare_p.add_argument("--exchange", "-e", default="upbit", choices=["binance", "upbit"])

    # suggest: 스캔 + 추세 비교 통합 리밸런싱 제안
    suggest_p = sub.add_parser("suggest", help="리밸런싱 후보 자동 제안")
    suggest_p.add_argument("--holding", nargs="+", required=True,
                           help="보유 종목 및 매수가 (예: KRW-SUI:1327 KRW-ENSO:1949)")
    suggest_p.add_argument("--exchange", "-e", default="upbit", choices=["binance", "upbit"])
    suggest_p.add_argument("--threshold", type=float, default=1.0, help="교체 기준 추세 차이(%)")
    suggest_p.add_argument("--volume-min", type=float, default=10_000_000_000)
    suggest_p.add_argument("--pump-max", type=float, default=10.0, help="급등 제외 기준(%)")

    return parser


def calc_trend_30m(candles) -> float:
    """5분봉 6개로 30분 추세(%) 계산."""
    if len(candles) < 2:
        return 0.0
    current = candles[0].close
    past = candles[-1].close
    return round((current - past) / past * 100, 2) if past else 0.0


async def get_tickers(c, markets: list[str]) -> list[dict]:
    market_str = ",".join(markets)
    return await c.request("GET", "/ticker", params={"markets": market_str})


async def scan(c, exclude: set, volume_min: float, top: int) -> list[dict]:
    data = await c.request("GET", "/market/all", params={"isDetails": "true"})
    krw_markets = [
        m["market"] for m in data
        if m["market"].startswith("KRW-")
        and m.get("market_warning", "NONE") == "NONE"
        and m["market"] not in exclude
    ]
    tickers = await get_tickers(c, krw_markets)
    tickers.sort(key=lambda t: t.get("acc_trade_price_24h", 0), reverse=True)
    results = []
    for t in tickers:
        if t.get("acc_trade_price_24h", 0) < volume_min:
            break
        results.append({
            "market": t["market"],
            "price": t.get("trade_price"),
            "change_pct": round(t.get("signed_change_rate", 0) * 100, 2),
            "volume_krw": round(t.get("acc_trade_price_24h", 0)),
        })
        if len(results) >= top:
            break
    return results


async def trend_30m(c, symbols: list[str]) -> dict[str, float]:
    result = {}
    for sym in symbols:
        candles = await c.get_candles(sym, interval="5m", limit=6)
        result[sym] = calc_trend_30m(candles)
    return result


async def run_scan(args):
    config = TradingConfig()
    exchange = get_exchange(args.exchange)
    c = await create_connector(exchange, config)
    try:
        exclude = set(args.exclude) | {"KRW-USDT"}
        results = await scan(c, exclude, args.volume_min, args.top)
        print(json.dumps(results, indent=2, ensure_ascii=False))
    finally:
        await c.disconnect()


async def run_compare(args):
    config = TradingConfig()
    exchange = get_exchange(args.exchange)
    c = await create_connector(exchange, config)
    try:
        trends = await trend_30m(c, args.symbols)
        output = [{"symbol": sym, "trend_30m": trend} for sym, trend in
                  sorted(trends.items(), key=lambda x: x[1], reverse=True)]
        print(json.dumps(output, indent=2, ensure_ascii=False))
    finally:
        await c.disconnect()


async def run_suggest(args):
    config = TradingConfig()
    exchange = get_exchange(args.exchange)
    c = await create_connector(exchange, config)
    try:
        # 보유 종목 파싱
        holdings = {}
        for h in args.holding:
            sym, price = h.split(":")
            holdings[sym] = float(price)

        # 현재가 조회로 수익률 계산
        tickers = await get_tickers(c, list(holdings.keys()))
        holding_pnl = {}
        for t in tickers:
            sym = t["market"]
            buy = holdings[sym]
            cur = t.get("trade_price", buy)
            holding_pnl[sym] = round((cur - buy) / buy * 100, 2)

        # 교체 가능 종목 (수익률 >= 0%)
        tradable = [sym for sym, pnl in holding_pnl.items() if pnl >= 0]

        # 전종목 스캔
        exclude = set(holdings.keys()) | {"KRW-USDT"}
        candidates = await scan(c, exclude, args.volume_min, 12)
        # 급등 제외
        candidates = [c_ for c_ in candidates if abs(c_["change_pct"]) < args.pump_max]

        # 모든 종목 30분 추세
        all_syms = list(holdings.keys()) + [c_["market"] for c_ in candidates]
        trends = await trend_30m(c, all_syms)

        # 교체 제안 탐색
        suggestions = []
        for holding_sym in tradable:
            h_trend = trends.get(holding_sym, 0)
            for cand in candidates:
                c_sym = cand["market"]
                c_trend = trends.get(c_sym, 0)
                diff = c_trend - h_trend
                if diff >= args.threshold:
                    suggestions.append({
                        "sell": holding_sym,
                        "sell_pnl": holding_pnl[holding_sym],
                        "sell_trend_30m": h_trend,
                        "buy": c_sym,
                        "buy_trend_30m": c_trend,
                        "buy_volume_krw": cand["volume_krw"],
                        "trend_diff": round(diff, 2),
                    })

        suggestions.sort(key=lambda x: x["trend_diff"], reverse=True)

        # 보유 종목 현황
        holding_summary = [
            {"symbol": sym, "pnl": holding_pnl[sym], "trend_30m": trends.get(sym, 0),
             "tradable": sym in tradable}
            for sym in holdings
        ]

        print(json.dumps({
            "holdings": holding_summary,
            "suggestions": suggestions[:5],
            "threshold": args.threshold,
        }, indent=2, ensure_ascii=False))
    finally:
        await c.disconnect()


async def main():
    args = build_parser().parse_args()
    if args.command == "scan":
        await run_scan(args)
    elif args.command == "compare":
        await run_compare(args)
    elif args.command == "suggest":
        await run_suggest(args)
    else:
        build_parser().print_help()


if __name__ == "__main__":
    asyncio.run(main())
