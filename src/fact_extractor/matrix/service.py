"""The compliance matrix of one bid: the model's stored answers, the team's decisions over them, and the view.

Three steps ask the model, only on request (`draft`): BLOCKS once for each buyer document, CROSSWALK once for the bid,
PLACE for the rows a block does not settle. Each answer is kept in `answers/matrix.json` with what it was asked about, so
it is never asked twice and a re-read document is known to need asking again. Everything else is code: the rows, and
the team's decisions from the ledger (`matrix` entries), which win over every answer.

The matrix is buyer-facing: a row that no part of the proposal answers (placed `none`) is listed apart, not in it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from ..bid.manifest import Bid, BidDocument
from ..bid.order import authority, issue_order, role
from ..bid.stored import stored_of
from ..domain.ledger import live_entries
from ..domain.records import Rec, rec_list, strs, sub, text
from ..domain.types import Json
from ..domain.units import Unit
from ..ledger import Ledger
from ..ledger import entries as ledger_entries
from ..llm import CallLog, CompletionClient, ModelUnavailable
from ..store import read_json_or, write_json
from . import blocks as blocks_step
from . import crosswalk, places, rows
from .model import NONE, ROW_KINDS, VOLUME, WHOLE, Block, Part, Place, Row

@dataclass(frozen=True)
class DocState:
    no: int
    label: str
    status: str  # "read", "stale" (the document was read again since), "missing" (never asked), "failed"
    error: str = ""
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class BlockView:
    block: Block
    place: Place
    rows: int  # rows in the matrix from this block
    yields: bool  # whether its kind makes rows


@dataclass(frozen=True)
class Plan:
    """The model calls `draft` would make now."""

    blocks: tuple[int, ...]  # documents to cut
    crosswalk: bool
    places: int  # PLACE calls (batches); an estimate while the blocks are not known

    @property
    def calls(self) -> int:
        return len(self.blocks) + int(self.crosswalk) + self.places


@dataclass(frozen=True)
class View:
    docs: list[DocState]
    parts: list[Part]
    blocks: list[BlockView]
    rows: list[Row]  # in the matrix
    outside: list[Row]  # placed where no part of the proposal answers them
    unplaced: list[Row]  # no place yet
    excluded: list[Row]  # the team said: not a requirement
    lost: list[Rec]  # team decisions whose block or row is no longer there
    plan: Plan
    problems: list[str]
    costs: Rec = field(default_factory=dict)


def lineage(docs: Mapping[str, BidDocument], doc: BidDocument) -> str:
    """The first document of the chain of reissues this one ends, by its ID."""
    seen = {doc.doc_id}
    while doc.previous and doc.previous in docs and doc.previous not in seen:
        doc = docs[doc.previous]
        seen.add(doc.doc_id)
    return doc.doc_id


def buyer_documents(bid: Bid) -> list[BidDocument]:
    """The buyer's own documents that are read and in force, in issue order: not an addendum (its changes are placed
    by their block, not yet built), not a document a reissue replaced."""
    m = bid.manifest()
    replaced = {d.previous for d in m.documents if d.previous}
    return [d for d in issue_order(m) if d.result and stored_of(bid.layout, d) is not None and authority(d) == "buyer"
            and role(d) == "base" and d.doc_id not in replaced]


def _hash(value: object) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:12]


@dataclass
class _Team:
    block: dict[str, Rec] = field(default_factory=dict)
    row: dict[str, Rec] = field(default_factory=dict)
    excluded: dict[str, Rec] = field(default_factory=dict)
    same: dict[str, Rec] = field(default_factory=dict)
    added: dict[str, Rec] = field(default_factory=dict)
    answer: dict[str, Rec] = field(default_factory=dict)


def team_decisions(ledger: Ledger) -> _Team:
    team = _Team()
    for e in live_entries(ledger.log()):
        if e.get("op") != "matrix":
            continue
        f = sub(e, "fields")
        what, key = text(f, "what"), text(f, "key")
        if what == "include":
            team.excluded.pop(key, None)
        elif what == "exclude":
            team.excluded[key] = e
        elif what in ("block", "row", "same", "answer"):
            getattr(team, what)[key] = e
        elif what == "add":
            team.added[key] = e
    return team


class MatrixService:
    def __init__(self, model: CompletionClient, *, log: CallLog | None = None) -> None:
        self.model = model
        self.log = log if log is not None else CallLog()

    # --- what is stored ---------------------------------------------------------------------

    @staticmethod
    def stored(bid: Bid) -> Rec:
        raw = read_json_or(bid.paths.matrix, {})
        return raw if isinstance(raw, dict) else {}

    @staticmethod
    def _units(bid: Bid, doc: BidDocument) -> Mapping[str, Unit]:
        s = stored_of(bid.layout, doc)
        tagged = s.tagged() if s else None
        return {str(k): u for k, u in tagged.anchors.items()} if tagged else {}

    def _read(self, bid: Bid) -> tuple[list[BidDocument], dict[int, Mapping[str, Unit]], list[DocState], list[Block],
                                       list[Part], list[str]]:
        docs = buyer_documents(bid)
        saved = sub(self.stored(bid), "docs")
        units = {d.no: self._units(bid, d) for d in docs}
        states: list[DocState] = []
        found: list[Block] = []
        parts: dict[str, Part] = {}
        problems: list[str] = []
        for d in docs:
            got = sub(saved, str(d.no))
            current = text(got, "result") == d.result and got.get("blocks") is not None
            status = "read" if current else "failed" if got.get("error") else "stale" if got.get("blocks") else "missing"
            states.append(DocState(d.no, d.label, status, text(got, "error"), tuple(strs(got, "problems"))))
            if not current:
                continue
            for raw in rec_list(got.get("blocks")):
                b = Block.from_json(raw)
                if all(u in units[d.no] for u in b.units):
                    found.append(b)
                else:
                    problems.append(f"{d.label}: block {b.label} names units the document no longer has")
            for raw in rec_list(got.get("parts")):
                p = Part.from_json(raw)
                parts.setdefault(p.key, p)
        return docs, units, states, found, [*parts.values()], problems

    # --- the view -----------------------------------------------------------------------------

    def view(self, ledger: Ledger) -> View:
        bid = ledger.bid
        stored = self.stored(bid)
        docs, units, states, blocks, parts, problems = self._read(bid)
        team = team_decisions(ledger)
        block_place = self._block_places(blocks, sub(sub(stored, "crosswalk"), "places"), team)
        built = rows.build(blocks, ledger.state().facts, units)
        built += [_added(e, blocks) for e in team.added.values()]
        by_key = {r.key: r for r in built}
        for key, e in team.same.items():  # a repeat folds into the row it repeats
            other = by_key.get(text(sub(e, "fields"), "as"))
            if key in by_key and other is not None and other.key != key:
                by_key[other.key] = replace(other, units=tuple(dict.fromkeys([*other.units, *by_key[key].units])),
                                            fact_ids=(*other.fact_ids, *by_key[key].fact_ids))
                del by_key[key]
        suggested = sub(sub(stored, "places"), "rows")
        in_matrix, outside, unplaced, excluded = [], [], [], []
        by_block = {b.key: b for b in blocks}
        for r in by_key.values():
            r = self._placed(r, by_block.get(r.block), block_place=block_place, suggested=suggested, team=team)
            if r.key in team.excluded:
                excluded.append(r)
            elif not r.place.targets:
                unplaced.append(r)
            elif r.place.targets == (NONE,):
                outside.append(r)
            else:
                in_matrix.append(r)
        counts: dict[str, int] = {}
        for r in in_matrix:
            counts[r.block] = counts.get(r.block, 0) + 1
        block_views = [BlockView(b, block_place.get(b.key, Place((), "")), counts.get(b.key, 0), b.kind in ROW_KINDS)
                       for b in blocks]
        known = {b.key for b in blocks} | set(by_key) | {text(sub(e, "fields"), "key") for e in team.same.values()}
        lost = [{**sub(e, "fields"), "at": e.get("at"), "id": e.get("id")}
                for group in (team.block, team.row, team.excluded, team.same, team.answer)
                for key, e in group.items() if key not in known]
        plan = self.plan(stored, states, blocks=blocks, parts=parts, all_rows=[*in_matrix, *unplaced, *outside])
        costs = {k: sub(stored, k).get("cost") for k in ("crosswalk", "places")}
        costs |= {f"blocks d{k}": sub(v, "cost") for k, v in sub(stored, "docs").items() if isinstance(v, dict)}
        return View(states, parts, block_views, in_matrix, outside, unplaced, excluded, lost, plan, problems,
                    {k: v for k, v in costs.items() if v})

    @staticmethod
    def _block_places(blocks: Sequence[Block], proposed: Rec, team: _Team) -> dict[str, Place]:
        out: dict[str, Place] = {}
        for b in blocks:
            mine = team.block.get(b.key)
            if mine is not None:
                out[b.key] = Place(tuple(strs(sub(mine, "fields"), "targets")) or (NONE,), "confirmed")
                continue
            got = sub(proposed, b.key)
            if got:
                out[b.key] = Place(tuple(strs(got, "targets")), text(got, "status"), text(got, "cite"), text(got, "why"))
            elif b.kind not in ROW_KINDS and b.kind != "background":
                out[b.key] = Place((NONE,), "")  # evaluation, rules, schedule: nothing to answer
        return out

    @staticmethod
    def _placed(r: Row, block: Block | None, *, block_place: Mapping[str, Place], suggested: Rec, team: _Team) -> Row:
        answer = sub(team.answer.get(r.key, {}), "fields")
        r = replace(r, answer=text(answer, "answer"), comment=text(answer, "comment"))
        mine = team.row.get(r.key)
        if mine is not None:
            return replace(r, place=Place(tuple(strs(sub(mine, "fields"), "targets")) or (NONE,), "confirmed"))
        if r.origin == "team":
            return replace(r, place=Place(tuple(strs(sub(team.added[r.key], "fields"), "targets")), "confirmed"))
        own = block_place.get(r.block, Place((), ""))
        got = sub(suggested, r.key)
        if needs_row_place(r, block) and got:
            row_targets = tuple(t for t in strs(got, "targets") if t != NONE)
            targets = tuple(dict.fromkeys([*own.targets, *row_targets])) if own.targets != (NONE,) else row_targets
            status = "suggested" if row_targets else own.status
            return replace(r, place=Place(targets or own.targets, status, own.cite, own.why))
        return replace(r, place=own)

    # --- what the model would be asked ---------------------------------------------------------

    def plan(self, stored: Rec, states: Sequence[DocState], *, blocks: Sequence[Block], parts: Sequence[Part],
             all_rows: Sequence[Row]) -> Plan:
        todo = tuple(s.no for s in states if s.status != "read")
        cross = bool(todo) or text(sub(stored, "crosswalk"), "input") != self._cross_input(blocks, parts)
        asked = sub(sub(stored, "places"), "rows")
        by_block = {b.key: b for b in blocks}
        need = [r for r in all_rows if needs_row_place(r, by_block.get(r.block)) and r.key not in asked]
        if todo and not blocks:
            need_n = 1  # unknown until the blocks are read; at least one batch when the bid has a buyer form
        else:
            need_n = -(-len(need) // places.BATCH)
        return Plan(todo, cross, need_n)

    @staticmethod
    def _cross_input(blocks: Sequence[Block], parts: Sequence[Part]) -> str:
        return _hash([[b.key, b.kind] for b in blocks if b.kind in ROW_KINDS] + [p.key for p in parts])

    # --- asking the model ----------------------------------------------------------------------

    async def draft(self, ledger: Ledger, *, fresh: bool = False) -> None:
        """Ask what is missing or stale (everything with `fresh`): BLOCKS, then CROSSWALK, then PLACE. A failed call is
        recorded on its step and stops the steps after it; it never raises."""
        bid = ledger.bid
        if fresh:
            write_json(bid.paths.matrix, {})
        docs, units, states, _, _, _ = self._read(bid)
        todo = [d for d in docs if fresh or next(s for s in states if s.no == d.no).status != "read"]
        await asyncio.gather(*(self._blocks(bid, d, units=units[d.no], line=lineage({x.doc_id: x for x in bid.manifest().documents}, d))
                               for d in todo))
        docs, units, states, blocks, parts, _ = self._read(bid)
        if any(s.status != "read" for s in states):
            return
        stored = self.stored(bid)
        if fresh or text(sub(stored, "crosswalk"), "input") != self._cross_input(blocks, parts) or sub(stored, "crosswalk").get("error"):
            if not await self._crosswalk(bid, docs, units=units, blocks=blocks, parts=parts):
                return
        await self._places(ledger, blocks=blocks, parts=parts)

    def _cost(self, purpose: str, since: int) -> Rec | None:
        found = [e for e in self.log.entries[since:] if e.purpose == purpose]
        if not found:
            return None
        e = found[-1]
        return {"input_tokens": e.usage.input_tokens, "output_tokens": e.usage.output_tokens, "seconds": e.seconds,
                "cost_usd": e.cost_usd}

    def _save(self, bid: Bid, fn: Callable[[Rec], object]) -> None:
        stored = self.stored(bid)
        fn(stored)
        write_json(bid.paths.matrix, stored)

    async def _ask(self, system: str, user: str, purpose: str) -> tuple[str, Rec | None, str]:
        since = len(self.log.entries)
        try:
            raw = await self.model.ask(system, user, purpose)
            return raw, self._cost(purpose, since), ""
        except Exception as e:  # recorded on its step, shown on the page
            return "", self._cost(purpose, since), str(e) if isinstance(e, ModelUnavailable) else f"{type(e).__name__}: {e}"

    async def _blocks(self, bid: Bid, doc: BidDocument, *, units: Mapping[str, Unit], line: str) -> None:
        s = stored_of(bid.layout, doc)
        tagged = s.tagged() if s else None
        if tagged is None:
            return
        raw, cost, error = await self._ask(blocks_step.SYSTEM, blocks_step.user_message(doc.label, tagged.text),
                                           f"MATRIX BLOCKS d{doc.no}")
        got: Rec = {"doc_id": doc.doc_id, "at": ledger_entries.now(), "cost": cost}
        if error:
            got |= {"error": error}
        else:
            ans = blocks_step.parse(raw, units, doc_no=doc.no, lineage=line)
            got |= {"result": doc.result, "blocks": [b.to_json() for b in ans.blocks],
                    "parts": [p.to_json() for p in ans.parts], "problems": [*ans.problems], "error": None}
        self._save(bid, _doc_saver(doc.no, got))

    async def _crosswalk(self, bid: Bid, docs: Sequence[BidDocument], *, units: Mapping[int, Mapping[str, Unit]],
                         blocks: Sequence[Block], parts: Sequence[Part]) -> bool:
        asked = [b for b in blocks if b.kind in ROW_KINDS]
        ch = crosswalk.choices(parts, asked)
        evidence = [(f"d{b.doc_no}:{u}", units[b.doc_no][u]) for b in blocks if b.kind in ("instructions", "evaluation")
                    for u in b.units]
        words = {b.key: rows.first_words(b, units[b.doc_no]) for b in asked}
        labels = {d.no: d.label for d in docs}
        raw, cost, error = await self._ask(crosswalk.SYSTEM, crosswalk.user_message(ch, parts, evidence, first_words=words, doc_labels=labels),
                                           "MATRIX CROSSWALK")
        got: Rec = {"at": ledger_entries.now(), "cost": cost, "input": self._cross_input(blocks, parts)}
        if error:
            got |= {"error": error}
        else:
            placed, problems = crosswalk.parse(raw, ch, parts=parts, evidence=dict(evidence))
            found: list[Json] = [*problems]
            got |= {"places": {k: {"targets": [*p.targets], "status": p.status, "cite": p.cite, "why": p.why}
                               for k, p in placed.items()}, "problems": found, "error": None}
        self._save(bid, lambda st: st.__setitem__("crosswalk", got))
        return not error

    async def _places(self, ledger: Ledger, *, blocks: Sequence[Block], parts: Sequence[Part]) -> None:
        bid = ledger.bid
        v = self.view(ledger)
        by_block = {b.key: b for b in blocks}
        asked = sub(sub(self.stored(bid), "places"), "rows")
        need = [r for r in [*v.rows, *v.unplaced, *v.outside]
                if needs_row_place(r, by_block.get(r.block)) and r.key not in asked]
        if not need:
            return
        ch = crosswalk.choices(parts, [])
        by_key = {p.key: p for p in parts}
        for i in range(0, len(need), places.BATCH):
            batch = need[i:i + places.BATCH]
            raw, cost, error = await self._ask(places.SYSTEM, places.user_message(ch, by_key, batch),
                                               f"MATRIX PLACE {i // places.BATCH + 1}")
            placed, problems = places.parse(raw, ch, batch) if not error else ({}, [])

            self._save(bid, _places_saver(placed, cost=cost, error=error, problems=problems))
            if error:
                return


def _doc_saver(no: int, got: Rec) -> Callable[[Rec], None]:
    def save(st: Rec) -> None:
        docs = st.setdefault("docs", {})
        assert isinstance(docs, dict)
        docs[str(no)] = got
    return save


def _places_saver(placed: Mapping[str, Place], *, cost: Rec | None, error: str, problems: list[str]) -> Callable[[Rec], None]:
    def save(st: Rec) -> None:
        got = st.setdefault("places", {})
        assert isinstance(got, dict)
        rows_got = got.setdefault("rows", {})
        assert isinstance(rows_got, dict)
        rows_got.update({k: {"targets": [*p.targets]} for k, p in placed.items()})
        got |= {"at": ledger_entries.now(), "error": error or None, "problems": [*strs(got, "problems"), *problems],
                "cost": cost}
    return save


def needs_row_place(r: Row, block: Block | None) -> bool:
    """A row its block does not place: a row of the buyer's form, a requirement in a background block."""
    return r.origin == "form row" or (block is not None and block.kind == "background" and r.origin == "fact")


def _added(e: Rec, blocks: Sequence[Block]) -> Row:
    f = sub(e, "fields")
    block = next((b for b in blocks if b.key == text(f, "block")), None)
    return Row(text(f, "key"), text(f, "block"), block.doc_no if block else 0, text(f, "label") or (block.label if block else ""),
               text(f, "text"), (), origin="team")


def target_label(target: str, parts: Mapping[str, Part]) -> str:
    """A place in words."""
    if target in parts:
        p = parts[target]
        return f"{p.key}: {p.title}" if p.title and p.title not in p.key else p.key
    if target.startswith(VOLUME):
        return f"All of {target.removeprefix(VOLUME)}"
    return {WHOLE: "Whole proposal", NONE: "Not in the proposal"}.get(target, target)
