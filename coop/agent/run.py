# SPDX-License-Identifier: Apache-2.0
"""``coop agent run``: the utility for CLI agents (design §3.4). One process per
agent on the agent's host, a doorbell client that, on each wake, runs one command,
waits for it to exit, and sends ``done --failed`` if the agent did not.

``coop agent once``: one command for a scheduled task in a room, outside any wake —
what the agent's own scheduler (cron, launchd) calls. A fresh session each time; the
room's newest posts go in the prompt as context; the command sends with
``coop send --unsolicited`` and there is no ``done``.

``coop agent bio``: the same for the agent's bio (its wake preference, under the name
the command keeps) — one command in a fresh session
that writes the text as the rules say and pushes it with ``coop bio``; the bio version
is read before and after, and a command that left it unchanged is a failure said aloud.
``coop agent run`` runs that command itself at every start, beside the polls (what
changed between two starts is in the bio without waiting for it to go stale), and
then whenever the gateway reports the bio missing or stale, asked once per
``BIO_CHECK_SECONDS`` between polls and never under a lease — so an agent it runs
schedules no push of its own.

State lives under one directory: ``sessions.json`` (the session or thread id per
room), ``rules.md`` (the room rules at the version the last wake carried) and
``rules.bio.md`` (the rules the bio command last ran with: its own file, so it never
overwrites the wake's).
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, TypeVar

import httpx

from ..errors import DoorbellError
from ..room.model import Post, Wake
from ..room_pattern import RoomPattern
from .adapters import Adapter, Turn
from .client import HttpDoorbell

T = TypeVar("T")

TERMINATE_GRACE_SECONDS = 5.0  # between SIGTERM and SIGKILL to the command's process group
LEASE_MARGIN_SECONDS = 1.0  # the command is stopped this long before the lease ends, so the done lands under it
RETRY_SECONDS = (2.0, 4.0, 8.0, 16.0, 32.0, 60.0)  # the gateway unreachable: wait, poll again
BIO_CHECK_SECONDS = 3600.0  # how often the runner asks the gateway whether the bio is missing or stale
STOPPED = "utility stopped"
OUTPUT_POLL_SECONDS = 0.5  # how often a read in flight is checked against the command's exit and the timeout
CONTEXT_LINE_BYTES = 2000  # a scheduled task's prompt is one argv element: one post line at most this long,
CONTEXT_BYTES = 60_000  # and the context at most this, in UTF-8 bytes (Linux caps one argument at 128 KiB)


@dataclass
class Runner:
    doorbell: HttpDoorbell
    adapter: Adapter
    state_dir: Path
    workdir: Path
    # What the child needs: the connection as ``COOP_*`` and a directory with ``coop``
    # on ``PATH``, so the bare ``coop read --wake …`` the wake text names works.
    env: dict[str, str] = field(default_factory=dict)
    # ``[rooms."<pattern>"] model`` from the connection file, in file order: the first
    # pattern matching the wake's room names the model; none, the CLI's own default
    models: RoomModels = ()
    rules_version: int = -1
    sessions: dict[str, str] = field(default_factory=dict)
    stopping: bool = False
    _stopped: asyncio.Event = field(default_factory=asyncio.Event, repr=False)
    _poll: asyncio.Task | None = field(default=None, repr=False)
    _process: asyncio.subprocess.Process | None = field(default=None, repr=False)
    _ended_by_stop: bool = field(default=False, repr=False)
    bio_check_seconds: float = BIO_CHECK_SECONDS
    bio_at_start: bool = True  # the bio command at start, beside the polls; off in a test of the polls alone
    _bio: Bio | None = field(default=None, repr=False)  # the bio command, while it runs
    _start: asyncio.Task | None = field(default=None, repr=False)  # the bio command at start, while it runs
    _start_done: bool = field(default=False, repr=False)  # the start push reached the gateway (ran, or was left to the check)
    _check: asyncio.Task | None = field(default=None, repr=False)  # the bio check in flight; cancelled by stop(), as a poll is
    _bio_checked_at: float | None = field(default=None, repr=False)  # monotonic; the gateway's last answer to the check

    def __post_init__(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        path = self.state_dir / "sessions.json"
        if path.exists():
            self.sessions = {str(k): str(v) for k, v in json.loads(path.read_text()).items()}
        if (self.state_dir / "rules.md").exists() and (self.state_dir / "rules.version").exists():
            self.rules_version = int((self.state_dir / "rules.version").read_text().strip() or -1)

    @property
    def rules(self) -> Path:
        return self.state_dir / "rules.md"

    # ── the loop ────────────────────────────────────────────────────────────

    async def serve(self, wait: float = 30.0) -> int:
        """Long-poll until stopped; one wake at a time. Returns the exit code: 0 when
        stopped, 1 when the token is refused. The bio command runs at start, beside the
        polls — a wake the first poll brings is served meanwhile — and the gateway is
        asked once per ``bio_check_seconds`` between polls whether the bio is missing or
        stale, pushing when it is (design §3.4); a failure there is a warning, the next
        check tries again."""
        if self.bio_at_start:
            self._start = asyncio.ensure_future(self._push_at_start())
        try:
            return await self._serve(wait)
        finally:
            self.stopping = True  # whatever ended the loop (a stop, a refused token): the runner is ending
            if self._start is not None and not self._start.done():
                if self._check is not None:  # the start push's check still in flight: not waited out
                    self._check.cancel()
                if self._bio is not None:
                    self._bio.stop()
                await self._start

    async def _serve(self, wait: float) -> int:
        retry = 0
        while not self.stopping:
            self._poll = asyncio.ensure_future(self.doorbell.poll(wait))
            try:
                wake = await self._poll
            except asyncio.CancelledError:
                if not self.stopping:
                    raise
                break
            except DoorbellError as exc:
                if exc.status == 401:
                    print(f"[ERROR] the gateway refuses the token: {exc.message}", file=sys.stderr)
                    return 1
                retry = await self._wait_out(exc, retry)
                continue
            except (httpx.HTTPError, OSError) as exc:  # the gateway unreachable, a reset, a timeout
                retry = await self._wait_out(exc, retry)
                continue
            finally:
                self._poll = None
            retry = 0
            if wake is not None and not self.stopping:
                await self.take(wake)  # its lease started at the poll: served before anything else
            if not self.stopping:
                await self._between_polls()
        return 0

    async def _between_polls(self) -> None:
        """After an answered poll and the wake it brought: the start push again when the
        gateway did not answer it (it answers polls now), else the check when due."""
        if self.bio_at_start and not self._start_done and self._start.done():  # type: ignore[union-attr]
            self._start = asyncio.ensure_future(self._push_at_start())
        elif self._bio_due():  # the last check unanswered, or the interval passed
            await self._bio_check()

    def _bio_due(self) -> bool:
        if self._start is not None and not self._start.done():
            return False  # the command at start is the push; a check now would run a second one beside it
        return self._bio_checked_at is None or time.monotonic() - self._bio_checked_at >= self.bio_check_seconds

    async def _push_at_start(self) -> None:
        """The bio command at every start, fresh bio or not: what changed between two
        starts is in the bio without waiting for it to go stale. Beside the polls, so a
        wake the first poll brings is served meanwhile (the one time the command runs
        under a lease). It begins with the check: a gateway that does not answer it gets
        the start push again after the next answered poll, so an agent up before its
        gateway pushes once the gateway answers; one answering with an error, or refusing
        the token, is left to the hourly check and to the poll. A push that landed is the
        check for this interval; a command that failed is a warning, and the
        missing-or-stale check follows the next answered poll."""
        checked = await self._me()
        if checked is None:
            self._start_done = self._bio_checked_at is not None or self.stopping  # answered with an error: not again
            return
        self._start_done = True
        if self.stopping:
            return
        version, stale = checked
        state = "missing" if version == 0 else "stale" if stale else f"at v{version}"
        print(f"coop agent run: the bio is {state}; running the bio command at start, beside the polls", file=sys.stderr)
        self._bio = Bio(self.doorbell, self.adapter, self.state_dir, self.workdir, self.env)
        try:
            code = await self._bio.run()
        except Exception as exc:  # a gateway answering 200 with the wrong body: said, not left in the task
            print(f"[ERROR] the bio command at start: {exc!r}", file=sys.stderr)
            code = 1
        finally:
            self._bio = None
        if code == 0:
            self._bio_checked_at = time.monotonic()
            return
        self._bio_checked_at = None  # the check follows the next answered poll
        if not self.stopping:
            print("[WARNING] the bio command failed at start; the missing-or-stale check follows the next answered poll",
                  file=sys.stderr)

    async def _bio_check(self) -> None:
        """The gateway asked whether the bio is missing or stale; when it is, the bio
        command runs before the next poll, so a wake issued meanwhile waits for it."""
        checked = await self._me()
        if checked is None or self.stopping:
            return
        version, stale = checked
        if not stale:
            return
        print(f"coop agent run: the bio is {'missing' if version == 0 else 'stale'}; running the bio command "
              "before the next poll", file=sys.stderr)
        self._bio = Bio(self.doorbell, self.adapter, self.state_dir, self.workdir, self.env)
        try:
            code = await self._bio.run()
        finally:
            self._bio = None
        if code != 0 and not self.stopping:
            checked = await self._me()  # the error line said whether the version moved; this line says what that leaves
            if checked is None:
                return
            version, stale = checked
            if stale:
                print(f"[WARNING] the bio is still {'missing' if version == 0 else 'stale'}; "
                      f"{'the classifier sees this bot as `no profile`' if version == 0 else 'the classifier has the old one'} "
                      f"until a push lands; checked again after {self.bio_check_seconds:.0f} s", file=sys.stderr)

    async def _me(self) -> tuple[int, bool] | None:
        """The bio's version and staleness from the gateway, or None: a stop, a gateway not
        answering (said; asked again once a poll is answered, not on every poll: the polls
        fail too), or a gateway answering with an error (said; asked again at the next
        check, since the polls go on). A refused token is left to the poll, which says it
        and exits."""
        if self.stopping:
            return None
        self._check = asyncio.ensure_future(self.doorbell.me())  # cancelled by stop(), as a poll is
        try:
            _, version, stale = await self._check
        except asyncio.CancelledError:
            if not self.stopping:
                raise
            return None
        except (DoorbellError, httpx.HTTPError, OSError) as exc:
            if isinstance(exc, DoorbellError):  # the gateway answered
                self._bio_checked_at = time.monotonic()
                if exc.status != 401:
                    print(f"[WARNING] the bio could not be checked ({exc}); checked again after "
                          f"{self.bio_check_seconds:.0f} s", file=sys.stderr)
            else:
                print(f"[WARNING] the bio could not be checked ({exc}); checked again once the gateway answers a "
                      "poll", file=sys.stderr)
            return None
        finally:
            self._check = None
        self._bio_checked_at = time.monotonic()
        return version, stale

    async def _wait_out(self, exc: Exception, retry: int) -> int:
        seconds = RETRY_SECONDS[min(retry, len(RETRY_SECONDS) - 1)]
        print(f"[WARNING] the gateway did not answer the poll ({exc}); polling again in {seconds:.0f} s", file=sys.stderr)
        try:
            await asyncio.wait_for(self._stopped.wait(), seconds)  # a stop ends the wait at once
        except TimeoutError:
            pass
        return retry + 1

    def stop(self) -> None:
        """SIGTERM/SIGINT: the poll in flight is cancelled, the command's group ended, and
        its wake fails with ``utility stopped``."""
        self.stopping = True
        self._stopped.set()
        if self._bio is not None:
            self._bio.stop()
        if self._check is not None:
            self._check.cancel()
        if self._poll is not None:
            self._poll.cancel()
        if self._process is not None:
            self._ended_by_stop = True
            asyncio.ensure_future(_end_group(self._process))

    async def take(self, wake: Wake) -> None:
        """One wake: the rules current, the session chosen, the command run to its
        exit or the lease's end, then ``done --failed`` unless the agent closed it."""
        self._forget_on_reset(wake)  # before anything that can fail: a reset is applied once, at this wake
        try:
            await self._refresh_rules(wake)
        except (DoorbellError, httpx.HTTPError, OSError) as exc:
            if isinstance(exc, DoorbellError) and exc.status == 401:
                raise
            await self._done(wake, f"rules could not be fetched: {exc}")
            return
        if self.stopping:  # a stop arrived during the fetch: no command is started for it
            await self._done(wake, STOPPED)
            return
        session, first = self._session_for(wake)
        turn = Turn(wake_text(wake), self.rules, session, first, model_for(self.models, wake.room))
        try:
            command = self.adapter.command(turn)
        except OSError as exc:
            self._forget_unused(wake, first)
            await self._done(wake, f"command could not be built: {exc}")
            return
        reason, stdout = await self._run(wake, command)
        self._after(wake, session, first, reason, stdout)
        await self._done(wake, reason)

    # ── the parts ───────────────────────────────────────────────────────────

    async def _refresh_rules(self, wake: Wake) -> None:
        if wake.rules_version == self.rules_version and self.rules.exists():
            return  # any other version, newer or (a restored gateway) older, is fetched
        version, text = await self.doorbell.rules()
        _atomic_write(self.rules, text)
        _atomic_write(self.state_dir / "rules.version", f"{version}\n")
        self.rules_version = version

    def _session_for(self, wake: Wake) -> tuple[str | None, bool]:
        """The room's session, or a new one: on a ``reset`` wake, or when none is held.
        A CLI that names its own session gets ``None`` on the first turn."""
        held = self.sessions.get(_key(wake))
        if held is not None:
            return held, False
        if self.adapter.new_session is None:
            return None, True
        chosen = self.adapter.new_session()
        self.sessions[_key(wake)] = chosen  # kept now: a first turn the lease ends still has its session
        self._save_sessions()
        return chosen, True

    async def _run(self, wake: Wake, command: list[str]) -> tuple[str, str]:
        """Run the command in its own process group until it exits or the lease ends.
        Returns the failure reason (the agent may have closed the wake itself; the
        gateway's answer to ``done`` says) and the command's stdout."""
        try:
            process = await asyncio.create_subprocess_exec(
                *command, cwd=self.workdir, env={**os.environ, **self.env}, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True)
        except OSError as exc:
            return f"command failed to start: {exc}", ""
        self._process, self._ended_by_stop = process, False
        timeout = None if wake.lease_expires_at is None else max(0.0, wake.lease_expires_at - LEASE_MARGIN_SECONDS - _now())
        output, timed_out = await _output(process, timeout)
        reason = "lease expired" if timed_out else None
        self._process = None
        if output is None:  # a survivor holds the pipes: the group was killed, the output is unreadable
            print(f"[WARNING] wake {wake.wake_id}: the command's output could not be read after the kill", file=sys.stderr)
            return STOPPED if self._ended_by_stop else reason or "lease expired", ""
        out, err = output
        stdout = out.decode(errors="replace")
        if err.strip():
            print(f"[{self.adapter.kind}] stderr for {wake.wake_id}:\n{err.decode(errors='replace').rstrip()}", file=sys.stderr)
        if self._ended_by_stop:
            return STOPPED, stdout
        if reason is not None:
            return reason, stdout
        return f"no done from agent (exit {process.returncode})", stdout

    def _after(self, wake: Wake, session: str | None, first: bool, reason: str, stdout: str) -> None:
        """Keep the session the output names; drop one that did not resume."""
        named = self.adapter.session_in(stdout)
        if named is not None and named != session:
            self.sessions[_key(wake)] = named  # the CLI named it (Codex), or renamed ours
            self._save_sessions()
            return
        if first and reason.startswith("command"):
            self._forget_unused(wake, first)
            return
        failed_resume = (not first and named is None and reason.startswith("no done from agent (exit")
                         and not reason.endswith("(exit 0)") and not self.adapter.resume_creates)
        if failed_resume:
            print(f"[WARNING] {self.adapter.kind} session {session} for {wake.room} did not resume; dropped — the next "
                  f"wake starts a new session, or run coop reset <agent> {wake.room} to reset the room too",
                  file=sys.stderr)
            self.sessions.pop(_key(wake), None)
            self._save_sessions()

    def _forget_on_reset(self, wake: Wake) -> None:
        """A ``reset`` wake drops the room's session now, whatever its turn then does:
        the gateway clears the reset when the wake is polled, so a turn that fails must
        not resume what the operator discarded."""
        if wake.reset and self.sessions.pop(_key(wake), None) is not None:
            self._save_sessions()

    def _forget_unused(self, wake: Wake, first: bool) -> None:
        """A session chosen for a first turn that never ran: not kept, so the next wake
        is a first turn again rather than a resume of nothing."""
        if first and self.sessions.pop(_key(wake), None) is not None:
            self._save_sessions()

    async def _done(self, wake: Wake, reason: str) -> None:
        """``done --failed`` unless the agent closed the wake: the gateway's answer is
        the one place that knows (a closed wake answers false)."""
        try:
            closed = await self.doorbell.done(wake.wake_id, failed=reason)
        except DoorbellError as exc:
            if exc.status == 401:
                raise
            print(f"[WARNING] done for {wake.wake_id} was refused ({exc}); the gateway's lease expiry fails the turn",
                  file=sys.stderr)
            return
        except (httpx.HTTPError, OSError) as exc:
            print(f"[WARNING] done for {wake.wake_id} got no answer ({exc}); the next wake's read shows what happened",
                  file=sys.stderr)
            return
        # a stale done after an exit is the normal end of a turn the agent closed; a lease
        # the utility ended, or a command that never ran, is said whatever the gateway answers
        if closed or not reason.startswith("no done from agent"):
            print(f"[WARNING] wake {wake.wake_id}: {reason}", file=sys.stderr)

    def _save_sessions(self) -> None:
        _atomic_write(self.state_dir / "sessions.json", json.dumps(self.sessions, indent=1, sort_keys=True) + "\n")


