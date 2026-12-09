"""The wire models: every request and response body of the API, in one place. `openapi.json` (and so the frontend's
generated types) comes from these.

A request model refuses fields it does not know. A response model that describes a stored record (a fact, a conflict, a
change) names the fields the pages read and lets the rest through: the pipeline may add a field without the API changing.
`Blob` is a JSON object whose content the API passes on without describing it.
"""

from __future__ import annotations

import builtins
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool, model_validator

from ..domain import words
from ..domain.records import Rec

Blob = dict[str, object]


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Open(Wire):
    """A stored record: the named fields are the contract, any other field is passed through."""

    model_config = ConfigDict(extra="allow")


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
    """An answer to a conflict: the options picked (several that do not clash; "Ask the buyer" alone), and/or own words."""

    options: list[int] = []
    text: str | None = None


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


class GenerateIn(Wire):
    sections: list[str] | None = None


class ChoiceIn(Wire):
    """A click on a button of the chat's own card: the question (`ask_id`) and the option's `id` (a value key or a fact ID)."""

    ask_id: str
    option: str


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


class ChatIn(Wire):
    message: str
    choice: ChoiceIn | None = None
    outline_choice: OutlineChoiceIn | None = None  # not together with `choice`
    conflict_choice: ConflictChoiceIn | None = None  # not together with the others


class HomeChatIn(Wire):
    """A message to the Bids-page chat: the bids it is about (at most five) are the context; none is a question about all of them."""

    message: str
    context: list[str] = []


# --- responses --------------------------------------------------------------------------------------


class Ok(Wire):
    ok: bool = True


class StatusView(Wire):
    model: str
    has_key: bool
    runs_folder: str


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
    guidance: list[str]  # the keys of the parts whose plan follows it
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
    say: str  # what the part's plan says to write for it; empty outside a part or with no plan
    nothing_to_write: bool  # the part's plan says nothing is to be written for it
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
    plan: OutlinePlanView | None
    plan_faults: list[str]  # the checks its plan failed
    guidance: list[OutlineGuidanceView]  # the customer's instructions for it, in their words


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
    version: int  # 1: made before evaluation statements, mentions and purposes were kept; they read as empty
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
    changes: int  # edits the repair made
    faults: int  # steps that failed


class ValueNowView(Wire):
    """The current value of a fact's key, when it is no longer the value the fact states (DECISIONS 8.3)."""

    key: str
    value: str
    status: str  # decided (set by a person or the chat), auto_resolved, needs_review, under_review, ... (never several: no current value)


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
    text: str
    said: str  # "" for a buyer document (DECISIONS 14.8)


