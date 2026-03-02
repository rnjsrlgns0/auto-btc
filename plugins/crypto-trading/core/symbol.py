"""심볼 정규화 유틸리티."""

import os

from core.models.enums import Exchange


def get_portfolio_symbols() -> set[str]:
    """PORTFOLIO 환경변수에서 보유 종목 목록을 반환한다 (대문자)."""
    raw = os.getenv("PORTFOLIO", "")
    if not raw.strip():
        return set()
    return {s.strip().upper() for s in raw.split(",") if s.strip()}


def extract_base_asset(symbol: str) -> str:
    """심볼에서 base asset을 추출한다. 예: BTCUSDT->BTC, BTC/KRW->BTC, KRW-BTC->BTC."""
    symbol = symbol.upper()
    if "/" in symbol:
        return symbol.split("/")[0]
    if symbol.startswith("KRW-"):
        return symbol[4:]
    for quote in ("USDT", "BUSD", "USDC", "KRW"):
        if symbol.endswith(quote):
            return symbol[: -len(quote)]
    return symbol


def normalize_symbol(symbol: str, exchange: Exchange) -> str:
    """심볼 정규화: BTC -> BTCUSDT (Binance) 또는 BTC/KRW (Upbit)."""
    symbol = symbol.upper()
    if exchange == Exchange.BINANCE:
        if not symbol.endswith("USDT") and "/" not in symbol:
            return f"{symbol}USDT"
        return symbol.replace("/", "")
    else:
        if "/" not in symbol:
            return f"{symbol}/KRW"
        return symbol


def normalize_symbol_ws(symbol: str, exchange: Exchange) -> str:
    """WebSocket용 심볼 정규화 (Binance는 소문자)."""
    symbol = symbol.upper()
    if exchange == Exchange.BINANCE:
        if not symbol.endswith("USDT") and "/" not in symbol:
            return f"{symbol}usdt".lower()
        return symbol.replace("/", "").lower()
    else:
        if "/" not in symbol:
            return f"KRW-{symbol}"
        return symbol
