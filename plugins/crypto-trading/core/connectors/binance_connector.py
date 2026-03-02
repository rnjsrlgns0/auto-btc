"""Binance Spot API 커넥터."""

import hashlib
import hmac
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

import aiohttp
import structlog

from core.exceptions import (
    AuthenticationError,
    ConnectionError,
    ExchangeError,
    OrderError,
    RateLimitError,
)
from core.connectors.base import ExchangeConnector
from core.connectors.websocket_manager import (
    Subscription,
    WebSocketManager,
    generate_subscription_id,
)
from core.models.enums import Exchange, OrderSide, OrderStatus, OrderType
from core.models.market import (
    Candle,
    ExchangeInfo,
    OrderBook,
    OrderBookEntry,
    Ticker,
    Trade,
)
from core.models.portfolio import Balance
from core.models.trading import Order, OrderRequest

logger = structlog.get_logger("binance_connector")

# Binance 주문 상태 -> 내부 상태 매핑
_STATUS_MAP: dict[str, OrderStatus] = {
    "NEW": OrderStatus.OPEN,
    "PARTIALLY_FILLED": OrderStatus.PARTIALLY_FILLED,
    "FILLED": OrderStatus.FILLED,
    "CANCELED": OrderStatus.CANCELLED,
    "REJECTED": OrderStatus.REJECTED,
    "EXPIRED": OrderStatus.CANCELLED,
    "PENDING_CANCEL": OrderStatus.OPEN,
}

# 내부 OrderType -> Binance API 문자열
_ORDER_TYPE_MAP: dict[OrderType, str] = {
    OrderType.MARKET: "MARKET",
    OrderType.LIMIT: "LIMIT",
    OrderType.STOP_LOSS: "STOP_LOSS",
    OrderType.STOP_LOSS_LIMIT: "STOP_LOSS_LIMIT",
    OrderType.TAKE_PROFIT: "TAKE_PROFIT",
    OrderType.TAKE_PROFIT_LIMIT: "TAKE_PROFIT_LIMIT",
}


