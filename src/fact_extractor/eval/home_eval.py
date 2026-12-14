"""Ask the Bids-page chat questions over a copy of a store's bids and check its answers (plan item 43, DECISIONS 9.6).

A cases file (YAML, see evals/home/<store>.yaml) names the bids the page has (`bids`, stored bid IDs) and lists messages: what the
user says (`say`) and the bids in context (`context`, bid IDs from that list; none is a question about all of them). Every case runs
on its own copy of the named bids, through `chat.home.home_chat` with a `HomeAgent` built here (the API layer's own is not
importable from `eval`), with no earlier conversation. The stored bids are never touched.

Checks (`expect`), all optional:
- `answer` / `not_answer`: patterns (regular expressions, case ignored) the reply must / must not match;
- `calls` / `no_calls`: tools the turn must / must not have run (`list_bids` for a question about all bids; the bid chat's lookups
  for a question about the bids in context);
- `opens`: bids the reply must send the user to with an `[[open:BID]]` line (a request to change something);
- `unchanged: true`: no bid gained a correction (the Bids-page chat only reads).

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

from ..bid.manifest import Bid, list_bids
from ..chat.home import HomeAgent, HomeBid, HomeStore, home_chat
from ..company import RuleBook
from ..domain.records import Rec, items, rec_of, strs, sub, text
from ..domain.types import Json
from ..ledger import Ledger
from ..settings import Settings
from ..store import Layout
from .card_eval import has
from .chat_eval import Models, copy_bid, live_models
from .chat_matrix import CaseError as CaseError
from .conflict_eval import RunOptions as RunOptions

CASE_KEYS = {"id", "kind", "say", "context", "expect"}
EXPECTATIONS = {"answer", "not_answer", "calls", "no_calls", "opens", "unchanged"}
_OPEN = re.compile(r"^[ \t]*\[\[open:([^\[\]\n]*)\]\]", re.M)


@dataclass
class Case:
    id: str
    kind: str
    say: str
    context: list[str]
    expect: Rec


@dataclass
class Result:
    case: str
    kind: str
    passed: bool = False
    failed: list[str] = field(default_factory=list)  # the checks that failed, in words
    answer: str = ""
    calls: list[str] = field(default_factory=list)  # the tools the turn ran, in order
    opened: list[str] = field(default_factory=list)  # the bids the reply sends the user to
    seconds: float = 0.0
    error: str = ""

    def record(self) -> Rec:
        return asdict(self)


# --- the cases ------------------------------------------------------------------------------------


def _expect(cid: str, raw: Rec) -> Rec:
    if unknown := set(raw) - EXPECTATIONS:
        raise CaseError(f"{cid}: unknown expectation {', '.join(sorted(unknown))}")
    if raw.get("unchanged") not in (None, True):
        raise CaseError(f"{cid}: unchanged is `true` or left out")
    for pattern in [*strs(raw, "answer"), *strs(raw, "not_answer")]:
        try:
            re.compile(pattern)
        except re.error as e:
            raise CaseError(f"{cid}: {pattern!r} is not a pattern ({e})") from e
    return raw


def _case(raw: Json, seen: set[str], bids: list[str]) -> Case:
    rec = rec_of(raw)
    if missing := [k for k in ("id", "kind", "say") if not rec.get(k)]:
        raise CaseError(f"a case lacks {', '.join(missing)}: {raw!r}"[:200])
    cid = str(rec["id"])
    if cid in seen:
        raise CaseError(f"two cases are named {cid}")
    seen.add(cid)
    if unknown := set(rec) - CASE_KEYS:
        raise CaseError(f"{cid}: unknown key {', '.join(sorted(unknown))}")
    raw_context = rec.get("context", [])
    context = strs(rec, "context")
    if not isinstance(raw_context, list) or len(context) != len(raw_context) or len(set(context)) != len(context):
        raise CaseError(f"{cid}: context is a list of bid IDs, each once")
    expect = _expect(cid, sub(rec, "expect"))
    if outside := [b for b in [*context, *strs(expect, "opens")] if b not in bids]:
        raise CaseError(f"{cid}: {outside[0]} is not one of the file's bids ({', '.join(bids)})")
    return Case(cid, str(rec["kind"]), text(rec, "say").strip(), context, expect)


def load(path: str | Path) -> tuple[list[str], list[Case]]:
    """The bids a cases file is for, and its cases."""
    import yaml

    data: Json = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    rec = rec_of(data)
    bids = strs(rec, "bids")
    if not isinstance(rec.get("cases"), list) or not bids:
        raise CaseError("a cases file needs `bids` and a list of `cases`")
    seen: set[str] = set()
    return bids, [_case(raw, seen, bids) for raw in items(rec, "cases")]


def missing(store: str | Path, bids: Sequence[str]) -> list[str]:
    """The bids of the file that the store does not have."""
    return [b for b in bids if not Bid(Layout(Path(store)), b).exists()]


def listing(store: str | Path, path: str | Path) -> tuple[str, int]:
    """The cases with the bids they name, to check a cases file against a store, and how many cannot be run. No model call."""
    bids, cases = load(path)
    gone = missing(store, bids)
    lines = [f"{len(cases)} cases for bids {', '.join(bids)}"] + [f"  UNRESOLVED: no bid {b} in the store" for b in gone]
    for c in cases:
        lines.append(f"  {c.id:30} {c.kind:14} in context: {', '.join(c.context) or 'none'}  {c.say[:60]}")
    return "\n".join(lines), len(gone)


# --- one case -------------------------------------------------------------------------------------


def _corrections(layout: Layout, bids: Sequence[str]) -> dict[str, str]:
    """What each bid's ledger holds of the customer's changes, as the file's text."""
    files = {b: Bid(layout, b).paths.corrections for b in bids}
    return {b: f.read_text(encoding="utf-8") if f.is_file() else "" for b, f in files.items()}


