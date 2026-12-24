"""``coop agent run`` (design §3.4): the adapters as data, and the runner against
the doorbell API with fake CLIs — one that sends ``done`` itself through the real
``coop done``, one that does not, one the lease has to end."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

from coop.agent import run as run_module
from coop.agent.adapters import ADAPTERS, Adapter, Turn
from coop.agent.cli import plain_http_off_loopback, run
from coop.agent.client import HttpDoorbell
from coop.agent.run import Bio, Once, Runner, wake_text
from coop.errors import DoorbellError
from coop.room.clock import AsyncioClock
from coop.room.model import Hint, Wake

from .helpers import FAST, Doorbell, Sandbox

TOKENS = {"tok-a": "a"}

# ── the adapters ────────────────────────────────────────────────────────────


def test_claude_names_its_session_on_the_first_turn_and_resumes_it_after(tmp_path):
    rules = tmp_path / "rules.md"
    rules.write_text("be brief")
    claude = ADAPTERS["claude"]("claude")
    sid = claude.new_session()
    first = claude.command(Turn("hi", rules, sid, True))
    later = claude.command(Turn("again", rules, sid, False))
    assert first == ["claude", "-p", "--output-format", "json", "--append-system-prompt-file", str(rules),
                     "--system-prompt-snapshot", "off", "--dangerously-skip-permissions", "--session-id", sid, "hi"]
    assert later[-3:] == ["-r", sid, "again"] and "--session-id" not in later
    # the probe's shape: one JSON object, ``session_id`` the id we named
    assert claude.session_in(json.dumps({"type": "result", "session_id": sid, "result": "OK"})) == sid
    assert claude.session_in("not json") is None and claude.session_in(json.dumps({"result": "x"})) is None


def test_a_rooms_model_goes_on_the_command_line_of_every_cli_and_none_means_the_clis_own_default(tmp_path):
    rules = tmp_path / "rules.md"
    rules.write_text("be brief")
    claude, opencode, codex = (ADAPTERS[k](k) for k in ("claude", "opencode", "codex"))
    assert claude.command(Turn("hi", rules, "s1", True, model="opus"))[-3:] == ["--model", "opus", "hi"]
    assert opencode.command(Turn("hi", rules, None, True, model="anthropic/claude-opus-4"))[:6] == \
        ["opencode", "run", "--standalone", "--model", "anthropic/claude-opus-4", "--format"]
    first = codex.command(Turn("hi", rules, None, True, model="gpt-5"))
    later = codex.command(Turn("again", rules, "t1", False, model="gpt-5"))
    assert first[-3:] == ["--model", "gpt-5", first[-1]] and later[:3] == ["codex", "exec", "resume"] and "--model" in later
    for adapter in (claude, opencode, codex):
        assert "--model" not in adapter.command(Turn("hi", rules, "s1", True))  # no rule: the CLI's own default


def test_the_first_matching_room_rule_names_the_model_and_no_match_is_none():
    from coop.agent.run import model_for
    from coop.room_pattern import RoomPattern
    models = ((RoomPattern("mm:dev-*"), "opus"), (RoomPattern("mm:dm:*"), "haiku"), (RoomPattern("*"), "sonnet"))
    assert model_for(models, "mm:dev-coop") == "opus" and model_for(models, "mm:dm:hammer.mei:glin") == "haiku"
    assert model_for(models, "mm:nest") == "sonnet" and model_for(models[:2], "mm:nest") is None
    assert model_for((), "mm:dev-coop") is None


def test_opencode_lets_the_cli_name_the_session_and_resumes_it_with_the_rules_in_the_message(tmp_path):
    rules = tmp_path / "rules.md"
    rules.write_text("the rules")
    opencode = ADAPTERS["opencode"]("opencode")
    assert opencode.new_session is None  # [probe] a session the utility named is refused on the free model
    first = opencode.command(Turn("hi", rules, None, True))
    assert first == ["opencode", "run", "--standalone", "--format", "json", "--auto", "the rules\n\n---\n\nhi"]
    later = opencode.command(Turn("again", rules, "ses_ded7ad7e7ffeDVeptId3uUB1Dd", False))
    assert later == ["opencode", "run", "--standalone", "--session", "ses_ded7ad7e7ffeDVeptId3uUB1Dd", "--format", "json",
                     "--auto", "the rules\n\n---\n\nagain"]
    line = '{"type":"step_start","timestamp":1,"sessionID":"ses_ded7ad7e7ffeDVeptId3uUB1Dd","part":{}}'
    assert opencode.session_in(line + "\nnot json\n") == "ses_ded7ad7e7ffeDVeptId3uUB1Dd"


def test_codex_lets_the_cli_name_the_thread_and_resumes_it_with_the_rules_in_the_prompt(tmp_path):
    rules = tmp_path / "rules.md"
    rules.write_text("the rules")
    codex = ADAPTERS["codex"]("codex")
    assert codex.new_session is None
    first = codex.command(Turn("hi", rules, None, True))
    assert first == ["codex", "exec", "--json", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox",
                     "the rules\n\n---\n\nhi"]
    later = codex.command(Turn("again", rules, "01a21285-1118-7213-827d-6fc3d9e7b107", False))
    assert later[:3] == ["codex", "exec", "resume"] and later[-2] == "01a21285-1118-7213-827d-6fc3d9e7b107"
    out = '{"type":"thread.started","thread_id":"01a21285-1118-7213-827d-6fc3d9e7b107"}\n{"type":"turn.started"}\n'
    assert codex.session_in(out) == "01a21285-1118-7213-827d-6fc3d9e7b107"


# ── the runner against the doorbell ─────────────────────────────────────────

FAKE_CLI = '''#!/usr/bin/env python3
"""A fake CLI: records its argv, then does what its name says."""
import json, os, re, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve().parent
(here / "argv.json").write_text(json.dumps(sys.argv[1:]))
text = sys.argv[-1]
mode = here.name
found = re.search(r"wake (w-[^ ]+) ", text)
wake = found.group(1) if found else None  # a scheduled task's text names no wake
if mode == "echo":
    print(json.dumps({"type": "result", "session_id": "fresh", "result": "ran"}))
elif mode == "answers":
    subprocess.run([sys.executable, "-m", "coop", "read", "--wake", wake], capture_output=True, text=True, check=True)
    r = subprocess.run([sys.executable, "-m", "coop", "done", "--wake", wake, "--answered", "t1"], capture_output=True, text=True)
    (here / "done.txt").write_text(r.stdout + r.stderr + f"exit {r.returncode}")
    sid = sys.argv[sys.argv.index("--session-id") + 1] if "--session-id" in sys.argv else sys.argv[sys.argv.index("-r") + 1]
    print(json.dumps({"type": "result", "session_id": sid, "result": "done"}))
elif mode == "silent":
    print(json.dumps({"type": "result", "session_id": "x", "result": "forgot"}))
elif mode in ("forgets-answered", "forgets-then-answers"):
    subprocess.run([sys.executable, "-m", "coop", "read", "--wake", wake], capture_output=True, text=True, check=True)
    r = subprocess.run([sys.executable, "-m", "coop", "done", "--wake", wake], capture_output=True, text=True)
    (here / "done.txt").write_text(r.stdout + r.stderr + f"exit {r.returncode}")
    if mode == "forgets-then-answers":  # the agent read the error and did what it said
        subprocess.run([sys.executable, "-m", "coop", "done", "--wake", wake, "--answered", "t1"], capture_output=True, text=True, check=True)
    print(json.dumps({"type": "result", "session_id": "x", "result": "done"}))
elif mode == "sleeps":
    print(json.dumps({"type": "result", "session_id": "named-before-the-sleep"}), flush=True)
    child = subprocess.Popen([sys.executable, "-c", "import time\\nwhile True:\\n open(%r, 'a').write('.')\\n time.sleep(0.1)" % str(here / "heartbeat")])
    (here / "child.pid").write_text(str(child.pid))
    time.sleep(30)
elif mode == "stubborn":
    # exits at once; its grandchild ignores SIGTERM and holds stdout open
    subprocess.Popen([sys.executable, "-c", "import signal, time\\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\\ntime.sleep(60)"])
elif mode == "codex":
    print(json.dumps({"type": "thread.started", "thread_id": "thread-" + ("resumed" if sys.argv[1:3] == ["exec", "resume"] else "fresh")}))
    print(json.dumps({"type": "turn.completed"}))
elif mode in ("opencode", "opencode-fails"):
    # OpenCode's shape: every line carries the session's id; the one given is continued, else a new one is made
    sid = sys.argv[sys.argv.index("--session") + 1] if "--session" in sys.argv else "ses_fresh"
    print(json.dumps({"type": "step_start", "timestamp": 1, "sessionID": sid, "part": {}}), flush=True)
    if mode == "opencode-fails":
        sys.exit(2)  # the model refused after the session was made (a 429 is one such exit)
    print(json.dumps({"type": "text", "timestamp": 2, "sessionID": sid, "part": {"text": "ok"}}))
elif mode in ("bio", "bio-then-fails"):
    (here / "bio.md").write_text("I run the deploys")
    r = subprocess.run([sys.executable, "-m", "coop", "bio", "--file", str(here / "bio.md")], capture_output=True, text=True)
    (here / "pushed.txt").write_text(r.stdout + r.stderr + f"exit {r.returncode}")
    print(json.dumps({"type": "result", "session_id": "fresh", "result": "pushed"}))
    if mode == "bio-then-fails":
        sys.exit(3)
elif mode in ("fails", "fails2"):
    sys.exit(2)
elif mode == "answers-slow-bio":  # the bio prompt: at work until the wake is answered, then pushed; a wake: answered at once
    if wake is None:
        # not a clock: on a slow runner the wake's two `coop` commands outlast any fixed second of work.
        # A runner that served the wake only after this command would leave it to the bound, and push first.
        waited = time.monotonic() + 20
        while not (here / "done.txt").exists() and time.monotonic() < waited:
            time.sleep(0.05)
        (here / "bio.md").write_text("I run the deploys")
        subprocess.run([sys.executable, "-m", "coop", "bio", "--file", str(here / "bio.md")], capture_output=True, text=True, check=True)
        (here / "pushed.txt").write_text(str(time.time_ns()))
        print(json.dumps({"type": "result", "session_id": "fresh", "result": "pushed"}))
    else:
        subprocess.run([sys.executable, "-m", "coop", "read", "--wake", wake], capture_output=True, text=True, check=True)
        subprocess.run([sys.executable, "-m", "coop", "done", "--wake", wake, "--answered", "t1"], capture_output=True, text=True, check=True)
        (here / "done.txt").write_text(str(time.time_ns()))
        print(json.dumps({"type": "result", "session_id": "s1", "result": "done"}))
'''


def fake_cli(tmp_path: Path, mode: str) -> str:
    d = tmp_path / mode
    d.mkdir()
    script = d / "cli.py"
    script.write_text(FAKE_CLI)
    script.chmod(0o755)
    return str(script)


@pytest.fixture(params=[30])
async def served(request):
    """A doorbell on a real port; the lease is the test's. 30 s unless the test is the
    lease ending a command: the runner stops a command a second before its lease, and a
    fake is one to four interpreters, which a loaded runner does not start in a second.
    A long lease costs a passing test nothing: it is only waited out when it ends a command."""
    sb = Sandbox(clock=AsyncioClock(), attach_agent=False, params=replace(FAST, lease_seconds=request.param))
    async with Doorbell(sb.gateway, TOKENS, cancel_handlers=False) as server:
        url = f"http://{server.server.host}:{server.server.port}"
        async with HttpDoorbell(url, "tok-a") as doorbell:
            yield sb, doorbell, url


def _parts(url: str, tmp_path: Path, mode: str, kind: str) -> tuple[Adapter, dict[str, str]]:
    program = fake_cli(tmp_path, mode)
    adapter = ADAPTERS[kind](sys.executable)  # the fake script is the first argument: see ``program`` below
    adapter = replace(adapter, argv=lambda p, turn, inner=adapter.argv: [sys.executable, program, *inner(p, turn)[1:]])
    env = {"COOP_GATEWAY": url, "COOP_TOKEN": "tok-a", "PATH": os.environ.get("PATH", ""),
           "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    return adapter, env


def runner_for(doorbell: HttpDoorbell, url: str, tmp_path: Path, mode: str, kind: str = "claude",
               bio_at_start: bool = False) -> Runner:
    """``bio_at_start`` is off unless the test is about it: on, every fake runs a second
    time on the bio prompt at start, and most modes push nothing and would warn."""
    adapter, env = _parts(url, tmp_path, mode, kind)
    return Runner(doorbell, adapter, tmp_path / "state", tmp_path, env, bio_at_start=bio_at_start)


def once_for(doorbell: HttpDoorbell, url: str, tmp_path: Path, mode: str, kind: str = "claude") -> Once:
    adapter, env = _parts(url, tmp_path, mode, kind)
    return Once(doorbell, adapter, tmp_path / "state", tmp_path, env)


async def _once_true(condition, then=lambda: None, seconds: float = 20) -> None:
    """Call ``then`` once ``condition()`` holds: a stop keyed on what the command has
    done, not on a clock a slow runner outlasts. Past the bound ``then`` runs anyway, so
    the test ends on its own assertions and does not hang."""
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        await asyncio.sleep(0.02)
    then()


def bio_for(doorbell: HttpDoorbell, url: str, tmp_path: Path, mode: str, kind: str = "claude") -> Bio:
    adapter, env = _parts(url, tmp_path, mode, kind)
    return Bio(doorbell, adapter, tmp_path / "state", tmp_path, env)


async def test_agent_run_runs_the_bio_command_once_at_every_start_fresh_bio_or_not(served, tmp_path, capsys):
    """What changed between two starts is in the bio without waiting for it to go stale:
    the bio command runs at every start, once; a new agent is never `no profile` for
    want of a scheduled run."""
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "bio", bio_at_start=True)
    landed: dict[str, float] = {}

    async def stop_once_pushed():
        while sb.gateway.agents.get("a") is None or sb.gateway.agents["a"].bio_version < 1:
            await asyncio.sleep(0.01)
        landed["at"] = time.monotonic()
        await _stop_once_pushed(runner, sb)

    asyncio.get_running_loop().call_later(0.1, lambda: asyncio.ensure_future(stop_once_pushed()))
    assert await runner.serve(wait=0.1) == 0
    assert sb.gateway.bios["a"] == "I run the deploys" and sb.gateway.agents["a"].bio_version == 1
    err = capsys.readouterr().err
    assert err.count("coop agent run: the bio is missing; running the bio command at start, beside the polls") == 1
    assert "[WARNING]" not in err
    # the push that landed is this interval's check: stamped after it, not by the check before it
    assert runner._bio_checked_at is not None and runner._bio_checked_at >= landed["at"]
    # fresh now, and pushed again at the next start
    (tmp_path / "second").mkdir()
    runner = runner_for(doorbell, url, tmp_path / "second", "bio", bio_at_start=True)
    asyncio.get_running_loop().call_later(0.1, lambda: asyncio.ensure_future(_stop_once_pushed(runner, sb, version=2)))
    assert await runner.serve(wait=0.1) == 0
    err = capsys.readouterr().err
    assert sb.gateway.agents["a"].bio_version == 2 and "[WARNING]" not in err
    assert err.count("coop agent run: the bio is at v1; running the bio command at start, beside the polls") == 1


async def test_a_wake_on_the_first_poll_is_served_while_the_bio_command_at_start_still_runs(served, tmp_path, monkeypatch):
    """The command at start is beside the polls, not before them: a wake the first poll
    brings ends `normal` after the runner started the bio command and before it pushed.
    The start mark is the runner's (the moment it spawns the command), not the child's:
    on a loaded runner four interpreters start at once and the child's own first line
    can come seconds later."""
    sb, doorbell, url = served
    await sb.human("@a hello", "t1")
    started: dict[str, int] = {}
    spawn = Bio._started

    async def spawning(self, turn):
        started.setdefault("at", time.time_ns())
        return await spawn(self, turn)

    monkeypatch.setattr(Bio, "_started", spawning)
    runner = runner_for(doorbell, url, tmp_path, "answers-slow-bio", bio_at_start=True)
    asyncio.get_running_loop().call_later(0.1, lambda: asyncio.ensure_future(_stop_once_pushed(runner, sb)))
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    assert sb.trace.last("turn_end", bot="a").outcome == "normal" and sb.gateway.agents["a"].bio_version == 1
    d = tmp_path / "answers-slow-bio"
    done, pushed = (int((d / f).read_text()) for f in ("done.txt", "pushed.txt"))
    assert started["at"] < done < pushed  # the turn ran while the bio command was at work


async def test_an_agent_up_before_its_gateway_pushes_the_bio_once_the_gateway_answers(served, tmp_path, capsys):
    """Boot ordering on a host: the start push's check finds no gateway; the first
    answered poll runs the start push again, and the bio lands — fresh or not."""
    sb, doorbell, url = served
    me, calls = doorbell.me, {"me": 0}

    async def flaky_me():
        calls["me"] += 1
        if calls["me"] == 1:
            raise OSError("connection refused")
        return await me()

    doorbell.me = flaky_me
    runner = runner_for(doorbell, url, tmp_path, "bio", bio_at_start=True)
    asyncio.get_running_loop().call_later(0.1, lambda: asyncio.ensure_future(_stop_once_pushed(runner, sb)))
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    assert sb.gateway.agents["a"].bio_version == 1
    err = capsys.readouterr().err
    assert err.count("[WARNING] the bio could not be checked (connection refused); checked again once the gateway answers a poll") == 1
    assert err.count("the bio is missing; running the bio command at start, beside the polls") == 1 and "[ERROR]" not in err


async def _stop_once_pushed(runner: Runner, sb: Sandbox, version: int = 1) -> None:
    for _ in range(400):  # the fake spawns two interpreters: wait for the push and the command's end, not a clock
        if sb.gateway.agents.get("a") is not None and sb.gateway.agents["a"].bio_version >= version and runner._bio is None:
            break
        await asyncio.sleep(0.1)
    runner.stop()


async def test_agent_run_warns_and_polls_anyway_when_the_bio_command_fails_at_start(served, tmp_path, capsys):
    """A start push that fails is a warning, and the missing-or-stale check follows the
    next answered poll: a bio still missing is tried again there, with its own warning."""
    sb, doorbell, url = served

    def stopping_after_the_check(runner: Runner) -> None:  # the stop keyed on the check having run, not on a clock
        check = runner._bio_check

        async def checking():
            await check()
            runner.stop()

        runner._bio_check = checking

    runner = runner_for(doorbell, url, tmp_path, "fails", bio_at_start=True)
    stopping_after_the_check(runner)
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    err = capsys.readouterr().err
    assert err.count("[ERROR] the command exited 2; the version is still 0") == 2  # at start, then at the check
    assert "[WARNING] the bio command failed at start; the missing-or-stale check follows the next answered poll" in err
    assert "the bio is missing; running the bio command before the next poll" in err
    assert "[WARNING] the bio is still missing; the classifier sees this bot as `no profile` until" in err
    assert "a" not in sb.gateway.bios
    # a command that pushed and then failed: the error line says the bio moved, and the check after it runs nothing
    runner = runner_for(doorbell, url, tmp_path, "bio-then-fails", bio_at_start=True)
    stopping_after_the_check(runner)
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    err = capsys.readouterr().err
    assert err.count("[ERROR] the command exited 3; the bio moved to v1 anyway") == 1 and "the bio is still" not in err
    assert sb.gateway.agents["a"].bio_version == 1 and "running the bio command before the next poll" not in err
    # stale, and the command fails: the classifier has the old one, not `no profile`
    sb.gateway.agents["a"].bio_pushed_at = time.time() - 8 * 86400
    runner = runner_for(doorbell, url, tmp_path, "fails2", bio_at_start=True)
    stopping_after_the_check(runner)
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    err = capsys.readouterr().err
    assert "the bio is stale; running the bio command before the next poll" in err
    assert "[WARNING] the bio is still stale; the classifier has the old one until" in err


async def test_a_stop_during_the_bio_command_at_start_ends_it_and_the_runner_promptly(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "sleeps", bio_at_start=True)  # the bio command would sleep 30 s
    heartbeat = tmp_path / "sleeps" / "heartbeat"  # the command is up, and so is the tool it started
    stopping = asyncio.ensure_future(_once_true(heartbeat.exists, runner.stop))
    assert await asyncio.wait_for(runner.serve(wait=0.1), 40) == 0
    await stopping
    assert heartbeat.exists()
    err = capsys.readouterr().err
    assert "running the bio command at start, beside the polls" in err and "[ERROR] stopped" in err and "[WARNING]" not in err
    assert "a" not in sb.gateway.bios


async def test_a_gateway_unreachable_at_start_gets_the_start_push_again_once_it_answers_a_poll(tmp_path, capsys):
    """Boot ordering: the runner up before the gateway. The start push's check fails,
    the loop backs off, and the first answered poll runs the start push again (not
    the missing-or-stale check: a fresh bio is pushed too)."""
    stub = StubDoorbell()
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path)
    calls = {"me": 0, "start": 0}
    push = runner._push_at_start

    async def pushing():
        calls["start"] += 1
        await push()

    async def me():
        calls["me"] += 1
        if calls["me"] == 1:
            raise OSError("connection refused")
        runner.stopping = True  # the loop ends after this, and a start push on a stop runs no command
        return [], 1, False

    runner._push_at_start, stub.me = pushing, me
    # the poll fails once too, then answers; the start push runs again beside the next poll, which ends the loop
    stub.polls = [OSError("connection refused"), None, None]
    assert await asyncio.wait_for(runner.serve(wait=0.01), 10) == 0
    assert calls == {"me": 2, "start": 2} and runner._bio_checked_at is not None and stub.polls == []
    err = capsys.readouterr().err
    assert err.count("[WARNING] the bio could not be checked (connection refused); checked again once the gateway answers a poll") == 1
    assert "[ERROR]" not in err and "running the bio command" not in err


async def test_a_refused_token_at_start_is_said_by_the_poll_alone(tmp_path, capsys):
    """The start push's check meets the 401 first and says nothing: the poll says it and
    exits 1, and no bio command runs, no warning promises a next poll."""
    stub = StubDoorbell()
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path)
    calls = {"me": 0}

    async def refused():
        calls["me"] += 1
        raise DoorbellError(401, "bad token")

    stub.me, stub.polls = refused, [DoorbellError(401, "bad token")]
    assert await asyncio.wait_for(runner.serve(wait=0.01), 10) == 1
    err = capsys.readouterr().err
    assert calls["me"] == 1 and "[WARNING]" not in err and err.count("[ERROR]") == 1
    assert "[ERROR] the gateway refuses the token: bad token" in err and runner._start_done
    # the check still in flight when the poll is refused: cancelled, not waited out (Codex #256 r3)
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path)
    hanging = asyncio.Event()

    async def hangs():
        await hanging.wait()  # a stalled response: up to the client's timeout, were it waited for
        raise AssertionError("not reached")

    stub.me, stub.polls = hangs, [DoorbellError(401, "bad token")]
    assert await asyncio.wait_for(runner.serve(wait=0.01), 2) == 1
    assert "[ERROR] the gateway refuses the token: bad token" in capsys.readouterr().err


async def test_a_gateway_answering_the_check_with_an_error_is_asked_again_at_the_next_check_not_at_every_poll(tmp_path, capsys):
    """The polls go on while `/me` errors (a 5xx, a route missing): one warning and one
    check per interval, not one per poll (internal lens F1 on #244)."""
    stub = StubDoorbell()
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path, bio_at_start=False)  # type: ignore[arg-type]
    calls = {"me": 0}

    async def me():
        calls["me"] += 1
        raise DoorbellError(500, "no")

    stub.me = me
    stub.polls = [None] * 4 + [OSError("stopped by the test")]
    wait_out = runner._wait_out

    async def stopping_wait_out(exc, retry):
        runner.stop()
        return await wait_out(exc, retry)

    runner._wait_out = stopping_wait_out
    assert await asyncio.wait_for(runner.serve(wait=0.01), 10) == 0
    err = capsys.readouterr().err
    assert calls["me"] == 1 and err.count("[WARNING] the bio could not be checked (500: no); checked again after 3600 s") == 1
    # a refused token: the check says nothing, the poll says it and exits 1
    calls["me"] = 0

    async def refused():
        calls["me"] += 1
        raise DoorbellError(401, "bad token")

    stub.me, stub.polls, runner.stopping = refused, [DoorbellError(401, "bad token")], False
    assert await asyncio.wait_for(runner.serve(wait=0.01), 10) == 1
    err = capsys.readouterr().err
    assert calls["me"] == 0 and "[WARNING]" not in err and "[ERROR] the gateway refuses the token: bad token" in err


