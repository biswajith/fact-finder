"""A reasoning adjudicator settles the items the gate was unsure about."""

from . import prompts as P
from .chunks import render_chunk
from .deps import Deps, Round
from .messages import bullets, item_block, mode_head
from .schemas import Attempt, Item, Task, Verdict


def adjudicator_user(deps: Deps, task: Task, item: Item) -> str:
    """The item, its source, the passages the sweep flagged, the candidate, the blind answer and the gate's concerns."""
    source = deps.sources[task.source_id]
    last = item.history[-1]
    assert item.candidate is not None and last.gate is not None
    by_id = {c.id: c for c in deps.atlas[source.id].chunks}
    passages = [render_chunk(source, by_id[cid]) for cid in list(last.gate.sweep)[: deps.cfg.sweep.max_passages]]
    elsewhere = "PASSAGES FROM ELSEWHERE IN THE SOURCE\n" + "\n\n".join(passages) + "\n\n" if passages else ""
    blind = item.blind.model_dump_json(indent=1) if item.blind else "(none)"
    return (f"{mode_head(deps, task)}\n\n{item_block(item)}\n\n{deps.view(source.id, item.span, item.aggregate)}\n\n{elsewhere}"
            f"CANDIDATE:\n{item.candidate.model_dump_json(indent=1)}\n\nINDEPENDENT ANSWER:\n{blind}\n\n"
            f"VERIFIER CONCERNS:\n{bullets(last.gate.failing)}")


def apply_verdict(rd: Round, item: Item, verdict: Verdict) -> None:
    last = item.history[-1]
    last.verdict = verdict
    if verdict.decision == "accept":
        item.status, last.outcome = "accepted", "accepted"
    elif verdict.decision == "revise" and verdict.corrected is not None:
        fixed = verdict.corrected.model_copy(update={"case_input": ""}) if rd.task_of(item).mode == "reference" else verdict.corrected
        last.outcome = "revised"
        item.candidate, item.attempts = fixed, item.attempts + 1
        item.history.append(Attempt(round=rd.rnd, by="adjudicator", candidate=fixed))
        item.status = "verify"  # a correction is a new candidate: it is verified like any other
    else:
        item.status, last.outcome = "failed", "failed"


async def adjudicate(rd: Round, item: Item) -> None:
    task = rd.task_of(item)
    user = adjudicator_user(rd.deps, task, item)
    verdict = await rd.deps.call("adjudicate", Verdict, system=P.ADJUDICATOR, user=user, source_id=task.source_id)
    apply_verdict(rd, item, verdict)
