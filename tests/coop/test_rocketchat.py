"""The Rocket.Chat connector against a Rocket.Chat in memory: the endpoints the
connector calls, served by an httpx transport, and a DDP stand-in the test feeds
frames to. The server's shapes are the ones the docker probe recorded on 8.5.1:
newest-first history pages that ``latest`` bounds inclusively and ``oldest`` does
not page, ISO ``ts`` over REST and ``{"$date": ms}`` on the stream, a 400 from the
wrong kind's history endpoint, the parent message sent again on a thread reply, a
per-endpoint limiter of ten calls a minute, ``type: bot`` only on real bot accounts
and ``roles`` shown to nobody but an admin, ``users.list`` answering the whole
directory whatever its ``query``.

The fake is local to this suite (CLAUDE.md's exception): it is this platform's
wire shapes, which no other suite shares, as ``test_mattermost`` keeps its own.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import websockets
import yaml

from coop.config import parse
from coop.connectors.base import AccountRefused, Credential, Membership, PasswordRefused, Posted
from coop.connectors.rocketchat import connector as connector_module
from coop.connectors.rocketchat import ddp as ddp_module
from coop.connectors.rocketchat import rest as rest_module
from coop.connectors.rocketchat.connector import RocketChatConnector
from coop.connectors.rocketchat.ddp import LoginRefused, RocketChatDDP
from coop.connectors.rocketchat.normalize import normalize, to_iso, to_ms
from coop.connectors.rocketchat.rest import _refusal_reason
from coop.room.model import Upload
from coop.room.platform import PlatformError, RefusedAttachment, RefusedPost
from coop.room.roster import Roster

SERVER = parse(yaml.safe_load("""
servers:
  lab:
    type: rocketchat
    url: https://rc.example
    owners: [glin]
    bots:
      laomei:  {username: laomei_bot, password_file: a.pw}
      wavebro: {username: wavebro_bot, token_file: b.tok}
      muse:    {username: muse}
agents:
  laomei:  {type: remote, token_file: a.agent}
  wavebro: {type: remote, token_file: b.agent}
