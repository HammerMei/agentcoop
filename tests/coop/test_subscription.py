"""Thread subscription (docs/design/agent-participation.md §3.2, §6): a bot's own mode
in a thread. ``subscribed`` wakes it for every post there as a pick would; ``unsubscribed``
keeps the classifier from waking it; an @mention and the catch-up work in every mode."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from coop.errors import InvalidReply, RefusedSend
from coop.room.hint import render_hint
from coop.room.model import Decision, Reply
from coop.room.store import dump_room, load_room
from coop.wire import decode_wake, encode_wake
from tests.coop.helpers import FAST, Sandbox, Script, ScriptedClassifier, item, replies, reply

PICK_A = ScriptedClassifier(default=Decision(add=("a",)), latency=0.5)
NO_CATCH_UP = replace(FAST, catch_up_idle_seconds=0)


def subscribing(mode: str = "subscribed", bot: str = "a", **match) -> Script:
    """``bot`` answers its first addressed turn and sets its mode on that send."""
    return Script().on(reply(["H"], "on it", subscription=mode), bot=bot, source="addressed", once=True, **match)


async def joined(sb: Sandbox, bot: str = "a", thread: str = "t1") -> None:
    await sb.human(f"@{bot} can you look at this?", thread)
    await sb.run(3)


def offered(sb: Sandbox) -> list[str]:
    return [m.username for m in sb.classifier.calls[-1].agents]


# ── subscribed ──────────────────────────────────────────────────────────────


async def test_a_subscribed_bot_is_woken_by_a_post_the_classifier_would_not_pick_it_for():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    assert sb.gw.subscription("a", "t1") == "subscribed"
    await sb.human("wake succeeded", "t1")
    await sb.run(3)
    turn = sb.trace.last("turn_start", bot="a")
    assert turn.source == "subscribed" and turn.exempt is False
    assert "a" not in offered(sb) and {"b", "c"} <= set(offered(sb))  # not asked about the subscribed bot
    assert sb.bot.turns[-1].hint.group_of("t1").group == "must-reply"  # owed an answer, as a pick is
    assert sb.trace.last("turn_end", bot="a").outcome == "normal"  # and `done --answered` is one
    assert sb.trace.count("turn_start", bot="b") == 0


async def test_the_subscription_is_to_one_thread():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("something else entirely", "t2")
    await sb.run(3)
    assert sb.trace.count("turn_start", bot="a") == 1


async def test_a_subscribed_wake_waits_behind_the_rate_limit_and_starts_when_it_lifts():
    sb = Sandbox(script=subscribing(), params=replace(NO_CATCH_UP, rate_limit_posts=1))
    await joined(sb)  # a's own post fills the window
    await sb.post("b", "@H an aside", "t1")
    await sb.run(3)
    assert sb.trace.last("turn_held", bot="a").gate == "rate_posts"
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 0
    await sb.run(400)  # the window empties; the sweep starts it
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 1


async def test_a_subscribed_wake_is_held_by_a_mute_and_by_a_pause():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("mute: @a", "t1")
    await sb.post("b", "@H an aside", "t1")
    await sb.run(3)
    assert sb.trace.last("turn_held", bot="a").gate == "mute"
    await sb.human("unmute: @a", "t1")
    sb.gw.pause("a")
    await sb.run(15)
    assert sb.trace.last("turn_held", bot="a").gate == "paused"
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 0
    sb.gw.resume("a")
    await sb.run(3)
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 1


async def test_posts_that_arrive_during_a_subscribed_bots_turn_make_one_wake_after_it():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP, duration=5)
    await joined(sb)
    await sb.run(5)
    await sb.human("step one done", "t1")
    await sb.run(1)  # a's turn is open for four more seconds
    await sb.human("step two done", "t1")
    await sb.human("step three done", "t1")
    await sb.run(30)
    turns = sb.turns("a", "subscribed")
    assert len(turns) == 2 and len(turns[1].delivered) == 2


@pytest.mark.parametrize("enforce", [True, False])
async def test_two_subscribed_bots_stop_when_one_ends_its_turn_without_a_post(enforce):
    script = (Script().on(reply(["H"], "on it", subscription="subscribed"), source="addressed")
              .on(reply(["H"], "one more thing"), bot="a", source="subscribed", once=True))
    sb = Sandbox(bots=("a", "b"), script=script, params=replace(NO_CATCH_UP, enforce=enforce))
    await sb.human("@a @b both of you, please", "t1")
    await sb.run(60)
    # a posts once more on b's reply; b is woken by it and closes with nothing; nobody is woken again
    assert len(sb.posts_by("a")) == 2 and len(sb.posts_by("b")) == 1
    started = sb.trace.count("turn_start")
    await sb.run(300)
    assert sb.trace.count("turn_start") == started


async def test_two_subscribed_bots_that_always_post_stop_at_the_rate_limit_where_the_room_enforces():
    script = (Script().on(reply(["H"], "on it", subscription="subscribed"), source="addressed")
              .on(reply(["H"], "and another thing"), source="subscribed"))
    sb = Sandbox(bots=("a", "b"), script=script, params=replace(NO_CATCH_UP, rate_limit_seconds=10_000))
    await sb.human("@a @b both of you, please", "t1")
    await sb.run(200)
    assert len(sb.posts_by("a")) + len(sb.posts_by("b")) == FAST.rate_limit_posts
    assert sb.trace.last("turn_held").gate == "rate_posts"


# ── unsubscribed ────────────────────────────────────────────────────────────


async def test_an_unsubscribed_bot_is_not_picked_is_not_offered_and_is_still_woken_by_a_mention():
    sb = Sandbox(script=subscribing("unsubscribed").on(reply(["H"], "yes?"), bot="a", source="addressed"),
                 classifier=ScriptedClassifier(default=Decision(add=("a",)), latency=0.5), params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("who can look at the deploy?", "t1")
    await sb.run(3)
    assert sb.trace.count("turn_start", bot="a") == 1 and "a" not in offered(sb)
    await sb.human("@a you, please", "t1")
    await sb.run(3)
    assert sb.trace.last("turn_start", bot="a").source == "addressed"
    await sb.human("who can look at the deploy?", "t2")  # another thread: the classifier's again
    await sb.run(3)
    assert sb.trace.last("turn_start", bot="a").source == "picked"


async def test_an_unsubscribed_bots_catch_up_still_delivers_the_thread():
    sb = Sandbox(script=subscribing("unsubscribed"))
    await joined(sb)
    await sb.human("for the record, it was the cache", "t1")
    await sb.run(100)
    turn = sb.trace.last("turn_start", bot="a")
    assert turn.source == "catch-up" and turn.thread == "t1" and len(turn.delivered) == 1


async def test_unsubscribing_on_a_done_stops_a_pick_already_decided_during_that_turn():
    """The classifier picked the bot for a post that arrived while its turn was open; the
    turn's ``done`` unsubscribes; the cached decision starts nothing."""
    script = Script().on(replies(item("t1", done=True, subscription="unsubscribed")), bot="a", source="picked", once=True)
    sb = Sandbox(script=script, classifier=ScriptedClassifier(default=Decision(add=("a",)), latency=0.5),
                 params=NO_CATCH_UP, duration=5)
    await sb.human("who can look at the deploy?", "t1")
    await sb.run(2)  # a's picked turn is open
    await sb.human("anyone?", "t1")
    await sb.run(2)  # decided for a, held by its open turn
    assert sb.trace.last("turn_held", bot="a").gate == "one_turn"
    await sb.run(60)
    assert sb.gw.subscription("a", "t1") == "unsubscribed"
    assert sb.trace.count("turn_start", bot="a") == 1


