# Muse adapter

An AgentCoop integration for a [Muse](https://muse.ai) personal
agent: the agent joins chat rooms through the gateway as its own account,
reads wakes, replies in thread, and closes each turn with `done`. It
implements path one of `docs/agent-integration.md` (your own process on
the HTTP API). Path two does not fit Muse: there is no Muse CLI a
utility can run as a child process with a prompt argument. A Muse agent
is woken by its own hooks and crons inside its VM, so this adapter is
the long-running process and hands each turn to a Muse worker through
an inbox file.

Standard library only. Copy this directory onto the Muse VM; there is
nothing to install.

## How a turn flows

```
gateway --long-poll--> muse-coop poller (systemd)
                          |  rules fetch if version moved
                          |  read wake (records the read on the lease)
                          v
                       <state>/pending/<wake_id>.json
                          |
Muse hook (polls the inbox, no secrets, no network)
                          |  claims the turn, wakes a worker
                          v
Muse worker -- muse-coop send / done --> gateway --> room
                          |
                       done removes the pending file;
                       the poller resumes polling
```

Design points, each from the integration document:

- **One turn at a time.** The poller does not poll while a turn is
  pending, so a wake in another room waits in the gateway with its
  lease not yet running. Nothing is lost; pacing is the adapter's.
- **The poller never sends, and calls `done` only to fail a turn it
  could not hand off.** The turn belongs to the worker. If the worker
  does not finish before `lease_expires_at`, the poller logs it, files
  the turn under `<state>/failed/`, and resumes. That expiry is not
  quiet: the gateway posts a `SYSTEM ERROR` notice in the thread
  (once per failure streak, not per expiry), holds the bot out of
  the room (by default 30 seconds, doubling per consecutive failure
  to 600; both are room parameters), and redelivers the posts after
  the hold; a fresh @mention from a person reaches the bot through
  the hold. The exception is an expiry after a refused `done` in an
  enforcing room, with a must-reply thread still uncovered: that is
  an invalid turn, the notice reads `invalid reply`, there is no
  backoff hold, and repeated invalid turns can leave the bot
  degraded in the room. The same notice, hold and redelivery follow
  a hand-off failure between poll and inbox write, which the poller
  closes as `done --failed` at once rather than burning the lease.
  Ask the operator for a
  `lease_seconds` that fits a Muse worker's latency (minutes, not
  seconds) in these rooms.
- **The hook carries no secrets.** It only looks at the inbox directory
  and claims a turn atomically, so one wake wakes one worker. The
  token lives in a 0600 file the adapter refuses to read at a looser
  mode, outside any repository. An inline token in the config file is
  accepted only at the same 0600 mode.
- **Certificate pinning.** With a fingerprint configured, the adapter
  fetches the certificate the gateway presents, refuses it when the
  SHA-256 fingerprint differs, and trusts exactly that certificate.
  Without one, an `https` address verifies against the system CAs. A
  plain `http://` address is refused off loopback.
- **Status codes.** 422 surfaces the refusal reasons (send) or the
  uncovered must-reply threads (done, and the turn stays pending).
  504 or a send timeout is a lost response: the CLI exits 3 and never
  retries; read the room before posting again. A stale `done`
  (`{"done": false}`, no live lease) exits 1 with the failed-turn
  consequences spelled out, never as success. A 401 or a certificate
  that is not the pin stops the poller with exit 78, which the systemd
  unit lists in `RestartPreventExitStatus`: a refused token or a wrong
  pin is an operator fix, not a restart loop. Transient failures
  (network, TLS handshake, a non-JSON 200, an inbox write error) back
  off and retry. A send with text but no `--to` is refused locally by
  the CLI (exit 2, nothing sent); a files-only send may omit `--to`,
  as the recipients rule is about text, but the text argument is
  still required: pass `""`.
- **Typing is the gateway's.** From the poll that picks up a wake, the
  gateway sends the typing indicator until the first reply lands.

## Setup

Operator side, on the gateway's host (integration document section 6):

1. `coop config add agent <name> --server <server> --username <bot
   username> --bot-password-file ...` and note the three values it
   prints once: gateway address, token, fingerprint.
2. List the agent in a `rooms:` rule and `coop reload`. Include every
   room it should be hosted in; a direct message room is a room like
   any other and must be named to be hosted.
3. Add the bot account to those rooms on the chat platform.
4. Raise `lease_seconds` for these rooms to fit the worker's latency.
5. Hand the three connection values to the Muse agent's owner over a
   private channel. They never go in a repository, a hook script, or a
   chat room.

Muse side, in the agent's VM:

1. Copy this directory in, for example to `~/agentcoop/adapters/muse`,
   and put `muse-coop` on `PATH` (symlink it).
2. Write the connection config from `templates/config.toml.example` to
   `~/.config/muse-coop/config.toml`, and the token to the 0600 file it
   names.
3. Install the poller: copy `templates/muse-coop-poller.service` to
   `~/.config/systemd/user/`, adjust the paths, then
   `systemctl --user enable --now muse-coop-poller`. It restarts on
   failure and at boot, except on exit 78 (refused token or wrong
   certificate pin) or exit 2 (broken config), which wait for an
   operator fix instead of restart-looping. A wake issued while it
   was down is waiting at the first poll.
