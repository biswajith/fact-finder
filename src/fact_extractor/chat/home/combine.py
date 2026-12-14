"""The answer over several bids: one streamed call that holds each bid's lookups in a block of its own, and nothing else of the
bids. The call has no tools: what it was shown is all it may use."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from ...domain.records import Rec
from ...text.templates import load
from ..actingas import acting_as_note
from ..calls import CallPlan, stream_logged, system_msg, user_msg
from ..turn import as_messages
from .lookups import Found, render
from .state import HomeTurn

HOME_SYSTEM = load("fact_extractor.chat", "prompts/home-system.md")
COMBINE = load("fact_extractor.chat", "prompts/home-combine.md")
TOTAL_CHARS = 100_000  # what the blocks of all the bids may hold together; each bid gets its equal share (about 25k tokens in all)


def blocks_text(found: Sequence[Found]) -> str:
    """One labelled block for each bid, the bids' lookups clipped so that all of them fit `TOTAL_CHARS`."""
    share = TOTAL_CHARS // max(1, len(found))
    return "\n\n".join(f"=== NARRATIVE PROPOSAL {f.bid_id}: {f.name} ===\n{render(f, share)}" for f in found)


async def combine(t: HomeTurn, found: Sequence[Found]) -> AsyncIterator[Rec]:
    """Write the answer from the blocks; yields `text` events."""
    ask = [system_msg(HOME_SYSTEM), system_msg(COMBINE), *as_messages(t.history),
           system_msg(blocks_text(found)), system_msg(acting_as_note(t.acting_as)), user_msg(t.text)]
    effort = t.effort
    plan = CallPlan("home_compose", None, t.key, effort=effort, extra={"compose": True, "effort": effort} if effort else {})
    async for item in stream_logged(t.agent.model, ask, [], tlog=t.tlog, plan=plan):
        if isinstance(item, str):
            yield {"type": "text", "delta": item}