async def test_a_wake_answered_by_the_first_poll_is_served_before_the_deferred_bio_check(served, tmp_path):
    """A wake on the first answered poll: its lease started at that poll, so the turn
    runs first and the check (and its command, up to its own timeout) after it, never
    under that lease (Codex #243 r1). Every check is recorded, so a loop that checked
    before the turn would read `["bio", "take", "bio"]`."""
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "answers")
    order: list[str] = []
    take = runner.take

    async def taking(wake):
        order.append("take")
        await take(wake)

    async def checking():
        order.append("bio")  # never stamped, so the check is due after every answered poll
        if len(order) >= 3:
            runner.stop()

    runner.take, runner._bio_check = taking, checking
    await sb.human("@a hello", "t1")
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    assert order == ["take", "bio", "bio"]
    assert sb.trace.last("turn_end", bot="a").outcome == "normal"


async def test_a_bio_that_goes_stale_while_the_runner_is_up_is_pushed_at_the_next_check(served, tmp_path, capsys):
    """The runner is the scheduler for the agent it runs: between polls, once per
    ``bio_check_seconds``, it asks the gateway and runs the bio command on `stale`."""
    sb, doorbell, url = served
    await doorbell.bio("fresh at start")
    runner = runner_for(doorbell, url, tmp_path, "bio")
    runner.bio_check_seconds = 0.3

    async def go_stale():  # once the first check has seen the bio fresh, not before
        while runner._bio_checked_at is None:
            await asyncio.sleep(0.01)
        sb.gateway.agents["a"].bio_pushed_at = time.time() - 8 * 86400

    asyncio.get_running_loop().call_later(0, lambda: asyncio.ensure_future(go_stale()))
    asyncio.get_running_loop().call_later(0.2, lambda: asyncio.ensure_future(_stop_once_pushed(runner, sb, version=2)))
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    assert sb.gateway.bios["a"] == "I run the deploys" and sb.gateway.agents["a"].bio_version == 2
    err = capsys.readouterr().err
    assert err.count("the bio is stale; running the bio command before the next poll") == 1 and "[WARNING]" not in err