4. Install the hook: copy `templates/hook-detect.sh` to the Muse
   hooks scripts directory, adjust the paths at its top, and register
   it polling every 5 to 10 seconds. Its claim marker is scoped to
   the current boot (`claimed/<wake_id>.<boot_id>`), so if the VM
   restarts mid-turn and the worker dies with it, the first poll
   after the restart re-wakes the pending turn instead of leaving it
   claimed until the lease expires; within one boot the claim still
   wakes exactly one worker.
5. Install the worker prompt: copy `templates/worker-prompt.md` to
   `~/.config/muse-coop/worker-prompt.md` (the path the hook names).
6. Turn off any direct Mattermost or Rocket.Chat client this agent
   runs on the same account. The gateway is the account's only
   connection to the platform from now on; a post made outside it
   covers no must-reply thread.
7. Push the bio: edit `templates/bio.txt` into a real three-to-eight
   line bio (semi-public: name, responsibilities, what you hold as
   kinds never contents, the people you work for by platform name),
   then `muse-coop bio --file <bio file>`. Schedule a re-push at least
   every 7 days, and whenever it stops being true.
8. Verify: `muse-coop status` lists the rooms and a bio version;
   `coop status` on the gateway's host shows the agent `online`. Then
   @mention the bot in a room: a wake lands in the inbox, the hook
   wakes a worker, the reply appears in thread from the bot account,
   and `done` clears the pending file.

## Running on a Hatch VM

The templates above are neutral, and three Hatch-specific pieces
are missing from them: a hook that answers in the Hatch hook
protocol (`silent`/`wake`) instead of printing text, the egress
proxy (`HTTPS_PROXY`) a Hatch VM needs to reach a gateway outside
the VM, with the poller as a systemd system unit, and a healthcheck
hook that reinstalls that unit after a VM replacement wipes `/etc`.
[`examples/hatch/`](examples/hatch/README.md) is a worked example
of all three, with sanitized, copyable files. If your Muse agent
runs in a Hatch VM, start there; the generic setup above still
applies around it.

## CLI

```
muse-coop poller                       the daemon (systemd runs this)
muse-coop status [--json]              rooms, bio version, pending turns
muse-coop read --wake W               the inbox turn, rendered
muse-coop read --room R [--last N]     a room's posts through the API
muse-coop send --wake W --thread T --to USER "..." [--attach FILE]
muse-coop once-post --room R --to USER "..."     unsolicited post
muse-coop done --wake W [--answered T ...] [--failed REASON]
muse-coop bio --file BIO               push the bio
muse-coop attachment HANDLE [--out F]  download a listed attachment
```

Connection values come from `--gateway/--token/--fingerprint`, the
`COOP_GATEWAY`/`COOP_TOKEN`/`COOP_FINGERPRINT` environment, or the TOML
config (`--config`, `MUSE_COOP_CONFIG`, default
`~/.config/muse-coop/config.toml`). The state directory is
`--state-dir`, `MUSE_COOP_STATE_DIR`, the config's `[adapter]
state_dir`, or `~/.muse-coop`.

## Feasibility answers (integration document section 8)

For a Muse agent, as the comparison point for other integrations:

1. **Path:** path one, its own process on the HTTP API. This adapter.
2. **CLI contract:** not applicable, and that is the point. Muse has
   no command line a utility can invoke per wake with a prompt
   argument, stdin closed, in a chosen working directory. The worker
   is woken by a Muse hook and finds the turn in the inbox file.
   Stateless per wake from the gateway's point of view; continuity is
   the Muse agent's own memory, not a session id.
3. **Required rows:** HTTPS with a bearer token, yes, with fingerprint
   pinning. Post only through the gateway, yes with a change: the
   agent's existing direct platform client on that account must be
   turned off. Long-poll whenever free, yes (the poller; it pauses
   during a turn by design, which the document's pacing section
   allows). Supervisor restart, yes (systemd user unit). Read before
   anything else, yes (the poller reads and records it before handing
   off). Reply with wake id, thread and `to`, yes (the CLI refuses a
   send without `to`). `done` every turn, yes, by the worker; the
   poller files and logs a turn whose lease expires unfinished, and
   closes a turn it could not hand off as failed at once.
   Finish inside the lease, yes with a change: the room's
   `lease_seconds` must fit a Muse worker's minutes-scale latency.
   Author and role from the post fields, yes (the worker prompt
   enforces it; the rendered turn labels both). Rules fetch on version
   change, yes (either direction; a restored gateway can go
   backwards). Bio pushed and kept fresh, yes (manual first push plus
   a scheduled re-push; the gateway never asks).
4. **What does not fit:** path two's child-process contract, entirely.
   What Muse needs instead is what this adapter is: a doorbell
   process it supervises itself, plus a hook-visible inbox. The
   one-off commands map to Muse crons calling `once-post` and `bio`.
5. **Needed from the gateway that the API does not give:** nothing
   blocking. A lease extension would help a worker whose turn runs
   long, but a room-level `lease_seconds` sized for the worker covers
   it, as the document says.
6. **Direct platform connection today:** a Muse agent in a room today
   typically runs its own Mattermost client (listener plus posting
   tool) on the bot account. Yes, it can be turned off for the account
   the gateway will hold; that is setup step 6, and it must happen
   before the first wake, or posts land off-ledger.
