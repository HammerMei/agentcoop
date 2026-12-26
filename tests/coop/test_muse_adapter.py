"""The Muse adapter (adapters/muse/) against the real gateway.

CONTRIBUTING's adapter rule: test against the real gateway, not a fake of
it. So these tests launch the sandbox gateway behind ``Doorbell`` (the
doorbell API on a real loopback port) and drive the adapter exactly as a
Muse host would: the poller long-polls, writes the turn to its inbox, and
the worker answers through the ``muse-coop`` CLI. Nothing here needs a
running deployment or a network beyond loopback; the whole turn is
automated.

The adapter module is loaded by path and imports nothing from ``coop`` (it
is what a third party copies onto their host); only this test module may.
The adapter's HTTP client is synchronous, so its calls run in a thread
while the gateway serves on the event loop, as they would across processes.

Adapter-local behaviour that never reaches the gateway (config refusals,
inbox expiry, rendering) is in tests/unit/test_muse_adapter.py.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from coop.doorbell.tls import server_context
from coop.fingerprint import fingerprint_of_file
from coop.room.clock import AsyncioClock
from coop.room.platform import PlatformError

from .helpers import FAST, Doorbell, Sandbox

ADAPTER = Path(__file__).resolve().parents[2] / "adapters" / "muse" / "muse_coop.py"
spec = importlib.util.spec_from_file_location("muse_coop", ADAPTER)
muse_coop = importlib.util.module_from_spec(spec)
sys.modules["muse_coop"] = muse_coop
spec.loader.exec_module(muse_coop)

TOKENS = {"tok-a": "a"}


@pytest.fixture(autouse=True)
def no_proxy(monkeypatch):
    """Loopback must not go through a proxy the host happens to export."""
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY",
                 "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
async def sb():
    return Sandbox(clock=AsyncioClock(), attach_agent=False, params=FAST)


@pytest.fixture
async def doorbell(sb):
    async with Doorbell(sb.gateway, TOKENS, rules_text="the rules") as server:
        yield server


@pytest.fixture
def config(doorbell, tmp_path):
    return muse_coop.Config(
        gateway=doorbell.url, token="tok-a",
        state_dir=str(tmp_path / "state"), env={},
    )


@pytest.fixture
def state(config):
    return muse_coop.State(config.state_dir)


def client(config):
    return muse_coop.Client(config)


async def off_loop(fn, *args, **kwargs):
    """The adapter is a synchronous process; the gateway is on this loop."""
    return await asyncio.to_thread(fn, *args, **kwargs)


async def poll_once(config, state):
    poller = muse_coop.Poller(client(config), state, wait=0, sleep=lambda s: None)
    await off_loop(poller.step)


async def cli(config, *argv):
    return await off_loop(muse_coop.main, [
        "--gateway", config.gateway, "--token", config.token,
        "--state-dir", str(config.state_dir), *argv,
    ])


async def wake_in_inbox(sb, config, state, text="@a hello", thread="t1"):
    await sb.human(text, thread)
    await poll_once(config, state)
    [pending] = state.pending()
    return json.loads(pending.read_text())


def test_the_adapter_imports_nothing_from_coop():
    source = ADAPTER.read_text()
    assert "import coop" not in source and "from coop" not in source


# ── wake -> read -> inbox ───────────────────────────────────────────────────


async def test_a_wake_is_read_and_written_to_the_inbox(sb, config, state):
    turn = await wake_in_inbox(sb, config, state)
    wake = turn["wake"]
    assert wake["bot"] == "a" and wake["source"] == "addressed"
    assert wake["starting_thread"] == "t1"
    assert [(p["author"], p["author_role"], p["text"]) for p in turn["posts"]] == [
        ("H", "owner", "@a hello")]
    # The poller's read went through the API with the wake id: it is recorded
    # on the lease, so the worker's done is not a no-read failure.
    assert sb.trace.last("read", bot="a", wake=wake["wake_id"]) is not None
    # Rules were fetched on the version change and stored for the worker.
    assert state.rules_version() == sb.gateway.rules_version
    assert (state.root / "rules.md").read_text() == "the rules"
    assert turn["rules_version"] == sb.gateway.rules_version


async def test_rules_are_not_refetched_when_the_version_is_held(sb, config, state):
    state.write_rules(sb.gateway.rules_version, "held rules")
    await wake_in_inbox(sb, config, state)
    assert (state.root / "rules.md").read_text() == "held rules"


@pytest.mark.parametrize("held_offset", [-1, 1])
async def test_rules_are_refetched_on_any_version_difference(
        sb, config, state, held_offset):
    # Older held version: the usual upgrade. Newer held version: a restored
    # gateway carrying an older document. Either difference refetches.
    state.write_rules(sb.gateway.rules_version + held_offset, "stale rules")
    await wake_in_inbox(sb, config, state)
    assert state.rules_version() == sb.gateway.rules_version
    assert (state.root / "rules.md").read_text() == "the rules"


async def test_the_poller_does_not_poll_while_a_turn_is_pending(sb, config, state):
    turn = await wake_in_inbox(sb, config, state)
    await sb.human("@a again", "t2")
    await poll_once(config, state)  # pacing: one turn at a time
    assert [p.stem for p in state.pending()] == [turn["wake"]["wake_id"]]
    assert sb.trace.count("lease_started", bot="a") == 1


# ── send and done, through the CLI the worker runs ──────────────────────────


async def test_send_in_the_thread_then_done_closes_the_turn(sb, config, state):
    turn = await wake_in_inbox(sb, config, state)
    wake_id = turn["wake"]["wake_id"]
    assert await cli(config, "send", "--wake", wake_id, "--thread", "t1",
                     "--to", "H", "hi there") == 0
    assert [(p.thread, p.text) for p in sb.posts_by("a")] == [("t1", "@H hi there")]
    assert await cli(config, "done", "--wake", wake_id) == 0
    assert state.pending() == []  # the inbox clears, so the poller resumes
    assert sb.trace.last("turn_end", bot="a").outcome == "normal"


async def test_an_open_question_is_posted_but_is_not_the_reply_the_thread_is_owed(sb, config, state, capsys):
    turn = await wake_in_inbox(sb, config, state)
    wake_id = turn["wake"]["wake_id"]
    assert await cli(config, "send", "--wake", wake_id, "--thread", "t1",
                     "--open-question", "no bio mentions deploys", "does anyone know the deploy?") == 0
    assert [(p.thread, p.text, p.mentions) for p in sb.posts_by("a")] == [("t1", "does anyone know the deploy?", frozenset())]
    assert sb.trace.last("send", bot="a").open_question == "no bio mentions deploys"
    assert await cli(config, "done", "--wake", wake_id) == 1  # whoever asked has not been answered
    assert await cli(config, "send", "--wake", wake_id, "--thread", "t1", "--to", "H", "I do not know; I asked the room") == 0
    assert await cli(config, "done", "--wake", wake_id) == 0
    assert await cli(config, "once-post", "--room", "team", "--open-question", "nobody owns it", "who runs the backups?") == 0
    assert sb.trace.last("send", bot="a").open_question == "nobody owns it"
    capsys.readouterr()
    assert await cli(config, "once-post", "--room", "team", "--to", "H", "--open-question", "nobody owns it", "hm") != 0
    assert "open_question with recipients" in capsys.readouterr().err  # the gateway's refusal, printed whole
    assert await cli(config, "once-post", "--room", "team", "--to", "all", "everyone report") != 0
    assert "`all` is not a recipient" in capsys.readouterr().err


async def test_a_thread_subscription_is_set_on_a_send_shown_on_the_next_wake_and_changed_on_a_done(sb, config, state, capsys):
    turn = await wake_in_inbox(sb, config, state)
    wake_id = turn["wake"]["wake_id"]
    assert await cli(config, "send", "--wake", wake_id, "--thread", "t1", "--to", "H",
                     "--subscription", "subscribed", "on it") == 0
    assert sb.gw.subscription("a", "t1") == "subscribed"
    assert await cli(config, "done", "--wake", wake_id) == 0
    turn = await wake_in_inbox(sb, config, state, text="it failed again")  # names nobody: the subscription wakes it
    wake_id = turn["wake"]["wake_id"]
    assert turn["wake"]["source"] == "subscribed"
    capsys.readouterr()
    assert await cli(config, "read", "--wake", wake_id) == 0
    assert "[you are subscribed]" in capsys.readouterr().out
    assert await cli(config, "once-post", "--room", "team", "--to", "H", "--subscription", "subscribed", "a new topic") == 0
    opened = sb.posts_by("a")[-1].thread  # with --room the mode lands in the thread the post opens
    assert sb.gw.subscription("a", opened) == "subscribed"
    assert await cli(config, "done", "--wake", wake_id, "--answered", "t1", "--subscription", "t1=unsubscribed",
                     "--subscription", f"{opened}=default") == 0
    assert sb.gw.subscription("a", "t1") == "unsubscribed" and sb.gw.subscription("a", opened) is None


async def test_done_with_answered_closes_without_a_post(sb, config, state):
    turn = await wake_in_inbox(sb, config, state)
    assert await cli(config, "done", "--wake", turn["wake"]["wake_id"],
                     "--answered", "t1") == 0
    assert sb.posts_by("a") == []
    assert state.pending() == []
    assert sb.trace.last("turn_end", bot="a").outcome == "normal"


async def test_a_done_leaving_a_must_reply_uncovered_is_422_and_stays_pending(
        sb, config, state, capsys):
    turn = await wake_in_inbox(sb, config, state)
    wake_id = turn["wake"]["wake_id"]
    assert await cli(config, "done", "--wake", wake_id) == 1
    assert "t1" in capsys.readouterr().err  # the uncovered thread is named
    assert [p.stem for p in state.pending()] == [wake_id]  # lease still live
    assert sb.trace.last("turn_end", bot="a") is None
    assert await cli(config, "done", "--wake", wake_id, "--answered", "t1") == 0
    assert state.pending() == []


async def test_a_refused_send_is_422_with_the_reasons(sb, config, state):
    await sb.human("mute: @a")
    with pytest.raises(muse_coop.CoopError) as caught:
        await off_loop(client(config).send, "still here", ["H"],
                       wake_id=None, room="team", thread="main")
    assert caught.value.status == 422
    # reasons is one string, not a list: the CLI must print it whole,
    # not a character per line.
    assert isinstance(caught.value.payload["reasons"], str)
    assert "mute" in caught.value.payload["reasons"]
    assert sb.posts_by("a") == []


async def test_a_send_the_platform_does_not_answer_is_a_lost_response(
        sb, config, state, monkeypatch):
    turn = await wake_in_inbox(sb, config, state)
    calls = []

    async def down(*args, **kwargs):
        calls.append(1)
        raise PlatformError("mm: down")

    monkeypatch.setattr(sb.room, "post", down)
    with pytest.raises(muse_coop.LostResponse):
        await off_loop(client(config).send, "hi", ["H"],
                       wake_id=turn["wake"]["wake_id"], thread="t1")
    assert len(calls) == 1  # a send is never retried blindly
    monkeypatch.undo()
    assert await off_loop(client(config).done, turn["wake"]["wake_id"],
                          failed="platform silent")


async def test_an_attachment_round_trips_through_the_cli(
        sb, config, state, tmp_path, monkeypatch):
    await sb.human("@a see the report", "t1",
                   attachments=(("report.txt", "text/plain", b"the report"),))
    await poll_once(config, state)
    [pending] = state.pending()
    turn = json.loads(pending.read_text())
    [attachment] = turn["posts"][0]["attachments"]
    out = tmp_path / "downloaded.txt"
    assert await cli(config, "attachment", attachment["id"],
                     "--out", str(out)) == 0
    assert out.read_bytes() == b"the report"

    upload = tmp_path / "note.txt"
    upload.write_text("a note")
    assert await cli(config, "send", "--wake", turn["wake"]["wake_id"],
                     "--thread", "t1", "--to", "H", "--attach", str(upload),
                     "here") == 0
    [sent] = sb.posts_by("a")
    assert [(a.name, a.size) for a in sent.attachments] == [("note.txt", 6)]
    assert await cli(config, "done", "--wake", turn["wake"]["wake_id"]) == 0


# ── bio, status, unsolicited posts ──────────────────────────────────────────


async def test_bio_push_and_status(sb, config, state, capsys):
    assert await cli(config, "bio", "a: graphs and tables for H") == 0
    assert "bio v1" in capsys.readouterr().out
    assert sb.gw.bios["a"] == "a: graphs and tables for H"
    assert await cli(config, "status", "--json") == 0
    status = json.loads(capsys.readouterr().out)
    assert status["rooms"] == ["team"] and status["bio_version"] == 1
    assert status["bio_stale"] is False


async def test_once_post_is_unsolicited(sb, config, state):
    assert await cli(config, "once-post", "--room", "team", "--to", "H",
                     "scheduled note") == 0
    [post] = sb.posts_by("a")
    assert post.text == "@H scheduled note" and post.thread == post.id


async def test_a_bad_token_stops_the_poller(sb, doorbell, tmp_path):
    bad = muse_coop.Config(gateway=doorbell.url, token="nope",
                           state_dir=str(tmp_path / "state"), env={})
    poller = muse_coop.Poller(client(bad), muse_coop.State(bad.state_dir),
                              wait=0, sleep=lambda s: None)
    # 401: no retry loop, and the exit status is the one the systemd
    # unit lists in RestartPreventExitStatus, so deployment does not
    # restart-loop on a refused token either.
    assert await off_loop(poller.run_forever) == muse_coop.EXIT_FATAL == 78


# ── TLS fingerprint pinning, against the real listener ──────────────────────


async def test_a_pinned_client_talks_to_the_gateway_over_tls(sb, cert, tmp_path):
    async with Doorbell(sb.gateway, TOKENS, tls=server_context(*cert)) as server:
        pinned = muse_coop.Config(
            gateway=server.url, token="tok-a",
            fingerprint=fingerprint_of_file(cert[0]),
            state_dir=str(tmp_path / "state"), env={},
        )
        assert await off_loop(client(pinned).bio, "over tls") == 1


async def test_a_wrong_fingerprint_is_refused_before_any_request(sb, cert, tmp_path):
    async with Doorbell(sb.gateway, TOKENS, tls=server_context(*cert)) as server:
        wrong = muse_coop.Config(
            gateway=server.url, token="tok-a", fingerprint="00" * 32,
            state_dir=str(tmp_path / "state"), env={},
        )
        with pytest.raises(muse_coop.CertificateMismatch):
            await off_loop(client(wrong).bio, "x")
        # Through the CLI (and so the poller) it is the fatal exit
        # status the systemd unit refuses to restart on, like a 401.
        assert await off_loop(muse_coop.main, [
            "--gateway", wrong.gateway, "--token", wrong.token,
            "--fingerprint", wrong.fingerprint,
            "--state-dir", str(wrong.state_dir), "bio", "x",
        ]) == muse_coop.EXIT_FATAL == 78
    assert sb.gateway.agents["a"].bio_version == 0


async def test_a_refused_send_prints_the_reasons_string_whole(
        sb, config, state, capsys):
    await sb.human("mute: @a")
    assert await cli(config, "once-post", "--thread", "main", "--to", "H",
                     "still here") == 1
    err = capsys.readouterr().err
    assert "refused: mute@main" in err  # one line, not a character per line
    assert sb.posts_by("a") == []


async def test_a_send_on_a_stale_wake_is_409_and_posts_nothing(
        sb, config, state, capsys):
    assert await cli(config, "send", "--wake", "w-nope", "--to", "H",
                     "hello") == 1
    assert "409" in capsys.readouterr().err
    assert sb.posts_by("a") == []


async def test_a_stale_done_is_not_reported_as_success(sb, config, state, capsys):
    # {"done": false}: no live lease. Exit non-zero and say what an
    # expired turn means, instead of printing "done".
    assert await cli(config, "done", "--wake", "w-nope") == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "done: false" in captured.err
    assert "SYSTEM ERROR" in captured.err
    assert "redelivers" in captured.err


async def test_an_attachment_name_cannot_traverse_out_of_the_cwd(
        sb, config, state, tmp_path, monkeypatch):
    await sb.human("@a see this", "t1",
                   attachments=(("../../evil.txt", "text/plain", b"payload"),))
    await poll_once(config, state)
    [pending] = state.pending()
    turn = json.loads(pending.read_text())
    [attachment] = turn["posts"][0]["attachments"]
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    assert await cli(config, "attachment", attachment["id"]) == 0
    assert (workdir / "evil.txt").read_bytes() == b"payload"
    assert not (tmp_path / "evil.txt").exists()


async def test_a_files_only_send_needs_no_to(sb, config, state, tmp_path):
    # The recipients rule is about text: files with no text and no
    # recipients are legal server-side, so the CLI must not refuse.
    turn = await wake_in_inbox(sb, config, state)
    upload = tmp_path / "note.txt"
    upload.write_text("a note")
    assert await cli(config, "send", "--wake", turn["wake"]["wake_id"],
                     "--thread", "t1", "--attach", str(upload), "") == 0
    [sent] = sb.posts_by("a")
    assert [(a.name, a.size) for a in sent.attachments] == [("note.txt", 6)]
    assert await cli(config, "done", "--wake", turn["wake"]["wake_id"]) == 0
