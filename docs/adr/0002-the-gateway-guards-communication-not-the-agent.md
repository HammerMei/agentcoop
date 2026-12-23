# 2. The gateway guards communication and authentication; agent-level guardrails are out of scope

- **Status:** Accepted
- **Date:** 2026-12-21
- **Replaces:** the 2026-09-14 version of this record, "The gateway is the only permission gate, for every agent", which made the v1 gateway decide every tool call an agent made.

## Context

v1 ran agents inside the gateway, so the gateway could sit in front of every tool call:
an allow-list per role, and a human approval in chat for anything outside it. Running
that in our own rooms showed it was the wrong layer.

- **The gateway sees text, not intent.** It saw a tool name and its arguments. It could
  not tell why the agent wanted the tool, or what the agent would do with the result.
- **The friction was too high to keep.** The stream of approval requests was turned off
  in our own rooms within days.
- **It tied the gateway to each agent's internals.** Every backend raised its asks
  differently, so each new backend meant a new way to intercept, and each new version of
  a backend could silently reopen a gap.

The new gateway does not host agents. They run on their own hosts and dial in
(`docs/design/remote-agent-gateway.md`), so the gateway has no tool call to intercept.
The question this record answers is what the gateway is responsible for instead.

## Decision

**The gateway is the guardrail for the communication and authentication layer, and for
nothing past it. What an agent does on its own machine is out of scope for AgentCoop.**

The gateway owns what only it can see and enforce:

- **Who is woken.** An agent is woken when it is addressed, when the classifier picks it, or
  at a catch-up, by rules the gateway applies the same way to every agent.
- **What is posted.** The one way into a room is a `send` through the gateway. Nothing
  an agent prints reaches the room, and a post made outside the gateway covers no turn.
- **How fast.** A per-thread rate limit on posts and words, a per-bot cooldown, and one
  turn per bot per room.
- **Who each author is.** Every post carries the author's identity and a role label,
  `owner`, `guest` or `agent`, set by the gateway from the platform's authenticated
  identity. An agent posts as itself, and no participant can speak as another. The
  label states who someone is. It is never a permission.
- **Who may instruct whom.** Whose instructions a bot takes is configuration, per bot.

The gateway does not own a tool allow-list, an approval workflow, or any judgement of
what an agent may do with the files, commands or network of its own host. Those belong to
the agent's runtime and its operator, and the runtimes are growing those controls.

**Guardrails for agents of different strengths run together in one room are a separate
project.** Where a weaker agent needs an extra check in front of it before it acts in a
shared room, that check is built outside AgentCoop, in front of the agent. AgentCoop
neither ships it nor depends on it. It may use the gateway's own interface, which is the
only seam AgentCoop offers.

## Rationale

- **Each layer owns what it can judge.** The gateway judges traffic: it sees every post,
  every wake and every send, and can refuse or pace them without knowing anything about
  the agent. It cannot judge an action it never sees, so it does not pretend to.
- **Identity is the one thing that cannot be left to the agent.** A room is only as
  trustworthy as its labels. The gateway is the only party that holds the platform
  credentials, so it is the only one that can make the label true.
- **No per-agent knowledge in the gateway.** A guardrail that has to know each agent's
  internals is a guardrail that is out of date on the next release. This one does not.
- **A smaller, stable promise.** "Every post is labelled truthfully, nothing reaches the
  room except through a send, and pace is bounded" is something the gateway can keep for
  every agent, including ones it has never heard of.

## Consequences

- **The gateway is not a security boundary around an agent's host.** An operator who runs
  an agent with broad tool access on a sensitive machine relies on that agent's own
  runtime and on their own judgement.
- **A role label is information, not a capability.** An `owner` label tells an agent whose
  instructions to follow. It unlocks nothing in the gateway.
- **The v1 permission broker, allow-lists, and `permissions:` configuration are gone.** v1
  and its record of this decision remain in the
  [v1.0.0](https://github.com/HammerMei/agentcoop/releases/tag/v1.0.0) release.
- **Documents that discuss the old gate describe v1.** `docs/design/acp-agent-backend.md`
  does, and says so at its head.
