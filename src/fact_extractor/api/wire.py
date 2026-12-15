"""The wire models: every request and response body of the API, in one place. `openapi.json` (and so the frontend's
generated types) comes from these.

A request model refuses fields it does not know. A response model that describes a stored record (a fact, a conflict, a
change) names the fields the pages read and lets the rest through: the pipeline may add a field without the API changing.
A field declared with a default that the stored record may lack is listed in `sparse`: the response leaves it out then, and the schema
makes it optional, so declaring a field the pages read never adds a key.
`Blob` is a JSON object whose content the API passes on without describing it.
"""

from __future__ import annotations

import builtins
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, StrictBool, StringConstraints, model_serializer, model_validator  # noqa: F401 (the handler is named in a type comment)
from pydantic.json_schema import JsonSchemaValue

from ..domain import words
from ..domain.records import Rec

Blob = dict[str, object]
Number = int | float  # a count or an amount as the record holds it: an int stays an int in the JSON, a float a float
EVERY_DEFAULTED = frozenset({"*"})  # `Wire.sparse` for a model whose every field with a default may be absent from the record


def _sparse_schema(schema: JsonSchemaValue, cls: type[BaseModel]) -> None:
    """A field that is sent only when the record has it is optional in the response schema: not required, and with no
    default, which the generated types would take for a value that is always there."""
    if not issubclass(cls, Wire):
        return
    sparse = _sparse_names(cls)
    for name, prop in schema.get("properties", {}).items():
        if name in sparse:
            prop.pop("default", None)
    left = [n for n in schema.get("required", []) if n not in sparse]
    if left:
        schema["required"] = left
    else:
        schema.pop("required", None)


def _sparse_names(cls: type[Wire]) -> frozenset[str]:
    if cls.sparse == EVERY_DEFAULTED:
        return frozenset(n for n, f in cls.model_fields.items() if not f.is_required())
    return cls.sparse


class Wire(BaseModel):
    """A wire model. `sparse` names fields declared with a default that the response leaves out when the stored record did
    not have them: declaring a field the pages read must not add a key the server never sent."""

    model_config = ConfigDict(extra="forbid", json_schema_extra=_sparse_schema)
    sparse: ClassVar[frozenset[str]] = frozenset()

    @model_serializer(mode="wrap")
    def _leave_out_the_unset(self, handler):  # type: (SerializerFunctionWrapHandler) -> dict[str, object]
        # a type comment, not an annotation: pydantic would take the schema of the response from an annotated return type
        out: dict[str, object] = handler(self)
        for name in _sparse_names(type(self)) - self.model_fields_set:
            out.pop(name, None)
        return out


class Open(Wire):
    """A stored record: the named fields are the contract, any other field is passed through."""

    model_config = ConfigDict(extra="allow", json_schema_extra=_sparse_schema)


def blob(rec: Rec) -> Blob:
    return {k: v for k, v in rec.items()}


# --- requests ---------------------------------------------------------------------------------------


class BidIn(Wire):
    name: str = ""
    deal_id: str = ""
    customer: str = ""
    due: str | None = None


class TeamMemberIn(Wire):
    name: str
    role: str | None = ""


class BidPatch(Wire):
    name: str | None = None
    customer: str | None = None
    due: str | None = None
    team: list[TeamMemberIn] | None = None
    precedence: list[str] | None = None
    pinned: StrictBool | None = None


class SpeakerIn(Wire):
    id: str | None = None
    name: str | None = None
    side: str | None = None
    acts_for: str | None = None  # for a speaker on another side: "buyer", "ours" or ""


class DocPatch(Wire):
    doc_id: str | None = None
    label: str | None = None
    playbook: str | None = None
    issue_number: int | str | None = None
    issue_date: str | None = None
    previous: str | None = None
    confirmed: bool | None = None
    speakers: list[SpeakerIn] | None = None
    speakers_confirmed: bool | None = None


class PlanIn(Wire):
    votes: int | None = None
    model: str | None = None


class ProcessIn(Wire):
    confirm: bool = False
    votes: int | None = None
    model: str | None = None


class FactIn(Wire):
    category: str
    text: str
    flags: list[str] | None = None
    note: str | None = None
    citation_ids: list[str] | None = None


class FactPatch(Wire):
    text: str | None = None
    category: str | None = None
    flags: list[str] | None = None
    note: str | None = None
    reason: str | None = None


class ReasonIn(Wire):
    reason: str | None = None


class AnswerIn(Wire):
    """An answer to a conflict: the options picked (several that do not clash; "Ask the buyer" alone), and/or own words. Or
    `dismissed`: it is not a real conflict (no options; the words, if any, are the reason)."""

    options: list[int] = []
    text: str | None = None
    dismissed: bool = False
    acting_as: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80, strict=True)] = ""  # the header's role, kept on the answer


class ValueIn(Wire):
    value: str
    kind: str = "update"
    reason: str = ""
    new: bool = False


class OverviewLayoutIn(Wire):
    """The Overview's two columns of cards, each in order, and the cards hidden. Every card is named once."""

    columns: list[list[str]]
    hidden: list[str] = []


class OverviewLayoutView(Wire):
    columns: list[list[str]]
    hidden: list[str]
    saved: bool  # false: the bid has no layout of its own and this is the default


class ChoiceIn(Wire):
    """A click on a button of the chat's own card: the question (`ask_id`) and the option's `id` (a value key or a fact ID)."""

    ask_id: str
    option: str


