"""Replay: the effective facts and conflicts, from the build and the log. Pure: no file, no model.

`replay(base, log, ...)` starts from the facts the build wrote and applies the live entries of the log in order, one handler
for each op. An add, edit, delete, set_value or retire that an answer to a conflict made (tagged with that resolve entry's
ID: `bid.team.choice_owners`) only counts while that resolve entry is live, so reopening a conflict takes its changes back
with it. An answer that picks "Ask the buyer" leaves the conflict open, with `asked` (the answer) set. The log is never re-sorted. `before` holds, for every edit
entry (undone ones too), the values it replaced at that point, and for every live set_value entry the value it replaced.

A team conflict (`bid.team`) shows only while its correction is live and still the newest of its key or fact; while one is
open on a value the team set, the value's status is "under_review" and `review` names the conflict.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from ..bid import team
from ..domain.words import DISMISS_LABEL
from ..bid.conflicts import CUSTOM_LABEL, conflict_json, document_from_json, option_from_json, raised_conflict, source_conflict
from ..bid.team import choice_owners
from ..domain.facts import ConflictOrigin
from ..domain.records import Rec, as_list, flag, items, rec_list, recs, strs, sub, text
from ..domain.types import Json
from . import entries
from .entries import EDITABLE
from .records import document_order, normalize
from .values import current_values

Citer = Callable[[str], Rec | None]  # a unit ID (in a bid, `d<no>:<unit>`) -> the citation of that unit, None when unknown


@dataclass
class State:
    facts: list[Rec]  # effective facts in document order, deleted ones included
    conflicts: list[Rec]  # open first
    before: dict[str, Rec] = field(default_factory=dict)  # edit or live set_value entry ID -> the values just before it
    values: list[Rec] = field(default_factory=list)  # the current value of every key, set values applied
    live: list[Rec] = field(default_factory=list)  # the log entries still in force, in log order (undone ones left out)

    def value(self, key: str) -> Rec | None:
        return next((v for v in self.values if v["key"] == key), None)

    def get(self, fact_id: str) -> Rec | None:
        return next((f for f in self.facts if f["fact_id"] == fact_id), None)

    def visible(self) -> list[Rec]:
        return [f for f in self.facts if not f["deleted"]]

    def conflict(self, conflict_id: str) -> Rec | None:
        return next((c for c in self.conflicts if c["id"] == conflict_id), None)


def _blank(rec: Rec) -> Rec:
    out = copy.deepcopy(rec)
    out.update(origin="extracted", edited=False, deleted=False, original=None, resolution=None, corrections=[])
    return out


def _user_fact(entry: Rec, base: Sequence[Rec], cite: Citer | None) -> Rec:
    """A customer-written fact. Citations come from the documents when they have the IDs. The fact belongs to the document
    its first citation is in (its run and deal too), else to the first document of the build."""
    f = sub(entry, "fields")
    cites: list[Json] = []
    unresolved: list[Json] = []
    for cid in strs(f, "citation_ids"):
        found = cite(cid) if cite is not None else None
        (cites.append(found) if found is not None else unresolved.append(cid))
    first = cites[0] if cites and isinstance(cites[0], dict) else {}
    home = next((r for r in base if text(first, "doc_id") and text(r, "doc_id") == text(first, "doc_id")),
                base[0] if base else {})
    rec = normalize([{
        "fact_id": entry["fact_id"], "doc_id": text(first, "doc_id") or text(home, "doc_id"), "run_id": text(home, "run_id"),
        "deal_id": text(home, "deal_id"), "category": f["category"], "text": f["text"], "flags": f.get("flags") or [],
        "note": text(f, "note"), "citations": cites, "unresolved_ids": unresolved, "origin": "user", "status": "valid"}])[0]
    rec.update(origin="user", edited=False, deleted=False, original=None, resolution=None, corrections=[entry["id"]])
    if first.get("doc_no"):  # a fact added in a bid sits with the document it cites
        rec.update(doc_no=first["doc_no"], level=first.get("level"))
    return rec


def _settle(c: Rec) -> None:
    """A conflict a later buyer document settled shows as resolved, unless the user had already resolved it: then it shows
    open again, because the answer they chose may no longer hold. A team conflict already chosen stays chosen: the later
    document is weighed against the team's value on its own."""
    if c["kind"] != "document" or not c["closed_by"]:
        return
    if c["status"] == "open":
        c["status"] = "resolved"
        c["resolution"] = {"option": None, "label": f"Settled by {c['closed_by']}", "text": "", "at": ""}
    elif c["origin"] != "team" and c["acknowledged"] != c["closed_by"]:  # the user chose before this document settled it
        c["previous_resolution"] = c["resolution"]
        c["status"], c["resolution"], c["note"] = "open", None, "A later document changes this"


