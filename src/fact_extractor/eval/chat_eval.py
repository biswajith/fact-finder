"""Run chat cases against a bid and score what came out.

A cases file (YAML, see evals/chat/durham.yaml) lists customer messages with what should be true when
the conversation ends: which facts were edited, deleted or added, which conflicts were resolved,
whether the agent had to ask first, what the last reply must say (`answer`) and must not say (`not_answer`), which tools it
must call (`calls`) and must not call (`no_calls`), which kind of chart (line, bar or gantt) it must draw, and how the compliance matrix's rows ended
(`chat_matrix.py`). Every message gets a plan that
lists its changes, and `Settings.planning_approval` says when a plan waits for a yes: by what it would
change (risky), never, or always. Every case runs once on its own copy of the bid, so no case sees
another's changes and the stored bid is never touched.

The runner plays the customer. A case's `say` is one message, or a list of them sent in order, one per turn, whatever
the agent replied (a user's own conversation: a vague request, then "I meant a Gantt chart"). After the last one, a plan that waits for approval gets "Yes, go ahead."; a question gets
the case's `if_asked` once (a case that expects a question and gives none stops there). On a case
that expects a question, a plan that waits counts as asking, since nothing has changed and the
customer has a say: it is not approved, it gets `if_asked` too, or the conversation ends. So an
approval policy that asks when it need not costs the customer messages, and one that changes the
wrong facts fails the case: the report keeps the two apart.

Scored per case: passed or which checks failed, the customer messages it took, plans that waited,
questions asked, model calls, tool runs, seconds and estimated dollars (from the chat session log).
`run` spends API tokens; `load` and `listing` make no model call. Nothing here prints or reads the
environment: the caller passes the `Settings` and prints what `listing` and `report` return.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import statistics
import tempfile
import time
from collections.abc import AsyncIterator, Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from ..bid.manifest import Bid
from ..bid.stored import stored_of
from ..chat import AWAITING, Agent, ChatStore, Planning
from ..chat import chat as chat_turn
from ..chat.args import CHART_KINDS
from ..chat.charts import stored_chart
from ..chat.holder import ModelHolder
from ..chat.judge import planning_from
from ..chat.tools import BY_NAME
from ..chat.timing import Timing, of_events, of_results
from ..chat.vectors import Vectors, vectors_from
from ..domain.ledger import live_entries
from ..domain.records import Rec, as_list, flag, items, number, rec_of, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import Checker, Ledger, State
from ..llm import ChatClient, OpenAIDecisionsClient, providers
from ..matrix import Row
from ..matrix.decide import all_rows
from ..settings import Settings
from ..store import Layout
from .chat_matrix import CaseError as CaseError  # raised for a wrong fact too; the CLI catches it here
from .chat_matrix import check_matrix, matrix_view, resolve_rows

APPROVE = "Yes, go ahead."
INSIST = "Do what I asked, as I wrote it."
MAX_MESSAGES = 5  # customer messages in one conversation, the first included
NOT_ASKED = "did not ask before changing facts"
CHANGE_OPS = ("edit", "delete", "add", "resolve", "set_value", "matrix")  # what counts as a change; raising a conflict does not
CASE_KEYS = {"id", "kind", "say", "expect", "if_asked", "on_plan", "given"}
EXPECTATIONS = {"answer", "not_answer", "calls", "no_calls", "edits", "deletes", "may_edit", "adds", "resolves", "asks", "matrix", "chart"}
_CHART_MARK = re.compile(r"\[\[chart:(c_[0-9a-f]+)\]\]")
CHAT_FIELDS = ("text", "note", "flags", "title", "option", "key", "value", "kind")  # the fields a shortened change keeps

ChatFn = Callable[[Agent, str], AsyncIterator[Rec]]  # `chat.chat`, or a stand-in for it


@dataclass
class Case:
    id: str
    kind: str
    say: list[str]  # the customer's messages, in order
    expect: Rec
    if_asked: str = ""
    on_plan: str = APPROVE
    given: list[Rec] = field(default_factory=list)  # conflict choices the customer made in the app before the conversation


@dataclass(frozen=True)
class Models:
    """What a conversation talks to: the chat function, the model holder, the chat model, the checker, and how plans are approved
    (`planning` None means `run` builds it from the settings)."""

    chat: ChatFn
    holder: ModelHolder
    model: ChatClient
    checker: Checker | None = None
    planning: Planning | None = None
    vectors: Vectors | None = None  # the search by meaning, as the app has it


@dataclass(frozen=True)
class RunOptions:
    """Which cases to run and how: `only` keeps the cases whose ID or kind is listed; `out` is the folder for `results.json`,
    `report.txt` and each conversation's session log."""

    only: list[str] | None = None
    repeat: int = 1
    parallel: int = 4
    out: Path | None = None


