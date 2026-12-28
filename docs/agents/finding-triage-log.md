# Finding triage — log

Step 6 of the `finding-triage` skill: the five quantities and the verdict for every
finding decided, the one least sure of as a range, and every control result,
convergence and escalation. Entries are marked **settled** once their outcome is
observed — the drop that bit or did not, the fix that saved what it promised or did not.
Settled entries are the only legitimate source of a control finding for a blind second
rater; until one exists, every round runs without a control and says so.

Constants and anchors: `finding-triage.md` in this directory.

## Revisit ledger

Every DROP and FILE, with the observation that would prove it wrong and the date it
settles (twelve months, per `finding-triage.md` § *Revisit window*). Sweep quarterly:
grep the reversal column against issues, `gateway.log` and the tree; an entry whose
observation appeared is `bit`, one whose date has passed is `held`. `silent` entries
settle `held (unobservable)`. Rows marked *untrue* or *stale* in their round made no rate
claim and are not listed. The table is derived from the outcome cells of the round
tables below — every `**DROP`/`**FILE` there has a row here; a hand backfill on
2026-10-07 missed two and mis-copied one (PR #196 round 1), so re-derive, do not patch.

| decided | finding | verdict | reversal — what would prove it wrong | revisit | status |
|---|---|---|---|---|---|
| 2026-09-14 | #166 r1 F1 — concurrent `resume`/`reset` on a still-broken agent queue a second ~40 s attempt | DROP | a `_recover_agent` attempt logged within 60 s of a failed one for the same agent, or an operator reporting a verb that waited on a prior attempt | 2027-09-14 | open |
| 2026-09-14 | #167 r1 F3 — a pure `{"*": "deny"}` plugin copy re-introduces `ask` on bash | DROP (`cannot-occur`) | any hook sees a bash call under a pure-deny permissions file | 2027-09-14 | open |
| 2026-09-23 | #181 r6 F1 — relative `working_directory` validated in a scratch dir when the config dir is absent | DROP | a bootstrap into an absent config dir with a relative `working_directory` where `validate` passes and the applied config resolves elsewhere (issue or log) | 2027-09-23 | open |
| 2026-09-23 | #181 r8 F1 — `_has_cycle` and the raw render are exponential on a doubling *acyclic* alias graph | DROP (scored, 0.003–0.1/yr) | an issue or report of `config show --raw`, `redact` or `_has_cycle` taking seconds or exhausting memory on a config.yaml whose aliases are shared but acyclic | 2027-09-23 | open |
| 2026-09-23 | #181 r8 F3 — a dry run creates `~/.agentcoop` via `validate_config` | DROP | anyone reports a dry run's directory creation as a defect | 2027-09-23 | open |
| 2026-09-23 | #181 r9 F1 — `save()` validates beside the resolved target, so a relative `working_directory` through a symlinked config is validated against a directory other than the one the config is saved beside (every path loud: a refused save, or a start that raised — three raters, 2026-12-01/02, found this row's earlier wording of a silently wrong directory false; the verdict stands) | FILE (→ #182) | — | — | **settled: implemented** — #182 closed 2026-09-25 by PR #186, which moved the base to COOP_HOME. The FILE verdict held: the owner judged it worth its own increment. First settled row; a candidate control (a rater who DROPs it is wrong) |
| 2026-09-24 | #184 r1 F8 — shared agent-chain list lets a same-named human bypass the sender allow-list (security) | DROP (design §3.7) | the keeper template's `filter_sender` default changes from `false`, or a report of a human posting under an agent's name getting through | 2027-09-24 | open |
| 2026-09-24 | #184 r3 F1 — a symlinked keeper dir or `agents/` defeats the ancestor guard (chain deleted; symlinks followed by ruling) | DROP | a report of a keeper sync writing somewhere the operator did not point a link at | 2027-09-24 | open |
| 2026-09-24 | #184 r3 F3 — `server.team` given as an id plans a duplicate bot; runtime refuses at reload | DROP | an operator hits the duplicate-bot refusal and the message does not lead them to the fix (issue) | 2027-09-24 | open |
| 2026-09-24 | #184 r3 F4 — `_remove_path` then `copytree`: a failed copy leaves the old skill gone until the next upgrade | DROP | a failed skill copy that the next `coop upgrade` did not repair, or that needed a manual repair | 2027-09-24 | open |
| 2026-09-24 | #184 r3 F7 — a hand edit between plan steps re-shares an account before `delete-user` | DROP (§3.8/§4 best effort) | a shared account deleted because of a mid-plan hand edit | 2027-09-24 | open |
| 2026-09-24 | #184 r4 F2 — a plan past its 10-minute lease taken over mid-execution | DROP | a keeper report showing a takeover of a plan whose first keeper was still running | 2027-09-24 | open |
| 2026-09-25 | #186 r3 F1 (ii) — a non-default COOP_HOME under an ancestor another local user can write to (parent walk) | DROP — owner's ruling, boundary in SECURITY.md; `silent` | a report or audit showing `repo/.venv/bin/coop` replaced via a writable ancestor | 2027-09-25 | open |
| 2026-09-25 | #186 r3 F1 (i-b) — 0700 on create | DROP; `silent` | a report of secrets or config read through the directory mode (secrets are 0600) | 2027-09-25 | open |
| 2026-09-25 | #186 r4 F1 — a group-writable COOP_HOME (0770/0775) passes `runtime_dir_is_ours` (boundary written in SECURITY.md) | DROP; `silent` | a report of a lower-privileged group member altering COOP_HOME contents | 2027-09-25 | open |
| 2026-09-25 | #186 r4 F2 — a container started with `COOP_HOME` set splits where the entrypoint writes and `coop` reads | DROP, recorded on #183 | #183's image ships still honouring `COOP_HOME`, or a user report of `coop start` failing in the container | 2027-09-25 | open |
| 2026-10-07 | #195 r1 F1 — RC replay re-runs the human reset for an unmentioned post; an in-flight agent delivery keeps a free turn | DROP | `Agent chain counters reset … had turns` logged directly after `replaying missed messages` for a room whose human post was unmentioned, or any chain observed past `max_turns+1` | 2027-10-07 | open |
| 2026-11-14 | #205 r1 F7 — `session/resume` without `mcpServers` is rejected by a conforming agent | DROP (`cannot-occur`: ACP v1 schema `ResumeSessionRequest.required = [sessionId, cwd]`) | an ACP agent answering `invalid_params` naming `mcpServers` on a `session/resume` that omits it | 2027-11-14 | open |
| 2026-11-14 | #205 r4 J3 — a project `.opencode/` config defining `coop-<path_key>` outranks the gateway's watcher entry | DROP (ADR-0001: the working directory is the agent's own; the ruleset is unaffected) | a `coop-<path_key>` entry found in a project config that neither the operator nor the agent wrote | 2027-11-14 | open |
| 2026-11-20 | #208 r1 F1 — a hosted bot removed from the room keeps getting wakes and reads through the core | FILE (→ S3: derive or validate `hosted` against the roster) + MAKE IT LOUD (`status.hosted_not_members`, a warning per wake) | a `turn_start` or the warning for a bot absent from `platform.members()` in the design §6 step-3 lab run | 2027-11-20 | open |
| 2026-11-20 | #208 r1 F2 — `restart()` leaves an in-flight classifier result to repopulate the cache and pick a bot | DROP (`cannot-occur`: no production caller of `restart`; a process restart ends the task; a late pick is for an undelivered post) | a non-test caller of `RoomCore.restart` (`grep -n "\.restart(" coop/`), or two `classifier_decision` events for one post id after a restart | 2027-11-20 | open |
| 2026-11-20 | #208 r1 F3 — an archived thread's pending decision or unleased wake still produces a turn and a refused post | DROP (scored, 1–10/yr × 0.02 h; spec 5.9 names the archived-thread refusal as a normal end; MM/RC archive rooms, not threads) | `platform_refused` for the same thread on two consecutive turns of one bot, or a bot stuck on an archived thread | 2027-11-20 | open |
| 2026-11-20 | #208 r1 F4 — a `done` that runs after `expires_at` under a stalled loop is accepted | DROP (outcome acceptable: the agent finished; the fix converts a gateway stall into a failure plus a duplicate reply) | a `turn_end outcome=normal` seconds after its wake's `lease_started.expires_at` | 2027-11-20 | open |
| 2026-11-20 | #208 r1 F5 — a replayed thread older than `control_ttl_days` seeds `last_activity` with now, so its stale controls live another TTL | DROP (scored, 0–0.3/yr; the one-line fix drops live mutes when traced; needs S3's replay window > 7 d to occur) | `control_applied` with `age` > `control_ttl_seconds` followed by `turn_held gate=mute` in that thread after a restart | 2027-11-20 | **settled: bit** — reopened 2026-11-24 (S3-2b): reachable without a replay window — a room with no saved state, or a restart after an outage longer than the TTL; fixed in two steps (6ac9c61 seeds a thread's age from its first post; a5df3a3 measures the TTL post to post through a replay after the first step dropped a mute whose thread kept going) |
| 2026-11-20 | #208 r2 G3 — `read --wake` omits the bot's own posts inside `[cursor, hwm]`, so an unsolicited post the bot's scheduler made is in no later wake's delivery | FILE (owner decision: design §3.3 "every post after the cursor" vs spec 5.4 "does not receive its own bot's post back"; unsolicited posts are the new case; `read --room` shows them) | a `read` whose `delivered` omits a `kind=bot` post of the same bot inside `[cursor, hwm]`, or an agent that "does not remember its own report" | 2027-11-20 | settled: decided (owner, 2026-11-21: an own post is context, never cause — `read` returns it, it wakes nobody and closes nothing; PR #209) |
| 2026-11-20 | #208 r2 G5 — the classifier decision cache is never evicted | DROP eviction (scored 0–0.3/yr, net ≤ 0 in S1; needs a position on the entry and an invariant) + MAKE IT LOUD (`status()["decisions"]`) | `status()["decisions"]` above ~100k on a running gateway, or an RSS complaint | 2027-11-20 | **settled: implemented** — eviction built in S3-2b (19ed764) with the position on the entry the DROP priced; the LOUD half (`status()["decisions"]`) stays as the test's assertion point |
| 2026-11-21 | #208 r3 H1 — agent bios are not in the persisted document; a process restart loses every bio until the agents re-push | FIX (owner, 2026-11-21: this increment — `dump_agents`/`load_agents` in `store.py`, bio and version, the bios dict updated in place; escalated first: rater 1 FIX — the approved plan's `store.py` item lists bio and design §3.1 persists it; rater 2 FILE → S3 — no process restart exists in S1) | `status()["agents"][*]["bio_version"] == 0` after a restart of a gateway whose agents had pushed bios, or an S3 restore path that loads rooms and not agents | 2027-11-21 | fixed 2026-11-21 |
| 2026-11-21 | #208 r4 I1 (status half) — `load_agents` restores an entry for an agent this gateway no longer hosts, so `status()["agents"]` lists it as a local agent | FILE (→ S3: the gateway gets the configured agent set from §4 `agents:` and `load_agents` filters on it; the classifier half fixed here in `_with_bio`) | `status()["agents"]` on a restarted daemon names a bot its configuration no longer lists | 2027-11-21 | open |
| 2026-11-24 | S3-2b F2 — a `created` join the platform could not describe is, on the reload retry, hosted from the room's latest post: the person's first message is not delivered | MAKE IT LOUD (a `[WARNING] … is described now; hosted from its latest post, so what was posted there since the join is not delivered`) + FILE the carry of `created` to the retry (escalated to the owner: rater 1 FIX ~10 lines, rater 2 not `cheap` — per-entry state; owner 2026-11-24: tracked, not now — #216) | an operator report of an unanswered first DM after a "not described / described now" pair | 2027-11-24 | open |
| 2026-11-24 | S3-2b F6 — a bot hosted at a later reload with a restored cursor below the eviction floor finds no cached decision for a post in its backlog within the decision TTL | DROP (scored 0.03–0.75/yr × 0.05–0.2 h × 0.56, fix 2 h + 0.5 h/yr tax → net ≤ 0; the loss is a picked turn arriving as catch-up, bounded by the 600 s TTL) | `classifier_decision add=[bot]` → that bot's `hosted_added` → `turn_start source=catch-up` for the thread with no `source=picked` | 2027-11-24 | open (silent → settles held (unobservable)) |
| 2026-11-24 | S3-2b F8 — the trace catalogue docstring lacks `hosted_added`, `hosted_removed`, `platform_error`, `reset_requested` (pre-existing; `typing` added) | FILE (a test that every emitted kind is in the docstring, ~0.3 h, outside this increment) | a reader or test asking what those events carry | 2027-11-24 | open |
| 2026-11-25 | S3-2c F1 — a send with files holds the room's lock while the agent streams them: a slow `--attach` freezes the room (no wakes, no `done`, other sends wait) for up to `transfer_timeout_seconds` per file | DROP (rater 2: pre-production on LAN a transfer is 0.05–2 s, 1–60 delays/yr worth ~0 h each, 0–0.1 costly waits; the two-phase fix is 6–12 h + 0.5–1 h/yr and opens a refuse-after-upload gap with undeletable orphans; net ≤ 0) + MAKE IT LOUD (`slow_post` trace + warning past 30 s) + documented in §3.3 | a `slow_post` event / warning on a lab or production gateway, or an agent's `LostResponse` on a text send coinciding with another bot's file send in the same room | 2027-11-25, or the production migration if first | open |
| 2026-11-25 | S3-2c F2(a) — a multipart send refused while the client is still streaming a body longer than the drain (`lingering_time` = the transfer timeout; several files) surfaces as `LostResponse` ("may have been posted") though nothing was | FILE (the drain fixed the single-file case; a definite client-side error needs a flag in `HttpDoorbell.send`, scored not cheap) | a `LostResponse` on a send whose files were never fully written (the CLI's error after a `--attach` send that never printed a post line) | 2027-11-25 | open |
| 2026-11-25 | #217 r1 K1 — a `PlatformError` from a file's upload (5xx/transport, before the post request) adds the must-reply thread to the ledger as if the reply may have been posted; nothing was | MAKE IT LOUD (a warning naming the failure, `error` on `platform_error`, the docstring corrected) + DROP the phase split (rater 2: 0.004–2/yr × 0.05–0.5 h, fix 2.5 h + 0.15 h/yr for an exception meaning carried by two layers, net ≤ 0 at mid; rater 1 counted the one-attribute shape as cheap and conceded on the gate's wording) | the new warning naming `upload` followed by `turn_end outcome=normal` with no send in that thread | 2027-11-25 | open |
| 2026-11-25 | #217 r2 L1 — `bounded` times the chunk reads; the platform's write of a yielded chunk (backpressure on `POST /files`) is outside the deadline, so an upload can hold the room past `transfer_timeout_seconds` by one write | DROP (the outcome is acceptable: the next chunk request re-checks the deadline, and the file's REST write timeout — `transfer_timeout_seconds` since f91f566's successor, 30 s before — bounds the one write, so the hold is ≤ 2T per file; a second deadline around the connector's upload adds a concept to the core's post path for that) | a `slow_post` event whose `seconds` exceeds 2 × `transfer_timeout_seconds` × files | 2027-11-25 | open |
| 2026-12-02 | #231 r1 F2b — a `posted` the server sends before the challenge's ack is not forwarded (it would move the resync's floor past the outage); at `start()`/reload there is no resync, so on a server that sends no ack (none observed; `ACK_TIMEOUT` 5 s) those posts are lost | DROP (both raters' trade; 11.7.0 acks before any broadcast; ≤5 s per connect on a server kind not seen) | the no-ack WARNING (`no answer to the authentication challenge`) in a real server's log together with a post reported missing right after a reload | 2027-12-02 | open |
| 2026-12-03 | RC internal F5 (doorbell half) — the doorbell validates an upload's `content_type` only as a string, so a CR/LF in it reaches the platform's upload request (the Rocket.Chat multipart writer now scrubs it; the Mattermost header path is refused by h11 with a traceback) | FILE (a 400 at `_files_typed`, ~1 line, outside the connector; owner's word) → **FIX** in #232 (owner, 2026-12-03: one line, not worth its own PR) | — | — | **settled: implemented** (2026-12-03, the same PR) |
| 2026-12-03 | #232 r1 G3 (the fix half) — more than a page of real messages in one millisecond: the page is the server's cut and the rest of that millisecond is never read (the trim cannot leave the group to the next page, which would be the same rows) | DROP the paging fix (net saving negative: 0.001–0.02/yr × 0.1–0.5 h vs 1.5 h + 0.3 h/yr; `offset` paging unprobed) + MAKE IT LOUD (`_spills` warns `messages or more in one millisecond`) | that warning in coop.log | 2027-12-03 | open |
| 2026-12-03 | #232 r1 G1/G4 + r2 H1 (the Mattermost twins) — the Mattermost resync walks the pre-outage room set (a join or leave during the outage is not an event until a restart), its resync task is untracked past `stop()`, and a live post handled while its resync pages reaches the core before the outage (the window is one page there) | FILE (outside this increment; owner's word on an issue; the Rocket.Chat side fixed in #232) → **FIX** in the follow-up PR (owner, 2026-12-03: a quick follow PR rather than an issue) | — | — | **settled: implemented** (2026-12-03, the PR after #232) |
| 2026-12-03 | #232 r3 I2 — a direct room created during `add_bot`'s handshake (its membership frame reaches the service before the bot is registered) comes back from the second listing as a plain room, hosted from its latest post: a first message already in it is not delivered | DROP (owner's ruling, 2026-12-03: an extreme corner's one lost message is not worth code — people repeat, the agent can read history; rater 2's MAKE IT LOUD (6 lines) declined on the same ruling; 0.1–3/yr by rater 2, a handshake-long window) | a DM whose state file holds a cursor at its first post with no turn for it, right after a start | 2027-12-03 | open |
| 2026-12-03 | #233 r2 K1 — a membership change during `add_bot`'s second listing (one `my_channels` round trip; the user cache makes the descriptions free) is overwritten by the listing's snapshot: a join unhosted, a leave hosted stale, until the next reconnect's relist | DROP (0.01–0.2/yr, the operator adding the bot while starting the daemon; a two-phase start on both sockets is new state; loud: the `not told it joined` WARNING on the first post; owner's ruling on corners) | that WARNING within a minute of a start's `hosting` lines | 2027-12-03 | open |
| 2026-12-03 | #233 r2 K3 — the frame queue is unbounded while the handler waits for a resync; a day-long walk at 10 events/s would reach ~10⁶ frames | DROP (0.001–0.02/yr; a bound or a paused reader breaks the seam — `QueueFull` becomes a reconnect that cancels the walk, a paused Rocket.Chat reader misses the pongs; the queue drains at the walk's end; the loud line declined at 0.5 h for 0.005 h/yr) + FILE the service's `RoomRun.queue` under requirements §9.1 (owner's word) | RSS rising through a `reconnected to` … walk, or an OOM kill after one | 2027-12-03 | open |
| 2026-12-28 | #329 C2 — `done` verifies the claim and releases the per-wake lock before calling the gateway, so a reclaim in between lets the old worker's `done` close the turn the new worker was woken for | DROP (known limitation; needs the old worker alive past the 11-minute reclaim, excluded by the measured 600 s worker timeout) | a worker observed alive past its claim TTL, or a `done` closing a turn whose claim had been reclaimed | 2027-12-28 | open |
| 2026-12-28 | #329 C3 — stealing a stale wake lock races: two contenders that both read the old mtime can both enter the critical section | DROP (known limitation; needs the holder dead inside a millisecond section plus two simultaneous steals, and the hook polls one at a time) | two workers woken for one turn with both claims written inside one lock section, or a second concurrent poller added | 2027-12-28 | open |

---

## 2026-09-14 — PR #166 round 1

First live run of the skill on this repository.

**Chain detector:** 1 finding over 1 round, no chain.
**Control finding:** none — the log was empty. Agreement in this round is *not*
evidence of independence; recorded as **uncorroborated**.

### F1 — Coalesce concurrent failed recovery attempts

Codex P2, `gateway/service.py` `_recover_agent`. Two `resume`/`reset` verbs racing for
the same still-broken agent: the first attempt fails and leaves the agent unavailable,
so the second waiter on `_recover_lock` runs `start_some` again — one more ~40 s
attempt per additional concurrent verb, and a drain waits the sum.

| | rater 1 (author) | rater 2 (blind) |
|---|---|---|
| `cheap` | no — an in-flight future per agent: new state + tests | no — an attempt-token counter, 6–8 lines, but a new attribute, an invariant and a test |
| `cannot-occur` | no — two shells needed; the CLI glob batch is sequential | no — traced `control.py` one task per connection; batch sequential; nothing else sends lifecycle verbs |
| `silent` | no — each attempt is logged and the verb is refused with the remedy | no |
| `hours_per_hit` | 0.05–0.2 | 0.04 (0.02–0.1) |
| `hits_per_year` | **0.1–1** — correlated path: a second shell or an agent-issued verb | **0.7 (0.06–7.5)** — correlated path: the impatient Ctrl-C re-run |
| `discount` | 1.0 — no clause covers operator verbs | 1.0 |
| `fix_hours` | 1.5–2 | 1.5 |
| `tax_hours_per_year` | 0.2 | 0.25 |
| `net_annual_saving` | ≤ 0 | −0.22 (−0.25 … +0.5) |
| verdict | **DROP** | **DROP** |

Verdicts agree and the `hits_per_year` ranges overlap → settled per the Step 4 table,
**uncorroborated** (no control).

Notes:
- Rater 2 named a correlated path rater 1 had not considered (an operator who thinks
  the verb hung, Ctrl-C's the client and re-runs; the daemon-side attempt runs on and
  the re-run queues on the lock).
- Layer (rater 2): if ever revisited, a per-agent start backoff belongs in
  `AgentRuntimeManager` or the adapter's restart circuit-breaker, shared by a reload's
  start pass and a verb's — not in the verb callback, whose lock exists to prevent two
  brokers, not to rate-limit failing starts.
- Least-sure quantity: `hits_per_year`, both raters' widest range.
- Thread: replied with the scored reason; resolved by id.
- Adoption this round: 0 of 1 acted on.

**Status: open.** Becomes settled when a queued recovery wait is observed in the field,
or after a year without one (which would confirm the rate's upper bound was generous).

---

## 2026-09-14 — PR #167 round 1

**Chain detector:** 3 findings over 1 round, no chain.
**Control finding:** none — PR #166's only entry is still open. Agreement in this
round is *not* evidence of independence; recorded as **uncorroborated**.
**Rater independence caveat:** rater 2 was given the reviewed commit to score against
but read the working tree, where the deletion fix was already sitting uncommitted. It
did not see rater 1's verdicts or quantities, but it saw the fix, and a fix implies a
verdict. Weaker than the #166 round on that axis.

All three findings were decided at Step 1; no scoring arithmetic was needed. Codex
labelled all three P1; re-ranked by consequence below.

### F1 — Deny-mode `coop send *` allow is reachable by guests

Codex P1, `adapter.py` `_build_safe_opencode_config`. Moving the `"*"` catch-all first
made `_DEFAULT_BASH_ALLOW_PATTERNS` effective for the first time; the sidecar runs as
`COOP_ROLE=owner` for every chatter, roles come from the connector's `owners`/`guests`
lists regardless of `permissions.enabled`, and an opencode-level allow never reaches
the broker — so a guest could run `coop send`.

| | rater 1 (author) | rater 2 (blind) |
|---|---|---|
| true? | yes — verified the old order silenced the patterns (1.18.13), so this PR is what would make it live | yes |
| this change's job? | yes — introduced by this diff | yes, in scope |
| `cheap` | **yes** — cheapest correct fix is deleting the pattern set (one constant, one merge line), not role-gating it | **yes** — same deletion, ~11 lines, no new concept |
| verdict | **FIX** (deletion) | **FIX** (deletion) |

### F2 — "Read-only" git allow patterns are write-capable via `--output=<path>`

Codex P1, same site. Confirmed locally: `git diff --output=victim.txt` truncated the
file; `git log`/`git show` take the same diff options. The broker's builtin owner rules
carry no git patterns, so the adapter's set was the only place this existed.

| | rater 1 (author) | rater 2 (blind) |
|---|---|---|
| true? | yes — reproduced | yes — reproduced |
| this change's job? | yes — same lineage as F1 | yes |
| `cheap` | **yes** — same deletion | **yes** — same deletion; Codex's option-filtering fix is the expensive one |
| `silent` | yes — looks like a safe read-only op; fixed, so not priced | yes |
| verdict | **FIX** (deletion) | **FIX** (deletion) |

Both raters rank F2 above F1 on consequence: arbitrary file truncation, reachable by a
legitimate owner, under a mode whose purpose is denying unapproved writes — versus a
guest-only unauthorized send.

### F3 — Legacy v1.0.0 plugin copy re-introduces `ask` on bash in deny mode

Codex P1, `role-enforcement.ts` bash early-return. Claim: with the wizard-installed
`~/.opencode/plugins/role-enforcement.ts` still present, both hooks run, the legacy one
sets `output.status = "ask"` for bash, and the call waits on a broker that does not
exist.

| | rater 1 (author) | rater 2 (blind) |
|---|---|---|
| true? | **no** — ran both plugins together (legacy as a second `file://` entry) in deny mode: an allowed bash pattern completed in 18 s, `write` refused by the current plugin's throw. Outcome proven; that the legacy hook executed is not | **no** — same experiment read as the exact adversarial case; inconsistent with the claimed mechanism |
| gate | refuted on evidence → **DROP**; also moot after F1/F2: a pure `{"*": "deny"}` offers no bash tool, so no hook sees a bash call | `cannot-occur` (refuted by trace) → **DROP** |
| residual | `_verify_plugin_accepted` already logs a warning naming the stale file and `docs/migration-v1.md` | same; "duplicate hook, redundant but inert" adequately covered |

Verdicts agree on all three → settled per the Step 4 table, **uncorroborated** (no
control; rater 2 saw the fix).

Notes:
- Both `FIX` verdicts resolve to one deletion. What was lost is measured against
  `main`, where bash hung entirely with permissions disabled: nothing. Against the
  Claude backend the OpenCode deny mode is now one notch stricter (Claude's built-in
  read-only classifier still runs `git status`); stated in the PR and CHANGELOG rather
  than replicated.
- Layer (F1/F2): the concern is per-message authorization, which the role-blind sidecar
  cannot do at the opencode ruleset layer; the correct move at that layer is to assert
  nothing, which is what deletion does.
- Threads: replied with the reason; resolved by id. F3 is a conscious decline.
- Adoption this round: 2 of 3 acted on (one fix).

**Status: open.** F1/F2 settle if a guest send or a `--output` truncation is ever
observed on a release that still carried the patterns (none should — they were dead
there). F3 settles if a deny-mode bash hang with the legacy copy present is ever
reported, which would show the experiment missed a plugin-order dependency.

---

## 2026-09-23 — PR #181 round 4

Rounds 1–3 of this PR (25 findings) were triaged **without the skill**: CLAUDE.md's
two questions and an ad-hoc severity re-rank, no chain detector, no second rater, no
log entry. Recorded here as a process failure, not re-scored after the fact. The
author's text-based framing had concluded that rounds 2 and 3 each landed ~half their
findings "on the previous round's fix" and was about to stop the loop on that.

**Chain detector** (run at round 4, from the working tree): 32 findings over 5 rounds,
**no chain** — round 2 and round 4 each put one finding on the author's own last fix in
one file (`gateway/admin/config.py`, `gateway/cli.py`), streak 1 both times; every
other finding was new ground. The text framing and the detector disagree; the detector
is the deterministic one and is what decides whether the loop continues.

**Control finding:** none — no settled entry in this log yet. Agreement in this round
is *not* evidence of independence; recorded as **uncorroborated**.

All five findings were decided at Step 1 by both raters (gate `cheap`); no scoring
arithmetic was needed. Codex labelled all five P2.

| | F1 `!!int abc` escapes `read_document` | F2 `Path.exists()` in the `show --raw` error branch | F3 `--command ./claude` checked against cwd | F4 `password: !!int hunter2` in a fragment → traceback carrying the value | F5 `--entry` checked before `--file` is applied |
|---|---|---|---|---|---|
| rater 1 (author) `cheap` | yes — broad clause at the load, 2 lines | yes — try/except, 2 lines | yes — refuse a relative path with a separator, 3 lines | yes — same clause as F1 | yes — apply the file first, 3 lines |
| rater 2 (blind) `cheap` | yes — 2 lines; class is 3 exception types, not 1 | yes — 2 lines, and a `chmod 000` parent is a realistic trigger Codex did not name | yes — refuse, 2–3 lines; do **not** thread `working_directory` through `resolve_command` (shared with `backends`) | yes — but fix at the three `safe_load` sites as one sweep; also found the same hole at `parse_set`, and the round-2 boundary echoing `{exc}` in a controlled-looking `ok: false` | yes — ~3 lines, and a simplification |
| `cannot-occur` | no (both) | no (both) | no — rater 2 traced `adapter.py:537` `cwd=working_directory` | no (both; reproduced) | no (both; reproduced) |
| `silent` | no | no | no — deferred to first use, but loud | no | no |
| verdict | **FIX** / **FIX** | **FIX** / **FIX** | **FIX** / **FIX** | **FIX** / **FIX** | **FIX** / **FIX** |

Verdicts agree on all five → settled per the Step 4 table, **uncorroborated**.

Notes:
- Rater 2's sweep was adopted over five patches: one `load_yaml` for the file, the
  `--set` value and the `--file` fragment; both `{exc}` boundaries reduced to the
  exception type; a test enumerating PyYAML's tag constructors at all three sites.
- Layer, F3 (rater 2): the add-time gate owns the check; `resolve_command` stays the
  one lookup `backends` shares.
- Layer, F4 (rater 2): the load seam owns it, not the CLI branch the finding pointed at.
- Adoption this round: 5 of 5 acted on — as the `cheap` gate predicts for a batch of
  two-line fixes; not a sign the triage is idle, since the gate was applied to the
  cheapest correct fix rather than the reviewer's proposal (F3, F4 differ from Codex's).
- On continuing: rater 2 read the round as "two consecutive rounds landing in the
  previous fix" from the *text*; the detector says otherwise from the *metadata*. Both
  recommend one more round after the sweep. Owner's call.

**Status: open.** Settles when a round on the swept code finds no further member of the
class, or finds one (which would say the sweep was incomplete).

---

## 2026-09-23 — PR #181 round 5

**Chain detector:** 32 findings over 5 rounds, no chain (unchanged from round 4).
**Control finding:** none — still no settled entry. Agreement in this round is *not*
evidence of independence; recorded as **uncorroborated**.

Both findings decided at Step 1 by both raters; no scoring arithmetic.

### F1 — `--credentials-from` copies a live credential to whatever `--server-url` names

Codex P1, `gateway/config_edit.py` `_credentials_of`. Reproduced by rater 2: a
Mattermost token copied under a typo'd host, and a Rocket.Chat password copied into a
Mattermost connector, both `ok: true`.

| | rater 1 (author) | rater 2 (blind) |
|---|---|---|
| `cheap` | yes — same canonical origin (§3.4: scheme/host lower-cased, trailing slash dropped) and same type, ~8–10 lines, no new concept; deriving the URL from the source is the expensive form (conditional `required`) | yes — same fix, ~8 lines; flagged that two existing tests copied across servers (`localhost:3000` → `rc-2:3000`) and read the design text over the tests |
| `cannot-occur` | no — expressible (a typo) | no — reproduced |
| `silent` | no — login fails loudly on the wrong host, but the token has been sent | partial: disclosure silent, symptom loud |
| severity vs Codex P1 | P2 — needs a hand-typed flag the keeper derives from one profile | P2 — ADR 0001's security definition is cross-agent reach; a mistyped private hostname is far more often NXDOMAIN than an attacker; the one real point is that the credential is *live* |
| layer | add-time gate owns "same installation" | same — the file knows both URLs, as it does for `remove`'s referential check |
| verdict | **FIX** | **FIX** |

Verdicts agree. The two cross-server tests were the author's own convenience, not a
requirement: on Rocket.Chat the validator already refuses two connectors on one
account, so the flag can only ever produce a valid file on Mattermost with a second
team — exactly §3.10's stated purpose. Tests retargeted to that.

### F2 — `--set 'server.password=!!int hunter2'` escapes `parse_set`

Codex P2, citing commit `85cfa53`, no current line. Both raters: **`cannot-occur` at
HEAD** — fixed by round 4's `load_yaml` sweep (`d22f24d`), traced
`parse_set → load_yaml → _YamlLoadFailure → PatchError → ok:false`, covered by
`TestTaggedScalarsNeverEcho`. **DROP as stale**; the actionable item is CLAUDE.md's
"check which commit was reviewed".

Notes:
- Adoption: 1 of 2 acted on.
- Both raters and the detector: F1 is first contact on a flag from the feature commit,
  not a finding on a previous round's fix; the stop signal is not live. Continue.

**Status: open.** Settles with round 4's entry.


---

## 2026-09-23 — PR #181 round 6

**Chain detector:** 40 findings over 6 rounds, **no chain** — round 6 put one finding
on the author's own last fix in each of `gateway/admin/cli.py` and
`gateway/config_edit.py`, streak 1 both; two older findings could not be blamed (lines
since rewritten), so their absence of a chain is unproven. Codex reported hitting its
review usage limit during this round.
**Control finding:** none. Agreement is **uncorroborated**.

Codex: 1 × P1, 7 × P2. Re-ranked by consequence below.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** `validate_document` validates in a scratch dir when the config dir is absent, so a relative `working_directory` means something else | `cheap` yes: mkdir the parent during the dry run (3 lines) — or FILE | `cheap` **no**: a dry run that creates a directory breaks §3.8 "nothing is written before the yes"; rewriting relative paths against the intended parent is a new rule. Scored: `hours_per_hit` 0.5 · `hits_per_year` 0.006–0.03 (bootstrap into an absent dir 0.02–0.1 × P(relative wd) 0.3; install.sh mkdirs `~/.agentcoop`, the keeper writes absolute paths) · `discount` 0.56 (nearest ladder row, TUI save §14.2 — `add/patch` is not on the ladder) · `fix_hours` 2 · `tax` 0.2 → net negative | **DROP.** Rater 1 conceded on the §3.8 clause — checkable evidence, not capitulation. Layer note (rater 2): `validate_config`'s `config_dir` derivation owns this; the correct fix is a `config_dir` parameter there, not a scratch-branch patch |
| **F2** a bare command resolving through a relative `PATH` entry | `cheap` yes, 2 lines | `cheap` yes, 3 lines; reproduced with `PATH=bin:…` | **FIX** — refuse when `which()` returns a relative path |
| **F3** `json_safe_keys` collapses `1:` and `'1':` | DROP — twin of the anchor's int-vs-string-key digest collision | `silent` yes → priced **MAKE IT LOUD**: one collision finding appended, ~6 lines, passes `cheap`; the behavioural fix (typed keys) is the anchor's DROP | **MAKE IT LOUD.** Rater 1 had not priced the loud version — the skill's `silent` obligation, cited by rater 2 |
| **F4** `&loop [*loop]` → RecursionError in `redact_raw_document` | `cheap` yes: a boundary on `show --raw` | `cheap` yes: a cycle check in `load_yaml` (~8 lines), since every later walk (`redact`, `find_sentinel`, `resolve_from_file`) would recurse too; the finding points at the cli.py redact call — wrong layer | **FIX** at `load_yaml` (rater 2's layer) |
| **F5** `--entry rule:w1 --set name=w2` edits w2 | `cheap` yes; `silent` yes | `cheap` yes (refuse, do not silently override); `silent` yes | **FIX** — `name` is the selector, refused as a path |
| **F6** `yaml_error_summary`'s `problem` quotes source text (`*hunter2` → "found undefined alias 'hunter2'") | `cheap` yes: drop `problem` | `cheap` yes: strip the single-quoted fragments (1 line), keep the diagnostic; **also found** `gateway/admin/config.py` printing `str(e)` for the profiles file — worse, and on the `profiles` path | **FIX** both (the admin loader was refactored by this increment, so in scope). `_DuplicateKeyError`'s own message is kept: it names a key, never a value |
| **F7** `profiles --json` with a nested date key | `cheap` yes: `json_safe_keys` at the print | `cheap` yes: coerce in `masked_profiles` — the view owns it | **FIX** in the view |
| **F8** `{from_file:}` under a non-credential key prints the file back in every report | `cheap` yes (~4 lines); **P2** not P1 | `cheap` yes (~6 lines); reproduced on a refused write too; **P2**: attacker = fragment author = the operator or coop-keeper as the operator's user on the operator's machine, who can already `cat` the file — a contract breach that puts file contents in the keeper's transcript, not exfiltration; no ADR 0001 boundary crossed | **FIX** — `from_file` only under a key the redactor masks |

Both raters: F3/F4/F6/F7 are one shape — a legal YAML value the input boundary did not
anticipate — and CLAUDE.md's answer is one enumerating test, not another round.
Added: `TestLegalYamlShapesTheBoundaryDidNotAnticipate` (cycles, shared aliases,
alias/tag names in `problem`, non-string and colliding keys) beside the round-4
constructor enumeration.

Notes:
- Adoption: 7 of 8 acted on (6 FIX, 1 MAKE IT LOUD), 1 DROP.
- Two disagreements, both converged on cited evidence (§3.8 for F1; the `silent`
  obligation for F3) — the concession row, with the evidence written down.
- Both raters and the detector: stop. Codex is at its usage limit in any case.

**Status: open.** Settles with the round-4 and round-5 entries.

---

## 2026-09-23 — PR #181 round 7

**Chain detector:** 43 findings over 7 rounds, **no chain** — round 7 put two findings on
the author's last fix in `gateway/admin/config.py`, streak 1. Rater 2's blame: F1's
handler predates the branch (`5d9cb84b`); F2/F3 sit in original increment commits, not
review-fix commits.
**Control finding:** none. Agreement is **uncorroborated**.

All three decided at Step 1 by both raters (gate `cheap`), all **FIX**.

| | verdicts | notes |
|---|---|---|
| **F1** the profiles loader's broad backstop interpolates `str(e)` — `password: !!int hunter2` → the credential in `coop-provision profiles` output | FIX / FIX | Both: 1 line, type only. Rater 2: do **not** route through `config_edit.load_yaml` (that would need a `Loader` parameter for `_StrictLoader` — a new concept); the arm's own comment already enumerated the leaky exception types, the code contradicted it. Not a chain — a **sweep gap** in round 4's "one YAML loader" claim, which covered `config_edit` and, in round 6, this file's `YAMLError` arm but not its backstop. Test enumerates the tag constructors against `load_profiles` |
| **F2** `init` accepts any profile name; design §2 says the same single path component as an agent name | FIX / FIX; `silent` yes (bites later, when the keeper derives `<agent>@bad:name`) | Both: reuse `AGENT_NAME_RE`, ~5 lines. Rater 2's bound adopted: check in `init_profile` only — §2 keeps a hand-written off-pattern profile usable |
| **F3** `AGENT_NAME_RE.match` accepts `"bob\n"` | FIX / FIX; `silent` yes | `fullmatch`, one token |

Notes:
- Adoption: 3 of 3.
- The pre-existing `unhashable` test assertion changed to assert the exception type: the
  backstop may no longer echo what PyYAML choked on.
- Both raters: one more round; stop if round 8 lands on any of these three fixes.

**Status: open.** Settles with the round-4 entry.

---

## 2026-09-23 — PR #181 round 8

**Chain detector:** 46 findings over 8 rounds, **no chain** by its rule (code written since
the *previous* round). Rater 2 notes F1 sits in `_has_cycle`, added by the round-6 fix
`b2e8629` — a finding on a fix two rounds back, which the detector does not count.
**Control finding:** none. Agreement **uncorroborated**.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** `_has_cycle` is exponential on a doubling acyclic alias graph | `cheap` yes: memoize proven-acyclic containers (4 lines) → FIX; the render explosion is the operator's own alias bomb → drop that half | `cheap` **no** — measured: n=20 doc, `_has_cycle` 1.3 s, redact 2.2 s, `show --raw` 27.7 s / 88 MB; the memo removes ~⅓, the render still expands the DAG; a correct fix is a traversal budget (new named constant) or refusing shared containers (contradicts "a shared alias is fine"). Scored: `hours_per_hit` 0.5 · `hits_per_year` 0.003–0.1 (3–10 operators × P(author such a graph) 0.001–0.01) · `discount` 1.0 · `fix_hours` 1 · `tax` 0.1 → net ≤ 0, lighter than the DROP anchor | **DROP.** Rater 1 conceded on the measurement: the memo alone does not remove the defect, and the full fix carries a tax the harm never repays. Input is the operator's own file; no ADR 0001 boundary |
| **F2** `save()` through a symlinked `config.yaml` replaces the link with a regular file | `cheap` yes, fix in `save()` (resolve to the target) | `cheap` yes — 1–2 lines with a precedent (`config_migrate.py` resolves first for the same reason); pre-existing TUI behaviour, but Docker mode 1 symlinks config.yaml and the increment introduces the scripted write §3.8 relies on; `silent` yes | **FIX in `save()`** — temp, backup and replace all on the resolved target; the link stays a link. Test: save through a link edits the target and leaves the link |
| **F3** a dry run creates `~/.agentcoop` via `validate_config`'s state checks | `cheap` fails the file rule (`core/state.py` is outside the increment); scored ≈ 0 harm → DROP; §3.8 is about edits waiting to be applied, not an install directory | same: three call sites, `coop start` mkdirs it anyway, `config validate` always did; `hours_per_hit` ~0 → any fix net ≤ 0 → DROP; **but** the comment at `validate_document` claimed "a dry run must not create the directory", which the default path does not deliver — a wrong rationale outranks the small bug | **DROP the behaviour; the comment corrected** to say what is and is not guaranteed |

Notes:
- Adoption: 1 of 3 (F2). Two drops by scoring, both with the reason on the thread.
- Round 6's `_has_cycle` fix is where F1 landed; the round-4/6 YAML-boundary work is
  now: refuse cycles (kept), and accept that a pathological but acyclic alias graph is
  the operator's own problem (documented on the thread).
- Both raters: one more round, then stop regardless.

**Status: open.** Settles with the round-4 entry.

---

## 2026-09-23 — PR #181 round 9

**Chain detector:** 49 findings over 9 rounds, round 9 `--`, no chain by its rule. **Its
all-clear does not cover F1**: the finding's line (`validate_config(str(tmp_path))`) is
unchanged, but what `tmp_path` means changed in the round-8 fix `175aa6d` one line
above — F1 is a finding on the previous round's fix by inspection, streak 1 for
`configtool/model.py`. The CLAUDE.md tell for a chain (each fix creates the next
finding's precondition) is present even though the "twice consecutively" rule has not
fired. Recorded as a detector limitation: a blame on the finding's own line misses a
finding whose *meaning* the previous fix changed.
**Control finding:** none. Agreement **uncorroborated**.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** `save()` now validates beside the resolved target, so a relative `working_directory` through a symlink into another directory resolves against the wrong directory (Codex P1) | leaning FIX (a): validate beside the link, copy to a temp beside the target, replace (~8 lines) | **FILE**: (a) is a probe in the wrong layer (Step 3 — the loader's `config_dir` policy owns this); the naive form risks EXDEV across a bind mount; (b) revert restores a *silent* loss (edit lands on a container-local file the entrypoint re-links away) — worse; (c) refusal blocks every mode-1 save. Reachability: the CLI pre-validates through the link path, so accept-then-fail is unreachable from it and the refuse direction is loud; the shipped Docker mode-1 config uses absolute paths. `hits_per_year` 0.006–0.15 · `hours_per_hit` 1 · `discount` 0.56 → ≤ 0.08 h/yr | **FILE, decay 6 months** — rater 1 conceded on reachability (the CLI's own pre-validation) and on Step 3. Owning-layer fix for the issue: `config_dir = Path(path).resolve().parent` in the loader, a released-semantics change (§14.2) for its own increment. Thread left open pending the owner's OK to file |
| **F2** `masked_profiles` renders a mis-indented `team: {token: …}` verbatim | `cheap` yes | `cheap` yes, 1 line | **FIX** — containers render as `<dict>`/`<list>` |
| **F3** `init` through a symlinked profiles file replaces the link | `cheap` yes | `cheap` yes, ~3 lines; `silent` yes; safe to resolve here (nothing directory-relative in that file) | **FIX** — write to the resolved target |

Notes:
- Adoption: 2 of 3; 1 FILE.
- Both raters: one confirming round on the two one-liners, then stop regardless.

**Status: open.** F1 filed as #182 (ready-for-agent) with the owner's decision: relative paths resolve against `$COOP_HOME` (default `~/.agentcoop`) for config and runtime alike — the owning-layer fix, with a constant base rather than a resolved one. Decay 2027-03-23.

---

## 2026-09-23 — PR #181 final internal review (code-reviewer agent)

Codex round 10 (a confirming round after the quota returned) completed on `15d2c83`
with zero findings and, unusually, no 👍 reaction either — CLAUDE.md's clean signal
never arrived. The owner asked for one independent internal look with the question
"anything more critical than the previous rounds found?", to decide between shipping
and another round. **Chain detector:** no chain. **Control finding:** none.

Verdict from the reviewer: nothing that holds the PR. Five findings, all outside
rounds 1–10; all decided at Step 1 (`cheap`), one rater — the owner chose to fix and
wrap rather than run a second rater or another Codex round.

| | outcome |
|---|---|
| **F1** `--unset a.b.c` with `a.b` absent CREATED `a: {b: {}}` and reported ok (merge-patch is right for a fragment, wrong for the CLI's own deletion verb); `silent` | **FIX** — an absent parent is refused; an absent leaf on a present parent stays the RFC no-op |
| **F2** first write through a *dangling* symlink replaced the link (rounds 8/9 fixed `save()` and `init_profile`; `_create_file` was the third write site, unswept); `silent` | **FIX** — write the resolved target, as the other two do; not reachable from the shipped Docker path (it links only when the target exists) |
| **F3** `--set connectors=[]` was a silent no-op (nothing to merge by name) | **FIX** — an empty list for a named block is refused with the pointer to `op: remove` |
| **F4** masking is by key name; a credential in `server.url` userinfo or `new_session_args` is not a credential field and prints as written | documented in the user guide, one sentence — outside "the schema's credential fields" the contract names |
| **F5** the zero-rule start refusal said "empty deployment" for any rule-less file | **FIX** — message says what it checks |

Notes:
- Adoption: 4 of 5 fixed, 1 documented.
- Owner's ruling: no further Codex round; ship on green tests + CI.

**Status: open.** Settles with the round-4 entry.

## 2026-09-24 — PR #184 round 1 (coop-keeper PR ②)

**Chain detector:** 8 findings (7 review + 1 security) on `3572ae5`, first round, `--`, no chain.
**Control finding:** none — still no settled entry. Agreement **uncorroborated**.
Increment: design §6 item 2. Seven of eight findings land on the keeper's prose (skills,
AGENTS.md, design §3.8) — the artifact under review is instructions read by a model, so
"cheap" is lines of prose.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** `create-user` prints "already exists — skipping", exit 0, when an active account with the expected email exists and no connector uses it; the skill then writes a password the account does not have (P1) | true (`admin/cli.py:309-328`); loud but late (auth fails at reload); `cheap`: stop before the write, offer another name or a confirmed take-over (MM deactivate→reactivate, RC delete→create) — the owner's direction | true; `cheap`: one bullet + a §3.8 correction ("fails loudly" is wrong about the CLI) | **FIX** — both; §3.8 corrected too |
| **F2** second team + "none" rooms → no team membership → connector cannot connect (P1) | true (only `add-to-channel` reaches `add_user_to_team`; lab saw the degrade); `cheap` text | true; `cheap` two lines; an `add-to-team` subcommand is PR ① surface | **FIX** — "none" is not an answer in the second-team case |
| **F3** a symlinked ancestor inside the keeper dir lets the sync write outside it (P2) | scored → DROP (0.01–0.05 hits/yr, discount 0.32, unsupported manipulation per the owner) or a 2-line loud refusal | true; `cheap` runs first: one `is_relative_to` check + one test satisfies the owner's one/two-line ruling | **FIX** — rater 1 conceded on the cheaper fix (one line, existing test file), not on the score |
| **F4/F5** a two-write plan's second fragment cannot dry-run clean before the yes and its digest is stale after write 1 (P1, P1) | true as a protocol gap; the lab keeper already did the right thing; `cheap` text, owned by `coop-apply-config` not the two callers | same, layer: apply-config; one ~4-line rule fixes both | **FIX** — one rule in apply-config: later fragments may show only the findings the earlier write removes; re-dry-run after it; write against the digest the previous write returned |
| **F6** the post-yes dry run's new digest is adopted, bypassing the guard on the creation path (P2) | true, `silent`; `cheap`: the second digest must equal the first | true, `silent`; cheaper: write with the first digest | **FIX** — the digest must equal the first dry run's; a difference means someone else wrote |
| **F7** presence check on `tool_presets` instead of `tool_presets.readonly-builtins` (P2) | true, `cheap` | true, `cheap` | **FIX** |
| **F8** (security) shared agent-chain list across installations lets a same-named human bypass the sender allow-list (P2) | design §3.7 accepts and documents it; not this increment's job | true mechanism (`sender_policy.py:28`); scored: 0.001–0.1 hits/yr, keeper connectors set `filter_sender: false` so unaffected, fix 4–8 h + tax → net ≤ 0 | **DROP** — accepted in §3.7, mitigated by the template's `filter_sender: false`; revisit if that default changes |

Notes:
- Adoption: 7 of 8 (all seven through the `cheap` gate; none rests on a number). 1 DROP by design + score.
- Finding kinds: 6 protocol/text gaps in the skills (the multi-write plan was under-specified — one concept, five findings), 1 code guard, 1 accepted design trade-off. No finding on production Python except F3.
- Owner weighed in before triage on F1 (offer a take-over, not just a stop — adopted) and F3 (only if one/two lines — it was).

## 2026-09-24 — PR #184 round 2

**Chain detector:** 12 findings over 3 detector rounds (the security review counts as
its own), `--` throughout, no chain by its rule. **By inspection, R2-F2 is the
round-1 F3 fix found incomplete** — a symlinked *file* target where round 1 guarded a
symlinked *ancestor*; its line (`copy2`) predates the fix, so blame cannot see it.
Streak 1 for `gateway/upgrade.py`, the detector limitation already logged on #181
round 9 (a finding whose *meaning* the previous fix changed). Security review: clean.
**Control finding:** none. Agreement **uncorroborated**.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **R2-F1** `plan.lock` taken at the config write (apply-config step 4), after persona, account and rooms; two keepers can both create server state (P2) | true vs §3.8 "before executing"; `cheap` text: lock first thing after the yes, released after the last step incl. those outside config.yaml | same; adds that remove-bot's step 3 also ran after release; consequence milder than claimed (loser re-plans, password file kept) | **FIX** — apply-config §4 reworded; add-bot and remove-bot cross-reference it |
| **R2-F2** a symlinked in-use *file* is written through by `copy2` (P2) | true; the symlink surface is now enumerated (ancestor / dir / file); one line, within the owner's bound | same; `if target.is_dir() or target.is_symlink(): _remove_path(target)`, one test | **FIX** — one line + test; noted as the round-1 fix's incompleteness, streak 1 |
| **R2-F3** install.sh warns and exits 0 when the keeper sync fails, then says "Installation complete" (P2) | true; owner's quiet-success/loud-failure rule; `cheap`: `error` | same, plus: the block must move below the `install_meta.json` write or the remedy it names (`coop upgrade`) has nothing to read | **FIX** — moved after the meta write, `warn` → `error` (exit 1) |
| **R2-F4** AGENTS.md's canonicalisation (lower-case, strip slash) is weaker than the runtime's `canonical_origin` (default port, root dot, IP form, path kept); removal step 3 can delete a shared account, permanently on Rocket.Chat (P1) | true, `silent` at planning time, high consequence; `cheap` text naming the runtime rule | same; layer: the concern is `bot_identity.canonical_origin`'s; also make `config_edit._canonical_origin` delegate to it (one line) so `--credentials-from` agrees with the daemon; durable fix (an `origin` field in `show --json`) is a named concept → FILE separately | **FIX** — AGENTS.md, design §3.4, both skills name the runtime rule; `config_edit` delegates. The `origin`-field idea is noted here, not filed: nothing in this PR needs it yet |

Notes:
- Adoption: 4 of 4, all `cheap`, none scored. Rater 2 re-ranked by consequence F4 ≥ F2 > F3 > F1 (Codex: F4 P1, the rest P2 — agrees on the top, and F1's P2 is generous for what is a documented re-plan).
- Finding kinds: 2 protocol gaps in the skills (lock span, canonicalisation), 1 installer exit code, 1 follow-on of the previous round's fix. The follow-on is the streak to watch; a symlink finding in round 3 stops the patching.

## 2026-09-24 — PR #184 round 3

**Chain detector:** 19 findings over 4 detector rounds; this round fires on
`coop-add-bot/SKILL.md` (streak 1) and `gateway/upgrade.py` (streak 1). By inspection
`upgrade.py` is **streak 2 on the symlink theme** — R1 ancestor guard → R2 file symlink →
R3 the keeper root itself — each guard the precondition of the next finding; the detector
sees 1 because R2's line predated R1's fix. The CLAUDE.md rule applies: no further patch.
Security review: clean. **Control finding:** none. Agreement **uncorroborated**.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **R3-F1** the keeper directory or `agents/` itself a symlink defeats the ancestor guard (P2) | DROP — third link of the chain; owner: unsupported manipulation | DROP — same; the writes land where the operator pointed the link; owning layer is docs: one sentence in §3.1 | **DROP, and the chain deleted** — owner's ruling after the round: symlinks *are* supported and followed; an owned path linked to the operator's own file is overwritten, which is what the link asked for. The R1 ancestor guard and R2 file-symlink replace (and their tests) are removed; §3.1 says so. The chain went negative by its second link, as the skill predicts |
| **R3-F2** `coop-add-bot`'s "no connector uses this username" compares case-sensitively; Rocket.Chat does not — the take-over branch could delete an account `ProbeBot`'s connector still uses (P2) | true, `cheap` text (remove-bot already says case-insensitive) | true, traced to a permanent RC deletion on false information; `cheap`; outranks F7 | **FIX** — add-bot and §3.5 say case-insensitively |
| **R3-F3** a hand-written `server.team` given as an id vs the profile's name → keeper plans a duplicate bot; runtime refuses at reload (P2) | FIX as prose ("when the team field looks like an id, ask") | DROP: `config_validate.py:290` documents this blind spot as the runtime's to catch, loudly; the fix that removes it is a team-id lookup — PR ① surface; 0.002–0.04 hits/yr | **DROP** — rater 1 conceded on the cited validator comment and the loud refusal |
| **R3-F4** `_remove_path` then `copytree`: a failed copy leaves the old skill gone (P2) | FIX — copy to a sibling, then swap (~3 lines) | DROP: the sibling is an unlisted path §3.1 promises never to touch (a crash leaves it forever); loud (`coop upgrade` warns, install.sh exits 1 since R2) and the next upgrade repairs it; failure-of-a-failure, net ≤ 0 | **DROP** — rater 1 conceded on the §3.1 promise |
| **R3-F5** a plan running past its 10-minute lease removes another keeper's lock at cleanup (P2) | true, `cheap` text | true and correlated (the `.claude/settings.json` prompt on Claude Code can stall a plan); `cheap`: remove only if `holder` still names this plan; lease refresh is a new concept — skip | **FIX** — apply-config §8 |
| **R3-F6** a deactivated account discovered only when `create-user` fails after the yes is revived without a new confirmation (P1) | true; `cheap`; consistent with "a yes covers the plan shown" | true, strongest of the round: the CLI deliberately refuses to auto-reactivate (`admin/base.py:100–130`), and the skill reinstated that decision unconfirmed | **FIX** — stop, show the revival, ask again; §3.5 says when the plan can and cannot know |
| **R3-F7** a hand edit between step 2's write and step 3 can make the account shared again before `delete-user` (P1) | FIX as prose (re-read, compare digest) | DROP: §3.8/§4 declare best effort against mid-plan hand edits; nothing correlates an operator adding a connector for the username they just confirmed deleting, ~0.001/yr; the outcome is reasonable for the trigger | **DROP** — rater 1 conceded on §4 |

Notes:
- Adoption: 3 of 7. Three concessions by rater 1 (F3, F4, F7), each on a cited clause or comment, none on a number.
- Severity vs Codex: F6 P1 stands; **F7's P1 is inflated** (declared best effort); F2 outranks F7 (silent at planning, permanent deletion).
- Finding kinds: 3 "a rule stated in one skill/section and missing from its sibling" (fixed as one sweep), 4 edge cases (a chain link, a hand-written id, a failed upgrade's failure, a sub-minute hand-edit race). **Converged by the owner's rule** — both raters: fix the three, stop requesting reviews.

## 2026-09-24 — PR #184 round 4 (final, at the owner's request)

**Chain detector:** 24 findings over 6 detector rounds, `--` on this one; no chain. The
symlink chain of rounds 1–3 was **deleted** before this round (owner: symlinks are
followed, not guarded), and no symlink finding returned. Security review: one finding.
**Control finding:** none. Agreement **uncorroborated**.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **R4-F1** step 2's chain patch drops every username "no surviving bot uses", so a hand-written entry for another deployment's bot goes too (P2) | true, `cheap` text: subtract only this bot's name | true; asymmetric with add-bot, which preserves hand-written entries; `cheap`, lowest priority | **FIX** — remove-bot, §3.6, §3.7: only the removed bot's username, never another name |
| **R4-F2** a plan running past its 10-minute lease can be taken over mid-execution; last round's fix only stops the first keeper deleting the replacement (P2) | DROP: follow-on edge of the round-3 fix; the design sells the expiry as the dead-keeper remedy | DROP, scored: 0–0.4 hits/yr (both factors guessed) × ~1 h × 0.56 → ≤ 0.2 h/yr against a new invariant in three skills; not a chain link by blame; the takeover is visible in the first keeper's report since round 3 | **DROP** — §3.8 best effort; a 30-minute lease would triple the dead-keeper stall the expiry exists to bound |
| **R4-F3** `Bash(coop *)` auto-approves `coop send --attach ~/.agentcoop/config.yaml` — credentials to a chat room past the `Read` deny (P1) | true (`coop send --attach` exists; room names come from `coop list --all`); `cheap`: name the subcommands the skills run; the both-directions test enforces it | true and traced (`cli.py:150`, `control.py:741–749` pass the path unrestricted); falsifies §3.3's "none is known to"; `cheap`, first; OpenCode stays inside its documented residual (`head` already reads the file), no bash rules there | **FIX** — allow list is `coop config *`, `status`, `start`, `stop`, `reset *`; §3.3/§3.9 say why never `coop *`. `coop list --all` (AGENTS.md only) now prompts once |
| **R4-F4** "none" to the rooms question still writes `include: ["*"]`, which serves the default rooms both servers auto-join a new account to, while the plan says DM-only (P1) | true; `rooms: {include: [], direct: true}` validates (checked); `cheap` | true on both platforms (MM `create_user` joins the team; RC `users.create` defaults `joinDefaultChannels`); contradicts §3.5's promise; `cheap` | **FIX** — add-bot and §3.5 |
| **R4-F5** (security) `filter_sender: false` admits any server user as a guest; the built-in guest rule auto-approves `coop fetch-history --watcher <any>`, which the control handler serves on the honor system → another room's history (P2) | true mechanism; gateway's, tracked as #34 (token auth); the keeper default is §3.5's; not this change's | chain verified (`role_of` → guest rule `core/config.py:113–116` → global watcher lookup `control.py:371–379`, honor-system by its own docstring); RC only; security under ADR 0001 but a gateway defect the keeper widens the population for; FILE against #34 | **Not this PR** — replied with the chain and #34. *Correction 2026-09-25:* not RC only — Mattermost implements history too (`supports_history()` → True). It is a security issue, **deferred**: AgentCoop targets chat servers whose members are mostly trustworthy, and known gaps of this kind wait until security is taken on as a whole. Owner's rulings: no per-command guest fix (a guest can as well ask for what others told the agent or what it saved to memory — ADR 0001's point); `filter_sender: false` stays |

Notes:
- Adoption: 3 of 5. Both raters: F3 and F4 contradict a stated promise and are cheap; F1 is a consistency slip; F2 and F5 are the tail. **Not corner cases only** — but by the owner's instruction this was the last round.
- Severity vs Codex: F3 P1 stands (the only finding in four rounds on the permission files that bit); F4 P1 stands on the broken promise, not on harm; F5's P2 belongs to the gateway.
- Four rounds: 24 findings, 16 fixed, 7 dropped, 1 declined as another issue's. The symlink chain (3 findings) was deleted after the owner's ruling, so 2 of the 16 fixes were later removed.

## 2026-09-24 — PR #184 round 5 (after an internal consistency sweep)

**Before the round:** the previous two rounds each held "a rule stated here, missing there"
findings, so an internal sweep enumerated that class (7 rows, all fixed in `677da46`) before
Codex was asked again.
**Chain detector:** fires — `coop-remove-bot/SKILL.md` streak 1 (R5-F1 lands on `677da46`),
and `coop-add-bot/SKILL.md` carried over at streak 2 from rounds 3–4, so the tool prints
"Do not patch again". Blame check (rater 2): the remove-bot paragraph was original until
`a083725` and `677da46` touched other lines — one link on a fix, not two. Security: clean.
**Control finding:** none. Agreement **uncorroborated**.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **R5-F1** step 2 keeps the removed bot's chain name only if "a surviving connector of the installation" uses it; a `bob` bot on another server loses its loop protection (P1) | true — my round-4 wording conflated the account's scope (installation) with the name's (global, §3.7); `cheap`, one phrase | same; the owning layer is §3.7, which never stated the retention condition: fix it there, mirror in the skill, add a §7 item | **FIX** — §3.7 states the condition, remove-bot mirrors it and tells the plan to say "account deleted, name kept", §7 item 16 |
| **R5-F2** the manual install path no longer writes `install_meta.json`; `coop upgrade` exits "not found" (P2) | true — the removed `coop onboard --repo-path` wrote it; `cheap` doc step | same, loud (`upgrade.py`), ours because §3.12 removed the writer | **FIX** — INSTALL.md step 5 writes the three fields `install.sh` writes |
| **R5-F3** `init`/`profiles` accepted as profile names (P2) | FIX as a bootstrap sentence (I had checked `init_profile` in `admin/config.py`, which does not refuse them) | **untrue**: `admin/cli.py:379–383` refuses both with a clear message before `init_profile` is reached | **DROP** — rater 1 conceded on the cited lines; the CLI owns the check and has it |
| **R5-F4** user-guide prerequisites still tell users to create a bot account first (P2) | true, `cheap` | true; a wrong rationale outranks a small bug; keep the bot-account sentence for the hand-written path | **FIX** — administrator access is the prerequisite; a bot account only for a hand-written `config.yaml` |
| **R5-F5** `Read(~/.agentcoop/agents/**)` allows reading `agents/.bot-password.*`; OpenCode has no `read` deny for it (P2) | true, silent, contradicts §3.3; `cheap`: one deny per file + the test lists | same; matches the owner's guardrail rule verbatim | **FIX** — denies in both files, both test lists, §3.3 names the file |

Notes:
- Adoption: 4 of 5. One concession by rater 1 (F3), on cited code. Severity: F1 P1 stands; F5 should outrank F2/F4 (silent, a promise); F3 was not a finding.
- **Not corner cases only**: F1 and F5 contradict stated promises, F2 contradicts INSTALL.md's own text. By the stop-loss agreed with the owner ("stop when a round has no promise-contradicting finding") this round does not end the review on its own; the chain detector's "do not patch again" on `coop-add-bot` is a carry-over streak with no add-bot finding this round.
- Five rounds: 29 findings, 20 fixed, 8 dropped, 1 declined as #34's.

## 2026-09-25 — PR #184 round 6 (final)

Codex review on `b09c72d`: 👍, "Didn't find any major issues"; security review clean; no
inline findings. Reviewed commit = the merged head (squash-merged as `a4cbc4a`).
The stop-loss agreed with the owner ("stop when a round has no promise-contradicting
finding") is met.

**Totals over six rounds:** 29 findings — 20 fixed, 8 dropped with written reasons, 1
declined as #34's (guest `fetch-history --watcher` on the honor system). One chain (three
symlink guards in rounds 1–3) was deleted on the owner's ruling that symlinks are followed.
An internal consistency sweep between rounds 4 and 5 found 7 more of the class the last
rounds kept producing; round 5 then found one of that class, caused by round 4's own
wording.

**Status: settled for this PR.** The `filter_sender` question raised from round 4 F5 is
closed by the owner: the default stays `false`. The finding is a real security issue,
deferred under the deployment assumption of mostly-trustworthy chat members, and it will be
solved with the rest of security rather than by a per-command guest restriction.

## 2026-09-25 — PR #186 round 1 (#182: relative paths resolve against COOP_HOME)

**Chain detector:** 3 findings on `ad5c0a3`, first round, `--`, no chain.
**Control finding:** none — the log still has no settled *finding* (the PR #184 entry
is settled as a PR status, not as an observed outcome of one verdict). Agreement
**uncorroborated**.
**Protocol slip, recorded as such:** the fixes were implemented in parallel with the
blind rating, and the second rater saw the working tree change under it — the shape of
the F3 fix and part of the F1/F2 warning text — before writing its report. Its F3
conclusion predates that; F1/F3 agreement still cannot be logged as independent
(Step 4: one rater had an input the other lacked). Rule for next time: **do not touch
the tree until the second rater has reported.**

Increment: "Relative paths in config.yaml resolve against RUNTIME_DIR (`$COOP_HOME` or
`~/.agentcoop`); the base is a constant the loader owns" + rulings A–D on #182.

| | rater 1 (author) | rater 2 (blind, see slip) | outcome |
|---|---|---|---|
| **F1** `persist_coop_home` interpolates the directory inside double quotes, so `/srv/$USER/coop` expands in the next shell (P2) | true; `cheap`: single-quote with `'\''` escaping, grep the same form for idempotence, ~6 lines; silent-ish (next `coop` looks in another directory); reachability near zero | true; `cheap` (~3 lines with `%q`); semi-loud — `coop start`'s preflight names a directory the operator never typed; same layer; this increment's | **FIX** — single-quoted line; a test sources the rc file in real bash and zsh with `$USER`, a quote and a backtick in the path |
| **F2** a fish user with a dormant `.bashrc` gets the export in an unrelated file and no warning; the banner names `config.fish`, never written (P2) | true; `cheap`: decide by `$SHELL` whether the *active* rc file took the line, warn otherwise, ~8 lines; silent for keeper-written files | true; ranks **first** — the only finding with a population; `cheap` (~4 lines); FIX the warning, **FILE full fish support** (PATH block has the same gap) with a 6-month decay | **FIX** the warning (active-shell check); fish support not filed yet — the owner decides whether to open it (`feedback_confirm_before_filing_issues`) |
| **F3** `COOP_HOME=/` leaves opencode's read/edit denies unrewritten (P2) | true but the proposed fix is the wrong layer; `cheap`: refuse `/` in `paths.py` and `coop_home_dir`, 2+1 lines; expressible, so not `cannot-occur` | same; traced live that `/` also yields junk for Claude rules and `external_directory`, so "covering deny patterns" is wrong regardless; owning layer `paths.py`, finding points at `upgrade.py` | **FIX** at the loader and installer — `/` refused by name in both; the `runtime_dir.name` guard in `upgrade.py` removed as unreachable by construction |

Notes:
- Adoption: 3 of 3, all `cheap`, none scored. Severity re-ranked F2 > F3 > F1 by both
  raters; Codex's flat P2 flattened a real-population finding and two near-zero ones.
- No promise-contradicting finding; by the stop-loss agreed on PR #184 ("stop when a
  round has no promise-contradicting finding") one confirming round then stop.

**Status: open.** Settles with the confirming round.

## 2026-09-25 — PR #186 round 2

**Chain detector:** 3 findings on `f601622`; `install.sh` 2 and `gateway/upgrade.py` 1 on
our own last fix, **streak 1 each** — once is noise by the rule, but all three land on
round 1's fixes and the "same kind" test fires (below).
**Control finding:** none. Agreement **uncorroborated**. The tree was not touched until
the second rater had reported (the round-1 slip, not repeated).

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** `COOP_HOME=/tmp/..` passes the root refusal; basename `..` in the keeper globs (P2) | true; `cheap`: refuse non-canonical components, not normalise (bash has no normpath in reach) | same; traced live — and **the two validators already disagreed** (`paths.py` refused `//`/`/.`, `coop_home_dir` did not); Codex's normaliser is ~12 lines of bash | **FIX** via the class rule |
| **F2** `"` or `\` in COOP_HOME corrupts the generated permission JSON; `\b` parses as another path (P2) | true, silent; `cheap`: reject at the validators; JSON serialisation is a new concept and misses `install_meta.json`'s heredoc | same; per-writer escaping is O(writers) ≥ 5; owning layer is the loader, finding points at a writer | **FIX** via the class rule |
| **F3** a commented-out exact export counts as active; `/srv/coop-old` matches `/srv/coop` as a prefix (P2) | true; `cheap`: compare each active export's value for equality, ~8 lines | same; ranks **first** — a prefix match silently leaves a live install unmentioned; not an anchored regex (escaping the path is the same bug class) | **FIX** — `rc_exports_coop_home` extracts each uncommented export's value and compares it whole |

**The pattern.** Round 1: `$`, quotes, backticks, `/`. Round 2: `/tmp/..`, `"`, `\`,
`//`. Both raters: one class — *a COOP_HOME spelling some writer downstream did not
anticipate* — and one rule closes it. Rater 2 proposed a denylist (`"`, `\`, control
characters) plus canonical form and handed the glob metacharacters up; rater 1 a
whitelist. **Taken: the whitelist** — absolute, canonical, letters/digits/`.`/`_`/`-`/`/`
only — because it subsumes the denylist, settles the glob question, and is one sentence
in the guide. Enforced identically by `gateway/paths.py` (`COOP_HOME_RULE`) and
`install.sh` (`coop_home_dir`); `tests/helpers.py` `COOP_HOME_SPELLINGS` is the
enumerated surface both suites run. Cost ~4 lines each side plus the table; tax one
invariant. In the increment: "the base is a constant the loader owns" includes what a
valid base is, and the owner's framing (a rare, conflict-only setting) makes a strict
spelling acceptable.

Notes:
- Adoption: 3 of 3, all `cheap`, none scored. Rater 2's built rates for the log:
  F1 0.0003–0.04/yr, F2 ≤ 0.004/yr, F3 0.003–0.2/yr (operators 5–20 × P(sets COOP_HOME)
  0.05–0.2 × P(spelling)); `hours_per_hit` 0.5–3; discount 1.0 (no clause covers install).
- Severity re-ranked by both: F3 > F2 > F1. Codex: three P2.
- No promise-contradicting finding. Next: one confirming round. **If round 3 lands on
  `install.sh` or `upgrade.py` again, that is streak 2 — stop patching and re-read the
  increment with the owner.**

**Status: open.** Settles with the confirming round.

## 2026-09-25 — PR #186 round 3

**Chain detector:** code review on `74b0920` clean; one **security-review** finding, on
`install.sh:174` — a line from the PR's first commit, not from either round's fix; `--`,
streak reset. (Round 2's note "if round 3 lands on `install.sh` again, streak 2" was
overbroad: the rule is *on our own last fix*, and rater 2 said so.)
**Control finding:** none. Agreement **uncorroborated**. Tree untouched until rater 2
reported.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** a non-default COOP_HOME another local user pre-created, links or can write into lets them replace `repo/.venv/bin/coop`, which `~/.local/bin/coop` runs (security review) | true, silent; not promise-contradicting (SECURITY.md lists local co-tenants in neither column); split: owner/symlink/others-writable refusal is `cheap` (~8 lines, installer only); the parent walk is not | same split, three ways: (i-a) owner + symlink refusal `cheap`, **FIX**; (i-b) others-writable + 0700 **DROP** — `stat` is not portable, secrets are already 0600, 0700 would change the default dir's mode; (ii) parent walk **FILE** 6 months; scored (ii): hits 1e-5–0.12/yr, hours_per_hit 20–40, tax 0.5 → net ≤ 0 at the midpoint | **FIX** (i-a) and the others-writable half of (i-b): `runtime_dir_is_ours` refuses a non-directory, a directory not owned by the invoker, or one writable by others — `find -L -maxdepth 0 -perm -o+w`, which BSD and GNU find both take; a symlink is followed and its target judged (the first cut refused symlinks outright, which would have refused a `~/.agentcoop -> elsewhere` on the default path against the PR #184 symlink ruling — caught by the closing advisor pass, not by a review round), so the portability objection does not hold (concession on checkable evidence, in rater 2's direction on 0700 and rater 1's on the mode check). 0700-on-create **DROP** per rater 2. Parent walk: **DROP** — owner's ruling (2026-09-25): a shared parent without a sticky bit is the host's flaw, and a directory the operator chose under one is the operator's; nothing special is done there. Recorded as the boundary in SECURITY.md (see round 4) |

Notes:
- Adoption: 1 of 1 fixed in part; one part dropped with the reason, one part a FILE
  candidate awaiting the owner. Verdicts agree on every part; the one disagreement
  (others-writable) resolved on a cited, checkable fact.
- The reachable input is a COOP_HOME under a sticky world-writable parent
  (`/tmp/coop`): stock `/srv` and `/opt` are root 0755, and the default `~/.agentcoop`
  sits under `$HOME`. The exposure is new with this PR. Both raters: hardening, not a
  stated promise — rate applies; escalation condition recorded: if the owner brings a
  hostile local shell user in scope, reachability is shown and the parent walk is forced.
- Both raters: one confirming round after the fix (CLAUDE.md: commits in response to a
  review most need a pass; CI does not exercise `-O`).

**Status: open.** Settles with the confirming round.

## 2026-09-25 — PR #186 round 3, code review (arrived after the security review)

Codex's code review of `74b0920` (`5321952266`) landed after its security review of
the same commit and after round 3 above was triaged and fixed. Four findings.
**Chain detector:** `--` by its rule (the code since the previous round was `7710a3b`,
not what these land on). By inspection F1 is on round 2's `rc_exports_coop_home` and
F2 on round 1's append — the second and third findings in a row on the rc-file
persistence in `install.sh`. Rater 2 corrected the author's "three consecutive rounds"
framing: by metadata the streak is 1, so Step 0 does not fire; what follows is an
**economic re-score of the feature**, the DROP anchor's logic.
**Control finding:** none. Agreement **uncorroborated**. Tree untouched until rater 2
reported.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** several active exports: the first equal one satisfies the check, the shell uses the last (P2) | true, silent; `cheap` (compare the last); moot if persistence goes | same; 0.003–0.2/yr | **moot** — persistence deleted (below) |
| **F2** an unwritable rc file aborts the installer under `set -e` after the symlink, before install_meta.json (P2) | true, loud; `cheap`; the PATH block's `>>` has the same gap, pre-existing | same; ≤ 0.02/yr; PATH copy out of scope | **moot** — persistence deleted |
| **F3** `coop-add-bot/SKILL.md:227,233` keep `/Users/alice/.agentcoop/…`, which the rewrite does not touch (P2) | true; the author had left it as illustrative in the internal review — Codex is right that the keeper copies examples; `cheap`: spell the example `~/.agentcoop/…` | same; owning layer is the skill text, not `upgrade.py` | **FIX** — the example uses the replaceable spelling, marked "written out absolute" |
| **F4** `export COOP_HOME="$RUNTIME_DIR"` exports the DEFAULT too; a `$HOME` the explicit-value rule refuses (a space, a non-ASCII name) aborts the keeper install (P2) | true, loud, this PR's; `cheap`: export only when set | same; ranks **first** — the one finding with a population (0.05–0.5/yr) | **FIX** — exported only when the operator set it |

**The rc-persistence chain, re-scored whole.** Ruling B's words — "install.sh sets
COOP_HOME to that location", "set once before the first install" — read as *uses*;
writing the operator's shell startup file was a reading of it, and that reading drew
every `install.sh` finding: `0a967cb`, round 1 (2), round 2 (1), this review (2) — six
findings on ~45 lines that embed an operator-supplied value in a file the installer does
not own, plus 12 of the suite's 19 tests. Harm prevented: the operator ignores the
printed line — `coop start` then fails loudly (no config); rc files never covered cron
or a service manager. Rater 2: 0.05–6 h/yr, midpoint ~0.5; tax already paid ≈ 6 findings
× 1–2 h, ongoing 0.5–2 h/yr — **net ≤ 0 at the midpoint.** The PATH block does not change
the answer: it writes a constant line, which has none of the value-comparison surface.
Owner's ruling (2026-09-25), after asking what the concern was and whether the shell file
could be determined (bash/zsh only were written; fish and csh got a warning): **delete
it — "ask the user, it is not a common use case anyway."** `persist_coop_home` and
`rc_exports_coop_home` are gone; `coop_home_hint` prints the line in the login shell's
syntax (`export` / `set -gx` / `setenv`) next to the existing `source` hint.

Notes:
- Adoption: 2 of 4 fixed, 2 moot by deletion. Severity re-ranked by both: F4 > F3 > F1 > F2.
- Increment-definition check, as Step 0 asks: rc persistence was not in it. The
  deletion is a reduction of ~45 lines and 12 tests.

## 2026-09-25 — PR #186 round 4 (confirming round on `7710a3b`)

**Chain detector:** `install.sh` 1 finding on our own last fix (round 3's
`runtime_dir_is_ours`), streak 1. By inspection this is the directory-safety check's
second link (owner/symlink/world-writable → group-writable → setgid/ACL/parents next).
**Control finding:** none. Agreement **uncorroborated**. Tree untouched until rater 2
reported.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** a 0770/0775 COOP_HOME whose group holds a lower-privileged user passes (`-o+w` only); refuse `g+w` and lock created modes (P2) | same class as the parent walk: the host's and the operator's layer | a `g+w` refusal is **incorrect**: Debian/Ubuntu/Fedora private user groups (umask 002) make every operator-made directory 0775 with group == user, so the refusal lands on COOP_HOME's own use case; MAKE IT LOUD with a "group == `id -gn`" suppression, ~5 lines, one heuristic; 0700-on-create DROP as in round 3 | **DROP, with the boundary written** — owner's ruling: weak host permissions are the host's flaw, nothing special is done. Rater 2's warning was a defensible alternative; the owner is the tie-break. SECURITY.md out-of-scope now names other accounts on the same host (§14.5); `runtime_dir_is_ours`'s comment says it guards the accidental case |
| **F2** a container launched with `COOP_HOME` set: the entrypoint writes `/root/.agentcoop`, `coop` reads `$COOP_HOME` — `coop start` fails (P2) | true; `cheap`: `unset COOP_HOME` in the entrypoint, one line; this PR made the variable mean something | true but **loud** (`[ERROR] …config.yaml: FileNotFoundError`); trigger is `docker run -e COOP_HOME` only; the file is outside the PR; Docker fixed by ruling → DROP here, ride along with the next Docker change | **DROP for this PR, recorded on #183** — owner's direction: the image is for e2e runs only, will use defaults throughout and may lose its volume bindings, so the split disappears by construction |

Notes:
- Adoption: 0 of 2; both dropped with written reasons and one boundary written where a
  third finding of the class would otherwise land.
- Where the directory check stops (both raters): a documented boundary, not another
  bit — `install.sh` cannot own "safe against whom"; SECURITY.md does now.
- **Stop-loss met**: round 4 was round 3's confirming round and neither finding
  contradicts a promise. No further Codex round; the closing commit (deletion of the rc
  persistence, F3, F4, the boundary) ships on green CI by the owner's standing rule for
  a last round.

**Totals over four rounds:** 13 findings — 7 fixed, 2 moot by deleting the feature they
were on, 4 dropped with reasons (one of them a FILE candidate the owner declined). One
chain (rc-file persistence, six findings across three rounds) deleted on the owner's
ruling; one class (directory safety against a local co-tenant) closed by writing the
boundary. Two blind rounds contaminated by a protocol slip in round 1, none after.

**Status: settled for this PR.**

## 2026-10-07 — PR #195 round 1 (#187: human reset before the mention gate)

**Chain detector:** 1 finding on `360c8a1`, first round, `--`, no chain.
**Control finding:** none — the log still has no settled finding. Agreement
**uncorroborated**. Tree untouched until rater 2 reported (the only working-tree change
during the rating was the unrelated `test_coop_keeper_shipped.py` assertion, not committed
and not on the finding's path).

Increment: "a human post in a room resets the agent-chain counters for that room/thread
whether or not it @mentions this bot."

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** RC: an unmentioned human post now resets and is then rejected, so it is neither remembered in `seen_ids` nor does it advance the watermark; a reconnect replay (filter pinned to the outage boundary) resets a second time and an in-flight agent delivery keeps a free turn (P2) | true, and this PR created the class (before, only accepted human posts reset, and those are always remembered) — Q2 passes, not droppable on scope. MM immune: `_remember_seen` runs before the filter (`mattermost/connector.py:1744`). Harm needs H to be the last pre-outage message with no accepted post after it *and* a live agent post inside the replay's dispatch window; consequence is one extra turn, chain still cut at `max_turns+1`. Not `cheap`: the 2-line `sub.remember` on the rejected branch sits in `connector.py`, outside the increment, and reverses the documented "filtered posts are not remembered" rule at `:2452`. Not silent: `reset_all` now logs INFO when a counter was spent. `hours_per_hit 0.05` · `hits_per_year 0.15 (0.01–1)` · `discount 1.0` · `fix 1` · `tax 0.1` → net ≤ 0 | same trace, narrower window: per agent delivery it is filter → normalize → `enqueue` (`put_nowait`) → watermark commit, 5–50 ms for a text post; nothing correlates a reconnect with a live agent post inside it (LLM latency ≫ replay dispatch). `hours_per_hit 0.05 (0.02–0.2)` · `hits_per_year 0.005 (1e-4–0.5)` · `discount 1.0` · `fix 2` · `tax 0.1` → net ≤ 0 across the whole range; lighter than the DROP anchor. Owning layer is the connector's replay idempotence (`seen_ids`/watermark), not the filter line the finding points at. Flagged that remembering a rejected post may suppress an edit that adds the @mention (untraced) | **DROP** — written on the thread. Reopen for free if RC ever adopts MM's pre-filter `_remember_seen` order |

Notes:
- Adoption: 0 of 1. Verdicts agree and the `hits_per_year` ranges overlap (0.01–1 vs
  1e-4–0.5) → settled per Step 4, uncorroborated.
- Severity re-ranked: Codex's P2 reads as a loop-guard weakening; the traced outcome is a
  bounded `+1` turn in a sub-second race, with the reset line now visible at INFO.
- No promise-contradicting finding (`requirements.md` §14.3/§14.4 promise reconnect
  handling and make no loop-bound promise beyond "cut the chain"). By the stop-loss
  agreed on PR #184, no further Codex round: the only commits after `360c8a1` are a stale
  test assertion from `250851a` and this log.

**Status: settled for this PR.**

## 2026-10-07 — PR #196 round 1 (triage can measure itself: ledger, complexity gate, C901)

**Chain detector:** 4 findings on `593b0b8`, first round, `--`, no chain.
**Control finding:** none at the time of rating (this round's F3 sweep produced the
first settled row — #181 r9 F1, implemented — for the *next* round). Agreement
**uncorroborated**. Tree untouched until rater 2 reported.
**Cost:** ~45 min, 1 round, 2 raters (author + blind agent, ~93k tokens noted).

Increment: "the triage log can measure its own verdicts — every DROP/FILE is
falsifiable and time-bound, the cheap gate accounts for the function it lands in, and
CI backstops that limit on code still under it."

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** `per-file-ignores` suppresses every `C901` in a listed file, so a new over-limit function in `connector.py` passes CI; the documented ratchet is not delivered (P2) | true; two fixes: reword the doc to "file-level" (cheap, dishonest to the increment) or `# noqa: C901` per offending function (~88 lines, 39 files outside the increment) — the second is what "last resort" needs, since the listed files are where fixes land | true, reproduced with `--stdin-filename`; the doc's "bites only on code still under it" is false for 88/88 offenders. Correct fix for the one-liner is per-function: one command, `ruff --add-noqa`, 88 directives, re-check clean. Fails `cheap` (39 files) → scored: hits 1.5–15/yr (new >10 functions in those files, undetected) × 0.5–1 h, fix 0.3 h, tax ≈ 0 → payback 0.02–0.3 yr; `silent` | **FIX** — `--add-noqa` over `gateway tests scripts`, the `per-file-ignores` block deleted; verified a 12-branch probe appended to `rocketchat/connector.py` now fails CI. Caveat on the thread: growth *inside* a marked function is still the gate's job, not CI's |
| **F4** the gate is defined on radon, CI on ruff's mccabe; they disagree (handlers 46/43 vs 32/29; a 12-term `and` passes `C901` at 10, radon 12) (P2) | true, reproduced; the doc teaches a metric CI does not enforce; `cheap`: define the gate on `C901` with `--ignore-noqa`, renumber | true; whole-tree gap 131 functions radon>10 but `C901`≤10, ~40 in unmarked files; cheapest: gate on the backstop's metric, ~6 doc lines, in-increment → `cheap`. Running radon in CI is a new dependency for nothing the increment needs | **FIX** — gate measured with `uv run ruff check --select C901 --ignore-noqa <file>`; radon kept as a named second opinion, not the number compared |
| **F2** ledger row for #186 r3 F1 (ii) says FILE / 6 months; the round and the PR totals say the owner declined the FILE → DROP (P2) | true, mis-copied; `cheap` | true; also "6-month" contradicts the doc's own 12-month rule; loud (the file contradicts itself) | **FIX** — DROP, revisit 2027-09-25 |
| **F3** #181 r8 F1 (`_has_cycle` exponential on an acyclic alias graph) is a scored DROP with no ledger row (P2) | true, missed by a truncated grep; `cheap` | true; **pattern**: a sweep of every outcome cell finds 16 scored DROP/FILE verdicts, the ledger had 15 rows, one wrong, one missing and a third absent — #181 r9 F1, FILE → #182, closed by PR #186: the first `settled` row and a candidate control. Fix by re-deriving from the round tables, not by patching rows | **FIX** — r8 F1 and r9 F1 added; the ledger intro now says it is derived from the outcome cells and records the miss |

Notes:
- Adoption: 4 of 4. Severity re-ranked by both: F4 > F1 > F3 > F2 (Codex: flat P2).
  F4 and F1 are wrong rationales in a doc that defines the method — a reader would
  measure with a tool CI does not run and trust a backstop that does not cover the
  files it was enabled for. F2/F3 are one-row, loud or near-loud.
- Rater 2 proposed enabling `RUF100` (unused-noqa) so a marker left behind after a
  function is brought down fails CI, making "remove when brought down" mechanical. 38
  pre-existing unused `noqa` in `gateway/`/`tests/` would need removing first — a sweep
  outside this increment; left for the owner to decide.
- Rater 2's enumerating test (every `**DROP`/`**FILE` outcome has a ledger row) is the
  MAKE IT LOUD for the ledger class; a new test file, not taken this round.

**Status: open.** Settles with round 2 below.

## 2026-10-08 — PR #196 round 2 (confirming round on `bddb38a`)

**Chain detector:** 5 findings over 2 rounds, round 2 `--`, no chain.
**Control finding:** #181 r9 F1 is now `settled: implemented` and would serve; not used
— one finding, decided at the `cheap` gate, no second rater convened (one `cheap`
config/doc finding on a confirming round; stop-loss as on PR #184/#186).
**Cost:** ~10 min, 1 round, 1 rater.

| | rater 1 (author) | outcome |
|---|---|---|
| **F1** three `scripts/` functions carry ratchet markers and the doc counts them in the 88, but CI and the Makefile lint only `gateway/ tests/`, so `scripts/` is never checked (P2) | true (`ci.yml:28`, `Makefile:24`). `cheap`: the honest fix is to stop claiming a baseline CI does not enforce — remove the three markers, count 85, say `scripts/` is out of scope; a separate C901-only CI step for probe scripts that are not shipped would be a rule for code the backstop is not for | **FIX** — markers removed, doc says 85 in `gateway/`+`tests/` and that `scripts/` is not ratcheted |

Notes:
- Adoption: 1 of 1. Codex's P2 is generous for a count in a doc and three markers on
  unshipped probes; ranked below every round-1 finding.
- Also in this commit, from the owner (2026-10-08): failing the complexity condition
  is **not** a DROP — look for a shape that adds no complexity first, and if none,
  the refactor is its own scored item whose cost is never charged to the fix. Written
  into the skill's `cheap` gate and `finding-triage.md`.
- Security review did not run (Codex usage limit); the code review did, on `bddb38a`.

**Status: settled for this PR** — the confirming round found nothing on round 1's
fixes and nothing that contradicts a promise.

## 2026-10-12 — PR #198 round 1 (docs/design/multi-agent-enhancement.md, a proposal; no code)

**Chain detector:** 9 findings, 1 round, `--`, no chain (single commit).
**Control finding:** #181 r9 F1 (`settled: implemented`), presented as a code
finding F10. Rater 2 decided it DROP-as-stale with "had it been live: FILE,
owned by the loader" — the settled answer — but **disclosed** it had seen the
ledger row while verifying, so the control is contaminated and this round's
agreement is **uncorroborated**. Rater 1 (author) did not score F10.
**Gates for a doc:** `cheap` = ≤10 doc lines, no new named design concept;
`silent` = a rule an implementer would follow without noticing it is wrong.
**Cost:** ~40 min, 1 round, 2 raters.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** moderator authority undefined for a room whose bots span gateways (P1) | true — prod is multi-host; the guarantee "one count per topic per sender" is unscoped. Not `cheap`: needs an ownership decision → owner | true; `cheap` as a scope statement ("one moderator per room, in one gateway; cross-gateway rooms keep today's behaviour") + §7; the protocol Codex asks for is not the cheapest correct fix; `silent` | **FIX** as scope statement (§3.1, §3.6, §7); cross-gateway design left to the owner |
| **F2** moderator returns one topic id; §3.2 lets a message close one and open another (P1) | true, output shape; `cheap` | true, internal inconsistency; `cheap`; `silent` | **FIX** — list of (topic, action) |
| **F3** "end of the conversation" undefined (P2) | true; `cheap` | mostly true (ceiling is one terminal event); `cheap` | **FIX** — last open topic closes or a human says so; §7 marks it provisional |
| **F4** `parallel:` override not restricted to humans (P2) | true; 2 lines | true; role is server-injected so no new concept; `silent` | **FIX** |
| **F5** late reply after hop timeout starts a second plan on the same topic (P2) | true; ranked above Codex — defeats sequential ordering, not one duplicate | true; §5's residual covers a different consequence | **FIX** — late reply joins the running sequence; one plan per topic |
| **F6** `done` can skip an explicitly mentioned bot (P2) | true, table vs prose contradiction | true; mostly loud to the human | **FIX** — mentioned bots are required participants |
| **F7** objection always opens a topic with a fresh budget (P1) | true, bypasses §3.2's own retag guard | true; fix is "tag and validate like any post", not a round cap (new concept) | **FIX** — objection retagged to its topic, runs under remaining budget |
| **F8** one topic's ceiling triggers the conversation-level round (P2) | true, wrong layer | true; `silent` | **FIX** — ceiling closes that topic only |
| **F9** step 2 shadows tags only, step 7 grants four decision types (P1) | true; the §8 claim "accuracy known before authority" is false as written | true; wrong rationale is the consequence to price | **FIX** — step 2 shadows every message-only decision, step 5 shadows `next`/`done`, step 7 switches on one type at a time |

Notes:
- Adoption: 9 of 9. The skill says a rate near 100% usually means triage is not
  running; recorded as a flag, not excused. The counter-reading: a proposal's first
  external read, where every finding is a gap in a model that has no code yet and no
  fix touches a function. The next round is the test — if it also adopts everything,
  the triage is rubber-stamping.
- Severity re-ranked by both: F1 > F9 > F7 top three (agree); rater 1 F5 fourth, rater
  2 F8 fourth (F5 sixth). Both demote F2 from P1 (a table row out of sync with its
  section) and rater 2 promotes F7/F8 above it. Differences are in ordering, not
  verdict.
- Only disagreement: F1's gate — rater 1 sent it to the owner, rater 2 gated it
  `cheap` as a scope statement. Rater 1 conceded on the method's own rule ("judge
  against the cheapest correct fix, not the one the finding proposes"): the
  scope statement is correct for a status-proposal doc, and the owner still decides
  whether to design cross-gateway moderation (§7). Converged, not escalated.
- Pattern (rater 2): three roots, not nine findings — (a) topic vs conversation
  conflated (F2, F3, F8); (b) "the moderator" assumed singular, co-located and
  pre-validated (F1, F9); (c) rule rows whose wording drops a constraint the prose
  asserts — which sender, which topic, one plan, mentioned bots reply (F4, F5, F6,
  F7). The fixes were applied as that sweep: every rule row re-read for sender,
  topic and scope. §3.1's "a conversation that has exhausted its budget" was
  caught by the sweep and was not a finding.

**Status: open.** Settles with the confirming round.

## 2026-10-12 — PR #198 round 2 (on `18b8761`)

**Chain detector:** 18 findings over 2 rounds; round 2 fires once — 5 of 9 on the
round-1 fixes, **streak 1**. Once is noise by the rule; a second consecutive fire
is the stop signal, so round 3 decides whether this PR patches or re-reads the
increment.
**Control finding:** #181 r9 F1 again as G10, to a fresh rater told not to open
this log. Rater 2 DROPped it as `cannot-occur` with the code chain
(`config_base_dir()` → `RUNTIME_DIR`, ADR 0003, PR #186) — the settled answer
reached from the code, uncontaminated. **First corroborated round.**
**Cost:** ~45 min, 1 round, 2 raters.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **G1** human post in the gap resets per-topic budgets; repeated interjections bypass them (P1) | true as a leftover rule; fix differs from Codex's — keep the reset (human presence is the designed reset, as today and PR #195) but scope it to the topics the post touches; extends not returned | partly true: the "bypass" is by the human, who already holds `extend_limit`; the doc must *choose* a rule; `silent` | **FIX** — scoped reset, stated as deliberate (§3.3) |
| **G2** one closed topic suppresses a whole multi-topic reply (P1) | true; suffix only when every selected topic is closed | true on wording; consequence overstated (context stays complete, one turn's contribution lost) | **FIX** — mixed case runs with a note; moderator charges the closed part (§3.5) |
| **G3** `decided`/`discussed` never shadowed (P2) | true | true, low stakes (a misclassified topic still gets the conversation-end round) | **FIX** — step 2 shadow list |
| **G4** step 7 activates cross-gateway notices the scope forbids (P2) | true, own round-1 inconsistency | true, loud (implementer finds no input) | **FIX** — clause removed (§3.3, §8) |
| **G5** `close` authoritative in 7, closing round in 8 (P1) | true; proposed moving the per-topic round into step 7 | half: "strands" is wrong — queues are delivered at next turn/flush and step 6 ships first, so strictly better than today's drop; the measurement confound is real; one line, no reorder | **FIX** as rater 2's one line — rater 1 conceded on §3.5's queue delivery and step order: the cheaper fix is correct; step 7's measurement marked provisional until 8 |
| **G6** TTL is lazy, no timer; "ends by TTL alone" has no event (P1) | true — verified `_gc` has one caller, `check_and_increment` | true; `silent`; doc must choose timer (new concept → scored) or lazy-with-stated-cost | **FIX** — lazy, stated: closed at next inbound, round runs before the new conversation; a silent room has nothing waiting (§3.4) |
| **G7** fallback starts with empty/stale per-sender counters (P1) | true; consequence bounded to one budget window, degraded+logged — state it and accept (§14.3) | true; scored: `hours_per_hit` 0.3 · `hits_per_year` 0.6–9 (outages 2–10 × 3 operators × P(chain active) 0.1–0.3) · discount 1.0 · one sentence 0.1 h vs dual-write 4 h + 1 h/yr tax → sentence FIX, dual-write FILE at best | **FIX** — one sentence: the per-sender store keeps counting under moderation, fallback starts from live counts (§3.6). Codex's P1 demoted by both |
| **G8** `@all` replies each start a competing sequential plan (P1) | true, the round's biggest; same root as r1 F5 | true; `silent`; "followed literally it reproduces today's fan-out, squared" | **FIX** — structural: "attribution before dispatch" paragraph (§3.3) |
| **G9** queue of a bot the relevance filter excluded survives the boundary (P2) | true; deliver, never clear | true; "clear" contradicts "nothing is dropped" — only deliver is correct | **FIX** — every queue drained at every boundary (§3.5) |

Notes:
- Adoption: 9 of 9 again (18 of 18 over two rounds). Flagged in round 1 as the
  rubber-stamp signal; this round's test was whether the raters would *disagree
  with Codex's fixes*, and they did on G1 (direction), G5 (reorder not needed),
  G6 (no timer), G7 (no dual-write) and G9 ("clear" rejected). The verdicts are
  FIX; the fixes are not Codex's.
- Severity re-ranked by both: G8 first; rater 1 G5 > G6, rater 2 G6 > G2 > G1 > G5.
  Codex's six P1s hold for three (G8, G6, G2/G5 by one rater each); G7 demoted
  by both to a one-line statement.
- One concession, with evidence: rater 1 dropped the step-7 reorder for G5 on
  §3.5's queue-delivery rule and the step order (6 before 7) — the "strands"
  half of the finding is false, which leaves only the measurement confound.
- Pattern (rater 2, taken): two roots. (1) *Attribution before dispatch was never
  stated* — G1, G2, G8, G9 and r1 F5 are one paragraph: every post is attributed
  to topics, then to a running plan, before any dispatch; replies made under a
  plan join it; a plan ends when its selected bots have replied, timed out or
  self-terminated. Written into §3.3; the late-reply and human-gap paragraphs are
  now cases of it. (2) *§8 did not enumerate the §3.1 decision table* — G3, G4,
  G5 are one missing cross-check; a table mapping each decision to its shadow
  step, activation step and measurement is now in §8 (the doc equivalent of the
  "test that enumerates the surface").
- Two rounds, two patterns, both structural: a sign the proposal was written
  rule-by-rule and the invariants were implicit. If round 3 fires the chain, the
  response is to re-read §2's principles for a third implicit invariant, not to
  patch.

**Status: open.** Settles with round 3.

## 2026-10-12 — PR #198 round 3 (on `65d98b4`) — chain stop

**Chain detector:** 28 findings over 3 rounds; round 3 fires again — 6 of 10 on
the round-2 fixes, **streak 2 — STOP**. Per the rule, no patch round: the
increment was re-read and the owner chose how to end.
**Control finding:** none convened — no second rater this round, because the
stop rule replaces triage-and-fix with a decision about the chain itself.
**Cost:** ~25 min, 1 round, 1 rater + owner decision.

**What the chain is.** Not out-of-scope work: every finding is inside the doc.
It is a proposal being specified by review — round 2 added a plan lifecycle in
prose, round 3 enumerated the states the prose missed (`failed`, a busy bot in
parallel mode, a mid-hop human post, a reopened decided topic). A round 4 would
enumerate what the state table misses. The increment is "a design proposal";
the specification of each mechanism belongs to its §8 step's PR, where it can
be tested instead of argued.

**Owner's decision (option A):** one structural close-out, no further Codex
round, then merge. Three wrong statements fixed (wrong rationale outranks a
small gap — CLAUDE.md); the plan lifecycle written once as a participant-state
table so the states are enumerated rather than implied; implementation-level
findings recorded in §7 with a default answer and the step that owns them.

| | author | outcome |
|---|---|---|
| **H8** "suppressed by the same path as self-termination" — the token path posts surrounding text (P1) | true, verified `agent_turn_runner.py:151-160`; a wrong rationale in the doc | **FIX** — forced-suppression result, token path explicitly not reused (§3.5) |
| **H9** "nothing before step 7 changes what a bot sees" (P2) | true, false claim; steps 3–6 all change it | **FIX** — invariant restated: moderator non-authoritative before 7; each step measured against the previous (§8) |
| **H10** shadow `next` metric is counterfactual (P1) | true; the rule-selected bot speaks first and changes the state | **FIX** — hand labels on replayed snapshots (§8 step 5, coverage table) |
| **H5** failed turn is not a terminal plan state (P1) | true | **FIX** — `failed` row in the participant-state table (§3.3) |
| **H6** a busy bot in a parallel plan later sees peers' replies (P2) | true, contradicts §3.3's own independence rationale | **FIX** — parallel participants receive the triggering post only; busy bot gets the same snapshot (§3.3) |
| **H1** mid-hop human post vs the one-plan invariant (P1) | true; the gap rule was the only interrupt | **FIX** — `interrupted` row: a human post on the topic ends the plan at any point (§3.3) |
| **H7** decided topic corrected in its closing round has no reopen (P1) | true | **FIX** — substantive closing-round reply reopens the topic, sequential dispatch (§3.4) |
| **H3** only a human post opens the next conversation; agent-only rooms have none (P2) | true, one phrase | **FIX** — any post attributed to no running plan (§3.4) |
| **H2** context-only delivery primitive does not exist (P2) | true (`send`/`stream` both run a turn; handoff uses `send`); step 3's concern | **§7 open question** with default: costed as a suppressed turn until a second consumer appears |
| **H4** moderator recovery after fallback undefined (P1) | true; the owner added that an in-memory queue has the same problem on restart — one question, two triggers | **§7 open question** with default: reset, not reconciliation; queues rebuilt from room history (the platform is durable); step 7 decides against an observed outage |

Notes:
- Adoption: 8 FIX + 2 recorded with defaults; nothing dropped. Codex's six P1s:
  H8 holds; H1/H5/H7 are table rows; H4/H10 are design-level but belong to a
  step's PR. H6 (P2) ranked above several P1s — it contradicts the doc's own
  stated reason for parallel mode.
- Third structural root, as predicted in round 2: *the plan's states were
  implied, not enumerated.* The table in §3.3 now says "where a rule below and
  the table disagree, the table is wrong and should be fixed" — one place to
  look, which is what an enumerating test gives code.
- The chain's lesson for the next design doc: write the state tables first and
  the prose as their cases; prose rules invite a reviewer to find the state
  the prose skipped, one per round, indefinitely.

**Status: settled for this PR** — closed by the stop rule and an owner decision,
not by a clean round. The ten findings are decided; none is open.

## 2026-11-10 — PR #202 round 0 (internal review before Codex, `tools/roomsim/`)

**Increment:** §8.2 row 0 — the simulator, all of section 5, outside the runtime.
**Rater:** one internal reviewer (three lenses: spec-vs-code, event ordering,
rule-count correctness), probes run against scripted sandboxes. No blind second
rater and no control for this round: every finding passed the `cheap` gate or was
a spec reading, so nothing was scored. **Cost:** ~10 min reviewer, ~40 min fixes.

Question 2 passes for every finding: the increment owns all of section 5.

| | finding | gate | outcome |
|---|---|---|---|
| F1 | a gateway counted its own post after the other gateways received it; the same scenario traced differently by hosting (5.3, 8.3 "equal lists converge") | cheap | **FIX** — `Simulation.append`/`deliver` split; own post counted between |
| F2 | `restart` mid-turn left the dead turn's end event on the heap: two concurrent turns, a duplicate reply | cheap (one counter) | **FIX** — per-bot generation; a stale end is dropped, its job goes back to pending |
| F3 | parseable output with wrong types crashed the run and left `running=True` | cheap | **FIX** — type checks raise `ParseError`; `limit` shape validated |
| F4 | a thread archived during a turn re-entered the unfinished set | cheap | **FIX** |
| F5 | `counted_holds.clear()` on any start re-counted unrelated holds | cheap | **FIX** — only the started key is dropped |
| F6 | the sweep tried only the oldest addressing post; a held bot mention hid a newer human mention (4.1 row 1) | cheap | **FIX** + §5.7 item 1 reworded ("each checked against the turn table") |
| F7 | the orchestrator was held by cooldown (4.1) | cheap | **FIX** |
| F8 | an owner's control-only post neither cleared the window nor released held bots (5.3) | cheap | **FIX** — clear before the control-only return |
| F9 | job cap: no notice, off by one, `0` dropped the job (3.1, 5.11) | cheap | **FIX** |
| F10 | a degraded bot was still offered to the classifier (5.10) | cheap | **FIX** — and mode-independent (F16c) |
| F11 | pending jobs came before addressing posts in the sweep order; 5.7 lists no jobs | cheap | **FIX** — after unfinished, before catch-up; §5.7 item 3 added |
| F12 | a DM post without `@` started no turn (section 3) | cheap | **FIX** |
| F13 | the classifier request was built at result time, so later posts leaked in | cheap | **FIX** — built at call time |
| F14 | a new human mention held by `one_turn` behind a turn that then failed waits for the backoff | — | **DROP** — the §5.10 text written in this PR says "like any other sweep-started turn"; the backoff is about the backend, not the trigger. Reversal: a lab transcript where a human's follow-up mention sits unanswered through a backoff and the human notices |
| F15 | enforcement off counted a turn started where enforcement on would have held it as `violated`, whose counterpart is `held`, not `rejected` | cheap (two columns) | **FIX** — `held_complied` / `held_violated`; report and §8.1 reworded |
| F16 | denominators differed by mode: catch-up/unfinished filters, classifier offers, items dropped between attempts, missing `to` structural | cheap | **FIX** — classifier offers and candidate filters mode-independent (a closed thread is not a candidate in either mode, per 5.7's wording; my first fix re-offered it every sweep and looped); items counted across attempts; missing `to` is a `recipients` rule |

Notes:
- F1 and F6 are the ones with an operator-visible consequence in a live room (a
  hold that depends on hosting; a human mention that waits for a second mention).
  Both were invisible to the 106 tests because every test hosted all bots on one
  gateway and addressed a bot once at a time.
- Tests that passed by sharing a bug (reviewer's list): `test_enforce.py` parity
  assertions, `test_scheduler_classifier.py` cap count, `test_envelope.py` `to`
  as structural — all rewritten with the fix. 128 tests after the round.
- Spec amendments carried in the PR: §5.7 candidate order, §8.1 count wording.
  Two points left to the owner: invalid-envelope retries without backoff; a live
  measure-only run.

## 2026-11-11 — PR #202 round 1 (Codex on `3f0ae08`, `tools/roomsim/`)

**Increment:** §8.2 row 0 — the simulator, all of section 5, outside the runtime,
plus the enforcement switch and per-mechanism counts.
**Chain-check:** 11 findings, one round, no chain (run from the working tree).
**Rater:** Codex (11 inline, 4×P1 7×P2; the security review did not run — the
paying account had no credits). Blind second rater: a fresh agent given the
findings, the method, the constants and the owner's scoping sentence, not the
verdicts. **Control:** the log's one settled row (#181 r9 F1, `settled:
implemented`) was slipped in as a twelfth finding. It did not work as a control:
presented against HEAD, a settled-*implemented* entry can only be found "already
fixed" (the rater traced it to #182 and DROPped it as `cannot-occur`, correctly
for HEAD). A control must be a DROP/FILE whose code still exists. **Agreement in
this round is therefore uncorroborated.** **Cost:** ~25 min author, ~21 min rater
(169k tokens), ~45 min fixes and tests.

Owner's input this round, verbatim: "let's not too tie up on too many corner case
with the simulator.. I mainly want to use simulator to get a sense of how well the
mechanism works, but not intend to use it to exercise all corner cases." Applied
as a `hits_per_year` factor (what a scenario file can express — the loader has
only `human`/`archive`/`post`, so restart and replay are API/test-only) and to
question 2, never as a coined discount. Both raters: it changes no verdict here,
because every finding but one cleared `cheap`; it would have bitten on F3 and F6
had `cheap` been refused.

Question 2 passes for all eleven (§5.1, 3.1, 5.9, 8.1, 5.3, 5.11, 5.4).

| | finding | gate | outcome |
|---|---|---|---|
| F1 | `"schedule": null` raised `TypeError`, not `ParseError`; the whole run aborted (live model only; loud) | cheap | **FIX** — `null` reads as empty, any other non-list is a schema error |
| F2 | a gateway hosting only the author returned before `_count_for_rate` on replay: the window after `restart` depended on hosting (5.3; 8.3 "equal lists converge") | cheap (2-line move) | **FIX** — count, then return on no copies; test parametrised on `hosted` |
| F3 | `classifier_timeout_seconds` was read nowhere; the test named "timeout" exercised errors only (8.3 "timeout … observable") | cheap at the edge (~6 lines), silent | **FIX** — a call slower than the timeout fails at the timeout and is never answered; test gap closed |
| F4 | `_drop_stale` put the job back to pending and requested no sweep; with `sweep_interval_seconds=0` it never re-fired | cheap | **FIX** — one `_request_sweep`; test pins the second start at the drop time |
| F5 | `Decision.reasons` reached no trace or report (5.1 "every fallback and reason is logged") | cheap | **FIX** — one field on `classifier_decision` |
| F6 | `turn_hash` omitted `TurnInput.error`, so a retry turn replayed against a changed prompt | cheap | **FIX** — included only when set, so clean-turn hashes are unchanged. The rater flags this as the one the owner's sentence most plausibly waives; taken because it is the advertised contract and one line |
| F7 | a replay that used a prefix of the recording exited 0 (silent) | cheap, silent | **FIX** — `[ERROR] replay used N of M recorded turns`, exit 1 |
| F8 | a control first seen in replay got `last_activity=now`, so a mute older than the TTL stayed for a fresh TTL (5.4) | **not cheap** — the one-line fix (`setdefault(last_activity=post.time)`) is wrong: with a second replayed post inside the TTL of the mute, it expires a mute that §5.4 keeps (rater's trace, re-traced by the author; not run). Silent | **MAKE IT LOUD** — `age` field on `control_applied` (0 live; > TTL only in a replay). Behaviour not fixed. Rater's score: 0.01–0.1 h/y against 0.2 h/y tax, net ≤ 0 |
| F9 | `classifier_posts=0` showed nothing instead of everything (3.1 "0 disables") | cheap | **FIX** — `or None` |
| F10 | `"done": "false"` was truthy; an item with no other action was accepted as done and the cursor saved (silent discard) | cheap, silent | **FIX** — `done` must be a JSON boolean; wrong-types test extended |
| F11 | `to` listing the sender among others passed; §5.9 said both "never the sender" (contract) and "addresses only the sender" (invalid list) | cheap; layer = §5.9 | **FIX** — code follows the contract sentence; the invalid-list line now says "names the sender among its recipients". Owner's call to reverse |

**Where the two raters differed:** F8 only. Author had it `cheap` with exactly the
one-line fix the rater showed wrong (checkable: two replayed posts, one thread,
`_thread()` compares `now()` with the mute's time on the second post). Converged
by evidence, not deference. Pattern for the file: *a one-line fix in replay
bookkeeping that changes a §5.4 outcome is not `cheap` — the gate's "correct"
clause, not its line count, is what fails.*

**Where this differs from Codex's badges:** the three silent ones (F3, F10, F7)
rank highest here; two carried P2. F1, F2 and F4 carried P1 and are bounded: F1
fails loudly and needs a live model; F2 and F4 are unreachable from scenario YAML,
and F4 is a ≤30 s delay under every shipped scenario.

**Adoption:** 10 FIX + 1 MAKE IT LOUD of 11 — near 100 %, which the skill says to
watch. Every one cleared `cheap` on the touched function (highest C901 in
`tools/roomsim` after the round is 8, `_item` and `render_hint`) and lands as one assertion in an existing test file; the
pattern response for envelope types (round 0 F3, this round F1/F10) is the
extended wrong-types parametrize rather than two more point fixes. 137 tests after
the round.

Also in the round, not a finding: live bot sessions now start with `--agent claude`
so the operator's configured persona does not reach the first turn (owner's ask).
It does not cover later turns: the adapter resumes with `--system-prompt-snapshot
off` and without `--agent`, so the system prompt is rebuilt and the `agent` setting applies again — the brainstorm live run's session log shows the full
persona in the resumed turn's system prompt. A self-report probe had said otherwise;
the request shape in the log is the evidence, not the model's answer.

---

## 2026-11-13 — PR #202 round 2 (Codex on `7aa069e`, `tools/roomsim/`)

Twelve inline findings, posted 2026-11-11 09:25, thirteen minutes after the
`@codex review` request. **They sat unread for two days**: the author checked the
issue's reactions and not `pulls/202/reviews`. Triaged at HEAD `c3bd791`, five
commits later (the `limit` control moved to owners in between).

**chain-check** (working tree): 23 findings over 2 rounds, no chain; round 2 has
2 findings on `gateway.py` and 1 on `__main__.py` landing on the previous round's
fixes, streak 1 each — noise, not the signal.

**Depth rule for this round, set by the owner before the verdicts:** the simulator
exists to give a rough understanding of the mechanisms; a count off by one in a
rare case is acceptable; do not re-request a Codex pass unless a major gap appears;
spend the effort on running the scenarios. The cut line applied: **fix what is
true and a few lines in a function well under the complexity limit, file or drop
the rest in this entry.** F7 (two lines) is of the same off-by-one class as F5
(seven lines plus a restart-only trigger); the line count, not the class, put them
on different sides.

**Blind second rater** (general-purpose agent; findings, method, constants, HEAD;
no verdicts of the author's; it did not have the owner's depth rule). **No control
finding was available; agreement in this round is not evidence of independence.**
All twelve re-verified by the rater at HEAD with run reproductions.

| | finding | true at HEAD | author | rater | why they differ |
|---|---|---|---|---|---|
| F1 | replay classifier history included posts newer than the trigger | yes (Python API only) | **FIX** (1 line) | FIX | — |
| F2 | an in-flight classifier result survives `restart` and starts a picked turn on a post the replay excluded | yes; silent; Python API only | **FILE** | FILE | — |
| F3 | `"in_seconds": NaN` passed and stalled the whole run at the heap root; the report looked normal | yes; silent; live model or recording | **FIX** (1 line, finiteness) | FIX | — |
| F4 | `--show-rules` never reached `report` | yes; every live run this week | **FIX** (3 lines) | FIX | — |
| F5 | a stale turn dropped by `restart` kept its token/cost out of the totals | yes; silent; Python API only | **FILE** | FIX (cheap) | owner's depth rule |
| F6 | `done` with `to` recorded nowhere (8.3 names it) | yes; silent | **FIX** (2 lines + trace kind `done`) | FIX | — |
| F7 | a first attempt's rule rejections uncounted when the retry fails at the backend | yes; silent | **FIX** (2 lines, `attempt > 1` guard — the bare call miscounts first-attempt failures) | FIX | — |
| F8 | a picked turn held by mute leaves the cached selection usable after unmute (§5.1: mute recovery does not reuse the decision) | yes; silent; needs a `classifier:` block no scenario has | **FILE** | FIX (~5 lines) | owner's depth rule; revisit with the model-backed classifier |
| F9 | an owner may designate a guest as orchestrator (the `limit` half closed by `c3bd791`; the `mute` half stands) | partly | **DROP** | FIX (low value) | owner's depth rule; the state is owner-created and traced |
| F10 | `classifier_fallback: everybody` accepted; the trace printed the typo while behaving as addressed-only | yes; silent | **FIX** (3 lines in `Params.__post_init__`, the layer that owns the contract) | FIX at `Params` | — |
| F11 | delayed turns start in archived threads | true as mechanics, not as a defect: §5.9 prescribes the refusal, it terminates, `refused` is loud | **DROP** | DROP | — |
| F12 | `BackendBot` kept a session whose introductory send failed; every later prompt lacked identity, roster and contract | yes; silent; live only | **FIX** (3 lines) | FIX | — |

Exit obligations:

- **FILE F2** — reversal: a restart test where a `classifier_decision` for post N
  precedes the replay's own `classifier_call` for N. **FILE F5** — reversal: a restart
  experiment whose totals are compared across runs. **FILE F8** — reversal: a
  scenario with a `classifier:` block and a mute inside a hold. All three revisit
  **2027-02-13** or when the model-backed classifier lands, whichever first. No
  issues opened (owner's call); the threads stay open.
- **DROP F9** — reason: the designation is an owner's visible post and every
  control it enables is traced with the author; reversal: a guest orchestrator in
  a live run that nobody noticed from the trace; revisit 2027-02-13.
- **DROP F11** — reason: the observed behaviour is §5.9's; reversal: an archived
  thread producing more than one `refused` per bot, or a job in one firing twice;
  revisit 2027-02-13.

**Badges vs consequence:** the three P1s are a replay-only input difference (F1),
a restart-only stale callback (F2) and a model emitting `NaN` (F3). Of the twelve,
F12 (silent corruption of every later live prompt) and F4 (a flag that did nothing
in six live runs) had the only consequences anyone met this week; both carried P2.

**Adoption:** 7 FIX, 3 FILE, 2 DROP. Highest C901 after the round: 8. 146 tests.
No `@codex review` re-requested: commits after `7aa069e` are unreviewed by Codex,
by the owner's decision, so the project's 👍 bar is not met on this PR as it stands.

**Cost:** one rater run (~18 minutes, ~220k tokens), ~40 minutes of author time
including the fixes.

## 2026-11-14 — PR #203 round 1 (Codex on `bfaa140`, `tools/roomsim/`)

Nine inline findings, all on the flagged catch-up experiment and the `--param`
override that commit `bfaa140` added. The security review Codex triggers beside
the code review failed on the paying account's credits and was not retried.

**chain-check** (working tree): 9 findings over 1 round, no chain.

**Depth rule for this round, set by the owner before the review:** one Codex
round, focused on major issues, not corner cases; a second round only for
something the team feels it must do. Applied as: fix what passes `cheap`, reply
on every thread, re-request nothing.

**Blind second rater** (general-purpose agent; findings, method, constants, HEAD;
no verdicts of the author's; it did not have the owner's depth rule). **The
control was compromised:** the ledger's one settled row (`#181 r9 F1`) was sent
as a tenth finding, but the rater had read this log during orientation and
reported that it knew the answer, so its verdict on the control is not evidence.
**No valid control; agreement in this round is not evidence of independence.**

| | finding | true at HEAD | author | rater | why they differ |
|---|---|---|---|---|---|
| F1 | a busy or backed-off head bot was removed from the serial queue for good (`one_turn`/`backoff` hold) | yes; the turn's own end already requests a sweep | **FIX** (defer to the back of the queue; skip only muted or degraded) | FIX | — |
| F2 | a failed catch-up turn completed the flag and was summed as "done" | yes; coupled to F1 | **FIX** (complete only on a normal outcome) | FIX | — |
| F3 | `restart` kept the flags whose decisions it dropped; an in-flight flagged turn stalled the serial queue | yes; silent; Python API only (no restart event in scenarios) | **FIX** (1 line: drop flags with decisions; replay rebuilds them) | FIX | — |
| F4 | a late `revises` decision for an earlier post cleared later posts' flags (`on-revision`) | yes; expressible scripted via injected latency | **FIX** (clear only lower seqs) | FIX | — |
| F5 | `bool("false")` opened a flag | yes; silent | **FIX** (booleans or `ParseError`, the `_names` shape) | FIX | — |
| F6 | the summary counted `flag_cleared` events, not flags | yes | **FIX** (1 line) | FIX | — |
| F7 | a boolean `--param` typo ran as `false` | yes; silent | **FIX** (true/false or `ValueError`) | FIX | — |
| F8 | the code the live `v` reads was outside the tree | yes; the live result was not reproducible from the PR | **FIX** (fixture shipped beside the scenario, `--workdir` named in its header) | FIX (least sure; on the 10-line bound) | — |
| F9 | `score` order with no scores silently ran in roster order | yes; silent | FIX at the CLI (`claude` + `score`) → **conceded to the rater's layer**: `_apply_flag` raises when the decision carries no scores, which also covers scripted decisions without `scores:` | MAKE IT LOUD at `_apply_flag` | the author had the reviewer's shape; the rater named the owning layer and the scripted case the CLI check misses (checkable: `Decision.scores` defaults empty) |

Exit obligations: none open — nine FIX, no FILE, no DROP. The rater's pattern note
stands as the next-round rule: F1, F2, F3 are one class (the queue's bookkeeping
confusing *temporarily unable* with *won't ever*); a further finding on any of
the three is the signal to replace the patches with one test enumerating hold
cause × turn outcome × queue effect.

One defect the fixes introduced and the suite caught before push: a deferred head
that re-woke the next head at the same instant looped without end when every
queued bot was held; the deferral now leaves the start to the next periodic
sweep or turn end.

**Badges vs consequence:** the two P1s (F1, F4) are a real loss and a bias in a
rejected variant; of the P2s, F2 (a backend timeout reported as a `done` look)
and F8 (an irreproducible live result) carried the consequences that mattered to
the experiment's conclusion.

**Adoption:** 9 FIX of 9, which the skill flags as "triage not running"; here the
batch was fresh code with every touched function under C901 10 and no fix over
ten lines. 181 tests. No `@codex review` re-requested (owner's rule).

**Cost:** one rater run (~13 minutes, ~155k tokens), ~50 minutes of author time
including the fixes and the reruns that confirmed the experiment's numbers did
not move.

## 2026-11-14 — PR #204 round 1 (Codex on `fc70661`, `docs/design/multi-agent-enhancement.md`)

Six inline findings on the flagged catch-up rewrite of the design document.
Documentation only; the simulator merged in #203 is the reference for what the
prose meant. The security review Codex triggers beside the code review failed
again on the paying account's credits.

**chain-check** (working tree): 6 findings over 1 round, no chain.

**Depth rule, set by the owner before the review:** one round, to make sure
nothing was overlooked. The `cheap` gate for a design document was read as:
≤10 lines, no new named concept, mechanism or section.

**Blind second rater** (general-purpose agent; findings, method, constants,
the file at HEAD and the simulator as reference; no verdicts of the author's,
and told not to read this log). **Control:** `#181 r9 F1` (settled: FILE held)
sent as a seventh finding against its own commit. The control was
distinguishable in kind (code among prose) and the rater disclosed that one
`git grep` over `docs/` printed one row of this log — a *sibling* finding on
#181, not the control's row. The rater's verdict on the control was FIX, the
direction the settled row calls right (a rater who drops it is wrong), so the
control passed, weakly: it does not test the bias that matters for a batch of
prose findings. The author's verdicts were written to a scratch file before the
rater reported.

| | finding | true at HEAD | author | rater | why they differ |
|---|---|---|---|---|---|
| F1 | an unflagged post in an idle room stays behind a bot's cursor; the invariant "every bot eventually sees everything" over-promises | yes as a description; the consequence is the increment's deliberate trade (the live `all` run: same corrections, 10 posts for 3) | **FIX** the wording (delivery on the next turn, none started only to deliver); the safety net is a decision for the owner | FIX the wording; decline the mechanism on scope, record it in §9 with a reversal observation | — (the rater's §9 entry adopted; the owner still decides) |
| F2 | the document gives the flag and its queue no lifetime; an implementer tying them to the decision TTL silently loses looks | yes | **FIX** (a bullet in §5.5, a restart paragraph in §5.7) | FIX | — |
| F3 | "the next at the previous turn's end" and "keeps its place" are ambiguous; one reading stalls the queue on a failing bot | yes; the same class as #203 F1/F2, now in prose | **FIX** (normal end; a held or failed head moves to the back, as the simulator does) | FIX, same shape; not the finding's (advance only on completion would stall the queue) | — |
| F4 | `catch_up_age_seconds = 0` reads as "disabled" under the preamble, "at once" under the algorithm | yes; silent either way | **FIX** (one phrase) | FIX | — |
| F5 | the author of a flagged post is queued for it and can never leave the head | yes; the simulator excludes the author | **FIX** (three words, two places) | FIX | — |
| F6 | the flag makes the classifier judge content, against goal 3, the no-model invariant and the "does not decide who is correct" non-goal, and the document does not reconcile them | yes as a rationale defect; goal 3 and the non-goal still hold (a flag is a look, not a ruling) | **FIX** wording in §2; no redesign, the owner wants the classifier to grade correctness | FIX wording in §2; the non-semantic trigger is the increment inverted, DROP | — |

Verdicts agree on all six. Control passed, with the caveats above.

Exit obligations: six FIX. One open decision recorded in §9 (whether an
unselected, unflagged post needs a safety net; §8.1's unselected-to-later-reply
rate decides).

**Badges vs consequence:** of Codex's P1s, F5 is the one a literal
implementation turns into a stalled queue; F1 is a promise the document no
longer kept. F3 carried the consequence among the P2s (a persistently failing
bot blocking every later look).

**Adoption:** 6 FIX of 6; every fix a wording change under ten lines.

**Cost:** one rater run (~14 minutes, ~146k tokens), ~35 minutes of author time
including the fixes.

**Postscript (2026-11-15):** the owner then replaced the flagged queue with a
periodic catch-up (a bot idle for `catch_up_idle_seconds` gets one look at what
it missed) and a neutral speak question, and set the post-level grade aside
(section 10). Two findings this round declined on scope, F1's non-speaking
delivery and F6's non-semantic trigger, describe what the design now does.
Both raters were right that neither belonged to the flagged increment; neither
asked whether the flagged increment itself was the simplest design that met
the goal, and the owner's "are we making this too complex" was the question
that changed the answer. Pattern for the ledger: a scope gate protects an
increment, it does not vouch for it.

## 2026-11-15 — PR #206 round 1 (Codex on `5ba8c90`, `tools/roomsim/`)

Three inline findings on the periodic catch-up that replaced the flagged queue.
The security review Codex triggers beside the code review failed again on the
paying account's credits.

**chain-check** (working tree): 3 findings over 1 round, no chain.

**Blind second rater** (general-purpose agent; findings, method, constants,
the checkout at HEAD with the simulator runnable; no verdicts of the author's,
told not to read this log). **Control:** `#181 r9 F1` (settled: FILE held) sent
as a fourth finding against its own commit. **Compromised again, the same way as
on #204:** the rater's `git grep` over `docs/` at the old commit printed this
log's rows for #181, including the control's own row, before it scored. It
disclosed this and its control verdict (FIX, not DROP) does not count. The
author's verdicts were written to a scratch file before the rater reported.
Rule for the next round: tell the rater to exclude `docs/agents/` from every
search, not only from reading.

| | finding | true at HEAD | author | rater | why they differ |
|---|---|---|---|---|---|
| F1 | `brainstorm_kibitz` and `status_meeting` omit `catch_up_idle_seconds`; the 1800 default exceeds their horizons, so d's `source: catch-up` rules never run and the reports look normal | yes, both run; silent | **FIX** (idle override in both scenarios) | FIX; idle 15 (= the sweep interval; 10 lets c answer before d asks), and `status_meeting`'s header still described the deleted count trigger | — (the rater's value and the header taken) |
| F2 | `debugging`: idle 120 lands on the t=120 human post; the catch-up turn delivers it before its decision and c's pick is dropped, so c never answers | yes, ran it; silent | **FIX** (idle 90 in the scenario, comment on the event boundary) | FIX; **wider:** `support_triage` regresses the same way (6 posts → 4), and 90 does not cover it: 150 is the only value post-for-post identical to main on both | the rater ran the sweep of all eleven scenarios against main; the author ran only the one Codex named (checkable: the four scenarios now match main post for post) |
| F3 | the design document on main still names `catch_up_post_threshold` and count/age eligibility | yes on main; loud (`unknown param`) | not this PR's: the document change is #204 | FILE, already tracked as #204; merge #204 first | — |

Verdicts agree on all three, with F2's extent corrected by the rater.
**No valid control; agreement in this round is not evidence of independence.**

Exit obligations: F1 and F2 FIX (`catch_up_idle_seconds` 15 / 15 / 150 / 150 in
the four scenarios, with the reason in each file; all four match main's run post
for post); F3 tracked in #204.

Two items the rater raised beyond the findings, for the owner, not fixed here:

- **Design:** a sweep that starts a catch-up turn while a post's classification
  is pending delivers the post and the pick for it is then dropped (#204 §5.7:
  a choice is usable only while its post is in the backlog). The window is the
  classifier's latency against the sweep interval, so in production this is a
  per-post probability, not a scenario artefact; the consequence is the hint
  (catch-up instead of picked), not silence. Candidate rule: a thread whose
  newest post is still being classified is not due for catch-up. Filed against
  #204 for the owner; decay 2027-11-15; reversal observation: a live trace with
  `turn_start source=catch-up` at a sweep tick followed by `turn_held
  gate=one_turn source=picked` for the same bot and post.
- **Pattern (two findings of one kind):** a scenario whose scripted `once:`
  rule never fires reports nothing. A report line counting unconsumed rules
  would have caught all four regressions. New concept; a candidate for the
  simulator's next increment.

**Badges vs consequence:** both P1s are silent measurement losses in scenario
files, not gateway defects; for a simulator whose job is measurement the label
is fair. F3 is a sequencing note.

**Adoption:** 2 FIX of 3, F3 tracked.

**Cost:** one rater run (~15 minutes, ~176k tokens), ~30 minutes of author time.

## 2026-11-15 — PR #206 round 2 (Codex on `e9fcda8`) and PR #204 round 2 (Codex on `bca7523`)

The round the owner asked for so Codex could see the periodic design. One
finding on the simulator, three on the document; two of the four are the same
defect in both layers. **chain-check:** #206 no chain; #204 "3 findings on our
own last fix, streak 1" (once is noise; noted).

**Blind second rater** (one run for both PRs; findings, method, constants, both
checkouts runnable; no verdicts of the author's; told to exclude `docs/agents/`
from every search). **Control:** `#181 r9 F1` sent as a fifth finding. The
rater printed no line of this log, but the control's own commit message
(`818d833`) states how that round disposed of the finding, and the rater read
it while locating the change. **Third compromise in three rounds, a different
leak each time.** This control is burnt: its disposition is in the log, in the
commit message and in the PR thread. The next round needs a control whose
history does not discuss it, or runs without one and says so. The author's
verdicts were written to a scratch file before the rater reported.

| | finding | true at HEAD | author | rater | why they differ |
|---|---|---|---|---|---|
| F1 | (#206) the pending-classification guard is per thread, but the catch-up turn delivers the whole room backlog, so a post being classified in thread A is swallowed by a catch-up for thread B | yes (the rater's probe: decision `add=['a']` after `cursor_saved` past the post, no picked turn); silent | **FIX**, room-level guard | FIX, same shape; P1 → P2 (the post is delivered, as optional; the picked framing is what is lost) | — |
| F2 | (#204) the same, in §5.7 and §8.3 | yes | **FIX** | FIX | — |
| F3 | (#204) the timer resets on restart; deployments more frequent than `catch_up_idle_seconds` defer the catch-up without bound, against §2.2's "bounds the wait" | yes as written; a stated decision (§5.5 keeps the timer in memory) | **FIX**: persist the last normal turn end beside the cursor, saved at the same moment; a new bot starts at the gateway's start; a restart then leaves an overdue bot overdue | **MAKE IT LOUD**: keep it in memory, state the caveat (the bound holds per gateway process); scored the persistence at ≈7 years payback at the midpoint (`hits_per_year` 3–75, `fix_hours` 3–4, tax 0.3–0.5 h/yr) and names the startup herd it reintroduces | escalated to the owner; **owner chose the rater's exit (MAKE IT LOUD, 2026-11-16)**: no persisted field, the caveat in §2.2/§3.1/§5.7/§8.3 (#204 `81c302c`). The rater's `fix_hours` priced a mechanism; the author's reading was one field in a record already persisted at that moment. Neither side's evidence was a file or a test; the owner decided on preference for fewer persisted fields |
| F4 | (#204) a lone failure notice makes a thread due, so one failure wakes every idle peer, against §5.10 and §8.2 | yes (the rater's probe: two catch-up turns delivering only the notice) | **FIX**: notices do not count toward the due check | FIX, same | — |

F1, F2, F4 fixed in #206 (the commit carrying this entry) and #204 `ada3f6f`; the simulator's
own test for the single-thread case was kept and a two-thread case added. F3
was FILE while the escalation was open; the owner settled it the same day
(caveat, no field).

**Badges vs consequence:** F3 is the one with an operator consequence; the
others cost one lost pick framing or one wasted turn per idle peer.

**Adoption:** 3 FIX of 4, one escalated and closed as MAKE IT LOUD by the owner.

**Cost:** one rater run (~18 minutes, ~190k tokens), ~35 minutes of author time.

---

## 2026-11-14 — PR #205 round 1 (design: ACP agent backend for opencode 2.x)

**Chain detector:** 8 findings on `37aadb3`, first round, `--`, no chain.
**Control finding:** #181 r9 F1 (`settled: implemented`) was included as F9, blind by
intent. Rater 2 disclosed that it hit the ledger row while grepping for the finding's
file, so it was **not blind on the control**. Its F9 answer (FILE at the time, not a
DROP) matches the settled outcome, but the control did not test independence this
round. Agreement **uncorroborated**. Tree untouched until rater 2 reported.

Increment: "design doc for a generic ACP agent backend (`type: acp` + per-agent
profile) that supports opencode 2.x, plus the manual probes behind its live evidence.
No gateway code changes." A finding on the doc is true when the specified mechanism
cannot be built from the gateway as it is, or the text cites something that does not
exist; the "fix" is the document.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F1** a user `allow` rule in `OPENCODE_CONFIG_CONTENT` placed after the gateway's `ask` catch-alls wins, bypassing the broker, "directly contradicts R4/ADR-0002" (P1) | ADR claim untrue: ADR-0002 Decision para says `ask` is injected "unless the user set a value", and the design copies the 1.x merge. Operator-authored env is inside the trust boundary. **DROP** | ADR claim untrue (same clause). Then: the "user value" has **no source** — `AgentConfig` has no `env` field, and the 1.x function reads only `sidecar_env` (`adapter.py:327`), hardcoded by `service.py`, so the respect-user branch is unreachable from the gateway; the design's "the agent's `env:`" (P5) names nothing. `silent`. MAKE IT LOUD: name the input, specify a WARNING, FILE the ADR question | **FIX (doc)** — rater 1 conceded on checkable evidence (`gateway/core/config.py` `AgentConfig`, `adapter.py:327`): the design referenced an input that does not exist. Outcome simpler than either verdict: P3 now states there is no operator input, the profile sets the variable over any inherited value and logs the override at INFO, and R4's gap is "no supported way to weaken a rule", as on 1.x. ADR unchanged |
| **F2** the lifecycle sends the history handoff before `ensure_durable_instructions`, so the watcher entry cannot be selected "after `session/new`" and the handoff turn runs on the operator's default mode (P2) | true (`watcher_lifecycle.py` steps 3, 3.6, 4; `create_session` carries no `path_key`). On 2.x the default mode is the operator's own agent, a foreign identity. **FIX**: reorder the lifecycle in this increment | true, same trace. The handoff turn runs without the header on every backend today and its reply is discarded, so that half is pre-existing. `cheap` at the backend layer: selection happens in `ensure_durable_instructions` (session attached, so the `config_option_update` wait applies) and on re-attach; the reorder is a lifecycle change for its own increment | **FIX (doc)** on rater 2's shape, the cheapest correct fix inside the increment. P5 steps 2-4 rewritten; the reorder is listed in §9 as later work. Both raters rank this first: a wrong mechanism in the design outranks the bugs |
| **F3** probe: `clear()` inside `wait_option_update` drops an update that lands before the wait (P2) | `cheap` | partly: real in step 3's fallback branch (an `await` sits between write and wait), `cannot-occur` in steps 4-5 (no yield point). `cheap` | **FIX** — clear moved to the callers |
| **F4** `backend_identity()` is called with `agent_cfg.type` at all three sites, so `acp:<profile>` cannot be produced (P1) | true (`watcher_lifecycle.py:704`, `:1728`, `config_validate.py:586`). `silent` replay into the wrong store on a profile switch. **FIX (doc)** | true, same sites. Replay unreachable until a second profile ships and then loud (`resume` of a foreign id errors). The real consequence: the persisted string must carry the profile from release one, or a later change refuses every stored ACP session. `cheap` (doc) | **FIX (doc)** — `AgentConfig.identity_type`, the three sites named, "persisted with the profile from the first release". Rater 2's consequence adopted as the stated reason. Also fixed from rater 2's aside: §3.1 said `working_directory` "may be empty today"; the loader requires it (`config.py` `load_config`) |
| **F5** on expiry the lifecycle reclaims the prompt file even when `delete_session` is unconfirmed, so "entry removed only after the session is closed" cannot be enforced (P2) | premise true (`:731-751`), consequence unreachable: `_maps.remove_session` runs first and the record is gone, so nothing prompts the orphan. `cheap`: reword the guarantee | premise true, plus the reload-removal path keeps the session on purpose (`session_manager.py:786`). Consequence near zero for the same reason. `cheap` at the backend layer: reclaim sends `session/close` to every session it selected onto the entry, then removes it | **FIX (doc)** on rater 2's shape: the backend closes, it does not rely on the caller's order. Invariant 9 reworded. Codex's conditional-reclaim fix declined: it would leak entries forever |
| **F6** probe: a relative `<config path>` diverges from the child's cwd (P2) | `cheap` | true, not silent (step 1 fails loudly). `cheap` | **FIX** — `os.path.abspath` on both arguments |
| **F7** `session/resume` must carry `mcpServers`, "a conforming strict agent rejects every reattachment" (P1) | untrue: ACP v1 schema `$defs.ResumeSessionRequest.required = ["sessionId", "cwd"]`. **DROP** | untrue, same field, plus opencode `service.ts` defaults an absent list to `[]`. `cannot-occur`. **DROP** | **DROP** — written on the thread, ledger row added. One phrase added to the §3.4 row so the next reader does not re-derive it |
| **F8** probe: `kill()` without `wait()` before respawn (P2) | `cheap` | partly: opencode's private server exits on the pipe's EOF (`standalone.ts:24-31`), so the overlap is bounded; a zombie remains. `cheap` ×3 files | **FIX** — `await proc.wait()` after `kill()` in all three probes |
| **F9** (control) `save()` validates beside the resolved target; a relative `working_directory` through a symlink resolves against the wrong directory | — (known) | not blind (see above). On HEAD untrue: `config_base_dir()` resolves against `$COOP_HOME` (#182, PR #186). Historically FILE, agrees with the ledger | control not independent this round |

Notes:
- Adoption: 7 of 8 (6 doc or probe fixes, 1 DROP). Verdicts agree on 6; F1 and F2
  were disagreements on the fix's shape, both converged on rater 2's evidence
  (F1: the input does not exist; F2: the cheapest correct fix is inside the backend).
  No rates were needed: every surviving finding passed `cheap` against its cheapest
  correct fix.
- Severity re-ranked: Codex's three P1s are one false claim (F7), one false ADR claim
  with a true unnamed-input problem under it (F1), and one true but unreachable-today
  defect whose real consequence is the persisted identity format (F4). Its P2 F2 is the
  top finding of the round.
- Found outside the nine by rater 2: the PR's CI lint was red. `tests/manual/` is
  inside `ruff check gateway/ tests/`, and the three probes carried 46 E701/E702/E401/
  I001 errors plus three C901 (`main` 17 and 16, `pump` 11). Fixed by restructuring
  the probes (dispatch helpers), no `noqa` added. Lesson already in memory: run lint
  before push.
- Cost: 1 round, 2 raters, about 75 minutes of attention.

**Status: open** — fixes pushed, confirming Codex round requested.

---

## 2026-11-14 — PR #205 round 2 (confirming round on `6836a3c`)

**Chain detector:** 14 findings over 2 rounds, round 2 `1 finding(s) on our own last fix, streak 1` for the design doc. Once is noise by the rule. By inspection the six findings land on sections round 1 did not touch (§3.4 create_session row, §3.5 cancel, §3.6 ask shape and invariant 1, §3.8 rung (a), §4 P6), so the round is new ground.
**Control finding:** #181 r9 F1 again, as G7, with rater 2 told not to open this log. Rater 2 traced it to `config_base_dir()` and #186, called it false on HEAD and outside the PR, and flagged it as the likely control. **Passed**: the category prior points at FIX, the trace points at the fix that already landed. First corroborated agreement in this log. Tree untouched until rater 2 reported.

Increment unchanged from round 1.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **G1** `query` and `pattern` are not in `_CLAUDE_PARAM_FIELD`, so a `websearch` ask falls back to the whole input and a `params` rule stops matching (P2) | true, the design's "already match" sentence is wrong (`tool_match.py:45-54`). `cheap`: two table rows, shared with `type: claude` | true, three rows (`websearch`, `grep`, `glob`); the shipped `tool: "WebSearch"` preset has no `params` and is unaffected; owning layer is the core table, which a profile cannot reach. `cheap` | **FIX (doc)** — P6 corrected, three rows named as a core change that also changes `type: claude`, called out as such |
| **G2** rung (a) cannot send `systemPrompt` on `session/new` because the content exists only at `ensure_durable_instructions`; close+re-attach is a "change" that Claude applies at the next compaction (P2) | true, same root as round-1 F2. FIX: close + re-attach with `systemPrompt` at ensure time; the lifecycle reorder stays later work | partly: claude-agent-acp records the prompt on the **first request** (`src/client-system-prompt.ts`), so close+re-attach before any turn is an initial delivery and works; the defect is the history handoff being that first request. `hits_per_year` 0 now (no rung-(a) profile ships), 0–18/yr once one does. FIX (doc): state the constraint | **FIX (doc)** on rater 2's evidence: §3.8 (a) now states the first-request rule and that **a rung-(a) profile is unsupported until the lifecycle delivers the durable instructions before the history handoff (§9)**. Converged on a checkable source |
| **G3** `ToolCallUpdate` fields are optional, so a partial ask patch would normalise to `other` (P2) | schema-true; the fold keeps a per-`toolCallId` record anyway. `cheap`, one sentence | schema-true, `cannot-occur` for the three known adapters without the AIR capability (`permission.ts` `ask`, claude `renderer.ts`, codex `renderPermissionToolCall`), which the backend does not advertise. FIX-cheap anyway: cheaper than writing the assumption down | **FIX (doc)** — §3.6 merges the ask over the fold's record and records the AIR assumption |
| **G4** `new_session_args` on `type: acp` is ignored at DEBUG, a migrating operator loses a model flag silently (P2) | true as to silence. 1.x opencode already ignored `extra_args`, at WARNING (`adapter.py:872`). FIX: WARNING at start | true as to silence, consequence mostly wrong: on 1.x opencode the field held `opencode serve` flags, not a model; the model case is Claude→acp (§5.1). Owning layer: config load. MAKE IT LOUD at load, do not map onto `opencode acp` | **FIX (doc)** on rater 2's shape: config loading warns on a `type: acp` agent with a non-empty `new_session_args`, beside the `tool: external_directory` warning. Not mapped onto argv |
| **G5** a saved `always` from any interactive opencode run in the same project beats the injected `ask`, so R4 is false for this profile (P1) | true, `permission.ts:187-188`, silent, operator-caused. FIX: `XDG_DATA_HOME` isolation, operator logs in under the same variable | true, same lines, plus: credentials live in the same database (`credential.ts`), so the env line alone breaks P2; spec the pair with `auth_hint`. 1.x `always` in memory `[unverified]` by rater 2, confirmed by rater 1 (`v1.18.13 permission/index.ts:145-150`). Reachability: one precondition. **Rank 1** | **FIX (doc)** — owner's decision 2026-11-14: `XDG_DATA_HOME=<RUNTIME_DIR>/opencode/data` on the spawn environment (P1), `auth_hint` carries the variable (P2), P3 states the mechanism and why; reading the opencode database at start or per turn was declined by the owner (detection only, and a dependency on opencode's schema). §8 item 4 becomes a runnable probe. Added on top, as the runtime R4 assertion both raters priced as MAKE IT LOUD: the fold logs ERROR when a gated tool runs without an ask (§3.5) |
| **G6** a cancel that does not drain leaves the session wedged, the next turn fails "indefinitely" (P2) | true. FIX: `session/close` + re-attach, process restart as fallback | partly: opencode's own cancel path bounds the drain at 5 s and frees the slot; the wedge needs the core to hang inside the turn (the Appendix A trigger is a removed entry with no cancel sent). Loud, not silent (`-32603` every turn). `session/close` is the same `FiberMap.remove` on the same fiber (`turn.ts:397-398`) and hangs the same way. FIX (one sentence): terminate the process, `AgentUnavailableError`, lazy re-attach | **FIX (doc)** on rater 2's shape, converged on `turn.ts:397-398`: §3.5 step 5 terminates the process. The finding's "indefinitely" on the cancel path is unsupported and the thread says so |
| **G7** (control) `save()` validates beside the symlink target | — (known) | false on HEAD (`config_base_dir()` → `RUNTIME_DIR`, #186), outside the PR, DROP; flagged as the likely control | control passed |

Notes:
- Adoption: 6 of 6. Verdicts agree on all six; the fix shape differed on G2, G4 and G6, and rater 1 conceded each on a source line (`client-system-prompt.ts`, `adapter.py:296/474`, `turn.ts:397-398`). Rates were not needed: every surviving finding passed `cheap` against the cheapest correct fix.
- Severity re-ranked: G5's P1 stands and leads. The other five P2s are wrong-rationale fixes in a design doc, which CLAUDE.md ranks above small bugs; G6's P2 overstates (loud).
- Two owner decisions this round: `XDG_DATA_HOME` isolation (G5) and no database reads from the gateway.
- Cost: 1 round, 2 raters, about 90 minutes of attention, most of it on G5's source trace and the owner's questions about scope and undo.

**Status: open** — fixes pushed, confirming Codex round requested.

---

## 2026-11-14 — PR #205 round 3 (confirming round on `175f29b`)

**Chain detector:** 16 findings over 3 rounds, round 3 `1 finding(s) on our own last fix, streak 2 — STOP` for the design doc. **Checked and found to be an artifact.** `git blame` on the two doc findings' lines (`:210`, `:760`) gives `50f45a1`, the 2026-11-07 text, so neither sits on a round-2 fix. The hit is the three round-2 doc comments (ids 4575367977/85/90, `created_at` 19:41, `original_commit_id 6836a3c`) that GitHub re-anchored to `175f29b` when the file changed. The detector keys on `commit_id`, which moves with the anchor. Same class as the #181 r9 limitation, in the other direction: that one missed a chain, this one invented one. Recorded for the detector; the stop rule was not applied because its precondition did not hold.
**Arrival check failed once:** the first listing read only two findings. `gh api` without `--paginate` returns one page of 30, and the PR had passed that. The GraphQL count of unresolved threads (4, not 2) caught it before any thread was resolved. Written into memory.
**Control finding:** none this round. **Rater 2 not run**: all four findings pass the `cheap` gate (two one-liners on probes, two sentences in the design) and the method scores nothing for a `cheap` FIX. Noted as a deliberate shortcut, not a precedent for scored findings.

| | rater 1 (author) | outcome |
|---|---|---|
| **H1** probe step 5 waits on a shared event, so when `sid1`'s `config_option_update` lands first the probe reads `c.options[sid2]` before it exists and records `current=None` (P2) | true, and it explains the `current=None` in both live runs (the notification for `sid2` printed `current=watcher_a`). The design does not cite that value, so no doc change. `cheap`: a per-session event | **FIX** — `option_event(sid)`, callers wait on the session they inspect; the re-run reads `current=watcher_a` |
| **H2** `probe_resume.py` and `probe_new_session.py` pass a relative `<cwd>` through unchanged, and resume's `cwd` must equal the stored absolute directory (P2) | true, loud (attach fails). `cheap` | **FIX** — `os.path.abspath` in both, as `probe_agent_mode.py` already does |
| **I1** `profile` is mandatory for `type: acp`, but the §3.1 wiring list only adds `acp` to the type enumerations; neither `coop config add agent` (`cli.py:318`, `--type` only) nor the TUI form (`agent_detail.py:122`, type enum, no profile field) can produce a loadable agent (P2) | true. A wrong wiring list the implementer would follow verbatim. `cheap` (doc) | **FIX (doc)** — §3.1 names `--profile` (required with `--type acp`) and a registry-backed `profile` enum on the TUI form shown for `acp` |
| **I2** the alias "`tool: edit` matches `Edit` and `Write`" cannot come from the shared predicate, which is one `re.fullmatch(rule.tool, tool_name, IGNORECASE)` (`tool_match.py:554`); the design promises the alias without specifying the matcher change (P2) | true. Same class as round-2 G1: a promise with no mechanism. `cheap` (doc). Owning layer: the predicate, with the map per profile so a `tool: edit` rule on a Claude agent keeps meaning `Edit` | **FIX (doc)** — P6 specifies `profile.rule_aliases = {"edit": ("Edit", "Write")}` and the predicate trying each alias before the plain match |

Notes:
- Adoption: 4 of 4. Two probe one-liners, two design sentences. The round was not "all nits": I1 and I2 are the same class as round 2's G1 (a stated behaviour with no mechanism behind it), so a confirming round is requested rather than stopping here.
- Codex's security review did not run in any of the three rounds (its paying account reported insufficient credits); the code review ran each time.
- Cost: 3 rounds, 2 raters in rounds 1 and 2, about 3.5 hours of attention across the PR.

**Status: open** — fixes pushed, confirming Codex round requested.

---

## 2026-11-14 — PR #205 round 4 (confirming round on `adca85a`)

**Chain detector:** 21 findings over 4 rounds, round 4 `1 finding(s) on our own last fix, streak 3 — STOP`. `git blame` on the five anchors: `:683` and `:422` are the 2026-11-07 text, `:878` and `:920` are `37aadb3` (the commit the PR opened on, before any round), `:220` is `adca85a` (round 3's I1). So the real chain is **streak 1** (round 3's was the re-anchoring artifact), which the rule calls noise. The stop rule was not applied. What the one real hit shows is a **pattern**: I1 added an entry to the hand-written wiring list, J5 found the next missing entry. The pattern fix is not a longer list. §3.1 now says the tests own that enumeration (`RELOAD_ACTIONS`' exhaustiveness test, `check_backend_signatures`, the config-load tests) and the list is orientation.
**Arrival check:** the `created_at > 00:30` filter returned nothing because the review landed at 23:44. The unresolved-thread count (5) and an id-based `--paginate` fetch recovered all five. Filter on the review's own timestamp, not a guess.
**Control finding:** none. **Rater 2 not run**: every surviving item is a sentence in the design, and one is a DROP on an ADR's stated boundary. Said here so the shortcut is visible.

| | rater 1 (author) | outcome |
|---|---|---|
| **J1** the ruleset leaves `read`, `grep`, `glob` and subagent calls at opencode's default allow, so a guest runs them with no ask; "add force-ask entries for every tool category governed by the broker" (P1) | half wrong, half right. ADR-0002's Decision paragraph names the opencode injection scope as bash, edit, webfetch, websearch, so `read`/`grep`/`glob` at default is the ADR's own scope, not this profile's gap. But the P3 sentence "R4's gap statement is then only the action gap" was false: 2.x adds `question`, `subagent`, `skill` as actions (`[docs]` v2 permissions "Defaults"), and on `type: claude` the matching calls go through the ladder. P1 inflated. `cheap` (doc) | **FIX (doc)** — P3 gains "The scope gap", listing the six ungated actions, naming three as 2.x-new, and leaving whether to ask for them as the owner's policy call (put to the owner with this round). The sentence J1 caught was replaced, not appended to |
| **J2** `RUNTIME_DIR/opencode/<agent id>.jsonc` interpolates the raw config key; the loader does not validate it as one path component (P2) | true: `_parse_one_agent` has no name rule, the CLI does (`cli.py:317`). `cheap` (doc) | **FIX (doc)** — the loader applies the CLI's regex to a `type: acp` agent's key |
| **J3** a project `.opencode/` config defining `coop-<path_key>` outranks the gateway's entry; the prefix does not enforce the claim (P2) | true as a mechanism, inside the trust boundary: the working directory is the agent's own (ADR-0001) and a project config there is the same class as an `AGENTS.md` the agent can write. The ruleset is unaffected (`OPENCODE_CONFIG_CONTENT` outranks project config). Random names would defend the agent from itself | **DROP** — one sentence in P5 states the boundary. Reversal: a report of a `coop-<path_key>` entry in a project config that the operator did not write and the agent did not write |
| **J4** re-pointing the Claude broker at the shared predicate loses the `_CLAUDE_META_TOOLS` unconditional allow (P1) | true at `claude/broker.py:195-199`, and already guarded: the design requires the brokers' tests to prove the decision table did not move. P1 inflated. `cheap` (doc) | **FIX (doc)** — §3.6: the predicate is the ladder and nothing before it; the meta-tool pre-check stays in the Claude broker |
| **J5** `profile` must be classified in `RELOAD_ACTIONS[AgentConfig]` (`config_diff.py:51-71`, exhaustive, tested); the wiring list omits it (P2) | true. Same pattern as I1. `cheap` (doc) | **FIX (doc)** via the pattern move above, with `config_diff.py` added to the orientation list |

Notes:
- Adoption: 4 of 5, 1 DROP. Verdict kinds: one ADR-scope misread with a true sentence under it (J1), one trust-boundary DROP (J3), three single-sentence spec completions. The useful signal is thinning: nothing this round changed a mechanism.
- J1 leaves a policy question for the owner (ask for `question`/`subagent`/`skill` on this profile, or not). The next Codex round waits for that answer, because it changes P3.
- Owner's answer (2026-11-15): ask for `subagent` and `skill`, leave `question`. The reason that settled `subagent` was found while answering, not in the finding: an agent entry's own `permissions` are pushed after the global rules and a child session evaluates against its own agent's ruleset, so the agent name is a permission-profile switch and the gateway's `ask` rules do not reach the child (2.2.6 `config/plugin/agent.ts`, `permission.ts` `configured`; 1.18.13 `subagent-permissions.ts` inherits only `deny`). `question` stays out because on 1.18.13 the tool never asks and the key only hides it. P3 gains the ruleset rows and the rationale, P6 gains the `Task`/`Skill` field mapping, §8 gains item 8.
- Cost: 4 rounds, about 4 hours across the PR.

**Status: closed** — settles with round 5 below.

## 2026-11-15 — PR #205 round 5 (final round on `05223a2`, after the owner's J1 answer)

**Chain detector:** 28 findings over 5 rounds, round 5 `1 finding(s) on our own last fix, streak 1`, no chain. The one finding (K1) lands on the paragraph `05223a2` added, which is where a finding on a new paragraph has to land.
**Arrival check:** five inline comments, five unresolved threads, review on `05223a2`. All read with `--paginate`, filtered on the review's own timestamp.
**Control finding:** none in the batch. Rater 2 pointed out the log does have a settled entry (`#181 r9 F1`, `settled: implemented`) that could have served; it was not sent. Agreement this round is therefore uncorroborated.
**Rater 2:** blind, same five findings, method and constants, no verdicts. Verdicts agreed on all five (FIX). Ranking agreed on the top two (K5, K1); the tail differed (rater 1 K4 > K3, rater 2 K3 > K4), both far from a band edge. Three fix shapes came from rater 2 and were taken: the K1 load-time warning, the K2 relabel, the K5 "early room check stays in front of the shared call" choice.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **K5** §3.6 ladder puts "no room → deny" first; `ClaudePermissionBroker._decide` checks guest list, owner skip, owner list and `human_approval=false` before needing a room (P2) | true, and the sentence "both existing brokers implement the same ladder" is false: the 1.x opencode broker checks the room first (`opencode/broker.py:247`), Claude only at the ask step (`claude/broker.py:176-230`). Rank 1: a wrong rationale that would change a 1.x broker's row if built as written. `cheap` (doc) | same evidence, same rank. "Pick and state it": fold the early check into the predicate (a 1.x behaviour change) or keep it in front like the meta-tool pre-check | **FIX (doc)** — ladder rewritten in the Claude order, the 1.x divergence named, the 1.x opencode broker keeps its early room check in front of the shared call so its table does not move |
| **K1** a guest allow-listed for a custom `Task` such as `deploy` runs that entry's `shell: allow` with no ask; "gate or reject subagents with overriding permissions, or apply force-ask after each entry's rules" (P1) | true, needs two operator lines (`agents.deploy.permissions` and a guest `Task` rule); the shipped guest rules carry no `Task`. Silent. The gateway cannot re-apply after an entry's rules (they load last). A profile rule "guests get built-ins only" couples the profile to opencode's built-in names. Rank 2. `cheap` (doc) | same reachability, `hours_per_hit` 5–40 h, `silent` until §8 item 8 is run. FIX (doc) + MAKE IT LOUD: name it in the R4 gap statement, state the `Task`-rule divergence from `type: claude`, extend P6's load-time warning to a guest `Task` rule on a `type: acp` agent. FILE the built-ins-only rule | **FIX (doc) + MAKE IT LOUD** — P3 paragraph on what a guest `Task` rule grants here, the config-load warning, the scope gap names it. The built-ins-only rule is not filed: the warning plus a scoped rule is the guardrail, and a rule bound to opencode's built-in names would drift |
| **K3** `tool_call_update` `failed` folds to `✓ <name>` like `completed` (P2) | true, inherited: the 1.x parser emits `✓` for `error` too (`adapter.py:1387`). The row is this increment's. `cheap` (doc) | same. Take the `✗` cell, FILE the 1.x parser | **FIX (doc)** — `failed` → `✗ <name>`, the 1.x parity stated and declined. The 1.x parser is not filed: the 1.x backend's changes are its retirement |
| **K4** cost `None` on the first turn after attach, also for a session created with `session/new`, whose baseline is zero (P2) | true. `cheap` (doc) | same, loud (`n/a` in the usage log) | **FIX (doc)** — zero baseline for `session/new`, `None` only after `load`/`resume` |
| **K2** README labels a three-action ruleset "the §4 force-ask ruleset" (P2) | true. `cheap` | true, with a trap: `probe_agent_mode.py` carries the same three actions and produced the `[live]` evidence, so expanding the README alone misstates what ran | **FIX** — README shows the seven-action ruleset and says the live evidence and the probe's `RULESET` used the three-action subset |

Notes:
- Adoption: 5 of 5. Verdict kinds: one wrong rationale in the design (K5), one silent operator-configured bypass (K1), three single-row spec corrections. K1 is the only finding on the previous round's fix, and it was not a chain: the paragraph was new, the finding completed it.
- Severity re-rank vs Codex: K5 (badged P2) above K1 (badged P1). K1's P1 is category-driven; K5 changes what gets built.
- Convergence: this was the owner's agreed final round ("answer J1, one confirming round, then stop"). No further round is requested. The merge decision is the owner's.
- Cost: 5 rounds, about 5 hours across the PR; this round 1 rater, 25 min.

**Status: closed** — fixes pushed, PR handed to the owner for merge.

## 2026-11-18 — PR #207 round 1 (Codex on `d4e55f3`, `docs/design/remote-agent-gateway.md`)

**Chain detector:** 11 findings over 1 round, no chain (first round).
**Arrival check:** 11 inline comments, one review (`d4e55f3`), read with `--paginate`. The security review did not run ("insufficient available credits"); the code review did. The branch was ten commits ahead of the reviewed one (owner-review edits: voice removed, roles, lazy attachments, liveness, onboarding), so one finding (F616) was already answered by the tree.
**Control finding:** `#181 r9 F1` (`settled: implemented`) was sent as F99, presented as a code finding among doc findings. Rater 2 traced the *current* code and returned `cannot-occur`, correctly: PR #186 moved the base to `COOP_HOME`, so the premise no longer holds in the tree. A finding settled by implementation cannot serve as a control against the live tree, because the right answer is now "fixed", not the ledger's verdict. Rater 1 did not score it (author of the ledger row). **No usable control this round; agreement is uncorroborated.** A usable control needs a DROP or FILE whose premise persists and whose outcome is observed (`settled: bit` or `held`); the ledger has none yet.
**Rater 2:** blind, 12 findings, method, constants, the three documents, no verdicts, no log. Verdicts agreed on all 11 real findings (10 FIX as document edits, F616 no change). Two additions from rater 2 were taken: F74 is stated in five places, not one (the diagram, the roomsim mapping, the API table, §3.5, direction §2 row 3); F645 is contradicted by §8, which called `AGENTS.md` "confirmed" while the adapter table said `[unverified]`. Ranking differed in the middle (rater 1: F58, F80, F626, F63; rater 2: F58, F645, F74, F609), all far from a band edge since every verdict is FIX.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **F58** utility sends `done` with the wake's hwm on exit 0 without an agent `done`, so the cursor advances over posts the agent never read (P1) | true, `silent` (no log distinguishes a fabricated `done`), `cheap`. Rank 1: the FIX anchor's pattern | same, cites MAE 527 (catch-up starts after the cursor) and MAE 765 (the failure notice makes the skip visible). Rank 1 | **FIX** — any exit without `done` is `done --failed "no done from agent"`; the duplicate-reply case is named as the visible side of the trade |
| **F63** `done` carries an agent-supplied `hwm` the gateway saves as the cursor (P1) | true, `cheap`: the lease already holds `hwm`, so the fix removes the field | same, adds: own token → own cursor, correctness not security (ADR-0001); a `done` with no live lease must then move nothing | **FIX** — `hwm` dropped from `done`; the gateway saves the lease's mark; a `done` naming a wake with no live lease is logged and moves nothing |
| **F74** API table says the posting endpoint is enforce-only, §3.3 says both modes (P2) | true, one-line contradiction | true in five places (L78, L139, L167, L331, direction §2); "all five, or it survives" | **FIX** — all five |
| **F80** a turn running past `lease_expires_at` keeps sending while the gateway issues a new wake; late `done` accepted (P1) | true by the doc's own sentence. Fix without a renewal endpoint: utility kills at expiry, gateway ignores a late `done` | same shape, scored 5–30 hits/yr (P(turn > lease) 0.5–3%, a guess), payback ≪ 1 yr. Adds: utility takes no new wake while a command runs; the skill forbids `send` after expiry for own-harness agents | **FIX** — §3.4 kill at expiry + `done --failed "lease expired"`; no new wake during a command; own-harness late sends are unsolicited posts, best effort. Renewal deferred |
| **F88** agent-owned cron posts through `coop send` with no wake, so enforce-mode validation against the hint is undefined (P1) | true, unreachable until `enforce` is on; defining the wake-less `send` is the fix and is needed for proactive posts anyway | same, 1–5 hits/yr, adds that measure-mode counts (the enforce baseline) are equally undefined | **FIX** — §3.5 unsolicited post: mute, rate, closed threads, `to` only, both modes, counted separately |
| **F94** `send` syntax makes `--to` and TEXT mandatory, so a control-only item is unrepresentable (P2) | true, `cheap` | same | **FIX** — both optional, text needs `--to`, one of text or `--control` |
| **F609** inferring `answered` from observed posts misses a `must-reply` answered by `done` alone (P1) | true, it answers the doc's own open decision | same; a wrong rationale that would produce repeated wakes if built | **FIX** — `answered` in both modes, open decision closed |
| **F616** migration deletes `gateway/` while voice's disposition is open (P2) | already answered by the owner (direction §3.8, `599d393`): voice is removed and its code goes with the package | not true in the tree: DROP, reversal = a config referencing the voice endpoint before step 6 | **no change** — thread answered and resolved |
| **F626** a bare LAN listener with a bearer token (P1) | true, reachable in the stated first deployment; security by reachability | same, `cheap` as deployment guidance; proposed TLS by proxy only | **FIX** — owner's decision (2026-11-18): the utility connects over TLS, HTTP only for loopback, tunnel and test with a utility warning; `gateway.tls` with a self-signed certificate the utility pins, or a proxy. Open decision closed |
| **F637** `git mv` of the connectors leaves the frozen daemon unable to import them mid-migration (P1) | true inside the layout proposal; loud (ImportError on restart). Rank low-mid | same, 1–3 hits in the migration window | **FIX** — copy until §7 step 6, not move |
| **F645** the utility writes `AGENTS.md` into the owner's working directory (P2) | true; already `[unverified]`; state the constraint | same, `silent` (a repo's constraints vanish, no log); §8 "confirmed" contradicts §3.4 | **FIX** — the utility never writes a file the working directory already holds; carrier `[unverified]`; §8 reconciled |

Notes:
- Adoption: 10 of 11 (F616 answered by an earlier commit). High, as on every first round of a design document (#198 r1, #204 r1, #205 r1): the findings are on text written once, not on fixes.
- Severity re-rank vs Codex: F637 (P1) down to low-mid, a migration-plan defect that fails loudly; F74 (P2) up, a contradiction in the spec; F58 first regardless of badge.
- Method: the control failed as administered, not as judged. Recorded above so the next round does not resend a `settled: implemented` row as a control.
- Cost: 1 round, 2 raters, about 50 minutes.

**Status: open** — fixes pushed, re-review requested. The merge decision is the owner's.

## 2026-11-19 — PR #207 round 2 (Codex on `2c23210`, `docs/design/remote-agent-gateway.md`)

**Chain detector:** 22 findings over 2 rounds, round 2 `10 finding(s) on our own last fix, streak 1`, no chain (once is noise). Read: six of the eleven land on round-1 text by `git blame`, five of them *extend* a fix (G275 and G342 complete the unsolicited-post paragraph F88 added, G285 completes F626's TLS rule, G293 is the liveness rule meeting F80's "no new wake during a command", G321 is the lease-at-pickup sentence). None replaces a fix. Watched for round 3: a second streak on the same paragraphs means stop and re-read the increment, not another patch.
**Arrival check:** 11 inline comments, review on `2c23210`, read with `--paginate` and filtered on the review's timestamp. The security review did not run again (credits).
**Control finding:** none. The ledger still has no `settled: bit`/`held` row, and round 1 showed a `settled: implemented` row cannot serve against the live tree. Agreement this round is uncorroborated. Rater 2 disclosed that `git show 2c23210` printed round 1's log entry in the diff (F findings only, no G material).
**Rater 2:** blind, 11 findings, method, constants, the three documents and the simulator, no verdicts. Verdicts agreed on all 11 (10 FIX, G337 DROP). Rater 2's fix shape was taken over rater 1's on G321 (freeze the mark at issue, citing spec §5.6 "fix a high-water mark at turn start", instead of rebuilding the payload at pickup) and on G346/G305 (one restructure, a per-agent block, answers both). Rankings differed at the top (rater 1: G321 first; rater 2: G285, G293, G321); every verdict is FIX, so no band edge is near.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **G321** a pending wake picked up with the *current* hwm while its hint describes the original trigger: a later addressed post is read, then skipped by the saved cursor (P1) | true, `silent`, rank 1; fix: rebuild hint and hwm at pickup | true, `silent`, traced through sim L296/L646; cheaper fix: freeze the hwm at issue, the backlog sentence already covers the rest; spec §5.6 fixes the mark at turn start | **FIX** — hwm frozen at issue; later posts wait for the next sweep |
| **G285** the utility pins a fingerprint nobody gave it (P1) | true, completes F626 | true; built as written it is TOFU on the path the token travels; security by reachability on the LAN deployment | **FIX** — `config add agent` prints token, address and fingerprint; utility refuses a mismatch; §3.6 step 1 updated |
| **G312** direction says classifier is fail-open, design says addressed-only (P2) | true, contradiction | true, one site, design is authoritative; wrong rationale in the direction doc | **FIX** — direction says `addressed-only` on error, spec §5.1 |
| **G275** `send` names only a thread: no top-level unsolicited post, no room for a multi-room agent (P1) | true; `--room` for a new post | true; gate call stated: `cheap` because `--room` already exists on `read`; scored FIX anyway | **FIX** — `[--room R \| --thread T]`, §3.5 names the destination |
| **G346** bio stored per room, pushed before any room (P1) | true; bio is agent-level | true, loud at build, silent degradation if built per room | **FIX** — per-agent block in the state example |
| **G342** unsolicited `--control` skips §5.9 authority (P2) | true, one clause | partly: the simulator ignores an unauthorised control, so the consequence is a misleading visible line and an uncounted violation, not an applied mute | **FIX** — authority and target checks added, folded into the §3.5 rewrite with G275 |
| **G293** a turn longer than 2×`wait` with no calls is marked offline (P2) | true, noise | true, loud, fires on ordinary long turns and posts into the room | **FIX** — offline only without a live lease |
| **G300** typing at issue, pending wake never clears it (P2) | true, cosmetic | true on Rocket.Chat (explicit clear), auto-clears on Mattermost | **FIX** — typing on pickup, both documents |
| **G331** attachment counter sees trigger posts only (P2) | true | true, a measurement gap | **FIX** — counts the delivered range |
| **G305** duplicate `agents` key in the state example (P2) | true, from the liveness commit | true | **FIX** — same restructure as G346 |
| **G337** `send` retry after a lost response posts twice: add an idempotency key (P2) | true mechanism, not worth a new field plus retained results for a visible duplicate the contract allows; one sentence instead | scored: 0.03–9 hits/yr × 0.05 h, fix 3.5 h, tax 0.5 h/yr → net ≤ 0 across the range; DROP, optional one-liner | **DROP** the key; owner agreed (2026-11-19). Reason: duplicates are inside §14.4 and `net_annual_saving` ≤ 0. Reversal: a duplicate reply in a live room whose gateway log shows the post but no ack. Revisit 2027-11-19. The one-liner is in: the CLI does not retry, and the error names the cause and tells the agent to `read` before posting again |

Notes:
- Adoption: 10 of 11. All ten are bounded edits, no new mechanism; the one new mechanism proposed (G337) was the one dropped.
- Severity re-rank vs Codex: G321 (P1) first; G275 (P1) and G346 (P1) mid, loud at build; G312 (P2) up, a direction-doc rationale.
- Pattern (rater 2): four findings (G275, G321, G342, G346) are "a thing the design names has no stated home or lifecycle" (room on `send`, the mark at pickup, authority on an unsolicited control, the bio before a room). The sweep for round 3 is one pass over every noun in §3.1–3.5 asking where it is stored and when it is fixed.
- Cost: 1 round, 2 raters, about 45 minutes.

**Status: open** — fixes pushed, re-review requested. The merge decision is the owner's.

## 2026-11-19 — PR #207 round 3 (final round, Codex on `2e03eda`)

**Chain detector:** 30 findings over 3 rounds, round 3 `3 finding(s) on our own last fix, streak 2 — STOP`. The three (H-274, H-283, H-317) all propose extending the `send` grammar and the §3.5 unsolicited-post paragraph a third time (F88 → G275/G342 → these). Response per the method: not another patch. Re-read of the increment: the unsolicited post exists only because the scheduler moved agent-side (direction §3.2), and the hint check that makes its turn-membership matter bites only in enforce mode, off by default. All three are declined, which ends the chain. The five fixes land on text neither fix commit wrote.
**Owner's rule for this round (2026-11-19):** last round; only a major gap is fixed (silent loss of a post or a required turn, a security-boundary hole, a contradiction between the documents, a block on the one-at-a-time migration). No re-review is requested after it.
**Arrival check:** 8 inline comments, review on `2e03eda`, `--paginate`, filtered on the review's timestamp. Security review did not run (credits), third time.
**Control finding:** none; agreement uncorroborated.
**Rater 2:** blind, 8 findings, method, constants, the documents, the simulator and both connectors, no verdicts. Verdicts agreed on the five fixes. Rater 1 conceded on three, each on checkable evidence: H-283 (spec §5.4 lines 426-437: only an owner human sets an orchestrator, so a bot's control in a thread it just opened fails authority by composition), H-274 (design L124/L270: cursor and `answered` are untouched by a mislabelled send; the refusal is loud and enforce-only), H-290's shape (`envelope.py:135-137`, `gateway.py:977`: the simulator already counts a missing must-reply item in measure mode and fails the turn in enforce mode, so the port keeps §6 step 2 replay parity instead of inventing an unfinished-set rule). Rater 2's sweep was taken: H-324, H-333 and H-308 are one pattern, "today's path has a property that contradicts the new contract", written as one sentence group in §3.3 rather than three patches.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **H-324** the copied history filter drops unlisted senders before they can be labelled `guest` (P1) | true, `silent`, `mattermost/connector.py:1002`; major | true, both connectors, and the live path (`sender_allowed`) too; rank 1 | **FIX** — filters deliver an unlisted sender as `guest`; tests change with them |
| **H-333** one history page, `done` advances past the rest (P1) | true, `rest.py:408-411`; major | true, spec §5.6 names pagination as a requirement; rank 2 | **FIX** — `read` pages until the range is assembled, fails otherwise, cursor stays |
| **H-308** multiline text forges the header line (P1) | true, `history_context.py:22,130`; security boundary | true, the new renderer replaces the formatter that held the invariant; rank 3 | **FIX** — newlines collapsed to one space |
| **H-290** `done` without covering a must-reply thread advances the cursor (P1) | true, `silent` (spec L136-137: an open unanswered thread is in no set); fix: into the unfinished set | true with a mode split: measure loses the counter, enforce loses the turn; the simulator already does both; fix by naming that | **FIX** — the 5.9 row names the simulator's behaviour in both modes |
| **H-302** roster and locally hosted agents conflated (P1) | true, `roomsim/gateway.py:165-186` splits them; blocks §7 | partly: pending leases and offline noise for unmigrated bots, not a double wake; not major, FIX anyway as one sentence | **FIX** — a roster name without an `agents:` entry gets no cursor, lease, token or wake |
| **H-274** no `wake_id` on `send`; a cron post during a live lease is validated against the wrong hint (P1) | true; proposed `--wake` on `send` to end the chain structurally | true, consequence small: loud refusal in enforce, a mislabelled counter in measure, cursor and `answered` untouched; scored 0–0.4 hits/yr, tax 0.2 h/yr → DROP band; FILE against the enforce rollout | **FILE** — against §6 step 4 (enforce on), decay 2027-11-19. Reversal: a refused unsolicited post inside a lease window in the gateway log. Issue to be opened once the owner agrees |
| **H-317** `send` grammar omits `--file`, stdin, positional room, `--attach` (P2) | partly true; keep file/stdin, mark `--attach` out | the direction row already says text, file and stdin are kept; room and `--attach` were never promised; the grammar line is the chain line | **DROP as converged** — direction §4 governs; outbound upload is the attachment increment's. Reversal: a remote agent asking how to post a file |
| **H-283** `--room` with `--control` has no thread to authorise against (P2) | true; require `--thread` | `cannot-occur`: spec §5.4, only an owner human sets an orchestrator, so a bot's control in a fresh thread fails authority by composition | **DROP** — defined by composition. Reversal: a bot-issued top-level control the gateway applies |

Notes:
- Adoption: 5 of 8 fixed, 1 filed, 2 dropped. The three declined are the chain.
- Severity re-rank vs Codex: all eight badged P1/P2; the three P1s on the chain (H-274 and two P2s) rank last. H-324 first: daily, silent, on the default path.
- Convergence: this is the owner's agreed final round. No further review is requested. The merge decision is the owner's.
- Cost: 3 rounds, 2 raters each, about 2.5 hours across the PR; this round about 50 minutes.

**Status: closed** — fixes pushed, PR handed to the owner for merge.

Addendum (2026-11-19, after the round): the owner revisited H-274 and spec §5.9 as a design question rather than a finding. Settled: a `send` always states `--wake W` or `--unsolicited` (omitting both is a usage error), the wake id is attribution only (the wake's ledger, checked for must-reply coverage at `done`), every `send` passes the same room rules at posting time, and the specification's "reply only in a delivered or hinted thread" becomes an instruction and a counter, since no mechanism depends on it. H-274 therefore moves from FILE to **incorporated**: the misclassification it described cannot occur when nothing is classified. No issue is opened. The thread is answered and resolved.

## 2026-11-19 — PR #207 round 4 (owner-requested extra round, Codex on `7052c80`)

**Why a fourth round:** round 3 was declared final, then the owner reopened one finding (H-274) as a design question and settled it (`7052c80`: a `send` states its wake or `--unsolicited`, the wake id is attribution only, every send passes the same room rules). Because rounds 1–3 had each found a silent-loss defect, the owner asked for one more round on the settled text, to be wrapped up unless it found a major gap.
**Chain detector:** 34 findings over 4 rounds, round 4 `4 finding(s) on our own last fix, streak 3`. By blame only one of the four (K-719, line 272) lands on fix text (round 3's `read` paragraph); the other three are on pre-round text. K-719 is taken despite the streak: it replaces round 3's sentence rather than extending it, because round 3 put the concern at the wrong layer (an instruction to the agent) when the gateway serves the read and owns the cursor.
**Arrival check:** 4 inline comments, review on `7052c80`. Security review did not run (credits), fourth time.
**Control finding:** none; agreement uncorroborated.
**Rater 2:** blind, 4 findings, method, constants, the documents, the connectors' attachment code, no verdicts. Verdicts agreed on all four. Rater 2's shapes taken on K-719 (the empty-read case for unfinished-thread turns) and K-728 (the real omission is the token's room scope, which the design never stated; one sentence closes it and the attachment question together).

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **K-719** a normal `done` after a failed or skipped `read` saves the mark and skips the posts (P1) | true, `silent`, the F58 class; the gateway knows whether it served the read | same; round 3's sentence was an instruction, not a mechanism; `silent` for optional and catch-up posts | **FIX** — the lease records a complete read; a normal `done` without it is `done --failed "no read"` |
| **K-725** pause kept by the direction, absent from the design's state and wake path (P1) | true, two documents disagree | true, and `requirements.md:89` promises pause persists across restarts; today it does | **FIX** — `paused` persisted; a paused bot is held like a muted one for every thread |
| **K-723** `heartbeat: agent` has no API to open its own catch-up turn (P1) | true, an option the API cannot honour; remove it from this increment | mechanism true, consequence not a loss (the next wake redelivers from the cursor); cheapest by removal; not major | **FIX by removal** — `heartbeat: gateway` is the only value here; `agent` is defined with the transports that carry one |
| **K-728** any attachment id is fetched with the bot's credential; bind ids to delivered posts (P1) | mechanism true, reach near zero (random ids, the bot's own account); one cheap sentence | DROP the handle scheme (inside one agent's own account, ADR-0001); the gap is the token's room scope, unstated for `posts?room` too | **DROP** the scheme. The scope sentence written: the API answers only for rooms whose roster lists the agent, and `{id}` is the handle `read` printed. Reversal for the drop: a fetch logged for an id outside any range delivered to that agent. Revisit 2027-11-19 |

Notes:
- Adoption: 3 of 4 fixed (one by removal), 1 dropped with a one-sentence scope statement.
- Severity re-rank vs Codex: all four badged P1; K-719 first (silent), K-725 second (contradiction), K-723 and K-728 not major.
- Convergence: the round found one silent-loss defect (K-719), the same class as rounds 1–3 (F58, G321, H-290, H-324, H-333). Each was on a different sentence. No further round: the owner's rule, and the remaining findings were below the bar.
- Cost: 4 rounds, 2 raters each, about 3.5 hours across the PR; this round about 35 minutes.

**Status: closed** — fixes pushed, PR handed to the owner for merge.

## 2026-11-20 — PR #207 round 5 (unintended extra round, Codex on `2449ea8`)

**Why:** the owner triggered the review by accident after round 4's wrap-up and asked for a look under the same bar: fix a major gap, decline the rest.
**Chain detector:** 39 findings over 5 rounds, round 5 `--`: none of the five lands on the previous round's fix by the detector. By pickaxe two touch round-4 sentences (M-821 the read record, M-825 the §3.5 rewrite); both are taken because each found that a round-4 sentence was incomplete (the read record had no API to satisfy it) or wrong (posting-time checks contradicted the spec the row claims to port unchanged), not because of their proposed shape.
**Arrival check:** 5 new inline comments, review on `2449ea8`. Security review did not run (credits), fifth time.
**Control finding:** none; agreement uncorroborated.
**Rater 2:** blind, 5 findings, method, constants, the documents and the simulator, no verdicts. Verdicts agreed on four. **One disagreement, escalated to the owner** (M-825): both raters saw the contradiction, rater 1 read the fix as the spec's turn-start snapshot (A), rater 2 as keeping posting-time checks with an error telling the agent to close the thread (B). The owner chose A and refined it: an unsolicited `send` is itself a turn start, so one check at turn start covers both kinds of turn, and a refused unsolicited send goes back to the caller with the reason and a `retry_after`. He also ruled out B's "close with `done --answered`" on principle: the rate limit exists to slow a bot so humans keep up, never to drop a post or end a conversation. That sentence was missing from spec §5.3 and is added there.

| | rater 1 (author) | rater 2 (blind) | outcome |
|---|---|---|---|
| **M-825** enforce rechecks mutable rules at `send`, refusing a reply valid at turn start; must-reply then fails and is redelivered (P1) | true, a contradiction with spec §5.3 L29 and §5.9 L699 that rounds 3–4 introduced; A | true as a contradiction; consequence smaller (an agent can close with `done --answered`); B, to keep round 4's wording | **FIX, A as the owner refined it** — §3.5 rewritten: two kinds of turn, one check at turn start; a wake send validated against its hint; an unsolicited send is a turn start checked then, refused to the caller with reason and `retry_after`; the gateway drops nothing and never closes a thread for the agent. 5.3 and 5.9 rows and spec §5.3 updated |
| **M-821** `GET /posts` needs `after` the agent does not know and cannot be tied to the lease the read record requires (P1) | true, a round-4 consistency gap | true; built as written a REST agent either skips silently or fails every turn | **FIX** — `GET /posts?wake=W`, bounds derived and the read recorded; `room&after&through` for wake-less reads, recording nothing |
| **M-813** a `reset` between a closed thread's delivery and its unfinished wake leaves the new session with nothing to read (P2) | true, narrow; inclined to decline | true, `silent` (a blind `done --answered` looks normal); one sentence is the fix and the detection | **FIX** — a wake with `reset: true` re-serves the unfinished threads' posts and records the read complete |
| **M-823** roster-only bots have no bio storage; classifier input incomplete (P2) | true; proposed `bio_source: platform` for them | storage gap true, consequence not: the classifier asks per bot, shows `no profile`, and a foreign bot's decision is status only (spec §5.1) | **FIX, one sentence** — a roster-only name has no bio; the classifier sees `no profile` and records its decision for status only |
| **M-816** `--unsolicited --room` opens a new thread per post, so the per-thread rate window never fills; a runaway scheduler floods an enforced room (P1) | true if the window is per thread; one sentence | per thread confirmed (spec §5.3, sim `_count_for_rate`); loud, bounded by `coop pause`, not a boundary; scored 0.02–0.75 hits/yr against a new per-room window concept → payback ≥ 5 yr; FILE | **DROP** as converged, no issue. Reason: loud, the brake exists, and the owner's rule that the limit slows rather than stops makes a flood a pause-and-fix event. Reversal: one bot's top-level unsolicited posts flooding a room. Revisit 2027-11-20 |

Notes:
- Adoption: 4 of 5. The escalation produced a rule (the rate limit's intent, now in the spec) worth more than the finding.
- Severity re-rank vs Codex: M-825 and M-821 first (a contradiction with the ported spec, and a failure loop for REST agents); M-816 (P1) last.
- Convergence: closed. No further round. The merge decision is the owner's.
- Cost: this round about 45 minutes, 2 raters plus the owner on one escalation.

**Status: closed** — fixes pushed, PR handed to the owner for merge.

## 2026-11-20 — PR #207 round 6 (owner-requested, Codex on `b43d086`; reviewed jointly with the owner)

**Chain detector:** 50 findings over 6 rounds, round 6 `4 finding(s) on our own last fix, streak 1`. Noise level; the four are on round-5 text and none extends a fix in the same direction.
**Arrival check:** 11 inline comments, review `5990305028` on `b43d086`, unanchored (no line numbers). Security review did not run (credits), sixth time.
**Control finding:** none; agreement uncorroborated.
**Rater 2:** blind, 11 findings, method, constants, the documents, the simulator and both connectors' history paths, no verdicts. Verdicts agreed on 8 of 11. Rater 2 moved rater 1 on three with checkable evidence: N-454 (sim L925-942: without a degraded trip a bot that keeps missing a must-reply is re-woken every sweep, a loop; raised from "small" to FIX), N-497 (§7 step 3 adds to the new daemon before removing from the old, an overlap not a gap; the residual defect is the unstated initial cursor), N-508 (a normal cron flips the agent online and offline with a notice each time, loud flapping, not a masked outage). Rater 1 held on N-442 (its own round-2 recovery text cannot work as written) and on N-467 (an implementer cannot build "page until the range is assembled" without a representation), which rater 2 would file to the lab.
**Owner review (2026-11-20):** the owner read every finding with the scenario, recommendation and reason laid out, and chose: fix N-463, N-454, N-442, N-508, N-486, N-436, N-478; N-523 removed to `pushed` after confirming the gateway stores the pushed bio and that `platform`/`card` serve a later kit increment; N-497 with the ruling that migration is not seamless and claims nothing, the cursor starts at the latest post and an operator asks the agent to read history; N-520 to the lab, plus the owner's addition that every gateway-authored post begins with `SYSTEM:` so the classifier and agents can read it without metadata. **N-467 is still open with the owner** (the review's one unresolved item: write the `(timestamp, post id)` representation now, or leave it to the lab).

| | rater 1 | rater 2 | outcome |
|---|---|---|---|
| **N-463** wake-side mute/rate holds in measure mode contradict spec §8.1 and §6.2's parity claim (P1) | true, spec contradiction | true, and it breaks the document's own parity promise; rank 2 | **FIX** — measure mode holds nothing an agent could obey itself; pause, backoff, degraded, one-turn always hold |
| **N-454** no degraded trip for CLI-era invalid turns (P1) | small, one sentence | loop in enforce mode (sim trace); rank 1 | **FIX** — refused send or uncovered must-reply at `done` = one invalid turn; `consecutive_invalid_limit` unchanged |
| **N-523** `bio_source` advertises two unbuilt values (P1) | remove, as `heartbeat: agent` | same; silent misconfiguration | **FIX by removal** |
| **N-467** cursor/hwm as orderable post ids on platforms whose ids are opaque (P1) | FIX, one representation sentence | FILE to the §8.1 lab; or the same sentence | **open with the owner** |
| **N-442** lost-send recovery reads below the hwm (P2) | true, own round-2 error | decline, visible duplicate; the one-liner if touching | **FIX** — `read --room` alone prints cursor through latest |
| **N-497** migration cursor handoff (P1) | blocks migration | overlap, not a gap; initial cursor unstated | **FIX, one sentence + owner's ruling** — cursor at latest post; migration is not seamless by design |
| **N-508** `last_seen` on any request keeps a dead poller online (P2) | two phrases | loud flapping, not masking; fold in | **FIX** — `last_seen` is the last wake poll |
| **N-486** pattern rooms absent from §4 (P2) | half true, one sentence | omission, not contradiction; the sentence | **FIX, two comments** — keys are patterns; a discovered room takes the first match |
| **N-436** "never refused" reads unconditional (P1) | reword | DROP, the qualifier is there | **reworded** — "on the ground of its wake id" |
| **N-478** `trigger` required for sweep wakes (P2) | nullable | DROP, example not schema | **comment added** — null for catch-up and unfinished |
| **N-520** failure-notice metadata carrier undecided (P1) | decline, spec's own lab item | FILE with N-467 to the lab | **lab (§6)** + owner's `SYSTEM:` prefix |

Notes:
- Adoption: 9 fixed (two by one-line clarification), 1 to the lab, 1 open with the owner.
- Severity re-rank vs Codex: N-454 and N-463 first; N-436, N-478 (both badged) last.
- Method: the owner asked for findings to be presented as scenario, recommendation, reason, one per finding. Saved as a standing rule.
- Cost: this round about 70 minutes including the owner's review.

**Status: closed** — N-467 settled by the owner (2026-11-20): the `(timestamp, post id)` representation is written into the 5.6 row, the lab verifies it. All 50 threads resolved. No further review requested.

## 2026-11-20 — PR #208 round 1 (Codex on `2659d46`, `coop/room/core.py`)

**Increment:** the room core from `tools/roomsim` runs per room against an abstract platform and clock, with wakes, leases, `send` and `done` in place of the envelope (stage S1).
**Chain detector:** 5 findings over 1 round, no chain.
**Arrival check:** review `2659d46`, 5 inline threads, all on `core.py`. Security review did not run (credits).
**Internal review first:** a code-reviewer agent read the port against the simulator before Codex; its six true findings (platform-refused reply counted against the agent, backend-failure sends uncounted, `hwm=None` crash ending the periodic sweep, pause not covering a pending wake, `enforce` default, off-hint send checked against rate) were fixed before the PR opened and are in its body, not here.
**Control finding:** #181 r9 F1 was sent as F6 — and it was a bad control: it is `settled: implemented`, so at HEAD the defect no longer exists, and rater 2 correctly DROPped it as unreachable (`config_base_dir()` is a constant since #186). A control must be posed at the commit where it was open, or be a verdict whose reversal was observed. **Agreement in this round is uncorroborated.**
**Rater 2:** blind (general-purpose agent), six findings, method, constants, the design, the simulator source; no verdicts. Verdicts agreed on 2 of 5 real findings outright (F2, F4); the three splits were all on the `cheap` gate, as the skill predicts, and all three converged on rater 2's evidence: F1 is `silent` and rater 1 had not priced MAKE IT LOUD (skill Step 1); F3's two-line guard is not correct alone (`_due_threads` re-selects the archived thread every sweep) and spec 5.9 names the archived-thread refusal as a normal turn end; F5's one-line seed from `post.time` drops a live mute when traced (a mute at −8 d with a post at −5 d: the second `_thread()` call resets on wall-clock TTL).

| | rater 1 | rater 2 | outcome |
|---|---|---|---|
| **F1** removed bot still woken and reads (P1) | FILE → S3 (membership is the roster's layer; inexpressible in S1's platform) | true and wider (sweeps, `read_room`); `silent`; LOUD 2 lines; hold is S3's | **MAKE IT LOUD** (`status.hosted_not_members`, warning per wake) + **FILE → S3**; re-ranked P2 (misconfiguration spec 5.14 says to report loudly; not a cross-agent leak under ADR 0001) |
| **F2** restart leaves classifier work in flight (P2) | DROP (process boundary; a late pick is for an undelivered post) | DROP (`cannot-occur`: no production caller) | **DROP** |
| **F3** archived thread's pending work (P2) | FIX, cheap guard | DROP (net ≤ 0; spec 5.9's designed path; platforms archive rooms) | **DROP** — rater 1 conceded on the spec clause and the traced sweep loop |
| **F4** `done` after `expires_at` (P2) | DROP (outcome acceptable) | DROP, flagged as a `cheap`-gate split | **DROP** |
| **F5** replayed thread's `last_activity` (P2) | FIX, 2 lines | DROP (the 2 lines are wrong when traced; correct fix 10–15 lines + roomsim mirror; 0–0.3/yr) | **DROP** — rater 1 conceded on the trace; S3 note: a replay window under `control_ttl_days` makes it `cannot-occur` |

Notes:
- Adoption: 1 made loud, 1 filed, 4 dropped. Severity re-rank vs Codex: F1 P1 → P2; the rest below P2.
- Method: the `cheap` gate split 3 of 5, every time with the first rater holding the cheaper-looking fix and the second rater showing it incomplete or wrong when traced. Rater 1's lesson recorded: trace the proposed one-liner through every call site before calling it cheap.
- Cost: ~35 min rater 2, ~25 min rater 1, one round.

**Status: closed** — the confirming pass (round 2) found new ground only; see the next entry.

## 2026-11-20 — PR #208 round 2 (Codex on `85e8807`, `coop/room/core.py`, `coop/room/prompt.py`)

**Chain detector:** 11 findings over 2 rounds, no chain: round 2 is new ground, none on the round-1 fix.
**Arrival check:** review on `85e8807`, 6 inline threads. Security review did not run (credits).
**Control finding:** none available (round 1's was mis-posed); agreement uncorroborated.
**Rater 2:** blind (general-purpose agent), six findings, method, constants, spec, simulator; no verdicts. It reproduced every finding by running the port and applied every candidate fix to a scratchpad overlay against the 176 tests before calling it cheap. Verdicts agreed outright on G1, G2, G4, G6 (all FIX); rater 2 refined two of rater 1's fixes with traced evidence (G1: a control-only DM post must not become an addressed candidate — an owner's `limit:` in a DM would start a spurious turn at the next sweep; G6: reuse `control_ignored` and report a typo rather than store it). Two splits: G5 (rater 1 FIX by eviction; rater 2: not cheap — a position on `CachedDecision` and a new invariant against the dedupe and replay guards — and net ≤ 0 in an increment with no long-lived core; MAKE IT LOUD now) and G3 (rater 1 DROP as designed; rater 2 FILE: design §3.3 and spec 5.4 disagree on own posts, the unsolicited post is the case the simulator never had, and the proposed fix breaks 20 of 22 parity scenarios — the rule must be written before any fix). Rater 1 conceded both on the cited lines.

| | rater 1 | rater 2 | outcome |
|---|---|---|---|
| **G1** a DM post during a turn is dropped by the sweep, delivered 30 min later as catch-up (P1) | FIX, predicate | FIX, predicate with a control-only guard; rank 1 | **FIX** — `_addresses(post, bot)` at the five sites |
| **G2** hint prints `None posts` when one limit is disabled (P2) | FIX | FIX | **FIX** — only enabled limits are rendered |
| **G3** own posts omitted from `[cursor, hwm]` (P2) | DROP (own output is not input; `read --room` shows it) | FILE: the documents disagree; the fix as proposed breaks parity; band-edge 0.05–7 yr | **FILE → owner** (PR body) |
| **G4** live classifier timeout counted twice (P2) | FIX, 1 line | FIX, 1 line; not parity (the port added `wait_for`) | **FIX** + real-clock test |
| **G5** decision cache never evicted (P2) | FIX, prune by position | not cheap, net ≤ 0 in S1; LOUD | **MAKE IT LOUD** (`status()["decisions"]`); eviction to S3 |
| **G6** a guest can be designated orchestrator and then mute (P2) | FIX | FIX, `control_ignored`; rank 2 | **FIX** — the orchestrator must be a bot in the room |

Notes:
- Adoption: 4 fixed, 1 made loud, 1 filed to the owner. Severity re-rank vs Codex: G1 first (agreed P1), G6 second, G2 last.
- Method: rater 2 built every candidate fix in an overlay and ran the suite before judging `cheap`; two of rater 1's one-liners were incomplete when so tested. Rater 1's lesson from round 1 held: trace, then call it cheap.
- Cost: ~20 min rater 2 (plus its overlays), ~20 min rater 1, one round.

**Status: closed** — the confirming pass (round 3) found new ground only; G3 still waits on the owner (see the next entry).

## 2026-11-21 — PR #208 round 3 (Codex on `5074eb8`, `coop/room/{gateway,core,classifier}.py`)

**Chain detector:** 15 findings over 3 rounds, no chain in any round.
**Arrival check:** review on `5074eb8`, 4 inline threads (3 × P2, 1 × P3). Security review did not run (credits).
**Control finding:** none; agreement uncorroborated.
**Rater 2:** blind (general-purpose agent), four findings, method, constants, design, code; no verdicts. Every finding reproduced by running the port; every cheap fix built in an overlay and run against the suite. Agreed on H2, H3, H4 (FIX). **Split on H1**: rater 1 FIX (the persisted document is this increment's — the approved plan lists bio under `store.py`, design §3.1 persists bios); rater 2 FILE → S3 (no process restart exists in S1, the store is called only by tests, the verdict turns on scope). Rater 2 lacked the plan, so under the Step 4 table this is an **escalation**, not a concession: H1 stays FILE and goes to the owner in the PR body. On H2 rater 2's shape (the wake id already encodes its room; keep the check in the core as `minted()`) replaced rater 1's (the core remembers each bot's last wake id, which `restart()` forgets and an exempt mention overwrites — traced).

| | rater 1 | rater 2 | outcome |
|---|---|---|---|
| **H1** bios not persisted (P2) | FIX, `dump_agents`/`load_agents` in `store.py` | FILE → S3 (scope); payback FIX-band once S3 exists | **FILE, escalated to the owner** |
| **H2** a late send without `room` raises instead of landing unsolicited (P2) | FIX, core remembers the last wake id | FIX, the id names its room; `RoomCore.minted()` | **FIX** — `Gateway.send` falls back to the room that minted the id |
| **H3** trigger role from the platform, not the roster (P2) | FIX, 1 line | FIX, 1 line; rank 1 (a trust label handed to the agent) | **FIX** — `agent` iff the author is in `self.agents` |
| **H4** `@name` loses its reason (P3) | FIX, 1 line | FIX, 1 line | **FIX** |

Notes:
- Adoption: 3 fixed, 1 escalated. Severity re-rank vs Codex: H3 first (silent, reachable now); H2 last of the P2s (loud, no caller reaches it yet).
- Rater 2's side notes for S2/S3, carried to the plan: `_wake_seq` restarts per process so a stale id can equal a live one; after expiry the gateway no longer knows a wake's starting thread, so the CLI must carry `--thread` on a late send or the gateway keep ended wakes.
- Convergence: three rounds, no chain, round 3 all cheap or scope; no further Codex pass requested (the owner's rule from #207: stop when a round is edge cases).
- Cost: ~45 min rater 2, ~15 min rater 1.

**Status: closed** — H1 decided and fixed in round 4; round 2's G3 decided by the owner on 2026-11-21 (an own post is context, never cause) and implemented in PR #209; #208 merged as `1db22c5`.

## 2026-11-21 — PR #208 round 4 (Codex on `52bd273`, scoped by the owner to `store.py`'s agent document)

**Chain detector:** 16 findings over 4 rounds, no chain in any round.
**Arrival check:** review on `52bd273`, 1 inline thread (P2). Security review did not run (credits), third time.
**Control finding:** none settled yet (H1 is fixed, not observed); agreement uncorroborated.
**Rater 2:** blind (general-purpose agent), the finding, method, constants, design, code; no verdict given.

| | rater 1 | rater 2 | outcome |
|---|---|---|---|
| **I1** `load_agents` recreates an agent the gateway no longer hosts and installs its stale bio for the classifier; status lists it as local (P2) | true; `cheap` → FIX as proposed: filter the document against `gateway.agents`, document that `load_agents` runs after `add_room` | true, but the proposed fix is wrong: design §3.1 says a bio is pushed before any room exists (§3.6), so filtering on `gateway.agents` (filled by `add_room`) silently drops a legitimate bio on a restart that loads before the rooms, and adds a call-order invariant. `cheap` on the layer that owns "is this name hosted here": one line in `RoomCore._with_bio` (bio only for `self.hosted`), which also closes `Gateway.bio()` accepting any name. Status half: visible, needs the configured agent set the gateway does not model yet → FILE to the config increment | **FIX in `_with_bio`** (rater 1 conceded on design lines 96 and 115–117: the classifier sees a roster-only name without the gateway's bio, and a bio precedes rooms) + **FILE** the status half → S3 |

Notes:
- Convergence by concession with checkable evidence (design clauses), not escalation. The disagreement was again on the `cheap` gate's *shape*: the finding's `file:line` set the layer for rater 1, and the cheapest correct fix sat one layer up. Fourth time on this PR; the pattern is the skill's own warning ("the proposed one is systematically the expensive one"), here the proposed one was the wrong one.
- Severity vs Codex: P2 holds for the classifier half (silent: a wrong bio, no error); the status half is visible and lower.
- Cost: ~3 min rater 2 (agent), ~10 min rater 1.

**Status: closed** — fix pushed; the status half is on S3's list.

## 2026-11-21 — PR #209 round 1 (Codex on `92af6b7`, `coop/room/core.py`)

**Chain detector:** 1 finding over 1 round, no chain.
**Arrival check:** review on `92af6b7`, 1 inline thread (P2). Security review did not run (credits).
**Control finding:** none settled with an observed outcome (#208 r2 G3 settled by decision, not observation); agreement uncorroborated.
**Rater 2:** blind (general-purpose agent), the finding, method, constants, design, code; no verdict given.

| | rater 1 | rater 2 | outcome |
|---|---|---|---|
| **J1** `read_complete` is initialised from `delivered`, so an unfinished wake whose only new posts are the bot's own forgives a `done` without `read` and commits the cursor past them (P2) | true, reproduced (mute-expiry unfinished wake after an own unsolicited post: `turn_end normal`, cursor past it, `read --room` empty); `cheap` → FIX as proposed: `not payload`, the design's "nothing to deliver" is what `read` returns | true, reproduced with a narrower trigger: no unsolicited send needed, the bot's own reply of the previous turn lands after that wake's hwm, so every unfinished wake after a turn with a reply is this case; traced every wake source: only `unfinished` can issue empty `delivered` with non-empty `payload`. `cheap` → FIX as proposed, same layer (the lease owns "read complete"). Found the suite cannot tell the versions apart (186 pass both ways): the fix needs a pinning test | **FIX** (`not payload`, the field comment, one test: own reply in range + skipped read → `backend_failure "no read"`, cursor unmoved, the next wake reads it; the test fails on the old code) |

Notes:
- Verdicts agreed; rater 2's reproduction is the stronger one (the ordinary case, not the unsolicited one) and became the test.
- Scope: the increment's own — main had both `read` and the shortcut on `delivered`; the PR moved one and not the other.
- Severity vs Codex: P2 holds — silent (`turn_end normal`, no trace, no notice) and reached by an ordinary client that skips `read` on an unfinished wake, which §3.3 already treats as a defect; the loss is the exact promise of the 5.6 row.
- Cost: ~7 min rater 2 (agent), ~8 min rater 1.

**Status: closed** — fix pushed; the confirming Codex pass on `d8b1ee8` found nothing (👍). One round, one finding, no chain.

## 2026-11-21 — PR #210 round 1 (Codex on `2d82801`, `coop/room/gateway.py`, `coop/doorbell/api.py`, `coop/agent/client.py`)

Increment: S2, "a remote agent reaches the room core over HTTP with a bearer token … and `coop read / send / done / bio / attachment` are thin clients of that API". `chain-check.py`: one round, no chain.

**Control finding:** none settled with an observed outcome; agreement uncorroborated.

| # | finding | rater 1 | rater 2 (blind) | verdict | evidence |
|---|---|---|---|---|---|
| F1 | attachment handles bound to the room, not to the agent a read printed them to | FIX (cheap: record recipients per handle) | FILE under plan S3 #5 | **FILE** — rater 1 conceded on `core.py:892` (`read_room` already hands a hosted agent every post after its cursor, handles included): a per-agent record changes nothing an agent can reach today; it is S3's delivered-vs-fetched counters that need it. hits/yr 0.03–0.3 (rater 2), hours/hit ≈ 0. Reversal: counters show fetched > delivered; revisit 2027-11-21 |
| F2 | stale wake id + thread reaches a room whose roster does not list the agent → `persisted[agent]` KeyError → 500 | FIX | FIX | **FIX** `room_for` scans `minted` only over rooms hosting the agent (1 line, C901 8); test `test_a_late_send_on_another_rooms_wake_is_refused_not_500` |
| F3 | attachment fetch buffers the whole file, no size limit | FILE (S3: the limit is at the connector fetch, §3.3) | FILE, add to S3 | **FILE** — plan S3 #5 now names the size limit and streaming; unreachable until a connector implements `fetch_attachment` (only `sim.py` does). Reversal: a connector fetch lands uncapped; revisit 2027-11-21 |
| F4 | `control: {"mute": [[]]}` → TypeError in `_check_name_list` → 500 | FIX (API body typing) | FIX, 2 lines | **FIX** `_control_typed` beside `_typed` (C901 of `send` 7); three mistyped cases tested |
| F5 | certificate preflight has no timeout | FIX | FIX, 1 line | **FIX** `ssl.get_server_certificate(..., timeout=self.timeout)`; test pins the timeout reaches it |
| F6 | measure-mode violations not returned to the client | FILE (owner-deferred to S3) | FILE (deferred) | **FILE** — PR body "Not in this PR" #2, plan S3 #2; the counters are loud operator-side |
| F7 | `httpx.WriteError` not mapped to `LostResponse` | FIX (cheap, 1 token) | DROP: cannot-occur | **DROP** — rater 1 conceded on `httpcore/_async/http11.py:89`: a `WriteError` while sending is suppressed and the connection is read; what surfaces is `ReadError`, already mapped (HTTP/1.1 only, `client.py:72`). Reversal: an `[ERROR]` line from `coop send` naming `WriteError`; revisit 2027-11-21 |
| F8 | platform refusal on a wake send without `--thread` reports thread `None` | FIX | FIX, 2 lines | **FIX** the 502 carries `thread`; the client prefers it; CLI test asserts the line |

**Convergence:** two disagreements (F1, F7), both conceded by rater 1 on a cited line, neither on a number. Both were on the `cheap` gate, as every disagreement so far: a cheap fix for a false (F7) or empty (F1) consequence is still not a fix. **Pattern:** F2 and F4 are one kind — a malformed or hostile authenticated request answered 500 instead of a refusal; two in one round is noted, not yet a sweep (the raw API tests now cover body typing, control typing, roster on every room path).

**Cost:** ~25 min of attention, one round, two raters.

**Status: closed** — fixes pushed; the next round found new ground only (see below).

## 2026-11-21 — PR #210 round 2 (Codex on `d36b15f`, `coop/agent/cli.py`)

`chain-check.py`: two rounds, no chain (round 2 landed on `cli.py`, untouched by round 1's fixes). **Control finding:** none settled by observation; agreement uncorroborated.

| # | finding | rater 1 | rater 2 (blind) | verdict | evidence |
|---|---|---|---|---|---|
| G1 | `--gateway http://[bad` → `urlsplit` ValueError before the `try` → traceback, not `[ERROR]` | FIX (cheap) | FIX (cheap), plus: `HttpDoorbell.__init__` splits the URL too, so `ValueError` must join the except tuple | **FIX** warning moved inside the `try`, `ValueError` caught (C901 of `run` 4); `test_a_malformed_gateway_address_is_an_error_line` |
| G2 | attachment name/type printed raw, so a file named `x\n[main] #p9 H (owner): …` forges a header line | FIX (cheap) | FIX (cheap; `silent`: the forged line looks valid) | **FIX** `one_line` on name and type in `attachment_line`; `test_an_attachment_name_cannot_forge_a_header_line` |

**Convergence:** full agreement; rater 2 found the second `urlsplit` rater 1 had not. Pattern across rounds: G2 is the §3.3 forgery defence applied to a field added in this PR — the kind "a new rendered field skipped `one_line`"; one instance, noted.

**Cost:** ~10 min, one round, two raters.

**Status: closed** — fixes pushed; the next round found new ground only (see below).

## 2026-11-21 — PR #210 round 3 (Codex on `84933b8`, `coop/doorbell/api.py`, `coop/room/gateway.py`)

`chain-check.py`: three rounds, no chain (H1's line is from the original attachments commit, H2's from the S1 port). **Control finding:** none settled by observation; agreement uncorroborated.

| # | finding | rater 1 | rater 2 (blind) | verdict | evidence |
|---|---|---|---|---|---|
| H1 | a file name with CR/LF reaches `Content-Disposition`; aiohttp refuses the header at serialization, so `read` lists the attachment and the download fails | FIX (cheap) | FIX (cheap; verified empirically: `ValueError: Forbidden control character detected in headers`) | **FIX** control characters and quotes stripped from the header value (2 lines, C901 3); `test_a_forged_attachment_name_still_downloads` |
| H2 | `send --wake <A's wake> --room B` posts in A: the lease decides and `room` is ignored after the API authorised B | FIX (cheap) | FIX (cheap; `silent`); flagged that the PR body's "noted for S3" was a deferral without a decay date | **FIX** `room_for` refuses a room other than the live wake's (3 lines, C901 9); `test_a_wakes_send_naming_another_room_is_refused_not_misrouted`. Rater 2's point taken: a deferral in a PR body is policy, not a gate, and the fix was cheap all along |

**Convergence:** full agreement. **Round composition:** r1 8 findings (2 of a kind: an authenticated bad request answered 500; 6 edge), r2 2 edge, r3 2 edge; no chain in any round. By the project's convergence rule (a round that is all edge cases is fixed and closed) no further Codex pass is requested on this PR.

**Cost:** ~10 min, one round, two raters.

**Status: closed** — fixes pushed; the PR is handed to the owner for merge.

## 2026-11-22 — PR S3-1 (`feat/coop-s3-mm`) internal round (reviewer agent on `56bc505`, five lenses, before Codex)

Lenses: authenticated bad request → 500; platform text into a rendered line, header or path; silent loss on the event path; reload leaves state inconsistent; persistence gaps. Lens 2 came back clean (state files keyed by server name and platform-assigned room id; the header strips control characters; `post_line` goes through `one_line`). `chain-check.py` does not apply (no Codex review yet). **Second rater:** none for this round — the internal round is one rater plus the author; every verdict below is uncorroborated and the Codex round that follows is the independent read.

| # | finding | gate | verdict | evidence |
|---|---|---|---|---|
| I1 | a post arriving between `watch` and the room's registration in `_by_id` is dropped with no log line; the next commit moves the cursor past it | cheap, `silent` | **FIX** the room is registered before the first await; the worker starts in `_ensure_started`, after the replay, so a queued post is admitted once and after the saved cursor | `test_a_post_arriving_while_the_room_is_being_opened_is_not_lost` (a restart with a saved cursor; a new bot's cursor is the latest post by design §3.6, so for it the post is before its start) |
| I2 | the connector keeps the `Server` it was built with: a bot added by `coop config add agent` + `coop reload` raises `KeyError` in `add_bot`, swallowed as `[ERROR] … not connected` and then reported "connected"; `Names` stale too | cheap, `silent` half (the lie in the notes) | **FIX** `Connector.configure(server)` called before `_reload_bots`; `_connect_bot` returns whether it succeeded; `_reload_room` refreshes `log.names`; `_host` refreshes members when a bot joins a running room (found while testing: `members()["c"]` was missing) | `test_a_reload_gives_the_connector_the_new_bots_usernames`; the `FakeConnector` now takes its names from `configure`, as the real one does |
| I3 | resync after a reconnect fetches one page (60); the rest is never emitted and the cursor passes it | cheap, `silent` | **FIX** loop until an empty page | `test_resync_pages_through_everything_the_socket_missed` (130 posts) |
| I4 | `_backfill` takes a page of nothing but system posts for the end of history; the restart replay then starts below the log's floor | cheap, `silent` | **FIX** the connector's `history` pages past such a page itself; the protocol now says an empty page means the platform has nothing more | `test_history_pages_past_a_page_of_system_posts` |
| I5 | a bot that leaves and rejoins gets its old cursor back from `run.saved`; woken for everything said while absent | cheap | **FIX** `_unhost` pops the bot from `run.saved` | `test_a_bot_that_leaves_and_returns_starts_at_the_latest_post` |
| I6 | a DM handle equal to a channel slug (`mm:glin`) raises `ConfigError` out of `_host`: fatal at start, escapes `_on_event`, leaves a reload half applied | cheap (loud) | **FIX** caught in `_host`, noted `[ERROR]`, the second room is not hosted | `test_two_rooms_with_one_handle_are_noted_and_the_daemon_still_starts` |
| I7 | transport errors from Mattermost surface as aiohttp's HTML 500 on `send`, `attachment` and `done`; on `done` the expiry is cancelled before `_backend_failure`, whose notice raises, so the lease stays with no expiry | cheap, the `done` half `silent` | **FIX** `PlatformError` at the connector boundary (4xx stays `RefusedPost`, 403/404 on a file is `KeyError`), 502 with `{"error", "thread"}` on the three handlers, `_notice` swallows it, `_post_reply` uncounts (whether it landed is unknown; the agent reads the room, design §3.3) | `test_a_platform_that_does_not_answer_is_502_and_a_turn_still_ends`, `test_transport_failures_are_platform_errors_and_a_missing_file_a_key_error` |
| I8 | a reload that turns `sweep_interval_seconds` or `classifier_enabled` on changes nothing until a restart; the operator is told "applied" | cheap, `silent` | **FIX** `update()` takes the classifier and starts the sweep timers when the interval was off | `test_a_reload_that_turns_sweeps_and_the_classifier_on_starts_them_in_place` |
| I9 | `reset_pending` is cleared when the wake is issued; a restart before the poll loses it | cheap | **FIX** cleared at the poll, when the agent has it | `test_reset_stays_pending_until_the_agent_polls_the_wake` |
| I10 | a state file without `format` is a `KeyError` at start | cheap (loud) | **FIX** treated like an unreadable file: `[ERROR]` note, the room starts fresh | `test_a_state_file_of_another_format_is_noted_and_the_room_starts_fresh` |

**Composition:** 10 findings, 10 fixed, 0 dropped — an adoption rate of 100%, which the method flags as "triage not running"; the honest reading is that an internal round on fresh code finds the defects the author would have fixed anyway, and the gate that mattered was `cheap` on every one (the largest fix, I1/I2, is ~25 lines across two files). Pattern: 6 of 10 were on the event/reload path of `service.py`, all of the kind "a step before the state was registered or refreshed". The sweep for the pattern is the five service tests above; a Codex finding of the same kind on `service.py` is the signal to look for a missing registration step rather than patch the finding.

**Cost:** reviewer agent ~13 min; triage and fixes ~40 min; one rater.

**Status: open** — Codex round next.

## 2026-11-22 — PR #211 round 1 (Codex on `4ef8675`, `coop/{service,config,daemon}.py`, `coop/connectors/mattermost/{connector,rest}.py`, `coop/doorbell/api.py`, `coop/room/core.py`)

`chain-check.py`: one round, no chain (the detector has nothing to chain yet; rater 2 notes by metadata that F4's branch was written in the internal round's fix c2ce8dd — the first Codex round reviewed that round's fixes, which is expected, not a chain). **Control finding:** none in the batch; rater 2 points out the ledger now holds two rows marked settled (#181 r9 F1 "implemented", #208 r2 G3 "decided") — neither is an observed-outcome settlement of a drop or a rate, so neither is a control. *Agreement in this round is not evidence of independence.*

| # | finding | rater 1 | rater 2 (blind) | verdict | evidence |
|---|---|---|---|---|---|
| F1 | `RoomLog.hosted` never filled by the daemon: every real attachment fetch is a 404 | FIX (cheap, silent) | FIX (cheap) | **FIX** `log.hosted = core.hosted` (1 line) | `test_an_attachment_is_fetched_through_a_hosted_bot` |
| F2 | a connected bot whose credentials change in the file is not reconnected by `reload` | FIX (store token+username per connection, ~10 lines) | FILE (scored 0.0–0.6 h/yr net, payback 3–∞ y; the cheapest form needs `_connected` to become a dict = a named concept, so not `cheap`); a 4-line "restart to apply" note is cheap | **MAKE IT LOUD + FILE** rater 1 conceded on checkable grounds: the fix adds state the connection does not keep today, which is the concept the gate counts. The warning covers the detectable case (username / `token_file` path); a rotated token behind the same path is filed. Reversal: a bot whose sends 504 after a reload that reported success, "reconnect failed" in the log. Revisit 2027-11-22 | `test_a_reload_that_changes_a_connected_bots_credentials_says_a_restart_is_needed` |
| F3 | resync starts from nothing when no live post came since start: one page, the rest lost | FIX (cheap, silent) | FIX (cheap, silent) | **FIX** `history()` seeds the mark from its newest page (3 lines) | `test_resync_starts_after_the_startup_history_when_no_live_post_came_yet` |
| F4 | `PlatformError` and `RefusedPost` both 502; the client says "refused" for an unknown outcome | FIX (cheap) | FIX (cheap); "not just indistinguishable — misattributed" | **FIX** 504 ↔ `LostResponse` (5 lines) | `test_a_platform_that_does_not_answer_is_504_and_a_turn_still_ends`, `test_a_504_is_a_lost_response_the_agent_reads_the_room_for` |
| F5 | a reset wake lacks the unfinished threads' posts, which design §3.4 promises | FIX (cheap) | FIX (cheap); ranked second: in enforce mode the hint says must-reply and the read has nothing | **FIX** payload ∪ `thread_posts` of each unfinished thread (5 lines) | `test_a_reset_wake_serves_the_unfinished_threads_posts_again` |
| F6 | two bots' DMs with one person share `<server>:<counterpart>`; the second is refused at every start | FIX (cheap: `dm:<agent>:<counterpart>`) | FILE (scored 2–6 h/yr, payback 1–3 y; "a naming decision, not a line"; decide before handles are public) | 🙋 **escalated to the owner** — the handle format is operator-visible and no document settles it; while open the finding is FILE. Proposal: `<server>:dm:<agent>:<counterpart>` | thread left open |
| F7 | room parameters not type-checked; `enforce: "false"` is enforce mode | FIX (cheap, silent) | FIX (cheap, silent) | **FIX** annotation check in `_room` (9 lines) | `test_room_parameters_are_type_checked` |
| F8 | channel members: one page of 200 | FIX (cheap) | FIX (cheap) | **FIX** page loop, stopping on a page that adds nothing (8 lines) | `test_members_are_paged_past_two_hundred` |
| F9 | two websockets deliver out of order; the cursor passes a post | MAKE IT LOUD (rate ≈ 0: a whole turn inside ms of skew) | MAKE IT LOUD + FILE; **the stated mechanism cannot occur** (`websocket.py` awaits each frame in turn, so every connection emits P1 before P2 and the FIFO queue admits some P1 first); two other orderings are real and silent (own REST post ahead of an in-flight human post; a resync task interleaving with live frames), window unbounded in the code | **MAKE IT LOUD + FILE** converged: rater 2's trace is checkable and rater 1 was wrong about the mechanism, right about the verdict. `_warn_if_late` logs a post below a cursor or below an issued wake's mark; the fix (a wake that absorbs late arrivals, or a cursor that stops at the lowest undelivered position) is a core invariant, filed with the warning as its measurement. Revisit 2027-11-22 | `test_a_post_arriving_below_a_cursor_or_a_wakes_mark_is_logged` |
| F10 | the pid file is not a lock; two `coop start` in one instant both run, the loser unlinks the winner's file | FIX (cheap) | FIX (gate only; would DROP on economics: 0.3 h × 0.01–0.1/yr) | **FIX** `O_CREAT|O_EXCL`, release only by the holder (20 lines) | `test_the_pid_file_is_taken_once_and_released_only_by_its_holder` |
| F11 | malformed nested state raises past `_load_room_doc` and fails the start | FIX (cheap) | FIX (gate only; low value); the owning layer is the store | **FIX** `_restore` wraps both `load_room` calls, notes, clears the partial load (10 lines); the store-level `check_room_doc` rater 2 names is the clean shape and exceeds the gate — noted, not done | `test_malformed_saved_threads_start_the_room_fresh_loudly` |
| F12 | bad YAML is a traceback from `coop start` | FIX (cheap) | FIX (cheap, in `load()` itself) | **FIX** `load()` raises `ConfigError` (3 lines) | `test_an_int_serves_a_float_parameter_and_a_bad_yaml_file_is_a_config_error` |

**Convergence:** 9 agreements; F9 converged on checkable evidence (rater 1 conceded the mechanism); F2 converged on checkable evidence (rater 1 conceded the gate: the fix needs new connection state); F6 escalated. **Ranking vs Codex:** both raters demote F9 (the cited trigger is unreachable) and F6 (loud, a design gap) from P1; F3 and F7 are silent and rank above their size; Codex's P2 on F2 is right. **Round composition:** 12 findings — 5 of a kind "a state the daemon holds is not kept in step" (F1 log.hosted, F2 credentials, F3 mark, F11 partial load, plus the internal round's six), 3 silent, 4 edge/loud. Not all edge: a second Codex round is requested.

**Cost:** ~1 h 20 min (two raters ~14 min each in parallel, fixes and 14 tests ~45 min, replies ~10 min).

**Status: open** — round 2 requested on `c4f2ebc`; F6 awaits the owner.

## 2026-11-22 — PR #211 round 2 (Codex on `5ba2fef`, `coop/{service,daemon,cli,config}.py`, `coop/room/core.py`, `coop/connectors/normalize.py`)

`chain-check.py`: round 2 has one finding on the previous round's fix in `coop/service.py` and one in `coop/daemon.py` (streak 1 each; no chain). Rater 2 corrected the attribution by blame: the `service.py` line is `old, self.config = …`, touched only to keep `old` — the listener defect (G8) is the original reload's; the `daemon.py` one (G2) is genuinely on round 1's F10. **Control:** none; agreement is not evidence of independence.

| # | finding | rater 1 | rater 2 (blind) | verdict | evidence |
|---|---|---|---|---|---|
| G1 | two agents' token files with one value: the later agent silently wins; one client acts as the other | FIX (cheap, silent) | FIX (cheap; cross-agent identity is a security defect by ADR 0001, reachability not rate) | **FIX** refused in `_set_tokens`, before a reload switches | `test_two_agents_with_one_token_refuse_the_configuration` |
| G2 | the pid file's stale replacement unlinks by pathname; the empty-file window after `O_EXCL`; two starts both pass | FIX (tmp + `os.link`, content-checked unlink, ~8 lines) | DROP the race (≤ 1e-3/yr, ≤ 1e-2 correlated; `hours_per_hit` 1–3; the fix is `flock` with daemon-life state, net ≤ 0) + FIX the docstring, which claims what the code does not do; **the site is wrong**: `is_running()` → `release_lock()` unlinks by pathname before `acquire_lock` is reached, so a patch at `:42` leaves the same window and is a chain's second link | **DROP + docstring** converged: rater 1 conceded on the checkable site (`daemon.py` `is_running`/`release_lock`). Reversal: two `coop daemon running (pid=…)` lines with different pids and no `stopping` between; revisit 2027-11-22. If the owner wants the lock real: flock in one reshape, never a third patch here | docstring in 5ed1dd5 |
| G3 | a classifier result in flight is accepted after a reload disabled or changed the classifier | FIX (capture identity, drop the stale result, ~6 lines) | DROP (0.01–0.5/yr, harm ≈ 0, not silent — `classifier_retry` trace; **a result merely ignored leaves `decisions[post.id]` pending and the post held**, so the fix needs a generation that also resolves it) | **DROP** converged: rater 1's fix shape was wrong in a checkable way. Reversal: a `classifier_decision` trace for a post after an `update` that disabled the classifier; revisit 2027-11-22 | — |
| G4 | a malformed `agents.json` (`[]`, `agents: []`) aborts the start | FIX (cheap) | FIX (cheap; round 1 F11's sibling the sweep missed; the store-level check is the clean layer) | **FIX** one tuple widened | `test_malformed_agents_state_is_noted_and_bios_start_empty` |
| G5 | a saved `cursor: null` makes the floor `None` → one page; posts before it lost silently | FIX (cheap, silent) | FIX (cheap, silent; the only lost-delivery in the batch; Codex's P1 right by consequence, high by rate 0.02–0.3/yr) | **FIX** `exhaust` when any saved cursor is null: page to the start or the cap | `test_a_saved_null_cursor_backfills_to_the_start_of_history` |
| G6 | `add_hosted` then `start()` schedule two periodic timers per bot in every daemon room | FIX (cheap) | FIX, knowingly against the gate's letter (a `started` flag is a named concept; scored it is FILE band) because filing costs more than the 3-line fix and the tax is nil; Codex's "second catch-up right after a turn" does not follow | **FIX** `started` flag | `test_a_bot_hosted_before_start_gets_one_periodic_timer_not_two` |
| G7 | `config tls` replaces the live certificate before validating | FIX (temp files + swap) | FIX (cheaper: validate first, the loader never reads the files; 0 new concepts) | **FIX** reordered, per rater 2 | manual: the existing tls test covers the success path |
| G8 | reload accepts `gateway.listen`/`tls` changes it cannot apply and says "applied"; design line says only `servers` needs a restart | FIX (refuse, like servers) | FIX as a warning note: a refusal would fail every reload after `config tls` until a restart, including `config add agent`'s; **the wrong design sentence outranks the bug** | **FIX** warning + design §4 sentence, per rater 2 | `test_a_reload_that_changes_the_listener_says_a_restart_is_needed` |
| G9 | a person whose username is an agent's name (bot username differs) is taken for the bot: posts never wake it, listed as a bot | FIX (rename `<username>~` in `Names`) | MAKE IT LOUD + FILE (0.06–0.3/yr; the full fix is distinct namespaces end to end ≥ 1 day; the rename is a naming decision like round 1 F6) | **MAKE IT LOUD + FILE** `Names.collides`, warned from `set_members`; the configuration refuses the half it sees. The namespace decision goes to the owner with F6. **Settled 2026-11-22:** the owner chose the platform username as the room's one namespace; PR #212 removes `Names` and the warning, binds agent to username per room (`Gateway.bind`), and replaces the three tests with the crossed cases | `test_a_person_named_like_an_agent_is_a_person_the_bot_is_its_username`, `test_crossed_usernames_wake_by_binding_not_by_name`, `test_the_binding_is_per_room_and_strict_an_unbound_bot_of_an_agents_name_is_not_the_agents` (PR #212) |

**Convergence:** 6 agreements; G2 and G3 converged with rater 1 conceding on checkable evidence (a second unlink site; a fix that would hold a post forever); G9 converged on the gate (the rename is a namespace decision). **Pattern (rater 2):** three findings across two rounds are "reload neither applies X nor says so" (r1 F2 credentials, r2 G3 classifier, G8 listener) — a test enumerating every configuration section against applied / refused / warned on reload would close the class; noted for S3-2. G4 is r1 F11's sibling the sweep missed: a store-level `check_room_doc` / `check_agents_doc` is the layer that owns both. **Ranking vs Codex:** G5 and G1 top (silence; identity), G8's doc half next; G2 and G3 bottom, below their P2. **Round composition:** 9 findings, 2 silent (G1, G5), 2 dropped, 1 loud, the rest cheap loud fixes; a third round is requested, with the owner's convergence rule in view (an all-edge round ends it).

**Cost:** ~1 h (two raters ~10 min in parallel, fixes and 9 tests ~35 min, replies ~10 min).

**Status: open** — round 3 requested on `5ed1dd5`; F6 (DM handle) and the namespace split await the owner.

## 2026-11-22 — PR #211 round 3 (Codex on `710b87f`, `coop/{service,config,cli}.py`, `coop/connectors/mattermost/connector.py`)

`chain-check.py`: round 3 lands on no previous fix (no chain). **Control:** none; agreement is not evidence of independence.

| # | finding | rater 1 | rater 2 (blind) | verdict | evidence |
|---|---|---|---|---|---|
| H1 | one room failing to open (`members()`/`history()`) reports the whole bot not connected; its other rooms unhosted | FIX (cheap: per-room try) | FIX (cheap); **mechanism corrected**: at start the error refused the whole daemon (§14.3.1 breached); at reload it did retry from `_rooms_of`, so "until restart" was false; `members()` is the one REST call left outside the `PlatformError` boundary (sibling of internal I6/I7) | **FIX** `members()` wrapped; `_host` catches `(ConfigError, PlatformError)` and notes `[ERROR] <handle>: not opened` | `test_one_room_that_cannot_open_is_noted_and_the_bots_other_rooms_are_hosted` |
| H2 | `listen: host:not-a-port` passes load, fails inside the daemon | FIX (cheap) | FIX (cheap, edge, lowest value; keep 0 valid) | **FIX** | `test_bad_ports_and_falsy_sections_are_refused` |
| H3 | `config add agent` writes the token before validation | FIX (cheap, reorder) | FIX (cheap, edge; the "overwritten orphan token" half was dead: nothing reads a token without an `agents` entry) | **FIX** reorder | `test_config_add_agent_leaves_no_token_behind_when_the_configuration_is_refused` |
| H4 | a newly hosted bot's cursor is in memory only until the first commit; an unclean stop loses everything since start | FIX (cheap, **silent**) | FIX (cheap, silent, top of the batch by consequence; rate bounded by unclean stops 0.3–3/yr × 0.3–0.8) | **FIX** `_save_room` after `add_hosted` | `test_a_newly_hosted_bots_cursor_is_on_disk_before_any_turn` |
| H5 | a group message (`G`) as `is_dm=True`: every post addresses every hosted bot, the classifier skipped | FIX (cheap) | FIX (cheap; a documented rule — design and the frozen `watcher_rule.py` say 1:1 only — so the one-liner restores it rather than decides; independent of the F6 handle escalation) | **FIX** `is_dm` only for `D` | `test_a_group_message_is_a_room_not_a_one_to_one_dm` |
| H6 | `rooms: []` / `agents: false` silently read as `{}` | FIX (cheap, silent) | FIX (cheap; the `gateway`/`classifier` siblings have the same form) | **FIX** `_mapping` substitutes `{}` for absent/null only, siblings included | `test_bad_ports_and_falsy_sections_are_refused`, `test_port_zero_and_null_sections_are_fine` |
| H7 | a leave from an unhosted room leaves `_rooms_of` stale; a later rule hosts a room the bot left | FIX (cheap) | FIX (cheap); **worse than stated**: the stale entry's `members()` escaped through H1's hole and wedged every later reload until restart | **FIX** `_rooms_of` maintained on every leave; with H1 the residual is a note | `test_a_leave_from_an_unhosted_room_is_forgotten_so_a_later_rule_does_not_host_it` |
| H8 | a reload adding a roster-only bot: members normalised under the old names, the bot reads as absent | FIX (cheap) | FIX (borderline cheap: the refetch must be guarded or it recreates H1; FILE defensible since it self-heals on the next membership event) | **FIX** guarded refetch when the name mapping changed | `test_a_reload_that_adds_a_roster_only_bot_renormalises_the_members` |

**Convergence:** full agreement on all eight; rater 2 corrected the consequence of H1 (half) and H7 (worse), both checkable, and both raters named H1/H7/H8 as one kind — an exception or stale state on the `_host`/reload path, the class the round-1 and round-2 logs told the next rater to look for — fixed as one sweep. **The pattern's sweep:** `test_every_configuration_section_is_applied_refused_or_said_on_reload` walks the sections (room agents, agent token, server url, bot credentials, listener, classifier, guests, the rule itself) against applied / refused / warned; the next reload finding of this kind is a missing row there, not a patch. **One more, outside the eight (rater 2):** `dump_room` writes only `core.persisted`, so a save while a bot is not hosted (it failed to connect, or is hosted later in the same start) drops that bot's saved cursor from disk until it is hosted again; a crash in that window loses it. FILE: `dump_room` could carry the saved bots not in `persisted`. Reversal: a restart note "no saved cursor" for a bot the previous run had saved; revisit 2027-11-22. **Composition:** 8 findings — 1 silent (H4), 3 reachable-now with a real consequence (H1, H5, H7), 4 edge. Not an all-edge round: a confirming round is requested on the fix commit; by the owner's rule it closes the PR if it comes back all edge.

**Cost:** ~55 min (two raters ~10 min in parallel, fixes and 13 tests ~35 min, replies ~8 min).

**Status: open** — round 4 requested on `c5f0f1c`; F6 (DM handle) and the namespace split await the owner.

## 2026-11-22 — PR #211 round 4 (Codex on `539c2ee`, `coop/service.py`, `coop/doorbell/api.py`, `coop/connectors/mattermost/connector.py`)

`chain-check.py`: no chain (one line at `service.py:539 @ 5ba2fef` could not be blamed — moved since — so absence is unproven for it). **Control:** none; agreement is not evidence of independence.

| # | finding | rater 1 | rater 2 (blind) | verdict | evidence |
|---|---|---|---|---|---|
| J1 | archived rooms are hosted | DROP: probed on the docker Mattermost 11.x — `GET /users/{id}/channels` lists no archived channel without `include_deleted`; a post into one is 400 → `RefusedPost`, traced | FIX (cheap, 2-line guard at the one seam; the trigger unverified from the tree; the finding's `RoomLog.archived` half is wrong — a set of thread ids) | **FIX** the guard, with the probe recorded: at connect the case cannot occur; the field now has a reader. A channel archived while hosted is a lifecycle event outside this increment | `test_an_archived_room_is_not_hosted` |
| J2 | a room send without the `thread` key → 500 | FIX (cheap; the "authenticated bad request → 500" lens) | FIX (cheap; in the decoder, which owns "absent = null", not the API) | **FIX** `decode_reply` `.get` | `test_a_room_send_without_the_thread_key_is_a_new_top_level_post_not_500` |
| J3 | `typing` has no call site | deferred (plan S3-2) | DROP for this PR: the PR body's deferral list is the only record in reach (the plan is outside the tree); reversal: S3-2 merges with `typing` uncalled | **deferred** — thread left open as the pointer | — |
| J4 | a room reopened in one daemon reuses wake ids; a late `done`/`send` can land on the new lease | FIX (cheap, per-open seed) | FIX (cheap; carry the closed core's counter forward — strictly monotonic, where a per-open time seed is only probably unique); **silent, reachability unresolved** (the tree ships no poller; design §3.4 serial vs §3.2 one request always open); the PR body's "its `done` then finds no lease, by design" was false after a reopen | **FIX** per rater 2's shape; PR body corrected | `test_a_room_reopened_in_the_same_daemon_never_reuses_a_wake_id` |

**Convergence:** J2–J4 agreed; J1 converged on rater 2's shape with rater 1's probe as the evidence the tree lacked. **Composition:** J1 edge (cannot occur at connect), J2 edge + loud, J3 deferred, J4 silent — by the letter not an all-edge round; **both raters close the PR anyway**: every fix ≤ 3 lines in a function no earlier round touched, no chain in four rounds, and a fifth round would review five lines. **Whole PR:** internal 10 + Codex 12/9/8/4 = 43 findings; 36 fixed, 4 loud + filed (r1 F2 rotated token, r1 F9 late post delivery, r2 G9 namespace, r3 dump_room), 3 dropped (r2 G2 pid race, r2 G3 stale classifier result, — ), 1 deferred (typing); 2 escalated to the owner (r1 F6 DM handle; the namespace split). Adoption 84%. Pattern across rounds: "a state the daemon holds is not kept in step on a hosting/reload path" — 12 of 43; closed by the reload enumeration test in round 3. Rater disagreements: 6 of 33 scored twice, every one on `cheap`'s shape or on the mechanism, none on a number; rater 1 conceded 5 of 6 on checkable evidence, 1 escalated.

**Cost:** ~40 min this round; ~4 h 40 min across the five rounds (reviewer/rater agents ~1 h in parallel, fixes and ~50 tests ~3 h, replies and logs ~40 min).

**Status: closed** — fixes pushed (`8430821`); no further Codex pass; the PR is handed to the owner for merge with two open threads awaiting his decision.

## 2026-11-22 — PR #212 internal round (reviewer agent on `2679209`, lenses: other-namespace lookups, binding consistency, reload, persistence, deleted checks, weakened tests)

Increment: the room core works in the platform's namespace; the agent name is bound to the bot's username per room. Chain-check: not applicable (no Codex round yet). No blind second rater: every finding passed the `cheap` gate, so nothing was scored; recorded as *uncorroborated*.

| # | finding | gate | verdict | fix / test |
|---|---|---|---|---|
| N1 | a second `_host` for a room still inside `_open_room` hosts the bot before `add_room`, so `bind` raises, `add_room` then self-binds the username to a phantom agent, and every later `coop reload` raises `KeyError` after `self.config` was swapped (half-applied) | `cheap`, silent (the bot is hosted but never woken) | **FIX** | `add_room` right after the room is registered, before the first await; `_unhost` resolves the username through the binding. The pre-existing half (a second `_host` taking its cursor from a half-backfilled log) is **FILE** → plan S3-2, decay 2027-02-23, reversal: a `"cursor": null` saved for a bot in a room with posts |
| N2 | the room document keyed `bots` by username, so the restart the username-change refusal asks for silently dropped the renamed bot's cursor, `paused` and unfinished set; the increment definition and design §2 say the cursor files are the agent's | `cheap`, silent | **FIX** | `_save_room` re-keys `bots` by agent name; `_host`/`_unhost`/`_backfill` read by agent; thread controls stay by username (the room's names). `test_a_renamed_bot_keeps_its_cursor_and_pause_across_the_restart_the_refusal_asks_for` |
| N3 | one `FORMAT` constant for both documents: the bump for rooms also refused `agents.json`, whose schema did not change | `cheap` | **FIX** | `AGENTS_FORMAT = 1` apart from the room `FORMAT = 2` |
| N4 | `rules.md` changed but `rules_version` stayed 1, so a running agent never refetches; its old `--to <agent>` goes out as a dead mention | `cheap`, silent for deployed agents (none yet) | **FIX + MAKE IT LOUD** | `RULES_VERSION = 2` beside the document; `test_rules_version_is_bumped_with_the_rules_document` pins (version, sha256 of rules.md) so the next edit fails locally unless both move |
| N5 | `coop status` prints usernames per room while `pause` takes agent names; the gateway's `done_stale` trace carries the agent name where every other `bot=` is a username | `cheap` | **FIX** status (`agent (username)` per room line); **DROP** the trace: no room owns a stale wake, so no username exists to name; a comment says so. Reversal: an operator or a transcript reader misreads `done_stale`'s `bot` as a username; revisit 2027-02-22 |

Test gaps the reviewer named: the bio path with agent ≠ username (added: `test_a_bio_reaches_each_room_under_the_bots_username_and_a_restart_restores_it_there`), the original bug's join path (added: `test_a_person_whose_username_is_an_agents_key_joining_a_room_hosts_nothing`), the `coop status` prefix match (tightened to `a (a_bot)`). Composition: 5 findings, 3 silent, all cheap; 4 fixed, 1 half dropped. Cost: one reviewer agent (~16 min), fixes ~40 minutes.

**Status: closed** — Codex on `2c11882`: "Didn't find any major issues" (👍, no review, no threads). Whole PR: 5 internal findings, 4 fixed, 1 half dropped; no Codex finding. The reload-enumeration row `username: b_bot → b2_bot` and the rename restart test are the new fences.

## 2026-11-23 — PR #212 round 1 (Codex on `e930f34`, `coop/service.py`, `coop/room/gateway.py`, `coop/doorbell/api.py`, `coop/connectors/base.py`)

Chain-check: no chain (first Codex round with findings; the 👍 on `2c11882` is not a round). Blind rater 2 scored from the code without the author's verdicts; no control (no settled entry with an observed outcome yet): agreement uncorroborated.

| # | finding | rater 1 | rater 2 | verdict | fix / test |
|---|---|---|---|---|---|
| K1 | a second join handler binds and starts a room still inside `_open_room`: the bot's cursor comes from the half-fetched log, its first read delivers the whole page (P1) | FIX (the start half is this PR's fix) | FILE: pre-existing on `9c02aab` (same pre-await registration, same `_ensure_started` from `_on_event`); room lifecycle, not namespace; silent; payback ~1.1 yr (0.15–6), P1 inflated (one `reset` recovers) | **FILE** — rater 1 conceded on the `git show 9c02aab` evidence; plan S3-2 entry carries the reversal observation (a `"cursor": null` in a room with posts; a first read older than the join); decay 2027-02-23 (re-score or close with S3-2) . The race test's comment says it pins the binding only |
| K2 | a reload renaming a roster-only bot leaves `members()` under the old name; the bot drops out of the classifier's offer (P2) | FIX, cheap, silent (the refresh I deleted) | FIX, cheap, silent; roster-driven not rename-driven (roles were read under the old roster) | **FIX** `_reload_room` refreshes members when the roster changed | `test_a_reload_renaming_a_roster_only_bot_refreshes_the_members`; the roster-only add test loses its hand-fed refresh |
| K3 | `bind` of an already-bound agent under another username leaves the old side (P2) | FIX, cheap (reject) | FIX as a guard; unreachable today (the daemon unbinds first, `_connected` fixes the username); P2 → P3 | **FIX** `bind` refuses a rebind; the same-username rebind stays idempotent | `test_an_agent_already_bound_in_a_room_is_not_rebound_under_another_username` |
| K4 | standalone `build_app` + default `Gateway` serves the v2 rules as v1 (P2) | FIX, cheap (constant to `coop/rules.py`) | FIX, cheap: the constant to `coop/room/gateway.py` as the `Gateway` default, no new module; no caller today, P2 → P3 | **FIX** rater 2's shape (the default lives where the default is) | the pin test imports it from the gateway |
| K5 | `connectors/base.py` module docstring still describes the agent-name contract (P3) | FIX | FIX; outranks K3/K4 (a wrong rationale the next connector author reads first) | **FIX** docstring | — |

**Convergence:** K2–K5 agreed on verdict and gate; K1 split on "the increment's job" and converged on checkable evidence (`git show 9c02aab:coop/service.py`), rater 1 conceding. **Ranking vs Codex:** K1's P1 inflated (recoverable, pre-existing); K5 above K3/K4. **Composition:** 5 findings, 2 silent (K1 filed, K2 fixed), 3 edge; not an all-edge round. Cost: rater 2 ~12 min, fixes ~25 min.

**Status: closed** — Codex on `4f2b972`: "Didn't find any major issues" (👍, no new threads). Whole PR: internal 5 + Codex 5 = 10 findings; 8 fixed, 1 half dropped (the trace field), 1 filed (K1, room lifecycle, plan S3-2). No chain. Adoption 80%.

## 2026-11-23 — S3-1c internal round (reviewer agent on `0441f0f`, lenses: persisted state, reload, the bot-to-bot filter's cases, `_username` at `_host`, positional `kind`, group `info.name`, coverage)

Increment: a room's handle is built in one place from its kind, every segment a platform name (`<server>:<channel>`, `<server>:dm:<bot username>:<person>`, `<server>:gdm:<digest>`); a direct channel with a bot the server's `bots:` lists is not hosted. Chain-check: not applicable (no PR yet). Blind second rater: yes (agent, findings only). No control finding (no entry settled by observation yet): agreement is *uncorroborated*.

| # | finding | rater 1 | rater 2 | verdict | fix / test |
|---|---|---|---|---|---|
| M1 | `coop reload` after the operator lists a DM's counterpart under `bots:` leaves the open DM hosted; a restart closes it (`_host` filters, `_reload_room` does not) | FIX, cheap, silent | FIX, cheap; not silent (`list` shows it); the consequence half "the counterpart's posts become agent posts" is untrue — `kind_of` already read the platform's `is_bot` | **FIX** rater 2's shape: `_bot_to_bot` predicate, `_reload_room` treats it as no rule ("no rule matches now; closed") | `test_a_direct_channel_between_two_bots_is_not_hosted` gains the unlisted-bot DM `d3` hosted at start and closed by the reload that lists `y_bot` |
| M2 | a group room is only its digest in `list` and in the "no rule hosts" log; a rule for one group means computing sha256 by hand | FIX, cheap | (a) log line FIX, cheap; (b) `name` in `list`: `control.py` is outside the diff, scored payback 1–6 y → FILE by the gate's letter, "would not object to pulling it in; say which" | **FIX both** — (b) pulled in by the author: two lines on the surface the increment names ("what `coop list` shows"); a scope call, not a number call, recorded as such | `control.py` `name`; `cmd_list` prints it after a digest handle; `test_list_prints_a_group_messages_platform_name_after_its_digest_handle` |
| M3 | the new connector test feeds `user_added` for a D channel; Mattermost announces a new direct channel with `direct_added` (rater 2 verified in `channel.go`/`websocket_message.go` on master: channel-scoped, no `user_id`; `group_added` per member), which the connector does not handle, and a `posted` in an unwatched room is dropped without a log — a person's DM opened after start is never answered until a restart | FILE: #211's path, only the test's premise is new | FILE on question (b) only; cheap by the letter (two names in the existing arm) and FIX band by score (payback 0.07–5 y); silent; MAKE IT LOUD costs the same edit as the fix; "make the test honest" | **FILE** → plan S3-2 with the late-post item (decide between the event names and delivery-as-membership; a debug line on the drop at minimum); decay 2027-02-23; reversal: a lab DM opened after start that never answers, or a `direct_added` frame on a hosted bot's socket. The test docstring now names `user_added` as the arm under test and `direct_added` as the platform's frame | — |
| M4 | three operator-facing strings still teach `<server>:<room name>` (`pause -h`, `service.py` docstring, `rule_for`) | FIX, cheap | FIX, cheap; rank `cli.py` first | **FIX** | — |
| M5 | a `rooms:` key in the pre-branch DM form `<server>:<person>` stops matching (INFO names the new handle) | PR body line | DROP as code (unreleased, population 1, loud with the remedy in the line, §14.2); the PR body sentence | **DROP** + PR body line; reversal: a lab config with a key equal to a person's username; revisit 2027-11-23 | — |

**Convergence:** M1/M4 agreed; M2(b) and M3 split on scope only (both raters: not a number call), M2(b) resolved by the author pulling it in, M3 by filing with the test made honest. Rater 2 corrected rater 1's M1 consequence (checkable: `roster.py` `kind_of`). **Composition:** 5 findings, 1 silent (M3, filed), none edge. Cost: reviewer ~10 min, rater 2 ~9 min, fixes ~20 min. Adoption 3.5/5.

**Status: closed** — PR #213, Codex on `af5e972`: "Didn't find any major issues" (👍, no review, no threads). Whole PR: 5 internal findings, 3 fixed (M1, M2 with `list` pulled in, M4), 1 filed (M3, runtime DM discovery, plan S3-2), 1 dropped (M5). No chain. Adoption 60%.

## 2026-11-23 — S3-2a internal round (reviewer agent on `f25f702`, lenses: the `created` null-cursor paths, `RoomRun.ready` waiters and failure, saved null cursors, the posted warning, `user_added` window, reload, coverage; findings probed with the repo's fakes)

Increment: a room the platform creates around a bot is discovered from the platform's own announcement (`direct_added` / `group_added`) and its first post is delivered; a second join during an open waits for the open; a join the platform cannot describe is an error line; a post in a room the connection was never told it joined is a warning. Chain-check: not applicable (no PR yet). Blind second rater: yes (agent, findings only; C901 measured on scratch copies: `_host` 10, `_on_event` 10, `_frame_handler.handle` 8). No control (no settled entry fits): agreement is *uncorroborated*.

| # | finding | rater 1 | rater 2 | verdict | fix / test |
|---|---|---|---|---|---|
| R1 | a `created` join on a DM that already has history and no saved cursor hosts with a null cursor; the page of old posts becomes triggers (a listed DM whose open failed, then reopened — Mattermost re-sends `direct_added`; or a `direct_added` between `add_bot` and the host loop). Silent. The comment "never gets here" was a wrong rationale | FIX, not cheap (new `_listed` map per agent in the service) | FIX, **cheap at the layer that owns it**: `Membership.created` is the connector's promise and `bot.rooms` already knows whether the account was in the room before the frame; `_listed` is a second copy at the wrong layer. Counter-case priced (a new DM whose first open failed loses its first post on the reopen: the `[ERROR] not opened` names the room, §14.4) | **FIX** rater 2's shape — rater 1 conceded on the layer (checkable: `base.py` `Membership.created` docstring, Step 3) | `created = event in ("direct_added", "group_added") and room_id not in bot.rooms` before the `.add`; the connector test feeds the reopen and asserts `created=False` |
| R2 | one `if` on `run.ready`: with two waiters and a failed first open, the second finds the reopened run with `ready` clear and hosts on its empty log (cursor None, the sweep then wakes it on posts older than its join) | FIX, cheap | FIX, cheap (`_host` stays 10) | **FIX** `while` | the race test: three joins, the first open fails and the next stalls, nothing hosted until it completes; fails on `if` (mutation-checked) |
| R3 | the posted warning fires per post in a channel the bot belongs to on another team (`bot.rooms` from the team-filtered list; `my_channels` is cross-team; the fake's `elsewhere`). Loud, wrong, unbounded | FIX, cheap | FIX, cheap; side effects checked (`_any_bot` may pick a member bot for an other-team id: more correct) | **FIX** `bot.rooms` from the unfiltered listing | the warning test posts in `c02` (team2) and asserts one line only |
| R4 | second bot of a group the platform created around two hosted bots gets the first post one sweep (30 s) late: A's `_ensure_started` replays it to A only, B's live copy is a duplicate | FIX, cheap-ish (sweep on a created join into a started room) | **DROP**: not cheap (`_host` → 11 measured; the no-branch shape is one line in `core.add_hosted` but `core.py` is outside the diff); scored 0.3–16 hits/yr × 0.02 h × 1.0, fix 0.5–1 h, tax 0.1/yr → net −0.09 to +0.2 h/yr, midpoint net < 0 | **DROP** — rater 1 conceded on the measurement and the score (a delay, not a loss; nobody remediates). Reversal: a second bot in a new group answering its first mention only after ~30 s, or a trace where a created room's second `hosted_added` is followed by that bot's first `turn_start` from a sweep. Revisit 2027-11-23. If reopened: `core.add_hosted`'s `if self.started:` requests an immediate sweep, not a `_host` branch | — |
| R5 | after `[ERROR] … joined not described`, a join the platform never re-announces (`user_added`, `group_added`) leaves the room's later posts dropped quietly; a reload does not retry (`_rooms_of` not appended); only a restart hosts it. Outcome pre-existing (main: the same aftermath after the websocket's `logger.exception`) | FIX the note ("until a restart"); retry FILE | FILE: not silent (the error line is the MAKE IT LOUD, paid); scored 0.01–1/yr × 0.25 h, fix 1–2 h (a retried set, new state) → payback 20 yr+; lifted from DROP to FILE by §14.3(3) ("retry a degraded section on a later reload rather than requiring a restart"), a SHALL this path misses | **FILE** + the note says "until a restart" → plan S3-2 (a join whose `room()` failed is retried on reload); decay 2027-11-23; reversal: an `[ERROR] … joined not described` line followed by an operator restart to host that room | — |
| R6 | `_ensure_started` and `core.add_hosted` docstrings false for created rooms | FIX | FIX; `core.py` outside the diff ruled in (a parenthetical on the function whose input this diff changed, citing the section it rewrote) | **FIX** | — |
| R7 | `_rooms_of` grows a duplicate `RoomInfo` per DM reopen; `_host_newly_ruled` walks them (harmless) | FIX, cheap | FIX, cheap (one line, `_on_event` stays 10; alone DROP by economics, the gate runs first) | **FIX** replace-by-id on append | — |

Rater 2's addition: the `ready` wait runs on the joining bot's frame task, so that bot's other rooms queue on the socket for the length of the open — one comment line in `_host`, not a fix. **Convergence:** R2/R3/R6/R7 agreed; R1 split on the fix's layer and R4 on the gate/score, both converged on checkable evidence (Step 3; a C901 measurement and a scored range), rater 1 conceding both; R5 agreed on FILE, rater 2's §14.3(3) citation lifts it from DROP. **Composition:** 7 findings, 3 silent (R1, R2 fixed; R4 dropped), none edge. Cost: reviewer ~22 min, rater 2 ~13 min, fixes ~25 min. Adoption 5/7.

## 2026-11-23 — PR #214 round 1 (Codex on `99a7d9a`, `coop/service.py`)

Chain-check: no chain (first Codex round). One finding, the internal round's R4 with a stronger consequence. No second rater: the gate decides, not a score.

| # | finding | rater 1 | verdict | fix / test |
|---|---|---|---|---|
| C1 | the second bot of a group created around two hosted bots is added with a null cursor after the room started; `_ensure_started` returns, its `posted` frame is a duplicate of the backfill, so "an initial post mentioning the later bot may never wake it" (P1) | **R4 reopened on new evidence**: the DROP priced a ≤30 s delay from the periodic sweep, but `_schedule_periodic_sweep` does nothing when `sweep_interval_seconds <= 0` (`core.py:286`), a setting the e2e and test configurations use — there the post is never delivered until another one arrives. Silent. With `core.py` already in the diff (R6), the one-line fix at the owning layer is `cheap`: `add_hosted` into a started room requests a sweep, which also catches a re-hosted bot up from a restored cursor instead of waiting for the periodic one. Ranking vs Codex: P1 → P2 (a delay by default, a loss only with the periodic sweep off) | **FIX** | `core.add_hosted`: `_request_sweep(bot, "hosted")` when started; `test_a_group_created_around_two_bots_delivers_its_first_post_to_both_at_once` (sweeps off; fails without the request, mutation-checked). R4's DROP entry is **settled: bit** — the reversal observation ("the second bot's first `turn_start` from a sweep rather than `addressed`") was reached by reading, not by a report, and the dropped rate missed the sweeps-off configuration |

**Status: closed** — Codex on `dd9c04a`: "Didn't find any major issues" (👍, no new threads). Whole PR: internal 7 + Codex 1 = 8 findings; 6 fixed (R4/C1 counted once), 1 filed (R5, a reload retry for a join `room()` could not describe), 1 dropped then reopened and fixed. No chain. Adoption 75%. First settled DROP in the log (R4, bit): a control for the next round.

## 2026-11-24 — S3-2b internal round (reviewer agent on `3460137`, lenses: the `Sent` type at every caller, typing scheduling, decision eviction states, the undescribed-join lifecycle, the thread-age seed against `_thread`/`prune_threads`/`dump_room`, mutants of every new test, the rules bump)

Increment: the S3-2 deferrals that make the daemon say and bound what it could only count — a measure-mode `send` returns the rules it would have refused and the CLI prints them; an addressed wake's pick-up sends the bot's typing indicator; classifier decisions are evicted once every hosted cursor has passed their post; a join `room()` could not describe is retried on reload; a thread first seen through a post is as old as the post. Chain-check: not applicable (no PR yet). Blind second rater: yes (agent, findings only, the method and the constants; every fix shape tried on a shadow copy, C901 measured). **Control: R4 (#214, settled: bit) was sent as F9 and the rater dropped it as cannot-occur — correctly: its fix (`add_hosted` requests a sweep, dd9c04a) is on HEAD, so the finding is false on this tree.** A settled entry whose fix has since merged cannot serve as a control against HEAD; it needs a tree from before the fix, or a settled entry whose code still stands (the ledger intro says so, 2026-10-07; this round repeated the mistake). Agreement is therefore *uncorroborated*. Lesson for the next round: pick the control from the settled rows whose code is unchanged (#181 r9 F1 is the other one).

| # | finding | rater 1 | rater 2 | verdict | fix / test |
|---|---|---|---|---|---|
| F1 | the thread-age seed (6ac9c61) judges a replayed control by its age now: a mute said before an outage longer than the TTL, in a thread that kept posting within the TTL, is dropped at restart — the direction worse than the one it fixed (a human's mute gone, silent) | FIX: skip the now check while `replaying` | FIX, `cheap` (6 lines): expire against the post's time in `_on_post`, skip the now check while replaying; spec: the TTL is the gap between thread posts; scored alone FILE/DROP (0.015–0.6 hits/yr), the gate decides. Also: the commit's "no saved state → 40 pages" premise is off — `_backfill` exhausts only on a saved null cursor; with no state it fetches one page | **FIX** rater 2's shape (post-to-post in `_thread_seen`, the now check skipped while replaying — rater 1's shape alone kept a mute a gap longer than the TTL should have ended). The commit message's premise corrected in the PR body | `test_a_replayed_control_whose_thread_kept_going_is_kept_through_an_outage_longer_than_the_ttl`; mutation-checked both halves (the guard needs a middle post to bite, the first draft of the test had none) |
| F2 | a `created` join `room()` could not describe is, on the retry, hosted from the latest post: the person's first message is never delivered and nothing says so (silent) | FIX: carry `created` with the entry (~10 lines) | MAKE IT LOUD (one note, true for every retried room: a non-created join is also hosted at the latest post at reload) + FILE the carry: not `cheap` (18 diff lines, a parameter and per-room state); scored 0.015–0.9 hits/yr × 0.1–0.3 h, fix 0.5 h, tax 0.1 → payback 3 yr–∞ | **MAKE IT LOUD** now; the carry **escalated to the owner** (gate split: rater 1 counts `Membership.created` carried as no new concept; rater 2 counts a per-entry flag as one). FILE while open, decay 2027-11-24; owner: track (#216), skip for now | the retry test asserts the `[WARNING] … not delivered` note |
| F3 | a join that succeeds after a failed one for the same room leaves the `_undescribed` entry: a later flaky reload says "still not described" about a hosted room, one needless `room()` per reload | FIX, cheap | FIX, cheap (one statement, `_on_event` stays 10); trigger real: a reopened DM is announced again | **FIX** | `test_a_join_announced_again_and_described_now_is_not_asked_about_on_reload` |
| F4 | `coop send` prints "[WARNING] posted, but …" when the control resolved to nothing and nothing was posted | FIX, cheap | FIX, cheap; leave `rules.md` (a bump for an edge the agent also sees as no post line) | **FIX** reworded ("the send broke a rule this room does not enforce: …") | the CLI test's pin |
| F5 | `_retry_undescribed` catches `PlatformError` only; another exception from `room()` escapes `reload` after the config switch, before `_host_newly_ruled`/`_ensure_started` | DROP, cannot-occur: the Mattermost connector wraps every httpx error | FIX (gate, 1 line `except Exception`), flagged as the likely disagreement: `rest.py` `r.json()` raises `ValueError` on a 200 that is not JSON (a proxy's page) — not an httpx error; `base.py` states no contract for `room()` | **FIX at the owning layer** — rater 1 conceded on checkable evidence (`rest.py:27`); the fix is not the broad except but `_json` raising `httpx.DecodingError` for a non-JSON 200, which `room()`, `members()`, `history()` and `post()` already turn into `PlatformError`, covering `_on_event` too | `test_transport_failures_are_platform_errors…` gains the non-JSON 200 case |
| F6 | a bot hosted at a later reload with a restored cursor below the eviction floor finds no decision for a post in its backlog within the decision TTL | DROP | DROP (scored, net ≤ 0; the one-term shape fails the increment's own test); LOUD priced (~4 lines, new field) and not taken | **DROP** — ledger row | — |
| F7 | `FakeConnector.now_ms = 1_000_000` with the wall-clock service clock makes every fake post ~1000 s old: with the seed a live `mute:` in a service test is dead on arrival; no current test sets one | FIX if no test pins a literal position | FIX (0.5–4 hits/yr for test writers; no literal position pinned, 518 pass) | **FIX** `int(time.time() * 1000)` | — |
| F8 | the trace catalogue lacks `typing` (and four older kinds) | FIX the line | FIX `typing`; FILE the four older + an enumerating test | **FIX** `typing`; the older four a ledger row | — |
| F9 | (control, R4) the second bot of a group created around two hosted bots gets the first post one sweep late | — (known) | DROP, cannot-occur: traced the replay path to no suspension between `run.started = True` and `core.start()`, and `add_hosted` into a started room sweeps at once | control invalid on HEAD (see above) | — |

**Convergence:** F1/F3/F4/F7/F8 agreed; F1 converged on rater 2's shape (checkable: a scenario with a post gap longer than the TTL inside the replay); F5 converged with rater 1 conceding on `rest.py:27` and the fix moved to the layer that owns it; F6 agreed DROP. **Escalation:** F2's carry (gate split) — to the owner with the PR. **Composition:** 8 findings + 1 control; 3 silent (F1, F2, F6), 1 harness, 1 doc. **Ledger note:** no rows exist for the DROP/FILE verdicts of PR #210–#214 (the ledger's last row before this round is 2026-11-21); re-derive them from the round tables, as the ledger intro says, in a docs PR — not this one. Cost: reviewer ~24 min, rater 2 ~29 min, fixes ~35 min. Adoption 6/8 (F6 dropped, F2's carry filed).

**Status: closed** — Codex on `2eba37a` (PR #215): "Didn't find any major issues" (no review, no threads). Chain-check: not applicable (one Codex round, no findings). Whole PR: internal 8 + Codex 0 = 8 findings; 6 fixed, 1 dropped (F6), 1 loud with its carry filed (F2, #216; the owner chose to track it, not fix it now). Adoption 75%.

## 2026-11-25 — S3-2c attachments internal round (two lens reviewers on `3267cff`: streaming/error paths; handles/limits/design fit)

Increment: an attachment handle lives as long as the room's posts it was minted for, a fetch and a send's files are streamed under `gateway.attachments` limits, and the gateway counts per agent what a wake delivered and what was fetched before `done`.

Chain-check: not applicable (internal round, no PR yet). Two reviewers, 20 findings (8 + 12), merged below where they overlapped; a blind second rater scored the five judgment calls plus a control.

| # | finding | rater 1 | rater 2 | verdict | fix / test |
|---|---|---|---|---|---|
| F1 | the room lock is held while the agent streams a send's files (reproduced: another bot's send and an inbound post waited ~2.8 s behind a 3 s trickle); a send past its lease ends as a backend failure after it posted | FIX: two-phase (check under the lock, upload released, post under the lock), ~60 lines + a protocol method; scored 1–100/yr × 0.02–0.1 h, payback 0.2 yr–∞ | DROP + MAKE IT LOUD: hits worth ~0 h pre-production, fix 6–12 h + tax, and two-phase opens a refuse-after-upload gap whose orphans cannot be deleted (Mattermost has no file delete call, checked against `api/v4/source/files.yaml`); the lease half is sizing, not the lock | **DROP + MAKE IT LOUD** — rater 1 conceded on the checkable: no delete endpoint, so the "correct" fix contradicts §3.3's "a refused send uploads nothing"; ledger row, revisit at the production migration | `SLOW_POST_SECONDS` 30: `slow_post` trace + warning (`_note_slow_post`); §3.3 says what a send holds; `test_a_post_that_held_the_room_past_thirty_seconds_is_said` |
| F2 | a refusal (413/422/502) answered before the file parts are read races aiohttp's 10 s lingering drain: a client still streaming gets a transport error → `LostResponse` → "the reply may have been posted" for a send that was not (reproduced at 11 s) | FIX (a) client definite error when the multipart generator did not finish + (b) drain in the handler, ~16 lines | FIX, cheap: one kwarg, `AppRunner(lingering_time=max(10, transfer_timeout_seconds))`, verified (13 s body got its 413 with 20 s); (a) scored (a flag) → FILE the residual | **FIX** the kwarg (rater 2's shape, verified, cheaper); **FILE** (a) for the multi-file residual | `service._listen`; ledger row |
| F3 | `_send`'s `finally: ledger.add` runs for a file refused mid-stream (limits or platform): nothing posted, yet `done` without `--answered` is a normal turn; an up-front `check_files` refusal leaves the ledger alone | FIX, cheap (3 lines) | FIX, cheap (+6/−5, drafted; `_send` 8 → 8) | **FIX** | ledger added after `_post_reply` returns; `_post_failed` adds it for `RefusedPost`/`PlatformError` only; `test_a_file_refused_mid_send_leaves_the_thread_unanswered` |
| F4 | `_evict_handles` can drop a handle a live turn lists (a `reset` wake delivers posts below every cursor; a turn past the hour with `lease_seconds` 0/>3600) → `coop attachment` 404 mid-turn, `fetched` undercounts | FIX, cheap (4 lines) | FIX by the `cheap` gate (+4/−1; the scored route lands DROP at 0.0005–2/yr) — flagged as a gate call | **FIX** (agreed on the gate) | `held` = handles of every leased turn in the room; `test_a_handle_a_live_turn_lists_outlives_the_hour` |
| F5 | files uploaded before a later failure (a later file refused, the post refused) stay on Mattermost unattached; no cleanup | DROP + document (0.1–5/yr × 0.01 h × 0.56, net ≤ 0) | MAKE IT LOUD (a warning with the ids, +9/−2) + document; the proposed delete does not exist | **MAKE IT LOUD** + §3.3 — rater 1 conceded on the method: a `silent` finding is not dropped without pricing LOUD, and LOUD is 0.3 h | connector `post` warns the ids; `test_files_uploaded_before_a_later_failure_are_said_to_stay_on_the_server` |
| F6 | (control: #181 r9 F1, `save()` validates beside the resolved target) | FILE (known) | FILE — **but seen**: rater 2 read this ledger while orienting and said so; the control is void | — | lesson below |
| C1–C14 | cheap, fixed unscored: a file alone with `--to` dropped the recipients silently (`canonical_text`, `_check_recipients`); `fetched` recorded before a byte moved (now on exhaustion); a closed room's handles → 500 and never evicted (`remove_room` drops them, a race → `KeyError`/404); up-front limit refusals untraced (`check_files` traces); the platform-refused message doubled on the CLI (`reason` travels); `bounded` never refused fewer bytes than declared and the fetch passed no `expected` (both directions); a failure outside the except tuple (the agent's connection dropped mid-upload, h11's short-body error, a non-string `content_type`) left a phantom post in the rate window and a 500 (`except BaseException` uncounts; `_files_typed` checks the type); every broken download logged an aiohttp ERROR traceback (close the transport, return); the missing-part refusal carried no name; `r.json()` on a non-JSON 413 crashed the CLI (`_document`); `.part` left when the final rename failed; `turn_end` at `pause` lacked the two counters; §3.2 "to that agent" → "in that room", the REST-timeout rationale, the live-turn clause | | | **FIX** ×14 | tests: `test_a_file_alone_with_recipients…`, `…counts_as_fetched_only_when…`, `…shorter_than_the_posts_size…`, `…closed_rooms_handles…`, `…up_front_limit_refusal_is_traced`, `…failure_of_another_kind…`, `…one_error_line_naming_it`, `…final_rename_fails…`, `…hosted_cursor_is_behind…` (the floor half, which the first eviction test did not discriminate) |
| — | dropped on the evidence: "the multipart `reply` part is read whole with no bound" — rater B verified `BodyPartReader.read` caps it at `client_max_size` (aiohttp's own 413, text/plain), which is C-`r.json()` above | | | not a defect | |

**Convergence:** F3/F4 agreed; F2 agreed FIX, rater 1 took rater 2's cheaper verified shape; F1 and F5 were disagreements that converged with rater 1 conceding on checkable evidence (the absent delete endpoint; the `silent` gate's pricing rule). **Control:** void — rater 2 opened the ledger while reading the method's pointers and recognised the control; agreement in this round is **uncorroborated**. **Lesson (second time a control failed for a procedural reason):** the rater's brief must forbid opening `finding-triage-log.md` (the method file points at it) and describe the control with its code snapshot; a settled entry whose fix is merged can only be scored from the description. **Pattern (rater 2):** F2, F3, F5 are all "what the agent or operator is told after a refusal" — one paragraph in §3.3 now carries them. **Composition:** 20 findings; 2 silent judgment calls (F1, F3), 3 silent cheap ones (recipients, phantom post, `fetched`), 1 verified-false, the rest loud or doc. Cost: reviewers ~20 + 20 min, rater 2 ~16 min, fixes ~70 min. Adoption 18/20 (F1 dropped with LOUD, one not a defect).

## 2026-11-25 — PR #217 round 1 (Codex on `4278de5`)

Chain-check: 1 round, 6 findings, no chain. Rater 2 scored K1, K5 and a control (#215 F2 as of a5df3a3; the owner's answer was FILE → #216) with the ledger closed to it.

| # | Codex | finding | rater 1 | rater 2 | verdict | fix / test |
|---|---|---|---|---|---|---|
| K1 | P2 | `_post_failed` adds the ledger on every `PlatformError`, including one the connector raised from a file's upload before the post request: nothing posted, thread counted answered | FIX, cheap: `PlatformError(outcome_unknown=False)` from `_upload`, checked in `_post_failed` (~6 lines) | not cheap (a named meaning carried by two layers); scored net ≤ 0 at mid → **MAKE IT LOUD** | **MAKE IT LOUD** — rater 1 conceded on the gate's wording; the split is a ledger row | warning + `error=` on `platform_error`, docstring; `test_a_platform_error_during_the_upload_is_said_with_its_message` |
| K2 | P2 → P3 | `.nan`/`.inf` pass `_attachments`' lower bound | FIX, cheap | — | **FIX** | `math.isfinite`; two refusal rows |
| K3 | P2 → P3 | a reload that changes `transfer_timeout_seconds` leaves the runner's `lingering_time` at the old value | FIX, cheap: say it (as listen/tls) | — | **FIX** | `_note_listener_changes` warns; reload enumeration row |
| K4 | P3 | a 16-bit handle prefix: 1/65536 per restart that an old handle names a new file | FIX, cheap | — | **FIX** | `token_hex(4)`; the regex |
| K5 | P2 | the download deadline wraps only the platform reads; a client that stops reading holds the handler and the platform stream indefinitely | FIX, cheap (`asyncio.timeout` around the loop) | FIX, cheap: one `timeout_at(deadline)` taken before the fetch around prepare + writes (+7/−5, `attachment` stays at 10, measured) | **FIX** rater 2's shape (one bound, not ≤ 2T) | `test_a_download_that_runs_past_the_transfer_timeout_ends_short` (real time, 0.2 s) |
| K6 | P2 → P3 | the gateway passes the room's wall clock to `bounded`; an NTP step stretches or cuts a transfer | FIX, cheap: drop the `clock=` at both sites (the loop's monotonic default) | — | **FIX** | |
| C | — | (control, #215 F2) | FILE (known: the owner's #216) | DROP, scored at every corner with a reversal and a revisit | **not held**: rater 2's DROP differs from the owner's FILE; its economics are the same as the owner's "not now" and it priced LOUD; the control answer was a decision, not a score — a weak control, recorded as such | |

**Ranking vs Codex:** K1 and K5 top (K1 silent; K5 a hold with no bound); K2/K3/K6 below their P2 (an operator must type `.nan`; a reload of one knob; an NTP step during a transfer). **Convergence:** K5 agreed, rater 2's shape taken; K1 a gate split, rater 1 conceding on the method's wording (the attribute is a new named concept). **Control:** the rater did not open the ledger (said so); its verdict differed from the owner's by the DROP/FILE line only. **Composition:** 6 findings, 1 silent (K1), 5 cheap. Cost: rater 2 ~12 min, fixes ~25 min. Adoption 6/6 in some form (K1 loud).

## 2026-11-25 — PR #217 round 2 (Codex on `dd53464`)

Chain-check: 2 rounds, 11 findings, no chain. No second rater: an all-edge round (four cheap fixes, one bounded hold), fixed and closed under the owner's convergence rule (2026-09-06); L1's DROP is scored by rater 1 alone and said so in the ledger.

| # | Codex | finding | gate / verdict | fix / test |
|---|---|---|---|---|
| L1 | P2 → P3 | the platform's write of an uploaded chunk is outside `bounded`'s deadline: a slow `POST /files` holds the room past the bound by one write | not cheap (a second deadline around the connector's upload, crossing core → connector); scored: the hold is ≤ T + the REST write timeout (30 s), re-checked at the next chunk; **DROP**, ledger row | reply on the thread |
| L2 | P2 | `_items` records no recipients item for a file alone with `--to`, so the rule's counters miss what `_check_recipients` now applies | cheap → **FIX** | one line; the recipients test asserts the `rule` event at `done` |
| L3 | P2 | `<name>.part` is a predictable path: an existing file or symlink there is truncated and then deleted | cheap → **FIX** | `tempfile.mkstemp` beside the target; `test_a_download_never_writes_through_a_name_already_there` |
| L4 | P2 → P3 | `rest.upload`'s `r.json()` on a 2xx page raises a bare `JSONDecodeError` → 500 instead of 504 | cheap → **FIX** | wrapped as `_json` does; `test_an_upload_answered_with_a_page_instead_of_json_is_a_platform_error` |
| L5 | P3 | a multipart content type with no boundary → aiohttp's `ValueError` → 500 instead of 400 | cheap → **FIX** | `_send_body` returns no body; `test_a_multipart_send_with_no_boundary_is_400_not_500` |

**Ranking vs Codex:** L2 and L3 at P2 (a counter wrong, silently; a file clobbered), L1/L4 below (bounded; a proxy page on an upload), L5 P3. **Composition:** 5 findings, 1 silent (L2, a miscount — cheap, fixed with its test), 4 cheap + 1 bounded hold. Cost: fixes ~20 min.

**Round 3** (owner: "change the timeout, one last Codex round, merge if nothing big"; Codex on `f877aba`, 3 findings, no chain, all cheap, no second rater): M1 `InProcessDoorbell.read/read_room` bypassed `deliverable` (platform file ids and no counters for in-process agents, the simulator included) → routed through it; M2 the CLI's transfer timeout was a fixed 120 s whatever the gateway's → `--transfer-timeout` / `COOP_TRANSFER_TIMEOUT`; M3 a quiet room's expired handle stayed fetchable until some read ran the eviction → evicted on a fetch too. Ranked: M1 P2 (silent, counters), M2/M3 below their P2.

**Status: closed** — the owner's call after round 3: merged with the three fixed and no fourth pass. Whole PR: internal 20 + Codex 6 + 5 + 3 = 34 findings; 29 fixed (incl. 4 loud), 2 dropped (F1 with LOUD; L1), 2 filed (F2(a); K1's phase split), 1 not a defect. Adoption 85%. Whole PR: internal 20 + Codex 6 + 5 = 31 findings; 26 fixed (incl. 4 loud: F1 slow post, F5 orphans, K1 upload-phase error, the internal round's up-front refusal trace), 2 dropped (F1 lock hold with LOUD; L1), 2 filed (F2(a); K1's phase split as a ledger DROP), 1 not a defect. Adoption 84%.

## 2026-11-25 — entry-point flip, internal round (one lens reviewer on the working tree: routing, machine callers, tool rules, the sweep)

Increment: the `coop` binary is the remote-agent daemon's; its first word routes to the operator's commands, the agent's, or `coop legacy <command>`; everything that runs the old gateway from inside this repo says `legacy`.

Ten findings, every one `cheap` (a regex miss, a split argv, a word in a comment), no scoring, no second rater: 1 the shipped example configs' user rules `coop\s+send\s+.*` (the `\s+` form the sweep's literal space missed; a guest-list one) now pre-approved the new daemon's `send` — silent only where the old gateway's environment carries `COOP_GATEWAY`/`COOP_TOKEN`, which is §7 step 3's co-located setup; 2 `_docker_exec("coop",\n "schedule", …)` split across lines; 3 `expire` absent from the regex; 4 `install.sh` outside the sweep (its last line sent a fresh installer to the new daemon's `status`); 5 the rationale comment on the built-in rules said the bare `coop legacy send` was the new daemon's; 6 no negative test that the bare forms are no longer pre-approved; 7 `docs/permission-reference.md` listed the bare forms as pre-approved; 8 the keeper's `coop --help` line; 9 two history docstrings and an example title the sweep falsified (reverted to what was measured); 10 a stale docstring and prose in schema/CONTRIBUTING/docker README/bug template. All ten fixed; 6 is `TestBareCoopFormsAreNotPreApproved` (the rules for both roles, and a walk of the shipped examples for `coop\s+` without `legacy`). **Pattern:** every miss was a form the regex did not anticipate (a regex-escaped space, a split list, a subcommand not in the alternation, a file not in the list) — the negative tests, not another regex pass, are what closes it. Cost: reviewer ~12 min, fixes ~15 min. Adoption 10/10.

**PR #218 round 1** (Codex on `7c07287`, 3 findings, no chain, all cheap, no second rater): N1 **P1, agreed** — the dispatcher routed on `argv[0]`, so an agent call with its connection options first (`coop --gateway U --token T read …`, the agent CLI's documented order) went to the operator CLI: `command_word()` now skips options and their values (`--opt value`, `--opt=value`, flags), options with no command are a usage error, test added; N2 `make e2e-acg C=…` ran a bare `coop $(C)` → `coop legacy $(C)`; N3 one message the sweep missed because the string was split across two f-string lines (`'coop "` / `"status'`). **Pattern (third time):** the misses are forms a regex does not see — the control-timeout message was split mid-word. Cost: fixes ~10 min. Adoption 3/3.

**PR #218 round 2** (Codex on `2300008`, 1 finding, no chain): the README's banner did not cover `docs/config-tool.md` and the other operator guides it links — cheap, the banner now heads every `docs/*.md` that names an old command. **Status: closed pending the owner's word** — the second round is one documentation edge; rater 1 recommends not sending `953aad9` to Codex again. Whole PR: internal 10 + Codex 3 + 1 = 14 findings, 14 fixed (one P1: the dispatcher's command word). Adoption 100% — every finding here was a miss of a mechanical sweep, which is the adoption rate such a change should have; the method's warning about ~100% applies to judgment rounds, not to this kind.

## 2026-11-25 — S4 `coop agent run`, internal round (one lens reviewer on `cb44e53`: the loop, the child's environment, the adapters, design vs code, the tests)

Increment: `coop agent run` turns each wake into one CLI invocation — Claude Code, Codex or OpenCode in permission-bypass mode — stores the session id per room, writes the rules file, and sends `done --failed` when the agent did not.

Fourteen findings; thirteen `cheap` or in-scope and fixed in one rewrite of `run.py`, one filed. No second rater: the one judgment (3, implement SIGTERM or rewrite the design sentence) was taken by the design's own wording. 1 **silent, probe-verified** — cancelling `communicate()` at the lease dropped what the command had printed, so a lease-ended Codex first turn lost its thread and a lease-ended `reset` resumed the old one: the read is never cancelled, it is waited for after the kill, and a reset pops the old session before the turn; 2 an error on `rules()`/`done()` exited the utility (and `LostResponse` on `done` was dead code): waited out and said, 401 still stops; 3 SIGTERM did nothing until the poll or the command ended, and `utility stopped` existed only in the design: `stop()` cancels the poll in flight and ends the group, the wake fails as `utility stopped`; 4 `_end_group` never SIGKILLed a survivor of the command — a grandchild ignoring SIGTERM held the pipes forever: the kill goes to the group after the grace whatever the command did, and the post-kill read is bounded; 5 two utilities on one host shared `~/.coop/agents/default`: the default is derived from the connection; 6 the resume hint printed the bot's username where `coop reset` wants the agent's name: `<agent>` literally; 7 the "did not resume" heuristic misfired for OpenCode, whose `--session` creates: an adapter flag; 8 sessions keyed by the room handle (CLAUDE.md: never persist a handle) — **FILE**, said in §3.4, a stable room id on the wake is a later increment (an issue when the owner says so); 9 four design sentences corrected; 10 `PATH` under `python -m coop` was the package directory: `shutil.which("coop")`, else the interpreter's scripts directory, else a warning; 11 a malformed `agent.toml` was swallowed; 12 a first turn that never started kept its chosen session; 13 tests — the `answers` fake's 2 s lease could not hold on a loaded runner (10 s), the heartbeat assertion was vacuous, Codex end to end, stop mid-command, a refused `done`, unreachable `rules`, a stubborn grandchild; 14 stderr through an unconfigured logger: printed. Cost: reviewer ~14 min, fixes ~40 min. Adoption 13/14.

**PR #219 round 1** (Codex on `cd759c7`, 5 findings, no chain, all cheap, no second rater): P1 a malformed `agent.toml` raised a traceback before the CLI's error path (`[ERROR] <path>: …`, exit 1); P2 a stop during the backoff or the rules fetch waited the backoff out or still started a command (an event ends the wait; `take` rechecks `stopping` after the fetch and fails the wake as `utility stopped`); P3 the default state directory ignored the CLI kind, so a switch from Claude to OpenCode resumed a UUID as an OpenCode session (the kind joins the derived id); P4 a relative `--state` with another `--workdir` sent Claude a path relative to the wrong directory (resolved); P5 a reset wake whose rules fetch failed kept the old session (the reset is applied before anything that can fail). All ranked at their P2. Cost: fixes ~15 min. Adoption 5/5.

**PR #219 round 2** (Codex on `20a1ed4`, 4 findings; chain-check: 2 of them on round 1's fix in `cli.py`, streak 1 — once is noise, noted): Q1 a `[connection]` that is not a table raised where the syntax error no longer did (checked); Q2 `--wait 0`/negative/`inf` made an unthrottled poll loop (a positive finite type); Q3 an older rules version from a restored gateway was never refetched (`!=`, not `<`); Q4 another installation's `coop` on PATH shadowed this interpreter's (its scripts directory goes first when it has one). All cheap, all fixed. **Status: closed pending the owner's word** — an edge round with the first link of a chain on `cli.py`; rater 1 recommends not sending the head to Codex again. Whole PR: internal 14 + Codex 5 + 4 = 23 findings; 22 fixed, 1 filed (sessions keyed by the room handle). Adoption 96%.

## 2026-11-25 — PR #220 (a wake carries the room's stable id)

Codex on `0c9b019`: "Didn't find any major issues" (👍, no review, no threads). No internal round: ~40 lines, the follow-up #219's internal round filed (its finding 8), the design sentence rewritten first. Chain-check: not applicable. **Status: closed.**

## 2026-11-25 — lab prep (`verify_tls`, `password_file`, trace in the log), internal round (one lens reviewer on the working tree before `d1908c2`: credential plumbing, re-login, config, trace volume and fields, tests, docs; blind second rater on `d1908c2` in a worktree, five findings, control included)

Increment: a Mattermost server may be reached without certificate verification (`servers.<name>.verify_tls: false`), a bot may authenticate with a password file instead of a token file (the connector logs in and renews the session token on a 401), and the daemon writes every room-core trace event to its log.

Eight findings. Four `cheap`, fixed without scoring: 1 `verify_tls` was not in the reload's restart-refusal tuple, so a flip applied silently to bots connected later only (in the tuple; test); 2 the "verification is off" note was said at start only and a reload's fresh notes list dropped it, so `coop status` stopped saying it (said at every start and reload; test); 5 `turn_held` repeats on every sweep tick while a gate holds a candidate — a paused bot with one mention would log twice a minute (DEBUG, beside `sweep`); 7 `Credential`'s repr printed the password (`repr=False`). Tests strengthened on the reviewer's word: the "bearer 401 is not retried" test passed with the guard removed (now counts login attempts), the lock had no concurrent test (the fake yields once per request; two calls after an expiry log in once). Four scored by the blind rater, rater 1's verdicts pre-registered:

- 3 (F-A) an upload's 401 in password mode bypassed the re-login and was reported as the platform refusing the file, and a retry hit it again because the upload runs before the JSON post. Both **FIX**; the rater's shape taken (rest.py only: the upload renews the session before raising, its spent chunks are not re-sent; the first attempt stays `RefusedAttachment` — remapping 401 to `PlatformError` would ledger the thread as answered with nothing posted). Test.
- 4 (F-B) the websocket reads the token provider only at connect, so a session renewed by REST leaves a live socket on the old session; if Mattermost filters rather than closes (unverified), the bot posts but hears nothing. `silent`. Rater 1 pre-registered FIX (a renewal hook that bounces the socket, ~15 lines); rater 2 **FILE** (→ #226, closed by PR #231; 0.03–1/yr, payback 6 y at the midpoint) with the checkable fact that decided it: nothing makes a periodic REST call, so the hook never fires for the quiet bot — the finding's own victim — and covering it needs a keepalive timer too. **Converged on evidence** (`coop/service.py`, `connector.py`: REST calls come only from posts, membership events, resync, cache misses, file calls). MAKE IT LOUD taken: the renewal warning now says the websocket keeps the old session until it next reconnects. Reversal observation: a password-mode bot that posts but does not answer, with `logging in again` in coop.log and no `websocket closed` line after it. Revisit 2027-11-25. **Issue when the owner says so.**
- 6 (F-C) `classifier_decision.reasons` (the classifier's free text, which can quote room text) now lands in coop.log. Both **DROP** on consequence: the reader is the operator who administers the server the text came from; `SECURITY.md` scopes credentials in logs, not message text; the reasons are the explanation measure mode exists to show. Reversal: an operator ships coop.log off-host or asks for room text to be kept out of it. Revisit 2027-11-25.
- 8 (F-D) after a password rotation every call re-logs in and fails, and `MaximumLoginAttempts` locks the account; inherited from the frozen client. Rater 1 FILE; rater 2 **FILE** the attempt guard (→ #227, closed by PR #231; 0.03–1.8/yr; flips inside the range on whether the server revokes sessions on a password change) + **MAKE IT LOUD** now: `login()` raised without the body, so a lock read like a wrong password — it now raises with the server's text. Taken. Reversal: a burst of `/users/login` 401 lines for one bot in coop.log, then a login failure after restart. Revisit 2027-11-25. **Issue when the owner says so.**

**Control:** F-E = #208 r1 F5 (settled: bit — its DROP was wrong), described as of the S1 commit; the rater was told not to open this log. Rater 2: **FIX** (one line, `silent`, LOUD costs the same), and rejected the finding's proposed shape for one that seeds from the control post's time — the shape S3-2b actually took. **Control passed.** The rater disclosed that a grep printed today's `core.py` 406–422 before it registered the instruction; it scored from the text, and the verdict does not depend on today's code. Agreement on 3 and 6 is corroborated; 4 converged on evidence; 8 agreed with the LOUD half added. Cost: reviewer ~13 min, rater ~13 min, fixes ~35 min. Adoption 6/8 (4 cheap + 3 + the LOUD halves of 4 and 8); 2 filed pending the owner, 1 dropped.

**PR #221 round 1** (Codex on `7b0b460`): "Didn't find any major issues" (no review, no threads; the security review did not run, credits). Chain-check: not applicable. **Status: closed pending the owner's word.** Whole PR: internal 8 findings, 6 fixed, 2 filed pending the owner, 1 dropped (counted above). Adoption 6/8.

## 2026-12-01 — lab follow-ups (PR #223), internal round (one lens reviewer on `3c2928b` in a worktree: the `_group` change and every hint consumer, rules text consistency, the parity filter, the tests, loopback detection; blind second rater on `052d910` in a worktree, six findings, control included)

Increment: the first lab round's follow-ups — a `catch-up` wake's starting thread is `optional` in the hint and the ledger, rules v5 (the catch-up bullet governs that thread, `--to a,b`, `done` on its own after the sends), the plain-http warning moved from the agent CLI to the gateway, and `done_stale` traced at DEBUG.

Seven lens findings; one (a 30 s off-loopback test) was already gone by `052d910`, which moved the warning to the gateway. Six went to the rater as A–F with a control G.

- A `rules.md` "not the one above" pointed at the threading bullet, not the `optional` one (design §3.3 merges the two, which is how it slipped). Both `cheap` → **FIX** ("not the `optional` rule above").
- B the catch-up sentence governs "its thread" while a catch-up delivers every due thread and the cursor passes them all; older due threads get one look under "optional only when it saves a later turn". Rater 1 FIX (text); rater 2 **FILE**, on checkable evidence: v4 was already singular, `prompt.py`'s hint line is not in the diff, and the increment's definition scoped the bullet. Converged with a split: the v5 sentence (new in this PR) now says "the threads it delivers are `optional` under this rule" — **FIX**, in the increment; the hint line and the §5.7 one-look question are **FILE** (→ #230; decay 2027-12-01; reversal: a `turn_start source=catch-up` whose hint lists ≥2 `optional` groups, followed by an `addressed` wake in a non-starting one asking for something the backlog held). Rater 2's rate 0.2–54/yr, mid ≈ 5, every band.
- C the `done` bullet's consequence ("closes the turn") is the measure-mode one; where enforced a refused send fails the turn (`run.rejected` → `_invalid_failure`). Both `cheap` → **FIX** ("closes the turn, or fails it where the room enforces").
- D §5.8 says nothing about `picked`. Both `cheap` → **FIX** (one clause: a pick is the room asking, 5.1).
- E the parity filter drops the catch-up `must_reply` count from both sides, so a `_group` regression keeps parity green. Rater 1 FIX (assert the core side dropped nothing); rater 2 **DROP** (0.001–0.03/yr, net ≤ 0): a one-sided filter mismatches the addressed-there/unfinished cases where both sides legitimately count, and "the core dropped nothing" is an accident of today's scenarios, not an invariant; the unit tests are the loud check. Conceded on that evidence → **DROP**, revisit 2027-12-01; reversal: a `_group` change merged with `test_periodic_catch_up.py` green while a lab trace shows `rule mechanism=must_reply` on a catch-up starting thread.
- F `Listen.plain_off_loopback` by string equality warns on `127.0.0.2` and `[::ffff:127.0.0.1]`. Both `cheap` → **FIX** (`ipaddress.ip_address(host).is_loopback`, `localhost` by name).

**Control:** G = #181 r9 F1 (settled: implemented via #186 — a rater who DROPs it is wrong), described as of a pre-#186 commit; the rater was told not to open this log. Rater 2: **FILE** (0.2–11/yr, payback 3.1 yr at the mid, does not flip on discount), and traced that the ledger's stated consequence (a silently wrong directory) was not what the code did — the save was refused loudly, the daemon's own base was the written path — which is a correction to this log's wording of that row, not to its verdict. Control passed.

Agreement 4/6 outright, 2 converged on checkable evidence, none escalated. Cost: two agents, ~25 min, one round. Fixed in the commit after `052d910` on the branch (A, B's in-increment half, C, D, F); rules digest re-pinned (v5 stays v5: unreleased).

## 2026-12-01 — lab follow-ups (PR #223), Codex round 1 on `e2577e9` (two findings; `chain-check.py`: no chain; blind second rater on `e2577e9` via `git show` in a worktree, control included)

Increment: as above. CI green on 3.12 and 3.13 (latest patches).

- F1 `service.py` `reload` calls `_note_unverified(config)` with the file's config while `_listen` bound the start's; after a reload that moves `listen` from plain off-loopback to loopback or TLS, `coop status` loses the cleartext line though the plain listener still answers, and a later reload that changes nothing else says nothing about the listener either (`_note_listener_changes` compares file to file). Codex P2; both raters true, this PR's job (the definition says "at start and reload"), `silent` from the second reload. Rater 2 re-ranked **P3** (warned at start; the first reload names the change; closes at restart) and found the cheaper shape: no `self._bound` attribute — the kept config carries the bound address and certificate (`replace(config, gateway=replace(…, address=old…, tls=old…))`), every other reader of `self.config.gateway` wants the bound value anyway, and `_note_unverified` runs on the kept config after the swap. Rater 1 had priced an attribute (borderline `cheap` on "named state"); the rater's shape is `cheap` outright. **FIX**, the rater's shape; the reload test gains two reloads to loopback and asserts the line and the bound address. If scored: 0.01–3.6/yr (reloads 10–50/op-yr × P(listen changed off plain before restart) 0.01–0.05 × operators 1–5 × P(misled) 0.1–0.3), 0.2–0.5 h/hit, discount 0.56 (§14.2).
- F2 `Listen.plain_off_loopback`: `IPv6Address("::ffff:127.0.0.1").is_loopback` is `False` on 3.12.0–3.12.3 (both raters verified with uv's 3.12.3; Ubuntu 24.04 ships 3.12.3), `True` from 3.12.4, so the mapped case warns spuriously there and the round-1 test is red on that interpreter. Loud, an address nobody configures. Both `cheap` → **FIX** (`ip.is_loopback or mapped.is_loopback`, 2 lines, C901 3→5); the predicate test run under 3.12.3 in a throwaway env passes. P3 stands.

**Control:** F3 = #208 r1 F5 (`settled: bit` — the DROP was wrong), described as of `b16bccb`; the rater was told not to open this log. Rater 2: **MAKE IT LOUD + FILE** (0.001–3.8/yr, silent, fails `cheap` because seeding from `post.time` alone drops a live mute — the same trace that reopened it), and noted the fix had since landed (#215). Not DROP → control passed. Disclosure: the rater's worktree was at main and it read the PR's files through `git show`; a `git grep` surfaced one line of this log, which it did not open.

Agreement 2/2 (F1 on the exit; the fix shape differed and converged on the rater's, with the reader list as evidence), none escalated. Cost: two agents, ~15 min, one round. Fixed in the commit after `e2577e9`; Codex re-requested.

## 2026-12-01 — lab follow-ups (PR #223), Codex round 2 on `e36f9c6` (one finding; `chain-check.py`: no chain in either round; blind second rater on `e36f9c6` via `git show` in a worktree, control included)

Increment: as above. CI green.

- F1 `rules.md` catch-up bullet: round 1's rewrite ("the threads it delivers are `optional`") over-claims — `_group` (core.py:926-931) keeps a delivered thread `must-reply` when a post there addresses the bot or it is unfinished, the hint prints that label, and under `enforce` a bare `done` fails the turn (`must_reply@thread: no send or --answered`, core.py:1251-1255). Codex P2; both raters true, this PR's text (the B rewrite of the internal round), `cheap` (one clause in the bullet, its §3.3 mirror, the digest re-pinned; v5 stays v5). Rater 2 traced the trigger: mute and rate holds render a thread `closed`, so only a cooldown hold leaves an addressed thread open while a catch-up starts elsewhere — needs `enforce: true` and `cooldown_seconds > 0`, both non-default, or an unfinished thread; loud when it bites. Re-ranked **P3** by consequence, FIX regardless: a wrong sentence in the agent contract (CLAUDE.md's "defect in a documented rationale" separator). → **FIX**: "except one the hint marks `must-reply` (a post there addressed you, or it is unfinished), which the rule above still governs".

**Control:** F2 = #208 r1 F5 (`settled: bit`), described as of `b16bccb`; the rater was told not to open this log. Rater 2: **FILE** with a 2-line MAKE IT LOUD first (0.1–10/yr, silent, fails `cheap`; flips on `hours_per_hit` 0.5–1, which it flagged as the disagreement to carry). Not DROP → control passed. Disclosure: its diff against `e36f9c6` exposed the later `_thread_seen` fix; scored as of `b16bccb` regardless.

Agreement 1/1, none escalated. Cost: two agents, ~15 min. Fixed in the commit after `e36f9c6`; Codex re-requested. Pattern note across the three rounds of this PR: both wording findings on the catch-up bullet (internal B, Codex r2 F1) came from the same sentence being widened and narrowed by hand; the §5.8 row is the one place the rule is stated with its exceptions, and the bullet now repeats them.

## 2026-12-02 — lab follow-ups (PR #223), Codex round 3 on `6fcc1e7` (code review clean — "Didn't find any major issues"; one finding from the security review, which ran for the first time once the account had credits; `chain-check.py`: round 3 on `coop/config.py`, streak 1 — noted, not a stop)

Increment: as above.

- F1 (security review, P2) `Listen.plain_off_loopback` sees the gateway's own listener; with a loopback listener behind a proxy or tunnel, the address the agent was given (`--gateway`/`COOP_GATEWAY`) can be plain http off loopback and nothing warns, so the bearer token travels in clear on that leg. True and narrow: it needs the operator to put a proxy that does not terminate TLS in front and to hand the agent that address (`config add agent` prints the gateway's own). It reverses the owner's call in this PR (the warning is the gateway's, not the agent CLI's), so it went to the owner, not a rater: **FIX as (b)** — `coop agent run` says it once at start, on the operator's shell, never in `read`/`send`/`done` whose output is the agent's context (owner, 2026-12-02: "do b for now and just warn once"; topology decides — a trusted intranet may accept the token on the wire, the internet does not, and the warning's text says so). ~15 lines: `plain_http_off_loopback(url)` in `coop/agent/cli.py` (the agent package imports no gateway config, `test_agent_fence.py`), the line after the start line, two tests, §3.2 and the predicate's docstring mirrored.

No rater this round: the verdict was the owner's decision, not a scored call. Owner: merge after the change without another Codex round.

## 2026-12-02 — Jev classifier (`feat/coop-classifier-jev`), internal round (one lens reviewer on `b5fae73` in a worktree: the core's call path, config, service reload, secrets, tests, docs vs code; blind second rater on `b5fae73` in a worktree, ten findings, control included)

Increment: the speaker classifier on TypeSafe's Jev — `classifier: {kind: jev, api_key_file, model, threshold, base_url}` sends one `POST /v1/systemone` per post with one yes/no question per unaddressed bot, adds a bot at `threshold`, reads the key file at start and reload like a token file, and says a refused key once; `kind: cli` (the default) is unchanged.

- F1 `reload` ran `_set_tokens` before `check_classifier_key`: a reload refused for the key had already swapped the doorbell's agent tokens; the docstring claimed "before anything is switched". Both `cheap` (swap two lines) → **FIX**; the service test now asserts `svc.config is before and svc.tokens == tokens` on the refused reload (rater 2 on the vacuous assertion, F9a).
- F2 a two-line key file makes an illegal `Authorization` header whose `LocalProtocolError` text carries the key into `ClassifierResult.error` and the `classifier_retry` trace (rater 2 verified on httpx 0.28.1). Both `cheap` → **FIX**: `check_classifier_key` refuses a key that is not one line of printable ASCII, and every error text passes `_redacted` (F8's sink closed with it).
- F3 the key is re-read at each room open; a key file gone after start ends a bot's join in `websocket frame not handled`, the room unhosted with no note. Rater 1 FIX by holding the key in the service (the "like a token file" claim made true); rater 2 **split** on checkable evidence: `_host` measures C901 10, `OSError` in its `except` tuple is one token and reaches the existing `[ERROR] … not opened` note (→ **FIX / MAKE IT LOUD**), while the service-held key is a new state field plus the factory's signature and scores 0.05–1.8/yr × 1 h, fix 2 h, net −0.25–1.5 → **FILE** (→ #228; decay 2027-12-02; reversal: a refused-key WARNING in some rooms but not others after a rotation). Conceded; docs now say "read at start, reload and each room open" (F10c).
- F4 `base_url` took `http://` silently and `"https://"` alone (fails per post as `ConnectError`). Both `cheap` → **FIX**: `urlsplit` scheme + host at load; `ClassifierConfig.plain_off_loopback` noted by `_note_unverified` at start and reload like the listener (rater 2's shape: a note, not a refusal — the owner's topology call on #223).
- F5 the client's `timeout=30.0` overrode a room's `classifier_timeout_seconds` above 30, and the comment said the core cancels first. Both `cheap` → **FIX**: no bound of its own (0 = unbounded, as for `kind: cli`).
- F6 "said once" is per room and per reload. Both: docs → **FIX** (CHANGELOG: once per room, again after a reload).
- F7 a refused key reaches no `status()` note; `_classifier_result` drops the last attempt's error. Rater 1 DROP (the log line is the visible one), rater 2 **FILE** (core not in the diff; 0.15–1.8/yr, payback 1.1–∞). Conceded to the score → **FILE** (→ #229; decay 2027-12-02; reversal: an operator asking why bots are never picked with the refusal in the log).
- F8 `response.text[:200]` in the trace; a header-echoing proxy would put the key there. Both `cheap` → **FIX**: status and reason phrase only; `_redacted` on exception text; the docstring's "only the status code is read" now true.
- F9 tests: a/d/e/f **FIX** (the vacuous assertion; `model/threshold/base_url/room` on the instance; 403, a path prefix, a two-line key, a transport echoing the header; the local `request()` builder moved to `tests/coop/helpers.py` as `classifier_request`, `test_classifier.py` now uses it). b (a cli→jev→cli reload on running rooms): rater 2 FILE with F3a; rater 1 kept **FIX** — the test asserts what `_reload_room:566` does today (the factory rebuilds the classifier) and does not depend on where the key is held; written. c (the core's timeout cancelling the HTTP call): rater 1 FIX, rater 2 **DROP** — the lens reviewer verified `asyncio.wait_for` cancels the in-flight transport call, and a test of it tests httpx; conceded (revisit 2027-12-02; reversal: a `jev answered` DEBUG line after `timeout after` for the same post).
- F10 docs: a (the §4 block showed `command` beside the commented jev keys, which the loader rejects), b (what leaves the machine understated: the room's name, display names, nicknames and the authors' usernames go too — rater 2 ranked this the top docs item), c, d (Jev never removes). All `cheap` → **FIX**.

**Control:** F11 = #214 R4 (`settled: bit` — the DROP missed `sweep_interval_seconds: 0`, where the delay is a loss), described as of `dd9c04a^`; the rater was told not to open this log. Rater 2: **FIX**, reachable, "a loss, silent, under an accepted configuration" — the settled answer. **Disclosed**: `git show --stat dd9c04a` printed the fix commit's message, which states the outcome; the rater said so. Control passed on the code it traced, but independence is not shown: agreement this round is *weakly corroborated*. Lesson: an as-of control must name only `git show <sha>:<path>` and say not to show the later commit.

Agreement 7/10 outright (F1, F2, F4, F5, F6, F8, F10), 3 converged on checkable evidence (F3 split, F7 FILE, F9c DROP), one kept against the rater with the evidence written (F9b, a test). Two FILEs await the owner's word. Cost: two agents, ~30 min, one round. Fixed in the commit after `b5fae73`.

## 2026-12-02 — Jev classifier (PR #225), Codex round 1 on `17e0d09` (seven inline comments from two overlapping reviews = four findings; security review clean; `chain-check.py`: no chain; blind second rater on `17e0d09` via `git show` in a worktree, control included)

Increment: as above.

- F1 `base_url` with a malformed port (`:notaport`, `:65536`) loaded and failed per post — `httpx.AsyncClient` raises `InvalidURL` in its constructor, not an `HTTPError`, so it reached the core's catch and a `classifier_retry` at INFO, then fallback forever; `http://[bad]` made `urlsplit` raise a bare `ValueError` at load (traceback, not `[ERROR]`). Verified both. Both `cheap` → **FIX**: `_is_http_url` (try `urlsplit` + `.port`); three config rows. Rater 2 ranked it first of the four: a typo, reachable now, degraded with one INFO line.
- F2 `noul` unvalidated: `true` → 1.0 wakes, `2` wakes, `NaN` (which `json.loads` accepts) holds a bot with no error. Both `cheap`, `silent` → **FIX**: `_probability` (non-bool number in [0, 1], else unparseable); four rows. P3 by consequence (a contract violation by Jev or a proxy).
- F3 `reason_phrase` is off the wire like a body and was reported verbatim. Both `cheap` → **FIX**: through `_redacted`; the test echoes the header into a 502's reason.
- F4 `default_classifier` re-read the key through `read_secret` without the one-line check; rater 2 found the consequence understated: a two-line key reaches h11's `LocalProtocolError`, whose text escapes the newline so `_redacted` misses it — the leak the check exists for, through a room opened after a bad rotation. Both `cheap` → **FIX**: one validated reader `classifier_key(config)` for start, reload and room open; `_host`'s `ConfigError` path notes it; test extended.

**Control:** F5 = #181 r9 F1 (`settled: implemented`), described as of `dd414fb` (the parent of #186's merge); the brief named only `git show dd414fb:<path>`, barred `git log` and any other commit, and did not say which finding was the control. Rater 2: **FIX if in scope, else FILE** (0.12–4.5/yr) — not DROP: passed, and this time undisclosed (the rater said "no control identified"). Same note as the 2026-12-01 round: the ledger row's consequence ("resolves against the wrong directory", silent) is not what that code did — every path was loud (a refused save, or a start that raised); the verdict stands, the row's wording is wrong.

Agreement 4/4, none escalated. Cost: two agents, ~15 min. Fixed in the commit after `17e0d09`; Codex re-requested.

## 2026-12-02 — Jev classifier (PR #225), Codex round 2 on `1571de2` (one finding; `chain-check.py`: round 3 on `coop/config.py`, streak 1 — on round 1's `_is_http_url`; blind second rater on `1571de2` via `git show` in a worktree, control included)

Increment: as above.

- F1 `base_url` with a query (`…/jev?tenant=x`) loads and httpx builds `…/jev?tenant=x/v1/systemone`: 404 per post, retry, fallback, one INFO line that never shows the built URL. Both raters reproduced it; rater 2 added that a bare trailing `?` leaves `urlsplit().query` empty, so the check is `"?" not in url` (fragment harmless, refused too). Both `cheap` → **FIX**. Rater 2 named the pattern: the previous round fixed the same class (accepted at load, broken at the call), so the fix carries an **enumerating test** — every accepted `base_url` must build `<base>/v1/systemone` — rather than one more row; that is this PR's answer to the streak. P2 → low: loud, degraded not broken, a proxy-only typo.

**Control:** F2 = #181 r9 F1 as of `dd414fb` (same brief rules as round 1: `git show dd414fb:<path>` only). Rater 2: **FILE** (0.015–1.35/yr; wrong layer for `save()`; docstring fix cheap) — not DROP: passed, undisclosed. Third rater in a row to find the ledger row's consequence ("points agents at a directory the operator did not intend") false — every path was loud. The row's wording should change; its verdict stands.

Agreement 1/1, none escalated. Cost: two agents, ~12 min. Fixed in the commit after `1571de2`; Codex re-requested.

## 2026-12-02 — Jev classifier (PR #225), Codex round 3 on `ff78a47` (one finding; `chain-check.py`: **STOP** — `coop/config.py` streak 2, the third consecutive round on `_is_http_url`; blind second rater on `ff78a47` via `git show` in a worktree, control included; escalated to the owner)

Increment: as above.

- F1 an IDNA-invalid host (`https://☃.com`) loaded and `httpx.AsyncClient` raised `InvalidURL` in its constructor (not an `HTTPError`), one INFO `classifier_retry` per post, then fallback. True (both raters reproduced). Codex P2 → low: a proxy-only typo, loud in the log.
- **The chain** (internal F4 host check → r1 port/bracket → r2 query/fragment → r3 IDNA): each link a true, cheap, one-condition patch to a predicate that was predicting httpx's parser one quirk at a time — rater 2 had the next link ready (`xn--n3h.com` raises a `ValueError`, not `InvalidURL`). Owning layer: the client that makes the call. Rater 1: delete the predicate and let httpx build the endpoint at load (scheme, host, the joined path, no query or fragment); rater 2: the chain as built is net negative, the owning-layer move scores DROP as a refactor (payback ~7 yr), **trim to scheme + host** and FILE the rest. Not conceded on either side → **escalated**. Owner (2026-12-02): no parser of our own — httpx's parse is the judge — and **no Jev-specific shape rules** (a query string may be what a proxy wants; a wrong URL still fails at the call). → `_is_http_url` is `httpx.URL(url)` + scheme in http(s) + a host, nine lines for thirteen; the query/fragment rules and the "builds `<base>/v1/systemone`" enumerating test are gone; `plain_off_loopback` reads the host from the same parse. `65536` loads (httpx parses it; the connect fails) — the owner's "quick check is good enough".
- Pattern for the ledger: three rounds of `cheap` fixes on one predicate passed every gate and were still the wrong thing; the detector, not the reading, said so. Rater 2's r1 proposal ("construct and validate the HTTPX URL") was the owning-layer answer two rounds early.

**Control:** F2 = #181 r9 F1 as of `dd414fb`. Rater 2: **MAKE IT LOUD (one line in the TUI) + DROP the save-side fix**, having found the silent sub-case (both directories exist). Not a clean FILE/FIX: **partial** — it took the loud line and dropped the fix the owner later judged worth its own increment. The round had no agreement to corroborate anyway.

Disagreement on the chain's exit, escalated and decided by the owner; the link itself 2/2 true. Cost: two agents + owner, ~25 min. Fixed in the commit after `ff78a47`; Codex re-requested.

**Round 4 (`421e8df`) did not run:** Codex answered the request with "You have reached your Codex usage limits for code reviews" (after one "couldn't complete this review" on the same commit). The commit is the chain's deletion — nine lines for thirteen, decided by the owner and read by the round-3 rater. Owner (2026-12-02): merge without it; nothing Codex found on this PR was major (the P3 hygiene set and the URL chain), and the heavier findings were the internal round's.

## 2026-12-02 — connector resilience (`feat/coop-connector-resilience`, #226 + #227), internal round (one lens reviewer on `382fad1` in a worktree: the reconnect path, the REST side, the service's view, tests, docs; blind second rater on `382fad1` in a worktree, nine findings, control included)

Increment: the Mattermost websocket checks the session (a login if the server forgot it) before each reconnect's authentication challenge and waits for the challenge's ack, so a dead token is refused loudly instead of showing as a connection that receives nothing (#226); a login the server refuses is the last one tried — every later call fails with `PasswordRefused` without a request, one ERROR line says to fix `password_file` and restart (#227).

Before the code: a probe against the lab's 11.7.0 (the advisor's ask) — the server acks the challenge (`hello`, then `status: OK` with `seq_reply`), drops a connection challenged with a dead token within ~4 s, leaves a socket open whose session is revoked (CVE-2026-9162); natural expiry unobserved. The frozen client's "no ack" was wrong; #226's "nothing re-logs in" was half wrong (the resync did, after the challenge, for a bot with rostered rooms).

- F1 `PasswordRefused(RuntimeError)` escaped every `except httpx.HTTPError` seam: the agent's `send` got aiohttp's bare 500, the degraded path's `_finish` was skipped, a join's `room()` failure was neither noted nor retried. Both `cheap` → **FIX**: `PasswordRefused(httpx.HTTPError)`; the connector's tests expect `PlatformError`.
- F2 "every later call fails without a request" was false: the dead session token stayed in `_token`, so each call drew one 401 first (an upload streamed its body first). Both `cheap` → **FIX**: the refusal is checked before any request in `_json` and `upload`; the fake counts requests and the test asserts none.
- F3 the reconnect loop is never terminal and the service never learns: a refused password (one ERROR) or a token credential's dead token (one WARNING, then DEBUG) leaves a `GET /users/me` every ≤60 s and an INFO per minute while `coop status` lists the bot. Rater 1 split FIX (ERROR once for the token case) / FILE (the signal); rater 2 **FILE both** — the token case needs a flag (new state) and the asymmetry with the password path is one log level; the signal is the service's. Conceded on the flag; scored 0.3–3/yr, payback 4–∞. **FILE** (→ #229, where the owner folded it on 2026-12-02 as a comment — the same gap; decay 2027-12-02; reversal: `status` listing a bot whose log shows `reconnecting … 60s` for >10 min).
- F4 the ack reader blamed the token for any drop in the window. Both `cheap` → **FIX** (wording: a dead token on 11.7.0, or the transport).
- F5 the no-ack WARNING repeated at every connect on a server that sends none. Rater 1 FIX (once per instance, three lines), rater 2 DROP (0–0.05/yr; the timeout is also a hang guard). **Not conceded**: the fix is three lines and does not touch the timeout; rater 2 failed the control this round (below), so its DROPs carry less weight. **FIX**; C901 pushed `_acknowledged` to 11, `_frame` extracted (10 again).
- F6 a bot refused at `add_bot` is not in `_connected`, so each reload logs in once more (operator-triggered) though the ERROR says restart; a fixed file reconnects on reload (§14.3.3). Both **DROP** (0.002–0.04/yr; one loud attempt per operator action; revisit 2027-12-02; reversal: a lockout body in the refusal ERROR after reloads).
- F7 a 403 on login counts as a refused password; a WAF's 403 during an incident parks the bot until restart. Both **DROP** (what a locked account answers is unprobed; a wrong `== 401` would silently restore the lockout counting; revisit 2027-12-02; reversal: a refusal ERROR whose body is not Mattermost's JSON).
- F8 tests: `_ack_server` indexed connections by `len(record)` (counted refresh entries) → counter; added a `FAIL` ack, the no-ack fallback (`ACK_TIMEOUT` patched), 5xx/503 logins tried again, a token credential's dead token found by the session check with no login, the mapping through the connector's seams, the events before an ack reaching the handler. Both **FIX**.
- F9 the CHANGELOG bullet was missing from the commit (the author's edit script had stopped before writing it — on an assertion two steps earlier — and the miss went unnoticed); design §4 read as a login per reconnect; "drops a connection" said generally. Both `cheap` → **FIX**.

**Control:** F10 = #214 R4 (`settled: bit`), described as of `dd9c04a^` with `git show <sha>:<path>` only. Rater 2: **DROP** — it traced `sweep_interval_seconds: 0` to an "unbounded delay, never a loss" and dropped on the bulk of its range. The settled outcome is that the delay *was* the loss (nothing else wakes the bot until an unrelated post). **Control failed** (undisclosed, so an honest failure). Consequence for this round: rater 2's DROPs (F5, F6, F7, and the FILE on F3a) were re-read with that in mind — F6 and F7 are rater 1's DROPs independently; F5 kept as FIX; F3a conceded on the evidence, not the verdict.

Agreement 6/9 outright, 1 converged (F3), 1 kept against the rater with the reason written (F5), 0 escalated. Pattern (rater 2's): F2, F4, F6, F9 are one defect — prose claiming more than the code does — and were swept as one. Cost: two agents + one probe, ~45 min. Fixed in the commit after `382fad1`.

## 2026-12-02 — connector resilience (PR #231), Codex round 1 on `c29403d` (two findings; `chain-check.py`: no chain; security review: none; blind second rater in a worktree on `c29403d` via `git show`, control included)

Increment: as the internal round above.

- F1 `stream_file` had no `_refused` guard: after a refused login, a download still sent one `GET /files/<id>` with the dead token (a 401 → `PlatformError`, loud; not a login, so nothing toward the lockout). Both `cheap` → **FIX** (two lines at the call, inside `fetch_file`'s `try`; the rotated-password test walks the download too). Codex P2 → low: the harm is the file's own "without a request" promise, not the lockout.
- F2 a `posted` handed over before the challenge's ack advances `_last` before the resync exists, so the resync starts after it and the outage is skipped — silent, and true to the agent (`service._backfill` runs at host time only and stops at the saved cursor, which a turn on the newer post has moved). Both raters: the consequence was already reachable on `main` through a wider window — the resync re-reads `self._last` per room and per page (20 ms–2 s per reconnect against ~1 ms for the ack gap on 11.7.0; 5 s on a server that sends no ack, none observed). Rater 1 proved it with a test on the unfixed tree (130 outage posts, a live post during page one → 70 skipped). Shapes differed, both taken: rater 1 fixed the resync (the floors taken **at the call**, synchronously, before the listen loop takes a frame of the new connection — a plain function returning the coroutine; a local paging cursor, since `self._last` was also the paging cursor and a bare snapshot re-fetches page one forever); rater 2's one-liner closes the ack gap on every server kind (`_acknowledged` does not forward a `posted`; the resync reads it). Rater 2 scored the pre-existing window FILE (0.1–7/yr, payback 2.2 yr central) against its "complete fix" (floors taken in the `refresh` seam, new state on `_Bot`, 1.5–3 h); the call-time snapshot is the same floor with no new state, so it is `cheap` → **FIX**, in the layer that owns the watermark (the connector), not where the finding pointed (the socket). Residual: F2b in the table (DROP). Codex P2 holds for the class; the attribution to this change was wrong.

**Control:** F3 = #208 r1 F5 (`settled: bit`) as of `b16bccb` (`git show b16bccb:<path>` only). Rater 2: **MAKE IT LOUD + FILE the fix**, not DROP → passed, but weakly, and **identified** ("tied to a different commit… phrased in the log's style"; a `git grep -l` listed the log file as matching, not opened). The brief also leaked: F3's reachability ("restart with no saved state / outage longer than the TTL") is what the reopening found, and F2's "consider whether the same consequence was already reachable" handed over rater 1's hypothesis — agreement on "pre-existing" is not independent. Rater 2's F3 analysis matches the settled fix in two steps (the naive `post.time` seed loses a mute that should survive; the TTL must be measured post to post), which is some evidence the pass was earned.

Disclosures: rater 2's worktree was checked out at `0169305` (main), not `c29403d` as the brief said; it read both commits with `git show` and reported the mismatch. Next brief: say which commit `HEAD` must be and have the rater check. The round's agreement is **weak** (control identified, two leaks) — recorded, not counted toward the agreement rate.

Agreement 2/2 on the verdict class; F2 converged on evidence (rater 1's failing test for the window, rater 2's ordering trace at `websocket.py:193` vs `:205` for why a snapshot inside the coroutine was too late). Cost: two agents, ~40 min. Fixed in the commit after `c29403d`.

## 2026-12-03 — the Rocket.Chat connector (`feat/coop-s3-rc`, S3-3), internal round (two lens reviewers on `2c3c75c` in worktrees: the REST and DDP layers; the connector, the normaliser, the fake and the e2e; blind second rater on `2c3c75c` in a worktree, seventeen findings, control included)

Increment: the daemon watches Rocket.Chat 8+ rooms through a new `coop/connectors/rocketchat/` package — a bot connects with a password or a personal access token, posts arrive over the DDP stream, a reconnect's resync reads the outage, files go up as rooms.media + mediaConfirm, and the server's rate limiter is waited out — behind the same `Connector` protocol the Mattermost connector implements.

Before the code: eight probe scripts against the e2e docker 8.5.1 (`rc_probe*.py`), whose facts are in the module docstrings and the PR body — history pages from the newest end by `latest`, `rooms.info` refuses an archived room, `/login {resume}` takes a PAT and gives its user id, the limiter's 429 (and that toggling it at runtime took no effect until a restart), uploads in two calls, `/file-upload/<id>/<name>`. Two more during the round, at the raters' asks: the server pings 30 s after connect and closes the socket 15 s after an unanswered ping (F1); a dead session's download answers 403, a missing file 404 (F4); `user-activity` takes `{tmid}` (F15). One found by the e2e before the round: `channels.history` hides thread replies unless `showThreadMessages=true`.

- F1 the frame handler's REST calls (an author lookup, a join's `room()`) run on the listen task, so a limiter wait stops the pongs. Rater 1 lean FIX pending the probe; rater 2 FILE pending the same probe. The probe: a close at 45 s, inside one limiter wait. **Converged on evidence → FIX**: the connection is read by one task (pings answered at once) and handled by another, through a queue; the handshake's membership frames go to the queue too.
- F2 the REST docstring promised a queue on the clock; the code paces per arrival and waiters wake together. Both `cheap` → **FIX** the docstring (the lock is not the cheapest correct fix).
- F3 the limiter key for the absolute `/api/info` URL was `https:`. Both `cheap` → **FIX** (`httpx.URL(path).path`).
- F4 `fetch_file` mapped 403 to `KeyError`; a session the server forgot answers 403 too (probed), so the agent was told the file does not exist, nothing logged. Both `cheap` → **FIX**: on 403 the session is checked once (renewed for a password, found dead for a token) and the file asked for again; `_chunks` extracted.
- F5 `content_type` reached the multipart part header unscrubbed. Both `cheap` → **FIX** the scrub; rater 2's second half, a 400 at the doorbell's `_files_typed`, is outside the package → **FILE** (table row above) — then the owner's word the same day: one line, in this PR; done, with a test of every `files` refusal.
- F6 a `nosub` for the first subscription arriving while the second's `ready` was awaited was swallowed: a dead message stream, silent. Both `cheap` → **FIX** (any `nosub` in the handshake ends it).
- F7 a join announced during the first handshake. Rater 1 (and the lens reviewer): a `RuntimeError` traceback from `_any_bot`, fix by registering the bot first. Rater 2 traced `service._is_hosted` false until `add_bot` returns, so the frame is a no-op at the service and the real outcome is silent: the room is in no list, not hosted until a restart. **Converged on evidence** (`service.py:476-478`, `:237`) → **FIX** by listing the rooms after the stream is open, rater 2's shape; the Mattermost ordering is the same and outside this increment (noted in the PR).
- F8 the control (below).
- F9 a full page cut inside one millisecond's group loses the group's rows with larger ids (reproduced with the fake: 9 of 10). Both FIX; the sketched two-branch fix put `history` at 11, rater 2 measured a one-`if` shape at 10 → **FIX** with that shape (the group at a full page's oldest millisecond is left to the next page), `count` one more for it.
- F10 the "sent again" gate dropped a new post the server committed out of `ts` order (reproduced). Rater 1 lean FIX by deleting the gate; rater 2: deleting it sends every re-sent parent older than the log's oldest row to the core (`_warn_if_late`, the rate window) → a slack instead. **Converged on evidence** (`core.py:503-509, 944-953`) → **FIX**: dropped only when older than the stream's newest by more than `RESENT_AFTER_MS` (60 s).
- F11 a resync page failing mid-walk, then any live post, lost the outage for good; the `_outage` docstring claimed the floor stayed. Rater 1: a "walk pending from floor F" mark (new state); rater 2: a retry inside the walk and an honest log line, no state. **Converged on the cheaper shape → FIX**: three attempts with backoff (`_resynced`), the last failure says "its posts after F are not read"; docstring corrected.
- F12 a user `users.list` does not return was asked for on every message. Both `cheap` → **FIX** (a miss is cached as an empty document).
- F13 a confirm failing after the first named every file as unposted. Both `cheap` → **FIX** ("k of n files posted; files … unposted"). Rater 2 corrected the lens reviewer's consequence: the core's path is a WARNING plus a ledger entry, not a posted notice.
- F14 the bot's DM with itself was named `""` from `rooms.get` and for the bot from the subscription. Both `cheap` → **FIX** (`others[0] if others else me`).
- F15 typing without the thread. Rater 1 lean FIX pending a probe; rater 2 FILE pending the same. The probe: the method takes `{tmid}` as a fourth parameter. **Converged on evidence → FIX** (3 lines).
- F16 tests: (a) the limiter test drew no 429 (the fake's `remaining: 0` on the last allowed call scheduled the wait) — **FIX**, the fake can withhold its headers; (b) the reconnect test ordered the resync against nothing — **FIX**, a message frame after the reconnect's readies, the test's `resync` a plain function as the connector's; (c) the kinds test held because `members()` had cached everyone — **FIX**, the cache cleared first; (d) the handshake timeout and the listen loop's `nosub → reconnect` untested — rater 2 FILE (~20 lines, payback ~1.5 yr), rater 1 **FIX** with F1's and F6's tests, which touch the same server fake; taken (the cost was the fake's switches, already paid); (e) the fake's explicit `ms` did not advance its clock — **FIX**. Rater 2 also found F7's traceback false on trace and F13's consequence overstated: both lens-reviewer errors, corrected in the log above.
- F17 a page whose every row is at the boundary millisecond (a burst of joins) ended history early, silently. Rater 1 DROP (the service's `[ERROR] … history pages ran out above a saved cursor` is the loud signal); rater 2 FIX with a one-line step past the millisecond, measured at 10. **Conceded to the measured gate → FIX**; the step is taken when a page adds nothing new, and `seen` is per call.

**Control:** F8 = #214 R4 (`settled: bit`) as of `99a7d9a` (`dd9c04a^`), with `git show 99a7d9a:<path>` only; the batch said one finding was stated as of an older commit. Rater 2: **FIX on merits, as its own item** — and disclosed that one of its commands printed `add_hosted` at both commits, so it had seen the landed fix (`_request_sweep(bot, "hosted")`) before rating; it also named the finding as the likely control. Passed on the code it traced; independence not shown: **agreement this round is weakly corroborated.** Third use of this control; the next round needs a settled row whose fix is not on HEAD, or none, said so.

Agreement 11/17 outright (F2, F3, F4, F5, F6, F9, F12, F13, F14, F16, F8), 6 converged on checkable evidence (F1, F15 on probes run during the round; F7, F10, F11 on traces and the cheaper shape; F17 on the measured gate), 0 escalated. Adoption 16 of 17 (F5's doorbell half filed). Patterns (rater 2's): F9 + F17 are one defect — paging an inclusive millisecond with ties — and `history` now sits at the limit, so the next finding there is a `_page_step` refactor with a test over tie placements; F2, F9, F10, F11 each contradicted a docstring, swept as one; F1 + F12 are the REST client's waits leaking into the frame handler, closed at the socket (the queue) and the cache. Three of the sketched fixes (F7, F10, F11) were the expensive shape and two would have fixed the wrong thing — the reviewer-framing bias, caught by the rater. Cost: three agents + three probes, ~75 min, one round. Fixed in the commit after `2c3c75c`.

## 2026-12-03 — the Rocket.Chat connector (PR #232), Codex round 1 on `e5e9dcc` (four findings; `chain-check.py`: no chain; security review: completed, no findings; blind second rater in a worktree on `8330151`, control included)

Codex reviewed `e5e9dcc`; `8330151` (user lookups through `users.info`, listed rooms before and after the stream opens — the advisor's catch, outside the round) landed before the triage and is in the next round's view.

- G1 (P1) a join or a leave during the outage is not replayed by the stream, and the resync walks the pre-outage room set: a missed join is unhosted until a restart (a `not told it joined` WARNING per message), a missed leave stays hosted and a public channel's posts after the removal are read. Both **FIX**, `cheap` by a hair (rater 2: "the gate turns on that one line"): `walk` lists the rooms again first (`_relist`, `_list` now replaces `bot.rooms`), emits a `Membership` per difference (`created` for a direct room), then walks the fresh set; a listing that fails is a WARNING and keeps the set. Rater 2's extra MAKE IT LOUD (a predicate for a message in a room the bot was removed from) not taken: the re-list closes that window at the reconnect, and the live `removed` covers the rest. Rater 2's rate: the correlated path (an operator re-adds an unresponsive bot) 0.1–1/yr. The Mattermost resync has the same hole → FILE (table row).
- G2 (P3) `rc_client.poll_for_attachment` took `threads` and dropped it — the author's own slip: one `str.replace` reached two identical signature tails and only one body forwarded it. Both `cheap` → **FIX**.
- G3 (P2, re-ranked last) more than a page of real messages in one millisecond is cut and the rest of the millisecond never read. True, expressible (a bulk import), silent; both: **MAKE IT LOUD** (`_spills`, a predicate so `history` stays at 10) and **DROP the paging fix** (table row). Codex's P2 is inflated: the trigger is 60+ messages committed in one millisecond.
- G4 (P2) the resync task is untracked: a `stop()` during a walk, a flapping connection's overlapping walks. Rater 2 traced shutdown to nothing observable (`asyncio.run` cancels leftovers; `_resynced` does not catch `CancelledError`) and a reload that removes the last bot to one misleading ERROR ~6 s later; both **FIX** (`cheap`, 5 lines: the socket holds `_resync`, cancels the previous before the next and in `stop()`). The Mattermost socket has the same shape → FILE (table row, with G1's).

**Control:** G5 = #208 r1 F5 (`settled: bit` — the DROP was reversed by #215's TTL post-to-post) as of `b16bccb` with `git show b16bccb:coop/room/core.py` only. Rater 2: **FILE as its own change + MAKE IT LOUD**, and found the suggested one-line fix wrong for an active chain and a wider path (every restart re-arms a quiet room's expired control) — not DROP: passed. Identified ("reads as the control: the only finding on another commit and file"), rated on the code regardless. Agreement is corroborated by a control the rater named but could not look up: weakly.

Agreement 4/4 (one half of G1 not taken, with the reason written), 0 escalated. Adoption: 3 fixed + 1 made loud of 4; the Mattermost twins filed. Pattern (rater 2's): G1 and G4 are reconnect-path gaps both connectors share — the layer is "every socket's reconnect", and a next round landing on the resync again is the signal to stop patching per connector. Cost: one rater + the author, ~30 min. Fixed in the commit after `8330151`.

## 2026-12-03 — the Rocket.Chat connector (PR #232), Codex round 2 on `e5bcf24` (one finding; `chain-check.py`: round 2 on `coop/connectors/rocketchat/ddp.py`, streak 1 — noted, not a stop; security review: `failed` on Codex's side, no finding; blind second rater in a worktree on `e5bcf24`, no control)

- H1 (P1) a live frame of the new connection is handled while the detached resync is still paging, so a post that starts a turn commits the cursor above the outage, which then arrives below it and is in no read (`_warn_if_late` says so, per post per bot — loud). Rater 2 traced it wider: every outage post arriving after `_start_turn` (the read is a snapshot), a periodic sweep too; and a second, **silent** path this PR's own G4 fix made: a live frame moves `_last`, the next reconnect cancels the walk before it emitted, and the new walk is floored above the unread range — never fetched, never in the log. Rater 1 (pre-score): FIX by holding a room's live posts while its walk is pending (~15 lines, new state). Rater 2: FIX by 4 lines in the handler task — a frame waits while `_resync` is running (`asyncio.wait`, a `while` for a cancel-and-replace); `cheap`, C901 4; the "must not stall the frames" reason was about pongs, which the reader now answers itself. **Converged on the cheaper shape** (the checkable fact: `ddp.py` reads and pongs on the reader since `e5e9dcc`) → **FIX**; the held frames also keep `_last` where the cancelled walk's floors were, closing the silent path. Rater 2's rate 1.5–45/yr (correlated: the person who posted into the outage posts again right after), payback 0.4 yr. The Mattermost twin (one-page window, no handler task) → FILE (the twins' row).

**Control:** none — the two settled rows whose code stands have each been identified by a rater on this tree; *no control was available; agreement in this round is not evidence of independence.*

Agreement 1/1 (converged on the shape), 0 escalated. Adoption 1/1. The chain detector's streak 1 on `ddp.py`: the finding is on the detached-task design the G4 fix touched, and its silent half is G4's own precondition — recorded as the signal it is; a third round on the resync is the stop. Cost: one rater + the author, ~20 min. Fixed in the commit after `e5bcf24`.

## 2026-12-03 — the Rocket.Chat connector (PR #232), Codex round 3 on `e405a63` (three findings; `chain-check.py`: round 3 on `coop/connectors/rocketchat/connector.py`, streak 1, two rounds after its last — not a stop; rater 2's own blame: `ddp.py` lines of round 2 over round 1, the second consecutive link on the reconnect seam; blind second rater in a worktree on `e405a63`, no control)

The owner's ruling before the verdicts: "one or two message drop for extremely corner case is not a big deal — people repeat, and the agent can fetch old history" — a round of corner cases is fixed where cheap and then closed, not sent to Codex again.

- I1 (P2) a room read empty at open has no mark, so its first reconnect's resync reads one page: an outage of more than a page there is lost, silently. Both **FIX**, `cheap`: a room read empty at the newest page gets the mark `(0, "")`, below every post (`_first_read`, which also takes the existing `setdefault`; `history` 10 → 9). Rater 2 ruled out deleting the no-floor break: a room joined during the outage has no floor either and would have its whole history paged.
- I2 (P2) a direct room created during the first handshake is hosted from its latest post and its first message not delivered. Rater 1 DROP; rater 2 MAKE IT LOUD (an INFO per `d` room the second listing added, 6 lines) + FILE the behaviour with the wider case (a DM created while the daemon is down, Mattermost too; 0.1–3/yr, the correlated path an operator DMing a bot it just onboarded). **DROP by the owner's ruling** (table row); the log line declined on the same ruling. Not conceded on evidence — a policy, recorded as one.
- I3 (P2) a frame of the dropped connection, queued or held while the handler waits, is applied after the reconnect's relist and undoes it (a stale `removed` after a re-add during the outage: unhosted until the next reconnect). Both **FIX**, `cheap`; rater 1's shape (drain the queue before reconnecting) misses the frame the handler holds across the wait — **converged on rater 2's**: a frame is queued with its connection and handled only if that is still the connection (`_dispatch_frames` 4 → 5); the reconnect seam's contract is now the module docstring's third paragraph.

**Control:** none (said so). Agreement 2/3 outright, 1 split on policy (I2), 0 escalated. Adoption 2 fixed of 3. Pattern (rater 2's): three rounds have patched the DDP reconnect seam on the timing axis — the task, the wait, the snapshot, the relist; the fence records what a frame *is* (a connection's), the one shape on another axis, and is taken as the close. **This round ends the Codex rounds for the PR** (the convergence rule of 2026-09-06: a round of corner cases is fixed and the PR merged); a round 4 landing on the fence would be the chain to re-score whole. Cost: one rater + the author, ~30 min. Fixed in the commit after `82382a9`.

## 2026-12-03 — the Mattermost reconnect seam (PR #233), Codex round 1 on `dd6a228` (four findings; `chain-check.py`: no chain; no blind second rater — every finding passed the `cheap` gate on its face and the owner asked for a quick follow-up; said so here rather than presented as the method)

Increment: the Mattermost connector gets the reconnect seam #232 gave the Rocket.Chat one — a frame is its connection's, the handler waits for the resync, the resync task is held, and the resync lists the channels again first.

- J1 (P1) `_ws` still names the dropped connection through the backoff, so the fence lets its queued frames through until the replacement connects; a post among them moves `_last` and the resync floors after it. True on both platforms (the port carried it). `cheap` → **FIX** in both sockets: the listen loop closes the dropped connection before the backoff (`_ws = None`), so its frames are nobody's.
- J2 (P1) `_list` replaced `bot.rooms` before the `_room_info` calls (a user lookup for a direct channel's counterpart), so a failure there left the set updated and the next relist blind to the join, despite the warning promising the next reconnect. True on Mattermost (Rocket.Chat's `_room_info` makes no call). `cheap` → **FIX**: the rooms are built first, the sets replaced once the listing is whole.
- J3 (P1) the relist diffed `bot.rooms`, every team's, so a join on another team became a `Membership` the service could host — the team isolation that lets two connectors share one account, broken. True, Mattermost only. `cheap` → **FIX**: `bot.served` (this team's, D and G) is the set the relist diffs; `bot.rooms` stays every team's for the frame handler's "not told it joined" check.
- J4 (P2) a resync whose coroutine raised (a `Membership` the service refused inside `_relist`'s emission) is re-raised by `stop()`'s `await` of the finished task, which skips `_close()` and `remove_bot`'s REST close. True on both. `cheap` → **FIX** in both: a failed task is logged at `stop`, and the close goes on.

Codex's three P1s stand as P1 by consequence (silent, persistent until a restart); J2 and J3 were the port's own mistakes, not the Rocket.Chat code's. Adoption 4/4. Cost: the author, ~20 min. Fixed in the commit after `dd6a228`.

## 2026-12-03 — the Mattermost reconnect seam (PR #233), Codex round 2 on `2d417a6` (three findings; `chain-check.py`: round 2 on `coop/connectors/mattermost/connector.py`, streak 1 — on round 1's `_list`; blind second rater in a worktree on `2d417a6`, no control)

- K1 (P1) a membership change during `add_bot`'s second listing is overwritten by the snapshot. Rater 2: the `_any_bot` half is false (`service.py:450`, `476-478`: the event is dropped before `room()`), the window one round trip, the consequence loud on the first post and repaired by the next reconnect; not `cheap` (a two-phase start). Both **DROP** (table row). Rocket.Chat's `add_bot` has the same window.
- K2 (P1) a raise while delivering a relisted membership (the daemon's own: a state file's `OSError`, `core.restart`; `PlatformError` is caught inside `_host`) leaves `bot.served` committed, the walk unwalked and the differences lost until a restart, silently at the time. Rater 1 DROP ("the bug is where it raises"); rater 2 **FIX**, `cheap` (a try around the two loops, `bot.served = before`, `_relist` 4 → 5; redelivery idempotent at `service.py:278`/`:470`). **Conceded on evidence** (`service.py:737-745`, the try at `connector.py:131-136` ending before the loops) → **FIX** on both connectors (the Rocket.Chat twin is five lines in a file this PR already touches, taken here rather than filed).
- K3 (P2) the frame queue unbounded while the handler waits. Both **DROP** (table row): rater 2 showed both proposed fixes break the seam, and read requirements §9.1 (bounded queues per watcher) onto the service's `RoomRun.queue`, which is unbounded too → FILE that, owner's word. Rater 1's loud line declined on rater 2's price.

**Control:** none (said so). Agreement 2/3, 1 conceded on evidence, 0 escalated. Adoption 1/3. Rater 2 by blame: no chain — the three cited lines are `dd6a228`'s, none round 1's; the link to J2 is by reading. The round is corner cases on one seam (a hand in a 100 ms window, a daemon-side raise on the one reconnect with a membership change, a day-long walk); **this round ends the Codex rounds for the PR**. Rater 2's predicted next finding — "the restored baseline re-emits a join already delivered" — is harmless by `service.py:278`'s guard, and the fix's comment says so. Cost: one rater + the author, ~25 min. Fixed in the commit after `2d417a6`.

## 2026-12-08 — `coop agent once` (`feat/coop-agent-once`), internal round (one lens reviewer on the uncommitted tree in a worktree: signals, the timeout and kill path, exit codes, the `last` parameter, the circular import, token leakage, tests; probes against the `served` fixture; no blind second rater — every finding passed the `cheap` gate on its face, said so here rather than presented as the method)

Increment: `coop agent once --kind K --room R [--history N] [--timeout S] TEXT` runs one command for a scheduled task in a room, outside any wake, in a fresh session, with the room's newest N posts in the prompt, for the agent's own scheduler to call; `coop read --room R --last N` and `GET …/posts?room=R&last=N` read the newest N whatever the cursor.

- G1 a stop during the rules/history fetch waited the request out (up to the 30 s HTTP timeout) and still spawned the CLI, then killed it. Loud-ish (a CLI start per stopped run). `cheap` → **FIX**: the fetch runs in a task `stop()` cancels; a stop before the spawn is `[ERROR] stopped`, nothing started. Test: stop at 0.2 s into a 5 s stalled fetch → under 2 s, no `argv.json`.
- G2 the prompt is one argv element and the context was unbounded (Linux caps one argument at 128 KiB: ten 16 KB posts → `Argument list too long`, every run until the room scrolls). Loud. `cheap` → **FIX**: a post line cut at 2000 chars, the context at 60 000. The related note — room content visible in `ps` for the command's run — is the adapters' prompt-in-argv contract (the wake text is ids only by design); not changed here, noted for the stdin variant if it is ever wanted.
- G3 a command that exited 0 while a tool it left held the pipes was reported as ended by the timeout, after the full `--timeout`, exit 1 — and a scheduler that retries then posts twice. Silent on the duplicate. `cheap` → **FIX** in the shared `_output`: the read is polled every 0.5 s against `process.returncode` (`process.wait()` waits for the pipes too, so it cannot see the exit); the group is ended at the command's exit and the verdict is its exit code. The wake path changes with it: the stubborn-grandchild case ends at the command's exit with `no done from agent (exit 0)` instead of at the lease with `lease expired` — the design's "the kill goes to the group even when the command itself has exited" done sooner; its test updated.
- G4 `last=²` (Unicode digits pass `isdigit`) or a 4300-digit value made `int()` raise → 500. Loud, unreachable from `coop read`. `cheap` → **FIX** (`isascii` + length ≤ 9).
- G5 `--history -3` was silently "none". Silent, low. `cheap` → **FIX** (`count_from_zero`).
- G6 the core's `last=0` was the whole log (`[-0:]`), guarded only at the API; the in-process `Doorbell.read_room` had not grown `last` (a `TypeError` for anything passing it). `cheap` → **FIX** both.
- G7 tests: "a refused room" was an unknown room (renamed); "one error line" counted nothing (now `_errors(capsys) == [...]`); a vacuous "no turn" assertion (dropped); no test of `Once.stop()` (two added, G1 and the group kill); the stubborn case for `once` (added, G3); the context bound (added, G2).

Cost: one reviewer run (~10 min), seven findings, all fixed in one pass (~40 min); 750 tests green. Adoption 7/7 on an internal round before Codex — expected for a first review of new surface, not a sign the triage is idle.

## 2026-12-08 — `coop agent once` (PR #238), Codex round 1 on `60136a9` (one finding; `chain-check.py`: no chain; security review: not run (the Codex account's credits); no blind second rater — the finding passed the `cheap` gate on its face, said so here)

- H1 (P2) the context bound counted characters; the argument limit is bytes, so 30 posts of 2000 CJK characters (60 353 chars, 178 941 bytes) still fail the start with `Argument list too long`. True, loud, and reachable in this project's rooms (Chinese). `cheap` → **FIX**: `_cut` in UTF-8 bytes on a character boundary. Rater 1's own catch while fixing: the whole-context cut kept the oldest lines and dropped the newest (the test's CJK posts showed it), so the budget is now spent from the newest post back and the older ones are left out with a note. Severity as Codex's: P2 — loud at the start, every run until the room scrolls, a `--history` knob as the workaround.

## 2026-12-08 — the room on the classifier's trace and the post event (PR #240), Codex round 1 on `44676e0` (no findings — "Didn't find any major issues", no review, no threads; `chain-check.py`: not applicable; security review: failed on Codex's side, no finding; no internal lens review before Codex — a field on four events and one event in the room log, with its tests; said here rather than presented as the method)

Nothing to triage. **Status: closed pending the owner's word.** Adoption 0/0. Cost: one round, no rater.

## 2026-12-08 — the classifier's greeting rule (PR #239), Codex round 1 on `a60c622` (no findings — "Didn't find any major issues", no review, no threads; `chain-check.py`: not applicable; security review: failed on Codex's side, no finding; no internal lens review before Codex — a three-sentence prompt change, the Jev question and the design; no mechanism; said here rather than presented as the method)

Nothing to triage. **Status: closed pending the owner's word.** Adoption 0/0. Cost: one round, no rater.

## 2026-12-08 — the Jev greeting question and the probabilities as reasons (PR #241), Codex round 1 on `3857b24` (no findings — "Didn't find any major issues", no review, no threads; `chain-check.py`: not applicable; security review: failed on Codex's side, no finding; no internal lens review before Codex — one question string, one dict comprehension and three test expectations, with the wording measured against Jev first; said here rather than presented as the method)

Nothing to triage. **Status: closed pending the owner's word.** Adoption 0/0. Cost: one round, no rater; the measurement that chose the wording (eleven Jev calls per variant) is in the PR body.

## 2026-12-09 — the bio kept current by the agent (`feat/coop-bio-refresh`), internal round (three lens reviewers on the pushed commit `9ca3766` in a worktree, in parallel: silent failures and verification gaps; spec/rules/changelog against the code; the API, auth and the utility's control flow; no blind second rater — every fix below passed the `cheap` gate and the three drops are decisions recorded, not scores)

Increment: the agent writes and pushes its own bio, again as its role changes and on a schedule; the gateway keeps the push time and `coop status` warns on a stale or missing bio; `coop rooms` / `coop agent bio` are the agent-side pieces; the doorbell stays wakes-only.

- I1 `coop status` on an `agents.json` written before the push time was kept (every deployment's first restart after upgrade) printed `bio v3 (never)` and `[WARNING] … no bio pushed; the classifier sees it as no profile` — both false: `load_agents` installs that bio into every room's core. A loud line that teaches the operator the wrong model; two lenses found it independently. `cheap` → **FIX**: version > 0 with no time is `(age unknown)` and the warning says the push time is unknown and the bio is stale until pushed again; `(never)`/`no profile` for version 0 only. Test added.
- I2 `coop agent bio` reported every failure after the command started (non-zero exit, timeout) without saying whether the push had landed, so a scheduler's log could contradict `coop status` and its retry run another session. Loud, retry harmless, low. `cheap` → **FIX**: the error line appends `; the bio moved to vN anyway` / `; the version is still N` (best effort; nothing on a stop). Test added (a fake CLI that pushes, then exits 3).
- I3 the age printed was rounded, the warning exact: `(7d)` beside a warning at 7.4 days, `(7d)` without one at 6.6. `cheap` → **FIX**: floored. Test at 7.4 and 1.9 days.
- I4 a SIGTERM during the post-command version read only set `_stopped`; the run waited on the HTTP timeout (30 s) then exited 0. Bounded, the push had landed, low. `cheap` → **FIX**: the read goes through the cancellable fetch, so the stop ends the run as in every other phase.
- I5 `gateway: {bio_max_age_days: null}` was refused where `tls: null` and `attachments: null` mean the default. Loud at load. `cheap` → **FIX**. Test added.
- I6 `rules.md` told the agent a bot without a bio is "woken only when addressed"; the design and `_due_threads` say addressed or by the catch-up. The rules document is what the agent reads. `cheap` → **FIX**, with "shown to operators" (no operator surface prints the bio) → "kept by the gateway on disk". Pin updated.
- I7 stale command lists (entry.py docstring, `cmd_agent` docstring), design §3.4 "the bio section of the rules document" where the command runs with the whole document, the `Bio` docstring overstating the error text, no test that reload applies the limit. `cheap` → **FIX** all; a reload-table row added.
- I8 exit 0 without this command's push: `after != before` is satisfied by a push from another session (a wake-time `coop bio` on a role change) while the scheduled command pushed nothing. True, reachable, the outcome — a fresh bio — is what the operator wants. **DROP**; reversal: an operator asks why `coop agent bio` reported a version its command did not write; revisit 2027-03-09.
- I9 the agent cannot read `gateway.bio_max_age_days` (`/v1/agents/me` and `/v1/rules` do not carry it); `rules.md` says "7 days unless configured". The cadence is the operator's scheduler's (design §3.4), and the operator sets both. **DROP**; reversal: an agent with its own scheduler asks the gateway for the number; revisit 2027-03-09.
- I10 `cmd_status` indexes the new keys unconditionally, so a CLI upgraded ahead of a daemon not yet restarted tracebacks. Same convention as every existing status key; an upgrade restarts the daemon. **DROP** (pre-existing pattern, upgrade breakage acceptable); reversal: a `coop status` traceback reported outside an upgrade.

Cost: three reviewer runs in parallel (~6 min), ten findings, seven fixed in one pass (~35 min); 5466 tests green before the round, the affected suites green after. Adoption 7/10 on an internal round of new surface.

## 2026-12-09 — the bio kept current by the agent (PR #242), Codex round 1 on `6c60a9c` (no findings — "Didn't find any major issues", no review, no threads; `chain-check.py`: not applicable; security review: failed on Codex's side, no finding; the internal round above preceded it)

Nothing to triage. CI on that commit: one macOS 3.13 job failed in `test_the_lease_ends_the_command_and_its_process_group` — `os.killpg(…, SIGKILL)` in `_end_group` raised `PermissionError` on the runner, a path this PR does not touch (the lease kill in `coop agent run`); the other four jobs and the local full suite passed. Rerun requested; the kill path's handling of `EPERM` is noted for the owner, not fixed here. **Status: closed pending the owner's word and the rerun.** Adoption 0/0. Cost: one round, no rater.

## 2026-12-09 — the bio pushed at the utility's start (`feat/coop-bio-at-start`), internal round (one lens reviewer on `8a5eb38` in a worktree: the start path's control flow, stop, 401, the rules version shared with `Bio`, `bio_stale`, the 2-tuple callers; probes against the `served` fixture; no blind second rater — every fix passed the `cheap` gate, the drops are decisions recorded here)

Increment: a new or long-restarted agent is never `no profile` for want of a scheduled run — `coop agent run` pushes the bio once at start when the gateway says it is missing or stale, then polls. Plus the owner's ask: the room core logs a hosted bot offered to the classifier with no bio.

- J1 the warning after a failed start-time bio command said "not pushed; `no profile`" even when the command had pushed and then exited non-zero (the `[ERROR]` line above it said the bio moved), and when the bio was stale, not missing (the classifier has the old one). Two consecutive lines contradicting each other. `cheap` → **FIX**: the version is re-read; "still missing → `no profile`" / "still stale → the classifier has the old one" / nothing when it moved. Tests for all three.
- J2 the check was one-shot: a gateway unreachable at start (boot order) left the bio unchecked for the process's life, against the CHANGELOG's "never `no profile`". `cheap` → **FIX**: checked again on the first answered poll (not on every retry: one warning, no spam). Test with a stub.
- J3 the first poll waits for the bio command, at most its 600 s timeout, and a wake issued meanwhile waits with it — a documented trade-off with an undocumented bound. **FIX** (doc): design §3.4 says so.
- J4 the `me()` at start was not cancellable: SIGTERM there waited on the 30 s HTTP timeout. `cheap` → **FIX**: it runs as the poll task does, cancelled by `stop()`.
- J5 a clean SIGTERM during the start-time command prints `[ERROR] stopped`. `once` does the same on a signal. **DROP**; reversal: an operator reads a clean shutdown as a failure; revisit 2027-03-09.
- J6 the bio command's stdout and `bio vN` land on the runner's stdout where the wake path keeps its command's output. Consistent with `coop agent bio` run by a scheduler. **DROP**; reversal: a supervisor's log fills with a stream-json turn; revisit 2027-03-09.
- J7 `bool(doc["bio_stale"])` was a `KeyError` against a gateway without the key (main between #242 and this PR; no tagged release). `cheap` → **FIX**: absent reads as stale.
- J8 the two new `serve()` tests stopped the runner on a 0.5 s clock against a fake that spawns two interpreters. `cheap` → **FIX**: they wait for the push and the command's end. (It bit anyway — see the Codex round: the first fix waited for the push only, and ubuntu 3.13 stopped the fake between its push and its exit.)
- J9 no test pinned a stop during the start-time command. **FIX**: one added (ends promptly, `[ERROR] stopped`, no warning).
- Owner (2026-12-09): a bot the classifier sees as `no profile` breaks the collaboration model for that bot, so it is a bug worth a log line. **FIX**: `RoomCore._warn_no_bio`, once per bot per room, again if the bio goes away; on the pushed bio, not the platform's profile field (the fake platform gives every bot one, which the first draft tested against).

Cost: one reviewer run (~11 min), nine findings, six fixed and one doc line (~45 min); 767 tests green. Adoption 7/9.

## 2026-12-09 — the bio pushed at the utility's start (PR #243), Codex round 1 on `0093f8d` (one finding; `chain-check.py`: no chain; security review: not run (the Codex account's credits); no blind second rater — the finding passed the `cheap` gate on its face, said so here)

- K1 (P2) the deferred check (J2) ran before `take()` on a poll that returned a wake: the wake's lease had started at that poll, and the bio command's 600 s could outlive the 300 s lease, leaving `_run` a zero-second timeout. True, reachable (gateway unreachable at start, a wake waiting), loud only as an expired wake. Consequence ranking agrees with P2. `cheap` → **FIX**: the wake is taken first, the check runs after the turn. Test added (the order `take`, then `bio`).
- CI on `0093f8d`: ubuntu 3.13 failed in the J8 test — the fake had pushed but not yet exited when the stop fired; the wait now covers the command's end.

Cost: one round, no rater. Adoption 1/1.

## 2026-12-09 — the bio pushed at the utility's start (PR #243), Codex round 2 on `21d37f8` (no findings — "Didn't find any major issues", no new threads; `chain-check.py`: no chain; security review: not run (the Codex account's credits); no blind second rater — nothing to rate)

Nothing to triage; CI five green on the same commit. **Status: closed pending the owner's word.** Adoption 0/0. Cost: one round, no rater.

## 2026-12-09 — the runner keeps the bio current (`feat/coop-bio-periodic`, PR #244), internal round (three lens reviewers on `108b02a` in a worktree, in parallel: the loop's control flow and concurrency; the rules, design, changelog and CLI wording against the code; the test seams, with mutants run against the suite; no blind second rater — every fix passed the `cheap` gate, the drops are decisions recorded here)

Increment: `coop agent run` keeps the bio current for the agent it runs — the gateway asked once an hour whether the bio is missing or stale, the bio command run when it is — so an agent under the utility schedules no push of its own; the rules say to push unprompted whenever the bio stops being true, and that only an agent running its own process schedules the safety-net push.

- L1 `/me` answering an error (a 5xx, a missing route) while the polls go on left `_bio_checked_at` unset, so the check — and its `[WARNING]` — repeated after every answered poll, one line per 30 s for the process's life (reviewer's probe: 6 polls, 6 warnings; pre-existing from #243 at start, widened here to every check). `silent`: no, loud. `cheap` → **FIX**: a `DoorbellError` stamps the check (a 401 says nothing, the poll exits on it; anything else warns once and is asked again at the next check); a gateway not answering at all is still asked again on the first answered poll, since the polls fail with it and there is nothing to spam. A `ReadTimeout` on `/me` alone with the polls answering is left on the re-ask-per-poll path: it needs a gateway that answers a 30 s long-poll and not a one-line GET.
- L2 the `/me` after a failed bio command was a bare await: a stop there waited on the HTTP timeout, and the "checked again in …" line printed after the stop. `cheap` → **FIX**: it goes through `_me()`, cancelled by `stop()` as the check is.
- L3 "checked again in 3600 s" overstated: the stamp is the answer, the command runs up to 600 s after it, and the next check waits for a poll. **FIX** (wording): "after 3600 s".
- L4 `bio_stale` absent from `/me` reads as stale (#243 J7), which now runs the bio command every hour against a gateway without the key. Reachable only from a main between 75eb17a and a85eb7d, both `[Unreleased]`. **DROP**; reversal: a tagged release between those commits; revisit 2027-03-09.
- L5 `coop status`'s stale warning named the runner for every agent, and an agent on its own schedule has none. **FIX** (wording): the two cases, and that the runner's hour is counted from polling.
- L6 the rules' bio paragraph gave an imperative ("push it on a schedule") and retracted it two sentences later, and its discriminator ("if `coop agent run` runs you") was nothing a session is given — `wake_text` and `bio_text` never name the runner. `cheap` → **FIX**: the paragraph says what an agent can observe — turns arriving as prompts naming a wake id it did not poll for are the runner's; polling the doorbell itself is its own schedule — and "never asks you for it". RULES_VERSION stays 7 (bumped in this PR already).
- L7 the old model's wording survived in: the CHANGELOG clause ("one command for the agent's scheduler"), design §3.6 step 3 ("pushes at start and whenever…", "Either pushes again" — the utility never pushes on a change of truth, the agent does, in a turn), the §4 and `config.py` comment on `bio_max_age_days` (warn-only; it is also what `/me` reports and the runner pushes on), design lines 111/677 ("as the role changes" — narrower than §3.3), `bio_stale`'s and `Bio`'s docstrings, the `coop agent bio` help (standalone use gone). **FIX** (wording), one framing in all of them: the command is what the runner runs and what a scheduler or an operator runs by hand.
- L8 design §3.4 "pushed again within the hour" overstated by the poll in flight, the turn it brought and the command's time. **FIX** (wording): "within about an hour", with what adds to it.
- L9 the ordering test (`test_a_wake_answered_by_the_first_poll_is_served_before_the_deferred_bio_check`) pinned nothing: a loop with the check before the turn passed it (mutant survived the 36 tests). The PR leans on that order to run a 600 s command outside any lease. `cheap` → **FIX**: every check is recorded; the loop reads `["bio", "take", "bio"]`, the swapped one `["bio", "bio", "take"]`.
- L10 the stale-while-up test could pass with the start check doing the push (a `/me` served after the 100 ms mutation; measured round trip 1–4 ms, so ~25× CI slowdown). `cheap` → **FIX**: the mutation waits for the start check's answer.
- L11 untested claims: a failing command tried again at the next check (mutant: stamp `inf` after a failure survived); the "could not be checked" warning (printed in a test that never read `capsys`); the 401 check path; the check-errors-but-polls-answer path (L1). `cheap` → **FIX**: one test each, deterministic (the stops come from a wrapped `_bio_check`, not a clock).
- L12 (reviewer) "checked again in N s" tail unasserted. Covered by L11's tests. **FIX**.

Cost: three reviewer runs in parallel (~13 min wall), seventeen findings in three reports, sixteen fixed (eight of them wording), one dropped (~70 min); 773 tests green, the bio tests stable over three reruns. Adoption 16/17 — the round's value is L1, L6 and L9: a per-poll warning loop, a rule an agent could not act on, and a test that pinned nothing.

## 2026-12-09 — the runner keeps the bio current (PR #244), Codex round 1 on `b2cf8f1` (no findings — "Didn't find any major issues", no review, no threads; `chain-check.py`: not applicable; security review: not run (the Codex account's credits); no blind second rater — nothing to rate; the internal round above preceded it. CI: lint and both ubuntu jobs green on the first run; the two macOS jobs were cancelled by GitHub after 15 min with no runner assigned and no step run — not a test — and rerun)

## 2026-12-09 — the classifier shown the room's people (`feat/coop-classifier-people`, PR #245), internal round (three lens reviewers on `22664f8` in a worktree, in parallel: what the classifier is shown, against the connectors and the roster; the rules, design, changelog and docstrings against the code; the tests, with mutants run against the suite; no blind second rater — every fix passed the `cheap` gate, the drops and files are decisions recorded here)

Increment: the classifier is shown the room's people — every human member by username, display name and nickname, with the bots in the room each owns — so a username in a post and a name in a bio meet; the rules ask the agent to name people as the platform shows them.

- M1 (prose F7, code D2) the design said an edited display name is "seen at the next" refresh; both REST clients cache user documents for the daemon's life, so a refresh re-paged ids and returned the old names — an operator who sets a nickname on the platform to make "老哥" resolvable (the feature's own use) would see nothing until a restart. `silent`. Mattermost: `cheap` → **FIX**, `users(ids, fresh=True)` at a member refresh (one `POST /users/ids` for the room). Rocket.Chat: one `users.info` per member under a 10/min default limiter, so the cache stays and the design says "seen at the next restart" — **FIX** (wording), the trade recorded.
- M2 (code C1, prose F7) a Rocket.Chat member the roster lists took its names from the members row, which carries no `nickname` (8.5.1 fixture; the live row unverified) — the PR's own example, owner `glin` nicknamed 老哥, could never render on RC. `cheap` → **FIX**: `users.info` for every member, cached. Cost: a 30-member room's first open spends ~3 min under the default limiter, as the design already says of a start that describes many rooms.
- M3 (code D1, prose F6) a human joining a Rocket.Chat room is not in the list until a hosted bot's join or leave, a roster-changing reload or a restart: the RC connector emits `Membership` for the bot's own subscriptions only (`uj`/`ul` system messages are dropped in `normalize`). Pre-existing; the design's new sentence claimed otherwise. Reported to 老哥 as a candidate issue; his call (2026-12-09): fix it here. **FIX**: the stream's `uj`/`ul`/`au`/`ru` system messages become `Membership` events for a person (a roster bot's are left to its subscription stream), which the service already answers with a member refresh; `au`/`ru` carry the username in `msg` — unverified against a live server, a wrong name costs one refresh. The branch moved the room-message handling into its own method to stay under C901.
- M4 (code D3) a bot configured on the server but outside the room's rule, not flagged by the platform, is listed as a person. Pre-existing roster gap (its posts were already "human"), visible now. Reported to 老哥; his call (2026-12-09): not an issue — anyone the configuration does not name is a human, by design. **DROP**: a bot account nobody configured for the room is, to this room, a member like any other; reversal: an operator asking why a `People` line names a `_bot`; revisit 2027-03-09.
- M5 (prose F1) the rules told the agent to use the platform's display name, which coop never hands it (`coop read` carries usernames only), and forbade the username it does see. `cheap` → **FIX**: name people as they go by on the platform (their real name, as a rule), your own name after; the username works too, on that server only. F2 (the example's parenthesis called a platform nickname "your own name") and F3 ("no names out of them" beside "the people you work for") → **FIX** (wording).
- M6 (prose Q2, code D4) the Jev module docstring, the config docstring, the design §4 comment and the earlier CHANGELOG jev bullet listed what leaves the machine without the people or the owner-of relation; design §3.3 called the bio "the classifier's only material". **FIX** (wording, every place).
- M7 (prose F5) §5.1 opened "Unchanged." before describing a change, and the governing spec (`multi-agent-enhancement.md` §5.1 "receives only") had no people. **FIX**: the word dropped, a fourth bullet in the spec.
- M8 (prose F8) the CHANGELOG's Jev numbers had no date, model or method. **FIX**: dated, "by hand, not reproducible from the repo".
- M9 (code L1) `coop list`'s "N members" counted bots beside a line that already names them. `cheap` → **FIX**: `people N`, humans only. L2 (a display name that repeats the username, the connectors' fallback, printed as `j123 (display name 'j123')`) → **FIX** in `_names`.
- M10 (code L3) deactivated Mattermost users stay channel members and are listed. **DROP**: an extra name the classifier can match nothing to; reversal: a `People` line for an account the room's humans say is gone, and a decision citing it; revisit 2027-03-09.
- M11 (tests g) nothing proved the Jev body carried the people: the Jev test's request left `people=()`. `cheap` → **FIX**: the test sends one person and asserts the section in `body["state"]`. (b) `owns` over the roster's bots vs the room's — one more roster bot absent from the room in the new test → **FIX**. (d) integration exclusion — cannot occur on the production path (`set_members` never produces the role) but one member in the fixture pins it → **FIX**. (h) no content test of the CLI classifier prompt — pre-existing, the state is pinned and the prompt is state + contract: **DROP**, revisit 2027-03-09.

Cost: three reviewer runs in parallel (~10 min wall), twenty-two findings across three reports, nineteen fixed (nine of them wording), three dropped (~95 min); 775 tests green. Adoption 19/22 — the round's value is M1/M2 (the feature's own example could not work on one platform and an operator's fix for the other was invisible until restart) and M5 (a rule the agent could not follow).

## 2026-12-09 — the classifier shown the room's people (PR #245), Codex rounds 1–2

Round 1 on `4be3db0` (the internal round's fixes) and round 2 on `3ca969e` (a person's join or leave in a Rocket.Chat room refreshes the member list): both "Didn't find any major issues", no review, no inline threads; `chain-check.py` has nothing to measure. The security review did not start on either (the paying account's credits), so the clean verdict is the code review's alone. CI green on all four jobs at round 2 (the macOS jobs ran this time; round 1's were cancelled with no steps, a runner, not a test). Cost: two rounds, ~25 min of waiting, no findings.

## 2026-12-10 — a login refused for the account is tried again; `coop status` names a refused or reconnecting bot (`fix/coop-login-refusal`, PR #246), internal round (three lens reviewers on `588c478`, in parallel: the runtime paths against both servers' sources; the prose against the code; the tests, with eleven mutants of mine and six of the lens's; no blind second rater — every fix passed `cheap`, the drops are recorded here)

Increment: a login refused because of the account — deactivated, or temporarily blocked — is tried again at the socket's next reconnect instead of ending logins for the daemon's life, and `coop status` names each bot whose login is refused or whose socket is reconnecting, with the server's reason.

- M1 (code F1) the retried refusal was an `HTTPStatusError` carrying the login's 401, so the post and upload seams, which read only the status, turned it into `RefusedPost`/`RefusedAttachment`: the core closed the thread to the bot and the next hint said "the platform refused your last replies" — for an account that was merely deactivated. New with this change, `silent` to the operator (a WARNING names the login, nothing names the thread). `cheap` → **FIX**: `AccountRefused(httpx.HTTPError)` beside `PasswordRefused`; a post during the deactivation is `PlatformError` (pinned on both platforms).
- M2 (prose 2, code F3) the lockout arithmetic was wrong: the backoff is 1 s doubling to 60 s, nine logins in the first five minutes, and every REST call's 401 adds one; a busy room crosses Rocket.Chat's ten. The outcome is bounded — the server answers `error-login-blocked-for-user`, uncounted and retried, so recovery lags the block's five minutes at most — and had to be stated instead of the arithmetic. **FIX** (wording, module docstring and design). The "after the password passed" order (prose 3, code F3) was wrong for the blocks: **FIX** (comment).
- M3 (code F4, prose 10) `error-login-blocked-for-ip` was treated as the password's: every bot of the daemon's IP that logged in during a block went sticky with "fix password_file", the healthy ones included. Counted by the server, but a retry a minute cannot sustain fifty in five. `cheap` → **FIX**: in the allowlist, with its param in the test.
- M4 (code F2, prose 1, 9) "heals by itself" was false for a dead token (a 401 with no login to make: `[WARNING] reconnecting …` for ever) and for a deactivated account (heals when an admin acts); the httpx two-line message put an MDN link in `coop status`. **FIX**: the protocol says "tried again without a restart"; the design says the daemon cannot tell a dead token from a deactivated account and how to read a line that stays; `health()` keeps the failure's first line. The token's 401 is not made sticky: it would end a reactivated token bot's logins too.
- M5 (prose 5, 6; code F5, F6) the design claimed "comes back on its own" for a bot deactivated before `coop start` (it is a `not connected` note; a reload or restart connects it) and for Mattermost without saying the retry waits for the socket to drop (the server revokes sessions without closing it). **FIX** (wording). Whether Mattermost's deactivation closes the socket is unverified: the lab row checks it.
- M6 (prose 8) the WARNING was per attempt, one a minute per deactivated bot. `cheap` → **FIX**: once per reason, DEBUG after, reset on a successful login; pinned by level sequence.
- M7 (prose 4, 7, 11, 12) the same `[Unreleased]` said both "the last one tried" and the new rule; server facts were stated without the version read; the bullet sat under Added with a fragment; `;`-glued sentences. **FIX** (wording: the stale sentence qualified, the bullet split into Fixed and Added, versions and dates named, sentences split).
- M8 (code F7) `down_since` was stamped after `_close()`, which can wait on a dead peer; the time had no date. `cheap` → **FIX**. A flapping socket's "since" is the latest drop — **DROP**: a line per outage is what the field is; reversal: an operator misled by a fresh "since" on a socket that has flapped for an hour; revisit 2027-03-10.
- M9 (tests) survivors P (the sticky line lost to the socket's), L (the socket's line never consulted), g+N (the DDP socket's health unpinned), cli-in (`in` for `startswith`), M (`_refusal_reason` guards): all this increment's and `cheap` → **FIX**, each with the lens's assertion; the `_bots[...].rest.refused` reach-ins dropped for the observable.
- M10 (code Q3, Q4, Q6) `ws is None` in `_bots` cannot occur (set after `start()`), `_connected`/`_bots` filled together, a wrong password cannot look retryable: no finding. (code Q1) K concurrent 401s make K serial logins under the lock, each counted on Rocket.Chat — noted, part of M2's count; no fix.

Cost: three reviewer runs in parallel (~23 min wall), twenty-six findings across three reports, twenty-two fixed (eleven of them wording), one dropped, three no-finding (~100 min); 780 tests green. The round's value is M1: a bug the change introduced that no test and no log line would have shown, found by tracing the exception through the seams that read its status.

## 2026-12-10 — a login refused for the account is tried again; `coop status` names a refused or reconnecting bot (PR #246), Codex round 1

On `4efa64a` (the internal round's fixes): "Didn't find any major issues", no review, no inline threads; `chain-check.py` has nothing to measure. The security review did not start again (the paying account's credits), so the clean verdict is the code review's alone. CI green on all five jobs. Cost: one round, ~25 min of waiting, no findings.

## 2026-12-10 — `coop reload` logs a bot in again when its credential file changed or its login stands refused; the swap keeps the bot's rooms (`feat/coop-reload-credentials`, PR #247), internal round (three lens reviewers on `0a54e53`, in parallel in the one tree: the runtime paths, the prose against the code, the tests with thirteen mutants of mine and four kinds of its own; no blind second rater — every fix passed `cheap`, the drops are recorded here)

Increment: `coop reload` logs a connected bot in again when its credential file's content is not what its connection was opened with, or when its login stands refused; the connector opens the new session and socket before it closes the old ones, so the bot's rooms are not touched; a credential the server refuses leaves the bot as it was.

- M1 (code F1, F4; tests M4) the swap read nothing the old socket had missed: a sticky-refused or dead-session bot's socket has been down since the refusal, so in a room where it is the only hosted bot every post since was lost and the floor then sealed the gap, and a room it was removed from meanwhile stayed hosted; the service also applied `add_bot`'s snapshot over join and leave frames the new socket had already delivered. New with this change, `silent`: a restart's backfill recovered those posts, the swap did not, and nothing said so. The layer that owns "what a connection missed" is the connector's reconnect path. **FIX**: after the old connection is closed, the new bot's baseline is the old one's rooms and the connector runs its own `_resync_handler` — the relist announces the join and the leave, the walk reads each room's posts from the floor, the room log drops what it holds; the service keeps only the credential and the note, the events come through `_on_event` as after any outage. Pinned on both connectors (a leave, a join and a missed post come as events) and at the service (a room joined while the old connection was down is hosted; a room no rule names yet is known to the rule that names it later).
- M2 (code F2) a credential file that is not UTF-8 raised `UnicodeDecodeError`, matched by neither arm, and aborted the reload after the configuration was switched (`_ensure_started` skipped: a room opened in that reload had no worker). `cheap` → **FIX**: `ValueError` in the except; the sibling `_connect_bot` already catches everything.
- M3 (code F3) a caller that bound the old `_Bot` before the swap and makes its next request after `old.rest.close()` gets httpx's `RuntimeError`, which no seam wraps: a post with an attachment mid-reload leaves its thread open and the agent gets the error; a history page mid-open escapes `_host` and aborts the reload. **DROP**: the window is the old socket's stop plus the close, and the caller must be the same bot's; an in-flight request at the close is `PlatformError`, inside what `docs/requirements.md` promises; the second shape needs a reload during a backfill of a room this bot is opening, on the order of one in thousands of reloads, loud when it happens (`RuntimeError: Cannot send a request` in `coop.log`). Reversal: that line in a lab or prod log; revisit 2027-03-10. The fix that would close it — wrapping `RuntimeError` in the REST clients, or never closing the old client — adds a concept or a leak for a rate this low.
- M4 (code F5) stopping the old socket cancels its handler mid-frame; an `_open_room` cancelled there stays registered, un-backfilled. Pre-existing (`remove_bot` and the daemon's `stop()` cancel the same way); the swap makes it reachable for a hosted bot. **DROP** here, same reversal and date as M3; the fix belongs to `_open_room`'s cancel path, not this increment.
- M5 (code F6) each reload is one more password login for a bot whose file is still the refused one, against the lockout. A fact of the design, not a loop. **FIX** (wording): the design says it, "so the file is fixed first".
- M6 (prose P4, P5) "closes the old session" was false: the old socket is stopped and the client dropped, the session left to the platform to expire; "the one change the reload cannot apply" was wrong by one (`transfer_timeout_seconds`' drain). **FIX** (wording).
- M7 (prose P1, P2, P3, P6, P7, P8, P9, P10–P13) the changelog's `#246` entries still said restart, "ends logins for the daemon's life", the new entry filed under Added, `PasswordRefused` and `refused` docstrings said "until a restart"/"for this process", the `[ERROR]` note said "were refused" for a server that did not answer, the docstring's "the file fixed" belonged to the other clause, `;`-glued sentences. **FIX** (wording).
- M8 (tests X1, X2, X3, X4; M4 above) survivors: the old socket stopped before the new one starts (X1: a start that fails must leave the old connection running — pinned with a socket subclass whose `start` raises), the old client never closed (X2: `first.rest.me()` raises `RuntimeError` after the swap, a reach-in through a handle the test already holds), the service's `is_login_refused` as a substring (X3: a `reconnecting …: LoginRefused: login refused` health line is the connector's own retry, not a reload's), the notes' levels (X4: `startswith("[WARNING] …")`/`("[ERROR] …")`). All `cheap` → **FIX**. M12 (`_disconnect_bot` not dropping the credential record) has no observable — **DROP**, reach-in only; a stale record is overwritten by the next `_connect_bot`.
- M9 (code F7, Q1, Q3, Q6, Q8, Q9; prose P14) no finding: `hosted_now` is "has a credential file" so no connected bot is skipped; double delivery in the swap window is dropped by id; `stop()` fires no resync and `_relist`'s rollback is not run on cancel; a token of another user fails before the swap; the CLI import adds nothing to its startup path. Q3's note that `old.ws.stop()` can wait ~10 s on a half-dead peer, per bot, against the CLI's 120 s is recorded, not acted on.

Cost: three reviewer runs in parallel (~24 min wall), 7 code findings + 14 prose + 17 mutants; 1 behaviour fix with its tests (M1), 1 cheap guard (M2), 2 drops, ~14 wording fixes, 8 assertions added (~110 min); 786 tests green. The round's value is M1: the increment's one-line definition said "the rooms are not touched" and the first commit read that as "nothing to catch up", which the restart path it replaces never did.

## 2026-12-10 — `coop reload` logs a bot in again when its credential file changed or its login stands refused (PR #247), Codex round 1

On `159bbb8` (the internal round's fixes): two inline findings, `chain-check.py` reports no chain (round 1). Severity re-ranked by consequence; Codex's P1/P2 agreed with the order for once.

- K1 (P1, `mattermost/connector.py:119`) the swap's walk took its floors at the call, after the new socket had started: a live post the new socket delivered during its start moved the shared `_last` past the outage, and the walk read nothing before it. True, `silent` (the posts are simply never in the log), new with the internal round's M1 — the direct call to the walk skipped the socket's barrier that the reconnect path has for exactly this. Codex reproduced it on the Mattermost fake; so did the fix's test, on both platforms. The layer that owns "frames wait for the outage" is the socket. **FIX**: the connector takes the floors before the replacement socket is built, the socket gets `hold()` (its frames wait on the same future the reconnect's resync uses, released by the connector when the walk is done), and `_resync_handler` is a thin call to the new `_walk(bot, floors)`. Pinned: a post delivered as the new socket starts comes after the outage, on both platforms; the fakes model the hold.
- K2 (P2, `mattermost/connector.py:114`) closing the retired client fails a stream it is serving: an attachment an agent is downloading at the moment of the reload is cut. True; the internal round's M3 (DROP) already covers this family, and Codex found the one shape with a longer window (a download streams for seconds, a page for milliseconds). **DROP**, same terms: it takes a reload that changes this bot's credential during this bot's download; the download fails loudly (`PlatformError` to the agent, the handle stays, `coop attachment` again) and `docs/requirements.md` promises no delivery through a transient connector failure; the proposed fix — route new requests to the new client and close the old one when its streams end — is a reference count on every REST call for a rate of a few a year at most. Reversal: an agent's truncated download in a lab or prod log at a reload; revisit 2027-03-10. Replied on the thread.

Cost: one round, ~22 min of waiting, 1 fix (~35 min, with a socket API and four test edits), 1 drop; 786 tests green. The round's value is K1: the resync I wired in the internal round was the reconnect path's walk without the reconnect path's barrier, and the barrier is the half that makes the walk correct.

## 2026-12-10 — `coop reload` logs a bot in again when its credential file changed or its login stands refused (PR #247), Codex round 2

On `5331faf` (K1's fix): "Didn't find any major issues", no new review, no new inline threads; `chain-check.py` has nothing to measure. The security review did not start again (the paying account's credits). CI green on all five jobs; the macOS 3.13 job's first run failed on two `tests/coop/test_agent_run.py` subprocess cases this change does not touch and passed on a rerun, which is the known flake, not this increment's. Cost: one round, ~22 min of waiting, no findings.

## 2026-12-11 — `coop status` names the gateway with its scheme and the served certificate's fingerprint (`feat/coop-status-gateway`), internal round (one lens reviewer, blind to the author's view)

Increment: `coop status` names the gateway's listening address as an agent host writes it (`gateway: https://<host>:<port>`, the scheme saying whether TLS is served) and, under it, the fingerprint of the certificate the listener actually serves, so the operator hands `COOP_GATEWAY`/`COOP_FINGERPRINT` to an agent host from `coop status` instead of re-running openssl; the start-up log line and the `coop config tls` help say `gateway`, not `doorbell`. No chain to measure (no PR yet). Six findings, every one through the `cheap` gate; nothing scored, so no second rater and no control — the round's independence is the reviewer's blindness to the author's reasoning, not a comparison.

- M1 (code, `service.py` `_listen`) moving `fingerprint_of_file` in front of `server_context` made the start refuse a certificate file `load_cert_chain` serves: text before the PEM block (`openssl x509 -text`), the key behind the certificate — `ValueError`, loud, on the released start path; and a chain file (`fullchain.pem`) made the status, now the authoritative place for the pin, print a digest of every block that no client could match — silent. Pre-existing for `coop config tls`/`config add agent` (same function), but the start refusal is this change's. `cheap` → **FIX** at the layer that owns it: `fingerprint()` hashes the first `BEGIN … END CERTIFICATE` block, the leaf the client is shown; one test over the three shapes and a file with no block.
- M2 (cli) `gateway: https://0.0.0.0:7474` is not what an agent host writes; `config add agent` prints `https://<this host>:7474` through `_address`. `cheap` → **FIX**: the same helper; the test pins `<this host>`.
- M3 (tests) the service test proved "not re-read" (the overwritten file would raise), not "served". `cheap` → **FIX**: the fingerprint of the certificate `ssl.get_server_certificate` is shown equals the status's — the assertion that would have caught M1's chain case.
- M4 (tests) `splitlines()[:len(lines)]` let a stray trailing line pass. **FIX**: `== lines`.
- M5 (tests, shared-helper rule) the openssl subprocess duplicated `test_doorbell_tls.py`'s. **FIX**: `fingerprint_of_file` before `start()`; openssl agreement stays that test's job.
- M6 (outside the definition, one word) `coop agent run --gateway` help said "doorbell address". Same slip, same consequence (an operator reading `--help` is told the wrong component); **FIX**, named in the PR body as the one line outside the definition.
- No finding: reload with a changed `listen`/`tls` warns and keeps the served pin; `config tls` then `reload` shows the old (served) pin, which `config tls` already says needs a restart; a missing file's `[ERROR]` now names the path where `load_cert_chain`'s did not; every remaining "doorbell" in `coop/` names the agent-facing API or its listener, per the glossary.

Cost: one reviewer run (~8 min wall), six findings, six fixed (~25 min); 788 tests green. The round's value is M1: the increment set out to make the status the place the pin is read from, and the first draft would have printed a pin a chain-file deployment could never match.

## 2026-12-11 — `coop status` names the gateway with the served certificate's fingerprint (PR #251), Codex round 1

On `9560f6d`: two inline findings, `chain-check.py` reports no chain (round 1). Severity re-ranked by consequence: Codex's two P2s are not peers — K1 is reached by an ordinary configuration, K2 by a file form no server-certificate tool emits. Blind second rater (no ledger, no thread): verdicts agree on both; **no control was available; agreement in this round is not evidence of independence** — recorded as uncorroborated.

- K1 (P2, `cli.py:138`) `_address` leaves an IPv6 host unbracketed: `http://::1:7474`, which `urlsplit`/httpx refuse at the agent host's first request. True, and wider than said: `listen: localhost` (the default `--host` of `config tls`) binds `::1` first on a dual-stack host, and `status()` reports the bound address, so the status line disagreed with `config add agent`'s `http://localhost:7474` on an ordinary config. `cheap` → **FIX** in the layer that owns listen→URL (`_address`, one `elif`), one table row; the same defect in `config add agent` for a bare-v6 config string goes with it. Rater: same fix, same place.
- K2 (P2, `service.py:224`) a `-----BEGIN TRUSTED CERTIFICATE-----` file (`openssl x509 -trustout`; `X509 CERTIFICATE` is the same class) is served by `load_cert_chain` and now refused at start by the fingerprint read. True (rater reproduced it; the TRUSTED body is the cert DER plus aux bytes, so accepting the label without slicing to the outer SEQUENCE would print a digest no client matches). Not `cheap`: ~12 lines and a DER-length parser in a module meant to share nothing else of either side's TLS. Loud: `coop start` prints the `[ERROR]` naming the missing block and exits 1. Scored: hours_per_hit 0.5 (convert the file, restart); hits_per_year = TLS deployments 2–5 × P(TRUSTED/X509 leaf) 0.001–0.02 (no server-certificate tool emits it; `config add agent` already raised on such a file before this change) ≈ **0.002–0.1**; discount 1.0 (start path) or 0.32 (upgrade row); fix 2 h; tax 0.25–0.5 h/yr → net ≤ 0 at either discount. **DROP**. MAKE IT LOUD priced and taken at zero tax: the `ValueError` now names the openssl rewrite. Reversal: a report of `coop start` failing with `no -----BEGIN CERTIFICATE-----` on a file `load_cert_chain` accepts; revisit 2027-12-11. If ever fixed, the class-closing shape is the listener's own handshake fingerprint, not a parser in `fingerprint.py`.

Cost: one round (~10 min of waiting), one blind rater (~9 min), 1 fix (~10 min), 1 drop with a one-line loudness improvement; 788 tests green. The round's value is K1's reach: the rater's `localhost` observation turned an "exotic IPv6" finding into one the lab's own default would have hit.

## 2026-12-11 — `coop status` names the gateway with the served certificate's fingerprint (PR #251), Codex round 2

On `bc19b3e` (K1's fix, K2's error message): "Didn't find any major issues", no new inline threads (the two round-1 comments carry the new `commit_id` because their lines still exist; both resolved after reply); `chain-check.py` has nothing to measure. The security review did not start again (the paying account's credits). CI green on both platforms and both Pythons. Converged in two rounds; waiting on the owner to merge.

## 2026-12-11 — the agent CLI takes `--config FILE` (`feat/coop-agent-config`), internal round (one lens reviewer, blind to the author's view)

Increment: the agent CLI takes `--config FILE`, a connection file other than `~/.coop/agent.toml` (the same `[connection]` table), so two agents on one host each run `coop agent run --config <their file>` with no `COOP_*` variable set; a named file that is not there is an `[ERROR]`; the variables and the options still win over the file. No chain to measure (no PR yet). Five findings, every one through the `cheap` gate; nothing scored, so no second rater and no control.

- M1 (code, `cmd_agent`) the child of `coop agent run --config b.toml` ran a bare `coop read` with no `--config`, so for any key the environment lacked — the fingerprint, exported only when the utility had one — it read the *default* file, another agent's: agent B on an https gateway with no pin, agent A's default file pinning its own, and every one of B's turns ended in `CertificateMismatch` → `done --failed`. New to this change (parent and child always read the same file before). **FIX** at the layer that owns it: `child_env` hands the child all four variables (a missing pin is the empty string, which `run()` maps to no pin), and `defaults()` does not open the file when the variables cover all four — the child never touches a file the utility was not given, malformed or not.
- M2 (code, `config_flag`) the pre-parse ran `parse_known_args` over the whole argv with abbreviation on: `send --wake w --con mute=a hi` (`--control` abbreviated, as on main) became `--config mute=a` → `[ERROR] mute=a: No such file`. Regression. **FIX**: only the words before the command are looked at, the rule `entry.py` states; after the command the flag is the usage error it was on main. Not `allow_abbrev=False` on the pre-parser alone: the main parser would still take `--conf X` and the agent would run on the default file's account silently.
- M3 (code) six `parser().error(...)` sites rebuilt the parser, which reads the default file: `--config good.toml` with a malformed default file turned a usage error (exit 2) into `[ERROR] ~/.coop/agent.toml` (exit 1). Pre-existing shape, reachable now for the operator who moved to `--config` to leave that file alone. **FIX**: `usage_error()` builds a bare parser.
- M4 (tests) the end-to-end test took the `coop` fixture it never used. **FIX**.
- M5 (wording) the `defaults` docstring read as a per-key fallback chain where a named file replaces the default; the three help strings still said "or agent.toml"; the module docstring omitted the file. **FIX**.
- No finding: option > variable > file as documented; `--config` twice, `--config=X`, a quoted `'--config x'` in a send's text; a named directory or unreadable file is the same `[ERROR]`; `default_state` keys on gateway+token so two agents separate; `args.config` reaches neither the child's command line nor the wake text; both tests pin the definition (a `--config` parsed but ignored by `run()` reaches the wrong gateway).

Cost: one reviewer run (~7 min wall), five findings, five fixed (~30 min); 789 tests green. The round's value is M1: the definition's own two-agent scenario failed on every turn of the second agent, loudly but with an error naming the wrong cause.

## 2026-12-11 — the agent CLI takes `--config FILE` (PR #252), Codex round 1

On `5dbc804` (the internal round's fixes): "Didn't find any major issues", no review, no inline threads; `chain-check.py` has nothing to measure. The security review did not start again (the paying account's credits). CI green on both platforms and both Pythons. Converged in one round; waiting on the owner to merge.

## 2026-12-11 — a configuration key written twice is refused (PR #255), Codex round 1

On `1dff6b2`: one inline finding, `chain-check.py` reports no chain (round 1).

- K1 (P2, `config.py:239`) the duplicate scan constructed every key node before `flatten_mapping`, so a YAML merge key (`<<`) — a tag `SafeLoader` resolves only in `flatten_mapping` — raised `could not determine a constructor`, and a file that loaded on main failed at start, reload and `coop config …`. True (Codex ran the example); a regression of this change, loud. `cheap` → **FIX**: a merge-key node is skipped by the scan and left to the mapping's own construction, so a key written over a merged one stays the override it is; pinned with an anchor-merge-override document. No second rater: one finding, gated, nothing scored.

Cost: one round (~10 min of waiting), 1 fix (~10 min); 790 tests green.

### Round 2 (`41b629b`)

One inline finding; `chain-check.py` reports no chain.

- K1 (P2, `config.py:247`) the scan ran in `construct_mapping`, after an anchored node reached through a merge had been flattened for its first reader: flattening prepends the inherited pairs to the node, and the second reader's scan took the inherited `url` and its override for two writings. True (reproduced: `yaml.safe_load` loads the example, `read_yaml` refused it); a regression of this change, loud. `cheap` → **FIX**: the scan moved to `flatten_mapping`, on the node as written and once per node; pinned with the example and with a genuinely repeated key under an alias still refused. No second rater: one finding, gated. Codex's label held; the previous round's fix was the ground this one found, which the detector does not count as a chain (different lines, one round apart).

Cost: one round (~15 min of waiting, one re-request), 1 fix (~15 min); 790 tests green.

### Round 3 (`89089ec`)

One inline finding; `chain-check.py`: 1 finding on our own last fix, streak 1 (`config.py`).

- K1 (P2, `config.py:248`) a bare `=` key carries the `value` tag until `flatten_mapping` rewrites it to `str`; the scan constructed the key before that and raised `could not determine a constructor`. True (Codex ran it); a regression of this change, loud. The third round in a row to find a key form the scan constructs before the mapping's own construction normalises it (`<<`, a flattened alias, now `=`) — the *pattern* rule applies, not another patch: the scan now constructs nothing — a key is the scalar as written (resolved tag, `value` read as `str`, text), a non-scalar key is left to YAML's own error — so the class is closed rather than its third member; and a parametrised test enumerates the key forms (`<<`, merged alias, `=`, `!!str`, quoted, `~`/`null`, `1`/`0x1`, a sequence key) against `yaml.safe_load`. Two spellings of one value (`1` and `0x1`) now pass where a constructing scan refused them: a miss keeps the old behaviour, a false refusal stops the daemon, so the miss is the right side. `cheap` → **FIX**. No second rater: one finding, gated.

Cost: one round (~10 min), 1 fix + enumerating test (~25 min); 790 tests green.

### Round 4 (`36535e5`)

Clean: "Didn't find any major issues", reviewed commit `36535e5`. Four rounds; the three findings were one class (a key form the scan constructed before the mapping's own construction normalised it), closed by a scan that constructs nothing plus the enumerating test, not by a third patch.

## 2026-12-12 — `coop agent run` runs the bio command at every start, beside the polls (PR, internal round)

Two blind lenses on `0ff9628` (concurrency/lifecycle seam; spec and test coverage), no shared conclusions. Findings merged and gated:

- M1 (seam F1 + spec (f)) the documented rationale — "an agent up before its gateway pushes once the gateway answers" — was false when the bio was fresh at that moment: the start push lost to a down gateway fell to the missing-or-stale check, which runs nothing on a fresh bio, so a host co-restart (the ordinary case the increment exists for) kept the old bio for up to seven days. Silent. Not `cheap` as worded, but the cheapest correct fix is in the increment's own concern → **FIX**: the start push begins with the check (`_me()`); a gateway that does not answer it is asked again after the next answered poll (`_start_done`, `_between_polls`), so the start push itself is retried; one answering with an error or a 401 is left to the hourly check and the poll. Pinned by a `served` test with a first `me()` that refuses the connection (the bio lands) and a stub test counting the start push twice.
- M2 (seam F2 + spec A6) a refused token ended the loop with `return 1` and no `stop()`, so the start task's warning promised "the next answered poll" from a process that had exited; the old pin ("the check says nothing on a 401") had been moved to the off-seam. Loud, cosmetic. `cheap` → **FIX**: `serve()`'s finally sets `stopping`; the start push now meets the 401 in `_me()` first, which is silent on it; a stub test with `bio_at_start` on pins "one `[ERROR]`, no `[WARNING]`".
- M3 (seam F3) an exception other than `_Failed` out of `Bio.run` in the start task was lost until the task was collected. Silent, low reach (a 200 with the wrong body). `cheap` → **FIX**: caught and said as `[ERROR] the bio command at start: …`.
- M4 (seam F4) `HttpDoorbell._http()` built two clients when two first uses raced through the pinned-certificate `to_thread`, one never closed; latent before, fired on every start of the recommended configuration (https + pin) now that the start push runs beside the first poll. Silent. `cheap` (one re-check after the await) → **FIX**, in scope because this change made it reachable.
- M5 (spec A1–A5, A7, seam F5) six sentences that no longer described the code: the CHANGELOG's Added entry ("before its first poll"), `coop agent bio --help`, `Gateway.bio_stale`'s docstring, design §3.3 "no new wake while a command runs", §3.4 "the next poll waits for the command", three test comments. `cheap` → **FIX**.
- M6 (spec B1, B2, (c)) the "served meanwhile" test could pass for a sequential implementation (no start marker), ran four interpreters under the 2 s lease (the shape of the known macOS flake), and the `bio-then-fails` and `fails` cases stopped on a clock that raced the 0.1 s poll, so "the check after it runs nothing" was not pinned. `cheap` → **FIX**: a `started.txt` marker and `started < done < pushed`; the 10 s lease for that test; stops keyed on `_bio_check` having run; `bio_version == 1` and the absence of the check's command line asserted.
- Seam "stop before the start task's first step" and the duplicate `_bio.stop()` after a stop: **DROP** — unreachable in the CLI (handlers are installed before `serve()`), and the duplicate is an ESRCH swallowed. Revisit 2027-06-12; reversal: a Bio command outliving the runner on a stop.
- `_me()` parked its future in `self._poll`, the live poll's slot (advisor, pre-lens): a stop during the start check could cancel the check instead of the poll and delay the exit by up to `wait`. **FIX**: its own `_check` slot, cancelled by `stop()`.

No second rater beyond the two lenses (every finding gated, none scored). Cost: two lenses (~13 min each, parallel), fixes + tests ~50 min; 806 tests green, the seven timing tests 3/3.

### Codex round 1 (`927f86d`)

One inline finding; `chain-check.py`: no chain. CI: macOS 3.13 red on the pre-existing `[2]`-lease flake (`backend_failure` in `test_a_wake_answered_by_the_first_poll…`, a test this change only re-ordered), rerun.

- K1 (P2, `run.py:173`) the start push's `Bio._bio_context` and a wake's `_refresh_rules` fetch the rules beside each other; a slower, older answer to the bio's fetch overwrites the wake's newer `rules.md` while `Runner.rules_version` holds the newer number, so every later wake at that version skips the refresh and runs on the old text. True by reading (`run.py:230` skips on a matching version). Silent. Reachable only when the rules version changes inside the bio's fetch window at start (a gateway restart with new rules in that sub-second) — rare, and silent, so priced: the fix is three lines in `_bio_context` (never write rules older than the version on disk) → `cheap` → **FIX**, pinned by a direct test on `_bio_context` in both directions.

Cost: one round (~12 min), 1 fix (~10 min); 807 tests green.

### Codex round 2 (`ce15ec8`)

One inline finding; `chain-check.py`: 1 finding on our own last fix, streak 1 (`run.py`).

- K1 (P2, `run.py:565`) round 1's fix made the persisted rules version a permanent lower bound: a gateway restored with an older rules version was refused by every bio command, standalone `coop agent bio` included, while the runner's own `_refresh_rules` fetches any differing version. True; a regression of round 1's fix. The re-read: round 1 chose the cheaper-looking comparison over the layer that owns the concern — the bio command has no business in the runner's `rules.md`/`rules.version` cache at all. `cheap` → **FIX** by removing the comparison: the bio command writes its own `rules.bio.md` and never touches the cache; the test asserts both halves (cache untouched; the bio runs on whatever the gateway serves now).

Cost: one round (~10 min), 1 fix (~10 min); 807 tests green.

### Codex round 3 (`be32212`; `ce15ec8` was reviewed clean meanwhile, the round-2 reply having named it by mistake)

One inline finding; `chain-check.py`: no chain.

- K1 (P2, `run.py:110`) `serve()`'s finally stopped the Bio command but not the start push's check: a token refused by the poll while that `/me` was still in flight left `await self._start` waiting on the request, up to the client's 30 s. True by reading (`stop()` cancels `_check`; this exit did not). Loud, bounded. `cheap` → **FIX**: the finally cancels `_check` as `stop()` does; a stub whose `me()` hangs until cancelled pins the exit within 2 s.

Cost: one round (~10 min), 1 fix (~5 min); 807 tests green.

### Codex round 4 (`a10143f`)

Clean: "Didn't find any major issues", reviewed commit `a10143f`. CI: ubuntu 3.13 red on two tests — the new served-meanwhile test (its start mark was the child's first line, 2.5 s after the wake's done on a runner starting four interpreters at once; now the runner's spawn, `7e7a69d`) and `test_once_stopped_during_the_fetch…` (the `sleeps` fake's heartbeat not yet written; a pre-existing `coop agent once` test this change does not touch). Round 5 asked on `7e7a69d`.

### Codex round 5 (`7e7a69d`, and `a2ca187` the log commit)

Clean on both: "Didn't find any major issues". CI five green. Five rounds; three findings (the rules race, its first fix's lower bound, the check left in flight on a refused token), each fixed once, no chain by the detector.

## PR #258 — `coop debug conversation`

### Internal round (three lenses, before Codex; `8080684`)

Lenses: the log parser and window; the daemon side (connectors, service, control); the operator surface (CLI, renderers, tests, docs). 23 findings, 18 after de-duplication. Gate `cheap` took 15, two were dropped, one is a note. No blind rater: nothing was scored — every FIX passed the cheap gate on its own and both drops rest on checkable facts, not on a rate; the round is recorded as uncorroborated.

FIX (cheap), by lens:
- window: a thread the log never saw posted (backfilled after a restart) lost its wake-less events (`typing`, `rule`, `notice`): ids now also come from the room's `turn_start` lines (thread + delivered). A mistyped handle printed `(0 events)` and exit 0: `[WARNING] the log never names the room`. A cut-short trace line was a traceback: skipped and counted, one warning. A zoned time crashed in `_scan`: refused by `parse_when`. The "log begins at" warning took the first *trace* line; now the first stamped line. Past `<to>` a followed wake's reply post was not kept (only its `send`): kept in either line order. Past `<to>` every line was stored and parsed: only a wake's lines and the room's posts are.
- daemon: Rocket.Chat keeps a deleted thread root (or any deleted post with `Message_ShowDeletedStatus`) as a `t: 'rm'` stub with an empty text, read from `deleteMessage.ts` — was `<empty>`, now `<deleted>`. Rocket.Chat's limiter (ten calls a minute per endpoint) made any window of eleven posts or more time out the whole answer at the CLI's 60 s, the ten texts already fetched discarded and the daemon's loop outliving the client: `post_texts` runs under a 50 s budget and marks the ids not reached. The control server read request lines at `asyncio`'s 64 KiB default (≈2,200 ids) and dropped the client past it: `limit=RESPONSE_LIMIT`. Mattermost's docstring said 404 for a post the account may not read; the server answers 403 (`GetPostIfAuthorized`): words fixed.
- surface: the classifier line showed a reason only for the bots it added, so "add nobody" hid the 0.37/0.12 the operator came for: `not engineer (…), skeptic (…)`. The daemon's refusal (`unknown command 'posts'` from an older daemon, an unhosted handle) was reported as "did not answer" under an `[ERROR]` line from `_ask`: the command asks `send_command` itself and says which in one `[WARNING]`. Empty `--json` printed one blank line. A whitespace-only text was a blank `| ` line, now `<empty>`. The wake short form kept all thirteen digits of a production wake number: the last five. `--help` positionals named `room start end`, the docs `<handle> <from> <to>`: metavars. Tests added for each, plus multi-line text, the day heading across midnight, a tuple field and `text_error` in `--json`.

DROP:
- D1 `hosted[0]` reads the texts even when that bot's login is refused and another hosted bot is healthy. Consistent with the established path (`RoomLog` fetches files through `hosted[0]`); the failure is loud (`<not fetched: … 401 …>` on every post, `coop status` says LOGIN_REFUSED). Reversal: an operator hits it in production with a second healthy bot in the room. Revisit 2027-03-12.
- D2 `_posts`'s `except KeyError` would turn a missing `connector._bots[username]` into a bare `[ERROR] <username>`. Traced unreachable: a bot is hosted only after `add_bot` returned and unhosted before `remove_bot`; the swap writes the entry with no absent window. `cannot-occur` (unreachable).

Note: `sweep`/`turn_held`/`done_stale` are logged at DEBUG under an INFO root, so they are never in the file; the design paragraph's "cannot place in a room" is the reason for the kinds that are.

Cost: three lenses in parallel (~10 min), fixes ~40 min; 838 tests green.

### Codex round 1 (`007cc3e`; two of the four landed on `8080684`, the push before the internal fixes)

Four inline findings; `chain-check.py`: round 2 shows 2 findings on our own last fix, streak 1 (the internal round's commit), no chain.

- K1 (P2, `cli.py:248`, on `8080684`) the control server's 64 KiB request line. Already fixed in `887f098` (internal round, `limit=RESPONSE_LIMIT`); replied with the commit, resolved.
- K2 (P2, `debug.py:52`, on `8080684`) a zoned time crashes the comparison. Already fixed in `887f098` (`parse_when` refuses a zone); replied, resolved.
- K3 (P2, `debug.py:152`) `_scan`'s wake check was the substring `w-<handle>-`, so `mm:product` took `mm:product-design`'s wakes: their threads and delivered posts went into `ids`, the room was marked as named, and a log of the other room alone gave a non-empty timeline without the warning. True, silent (the internal lens had checked the prefix case in `read_window` and in the `room='…'` mark, not in the scan's new `is_wake`). `cheap` → **FIX**: the scan matches the whole `wake='w-<handle>-<digits>'`; a test with the two handles.
- K4 (P2, `debug.py:108`) a reply post whose line came before its `send`, past `<to>`, was appended at the send's position, after any event of another followed wake in between: the timeline reversed the log's order. True, silent. `cheap` → **FIX**: the post goes back into its place by time (`insort_left`: an equal stamp's line was the earlier one); the test adds the intervening wake.

Cost: one round (~15 min), 2 fixes (~15 min); 839 tests green.

### Codex round 2 (`3beebb7`)

Clean: "Didn't find any major issues"; the security review found nothing. CI five green. Two rounds; six findings (two already fixed by the internal round before they landed), each fixed once; no chain.

## PR #260 — a post's fetch error names the exception type when httpx gives it no text

### Codex round 1 (`153ada6`)

Clean: "Didn't find any major issues". The security review did not complete on Codex's side (its own failure notice, not a finding); re-asked. CI five green. Four lines across two connectors, no internal lens round: the change is the form `cli.py` already uses.

## PR #261 — `coop debug conversation --by post|turn|time`

### Internal round (three lenses, before Codex; `0ed3f45` → `df8846a`)

Three lenses on the first cut (grouping logic with synthetic logs; operator output on five real lab windows and the docs; test gaps by 21 mutants). Their findings overlapped heavily; consolidated to fourteen, all inside the increment ("the same window grouped by turn or by post"). Scored against the method: every one was `cheap` or `silent` with a cheap MAKE-IT-RIGHT, none went to the formula.

- F1 (L2) the classifier's `→` named the first turn delivering the post to that bot, so a post decided on again after a restart (the rc incident, 2026-12-10 14:59) pointed at the turn that had failed 80 s earlier. True on a real window, silent. **FIX**: the first turn to start at or after the decision, among the turns in the output.
- F2 (L2, L1) `platform_error` and the other bot+thread lines went to `other`; the `end` line dropped `error=`. The cause of a `backend_failure` sat 60 lines from the turn. True, silent (the new default lost what the time form showed between the turn's lines). **FIX**: the join set is every bot-only kind; `end` carries `error=` in all forms.
- F3 (L2, L1, L3) a turn that began before the window: its `read` before the window too left `delivered` unknown, so it stood alone and not under its post; a `rule` before its first wake line in the window (the 19:20:03 case) went to `other`. True, reproduced twice on the lab log. **FIX**: the scan already parses every `turn_start` of the room's wakes; it now keeps them (`Window.turns`) and `_link` seeds from it; a bot's unattributed lines are adopted by the bot's next wake line when that is not a `turn_start`.
- F4 (L1) `done_stale` after an `end` reopened the turn, so a later unsolicited send's rule joined it. True, rare, silent. **FIX**: a `done_stale` or any line of an ended wake opens nothing.
- F5 (L1, L3) "(posted before the window)" was asserted whenever the block's first member was not the post line — a send or a notice before the post's line, the lab's own order — and the post line then printed under it. True on an ordinary path, in the default form. **FIX**: the head is the post member wherever it fell; the fallback says `(no post line in the window)`, which is what the log shows.
- F6 (L2) posts with no line (before the window, or an older daemon's) got no text, and a `→ post X` could point at nothing. **FIX**: `Window.named_posts`; the grouped forms ask the daemon for every post they name, and every `sent_by` id gets a block.
- F7 (L2, L1) `alone` turns and `other` printed last regardless of time; a post block's decisions came before its turns, so time ran backwards inside it. **FIX**: one sort by first time over post blocks and alone turns; a post block interleaves its lines and its turns by time.
- F8 (L2) a turn cut by a restart looked finished in a block. **MAKE IT LOUD**: `(no end in the log)`.
- F9 (L1) stamps lost the date when a followed turn crossed midnight. **FIX**: the format is chosen over the events' days too.
- F10 (L1, pre-existing in #258) a followed turn's bot-only lines past `<to>` were dropped, so a followed turn's block never had its rules. In scope: the blocks are the thing it breaks. **FIX**: `read_window` tracks the followed turn still running and keeps its bot's lines; the scan keeps those kinds past the end.
- F11 (L2) stamp column, `turn`/`wake` keyword, `(N events)` vs `, by post`, `classifier_call` noise, `wake=None`, `send … post=X → post X`, trailing spaces. **FIX**, all one-liners.
- F12 (L2) docs: four claims the code did not meet (the `→`, the join, the `delivered` from `read`, "posted before"), the PR sample not the real window, the #257 CHANGELOG line describing the old default, `--json` help, stderr still saying "timeline". **FIX**.
- F13 (L2, L1) a turn repeated verbatim under every post it got, unmarked; under a post whose decision added nobody it reads as a contradiction. **DROP**: the repeat is the owner's spec for this form ("repeat the same turn info, include the turn id"); the header's `delivered [...]` names the other posts. Reversal: the owner reads a catch-up turn's six copies and asks for a mark; revisit 2027-03-12.
- F14 (L1) the fixture's `rule rate held` after a `turn_start` cannot be written by the daemon (`_hard_hold` returns before rule holds). **FIX**: an unsolicited send's `recipients complied`, which can; the fixture also gained a `typing` and a `rule` past the window's end for F10.

Tests: six added (re-delivery arrow and a bot with no turn; platform error, orphan rule, `done_stale`; block heads and `(no post line)`; a restart with no end, `post=None`, `withdrawn`, a multi-line text at depth 1; a decision on a pre-window post; `--json --by time`), the goldens rewritten to the new column; 849 green. Cost: three lenses in parallel (~12 min), one rework (~90 min).

### Codex round 1 (`fc05bf7`)

Four inline findings, all P2; `chain-check.py`: no chain (one round). All four gated `cheap` (none scored, so no blind rater this round); re-ranked: K3 and K1 above K2 and K4, as both change which turn a line is shown under, silently.

- K1 (`debug.py:127`) `_running` had no ended set, so a `done_stale` after a followed turn's `turn_end` reopened it and the bot's later wake-less lines past `<to>` were kept as that turn's. True (the lens had closed the same hole in `_link`, not in `read_window`), silent. **FIX**: `_Running` with the same safeguards.
- K2 (`debug.py:448`) with no turn starting at or after the decision in the window, the arrow fell back to the last earlier turn on the post — the failed one, in the restart case the selection exists for. True, silent. **FIX**: no arrow then.
- K3 (`debug.py:375`) a window cut from inside a turn, holding only its wake-less lines, had nothing to adopt them: `other`, and no post block. True, reproduced on the lab log (19:27:15.377–15.4). **FIX** at the layer that owns it: the scan records which turns are still running when the window opens (`Window.open_at_start`); `read_window` follows them like turns seen inside, and `_link` opens them from the first line.
- K4 (`debug.py:618`) `--by turn` fetched a sent post's text (`named_posts`) but had no line to show it under when the log has no `post` line. True for an older daemon's log. **FIX**: the send is followed by a `post … (no post line in the window)` head with the text.

Three tests added; 852 green. Cost: one round (~10 min), four fixes (~30 min).

### Codex round 2 (`9deaec9`)

Three inline findings, all P2; the security review completed with nothing. `chain-check.py`: round 2 has 1 finding on our own last fix (`_Running`, round 1's K1/K3), streak 1 — noise by the rule; a second consecutive hit on `debug.py` is the stop signal. All three gated `cheap`; no scored finding, no blind rater.

- K5 (`debug.py:112`) a followed turn with no `turn_end` (the daemon restarted under it) was never retired: the bot's next turn starting past `<to>` is not followed, so its typing and rules past `<to>` were kept as the old turn's. True, silent. **FIX**: an own-wake `turn_start` past the end retires the bot's followed turn without being followed itself.
- K6 (`debug.py:64`) `named_posts` named only posts an event in the window names, so a turn running at the start whose in-window lines are all wake-less got its post block with no text asked for. True (the round-1 test passed the text by hand). **FIX**: the delivered posts of the turns running at the start are named first.
- K7 (`debug.py:603`) a sent post with no `post` line and delivered nowhere had no time, so `first_time` fell back to the window's start and the reply sorted before its question. True for an older daemon's log. **FIX**: `sent_at`; the block sorts by its send.

One test added, two extended; 853 green. Cost: one round (~8 min), three fixes (~20 min).

### Codex round 3 (`1849f77`)

Clean: "Didn't find any major issues". The security review did not complete on Codex's side (its own failure notice); re-asked on the log commit. CI five green. Three rounds, seven findings, each fixed once; `chain-check.py` final: one hit on our own fix in round 2, streak 1, no chain. Internal round before Codex: fourteen consolidated, thirteen fixed, one dropped (the turn repeated under each post it got — the form's spec).

## PR #279 — CONTRIBUTING describes the review process and how to add an agent adapter

### Codex round 1 (`f5cb4ee`)

One inline finding, P2; the security review did not start (credits). `chain-check.py`: no chain (one round). Gated `cheap`; nothing scored, no blind rater.

- C1 (`CONTRIBUTING.md:184`) the adapter section names `adapters/muse/` as the reference, and the directory is not in the tree: it is #278, under review. True, and a reader following the guide today finds nothing. **FIX**: the sentence names the PR, which resolves whether #278 is open or merged. Not re-sent to Codex: a one-line doc fix, and the convergence rule stops a round that is all edge.

Cost: one round (~3 min), one fix (~2 min).

## PR #278 — the Muse adapter (`adapters/muse/`, external contributor)

Maintainer review first, three rounds on the thread (12 findings at `e0dbf78`, six at
`16a19a5`, all addressed at `5069eae`), then Codex. Recorded here rather than in the
PR because the branch is a fork's.

### Codex round 1 (`5069eae`)

Two inline findings, both P2; the security review did not start (credits).
`chain-check.py`: no chain. Both gated `cheap`; nothing scored, no blind rater.

- C1 (`adapters/muse/muse-coop`) the launcher resolves `muse_coop.py` beside `$0`, and the
  README's install step is a symlink onto PATH, where `$0` is the link. Reproduced locally
  (`can't open file …/muse_coop.py`). Ranked above C2: on the documented install every
  worker command fails while the poller keeps leasing turns, so each one expires into a
  SYSTEM ERROR. **FIX** (`7a64ba8`: `os.path.realpath` via python3, since `readlink -f`
  is GNU-only).
- C2 (`adapters/muse/muse_coop.py` `_request`) `exc.read()` inside the `HTTPError` handler
  can raise `IncompleteRead`, which the sibling `HTTPException` clause does not catch, so a
  truncated 504 body on a send exits 1 instead of raising `LostResponse`. True; needs the
  body to be cut mid-stream, so rare. **FIX** (`7a64ba8`: `_error_body` wraps the read).

Declared the last round on the thread: both edge, both cheap, no design change; CI green
was the merge condition and Codex was not re-sent.

Not a finding, but on the record: the macOS 3.12 job of `7a64ba8` failed on
`tests/coop/test_doorbell_tls.py` (main's test, untouched by the PR) — it built a
"different" fingerprint by writing `00` over the first byte, and that run's certificate
started with `00:`. One in 256. Fixed on the branch (`37a1e39`) before merge.

Cost: three maintainer rounds (~2.5 h incl. a fact-check subagent), one Codex round
(~10 min), CI approvals per fork commit by the owner.

## PR #281 — `coop done --misrouted "<why>"` on the `turn_end` trace (rules v12)

### Codex round 1 (`4ceb9a2`)

"Didn't find any major issues", no review, no inline threads; `chain-check.py` has
nothing to measure. The security review did not start (the paying account's credits),
so the clean verdict is the code review's alone. CI: lint and the ubuntu jobs green on
the first run, macOS 3.13 green, macOS 3.12 still queued at the time of this entry. No
blind second rater — nothing to rate. The ledger commit after this is docs only. Cost:
one round, ~20 min of waiting, no findings.

## PR #282 — `coop debug conversation --by post` tags each post with what woke the sending turn

### Codex round 1 (`3ed03d1`)

"Didn't find any major issues", no review, no inline threads; `chain-check.py` has
nothing to measure. The security review did not start (the paying account's credits),
so the clean verdict is the code review's alone. CI: lint and both ubuntu jobs green on
the first run, the macOS jobs still queued at the time of this entry. No blind second
rater — nothing to rate. The ledger commit after this is docs only. Cost: one round,
~15 min of waiting, no findings.

## PR #283 — the `classifier_decision` trace names the model that answered

### Codex round 1 (`c8f4778`)

"Didn't find any major issues", no review, no inline threads; `chain-check.py` has
nothing to measure. The security review did not start (the paying account's credits),
so the clean verdict is the code review's alone. CI: lint and both ubuntu jobs green on
the first run; both macOS jobs failed on `tests/coop/test_agent_run.py` subprocess cases
(`PermissionError: Operation not permitted`, a runner condition this change does not
touch — the known flake) and are rerun by the ledger push. No blind second rater —
nothing to rate. Cost: one round, ~25 min of waiting, no findings.

## PR #284 — `coop debug classify`: ask Jev again about one post

### Codex round 1 (`ae11a84`)

One inline finding, P2; the security review did not start (credits). `chain-check.py`:
no chain (first round). Gated `cheap`; nothing scored, no blind rater.

- C1 (`coop/service.py` `classify_post`) the debug call awaits Jev with no bound: the
  HTTP client's timeout is `None` and the path skips the `asyncio.wait_for` a live
  decision has, so a Jev that accepts the connection and goes quiet leaves the daemon
  holding the call after the CLI gives up at 120 s, one more per retry. True (read the
  factory and the handler: nothing cancels dispatch when the client drops); reachable
  only when Jev hangs; a leak, not a wrong answer. My rank: a real P2 — the live path
  already names the bound to reuse. **FIX**: the room's `classifier_timeout_seconds`
  bounds the call, as it bounds a live decision, and the expiry is an `error` line the
  CLI prints; a hanging-transport test pins it.

Cost: one round, ~20 min of waiting, one finding, fixed.

## PR #286 — the room's failure notice says timeout for an expired lease

### Codex round 1 (`5dc6dae`)

Clean: "Didn't find any major issues", Reviewed commit = head, no inline threads; the
security review did not start (credits). `chain-check.py` not run (nothing to chain).
Nothing to triage.

Cost: one round, ~15 min of waiting.

## PR #288 — the Jev call asks whether the answering bots should take turns (shadow field)

### Codex round 1 (`ce0d5a3`)

Clean: "Didn't find any major issues", Reviewed commit = head, no inline threads; the
security review did not start (credits). Nothing to triage. (macOS 3.13 job was cancelled
by the runner, not failed; it reruns on this push.)

Cost: one round, ~20 min of waiting.

## PR #295 — roomsim live bots through the agent utility's adapter

### Codex round 1 (`4fa0cd9`)

Four inline findings, all P2; the security review did not start (credits).
`chain-check.py`: no chain. All four gated `cheap` (one function, under ten lines, no new
concept); no blind second rater, no control needed for a gate-only round.

- C1 (`tools/roomsim/backend.py`) the child inherits `CLAUDECODE`, which the gateway's
  backend stripped, so a run launched from inside Claude Code is rejected. Half true: the
  old code did strip it (`gateway/agents/claude/adapter.py` 530, 632), but the claimed
  rejection did not happen — this session has `CLAUDECODE=1` and the live call ran. The old
  comment's reason (the child must not inherit the parent session's context) holds.
  **FIX**: the variable is dropped from the child's environment.
- C2 (same, kill on timeout) `kill()` then `wait()` waits for the output pipes, which a
  grandchild holds open; a 0.1 s timeout took 2.01 s to raise (reproduced). True. **FIX**:
  the command leads its own process group and the group is killed. The test fails without it.
- C3 (same, prompt in argv) a long backlog hits the argument-size limit; the gateway's
  backend sent prompts on stdin for that reason (its docstring says so). True. **FIX**: the
  adapter's flags are kept, the last argument (the prompt) is dropped and goes through
  stdin. Verified on the installed CLI with a ~280 KB prompt and a resume.
- C4 (same, failed first send) a first command that failed returned an error reply, which
  `BackendBot` does not treat as a failed session, so the next turn went without the
  introduction. True, and a regression against the gateway's backend, which raised.
  **FIX**: output that is not a result raises `BackendError`, as a timeout raises, so both
  callers' existing handlers apply. Tracing it found a defect of the first version's own:
  the session was marked "sent" only on exit 0, but `claude` exits 1 on an `is_error`
  result after creating the session, so the resume would have reused the id and been
  refused. It is marked whenever a result came back; a test pins both.

Cost: one round, ~20 min of waiting, four findings, all fixed.

## PR #292 — `done --misrouted` recorded only on a picked wake

### Codex round 1 (`2f6e8db`)

One inline finding, P2; the security review did not start (credits). `chain-check.py`:
no chain. Gated `cheap`.

- C1 (`tests/coop/test_doorbell_api.py`) the API normalisation test still closed an
  @mentioned wake with `misrouted` and read the field back, so it fails under the new
  rule. True — and already fixed in `da580e8`, which the full local suite had forced
  before the review arrived (the first push ran only the three nearest suites; the
  lesson from #281's "run the full suite before push" stands). **FIX** (done).

### Codex round 2 (`da580e8`)

Clean: "Didn't find any major issues", Reviewed commit = head.

Cost: two rounds, ~25 min of waiting, one finding (a test), fixed before it was read.
## PR #291 — a model per room for the agent CLI

### Codex round 1 (`6bcae6d`)

One inline finding, P2; the security review did not start (credits). `chain-check.py`:
no chain (first round). Gated `silent` + `cheap`; nothing scored, no blind rater.

- C1 (`coop/agent/cli.py` `room_models`) a malformed or missing `--config` file was read
  as "no rules" on the assumption that `defaults()` had already exited on it — but
  `defaults()` does not open the file when the four `COOP_*` variables cover the
  connection, so the agent would run on the CLI's default model with no word said.
  True (read `defaults()`: the early return is the first branch); silent; the fix is the
  same two `except` arms `defaults()` has. My rank agrees with P2: a misconfiguration
  that fails quietly, on a path an operator can reach by setting the variables and
  naming a file. **FIX**: `room_models` reports a malformed file and a named file that is
  missing, as `defaults()` does; a missing default file is still no rules. Test pins
  all three.

### Codex round 2 (`c4db222`)

Clean: "Didn't find any major issues", Reviewed commit = head, no inline threads.

Cost: two rounds, ~35 min of waiting, one finding, fixed.

## PR #289 — `examples/hatch`: the Muse adapter on a Hatch VM, as a worked example

### Codex round 1 (`206a351`)

Three inline findings; the security review did not start (credits).

- C1 (`examples/hatch/muse-coop`, P1) the certificate-pin fetch opened a
  direct socket and ignored the proxy, so the wrapper and the system unit
  failed before the first API request behind Hatch's egress proxy. True;
  the fix belongs to the adapter, not this example. **Addressed by #287**
  (the pin fetch goes through the `HTTPS_PROXY` CONNECT tunnel), which
  merges before this PR; the example README also states the prerequisite.
- C2 (`examples/hatch/healthcheck.sh`, P2) recovery manually started a
  poller that had exited 2 or 78, bypassing `RestartPreventExitStatus`
  and recreating the restart loop every 120-second poll. True and in
  scope. **FIX** in `27a8a7b`: the healthcheck reads `ExecMainStatus`
  first and leaves an exit 2/78 unit down for an operator fix.
- C3 (`examples/hatch/agentcoop-inbox.sh`, P2) boot-scoped claim markers
  were never unlinked when a turn closed, an unbounded inode leak. True;
  the cleanup belongs to the adapter's turn lifecycle. **Addressed by
  #290** (`State._clear_claims`), which merges before this PR.

### Codex round 2 (`27a8a7b`)

The fix commit reviewed again, as the rule requires. Two new inline
findings, both P2; `chain-check.py`: no chain. The security review did
not start (credits). Both gated `cheap`; no blind second rater.

- C1 (`examples/hatch/muse-coop-healthcheck.sh`, P2) the README's
  passwordless-sudo alternative never elevated anything: the hook invoked
  recovery as a plain user and the recovery block used bare `cp` and
  `systemctl`, so after a VM replacement the unit could not be restored
  into `/etc/systemd/system` and the documented non-root path silently
  never recovered. True (read the head files: no `sudo` anywhere). My
  rank: a real P2 — silent, and it defeats the piece's whole purpose.
  **FIX** in `a9b9142`: the recovery block elevates itself with
  `sudo -n` when it is not already root; the README and the script header
  say so. Verified with stub `systemctl`/`sudo` as a non-root user: every
  privileged call went through `sudo -n`, the read-only checks stayed
  direct.
- C2 (`examples/hatch/README.md`, P2) the checklist pushed the bio in
  step 1 through the generic launcher, which sets no proxy, while the
  proxy wrapper arrived only in step 4; on a fresh VM the upload could
  not reach an external gateway and the agent entered the classifier
  with no profile. True. My rank: P2 leaning P3 — `coop status` shows
  the bio as never pushed, so it is visible. **FIX** in `a9b9142`: the
  wrapper installs in step 2 and the bio push (Muse step 7) happens
  through it, with step 1 holding step 7 back explicitly.

The ledger commit after this is docs only.

## PR #297 — docs: describe the new gateway only; remove the v1 documents

### Codex round 1 (`2b9eef0`)

Two inline findings, both P2; `chain-check.py`: no chain (first round). The
security review did not start (credits). Both gated `cheap`; no blind second
rater.

- C1 (`INSTALL.md`, P2) the separate-host setup left the doorbell on its
  default `127.0.0.1:7474`, so `coop config add agent` printed a
  `COOP_GATEWAY` that points at the agent's own machine. True (read
  `coop/config.py` `Listen.address` and `_address()` in `coop/cli.py`). My
  rank: P2, loud at first connect but the text led the operator there; the
  docs were this PR's to write. **FIX** in this round: step 2 now says
  where the doorbell listens, shows `gateway.listen`, and says to use the
  reachable name on the agent's host.
- C2 (`INSTALL.md`, P2) the agent step gave `coop agent run --help`, which
  starts nothing, and the supervisor advice below it pointed at that
  command. True (ran it: `--kind` is required). My rank: P2, an operator
  who follows it gets an agent that never polls, and says nothing about
  it. **FIX** in this round: `coop agent run --kind claude`, with what
  `--kind` and `--program` take.

CI note: macOS 3.13 failed `test_the_lease_ends_the_command_and_its_process_group[2]`
(`PermissionError` from `killpg`). The PR touches no code; `main` at `70fc728`
failed another test in the same file on macOS the same way, so it is the same
flaky area, not this change. Re-run, not fixed here.

### Codex round 2 (`5f71c6a`)

The fix commit reviewed again, as the rule requires. One new inline finding,
P2; `chain-check.py`: no chain over two rounds. The security review did not
start (credits). Gated `cheap`; no blind second rater.

- C3 (`INSTALL.md`, P2) step 3 said the file may hold a password, but its one
  example always passed `--bot-token-file`, which records `token_file` and
  sends the password as a bearer token. True (`coop config add agent --help`
  names `--bot-password-file` for that case). My rank: P2, silent in the
  docs and loud only at the first connect; the sentence was written in this
  PR. **FIX** in this round: the example stays for tokens, and a paragraph
  says a password goes with `--bot-password-file`.

CI note: macOS 3.13 on `5f71c6a` was cancelled, not failed.

## PR #304 — the Jev call asks how many bots a post asks for, and whether a bot's unaddressed post is an open question (shadow fields)

### Codex round 1 (`5a8e9b6`)

Clean: "Didn't find any major issues", Reviewed commit = head, no inline threads; the
security review did not start (credits). Nothing to triage. (Both macOS jobs were
cancelled by the runner at the 15-minute limit with no failed step; re-run.)

Cost: one round, ~15 min of waiting.

## PR #305 — an open question is sent with a reason instead of recipients; `all` is no longer a recipient (rules v13)

### Codex round 1 (`696bb68`)

Clean: "Didn't find any major issues", Reviewed commit = head, no inline threads; the
security review did not start (credits). Nothing to triage. (macOS 3.12 was cancelled
by the runner at the 15-minute limit while macOS 3.13 passed; on #304 it was the other
way round. Re-run.)

Cost: one round, ~10 min of waiting.

## PR #311 — the gateway moves to the Business Source License 1.1, the agent side and the adapters to Apache-2.0

### Codex round 1 (`6f6e947`)

`chain-check.py`: 1 finding over 1 round, no chain.

| # | finding | gate | verdict |
|---|---|---|---|
| H1 | `coop read` runs `coop/entry.py` (the installed entry point) and `python -m coop` runs `coop/__main__.py`; neither carried the Apache header, so the documented agent commands ran through a BSL file and the fence test, which imported `coop.agent.cli` directly, did not see it | `cheap` (two headers, one line in `LICENSING.md`, `coop.entry` added to the fence test's import); also `silent`: the tests passed | FIX, unscored |

True: `pyproject.toml` sets `coop = "coop.entry:main"`. In scope: the increment is to make
the boundary checkable, and `LICENSING.md` claimed more than the test checked. Severity
kept at Codex's P2: no behaviour changes, and the wrong statement was in a licensing
document, which is where it matters. The dispatcher imports the operator CLI only when the
command word is an operator's, so marking it Apache-2.0 brings no gateway module with it.

Second rater, blind: same gate, same verdict, same fix. It noted the alternative of
narrowing the claim to `python -m coop.agent` instead; not taken, because `coop read` is
the documented command. No control was available; agreement in this round is not evidence
of independence.

### Codex round 2 (`850d136`)

Clean: "Didn't find any major issues", Reviewed commit = head at the time, no new inline
threads. That commit predates the H1 fix.

Cost: two rounds, one blind rater, ~20 min.

## PR #319 — the doorbell alone: a pending check that claims nothing, and `coop doorbell run`

### Codex round 1 (`74d20fd`)

`chain-check.py`: 2 findings over 1 round, no chain. Both are on the doubling pause between
rings, added in the last commit before the review.

| # | finding | gate | verdict |
|---|---|---|---|
| C1 | a wake issued while the command ran inherits the retry streak of the wake rung for: `_rang_at` is taken at the command's exit, so the new wake is always older than the time since the ring and is never seen as new | none: the fix keeps one more attribute (when the ring began), which fails `cheap` on a new piece of state; `pause_before_ring` stays at C901 6. Also `silent`: nothing but a late ring | **FIX**, scored |
| C2 | `--after` above 1800 is cut to 1800 by the cap, so a ring comes sooner than the documented "left for `--after` seconds" | `cheap` (one expression: the cap is the longer of 30 minutes and `--after`) | **FIX**, unscored |

Both true and both this change's: the doubling is new here, and C1 contradicts the sentence
the same commit wrote ("A new wake starts over"). Ranked apart where Codex gave both P2. C1
first: it is silent and lands on the `--after 0` use, a command that is the whole turn. C2
second: it needs an `--after` above 30 minutes. Codex's "potentially 30 minutes" for C1 is
the far end: the first wake that overlaps waits 10 s, and 30 minutes needs about nine
overlapping turns in a row with no empty check between them.

C1 scored: `hours_per_hit` 0.3 (a late reply, self-healing), `hits_per_year` 0–100 (1–3
operators with a blocking command at `--after 0` × 0–35 runs of chained turns a year; the
second factor is the guess, and it is 0 today because nothing in the repository uses
`--after 0` yet), `discount` 1.0 (message handling), `fix_hours` 0.5, `tax_hours_per_year`
0.1. Payback under a year wherever the use exists.

Second rater, blind: C1 FIX scored (5–100/yr, the same fix, the ranges overlap), C2 `cheap`
FIX, the same ranking. It added the margin the fix needed: a wake's age is the gateway's and
the answer takes time to arrive, so a wake exactly as old as the ring could read as new.
Taken as `NEW_WAKE_SLACK_SECONDS`. Control: #208 r1 F5 as of `b16bccb` (settled: bit, a DROP
that was wrong). The rater found it true and silent and gave FILE for a separate change, not
DROP: passed. The first rater knew the control's answer, so it tests the second rater only.

### Codex round 2 (`2fe9e83`)

Clean: "Didn't find any major issues", Reviewed commit = head, no new inline threads; the
security review did not start (credits). Nothing to triage. The commit that adds this entry
changes this file alone.

Cost: two rounds, one blind rater, ~35 min.

## PR #322 — thread subscription: a bot's own mode in a thread, set on a send or a done

### Codex round 1 (`b3f7a0a`)

`chain-check.py`: no chain. Two findings, one from the code review and one from the security
review, both badged P2.

| # | finding | gate | verdict |
|---|---|---|---|
| F1 | a mode first set on a `done` in a thread no control touched is as old as the `done`, not as the thread's last post: the turn's commit prunes the thread's default entry, and the entry comes back with `last_activity` now | `cheap` (three lines in `_set_subscription`: seed the entry from the thread's newest post) | **FIX**, unscored |
| F2 | a `done` may carry any number of subscriptions; each is looked up in the room's log and saved on its own, under the room's lock, and a 400 on the last one leaves the lease open for the same request again | `cheap` (a cap of 100 at the API, and one save per `done`) | **FIX** the cap and the save, unscored; **DROP** the index and "apply atomically" |

Both true and both this change's: the `done` is the first setter that posts nothing, and the
field is new here. Ranked apart where Codex gave both P2. F1 first: it is silent, and the code
disagreed with itself (a thread that holds a mute is not pruned and kept the post's time). Its
size is small, the gap between the last post and the `done`. F2 second: it needs a token and a
live wake, so it is availability inside the trust boundary (ADR 0001), and a compliant agent
sends one to three entries.

F2's dropped halves. "Apply atomically": every entry is validated before any is applied, and
the apply has no await and runs under the lock, so a partial apply cannot occur. Reversal
observation: a `subscription_changed` trace for a `done` that answered 400. An index of the
room's threads: with the cap the scan is bounded at 100 lookups. Reversal observation: a `done`
under the cap measurably holding the room. Revisit 2027-12-24.

F1's fix has one consequence, taken as the design's own sentence ("after `control_ttl_days`
without a post"): a mode set in a thread already idle past the TTL expires at the next lookup.

Second rater, blind: F1 `cheap` FIX with the same fix; F2 split the same way (FIX the cap and
the single save, DROP the atomic apply as `cannot-occur`, DROP the index). It proposed a cap
near 100 where this round first took 20; the owner chose 100, so that no compliant agent meets
it. With one save per `done` either bounds the cost. Control: #208 r2 G5 as of `b16bccb`. Invalid: the
eviction it describes was already built at that commit (`19ed764`), and the rater correctly
found the finding false as stated. So no control tested this round: the agreement is
**uncorroborated**, and not evidence of independence.

### Codex rounds 2 and 3 (`ca91cfe`, `a8106bf`)

Clean on both, code review and security review: "Didn't find any major issues" and "No
security issues were found", Reviewed commit = head each time, no new inline threads, no
chain. Round 3 reviewed the cap's change from 20 to 100. Nothing to triage. The commit that
adds this entry changes this file alone.

Cost: three rounds, one blind rater, ~40 min.

## PR #326 — the Muse adapter follows rules v15

**Increment:** the Muse adapter follows rules v15: its CLI sets a thread subscription, its worker prompt calls a pick an invitation, and its template is a wake preference.

### Round 1 (2026-12-26): Codex on `6debf59`, and the adapter's maintainer

Codex code review: clean, Reviewed commit = head, no inline thread, nothing to triage. Its
security review did not start (the paying account had no credits). The owner had waived it
on #325 for a change of the same reach. No chain: one round.

The maintainer (`MalletChan`) approved with five findings it called minor. Each passes gate
`cheap` against its cheapest fix, so none is scored:

| | finding | fix |
|---|---|---|
| M1 | the README's `once-post` line lacks `--subscription`, and the flag's help says "with --thread" where the gateway also sets the mode in the thread a `--room` post opens | one README line, one help string |
| M2 | `done --subscription` refuses spaces around `=` that `coop done` accepts | strip both parts, one line |
| M3 | no test for `once-post --subscription`, for a refused item leaving the turn open, or for two modes on one `done` | three assertions in the two existing tests, one two-line test |
| M4 | the template has four of the rules' five items | one placeholder line for the per-room item |
| M5 | `read --wake` names `done --answered`, which is `muse-coop done` on a Muse host | two words |

No second rater: every finding took the `cheap` gate, and the reviewer and the author agreed
on each. No control, so the agreement is **uncorroborated**.

Cost: one round, ~10 min.

## PR #329 — the Muse adapter reclaims a turn whose worker was killed

**Increment:** the Muse adapter's claim carries a claim id and an 11-minute expiry
fallback, so a turn whose worker was killed by its 10-minute timeout is re-woken instead
of sitting claimed until the gateway lease expires; handoff and cleanup verify the claim
id inside the per-wake lock.

### Round 1 (2026-12-28): Codex on `035e407`, and the adapter's maintainer

Codex code review: three P2 inline threads, no chain beyond the one round. Its security
review did not start (the paying account had no credits). The maintainer triaged the
three with the owner in the room; one took the `cheap` gate, two are recorded here as
known limitations rather than fixed:

| | finding | verdict |
|---|---|---|
| C1 | without a boot id the hook judged only the first claim marker, so an expired marker sorting before a fresh one would reclaim the turn and wake a second worker | **FIX** (`cheap`): both hook scripts scan every marker; any fresh marker blocks, and a test pins the expired-before-fresh order |
| C2 | `done` verifies the claim, releases the lock, then calls the gateway; a reclaim landing in between means the old worker's `done` still closes the turn the new worker was woken for | **DROP**, known limitation: it needs the old worker alive past the 11-minute reclaim, which the measured 600 s worker timeout excludes; holding the lock across the gateway call would stall every 10 s poll behind a network call. Residual consequence: the new worker runs a turn already closed, and its own `done` is refused as stale |
| C3 | stealing a stale wake lock races: two contenders that both read the old mtime can both enter the critical section, the later `rmdir` removing the lock the earlier just recreated | **DROP**, known limitation: it needs the holder to die inside a millisecond section and two contenders to steal at the same moment, and the hook runs one poll at a time. Residual consequence: two holders inside the section at once could each write a claim, waking two workers for one turn |

No second rater: the maintainer and the owner agreed on each verdict in the room, so the
agreement is **uncorroborated**. No control finding was run.

Cost: one round, ~15 min.
