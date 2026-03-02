"""커스텀 예외 클래스 정의."""


class AutoBTCError(Exception):
    """프로젝트 기본 예외."""


class ExchangeError(AutoBTCError):
    """거래소 API 관련 오류."""


class OrderError(AutoBTCError):
    """주문 처리 오류."""


class AuthenticationError(AutoBTCError):
    """API 인증 오류."""


class RateLimitError(AutoBTCError):
    """API 요청 제한 초과."""


class InsufficientBalanceError(AutoBTCError):
    """잔고 부족."""


class RiskLimitExceededError(AutoBTCError):
    """리스크 한도 초과."""


class ConnectionError(AutoBTCError):
    """네트워크 연결 오류."""


class StrategyError(AutoBTCError):
    """전략 실행 오류."""
