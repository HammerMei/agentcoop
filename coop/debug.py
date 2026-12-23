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


IN_TURN = ("rule", "typing", "platform_error", "platform_refused", "slow_post", "attachment_refused")  # bot and thread, no wake


@dataclass
class Window:
    events: list[LoggedEvent]
    warnings: list[str] = field(default_factory=list)
    turns: dict[str, tuple[datetime, dict]] = field(default_factory=dict)  # every turn_start of the room's wakes in the log, by wake id
    open_at_start: dict[str, str] = field(default_factory=dict)  # bot -> its turn running when the window opens

    @property
    def post_ids(self) -> list[str]:
        """The posts with a line in the window: the time form shows those."""
        return [e.fields["id"] for e in self.events if e.kind == "post"]

    @property
    def named_posts(self) -> list[str]:
        """Every post the window names — posted, delivered, sent or decided on — in
        first-appearance order: the grouped forms give each a block."""
        seen: dict[str, None] = {}
        wakes: set[str] = set()
        for wake in self.open_at_start.values():  # their lines are the window's first, with or without a wake on them
            for pid in self.turns[wake][1].get("delivered") or () if wake in self.turns else ():
                seen.setdefault(pid)
            wakes.add(wake)
        for e in self.events:
            wake = e.fields.get("wake")
            known = self.turns[wake][1].get("delivered") or () if wake in self.turns and wake not in wakes else ()
            wakes.add(wake)
            for pid in (e.fields.get("id") if e.kind == "post" else e.fields.get("post"), *known, *(e.fields.get("delivered") or ())):
                if isinstance(pid, str):
                    seen.setdefault(pid)
        return list(seen)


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
    event of a wake seen inside them or running when they open, the post its ``send``
    names included: a turn at the edge is read to its end, not left looking hung.
    Warnings when the log begins after ``start``, never names the room, or holds lines
    that cannot be read."""
    scan = _scan(log, handle, start, end)
    window = Window([], _warnings(scan, log, handle, start))
    if scan.first is None:
        return window
    wake_mark = f"w-{handle}-"
    window.turns, window.open_at_start = scan.turns, scan.open_at_start
    followed = set(scan.open_at_start.values())  # wakes running at the start, then those seen inside the window
    running = _Running(dict(scan.open_at_start))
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
            _after_end(window, event, (own_wake and wake in followed) or (kind in IN_TURN and fields.get("bot") in running.open_turn), pending, wanted)
            if own_wake and (wake in followed or kind == "turn_start"):  # a newer turn of the bot retires the followed one
                running.saw(event, follow=wake in followed)
            continue
        if own_wake:
            followed.add(wake)
            running.saw(event)
        window.events.append(event)
    if scan.unreadable:
        window.warnings.append(f"[WARNING] {scan.unreadable} trace line(s) could not be read (cut short?) and were skipped")
    return window


@dataclass
class _Running:
    """Each bot's followed wake until its end; a late ``done_stale`` names an ended
    wake and opens nothing."""
    open_turn: dict[str, str]
    ended: set[str] = field(default_factory=set)

    def saw(self, event: LoggedEvent, follow: bool = True) -> None:
        bot, wake = event.fields.get("bot"), event.fields["wake"]
        if event.kind == "done_stale" or wake in self.ended:
            return
        if event.kind == "turn_end":
            self.ended.add(wake)
            self.open_turn.pop(bot, None)
        elif follow:
            self.open_turn[bot] = wake
        else:  # a turn not followed replaces the bot's followed one (the daemon restarted under it)
            self.open_turn.pop(bot, None)


def _after_end(window: Window, event: LoggedEvent, followed: bool, pending: dict[str, LoggedEvent],
               wanted: set[str]) -> None:
    """Past the window: a followed wake's events are kept — its bot's wake-less lines
    (a rule, typing) while it runs included — and so is the post its ``send`` names,
    whichever line the platform's delivery put first; the rest dropped."""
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
                   "the window's start may be missing")
    if not scan.named:
        out.append(f"[WARNING] the log never names the room {handle!r}; the handle is as `coop list` shows it")
    return out