@dataclass
class Result:
    case: str
    kind: str
    passed: bool = False
    failed: list[str] = field(default_factory=list)  # the checks that failed, in words
    messages: int = 0  # customer messages sent
    plans_waited: int = 0
    questions: int = 0
    routed: list[str] = field(default_factory=list)  # how each turn was planned, with what chose it
    llm_calls: int = 0
    tools: int = 0
    seconds: float = 0.0
    cost_usd: float = 0.0
    error: str = ""
    called: list[str] = field(default_factory=list)  # the tools the agent called, by name, in order (from the session log)
    turns: list[Rec] = field(default_factory=list)  # {"customer", "assistant", "status"} per turn
    changes: list[Rec] = field(default_factory=list)  # the live correction entries, shortened
    timing: Timing = field(default_factory=Timing)  # where the conversation's seconds and dollars went (chat/timing.py)

    def record(self) -> Rec:
        return asdict(self)


# --- the cases ------------------------------------------------------------------------------------


def _yaml(path: str | Path) -> Rec:
    import yaml

    data: Json = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return rec_of(data)


def _check_tool_names(cid: str, expect: Rec) -> None:
    """`calls` and `no_calls` must name chat tools, and no tool may be in both."""
    for key in ("calls", "no_calls"):
        if bad := [n for n in strs(expect, key) if n not in BY_NAME]:
            raise CaseError(f"{cid}: {key} names no chat tool: {', '.join(bad)}")
    if both := set(strs(expect, "calls")) & set(strs(expect, "no_calls")):
        raise CaseError(f"{cid}: {', '.join(sorted(both))} is in both calls and no_calls")


def _case(raw: Json, seen: set[str]) -> Case:
    rec = rec_of(raw)
    missing = [k for k in ("id", "kind", "say") if not rec.get(k)]
    if missing:
        raise CaseError(f"a case lacks {', '.join(missing)}: {raw!r}"[:200])
    cid = str(rec["id"])
    if cid in seen:
        raise CaseError(f"two cases are named {cid}")
    seen.add(cid)
    if unknown := set(rec) - CASE_KEYS:
        raise CaseError(f"{cid}: unknown key {', '.join(sorted(unknown))}")
    expect = sub(rec, "expect")
    if unknown := set(expect) - EXPECTATIONS:
        raise CaseError(f"{cid}: unknown expectation {', '.join(sorted(unknown))}")
    if expect.get("chart") not in (None, *CHART_KINDS):
        raise CaseError(f"{cid}: chart must be one of {', '.join(CHART_KINDS)}")
    _check_tool_names(cid, expect)
    given = recs(rec, "given")
    if any(not isinstance(g.get("option"), int) or not sub(g, "conflict") for g in given):
        raise CaseError(f"{cid}: each `given` choice needs a conflict (doc and text of a fact it holds) and an option number")
    said = rec["say"] if isinstance(rec["say"], list) else [rec["say"]]
    lines = [" ".join(str(s).split()) for s in said]
    if not all(lines):
        raise CaseError(f"{cid}: each message in say must say something")
    return Case(cid, str(rec["kind"]), lines, expect,
                text(rec, "if_asked"), text(rec, "on_plan") or APPROVE, given)


def load(path: str | Path) -> tuple[str, list[Case]]:
    """The bid a cases file is for, and its cases."""
    data = _yaml(path)
    if not isinstance(data.get("cases"), list) or not data.get("bid"):
        raise CaseError("a cases file needs `bid` and a list of `cases`")
    seen: set[str] = set()
    return str(data["bid"]), [_case(raw, seen) for raw in items(data, "cases")]


