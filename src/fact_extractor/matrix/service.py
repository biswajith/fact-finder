"""The compliance matrix of one bid: the model's stored answers, the team's decisions over them, and the view.

Three steps ask the model, only on request (`draft`): BLOCKS once for each buyer document (once more when its answer has
lines code could not use), CROSSWALK once for the bid, PLACE
for the rows a block does not settle. A buyer's base document is asked BLOCKS when it is read (`roles`), and its answer is
kept here for the result that reading made, so the draft finds it current. Each answer is kept in `answers/matrix.json` with what it was asked about, so
it is never asked twice and a re-read document is known to need asking again. Everything else is code: the rows, and
the team's decisions from the ledger (`matrix` entries), which win over every answer.

The matrix is buyer-facing: a row that no part of the proposal answers (placed `none`) is listed apart, not in it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from ..bid.manifest import Bid, BidDocument
from ..bid.order import authority, issue_order, role
from ..bid.roles import Roles
from ..bid.stored import stored_of
from ..domain.ids import prompt_hash
from ..domain.ledger import live_entries
from ..domain.records import Rec, rec_list, strs, sub, text
from ..domain.types import Json
from ..domain.units import Tagged, Unit
from ..ledger import Ledger
from ..ledger import entries as ledger_entries
from ..llm import CompletionClient, ModelUnavailable
from ..store import read_json_or, write_json
from . import blocks as blocks_step
from . import crosswalk, places, purposes, rows
from .model import NONE, ROW_KINDS, VOLUME, WHOLE, Block, Part, Place, Row, place_list, unit_ref


class BlocksFailed(Exception):
    """The BLOCKS call of a document being read failed; the message is the call's error."""


@dataclass(frozen=True)
class AskedBlocks:
    raw: str  # the model's answer
    error: str  # why the call failed; "" when it did not
    answer: blocks_step.Answer | None  # its blocks and parts, checked; None when the call failed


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
class View:
    docs: list[DocState]
    parts: list[Part]
    blocks: list[BlockView]
    rows: list[Row]  # in the matrix
    outside: list[Row]  # placed where no part of the proposal answers them
    unplaced: list[Row]  # no place yet
    excluded: list[Row]  # the team said: not a requirement
    lost: list[Rec]  # team decisions whose block or row is no longer there
    calls: int  # at most this many model calls if drafted now (0: nothing to ask)
    redo_calls: int  # at most this many to draft everything again
    problems: list[str]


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


def _current(got: Rec, d: BidDocument) -> bool:
    """Whether a document's stored BLOCKS answer was made for the result the document has now."""
    return text(got, "result") == d.result and got.get("blocks") is not None


def _hash(value: object) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:12]


@dataclass
class _Team:
    block: dict[str, Rec] = field(default_factory=dict)
    row: dict[str, Rec] = field(default_factory=dict)
    excluded: dict[str, Rec] = field(default_factory=dict)
    answer: dict[str, Rec] = field(default_factory=dict)


def _team_decisions(ledger: Ledger) -> _Team:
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
        elif what in ("block", "row", "answer"):
            getattr(team, what)[key] = e
    return team


