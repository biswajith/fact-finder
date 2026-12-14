"""Build the bid's fact list from the stored result of every document. Deterministic: no model call.

Each extracted document's result is read in issue order. Every fact says which document it is from and every citation which
document, level and visibility; a reissued RFP drops the facts it carried over from its previous version; the stored
relations are applied in issue order (`ladder.apply`); the stored groups, pair answers and rule breaches are applied (a breach RELATE also found shows once, and rejecting
it removes both); a document read after a correction of the bid team that says otherwise raises a conflict (`team`); and the
facts, the derived conflicts and a report are written to `build/`. The correction log is read for three things only: the
relations the user rejected, the facts the team edited and the values the team set (`team.corrections`).
"""

from __future__ import annotations

import copy
from collections import Counter
from dataclasses import dataclass, field

from .. import company
from ..domain.facts import Conflict
from ..domain.records import Rec, add_flag, as_list, items, number, rec_list, recs, sub, text
from ..domain.types import Json
from ..playbooks import load as load_playbook
from ..store import read_json_or, read_jsonl, write_json
from . import breaches, group, keys, ladder, pairs, policy, team
from .conflicts import conflict_json
from .labels import name_of
from .levels import apply_levels, citation_level, show_speaker
from .manifest import Bid, BidDocument, Manifest, added_times
from .order import issue_order, role
from .reissue import bid_map
from .stored import Stored, stored_of


@dataclass
class _Built:
    """The bid as it is put together: the facts in issue order, the conflicts derived, what the report says."""

    facts: list[Rec] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    parts: list[Rec] = field(default_factory=list)
    reissues: list[Rec] = field(default_factory=list)
    rejected: set[str] = field(default_factory=set)  # the relation IDs the user rejected
    live: list[Rec] = field(default_factory=list)  # the correction log's entries in force (`team.in_force`)
    edited: dict[str, Rec] = field(default_factory=dict)  # fact_id -> the newest team edit of it
    held: list[tuple[Rec, Rec]] = field(default_factory=list)  # (an edited fact, a statement that would replace it)


def _read_documents(bid: Bid, manifest: Manifest) -> tuple[_Built, dict[str, Stored], BidDocument | None]:
    built = _Built()
    stored: dict[str, Stored] = {}
    first_base: BidDocument | None = None
    for d in issue_order(manifest):
        s = stored_of(bid.layout, d)
        if s is None:
            continue
        facts = copy.deepcopy(s.facts())
        for f in facts:
            f["doc_id"] = d.doc_id
        built.facts += facts
        stored[d.doc_id] = s
        built.parts.append({"doc_no": d.no, "doc_id": d.doc_id, "playbook": d.playbook, "result": d.result, "facts": len(facts)})
        if first_base is None and role(d) == "base":
            first_base = d
    return built, stored, first_base


def _stamp(built: _Built, manifest: Manifest) -> None:
    """Every fact says which document it is from and every citation which document, level and visibility; the fields the
    later steps fill are present and empty."""
    nos = manifest.numbers()
    by_id = {d.doc_id: d for d in manifest.documents}
    for r in built.facts:
        pb = load_playbook(by_id[text(r, "doc_id")].playbook)
        apply_levels(r, pb)
        show_speaker(r)
        r["doc_no"], r["playbook"] = nos[text(r, "doc_id")], pb.name
        for c in recs(r, "citations"):
            c["doc_id"] = text(c, "doc_id") or text(r, "doc_id")
            c["doc_no"] = nos.get(text(c, "doc_id"), number(r, "doc_no"))
            c["level"] = citation_level(pb, c)
            c["visibility"] = pb.visibility
        r["relations"], r["replaced_by"], r["stale"] = [], "", ""


def _apply_reissues(built: _Built, manifest: Manifest, stored: dict[str, Stored]) -> None:
    """The facts of a version that a reissued RFP replaces leave the current list: the ones the reissue carried are dropped
    (their counterpart in the new version continues), the rest stay, flagged `replaced`, with `stale` saying why."""
    carried: dict[str, set[str]] = {}
    for d in issue_order(manifest):
        s = stored.get(d.doc_id)
        if d.playbook != "reissued-rfp" or s is None or not d.previous:
            continue
        a = s.alignment()
        if a:
            carried.setdefault(d.previous, set()).update(sub(a, "facts").keys())
            built.reissues.append({
                "doc_no": d.no, "doc_id": d.doc_id, "previous": d.previous, "changed": len(items(a, "changed")),
                "new": len(items(a, "new")), "removed": len(items(a, "removed")), "carried_facts": len(sub(a, "facts"))})
    if not carried:
        return
    kept = []
    for r in built.facts:
        gone = carried.get(text(r, "doc_id"))
        if gone is None:
            kept.append(r)
        elif text(r, "fact_id") not in gone:
            add_flag(r, "replaced")
            r["replaced_by"], r["stale"] = "", "not in the reissued RFP"
            kept.append(r)
    built.facts = kept


