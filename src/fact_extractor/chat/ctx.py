"""What one turn's tools share: the ledger and the model holder, what the turn has sent, and where the plan stands."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..domain.records import Rec
from ..ledger import Checker, Ledger
from ..llm import LLMClient
from .contents import Places
from .holder import CardQueue, ModelHolder
from .log import TurnLog
from .plan import Change, Step
from .vectors import Vectors


@dataclass
class Proposal:
    """What `propose_plan` (or a plan written as text) gave: the steps, or a question instead of steps."""

    steps: list[str] = field(default_factory=list)
    findings: str = ""
    changes: list[Change] = field(default_factory=list)
    assumed: str = ""
    question: str = ""
    kind: str = ""  # what propose_plan said the customer's message is (`plan.KINDS`); "" for a plan written as text
    answer_only: bool = False  # propose_plan said the message only asks for information and the lookups hold the answer


@dataclass
class Ctx:
    ledger: Ledger
    holder: ModelHolder
    conflict_ids: list[str] = field(default_factory=list)  # conflicts raised this turn, and open ones a read showed (the reply carries them as cards)
    plan: list[Step] | None = None  # the plan being carried out
    sent: set[str] = field(default_factory=set)  # fact and unit IDs search already returned in full this turn
    checker: Checker | None = None  # checks added facts against existing ones
    tlog: TurnLog | None = None
    tools_run: int = 0  # tool calls this turn, failed ones too (a failure shows a step is wrong), other than update_plan and propose_plan
    exploring: bool = False  # before the plan: only tools that read work
    proposing: bool = False  # the last round before the plan: only propose_plan works
    proposed: Proposal | None = None  # the plan propose_plan gave
    said: str = ""  # the customer's recent messages, this one included: what set_value checks a key against
    plan_changes: set[str] = field(default_factory=set)  # fact and conflict IDs the running plan lists as changed; any other change is refused
    conflict_warned: set[str] = field(default_factory=set)  # facts in an open conflict the agent was told about once
    replans: int = 0  # times the running plan was proposed again this turn
    replanned: bool = False  # propose_plan just replaced the running plan: the loop decides whether it waits
    log_start: int = 0  # entries in the correction log when the turn began: the ones after it are this turn's changes
    unmade_sent: bool = False  # the model was sent back once for an answer that left listed changes unmade
    vectors: Vectors | None = None  # the search by meaning; None: search by words only
    acting_as: str = ""  # the role the customer picked under "Acting as"; "" when none
    ambiguous_keys: list[str] = field(default_factory=list)  # the keys the latest set_value refusal as Ambiguous listed: ask_customer must give all
    chosen: set[str] = field(default_factory=set)  # value keys the customer picked on a card last turn: named, so set_value does not refuse them
    rule_asks: dict[str, str] = field(default_factory=dict)  # value keys and fact IDs a change was refused for (subject of an open company-rule conflict) -> that conflict: the turn ends with a card asking which the customer means
    own_picked: set[str] = field(default_factory=set)  # those the customer picked as the bid's own, on that card last turn: a change to them is not refused
    named_conflict: str = ""  # the conflict a conflict card's click or words are about: resolving it is named by the customer (`plan.why_ask`)
    asked: Rec | None = None  # the card the turn ends with (ask_customer, or the safety net): ask_id, question, kind, options
    places: Places = field(default_factory=Places)  # where the bid's list items and table rows are, built once a turn (chat/contents.py)
    overview_read: dict[str, str] | None = None  # the prompt of each written card get_overview returned this turn (card id -> prompt); None: it was not called
    sections_read: set[str] = field(default_factory=set)  # sections a search read whole this turn (its `section`, lower case): propose_plan with found false needs one
    other_calls: int = 0  # calls in the round being run other than ask_customer: it must be called alone
    progress: Callable[[str], None] | None = None  # a long tool says what it is doing; None when nothing shows it (set only while a tool runs)
    cards: CardQueue | None = None  # the card runner: the Overview's cards can be written from here; None: they can be read, not written
    reading: bool = False  # the bid's documents are being read now (get_bid says so; the files do not)
    offered: frozenset[str] | None = None  # a headless turn: the only tools that run (`guards.check_offered`); None: every tool, as in the chat
    guard: Callable[[str, Rec], None] | None = None  # a headless turn's own check of a call (raises ToolError); runs after the arguments parse
    stored_before: set[str] = field(default_factory=set)  # the outlines, tables, calendars and charts the bid had when the turn began
    outline_edits: list[Rec] = field(default_factory=list)  # what each outline edit of this turn said it did (`edited_of`), for the faults
    small: Callable[[], LLMClient | None] | None = None  # the small model of the company-rules check, None when no key is set; None here: there is none
    build: Callable[[Rec], None] | None = None  # the outline tools show the outline as it is built (`outline/building.py`); set like progress
