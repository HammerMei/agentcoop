# Muse adapter on a Hatch VM: a worked example

The generic templates in `../../templates/` are deliberately neutral:
a hook detector that prints text, a systemd user unit, no proxy. A
Muse agent running in a Hatch VM needs three more pieces before the
setup in `../../README.md` actually wakes it, and those pieces are
Hatch-specific, so they live here as an example to copy and adjust
rather than in the generic templates. This is the shape of a setup
that runs live, with names, paths and prompts replaced by
placeholders. Nothing here carries a secret: the token stays in the
0600 file the config names, and the gateway address and fingerprint
stay in the config file outside the repository.

Replace every `<...>` placeholder and every example path with your
own before installing. The paths below assume the adapter was copied
to `~/agentcoop/adapters/muse`, the config lives at
`~/.config/muse-coop/config.toml`, the state directory is
`~/.muse-coop`, and the poller support files (unit source, logs,
wrapper, healthcheck) live in `~/workspace/agentcoop-poller/`, a
directory that survives a VM replacement. Keep the unit source and
the logs somewhere persistent like that; piece 3 depends on it.

## 1. The hook that really wakes a worker

`templates/hook-detect.sh` only echoes text, which wakes nobody. On
Hatch, a hook script sources `$HATCH_HOOK_RUNTIME` and answers
`silent` or `wake`, and a hook definition JSON carries the poll
interval and the prompt the woken worker receives:

- `agentcoop-inbox.sh`: the detector. Same inbox and boot-scoped
  atomic claim as the generic template, answered in the Hatch hook
  protocol: it claims one pending turn and wakes a worker with the
  `wake_id`, inbox path, `claim_id` and a `recovered` flag in the
  payload, or stays silent when there is nothing unclaimed. The
  claim is scoped to the current boot
  (`claimed/<wake_id>.<boot_id>`), so a VM restart mid-turn
  re-wakes the turn on the first poll of the new boot instead of
  leaving it claimed by a dead worker until the lease expires; a
  pre-upgrade unscoped claim from this boot still blocks while
  fresh, one from before the boot is stale. A claim older than
  11 minutes is reclaimable as a fallback. The 10 minutes under
  it is measured, not documented: on the maintainer's Muse VM,
  five agentcoop event-hook runs ended in `worker_timeout` at
  600.03 to 600.06 seconds and the longest completed run was
  583.9 seconds; the hook definition's `script_timeout_secs`
  bounds the hook script, not the worker. A deployment whose
  worker limit differs must set `MUSE_COOP_CLAIM_TTL_SECONDS`
  above that limit, or a live worker's claim will be reclaimed
  under it. The hook only wakes a worker, it does not spawn one, so
  it cannot confirm the old worker exited; claim age past the
  timeout limit is the proxy. The worker passes the claim id back
  to `muse-coop done --claim`, verified inside the per-wake lock
  the hook and the cleanup share, so a late cleanup cannot delete
  a newer claim. It carries no secrets and makes no network calls.
- `agentcoop-inbox.json`: the hook definition: poll every 10
  seconds, and a prompt that names the worker prompt file
  (`~/.config/muse-coop/worker-prompt.md`, from
  `../../templates/worker-prompt.md`) and the `muse-coop` wrapper
  path from piece 2. Replace the agent name and the paths with
  your own.

Install the script under `~/hooks/scripts/` and the definition
under `~/hooks/definitions/` (or wherever your Hatch host keeps
them), keeping the filename the definition's `script_path` names.

## 2. The egress proxy and a system unit

A Hatch VM reaches the public internet through an egress proxy, so
a gateway outside the VM is reachable only with `HTTPS_PROXY` set,
for the API calls and for the certificate-pin fetch alike. Without
it the poller cannot reach the gateway at all, which looks like a
gateway outage. This example needs an adapter version that fetches
the pinned certificate through `HTTPS_PROXY`; an older version
fetches it directly and the pin check fails behind the proxy. Two
places need it, because the poller and the worker are different
processes:

- `muse-coop`: a wrapper the worker calls for `send`, `done`,
  `status` and the rest. It sets `HTTPS_PROXY` (here
  `http://hatch-egress-proxy:3128`; use the general egress proxy
  your host documents) and execs the adapter. Point the worker
  prompt and the hook definition at this wrapper, not at the
  adapter directly, or the worker's replies fail while the poller
  looks healthy.
- `muse-coop-poller.service`: the poller as a systemd **system**
  unit with the same proxy in its `Environment=`, where the generic
  template is a user unit without one. This is not only about the
  proxy: the Hatch VMs measured so far have no user manager
  (`systemctl --user` cannot connect to a bus, there is no user
  session and no linger to enable) and run as root, so the generic
  user unit has nowhere to install. A system unit does not depend
  on a user session or linger settings; the price is that it lives
  in `/etc/systemd/system/`, which is piece 3. Replace the user,
  home directory and paths with the account that actually owns the
  files (`User=root` with an explicit `HOME=` where root is that
  account; do not invent a named user the host does not have),
  then install it there and
  `systemctl enable --now muse-coop-poller`. It keeps the generic
  template's `RestartPreventExitStatus=2 78`: a broken config, a
  refused token or a certificate that is not the pin waits for an
  operator fix instead of restart-looping.

If your gateway is on the same host or reachable without a proxy,
skip the proxy in both places, but keep the system unit and the
healthcheck: which unit the host can run is decided by whether it
has a user manager, not by whether the gateway needs a proxy.

## 3. The healthcheck that reinstalls the unit

A Hatch VM replacement wipes `/etc`, system unit included, and a
dead poller is silent: wakes wait in the gateway and nobody is
woken. Two files close that hole:

