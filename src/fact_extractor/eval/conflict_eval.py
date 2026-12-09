"""Run conflict answers through the real conflict-decision path and check what they did to the bid (F10, DECISIONS 9.54).

A cases file (YAML, see evals/conflicts/durham.yaml) lists answers a customer gives to a conflict: the options picked
(`picks`, indexes into the conflict's options, may be empty) and own words (`text`), optionally taken back afterwards
(`take_back`). The conflict and the facts a case looks at are named by ID, so a file is for one stored bid. Every case runs
on its own copy of the bid (`chat_eval.copy_bid`: no corrections, so every conflict starts open), through the path the
answer route takes: the answer is recorded (the picks' own changes first), the run is queued on a `ConflictRunner` and waited
for, then the bid is looked at. The stored bid is never touched.

Checks (`expect`), all optional:
- `status`: how the run ended, one of `applied`, `not_applied`, `failed`, `cancelled`, `no_run` (the answer needed none), or a list
  of them when either outcome is fair;
- `writes`: `none` (the run wrote no entry) or `some`;
- `changed` / `unchanged`: fact IDs whose text, flags, status, resolution, deletion or current value are different from / the same
  as before the answer (the picks' own changes count as changes);
- `values`: key to a piece of the value that key must have now (case ignored);
- `restored`: after the take back every fact is as before the answer, and the conflict is open again.

`run` spends API tokens; `load` and `listing` make none. Nothing here prints or reads the environment.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..bid.manifest import Bid
from ..chat import Agent
from ..chat import conflict_runs as runs
from ..chat.conflict_runner import ConflictRunner, choice_of, wants_run
from ..chat.conflict_spec import Answer
from ..domain.records import Rec, items, rec_of, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import Ledger
from ..ledger.clash import checked_picks
from ..settings import Settings
from ..store import Layout
from ..summaries.answer_hash import fact_digest
from .chat_eval import Models, copy_bid, live_models
from .chat_matrix import CaseError as CaseError

NO_RUN = "no_run"
STATUSES = (runs.APPLIED, runs.NOT_APPLIED, runs.FAILED, runs.CANCELLED, NO_RUN)
CASE_KEYS = {"id", "kind", "conflict", "picks", "text", "take_back", "expect"}
EXPECTATIONS = {"status", "writes", "changed", "unchanged", "values", "restored"}
WRITES = ("none", "some")


@dataclass
class Case:
    id: str
    kind: str
    conflict: str  # the conflict's ID
    picks: list[int]
    text: str
    take_back: bool
    expect: Rec


@dataclass(frozen=True)
class RunOptions:
    """Which cases to run: `only` keeps the cases whose ID or kind is listed; `out` is the folder for `results.json` and `report.txt`."""

    only: list[str] | None = None
    out: Path | None = None


@dataclass
class Result:
    case: str
    kind: str
    passed: bool = False
    failed: list[str] = field(default_factory=list)  # the checks that failed, in words
    status: str = ""  # how the run ended (`STATUSES`)
    closing: str = ""  # the run's last line
    reason: str = ""
    written: list[str] = field(default_factory=list)  # what the run wrote, in words
    steps: list[str] = field(default_factory=list)
    cost_usd: float = 0.0
    seconds: float = 0.0
    error: str = ""

    def record(self) -> Rec:
        return asdict(self)


# --- the cases ------------------------------------------------------------------------------------


def _statuses(expect: Rec) -> list[str]:
    """The statuses a case accepts: its `status`, one or a list ([] when it does not check)."""
    status = expect.get("status")
    return strs(expect, "status") if isinstance(status, list) else ([status] if isinstance(status, str) else [])


def _expect(cid: str, raw: Rec) -> Rec:
    if unknown := set(raw) - EXPECTATIONS:
        raise CaseError(f"{cid}: unknown expectation {', '.join(sorted(unknown))}")
    if bad := [s for s in _statuses(raw) if s not in STATUSES]:
        raise CaseError(f"{cid}: status must be one of {', '.join(STATUSES)}, not {', '.join(bad)}")
    if raw.get("writes") not in (None, *WRITES):
        raise CaseError(f"{cid}: writes must be one of {', '.join(WRITES)}")
    return raw


def _case(raw: Json, seen: set[str]) -> Case:
    rec = rec_of(raw)
    if missing := [k for k in ("id", "kind", "conflict") if not rec.get(k)]:
        raise CaseError(f"a case lacks {', '.join(missing)}: {raw!r}"[:200])
    cid = str(rec["id"])
    if cid in seen:
        raise CaseError(f"two cases are named {cid}")
    seen.add(cid)
    if unknown := set(rec) - CASE_KEYS:
        raise CaseError(f"{cid}: unknown key {', '.join(sorted(unknown))}")
    raw_picks = rec.get("picks", [])
    picks = [p for p in raw_picks if isinstance(p, int) and not isinstance(p, bool)] if isinstance(raw_picks, list) else None
    if picks is None or not isinstance(raw_picks, list) or len(picks) != len(raw_picks):
        raise CaseError(f"{cid}: picks is a list of option numbers")
    words = " ".join(text(rec, "text").split())
    if not picks and not words:
        raise CaseError(f"{cid}: a case gives picks, words or both")
    return Case(cid, str(rec["kind"]), str(rec["conflict"]), picks, words, rec.get("take_back") is True,
                _expect(cid, sub(rec, "expect")))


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
    """What in the case the bid does not have: its conflict, an option, a fact or a key it names; picks that clash."""
    state = ledger.state()
    found = state.conflict(case.conflict)
    if found is None:
        return [f"no conflict {case.conflict}"]
    out: list[str] = []
    options = recs(found, "options")
    if bad := [p for p in case.picks if not 0 <= p < len(options)]:
        out.append(f"conflict {case.conflict} has {len(options)} options, no option {bad[0]}")
    elif clash := checked_picks(found, case.picks):
        out.append(f"picks {case.picks} clash ({clash[0].why}); the answer route would refuse them")
    ids = [*strs(case.expect, "changed"), *strs(case.expect, "unchanged")]
    out += [f"no fact {i}" for i in ids if state.get(i) is None]
    out += [f"no value for key {k}" for k in sub(case.expect, "values") if state.value(k) is None]
    return out


def listing(store: str | Path, path: str | Path) -> tuple[str, int]:
    """The cases with what they name, to check a cases file against a bid, and how many cannot be run. No model call."""
    bid, cases = load(path)
    ledger = Ledger(Bid(Layout(Path(store)), bid))
    lines, bad = [f"{len(cases)} cases for bid {bid}"], 0
    for c in cases:
        found = problems(c, ledger)
        bad += bool(found)
        title = text(ledger.state().conflict(c.conflict) or {}, "title")[:50]
        lines.append(f"  {c.id:30} {c.kind:12} {c.conflict} picks {c.picks} {title}" + (f"  UNRESOLVED: {'; '.join(found)}" if found else ""))
    return "\n".join(lines), bad


# --- one case -------------------------------------------------------------------------------------


def _snapshot(ledger: Ledger) -> dict[str, str]:
    """What a fact shows now, for every fact (a deleted one too), and every key's value, as one digest each."""
    state = ledger.state()
    shown = {text(f, "fact_id"): fact_digest(f) for f in state.facts}
    values = {f"value:{text(v, 'key')}": f"{v.get('value')}|{v.get('status')}" for v in state.values}
    return {**shown, **values}


