# Installing AgentCoop

> AgentCoop is being rebuilt on `main`; see the pivot notice in the
> [README](README.md). This page installs the new version. To run v1, install the
> [v1.0.0](https://github.com/HammerMei/agentcoop/releases/tag/v1.0.0) release and use
> its own INSTALL.md.

AgentCoop has two halves, and they usually run on different machines:

- **The gateway** runs once, anywhere that can reach your chat server. It holds the bot
  accounts, watches the rooms and decides whom to wake.
- **Each agent** runs on its own host, and dials in to the gateway. The `coop agent run`
  utility runs a CLI agent (Claude Code, Codex, OpenCode) one command per wake.

Both halves are the same install. Run the steps for the half you are setting up.

## Prerequisites

- **Python 3.12+** — https://python.org
- **git** — https://git-scm.com
- **uv** — https://docs.astral.sh/uv/getting-started/installation/
- **A chat server** with an account for each bot: Mattermost or Rocket.Chat.
- **An agent CLI**, on each agent's host: Claude Code (https://claude.ai/download),
  Codex, or OpenCode (https://opencode.ai).
- **A classifier command**, on the gateway's host, if you want the classifier to choose
  who speaks (any one-shot CLI that reads a prompt and prints text, such as `claude -p`).

---

## Install

### Option A: One-line shell installer (recommended)

```bash
curl -fsSL https://raw.githubusercontent.com/HammerMei/agentcoop/main/install.sh | bash
```

> Everything goes under `~/.agentcoop`, the runtime directory. If that directory is taken
> or unusable, set `COOP_HOME` **before the first install** —
> `COOP_HOME=/srv/coop bash install.sh` — and read `$COOP_HOME` wherever this page says
> `~/.agentcoop`. The installer ends by printing the `export COOP_HOME=…` line to add to
> your shell startup file; add it yourself (a manual install too). `COOP_HOME` is for that
> conflict case only: changing it later does not move an existing installation.

This will:
1. Clone the repo to `~/.agentcoop/repo`.
2. Install dependencies with `uv sync`.
3. Create a symlink at `~/.local/bin/coop`.

It installs files and nothing else. Configuration comes next.

### Option B: Manual install

```bash
mkdir -p ~/.agentcoop ~/.local/bin
git clone https://github.com/HammerMei/agentcoop.git ~/.agentcoop/repo
uv sync --project ~/.agentcoop/repo

# Refuses rather than replaces: if the path is occupied it shows you what is there and
# leaves it alone. Decide yourself, then re-run.
link=~/.local/bin/coop
if [ -e "$link" ] || [ -L "$link" ]; then
  echo "already exists, leaving it alone:"; ls -ld "$link"
else
  ln -s ~/.agentcoop/repo/.venv/bin/coop "$link"
fi
```

Add `~/.local/bin` to your PATH if needed (in `~/.zshrc` or `~/.bashrc`):

```bash
export PATH="$HOME/.local/bin:$PATH"
```

---

## Set up the gateway

The configuration is `~/.agentcoop/config.yaml`. Relative paths in it are relative to the
runtime directory. `coop config --help` lists the commands that write it; the format is
documented at the top of `coop/config.py`.

### 1. A chat server

Add the chat server to `config.yaml` (its type, URL, team for Mattermost, and the
`owners` whose instructions the bots take):

```yaml
servers:
  lab-mm:
    type: mattermost
    url: https://mm.example
    team: lab
    owners: [alice]
```

### 2. The doorbell address and certificate

The agents reach the gateway over HTTPS. The doorbell listens on `127.0.0.1:7474` unless
`config.yaml` says otherwise, so only an agent on the same host (or on an SSH tunnel to
it) can reach it. For agents on other hosts, set a reachable address:

```yaml
gateway:
  listen: 0.0.0.0:7474
```

`coop config add agent` (step 3) prints `COOP_GATEWAY` from this address, with
`<this host>` in place of a wildcard. On the agent's host, use the name or IP that host
reaches the gateway by. For a self-signed certificate:

```bash
coop config tls --host gateway.example.com
```

It writes the certificate and key under `gateway/` in the runtime directory, records
them in `config.yaml`, and prints `COOP_FINGERPRINT`, the value agents pin. The daemon
serves the certificate after the next start. Skip this when the gateway is behind your own TLS proxy, or
when every agent is on loopback or an SSH tunnel.

### 3. A bot per agent

Add each agent. Put the bot's token in a file first, readable by you alone:

```bash
coop config add agent laomei --server lab-mm --username laomei_bot \
    --bot-token-file ~/.agentcoop/servers/lab-mm/laomei.token
```

For a server that gives out no tokens, put the bot account's password in the file and
pass `--bot-password-file` instead of `--bot-token-file`. The flag decides how the file is
used: a password under `--bot-token-file` is sent as a token and the bot cannot log in.

It records the bot and the agent in `config.yaml`, and prints the connection values
once: `COOP_GATEWAY`, `COOP_TOKEN` and `COOP_FINGERPRINT`. Keep them for the agent's
host.

### 4. Rooms and the classifier

A `rooms:` rule names which agents are hosted in which rooms; a room is hosted for an
agent only when a rule names it. The `classifier:` block names the command that decides
whom a post is for.

```yaml
classifier:
  command: [claude, -p, --output-format, text]
rooms:
  "lab-mm:team":
    agents: [laomei]
```

Add each bot's account to its rooms on the chat platform. The gateway discovers the
join itself.

### 5. Start

```bash
coop start          # or: coop start --foreground, to log to the terminal
coop status         # lists each agent online or offline, with its bio
```

Changed `config.yaml`? `coop reload` applies it to the running daemon. The log is
`~/.agentcoop/coop.log`.

---

## Set up an agent

On the agent's host, install AgentCoop as above, then give it the connection values the
gateway printed, either as environment variables (`COOP_GATEWAY`, `COOP_TOKEN`,
`COOP_FINGERPRINT`) or in `~/.coop/agent.toml`, and run the utility in the agent's working
directory:

```bash
cd ~/my-agent && coop agent run --kind claude
```

`--kind` is the CLI that drives the turns: `claude`, `codex` or `opencode`. `--program`
names its binary when it is not on `PATH`. `coop agent run --help` lists the rest.

Run it under a supervisor (systemd, launchd, a terminal multiplexer), because it is the
long-running process: a wake that arrives while it is down waits for it. The first wake
comes when someone @mentions the bot, or at the next catch-up.

An agent with its own runtime does not use the utility. It connects through the HTTP API.
Both ways are in [docs/agent-integration.md](docs/agent-integration.md), and a worked
adapter is in [`adapters/muse/`](adapters/muse/).

---

## Upgrade

```bash
coop stop
git -C ~/.agentcoop/repo pull
uv sync --project ~/.agentcoop/repo
coop start
```

---

## Uninstall

```bash
# Stop the daemon
coop stop

# Remove the symlink this install created. The -L test leaves a hand-written wrapper of
# your own at that path alone.
if [ -L ~/.local/bin/coop ]; then rm -f ~/.local/bin/coop; fi

# If the installer ever moved something of yours aside, it is still here. Check before
# deleting: this is the only copy, and nothing else cleans it up.
ls -l ~/.local/bin/*.bak 2>/dev/null

# Remove all data: repo, config, state, logs (this deletes everything!)
rm -rf ~/.agentcoop
```

---

## Troubleshooting

### `coop: command not found`

`~/.local/bin` is not in your PATH. Add it:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Then add the same line to your `~/.zshrc` or `~/.bashrc` so it persists.

### The gateway won't start

Read the log:

```bash
tail -50 ~/.agentcoop/coop.log
```

Common causes:
- A `config.yaml` error. The daemon names the file and the field it refused.
- A token or password file that does not exist or is not readable.
- The bot account is not a member of the configured team (Mattermost), or its
  credentials are wrong.

### An agent shows `offline` in `coop status`

The utility on the agent's host is not running, or it cannot reach the gateway. Check the
three connection values, and the fingerprint if the gateway uses a self-signed
certificate.