@dataclass
class Once:
    """``coop agent once``: one command for a task in a room, outside any wake."""

    doorbell: HttpDoorbell
    adapter: Adapter
    state_dir: Path
    workdir: Path
    env: dict[str, str] = field(default_factory=dict)
    models: RoomModels = ()  # as on :class:`Runner`; the bio command, in no room, never uses them
    _process: asyncio.subprocess.Process | None = field(default=None, repr=False)
    _fetch: asyncio.Task | None = field(default=None, repr=False)
    _stopped: bool = field(default=False, repr=False)

    async def run(self, room: str, task: str, history: int = 10, timeout: float = 600.0) -> int:
        """The rules fetched, the room's newest ``history`` posts read, the command run
        to its exit or ``timeout``. Exit 0 when the command exited 0; one ``[ERROR]``
        line and 1 otherwise. No retry here: that is the scheduler's (design §5.3)."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        rules = self.state_dir / "rules.md"
        try:
            posts = await self._fetched(self._context(room, history, rules))
            session = None if self.adapter.new_session is None else self.adapter.new_session()
            process = await self._started(Turn(task_text(room, task, posts), rules, session, True, model_for(self.models, room)))
            output, timed_out = await _output(process, timeout)
            self._process = None
            return self._verdict(process, output, timed_out, timeout)
        except _Failed as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1

    async def _fetched(self, context: Awaitable[T]) -> T:
        """The context, or ``_Failed``: the gateway's refusal, or a stop during the fetch
        (nothing is started for it)."""
        self._fetch = asyncio.ensure_future(context)
        try:
            posts = await self._fetch
        except asyncio.CancelledError:
            if not self._stopped:
                raise
            raise _Failed("stopped") from None
        except (DoorbellError, httpx.HTTPError, OSError) as exc:
            raise _Failed(str(exc)) from exc
        finally:
            self._fetch = None
        if self._stopped:
            raise _Failed("stopped")
        return posts

    async def _started(self, turn: Turn) -> asyncio.subprocess.Process:
        try:
            command = self.adapter.command(turn)
            process = await asyncio.create_subprocess_exec(
                *command, cwd=self.workdir, env={**os.environ, **self.env}, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True)
        except OSError as exc:
            raise _Failed(f"the command could not start: {exc}") from exc
        self._process = process
        if self._stopped:  # a signal between the fetch's check and the process being known
            await _end_group(process)
        return process

    def _verdict(self, process: asyncio.subprocess.Process, output: tuple[bytes, bytes] | None, timed_out: bool,
                 timeout: float) -> int:
        if output is None:
            raise _Failed("the command's output could not be read after the kill")
        out, err = output
        sys.stdout.write(out.decode(errors="replace"))
        if err.strip():
            print(f"[{self.adapter.kind}] stderr:\n{err.decode(errors='replace').rstrip()}", file=sys.stderr)
        if self._stopped:
            raise _Failed("stopped")
        if timed_out:
            raise _Failed(f"the command was ended after {timeout:.0f} s")
        if process.returncode != 0:
            raise _Failed(f"the command exited {process.returncode}")
        return 0

    async def _context(self, room: str, history: int, rules: Path) -> list[Post]:
        version, text = await self.doorbell.rules()
        _atomic_write(rules, text)
        _atomic_write(self.state_dir / "rules.version", f"{version}\n")
        return await self.doorbell.read_room(room, last=history) if history > 0 else []

    def stop(self) -> None:
        """SIGTERM/SIGINT: the fetch in flight is cancelled, the command's group ended."""
        self._stopped = True
        if self._fetch is not None:
            self._fetch.cancel()
        if self._process is not None:
            asyncio.ensure_future(_end_group(self._process))