def _check_run(e: Rec, res: Result) -> list[str]:
    """How the run ended and whether it wrote."""
    wanted, written, failed = _statuses(e), len(res.written), []
    if wanted and res.status not in wanted:
        failed.append(f"the run ended {res.status}, expected {' or '.join(wanted)}")
    if e.get("writes") == "none" and written:
        failed.append(f"the run wrote {written} entries, expected none")
    if e.get("writes") == "some" and not written:
        failed.append("the run wrote nothing, expected some entries")
    return failed


def _check_values(e: Rec, ledger: Ledger) -> list[str]:
    failed: list[str] = []
    for key, piece in sub(e, "values").items():
        got = ledger.state().value(key) or {}
        if str(piece).lower() not in str(got.get("value", "")).lower():
            failed.append(f"value {key} is {got.get('value')!r}, expected it to hold {piece!r}")
    return failed


def _check(case: Case, ledger: Ledger, *, before: dict[str, str], res: Result) -> list[str]:
    """The checks that failed, in words; [] when the case passed."""
    e, after = case.expect, _snapshot(ledger)
    failed = _check_run(e, res)
    failed += [f"fact {i} did not change" for i in strs(e, "changed") if after.get(i) == before.get(i)]
    failed += [f"fact {i} changed" for i in strs(e, "unchanged") if after.get(i) != before.get(i)]
    failed += _check_values(e, ledger)
    if e.get("restored") is True:
        failed += [f"{k} is not as before the answer" for k in before if after.get(k) != before[k]]
        if (ledger.state().conflict(case.conflict) or {}).get("status") != "open":
            failed.append("the conflict is not open again")
    return failed


