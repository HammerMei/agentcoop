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
        process = await asyncio.create_subprocess_exec(
            *command, cwd=working_directory, env={**os.environ, **(env or {})},
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(process.communicate(), timeout)
        except BaseException:  # a timeout, or the run cancelled: the command must not outlive it
            process.kill()
            await process.wait()
            raise
        if process.returncode == 0:  # the session exists now; a command that failed may not have made it
            self._sent.add(session_id)
        return parse_reply(out.decode(errors="replace"), process.returncode, err.decode(errors="replace"))

    def _rules_file(self) -> Path:
        if self._rules is None:  # not in the working directory: that is the operator's to choose
            fd, name = tempfile.mkstemp(prefix="roomsim-rules-", suffix=".md")
            os.close(fd)
            self._rules = Path(name)
        return self._rules


def parse_reply(stdout: str, returncode: int | None, stderr: str = "") -> Reply:
    """The reply in ``--output-format json``'s one object, or an error carrying what the
    command printed when it is not that."""
    try:
        doc = json.loads(stdout)
    except ValueError:
        doc = None
    if not isinstance(doc, dict) or "result" not in doc:
        detail = (stderr or stdout).strip()[:500] or "no output"
        return Reply(text=f"claude exited {returncode}: {detail}", is_error=True)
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
