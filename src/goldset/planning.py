"""plan: the planner writes a todo list per (prompt, source) task; code admits what it can use.

A source in one chunk is planned in one call. A larger one is planned in two levels: allocate a case budget
over the chunks from the source's profile, then plan each chunk with its full content.
"""

import asyncio

from . import prompts as P
from .admit import admit, whole_source
from .chunks import render_chunk
from .deps import Deps, Round, State, copy_items
from .coverage import CoverageReport, measure, render_units
from .messages import task_head
from .profile import render_profile
from .schemas import Allocation, Chunk, ChunkPlan, Task, TaskPlan

ChunkPlans = list[tuple[Chunk, int, ChunkPlan]]
Planned = TaskPlan | tuple[Allocation, ChunkPlans]


def spread(budgets: dict[str, int], total: int) -> dict[str, int]:
    """Trim a planner's per-chunk budget to the total, taking from the largest first."""
    out = {k: max(0, v) for k, v in budgets.items()}
    while sum(out.values()) > total:
        out[max(out, key=lambda k: (out[k], k))] -= 1
    return out


def _format_of(deps: Deps, task: Task) -> str:
    return deps.prompts[task.prompt_id].output_format or "decide from the prompt"


async def plan_small(deps: Deps, task: Task) -> TaskPlan:
    user = (f"{task_head(deps, task)}\n\n{deps.overview(task)}\n\nSettings: output_format = {_format_of(deps, task)}; "
            f"target cases in cases mode = {deps.target(task)}; at most {deps.cap(task)} items.")
    return await deps.brain.structured("plan", TaskPlan, system=P.PLANNER.format(cases=deps.target(task)), user=user)


async def _allocate(deps: Deps, task: Task, *, budget: int, uncovered: CoverageReport) -> Allocation:
    user = (f"{task_head(deps, task)}\n\n{deps.overview(task)}\n\nUNCOVERED UNITS (rarest first)\n"
            f"{render_units(uncovered.uncovered, deps.cfg.coverage.max_listed)}\n\n"
            f"Settings: output_format = {_format_of(deps, task)}; budget = {budget} cases.")
    return await deps.brain.structured("allocate", Allocation, system=P.ALLOCATOR.format(budget=budget), user=user)


def _chunk_user(deps: Deps, task: Task, alloc: Allocation, *, chunk: Chunk, focus: str) -> str:
    source, atlas = deps.sources[task.source_id], deps.atlas[task.source_id]
    todo = [u for u in measure(atlas.units, set()).uncovered if u.chunk_id == chunk.id]
    output_format = deps.prompts[task.prompt_id].output_format or alloc.output_format
    profile = render_profile(atlas.stats, 120) if atlas.stats else "(text source)"
    glossary = f"FIELD GLOSSARY\n{source.glossary.strip()}\n\n" if source.glossary else ""
    return (f"{task_head(deps, task)}\n\nMODE: cases; OUTPUT FORMAT: {output_format}\n\n"
            f"SOURCE PROFILE (whole document, for context)\n{profile}\n\n{render_chunk(source, chunk)}\n\n{glossary}"
            f"FOCUS FOR THIS CHUNK: {focus}\n\nUNCOVERED UNITS IN THIS CHUNK\n{render_units(todo, deps.cfg.coverage.max_listed)}")


async def _plan_chunk(deps: Deps, task: Task, alloc: Allocation, *, chunk: Chunk, n: int) -> tuple[Chunk, int, ChunkPlan]:
    focus = {b.chunk_id: b.focus for b in alloc.budgets}.get(chunk.id, "")
    user = _chunk_user(deps, task, alloc, chunk=chunk, focus=focus)
    return chunk, n, await deps.brain.structured("plan_chunk", ChunkPlan, system=P.CHUNK_PLANNER.format(n=n), user=user)


async def plan_large(deps: Deps, task: Task) -> tuple[Allocation, ChunkPlans]:
    atlas = deps.atlas[task.source_id]
    budget = min(deps.cap(task), max(deps.target(task), len(atlas.chunks)))
    alloc = await _allocate(deps, task, budget=budget, uncovered=measure(atlas.units, set()))
    if alloc.mode == "reference":
        return alloc, []
    by_id = {c.id: c for c in atlas.chunks}
    wanted = spread({b.chunk_id: b.cases for b in alloc.budgets if b.chunk_id in by_id}, budget)
    picks = [(by_id[cid], n) for cid, n in wanted.items() if n > 0]
    return alloc, list(await asyncio.gather(*(_plan_chunk(deps, task, alloc, chunk=c, n=n) for c, n in picks)))


async def _plan_task(deps: Deps, task: Task) -> Planned:
    return await (plan_large(deps, task) if deps.atlas[task.source_id].large else plan_small(deps, task))


def _admit_small(rd: Round, task: Task, res: TaskPlan) -> None:
    deps = rd.deps
    prompt, source = deps.prompts[task.prompt_id], deps.sources[task.source_id]
    task.mode, task.rationale = res.mode, res.mode_rationale
    task.output_format = prompt.output_format or res.output_format
    planned = res.items[:1] if res.mode == "reference" else res.items
    if not admit(rd, task, planned) and res.mode == "reference":
        admit(rd, task, [whole_source(source)])  # no usable span from the planner


def _admit_large(rd: Round, task: Task, res: tuple[Allocation, ChunkPlans]) -> None:
    deps, (alloc, plans) = rd.deps, res
    source = deps.sources[task.source_id]
    task.mode, task.rationale = alloc.mode, alloc.mode_rationale
    task.output_format = deps.prompts[task.prompt_id].output_format or alloc.output_format
    if alloc.mode == "reference":
        deps.log(f"  {task.id}: reference mode on a source of {len(deps.atlas[source.id].chunks)} chunks; "
                 "the worker sees a capped view and the sweep checks the rest")
        admit(rd, task, [whole_source(source)])
    for chunk, n, cp in plans:
        admit(rd, task, cp.items, limit=n, chunk=chunk)  # validate first, then take up to n
    if alloc.mode == "cases" and alloc.aggregates:
        admit(rd, task, [a.model_copy(update={"aggregate": True}) for a in alloc.aggregates])


def _log_plan(rd: Round, task: Task) -> None:
    mine = rd.mine(task)
    n_agg = sum(i.aggregate for i in mine)
    rd.deps.log(f"plan  {task.id}: {task.mode}, {len(mine)} item(s) over {len({i.chunk_id for i in mine} - {None})} chunk(s)"
             + (f", {n_agg} aggregate" if n_agg else ""))


async def plan(deps: Deps, state: State) -> dict[str, object]:
    tasks = {k: v.model_copy() for k, v in state["tasks"].items()}
    rd = Round(deps, state["round"], tasks, copy_items(state["items"]))
    order = list(tasks.values())
    results = await asyncio.gather(*(_plan_task(deps, t) for t in order))
    for task, res in zip(order, results):  # admitted in task order, so ids are stable across re-runs
        if isinstance(res, TaskPlan):
            _admit_small(rd, task, res)
        else:
            _admit_large(rd, task, res)
        _log_plan(rd, task)
    deps.store.write_json("plan.json", {"tasks": tasks, "items": rd.items})
    return {"tasks": tasks, "items": rd.items}
