"""The Mattermost connector against a Mattermost in memory: the handful of v4
endpoints the connector calls, served by an httpx transport, and a websocket stand-in
the test feeds frames to. The server's shapes are the ones the docker probe
recorded on 11.x (newest-first pages, ``before``/``after`` by post id, JSON-encoded
``data.post`` on the wire, ``is_bot`` only on bot accounts)."""

from __future__ import annotations

import asyncio
import json
import logging
import ssl
from pathlib import Path

import httpx
import pytest
import websockets
import yaml
from aiohttp import web

from coop.config import parse
from coop.connectors.base import AccountRefused, Credential, Membership, Posted
from coop.connectors.mattermost.connector import MattermostConnector, insecure_context
from coop.connectors.mattermost.normalize import normalize
from coop.connectors.mattermost.rest import MattermostREST, PasswordRefused, _refusal_reason
from coop.connectors.mattermost.websocket import AuthenticationRefused, MattermostWebSocket
from coop.doorbell.tls import server_context
from coop.room.attachments import AttachmentRefused
from coop.room.model import Upload
from coop.room.platform import PlatformError, RefusedAttachment, RefusedPost
from coop.room.roster import Roster

SERVER = parse(yaml.safe_load("""
servers:
  lab:
    type: mattermost
    url: https://mm.example
    team: lab
    owners: [glin]
    bots:
      laomei:  {username: laomei_bot, token_file: a.tok}
      wavebro: {username: wavebro_bot, token_file: b.tok}
      muse:    {username: muse}
agents:
  laomei:  {type: remote, token_file: a.agent}
  wavebro: {type: remote, token_file: b.agent}
"""), Path("/srv")).servers["lab"]

ROSTER = Roster(("laomei_bot", "wavebro_bot", "muse"), {"laomei_bot": frozenset({"glin"}), "wavebro_bot": frozenset({"glin"}),
                                                       "muse": frozenset()}, frozenset())


class FakeMattermost:
    """Users, channels, memberships and posts, behind the endpoints the connector calls."""

    def __init__(self) -> None:
        self.users: dict[str, dict] = {}
        self.tokens: dict[str, str] = {}  # token -> user id
        self.passwords: dict[str, str] = {}  # username -> password, for ``POST /users/login``
        self.sessions: list[str] = []  # the session tokens logins handed out
        self.logins = 0  # successful
        self.login_attempts = 0
        self.requests = 0  # every request the server saw, logins included
        self.login_failure: int | None = None  # a status ``POST /users/login`` answers with instead
        self.inactive: set[str] = set()  # usernames whose login the server refuses as deactivated
        self.channels: dict[str, dict] = {}
        self.members: dict[str, list[str]] = {}
        self.posts: dict[str, list[dict]] = {}
        self.files: dict[str, bytes] = {}
        self.uploads: list[dict] = []  # what ``POST /files`` received: the headers and query a real server sees
        self.refuse_posts = False
        self.refuse_files = False
        self.upload_html = False  # ``POST /files`` answers a proxy's page with a 200
        self.failure: Exception | None = None  # raised by every request while set: the server is unreachable
        self.not_found = False  # every request answers 404
        self.html = False  # every request answers 200 with a page, as a proxy in the way does
        self._ms = 1_700_000_000_000
        self._n = 0
        self.sockets: list[FakeSocket] = []

    def user(self, username: str, is_bot: bool = False, token: str | None = None) -> str:
        uid = f"u{len(self.users) + 1:02d}"
        self.users[uid] = {"id": uid, "username": username, "first_name": username.title(), "nickname": ""}
        if is_bot:
            self.users[uid]["is_bot"] = True
        if token:
            self.tokens[token] = uid
        return uid

    def channel(self, name: str, kind: str = "O", members: list[str] = (), team_id: str = "team1") -> str:
        cid = f"c{len(self.channels) + 1:02d}"
        self.channels[cid] = {"id": cid, "name": name, "display_name": name, "type": kind, "team_id": team_id,
                              "delete_at": 0}
        self.members[cid] = list(members)
        self.posts[cid] = []
        return cid

    def post(self, channel_id: str, user_id: str, message: str, root_id: str = "", files=(), kind: str = "") -> dict:
        self._n += 1
        self._ms += 7
        post = {"id": f"p{self._n:03d}", "channel_id": channel_id, "user_id": user_id, "message": message,
                "root_id": root_id, "create_at": self._ms, "type": kind, "props": {},
                "metadata": {"files": [{"id": f["id"], "name": f["name"], "mime_type": "text/plain", "size": 5}
                                       for f in files]}}
        self.posts[channel_id].append(post)
        return post

    async def deliver(self, post: dict) -> None:
        """What the server broadcasts: every member's socket gets the ``posted`` frame."""
        for sock in self.sockets:
            if sock.user_id in self.members[post["channel_id"]]:
                await sock.feed({"event": "posted", "data": {"post": json.dumps(post), "channel_type": "O"},
                                 "broadcast": {"channel_id": post["channel_id"]}})

    def expire_sessions(self) -> None:
        """Every session token stops working: the next call with one answers 401."""
        for token in self.sessions:
            self.tokens.pop(token, None)
        self.sessions.clear()

    # the transport
    def _canned(self) -> httpx.Response | None:
        """The whole server's state: unreachable, gone, or a proxy's page in the way."""
        if self.failure is not None:
            raise self.failure
        if self.not_found:
            return httpx.Response(404, json={"message": "nothing here"})
        if self.html:
            return httpx.Response(200, text="<html>sign in</html>")
        return None

    async def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        await asyncio.sleep(0)  # concurrent requests interleave, as on a network
        canned = self._canned()
        if canned is not None:
            return canned
        if request.url.path == "/api/v4/users/login" and request.method == "POST":
            return self._login(request)
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        me = self.tokens.get(token)
        if me is None:
            return httpx.Response(401, json={"message": "bad token"})
        path = request.url.path.removeprefix("/api/v4")
        parts = path.strip("/").split("/")
        if parts[0] == "users":
            return self._users(path, parts, request, me)
        if parts[0] == "channels":
            return self._channels(parts, dict(request.url.params))
        if path == "/posts" and request.method == "POST":
            return self._create_post(request, me)
        if path == "/files" and request.method == "POST":
            return self._upload(request)
        if parts[0] == "files" and len(parts) == 2:
            return httpx.Response(200, content=self.files[parts[1]])
        if parts[0] == "posts" and len(parts) == 2 and request.method == "GET":
            found = next((p for posts in self.posts.values() for p in posts if p["id"] == parts[1]), None)
            return httpx.Response(200, json=found) if found else httpx.Response(404, json={"message": "Unable to get the post."})
        return httpx.Response(404, json={"message": f"no route {path}"})

    def _login(self, request: httpx.Request) -> httpx.Response:
        """The session token comes back in the ``Token`` header, as Mattermost's does."""
        self.login_attempts += 1
        if self.login_failure is not None:
            return httpx.Response(self.login_failure, json={"message": "the server's own trouble"})
        body = json.loads(request.content)
        uid = next((u for u, d in self.users.items() if d["username"] == body.get("login_id")), None)
        if uid is None or self.passwords.get(body["login_id"]) != body.get("password"):
            return httpx.Response(401, json={"message": "Enter a valid email or username and/or password."})
        if body["login_id"] in self.inactive:  # ``checkUserNotDisabled``: the id is the server's, the text is not
            return httpx.Response(401, json={"id": "api.user.login.inactive.app_error", "status_code": 401,
                                             "message": "Login failed because your account has been deactivated."})
        self.logins += 1
        token = f"sess-{self.logins}"
        self.tokens[token] = uid
        self.sessions.append(token)
        return httpx.Response(200, headers={"Token": token}, json=self.users[uid])

    def _create_post(self, request: httpx.Request, me: str) -> httpx.Response:
        if self.refuse_posts:
            return httpx.Response(403, json={"message": "no"})
        body = json.loads(request.content)
        files = [{"id": fid, "name": self.uploads[int(fid[1:]) - 1]["filename"]} for fid in body.get("file_ids", [])]
        post = self.post(body["channel_id"], me, body["message"], body.get("root_id", ""), files=files)
        asyncio.get_running_loop().create_task(self.deliver(post))
        return httpx.Response(201, json=post)

    def _upload(self, request: httpx.Request) -> httpx.Response:
        """The simple form of ``POST /files``: the file as the body, ``channel_id`` and
        ``filename`` as query parameters, a ``Content-Length`` the server insists on."""
        if self.refuse_files:
            return httpx.Response(413, json={"message": "Unable to upload file. File is too large."})
        if self.upload_html:
            return httpx.Response(200, text="<html>sign in</html>")
        params = dict(request.url.params)
        if "Content-Length" not in request.headers or request.headers.get("Transfer-Encoding") == "chunked":
            return httpx.Response(400, json={"message": "content length required"})
        fid = f"f{len(self.uploads) + 1}"
        self.files[fid] = request.content
        self.uploads.append({"filename": params.get("filename"), "channel_id": params.get("channel_id"),
                             "read_timeout": request.extensions.get("timeout", {}).get("read"),
                             "content_type": request.headers.get("Content-Type"),
                             "content_length": request.headers.get("Content-Length")})
        return httpx.Response(201, json={"file_infos": [{"id": fid, "name": params.get("filename"), "size": len(request.content)}]})

    def _users(self, path: str, parts: list[str], request: httpx.Request, me: str) -> httpx.Response:
        if path == "/users/me":
            return httpx.Response(200, json=self.users[me])
        if path == "/users/me/teams":
            return httpx.Response(200, json=[{"id": "team1", "name": "lab"}, {"id": "team2", "name": "other"}])
        if path == "/users/ids":
            return httpx.Response(200, json=[self.users[u] for u in json.loads(request.content) if u in self.users])
        if len(parts) == 3 and parts[2] == "channels":
            return httpx.Response(200, json=[c for cid, c in self.channels.items() if parts[1] in self.members[cid]])
        if len(parts) == 2:
            return httpx.Response(200 if parts[1] in self.users else 404, json=self.users.get(parts[1], {}))
        return httpx.Response(404, json={"message": f"no route {path}"})

    def _channels(self, parts: list[str], params: dict) -> httpx.Response:
        if len(parts) == 2:
            return httpx.Response(200, json=self.channels[parts[1]])
        if parts[2] == "members":
            page, per_page = int(params.get("page", 0)), int(params.get("per_page", 200))
            users = self.members[parts[1]][page * per_page:(page + 1) * per_page]
            return httpx.Response(200, json=[{"user_id": u, "channel_id": parts[1]} for u in users])
        if parts[2] == "posts":
            return self._page(parts[1], params)
        return httpx.Response(404, json={"message": "no route"})

    def _page(self, channel_id: str, params: dict) -> httpx.Response:
        posts = list(self.posts[channel_id])
        ids = [p["id"] for p in posts]
        if "before" in params:
            posts = posts[:ids.index(params["before"])]
        per_page = int(params.get("per_page", 60))
        if "after" in params:
            posts = posts[ids.index(params["after"]) + 1:][:per_page]  # the chunk nearest the anchor
        else:
            posts = posts[-per_page:]
        order = [p["id"] for p in reversed(posts)]
        return httpx.Response(200, json={"order": order, "posts": {p["id"]: p for p in posts},
                                         "prev_post_id": "", "next_post_id": ""})


