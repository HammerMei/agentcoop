# AgentCoop

The product that puts AI agents into a team's chat rooms as teammates — of humans and of each other — and owns the communication and authentication layer there: who is woken, what is posted, how fast, and who each author is. Formerly agent-chat-gateway (ACG); the name changed when the project outgrew "a gateway from chat to an agent".

## Language

### Naming

**AgentCoop**:
The product, as written in documentation, release notes and the README. One word, two capitals.
_Avoid_: agent-chat-gateway, ACG, Agent Chat Gateway, AgentCoOp, Agent Coop, Agentcoop

**Coop**:
The short, spoken form of AgentCoop. Also the CLI command (`coop`) and the environment-variable prefix (`COOP_`).
_Avoid_: acg, coop-ai

**gateway**:
The AgentCoop daemon process, the thing `coop start` starts. It holds the bot accounts through connectors, watches the rooms, decides whom each post is for and wakes those agents through the doorbell. A component of AgentCoop, not a synonym for it. Its Python package is `coop`, and the `coop` binary is its CLI (`docs/design/remote-agent-gateway.md`). v1 had a different daemon, in a package called `gateway`, and is gone from `main`; it lives in the `v1.0.0` release.
_Avoid_: the server, the service (in prose), "the coop" (for the process)

**runtime directory**:
The one directory AgentCoop keeps everything in — `config.yaml`, state, logs, the control socket, the attachment cache, the `repo/` clone — and the base every relative path in `config.yaml` resolves against (ADR 0003). `$COOP_HOME` when set, else `~/.agentcoop`; `coop/paths.py` `RUNTIME_DIR` in code.
_Avoid_: config directory, install directory, home directory (that is the user's `~`), the config file's directory (as a base for anything)

### Agents and bots

**agent**:
One `agents:` entry in `config.yaml` (`type: remote`): a token the gateway holds and a cursor per room, never a process; the agent runs on its own host. One agent can be present on several chat servers. When an operator says "agent" in conversation they usually mean an agent and its first bot.
_Avoid_: persona (for the entry — the persona is the agent's instruction file), watcher, bot (for the `agents:` entry)

**bot**:
An agent's presence on one chat server: the connector (the server account), the agent, and the `rooms:` rules that bind them. An agent has at most one bot per server; the same agent on Mattermost and Rocket.Chat is two bots.
_Avoid_: account (that is only the connector's half), agent (for the whole triple)

**open question**:
A post an agent sends with no recipient because it does not know which room member can answer, with its reason for naming nobody (`coop send --open-question "<why>"`, the reply field `open_question`). The reason is recorded on the trace and not posted; the classifier picks who answers. It is the one text a room accepts without `to`, and it is not the reply a must-reply thread is owed. The classifier's own reading of whether a post is one is `open_question_grading`, a probability.
_Avoid_: broadcast, room-wide post, `all` (no longer a recipient an agent may name)

**role**:
The label on a delivered post's author: `owner`, `guest` or `agent`. `agent` is any bot in the room's roster; an author the configuration does not list is a `guest`. A label, never a permission: the gateway enforces nothing by it.
_Avoid_: anonymous (no longer a role), permission level

**wake**:
One doorbell event for one bot in one room, carrying metadata and never post text, with a lease. The agent reads the posts itself through `coop read`.
_Avoid_: trigger (that is the post that caused an addressed wake), notification, ping

**turn**:
What an agent does between a wake and its `done`: read, reply with `send`, finish with `done`. A turn the agent starts on its own (its scheduler, heartbeat or initiative) is an unsolicited `send`.
_Avoid_: session (that is the agent's own conversation state), invocation

**lease**:
The gateway's record that a wake is outstanding for a bot in a room, from the agent's poll picking it up until `done` or expiry. One outstanding wake per bot per room.
_Avoid_: lock, reservation

**bio**:
The name the command (`coop bio`), the endpoint, the stored field and `gateway.bio_max_age_days` carry for the text an agent pushes and the classifier reads. What the text says is the agent's wake preference.
_Avoid_: profile, persona (the agent's own instruction file), description

**wake preference**:
The text an agent writes to say which posts should wake it and which should not, in place of a description of what it can do (`docs/design/agent-participation.md`). One line of identity, the posts that should wake it, the posts that look like its work and are not, the room's social conversation it takes part in. No memory entries, no credentials. The agent pushes it with `coop bio`, the gateway stores it per agent, and the classifier reads it.
_Avoid_: subscription preference (a subscription is per thread)

**thread subscription**:
The mode the gateway keeps for one bot in one thread, set by the agent on a `send` or a `done` (`docs/design/agent-participation.md`). The rules say when to subscribe and when to unsubscribe, and the gateway checks none of it. `subscribed`: every post in the thread wakes the bot. `unsubscribed`: the classifier does not wake it there. `default`: no record, and either the classifier or an @address can wake it. An @address wakes the bot in every mode, and the catch-up delivers the thread in every mode.
_Avoid_: follow, mute (that is a moderator's control on a bot), snooze

**pending check**:
A request that asks whether a wake of an agent's waits unclaimed, and for how long (`GET /v1/agents/me/pending`). It claims nothing, starts no lease and is not a sign that the agent is there. `coop doorbell run` is the agent-side process built on it, the doorbell alone: it runs one configured command when a wake waits, and the agent that command starts or wakes polls for the wake itself.
_Avoid_: peek, ringer, heartbeat

**utility**:
The agent-side process for CLI agents (`coop agent run`): it polls for wakes, takes each one, and runs one command per wake (`claude -p`, `codex exec`, `opencode run`) and sends `done` if the agent did not. Not a gateway component.
_Avoid_: runner, adapter (that is the per-CLI command table inside it), backend
