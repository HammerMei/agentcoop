"""The Rocket.Chat connector: one REST client and one DDP websocket per bot account
the gateway holds on the server, behind :class:`~coop.connectors.base.Connector`.
Rocket.Chat 8 or newer: uploads are ``rooms.media`` + ``rooms.mediaConfirm``, which
8.0 introduced as it removed the one-call upload; the first ``add_bot`` reads the
version (``/api/info``, no login) and refuses an older server.

Facts probed on 8.5.1 that this implementation rests on: a bot's own REST post
echoes on its own stream (the room log's dedup keeps one copy); an edit, a reaction
and a reply to a thread each send the edited, reacted-to or parent message again
with its original ``ts`` — such a copy is older than the newest message the stream
delivered and is dropped here, since the log holds it; history is paged from the
newest end by ``latest``, so a resync walks the outage top-down to the floor and
emits it oldest first; a direct room's membership is announced on the bot's own
``subscriptions-changed`` stream before the first message; a room's files are one
message each.
"""

from __future__ import annotations

import asyncio
import logging
import ssl
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field

import httpx

from ...config import Server
from ...room.model import Position, Post, Upload
from ...room.platform import PlatformError, RefusedAttachment, RefusedPost
from ...room.roster import Roster
from ..base import LOGIN_REFUSED, Credential, MemberInfo, Membership, OnEvent, Posted, RoomInfo
from .ddp import RocketChatDDP
from .normalize import display_name, is_bot, normalize, to_ms
from .rest import RocketChatREST

logger = logging.getLogger(__name__)

REQUIRED_MAJOR = 8
KINDS = ("c", "p", "d")  # a public channel, a private group, a direct room (1:1 or a group message)
# A live message older than the newest the stream delivered by more than this is one the
# server sent again (an edit, a reaction, a thread's parent on a reply); within it, a post
# the server committed out of ``ts`` order (two concurrent posts) is new and goes through —
# the log drops a re-sent copy it holds by id
RESENT_AFTER_MS = 60_000
PERSON_MEMBERSHIP = ("uj", "ul", "au", "ru")  # a user joined / left / was added / was removed: the member list moves
RESYNC_ATTEMPTS = 3
RESYNC_BACKOFF = 2.0  # seconds between attempts, times the attempt


@dataclass
class _Bot:
    username: str
    rest: RocketChatREST
    ws: RocketChatDDP | None = None
    user_id: str = ""
    rooms: set[str] = field(default_factory=set)  # room ids the account is a member of