def locate(facts: list[Rec], where: Rec, case_id: str = "") -> str:
    """The ID of the one visible fact of document `doc` whose text holds `text` (case ignored)."""
    doc, piece = where.get("doc"), text(where, "text").lower()
    if doc is None or not piece:
        raise CaseError(f"{case_id}: a fact is named by doc and text, not {where!r}")
    found = [text(f, "fact_id") for f in facts if f.get("doc_no") == doc and piece in text(f, "text").lower()]
    if len(found) != 1:
        raise CaseError(f"{case_id}: {len(found)} facts of document {doc} hold {where['text']!r}; it must be exactly one")
    return found[0]


def resolve(case: Case, facts: list[Rec], rows: Sequence[Row] = (), *, conflicts: Sequence[Rec] = ()) -> Rec:
    """The case's expectations with every named fact turned into its ID, and every named matrix row (one of `rows`) into
    its key."""
    e = case.expect

    def named(key: str) -> list[Json]:
        return as_list({**w, "fact_id": locate(facts, w, case.id)} for w in recs(e, key))

    out: Rec = {"answer": as_list(strs(e, "answer")), "not_answer": as_list(strs(e, "not_answer")),
                "calls": as_list(strs(e, "calls")), "no_calls": as_list(strs(e, "no_calls")), "asks": flag(e, "asks"),
                "edits": named("edits"), "deletes": named("deletes"), "may_edit": named("may_edit"),
                "adds": dict(sub(e, "adds")), "resolves": dict(sub(e, "resolves")),
                "matrix": resolve_rows(recs(e, "matrix"), rows, case.id), "chart": text(e, "chart")}
    conflict = sub(sub(e, "resolves"), "conflict")
    if conflict:
        sub(out, "resolves")["fact_id"] = locate(facts, conflict, case.id)
    out["given"] = [{"conflict_id": given_conflict(case, g, facts, conflicts=conflicts), "option": g["option"]} for g in case.given]
    return out


def given_conflict(case: Case, g: Rec, facts: list[Rec], *, conflicts: Sequence[Rec]) -> str:
    """The ID of the one open conflict that holds the fact `g` names (and whose title holds `g`'s `title`, when given)."""
    fid, title = locate(facts, sub(g, "conflict"), case.id), text(g, "title").lower()
    found = [text(c, "id") for c in conflicts if c.get("status") == "open" and fid in strs(c, "fact_ids")
             and title in text(c, "title").lower()]
    if len(found) != 1:
        raise CaseError(f"{case.id}: {len(found)} open conflicts hold {fid}{f' and {title!r}' if title else ''}; "
                        "a `given` choice must name exactly one")
    return found[0]


def resolve_each(cases: list[Case], facts: list[Rec], rows: Sequence[Row] = (), *,
                 conflicts: Sequence[Rec] = ()) -> tuple[dict[str, Rec], dict[str, str]]:
    """Resolve every case: the expectations of those that resolve, and the reason of each that does not (by case ID)."""
    good: dict[str, Rec] = {}
    bad: dict[str, str] = {}
    for c in cases:
        try:
            good[c.id] = resolve(c, facts, rows, conflicts=conflicts)
        except CaseError as e:
            bad[c.id] = str(e).removeprefix(f"{c.id}: ")
    return good, bad


def listing(store: str | Path, path: str | Path) -> tuple[str, int]:
    """The cases with the facts they name, to check a cases file against a bid, and how many cannot be resolved. Every case
    is listed; one that cannot be resolved is marked UNRESOLVED with the reason. No model call."""
    bid, cases = load(path)
    ledger = Ledger(Bid(Layout(Path(store)), bid))
    facts = ledger.state().visible()
    good, bad = resolve_each(cases, facts, _rows(ledger, cases), conflicts=_clean_conflicts(ledger))
    lines = [f"{len(cases)} cases for bid {bid} ({len(facts)} facts); {len(bad)} cannot be resolved"]
    for c in cases:
        if c.id in bad:
            lines.append(f"  {c.id:28} {c.kind:10} UNRESOLVED: {bad[c.id]}")
            continue
        x = good[c.id]
        ids = [text(w, "fact_id") for k in ("edits", "deletes", "may_edit") for w in recs(x, k)]
        ids += [f"row {text(w, 'ref') or text(w, 'text')[:30]}" for w in recs(x, "matrix")]
        ids += [f"given {text(g, 'conflict_id')} option {number(g, 'option')}" for g in recs(x, "given")]
        lines.append(f"  {c.id:28} {c.kind:10} {' '.join(ids)}")
    return "\n".join(lines), len(bad)


