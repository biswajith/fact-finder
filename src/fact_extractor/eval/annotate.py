"""The second annotator: a model labels the sampled units on its own, to fill `second` in a label file.

It gets the category definitions of the playbook, the whole tagged document and the IDs to label, and nothing of the extractor:
not its prompt, not its labels, not its votes. One call labels up to `PER_CALL` units. The model should be a different, stronger one
than the extractor's when the account has one (`FACT_EXTRACTOR_ANNOTATOR_MODEL`); the caller says which model it passed and the
reasoning effort is `EFFORT`. What it writes is a second opinion, never the answer: a person's `human` column is.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace

from ..domain.ids import prompt_hash
from ..domain.units import Tagged
from ..extract.calls import ask
from ..llm import LLMClient, Request
from ..playbooks import Playbook
from ..playbooks.definitions import definition
from ..text.templates import fill as fill_slots
from ..text.templates import load
from .label_file import CONTINUES, NONE, LabelFile, Row, clean_cell

PER_CALL = 50
EFFORT = "high"
MAX_OUTPUT_TOKENS = 20000  # reasoning tokens count against it
TIMEOUT = 600.0

SYSTEM = load("fact_extractor.eval", "prompts/system.md", slots=("cats", "order", "continues", "none"))
TASK = load("fact_extractor.eval", "prompts/task.md", slots=("count", "ids", "codes", "continues", "none"))


@dataclass(frozen=True)
class Opinion:
    label: str  # a label cell: codes joined by /, `-` or `=`
    sure: bool


def codes_of(pb: Playbook) -> tuple[str, ...]:
    """The codes a unit can have: the playbook's, without Q (a contradiction is two places, not a unit's label)."""
    return tuple(c for c in pb.codes if c != "Q")


def system_prompt(pb: Playbook) -> str:
    cats = "\n".join(definition(c) for c in codes_of(pb))
    return fill_slots(SYSTEM, cats=cats, order=", ".join(pb.precedence), continues=CONTINUES, none=NONE)


def task_text(ids: Sequence[str], pb: Playbook) -> str:
    return fill_slots(TASK, count=str(len(ids)), ids=", ".join(ids), codes=", ".join(codes_of(pb)), continues=CONTINUES, none=NONE)


def annotate_prompt(pb: Playbook) -> str:
    """Which wording the second annotator is asked with for this playbook."""
    return prompt_hash(system_prompt(pb), task_text(["p1.1", "p1.2"], pb))


def parse(text: str, ids: Sequence[str], pb: Playbook) -> dict[str, Opinion]:
    """The opinion on each unit asked about; a line for another unit or with a label that is none is dropped."""
    want = set(ids)
    out: dict[str, Opinion] = {}
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        uid = p[0].strip("[]")
        if len(p) < 2 or uid not in want:
            continue
        try:
            out[uid] = Opinion(clean_cell(p[1], codes_of(pb)), (p[2].upper() if len(p) > 2 else "N") == "Y")
        except ValueError:
            continue
    return out


def batches(ids: Sequence[str], size: int = PER_CALL) -> list[list[str]]:
    return [list(ids[i:i + size]) for i in range(0, len(ids), size)]


@dataclass(frozen=True)
class Annotator:
    """What the second annotator reads and calls: the document, the playbook's categories and the model."""

    doc: Tagged
    pb: Playbook
    client: LLMClient

    async def _one(self, ids: list[str]) -> dict[str, Opinion]:
        request = Request(system_prompt(self.pb), self.doc.text, task_text(ids, self.pb), effort=EFFORT,
                          max_output_tokens=MAX_OUTPUT_TOKENS)
        text = await ask(self.client, request, timeout=TIMEOUT)
        return parse(text, ids, self.pb) if text else {}

    async def annotate(self, ids: Sequence[str]) -> dict[str, Opinion]:
        """The opinions on `ids`. A unit the model did not answer, or whose call failed, is asked once more in a second round."""
        got: dict[str, Opinion] = {}
        for _ in range(2):
            todo = [u for u in ids if u not in got]
            if not todo:
                break
            for part in await asyncio.gather(*(self._one(b) for b in batches(todo))):
                got.update(part)
        return got


def fill(file: LabelFile, opinions: dict[str, Opinion]) -> LabelFile:
    """The file with `second` and `unsure` set from the opinions (a unit with none is left as it was)."""
    rows: list[Row] = []
    for r in file.rows:
        o = opinions.get(r.unit_id)
        rows.append(r if o is None else replace(r, second=o.label, unsure="" if o.sure else "1"))
    return LabelFile(dict(file.meta), rows)