"""), Path("/srv")).servers["lab"]

ROSTER = Roster(("laomei_bot", "wavebro_bot", "muse"), {"laomei_bot": frozenset({"glin"}), "wavebro_bot": frozenset({"glin"}),
                                                       "muse": frozenset()}, frozenset())

LIMIT_WINDOW_MS = 60_000


class FakeRocketChat:
    """Users, rooms, memberships and messages, behind the endpoints the connector calls."""

    def __init__(self) -> None:
        self.version: str | None = "8.5"
        self.users: dict[str, dict] = {}
        self.pats: dict[str, str] = {}  # personal access token -> user id
        self.passwords: dict[str, str] = {}  # username -> password
        self.sessions: dict[str, str] = {}  # session token -> user id
        self.inactive: set[str] = set()  # usernames whose login the server refuses as not activated
        self.blocked: set[str] = set()  # usernames whose login is temporarily blocked (too many failures)
        self.blocked_ip: set[str] = set()  # usernames the server answers "blocked for IP" (by username here, for the test's seam)
        self.logins = 0  # successful, with a password
        self.resumes = 0  # ``/login {resume}``
        self.requests = 0
        self.calls: list[str] = []  # the endpoints, in order
        self.login_failure: int | None = None  # a status ``POST /login`` answers with instead
        self.rooms: dict[str, dict] = {}
        self.members: dict[str, list[str]] = {}  # room id -> user ids
        self.messages: dict[str, list[dict]] = {}
        self.files: dict[str, bytes] = {}
        self.uploads: list[dict] = []  # what ``rooms.media`` received
        self.refuse_posts = False
        self.refuse_after: int | None = None  # confirms after this many answer 503
        self.refuse_files = False
        self.failure: Exception | None = None
        self.html = False
        self.limit: int | None = None  # the limiter: calls per endpoint per user per window
        self.limit_headers = True  # the ``x-ratelimit-*`` headers on a 200; off, only the 429 says anything
        self._hits: dict[tuple[str, str], list[float]] = {}
        self._ms = 1_700_000_000_000
        self._n = 0
        self.sockets: list[FakeDDP] = []

    # ── fixtures ────────────────────────────────────────────────────────────

    def user(self, username: str, kind: str = "user", roles: tuple[str, ...] = ("user",), pat: str | None = None) -> str:
        uid = f"u{len(self.users) + 1:02d}"
        self.users[uid] = {"_id": uid, "username": username, "name": username.title(), "type": kind, "roles": list(roles)}
        if pat:
            self.pats[pat] = uid
        return uid

    def room(self, name: str, kind: str = "c", members: list[str] = (), archived: bool = False) -> str:
        rid = f"r{len(self.rooms) + 1:02d}"
        room = {"_id": rid, "t": kind, "msgs": 0}
        if kind == "d":
            room["usernames"] = [self.users[u]["username"] for u in members]
        else:
            room["name"] = room["fname"] = name
        if archived:
            room["archived"] = True
        self.rooms[rid] = room
        self.members[rid] = list(members)
        self.messages[rid] = []
        return rid

    def message(self, room_id: str, user_id: str, text: str, tmid: str = "", files=(), kind: str = "", ms: int | None = None) -> dict:
        """A message as REST hands it out: ISO ``ts``. The stream's copy is :meth:`ddp_copy`."""
        self._n += 1
        if ms is None:
            self._ms += 7
            ms = self._ms
        else:
            self._ms = max(self._ms, ms)
        user = self.users[user_id]
        msg = {"_id": f"m{self._n:03d}", "rid": room_id, "msg": text, "ts": to_iso(ms),
               "u": {"_id": user_id, "username": user["username"], "name": user["name"]}, "_updatedAt": to_iso(ms + 20),
               "mentions": [], "channels": [], "urls": []}
        if tmid:
            msg["tmid"] = tmid
        if kind:
            msg["t"] = kind
        if files:
            msg["files"] = [{"_id": f["_id"], "name": f["name"], "type": "text/plain", "size": f.get("size", 5)} for f in files]
            msg["file"] = msg["files"][0]
        self.messages[room_id].append(msg)
        self.rooms[room_id]["msgs"] += 1
        return msg

    @staticmethod
    def ddp_copy(msg: dict) -> dict:
        """The same message on the stream: ``ts`` and ``_updatedAt`` as ``{"$date": ms}``."""
        copy = dict(msg)
        for key in ("ts", "_updatedAt"):
            copy[key] = {"$date": to_ms(msg[key])}
        return copy

    async def deliver(self, msg: dict, participant: bool = True) -> None:
        """What the server streams: every member's socket gets the ``changed`` frame (a
        public room's, every socket, with ``roomParticipant`` saying which)."""
        room = self.rooms[msg["rid"]]
        for sock in self.sockets:
            member = sock.user_id in self.members[msg["rid"]]
            if member or (room["t"] == "c" and not participant):
                await sock.feed({"msg": "changed", "collection": "stream-room-messages", "id": "id",
                                 "fields": {"eventName": "__my_messages__",
                                            "args": [self.ddp_copy(msg), {"roomParticipant": member, "roomType": room["t"],
                                                                          "roomName": room.get("name", "")}]}})

    async def reply(self, room_id: str, user_id: str, text: str, tmid: str) -> dict:
        """A thread reply, and what 8.5.1 streams with it: the parent, sent again."""
        parent = next(m for m in self.messages[room_id] if m["_id"] == tmid)
        msg = self.message(room_id, user_id, text, tmid=tmid)
        await self.deliver({**parent, "tcount": 1, "_updatedAt": to_iso(self._ms + 20)})
        await self.deliver(msg)
        return msg

    async def subscribe(self, user_id: str, room_id: str, change: str = "inserted") -> None:
        room = self.rooms[room_id]
        if change == "inserted" and user_id not in self.members[room_id]:
            self.members[room_id].append(user_id)
        if change == "removed":
            self.members[room_id] = [u for u in self.members[room_id] if u != user_id]
        sub = {"_id": f"s-{room_id}-{user_id}", "rid": room_id, "t": room["t"], "name": room.get("name", ""),
               "fname": room.get("fname", ""), "open": True, "u": {"_id": user_id}}
        for sock in self.sockets:
            if sock.user_id == user_id:
                await sock.feed({"msg": "changed", "collection": "stream-notify-user", "id": "id",
                                 "fields": {"eventName": f"{user_id}/subscriptions-changed", "args": [change, sub]}})

    def expire_sessions(self) -> None:
        self.sessions.clear()

    # ── the transport ───────────────────────────────────────────────────────

    async def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        await asyncio.sleep(0)  # concurrent requests interleave, as on a network
        if self.failure is not None:
            raise self.failure
        if self.html:
            return httpx.Response(200, text="<html>sign in</html>")
        path = request.url.path
        if path == "/api/info":
            return httpx.Response(200, json={"version": self.version} if self.version else {"success": True})
        if path.startswith("/file-upload/"):
            return self._download(request, path)
        endpoint = path.removeprefix("/api/v1/").split("/", 1)[0]
        self.calls.append(endpoint)
        if endpoint == "login":
            return self._login(request)
        me = self.pats.get(request.headers.get("X-Auth-Token", "")) or self.sessions.get(request.headers.get("X-Auth-Token", ""))
        if me is None or request.headers.get("X-User-Id") != me:
            return httpx.Response(401, json={"status": "error", "message": "You must be logged in to do this."})
        limited = self._limited(me, endpoint)
        if limited is not None:
            return limited
        query = parse_qs(urlparse(str(request.url)).query)
        body = json.loads(request.content) if request.content and request.headers.get("Content-Type", "").startswith("application/json") else {}
        return self._api(request, endpoint, path, me, query, body)

    def _limited(self, me: str, endpoint: str) -> httpx.Response | None:
        if self.limit is None:
            return None
        now = time.time()
        hits = self._hits.setdefault((me, endpoint), [])
        hits[:] = [h for h in hits if h > now - LIMIT_WINDOW_MS / 1000]
        reset = int((hits[0] if hits else now) * 1000) + LIMIT_WINDOW_MS
        if len(hits) >= self.limit:
            wait = max(reset // 1000 - int(now), 1)
            return httpx.Response(429, json={"success": False, "error": f"Error, too many requests. Please slow down. You "
                                                                        f"must wait {wait} seconds before trying this endpoint again. [error-too-many-requests]"},
                                  headers={"x-ratelimit-limit": str(self.limit), "x-ratelimit-remaining": "0",
                                           "x-ratelimit-reset": str(reset)})
        hits.append(now)
        self._rate_headers = {"x-ratelimit-limit": str(self.limit), "x-ratelimit-remaining": str(self.limit - len(hits)),
                              "x-ratelimit-reset": str(reset)}
        return None

    @staticmethod
    def _public(user: dict) -> dict:
        """What another account sees of a user: no ``roles`` (8.5.1)."""
        return {k: v for k, v in user.items() if k != "roles"}

    def _ok(self, payload: dict) -> httpx.Response:
        headers = getattr(self, "_rate_headers", None) if self.limit is not None and self.limit_headers else None
        return httpx.Response(200, json={**payload, "success": True}, headers=headers or {})

    def _login(self, request: httpx.Request) -> httpx.Response:
        if self.login_failure is not None:
            return httpx.Response(self.login_failure, json={"status": "error", "message": "trouble"})
        body = json.loads(request.content)
        if "resume" in body:
            uid = self.pats.get(body["resume"]) or self.sessions.get(body["resume"])
            if uid is None:
                return httpx.Response(401, json={"status": "error", "message": "Unauthorized"})
            self.resumes += 1
            return self._session(uid, body["resume"])
        uid = next((u for u, d in self.users.items() if d["username"] == body.get("user")), None)
        if uid is None or self.passwords.get(body.get("user")) != body.get("password"):
            return httpx.Response(401, json={"status": "error", "message": "Unauthorized"})
        if body["user"] in self.blocked_ip:  # ``Accounts.validateLoginAttempt``'s refusals; the two blocks come before the password
            return httpx.Response(401, json={"success": False, "error": "error-login-blocked-for-ip", "status": "error",
                                             "details": {"function": "Accounts.validateLoginAttempt"},
                                             "message": "Login has been temporarily blocked For IP [error-login-blocked-for-ip]"})
        if body["user"] in self.blocked:
            return httpx.Response(401, json={"success": False, "error": "error-login-blocked-for-user", "status": "error",
                                             "details": {"function": "Accounts.validateLoginAttempt"},
                                             "message": "Login has been temporarily blocked For User [error-login-blocked-for-user]"})
        if body["user"] in self.inactive:  # the body a deactivated account drew on 8.5.1 (the lab, 2026-12-10)
            return httpx.Response(401, json={"success": False, "error": "error-user-is-not-activated", "status": "error",
                                             "details": {"function": "Accounts.validateLoginAttempt"},
                                             "message": "User is not activated [error-user-is-not-activated]"})
        self.logins += 1
        token = f"sess-{self.logins}"
        self.sessions[token] = uid
        return self._session(uid, token)

    def _session(self, uid: str, token: str) -> httpx.Response:
        return httpx.Response(200, json={"status": "success", "data": {"userId": uid, "authToken": token, "me": self.users[uid]}})

    def _download(self, request: httpx.Request, path: str) -> httpx.Response:
        if request.headers.get("X-Auth-Token", "") not in self.pats and request.headers.get("X-Auth-Token", "") not in self.sessions:
            return httpx.Response(403, text="forbidden")
        parts = path.split("/")
        if len(parts) < 4:  # ``/file-upload/<id>`` alone: the server wants a name segment
            return httpx.Response(404, text="not found")
        data = self.files.get(parts[2])
        return httpx.Response(404, text="not found") if data is None else httpx.Response(200, content=data)

    def _api(self, request: httpx.Request, endpoint: str, path: str, me: str, query: dict, body: dict) -> httpx.Response:  # noqa: C901
        if endpoint == "me":
            return self._ok(self.users[me])
        if endpoint == "rooms.get":
            return self._ok({"update": [self.rooms[r] for r, members in self.members.items() if me in members], "remove": []})
        if endpoint == "subscriptions.getOne":
            rid = query["roomId"][0]
            if me not in self.members.get(rid, []):
                return self._ok({"subscription": None})
            room = self.rooms[rid]
            sub = {"_id": f"s-{rid}-{me}", "rid": rid, "t": room["t"], "name": room.get("name", ""), "fname": room.get("fname", ""),
                   "open": not room.get("archived")}
            if room.get("archived"):
                sub["archived"] = True
            if room["t"] == "d":  # a DM's subscription is named for the counterpart
                sub["name"] = next((u for u in room["usernames"] if u != self.users[me]["username"]), "")
            return self._ok({"subscription": sub})
        if endpoint == "rooms.info":
            rid = query["roomId"][0]
            if me not in self.members.get(rid, []):
                return httpx.Response(400, json={"success": False, "error": "not-allowed", "errorType": "Not Allowed"})
            if self.rooms[rid].get("archived"):
                return httpx.Response(400, json={"success": False, "error": "archived [error-room-archived]"})
            return self._ok({"room": self.rooms[rid]})
        if endpoint in ("channels.members", "groups.members", "im.members"):
            rid = query["roomId"][0]
            if self.rooms[rid]["t"] != {"channels.members": "c", "groups.members": "p", "im.members": "d"}[endpoint]:
                return httpx.Response(400, json={"success": False, "error": "[error-room-not-found]"})
            offset, count = int(query.get("offset", ["0"])[0]), int(query.get("count", ["50"])[0])
            rows = [{"_id": u, "username": self.users[u]["username"], "name": self.users[u]["name"], "status": "offline"}
                    for u in self.members[rid]]
            return self._ok({"members": rows[offset:offset + count], "count": count, "offset": offset, "total": len(rows)})
        if endpoint == "users.list":  # ``query`` and ``fields`` ignored for a non-admin: the whole directory, no roles
            return self._ok({"users": [self._public(u) for u in self.users.values()][:int(query.get("count", ["50"])[0])],
                             "count": len(self.users), "offset": 0, "total": len(self.users)})
        if endpoint == "users.info":
            uid = query.get("userId", [""])[0]
            if uid not in self.users:
                return httpx.Response(400, json={"success": False, "error": "User not found."})
            return self._ok({"user": self.users[uid] if uid == me else self._public(self.users[uid])})
        if endpoint in ("channels.history", "groups.history", "im.history"):
            return self._history(endpoint, query)
        if endpoint == "chat.getMessage":
            found = next((m for msgs in self.messages.values() for m in msgs if m["_id"] == query["msgId"][0]), None)
            return self._ok({"message": found}) if found else httpx.Response(400, json={"success": False, "error": "No message found"})
        if endpoint == "chat.postMessage":
            return self._post(me, body["roomId"], body.get("text", ""), body.get("tmid"))
        if endpoint == "rooms.media":
            return self._upload(request, path.rsplit("/", 1)[-1])
        if endpoint == "rooms.mediaConfirm":
            rid, fid = path.split("/")[-2:]
            if self.refuse_after is not None and self.calls.count("rooms.mediaConfirm") > self.refuse_after:
                return httpx.Response(503, json={"success": False, "error": "later"})
            if fid not in self.files:
                return httpx.Response(400, json={"success": False, "error": "file not found"})
            return self._post(me, rid, body.get("msg", ""), body.get("tmid"), files=[{"_id": fid, "name": self._names[fid],
                                                                                      "size": len(self.files[fid])}])
        return httpx.Response(404, json={"success": False, "error": "unknown endpoint"})

    def _history(self, endpoint: str, query: dict) -> httpx.Response:
        rid = query["roomId"][0]
        kind = {"channels.history": "c", "groups.history": "p", "im.history": "d"}[endpoint]
        if self.rooms[rid]["t"] != kind:
            return httpx.Response(400, json={"success": False, "error": "[invalid-channel]" if kind == "d" else
                                             "The required \"roomId\" or \"roomName\" param provided does not match any "
                                             f"{'group' if kind == 'p' else 'channel'} [error-room-not-found]"})
        count = int(query.get("count", ["20"])[0])
        rows = sorted(self.messages[rid], key=lambda m: to_ms(m["ts"]), reverse=True)  # newest first, ties as stored
        if query.get("showThreadMessages", ["false"])[0] != "true":
            rows = [m for m in rows if not m.get("tmid")]  # thread replies are left out unless asked for (8.5.1)
        if "latest" in query:
            bound = to_ms(query["latest"][0])
            inclusive = query.get("inclusive", ["false"])[0] == "true"
            rows = [m for m in rows if to_ms(m["ts"]) <= bound] if inclusive else [m for m in rows if to_ms(m["ts"]) < bound]
        # ``oldest`` bounds the set but the page still hugs the newest end (probed on 8.5.1)
        if "oldest" in query:
            rows = [m for m in rows if to_ms(m["ts"]) >= to_ms(query["oldest"][0])]
        return self._ok({"messages": rows[:count]})

    def _post(self, me: str, rid: str, text: str, tmid: str | None, files=()) -> httpx.Response:
        if self.refuse_posts or self.rooms[rid].get("archived"):
            return httpx.Response(400, json={"success": False, "error": "room_is_archived" if self.rooms[rid].get("archived")
                                             else "refused"})
        msg = self.message(rid, me, text, tmid=tmid or "", files=files)
        asyncio.get_running_loop().create_task(self.deliver(msg))  # the echo on the bot's own stream
        return self._ok({"message": msg})

    _names: dict[str, str] = {}

    def _upload(self, request: httpx.Request, rid: str) -> httpx.Response:
        if self.refuse_files:
            return httpx.Response(413, json={"success": False, "error": "File exceeds allowed size"})
        content_type = request.headers.get("Content-Type", "")
        boundary = content_type.split("boundary=", 1)[-1].encode()
        body = request.content
        head, _, rest = body.partition(b"\r\n\r\n")
        data = rest.rsplit(b"\r\n--" + boundary + b"--", 1)[0]
        name = head.split(b'filename="', 1)[-1].split(b'"', 1)[0].decode()
        fid = f"f{len(self.files) + 1:02d}"
        self.files[fid] = data
        self._names[fid] = name
        self.uploads.append({"room": rid, "name": name, "content_type": content_type, "size": len(data),
                             "content_length": request.headers.get("Content-Length"), "body_length": len(body),
                             "part_type": head.split(b"Content-Type: ", 1)[-1].decode()})
        return self._ok({"file": {"_id": fid, "url": f"/file-upload/{fid}/{name}"}})


class FakeDDP:
    """Stands in for :class:`RocketChatDDP`: frames the test feeds reach the connector's
    handler; a reconnect is simulated by calling ``on_reconnect``."""

    def __init__(self, server: FakeRocketChat):
        self._server = server
        self.user_id = ""
        self.typed: list[tuple[str, str | None]] = []
        self.stopped = False
        self.down: str | None = None  # what ``health`` answers: the real socket's "reconnecting since …"
        self.on_start: list[dict] = []  # frames the handshake hands over before ``start`` returns

    def __call__(self, url, user_id, username, token, on_frame, on_reconnect=None, tls=None, refresh=None):
        self.url, self.user_id, self.username = url, user_id, username
        self.token, self.tls, self.refresh = token, tls, refresh
        self.on_frame, self.on_reconnect = on_frame, on_reconnect
        self._server.sockets.append(self)
        return self

    def hold(self):
        self.held: list[dict] | None = []  # frames wait here until ``release``

        async def release() -> None:
            held, self.held = self.held or [], None
            for frame in held:
                await self.on_frame(frame)
        return release

    async def start(self) -> None:
        for frame in self.on_start:
            await self.feed(frame)

    async def stop(self) -> None:
        self.stopped = True

    async def typing(self, room_id: str, thread: str | None = None, active: bool = True) -> None:
        self.typed.append((room_id, thread, active))

    def health(self) -> str | None:
        return self.down


    async def feed(self, frame: dict) -> None:
        if getattr(self, "held", None) is not None:
            self.held.append(frame)
            return
        await self.on_frame(frame)


@pytest.fixture
def rc():
    server = FakeRocketChat()
    glin = server.user("glin")
    laomei = server.user("laomei_bot", roles=("bot",))  # made with the bot role: ``type`` stays ``user``
    wavebro = server.user("wavebro_bot", pat="pat-wavebro")
    muse = server.user("muse")  # a bot on another gateway, as a plain account
    cat = server.user("rocket.cat", kind="bot", roles=("bot",))
    server.passwords["laomei_bot"] = "hunter2"
    server.room("team", members=[glin, laomei, wavebro, muse, cat])
    server.room("private", kind="p", members=[glin, laomei])
    server.room("", kind="d", members=[glin, laomei])
    server.room("", kind="d", members=[glin, laomei, muse])
    server.room("old", members=[laomei], archived=True)
    server.room("public-elsewhere", members=[glin])  # readable, not joined
    server.ids = {"glin": glin, "laomei": laomei, "wavebro": wavebro, "muse": muse, "cat": cat}
    return server


@pytest.fixture
async def connected(rc):
    seen: list = []

    async def on_event(event):
        seen.append(event)

    connector = RocketChatConnector(SERVER, on_event, transport=httpx.MockTransport(rc.handle), websocket=FakeDDP(rc))
    rooms = await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("r01", ROSTER)
    await connector.members("r01")
    yield connector, rc, seen, rooms
    await connector.stop()


# ── bots and rooms ──────────────────────────────────────────────────────────


async def test_post_text_is_the_messages_text_now_none_for_one_the_server_has_not_and_a_platform_error_when_down(connected):
    connector, rc, _, _ = connected
    msg = rc.message("r01", rc.ids["glin"], "hello @laomei_bot")
    assert await connector.post_text("laomei_bot", msg["_id"]) == "hello @laomei_bot"
    assert await connector.post_text("laomei_bot", "m-gone") is None  # a 400: deleted, or never there
    root = rc.message("r01", rc.ids["glin"], "a thread's root, deleted: kept as a stub", kind="rm")
    root["msg"] = ""
    assert await connector.post_text("laomei_bot", root["_id"]) is None
    rc.failure = httpx.ConnectError("down")
    with pytest.raises(PlatformError, match="message m001: down"):
        await connector.post_text("laomei_bot", msg["_id"])
    rc.failure = httpx.ReadError("")  # the kind httpx raises with no text of its own: the type says what happened
    with pytest.raises(PlatformError, match="message m001: ReadError"):
        await connector.post_text("laomei_bot", msg["_id"])
    rc.failure = None


async def test_add_bot_lists_every_kind_of_room_with_the_dm_named_for_the_counterpart(connected):
    connector, rc, seen, rooms = connected
    assert [(r.id, r.name, r.kind, r.archived) for r in rooms] == [
        ("r01", "team", "channel", False), ("r02", "private", "channel", False), ("r03", "glin", "dm", False),
        ("r04", "glin, muse", "group", False), ("r05", "old", "channel", True)]
    assert rc.logins == 1 and rc.sockets[0].token() == "sess-1" and rc.sockets[0].user_id == rc.ids["laomei"]
    with pytest.raises(ValueError, match="belongs to 'wavebro_bot', not 'laomei_bot'"):
        await connector.add_bot("laomei_bot", Credential(token="pat-wavebro"))  # the token is another account's
    assert rc.resumes == 1 and len(rc.sockets) == 1


async def test_a_personal_access_token_gets_its_user_id_from_a_resume_login(rc):
    connector, socket = _connector(rc)
    rooms = await connector.add_bot("wavebro_bot", Credential(token="pat-wavebro"))
    assert [r.name for r in rooms] == ["team"]
    assert rc.resumes == 1 and rc.logins == 0 and socket.token() == "pat-wavebro" and socket.user_id == rc.ids["wavebro"]
    await connector.members("r01")
    assert rc.resumes == 1  # the identity is known; a token is never renewed
    with pytest.raises(httpx.HTTPStatusError, match="the token is dead"):
        await connector.add_bot("laomei_bot", Credential(token="pat-nope"))
    await connector.stop()


async def test_adding_a_connected_bot_again_swaps_its_credential_and_a_refused_one_leaves_it_as_it_was(rc):
    """`coop reload` with a changed credential file: the new session and stream come up
    first, the old stream stops after. A credential the server refuses changes nothing.
    What the old stream missed — a leave, a join, the posts since — comes as after any
    outage, and a post the new stream delivers while it starts comes after it, not
    before (it would move the floor the outage is read from)."""
    seen: list = []

    async def on_event(event):
        seen.append(event)

    # the fixture's one fake is every connection's socket; the swap needs one per connection, as in production
    sockets = [FakeDDP(rc), FakeDDP(rc)]
    connector = RocketChatConnector(SERVER, on_event, transport=httpx.MockTransport(rc.handle),
                                    websocket=lambda *a, **k: sockets.pop(0)(*a, **k))
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("r01", ROSTER)
    await connector.members("r01")
    await connector.history("r01")  # the startup read: the floor the outage is read from
    first = connector._bots["laomei_bot"]
    with pytest.raises(PasswordRefused):
        await connector.add_bot("laomei_bot", Credential(password="wrong"))
    assert connector._bots["laomei_bot"] is first and not first.ws.stopped and seen == []
    glin, laomei = rc.ids["glin"], rc.ids["laomei"]
    missed = rc.message("r01", glin, "@laomei_bot while you were out")  # the old stream was down for it
    joined = rc.room("joined-meanwhile", members=[glin, laomei])
    rc.members["r02"].remove(laomei)
    live = rc.message("r01", glin, "and now you are back")  # delivered by the new stream as it starts
    sockets[0].on_start = [{"msg": "changed", "collection": "stream-room-messages", "id": "id",
                            "fields": {"eventName": "__my_messages__",
                                       "args": [rc.ddp_copy(live), {"roomParticipant": True, "roomType": "c", "roomName": "team"}]}}]
    rc.passwords["laomei_bot"] = "rotated"
    rooms = await connector.add_bot("laomei_bot", Credential(password="rotated"))
    second = connector._bots["laomei_bot"]
    assert second is not first and first.ws.stopped and not second.ws.stopped and second.rest.token == "sess-2"
    assert "team" in [r.name for r in rooms] and connector.health() == {"laomei_bot": None}
    assert seen[:2] == [Membership("r02", "laomei_bot", False), Membership(joined, "laomei_bot", True, created=False)]
    assert [e.post.id for e in seen[2:] if isinstance(e, Posted) and e.room_id == "r01"] == [missed["_id"], live["_id"], live["_id"]]  # the walk read both; the held frame once more, after: the room log drops the copy
    with pytest.raises(RuntimeError, match="closed"):
        await first.rest.me()  # the old client is closed, not left to the garbage collector
    await connector.stop()


async def test_a_swap_whose_new_stream_fails_to_start_leaves_the_old_connection_running(rc):
    class _StartFails(FakeDDP):
        async def start(self) -> None:
            raise OSError("the stream was refused")

    sockets = [FakeDDP(rc), _StartFails(rc)]
    connector = RocketChatConnector(SERVER, _no_event, transport=httpx.MockTransport(rc.handle),
                                    websocket=lambda *a, **k: sockets.pop(0)(*a, **k))
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    first = connector._bots["laomei_bot"]
    with pytest.raises(OSError, match="refused"):
        await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert connector._bots["laomei_bot"] is first and not first.ws.stopped and connector.health() == {"laomei_bot": None}
    await connector.stop()


async def test_a_wrong_password_fails_the_bot_at_add_bot(rc):
    connector, _ = _connector(rc)
    with pytest.raises(PasswordRefused, match="401"):
        await connector.add_bot("laomei_bot", Credential(password="nope"))
    assert rc.logins == 0 and connector._bots == {}


async def test_a_server_below_8_is_refused_and_one_that_hides_its_version_is_served_with_a_warning(rc, caplog):
    rc.version = "7.4.0"
    connector, _ = _connector(rc)
    with pytest.raises(ValueError, match="Rocket.Chat 8 or newer is required.*reports 7.4.0"):
        await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert rc.logins == 0  # refused before any login
    rc.version = None
    connector, _ = _connector(rc)
    with caplog.at_level(logging.WARNING):
        rooms = await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert rooms and "does not say its version" in caplog.text
    assert rc.calls.count("login") == 1
    await connector.stop()


async def test_room_is_described_from_the_subscription_so_an_archived_room_is_described_too(connected):
    connector, rc, seen, _ = connected
    assert await connector.room("r05") == rooms_info("r05", "old", "channel", True)
    assert await connector.room("r03") == rooms_info("r03", "glin", "dm", False)
    assert await connector.room("r04") == rooms_info("r04", "glin, muse", "group", False)
    rc.calls.clear()
    await connector.room("r01")
    assert rc.calls == ["subscriptions.getOne"]  # a channel needs no second call
    with pytest.raises(PlatformError, match="no subscription"):
        await connector.room("r06")


def rooms_info(rid, name, kind, archived):
    from coop.connectors.base import RoomInfo
    return RoomInfo(rid, name, kind, archived=archived)


async def test_members_use_the_kinds_endpoint_and_ask_the_platform_about_every_member_once(connected):
    """Every member's document is asked for, once, and kept: the members row carries no
    nickname, and the classifier is shown the nickname (design §5.1)."""
    connector, rc, seen, _ = connected
    rc.users[rc.ids["glin"]]["nickname"] = "老哥"
    connector._bots["laomei_bot"].rest._users.clear()
    rc.calls.clear()
    members = {m.username: m for m in await connector.members("r01")}
    assert rc.calls == ["channels.members"] + ["users.info"] * len(members)
    assert members["rocket.cat"].is_bot and not members["muse"].is_bot and not members["glin"].is_bot
    assert (members["glin"].display_name, members["glin"].nickname) == ("Glin", "老哥")
    rc.calls.clear()
    await connector.members("r01")
    assert rc.calls == ["channels.members"]  # the documents are cached for the daemon's life
    assert [m.username for m in await connector.members("r03")] == ["glin", "laomei_bot"]
    assert "im.members" in rc.calls  # the DM's endpoint
    rc.members["r01"] = [rc.user(f"person{i}") for i in range(250)]
    assert len(await connector.members("r01")) == 250  # paged by offset


# ── the stream ──────────────────────────────────────────────────────────────


async def test_a_stream_frame_becomes_a_normalised_post_delivered_as_written(connected):
    connector, rc, seen, _ = connected
    msg = rc.message("r01", rc.ids["glin"], "@laomei_bot and @muse: please look\nmute: @wavebro_bot")
    await rc.deliver(msg)
    assert len(seen) == 1 and isinstance(seen[0], Posted) and seen[0].seen_by == "laomei_bot"
    found = seen[0].post
    assert found.author == "glin" and found.kind == "human" and found.author_id == rc.ids["glin"]
    assert found.text == "@laomei_bot and @muse: please look\nmute: @wavebro_bot"
    assert found.mentions == {"laomei_bot", "muse"} and found.controls.mute == ("wavebro_bot",)
    assert found.thread == found.id and found.position == (to_ms(msg["ts"]), msg["_id"])
    # a frame for a room nobody watches is dropped; a system message is not a post, and a
    # person's join or leave (``uj``/``ul``: the user; ``au``/``ru``: the username in ``msg``)
    # is a membership event the daemon refreshes the member list on; a roster bot's is not
    await rc.deliver(rc.message("r02", rc.ids["glin"], "x"))
    await rc.deliver(rc.message("r01", rc.ids["glin"], "", kind="uj"))
    await rc.deliver(rc.message("r01", rc.ids["glin"], "", kind="ul"))
    await rc.deliver(rc.message("r01", rc.ids["glin"], "pat", kind="au"))
    await rc.deliver(rc.message("r01", rc.ids["glin"], "pat", kind="ru"))
    await rc.deliver(rc.message("r01", rc.ids["muse"], "", kind="uj"))
    await rc.deliver(rc.message("r01", rc.ids["glin"], "", kind="rm"))  # another system message: nothing
    assert seen[1:] == [Membership("r01", "glin", True), Membership("r01", "glin", False),
                        Membership("r01", "pat", True), Membership("r01", "pat", False)]


async def test_the_streams_copy_and_the_historys_copy_normalise_to_the_same_post(connected):
    connector, rc, seen, _ = connected
    msg = rc.message("r01", rc.ids["glin"], "same", files=[{"_id": "f9", "name": "a.txt"}])
    rc.files["f9"] = b"12345"
    await rc.deliver(msg)
    [from_history] = await connector.history("r01")
    assert seen[0].post == from_history
    assert from_history.attachments[0].name == "a.txt" and from_history.attachments[0].size == 5
    assert to_ms("2026-12-03T05:38:05.898Z") == 1796276285898 == to_ms({"$date": 1796276285898})
    assert to_iso(1796276285898) == "2026-12-03T05:38:05.898Z"


async def test_kinds_come_from_the_roster_first_and_the_platform_last(connected):
    connector, rc, seen, _ = connected
    connector._bots["laomei_bot"].rest._users.clear()  # the fixture's ``members`` cached everyone: forget them
    rc.calls.clear()
    for who in ("muse", "cat", "laomei", "glin"):
        await rc.deliver(rc.message("r01", rc.ids[who], "hi"))
    assert {e.post.author: e.post.kind for e in seen} == {"muse": "bot", "rocket.cat": "bot", "laomei_bot": "bot", "glin": "human"}
    assert rc.calls.count("users.info") == 1  # rocket.cat only: the configuration decided the other three


async def test_a_message_sent_again_long_after_is_dropped_and_a_recent_or_reordered_one_goes_through(connected):
    """8.5.1 streams the parent again on every thread reply, and the edited or reacted-to
    message again with its original ``ts``. A copy older than the newest the stream
    delivered by more than a minute goes no further: the log holds the recent ones by
    id, and an old one would reach the core as new. Within the minute every frame goes
    through: two concurrent posts can be committed and streamed out of ``ts`` order,
    and the newer-stamped one must not hide the other."""
    connector, rc, seen, _ = connected
    old = rc.message("r01", rc.ids["glin"], "@laomei_bot look")
    await rc.deliver(old)
    later = rc.message("r01", rc.ids["glin"], "later", ms=to_ms(old["ts"]) + 120_000)
    await rc.deliver(later)
    reply = await rc.reply("r01", rc.ids["glin"], "in thread", old["_id"])  # the parent again, two minutes old
    assert [e.post.id for e in seen] == [old["_id"], later["_id"], reply["_id"]]
    recent = await rc.reply("r01", rc.ids["glin"], "again", later["_id"])  # the parent again, recent: the log's to drop
    assert [e.post.id for e in seen][-2:] == [later["_id"], recent["_id"]]
    await rc.deliver({**recent, "msg": "again, edited", "editedAt": recent["ts"]})
    assert [e.post.text for e in seen][-1] == "again, edited"
    reordered = rc.message("r01", rc.ids["glin"], "@laomei_bot please", ms=to_ms(recent["ts"]) - 1)
    await rc.deliver(reordered)  # stamped before the newest, streamed after it: new
    assert seen[-1].post.id == reordered["_id"]


async def test_a_message_in_a_room_the_bot_can_read_but_is_not_in_is_ignored(connected, caplog):
    connector, rc, seen, _ = connected
    connector.watch("r06", ROSTER)
    with caplog.at_level(logging.WARNING):
        await rc.deliver(rc.message("r06", rc.ids["glin"], "public"), participant=False)
    assert seen == [] and "not told it joined" not in caplog.text
    connector.unwatch("r06")
    rc.members["r06"].append(rc.ids["laomei"])  # joined without the stream saying so
    with caplog.at_level(logging.WARNING):
        await rc.deliver(rc.message("r06", rc.ids["glin"], "public"))
    assert seen == [] and "a room it was not told it joined" in caplog.text


async def test_subscription_frames_are_the_bots_own_joins_and_a_new_dm_is_a_created_one(connected):
    connector, rc, seen, _ = connected
    glin, laomei = rc.ids["glin"], rc.ids["laomei"]
    new_channel = rc.room("fresh", members=[glin])
    await rc.subscribe(laomei, new_channel)
    new_dm = rc.room("", kind="d", members=[glin, laomei])
    await rc.subscribe(laomei, new_dm)
    await rc.subscribe(laomei, "r02", change="removed")
    assert seen == [Membership(new_channel, "laomei_bot", True, created=False),
                    Membership(new_dm, "laomei_bot", True, created=True),
                    Membership("r02", "laomei_bot", False, created=False)]
    assert new_channel in connector._bots["laomei_bot"].rooms and "r02" not in connector._bots["laomei_bot"].rooms
    assert await connector.room(new_dm) == rooms_info(new_dm, "glin", "dm", False)
    await rc.subscribe(laomei, new_dm, change="updated")  # hidden or read: not a membership
    assert len(seen) == 3


# ── history and resync ──────────────────────────────────────────────────────


async def test_history_pages_by_latest_oldest_first_and_strictly_inside_the_bounds(connected):
    connector, rc, seen, _ = connected
    posts = [rc.message("r01", rc.ids["glin"], f"n{i}") for i in range(7)]
    page = await connector.history("r01", limit=3)
    assert [p.text for p in page] == ["n4", "n5", "n6"]
    older = await connector.history("r01", before=page[0].position, limit=3)
    assert [p.text for p in older] == ["n1", "n2", "n3"]  # the boundary row the server included is filtered
    assert [p.text for p in await connector.history("r01", before=older[0].position, limit=3)] == ["n0"]
    assert await connector.history("r01", before=(to_ms(posts[0]["ts"]), posts[0]["_id"]), limit=3) == []
    newest = await connector.history("r01", after=(to_ms(posts[4]["ts"]), posts[4]["_id"]))
    assert [p.text for p in newest] == ["n5", "n6"]
    window = await connector.history("r01", after=(to_ms(posts[1]["ts"]), posts[1]["_id"]),
                                     before=(to_ms(posts[5]["ts"]), posts[5]["_id"]), limit=2)
    assert [p.text for p in window] == ["n3", "n4"]  # nearest ``before``
    assert [p.text for p in await connector.history("r03")] == []  # the DM's endpoint, empty


async def test_history_and_the_resync_carry_thread_replies_which_the_endpoint_hides_by_default(connected):
    connector, rc, seen, _ = connected
    root = rc.message("r01", rc.ids["glin"], "root")
    rc.message("r01", rc.ids["glin"], "in the thread", tmid=root["_id"])
    page = await connector.history("r01")
    assert [(p.text, p.thread) for p in page] == [("root", root["_id"]), ("in the thread", root["_id"])]
    rc.message("r01", rc.ids["glin"], "another reply", tmid=root["_id"])
    await rc.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == ["another reply"]


async def test_history_pages_past_a_page_of_system_messages_and_ties_are_ordered_by_id(connected):
    connector, rc, seen, _ = connected
    first = rc.message("r01", rc.ids["glin"], "first")
    for _ in range(3):
        rc.message("r01", rc.ids["glin"], "", kind="uj")
    assert [p.text for p in await connector.history("r01", limit=3)] == ["first"]
    rc.message("r01", rc.ids["glin"], "tie b", ms=to_ms(first["ts"]))
    rc.message("r01", rc.ids["glin"], "tie a", ms=to_ms(first["ts"]))
    page = await connector.history("r01", limit=10)
    assert [p.text for p in page] == ["first", "tie b", "tie a"]  # m001 < m005 < m006
    assert [p.text for p in await connector.history("r01", before=page[-1].position, limit=10)] == ["first", "tie b"]


async def test_a_resync_reads_the_whole_outage_top_down_and_emits_it_oldest_first(connected):
    """RC pages from the newest end: a resync that paged forward from the floor would
    read the newest page above it and stop, skipping the middle of a long outage."""
    connector, rc, seen, _ = connected
    await rc.deliver(rc.message("r01", rc.ids["glin"], "before"))
    missed = [rc.message("r01", rc.ids["glin"], f"missed {i}") for i in range(130)]
    await rc.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == ["before"] + [m["msg"] for m in missed]
    assert connector._last["r01"] == (to_ms(missed[-1]["ts"]), missed[-1]["_id"])
    await rc.sockets[0].on_reconnect()
    assert len(seen) == 131  # nothing above the floor now


async def test_a_resync_of_a_room_never_read_takes_the_newest_page_only(connected):
    connector, rc, seen, _ = connected
    for i in range(70):
        rc.message("r01", rc.ids["glin"], f"n{i}")
    await rc.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == [f"n{i}" for i in range(10, 70)]


async def test_a_resync_page_that_fails_is_tried_again_and_a_persistent_failure_emits_nothing_and_says_so(
        connected, monkeypatch, caplog):
    monkeypatch.setattr(connector_module, "RESYNC_BACKOFF", 0.001)
    connector, rc, seen, _ = connected
    await rc.deliver(rc.message("r01", rc.ids["glin"], "before"))
    floor = connector._last["r01"]
    for i in range(100):
        rc.message("r01", rc.ids["glin"], f"missed {i}")
    failing = {"calls": 0, "every": False}
    original = rc.handle

    async def flaky(request):
        if "history" in request.url.path:
            failing["calls"] += 1
            if failing["every"] or failing["calls"] == 2:
                raise httpx.ConnectError("gone")
        return await original(request)

    connector._bots["laomei_bot"].rest._client._transport = httpx.MockTransport(flaky)
    await rc.sockets[0].on_reconnect()  # page two fails once: the second attempt reads the whole outage
    assert len(seen) == 101 and [e.post.text for e in seen][1] == "missed 0"
    seen.clear()
    for i in range(5):
        rc.message("r01", rc.ids["glin"], f"later {i}")
    failing["every"] = True
    with caplog.at_level(logging.ERROR):
        await rc.sockets[0].on_reconnect()
    assert seen == [] and connector._last["r01"] > floor
    assert "resync of r01 failed 3 times; its posts after" in caplog.text
    failing["every"] = False
    await rc.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == [f"later {i}" for i in range(5)]


async def test_a_live_post_during_the_resync_does_not_move_the_floor_the_outage_is_read_from(connected, monkeypatch):
    connector, rc, seen, _ = connected
    await rc.deliver(rc.message("r01", rc.ids["glin"], "before"))
    missed = [rc.message("r01", rc.ids["glin"], f"missed {i}") for i in range(130)]
    original = connector.history

    async def history_then_live(*args, **kw):
        page = await original(*args, **kw)
        if page and page[-1].text == "missed 129":  # page one of the walk: the socket is live again
            await rc.deliver(rc.message("r01", rc.ids["glin"], "live again"))
        return page

    monkeypatch.setattr(connector, "history", history_then_live)
    await rc.sockets[0].on_reconnect()
    texts = [e.post.text for e in seen]
    assert texts[:2] == ["before", "live again"] and set(texts[2:]) == {m["msg"] for m in missed}


async def test_resync_starts_after_the_startup_history_when_no_live_post_came_yet(connected):
    connector, rc, seen, _ = connected
    for i in range(3):
        rc.message("r01", rc.ids["glin"], f"n{i}")
    await connector.history("r01")  # the daemon's backfill: the newest page sets the mark
    rc.message("r01", rc.ids["glin"], "missed")
    await rc.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == ["missed"]


# ── posting ─────────────────────────────────────────────────────────────────


async def test_a_post_goes_out_as_written_and_comes_back_as_the_echo(connected):
    connector, rc, seen, _ = connected
    post = await connector.post("laomei_bot", "r01", "@wavebro_bot @glin done", None)
    assert rc.messages["r01"][-1]["msg"] == "@wavebro_bot @glin done"
    assert post.author == "laomei_bot" and post.kind == "bot" and post.thread == post.id
    await asyncio.sleep(0.01)
    assert [e.post.id for e in seen] == [post.id]  # the echo, for the room log to drop
    reply = await connector.post("laomei_bot", "r01", "in thread", post.id)
    assert reply.thread == post.id and rc.messages["r01"][-1]["tmid"] == post.id
    with pytest.raises(RefusedPost):
        await connector.post("laomei_bot", "r05", "x", None)  # archived: 400
    rc.refuse_posts = True
    with pytest.raises(RefusedPost):
        await connector.post("laomei_bot", "r01", "x", None)


async def test_a_post_with_files_streams_each_as_multipart_then_posts_one_message_per_file(connected):
    connector, rc, seen, _ = connected
    chunks = [b"abc", b"def", b"g"]

    async def stream():
        for c in chunks:
            yield c

    files = (Upload("notes.txt", "text/plain", 7, stream()), Upload.of("two.bin", b"\x00\x01"))
    post = await connector.post("laomei_bot", "r01", "see attached", None, files)
    assert [(u["name"], u["size"], u["part_type"]) for u in rc.uploads] == [("notes.txt", 7, "text/plain"),
                                                                           ("two.bin", 2, "application/octet-stream")]
    assert all(int(u["content_length"]) == u["body_length"] for u in rc.uploads)  # the declared length is the body's
    assert rc.files == {"f01": b"abcdefg", "f02": b"\x00\x01"}
    assert all(u["content_type"].startswith("multipart/form-data; boundary=") for u in rc.uploads)
    messages = rc.messages["r01"]
    assert [(m["msg"], m["files"][0]["name"]) for m in messages] == [("see attached", "notes.txt"), ("", "two.bin")]
    assert post.id == messages[0]["_id"] and post.text == "see attached" and [a.name for a in post.attachments] == ["notes.txt"]
    reply = await connector.post("laomei_bot", "r01", "", post.id, (Upload.of("alone.txt", b"x"),))
    assert reply.thread == post.id and reply.text == ""


async def test_a_refused_file_posts_nothing_and_a_later_failure_says_what_stays_on_the_server(connected, caplog):
    connector, rc, seen, _ = connected
    rc.refuse_files = True
    with pytest.raises(RefusedAttachment, match="413"):
        await connector.post("laomei_bot", "r01", "text", None, (Upload.of("a.txt", b"a"), Upload.of("b.txt", b"b")))
    assert rc.messages["r01"] == [] and rc.uploads == []
    rc.refuse_files = False
    rc.refuse_posts = True
    with caplog.at_level(logging.WARNING), pytest.raises(RefusedPost):
        await connector.post("laomei_bot", "r01", "text", None, (Upload.of("a.txt", b"a"), Upload.of("b.txt", b"b")))
    assert "0 of 2 files posted; files f01, f02 uploaded for messages that were not made" in caplog.text
    rc.messages["r01"].clear()
    rc.calls.clear()
    rc.refuse_posts = False
    rc.refuse_after = 1  # the second confirm fails: the first message is in the room
    with caplog.at_level(logging.WARNING), pytest.raises(PlatformError):
        await connector.post("laomei_bot", "r01", "text", None, (Upload.of("a.txt", b"a"), Upload.of("b.txt", b"b")))
    assert [m["msg"] for m in rc.messages["r01"]] == ["text"]
    assert "1 of 2 files posted; files f04 uploaded for messages that were not made" in caplog.text


async def test_files_are_fetched_through_the_named_path_and_a_missing_one_is_a_key_error(connected):
    connector, rc, seen, _ = connected
    rc.files["f7"] = b"hello " * 1000
    data = b"".join([chunk async for chunk in connector.fetch_file("laomei_bot", "f7")])
    assert data == b"hello " * 1000
    with pytest.raises(KeyError):
        await anext(connector.fetch_file("laomei_bot", "f-none"))


async def test_transport_failures_are_platform_errors(connected):
    connector, rc, seen, _ = connected
    rc.failure = httpx.ConnectError("down")
    with pytest.raises(PlatformError):
        await connector.history("r01")
    with pytest.raises(PlatformError):
        await connector.post("laomei_bot", "r01", "x", None)
    with pytest.raises(PlatformError):
        await connector.members("r01")
    with pytest.raises(PlatformError):
        await connector.room("r01")
    with pytest.raises(PlatformError):
        await anext(connector.fetch_file("laomei_bot", "f7"))
    rc.failure = None
    rc.html = True
    with pytest.raises(PlatformError, match="not JSON"):
        await connector.history("r01")


async def test_typing_is_the_user_activity_method_on_the_room_and_in_the_thread(connected):
    connector, rc, seen, _ = connected
    await connector.typing("laomei_bot", "r01", None)
    await connector.typing("laomei_bot", "r01", "m007")
    await connector.typing("laomei_bot", "r01", "m007", False)  # the stop, in the room and the thread
    await connector.typing("nobody", "r01", None)
    assert rc.sockets[0].typed == [("r01", None, True), ("r01", None, True), ("r01", "m007", True),
                                   ("r01", None, False), ("r01", "m007", False)]


# ── sessions and the limiter ────────────────────────────────────────────────


async def _no_event(event):
    pass


def _connector(rc: FakeRocketChat, server=SERVER) -> tuple[RocketChatConnector, FakeDDP]:
    socket = FakeDDP(rc)
    return RocketChatConnector(server, _no_event, transport=httpx.MockTransport(rc.handle), websocket=socket), socket


async def test_an_expired_session_is_renewed_once_and_the_call_made_again(rc, caplog):
    connector, socket = _connector(rc)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    rc.expire_sessions()
    with caplog.at_level(logging.WARNING):
        assert [p.text for p in await connector.history("r01")] == []
    assert rc.logins == 2 and socket.token() == "sess-2" and "logging in again" in caplog.text
    await socket.refresh()  # the socket's check before a reconnect: the session is live, no login
    assert rc.logins == 2
    rc.expire_sessions()
    await socket.refresh()
    assert rc.logins == 3  # forgotten again: renewed before the resume
    await connector.stop()


@pytest.mark.parametrize("state, reason", [("inactive", "error-user-is-not-activated"), ("blocked", "error-login-blocked-for-user"),
                                           ("blocked_ip", "error-login-blocked-for-ip")])
async def test_a_login_refused_for_the_account_not_the_password_is_tried_again(rc, caplog, state, reason):
    """A deactivated or blocked account: the refusal is the call's error, not the end of
    logins. The socket's next reconnect logs in again, a post meanwhile is "the platform
    did not answer" and not a refused post, and once the account is back the login goes
    through with no restart (the lab, 2026-12-10)."""
    connector, socket = _connector(rc)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("r01", ROSTER)
    getattr(rc, state).add("laomei_bot")
    rc.expire_sessions()
    with caplog.at_level(logging.DEBUG, logger="coop.connectors.rocketchat.rest"):
        for _ in range(2):  # every reconnect's refresh tries again; so does a REST call
            with pytest.raises(AccountRefused, match=f"POST /login: 401: {reason}"):
                await socket.refresh()
        with pytest.raises(PlatformError, match=reason):
            await connector.members("r01")
        with pytest.raises(PlatformError, match=reason):  # not a RefusedPost: the thread is not closed to the bot
            await connector.post("laomei_bot", "r01", "x", None)
    assert rc.logins == 1
    said = [r for r in caplog.records if "refused for the account, not the password" in r.getMessage()]
    assert [r.levelno for r in said] == [logging.WARNING] + [logging.DEBUG] * 3  # said once, not once a minute
    assert "Fix password_file" not in caplog.text
    assert connector.health() == {"laomei_bot": None}  # the session is not refused; the socket's state is the socket's
    socket.down = "reconnecting since 2026-12-10 13:14:50: AccountRefused: POST /login: 401: " + reason
    assert connector.health() == {"laomei_bot": socket.down}  # the socket's line reaches status through the connector
    socket.down = None
    getattr(rc, state).discard("laomei_bot")
    await socket.refresh()
    assert rc.logins == 2 and socket.token() == "sess-2"
    await connector.stop()


def test_a_refused_login_whose_body_is_not_json_is_the_passwords():
    """A proxy's page on a 401 names no account state: sticky, as before this seam."""
    assert _refusal_reason(httpx.Response(401, text="<html>401 Authorization Required</html>")) == ""
    assert _refusal_reason(httpx.Response(401, json=["not", "a", "dict"])) == ""
    assert _refusal_reason(httpx.Response(401, json={"error": "error-user-is-not-activated"})) == "error-user-is-not-activated"


async def test_a_rotated_password_is_tried_once_and_every_later_call_fails_without_a_request(rc, caplog):
    connector, socket = _connector(rc)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    rc.passwords["laomei_bot"] = "changed"
    rc.expire_sessions()
    with caplog.at_level(logging.ERROR), pytest.raises(PlatformError, match="POST /login: 401"):
        await connector.history("r01")
    assert "Fix password_file and `coop reload`" in caplog.text
    before = rc.requests
    for call in (connector.history("r01"), connector.post("laomei_bot", "r01", "x", None), socket.refresh()):
        with pytest.raises((PlatformError, PasswordRefused)):
            await call
    with pytest.raises(PlatformError, match="POST /login: 401"):
        await anext(connector.fetch_file("laomei_bot", "f1"))
    assert rc.requests == before
    socket.down = "reconnecting since 2026-12-10 13:14:50: PasswordRefused: POST /login: 401"  # the socket is down for the same reason
    assert connector.health()["laomei_bot"].startswith("login refused, not tried again until `coop reload`: POST /login: 401")  # the refusal wins
    await connector.stop()


@pytest.mark.parametrize("trouble", ["connection", 500, 503])
async def test_a_login_that_failed_for_the_servers_reasons_is_tried_again(rc, trouble):
    connector, _ = _connector(rc)
    if trouble == "connection":
        rc.failure = httpx.ConnectError("down")
    else:
        rc.login_failure = trouble
    with pytest.raises(httpx.HTTPError):
        await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    rc.failure, rc.login_failure = None, None
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert rc.logins == 1
    await connector.stop()


async def test_a_dead_token_is_found_by_the_session_check_with_no_login(rc):
    connector, socket = _connector(rc)
    await connector.add_bot("wavebro_bot", Credential(token="pat-wavebro"))
    del rc.pats["pat-wavebro"]
    with pytest.raises(httpx.HTTPStatusError, match="401"):
        await socket.refresh()
    with pytest.raises(PlatformError, match="401"):
        await connector.history("r01")
    assert rc.resumes == 1
    await connector.stop()


async def test_the_limiters_429_is_waited_out_and_a_spent_window_is_waited_for_before_the_next_call(rc, monkeypatch, caplog):
    slept: list[float] = []

    async def sleep(seconds):
        slept.append(seconds)
        rc._hits.clear()  # the window passed

    monkeypatch.setattr(rest_module, "_sleep", sleep)
    rc.limit = 3
    connector, _ = _connector(rc)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("r01", ROSTER)
    for i in range(3):
        rc.message("r01", rc.ids["glin"], f"n{i}")
    for _ in range(3):
        assert len(await connector.history("r01")) == 3  # the window's three calls
    assert slept == []
    assert len(await connector.history("r01")) == 3  # the fourth: waited for the spent window, not refused
    assert len(slept) == 1 and 1 <= slept[0] <= 61
    await connector.post("laomei_bot", "r01", "other endpoint", None)  # another endpoint: its own window
    assert len(slept) == 1
    rc._hits.clear()
    rc.limit_headers = False  # a server that says nothing on a 200: the fourth call draws the 429 itself
    connector._bots["laomei_bot"].rest._not_before.clear()
    rc.calls.clear()
    with caplog.at_level(logging.WARNING):
        for _ in range(4):
            assert len(await connector.history("r01")) == 4  # the three and the post above
    assert rc.calls.count("channels.history") == 5  # three, the 429, the one made again after the wait
    assert len(slept) == 2 and caplog.text.count("channels.history is rate limited by the server") == 1
    await connector.stop()


async def test_a_429_on_a_post_is_a_platform_error_not_a_refusal_when_the_wait_runs_out(rc, monkeypatch):
    monkeypatch.setattr(rest_module, "RATE_WAIT_TOTAL", 0.0)

    async def sleep(seconds):
        pass

    monkeypatch.setattr(rest_module, "_sleep", sleep)
    connector, _ = _connector(rc)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    rc.limit = 1
    await connector.post("laomei_bot", "r01", "one", None)
    with pytest.raises(PlatformError, match="429"):
        await connector.post("laomei_bot", "r01", "two", None)
    with_file = await connector.post("laomei_bot", "r01", "three", None, (Upload.of("a.txt", b"a"),))
    assert with_file.text == "three"  # the upload endpoints' own windows were unspent
    with pytest.raises(PlatformError, match="429"):  # the limiter on ``rooms.media`` is not a refused file
        await connector.post("laomei_bot", "r01", "four", None, (Upload.of("b.txt", b"b"),))
    assert len(rc.messages["r01"]) == 2 and len(rc.uploads) == 1
    await connector.stop()


def test_normalize_is_pure_and_a_system_message_is_none():
    roster = Roster(("b",), {"b": frozenset({"glin"})}, frozenset())
    msg = {"_id": "m1", "rid": "r", "msg": "@b hi", "ts": {"$date": 1000}, "u": {"_id": "u1", "username": "glin"}}
    post = normalize(msg, {}, roster, {"b", "glin"})
    assert post.position == (1000, "m1") and post.time == 1.0 and post.mentions == {"b"} and post.kind == "human"
    assert normalize({**msg, "ts": "1970-01-01T00:00:01.000Z"}, {}, roster, {"b", "glin"}) == post
    assert normalize({**msg, "t": "room-archived"}, {}, roster, set()) is None
    assert normalize(msg, {"type": "bot"}, roster, set()).kind == "human"  # the configuration's word first
    stranger = {**msg, "u": {"_id": "u2", "username": "stranger"}}
    assert normalize(stranger, {"type": "bot"}, roster, set()).kind == "bot"
    assert normalize(stranger, {"type": "user", "roles": ["bot"]}, roster, set()).kind == "bot"  # an admin's view
    assert normalize(stranger, {"type": "user", "roles": ["user"]}, roster, set()).kind == "human"


# ── the DDP socket, against a websocket server ──────────────────────────────


class _DDPServer:
    """A Rocket.Chat's DDP handshake, as probed on 8.5.1: ``connected`` then a ping, the
    login's ``result``, ``ready`` per sub; the switches make it misbehave."""

    def __init__(self, record: list, close_during: str | None = None, nosub: bool = False,
                 message_before_ready: bool = False, nosub_first: bool = False, after_ready: list | None = None,
                 withhold_login: bool = False) -> None:
        self.record = record
        self.close_during = close_during
        self.nosub = nosub
        self.nosub_first = nosub_first  # a ``nosub`` for the first sub while the second's ``ready`` is awaited
        self.message_before_ready = message_before_ready
        self.after_ready = after_ready or []  # frames sent once both subs are ready, on every connection
        self.withhold_login = withhold_login
        self.connections = 0
        self.pongs: list[float] = []

    async def __call__(self, ws) -> None:
        self.connections += 1
        async for raw in ws:
            frame = json.loads(raw)
            self.record.append(frame)
            if frame.get("msg") == "connect":
                await ws.send(json.dumps({"msg": "connected", "session": "s1"}))
                await ws.send(json.dumps({"msg": "ping"}))
            elif frame.get("msg") == "method" and frame.get("method") == "login":
                if self.close_during == "login":
                    await ws.close()
                    return
                if self.withhold_login:
                    continue
                await self.login(ws, frame)
            elif frame.get("msg") == "sub":
                await self.subscribe(ws, frame)
            elif frame.get("msg") == "pong":
                self.pongs.append(time.monotonic())

    async def login(self, ws, frame) -> None:
        if frame["params"][0].get("resume") != "tok":
            await ws.send(json.dumps({"msg": "result", "id": frame["id"],
                                      "error": {"error": 403, "reason": "You've been logged out by the server."}}))
        else:
            await ws.send(json.dumps({"msg": "result", "id": frame["id"], "result": {"id": "u1", "type": "resume"}}))

    async def subscribe(self, ws, frame) -> None:
        if self.nosub and frame["name"] == "stream-notify-user":
            await ws.send(json.dumps({"msg": "nosub", "id": frame["id"], "error": {"error": 500}}))
            return
        if self.message_before_ready and frame["name"] == "stream-notify-user":
            await ws.send(json.dumps({"msg": "changed", "collection": "stream-room-messages", "id": "id",
                                      "fields": {"eventName": "__my_messages__", "args": [{"_id": "early"}, {}]}}))
            await ws.send(json.dumps({"msg": "changed", "collection": "stream-notify-user", "id": "id",
                                      "fields": {"eventName": "u1/subscriptions-changed", "args": ["inserted", {}]}}))
        if self.nosub_first and frame["name"] == "stream-notify-user":
            await ws.send(json.dumps({"msg": "nosub", "id": str(int(frame["id"]) - 1), "error": {"error": 500}}))
        await ws.send(json.dumps({"msg": "ready", "subs": [frame["id"]]}))
        if frame["name"] == "stream-notify-user":
            for extra in self.after_ready:
                await ws.send(json.dumps(extra))


async def test_the_handshake_resumes_subscribes_answers_pings_and_a_dead_token_is_refused_loudly():
    record: list = []
    frames: list = []

    async def on_frame(frame):
        frames.append(frame)

    async with websockets.serve(_DDPServer(record), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame)
        await ws.start()
        await ws.typing("r1")
        await asyncio.sleep(0.05)
        await ws.stop()
        kinds = [f.get("msg") for f in record]
        assert [k for k in kinds if k != "pong"] == ["connect", "method", "sub", "sub", "method"] and "pong" in kinds
        record[:] = [f for f in record if f.get("msg") != "pong"]
        assert record[1]["params"] == [{"resume": "tok"}]
        assert [(f["name"], f["params"]) for f in record[2:4]] == [("stream-room-messages", ["__my_messages__", False]),
                                                                   ("stream-notify-user", ["u1/subscriptions-changed", False])]
        assert record[4]["params"] == ["r1/user-activity", "laomei_bot", ["user-typing"]]
        dead = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "dead", on_frame)
        with pytest.raises(LoginRefused, match="logged out"):
            await dead.start()
    async with websockets.serve(_DDPServer(record, close_during="login"), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame)
        with pytest.raises(LoginRefused, match="ended before"):
            await ws.start()
    async with websockets.serve(_DDPServer(record, nosub=True), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame)
        with pytest.raises(LoginRefused, match="subscription stream-notify-user refused"):
            await ws.start()
    async with websockets.serve(_DDPServer(record, nosub_first=True), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]  # the first sub ended while the second's ready is awaited
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame)
        with pytest.raises(LoginRefused, match="subscription ended by the server during the handshake"):
            await ws.start()
    async with websockets.serve(_DDPServer(record, withhold_login=True), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        monkeypatch_timeout = ddp_module.HANDSHAKE_TIMEOUT
        ddp_module.HANDSHAKE_TIMEOUT = 0.2
        try:
            ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame)
            with pytest.raises(LoginRefused, match="no the login's result within 0s"):
                await ws.start()
        finally:
            ddp_module.HANDSHAKE_TIMEOUT = monkeypatch_timeout


