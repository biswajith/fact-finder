"""The arguments of every tool, as pydantic models. Their JSON schemas (`schema.py`) are what the model is sent.

A field the model must choose from (a category, a flag, a section) is a plain `str` here with its choices in the schema: the
code that owns the choice refuses a wrong value with its own message, as it always did. A field the schema calls required but
the tool never needed (`reason`) is accepted without it (`soft_required`).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator
from pydantic_core import PydanticCustomError

from ..domain.categories import CATEGORIES, FLAGS
from ..domain.facts import ConflictOrigin
from ..ledger.entries import VALUE_KINDS
from ..matrix import ANSWERS
from .planprompts import MAX_STEP_IDS, MAX_STEPS
from ..summaries.arrange_ops import POSITIONS
from ..summaries.card_results import MAX_PROMPT, MAX_TITLE
from ..summaries.widgets import MAX_COLUMN, MAX_COLUMNS, MIN_COLUMNS


def choice(values: Sequence[str]) -> dict[str, JsonValue]:
    return {"enum": [*values]}


def soft_required(*names: str) -> ConfigDict:
    """A model that lists `names` as required in its schema, though a call without them still runs."""

    def add(schema: dict[str, JsonValue]) -> None:
        required = schema.get("required")
        schema["required"] = [*(required if isinstance(required, list) else []), *names]

    return ConfigDict(coerce_numbers_to_str=True, extra="forbid", json_schema_extra=add)


FACT_STATUSES = ("valid", "needs_review", "conflict")
CONFLICT_STATUSES = ("open", "resolved")
CONFLICT_ORIGINS: tuple[str, ...] = get_args(ConflictOrigin)
FactId = Annotated[str, Field(description="a fact ID such as f_0123456789")]
Category = Annotated[str, Field(json_schema_extra=choice(list(CATEGORIES)))]
Flag = Annotated[str, Field(json_schema_extra=choice(FLAGS))]


class Args(BaseModel):
    """What every tool's arguments share: numbers given for text are read as text, and an argument the tool does not have is
    refused by name (`badargs.py` words the refusal). The schema sent to the model is unchanged by it (`schema.py` leaves
    `additionalProperties` out)."""

    model_config = ConfigDict(coerce_numbers_to_str=True, extra="forbid")


# --- reading -------------------------------------------------------------------------------------------


class SearchArgs(Args):
    query: str | None = None
    section: Annotated[str | None, Field(description="part of a section heading")] = None
    queries: Annotated[list[str] | None, Field(description="several searches in one call")] = None
    label: str | None = None
    category: Category | None = None
    flag: Flag | None = None
    status: Annotated[str | None, Field(json_schema_extra=choice(FACT_STATUSES))] = None
    edited: bool | None = None
    limit: Annotated[int | None, Field(description="hits per query: default 10, at most 50 for one query; with queries, at most 6 per query")] = None


class GetFactArgs(Args):
    fact_id: FactId | None = None
    fact_ids: Annotated[list[FactId] | None, Field(description="several facts in one call")] = None


class GetValuesArgs(Args):
    query: str | None = None
    keys: list[str] | None = None
    open: bool | None = None


class AboutArgs(Args):
    name: Annotated[str | None, Field(description="the name to look up; leave it out to list the names")] = None


class ListConflictsArgs(Args):
    status: Annotated[str | None, Field(json_schema_extra=choice(CONFLICT_STATUSES))] = None
    origin: Annotated[str | None, Field(description="only conflicts of this origin; policy is a company rule", json_schema_extra=choice(CONFLICT_ORIGINS))] = None


MAX_RULE_IDS = 50


class GetCompanyRulesArgs(Args):
    rule_ids: Annotated[list[str] | None, Field(description="only these company rules, by ID as the tool lists them (r1, r2)", min_length=1, max_length=MAX_RULE_IDS)] = None
    approver: Annotated[str | None, Field(description="only the rules this role approves exceptions to, in any letter case")] = None
    include_off: Annotated[bool, Field(description="also the rules that are switched off; default false")] = False


class UseSkillArgs(Args):
    name: Annotated[str, Field(description="the skill to load, by its name as the system prompt lists it")]


class CheckCompanyRulesArgs(Args):
    pass


class SummariseArgs(Args):
    about: Annotated[str, Field(description="what the customer asked to have summarised, in their words")]
    doc_no: Annotated[int | None, Field(description="only this document's facts (its number, as in d2:p4.1)")] = None
    fact_ids: Annotated[list[str] | None, Field(description="only these facts, found first with search or about", max_length=120)] = None


class TableArgs(Args):
    about: Annotated[str, Field(description="what the table shows, in the customer's words: what each row is about and what each column holds")]
    columns: Annotated[list[str], Field(description=f"the column names: {MIN_COLUMNS} to {MAX_COLUMNS}, each at most {MAX_COLUMN} characters and different from the others; the first names the item each row is about")]
    doc_no: Annotated[int | None, Field(description="only this document's facts (its number, as in d2:p4.1); give this or fact_ids")] = None
    fact_ids: Annotated[list[str] | None, Field(description="only these facts, found first with search or about; give this or doc_no", max_length=120)] = None


CHART_KINDS = ("line", "bar", "gantt")
Cites = Annotated[list[FactId], Field(description="the facts that state this value", min_length=1, max_length=6)]


class ChartPointArgs(Args):
    label: Annotated[str, Field(description="where the point sits on the x axis: a year, a phase, an option, as the facts name it")]
    value: Annotated[float, Field(description="the number, exactly as a fact states it (scale words applied: 2.5m is 2500000)")]
    series: Annotated[str | None, Field(description="which line or bar colour it belongs to, when there is more than one")] = None
    fact_ids: Cites


class ChartTaskArgs(Args):
    task: Annotated[str, Field(description="the activity, phase or milestone")]
    start: Annotated[str | None, Field(description="its start date, YYYY-MM-DD, as a fact states it; a milestone or deadline gives its one date here, with no end; leave it out when a fact gives it only as a time after another task")] = None
    end: Annotated[str | None, Field(description="its end date, YYYY-MM-DD, as a fact states it (a span like 9-13 March, or a week of, gives both days); only for a task that runs over a period, never for a milestone or deadline")] = None
    after: Annotated[str | None, Field(description="when a fact gives it only as a time after another task: that task's name, as given earlier in tasks")] = None
    offset: Annotated[float | None, Field(description="with after: the number of days, weeks or months the fact states")] = None
    offset_unit: Annotated[str | None, Field(json_schema_extra=choice(("days", "weeks", "months")))] = None
    fact_ids: Cites


class ChartArgs(Args):
    kind: Annotated[str, Field(json_schema_extra=choice(CHART_KINDS))]
    title: str
    unit: Annotated[str | None, Field(description="line and bar: what the numbers count or measure (users, GBP, %)")] = None
    points: Annotated[list[ChartPointArgs] | None, Field(description="line and bar: one per value", max_length=60)] = None
    tasks: Annotated[list[ChartTaskArgs] | None, Field(description="gantt: one bar per task, in order", max_length=30)] = None


CALENDAR_EVENTS = (1, 50)  # the fewest and most events a calendar has
CALENDAR_NAME = 80  # the longest title or event name, in characters


class CalendarEventArgs(Args):
    name: Annotated[str, Field(description="the event's name only, in the customer's words (Proposals due), with no date, time or offset in it", min_length=1, max_length=CALENDAR_NAME)]
    fact_id: FactId
    date: Annotated[str | None, Field(description="YYYY-MM-DD; only when the fact names more than one date or span of days: the first day of the one this event is")] = None
    after: Annotated[str | None, Field(description="when the fact gives the date only as a time after another event: that event's name, as given earlier in events")] = None
    offset: Annotated[float | None, Field(description="with after: the number of days, weeks or months the fact states")] = None
    offset_unit: Annotated[str | None, Field(json_schema_extra=choice(("days", "weeks", "months")))] = None


class CalendarArgs(Args):
    title: Annotated[str, Field(description="what the calendar is", min_length=1, max_length=CALENDAR_NAME)]
    events: Annotated[list[CalendarEventArgs], Field(description="one per event that has a date, or a time after another event; an event counted after another comes after it in this list", min_length=CALENDAR_EVENTS[0], max_length=CALENDAR_EVENTS[1])]


OUTLINE_ABOUT = (1, 80)  # the fewest and most characters of what an outline covers
OUTLINE_ID = r"^o_[0-9a-f]{10}$"


class OutlineArgs(Args):
    about: Annotated[str | None, Field(description=f"what the outline covers, in the customer's words, {OUTLINE_ABOUT[0]} to {OUTLINE_ABOUT[1]} characters; leave it out for the whole response", min_length=OUTLINE_ABOUT[0], max_length=OUTLINE_ABOUT[1])] = None
    new: Annotated[bool, Field(description="true only when the customer asked for a new outline in place of the existing one, or the existing one is out of date (get_outline says stale); "
                                           "otherwise leave it out: when the bid already has an up-to-date outline of the same coverage, outline is refused and get_outline reads it")] = False


ANSWER_WORDS = (1, 500)  # the fewest and most characters of the customer's own answer to an outline question


class AnswerOutlineArgs(Args):
    finding: Annotated[str, Field(description="the finding of the open question, as the outline's questions list it", min_length=1)]
    option: Annotated[str | None, Field(description="the key of one of that question's options; give this or words, not both")] = None
    words: Annotated[str | None, Field(description=f"the customer's own answer, {ANSWER_WORDS[0]} to {ANSWER_WORDS[1]} characters, when no option fits; give this or option, not both", min_length=ANSWER_WORDS[0], max_length=ANSWER_WORDS[1])] = None
    outline_id: Annotated[str | None, Field(description="the ID of the outline the question is in (o_ and ten hex digits); leave it out for the latest outline", pattern=OUTLINE_ID)] = None


INSTRUCTION_ID = r"^I[1-9][0-9]*$"


class EditOutlineArgs(Args):
    words: Annotated[str | None, Field(description=f"the customer's instruction, {ANSWER_WORDS[0]} to {ANSWER_WORDS[1]} characters, in their own words, with anything they refer to from earlier named as the outline lists it; give this or withdraw, not both", min_length=ANSWER_WORDS[0], max_length=ANSWER_WORDS[1])] = None
    withdraw: Annotated[str | None, Field(description="the ID of one of the customer's instructions (I1, I2, ...) as the outline lists them, to withdraw it; give this or words, not both", pattern=INSTRUCTION_ID)] = None
    outline_id: Annotated[str | None, Field(description="the ID of the outline to change (o_ and ten hex digits); leave it out for the latest outline", pattern=OUTLINE_ID)] = None


PLAN_SECTIONS = 60  # the most sections one plan_outline call sets


class PlanOutlineArgs(Args):
    sections: Annotated[list[str], Field(description="the sections to set, each as its number on the outline (the number the customer sees, 1 first; 11 to 13 is three numbers, 11, 12 and 13) or as its key (S3); "
                                                      "whole (the whole response) and sending (packaging and sending) take an owner only", min_length=1, max_length=PLAN_SECTIONS)]
    owner: Annotated[str | None, Field(description="the person who writes it: a name of 1 to 80 characters, or an empty text to clear it")] = None
    reviewer: Annotated[str | None, Field(description="the person who reviews it: a name of 1 to 80 characters, or an empty text to clear it")] = None
    pages: Annotated[str | None, Field(description="the page budget: a whole number from 0 to 9999, or an empty text to clear it")] = None
    due: Annotated[str | None, Field(description="the draft's due date as YYYY-MM-DD (give the year the customer means), or an empty text to clear it")] = None
    status: Annotated[str | None, Field(json_schema_extra=choice(("Not started", "Writing", "In review", "Done")), description="where the section's draft stands; an empty text sets Not started")] = None


class GetOutlineArgs(Args):
    outline_id: Annotated[str | None, Field(description="an outline ID as the outline tool returned it (o_ and ten hex digits); leave it out for the latest outline", pattern=OUTLINE_ID)] = None
    part: Annotated[str | None, Field(description="a part's key (S3): read that part in full; leave it out for the parts in order and the counts")] = None


ASK_KINDS = ("value", "fact")
ASK_OPTIONS = (2, 12)  # the fewest and most options an ask_customer card has
ASK_QUESTION = (10, 200)  # the shortest and longest question, in characters


class AskCustomerArgs(Args):
    question: Annotated[str, Field(description=(
        f"one question, {ASK_QUESTION[0]} to {ASK_QUESTION[1]} characters, ending in ?, in plain words; do not list the options in it "
        "(the card shows them) and put no [[...]] marker in it"))]
    kind: Annotated[str, Field(json_schema_extra=choice(ASK_KINDS), description=(
        "value: the options are keys of keyed values, as get_values or a set_value refusal gives them; "
        "fact: the options are fact IDs that search, get_fact or about returned"))]
    options: Annotated[list[str], Field(description=(
        f"{ASK_OPTIONS[0]} to {ASK_OPTIONS[1]} different IDs of that kind: the choices the customer picks between"))]


# --- changing ------------------------------------------------------------------------------------------


class EditFactArgs(Args):
    model_config = soft_required("reason")
    fact_id: FactId
    text: str | None = None
    category: Category | None = None
    flags: list[Flag] | None = None
    note: str | None = None
    values_removed: Annotated[bool | None, Field(description="true only when the correction itself removes figures the fact states")] = None
    reason: Annotated[str, Field(description="what the customer said")] = ""


class SetValueArgs(Args):
    model_config = soft_required("reason")
    key: str
    value: Annotated[str, Field(description="the value alone, with its unit; a date as YYYY-MM-DD")]
    kind: Annotated[str, Field(json_schema_extra=choice(VALUE_KINDS))]
    reason: Annotated[str, Field(description="what the customer said")] = ""
    new: Annotated[bool | None, Field(description="true only to add a key no value has yet")] = None


class DeleteFactArgs(Args):
    model_config = soft_required("reason")
    fact_id: FactId
    reason: str = ""


class AddFactArgs(Args):
    category: Category
    text: str
    flags: list[Flag] | None = None
    note: str | None = None
    citation_ids: Annotated[list[str] | None, Field(
        description="source unit IDs exactly as get_fact shows them (in a bid: d<no>:<unit>)")] = None


class RestoreFactArgs(Args):
    fact_id: FactId


class ChangeFields(Args):
    text: str | None = None
    category: Category | None = None
    flags: list[Flag] | None = None
    note: str | None = None


class ConflictChange(Args):
    op: Annotated[str, Field(json_schema_extra=choice(("edit", "delete")))]
    fact_id: FactId
    fields: ChangeFields | None = None


class ConflictOption(Args):
    label: str
    text: str | None = None
    changes: list[ConflictChange] | None = None


class RaiseConflictArgs(Args):
    title: Annotated[str, Field(description="what the facts disagree about, in a few words")]
    description: Annotated[str, Field(description="how they disagree")]
    fact_ids: Annotated[list[FactId], Field(description="the facts that disagree")]
    options: Annotated[list[ConflictOption], Field(
        description="at least two: each a choice the customer can make, with the changes it makes if chosen")]


class ResolveConflictArgs(Args):
    conflict_id: str
    option: Annotated[int | None, Field(description="the chosen option's index, counting from 0, as list_conflicts shows it")] = None
    text: Annotated[str | None, Field(description="a custom answer instead of an option; with dismissed, the reason")] = None
    dismissed: Annotated[bool, Field(description=(
        "true closes the conflict as not a real conflict: no option, no fact changed; text (the customer's words) is the reason. "
        "Never with option"))] = False


# --- the compliance matrix -----------------------------------------------------------------------------

RowIds = Annotated[list[str], Field(description="row IDs exactly as get_matrix gives them")]
LISTS = ("matrix", "unchecked", "outside", "unplaced", "excluded")


class GetMatrixArgs(Args):
    query: Annotated[str | None, Field(description="words of the rows to find, in the buyer's reference or text")] = None
    place: Annotated[str | None, Field(description="a place code (P1, W1, ALL): only the rows placed there")] = None
    show: Annotated[str | None, Field(json_schema_extra=choice(LISTS), description=(
        "matrix: the rows the proposal answers (the default); unchecked: of those, the places no person confirmed; "
        "outside: answered nowhere in the proposal; unplaced: no place yet; excluded: marked not a requirement"))] = None
    limit: int | None = None


class PlaceMatrixRowsArgs(Args):
    model_config = soft_required("reason")
    row_ids: RowIds
    places: Annotated[list[str], Field(description=(
        "place codes from get_matrix (P1, W1, ALL), or [\"NONE\"] for answered nowhere in the proposal; the rows' "
        "own places to confirm them"))]
    reason: Annotated[str, Field(description="what the customer said")] = ""


class AnswerMatrixRowsArgs(Args):
    row_ids: RowIds
    answer: Annotated[str, Field(json_schema_extra=choice((*ANSWERS, "")))]
    comment: Annotated[str | None, Field(description="the comment for the buyer; leave it out to keep each row's own")] = None


class ExcludeMatrixRowsArgs(Args):
    model_config = soft_required("reason")
    row_ids: RowIds
    include: Annotated[bool | None, Field(description="true to make rows marked not a requirement requirements again")] = None
    reason: Annotated[str, Field(description="what the customer said")] = ""


# --- the plan ------------------------------------------------------------------------------------------


class UpdatePlanArgs(Args):
    done: Annotated[list[int] | None, Field(description="1-based step numbers now done")] = None
    revise: Annotated[list[str] | None, Field(
        description="new steps replacing the ones not yet done; leave it out to keep them")] = None


class PlanChange(Args):
    @model_validator(mode="before")
    @classmethod
    def _id_by_its_kind(cls, data: object) -> object:
        """`{op, fact_id}` and `{op, conflict_id}` name the same thing as `{op, id}` (DECISIONS 9.18): they are read as `id`."""
        if isinstance(data, dict) and ("fact_id" in data or "conflict_id" in data):
            named = {k: v for k, v in data.items() if k not in ("fact_id", "conflict_id")}
            return {**named, "id": data.get("id") or data.get("fact_id") or data.get("conflict_id") or ""}
        return data

    op: Annotated[str, Field(json_schema_extra=choice(("edit", "delete", "resolve", "matrix", "rules_check")))]
    id: Annotated[str, Field(description="the fact ID, the conflict ID for resolve, the matrix row ID for matrix, or company-rules for rules_check")]


class ProposePlanArgs(Args):
    kind: Annotated[Literal["question", "do", "correction", "check", "file"], Field(
        description="what the customer's latest message is. question: asks for information. do: tells you to make a change, in words "
                    "that say what and where. correction: says your last turn got it wrong or did not do what they asked. check: asks "
                    "whether something is right or complete. file: asks for a table, calendar, chart or file to download")]
    steps: Annotated[list[str] | None, Field(
        description=f"the steps, in order, at most {MAX_STEPS}; the last one answers the customer. At most {MAX_STEP_IDS} fact IDs "
                    "in a step: the rest go in findings")] = None
    findings: Annotated[str | None, Field(description="a few lines on what you found that the steps rely on, with fact IDs")] = None
    question: Annotated[str | None, Field(description="instead of steps: what to ask the customer, in plain words")] = None
    changes: Annotated[list[PlanChange] | None, Field(
        description="every fact the plan will edit or delete, every conflict it will resolve and every matrix row it "
                    "will place, answer or exclude, and a check of the company rules (op rules_check); empty when it changes nothing. Only these can be changed while the plan runs")] = None
    assumed: Annotated[str | None, Field(
        description="one sentence on what the plan takes for granted that the customer did not say (which fact, document "
                    "or value they meant); empty when nothing is assumed. Never a guess between several values the customer might mean "
                    "(a keyed value they did not name): that is refused, call ask_customer instead")] = None
    answer_only: Annotated[bool | None, Field(
        description="true only when the message asks for information alone (no change, note, conflict, chart, table or summary) "
                    "and what your lookups returned already holds everything the answer needs; the plan is then one step, "
                    "the answer")] = None
    found: Annotated[bool | None, Field(
        description="false when your lookups did not find what the customer's message asks about (you would answer that the "
                    "documents do not state it); true or left out otherwise")] = None


# --- the Overview's layout (chat/tools_overview.py) ------------------------------------------------------------

MAX_POINT = 300  # characters of the point add_point adds to a card's prompt
OVERVIEW_ACTIONS = ("add_card", "add_point", "rewrite_card", "edit_card", "reset_card", "add_outline", "hide", "show", "move")
_OVERVIEW_NEEDS = {"add_card": ("title", "prompt"), "add_point": ("card", "point"), "rewrite_card": ("card",), "edit_card": ("card", "prompt"),
                   "reset_card": ("card",), "add_outline": (),
                   "hide": ("card",), "show": ("card",), "move": ("card", "position")}  # what each action takes


class GetOverviewArgs(Args):
    pass


class GetBidArgs(Args):
    pass


def _refused(message: str) -> PydanticCustomError:
    return PydanticCustomError("overview_arguments", message)  # no "Value error," in front of what the model reads


class ChangeOverviewArgs(Args):
    """Each action takes its own arguments and no others; a missing or extra one is refused by name."""

    action: Annotated[str, Field(json_schema_extra=choice(OVERVIEW_ACTIONS), description=(
        "add_card: a new card from a title and a prompt; add_point: add one point to a card's current prompt; rewrite_card: write a card again; edit_card: change a card's prompt; "
        "reset_card: a system card back to its shipped prompt; add_outline: the Response outline card; "
        "hide, show: a card; "
        "move: a shown card"))]
    card: Annotated[str | None, Field(description="the key of the card as get_overview gives it; for add_point, rewrite_card, edit_card, reset_card, hide, show and move")] = None
    title: Annotated[str | None, Field(description=f"for add_card: the card's title, 1 to {MAX_TITLE} characters")] = None
    prompt: Annotated[str | None, Field(description=(
        f"for add_card and edit_card: what the card should answer, as a short instruction in the customer's words, 1 to {MAX_PROMPT} "
        "characters; edit_card replaces the whole earlier prompt"))] = None
    point: Annotated[str | None, Field(description=(
        f"for add_point: what the card should also cover and, when the customer names one, how to show it (as a chart, a table, a calendar), "
        f"on one line in the customer's words, 1 to {MAX_POINT} characters"))] = None
    position: Annotated[str | None, Field(json_schema_extra=choice(POSITIONS), description=(
        "for move: first (top of the left column), last (foot of the shorter column), or before or after the card relative_to"))] = None
    relative_to: Annotated[str | None, Field(description="for move before or after: the key of another shown card")] = None

    def _given(self) -> dict[str, str | None]:
        return {k: getattr(self, k) for k in ("card", "title", "prompt", "point", "position", "relative_to")}

    def _own_arguments(self) -> None:
        """The arguments of the action are all there, and none of another action's is."""
        needs = _OVERVIEW_NEEDS[self.action]
        given = self._given()
        for name in needs:
            if not (given[name] or "").strip():
                raise _refused(f"{name} is required for {self.action}")
        extra = [k for k, v in given.items() if v is not None and k not in (*needs, *(("relative_to",) if self.action == "move" else ()))]
        if extra:
            sends = f"send {', '.join(needs)}" if needs else "it takes no arguments besides action"
            raise _refused(f"{', '.join(extra)} {'is' if len(extra) == 1 else 'are'} not used by {self.action}: {sends}"
                           + (" (and relative_to for before or after)" if self.action == "move" else ""))

    def _values(self) -> None:
        if len(" ".join((self.title or "").split())) > MAX_TITLE:
            raise _refused(f"title must be 1 to {MAX_TITLE} characters")
        if len((self.prompt or "").strip()) > MAX_PROMPT:
            raise _refused(f"prompt must be 1 to {MAX_PROMPT} characters")
        point = (self.point or "").strip()
        if len(point) > MAX_POINT or "\n" in point or "\r" in point:
            raise _refused(f"point must be 1 to {MAX_POINT} characters on one line")

    def _where_to(self) -> None:
        if self.action != "move":
            return
        if self.position not in POSITIONS:
            raise _refused(f"position must be one of {', '.join(POSITIONS)}")
        near = self.position in ("before", "after")
        if near and not (self.relative_to or "").strip():
            raise _refused(f"relative_to is required for position {self.position}: the card to move it {self.position}")
        if not near and self.relative_to is not None:
            raise _refused(f"relative_to is only for position before or after, not {self.position}")

    @model_validator(mode="after")
    def _each_action_its_own(self) -> ChangeOverviewArgs:
        if self.action not in OVERVIEW_ACTIONS:
            raise _refused(f"action must be one of {', '.join(OVERVIEW_ACTIONS)}")
        self._own_arguments()
        self._values()
        self._where_to()
        return self
