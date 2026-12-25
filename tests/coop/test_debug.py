"""``coop debug conversation``: the log read back (the inverse of a trace line), the
window cut to one room, the timeline and the JSON form, the CLI around them."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from coop import cli
from coop.debug import grouped, json_lines, parse_when, read_window, timeline
from coop.room.trace import TraceEvent, parse_described

HANDLE = "mm-lab:product"
OTHER = "mm-lab:other"


def stamp(at: str) -> str:
    return f"2026-12-11 {at}"


# a room's afternoon, as the daemon logs it: a human's post, the classifier adds one bot,
# that bot's turn posts a reply, the reply wakes the other bot, which reads and posts nothing
LOG = [
    (stamp("19:26:00,000"), "INFO", "post room='mm-lab:product' id='p0' thread='p0' author='glin' post_kind='human' mentions=[]"),
    (stamp("19:27:10,441"), "INFO", "post room='mm-lab:product' id='p1' thread='p0' author='glin' post_kind='human' mentions=['engineer']"),
    (stamp("19:27:10,500"), "INFO", "post room='mm-lab:other' id='o1' thread='o1' author='glin' post_kind='human' mentions=[]"),
    (stamp("19:27:10,598"), "INFO", "classifier_decision gateway='coop' room='mm-lab:product' post='p1' add=['engineer'] remove=[] fallback=None reasons={'engineer': 'p(add or revise)=0.66', 'skeptic': 'p(add or revise)=0.12'}"),
    (stamp("19:27:10,600"), "INFO", "turn_start gateway='coop' bot='engineer' source='addressed' thread='p0' exempt=True delivered=['p1'] wake='w-mm-lab:product-7'"),
    (stamp("19:27:10,601"), "INFO", "sweep gateway='coop' bot='skeptic' reason='periodic' candidates=[]"),
    (stamp("19:27:11,000"), "INFO", "lease_started gateway='coop' bot='engineer' wake='w-mm-lab:product-7' expires_at=1797046335.4"),
    (stamp("19:27:12,000"), "INFO", "read gateway='coop' bot='engineer' wake='w-mm-lab:product-7' delivered=['p1']"),
    (stamp("19:27:13,000"), "INFO", "send gateway='coop' bot='engineer' wake='w-mm-lab:product-7' thread='p0' post='p2'"),
    (stamp("19:27:13,001"), "INFO", "post room='mm-lab:product' id='p2' thread='p0' author='engineer' post_kind='bot' mentions=[]"),
    (stamp("19:27:13,100"), "INFO", "turn_end gateway='coop' bot='engineer' wake='w-mm-lab:product-7' outcome='normal' posts=1 attachments=0 fetched=0 answered=['p0']"),
    (stamp("19:27:13,200"), "INFO", "classifier_decision gateway='coop' room='mm-lab:product' post='p2' add=['skeptic'] remove=[] fallback=None reasons={'skeptic': 'p(add or revise)=0.54'}"),
    (stamp("19:27:13,300"), "INFO", "turn_start gateway='coop' bot='skeptic' source='picked' thread='p0' exempt=False delivered=['p2'] wake='w-mm-lab:product-8'"),
    (stamp("19:27:13,400"), "INFO", "rule gateway='coop' bot='skeptic' thread='p0' mechanism='recipients' outcome='complied'"),  # an unsolicited send's: no wake
    (stamp("19:27:20,000"), "INFO", "turn_start gateway='coop' bot='x' source='picked' thread='o1' exempt=False delivered=['o1'] wake='w-mm-lab:other-3'"),
    (stamp("19:27:31,000"), "INFO", "lease_started gateway='coop' bot='skeptic' wake='w-mm-lab:product-8' expires_at=1797046355.0"),
    (stamp("19:27:31,100"), "INFO", "typing gateway='coop' bot='skeptic' thread='p0'"),
    (stamp("19:27:39,900"), "INFO", "rule gateway='coop' bot='skeptic' thread='p0' mechanism='must_reply' outcome='complied'"),
    (stamp("19:27:40,000"), "INFO", "turn_end gateway='coop' bot='skeptic' wake='w-mm-lab:product-8' outcome='normal' posts=0 attachments=0 fetched=0 answered=[]"),
    (stamp("19:28:00,000"), "INFO", "post room='mm-lab:product' id='p3' thread='p3' author='glin' post_kind='human' mentions=[]"),
]


@pytest.fixture
def log(tmp_path) -> Path:
    path = tmp_path / "coop.log"
    lines = [f"{at} {level} coop.trace: {text}" for at, level, text in LOG]
    lines.insert(3, "2026-12-11 19:27:10,550 INFO coop.service: not a trace line")
    lines.insert(4, "Traceback (most recent call last):")
    path.write_text("\n".join(lines) + "\n")
    return path


def at(clock: str) -> datetime:
    return datetime.fromisoformat(f"2026-12-11T{clock}")


# ── the line parser ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("fields", [
    {"room": "mm-lab:product", "id": "p1", "thread": "p0", "author": "glin", "post_kind": "human", "mentions": ["engineer", "x"]},
    {"gateway": "coop", "room": "a:b", "post": "p1", "add": [], "remove": [], "fallback": None, "reasons": {}, "model": "jev-1.16.0"},
    {"gateway": "coop", "room": "a:b", "post": "p1", "add": ["engineer"], "remove": [], "fallback": None,
     "reasons": {"engineer": "p(add or revise)=0.66", "skeptic": "no = sign, a 'quote' and a \"double\""}},
    {"gateway": "coop", "bot": "engineer", "wake": "w-mm-lab:product-7", "expires_at": 1797046335.376957},
    {"gateway": "coop", "bot": "a", "wake": None, "thread": "t", "post": "p"},
    {"gateway": "coop", "bot": "a", "source": "picked", "thread": "t", "exempt": True, "delivered": (), "wake": "w"},
    {"gateway": "coop", "bot": "a", "position": (1797046335123, "p9")},
    {"gateway": "coop", "bot": "a", "thread": "t", "error": "POST /posts: 500: <html>\nline two = x</html>"},
    {"gateway": "coop", "dropped": 3},
    {"gateway": "coop", "bot": "a", "thread": "t", "wake": None, "via": "send", "from": "default", "to": "subscribed"},
    {"gateway": "coop", "bot": "a", "wake": "w", "outcome": "normal", "posts": 0, "misrouted": "對 mallet 說的, it's theirs = not mine"},
    {},
])
def test_a_described_event_parses_back_to_its_kind_and_fields(fields):
    event = TraceEvent(1.0, 0, "kind", fields)
    assert parse_described(event.describe()) == ("kind", fields)


def test_every_lab_log_line_shape_parses():
    for _, _, text in LOG:
        kind, fields = parse_described(text)
        assert kind == text.split(" ", 1)[0] and fields


# ── the window ──────────────────────────────────────────────────────────────


def test_the_window_is_one_rooms_events_in_time_order_with_a_wake_followed_past_its_end(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    assert window.warnings == []
    kinds = [(e.kind, e.fields.get("bot") or e.fields.get("id") or e.fields.get("post")) for e in window.events]
    assert kinds == [("post", "p1"), ("classifier_decision", "p1"), ("turn_start", "engineer"), ("lease_started", "engineer"),
                     ("read", "engineer"), ("send", "engineer"), ("post", "p2"), ("turn_end", "engineer"),
                     ("classifier_decision", "p2"), ("turn_start", "skeptic"), ("rule", "skeptic"),
                     # after 19:27:14: skeptic's wake began inside the window, so its lease and end are read too,
                     # and its bot's wake-less lines while it runs
                     ("lease_started", "skeptic"), ("typing", "skeptic"), ("rule", "skeptic"), ("turn_end", "skeptic")]
    assert window.post_ids == ["p1", "p2"]
    # the other room's post and wake, the sweep with no room, and p3 after the followed wakes: all out
    assert not any(e.fields.get("room") == OTHER or e.kind == "sweep" or e.fields.get("id") == "p3" for e in window.events)
    assert all(e.fields.get("bot") != "x" for e in window.events)


def test_a_thread_begun_before_the_window_still_places_its_events(log):
    window = read_window(log, HANDLE, at("19:27:13.3"), at("19:27:13.5"))  # the rule line names thread p0 only
    assert [e.kind for e in window.events] == ["turn_start", "rule", "lease_started", "typing", "rule", "turn_end"]


def test_a_window_the_log_does_not_cover_warns_and_an_empty_file_is_said(log, tmp_path):
    window = read_window(log, HANDLE, at("18:00"), at("19:00"))
    assert window.events == [] and len(window.warnings) == 1
    assert "the log begins at 2026-12-11 19:26:00, after 2026-12-11 18:00:00" in window.warnings[0]
    empty = tmp_path / "empty.log"
    empty.write_text("2026-12-11 19:00:00,000 INFO coop.service: started\n")
    assert read_window(empty, HANDLE, at("18:00"), at("19:00")).warnings[0].startswith("[WARNING]")


def test_a_wake_seen_inside_the_window_is_followed_to_its_end_even_when_it_began_before(log):
    window = read_window(log, HANDLE, at("19:27:30"), at("19:27:35"))
    assert [(e.kind, e.fields["bot"]) for e in window.events] == [("lease_started", "skeptic"), ("typing", "skeptic"), ("rule", "skeptic"), ("turn_end", "skeptic")]


def test_a_thread_the_log_never_saw_posted_is_known_from_the_wakes_on_it(tmp_path):
    """After a restart the backfilled posts get no ``post`` line, but the core wakes
    bots on them: the wake's ``turn_start`` names the thread and the delivered posts,
    so the typing and rule lines on that thread are placed."""
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: turn_start gateway='coop' bot='a' source='picked' thread='old' exempt=False delivered=['old', 'bf1'] wake='w-mm-lab:product-1'",
        f"{stamp('19:00:00,100')} INFO coop.trace: typing gateway='coop' bot='a' thread='old'",
        f"{stamp('19:00:00,200')} INFO coop.trace: notice gateway='coop' bot='a' post='bf1' cause='x'",
        f"{stamp('19:00:00,300')} INFO coop.trace: rule gateway='coop' bot='a' thread='elsewhere' mechanism='rate' outcome='held'",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert [e.kind for e in window.events] == ["turn_start", "typing", "notice"] and window.warnings == []


def test_a_cut_short_line_is_skipped_and_counted_a_zoned_time_refused_and_the_logs_start_is_any_stamped_line(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('18:59:00,000')} INFO coop.service: started",  # the log begins here, not at its first trace line
        f"{stamp('19:00:00,000')} INFO coop.trace: post room='mm-lab:product' id='p1' thread='p1' author='glin' post_kind='human' mentions=[]",
        f"{stamp('19:00:00,100')} INFO coop.trace: post room='mm-lab:product' id='p2' thread='p1' author='glin' post_kind='hu",
        f"{stamp('19:00:00,200')} INFO coop.trace: turn_end gateway='coop' bot='a' wake='w-mm-lab:product-3' outcome='normal' posts=[",
        f"{stamp('19:00:00,300')} INFO coop.trace: paused gateway='coop' bot='a' thread='p1'",
    ]) + "\n")
    window = read_window(path, HANDLE, at("18:59:30"), at("19:01"))
    assert [e.kind for e in window.events] == ["post", "paused"]
    assert window.warnings == ["[WARNING] 2 trace line(s) could not be read (cut short?) and were skipped"]
    assert read_window(path, HANDLE, at("18:58"), at("19:01")).warnings[0].startswith("[WARNING] the log begins at 2026-12-11 18:59:00")
    with pytest.raises(ValueError, match="a local time without a zone"):
        parse_when("2026-12-11T19:27+02:00", date(2026, 12, 12))


def test_a_dropped_misrouted_verdict_shows_as_ignored_on_the_end_line(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: turn_start gateway='coop' bot='a' source='addressed' thread='t' exempt=True delivered=['t'] wake='w-mm-lab:product-1'",
        f"{stamp('19:00:00,200')} INFO coop.trace: turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='normal' posts=0 attachments=0 fetched=0 refused_dones=0 answered=['t'] misrouted_ignored='addressed'",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert timeline(HANDLE, at("19:00"), at("19:01"), window, {}, {}).splitlines()[-1].endswith("  misrouted_ignored=addressed")


def test_a_subscription_change_shows_with_the_turn_that_made_it_in_every_form(tmp_path):
    path = tmp_path / "coop.log"
    change = TraceEvent(0.1, 1, "subscription_changed", {"gateway": "coop", "bot": "a", "thread": "t", "wake": "w-mm-lab:product-1",
                                                         "via": "done", "from": "default", "to": "unsubscribed"})
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: turn_start gateway='coop' bot='a' source='subscribed' thread='t' exempt=False delivered=['t'] wake='w-mm-lab:product-1'",
        f"{stamp('19:00:00,100')} INFO coop.trace: {change.describe()}",
        f"{stamp('19:00:00,200')} INFO coop.trace: turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='normal' posts=0 attachments=0 fetched=0 refused_dones=0 answered=['t']",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    flat = timeline(HANDLE, at("19:00"), at("19:01"), window, {}, {}).splitlines()
    assert "a  subscribed  thread" in flat[-3] and "subscription_changed" in flat[-2]
    assert flat[-2].endswith("via='done'  from='default'  to='unsubscribed'")
    by_turn = grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, by="turn").splitlines()
    assert "subscription_changed" in by_turn[-2] and by_turn[-2].endswith("to='unsubscribed'")  # between the head and the end
    assert json.loads(json_lines(window, {}, {}).splitlines()[-2])["to"] == "unsubscribed"


def test_a_turns_misrouted_verdict_shows_on_its_end_line_in_every_form(tmp_path):
    path = tmp_path / "coop.log"
    end = TraceEvent(0.2, 1, "turn_end", {"gateway": "coop", "bot": "a", "wake": "w-mm-lab:product-1", "outcome": "normal",
                                          "posts": 0, "attachments": 0, "fetched": 0, "answered": ["t"],
                                          "misrouted": "對 mallet 說的, it's theirs"})
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: turn_start gateway='coop' bot='a' source='picked' thread='t' exempt=False delivered=['t'] wake='w-mm-lab:product-1'",
        f"{stamp('19:00:00,200')} INFO coop.trace: {end.describe()}",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    shown = "misrouted=\"對 mallet 說的, it's theirs\""
    assert timeline(HANDLE, at("19:00"), at("19:01"), window, {}, {}).splitlines()[-1] == f"19:00:00.200    a  end #1  normal  posts=0  {shown}"
    assert grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, by="turn").splitlines()[-1].strip() == f"19:00:00.200    end  normal  posts=0  {shown}"
    assert json.loads(json_lines(window, {}, {}).splitlines()[-1])["misrouted"] == "對 mallet 說的, it's theirs"


def test_the_classifier_line_names_the_model_that_answered_when_the_log_has_it(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: post room='mm-lab:product' id='q' thread='q' author='glin' post_kind='human' mentions=[]",
        f"{stamp('19:00:00,100')} INFO coop.trace: classifier_decision gateway='coop' room='mm-lab:product' post='q' add=[] remove=[] fallback=None reasons={{'a': 'p(add or revise)=0.11'}} model='jev-1.16.0'",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert timeline(HANDLE, at("19:00"), at("19:01"), window, {}, {}).splitlines()[-1] == \
        "19:00:00.100  classifier  on q  add nobody  not a (p(add or revise)=0.11)  model=jev-1.16.0"


def test_the_classifier_line_shows_the_take_turns_probability_when_the_log_has_it(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: post room='mm-lab:product' id='q' thread='q' author='glin' post_kind='human' mentions=[]",
        f"{stamp('19:00:00,100')} INFO coop.trace: classifier_decision gateway='coop' room='mm-lab:product' post='q' add=['a'] remove=[] fallback=None reasons={{'a': 'p(add or revise)=0.91'}} model='jev-1.16.0' take_turns=0.97",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert timeline(HANDLE, at("19:00"), at("19:01"), window, {}, {}).splitlines()[-1] == \
        "19:00:00.100  classifier  on q  add a (p(add or revise)=0.91)  model=jev-1.16.0  take_turns=0.97"


def test_the_classifier_line_shows_the_count_and_the_open_question_when_the_log_has_them(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: post room='mm-lab:product' id='q' thread='q' author='b' post_kind='bot' mentions=[]",
        f"{stamp('19:00:00,100')} INFO coop.trace: classifier_decision gateway='coop' room='mm-lab:product' post='q' add=['a'] remove=[] fallback=None reasons={{'a': 'p(add or revise)=0.91'}} model='jev-1.16.0' take_turns=0.97 count='one' count_p=0.98 open_question_grading=0.96",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert timeline(HANDLE, at("19:00"), at("19:01"), window, {}, {}).splitlines()[-1] == \
        "19:00:00.100  classifier  on q  add a (p(add or revise)=0.91)  model=jev-1.16.0  take_turns=0.97  count=one (0.98)  open_question_grading=0.96"


def test_the_send_line_shows_the_reason_of_an_open_question(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: send gateway='coop' bot='a' wake=None thread=None post='q' "
        "open_question=\"not sure who 'owns' the deploy\"",
        f"{stamp('19:00:00,010')} INFO coop.trace: post room='mm-lab:product' id='q' thread='q' author='a' post_kind='bot' mentions=[]",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert "a  send (unsolicited)  thread=None  post=q  open_question=\"not sure who 'owns' the deploy\"" in \
        timeline(HANDLE, at("19:00"), at("19:01"), window, {}, {})


def test_by_post_tags_a_catch_up_reply_with_what_woke_the_turn_that_sent_it(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: post room='mm-lab:product' id='q' thread='q' author='glin' post_kind='human' mentions=[]",
        f"{stamp('19:05:00,000')} INFO coop.trace: turn_start gateway='coop' bot='a' source='catch-up' thread='q' exempt=False delivered=['q'] wake='w-mm-lab:product-1'",
        f"{stamp('19:05:01,000')} INFO coop.trace: send gateway='coop' bot='a' wake='w-mm-lab:product-1' thread='q' post='r'",
        f"{stamp('19:05:01,100')} INFO coop.trace: post room='mm-lab:product' id='r' thread='q' author='a' post_kind='bot' mentions=['glin']",
        f"{stamp('19:05:02,000')} INFO coop.trace: turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='normal' posts=1 attachments=0 fetched=0 answered=['q']",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:06"))
    lines = grouped(HANDLE, at("19:00"), at("19:06"), window, {}, {}, by="post").splitlines()
    assert "19:05:01.100  post  r  a  in q  @glin  ← turn #1 catch-up" in lines


def test_a_handle_that_is_a_prefix_of_another_takes_none_of_the_others_wakes(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('19:00:00,000')} INFO coop.trace: turn_start gateway='coop' bot='a' source='picked' thread='t' exempt=False delivered=['t'] wake='w-mm-lab:product-design-1'",
        f"{stamp('19:00:00,100')} INFO coop.trace: rule gateway='coop' bot='a' thread='t' mechanism='rate' outcome='held'",
        f"{stamp('19:00:00,200')} INFO coop.trace: turn_end gateway='coop' bot='a' wake='w-mm-lab:product-design-1' outcome='normal' posts=0 attachments=0 fetched=0 answered=[]",
    ]) + "\n")
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert window.events == [] and window.warnings == [f"[WARNING] the log never names the room {HANDLE!r}; the handle is as `coop list` shows it"]
    assert [e.kind for e in read_window(path, "mm-lab:product-design", at("19:00"), at("19:01")).events] == ["turn_start", "rule", "turn_end"]


def test_past_the_window_a_followed_wakes_reply_post_is_kept_with_its_send_whichever_line_came_first(log, tmp_path):
    window = read_window(log, HANDLE, at("19:27:10.6"), at("19:27:12.5"))  # engineer's wake began inside; its send, then the post, are after
    assert [(e.kind, e.fields.get("id") or e.fields.get("bot")) for e in window.events][-4:] == [
        ("read", "engineer"), ("send", "engineer"), ("post", "p2"), ("turn_end", "engineer")]
    assert window.post_ids == ["p2"]
    swapped = tmp_path / "swapped.log"  # the platform's delivery lands before the send returns: the lab's order
    rows = list(LOG)
    i = next(n for n, row in enumerate(rows) if row[2].startswith("send "))
    rows[i], rows[i + 1] = (rows[i][0], *rows[i + 1][1:]), (rows[i + 1][0], *rows[i][1:])  # the post's line first
    swapped.write_text("\n".join(f"{at} {level} coop.trace: {text}" for at, level, text in rows) + "\n")
    window = read_window(swapped, HANDLE, at("19:27:10.6"), at("19:27:12.5"))
    assert [(e.kind, e.fields.get("id") or e.fields.get("bot")) for e in window.events][-4:] == [
        ("read", "engineer"), ("post", "p2"), ("send", "engineer"), ("turn_end", "engineer")]
    # another followed wake's event between the post's line and the send: the post keeps its place (Codex #258 r1)
    between = tmp_path / "between.log"
    rows.insert(i + 1, (stamp("19:27:13,000"), "INFO", "read gateway='coop' bot='b' wake='w-mm-lab:product-9' delivered=['p1']"))
    rows.insert(i, (stamp("19:27:12,400"), "INFO", "turn_start gateway='coop' bot='b' source='picked' thread='p0' exempt=False delivered=['p1'] wake='w-mm-lab:product-9'"))
    between.write_text("\n".join(f"{at} {level} coop.trace: {text}" for at, level, text in rows) + "\n")
    window = read_window(between, HANDLE, at("19:27:10.6"), at("19:27:12.5"))
    assert [(e.kind, e.fields.get("id") or e.fields.get("bot")) for e in window.events][-6:] == [
        ("read", "engineer"), ("turn_start", "b"), ("post", "p2"), ("read", "b"), ("send", "engineer"), ("turn_end", "engineer")]


# ── the two forms ───────────────────────────────────────────────────────────


def test_the_timeline_shows_each_posts_text_the_decision_and_a_turn_that_posted_nothing(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    texts = {"p1": "@engineer what host are you on?", "p2": None}
    out = timeline(HANDLE, at("19:27:10"), at("19:27:14"), window, texts, {})
    lines = out.splitlines()
    assert lines[0] == "mm-lab:product  2026-12-11 19:27:10 .. 2026-12-11 19:27:14  (15 events, by time)"
    assert lines[1] == "── 2026-12-11 ──"
    assert lines[2] == "19:27:10.441  post  p1  glin  in p0  @engineer"
    assert lines[3] == "              | @engineer what host are you on?"
    assert lines[4] == "19:27:10.598  classifier  on p1  add engineer (p(add or revise)=0.66)  not skeptic (p(add or revise)=0.12)"
    assert lines[5] == "19:27:10.600  turn #7  engineer  addressed  thread p0  delivered [p1]"
    assert lines[6] == "19:27:11.000    engineer  lease #7  expires_at=1797046335.4"
    assert lines[7] == "19:27:12.000    engineer  read #7  delivered=[p1]"
    assert lines[8] == "19:27:13.000    engineer  send #7  thread=p0  post=p2"
    assert lines[9] == "19:27:13.001  post  p2  engineer  in p0" and lines[10] == "              | <deleted>"
    assert lines[11] == "19:27:13.100    engineer  end #7  normal  posts=1"
    assert lines[14] == "19:27:13.400  rule  bot='skeptic'  thread=p0  mechanism='recipients'  outcome='complied'"
    assert lines[16] == "19:27:31.100  typing  bot='skeptic'  thread=p0"
    assert lines[-1] == "19:27:40.000    skeptic  end #8  normal  posts=0"


def test_a_text_the_daemon_could_not_fetch_says_why_and_a_text_not_asked_for_is_no_line(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    out = timeline(HANDLE, at("19:27:10"), at("19:27:14"), window, {}, {"p1": "mm: post p1: down"})
    assert "              | <not fetched: mm: post p1: down>" in out.splitlines()
    assert sum(line.startswith("              | ") for line in out.splitlines()) == 1


def test_the_timeline_indents_every_line_of_a_text_says_empty_for_whitespace_shortens_a_long_wake_number_and_heads_each_day(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('23:59:59,000')} INFO coop.trace: post room='mm-lab:product' id='p1' thread='p1' author='glin' post_kind='human' mentions=[]",
        f"{stamp('23:59:59,500')} INFO coop.trace: post room='mm-lab:product' id='p2' thread='p1' author='glin' post_kind='human' mentions=[]",
        "2026-12-12 00:00:00,100 INFO coop.trace: turn_start gateway='coop' bot='a' source='picked' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-1797044344698'",
        "2026-12-12 00:00:00,200 INFO coop.trace: cursor_saved gateway='coop' bot='a' position=(1797044344698, 'p2')",
    ]) + "\n")
    window = read_window(path, HANDLE, at("23:59"), datetime.fromisoformat("2026-12-12T00:01"))
    out = timeline(HANDLE, at("23:59"), datetime.fromisoformat("2026-12-12T00:01"), window, {"p1": "line one\nline two", "p2": "  \n"}, {})
    assert out.splitlines()[1:] == [
        "── 2026-12-11 ──",
        "23:59:59.000  post  p1  glin", "              | line one", "              | line two",
        "23:59:59.500  post  p2  glin  in p1", "              | <empty>",
        "── 2026-12-12 ──",
        "00:00:00.100  turn #…44698  a  picked  thread p1  delivered [p1]",
    ]  # the cursor save names no room, thread or wake: not the room's by the log
    records = [json.loads(line) for line in json_lines(window, {"p1": "x"}, {"p2": "mm: post p2: down"}).splitlines()]
    assert records[0]["text"] == "x" and records[1]["text_error"] == "mm: post p2: down" and "text" not in records[1]
    assert records[2]["wake"] == "w-mm-lab:product-1797044344698"


def test_the_json_form_is_one_object_per_event_with_the_text_on_a_post(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    records = [json.loads(line) for line in json_lines(window, {"p1": "hi", "p2": None}, {}).splitlines()]
    assert records[0] == {"time": "2026-12-11T19:27:10.441", "kind": "post", "room": HANDLE, "id": "p1", "thread": "p0",
                          "author": "glin", "post_kind": "human", "mentions": ["engineer"], "text": "hi"}
    assert records[6]["text"] is None and records[1]["reasons"]["engineer"] == "p(add or revise)=0.66"
    assert records[-1] == {"time": "2026-12-11T19:27:40.000", "kind": "turn_end", "gateway": "coop", "bot": "skeptic",
                           "wake": "w-mm-lab:product-8", "outcome": "normal", "posts": 0, "attachments": 0, "fetched": 0,
                           "answered": []}


# ── the grouped forms ───────────────────────────────────────────────────────


def test_by_turn_is_one_block_per_turn_holding_its_posts_and_their_decisions_with_the_turn_each_decision_woke(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    out = grouped(HANDLE, at("19:27:10"), at("19:27:14"), window, {"p1": "hi", "p2": None}, {}, "turn")
    assert out.splitlines() == [
        "mm-lab:product  2026-12-11 19:27:10 .. 2026-12-11 19:27:14  (15 events, by turn)",
        "",
        "19:27:10.441  post  p1  glin  in p0  @engineer",
        "              | hi",
        "19:27:10.598    classifier  on p1  add engineer (p(add or revise)=0.66)  not skeptic (p(add or revise)=0.12)  → engineer #7",
        "",
        "19:27:10.600  turn #7  engineer  addressed  thread p0  delivered [p1]",
        "19:27:11.000    lease  expires_at=1797046335.4",
        "19:27:12.000    read  delivered=[p1]",
        "19:27:13.000    send  thread=p0  post=p2",
        "19:27:13.001    post  p2  engineer  in p0",
        "                | <deleted>",
        "19:27:13.100    end  normal  posts=1",
        "19:27:13.200    classifier  on p2  add skeptic (p(add or revise)=0.54)  → skeptic #8",
        "",
        "19:27:13.300  turn #8  skeptic  picked  thread p0  delivered [p2]",
        "19:27:13.400    rule  recipients  complied  thread p0",  # no wake on a rule line: the bot's open turn
        "19:27:31.000    lease  expires_at=1797046355.0",
        "19:27:31.100    typing  thread=p0",
        "19:27:39.900    rule  must_reply  complied  thread p0",
        "19:27:40.000    end  normal  posts=0",
    ]


def test_by_post_is_one_block_per_post_with_the_turn_that_sent_it_its_decision_and_the_turns_it_was_delivered_in(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    out = grouped(HANDLE, at("19:27:10"), at("19:27:14"), window, {"p1": "hi", "p2": None}, {}, "post")
    assert out.splitlines() == [
        "mm-lab:product  2026-12-11 19:27:10 .. 2026-12-11 19:27:14  (15 events, by post)",
        "",
        "19:27:10.441  post  p1  glin  in p0  @engineer",
        "              | hi",
        "19:27:10.598    classifier  on p1  add engineer (p(add or revise)=0.66)  not skeptic (p(add or revise)=0.12)  → engineer #7",
        "19:27:10.600    turn #7  engineer  addressed  thread p0  delivered [p1]",
        "19:27:11.000      lease  expires_at=1797046335.4",
        "19:27:12.000      read  delivered=[p1]",
        "19:27:13.000      send  thread=p0  → post p2",
        "19:27:13.100      end  normal  posts=1",
        "",
        "19:27:13.001  post  p2  engineer  in p0  ← turn #7 addressed",  # the turn that sent it, and what woke it
        "              | <deleted>",
        "19:27:13.200    classifier  on p2  add skeptic (p(add or revise)=0.54)  → skeptic #8",
        "19:27:13.300    turn #8  skeptic  picked  thread p0  delivered [p2]",
        "19:27:13.400      rule  recipients  complied  thread p0",
        "19:27:31.000      lease  expires_at=1797046355.0",
        "19:27:31.100      typing  thread=p0",
        "19:27:39.900      rule  must_reply  complied  thread p0",
        "19:27:40.000      end  normal  posts=0",
    ]


OVERLAP = "\n".join([  # two turns at once: a turn delivered two posts, one of them from before the window; a rule with no turn open
    f"{stamp('19:00:00,100')} INFO coop.trace: post room='mm-lab:product' id='q2' thread='q1' author='glin' post_kind='human' mentions=[]",
    f"{stamp('19:00:00,200')} INFO coop.trace: turn_start gateway='coop' bot='a' source='picked' thread='q1' exempt=False delivered=['q1', 'q2'] wake='w-mm-lab:product-1'",
    f"{stamp('19:00:00,300')} INFO coop.trace: read gateway='coop' bot='b' wake='w-mm-lab:product-2' delivered=['q1']",
    f"{stamp('19:00:00,400')} INFO coop.trace: rule gateway='coop' bot='a' thread='q1' mechanism='hinted_thread' outcome='complied'",
    f"{stamp('19:00:00,500')} INFO coop.trace: rule gateway='coop' bot='b' thread='q1' mechanism='must_reply' outcome='complied'",
    f"{stamp('19:00:00,600')} INFO coop.trace: turn_end gateway='coop' bot='b' wake='w-mm-lab:product-2' outcome='normal' posts=0 attachments=0 fetched=0 answered=['q1']",
    f"{stamp('19:00:00,700')} INFO coop.trace: turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='backend_failure' posts=0 attachments=0 fetched=0 error='lease expired'",
    f"{stamp('19:00:00,800')} INFO coop.trace: rule gateway='coop' bot='a' thread='q1' mechanism='recipients' outcome='violated'",
    f"{stamp('19:00:00,900')} INFO coop.trace: turn_start gateway='coop' bot='a' source='catch-up' thread='q1' exempt=False delivered=[] wake='w-mm-lab:product-3'",
]) + "\n"


def test_by_turn_keeps_two_overlapping_turns_apart_each_with_its_own_rules_and_lists_what_joins_no_turn_last(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text(OVERLAP)
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    lines = grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, "turn").splitlines()
    assert lines[1:] == [
        "",
        "19:00:00.100  post  q2  glin  in q1",
        "",
        "19:00:00.200  turn #1  a  picked  thread q1  delivered [q1, q2]",
        "19:00:00.400    rule  hinted_thread  complied  thread q1",
        "19:00:00.700    end  backend_failure  posts=0  error='lease expired'",
        "",
        "              turn #2  b  (began before the window)  delivered [q1]",
        "19:00:00.300    read  delivered=[q1]",
        "19:00:00.500    rule  must_reply  complied  thread q1",
        "19:00:00.600    end  normal  posts=0",
        "",
        "19:00:00.900  turn #3  a  catch-up  thread q1  delivered []",
        "                (no end in the log)",
        "",
        "              other  (joins no turn and no post)",
        "19:00:00.800    a  rule  recipients  violated  thread q1",  # after a's end, before its next turn: nobody's
    ]
    assert sum(1 for line in lines if line.startswith("19:")) == len(window.events)  # each event once


def test_by_post_shows_a_turn_under_each_post_it_got_a_post_from_before_the_window_and_a_turn_delivered_nothing_alone(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text(OVERLAP)
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    lines = grouped(HANDLE, at("19:00"), at("19:01"), window, {"q2": "second"}, {}, "post").splitlines()
    assert lines[1:] == [
        "",
        "19:00:00.100  post  q2  glin  in q1",
        "              | second",
        "19:00:00.200    turn #1  a  picked  thread q1  delivered [q1, q2]",
        "19:00:00.400      rule  hinted_thread  complied  thread q1",
        "19:00:00.700      end  backend_failure  posts=0  error='lease expired'",
        "",
        "              post  q1  (no post line in the window)",
        "19:00:00.200    turn #1  a  picked  thread q1  delivered [q1, q2]",
        "19:00:00.400      rule  hinted_thread  complied  thread q1",
        "19:00:00.700      end  backend_failure  posts=0  error='lease expired'",
        "                turn #2  b  (began before the window)  delivered [q1]",
        "19:00:00.300      read  delivered=[q1]",
        "19:00:00.500      rule  must_reply  complied  thread q1",
        "19:00:00.600      end  normal  posts=0",
        "",
        "19:00:00.900  turn #3  a  catch-up  thread q1  delivered []",
        "                (no end in the log)",
        "",
        "              other  (joins no turn and no post)",
        "19:00:00.800    a  rule  recipients  violated  thread q1",
    ]


def lines_of(*rows: str) -> str:
    return "\n".join(f"{stamp(at)} INFO coop.trace: {text}" for at, text in (r.split(" ", 1) for r in rows)) + "\n"


def test_a_decision_points_at_the_turn_it_started_not_an_earlier_one_on_the_same_post_and_at_none_outside_the_window(tmp_path):
    # the rc incident: a turn fails, the daemon restarts, the post is decided on again and wakes a new turn
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "19:00:00,000 post room='mm-lab:product' id='n1' thread='n1' author='glin' post_kind='human' mentions=[]",
        "19:00:00,100 classifier_decision gateway='coop' room='mm-lab:product' post='n1' add=['a', 'b'] remove=[] fallback=None reasons={}",
        "19:00:00,101 turn_start gateway='coop' bot='a' source='picked' thread='n1' exempt=False delivered=['n1'] wake='w-mm-lab:product-1'",
        "19:00:00,200 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='backend_failure' posts=0 attachments=0 fetched=0 error='lease expired'",
        "19:00:05,000 classifier_decision gateway='coop' room='mm-lab:product' post='n1' add=['a'] remove=[] fallback=None reasons={}",
        "19:00:05,000 turn_start gateway='coop' bot='a' source='picked' thread='n1' exempt=False delivered=['n1'] wake='w-mm-lab:product-2'",
        "19:00:05,100 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-2' outcome='normal' posts=0 attachments=0 fetched=0 answered=['n1']",
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    lines = grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, "post").splitlines()
    assert lines[2:] == [
        "19:00:00.000  post  n1  glin",
        "19:00:00.100    classifier  on n1  add a, b  → a #1",  # b got no turn in the window: no arrow for it
        "19:00:00.101    turn #1  a  picked  thread n1  delivered [n1]",
        "19:00:00.200      end  backend_failure  posts=0  error='lease expired'",
        "19:00:05.000    classifier  on n1  add a  → a #2",  # the turn that started at the decision, not the first on the post
        "19:00:05.000    turn #2  a  picked  thread n1  delivered [n1]",
        "19:00:05.100      end  normal  posts=0",
    ]


def test_a_turns_platform_error_and_rule_before_its_first_line_in_the_window_are_its_and_a_late_done_stale_opens_nothing(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "18:59:00,000 turn_start gateway='coop' bot='a' source='picked' thread='t' exempt=False delivered=['t'] wake='w-mm-lab:product-1'",
        "18:59:00,100 lease_started gateway='coop' bot='a' wake='w-mm-lab:product-1' expires_at=1.0",
        "19:00:00,100 platform_error gateway='coop' bot='a' thread='t' error='mm: post: 401'",  # before the turn's first wake line in the window
        "19:00:00,200 rule gateway='coop' bot='a' thread='t' mechanism='must_reply' outcome='violated'",
        "19:00:00,300 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='backend_failure' posts=0 attachments=0 fetched=0 error='send timed out'",
        "19:00:00,400 done_stale gateway='coop' bot='a' wake='w-mm-lab:product-1'",  # the agent's late done: the turn stays ended
        "19:00:00,500 rule gateway='coop' bot='a' thread='t' mechanism='recipients' outcome='complied'",  # an unsolicited send's: nobody's
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    lines = grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, "turn").splitlines()
    assert lines[2:] == [
        "              turn #1  a  picked  thread t  delivered [t]",  # its turn_start is before the window: the scan knows it
        "19:00:00.100    platform_error  thread=t  error='mm: post: 401'",
        "19:00:00.200    rule  must_reply  violated  thread t",
        "19:00:00.300    end  backend_failure  posts=0  error='send timed out'",
        "19:00:00.400    done_stale",
        "",
        "              other  (joins no turn and no post)",
        "19:00:00.500    a  rule  recipients  complied  thread t",
    ]
    assert window.named_posts == ["t"]


def test_a_block_is_headed_by_its_own_line_wherever_that_fell_and_a_post_with_no_line_says_so(tmp_path):
    # the post's line lands after the send that made it (the lab's order), and after a notice naming it
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "19:00:00,000 send gateway='coop' bot='a' wake='w-mm-lab:product-1' thread='p0' post='p1'",  # the turn began before the window
        "19:00:00,050 post room='mm-lab:product' id='p1' thread='p0' author='a' post_kind='bot' mentions=[]",
        "19:00:00,100 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='normal' posts=1 attachments=0 fetched=0 answered=['p0']",
        "19:00:00,200 send gateway='coop' bot='b' wake=None thread='p0' post='u1'",  # unsolicited: no wake, the line before the post's
        "19:00:00,250 post room='mm-lab:product' id='u1' thread='p0' author='b' post_kind='bot' mentions=[]",
        "19:00:00,300 classifier_decision gateway='coop' room='mm-lab:product' post='n1' add=[] remove=[] fallback=None reasons={}",  # a post the log never saw posted (an older daemon's)
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    by_turn = grouped(HANDLE, at("19:00"), at("19:01"), window, {"p1": "one", "u1": "two", "n1": "three"}, {}, "turn").splitlines()
    assert by_turn[2:] == [
        "              turn #1  a  (began before the window)",
        "19:00:00.000    send  thread=p0  post=p1",
        "19:00:00.050    post  p1  a  in p0",
        "                | one",
        "19:00:00.100    end  normal  posts=1",
        "",
        "19:00:00.250  post  u1  b  in p0",
        "              | two",
        "19:00:00.200    b  send (unsolicited)  thread=p0  post=u1",
        "",
        "              post  n1  (no post line in the window)",
        "              | three",
        "19:00:00.300    classifier  on n1  add nobody",
    ]
    assert window.named_posts == ["p1", "u1", "n1"] and window.post_ids == ["p1", "u1"]
    assert grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, "post").splitlines()[2:] == [
        "19:00:00.050  post  p1  a  in p0  ← turn #1",  # in its place by its send (19:00:00.000), before the turn's own block
        "",
        "              turn #1  a  (began before the window)",  # what it got is not in the log: a block of its own
        "19:00:00.000    send  thread=p0  → post p1",
        "19:00:00.100    end  normal  posts=1",
        "",
        "19:00:00.250  post  u1  b  in p0",
        "19:00:00.200    b  send (unsolicited)  thread=p0  post=u1",
        "",
        "              post  n1  (no post line in the window)",
        "19:00:00.300    classifier  on n1  add nobody",
    ]


def test_a_turn_cut_by_a_restart_says_it_has_no_end_and_the_next_turn_takes_the_bots_later_rules(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "19:00:00,000 post room='mm-lab:product' id='p1' thread='p1' author='glin' post_kind='human' mentions=[]",
        "19:00:00,100 turn_start gateway='coop' bot='a' source='picked' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-1'",
        "19:00:00,200 lease_started gateway='coop' bot='a' wake='w-mm-lab:product-1' expires_at=1.0",
        "19:00:00,300 typing gateway='coop' bot='a' thread='p1'",
        "19:00:09,000 turn_start gateway='coop' bot='a' source='unfinished' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-2'",  # after a restart: #1 never ended
        "19:00:09,100 send gateway='coop' bot='a' wake='w-mm-lab:product-2' thread='p1' post=None",  # a send the platform refused
        "19:00:09,200 send gateway='coop' bot='a' wake='w-mm-lab:product-2' thread='p1' post='p2'",
        "19:00:09,250 post room='mm-lab:product' id='p2' thread='p1' author='a' post_kind='bot' mentions=[]",
        "19:00:09,300 rule gateway='coop' bot='a' thread='p1' mechanism='must_reply' outcome='complied'",
        "19:00:09,400 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-2' outcome='withdrawn' posts=1 attachments=0 fetched=0",
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    lines = grouped(HANDLE, at("19:00"), at("19:01"), window, {"p2": "line one\nline two"}, {}, "turn").splitlines()
    assert lines[2:] == [
        "19:00:00.000  post  p1  glin",
        "",
        "19:00:00.100  turn #1  a  picked  thread p1  delivered [p1]",
        "19:00:00.200    lease  expires_at=1.0",
        "19:00:00.300    typing  thread=p1",
        "                (no end in the log)",
        "",
        "19:00:09.000  turn #2  a  unfinished  thread p1  delivered [p1]",
        "19:00:09.100    send  thread=p1  post=None",
        "19:00:09.200    send  thread=p1  post=p2",
        "19:00:09.250    post  p2  a  in p1",
        "                | line one",
        "                | line two",
        "19:00:09.300    rule  must_reply  complied  thread p1",
        "19:00:09.400    end  withdrawn  posts=1",
    ]
    by_post = grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, "post").splitlines()
    assert "19:00:09.100      send  thread=p1  post=None" in by_post and "19:00:09.200      send  thread=p1  → post p2" in by_post
    assert by_post.count("19:00:09.000    turn #2  a  unfinished  thread p1  delivered [p1]") == 1  # under p1, the one post it got


def test_a_decision_on_a_post_from_before_the_window_heads_its_block_in_both_forms(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "18:59:59,000 post room='mm-lab:product' id='p1' thread='p1' author='glin' post_kind='human' mentions=[]",
        "19:00:00,100 classifier_decision gateway='coop' room='mm-lab:product' post='p1' add=[] remove=[] fallback=None reasons={}",
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    for by in ("turn", "post"):
        assert grouped(HANDLE, at("19:00"), at("19:01"), window, {"p1": "early"}, {}, by).splitlines()[2:] == [
            "              post  p1  (no post line in the window)", "              | early", "19:00:00.100    classifier  on p1  add nobody"]


def test_a_turn_running_when_the_window_opens_is_followed_and_owns_its_wake_less_lines_inside_it(tmp_path):
    # Codex #261 r1: a window cut from the middle of a turn, holding only its typing
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "18:58:00,000 turn_start gateway='coop' bot='a' source='picked' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-1'",
        "18:58:00,100 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='normal' posts=0 attachments=0 fetched=0 answered=[]",  # an earlier turn, over
        "18:59:00,000 turn_start gateway='coop' bot='a' source='picked' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-2'",
        "18:59:00,100 lease_started gateway='coop' bot='a' wake='w-mm-lab:product-2' expires_at=1.0",
        "19:00:00,100 typing gateway='coop' bot='a' thread='p1'",
        "19:02:00,000 rule gateway='coop' bot='a' thread='p1' mechanism='must_reply' outcome='complied'",  # past the end, while the turn runs
        "19:02:00,100 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-2' outcome='normal' posts=0 attachments=0 fetched=0 answered=['p1']",
        "19:02:00,200 done_stale gateway='coop' bot='a' wake='w-mm-lab:product-2'",
        "19:02:00,300 typing gateway='coop' bot='a' thread='p1'",  # after the end: not the turn's, not kept
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert window.open_at_start == {"a": "w-mm-lab:product-2"} and window.named_posts == ["p1"]  # Codex r2: its text is asked for
    assert [e.kind for e in window.events] == ["typing", "rule", "turn_end", "done_stale"]
    assert grouped(HANDLE, at("19:00"), at("19:01"), window, {"p1": "the question"}, {}, "post").splitlines()[2:] == [
        "              post  p1  (no post line in the window)",
        "              | the question",
        "                turn #2  a  picked  thread p1  delivered [p1]",
        "19:00:00.100      typing  thread=p1",
        "19:02:00.000      rule  must_reply  complied  thread p1",
        "19:02:00.100      end  normal  posts=0",
        "19:02:00.200      done_stale",
    ]


def test_a_followed_turn_with_no_end_is_retired_by_the_bots_next_turn_past_the_window(tmp_path):
    # Codex #261 r2: the daemon restarted under the turn; the replacement starts past <to> and is not followed
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "18:59:00,000 turn_start gateway='coop' bot='a' source='picked' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-1'",
        "19:00:00,100 typing gateway='coop' bot='a' thread='p1'",
        "19:02:00,000 turn_start gateway='coop' bot='a' source='unfinished' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-2'",
        "19:02:00,100 typing gateway='coop' bot='a' thread='p1'",  # the replacement's: not the old turn's, not kept
        "19:02:00,200 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-2' outcome='normal' posts=0 attachments=0 fetched=0 answered=['p1']",
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert [(e.kind, e.time.minute) for e in window.events] == [("typing", 0)]
    assert grouped(HANDLE, at("19:00"), at("19:01"), window, {}, {}, "turn").splitlines()[2:] == [
        "              turn #1  a  picked  thread p1  delivered [p1]",
        "19:00:00.100    typing  thread=p1",
        "                (no end in the log)",
    ]


def test_a_decision_with_no_later_turn_in_the_window_gets_no_arrow(tmp_path):
    # Codex #261 r1: decided on again, the new turn past the window: the earlier, failed turn is not the decision's
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "19:00:00,000 post room='mm-lab:product' id='n1' thread='n1' author='glin' post_kind='human' mentions=[]",
        "19:00:00,100 classifier_decision gateway='coop' room='mm-lab:product' post='n1' add=['a'] remove=[] fallback=None reasons={}",
        "19:00:00,101 turn_start gateway='coop' bot='a' source='picked' thread='n1' exempt=False delivered=['n1'] wake='w-mm-lab:product-1'",
        "19:00:00,200 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='backend_failure' posts=0 attachments=0 fetched=0 error='lease expired'",
        "19:00:05,000 classifier_decision gateway='coop' room='mm-lab:product' post='n1' add=['a'] remove=[] fallback=None reasons={}",
        "19:00:09,000 turn_start gateway='coop' bot='a' source='picked' thread='n1' exempt=False delivered=['n1'] wake='w-mm-lab:product-2'",
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:00:06"))
    lines = grouped(HANDLE, at("19:00"), at("19:00:06"), window, {}, {}, "post").splitlines()
    assert lines[3] == "19:00:00.100    classifier  on n1  add a  → a #1" and lines[-1] == "19:00:05.000    classifier  on n1  add a"


def test_by_turn_shows_the_text_of_a_sent_post_the_log_has_no_line_for(tmp_path):
    # Codex #261 r1: an older daemon's log, no post lines; the text was fetched for the send's post
    path = tmp_path / "coop.log"
    path.write_text(lines_of(
        "19:00:00,000 turn_start gateway='coop' bot='a' source='picked' thread='t' exempt=False delivered=['t'] wake='w-mm-lab:product-1'",
        "19:00:00,100 send gateway='coop' bot='a' wake='w-mm-lab:product-1' thread='t' post='r1'",
        "19:00:00,200 turn_end gateway='coop' bot='a' wake='w-mm-lab:product-1' outcome='normal' posts=1 attachments=0 fetched=0 answered=['t']",
    ))
    window = read_window(path, HANDLE, at("19:00"), at("19:01"))
    assert window.named_posts == ["t", "r1"]
    assert grouped(HANDLE, at("19:00"), at("19:01"), window, {"r1": "the reply"}, {}, "turn").splitlines()[2:] == [
        "19:00:00.000  turn #1  a  picked  thread t  delivered [t]",
        "19:00:00.100    send  thread=t  post=r1",
        "                post  r1  (no post line in the window)",
        "                | the reply",
        "19:00:00.200    end  normal  posts=1",
    ]
    by_post = grouped(HANDLE, at("19:00"), at("19:01"), window, {"r1": "the reply"}, {}, "post").splitlines()
    assert by_post[2] == "              post  t  (no post line in the window)" and by_post[-2:] == [  # Codex r2: the reply after the question, by its send
        "              post  r1  (no post line in the window)  ← turn #1 picked", "              | the reply"]


def test_a_grouped_window_across_days_dates_its_stamps(tmp_path):
    path = tmp_path / "coop.log"
    path.write_text("\n".join([
        f"{stamp('23:59:59,000')} INFO coop.trace: post room='mm-lab:product' id='p1' thread='p1' author='glin' post_kind='human' mentions=[]",
        "2026-12-12 00:00:00,100 INFO coop.trace: turn_start gateway='coop' bot='a' source='picked' thread='p1' exempt=False delivered=['p1'] wake='w-mm-lab:product-1'",
    ]) + "\n")
    end = datetime.fromisoformat("2026-12-12T00:01")
    window = read_window(path, HANDLE, at("23:59"), end)
    assert grouped(HANDLE, at("23:59"), end, window, {"p1": "x"}, {}, "post").splitlines()[2:] == [
        "12-11 23:59:59.000  post  p1  glin",
        "                    | x",
        "12-12 00:00:00.100    turn #1  a  picked  thread p1  delivered [p1]",
        "                        (no end in the log)",
    ]


# ── the times ───────────────────────────────────────────────────────────────


def test_a_time_is_a_date_and_time_or_todays_clock_seconds_optional():
    today = date(2026, 12, 12)
    assert parse_when("2026-12-11T19:27", today) == datetime(2026, 12, 11, 19, 27)
    assert parse_when("2026-12-11 19:27:05", today) == datetime(2026, 12, 11, 19, 27, 5)
    assert parse_when("19:27", today) == datetime(2026, 12, 12, 19, 27)
    assert parse_when("19:27:05.5", today) == datetime(2026, 12, 12, 19, 27, 5, 500000)
    with pytest.raises(ValueError, match="not a time: '7pm'"):
        parse_when("7pm", today)


# ── the command ─────────────────────────────────────────────────────────────


def daemon_says(monkeypatch, answer=None, raises: Exception | None = None) -> list[dict]:
    """``send_command`` as the CLI sees it: the requests it made, and one answer."""
    asked: list[dict] = []

    async def send(socket, request, timeout):
        asked.append(request)
        if raises is not None:
            raise raises
        return answer

    monkeypatch.setattr(cli, "send_command", send)
    return asked


def test_the_command_reads_the_log_asks_the_daemon_for_the_texts_and_prints_the_timeline(log, monkeypatch, capsys):
    asked = daemon_says(monkeypatch, {"ok": True, "data": {"texts": {"p1": "hello engineer", "p2": None}, "errors": {}}})
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log)]) == 0
    out, err = capsys.readouterr()
    assert asked == [{"cmd": "posts", "room": HANDLE, "ids": ["p1", "p2"]}] and err == ""
    assert "              | hello engineer" in out and "              | <deleted>" in out and "19:27:40.000      end  normal  posts=0" in out
    assert out.splitlines()[0].endswith("(15 events, by post)") and "19:27:13.300    turn #8  skeptic  picked" in out
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log), "--by", "time"]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("(15 events, by time)") and "19:27:40.000    skeptic  end #8  normal  posts=0" in out
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log), "--by", "turn"]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("(15 events, by turn)") and "\n19:27:13.300  turn #8  skeptic  picked" in out
    for extra in ([], ["--by", "time"]):  # the JSON form is the time order; naming it is fine
        assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log), "--json", *extra]) == 0
        out, _ = capsys.readouterr()
        assert json.loads(out.splitlines()[0])["text"] == "hello engineer"
    for by in ("post", "turn"):
        assert cli.main(["debug", "conversation", HANDLE, "19:27:10", "19:27:14", "--log", str(log), "--json", "--by", by]) == 2
        _, err = capsys.readouterr()
        assert err == f"[ERROR] --json is one line per event in time order; it does not go with --by {by}\n"


def test_without_the_daemon_or_refused_by_it_the_timeline_is_the_logs_alone_with_one_warning_saying_which(log, monkeypatch, capsys):
    daemon_says(monkeypatch, raises=FileNotFoundError(2, "No such file or directory"))
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log)]) == 0
    out, err = capsys.readouterr()
    assert err.startswith("[WARNING] no post text (cannot reach the daemon at ") and err.endswith("); the output is the log's alone\n")
    assert "19:27:10.441  post  p1  glin  in p0  @engineer\n19:27:10.598    classifier" in out  # no text line under the post
    daemon_says(monkeypatch, {"ok": False, "error": "unknown command 'posts'"})  # a daemon from before this command
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log)]) == 0
    assert capsys.readouterr().err == "[WARNING] no post text (the daemon refused: unknown command 'posts'); the output is the log's alone\n"
    daemon_says(monkeypatch, raises=TimeoutError())  # a slow platform: the daemon's own budget should answer first
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log)]) == 0
    err = capsys.readouterr().err
    assert "cannot reach the daemon at" in err and "TimeoutError" in err  # an empty exception text: its name instead


def test_an_empty_window_prints_no_json_line_and_a_handle_the_log_never_names_is_warned_about(log, monkeypatch, capsys):
    daemon_says(monkeypatch)
    assert cli.main(["debug", "conversation", "mm-lab:prodcut", "2026-12-11T19:27", "2026-12-11T19:28", "--log", str(log), "--json"]) == 0
    out, err = capsys.readouterr()
    assert out == "" and err == "[WARNING] the log never names the room 'mm-lab:prodcut'; the handle is as `coop list` shows it\n"
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:29", "2026-12-11T19:30", "--log", str(log)]) == 0
    out, err = capsys.readouterr()
    assert out.endswith("(0 events, by post)\n") and err == ""  # a quiet window of a room the log knows: nothing to warn about


def test_a_bad_time_a_backwards_window_and_a_missing_log_are_errors(log, monkeypatch, capsys):
    daemon_says(monkeypatch)
    assert cli.main(["debug", "conversation", HANDLE, "7pm", "8pm", "--log", str(log)]) == 2
    assert capsys.readouterr().err.startswith("[ERROR] not a time: '7pm'")
    assert cli.main(["debug", "conversation", HANDLE, "19:28", "19:27", "--log", str(log)]) == 2
    assert "ends before it starts" in capsys.readouterr().err
    assert cli.main(["debug", "conversation", HANDLE, "19:27", "19:28", "--log", str(log.parent / "none.log")]) == 1
    assert capsys.readouterr().err.startswith("[ERROR] cannot read the log:")


def test_a_window_before_the_log_warns_on_stderr_and_still_exits_0(log, monkeypatch, capsys):
    daemon_says(monkeypatch)
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T18:00", "2026-12-11T19:00", "--log", str(log)]) == 0
    out, err = capsys.readouterr()
    assert err.startswith("[WARNING] the log begins at") and out.endswith("(0 events, by post)\n")
