# AgentCoop v1 (legacy) — README

> This page is the README of **v1 (legacy)**, kept as it was when `main` started its
> rebuild. v1 still runs as `coop legacy …` and its last release is
> [v1.0.0](https://github.com/HammerMei/agentcoop/releases/tag/v1.0.0). The pivot notice
> in the [top-level README](../../README.md) says what is changing and why. v1 gets no
> migration path. The commands on this page are the v1 gateway's and are run with the
> `coop legacy` prefix (`coop legacy start`, `coop legacy send …`).

## Features

- 💬 **[Works with Rocket.Chat and Mattermost](../supported-features.md#chat-platform-connectors)** — and extensible to Slack, Discord, or any other chat system you use
- 🤖 **[Bring your own agent](../supported-features.md#agent-backends)** — Claude Code and OpenCode work out of the box; plug in any other agent too
- 👥 **[User-aware in chat](../user-guide.md#user-aware-responses)** — the agent knows who sent each message and can personalize tone, language, and style per person using room profiles
- 🔒 **[Owner & Guest roles](../permission-reference.md#roles)** — control who can do what, with different permissions per role
- 🛡️ **[Human oversight for sensitive actions](../permission-reference.md#approval-workflow)** — the agent pauses and asks for your approval before executing risky operations like file writes or shell commands
- 🔗 **[Continue your session remotely](../user-guide.md#use-case-3--carry-an-existing-agent-sessions-context-into-chat)** — hand a local agent session's context to a chat room and pick up right where you left off, from anywhere
- 📎 **[File attachments](../user-guide.md#attachment-handling)** — send files in chat and the agent can read and work with them
- 🧠 **[Context injection](../user-guide.md#context-files)** — pre-load domain knowledge, system prompts, or project context into the agent at startup
- ⚡ **[Multiple chat systems at once](../user-guide.md#multi-connector-setup)** — connect to several chat platforms simultaneously
- ⏰ **[Built-in task scheduler](../scheduling.md)** — let the agent schedule recurring or one-shot tasks directly from chat ("remind me in 5 minutes", "run daily standup at 09:00") without any infrastructure setup
- 🤝 **[Agent-to-agent collaboration](../agent-chain.md)** — let multiple AI agents collaborate in a shared room; built-in loop protection keeps conversations bounded and human-observable
- 🛠️ **[Interactive config TUI](../config-tool.md)** — `coop config` gives you a full-screen editor with validation, provenance tracking, and safe writes, instead of hand-editing YAML
- 🧪 **[Voice gateway (experimental)](../supported-features.md#voice-gateway-experimental-)** — connect your agent to Siri via iOS Shortcuts; any phone becomes a zero-hardware voice interface with no custom wake word infrastructure

---

## What's Supported

| | Supported today | Can be extended |
|--|--|--|
| **Chat platforms** | Rocket.Chat, Mattermost | Slack, Discord, and others |
| **Agent backends** | Claude Code, OpenCode | Any agent with a CLI interface |
| **Voice** | iOS Shortcuts *(experimental)* | Android via Tasker, dedicated hardware |

---

## Quick Start

### Install (AI-guided, recommended)

Install the files, then let coop-keeper — AgentCoop's built-in admin agent —
set up your first bot in a conversation. It works with either coding CLI;
OpenCode runs on any model it supports, free ones included.

```bash
curl -fsSL https://raw.githubusercontent.com/HammerMei/agentcoop/main/install.sh | bash
cd ~/.agentcoop/agents/builtin/coop-keeper && opencode     # or: claude
```

Tell it which server you use and what bot you want; it creates the account, the
persona and the configuration, shows you the plan first, and never asks for a
password. See [INSTALL.md](../../INSTALL.md) for the details and the manual steps.

---

## Running the Gateway

```bash
# Start the gateway
coop start

# Check status
coop status

# Stop the gateway
coop stop
```

See [docs/user-guide.md](../user-guide.md) for the full CLI reference, configuration options, and usage examples.

---

## Documentation

| Document | Description |
|---|---|
| [INSTALL.md](../../INSTALL.md) | Manual installation guide |
| [docs/user-guide.md](../user-guide.md) | Configuration reference, CLI usage, and operational guide |
| [docs/architecture.md](../architecture.md) | System architecture and module breakdown |
| [docs/permission-reference.md](../permission-reference.md) | Roles, permissions, and human oversight deep dive |
| [docs/supported-features.md](../supported-features.md) | Supported features, known limitations, and roadmap |
| [docs/requirements.md](../requirements.md) | Functional specification and behavioral requirements |
| [docs/scheduling.md](../scheduling.md) | Built-in task scheduler — recurring and one-shot jobs from chat |
| [docs/agent-chain.md](../agent-chain.md) | Agent-to-agent collaboration — enabling multiple heterogeneous AI agents to coordinate via chat |
| [docs/config-tool.md](../config-tool.md) | Interactive config TUI — `coop config`, keybindings, and a guide to every entity type |

---
