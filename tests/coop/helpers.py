"""Builders for the room-core tests.

They live here and not in ``tests/helpers.py`` for the reason `CLAUDE.md` names as the
only one that carries weight: reuse must not fuse two independent layers. The
simulator's builders (``tests/roomsim/helpers.py``) are the model for these; the
simulator keeps its own until design §6.2's replay parity has been run.

Every builder runs the real constructors (``RoomCore``, ``Gateway``, ``FakeAgent``).
The simulated environment (clock, room, scripted classifier) is the fake agent's own
(``tools/fakeagent/sim.py``), so the scenario runner and the tests build the same thing.
"""

from __future__ import annotations

import asyncio
import json
import re
import ssl
import time
from collections.abc import AsyncIterator, Callable

import httpx
from aiohttp.test_utils import TestServer

from coop.client import InProcessDoorbell
from coop.connectors.base import Credential, MemberInfo, Membership, Posted, RoomInfo, RoomKind
from coop.connectors.normalize import mentions_in
from coop.doorbell.api import build_app
from coop.room.classifier import ClassifierRequest
from coop.room.clock import Clock
from coop.room.controls import parse_controls
from coop.room.core import RoomCore
from coop.room.gateway import Gateway
from coop.room.model import MAIN_THREAD, Attachment, Member, Params, Post, PostKind, Upload
from coop.room.platform import PlatformError, RefusedAttachment, RefusedPost
from coop.room.roster import Roster
from coop.room.trace import Trace
from coop.room.words import count_words
from tools.fakeagent.agent import FakeAgent, Script, Turn, done_everywhere
from tools.fakeagent.sim import FakePlatform, InjectedFailures, ScriptedClassifier, SimClock

__all__ = ["FAST", "Sandbox", "Doorbell", "Script", "Turn", "done_everywhere", "reply", "replies", "item",
           "ScriptedClassifier", "InjectedFailures", "SimClock", "FakePlatform", "members"]

# Fast, eager defaults so a test runs in a few simulated seconds. Real values are open
# decisions (spec section 9); nothing here claims to be one. The lease outlives any
# scripted turn unless a test shortens it. Enforce mode is on here so the holds and
# refusals are visible; the product default is measure mode (design §1.1), and
# ``test_enforce`` runs both.
FAST = Params(
    rate_limit_posts=4,
    rate_limit_words=400,
    rate_limit_seconds=300,
    cooldown_seconds=0,
    sweep_interval_seconds=10,
    catch_up_idle_seconds=60,
    control_ttl_days=1,
    classifier_decision_ttl_seconds=100,
    failure_backoff_seconds=20,
    failure_backoff_max_seconds=60,
    consecutive_invalid_limit=2,
    lease_seconds=1000,
    enforce=True,
)


# ── the sandbox ─────────────────────────────────────────────────────────────


def members(bots=("a", "b", "c"), humans=(("H", "owner"),), extra=()) -> list[Member]:
    found = [Member(name, role) for name, role in humans]
    found += [Member(b, "bot", display_name=b.upper(), nickname=f"{b}-nick", profile=f"{b} profile") for b in bots]
    return found + list(extra)


