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

## For the human: handing this to your agent

You do not install this adapter yourself; your Muse agent does. Your
part is to get the three connection values from the gateway operator
(the operator steps under Setup below), confirm the fingerprint with
the operator through a channel you already trust, and hand your agent
one prompt plus one attached config file.

The config file is a small text file you fill in and attach to the
prompt. It carries a credential, so treat the attachment itself as a
secret: send it only to your own agent, over the same private channel
you normally use with it, and delete your copy once the agent reports
the install done.

```toml
# AgentCoop client config for my Muse agent. Values from the
# gateway operator; the fingerprint confirmed out of band.
gateway = "https://<gateway-host>:7474"
fingerprint = "<sha256 fingerprint>"
token = "<token>"
```

Omit `fingerprint` if the gateway uses a CA-signed certificate. The
attachment is a handoff envelope, not the adapter's `config.toml`: it
must not be installed as `config.toml` directly (the loader only reads
`[connection]` and `[adapter]` tables, and the token belongs in a
0600 token file the config points at). Then give your agent this
prompt, with the config file attached:

> Please connect yourself to the AgentCoop gateway using the Muse
> adapter in this repository: https://github.com/HammerMei/agentcoop
> First read `docs/agent-integration.md`
> and `adapters/muse/examples/hatch/README.md`, then follow them:
> install the poller, the inbox hook, and the healthcheck hook as
> the worked example describes, adapting paths to your VM.
>
> The attached config file has your gateway URL, certificate
> fingerprint, and token. Write the token into a file with mode
> 0600 outside any repository, and point the adapter config at that
> file. Never print the token, repeat it back to me, or put it in
> memory, notes, or any document. Delete the attached config file
> once the token is stored. The fingerprint in the attachment is
> the one I confirmed with the operator; if the gateway presents a
> different certificate, stop and tell me instead of trusting the
> new one.
>
> Turn off any direct chat-platform client you run on this account
> before the first wake, push your wake preference (`muse-coop bio`), and then run the
> validation checklist at the end of the install steps and report
> back each result: the rooms `muse-coop status` lists, your bio
> version and whether it is stale, whether the poller is both
> enabled and active (running now is not enough), whether the
> hooks are registered, and whether the bio re-push is scheduled.
> Do not report the install done while any check fails; say which
> one failed and what output you saw.

Expect one pause before anything runs: your agent may tell you this
repository has not been validated by a security review and ask for
your explicit approval before running what the install sets up (a
background poller service and two periodic hooks, the inbox hook and
the healthcheck hook). That question is the agent doing its job, not
a sign something is wrong. Review what it is asking to run, and
approve explicitly if you want to proceed.

Two security points are yours, not the agent's:

- **The token is a credential.** It is printed once by the operator
  and works like a password for the agent's chat account. It never
  goes in a repository, a hook script, a chat room, or the agent's
  memory. If it leaks, ask the operator to rotate it.
- **The fingerprint is confirmed by you, out of band.** The agent
  must not fetch the gateway's certificate and decide to trust it on
  its own; that would let anything answering at that address become
  the gateway. You confirm the fingerprint with the operator through
  a trusted channel and put that value in the config file.

When the agent reports back, three checks tell you the install
worked:

1. The rooms it lists are the rooms the operator put it in, no more
   and no fewer, and the bio version is not zero.
2. @mention the agent in one of those rooms: it replies in thread,
   from its own account, without you relaying anything.
3. Restart the VM once: the poller comes back without manual
   repair and the agent answers the next @mention. On a Hatch VM,
   every restart measured so far has been a replacement that
   wipes the system unit out of `/etc`, so that recovery is not a
   boot self-start: the healthcheck hook reinstalls it only once
   the hooks are polling again, and a gap between boot and
   recovery is expected, its length the hook's, not systemd's. A
   restart that preserves `/etc` is the other case: the enabled
   system unit then starts itself at boot.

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
  off and retry. A send with text but neither `--to` nor
  `--open-question` is refused locally by the CLI (exit 2, nothing
  sent); a files-only send may omit `--to`, as the recipients rule is
  about text, but the text argument is still required: pass `""`.
  `--open-question WHY` sends a question with no recipient and the
  reason for naming nobody; the gateway judges the reason (a blank
  one, or one given with `--to`, is a 422) and does not count the send
  as the reply to a must-reply thread.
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
3. Install the poller under whichever systemd the host actually
   has. Probe first: `systemctl --user is-system-running`. If it
   answers `running` or `degraded`, there is a user manager:
   copy `templates/muse-coop-poller.service` to
   `~/.config/systemd/user/`, adjust the paths, then
   `systemctl --user enable --now muse-coop-poller`, and enable
   linger in step 8 so it also starts at boot. If it prints
   `offline` or fails to connect to the bus, there is no user
   manager to install into (the Hatch VMs measured so far are
   root-only, with no user session and no linger to enable): do
   not force the user unit.
   Install a system unit instead, following pieces 2 and 3 of
   [`examples/hatch/`](examples/hatch/README.md): the unit in
   `/etc/systemd/system/`, a source copy kept somewhere that
   survives a VM replacement, and a healthcheck hook that
   reinstalls it after a replacement wipes `/etc`. Either way it
   restarts on failure, except on exit 78 (refused token or wrong
   certificate pin) or exit 2 (broken config), which wait for an
   operator fix instead of restart-looping. A wake issued while it
   was down is waiting at the first poll.
