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
from coop.agent.client import HttpDoorbell
from coop.errors import DoorbellError
from coop.room.clock import AsyncioClock

from .helpers import FAST, Doorbell, Sandbox, once_true

TOKENS = {"tok-a": "a"}
NEVER = 3600.0  # a second ring this far off: the test is about the first


@pytest.fixture
async def served():
    sb = Sandbox(clock=AsyncioClock(), attach_agent=False, params=FAST)
    async with Doorbell(sb.gateway, TOKENS, cancel_handlers=False) as server:
        async with HttpDoorbell(f"http://{server.server.host}:{server.server.port}", "tok-a") as doorbell:
            yield sb, doorbell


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
    sb, doorbell = served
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
    sb, doorbell = served
    mark = tmp_path / "rung"
    bell = Bell(doorbell, marking(mark), ring_again=NEVER)
    serving = asyncio.ensure_future(serve(bell, lambda: marks(mark) == 1))
    await asyncio.sleep(0.4)  # several long-polls with nothing to ring for
    assert bell.rings == 0
    await sb.human("@a hello", "t1")
    assert await serving == 0 and bell.rings == 1


async def test_after_waits_for_the_agent_and_a_wake_claimed_in_time_rings_nothing(served, tmp_path):
    sb, doorbell = served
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
    sb, doorbell = served
    mark = tmp_path / "rung"
    await sb.human("@a hello", "t1")
    issued = time.monotonic()
    bell = Bell(doorbell, marking(mark), after=0.5, ring_again=NEVER)
    assert await serve(bell, lambda: marks(mark) == 1) == 0
    assert bell.rings == 1 and time.monotonic() - issued >= 0.5


async def test_a_wake_still_unclaimed_rings_again_and_a_failing_command_is_said_each_time(served, tmp_path, capsys):
    sb, doorbell = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [sys.executable, "-c", "raise SystemExit(3)"], ring_again=0.05)
    assert await serve(bell, lambda: bell.rings >= 3) == 0
    assert capsys.readouterr().err.count("[ERROR] the command exited 3") >= 2


def test_the_pause_after_a_ring_is_never_shorter_than_after_or_the_floor(served):
    _, doorbell = served
    assert Bell(doorbell, ["true"]).ring_again == bell_module.RING_AGAIN_SECONDS
    assert Bell(doorbell, ["true"], after=60).ring_again == 60


async def test_a_command_that_does_not_exit_is_ended_and_the_doorbell_goes_on(served, tmp_path, capsys):
    sb, doorbell = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [sys.executable, "-c", "import time; time.sleep(600)"], timeout=0.3, ring_again=0.05)
    assert await serve(bell, lambda: bell.rings >= 2) == 0
    assert "[ERROR] the command was ended after 0.3 s" in capsys.readouterr().err


async def test_a_stop_ends_the_running_command_at_once_and_says_no_error(served, tmp_path, capsys):
    sb, doorbell = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [sys.executable, "-c", "import time; time.sleep(600)"])
    started = time.monotonic()
    assert await serve(bell, lambda: bell.rings == 1) == 0
    assert time.monotonic() - started < 30 and "[ERROR]" not in capsys.readouterr().err


async def test_a_command_that_cannot_start_is_an_error_and_the_doorbell_goes_on(served, tmp_path, capsys):
    sb, doorbell = served
    await sb.human("@a hello", "t1")
    bell = Bell(doorbell, [str(tmp_path / "no-such-program")], ring_again=0.05)
    assert await serve(bell, lambda: bell.rings >= 2) == 0
    assert "[ERROR] the command did not start" in capsys.readouterr().err


class Answering:
    """A doorbell whose ``pending`` gives the scripted answers in turn, then nothing.
    Local: it stands in for a gateway that refuses or is down, which the real one on a
    port here cannot be made to do per call."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)

    async def pending(self, wait: float = 0) -> float | None:
        if not self.answers:
            await asyncio.sleep(wait)
            return None
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.mark.parametrize("status, said", [
    (401, "[ERROR] the gateway refuses the token: nope"),
    (404, "[ERROR] the gateway does not answer /v1/agents/me/pending: it is older than this command"),
])
async def test_a_refused_token_or_a_gateway_without_the_endpoint_ends_the_doorbell(tmp_path, capsys, status, said):
    bell = Bell(Answering(DoorbellError(status, "nope")), marking(tmp_path / "rung"))
    assert await asyncio.wait_for(bell.serve(wait=0.01), 10) == 1
    assert said in capsys.readouterr().err and bell.rings == 0


async def test_a_gateway_that_does_not_answer_is_asked_again(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(bell_module, "RETRY_SECONDS", (0.01,))
    mark = tmp_path / "rung"
    bell = Bell(Answering(httpx.ConnectError("refused"), DoorbellError(502, "bad gateway"), 5.0), marking(mark),
                ring_again=NEVER)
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