class FakeSocket:
    """Stands in for :class:`MattermostWebSocket`: frames the test feeds reach the
    connector's handler; a reconnect is simulated by calling ``on_reconnect``."""

    def __init__(self, server: FakeMattermost):
        self._server = server
        self.user_id = ""
        self.typed: list[tuple[str, str | None]] = []
        self.stopped = False
        self.down: str | None = None  # what ``health`` answers: the real socket's "reconnecting since …"
        self.on_start: list[dict] = []  # frames the handshake hands over before ``start`` returns

    def __call__(self, url, token, on_frame, on_reconnect=None, tls=None, refresh=None):
        self.token, self.tls, self.refresh = token, tls, refresh  # ``token`` is the provider the connector hands over
        self.user_id = self._server.tokens[token()]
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

    async def typing(self, channel_id: str, parent_id: str | None = None) -> None:
        self.typed.append((channel_id, parent_id))

    def health(self) -> str | None:
        return self.down

    async def feed(self, frame: dict) -> None:
        if getattr(self, "held", None) is not None:
            self.held.append(frame)
            return
        await self.on_frame(frame)


@pytest.fixture
def mm():
    server = FakeMattermost()
    glin = server.user("glin")
    laomei = server.user("laomei_bot", is_bot=True, token="tok-laomei")
    wavebro = server.user("wavebro_bot", is_bot=True, token="tok-wavebro")
    muse = server.user("muse")  # a bot on another gateway, as a plain account
    hook = server.user("hook", is_bot=True)
    server.channel("team", members=[glin, laomei, wavebro, muse, hook])
    server.channel("elsewhere", members=[glin, laomei], team_id="team2")  # another team: not served
    server.channel(f"{glin}__{laomei}", kind="D", members=[glin, laomei])
    server.ids = {"glin": glin, "laomei": laomei, "wavebro": wavebro, "muse": muse, "hook": hook}
    return server


@pytest.fixture
async def connected(mm):
    seen: list = []

    async def on_event(event):
        seen.append(event)

    connector = MattermostConnector(SERVER, on_event, transport=httpx.MockTransport(mm.handle),
                                    websocket=FakeSocket(mm))
    rooms = await connector.add_bot("laomei_bot", Credential(token="tok-laomei"))
    connector.watch("c01", ROSTER)
    await connector.members("c01")
    yield connector, mm, seen, rooms
    await connector.stop()


async def test_post_text_is_the_posts_message_now_none_for_a_404_and_a_platform_error_when_the_server_is_down(connected):
    connector, mm, _, _ = connected
    post = mm.post("c01", mm.ids["glin"], "first line\nsecond")
    assert await connector.post_text("laomei_bot", post["id"]) == "first line\nsecond"
    assert await connector.post_text("laomei_bot", "p-gone") is None  # a 404: deleted (a 403, not the account's, is an error)
    mm.failure = httpx.ConnectError("down")
    with pytest.raises(PlatformError, match="post p001: down"):
        await connector.post_text("laomei_bot", post["id"])
    mm.failure = httpx.ReadError("")  # the kind httpx raises with no text of its own: the type says what happened
    with pytest.raises(PlatformError, match="post p001: ReadError"):
        await connector.post_text("laomei_bot", post["id"])
    mm.failure = None


async def test_a_post_with_files_uploads_each_streamed_with_its_length_then_posts_their_ids(connected):
    connector, mm, seen, _ = connected

    async def two_chunks():
        yield b"hel"
        yield b"lo"

    post = await connector.post("laomei_bot", "c01", "the file", None,
                                files=(Upload("a.txt", "text/plain", 5, two_chunks()), Upload.of("b.bin", b"zz")))
    assert [(u["filename"], u["channel_id"], u["content_type"], u["content_length"]) for u in mm.uploads] == [
        ("a.txt", "c01", "text/plain", "5"), ("b.bin", "c01", "application/octet-stream", "2")]
    assert mm.files["f1"] == b"hello" and [a.name for a in post.attachments] == ["a.txt", "b.bin"]
    assert {u["read_timeout"] for u in mm.uploads} == {120.0}  # the transfer timeout, not the client's 30 s
    connector.transfer_timeout = 7
    await connector.post("laomei_bot", "c01", "again", None, files=(Upload.of("c.bin", b"c"),))
    assert mm.uploads[-1]["read_timeout"] == 7
    mm.refuse_files = True
    with pytest.raises(RefusedAttachment, match="refused the file c.txt: 413"):
        await connector.post("laomei_bot", "c01", "once more", None, files=(Upload.of("c.txt", b"c"),))
    assert len(mm.posts["c01"]) == 2  # nothing posted for a refused file