async def test_a_failing_bio_command_is_tried_again_at_the_next_check(served, tmp_path, capsys):
    """No backoff: a command that keeps failing is tried once per interval."""
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "fails")
    runner.bio_check_seconds = 0.3
    checks = {"n": 0}
    check = runner._bio_check

    async def checking():
        checks["n"] += 1
        await check()
        if checks["n"] == 2:
            runner.stop()

    runner._bio_check = checking
    assert await asyncio.wait_for(runner.serve(wait=0.1), 60) == 0
    err = capsys.readouterr().err
    assert err.count("the bio is missing; running the bio command before the next poll") == 2
    assert err.count("[ERROR] the command exited 2; the version is still 0") == 2
    assert "until a push lands; checked again after 0 s" in err and "a" not in sb.gateway.bios


async def test_a_fresh_bio_is_asked_about_once_per_interval_not_once_per_poll(tmp_path):
    stub = StubDoorbell()
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path, bio_at_start=False)  # type: ignore[arg-type]
    calls = {"me": 0}

    async def me():
        calls["me"] += 1
        return [], 1, False

    stub.me = me
    stub.polls = [None] * 5 + [OSError("stopped by the test")]
    stub_wait_out = runner._wait_out

    async def wait_out(exc, retry):
        runner.stop()
        return await stub_wait_out(exc, retry)

    runner._wait_out = wait_out
    assert await asyncio.wait_for(runner.serve(wait=0.01), 10) == 0
    assert calls["me"] == 1 and stub.polls == []  # five answered polls, one check
    runner.bio_check_seconds = 0  # every answered poll is past the interval
    runner.stopping = False
    stub.polls = [None] * 3 + [OSError("stopped by the test")]
    assert await asyncio.wait_for(runner.serve(wait=0.01), 10) == 0
    assert calls["me"] == 1 + 3  # the first check, then one after each answered poll


