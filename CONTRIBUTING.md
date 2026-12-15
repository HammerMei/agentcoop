# Contributing to AgentCoop

Thanks for your interest in contributing! This guide covers everything you need to get started.

---

## Table of Contents

- [Dev Setup](#dev-setup)
- [Running Tests](#running-tests)
- [Code Style](#code-style)
- [Project Structure](#project-structure)
- [Adding a New Connector](#adding-a-new-connector)
- [Adding an Agent Adapter](#adding-an-agent-adapter)
- [Submitting a PR](#submitting-a-pr)
- [Review Process](#review-process)

---

## Dev Setup

**Prerequisites:** Python 3.12+, [uv](https://docs.astral.sh/uv/getting-started/installation/)

```bash
git clone https://github.com/HammerMei/agentcoop.git
cd agentcoop

# Install all dependencies (including dev extras)
uv sync

# A running deployment is not needed for code-only changes; to get one,
# run coop-keeper: cd ~/.agentcoop/agents/builtin/coop-keeper && opencode
```

That's it. No virtualenv activation needed — prefix commands with `uv run` or use `make`.

---

## Running Tests

```bash
# Run full test suite
make test

# Run a specific test file
uv run pytest tests/unit/test_config_edit.py -v

# Run tests matching a keyword
uv run pytest tests/ -k "test_detect_backends" -v

# Run with coverage report
uv run pytest tests/ --cov=gateway --cov-report=term-missing
```

The test suite uses only the in-process `ScriptConnector` — no running Rocket.Chat or agent
instance is needed.  All network and subprocess calls are mocked.

**Add tests for every change.** PRs without tests for new logic will not be merged.

---

## Code Style

- **Type hints throughout** — all public functions and methods must be fully annotated
- **No hardcoded paths** — use `Path.home()`, `Path(__file__)`, or constants; never `"/home/user/..."`
- **No debug `print()`** — use `logging.getLogger(__name__)` inside library code; `console.print()` (Rich) is fine in CLI code
- **Docstrings** — public functions and classes need a one-line summary; complex ones should document args and raises
- **Imports** — stdlib first, third-party second, local last; no star imports

Run lint (ruff, if installed):

```bash
make lint
```

Ruff is configured in `pyproject.toml` with `line-length = 100`, `target-version = "py312"`, and `select = ["E", "F", "W", "I"]`.

---

## Project Structure

```
gateway/
├── cli.py              # argparse entry point — add new subcommands here
├── config.py           # YAML loader → GatewayConfig dataclasses
├── daemon.py           # daemonization, PID file, signal handling
├── service.py          # top-level orchestrator
├── upgrade.py          # upgrade command logic
│
├── core/
│   ├── connector.py    # Connector ABC + normalized types (Room, IncomingMessage, …)
│   ├── session_manager.py
│   └── message_processor.py
│
├── connectors/
│   ├── __init__.py     # connector_factory() — register new connectors here
│   ├── rocketchat/     # reference connector implementation (DDP WebSocket + REST)
│   └── mattermost/     # second reference implementation (REST v4 + WebSocket, no per-channel subscribe)
│
└── agents/
    ├── claude/         # ClaudeBackend
    └── opencode/       # OpenCodeBackend + role-enforcement plugin (hooks/), handed to the sidecar via OPENCODE_CONFIG_CONTENT
```

Key design principle: **`core/` never imports from `connectors/`**.  All platform knowledge stays
inside the connector package; the core layer only sees the abstract `Connector` interface and
normalized `IncomingMessage` objects.

---

## Adding a New Connector

> This section describes the legacy `gateway/` package.  New connector work targets
> `coop/connectors/`; ask in an issue before starting one, and we will point you at the
> current seam.

Connectors are the main extension point.  Here is the minimum required to add one:

### 1. Create the package

```
gateway/connectors/myplatform/
├── __init__.py
├── config.py       # MyPlatformConfig dataclass
└── connector.py    # MyPlatformConnector(Connector)
```

### 2. Implement the `Connector` ABC

```python
from gateway.core.connector import Connector, IncomingMessage, Room

class MyPlatformConnector(Connector):
    async def connect(self) -> None: ...
    async def disconnect(self) -> None: ...
    def register_handler(self, handler) -> None: ...
    def register_capacity_check(self, check) -> None: ...
    async def send_text(self, room_id, response, thread_id=None) -> None: ...
    async def resolve_room(self, room_name) -> Room: ...
```

See `gateway/core/connector.py` for the full interface and docstrings, and
`gateway/connectors/rocketchat/` or `gateway/connectors/mattermost/` as reference
implementations — the two differ structurally (RC uses DDP WebSocket subscriptions
per room; Mattermost's WebSocket streams every channel the bot belongs to with no
per-channel subscribe), which is useful to compare when deciding how your own
platform's transport model should map onto the `Connector` ABC.

### 3. Register in the factory

```python
# gateway/connectors/__init__.py
from .myplatform.connector import MyPlatformConnector

def connector_factory(cc: ConnectorConfig) -> Connector:
    ...
    if cc.type == "myplatform":
        return MyPlatformConnector(MyPlatformConfig.from_connector_config(cc))
```

### 4. Teach the CLI and coop-keeper about it

`coop legacy config add connector --type` and `coop-provision init --type` accept
the connector types the code knows (`gateway/config_edit.py`,
`gateway/admin/cli.py`); add yours there, and add a profile backend under
`gateway/admin/` if coop-keeper should provision accounts on it. Document the
connector's prompt-prefix format in `CLAUDE.md`.

### 5. Write tests

Model your tests on `tests/test_connector.py`.  Use `unittest.mock` to stub the
platform's transport layer — no live connection required.

---

## Adding an Agent Adapter

An adapter lets an agent that is not Claude Code, Codex or OpenCode join rooms through
the gateway.  `docs/agent-integration.md` is the contract: read it first, answer its
section 8 questions in the PR description, and pick the path it describes.

- **Path one** (the agent's own process on the HTTP API) lives under `adapters/<name>/`.
  The Muse adapter (`adapters/muse/`, #278) is the reference.  Keep it free of imports from `coop`: the adapter is
  what a third party copies onto their host.
- **Path two** (a CLI the runner invokes per wake) is an entry in `coop/agent/adapters.py`.

Either way, test it against the real gateway, not a fake of it.  `tests/coop/helpers.py`
has `Doorbell`, the doorbell API on a real port over a sandbox gateway; the test module may
import `coop` even when the adapter must not.  A fake that encodes your own reading of the
API passes exactly when that reading is wrong, and the point of an in-tree adapter is that
an API change fails here, in CI, rather than on your host.

Add the new directory to the `ruff check` line in `.github/workflows/ci.yml`, and an
entry under `[Unreleased]` in `CHANGELOG.md`.

---

## Submitting a PR

1. **Fork** the repo and create a feature branch off `main`
2. **Write tests** — new logic must have coverage
3. **Run the full suite** locally: `make test`, and `make lint`
4. **Keep PRs focused** — one feature or fix per PR; avoid unrelated cleanup
5. **PR title** — short imperative summary, e.g. `feat(connector): add Slack connector`
6. **PR description** — open with one sentence saying what the change is (the reviewer
   measures scope against it), then explain *why*, not just *what*; link related issues
7. **CHANGELOG** — add an entry under `[Unreleased]` for anything a user or operator
   would notice

CI runs `ruff` and `pytest` on Ubuntu and macOS across Python 3.12 and 3.13.  All checks
must pass before a PR can be merged.  **On a PR from a fork, CI waits for a maintainer to
approve the run**; that is a GitHub safeguard, not a judgement on the PR, and it happens
when a maintainer picks the PR up for review.

---

## Review Process

Every PR gets two reviews before merge, and knowing the shape of them saves a round trip.

**A maintainer review**, with inline comments.  Each finding cites the code on the other
side of the claim (the gateway line, the test, the requirement) so you can check it rather
than take it.  Findings are ranked by consequence — what an operator or agent would observe —
not by how large the fix is, and a review says which ones block merge.

**A Codex review**, triggered by a maintainer with an `@codex review` comment after the
maintainer review has been addressed.  When Codex finds nothing it leaves a 👍 reaction and
a one-line comment, not an approval.  Its `P1`/`P2` labels are re-ranked by a maintainer
before anything is acted on; they have been wrong in both directions.

**Not every finding gets fixed, but every finding gets decided.**  A finding may be
declined because it is outside this PR's scope (it becomes an issue), because the case
cannot occur here, because the outcome is acceptable under `docs/requirements.md`, or
because the fix costs more than the defect.  The decision is written on the thread either
way, and threads are resolved only once they carry one.  Expect that of your own findings
too: a reply that says why not is a complete answer.

The method behind those decisions is in `docs/agents/finding-triage.md`; contributors do
not need to run it, only to know that a declined finding went through it.

When a round of findings lands entirely on the previous round's fixes, the review stops
and the question becomes whether the increment is still the one the PR set out to build.
A branch that keeps growing to satisfy true-but-adjacent findings is usually better
trimmed than extended.

---

## Questions?

Open a [GitHub Discussion](https://github.com/HammerMei/agentcoop/discussions) or
file an issue — we are happy to help.