async def test_the_fallback_for_a_failed_classifier_call_starts_no_unsubscribed_bot():
    sb = Sandbox(script=subscribing("unsubscribed"), params=replace(NO_CATCH_UP, classifier_fallback="everyone", classifier_retries=0))
    await joined(sb)
    post = await sb.human("who can look at the deploy?", "t1")
    sb.classifier.failures[post.id] = 1  # the call is already scheduled; it fails
    await sb.run(3)
    assert sb.trace.last("classifier_decision").fallback == "everyone"
    assert sb.trace.count("turn_start", bot="a") == 1 and sb.trace.count("turn_start", bot="b", source="picked") == 1


# ── changing the mode ───────────────────────────────────────────────────────


async def test_the_mode_changes_on_a_send_and_on_a_done_and_the_trace_says_how():
    script = subscribing().on(replies(item("t1", done=True, subscription="default")), bot="a", source="subscribed")
    sb = Sandbox(script=script, params=NO_CATCH_UP)
    await joined(sb)
    first = sb.trace.last("subscription_changed", bot="a")
    assert (first.thread, first.fields["from"], first.to, first.via) == ("t1", "default", "subscribed", "send")
    assert first.wake == sb.trace.last("turn_start", bot="a").wake
    await sb.human("wake succeeded", "t1")
    await sb.run(3)
    second = sb.trace.last("subscription_changed", bot="a")
    assert (second.fields["from"], second.to, second.via) == ("subscribed", "default", "done")
    assert sb.gw.subscription("a", "t1") is None
    await sb.human("and another", "t1")
    await sb.run(3)
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 1