@dataclass
class _Scan:
    first: datetime | None = None  # the first stamped line's time, trace or not
    named: bool = False  # the log names the room somewhere
    ids: set[str] = field(default_factory=set)  # the room's post and thread ids
    turns: dict[str, tuple[datetime, dict]] = field(default_factory=dict)  # every turn_start of the room's wakes
    open_at_start: dict[str, str] = field(default_factory=dict)  # bot -> the wake it was in when the window opened

    def turn(self, kind: str, at: datetime, fields: dict, start: datetime) -> None:
        """A ``turn_start`` or ``turn_end`` of the room's: the turn, and whether it is
        still running when the window opens."""
        bot, wake = fields.get("bot"), fields["wake"]
        if kind == "turn_start":
            self.turns[wake] = (at, fields)
        if at >= start:
            return
        if kind == "turn_start":
            self.open_at_start[bot] = wake
        elif self.open_at_start.get(bot) == wake:
            self.open_at_start.pop(bot)
    later: list[tuple[datetime, str]] = field(default_factory=list)  # the lines from ``start`` on
    unreadable: int = 0


def _scan(log: Path, handle: str, start: datetime, end: datetime) -> _Scan:
    """One pass: the room's post and thread ids from every ``post`` line and every
    ``turn_start`` of its wakes (a thread the log never saw posted, backfilled after a
    restart, is known from the wakes on it), the turns themselves, and which were still
    running when the window opens; the lines from ``start`` on, parsed once the ids are
    known — past ``end`` only a wake's lines, a bot's wake-less lines and the room's
    posts can qualify, so only those are kept."""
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
            at = datetime.strptime(m[1], STAMP)
            if is_post or (is_wake and text.startswith(("turn_start ", "turn_end "))):
                try:
                    kind, fields = parse_described(text)
                except (SyntaxError, ValueError, tokenize.TokenError):
                    scan.unreadable += 1
                    continue
                scan.ids.update((fields.get("id"), fields.get("thread"), *(fields.get("delivered") or ())))
                scan.ids.discard(None)
                if kind != "post":
                    scan.turn(kind, at, fields, start)
            if is_post or is_wake or room_mark in text:
                scan.named = True
            if at >= start and (at <= end or is_wake or is_post or text.split(" ", 1)[0] in IN_TURN):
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


def _post(fields: dict, texts: dict[str, str | None], errors: dict[str, str], indent: int = 14, note: str = "") -> str:
    pid = fields["id"]
    head = f"post  {_short(pid)}  {fields.get('author')}"
    head += "" if fields.get("thread") == pid else f"  in {_short(fields.get('thread'))}"
    if fields.get("mentions"):
        head += f"  @{' @'.join(fields['mentions'])}"
    return _with_text(head + note, pid, texts, errors, indent)


def _with_text(head: str, pid: str, texts: dict[str, str | None], errors: dict[str, str], indent: int) -> str:
    """The post's text under its line, ``| `` on every line; nothing when it was not asked for."""
    if pid in errors:
        body = f"<not fetched: {errors[pid]}>"
    elif pid not in texts:
        return head
    elif texts[pid] is None:
        body = "<deleted>"
    else:
        body = texts[pid] if texts[pid].strip() else "<empty>"
    return head + "\n" + "\n".join(f"{' ' * indent}| {line}" for line in body.splitlines() or [""])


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
    if fields.get("model"):
        out += f"  model={fields['model']}"
    if fields.get("take_turns") is not None:
        out += f"  take_turns={float(fields['take_turns']):.2f}"
    if fields.get("count") is not None:
        out += f"  count={fields['count']}"
        if fields.get("count_p") is not None:
            out += f" ({float(fields['count_p']):.2f})"
    if fields.get("open_question_grading") is not None:
        out += f"  open_question_grading={float(fields['open_question_grading']):.2f}"
    return out


def _turn_start(fields: dict) -> str:
    delivered = ", ".join(_short(t) for t in fields.get("delivered") or [])
    return (f"turn {_short(fields.get('wake'))}  {fields.get('bot')}  {fields.get('source')}  "
            f"thread {_short(fields.get('thread'))}  delivered [{delivered}]")


def _in_wake(verb: str):
    def render(fields: dict) -> str:
        tail = "  ".join(_field(k, v) for k, v in fields.items() if k not in ("gateway", "bot", "wake"))
        which = _short(fields["wake"]) if isinstance(fields.get("wake"), str) else "(unsolicited)"
        return f"  {fields.get('bot')}  {verb} {which}" + (f"  {tail}" if tail else "")
    return render


