"""포트폴리오 조회 및 관리 MCP 레이어."""

from datetime import datetime, timezone

import structlog

from core.connectors.base import ExchangeConnector
from core.mcp.market_data import MarketDataMCP
from core.models.enums import Exchange, OrderSide
from core.models.portfolio import AssetSummary, Balance, PortfolioSummary, TradeRecord

logger = structlog.get_logger("portfolio_mcp")

# 거래소별 기본 quote 통화
_DEFAULT_QUOTE: dict[Exchange, str] = {
    Exchange.BINANCE: "USDT",
    Exchange.UPBIT: "KRW",
}


class PortfolioMCP:
    """거래소에 독립적인 포트폴리오 조회 레이어."""

    def __init__(
        self,
        connectors: dict[Exchange, ExchangeConnector],
        market_data: MarketDataMCP,
    ) -> None:
        self.connectors = connectors
        self.market_data = market_data

    def _get_connector(self, exchange: Exchange) -> ExchangeConnector:
        """거래소에 해당하는 커넥터를 반환한다."""
        connector = self.connectors.get(exchange)
        if connector is None:
            raise ValueError(f"지원하지 않는 거래소: {exchange}")
        return connector

    # ── 자산 조회 ─────────────────────────────────────────────

    async def get_balances(
        self, exchange: Exchange, hide_zero: bool = True
    ) -> list[Balance]:
        """보유 자산을 조회한다."""
        connector = self._get_connector(exchange)
        return await connector.get_balances(hide_zero=hide_zero)

    async def get_portfolio_summary(
        self, exchange: Exchange, quote_currency: str | None = None
    ) -> PortfolioSummary:
        """포트폴리오 요약을 계산한다."""
        if quote_currency is None:
            quote_currency = _DEFAULT_QUOTE.get(exchange, "USDT")

        balances = await self.get_balances(exchange, hide_zero=True)

        assets: list[AssetSummary] = []
        total_value = 0.0
        total_cost = 0.0
        has_cost_basis = False

        for balance in balances:
            # quote 통화 자체는 1:1
            if balance.asset == quote_currency:
                value = balance.total
                current_price = 1.0
            else:
                # 심볼 형식 결정
                if quote_currency == "KRW":
                    symbol = f"KRW-{balance.asset}"
                else:
                    symbol = f"{balance.asset}/{quote_currency}"

                try:
                    ticker = await self.market_data.get_ticker(exchange, symbol)
                    current_price = ticker.price
                except Exception:
                    await logger.awarning(
                        "ticker_fetch_failed",
                        asset=balance.asset,
                        symbol=symbol,
                    )
                    continue

                value = balance.total * current_price

            # 비용 기반 계산 (avg_buy_price가 있는 경우)
            cost_basis: float | None = None
            pnl: float | None = None
            pnl_rate: float | None = None

            if balance.avg_buy_price is not None and balance.avg_buy_price > 0:
                cost_basis = balance.total * balance.avg_buy_price
                pnl = value - cost_basis
                pnl_rate = pnl / cost_basis if cost_basis > 0 else None
                total_cost += cost_basis
                has_cost_basis = True

            assets.append(
                AssetSummary(
                    asset=balance.asset,
                    quantity=balance.total,
                    current_price=current_price,
                    current_value=value,
                    cost_basis=cost_basis,
                    pnl=pnl,
                    pnl_rate=pnl_rate,
                    weight_pct=0.0,  # 아래에서 계산
                )
            )

            total_value += value

        # 비중 계산
        if total_value > 0:
            for asset in assets:
                asset.weight_pct = (asset.current_value / total_value) * 100

        # 전체 수익률
        total_pnl = (total_value - total_cost) if has_cost_basis else None
        portfolio_pnl_rate = (total_pnl / total_cost) if (has_cost_basis and total_cost > 0) else None

        return PortfolioSummary(
            exchange=exchange,
            quote_currency=quote_currency,
            total_value=total_value,
            total_cost=total_cost if has_cost_basis else None,
            total_pnl=total_pnl,
            pnl_rate=portfolio_pnl_rate,
            assets=assets,
            timestamp=datetime.now(timezone.utc),
        )

    # ── 거래 내역 ─────────────────────────────────────────────

    async def get_trade_history(
        self,
        exchange: Exchange,
        symbol: str,
        start_time: int | None = None,
        end_time: int | None = None,
        limit: int = 500,
    ) -> list[TradeRecord]:
        """거래 내역을 조회한다."""
        connector = self._get_connector(exchange)

        if exchange == Exchange.BINANCE:
            binance_symbol = symbol.replace("/", "")
            params: dict[str, str | int] = {
                "symbol": binance_symbol,
                "limit": limit,
            }
            if start_time is not None:
                params["startTime"] = start_time
            if end_time is not None:
                params["endTime"] = end_time

            data = await connector.request(
                "GET", "/api/v3/myTrades", params=params, signed=True
            )

            return [
                TradeRecord(
                    exchange=Exchange.BINANCE,
                    symbol=symbol,
                    side=OrderSide.BUY if t["isBuyer"] else OrderSide.SELL,
                    price=float(t["price"]),
                    quantity=float(t["qty"]),
                    quote_amount=float(t["quoteQty"]),
                    commission=float(t["commission"]),
                    commission_asset=t["commissionAsset"],
                    timestamp=datetime.fromtimestamp(
                        t["time"] / 1000, tz=timezone.utc
                    ),
                )
                for t in data
            ]
        else:
            await logger.awarning(
                "trade_history_not_implemented",
                exchange=exchange.value,
            )
            return []
