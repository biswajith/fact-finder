"""The chat's summarise tool: a write-up of the bid's facts, checked and stored (summaries/writeup.py, DECISIONS 1.18)."""

from __future__ import annotations

import time
from collections.abc import Sequence

from ..bid.stored import units_by_no
from ..domain.records import Rec, recs, text
from ..domain.types import Json
from ..llm import CallLog, ChatUsage, CompletionClient
from ..summaries.writeup import MAX_FACTS, Ask, select, write_up
from .args import SummariseArgs
from .ctx import Ctx
from .errors import ToolError
from .log import LlmCall, TurnLog


class _InTurnLog:
    """The write-up's completion client, with each of its calls also written to the turn's log (purposes `writeup_plan` and
    `writeup_write`), so the turn's calls, seconds and dollars include them. The tokens come from the client's own call log
    when it keeps one (the real one does); without one the call is logged with its seconds only."""

    def __init__(self, inner: CompletionClient, tlog: TurnLog) -> None:
        self.inner, self.tlog = inner, tlog

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None) -> str:
        log = getattr(self.inner, "log", None)
        before = len(log.entries) if isinstance(log, CallLog) else 0
        started, answer, error = time.monotonic(), "", None
        try:
            answer = await self.inner.ask(system, user, purpose, effort=effort)
            return answer
        except Exception as e:
            error = f"{type(e).__name__}: {e}"[:300]
            raise
        finally:
            usage = _usage_of(log, before, purpose)
            self.tlog.llm_call(LlmCall(purpose.lower() or "writeup", None, 2, 0, False, [], len(answer), time.monotonic() - started,
                                       usage, error))


def _usage_of(log: object, before: int, purpose: str) -> ChatUsage | None:
    """The tokens of the call just made: the last entry of its purpose that the client's log gained since `before`."""
    if not isinstance(log, CallLog):
        return None
    mine = [e for e in log.entries[before:] if e.purpose == purpose]
    if not mine:
        return None
    u = mine[-1].usage
    return ChatUsage(u.input_tokens, u.cached_tokens, u.output_tokens, mine[-1].model)


def _checked_asking(visible: Sequence[Rec], a: SummariseArgs) -> None:
    """One way of choosing the facts, and only facts and documents the bid has."""
    if a.doc_no is not None and a.fact_ids:
        raise ToolError("give doc_no or fact_ids, not both")
    known = {text(f, "fact_id") for f in visible}
    unknown = [i for i in dict.fromkeys(a.fact_ids or ()) if i not in known]
    if unknown:
        raise ToolError(f"no fact {', '.join(unknown[:10])}; give IDs from search or about")
    nos = sorted({n for f in visible if isinstance(n := f.get("doc_no"), int)})
    if a.doc_no is not None and a.doc_no not in nos:
        raise ToolError(f"no document {a.doc_no} has facts; the document numbers are: {', '.join(map(str, nos))}" if nos else
                        "the facts have no document numbers; leave doc_no out")


async def summarise_tool(ctx: Ctx, a: SummariseArgs) -> Rec:
    """Write, check and store a summary; tell the model its ID and its sections, and the marker that shows it."""
    visible = ctx.ledger.state().visible()
    _checked_asking(visible, a)
    facts = select(visible, doc_no=a.doc_no, fact_ids=a.fact_ids or ())
    if not facts:
        raise ToolError("no facts to summarise: find the facts first with search")
    bid = ctx.ledger.bid
    model = _InTurnLog(ctx.summaries.model, ctx.tlog) if ctx.tlog else ctx.summaries.model
    try:
        out = await write_up(model, bid.paths, Ask(a.about, facts, units_by_no(bid)))
    except ValueError as e:
        raise ToolError(f"the summary could not be written: {e}") from e
    sections: list[Json] = [{"heading": text(s, "heading"), "text": text(s, "text"), "checked": bool(s.get("checked"))}
                            for s in recs(out, "sections")]
    result: Rec = {"summary_id": text(out, "id"), "title": text(out, "title"), "sections": sections, "checks": out["checks"],
                   "marker": f"[[summary:{text(out, 'id')}]]"}
    if len(_pool(visible, a)) > MAX_FACTS:
        result["note"] = (f"Only the first {MAX_FACTS} facts were summarised. To cover the rest, call summarise again with "
                          "fact_ids (found with search or about) or doc_no.")
    return result


def _pool(visible: Sequence[Rec], a: SummariseArgs) -> list[Rec]:
    """How many facts the call asked for, before the cut."""
    if a.fact_ids:
        wanted = set(a.fact_ids)
        return [f for f in visible if text(f, "fact_id") in wanted]
    if a.doc_no is not None:
        return [f for f in visible if f.get("doc_no") == a.doc_no]
    return list(visible)