def _apply_relations(bid: Bid, built: _Built, manifest: Manifest, *, stored: dict[str, Stored]) -> None:
    """Apply every document's stored relations in issue order (`ladder.apply`), with the relations the user rejected left
    out. A fact the team edited is not replaced: the pair is held for `_apply_team`."""
    docs = [d for d in issue_order(manifest) if d.doc_id in stored]
    by_doc: dict[str, list[Rec]] = {}
    for r in built.facts:
        by_doc.setdefault(text(r, "doc_id"), []).append(r)
    rejected = {text(sub(e, "fields"), "relation_id") for e in built.live if e.get("op") == "reject_relation"}
    ids = bid_map(bid)  # a user edit on a fact of an older version belongs to its carried counterpart
    built.edited = {ids.get(fid, fid): e for fid, e in team.corrections(built.live).edits.items()}
    units = {d.doc_id: [{k: u.get(k, "") for k in ("id", "kind", "side", "text")} for u in stored[d.doc_id].unit_rows()] for d in docs}
    relations = {d.doc_id: stored[d.doc_id].relations() for d in docs}
    applied = ladder.apply(docs, by_doc, relations, rejected=rejected, precedence=manifest.precedence, units_by_doc=units,
                           edited=built.edited)
    built.facts, built.conflicts, built.rejected, built.held = applied.facts, applied.conflicts, rejected, applied.held
    for fact, statement in team.known(built.held, built.edited, added_times(bid, manifest)):
        ladder.replace_held(fact, statement)  # the team edited knowing that document


def _apply_answers(bid: Bid, built: _Built, manifest: Manifest) -> None:
    """The groups, the pair answers and the plans that break a rule, as the bid-level model calls stored them: each
    replaces nothing a document came with, and asks no model."""
    stored_groups = read_json_or(bid.paths.groups, None)
    if isinstance(stored_groups, dict) and stored_groups:
        group.apply_stored_groups(built.facts, stored_groups, bid.bid_id)
    answers = read_json_or(bid.paths.pairs, None)
    if isinstance(answers, dict) and answers:
        order = [d.doc_id for d in issue_order(manifest)]
        built.conflicts += pairs.settle(pairs.pairs(built.facts), answers, pairs.Standing(built.facts, order, manifest.precedence, {d.doc_id: name_of(d) for d in manifest.documents}))
    found = read_json_or(bid.paths.breaches, None)
    if isinstance(found, dict) and found:  # a breach RELATE also found has the same ID: it shows once
        have = {c.id for c in built.conflicts}
        built.conflicts += [c for c in breaches.conflicts(built.facts, found, {d.doc_id: name_of(d) for d in manifest.documents},
                                                rejected=built.rejected)
                            if c.id not in have]
    asked = read_json_or(bid.paths.policy, None)  # the company rules a buyer term or a plan of ours breaks (the rules as they are now)
    if isinstance(asked, dict) and asked:
        built.conflicts += policy.conflicts(built.facts, asked, company.RuleBook(bid.layout).view().rules,
                                            names={d.doc_id: name_of(d) for d in manifest.documents})


def _apply_keys(built: _Built, manifest: Manifest) -> None:
    """A value two buyer sources state differently is a conflict of origin `key` (`keys.key_conflict`): it shows in Values
    and in Conflicts, and choosing an option sets the key's value."""
    issued = {d.doc_id: d.issue_date or "" for d in manifest.documents}
    built.conflicts += keys.key_conflicts(keys.values(built.facts, issued))


def _apply_team(bid: Bid, built: _Built, manifest: Manifest) -> None:
    """A document added after a correction of the bid team that says otherwise raises a conflict of origin `team`, one for
    each (correction, document) (`bid.team`): a value the team set, or a fact the team edited that it replaces."""
    docs, added = issue_order(manifest), added_times(bid, manifest)
    built.conflicts += team.value_conflicts(built.facts, built.live, docs, added=added)
    built.conflicts += team.edit_conflicts(built.held, built.edited, docs, added=added)


def _report(bid: Bid, built: _Built, *, first_base: BidDocument | None, stored: dict[str, Stored]) -> Rec:
    rep = stored[first_base.doc_id].report() if first_base is not None else {}
    report: Rec = {
        "bid_id": bid.bid_id, "documents": as_list(built.parts), "facts": len(built.facts), "pages": number(rep, "pages"),
        "doc_id": bid.bid_id, "run_id": "bid",
    }
    if built.reissues:
        report["reissues"] = as_list(built.reissues)
    return report


def build(bid: Bid) -> list[Rec]:
    """Derive the bid's `build/facts.json`, `conflicts.json` and `report.json` from the stored result of every extracted
    document, in issue order. Deterministic; calls no model. Returns the facts. A bid with no extracted document gets no
    files."""
    with bid.lock:
        manifest = bid.manifest()
        built, stored, first_base = _read_documents(bid, manifest)
        if not built.parts:
            return []
        _stamp(built, manifest)
        built.live = team.in_force(rec_list(as_list(read_jsonl(bid.paths.corrections, strict=False))))
        _apply_reissues(built, manifest, stored)
        _apply_relations(bid, built, manifest, stored=stored)
        _apply_answers(bid, built, manifest)
        _apply_keys(built, manifest)
        _apply_team(bid, built, manifest)
        write_json(bid.paths.report, _report(bid, built, first_base=first_base, stored=stored))
        write_json(bid.paths.conflicts, as_list([conflict_json(c) for c in built.conflicts]))
        write_json(bid.paths.facts, as_list(built.facts))
        return built.facts


def counts(facts: list[Rec]) -> dict[str, Json]:
    """The report's counts of a fact list: how many, by category and by status."""
    return {"facts": len(facts), "by_category": dict(Counter(text(f, "category") for f in facts)),
            "by_status": dict(Counter(text(f, "status") for f in facts))}


__all__ = ["build", "counts"]
