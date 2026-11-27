"""verify: code checks, then the Decisions API gate, then (large sources) a sweep of every other chunk, then the adjudicator.

Code checks and the gate pass or fail most items. The sweep and the gate's middle band send the unsure ones to the adjudicator.
"""

import asyncio
from collections import Counter, defaultdict

from langchain_core.messages import HumanMessage

from .adjudicating import adjudicate
from .checks import check_candidate
from .chunks import inside, render_chunk
from .deps import Deps, Round, State
from .gate import questions_for, shared_input, sweep_question, triage
from .messages import task_head
from .schemas import Chunk, Item, Task

Novelty = dict[tuple[str, str | None], list[str]]  # accepted inputs per (task, chunk), for the novelty question
SweepJob = tuple[Task, Chunk, list[Item]]
SweepHit = tuple[str, str, float]  # item id, chunk id, probability that the chunk changes the case


def _accepted_inputs(items: dict[str, Item]) -> tuple[dict[str, list[str]], Novelty]:
    by_task: dict[str, list[str]] = defaultdict(list)
    near: Novelty = defaultdict(list)
    for i in items.values():
        if i.status == "accepted" and i.candidate is not None:
            by_task[i.task_id].append(i.candidate.case_input)
            near[(i.task_id, i.chunk_id)].append(i.candidate.case_input)
    return by_task, near


def run_checks(rd: Round, batch: list[Item], accepted: dict[str, list[str]]) -> list[Item]:
    """Step 1, code checks. Returns the items that passed them; the rest are failed."""
    gated: list[Item] = []
    for item in batch:
        task = rd.task_of(item)
        assert item.candidate is not None
        errs = check_candidate(item.candidate, item, task, source=rd.deps.sources[task.source_id], accepted_inputs=accepted[task.id])
        item.history[-1].check_errors = errs
        if errs:
            item.status, item.history[-1].outcome = "failed", "failed"
        else:
            gated.append(item)
    return gated


async def _gate_group(rd: Round, group: list[Item], near: Novelty) -> None:
    deps, task = rd.deps, rd.task_of(group[0])
    prompt, source = deps.prompts[task.prompt_id], deps.sources[task.source_id]
    shared = shared_input(deps.view(source.id, group[0].span, group[0].aggregate), prompt)
    questions = {}
    seen = near[(task.id, group[0].chunk_id)][-30:] if task.mode == "cases" else []
    for n, item in enumerate(group):
        assert item.candidate is not None
        for k, q in questions_for(item, task, source, novelty=list(seen)).items():
            questions[f"c{n}_{k}"] = q
        if task.mode == "cases":
            seen.append(item.candidate.case_input)
    resp = await deps.brain.decide("gate", shared, questions)
    for n, item in enumerate(group):
        item.history[-1].gate = triage(resp, f"c{n}_", deps.cfg.gate)


async def gate_items(rd: Round, gated: list[Item], near: Novelty) -> None:
    """Step 2, the Decisions API gate, one request per (task, span)."""
    groups: dict[tuple[str, str], list[Item]] = defaultdict(list)
    for item in gated:
        groups[(item.task_id, f"{item.span.key()}|{item.aggregate}")].append(item)
    await asyncio.gather(*(_gate_group(rd, g, near) for g in groups.values()))


def _sweep_jobs(rd: Round, gated: list[Item]) -> tuple[list[Item], list[SweepJob]]:
    deps = rd.deps
    live = [i for i in gated if i.history[-1].gate and i.history[-1].gate.outcome != "fail" and not i.aggregate
            and deps.atlas[rd.task_of(i).source_id].large]  # aggregates already read the whole source, by code
    jobs: list[SweepJob] = []
    for task in rd.tasks.values():
        mine = [i for i in live if i.task_id == task.id]
        for c in deps.atlas[task.source_id].chunks if mine else []:
            if others := [i for i in mine if not inside(c, i.span)]:
                jobs.append((task, c, others))
    return live, jobs


async def _sweep_job(deps: Deps, job: SweepJob) -> list[SweepHit]:
    task, chunk, cands = job
    shared = [HumanMessage(render_chunk(deps.sources[task.source_id], chunk)), HumanMessage(task_head(deps, task))]
    resp = await deps.brain.decide("sweep", shared, {f"s{n}": sweep_question(i, task) for n, i in enumerate(cands)})
    hits: list[SweepHit] = []
    for n, i in enumerate(cands):
        a = resp.predicates.get(f"s{n}")
        if a is not None and a.probability >= deps.cfg.sweep.flag:
            hits.append((i.id, chunk.id, a.probability))
    return hits


def _flag(item: Item, flagged: dict[str, float]) -> None:
    """A chunk may contradict the case: the gate is no longer sure of it."""
    gate = item.history[-1].gate
    assert gate is not None
    gate.sweep = dict(sorted(flagged.items(), key=lambda kv: -kv[1]))
    gate.failing += [f"sweep: {cid} may contradict or change the answer (p={p:.2f})" for cid, p in list(gate.sweep.items())[:5]]
    gate.outcome = "unsure"


async def sweep(rd: Round, gated: list[Item]) -> int:
    """Step 3: on a large source, ask every other chunk whether it changes the case. Returns how many items were flagged."""
    if not rd.deps.cfg.sweep.enabled:
        return 0
    live, jobs = _sweep_jobs(rd, gated)
    flagged: dict[str, dict[str, float]] = defaultdict(dict)
    for hits in await asyncio.gather(*(_sweep_job(rd.deps, j) for j in jobs)):
        for item_id, chunk_id, p in hits:
            flagged[item_id][chunk_id] = p
    for i in live:
        if flagged.get(i.id):
            _flag(i, flagged[i.id])
    return len(flagged)


def settle(gated: list[Item]) -> list[Item]:
    """Step 4: pass or fail on the gate's outcome now. Returns the unsure ones, which go to the adjudicator."""
    unsure: list[Item] = []
    for item in gated:
        g = item.history[-1].gate
        assert g is not None
        if g.outcome == "pass":
            item.status, item.history[-1].outcome = "accepted", "accepted"
        elif g.outcome == "fail":
            item.status, item.history[-1].outcome = "failed", "failed"
        else:
            unsure.append(item)
    return unsure


def _log_round(rd: Round, batch: list[Item], *, unsure: int, flagged: int) -> None:
    counts = Counter(i.history[-1].outcome or "revised" for i in batch)
    rd.deps.log(f"round {rd.rnd}: verify {len(batch)}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) +
             f" ({unsure} adjudicated, {flagged} flagged by the sweep)")


async def verify(deps: Deps, state: State) -> dict[str, object]:
    rd = Round.of(deps, state)
    batch = [i for i in rd.items.values() if i.status == "verify"]
    accepted, near = _accepted_inputs(rd.items)
    gated = run_checks(rd, batch, accepted)
    await gate_items(rd, gated, near)
    flagged = await sweep(rd, gated)
    unsure = settle(gated)
    await asyncio.gather(*(adjudicate(rd, i) for i in unsure))
    _log_round(rd, batch, unsure=len(unsure), flagged=flagged)
    return rd.result()
