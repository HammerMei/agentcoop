"""The Mattermost v4 REST calls the connector makes, as one bot account. Lifted from
the frozen gateway's client and cut to what the room core needs. Errors are httpx's.

Auth is the credential's. A bearer token (a bot access token or a personal access
token) is used as it is: no login call. A password is exchanged for a session token
by ``POST /users/login`` (the token comes back in the ``Token`` response header, a
Mattermost quirk) before the first JSON call, and again when a call answers 401, since
a session expires; that call is then made once more. A file upload answered 401
renews the session too but is not repeated: its chunks cannot be sent again, so that
call fails and the next one works. A download's 401 is left to the next JSON call.
A login the server refuses (the password changed on the server, not in the file) is
the last one tried: every later call fails with :class:`PasswordRefused` without a
request, since each failed login counts toward Mattermost's lockout (#227). The fix
is the file and ``coop reload``, which logs a refused bot in again. Not so a
login refused because the account is deactivated (:data:`RETRIED_REFUSALS`). The
server refuses that before it looks at the password and counts nothing, so it is
raised as :class:`AccountRefused` and the next login is tried as if it had not
happened: by the websocket's reconnect at its backoff, and by any REST call that draws
a 401 meanwhile. Read in Mattermost ``master`` on 2026-12-10, not probed on 11.7.0.
``verify=False`` skips the certificate check (``verify_tls`` in the configuration),
for a lab's self-signed certificate.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from ..base import AccountRefused, Credential, PasswordRefused

# ``id`` of a refused ``POST /users/login`` that is the account's state, not the password:
# ``checkUserNotDisabled`` answers it in the preflight, before the password is compared
# and before the failed-attempt counter is touched (master, read 2026-12-10).
RETRIED_REFUSALS = frozenset({"api.user.login.inactive.app_error"})

logger = logging.getLogger(__name__)


class MattermostREST:
    def __init__(self, url: str, username: str, credential: Credential, timeout: float = 30.0,
                 transport: httpx.AsyncBaseTransport | None = None, verify: bool = True) -> None:
        self.url = url.rstrip("/")
        self.username = username
        self._credential = credential
        self._client = httpx.AsyncClient(base_url=f"{self.url}/api/v4", timeout=timeout, transport=transport,
                                         verify=verify)
        self._token = ""
        self._refused = ""  # the refusal's text once a login was refused; no login after that
        self._said = ""  # the account refusal last said at WARNING, until a login succeeds
        if credential.token:
            self._use(credential.token)
        self._login_lock = asyncio.Lock()
        self._users: dict[str, dict] = {}  # by id

    async def close(self) -> None:
        await self._client.aclose()

    # ── auth ────────────────────────────────────────────────────────────────

    @property
    def token(self) -> str:
        """The bearer token in use: the configured one, or the session's after a login.
        The websocket reads it at every (re)connect."""
        return self._token

    def _use(self, token: str) -> None:
        self._token = token
        self._client.headers["Authorization"] = f"Bearer {token}"

    async def login(self) -> None:
        """``POST /users/login`` with the password; the session token in the ``Token``
        header becomes the bearer."""
        r = await self._client.post("/users/login", json={"login_id": self.username,
                                                          "password": self._credential.password})
        if r.status_code in (401, 403):  # the body says whether the password is wrong or the account locked
            reason = _refusal_reason(r)
            if reason in RETRIED_REFUSALS:
                # said once per reason, DEBUG while it goes on: one a minute at the backoff
                logger.log(logging.DEBUG if reason == self._said else logging.WARNING,
                           "%s: the login was refused for the account, not the password (%s): tried again at "
                           "the next reconnect", self.username, reason)
                self._said = reason
                raise AccountRefused(f"POST /users/login: {r.status_code}: {reason}")
            self._refused = f"POST /users/login: {r.status_code}: {r.text[:200]}"
            logger.error("%s: the password was refused (%s); not logging in again — each failed login counts "
                         "toward the account's lockout. Fix password_file and `coop reload`", self.username, self._refused)
            raise PasswordRefused(self._refused)
        if r.status_code >= 400:  # the server's own trouble: not held against the password
            raise httpx.HTTPStatusError(f"POST /users/login: {r.status_code}: {r.text[:200]}", request=r.request,
                                        response=r)
        token = r.headers.get("Token", "")
        if not token:
            raise httpx.DecodingError("POST /users/login: no Token header in the answer", request=r.request)
        self._use(token)
        self._said = ""  # the account is back: its next refusal is news again

    async def _login_unless_replaced(self, sent: str) -> None:
        """A login, unless another call already replaced the token ``sent`` was made with."""
        async with self._login_lock:
            if self._refused:
                raise PasswordRefused(self._refused)
            if self._token == sent:
                if sent:
                    logger.warning("%s: the session token was refused; logging in again (the websocket keeps the "
                                   "old session until it next reconnects)", self.username)
                await self.login()

    async def check_session(self) -> None:
        """For the socket before it reconnects: a session the server has forgotten is
        renewed here (a password), or found dead here (a token: the 401 is raised), so
        the challenge that follows carries a live token."""
        await self.me()

    @property
    def refused(self) -> str:
        """The refusal that ended logins on this connection, or ``""`` (for ``coop status``)."""
        return self._refused

    async def _json(self, method: str, path: str, **kw) -> Any:
        if self._refused:  # before any request: the dead session's token would only draw a 401
            raise PasswordRefused(self._refused)
        if self._credential.password and not self._token:
            await self._login_unless_replaced("")
        sent = self._token
        r = await self._client.request(method, path, **kw)
        if r.status_code == 401 and self._credential.password:
            await self._login_unless_replaced(sent)
            r = await self._client.request(method, path, **kw)
        r.raise_for_status()
        try:
            return r.json() if r.content else {}
        except ValueError as exc:  # a 200 that is not JSON (a proxy's page): the platform did not answer
            raise httpx.DecodingError(f"{method} {path}: not JSON: {exc}", request=r.request) from exc

    # ── identity ────────────────────────────────────────────────────────────

    async def me(self) -> dict:
        return await self._json("GET", "/users/me")

    async def my_teams(self) -> list[dict]:
        """``/users/me/teams`` rather than ``/teams/name/{name}``: a non-admin account
        gets 403 from the latter whatever its membership."""
        return await self._json("GET", "/users/me/teams")

    async def user(self, user_id: str) -> dict:
        """A user by id, cached: posts and events carry ids, the core wants usernames."""
        found = self._users.get(user_id)
        if found is None:
            found = self._users[user_id] = await self._json("GET", f"/users/{user_id}")
        return found

    async def users(self, user_ids: list[str], fresh: bool = False) -> list[dict]:
        """The user documents, cached; ``fresh`` fetches them again (one call for all),
        for a member refresh that must see an edited display name or nickname."""
        missing = list(user_ids) if fresh else [u for u in user_ids if u not in self._users]
        if missing:
            for user in await self._json("POST", "/users/ids", json=missing):
                self._users[user["id"]] = user
        return [self._users[u] for u in user_ids if u in self._users]

    # ── rooms ───────────────────────────────────────────────────────────────

    async def my_channels(self, user_id: str) -> list[dict]:
        """Every channel the account is a member of, across teams: the one membership
        probe that is unambiguous with the bot's own token."""
        return await self._json("GET", f"/users/{user_id}/channels")

    async def channel(self, channel_id: str) -> dict:
        return await self._json("GET", f"/channels/{channel_id}")

    async def channel_member_ids(self, channel_id: str) -> list[str]:
        found: list[str] = []
        page = 0
        while True:
            members = await self._json("GET", f"/channels/{channel_id}/members", params={"page": page, "per_page": 200})
            ids = [m["user_id"] for m in members if isinstance(m, dict) and m.get("user_id")]
            if not ids or set(ids) <= set(found):  # a short last page, or a server that ignores ``page``
                return found + [i for i in ids if i not in found]
            found += ids
            if len(members) < 200:
                return found
            page += 1

    # ── posts ───────────────────────────────────────────────────────────────

    async def posts(self, channel_id: str, before: str | None = None, after: str | None = None,
                    per_page: int = 60) -> dict:
        """One page, ``order`` newest first; ``before``/``after`` are post ids, and the
        server pages by them (probed on 11.x: complete and strictly ordered)."""
        params: dict[str, Any] = {"per_page": per_page}
        if before is not None:
            params["before"] = before
        if after is not None:
            params["after"] = after
        return await self._json("GET", f"/channels/{channel_id}/posts", params=params)

    async def post(self, post_id: str) -> dict:
        """One post by id; a 404 for a deleted one (``include_deleted`` is the system
        admin's), a 403 for one the account may not read."""
        return await self._json("GET", f"/posts/{post_id}")

    async def create_post(self, channel_id: str, message: str, root_id: str | None = None,
                          file_ids: tuple[str, ...] = ()) -> dict:
        payload: dict[str, Any] = {"channel_id": channel_id, "message": message}
        if root_id:
            payload["root_id"] = root_id
        if file_ids:
            payload["file_ids"] = list(file_ids)
        return await self._json("POST", "/posts", json=payload)

    async def upload(self, channel_id: str, name: str, content_type: str, size: int,
                     chunks: AsyncIterator[bytes], timeout: float | None = None) -> dict:
        """One file as the request body, streamed (``channel_id`` and ``filename`` as
        query parameters, the simple form of ``POST /files``); the ``file_infos`` entry
        the server answers with, whose ``id`` a post then carries. ``timeout`` is how
        long to wait for the server between two chunks and for its answer after the
        last; the client's default otherwise."""
        headers = {"Content-Type": content_type or "application/octet-stream", "Content-Length": str(size)}
        if self._refused:  # before the body is streamed: it could not be sent again
            raise PasswordRefused(self._refused)
        sent = self._token
        r = await self._client.post("/files", params={"channel_id": channel_id, "filename": name},
                                    content=chunks, headers=headers, timeout=self._transfer(timeout))
        if r.status_code == 401 and self._credential.password:
            await self._login_unless_replaced(sent)  # for the next call: these chunks are spent
        r.raise_for_status()
        try:
            infos = r.json().get("file_infos") or []
        except ValueError as exc:  # a 2xx that is not JSON (a proxy's page), as ``_json`` treats it
            raise httpx.DecodingError(f"POST /files: not JSON: {exc}", request=r.request) from exc
        if not infos:
            raise httpx.DecodingError("POST /files: no file_infos in the answer", request=r.request)
        return infos[0]

    def stream_file(self, file_id: str, timeout: float | None = None):
        """``async with`` for the file's response, its body read as a stream; ``timeout``
        as for :meth:`upload`."""
        if self._refused:  # at the call, before the ``async with``: no request with the dead token
            raise PasswordRefused(self._refused)
        return self._client.stream("GET", f"/files/{file_id}", timeout=self._transfer(timeout))

    def _transfer(self, timeout: float | None) -> httpx.Timeout | httpx.USE_CLIENT_DEFAULT.__class__:
        """The client's connect and pool timeouts, with the read and write ones a file
        transfer needs."""
        if timeout is None:
            return httpx.USE_CLIENT_DEFAULT
        return httpx.Timeout(self._client.timeout.connect, read=timeout, write=timeout, pool=self._client.timeout.pool)


def _refusal_reason(r: httpx.Response) -> str:
    """The ``id`` of a refused login's body, ``""`` when the body is not that JSON."""
    try:
        body = r.json() if r.content else {}
    except ValueError:
        return ""
    return str(body.get("id") or "") if isinstance(body, dict) else ""