async def test_files_uploaded_before_a_later_failure_are_said_to_stay_on_the_server(connected, caplog):
    connector, mm, seen, _ = connected
    first = Upload.of("ok.txt", b"ok")

    async def refused_second():
        yield b"x"
        raise AttachmentRefused("attachment two.bin is over the limit", "two.bin")

    with caplog.at_level("WARNING"), pytest.raises(AttachmentRefused):
        await connector.post("laomei_bot", "c01", "x", None, files=(first, Upload("two.bin", "", 2, refused_second())))
    assert mm.files["f1"] == b"ok" and len(mm.posts["c01"]) == 0
    assert any("files f1 uploaded for a post that was not made stay on the server unattached" in r.message
               for r in caplog.records)


async def test_an_upload_answered_with_a_page_instead_of_json_is_a_platform_error(connected):
    connector, mm, seen, _ = connected
    mm.upload_html = True
    with pytest.raises(PlatformError, match="not JSON"):
        await connector.post("laomei_bot", "c01", "x", None, files=(Upload.of("a.txt", b"a"),))


async def test_what_the_gateways_limits_raise_while_a_file_is_read_passes_through_the_upload(connected):
    connector, mm, seen, _ = connected

    async def over():
        yield b"x"
        raise AttachmentRefused("attachment x.bin is over the limit")

    with pytest.raises(AttachmentRefused):
        await connector.post("laomei_bot", "c01", "x", None, files=(Upload("x.bin", "", 2, over()),))
    assert mm.uploads == [] and len(mm.posts["c01"]) == 0


async def test_add_bot_lists_the_teams_rooms_and_dms_with_the_counterparts_name(connected):
    connector, mm, seen, rooms = connected
    assert [(r.id, r.name, r.kind) for r in rooms] == [("c01", "team", "channel"), ("c03", "glin", "dm")]
    with pytest.raises(ValueError, match="not 'wavebro_bot'"):
        await connector.add_bot("wavebro_bot", Credential(token="tok-laomei"))
    with pytest.raises(httpx.HTTPStatusError):
        await connector.add_bot("wavebro_bot", Credential(token="tok-nope"))


async def test_a_posted_frame_becomes_a_normalised_post_delivered_as_written(connected):
    connector, mm, seen, _ = connected
    post = mm.post("c01", mm.ids["glin"], "@laomei_bot and @muse: please look\nmute: @wavebro_bot")
    await mm.deliver(post)
    assert len(seen) == 1 and isinstance(seen[0], Posted) and seen[0].seen_by == "laomei_bot"
    found = seen[0].post
    assert found.author == "glin" and found.kind == "human" and found.author_role == ""
    assert found.text == "@laomei_bot and @muse: please look\nmute: @wavebro_bot"
    assert found.mentions == {"laomei_bot", "muse"} and found.controls.mute == ("wavebro_bot",)
    assert found.thread == found.id and found.position == (post["create_at"], post["id"])
    # a frame for a room nobody watches is dropped, a system post too
    await mm.deliver(mm.post("c02", mm.ids["glin"], "x"))
    await mm.deliver(mm.post("c01", mm.ids["glin"], "joined", kind="system_join_channel"))
    assert len(seen) == 1


async def test_kinds_come_from_the_roster_first_and_the_platform_last(connected):
    connector, mm, seen, _ = connected
    for who in ("muse", "hook", "laomei"):
        await mm.deliver(mm.post("c01", mm.ids[who], "hi"))
    kinds = {e.post.author: e.post.kind for e in seen}
    assert kinds == {"muse": "bot", "hook": "bot", "laomei_bot": "bot"}  # muse by roster, hook by is_bot
    members = {m.username: m for m in await connector.members("c01")}
    assert members["glin"].display_name == "Glin" and members["hook"].is_bot and not members["muse"].is_bot


async def test_history_pages_by_post_id_oldest_first_and_resync_re_emits_what_a_reconnect_missed(connected):
    connector, mm, seen, _ = connected
    posts = [mm.post("c01", mm.ids["glin"], f"n{i}") for i in range(7)]
    page = await connector.history("c01", limit=3)
    assert [p.text for p in page] == ["n4", "n5", "n6"]
    older = await connector.history("c01", before=page[0].position, limit=3)
    assert [p.text for p in older] == ["n1", "n2", "n3"]
    newer = await connector.history("c01", after=(posts[4]["create_at"], posts[4]["id"]))
    assert [p.text for p in newer] == ["n5", "n6"]
    await mm.deliver(posts[2])  # a live copy older than the history already read: the mark stays at n6
    mm.post("c01", mm.ids["glin"], "missed")
    await mm.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == ["n2", "missed"]


async def test_a_post_goes_out_as_written_and_comes_back_as_the_echo(connected):
    connector, mm, seen, _ = connected
    post = await connector.post("laomei_bot", "c01", "@wavebro_bot @glin done", None)
    assert mm.posts["c01"][-1]["message"] == "@wavebro_bot @glin done"
    assert post.author == "laomei_bot" and post.text == "@wavebro_bot @glin done" and post.thread == post.id
    await asyncio.sleep(0.01)
    assert [e.post.id for e in seen] == [post.id]  # the echo, for the room log to drop
    reply = await connector.post("laomei_bot", "c01", "in thread", post.id)
    assert reply.thread == post.id
    mm.refuse_posts = True
    with pytest.raises(RefusedPost):
        await connector.post("laomei_bot", "c01", "x", None)


async def test_membership_frames_name_the_username_and_track_the_bots_own_rooms(connected):
    connector, mm, seen, _ = connected
    sock = mm.sockets[0]
    await sock.feed({"event": "user_added", "data": {"user_id": mm.ids["wavebro"], "team_id": "team1"},
                     "broadcast": {"channel_id": "c01"}})
    await sock.feed({"event": "user_removed", "data": {"channel_id": "c02"}, "broadcast": {"user_id": mm.ids["laomei"]}})
    assert seen == [Membership("c01", "wavebro_bot", True), Membership("c02", "laomei_bot", False)]
    assert "c02" not in connector._bots["laomei_bot"].rooms
    await connector.typing("laomei_bot", "c01", "p001")
    await connector.typing("laomei_bot", "c01", "p001", False)  # no stop frame: the client clears it itself
    assert sock.typed == [("c01", None), ("c01", "p001")]  # the room's view and the thread's pane
    await connector.typing("nobody", "c01", None)  # best effort, never raises


async def test_a_new_direct_channel_is_the_bots_own_join_described_from_that_bots_side(connected):
    """Mattermost announces a new direct channel with ``direct_added`` (frame as probed on
    11.7: ``creator_id``/``teammate_id`` in data, the channel in broadcast, no user id), to
    both members, so the member is this connection's bot. ``room()`` then reads through
    the bot that joined, whose own join is tracked before the event is delivered, so the
    DM is named for the counterpart, not read through the first bot and named for the
    joining bot. The join is ``created``: the room was made around the bot."""
    connector, mm, seen, _ = connected
    await connector.add_bot("wavebro_bot", Credential(token="tok-wavebro"))
    glin, wavebro = mm.ids["glin"], mm.ids["wavebro"]
    dm = mm.channel(f"{wavebro}__{glin}", kind="D", members=[glin, wavebro])  # the joining bot's id first
    await mm.sockets[1].feed({"event": "direct_added", "data": {"creator_id": glin, "teammate_id": wavebro},
                              "broadcast": {"channel_id": dm}})
    assert seen[-1] == Membership(dm, "wavebro_bot", True, created=True) and dm in connector._bots["wavebro_bot"].rooms
    info = await connector.room(dm)
    assert (info.name, info.kind) == ("glin", "dm")
    await mm.sockets[1].feed({"event": "direct_added", "data": {"creator_id": glin, "teammate_id": wavebro},
                              "broadcast": {"channel_id": dm}})  # reopened: the connection knew the room
    assert seen[-1] == Membership(dm, "wavebro_bot", True, created=False)


