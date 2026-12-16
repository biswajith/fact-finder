"""Chat planning: every customer message gets a plan, and a judge sorts the reply to a plan that waits.

The model first looks up what the plan depends on, with the tools that only read, then proposes the steps with a `propose_plan`
tool call, with a few lines of what it found, the changes it will make (the facts it will edit or delete and the conflicts it
will resolve) and what it assumed. The loop then carries the steps out with an `update_plan` tool to tick steps off or revise
the rest. While the plan runs, a change it did not list is refused.

Whether the agent stops for a yes is decided from the list of changes and the kind of message the planner says it is, by
`Planning.why_ask`: "never" shows the plan and carries it out, "always" stops on every plan, and "risky" (the default) stops only
when the plan would change a record of what someone said (a fact from a call or our notes), change the buyer's own text (a fact
from a buyer document), resolve a conflict, or rest on a guess about what was meant; and, unless the customer's words named the
change (kind do or correction, nothing assumed), when it changes more than one fact or matrix row. When the words did name the change,
one record is no reason to wait either (more than one is). A plan of kind file or question that lists no changes never waits for a
guess: the reply says it (`taking_text`). A plan written again after the customer's feedback is judged by the same rules as a new
plan (stage 3b, 2026-12-10): it is carried out in the same turn when nothing makes it wait. When it stops it shows the plan, asks "Shall I go ahead?" and does nothing else in that turn. The customer's next message is
feedback on the plan, and the judge (`judge.py`) sorts it into approve (carry the plan out), revise (write the plan again with
the changes, and ask again only if the new plan would wait), cancel (do nothing) or new_request (forget the plan and handle the message as new). Without a clear
yes nothing runs.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from ..domain.ids import FACT_ID_LOOSE
from ..domain.jsontext import braced_json
from ..domain.records import Rec, flag, recs, strs, text
from ..domain.types import Json
from ..text.templates import fill
from .planprompts import ASK_APPROVAL, ASKED_PROMPT, ASSUMING, TAKING, CONFLICT_PICKED_PROMPT, CONFLICT_TALK_PROMPT, EXECUTE_PROMPT, MAX_STEP_IDS, MAX_STEPS, OUTLINE_PICKED_PROMPT, PICKED_PROMPT, READ_FACTS

VERDICTS = ("approve", "revise", "cancel", "new_request")
AWAITING = "awaiting_approval"
ASKED = "asked"  # the reply is a question to the customer; the next message answers it
MAX_REPLANS = 2  # times a running plan that lists its changes may be proposed again in one turn
ASKS = ("risky", "always", "never")  # when a plan that lists its changes waits for a yes
KINDS = ("question", "do", "correction", "check", "file")  # what the planner says the customer's message is (`propose_plan`'s kind)
NAMED = ("do", "correction")  # the kinds whose words name the change: with nothing assumed they wait only for a record, the buyer's text or a conflict
CHANGE_OPS = ("edit", "delete", "resolve", "matrix", "rules_check")  # the changes a plan must list; adding a fact or raising a conflict needs no entry
RULES_CHECK_ID = "company-rules"  # the id of the `rules_check` change: the one check of the bid against the company rules


@dataclass
class Step:
    step: str
    done: bool = False

    def to_json(self) -> Rec:
        return {"step": self.step, "done": self.done}


@dataclass(frozen=True)
class Change:
    """One change a plan lists. `record` marks a fact that records what someone said or decided; `buyer` a fact of a buyer document."""

    op: str  # edit, delete, resolve, matrix or rules_check
    id: str  # the fact ID, the conflict ID for resolve, the row ID for matrix, RULES_CHECK_ID for rules_check
    record: bool = False
    buyer: bool = False

    def to_json(self) -> Rec:
        return {"op": self.op, "id": self.id, **({"record": True} if self.record else {}), **({"buyer": True} if self.buyer else {})}


def change_ids(changes: Sequence[Change]) -> set[str]:
    """The fact and conflict IDs a plan may change."""
    return {c.id for c in changes}


def why_ask(ask: str, changes: Sequence[Change], assumed: str = "", *, kind: str = "", conflict: str = "") -> str:
    """Why a plan with these listed changes, for a message of this `kind`, waits for the customer under `ask`; "" when it does not.
    "risky" waits for a change to a record of what someone said, for an edit or delete of a fact of a buyer document (one fact is
    enough: the buyer's own text), for a conflict resolved, for a check of the company rules (model calls), for more than one fact or matrix row changed, and for any plan that rests
    on something the agent assumed, even one that only reads: a wrong guess answers or rewrites something the customer did not
    mean, and they should confirm the reading first. Two cases are settled by the planner's `kind` (DECISIONS 9.19, 2026-12-10):
    for kind do or correction with nothing assumed the customer's own words named the change, so the number of facts or matrix rows
    alone does not make it wait, and one record fact edited or deleted does not either (two do); a plan of kind file that lists no
    changes never waits, even with an assumption: a file changes no record, and the customer can ask again; and a plan of kind
    question that lists no changes does not wait for an assumption: it changes nothing, and the reply says the guess (9.56,
    2026-12-10, stage 3b). Any other plan that changes nothing does not wait.
    `conflict`: the conflict the customer's message is about (a conflict card's click or words): resolving that one is named by
    them, so it is no reason to wait; resolving any other conflict still is (DECISIONS 7.40, 2026-12-15)."""
    if ask == "always":
        return "every plan waits"
    if ask != "risky" or (kind == "file" and not changes):
        return ""
    guessed = bool(assumed.strip()) and not (kind == "question" and not changes)
    return "; ".join(_reasons(changes, named=kind in NAMED and not assumed.strip(), assumed=guessed,
                                  conflict=conflict))


def _reasons(changes: Sequence[Change], *, named: bool, assumed: bool, conflict: str = "") -> list[str]:
    """The reasons `why_ask` lists, in order; `named`: the customer's words named the change, so counts alone are no reason;
    `conflict`: the conflict the message is about, whose resolving is no reason."""
    of_facts = [c for c in changes if c.op in ("edit", "delete")]
    facts, rows = len({c.id for c in of_facts}), len({c.id for c in changes if c.op == "matrix"})
    records = len({c.id for c in of_facts if c.record})
    found = [
        (records > 1 or (records == 1 and not named), "it changes a record of what someone said"),
        (any(c.buyer for c in of_facts), "it changes the buyer's own text"),
        (facts > 1 and not named, f"it changes {facts} facts"),
        (any(c.op == "resolve" and not (conflict and c.id == conflict) for c in changes), "it resolves a conflict"),
        (rows > 1 and not named, f"it changes {rows} matrix rows"),
        (any(c.op == "rules_check" for c in changes), "a check of the company rules costs model calls"),
        (assumed, "it rests on a guess about what was meant"),
    ]
    return [why for hit, why in found if hit]


@dataclass
class Route:
    """The plan one message runs under, and where it stands."""

    source: str  # "forced" (a new message), or "plan" (a reply to a plan that was waiting)
    note: str = ""
    steps: list[Step] = field(default_factory=list)
    findings: str = ""  # what the lookups before the plan found, for carrying the plan out
    question: str = ""  # what the lookups showed must be asked instead of planned
    changes: list[Change] = field(default_factory=list)  # the plan's listed changes
    ask_reason: str = ""  # why the plan waits for a yes
    assumed: str = ""  # what the plan takes for granted that the customer did not say
    kind: str = ""  # what the planner says the message is (`KINDS`); "" for a plan written as text, which stays on the plain path
    status: str = ""  # "", AWAITING, ASKED, "approved", "cancelled"
    read: list[str] = field(default_factory=list)  # IDs of the facts planning read in full, for the next message (DECISIONS 9.32)
    feedback: Rec | None = None  # the judge's verdict on the customer's reply to the plan

    def add_note(self, note: str) -> None:
        self.note = f"{self.note}; {note}" if self.note else note

    def record(self) -> Rec:
        """What is stored on the assistant message, so the next turn can find a plan that is waiting for the customer, and so
        runs can be compared later."""
        out: Rec = {"source": self.source}
        for key, value in (("note", self.note), ("findings", self.findings), ("question", self.question),
                           ("ask_reason", self.ask_reason), ("assumed", self.assumed), ("kind", self.kind), ("status", self.status)):
            if value:
                out[key] = value
        if self.read:
            out["read"] = list(self.read)
        if self.steps:
            out["steps"] = [s.to_json() for s in self.steps]
        out["changes"] = [c.to_json() for c in self.changes]
        if self.feedback:
            out["feedback"] = dict(self.feedback)
        return out

    @classmethod
    def from_record(cls, r: Rec) -> Route:
        steps = [Step(text(s, "step"), flag(s, "done")) for s in recs(r, "steps")]
        changes = [Change(text(c, "op"), text(c, "id"), flag(c, "record"), flag(c, "buyer")) for c in recs(r, "changes")]
        return cls("plan", steps=steps, findings=text(r, "findings"), question=text(r, "question"), assumed=text(r, "assumed"),
                   kind=text(r, "kind"), changes=changes, status=text(r, "status"), read=strs(r, "read"))


@dataclass
class Feedback:
    verdict: str  # one of VERDICTS
    source: str  # "judge", or "fallback" when the judge failed or was unsure
    confidence: float | None = None
    note: str = ""
    call: Rec | None = None  # the Decisions call, for the session log
    probabilities: dict[str, float] | None = None

    def record(self) -> Rec:
        out: Rec = {"verdict": self.verdict, "source": self.source}
        if self.confidence is not None:
            out["confidence"] = round(self.confidence, 3)
        if self.probabilities:
            out["probabilities"] = {k: round(v, 3) for k, v in self.probabilities.items()}
        if self.note:
            out["note"] = self.note
        return out


class FeedbackJudge(Protocol):
    async def judge(self, context: str, plan: str, reply: str) -> Feedback:
        """`plan` is the plan the agent showed; `reply` the customer's answer to it."""
        ...