def insecure_context() -> ssl.SSLContext:
    """``verify_tls: false``: a TLS context that checks neither the certificate nor the
    hostname, for a lab's self-signed one."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


class RocketChatConnector:
    """``transport`` and ``websocket`` are the test seams: an httpx transport for the
    REST calls and a factory in place of :class:`RocketChatDDP`."""

    def __init__(self, server: Server, on_event: OnEvent, transport: httpx.AsyncBaseTransport | None = None,
                 websocket: Callable[..., RocketChatDDP] = RocketChatDDP) -> None:
        self.server = server
        self.name = server.name
        self.on_event = on_event
        self._transport = transport
        self._websocket = websocket
        self.transfer_timeout: float = 120.0  # the daemon sets it from ``gateway.attachments``
        self._bots: dict[str, _Bot] = {}  # by username
        self._rosters: dict[str, Roster] = {}
        self._members: dict[str, dict[str, MemberInfo]] = {}  # room id -> username -> member
        self._last: dict[str, Position] = {}  # room id -> newest position seen live
        self._kinds: dict[str, str] = {}  # room id -> ``t``: the history and members endpoints are the kind's
        self._version_ok = False

    async def start(self) -> None:
        pass

    def configure(self, server: Server) -> None:
        self.server = server

    async def stop(self) -> None:
        for username in list(self._bots):
            await self.remove_bot(username)

    # ── bots ────────────────────────────────────────────────────────────────

    async def add_bot(self, username: str, credential: Credential) -> list[RoomInfo]:
        verify = self.server.verify_tls
        rest = RocketChatREST(self.server.url, username, credential, transport=self._transport, verify=verify)
        bot = _Bot(username, rest)
        old = self._bots.get(username)
        # the swap: the old connection's outage is read from the floors as they are now,
        # before a live post the new stream delivers could move them past it
        floors = dict(self._last) if old is not None else None
        release = None
        try:
            await self._check_version(rest)
            me = await rest.login()  # the password for a session, or the token's user id
            bot.user_id = rest.user_id
            if me.get("username") != username:
                raise ValueError(f"the credential belongs to {me.get('username')!r}, not {username!r}")
            # the token is read at each (re)connect, after ``check_session`` has renewed it
            # if the server forgot the session: the resume carries a live one (#226)
            context = insecure_context() if self.server.url.startswith("https") and not verify else None
            bot.ws = self._websocket(self.server.url, bot.user_id, username, lambda: rest.token,
                                     self._frame_handler(bot), self._resync_handler(bot), tls=context,
                                     refresh=rest.check_session)
            await self._list(bot)  # before the stream: a frame's room is known to it
            if old is not None:
                release = bot.ws.hold()  # its frames wait for the outage, as after a reconnect
            await bot.ws.start()
            # and again once the stream is open: a room joined during the handshake is in
            # the list, where the daemon takes it from (its frame reached nobody: the bot
            # is not hosted until ``add_bot`` returns)
            rooms = await self._list(bot)
        except Exception:
            if bot.ws is not None:
                await bot.ws.stop()
            await rest.close()
            raise
        self._bots[username] = bot
        if old is not None:  # the credential swap: the new connection is up, the old one goes
            if old.ws is not None:
                await old.ws.stop()
            await old.rest.close()
            # and what the old stream missed is read as after any outage: the old
            # connection's rooms are the baseline a join or a leave is found against, and
            # the posts since its last live one are walked (the room log drops what it
            # holds); the new stream's frames are handled after
            bot.rooms = set(old.rooms)
            try:
                await self._walk(bot, floors)
            finally:
                await release()
        return rooms

    async def _list(self, bot: _Bot) -> list[RoomInfo]:
        """The account's rooms as the server lists them now; ``bot.rooms`` becomes that set."""
        rooms = []
        listed = [r for r in await bot.rest.rooms() if r.get("t") in KINDS and r.get("_id")]  # not a livechat room
        for room in listed:
            self._kinds[room["_id"]] = room["t"]
            rooms.append(_room_info(room, bot.username))
        bot.rooms = {r["_id"] for r in listed}
        return rooms

    async def _relist(self, bot: _Bot) -> None:
        """After a reconnect, before the outage is read: the memberships the stream did
        not replay — a join or a leave during the outage — as events, from the list."""
        before = set(bot.rooms)
        try:
            await self._list(bot)
        except Exception as exc:  # noqa: BLE001
            logger.warning("%s: %r: rooms not listed after the reconnect (%s); a join or a leave during the outage "
                           "is not known until the next one", self.name, bot.username, exc)
            return
        try:
            for room_id in sorted(before - bot.rooms):
                await self.on_event(Membership(room_id, bot.username, False))
            for room_id in sorted(bot.rooms - before):
                await self.on_event(Membership(room_id, bot.username, True, created=self._kinds.get(room_id) == "d"))
        except Exception:  # noqa: BLE001 - the daemon's own failure (a state file it could not write)
            # the baseline stays the old one: the next reconnect finds the differences again
            # (a join delivered before the failure is announced again, which the daemon takes)
            logger.exception("%s: %r: a membership change found at the reconnect was not taken; found again at the "
                             "next one", self.name, bot.username)
            bot.rooms = before

    async def remove_bot(self, username: str) -> None:
        bot = self._bots.pop(username, None)
        if bot is None:
            return
        if bot.ws is not None:
            await bot.ws.stop()
        await bot.rest.close()

    async def _check_version(self, rest: RocketChatREST) -> None:
        """Once per connector: ``/api/info`` says ``major.minor`` to anyone. A server
        that hides it is noted and served; one below 8 is refused."""
        if self._version_ok:
            return
        version = str((await rest.info()).get("version") or "")
        major = version.split(".")[0]
        if not major.isdigit():
            logger.warning("%s: the server does not say its version (/api/info); Rocket.Chat %d or newer is "
                           "required", self.name, REQUIRED_MAJOR)
        elif int(major) < REQUIRED_MAJOR:
            raise ValueError(f"Rocket.Chat {REQUIRED_MAJOR} or newer is required (uploads are rooms.media); "
                             f"{self.server.url} reports {version}")
        self._version_ok = True

    def _any_bot(self, room_id: str) -> _Bot:
        for bot in self._bots.values():
            if room_id in bot.rooms:
                return bot
        if self._bots:
            return next(iter(self._bots.values()))
        raise RuntimeError(f"{self.name}: no bot connected")

    # ── rooms ───────────────────────────────────────────────────────────────

    def health(self) -> dict[str, str | None]:
        return {username: (f"{LOGIN_REFUSED}, not tried again until `coop reload`: {bot.rest.refused}" if bot.rest.refused
                           else bot.ws.health() if bot.ws is not None else None)
                for username, bot in self._bots.items()}

    def watch(self, room_id: str, roster: Roster) -> None:
        self._rosters[room_id] = roster

    def unwatch(self, room_id: str) -> None:
        self._rosters.pop(room_id, None)
        self._members.pop(room_id, None)
        self._last.pop(room_id, None)

    async def room(self, room_id: str) -> RoomInfo:
        bot = self._any_bot(room_id)
        try:
            sub = await bot.rest.subscription(room_id)  # answered for an archived room; ``rooms.info`` is not
            room = {"_id": room_id, "t": sub.get("t"), "name": sub.get("name"), "fname": sub.get("fname"),
                    "archived": sub.get("archived")}
            if room["t"] == "d":  # the usernames say whether it is a 1:1 DM or a group message
                room = {**await bot.rest.room_info(room_id), **room}
        except (httpx.HTTPError, LookupError) as exc:
            raise PlatformError(f"{self.name}: room {room_id}: {exc}") from exc
        if room["t"] in KINDS:
            self._kinds[room_id] = room["t"]
        return _room_info(room, bot.username)

    async def _kind(self, bot: _Bot, room_id: str) -> str:
        kind = self._kinds.get(room_id)
        if kind is None:
            kind = self._kinds[room_id] = (await bot.rest.subscription(room_id)).get("t", "c")
        return kind

    async def members(self, room_id: str) -> list[MemberInfo]:
        """Every member's user document, one ``users.info`` each, cached across rooms
        for the daemon's life: the members row carries no ``nickname`` (8.5.1; its
        ``name`` only), and the classifier is shown the nickname (design §5.1). The
        document also carries the bot hint (``type``) for a member the configuration
        has no word on."""
        bot = self._any_bot(room_id)
        try:
            rows = await bot.rest.members(room_id, await self._kind(bot, room_id))
            users = {u["_id"]: u for u in await bot.rest.users([r["_id"] for r in rows])}
        except (httpx.HTTPError, LookupError) as exc:
            raise PlatformError(f"{self.name}: members of {room_id}: {exc}") from exc
        found = []
        for row in rows:
            user = users.get(row["_id"], row)
            name = user.get("username") or row.get("username")
            if name:
                found.append(MemberInfo(name, display_name(user), user.get("nickname") or "", is_bot(user)))
        self._members[room_id] = {m.username: m for m in found}
        return found

    def _known(self, room_id: str) -> set[str]:
        roster = self._rosters.get(room_id)
        return set(self._members.get(room_id, {})) | (set(roster.bots) if roster else set())

    # ── posts ───────────────────────────────────────────────────────────────

    async def history(self, room_id: str, after: Position | None = None, before: Position | None = None,
                      limit: int = 60) -> list[Post]:
        """The platform pages by ``latest``, a millisecond, inclusive: the boundary row
        comes back and is filtered here, as is anything outside ``(after, before)``.
        Ties are ordered by id, as the log orders them. A full page is cut by the
        server wherever its count runs out, inside a millisecond's group of messages
        as readily as between two; the group's rows at a full page's oldest
        millisecond are left for the next page, which starts at that millisecond and
        holds the whole group, so none of them falls between two pages."""
        bot = self._any_bot(room_id)
        latest = None if before is None else before[0]
        # one row more than the page for the group left to the next page, one for the boundary row
        count = limit + 1 + (0 if before is None else 1)
        seen: set[str] = set()
        try:
            kind = await self._kind(bot, room_id)
            while True:
                rows = [m for m in await bot.rest.history(room_id, kind, latest=latest, count=count)
                        if isinstance(m, dict) and m.get("_id")]
                if not rows:
                    self._first_read(room_id, before is None and after is None, (0, ""))  # empty: every post is above
                    return []
                oldest = min(to_ms(m.get("ts")) for m in rows)
                page = [m for m in rows if m["_id"] not in seen]  # rows at the boundary millisecond came back
                seen.update(m["_id"] for m in page)
                await self._authors(bot, room_id, page)
                posts = []
                for raw in reversed(page):  # oldest first
                    post = await self._normalize(bot, room_id, raw)
                    if post is None or (before is not None and not post.position < before) \
                            or (after is not None and not post.position > after):
                        continue
                    posts.append(post)
                if _spills(rows, posts, oldest, count, room_id):
                    posts = [p for p in posts if p.position[0] != oldest]  # a full page's oldest group: next page's
                if posts:
                    posts.sort(key=lambda p: p.position)  # the server's order of ties is its own
                    self._first_read(room_id, before is None and after is None, posts[-1].position)
                    return posts
                # a page of nothing but system rows and boundary rows: the next page, not the
                # end of history — unless it reached the floor. A page whose every row is at
                # the boundary millisecond (a burst of joins) is paged past
                if after is not None and oldest <= after[0]:
                    return []
                latest = oldest - 1 if oldest == latest else oldest
        except (httpx.HTTPError, LookupError) as exc:
            raise PlatformError(f"{self.name}: history of {room_id}: {exc}") from exc

    def _first_read(self, room_id: str, newest: bool, position: Position) -> None:
        """The newest page's last position is the mark a resync starts after, until a
        live post moves it; a room read empty at the newest page gets a mark below every
        post, so a resync reads whatever arrived since, however many pages."""
        if newest:
            self._last.setdefault(room_id, position)

    async def post(self, username: str, room_id: str, text: str, thread: str | None,
                   files: tuple[Upload, ...] = ()) -> Post:
        """A post without files is one message. A post with files is one message per
        file (the platform's shape): the text goes with the first, and the first is
        the post returned. Every file is uploaded before any is posted, so a refused
        file posts nothing."""
        bot = self._bots[username]
        if not files:
            return await self._message(bot, room_id, thread, bot.rest.post_message(room_id, text, thread))
        file_ids: list[str] = []
        posted: list[Post] = []
        try:
            for upload in files:  # in order, each streamed
                file_ids.append(await self._upload(bot, room_id, upload))
            for i, file_id in enumerate(file_ids):
                posted.append(await self._message(bot, room_id, thread,
                                                  bot.rest.confirm(room_id, file_id, text if i == 0 else "", thread)))
            return posted[0]
        except BaseException:
            if len(posted) < len(file_ids):
                logger.warning("%s: %d of %d files posted; files %s uploaded for messages that were not made stay on "
                               "the server unposted", self.name, len(posted), len(files), ", ".join(file_ids[len(posted):]))
            raise

    async def _message(self, bot: _Bot, room_id: str, thread: str | None, call: Awaitable[dict]) -> Post:
        """The message a ``post_message`` or ``confirm`` made, as a post. A 4xx is the
        platform refusing the post (an archived room, a closed thread); a 429 is the
        limiter, which is not a refusal."""
        try:
            raw = await call
        except httpx.HTTPStatusError as exc:
            if 400 <= exc.response.status_code < 500 and exc.response.status_code != 429:
                logger.warning("%s: post refused (%s): %s", self.name, exc.response.status_code, exc.response.text[:200])
                raise RefusedPost(thread) from exc
            raise PlatformError(f"{self.name}: post: {exc}") from exc
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: post: {exc}") from exc
        if not raw.get("_id"):
            raise PlatformError(f"{self.name}: post: no message in the answer")
        post = await self._normalize(bot, room_id, raw)
        if post is None:  # cannot happen for a message we made; a defensive default
            raise RefusedPost(thread)
        return post

    async def _upload(self, bot: _Bot, room_id: str, upload: Upload) -> str:
        """The platform's file id for one upload. A 4xx is the platform refusing the file
        (its own size limit, a blocked type): nothing is posted. What the gateway's
        limits raise while the chunks are read passes through untouched."""
        try:
            return await bot.rest.upload(room_id, upload.name, upload.content_type, upload.size, upload.chunks,
                                         timeout=self.transfer_timeout)
        except httpx.HTTPStatusError as exc:
            if 400 <= exc.response.status_code < 500 and exc.response.status_code != 429:
                raise RefusedAttachment(upload.name, f"{exc.response.status_code}: {exc.response.text[:200]}") from exc
            raise PlatformError(f"{self.name}: upload {upload.name}: {exc}") from exc
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: upload {upload.name}: {exc}") from exc

    async def fetch_file(self, username: str, file_id: str) -> AsyncIterator[bytes]:
        """A 403 is the answer for a session the server forgot as well as for a file the
        account may not read (probed on 8.5.1), so the session is checked once — renewed
        for a password, found dead for a token — and the file asked for again."""
        rest = self._bots[username].rest
        try:
            async with rest.stream_file(file_id, timeout=self.transfer_timeout) as r:
                if r.status_code != 403:
                    async for chunk in _chunks(r, file_id):
                        yield chunk
                    return
            await rest.check_session()
            async with rest.stream_file(file_id, timeout=self.transfer_timeout) as r:
                async for chunk in _chunks(r, file_id):
                    yield chunk
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: file {file_id}: {exc}") from exc

    async def post_text(self, username: str, post_id: str) -> str | None:
        rest = self._bots[username].rest
        try:
            message = await rest.message(post_id)
            return None if message.get("t") == "rm" else str(message.get("msg", ""))  # ``rm``: deleted, kept as a stub
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (400, 404):
                return None
            raise PlatformError(f"{self.name}: message {post_id}: {str(exc) or type(exc).__name__}") from exc
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: message {post_id}: {str(exc) or type(exc).__name__}") from exc

    async def typing(self, username: str, room_id: str, thread: str | None, active: bool = True) -> None:
        """The thread goes with the second frame as the method's ``extras``; the client keys
        the indicator by it (``UserAction.ts``: ``rid = extras?.tmid || rid``) and clears it
        15 s after the last frame or on the stop, an empty activity list."""
        bot = self._bots.get(username)
        if bot is None or bot.ws is None:
            return
        try:
            await bot.ws.typing(room_id, None, active)
            if thread:
                await bot.ws.typing(room_id, thread, active)
        except Exception as exc:  # noqa: BLE001 - best effort by contract
            logger.debug("%s: typing not sent: %s", self.name, exc)

    def _undecided(self, room_id: str, raw: dict) -> str:
        """The author's user id when the configuration has no word on the author's kind
        and the platform's hint (``type``, ``roles``) is wanted; empty otherwise."""
        roster = self._rosters.get(room_id)
        u = raw.get("u") or {}
        name = u.get("username", "")
        if roster is not None and (name in roster.bots or roster.is_person(name)):
            return ""
        return str(u.get("_id") or "")

    async def _authors(self, bot: _Bot, room_id: str, page: list[dict]) -> None:
        """The user documents a page's undecided authors need, in one call."""
        await bot.rest.users([uid for uid in (self._undecided(room_id, m) for m in page) if uid])

    async def _normalize(self, bot: _Bot, room_id: str, raw: dict) -> Post | None:
        roster = self._rosters.get(room_id) or Roster(())
        uid = self._undecided(room_id, raw)
        author = await bot.rest.user(uid) if uid else {}
        return normalize(raw, author, roster, self._known(room_id))

    def _seen_live(self, room_id: str, post: Post) -> None:
        """The newest position a connection delivered: what a resync starts after. A
        history read does not move it; the connection did not see those."""
        if room_id not in self._last or post.position > self._last[room_id]:
            self._last[room_id] = post.position

    # ── the websocket ───────────────────────────────────────────────────────

    async def _person_membership(self, room_id: str, raw: dict) -> None:
        """A person's join or leave, which the stream carries as a system message: the
        daemon refreshes the room's member list on it (the classifier is shown the
        members, design §5.1). ``uj``/``ul`` name the user in ``u``; ``au``/``ru`` name
        the added or removed username in ``msg`` and the actor in ``u`` (Rocket.Chat's
        system message types; unverified against a live server — a wrong name costs a
        refresh, not a record). A bot in the roster is left to its own subscription."""
        kind = raw["t"]
        who = (raw.get("u") or {}).get("username", "") if kind in ("uj", "ul") else (raw.get("msg") or "")
        if who and who not in self._rosters[room_id].bots:
            await self.on_event(Membership(room_id, who, kind in ("uj", "au")))

    async def _on_room_message(self, bot: _Bot, args: list) -> None:
        """A ``stream-room-messages`` frame: a post delivered as written, a person's join
        or leave as a membership event, anything else (another system message, a copy
        sent again) dropped."""
        raw, meta = args[0], (args[1] if len(args) > 1 and isinstance(args[1], dict) else {})
        if meta.get("roomParticipant") is False:
            return  # a public room the account can read without being in it
        room_id = raw.get("rid", "")
        if room_id not in self._rosters:
            if room_id not in bot.rooms:  # a join this connection never saw: the resync will not walk it
                logger.warning("%s: %r saw a message in %s, a room it was not told it joined", self.name,
                               bot.username, room_id)
            return
        if raw.get("t") in PERSON_MEMBERSHIP:
            await self._person_membership(room_id, raw)
            return
        post = await self._normalize(bot, room_id, raw)
        if post is None:
            return
        last = self._last.get(room_id)
        if last is not None and post.position[0] < last[0] - RESENT_AFTER_MS:
            return  # sent again: an edit, a reaction, a thread's parent — the log holds it
        self._seen_live(room_id, post)
        await self.on_event(Posted(room_id, post, seen_by=bot.username))

    def _frame_handler(self, bot: _Bot):
        async def handle(frame: dict) -> None:
            fields = frame.get("fields") or {}
            args = fields.get("args") or []
            collection = frame.get("collection")
            if collection == "stream-room-messages" and args and isinstance(args[0], dict):
                await self._on_room_message(bot, args)
            elif collection == "stream-notify-user" and str(fields.get("eventName", "")).endswith("/subscriptions-changed") \
                    and len(args) >= 2 and isinstance(args[1], dict):
                # the bot's own memberships, from its own stream: ``inserted`` for a room it
                # was added to or that was made around it, ``removed`` when it is out
                change, sub = args[0], args[1]
                room_id, kind = sub.get("rid", ""), sub.get("t", "")
                if change not in ("inserted", "removed") or not room_id or kind not in KINDS:
                    return
                joined = change == "inserted"
                (bot.rooms.add if joined else bot.rooms.discard)(room_id)
                self._kinds[room_id] = kind
                # created: a direct room exists from the moment its first member opens it,
                # so every post it will hold comes after this join; a channel has a past
                await self.on_event(Membership(room_id, bot.username, joined, created=joined and kind == "d"))
        return handle

    def _resync_handler(self, bot: _Bot):
        def resync() -> Awaitable[None]:
            """After a reconnect: what the connection missed, re-emitted as posts, oldest
            first. The floors are taken at the call, not in the coroutine: the socket is
            live again, and a post it delivers while the walk is still paging is newer
            than the outage, not where a room's gap starts."""
            return self._walk(bot, dict(self._last))
        return resync

    async def _walk(self, bot: _Bot, floors: dict[str, Position]) -> None:
        """The outage above ``floors``: the memberships from the list, then each room's
        posts, oldest first. The room log drops what it already holds."""
        await self._relist(bot)
        for room_id in list(bot.rooms):
            if room_id not in self._rosters:
                continue
            for post in await self._resynced(room_id, floors.get(room_id)):
                self._seen_live(room_id, post)
                await self.on_event(Posted(room_id, post, seen_by=bot.username))

    async def _resynced(self, room_id: str, floor: Position | None) -> list[Post]:
        """The room's outage, read in up to ``RESYNC_ATTEMPTS`` tries: the flap that
        dropped the socket is the likeliest reason a page fails. After the last, the
        outage is given up and said so — the next live post moves the mark the next
        resync starts from, so nothing reads it later."""
        for attempt in range(1, RESYNC_ATTEMPTS + 1):
            try:
                return await self._outage(room_id, floor)
            except Exception:  # noqa: BLE001
                if attempt == RESYNC_ATTEMPTS:
                    logger.exception("%s: resync of %s failed %d times; its posts after %s are not read",
                                     self.name, room_id, attempt, floor)
                else:
                    await asyncio.sleep(RESYNC_BACKOFF * attempt)
        return []

    async def _outage(self, room_id: str, floor: Position | None) -> list[Post]:
        """Every post above ``floor``, oldest first. The platform pages from the newest
        end, so the outage is read top-down to the floor and held until the floor is
        reached: a page that fails emits nothing. A room with no floor (never read)
        gets its newest page, as a first read would."""
        pages: list[list[Post]] = []
        before: Position | None = None
        while True:
            page = await self.history(room_id, after=floor, before=before)
            if not page:
                break
            pages.append(page)
            if floor is None:
                break
            before = page[0].position
        return [post for page in reversed(pages) for post in page]


