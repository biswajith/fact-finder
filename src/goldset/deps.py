"""What every stage of the loop shares: the run's inputs, the model, the store, and the loop's state."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Self, TypedDict, TypeVar

from langchain_core.tools import BaseTool
from pydantic import BaseModel

from .brain import Brain
from .chunks import leaf_count, render_chunk_list
from .config import Config
from .coverage import Atlas, CoverageReport, covered_by, measure
from .profile import pattern, render_profile, within
from .query import query_tool
from .schemas import Item, PromptSpec, Source, Span, Task
from .sources import leaves, render_for_planner, render_span, resolve_pointer
from .store import RunStore

TM = TypeVar("TM", bound=BaseModel)

OPEN = ("pending", "verify")  # item statuses that still need work or verification


class State(TypedDict):
    round: int
    tasks: dict[str, Task]
    items: dict[str, Item]


def copy_items(items: dict[str, Item]) -> dict[str, Item]:
    return {k: v.model_copy(deep=True) for k, v in items.items()}


def task_items(items: dict[str, Item], task_id: str) -> list[Item]:
    return [i for i in items.values() if i.task_id == task_id]


def glossary_part(source: Source) -> list[str]:
    """The source's field glossary as a prompt section (none when it has no glossary)."""
    return [f"FIELD GLOSSARY ({source.glossary_id})\n{source.glossary.strip()}"] if source.glossary else []


@dataclass
class Deps:
    cfg: Config
    brain: Brain
    sources: dict[str, Source]
    prompts: dict[str, PromptSpec]
    atlas: dict[str, Atlas]  # by source id
    store: RunStore
    log: Callable[[str], None] = print
    _issued: int = 0
    _tools: dict[str, list[BaseTool]] = field(default_factory=dict)

    def tools(self, source_id: str) -> list[BaseTool]:
        """The query tool over one JSON source (none for text, or when tools are off)."""
        source = self.sources[source_id]
        if source.kind != "json" or not self.cfg.tools.query:
            return []
        if source_id not in self._tools:
            self._tools[source_id] = [query_tool(source.data, self.cfg.tools.max_result_chars)]
        return self._tools[source_id]

    async def call(self, stage: str, schema: type[TM], *, system: str, user: str, source_id: str) -> TM:
        tools = self.tools(source_id)
        if tools:
            return await self.brain.agent(stage, schema, system=system, user=user, tools=tools, max_tool_calls=self.cfg.tools.max_calls)
        return await self.brain.structured(stage, schema, system=system, user=user)

    def view(self, source_id: str, span: Span, aggregate: bool) -> str:
        """What a worker, the solver, the gate and the adjudicator see of the source for one item."""
        source = self.sources[source_id]
        if not aggregate or source.kind != "json":
            return render_span(source, span, self.cfg.render)
        root = span.pointer or ""
        node = resolve_pointer(source.data, root)
        stats = {p: s for p, s in self.atlas[source_id].stats.items() if within(p, pattern(root))}
        sample = "\n".join(f"{p} = {json.dumps(v, ensure_ascii=False)}" for p, v in list(leaves(node, root))[:40])
        parts = [f"SOURCE {source.id}: an aggregate case over {root or '(whole document)'} ({leaf_count(node)} leaves, too many "
                 "to show). Compute every count, sum, average or filter with the query_json tool; its root is the whole document.",
                 f"PROFILE OF {root or '(whole document)'}\n{render_profile(stats)}", f"SAMPLE (first leaves)\n{sample}"]
        return "\n\n".join(parts + glossary_part(source))

    def new_id(self) -> str:
        self._issued += 1
        return f"T-{self._issued:03d}"

    def target(self, task: Task) -> int:
        if task.mode == "reference":
            return 1
        return self.prompts[task.prompt_id].cases or self.cfg.dataset.cases_per_task

    def cap(self, task: Task) -> int:
        return self.cfg.dataset.max_items_large if self.atlas[task.source_id].large else self.cfg.dataset.max_items_per_task

    def coverage(self, task: Task, items: dict[str, Item]) -> CoverageReport:
        source, atlas = self.sources[task.source_id], self.atlas[task.source_id]
        hits: set[str] = set()
        for i in task_items(items, task.id):
            if i.status == "accepted" and i.candidate is not None:
                hits |= covered_by(i, i.candidate.evidence, source, atlas=atlas)
        return measure(atlas.units, hits)

    def overview(self, task: Task) -> str:
        """The source as a planner sees it: in full when it is one chunk, else its profile and chunk list."""
        source, atlas = self.sources[task.source_id], self.atlas[task.source_id]
        if not atlas.large:
            return render_for_planner(source, self.cfg.render)
        chunks = render_chunk_list(atlas.chunks, atlas.unit_counts())
        if source.kind == "json":
            head = (f"SOURCE {source.id} (JSON, {leaf_count(source.data)} leaves: too large to show; profile of every field pattern)\n"
                    f"{render_profile(atlas.stats)}")
            parts = [head, *glossary_part(source)]
        else:
            parts = [render_for_planner(source, self.cfg.render)]
        return "\n\n".join(parts + [f"CHUNKS\n{chunks}"])


@dataclass
class Round:
    """One pass of a stage over the loop's state: the shared deps, the round number, and the stage's own copy of tasks and items."""

    deps: Deps
    rnd: int
    tasks: dict[str, Task]
    items: dict[str, Item]

    @classmethod
    def of(cls, deps: Deps, state: State, *, rnd: int | None = None) -> Self:
        return cls(deps, state["round"] if rnd is None else rnd, state["tasks"], copy_items(state["items"]))

    def task_of(self, item: Item) -> Task:
        return self.tasks[item.task_id]

    def mine(self, task: Task) -> list[Item]:
        return task_items(self.items, task.id)

    def result(self) -> dict[str, object]:
        return {"items": self.items}