def _end(fields: dict) -> str:
    """The outcome and the post count; the error when the turn failed."""
    out = f"{fields.get('outcome')}  posts={fields.get('posts')}"
    out += f"  error={fields['error']!r}" if "error" in fields else ""
    if "misrouted" in fields:
        out += f"  misrouted={fields['misrouted']!r}"
    if "misrouted_ignored" in fields:
        out += f"  misrouted_ignored={fields['misrouted_ignored']}"
    return out


def _turn_end(fields: dict) -> str:
    return f"  {fields.get('bot')}  end {_short(fields.get('wake'))}  {_end(fields)}"


def _classifier_call(fields: dict) -> str:
    return f"classifier asked  on {_short(fields.get('post'))}"


def _generic(kind: str, fields: dict) -> str:
    return f"{kind}  " + "  ".join(_field(k, v) for k, v in fields.items() if k != "gateway")


_RENDER = {"turn_start": _turn_start, "classifier_decision": _classifier, "classifier_call": _classifier_call,
           "turn_end": _turn_end, "lease_started": _in_wake("lease"), "read": _in_wake("read"), "send": _in_wake("send")}


def timeline(handle: str, start: datetime, end: datetime, window: Window,
             texts: dict[str, str | None], errors: dict[str, str]) -> str:
    """The human form: one line per event, the time to the millisecond, a post's text
    indented under it; the day is a heading, repeated when it changes."""
    lines = [f"{handle}  {start:%Y-%m-%d %H:%M:%S} .. {end:%Y-%m-%d %H:%M:%S}  ({len(window.events)} events, by time)"]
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


# ── the grouped forms: by turn, by post ─────────────────────────────────────


@dataclass
class _Links:
    """What ties the window's events together: the turn each event belongs to, what
    each turn is, the turn that sent each post, the turns each post was delivered in."""
    turn_of: dict[int, str] = field(default_factory=dict)  # event index -> wake id
    turns: dict[str, dict] = field(default_factory=dict)  # wake id -> its turn_start fields ({"bot": …} when the log has none)
    started: dict[str, datetime] = field(default_factory=dict)  # wake id -> when it started, or was first seen
    sent_by: dict[str, str] = field(default_factory=dict)  # post id -> the wake whose send posted it
    sent_at: dict[str, datetime] = field(default_factory=dict)  # post id -> when
    delivered: dict[tuple[str, str], list[str]] = field(default_factory=dict)  # (bot, post id) -> the wakes it was delivered in, in start order


def _link(events: list[LoggedEvent], window: Window) -> _Links:
    """A ``rule``, ``typing`` or platform line carries the bot but no wake: it joins the
    bot's open turn (the trace writes a turn's rules before its end) — the turn running
    when the window opens included. Lines before the first wake line of a turn the log
    never saw start are that turn's; lines before a ``turn_start`` — an unsolicited
    send's rules — are nobody's. A late ``done_stale`` names an ended turn and opens
    nothing."""
    links = _Links()
    for wake, (at, fields) in window.turns.items():
        links.turns[wake], links.started[wake] = dict(fields), at
    state = _Linking(dict(window.open_at_start))
    for i, e in enumerate(events):
        bot = e.fields.get("bot")
        if isinstance(e.fields.get("wake"), str):
            _wake_line(links, state, i, e)
        elif e.kind in IN_TURN and bot is not None:
            if bot in state.open_turn:
                links.turn_of[i] = state.open_turn[bot]
            else:
                state.orphans.setdefault(bot, []).append(i)
    for wake in sorted(links.turns, key=lambda w: links.started[w]):
        for pid in links.turns[wake].get("delivered") or []:
            links.delivered.setdefault((links.turns[wake].get("bot"), pid), []).append(wake)
    return links


@dataclass
class _Linking:
    open_turn: dict[str, str] = field(default_factory=dict)  # bot -> its running wake
    ended: set[str] = field(default_factory=set)
    orphans: dict[str, list[int]] = field(default_factory=dict)  # bot -> wake-less lines seen with no turn open