class OutlinePlanningIn(Wire):
    """Planning fields to set on many sections at once, all or nothing: the sections' keys (`whole` and `sending` too, which take an
    `owner` only) and the fields to set (owner, reviewer, budget, due, status; an empty value clears one)."""

    parts: list[str]
    set: dict[str, str | int | None]


class OutlineChoiceIn(Wire):
    """A click on a button of an open question of a stored outline: the outline, the question's `finding` and the option's `key`."""

    outline_id: str
    finding: str
    option: str


class ConflictChoiceIn(Wire):
    """The picks of a conflict that clash, handed to the chat to talk through: the conflict, the options picked and the own words, if any."""

    conflict_id: str
    options: list[int]
    text: str | None = None


class ConflictTalkIn(Wire):
    """A conflict the customer talks over with the chat, with their own words or a suggested answer: the message is what they said. `suggestion` is the
    index in the conflict's `suggestions` when they clicked one."""

    conflict_id: str
    suggestion: int | None = None


class ChatIn(Wire):
    message: str
    choice: ChoiceIn | None = None
    outline_choice: OutlineChoiceIn | None = None  # not together with `choice`
    conflict_choice: ConflictChoiceIn | None = None  # not together with the others
    conflict_talk: ConflictTalkIn | None = None  # not together with the others
    acting_as: str = ""  # the role picked under "Acting as"; "" when none


class HomeChatIn(Wire):
    """A message to the Bids-page chat: the bids it is about (at most five) are the context; none is a question about all of them."""

    message: str
    context: list[str] = []
    acting_as: str = ""  # the role picked under "Acting as"; "" when none


# --- responses --------------------------------------------------------------------------------------


class Ok(Wire):
    ok: bool = True


class Refusal(Wire):
    """Every refusal: 400 for what was sent, 403 for a request from elsewhere, 404, 409, 413; its words are in `detail`."""

    detail: str


class StatusView(Wire):
    model: str
    has_key: bool
    runs_folder: str


class CategoryLabel(Wire):
    code: str
    name: str


class LabelsView(Wire):
    categories: list[CategoryLabel]  # in the order the server lists them
    accepted: list[str]  # file suffixes an upload may have, lower case, with the dot


class ReadingView(Wire):
    """How far a running reading is: documents finished of the documents it reads."""

    done: int
    of: int


class BidSummary(Wire):
    bid_id: str
    name: str
    customer: str
    due: str | None
    run: str
    documents: int
    facts: int
    modified: str
    open_conflicts: int | None = None  # None while the bid has never been read
    state: Literal["documents", "reading", "ready"] = "documents"
    reading: ReadingView | None = None
    status_line: str = ""  # built by code from stored data, never by a model
    pinned: bool = False


class BriefingRow(Wire):
    """One line of "Since your last visit", built by code from what is stored."""

    bid_id: str
    bid_name: str
    kind: Literal["read", "moved", "conflicts", "due", "reading"]
    text: str
    to: str  # the app route to open: /bids/<id>, /bids/<id>/changes or /bids/<id>/conflicts


class SpeakerView(Wire):
    id: str
    name: str
    side: str
    proposed: str
    why: str
    organisation: str
    title: str
    note: str
    acts_for: str


class ProposalView(Open):
    """What the rules or the model took a file for: its type, issue number and date, and whether each was found in the text."""

    playbook: str = ""
    issue_number: int | None = None
    issue_date: str | None = None
    by: str = "rules"
    checked: bool = True


class DocumentView(Open):
    no: int
    doc_id: str
    label: str
    file_name: str
    playbook: str
    issue_number: int | None = None
    issue_date: str | None = None
    previous: str | None = None
    confirmed: bool = False
    speakers: list[SpeakerView] = []
    speakers_confirmed: bool = False
    status: str = ""
    error: str = ""
    result: str = ""
    run: str = ""
    missing: list[str] = []
    pages: int = 0
    proposed: ProposalView = ProposalView()


class TeamMember(Wire):
    name: str
    role: str


class PlaybookView(Wire):
    name: str
    description: str
    role: str
    spoken: bool
    level: str
    visibility: str
    calls: list[str]
    votes: int
    label: str = ""  # the document type's name, as the pages show it


class BidView(Open):
    bid_id: str
    name: str
    deal_id: str
    customer: str
    due: str | None
    precedence: list[str] | None
    team: list[TeamMember]
    documents: list[DocumentView]
    order: list[str]
    playbooks: list[PlaybookView]
    run: str


class LineView(Wire):
    id: str
    text: str
    speaker: str


class LinesView(Wire):
    lines: list[LineView]
    total: int


class CitationView(Open):
    doc_id: str = ""
    doc_no: int = 0
    id: str
    page: int | None = None
    page_label: str = ""
    section: str = ""
    text: str = ""
    bbox: list[float] | None = None
    level: int = 0
    visibility: str = "external"
    kind: str = ""  # from the unit ID: sentence, heading, table_row, picture, reading ("" for an unknown shape)
    picture: str = ""  # a picture or reading unit's picture (`p4.f1`); "" for any other
    speaker: str = ""  # who said it (a transcript); sent only for a spoken source
    side: str = ""  # buyer, ours, other or unknown; sent only for a spoken source
    sparse = frozenset({"speaker", "side"})


class PictureLineView(Wire):
    id: str
    text: str


class PictureView(Wire):
    """One picture of a document and what the model read off it (DECISIONS 1.15)."""

    id: str
    page: int
    page_label: str
    section: str
    state: Literal["read", "set_aside", "not_read"]
    kind: str = ""  # diagram, chart, table, ...; "" when not read
    title: str = ""
    lines: list[PictureLineView] = []


class PicturesView(Wire):
    pictures: list[PictureView]