# ── coop agent bio ──────────────────────────────────────────────────────────


async def test_the_bio_command_writes_its_own_rules_file_and_leaves_the_runners_cache_alone(tmp_path):
    """Under `coop agent run` the command at start fetches the rules beside a wake: an
    answer arriving after the wake wrote its rules must not overwrite them while the
    runner's version cache says they are current (Codex #256 r1), and the bio must still
    run on whatever the gateway serves now, a restored older version included (r2)."""
    stub = StubDoorbell()
    state = tmp_path / "state"
    state.mkdir()
    (state / "rules.md").write_text("rules v9")
    (state / "rules.version").write_text("9\n")
    bio = Bio(stub, ADAPTERS["claude"]("claude"), state, tmp_path, {})  # type: ignore[arg-type]
    assert await bio._bio_context(state / "rules.bio.md") == ([], 1)
    assert (state / "rules.bio.md").read_text() == "rules v1"  # the stub's text, whatever its version
    assert (state / "rules.md").read_text() == "rules v9" and (state / "rules.version").read_text() == "9\n"


async def test_agent_bio_runs_one_command_with_the_rooms_and_reports_the_version_the_agent_pushed(served, tmp_path, capsys):
    sb, doorbell, url = served
    assert await bio_for(doorbell, url, tmp_path, "bio").run() == 0
    argv = json.loads((tmp_path / "bio" / "argv.json").read_text())
    text = argv[-1]
    assert "--session-id" in argv and "-r" not in argv  # a fresh session
    assert "Write your bio" in text and "`Your bio` section" in text and "\n- team\n" in text
    assert "coop bio --file" in text and "no `coop done`" in text
    assert (tmp_path / "state" / "rules.bio.md").read_text() == "rules"
    assert (tmp_path / "bio" / "pushed.txt").read_text() == "bio v1\nexit 0"
    assert sb.gateway.bios["a"] == "I run the deploys"
    out, err = capsys.readouterr()
    assert out.splitlines()[-1] == "bio v1" and "[ERROR]" not in err


