"""Changing a bid's own details: its name, customer, due date, team and the order its documents take precedence in.
Every refusal is a ValueError whose message is for the user."""

from __future__ import annotations

from collections.abc import Mapping

from .. import playbooks
from ..domain.errors import Refused
from ..domain.records import Rec, items, recs, text
from ..domain.types import Json
from . import intake
from .manifest import Bid, Manifest, stamp, valid_date


def check_due(value: str | None) -> str | None:
    """The due date as YYYY-MM-DD, or None for none; anything else is refused."""
    if value in (None, ""):
        return None
    if not valid_date(str(value)):
        raise Refused("the due date must be YYYY-MM-DD")
    return str(value)


def stamp_due(bid: Bid, at: str) -> None:
    """Stamp the typed due date as typed at `at` (UTC): the newest of it and a buyer document's upload wins (DECISIONS 9.53)."""
    with bid.lock:
        m = bid.manifest()
        m.due_set_at = at
        bid.save(m)


def clean_team(raw: list[Rec]) -> list[Rec]:
    """The team without blanks and repeats (the same name once, any case)."""
    team: list[Rec] = []
    seen: set[str] = set()
    for t in raw:
        name, role = text(t, "name").strip(), text(t, "role").strip()
        if not isinstance(t.get("name"), str):
            raise Refused("every team member needs a name")
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            team.append({"name": name, "role": role})
    return team


def _precedence(m: Manifest, order: list[str] | None) -> bool:
    """Set the precedence order; True when it changed (the facts are derived again)."""
    known = {d.doc_id for d in m.documents}
    if order is not None and (len(set(order)) != len(order) or not set(order) <= known):
        raise Refused("precedence must list each document of the bid once, by its ID")
    changed = order != m.precedence
    m.precedence = order
    return changed


def _check(fields: Mapping[str, Json]) -> None:
    if "name" in fields and not str(fields["name"] or "").strip():
        raise Refused("name must not be empty")
    if "customer" in fields and not isinstance(fields["customer"], str):
        raise Refused("customer must be text")
    if "pinned" in fields and not isinstance(fields["pinned"], bool):
        raise Refused("pinned must be true or false")


def _set_due(m: Manifest, due: str | None) -> None:
    """Set the typed due date; a changed one is stamped, since the newest of it and a document's upload wins."""
    if due != m.due:
        m.due_set_at = stamp() if due else ""
    m.due = due


def _apply(m: Manifest, fields: Mapping[str, Json], *, due: str | None, team: list[Rec] | None) -> bool:
    """Set the fields on the manifest; True when the precedence order changed."""
    rebuild = False
    if "precedence" in fields:
        order = [str(i) for i in items(fields, "precedence")] if fields["precedence"] is not None else None
        rebuild = _precedence(m, order or None)
    if "name" in fields:
        m.name = str(fields["name"]).strip()
    if "customer" in fields:
        m.customer = str(fields["customer"] or "").strip()
    if "due" in fields:
        _set_due(m, due)
    if "pinned" in fields:
        m.pinned = fields["pinned"] is True
    if team is not None:
        m.team = team
    return rebuild


def update(bid: Bid, fields: Mapping[str, Json]) -> bool:
    """Apply the fields the caller sent (`name`, `customer`, `due`, `team`, `precedence`, `pinned`; a field it left out stays).
    Returns whether the precedence order changed, which makes the facts need deriving again."""
    _check(fields)
    due = check_due(str(fields["due"]) if fields.get("due") is not None else None) if "due" in fields else None
    team = clean_team(recs(fields, "team")) if fields.get("team") is not None else None
    with bid.lock:
        m = bid.manifest()
        rebuild = _apply(m, fields, due=due, team=team)
        bid.save(m)
        if team is not None:
            for d in m.documents:
                if d.playbook in playbooks.names() and not d.speakers_confirmed and not d.result:
                    intake.refresh_speakers(bid, d.no)
    return rebuild


__all__ = ["check_due", "clean_team", "update"]