def _wake_line(links: _Links, state: _Linking, i: int, e: LoggedEvent) -> None:
    wake, bot = e.fields["wake"], e.fields.get("bot")
    links.turn_of[i] = wake
    turn = links.turns.setdefault(wake, {"bot": bot})
    links.started.setdefault(wake, e.time)
    if e.kind == "turn_start":
        turn.update(e.fields)
        state.orphans.pop(bot, None)
    elif e.kind == "read" and "delivered" not in turn:
        turn["delivered"] = e.fields.get("delivered") or []
    if e.kind == "send" and isinstance(e.fields.get("post"), str):
        links.sent_by[e.fields["post"]], links.sent_at[e.fields["post"]] = wake, e.time
    if e.kind == "done_stale" or wake in state.ended:
        return
    if state.open_turn.get(bot) != wake:  # the turn's first line in the window: the bot's lines before it are its
        for j in state.orphans.pop(bot, []):
            links.turn_of[j] = wake
    if e.kind == "turn_end":
        state.ended.add(wake)
        state.open_turn.pop(bot, None)
    else:
        state.open_turn[bot] = wake


def _turn_head(wake: str, fields: dict) -> str:
    delivered = ", ".join(_short(t) for t in fields.get("delivered") or [])
    if "source" not in fields:
        got = f"  delivered [{delivered}]" if "delivered" in fields else ""
        return f"turn {_short(wake)}  {fields.get('bot')}  (began before the window){got}"
    return (f"turn {_short(wake)}  {fields.get('bot')}  {fields.get('source')}  "
            f"thread {_short(fields.get('thread'))}  delivered [{delivered}]")


def _in_turn(kind: str, fields: dict, by_post: bool) -> str:
    """An event inside its turn's block: the bot and the wake are the block's."""
    rest = {k: v for k, v in fields.items() if k not in ("gateway", "bot", "wake")}
    if kind == "lease_started":
        kind = "lease"
    elif kind == "turn_end":
        return f"end  {_end(fields)}"
    elif kind == "rule":
        return f"rule  {rest.pop('mechanism')}  {rest.pop('outcome')}  thread {_short(rest.pop('thread'))}"
    elif kind == "send" and by_post and isinstance(rest.get("post"), str):
        post = rest.pop("post")
        return f"send  {'  '.join(_field(k, v) for k, v in rest.items())}  → post {_short(post)}"
    tail = "  ".join(_field(k, v) for k, v in rest.items())
    return f"{kind}  {tail}" if tail else kind


def _decision(fields: dict, links: _Links, shown: set[str]) -> str:
    """The classifier line, pointing at the turn each added bot got for the post: the
    first to start at or after the decision (a post decided on again, after a restart,
    woke a later turn, and an earlier one is never the decision's), among the turns in
    the output."""
    out = _classifier(fields)
    woke = []
    for bot in fields.get("add") or []:
        after = [w for w in links.delivered.get((bot, fields.get("post")), []) if w in shown and links.started[w] >= fields["_time"]]
        if after:
            woke.append(f"{bot} {_short(after[0])}")
    return out + (f"  → {', '.join(woke)}" if woke else "")


class _Blocks:
    """Lines in blocks: the stamp in the first column, the block's depth as indentation
    after it; a post's text under its line, aligned with it."""

    def __init__(self, start: datetime, end: datetime, window: Window, texts: dict[str, str | None], errors: dict[str, str], links: _Links):
        days = {start.date(), end.date(), *(e.time.date() for e in window.events)}
        self.fmt = "%H:%M:%S" if len(days) == 1 else "%m-%d %H:%M:%S"
        self.width = len(f"{start:{self.fmt}}.000  ")
        self.texts, self.errors, self.links = texts, errors, links
        self.shown = set(links.turn_of.values())
        self.posted = {e.fields["id"] for e in window.events if e.kind == "post"}
        self.lines: list[str] = []

    def line(self, depth: int, e: LoggedEvent | None, text: str) -> None:
        stamp = f"{e.time:{self.fmt}}.{e.time.microsecond // 1000:03d}  " if e is not None else " " * self.width
        self.lines.append(stamp + " " * (2 * depth) + text)

    def event(self, depth: int, e: LoggedEvent, in_turn: bool = False, by_post: bool = False, note: str = "") -> None:
        if e.kind == "post":
            text = _post(e.fields, self.texts, self.errors, 2 * depth + self.width, note)
        elif e.kind == "turn_start":
            text = _turn_head(e.fields["wake"], e.fields)
        elif e.kind == "classifier_decision":
            text = _decision({**e.fields, "_time": e.time}, self.links, self.shown)
        elif in_turn:
            text = _in_turn(e.kind, e.fields, by_post)
        elif e.kind in IN_TURN:  # nobody's: the bot stays on the line
            text = f"{e.fields.get('bot')}  {_in_turn(e.kind, e.fields, by_post)}"
        else:
            text = _RENDER[e.kind](e.fields).lstrip() if e.kind in _RENDER else _generic(e.kind, e.fields)
        self.line(depth, e, text)

    def post_head(self, depth: int, pid: str, note: str) -> None:
        """A post the window names but has no line for: before it, or an older daemon's."""
        self.line(depth, None, _with_text(f"post  {_short(pid)}  (no post line in the window){note}", pid, self.texts, self.errors, 2 * depth + self.width))

    def blank(self) -> None:
        if not self.lines or self.lines[-1] != "":
            self.lines.append("")