def check(expect: Rec, res: Result, *, changed: list[str]) -> list[str]:
    """The checks that failed, in words; [] when the case passed. `changed` names the bids that gained a correction."""
    failed = [f"the reply does not match {p!r}" for p in strs(expect, "answer") if not has(p, res.answer)]
    failed += [f"the reply matches {p!r}" for p in strs(expect, "not_answer") if has(p, res.answer)]
    failed += [f"the tool {t} was not called" for t in strs(expect, "calls") if t not in res.calls]
    failed += [f"the tool {t} was called" for t in strs(expect, "no_calls") if t in res.calls]
    failed += [f"the reply does not send the user to {b}" for b in strs(expect, "opens") if b not in res.opened]
    if expect.get("unchanged") is True and changed:
        failed.append(f"the chat changed {', '.join(changed)}")
    return failed


def agent_over(layout: Layout, models: Models, settings: Settings) -> HomeAgent:
    """What the page's chat works with over the bids of `layout`: the services the API layer gives it, built from the models."""
    ledgers: dict[str, Ledger] = {}

    def ledger_of(bid_id: str) -> Ledger:
        return ledgers.setdefault(bid_id, Ledger(Bid(layout, bid_id)))

    def all_bids() -> list[HomeBid]:
        return [HomeBid(text(r, "bid_id"), text(r, "name"), text(r, "customer"), int(str(r["documents"])), int(str(r["facts"])))
                for r in list_bids(layout)]

    return HomeAgent(HomeStore(layout), models.model, ledger_of, lambda _id: models.holder, lambda _id: False, all_bids,
                     RuleBook(layout).view, models.checker, settings, models.vectors)


async def play(case: Case, layout: Layout, bids: Sequence[str], *, models: Models, settings: Settings) -> Result:
    """Send the case's message with its bids in context, collect the reply and the tools it ran, and score it. A broken run is scored,
    not raised."""
    res, started = Result(case.id, case.kind), time.monotonic()
    before = _corrections(layout, bids)
    try:
        events = [e async for e in home_chat(agent_over(layout, models, settings), case.say, case.context)]
        res.calls = [text(e, "name") for e in events if e["type"] == "tool"]
        res.error = "; ".join(text(e, "message") for e in events if e["type"] == "error")
        res.answer = text(sub(events[-1], "message"), "text") if events else ""
        res.opened = [m.strip() for m in _OPEN.findall(res.answer)]
        after = _corrections(layout, bids)
        res.failed = check(case.expect, res, changed=[b for b in bids if after[b] != before[b]])
        if res.error:
            res.failed.append("the turn ended with an error")
    except Exception as e:  # one broken case must not stop the run
        res.error = f"{type(e).__name__}: {e}"[:300]
        res.failed.append("the run broke")
    res.seconds = round(time.monotonic() - started, 1)
    res.passed = not res.failed
    return res


# --- the run and its report -----------------------------------------------------------------------


async def _one(store: Path, bids: Sequence[str], case: Case, *, models: Models, settings: Settings) -> Result:
    tmp = Path(tempfile.mkdtemp(prefix="home_eval_"))
    try:
        for bid in bids:
            await asyncio.to_thread(copy_bid, store, bid, tmp)
        return await play(case, Layout(tmp), bids, models=models, settings=settings)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def run(store: str | Path, cases: str | Path, settings: Settings, *, options: RunOptions | None = None,
              models: Models | None = None, on_result: Callable[[Result], None] | None = None) -> list[Result]:
    """Ask every case of the cases file, one after another, each on its own copy of the bids. Spends API tokens. `models` is how tests
    pass scripted ones (the real ones come from `live_models`). `on_result` is called as each case ends."""
    options = options or RunOptions()
    bids, found = load(cases)
    if gone := missing(store, bids):
        raise CaseError(f"the store has no bid {', '.join(gone)}, so nothing was run (`--list` shows the cases)")
    chosen = [c for c in found if c.id in options.only or c.kind in options.only] if options.only else found
    live = models or live_models(settings)
    results: list[Result] = []
    for case in chosen:
        res = await _one(Path(store), bids, case, models=live, settings=settings)
        results.append(res)
        if on_result:
            on_result(res)
    if options.out:
        _write(options.out, results)
    return results


def report(results: Sequence[Result]) -> str:
    """Every case with the tools it ran and the bids it opened, then what failed. One run per case is noisy: a pass or a fail on a
    single run is not a measurement."""
    lines = [f"{sum(r.passed for r in results)}/{len(results)} passed (one run per case: noisy)", "",
             "BY CASE (pass or FAIL, tools run, bids opened)"]
    lines += [f"{r.case:32}{'pass' if r.passed else 'FAIL'}  {len(r.calls):3} {len(r.opened):3}" for r in results]
    if fails := [r for r in results if not r.passed]:
        lines += ["", "WHAT FAILED", *(f"{r.case}: " + "; ".join([*r.failed, *([r.error] if r.error else [])]) for r in fails)]
    return "\n".join(lines)


def _write(out: Path, results: list[Result]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps([r.record() for r in results], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.txt").write_text(report(results) + "\n", encoding="utf-8")

