"""The tool table: each tool's name, description, argument model (its JSON schema is generated from it), handler, what the
interface must reload after it, and the label the stream shows. `run_tool` runs one call the model made.

A failure is never raised: it is an `{"error": ...}` result the model reads, and an event with `ok` false.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..domain.records import Rec, items, text
from ..domain.types import Json
from ..llm import ToolCall, ToolSpec
from . import args as A
from . import tooltext as T
from .badargs import bad_arguments
from .ctx import Ctx
from .errors import ToolError
from .guards import check_listed, check_offered, check_phase
from .schema import schema_of
from .tools_ask import ASK_CUSTOMER, ask_customer_tool
from .tools_matrix import answer_matrix_rows_tool, exclude_matrix_rows_tool, get_matrix_tool, place_matrix_rows_tool
from .tools_rules import check_company_rules_tool, get_company_rules_tool
from .tools_skill import use_skill_tool
from .tools_plan import propose_plan_tool, update_plan_tool
from .tools_read import (
    about_tool, get_bid_tool, get_fact_tool, get_values_tool, list_conflicts_tool, search_tool,
)
from .tools_calendar import calendar_tool
from .tools_chart import chart_tool
from .tools_overview import change_overview_tool, get_overview_tool
from .tools_outline import answer_outline_tool, edit_outline_tool, get_outline_tool, outline_tool, plan_outline_tool
from .tools_table import table_tool
from .tools_writeup import summarise_tool
from .tools_write import (
    add_fact_tool, delete_fact_tool, edit_fact_tool, raise_conflict_tool, resolve_conflict_tool,
    restore_fact_tool, set_value_tool,
)

Model = TypeVar("Model", bound=BaseModel)
Label = str | Callable[[Rec], str]  # "{fact_id}" and "{conflict_id}" are filled from the arguments or the result


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: Rec  # the JSON schema of the arguments, generated from their model
    run: Callable[[Ctx, Rec], Awaitable[Rec]]  # takes the arguments as the model wrote them, checks them against the model
    changes: tuple[str, ...] = ()  # what the interface must reload after a successful call
    label: Label = ""


def parse(model: type[Model], arguments: Rec) -> Model:
    """The arguments as their model, or a ToolError that says which argument is wrong and what to send."""
    try:
        return model.model_validate(arguments)
    except ValidationError as e:
        raise ToolError(bad_arguments(model, e)) from e


def tool(name: str, model: type[Model], handler: Callable[[Ctx, Model], Awaitable[Rec]], *, description: str,
         changes: tuple[str, ...] = (), label: Label = "") -> Tool:
    async def run(ctx: Ctx, arguments: Rec) -> Rec:
        return await handler(ctx, parse(model, arguments))

    return Tool(name, description, schema_of(model), run, changes, label)


_FACTS = ("facts", "conflicts", "summaries")
_OUTLINES = ("outlines",)
_MATRIX = ("matrix",)
_OVERVIEW = ("overview", "widgets", "changes")


def _get_fact_label(a: Rec) -> str:
    return f"Read {len(items(a, 'fact_ids'))} facts" if isinstance(a.get("fact_ids"), list) else "Read fact {fact_id}"


TOOLS: tuple[Tool, ...] = (
    tool("search", A.SearchArgs, search_tool, description=T.SEARCH, label="Searched the document"),
    tool("get_fact", A.GetFactArgs, get_fact_tool, description=T.GET_FACT, label=_get_fact_label),
    tool("edit_fact", A.EditFactArgs, edit_fact_tool, description=T.EDIT_FACT, changes=_FACTS, label="Changed fact {fact_id}"),
    tool("get_values", A.GetValuesArgs, get_values_tool, description=T.GET_VALUES, label="Read current values"),
    tool("about", A.AboutArgs, about_tool, description=T.ABOUT,
         label=lambda a: f"Looked up {text(a, 'name')}" if text(a, "name") else "Listed the names"),
    tool("set_value", A.SetValueArgs, set_value_tool, description=T.SET_VALUE, changes=_FACTS,
         label=lambda a: f"Set {text(a, 'key', 'a value')}"),
    tool("delete_fact", A.DeleteFactArgs, delete_fact_tool, description=T.DELETE_FACT, changes=_FACTS, label="Deleted fact {fact_id}"),
    tool("add_fact", A.AddFactArgs, add_fact_tool, description=T.ADD_FACT, changes=_FACTS, label="Added a fact"),
    tool("restore_fact", A.RestoreFactArgs, restore_fact_tool, description=T.RESTORE_FACT, changes=_FACTS, label="Restored fact {fact_id}"),
    tool("list_conflicts", A.ListConflictsArgs, list_conflicts_tool, description=T.LIST_CONFLICTS, label="Listed conflicts"),
    tool("raise_conflict", A.RaiseConflictArgs, raise_conflict_tool, description=T.RAISE_CONFLICT, changes=("conflicts",),
         label="Raised a conflict for you to choose"),
    tool("resolve_conflict", A.ResolveConflictArgs, resolve_conflict_tool, description=T.RESOLVE_CONFLICT, changes=_FACTS,
         label="Resolved conflict {conflict_id}"),
    tool("summarise", A.SummariseArgs, summarise_tool, description=T.SUMMARISE, label="Wrote a summary"),
    tool("get_matrix", A.GetMatrixArgs, get_matrix_tool, description=T.GET_MATRIX, label="Read the compliance matrix"),
    tool("place_matrix_rows", A.PlaceMatrixRowsArgs, place_matrix_rows_tool, description=T.PLACE_MATRIX_ROWS, changes=_MATRIX,
         label=lambda a: f"Placed {len(items(a, 'row_ids'))} matrix rows"),
    tool("answer_matrix_rows", A.AnswerMatrixRowsArgs, answer_matrix_rows_tool, description=T.ANSWER_MATRIX_ROWS,
         changes=_MATRIX, label=lambda a: f"Answered {len(items(a, 'row_ids'))} matrix rows"),
    tool("exclude_matrix_rows", A.ExcludeMatrixRowsArgs, exclude_matrix_rows_tool, description=T.EXCLUDE_MATRIX_ROWS,
         changes=_MATRIX, label=lambda a: f"Marked {len(items(a, 'row_ids'))} matrix rows"
         + (" requirements again" if a.get("include") else " not requirements")),
    tool("chart", A.ChartArgs, chart_tool, description=T.CHART, label=lambda a: f"Drew a {text(a, 'kind').replace('gantt', 'Gantt')} chart"),
    tool("calendar", A.CalendarArgs, calendar_tool, description=T.CALENDAR, label="Made a calendar"),
    # Those that store an outline cost several minutes of model calls: a step of the plan, never a lookup made while planning.
    tool("outline", A.OutlineArgs, outline_tool, description=T.OUTLINE, changes=_OUTLINES, label="Made the outline"),
    tool("get_outline", A.GetOutlineArgs, get_outline_tool, description=T.GET_OUTLINE, label="Read the outline"),
    tool("answer_outline", A.AnswerOutlineArgs, answer_outline_tool, description=T.ANSWER_OUTLINE, changes=_OUTLINES,
         label="Answered the outline's question"),
    tool("edit_outline", A.EditOutlineArgs, edit_outline_tool, description=T.EDIT_OUTLINE, changes=_OUTLINES,
         label=lambda a: f"Withdrew instruction {text(a, 'withdraw')}" if a.get("withdraw") else "Changed the outline"),
    tool("table", A.TableArgs, table_tool, description=T.TABLE, label="Made a table"),
    tool(ASK_CUSTOMER, A.AskCustomerArgs, ask_customer_tool, description=T.ASK_CUSTOMER, label="Asked you to choose"),
    # The tools after ask_customer are appended, so the cached prefix of the tool list only grows at its end.
    tool("get_overview", A.GetOverviewArgs, get_overview_tool, description=T.GET_OVERVIEW, label="Read the Overview"),
    tool("change_overview", A.ChangeOverviewArgs, change_overview_tool, description=T.CHANGE_OVERVIEW, changes=_OVERVIEW,
         label="Changed the Overview"),
    tool("get_bid", A.GetBidArgs, get_bid_tool, description=T.GET_BID, label="Read the bid's record"),
    tool("plan_outline", A.PlanOutlineArgs, plan_outline_tool, description=T.PLAN_OUTLINE, changes=_OUTLINES,
         label="Set the outline's owners, reviewers, pages, dates or status"),
    # Read only: it shows the company's rules, and cards of this bid's conflicts about them; the rules are written on the Company rules page.
    tool("get_company_rules", A.GetCompanyRulesArgs, get_company_rules_tool, description=T.GET_COMPANY_RULES, label="Read the company rules"),
    # Read only: the how-to of an area, kept out of the system prompt (`skills.py`).
    tool("use_skill", A.UseSkillArgs, use_skill_tool, description=T.USE_SKILL, label="Read the {name} skill"),
    # It makes model calls and adds conflicts: a step of a plan, never a lookup made while exploring (`check_phase`); no change to list
    # in the plan, as a conflict it adds is not one of `plan.CHANGE_OPS`.
    tool("check_company_rules", A.CheckCompanyRulesArgs, check_company_rules_tool, description=T.CHECK_COMPANY_RULES, changes=_FACTS,
         label="Checked the bid against the company rules"),
)

# Offered with the plan only, so they are not in TOOLS (the tool list every turn without a plan sends, and caches): propose_plan is
# called once the lookups the plan depends on are done; update_plan carries it out.
UPDATE_PLAN_TOOL = tool("update_plan", A.UpdatePlanArgs, update_plan_tool, description=T.UPDATE_PLAN, label="Updated the plan")
PROPOSE_TOOL = tool("propose_plan", A.ProposePlanArgs, propose_plan_tool, description=T.PROPOSE_PLAN, label="Wrote a plan")

BY_NAME = {t.name: t for t in (*TOOLS, UPDATE_PLAN_TOOL, PROPOSE_TOOL)}
PLANNING_TOOLS = (UPDATE_PLAN_TOOL.name, PROPOSE_TOOL.name)
READ_TOOLS = [t.name for t in TOOLS if not t.changes and t.name != ASK_CUSTOMER]  # ask_customer ends the turn: not while planning


def spec_of(t: Tool) -> ToolSpec:
    parameters: dict[str, object] = {**t.parameters}
    return {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": parameters}}


TOOL_SPECS: list[ToolSpec] = [spec_of(t) for t in TOOLS]
# Exploring and carrying the plan out send the same list (one cached prefix); code decides what may run.
PLAN_TOOL_SPECS: list[ToolSpec] = [*TOOL_SPECS, spec_of(UPDATE_PLAN_TOOL), spec_of(PROPOSE_TOOL)]


def checked_offer(offered: Collection[str]) -> frozenset[str]:
    """The tool names a headless turn offers, or a ValueError naming the ones that are not tools it can offer. The plan's own two
    (propose_plan, update_plan) come with the plan and are not offered by name; ask_customer needs a person and is never offered."""
    names = {t.name for t in TOOLS} - {ASK_CUSTOMER}
    unknown = sorted(set(offered) - names)
    if unknown:
        raise ValueError(f"cannot offer {', '.join(unknown)}; tools that can be offered: {', '.join(sorted(names))}")
    return frozenset(offered)


def offered_specs(offered: frozenset[str] | None, planned: bool) -> list[ToolSpec]:
    """The tool list a call sends. None (the chat) gives `TOOL_SPECS`, or `PLAN_TOOL_SPECS` with the plan, unchanged; a headless turn's
    offer gives those of its tools in the chat's order, and the plan's two when it plans."""
    if offered is None:
        return PLAN_TOOL_SPECS if planned else TOOL_SPECS
    return [*[spec_of(t) for t in TOOLS if t.name in offered], *([spec_of(UPDATE_PLAN_TOOL), spec_of(PROPOSE_TOOL)] if planned else [])]


def offered_reads(offered: frozenset[str] | None) -> list[str]:
    """The tools the planner may look up with while exploring: the chat's `READ_TOOLS`, or those of them the turn offers."""
    return READ_TOOLS if offered is None else [n for n in READ_TOOLS if n in offered]


