"""One bot account's websocket to Mattermost: the ``authentication_challenge``
handshake, the listen loop with reconnect backoff, and the typing action. Lifted
from the frozen gateway's client without its per-channel queues: ordering is the
service's job (one queue per room), and this layer only hands every event over.

Mattermost facts the frozen client established and this one keeps: a ``posted``
event's ``data.post`` and ``data.mentions`` are JSON-encoded strings; the library's
transport ping keeps the connection alive and raises ``ConnectionClosed`` on a
dead peer. One the frozen client had wrong, probed on 11.7.0 (2026-12-02): the
server does ack the challenge — a ``hello`` event, then ``{"status": "OK",
"seq_reply": <seq>}`` — and drops the connection within seconds after a challenge
with a dead token, with no close frame. A session revoked while the socket is open
leaves it open (CVE-2026-9162 on 11.7.0); what a session's natural expiry does to
an open socket is unobserved (180 days on the lab).

The reconnect seam, in one place (the Rocket.Chat socket's, kept the same): the
connection is read by one task and its frames handled by another, and a frame
belongs to the connection that carried it. When a connection drops, its frames still
queued or held are not handled — the resync that follows the reconnect re-reads
their posts (the floors move only as frames are handled) and the relist re-derives
their memberships — and a frame of the new connection is handled only once that
resync has emitted the outage, so the outage reaches the room before the live posts
that followed it. One resync at a time: the next reconnect cancels the one still
walking and starts another from its floors.
"""

from __future__ import annotations

import asyncio
import json
import logging
import ssl
import time
from collections.abc import Awaitable, Callable
from typing import Any

import websockets

logger = logging.getLogger(__name__)

OnFrame = Callable[[dict], Awaitable[None]]
OnReconnect = Callable[[], Awaitable[None]]
Refresh = Callable[[], Awaitable[None]]

ACK_TIMEOUT = 5.0  # seconds to wait for the challenge's ack before assuming an older server that sends none


def _frame(raw: str | bytes) -> dict | None:
    """The frame as a dict, or None for what is not one."""
    try:
        frame = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return frame if isinstance(frame, dict) else None


class AuthenticationRefused(ConnectionError):
    """The challenge was answered with a failure, or the connection was dropped before
    the ack — a dead token on 11.7.0, or the transport; the reconnect's refresh tells
    them apart by renewing or re-proving the session before the next challenge."""


