"""Which facts a widget picks, against the facts a person said it should use (docs/widget-lookups-plan.md).

A case is what a reader asks to see on one bid, with the facts it must use (`use`) and the ones a reader could go either way
on (`borderline`); every other fact must be left out. Each approach is played on its own copy of the bid:

- `define`: today's DEFINE, a filter (categories, flags, words) a model guesses without seeing the facts;
- `lookups`: the request broken down and looked up with the chat's read tools, then proposed (`chat/widget_lookup.py`);
- `chat`: the request sent to the chat as it is, its picked facts being the ones its answer cites (and any summary it
  wrote). If the chat picks the wrong facts, its planner is what to fix; if it picks the right ones and `lookups` does
  not, the prototype should use the chat's planner as it is.

Recall is over `use`; precision counts a chosen fact outside `use` and `borderline` as wrong. Spends model calls unless
listed.
"""

from __future__ import annotations

import asyncio
import re
import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..bid.manifest import Bid
from ..chat.agent import Agent
from ..chat.vectors import vectors_from
from ..chat.widget_lookup import make_widget
from ..domain.records import Rec, items, rec_of, sub, text
from ..ledger import Ledger
from ..llm import providers
from ..settings import Settings
from ..store.layout import Layout
from ..summaries import SummaryService
from ..summaries import widgets as W
from ..summaries.define import define
from ..summaries.writeup import stored_writeup
from .chat_eval import Case as ChatCase
from .chat_eval import CaseError, _yaml, converse, copy_bid, live_models, locate

WidgetCaseError = CaseError  # a cases file that cannot be resolved on its bid

APPROACHES = ("define", "lookups", "chat")
CITED = re.compile(r"\[(f_[0-9a-z_]+)\]")
SUMMARY = re.compile(r"\[\[summary:(w_[0-9a-f]{10})\]\]")


@dataclass
class Case:
    id: str
    ask: str
    use: set[str]  # fact IDs, resolved on the bid
    borderline: set[str]


@dataclass
class Picked:
    case: str
    approach: str
    chosen: list[str] = field(default_factory=list)
    precision: float = 0.0
    recall: float = 0.0
    missed: list[str] = field(default_factory=list)  # `use` facts not chosen, as text
    wrong: list[str] = field(default_factory=list)  # chosen facts outside `use` and `borderline`, as text
    widget: Rec = field(default_factory=dict)  # what the approach proposed: its scope, or its task, columns and lookups
    llm_calls: int = 0
    seconds: float = 0.0
    error: str = ""

    def record(self) -> Rec:
        return asdict(self)


def load(path: str | Path, facts: list[Rec]) -> tuple[str, list[Case]]:
    """The bid and its cases, each fact named by document and text resolved to its ID."""
    data = _yaml(path)
    out: list[Case] = []
    for raw in items(data, "cases"):
        r = rec_of(raw)
        cid = text(r, "id")
        if not cid or not text(r, "ask"):
            raise CaseError(f"a widget case needs `id` and `ask`: {r!r}")
        out.append(Case(cid, text(r, "ask"), {locate(facts, rec_of(w), cid) for w in items(r, "use")},
                        {locate(facts, rec_of(w), cid) for w in items(r, "borderline")}))
    return text(data, "bid"), out


def score(case: Case, chosen: list[str], facts: list[Rec]) -> Rec:
    by_id = {text(f, "fact_id"): text(f, "text") for f in facts}
    allowed = case.use | case.borderline
    got = set(chosen)
    return {"precision": round(len(got & allowed) / len(got), 3) if got else 0.0,
            "recall": round(len(got & case.use) / len(case.use), 3) if case.use else 0.0,
            "missed": [by_id.get(i, i) for i in sorted(case.use - got)],
            "wrong": [by_id.get(i, i) for i in sorted(got - allowed)]}


async def _define(ledger: Ledger, case: Case, summaries: SummaryService) -> Picked:
    facts = ledger.state().facts
    got = await define(summaries.model, case.ask, facts)
    chosen = [text(f, "fact_id") for f in W.select(sub(got, "scope"), facts)]
    return Picked(case.id, "define", chosen, widget=got, llm_calls=1)


