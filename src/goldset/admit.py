"""Code-side acceptance of what the planner proposes: the planner proposes, code disposes."""

from .chunks import chunk_of, inside, span_size
from .deps import Deps, Round
from .schemas import Chunk, Item, PlannedItem, Source, Span, Task
from .sources import span_error


def whole_source(source: Source) -> PlannedItem:
    """The one item of a reference task, when the planner gave no usable span."""
    n = len(source.text.splitlines())
    text = source.kind == "text"
    return PlannedItem(span_start_line=1 if text else None, span_end_line=n if text else None, span_pointer=None if text else "",
                       case_type="reference_output", instruction="Write the reference output for the whole source.",
                       acceptance=["The output covers everything the task prompt asks for."], aggregate=False)


def _span_of(source: Source, planned: PlannedItem) -> Span:
    span = planned.span()
    return Span(pointer="") if source.kind == "json" and span.pointer is None else span


def _worker_limit(deps: Deps, source: Source) -> int:
    """The most a worker may be given of one source: JSON leaves, or twice a text chunk."""
    return deps.cfg.render.max_json_leaves if source.kind == "json" else 2 * deps.cfg.chunking.text_max_chars


def _span_problem(deps: Deps, task: Task, planned: PlannedItem, *, span: Span, chunk: Chunk | None) -> str | None:
    """Why a planned span cannot be used: it does not exist, is outside its chunk, or is too big to read."""
    source = deps.sources[task.source_id]
    if (err := span_error(source, span)) is not None:
        return err
    if chunk is not None and not inside(chunk, span):
        return f"span {span.key()} is outside chunk {chunk.id}"
    if task.mode == "cases" and not (planned.aggregate and source.kind == "json"):  # aggregates are computed by the tool, not read
        size, most = span_size(source, span), _worker_limit(deps, source)
        if size > most:
            return f"span {span.key()} is too large for a worker ({size} > {most})"
    return None


def _room(rd: Round, task: Task, limit: int | None) -> int:
    room = rd.deps.cap(task) - len(rd.mine(task))
    return room if limit is None else min(room, limit)


def admit(rd: Round, task: Task, planned: list[PlannedItem], *, parent: str | None = None,
          limit: int | None = None, chunk: Chunk | None = None) -> list[str]:
    """Add the planned items that have a valid span, fit a worker, sit inside their chunk and fit under the cap."""
    deps = rd.deps
    source, atlas = deps.sources[task.source_id], deps.atlas[task.source_id]
    room = _room(rd, task, limit)
    added: list[str] = []
    for p in planned:
        span = _span_of(source, p)
        if (err := _span_problem(deps, task, p, span=span, chunk=chunk)) is not None:
            deps.log(f"  {task.id}: planner item skipped ({err})")
            continue
        if len(added) >= room:
            if limit is None or room < limit:
                deps.log(f"  {task.id}: item cap reached, {len(planned) - len(added)} planned item(s) not added")
            break
        aggregate = p.aggregate and source.kind == "json"
        iid = deps.new_id()
        rd.items[iid] = Item(id=iid, task_id=task.id, span=span, case_type=p.case_type, instruction=p.instruction,
                          acceptance=p.acceptance[:5], parent=parent, aggregate=aggregate,
                          chunk_id=None if aggregate else chunk.id if chunk else chunk_of(atlas.chunks, span))
        added.append(iid)
    return added