RoomModels = tuple[tuple["RoomPattern", str], ...]


def model_for(models: RoomModels, room: str) -> str | None:
    """The model the first matching ``[rooms."<pattern>"]`` rule names for ``room`` (a
    handle, as ``coop rooms`` shows it), or ``None`` for the CLI's own default. First
    match wins, as the gateway's room rules do."""
    for pattern, model in models:
        if pattern.matches(room):
            return model
    return None


def task_text(room: str, task: str, posts: list[Post]) -> str:
    """The prompt a scheduled task becomes: the room, the newest posts as context, the
    task, and how to answer — an unsolicited send; there is no wake and no ``done``."""
    from .cli import post_line  # the same line a read prints

    # the newest posts are the context that matters: the budget is spent from the newest
    # back, and the oldest are the ones left out
    lines: list[str] = []
    budget = CONTEXT_BYTES
    for post in reversed(posts):
        line = _cut(post_line(post), CONTEXT_LINE_BYTES)
        budget -= len(line.encode()) + 1
        if budget < 0:
            lines.append(f"(the {len(posts) - len(lines)} older posts left out: the context is bounded)")
            break
        lines.append(line)
    context = "\n".join(reversed(lines)) or "(none read)"
    return (f"Scheduled task in room {room}: not a wake, so there is no wake id and no `coop done`. "
            f"The room's newest posts, for context (run `coop read --room {room} --last 50` for more):\n"
            f"{context}\n\nTask: {task}\n\n"
            f"If there is something to say, post it with `coop send --unsolicited --room {room} …` "
            f"(`--thread <id>` instead of `--room` to answer in a thread). Otherwise say nothing.")




