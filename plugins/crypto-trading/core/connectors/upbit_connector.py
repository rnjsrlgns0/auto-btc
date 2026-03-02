"""Upbit REST + WebSocket API 커넥터."""

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote, urlencode

import aiohttp
import jwt
import structlog

from core.exceptions import (
    AuthenticationError,
    ConnectionError,
    ExchangeError,
    OrderError,
    RateLimitError,
)
from core.connectors.base import ExchangeConnector, TokenBucketRateLimiter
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

logger = structlog.get_logger("upbit_connector")

# Upbit 주문 상태 -> 내부 상태 매핑
_STATUS_MAP: dict[str, OrderStatus] = {
    "wait": OrderStatus.OPEN,
    "watch": OrderStatus.OPEN,
    "done": OrderStatus.FILLED,
    "cancel": OrderStatus.CANCELLED,
}

# interval -> (endpoint_path, unit)
_INTERVAL_MAP: dict[str, tuple[str, int | None]] = {
    "1m": ("minutes/1", 1),
    "3m": ("minutes/3", 3),
    "5m": ("minutes/5", 5),
    "15m": ("minutes/15", 15),
    "30m": ("minutes/30", 30),
    "1h": ("minutes/60", 60),
    "4h": ("minutes/240", 240),
    "1d": ("days", None),
    "1w": ("weeks", None),
    "1M": ("months", None),
}


