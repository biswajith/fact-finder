"""work: workers make a candidate per open item, and a blind solver answers the same case."""

import asyncio

from . import prompts as P
from .deps import OPEN, Deps, Round, State
from .messages import bullets, item_block, mode_head, task_head
from .schemas import Attempt, BlindAnswer, Candidate, Item


def worker_user(rd: Round, item: Item, view: str) -> str:
    """The worker's message: the item, its source view, and what earlier attempts got wrong."""
    user = f"{mode_head(rd.deps, rd.task_of(item))}\n\n{item_block(item)}\n\n{view}"
    if item.feedback:
        user += "\n\nFEEDBACK FROM EARLIER ATTEMPTS (fix all of it):\n" + bullets(item.feedback)
    if item.candidate is not None:
        user += f"\n\nPREVIOUS CANDIDATE (rejected):\n{item.candidate.model_dump_json(indent=1)}"
    return user


async def _write_candidate(rd: Round, item: Item, view: str) -> None:
    task = rd.task_of(item)
    user = worker_user(rd, item, view)
    cand = await rd.deps.call("work", Candidate, system=P.WORKER, user=user, source_id=task.source_id)
    if task.mode == "reference":
        cand = cand.model_copy(update={"case_input": ""})
    item.candidate, item.attempts = cand, item.attempts + 1
    item.history.append(Attempt(round=rd.rnd, by="worker", candidate=cand))
    item.status = "verify"


async def _solve_blind(rd: Round, item: Item, view: str) -> None:
    task, candidate = rd.task_of(item), item.candidate
    assert candidate is not None
    case = candidate.case_input or "(reference mode: produce the output for the whole source)"
    user = f"{task_head(rd.deps, task)}\n\n{view}\n\nCASE INPUT:\n{case}"
    item.blind = await rd.deps.call("solve", BlindAnswer, system=P.SOLVER, user=user, source_id=task.source_id)
    item.blind_for = candidate.case_input


async def _work_item(rd: Round, item: Item) -> None:
    view = rd.deps.view(rd.task_of(item).source_id, item.span, item.aggregate)
    if item.status == "pending":
        await _write_candidate(rd, item, view)
    assert item.candidate is not None
    if item.blind is None or item.blind_for != item.candidate.case_input:
        await _solve_blind(rd, item, view)


async def work(deps: Deps, state: State) -> dict[str, object]:
    rd = Round.of(deps, state, rnd=state["round"] + 1)
    todo = [i for i in rd.items.values() if i.status in OPEN]
    await asyncio.gather(*(_work_item(rd, i) for i in todo))
    deps.log(f"round {rd.rnd}: work {len(todo)} item(s)")
    return {"round": rd.rnd, **rd.result()}
