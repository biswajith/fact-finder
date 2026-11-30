"""The self-correcting loop as a LangGraph graph.

    plan -> work -> verify -> reconcile --(open items and rounds left)--> work
                                        \\-------------(otherwise)------> finalize

plan       planner (reasoning) writes a todo list per (prompt, source) task. A source cut into
           several chunks is planned in two levels: allocate a case budget over the chunks from
           the source's profile, then plan each chunk with its full content.
work       Luna workers make a candidate per open item; a blind solver answers the same case
verify     code checks -> Decisions API gate -> Decisions sweep of every other chunk (large
           sources) -> reasoning adjudicator for the unsure ones
reconcile  code sends items out of attempts to a human; the planner retries, rewrites, splits
           or drops the rest and adds items for the coverage units still uncovered
finalize   writes golden.jsonl, needs_human.jsonl, coverage.json and the report

The planner proposes, code disposes: ids, spans, caps, attempt budgets, coverage and "done" are code.
Each stage is a function in its own module; this module only wires them together.
"""

from typing import Literal, Protocol

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .deps import OPEN, Deps, State
from .finalizing import finalize
from .planning import plan
from .reconciling import reconcile
from .verifying import verify
from .working import work


class Stage(Protocol):
    async def __call__(self, deps: Deps, state: State) -> dict[str, object]: ...


class Node(Protocol):
    async def __call__(self, state: State) -> dict[str, object]: ...


NODES: dict[str, Stage] = {"plan": plan, "work": work, "verify": verify, "reconcile": reconcile, "finalize": finalize}
EDGES = (("plan", "work"), ("work", "verify"), ("verify", "reconcile"))


def _node(deps: Deps, stage: Stage) -> Node:
    async def run(state: State) -> dict[str, object]:
        return await stage(deps, state)

    return run


def route(deps: Deps, state: State) -> Literal["work", "finalize"]:
    open_ = any(i.status in OPEN for i in state["items"].values())
    return "work" if open_ and state["round"] < deps.cfg.loop.max_rounds else "finalize"


def build_graph(deps: Deps) -> CompiledStateGraph[State, None, State, State]:
    g = StateGraph(State)
    for name, stage in NODES.items():
        g.add_node(name, _node(deps, stage))
    g.add_edge(START, "plan")
    for a, b in EDGES:
        g.add_edge(a, b)

    def after_reconcile(state: State) -> Literal["work", "finalize"]:
        return route(deps, state)

    g.add_conditional_edges("reconcile", after_reconcile)
    g.add_edge("finalize", END)
    return g.compile()
