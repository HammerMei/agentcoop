"""The model behind a live roomsim run: one ``claude -p`` command per message.

The bots and the classifier ask a backend for two things, a session and an answer in
it, and read the text, the token counts and the cost off the reply (:class:`Backend`).
:class:`ClaudeCli` is the live one. It builds each command with the agent utility's own
Claude Code adapter (``coop.agent.adapters``), so a simulated bot is run the way a real
one is: the same flags, the same session handling. The tests put a double behind the
same two calls.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from coop.agent.adapters import ADAPTERS, Turn


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass(frozen=True)
class Reply:
    text: str
    usage: Usage | None = None
    cost_usd: float | None = None
    is_error: bool = False


class Backend(Protocol):
    async def create_session(self, working_directory: str, session_title: str | None = None) -> str: ...

    async def send(self, session_id: str, prompt: str, working_directory: str, timeout: float,
                   env: dict[str, str] | None = None) -> Reply: ...


class ClaudeCli:
    """``claude -p --output-format json`` through the utility's adapter: a fresh session
    per ``create_session``, the first ``send`` names it and the later ones resume it.

    ``agent`` is passed on every command: the CLI applies its own default agent again on
    a resume, so naming it only on the first would leave a later turn on the operator's
    setting. The room's rules are an empty file: the bots' instructions are the
    simulator's prompt, not a rules document.
    """

    def __init__(self, program: str = "claude", model: str | None = None, agent: str = "claude") -> None:
        self.adapter = ADAPTERS["claude"](program)
        self.model = model
        self.agent = agent
        self._sent: set[str] = set()
        self._rules: Path | None = None

    async def create_session(self, working_directory: str, session_title: str | None = None) -> str:
        assert self.adapter.new_session is not None
        return self.adapter.new_session()

    async def send(self, session_id: str, prompt: str, working_directory: str, timeout: float,
                   env: dict[str, str] | None = None) -> Reply:
        turn = Turn(text=prompt, rules=self._rules_file(), session=session_id,
                    first=session_id not in self._sent, model=self.model)
        command = self.adapter.command(turn)
        command[1:1] = ["--agent", self.agent]  # an option, so it goes before the prompt, which is last
        command.pop()  # the prompt goes through stdin: a long backlog would not fit in one argument
        # CLAUDECODE marks a Claude Code session the simulator may itself run in; the bots are not its children.
        full_env = {**{k: v for k, v in os.environ.items() if k != "CLAUDECODE"}, **(env or {})}
        process = await asyncio.create_subprocess_exec(
            *command, cwd=working_directory, env=full_env, start_new_session=True,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(process.communicate(prompt.encode()), timeout)
        except BaseException:  # a timeout, or the run cancelled: the command and what it started must not outlive it
            _kill_group(process)
            await process.wait()
            raise
        reply = parse_reply(out.decode(errors="replace"), process.returncode, err.decode(errors="replace"))
        self._sent.add(session_id)  # a result came back, so the session exists, even if the result is an error
        return reply

    def _rules_file(self) -> Path:
        if self._rules is None:  # not in the working directory: that is the operator's to choose
            fd, name = tempfile.mkstemp(prefix="roomsim-rules-", suffix=".md")
            os.close(fd)
            self._rules = Path(name)
        return self._rules


def _kill_group(process: asyncio.subprocess.Process) -> None:
    """The command leads its own process group, so its children (tools, servers) go with it
    and none keeps the output pipes open past the kill."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:  # it has already gone
        pass


class BackendError(RuntimeError):
    """The command produced no result: it did not start, or it died before answering."""


def parse_reply(stdout: str, returncode: int | None, stderr: str = "") -> Reply:
    """The reply in ``--output-format json``'s one object. Output that is not that raises
    :class:`BackendError` with what the command printed, as a timeout raises: the caller
    handles one kind of failure, and a session whose first command died is dropped."""
    try:
        doc = json.loads(stdout)
    except ValueError:
        doc = None
    if not isinstance(doc, dict) or "result" not in doc:
        detail = (stderr or stdout).strip()[:500] or "no output"
        raise BackendError(f"claude exited {returncode}: {detail}")
    raw = doc.get("usage")
    usage = None
    if isinstance(raw, dict) and raw:
        usage = Usage(
            input_tokens=raw.get("input_tokens", 0),
            output_tokens=raw.get("output_tokens", 0),
            cache_read_tokens=raw.get("cache_read_input_tokens", 0),
            cache_write_tokens=raw.get("cache_creation_input_tokens", 0),
        )
    text = doc.get("result")
    return Reply(
        text=text if isinstance(text, str) else "",
        usage=usage,
        cost_usd=doc.get("total_cost_usd") or None,
        is_error=bool(doc.get("is_error")) or returncode not in (0, None),
    )