@dataclass
class Planning:
    judge: FeedbackJudge  # sorts the customer's reply to a plan that waits
    ask: str = "risky"  # when a plan waits for a yes: see `why_ask`

    def __post_init__(self) -> None:
        if self.ask not in ASKS:
            raise ValueError(f"unknown ask setting {self.ask!r}; settings: {', '.join(ASKS)}")

    def why_ask(self, changes: Sequence[Change], assumed: str = "", *, kind: str = "", conflict: str = "") -> str:
        """Why a plan that lists these changes, for a message of this kind (about this `conflict`, if a conflict card sent it), waits
        for a yes; "" when it is carried out at once."""
        return why_ask(self.ask, changes, assumed, kind=kind, conflict=conflict)


def pending_plan(messages: Sequence[Rec]) -> Route | None:
    """The plan waiting for the customer: only if the last stored message is the assistant asking."""
    if not messages or messages[-1].get("role") != "assistant":
        return None
    record = messages[-1].get("planning")
    return Route.from_record(record) if isinstance(record, dict) and record.get("status") == AWAITING else None


def asked_route(messages: Sequence[Rec]) -> Route | None:
    """The question the chat put to the customer: only if the last stored message is the assistant asking, with no plan."""
    if not messages or messages[-1].get("role") != "assistant":
        return None
    record = messages[-1].get("planning")
    return Route.from_record(record) if isinstance(record, dict) and record.get("status") == ASKED else None