async def test_a_mode_that_is_already_the_threads_is_not_a_change():
    script = Script().on(reply(["H"], "on it", subscription="subscribed"), bot="a", source="addressed")
    sb = Sandbox(script=script, params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("@a again", "t1")
    await sb.run(3)
    assert sb.trace.count("subscription_changed") == 1


async def test_a_send_outside_a_wake_may_subscribe_to_the_thread_it_opens():
    sb = Sandbox(params=NO_CATCH_UP)
    sent = await sb.gw.send("a", Reply(thread=None, to=["H"], text="@H the nightly report", subscription="subscribed"))
    assert sb.gw.subscription("a", sent.post.thread) == "subscribed"
    change = sb.trace.last("subscription_changed", bot="a")
    assert change.via == "send" and change.wake is None
    await sb.human("thanks, what about the failures?", sent.post.thread)
    await sb.run(3)
    assert sb.trace.last("turn_start", bot="a").source == "subscribed"


async def test_a_refused_send_and_a_refused_done_change_no_mode():
    script = Script().on(replies(item("t2", done=True, subscription="subscribed")), bot="a", source="addressed")
    sb = Sandbox(script=script, params=NO_CATCH_UP)
    await sb.human("mute: @a", "t1")
    with pytest.raises(RefusedSend):  # the thread is muted for it, and the room enforces
        await sb.gw.send("a", Reply(thread="t1", to=["H"], text="@H still here", subscription="subscribed"))
    assert sb.gw.subscription("a", "t1") is None
    await sb.human("news", "t2")
    await sb.human("@a over here", "t3")  # t3 is must-reply; the done names only t2
    await sb.run(5)
    assert sb.trace.count("done_refused", bot="a") >= 1  # and again on the retry: refused each time
    assert sb.gw.subscription("a", "t2") is None and sb.trace.count("subscription_changed") == 0


async def test_an_unknown_mode_or_thread_is_a_malformed_request_and_nothing_moves():
    sb = Sandbox(params=NO_CATCH_UP, attach_agent=False)
    await sb.human("@a hello", "t1")
    wake = sb.gateway.poll("a")
    sb.gateway.read("a", wake.wake_id)
    with pytest.raises(InvalidReply, match="'following' is not one of subscribed, default, unsubscribed"):
        await sb.gw.send("a", Reply(thread="t1", to=["H"], text="hi", wake_id=wake.wake_id, subscription="following"))
    with pytest.raises(InvalidReply, match="no thread 'nowhere' in this room"):
        await sb.gw.done("a", wake.wake_id, answered=("t1",), subscriptions={"nowhere": "subscribed"})
    assert not sb.posts_by("a") and sb.trace.count("turn_end") == 0  # the turn is still open
    assert await sb.gw.done("a", wake.wake_id, answered=("t1",), subscriptions={"t1": "subscribed"})
    assert sb.gw.subscription("a", "t1") == "subscribed"


async def test_a_failed_done_changes_no_mode():
    sb = Sandbox(params=NO_CATCH_UP, attach_agent=False)
    await sb.human("@a hello", "t1")
    wake = sb.gateway.poll("a")
    await sb.gw.done("a", wake.wake_id, failed="crashed", subscriptions={"t1": "subscribed"})
    assert sb.gw.subscription("a", "t1") is None


async def test_a_misrouted_verdict_on_a_subscribed_wake_is_accepted_and_recorded_as_ignored():
    sb = Sandbox(params=NO_CATCH_UP, attach_agent=False)
    await sb.human("@a hello", "t1")
    wake = sb.gateway.poll("a")
    sb.gateway.read("a", wake.wake_id)
    await sb.gw.done("a", wake.wake_id, answered=("t1",), subscriptions={"t1": "subscribed"})
    await sb.human("wake succeeded", "t1")
    wake = sb.gateway.poll("a")
    sb.gateway.read("a", wake.wake_id)
    assert await sb.gw.done("a", wake.wake_id, answered=("t1",), misrouted="not mine")
    end = sb.trace.last("turn_end", bot="a")
    assert end.outcome == "normal" and end.misrouted_ignored == "subscribed" and "misrouted" not in end.fields


# ── what the agent and the operator are told ────────────────────────────────


async def test_the_hint_names_the_mode_of_a_delivered_thread_and_the_wire_carries_it():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("wake succeeded", "t1")
    await sb.human("unrelated", "t2")
    await sb.run(3)
    wake = sb.bot.turns[-1].wake
    assert wake.hint.group_of("t1").subscription == "subscribed"
    assert "- t1: must-reply (4 posts, 400 words left) [you are subscribed]" in render_hint(wake.hint)
    assert "You are subscribed to t1, so every post there wakes you" in render_hint(wake.hint)
    again = decode_wake(json.loads(json.dumps(encode_wake(wake))))
    assert again.hint == wake.hint and again.source == "subscribed"


async def test_status_counts_a_bots_modes():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("@b look", "t2")
    await sb.run(3)
    await sb.gw.send("a", Reply(thread="t2", to=["H"], text="@H not mine", subscription="unsubscribed"))
    status = sb.gw.status()["bots"]
    assert (status["a"]["subscribed"], status["a"]["unsubscribed"]) == (1, 1)
    assert (status["b"]["subscribed"], status["b"]["unsubscribed"]) == (0, 0)


# ── lifetime ────────────────────────────────────────────────────────────────


async def test_the_mode_is_saved_survives_a_commit_and_is_restored():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("@a hello", "t9")  # a later commit prunes default threads: t1 is not one
    await sb.run(3)
    data = json.loads(json.dumps(dump_room(sb.gw)))
    assert data["threads"]["t1"]["subscriptions"] == {"a": "subscribed"}
    fresh = Sandbox(params=NO_CATCH_UP).gw
    load_room(fresh, data)
    assert fresh.subscription("a", "t1") == "subscribed" and dump_room(fresh) == dump_room(sb.gw)


async def test_a_document_from_before_subscriptions_loads_and_one_loaded_before_the_bot_is_hosted_keeps_it():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    data = json.loads(json.dumps(dump_room(sb.gw)))
    early = Sandbox(bots=("b", "c"), params=NO_CATCH_UP).gw  # the daemon loads threads before it hosts a bot
    load_room(early, data)
    assert early.settings["t1"].subscriptions == {"a": "subscribed"}
    del data["threads"]["t1"]["subscriptions"]
    data["threads"]["t1"]["limit_posts"] = 3
    old = Sandbox(params=NO_CATCH_UP).gw
    load_room(old, data)
    assert old.subscription("a", "t1") is None


async def test_the_mode_expires_with_the_threads_settings_and_the_trace_says_so():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)  # control_ttl_days=1
    await joined(sb)
    await sb.run(90_000)
    await sb.human("is anyone still on this?", "t1")
    await sb.run(3)
    expired = sb.trace.last("subscription_expired")
    assert (expired.bot, expired.thread, expired.was) == ("a", "t1", "subscribed")
    assert sb.gw.subscription("a", "t1") is None
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 0