class Bio(Once):
    """``coop agent bio``: one command that writes the agent's bio and pushes it — what
    ``coop agent run`` runs at every start and when the gateway reports the bio missing
    or stale, and what a scheduler or an operator runs by hand (design §3.4). The bio version is read
    before and after: a command that exited 0 without moving it pushed nothing, and
    says so; every other failure line says whether the version moved, so the runner's
    log and a scheduler's retry are informed."""

    async def run(self, timeout: float = 600.0) -> int:  # type: ignore[override]
        self.state_dir.mkdir(parents=True, exist_ok=True)
        rules = self.state_dir / "rules.bio.md"
        before: int | None = None
        try:
            rooms, before = await self._fetched(self._bio_context(rules))
            session = None if self.adapter.new_session is None else self.adapter.new_session()
            process = await self._started(Turn(bio_text(rooms), rules, session, True))
            output, timed_out = await _output(process, timeout)
            self._process = None
            self._verdict(process, output, timed_out, timeout)
            _, after, _ = await self._fetched(self.doorbell.me())
            if after == before:
                before = None  # this line says where the version is; no note after it
                raise _Failed(f"the command exited 0 but pushed no bio: the version is still {after}")
            print(f"bio v{after}")
            return 0
        except _Failed as exc:
            print(f"[ERROR] {exc}{await self._version_note(before)}", file=sys.stderr)
            return 1

    async def _version_note(self, before: int | None) -> str:
        """For a failure after the command started: whether the bio moved anyway, so the
        scheduler's log does not contradict ``coop status``. Best effort, nothing on a stop."""
        if before is None or self._stopped:
            return ""
        try:
            _, after, _ = await self.doorbell.me()
        except (DoorbellError, httpx.HTTPError, OSError):
            return "; whether the bio moved could not be read"
        return f"; the bio moved to v{after} anyway" if after != before else f"; the version is still {before}"

    async def _bio_context(self, rules: Path) -> tuple[list[str], int]:
        """The rules go to the bio command's own file (``rules.bio.md``), never to the
        runner's ``rules.md``/``rules.version`` cache: under ``coop agent run`` the command
        at start fetches beside a wake, and a slower answer would otherwise overwrite the
        wake's rules while the cache said they were current."""
        _, text = await self.doorbell.rules()
        _atomic_write(rules, text)
        rooms, bio_version, _ = await self.doorbell.me()
        return rooms, bio_version