def _settle_key(c: Rec, values: Sequence[Rec]) -> None:
    """A key conflict whose value a person has since set (the values route, or the chat) shows as resolved."""
    if c.get("origin") != "key" or c["status"] != "open":
        return
    key = text(c, "reason").removeprefix("key ")
    v = next((v for v in values if v["key"] == key), None)
    if v is not None and v["status"] == "decided":
        c["status"] = "resolved"
        c["resolution"] = {"option": None, "label": "The value was set", "text": text(v, "value"), "at": ""}


def _close_team(c: Rec, facts: Mapping[str, Rec]) -> None:
    """A team conflict whose document's facts a later document all replaced is closed by that one (`team.replacer`)."""
    if c.get("origin") != "team" or c["closed_by"]:
        return
    own = [f for i in strs(c, "fact_ids") if (f := facts.get(i)) is not None and text(f, "doc_id") == text(c, "doc_id")]
    if not own or not all("replaced" in items(f, "flags") for f in own):
        return
    by = [d for f in own if (d := team.replacer(f, facts)) and d != text(c, "doc_id")]
    if by:
        c["closed_by"] = by[0]


def _mark_review(values: Sequence[Rec], conflicts: Mapping[str, Rec], live: Sequence[Rec]) -> None:
    """A value the team set with a team conflict open on it is under review, with the conflict's ID."""
    keyed = {text(e, "id"): text(sub(e, "fields"), "key") for e in live if e.get("op") == "set_value"}
    open_on: dict[str, str] = {}
    for c in conflicts.values():
        key = keyed.get(team.entry_of(c), "") if c.get("origin") == "team" and c["status"] == "open" else ""
        if key:
            open_on.setdefault(key, text(c, "id"))
    for v in values:
        if v["key"] in open_on and v["status"] == "decided":
            v["status"], v["review"] = "under_review", open_on[v["key"]]


def _document_conflict(raw: Rec) -> Rec:
    c = conflict_json(document_from_json(raw))
    c.update(note="", acknowledged="")
    return c


def _raised_conflict(e: Rec) -> Rec:
    fields = sub(e, "fields")
    origin: ConflictOrigin = "consistency" if fields.get("origin") == "consistency" else "raised"
    options = [option_from_json(o) for o in rec_list(fields.get("options"))]
    c = raised_conflict(origin, text(e, "conflict_id"), text(fields, "title"), description=text(fields, "description"),
                        fact_ids=strs(fields, "fact_ids"), options=options)
    return conflict_json(c)


def _choice(c: Rec, picked: Sequence[int], custom: str) -> tuple[str, str]:
    """The label and text of what a resolve chose: its options (the labels joined, each option's text on its own line), with
    the customer's own words after them; or the customer's own answer alone."""
    opts = rec_list(c.get("options"))
    chosen = [opts[i] for i in picked if 0 <= i < len(opts)]
    if not chosen:
        return CUSTOM_LABEL, custom
    said = [t for o in chosen if (t := text(o, "text"))]
    return "; ".join(text(o, "label") for o in chosen), "\n".join([*said, *([custom] if custom else [])])


def _answer(c: Rec, fields: Rec, picked: Sequence[int], *, at: str) -> Rec:
    """The answer a resolve entry makes: option, label, words, time; `options` when several were picked; `dismissed` when the
    customer said it is not a real conflict (no option, the label `DISMISS_LABEL`)."""
    label, said = _choice(c, picked, text(fields, "text"))
    answer: Rec = {"option": picked[0] if picked else None, "label": label, "text": said, "at": at}
    if len(picked) > 1:
        answer["options"] = as_list(picked)
    if fields.get("dismissed") is True:
        answer["label"], answer["dismissed"] = DISMISS_LABEL, True
    if text(fields, "acting_as"):
        answer["acting_as"] = text(fields, "acting_as")
    return answer