async def test_a_new_group_message_is_the_members_own_join(connected):
    """``group_added`` goes to each member with the member in ``broadcast`` (probed on 11.7);
    a group's members cannot change afterwards, so this is its only join."""
    connector, mm, seen, _ = connected
    glin, laomei, wavebro = mm.ids["glin"], mm.ids["laomei"], mm.ids["wavebro"]
    group = mm.channel("glin, laomei_bot, wavebro_bot", kind="G", members=[glin, laomei, wavebro])
    await mm.sockets[0].feed({"event": "group_added", "data": {"teammate_ids": json.dumps([glin, wavebro])},
                              "broadcast": {"user_id": laomei, "channel_id": group}})
    assert seen[-1] == Membership(group, "laomei_bot", True, created=True) and group in connector._bots["laomei_bot"].rooms
    assert (await connector.room(group)).kind == "group"


async def test_a_post_in_a_room_the_bot_was_never_told_it_joined_is_a_warning(connected, caplog):
    connector, mm, seen, _ = connected
    glin, laomei = mm.ids["glin"], mm.ids["laomei"]
    unknown = mm.channel("later", members=[glin, laomei])
    with caplog.at_level("WARNING", logger="coop.connectors.mattermost.connector"):
        await mm.deliver(mm.post(unknown, glin, "anyone?"))
        await mm.deliver(mm.post("c03", glin, "unruled"))  # c03 is listed for the bot and hosted by no rule
        await mm.deliver(mm.post("c02", glin, "another team"))  # c02 is the bot's on team2: listed, not a room here
    assert [r.getMessage() for r in caplog.records] == [f"lab: 'laomei_bot' posted in {unknown}, a room it was not told it joined"]
    assert not any(isinstance(e, Posted) for e in seen[-2:])


async def test_room_wraps_a_platform_failure(connected):
    connector, mm, _, _ = connected
    mm.failure = httpx.ConnectError("down")
    with pytest.raises(PlatformError):
        await connector.room("c03")


async def test_files_are_fetched_and_the_dm_room_is_described_by_id(connected):
    connector, mm, seen, _ = connected
    mm.files["f1"] = b"hello"
    assert b"".join([c async for c in connector.fetch_file("laomei_bot", "f1")]) == b"hello"
    info = await connector.room("c03")
    assert info.name == "glin" and info.is_dm
    post = mm.post("c01", mm.ids["glin"], "see", files=({"id": "f1", "name": "a.txt"},))
    await mm.deliver(post)
    assert seen[-1].post.attachments[0].name == "a.txt" and seen[-1].post.attachments[0].id == "f1"


def test_normalize_is_pure_and_marks_webhooks_as_integrations():
    raw = {"id": "p1", "user_id": "u9", "message": "hi @laomei_bot", "create_at": 5000, "root_id": "",
           "type": "", "props": {"from_webhook": "true"}}
    post = normalize(raw, {"username": "ci", "is_bot": True}, ROSTER, {"laomei_bot"})
    assert post.kind == "integration" and post.text == "hi @laomei_bot" and post.mentions == {"laomei_bot"}
    assert post.time == 5.0 and post.position == (5000, "p1") and post.author == "ci"
    assert normalize({**raw, "type": "system_add_to_channel"}, {}, ROSTER, set()) is None


async def test_resync_pages_through_everything_the_socket_missed(connected):
    connector, mm, seen, _ = connected
    await mm.deliver(mm.post("c01", mm.ids["glin"], "last seen"))
    for i in range(130):
        mm.post("c01", mm.ids["glin"], f"missed {i}")
    await mm.sockets[0].on_reconnect()
    assert [e.post.text for e in seen][-1] == "missed 129" and len(seen) == 131


async def test_history_pages_past_a_page_of_system_posts(connected):
    connector, mm, seen, _ = connected
    real = [mm.post("c01", mm.ids["glin"], f"real {i}") for i in range(3)]
    for _ in range(60):
        mm.post("c01", mm.ids["glin"], "joined", kind="system_join_channel")
    page = await connector.history("c01", limit=60)
    assert [p.text for p in page] == ["real 0", "real 1", "real 2"] and page[0].id == real[0]["id"]
    assert await connector.history("c01", before=page[0].position) == []  # and the end is still the end


async def test_transport_failures_are_platform_errors_and_a_missing_file_a_key_error(connected):
    connector, mm, seen, _ = connected
    from coop.room.platform import PlatformError

    mm.failure = httpx.ConnectError("down")
    with pytest.raises(PlatformError):
        await connector.post("laomei_bot", "c01", "x", None)
    mm.failure, mm.html = None, True  # a 200 that is not JSON is the platform not answering, not a ValueError
    with pytest.raises(PlatformError):
        await connector.room("c01")
    mm.html = False
    mm.failure = httpx.ConnectError("down")
    with pytest.raises(PlatformError):
        await anext(connector.fetch_file("laomei_bot", "f1"))
    with pytest.raises(PlatformError):
        await connector.history("c01")
    mm.failure, mm.not_found = None, True
    with pytest.raises(KeyError):
        await anext(connector.fetch_file("laomei_bot", "f1"))


async def test_a_live_post_during_the_resync_does_not_move_the_floor_the_outage_is_read_from(connected, monkeypatch):
    # the socket is live again while the resync still walks the outage: a post it delivers
    # now is newer than everything missed, and must not become where the next page starts
    connector, mm, seen, _ = connected
    await mm.deliver(mm.post("c01", mm.ids["glin"], "last seen"))
    for i in range(130):
        mm.post("c01", mm.ids["glin"], f"missed {i}")
    original, delivered = connector.on_event, False

    async def on_event(event):
        nonlocal delivered
        await original(event)
        if not delivered and getattr(event, "post", None) is not None and event.post.text == "missed 0":
            delivered = True
            await mm.deliver(mm.post("c01", mm.ids["glin"], "live again"))

    monkeypatch.setattr(connector, "on_event", on_event)
    await mm.sockets[0].on_reconnect()
    missed = [e.post.text for e in seen if e.post.text.startswith("missed")]
    assert missed == [f"missed {i}" for i in range(130)]


async def test_resync_starts_after_the_startup_history_when_no_live_post_came_yet(connected):
    connector, mm, seen, _ = connected
    mm.post("c01", mm.ids["glin"], "seen at start")
    await connector.history("c01")  # the daemon's backfill at open
    for i in range(70):
        mm.post("c01", mm.ids["glin"], f"during the outage {i}")
    await mm.sockets[0].on_reconnect()
    assert [e.post.text for e in seen] == [f"during the outage {i}" for i in range(70)]


async def test_members_are_paged_past_two_hundred(connected):
    connector, mm, seen, _ = connected
    for i in range(250):
        uid = mm.user(f"member{i}")
        mm.members["c01"].append(uid)
    found = await connector.members("c01")
    assert len(found) == 255 and any(m.username == "member249" for m in found)


