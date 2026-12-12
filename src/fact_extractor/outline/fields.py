"""The planning fields of an outline: what the bid manager hands out and tracks, set by people only.

Each part has an owner, a reviewer (free-text names), pages (a whole number), a draft due date (`YYYY-MM-DD`) and a status; the
record has an owner for the whole response and one for packaging and sending (`owners`). No model sets or reads any of it, and no
model is asked to set it: it is code over the stored record (`set_planning`), the page's route and the chat's `plan_outline` tool.

They are kept when the outline is made again (`planning_of`, `fields_of`), matched by the part's title, as the customer's
instructions are carried. A part whose title changed loses its fields: by design, so a fresh structure never keeps a person on a
section that is no longer the same thing.

Refusals are strict and precise (`OutlineError`); nothing is stored here (`stored.replace_outline` writes the record).
"""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping, Sequence
from datetime import date

from ..domain.records import Rec, recs, sub, text
from .errors import OutlineError

FIELDS = ("owner", "reviewer", "budget", "due", "status")  # of a part, in the order the page shows them
GROUPS = {"whole": "the whole response", "sending": "packaging and sending"}  # key -> in words; each has an owner only
STATUSES = ("Not started", "Writing", "In review", "Done")
DEFAULT_STATUS = STATUSES[0]
NAME_MAX = 80  # characters of an owner or reviewer
PAGES_MAX = 9999
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PAGES = re.compile(r"\d{1,5}")
Values = Mapping[str, object]


def _text_of(value: object) -> str:
    """What was sent for a field, as text: None and an empty text are empty; a whole number counts as its digits."""
    if value is None:
        return ""
    if isinstance(value, bool):
        raise OutlineError(f"{value!r} is not text or a whole number")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    raise OutlineError(f"{value!r} is not text or a whole number")


def _name(field: str, got: str) -> str:
    if len(got) > NAME_MAX:
        raise OutlineError(f"{field}: the name is {len(got)} characters; send a name of at most {NAME_MAX}")
    if re.search(r"[\r\n\t]", got):
        raise OutlineError(f"{field}: send the name on one line, with no line break or tab")
    return got


def _pages(got: str) -> str:
    if got and (not PAGES.fullmatch(got) or int(got) > PAGES_MAX):
        raise OutlineError(f"budget: {got!r} is not a number of pages; send a whole number from 0 to {PAGES_MAX}, or empty to clear it")
    return str(int(got)) if got else ""


def _day(got: str) -> str:
    try:
        if got and not DATE.fullmatch(got):
            raise ValueError(got)
        if got:
            date.fromisoformat(got)
    except ValueError:
        raise OutlineError(f"due: {got!r} is not a date; send YYYY-MM-DD (for example 2026-05-30), or empty to clear it") from None
    return got


def _status(got: str) -> str:
    if got and got not in STATUSES:
        raise OutlineError(f"status: {got!r} is not a status; send one of {', '.join(STATUSES)}")
    return got or DEFAULT_STATUS


def check_field(field: str, value: object) -> str:
    """One field's value as stored ("" clears it; a cleared status is "Not started"). OutlineError, naming the field and what to send."""
    if field not in FIELDS:
        raise OutlineError(f"{field!r} is not a planning field; the fields are {', '.join(FIELDS)}")
    try:
        got = _text_of(value)
    except OutlineError as e:
        raise OutlineError(f"{field}: {e}") from e
    return {"budget": _pages, "due": _day, "status": _status}.get(field, lambda g: _name(field, g))(got)


def check_values(values: Values) -> dict[str, str]:
    """The fields to set, each checked and as stored. OutlineError when none is given or any is wrong (the first wrong one is named)."""
    if not values:
        raise OutlineError(f"set: give at least one field to set ({', '.join(FIELDS)})")
    return {f: check_field(f, v) for f, v in values.items()}


def fields_of(p: Rec) -> Rec:
    """A part's planning fields, with the default of each that a record made before them (or never set) does not have."""
    return {"owner": text(p, "owner"), "reviewer": text(p, "reviewer"), "budget": text(p, "budget"), "due": text(p, "due"),
            "status": text(p, "status") or DEFAULT_STATUS}


