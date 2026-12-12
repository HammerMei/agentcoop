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

import bisect
import json
import re
import tokenize
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from .room.trace import parse_described

STAMPED = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3}) ")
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
    today; seconds optional. No zone: the log's stamps have none."""
    try:
        when = datetime.fromisoformat(text) if "-" in text else datetime.combine(today, time.fromisoformat(text))
    except ValueError:
        raise ValueError(f"not a time: {text!r} (2026-12-11T19:27, or 19:27 for today; seconds optional)") from None
    if when.tzinfo is not None:
        raise ValueError(f"a local time without a zone, as the log's are: {text!r}")
    return when


def read_window(log: Path, handle: str, start: datetime, end: datetime) -> Window:
    """The room's events between ``start`` and ``end`` (inclusive), and every later
    event of a wake seen inside them, the post its ``send`` names included: a turn at
    the edge is read to its end, not left looking hung. Warnings when the log begins
    after ``start``, never names the room, or holds lines that cannot be read."""
    scan = _scan(log, handle, start, end)
    window = Window([], _warnings(scan, log, handle, start))
    if scan.first is None:
        return window
    wake_mark = f"w-{handle}-"
    followed: set[str] = set()  # wakes seen inside the window
    pending: dict[str, LoggedEvent] = {}  # posts after ``end``, kept if a followed wake's send names them
    wanted: set[str] = set()  # posts a followed wake's send named before their line
    for at, text in scan.later:
        try:
            kind, fields = parse_described(text)
        except (SyntaxError, ValueError, tokenize.TokenError):
            scan.unreadable += 1
            continue
        wake = fields.get("wake")
        own_wake = isinstance(wake, str) and wake.startswith(wake_mark) and wake[len(wake_mark):].isdigit()
        if not (own_wake or fields.get("room") == handle or fields.get("thread") in scan.ids or fields.get("post") in scan.ids):
            continue
        event = LoggedEvent(at, kind, fields)
        if at > end:
            _after_end(window, event, own_wake and wake in followed, pending, wanted)
            continue
        if own_wake:
            followed.add(wake)
        window.events.append(event)
    if scan.unreadable:
        window.warnings.append(f"[WARNING] {scan.unreadable} trace line(s) could not be read (cut short?) and were skipped")
    return window


def _after_end(window: Window, event: LoggedEvent, followed: bool, pending: dict[str, LoggedEvent],
               wanted: set[str]) -> None:
    """Past the window: a followed wake's events are kept, and so is the post its
    ``send`` names, whichever line the platform's delivery put first; the rest dropped."""
    if event.kind == "post":
        if event.fields.get("id") in wanted:
            window.events.append(event)
        else:
            pending[event.fields.get("id")] = event
    elif followed:
        if event.kind == "send":
            named = event.fields.get("post")
            if named in pending:  # its line came earlier: back into its place, not the send's
                bisect.insort_left(window.events, pending.pop(named), key=lambda e: e.time)  # before an equal stamp: its line was first
            else:
                wanted.add(named)
        window.events.append(event)


def _warnings(scan: _Scan, log: Path, handle: str, start: datetime) -> list[str]:
    if scan.first is None:
        return [f"[WARNING] {log}: no stamped line; is it the daemon's log?"]
    out = []
    if scan.first > start:
        out.append(f"[WARNING] the log begins at {scan.first:%Y-%m-%d %H:%M:%S}, after {start:%Y-%m-%d %H:%M:%S}: "
                   "the timeline's start may be missing")
    if not scan.named:
        out.append(f"[WARNING] the log never names the room {handle!r}; the handle is as `coop list` shows it")
    return out


@dataclass
class _Scan:
    first: datetime | None = None  # the first stamped line's time, trace or not
    named: bool = False  # the log names the room somewhere
    ids: set[str] = field(default_factory=set)  # the room's post and thread ids
    later: list[tuple[datetime, str]] = field(default_factory=list)  # the lines from ``start`` on
    unreadable: int = 0


def _scan(log: Path, handle: str, start: datetime, end: datetime) -> _Scan:
    """One pass: the room's post and thread ids from every ``post`` line and every
    ``turn_start`` of its wakes (a thread the log never saw posted, backfilled after a
    restart, is known from the wakes on it); the lines from ``start`` on, parsed once
    the ids are known — past ``end`` only a wake's lines and the room's posts can
    qualify, so only those are kept."""
    room_mark = f"room={handle!r}"
    own_wake = re.compile(rf"wake='w-{re.escape(handle)}-\d+'")  # whole: `mm:prod` is a prefix of `mm:prod-2`
    scan = _Scan()
    with log.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if scan.first is None and (stamped := STAMPED.match(line)):
                scan.first = datetime.strptime(stamped[1], STAMP)
            m = LINE.match(line.rstrip("\n"))
            if m is None:
                continue
            text = m[2]
            is_post, is_wake = text.startswith("post ") and room_mark in text, own_wake.search(text) is not None
            if is_post or (is_wake and text.startswith("turn_start ")):
                try:
                    _, fields = parse_described(text)
                except (SyntaxError, ValueError, tokenize.TokenError):
                    scan.unreadable += 1
                    continue
                scan.ids.update((fields.get("id"), fields.get("thread"), *(fields.get("delivered") or ())))
                scan.ids.discard(None)
            if is_post or is_wake or room_mark in text:
                scan.named = True
            at = datetime.strptime(m[1], STAMP)
            if at >= start and (at <= end or is_wake or is_post):
                scan.later.append((at, text))
    return scan


# ── rendering ───────────────────────────────────────────────────────────────


ID_KEYS = ("thread", "post", "wake", "delivered", "own", "answered")  # ids, shown short; everything else as repr


def _short(value: Any) -> str:
    """A post or thread id cut to eight characters; a wake id to its number."""
    if not isinstance(value, str):
        return str(value)
    if value.startswith("w-"):  # the daemon seeds the number with the epoch millisecond: 13 digits, the last few tell
        number = value.rsplit("-", 1)[-1]
        return "#" + number if len(number) <= 5 else "#…" + number[-5:]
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
        body = texts[pid] if texts[pid].strip() else "<empty>"
    return head + "\n" + "\n".join(f"{' ' * 14}| {line}" for line in body.splitlines() or [""])


def _classifier(fields: dict) -> str:
    reasons = dict(fields.get("reasons") or {})
    added, removed = list(fields.get("add") or []), list(fields.get("remove") or [])

    def named(bots: list[str]) -> str:
        return ", ".join(f"{b} ({reasons.pop(b)})" if b in reasons else b for b in bots)

    out = f"classifier  on {_short(fields.get('post'))}  add {named(added) or 'nobody'}"
    if removed:
        out += f"  remove {named(removed)}"
    if reasons:  # the bots it left as they were: their reasons say how close it was
        out += f"  not {named(list(reasons))}"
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