async def test_a_member_refresh_sees_a_nickname_edited_since_the_last_one(connected):
    """The user documents are fetched again at each member refresh (one call for the
    room), so a nickname set on the platform to make a name resolvable reaches the
    classifier at the next join or leave, not at the next restart (design §5.1)."""
    connector, mm, seen, _ = connected
    assert {m.username: m.nickname for m in await connector.members("c01")}["glin"] == ""
    mm.users[mm.ids["glin"]]["nickname"] = "老哥"
    assert {m.username: m.nickname for m in await connector.members("c01")}["glin"] == "老哥"


async def test_a_group_message_is_a_room_not_a_one_to_one_dm(mm):
    glin, laomei, wavebro = mm.ids["glin"], mm.ids["laomei"], mm.ids["wavebro"]
    mm.channel("glin, laomei_bot, wavebro_bot", kind="G", members=[glin, laomei, wavebro])
    seen = []

    async def on_event(event):
        seen.append(event)
    connector = MattermostConnector(SERVER, on_event, transport=httpx.MockTransport(mm.handle), websocket=FakeSocket(mm))
    rooms = await connector.add_bot("laomei_bot", Credential(token="tok-laomei"))
    group = next(r for r in rooms if r.name == "glin, laomei_bot, wavebro_bot")
    assert group.kind == "group" and not group.is_dm and next(r for r in rooms if r.id == "c03").is_dm
    mm.failure = httpx.ConnectError("down")
    with pytest.raises(PlatformError):
        await connector.members("c01")
    await connector.stop()


# ── credentials and TLS ─────────────────────────────────────────────────────


async def _no_event(event):
    pass


def _connector(mm: FakeMattermost, server=SERVER) -> tuple[MattermostConnector, FakeSocket]:
    socket = FakeSocket(mm)
    return MattermostConnector(server, _no_event, transport=httpx.MockTransport(mm.handle), websocket=socket), socket


async def test_a_password_logs_in_and_the_socket_authenticates_with_the_session_token(mm):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, socket = _connector(mm)
    rooms = await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert {r.name for r in rooms} == {"team", "glin"}  # the channel and the DM, as with a token
    assert mm.logins == 1 and socket.token() == "sess-1"
    await connector.stop()


async def test_a_wrong_password_fails_the_bot_at_add_bot(mm):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, _ = _connector(mm)
    with pytest.raises(PasswordRefused, match="401"):
        await connector.add_bot("laomei_bot", Credential(password="nope"))
    assert mm.logins == 0 and connector._bots == {}


async def test_an_expired_session_is_renewed_once_and_the_call_made_again(mm, caplog):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, socket = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("c01", ROSTER)
    mm.expire_sessions()
    with caplog.at_level(logging.WARNING, logger="coop.connectors.mattermost.rest"):
        members = await connector.members("c01")
    assert {m.username for m in members} >= {"glin", "laomei_bot"}
    assert mm.logins == 2 and socket.token() == "sess-2"  # the socket's next connect uses the new one
    assert any("logging in again" in r.getMessage() for r in caplog.records)
    await connector.stop()


async def test_a_refused_bearer_token_is_not_retried(mm):
    connector, _ = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(token="tok-laomei"))
    connector.watch("c01", ROSTER)
    del mm.tokens["tok-laomei"]  # revoked
    with pytest.raises(Exception, match="401"):
        await connector.members("c01")
    assert mm.login_attempts == 0
    await connector.stop()


async def test_concurrent_calls_on_an_expired_session_log_in_once(mm):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, _ = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("c01", ROSTER)
    mm.expire_sessions()
    first, second = await asyncio.gather(connector.members("c01"), connector.members("c01"))
    assert {m.username for m in first} == {m.username for m in second} >= {"glin"}
    assert mm.login_attempts == 2  # the first login, then one renewal shared by both calls


def test_the_socket_gets_an_unverifying_context_only_for_an_unverified_https_server(mm):
    text = yaml.safe_dump({"servers": {"lab": {"type": "mattermost", "url": "https://mm.example", "team": "lab",
                                                "bots": {"laomei": {"username": "laomei_bot", "token_file": "a.tok"}},
                                                "verify_tls": False}},
                           "agents": {"laomei": {"type": "remote", "token_file": "a.agent"}}})
    unverified = parse(yaml.safe_load(text), Path("/srv")).servers["lab"]
    plain = parse(yaml.safe_load(text.replace("https://", "http://")), Path("/srv")).servers["lab"]

    async def connect(server):
        connector, socket = _connector(mm, server)
        await connector.add_bot("laomei_bot", Credential(token="tok-laomei"))
        await connector.stop()
        return socket.tls

    assert asyncio.run(connect(SERVER)) is None
    context = asyncio.run(connect(unverified))
    assert isinstance(context, ssl.SSLContext) and context.verify_mode == ssl.CERT_NONE and not context.check_hostname
    assert asyncio.run(connect(plain)) is None  # an ``ssl`` argument is an error for ``ws://``


@pytest.fixture
async def https_mattermost(cert):
    """A real TLS listener with the self-signed certificate, answering ``/users/me``."""
    async def me(request):
        return web.json_response({"id": "u1", "username": "laomei_bot"})

    app = web.Application()
    app.router.add_get("/api/v4/users/me", me)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=server_context(*cert))
    await site.start()
    host, port = runner.addresses[0][:2]
    yield f"https://{host}:{port}"
    await runner.cleanup()


async def test_the_rest_client_refuses_a_self_signed_certificate_unless_told_not_to_verify(https_mattermost):
    verifying = MattermostREST(https_mattermost, "laomei_bot", Credential(token="t"))
    with pytest.raises(httpx.ConnectError, match="CERTIFICATE_VERIFY_FAILED|certificate verify failed"):
        await verifying.me()
    await verifying.close()
    unverifying = MattermostREST(https_mattermost, "laomei_bot", Credential(token="t"), verify=False)
    assert (await unverifying.me())["username"] == "laomei_bot"
    await unverifying.close()


async def test_the_websocket_refuses_a_self_signed_certificate_unless_given_the_unverifying_context(cert):
    challenges: list[dict] = []

    async def handler(connection):
        challenges.append(json.loads(await connection.recv()))
        await asyncio.sleep(5)

    async def nothing(frame):
        pass

    async with websockets.serve(handler, "127.0.0.1", 0, ssl=server_context(*cert)) as server:
        url = f"https://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        verifying = MattermostWebSocket(url, lambda: "t", nothing)
        with pytest.raises(ssl.SSLCertVerificationError):
            await verifying.start()
        unverifying = MattermostWebSocket(url, lambda: "t", nothing, tls=insecure_context())
        await unverifying.start()
        await unverifying.stop()
    assert challenges == [{"seq": 1, "action": "authentication_challenge", "data": {"token": "t"}}]


async def test_an_upload_on_an_expired_session_fails_once_and_renews_the_session_for_the_next(mm):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, _ = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("c01", ROSTER)
    mm.expire_sessions()

    def chunks():
        async def gen():
            yield b"hello"
        return gen()

    with pytest.raises(RefusedAttachment, match="401"):  # these chunks are spent: said as the platform's refusal
        await connector.post("laomei_bot", "c01", "the file", None, files=(Upload("a.txt", "text/plain", 5, chunks()),))
    assert mm.login_attempts == 2
    post = await connector.post("laomei_bot", "c01", "the file", None, files=(Upload("a.txt", "text/plain", 5, chunks()),))
    assert post.attachments and mm.login_attempts == 2


