"""A write-up: a summary in sections the chat writes when the customer asks for one (DECISIONS 9.36).

It is written from the bid's facts, never from a document, in three steps (the split mode of the picture POC, deleted 2026-12-02):
1. PLAN (one model call): sections, each with the pictures and tables to show under it, the takeaway, and claims, each
   claim citing the facts it rests on and recording any comparison it makes from a table.
2. CHECK (code): a claim keeps only facts the plan was shown and must hold every figure of its statement in them, or it is
   dropped; a recorded comparison is recomputed from the table's own cells and corrected when wrong; a picture or table
   is shown only if one of the facts comes from it.
3. WRITE (one model call, no document): the checked plan into prose. A section is `checked` when every figure of its
   text is in the facts it cites (summaries/check.py, the Overview's own check).
The write-up is stored in the bid's chat folder; the chat's answer names it as `[[summary:<id>]]` and the page draws the
stored one, so what the customer reads is what was checked.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..domain.ids import prompt_hash
from ..domain.records import Rec, number, recs, strs, text
from ..domain.tables import WholeTable, table_around, whole_table
from ..domain.types import Json
from ..domain.units import Unit, kind_of_id, picture_of
from ..extract.pictures import label_parts
from ..llm import CompletionClient
from ..store import read_json_or, write_json
from ..store.layout import BidPaths
from ..text.templates import load
from .check import passes
from .compare import KINDS, Comparison, recompute
from .fingerprint import Change, one_line
from .parse import CHANGE_ID, change_ids
from .prompt import CHANGES, change_text, from_picture

MAX_FACTS = 400
EFFORT = "medium"  # at low, the writer turned a correct claim into a wrong one (the picture POC, 2026-12-02)
Units = Callable[[int], Sequence[Unit]]


@dataclass
class Exhibit:
    id: str  # P1, P2, ... for a picture; T1, T2, ... for a table
    kind: str  # picture, table
    doc_no: int
    unit: str  # the picture's ID, or the table's first row
    label: str
    facts: list[str] = field(default_factory=list)
    table: WholeTable | None = None


# --- what the planner is shown ---------------------------------------------------------------


def _picture_label(units: Sequence[Unit], pid: str) -> str:
    u = next((x for x in units if x.id == pid), None)
    parts = label_parts(u.text) if u is not None else None
    return f"{parts[0].replace('_', ' ')}: {parts[1]}" if parts and parts[1] else (parts[0].replace("_", " ") if parts else "picture")


def _found(c: Rec, units: Units) -> tuple[str, str, WholeTable | None] | None:
    """The picture or table a citation is in: (kind, unit, table), or None for plain text."""
    uid, no = text(c, "id"), number(c, "doc_no")
    if picture_of(uid):
        return "picture", picture_of(uid), None
    if kind_of_id(uid) == "table_row":
        try:
            first = table_around(units(no), uid)[0].id
            return "table", first, whole_table(units(no), first)
        except ValueError:
            return None
    return None


def exhibits_of(facts: Sequence[Rec], units: Units) -> list[Exhibit]:
    """The pictures and tables the facts come from, once each, with the facts from each."""
    found: dict[tuple[str, int, str], Exhibit] = {}
    for f in facts:
        for c in recs(f, "citations"):
            got = _found(c, units)
            if got is None:
                continue
            kind, unit, table = got
            no = number(c, "doc_no")
            key = (kind, no, unit)
            if key not in found:
                n = sum(e.kind == kind for e in found.values()) + 1
                label = _picture_label(units(no), unit) if kind == "picture" else (table.caption if table else "") or "table"
                found[key] = Exhibit(f"{'P' if kind == 'picture' else 'T'}{n}", kind, no, unit, label, table=table)
            if text(f, "fact_id") not in found[key].facts:
                found[key].facts.append(text(f, "fact_id"))
    return list(found.values())


def _table_lines(t: WholeTable) -> list[str]:
    head = " | ".join(t.header)
    return [f"    columns: {head}", *(f"    {r.id}: {' | '.join(c)}" for r, c in zip(t.rows[:30], t.cells[:30]))]


def catalogue(facts: Sequence[Rec], exhibits: Sequence[Exhibit], changes: Sequence[Change] = ()) -> str:
    """What the planner reads: each fact as `[f_id] (category) text`, the bid team's changes as `[C1] what|who and when|why`,
    then the pictures and tables the facts come from."""
    lines = [f"[{text(f, 'fact_id')}] ({text(f, 'category')}) {text(f, 'text')}" for f in facts]
    lines += [f"[{c.id}] {change_text(c, lambda i: i)}|{c.by}|{one_line(c.reason)}" for c in changes]
    for e in exhibits:
        lines.append(f"{e.id}: {e.kind} from document {e.doc_no}, {e.label}; facts {', '.join(e.facts)}")
        if e.table is not None:
            lines += _table_lines(e.table)
    return "\n".join(lines)


# --- the plan ----------------------------------------------------------------------------------

PLAN_SYSTEM = load("fact_extractor.summaries", "prompts/writeup-plan.md") + "\n" + CHANGES
WRITE_SYSTEM = load("fact_extractor.summaries", "prompts/writeup-write.md")


@dataclass
class Claim:
    statement: str
    fact_ids: list[str]
    comparisons: list[tuple[str, Comparison]]  # (table exhibit ID, comparison)
    change_ids: list[str] = field(default_factory=list)  # the bid team's changes it rests on (C1, ...)


@dataclass
class Section:
    heading: str
    show: list[str]
    takeaway: str
    claims: list[Claim]


def _json(raw: str) -> Rec:
    """The JSON object of an answer (a ```json fence is allowed); ValueError when there is none."""
    m = re.search(r"\{.*\}", raw, re.S)
    data: Json = json.loads(m.group(0)) if m else None
    if not isinstance(data, dict):
        raise ValueError("the answer is not a JSON object")
    return data


def _comparison(r: Rec) -> tuple[str, Comparison] | None:
    kind, across = text(r, "kind"), text(r, "across")
    if kind not in KINDS or across not in ("rows", "columns"):
        return None
    return text(r, "table"), Comparison(kind, across, text(r, "within"), tuple(strs(r, "answer")), text(r, "than"))


def parse_plan(raw: str) -> tuple[str, list[Section]]:
    data = _json(raw)
    sections = []
    for s in recs(data, "sections"):
        claims = [Claim(text(c, "statement"), [i for i in strs(c, "fact_ids") if not CHANGE_ID.fullmatch(i.strip())],
                        [x for x in map(_comparison, recs(c, "comparisons")) if x],
                        change_ids(" ".join(i for i in strs(c, "fact_ids") if CHANGE_ID.fullmatch(i.strip()))))
                  for c in recs(s, "claims")]
        sections.append(Section(text(s, "heading"), strs(s, "show"), text(s, "takeaway"), claims))
    return text(data, "title"), sections


# --- the check ---------------------------------------------------------------------------------


@dataclass
class Report:
    claims: int = 0
    dropped: int = 0  # cited no known fact, or a figure not in its facts
    confirmed: int = 0
    corrected: int = 0
    unchecked: int = 0  # a comparison the table could not settle


def _check_comparisons(claim: Claim, exhibits: dict[str, Exhibit], *, facts: Sequence[Rec], report: Report) -> None:
    for tid, cmp in claim.comparisons:
        e = exhibits.get(tid)
        out = recompute(cmp, e.table) if e is not None and e.table is not None else None
        if out is None or out.status == "unchecked":
            report.unchecked += 1
        elif out.status == "confirmed":
            report.confirmed += 1
        else:  # the table's own statement replaces the claim, citing the facts of the rows it rests on
            report.corrected += 1
            claim.statement = out.fixed
            claim.fact_ids = [text(f, "fact_id") for f in facts if any(text(c, "id") in out.rows for c in recs(f, "citations"))]


def check_plan(sections: list[Section], facts: Sequence[Rec], exhibits: Sequence[Exhibit], *, changes: Sequence[Change] = ()) -> Report:
    """Check the plan in place against the facts and changes it was shown and the tables' cells."""
    by_id = {text(f, "fact_id"): f for f in facts}
    made = {c.id: c for c in changes}
    shown = {e.id: e for e in exhibits}
    report = Report()
    for s in sections:
        kept = []
        for claim in s.claims:
            report.claims += 1
            _check_comparisons(claim, shown, facts=facts, report=report)
            claim.fact_ids = [i for i in claim.fact_ids if i in by_id]
            claim.change_ids = [i for i in claim.change_ids if i in made]
            if passes(claim.statement, [by_id[i] for i in claim.fact_ids], [made[i] for i in claim.change_ids]):
                kept.append(claim)
            else:
                report.dropped += 1
        s.claims = kept
        cited = {i for c in kept for i in c.fact_ids}
        s.show = [x for x in s.show if x in shown and cited & set(shown[x].facts)]
        said = {i for c in kept for i in c.change_ids}
        if s.takeaway and not passes(s.takeaway, [by_id[i] for i in cited], [made[i] for i in said]):
            s.takeaway = ""
    return report


# --- write, check, store -----------------------------------------------------------------------


def writer_input(title: str, sections: Sequence[Section], exhibits: dict[str, Exhibit]) -> str:
    plan = {"title": title, "sections": [
        {"heading": s.heading, "show": [f"{x}: {exhibits[x].kind}, {exhibits[x].label}" for x in s.show], "takeaway": s.takeaway,
         "claims": [c.statement for c in s.claims]} for s in sections if s.claims]}
    return json.dumps(plan, ensure_ascii=False, indent=1)


def _exhibit_json(e: Exhibit) -> Rec:
    out: Rec = {"kind": e.kind, "doc_no": e.doc_no, "label": e.label}
    out["picture" if e.kind == "picture" else "row"] = e.unit
    return out


def _sections_json(written: Rec, planned: Sequence[Section], *, by_id: dict[str, Rec], exhibits: dict[str, Exhibit],
                   changes: Sequence[Change] = ()) -> list[Json]:
    out: list[Json] = []
    made = {c.id: c for c in changes}
    for w, s in zip(recs(written, "sections"), [s for s in planned if s.claims]):
        ids = list(dict.fromkeys(i for c in s.claims for i in c.fact_ids))
        said = [made[i] for i in dict.fromkeys(i for c in s.claims for i in c.change_ids) if i in made]
        body = text(w, "text")
        out.append({"heading": text(w, "heading") or s.heading, "text": body, "fact_ids": list(ids), "changes": [c.as_row() for c in said],
                    "checked": passes(body, [by_id[i] for i in ids], said), "exhibits": [_exhibit_json(exhibits[x]) for x in s.show]})
    return out


def _place(c: Rec) -> tuple[object, str, str]:
    return c.get("doc_no"), text(c, "page_label"), text(c, "section")


def select(visible: Sequence[Rec], *, doc_no: int | None = None, fact_ids: Sequence[str] = ()) -> list[Rec]:
    """The facts a write-up is made from: the ones named, else one document's, else the bid's (at most MAX_FACTS).
    Named facts bring the facts read off a picture on the same page of the same section: the text that introduces a
    picture rarely uses the words of what the picture shows, and the picture is what a summary should show."""
    if fact_ids:
        wanted = set(fact_ids)
        places = {_place(c) for f in visible if text(f, "fact_id") in wanted for c in recs(f, "citations")}
        return [f for f in visible if text(f, "fact_id") in wanted
                or (from_picture(f) and any(_place(c) in places for c in recs(f, "citations")))][:MAX_FACTS]
    if doc_no is not None:
        return [f for f in visible if f.get("doc_no") == doc_no][:MAX_FACTS]
    return list(visible[:MAX_FACTS])


@dataclass(frozen=True)
class Ask:
    about: str  # what the customer asked to be summarised, in their words
    facts: Sequence[Rec]
    units: Units
    changes: Sequence[Change] = ()  # what the bid team changed that the facts are about (summaries.fingerprint.changes)


async def write_up(client: CompletionClient, paths: BidPaths, ask: Ask) -> Rec:
    """Plan, check and write a summary of `ask.facts`, store it and return it (with its `id`). ValueError when the model's
    answers cannot be read or nothing survives the check."""
    exhibits = exhibits_of(ask.facts, ask.units)
    by_id = {text(f, "fact_id"): f for f in ask.facts}
    shown = {e.id: e for e in exhibits}
    user = f"The customer asked for: {ask.about}\n\nFACTS\n{catalogue(ask.facts, exhibits, ask.changes)}"
    title, sections = parse_plan(await client.ask(PLAN_SYSTEM, user, "WRITEUP_PLAN", effort=EFFORT))
    report = check_plan(sections, ask.facts, exhibits, changes=ask.changes)
    if not any(s.claims for s in sections):
        raise ValueError("no claim of the plan held up against the facts")
    written = _json(await client.ask(WRITE_SYSTEM, writer_input(title, sections, shown), "WRITEUP_WRITE", effort=EFFORT))
    body = _sections_json(written, sections, by_id=by_id, exhibits=shown, changes=ask.changes)
    pictures = sum(1 for s in body if isinstance(s, dict) for e in recs(s, "exhibits") if e.get("kind") == "picture")
    out: Rec = {"about": ask.about, "title": text(written, "title") or title, "sections": body,
                "checks": {"facts": len(ask.facts), "claims": report.claims, "dropped": report.dropped, "confirmed": report.confirmed,
                           "corrected": report.corrected, "unchecked": report.unchecked, "from_pictures": pictures}}
    out["created"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out["id"] = "w_" + hashlib.sha1(json.dumps(out, sort_keys=True).encode()).hexdigest()[:10]
    out["prompt"] = writeup_prompt()  # after the ID: it does not take part in it
    write_json(paths.writeup(text(out, "id")), out)
    return out


def writeup_prompt() -> str:
    """Which wording a write-up was planned and written with."""
    return prompt_hash(PLAN_SYSTEM, WRITE_SYSTEM)


def stored_writeups(paths: BidPaths) -> set[str]:
    """The IDs of the write-ups the bid has stored."""
    folder = paths.writeups
    return {p.stem for p in folder.glob("w_*.json")} if folder.is_dir() else set()


def stored_writeup(paths: BidPaths, writeup_id: str) -> Rec | None:
    """A stored write-up; None when the bid has no such one (or the ID is not one)."""
    if not re.fullmatch(r"w_[0-9a-f]{10}", writeup_id):
        return None
    raw = read_json_or(paths.writeup(writeup_id), None)
    return raw if isinstance(raw, dict) else None
