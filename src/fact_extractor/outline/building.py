"""The outline as it is built, for the page to draw while the run goes: the events sent to `Asker.show` (docs/CHAT.md, `outline_build`).

Six kinds, each a dict with "kind": `read` (how many items of each list and rules were read, no texts), `prescribed` (the titles of the
parts the buyer sets out), `parts` (every part of the response, in order, sent again in full whenever a fix changes them), `items`
(upserted by label: where each item sits, sent as each placing batch finishes and after every fix that moves one), `finding` (upserted
by id: what the check found, its state and what was done about it) and `written` (a part's plan, in the shape the page gets).

Code only: it reads the run and the draft and reports them. What the page was last shown is kept in `Seen`, so a fix sends only
what changed. Part keys never reach words the customer reads: `in_words` puts each part's title in their place.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..domain.records import Rec, as_list, items, recs, strs, sub, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .placing import bucket
from .shaping import labels_of

if TYPE_CHECKING:
    from .asking import Asker
    from .draft import Draft

WHERE = {"in_parts": "part", "group": "whole", "whole": "whole", "left_out": "left_out", "no_response": "no_response",
         "sending": "sending", "not_criteria": "not_criteria"}  # bucket -> where the page shows it; a group's rules go with the whole
STATE = {"open": "open", "fixed": "fixed", "asked": "question", "left": "left", "not settled": "not_settled"}  # a finding's state, shown
KEY = re.compile(r"\b[A-Z]+\d+\b")  # a part or group key (S3, V1) as a word; an item label has the same form but is never a key


@dataclass
class Seen:
    """What the page was last shown, so only what changed is sent again; and the title of every part and group key met in the run
    (a removed part's too), for `in_words`."""

    names: dict[str, str] = field(default_factory=dict)
    parts: list[Rec] | None = None
    items: dict[str, Rec] = field(default_factory=dict)
    findings: dict[str, Rec] = field(default_factory=dict)

    def note(self, parts: Iterable[Rec], groups: Iterable[Rec]) -> None:
        self.names.update({text(p, "key"): text(p, "title") for p in [*parts, *groups] if text(p, "key")})


def in_words(line: str, names: Mapping[str, str]) -> str:
    """A line with each part and group key in it replaced by its title: "S3 (Pricing)" and a bare "S3" both read "Pricing"."""
    for k, t in names.items():
        line = line.replace(f"{k} ({t})", t)
    return KEY.sub(lambda m: names.get(m.group(0)) or m.group(0), line)


def plan_shown(plan: Json) -> Rec | None:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    """A part's plan as the page shows it, whatever shape it was stored in: {"what_it_is", "must_show": [{"headline", "text", "labels"}], "risks",
    "split": {"decision", "reason", "at_part_level", "subsections": [{"title", "proposed", "labels"}]}}; None when there is none."""
    if not isinstance(plan, dict):
        return None
    sp = sub(plan, "split")
    decision = text(sp, "decision")
    return {"what_it_is": text(plan, "what_it_is"),
            "must_show": [{"headline": text(m, "headline"), "text": text(m, "text"), "labels": as_list(labels_of(m.get("labels")))}
                          for m in recs(plan, "must_show")],
            "risks": [str(r) for r in items(plan, "risks") if isinstance(r, str)],
            "split": {"decision": decision if decision in ("split", "no split") else "", "reason": text(sp, "reason"),
                      "at_part_level": as_list(labels_of(sp.get("at_part_level"))),
                      "subsections": [{"title": text(s, "title"), "proposed": s.get("proposed") is True, "labels": as_list(labels_of(s.get("labels")))}
                                      for s in recs(sp, "subsections")]}}


# ---- the events
def read_event(counts: Mapping[str, int]) -> Rec:
    """{"kind": "read", "counts": {"requirements", "gates", "criteria", "rules"}}: numbers only."""
    return {"kind": "read", "counts": dict(counts)}


def prescribed_event(titles: Iterable[str]) -> Rec:
    return {"kind": "prescribed", "titles": as_list(titles)}


def parts_view(parts: Iterable[Rec], groups: Iterable[Rec]) -> list[Rec]:
    """Every part in order: {"key", "title", "group" (its group's title or ""), "added" (not one of the buyer's), "purpose"}."""
    group_of = {k: text(g, "title") for g in groups for k in labels_of(g.get("parts"))}
    return [{"key": text(p, "key"), "title": text(p, "title"), "group": group_of.get(text(p, "key"), ""), "added": p.get("proposed") is True,
             "purpose": text(p, "purpose")} for p in parts]


def item_view(lab: str, placement: Rec | None, info: Rec, *, groups: Collection[str]) -> Rec:
    """Where one item sits: {"label", "text", "list", "main", "also", "where"}. `main` is the part that answers it in full and `also` the
    parts that only mention it (both empty unless it sits in a part); an item with no placement is "not_placed"."""
    places = strs(placement, "places") if placement else []
    where = WHERE[bucket(places, text(placement, "status"), groups)] if placement else "not_placed"
    main = text(placement, "main") if placement and where == "part" else ""
    also = [k for k in places if k not in (main, WHOLE) and k not in groups] if where == "part" else []
    return {"label": lab, "text": text(info, "text"), "list": text(info, "kind"), "main": main, "also": as_list(also), "where": where}


def finding_view(f: Rec, changes: Iterable[Rec], names: Mapping[str, str]) -> Rec:
    """One finding of the check: its words, its state, the part keys it names (`parts`: keys, for the page to map to titles) and what
    each change made for it did, all in words with titles for part keys."""
    i = text(f, "id")
    return {"kind": "finding", "id": i, "text": in_words(text(f, "what"), names), "state": STATE[text(f, "state")],
            "parts": as_list(strs(f, "parts")), "did": [in_words(text(c, "did"), names) for c in changes if c.get("finding") == i]}


def written_event(key: str, plan: Json) -> Rec:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    return {"kind": "written", "part": key, "plan": plan_shown(plan)}


# ---- sending what changed
def show_parts(asker: Asker, parts: list[Rec], groups: list[Rec]) -> None:
    """Every part, in full, when they differ from what the page was last shown. The titles are noted whether or not anyone is told."""
    asker.seen.note(parts, groups)
    if not asker.building:
        return
    now = parts_view(parts, groups)
    if now != asker.seen.parts:
        asker.seen.parts = now
        asker.show({"kind": "parts", "parts": as_list(now)})


def show_items(asker: Asker, views: Iterable[Rec]) -> None:
    """The items whose place differs from what the page was last shown, in one event; nothing when none does."""
    changed = [v for v in views if asker.seen.items.get(text(v, "label")) != v]
    for v in changed:
        asker.seen.items[text(v, "label")] = v
    if changed:
        asker.show({"kind": "items", "items": as_list(changed)})


def draft_items(draft: Draft) -> list[Rec]:
    groups = draft.group_keys()
    return [item_view(lab, e, draft.items_info.get(lab, {}), groups=groups) for lab, e in draft.placements.items()]


def show_findings(asker: Asker, draft: Draft) -> None:
    """Each finding that is new or whose words, state or what was done about it changed since the page was last shown."""
    if not asker.building:
        return
    for f in draft.findings.values():
        v = finding_view(f, draft.changes, asker.seen.names)
        if asker.seen.findings.get(text(f, "id")) != v:
            asker.seen.findings[text(f, "id")] = v
            asker.show(v)


def show_draft(asker: Asker, draft: Draft) -> None:
    """The parts, the items and the findings of the draft, each only where it changed."""
    show_parts(asker, draft.parts, draft.groups)
    if asker.building:
        show_items(asker, draft_items(draft))
    show_findings(asker, draft)


def opening(asker: Asker, draft: Draft) -> None:
    """A shorter run (an edit, an answer, a withdrawal) starts by showing the outline as it stood: its parts and every item. Its
    findings, settled before, are taken as shown: only what the run changes about them is sent."""
    asker.seen.note(draft.parts, draft.groups)
    if not asker.building:
        return
    asker.seen.findings = {text(f, "id"): finding_view(f, draft.changes, asker.seen.names) for f in draft.findings.values()}
    show_parts(asker, draft.parts, draft.groups)
    show_items(asker, draft_items(draft))


def show_fix(asker: Asker, draft: Draft, did: str) -> None:
    """One change applied to the draft: what it did, said in words with titles for part keys, then what it changed shown."""
    asker.seen.note(draft.parts, draft.groups)
    asker.say(in_words(did, asker.seen.names))
    show_draft(asker, draft)