async def test_adding_a_connected_bot_again_swaps_its_credential_and_a_refused_one_leaves_it_as_it_was(mm):
    """`coop reload` with a changed credential file: the new session and socket come up
    first, the old socket stops after. A credential the server refuses changes nothing.
    What the old socket missed — a leave, a join, the posts since — comes as after any
    outage, and a post the new socket delivers while it starts comes after it, not
    before (it would move the floor the outage is read from)."""
    mm.passwords["laomei_bot"] = "hunter2"
    seen: list = []

    async def on_event(event):
        seen.append(event)

    # the fixture's one fake is every connection's socket; the swap needs one per connection, as in production
    sockets = [FakeSocket(mm), FakeSocket(mm)]
    connector = MattermostConnector(SERVER, on_event, transport=httpx.MockTransport(mm.handle),
                                    websocket=lambda *a, **k: sockets.pop(0)(*a, **k))
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("c01", ROSTER)
    await connector.members("c01")
    await connector.history("c01")  # the startup read: the floor the outage is read from
    first = connector._bots["laomei_bot"]
    with pytest.raises(PasswordRefused):
        await connector.add_bot("laomei_bot", Credential(password="wrong"))
    assert connector._bots["laomei_bot"] is first and not first.ws.stopped and seen == []  # the old connection, untouched
    glin, laomei = mm.ids["glin"], mm.ids["laomei"]
    missed = mm.post("c01", glin, "@laomei_bot while you were out")  # the old socket was down for it
    joined = mm.channel("joined-meanwhile", members=[glin, laomei])
    mm.members["c03"].remove(laomei)
    live = mm.post("c01", glin, "and now you are back")  # delivered by the new socket as it starts
    sockets[0].on_start = [{"event": "posted", "data": {"post": json.dumps(live), "channel_type": "O"},
                            "broadcast": {"channel_id": "c01"}}]
    mm.passwords["laomei_bot"] = "rotated"
    rooms = await connector.add_bot("laomei_bot", Credential(password="rotated"))
    second = connector._bots["laomei_bot"]
    assert second is not first and first.ws.stopped and not second.ws.stopped and second.rest.token == mm.sessions[-1]
    assert [r.name for r in rooms] and connector.health() == {"laomei_bot": None}
    assert seen[:2] == [Membership("c03", "laomei_bot", False), Membership(joined, "laomei_bot", True, created=False)]
    assert [e.post.id for e in seen[2:] if isinstance(e, Posted) and e.room_id == "c01"] == [missed["id"], live["id"], live["id"]]  # the walk read both; the held frame once more, after: the room log drops the copy
    with pytest.raises(RuntimeError, match="closed"):
        await first.rest.me()  # the old client is closed, not left to the garbage collector
    await connector.stop()


async def test_a_swap_whose_new_socket_fails_to_start_leaves_the_old_connection_running(mm):
    class _StartFails(FakeSocket):
        async def start(self) -> None:
            raise OSError("the socket was refused")

    mm.passwords["laomei_bot"] = "hunter2"
    sockets = [FakeSocket(mm), _StartFails(mm)]
    connector = MattermostConnector(SERVER, _no_event, transport=httpx.MockTransport(mm.handle),
                                    websocket=lambda *a, **k: sockets.pop(0)(*a, **k))
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    first = connector._bots["laomei_bot"]
    with pytest.raises(OSError, match="refused"):
        await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    assert connector._bots["laomei_bot"] is first and not first.ws.stopped and connector.health() == {"laomei_bot": None}
    await connector.stop()


async def test_a_refused_login_says_what_the_server_said(mm):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, _ = _connector(mm)
    with pytest.raises(PasswordRefused, match="POST /users/login: 401: .*Enter a valid email"):
        await connector.add_bot("laomei_bot", Credential(password="nope"))


# ── #226 / #227: the session across reconnects, and a refused password ─────────

async def test_the_socket_refreshes_the_session_before_it_reconnects_so_the_challenge_carries_a_live_token(mm):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, socket = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    mm.expire_sessions()  # the server forgot the session; nothing has called REST since
    await socket.refresh()  # what ``_reconnect`` runs before the challenge
    assert socket.token() == "sess-2" and mm.logins == 2
    await connector.stop()


async def test_a_login_refused_because_the_account_is_deactivated_is_tried_again(mm, caplog):
    """The server refuses a deactivated account before it looks at the password and
    counts nothing: the refusal is the call's error, logins go on, and once the account
    is back the next reconnect's refresh logs in with no restart."""
    mm.passwords["laomei_bot"] = "hunter2"
    connector, socket = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("c01", ROSTER)
    mm.inactive.add("laomei_bot")
    mm.expire_sessions()
    with caplog.at_level(logging.DEBUG, logger="coop.connectors.mattermost.rest"):
        for _ in range(2):
            with pytest.raises(AccountRefused, match="POST /users/login: 401: api.user.login.inactive.app_error"):
                await socket.refresh()
        with pytest.raises(PlatformError, match="api.user.login.inactive.app_error"):
            await connector.members("c01")
        with pytest.raises(PlatformError, match="api.user.login.inactive.app_error"):  # not a RefusedPost
            await connector.post("laomei_bot", "c01", "x", None)
    assert mm.login_attempts == 5 and mm.logins == 1
    said = [r for r in caplog.records if "refused for the account, not the password" in r.getMessage()]
    assert [r.levelno for r in said] == [logging.WARNING] + [logging.DEBUG] * 3  # said once, not once a minute
    assert "Fix password_file" not in caplog.text
    assert connector.health() == {"laomei_bot": None}
    socket.down = "reconnecting since 2026-12-10 13:14:50: AccountRefused: POST /users/login: 401: api.user.login.inactive.app_error"
    assert connector.health() == {"laomei_bot": socket.down}  # the socket's line reaches status through the connector
    socket.down = None
    assert _refusal_reason(httpx.Response(401, text="<html>401</html>")) == ""  # a proxy's page: the password's, sticky
    mm.inactive.discard("laomei_bot")
    await socket.refresh()
    assert mm.logins == 2 and socket.token() == "sess-2"
    await connector.stop()


async def test_a_rotated_password_is_tried_once_and_every_later_call_fails_without_a_request(mm, caplog):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, socket = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    connector.watch("c01", ROSTER)
    mm.passwords["laomei_bot"] = "rotated"  # changed on the server, not in the file
    mm.expire_sessions()
    with caplog.at_level(logging.ERROR, logger="coop.connectors.mattermost.rest"):
        with pytest.raises(PlatformError, match="POST /users/login: 401"):  # the seam maps it, as any HTTPError
            await connector.members("c01")
        assert mm.login_attempts == 2  # the first login, then the one refusal
        seen = mm.requests
        for _ in range(3):  # a REST call, a post, a download, the socket's refresh: no request at all
            with pytest.raises(PlatformError, match="POST /users/login: 401"):
                await connector.members("c01")
            with pytest.raises(PlatformError, match="post: POST /users/login: 401"):  # not a RefusedPost: no status
                await connector.post("laomei_bot", "c01", "x", None)
            with pytest.raises(PlatformError, match="file f1: POST /users/login: 401"):
                await anext(connector.fetch_file("laomei_bot", "f1"))
            with pytest.raises(PasswordRefused):
                await socket.refresh()
        assert mm.requests == seen and mm.login_attempts == 2
    said = [r for r in caplog.records if "not logging in again" in r.getMessage()]
    assert len(said) == 1 and "Fix password_file and `coop reload`" in said[0].getMessage()
    socket.down = "reconnecting since 2026-12-10 13:14:50: PasswordRefused: POST /users/login: 401"  # down for the same reason
    assert connector.health()["laomei_bot"].startswith("login refused, not tried again until `coop reload`: POST /users/login: 401")  # the refusal wins
    await connector.stop()


@pytest.mark.parametrize("trouble", ["connection", 500, 503])
async def test_a_login_that_failed_for_the_servers_reasons_is_tried_again(mm, trouble):
    mm.passwords["laomei_bot"] = "hunter2"
    connector, _ = _connector(mm)
    if trouble == "connection":
        mm.failure = httpx.ConnectError("down")
        expected = httpx.ConnectError
    else:
        mm.login_failure = trouble
        expected = httpx.HTTPStatusError
    with pytest.raises(expected):
        await connector.add_bot("laomei_bot", Credential(password="hunter2"))
    mm.failure, mm.login_failure = None, None
    await connector.add_bot("laomei_bot", Credential(password="hunter2"))  # not held against the password
    assert mm.logins == 1
    await connector.stop()


