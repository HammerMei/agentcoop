"""The Jev classifier: one ``POST /v1/systemone`` to TypeSafe's Jev per post, one
yes/no question per offered bot, calibrated probabilities back (design §5.1). Jev
never generates text, so there is no answer to parse for names: a bot is added when
its probability of having something to add reaches ``threshold``, and the probability
is the reason the trace shows; nobody is removed, where the CLI contract may remove.
The state is :func:`render_classifier_state` — what the CLI classifier sees in its
prompt is what leaves the machine here: the room's name, the post with its author, the
thread's recent history, the bots' usernames, display names, nicknames and bios, and
the room's people by username, display name and nickname with the bots each owns go
to ``base_url``.

Verified against the live API on 2026-12-02 (``jev eval --raw``): the body is
``{"state", "model", "questions"}`` with every field sent; the answer is
``{"model": "jev-1.14.0", "answers": {<id>: {"type": "noul", "noul": 0.3}}, "usage": {…}}``;
a question id may contain ``.`` and ``-``, so usernames serve as ids. The error bodies
are ``[unverified]``: only the status code and reason are read, and nothing the server
or the transport says is reported with the key in it.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, replace

import httpx

from .classifier import ClassifierRequest, ClassifierResult
from .model import Decision
from .prompt import render_classifier_state

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.typesafe.ai"
DEFAULT_MODEL = "jev-latest"  # an alias that moves; pin a versioned id once the threshold is tuned
DEFAULT_THRESHOLD = 0.5
# Asked once per bot, each answer blind to the others: "exactly one bot answers a greeting"
# made every bot in a room of two or three doubt it was the one (p 0.1-0.3, nobody added);
# "at least one" keeps the best fit at p 0.6 and the rest near the threshold.
QUESTION = ("Does bot {username} ({profile}) have something to add or revise on the new post? Yes if its "
            "role or knowledge gives the thread something it does not already have: a correction, an "
            "addition, or a question or opinion that adds value. A greeting to the room (\"hello\", \"how is "
            "everyone\") is answered by at least one bot: yes if this bot fits the room. No for an "
            "acknowledgement (\"ok\", \"thanks\") and for a greeting to a named person; and no if nothing in "
            "its role or knowledge bears on the topic.")
# Asked once per post, recorded on the decision and never acted on yet (a shadow field):
# whether the bots that answer should take turns or answer at once. Probed on 24 posts
# before it went in: the parallel cases came back at p 0.01-0.03, the sequential ones at
# 0.86-0.99, in English and in Chinese.
TAKE_TURNS = ("Should the bots answering this post take turns rather than answer at once? Yes (take turns) "
              "when any one of them could answer the whole post, so their answers would largely repeat each "
              "other and the later ones should only add what the first missed (\"how is the market today?\", "
              "\"why did the market fall?\"), or when the post orders the work (\"@a commit it, then @b review "
              "it\"). No (at once) when the post asks each bot for something only it can give — its own action, "
              "its own status, its own vote or preference — or gives each bot a different task of its own, or "
              "asks for independent answers on purpose (\"restart your own servers\", \"which option do you "
              "vote for?\", \"did you reboot?\", \"each of you tell me independently why the market fell\").")
TAKE_TURNS_KEY = "take_turns"


@dataclass(frozen=True)
class JevAnswer:
    """One ``/v1/systemone`` call: ``probabilities`` by bot (``None`` when there was nobody
    to ask, so no call was made), the model id served, the take-turns probability, or
    ``error`` when the call failed."""

    probabilities: dict[str, float] | None = None
    served: str | None = None
    take_turns: float | None = None
    error: str | None = None


class JevClassifier:
    def __init__(self, api_key: str, room: str = "", model: str = DEFAULT_MODEL,
                 threshold: float = DEFAULT_THRESHOLD, base_url: str = DEFAULT_BASE_URL,
                 transport: httpx.AsyncBaseTransport | None = None, timeout: float | None = None,
                 ask_addressed: bool = False) -> None:
        self._api_key = api_key
        self.room = room
        self.model = model
        self.threshold = threshold
        self.base_url = base_url
        self._transport = transport
        # ``coop debug classify`` asks about the addressed bots too, to see their score next
        # to the others'; production never does (they speak anyway)
        self.ask_addressed = ask_addressed
        # no bound of its own: the room's ``classifier_timeout_seconds`` cancels the call,
        # and 0 there means unbounded, as for ``kind: cli``
        self.timeout = timeout
        self._refusal_said = False

    def request_body(self, request: ClassifierRequest) -> dict:
        """One ``noul`` per bot that is not addressed and did not write the post: the
        addressed ones speak anyway (5.1), so a question about them buys nothing. Plus the
        take-turns question, on the same state, when there is anyone to ask at all."""
        questions = {
            f"speak_{m.username}": {"type": "noul",
                                    "instructions": QUESTION.format(username=m.username, profile=m.profile or "no profile")}
            for m in request.agents
            if (self.ask_addressed or m.username not in request.addressed) and m.username != request.post.author
        }
        if questions:
            questions[TAKE_TURNS_KEY] = {"type": "noul", "instructions": TAKE_TURNS}
        return {"state": render_classifier_state(request, self.room), "model": self.model, "questions": questions}

    async def classify(self, request: ClassifierRequest) -> ClassifierResult:
        answer = await self.probabilities(request)
        if answer.error is not None:
            return ClassifierResult(error=answer.error)
        if answer.probabilities is None:
            return ClassifierResult(decision=Decision())  # nobody to ask: no call
        # ``latency`` stays 0: the wall-clock time has passed, and the core delays the
        # result by what is reported (a scripted classifier's simulated seconds)
        decision = decision_from_probabilities(answer.probabilities, self.threshold)
        return ClassifierResult(decision=replace(decision, model=answer.served, take_turns=answer.take_turns))

    async def probabilities(self, request: ClassifierRequest) -> JevAnswer:
        """One call, as a :class:`JevAnswer`."""
        body = self.request_body(request)
        if not body["questions"]:
            return JevAnswer()
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout, transport=self._transport,
                                         headers={"Authorization": f"Bearer {self._api_key}"}) as client:
                response = await client.post("/v1/systemone", json=body)
        except httpx.HTTPError as exc:
            return JevAnswer(error=f"jev: {type(exc).__name__}: {self._redacted(str(exc))}")
        if response.status_code in (401, 403):
            # said once at WARNING, then at DEBUG: a refused key would otherwise read as a
            # quiet room, the fallback taking every post
            logger.log(logging.DEBUG if self._refusal_said else logging.WARNING,
                       "%s: jev refused the API key (HTTP %s); the classifier falls back on every post until it is "
                       "fixed", self.room, response.status_code)
            self._refusal_said = True
            return JevAnswer(error=f"jev: HTTP {response.status_code}: the API key was refused")
        if response.status_code != 200:  # the body is not reported: unverified, and a proxy may echo headers
            phrase = self._redacted(response.reason_phrase)  # off the wire too
            return JevAnswer(error=f"jev: HTTP {response.status_code} {phrase}".rstrip())
        try:
            document = response.json()
            answers = document["answers"]
            probabilities = {name[len("speak_"):]: _probability(answers[name]["noul"])
                             for name in body["questions"] if name.startswith("speak_")}
            take_turns = _probability(answers[TAKE_TURNS_KEY]["noul"]) if TAKE_TURNS_KEY in answers else None
        except (ValueError, KeyError, TypeError) as exc:
            return JevAnswer(error=f"jev: unparseable answer: {type(exc).__name__}: {self._redacted(str(exc))}")
        logger.debug("%s: jev answered in %.1fs", self.room, time.monotonic() - started)
        served = document.get("model")  # the versioned id behind an alias such as jev-latest, for the trace
        return JevAnswer(probabilities, served if isinstance(served, str) else None, take_turns)

    def _redacted(self, text: str) -> str:
        """An error's text with the key cut out, before it reaches a trace or a log."""
        return text.replace(self._api_key, "<key>")


def _probability(value: object) -> float:
    """A number in ``[0, 1]``: ``true`` would pass ``float`` as 1, ``2`` would wake a bot,
    ``NaN`` would silently hold one — each is an unparseable answer instead."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError(f"noul {value!r} is not a probability")
    return float(value)


def decision_from_probabilities(probabilities: dict[str, float], threshold: float) -> Decision:
    """Probabilities to a decision, for every backend that answers with numbers rather
    than names: a bot whose probability reaches ``threshold`` is added; nobody is
    removed, since the addressed bots were not asked. Every bot asked gets its
    probability as its reason, the ones below the threshold too: a decision that adds
    nobody is otherwise a bare ``add=[]`` in the trace, and 0.49 and 0.05 read the same."""
    add = tuple(b for b, p in probabilities.items() if p >= threshold)
    return Decision(add=add, reasons={b: f"p(add or revise)={p:.2f}" for b, p in probabilities.items()})