class TableRowView(Wire):
    id: str
    page: int
    cells: list[str]


class TableView(Wire):
    """A whole table, joined over the page breaks it runs across: the document's own cells."""

    caption: str
    header: list[str]
    rows: list[TableRowView]
    pages: list[int]


class WriteupExhibitView(Wire):
    kind: Literal["picture", "table"]
    doc_no: int
    label: str
    picture: str = ""  # a picture: its unit
    row: str = ""  # a table: its first row


class CitedChangeView(Wire):
    """A change by the bid team that a summary row, section or table row states (it cites it like a fact)."""

    kind: Literal["value", "conflict"]
    ref: str  # the value's key, or the conflict's ID
    label: str  # "Award date: 2027-01-08 → 2027-01-02", "Go live date: chose 2027-03-31"


class WriteupSectionView(Wire):
    heading: str
    text: str
    fact_ids: list[str]
    changes: list[CitedChangeView] = []
    checked: bool  # every figure of its text is in the facts it cites
    exhibits: list[WriteupExhibitView]


class WriteupChecksView(Wire):
    facts: int
    claims: int
    dropped: int  # cited no known fact, or a figure not in its facts
    confirmed: int  # comparisons the table bore out
    corrected: int  # comparisons the table's cells corrected
    unchecked: int  # comparisons the table could not settle
    from_pictures: int


class WriteupView(Wire):
    """A summary the chat wrote and checked (DECISIONS 9.36), as stored."""

    id: str
    about: str
    title: str
    created: str
    sections: list[WriteupSectionView]
    checks: WriteupChecksView



class WrittenTableRowView(Wire):
    cells: list[str]  # one for each column
    fact_ids: list[str]
    changes: list[CitedChangeView] = []


class WrittenTableFactView(Wire):
    fact_id: str
    text: str


class WrittenTableChecksView(Wire):
    facts: int  # the facts it was given
    rows: int
    dropped: int  # rows that cited no fact given, or had a figure not in their facts
    uncovered: int  # facts given that no row cites


class WrittenTableView(Wire):
    """A table written for an Overview widget (docs/archive/widget-table-plan.md), as checked and stored."""

    id: str
    about: str
    title: str
    created: str
    columns: list[str]
    rows: list[WrittenTableRowView]
    uncovered: list[WrittenTableFactView]
    checks: WrittenTableChecksView


class ChartPointView(Wire):
    label: str
    value: float
    series: str  # empty when the chart has one series
    fact_ids: list[str]
    disputed: bool = False  # a fact it cites is in an open conflict


class ChartTaskView(Wire):
    task: str
    start: str  # YYYY-MM-DD
    end: str  # YYYY-MM-DD; empty for a milestone
    fact_ids: list[str]
    estimated: bool = False  # its date was counted by code from `offset` after the task `after`, as its facts state
    after: str = ""
    offset: str = ""  # "30 days"
    disputed: bool = False  # a fact it cites is in an open conflict


class ChartView(Wire):
    """A chart the chat drew (DECISIONS 9.37), as checked and stored: only values the facts it cites hold."""

    id: str
    kind: Literal["line", "bar", "gantt"]
    title: str
    unit: str
    created: str
    points: list[ChartPointView]  # line and bar
    tasks: list[ChartTaskView]  # gantt
    dropped: list[str]  # the values the model gave that were not drawn, each with why

class CalendarEventView(Wire):
    name: str
    date: str  # YYYY-MM-DD
    end: str = ""  # the last day of a span of days; empty for one day; calendars stored before this have none
    label: str  # "Thu 24 Jun 2027"
    time: str  # "14:00", as the fact states it; empty for an all-day event
    fact_id: str
    text: str  # the fact's text
    page: str
    estimated: bool = False  # counted from a time after another event, not stated; calendars stored before this have none
    after: str = ""  # the event it is counted from
    offset: str = ""  # "30 days"


class CalendarView(Wire):
    """A calendar the chat made (DECISIONS 9.45), as checked and stored: every date is one a fact it cites states."""

    id: str
    title: str
    created: str
    events: list[CalendarEventView]  # in date order
    dropped: list[str]  # the events the model gave that were left out, each with why


class OutlinePartView(Wire):
    key: str
    title: str
    kind: str  # section, form, attachment or table
    proposed: bool  # the outline proposes this part; the buyer's documents do not name it
    owner: str = ""  # planning fields, set by people only; empty when not set (status: Not started)
    reviewer: str = ""
    budget: str = ""  # pages: a whole number, or empty
    due: str = ""  # the draft's due date, YYYY-MM-DD, or empty
    status: Literal["Not started", "Writing", "In review", "Done"] = "Not started"
    returned_as: list[str]  # how the buyer wants it returned
    items: int  # the requirements and pass/fail conditions answered in full in it
    mentioned: int  # those only mentioned in it, answered in full in another part
    criteria: int  # the evaluation statements that score it


class OutlineOptionView(Wire):
    key: str  # "1" to "4"; a part key in an outline made before questions carried their changes
    label: str  # what choosing it means
    changes: bool  # choosing it changes the outline; false: the outline is left as it is
    did: str  # what choosing it does to the outline; empty when it changes nothing


class OutlineQuestionView(Wire):
    finding: str  # names the question when it is answered
    question: str
    found: str  # what the check found; empty in an older outline
    buyer_words: list[str]  # the buyer's words on each side, exact quotes; empty in an older outline
    why_open: str  # why the buyer's documents do not settle it; empty in an older outline
    options: list[OutlineOptionView]


class OutlineAnswerView(Wire):
    question: str
    answer: str  # the option's label or the customer's words
    changed: bool  # false: the answer left the outline as it is, and no new outline was stored


