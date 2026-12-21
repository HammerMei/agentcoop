"""The live backend: the command it builds and the reply it reads. ``claude`` is a
shell script that records its argv and prints one JSON object, as ``claude -p
--output-format json`` does."""

import json
import stat
import subprocess
import sys

import pytest

from tools.roomsim.backend import ClaudeCli, Usage, parse_reply

RESULT = {"type": "result", "is_error": False, "result": "hello", "total_cost_usd": 0.02,
          "usage": {"input_tokens": 3, "output_tokens": 4, "cache_read_input_tokens": 5,
                    "cache_creation_input_tokens": 6}}


def fake_claude(tmp_path, body: dict | str, exit_code: int = 0):
    out = body if isinstance(body, str) else json.dumps(body)
    script = tmp_path / "claude"
    script.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {tmp_path}/argv.$$\nprintf '%s' '{out}'\nexit {exit_code}\n")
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
def test_parse_reply_turns_output_that_is_not_a_result_into_an_error_with_what_was_printed(stdout):
    reply = parse_reply(stdout, 2, "boom")
    assert reply.is_error and "exited 2" in reply.text and "boom" in reply.text


async def test_the_first_send_names_the_session_and_the_next_resumes_it(tmp_path):
    backend = ClaudeCli(fake_claude(tmp_path, RESULT), "haiku")
    session = await backend.create_session(str(tmp_path))
    first = await backend.send(session, "one", str(tmp_path), 10)
    await backend.send(session, "two", str(tmp_path), 10)
    first_argv, second_argv = argvs(tmp_path)
    assert first.text == "hello" and first.usage == Usage(3, 4, 5, 6)
    assert first_argv[first_argv.index("--session-id") + 1] == session and "-r" not in first_argv
    assert second_argv[second_argv.index("-r") + 1] == session and "--session-id" not in second_argv
    for argv, prompt in ((first_argv, "one"), (second_argv, "two")):
        assert argv[:2] == ["--agent", "claude"]  # on every command, not only the first
        assert argv[argv.index("--model") + 1] == "haiku" and argv[-1] == prompt


async def test_a_failed_first_command_leaves_the_session_to_be_named_again(tmp_path):
    backend = ClaudeCli(fake_claude(tmp_path, "oops", exit_code=1))
    session = await backend.create_session(str(tmp_path))
    assert (await backend.send(session, "one", str(tmp_path), 10)).is_error
    await backend.send(session, "two", str(tmp_path), 10)
    assert all("--session-id" in argv for argv in argvs(tmp_path))


async def test_a_timeout_kills_the_command_and_raises(tmp_path):
    script = tmp_path / "claude"
    script.write_text("#!/bin/sh\nsleep 30\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    backend = ClaudeCli(str(script))
    with pytest.raises(TimeoutError):
        await backend.send(await backend.create_session(str(tmp_path)), "x", str(tmp_path), 0.3)


async def test_env_reaches_the_command(tmp_path):
    script = tmp_path / "claude"
    script.write_text('#!/bin/sh\nprintf \'{"result": "%s"}\' "$ROOMSIM_PROBE"\n')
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
