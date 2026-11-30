"""finalize: writes golden.jsonl, needs_human.jsonl, coverage.json and the report."""

from .brain import model_for
from .coverage import CoverageReport, covered_by
from .deps import Deps, Round, State
from .messages import reasons
from .report import report
from .schemas import GoldenRecord, Item, Task

DONE = ("accepted", "dropped", "needs_human")


def _provenance(deps: Deps, task: Task, item: Item) -> dict[str, object]:
    assert item.candidate is not None
    final = item.history[-1]
    source, atlas = deps.sources[task.source_id], deps.atlas[task.source_id]
    return {
        "item": item.id,
        "chunk": item.chunk_id,
        "aggregate": item.aggregate,
        "instruction": item.instruction,
        "acceptance": item.acceptance,
        "attempts": item.attempts,
        "accepted_in_round": final.round,
        "written_by": final.by,
        "adjudicated": final.verdict is not None,
        "adjudicator_reasons": final.verdict.reasons if final.verdict else [],
        "gate_scores": final.gate.scores if final.gate else {},
        "agreement": final.gate.agreement if final.gate else None,
        "covers": sorted(covered_by(item, item.candidate.evidence, source, atlas=atlas)),
        "rationale": item.candidate.rationale,
        "models": {k: model_for(deps.cfg, k).model_dump() for k in ("plan", "work", "solve", "adjudicate")}
        | {"gate": deps.cfg.models.decisions},
    }


def golden_record(deps: Deps, task: Task, item: Item) -> GoldenRecord:
    assert item.candidate is not None
    return GoldenRecord(
        id=f"{task.id}#{item.id}",
        prompt_id=task.prompt_id,
        source_id=task.source_id,
        mode=task.mode,
        case_type=item.case_type,
        case_input=item.candidate.case_input,
        expected_output=item.candidate.expected_output,
        evidence=item.candidate.evidence,
        span=item.span,
        provenance=_provenance(deps, task, item),
    )


def _coverage_json(coverage: dict[str, CoverageReport]) -> dict[str, object]:
    return {k: {"ratio": round(c.ratio, 4), "covered": c.covered, "total": c.total, "by_kind": c.by_kind,
                "uncovered": [u.id for u in c.uncovered]} for k, c in coverage.items()}


def hand_over_unfinished(items: dict[str, Item]) -> None:
    """Whatever is still open when the rounds run out goes to a human."""
    for item in items.values():
        if item.status not in DONE:
            item.note = f"still {item.status} when rounds ran out; last: " + "; ".join(reasons(item))[:800]
            item.status = "needs_human"


async def finalize(deps: Deps, state: State) -> dict[str, object]:
    rd = Round.of(deps, state)
    items = rd.items
    hand_over_unfinished(items)
    golden = [golden_record(deps, rd.task_of(i), i) for i in items.values() if i.status == "accepted"]
    coverage = {t.id: deps.coverage(t, items) for t in rd.tasks.values()}
    deps.store.write_jsonl("golden.jsonl", golden)
    deps.store.write_jsonl("needs_human.jsonl", [i for i in items.values() if i.status == "needs_human"])
    deps.store.write_json("coverage.json", _coverage_json(coverage))
    deps.store.write_json("final.json", {"tasks": rd.tasks, "items": items})
    deps.store.write_json("usage.json", deps.brain.ledger.as_dict())
    deps.store.write_text("report.md", report(rd, coverage))
    deps.log(f"done: {len(golden)} golden record(s) in {deps.store.root / 'golden.jsonl'}")
    return rd.result()