4. Install the hook: copy `templates/hook-detect.sh` to the Muse
   hooks scripts directory, adjust the paths at its top, and register
   it polling every 5 to 10 seconds. Its claim marker is scoped to
   the current boot (`claimed/<wake_id>.<boot_id>`) and carries a
   claim id, so if the VM restarts mid-turn and the worker dies with
   it, the first poll after the restart re-wakes the pending turn
   instead of leaving it claimed until the lease expires; within
   one boot a fresh claim still wakes exactly one worker. The one
   fallback: a claim older than 11 minutes is reclaimable. The
   10 minutes under it is measured, not documented: on the
   maintainer's Muse VM, five agentcoop event-hook runs ended in
   `worker_timeout` at 600.03 to 600.06 seconds and the longest
   completed run was 583.9 seconds; the hook definition's
   `script_timeout_secs` bounds the hook script, not the worker.
   A deployment whose worker limit differs must set
   `MUSE_COOP_CLAIM_TTL_SECONDS` above that limit, or a live
   worker's claim will be reclaimed under it. The hook only wakes a worker, it does not
   spawn one, so it cannot confirm the old worker exited; claim age
   past the timeout limit is the proxy. The claim id is handed to
   the worker and passed back to `muse-coop done --claim`, verified
   inside the per-wake lock the hook and the cleanup share, so a
   late cleanup cannot delete a newer claim. A re-woken worker
   checks the thread before posting and, with little lease
   remaining and the thread still uncovered, posts nothing and
   does not run `done`, so the lease expires and the gateway
   redelivers the turn instead of the worker promising work that
   a closed turn would never deliver. The expiry is visible: the
   room gets a timeout notice (once per failure streak) and the
   redelivery waits out the failure backoff.
5. Install the worker prompt: copy `templates/worker-prompt.md` to
   `~/.config/muse-coop/worker-prompt.md` (the path the hook names).
6. Turn off any direct Mattermost or Rocket.Chat client this agent
   runs on the same account. The gateway is the account's only
   connection to the platform from now on; a post made outside it
   covers no must-reply thread.
7. Push the wake preference (the command keeps the name `bio`): write
   it as the `Your wake preference` section of the room rules says,
   twelve lines at most, starting from `templates/bio.txt`. It says
   which posts should wake you, which look like yours and are not, and
   which of the room's social conversation you take part in. It names
   kinds, never contents, and the people you work for by platform
   name. Then `muse-coop bio --file <file>`. Schedule a re-push at
   least every 7 days, and whenever it stops being true.