async def test_a_message_during_the_handshake_is_not_handed_over_but_a_membership_is():
    record: list = []
    frames: list = []

    async def on_frame(frame):
        frames.append(frame)

    async with websockets.serve(_DDPServer(record, message_before_ready=True), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame)
        await ws.start()
        await asyncio.sleep(0.05)
        await ws.stop()
    assert [f["collection"] for f in frames] == ["stream-notify-user"]


async def test_a_reconnect_refreshes_the_session_first_resyncs_before_listening_and_says_a_repeated_failure_once(caplog):
    record: list = []
    events: list = []
    tokens = iter(["stale", "stale", "tok"])  # two reconnects resume a stale token, the third's refresh renewed it
    token = {"value": "tok"}

    async def on_frame(frame):
        events.append(("frame", frame["collection"]))

    healths: list = []

    async def refresh():
        events.append(("refresh", None))
        healths.append(ws.health())  # sampled while reconnecting: deterministic
        token["value"] = next(tokens, "tok")

    def resync():  # as the connector's: the floors taken at the call, the walk a coroutine
        events.append(("resync", None))

        async def walk():
            pass
        return walk()

    message = {"msg": "changed", "collection": "stream-room-messages", "id": "id",
               "fields": {"eventName": "__my_messages__", "args": [{"_id": "after-ready"}, {}]}}
    async with websockets.serve(_DDPServer(record, after_ready=[message]), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: token["value"], on_frame, resync,
                           refresh=refresh)
        ws.reconnect_delay = 0.01
        await ws.start()
        await asyncio.sleep(0.05)
        assert events == [("frame", "stream-room-messages")]  # the first connection's, after its handshake
        events.clear()
        with caplog.at_level(logging.DEBUG):
            await ws._ws.close()  # the connection drops
            for _ in range(100):
                await asyncio.sleep(0.02)
                if ("resync", None) in events:
                    break
        await asyncio.sleep(0.05)
        assert ws.health() is None  # back: no line for ``coop status``
        await ws.stop()
    assert events == [("refresh", None)] * 3 + [("resync", None), ("frame", "stream-room-messages")]
    assert healths[0].startswith("reconnecting since 20") and ": LoginRefused: login refused: " in healths[1]  # since when, and why
    # the first connection's message frame (sent after its readies) was handled before the drop
    failures = [r for r in caplog.records if "reconnect failed" in r.message]
    assert [r.levelno for r in failures] == [logging.WARNING, logging.DEBUG]  # the same refusal twice: said once


