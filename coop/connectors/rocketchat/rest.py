"""The Rocket.Chat REST calls the connector makes, as one bot account. Written
against 8.5.1 (probed 2026-12-03), not lifted from the frozen gateway's client, whose
beliefs about history paging and ``rooms.info`` were wrong on 8.x. Errors are httpx's.

Auth is the credential's, and every call carries ``X-Auth-Token`` and ``X-User-Id``.
A password is exchanged for both by ``POST /login``, before the first call and
again when a call answers 401 (a session the server forgot); that call is then made
once more. A personal access token is the auth token as it is, and its user id comes
from ``POST /login {"resume": <token>}``, the one call made before the first; a 401
with a token is a dead token, raised. A login the server refuses is the last one
tried: every later call fails with :class:`~coop.connectors.base.PasswordRefused`
without a request (#227). The fix is the file and ``coop reload``, which logs a
refused bot in again. Not so a login refused
for the account rather than the password, deactivated or blocked for a while
(:data:`RETRIED_REFUSALS`). That one is raised as :class:`AccountRefused` and the next
login is tried as if it had not happened: by the websocket's reconnect at its backoff
(1 s doubling to 60 s), and by any REST call that draws a 401 meanwhile. The server
counts a deactivated account's failed logins toward its lockout, ten per user in five
minutes by default, and the first five minutes of the backoff alone make nine. Past
the tenth the server answers ``error-login-blocked-for-user``, which it does not
count and this client tries again too, so a reactivated account is back within the
block's five minutes. Read in Rocket.Chat ``develop`` on 2026-12-10, not probed on
8.5.1; the deactivated account's body was (the lab, the same day).

The server's rate limiter (on by default: 10 calls per endpoint, per user, per
minute, probed) answers a 429 with ``x-ratelimit-reset``, the epoch millisecond the
endpoint's window ends. A call so answered waits for that and is made again, and a
200 whose ``x-ratelimit-remaining`` is 0 schedules the same wait before the
endpoint's next call: a caller that arrives after a spent window waits for it
rather than drawing a 429; callers already waiting wake together, and those beyond
the next window's calls draw a 429 each and wait again. A startup that describes
many rooms is slow under the limiter, not broken; the operator raises the
endpoint's limit or turns the limiter off. An upload (``rooms.media``) is not made
again: its chunks are spent. ``verify=False`` skips the certificate check
(``verify_tls`` in the configuration).
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from ..base import AccountRefused, Credential, PasswordRefused
from .normalize import to_iso

logger = logging.getLogger(__name__)

# ``error`` of a refused ``POST /login`` that is the account's state, not the password.
# ``Accounts.validateLoginAttempt`` (``develop``, read 2026-12-10) throws the two blocks
# before it looks at the password and ``error-user-is-not-activated`` after the password
# passed. ``onLoginFailure`` records every failure but the user block as a failed
# attempt: a deactivated account's tries count, and so do an IP block's, which a retry
# a minute cannot sustain at fifty in five minutes.
RETRIED_REFUSALS = frozenset({"error-user-is-not-activated", "error-login-blocked-for-user", "error-login-blocked-for-ip"})

RATE_WAIT_MAX = 65.0  # seconds: one limiter window and a little, however far the header says
RATE_WAIT_TOTAL = 300.0  # seconds one call waits on the limiter in all before it gives up

HISTORY = {"c": "channels.history", "p": "groups.history", "d": "im.history"}
MEMBERS = {"c": "channels.members", "p": "groups.members", "d": "im.members"}

# the test seam for the limiter's waits: a unit test cannot sleep a minute
_sleep = asyncio.sleep


class RocketChatREST:
    def __init__(self, url: str, username: str, credential: Credential, timeout: float = 30.0,
                 transport: httpx.AsyncBaseTransport | None = None, verify: bool = True) -> None:
        self.url = url.rstrip("/")
        self.username = username
        self._credential = credential
        self._client = httpx.AsyncClient(base_url=f"{self.url}/api/v1", timeout=timeout, transport=transport,
                                         verify=verify)
        self._token = ""
        self.user_id = ""
        self._refused = ""  # a password's refusal, once: no login after that
        self._said = ""  # the account refusal last said at WARNING, until a login succeeds
        self._login_lock = asyncio.Lock()
        self._users: dict[str, dict] = {}  # by id
        self._not_before: dict[str, float] = {}  # endpoint -> loop time the limiter allows its next call
        self._rate_said: set[str] = set()
        if credential.token:
            self._use(credential.token, "")

    async def close(self) -> None:
        await self._client.aclose()

    # ── auth ────────────────────────────────────────────────────────────────

    @property
    def token(self) -> str:
        """The auth token in use: the personal access token, or the session's after a
        login. The websocket resumes with it at every (re)connect."""
        return self._token

    def _use(self, token: str, user_id: str) -> None:
        self._token = token
        self._client.headers["X-Auth-Token"] = token
        if user_id:
            self.user_id = user_id
            self._client.headers["X-User-Id"] = user_id

    async def login(self) -> dict:
        """``POST /login``: the password for a session token and the user id, or
        ``resume`` with the personal access token for its user id (probed on 8.5.1: the
        call takes a PAT; the token stays the auth token). Returns the ``me`` document."""
        with_password = bool(self._credential.password)
        body = {"user": self.username, "password": self._credential.password} if with_password \
            else {"resume": self._credential.token}
        r = await self._request("POST", "/login", json=body)
        if r.status_code in (401, 403):
            if not with_password:
                raise httpx.HTTPStatusError(f"POST /login: {r.status_code}: the token is dead: {r.text[:200]}",
                                            request=r.request, response=r)
            reason = _refusal_reason(r)
            if reason in RETRIED_REFUSALS:
                # said once per reason, DEBUG while it goes on: one a minute at the backoff
                logger.log(logging.DEBUG if reason == self._said else logging.WARNING,
                           "%s: the login was refused for the account, not the password (%s): tried again at "
                           "the next reconnect", self.username, reason)
                self._said = reason
                raise AccountRefused(f"POST /login: {r.status_code}: {reason}")
            self._refused = f"POST /login: {r.status_code}: {r.text[:200]}"
            logger.error("%s: the password was refused (%s); not logging in again — each failed login counts "
                         "toward the account's lockout. Fix password_file and `coop reload`", self.username, self._refused)
            raise PasswordRefused(self._refused)
        if r.status_code >= 400:  # the server's own trouble, the limiter included: not held against the password
            raise httpx.HTTPStatusError(f"POST /login: {r.status_code}: {r.text[:200]}", request=r.request, response=r)
        data = _body(r, "POST /login").get("data") or {}
        token, user_id = data.get("authToken"), data.get("userId")
        if not token or not user_id:
            raise httpx.DecodingError("POST /login: no authToken or userId in the answer", request=r.request)
        self._use(token if with_password else self._credential.token, user_id)
        self._said = ""  # the account is back: its next refusal is news again
        return data.get("me") or {}

    async def _login_unless_replaced(self, sent: str) -> None:
        """A login, unless another call already replaced the token ``sent`` was made with."""
        async with self._login_lock:
            if self._refused:
                raise PasswordRefused(self._refused)
            if self.user_id and not self._credential.password:
                return  # a token's identity is known, and a token is never renewed
            if self._token == sent:
                if self.user_id:
                    logger.warning("%s: the session token was refused; logging in again (the websocket keeps the "
                                   "old session until it next reconnects)", self.username)
                await self.login()

    async def check_session(self) -> None:
        """For the socket before it reconnects: a session the server has forgotten is
        renewed here (a password), or found dead here (a token: the 401 is raised), so
        the resume that follows carries a live token."""
        await self.me()

    @property
    def refused(self) -> str:
        """The refusal that ended logins on this connection, or ``""`` (for ``coop status``)."""
        return self._refused

    # ── requests ────────────────────────────────────────────────────────────

    async def _request(self, method: str, path: str, again: bool = True, **kw) -> httpx.Response:
        """One request, paced by the limiter: a wait the endpoint already owes is taken
        first; a 429 is waited out and the request made again while ``again``."""
        endpoint = str(httpx.URL(path).path).strip("/").split("/", 1)[0]  # ``rooms.media`` of ``/rooms.media/{rid}``
        loop = asyncio.get_running_loop()
        waited = 0.0
        while True:
            due = self._not_before.get(endpoint, 0.0) - loop.time()
            if due > 0:
                await _sleep(due)
                waited += due
            r = await self._client.request(method, path, **kw)
            reset = _reset_in(r)
            if r.status_code == 429 or r.headers.get("x-ratelimit-remaining") == "0":
                self._not_before[endpoint] = loop.time() + (60.0 if reset is None else reset)
            if r.status_code != 429 or not again or waited >= RATE_WAIT_TOTAL:
                return r
            if endpoint not in self._rate_said:
                logger.warning("%s: %s is rate limited by the server (%s); waiting for the window — raise the "
                               "endpoint's limit or turn API_Enable_Rate_Limiter off if this repeats",
                               self.username, endpoint, r.text[:120])
                self._rate_said.add(endpoint)

    async def _json(self, method: str, path: str, **kw) -> Any:
        if self._refused:  # before any request: the dead session's token would only draw a 401
            raise PasswordRefused(self._refused)
        if not self.user_id:
            await self._login_unless_replaced(self._token)
        sent = self._token
        r = await self._request(method, path, **kw)
        if r.status_code == 401 and self._credential.password:
            await self._login_unless_replaced(sent)
            r = await self._request(method, path, **kw)
        r.raise_for_status()
        return _body(r, f"{method} {path}")

    def _transfer(self, timeout: float | None) -> httpx.Timeout | httpx.USE_CLIENT_DEFAULT.__class__:
        if timeout is None:
            return httpx.USE_CLIENT_DEFAULT
        return httpx.Timeout(self._client.timeout.connect, read=timeout, write=timeout, pool=self._client.timeout.pool)

    # ── the server ──────────────────────────────────────────────────────────

    async def info(self) -> dict:
        """``GET /api/info``, answered without a login (probed on 8.5.1: ``version`` is
        ``major.minor`` to anyone)."""
        r = await self._request("GET", f"{self.url}/api/info")
        r.raise_for_status()
        return _body(r, "GET /api/info")

    async def me(self) -> dict:
        return await self._json("GET", "/me")

    # ── users ───────────────────────────────────────────────────────────────

    async def users(self, user_ids: list[str]) -> list[dict]:
        """The user documents, with ``type`` (the bot hint: ``rocket.cat`` is ``type:
        bot``), cached, one ``users.info`` per id not seen yet. ``users.list`` is not
        used: for an account without the admin's permissions 8.5.1 ignores its
        ``query`` and ``fields`` and answers the whole directory (probed). An id the
        server does not know (``400 User not found``: a deleted account whose messages
        were kept) is remembered as a miss, asked once."""
        for uid in sorted({u for u in user_ids if u and u not in self._users}):
            try:
                found = await self._json("GET", "/users.info", params={"userId": uid})
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (400, 404):
                    raise
                found = {}
            user = found.get("user")
            self._users[uid] = user if isinstance(user, dict) and user.get("_id") else {}
        return [self._users[u] for u in user_ids if self._users.get(u)]

    async def user(self, user_id: str) -> dict:
        found = await self.users([user_id])
        return found[0] if found else {}

    # ── rooms ───────────────────────────────────────────────────────────────

    async def rooms(self) -> list[dict]:
        """Every room the account is in (``rooms.get``: ``c``, ``p`` and ``d``, with
        ``archived`` and a direct room's ``usernames``), in one call."""
        return (await self._json("GET", "/rooms.get")).get("update") or []

    async def subscription(self, room_id: str) -> dict:
        """The account's subscription to the room: ``t``, ``name``, ``fname``,
        ``archived``. Answered for an archived room, which ``rooms.info`` refuses."""
        found = (await self._json("GET", "/subscriptions.getOne", params={"roomId": room_id})).get("subscription")
        if not isinstance(found, dict):
            raise LookupError(f"no subscription to room {room_id}")
        return found

    async def room_info(self, room_id: str) -> dict:
        """``rooms.info``: a direct room's ``usernames``, which the subscription lacks."""
        return (await self._json("GET", "/rooms.info", params={"roomId": room_id})).get("room") or {}

    async def members(self, room_id: str, kind: str) -> list[dict]:
        rows: list[dict] = []
        while True:
            page = await self._json("GET", f"/{MEMBERS[kind]}", params={"roomId": room_id, "count": 100,
                                                                        "offset": len(rows)})
            found = [m for m in page.get("members") or [] if isinstance(m, dict) and m.get("_id")]
            rows += found
            if not found or len(rows) >= int(page.get("total") or 0):
                return rows

    # ── messages ────────────────────────────────────────────────────────────

    async def history(self, room_id: str, kind: str, latest: int | None = None, count: int = 60) -> list[dict]:
        """One page, newest first, of the messages at or before ``latest`` (epoch ms;
        the newest otherwise), thread replies included — the endpoint leaves them out
        unless ``showThreadMessages`` is asked for (8.5.1). The endpoint is the room
        kind's; ``oldest`` is not used: on 8.5.1 it bounds the page but the page still
        hugs the newest end."""
        params: dict[str, Any] = {"roomId": room_id, "count": count, "unreads": "false", "showThreadMessages": "true"}
        if latest is not None:
            params["latest"] = to_iso(latest)
            params["inclusive"] = "true"
        return (await self._json("GET", f"/{HISTORY[kind]}", params=params)).get("messages") or []

    async def message(self, msg_id: str) -> dict:
        """One message by id (``chat.getMessage``); 400 for one it does not have. A
        deleted one is gone unless it was a thread's root or ``Message_ShowDeletedStatus``
        is on: then it stays, ``t: 'rm'`` and its text emptied (``deleteMessage.ts``)."""
        return (await self._json("GET", "/chat.getMessage", params={"msgId": msg_id})).get("message") or {}

    async def post_message(self, room_id: str, text: str, tmid: str | None = None) -> dict:
        payload: dict[str, Any] = {"roomId": room_id, "text": text}
        if tmid:
            payload["tmid"] = tmid
        return (await self._json("POST", "/chat.postMessage", json=payload)).get("message") or {}

    async def upload(self, room_id: str, name: str, content_type: str, size: int, chunks: AsyncIterator[bytes],
                     timeout: float | None = None) -> str:
        """``rooms.media/{rid}``: the file as the one part of a multipart body, streamed,
        for the file id a ``confirm`` then posts (8.x; the one-call ``rooms.upload`` of
        earlier versions is not spoken). ``timeout`` is how long to wait for the server
        between two chunks and for its answer after the last."""
        if self._refused:  # before the body is streamed: it could not be sent again
            raise PasswordRefused(self._refused)
        if not self.user_id:
            await self._login_unless_replaced(self._token)
        sent = self._token
        content_type_header, length, body = _multipart(name, content_type or "application/octet-stream", size, chunks)
        r = await self._request("POST", f"/rooms.media/{room_id}", again=False, content=body,
                                headers={"Content-Type": content_type_header, "Content-Length": str(length)},
                                timeout=self._transfer(timeout))
        if r.status_code == 401 and self._credential.password:
            await self._login_unless_replaced(sent)  # for the next call: these chunks are spent
        r.raise_for_status()
        file_id = (_body(r, "POST /rooms.media").get("file") or {}).get("_id")
        if not file_id:
            raise httpx.DecodingError("POST /rooms.media: no file._id in the answer", request=r.request)
        return str(file_id)

    async def confirm(self, room_id: str, file_id: str, msg: str, tmid: str | None = None) -> dict:
        """``rooms.mediaConfirm``: the uploaded file into the room as one message, with
        ``msg`` as its text (probed on 8.5.1: ``msg`` and ``tmid`` are taken)."""
        payload: dict[str, Any] = {"msg": msg}
        if tmid:
            payload["tmid"] = tmid
        return (await self._json("POST", f"/rooms.mediaConfirm/{room_id}/{file_id}", json=payload)).get("message") or {}

    def stream_file(self, file_id: str, timeout: float | None = None):
        """``async with`` for the file's response, its body read as a stream. The path
        needs a name segment after the id (``/file-upload/<id>`` alone is 404 on 8.5.1)
        and the auth headers (403 without)."""
        if self._refused:
            raise PasswordRefused(self._refused)
        return self._client.stream("GET", f"{self.url}/file-upload/{file_id}/file", timeout=self._transfer(timeout))


def _refusal_reason(r: httpx.Response) -> str:
    """The ``error`` of a refused login's body, ``""`` when the body is not that JSON."""
    try:
        body = r.json() if r.content else {}
    except ValueError:
        return ""
    return str(body.get("error") or "") if isinstance(body, dict) else ""


def _body(r: httpx.Response, what: str) -> dict:
    try:
        body = r.json() if r.content else {}
    except ValueError as exc:  # a 200 that is not JSON (a proxy's page): the platform did not answer
        raise httpx.DecodingError(f"{what}: not JSON: {exc}", request=r.request) from exc
    return body if isinstance(body, dict) else {}


def _reset_in(r: httpx.Response) -> float | None:
    """Seconds until the endpoint's window ends, from ``x-ratelimit-reset`` (an epoch
    millisecond), bounded: a skewed server clock must not become a long sleep."""
    raw = r.headers.get("x-ratelimit-reset")
    if not raw or not raw.isdigit():
        return None
    return min(max(int(raw) / 1000 - time.time(), 1.0), RATE_WAIT_MAX)


def _multipart(name: str, content_type: str, size: int, chunks: AsyncIterator[bytes]):
    """A ``multipart/form-data`` body with the one ``file`` part, as a stream with a
    known length: the header, the chunks as they come, the closing boundary."""
    boundary = secrets.token_hex(16)
    filename = name.replace("\\", "\\\\").replace('"', "%22").replace("\r", "").replace("\n", "")
    content_type = content_type.replace("\r", "").replace("\n", "")  # a line break here would end the part's headers
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {content_type}\r\n\r\n").encode()
    tail = f"\r\n--{boundary}--\r\n".encode()

    async def body() -> AsyncIterator[bytes]:
        yield head
        async for chunk in chunks:
            yield chunk
        yield tail

    return f"multipart/form-data; boundary={boundary}", len(head) + size + len(tail), body()