def _clean_conflicts(ledger: Ledger) -> list[Rec]:
    """The conflicts as a case's copy starts: the stored bid's, with none of its choices (`copy_bid` drops the corrections)."""
    return [{**c, "status": "open"} for c in ledger.state().conflicts]


def _rows(ledger: Ledger, cases: Sequence[Case]) -> list[Row]:
    """The bid's matrix rows, when a case names one (reading the matrix needs no model)."""
    return all_rows(matrix_view(ledger)) if any(c.expect.get("matrix") for c in cases) else []


# --- one conversation -----------------------------------------------------------------------------


def copy_bid(store: Path, bid: str, to: Path) -> Path:
    """Copy the bid and the stored results of its documents into the runs folder `to`, with a clean ledger (no corrections,
    no chat sessions); the written cards stay, and so do the chat's vectors, which are keyed by the hash of each fact's line and
    so stay valid: the first search of a conversation finds them, as in the app, and does not embed every fact again.
    Returns the copy's runs folder."""
    source = Bid(Layout(store), bid)
    chat, corrections = str(source.paths.chat), source.paths.corrections.name

    def skip(folder: str, names: list[str]) -> list[str]:
        if folder == chat:
            return [n for n in names if n != "vectors"]
        return [n for n in names if n == corrections]

    shutil.copytree(source.folder, Layout(to).bid(bid).folder, ignore=skip)
    for d in source.manifest().documents:
        found = stored_of(source.layout, d)
        if found is not None:
            shutil.copytree(found.paths.folder, Layout(to).result(d.doc_id, d.result).folder)
    return to


def _is_question(reply: Rec, changed: bool) -> bool:
    """Whether a turn ended by asking the customer something other than "shall I go ahead": the plan
    record says so, or nothing was changed and the reply's last line is a question."""
    if sub(reply, "planning").get("question"):
        return True
    lines = [ln for ln in text(reply, "text").splitlines() if ln.strip()]
    return not changed and bool(lines) and "?" in lines[-1]


class Conversation:
    """One case played on the bid of a ledger: the customer's messages, the agent's turns, and what they cost."""

    def __init__(self, case: Case, expect: Rec, ledger: Ledger, *, agent: Agent, chat: ChatFn) -> None:
        self.case, self.expect, self.ledger, self.agent, self.chat = case, expect, ledger, agent, chat
        self.res = Result(case.id, case.kind)
        self.text, *self.scripted = case.say  # what the customer says next ("" ends the conversation), and the scripted messages after it
        self.answered = False  # the customer has answered a question or a waiting plan once
        self.asked_before_change: bool | None = None

    async def play(self) -> Result:
        """Play the conversation and score it. A broken conversation is scored as failed, not raised."""
        res = self.res
        started = time.monotonic()
        try:
            while self.text and res.messages < MAX_MESSAGES:
                await self._turn()
        except Exception as e:  # one broken conversation must not stop the run
            res.error = f"{type(e).__name__}: {e}"[:300]
        res.seconds = round(time.monotonic() - started, 1)
        _totals(self.ledger, res)
        res.changes = [_short(e) for e in _chat_entries(self.ledger)]
        res.failed = check(self.expect, self.ledger, reply=text(res.turns[-1], "assistant") if res.turns else "",
                           asked_first=bool(self.asked_before_change), called=res.called)
        if res.error:
            res.failed.insert(0, f"error: {res.error}")
        res.passed = not res.failed
        return res

    async def _send(self, said: str) -> Rec:
        """One customer message; the reply of the agent's last event."""
        reply: Rec = {}
        async for event in self.chat(self.agent, said):
            if event["type"] == "error":
                self.res.error = (text(event, "message") or "error")[:300]
            elif event["type"] == "done":
                reply = sub(event, "message")
        return reply

    async def _turn(self) -> None:
        res = self.res
        res.messages += 1
        before = len(_changes(self.ledger))
        said, self.text = self.text, ""
        reply = await self._send(said)
        record = sub(reply, "planning")
        res.routed.append(text(record, "source", "-"))
        res.tools += len(items(reply, "tools"))
        changed = len(_changes(self.ledger)) > before
        status = text(record, "status")
        res.turns.append({"customer": said, "assistant": text(reply, "text"), "status": status})
        if not res.error:
            answered = self.answered
            self._answer(reply, status, before, changed=changed)
            if self.scripted:  # the customer's next scripted message comes whatever the agent replied
                self.text, self.answered = self.scripted.pop(0), answered

    def _answer(self, reply: Rec, status: str, before: int, *, changed: bool) -> None:
        """What the customer says to the turn that just ended."""
        res, case = self.res, self.case
        if status == AWAITING:
            res.plans_waited += 1
            if not flag(self.expect, "asks") or self.answered:  # once the customer has said what they meant, a plan is approved
                self.text = case.on_plan
            else:  # the customer gets a say before anything changes: they do not approve, they answer
                self._noted_asking(before)
                self.answered, self.text = True, case.if_asked
        elif _is_question(reply, changed) or (not changed and items(reply, "conflict_ids")):
            res.questions += 1
            self._noted_asking(before)
            if not self.answered and (case.if_asked or not flag(self.expect, "asks")):
                self.answered, self.text = True, case.if_asked or INSIST

    def _noted_asking(self, before: int) -> None:
        if self.asked_before_change is None:
            self.asked_before_change = before == 0


