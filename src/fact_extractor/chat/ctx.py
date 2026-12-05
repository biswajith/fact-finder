"""What one turn's tools share: the ledger and the summaries, what the turn has sent, and where the plan stands."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..ledger import Checker, Ledger
from ..summaries import SummaryService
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
    answer_only: bool = False  # propose_plan said the message only asks for information and the lookups hold the answer


@dataclass
class Ctx:
    ledger: Ledger
    summaries: SummaryService
    conflict_ids: list[str] = field(default_factory=list)  # conflicts raised this turn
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