async def test_pings_are_answered_while_the_handler_waits_and_a_nosub_after_the_handshake_remakes_the_connection():
    """The reader answers pings whatever the handler is doing (the server closes a
    socket that misses one, 15 s after the ping on 8.5.1); a ``nosub`` later on is a
    dead stream, so the connection is remade and the resync runs."""
    record: list = []
    release = asyncio.Event()
    handled: list = []
    resyncs: list = []

    async def on_frame(frame):
        handled.append(frame["collection"])
        await release.wait()  # a REST call under the limiter

    def resync():
        resyncs.append(1)

        async def walk():
            pass
        return walk()

    message = {"msg": "changed", "collection": "stream-room-messages", "id": "id",
               "fields": {"eventName": "__my_messages__", "args": [{"_id": "m"}, {}]}}
    server_side = _DDPServer(record, after_ready=[message, {"msg": "ping"}])
    async with websockets.serve(server_side, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame, resync)
        ws.reconnect_delay = 0.01
        await ws.start()
        for _ in range(50):
            await asyncio.sleep(0.01)
            if len(server_side.pongs) >= 2:
                break
        assert handled == ["stream-room-messages"] and len(server_side.pongs) == 2  # the handler is still waiting
        release.set()
        await asyncio.sleep(0.02)
        await ws._ws.send(json.dumps({"msg": "pong"}))  # keep the socket in use; then the server ends the stream
        server_side.after_ready = []
        await asyncio.sleep(0.01)
        await ws._dispatch(json.dumps({"msg": "nosub", "id": "2", "error": {"error": 500}}))
        for _ in range(100):
            await asyncio.sleep(0.01)
            if resyncs:
                break
        assert server_side.connections == 2 and resyncs == [1]
        await ws.stop()


