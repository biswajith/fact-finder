"""The chat's calendar tool: the dated facts as events of an .ics calendar, checked and stored (calendars.py, DECISIONS 9.45)."""

from __future__ import annotations

from ..domain.records import Rec, recs, text
from .args import CalendarArgs
from .calendars import check_calendar, store_calendar
from .ctx import Ctx


async def calendar_tool(ctx: Ctx, a: CalendarArgs) -> Rec:
    """Check and store a calendar; tell the model its ID, how many events it has (and how many of them are estimated), those
    dropped and why, and the marker."""
    calendar = store_calendar(ctx.ledger.bid.paths, check_calendar(a, ctx.ledger.state().visible()))
    events = recs(calendar, "events")
    return {"calendar_id": text(calendar, "id"), "events": len(events), "estimated": sum(1 for e in events if e.get("estimated")),
            "dropped": calendar["dropped"], "marker": f"[[calendar:{text(calendar, 'id')}]]"}