# --- running a call --------------------------------------------------------------------------------------


class _Fill(dict[str, Json]):
    def __missing__(self, key: str) -> str:
        return "?"


@dataclass(frozen=True)
class ToolRun:
    result: Rec  # what the model is told
    event: Rec  # what the stream shows
    changed: bool  # the interface must reload `BY_NAME[name].changes`


def parse_arguments(raw: str) -> Rec:
    """The JSON object the model wrote as a tool call's arguments."""
    try:
        args: Json = json.loads(raw or "{}")
    except ValueError as e:
        raise ToolError(f"arguments are not valid JSON: {e}") from e
    if not isinstance(args, dict):
        raise ToolError("arguments must be a JSON object")
    return args


def label_of(t: Tool, args: Rec, result: Rec) -> str:
    template = t.label(args) if callable(t.label) else t.label
    return template.format_map(_Fill({**args, **{k: v for k, v in result.items() if isinstance(v, str)}}))


async def run_tool(ctx: Ctx, call: ToolCall) -> ToolRun:
    """Run one tool call. A failure is an `{"error": ...}` result and an event with ok false; it never raises."""
    t = BY_NAME.get(call.name)
    try:
        check_offered(ctx, call.name)
        if t is None:
            raise ToolError(f"unknown tool {call.name}")
        check_phase(ctx, call.name, bool(t.changes))
        args = parse_arguments(call.arguments)
        check_listed(ctx, call.name, args)
        if ctx.guard is not None:
            ctx.guard(call.name, args)
        result = await t.run(ctx, args)
        return ToolRun(result, {"type": "tool", "name": call.name, "label": label_of(t, args, result), "ok": True}, bool(t.changes))
    except Exception as e:  # bad arguments of any shape go back to the model, not up the stack
        return ToolRun({"error": str(e)}, {"type": "tool", "name": call.name, "label": f"{call.name} failed: {e}", "ok": False}, False)