def _asks_buyer(c: Rec, picked: Sequence[int]) -> bool:
    """Whether the answer includes "Ask the buyer": it changes nothing and the conflict stays open."""
    opts = rec_list(c.get("options"))
    return any(flag(opts[i], "question") for i in picked if 0 <= i < len(opts))


class _Replay:
    def __init__(self, base: Sequence[Rec], log: Sequence[Rec], *, cite: Citer | None, derived: Sequence[Rec],
                 issued: Mapping[str, str]) -> None:
        self.log, self.cite, self.issued = log, cite, issued
        self.live = team.in_force(log)
        self.live_ids = {text(e, "id") for e in self.live}
        self.before: dict[str, Rec] = {}
        self.base = list(base)
        self.facts = {text(r, "fact_id"): _blank(r) for r in base}
        self.originals = {text(r, "fact_id"): r for r in base}
        self.conflicts = self._derived_conflicts(derived)
        self.derived_ids: set[str] = set()

    def _derived_conflicts(self, derived: Sequence[Rec]) -> dict[str, Rec]:
        out: dict[str, Rec] = {}
        for q in self.base:
            if q["category"] == "Q":
                linked = [text(r, "fact_id") for r in self.base if text(q, "fact_id") in strs(r, "conflicts")]
                c = conflict_json(source_conflict(q, linked))
                out[text(c, "id")] = c
        for raw in derived:
            if raw.get("origin") == "team" and not team.in_view(raw, self.live):
                continue  # its correction was undone, a newer one replaced it, or another choice retired it
            if raw.get("id") and any(f in self.facts for f in strs(raw, "fact_ids")):
                out[text(raw, "id")] = _document_conflict(raw)
        return out

    def run(self) -> State:
        for e in self.log:
            fid = text(e, "fact_id")
            if e.get("op") == "edit" and fid in self.facts:
                self.before[text(e, "id")] = {k: copy.deepcopy(self.facts[fid].get(k)) for k in sub(e, "fields")}
            if text(e, "id") in self.live_ids:
                self._apply(e, fid)
        self._finish_facts()
        for c in self.conflicts.values():
            if c["kind"] == "source" and strs(c, "fact_ids")[0] in self.facts:
                c["title"] = self.facts[strs(c, "fact_ids")[0]]["text"]
            _close_team(c, self.facts)
            _settle(c)
        ordered = document_order(list(self.facts.values()))
        values = current_values(ordered, self.live, self.issued, before=self.before)
        for c in self.conflicts.values():
            _settle_key(c, values)
        _mark_review(values, self.conflicts, self.live)
        gone = {text(f, "fact_id") for f in ordered if f["deleted"]}
        shown = [c for c in self.conflicts.values() if not (c["kind"] == "source" and strs(c, "fact_ids")[0] in gone)]
        shown.sort(key=lambda c: c["status"] != "open")
        return State(ordered, shown, self.before, values, list(self.live))

    def _apply(self, e: Rec, fid: str) -> None:
        op = e.get("op")
        if op == "add":
            self.facts[fid] = _user_fact(e, self.base, self.cite)
        elif op in ("edit", "delete") and fid in self.facts:
            self._edit(e, fid, op == "delete")
        elif op == "ungroup":
            self._ungroup(text(sub(e, "fields"), "group_id"))
        elif op == "raise":
            self.conflicts[text(e, "conflict_id")] = _raised_conflict(e)
        elif op == "resolve":
            self._resolve(e)

    def _edit(self, e: Rec, fid: str, delete: bool) -> None:
        fact = self.facts[fid]
        fact["corrections"] = [*items(fact, "corrections"), e["id"]]
        if delete:
            fact["deleted"] = True
            return
        had = "replaced" in items(fact, "flags")
        for k, v in sub(e, "fields").items():
            fact[k] = list(v) if isinstance(v, list) else v
        if "replaced" not in items(fact, "flags"):
            fact["replaced_by"] = ""
        elif not had:
            fact["replaced_by"] = self._replacer(e, fid)

    def _replacer(self, e: Rec, fid: str) -> str:
        """The fact that replaces `fid` when a conflict's choice marks it replaced: the conflict's one other fact. An edit
        that is not a choice, or a choice among more than two facts, names none."""
        others = [x for x in strs(self.conflicts.get(text(e, "conflict_id")) or {}, "fact_ids") if x != fid]
        return others[0] if len(others) == 1 and others[0] in self.facts else ""

    def _ungroup(self, group_id: str) -> None:
        for f in self.facts.values():
            if f.get("group_id") and f["group_id"] == group_id:
                f["group_id"], f["group_kind"], f["group_title"] = "", "", ""

    def _resolve(self, e: Rec) -> None:
        c = self.conflicts.get(text(e, "conflict_id"))
        if c is None:
            return
        if c["kind"] == "source":
            self._resolve_source(c, e)
        else:
            self._resolve_raised(c, e)

    def _resolve_raised(self, c: Rec, e: Rec) -> None:
        f = sub(e, "fields")
        picked = entries.picks(f)
        answer = _answer(c, f, picked, at=text(e, "at"))
        if _asks_buyer(c, picked):
            c["status"], c["resolution"], c["asked"] = "open", None, answer  # asked, not answered: it stays open
            return
        c["status"], c["resolution"] = "resolved", answer
        c.pop("asked", None)  # an answer after the question closes it
        if c["kind"] == "document":
            c["acknowledged"] = text(f, "acknowledged")

    def _resolve_source(self, c: Rec, e: Rec) -> None:
        f = sub(e, "fields")
        picked = entries.picks(f)
        chosen = picked[0] if picked else None
        opts = rec_list(c.get("options"))
        answer = _answer(c, f, picked, at=text(e, "at"))
        label, said = text(answer, "label"), text(answer, "text")
        if _asks_buyer(c, picked):
            c["status"], c["resolution"], c["asked"] = "open", None, answer
            return
        c["status"], c["resolution"] = "resolved", answer
        c.pop("asked", None)
        ids = strs(c, "fact_ids")
        if ids[0] in self.facts:
            self.facts[ids[0]]["resolution"] = {"conflict_id": c["id"], "label": label, "text": said, "at": e["at"]}
        units = self._option_units(ids[0], opts)
        winners = units[chosen] if chosen is not None else set()
        losers = {u for i, us in enumerate(units) if i != chosen for u in us} - winners
        for fid in ids[1:]:
            self._after_source_choice(fid, chosen, winners=winners, losers=losers)

    def _option_units(self, q_id: str, opts: Sequence[Rec]) -> list[set[str]]:
        """The units each option of a contradiction stands for: a side's units, or, for a Q fact made before sides, the unit its option names."""
        sides = recs(self.facts.get(q_id, {}), "sides")
        if sides:
            return [set(strs(s, "ids")) for s in sides] + [set() for _ in opts[len(sides):]]
        return [{text(sub(o, "citation"), "id")} for o in opts]

    def _after_source_choice(self, fid: str, chosen: int | None, *, winners: set[str], losers: set[str]) -> None:
        fact = self.facts.get(fid)
        if fact is None:
            return
        if fact["status"] == "conflict":
            fact["status"] = "valid"
        cited = {text(x, "id") for x in recs(fact, "citations")}
        if chosen is not None and cited & losers and not cited & winners and "replaced" not in items(fact, "flags"):
            fact["flags"] = [*items(fact, "flags"), "replaced"]
            self.derived_ids.add(fid)  # set by the customer's choice, not an edit of the flags

    def _finish_facts(self) -> None:
        """What each fact says about its own history: edited or not, and what the extraction had."""
        for fid, fact in self.facts.items():
            if fact["origin"] != "extracted":
                fact["edited"] = len(items(fact, "corrections")) > 1
                continue
            b = self.originals[fid]
            now_flags = [x for x in items(fact, "flags") if not (fid in self.derived_ids and x == "replaced" and x not in items(b, "flags"))]
            diff = {k: copy.deepcopy(b[k]) for k in EDITABLE if (now_flags if k == "flags" else fact[k]) != b[k]}
            fact["original"] = diff or None
            fact["edited"] = bool(diff)


def replay(base: Sequence[Rec], log: Sequence[Rec], *, cite: Citer | None = None, derived: Sequence[Rec] = (),
           issued: Mapping[str, str] | None = None) -> State:
    """Effective facts and conflicts: the base records with the live log entries applied in order. `derived` is the content
    of a bid's `conflicts.json`: each becomes a conflict of kind "document", resolved like a raised one. An `ungroup`
    entry clears the group of its facts."""
    return _Replay(base, log, cite=cite, derived=derived, issued=issued or {}).run()


__all__ = ["Citer", "State", "choice_owners", "replay"]