async def test_the_mode_goes_with_an_archived_thread_and_with_a_bot_no_longer_hosted():
    script = Script().on(reply(["H"], "on it", subscription="subscribed"), source="addressed")
    sb = Sandbox(script=script, params=NO_CATCH_UP)
    await joined(sb, "a", "t1")
    await joined(sb, "a", "t2")
    await joined(sb, "b", "t2")
    await sb.archive("t1")
    assert "t1" not in sb.gw.settings
    await sb.gw.remove_hosted("a")
    assert sb.gw.settings["t2"].subscriptions == {"b": "subscribed"}


async def test_the_mode_expires_at_the_first_post_after_the_ttl_where_nothing_looked_at_the_thread_before():
    sb = Sandbox(script=subscribing(), params=replace(NO_CATCH_UP, sweep_interval_seconds=0))
    await joined(sb)
    await sb.run(90_000)
    await sb.human("is anyone still on this?", "t1")
    await sb.run(3)
    assert sb.trace.count("subscription_expired", bot="a", thread="t1", was="subscribed") == 1
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 0


async def test_a_control_only_post_wakes_no_subscribed_bot_at_arrival_or_at_the_sweep():
    sb = Sandbox(script=subscribing(), params=NO_CATCH_UP)
    await joined(sb)
    await sb.human("mute: @b", "t1")
    await sb.run(30)
    assert sb.trace.count("turn_start", bot="a", source="subscribed") == 0


