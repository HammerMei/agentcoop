"""``coop doorbell run``: the doorbell alone, against the doorbell API on a real port.
The command it runs is a one-line Python program that leaves a mark on disk."""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

import httpx
import pytest

from coop.agent import bell as bell_module
from coop.agent.bell import Bell
from coop.agent.cli import parser, run
from coop.agent.client import Pending
from coop.errors import DoorbellError

from .helpers import StubDoorbell, once_true

NEVER = 3600.0  # a second ring this far off: the test is about the first


def marking(path: Path) -> list[str]:
    """A command that appends one character to ``path`` each time it runs."""
    return [sys.executable, "-c", "import sys; open(sys.argv[1], 'a').write('x')", str(path)]


def marks(path: Path) -> int:
    return len(path.read_text()) if path.exists() else 0


async def serve(bell: Bell, until, seconds: float = 20) -> int:
    """Serve until ``until()`` holds, then stop."""
    asyncio.ensure_future(once_true(until, bell.stop, seconds))
    return await asyncio.wait_for(bell.serve(wait=0.1), seconds + 20)


async def test_an_unclaimed_wake_rings_once_and_stays_for_the_agents_own_poll(served, tmp_path, capsys):
    sb, doorbell, _ = served
    mark = tmp_path / "rung"
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, marking(mark), ring_again=NEVER)
    assert await serve(bell, lambda: marks(mark) == 1) == 0
    assert bell.rings == 1 and marks(mark) == 1
    assert not sb.gateway.holds_lease("a") and sb.gateway.agents["a"].last_seen is None  # it claimed nothing
    wake = await doorbell.poll()  # the agent the command woke takes the wake as it always does
    assert wake is not None and wake.starting_thread == "t1"
    err = capsys.readouterr().err
    assert "a wake has waited" in err and "[ERROR]" not in err and "hello" not in err


async def test_nothing_waiting_rings_nothing_and_a_wake_issued_later_does(served, tmp_path):
    sb, doorbell, _ = served
    mark = tmp_path / "rung"
    bell = Bell(doorbell, marking(mark), ring_again=NEVER)
    serving = asyncio.ensure_future(serve(bell, lambda: marks(mark) == 1))
    await asyncio.sleep(0.4)  # several long-polls with nothing to ring for
    assert bell.rings == 0
    await sb.human("@a hello", "t1")
    assert await serving == 0 and bell.rings == 1


async def test_after_waits_for_the_agent_and_a_wake_claimed_in_time_rings_nothing(served, tmp_path):
    sb, doorbell, _ = served
    mark = tmp_path / "rung"
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, marking(mark), after=0.5)
    serving = asyncio.ensure_future(bell.serve(wait=0.1))
    await asyncio.sleep(0.1)
    assert await doorbell.poll() is not None  # the agent was there after all
    await asyncio.sleep(0.9)
    bell.stop()
    assert await asyncio.wait_for(serving, 10) == 0 and bell.rings == 0 and marks(mark) == 0


async def test_after_rings_for_a_wake_left_that_long(served, tmp_path):
    sb, doorbell, _ = served
    mark = tmp_path / "rung"
    await sb.human("@a hello", "t1")
    issued = time.monotonic()
    bell = Bell(doorbell, marking(mark), after=0.5, ring_again=NEVER)
    assert await serve(bell, lambda: marks(mark) == 1) == 0
    assert bell.rings == 1 and time.monotonic() - issued >= 0.5


async def test_a_wake_still_unclaimed_rings_again_and_a_failing_command_is_said_each_time(served, tmp_path, capsys):
    sb, doorbell, _ = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [sys.executable, "-c", "raise SystemExit(3)"], ring_again=0.05)
    assert await serve(bell, lambda: bell.rings >= 3) == 0
    assert capsys.readouterr().err.count("[ERROR] the command exited 3") >= 2


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def rung(bell: Bell, clock: Clock, took: float = 0.0) -> None:
    """What ``ring`` records, without running a command: one that ran ``took`` seconds."""
    bell._streak += 1
    bell._ring_began_at = clock()
    clock.t += took
    bell._rang_at = clock()


def test_a_wake_that_stays_unclaimed_is_rung_for_after_twice_the_pause_each_time_up_to_the_cap():
    clock = Clock()
    bell = Bell(StubDoorbell(), ["true"], after=60, now=clock)
    waited = 60.0
    assert bell.pause_before_ring(Pending(waited)) is None  # waited `after`: ring
    for due in (60, 120, 240, 480, 960, 1800, 1800):
        rung(bell, clock)
        clock.t += due - 1
        waited += due - 1
        assert bell.pause_before_ring(Pending(waited)) == 1  # not yet
        clock.t += 1
        waited += 1
        assert bell.pause_before_ring(Pending(waited)) is None
    rung(bell, clock)
    clock.t += 30
    # asked again every `ring_again` while it waits, so a new wake is not left to the long pause
    assert bell.pause_before_ring(Pending(waited + 30)) == 60


def test_a_new_wake_starts_over_whether_the_old_one_was_seen_claimed_or_not():
    clock = Clock()
    bell = Bell(StubDoorbell(), ["true"], after=60, now=clock)
    for _ in range(4):
        rung(bell, clock)
    clock.t += 60
    assert bell.pause_before_ring(None) == 0 and bell._streak == 0  # claimed: asked again at once, by long-poll
    for _ in range(4):
        rung(bell, clock)
    clock.t += 60
    assert bell.pause_before_ring(Pending(5.0)) == 55  # issued after the last ring: its own `after`, no doubling
    clock.t += 55
    assert bell.pause_before_ring(Pending(60.0)) is None