async def test_a_file_fetched_on_a_forgotten_session_renews_it_and_a_dead_token_is_a_platform_error(rc):
    connector, socket = _connector(rc)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    rc.files["f7"] = b"hello"
    rc.expire_sessions()  # the server forgot the session: the download answers 403, as for no auth at all
    assert b"".join([c async for c in connector.fetch_file("laomei_bot", "f7")]) == b"hello"
    assert rc.logins == 2  # renewed once, then the file
    with pytest.raises(KeyError):
        await anext(connector.fetch_file("laomei_bot", "f-none"))  # a live session: 404 is a missing file
    await connector.stop()
    connector, socket = _connector(rc)
    await connector.add_bot("wavebro_bot", Credential(token="pat-wavebro"))
    del rc.pats["pat-wavebro"]
    with pytest.raises(PlatformError, match="401"):
        await anext(connector.fetch_file("wavebro_bot", "f7"))  # the session check finds the token dead
    await connector.stop()


async def test_a_room_joined_during_the_handshake_is_in_add_bots_list(rc):
    connector, socket = _connector(rc)
    glin, laomei = rc.ids["glin"], rc.ids["laomei"]
    fresh = rc.room("fresh", members=[glin])
    sub = {"_id": "s", "rid": fresh, "t": "c", "name": "fresh", "fname": "fresh", "open": True, "u": {"_id": laomei}}
    socket.on_start = [{"msg": "changed", "collection": "stream-notify-user", "id": "id",
                        "fields": {"eventName": f"{laomei}/subscriptions-changed", "args": ["inserted", sub]}}]
    rc.members[fresh].append(laomei)  # the join the frame announces
    rooms = await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert fresh in [r.id for r in rooms]  # listed after the stream opened, so the daemon hosts it from the list
    await connector.stop()


