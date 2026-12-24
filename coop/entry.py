# SPDX-License-Identifier: Apache-2.0
"""The ``coop`` command: one binary, two families of commands (design §3.3).

```
coop start | stop | restart | status | list | pause | resume | reset | reload | config …   the operator's daemon (coop.cli)
coop read | send | done | bio | rooms | attachment | agent run | once | bio | doorbell run …   the agent's side (coop.agent.cli)
```

The command word routes, before any parser runs, so each family keeps its own
options and help; the agent's side imports nothing of the daemon's. The agent
CLI's connection options come before its command (``coop --gateway U --token T
read …``), so the command word is the first that is not an option or an option's
value; the operator CLI has no options before its command.
"""

from __future__ import annotations

import sys

AGENT_COMMANDS = ("read", "send", "done", "bio", "rooms", "attachment", "agent", "doorbell")

USAGE = """\
usage: coop <command> ...

  the daemon, for the operator:   start stop restart status list pause resume reset reload config   coop <command> --help
  the room, for an agent:         read send done bio rooms attachment, agent run|once|bio (the utility), doorbell run  coop read --help
  an agent's connection:          coop [--config FILE] [--gateway URL --token T] [--fingerprint F] <command> ...
                                  before the command; else the COOP_* variables, else ~/.coop/agent.toml
"""


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    word = command_word(argv)
    if word in ("-h", "--help"):
        print(USAGE, end="")
        return 0
    if word is None:  # nothing, or options with no command: a usage error
        print(USAGE, end="", file=sys.stderr)
        return 2
    if word in AGENT_COMMANDS:
        from .agent.cli import main as agent_main

        return agent_main(argv)
    from .cli import main as operator_main

    return operator_main(argv)


def command_word(argv: list[str]) -> str | None:
    """The first word that is not an option or an option's value: ``--opt value``
    takes two, ``--opt=value`` and a flag one; ``-h``/``--help`` is the word itself."""
    i = 0
    while i < len(argv):
        word = argv[i]
        if word in ("-h", "--help"):
            return word
        if not word.startswith("-"):
            return word
        i += 1 if "=" in word else 2
    return None

