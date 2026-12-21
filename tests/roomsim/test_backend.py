"""The live backend: the command it builds and the reply it reads. ``claude`` is a
shell script that records its argv and its stdin and prints one JSON object, as
``claude -p --output-format json`` does."""

import json
import stat
import subprocess
import sys
import time

import pytest

from tools.roomsim.backend import BackendError, ClaudeCli, Usage, parse_reply
from tools.roomsim.bots import BackendBot
from tools.roomsim.model import Hint, Member, ThreadGroup, TurnInput

RESULT = {"type": "result", "is_error": False, "result": "hello", "total_cost_usd": 0.02,
          "usage": {"input_tokens": 3, "output_tokens": 4, "cache_read_input_tokens": 5,
                    "cache_creation_input_tokens": 6}}


def fake_claude(tmp_path, body: dict | str, exit_code: int = 0):
    out = body if isinstance(body, str) else json.dumps(body)
    script = tmp_path / "claude"
    script.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {tmp_path}/argv.$$\ncat > {tmp_path}/stdin.$$\n"
                      f"printf '%s' '{out}'\nexit {exit_code}\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


def argvs(tmp_path):
    return [p.read_text().splitlines() for p in sorted(tmp_path.glob("argv.*"), key=lambda p: p.stat().st_mtime_ns)]


def test_parse_reply_reads_text_usage_and_cost():
    reply = parse_reply(json.dumps(RESULT), 0)
    assert reply.text == "hello" and not reply.is_error and reply.cost_usd == 0.02
    assert reply.usage == Usage(3, 4, 5, 6)


def test_parse_reply_flags_an_error_result():
    assert parse_reply(json.dumps({**RESULT, "is_error": True, "result": "overloaded"}), 1).is_error


@pytest.mark.parametrize("stdout", ["", "not json", "[]", '{"no": "result"}'])
def test_parse_reply_raises_on_output_that_is_not_a_result_and_says_what_was_printed(stdout):
    with pytest.raises(BackendError, match=r"exited 2.*boom"):
        parse_reply(stdout, 2, "boom")


async def test_the_first_send_names_the_session_and_the_next_resumes_it(tmp_path):
    backend = ClaudeCli(fake_claude(tmp_path, RESULT), "haiku")
    session = await backend.create_session(str(tmp_path))
    first = await backend.send(session, "one", str(tmp_path), 10)
    await backend.send(session, "two", str(tmp_path), 10)
    first_argv, second_argv = argvs(tmp_path)
    assert first.text == "hello" and first.usage == Usage(3, 4, 5, 6)
    assert first_argv[first_argv.index("--session-id") + 1] == session and "-r" not in first_argv
    assert second_argv[second_argv.index("-r") + 1] == session and "--session-id" not in second_argv
    for argv in (first_argv, second_argv):
        assert argv[:2] == ["--agent", "claude"]  # on every command, not only the first
        assert argv[argv.index("--model") + 1] == "haiku"


async def test_a_first_command_that_dies_raises_and_leaves_the_session_to_be_named_again(tmp_path):
    backend = ClaudeCli(fake_claude(tmp_path, "oops", exit_code=1))
    session = await backend.create_session(str(tmp_path))
    for prompt in ("one", "two"):
        with pytest.raises(BackendError, match="exited 1"):
            await backend.send(session, prompt, str(tmp_path), 10)
    assert all("--session-id" in argv for argv in argvs(tmp_path))


async def test_an_error_result_still_made_the_session_so_the_next_send_resumes_it(tmp_path):
    backend = ClaudeCli(fake_claude(tmp_path, {**RESULT, "is_error": True, "result": "overloaded"}, exit_code=1))
    session = await backend.create_session(str(tmp_path))
    assert (await backend.send(session, "one", str(tmp_path), 10)).is_error
    await backend.send(session, "two", str(tmp_path), 10)
    first, second = argvs(tmp_path)
    assert "--session-id" in first and "-r" in second and "--session-id" not in second


async def test_a_bot_whose_first_command_died_gets_its_introduction_again(tmp_path):
    flag = tmp_path / "fail"
    flag.write_text("")
    script = tmp_path / "claude"
    script.write_text(f"#!/bin/sh\ncat > {tmp_path}/stdin.$$\n"
                      f"if [ -e {flag} ]; then rm {flag}; echo nope >&2; exit 1; fi\n"
                      f"printf '%s' '{json.dumps(RESULT)}'\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    bot = BackendBot(ClaudeCli(str(script)), str(tmp_path), 10, "team", [Member("H", "owner"), Member("a", "bot")])
    turn = TurnInput("a", "addressed", "main", (), Hint("addressed", "main", (ThreadGroup("main", "must-reply"),)))
    assert (await bot.run(turn)).failed
    assert not (await bot.run(turn)).failed
    prompts = [p.read_text() for p in sorted(tmp_path.glob("stdin.*"), key=lambda p: p.stat().st_mtime_ns)]
    assert len(prompts) == 2 and all(p.startswith("You are a") for p in prompts)


async def test_the_prompt_goes_through_stdin_whatever_its_size(tmp_path):
    backend = ClaudeCli(fake_claude(tmp_path, RESULT))
    prompt = "x" * 300_000  # past a Linux argument's 128 KiB
    await backend.send(await backend.create_session(str(tmp_path)), prompt, str(tmp_path), 10)
    (argv,), (stdin,) = argvs(tmp_path), [p.read_text() for p in tmp_path.glob("stdin.*")]
    assert stdin == prompt and prompt not in argv and argv[-1] != prompt


async def test_the_parent_claude_code_marker_does_not_reach_the_command(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    script = tmp_path / "claude"
    script.write_text('#!/bin/sh\ncat >/dev/null\nprintf \'{"result": "%s|%s"}\' "${CLAUDECODE:-unset}" "$KEPT"\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    backend = ClaudeCli(str(script))
    reply = await backend.send(await backend.create_session(str(tmp_path)), "x", str(tmp_path), 10, env={"KEPT": "yes"})
    assert reply.text == "unset|yes"


async def test_a_timeout_kills_the_command_and_what_it_started_without_waiting_for_them(tmp_path):
    script = tmp_path / "claude"
    script.write_text("#!/bin/sh\nsleep 30 &\nsleep 30\n")  # a child that holds the output pipes
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    backend = ClaudeCli(str(script))
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        await backend.send(await backend.create_session(str(tmp_path)), "x", str(tmp_path), 0.3)
    assert time.monotonic() - started < 5


async def test_env_reaches_the_command(tmp_path):
    script = tmp_path / "claude"
    script.write_text('#!/bin/sh\ncat >/dev/null\nprintf \'{"result": "%s"}\' "$ROOMSIM_PROBE"\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    backend = ClaudeCli(str(script))
    reply = await backend.send(await backend.create_session(str(tmp_path)), "x", str(tmp_path), 10,
                               env={"ROOMSIM_PROBE": "seen"})
    assert reply.text == "seen"


def test_the_simulator_loads_no_code_of_the_old_gateway():
    code = ("import sys, tools.roomsim.__main__, tools.roomsim.bots, tools.roomsim.classifier, tools.roomsim.backend; "
            "print(sorted(m for m in sys.modules if m == 'gateway' or m.startswith('gateway.')))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "[]", out
