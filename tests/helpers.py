"""Shared test helpers that more than one suite reads.

`tests/coop/helpers.py` and `tests/roomsim/helpers.py` hold what each of those layers
builds; this file holds only what the suites outside them share: running one of
`install.sh`'s functions in isolation, and a subprocess environment that does not
inherit the developer's own `COOP_HOME`.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def subprocess_env(*, home=None, coop_home=None) -> dict:
    """The environment for a subprocess that must see `COOP_HOME` as the test
    says — unset unless given — and, optionally, a substitute `HOME`. The
    developer's own shell may export `COOP_HOME`; a subprocess that inherits it
    would test the developer's machine, not the rule."""
    env = {k: v for k, v in os.environ.items() if k != "COOP_HOME"}
    if coop_home is not None:
        env["COOP_HOME"] = coop_home
    if home is not None:
        env["HOME"] = str(home)
    return env


INSTALL_SH = Path(__file__).resolve().parents[1] / "install.sh"


def run_install_sh_function(names, call, **run_kw):
    """Source the named `name() {...}` functions out of install.sh and run `call`.

    `names` are the shell functions to extract (a function that calls another
    must list both); `call` is the shell line to execute afterwards. Returns the
    CompletedProcess, so a test can look at the exit status or the output. This
    is how install.sh's rules are pinned without running the installer.
    """
    sed = "; ".join(f"/^{n}() {{/,/^}}/p" for n in names)
    script = f'eval "$(sed -n \'{sed}\' "{INSTALL_SH}")"\n{call}'
    return subprocess.run(["bash", "-c", script], **run_kw)