def _room_info(room: dict, me: str) -> RoomInfo:
    """A room from ``rooms.get``, ``rooms.info`` or a subscription: ``c`` and ``p`` are
    channels named by ``name``; ``d`` is a 1:1 DM named for the counterpart, or a group
    message when it has more than two members."""
    archived = bool(room.get("archived"))
    if room.get("t") == "d":
        others = [u for u in room.get("usernames") or [] if u != me]
        if len(others) > 1:
            return RoomInfo(room["_id"], room.get("fname") or ", ".join(others), "group", archived=archived)
        return RoomInfo(room["_id"], others[0] if others else me, "dm", archived=archived)  # alone: the bot's own
    return RoomInfo(room["_id"], room.get("name") or room.get("fname") or "", archived=archived)


def _spills(rows: list[dict], posts: list[Post], oldest: int, count: int, room_id: str) -> bool:
    """Whether a full page's posts at its oldest millisecond are to be left to the next
    page (which starts there and holds the whole group). A full page whose every post is
    at that millisecond cannot be: more than a page of messages in one millisecond, and
    the next page would be the same rows — the rest of the millisecond is not read, and
    said so."""
    if len(rows) < count:
        return False
    if any(p.position[0] != oldest for p in posts):
        return True
    if posts:
        logger.warning("room %s: %d messages or more in one millisecond (%d); the rest of that millisecond is not "
                       "read", room_id, len(posts), oldest)
    return False


async def _chunks(r: httpx.Response, file_id: str) -> AsyncIterator[bytes]:
    """The response's body, or ``KeyError`` for a file the platform does not have (404)
    or the account may not read (403)."""
    if r.status_code in (403, 404):
        raise KeyError(file_id)
    r.raise_for_status()
    async for chunk in r.aiter_bytes():
        yield chunk
