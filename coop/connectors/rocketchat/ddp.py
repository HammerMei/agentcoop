"""One bot account's DDP websocket to Rocket.Chat: ``connect``, a ``login`` that
resumes the REST client's token, the two subscriptions, the listen loop with
reconnect backoff, and the typing method. Ordering is the service's job (one queue
per room); this layer hands every ``changed`` frame over.

The connection is read by one task and its frames are handled by another: the
reader answers the server's pings at once, whatever the handler is waiting on (a
REST call under the rate limiter can wait a minute), since the server closes a
socket that misses a pong — probed on 8.5.1: a ping 30 s after the connect, the
close 15 s after it goes unanswered.

The reconnect seam, in one place: a frame belongs to the connection that carried
it. When a connection drops, its frames still queued or held are not handled — the
resync that follows the reconnect re-reads their posts (the floors, ``_last``, move
only as frames are handled) and the relist re-derives their memberships — and a
frame of the new connection is handled only once that resync has emitted the
outage, so the outage reaches the room before the live posts that followed it.
One resync at a time: the next reconnect cancels the one still walking (it emits
nothing before its floor) and starts another from the same floors.

Rocket.Chat 8.5.1 facts this rests on (probed 2026-12-03): ``connect`` is answered
by ``connected``, then the server pings every 30 s and expects ``pong``; ``login``
with ``{"resume": <token>}`` takes a session's token or a personal access token and
answers a ``result`` whose ``id`` is the user id, a dead token an ``error`` result;
a ``sub`` is answered by ``ready``, a refused one by ``nosub``. Messages come as
``changed`` on ``stream-room-messages`` with ``fields.eventName == "__my_messages__"``
and ``fields.args == [message, {roomParticipant, roomType, roomName}]``, for every
room the account can see, participant or not; the account's own room memberships as
``changed`` on ``stream-notify-user``, ``eventName == "<user id>/subscriptions-changed"``,
``args == ["inserted" | "updated" | "removed", subscription]``.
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

HANDSHAKE_TIMEOUT = 10.0  # seconds for each answer of the handshake: connected, the login's result, a sub's ready


class LoginRefused(ConnectionError):
    """The resume was answered with an error, or the connection ended before the
    handshake was done; the reconnect's refresh renews or re-proves the session
    before the next one."""


class RocketChatDDP:
    def __init__(self, url: str, user_id: str, username: str, token: Callable[[], str], on_frame: OnFrame,
                 on_reconnect: OnReconnect | None = None, max_backoff: float = 60.0,
                 tls: ssl.SSLContext | None = None, refresh: Refresh | None = None) -> None:
        """``token`` is read at every (re)connect, so a session token the REST client
        replaced after a login is the one the next connection resumes; ``refresh`` runs
        before each reconnect's handshake so that replacement has happened (#226).
        ``tls`` is the context a ``wss`` connection uses (``None``: the library's
        default, which verifies); it is passed only then."""
        scheme = "wss" if url.startswith("https") else "ws"
        self.ws_url = scheme + "://" + url.split("://", 1)[-1].rstrip("/") + "/websocket"
        self._user_id = user_id
        self._username = username
        self._token = token
        self._tls = tls if scheme == "wss" else None
        self._on_frame = on_frame
        self._on_reconnect = on_reconnect
        self._refresh = refresh
        self._max_backoff = max_backoff
        self.reconnect_delay = 1.0  # the first wait; doubled up to ``max_backoff``
        self._ws: Any = None
        self._seq = 0
        self._running = False
        self._task: asyncio.Task | None = None
        self._frames: asyncio.Queue[tuple[Any, dict]] = asyncio.Queue()  # (its connection, frame), for the handler's task
        self._handler: asyncio.Task | None = None
        self._resync: asyncio.Future | None = None  # the last reconnect's walk, or a ``hold``; cancelled by the next or by ``stop``
        self.down_since: float | None = None  # when the connection dropped, until the next reconnect
        self.last_failure = ""  # the last reconnect attempt's, for ``health``

    async def start(self) -> None:
        """Connect and log in now (so a dead token fails the bot's ``add_bot``), then
        listen on a task of its own."""
        await self._connect()
        self._running = True
        self._task = asyncio.create_task(self._listen(), name=f"rocketchat ddp {self.ws_url}")
        self._handler = asyncio.create_task(self._dispatch_frames(), name=f"rocketchat ddp frames {self.ws_url}")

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

    async def typing(self, room_id: str, thread: str | None = None, active: bool = True) -> None:
        """The ``user-typing`` activity on the room, in ``thread`` when given (the
        method's ``extras``); ``active=False`` is the stop, an empty activity list, as
        the client sends it. The result is not awaited."""
        params: list[Any] = [f"{room_id}/user-activity", self._username, ["user-typing"] if active else []]
        if thread:
            params.append({"tmid": thread})
        await self._send({"msg": "method", "method": "stream-notify-room", "id": self._next_id(), "params": params})

    # ── the connection ──────────────────────────────────────────────────────

    async def _connect(self) -> None:
        self._ws = await websockets.connect(self.ws_url, **({} if self._tls is None else {"ssl": self._tls}))
        try:
            await self._send({"msg": "connect", "version": "1", "support": ["1"]})
            await self._answer(lambda f: f.get("msg") == "connected", "connected")
            login_id = self._next_id()
            await self._send({"msg": "method", "method": "login", "id": login_id, "params": [{"resume": self._token()}]})
            result = await self._answer(lambda f: f.get("msg") == "result" and f.get("id") == login_id, "the login's result")
            if result.get("error"):
                raise LoginRefused(f"login refused: {result['error']}")
            for name, params in (("stream-room-messages", ["__my_messages__", False]),
                                 ("stream-notify-user", [f"{self._user_id}/subscriptions-changed", False])):
                sub_id = self._next_id()
                await self._send({"msg": "sub", "id": sub_id, "name": name, "params": params})
                answer = await self._answer(lambda f, i=sub_id: (f.get("msg") == "ready" and i in (f.get("subs") or []))
                                            or (f.get("msg") == "nosub" and f.get("id") == i), f"{name} ready")
                if answer.get("msg") == "nosub":
                    raise LoginRefused(f"subscription {name} refused: {answer.get('error')}")
        except Exception:
            await self._close()
            raise

    async def _answer(self, done: Callable[[dict], bool], what: str) -> dict:
        """The handshake's next awaited frame, within ``HANDSHAKE_TIMEOUT``. Pings are
        answered meanwhile and membership frames queued for the handler; a message
        frame is not: the resync that follows a reconnect starts after the newest
        message the handler has seen, and one delivered here would put it after the
        outage. A ``nosub`` for any subscription ends the handshake: a connection
        whose message stream the server ended would receive nothing, silently."""
        deadline = asyncio.get_running_loop().time() + HANDSHAKE_TIMEOUT
        while True:
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=max(deadline - asyncio.get_running_loop().time(), 0))
            except asyncio.TimeoutError as exc:
                raise LoginRefused(f"no {what} within {HANDSHAKE_TIMEOUT:.0f}s") from exc
            except websockets.exceptions.ConnectionClosed as exc:
                raise LoginRefused(f"the connection ended before {what}") from exc
            frame = _frame(raw)
            if frame is None:
                continue
            if done(frame):
                return frame
            if frame.get("msg") == "ping":
                await self._send({"msg": "pong"})
            elif frame.get("msg") == "nosub":
                raise LoginRefused(f"subscription ended by the server during the handshake: {frame.get('error') or frame.get('id')}")
            elif frame.get("msg") == "changed" and frame.get("collection") != "stream-room-messages":
                self._frames.put_nowait((self._ws, frame))

    async def _close(self) -> None:
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:  # noqa: BLE001 - closing a dead socket
                pass
            self._ws = None

    def _next_id(self) -> str:
        self._seq += 1
        return str(self._seq)

    async def _send(self, message: dict) -> None:
        if self._ws is None:
            raise ConnectionError("websocket is not connected")
        await self._ws.send(json.dumps(message))

    async def _dispatch_frames(self) -> None:
        """The handler's task: every ``changed`` frame the reader queued, in order. A
        reconnect's resync emits the outage first: a frame of the new connection waits
        for the walk (the reader answers pings meanwhile), since a live post handled
        before the outage would start a turn whose cursor the outage then falls under,
        and would move the mark a walk cancelled by the next reconnect is retaken from.
        A frame of a connection that dropped meanwhile is not handled: the resync and
        the relist cover it, and handled late it would undo what the relist found."""
        while True:
            ws, frame = await self._frames.get()
            while self._resync is not None and not self._resync.done():  # again after a cancel-and-replace
                await asyncio.wait({self._resync})
            if ws is not self._ws:
                continue
            try:
                await self._on_frame(frame)
            except Exception:  # noqa: BLE001 - one bad frame must not end the connection
                logger.exception("websocket frame not handled: %r", frame.get("collection"))

    async def _listen(self) -> None:
        while self._running:
            try:
                async for raw in self._ws:
                    if not await self._dispatch(raw):
                        break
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

    async def _dispatch(self, raw: str | bytes) -> bool:
        """One frame of the listen loop; False when the connection is to be remade."""
        frame = _frame(raw)
        if frame is None:
            logger.warning("non-JSON websocket frame ignored")
            return True
        kind = frame.get("msg")
        if kind == "ping":
            await self._send({"msg": "pong"})
        elif kind == "changed":
            self._frames.put_nowait((self._ws, frame))
        elif kind == "nosub":
            # the server ended a subscription: the connection would receive nothing for
            # it, so it is remade
            logger.warning("%s: subscription ended by the server (%s); reconnecting", self.ws_url,
                           frame.get("error") or frame.get("id"))
            await self._close()
            return False
        # results (typing), updated, added: nothing to hand over
        return True

    async def _reconnect(self) -> None:
        delay = self.reconnect_delay
        last = ""
        while self._running:
            logger.info("reconnecting to %s in %.0fs", self.ws_url, delay)
            await asyncio.sleep(delay)
            try:
                if self._refresh is not None:
                    await self._refresh()  # the session first: a login here is what the resume then carries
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
                # One at a time: the walk a flapping connection left running is cancelled
                # (it emits nothing before its floor, and no frame moved its floors), the
                # new one reads from the same floors
                if self._resync is not None and not self._resync.done():
                    self._resync.cancel()
                self._resync = asyncio.create_task(self._on_reconnect(), name="rocketchat ddp resync")
            return


def _frame(raw: str | bytes) -> dict | None:
    """The frame as a dict, or None for what is not one."""
    try:
        frame = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return frame if isinstance(frame, dict) else None