def owners_of(record: Rec) -> Rec:
    """The owners of the whole response and of packaging and sending."""
    got = sub(record, "owners")
    return {k: text(got, k) for k in GROUPS}


def same_person(p: Rec) -> bool:
    """Whether the part's owner and reviewer are the same person (the names alike, case and spaces aside): the page and the chat warn."""
    owner, reviewer = (" ".join(text(p, f).lower().split()) for f in ("owner", "reviewer"))
    return bool(owner) and owner == reviewer


def planning_counts(record: Rec) -> Rec:
    """How many parts have no owner and no reviewer, and how many have a budget and a draft due date."""
    parts = recs(record, "parts")
    return {"no_owner": sum(1 for p in parts if not text(p, "owner")), "no_reviewer": sum(1 for p in parts if not text(p, "reviewer")),
            "with_budget": sum(1 for p in parts if text(p, "budget")), "with_due": sum(1 for p in parts if text(p, "due"))}


# ---- kept when the outline is made again
def planning_of(record: Rec) -> Rec:
    """What the outline made again keeps of this one: {"parts": title -> the fields set, "owners": the two owners}. A part with
    nothing set is not in it. By title: of two parts with the same title the first keeps them."""
    kept: Rec = {}
    for p in recs(record, "parts"):
        got: Rec = {f: v for f, v in fields_of(p).items() if v and not (f == "status" and v == DEFAULT_STATUS)}
        if got and text(p, "title") not in kept:
            kept[text(p, "title")] = got
    return {"parts": kept, "owners": {k: v for k, v in owners_of(record).items() if v}}


def part_fields(planning: Rec, title: str) -> Rec:
    """The fields a part of this title keeps from `planning` (`planning_of` of the outline it is made again from)."""
    return fields_of(sub(sub(planning, "parts"), title))


def owners_kept(planning: Rec) -> Rec:
    return owners_of({"owners": sub(planning, "owners")})


# ---- set by people
def _targets(record: Rec, keys: Sequence[str]) -> list[str]:
    """The keys to set, each a part's key or a group's (`GROUPS`); OutlineError for none, an unknown one or one listed twice."""
    if not keys:
        raise OutlineError("parts: give at least one section key")
    have = [text(p, "key") for p in recs(record, "parts")]
    for k in keys:
        if k not in have and k not in GROUPS:
            raise OutlineError(f"{k!r} is not a section of outline {text(record, 'id')}; the keys are {', '.join(have)} and "
                               + " and ".join(f"{g} ({w})" for g, w in GROUPS.items()))
    if len(set(keys)) != len(keys):
        raise OutlineError("a section is listed twice: " + ", ".join(sorted({k for k in keys if keys.count(k) > 1})))
    return list(keys)


def set_planning(record: Rec, keys: Sequence[str], values: Values) -> tuple[Rec, list[Rec]]:
    """The record with the fields set on each of the sections (`keys`: part keys, and `whole` or `sending`, which take an owner only),
    and what changed: one {"key", "title", "was", "now"} per section where a value differs (both: field -> value, the fields that
    changed). All or nothing: OutlineError, with nothing changed, when no section or field is given, a key is not a section, a group
    is given a field other than owner, or a value is wrong. The record given is not changed."""
    got = check_values(values)
    targets = _targets(record, keys)
    if any(k in GROUPS for k in targets) and (extra := [f for f in got if f != "owner"]):
        raise OutlineError(f"{', '.join(k for k in targets if k in GROUPS)}: only the owner is set there; {', '.join(extra)} "
                           "can be set on a section")
    new = copy.deepcopy(record)
    owners = owners_of(new)
    changes: list[Rec] = []
    for k in targets:
        if k in GROUPS:
            was, now = {"owner": text(owners, k)}, {"owner": got["owner"]}
            owners[k] = got["owner"]
            title = GROUPS[k]
        else:
            p = next(p for p in recs(new, "parts") if text(p, "key") == k)
            had = fields_of(p)
            p.update(had | got)
            was, now, title = {f: text(had, f) for f in got}, dict(got), text(p, "title")
        shown = [f for f in now if was[f] != now[f]]
        if shown:
            changes.append({"key": k, "title": title, "was": {f: was[f] for f in shown}, "now": {f: now[f] for f in shown}})
    new["owners"] = owners
    return new, changes