class Sandbox:
    """One room, one clock, one gateway hosting every bot unless told otherwise, one
    fake agent answering every hosted bot's wakes from ``script``."""

    def __init__(
        self,
        bots=("a", "b", "c"),
        humans=(("H", "owner"),),
        params: Params = FAST,
        script: Callable[[Turn], object] | None = None,
        classifier: ScriptedClassifier | None = None,
        hosted: list[str] | None = None,
        agents: list[str] | None = None,
        extra_members: tuple[Member, ...] = (),
        roster: Roster | None = None,
        is_dm: bool = False,
        start_time: float = 0.0,
        duration: float = 1.0,
        clock: Clock | None = None,
        attach_agent: bool = True,
    ) -> None:
        # ``clock`` is the simulated one unless a test runs on the event loop (the doorbell
        # tests); ``attach_agent=False`` leaves every wake for an HTTP client to poll.
        self.clock = clock if clock is not None else SimClock(start_time)
        self.attach_agent = attach_agent
        self.trace = Trace()
        self.room = FakePlatform("team", members(bots, humans, extra_members), self.clock, self.trace, is_dm=is_dm)
        self.params = params
        self.classifier = classifier if classifier is not None else ScriptedClassifier()
        self.gateways: list[Gateway] = []
        self.bot = FakeAgent(self.clock, script or Script(), duration)
        self.gw = self.add_gateway("g1", hosted or list(bots), agents or list(bots), self.bot, self.classifier, params,
                                   roster=roster)
        self.gateway = self.gateways[0]

    def add_gateway(self, name, hosted, agents=None, agent: FakeAgent | None = None, classifier=None,
                    params=None, roster: Roster | None = None) -> RoomCore:
        gateway = Gateway(self.clock, self.trace, name=name)
        roster = roster or Roster.from_members(self.room.members().values(), agents or list(hosted))
        core = RoomCore(
            self.room.name, self.room, self.clock, self.trace, hosted, roster,
            params or self.params, classifier if classifier is not None else self.classifier, name=name,
        )
        gateway.add_room(core)
        agent = agent or self.bot
        for bot in hosted if self.attach_agent else ():
            agent.attach(bot, InProcessDoorbell(gateway, bot))
            gateway.subscribe(bot, agent.on_wake)
        self.room.cores.append(core)
        self.gateways.append(gateway)
        gateway.start()
        return core

    def add_room(self, name: str, hosted: list[str], humans=(("H", "owner"),)) -> FakePlatform:
        """A second room on the first gateway, hosting ``hosted`` there."""
        room = FakePlatform(name, members(tuple(hosted), humans), self.clock, self.trace)
        roster = Roster.from_members(room.members().values(), hosted)
        core = RoomCore(name, room, self.clock, self.trace, hosted, roster, self.params, self.classifier,
                        name=self.gateway.name)
        self.gateway.add_room(core)
        room.cores.append(core)
        core.start()
        return room

    async def human(self, text: str, thread: str = MAIN_THREAD, author: str = "H",
                    attachments: tuple[tuple[str, str, bytes], ...] = ()) -> Post:
        return await self.room.post(author, text, thread, attachments=attachments)

    async def post(self, author: str, text: str, thread: str = MAIN_THREAD, kind: PostKind | None = None,
                   attachments: tuple[tuple[str, str, bytes], ...] = ()) -> Post:
        return await self.room.post(author, text, thread, kind, attachments=attachments)

    async def archive(self, thread: str) -> None:
        await self.room.archive(thread)

    async def run(self, seconds: float) -> None:
        await self.clock.run_for(seconds)

    def posts_by(self, bot: str, thread: str | None = None) -> list[Post]:
        return [p for p in self.room.posts if p.author == bot and p.kind == "bot"
                and (thread is None or p.thread == thread)]

    def turns(self, bot: str, source: str | None = None) -> list:
        events = self.trace.of("turn_start", bot=bot)
        return [e for e in events if source is None or e.source == source]


def reply(to, text, thread=None, **more) -> dict:
    found = {"to": list(to), "text": text, **more}
    if thread is not None:
        found["thread"] = thread
    return {"replies": [found]}


def replies(*items) -> dict:
    return {"replies": list(items)}


def item(thread=None, to=None, text=None, control=None, done=False, subscription=None) -> dict:
    found = {}
    if subscription is not None:
        found["subscription"] = subscription
    if thread is not None:
        found["thread"] = thread
    if to is not None:
        found["to"] = list(to)
    if text is not None:
        found["text"] = text
    if control is not None:
        found["control"] = control
    if done:
        found["done"] = True
    return found


# ── the doorbell over HTTP ──────────────────────────────────────────────────


