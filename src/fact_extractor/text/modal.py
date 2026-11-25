"""Mandatory and desirable, read from a unit's own modal verbs: the same text always gives the same flag."""

from __future__ import annotations

import re

_MANDATORY = re.compile(r"\b(shall|must|required|requires?|mandatory|will not be (?:considered|accepted|opened))\b", re.I)
_DESIRABLE = re.compile(r"\b(should|preferred|preferably|prefers?|desires?|desired|desirable|encouraged?|optional|recommended)\b", re.I)
BINDS_BIDDER = ("R", "S", "G", "C", "X")  # categories where a modal verb is about the bidder


def modal_flags(code: str, text: str) -> list[str]:
    """`mandatory` or `desirable`, read from the wording; none for a category a modal verb says nothing about."""
    if code not in BINDS_BIDDER:
        return []
    if _MANDATORY.search(text):
        return ["mandatory"]
    if _DESIRABLE.search(text):
        return ["desirable"]
    return []
