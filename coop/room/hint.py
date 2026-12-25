# SPDX-License-Identifier: Apache-2.0
"""Render what an agent reads: the HINT of section 5.8 (what ``coop read`` prints ahead
of the posts) and the one-line form of a post's text.

Kept apart from the mechanisms so a wording change cannot alter a trace, and apart from
the classifier's prompt (``prompt.py``) because the agent side imports this module.
"""

from __future__ import annotations

from .model import Hint


def render_hint(hint: Hint) -> str:
    lines = [f"Turn source: {hint.source}. Starting thread: {hint.starting_thread}."]
    for group in hint.threads:
        extra = ""
        if group.group == "closed":
            extra = f" (closed by {', '.join(group.closed_by)})"
        elif group.posts_left is not None or group.words_left is not None:
            left = [f"{n} {unit}" for n, unit in ((group.posts_left, "posts"), (group.words_left, "words")) if n is not None]
            extra = f" ({', '.join(left)} left)"  # a disabled limit has no allowance to state
        if group.subscription is not None:
            extra += f" [you are {group.subscription}]"
        lines.append(f"- {group.thread}: {group.group}{extra}")
    if hint.refused_last_turn:
        lines.append(f"The platform refused your last replies in: {', '.join(hint.refused_last_turn)}.")
    if hint.previous_failure:
        lines.append(f"Your previous turn in this room failed: {hint.previous_failure}.")
    if hint.backoff_until is not None:
        lines.append(f"You are in backoff until t={hint.backoff_until:.0f}.")
    if hint.degraded:
        lines.append("You are degraded in this room after repeated invalid replies.")
    note = _source_note(hint)
    if note:
        lines.append(note)
    return "\n".join(lines)


def _source_note(hint: Hint) -> str | None:
    """What a wake of this source asks of the agent, where the source alone does not say."""
    if hint.source == "subscribed":
        return (f"You are subscribed to {hint.starting_thread}, so every post there wakes you. Reply if you have "
                "something to add; otherwise close the thread with done --answered. To stop these wakes, set "
                "your subscription there to unsubscribed or default on that done or on a send.")
    if hint.source == "catch-up":
        return (f"Catch-up in {hint.starting_thread}: nothing here @mentioned you; this is your chance to see "
                "what you were not woken for. The decision is yours: reply if a post asks you something (by name "
                "or by role) or you have something to add or revise that the thread does not already have; "
                "otherwise reply done. Either is correct for a thread listed optional; one listed "
                "must-reply still needs a send or --answered.")
    return None


def one_line(text: str) -> str:
    """Newlines collapsed to one space, so no post can forge a header line (design §3.3)."""
    return " ".join(text.split())
