# SPDX-License-Identifier: Apache-2.0
"""``coop doorbell run``: the doorbell alone. It watches for a wake that waits
unclaimed and runs one command when there is one. It never claims the wake: the
command's work is to get the agent to poll, and the agent then takes the wake from
the gateway as it always does.

Two kinds of agent use it. One has no process of its own between turns, and the
command starts it (``--after 0``, the default). The other polls for itself but its
host can go to sleep, and the command wakes the host (``--after 60``: ring only for a
wake the agent left waiting that long).

The command is given nothing about the wake. It runs in its own process group,
one at a time, and is ended after ``--timeout`` seconds.

A wake that stays unclaimed is rung for again, each time after twice the pause of
the time before, up to ``RING_AGAIN_MAX_SECONDS`` (or ``--after``, when that is longer): a command that cannot wake the
agent (a login that ran out, a host that is gone) is not run every minute for ever.
A new wake starts over.
"""

from __future__ import annotations

import asyncio
import shlex
import sys
import time
from collections.abc import Callable

import httpx

from ..errors import DoorbellError
from .client import HttpDoorbell, Pending
from .run import RETRY_SECONDS, _end_group

# After a ring the wake is left at least this long to be claimed before the next
# one, whatever ``--after`` says: a command that fails at once must not be run in a loop.
RING_AGAIN_SECONDS = 10.0
RING_AGAIN_MAX_SECONDS = 1800.0  # where the doubling stops, unless ``--after`` is longer
# A wake counts as issued after a ring began only when it is younger than the ring by
# more than this: its age is the gateway's, and the answer took some time to arrive.
NEW_WAKE_SLACK_SECONDS = 1.0


class Bell:
    def __init__(self, doorbell: HttpDoorbell, command: list[str], after: float = 0.0, timeout: float = 300.0,
                 ring_again: float = RING_AGAIN_SECONDS, now: Callable[[], float] = time.monotonic) -> None:
        self.doorbell = doorbell
        self.command = command
        self.after = after
        self.timeout = timeout
        self.ring_again = max(after, ring_again)
        self.now = now
        self.rings = 0
        # The rings for the wake that waits now. When the last one began tells a wake
        # issued since from the one rung for; when it ended is what the pause before
        # the next is counted from.
        self._streak = 0
        self._ring_began_at = 0.0
        self._rang_at = 0.0
        self.stopping = False
        self._stopped = asyncio.Event()
        self._check: asyncio.Future | None = None

    def stop(self) -> None:
        """SIGTERM/SIGINT: the check in flight is cancelled and a running command ended."""
        self.stopping = True
        self._stopped.set()
        if self._check is not None:
            self._check.cancel()

    async def serve(self, wait: float = 30.0) -> int:
        """Watch until stopped. Returns the exit code: 0 when stopped, 1 when the
        gateway refuses the token or has no such endpoint."""
        retry = 0
        while not self.stopping:
            self._check = asyncio.ensure_future(self.doorbell.pending(wait))
            try:
                found = await self._check
            except asyncio.CancelledError:
                if not self.stopping:
                    raise
                break
            except DoorbellError as exc:
                if exc.status == 401:
                    print(f"[ERROR] the gateway refuses the token: {exc.message}", file=sys.stderr)
                    return 1
                if exc.status == 404:
                    print("[ERROR] the gateway does not answer /v1/agents/me/pending: it is older than this "
                          "command. Upgrade the gateway.", file=sys.stderr)
                    return 1
                retry = await self._wait_out(exc, retry)
                continue
            except (httpx.HTTPError, OSError) as exc:  # the gateway unreachable, a reset, a timeout
                retry = await self._wait_out(exc, retry)
                continue
            finally:
                self._check = None
            retry = 0
            pause = self.pause_before_ring(found)
            if pause is None:
                await self.ring(found)
            elif pause > 0:
                await self._pause(pause)
        return 0

    def pause_before_ring(self, found: Pending | None) -> float | None:
        """How long to wait before asking again, given the answer to a pending check:
        ``None`` to ring now, 0 to ask again at once (nothing waits: the next check is
        the long-poll)."""
        if found is None:
            self._streak = 0
            return 0.0
        if self._streak and found.waiting + NEW_WAKE_SLACK_SECONDS < self.now() - self._ring_began_at:
            # issued after the last ring began, while its command ran or since: the wake
            # rung for was claimed, and this is a new one
            self._streak = 0
        if found.waiting < self.after:
            return self.after - found.waiting  # the agent may still claim it
        if self._streak:
            longest = max(RING_AGAIN_MAX_SECONDS, self.ring_again)  # never shorter than ``--after``
            due = min(self.ring_again * 2 ** min(self._streak - 1, 30), longest)
            since_ring = self.now() - self._rang_at
            if since_ring < due:
                # asked again every ``ring_again``, so a new wake is not left to the long pause
                return min(self.ring_again, due - since_ring)
        return None

    async def ring(self, found: Pending) -> None:
        """Run the command once and wait for it to exit."""
        self.rings += 1
        self._streak += 1
        again = f", ring {self._streak} for it" if self._streak > 1 else ""
        busy = ", the agent in a turn elsewhere" if found.lease else ""
        print(f"a wake has waited {found.waiting:.0f} s{again}{busy}: running {shlex.join(self.command)}",
              file=sys.stderr)
        self._ring_began_at = self.now()
        try:
            await self._run()
        finally:
            self._rang_at = self.now()

    async def _run(self) -> None:
        try:
            process = await asyncio.create_subprocess_exec(*self.command, stdin=asyncio.subprocess.DEVNULL,
                                                           start_new_session=True)
        except OSError as exc:
            print(f"[ERROR] the command did not start: {exc}", file=sys.stderr)
            return
        exited = asyncio.ensure_future(process.wait())
        stopped = asyncio.ensure_future(self._stopped.wait())
        try:
            await asyncio.wait({exited, stopped}, timeout=self.timeout, return_when=asyncio.FIRST_COMPLETED)
        finally:
            stopped.cancel()
        if not exited.done():
            await _end_group(process)
            await exited
            if not self.stopping:
                print(f"[ERROR] the command was ended after {self.timeout:g} s", file=sys.stderr)
        elif exited.result() != 0:
            print(f"[ERROR] the command exited {exited.result()}", file=sys.stderr)

    async def _pause(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stopped.wait(), seconds)  # a stop ends the wait at once
        except TimeoutError:
            pass

    async def _wait_out(self, exc: Exception, retry: int) -> int:
        seconds = RETRY_SECONDS[min(retry, len(RETRY_SECONDS) - 1)]
        print(f"[WARNING] the gateway did not answer ({exc}); asking again in {seconds:.0f} s", file=sys.stderr)
        await self._pause(seconds)
        return retry + 1