class MatrixService:
    def __init__(self, model: CompletionClient) -> None:
        self.model = model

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
        parts: dict[str, Part] = {}  # by identity: the first document to name a part names it
        problems: list[str] = []
        for d in docs:
            got = sub(saved, str(d.no))
            current = _current(got, d)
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
                _add_part(parts, Part.from_json(raw))
        return docs, units, states, found, [*parts.values()], problems

    @staticmethod
    def purposes_of(bid: Bid) -> dict[int, tuple[list[Block], list[Part]]]:
        """The blocks and parts of each buyer document whose stored answer is current, by document number; a document with
        none stored, or read again since, is left out. Each document's own parts (not merged across documents)."""
        saved = sub(MatrixService.stored(bid), "docs")
        out: dict[int, tuple[list[Block], list[Part]]] = {}
        for d in buyer_documents(bid):
            got = sub(saved, str(d.no))
            if _current(got, d):
                out[d.no] = ([Block.from_json(b) for b in rec_list(got.get("blocks"))],
                             [Part.from_json(p) for p in rec_list(got.get("parts"))])
        return out

    # --- the view -----------------------------------------------------------------------------

    def view(self, ledger: Ledger) -> View:
        bid = ledger.bid
        stored = self.stored(bid)
        docs, units, states, blocks, parts, problems = self._read(bid)
        problems += _step_errors(stored)
        team = _team_decisions(ledger)
        block_place = _block_places(blocks, sub(sub(stored, "crosswalk"), "places"), team)
        found = {r.key: r for r in rows.build(blocks, ledger.state().facts, units)}
        known_places = {t: t for _, t, _ in place_list(parts)} | {a: p.key for p in parts for a in p.also}
        ctx = _Placing({b.key: b for b in blocks}, block_place, sub(sub(stored, "places"), "rows"), team,
                       {unit_ref(p.doc_no, p.cite): p.key for p in parts},
                       {unit_ref(b.doc_no, u): b.key for b in blocks for u in b.units}, known_places,
                       {VOLUME + v: frozenset(p.key for p in parts if p.volume == v) for v in {p.volume for p in parts if p.volume}})
        in_matrix, outside, unplaced, excluded = _sorted(found.values(), ctx)
        counts = Counter(r.block for r in in_matrix)
        block_views = [BlockView(b, ctx.place_of_block(b.key), counts[b.key], b.kind in ROW_KINDS) for b in blocks]
        known = {b.key for b in blocks} | set(found)
        lost = [{**sub(e, "fields"), "at": e.get("at"), "id": e.get("id")}
                for group in (team.block, team.row, team.excluded, team.answer) for key, e in group.items()
                if key not in known or not set(strs(sub(e, "fields"), "targets")) <= set(known_places)]
        asked = sub(sub(stored, "places"), "rows")
        placeable = [r for r in found.values() if needs_row_place(r, ctx.blocks.get(r.block))]
        todo = sum(s.status != "read" for s in states)
        cross = todo > 0 or text(sub(stored, "crosswalk"), "input") != self._cross_input(blocks, parts)
        calls = todo + int(cross) + (_batches(len([r for r in placeable if r.key not in asked])) if blocks else int(todo > 0))
        redo = len(docs) + 1 + max(1, _batches(len(placeable)))
        return View(states, parts, block_views, in_matrix, outside, unplaced, excluded, lost, calls, redo, problems)

    @staticmethod
    def _cross_input(blocks: Sequence[Block], parts: Sequence[Part]) -> str:
        return _hash([[b.key, b.kind] for b in blocks if b.kind in ROW_KINDS] + [p.key for p in parts])

    # --- asking the model ----------------------------------------------------------------------

    async def draft(self, ledger: Ledger, *, fresh: bool = False) -> None:
        """Ask what is missing or stale (everything with `fresh`): BLOCKS, then CROSSWALK, then PLACE. A failed call is
        recorded on its step and stops the steps after it; it never raises."""
        bid = ledger.bid
        docs, units, states, _, _, _ = self._read(bid)
        todo = [d for d in docs if fresh or next(s for s in states if s.no == d.no).status != "read"]
        docs_by_id = {x.doc_id: x for x in bid.manifest().documents}
        await asyncio.gather(*(self._blocks(bid, d, line=lineage(docs_by_id, d)) for d in todo))
        docs, units, states, blocks, parts, _ = self._read(bid)
        if any(s.status != "read" for s in states):
            return
        stored = self.stored(bid)
        if fresh or text(sub(stored, "crosswalk"), "input") != self._cross_input(blocks, parts) or sub(stored, "crosswalk").get("error"):
            if not await self._crosswalk(bid, docs, units=units, blocks=blocks, parts=parts):
                return
        await self._places(ledger, units=units, blocks=blocks, parts=parts, fresh=fresh)

    def _save(self, bid: Bid, fn: Callable[[Rec], object]) -> None:
        """Change the stored answers under the bid's lock: a reading keeps a document's BLOCKS answer from its own thread
        (`roles`) while a draft may be storing its steps."""
        with bid.lock:
            stored = self.stored(bid)
            fn(stored)
            write_json(bid.paths.matrix, stored)

    async def _ask(self, system: str, user: str, purpose: str) -> tuple[str, str]:
        """The answer and "", or "" and the error. Every call is logged by the client (`CallLog`)."""
        try:
            return await self.model.ask(system, user, purpose), ""
        except Exception as e:  # recorded on its step, shown on the page
            return "", str(e) if isinstance(e, ModelUnavailable) else f"{type(e).__name__}: {e}"

    async def ask_blocks(self, label: str, tagged: Tagged, *, doc_no: int, lineage: str, purpose: str) -> AskedBlocks:
        """BLOCKS over a tagged document the caller passes: the model is shown the document's layout (code, from its map)
        and then its units. The raw answer and its blocks and parts, or the error of the call."""
        units = [*tagged.anchors.values()]
        user = blocks_step.user_message(label, tagged.text, blocks_step.layout_lines(units))
        anchors = {str(k): u for k, u in tagged.anchors.items()}
        raw, error = await self._ask(blocks_step.SYSTEM, user, purpose)
        ans = None if error else blocks_step.parse(raw, anchors, doc_no=doc_no, lineage=lineage)
        if ans is not None and ans.problems:  # once more, with the bad lines shown; kept only when no worse
            raw2, error2 = await self._ask(blocks_step.SYSTEM, blocks_step.again_message(user, raw, ans.problems), f"{purpose} again")
            again = None if error2 else blocks_step.parse(raw2, anchors, doc_no=doc_no, lineage=lineage)
            if again is not None and len(again.problems) <= len(ans.problems):
                raw, ans = raw2, again
        return AskedBlocks(raw, error, ans)

    def _keep_blocks(self, bid: Bid, doc: BidDocument, asked: AskedBlocks, *, result: str) -> None:
        """What the matrix keeps of a document's BLOCKS answer, with the result it was asked about: a later draft finds it
        current (`_read`) for as long as the document is not read again."""
        ans = asked.answer
        if ans is None:  # keep what the last good answer gave; the error shows on the page
            self._save(bid, _doc_error_saver(doc.no, asked.error))
            return
        got: Rec = {"doc_id": doc.doc_id, "at": ledger_entries.now(), "raw": asked.raw, "prompt": prompt_hash(blocks_step.SYSTEM),
                    "result": result, "blocks": [b.to_json() for b in ans.blocks], "parts": [p.to_json() for p in ans.parts],
                    "problems": [*ans.problems], "error": None}
        self._save(bid, _doc_saver(doc.no, got))

    async def _blocks(self, bid: Bid, doc: BidDocument, *, line: str) -> None:
        s = stored_of(bid.layout, doc)
        tagged = s.tagged() if s else None
        if tagged is None:
            return
        asked = await self.ask_blocks(doc.label, tagged, doc_no=doc.no, lineage=line, purpose=f"MATRIX BLOCKS d{doc.no}")
        self._keep_blocks(bid, doc, asked, result=doc.result)

    async def roles(self, bid: Bid, doc: BidDocument, tagged: Tagged) -> Roles:
        """BLOCKS for a document being read (it is not stored yet): what each block is for, as the lines the reading shows
        before each block's first unit, and the way to keep the answer for the result the reading makes. Raises
        `BlocksFailed` when the call fails."""
        line = lineage({x.doc_id: x for x in bid.manifest().documents}, doc)
        asked = await self.ask_blocks(doc.label, tagged, doc_no=doc.no, lineage=line, purpose=f"MATRIX BLOCKS d{doc.no}")
        ans = asked.answer
        if ans is None:
            raise BlocksFailed(asked.error)
        return Roles(purposes.role_lines(ans.blocks, ans.parts), lambda result: self._keep_blocks(bid, doc, asked, result=result),
                     f"{len(ans.blocks)} blocks, {len(ans.parts)} parts")

    async def _crosswalk(self, bid: Bid, docs: Sequence[BidDocument], *, units: Mapping[int, Mapping[str, Unit]],
                         blocks: Sequence[Block], parts: Sequence[Part]) -> bool:
        asked = [b for b in blocks if b.kind in ROW_KINDS]
        ch = crosswalk.choices(parts, asked)
        evidence = [(unit_ref(b.doc_no, u), units[b.doc_no][u]) for b in blocks if b.kind in ("instructions", "evaluation")
                    for u in b.units]
        words = {b.key: rows.first_words(b, units[b.doc_no]) for b in asked}
        labels = {d.no: d.label for d in docs}
        raw, error = await self._ask(crosswalk.SYSTEM, crosswalk.user_message(ch, evidence, first_words=words, doc_labels=labels),
                                     "MATRIX CROSSWALK")
        got: Rec = {"at": ledger_entries.now(), "input": self._cross_input(blocks, parts), "raw": raw,
                    "prompt": prompt_hash(crosswalk.SYSTEM)}
        if error:  # keep the last good places
            got = {**sub(self.stored(bid), "crosswalk"), "error": error}
        else:
            placed, problems = crosswalk.parse(raw, ch, evidence={ref for ref, _ in evidence})
            found: list[Json] = [*problems]
            got |= {"places": {k: {"targets": [*p.targets], "status": p.status, "cite": p.cite}
                               for k, p in placed.items()}, "problems": found, "error": None}
        self._save(bid, lambda st: st.__setitem__("crosswalk", got))
        return not error

    async def _places(self, ledger: Ledger, *, units: Mapping[int, Mapping[str, Unit]], blocks: Sequence[Block],
                      parts: Sequence[Part], fresh: bool = False) -> None:
        bid = ledger.bid
        v = self.view(ledger)
        by_block = {b.key: b for b in blocks}
        asked = {} if fresh else sub(sub(self.stored(bid), "places"), "rows")
        need = [r for r in [*v.rows, *v.unplaced, *v.outside, *v.excluded] if r.key not in asked
                and needs_row_place(r, by_block.get(r.block))]
        if not need:
            return
        ch = crosswalk.choices(parts, [])
        excluded = places.out_of_scope([units[b.doc_no][u].text for b in blocks if b.kind == "scope" for u in b.units])
        for i in range(0, len(need), places.BATCH):
            batch = need[i:i + places.BATCH]
            raw, error = await self._ask(places.SYSTEM, places.user_message(ch, batch, excluded=excluded),
                                         f"MATRIX PLACE {i // places.BATCH + 1}")
            placed, problems = places.parse(raw, ch, batch) if not error else ({}, [])
            self._save(bid, _places_saver(placed, error=error, problems=problems))
            if error:
                return


