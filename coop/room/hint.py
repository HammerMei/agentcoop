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
        lines.append(f"- {group.thread}: {group.group}{extra}")
    if hint.refused_last_turn:
        lines.append(f"The platform refused your last replies in: {', '.join(hint.refused_last_turn)}.")
    if hint.previous_failure:
        lines.append(f"Your previous turn in this room failed: {hint.previous_failure}.")
    if hint.backoff_until is not None:
        lines.append(f"You are in backoff until t={hint.backoff_until:.0f}.")
    if hint.degraded:
        lines.append("You are degraded in this room after repeated invalid replies.")
    if hint.source == "catch-up":
        lines.append(f"Catch-up in {hint.starting_thread}: nothing here @mentioned you; this is your chance to see "
                     "what you were not woken for. The decision is yours: reply if a post asks you something (by name "
                     "or by role) or you have something to add or revise that the thread does not already have; "
                     "otherwise reply done. Either is correct for a thread listed optional; one listed "
                     "must-reply still needs a send or --answered.")
    return "\n".join(lines)


def one_line(text: str) -> str:
    """Newlines collapsed to one space, so no post can forge a header line (design §3.3)."""
    return " ".join(text.split())