class _KeepHandlers(TestServer):
    """aiohttp's test server cancels a handler when its client disconnects; a production
    runner does not by default (``handler_cancellation=False``). This server keeps
    the default, so the long-poll's behaviour with a client gone is the daemon's."""

    async def _make_runner(self, **kwargs):
        kwargs["handler_cancellation"] = False
        return await super()._make_runner(**kwargs)


class StubDoorbell:
    """A doorbell that answers from a script, for what a gateway on a real port cannot be
    made to do per call: refuse a token, be unreachable, answer an error."""
    def __init__(self) -> None:
        self.rules_calls = 0
        self.done_calls: list[tuple[str, str | None]] = []
        self.polls: list[object] = []
        self.pendings: list[object] = []  # the answers to a pending check (``Pending`` or an error), in turn; then nothing waits

    async def rules(self):
        self.rules_calls += 1
        return 7, f"rules v{self.rules_calls}"

    async def me(self):
        return [], 1, False  # a fresh bio; the start push is off on these runners

    async def done(self, wake_id, answered=(), failed=None):
        self.done_calls.append((wake_id, failed))
        return True

    async def poll(self, wait=0):
        item = self.polls.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def pending(self, wait=0):
        if not self.pendings:
            await asyncio.sleep(wait)
            return None
        item = self.pendings.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


async def once_true(condition, then=lambda: None, seconds: float = 20) -> None:
    """Call ``then`` once ``condition()`` holds: a stop keyed on what the command has
    done, not on a clock a slow runner outlasts. Past the bound ``then`` runs anyway, so
    the test ends on its own assertions and does not hang."""
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        await asyncio.sleep(0.02)
    then()


class Doorbell:
    """One gateway behind the doorbell API on a real port, for the raw-HTTP tests and the
    fake agent's HTTP client. ``tokens`` maps a bearer token to its agent."""

    def __init__(self, gateway: Gateway, tokens: dict[str, str], rules_text: str | None = "rules",
                 tls: ssl.SSLContext | None = None, cancel_handlers: bool = True) -> None:
        self.tokens = tokens
        self.tls = tls
        server = TestServer if cancel_handlers else _KeepHandlers
        self.server = server(build_app(gateway, tokens, rules_text), scheme="https" if tls else "http")

    async def __aenter__(self) -> Doorbell:
        await self.server.start_server(ssl=self.tls)
        return self

    async def __aexit__(self, *exc) -> None:
        await self.server.close()

    @property
    def url(self) -> str:
        return str(self.server.make_url("")).rstrip("/")

    def headers(self, agent: str) -> dict[str, str]:
        token = next(t for t, a in self.tokens.items() if a == agent)
        return {"Authorization": f"Bearer {token}"}


# ── a fake connector ────────────────────────────────────────────────────────