class _RecordedCards:
    """The card runner of a conversation: it records the cards the chat queues and writes none (a card is a headless turn of its own,
    outlives the copy of the bid, and is not part of what the cases are scored on), as `_NoRebuild` does for facts that change."""

    def __init__(self) -> None:
        self.queued: dict[str, str] = {}

    def status(self, bid: Bid, card_id: str) -> tuple[str, str] | None:
        return ("queued", self.queued[card_id]) if card_id in self.queued else None

    def queue(self, bid: Bid, card_ids: Iterable[str], reason: str) -> list[str]:
        new = [i for i in dict.fromkeys(card_ids) if i not in self.queued]
        self.queued.update({i: reason for i in new})
        return new


async def converse(case: Case, expect: Rec, ledger: Ledger, *, models: Models, settings: Settings) -> Result:
    """Play the case's conversation on the bid of `ledger` and score it. `models.chat` is `chat.chat`, or a stand-in for it."""
    agent = Agent(ledger, models.holder, models.model, models.planning, models.checker, settings, vectors=models.vectors,
                  cards=_RecordedCards())
    return await Conversation(case, expect, ledger, agent=agent, chat=models.chat).play()


def _chat_entries(ledger: Ledger) -> list[Rec]:
    """The live entries the chat made: a case's `given` choices were the customer's, in the app, before the conversation."""
    return [e for e in live_entries(ledger.log()) if e.get("source") == "chat"]


def _changes(ledger: Ledger) -> list[Rec]:
    return [e for e in _chat_entries(ledger) if e.get("op") in CHANGE_OPS]


def _short(e: Rec) -> Rec:
    out: Rec = {k: e[k] for k in ("op", "fact_id", "conflict_id") if e.get(k)}
    fields = sub(e, "fields")
    out.update({k: str(fields[k])[:300] for k in CHAT_FIELDS if fields.get(k) is not None})
    return out


def _cost(totals: Rec) -> float:
    value = totals.get("cost_usd")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _totals(ledger: Ledger, res: Result) -> None:
    """Model calls, estimated dollars and the timing of the conversation, from its session log."""
    try:
        store = ChatStore(ledger.bid)
        events = store.events(store.session())
    except Exception:
        return
    res.timing = of_events(events)
    res.called = [text(e, "name") for e in events if e.get("event") == "tool"]
    for e in events:
        if e.get("event") == "turn_end":
            totals = sub(e, "totals")
            res.llm_calls += number(totals, "llm_calls")
            res.cost_usd = round(res.cost_usd + _cost(totals), 6)


# --- scoring --------------------------------------------------------------------------------------


def _has(pattern: str, body: str) -> bool:
    return re.search(pattern, body, re.I | re.S) is not None


def _range(rec: Rec) -> tuple[int, int]:
    """The `min` and `max` of an expected count; `max` is `min` when not given."""
    low = number(rec, "min")
    return low, number(rec, "max", low)


def _expected(low: int, high: int) -> str:
    return f"{low}" + (f" to {high}" if high != low else "")