class OutlineConflictView(Wire):
    """An open conflict of the bid that holds an item of the outline, looked up when the outline is read: a settled one is gone."""

    id: str  # the conflict's ID, as the Conflicts page lists it
    title: str
    internal: bool  # a fact of it comes from a call or deal notes: the download names its ID only
    labels: list[str]  # the outline's items its facts are in
    parts: list[str]  # where those items are answered or mentioned: part keys, then group keys, then "whole"


class OutlineCountsView(Wire):
    items: int  # requirements and pass/fail conditions, a twin once; evaluation statements are not counted (each part has its own count)
    left_out: int  # of those items, left out on purpose, with a reason
    sending: int  # of those items, about packaging and sending the response, for the bid manager
    not_placed: int  # of those items, placed in no part
    whole: int  # of those items, for the whole response


class OutlineInstructionView(Wire):
    """One of the customer's instructions kept with the outline: a change in their words, or an answer that changed the outline. Its
    words are handed back to the outline's agent, which applies it again, when the outline is made again."""

    id: str  # "I1", "I2", …
    words: str  # the customer's words; for an answer, the question and the answer they gave
    source: Literal["words", "answer"]
    at: str  # when it was given, ISO seconds
    state: Literal["applied", "not applied", "withdrawn"]
    reason: str  # why it is not applied; empty otherwise
    did: list[str]  # what its changes did the last time it changed the outline, in words
    guidance: list[str]  # always empty now: the keys of the parts whose plan followed it
    withdrawn_at: str = ""  # when it was withdrawn, ISO seconds; empty when it was not


class OutlineItemView(Wire):
    """A requirement, pass/fail condition or evaluation statement of the outline, as one place shows it."""

    label: str  # R1, G1, C1, …
    list: Literal["requirement", "gate", "criterion", ""]  # empty: a label the record does not list
    text: str
    same_as: str  # the label of its twin (a requirement on exactly the facts of a pass/fail condition); empty when none
    main: str  # where it is answered in full: a part key, a group key or "whole"
    places: builtins.list[str]  # every place it is answered or mentioned at
    status: str
    reason: str  # why it was left out, needs no response, is for sending or was not placed
    heading: str  # where the buyer asks for it: its heading's words ("; " between several); empty when the record has none
    say: str  # always empty: what a part's plan said to write for it (the proposal outline has no plan)
    nothing_to_write: bool  # always false, as say
    conflicts: builtins.list[str]  # the IDs of the open conflicts its facts are in
    fact_ids: builtins.list[str]  # its facts, in the record's order; empty for a label the record does not list


class OutlinePlanItemView(Wire):
    text: str
    labels: list[str]
    headline: str = ""  # three to eight words naming the point, written by the plan step; empty for a plan stored without one


class OutlineSubsectionView(Wire):
    title: str
    proposed: bool
    labels: list[str]


class OutlineSplitView(Wire):
    decision: Literal["split", "no split", ""]
    reason: str
    at_part_level: list[str]  # the labels answered at the part's own level when it is split
    subsections: list[OutlineSubsectionView]


class OutlinePlanView(Wire):
    what_it_is: str
    must_show: list[OutlinePlanItemView]
    risks: list[str]
    split: OutlineSplitView


class OutlineFileView(Wire):
    """A file the part is returned as."""

    name: str
    purpose: str
    parts: list[str]
    why: str


class OutlineGuidanceView(Wire):
    id: str  # the instruction's ID
    words: str  # the customer's exact words


class OutlinePartPageView(Wire):
    key: str
    title: str
    kind: str  # section, form, attachment or table
    proposed: bool  # the outline proposes this part; the buyer's documents do not name it
    limit: str
    group: str  # the key of its volume group; empty when none
    purpose: str  # what it is for
    buyer_words: str
    returned_as: list[OutlineFileView]
    tables: list[str]
    items: list[OutlineItemView]  # answered here in full
    also: list[OutlineItemView]  # only mentioned here; `main` is where each is answered in full
    criteria: list[OutlineItemView]  # the evaluation statements that score it
    plan: OutlinePlanView | None  # always none: the proposal outline plans no part (kept for the content-outline tool)
    plan_faults: list[str]  # always empty, as plan
    guidance: list[OutlineGuidanceView]  # always empty, as plan
    owner: str = ""  # planning fields, set by people only (the page's route, or the chat's plan_outline); empty when not set
    reviewer: str = ""
    owner_is_reviewer: bool = False  # the same person owns and reviews it: the page warns
    budget: str = ""  # pages: a whole number, or empty
    due: str = ""  # the draft's due date, YYYY-MM-DD, or empty
    status: Literal["Not started", "Writing", "In review", "Done"] = "Not started"


class OutlineGroupView(Wire):
    key: str
    title: str
    parts: list[str]  # its part keys, in order
    rules: list[OutlineItemView]  # what applies to all of its parts


class OutlineDueView(Wire):
    value: str
    source: Literal["document", "team", "internal"]  # a buyer's document, set by the team, or our own records
    doc: str
    set_on: str  # the day the team set it; empty otherwise


class OutlineOwnersView(Wire):
    whole: str = ""  # the owner of the whole response
    sending: str = ""  # the owner of packaging and sending


class OutlinePlanningCountsView(Wire):
    no_owner: int  # sections with no owner
    no_reviewer: int  # sections with no reviewer
    with_budget: int  # sections with pages set
    with_due: int  # sections with a draft due date


