"""Write Overview cards on a copy of a stored bid with the real card runner and check what they show (plan item 43, DECISIONS 10.13).

A cases file (YAML, see evals/cards/<bid>.yaml) lists cards to write: a shipped card by its ID (`card`) or a custom card, a `prompt`
with a `title`. The facts a case looks at are named by ID, so a file is for one stored bid. Every case runs on its own copy of the
bid (`chat_eval.copy_bid`), through the runner the Overview uses (`CardRunner.queue` with the reason `by_hand`, then waited for);
the card's old answer is dropped first, so only the new one is scored. The stored bid is never touched. One case at a time: the
cards share a cached prompt prefix, and cards written in parallel would blur the cost.

Checks (`expect`), all optional:
- `status`: `done` or `failed`; `done` when not given (a card that ran out of rounds, or whose model failed, is `failed`);
- `answer` / `not_answer`: patterns (regular expressions, case ignored) the answer must / must not match;
- `cites`: fact IDs the answer must all cite; `cites_any`: at least one of these must be cited;
- `unchecked: none`: no figure in the prose that no cited fact states;
- `blocks`: kinds of block the answer must carry (`table`, `timeline`, `chart`, `calendar`, `summary`);
- `calls` / `no_calls`: tools the card's turn must / must not have run;
- `max_cost`: the most the card may cost, in dollars.

`run` spends API tokens; `load` and `listing` make none. Nothing here prints or reads the environment.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..bid.manifest import Bid
from ..chat import Agent
from ..chat.card_runner import CardRunner
from ..domain.records import Rec, items, rec_of, strs, sub, text
from ..domain.types import Json
from ..ledger import Ledger
from ..settings import Settings
from ..store import Layout
from ..summaries import card_results
from ..summaries.card_defs import BY_ID, SYSTEM_IDS
from .chat_eval import Models, copy_bid, live_models
from .chat_matrix import CaseError as CaseError
from .conflict_eval import RunOptions as RunOptions
from .conflict_eval import agent_factory as agent_factory

STATUSES = ("done", "failed")
BLOCKS = ("table", "timeline", "chart", "calendar", "summary")
CASE_KEYS = {"id", "kind", "card", "prompt", "title", "expect"}
EXPECTATIONS = {"status", "answer", "not_answer", "cites", "cites_any", "unchecked", "blocks", "calls", "no_calls", "max_cost"}
_BLOCK_LINE = re.compile(r"^[ \t]*\[\[(table|timeline|chart|calendar|summary):", re.M)


@dataclass
class Case:
    id: str
    kind: str
    card: str  # a shipped card's ID; "" for a custom card
    prompt: str  # a custom card's prompt
    title: str  # a custom card's title
    expect: Rec


@dataclass
class Result:
    case: str
    kind: str
    card: str = ""  # the card's ID on the copy
    passed: bool = False
    failed: list[str] = field(default_factory=list)  # the checks that failed, in words
    status: str = ""  # `done`, or `failed` with `error`
    answer: str = ""
    cited: list[str] = field(default_factory=list)
    unchecked: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)  # the tools the turn ran, in order
    cost_usd: float = 0.0
    seconds: float = 0.0
    error: str = ""

    def record(self) -> Rec:
        return asdict(self)


# --- the cases ------------------------------------------------------------------------------------


def has(pattern: str, body: str) -> bool:
    """Whether the pattern (a regular expression, case ignored, `.` matches a newline) is in the body."""
    return re.search(pattern, body, re.I | re.S) is not None


def _expect(cid: str, raw: Rec) -> Rec:
    if unknown := set(raw) - EXPECTATIONS:
        raise CaseError(f"{cid}: unknown expectation {', '.join(sorted(unknown))}")
    if raw.get("status") not in (None, *STATUSES):
        raise CaseError(f"{cid}: status must be one of {', '.join(STATUSES)}")
    if raw.get("unchecked") not in (None, "none"):
        raise CaseError(f"{cid}: unchecked must be `none`")
    if bad := [b for b in strs(raw, "blocks") if b not in BLOCKS]:
        raise CaseError(f"{cid}: blocks are {', '.join(BLOCKS)}, not {', '.join(bad)}")
    cost = raw.get("max_cost")
    if cost is not None and (isinstance(cost, bool) or not isinstance(cost, (int, float))):
        raise CaseError(f"{cid}: max_cost is a number of dollars")
    for pattern in [*strs(raw, "answer"), *strs(raw, "not_answer")]:
        try:
            re.compile(pattern)
        except re.error as e:
            raise CaseError(f"{cid}: {pattern!r} is not a pattern ({e})") from e
    return raw


def _case(raw: Json, seen: set[str]) -> Case:
    rec = rec_of(raw)
    if missing := [k for k in ("id", "kind") if not rec.get(k)]:
        raise CaseError(f"a case lacks {', '.join(missing)}: {raw!r}"[:200])
    cid = str(rec["id"])
    if cid in seen:
        raise CaseError(f"two cases are named {cid}")
    seen.add(cid)
    if unknown := set(rec) - CASE_KEYS:
        raise CaseError(f"{cid}: unknown key {', '.join(sorted(unknown))}")
    card, prompt, title = text(rec, "card"), text(rec, "prompt").strip(), " ".join(text(rec, "title").split())
    if bool(card) == bool(prompt):
        raise CaseError(f"{cid}: a case names a shipped `card` or gives a `prompt` with a `title`, not both and not neither")
    if card and (card not in BY_ID or not BY_ID[card].runs):
        raise CaseError(f"{cid}: {card!r} is not a card that is written; they are {', '.join(i for i, c in BY_ID.items() if c.runs)}")
    if prompt and not title:
        raise CaseError(f"{cid}: a custom card needs a `title`")
    return Case(cid, str(rec["kind"]), card, prompt, title, _expect(cid, sub(rec, "expect")))


def load(path: str | Path) -> tuple[str, list[Case]]:
    """The bid a cases file is for, and its cases."""
    import yaml

    data: Json = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    rec = rec_of(data)
    if not isinstance(rec.get("cases"), list) or not rec.get("bid"):
        raise CaseError("a cases file needs `bid` and a list of `cases`")
    seen: set[str] = set()
    return str(rec["bid"]), [_case(raw, seen) for raw in items(rec, "cases")]


def problems(case: Case, ledger: Ledger) -> list[str]:
    """What in the case the bid does not have: a fact the case says must be cited."""
    state = ledger.state()
    return [f"no fact {i}" for i in [*strs(case.expect, "cites"), *strs(case.expect, "cites_any")] if state.get(i) is None]


def listing(store: str | Path, path: str | Path) -> tuple[str, int]:
    """The cases with what they name, to check a cases file against a bid, and how many cannot be run. No model call."""
    bid, cases = load(path)
    ledger = Ledger(Bid(Layout(Path(store)), bid))
    lines, bad = [f"{len(cases)} cases for bid {bid}"], 0
    for c in cases:
        found = problems(c, ledger)
        bad += bool(found)
        what = c.card or f"custom: {c.title[:40]}"
        lines.append(f"  {c.id:30} {c.kind:14} {what}" + (f"  UNRESOLVED: {'; '.join(found)}" if found else ""))
    return "\n".join(lines), bad


# --- scoring --------------------------------------------------------------------------------------


def _check_text(e: Rec, answer: str) -> list[str]:
    failed = [f"the answer does not match {p!r}" for p in strs(e, "answer") if not has(p, answer)]
    return failed + [f"the answer matches {p!r}" for p in strs(e, "not_answer") if has(p, answer)]


def _check_cites(e: Rec, res: Result) -> list[str]:
    failed = [f"fact {i} is not cited" for i in strs(e, "cites") if i not in res.cited]
    if (any_of := strs(e, "cites_any")) and not set(any_of) & set(res.cited):
        failed.append(f"none of {', '.join(any_of)} is cited")
    if e.get("unchecked") == "none" and res.unchecked:
        failed.append(f"{len(res.unchecked)} prose lines have a figure no cited fact states, e.g. {res.unchecked[0][:80]!r}")
    return failed


def _check_shape(e: Rec, res: Result) -> list[str]:
    shown = set(_BLOCK_LINE.findall(res.answer))
    failed = [f"no {b} block in the answer" for b in strs(e, "blocks") if b not in shown]
    failed += [f"the tool {t} was not called" for t in strs(e, "calls") if t not in res.calls]
    failed += [f"the tool {t} was called" for t in strs(e, "no_calls") if t in res.calls]
    limit = e.get("max_cost")
    if isinstance(limit, (int, float)) and res.cost_usd > limit:
        failed.append(f"the card cost ${res.cost_usd:.4f}, over ${limit}")
    return failed


def check(expect: Rec, res: Result) -> list[str]:
    """The checks that failed, in words; [] when the case passed."""
    failed: list[str] = []
    if res.status != (want := text(expect, "status", "done")):
        failed.append(f"the card ended {res.status}, expected {want}")
    return failed + _check_text(expect, res.answer) + _check_cites(expect, res) + _check_shape(expect, res)


# --- one case -------------------------------------------------------------------------------------


def _card_id(case: Case, bid: Bid) -> str:
    """The case's card on the copy: a system card is there; a shipped suggestion is added as accepting it does; a custom card is new."""
    if case.card in SYSTEM_IDS:
        return case.card
    if case.card:
        if card_results.card_of(bid, case.card) is None:
            shipped = BY_ID[case.card]
            card_results.add_card(bid, shipped.title, shipped.prompt, kind="suggested", card_id=shipped.id)
        return case.card
    return card_results.add_card(bid, case.title, case.prompt).id


