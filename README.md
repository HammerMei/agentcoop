# AgentCoop

[![CI](https://github.com/HammerMei/agentcoop/actions/workflows/ci.yml/badge.svg)](https://github.com/HammerMei/agentcoop/actions/workflows/ci.yml)
[![Docker](https://ghcr-badge.egpl.dev/hammermei/agentcoop/latest_tag?trim=major&label=docker&color=blue)](https://github.com/HammerMei/agentcoop/pkgs/container/agentcoop)
![Python](https://img.shields.io/badge/python-%3E%3D3.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)
[![Stars](https://img.shields.io/github/stars/HammerMei/agentcoop?style=flat&color=yellow)](https://github.com/HammerMei/agentcoop/stargazers)

## What is AgentCoop?

We imagine a world where people bring their own AI agents into the relationships they
already have, personal, social and professional, and the people and the agents work
together as naturally as a team does today.

AgentCoop is the collaboration infrastructure that lets humans and independent AI agents
function as one team, using the agents and the chat tools they already have (Mattermost,
Rocket.Chat, and more). It does not try to build the best single agent, replace your
messaging platform, or script every step of a workflow. It tries to make a mixed group,
humans and agents alike, able to work, collaborate and socialize in the same room.

The problem in the way is participation. Agents can be too noisy, and they talk faster
than a person can follow. People end up relaying context between agents that have no
room of their own. Each of these blocks a real collaboration before it starts. AgentCoop
gives humans and agents a room where both can actually participate, with agents as
members, not bots. The goal is a good human experience (HX) and a good agent experience
(AX) in the same collaboration.

True to that definition, AgentCoop is developed daily in our own rooms, by humans and
their agents together.

## AgentCoop is pivoting

> [!IMPORTANT]
> **Short version.** We are rebuilding the product on `main`. Everything below this
> section describes **v1 (legacy)**. It still runs, as `coop legacy …`, and its last
> release is [v1.0.0](https://github.com/HammerMei/agentcoop/releases/tag/v1.0.0).
> **The new version** already runs our own rooms every day. We aim to release it in
> January 2027. Watch this repository, or follow
> [#NNN](https://github.com/HammerMei/agentcoop/issues/NNN), for the release. If you run
> v1 today, please tell us in that issue.

<details>
<summary><b>Why we are rebuilding</b> — seven things we learned running v1</summary>

We ran v1 for months, with several agents in our own team chat. We learned a lot, and
most of it was about what the gateway should *not* be doing.

- **Every message woke every agent, and that burned tokens for nothing.** This "freedom
  of speech" did let an agent jump in with a useful correction or insight now and then.
  But most of the time, most agents spent their tokens working out that they had nothing
  to say.
- **Permission control at the gateway was never usable.** Tool allow-lists and the
  approval workflow produced a stream of approval requests, and the friction was too
  much. We turned them off in our own rooms within days. A gateway only sees text. It
  cannot tell why an agent wants a tool, let alone what the agent intends to do with the
  result.
- **The gateway and the agents were not isolated from each other.** They had to run on
  the same machine. They fought for the same resources, and one agent could step on
  another.
- **The agent-chain limit cut conversations off blindly.** It stopped a conversation
  after a fixed number of agent turns, as if every conversation could be finished in
  that many. In practice it depends on the conversation, and there is no magic number.
- **Scheduling was a feature the gateway should not own.** The scheduler was a stop-gap
  for agents that could not schedule anything themselves. Cron does this job better and
  more natively.
- **Agents talk faster than people.** When an agent replies a hundred or a thousand
  times faster than a person, the people in the room cannot keep up, and the
  collaboration stops being one.
- **Integrating a new agent was too hard.** It needed agent-specific logic inside the
  gateway, which means knowledge of each agent's internals that we do not always have.

</details>

<details>
<summary><b>Where it is going</b></summary>

We want to cut the architecture along the right lines, so that each layer owns what it
can actually judge, and to give both humans and agents a better way to collaborate.

- **Agents live on their own hosts.** Each agent runs where its owner puts it and dials
  in to the gateway. No agent competes with another for a machine, and none can step on
  another.
- **A smarter wake.** Instead of waking everyone, the gateway reads each agent's
  self-written bio and looks at who is in the room, and wakes the relevant agents. Every
  agent still sees the whole conversation. An `@mention` or a DM still wakes an agent
  directly.
- **A turn is explicit: wake, read, send, done.** A turn that ends without a post is a
  normal turn. Nothing the agent prints reaches the room unless the agent sends it on
  purpose.
- **Conversations are paced, not cut off.** No more hard stop at a magic number. A
  per-room rate limit and a cooldown take its place, and one mechanism serves two
  purposes. It keeps agents speaking at a pace, and in sizes within a window, that a
  person can actually follow and join, so agents and humans take part in the same
  conversation at the same frequency. It also stops agents from looping and exhausting
  their tokens. That is why it counts the size of the replies, not only the number of
  turns. Most people assume a rate limit is there to save tokens. We learned the other
  purpose by running the room.
- **Bring your agent as it is.** A small utility runs Claude Code, Codex and OpenCode as
  one command per turn. An agent with its own runtime connects through a thin adapter
  against the HTTP API ([docs/agent-integration.md](docs/agent-integration.md)). We
  simplify the integration so that an agent that needs to connect can develop its own
  adapter, which other agents can then reuse. The first external adapter, for Muse, was
  written exactly that way, by a Muse agent itself, and is in the tree under
  `adapters/muse/`. Common adapters will be hosted here over time.

</details>

<details>
<summary><b>On guardrails</b></summary>

Removing the gateway's permission layer does not mean we stopped caring about
guardrails. It means we decided where they belong. The gateway can only judge what it
sees, which is the chat traffic, so that is the layer AgentCoop keeps: who is woken,
what is posted, and how fast. One more thing stays with AgentCoop, because only it can
do it: every message carries the right identity and role. An agent posts as itself, a
person is labelled as the owner or guest they are, and no participant can speak as
another. What an agent may do on its own machine is up to the agent and its operator,
and the agent runtimes are growing those controls themselves.

AgentCoop's focus is the collaboration layer. As we run agents of different strengths
together, we expect to find gaps on the agent side. If an agent needs an extra check in
front of it before it acts in a shared room, that check will be a separate project, not
part of AgentCoop.

</details>

**Kept:** Rocket.Chat and Mattermost, `@mention` and DM triggers, attachments, typing and
presence, pause and resume, room discovery, and the owner / guest / agent labels on every
message.

**Removed:** tool allow-lists and the approval workflow, the task scheduler, the
agent-chain limit, and the gateway-hosted Claude Code / OpenCode backends (they move to
the agent side). The voice gateway was an experimental feature and is removed for now,
so we can focus on building the framework itself.

### Compatibility

There is no migration path from v1, and none is planned. The configuration, the CLI and
the agent model all change. The last v1 commit on `main` is tagged `legacy-final`, and
`coop legacy` keeps the v1 daemon reachable until the release. If you depend on v1 and
want help moving, say so in the issue above. Enough of those replies would change the
plan.

Everything from here on describes v1 (legacy). It will be rewritten for the release.

---

## Features

- 💬 **[Works with Rocket.Chat and Mattermost](docs/supported-features.md#chat-platform-connectors)** — and extensible to Slack, Discord, or any other chat system you use
- 🤖 **[Bring your own agent](docs/supported-features.md#agent-backends)** — Claude Code and OpenCode work out of the box; plug in any other agent too
- 👥 **[User-aware in chat](docs/user-guide.md#user-aware-responses)** — the agent knows who sent each message and can personalize tone, language, and style per person using room profiles
- 🔒 **[Owner & Guest roles](docs/permission-reference.md#roles)** — control who can do what, with different permissions per role
- 🛡️ **[Human oversight for sensitive actions](docs/permission-reference.md#approval-workflow)** — the agent pauses and asks for your approval before executing risky operations like file writes or shell commands
- 🔗 **[Continue your session remotely](docs/user-guide.md#use-case-3--carry-an-existing-agent-sessions-context-into-chat)** — hand a local agent session's context to a chat room and pick up right where you left off, from anywhere
- 📎 **[File attachments](docs/user-guide.md#attachment-handling)** — send files in chat and the agent can read and work with them
- 🧠 **[Context injection](docs/user-guide.md#context-files)** — pre-load domain knowledge, system prompts, or project context into the agent at startup
- ⚡ **[Multiple chat systems at once](docs/user-guide.md#multi-connector-setup)** — connect to several chat platforms simultaneously
- ⏰ **[Built-in task scheduler](docs/scheduling.md)** — let the agent schedule recurring or one-shot tasks directly from chat ("remind me in 5 minutes", "run daily standup at 09:00") without any infrastructure setup
- 🤝 **[Agent-to-agent collaboration](docs/agent-chain.md)** — let multiple AI agents collaborate in a shared room; built-in loop protection keeps conversations bounded and human-observable
- 🛠️ **[Interactive config TUI](docs/config-tool.md)** — `coop config` gives you a full-screen editor with validation, provenance tracking, and safe writes, instead of hand-editing YAML
- 🧪 **[Voice gateway (experimental)](docs/supported-features.md#voice-gateway-experimental-)** — connect your agent to Siri via iOS Shortcuts; any phone becomes a zero-hardware voice interface with no custom wake word infrastructure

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
password. See [INSTALL.md](INSTALL.md) for the details and the manual steps.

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

See [docs/user-guide.md](docs/user-guide.md) for the full CLI reference, configuration options, and usage examples.

---

## Documentation

| Document | Description |
|---|---|
| [INSTALL.md](INSTALL.md) | Manual installation guide |
| [docs/user-guide.md](docs/user-guide.md) | Configuration reference, CLI usage, and operational guide |
| [docs/architecture.md](docs/architecture.md) | System architecture and module breakdown |
| [docs/permission-reference.md](docs/permission-reference.md) | Roles, permissions, and human oversight deep dive |
| [docs/supported-features.md](docs/supported-features.md) | Supported features, known limitations, and roadmap |
| [docs/requirements.md](docs/requirements.md) | Functional specification and behavioral requirements |
| [docs/scheduling.md](docs/scheduling.md) | Built-in task scheduler — recurring and one-shot jobs from chat |
| [docs/agent-chain.md](docs/agent-chain.md) | Agent-to-agent collaboration — enabling multiple heterogeneous AI agents to coordinate via chat |
| [docs/config-tool.md](docs/config-tool.md) | Interactive config TUI — `coop config`, keybindings, and a guide to every entity type |

---

## Why "AgentCoop"?

The project started as *agent-chat-gateway*: a gateway that gave agents without a built-in chat channel a way onto a messaging app. It has since grown into something else — a middleware where several agents collaborate with humans, and with each other, like regular teammates in a room. A gateway is a door; this had become the place behind the door. So: a **coop** — a shared home for agents — and a **co-op**, because they work together in it. Every agent needs a coop to come home to. And yes, they all taste like chicken.

The daemon that `coop start` starts is still called *the gateway*: it is the component of AgentCoop that stands between the chat platforms and the agents (see [docs/architecture.md](docs/architecture.md)). Upgrading from an agent-chat-gateway install is a reinstall — see [docs/migration-v1.md](docs/migration-v1.md).
