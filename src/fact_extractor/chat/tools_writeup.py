"""The chat's summarise tool: a write-up of the bid's facts, checked and stored (summaries/writeup.py, DECISIONS 1.18)."""

from __future__ import annotations

import time

from ..bid.stored import units_by_no
from ..domain.records import Rec, recs, text
from ..domain.types import Json
from ..llm import CallLog, ChatUsage, CompletionClient
from ..summaries.writeup import Ask, select, write_up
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


async def summarise_tool(ctx: Ctx, a: SummariseArgs) -> Rec:
    """Write, check and store a summary; tell the model its ID and its sections, and the marker that shows it."""
    facts = select(ctx.ledger.state().visible(), doc_no=a.doc_no, fact_ids=a.fact_ids or ())
    if not facts:
        raise ToolError("no facts to summarise: check doc_no, or find the facts first with search")
    bid = ctx.ledger.bid
    model = _InTurnLog(ctx.summaries.model, ctx.tlog) if ctx.tlog else ctx.summaries.model
    try:
        out = await write_up(model, bid.paths, Ask(a.about, facts, units_by_no(bid)))
    except ValueError as e:
        raise ToolError(f"the summary could not be written: {e}") from e
    sections: list[Json] = [{"heading": text(s, "heading"), "text": text(s, "text"), "checked": bool(s.get("checked"))}
                            for s in recs(out, "sections")]
    return {"summary_id": text(out, "id"), "title": text(out, "title"), "sections": sections, "checks": out["checks"],
            "marker": f"[[summary:{text(out, 'id')}]]"}
