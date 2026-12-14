"""Units and votes become facts: a coded unit with the units that continue it, its category and flags, its text,
its citations, and the contradictions (Q facts) with the status they give the facts that share a unit.

A fact is one coded unit plus the units labelled as its continuation (at most `CONTINUATION_REACH` units back).
Its ID is a hash of the document and the unit: it does not move with the code, the wording or the run.
`mandatory` and `desirable` are read from the main unit's own wording in code (`text.modal`). A fact flagged `example`
(a worked example, DECISIONS 3.16) asks nothing of the bidder: it gets neither those flags nor a key and value.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from ..domain import ids as _ids
from ..domain.names import mention_key
from ..domain.types import Json, UnitId
from ..domain.units import Tagged, Unit, kind_of_id
from ..playbooks import Playbook
from ..text import modal_flags
from . import xref
from .check import CheckLine, Side
from .label import CONTINUES, Voted
from .state import Parsed, fact_text

CONTINUATION_REACH = 3  # a continuation attaches to a coded unit at most this many units back


@dataclass
class Group:
    """One fact: a coded unit and the continuation units after it."""

    main: str
    ids: list[str]
    voted: Voted


def group(voted: Mapping[str, Voted], units: Sequence[str], pb: Playbook) -> list[Group]:
    """The facts of a document: every coded unit, with the run of continuations after it (a run of
    continuations stays attached; one more than `CONTINUATION_REACH` units after the last attached unit does not).
    A picture unit is never a fact: it only names the picture, and what the picture shows is in its reading units.
    Nothing after it continues the fact before it."""
    out: list[Group] = []
    at = -CONTINUATION_REACH - 1
    for n, u in enumerate(units):
        v = voted[u]
        if kind_of_id(u) == "picture":
            at = -CONTINUATION_REACH - 1
        elif v.label in pb.codes:
            out.append(Group(u, [u], v))
            at = n
        elif v.label == CONTINUES and out and n - at <= CONTINUATION_REACH:
            out[-1].ids.append(u)
            at = n
    return out


def fact_id(doc_id: str, unit_id: str) -> str:
    """The fact is the unit: the ID holds no code and no wording."""
    return str(_ids.fact_id(doc_id, unit_id))


# --- the stored shape ---------------------------------------------------------------------


def _strs(items: Sequence[str]) -> list[Json]:
    return [*items]


def citation(doc_id: str, u: Unit) -> dict[str, Json]:
    """The unit as a fact cites it: where it stands and the words as written."""
    bbox: Json = [float(x) for x in u.bbox] if u.bbox else None
    out: dict[str, Json] = {
        "doc_id": doc_id, "id": u.id, "page": u.page, "page_label": u.page_label, "section": u.section,
        "text": u.text, "bbox": bbox,
    }
    if u.speaker:
        out["speaker"] = u.speaker
    if u.side:
        out["side"] = u.side
    return out


@dataclass
class FactRecord:
    """One fact as `facts.json` stores it."""

    fact_id: str
    deal_id: str
    doc_id: str
    run_id: str
    category: str
    text: str
    text_from: str  # "model" (the statement) or "rfp" (the source's own words)
    source_text: str
    citations: list[dict[str, Json]]
    origin: str  # LABEL for a coded unit; CHECK, XREF or CHECK,XREF for a contradiction
    status: str = "valid"
    also: str | None = None
    flags: list[str] = field(default_factory=list)
    votes: list[str] = field(default_factory=list)
    agreement: str = ""
    problems: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    keyed: Voted | None = None  # a coded unit also has the key and value its votes settled on
    mentions: list[str] = field(default_factory=list)  # the names its units mention (stored only when there are some)
    playbook: str = ""
    # The other units its statement took a figure, a name or a condition from (stored only when there are some). Not
    # `citations`: those are the fact's own units, which levels, relations and conflicts rely on.
    uses: list[dict[str, Json]] = field(default_factory=list)
    refused: str = ""  # why its statement was not shown; not stored, only the report reads it
    # A contradiction's sides: the words of each position and the IDs of the units that state it (stored only when there are some;
    # `citations` hold every unit of every side). A reading made before sides has none.
    sides: list[dict[str, Json]] = field(default_factory=list)

    def to_json(self) -> dict[str, Json]:
        out: dict[str, Json] = {
            "fact_id": self.fact_id, "deal_id": self.deal_id, "doc_id": self.doc_id, "run_id": self.run_id,
            "category": self.category, "also": self.also, "text": self.text, "text_from": self.text_from,
            "source_text": self.source_text, "citations": [*self.citations], "unresolved_ids": [],
            "flags": _strs(self.flags), "note": "", "status": self.status, "votes": _strs(self.votes),
            "agreement": self.agreement,
        }
        if self.keyed is not None:
            out.update({"key": self.keyed.key, "value": self.keyed.value, "key_votes": _strs(self.keyed.key_votes)})
        if self.mentions:
            out["mentions"] = _strs(self.mentions)
        if self.uses:
            out["uses"] = [*self.uses]
        if self.sides:
            out["sides"] = [*self.sides]
        out.update({"origin": self.origin})
        if self.keyed is not None:
            out["playbook"] = self.playbook
        out.update({"problems": _strs(self.problems), "conflicts": _strs(self.conflicts),
                    "group_id": "", "group_kind": "", "group_title": ""})
        return out


def fact_mentions(g: Group, voted: Mapping[str, Voted]) -> list[str]:
    """What a fact mentions: the names of its main unit and of each unit that continues it, once each."""
    out: dict[str, str] = {}
    for u in g.ids:
        v = g.voted if u == g.main else voted.get(u)
        for n in v.mentions if v else []:
            out.setdefault(mention_key(n), n)
    return list(out.values())


def _flags_and_key(v: Voted, main_text: str) -> tuple[list[str], Voted]:
    """The fact's flags and the votes it keeps its key and value from. The modal flags come from the main unit alone, so
    they do not move when a continuation joins or leaves. An example states no term: no modal flag, no key, no value."""
    if "example" in v.flags:
        return list(v.flags), replace(v, key="", value="", key_votes=[])
    return modal_flags(v.label, main_text) + v.flags, v


def label_records(groups: Sequence[Group], doc: Tagged, statements: Parsed, *, deal_id: str, run_id: str,
                  pb: Playbook, voted: Mapping[str, Voted] | None = None) -> list[FactRecord]:
    """The facts of the coded units. `voted` (every unit's votes) gives a fact the names its continuations mention;
    `statements` holds the statements and the units each names: a kept statement stores them as the fact's `uses`."""
    texts = {str(i): u.text for i, u in doc.anchors.items()}
    sections = {str(i): u.section for i, u in doc.anchors.items()}
    out = []
    for g in groups:
        v = g.voted
        units = [doc.anchors[UnitId(i)] for i in g.ids]
        shown = fact_text(g.main, g.ids, statements.statements, texts=texts, sections=sections, named=statements.named)
        flags, keyed = _flags_and_key(v, texts[g.main])
        out.append(FactRecord(
            fact_id=fact_id(doc.doc_id, g.main), deal_id=deal_id, doc_id=doc.doc_id, run_id=run_id,
            category=v.label, also=v.also, text=shown.text, text_from=shown.text_from,
            source_text=" ".join(u.text for u in units), citations=[citation(doc.doc_id, u) for u in units],
            flags=flags, votes=list(v.votes), agreement=f"{Counter(v.votes)[v.label]}/{len(v.votes)}",
            origin="LABEL", keyed=keyed, playbook=pb.name, mentions=fact_mentions(g, voted or {}),
            uses=[citation(doc.doc_id, doc.anchors[UnitId(u)]) for u in shown.uses], refused=shown.refused,
        ))
    return out


def refusals(records: Sequence[FactRecord]) -> list[dict[str, Json]]:
    """Each fact whose statement was refused: its main unit and why."""
    return [{"id": str(r.citations[0]["id"]), "reason": r.refused} for r in records if r.refused]


# --- contradictions -----------------------------------------------------------------------


@dataclass
class _Contradiction:
    text: str
    ids: list[str]
    problems: list[str]
    origin: str
    sides: list[Side] = field(default_factory=list)


def _merge_xref(checks: list[_Contradiction], problems: Sequence[xref.Problem], order: Mapping[str, int]) -> list[_Contradiction]:
    """A cross-reference problem about the same thing as a CHECK line is one fact: the CHECK wording, the units
    of both in document order, origin CHECK,XREF. The others are facts of their own, origin XREF."""
    matched = xref.match_problems([(list(c.ids), c.text) for c in checks], list(problems))
    alone = []
    for pi, p in enumerate(problems):
        if pi in matched:
            c = checks[matched[pi]]  # its sides stay: they are the model's reading of the places
            c.ids = sorted(set(c.ids) | set(p.ids), key=order.__getitem__)
            if "XREF" not in c.origin.split(","):
                c.origin += ",XREF"
        else:
            alone.append(_Contradiction(p.text, list(p.ids), [], "XREF", [Side(t, tuple(i)) for t, i in p.sides]))
    return [*checks, *alone]


def _one_per_unit_set(found: Sequence[_Contradiction]) -> list[_Contradiction]:
    """One Q fact per set of units; a second finding of the same set adds its origin to the first."""
    seen: dict[frozenset[str], _Contradiction] = {}
    for q in found:
        key = frozenset(q.ids)
        if key not in seen:
            seen[key] = q
        elif q.origin not in seen[key].origin.split(","):
            seen[key].origin += "," + q.origin
    return list(seen.values())


def q_records(check_lines: Sequence[CheckLine], xres: xref.Result, doc: Tagged, *, deal_id: str, run_id: str) -> list[FactRecord]:
    """Contradictions: the model's CHECK lines and the cross-reference problems verified in code. One Q fact
    per set of units."""
    order = {str(i): n for n, i in enumerate(doc.anchors)}
    checks = [_Contradiction(c.text, list(c.ids), list(c.problems), "CHECK", list(c.sides)) for c in check_lines]
    out = []
    for q in _one_per_unit_set(_merge_xref(checks, xres.problems, order)):
        units = [doc.anchors[UnitId(i)] for i in q.ids]
        out.append(FactRecord(
            fact_id=str(_ids.contradiction_id(doc.doc_id, q.ids)), deal_id=deal_id, doc_id=doc.doc_id, run_id=run_id,
            category="Q", text=q.text, text_from="model", source_text=" / ".join(u.text for u in units),
            citations=[citation(doc.doc_id, u) for u in units], origin=q.origin,
            status="needs_review" if q.problems else "valid", problems=q.problems,
            sides=[{"text": sd.text, "ids": [*sd.ids]} for sd in q.sides],
        ))
    return out


# --- the status a contradiction gives ----------------------------------------------------


def _texts(value: Json) -> list[dict[str, Json]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _cited(fact: Mapping[str, Json]) -> set[tuple[str, str]]:
    """The units a fact cites, each as the pair (document, ID): two documents of a bid both have a p1.1."""
    own = fact.get("doc_id")
    return {
        (str(c.get("doc_id") or own or ""), str(c["id"])) for c in _texts(fact.get("citations", []))
    }


def mark_conflicts(facts: Sequence[dict[str, Json]]) -> None:
    """Facts that share a unit with a Q fact get status conflict and the Q fact's ID."""
    qs = [(str(r["fact_id"]), _cited(r)) for r in facts if r["category"] == "Q"]
    for r in facts:
        if r["category"] == "Q":
            continue
        ids = _cited(r)
        found: list[Json] = [qid for qid, q_ids in qs if ids & q_ids]
        r["conflicts"] = found
        if found and r["status"] == "valid":
            r["status"] = "conflict"
