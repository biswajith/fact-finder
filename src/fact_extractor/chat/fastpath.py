"""A plan answered from its lookups: one step, the answer, written by compose at once (DECISIONS 9.26).

A read-only question used to pay for carrying its plan out: a loop call that read again the facts planning had read, one
that only ticked the steps, and a draft that compose replaced (about 4 s of a 14 s turn on a test bid). When the planner says the
message only asks for information and its lookups hold the answer (`answer_only`, a closed answer), code checks the rest
and, only when every check holds, has compose write the answer straight after the plan is shown:

- the plan is one step, came from `propose_plan` while exploring, lists no change and assumes nothing;
- there is a compose step;
- at least one fact was read in full this turn, and every fact the step and findings name was: a row with its ID and its
  text, from get_fact or a search hit (a `sent_before` stub, or an ID seen only in a hit's point, does not count).

A plan that lists no change may still add a fact or raise a conflict (`plan.CHANGE_OPS`), so `answer_only` is what says the
message changes nothing; any doubt carries the plan out as before.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Sequence

from ..domain.ids import FACT_ID, FACT_ID_LOOSE
from ..domain.records import Rec, recs
from ..domain.types import Json
from ..llm import ChatMessage
from .ctx import Proposal

_FACT_ID = re.compile(rf"\b{FACT_ID}\b")
_NAMED_ID = re.compile(rf"\b{FACT_ID_LOOSE}\b")
CARRY_MAX = 40  # facts handed over to the next message: a dates turn on a test bid read about 40


def _rows(result: Json) -> Iterator[Rec]:
    """The fact rows of a tool result: get_fact's fact or facts, search's hits (one query or several)."""
    if not isinstance(result, dict):
        return
    yield result
    yield from recs(result, "facts")
    yield from recs(result, "hits")
    for one in recs(result, "results"):
        yield from recs(one, "hits")


def read_in_full(messages: Sequence[ChatMessage]) -> list[str]:
    """The facts a tool returned in full this turn, in the order they were read: a row with its ID and its text, not a
    `sent_before` stub."""
    out: dict[str, None] = {}
    for m in messages:
        if m.get("role") != "tool":
            continue
        try:
            result: Json = json.loads(str(m.get("content") or ""))
        except ValueError:
            continue
        for row in _rows(result):
            fid, line = row.get("fact_id"), row.get("text")
            if isinstance(fid, str) and isinstance(line, str) and line and not row.get("sent_before"):
                out[fid] = None
    return list(out)


def answers_now(proposed: Proposal, explored: Sequence[ChatMessage], *, composing: bool) -> bool:
    """Every check for answering the plan at once holds (see the module docstring)."""
    if not (proposed.answer_only and composing and len(proposed.steps) == 1 and not proposed.changes and not proposed.assumed):
        return False
    read = set(read_in_full(explored))
    named = set(_FACT_ID.findall(" ".join([*proposed.steps, proposed.findings])))
    return bool(read) and named <= read


def carried_ids(explored: Sequence[ChatMessage], named_in: Sequence[str]) -> list[str]:
    """The facts planning read in full that the next message gets again (DECISIONS 9.32): those the texts `named_in` (the steps,
    the findings, the question) name first, then the rest in the order they were read; at most CARRY_MAX."""
    read = read_in_full(explored)
    named = set(_NAMED_ID.findall(" ".join(named_in)))
    return ([i for i in read if i in named] + [i for i in read if i not in named])[:CARRY_MAX]