def _add_part(parts: dict[str, Part], p: Part) -> None:
    """A part named by a later document joins the same part an earlier one named, as another name for it."""
    ident = blocks_step.part_identity(p.volume, p.label)
    same = parts.setdefault(ident, p)
    if same.key != p.key and p.key not in same.also:
        parts[ident] = replace(same, also=(*same.also, p.key))


def _step_errors(stored: Rec) -> list[str]:
    out = []
    for step, what in (("crosswalk", "where each section is answered"), ("places", "where each form row is answered")):
        error = text(sub(stored, step), "error")
        if error:
            out.append(f"The model could not be asked {what}: {error}")
    return out


def _doc_saver(no: int, got: Rec) -> Callable[[Rec], None]:
    def save(st: Rec) -> None:
        docs = st.setdefault("docs", {})
        assert isinstance(docs, dict)
        docs[str(no)] = got
    return save


def _doc_error_saver(no: int, error: str) -> Callable[[Rec], None]:
    """The document's stored answer as it is, with the error of the call that failed."""
    def save(st: Rec) -> None:
        docs = st.setdefault("docs", {})
        assert isinstance(docs, dict)
        docs[str(no)] = {**sub(docs, str(no)), "error": error}
    return save


def _places_saver(placed: Mapping[str, Place], *, error: str, problems: list[str]) -> Callable[[Rec], None]:
    def save(st: Rec) -> None:
        got = st.setdefault("places", {})
        assert isinstance(got, dict)
        rows_got = got.setdefault("rows", {})
        assert isinstance(rows_got, dict)
        asked = prompt_hash(places.SYSTEM)
        rows_got.update({k: {"targets": [*p.targets], "prompt": asked} for k, p in placed.items()})
        got |= {"at": ledger_entries.now(), "error": error or None, "problems": [*strs(got, "problems"), *problems]}
    return save