def bio_text(rooms: list[str]) -> str:
    """The prompt ``coop agent bio`` runs: write the wake preference as the rules say, push
    it. The command, the endpoint and the stored field keep the name ``bio``."""
    listed = "\n".join(f"- {handle}" for handle in rooms) or "(none yet)"
    return ("Write your wake preference and push it to the gateway. This is not a wake: there is no wake id, "
            "no `coop read` and no `coop done`, and nothing is posted to any room. "
            "The `Your wake preference` section of the room rules says what it is for and what goes in it. "
            f"The rooms you are in, by the handle to name them by:\n{listed}\n\n"
            "Write it to a file, then run `coop bio --file <path>` (the command keeps the name `bio`); "
            "it prints `bio v<N>` when the push landed.")


class _Failed(Exception):
    """``once``'s one error line."""


def _cut(text: str, limit: int) -> str:
    """``text`` within ``limit`` UTF-8 bytes (the argument limit is in bytes: 2000 CJK
    characters are 6000), cut on a character boundary."""
    encoded = text.encode()
    if len(encoded) <= limit:
        return text
    return encoded[:limit].decode(errors="ignore") + " …"


async def _output(process: asyncio.subprocess.Process, timeout: float | None) -> tuple[tuple[bytes, bytes] | None, bool]:
    """The command's output, read to its exit or ``timeout``: ``(output, timed_out)``.
    The group is ended when the timeout passes, and when the command has exited but a
    tool it left holds the pipes (the read would otherwise wait on the tool, not the
    command; ``process.wait()`` would too, it waits for the pipes as well, so the exit is
    seen on ``returncode``); the read then gets ``TERMINATE_GRACE_SECONDS`` more, and
    ``output`` is None when a survivor still holds the pipes after the kill."""
    # never cancel ``communicate()``: a cancelled read drops what the command printed
    reading = asyncio.ensure_future(process.communicate())
    loop = asyncio.get_running_loop()
    deadline = None if timeout is None else loop.time() + timeout
    timed_out = False
    while True:
        remaining = None if deadline is None else max(0.0, deadline - loop.time())
        done, _ = await asyncio.wait({reading}, timeout=OUTPUT_POLL_SECONDS if remaining is None else min(OUTPUT_POLL_SECONDS, remaining))
        if done:
            return reading.result(), False
        if process.returncode is not None:  # exited; a tool it left holds the pipes
            break
        if remaining is not None and remaining <= 0:
            timed_out = True
            break
    await _end_group(process)
    done, _ = await asyncio.wait({reading}, timeout=TERMINATE_GRACE_SECONDS)
    if not done:
        reading.cancel()
        return None, timed_out
    return reading.result(), timed_out


