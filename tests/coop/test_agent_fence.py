"""The agent side imports no gateway code (``coop/agent/__init__.py``): an agent host
installs the client without the server behind it. Everything it does import is under
Apache-2.0 (``LICENSING.md``), so no agent command depends on a gateway-licensed module."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HEADER = "# SPDX-License-Identifier: Apache-2.0\n"
FORBIDDEN = ["aiohttp", "coop.doorbell", "coop.doorbell.api", "coop.doorbell.tls", "coop.room.core",
             "coop.room.gateway", "coop.room.classifier", "coop.room.replies", "tools"]


def test_importing_the_agent_commands_loads_no_gateway_code():
    code = "import json, sys, coop.agent.cli, coop.agent.client; print(json.dumps(sorted(sys.modules)))"
    out = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True).stdout
    loaded = set(json.loads(out))
    assert not loaded & set(FORBIDDEN), sorted(loaded & set(FORBIDDEN))
    assert {"coop.agent.cli", "coop.agent.client", "coop.wire", "coop.room.model"} <= loaded


def test_every_module_an_agent_command_loads_carries_the_apache_header():
    code = ("import json, sys, coop.entry, coop.agent.cli, coop.agent.run; "
            "print(json.dumps({n: m.__file__ for n, m in sys.modules.items() "
            "if (n == 'coop' or n.startswith('coop.')) and getattr(m, '__file__', None)}))")
    out = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True).stdout
    loaded = json.loads(out)
    assert {"coop.entry", "coop.agent.cli", "coop.agent.client", "coop.agent.run", "coop.agent.adapters", "coop.room.hint"} <= set(loaded)
    unmarked = sorted(name for name, path in loaded.items()
                      if not Path(path).read_text().startswith(HEADER))
    assert not unmarked, unmarked


def test_licensing_md_and_the_apache_headers_name_the_same_files():
    root = Path(__file__).resolve().parents[2]
    text = (root / "LICENSING.md").read_text()
    assert "`coop/agent/`" in text
    marked = {str(p.relative_to(root)) for p in (root / "coop").rglob("*.py") if p.read_text().startswith(HEADER)}
    named = set(re.findall(r"`(coop/[\w/]+\.py)`", text))
    assert named, "LICENSING.md names no coop file"
    assert named == {f for f in marked if not f.startswith("coop/agent/")}
    assert all(f in marked for f in (str(p.relative_to(root)) for p in (root / "coop/agent").glob("*.py")))
