"""The Jev classifier (design §5.1, ``classifier: {kind: jev}``): one call per post
with one yes/no question per unaddressed bot, probabilities to a decision by the
threshold, every failure an error the core falls back on — never an exception."""

from __future__ import annotations

import logging

import httpx
import pytest

from coop.room.classifier import Person
from coop.room.classifier_jev import COUNT_OPTIONS, JevClassifier, decision_from_probabilities
from coop.room.model import Decision, Member, Reply
from tests.coop.helpers import JevStub, Sandbox, classifier_request, members


def request(addressed=(), author="H", **post):
    return classifier_request(addressed=addressed, author=author, agents=[m for m in members() if m.role == "bot"],
                              people=(Person(Member("H", "owner", "Hank"), ("a",)),), **post)


SHADOW = {"take_turns", "count"}  # the questions about the post itself that every call carries


async def test_ask_addressed_puts_the_addressed_bots_in_the_questions_too_for_the_debug_command():
    stub = JevStub({"a": 0.95, "b": 0.4})
    classifier = JevClassifier("key-1", "team", transport=stub.transport, ask_addressed=True)
    answer = await classifier.probabilities(request(addressed=("a",)))
    assert answer.error is None and answer.served == "jev-1.14.0" and answer.probabilities == {"a": 0.95, "b": 0.4, "c": 0.0}
    assert set(stub.requests[0]["questions"]) == {"speak_a", "speak_b", "speak_c"} | SHADOW


async def test_the_take_turns_question_rides_the_same_call_and_lands_on_the_decision_and_the_trace():
    """A shadow field: asked once per post on the same state, recorded, never acted on."""
    stub = JevStub({"b": 0.9}, take_turns=0.97)
    classifier = JevClassifier("key-1", "team", transport=stub.transport)
    result = await classifier.classify(request(addressed=("a",)))
    body = stub.requests[0]
    assert body["questions"]["take_turns"]["type"] == "noul" and "take turns" in body["questions"]["take_turns"]["instructions"]
    assert result.decision.add == ("b",) and result.decision.take_turns == 0.97
    assert "take_turns" not in result.decision.reasons  # not a bot: it is not a reason line
    sb = Sandbox(classifier=classifier)
    first = await sb.human("@a hello")
    await sb.run(1)
    assert sb.trace.last("classifier_decision", post=first.id).take_turns == 0.97
    stub.take_turns = 0.123456  # the trace keeps two decimals, as the reasons do
    second = await sb.human("@a again")
    await sb.run(1)
    assert sb.trace.last("classifier_decision", post=second.id).take_turns == 0.12


async def test_the_count_question_rides_the_same_call_as_a_choice_and_lands_on_the_decision_and_the_trace():
    """A shadow field: how many bots the post asks to answer it, recorded, never acted on."""
    stub = JevStub({"b": 0.9, "c": 0.8}, count="two", count_p=0.974)
    classifier = JevClassifier("key-1", "team", transport=stub.transport)
    result = await classifier.classify(request(addressed=("a",)))
    question = stub.requests[0]["questions"]["count"]
    assert question["type"] == "choice" and question["instructions"].startswith("How many bots does the new post ask")
    assert list(question["criteria"]) == ["none", "one", "two", "three", "four_or_more", "all"] == list(COUNT_OPTIONS)
    assert (result.decision.count, result.decision.count_p) == ("two", 0.974)
    assert result.decision.add == ("b", "c") and "count" not in result.decision.reasons  # the picks are the threshold's
    sb = Sandbox(classifier=classifier)
    post = await sb.human("@a and b, what do you two think?")
    await sb.run(1)
    event = sb.trace.last("classifier_decision", post=post.id)
    assert (event.count, event.count_p) == ("two", 0.97)  # two decimals, as the reasons keep


async def test_the_open_question_is_asked_only_of_a_bots_post_that_mentions_nobody():
    """A shadow field for the post a bot writes when it does not know whom to ask."""
    stub = JevStub({"b": 0.9}, open_question_grading=0.966)
    classifier = JevClassifier("key-1", "team", transport=stub.transport)
    result = await classifier.classify(request(author="a", kind="bot"))
    question = stub.requests[-1]["questions"]["open_question_grading"]
    assert question["type"] == "noul" and "does not know which room member" in question["instructions"]
    assert result.decision.open_question_grading == 0.966 and result.decision.add == ("b",)
    for not_asked in (request(),  # a person's post
                      request(author="a", kind="bot", addressed=("b",)),  # a bot's post to a bot
                      request(author="a", kind="bot", mentions=("H",)),  # a bot's post to a person
                      request(author="a", kind="bot", mentions=("all",))):  # a bot's post to the room
        result = await classifier.classify(not_asked)
        assert "open_question_grading" not in stub.requests[-1]["questions"] and result.decision.open_question_grading is None
    sb = Sandbox(classifier=classifier)
    post = await sb.post("a", "does anyone know how the deploy is triggered?")
    await sb.run(1)
    assert sb.trace.last("classifier_decision", post=post.id).open_question_grading == 0.97
    post = await sb.human("does anyone know how the deploy is triggered?")
    await sb.run(1)
    assert not hasattr(sb.trace.last("classifier_decision", post=post.id), "open_question_grading")