def test_a_wake_issued_while_the_command_ran_is_a_new_one_and_the_one_rung_for_is_not():
    """The command that is the whole turn: it claims the wake, and the next one arrives
    before it exits (Codex #319 r1)."""
    clock = Clock()
    bell = Bell(StubDoorbell(), ["true"], now=clock)
    for _ in range(5):
        rung(bell, clock, took=300)
    assert bell.pause_before_ring(Pending(200.0)) is None and bell._streak == 0  # issued 100 s into the command
    for _ in range(5):
        rung(bell, clock, took=300)
    assert bell.pause_before_ring(Pending(300.5)) == 10  # as old as the ring, within the slack: the one rung for
    assert bell._streak == 5


def test_an_after_longer_than_the_cap_is_still_the_least_pause_between_rings():
    clock = Clock()
    bell = Bell(StubDoorbell(), ["true"], after=3600, now=clock)
    waited = 3600.0
    for _ in range(3):
        rung(bell, clock)
        clock.t += 3599
        waited += 3599
        assert bell.pause_before_ring(Pending(waited)) == 1  # the cap of 1800 does not cut `--after` short
        clock.t += 1
        waited += 1
        assert bell.pause_before_ring(Pending(waited)) is None


async def test_the_ring_says_which_ring_it_is_and_that_the_agent_is_in_a_turn_elsewhere(capsys):
    bell = Bell(StubDoorbell(), ["true"])
    await bell.ring(Pending(62.0))
    await bell.ring(Pending(75.0, lease=True))
    err = capsys.readouterr().err
    assert "a wake has waited 62 s: running true" in err
    assert "a wake has waited 75 s, ring 2 for it, the agent in a turn elsewhere: running true" in err


def test_the_pause_after_a_ring_is_never_shorter_than_after_or_the_floor(served):
    _, doorbell, _ = served
    assert Bell(doorbell, ["true"]).ring_again == bell_module.RING_AGAIN_SECONDS
    assert Bell(doorbell, ["true"], after=60).ring_again == 60


async def test_a_command_that_does_not_exit_is_ended_and_the_doorbell_goes_on(served, tmp_path, capsys):
    sb, doorbell, _ = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [sys.executable, "-c", "import time; time.sleep(600)"], timeout=0.3, ring_again=0.05)
    assert await serve(bell, lambda: bell.rings >= 2) == 0
    assert "[ERROR] the command was ended after 0.3 s" in capsys.readouterr().err


async def test_a_stop_ends_the_running_command_at_once_and_says_no_error(served, tmp_path, capsys):
    sb, doorbell, _ = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [sys.executable, "-c", "import time; time.sleep(600)"])
    started = time.monotonic()
    assert await serve(bell, lambda: bell.rings == 1) == 0
    assert time.monotonic() - started < 30 and "[ERROR]" not in capsys.readouterr().err


async def test_a_command_that_cannot_start_is_an_error_and_the_doorbell_goes_on(served, tmp_path, capsys):
    sb, doorbell, _ = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [str(tmp_path / "no-such-program")], ring_again=0.05)
    assert await serve(bell, lambda: bell.rings >= 2) == 0
    assert "[ERROR] the command did not start" in capsys.readouterr().err


@pytest.mark.parametrize("status, said", [
    (401, "[ERROR] the gateway refuses the token: nope"),
    (404, "[ERROR] the gateway does not answer /v1/agents/me/pending: it is older than this command"),
])
async def test_a_refused_token_or_a_gateway_without_the_endpoint_ends_the_doorbell(tmp_path, capsys, status, said):
    stub = StubDoorbell()
    stub.pendings = [DoorbellError(status, "nope")]
    bell = Bell(stub, marking(tmp_path / "rung"))
    assert await asyncio.wait_for(bell.serve(wait=0.01), 10) == 1
    assert said in capsys.readouterr().err and bell.rings == 0


async def test_a_gateway_that_does_not_answer_is_asked_again(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(bell_module, "RETRY_SECONDS", (0.01,))
    mark = tmp_path / "rung"
    stub = StubDoorbell()
    stub.pendings = [httpx.ConnectError("refused"), DoorbellError(502, "bad gateway"), Pending(5.0)]
    bell = Bell(stub, marking(mark), ring_again=NEVER)
    assert await serve(bell, lambda: marks(mark) == 1) == 0
    err = capsys.readouterr().err
    assert err.count("[WARNING] the gateway did not answer") == 2 and bell.rings == 1


def test_the_command_line_takes_the_command_after_two_dashes_with_its_own_flags():
    args = parser().parse_args(["doorbell", "run", "--after", "60", "--", "wake-it", "--headless", "x"])
    assert (args.command, args.what, args.after, args.timeout) == ("doorbell", "run", 60.0, 300.0)
    assert [a for a in args.ring if a != "--"] == ["wake-it", "--headless", "x"]
    assert parser().parse_args(["doorbell", "run", "--", "wake-it"]).after == 0.0
    with pytest.raises(SystemExit):
        parser().parse_args(["doorbell", "run", "--after", "-1", "--", "wake-it"])


@pytest.mark.parametrize("argv, said", [
    (["doorbell", "run"], "the command to run goes after `--`"),
    (["doorbell", "run", "--", "no-such-program-here"], "no program 'no-such-program-here'"),
])
async def test_doorbell_run_without_a_runnable_command_is_a_usage_error(capsys, argv, said):
    with pytest.raises(SystemExit) as exit_:
        await run(["--gateway", "http://127.0.0.1:1", "--token", "t", *argv])
    assert exit_.value.code == 2 and said in capsys.readouterr().err
