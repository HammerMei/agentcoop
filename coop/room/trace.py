"""The trace vocabulary. Every mechanism effect is one :class:`TraceEvent`; the
mechanism tests (spec section 8.3, ``tests/coop``) assert on these, never on core
internals, and the simulator's trace (``tools/roomsim/trace.py``) uses the same
kinds for the mechanisms both still have, which is what design §6.2's replay parity
compares.

Kinds and their fields:

- ``post``            — room, id, thread, author, post_kind, mentions (the platform's: the room log for a live post new
                       to it, backfilled history excluded; the fake platform for every post it creates)
- ``control_applied`` — gateway, thread, by, control, value, post; ``control_ignored`` — gateway, thread, by, reason
- ``classifier_call`` — gateway, room, post; ``classifier_decision`` — gateway, room, post, add, remove, fallback, reasons, and ``model`` (the id the backend says answered) where it reports one
- ``classifier_retry`` — gateway, room, post, attempt, error; ``classifier_expired`` — gateway, room, post, bot
  (``room`` is the handle: the daemon's ``gateway`` is one name for every room, and a decision that adds
  nobody starts no turn whose wake id would name the room)
- ``turn_start``      — gateway, bot, source (addressed | picked | subscribed | catch-up | unfinished), thread, exempt,
                       delivered, wake (the wake is issued)
- ``lease_started``   — gateway, bot, wake, expires_at (an agent's poll picked the wake up)
- ``typing``          — gateway, bot, thread (a wake's pick-up sends the indicator; its renewals are not traced)
- ``turn_held``       — gateway, bot, source, thread, gate
- ``turn_end``        — gateway, bot, wake, outcome (normal | backend_failure | invalid), posts,
                       attachments (handles the wake's read printed), fetched (of those, fetched before done)
- ``invalid``         — gateway, bot, wake, reason
- ``done_stale``      — gateway, bot, wake (a ``done`` for a wake with no live lease)
- ``read``            — gateway, bot, wake, delivered
- ``send``            — gateway, bot, wake (None = unsolicited), thread, post
- ``refused``         — gateway, bot, wake, thread, reason (the gateway refused a send, enforce mode)
- ``cursor_saved``    — gateway, bot, position
- ``unfinished_added`` / ``unfinished_removed`` — gateway, bot, thread
- ``subscription_changed`` — gateway, bot, thread, wake (None = an unsolicited send), via (send | done), from, to
  (the bot set its own thread subscription; a mode that is already the thread's leaves no event)
- ``subscription_expired`` — gateway, bot, thread, was (the thread's settings passed the control TTL)
- ``sweep``           — gateway, bot, reason, candidates
- ``notice``          — gateway, bot, post, cause
- ``backoff``         — gateway, bot, until; ``degraded`` — gateway, bot, streak
- ``rule``            — gateway, bot, thread, mechanism, outcome (held | rejected | violated | complied | held_complied | held_violated)
- ``platform_refused`` — gateway, bot, thread (the platform refused an outbound post)
- ``platform_error``  — gateway, bot, thread, error (the platform did not answer a post, or a failure of another kind ended it; the message)
- ``slow_post``       — gateway, bot, thread, seconds (a platform post held the room past ``SLOW_POST_SECONDS``)
- ``attachment_refused`` — gateway, bot, thread, name (the platform or the gateway's limits refused a file a send carried; nothing posted)
- ``paused`` / ``resumed`` — gateway, bot
- ``hosted_added`` / ``hosted_removed`` — gateway, bot (a bot joins or leaves the room's hosted set)
- ``reset_requested`` — gateway, bot (the operator's ``reset``: the next wake starts the agent's session afresh)
- ``queue_full``      — gateway, dropped (the room's queue was full and the daemon dropped posts the connector delivered; at most one a minute per room)
"""

from __future__ import annotations

import ast
import io
import tokenize
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TraceEvent:
    time: float
    n: int  # position in the trace
    kind: str
    fields: dict[str, Any] = field(default_factory=dict)

    def __getattr__(self, name: str) -> Any:
        try:
            return self.fields[name]
        except KeyError:
            raise AttributeError(name) from None

    def matches(self, **wanted: Any) -> bool:
        return all(self.fields.get(k) == v for k, v in wanted.items())

    def describe(self) -> str:
        """The kind and the fields, without the time: a log line's text."""
        inner = " ".join(f"{k}={v!r}" for k, v in self.fields.items())
        return f"{self.kind} {inner}"

    def __str__(self) -> str:
        return f"[{self.time:8.1f}] {self.describe()}"


def parse_described(text: str) -> tuple[str, dict[str, Any]]:
    """The inverse of :meth:`TraceEvent.describe`: the kind and the fields of a log
    line's text. Every value is the ``repr`` of a str, number, bool, ``None``, or a
    list, tuple or dict of those, so the text tokenizes as Python and a field begins
    at each ``name=`` outside brackets; a ``=`` inside a string or a dict is not one."""
    kind, _, tail = text.partition(" ")
    tokens = list(tokenize.generate_tokens(io.StringIO(tail).readline))
    starts: list[int] = []
    depth = 0
    for i, tok in enumerate(tokens):
        if tok.type == tokenize.OP and tok.string in ("(", "[", "{"):
            depth += 1
        elif tok.type == tokenize.OP and tok.string in (")", "]", "}"):
            depth -= 1
        elif (depth == 0 and tok.type == tokenize.NAME and i + 1 < len(tokens)
              and tokens[i + 1].type == tokenize.OP and tokens[i + 1].string == "="):
            starts.append(i)
    fields: dict[str, Any] = {}
    for n, i in enumerate(starts):
        end = tokens[starts[n + 1]].start[1] if n + 1 < len(starts) else len(tail)
        fields[tokens[i].string] = ast.literal_eval(tail[tokens[i + 2].start[1]:end].strip())
    return kind, fields


class Trace:
    """An append-only list of events with the queries the tests use. ``sink`` sees
    every event as it is added; ``keep=False`` stores none, for the daemon, which
    logs them and runs for months."""

    def __init__(self, sink: Callable[[TraceEvent], None] | None = None, keep: bool = True) -> None:
        self.events: list[TraceEvent] = []
        self._next = 0
        self._sink = sink
        self._keep = keep

    def add(self, time: float, kind: str, **fields: Any) -> TraceEvent:
        event = TraceEvent(time, self._next, kind, fields)
        self._next += 1
        if self._keep:
            self.events.append(event)
        if self._sink is not None:
            self._sink(event)
        return event

    def of(self, kind: str, **wanted: Any) -> list[TraceEvent]:
        return [e for e in self.events if e.kind == kind and e.matches(**wanted)]

    def count(self, kind: str, **wanted: Any) -> int:
        return len(self.of(kind, **wanted))

    def last(self, kind: str, **wanted: Any) -> TraceEvent | None:
        found = self.of(kind, **wanted)
        return found[-1] if found else None

    def render(self) -> str:
        return "\n".join(str(e) for e in self.events)