async def _lookups(ledger: Ledger, case: Case, agent: Agent) -> Picked:
    made = await make_widget(agent, case.ask)
    p = made.proposal or {}
    widget: Rec = {k: v for k, v in p.items() if k != "fact_ids"}
    widget["sent_back"] = [*made.problems]
    calls = made.totals.get("llm_calls", 0)
    chosen = [i for i in items(p, "fact_ids") if isinstance(i, str)]
    return Picked(case.id, "lookups", chosen, widget=widget,
                  llm_calls=int(calls) if isinstance(calls, (int, float)) else 0,
                  error="" if made.proposal else "no widget proposed")


async def _chat(ledger: Ledger, case: Case, settings: Settings) -> Picked:
    """The chat's answer to the request, approving a plan that waits as the chat eval does; its cited facts."""
    res = await converse(ChatCase(case.id, "lookup", case.ask, {}), {}, ledger, models=live_models(settings), settings=settings)
    said = "\n".join(text(t, "assistant") for t in res.turns)
    chosen = dict.fromkeys(CITED.findall(said))
    for wid in SUMMARY.findall(said):
        w = stored_writeup(ledger.bid.paths, wid) or {}
        chosen.update(dict.fromkeys(i for sec in items(w, "sections") for i in items(rec_of(sec), "fact_ids") if isinstance(i, str)))
    known = {text(f, "fact_id") for f in ledger.state().facts}
    return Picked(case.id, "chat", [i for i in chosen if i in known], widget={"answer": said[:3000], "messages": res.messages},
                  llm_calls=res.llm_calls, error=res.error)


async def play(store: Path, bid: str, case: Case, *, approach: str, settings: Settings) -> Picked:
    """One case, one approach, on its own copy of the bid. Spends model calls."""
    tmp = Path(tempfile.mkdtemp(prefix="widget_eval_"))
    try:
        ledger = Ledger(Bid(Layout(await asyncio.to_thread(copy_bid, store, bid, tmp)), bid))
        facts = ledger.state().facts
        summaries = SummaryService(settings=settings)
        started = asyncio.get_running_loop().time()
        try:
            if approach == "define":
                picked = await _define(ledger, case, summaries)
            elif approach == "chat":
                picked = await _chat(ledger, case, settings)
            else:
                agent = Agent(ledger, summaries, providers.chat(settings), settings=settings, vectors=vectors_from(settings))
                picked = await _lookups(ledger, case, agent)
        except Exception as e:  # one failed run is a result, not the end of the comparison
            picked = Picked(case.id, approach, error=f"{type(e).__name__}: {e}"[:300])
        picked.seconds = round(asyncio.get_running_loop().time() - started, 1)
        for k, v in score(case, picked.chosen, facts).items():
            setattr(picked, k, v)
        return picked
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def report(results: list[Picked]) -> str:
    lines = [f"{'case':28} {'approach':8} {'facts':>5} {'precision':>9} {'recall':>6} {'calls':>5} {'secs':>6}"]
    for r in results:
        lines.append(f"{r.case:28} {r.approach:8} {len(r.chosen):5} {r.precision:9.2f} {r.recall:6.2f} {r.llm_calls:5} {r.seconds:6.1f}"
                     + (f"  {r.error}" if r.error else ""))
    return "\n".join(lines)


async def run(store: Path, cases: Path, settings: Settings, *, approaches: tuple[str, ...] = APPROACHES, repeat: int = 1) -> list[Picked]:
    """Every case through every approach, `repeat` times each, one after another. Spends model calls."""
    bid, found = load(cases, Ledger(Bid(Layout(store), _bid_of(cases))).state().facts)
    return [await play(store, bid, c, approach=a, settings=settings) for c in found for a in approaches for _ in range(repeat)]


def _bid_of(cases: Path) -> str:
    bid = text(_yaml(cases), "bid")
    if not bid:
        raise CaseError("a widget cases file needs `bid`")
    return bid


def listing(store: Path, cases: Path) -> str:
    """The cases and how many facts each names, resolved on the bid: no model call."""
    bid, found = load(cases, Ledger(Bid(Layout(store), _bid_of(cases))).state().facts)
    return "\n".join(f"{c.id}: use {len(c.use)}, borderline {len(c.borderline)} on {bid}: {c.ask}" for c in found)