def _fill(res: Result, found: card_results.CardResult | None) -> None:
    if found is None:
        res.status, res.error = "failed", "the runner saved no result"
        return
    res.status = "failed" if found.error else "done"
    res.answer, res.cited, res.unchecked, res.error = found.answer, list(found.cited), list(found.unchecked), found.error
    res.calls, res.cost_usd = [text(s, "name") for s in found.steps], round(found.cost, 6)


async def play(case: Case, ledger: Ledger, agent_of: Callable[[Ledger], Agent]) -> Result:
    """Write the case's card on the ledger's bid as the Overview does, wait for it, and score it. A broken run is scored, not raised."""
    res, started = Result(case.id, case.kind), time.monotonic()
    try:
        res.card = _card_id(case, ledger.bid)
        card_results.clear_result(ledger.bid, res.card)  # the copy keeps the card's earlier answer: only the new one is scored
        runner = CardRunner(lambda _bid: ledger, agent_of)
        runner.queue(ledger.bid, [res.card], "by_hand")
        await runner.wait_idle()
        _fill(res, card_results.read_all(ledger.bid).get(res.card))
        res.failed = check(case.expect, res)
    except Exception as e:  # one broken case must not stop the run
        res.error = f"{type(e).__name__}: {e}"[:300]
        res.failed.append("the run broke")
    res.seconds = round(time.monotonic() - started, 1)
    res.passed = not res.failed
    return res