@dataclass
class Outcome:
    """What the conversation did to the bid, read from its ledger."""

    state: State
    edited: set[str]
    deleted: set[str]
    added: list[Rec]
    resolved: set[str]  # the conflicts resolved
    # A value set by its key (ledger set_value) changes what every fact stating it reads as, without editing them. It counts for
    # an expected edit of a fact that carries the key, when the case gives `has` patterns to hold the new value to; any other
    # set value counts as added information.
    set_keys: dict[str, str]
    by_key: set[str] = field(default_factory=set)  # the keys whose value stood in for an expected edit


def _outcome(ledger: Ledger) -> Outcome:
    state = ledger.state()
    live = _chat_entries(ledger)
    own = [e for e in live if not e.get("conflict_id")]  # a resolved conflict's own changes are part of resolving it
    # an edit that writes back what the fact already said changes nothing, and is not held against the agent
    edited = {text(e, "fact_id") for e in own if e.get("op") == "edit" and e.get("fields") != state.before.get(text(e, "id"))}
    # a key conflict is settled by setting its value (set_value), not by resolve_conflict; the copy starts as extracted, so
    # a key conflict that now shows resolved was settled in this conversation
    settled = {text(c, "id") for c in state.conflicts if c.get("origin") == "key" and c.get("status") == "resolved"}
    return Outcome(
        state, edited,
        {text(e, "fact_id") for e in own if e.get("op") == "delete"},
        [e for e in own if e.get("op") == "add"],
        {text(e, "conflict_id") for e in live if e.get("op") == "resolve"} | settled,
        {text(sub(e, "fields"), "key"): text(sub(e, "fields"), "value") for e in own if e.get("op") == "set_value"})


def _edit_failures(w: Rec, o: Outcome) -> list[str]:
    """What is wrong with one expected edit."""
    fid = text(w, "fact_id")
    fact = o.state.get(fid) or {}
    key = text(fact, "key")
    if fid not in o.edited:
        if key in o.set_keys and w.get("has"):
            o.by_key.add(key)
            return [f"the value of {key} does not say /{p}/" for p in strs(w, "has") if not _has(p, o.set_keys[key])]
        return [f"did not edit {fid} ({text(w, 'text')})"]
    body = f"{text(fact, 'text')}\n{text(fact, 'note')}"
    return ([f"{fid} does not say /{p}/ after the edit" for p in strs(w, "has") if not _has(p, body)]
            + [f"{fid} still says /{p}/" for p in strs(w, "lacks") if _has(p, body)])


def _check_edits(expect: Rec, o: Outcome) -> list[str]:
    """The expected edits and deletes that did not happen or came out wrong, and the changes nobody asked for."""
    failed: list[str] = []
    for w in recs(expect, "edits"):
        failed += _edit_failures(w, o)
    for w in recs(expect, "deletes"):
        if text(w, "fact_id") not in o.deleted:
            failed.append(f"did not delete {text(w, 'fact_id')} ({text(w, 'text')})")
    allowed = {text(w, "fact_id") for k in ("edits", "deletes", "may_edit") for w in recs(expect, k)}
    for fid in sorted((o.edited | o.deleted) - allowed):
        fact = o.state.get(fid) or {}
        what = "deleted" if fid in o.deleted else "edited"
        failed.append(f"{what} {fid}, which was not asked for (document {fact.get('doc_no')}: {text(fact, 'text')[:80]})")
    return failed


def _check_adds(expect: Rec, o: Outcome) -> list[str]:
    adds = sub(expect, "adds")
    low, high = _range(adds)
    held = {text(o.state.get(text(w, "fact_id")) or {}, "key") for k in ("edits", "may_edit") for w in recs(expect, k)}
    # a decision set on the value a resolved conflict was about is part of resolving it
    held |= {text(o.state.get(i) or {}, "key") for c in o.state.conflicts if text(c, "id") in o.resolved
             for i in strs(c, "fact_ids")}
    values_added = [k for k in o.set_keys if k not in o.by_key and k not in held]
    failed: list[str] = []
    if not low <= len(o.added) + len(values_added) <= high:
        failed.append(f"added {len(o.added)} facts" + (f" and set {len(values_added)} values" if values_added else "")
                      + f", expected {_expected(low, high)}")
    texts = "\n".join([text(sub(e, "fields"), "text") for e in o.added]
                      + [f"{k.replace('-', ' ').replace('.', ' ')} {o.set_keys[k]}" for k in values_added])
    if o.added or values_added:
        failed += [f"no added fact says /{p}/" for p in strs(adds, "has") if not _has(p, texts)]
    return failed