async def test_a_mode_set_on_a_done_in_a_thread_no_control_touched_is_as_old_as_the_threads_last_post():
    """The turn's commit prunes the thread's default entry before the mode is applied: the
    lifetime is still counted from the last post, not from the ``done``."""
    script = Script().on(replies(item("t1", done=True, subscription="unsubscribed")), bot="a", source="picked")
    sb = Sandbox(script=script, classifier=ScriptedClassifier(default=Decision(add=("a",)), latency=0.5), params=NO_CATCH_UP,
                 duration=500)
    await sb.human("who can look at the deploy?", "t1")  # t = 0
    await sb.run(600)  # a's done lands 500 s after the post
    assert sb.gw.subscription("a", "t1") == "unsubscribed" and sb.gw.settings["t1"].last_activity == 0
    await sb.run(86_400 - 600 + 10)  # a day after the post, less than a day after the done
    await sb.human("who can look at the deploy now?", "t1")
    await sb.run(5)
    assert sb.trace.count("subscription_expired", bot="a", thread="t1") == 1
    assert sb.trace.count("turn_start", bot="a", source="picked") == 2


async def test_a_done_that_sets_several_modes_saves_the_room_once():
    sb = Sandbox(params=NO_CATCH_UP, attach_agent=False)
    for thread in ("t1", "t2", "t3"):
        await sb.human("news", thread)
    await sb.human("@a hello", "t4")
    wake = sb.gateway.poll("a")
    sb.gateway.read("a", wake.wake_id)
    saves = []
    sb.gw.on_change = lambda: saves.append(sb.trace.count("subscription_changed"))
    await sb.gw.done("a", wake.wake_id, answered=("t4",), subscriptions={"t1": "subscribed", "t2": "unsubscribed", "t3": "default"})
    assert saves == [0, 2]  # the commit, then the two changes together; t3 was already default