# --- the steps ------------------------------------------------------------------------------------------


def numbered(steps: Sequence[Step]) -> str:
    return "\n".join(f"{i}. {'[done] ' if s.done else ''}{s.step}" for i, s in enumerate(steps, start=1))


def shown_plan(route: Route) -> str:
    """The plan as the customer and the judge see it."""
    return "Plan:\n" + numbered(route.steps) if route.steps else ""


def taking_text(route: Route) -> str:
    """The line that opens the reply of a plan that rests on a guess and does not wait; "" when it assumed nothing."""
    return TAKING.format(assumed=route.assumed) + "\n\n" if route.assumed else ""


def ask_text(route: Route) -> str:
    """The plan as shown when it waits: its steps, what it assumed (if anything), and the question."""
    parts = [shown_plan(route), ASSUMING.format(assumed=route.assumed) if route.assumed else "", ASK_APPROVAL]
    return "\n\n".join(p for p in parts if p)


def _rows_text(rows: Sequence[Rec]) -> str:
    return json.dumps(list(rows), ensure_ascii=False)


def execute_prompt(steps: Sequence[Step], findings: str = "", facts: Sequence[Rec] = ()) -> str:
    """The plan to carry out, with what the lookups before it found, and the facts they read as they stand now."""
    body = fill(EXECUTE_PROMPT, steps=numbered(steps))
    if findings:
        body += f"\n\nWhat you found while planning:\n{findings}"
    return body + "\n\n" + fill(READ_FACTS, facts=_rows_text(facts)) if facts else body


def asked_prompt(question: str, facts: Sequence[Rec]) -> str:
    """What the answer to the chat's own question is sent: the question, and the facts read before asking."""
    return fill(ASKED_PROMPT, question=question, facts=_rows_text(facts))


def picked_prompt(option: str, label: str) -> str:
    """What the answer is sent when it is a click on a button of the chat's own card: the key or fact ID picked, and its label."""
    return fill(PICKED_PROMPT, option=option, label=label)