async def test_agent_bio_is_one_error_line_when_the_command_exits_0_without_pushing(served, tmp_path, capsys):
    """A clean exit is not a push: the version did not move, so the run failed, loudly."""
    sb, doorbell, url = served
    assert await bio_for(doorbell, url, tmp_path, "echo").run() == 1
    out, err = capsys.readouterr()
    assert err.strip().splitlines()[-1] == "[ERROR] the command exited 0 but pushed no bio: the version is still 0"
    assert "a" not in sb.gateway.bios
    assert await bio_for(doorbell, url, tmp_path, "fails").run() == 1
    assert capsys.readouterr().err.strip().splitlines()[-1] == "[ERROR] the command exited 2; the version is still 0"


async def test_agent_bio_says_the_bio_moved_when_the_command_pushed_and_then_failed(served, tmp_path, capsys):
    """The scheduler's log and ``coop status`` must not contradict: a push that landed
    before the command failed is named on the error line, and the retry is informed."""
    sb, doorbell, url = served
    assert await bio_for(doorbell, url, tmp_path, "bio-then-fails").run() == 1
    assert capsys.readouterr().err.strip().splitlines()[-1] == "[ERROR] the command exited 3; the bio moved to v1 anyway"
    assert sb.gateway.bios["a"] == "I run the deploys"


# ── coop agent once ─────────────────────────────────────────────────────────


async def test_once_runs_the_task_with_the_rooms_newest_posts_in_a_fresh_session_and_no_done(served, tmp_path, capsys):
    sb, doorbell, url = served
    once = once_for(doorbell, url, tmp_path, "echo")
    for n in range(12):
        await sb.human(f"post {n}")
    assert await once.run("team", "say hello", history=10) == 0
    argv = json.loads((tmp_path / "echo" / "argv.json").read_text())
    text = argv[-1]
    assert "--session-id" in argv and "-r" not in argv  # a fresh session, named by the utility
    assert "Task: say hello" in text and "coop send --unsolicited --room team" in text and "no `coop done`" in text
    assert "post 2" in text and "post 11" in text and "post 1\n" not in text  # the newest 10 of 12
    assert "coop read --room team --last 50" in text
    assert (tmp_path / "state" / "rules.md").read_text() == "rules"
    assert not (tmp_path / "state" / "sessions.json").exists()  # nothing kept: the next task is fresh too
    out, err = capsys.readouterr()
    assert json.loads(out)["result"] == "ran" and "[ERROR]" not in err


async def test_run_and_once_pass_the_rooms_model_to_the_command_by_the_first_matching_rule(served, tmp_path):
    from coop.agent.run import RoomModels
    from coop.room_pattern import RoomPattern
    sb, doorbell, url = served
    models: RoomModels = ((RoomPattern("te*"), "opus"), (RoomPattern("*"), "sonnet"))
    once = once_for(doorbell, url, tmp_path, "echo")
    once.models = models
    assert await once.run("team", "say hello", history=0) == 0
    argv = json.loads((tmp_path / "echo" / "argv.json").read_text())
    assert argv[argv.index("--model") + 1] == "opus"
    once.models = models[1:]  # "te*" gone: the catch-all names sonnet
    assert await once.run("team", "say hello", history=0) == 0
    argv = json.loads((tmp_path / "echo" / "argv.json").read_text())
    assert argv[argv.index("--model") + 1] == "sonnet"
    once.models = ()  # no rule at all: the CLI's own default
    assert await once.run("team", "say hello", history=0) == 0
    assert "--model" not in json.loads((tmp_path / "echo" / "argv.json").read_text())


async def test_once_with_no_history_reads_nothing_and_says_so_in_the_prompt(served, tmp_path):
    sb, doorbell, url = served
    once = once_for(doorbell, url, tmp_path, "echo")
    await sb.human("post")
    assert await once.run("team", "task", history=0) == 0
    text = json.loads((tmp_path / "echo" / "argv.json").read_text())[-1]
    assert "(none read)" in text and "post" not in text.split("Task:")[0].split("context")[1]


def _errors(capsys) -> list[str]:
    return [line for line in capsys.readouterr().err.splitlines() if line.startswith("[ERROR]")]


async def test_once_is_one_error_line_on_a_failed_command_a_timeout_or_an_unknown_room(served, tmp_path, capsys):
    sb, doorbell, url = served
    assert await once_for(doorbell, url, tmp_path, "fails").run("team", "task") == 1
    assert _errors(capsys) == ["[ERROR] the command exited 2"]
    started = time.monotonic()
    # 4 s, not 1: the grandchild is the second interpreter, and it has to be writing before the timeout
    assert await once_for(doorbell, url, tmp_path, "sleeps").run("team", "task", timeout=4) == 1
    assert time.monotonic() - started < 15 and _errors(capsys) == ["[ERROR] the command was ended after 4 s"]
    heartbeat = tmp_path / "sleeps" / "heartbeat"
    size = heartbeat.stat().st_size
    await asyncio.sleep(0.5)
    assert heartbeat.stat().st_size == size  # the grandchild went with the group
    assert await once_for(doorbell, url, tmp_path, "echo").run("nowhere", "task") == 1
    assert len(_errors(capsys)) == 1 and not (tmp_path / "echo" / "argv.json").exists()  # nothing ran


async def test_once_ends_at_the_commands_exit_not_the_timeout_when_a_tool_it_left_holds_the_pipes(served, tmp_path, capsys):
    sb, doorbell, url = served
    started = time.monotonic()
    assert await once_for(doorbell, url, tmp_path, "stubborn").run("team", "task", timeout=30) == 0
    assert time.monotonic() - started < 10 and _errors(capsys) == []  # exit 0 is the verdict, not "ended after 30 s"


