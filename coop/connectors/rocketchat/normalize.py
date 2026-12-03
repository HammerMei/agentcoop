"""A Rocket.Chat message as the room core sees it. Pure: the same function serves the
stream's copy and the history's copy, so a replayed message equals its live one. The
two differ in one place this module hides: ``ts`` is ``{"$date": <ms>}`` on the DDP
stream and an ISO 8601 string over REST (probed on 8.5.1).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone

from ...room.controls import parse_controls
from ...room.model import Attachment, Post, PostKind
from ...room.roster import Roster
from ...room.words import count_words
from ..normalize import mentions_in

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MS = timedelta(milliseconds=1)


def to_ms(ts: object) -> int:
    """A Rocket.Chat timestamp as epoch milliseconds: ``{"$date": ms}`` from the
    stream, an ISO 8601 string (``2026-12-03T05:38:05.898Z``) from REST; 0 for
    neither."""
    if isinstance(ts, dict):
        value = ts.get("$date")
        return int(value) if isinstance(value, (int, float)) else 0
    if isinstance(ts, (int, float)):
        return int(ts)
    if isinstance(ts, str) and ts:
        try:
            when = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return 0
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return (when - _EPOCH) // _MS
    return 0


def to_iso(ms: int) -> str:
    """The form the history endpoints take for ``latest``."""
    return (_EPOCH + ms * _MS).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def is_bot(user: dict) -> bool:
    """The platform's hint: ``rocket.cat`` is ``type: bot``; an account made with the
    ``bot`` role is ``type: user`` with ``bot`` among its roles — which the server
    shows only to an admin or the account itself (probed on 8.5.1), so such a bot is
    known here through the roster, as every hosted bot is."""
    return user.get("type") == "bot" or "bot" in (user.get("roles") or [])


def display_name(user: dict) -> str:
    return user.get("name") or user.get("username", "")


def normalize(msg: dict, author: dict, roster: Roster, known: Iterable[str]) -> Post | None:
    """``author`` is the user document for ``msg["u"]["_id"]``, or ``{}`` when the
    configuration decided the author's kind without it. ``None`` for a system message
    (``t`` is set: a join, an archive), which is not a message."""
    if msg.get("t"):
        return None
    u = msg.get("u") or {}
    name = u.get("username") or author.get("username") or u.get("_id", "")
    hint: PostKind | None = "bot" if is_bot(author) else None
    text = msg.get("msg") or ""
    ms = to_ms(msg.get("ts"))
    files = msg.get("files") or ([msg["file"]] if isinstance(msg.get("file"), dict) else [])
    return Post(
        id=msg["_id"],
        position=(ms, msg["_id"]),
        time=ms / 1000,
        thread=msg.get("tmid") or msg["_id"],
        author=name,
        text=text,
        kind=roster.kind_of(name, hint),
        mentions=mentions_in(text, known),
        controls=parse_controls(text),
        words=count_words(text),
        author_id=u.get("_id", ""),
        attachments=tuple(Attachment(f["_id"], f.get("name", f["_id"]), f.get("type", ""), int(f.get("size", 0)))
                          for f in files if isinstance(f, dict) and f.get("_id")),
    )