def _listed(result: Rec) -> str | None:
    """The summary of a result that lists things: the queries of a search, its hits, the facts read."""
    found = result.get("results")
    if isinstance(found, list):
        return ", ".join(f"{r['query']}: {r['count']} hits" for r in found if isinstance(r, dict))[:200]
    hits = result.get("hits")
    if isinstance(hits, list):
        return f"{result.get('count', len(hits))} hits"
    facts = result.get("facts")
    if isinstance(facts, list):
        return (", ".join(str(f["fact_id"]) for f in facts if isinstance(f, dict))[:200]
                + (f"; not found: {result['not_found']}" if result.get("not_found") else ""))
    return None


def _named(result: Rec) -> str | None:
    """The summary of a result that names what it is about: a fact, a conflict, the sections."""
    if result.get("fact_id"):
        return str(result["fact_id"])
    fact = result.get("fact")
    if isinstance(fact, dict):
        return str(fact.get("fact_id", "ok"))
    for key in ("conflict_id", "conflicts", "sections"):
        v = result.get(key)
        if v is not None:
            return v if isinstance(v, str) else f"{len(v) if isinstance(v, (list, dict)) else v} {key}"
    return None


def summary_of(result: Rec) -> str:
    """A few words on what a tool returned, for the chat log."""
    if "error" in result:
        return "error: " + str(result["error"])[:200]
    listed = _listed(result)
    if listed is not None:
        return listed
    return _named(result) or "ok"