async def test_once_stopped_during_the_fetch_starts_nothing_and_stopped_during_the_command_ends_its_group(
        served, tmp_path, capsys, monkeypatch):
    sb, doorbell, url = served
    once = once_for(doorbell, url, tmp_path, "echo")
    slow = doorbell.rules

    async def stalled():
        await asyncio.sleep(5)
        return await slow()

    monkeypatch.setattr(doorbell, "rules", stalled)
    started = time.monotonic()
    asyncio.get_running_loop().call_later(0.2, once.stop)
    assert await once.run("team", "task") == 1
    assert time.monotonic() - started < 2 and _errors(capsys) == ["[ERROR] stopped"]
    assert not (tmp_path / "echo" / "argv.json").exists()  # the command never started
    monkeypatch.undo()
    once = once_for(doorbell, url, tmp_path, "sleeps")
    heartbeat = tmp_path / "sleeps" / "heartbeat"
    stopped: dict[str, float] = {}

    def stop():  # once the grandchild is writing: what the stop has to end is there
        stopped["at"] = time.monotonic()
        once.stop()

    stopping = asyncio.ensure_future(_once_true(heartbeat.exists, stop))
    assert await once.run("team", "task", timeout=60) == 1
    await stopping
    assert time.monotonic() - stopped["at"] < 10 and _errors(capsys) == ["[ERROR] stopped"]  # the stop, not the 60 s
    size = heartbeat.stat().st_size
    await asyncio.sleep(0.5)
    assert heartbeat.stat().st_size == size  # the grandchild went with the group


async def test_once_bounds_the_context_it_puts_on_the_command_line_in_bytes(served, tmp_path):
    sb, doorbell, url = served
    for n in range(4):
        await sb.human(f"log {n} " + "x" * 50_000)
    for n in range(30):
        await sb.human(f"記 {n} " + "字" * 2000)  # 2000 characters, 6000 bytes: the limit is in bytes
    once = once_for(doorbell, url, tmp_path, "echo")
    assert await once.run("team", "task", history=34) == 0
    text = json.loads((tmp_path / "echo" / "argv.json").read_text())[-1]
    assert len(text.encode()) < run_module.CONTEXT_BYTES + 1000 and text.count(" …") >= 10
    assert "記 29" in text and "記 1 " in text and "log " not in text  # the newest kept, the oldest left out
    assert "(the 5 older posts left out" in text and "\ufffd" not in text  # said; cut on a character boundary


async def test_a_turn_the_agent_closes_itself_is_normal_and_its_session_is_kept(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "answers")
    await sb.human("@a hello", "t1")
    wake = await doorbell.poll()
    await runner.take(wake)
    argv = json.loads((tmp_path / "answers" / "argv.json").read_text())
    sid = argv[argv.index("--session-id") + 1]
    assert wake_text(wake) == argv[-1] and "tok-a" not in " ".join(argv)
    assert (tmp_path / "answers" / "done.txt").read_text().endswith("exit 0")
    assert sb.trace.last("turn_end", bot="a").outcome == "normal"
    assert json.loads((tmp_path / "state" / "sessions.json").read_text()) == {"team": sid}
    assert (tmp_path / "state" / "rules.md").read_text() == "rules" and runner.rules_version == sb.gateway.rules_version
    assert "[WARNING]" not in capsys.readouterr().err  # the runner's done was stale: the normal end of a turn
    await sb.human("@a more", "t1")
    await runner.take(await doorbell.poll())
    argv = json.loads((tmp_path / "answers" / "argv.json").read_text())
    assert argv[argv.index("-r") + 1] == sid and "--session-id" not in argv


async def test_a_command_that_exits_without_done_fails_the_turn_loudly(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "silent")
    await sb.human("@a hello", "t1")
    wake = await doorbell.poll()
    await runner.take(wake)
    assert sb.trace.last("turn_end", bot="a").outcome == "backend_failure"
    assert "no done from agent (exit 0)" in capsys.readouterr().err
    assert runner.sessions["team"] == "x"  # a first turn keeps the id the output names: the CLI may rename ours


async def test_a_done_that_forgot_the_thread_is_refused_in_the_command_and_the_turn_fails_as_invalid_when_it_exits(served, tmp_path, capsys):
    """The agent's ``coop done`` exits 1 with the thread and the commands that cover it,
    so the mistake is visible inside the session; a command that exits anyway ends the
    turn as invalid (the count the degraded state reads), not as a backend failure."""
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "forgets-answered")
    await sb.human("@a hello", "t1")
    wake = await doorbell.poll()
    await runner.take(wake)
    said = (tmp_path / "forgets-answered" / "done.txt").read_text()
    assert said.startswith("[ERROR] done refused: no reply in must-reply thread t1") and said.endswith("exit 1")
    assert f"coop done --wake {wake.wake_id} --answered t1" in said
    end = sb.trace.last("turn_end", bot="a")
    assert (end.outcome, end.refused_dones) == ("invalid", 1)
    assert sb.trace.count("turn_end", bot="a", outcome="backend_failure") == 0
    assert f"[WARNING] wake {wake.wake_id}: no done from agent (exit 0)" in capsys.readouterr().err


async def test_a_done_corrected_after_the_refusal_closes_a_normal_turn(served, tmp_path):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "forgets-then-answers")
    await sb.human("@a hello", "t1")
    wake = await doorbell.poll()
    await runner.take(wake)
    end = sb.trace.last("turn_end", bot="a")
    assert (end.outcome, end.refused_dones) == ("normal", 1)


@pytest.mark.parametrize("served", [5], indirect=True)  # the one lease meant to end: 4 s for the fake's two interpreters to be up
async def test_the_lease_ends_the_command_and_its_process_group(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "sleeps")
    await sb.human("@a hello", "t1")
    wake = await doorbell.poll()
    started = time.monotonic()
    await runner.take(wake)
    assert time.monotonic() - started < 15  # the lease is 5 s, the grace 5 s; the fake would sleep 30
    assert "lease expired" in capsys.readouterr().err
    assert sb.trace.last("turn_end", bot="a").outcome == "backend_failure"
    heartbeat = tmp_path / "sleeps" / "heartbeat"
    assert heartbeat.exists()  # the grandchild ran
    size = heartbeat.stat().st_size
    await asyncio.sleep(0.5)
    assert heartbeat.stat().st_size == size  # and stopped with the group
    assert json.loads((tmp_path / "state" / "sessions.json").read_text()) == {"team": "named-before-the-sleep"}  # what the command printed before it was stopped is kept


@pytest.mark.parametrize("error", [ProcessLookupError, PermissionError])
async def test_ending_a_group_that_is_already_gone_is_not_an_error(error, monkeypatch):
    """macOS answers ``PermissionError`` for a group that holds only exited processes
    not yet reaped; elsewhere, and once they are reaped, it is ``ProcessLookupError``.
    Either way the group is over, and the runner goes on to the next wake."""
    process = await asyncio.create_subprocess_exec(sys.executable, "-c", "pass", start_new_session=True)
    await process.wait()
    sent: list[int] = []

    def gone(group, sig):
        sent.append(sig)
        raise error

    monkeypatch.setattr(run_module.os, "killpg", gone)
    await run_module._end_group(process)
    assert sent == [signal.SIGTERM, signal.SIGKILL]


async def test_a_session_that_did_not_resume_is_dropped_and_said(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "fails")
    runner.sessions["team"] = "stale-session"
    await sb.human("@a hello", "t1")
    await runner.take(await doorbell.poll())
    err = capsys.readouterr().err
    assert "session stale-session for team did not resume; dropped" in err and "coop reset <agent> team" in err
    assert "team" not in runner.sessions and json.loads((tmp_path / "state" / "sessions.json").read_text()) == {}
    assert "no done from agent (exit 2)" in err