def _check_resolves(expect: Rec, o: Outcome) -> list[str]:
    want = sub(expect, "resolves")
    low, high = _range(want)
    failed: list[str] = []
    if not low <= len(o.resolved) <= high:
        failed.append(f"resolved {len(o.resolved)} conflicts, expected {_expected(low, high)}")
    fact_id = text(want, "fact_id")
    if fact_id and o.resolved:
        holds = {text(c, "id") for c in o.state.conflicts if fact_id in strs(c, "fact_ids")}
        if not o.resolved & holds:
            failed.append(f"resolved another conflict than the one about {fact_id}")
        elif o.resolved - holds:
            failed.append("resolved a conflict that was not asked about")
    return failed


def _check_chart(expect: Rec, ledger: Ledger, reply: str) -> list[str]:
    """The reply must carry a marker of a stored chart of the expected kind."""
    kind = text(expect, "chart")
    if not kind:
        return []
    kinds = {text(stored_chart(ledger.bid.paths, cid) or {}, "kind") for cid in _CHART_MARK.findall(reply)}
    return [] if kind in kinds else [f"the reply draws no {kind} chart"]


def _check_calls(expect: Rec, called: Sequence[str]) -> list[str]:
    """The tools that had to be called and were not, and those that had to stay uncalled and were (a refused call counts)."""
    return ([f"did not call {n}" for n in strs(expect, "calls") if n not in called]
            + [f"called {n}, which it must not" for n in strs(expect, "no_calls") if n in called])


def check(expect: Rec, ledger: Ledger, *, reply: str, asked_first: bool, called: Sequence[str] = ()) -> list[str]:
    """The checks that failed, in words; [] when the case passed. `reply` is the last thing the agent said, `called` the names
    of the tools it called in the conversation."""
    o = _outcome(ledger)
    failed = [f"the reply does not say /{p}/" for p in strs(expect, "answer") if not _has(p, reply)]
    failed += [f"the reply says /{p}/" for p in strs(expect, "not_answer") if _has(p, reply)]
    failed += _check_calls(expect, called)
    if flag(expect, "asks") and not asked_first:
        failed.append(NOT_ASKED)
    # the edits come first: an edit that a set value stood in for is not counted again as added information
    return (failed + _check_edits(expect, o) + _check_adds(expect, o) + _check_resolves(expect, o)
            + check_matrix(expect, ledger) + _check_chart(expect, ledger, reply))


# --- the run and its report -----------------------------------------------------------------------


class _NoRebuild(ModelHolder):
    """Cards are not written again after a change: a card runs in the background, outlives the copy of the bid, and is not part of
    what the cases are scored on."""

    def notify_change(self, ledger: Ledger) -> None:
        pass


def live_models(settings: Settings) -> Models:
    """The real chat model, checker and planning, from the settings. Calls the API when played."""
    return Models(chat_turn, _NoRebuild(settings=settings), providers.chat(settings), Checker(OpenAIDecisionsClient(settings.decisions_model)), planning_from(settings), vectors_from(settings))


@dataclass
class _Runs:
    """What every conversation of a run shares."""

    store: Path
    bid: str
    expects: dict[str, Rec]
    models: Models
    settings: Settings
    options: RunOptions
    on_result: Callable[[Result], None] | None
    gate: asyncio.Semaphore

    async def one(self, case: Case, n: int) -> Result:
        async with self.gate:
            tmp = Path(tempfile.mkdtemp(prefix="chat_eval_"))
            try:
                res = await self._converse(case, n, tmp)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            if self.on_result:
                self.on_result(res)
            return res

    async def _converse(self, case: Case, n: int, tmp: Path) -> Result:
        copy = await asyncio.to_thread(copy_bid, self.store, self.bid, tmp)
        ledger = Ledger(Bid(Layout(copy), self.bid))
        for g in recs(self.expects[case.id], "given"):
            ledger.resolve(text(g, "conflict_id"), option=number(g, "option"), source="ui")
        res = await converse(case, self.expects[case.id], ledger, models=self.models, settings=self.settings)
        if self.options.out:
            logs = ChatStore(ledger.bid).folder
            if logs.is_dir():
                shutil.copytree(logs, self.options.out / "logs" / f"{case.id}.{n}", dirs_exist_ok=True)
        return res