def needs_row_place(r: Row, block: Block | None) -> bool:
    """A row its block does not place: a row of the buyer's form (answered in the form and in a narrative part), a
    requirement in a background block (nothing says where)."""
    return r.origin == "form row" or (r.origin == "fact" and block is not None and block.kind == "background")


def _batches(n: int) -> int:
    return -(-n // places.BATCH)


def _block_places(blocks: Sequence[Block], proposed: Rec, team: _Team) -> dict[str, Place]:
    """Each block's place: the team's, else the crosswalk's, else none for a kind that makes no rows."""
    out: dict[str, Place] = {}
    for b in blocks:
        mine = team.block.get(b.key)
        got = sub(proposed, b.key)
        if mine is not None:
            out[b.key] = Place(tuple(strs(sub(mine, "fields"), "targets")) or (NONE,), "confirmed")
        elif got:
            out[b.key] = Place(tuple(strs(got, "targets")), text(got, "status"), text(got, "cite"))
        elif b.kind not in ROW_KINDS and b.kind != "background":
            out[b.key] = Place((NONE,), "")  # evaluation, rules, schedule: nothing to answer
    return out


@dataclass(frozen=True)
class _Placing:
    blocks: Mapping[str, Block]
    block_place: Mapping[str, Place]
    suggested: Rec  # PLACE's answers by row key
    team: _Team
    naming: Mapping[str, str]  # the unit that names a part -> the part
    unit_block: Mapping[str, str]  # a unit -> the block it is in
    known: Mapping[str, str]  # every place there is now, and each other name of a part, to the place
    volumes: Mapping[str, frozenset[str]]  # `volume:<v>` -> the parts in it

    def place_of_block(self, key: str) -> Place:
        return self.tidy(self.block_place.get(key, Place((), "")))

    def tidy(self, p: Place) -> Place:
        """A place in the outline's own names, without places that are gone, and every part of a volume as the volume
        (every volume as the whole proposal)."""
        p = _known(p, self.known)
        targets = list(p.targets)
        for volume, keys in self.volumes.items():
            if keys and keys <= set(targets) | {volume}:
                targets = [volume, *(t for t in targets if t not in keys and t != volume)]
        if len(self.volumes) > 1 and set(self.volumes) <= set(targets):
            targets = [WHOLE, *(t for t in targets if t not in self.volumes)]
        return p if tuple(targets) == p.targets else replace(p, targets=tuple(dict.fromkeys(targets)))


def _known(p: Place, known: Mapping[str, str]) -> Place:
    """A place in the outline's own names, without targets that are no longer places (a part renamed or gone)."""
    kept = tuple(dict.fromkeys(known[t] for t in p.targets if t in known))
    return p if kept == p.targets else replace(p, targets=kept)


def _union(first: Place, *more: Place) -> Place:
    targets = tuple(dict.fromkeys(t for p in (first, *more) for t in p.targets if t != NONE))
    return replace(first, targets=targets) if targets else first


def place_of(r: Row, ctx: _Placing) -> Place:
    """Where a row is answered. The first that applies wins:
    1. the team placed the row;
    2. a person placed its block: on nothing (every row of it is outside the proposal), or, for a row that is not a
       form row, where the block is;
    3. the row was read from the unit that names a part (the outline table's row for Section 2): that part, cited;
    4. a form row: the form's place, the places of the other blocks that state it (M-1 listed again in a section placed
       in the cover letter), and PLACE's suggestion;
    5. a requirement in a background block: PLACE's suggestion (`none`: outside the proposal);
    6. its block's place.
    A place that is no longer a part of the outline is dropped."""
    return ctx.tidy(_place(r, ctx))


def _place(r: Row, ctx: _Placing) -> Place:
    mine = ctx.team.row.get(r.key)
    if mine is not None:
        return Place(tuple(strs(sub(mine, "fields"), "targets")) or (NONE,), "confirmed")
    own = ctx.place_of_block(r.block)
    if own.status == "confirmed" and (own.targets == (NONE,) or r.origin != "form row"):
        return own
    if r.origin == "fact" and r.units and r.units[0] in ctx.naming:
        return Place((ctx.naming[r.units[0]],), "cited", r.units[0])
    answered = tuple(strs(sub(ctx.suggested, r.key), "targets"))
    if r.origin == "form row":
        return _form_place(r, own, answered, ctx=ctx)
    if answered and needs_row_place(r, ctx.blocks.get(r.block)):
        return Place(answered, "suggested")
    return own


def _form_place(r: Row, own: Place, answered: tuple[str, ...], *, ctx: _Placing) -> Place:
    """A form row is answered in the form's place, in the places of the other blocks that state it, and where PLACE
    suggests."""
    others = [ctx.place_of_block(ctx.unit_block[u]) for u in r.units[1:] if u in ctx.unit_block]
    got = _union(own, *others, Place(answered, "suggested"))
    return replace(got, status="suggested") if (answered or others) and got.targets else got


def _sorted(found: Iterable[Row], ctx: _Placing) -> tuple[list[Row], ...]:
    """Each row placed and answered, then sorted: in the matrix, outside the proposal, with no place, not a
    requirement."""
    out: tuple[list[Row], ...] = ([], [], [], [])
    for r in found:
        answer = sub(ctx.team.answer.get(r.key, {}), "fields")
        r = replace(r, place=place_of(r, ctx), answer=text(answer, "answer"), comment=text(answer, "comment"))
        if r.key in ctx.team.excluded:
            out[3].append(r)
        else:
            out[2 if not r.place.targets else 1 if r.place.targets == (NONE,) else 0].append(r)
    return out


def target_label(target: str, parts: Sequence[Part]) -> str:
    """A place in words."""
    return next((words for _, t, words in place_list(parts) if t == target), target)