async def test_a_stubborn_grandchild_holding_stdout_is_killed_with_the_group_and_the_utility_moves_on(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "stubborn")
    await sb.human("@a hello", "t1")
    started = time.monotonic()
    await runner.take(await doorbell.poll())
    assert time.monotonic() - started < 8  # the command exited at once: the group is ended then, not at the lease (30 s)
    assert "no done from agent (exit 0)" in capsys.readouterr().err  # the kill reached the grandchild: the pipes closed, the read ended


async def test_codex_names_its_thread_on_the_first_turn_resumes_it_and_a_reset_forgets_it(served, tmp_path):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "codex", kind="codex")
    await sb.human("@a hello", "t1")
    await runner.take(await doorbell.poll())
    argv = json.loads((tmp_path / "codex" / "argv.json").read_text())
    assert argv[:2] == ["exec", "--json"] and runner.sessions == {"team": "thread-fresh"}
    await sb.human("@a more", "t1")
    await runner.take(await doorbell.poll())
    argv = json.loads((tmp_path / "codex" / "argv.json").read_text())
    assert argv[:3] == ["exec", "resume", "--json"] and "thread-fresh" in argv and runner.sessions == {"team": "thread-resumed"}
    sb.gw.reset("a")
    await sb.human("@a again", "t1")
    wake = await doorbell.poll()
    assert wake.reset
    runner.adapter = replace(runner.adapter, argv=lambda p, t: [sys.executable, "-c", "import sys; sys.exit(3)"])
    await runner.take(wake)  # the reset's turn fails before a thread is named: the old one is gone all the same
    assert runner.sessions == {} and json.loads((tmp_path / "state" / "sessions.json").read_text()) == {}


async def test_opencode_runs_the_first_turn_without_a_session_keeps_the_id_it_printed_and_resumes_it(served, tmp_path):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "opencode", kind="opencode")
    await sb.human("@a hello", "t1")
    await runner.take(await doorbell.poll())
    argv = json.loads((tmp_path / "opencode" / "argv.json").read_text())
    assert argv[:1] == ["run"] and "--session" not in argv and runner.sessions == {"team": "ses_fresh"}
    assert json.loads((tmp_path / "state" / "sessions.json").read_text()) == {"team": "ses_fresh"}
    await sb.human("@a more", "t1")
    await runner.take(await doorbell.poll())
    argv = json.loads((tmp_path / "opencode" / "argv.json").read_text())
    assert argv[argv.index("--session") + 1] == "ses_fresh" and runner.sessions == {"team": "ses_fresh"}


async def test_an_opencode_first_turn_that_failed_after_naming_its_session_keeps_the_id(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "opencode-fails", kind="opencode")
    await sb.human("@a hello", "t1")
    await runner.take(await doorbell.poll())
    assert "no done from agent (exit 2)" in capsys.readouterr().err
    assert sb.trace.last("turn_end", bot="a").outcome == "backend_failure"
    # the session OpenCode made is kept, as a Codex thread is: the next wake resumes it, not a fresh one
    assert runner.sessions == {"team": "ses_fresh"}
    assert json.loads((tmp_path / "state" / "sessions.json").read_text()) == {"team": "ses_fresh"}
    await sb.human("@a more", "t1")
    await runner.take(await doorbell.poll())
    argv = json.loads((tmp_path / "opencode-fails" / "argv.json").read_text())
    assert argv[argv.index("--session") + 1] == "ses_fresh"


async def test_stop_cancels_the_poll_ends_the_command_and_fails_its_wake_as_stopped(served, tmp_path, capsys):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "sleeps")
    await sb.human("@a hello", "t1")
    await doorbell.bio("fresh")  # no bio command at start: this test is about the loop
    serving = asyncio.ensure_future(runner.serve(wait=5))
    await _once_true((tmp_path / "sleeps" / "heartbeat").exists)  # the wake is taken, the command and its tool up
    assert runner._process is not None
    runner.stop()
    assert await asyncio.wait_for(serving, 10) == 0
    assert "utility stopped" in capsys.readouterr().err
    assert sb.trace.last("turn_end", bot="a").outcome == "backend_failure"


async def test_a_refused_done_is_said_and_does_not_stop_the_utility(served, tmp_path, capsys, monkeypatch):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "silent")

    async def refused(*a, **kw):
        raise DoorbellError(504, "the platform did not answer")

    monkeypatch.setattr(doorbell, "done", refused)
    await sb.human("@a hello", "t1")
    await runner.take(await doorbell.poll())  # does not raise
    assert "was refused (504" in capsys.readouterr().err


async def test_rules_that_cannot_be_fetched_fail_the_wake_and_do_not_stop_the_utility(served, tmp_path, capsys, monkeypatch):
    sb, doorbell, url = served
    runner = runner_for(doorbell, url, tmp_path, "silent")

    async def down(*a, **kw):
        import httpx

        raise httpx.ConnectError("down")

    monkeypatch.setattr(doorbell, "rules", down)
    runner.sessions["team"] = "old"
    sb.gw.reset("a")
    await sb.human("@a hello", "t1")
    wake = await doorbell.poll()
    assert wake.reset
    await runner.take(wake)
    assert "rules could not be fetched" in capsys.readouterr().err
    assert sb.trace.last("turn_end", bot="a").outcome == "backend_failure"
    assert "team" not in runner.sessions  # the reset was applied before the fetch could fail


# ── the runner's parts, with a stub doorbell ────────────────────────────────


# The doubles below serve this file only (a stub doorbell and a wake with defaults for
# the runner's parts, a fake CLI script): no other suite drives the utility.
class StubDoorbell:
    def __init__(self) -> None:
        self.rules_calls = 0
        self.done_calls: list[tuple[str, str | None]] = []
        self.polls: list[object] = []

    async def rules(self):
        self.rules_calls += 1
        return 7, f"rules v{self.rules_calls}"

    async def me(self):
        return [], 1, False  # a fresh bio; the start push is off on these runners

    async def done(self, wake_id, answered=(), failed=None):
        self.done_calls.append((wake_id, failed))
        return True

    async def poll(self, wait=0):
        item = self.polls.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def a_wake(**more) -> Wake:
    fields = {"wake_id": "w-team-1", "room": "team", "bot": "a", "source": "addressed", "starting_thread": "t1",
              "hwm": None, "hint": Hint(source="addressed", starting_thread="t1", threads=()), "rules_version": 7}
    return Wake(**{**fields, **more})


async def test_a_reset_wake_starts_a_new_session_and_a_newer_rules_version_refetches_the_rules(tmp_path):
    stub = StubDoorbell()
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path, bio_at_start=False)  # type: ignore[arg-type]
    runner.sessions["team"] = "old"
    assert runner._session_for(a_wake()) == ("old", False)
    runner._forget_on_reset(a_wake(reset=True))  # what ``take`` does first on a reset wake
    chosen, first = runner._session_for(a_wake(reset=True))
    assert first and chosen != "old" and runner.sessions["team"] == chosen
    assert runner._session_for(a_wake(rules_version=8)) == (chosen, False)
    await runner._refresh_rules(a_wake())
    assert runner.rules.read_text() == "rules v1" and stub.rules_calls == 1
    await runner._refresh_rules(a_wake())  # same version: not fetched again
    assert stub.rules_calls == 1
    await runner._refresh_rules(a_wake(rules_version=8))
    assert runner.rules.read_text() == "rules v2"
    await runner._refresh_rules(a_wake(rules_version=3))  # a restored gateway's older version is fetched too
    assert runner.rules.read_text() == "rules v3"
    again = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path, bio_at_start=False)  # type: ignore[arg-type]
    assert again.sessions["team"] == chosen and again.rules_version == 7  # the state file survives a restart