# --- the run and its report -----------------------------------------------------------------------


async def _one(source: tuple[Path, str], case: Case, agent_of: Callable[[Ledger], Agent]) -> Result:
    store, bid = source
    tmp = Path(tempfile.mkdtemp(prefix="card_eval_"))
    try:
        copy = await asyncio.to_thread(copy_bid, store, bid, tmp)
        return await play(case, Ledger(Bid(Layout(copy), bid)), agent_of)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def run(store: str | Path, cases: str | Path, settings: Settings, *, options: RunOptions | None = None,
              models: Models | None = None, on_result: Callable[[Result], None] | None = None) -> list[Result]:
    """Write every card of the cases file, one after another, each on its own copy of the bid. Spends API tokens. `models` is how
    tests pass scripted ones (the real ones come from `live_models`). `on_result` is called as each case ends."""
    options = options or RunOptions()
    store = Path(store)
    bid, found = load(cases)
    chosen = [c for c in found if c.id in options.only or c.kind in options.only] if options.only else found
    ledger = Ledger(Bid(Layout(store), bid))
    found_problems = {c.id: problems(c, ledger) for c in chosen}
    if bad := {k: v for k, v in found_problems.items() if v}:  # fails here, before any model call
        raise CaseError(f"{len(bad)} of {len(chosen)} cases cannot be run on this bid, so nothing was run (`--only` picks others, "
                        "`--list` shows all):\n" + "\n".join(f"  {k}: {'; '.join(v)}" for k, v in bad.items()))
    shared = agent_factory(models or live_models(settings), settings)
    results: list[Result] = []
    for case in chosen:
        res = await _one((store, bid), case, shared)
        results.append(res)
        if on_result:
            on_result(res)
    if options.out:
        _write(options.out, results)
    return results


def report(results: Sequence[Result]) -> str:
    """Every case with how its card ended, what it cited and cost, then what failed. One run per case is noisy: a pass or a fail
    on a single run is not a measurement."""
    lines = [f"{sum(r.passed for r in results)}/{len(results)} passed, ${sum(r.cost_usd for r in results):.4f} (one run per case: noisy)",
             "", "BY CASE (pass or FAIL, how the card ended, facts cited, unchecked prose lines, cost)"]
    lines += [f"{r.case:32}{'pass' if r.passed else 'FAIL'}  {r.status:8}{len(r.cited):4}{len(r.unchecked):4}  ${r.cost_usd:.4f}" for r in results]
    if fails := [r for r in results if not r.passed]:
        lines += ["", "WHAT FAILED", *(f"{r.case}: " + "; ".join([*r.failed, *([r.error] if r.error else [])]) for r in fails)]
    return "\n".join(lines)


def _write(out: Path, results: list[Result]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps([r.record() for r in results], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.txt").write_text(report(results) + "\n", encoding="utf-8")
