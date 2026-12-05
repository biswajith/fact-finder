"""The compliance matrix in the chat: read the rows and where each is answered, and the team's decisions about them (place,
answer, not a requirement). Each decision goes through `matrix.decide`, as the page's do, and is one change on the
Changes page. Drafting is not here: it asks the model and runs from the page's button."""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec
from ..domain.types import Json
from ..matrix import MatrixService, Row, View
from ..matrix.decide import all_rows, decide
from ..matrix.model import place_list
from ..text import stems
from .args import LISTS, AnswerMatrixRowsArgs, ExcludeMatrixRowsArgs, GetMatrixArgs, PlaceMatrixRowsArgs
from .ctx import Ctx
from .errors import ToolError

ROWS_SHOWN = 40
MAX_ROWS_SHOWN = 100
NOT_DRAFTED = ("The compliance matrix has not been drafted for this bid. Tell the customer it is drafted on the Compliance "
               "matrix page, with its button (it asks the model, which costs tokens).")
DECIDED_NOTE = "Each row is one change on the Changes page, where the customer can undo it."


def _service(ctx: Ctx) -> MatrixService:
    return MatrixService(ctx.summaries.model)


def _codes(v: View) -> dict[str, str]:
    """Each place's target to the code the tools name it by (P1, W1, ALL, NONE)."""
    return {target: code for code, target, _ in place_list(v.parts)}


def _brief(r: Row, codes: dict[str, str], blocks: dict[str, str]) -> Rec:
    where = ", ".join(x for x in (blocks.get(r.block, ""), f"p. {r.page}" if r.page else "") if x)
    out: Rec = {"id": r.key, "ref": r.ref, "text": r.text[:400], "from": where,
                "places": [codes.get(t, t) for t in r.place.targets], "status": r.place.status,
                "answer": r.answer, "comment": r.comment, "priority": r.priority}
    return {k: val for k, val in out.items() if val not in ("", [])}


def _listed(v: View, show: str) -> list[Row]:
    if show == "unchecked":
        return [r for r in v.rows if r.place.targets and r.place.status != "confirmed"]
    lists = {"matrix": v.rows, "outside": v.outside, "unplaced": v.unplaced, "excluded": v.excluded}
    return lists[show]


def _found(rows: Sequence[Row], query: str, target: str) -> list[Row]:
    """The rows placed at `target` (any place when "") that the query names: by the buyer's IDs when it holds any (several
    in one query: M-1 M-2 M-3), else by its words, every one of which the row must hold in some form (track, tracking)."""
    words = [w.strip(",;") for w in query.lower().split()]
    ids = set(words) & {r.ref.lower() for r in rows}
    want = stems(query)
    return [r for r in rows if (not target or target in r.place.targets)
            and (r.ref.lower() in ids if ids else want <= stems(f"{r.ref} {r.text} {r.source}"))]


async def get_matrix_tool(ctx: Ctx, a: GetMatrixArgs) -> Rec:
    if a.show is not None and a.show not in LISTS:
        raise ToolError(f"show {a.show} is not one of: {', '.join(LISTS)}")
    v = _service(ctx).view(ctx.ledger)
    if not v.blocks:
        return {"drafted": False, "note": NOT_DRAFTED}
    codes = _codes(v)
    by_code = {c: t for t, c in codes.items()}
    if a.place and a.place.upper() not in by_code:
        raise ToolError(f"no place {a.place}; places: {', '.join(by_code)}")
    rows = _found(_listed(v, a.show or "matrix"), a.query or "", by_code.get((a.place or "").upper(), ""))
    limit = min(a.limit or ROWS_SHOWN, MAX_ROWS_SHOWN)
    blocks = {b.block.key: b.block.label for b in v.blocks}
    unchecked = len(_listed(v, "unchecked"))
    out: Rec = {
        "places": [f"{code} = {words}" for code, _, words in place_list(v.parts)],
        "counts": {"matrix": len(v.rows), "unchecked": unchecked, "answered": sum(1 for r in v.rows if r.answer),
                   "outside": len(v.outside), "unplaced": len(v.unplaced), "excluded": len(v.excluded)},
        "rows": [_brief(r, codes, blocks) for r in rows[:limit]],
    }
    if len(rows) > limit:
        out["more"] = len(rows) - limit
    return out


def rows_of(ctx: Ctx) -> dict[str, str]:
    """Every row ID of the bid's matrix and the buyer's ID for it (M-1), for a plan that lists matrix rows."""
    return {r.key: r.ref for r in all_rows(_service(ctx).view(ctx.ledger))}


def _rows(v: View, ids: Sequence[str]) -> list[Row]:
    """The rows the IDs name, in the order given; every ID must be one get_matrix gave."""
    if not ids:
        raise ToolError("give row_ids: the IDs get_matrix gives")
    by_key = {r.key: r for r in all_rows(v)}
    unknown = [i for i in ids if i not in by_key]
    if unknown:
        raise ToolError(f"no row {', '.join(unknown[:5])}; use the row IDs get_matrix gives")
    return [by_key[i] for i in dict.fromkeys(ids)]


def _targets(v: View, places: Sequence[str]) -> list[str]:
    by_code = {c: t for t, c in _codes(v).items()}
    unknown = [p for p in places if p.upper() not in by_code]
    if not places or unknown:
        raise ToolError(f"no place {', '.join(unknown) or '(none given)'}; places: {', '.join(by_code)}")
    return [by_code[p.upper()] for p in dict.fromkeys(places)]


def _decide(ctx: Ctx, decisions: list[dict[str, Json]], reason: str) -> Rec:
    decide(_service(ctx), ctx.ledger, decisions, source="chat", reason=reason)
    return {"ok": True, "changed": len(decisions), "note": DECIDED_NOTE}


async def place_matrix_rows_tool(ctx: Ctx, a: PlaceMatrixRowsArgs) -> Rec:
    v = _service(ctx).view(ctx.ledger)
    targets: list[Json] = [*_targets(v, a.places)]
    return _decide(ctx, [{"what": "row", "key": r.key, "targets": targets} for r in _rows(v, a.row_ids)], a.reason)


async def answer_matrix_rows_tool(ctx: Ctx, a: AnswerMatrixRowsArgs) -> Rec:
    v = _service(ctx).view(ctx.ledger)
    rows = _rows(v, a.row_ids)
    return _decide(ctx, [{"what": "answer", "key": r.key, "answer": a.answer,
                          "comment": r.comment if a.comment is None else a.comment} for r in rows], "")


async def exclude_matrix_rows_tool(ctx: Ctx, a: ExcludeMatrixRowsArgs) -> Rec:
    v = _service(ctx).view(ctx.ledger)
    what = "include" if a.include else "exclude"
    return _decide(ctx, [{"what": what, "key": r.key} for r in _rows(v, a.row_ids)], a.reason)
