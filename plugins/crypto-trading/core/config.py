"""pydantic-settings 기반 설정 관리."""

import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from core.models.enums import Exchange
from core.models.risk import RiskLimits


def _resolve_env_file() -> str:
    """bootstrap이 설정한 .env 경로 또는 CWD 기준 .env 반환."""
    return os.environ.get("AUTO_BTC_ENV_FILE", ".env")


class ExchangeConfig(BaseSettings):
    """개별 거래소 설정."""

    api_key: str = ""
    secret_key: str = ""
    testnet: bool = True


class BinanceConfig(ExchangeConfig):
    """Binance 거래소 설정."""

    model_config = SettingsConfigDict(env_prefix="BINANCE_")


class UpbitConfig(ExchangeConfig):
    """Upbit 거래소 설정."""

    model_config = SettingsConfigDict(
        env_prefix="UPBIT_",
        env_mapping={"api_key": "UPBIT_ACCESS_KEY"},
    )

    api_key: str = Field(default="", alias="UPBIT_ACCESS_KEY")


class TradingConfig(BaseSettings):
    """전체 트레이딩 설정."""

    model_config = SettingsConfigDict(env_file=_resolve_env_file(), env_file_encoding="utf-8", extra="ignore")

    binance: BinanceConfig = BinanceConfig()
    upbit: UpbitConfig = UpbitConfig()
    risk_limits: RiskLimits = RiskLimits()
    default_quote_currency: dict[str, str] = {
        Exchange.BINANCE: "USDT",
        Exchange.UPBIT: "KRW",
    }

    def get_exchange_config(self, exchange: Exchange) -> ExchangeConfig:
        """거래소별 설정 반환."""
        if exchange == Exchange.BINANCE:
            return self.binance
        elif exchange == Exchange.UPBIT:
            return self.upbit
        raise ValueError(f"Unsupported exchange: {exchange}")
