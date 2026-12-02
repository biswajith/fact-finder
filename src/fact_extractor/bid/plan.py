"""What processing a bid would do before it does it: for each document that is ready to be read, the calls it makes, the
tokens they would use and a rough price. Reads the documents; calls no model.

The price is an estimate (`llm.cost`): a call sends the whole tagged document, the first call of a document pays for it
and the others hit the cache; the output is guessed from the number of units each call answers for.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import playbooks
from ..domain.records import Rec, as_list
from ..domain.types import Json, UnitId
from ..domain.units import Tagged
from ..extract import VERSION as EXTRACT_VERSION  # the plan prices the default (joined) mode
from ..extract import Config, chunks
from ..llm.cost import CHAT, estimate
from ..read import read_bytes, tag
from ..store import ResultKey, ResultStore, version_of
from . import intake, relate
from .manifest import Bid, BidDocument
from .order import issue_order
from .process import needs_relate

CHARS_PER_TOKEN = 4
PROMPT_TOKENS = 3000  # the playbook and the task text of a call
OUTPUT_PER_UNIT = {"LABEL": 8, "STATE": 40, "RELATE": 14}  # output tokens a call writes for each unit it answers for
OUTPUT_WHOLE = 1500  # CHECK and XREF


@dataclass(frozen=True)
class Tokens:
    """Tokens and dollars of some calls. Each call is priced on its own (the long-context rate is for one request)."""

    input: int = 0
    cached: int = 0
    output: int = 0
    dollars: float = field(default=0.0, compare=False)
    priced: bool = field(default=True, compare=False)  # False when the model has no known price

    def plus(self, other: Tokens) -> Tokens:
        return Tokens(self.input + other.input, self.cached + other.cached, self.output + other.output,
                      self.dollars + other.dollars, self.priced and other.priced)

    def json(self, model: str) -> Rec:
        return {"model": model, "input_tokens": self.input, "cached_tokens": self.cached, "output_tokens": self.output,
                "dollars": round(self.dollars, 2) if self.priced else None}


def call_tokens(model: str, input_tokens: int, cached: int, *, output: int) -> Tokens:
    dollars = estimate(CHAT, model, input_tokens, cached_tokens=cached, output_tokens=output)
    return Tokens(input_tokens, cached, output, dollars or 0.0, dollars is not None)


def plan_rows(doc: Tagged, votes: int | None = 3, playbook: playbooks.Playbook | None = None, *, relates: bool = True) -> list[Rec]:
    """The calls of the first round of one extraction: every unit labelled `votes` times and stated once, one contradiction
    check and one cross-reference call. With a `playbook` only its calls are listed (and `votes` None means the playbook's
    own), and RELATE adds one call per batch of units when a document comes before this one (`relates`). The group and summary calls that follow depend on the facts found and
    are not listed."""
    cfg = Config()
    calls = playbook.calls if playbook is not None else ("LABEL", "STATE", "CHECK", "XREF")
    votes = votes or (playbook.votes if playbook is not None else 3)

    def pages(ids: list[str]) -> str:
        return f"{doc.anchors[UnitId(ids[0])].page}-{doc.anchors[UnitId(ids[-1])].page}"

    def rows(kind: str, size: int, times: int) -> list[Rec]:
        return [{"call": f"{kind}{k}", "times": times, "units": len(ids), "pages": pages(ids)}
                for k, ids in enumerate(chunks(doc, size), start=1)]

    out = rows("LABEL", cfg.units_per_label_call, votes)
    if "STATE" in calls:
        out += rows("STATE", cfg.units_per_state_call, 1)
    whole: Rec = {"times": 1, "units": len(doc.anchors), "pages": f"1-{doc.pages}"}
    out += [{"call": c, **whole} for c in ("CHECK", "XREF") if c in calls]
    if "RELATE" in calls and relates:
        out += rows("RELATE", relate.BATCH, 1)
    return out


def tokens_of(rows: list[Rec], document_tokens: int, model: str = "") -> Tokens:
    """The tokens of one document's calls: the document goes with every call, and all but the first are cached."""
    total = Tokens()
    first = True
    for r in rows:
        times = int(r["times"]) if isinstance(r["times"], int) else 1
        units = int(r["units"]) if isinstance(r["units"], int) else 0
        kind = str(r["call"]).rstrip("0123456789")
        out = units * OUTPUT_PER_UNIT[kind] if kind in OUTPUT_PER_UNIT else OUTPUT_WHOLE
        each = document_tokens + PROMPT_TOKENS
        for _ in range(times):
            total = total.plus(call_tokens(model, each, 0 if first else each, output=out))
            first = False
    return total


def _stored(store: ResultStore, d: BidDocument, pb: playbooks.Playbook) -> Rec | None:
    found = store.find(ResultKey(d.doc_id, d.sha256, version_of(EXTRACT_VERSION, pb.key)))
    if found is None:
        return None
    return {"run": found.result_id, "facts": store.meta(found).get("facts"), "created": found.created}


def _row(bid: Bid, store: ResultStore, d: BidDocument, *, votes: int | None, model: str, relates: bool) -> tuple[Rec, Tokens]:
    pb = playbooks.load(d.playbook)
    row: Rec = {"no": d.no, "doc_id": d.doc_id, "file_name": d.file_name, "playbook": d.playbook,
                "missing": as_list(intake.ready(d)), "units": 0, "calls": [], "total_calls": 0, "stored": None, "error": ""}
    try:
        tagged = tag(read_bytes(bid.data(d), d.file_name, d.doc_id))
        rows = plan_rows(tagged, votes, pb, relates=relates)
        row.update(units=len(tagged.anchors), calls=as_list(rows), total_calls=sum(int(str(r["times"])) for r in rows),
                   stored=_stored(store, d, pb))
        return row, tokens_of(rows, len(tagged.text) // CHARS_PER_TOKEN, model)
    except Exception as e:  # a document that cannot be read is shown with its reason, the others are still planned
        row["error"] = f"could not read this document: {e}"
        return row, Tokens()


def plan(bid: Bid, store: ResultStore, votes: int | None, *, model: str) -> Rec:
    """The documents that would be read, the calls and the estimated cost. A stored result for a document is shown, and
    that document is not charged for."""
    m = bid.manifest()
    planned: list[Json] = []
    skipped: list[Json] = []
    total = Tokens()
    before: set[str] = set()  # documents that will be read before this one (RELATE compares with them)
    for d in issue_order(m):
        if d.result:
            before.add(d.doc_id)
            continue
        if not d.confirmed:
            skipped.append({"no": d.no, "doc_id": d.doc_id, "why": "type not confirmed"})
            continue
        row, tokens = _row(bid, store, d, votes=votes, model=model, relates=bool(before - {d.previous or ""}))
        before.add(d.doc_id)
        planned.append(row)
        total = total if row["stored"] else total.plus(tokens)
    return {"documents": planned, "skipped": skipped, "relate_again": as_list(needs_relate(bid, m)),
            "total_calls": sum(int(str(r["total_calls"])) for r in planned if isinstance(r, dict)),
            "estimate": total.json(model)}


__all__ = ["plan", "plan_rows", "tokens_of"]