async def test_an_open_question_sent_through_the_gateway_is_asked_the_open_question_and_both_meet_on_the_post():
    """The agent's reason is on the ``send`` trace, Jev's reading of the post on the
    ``classifier_decision`` trace, and the post id joins them: a reason given for a post
    that does not read as an open question is the misuse an operator looks for."""
    stub = JevStub({"b": 0.9}, open_question_grading=0.03)
    sb = Sandbox(classifier=JevClassifier("k", "team", transport=stub.transport), attach_agent=False)
    sent = await sb.gw.send("a", Reply(None, text="the deploy is done", open_question="not sure who cares"))
    await sb.run(1)
    assert "open_question_grading" in stub.requests[-1]["questions"]
    assert sb.trace.last("send", bot="a").open_question == "not sure who cares"
    assert sb.trace.last("classifier_decision", post=sent.post.id).open_question_grading == 0.03


@pytest.mark.parametrize("answers", [
    {"count": {"type": "choice", "choice": "seven", "confidence": 0.9, "probabilities": {"seven": 0.9}}},  # not an option sent
    {"count": {"type": "choice", "choice": "two", "confidence": 0.9, "probabilities": {"two": 1.7}}},
    {"count": {"type": "choice", "choice": "two"}},
    {"count": {"type": "choice", "choice": ["two"], "probabilities": {}}},
    {"count": "two"},
    {"count": None},
    {"open_question_grading": {"type": "noul", "noul": "yes"}},
    {"open_question_grading": {"type": "noul"}},
    {"open_question_grading": None},
])
async def test_a_shadow_answer_that_cannot_be_read_is_left_out_and_the_picks_are_what_they_were(answers):
    """Nothing acts on the count or the open question, so neither may fail the call: a
    failed call is retried and then falls back, and the fallback wakes other bots."""
    asked = request(author="a", kind="bot")
    good = await JevClassifier("k", "team", transport=JevStub({"b": 0.9, "c": 0.2}).transport).classify(asked)
    result = await JevClassifier("k", "team", transport=JevStub({"b": 0.9, "c": 0.2}, answers=answers).transport).classify(asked)
    assert not result.failed and result.decision.add == good.decision.add == ("b",)
    assert result.decision.reasons == good.decision.reasons
    if "count" in answers:
        assert (result.decision.count, result.decision.count_p) == (None, None) and result.decision.open_question_grading == 0.5
    else:
        assert result.decision.open_question_grading is None and result.decision.count == "one"


async def test_a_jev_that_answers_neither_shadow_question_still_decides():
    """An older model, or a proxy that drops what it does not know: the fields are absent
    from the trace and the picks are made."""
    class OnlyNoul(JevStub):
        def handle(self, http_request):
            response = super().handle(http_request)
            document = response.json()
            document["answers"] = {q: a for q, a in document["answers"].items() if q.startswith("speak_")}
            return httpx.Response(200, json=document)

    sb = Sandbox(classifier=JevClassifier("k", "team", transport=OnlyNoul({"b": 0.8}).transport))
    post = await sb.post("a", "does anyone know how the deploy is triggered?")
    await sb.run(1)
    event = sb.trace.last("classifier_decision", post=post.id)
    assert event.add == ["b"] and not any(hasattr(event, f) for f in ("take_turns", "count", "count_p", "open_question_grading"))


async def test_one_yes_no_question_per_unaddressed_bot_with_the_state_and_the_model_and_the_key_in_the_header():
    stub = JevStub({"b": 0.91, "c": 0.12})
    classifier = JevClassifier("key-1", "team", model="jev-1.14.0", threshold=0.6, transport=stub.transport)
    result = await classifier.classify(request(addressed=("a",)))
    assert result.decision == Decision(add=("b",), reasons={"b": "p(add or revise)=0.91", "c": "p(add or revise)=0.12"},
                                       model="jev-1.14.0", take_turns=0.5, count="one", count_p=0.98) and result.latency == 0  # the served id, not the alias asked for
    [body] = stub.requests
    assert set(body["questions"]) == {"speak_b", "speak_c"} | SHADOW and body["model"] == "jev-1.14.0"
    assert body["questions"]["speak_b"]["type"] == "noul" and "b profile" in body["questions"]["speak_b"]["instructions"]
    assert body["state"].startswith("You choose which bots should answer a new post in chat room #team")
    assert "People in the room:\n- H (display name 'Hank'): owner of a\n" in body["state"]  # the people leave with the state
    assert stub.urls == ["https://api.typesafe.ai/v1/systemone"] and stub.headers[0]["authorization"] == "Bearer key-1"
    assert "key-1" not in body["state"] and "key-1" not in stub.urls[0]


