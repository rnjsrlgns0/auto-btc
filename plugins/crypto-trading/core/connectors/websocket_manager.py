"""WebSocket 연결 관리자."""

import asyncio
import uuid
from collections.abc import Callable, Coroutine
from typing import Any

import aiohttp
import structlog

logger = structlog.get_logger("websocket_manager")

# 콜백 타입: async def callback(data: dict) -> None
WebSocketCallback = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


class Subscription:
    """개별 WebSocket 구독 정보."""

    def __init__(
        self,
        subscription_id: str,
        channels: list[str],
        symbol: str,
        callback: WebSocketCallback | None = None,
    ) -> None:
        self.subscription_id = subscription_id
        self.channels = channels
        self.symbol = symbol
        self.callback = callback


class WebSocketManager:
    """WebSocket 연결 및 구독 관리.

    자동 재연결, ping/pong, 콜백 디스패치를 제공한다.
    거래소별 커넥터에서 상속 없이 조합(composition)으로 사용한다.
    """

    def __init__(
        self,
        url: str,
        on_message: Callable[[dict[str, Any]], Coroutine[Any, Any, None]] | None = None,
        on_connect: Callable[[], Coroutine[Any, Any, None]] | None = None,
        on_disconnect: Callable[[], Coroutine[Any, Any, None]] | None = None,
        ping_interval: float = 30.0,
        reconnect_delay: float = 5.0,
        max_reconnect_attempts: int = 10,
        binary: bool = False,
    ) -> None:
        self.url = url
        self._on_message = on_message
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        self._ping_interval = ping_interval
        self._reconnect_delay = reconnect_delay
        self._max_reconnect_attempts = max_reconnect_attempts
        self._binary = binary

        self._session: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._listen_task: asyncio.Task[None] | None = None
        self._ping_task: asyncio.Task[None] | None = None
        self._running = False
        self._reconnect_count = 0

        self.subscriptions: dict[str, Subscription] = {}
        self._message_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    @property
    def is_connected(self) -> bool:
        return self._ws is not None and not self._ws.closed

    async def connect(self) -> None:
        """WebSocket에 연결한다."""
        if self.is_connected:
            return

        self._running = True
        self._session = aiohttp.ClientSession()

        try:
            self._ws = await self._session.ws_connect(self.url)
            self._reconnect_count = 0
            await logger.ainfo("ws_connected", url=self.url)

            if self._on_connect:
                await self._on_connect()

            self._listen_task = asyncio.create_task(self._listen_loop())
            self._ping_task = asyncio.create_task(self._ping_loop())
        except Exception as e:
            await logger.aerror("ws_connect_failed", url=self.url, error=str(e))
            await self._cleanup()
            raise

    async def disconnect(self) -> None:
        """WebSocket 연결을 해제한다."""
        self._running = False
        await self._cleanup()
        await logger.ainfo("ws_disconnected", url=self.url)

    async def send_json(self, data: Any) -> None:
        """JSON 메시지를 전송한다."""
        if not self.is_connected:
            await logger.awarning("ws_send_not_connected")
            return
        assert self._ws is not None
        await self._ws.send_json(data)

    async def send_str(self, data: str) -> None:
        """문자열 메시지를 전송한다."""
        if not self.is_connected:
            return
        assert self._ws is not None
        await self._ws.send_str(data)

    def add_subscription(self, sub: Subscription) -> None:
        """구독을 등록한다."""
        self.subscriptions[sub.subscription_id] = sub

    def remove_subscription(self, subscription_id: str) -> Subscription | None:
        """구독을 제거한다."""
        return self.subscriptions.pop(subscription_id, None)

    async def get_message(self, timeout: float | None = None) -> dict[str, Any] | None:
        """메시지 큐에서 메시지를 가져온다."""
        try:
            return await asyncio.wait_for(self._message_queue.get(), timeout=timeout)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            return None

    # ── 내부 루프 ─────────────────────────────────────────────

    async def _listen_loop(self) -> None:
        """메시지 수신 루프."""
        assert self._ws is not None

        try:
            async for msg in self._ws:
                if not self._running:
                    break

                if msg.type == aiohttp.WSMsgType.TEXT:
                    try:
                        data = msg.json()
                    except Exception:
                        await logger.awarning("ws_invalid_json", raw=msg.data[:200])
                        continue
                    await self._dispatch(data)

                elif msg.type == aiohttp.WSMsgType.BINARY:
                    import json
                    try:
                        data = json.loads(msg.data)
                    except Exception:
                        await logger.awarning("ws_invalid_binary", size=len(msg.data))
                        continue
                    await self._dispatch(data)

                elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING):
                    break

                elif msg.type == aiohttp.WSMsgType.ERROR:
                    await logger.aerror("ws_error", error=str(self._ws.exception()))
                    break

        except asyncio.CancelledError:
            return
        except Exception as e:
            await logger.aerror("ws_listen_error", error=str(e))

        if self._running:
            await self._reconnect()

    async def _dispatch(self, data: dict[str, Any]) -> None:
        """수신된 메시지를 콜백에 전달하고 큐에 넣는다."""
        await self._message_queue.put(data)

        if self._on_message:
            try:
                await self._on_message(data)
            except Exception as e:
                await logger.aerror("ws_callback_error", error=str(e))

    async def _ping_loop(self) -> None:
        """주기적으로 ping을 전송한다."""
        try:
            while self._running and self.is_connected:
                await asyncio.sleep(self._ping_interval)
                if self.is_connected:
                    assert self._ws is not None
                    await self._ws.ping()
        except asyncio.CancelledError:
            return
        except Exception as e:
            await logger.awarning("ws_ping_error", error=str(e))

    async def _reconnect(self) -> None:
        """자동 재연결을 시도한다."""
        await self._cleanup_ws()

        while self._running and self._reconnect_count < self._max_reconnect_attempts:
            self._reconnect_count += 1
            delay = self._reconnect_delay * min(self._reconnect_count, 5)
            await logger.ainfo(
                "ws_reconnecting",
                attempt=self._reconnect_count,
                delay=delay,
            )
            await asyncio.sleep(delay)

            try:
                assert self._session is not None
                self._ws = await self._session.ws_connect(self.url)
                self._reconnect_count = 0
                await logger.ainfo("ws_reconnected", url=self.url)

                if self._on_connect:
                    await self._on_connect()

                self._listen_task = asyncio.create_task(self._listen_loop())
                self._ping_task = asyncio.create_task(self._ping_loop())
                return
            except Exception as e:
                await logger.awarning("ws_reconnect_failed", error=str(e))

        if self._running:
            await logger.aerror("ws_max_reconnect_reached")
            if self._on_disconnect:
                await self._on_disconnect()

    async def _cleanup_ws(self) -> None:
        """WebSocket 연결만 정리한다 (세션은 유지)."""
        if self._ping_task and not self._ping_task.done():
            self._ping_task.cancel()
            try:
                await self._ping_task
            except asyncio.CancelledError:
                pass
        self._ping_task = None

        if self._ws and not self._ws.closed:
            await self._ws.close()
        self._ws = None

    async def _cleanup(self) -> None:
        """모든 리소스를 정리한다."""
        if self._listen_task and not self._listen_task.done():
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass
        self._listen_task = None

        await self._cleanup_ws()

        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

        if self._on_disconnect:
            await self._on_disconnect()


def generate_subscription_id() -> str:
    """고유 구독 ID를 생성한다."""
    return str(uuid.uuid4())[:8]