class FakeConnector:
    """A chat server in memory, behind the :class:`~coop.connectors.base.Connector`
    protocol: rooms with members, posts with ``(time_ms, id)`` positions, files by
    id, and one event per bot connection in a room, as the real platforms deliver."""

    name = "fake"

    def __init__(self, on_event=None) -> None:
        self.on_event = on_event
        self.rooms: dict[str, RoomInfo] = {}
        self.membership: dict[str, list[MemberInfo]] = {}
        self.posts: dict[str, list[Post]] = {}
        self.files: dict[str, bytes] = {}
        self.file_limit: int = 0  # the platform's own size limit, 0 = none
        self.chunk_size: int = 4  # a fetch streams in small chunks, so a test sees several
        self.break_fetch_after: int | None = None  # a fetch fails after this many bytes
        self.unreachable: set[str] = set()  # post ids whose text fetch fails
        self.slow: set[str] = set()  # post ids whose text fetch takes longer than any budget
        self.transfer_timeout: float = 120.0
        self.bots: dict[str, str] = {}  # username -> token
        self.rosters: dict[str, Roster] = {}
        self.refusing: set[str] = set()
        self.typed: list[tuple[str, str, str | None]] = []
        self.typing_stopped: list[tuple[str, str, str | None]] = []
        self.started = False
        self._seq = 0
        self.now_ms = int(time.time() * 1000)  # posts are as old as they would be on the platform
        self.health_of: dict[str, str | None] = {}  # a bot's ``health`` line, set by a test
        self.connections: list[str] = []  # every ``add_bot``, in order: a swap is one more
        self.refused_tokens: set[str] = set()  # tokens ``add_bot`` refuses
        self.rooms_of: dict[str, set[str]] = {}  # the room ids each connection listed, for the swap's diff

    # test-side setup
    def add_room(self, room_id: str, name: str, members: list[MemberInfo], kind: RoomKind = "channel") -> RoomInfo:
        self.rooms[room_id] = RoomInfo(room_id, name, kind)
        self.membership[room_id] = list(members)
        self.posts.setdefault(room_id, [])
        return self.rooms[room_id]

    def _hint(self, room_id: str, username: str) -> PostKind | None:
        for m in self.membership.get(room_id, []):
            if m.username == username:
                return "bot" if m.is_bot else None
        return None

    def make_post(self, room_id: str, username: str, text: str, thread: str | None = None,
                  files: tuple[tuple[str, str, bytes], ...] = ()) -> Post:
        """A post as the platform would store it, normalised with the room's roster."""
        self._seq += 1
        self.now_ms += 1
        post_id = f"m{self._seq}"
        attachments = []
        for name, content_type, data in files:
            file_id = f"f{len(self.files) + 1}"
            self.files[file_id] = data
            attachments.append(Attachment(file_id, name, content_type, len(data)))
        roster = self.rosters.get(room_id) or Roster(())
        known = {m.username for m in self.membership.get(room_id, [])} | set(roster.bots)
        post = Post(
            id=post_id, position=(self.now_ms, post_id), time=self.now_ms / 1000, thread=thread or post_id,
            author=username, text=text, kind=roster.kind_of(username, self._hint(room_id, username)),
            mentions=mentions_in(text, known), controls=parse_controls(text), words=count_words(text),
            author_id=f"u_{username}", attachments=tuple(attachments),
        )
        self.posts[room_id].append(post)
        return post

    async def human(self, room_id: str, username: str, text: str, thread: str | None = None, **more) -> Post:
        """A person posts: every bot connection in the room delivers its copy."""
        post = self.make_post(room_id, username, text, thread, **more)
        await self._deliver(room_id, post)
        return post

    async def _deliver(self, room_id: str, post: Post) -> None:
        if self.on_event is None:
            return
        for username in self.bots:
            if any(m.username == username for m in self.membership[room_id]):
                await self.on_event(Posted(room_id, post, seen_by=username))

    async def join(self, room_id: str, username: str) -> None:
        self.membership[room_id].append(MemberInfo(username, is_bot=True))
        if self.on_event is not None and username in self.bots:
            await self.on_event(Membership(room_id, username, joined=True))

    async def leave(self, room_id: str, username: str) -> None:
        self.membership[room_id] = [m for m in self.membership[room_id] if m.username != username]
        if self.on_event is not None and username in self.bots:
            await self.on_event(Membership(room_id, username, joined=False))

    # Connector
    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.started = False

    def configure(self, server) -> None:
        self.server = server

    async def add_bot(self, username: str, credential: Credential) -> list[RoomInfo]:
        self.connections.append(username)
        if credential.token in self.refused_tokens:  # the server's refusal: the bot stays as it was
            raise PlatformError("POST /login: 401: the token is dead")
        before = self.rooms_of.get(username) if username in self.bots else None
        self.bots[username] = credential
        rooms = [info for rid, info in self.rooms.items() if any(m.username == username for m in self.membership[rid])]
        self.rooms_of[username] = {r.id for r in rooms}
        if before is not None and self.on_event is not None:  # the swap: a leave or a join the old connection missed
            for rid in sorted(before - self.rooms_of[username]):
                await self.on_event(Membership(rid, username, joined=False))
            for rid in sorted(self.rooms_of[username] - before):
                await self.on_event(Membership(rid, username, joined=True))
        return rooms

    async def remove_bot(self, username: str) -> None:
        self.bots.pop(username, None)

    def health(self) -> dict[str, str | None]:
        return {username: self.health_of.get(username) for username in self.bots}

    def watch(self, room_id: str, roster: Roster) -> None:
        self.rosters[room_id] = roster

    def unwatch(self, room_id: str) -> None:
        self.rosters.pop(room_id, None)

    async def room(self, room_id: str) -> RoomInfo:
        return self.rooms[room_id]

    async def members(self, room_id: str) -> list[MemberInfo]:
        return list(self.membership[room_id])

    async def history(self, room_id: str, after=None, before=None, limit: int = 60) -> list[Post]:
        posts = [p for p in self.posts[room_id]
                 if (after is None or p.position > after) and (before is None or p.position < before)]
        return posts[-limit:]

    async def post(self, username: str, room_id: str, text: str, thread: str | None,
                   files: tuple[Upload, ...] = ()) -> Post:
        if username not in self.bots:
            raise PermissionError(username)
        if thread in self.refusing:
            raise RefusedPost(thread)
        stored = []
        for upload in files:  # uploaded first, as the platforms do: a refused file posts nothing
            data = b"".join([chunk async for chunk in upload.chunks])
            if self.file_limit and len(data) > self.file_limit:
                raise RefusedAttachment(upload.name, f"{len(data)} bytes is over the platform's limit")
            stored.append((upload.name, upload.content_type, data))
        post = self.make_post(room_id, username, text, thread, tuple(stored))
        await self._deliver(room_id, post)  # the echo, like the platform's
        return post

    async def fetch_file(self, username: str, file_id: str) -> AsyncIterator[bytes]:
        data = self.files[file_id]
        for start in range(0, len(data), self.chunk_size):
            if self.break_fetch_after is not None and start >= self.break_fetch_after:
                raise PlatformError(f"fake: file {file_id}: the connection dropped")
            yield data[start:start + self.chunk_size]

    async def post_text(self, username: str, post_id: str) -> str | None:
        if post_id in self.unreachable:
            raise PlatformError(f"fake: post {post_id}: the connection dropped")
        if post_id in self.slow:
            await asyncio.sleep(10)
        for posts in self.posts.values():
            for post in posts:
                if post.id == post_id:
                    return post.text
        return None

    async def typing(self, username: str, room_id: str, thread: str | None, active: bool = True) -> None:
        (self.typed if active else self.typing_stopped).append((username, room_id, thread))