class UpbitConnector(ExchangeConnector):
    """Upbit REST + WebSocket API 커넥터."""

    BASE_URL = "https://api.upbit.com/v1"
    WS_URL = "wss://api.upbit.com/websocket/v1"

    def __init__(self, api_key: str, secret_key: str, testnet: bool = False) -> None:
        super().__init__(
            exchange=Exchange.UPBIT,
            api_key=api_key,
            secret_key=secret_key,
            testnet=False,  # Upbit에는 testnet이 없음
        )
        self._session: aiohttp.ClientSession | None = None
        self._ws_manager: WebSocketManager | None = None
        # Quotation API: 초당 10회, Exchange API: 초당 8회
        self._quotation_limiter = TokenBucketRateLimiter(rate=10, capacity=10)
        self._exchange_limiter = TokenBucketRateLimiter(rate=8, capacity=8)

    # ── 심볼 변환 ──────────────────────────────────────────────

    @staticmethod
    def _to_upbit_symbol(symbol: str) -> str:
        """내부 심볼을 Upbit 형식으로 변환한다. 'BTC/KRW' -> 'KRW-BTC'"""
        if "/" in symbol:
            base, quote = symbol.split("/")
            return f"{quote}-{base}"
        return symbol

    @staticmethod
    def _from_upbit_symbol(market: str) -> str:
        """Upbit 심볼을 내부 형식으로 변환한다. 'KRW-BTC' -> 'BTC/KRW'"""
        if "-" in market:
            quote, base = market.split("-")
            return f"{base}/{quote}"
        return market

    # ── 연결 관리 ──────────────────────────────────────────────

    async def connect(self) -> None:
        """aiohttp 세션을 생성하고 마켓 목록 조회로 연결을 확인한다."""
        if self._session and not self._session.closed:
            return
        self._session = aiohttp.ClientSession(
            headers={"Content-Type": "application/json"},
        )
        try:
            await self.request("GET", "/market/all")
            self._connected = True
            await logger.ainfo("upbit_connected")
        except Exception:
            await self.disconnect()
            raise ConnectionError("Upbit API 연결 실패")

    async def disconnect(self) -> None:
        """세션과 WebSocket을 종료한다."""
        if self._ws_manager:
            await self._ws_manager.disconnect()
            self._ws_manager = None
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None
        self._connected = False
        await logger.ainfo("upbit_disconnected")

    # ── JWT 인증 ───────────────────────────────────────────────

    def _create_token(self, params: dict[str, Any] | None = None) -> str:
        """JWT 토큰을 생성한다."""
        payload: dict[str, Any] = {
            "access_key": self.api_key,
            "nonce": str(uuid.uuid4()),
        }
        if params:
            query_string = unquote(urlencode(params, doseq=True))
            m = hashlib.sha512()
            m.update(query_string.encode())
            payload["query_hash"] = m.hexdigest()
            payload["query_hash_alg"] = "SHA512"
        return jwt.encode(payload, self.secret_key, algorithm="HS256")

    # ── HTTP 요청 ──────────────────────────────────────────────

    async def request(self, method: str, endpoint: str, **kwargs: Any) -> Any:
        """범용 REST API 요청."""
        if not self._session:
            raise ConnectionError("세션이 초기화되지 않았습니다. connect()를 먼저 호출하세요.")

        signed = kwargs.pop("signed", False)
        params: dict[str, Any] = kwargs.pop("params", {})

        # Rate limiter 선택
        if signed:
            await self._exchange_limiter.acquire()
        else:
            await self._quotation_limiter.acquire()

        headers: dict[str, str] = {}
        if signed:
            token = self._create_token(params if params else None)
            headers["Authorization"] = f"Bearer {token}"

        url = f"{self.BASE_URL}{endpoint}"

        try:
            if method in ("GET", "DELETE"):
                async with self._session.request(
                    method, url, params=params or None, headers=headers
                ) as resp:
                    data = await resp.json()
                    self._handle_http_error(resp.status, data)
                    return data
            else:
                async with self._session.request(
                    method, url, json=params or None, headers=headers
                ) as resp:
                    data = await resp.json()
                    self._handle_http_error(resp.status, data)
                    return data
        except aiohttp.ClientError as e:
            raise ConnectionError(f"Upbit API 요청 실패: {e}")

    async def _signed_request(
        self, method: str, endpoint: str, params: dict[str, Any] | None = None
    ) -> Any:
        """인증이 필요한 요청을 보낸다."""
        return await self.request(method, endpoint, params=params or {}, signed=True)

    @staticmethod
    def _handle_http_error(status: int, data: Any) -> None:
        """HTTP 상태 코드 및 Upbit 에러를 처리한다."""
        if status in (200, 201):
            return

        if isinstance(data, dict) and "error" in data:
            error = data["error"]
            msg = error.get("message", "Unknown error")
            name = error.get("name", "")
        else:
            msg = str(data)
            name = ""

        if status == 401:
            raise AuthenticationError(f"인증 실패: {msg}")
        if status == 429:
            raise RateLimitError(f"요청 제한 초과: {msg}")
        if status == 400:
            if "order" in name.lower() or "insufficient" in msg.lower():
                raise OrderError(f"주문 오류: {msg}")
            raise ExchangeError(f"Upbit 오류: {msg}")

        raise ExchangeError(f"HTTP {status}: {msg}")

    # ── 마켓 데이터 ────────────────────────────────────────────

    async def get_ticker(self, symbol: str) -> Ticker:
        """현재가 정보를 조회한다."""
        market = self._to_upbit_symbol(symbol)
        data = await self.request("GET", "/ticker", params={"markets": market})
        return self._parse_ticker(data[0], symbol)

    async def get_candles(
        self, symbol: str, interval: str = "1h", limit: int = 200
    ) -> list[Candle]:
        """캔들 데이터를 조회한다."""
        market = self._to_upbit_symbol(symbol)
        path, _ = _INTERVAL_MAP.get(interval, ("minutes/60", 60))
        data = await self.request(
            "GET",
            f"/candles/{path}",
            params={"market": market, "count": min(limit, 200)},
        )
        return [self._parse_candle(c) for c in data]

    async def get_orderbook(self, symbol: str, limit: int = 20) -> OrderBook:
        """호가창을 조회한다."""
        market = self._to_upbit_symbol(symbol)
        data = await self.request("GET", "/orderbook", params={"markets": market})
        book = data[0]
        return OrderBook(
            exchange=Exchange.UPBIT,
            symbol=symbol,
            bids=[
                OrderBookEntry(price=u["bid_price"], quantity=u["bid_size"])
                for u in book["orderbook_units"]
            ],
            asks=[
                OrderBookEntry(price=u["ask_price"], quantity=u["ask_size"])
                for u in book["orderbook_units"]
            ],
            timestamp=datetime.fromtimestamp(book["timestamp"] / 1000, tz=timezone.utc),
        )

    async def get_trades(self, symbol: str, limit: int = 100) -> list[Trade]:
        """최근 체결 내역을 조회한다."""
        market = self._to_upbit_symbol(symbol)
        data = await self.request(
            "GET", "/trades/ticks", params={"market": market, "count": limit}
        )
        return [self._parse_trade(t) for t in data]

    async def get_exchange_info(self, symbol: str | None = None) -> ExchangeInfo:
        """거래소 심볼 정보를 조회한다."""
        data = await self.request("GET", "/market/all", params={"isDetails": "true"})
        if symbol:
            market = self._to_upbit_symbol(symbol)
            info = next((m for m in data if m["market"] == market), None)
            if not info:
                raise ExchangeError(f"마켓을 찾을 수 없습니다: {symbol}")
        else:
            info = data[0]

        market_code = info["market"]
        quote, base = market_code.split("-")
        return ExchangeInfo(
            symbol=self._from_upbit_symbol(market_code),
            base_asset=base,
            quote_asset=quote,
        )

    # ── 계좌 / 주문 ───────────────────────────────────────────

    async def get_balances(self, hide_zero: bool = True) -> list[Balance]:
        """보유 자산을 조회한다 (인증 필요)."""
        data = await self._signed_request("GET", "/accounts")
        balances = [self._parse_balance(b) for b in data]
        if hide_zero:
            balances = [b for b in balances if b.total > 0]
        return balances

    async def place_order(self, request: OrderRequest) -> Order:
        """주문을 생성한다 (인증 필요)."""
        market = self._to_upbit_symbol(request.symbol)
        params = self._build_order_params(request, market)
        data = await self._signed_request("POST", "/orders", params)
        return self._parse_order(data, request.symbol)

    async def cancel_order(self, symbol: str, order_id: str) -> Order:
        """주문을 취소한다 (인증 필요)."""
        data = await self._signed_request(
            "DELETE", f"/order", {"uuid": order_id}
        )
        return self._parse_order(data, symbol)

    async def get_order(self, symbol: str, order_id: str) -> Order:
        """주문 상태를 조회한다 (인증 필요)."""
        data = await self._signed_request(
            "GET", f"/order", {"uuid": order_id}
        )
        return self._parse_order(data, symbol)

    async def get_open_orders(self, symbol: str | None = None) -> list[Order]:
        """미체결 주문 목록을 조회한다 (인증 필요)."""
        params: dict[str, Any] = {"state": "wait"}
        if symbol:
            params["market"] = self._to_upbit_symbol(symbol)
        data = await self._signed_request("GET", "/orders/open", params)
        return [self._parse_order(o, symbol) for o in data]

    # ── WebSocket ──────────────────────────────────────────────

    async def _ensure_ws(self) -> WebSocketManager:
        """WebSocket 매니저가 연결되어 있는지 확인하고, 없으면 생성한다."""
        if self._ws_manager and self._ws_manager.is_connected:
            return self._ws_manager

        self._ws_manager = WebSocketManager(
            url=self.WS_URL,
            on_connect=self._on_ws_reconnect,
            ping_interval=60.0,  # Upbit은 120초 timeout이므로 60초 ping
        )
        await self._ws_manager.connect()
        return self._ws_manager

    async def _on_ws_reconnect(self) -> None:
        """재연결 시 기존 구독을 복원한다."""
        if not self._ws_manager or not self._ws_manager.subscriptions:
            return
        request = self._build_ws_request_from_subscriptions()
        await self._ws_manager.send_json(request)
        await logger.ainfo("upbit_ws_resubscribed", count=len(self._ws_manager.subscriptions))

    def _build_ws_request_from_subscriptions(self) -> list[dict[str, Any]]:
        """현재 모든 구독을 하나의 Upbit WebSocket 요청으로 결합한다."""
        assert self._ws_manager is not None
        # 채널별로 코드를 모은다
        channel_codes: dict[str, set[str]] = {}
        for sub in self._ws_manager.subscriptions.values():
            market = self._to_upbit_symbol(sub.symbol)
            for ch in sub.channels:
                channel_codes.setdefault(ch, set()).add(market)

        request: list[dict[str, Any]] = [{"ticket": str(uuid.uuid4())[:8]}]
        for ch_type, codes in channel_codes.items():
            request.append({
                "type": ch_type,
                "codes": sorted(codes),
                "isOnlyRealtime": True,
            })
        request.append({"format": "DEFAULT"})
        return request

    async def subscribe(self, channels: list[str], symbol: str) -> str:
        """WebSocket 채널을 구독한다.

        Args:
            channels: 구독할 채널 목록 (예: ["ticker", "trade", "orderbook"])
            symbol: 심볼 (예: "BTC/KRW")

        Returns:
            subscription_id
        """
        ws = await self._ensure_ws()
        sub_id = generate_subscription_id()

        sub = Subscription(
            subscription_id=sub_id,
            channels=channels,
            symbol=symbol,
        )
        ws.add_subscription(sub)

        # Upbit은 연결당 하나의 구독 요청만 유효하므로, 전체 구독을 재전송
        request = self._build_ws_request_from_subscriptions()
        await ws.send_json(request)

        await logger.ainfo(
            "upbit_ws_subscribed",
            sub_id=sub_id,
            channels=channels,
            symbol=symbol,
        )
        return sub_id

    async def unsubscribe(self, subscription_id: str) -> None:
        """WebSocket 구독을 해제한다."""
        if not self._ws_manager:
            return

        sub = self._ws_manager.remove_subscription(subscription_id)
        if not sub:
            await logger.awarning("upbit_ws_sub_not_found", sub_id=subscription_id)
            return

        if self._ws_manager.subscriptions:
            # 남은 구독으로 재구독
            request = self._build_ws_request_from_subscriptions()
            await self._ws_manager.send_json(request)
        else:
            # 모든 구독이 해제되면 WebSocket 종료
            await self._ws_manager.disconnect()
            self._ws_manager = None

        await logger.ainfo("upbit_ws_unsubscribed", sub_id=subscription_id)

    # ── 주문 파라미터 빌드 ─────────────────────────────────────

    @staticmethod
    def _build_order_params(request: OrderRequest, market: str) -> dict[str, Any]:
        """OrderRequest를 Upbit API 파라미터로 변환한다."""
        side = "bid" if request.side == OrderSide.BUY else "ask"
        params: dict[str, Any] = {"market": market, "side": side}

        if request.order_type == OrderType.MARKET:
            if request.side == OrderSide.BUY:
                # 시장가 매수: ord_type=price, price=총액
                params["ord_type"] = "price"
                params["price"] = str(request.quote_amount or request.price)
            else:
                # 시장가 매도: ord_type=market, volume=수량
                params["ord_type"] = "market"
                params["volume"] = str(request.quantity)
        elif request.order_type == OrderType.LIMIT:
            params["ord_type"] = "limit"
            params["volume"] = str(request.quantity)
            params["price"] = str(request.price)
        else:
            raise OrderError(f"Upbit에서 지원하지 않는 주문 유형: {request.order_type}")

        return params

    # ── 파싱 유틸리티 ──────────────────────────────────────────

    def _parse_ticker(self, data: dict[str, Any], symbol: str) -> Ticker:
        change_rate = float(data.get("signed_change_rate", 0))
        return Ticker(
            exchange=Exchange.UPBIT,
            symbol=symbol,
            price=float(data["trade_price"]),
            bid=float(data.get("trade_price", 0)),
            ask=float(data.get("trade_price", 0)),
            volume_24h=float(data.get("acc_trade_volume_24h", 0)),
            change_rate_24h=change_rate,
            timestamp=datetime.fromtimestamp(
                data["timestamp"] / 1000, tz=timezone.utc
            ),
        )

    @staticmethod
    def _parse_candle(data: dict[str, Any]) -> Candle:
        ts = data.get("timestamp") or data.get("candle_date_time_utc")
        if isinstance(ts, (int, float)):
            dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
        else:
            dt = datetime.fromisoformat(str(ts)).replace(tzinfo=timezone.utc)
        return Candle(
            timestamp=dt,
            open=float(data["opening_price"]),
            high=float(data["high_price"]),
            low=float(data["low_price"]),
            close=float(data["trade_price"]),
            volume=float(data["candle_acc_trade_volume"]),
        )

    @staticmethod
    def _parse_trade(data: dict[str, Any]) -> Trade:
        date_str = f"{data['trade_date_utc']}T{data['trade_time_utc']}"
        dt = datetime.fromisoformat(date_str).replace(tzinfo=timezone.utc)
        side = OrderSide.SELL if data["ask_bid"] == "ASK" else OrderSide.BUY
        return Trade(
            price=float(data["trade_price"]),
            quantity=float(data["trade_volume"]),
            side=side,
            timestamp=dt,
        )

    def _parse_order(self, data: dict[str, Any], symbol: str | None = None) -> Order:
        upbit_side = data.get("side", "bid")
        side = OrderSide.BUY if upbit_side == "bid" else OrderSide.SELL

        ord_type = data.get("ord_type", "limit")
        if ord_type == "limit":
            order_type = OrderType.LIMIT
        else:
            order_type = OrderType.MARKET

        state = data.get("state", "wait")
        status = _STATUS_MAP.get(state, OrderStatus.OPEN)

        price_val = data.get("price")
        price = float(price_val) if price_val and float(price_val) > 0 else None

        volume = float(data.get("volume", 0) or 0)
        executed_volume = float(data.get("executed_volume", 0) or 0)

        created_str = data.get("created_at", "")
        if created_str:
            created_at = datetime.fromisoformat(created_str)
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
        else:
            created_at = datetime.now(timezone.utc)

        resolved_symbol = symbol
        if not resolved_symbol and "market" in data:
            resolved_symbol = self._from_upbit_symbol(data["market"])
        resolved_symbol = resolved_symbol or ""

        return Order(
            order_id=data.get("uuid", ""),
            exchange=Exchange.UPBIT,
            symbol=resolved_symbol,
            side=side,
            order_type=order_type,
            status=status,
            price=price,
            quantity=volume,
            executed_quantity=executed_volume,
            created_at=created_at,
        )

    @staticmethod
    def _parse_balance(data: dict[str, Any]) -> Balance:
        free = float(data.get("balance", 0))
        locked = float(data.get("locked", 0))
        avg_price = float(data.get("avg_buy_price", 0)) or None
        return Balance(
            asset=data["currency"],
            free=free,
            locked=locked,
            total=free + locked,
            avg_buy_price=avg_price,
        )
