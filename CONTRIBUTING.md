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
- [Licensing of Contributions](#licensing-of-contributions)
- [Review Process](#review-process)

---

## Dev Setup

**Prerequisites:** Python 3.12+, [uv](https://docs.astral.sh/uv/getting-started/installation/)

```bash
git clone https://github.com/HammerMei/agentcoop.git
cd agentcoop

# Install all dependencies (including dev extras)
uv sync

# A running deployment is not needed for code-only changes; INSTALL.md sets one up.
```

That's it. No virtualenv activation needed — prefix commands with `uv run` or use `make`.

---

## Running Tests

```bash
# Run full test suite
make test

# Run a specific test file
uv run pytest tests/coop/test_eligibility.py -v

# Run tests matching a keyword
uv run pytest tests/ -k "catch_up" -v

# Run with coverage report
uv run pytest tests/ --cov=coop --cov-report=term-missing
```

`tests/coop/` and `tests/roomsim/` run the real room core against scripted platforms and
a real doorbell on a local port, so they need no chat server and no agent.  `tests/e2e/`
runs against real Rocket.Chat and Mattermost servers in Docker (`make e2e`) and is
excluded from the default run.

**Add tests for every change.** PRs without tests for new logic will not be merged.

---

## Code Style

- **Type hints throughout** — all public functions and methods must be fully annotated
- **No hardcoded paths** — use `Path.home()`, `Path(__file__)`, or constants; never `"/home/user/..."`
- **No debug `print()`** — use `logging.getLogger(__name__)` inside library code; `print()` is for CLI output only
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
coop/
├── entry.py            # the `coop` binary: routes to the daemon CLI or the agent CLI
├── cli.py              # operator commands: start, stop, status, list, reload, config …
├── config.py           # YAML loader → configuration dataclasses (format documented at the top)
├── daemon.py           # daemonization, PID file, signal handling, connector factory
├── service.py          # top-level orchestrator: one worker per room
├── control.py          # the control socket `coop status` and friends talk to
│
├── room/               # the room core: eligibility, classifier, rate limit, wake, turns
│   ├── core.py         # who is addressed or picked, gates, the sweeper and catch-up
│   ├── classifier*.py  # the speaker classifier seam and its two implementations
│   ├── hint.py         # what `coop read` prints ahead of the posts (the agent side imports it)
│   └── store.py        # persisted state: cursors, unfinished threads
│
├── doorbell/           # the HTTPS API an agent dials in to: wake, read, send, done
├── connectors/
│   ├── base.py         # the Connector protocol and normalised types
│   ├── mattermost/     # REST v4 + WebSocket
│   └── rocketchat/     # DDP WebSocket + REST
│
└── agent/              # the agent side: `coop read|send|done|bio`, `coop agent run|once|bio`, `coop doorbell run`
    └── adapters.py     # the per-CLI command table (claude, codex, opencode)

adapters/               # adapters for agents with their own runtime (Muse)
tools/roomsim/          # the room simulator, live and scripted
tests/                  # coop/, roomsim/, unit/, e2e/
```

Key design principle: **`room/` never imports from `connectors/`**.  All platform knowledge
stays inside the connector package; the room core sees the `Connector` protocol and
normalised `Post` objects.

---

## Adding a New Connector

Connectors are the main extension point.  Ask in an issue before starting one, so we can
agree on the platform's transport model first.

1. **Create `coop/connectors/myplatform/`** with a `connector.py` implementing the
   `Connector` protocol in `coop/connectors/base.py`: `start`, `stop`, `configure`,
   `add_bot`, `remove_bot`, `health`, and the room and post calls the protocol lists.
   Read its docstrings first. `mattermost/` and `rocketchat/` are the two reference
   implementations, and they differ structurally (Rocket.Chat uses DDP subscriptions;
   Mattermost's WebSocket streams every channel the bot belongs to), which is useful to
   compare when mapping your platform's transport onto the protocol.
2. **Normalise in the connector.** Turn the platform's frames into `Post` (`coop/room/model.py`) and
   the `Posted` and `Membership` events in `coop/connectors/base.py`; the room core knows
   nothing of your platform. A shared helper is in `coop/connectors/normalize.py`.
3. **Register it** in `make_connector()` in `coop/daemon.py`, and accept the new
   `type:` in `coop/config.py`.
4. **Record what you verified.** Behaviour that cannot be established from this repository
   (what a live server actually sends) goes in `docs/design/platform-behaviour.md`, with
   the server version and a probe under `scripts/` so it can be re-checked.
5. **Write tests** in `tests/coop/`, modelled on `tests/coop/test_mattermost.py`: stub the
   platform's transport, no live connection.  Add an E2E stack under `tests/e2e/` when a
   server image is available.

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
7. **Documentation** — every change leaves the documents true. Before you push, search
   the whole repo for what the change touched (a flag, a field, an option it removed, a
   sentence in the rules), not only the files in your diff: a document the change made
   false is usually one it did not open. The places to check:
   - `README.md` and `INSTALL.md`
   - `CONTEXT.md` — a new concept gets a glossary entry
   - `docs/agent-integration.md` — the turn's steps, the API fields, the must-have
     table, the sample output
   - `docs/design/` — the statements the change makes false
   - `coop/rules.md` — bump `RULES_VERSION` with any change to it
   - the `--help` text of the commands, and module docstrings that describe behaviour
   - an adapter's own `README.md` and prompt templates under `adapters/<name>/`

   In the PR description, say which documents you changed, and name any you left for
   another PR and why.
8. **CHANGELOG** — add an entry under `[Unreleased]` for anything a user or operator
   would notice

CI runs `ruff` and `pytest` on Ubuntu and macOS across Python 3.12 and 3.13.  All checks
must pass before a PR can be merged.  **On a PR from a fork, CI waits for a maintainer to
approve the run**; that is a GitHub safeguard, not a judgement on the PR, and it happens
when a maintainer picks the PR up for review.

---

## Licensing of Contributions

AgentCoop has two licenses, and [LICENSING.md](LICENSING.md) says which file is under
which.

- A change to an Apache-2.0 file (the agent side and the adapters) is contributed under
  Apache-2.0. Nothing else is needed.
- A change to a Business Source License file (the gateway) needs a contributor agreement
  with A2H Labs LLC before it can be merged. Open an issue before you start, so the
  agreement does not hold up a finished PR.
- A new module that an agent command imports must carry the
  `SPDX-License-Identifier: Apache-2.0` header. `tests/coop/test_agent_fence.py` fails
  until it does.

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