class BinanceConnector(ExchangeConnector):
    """Binance Spot REST + WebSocket API 커넥터."""

    SPOT_URL = "https://api.binance.com"
    TESTNET_URL = "https://testnet.binance.vision"
    WS_URL = "wss://stream.binance.com:9443/ws"
    WS_TESTNET_URL = "wss://testnet.binance.vision/ws"

    def __init__(self, api_key: str, secret_key: str, testnet: bool = True) -> None:
        super().__init__(
            exchange=Exchange.BINANCE,
            api_key=api_key,
            secret_key=secret_key,
            testnet=testnet,
        )
        self.base_url = self.TESTNET_URL if testnet else self.SPOT_URL
        self._ws_url = self.WS_TESTNET_URL if testnet else self.WS_URL
        self._session: aiohttp.ClientSession | None = None
        self._ws_manager: WebSocketManager | None = None

    # ── 연결 관리 ──────────────────────────────────────────────

    async def connect(self) -> None:
        """aiohttp 세션을 생성하고 ping으로 연결을 확인한다."""
        if self._session and not self._session.closed:
            return
        self._session = aiohttp.ClientSession(
            headers={"X-MBX-APIKEY": self.api_key},
        )
        try:
            await self.request("GET", "/api/v3/ping")
            self._connected = True
            await logger.ainfo("binance_connected", testnet=self.testnet)
        except Exception:
            await self.disconnect()
            raise ConnectionError("Binance API 연결 실패")

    async def disconnect(self) -> None:
        """세션과 WebSocket을 종료한다."""
        if self._ws_manager:
            await self._ws_manager.disconnect()
            self._ws_manager = None
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None
        self._connected = False
        await logger.ainfo("binance_disconnected")

    # ── HTTP 요청 ──────────────────────────────────────────────

    async def request(self, method: str, endpoint: str, **kwargs: Any) -> Any:
        """범용 REST API 요청. signed=True이면 서명을 추가한다."""
        if not self._session:
            raise ConnectionError("세션이 초기화되지 않았습니다. connect()를 먼저 호출하세요.")

        await self.rate_limiter.acquire()

        signed = kwargs.pop("signed", False)
        params: dict[str, Any] = kwargs.pop("params", {})

        if signed:
            params["timestamp"] = int(time.time() * 1000)
            params["signature"] = self._create_signature(params)

        url = f"{self.base_url}{endpoint}"

        try:
            async with self._session.request(
                method,
                url,
                params=params if method == "GET" else None,
                data=params if method != "GET" else None,
            ) as resp:
                # Rate limit 모니터링
                used_weight = resp.headers.get("X-MBX-USED-WEIGHT-1M")
                if used_weight and int(used_weight) > 1000:
                    await logger.awarning("rate_limit_high", used_weight=used_weight)

                data = await resp.json()
                self._handle_http_error(resp.status, data)
                return data
        except aiohttp.ClientError as e:
            raise ConnectionError(f"Binance API 요청 실패: {e}")

    def _create_signature(self, params: dict[str, Any]) -> str:
        """HMAC-SHA256 서명을 생성한다."""
        query_string = urlencode(params)
        return hmac.new(
            self.secret_key.encode(),
            query_string.encode(),
            hashlib.sha256,
        ).hexdigest()

    async def _signed_request(
        self, method: str, endpoint: str, params: dict[str, Any] | None = None
    ) -> Any:
        """서명이 필요한 요청을 보낸다."""
        return await self.request(method, endpoint, params=params or {}, signed=True)

    @staticmethod
    def _handle_http_error(status: int, data: Any) -> None:
        """HTTP 상태 코드 및 Binance 에러 코드를 처리한다."""
        if status == 200:
            return

        msg = data.get("msg", "Unknown error") if isinstance(data, dict) else str(data)
        code = data.get("code", 0) if isinstance(data, dict) else 0

        if status in (401, 403):
            raise AuthenticationError(f"인증 실패: {msg}")
        if status == 429:
            raise RateLimitError(f"요청 제한 초과: {msg}")
        if status == 400:
            # 주문 관련 에러 코드: -2010(잔고부족), -2013(주문없음), -1013(수량오류)
            if code in (-2010, -2013, -1013, -1021):
                raise OrderError(f"주문 오류 [{code}]: {msg}")
            raise ExchangeError(f"Binance 오류 [{code}]: {msg}")

        raise ExchangeError(f"HTTP {status}: {msg}")

    # ── 심볼 변환 ──────────────────────────────────────────────

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        """'BTC/USDT' -> 'BTCUSDT'"""
        return symbol.replace("/", "")

    # ── 마켓 데이터 ────────────────────────────────────────────

    async def get_ticker(self, symbol: str) -> Ticker:
        """24시간 티커 정보를 조회한다."""
        data = await self.request(
            "GET", "/api/v3/ticker/24hr", params={"symbol": self._normalize_symbol(symbol)}
        )
        return self._parse_ticker(data, symbol)

    async def get_candles(
        self, symbol: str, interval: str = "1h", limit: int = 200
    ) -> list[Candle]:
        """캔들(Kline) 데이터를 조회한다."""
        data = await self.request(
            "GET",
            "/api/v3/klines",
            params={
                "symbol": self._normalize_symbol(symbol),
                "interval": interval,
                "limit": limit,
            },
        )
        return [self._parse_candle(c) for c in data]

    async def get_orderbook(self, symbol: str, limit: int = 20) -> OrderBook:
        """호가창을 조회한다."""
        data = await self.request(
            "GET",
            "/api/v3/depth",
            params={"symbol": self._normalize_symbol(symbol), "limit": limit},
        )
        return OrderBook(
            exchange=Exchange.BINANCE,
            symbol=symbol,
            bids=[OrderBookEntry(price=float(b[0]), quantity=float(b[1])) for b in data["bids"]],
            asks=[OrderBookEntry(price=float(a[0]), quantity=float(a[1])) for a in data["asks"]],
            timestamp=datetime.now(timezone.utc),
        )

    async def get_trades(self, symbol: str, limit: int = 100) -> list[Trade]:
        """최근 체결 내역을 조회한다."""
        data = await self.request(
            "GET",
            "/api/v3/trades",
            params={"symbol": self._normalize_symbol(symbol), "limit": limit},
        )
        return [self._parse_trade(t) for t in data]

    async def get_exchange_info(self, symbol: str | None = None) -> ExchangeInfo:
        """거래소 심볼 정보를 조회한다."""
        params: dict[str, str] = {}
        if symbol:
            params["symbol"] = self._normalize_symbol(symbol)
        data = await self.request("GET", "/api/v3/exchangeInfo", params=params)

        sym_info = data["symbols"][0] if symbol else data["symbols"][0]
        filters = {f["filterType"]: f for f in sym_info["filters"]}

        lot_size = filters.get("LOT_SIZE", {})
        price_filter = filters.get("PRICE_FILTER", {})
        notional = filters.get("NOTIONAL", filters.get("MIN_NOTIONAL", {}))

        return ExchangeInfo(
            symbol=symbol or sym_info["symbol"],
            base_asset=sym_info["baseAsset"],
            quote_asset=sym_info["quoteAsset"],
            min_qty=float(lot_size.get("minQty", 0)) or None,
            max_qty=float(lot_size.get("maxQty", 0)) or None,
            step_size=float(lot_size.get("stepSize", 0)) or None,
            tick_size=float(price_filter.get("tickSize", 0)) or None,
            min_notional=float(notional.get("minNotional", 0)) or None,
        )

    # ── 계좌 / 주문 ───────────────────────────────────────────

    async def get_balances(self, hide_zero: bool = True) -> list[Balance]:
        """보유 자산을 조회한다 (SIGNED)."""
        data = await self._signed_request("GET", "/api/v3/account")
        balances = [self._parse_balance(b) for b in data["balances"]]
        if hide_zero:
            balances = [b for b in balances if b.total > 0]
        return balances

    async def place_order(self, request: OrderRequest) -> Order:
        """주문을 생성한다 (SIGNED)."""
        params: dict[str, Any] = {
            "symbol": self._normalize_symbol(request.symbol),
            "side": request.side.value.upper(),
            "type": _ORDER_TYPE_MAP[request.order_type],
        }

        if request.order_type == OrderType.MARKET:
            if request.quote_amount is not None:
                params["quoteOrderQty"] = str(request.quote_amount)
            elif request.quantity is not None:
                params["quantity"] = str(request.quantity)
        elif request.order_type == OrderType.LIMIT:
            params["timeInForce"] = "GTC"
            params["quantity"] = str(request.quantity)
            params["price"] = str(request.price)
        else:
            # STOP_LOSS, TAKE_PROFIT 등
            if request.quantity is not None:
                params["quantity"] = str(request.quantity)
            if request.price is not None:
                params["price"] = str(request.price)
            if request.stop_price is not None:
                params["stopPrice"] = str(request.stop_price)
            if request.order_type in (OrderType.STOP_LOSS_LIMIT, OrderType.TAKE_PROFIT_LIMIT):
                params["timeInForce"] = "GTC"

        data = await self._signed_request("POST", "/api/v3/order", params)
        return self._parse_order(data, request.symbol)

    async def cancel_order(self, symbol: str, order_id: str) -> Order:
        """주문을 취소한다 (SIGNED)."""
        data = await self._signed_request(
            "DELETE",
            "/api/v3/order",
            {"symbol": self._normalize_symbol(symbol), "orderId": int(order_id)},
        )
        return self._parse_order(data, symbol)

    async def get_order(self, symbol: str, order_id: str) -> Order:
        """주문 상태를 조회한다 (SIGNED)."""
        data = await self._signed_request(
            "GET",
            "/api/v3/order",
            {"symbol": self._normalize_symbol(symbol), "orderId": int(order_id)},
        )
        return self._parse_order(data, symbol)

    async def get_open_orders(self, symbol: str | None = None) -> list[Order]:
        """미체결 주문 목록을 조회한다 (SIGNED)."""
        params: dict[str, Any] = {}
        if symbol:
            params["symbol"] = self._normalize_symbol(symbol)
        data = await self._signed_request("GET", "/api/v3/openOrders", params)
        return [self._parse_order(o, symbol) for o in data]

    # ── WebSocket ──────────────────────────────────────────────

    async def _ensure_ws(self) -> WebSocketManager:
        """WebSocket 매니저가 연결되어 있는지 확인하고, 없으면 생성한다."""
        if self._ws_manager and self._ws_manager.is_connected:
            return self._ws_manager

        self._ws_manager = WebSocketManager(
            url=self._ws_url,
            on_connect=self._on_ws_reconnect,
            ping_interval=30.0,
        )
        await self._ws_manager.connect()
        return self._ws_manager

    async def _on_ws_reconnect(self) -> None:
        """재연결 시 기존 구독을 복원한다."""
        if not self._ws_manager:
            return
        for sub in self._ws_manager.subscriptions.values():
            streams = self._build_streams(sub.channels, sub.symbol)
            await self._ws_manager.send_json({
                "method": "SUBSCRIBE",
                "params": streams,
                "id": hash(sub.subscription_id) % (2**31),
            })
        await logger.ainfo("binance_ws_resubscribed", count=len(self._ws_manager.subscriptions))

    @staticmethod
    def _build_streams(channels: list[str], symbol: str) -> list[str]:
        """채널과 심볼로 Binance 스트림 이름을 생성한다.

        채널 매핑:
        - "ticker" -> "{symbol}@ticker"
        - "trade" -> "{symbol}@trade"
        - "kline_1m" -> "{symbol}@kline_1m"
        - "depth" or "depth5" -> "{symbol}@depth5"
        - "depth@100ms" -> "{symbol}@depth@100ms"
        """
        sym = symbol.replace("/", "").lower()
        streams = []
        for ch in channels:
            if "@" in ch:
                streams.append(f"{sym}@{ch}" if not ch.startswith(sym) else ch)
            else:
                streams.append(f"{sym}@{ch}")
        return streams

    async def subscribe(self, channels: list[str], symbol: str) -> str:
        """WebSocket 채널을 구독한다.

        Args:
            channels: 구독할 채널 목록 (예: ["ticker", "trade", "kline_1m"])
            symbol: 심볼 (예: "BTC/USDT")

        Returns:
            subscription_id
        """
        ws = await self._ensure_ws()
        sub_id = generate_subscription_id()

        streams = self._build_streams(channels, symbol)
        await ws.send_json({
            "method": "SUBSCRIBE",
            "params": streams,
            "id": hash(sub_id) % (2**31),
        })

        sub = Subscription(
            subscription_id=sub_id,
            channels=channels,
            symbol=symbol,
        )
        ws.add_subscription(sub)

        await logger.ainfo("binance_ws_subscribed", sub_id=sub_id, streams=streams)
        return sub_id

    async def unsubscribe(self, subscription_id: str) -> None:
        """WebSocket 구독을 해제한다."""
        if not self._ws_manager:
            return

        sub = self._ws_manager.remove_subscription(subscription_id)
        if not sub:
            await logger.awarning("binance_ws_sub_not_found", sub_id=subscription_id)
            return

        streams = self._build_streams(sub.channels, sub.symbol)
        await self._ws_manager.send_json({
            "method": "UNSUBSCRIBE",
            "params": streams,
            "id": hash(subscription_id) % (2**31),
        })
        await logger.ainfo("binance_ws_unsubscribed", sub_id=subscription_id)

        if not self._ws_manager.subscriptions:
            await self._ws_manager.disconnect()
            self._ws_manager = None

    # ── 파싱 유틸리티 ──────────────────────────────────────────

    def _parse_ticker(self, data: dict[str, Any], symbol: str) -> Ticker:
        return Ticker(
            exchange=Exchange.BINANCE,
            symbol=symbol,
            price=float(data["lastPrice"]),
            bid=float(data["bidPrice"]),
            ask=float(data["askPrice"]),
            volume_24h=float(data["volume"]),
            change_rate_24h=float(data["priceChangePercent"]) / 100,
            timestamp=datetime.fromtimestamp(data["closeTime"] / 1000, tz=timezone.utc),
        )

    @staticmethod
    def _parse_candle(data: list[Any]) -> Candle:
        return Candle(
            timestamp=datetime.fromtimestamp(data[0] / 1000, tz=timezone.utc),
            open=float(data[1]),
            high=float(data[2]),
            low=float(data[3]),
            close=float(data[4]),
            volume=float(data[5]),
        )

    @staticmethod
    def _parse_trade(data: dict[str, Any]) -> Trade:
        return Trade(
            price=float(data["price"]),
            quantity=float(data["qty"]),
            side=OrderSide.SELL if data["isBuyerMaker"] else OrderSide.BUY,
            timestamp=datetime.fromtimestamp(data["time"] / 1000, tz=timezone.utc),
        )

    def _parse_order(self, data: dict[str, Any], symbol: str | None = None) -> Order:
        binance_type = data.get("type", "MARKET")
        order_type_map: dict[str, OrderType] = {
            "MARKET": OrderType.MARKET,
            "LIMIT": OrderType.LIMIT,
            "STOP_LOSS": OrderType.STOP_LOSS,
            "STOP_LOSS_LIMIT": OrderType.STOP_LOSS_LIMIT,
            "TAKE_PROFIT": OrderType.TAKE_PROFIT,
            "TAKE_PROFIT_LIMIT": OrderType.TAKE_PROFIT_LIMIT,
        }

        return Order(
            order_id=str(data["orderId"]),
            exchange=Exchange.BINANCE,
            symbol=symbol or data["symbol"],
            side=OrderSide.BUY if data["side"] == "BUY" else OrderSide.SELL,
            order_type=order_type_map.get(binance_type, OrderType.MARKET),
            status=_STATUS_MAP.get(data["status"], OrderStatus.OPEN),
            price=float(data["price"]) if float(data.get("price", 0)) > 0 else None,
            quantity=float(data["origQty"]),
            executed_quantity=float(data.get("executedQty", 0)),
            quote_amount=float(data.get("cummulativeQuoteQty", 0)) or None,
            created_at=datetime.fromtimestamp(
                data["time"] / 1000 if "time" in data else data.get("transactTime", 0) / 1000,
                tz=timezone.utc,
            ),
            updated_at=datetime.fromtimestamp(data["updateTime"] / 1000, tz=timezone.utc)
            if data.get("updateTime")
            else None,
        )

    @staticmethod
    def _parse_balance(data: dict[str, Any]) -> Balance:
        free = float(data["free"])
        locked = float(data["locked"])
        return Balance(
            asset=data["asset"],
            free=free,
            locked=locked,
            total=free + locked,
        )