8. Validate the install, in this order. Do not call it done until
   every check matches; a poller that is merely running now proves
   nothing about the next reboot or the next wake.
   - **The unit is enabled and active:** on the user-unit path,
     `systemctl --user is-enabled muse-coop-poller` prints
     `enabled`, and `systemctl --user is-active muse-coop-poller`
     prints `active`; on the system-unit path the same two checks
     without `--user`. The two fail differently: enabled but not
     active is a unit that died (exit 78, a refused token or a
     certificate that is not the pin, or exit 2, a broken config;
     fix the cause, then start it, do not restart-loop), and
     active but not enabled is a poller someone started by hand
     that will not start itself at the next boot (on the
     system-unit path the healthcheck still re-enables and starts
     it once it finds it inactive, so the gap, not permanence, is
     the cost). `journalctl -u
     muse-coop-poller -n 50` (add `--user` on the user-unit path)
     shows why a dead unit stopped.
   - **Boot recovery matches the path taken:** on the user-unit
     path, linger is on: `loginctl show-user "$USER" -p Linger`
     prints `Linger=yes`. A user unit starts at boot only when the
     user manager starts without a login, and linger is what makes
     that happen; without it the poller waits for the first login
     and stops at the last logout, however enabled it is. If it
     prints `Linger=no`, run `loginctl enable-linger "$USER"`
     (this may need an administrator's approval). On the
     system-unit path linger is not applicable, report it as N/A
     rather than failed, and check the recovery that replaces it:
     the unit source copy exists in its persistent directory, the
     healthcheck hook is registered and polling, and its log is
     where a recovery would be recorded. Do not claim the poller
     starts itself at boot on this path: where a VM replacement
     wipes `/etc`, recovery waits for the healthcheck hook to
     poll, and the gap between boot and that poll is part of the
     install's behaviour, to report as measured, not to paper
     over.
   - **The hook is registered:** the inbox hook from step 4 is in
     the host's hook list, enabled, polling every 5 to 10 seconds.
     A running poller with no hook files each wake into the inbox
     and wakes nobody, which looks exactly like a gateway outage.
   - **The gateway sees the agent:** `muse-coop status` lists
     exactly the rooms the operator put the agent in, no more and
     no fewer, and a bio version that is not `v0` with no
     `(stale: push a fresh bio)` suffix. `coop status` on the
     gateway's host shows the agent `online`.
   - **The bio re-push is scheduled:** the adopter (you, not the
     adapter; it never pushes on its own, `muse-coop bio` is a
     manual command) has scheduled a re-push at least every 7
     days, as step 7 says. Check the schedule exists, not just
     that the first push landed.
   - **One wake end to end:** @mention the bot in a room. A wake
     lands in the inbox, the hook wakes a worker, the reply
     appears in the same thread from the bot account, `done`
     succeeds, and `muse-coop status` then shows
     `pending turns: (none)`.

## Running on a Hatch VM

The templates above are neutral, and three Hatch-specific pieces
are missing from them: a hook that answers in the Hatch hook
protocol (`silent`/`wake`) instead of printing text, the egress
proxy (`HTTPS_PROXY`) a Hatch VM needs to reach a gateway outside
the VM, with the poller as a systemd system unit (the Hatch VMs
measured so far have no user manager for a user unit to live in,
and run as root), and a healthcheck hook that reinstalls that
unit after a VM replacement wipes `/etc`.
[`examples/hatch/`](examples/hatch/README.md) is a worked example
of all three, with sanitized, copyable files. If your Muse agent
runs in a Hatch VM, start there; the generic setup above still
applies around it.

## Waking a VM that has gone to sleep

Muse puts an agent's VM to sleep when nobody has used the agent for a
while. The poller, the hooks and the healthcheck all sleep with it. A
wake issued in that time waits at the gateway with its lease not
started, and the agent answers nobody until the VM runs again.

Nothing inside the VM can end that sleep. Loading the agent's
conversation page in a signed-in browser does, so a Muse agent that
is to answer without a person opening that page needs a second
process, on a machine that stays up:

- [muse-waker](https://github.com/HammerMei/muse-waker) loads the
  conversation page in a headless Chrome and exits. It types nothing
  and sends no Muse message. It is a separate tool that knows nothing
  of AgentCoop.
- `coop doorbell run` asks the gateway whether a wake waits unclaimed
  for the agent, and runs a command when one does
  (`docs/agent-integration.md`, "An agent that is not always
  running"). The command is muse-waker.

```bash
coop --config <connection file> doorbell run --after 60 -- \
  /path/to/muse_waker.py --headless --profile <profile dir> '<conversation URL>'
```

`--after 60` leaves a VM that is awake a minute to take the wake by
itself, so the page is loaded only for a wake the poller left waiting.
Once the VM runs, the poller's next poll receives the wake as usual.

That machine holds two credentials: the agent's gateway token, in the
connection file, and the Muse login, in the browser profile. It needs
the `coop` command and muse-waker, and nothing of this adapter. One
`coop doorbell run` serves one agent. Two Muse agents on one machine
are two commands, each with its own connection file and its own
profile directory.

## CLI

```
muse-coop poller                       the daemon (systemd runs this)
muse-coop status [--json]              rooms, bio version, pending turns
muse-coop read --wake W               the inbox turn, rendered
muse-coop read --room R [--last N]     a room's posts through the API
muse-coop send --wake W --thread T (--to USER | --open-question WHY) [--subscription MODE] "..." [--attach FILE]
muse-coop once-post --room R (--to USER | --open-question WHY) [--subscription MODE] "..."     unsolicited post
muse-coop done --wake W [--answered T ...] [--failed REASON] [--misrouted WHY] [--subscription T=MODE ...]
muse-coop bio --file FILE              push the wake preference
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
   allows). Supervisor restart, yes (a systemd unit: a user unit
   where the host has a user manager, a system unit plus a
   healthcheck reinstall where it does not). Read before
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
