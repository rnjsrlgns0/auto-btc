"""주문 관리 MCP 레이어."""

import time

import structlog

from core.exceptions import InsufficientBalanceError, OrderError
from core.connectors.base import ExchangeConnector
from core.models.enums import Exchange, OrderSide, OrderStatus, OrderType
from core.models.trading import OCOOrder, Order, OrderRequest

logger = structlog.get_logger("trading_mcp")

# 중복 주문 방지 최소 간격 (초)
_DUPLICATE_ORDER_INTERVAL = 1.0


class TradingMCP:
    """거래소에 독립적인 주문 관리 레이어."""

    def __init__(self, connectors: dict[Exchange, ExchangeConnector]) -> None:
        self.connectors = connectors
        self._order_cache: dict[str, float] = {}  # "exchange:symbol:side" -> timestamp

    def _get_connector(self, exchange: Exchange) -> ExchangeConnector:
        """거래소에 해당하는 커넥터를 반환한다."""
        connector = self.connectors.get(exchange)
        if connector is None:
            raise ValueError(f"지원하지 않는 거래소: {exchange}")
        return connector

    # ── 안전장치 ──────────────────────────────────────────────

    async def _check_balance(
        self,
        exchange: Exchange,
        symbol: str,
        side: OrderSide,
        quantity: float | None,
        price: float | None,
        quote_amount: float | None = None,
    ) -> None:
        """주문 전 잔고를 확인한다. 부족하면 InsufficientBalanceError를 발생시킨다."""
        connector = self._get_connector(exchange)
        balances = await connector.get_balances(hide_zero=False)
        balance_map = {b.asset: b for b in balances}

        if side == OrderSide.BUY:
            # 매수: quote 자산(USDT, KRW 등) 잔고 확인
            if "/" in symbol:
                quote_asset = symbol.split("/")[1]
            elif "-" in symbol:
                quote_asset = symbol.split("-")[0]  # Upbit: KRW-BTC -> KRW
            else:
                quote_asset = "USDT"

            balance = balance_map.get(quote_asset)
            available = balance.free if balance else 0.0

            if quote_amount is not None:
                required = quote_amount
            elif quantity is not None and price is not None:
                required = quantity * price
            else:
                # 시장가 주문이고 quote_amount도 없으면 체크 스킵
                return

            if available < required:
                raise InsufficientBalanceError(
                    f"{quote_asset} 잔고 부족: 필요 {required:.8f}, 가용 {available:.8f}"
                )
        else:
            # 매도: base 자산 잔고 확인
            if "/" in symbol:
                base_asset = symbol.split("/")[0]
            elif "-" in symbol:
                base_asset = symbol.split("-")[1]  # Upbit: KRW-BTC -> BTC
            else:
                base_asset = symbol.replace("USDT", "").replace("KRW", "")

            balance = balance_map.get(base_asset)
            available = balance.total if balance else 0.0

            if quantity is not None and available < quantity:
                raise InsufficientBalanceError(
                    f"{base_asset} 잔고 부족: 필요 {quantity:.8f}, 가용 {available:.8f}"
                )

    def _check_duplicate_order(
        self, exchange: Exchange, symbol: str, side: OrderSide
    ) -> None:
        """최근 1초 이내 동일 주문을 차단한다."""
        cache_key = f"{exchange.value}:{symbol}:{side.value}"
        now = time.monotonic()
        last_time = self._order_cache.get(cache_key)

        if last_time is not None and (now - last_time) < _DUPLICATE_ORDER_INTERVAL:
            raise OrderError(
                f"중복 주문 방지: {symbol} {side.value} 주문이 {_DUPLICATE_ORDER_INTERVAL}초 이내에 이미 요청됨"
            )

        self._order_cache[cache_key] = now

    # ── 주문 관리 ─────────────────────────────────────────────

    async def place_order(
        self,
        exchange: Exchange,
        symbol: str,
        side: OrderSide,
        order_type: OrderType,
        quantity: float | None = None,
        price: float | None = None,
        quote_amount: float | None = None,
        stop_price: float | None = None,
    ) -> Order:
        """주문을 생성한다."""
        # 중복 주문 체크
        self._check_duplicate_order(exchange, symbol, side)

        # 잔고 체크
        await self._check_balance(exchange, symbol, side, quantity, price, quote_amount)

        request = OrderRequest(
            exchange=exchange,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            quote_amount=quote_amount,
            stop_price=stop_price,
        )

        connector = self._get_connector(exchange)
        order = await connector.place_order(request)

        await logger.ainfo(
            "order_placed",
            exchange=exchange.value,
            symbol=symbol,
            side=side.value,
            order_type=order_type.value,
            order_id=order.order_id,
        )

        return order

    async def cancel_order(
        self, exchange: Exchange, symbol: str, order_id: str
    ) -> Order:
        """주문을 취소한다."""
        connector = self._get_connector(exchange)
        order = await connector.cancel_order(symbol, order_id)

        await logger.ainfo(
            "order_cancelled",
            exchange=exchange.value,
            symbol=symbol,
            order_id=order_id,
        )

        return order

    async def get_order(
        self, exchange: Exchange, symbol: str, order_id: str
    ) -> Order:
        """주문 상태를 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_order(symbol, order_id)

    async def get_open_orders(
        self, exchange: Exchange, symbol: str | None = None
    ) -> list[Order]:
        """미체결 주문 목록을 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_open_orders(symbol)

    async def cancel_all_orders(
        self, exchange: Exchange, symbol: str | None = None
    ) -> list[Order]:
        """전체 미체결 주문을 취소한다."""
        connector = self._get_connector(exchange)
        open_orders = await connector.get_open_orders(symbol)

        cancelled: list[Order] = []
        for order in open_orders:
            try:
                result = await connector.cancel_order(order.symbol, order.order_id)
                cancelled.append(result)
            except Exception as e:
                await logger.awarning(
                    "cancel_order_failed",
                    order_id=order.order_id,
                    error=str(e),
                )

        await logger.ainfo(
            "all_orders_cancelled",
            exchange=exchange.value,
            symbol=symbol,
            count=len(cancelled),
        )

        return cancelled

    async def place_oco_order(
        self,
        exchange: Exchange,
        symbol: str,
        side: OrderSide,
        quantity: float,
        take_profit_price: float,
        stop_loss_price: float,
        stop_loss_limit_price: float,
    ) -> OCOOrder:
        """OCO 주문을 생성한다 (Binance 전용)."""
        if exchange != Exchange.BINANCE:
            await logger.awarning(
                "oco_not_supported",
                exchange=exchange.value,
                message="OCO 주문은 Binance에서만 지원됩니다. Phase 2에서 개별 주문 대체 구현 예정.",
            )
            raise OrderError(f"OCO 주문은 {exchange.value}에서 지원하지 않습니다.")

        connector = self._get_connector(exchange)

        # Binance OCO API 직접 호출
        binance_symbol = symbol.replace("/", "")
        params = {
            "symbol": binance_symbol,
            "side": side.value.upper(),
            "quantity": str(quantity),
            "price": str(take_profit_price),
            "stopPrice": str(stop_loss_price),
            "stopLimitPrice": str(stop_loss_limit_price),
            "stopLimitTimeInForce": "GTC",
        }

        data = await connector.request(
            "POST", "/api/v3/orderList/oco", params=params, signed=True
        )

        # OCOOrder로 변환
        orders: list[Order] = []
        for report in data.get("orderReports", []):
            orders.append(
                Order(
                    order_id=str(report["orderId"]),
                    exchange=Exchange.BINANCE,
                    symbol=symbol,
                    side=side,
                    order_type=OrderType.LIMIT
                    if report["type"] == "LIMIT_MAKER"
                    else OrderType.STOP_LOSS_LIMIT,
                    status=OrderStatus.OPEN,
                    price=float(report.get("price", 0)) or None,
                    quantity=float(report["origQty"]),
                    executed_quantity=float(report.get("executedQty", 0)),
                    created_at=__import__("datetime").datetime.fromtimestamp(
                        report["transactTime"] / 1000,
                        tz=__import__("datetime").timezone.utc,
                    ),
                )
            )

        oco_order = OCOOrder(
            order_list_id=str(data["orderListId"]),
            exchange=Exchange.BINANCE,
            symbol=symbol,
            orders=orders,
            status=OrderStatus.OPEN,
        )

        await logger.ainfo(
            "oco_order_placed",
            exchange=exchange.value,
            symbol=symbol,
            order_list_id=oco_order.order_list_id,
        )

        return oco_order
