"""``coop debug conversation``: one room's window as a timeline — every post, the
classifier's decision on it and every agent turn — read back from the daemon's log,
where each trace event is one ``coop.trace`` line (:func:`parse_described` is the
inverse of the line's text), with each post's text as the platform has it now,
fetched through the daemon by a bot hosted in the room (design §3.1).

An event is the room's when it names the room, a wake of the room (``w-<handle>-N``),
or a thread or post the log saw posted in the room. What the log cannot place in a
room — a sweep, a cursor save, a backoff: gateway and bot, no room, thread or wake —
is left out. A window across a room's rename shows the part after it: the lines
before carry the old handle.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from .room.trace import parse_described

LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3}) \w+ coop\.trace: (.*)$")
STAMP = "%Y-%m-%d %H:%M:%S,%f"


@dataclass
class LoggedEvent:
    time: datetime
    kind: str
    fields: dict[str, Any]


@dataclass
class Window:
    events: list[LoggedEvent]
    warnings: list[str] = field(default_factory=list)

    @property
    def post_ids(self) -> list[str]:
        return [e.fields["id"] for e in self.events if e.kind == "post"]


def parse_when(text: str, today: date) -> datetime:
    """A local time: ``2026-12-11T19:27``, ``2026-12-11 19:27:05``, or ``19:27`` for
    today; seconds optional."""
    try:
        if "-" in text:
            return datetime.fromisoformat(text)
        return datetime.combine(today, time.fromisoformat(text))
    except ValueError:
        raise ValueError(f"not a time: {text!r} (2026-12-11T19:27, or 19:27 for today; seconds optional)") from None


def read_window(log: Path, handle: str, start: datetime, end: datetime) -> Window:
    """The room's events between ``start`` and ``end`` (inclusive), and every later
    event of a wake seen inside them: a turn at the edge is read to its end, not left
    looking hung. A warning when the log begins after ``start``."""
    first, ids, later = _scan(log, handle, start)
    window = Window([])
    if first is None:
        window.warnings.append(f"[WARNING] {log}: no trace line; is it the daemon's log?")
        return window
    if first > start:
        window.warnings.append(f"[WARNING] the log begins at {first:%Y-%m-%d %H:%M:%S}, after {start:%Y-%m-%d %H:%M:%S}: "
                               "the timeline's start may be missing")
    wake_mark = f"w-{handle}-"
    followed: set[str] = set()  # wakes seen inside the window
    for at, text in later:
        kind, fields = parse_described(text)
        wake = fields.get("wake")
        own_wake = isinstance(wake, str) and wake.startswith(wake_mark) and wake[len(wake_mark):].isdigit()
        if not (own_wake or fields.get("room") == handle or fields.get("thread") in ids or fields.get("post") in ids):
            continue
        if at <= end:
            if own_wake:
                followed.add(wake)
        elif wake not in followed:
            continue
        window.events.append(LoggedEvent(at, kind, fields))
    return window


def _scan(log: Path, handle: str, start: datetime) -> tuple[datetime | None, set[str], list[tuple[datetime, str]]]:
    """One pass: the first line's time, the room's post and thread ids from every
    ``post`` line, and the lines from ``start`` on, parsed once the ids are known."""
    room_mark = f"room={handle!r}"
    first: datetime | None = None
    ids: set[str] = set()
    later: list[tuple[datetime, str]] = []
    with log.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            m = LINE.match(line.rstrip("\n"))
            if m is None:
                continue
            at = datetime.strptime(m[1], STAMP)
            first = at if first is None else first
            if m[2].startswith("post ") and room_mark in m[2]:
                _, fields = parse_described(m[2])
                ids.update((fields.get("id"), fields.get("thread")))
            if at >= start:
                later.append((at, m[2]))
    return first, ids, later


# ── rendering ───────────────────────────────────────────────────────────────


ID_KEYS = ("thread", "post", "wake", "delivered", "own", "answered")  # ids, shown short; everything else as repr


def _short(value: Any) -> str:
    """A post or thread id cut to eight characters; a wake id to its number."""
    if not isinstance(value, str):
        return str(value)
    if value.startswith("w-"):
        return "#" + value.rsplit("-", 1)[-1]
    return value[:8]


def _field(key: str, value: Any) -> str:
    if key in ID_KEYS:
        shown = "[" + ", ".join(_short(v) for v in value) + "]" if isinstance(value, (list, tuple)) else _short(value)
    else:
        shown = repr(value)
    return f"{key}={shown}"


def _post(fields: dict, texts: dict[str, str | None], errors: dict[str, str]) -> str:
    pid = fields["id"]
    head = f"post  {_short(pid)}  {fields.get('author')}"
    head += "" if fields.get("thread") == pid else f"  in {_short(fields.get('thread'))}"
    if fields.get("mentions"):
        head += f"  @{' @'.join(fields['mentions'])}"
    if pid in errors:
        body = f"<not fetched: {errors[pid]}>"
    elif pid not in texts:
        return head
    elif texts[pid] is None:
        body = "<deleted>"
    else:
        body = texts[pid] or "<empty>"
    return head + "\n" + "\n".join(f"{' ' * 14}| {line}" for line in body.splitlines() or [""])


def _classifier(fields: dict) -> str:
    reasons = fields.get("reasons") or {}
    add = ", ".join(f"{b} ({reasons[b]})" if b in reasons else b for b in fields.get("add") or []) or "nobody"
    out = f"classifier  on {_short(fields.get('post'))}  add {add}"
    if fields.get("remove"):
        out += f"  remove {', '.join(fields['remove'])}"
    if fields.get("fallback"):
        out += f"  fallback={fields['fallback']}"
    return out


def _turn_start(fields: dict) -> str:
    delivered = ", ".join(_short(t) for t in fields.get("delivered") or [])
    return (f"wake {_short(fields.get('wake'))}  {fields.get('bot')}  {fields.get('source')}  "
            f"thread {_short(fields.get('thread'))}  delivered [{delivered}]")


def _in_wake(verb: str):
    def render(fields: dict) -> str:
        tail = "  ".join(_field(k, v) for k, v in fields.items() if k not in ("gateway", "bot", "wake"))
        return f"  {fields.get('bot')}  {verb} {_short(fields.get('wake'))}" + (f"  {tail}" if tail else "")
    return render


def _turn_end(fields: dict) -> str:
    return (f"  {fields.get('bot')}  end {_short(fields.get('wake'))}  {fields.get('outcome')}  "
            f"posts={fields.get('posts')}")


def _generic(kind: str, fields: dict) -> str:
    return f"{kind}  " + "  ".join(_field(k, v) for k, v in fields.items() if k != "gateway")


_RENDER = {"turn_start": _turn_start, "classifier_decision": _classifier, "turn_end": _turn_end,
           "lease_started": _in_wake("lease"), "read": _in_wake("read"), "send": _in_wake("send")}


def timeline(handle: str, start: datetime, end: datetime, window: Window,
             texts: dict[str, str | None], errors: dict[str, str]) -> str:
    """The human form: one line per event, the time to the millisecond, a post's text
    indented under it; the day is a heading, repeated when it changes."""
    lines = [f"{handle}  {start:%Y-%m-%d %H:%M:%S} .. {end:%Y-%m-%d %H:%M:%S}  ({len(window.events)} events)"]
    day: date | None = None
    for e in window.events:
        if e.time.date() != day:
            day = e.time.date()
            lines.append(f"── {day:%Y-%m-%d} ──")
        if e.kind == "post":
            text = _post(e.fields, texts, errors)
        elif e.kind in _RENDER:
            text = _RENDER[e.kind](e.fields)
        else:
            text = _generic(e.kind, e.fields)
        lines.append(f"{e.time:%H:%M:%S}.{e.time.microsecond // 1000:03d}  {text}")
    return "\n".join(lines)


def json_lines(window: Window, texts: dict[str, str | None], errors: dict[str, str]) -> str:
    """One object per event: ``time`` (ISO, local), ``kind``, the fields; a post also
    carries ``text`` (``null`` for a deleted one) or ``text_error``."""
    out = []
    for e in window.events:
        record: dict[str, Any] = {"time": e.time.isoformat(timespec="milliseconds"), "kind": e.kind, **e.fields}
        if e.kind == "post":
            pid = e.fields["id"]
            if pid in errors:
                record["text_error"] = errors[pid]
            elif pid in texts:
                record["text"] = texts[pid]
        out.append(json.dumps(record, ensure_ascii=False, default=str))
    return "\n".join(out)