def _group_by_turn(events: list[LoggedEvent], links: _Links) -> tuple[dict[tuple, list[int]], list[int]]:
    """Each event's block: its turn; a post (and the classifier's work on it) the turn
    that sent it, else the post's own block; the rest ``other``."""
    groups: dict[tuple, list[int]] = {}
    other: list[int] = []
    for i, e in enumerate(events):
        pid = e.fields.get("id") if e.kind == "post" else e.fields.get("post")
        if i in links.turn_of:
            key: tuple = ("turn", links.turn_of[i])
        elif isinstance(pid, str):
            key = ("turn", links.sent_by[pid]) if pid in links.sent_by else ("post", pid)
        else:
            other.append(i)
            continue
        groups.setdefault(key, []).append(i)
    return groups, other


def by_turn(start: datetime, end: datetime, window: Window, texts: dict[str, str | None], errors: dict[str, str]) -> list[str]:
    """One block per turn, in the order the turns first appear; a turn's block holds its
    lines, the posts its sends made and the classifier's decisions on those. A post no
    turn sent heads a block of its own. Every event is shown once."""
    events, links = window.events, _link(window.events, window)
    groups, other = _group_by_turn(events, links)
    out = _Blocks(start, end, window, texts, errors, links)
    for key, members in sorted(groups.items(), key=lambda kv: kv[1][0]):
        out.blank()
        if key[0] == "turn":
            _turn_block(out, 0, key[1], events, members, links)
        else:
            _post_block(out, key[1], members, [], events, links, by_post=False)
    _others(out, events, other)
    return out.lines


def _others(out: _Blocks, events: list[LoggedEvent], other: list[int]) -> None:
    if other:
        out.blank()
        out.line(0, None, "other  (joins no turn and no post)")
        for i in other:
            out.event(1, events[i])


def _group_by_post(events: list[LoggedEvent], links: _Links):
    """``posts``: each post's line and the classifier's work on it; ``turns``: each
    turn's events, its posts aside; ``under``: the turns each post was delivered in;
    ``alone``: turns delivered nothing; ``other``: what joins neither."""
    posts: dict[str, list[int]] = {}
    turns: dict[str, list[int]] = {}
    other: list[int] = []
    for i, e in enumerate(events):
        pid = e.fields.get("id") if e.kind == "post" else e.fields.get("post")
        if e.kind == "post" or (i not in links.turn_of and isinstance(pid, str)):
            posts.setdefault(pid, []).append(i)
        elif i in links.turn_of:
            turns.setdefault(links.turn_of[i], []).append(i)
        else:
            other.append(i)
    for pid in links.sent_by:
        posts.setdefault(pid, [])
    under: dict[str, list[str]] = {}
    alone: list[str] = []
    for wake in turns:
        delivered = list(links.turns[wake].get("delivered") or [])
        for pid in delivered:
            under.setdefault(pid, []).append(wake)
            posts.setdefault(pid, [])
        if not delivered:
            alone.append(wake)
    return posts, turns, other, under, alone