class ConflictView(Open):
    id: str
    origin: str  # check, xref, relate, ladder, pair, key, consistency, raised, team (a document against a team correction)
    kind: str
    title: str
    description: str = ""
    fact_ids: list[str]
    options: list[OptionView]
    status: str
    resolution: Blob | None = None
    meaning: str = ""  # what a conflict of this origin is, in one line
    voices: list[VoiceView] = []  # one for each fact, filled by the route (the ledger's `voices`)
    question: str = ""  # what a card asks, worded from the origin
    sources: list[ConflictSourceView] = []  # one for each fact still in the bid, in the conflict's order
    clashes: list[ClashView] = []  # every pair of options that cannot be picked together, so the card knows before sending
    exclusive: list[int] = []  # the options that stand alone ("Ask the buyer")
    asked: Blob | None = None  # the answer "Ask the buyer": label, text, at. The conflict stays open
    picks: list[int] = []  # the options the latest answer picked (the resolution's, or the asked one's)

    @model_validator(mode="before")
    @classmethod
    def _word_meaning(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        origin = str(data.get("origin", ""))
        return {**data, "meaning": words.origin_meaning(origin), "question": words.origin_question(origin)}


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


class ValueView(Open):
    key: str
    thing: str
    attribute: str
    value: str  # "" when status is several
    status: str  # "", auto_resolved, needs_review, tentative, several, decided, under_review
    reason: str
    fact_ids: list[str]
    sources: list[SourceView]
    other: list[Blob]
    earlier: list[EarlierView]
    entry_id: str | None
    review: str | None = None  # under_review: the open team conflict that weighs a document against the team's value
    conflict: ConflictView | None


class ValuesView(Wire):
    values: list[ValueView]


class ChangeView(Open):
    id: str
    op: str  # a log op (edit, set_value, resolve, retire, ...), or "document": `fields` is then what it changed, `corrections` too
    at: str = ""
    source: str = ""
    reason: str = ""
    fact_id: str | None = None
    fields: Blob = {}
    undone: bool = False
    fact_text: str | None = None


class SummariesView(Wire):
    sections: list[Blob]  # each section's `rows` are {row, text, page, fact_ids, changes: [CitedChangeView], checked, ...}
    updating: bool


class TimelineView(Wire):
    rows: list[Blob]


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


class ChatMessageView(Open):
    role: str
    text: str = ""
    report: ReportView | None = None
    ask: AskView | None = None


class HomeMessageView(ChatMessageView):
    """A message of the Bids-page chat: the bids it was asked about (their IDs) are kept with it."""

    context: list[str] = []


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
    share: float | None  # of the turns' seconds (calls run in parallel can add up to more than all of it); None with no time
    usd: float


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


class DevReport(Wire):
    build: Blob | None
    documents: list[Blob]
    summaries: list[Blob]
    summaries_cost_usd: float
    cards: list[Blob]  # each Overview card's last run: card, when, why, cost in dollars, error
    cards_cost_usd: float
    model: str  # the model each document's calls are priced at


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


# --- the Overview's widgets (docs/overview-widgets-proposal.md) -------------------------------------


class WidgetScope(Wire):
    """Which facts a widget is written from. Kept so it runs on any bid; the page shows the facts it selects, not this."""

    codes: list[str] = []
    flags: list[str] = []  # a fact must have one of these: post-award, mandatory, desirable, risk, unclear, tentative
    words: list[str] = []
    skip_levels: list[int] = []  # sources left out: 1 the RFP and addenda, 2 the call, 3 the team, 4 our notes
    without: list[str] = []
    playbooks: list[str] = []  # document types: a fact must come from a document of one of these (empty: any)
    fact_ids: list[str] = []  # a pinned widget: exactly these facts, on this bid only


class WidgetSource(Wire):
    level: int
    label: str  # "the RFP and addenda", "the call", "the team", "our notes"
    count: int


class WidgetSample(Wire):
    fact_id: str
    text: str
    level: int


class WidgetPreview(Wire):
    """The facts a scope selects on this bid: how many, from where, and the first few."""

    count: int
    sources: list[WidgetSource]
    samples: list[WidgetSample]


class WidgetFields(Wire):
    title: str
    about: str  # what the widget should show: the task the writer is given
    scope: WidgetScope
    refresh: Literal["on_open", "by_hand"] = "on_open"
    shape: Literal["writeup", "table"] = "writeup"
    columns: list[str] = []  # a table's, 2 to 5
    tried: str = ""  # a trial write-up of these fields (widgets/try): kept as written if they and the facts are unchanged


class WidgetIn(WidgetFields):
    library: bool = False  # in the library for every bid (and shown on this one), or this bid's own


class WidgetProposeIn(Wire):
    description: str


class WidgetRefineIn(Wire):
    about: str
    scope: WidgetScope
    said: str  # the reader's correction, in words
    shape: Literal["writeup", "table"] = "writeup"
    columns: list[str] = []


class WidgetTryIn(Wire):
    about: str
    scope: WidgetScope
    shape: Literal["writeup", "table"] = "writeup"
    columns: list[str] = []


class WidgetTried(Wire):
    writeup_id: str = ""  # the trial write-up, stored with the chat's write-ups
    table_id: str = ""  # or the trial table


class WidgetPreviewIn(Wire):
    scope: WidgetScope


class WidgetPinIn(Wire):
    """A write-up, a chart or a table the chat stored, to pin to the Overview: name one."""

    writeup_id: str = ""
    chart_id: str = ""
    table_id: str = ""


class WidgetProposal(Wire):
    title: str
    about: str
    scope: WidgetScope
    shape: Literal["writeup", "table"]
    columns: list[str]
    preview: WidgetPreview


class WidgetChange(Wire):
    """The facts a correction dropped and added: the first few of each, and how many."""

    dropped: list[WidgetSample]
    dropped_count: int
    added: list[WidgetSample]
    added_count: int


class WidgetRefined(Wire):
    scope: WidgetScope
    shape: Literal["writeup", "table"]
    columns: list[str]
    did: str  # what changed, for the reader
    preview: WidgetPreview
    change: WidgetChange


class WidgetChangesView(Wire):
    """What a "changes" widget shows: the documents read, the values they moved and the ones they kept."""

    documents: int
    moved: int
    kept: int


class WidgetView(Wire):
    """A widget on this bid: its definition, and what was written for it."""

    id: str
    title: str
    about: str
    scope: WidgetScope
    shape: Literal["writeup", "table", "chart", "changes"]
    columns: list[str] = []  # a table's
    refresh: Literal["on_open", "by_hand"]
    origin: Literal["bid", "library"]
    version: int
    made: str
    created: str
    pinned_from: str = ""  # the write-up, chart or table of the chat it was pinned from
    writeup_id: str  # what was written, empty until it is
    table_id: str = ""  # or the table written
    chart_id: str  # a pinned chart
    generated_at: str
    stale: bool  # its facts or its definition changed after it was written
    writing: bool
    error: str | None
    fact_count: int
    sources: list[WidgetSource]
    planned: str = ""  # the document-type card kind the Overview planner added it for; empty when it was not planned
    changes: WidgetChangesView | None = None  # the shape "changes"


class WidgetsView(Wire):
    widgets: list[WidgetView]


class LibraryWidgetView(Wire):
    """A library widget, with the facts it would use on this bid."""

    id: str
    title: str
    about: str
    shape: Literal["writeup", "table", "chart"]
    columns: list[str] = []
    refresh: Literal["on_open", "by_hand"]
    made: str
    version: int
    shown: bool  # this bid already shows it
    preview: WidgetPreview


class LibraryView(Wire):
    widgets: list[LibraryWidgetView]