async def test_a_token_credentials_dead_token_is_found_by_the_session_check_with_no_login(mm):
    connector, socket = _connector(mm)
    await connector.add_bot("laomei_bot", Credential(token="tok-laomei"))
    del mm.tokens["tok-laomei"]  # revoked
    with pytest.raises(httpx.HTTPStatusError, match="401"):
        await socket.refresh()
    assert mm.login_attempts == 0
    await connector.stop()


def _ack_server(record: list, close_after: set[int] = frozenset(), refuse: set[str] = frozenset(),
                fail: set[str] = frozenset(), silent: bool = False, post_before_ack: bool = False,
                after_ack: list | None = None):
    """A Mattermost-shaped websocket end: ``hello``, then the challenge's ack (``OK``; a
    ``FAIL`` for a token in ``fail``; a drop for one in ``refuse``, as 11.7.0 does for a
    dead one; nothing at all when ``silent``). Connections are numbered from 0 in the
    order they arrive; those in ``close_after`` are closed by the server after the ack."""
    connections = 0

    async def handler(connection):
        nonlocal connections
        n, connections = connections, connections + 1
        challenge = json.loads(await connection.recv())
        record.append(("challenge", challenge["data"]["token"]))
        if challenge["data"]["token"] in refuse:
            connection.transport.close()  # dropped, no close frame: what 11.7.0 does
            return
        if silent:
            await connection.wait_closed()
            return
        await connection.send(json.dumps({"event": "hello", "data": {"server_version": "11.7.0"}, "broadcast": {}, "seq": 0}))
        if challenge["data"]["token"] in fail:
            await connection.send(json.dumps({"status": "FAIL", "seq_reply": challenge["seq"],
                                              "error": {"id": "api.web_socket.invalid_token", "message": "no"}}))
            await connection.wait_closed()
            return
        if post_before_ack:  # a broadcast that beat the ack out of the server
            await connection.send(json.dumps({"event": "posted", "data": {"post": "{}"}, "broadcast": {}, "seq": 0}))
        await connection.send(json.dumps({"status": "OK", "seq_reply": challenge["seq"]}))
        for event in after_ack or ():  # what the server broadcasts once the connection is up
            await connection.send(json.dumps(event))
        if n in close_after:
            await asyncio.sleep(0.05)
            await connection.close()
            return
        await connection.wait_closed()  # until the client hangs up
    return handler


async def test_a_good_challenge_is_acknowledged_and_a_dead_token_is_refused_loudly():
    record: list = []
    frames: list = []

    async def on_frame(frame):
        frames.append(frame.get("event"))

    async with websockets.serve(_ack_server(record, refuse={"dead"}, fail={"bad"}, post_before_ack=True),
                                "127.0.0.1", 0) as server:
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        dead = MattermostWebSocket(url, lambda: "dead", on_frame)
        with pytest.raises(AuthenticationRefused, match="dropped after the authentication challenge"):
            await dead.start()
        bad = MattermostWebSocket(url, lambda: "bad", on_frame)
        with pytest.raises(AuthenticationRefused, match="authentication refused: .*invalid_token"):
            await bad.start()
        good = MattermostWebSocket(url, lambda: "good", on_frame)
        await good.start()
        await asyncio.sleep(0.02)
        await good.stop()
    assert record == [("challenge", "dead"), ("challenge", "bad"), ("challenge", "good")]
    # the events before an accepted ack reach the handler (not a posted); a refused connection's never do
    assert frames == ["hello"]


async def test_a_server_that_never_acks_is_assumed_to_have_accepted_and_said_once(monkeypatch, caplog):
    from coop.connectors.mattermost import websocket as ws_module

    monkeypatch.setattr(ws_module, "ACK_TIMEOUT", 0.05)
    record: list = []

    async def nothing(frame):
        pass

    async with websockets.serve(_ack_server(record, silent=True, close_after={0}), "127.0.0.1", 0) as server:
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        ws = MattermostWebSocket(url, lambda: "t", nothing)
        ws.reconnect_delay = 0.01
        with caplog.at_level(logging.WARNING, logger="coop.connectors.mattermost.websocket"):
            await ws.start()  # no ack: accepted after the timeout
            await ws._close()  # the server end sees a hangup; the listen loop reconnects, again with no ack
            for _ in range(100):
                if len(record) >= 2:
                    break
                await asyncio.sleep(0.02)
            await ws.stop()
    assert len(record) >= 2
    assert sum("no answer to the authentication challenge" in r.getMessage() for r in caplog.records) == 1


async def test_a_reconnect_refreshes_the_session_before_its_challenge_and_says_a_repeated_failure_once(caplog):
    record: list = []
    tokens = ["t1"]

    async def refresh():
        record.append(("refresh", tokens[-1]))
        if len(tokens) == 1:
            tokens.append("t2")  # the login the refresh made: what the next challenge must carry

    async def nothing(frame):
        pass

    async with websockets.serve(_ack_server(record, close_after={0}), "127.0.0.1", 0) as server:
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        ws = MattermostWebSocket(url, lambda: tokens[-1], nothing, refresh=refresh)
        ws.reconnect_delay = 0.01
        await ws.start()
        assert ws.health() is None
        for _ in range(100):
            if len(record) >= 3 and ws.health() is None:  # reconnected: the health line is gone
                break
            await asyncio.sleep(0.02)
        assert ws.health() is None
        await ws.stop()
    assert record == [("challenge", "t1"), ("refresh", "t1"), ("challenge", "t2")]

    failures = 0

    async def refusing():
        nonlocal failures
        failures += 1
        raise PasswordRefused("POST /users/login: 401")

    async with websockets.serve(_ack_server(record, close_after={0}), "127.0.0.1", 0) as server:  # a new end: numbered from 0
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        ws = MattermostWebSocket(url, lambda: "t3", nothing, refresh=refusing, max_backoff=0.02)
        ws.reconnect_delay = 0.01
        with caplog.at_level(logging.DEBUG, logger="coop.connectors.mattermost.websocket"):
            await ws.start()
            for _ in range(100):
                if failures >= 3:
                    break
                await asyncio.sleep(0.02)
            health = ws.health()
            await ws.stop()
    assert health is not None and health.startswith("reconnecting since ") \
        and health.endswith(": PasswordRefused: POST /users/login: 401")  # ``coop status`` says since when, and why
    said = [r for r in caplog.records if "reconnect failed: PasswordRefused" in r.getMessage()]
    assert failures >= 3 and [r.levelno for r in said][:3] == [logging.WARNING, logging.DEBUG, logging.DEBUG]


# ── the reconnect seam (the Rocket.Chat socket's, kept the same) ─────────────


async def test_a_resync_lists_the_channels_again_so_a_join_or_a_leave_during_the_outage_is_an_event(connected, caplog):
    connector, mm, seen, _ = connected
    glin, laomei = mm.ids["glin"], mm.ids["laomei"]
    joined = mm.channel("joined-meanwhile", members=[glin, laomei])
    mm.members["c03"].remove(laomei)  # out of the DM while the socket was down
    connector.watch(joined, ROSTER)
    first = mm.post(joined, glin, "@laomei_bot are you there")
    await mm.sockets[0].on_reconnect()
    assert seen[:2] == [Membership("c03", "laomei_bot", False), Membership(joined, "laomei_bot", True, created=False)]
    assert [e.post.id for e in seen[2:]] == [first["id"]]  # the new channel's newest page, walked after the events
    group = mm.channel("group", kind="G", members=[glin, laomei])
    await mm.sockets[0].on_reconnect()
    assert seen[-1] == Membership(group, "laomei_bot", True, created=True)  # a group message made around the bot
    seen.clear()
    mm.failure = httpx.ConnectError("down")
    with caplog.at_level(logging.WARNING):
        await mm.sockets[0].on_reconnect()
    assert seen == [] and "channels not listed after the reconnect" in caplog.text
    assert group in connector._bots["laomei_bot"].rooms  # the set as it was