class OutlineRepairFindingView(Wire):
    id: str
    text: str  # in words: part keys replaced by titles
    state: str  # open, fixed, question, left or not_settled
    did: list[str]  # what each change made for it did, in words
    parts: list[str]  # the part keys it names, for the page to show as titles


class OutlineRepairView(Wire):
    """What the check of the draft found and did, as stored with the outline; empty for an outline stored without it."""

    findings: list[OutlineRepairFindingView] = []
    moved_items: int = 0
    parts_before: int = 0
    parts_after: int = 0


class OutlinePageOut(Wire):
    """The bid's latest outline in full: what the outline page draws."""

    id: str
    about: str
    created: str
    version: int  # the record version it is shown as (an older record is shown as the current one; its stored plans are ignored)
    stale: bool  # the bid's items, their places, its parts or the due date changed since it was made
    editable: str  # empty when it can be changed in words; else why not and what to do instead
    answerable: bool  # its questions can be answered (it is up to date and was made with answers)
    due: OutlineDueView | None
    parts: list[OutlinePartPageView]  # in the order of the response
    groups: list[OutlineGroupView]  # the volumes, in order
    whole: list[OutlineItemView]  # what applies to the whole response
    whole_criteria: list[OutlineItemView]  # the evaluation statements that score the whole response
    sending: list[OutlineItemView]  # packaging and sending
    left_out: list[OutlineItemView]
    no_response: list[OutlineItemView]  # needs no response, for the team to check
    not_criteria: list[OutlineItemView]  # evaluation statements found not to score anything
    not_placed: list[OutlineItemView]
    questions: list[OutlineQuestionView]  # the open ones
    answers: list[OutlineAnswerView]
    conflicts: list[OutlineConflictView]  # in the order the bid lists its conflicts
    instructions: list[OutlineInstructionView]  # every one given in this outline's chain, withdrawn ones too
    counts: OutlineCountsView
    owners: OutlineOwnersView = OutlineOwnersView()
    planning: OutlinePlanningCountsView
    repair: OutlineRepairView = OutlineRepairView()


class OutlineOut(Wire):
    """A response outline the chat built, as stored: what an `[[outline:ID]]` line of an answer shows."""

    id: str
    about: str
    created: str
    latest: bool  # it is the bid's latest outline (the one the outline page shows)
    parts: list[OutlinePartView]
    questions: list[OutlineQuestionView]  # the open ones
    answers: list[OutlineAnswerView]  # the questions the customer answered on the way to this outline, then those of it answered with no change
    answerable: bool  # this is the bid's latest outline and one of its questions can be answered
    conflicts: list[OutlineConflictView]  # in the order the bid lists its conflicts
    instructions: list[OutlineInstructionView]
    counts: OutlineCountsView
    owners: OutlineOwnersView = OutlineOwnersView()
    changes: int  # edits the repair made
    faults: int  # steps that failed


class ValueNowView(Wire):
    """The current value of a fact's key, when it is no longer the value the fact states (DECISIONS 8.3)."""

    key: str
    value: str
    status: str  # decided (set by a person or the chat), auto_resolved, needs_review, under_review, ... (never several: no current value)


class RelationEndView(Wire):
    doc_id: str
    unit: str
    fact_id: str  # "" when no fact stands on the unit


class RelationView(Open):
    """A link between two statements, recorded on the facts at both ends (`bid/ladder.py`)."""

    id: str
    kind: str  # REPLACES, REMOVES, ADDS, CLARIFIES, CONFIRMS, DISAGREES
    from_: RelationEndView = Field(alias="from")
    to: RelationEndView
    rejected: bool = False
    sparse = frozenset({"rejected"})


class FactOriginalView(Wire):
    """What an edited fact said before: only the fields that changed."""

    text: str | None = None
    category: str | None = None
    flags: list[str] | None = None
    note: str | None = None
    sparse = EVERY_DEFAULTED


class FactResolutionView(Wire):
    """The answer that settled a contradiction inside one document, on the fact it chose."""

    conflict_id: str
    label: str
    text: str
    at: str


class FactView(Open):
    fact_id: str
    category: str
    text: str
    status: str = "valid"
    flags: list[str] = []
    note: str = ""
    citations: list[CitationView] = []
    doc_id: str = ""
    doc_no: int = 0
    level: int | None = None
    key: str | None = None
    value: str | None = None
    value_now: ValueNowView | None = None  # set only when the key's current value is not this fact's own
    group_id: str = ""
    group_kind: str = ""
    group_title: str = ""
    deleted: bool = False
    edited: bool = False
    origin: str = ""
    post_award: bool = False
    affects_bid: bool = False
    split: bool = False
    relations: list[RelationView] = []  # the links of the statements at both ends; sent once a relation touches the fact
    votes: list[str] = []
    agreement: str = ""
    playbook: str = ""
    conflicts: list[str] = []
    problems: list[str] = []
    replaced_by: str = ""  # the fact that replaced it, "" when it was removed or nothing replaced it
    stale: str = ""
    original: FactOriginalView | None = None  # the extraction's fields an edit changed; null for a fact nobody edited
    resolution: FactResolutionView | None = None
    sparse = frozenset({"relations", "votes", "agreement", "playbook", "conflicts", "problems", "replaced_by", "stale",
                        "original", "resolution"})


class CheckedFactView(FactView):
    """A fact that was added or edited, with what the consistency check found about it."""

    check: Blob | None = None


class ItemView(Wire):
    kind: str
    title: str
    facts: list[FactView]


class FactDocument(Wire):
    no: int
    doc_id: str
    label: str
    file_name: str
    playbook: str
    level: str
    visibility: str
    issue_date: str | None
    issue_number: int | None
    has_pdf: bool