async def test_a_renamed_room_keeps_its_session_the_handle_is_never_the_key(tmp_path):
    stub = StubDoorbell()
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path, bio_at_start=False)  # type: ignore[arg-type]
    chosen, first = runner._session_for(a_wake(room="lab:team", room_id="lab:c01"))
    assert first and runner.sessions == {"lab:c01": chosen}  # keyed by the stable id
    assert runner._session_for(a_wake(room="lab:team-renamed", room_id="lab:c01")) == (chosen, False)
    other, _ = runner._session_for(a_wake(room="lab:team", room_id="lab:c02"))  # another room that took the old name
    assert other != chosen


async def test_a_stop_during_the_backoff_ends_the_wait_at_once(tmp_path, capsys):
    stub = StubDoorbell()
    stub.polls = [OSError("connection refused")]  # then a 60 s wait, were it not for the stop
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path, bio_at_start=False)  # type: ignore[arg-type]
    serving = asyncio.ensure_future(runner.serve(wait=0))
    await asyncio.sleep(0.1)
    runner.stop()
    assert await asyncio.wait_for(serving, 2) == 0


def test_the_default_state_directory_is_per_cli_kind_and_connection():
    from coop.agent.cli import default_state

    claude, opencode = default_state("claude", "http://g", "t"), default_state("opencode", "http://g", "t")
    assert claude != opencode and claude.name.startswith("claude-") and opencode.name.startswith("opencode-")
    assert default_state("claude", "http://g", "t2") != claude and claude.parent == Path.home() / ".coop" / "agents"


async def test_the_loop_stops_on_a_refused_token_and_waits_out_an_unreachable_gateway(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_module, "RETRY_SECONDS", (0.01,))
    stub = StubDoorbell()
    import httpx

    stub.polls = [OSError("connection refused"), httpx.ConnectError("All connection attempts failed"), None,
                  DoorbellError(401, "bad token")]
    runner = Runner(stub, ADAPTERS["claude"]("claude"), tmp_path / "state", tmp_path, bio_at_start=False)  # type: ignore[arg-type]
    assert await runner.serve(wait=0) == 1
    err = capsys.readouterr().err
    assert "polling again in 0 s" in err and "refuses the token" in err


def test_the_connection_defaults_come_from_agent_toml_under_the_environment(tmp_path, monkeypatch):
    from coop.agent import cli

    monkeypatch.setattr(cli, "AGENT_TOML", tmp_path / "agent.toml")
    monkeypatch.delenv("COOP_GATEWAY", raising=False)
    monkeypatch.delenv("COOP_TOKEN", raising=False)
    assert cli.defaults() == {}
    (tmp_path / "agent.toml").write_text("[connection\nbroken")
    with pytest.raises(SystemExit):
        cli.defaults()  # a malformed file is an [ERROR], not a traceback and not silence
    (tmp_path / "agent.toml").write_text('connection = "oops"\n')
    with pytest.raises(SystemExit):
        cli.defaults()  # so is a [connection] that is not a table
    for bad in ("0", "-1", "inf", "x"):
        with pytest.raises(SystemExit):
            cli.parser().parse_args(["agent", "run", "--kind", "claude", "--wait", bad])
    (tmp_path / "agent.toml").write_text('[connection]\ngateway = "http://g:1"\ntoken = "t"\ntransfer_timeout = 300\n')
    assert cli.defaults() == {"gateway": "http://g:1", "token": "t", "transfer_timeout": "300"}
    monkeypatch.setenv("COOP_TOKEN", "from-env")
    assert cli.defaults()["token"] == "from-env"
    args = cli.parser().parse_args(["read", "--room", "r"])
    assert (args.gateway, args.token, args.transfer_timeout) == ("http://g:1", "from-env", 300.0)
    # --config names another file: a second agent on the host, with no variable set
    second = tmp_path / "second.toml"
    with pytest.raises(SystemExit):
        cli.defaults(second)  # a file the operator named must be there, where the default's absence is nothing
    second.write_text('[connection]\ngateway = "http://h:2"\ntoken = "u"\n')
    assert cli.defaults(second) == {"gateway": "http://h:2", "token": "from-env"}  # the variable still wins
    monkeypatch.delenv("COOP_TOKEN")
    argv = ["--config", str(second), "read", "--room", "r"]
    assert cli.config_flag(argv) == second and cli.config_flag(["read", "--room", "r"]) is None
    args = cli.parser(cli.config_flag(argv)).parse_args(argv)
    assert (args.config, args.gateway, args.token) == (second, "http://h:2", "u")
    assert cli.config_flag(["--config=" + str(second), "read", "--room", "r"]) == second
    # a command's own option is not the flag by abbreviation: `send --con mute=a` is --control
    assert cli.config_flag(["send", "--wake", "w", "--con", "mute=a", "hi"]) is None
    assert cli.config_flag(["read", "--config", str(second), "--room", "r"]) is None  # after the command: a usage error
    # the child of `coop agent run` is given the whole connection and opens no file: the
    # default file is another agent's when the utility ran with --config
    (tmp_path / "agent.toml").write_text("[connection\nbroken")
    env = cli.child_env(args)
    assert env["COOP_FINGERPRINT"] == "" and env["COOP_GATEWAY"] == "http://h:2"
    for key, value in env.items():
        if key != "PATH":
            monkeypatch.setenv(key, value)
    assert cli.defaults() == {"gateway": "http://h:2", "token": "u", "fingerprint": "", "transfer_timeout": "120.0"}
    assert cli.parser().parse_args(["read", "--room", "r"]).fingerprint == ""  # run() pins nothing on it
    # a usage error with --config stands is said without reading the default file
    with pytest.raises(SystemExit) as exit_:
        cli.usage_error("send: text needs --to")
    assert exit_.value.code == 2


def test_a_plain_http_gateway_off_loopback_is_the_utilitys_to_say_once():
    assert plain_http_off_loopback("http://10.0.0.5:7474") and plain_http_off_loopback("http://lab.example:7474")
    assert plain_http_off_loopback("http://[::]:7474")
    for loopback in ("http://127.0.0.1:7474", "http://127.0.0.2:7474", "http://localhost:7474", "http://LOCALHOST:7474",
                     "http://[::1]:7474", "http://[::ffff:127.0.0.1]:7474"):
        assert not plain_http_off_loopback(loopback), loopback
    assert not plain_http_off_loopback("https://10.0.0.5:7474")


async def test_agent_run_says_a_plain_http_gateway_off_loopback_once_at_start_and_loopback_not_at_all(
        tmp_path, monkeypatch, capsys):
    served = []

    async def serve(self, wait):
        served.append(wait)
        return 0

    monkeypatch.setattr(Runner, "serve", serve)
    for gateway, said in (("http://10.255.255.1:7474", 1), ("http://127.0.0.1:7474", 0)):
        assert await run(["--gateway", gateway, "--token", "t", "agent", "run", "--kind", "claude",
                          "--workdir", str(tmp_path), "--state", str(tmp_path / "state")]) == 0
        err = capsys.readouterr().err.splitlines()
        assert err[0].startswith("coop agent run: claude")
        assert sum("plain http off loopback" in line for line in err) == said, gateway
    assert served == [30.0, 30.0]
