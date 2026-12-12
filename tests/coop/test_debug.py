"""``coop debug conversation``: the log read back (the inverse of a trace line), the
window cut to one room, the timeline and the JSON form, the CLI around them."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from coop import cli
from coop.debug import json_lines, parse_when, read_window, timeline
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
    (stamp("19:27:13,400"), "WARNING", "rule gateway='coop' bot='skeptic' thread='p0' mechanism='rate' outcome='held'"),
    (stamp("19:27:20,000"), "INFO", "turn_start gateway='coop' bot='x' source='picked' thread='o1' exempt=False delivered=['o1'] wake='w-mm-lab:other-3'"),
    (stamp("19:27:31,000"), "INFO", "lease_started gateway='coop' bot='skeptic' wake='w-mm-lab:product-8' expires_at=1797046355.0"),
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
    {"gateway": "coop", "room": "a:b", "post": "p1", "add": ["engineer"], "remove": [], "fallback": None,
     "reasons": {"engineer": "p(add or revise)=0.66", "skeptic": "no = sign, a 'quote' and a \"double\""}},
    {"gateway": "coop", "bot": "engineer", "wake": "w-mm-lab:product-7", "expires_at": 1797046335.376957},
    {"gateway": "coop", "bot": "a", "wake": None, "thread": "t", "post": "p"},
    {"gateway": "coop", "bot": "a", "source": "picked", "thread": "t", "exempt": True, "delivered": (), "wake": "w"},
    {"gateway": "coop", "bot": "a", "position": (1797046335123, "p9")},
    {"gateway": "coop", "bot": "a", "thread": "t", "error": "POST /posts: 500: <html>\nline two = x</html>"},
    {"gateway": "coop", "dropped": 3},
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
                     # after 19:27:14: skeptic's wake began inside the window, so its lease and end are read too
                     ("lease_started", "skeptic"), ("turn_end", "skeptic")]
    assert window.post_ids == ["p1", "p2"]
    # the other room's post and wake, the sweep with no room, and p3 after the followed wakes: all out
    assert not any(e.fields.get("room") == OTHER or e.kind == "sweep" or e.fields.get("id") == "p3" for e in window.events)
    assert all(e.fields.get("bot") != "x" for e in window.events)


def test_a_thread_begun_before_the_window_still_places_its_events(log):
    window = read_window(log, HANDLE, at("19:27:13.3"), at("19:27:13.5"))  # the rule line names thread p0 only
    assert [e.kind for e in window.events] == ["turn_start", "rule", "lease_started", "turn_end"]


def test_a_window_the_log_does_not_cover_warns_and_an_empty_file_is_said(log, tmp_path):
    window = read_window(log, HANDLE, at("18:00"), at("19:00"))
    assert window.events == [] and len(window.warnings) == 1
    assert "the log begins at 2026-12-11 19:26:00, after 2026-12-11 18:00:00" in window.warnings[0]
    empty = tmp_path / "empty.log"
    empty.write_text("2026-12-11 19:00:00,000 INFO coop.service: started\n")
    assert read_window(empty, HANDLE, at("18:00"), at("19:00")).warnings[0].startswith("[WARNING]")


def test_a_wake_seen_inside_the_window_is_followed_to_its_end_even_when_it_began_before(log):
    window = read_window(log, HANDLE, at("19:27:30"), at("19:27:35"))
    assert [(e.kind, e.fields["bot"]) for e in window.events] == [("lease_started", "skeptic"), ("turn_end", "skeptic")]


# ── the two forms ───────────────────────────────────────────────────────────


def test_the_timeline_shows_each_posts_text_the_decision_and_a_turn_that_posted_nothing(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    texts = {"p1": "@engineer what host are you on?", "p2": None}
    out = timeline(HANDLE, at("19:27:10"), at("19:27:14"), window, texts, {})
    lines = out.splitlines()
    assert lines[0] == "mm-lab:product  2026-12-11 19:27:10 .. 2026-12-11 19:27:14  (13 events)"
    assert lines[1] == "── 2026-12-11 ──"
    assert lines[2] == "19:27:10.441  post  p1  glin  in p0  @engineer"
    assert lines[3] == "              | @engineer what host are you on?"
    assert lines[4] == "19:27:10.598  classifier  on p1  add engineer (p(add or revise)=0.66)"
    assert lines[5] == "19:27:10.600  wake #7  engineer  addressed  thread p0  delivered [p1]"
    assert lines[6] == "19:27:11.000    engineer  lease #7  expires_at=1797046335.4"
    assert lines[7] == "19:27:12.000    engineer  read #7  delivered=[p1]"
    assert lines[8] == "19:27:13.000    engineer  send #7  thread=p0  post=p2"
    assert lines[9] == "19:27:13.001  post  p2  engineer  in p0" and lines[10] == "              | <deleted>"
    assert lines[11] == "19:27:13.100    engineer  end #7  normal  posts=1"
    assert lines[14] == "19:27:13.400  rule  bot='skeptic'  thread=p0  mechanism='rate'  outcome='held'"
    assert lines[-1] == "19:27:40.000    skeptic  end #8  normal  posts=0"


def test_a_text_the_daemon_could_not_fetch_says_why_and_a_text_not_asked_for_is_no_line(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    out = timeline(HANDLE, at("19:27:10"), at("19:27:14"), window, {}, {"p1": "mm: post p1: down"})
    assert "              | <not fetched: mm: post p1: down>" in out.splitlines()
    assert sum(line.startswith("              | ") for line in out.splitlines()) == 1


def test_the_json_form_is_one_object_per_event_with_the_text_on_a_post(log):
    window = read_window(log, HANDLE, at("19:27:10"), at("19:27:14"))
    records = [json.loads(line) for line in json_lines(window, {"p1": "hi", "p2": None}, {}).splitlines()]
    assert records[0] == {"time": "2026-12-11T19:27:10.441", "kind": "post", "room": HANDLE, "id": "p1", "thread": "p0",
                          "author": "glin", "post_kind": "human", "mentions": ["engineer"], "text": "hi"}
    assert records[6]["text"] is None and records[1]["reasons"]["engineer"] == "p(add or revise)=0.66"
    assert records[-1] == {"time": "2026-12-11T19:27:40.000", "kind": "turn_end", "gateway": "coop", "bot": "skeptic",
                           "wake": "w-mm-lab:product-8", "outcome": "normal", "posts": 0, "attachments": 0, "fetched": 0,
                           "answered": []}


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


def test_the_command_reads_the_log_asks_the_daemon_for_the_texts_and_prints_the_timeline(log, monkeypatch, capsys):
    asked = []

    def ask(request):
        asked.append(request)
        return {"texts": {"p1": "hello engineer", "p2": None}, "errors": {}}

    monkeypatch.setattr(cli, "_ask", ask)
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log)]) == 0
    out, err = capsys.readouterr()
    assert asked == [{"cmd": "posts", "room": HANDLE, "ids": ["p1", "p2"]}] and err == ""
    assert "              | hello engineer" in out and "              | <deleted>" in out and "end #8  normal  posts=0" in out
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log), "--json"]) == 0
    out, _ = capsys.readouterr()
    assert json.loads(out.splitlines()[0])["text"] == "hello engineer"


def test_without_the_daemon_the_timeline_is_the_logs_alone_with_a_warning(log, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_ask", lambda request: None)
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T19:27:10", "2026-12-11T19:27:14", "--log", str(log)]) == 0
    out, err = capsys.readouterr()
    assert err == "[WARNING] no post text: the daemon did not answer; the timeline is the log's alone\n"
    assert "19:27:10.441  post  p1  glin  in p0  @engineer\n19:27:10.598  classifier" in out


def test_a_bad_time_a_backwards_window_and_a_missing_log_are_errors(log, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_ask", lambda request: None)
    assert cli.main(["debug", "conversation", HANDLE, "7pm", "8pm", "--log", str(log)]) == 2
    assert capsys.readouterr().err.startswith("[ERROR] not a time: '7pm'")
    assert cli.main(["debug", "conversation", HANDLE, "19:28", "19:27", "--log", str(log)]) == 2
    assert "ends before it starts" in capsys.readouterr().err
    assert cli.main(["debug", "conversation", HANDLE, "19:27", "19:28", "--log", str(log.parent / "none.log")]) == 1
    assert capsys.readouterr().err.startswith("[ERROR] cannot read the log:")


def test_a_window_before_the_log_warns_on_stderr_and_still_exits_0(log, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_ask", lambda request: None)
    assert cli.main(["debug", "conversation", HANDLE, "2026-12-11T18:00", "2026-12-11T19:00", "--log", str(log)]) == 0
    out, err = capsys.readouterr()
    assert err.startswith("[WARNING] the log begins at") and out.endswith("(0 events)\n")