def by_post(start: datetime, end: datetime, window: Window, texts: dict[str, str | None], errors: dict[str, str]) -> list[str]:
    """One block per post, in the order the posts first appear: the post, the turn that
    sent it, the classifier's decision on it, then every turn it was delivered in, each
    turn's lines under it. A turn delivered two posts is shown under both. A turn
    delivered nothing is a block of its own, in its place by time."""
    events, links = window.events, _link(window.events, window)
    posts, turns, other, under, alone = _group_by_post(events, links)
    out = _Blocks(start, end, window, texts, errors, links)

    def first_time(pid: str) -> datetime:
        members = posts[pid] + [j for w in under.get(pid, []) for j in turns.get(w, [])]
        times = [events[j].time for j in members] + ([links.sent_at[pid]] if pid in links.sent_at else [])
        return min(times) if times else start

    blocks = [(first_time(pid), 0, pid) for pid in posts] + [(events[turns[w][0]].time, 1, w) for w in alone]
    for _, kind, key in sorted(blocks, key=lambda b: b[:2]):
        out.blank()
        if kind == 0:
            _post_block(out, key, posts[key], [(w, turns.get(w, [])) for w in under.get(key, [])], events, links, by_post=True)
        else:
            _turn_block(out, 0, key, events, turns[key], links, by_post=True)
    _others(out, events, other)
    return out.lines


def _post_block(out: _Blocks, pid: str, members: list[int], under: list[tuple[str, list[int]]],
                events: list[LoggedEvent], links: _Links, by_post: bool) -> None:
    """The post's line at the head (wherever it fell among the lines naming it), tagged
    with the turn that sent it and what woke that turn; under it, by time, the rest of
    those lines and the turns it was delivered in."""
    note = f"  ← turn {_short(links.sent_by[pid])}{_source_of(links, links.sent_by[pid])}" if pid in links.sent_by and by_post else ""
    head = next((i for i in members if events[i].kind == "post"), None)
    if head is None:
        out.post_head(0, pid, note)
    else:
        out.event(0, events[head], by_post=by_post, note=note)
    rest: list[tuple[datetime, int, Any]] = [(events[i].time, 0, i) for i in members if i != head]
    rest += [(events[turn_members[0]].time, 1, (wake, turn_members)) for wake, turn_members in under if turn_members]
    for _, kind, item in sorted(rest, key=lambda r: r[:2]):
        if kind == 0:
            out.event(1, events[item], in_turn=item in links.turn_of, by_post=by_post)
        else:
            _turn_block(out, 1, item[0], events, item[1], links, by_post=True)


def _source_of(links: _Links, wake: str) -> str:
    """`` addressed``, `` picked`` or `` catch-up`` — what woke the turn; empty for a turn
    the log never saw start."""
    source = links.turns.get(wake, {}).get("source")
    return f" {source}" if source else ""


def _turn_block(out: _Blocks, depth: int, wake: str, events: list[LoggedEvent], members: list[int], links: _Links,
                by_post: bool = False) -> None:
    """The turn's header (its ``turn_start`` line, or one made from what is known of it),
    its lines under it; a turn the log never saw end says so."""
    head = next((i for i in members if events[i].kind == "turn_start"), None)
    if head is None:
        out.line(depth, None, _turn_head(wake, links.turns[wake]))
    else:
        out.event(depth, events[head])
    for i in members:
        if i != head:
            out.event(depth + 1, events[i], in_turn=i in links.turn_of, by_post=by_post)
            sent = events[i].fields.get("post") if events[i].kind == "send" else None
            if not by_post and isinstance(sent, str) and sent not in out.posted:  # its text was fetched: it has no line to go under
                out.post_head(depth + 1, sent, "")
    kinds = {events[i].kind for i in members}
    if "turn_end" not in kinds and kinds - {"done_stale"}:
        out.line(depth + 1, None, "(no end in the log)")


def grouped(handle: str, start: datetime, end: datetime, window: Window, texts: dict[str, str | None],
            errors: dict[str, str], by: str) -> str:
    """The window ``by`` turn or post: the same events, in blocks."""
    lines = by_turn(start, end, window, texts, errors) if by == "turn" else by_post(start, end, window, texts, errors)
    head = f"{handle}  {start:%Y-%m-%d %H:%M:%S} .. {end:%Y-%m-%d %H:%M:%S}  ({len(window.events)} events, by {by})"
    return "\n".join([head, *lines])  # ``lines`` opens with a blank: the first block stands off the header