def outline_picked_prompt(outline_id: str, question: Rec, option: Rec) -> str:
    """What the answer is sent when it is a click on a button of an outline's open question: which outline, question and option."""
    return fill(OUTLINE_PICKED_PROMPT, outline_id=outline_id, question=text(question, "question"), finding=text(question, "finding"),
                option=text(option, "key"), label=text(option, "text"))


def conflict_picked_prompt(conflict: Rec, picks: Sequence[int], clashes: str, *, words: str | None) -> str:
    """What the answer is sent when it hands over picks of a conflict that clash: the conflict, the options picked, why they clash."""
    options = recs(conflict, "options")
    return fill(CONFLICT_PICKED_PROMPT, title=text(conflict, "title"), conflict_id=text(conflict, "id"), clashes=clashes,
                picked="; ".join(text(options[i], "label") for i in picks), words=f' Their own words: "{words}"' if words else "")


def _where(s: Rec) -> str:
    return ", ".join(x for x in (text(s, "doc_label"), text(s, "section"), f"page {text(s, 'page')}" if text(s, "page") else "") if x)


def _whole(t: str) -> str:
    return " ".join(t.split())


def conflict_talk_prompt(conflict: Rec, brief: Rec, *, suggestions: Sequence[Rec], clicked: int | None) -> str:
    """What the answer is sent when the customer talks about an open conflict: the conflict in full (every source with its document and
    section), the options `resolve_conflict` takes by index, the answers suggested to the customer and which one they clicked, if any."""
    found: list[str] = []
    for s in recs(brief, "sources"):
        said = f" ({text(s, 'said')})" if text(s, "said") else ""
        found.append(f'- [{_where(s)}]{said} "{_whole(text(s, "text"))}"')
    for side in recs(brief, "sides"):
        found.append(f'- position: "{_whole(text(side, "text"))}"')
        found += [f'    stated in [{_where(p)}]: "{_whole(text(p, "text"))}"' for p in recs(side, "places")]
    options = [f"{n}: {text(o, 'label')}" + (f" ({_whole(text(o, 'text'))})" if text(o, "text") else "") for n, o in enumerate(recs(conflict, "options"))]
    shown = [f"{n}. {text(s, 'label')} (why: {text(s, 'why')})" for n, s in enumerate(suggestions, start=1)]
    said_click = f' They clicked the suggested answer {clicked + 1}: "{text(suggestions[clicked], "label")}".' if clicked is not None else ""
    return fill(CONFLICT_TALK_PROMPT, title=text(conflict, "title"), conflict_id=text(conflict, "id"), clicked=said_click,
                question=text(brief, "question"), description=text(brief, "description"),
                sources="\n".join(found) or "(none left in the bid)", options="\n".join(options) or "(none)",
                suggestions="\n".join(shown) or "(none)")


def is_no_revision(steps: Sequence[Step], done: Sequence[int] | None, revise: Sequence[str] | None) -> bool:
    """`revise` is empty, or is the steps not yet done (once `done` is marked) word for word: nothing is reworded."""
    if not revise:
        return True
    marked = {n for n in done or () if 1 <= n <= len(steps)}
    left = [" ".join(s.step.split()) for i, s in enumerate(steps, start=1) if not s.done and i not in marked]
    return [" ".join(r.split()) for r in revise] == left


def update_steps(steps: list[Step], done: Sequence[int] | None, revise: Sequence[str] | None) -> list[Step]:
    """Mark 1-based step numbers done, then replace the steps not yet done with `revise` (if given and not empty)."""
    if done is not None:
        bad = [n for n in done if not 1 <= n <= len(steps)]
        if bad:
            raise ValueError(f"no step {bad[0]}; the plan has {len(steps)} steps")
        for n in done:
            steps[n - 1].done = True
    if not revise:  # models send an empty list meaning "no revision" (seen live 2026-11-24); it must not drop every step left
        return steps
    if not all(s.strip() for s in revise):
        raise ValueError("revise must be a list of step texts")
    kept = [s for s in steps if s.done]
    if len(kept) + len(revise) > MAX_STEPS * 2:
        raise ValueError("the plan is too long")
    steps[:] = kept + [Step(s.strip()) for s in revise]
    return steps


_FACT_ID = re.compile(FACT_ID_LOOSE)
_CONFLICT_REF = re.compile(r"\[\s*([a-z]:[0-9A-Za-z_]+)\s*\]")  # a conflict named as the tools give it: [d:0123456789], [q:f_0123456789]


def _without_conflicts(step: str) -> str:
    """The step with its conflict references taken out, so the fact-ID rules do not read [q:f_...] as a fact."""
    return _CONFLICT_REF.sub(" ", step)