async def test_the_posts_author_is_not_asked_about_and_nobody_to_ask_means_no_call():
    stub = JevStub({"a": 0.99, "b": 0.99})
    classifier = JevClassifier("k", transport=stub.transport)
    result = await classifier.classify(request(author="a", addressed=("b",)))
    assert result.decision == Decision(reasons={"c": "p(add or revise)=0.00"}, model="jev-1.14.0", take_turns=0.5,
                                       count="one", count_p=0.98)  # c answered 0: asked, not added
    assert set(stub.requests[0]["questions"]) == {"speak_c"} | SHADOW
    result = await classifier.classify(request(author="a", addressed=("b", "c")))
    assert result.decision == Decision() and len(stub.requests) == 1


async def test_a_refused_key_is_an_error_said_once_at_warning_then_at_debug(caplog):
    stub = JevStub(status=401)
    classifier = JevClassifier("bad", "team", transport=stub.transport)
    with caplog.at_level(logging.DEBUG, logger="coop.room.classifier_jev"):
        for _ in range(2):
            result = await classifier.classify(request())
            assert result.failed and "the API key was refused" in result.error
    said = [r for r in caplog.records if "refused the API key" in r.message]
    assert [r.levelno for r in said] == [logging.WARNING, logging.DEBUG] and "team" in said[0].message


async def test_a_base_url_with_a_path_prefix_keeps_it_and_a_forbidden_key_is_refused_like_a_bad_one():
    stub = JevStub({"b": 0.9})
    await JevClassifier("k", base_url="https://proxy.example/jev/", transport=stub.transport).classify(request())
    assert stub.urls == ["https://proxy.example/jev/v1/systemone"]
    result = await JevClassifier("k", transport=JevStub(status=403).transport).classify(request())
    assert result.failed and "the API key was refused" in result.error


@pytest.mark.parametrize("stub, expected", [
    (JevStub(status=500), "HTTP 500 Internal Server Error"),
    (JevStub(status=429), "HTTP 429 Too Many Requests"),
    (JevStub(body=b"not json"), "unparseable answer"),
    (JevStub(body=b'{"answers": {"speak_a": {"type": "noul"}}}'), "unparseable answer"),
    (JevStub(body=b'{"answers": {"speak_a": {"type": "noul", "noul": true}}}'), "noul True is not a probability"),
    (JevStub(body=b'{"answers": {"speak_a": {"type": "noul", "noul": 2}}}'), "noul 2 is not a probability"),
    (JevStub(body=b'{"answers": {"speak_a": {"type": "noul", "noul": NaN}}}'), "noul nan is not a probability"),
    (JevStub(body=b'{"answers": {"speak_a": {"type": "noul", "noul": "0.5"}}}'), "noul '0.5' is not a probability"),
])
async def test_other_failures_are_errors_the_core_falls_back_on(stub, expected):
    result = await JevClassifier("k", transport=stub.transport).classify(request())
    assert result.failed and expected in result.error


async def test_a_network_failure_is_an_error_not_an_exception_and_never_carries_the_key():
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"refused: {request.headers['authorization']}")  # a transport echoing the header
    result = await JevClassifier("secret-7", transport=httpx.MockTransport(down)).classify(request())
    assert result.failed and result.error == "jev: ConnectError: refused: Bearer <key>"
    result = await JevClassifier("secret-7", transport=JevStub(status=500, body=b"secret-7 leaked").transport).classify(request())
    assert "secret-7" not in result.error  # an error body is not reported at all

    def echoing_reason(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, extensions={"reason_phrase": request.headers["authorization"].encode()})
    result = await JevClassifier("secret-7", transport=httpx.MockTransport(echoing_reason)).classify(request())
    assert result.error == "jev: HTTP 502 Bearer <key>"  # the reason phrase is off the wire too


def test_the_threshold_is_inclusive_and_every_bot_asked_has_its_probability_as_its_reason():
    decision = decision_from_probabilities({"a": 0.5, "b": 0.49, "c": 1.0}, 0.5)
    assert decision.add == ("a", "c") and decision.remove == ()
    assert decision.reasons == {"a": "p(add or revise)=0.50", "b": "p(add or revise)=0.49", "c": "p(add or revise)=1.00"}


async def test_the_core_wakes_the_bots_jev_picks_and_the_trace_carries_the_probability():
    stub = JevStub({"b": 0.8})
    sb = Sandbox(classifier=JevClassifier("k", "team", transport=stub.transport))
    await sb.human("anyone seen the build break?")
    await sb.run(2)
    assert sb.trace.last("classifier_decision", post="p1").add == ["b"]
    assert sb.trace.last("classifier_decision", post="p1").model == "jev-1.14.0"
    reasons = sb.trace.last("classifier_decision", post="p1").reasons
    assert reasons["b"] == "p(add or revise)=0.80" and set(reasons) == {"a", "b", "c"}  # the ones not added say why too
    assert sb.trace.last("turn_start", bot="b") is not None
    assert set(stub.requests[0]["questions"]) == {"speak_a", "speak_b", "speak_c"} | SHADOW
