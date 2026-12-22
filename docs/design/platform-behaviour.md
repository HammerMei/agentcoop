# Verified platform behaviour

What the connectors depend on, checked against a live Rocket.Chat and Mattermost.
Section numbers (6.1 to 6.5) are kept from the v1 design document this was lifted
from, because code comments and probe scripts cite them. `tests/unit/test_e2e_platform_pins.py`
fails when the E2E compose pins a different server version than the one stated here.

Both connector assumptions were resolved against a live Rocket.Chat and
Mattermost instance. Reproducible with `scripts/probe_a1_rc.py`,
`scripts/probe_a1_rc_followup.py`, `scripts/probe_a2_mm.py`,
`scripts/probe_group_dm_and_teams.py` and
`scripts/probe_rc_dm_immutability.py` — kept so each finding can be re-checked
against a different server version rather than trusted indefinitely.

Versions tested: **Rocket.Chat 8.5.1** and **Mattermost 11.7.0**.

**Re-verified 2026-08-20** against the E2E stack, which now pins the same
8.5.1 rather than the 6.12 it had been running (`make e2e-probe` reruns
`probe_a1_rc.py` against it, so this is a command rather than an
archaeology exercise). Every §6.1 row below still held: the literal
`__my_messages__` eventName, `len(args) == 2`, the access object carrying
`roomParticipant`/`roomType`/`roomName`, `roomParticipant: false` for a
readable non-member room, own messages delivered, and raw `roomType`
letters.

One refinement the original probe did not separate: **system messages are
delivered for rooms the account is a MEMBER of, and were not observed for a
non-member room.** Confirmed by kicking and re-adding a user in a member
room, which produced `t: "ru"` then `t: "au"` frames, while the same event
in a non-member room produced none (with `Hide_System_Messages` empty, so
nothing was being suppressed). This does not change what the runtime must
do — the `t`-field filter is still required, because the member-room case
is the one that reaches a live watcher — it only narrows where the traffic
comes from.

### 6.1 Rocket.Chat: `__my_messages__` works, and carries what routing needs

The subscription is accepted (`ready`, never `nosub`) and delivers messages
for rooms the account never per-room-subscribed to. Frame shape:

```json
{"msg":"changed","collection":"stream-room-messages","id":"id",
 "fields":{"eventName":"__my_messages__",
           "args":[ {...message...},
                    {"roomParticipant":true,"roomType":"p","roomName":"sandbox"} ]}}
```

