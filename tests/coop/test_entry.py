"""The ``coop`` binary routes on its first word (coop/entry.py): the operator's
commands and the agent's."""

from __future__ import annotations

import sys
from unittest.mock import patch

from coop.entry import AGENT_COMMANDS, main


def test_the_console_script_is_the_dispatcher():
    import tomllib
    from pathlib import Path

    scripts = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts["coop"] == "coop.entry:main"


def test_no_arguments_or_help_prints_the_two_families(capsys):
    assert main([]) == 2
    err = capsys.readouterr().err
    assert "legacy" not in err and "read send done bio rooms attachment" in err and "start stop restart status" in err
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "legacy" not in out and "coop [--config FILE] [--gateway URL --token T]" in out  # the agent's connection, before the command


def test_an_agent_command_goes_to_the_agent_cli_with_its_arguments():
    with patch("coop.agent.cli.main", return_value=7) as agent_main:
        assert main(["read", "--room", "team", "--gateway", "http://x", "--token", "t"]) == 7
    agent_main.assert_called_once_with(["read", "--room", "team", "--gateway", "http://x", "--token", "t"])
    assert set(AGENT_COMMANDS) == {"read", "send", "done", "bio", "rooms", "attachment", "agent", "doorbell"}
    with patch("coop.agent.cli.main", return_value=0) as agent_main:
        assert main(["doorbell", "run", "--after", "60", "--", "wake-it", "--headless"]) == 0
    agent_main.assert_called_once_with(["doorbell", "run", "--after", "60", "--", "wake-it", "--headless"])


def test_an_agent_command_after_its_connection_options_is_still_the_agents(capsys):
    """The agent CLI's options come before its command (`coop --gateway U --token T
    read …`): the command word is found past them, flags and `--opt=value` included."""
    from coop.entry import command_word

    argv = ["--gateway", "http://x", "--token=t", "--transfer-timeout", "7", "read", "--room", "team"]
    assert command_word(argv) == "read"
    with patch("coop.agent.cli.main", return_value=0) as agent_main:
        assert main(argv) == 0
    agent_main.assert_called_once_with(argv)
    assert command_word(["--gateway", "http://x"]) is None and command_word(["--gateway", "x", "--help"]) == "--help"
    assert main(["--gateway", "http://x"]) == 2 and "usage: coop" in capsys.readouterr().err


def test_an_operator_command_goes_to_the_operator_cli():
    with patch("coop.cli.main", return_value=3) as operator_main:
        assert main(["status"]) == 3
    operator_main.assert_called_once_with(["status"])


def test_the_agent_side_imports_nothing_of_the_daemon_or_the_old_package():
    """``coop read`` pays for its own client only (the agent CLI is kept apart from
    the operator's on purpose)."""
    import subprocess

    code = ("import sys; import coop.entry; from coop.agent import cli; "
            "print(sorted(m for m in sys.modules if m.startswith(('gateway', 'coop.cli', 'coop.service', 'coop.config'))))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "[]", out