async def _answer(case: Case, ledger: Ledger, agent_of: Callable[[Ledger], Agent]) -> runs.RunRecord | None:
    """What the answer route does: record the answer (the picks' own changes first), then queue the run when it needs one and wait for
    it. Returns the run's record (None when the answer needed no run)."""
    conflict = ledger.state().conflict(case.conflict) or {}
    run_id = runs.new_run_id() if wants_run(conflict, case.picks, case.text) else ""
    ledger.resolve(case.conflict, None, case.text or None, options=case.picks, source="ui", run=run_id or None)
    if not run_id:
        return None
    runner = ConflictRunner(lambda _bid: ledger, agent_of)
    runner.start(ledger.bid, case.conflict, Answer(case.picks, case.text or None, choice_of(ledger, run_id), run_id))
    await runner.wait_idle()
    return runs.read(ledger.bid, run_id)


async def play(case: Case, ledger: Ledger, agent_of: Callable[[Ledger], Agent]) -> Result:
    """Answer the case's conflict as the answer route does and wait for the run; take the answer back when the case says so; score it.
    A broken run is scored as failed, not raised."""
    res, started = Result(case.id, case.kind), time.monotonic()
    before = _snapshot(ledger)
    try:
        record = await _answer(case, ledger, agent_of)
        _fill(res, record)
        if case.take_back:
            ledger.reopen(case.conflict, source="ui")
        res.failed = _check(case, ledger, before=before, res=res)
    except Exception as e:  # one broken case must not stop the run
        res.error = f"{type(e).__name__}: {e}"[:300]
    res.seconds = round(time.monotonic() - started, 1)
    res.passed = not res.failed and not res.error
    return res


def _fill(res: Result, record: runs.RunRecord | None) -> None:
    if record is None:
        res.status = NO_RUN
        return
    res.status, res.closing, res.reason, res.cost_usd = record.status, record.closing, record.reason, record.cost
    res.written, res.steps, res.error = [text(x, "line") for x in record.entries], list(record.steps), record.error


# --- the run and its report -----------------------------------------------------------------------


def agent_factory(models: Models, settings: Settings) -> Callable[[Ledger], Agent]:
    """The services a run works with over a case's copy of the bid. Facts that change do not write the Overview's cards again."""
    return lambda ledger: Agent(ledger, models.holder, models.model, models.planning, models.checker, settings, vectors=models.vectors)


async def _one(source: tuple[Path, str], case: Case, agent_of: Callable[[Ledger], Agent]) -> Result:
    store, bid = source
    tmp = Path(tempfile.mkdtemp(prefix="conflict_eval_"))
    try:
        copy = await asyncio.to_thread(copy_bid, store, bid, tmp)
        ledger = Ledger(Bid(Layout(copy), bid))
        return await play(case, ledger, agent_of)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def run(store: str | Path, cases: str | Path, settings: Settings, *, options: RunOptions | None = None,
              models: Models | None = None, on_result: Callable[[Result], None] | None = None) -> list[Result]:
    """Run every case of the cases file, one after another, each on its own copy of the bid. Spends API tokens. `models` is how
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
    """Every case with how its run ended and what it wrote, then what failed and what it cost."""
    lines = [f"{sum(r.passed for r in results)}/{len(results)} passed, ${sum(r.cost_usd for r in results):.4f}", "",
             "BY CASE (pass or FAIL, how the run ended, entries written)"]
    lines += [f"{r.case:32}{'pass' if r.passed else 'FAIL'}  {r.status:12}{len(r.written)}" for r in results]
    if fails := [r for r in results if not r.passed]:
        lines += ["", "WHAT FAILED", *(f"{r.case}: " + "; ".join([*r.failed, *([r.error] if r.error else [])]) for r in fails)]
    return "\n".join(lines)


def _write(out: Path, results: list[Result]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps([r.record() for r in results], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.txt").write_text(report(results) + "\n", encoding="utf-8")