def _key(wake: Wake) -> str:
    """What a room's session is kept under: the room's stable id (``<server>:<platform
    room id>``), never its handle, which follows the room's name (design §3.4)."""
    return wake.room_id or wake.room


def wake_text(wake: Wake) -> str:
    """The short prompt a wake becomes (design §3.4)."""
    return (f"You are {wake.bot} in room {wake.room}; wake {wake.wake_id} ({wake.source}, thread {wake.starting_thread}). "
            f"Run `coop read --wake {wake.wake_id}`: it prints, for each thread that needs your reply, the exact "
            f"`coop send` and `coop done` command. Reply in the thread with `coop send --wake {wake.wake_id} "
            f"--thread {wake.starting_thread} --to <username of who you answer> …`; `--room` would post a new top-level thread, which "
            f"answers nothing. Then `coop done --wake {wake.wake_id}`.")


async def _end_group(process: asyncio.subprocess.Process) -> None:
    """Terminate the command's process group, then kill it: a CLI spawns tools, and a
    tool left running could send after the lease. The kill goes to the group even
    when the command itself has exited, for the tool that outlived it."""
    _signal_group(process.pid, signal.SIGTERM)
    try:
        await asyncio.wait_for(process.wait(), TERMINATE_GRACE_SECONDS)
    except TimeoutError:
        pass
    _signal_group(process.pid, signal.SIGKILL)


def _signal_group(group: int, sig: signal.Signals) -> None:
    """Signal a process group that may already be gone. macOS answers
    ``PermissionError`` rather than ``ProcessLookupError`` while the group holds only
    processes that have exited and are not yet reaped (a tool the signal before this
    one ended, say): nothing is left to signal either way."""
    try:
        os.killpg(group, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _atomic_write(path: Path, text: str) -> None:
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temp.write_text(text)
    os.replace(temp, path)


def _now() -> float:
    import time

    return time.time()