class FactList(Wire):
    total: int
    offset: int
    limit: int
    by_category: dict[str, int]
    items: list[ItemView]
    documents: list[FactDocument]
    pages: int


class OptionView(Open):
    label: str
    text: str = ""
    changes: list[Blob] = []
    question: bool = False
    effect: str = ""  # what choosing it changes, in words

    @model_validator(mode="before")
    @classmethod
    def _word_effect(cls, data: object) -> object:
        return {**data, "effect": words.option_effect(data)} if isinstance(data, dict) else data


class VoiceView(Wire):
    """Who said one fact of a conflict: `said` is the sentence to show, "" for a buyer document."""

    fact_id: str
    doc_no: int
    doc_label: str
    level: int
    speaker: str
    side: str
    said: str


class ClashView(Wire):
    """Two options of a conflict that cannot be picked together: their indexes (`a` < `b`), the rule (`ledger.clash`) and why."""

    a: int
    b: int
    why: str  # ask, source, keep or same
    reason: str


class ClashRefusal(Wire):
    """The body of a 409 from the answer route: the sentence and the clashing pairs; nothing was written."""

    detail: str
    clashes: list[ClashView]


class ConflictSourceView(Wire):
    """One fact of a conflict as the card shows it: the document, the page, the quoted text and who said it."""

    fact_id: str
    doc_no: int
    doc_label: str
    page: str  # the page as the document numbers it, "" when the fact has no citation
    section: str  # the section heading of the fact's first citation, "" when unknown
    text: str
    said: str  # "" for a buyer document (DECISIONS 14.8)


class ConflictPlaceView(Wire):
    """One place of the document that states a side of a contradiction: where it is and its words."""

    doc_label: str
    section: str
    page: str  # as the document numbers it
    text: str
    unit_id: str


class ConflictSideView(Wire):
    """One position a document takes against itself: its words and the places that state it."""

    text: str
    places: list[ConflictPlaceView]


class ConflictRunEntryView(Wire):
    """One entry a conflict-decision run wrote, in words."""

    id: str
    line: str


class ConflictRunView(Wire):
    """The run that applies a customer's answer to a conflict (the agent that tidies other facts after a pick or own words)."""

    run_id: str
    conflict_id: str
    status: Literal["queued", "running", "applied", "not_applied", "failed", "cancelled"]
    steps: list[str]  # the tool steps so far, in words
    entries: list[ConflictRunEntryView]  # what it wrote so far; taking the answer back takes them back
    closing: str  # the last line of its reply: APPLIED or NOT APPLIED: <reason>
    reason: str  # why it was NOT APPLIED
    error: str  # why it failed
    cost: float
    queued_at: str
    started_at: str
    finished_at: str


class ConflictCardView(Wire):
    """An Overview card rewritten (or being rewritten) after the conflict's answer."""

    id: str
    title: str
    state: Literal["queued", "running", "done", "failed"]


class ConflictAnswerView(Open):
    """An answer to a conflict: the option picked (none for the customer's own words), its label, the words and when."""

    option: int | None
    options: list[int] = []  # every option picked, when more than one
    label: str
    text: str
    at: str
    dismissed: bool = False  # the answer "Not a real conflict": no option, no changes
    acting_as: str = ""  # the role the person said they were acting as when they answered
    sparse = frozenset({"options", "dismissed", "acting_as"})


class PolicyStatusView(Wire):
    stale: bool  # the company rules on now differ from the ones the bid was last checked against


class ConflictRuleView(Wire):
    """The company rule a conflict of origin `policy` is about, as it was when the build made the conflict."""

    id: str
    name: str
    words: str
    approver: str
    no_exceptions: bool


class SuggestionView(Wire):
    """One answer the model suggests for a conflict: the answer in plain words and one sentence on what it rests on."""

    label: str
    why: str