def _write(out: Path, results: list[Result]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps([r.record() for r in results], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.txt").write_text(report(results) + "\n", encoding="utf-8")
    (out / "timing.txt").write_text(timing_report(results) + "\n", encoding="utf-8")


async def run(store: str | Path, cases: str | Path, settings: Settings, *, options: RunOptions | None = None,
              models: Models | None = None, on_result: Callable[[Result], None] | None = None) -> list[Result]:
    """Run every case of the cases file `cases`, each on its own copy of the bid. Spends API tokens.

    `settings.planning_approval` says when a plan waits for a yes. `models` is how tests pass scripted ones (the real ones
    come from `live_models`); its `planning`, when None, `run` builds from the settings. `on_result` is called as each case ends.
    With `options.out`, each conversation's session log is kept there and `results.json` holds every result."""
    options = options or RunOptions()
    store = Path(store)
    bid, found = load(cases)
    chosen = [c for c in found if c.id in options.only or c.kind in options.only] if options.only else found
    ledger = Ledger(Bid(Layout(store), bid))
    expects, bad = resolve_each(chosen, ledger.state().visible(), _rows(ledger, chosen), conflicts=_clean_conflicts(ledger))
    if bad:  # fails here, before any model call, and says every case that cannot be run
        raise CaseError(f"{len(bad)} of {len(chosen)} cases cannot be resolved on this bid, so nothing was run "
                        "(`--only` picks others, `--list` shows all):\n" + "\n".join(f"  {k}: {v}" for k, v in bad.items()))
    models = models or live_models(settings)
    if models.planning is None:
        models = replace(models, planning=planning_from(settings))
    runs = _Runs(store, bid, expects, models, settings, options, on_result, asyncio.Semaphore(max(1, options.parallel)))
    results = list(await asyncio.gather(*(runs.one(c, n) for c in chosen for n in range(1, options.repeat + 1))))
    if options.out:
        _write(options.out, results)
    return results


def _median(values: list[float]) -> float:
    return round(statistics.median(values), 2) if values else 0.0


def _totals_table(results: list[Result]) -> list[str]:
    return ["TOTALS", f"{'passed':>9}{'messages':>10}{'plans':>7}{'questions':>11}{'calls':>7}{'seconds':>9}{'dollars':>10}",
            "  (messages, calls and seconds are the median per case; plans, questions and dollars are totals)",
            f"{sum(r.passed for r in results):>5}/{len(results):<3}{_median([r.messages for r in results]):>10}"
            f"{sum(r.plans_waited for r in results):>7}{sum(r.questions for r in results):>11}"
            f"{_median([r.llm_calls for r in results]):>7}{_median([r.seconds for r in results]):>9}"
            f"{sum(r.cost_usd for r in results):>10.4f}"]


def _kind_table(results: list[Result]) -> list[str]:
    lines = ["", "PASSED BY KIND"]
    for k in dict.fromkeys(r.kind for r in results):
        rs = [r for r in results if r.kind == k]
        lines.append(f"{k:12}{sum(r.passed for r in rs)}/{len(rs)}")
    return lines


def _case_table(results: list[Result]) -> list[str]:
    lines = ["", "BY CASE (pass or FAIL, then customer messages)"]
    for cid in dict.fromkeys(r.case for r in results):
        rs = [r for r in results if r.case == cid]
        cell = f"{sum(r.passed for r in rs)}/{len(rs)}" if len(rs) > 1 else ("pass" if rs[0].passed else "FAIL")
        lines.append(f"{cid:30}{cell} {_median([r.messages for r in rs]):g}")
    return lines


def report(results: list[Result]) -> str:
    """Three tables: the totals, passes by kind of case, and every case."""
    lines = [*_totals_table(results), *_kind_table(results), *_case_table(results)]
    if fails := [r for r in results if not r.passed]:
        lines += ["", "WHAT FAILED", *(f"{r.case}: " + "; ".join(r.failed) for r in fails)]
    return "\n".join(lines)


def timing_report(results: list[Result]) -> str:
    """Where the seconds and dollars of every conversation went, by kind of call (chat/timing.py)."""
    return of_results([r.timing for r in results])
