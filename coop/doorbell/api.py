"""The doorbell API (design §3.2): the :class:`~coop.room.gateway.Gateway` behind an
aiohttp application, one bearer token per agent.

The endpoints and what each answers:

```
GET  /v1/agents/me/wake?wait=S          {"wake": <wake> | null}; waits up to S seconds
GET  /v1/agents/me/pending?wait=S       {"pending": {"waiting": seconds, "lease": bool} | null}; waits up to S
                                        seconds for a wake to be issued; claims nothing, and is not a sign of life
GET  /v1/agents/me/posts?wake=W         {"wake": <wake>, "posts": [<post>]}
GET  /v1/agents/me/posts?room=R         {"posts": [<post>]}; &after=ID from that post, &last=N the newest N
POST /v1/agents/me/posts                {"post": <post> | null, "warnings": [..]}; body is a reply, plus "room";
                                        or multipart: the reply as the part "reply", then one "file" part per
                                        entry of its "files" list ({name, content_type, size}), in order
POST /v1/agents/me/done                 {"done": true | false}; body {wake_id, answered, failed, misrouted, subscriptions}; 422 {error, threads} refuses it
POST /v1/agents/me/bio                  {"version": N}; body {text}
GET  /v1/agents/me                      {"rooms": [handle, ...], "bio_version": N, "bio_stale": bool}
GET  /v1/rules                          {"version": N, "text": "..."}
GET  /v1/agents/me/attachments/{id}     the file, streamed, by the handle a read printed
```

Errors answer ``{"error": "..."}``: 401 for a missing or unknown token, 403 for a room
whose roster does not list the agent, 404 for a room the gateway does not watch, 409
for a wake id with no live lease, 400 for a reply with nothing postable, 422 for a
send the gateway refused (``reasons`` beside ``error``), 413 for a file over
``gateway.attachments`` (nothing posted), 408 for a file whose transfer ran past the
timeout (nothing posted), 502 for a post the platform refused or, with ``file`` beside
``error``, a file it refused (nothing posted), 504 when the platform did not answer
and the outcome is unknown (the client treats it as a lost response, design §3.3). A
download that fails once its headers are sent ends short of its length: the client
sees a truncated body, never a file. The token is compared in constant time and never
logged.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

from aiohttp import BodyPartReader, MultipartReader, web

from ..errors import InvalidReply, NoLiveLease, RefusedDone, RefusedSend, RoomUnresolved
from ..room.attachments import AttachmentRefused, TransferTimeout
from ..room.gateway import Gateway
from ..room.model import SUBSCRIPTIONS, Post, Upload, Wake
from ..room.platform import PlatformError, RefusedAttachment, RefusedPost
from ..wire import decode_reply, encode_post, encode_wake

logger = logging.getLogger(__name__)

DEFAULT_WAIT = 30.0
MAX_WAIT = 120.0
_HEADER_UNSAFE = re.compile(r'[\x00-\x1f\x7f"]')
DOORBELL = web.AppKey("doorbell", "_Doorbell")
AGENT = web.RequestKey("agent", str)


@dataclass
class _Doorbell:
    gateway: Gateway
    tokens: dict[str, str]  # token -> agent
    rules_text: str
    # One persistent listener per agent, set by every wake the gateway issues for it;
    # a long-poll waits on it (``Gateway.subscribe`` has no unsubscribe, so one per
    # request would leak).
    signals: dict[str, asyncio.Event] = field(default_factory=dict)

    def agent_of(self, token: str) -> str | None:
        found = None
        for candidate, agent in self.tokens.items():
            # every entry is compared, so the time taken does not say which one matched
            if hmac.compare_digest(candidate.encode(), token.encode()):
                found = agent
        return found

    def signal(self, agent: str) -> asyncio.Event:
        event = self.signals.get(agent)
        if event is None:
            event = self.signals[agent] = asyncio.Event()

            async def listener(wake: Wake) -> None:
                event.set()

            self.gateway.subscribe(agent, listener)
        return event


RULES = Path(__file__).resolve().parent.parent / "rules.md"  # its version: ``Gateway``'s ``RULES_VERSION``


def build_app(gateway: Gateway, tokens: dict[str, str], rules_text: str | None = None) -> web.Application:
    """``tokens`` maps each bearer token to the agent it names, and is held by
    reference: the daemon edits it on a reload and the next request sees the change.
    ``rules_text`` is the room-rules document (design §3.3); the package's
    ``rules.md`` unless given."""
    doorbell = _Doorbell(gateway, tokens, RULES.read_text() if rules_text is None else rules_text)
    app = web.Application(middlewares=[_authenticate])
    app[DOORBELL] = doorbell
    app.router.add_get("/v1/agents/me/wake", wake)
    app.router.add_get("/v1/agents/me/pending", pending)
    app.router.add_get("/v1/agents/me/posts", read)
    app.router.add_post("/v1/agents/me/posts", send)
    app.router.add_post("/v1/agents/me/done", done)
    app.router.add_post("/v1/agents/me/bio", bio)
    app.router.add_get("/v1/agents/me", me)
    app.router.add_get("/v1/rules", rules)
    app.router.add_get("/v1/agents/me/attachments/{handle}", attachment)
    return app


@web.middleware
async def _authenticate(request: web.Request, handler):
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    agent = request.app[DOORBELL].agent_of(token) if scheme == "Bearer" and token else None
    if agent is None:
        return _error(401, "unknown or missing bearer token")
    request[AGENT] = agent
    return await handler(request)


def _error(status: int, message: str, **more) -> web.Response:
    return web.json_response({"error": message, **more}, status=status)


def _posts(gateway: Gateway, agent: str, room: str, posts: list[Post], wake_id: str | None = None) -> list[dict]:
    return [encode_post(gateway.deliverable(agent, room, p, wake_id)) for p in posts]


# ── handlers ────────────────────────────────────────────────────────────────


def _wait(request: web.Request) -> float | None:
    try:
        return min(float(request.query.get("wait", DEFAULT_WAIT)), MAX_WAIT)
    except ValueError:
        return None


async def pending(request: web.Request) -> web.Response:
    """Whether a wake of the agent's waits unclaimed, and for how long: the doorbell
    alone, for a process that rings the agent and leaves the wake to it. Long-polls
    until a wake is issued; one already waiting answers at once. The wake stays where
    it is, with its lease not started, and the answer carries nothing of it. ``lease``
    says the agent holds a lease in another room: it is there, and busy."""
    doorbell: _Doorbell = request.app[DOORBELL]
    agent = request[AGENT]
    wait = _wait(request)
    if wait is None:
        return _error(400, "wait: a number of seconds")
    signal = doorbell.signal(agent)
    signal.clear()
    waiting = doorbell.gateway.pending(agent)
    if waiting is None and wait > 0:
        try:
            await asyncio.wait_for(signal.wait(), wait)
        except TimeoutError:
            pass
        waiting = doorbell.gateway.pending(agent)
    found = None if waiting is None else {"waiting": waiting, "lease": doorbell.gateway.holds_lease(agent)}
    return web.json_response({"pending": found})


async def wake(request: web.Request) -> web.Response:
    """Long-poll the agent's next wake. The gateway stamps ``last_seen`` at arrival,
    the lease starts at the poll that picks the wake up (design §3.2)."""
    doorbell: _Doorbell = request.app[DOORBELL]
    agent = request[AGENT]
    wait = _wait(request)
    if wait is None:
        return _error(400, "wait: a number of seconds")
    signal = doorbell.signal(agent)
    signal.clear()
    found = doorbell.gateway.poll(agent)
    if found is None and wait > 0:
        try:
            await asyncio.wait_for(signal.wait(), wait)
        except TimeoutError:
            pass
        if _client_gone(request):
            # the agent left while we waited: picking the wake up now would start a
            # lease nobody holds; it stays pending for the agent's next poll
            return web.json_response({"wake": None})
        found = doorbell.gateway.poll(agent)
    return web.json_response({"wake": None if found is None else encode_wake(found)})


def _client_gone(request: web.Request) -> bool:
    transport = request.transport
    return transport is None or transport.is_closing()


async def read(request: web.Request) -> web.Response:
    doorbell: _Doorbell = request.app[DOORBELL]
    gateway, agent = doorbell.gateway, request[AGENT]
    wake_id, room = request.query.get("wake"), request.query.get("room")
    if (wake_id is None) == (room is None):
        return _error(400, "read names a wake or a room, not both")
    if wake_id is not None:
        try:
            found, posts = gateway.read(agent, wake_id)
        except NoLiveLease as exc:
            return _error(409, str(exc))
        return web.json_response({"wake": encode_wake(found),
                                  "posts": _posts(gateway, agent, found.room, posts, wake_id)})
    refused = _room_refusal(gateway, agent, room)
    if refused is not None:
        return refused
    after = request.query.get("after")
    last = request.query.get("last")
    if last is not None and not (last.isascii() and last.isdigit() and len(last) <= 9 and int(last) >= 1):
        return _error(400, "last: a count of posts, 1 or more")
    if after is not None and last is not None:
        return _error(400, "after and last: one or the other")
    try:
        posts = gateway.read_room(agent, room, after, None if last is None else int(last))
    except KeyError:
        return _error(404, f"no post {after!r} in room {room!r}")
    return web.json_response({"posts": _posts(gateway, agent, room, posts)})


async def send(request: web.Request) -> web.Response:
    doorbell: _Doorbell = request.app[DOORBELL]
    gateway, agent = doorbell.gateway, request[AGENT]
    body, parts = await _send_body(request)
    if body is None:
        return _error(400, "send: a JSON reply")
    problem = (_typed(body, thread=str, to=list, text=str, control=dict, wake_id=str, room=str, open_question=str,
                      subscription=str)
               or _control_typed(body) or _files_typed(body) or _subscription_typed(body.get("subscription")))
    if problem is not None:
        return _error(400, f"send: {problem}")
    if body.get("open_question") is not None:
        # one line on the trace, as a ``misrouted`` reason is; a blank one stays blank, and is refused
        body["open_question"] = _one_line(body["open_question"]) or ""
    refused = _default_thread(gateway, agent, body)
    if refused is None and body.get("room") is not None:
        refused = _room_refusal(gateway, agent, body["room"])
    if refused is not None:
        return refused
    reply, room = decode_reply(body), body.get("room")
    if body.get("files"):
        if parts is None:
            return _error(400, "send: files travel as the parts of a multipart request")
        reply.files = tuple(Upload(f["name"], f.get("content_type") or "application/octet-stream", int(f["size"]),
                                   _file_part(parts, f["name"])) for f in body["files"])
    try:
        core, bot = gateway.room_for(agent, reply, room)
        gateway.check_files(core, bot, reply)
        sent = await core.send(bot, reply)
    except (NoLiveLease, RoomUnresolved, InvalidReply, RefusedSend, RefusedPost,
            AttachmentRefused, TransferTimeout, RefusedAttachment, PlatformError) as exc:
        return _send_refusal(exc, reply.thread)
    post = sent.post
    # ``warnings``: the rules a room that does not enforce let the send break (design §3.5)
    return web.json_response({"post": None if post is None else encode_post(gateway.deliverable(agent, core.room, post)),
                              "warnings": list(sent.warnings)})


async def _send_body(request: web.Request) -> tuple[dict | None, MultipartReader | None]:
    """The reply document, and the multipart reader when the send carries files."""
    if request.content_type != "multipart/form-data":
        return await _json(request), None
    try:
        parts = await request.multipart()
    except ValueError:  # a multipart content type with no usable boundary: not a send
        return None, None
    return await _reply_part(parts), parts


async def _reply_part(parts: MultipartReader) -> dict | None:
    """The ``reply`` part of a multipart send, first in the body; the file parts stay
    unread for :func:`_file_part`, so a file is streamed to the platform as it arrives."""
    part = await parts.next()
    if not isinstance(part, BodyPartReader) or part.name != "reply":
        return None
    try:
        body = json.loads(await part.text())
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


async def _file_part(parts: MultipartReader, name: str) -> AsyncIterator[bytes]:
    """The bytes of the next ``file`` part, read as the platform takes them. The parts
    arrive in the order the ``files`` list declares, which is the order a connector
    uploads them in."""
    part = await parts.next()
    if not isinstance(part, BodyPartReader) or part.name != "file":
        raise AttachmentRefused(f"attachment {name}: no file part where one was declared", name)
    while chunk := await part.read_chunk():
        yield chunk


def _files_typed(body: dict) -> str | None:
    if body.get("files") is not None and not isinstance(body["files"], list):
        return "files must be a list"
    for entry in body.get("files") or ():
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
            return "each file needs a name"
        if not isinstance(entry.get("size"), int) or isinstance(entry["size"], bool) or entry["size"] < 0:
            return f"file {entry['name']}: a size in bytes"
        if entry.get("content_type") is not None and not isinstance(entry["content_type"], str):
            return f"file {entry['name']}: content_type must be a string"
        if any(c in (entry.get("content_type") or "") for c in "\r\n"):  # a header line on either platform's upload
            return f"file {entry['name']}: content_type must not contain a line break"
    return None


def _default_thread(gateway: Gateway, agent: str, body: dict) -> web.Response | None:
    """A wake's send with neither thread nor room goes to the wake's starting thread.
    With a room and no thread the send is a new top-level post there."""
    if body.get("thread") is not None or body.get("room") is not None:
        return None
    if not isinstance(body.get("wake_id"), str):
        return _error(400, "send: an unsolicited send names its room or thread")
    try:
        body["thread"] = gateway.starting_thread(agent, body["wake_id"])
    except NoLiveLease as exc:
        return _error(409, f"{exc}; nothing was posted")
    return None


def _send_refusal(exc: Exception, thread: str | None = None) -> web.Response:
    if isinstance(exc, NoLiveLease):
        return _error(409, f"{exc}; nothing was posted")
    if isinstance(exc, RoomUnresolved):
        return _error(404, str(exc))
    if isinstance(exc, InvalidReply):
        return _error(400, str(exc))
    if isinstance(exc, RefusedSend):
        return _error(422, "refused", reasons=exc.reasons)
    if isinstance(exc, AttachmentRefused):
        return _error(413, str(exc), thread=thread)
    if isinstance(exc, TransferTimeout):
        return _error(408, str(exc), thread=thread)
    if isinstance(exc, RefusedAttachment):
        return _error(502, str(exc), thread=thread, file=exc.name, reason=exc.reason)
    if isinstance(exc, PlatformError):
        return _error(504, f"the platform did not answer: {exc}", thread=thread)
    return _error(502, str(exc), thread=getattr(exc, "thread", None))


async def done(request: web.Request) -> web.Response:
    doorbell: _Doorbell = request.app[DOORBELL]
    body = await _json(request)
    if body is None or not isinstance(body.get("wake_id"), str):
        return _error(400, "done: a JSON body with wake_id")
    problem = _typed(body, answered=list, failed=str, misrouted=str, subscriptions=dict) or _subscriptions_typed(body)
    if problem is not None:
        return _error(400, f"done: {problem}")
    answered = tuple(body.get("answered") or ())
    failed = body.get("failed")
    misrouted = _one_line(body.get("misrouted"))
    try:
        ok = await doorbell.gateway.done(request[AGENT], body["wake_id"], answered, failed, misrouted,
                                         body.get("subscriptions"))
    except RefusedDone as exc:
        return _error(422, str(exc), threads=list(exc.threads))
    except InvalidReply as exc:  # a subscription for a thread the room does not hold: nothing moved
        return _error(400, f"done: {exc}")
    except PlatformError as exc:
        return _error(504, f"the platform did not answer: {exc}")
    return web.json_response({"done": ok})


async def bio(request: web.Request) -> web.Response:
    doorbell: _Doorbell = request.app[DOORBELL]
    body = await _json(request)
    if body is None or not isinstance(body.get("text"), str):
        return _error(400, "bio: a JSON body with text")
    return web.json_response({"version": doorbell.gateway.bio(request[AGENT], body["text"])})


async def me(request: web.Request) -> web.Response:
    """The agent's rooms, its bio version and whether the bio is missing or stale: what
    ``coop rooms`` prints, what ``coop agent bio`` compares before and after its command,
    and what ``coop agent run`` pushes for at start (design §3.3, §3.4)."""
    doorbell: _Doorbell = request.app[DOORBELL]
    gateway = doorbell.gateway
    state = gateway.agents.get(request[AGENT])
    return web.json_response({"rooms": gateway.rooms_of(request[AGENT]),
                              "bio_version": 0 if state is None else state.bio_version,
                              "bio_stale": gateway.bio_stale(request[AGENT])})


async def rules(request: web.Request) -> web.Response:
    doorbell: _Doorbell = request.app[DOORBELL]
    return web.json_response({"version": doorbell.gateway.rules_version, "text": doorbell.rules_text})


async def attachment(request: web.Request) -> web.StreamResponse:
    doorbell: _Doorbell = request.app[DOORBELL]
    handle = request.match_info["handle"]
    # one deadline for the whole fetch, the writes to the agent included: a reader that
    # stops reading does not hold the handler and the platform's stream past it
    deadline = asyncio.get_running_loop().time() + doorbell.gateway.limits.transfer_timeout_seconds
    try:
        found, chunks = doorbell.gateway.fetch_attachment(request[AGENT], handle)
        first = await anext(chunks, b"")  # what the platform refuses, it refuses here, before any header
    except KeyError:
        return _error(404, f"no attachment {handle!r}: fetch by the handle a read printed")
    except PermissionError as exc:
        return _error(403, str(exc))
    except AttachmentRefused as exc:
        return _error(413, str(exc))
    except TransferTimeout as exc:
        return _error(408, str(exc))
    except PlatformError as exc:
        return _error(504, f"the platform did not answer: {exc}")
    name = _HEADER_UNSAFE.sub("", found.name)  # a control character or a quote would break the header
    response = web.StreamResponse(headers={"Content-Type": found.content_type or "application/octet-stream",
                                           "Content-Disposition": f'attachment; filename="{name}"'})
    if found.size:
        response.content_length = found.size  # a short body is then a truncation the client can see
    try:
        async with asyncio.timeout_at(deadline):
            await response.prepare(request)
            await response.write(first)
            async for chunk in chunks:
                await response.write(chunk)
    except (PlatformError, TransferTimeout, AttachmentRefused, TimeoutError) as exc:
        # the headers are out: the body ends short of its length (or of the chunked
        # terminator) and the client discards it; closing the transport here, rather
        # than raising, keeps aiohttp from logging a traceback for an ordinary break
        logger.warning("attachment %s: the transfer broke: %s", handle, str(exc) or type(exc).__name__)
        response.force_close()
        if request.transport is not None:
            request.transport.close()
        return response
    await response.write_eof()
    return response


# ── helpers ─────────────────────────────────────────────────────────────────


async def _json(request: web.Request) -> dict | None:
    try:
        body = await request.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


MISROUTED_MAX = 200  # characters of the agent's reason kept on the trace line


def _one_line(reason: str | None) -> str | None:
    """An agent's reason (``misrouted`` on a ``done``, ``open_question`` on a send) as one
    trace field: whitespace runs collapsed, cut at :data:`MISROUTED_MAX`, ``None`` when
    empty. A reason is for the operator reading the log; its wording never refuses anything."""
    if reason is None:
        return None
    text = " ".join(reason.split())
    return text[:MISROUTED_MAX] or None


def _typed(body: dict, **types: type) -> str | None:
    """The first field whose value is present, not ``None`` and not of its type (a list
    must hold strings); ``None`` when every field is well typed."""
    for name, kind in types.items():
        value = body.get(name)
        if value is None:
            continue
        if not isinstance(value, kind) or (kind is list and not all(isinstance(v, str) for v in value)):
            return f"{name} must be {'a list of strings' if kind is list else 'a ' + kind.__name__}"
    return None


MAX_SUBSCRIPTIONS = 100  # thread subscriptions one ``done`` may set; how many a bot holds in a room is not limited


def _subscription_typed(mode) -> str | None:
    """A thread subscription is one of the three modes (docs/design/agent-participation.md §3.2)."""
    if mode is not None and mode not in SUBSCRIPTIONS:
        return f"subscription must be one of {', '.join(SUBSCRIPTIONS)}"
    return None


def _subscriptions_typed(body: dict) -> str | None:
    """A ``done``'s subscriptions: thread → mode, each entry checked (``_typed`` sees only
    that it is a dict), and no more of them than a turn has threads to decide about: each
    is looked up in the room's log, under the room's lock."""
    if len(body.get("subscriptions") or {}) > MAX_SUBSCRIPTIONS:
        return f"subscriptions: at most {MAX_SUBSCRIPTIONS} threads on one done"
    for thread, mode in (body.get("subscriptions") or {}).items():
        if not isinstance(mode, str) or _subscription_typed(mode) is not None:
            return f"subscriptions: {thread} must be one of {', '.join(SUBSCRIPTIONS)}"
    return None


def _control_typed(body: dict) -> str | None:
    """A control's value is ``all`` or a list of names (section 5.3)."""
    for key, value in (body.get("control") or {}).items():
        if value != "all" and not (isinstance(value, list) and all(isinstance(n, str) for n in value)):
            return f"control {key} must be \"all\" or a list of strings"
    return None


def _room_refusal(gateway: Gateway, agent: str, room: str) -> web.Response | None:
    """404 for a room the gateway does not watch, 403 for one whose roster does not
    list the agent; ``None`` when the agent may act there."""
    if room not in gateway.rooms:
        return _error(404, f"no room {room!r}")
    if not gateway.hosts(agent, room):
        return _error(403, f"{agent} is not in the roster of room {room!r}")
    return None