- `healthcheck.sh`: idempotent recovery: if the poller unit is
  not active, copy it back into `/etc/systemd/system/` from the
  persistent source copy, reload, enable, start, and log what
  happened. Safe to run repeatedly; it exits at once, printing
  nothing, when the poller is healthy. Because a successful
  recovery is silent on stdout, judge it by the log's last
  recovery timestamp, not by output. Two prerequisites: it must
  run as root, or as a plain user with passwordless sudo for the
  `cp` and `systemctl` calls, because copying into
  `/etc/systemd/system/` and starting a system unit need it;
  passwordless sudo only permits an explicit privileged
  invocation, so the recovery elevates itself with `sudo -n` when
  it is not already root, and with neither it fails silently with
  the failure only in the log. One exit it does not recover from:
  if the poller exited 2 (broken config) or 78 (refused token or
  wrong pin), it logs and leaves the unit down for an operator
  fix, because
  `RestartPreventExitStatus` stops systemd restarting it but not a
  manual start, and starting it every poll would recreate the
  restart loop; the hook below still wakes the agent. Otherwise,
  before the start it runs `systemctl reset-failed`,
  because the unit's `StartLimitBurst=5` can leave it in
  start-limit-hit after repeated failures in the start-limit
  window (for example at boot, before the network is up), where a
  plain `systemctl start` is refused.
- `muse-coop-healthcheck.sh` plus `muse-coop-healthcheck.json`:
  a Hatch hook polling every 120 seconds that runs the recovery,
  and wakes the agent only if the poller is still down afterwards,
  at most once per cooldown (30 minutes here). The prompt tells
  the woken agent what to check and not to restart-loop on exit
  78 (a refused token or a certificate that is not the pin).
  Install them next to the inbox hook from piece 1. It needs `jq`
  on PATH for its cooldown state file.

## Putting it together

1. Follow `../../README.md`: operator steps, then Muse steps 1, 2,
   5 and 6 (copy the adapter, write the config and token, install
   the worker prompt, turn off any direct platform client). Hold
   Muse step 7, the bio push, for step 2 below: the generic
   launcher Muse step 1 puts on PATH sets no proxy, so on a fresh
   VM it cannot reach an external gateway, and the agent would
   enter the classifier with no profile (`coop status` shows the
   bio as never pushed).
2. Install the wrapper from piece 2 and name it in the worker
   prompt and the hook definition wherever they say `muse-coop`.
   Then do Muse step 7 through the wrapper: push the bio with the
   proxy set, not through the generic launcher.
3. In place of Muse step 3, install the system unit from piece 2,
   keeping a source copy in the persistent poller directory.
4. In place of Muse step 4, install the inbox hook from piece 1.
5. Install the healthcheck hook from piece 3.
6. Validate as in Muse step 8, with the Hatch substitutions
   below. Do not call the install done until every check matches.
   - **The system unit is enabled and active:**
     `systemctl is-enabled muse-coop-poller` prints `enabled`,
     and `systemctl is-active muse-coop-poller` prints `active`
     (no `--user`; this example's unit is a system unit, so the
     linger check is N/A: report it that way, not as a failure,
     and do not try to enable linger on a host with no user
     manager). Enabled but not active is a unit that died, for
     example on exit 78 or 2; active but not enabled is a poller
     that will not start itself at the next boot, though the
     healthcheck re-enables and starts it once it finds it
     inactive. Neither check says anything about
     the next VM replacement, which wipes `/etc` enabled or not:
     that is the healthcheck's job, checked next. `journalctl -u
     muse-coop-poller -n 50` shows why a dead unit stopped.
   - **The healthcheck recovery is armed:** the unit source copy
     sits in the persistent poller directory, identical to the
     installed unit, and `healthcheck.log` in that directory is
     where a recovery records itself (a successful recovery is
     silent on stdout, so the log's last recovery timestamp is
     the evidence, never the output).
   - **Both hooks are registered:** `agentcoop-inbox` (polling
     every 10 seconds) and `muse-coop-healthcheck` (every 120
     seconds) are in the host's hook list and enabled. A running
     poller with no inbox hook wakes nobody, and no healthcheck
     hook means a VM replacement silently takes the poller with
     it.
   - **The gateway sees the agent:** `muse-coop status` through
     the wrapper lists exactly the expected rooms and a bio
     version that is not `v0` with no `(stale: push a fresh bio)`
     suffix, and the gateway shows the agent online. The adopter
     has also scheduled the bio re-push at least every 7 days;
     the adapter never pushes on its own.
   - **One wake end to end:** an @mention wakes a worker, the
     reply lands in the same thread from the bot account, `done`
     succeeds, and `muse-coop status` through the wrapper then
     shows `pending turns: (none)`.
   - **It survives a restart:** restart the VM once if you can.
     Every Hatch restart measured so far has been a replacement
     that wipes the unit out of `/etc`, so this is a healthcheck
     recovery, not a boot self-start: nothing starts the poller
     at boot, and it returns only when the healthcheck hook next
     polls and reinstalls the unit. (A restart that preserves
     `/etc` would instead boot-start the enabled unit; that case
     has not been observed on Hatch.) Expect a gap
     between boot and recovery, sized by when the hooks start
     polling plus the healthcheck's 120-second interval, and
     report the gap as measured rather than claiming the poller
     came back at boot. The recovery is recorded in
     `healthcheck.log`; judge it by that log's last recovery
     timestamp, not by stdout, which a successful recovery leaves
     silent. Re-run the is-enabled and is-active checks after the
     restart, and answer one more @mention without manual repair.
     A poller that is active now but has never survived a restart
     is not yet validated.