class MattermostWebSocket:
    def __init__(self, url: str, token: Callable[[], str], on_frame: OnFrame, on_reconnect: OnReconnect | None = None,
                 max_backoff: float = 60.0, tls: ssl.SSLContext | None = None,
                 refresh: Refresh | None = None) -> None:
        """``token`` is read at every (re)connect, so a session token the REST client
        replaced after a login is the one the next connection authenticates with;
        ``refresh`` runs before each reconnect's challenge so that replacement has
        happened — a session the server forgot is renewed first, not found dead by the
        challenge and renewed by the resync after it (#226). ``tls`` is the context a
        ``wss`` connection uses (``None``: the library's default, which verifies); it
        is passed only then, as the library refuses one for ``ws``."""
        scheme = "wss" if url.startswith("https") else "ws"
        self.ws_url = scheme + "://" + url.split("://", 1)[-1].rstrip("/") + "/api/v4/websocket"
        self._token = token
        self._tls = tls if scheme == "wss" else None
        self._on_frame = on_frame
        self._on_reconnect = on_reconnect
        self._refresh = refresh
        self._max_backoff = max_backoff
        self.reconnect_delay = 1.0  # the first wait; doubled up to ``max_backoff``
        self._no_ack_said = False
        self._ws: Any = None
        self._seq = 1
        self._running = False
        self._task: asyncio.Task | None = None
        self._frames: asyncio.Queue[tuple[Any, dict]] = asyncio.Queue()  # (its connection, frame), for the handler's task
        self._handler: asyncio.Task | None = None
        self._resync: asyncio.Future | None = None  # the last reconnect's walk, or a ``hold``; cancelled by the next or by ``stop``
        self.down_since: float | None = None  # when the connection dropped, until the next reconnect
        self.last_failure = ""  # the last reconnect attempt's, for ``health``

    async def start(self) -> None:
        """Connect and authenticate now (so a bad token fails the bot's ``add_bot``),
        then listen on a task of its own."""
        await self._connect()
        self._running = True
        self._task = asyncio.create_task(self._listen(), name=f"mattermost ws {self.ws_url}")
        self._handler = asyncio.create_task(self._dispatch_frames(), name=f"mattermost ws frames {self.ws_url}")

    def hold(self) -> Callable[[], Awaitable[None]]:
        """Frames of this connection wait, as they wait for a reconnect's resync, until
        the returned coroutine function is awaited: for a connection opened in place of
        another, whose outage the connector reads before a live post moves the floors.
        Called before ``start``."""
        held = asyncio.get_running_loop().create_future()
        self._resync = held

        async def release() -> None:
            if not held.done():
                held.set_result(None)
        return release

    async def stop(self) -> None:
        self._running = False
        for name in ("_task", "_handler", "_resync"):
            task = getattr(self, name)
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                except Exception:  # noqa: BLE001 - a resync that had failed: said, and the shutdown goes on
                    logger.exception("%s task failed", name.strip("_"))
                setattr(self, name, None)
        await self._close()

    def health(self) -> str | None:
        """``None`` while connected. While reconnecting, since when and the first line of
        the last attempt's failure, for ``coop status``."""
        if self.down_since is None:
            return None
        since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.down_since))
        reason = self.last_failure.splitlines()[0] if self.last_failure else ""
        return f"reconnecting since {since}" + (f": {reason}" if reason else "")

    async def typing(self, channel_id: str, parent_id: str | None = None) -> None:
        data: dict[str, Any] = {"channel_id": channel_id}
        if parent_id:
            data["parent_id"] = parent_id
        await self._send({"action": "user_typing", "data": data})

    # ── the connection ──────────────────────────────────────────────────────

    async def _connect(self) -> None:
        self._ws = await websockets.connect(self.ws_url, **({} if self._tls is None else {"ssl": self._tls}))
        try:
            seq = self._seq
            await self._send({"action": "authentication_challenge", "data": {"token": self._token()}})
            await self._acknowledged(seq)
        except Exception:
            await self._close()
            raise

    async def _acknowledged(self, seq: int) -> None:
        """The challenge's ack, so a dead token fails here, loudly, instead of showing as
        a connection that receives nothing. Events sent before the ack (``hello``) are
        queued for the handler as any other, except a ``posted``: the resync that follows
        a reconnect starts after the newest post the handler has seen, and one delivered
        here would put it after the outage. The resync reads it instead. No ack within
        ``ACK_TIMEOUT`` is taken as an older server that sends none, with a warning."""
        deadline = asyncio.get_running_loop().time() + ACK_TIMEOUT
        while True:
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=max(deadline - asyncio.get_running_loop().time(), 0))
            except asyncio.TimeoutError:
                if not self._no_ack_said:  # once: a server that sends none sends none at every connect
                    logger.warning("%s: no answer to the authentication challenge in %.0fs; assuming it was accepted",
                                   self.ws_url, ACK_TIMEOUT)
                    self._no_ack_said = True
                return
            except websockets.exceptions.ConnectionClosed as exc:
                raise AuthenticationRefused("the connection was dropped after the authentication challenge "
                                            "(a dead token on 11.7.0, or the transport)") from exc
            frame = _frame(raw)
            if frame is None:
                continue
            if frame.get("seq_reply") == seq:
                if frame.get("status") == "OK":
                    return
                raise AuthenticationRefused(f"authentication refused: {frame.get('error') or frame}")
            if "event" in frame and frame["event"] != "posted":
                self._frames.put_nowait((self._ws, frame))

    async def _close(self) -> None:
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:  # noqa: BLE001 - closing a dead socket
                pass
            self._ws = None

    async def _send(self, message: dict) -> None:
        if self._ws is None:
            raise ConnectionError("websocket is not connected")
        message = {"seq": self._seq, **message}
        self._seq += 1
        await self._ws.send(json.dumps(message))

    async def _listen(self) -> None:
        while self._running:
            try:
                async for raw in self._ws:
                    try:
                        frame = json.loads(raw)
                    except json.JSONDecodeError:
                        logger.warning("non-JSON websocket frame ignored")
                        continue
                    if not isinstance(frame, dict) or "event" not in frame:
                        continue  # seq_reply acks and the like
                    self._frames.put_nowait((self._ws, frame))
            except asyncio.CancelledError:
                raise
            except websockets.exceptions.ConnectionClosed as exc:
                logger.warning("websocket closed: %s", exc)
            except Exception:  # noqa: BLE001
                logger.exception("websocket listen failed")
            if self._running:
                self.down_since = time.time()  # before the close, which can wait on a dead peer
                await self._close()  # the dropped connection is no connection: its queued frames are not handled
                await self._reconnect()

    async def _dispatch_frames(self) -> None:
        """The handler's task: every event the reader queued, in order. A reconnect's
        resync emits the outage first: a frame of the new connection waits for the walk,
        since a live post handled before the outage would start a turn whose cursor the
        outage then falls under, and would move the mark a walk cancelled by the next
        reconnect is retaken from. A frame of a connection that dropped meanwhile is not
        handled: the resync and the relist cover it, and handled late it would undo
        what the relist found."""
        while True:
            ws, frame = await self._frames.get()
            while self._resync is not None and not self._resync.done():  # again after a cancel-and-replace
                await asyncio.wait({self._resync})
            if ws is not self._ws:
                continue
            try:
                await self._on_frame(frame)
            except Exception:  # noqa: BLE001 - one bad frame must not end the connection
                logger.exception("websocket frame not handled: %r", frame.get("event"))

    async def _reconnect(self) -> None:
        delay = self.reconnect_delay
        last = ""
        while self._running:
            logger.info("reconnecting to %s in %.0fs", self.ws_url, delay)
            await asyncio.sleep(delay)
            try:
                if self._refresh is not None:
                    await self._refresh()  # the session first: a login here is what the challenge then carries
                await self._connect()
            except Exception as exc:  # noqa: BLE001
                message = f"{type(exc).__name__}: {exc}"
                # the same failure again (a refused password, a server that is down) is one
                # WARNING, then DEBUG: the log says it once, not every backoff step
                logger.log(logging.DEBUG if message == last else logging.WARNING, "reconnect failed: %s", message)
                last = message
                self.last_failure = message
                delay = min(delay * 2, self._max_backoff)
                continue
            logger.info("reconnected to %s", self.ws_url)
            self.down_since, self.last_failure = None, ""
            if self._on_reconnect is not None:
                # called here, before the reader takes a frame of the new connection, and
                # not awaited on this task: the handler waits for it, the reader does not.
                # One at a time: the walk a flapping connection left running is cancelled,
                # the new one reads from its floors
                if self._resync is not None and not self._resync.done():
                    self._resync.cancel()
                self._resync = asyncio.create_task(self._on_reconnect(), name="mattermost ws resync")
            return
