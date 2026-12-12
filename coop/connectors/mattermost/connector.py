"""The Mattermost connector: one REST client and one websocket per bot account the
gateway holds on the server, behind :class:`~coop.connectors.base.Connector`.

Facts probed on Mattermost 11.x that this implementation rests on: a bot's own REST
post echoes on its own websocket (so the room log's dedup is what keeps one copy);
history carries no mentions and pages by post id with ``before``/``after``, complete
and strictly ordered by ``(create_at, id)``; ``is_bot`` is present only on real bot
accounts, so it is the last hint, after the configuration.
"""

from __future__ import annotations

import json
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
from .normalize import display_name, normalize
from .rest import MattermostREST
from .websocket import MattermostWebSocket

logger = logging.getLogger(__name__)


@dataclass
class _Bot:
    username: str
    rest: MattermostREST
    ws: MattermostWebSocket | None = None
    user_id: str = ""
    rooms: set[str] = field(default_factory=set)  # channel ids the account is a member of, every team's
    served: set[str] = field(default_factory=set)  # of those, the ones this connector serves (its team's, D and G)


def insecure_context() -> ssl.SSLContext:
    """``verify_tls: false``: a TLS context that checks neither the certificate nor the
    hostname, for a lab's self-signed one."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


class MattermostConnector:
    """``transport`` and ``websocket`` are the test seams: an httpx transport for the
    REST calls and a factory in place of :class:`MattermostWebSocket`."""

    def __init__(self, server: Server, on_event: OnEvent, transport: httpx.AsyncBaseTransport | None = None,
                 websocket: Callable[..., MattermostWebSocket] = MattermostWebSocket) -> None:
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
        self._types: dict[str, str] = {}  # channel id -> type, from the listings
        self._team_id: str | None = None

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
        rest = MattermostREST(self.server.url, username, credential, transport=self._transport, verify=verify)
        bot = _Bot(username, rest)
        old = self._bots.get(username)
        # the swap: the old connection's outage is read from the floors as they are now,
        # before a live post the new socket delivers could move them past it
        floors = dict(self._last) if old is not None else None
        release = None
        try:
            me = await rest.me()
            bot.user_id = me["id"]
            if me.get("username") != username:
                raise ValueError(f"the token is {me.get('username')!r}'s, not {username!r}'s")
            await self._list(bot)  # before the socket: a frame's channel is known to it
            # the token is read at each (re)connect, after ``check_session`` has renewed it
            # if the server forgot the session: the challenge carries a live one (#226)
            context = insecure_context() if self.server.url.startswith("https") and not verify else None
            bot.ws = self._websocket(self.server.url, lambda: rest.token, self._frame_handler(bot),
                                     self._resync_handler(bot), tls=context, refresh=rest.check_session)
            if old is not None:
                release = bot.ws.hold()  # its frames wait for the outage, as after a reconnect
            await bot.ws.start()
            # and again once the socket is open: a channel joined during the handshake is
            # in the list, where the daemon takes it from (at a first connect its frame
            # reached nobody: the bot is not hosted until ``add_bot`` returns; at a swap
            # the frame was handled, and the resync below finds the same change again)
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
            # and what the old socket missed is read as after any outage: the old
            # connection's channels are the baseline a join or a leave is found against,
            # and the posts since its last live one are walked (the room log drops what
            # it holds); the new socket's frames are handled after
            bot.served = set(old.served)
            try:
                await self._walk(bot, floors)
            finally:
                await release()
        return rooms

    async def _list(self, bot: _Bot) -> list[RoomInfo]:
        """The account's channels as the server lists them now (every team's);
        ``bot.rooms`` becomes that set. The rooms returned are this team's and the
        direct and group channels."""
        team_id = await self._team(bot.rest)
        listed = [c for c in await bot.rest.my_channels(bot.user_id) if c.get("id")]
        served = [c for c in listed if c.get("type") in ("D", "G") or c.get("team_id") == team_id]
        rooms = [await self._room_info(bot.rest, c, bot.user_id) for c in served]  # may call the server
        for c in listed:  # the sets change only once the listing is whole: a failure above leaves them
            self._types[c["id"]] = c.get("type") or ""
        bot.rooms = {c["id"] for c in listed}
        bot.served = {c["id"] for c in served}
        return rooms

    async def _relist(self, bot: _Bot) -> None:
        """After a reconnect, before the outage is read: the memberships the socket did
        not replay — a join or a leave during the outage — as events, from the list.
        Among the channels this connector serves: this team's, and direct and group
        channels; a join on another team is another connector's (or nobody's)."""
        before = set(bot.served)
        try:
            await self._list(bot)
        except Exception as exc:  # noqa: BLE001
            logger.warning("%s: %r: channels not listed after the reconnect (%s); a join or a leave during the "
                           "outage is not known until the next one", self.name, bot.username, exc)
            return
        try:
            for room_id in sorted(before - bot.served):
                await self.on_event(Membership(room_id, bot.username, False))
            for room_id in sorted(bot.served - before):
                # created: a direct or group channel exists from the moment its first member
                # opens it, so every post it will hold comes after this join; a channel has a past
                await self.on_event(Membership(room_id, bot.username, True, created=self._types.get(room_id) in ("D", "G")))
        except Exception:  # noqa: BLE001 - the daemon's own failure (a state file it could not write)
            # the baseline stays the old one: the next reconnect finds the differences again
            # (a join delivered before the failure is announced again, which the daemon takes)
            logger.exception("%s: %r: a membership change found at the reconnect was not taken; found again at the "
                             "next one", self.name, bot.username)
            bot.served = before

    async def remove_bot(self, username: str) -> None:
        bot = self._bots.pop(username, None)
        if bot is None:
            return
        if bot.ws is not None:
            await bot.ws.stop()
        await bot.rest.close()

    async def _team(self, rest: MattermostREST) -> str:
        if self._team_id is None:
            for team in await rest.my_teams():
                if team.get("name") == self.server.team or team.get("id") == self.server.team:
                    self._team_id = team["id"]
                    break
            else:
                raise ValueError(f"team {self.server.team!r} is not among the bot's teams")
        return self._team_id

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
            return await self._room_info(bot.rest, await bot.rest.channel(room_id), bot.user_id)
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: room {room_id}: {exc}") from exc

    async def _room_info(self, rest: MattermostREST, channel: dict, me: str) -> RoomInfo:
        kind = channel.get("type")
        archived = bool(channel.get("delete_at"))
        if kind == "D":
            # a direct channel's name is the two ids; the room is named for the counterpart
            others = [u for u in channel.get("name", "").split("__") if u and u != me]
            name = (await rest.user(others[0])).get("username", others[0]) if others else channel.get("name", "")
            return RoomInfo(channel["id"], name, "dm", archived=archived)
        if kind == "G":
            return RoomInfo(channel["id"], channel.get("display_name") or channel.get("name", ""), "group", archived=archived)
        return RoomInfo(channel["id"], channel.get("name", ""), archived=archived)

    async def members(self, room_id: str) -> list[MemberInfo]:
        bot = self._any_bot(room_id)
        try:
            users = await bot.rest.users(await bot.rest.channel_member_ids(room_id), fresh=True)
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: members of {room_id}: {exc}") from exc
        found = [MemberInfo(u["username"], display_name(u), u.get("nickname", ""), bool(u.get("is_bot")))
                 for u in users if u.get("username")]
        self._members[room_id] = {m.username: m for m in found}
        return found

    def _known(self, room_id: str) -> set[str]:
        roster = self._rosters.get(room_id)
        return set(self._members.get(room_id, {})) | (set(roster.bots) if roster else set())

    # ── posts ───────────────────────────────────────────────────────────────

    async def history(self, room_id: str, after: Position | None = None, before: Position | None = None,
                      limit: int = 60) -> list[Post]:
        bot = self._any_bot(room_id)
        before_id = None if before is None else before[1]
        after_id = None if after is None else after[1]
        try:
            while True:
                page = await bot.rest.posts(room_id, before=before_id, after=after_id, per_page=limit)
                order = page.get("order", [])
                if not order:
                    return []
                posts = []
                for post_id in reversed(order):  # oldest first
                    raw = page.get("posts", {}).get(post_id)
                    if raw is not None and (post := await self._normalize(bot, room_id, raw)) is not None:
                        posts.append(post)
                if posts:
                    if before_id is None and after_id is None:
                        # the newest page: the mark a resync starts after, until a live post moves it
                        self._last.setdefault(room_id, posts[-1].position)
                    return posts
                # a page of nothing but system posts: the next page, not the end of history
                if after_id is not None and before_id is None:
                    after_id = order[0]
                else:
                    before_id = order[-1]
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: history of {room_id}: {exc}") from exc

    async def post(self, username: str, room_id: str, text: str, thread: str | None,
                   files: tuple[Upload, ...] = ()) -> Post:
        bot = self._bots[username]
        file_ids: list[str] = []
        try:
            for upload in files:  # in order, each streamed
                file_ids.append(await self._upload(bot, room_id, upload))
            return await self._create_post(bot, room_id, text, thread, tuple(file_ids))
        except BaseException:
            if file_ids:
                # Mattermost has no call that deletes an upload: what was taken before the
                # failure stays on the server unattached (design §3.3)
                logger.warning("%s: files %s uploaded for a post that was not made stay on the server unattached",
                               self.name, ", ".join(file_ids))
            raise

    async def _create_post(self, bot: _Bot, room_id: str, text: str, thread: str | None,
                           file_ids: tuple[str, ...]) -> Post:
        try:
            raw = await bot.rest.create_post(room_id, text, thread, file_ids)
        except httpx.HTTPStatusError as exc:
            if 400 <= exc.response.status_code < 500:
                logger.warning("%s: post refused (%s): %s", self.name, exc.response.status_code, exc.response.text[:200])
                raise RefusedPost(thread) from exc
            raise PlatformError(f"{self.name}: post: {exc}") from exc
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: post: {exc}") from exc
        post = await self._normalize(bot, room_id, raw)
        if post is None:  # cannot happen for a post we made; a defensive default
            raise RefusedPost(thread)
        return post

    async def _upload(self, bot: _Bot, room_id: str, upload: Upload) -> str:
        """The platform's file id for one upload. A 4xx is the platform refusing the file
        (its own size limit, a blocked type): nothing is posted. What the gateway's
        limits raise while the chunks are read passes through untouched."""
        try:
            info = await bot.rest.upload(room_id, upload.name, upload.content_type, upload.size, upload.chunks,
                                         timeout=self.transfer_timeout)
        except httpx.HTTPStatusError as exc:
            if 400 <= exc.response.status_code < 500:
                raise RefusedAttachment(upload.name, f"{exc.response.status_code}: {exc.response.text[:200]}") from exc
            raise PlatformError(f"{self.name}: upload {upload.name}: {exc}") from exc
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: upload {upload.name}: {exc}") from exc
        return str(info.get("id", ""))

    async def fetch_file(self, username: str, file_id: str) -> AsyncIterator[bytes]:
        rest = self._bots[username].rest
        try:
            async with rest.stream_file(file_id, timeout=self.transfer_timeout) as r:
                if r.status_code in (403, 404):
                    raise KeyError(file_id)
                r.raise_for_status()
                async for chunk in r.aiter_bytes():
                    yield chunk
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: file {file_id}: {exc}") from exc

    async def post_text(self, username: str, post_id: str) -> str | None:
        rest = self._bots[username].rest
        try:
            return str((await rest.post(post_id)).get("message", ""))
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise PlatformError(f"{self.name}: post {post_id}: {str(exc) or type(exc).__name__}") from exc
        except httpx.HTTPError as exc:
            raise PlatformError(f"{self.name}: post {post_id}: {str(exc) or type(exc).__name__}") from exc

    async def typing(self, username: str, room_id: str, thread: str | None, active: bool = True) -> None:
        """``user_typing`` has no stop: the client clears the indicator itself a few seconds
        after the last frame, so ``active=False`` sends nothing."""
        bot = self._bots.get(username)
        if bot is None or bot.ws is None or not active:
            return
        try:
            await bot.ws.typing(room_id)
            if thread:
                await bot.ws.typing(room_id, thread)
        except Exception as exc:  # noqa: BLE001 - best effort by contract
            logger.debug("%s: typing not sent: %s", self.name, exc)

    async def _normalize(self, bot: _Bot, room_id: str, raw: dict) -> Post | None:
        roster = self._rosters.get(room_id) or Roster(())
        author = await bot.rest.user(raw.get("user_id", "")) if raw.get("user_id") else {}
        return normalize(raw, author, roster, self._known(room_id))

    def _seen_live(self, room_id: str, post: Post) -> None:
        """The newest position a connection delivered: what a resync starts after. A
        history read does not move it; the connection did not see those."""
        if room_id not in self._last or post.position > self._last[room_id]:
            self._last[room_id] = post.position

    # ── the websocket ───────────────────────────────────────────────────────

    def _frame_handler(self, bot: _Bot):
        async def handle(frame: dict) -> None:
            event, data, broadcast = frame.get("event"), frame.get("data") or {}, frame.get("broadcast") or {}
            if event == "posted":
                raw = json.loads(data["post"])
                room_id = raw.get("channel_id", "")
                if room_id not in self._rosters:
                    if room_id not in bot.rooms:  # a join this connection never saw: the resync will not walk it
                        logger.warning("%s: %r posted in %s, a room it was not told it joined", self.name, bot.username, room_id)
                    return
                post = await self._normalize(bot, room_id, raw)
                if post is not None:
                    self._seen_live(room_id, post)
                    await self.on_event(Posted(room_id, post, seen_by=bot.username))
            elif event in ("user_added", "user_removed", "direct_added", "group_added"):
                # ``user_added``/``user_removed`` carry their ids in mirrored places (frozen
                # gateway §2.7). A new direct channel is ``direct_added`` to its two members
                # with no user id at all, so the member is this connection's bot; a new group
                # message is ``group_added`` per member with the member in ``broadcast``.
                # Both are sent again when an existing one is reopened (probed on 11.7).
                room_id = data.get("channel_id") or broadcast.get("channel_id") or ""
                user_id = bot.user_id if event == "direct_added" else (data.get("user_id") or broadcast.get("user_id") or "")
                if not room_id or not user_id:
                    return
                joined = event != "user_removed"
                # created: the platform made the room around this bot now. A reopened direct
                # channel is announced the same way, but the connection already knew the room
                created = event in ("direct_added", "group_added") and room_id not in bot.rooms
                if user_id == bot.user_id:
                    (bot.rooms.add if joined else bot.rooms.discard)(room_id)
                username = bot.username if user_id == bot.user_id else (await bot.rest.user(user_id)).get("username", user_id)
                await self.on_event(Membership(room_id, username, joined, created))
        return handle

    def _resync_handler(self, bot: _Bot):
        def resync() -> Awaitable[None]:
            """After a reconnect: what the connection missed, re-emitted as posts. The
            floors are taken at the call, not in the coroutine: the socket is live again,
            and a post it delivers while the walk is still paging is newer than the
            outage, not where a room's gap starts."""
            return self._walk(bot, dict(self._last))
        return resync

    async def _walk(self, bot: _Bot, floors: dict[str, Position]) -> None:
        """The outage above ``floors``: the memberships from the list, then every page
        of each channel's posts. The room log drops what it already holds."""
        await self._relist(bot)
        for room_id in list(bot.rooms):
            if room_id not in self._rosters:
                continue
            after = floors.get(room_id)
            try:
                while True:  # every page the socket missed, not the first one
                    page = await self.history(room_id, after=after)
                    for post in page:
                        self._seen_live(room_id, post)
                        await self.on_event(Posted(room_id, post, seen_by=bot.username))
                    if not page:
                        break
                    after = page[-1].position
            except Exception:  # noqa: BLE001
                logger.exception("%s: resync of %s failed", self.name, room_id)