def classifier_request(text="who can look at the flaky deploy?", addressed=(), history=(), omitted=0, author="H",
                       agents=None, people=(), kind="human", mentions=None) -> ClassifierRequest:
    """What a model-backed classifier is asked: one post in ``main`` after ``history`` (a
    human's unless ``kind`` says otherwise, mentioning the addressed bots unless ``mentions``
    says otherwise), offered three bots — two with bios, one with the display name and
    nickname set."""
    seq = len(history) + 1
    post = Post(id=f"p{seq}", position=seq, time=0.0, thread="main", author=author, text=text, kind=kind,
                mentions=frozenset(addressed if mentions is None else mentions))
    if agents is None:
        agents = (Member("a", "bot", "Alice", "al", "backend engineer"), Member("b", "bot", profile="frontend engineer"),
                  Member("c", "bot"))
    return ClassifierRequest(post, tuple(addressed), tuple(history), omitted, tuple(agents), tuple(people))


class JevStub:
    """TypeSafe's ``POST /v1/systemone`` as an httpx transport: records every request
    (body and headers) and answers each ``speak_<bot>`` question with the probability
    given for that bot (0 when none), or fails with ``status`` and ``body``. A question is
    answered by its ``type``, as the API does: a ``choice`` with ``count`` at ``count_p``,
    the rest of the probability on the first other option. ``answers`` replaces the answer
    to a question id as it is given, for an answer the API should never send."""

    def __init__(self, probabilities: dict[str, float] | None = None, status: int = 200,
                 body: bytes | None = None, take_turns: float = 0.5, count: str = "one", count_p: float = 0.98,
                 open_question_grading: float = 0.5, answers: dict[str, object] | None = None) -> None:
        self.probabilities = probabilities or {}
        self.take_turns = take_turns
        self.count = count
        self.count_p = count_p
        self.open_question_grading = open_question_grading
        self.answers = answers or {}
        self.status = status
        self.body = body
        self.requests: list[dict] = []
        self.headers: list[dict] = []
        self.urls: list[str] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        self.headers.append(dict(request.headers))
        self.requests.append(json.loads(request.content))
        if self.body is not None:
            return httpx.Response(self.status, content=self.body)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": f"stub {self.status}"}})
        answers = {q: self.answers.get(q, self._answer(q, question))
                   for q, question in self.requests[-1]["questions"].items()}
        return httpx.Response(200, json={"model": "jev-1.14.0", "answers": answers,
                                         "usage": {"input_tokens": 300, "output_tokens": 9}})

    def _answer(self, q: str, question: dict) -> dict:
        if question["type"] == "choice":
            probabilities = dict.fromkeys(question["criteria"], 0.0)
            probabilities[next(o for o in probabilities if o != self.count)] = round(1 - self.count_p, 6)
            probabilities[self.count] = self.count_p
            return {"type": "choice", "choice": self.count, "confidence": self.count_p, "probabilities": probabilities}
        named = {"take_turns": self.take_turns, "open_question_grading": self.open_question_grading}
        return {"type": "noul", "noul": named[q] if q in named else self.probabilities.get(q[len("speak_"):], 0.0)}

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)