_BRACKETS = re.compile(r"\[([^\[\]]*)\]")
_NUMBERED = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")


_EXTRA_ID = r"(?:\s*(?:,|;|\band\b)\s*)?\[{id}\]"


def trim_step_ids(steps: Sequence[str]) -> tuple[list[str], list[str]]:
    """The steps with at most MAX_STEP_IDS fact IDs each, and the IDs taken out (in order, once each), which belong in the
    findings. A step naming one fact too many is not worth refusing the plan for: the model sends the same plan again
    with fewer IDs, at the cost of a round and a failed step the customer sees."""
    out, moved = [], []
    for step in steps:
        ids = list(dict.fromkeys(_FACT_ID.findall(_without_conflicts(step))))
        for i in ids[MAX_STEP_IDS:]:
            cut = re.sub(_EXTRA_ID.format(id=re.escape(i)), "", step)
            if cut != step:
                step = cut
                moved.append(i)
        out.append(re.sub(r"\s+([.,;])", r"\1", " ".join(step.split())))
    return out, list(dict.fromkeys(moved))


def _unknown_fact(i: str, conflicts: set[str]) -> str:
    """Why a fact ID is refused; a conflict written in fact-ID form says which conflict it is, so the next try names it right."""
    tail = i[2:]
    meant = next((c for c in sorted(conflicts) if c.split(":", 1)[1].removeprefix("f_") in (tail, tail[1:])), "")
    if meant:
        return f"{i} is not a fact, it is conflict {meant}: write a conflict as the tools gave it, like [{meant}]"
    return f"{i}, which no tool returned; use only IDs from the tools"


def step_id_problems(steps: Sequence[str], known: set[str], conflicts: Iterable[str] = ()) -> list[str]:
    """What is wrong with the IDs the steps name, one line each: a fact or conflict ID no tool returned, fact IDs not each in
    their own square brackets, or more than MAX_STEP_IDS facts in one step (left only when `trim_step_ids` could not take
    them out). A step may name conflicts by their IDs (`conflicts`), which do not count as facts. [] when nothing is."""
    cids = set(conflicts)
    problems = []
    for n, step in enumerate(steps, start=1):
        bad_conflicts = [c for c in _CONFLICT_REF.findall(step) if c not in cids and c.split(":", 1)[1] not in known]
        if bad_conflicts:
            problems.append(f"step {n} names conflict {bad_conflicts[0]}, which no tool returned; use only IDs from the tools")
        rest = _without_conflicts(step)
        ids = list(dict.fromkeys(_FACT_ID.findall(rest)))
        unknown = [i for i in ids if i not in known]
        if unknown:
            problems.append(f"step {n} names {'; '.join(_unknown_fact(i, cids) for i in unknown)}")
        odd = [g for g in _BRACKETS.findall(rest) if _FACT_ID.search(g) and g.strip() not in known]
        if odd and not unknown:
            problems.append(f"step {n} writes [{odd[0]}]; put each fact ID alone in its own square brackets, like [f_0123456789]")
        if len(ids) > MAX_STEP_IDS:
            problems.append(f"step {n} names {len(ids)} facts; name at most {MAX_STEP_IDS} and put the rest in findings")
    return problems


# --- a plan written as text -------------------------------------------------------------------------------


def _json_object(raw: str) -> Json:
    try:
        return braced_json(raw)
    except ValueError:
        return None


def parse_changes(raw: str) -> Json:
    """The `changes` of a plan written as JSON text, as the model gave them (not yet checked); [] when none."""
    data = _json_object(raw)
    found = data.get("changes") if isinstance(data, dict) else None
    return [c for c in found if isinstance(c, dict)] if isinstance(found, list) else []


def parse_findings(raw: str, key: str = "findings") -> str:
    """The findings (or, with key="question", the question) of a plan written as JSON text; "" when none."""
    data = _json_object(raw)
    found = data.get(key) if isinstance(data, dict) else None
    return found.strip()[:2000] if isinstance(found, str) else ""


def parse_plan(raw: str) -> list[str]:
    """Steps from the planning call: the JSON it was asked for, or else its numbered or bulleted lines."""
    data = _json_object(raw)
    listed = data.get("steps") if isinstance(data, dict) else None
    if isinstance(listed, list):
        steps = [str(s).strip() for s in listed if isinstance(s, (str, int, float)) and str(s).strip()]
        return steps[:MAX_STEPS]
    lines = [_NUMBERED.sub("", ln).strip() for ln in raw.splitlines() if _NUMBERED.match(ln)]
    return [ln for ln in lines if ln][:MAX_STEPS]