class ConflictView(Open):
    id: str
    origin: str  # check, xref, relate, ladder, pair, key, consistency, raised, team (a document against a team correction), policy (a company rule)
    kind: str
    title: str
    description: str = ""
    fact_ids: list[str]
    options: list[OptionView]
    status: str
    resolution: ConflictAnswerView | None = None
    meaning: str = ""  # what a conflict of this origin is, in one line
    voices: list[VoiceView] = []  # one for each fact, filled by the route (the ledger's `voices`)
    question: str = ""  # what a card asks, worded from the origin
    sources: list[ConflictSourceView] = []  # one for each fact still in the bid, in the conflict's order
    sides: list[ConflictSideView] = []  # a contradiction inside a document: each position and the places that state it; empty otherwise
    clashes: list[ClashView] = []  # every pair of options that cannot be picked together, so the card knows before sending
    exclusive: list[int] = []  # the options that stand alone ("Ask the buyer")
    rule: ConflictRuleView | None = None  # the company rule of a `policy` conflict; left out for every other origin
    asked: ConflictAnswerView | None = None  # the answer "Ask the buyer": label, text, at. The conflict stays open
    picks: list[int] = []  # the options the latest answer picked (the resolution's, or the asked one's)
    run: ConflictRunView | None = None  # the run of the answer in force; none for an answer that needed none, or one taken back
    cards: list[ConflictCardView] = []  # the Overview cards re-run for the latest answer (queued, running or done), by card order
    suggestions: list[SuggestionView] = []  # answers the model suggests, made for what the conflict says now; empty for a company-rule conflict or none made yet

    @model_validator(mode="before")
    @classmethod
    def _word_meaning(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        origin = str(data.get("origin", ""))
        return {**data, "meaning": words.origin_meaning(origin), "question": words.origin_question(origin)}

    sparse = frozenset({"rule"})


class SourceView(Wire):
    fact_id: str
    text: str
    doc_no: int
    doc_id: str
    level: int


class EarlierView(Open):
    """A value the key had before (DECISIONS 7.5): who set it, when and why ("" when it came from the documents), and the
    document whose choice retired it when it was the team's ("" otherwise)."""

    value: str
    replaced_at: str = ""
    status: str = ""
    entry_id: str | None = None
    source: str = ""  # ui, chat, or "" from the documents
    at: str = ""
    reason: str = ""
    retired_by: str = ""


class OtherValueView(Open):
    """A value of the key that does not stand, with the facts that state it and why it does not."""

    value: str
    why: str  # outranked, open, placeholder, listed or "several in one document"
    fact_ids: list[str]


class ValueView(Open):
    key: str
    thing: str
    attribute: str
    value: str  # "" when status is several
    status: str  # "", auto_resolved, needs_review, tentative, several, decided, under_review
    reason: str
    fact_ids: list[str]
    sources: list[SourceView]
    other: list[OtherValueView]
    earlier: list[EarlierView]
    entry_id: str | None
    review: str | None = None  # under_review: the open team conflict that weighs a document against the team's value
    conflict: ConflictView | None


class ValuesView(Wire):
    values: list[ValueView]


class PickEffectsView(Open):
    """One option an answer picked, with what picking it changed."""

    label: str
    effects: list[str]


class ChangeView(Open):
    id: str
    op: str  # a log op (edit, set_value, resolve, retire, ...), or "document": `fields` is then what it changed, `corrections` too
    at: str = ""
    source: str = ""
    reason: str = ""
    fact_id: str | None = None
    fields: Blob = {}
    undone: bool = False
    undoable: bool = False  # Undo is offered (the ledger would take it): a live entry; never a document's row or the due row
    fact_text: str | None = None
    before: Blob | None = None  # an edit's fields as they were; a set value's value
    conflict_title: str | None = None  # on a change of a conflict
    choice: str = ""  # on an answer: what was chosen
    picks: list[PickEffectsView] = []  # on an answer: each option picked and what it changed
    effects: list[str] = []  # on an answer: what all the picks changed, in order
    description: str = ""
    fact_page: str = ""
    undone_at: str = ""
    undone_source: str = ""
    value_name: str = ""  # on a set value: "Contract: Term"
    sparse = frozenset({"before", "conflict_title", "choice", "picks", "effects", "description", "fact_page", "undone_at",
                        "undone_source", "value_name"})


class TimelineRowView(Wire):
    fact_id: str
    date: str
    end: str = ""  # the last day of a span, YYYY-MM-DD; empty for a single day
    label: str
    time: str
    text: str
    stated_label: str
    page: str
    replaced: bool
    doc_no: int
    internal: bool


class TimelineView(Wire):
    rows: list[TimelineRowView]


class StepView(Wire):
    doc_no: int
    step: str
    status: str
    detail: str


class JobView(Wire):
    status: str
    seconds: float
    result: str | None
    run: str | None
    error: str | None
    steps: list[StepView]


class JobStarted(Wire):
    job_id: str


class EstimateView(Wire):
    model: str
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    dollars: float | None


class PlanView(Wire):
    documents: list[Blob]
    skipped: list[Blob]
    relate_again: list[int]
    total_calls: int
    estimate: EstimateView


class RelationDone(Wire):
    ok: bool = True
    relation_id: str | None = None
    group_id: str | None = None
    facts: list[FactView]


class CountsView(Wire):
    needs_review: int
    conflicts: int
    risk: int
    mandatory: int
    unclear: int


class OverviewView(Wire):
    counts: CountsView
    by_category: dict[str, int]


class NotMadeView(Wire):
    """A change the plan listed that the chat did not make: the ID and what it is (a fact's text, a conflict's title)."""

    id: str
    label: str


class ReportView(Wire):
    """What the chat changed in this reply (the Changes page's rows) and what its plan listed but did not change."""

    changed: list[ChangeView]
    not_made: list[NotMadeView]


class AskOptionView(Wire):
    id: str  # a value key, or a fact ID, as the card's `kind` says
    label: str  # written by code from the stored value or fact
    detail: str = ""


class AskView(Wire):
    """The card a reply ends with: a question and one button for each option; the interface adds "None of these"."""

    ask_id: str
    question: str
    kind: Literal["value", "fact"]
    options: list[AskOptionView]


class ToolStepView(Open):
    """A tool the reply ran: its name, the line shown for it, whether it worked, and what it was given and returned."""

    name: str
    label: str
    ok: bool
    args: Blob | None = None
    summary: str | None = None
    sparse = EVERY_DEFAULTED


class PlanStepView(Wire):
    step: str
    done: bool


class PlanChangeView(Open):
    op: str  # edit, delete, resolve or matrix
    id: str  # the fact ID, the conflict ID for resolve, the row ID for matrix


class PlanningView(Open):
    """The plan a reply carries (`chat/plan.py` `Route.record`): only what it recorded is sent."""

    status: str = ""
    findings: str = ""
    assumed: str = ""
    steps: list[PlanStepView] = []
    changes: list[PlanChangeView] = []
    sparse = EVERY_DEFAULTED


class ChatMessageView(Open):
    role: str
    text: str = ""
    report: ReportView | None = None
    ask: AskView | None = None
    id: str = ""
    at: str = ""
    tools: list[ToolStepView] = []
    conflict_ids: list[str] = []
    planning: PlanningView | None = None
    sparse = frozenset({"id", "at", "tools", "conflict_ids", "planning"})


class HomeMessageView(ChatMessageView):
    """A message of the Bids-page chat: the bids it was asked about (their IDs) are kept with it."""

    context: list[str] = []


class TotalsView(Open):
    """What a session's turns used, summed: the counts and seconds the turns logged (a total no turn logged is left out)."""

    llm_calls: Number = 0
    llm_seconds: Number = 0
    tool_calls: Number = 0
    seconds: Number = 0
    sparse = EVERY_DEFAULTED


class SessionRowView(Wire):
    """One chat session as the list shows it."""

    session_id: str
    started: str
    run: str
    turns: int
    totals: TotalsView
    faults: dict[str, int]  # how many faults of each kind the session's turns logged (`chat/faults.py`)
    current: bool


class SessionDetail(Wire):
    session: Blob | None
    events: list[Blob]


class TimingGroup(Wire):
    """One stage of a chat's time (`chat/timing.py`): its plain label and what it is, and what it took."""

    group: str
    label: str
    about: str
    calls: int
    seconds: float
    share: float | None  # of the turns' seconds; None with no time, and for `parallel` groups
    usd: float
    parallel: bool  # calls made inside a tool, often at the same time: `seconds` adds them up and is already inside the tools' time


class RefusedCount(Wire):
    reason: str
    count: int


class StepLabel(Wire):
    seq: int
    label: str


class TurnTiming(Wire):
    turn_id: str
    seconds: float
    first_words_at: float | None  # None when the turn has no compose call
    groups: list[TimingGroup]
    steps: list[StepLabel]  # the plain name of each model call of the turn, by its `seq`


class ChatTiming(Wire):
    """Where a chat's seconds and dollars went, by stage: the bid's sessions combined, or one session with its turns."""

    conversations: int
    turns: int
    seconds: float
    usd: float
    groups: list[TimingGroup]
    from_lookups: int
    drafts: int
    tick_only: int
    refused: list[RefusedCount]
    per_turn: list[TurnTiming]  # empty unless one session was asked for


class SessionsDeleted(Wire):
    ok: bool
    deleted: list[str]
    chat_cleared: bool


class DevDocumentRow(Wire):
    """What one document's reading used: its calls and tokens, and what they cost at the model's price."""

    no: int
    doc_id: str
    calls: int
    input_tokens: Number
    output_tokens: Number
    cost_usd: Number | None  # None when the model has no known price
    report: Blob  # the reading's own report


class DevCardRow(Wire):
    """An Overview card's last run."""

    card: str
    written_at: str
    reason: str
    cost_usd: Number
    error: str


class DevReport(Wire):
    build: Blob | None
    documents: list[DevDocumentRow]
    cards: list[DevCardRow]
    cards_cost_usd: float
    model: str  # the model each document's calls are priced at
    problems: list[str]  # what is wrong on disk that a developer should look at: damaged lines of the change log


# --- the compliance matrix --------------------------------------------------------------------------


class MatrixDraftIn(Wire):
    fresh: bool = False  # ask every step again, dropping the stored answers


class MatrixDecisionIn(Wire):
    what: Literal["block", "row", "exclude", "include", "answer"]
    key: str  # the block or row
    targets: list[str] | None = None
    answer: Literal["comply", "partial", "exception", "roadmap", ""] | None = None
    comment: str | None = None


class MatrixPlaceView(Wire):
    targets: list[str]
    status: str  # confirmed, cited, suggested, or "" (none yet)
    cite: str = ""  # "d<no>:<unit>"


class MatrixPartView(Wire):
    key: str
    volume: str
    label: str
    title: str
    limit: str
    doc_no: int
    cite: str
    criteria: list[str]
    problems: list[str]


class MatrixBlockView(Wire):
    key: str
    doc_no: int
    label: str
    kind: str
    start: str
    units: int
    problems: list[str]
    place: MatrixPlaceView
    rows: int
    yields: bool


class MatrixRowView(Wire):
    key: str
    block: str
    doc_no: int
    ref: str
    text: str
    source: str  # the buyer's words: the unit the row comes from
    units: list[str]
    priority: str
    origin: str
    terms: list[str]
    page: int
    place: MatrixPlaceView
    answer: str
    comment: str


class MatrixDocView(Wire):
    no: int
    label: str
    status: str
    error: str
    problems: list[str]


class MatrixView(Wire):
    docs: list[MatrixDocView]
    parts: list[MatrixPartView]
    places: dict[str, str]  # every place a row can go, in words
    blocks: list[MatrixBlockView]
    rows: list[MatrixRowView]
    outside: list[MatrixRowView]
    unplaced: list[MatrixRowView]
    excluded: list[MatrixRowView]
    lost: list[Blob]
    calls: int  # at most this many model calls to draft what is missing (0: nothing)
    redo_calls: int  # at most this many to draft everything again
    problems: list[str]
    documents: list[FactDocument]


class RuleIn(Wire):
    """A company rule as the Company rules page sends it: the words, who approves an exception (or `no_exceptions`), on or off."""

    name: str
    words: str
    approver: str = ""
    no_exceptions: StrictBool = False
    on: StrictBool = True


class RuleView(Wire):
    id: str
    name: str
    words: str
    approver: str
    no_exceptions: bool
    on: bool
    edited_at: str


class ApproverView(Wire):
    role: str
    rules: int


class RulesView(Wire):
    rules: list[RuleView]
    approvers: list[ApproverView]
    changed_at: str


class ApprovalView(Wire):
    """A company-rule conflict waiting for a role to answer it, with the bid it is in."""

    bid_id: str
    bid_name: str
    conflict: ConflictView
