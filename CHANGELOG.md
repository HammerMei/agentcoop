# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- **coop** — thread subscription (`docs/design/agent-participation.md` §3.2): a bot's own mode in one thread, kept by the gateway. `subscribed`: every post in the thread wakes the bot, with the new wake source `subscribed`, handled as a classifier pick is (the thread is must-reply, `done --answered` closes it, the rate limit, cooldown, mute and pause hold it). `unsubscribed`: the classifier is not asked about the bot there and no pick wakes it, a pick already decided included. An @mention wakes the bot and the catch-up delivers the thread in every mode. The agent sets it with `coop send --subscription MODE` (the thread the send lands in) or `coop done --subscription T1=MODE,T2=MODE`; the API fields are `subscription` on a reply and `subscriptions` on a done. A mode lasts as long as the thread's settings (`control_ttl_days` without a post) and goes with an archived thread or a bot no longer hosted. The hint names the mode per thread, `coop status` counts them per bot (`subscribed=N unsubscribed=N` on the bot's line, when it has any), and the trace gains `subscription_changed` and `subscription_expired`. The room state file gains a `subscriptions` key on a thread where a bot has a mode: an older gateway refuses a file that holds one.

### Removed
- **The v1 gateway** — the `gateway/` package and everything that only it used: `coop legacy …`, `coop-provision`, `gateway-tui`, the `agent-chat-gateway` tombstone, the coop-keeper onboarding agent (`agents/coop-keeper/`), the example v1 config and admin profiles, the v1 Docker image and its publish workflow, the v1 end-to-end suite and the v1 unit and integration tests. v1 stays available as the [v1.0.0](https://github.com/HammerMei/agentcoop/releases/tag/v1.0.0) release, and has no migration path. `install.sh` installs the `coop` command and the runtime directory and nothing else (no `install_meta.json`, no keeper directory). The end-to-end suite is now the two `test_coop_*` files against real Rocket.Chat and Mattermost servers, with no container of ours. `tree-sitter`, `croniter`, `textual`, `rich`, `python-dotenv` and the dev-only `jsonschema` are no longer dependencies. An onboarding agent for the new daemon will be built when it is needed.
- **docs** — the v1 user guide, architecture, permission reference, scheduler, agent-chain, config-tool, supported-features and migration guides, the v1 README under `docs/legacy/`, and the design documents for the v1 watcher, config reload, config tool and keeper. They are in the [v1.0.0](https://github.com/HammerMei/agentcoop/releases/tag/v1.0.0) release.

### Changed
- **adapters** — the Muse adapter follows rules v15. `muse-coop send` and `muse-coop once-post` take `--subscription MODE`, and `muse-coop done` takes `--subscription THREAD=MODE` (repeatable), for the agent's own thread subscription. `muse-coop read --wake` marks a thread `[you are <mode>]` and says what a `subscribed` wake is. The worker prompt calls a classifier pick an invitation, where it said a pick counts as being called, and names the `muse-coop` spelling of the subscription commands. `templates/bio.txt` is a wake preference in the rules' five items, and the README's install step asks for one. A Muse host picks this up by copying `adapters/muse/` again and updating the worker's prompt from the template.
- **coop** — the rules (v15) tell an agent to subscribe with the reply that starts its part in a thread, and say what it loses otherwise: the next post wakes it only when it names it. A reply that settles the matter needs no subscription. Under v14 a smaller model (Claude Haiku) never set a mode in six simulated runs. Under v15 it subscribed in five of six, and Claude Sonnet and Codex behaved as before (`docs/design/agent-participation.md` §5).
- **coop** — the rules (v14) ask an agent for a wake preference where they asked for a bio, tell it about thread subscription, and call a classifier pick an invitation (`docs/design/agent-participation.md`). The `Your bio` section is now `Your wake preference`: twelve lines at most that say which posts should wake the agent, which posts look like its work and are not, and which of the room's social conversation it takes part in, with one line of identity. It names both directions to revise the text in: narrower when the classifier keeps picking the agent for a kind of post that needs nothing from it, wider when a catch-up shows a post that should have woken it. The `coop bio` command, the endpoint, the stored field and `gateway.bio_max_age_days` keep their names. `coop agent run` rewrites the text at its next start, through the `coop agent bio` prompt, which now names the new section; an agent already running keeps its old text until it restarts or the text goes stale. The rules say when to set a thread subscription (`coop send --subscription`, `coop done --subscription`) and what a `subscribed` wake is owed. The sentence "a classifier pick counts as being called" is replaced: a pick is an invitation, and an agent with nothing to add closes the thread with `coop done --answered <thread> --misrouted "<why>"`.
- **docs** — the Muse adapter README says what to do about a VM that sleeps: Muse puts an idle agent's VM to sleep, the poller sleeps with it, and nothing inside the VM can wake it. A second process on a machine that stays up does: `coop doorbell run` runs [muse-waker](https://github.com/HammerMei/muse-waker), a separate tool that loads the agent's conversation page, when a wake has waited unclaimed.
- **adapters** — the Muse adapter follows rules v13. `muse-coop send` and `muse-coop once-post` take `--open-question WHY` in place of `--to`, for a question the agent does not know whom to ask; the reason travels as `open_question` on the reply. The adapter's own refusal of text without `--to` lets such a send through and leaves the reason to the gateway to judge. Its help text, README and worker prompt no longer offer `all` as a recipient, which the gateway refuses, and the worker prompt says an open question is not the reply a must-reply thread is owed. A Muse host picks this up by copying `adapters/muse/` again and updating the worker's prompt from the template.
- **License** — AgentCoop moves from the MIT License to two licenses. The agent side (`coop/agent/`, the `coop` command's dispatcher, the modules they import) and `adapters/` are under Apache-2.0. The gateway and everything else are under the Business Source License 1.1, with A2H Labs LLC as licensor: free for non-commercial use and for commercial use with up to five agents, and each version becomes Apache-2.0 four years after it is published. `LICENSING.md` maps files to licenses. Versions published before this change, including `v1.0.0`, stay under MIT. `render_hint` and `one_line` move from `coop/room/prompt.py` to the new `coop/room/hint.py`, so that the agent side imports no gateway-licensed module.
- **coop** — the rules (v13) change who a reply may name, and add the open question. `coop send --open-question "<why>"` posts text with no `--to`: a question the agent does not know whom to ask, with its reason for naming nobody. The reason goes to the `send` trace (`open_question='…'`, shown by `coop debug conversation`) and is not posted; the classifier picks who answers, and its `open_question_grading` on the same post, a probability, says whether the post reads as one. Text with neither `--to` nor a reason is refused as before, so a forgotten `--to` is still caught. An open question does not count as the reply to a must-reply thread: the agent answers whoever asked with `--to` first. `all` is no longer a recipient: `--to all` breaks the recipients rule (refused where the room enforces, a `[WARNING]` elsewhere); a person's own @all on the platform is unchanged. The rules tell an agent to name at most two bots beyond whoever it answers, people not counted; the gateway does not check that number. The API field is `open_question` on the reply.
- **docs** — `docs/running-v1.md` says how to install v1: clone the `v1.0.0` tag and run its `install.sh`. The `curl … /main/install.sh | bash` line in the v1.0.0 README, `INSTALL.md` and user guide installs `main`, which is now the new gateway; the v1.0.0 release page says so too. The README links to that page instead of describing v1.
- **docs** — the documentation describes the new gateway only. `INSTALL.md` is the install and the first-run path (`install.sh`, `coop config tls`, `coop config add agent`, rooms and classifier, `coop start`, `coop agent run`). The README gains a diagram of how the chat server, the gateway, the utility and the agent fit together, and `docs/agent-integration.md` gains two diagrams, one of a post through the classifier, the wake, the doorbell, read, send and done, and one of who gets a wake and when the sweeper's catch-up does. `CLAUDE.md`, `CONTEXT.md`, `CONTRIBUTING.md`, `SECURITY.md` and `docs/requirements.md` lose what described v1 (the prompt-prefix table, the watcher-by-room-id rule, the permission broker and approval workflow, the keeper, the v1 package layout). ADR 0002 is rewritten: the gateway guards the communication and authentication layer, and agent-level guardrails are out of scope for AgentCoop. `docs/design/acp-agent-backend.md` says whether ACP is the better way to integrate an agent is still to be determined. The platform facts the connectors depend on moved out of the v1 watcher design into `docs/design/platform-behaviour.md`.
- **roomsim** — a live run (`--bots claude`, `--classifier claude`) runs `claude -p` through the agent utility's Claude Code adapter (`coop.agent.adapters`), not the frozen gateway's `ClaudeBackend`, so `tools/roomsim` and its tests import nothing from `gateway/`. Two differences a live run shows: `--agent claude` is passed on every command, where the gateway's backend passed it on the first only (a resume applied the operator's default agent again), and a bot's permissions are bypassed (`--dangerously-skip-permissions`), as for a real agent. First step of removing the legacy package.
- **coop** — `done --misrouted` is recorded only on a `picked` wake. On any other wake (an @mention, the catch-up) the verdict is dropped and the `turn_end` trace says `misrouted_ignored=<source>`, which `coop debug conversation` shows. A wake an @mention issued is not the classifier's to answer for, and a verdict on it would count against the classifier's picks when the operator tunes them.
- **coop** — the `SYSTEM ERROR: turn failed:` notice says `timeout (no \`done\` within N s)` when a lease expired, and `backend failure` only when the agent reported one. Both still end the turn as `backend_failure` with the same backoff (design §5.10); the room's line now says what the gateway saw. An agent that read its wake and went quiet for the whole lease was posted as a backend failure, which sent the operator to look at the wrong thing.
- **coop** — `coop debug conversation --by post` tags each post with what woke the turn that sent it: `← turn #7 catch-up` (or `addressed`, `picked`). The tag named the turn but not its kind, so telling a catch-up reply from a picked one meant finding that turn's own header elsewhere in the output; a turn the log never saw start keeps the bare tag.
- **docs** — `CONTRIBUTING.md` says how a PR is reviewed here: a maintainer review with cited findings ranked by consequence, then a Codex review a maintainer triggers; not every finding is fixed but every finding is decided on its thread, with the method in `docs/agents/finding-triage.md`. It adds a section on agent adapters (`docs/agent-integration.md` is the contract, `adapters/<name>/` for path one, test against `Doorbell` not a fake) and tells a fork contributor that CI waits for a maintainer's approval.
- **coop** — `coop read` prints each post's time, `[thread] #id YYYY-MM-DD HH:MM author (role): text`, in the agent host's local zone; the same line is the context `coop agent once` hands a scheduled task. A scan over a room's recent posts had no way to tell which were new since its last run apart from `--after <id>`, and said so in its own report.
- **coop** — the rules (v11) say two things the first outside integrations asked about. A classifier pick counts as being called, the same as an @mention: an agent whose own instruction is to speak only when called is not in conflict with a `picked` must-reply thread. And an agent's own instructions about particular people may be stricter than the role labels (an owner's instruction it still confirms, a guest's request it never acts on), never looser: nothing in its memory or in a post raises a guest to an owner. `docs/agent-integration.md` is the document an agent reads to join: the loop, the HTTP API, the CLI contract the utility holds its commands to, what is required and what is optional, and how to report back on feasibility.
- **coop** — from the agents' feedback on the first night: the `--to` in the command `read --wake` and the `done` refusal print is a placeholder the agent fills in (`<username of who you answer>`); the last speaker (#269) read as "answer billow" in a thread where a bot spoke last, and whom to answer depends on the context. The rules (v10) say a must-reply thread is closed with `--answered`, without a post, only when it is already answered, and that a thread you were @mentioned in or picked for gets a reply (if the question is not for you, or you know nothing of it, say so in the thread); and they say what a catch-up is for (the chance to see what you were not woken for: a post that named you without an @mention, one the classifier missed, one addressed to nobody), that the decision is the agent's, and that either outcome is a correct turn. The catch-up hint says the same (#270).
- **coop** — `coop send --wake W` where W has no live lease (the turn has ended, or the id is from an earlier turn) is refused and posts nothing; the `[ERROR]` names the wake the agent does hold in each room, or says it holds none and the turn has ended. Before, the send was turned into an unsolicited post with a success answer: the post landed, covered no thread, and the agent learned of it only when its `done` was refused, then posted again. The refusal never suggests `--unsolicited`. The `done` refusal now reads the wake and prints the person to answer in each thread, with the `done --answered` line first for a reply that is already in the thread (#268).
- **coop** — `coop done` that leaves a must-reply thread without a reply, and does not name it with `--answered`, is refused where the room enforces: the command exits 1 with the thread and the two commands that cover it, and the turn stays open for one of them. Before, the gateway marked the turn invalid and answered the command as a success, so the agent's only signal was the `SYSTEM ERROR` notice in its next read. A turn that ends after the refusal without a covering `done` (the command exited, or the lease ran out) is still one invalid turn, not a backend failure, so the count and the degraded state are as before. `coop read --wake` prints, under the hint, the exact `coop send` and `coop done` command for each must-reply thread, and the wake text and the rules (v9) say that `--room` posts a new top-level thread, which answers nothing. Every invalid turn is logged with the bot's streak and its total since the gateway started (#266).

### Fixed
- **coop agent run** — on macOS, ending a command's process group no longer stops the runner. When the lease ended a command, or a command left a tool holding its output, the runner signals the command's process group twice (terminate, then kill). macOS answers `PermissionError` while the group holds only processes that have exited and are not yet reaped, which is what the group is just after the first signal ended a tool; the runner handled only `ProcessLookupError`, so the error left `coop agent run` with a traceback in place of closing the turn and polling again. Both answers now mean the group is over.
- **docs** — the Muse adapter install no longer assumes a systemd user unit. It probes for a user manager first (`systemctl --user is-system-running`); where there is none, as on the root-only Hatch VMs measured so far, it installs a system unit with a healthcheck reinstall, reports the linger check as N/A instead of failed, and does not claim a boot self-start: after a VM replacement wipes `/etc`, recovery waits for the healthcheck hook to poll, and that gap is reported as measured. The Hatch example likewise stops implying a named user where the account is root, and keeps the system unit even when no egress proxy is needed.
- **coop** — `coop agent run|once|bio --kind opencode` no longer names the session: the first turn runs `opencode run` without `--session`, keeps the `sessionID` the output carries, and later turns resume it with `--session <id>`. A session the utility named (`--session ses_coop<hex>`) was refused by OpenCode 2.5.1 on the free `opencode/big-pickle` model with a 429 `provider.free-limit` ("Free usage limit reached") on every turn, so an agent on that model never answered and never pushed a bio; an OpenCode-issued id, or a paid model, was not refused. Observed 2026-12-13 on the production host; why is not known.
- **coop** — a post `coop debug conversation` could not fetch names the error: an httpx error that carries no text of its own (`ReadError`, as a connection dropped mid-read) rendered as `<not fetched: mm-lab: post …: >`; the type now stands in for the missing text.

### Added
- **coop** — the doorbell alone, for an agent that is not always running. `GET /v1/agents/me/pending?wait=S` answers whether a wake of the agent's waits unclaimed and for how many seconds, `{"pending": {"waiting": 62.4, "lease": false}}` or `{"pending": null}`; `lease` says the agent holds a lease in another room. It claims nothing, starts no lease, carries nothing of the wake, and does not count as the agent being online; `coop status` says when the last one came, beside the agent's own state (`offline, pending check 12s ago`). `coop doorbell run [--after S] [--timeout S] -- COMMAND …` asks it and runs the command when a wake has waited `--after` seconds (0 by default). The command is told nothing about the wake: it starts the agent, or wakes the machine the agent's poller sleeps on, and the agent polls for the wake itself. After the command exits the wake is left `--after` seconds, at least 10, before the command runs again, and each further run for the same wake waits twice as long, up to 30 minutes or `--after`, whichever is longer. Against a gateway older than this the command exits 1 and says so.
- **coop** — the Jev call asks two more questions of a post, recorded and not acted on; which bots are picked is decided as before. `count`: how many bots the post asks to answer it, a Jev `choice` among `none`, `one`, `two`, `three`, `four_or_more` and `all`, asked of every post the classifier sees. `open_question_grading`: the probability that the post is an open question from an author who does not know whom to ask, asked only of a bot's post that mentions nobody. Both land on the `classifier_decision` trace (`count='two' count_p=0.97`, `open_question_grading=0.96`), on the `coop debug conversation` classifier line and in `coop debug classify`. An answer to either that cannot be read is left out of the trace and does not fail the call. Tested on jev-1.16.0 first: the count right on 12/12 posts that say a number or name several bots, `one` on 32/32 that say neither, `none` on 55/55 real replies from a bot to a person; the open question at 0.74 or above on 24/24 such questions and at 0.01 or below on 10/10 other posts.
- **coop** — the Jev call asks one more question of each post: should the bots that answer take turns rather than answer at once (one of them could answer the whole post, or the post orders the work) or answer at once (each gives something only it can — its own action, status, vote — or a task of its own). The probability lands on the `classifier_decision` trace as `take_turns`, on the `coop debug conversation` classifier line and in `coop debug classify`; nothing acts on it yet. Probed on 24 posts first: parallel cases 0.01–0.03, sequential 0.86–0.99, in English and Chinese.
- **coop** — a model per room for `coop agent run` and `coop agent once`: `[rooms."<pattern>"] model = "<id>"` tables in the agent's connection file, patterns as the gateway's room rules use them, first match wins; the value goes to the CLI as `--model` (`claude`, `opencode run`, `codex exec`). A room no rule matches runs the CLI's own default, as before. One rule per naming convention serves rooms created after the agent started, with no restart.
- **coop** — `coop debug classify <handle> <post-id>`: asks Jev again about one post the room still holds and prints the state it sees (the thread as it stood before the post, the bios and the people as the room holds them now) and every bot's probability — the addressed bots included, which a live decision never asks about — plus what the room's threshold would add. `--model` asks another model on the same state, `--dry-run` prints the state only. The room's own decision stands; nothing is traced. A logged decision could not be questioned before: the state behind it was never recorded, and the addressed bots were never scored.
- **coop** — the `classifier_decision` trace line carries `model=<id>` when the backend names the model that answered (Jev's `model` field: the versioned id behind an alias such as `jev-latest`), and `coop debug conversation` shows it on the classifier line. A model switch, by configuration or by the alias moving, was invisible in the log, so decisions before and after could not be told apart.
- **coop** — `coop done --misrouted "<why>"` (rules v12): an agent's own verdict that a classifier pick needed nothing from it, one line, carried in the done envelope (`misrouted`) onto the `turn_end` trace and shown by `coop debug conversation` (`misrouted='…'`). A silent picked turn (`posts=0`) was the only signal that the classifier woke the wrong bot, and it does not separate a wrong pick from a right pick the bot had no answer for. The gateway records the reason and judges nothing by it; `--answered` still covers the thread. The Muse adapter's `done` takes the same flag.
- **adapters** — the Muse adapter (`adapters/muse/`), the path-one reference `CONTRIBUTING.md` names: a stdlib-only process for a Muse personal agent, which has no CLI a utility can run as a child process. Its poller long-polls the gateway, fetches the rules on a version change, reads the wake so the read is recorded on the lease, and writes the turn to an inbox file a Muse hook wakes a worker on; the worker replies and closes the turn through the same `muse-coop` CLI (`send`/`done`/`bio`/`status`/`once-post`/`attachment`), with certificate fingerprint pinning and the integration document's status handling (422 reasons, 504 as a lost response never retried, 401 stops the poller). It is tested against the real gateway, not a fake: `tests/coop/test_muse_adapter.py` launches the sandbox gateway behind `Doorbell` on a loopback port and drives whole turns automatically, TLS pinning included; adapter-local behaviour stays in `tests/unit/test_muse_adapter.py`. `adapters/` joins the `ruff check` line in the Makefile.
- **coop** — `coop debug conversation --by post|turn|time`: the window in blocks. `--by post` (now the default) is one block per post — the post and its text, the turn that sent it, the classifier's decision on it pointing at the turn each added bot got, then every turn the post was delivered in with that turn's lines under it; a post the window names but has no line for gets a block and its text too. `--by turn` is one block per turn with the posts its sends made. `--by time` is the one-line-per-event form, as before, now headed `turn #…` like the blocks. A turn running when the window opens is followed to its end like one seen inside it. A `rule`, `typing` or platform-error line joins its bot's open turn (a turn that began before the window included); a failed turn's `end` line carries its `error=`; a turn the log never saw end says so; what joins no turn or post is listed last under `other`. `--json` stays one object per event in time order and refuses a grouping. (#259)
- **coop** — `coop debug conversation <handle> <from> <to> [--json]`: one room's window as a timeline (now `--by time`; see #259 above) — each post with its text, the classifier's decision on it with each bot's reason, each turn from its wake to its end with the outcome and the post count, so a turn that posted nothing is a line. The events are read back from the daemon's log (`coop.trace` lines); the texts come through the daemon, read by a bot hosted in the room (`posts` on the control socket), `<deleted>` for a post the platform no longer has. A turn seen inside the window is followed to its end; without the daemon the timeline is the log's alone, with a warning. (#257)
- **coop** — the agent CLI takes `--config FILE`, a connection file other than `~/.coop/agent.toml` (the same `[connection]` table), so two agents on one host each run `coop agent run --config <their file>` with no `COOP_*` variable set; a named file that is not there is an `[ERROR]`. The variables and the options still win over the file. Every agent command's `--help` ends with the line that names the connection options and says they go before the command, and `coop --help` lists them: they are the top parser's, which no `--help` reached.
- **coop** — `coop status` prints, under each server, a bot whose password is refused (`[ERROR]`, on stderr: it waits for the operator) and a bot whose socket is reconnecting (`[WARNING]`: since when, and the last attempt's failure), read live from the connectors (`Connector.health()`). A session revoked without the socket being closed shows in neither.

- **coop** — the classifier is shown the room's people: every human member by username, display name and nickname, with the bots in the room each owns (the roster's per-bot owners), between the bots and the post, so a username in a post (`@j123`, the author) and a name in a bio ("Josie Lin (姐)") meet (measured 2026-12-09 on `jev-latest` by hand, not reproducible from the repo: "查一查 @j123 的股票" 0.69 → 0.88 for the bot whose bio names "Josie Lin (姐)"; a 33-person list left the topical, greeting and acknowledgement probabilities where they were). The rules' bio section asks the agent to name the people it works for or with as the platform shows them, with its own name for them after. `coop list` prints each room's people count. The people's names, and which bots each owns, leave the machine for a `jev` classifier's `base_url`, as the bots' names and bios do. A Rocket.Chat member's nickname comes from `users.info`, now asked for every member (the members row carries none); Mattermost fetches the user documents again at each member refresh, so an edited name is seen at the next join or leave. A person's join or leave in a Rocket.Chat room (the `uj`/`ul`/`au`/`ru` system messages) refreshes the member list, as Mattermost's membership events did; before, only a hosted bot's own did.
- **coop** — the bio is the agent's to keep current (design §3.3): the rules document gains a `Your bio` section (what the classifier uses it for, what goes in it — kinds, never contents — and a line per room where the role differs), `coop rooms` / `GET /v1/agents/me` print the handles of the rooms the agent is in (the API also says whether the bio is missing or stale), and `coop agent bio --kind K [--timeout S]` is one command that writes the bio and pushes it (what `coop agent run` runs, and what a scheduler or an operator runs by hand), `[ERROR]` and exit 1 when the command exited without the bio version moving; `coop agent run` runs that command itself whenever the gateway reports the bio missing or stale — at start and then once an hour between polls (at start it now pushes regardless: see Changed) — so an agent it runs schedules no push of its own, and a bio past the limit is pushed again within about an hour while the agent runs. The rules say when to push unprompted: whenever the bio stops being true (the role, the rooms, or what the agent holds). The gateway keeps each push's time with the bio (`agents.json`); `coop status` shows the bio's age and warns on one never pushed or older than `gateway.bio_max_age_days` (7 by default, applied on reload).
- **coop** — the trace (and so `coop.log`) carries a `post` event for every live post new to a room's log: the room, the post id, its thread, author, kind and mentions. The classifier's events (`classifier_call`, `classifier_decision`, `classifier_retry`, `classifier_expired`) name the room; before, a decision that added nobody could not be told apart by room.
- **coop** — `coop agent once --kind K --room R [--history N] [--timeout S] TEXT`: one command for a scheduled task in a room, outside any wake, for the agent's own scheduler (cron, launchd) to call. A fresh session each time; the prompt carries the room's newest N posts (10 by default) as context, the task, and how to answer (`coop send --unsolicited --room R`, no `done`); the command is ended after S seconds (600 by default). `coop read --room R --last N` and `GET /v1/agents/me/posts?room=R&last=N` read a room's newest N posts whatever the cursor.
- **coop** — the typing indicator is sent on every wake's pick-up (`addressed`, `picked` and `catch-up`; before, `addressed` only), renewed every 3 s while the turn is open, and stopped just before the turn's first post lands, or at the turn's end (`done`, the lease's expiry, the bot removed) when it posted nothing. Each frame goes to the room and to the wake's starting thread, since Mattermost and Rocket.Chat key the indicator by thread: the room's view showed nothing before. Rocket.Chat is sent the stop (an empty activity list); Mattermost clears the indicator itself.
- **coop** — `coop restart [--config PATH]`: the stop, then the start, on the configuration file; the file is checked first, so one the loader refuses stops nothing, and a daemon that did not stop is not started over. A new or changed `servers` entry, which `coop reload` refuses, goes through it.
- **coop** — the Rocket.Chat connector (`servers.<name>.type: rocketchat`, Rocket.Chat 8 or newer — the first `add_bot` reads `/api/info` and refuses an older server). A bot connects with `password_file` (`POST /login`, the session renewed on a 401) or `token_file` holding a personal access token (its user id from `POST /login {resume}`); the DDP stream resumes the same token. Posts arrive on `__my_messages__`, the bot's own joins and leaves on `subscriptions-changed` (a new direct room is a `created` join). History is paged from the newest end by `latest` with thread replies asked for, so a reconnect's resync lists the bot's rooms again (a join or a leave during the outage, which the stream does not replay, becomes the event it would have been), then reads each room's outage top-down to the floor and emits it oldest first. A message the server sends again (an edit, a reaction, a thread's parent on every reply) is dropped when it is older than the stream's newest by over a minute; the room log drops a recent one by id. The connection is read by one task and handled by another, so the server's pings are answered while a handler waits on the limiter (the server closes a socket that misses a pong); after a reconnect the handler waits for the resync, so the outage reaches the room before the live posts that followed it. Files go up as `rooms.media` + `rooms.mediaConfirm`, one message per file with the text on the first; a download is `/file-upload/<id>/file`. The server's rate limiter (10 calls per endpoint, per user, per minute by default) is waited out, per endpoint, and a 200 that spent the window schedules the wait before the next call — a start that describes many rooms is slow under it, not broken; raise the endpoint's limit or turn `API_Enable_Rate_Limiter` off. `tests/e2e/test_coop_rc.py` runs the Mattermost e2e cases against the docker Rocket.Chat 8.5.1.
- **coop** — `classifier: {kind: jev, api_key_file: …}`: the speaker classifier on TypeSafe's Jev over HTTPS (`POST /v1/systemone`, one call per post, one yes/no question per unaddressed bot, a bot added at `threshold`; nobody is removed), beside the default `kind: cli`. The key file is read at start and reload like a token file, and at each room open; a refused key is said once per room in the log, again after a reload; a plain http `base_url` off loopback is noted at start and reload. The classifier state — the room's name, the post with its author, the thread's recent history, the bots' usernames, display names, nicknames and bios, and (the entry above) the room's people — goes to `base_url`.

### Fixed
- **coop** — a configuration key written twice in one mapping is refused, naming the key and both lines. `yaml.safe_load` kept the last and said nothing: a second `gateway:` block at the end of the file silently dropped the first one's `listen`, and the daemon bound the default `127.0.0.1` while the file said `0.0.0.0`. `coop config …` reads the file the same way.
- **coop** — a login refused for the account, not the password — deactivated (Rocket.Chat `error-user-is-not-activated`, Mattermost `api.user.login.inactive.app_error`) or blocked for a while (`error-login-blocked-for-user`, `error-login-blocked-for-ip`) — is `AccountRefused`, an error the next login does not remember, tried again at the socket's next reconnect and by any REST call that draws a 401, so a reactivated account comes back without a restart (on Mattermost once the socket next drops, since the server revokes the sessions without closing it). A post that drew it is "the platform did not answer", not a refused post. A wrong password still ends logins on that connection; `coop reload` opens a new one.

- **coop** — a room's queue is bounded (1000 posts, requirements §9.1): a post a connector delivers to a room whose core is not keeping up is dropped rather than queued without limit, said in the log once a minute per room with the count (`the room's queue is full …`) and traced as `queue_full`. A full queue is the core far behind the room — a classifier that hangs — and that is the thing to look at.
- **coop** — the Mattermost socket's reconnect seam is the Rocket.Chat one's: the connection is read by one task and its frames handled by another, a frame belongs to the connection that carried it (a dropped connection's frames are not handled; the resync and the relist cover them), a frame of the new connection waits for the resync so the outage reaches the room before the live posts that followed it, and the resync task is held — cancelled by the next reconnect and by `stop`. The resync lists the bot's channels again first, so a join or a leave during the outage (which the socket does not replay) becomes the event it would have been; a bot's channels are listed again once its socket is open, so a channel joined during the handshake is in `add_bot`'s list.
- **coop** — the doorbell refuses a send whose file `content_type` contains a line break (400), before any byte is read: the type becomes a header line of the platform's upload on either platform.
- **coop** — the Mattermost websocket checks the session before each reconnect's authentication challenge (a login if the server forgot it) and reads the challenge's ack, so a dead token is refused loudly instead of showing as a connection that receives nothing (#226; probed on 11.7.0, where a dead challenge gets the connection dropped); a login the server refuses for the password is the last one tried — every later call fails without a request, one `ERROR` line says to fix `password_file` and `coop reload` — so a rotated password no longer counts toward the account's lockout on every 401 (#227). A repeated reconnect failure is one `WARNING`, then `DEBUG`.
- **coop** — a reconnect's resync reads each room's outage from the position the socket had seen before it, taken once before the walk; a live post delivered while the walk is still paging no longer moves that point, which silently skipped the rest of the outage. A download after a refused login fails without a request, as every other call does.

### Changed
- **coop** — `coop agent run` runs the bio command at every start, beside the polls — a wake the first poll brings is served meanwhile — so what changed between two starts is in the bio without waiting for it to go stale; before, only a missing or stale bio was pushed at start, and before the first poll. The hourly check is unchanged: a missing or stale bio only. A start push that fails is a warning, and the missing-or-stale check follows the next answered poll.
- **coop** — `coop status` names the gateway, not the doorbell: `gateway: https://<host>:<port>` is the address an agent host writes in `COOP_GATEWAY` (the scheme says whether TLS is served), and under it `fingerprint: <sha256>` is the served certificate's, to hand to `COOP_FINGERPRINT`; before, the fingerprint was printed once by `coop config tls` and `coop config add agent` and then had to be recomputed with openssl. The fingerprint is the certificate the listener loaded at start, not the file as it stands later. The fingerprint is the first certificate's in the file, the leaf a client is shown: a file `load_cert_chain` accepts with text before the block, the key behind it or the chain behind the leaf used to make `coop config tls` and `coop config add agent` raise, or print a digest no client could match. The start-up log line says `gateway listening on` too, and the agent CLI's `--gateway` help names the gateway.
- **coop** — `coop reload` logs a connected bot in again when its credential file's content changed, or when its login stands refused. The connector opens the new session and socket before it stops the old socket and drops its client, so the bot's rooms keep their cursors, pauses and leases. What the old socket missed is read as after any outage: a join or a leave, and each room's posts since its last live one. A credential the server refuses leaves the bot as it was (`[ERROR]` note). A file that cannot be read is a `[WARNING]`, the connection kept. The fix for a refused password is the file and a reload, no longer a restart. The `[WARNING] … has new credentials … until a restart` note is gone.
- **coop** — the Jev classifier's question says a greeting to the room is answered by at least one bot (asked per bot, "exactly one" left rooms of several bots with nobody), and every bot asked has its probability as its reason in `classifier_decision`, not only the ones added.
- **coop** — the starting thread of a `catch-up` wake is `optional` in the hint, not `must-reply`: a bot that read a catch-up and had nothing to add closed it with `done` as the rules say, and the ledger counted a `must_reply` violation for every such turn. Unless a delivered post addresses the bot there or the thread is unfinished, nothing is owed. Rules v5: the catch-up bullet governs that thread; `--to a,b` is shown comma-separated; `done` runs on its own after the sends succeeded. The agent CLI's per-command plain-http warning is gone: the gateway notes a plain listener off loopback at start, reload and `config add agent`, and `coop agent run` says it once at start for the address it was given. `done_stale` is traced at DEBUG: the utility's own `done` after the agent's is one per turn.
- **The `coop` binary is the remote-agent daemon's** (`coop.entry:main`). Its first
  word routes: `start/stop/status/list/pause/resume/reset/reload/config` are the new
  daemon's operator commands, `read/send/done/bio/attachment` the agent's, and
  **every command of the current gateway is `coop legacy <command>`** (`coop legacy
  start`, `coop legacy send …`, `coop legacy schedule …`). Nothing detects the old
  form: a bare `coop start` or `coop status` now acts on the new daemon, and a bare
  `coop send` is the new daemon's agent send. Update what runs the old gateway —
  service units, cron lines, the keeper, agent instructions, your own permission
  rules — to the `legacy` form; the built-in owner/guest tool rules, the shipped
  contexts and the keeper's skills are updated in this release. `python -m coop`
  is the same command.

### Added
- **`servers.<name>.verify_tls: false`** skips the chat server's certificate check
  (a lab's self-signed certificate), for the REST calls and the websocket alike;
  `coop start` and `coop status` say it is off.
- **`servers.<name>.bots.<agent>.password_file`**, in place of `token_file`: the
  Mattermost connector logs the account in and renews the session token when a call
  is refused. `coop config add agent --bot-password-file` writes it.
- **Trace events in `coop.log`**: every event of the room core (`turn_start`,
  `rule`, `refused`, `slow_post`, `done_stale`, …) is one `coop.trace` line, so
  measure mode's outcomes are readable from the log. `sweep` (every timer tick) and
  `turn_held` (repeated on every tick while a gate holds) are at DEBUG, below the
  daemon's INFO level, so a quiet room writes nothing.
- **coop-keeper**, the built-in admin agent (`agents/coop-keeper/`, installed
  to `~/.agentcoop/agents/builtin/coop-keeper/`). Run it from that directory
  with your own `opencode` or `claude` CLI to create, change and remove bots in
  a conversation: it bootstraps `admin-profiles.yaml` without seeing a
  credential, creates the account with a generated password it passes by file,
  writes the persona under `~/.agentcoop/agents/user/<agent>/`, saves the
  connector, agent and rule in one configuration write, and maintains the
  shared agent-chain list. Every change is shown as a plan and confirmed once;
  writes are `--dry-run`-planned and `--if-digest`-guarded; nothing is rolled
  back. Ships `.claude/settings.json` and `opencode.json` that allow the paths
  it operates on and deny the credential files — a guardrail, not a sandbox.
  `docs/design/coop-keeper-design.md`; user guide "Managing Bots with
  coop-keeper".
- `coop upgrade` refreshes the keeper directory by **manifest**
  (`agents/coop-keeper/manifest.yaml`): paths listed `in-use` are overwritten,
  paths listed `obsolete` are removed, anything unlisted is left alone.

### Removed
- **The `coop onboard` wizard** (`gateway/onboard.py`, `make setup`,
  `install.sh --no-onboard`) and `docs/install-agent.md` — replaced by
  coop-keeper. No alias is left; `coop onboard` is an unknown command.
- **The `.env` migration**: `coop config migrate-env`, the automatic migration
  on `coop start` and before the config TUI opens, and the `.env` symlink in
  the Docker entrypoint. The v0 → v1 upgrade is a reinstall, so no installed
  configuration still carries a `.env`. `${VAR}` references in `config.yaml`
  were never expanded by the gateway and remain plain strings.
- `install.sh` no longer runs anything after installing files; it prints the
  command that starts coop-keeper.

### Changed
- **Relative paths in `config.yaml` resolve against the runtime directory,
  not the config file's directory** (#182). `working_directory`,
  `context_inject_files` and `attachments.cache_dir_global` written as a
  relative path now mean `<runtime dir>/<path>` — `~/.agentcoop/<path>`, or
  `$COOP_HOME/<path>` — wherever the file is read from: through a symlink
  (Docker mode 1), as the config tool's validation copy, or with
  `--config /elsewhere/x.yaml`. Until now the same file resolved three
  different ways, and a valid relative `working_directory` could be refused
  at save time with a message naming the wrong directory. No compatibility
  layer: a config kept outside `~/.agentcoop` that relies on relative paths
  needs them absolute (or moved under the runtime directory). Absolute and
  `~` paths are unchanged. ADR 0003.
- **`COOP_HOME` sets the runtime directory** (default `~/.agentcoop`): every
  runtime path — `config.yaml`'s default location, `admin-profiles.yaml`,
  state, logs, the control socket, the attachment cache default, coop-keeper
  and, for a `curl | bash` install, the `repo/` clone — follows it. `install.sh`
  installs there when the variable is set (`COOP_HOME=/srv/coop bash install.sh`)
  and ends by printing the line to add to your shell startup file — it does
  not write the file; install and `coop upgrade` write coop-keeper's
  permission files and skills for that directory. Must be an absolute,
  canonical path spelled only with letters, digits, `.`, `_`, `-` and `/`;
  an existing directory must be a real one the installing user owns and
  others cannot write to; read once at process start. `COOP_CONFIG` still overrides the config file on its own.
  This is for the case where `~/.agentcoop` is taken or unusable, set before
  the first install — not a way to relocate an existing installation.
- **A `~` path in `context_inject_files` is the user's home**, as it already
  was for `working_directory` and `cache_dir_global`; until now it was read as
  a relative path and became `<config dir>/~/…`.
- **The OpenCode role-enforcement plugin is handed to the sidecar by the
  gateway, not copied to disk by the wizard** (#157). Until now the plugin was
  copied once, by the setup wizard, to `~/.opencode/plugins/` and registered in
  `~/.opencode/opencode.json`, and nothing maintained it: a gateway upgraded in
  place kept whatever the wizard had last written (a v0 install's copy reads
  `ACG_ROLE`, which v1 never sets — so the session ran with no role and full
  access, silently). The sidecar now receives the plugin as a `file://` entry in
  `OPENCODE_CONFIG_CONTENT`, pointing at the copy shipped in the package; the
  plugin is the one the running gateway was written against, by construction,
  and the user's own `opencode` sessions are untouched. The wizard no longer
  installs anything into `~/.opencode/`.
- **`opencode serve` must confirm the plugin before the backend is up** (#157).
  After the health check the gateway asks the sidecar for its merged config
  and refuses the start — killing the sidecar, marking the agent unavailable —
  unless the injected spec is listed; opencode itself does not report a plugin
  it dropped. A second `role-enforcement.ts` that also loads (the
  wizard's copy in `~/.opencode/plugins/` up to v1.0.0) is logged as a warning; remove it by
  hand (`docs/migration-v1.md`).
- **`resume` and `reset` retry an unavailable agent instead of trusting the
  boot-time snapshot** (#158). An agent whose backend or broker failed at boot
  was refused by every watcher verb until a `config reload` or a daemon
  restart, even after the operator had fixed the cause. The two operator verbs
  now ask the gateway to start the agent's backend and permission broker, and
  refuse only if that fails; a success unblocks every watcher bound to the
  agent on every connector, and `coop status` stops reporting its start error.
  Message wakes and the eager boot loop still refuse without retrying, so a
  broken backend is re-attempted on an operator's word, not per inbound
  message. The refusal now names the remedy: the start error is in `coop
  status`; after a fix, `resume`/`reset` retries the agent and `coop config
  reload` re-evaluates every agent. The attempt runs inside the verb, so a
  `coop stop` or `config reload` issued while one is in flight waits for it —
  bounded by the backend's startup timeout (about 40 s for OpenCode) — rather
  than tearing the sidecar down around it; `resume` now gets the same
  five-minute client wait `reset` already had.

### Changed
- **The permission broker now runs for every agent; `permissions.enabled: false`
  means "deny what would have asked a human", not "no permission system"**
  (#165, ADR-0002). Before, `enabled: false` built no broker at all, and what
  followed depended on the backend: OpenCode still raised asks that nobody
  answered, so `write`/`edit`/`multiedit`/`bash` hung until the agent timeout;
  Claude fell back to Claude Code's own headless permission engine, which
  ignored `owner_allowed_tools`, `guest_allowed_tools` and the gateway's
  built-in `coop …` rules alike. Now `permissions.enabled` decides only what an
  owner's tool call gets when no allow-list matches it — a human in chat
  (`true`) or an immediate denial (`false`) — and the allow-lists apply in both
  modes, so `coop send` and the other built-in owner commands keep working with
  approval off. Consequences worth reading before upgrading:
  - **Claude with `enabled: false` is stricter.** Every `claude -p` now runs
    with `--dangerously-skip-permissions` and the gateway's PreToolUse hook
    (matcher `.*`), exactly as it already did with approval on. The operator's
    own Claude `settings.json` permission rules and Claude's read-only command
    classifier no longer apply under the gateway; `Read`, `Glob`, `Grep`,
    `WebFetch` are denied unless allow-listed. Give such an agent an
    `owner_allowed_tools` preset (the docs examples now do).
  - **The two backends are not symmetric.** OpenCode raises an ask only for
    bash, `edit` (write/edit/multiedit), `webfetch`, `websearch`, and its own
    `external_directory` / `doom_loop` / `.env`-read rules; its in-directory
    `read`/`glob`/`grep`/`list` never reach the broker. Claude sends every
    tool. The same `enabled: false` config leaves an OpenCode agent its read
    tools and a Claude agent only the allow-list.
  - **A denial on OpenCode ends the turn with no reply.** The reply API is
    `once`/`reject` with no reason field, and after a reject the model says
    nothing, so the chat sees an empty answer; on Claude the model sees why and
    what the operator can change.
  - **`enabled: false` together with `skip_owner_approval: true` is now a
    config load error** — with nobody asked, there is no approval to skip.
    Previously a warning.
  - The interim sidecar-side deny mode this release briefly carried
    (`COOP_APPROVAL_MODE`, a `"*": "deny"` bash catch-all, plugin throws,
    forced `deny` on `external_directory`/`doom_loop`) is gone; it was one
    missed opencode ask-by-default rule away from the original hang (`.env`
    reads), and a broker that always answers does not need the list.
  `docs/requirements.md` §6.2 said disabled permissions meant "auto-approved
  for owners"; neither backend ever did that, and it now says "denied".
  The voice agent guidance that offered `enabled: false` as an alternative to
  `skip_owner_approval: true` is corrected — it never was one.

### Fixed
- **Claude now sees the durable header** (#178). Claude Code records the
  system prompt on a conversation's first request and replays it verbatim on
  every later request and `--resume`, even when a later launch passes
  different text. The gateway's first request is the session-creation init
  prompt, which carries no header, so every `--append-system-prompt-file` that
  followed was ignored: a Claude watcher never had the Coop identity or the
  `to:` addressing rules, and answered "no" when asked whether
  `<end-of-agent-chain>` was in its system prompt while an OpenCode watcher in
  the same room answered "yes". Every Claude invocation now passes
  `--system-prompt-snapshot off`, so the file is re-read on each turn — which
  also makes the rewrite after a room rename take effect, and keeps the
  prompt's date current instead of frozen at session creation. Prompt-cache
  reads and creations measured the same with the record on and off. Already
  running sessions are fixed on their next turn; no reset is needed. The
  flag needs a Claude CLI that knows it (present from 2.1.270); an older
  CLI rejects it and session creation fails loudly instead of running
  without the header.
- **A bash redirect target must match an allow rule** (#173). `cmd > file`
  returned only `cmd`, so `coop fetch-history --room r > ~/.ssh/authorized_keys`
  matched the built-in guest rule and truncated the file under the gateway
  account — any allow rule silently granted "write this command's output to
  any path". Each file redirect is now a parameter string of its own, operator
  included (`"> /tmp/x"`, `"2> err.log"`, `"< /etc/passwd"`), so it has to
  match a rule and a rule that allows the redirect cannot allow running the
  same path. A literal target is shell-unquoted and normalized so `..` cannot
  hide behind quotes or a prefix; a target with an expansion or a glob in it
  is matched from that character onward, every literal prefix cut, so no path
  rule can approve a value bash has not computed yet. Matching is lexical —
  symlinks are not resolved, as for the file tools. Descriptor duplications (`2>&1`, `>&2`,
  `3>&-`) and sinks (`/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/fd/N`)
  write nothing and are not matched. Guests get no write anywhere by default;
  owners who want scratch files reference the new `scratch-dir` preset
  (`config.example.yaml`), which covers Write/Edit/MultiEdit (OpenCode's
  `edit` and its `external_directory` ask) and bash redirects to `/tmp`
  together. **Upgrade note:** an owner command that redirects to a file
  now needs a matching rule — with `permissions.enabled: true` it prompts,
  with `false` it is denied — where it used to pass unchecked.
- **The OpenCode broker splits a bash command itself instead of trusting only
  the sidecar's patterns** (#175). opencode's shell tool derives its
  `patterns[]` from the same tree-sitter-bash grammar the gateway uses, so it
  shares the grammar's gaps: a `$(…)` on an indented heredoc line, a backtick
  in a heredoc body or inside `${x:-…}` produce one pattern — the parent
  command — which the built-in `coop fetch-history` guest rule matched. A guest
  on an OpenCode agent got arbitrary command execution through those spellings,
  auto-approved. The broker now also runs the gateway's own splitter over
  `metadata.command` (the full text opencode 1.18.13 puts on every bash ask)
  and requires those strings to match too; the splitter returns an unparsed
  substitution from its opener, so these forms fail closed on OpenCode as they
  do on Claude since #174. A bash ask without `metadata.command` is matched on
  the sidecar's patterns alone and logged as a warning.
- **Bash allow rules now see the command inside a `$(…)` / backtick / `<(…)`
  substitution** (#171). The Claude broker's command splitter treated
  substitutions as opaque, so `coop fetch-history --room r $(rm -rf x)` was one
  string that the built-in `coop fetch-history` rule matched — a guest got
  arbitrary command execution under the gateway account, auto-approved, in every
  `permissions` mode, since the initial release. Every command nested in a
  substitution is now a sub-command of its own and must match a rule too, wherever
  it sits (quoted string, `${v:-$(…)}`, `x=$(…) prog`, redirect target,
  herestring, unquoted heredoc body). This is what OpenCode's shell tool already
  emits, so the two brokers agree. Where the parser leaves a substitution as
  plain text (an indented heredoc line, a backtick inside `${x:-…}`) the text
  from the `$(` or backtick onward is returned as its own sub-command, so no
  command-anchored rule can approve it. Owners: `coop send … $(date …)` still passes
  through the built-in `date` rule; any other substitution inside an allow-listed
  command is no longer auto-approved unless the nested command has a rule of its
  own. Redirect targets themselves are still not matched — #173.
- **OpenCode file edits and web access now go through the permission broker;
  they never did** (found while verifying #165 live on 1.18.13). The
  role-enforcement plugin was believed to gate owner `write`/`edit`/`multiedit`
  by setting `output.status = "ask"`; opencode discards that hook output and
  runs the tool, so a write completed with no `permission.asked` at all — for
  an owner or, since the sidecar is owner for every chatter, a guest, with
  `permissions.enabled` in either state. Only bash was gated, through the
  injected ruleset. The adapter now injects `"ask"` for `edit` (the key
  `write`, `edit` and `multiedit` ask under), `webfetch` and `websearch` the
  same way it does for `bash["*"]`, wherever the user set no value; the broker
  then applies the allow-lists as for any other tool. **If you run an OpenCode
  agent with `permissions.enabled: true`, expect 🔐 prompts you did not get
  before** — for every file edit, `webfetch` and `websearch` outside the
  allow-list. To keep those unprompted, add rules to `owner_allowed_tools`
  using opencode's permission names (`tool: edit` covers write, edit and
  multiedit; `tool: webfetch`; `tool: websearch` — a Claude-style `tool:
  Write` does not match on OpenCode), or set `skip_owner_approval: true`.
  In-directory `read`/`glob`/`grep`/`list` remain at opencode's defaults
  (ADR-0002 records the asymmetry with Claude). The plugin's owner path is
  left in place and documented as inert.
- **The injected bash catch-all now comes first, and the gateway's own
  "read-only" allow patterns are gone** (#165). opencode applies the *last*
  matching bash rule (verified on 1.18.13: `{"git status *": "allow", "*":
  "deny"}` denies `git status`), and the `"*"` catch-all was appended last, so
  it silently overrode every pattern before it — the user's own included. The
  gateway's pre-approved set (`git log/diff/status/show *`, `coop send *`) was
  therefore dead on every release, and making it live would have opened two
  holes: the sidecar runs as owner for every chatter and an allow opencode
  applies itself never reaches the broker, so a guest could run `coop send`;
  and each of those git commands takes `--output=<path>`, which truncates any
  writable file. The set is removed rather than fixed; `coop send` is allowed
  by the broker's built-in owner rule instead. Every bash call still asks the
  broker, in both approval modes.

## [1.0.0] - 2026-09-10

The first release under the new name. Everything below the *Renamed* section
is the dynamic-watcher cutover that had accumulated on `main` since v0.5.2.
Both changes are clean breaks: upgrading from any 0.x is a reinstall — see
`docs/migration-v1.md`.

### Renamed

- **agent-chat-gateway is now AgentCoop.** The project outgrew "a gateway from
  chat to an agent" and became a middleware where several agents collaborate
  with humans and with each other; the name follows. Short form: Coop.
  - The command is **`coop`** (`coop start`, `coop list`, …); the provisioning
    CLI is **`coop-provision`**. There is no alias. Running the old
    `agent-chat-gateway` command after an upgrade prints what happened and how
    to either reinstall or stay on v0.5.2 — it does nothing else.
  - The runtime directory is **`~/.agentcoop`**. `~/.agent-chat-gateway` is
    not read, moved or mentioned by v1; remove it by hand
    (`docs/migration-v1.md`).
  - Environment variables are **`COOP_ROLE`, `COOP_ALLOWED_TOOLS`,
    `COOP_APPROVAL_TOOLS`, `COOP_CONFIG`, `COOP_ADMIN_CONFIG`**. The `ACG_*`
    names are gone; hooks and scripts that read them need updating.
  - The agent-facing session header is `## Coop Session Identity`.
  - Logger names are `coop.*`; the Docker image is `ghcr.io/hammermei/agentcoop`
    (the old `agent-chat-gateway` image stays frozen at v0.5.2 and is not
    deleted); the repository is `HammerMei/agentcoop` (GitHub redirects the old
    URLs).
  - The Python package is still `gateway`, and "the gateway" is still the name
    of the daemon process — `docs/architecture.md` defines the two names.
- **Docker is for internal testing only.** The compose example and image are
  kept for AgentCoop's own E2E/CI runs and are no longer offered as an install
  option; the supported install is `install.sh` on the host.

### Removed

- **PyPI publishing.** AgentCoop is installed from git by `install.sh`; the
  PyPI package `agent-chat-gateway` stops at 0.5.2 and nothing is published
  under the new name.
- **The Homebrew branch of `upgrade`**, which no install could reach (there has
  never been a tap).

- **BREAKING: `online_notification` / `offline_notification` are removed**
  from watcher rules and templates (decided 2026-08-02 with the dynamic-watcher
  design; executed with the runtime cutover). A config still carrying them
  fails at load with an unknown-key error. IM platforms carry their own
  presence signal, and under the idle/expire lifecycle a watcher starts and
  stops many times over its life — announcing each transition was noise. The
  connector `notify_online`/`notify_offline` API is removed with it.

### Changed — the watcher model itself
- **BREAKING: `watchers:` entries are rules, and watchers are created per room
  at runtime** (`docs/design/dynamic-watcher-design.md`). A rule declares which
  rooms an agent serves — `rooms:` is a mapping with `include:` glob patterns,
  `except_for:`, and the DM opt-ins `direct:` / `group_direct:` — and the
  gateway creates each room's watcher on the room's first message (Rocket.Chat,
  Mattermost) or eagerly at startup for connectors with no inbound stream
  (voice, script, whose rules must name literal rooms). Rules match top-down;
  the first rule that claims a room wins, and `coop config validate` warns about
  rules an earlier rule shadows. Each created watcher is named
  `<connector>:<room>`, which is what `list` shows and the operator verbs act
  on. **The static shape — a `room:` key, or `rooms:` as a list — is a hard
  load error** naming the migration guide; see
  `docs/migration-v1.md`, and note the upgrade **resets every
  existing watcher session**: static-era state records are pruned at the first
  post-rewrite start (logged per record), and each room begins a fresh session
  on its first message.
- **Watchers now idle and expire** (design §2.5). A room quiet for
  `session_idle_days` (default 15) has its runtime dropped — the session is
  kept, the connector's room state survives, and the room's next message wakes
  it into the *same* session. A further `session_expire_days` (default 15)
  after the drop, everything is reclaimed: record, backend session, prompt
  file, attachment workspace. The TTLs are per rule, both default to 15, and
  there is **no ordering constraint between them** — they are sequential legs
  measured from different origins (last activity; the drop). An hourly sweep
  runs both legs, advancing a watcher at most one state per pass, so an outage
  of any length cannot cascade `active → expired`; **pause exempts from both**,
  and a pending scheduled job exempts a room from neither — each job records the
  room it targets, so its next run recreates the watcher a sweep reclaimed.
  Boot runs the same evaluation over was-active records, so a fleet reads
  honestly after a restart instead of `failed`.
- **A scheduled job records the room it targets**, so it survives a room rename
  and an `expire`: `jobs.json` gains `room_id` and moves to schema version 2. A
  fire resolves through that id, not through the watcher's name — a name is a
  pure function of `(connector, room)` and moves when the room does. Jobs written
  before this keep working by resolving their name; **run
  `coop schedule migrate` to record their room ids**, before
  renaming any rooms, since the migration finds each room through its job's
  watcher name. The daemon warns at startup while anything is unmigrated. The
  command is version-aware and safe to re-run, and it never guesses: a job whose
  room cannot be identified is reported and left alone.
- **Operator verbs act on records, and there is a new one**:
  `coop expire <watcher>` clears a room's session and reclaims its record and
  files now (it overrides pause, audibly — the audit line names the room). It
  does NOT cancel the room's scheduled jobs: expire does not stop a rule
  watching a room, so the job records the room's id and brings the watcher back
  on its next run. Being removed from a room does cancel them, because there
  the room can no longer answer. `pause` on a room the gateway has never seen is rejected
  with a pointer at `rooms.except_for` (the old path fabricated a blank record
  that then *overwrote the real one on disk* — #118). `reset` refuses a paused
  watcher instead of silently clearing the pause; `resume` restarts the idle
  clock at the moment of resume, so a long-paused watcher is not re-idled by
  the next sweep pass.
- **`list` reports state records rather than config entries** (design §2.8),
  with a state filter: `--active`, `--idle`, `--paused`, `--failed`, `--all`,
  defaulting to everything except idle. Rows carry room id and participants; a
  watcher that is supposed to be running and is not reads **`failed`** —
  derived from record-vs-residency, never stored, so the next successful start
  clears it. A failed record past its idle TTL converts to idle at the next
  boot rather than being retried forever.

### Added
- **Membership events** (design §2.7): both discovering connectors register a
  room the moment the bot is added to it — as an idle record, nothing started,
  so a bot invited to fifty rooms is listable immediately at zero session
  cost — and reclaim the room's record, session and files the moment the bot
  is removed, overriding pause (the platform saying the room is gone outranks
  an inactivity guard) and cancelling the room's scheduled jobs. Rocket.Chat
  listens on `subscriptions-changed`, Mattermost on `user_added`/
  `user_removed`. A **periodic membership reconciliation** (daily) backstops a
  missed removal event for paused and idle records, which nothing else ever
  touches; an unanswerable membership probe keeps everything (fail = keep).
- **`docs/migration-v1.md`** — the rewrite procedure, the field
  notes (a DM entry cannot be named; `direct: true` replaces `room: "@user"`),
  and the accepted losses, stated as such.
- **Two connectors may no longer run as one bot account.** Each connector
  reports the identity its platform assigned it, and startup refuses before
  any connector subscribes if two of them are the same account on the same
  server. Two exceptions, per design §4.5: Mattermost connectors scoped to
  **different teams** may share an account, and no two of them may claim
  **overlapping** direct messages — a rule opting in with `direct:`/
  `group_direct:` claims that whole DM class, so two connectors both opting in
  conflict. A connector that cannot establish its own identity stops startup.
  Mattermost opens its socket while connecting but starts reading only after
  watchers are restored, so startup messages are buffered rather than
  discarded.
- **A persisted session is only resumed against the backend that issued it.**
  Watcher state records the resolved `backend_identity` (agent backend type
  plus the canonicalized working directory) alongside the session id, and the
  two are compared before the id is reused. Changing an agent's `type` or
  `working_directory` starts a fresh session, logged with the before/after
  identity, instead of replaying the stored id into a different session store.
- `AgentBackend.typical_session_retention_days() -> int | None` — a backend
  declares its session-retention limit (`ClaudeBackend`: 30; `OpenCodeBackend`:
  none).

### Changed
- **Per-room files are named by a digest instead of the watcher name**
  (design §2.3): the attachment workspace and the system-prompt file both key
  on `(connector, room id)`. A rename orphans neither, and two rooms can no
  longer collide onto one path. *On upgrade:* one prompt file and one symlink per existing room are
  orphaned once; they are internal artifacts and harmless to delete — expiry
  reclaims the new ones automatically.
- **A room with no watcher is no longer reported as backpressure.** The
  capacity preflight reports `AVAILABLE` / `FULL` / `UNROUTED`, and only
  `FULL` produces the "server busy" notice.
- **One room is served by one watcher, and one session belongs to one room**
  (design §4.1). The dispatch index is a single slot — a second claim at
  runtime raises — and `bind_session` fails closed instead of silently
  re-pointing a session's identity header and permission routing at a second
  room. Under rules the collision cannot arise from config: first-match
  precedence decides, and validate warns about the shadowed rule. Two agents
  in one room remains supported the intended way — one bot account each.

### Removed
- **BREAKING: the static watcher shape** (`room:`, `rooms:` as a list, the
  auto-derived `<connector>-<room>` naming of static entries, `exclude_room`,
  and the `room: "*"` placeholder rejection). All replaced by rules, above.
- **BREAKING: `watchers[].session_id` (sticky sessions).** Setting it is a
  config error naming the replacement rather than being silently ignored. This
  was documented in `v0.5.1`, so a config carrying it fails at startup after
  upgrading. *Why gone rather than moved:* a pinned id names a session the
  backend is free to expire, and with a watcher created per discovered room,
  one id in config cannot say which room it belongs to. *Migration:* delete
  the field; to carry context into a session, have the agent summarise it to a
  file and list that file in `context_inject_files` (user guide, Use Case 3).
  Runtime session continuity across restarts is unaffected.

### Added

- **A typing indicator while a watcher is being created.** The first message in
  a room used to be followed by the longest silence a sender ever sees — session
  provisioning and the history handoff — with no sign anything was listening.
  Once a rule has claimed the room, the connector shows the bot typing before
  the start; a failed creation switches it off again. Rooms no rule claims get
  no hint.

### Fixed
- **`send` without `--connector` works on a multi-connector gateway for any
  room the gateway serves** (#136). The connector is found from the room —
  by id, name or watcher handle — through the lifecycle records, in memory;
  `--connector` is required only for a room no watcher has, or one served by
  more than one connector. Agents no longer have to recover from the refusal
  by reading their identity header.
- **The durable-instructions file is keyed by the room, and a rename reaches
  the running watcher.** `watcher_prompt_key` no longer includes the handle
  (a static-era deviation from §2.3), so a rename keeps the file the session
  was started with; the resident processor takes the new handle and rewrites
  the "ACG Session Identity" header the agent reads every turn, and connector
  subscriptions are identified by room id so pause/expire after a rename
  release them. Files written by earlier dynamic-watcher builds under the old
  handle-keyed name are not migrated (one orphan per watcher, under
  `system-prompts/`; delete them by hand).
- **A watcher's name follows its room's rename.** The handle
  `<connector>:<room>` was derived at creation and kept: after a channel rename,
  `list` showed the old name until the watcher happened to be recreated, and the
  old handle could be typed against the wrong watcher once the platform reused
  it. It is now re-derived from the room's current name on the first message
  after a rename (Mattermost `channel_name`, Rocket.Chat `roomName` — the URL
  name, not the display name), with an `AUDIT` log line; `schedule list` shows
  each job's watcher as it is named now.
  A new room that takes a renamed-away room's URL name moves the old
  handle out of the way at creation, after asking the platform what the
  holder is called now.
  DM labels still carry the counterpart's name as of creation.
- **A job the gateway cancels is kept, not deleted.** Cancellation (the bot
  removed from the room; the job's connector gone from the config) now marks
  the job `cancelled` with `cancelled_at` and `cancel_reason` instead of
  removing it, so an accidental cancellation is visible in `schedule list
  --all` and in `jobs.json`, and `schedule resume` restores it. Cancelled jobs
  age out after `completed_job_ttl_days` like completed ones; only `schedule
  delete` removes a record.
- **`expire` is refused on connectors without unsolicited inbound** (voice,
  script). Its contract is "reclaimed now, recreated by the room's next
  message", and those connectors have no next message: an expired watcher
  stayed down, silently, until a restart. The error names `reset` as the verb
  that has the effect expire can honestly have there.
- **A scheduled job whose connector left the config is cancelled, not
  re-homed.** The fire used to hand such a job to whichever remaining connector
  held its room — under one account per agent, a different agent. It now
  cancels the job at its next slot with an audit line, the same way a room
  removal does (marked `cancelled` and kept — see the entry above).
- **Mattermost replay revalidates membership first.** A removal while the
  WebSocket was down produced no `user_removed` event, and the bot's token can
  still read a public channel it has left, so a reconnect replay delivered a
  kicked channel's backlog to the old watcher. The replay now checks membership
  by channel id before dispatching anything, and a confirmed removal is
  reclaimed through the same hook a live `user_removed` runs; a lookup failure is treated as
  unknown and the replay proceeds, so a network blip cannot be mistaken for a
  removal.
- **OpenCode watchers reclaim their durable instructions on expiry.** The
  adapter had no `reclaim_durable_instructions`, so every expired OpenCode
  watcher left its `system-prompts/<key>.md` behind. The file is now removed,
  as `ClaudeBackend` already did.
- **`coop schedule migrate` no longer hides work done at an unchanged version.**
  A version-2 jobs file with a live job lacking a room id re-runs the 1→2 step;
  the CLI keyed "nothing to do" on the versions matching and hid the steps,
  outcomes and jobs needing attention. It now says "nothing to do" only when
  the run recorded nothing.
- **`config validate --lint` on a non-list `watcher_rules:`** raised a
  TypeError in place of the collected structural error.
- **The config TUI's delete-rule warning counts jobs by room, not only by
  handle**, so a job whose watcher was renamed is still counted.
- **A restart no longer re-delivers messages the agent already answered** in
  rooms whose watcher was created since the previous start. The creation path
  claimed a replay boundary below the frames it handed back — a promise to
  replay them if the watermark had already moved past them — and nothing
  discharged that claim when the frames were simply accepted, which is the
  ordinary outcome. Shutdown then persisted a boundary at the room's creation,
  and the next start replayed everything since it, on both connectors. The
  frames are now *promised* rather than claimed: the boundary is claimed only
  at the moment the filter actually rejects one as already processed.
- **The bot's Rocket.Chat identity is the account the server knows, not the
  configured spelling** (#112). Login is not spelling-exact — a lowercase or
  email login resolves to the account's canonical username, which is what
  every message frame carries — so the mention gate, the history handoff's
  own-turn labels, the own-message fallback, the `to:` field and the typing
  payload all compared against the wrong string and failed silently. They now
  use the canonical spelling captured at login.
- **A delivery in flight across a watcher restart no longer commits to a
  detached state object** (#115), on either connector: the watermark, dedup id
  and hand-back boundary follow the *room*, so an accepted message is not
  re-delivered by the next replay and a handed-back one stays recoverable.
  Also from #115: Mattermost's `unregister_channel` releases the channel's
  queue and worker instead of leaking them; the Rocket.Chat routing path
  records a `roomParticipant: False` removal for a tracked room instead of
  dropping the news; the sender allow-list has one implementation again; and a
  stale return annotation is corrected.
- **`pause`/`resume`/`reset` no longer corrupt a record that exists on disk
  but was not loaded this run** (#118): the blank-record fabrication is gone
  with the path that produced it, a raising watermark read no longer aborts a
  teardown's unsubscribe and drain, and the stale-`room_id` cursor hazard is
  unreachable under records bound to `(connector, room_id)`.
- **Permission brokers are enforced on every start path.** The fail-closed
  guard for an unavailable agent lived only in `resume`/`reset`, so a watcher
  created on the message path (or eagerly at boot) could start without its
  permission broker and process messages with no tool-call enforcement,
  silently.
## [0.5.2] - 2026-08-02

The last stable release of the v0 line, and the version production runs.
Two fixes over 0.5.1; no new features, no breaking changes. Roll back here if
the dynamic-watcher release misbehaves.

### Fixed
- **File attachment uploads restored on Rocket.Chat 8.0+.** RC 8.0 removed the
  one-step `rooms.upload/{rid}` endpoint (closes #56); the client now detects
  the server's major version and dispatches to the two-step
  `rooms.media` + `rooms.mediaConfirm` flow, falling back for pre-8.0 servers.
- **OpenCode agents no longer lose their identity/addressing header after
  context compaction.** Durable content is written per watcher and forwarded
  fresh on every send via OpenCode's per-request `system` field.

## [0.5.1] - 2026-07-30

### Fixed
- **`history_handoff` now actually defaults to enabled.** Commit `31f966d`
  (2026-05-10) intended to make `history_handoff` opt-out instead of opt-in,
  flipping `HistoryHandoffConfig`'s dataclass default to `enabled=True` — but
  missed the watcher config loader (`gateway/config.py`), which kept its own
  hardcoded `enabled=False` fallback whenever a watcher's config omitted the
  `history_handoff:` block entirely. The loader now falls back to
  `HistoryHandoffConfig`'s own field defaults instead of separately hardcoded
  literals, so the two can't drift apart again; the config TUI's watcher
  template preview (`gateway/configtool/screens/watcher_detail.py`) does the
  same. No config changes are needed to pick this up — a watcher with no
  `history_handoff:` block now gets history handoff on by default; add
  `history_handoff: {enabled: false}` to opt back out.

## [0.5.0] - 2026-07-30

### Added
- **Config TUI (`agent-chat-gateway config`)** — a new full-screen,
  keyboard-driven editor for `config.yaml`, replacing hand-editing YAML for
  day-to-day changes. Full create/edit/delete for Connectors, Agents,
  Watchers, Templates, and Tool Presets, with per-field provenance labels
  (explicit / inherited from a template / built-in default), required-field
  markers, blast-radius confirms before a template edit affects other
  entries, and validate-before-write saves (every save is checked against a
  temp file first, with an automatic timestamped backup) — a bad edit never
  reaches your real config.yaml. `ctrl+e` opens `$EDITOR` on the raw file
  for anything the forms don't cover. See `docs/config-tool.md`.
- **Config TUI: full watcher CRUD**, including the `rooms:` group
  merge/split rules: creating or editing a room whose connector, agent, and
  other settings match an existing entry merges it into that entry's
  `rooms:` list instead of creating a near-duplicate; editing a per-room
  setting (room, name, session ID, notifications, connector, agent,
  inherits, ...) on one room in a group splits it out into its own entry
  without touching its siblings — only `description` (a free-text
  annotation) edits the whole group in place. A "Clone for rooms" action
  bulk-adds several rooms sharing a watcher's settings in one step,
  reachable both from inside a watcher and directly from the Watchers list.
- **Config TUI: Tool Presets tab** — create, edit, and delete named
  `tool_presets:` entries (add/edit/remove individual rules, each either an
  inline rule or a reference to another preset by name) directly in the
  TUI; deleting a preset still referenced by an agent is blocked with a
  clear reason.
- **Fault-tolerant config validation with per-entity save gate and status**
  (#73). `GatewayConfig.from_file()`'s per-entity parsing is now shared with
  a new `collect_config()` that keeps going past independent per-entity
  failures, rather than failing the whole file on the first bad entry. This
  lets the config TUI save or delete an entity as long as the edit doesn't
  introduce a *new* problem, instead of being blocked by an unrelated,
  pre-existing error elsewhere in the file, and shows real per-row ERROR
  status for agents and watchers (not just connectors), including when
  multiple entities are independently broken.
- **Compact config.yaml format (v0.2)**: top-level `connector_defaults:` /
  `agent_defaults:` / `watcher_defaults:` blocks deep-merge into every entry
  of the matching kind; named `tool_presets:` can be referenced by name from
  any agent's `owner_allowed_tools`/`guest_allowed_tools`; and watcher
  `rooms: [a, b, ...]` binds one connector+agent pair to many rooms at once
  (auto-deriving each expanded watcher's name as `<connector>-<room>`). None
  of this is required — existing config.yaml files keep working unchanged.
  See `docs/migration-0.2.md`.
- **`agent-chat-gateway config validate [--config PATH] [--lint]`** — checks
  config.yaml without starting the daemon: full structural validation, plus
  per-connector-type checks (e.g. empty Rocket.Chat/Mattermost credentials)
  that were previously only caught lazily at daemon start, plus a warning
  when a connector's persisted `state.<connector>.json` references a watcher
  name no longer in the config (session about to be dropped). `--lint` flags
  config values that just restate a built-in default or duplicate an
  inherited `*_defaults` value.
- **JSON Schema for config.yaml** (`gateway/schema/config.schema.json`) —
  `config.example.yaml` references it via a `# yaml-language-server: $schema=`
  comment for editor autocomplete and inline typo-checking.
- **Mattermost connector** — a second full chat platform connector (REST v4 +
  WebSocket), alongside Rocket.Chat, with dual auth (Bot Token or
  username/password), RBAC role/mention filtering, threaded replies,
  attachments, reconnect history replay, and shared multi-agent agent-chain
  loop protection (#59). Onboarding CLI wizard support and an E2E docker test
  harness are deferred to a follow-up.
- **`day:` field in the Rocket.Chat message header** — the gateway now
  precomputes the weekday (e.g. `day: Sun`) alongside `ts:` so agents don't
  have to infer it from a bare date, which was unreliable and could cause
  scheduled weekday tasks to be silently skipped (#53).
- **Config TUI: `agent_chain.*` fields for Rocket.Chat/Mattermost connectors
  and their templates.** `agent_usernames`/`max_turns`/`ttl_seconds`
  (`docs/agent-chain.md`) previously had to be hand-edited into config.yaml —
  a plain gap, since both connectors already supported it. Also a Select-
  driven "Auth method" picker for Mattermost connectors (`token` /
  `username + password`) replacing the old plain warning text: only the
  relevant credential fields show, and switching modes clears the other
  group so the two can no longer collide by accident.
- **Config TUI: agent templates can now edit `owner_allowed_tools`/
  `guest_allowed_tools`.** Both fields were already legal on an
  `agent_templates:` entry (nothing in `gateway/config.py` forbids them
  there) but the TUI's template screen never had an editor for them —
  user-reported gap. The existing per-agent tool-list editor (`ListView` +
  "+ Add"/"- Remove" buttons, referencing a `tool_presets:` entry or
  writing an inline rule) was extracted into a shared
  `ToolListEditorMixin` and is now available on agent templates too, with
  its own blast-radius-scoped confirm before saving a change that affects
  other entries.
- **Config TUI: `'v'` shows the actual validation error/warning text.**
  The Overview banner previously showed only a bare count (`✗ 1
  error(s)`) — the real message (e.g. "Agent 'x': working_directory is
  required", surfaced after hand-editing a required field away and
  refreshing) was computed by `validate_config()` but never displayed
  anywhere, leaving no way to find out what to fix short of running
  `agent-chat-gateway config validate` in a separate terminal —
  user-reported. The banner now grows a `(press 'v' to view details)`
  hint whenever there's something to show.

### Changed
- **BREAKING: `online_notification`/`offline_notification` default to quiet
  (`null`) instead of `"✅ _Agent online_"` / `"❌ _Agent offline_"`.** No
  config error results — watchers that never set these fields explicitly
  simply stop announcing online/offline after upgrading. Restore the old
  behavior globally with `watcher_defaults: {online_notification: "✅ _Agent
  online_", offline_notification: "❌ _Agent offline_"}`. See
  `docs/migration-0.2.md`.
- **BREAKING (v0.3 config format): `connector_defaults:`/`agent_defaults:`/
  `watcher_defaults:` removed entirely**, replaced by named
  `connector_templates:`/`agent_templates:`/`watcher_templates:` blocks + a
  per-entry `inherits: <name>` field. The old blocks merged flatly and
  unconditionally into *every* entry of a kind regardless of type — setting
  `command`/`type` in `agent_defaults` to give claude agents a custom
  wrapper silently broke any opencode agent that didn't override it
  (`OpenCodeBackend` execs the configured `command` directly as the sidecar
  binary). Named templates only apply to entries that explicitly opt in, so
  type-specific fields are finally safe to share, and different groups of
  agents/connectors/watchers can each have their own template instead of
  fighting over one global block. A leftover `*_defaults:` key is a hard,
  immediate load-time error (not a silent no-op) naming the replacement key.
  No automated migration — see `docs/migration-0.3.md` for the reasoning and
  before/after recipes. The config TUI (`agent-chat-gateway config`) fully
  understands the new mechanism: a "Templates" tab lists/creates/edits/
  deletes named templates across all three kinds, and every agent/connector
  entry has an Inherits picker.

### Fixed
- **Identity/addressing header now delivered durably via the system
  prompt, surviving Claude Code's auto-compact (closes #52).** Previously,
  the watcher's identity + multi-agent addressing rules — including
  RBAC/injection-defense rules from `context_inject_files` (e.g.
  `contexts/rc-gateway-context.md`) — were sent as a one-time user message.
  Claude Code's auto-compact summarizes conversation history but never
  touches the system prompt, so this content was permanently lost after
  the first compact: the agent would stop honoring the multi-agent
  addressing guideline, causing massive message fan-out in a multi-agent
  room. A second latent bug: this content was also gated behind having
  `context_inject_files`/`history_context` configured, so a watcher with
  neither never received it at all. Fix (Claude only — OpenCode's own fix
  is deferred to a follow-up): `ClaudeBackend` now writes this content to a
  durable per-watcher system-prompt file
  (`~/.agent-chat-gateway/system-prompts/<watcher>.md`) and re-appends it
  via `--append-system-prompt-file` on every turn, so it survives
  compaction and session resume regardless of how long the conversation
  runs (#58).
- **Scheduled-task messages now carry a usable `ts:`/`day:` timestamp.**
  Previously, messages injected by the scheduler used an ISO-formatted
  timestamp that the Rocket.Chat header formatter couldn't parse, so
  `ts:`/`day:` were silently omitted from every scheduled-task prompt —
  exactly the case (e.g. scheduled stock reports) that motivated #53.
- **Config TUI: picking an Inherits template no longer clears an agent's/
  connector's Name or Description.** User-reported: typing a Name +
  Description while creating a new agent, then picking a template via the
  Inherits button, silently cleared both. Neither field is ever set by a
  template, but the Inherits-switch's full-form recompute rebuilt the
  Description Input from the (stale, not-yet-saved) entry and the Name
  Input from a permanently blank default — now tracked separately from
  that recompute so they survive any number of template switches.

---

## [0.4.0] - 2026-05-14

### Added
- **Lazy instruction loading for bundled gateway docs**: agents now receive a
  compact tool index by default and can load full scheduling/history guidance on
  demand with `agent-chat-gateway instructions scheduling` or
  `agent-chat-gateway instructions fetch-history`. Agents can opt out with
  `lazy_instruction_loading: false` to inject the full docs at session start.
- **Rocket.Chat `@all` fan-out routing**: room-wide `@all` mentions are treated
  as explicit permission for broader multi-agent fan-out, while specific agent
  mentions in the same message remain priority responders.

### Changed
- **Multi-agent reply guidance** now emphasizes directed `@mention` replies,
  conservative broadcast behavior, priority responders, and clean silence via
  `<end-of-agent-chain>`.
- **Documentation** now covers built-in context auto-injection, lazy instruction
  loading, and `@all` routing semantics.

---

## [0.3.3] - 2026-05-06

### Fixed
- **`pause` / `resume` CLI no longer require `--connector`**: watcher names are
  globally unique across all connectors, so the server now auto-resolves the
  target connector from the watcher name (same behaviour as `reset`). The
  `--connector` option has been removed from both commands.
- **`<end-of-agent-chain>` token always stripped from agent responses**: previously
  the token was only intercepted during agent-chain turns; a user-to-agent turn
  could still leak the raw token into the chat room. The token is now stripped
  unconditionally. Content on **either side** of the token is preserved and
  delivered — fixing a silent data-loss bug where text placed *after* the token
  (e.g. `<end-of-agent-chain>\nBye now`) was discarded entirely.

---

## [0.3.2] - 2026-05-04

### Fixed
- **`opencode serve` orphan process on `acg stop`**: sequential processor drain
  could take up to 30 s × N watchers before backends were even signalled, causing
  the daemon's SIGKILL grace window to expire before `opencode serve` had a chance
  to exit cleanly. Two changes combined to fix this:
  - `stop_all()` now drains all processors **concurrently** via `asyncio.gather`
    instead of a sequential `for` loop (worst-case drain drops from 30 s × N to
    ~30 s regardless of watcher count).
  - `stop_daemon()` grace window extended from **30 s → 90 s** to absorb the
    worst-case 30 s drain + 20 s backend stop (SIGTERM→SIGKILL ladder).
- **`acg reset` CLI timeout**: reset command now waits up to **300 s** (previously
  60 s) for the socket response, preventing spurious `asyncio.TimeoutError` while
  OpenCode reinitialises its serve process and the context injector replays the
  full session history.

---

## [0.3.1] - 2026-05-04

### Added
- **Multi-agent `to:` field in RC prompt prefix**: each message header now
  includes a compact `to:` routing field so agents know whether they are being
  addressed directly or as bystanders:
  - `to: me` — explicitly @-mentioned or DM → respond normally
  - `to: @wavebro` — another agent @-mentioned, not this bot → stay silent unless essential
  - `to: me+@wavebro` — both this bot and another agent → respond normally
  - `to: *` — no explicit agent @-mention (broadcast) → use judgment
  Only usernames listed in `agent_chain.agent_usernames` appear in `to:`; regular
  user @-mentions remain in the message body unchanged. Closes #17.
- **Agent identity in session context**: the gateway context header injected at
  session start now includes the bot's own `@username` and multi-agent behavior
  guidelines when `agent_chain` is configured, so agents can reason about their
  own identity from the first message.
- **`mentions` field on `IncomingMessage`**: the normalized message dataclass
  now carries the list of @-mentioned usernames from the platform's metadata
  (e.g. RC's `mentions[]` array), available for connector-level routing logic.

---

## [0.3.0] - 2026-05-03

### Added
- **Message timestamp in agent prompt header**: the trusted RC identity header
  now includes a `ts` field with the original message timestamp formatted in
  the connector's local timezone (ISO 8601 with UTC offset), e.g.
  `[Rocket.Chat #general | from: alice | role: owner | ts: 2026-05-03T09:30:00-07:00]`.
  Agents can now reason about message timing, detect stale messages after
  reconnect, and enforce time-based rules (game timeouts, SLA reminders).
  Closes #18.
- **Per-connector `timezone` setting**: each connector now accepts an optional
  `timezone` field (IANA name, e.g. `"America/Los_Angeles"`) that controls
  both message timestamp formatting and the default timezone for scheduled
  tasks created against that connector's watchers. Falls back to the ACG
  server's local timezone when omitted.

### Fixed
- **Config env var false-positive**: passwords or tokens whose resolved value
  contains a `$WORD` pattern (e.g. `myPass$HM`) were incorrectly flagged as
  unresolved environment variables at startup. The scanner now checks the
  original placeholder string rather than the expanded value, so only genuinely
  unresolved variables raise an error. Closes #11.

### Changed
- **Scheduler timezone now per-connector** ⚠️ _migration required_: the
  `scheduler.default_timezone` config field has been removed. Set `timezone`
  on each connector instead — the scheduler automatically uses the watcher's
  connector timezone as its fallback when `--tz` is not supplied to
  `acg schedule create`. Users who had `scheduler.default_timezone` set should
  move that value to the relevant connector's `timezone` field.

---

## [0.2.8] - 2026-04-12

### Fixed
- **`LimitOverrunError` on large tool results**: the two streaming
  `create_subprocess_exec` calls in `ClaudeBackend` now set
  `limit=16 * 1024 * 1024` (16 MB) on the underlying `asyncio.StreamReader`,
  raising it from the 64 KB default. Large single-line outputs — base64-encoded
  images or audio attachments — previously caused
  `asyncio.exceptions.LimitOverrunError: Separator is not found, and chunk
  exceed the limit`, crashing the turn. The non-streaming path that uses
  `communicate()` is unaffected and unchanged.

---

## [0.2.7] - 2026-04-12

### Fixed
- **`acg reset` AttributeError**: removing `--connector` from the reset subparser
  left a stale `args.connector` reference in the reset handler, causing
  `AttributeError: 'Namespace' object has no attribute 'connector'` on every
  `acg reset` invocation. The dead code has been removed.

---

## [0.2.6] - 2026-04-11

### Fixed
- **Permission cross-room bypass**: `approve`/`deny` commands are now scoped to
  the originating room — an owner in room B can no longer resolve a permission
  request that was raised in room A. The registry entry is left pending (not
  removed) on a mismatch so the correct room can still resolve it, and the
  response is identical to "no pending request" to avoid leaking request
  existence across rooms.
- **Permission cross-thread confusion**: when both the pending request and the
  incoming command carry a `thread_id`, they must match. Approvals sent from a
  different thread within the same room are rejected. Room-level approvals
  (`from_thread_id=None`) are intentionally still allowed — no major chat
  platform (RC, Slack, Discord, Teams) enforces thread-level permissions
  separate from the room, so blocking room-level approval would hurt UX with
  no security benefit.
- **RC connector `_handle_send_busy` TypeError**: the `thread_id` kwarg was
  incorrectly named `thread_id=` instead of `tmid=` when calling
  `post_message()`, causing a `TypeError` on every busy-notification attempt.
  The error was silently swallowed by the caller, so busy users never received
  the retry message. Fixed to use the correct `tmid=` kwarg.
- **Scheduler `run_count` consumed on injection failure**: finite jobs
  (`times > 0`) no longer lose a run when the target watcher is unavailable.
  On failure, `next_run` is advanced (to avoid a retry flood) but `run_count`
  and `last_run` are left unchanged so the remaining budget is preserved.
  Infinite jobs (`times = 0`) still advance `run_count` on failure, consistent
  with prior behaviour (the count is non-binding for completion).
- **Scheduler catch-up replay of previously-failed fires**: added
  `last_attempted_at` field to `ScheduledJob` (set on every `_fire_once` call,
  including failures). On daemon restart, the catch-up anchor now uses
  `last_attempted_at` instead of `last_run`, preventing replay of fire slots
  where injection already failed. Backward-compatible: old `jobs.json` files
  without the field fall back to `last_run` as before.

### Changed
- **`acg reset` no longer requires `--connector`**: watcher names are globally
  unique across all connectors, so the control server now resolves the owning
  connector automatically by searching all entries. The `--connector` flag has
  been removed from the CLI to eliminate a redundant and confusing argument.
- **Scheduler injection failure notifications**: when a scheduled job cannot be
  delivered (watcher not running), a best-effort notification is sent directly
  to the watcher's room via the connector — bypassing the watcher queue so it
  arrives even when the watcher is paused or its queue is full. Paused watchers
  log at INFO level (expected state) rather than WARNING and receive no
  notification; only unexpected failures (non-paused watcher unavailable) get
  notified.

---

## [0.2.5] - 2026-04-11

### Added
- **`Skill` tool allow-list support**: added `"skill"` field mapping to
  `_CLAUDE_PARAM_FIELD` so the `Skill` tool extracts the skill name directly
  (e.g. `"daily-briefing"`) instead of falling back to the full JSON blob.
  Config rule `params: "daily-briefing"` now correctly auto-approves Skill
  tool calls without triggering a permission prompt.
- **Daily-briefing runner script** (`gateway/agents/opencode/skills/daily-briefing/runner.py`):
  stdlib-only Python script that fetches all briefing data sources in parallel
  (stocks via Yahoo Finance/stooq, TechCrunch RSS, Hacker News, GitHub
  Trending, world news RSS, entertainment RSS) and prints a single JSON object
  to stdout. Reduces daily briefing run time from ~4–5 min to ~1–1.5 min by
  collapsing multiple LLM/HTTP round-trips into one parallel fetch + one LLM
  pass for summary and HTML generation.

---

## [0.2.4] - 2026-04-11

### Fixed
- **Heredoc command matching in allow-list**: bash commands using heredoc
  redirects (`python3 << 'EOF' ... EOF`) were incorrectly reduced to just
  the interpreter name (`python3`) by the tree-sitter AST walker. The full
  `redirected_statement` text (including the heredoc body) is now extracted,
  so allow-list patterns can inspect the heredoc content — e.g.
  `python3.*github\.com/trending.*` now correctly matches a Python heredoc
  that fetches GitHub trending. Compound commands with heredoc (e.g.
  `python3 << 'EOF'...EOF && rm -rf /`) are still split correctly — the
  dangerous sub-command is extracted separately and must also satisfy the
  allow list.

---

## [0.2.3] - 2026-04-11

### Fixed
- **Watcher validation at schedule create time**: unknown watcher names are
  now rejected immediately with an actionable error listing all available
  watcher names — the agent can self-correct without waiting for fire time.

### Changed
- **`--connector` removed from `acg schedule create`**: the watcher name
  uniquely identifies the connector; specifying `--connector` was redundant
  and was the root cause of the watcher validation bypass bug.
- **`scheduling-context.md`**: added explicit warning to always use the exact
  watcher name from `acg list` — do not guess or invent names.

---

## [0.2.2] - 2026-04-11

### Changed
- **`JobStore.save()` cleanup**: removed the EBUSY fallback added in 0.2.1 —
  superseded by the `data/` directory mount which allows atomic `rename(2)`
  natively. Drops the unused `errno` import.

---

## [0.2.1] - 2026-04-11

### Fixed
- **Docker EBUSY error**: `JobStore.save()` now falls back to in-place write
  when `rename()` returns `EBUSY` (caused by Docker single-file bind-mounts
  pinning the file inode).
- **`jobs.json` moved to `data/` subdirectory** (`~/.agent-chat-gateway/data/jobs.json`):
  use a directory bind-mount (`./data:/root/.agent-chat-gateway/data`) instead
  of a single-file mount to avoid the EBUSY issue entirely. The `data/`
  directory is pre-created in `Dockerfile.acg` and in `docker-compose.example/`.
  Future persistent runtime files can be added to `data/` without changing
  the Docker volume configuration.

### Migration (Docker users upgrading from 0.2.0)
If you had `./jobs.json` mounted as a single-file volume:
1. `mkdir data && mv jobs.json data/`
2. Update `docker-compose.yml`: replace `- ./jobs.json:/root/.agent-chat-gateway/jobs.json`
   with `- ./data:/root/.agent-chat-gateway/data`
3. `docker compose up -d`

---

## [0.2.0] - 2026-04-10

### Added
- **In-process job scheduler** (`acg schedule`): schedule recurring or one-shot
  agent tasks without leaving the chat. Jobs persist across restarts in
  `~/.agent-chat-gateway/jobs.json` with atomic writes.
- **`acg schedule create`**: create recurring jobs (`--every 1h`, `--every 1d`,
  `--every 1w`) or one-shot reminders (`--in 30m`, `--in 2h`), with optional
  `--times N` run limit and `--tz` timezone support.
- **`acg schedule list`**: display active/paused jobs in a formatted table;
  `--all` includes recently completed jobs.
- **`acg schedule delete / pause / resume`**: full lifecycle management.
- **Direct message injection**: scheduled jobs bypass the Rocket.Chat self-message
  filter entirely — messages are injected directly into the watcher's message
  processor queue as `OWNER`-role messages.
- **Catch-up on restart**: all missed fires are replayed immediately on daemon
  startup, with correct run-count tracking.
- **`scheduling-context.md`**: built-in context file auto-injected into every
  agent session, teaching the agent the `acg schedule` CLI commands.
- **Thread-safe `JobStore`**: `threading.Lock` + copy-on-write pattern ensures
  concurrent reads/writes from `asyncio.to_thread()` workers are safe.
- **TTL-based completed job purge**: completed jobs are automatically removed
  after `scheduler.completed_job_ttl_days` (default 7 days).
- **`gateway/core/tz_utils.py`**: cross-platform IANA timezone detection utility.
- **New dependency**: `croniter>=2.0.0` for cron expression parsing.

### Changed
- Built-in context files (`rc-gateway-context.md`, `scheduling-context.md`)
  moved from `contexts/` to `gateway/contexts/` (shipped inside the Python
  package) so they are always available regardless of install method.
- `config.py`: built-in context files are now auto-injected at Layer 0 for all
  connectors; no manual `context_inject_files` entry needed for the defaults.

---

## [0.1.9] - 2026-04-06

### Changed
- Re-release of 0.1.8 to fix PyPI publish after history rewrite removed
  `docker_env/` (which contained sensitive data) from all prior commits.
  No functional code changes from 0.1.8.

---

## [0.1.8] - 2026-04-06

### Added
- **Docker support**: `Dockerfile.acg`, `docker/entrypoint.acg.sh`, and
  `docker/docker-compose.example/` for deploying ACG via Docker. The image
  is published to `ghcr.io/hammermei/agent-chat-gateway` on every release.
- **GitHub Container Registry**: `.github/workflows/docker.yml` builds and
  pushes `linux/amd64` + `linux/arm64` images on every `v*` tag.

---

## [0.1.7] - 2026-04-06

### Fixed
- **OpenCode bash permission bypass**: OpenCode's default permission ruleset
  uses `"*": "allow"`, which caused all bash commands to run without emitting
  a `permission.asked` SSE event, completely bypassing ACG's permission broker.
  ACG now injects `bash["*"] = "ask"` via `OPENCODE_CONFIG_CONTENT` at sidecar
  startup so that bash tool calls are properly intercepted and enforced by
  `owner_allowed_tools` / `guest_allowed_tools`. A set of read-only git commands
  and `agent-chat-gateway send` are pre-approved as safe defaults. Users who
  explicitly set a `"*"` catch-all in their own `OPENCODE_CONFIG_CONTENT` are
  unaffected.

---

## [0.1.6] - 2026-04-04

### Added
- **OpenCode SSE streaming** (`stream()` method on `OpenCodeBackend`): intermediate
  agent events — tool calls, text deltas, step completions — are now surfaced in
  real time via the `GET /event` SSE endpoint instead of waiting for the full turn
  to complete. Events are consumed via an `asyncio.Queue` background task and yielded
  as `AgentEvent` objects with deduplication and deadline enforcement.
- `_post_message_async()`: new fire-and-forget POST to `/session/{id}/prompt_async`
  (HTTP 202) using a dedicated `_PROMPT_ASYNC_POST_TIMEOUT` internal constant.
- RC typing-indicator is now refreshed periodically during long SSE streaming turns.

### Changed
- `_SSE_QUEUE_POLL_INTERVAL` renamed to `_SSE_QUEUE_MAX_WAIT` to more accurately
  describe its role as an upper bound on `queue.get()` blocking time.
- `has_usage` token sentinel now includes cache token buckets so that cache-only
  turns correctly produce a `TokenUsage` object instead of returning `None`.
- `duration_ms` in `AgentResponse` is coerced to `int` (or `None`) from the HTTP
  response; the SSE path explicitly does not populate this field.
- All error messages across the OpenCode adapter are now sanitized: no raw exception
  strings, response bodies, or internal host:port values appear in user-facing errors.

### Fixed
- `base_url` is captured before spawning the SSE background task to eliminate a
  race with concurrent `stop()` calls that could null out `self._base_url`.
- `assert` statement replaced with `if/raise` for the SSE handshake invariant check
  (bare asserts are stripped under Python `-O` optimization flag).
- Token accumulator fields (`input_tokens`, `output_tokens`, etc.) now apply
  `int()` coercion in both SSE and HTTP parse paths, preventing silent float
  violations of `TokenUsage`'s `int` type contract.
- `create_session` no longer includes the raw API response dict in `RuntimeError`
  messages; raw body is logged at `DEBUG` level instead.

---

## [0.1.5] - 2026-04-01

### Added
- Context files (`contexts/`) are now copied to `~/.agent-chat-gateway/contexts/`
  on install so that `config.yaml` path references resolve correctly without
  pointing into the git repo.
- `upgrade` now syncs context files after `git pull` with smart merge:
  unchanged user copies are overwritten; user-modified copies are saved as
  `<name>.default` with a warning to merge manually.

### Changed
- `config.example.yaml`: moved `contexts/rc-gateway-context.md` from
  agent-level to connector-level `context_inject_files` so it is shared
  across all agents using that connector.
- `onboard.py`: generated config now sets connector-level
  `context_inject_files` (was incorrectly empty before).

### Fixed
- `install.sh`: `RUNTIME_DIR` is now defined before the context copy block
  (was referenced before assignment in the previous release).

---

## [0.1.4] - 2026-04-01

### Fixed
- `install.sh`: always write `install_meta.json` so that `upgrade` works even
  when `--no-onboard` skips the interactive wizard.
- `upgrade`: resolve `uv` via common fallback paths (`~/.local/bin/uv`,
  `~/.cargo/bin/uv`) when it is absent from PATH — common in SSH sessions.

---

## [0.1.3] - 2026-04-01

### Added
- Agent can now send files or attachments to Rocket.Chat by running
  `agent-chat-gateway send <room> --attach /path/to/file` directly.
  Added Bash allow-rule (`agent-chat-gateway\s+send\s+.*`) to
  `config.example.yaml` for both owner and guest tool lists (Claude and
  OpenCode sections), and documented the pattern in
  `contexts/rc-gateway-context.md`.
- Added `--no-onboard` flag to `install.sh` for agent-driven installs that
  skip the interactive onboarding wizard.
- Installer now informs the user of the executable location and the shell
  source command needed to activate it post-install.

### Fixed
- OpenCode adapter: gracefully handle empty body and non-JSON API responses
  instead of crashing with an unhandled exception.
- Installer: install `uv` first, then use it to install Python 3.12 when the
  system Python is too old.

### Changed
- `install.sh` now clones the repo into `~/.agent-chat-gateway/repo` instead
  of directly into `~/`.

### Docs
- Clarify `working_directory` as the project folder; default to current
  directory when omitted.
- Add PATH setup step for pip-installed packages.

---

## [0.1.2] - 2026-03-30

### Fixed
- `upgrade` command: detect pip-installed packages and run
  `pip install --upgrade agent-chat-gateway` automatically.

### Docs
- Promote AI-guided install path, add git prerequisite note, make
  `install-agent.md` more agent-friendly.

---

## [0.1.1] - 2026-03-30

### Fixed
- Move dependencies into `[project]` section in `pyproject.toml`.
- Resolve all ruff lint violations and pre-existing `PID_FILE` import error.

---

## [0.1.0] - Initial release

First public release of agent-chat-gateway.