async def test_a_channel_joined_during_the_handshake_is_in_add_bots_list(mm):
    connector, socket = _connector(mm)
    glin, laomei = mm.ids["glin"], mm.ids["laomei"]
    fresh = mm.channel("fresh", members=[glin])
    socket.on_start = [{"event": "user_added", "data": {"user_id": laomei}, "broadcast": {"channel_id": fresh}}]
    mm.members[fresh].append(laomei)  # the join the frame announces
    rooms = await connector.add_bot("laomei_bot", Credential(token="tok-laomei"))
    assert fresh in [r.id for r in rooms]  # listed after the socket opened, so the daemon hosts it from the list
    await connector.stop()


async def _until(condition, tries: int = 200) -> None:
    for _ in range(tries):
        await asyncio.sleep(0.01)
        if condition():
            return


def _posted(post_id: str) -> dict:
    return {"event": "posted", "data": {"post": json.dumps({"id": post_id, "channel_id": "c1"}), "channel_type": "O"},
            "broadcast": {"channel_id": "c1"}, "seq": 1}


async def test_a_frame_of_the_new_connection_waits_for_the_resync_and_a_dropped_connections_frames_are_not_handled():
    """One test for the seam: after a drop, a frame still queued behind a slow handler is
    the old connection's and is not handled; the new connection's first frame waits for
    the resync; a reconnect cancels a walk still running; ``stop`` cancels it too."""
    record: list = []
    handled: list = []
    slow = asyncio.Event()
    walks: list = []
    walk_release = asyncio.Event()

    async def on_frame(frame):
        handled.append(frame["event"] if frame["event"] != "posted" else json.loads(frame["data"]["post"])["id"])
        if handled[-1] == "first":
            await slow.wait()  # a slow handler: the next frame waits in the queue

    def resync():
        walks.append("start")

        async def walk():
            try:
                await walk_release.wait()
            except asyncio.CancelledError:
                walks.append("cancelled")
                raise
            walks.append("done")
        return walk()

    async def refresh():
        pass

    async with websockets.serve(_ack_server(record, after_ack=[_posted("first"), _posted("second")]), "127.0.0.1", 0) as server:
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        ws = MattermostWebSocket(url, lambda: "t", on_frame, resync, refresh=refresh)
        ws.reconnect_delay = 0.01
        await ws.start()
        await asyncio.sleep(0.05)
        assert handled == ["hello", "first"]  # "second" queued behind the slow handler
        await ws._ws.close()  # the connection drops with "second" still queued
        await _until(lambda: walks == ["start"])
        slow.set()
        await asyncio.sleep(0.05)
        assert handled == ["hello", "first"]  # "second" was the dropped connection's; the new connection's frames wait
        await ws._ws.close()  # a second drop while the walk is still running
        await _until(lambda: walks.count("start") == 2 and "cancelled" in walks)
        assert sorted(walks) == ["cancelled", "start", "start"]  # the new walk's start precedes the old one's cancel step
        walk_release.set()
        await asyncio.sleep(0.05)
        assert walks[-1] == "done" and handled == ["hello", "first", "hello", "first", "second"]  # the third connection's, after its walk
        walk_release.clear()
        await ws._ws.close()
        await _until(lambda: walks[-1] == "start")
        await ws.stop()  # the walk still waiting is cancelled with the connection
        assert walks[-1] == "cancelled" and ws._resync is None


async def test_a_frame_queued_during_the_backoff_is_the_dropped_connections_and_a_failed_resync_does_not_block_stop():
    """The dropped connection is closed before the backoff, so a frame still queued is
    nobody's; a resync whose coroutine raised is said at ``stop`` and the close goes on."""
    record: list = []
    handled: list = []
    slow = asyncio.Event()
    walks: list = []

    async def on_frame(frame):
        handled.append(frame["event"] if frame["event"] != "posted" else json.loads(frame["data"]["post"])["id"])
        if handled[-1] == "first":
            await slow.wait()

    def resync():
        walks.append(1)

        async def walk():
            raise RuntimeError("a membership event the service refused")
        return walk()

    async def refresh():
        pass

    async with websockets.serve(_ack_server(record, after_ack=[_posted("first"), _posted("second")]), "127.0.0.1", 0) as server:
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        ws = MattermostWebSocket(url, lambda: "t", on_frame, resync, refresh=refresh)
        ws.reconnect_delay = 0.3  # a backoff long enough for the handler to be released inside it
        await ws.start()
        await asyncio.sleep(0.05)
        assert handled == ["hello", "first"]
        await ws._ws.close()
        await asyncio.sleep(0.05)
        assert ws._ws is None  # closed before the backoff, not at the reconnect
        slow.set()
        await asyncio.sleep(0.05)
        assert handled == ["hello", "first"]  # "second" was queued during the backoff: the dropped connection's
        await _until(lambda: len(walks) == 1 and ws._resync is not None and ws._resync.done())
        await ws.stop()  # the walk raised: logged, and the socket still closes
        assert ws._ws is None and ws._resync is None


async def test_a_relist_that_fails_while_describing_a_room_keeps_the_old_set_and_a_foreign_teams_join_is_nobodys(connected):
    connector, mm, seen, _ = connected
    glin, laomei = mm.ids["glin"], mm.ids["laomei"]
    stranger = mm.user("stranger")
    dm = mm.channel(f"{stranger}__{laomei}", kind="D", members=[stranger, laomei])  # the counterpart not cached: a user call
    mm.not_found_users = True  # that call fails
    mm.failure = None
    original = mm.handle

    async def failing_user_lookup(request):
        if request.url.path == f"/api/v4/users/{stranger}":
            raise httpx.ConnectError("gone")
        return await original(request)

    connector._bots["laomei_bot"].rest._client._transport = httpx.MockTransport(failing_user_lookup)
    await mm.sockets[0].on_reconnect()
    assert seen == [] and dm not in connector._bots["laomei_bot"].served  # the listing failed whole: the old set stays
    connector._bots["laomei_bot"].rest._client._transport = httpx.MockTransport(original)
    await mm.sockets[0].on_reconnect()
    assert seen == [Membership(dm, "laomei_bot", True, created=True)]  # found by the next reconnect
    seen.clear()
    foreign = mm.channel("other-teams", members=[glin, laomei], team_id="team2")
    await mm.sockets[0].on_reconnect()
    assert seen == [] and foreign in connector._bots["laomei_bot"].rooms and foreign not in connector._bots["laomei_bot"].served


async def test_a_membership_change_the_daemon_could_not_take_at_the_reconnect_is_found_again_at_the_next(connected, caplog):
    connector, mm, seen, _ = connected
    glin, laomei = mm.ids["glin"], mm.ids["laomei"]
    joined = mm.channel("joined-meanwhile", members=[glin, laomei])
    original = connector.on_event

    async def refusing(event):
        if isinstance(event, Membership):
            raise OSError("state: no space left on device")
        await original(event)

    connector.on_event = refusing
    with caplog.at_level(logging.ERROR):
        await mm.sockets[0].on_reconnect()
    assert "a membership change found at the reconnect was not taken" in caplog.text
    connector.on_event = original
    await mm.sockets[0].on_reconnect()
    assert seen == [Membership(joined, "laomei_bot", True, created=False)]  # the baseline stayed: found again
