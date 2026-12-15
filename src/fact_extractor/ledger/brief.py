"""A conflict as the model that suggests answers, and the chat's note about it, are shown it: its question, its words and every source in full."""

from __future__ import annotations

from ..bid import suggest
from ..domain import words
from ..domain.records import Rec, as_list, text
from ..store import read_json_or
from .service import Ledger
from .voices import sides, sources


def brief_of(conflict: Rec, found_sources: list[Rec], found_sides: list[Rec]) -> Rec:
    """`{id, origin, question, title, description, sources, sides}` of one conflict from its sources and sides (full text)."""
    origin = text(conflict, "origin")
    return {"id": text(conflict, "id"), "origin": origin, "question": words.origin_question(origin), "title": text(conflict, "title"),
            "description": text(conflict, "description"), "sources": as_list(found_sources), "sides": as_list(found_sides)}


def brief(ledger: Ledger, conflict: Rec) -> Rec:
    """The brief of one conflict, its sources and sides as the conflict view gives them."""
    found = ledger.voices(conflict)
    state = ledger.state()
    return brief_of(conflict, sources(found, state), sides(conflict, found, state))


def stored_suggestions(ledger: Ledger, b: Rec, stored: Rec | None = None) -> list[Rec]:
    """The answers suggested for the conflict of brief `b`, when they were made for what it says now (`suggest.current`); none for a company-rule conflict."""
    if text(b, "origin") == "policy":
        return []
    kept = stored if stored is not None else read_json_or(ledger.bid.paths.suggestions, {})
    return suggest.current(kept if isinstance(kept, dict) else {}, b)


def open_briefs(ledger: Ledger) -> list[Rec]:
    """The briefs of every open conflict that is not a company-rule one (those are worded from the rule and need no suggestion)."""
    return [brief(ledger, c) for c in ledger.state().conflicts if c.get("status") == "open" and c.get("origin") != "policy"]


__all__ = ["brief", "brief_of", "open_briefs", "stored_suggestions"]
