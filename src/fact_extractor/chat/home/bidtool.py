"""`list_bids`, the one tool of the Bids page's chat with no bid in context: what is known of each bid without reading its
documents. It only reads. It is not in the bid chat's tool list (`tools.TOOLS`) and never will be: that list is cached and
offers tools that change things."""

from __future__ import annotations

from datetime import date
from pydantic import ValidationError

from ...domain.records import Rec, strs
from ..bidrecord import Due, bid_due, counts
from ...domain.types import Json
from ...extract.label import STANDARD_KEYS
from ...llm import ToolSpec
from ...text.templates import fill, load_sections
from .args import ListBidsArgs
from ..badargs import bad_arguments
from ..schema import schema_of
from .agent import HomeAgent, HomeBid

TEXT = load_sections("fact_extractor.chat", "prompts/home-tools.md", names=("LIST_BIDS",), slots={"LIST_BIDS": ("keys",)})["LIST_BIDS"]

LIST_BIDS_SPEC: ToolSpec = {"type": "function", "function": {
    "name": "list_bids", "description": fill(TEXT, keys=", ".join(STANDARD_KEYS)),
    "parameters": {**schema_of(ListBidsArgs)}}}
HOME_TOOL_SPECS: list[ToolSpec] = [LIST_BIDS_SPEC]


def _day(raw: str | None) -> date | None:
    try:
        return date.fromisoformat((raw or "")[:10])
    except ValueError:
        return None


def _status(agent: HomeAgent, b: HomeBid) -> str:
    if agent.reading(b.bid_id):
        return "reading"
    return "ready" if b.facts else "documents"


def _values(agent: HomeAgent, bid_id: str, keys: list[str]) -> list[Json]:
    state = agent.ledger_of(bid_id).state()
    rows: list[Json] = []
    for key in keys:
        v = state.value(key)
        if v is not None:
            rows.append({"key": key, "value": v["value"], "status": v["status"], "fact_ids": [*strs(v, "fact_ids")]})
    return rows


def _row(agent: HomeAgent, b: HomeBid, status: str, *, due: Due | None, keys: list[str]) -> Rec:
    row: Rec = {"id": b.bid_id, "name": b.name, "customer": b.customer, "due": due["value"] if due else None,
                "due_source": due["source"] if due else None, "due_fact_ids": [*due["fact_ids"]] if due else [],
                "status": status, "documents": b.documents, "facts": b.facts}
    if status == "ready":
        n = counts(agent.ledger_of(b.bid_id).state())
        row["open_conflicts"], row["values_to_review"] = n["open_conflicts"], n["values_to_review"]
        if keys:
            row["values"] = _values(agent, b.bid_id, keys)
    return row


def _named(b: HomeBid, words: list[str]) -> bool:
    return any(w in b.name.lower() or w in b.bid_id.lower() for w in words)


def _before(due: Due | None, limit: date | None) -> bool:
    """Whether the bid is due before `limit` (always, with no limit); a bid with no due date, or one not written as a date, is not."""
    day = _day(due["value"] if due else None)
    return limit is None or (day is not None and day < limit)


def _wanted(agent: HomeAgent, a: ListBidsArgs) -> tuple[list[tuple[HomeBid, str, Due | None]], list[str]]:
    """The bids the arguments ask for, each with its status and due date, and the names that matched no bid."""
    words = [w.lower() for w in a.names or []]
    limit = date.fromisoformat(a.due_before) if a.due_before else None
    every = agent.all_bids()
    dues = {b.bid_id: bid_due(agent.ledger_of(b.bid_id)) for b in every if not words or _named(b, words)}
    chosen = [b for b in every if b.bid_id in dues and _before(dues[b.bid_id], limit)]
    rows = [(b, _status(agent, b), dues[b.bid_id]) for b in chosen]
    found = [(b, status, due) for b, status, due in rows if a.status is None or a.status == status]
    return found, [w for w in words if not any(_named(b, [w]) for b in every)]


def list_bids(agent: HomeAgent, args: Rec, today: date | None = None) -> Rec:
    """The result of one `list_bids` call, or `{"error": ...}` saying which argument is wrong and what to send. Never raises for
    bad arguments."""
    try:
        a = ListBidsArgs.model_validate(args)
        if a.due_before is not None:
            date.fromisoformat(a.due_before)  # the pattern holds, the calendar may not (2027-02-30)
    except ValidationError as e:
        return {"error": bad_arguments(ListBidsArgs, e)}
    except ValueError:
        return {"error": f"bad arguments: due_before: {args.get('due_before')!r} is not a date; a date written YYYY-MM-DD"}
    found, unmatched = _wanted(agent, a)
    out: Rec = {"today": (today or date.today()).isoformat(),
                "bids": [_row(agent, b, status, due=due, keys=a.keys or []) for b, status, due in found]}
    if unmatched:
        out["no_match"] = [*unmatched]
    return out