_LINE_TIME = re.compile(r"^(\[[^\]]*\] #\S+) \d{4}-\d{2}-\d{2} \d{2}:\d{2} ")


def timeless(line: str) -> str:
    """A ``coop read`` or ``send`` post line without its time: the sandbox clock stamps
    posts near the epoch, and a test of the line's other parts reads better without the
    1970 date. The time itself is tested once, on ``post_line`` directly."""
    return _LINE_TIME.sub(r"\1 ", line)


# Every spelling of COOP_HOME the two validators — `coop/paths.py` and
# install.sh's `coop_home_dir` — must agree on: (value, accepted). `~` is
# expanded before the rule applies, so `~/coop` stands for `<HOME>/coop`. The
# rule is one rule so that every writer downstream can embed the value verbatim;
# two review rounds each found a writer that could not. Adding a spelling here
# runs it through both suites.
COOP_HOME_SPELLINGS = (
    ("/srv/coop", True),
    ("/srv/coop-2.0_x/home", True),
    ("~/coop", True),
    ("coop", False),                 # relative
    ("./coop", False),
    ("/", False),                    # the root: no name for the keeper's globs
    ("//srv/coop", False),           # POSIX keeps a leading `//`
    ("/srv/coop/", False),           # trailing `/`
    ("/srv//coop", False),           # empty component
    ("/srv/./coop", False),
    ("/tmp/..", False),              # resolves to `/` past the root check
    ("/srv/../coop", False),
    ("/srv/a b", False),             # space
    ('/srv/a"b', False),             # JSON
    ("/srv/a\\b", False),            # JSON escape, and `\b` reads as a different path
    ("/srv/$USER/coop", False),      # shell expansion in the rc line
    ("/srv/o'neil", False),
    ("/srv/`id`/coop", False),
    ("/srv/a*b", False),             # glob-matched by both permission files
    ("/srv/a?b", False),
    ("/srv/a\tb", False),            # control character
)