| Observed | Design consequence |
|---|---|
| `fields.eventName` is the **literal** `"__my_messages__"`, not the originating room id | **The key-space split is required.** Current fan-out reads `eventName or rid` with eventName winning, so every room would collapse onto one queue and worker. |
| `args` has length 2 — message first, access object second | `args[0]` parsing survives unchanged; `args[1]` must be threaded through rather than discarded. |
| The access object carries `roomParticipant`, `roomType` **and** `roomName` | **No by-id REST resolver is needed on the routing path** for channels and groups — type and name arrive with the message. |
| For a DM the access object is `{"roomParticipant":true,"roomType":"d"}` — **`roomName` is absent** | A DM has no name to carry, so a display identity must be resolved another way (REST lookup, or derived from the sender). This is the one case that still needs a resolver. |
| `roomParticipant` is `true` for a room the account belongs to and `false` for a public channel it can merely read | This is the membership gate, server-computed per message, exactly as needed. |
| Own messages **are** delivered | Own-message filtering is required (already present). |
| System messages **are** delivered — observed `t: "au"` for a member-added event | **A `t`-field filter is required on the live path.** Only the REST history path filters system messages today; under subscribe-all every join/leave/rename in every readable room arrives. |
| `roomType` uses Rocket.Chat's raw letters: `c` public channel, `p` private group, `d` direct | Needs mapping to the internal `channel`/`group`/`dm` vocabulary that history fetching depends on. |
| Second `sub` parameter `false` (what AgentCoop sends) vs `true` (what Rocket.Chat's own SDK sends) | No observable difference in the emitted frames. No change needed. |

#### Subscribe-all: the stream's lifecycle, and what depends on it

Written after six review rounds on the implementation, every one of which found a
consequence of the previous round's fix. The findings were not unrelated: switching
delivery to one stream introduces a **state machine** and a set of invariants that hold
across it, and discovering those one review at a time is how the same defect keeps coming
back wearing a different hat. Stated here so the code can be checked against a model
rather than against the last thing someone noticed.

**States**, per connector:

| State | Meaning | Who is subscribed | Who delivers |
|---|---|---|---|
| **absent** | no router registered; nothing wants the stream | each tracked room | its own subscription |
| **wanted** | a router exists, the stream is intended | — | — |
| **live** | the server confirmed and has not stopped it | the stream | the stream, for every room |
| **lost** | wanted but not live: refused, timed out, stopped, or the socket dropped | each tracked room | its own subscription |

Transitions: `absent → wanted` when a router is registered; `wanted → live` on a `ready`
**that still stands when the caller acts on it** (invariant 7);
`live → lost` on `nosub` for the stream id, on a socket drop, or on an explicit stop;
`lost → live` on a successful resubscribe. **Intent is not a state that failure clears** —
only `disconnect` returns a connector to `absent`.

**Invariants**, each of which a review round found violated:

1. **Exactly one delivery path per tracked room.** Never both — a room subscribed while
   the stream is live receives every message twice, and message-id dedup hides the second
   dispatch but not the queue slot it occupies. Never neither — a room whose subscription
   was released when the stream went live, and never restored when it went lost, receives
   nothing at all and looks healthy.
2. **Liveness is a transport fact, never a copy.** A connector-side flag saying the stream
   is live disagrees with reality the moment a restore fails, and a watcher added in that
   window registers a callback for a room nobody subscribed to.
3. **Intent survives failure; only the subscription id is per-attempt.** Recording intent
   on success means one transient failure leaves a connector on per-room delivery for the
   rest of its life, having asked for the stream exactly once.
4. **`live → lost` is not complete until every tracked room has its own subscription.**
   The transition is the point at which delivery would otherwise stop silently. Of the
   three ways it happens, only the socket drop reconnects — a `nosub` for a confirmed
   stream leaves a healthy socket, so nothing else will notice and nothing else will
   recover it.

   Completing the transition restores *delivery*; it does not recover what the gap lost.
   Between the stream stopping and the per-room confirmations, messages to tracked rooms
   reached nobody, and that is an outage whether or not a socket went down with it. The
   history replay therefore runs after this recovery exactly as it does after a reconnect —
   restoring delivery and recovering the outage are two separate obligations, and a path
   that discharges only the first loses messages quietly.
5. **Replay may not assume membership.** The access object — and with it
   `roomParticipant` — exists only on live-stream frames. History fetched after an outage
   carries none, and the removal itself is a system event the history filter drops. So a
   bot removed from a room *during* an outage replays that room's missed messages as
   though nothing happened. **Membership must be revalidated per room before replay is
   dispatched**, not inferred from what the live path happened to see.

   It is read from the account's subscription record for the room
   (`subscriptions.getOne`), which is what Rocket.Chat removes on leaving or being kicked;
   a *hidden* room keeps its record and is still membership. A room with no record is a
   **200 with a null subscription** — verified against the endpoint's handler, which is a
   plain `success({subscription: findOneByRoomIdAndUserId(...)})`, and against its own
   end-to-end tests; its declared failures are 400 for a malformed request and 401 for
   authentication, neither of which says anything about membership. So an HTTP error is
   **unknown**, and must stay unknown: answering "not a member" there would let an auth
   failure close the replay window and drop the watermark, which is silent message loss
   caused by an unrelated defect. That is the
   safe direction to be wrong in: a message withheld can still be read in the room it was
   sent to, and one sent to a room the agent was removed from cannot be taken back.
6. **The replay boundary is where delivery stopped, not where replay starts.** Rooms are
   resubscribed one at a time, so the first is live again while the last is still
   confirming — and a message arriving in that window is dispatched at once and moves that
   room's watermark past the whole outage. Replay, reading the watermark when it finally
   runs, then asks for history *after* the gap and never fetches it. The boundary must be
   captured while nothing is subscribed, before either the stream restore or the first
   per-room `sub`, and carried into the replay. Freezing the watermark instead would break
   live dedup during the recovery; the two marks are separate facts and both are needed.

   A boundary is spent when the window it names has been **dispatched**, not when it was
   fetched and not when a replay was attempted. Fetching a batch is not reading it: a
   shutdown or a second disconnect cancelling the loop midway leaves the tail
   unprocessed, and the restored live traffic has already moved the watermark past it, so
   a boundary cleared at fetch time makes the next recovery skip that tail for good.

   And a window may not span membership epochs — at **both** marks a delivery leaves
   behind, not only the watermark. A delivery still running when the removal lands writes
   twice: the cursor it commits on acceptance, and the window it claims when the processor
   hands the message back. Guarding one of them leaves the other pointing a later replay
   below the removal, which is the worse of the two, since it is the mark a replay reads.

   A *confirmed* removal closes it —
   otherwise an account that is later re-added replays from before it was removed and
   delivers everything said while it was not in the room, which the rejected-id window
   cannot prevent because those messages were never seen live at all. Unknown membership
   is not removal and still keeps the window open.

   Closing it means dropping the watermark as well, not only the boundary. The watermark
   *is* the fallback boundary, and it is frozen at the moment of removal — the live
   membership gate remembers a rejected id without advancing it — so a reconnect arriving
   before the first post-re-add message would snapshot that frozen value and replay the
   whole time away regardless. An empty watermark means for a re-added room exactly what
   it means for one seen for the first time: no window, and no ts-dedup until live traffic
   establishes one. The two ways a replay declines — membership unknown, the history fetch
   failing — are both correlated with the outage, since the network has only just come
   back, so they are the likely path rather than the exotic one; clearing the mark there
   would close a gap nobody looked at. For the same reason a new outage does not overwrite
   an unread boundary: the older mark covers both windows, and dedup bounds the cost.

   Because the window is never narrowed, **the timestamp cannot say who is owed a read of
   it, and a count of claims has to.** A live message handed back for capacity while a
   replay is dispatching claims the very window that replay is reading, so the value it
   writes back is the one already there. A batch that compares the boundary it snapshotted
   against the boundary it finds therefore sees "unchanged" in exactly the case the
   comparison exists to catch, closes the window, and the next accepted message moves the
   watermark past the handed-back message for good. Every claim increments a counter, and
   a window is closed only against a count read before the claim could have happened — at
   *both* sites that can decide a replay has read it, the dispatched batch and the fetch
   that came back empty, since a REST round trip is ample room for a hand-back.
7. **A confirmation is only as good as the transport's last word about it.** `ready` and
   `nosub` for the same subscription can arrive in one batch of frames, and the receive
   loop processes both before the coroutine awaiting the confirmation is scheduled again —
   resolving a future only *schedules* its waiter, and reading an already-buffered frame
   does not yield. In that window the subscription has an id, a resolved future, and no
   entry in `_stream_sub_id`: the rejection path sees a future with nothing left to
   reject, and the stream path does not recognise its own subscription. So the id has to
   be published *before* the wait, and the caller has to re-check that its confirmation
   still stands before recording it. Recording a revoked one claims delivery the server
   has already stopped — and the connector releases every per-room subscription on that
   claim.
8. **One recovery, one owner — structurally, not by checklist.** Restoring delivery has a
   single entry point: `_start_recovery(reason, try_stream=…)`, which retires whatever is
   running and installs one task in one slot. A socket drop and a stream terminated under
   a healthy socket differ only in whether the stream is worth asking for again in that
   instant; everything else they did was the same sequence written twice over the same
   state, and every review round on this file found another write in it with no owner.

   Two mechanisms carry the rule where a single sequence cannot reach:

   - **A room has at most one subscription, and installing one releases its predecessor —
     releasing *before* the map records the successor.** The map is the only record of
     what can still be live on the server, so at every await point it must name something
     releasable. The other order leaves it naming an id whose `sub` frame has not gone out
     while the predecessor is live and invisible. This has two sites — the migration loop
     and the install path — and fixing one of them is how the second was found.
     A recovery interrupted partway through releasing them is a normal event now — a
     recovery cancels whatever it displaces — so the next one must not overwrite a mapping
     whose server-side subscription is still live. Untracked is unreleasable: removing the
     watcher would stop only the replacement.
   - **A generation, for work that outlives its starter.** `subscribe_all()` is called
     directly by `start_inbound` as well as from a recovery, so it is not identifiable by
     the slot, and `stop()` retires every attempt at once without knowing any of their
     ids. Each attempt captures the generation and compares before publishing.

   The historical form of this invariant — "an attempt clears only the ids it published, a
   migration releases only the subscription it captured" — is what the structure now makes
   true by construction. It was stated as a checklist first, and three further violations
   followed in the next round alone, in nouns the checklist had not been applied to.

   Recoveries overlap: a socket drop starts a
   replacement while the previous attempt is still unwinding, and a stream lost during a
   migration starts a fallback that touches rooms the migration has already read. So every
   write to shared state names what it owns — an attempt clears only the ids *it*
   published, a migration releases only the subscription id *it* captured, and `stop()`
   owns all of it, being the transport half of `→ absent`. Unconditional clears are how
   the last attempt to finish wins, and the last to finish is not the current one.

   It covers the *task slot* as much as the fields in it: a recovery that displaces
   another stops it first and waits for the cancellation to be observed. Two recoveries
   both reaching the replay callback read the same boundary, and a message id is recorded
   only once its handler finishes — so the visible failure is one message answered twice.

   Two of the three violations that produced this rule were introduced by the fixes for
   the two invariants above it: each added a shared field without adding an owner. That is
   the argument for stating it as a rule and for testing the *surface* — the check that
   `stop()` clears every stream field is derived from the object, so the next field added
   fails locally rather than in a review.
9. **An unknown classification is not a default.** Rocket.Chat cannot distinguish a 1:1
   from a group DM without a lookup, and a failed lookup answering "1:1" is not a
   conservative guess: it lets a group DM be claimed by a `direct: true` rule *and* skip
   the mention gate, so the agent answers everyone in it. Unknown means do not offer the
   room; the next message asks again. (The same rule as §2.4's session identity —
   unverifiable is not verified.)

### 6.2 Mattermost: delivery tracks membership, not readability

The docstring claim holds, verified with an explicit preflight so that "no event"
cannot be confused with "no access".

Readability was established three ways with the probe's **own** token: `GET` on
the channel returned 200 with `type: "O"`, the channel appeared in the team's
public channel list, and the channel's posts were readable. Non-membership was
established by the channel being absent from the probe's own joined-channel list
and by an **admin-token** membership lookup returning 404 — note that the
probe's own membership lookup returns **403**, since a non-member cannot query
even its own membership row, which is why the admin-token check is the
load-bearing one.

Against that setup, a post in the readable-but-not-joined channel produced **no
`posted` event at all** for 12s, a post to a channel the probe belonged to
arrived in ~10ms as a positive control, and — the control that isolates the
variable — adding the probe to that *same* channel and posting again delivered
in ~10ms. Only the membership row changed between silence and delivery, which
rules out a channel-specific quirk.

| Observed | Design consequence |
|---|---|
| No event for a readable-but-not-joined public channel | Delivery **is** the membership signal. No additional membership gate is needed, and the creation path does not need a REST membership check. |
| `data.channel_name`, `data.channel_type` and `data.team_id` are all populated for channel posts | Routing can resolve name, type and team **from the event**, skipping a REST call — which matters for keeping work off the semaphore-held handler path. |
| `data.team_id` is empty for DMs; `broadcast.team_id` is empty always | Use `data.team_id`, and treat empty as "not a team channel" rather than a lookup failure. |
| DM `channel_name` is the opaque `<userid>__<userid>` form, but `channel_display_name` is the counterpart handle — **`@`-prefixed**, e.g. `@alice`. A **group** DM's is the member list and is **not** prefixed (`acg_bot, mmadmin, probe-extra`, §6.4) | Mattermost supplies a usable DM display name where Rocket.Chat does not, and is inconsistent between the two direct kinds. The prefix must be **stripped** on the way into `participants` (`normalize.bare_handle`), or one person ends up with two handles: `<connector>:dm:%40alice` on Mattermost against `<connector>:dm:alice` on Rocket.Chat, since `@` is outside `_LABEL_SAFE` and gets percent-encoded. Strip before testing for emptiness — a display of `"@"` alone would otherwise yield one empty participant and a nameless `dm:` label instead of the room-id digest fallback. Only the event path carries any name at all: REST's `display_name` for a direct channel is the empty string, which is why the membership-add path produces no counterpart rather than a bare one. |
| Own messages and system messages (`system_join_channel`, `system_leave_channel`) are delivered | Both filters are required; the existing non-empty-`type` check covers the system case. |

**Re-verified 2026-08-20** against the E2E stack, which now runs Mattermost
11.7.0 — the same version this section was probed on (`make e2e-probe-mm`
reruns `probe_a2_mm.py` against it). Every row above held as stated, including
the isolation case: no event for the readable-but-not-joined channel, delivery
within milliseconds once the membership row was added.

**But the probe did not catch everything, and that is worth recording.** The
`@` prefix on a DM's `channel_display_name` — now the subject of the row above
— was missed by both the original probe and this re-verification, and was
found afterwards by reading a populated `coop list --all` and
seeing a watcher called `mm-e2e:dm:%40test_user`. The probe prints the raw
event and so contained the evidence all along; nothing asserted anything about
it. The group-DM half of the same field was then confirmed bare (§6.4) by
`probe_group_dm_and_teams.py` on 2026-08-21, after a comment in the connector
had already claimed the opposite. A probe answers the questions it was written
to ask; a field it merely prints is not thereby verified.

This is now also covered **through the runtime**, not only at the platform
level, by `tests/e2e/test_mm_membership_delivery.py`. The distinction is worth
keeping: the probe establishes what Mattermost does, while the E2E test
establishes that AgentCoop honours it — with a rule that matches the unjoined
channel, an allow-listed poster and a mentioned bot, so that none of those
can account for the silence. A probe that passes while the test fails locates
the regression in AgentCoop; both failing locates it in the platform.

### 6.3 Mattermost: channel names are per-team, DMs are per-account

Two further observations, both with design consequences:

**A channel name is unique only within a team.** Creating `sandbox` in a
second team succeeded while `sandbox` already existed in the first, yielding
two distinct room ids. So `channel name` is not a global identifier on
Mattermost, and a derived display name of the form `<connector>-<channel>` is
unique only because a connector is scoped to exactly one team. That scoping
stops being an organisational preference and becomes load-bearing — see §4.5.

**A direct message belongs to no team and reaches every socket the account
has open.** Observed by opening two independent sessions for one bot account:
a single DM was delivered to **both**, with `team_id` empty on each. A
team-channel post was likewise delivered to both sockets, because the account
belongs to that team.

The channel case is handled by the team gate — a connector scoped to team B
discards a team-A channel event. **The DM case is not**, and it cannot be,
because there is no team to gate on. Two connectors serving two teams with the
same bot account would therefore both create a watcher for the same DM. Since
each connector keys its state by `(connector, room_id)` and writes its own
state file, the two records differ in their connector component and the usual
one-watcher-per-room dedup never sees the collision. The result is two agents
answering one DM — an R4 violation invisible to every existing check. Closed
by §4.5.

### 6.4 Group direct messages, and Mattermost cross-team delivery

**Mattermost distinguishes group DMs; Rocket.Chat does not.**

| | Mattermost group DM | Rocket.Chat group DM |
|---|---|---|
| type on the wire | `channel_type: "G"` — distinct from `"D"` | `roomType: "d"` — **identical to a 1:1** |
| stable identifier | `channel_name` is a stable opaque hash (e.g. `1b4c4b32…`) | none in the frame |
| human-readable name | `channel_display_name` is the member list, e.g. `"glin, probe-bot, probe-extra"` — **not `@`-prefixed**, unlike a 1:1 DM's counterpart (§6.2). Re-observed 2026-08-21 on 11.7.0 as `"acg_bot, mmadmin, probe-extra"` with `scripts/probe_group_dm_and_teams.py` | absent |
| team | empty, as for a 1:1 | n/a |

Two corrections to earlier wording follow. Mattermost group DMs *do* have a
stable identifier — it is `channel_name`, which is opaque and does not move
within an observed session (whether it survives a membership change is still
open, §6.5 — do not rely on it as a durable key until that is confirmed);
what is unstable is `channel_display_name`, since it is derived from the member
list and includes the bot itself. And on Rocket.Chat a group DM is
indistinguishable from a 1:1 **from the frame alone**: the participant list
exists only over REST, so classifying the two requires a lookup per DM room
(cacheable, but a lookup).

**A Rocket.Chat DM's member set is immutable, which is what makes that cache
safe.** On 8.5.1, every route for adding a participant to an existing type-`d`
room is refused on the grounds of the room *type* rather than permissions —
`addUsersToRoom`, the route the web UI itself uses, returns
`error-cant-invite-for-direct-room`; `channels.invite` and `groups.invite` return
`error-room-not-found` because a DM is neither; `im.invite` does not exist.
Removal is refused the same way, so the set cannot shrink either. Instead,
`im.create` is idempotent *per member set*: asking for a different set returns a
**different room id**, and the original 1:1 keeps its own id with two members.
A group DM is therefore a separate room, never a mutated 1:1 — which is why the
kind cache in §2.2 needs no invalidation path.

Two incidental facts, both of which would be easy to assume wrongly: DM room ids
on 8.5.1 are ordinary 24-character ObjectIds, **not** the concatenated-sorted-user-id
form some older material describes, so participants cannot be recovered from the
id; and the member cap is a server setting (`DirectMesssage_maxUsers`, 8 on the
lab).

**Why the distinction has to be kept anyway.** It is not about display names.
`require_mention` is skipped entirely when a room's type is `dm` — on both
platforms — so a group DM classified as a plain DM makes the agent answer
*every* message from *anyone* in that group chat. That is the real cost of
getting the classification wrong, and it is why `group_direct` is a separate
opt-in (§2.7) rather than folded into `direct`.

Consequence for Rocket.Chat: honouring a separate `group_direct` there needs a
participant-count lookup when a DM room is first seen. **That answer never
expires**, per the immutability finding above — a DM cannot gain members, and a
different member set is a different room id — so the cache needs no invalidation
path. An earlier draft of this paragraph said a DM that later gained members
would need re-classifying; that was written before the 8.5.1 probe and describes
a transition the platform does not allow.

**Cross-team delivery is real, and the team gate is load-bearing.** With the
probe account added to a second team, a post in that team's channel arrived on
the same socket, carrying `data.team_id` for the second team. The channel was
also named `sandbox` — the same name as the first team's channel — so a single
socket delivered two *different* rooms whose names are identical. Without the
team gate a connector would derive one watcher name for both, which is the
collision §4.5 exists to prevent, now demonstrated end to end rather than
argued.

### 6.5 Still open

None of these gate the design.

- **Which Rocket.Chat versions support `__my_messages__`, and whether an
  administrator can disable it.** Confirmed working on **8.5**; that is a
  floor, not a range. A refusal arrives as `nosub` at subscribe time, so
  attempting it with a per-room fallback is safe regardless — this only
  decides how long the fallback must be kept.
- **Server-side cost of subscribe-all on a large workspace**, given the access
  check runs per message per subscriber. Not measurable on a lab with no load;
  wants observation on a real deployment before wide rollout.
- **Whether a Mattermost group DM's `channel_name` hash is stable across
  membership changes.** It is stable across the observed session, and its
  construction suggests it is derived from the member set — which would mean
  adding a member yields a *different* channel entirely rather than mutating
  this one. That is exactly how Rocket.Chat behaves (§6.4), which makes it the
  likely answer here too, but it is inference rather than observation. Worth
  confirming before relying on it as a durable key, though `room_id` is the
  actual key regardless (§2.3).
- **Whether Rocket.Chat's refusal to mutate a DM's member set holds on other
  versions.** Established on 8.5.1, at the API level, and the refusals are on
  room type rather than on permissions — so they apply to any caller, including
  an administrator. The kind cache in §2.2 depends on this. If a later version
  permits in-place growth, the cache needs the invalidation hook that section
  identifies; nothing else in the design changes.