async def test_a_page_cut_inside_one_millisecond_loses_nothing_and_a_page_of_one_millisecond_is_paged_past(connected):
    connector, rc, seen, _ = connected
    base = rc._ms + 1000
    msgs = [rc.message("r01", rc.ids["glin"], f"n{i}", ms=base + (i // 3)) for i in range(10)]  # groups of three
    walked = []
    before = None
    while True:
        page = await connector.history("r01", before=before, limit=4)
        if not page:
            break
        walked = page + walked
        before = page[0].position
    assert [p.text for p in walked] == [m["msg"] for m in msgs]
    rc.messages["r01"].clear()
    rc.message("r01", rc.ids["glin"], "old")
    burst = rc._ms + 100
    for _ in range(6):
        rc.message("r01", rc.ids["glin"], "", kind="uj", ms=burst)  # a page's worth of joins in one millisecond
    assert [p.text for p in await connector.history("r01", limit=5)] == ["old"]


async def test_a_user_the_server_does_not_return_is_asked_for_once(connected):
    connector, rc, seen, _ = connected
    ghost = "u-deleted"
    rc.calls.clear()
    for i in range(3):
        msg = rc.message("r01", rc.ids["glin"], f"from a deleted account {i}")
        msg["u"] = {"_id": ghost, "username": "ghost"}
        await rc.deliver(msg)
    assert [e.post.author for e in seen] == ["ghost"] * 3 and rc.calls.count("users.info") == 1


async def test_a_direct_room_with_the_bot_alone_is_named_for_the_bot_both_ways(rc):
    connector, _ = _connector(rc)
    alone = rc.room("", kind="d", members=[rc.ids["laomei"]])
    rooms = await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert [(r.name, r.kind) for r in rooms if r.id == alone] == [("laomei_bot", "dm")]
    assert (await connector.room(alone)).name == "laomei_bot"
    await connector.stop()


async def test_a_resync_lists_the_rooms_again_so_a_join_or_a_leave_during_the_outage_is_an_event(connected, caplog,
                                                                                                 monkeypatch):
    """The stream does not replay ``subscriptions-changed`` for an outage: the list is
    the truth at reconnect, and the outage of a room joined meanwhile is read too."""
    monkeypatch.setattr(connector_module, "RESYNC_BACKOFF", 0.001)  # the last reconnect's walks fail three times
    connector, rc, seen, _ = connected
    glin, laomei = rc.ids["glin"], rc.ids["laomei"]
    joined = rc.room("joined-meanwhile", members=[glin, laomei])
    rc.members["r02"].remove(laomei)  # kicked from the private group while the socket was down
    connector.watch(joined, ROSTER)
    first = rc.message(joined, glin, "@laomei_bot are you there")
    await rc.sockets[0].on_reconnect()
    assert seen[:2] == [Membership("r02", "laomei_bot", False), Membership(joined, "laomei_bot", True, created=False)]
    assert [e.post.id for e in seen[2:]] == [first["_id"]]  # the new room's newest page, walked after the events
    assert "r02" not in connector._bots["laomei_bot"].rooms and joined in connector._bots["laomei_bot"].rooms
    dm = rc.room("", kind="d", members=[glin, laomei])
    await rc.sockets[0].on_reconnect()
    assert seen[-1] == Membership(dm, "laomei_bot", True, created=True)  # a direct room made around the bot
    seen.clear()
    rc.failure = httpx.ConnectError("down")
    with caplog.at_level(logging.WARNING):
        await rc.sockets[0].on_reconnect()
    assert seen == [] and "rooms not listed after the reconnect" in caplog.text
    assert dm in connector._bots["laomei_bot"].rooms  # the set as it was


async def test_a_full_page_of_one_millisecond_is_said_to_be_cut(connected, caplog):
    connector, rc, seen, _ = connected
    burst = rc._ms + 500
    for i in range(8):
        rc.message("r01", rc.ids["glin"], f"burst {i}", ms=burst)
    with caplog.at_level(logging.WARNING):
        page = await connector.history("r01", limit=5)
    assert len(page) == 6 and "messages or more in one millisecond" in caplog.text  # the server's cut, said


async def test_stop_cancels_a_running_resync_and_a_reconnect_cancels_the_last_one():
    record: list = []
    started: list = []
    cancelled: list = []
    release = asyncio.Event()

    async def on_frame(frame):
        pass

    def resync():
        started.append(1)

        async def walk():
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.append(1)
                raise
        return walk()

    async def refresh():
        pass

    async with websockets.serve(_DDPServer(record), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame, resync, refresh=refresh)
        ws.reconnect_delay = 0.01
        await ws.start()
        for drop in (1, 2):  # two drops: the first walk, still waiting, is cancelled by the second reconnect
            await ws._ws.close()
            for _ in range(200):
                await asyncio.sleep(0.01)
                if len(started) == drop and len(cancelled) == drop - 1:
                    break
        assert started == [1, 1] and cancelled == [1]
        await ws.stop()  # the walk still waiting is cancelled with the connection
        assert cancelled == [1, 1] and ws._resync is None


async def test_a_frame_of_the_new_connection_waits_for_the_resync_while_pings_are_answered():
    record: list = []
    handled: list = []
    release = asyncio.Event()

    async def on_frame(frame):
        handled.append(frame["collection"])

    def resync():
        async def walk():
            await release.wait()  # a long walk under the limiter
        return walk()

    async def refresh():
        pass

    message = {"msg": "changed", "collection": "stream-room-messages", "id": "id",
               "fields": {"eventName": "__my_messages__", "args": [{"_id": "live"}, {}]}}
    server_side = _DDPServer(record, after_ready=[message, {"msg": "ping"}])
    async with websockets.serve(server_side, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame, resync, refresh=refresh)
        ws.reconnect_delay = 0.01
        await ws.start()
        await asyncio.sleep(0.05)
        assert handled == ["stream-room-messages"]  # the first connection's: no resync to wait for
        await ws._ws.close()
        for _ in range(200):
            await asyncio.sleep(0.01)
            if len(server_side.pongs) >= 2:
                break
        assert len(server_side.pongs) == 2 and handled == ["stream-room-messages"]  # pinged and answered; the frame waits
        release.set()
        await asyncio.sleep(0.05)
        assert handled == ["stream-room-messages"] * 2  # after the walk
        await ws.stop()


async def test_a_room_read_empty_at_open_has_its_whole_outage_read_by_a_resync(connected):
    connector, rc, seen, _ = connected
    assert await connector.history("r02") == []  # the daemon's backfill of a room with nothing in it yet
    connector.watch("r02", ROSTER)
    missed = [rc.message("r02", rc.ids["glin"], f"missed {i}") for i in range(130)]  # more than two pages
    await rc.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == [m["msg"] for m in missed]


async def test_frames_of_a_dropped_connection_are_not_handled_after_the_reconnect():
    """A frame still queued, or held while the handler waits, when its connection drops
    would be applied after the relist and undo what it found; the resync and the
    relist cover what the frame carried."""
    record: list = []
    handled: list = []
    release = asyncio.Event()
    resyncs: list = []

    async def on_frame(frame):
        handled.append(frame["fields"]["args"][0]["_id"])
        if frame["fields"]["args"][0]["_id"] == "first":
            await release.wait()  # a slow handler: the next frame waits in the queue

    def resync():
        resyncs.append(1)

        async def walk():
            pass
        return walk()

    async def refresh():
        pass

    def message(mid):
        return {"msg": "changed", "collection": "stream-room-messages", "id": "id",
                "fields": {"eventName": "__my_messages__", "args": [{"_id": mid}, {}]}}

    server_side = _DDPServer(record, after_ready=[message("first"), message("second")])
    async with websockets.serve(server_side, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = RocketChatDDP(f"http://127.0.0.1:{port}", "u1", "laomei_bot", lambda: "tok", on_frame, resync, refresh=refresh)
        ws.reconnect_delay = 0.01
        await ws.start()
        await asyncio.sleep(0.05)
        assert handled == ["first"]  # in the handler; "second" queued behind it
        server_side.after_ready = [message("third")]
        await ws._ws.close()  # the connection drops with "second" still queued
        for _ in range(200):
            await asyncio.sleep(0.01)
            if resyncs:
                break
        release.set()
        await asyncio.sleep(0.05)
        assert handled == ["first", "third"]  # "second" belonged to the dropped connection: not handled
        await ws.stop()


async def test_a_membership_change_the_daemon_could_not_take_at_the_reconnect_is_found_again_at_the_next(connected, caplog):
    connector, rc, seen, _ = connected
    glin, laomei = rc.ids["glin"], rc.ids["laomei"]
    joined = rc.room("joined-meanwhile", members=[glin, laomei])
    original = connector.on_event

    async def refusing(event):
        if isinstance(event, Membership):
            raise OSError("state: no space left on device")
        await original(event)

    connector.on_event = refusing
    with caplog.at_level(logging.ERROR):
        await rc.sockets[0].on_reconnect()
    assert "a membership change found at the reconnect was not taken" in caplog.text
    connector.on_event = original
    await rc.sockets[0].on_reconnect()
    assert seen == [Membership(joined, "laomei_bot", True, created=False)]
