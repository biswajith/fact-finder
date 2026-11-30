"""Shared by the extract tests: a small document, a scripted model, and one call that runs the pipeline."""

from __future__ import annotations

import pytest
from conftest import ScriptedClient, sample_pages, task_name

from fact_extractor import playbooks
from fact_extractor.domain.units import Tagged
from fact_extractor.extract import Config, Job, Result, extract
from fact_extractor.read import cut_pages, tag

RFP = playbooks.load("rfp")
FAST = Config(backoff_base=0, warmup_timeout=1)

LABELS = {
    "p1.1": "B", "p1.2": "S", "p1.3": "D", "p1.4": "D",
    "p2.1": "R", "p2.2": "R|risk", "p2.3": "R|post-award", "p2.t1r1": "=", "p2.t1r2": "R",
    "p3.1": "S", "p3.2": "X+D",
}
STATEMENTS = {
    "p1.3": "Proposals due: 2027-03-03 17:00 Eastern",
    "p2.1": "Support 900 concurrent users",  # 900 is not in the unit: the RFP's words are shown
    "p2.2": "Provide 24/7 support",
}


def tag_pages(doc_id: str, pages: list) -> Tagged:
    """The document of old-style page blocks, tagged for the model."""
    return tag(cut_pages(doc_id, pages))


@pytest.fixture
def doc() -> Tagged:
    return tag_pages("rfp-001", sample_pages())


def ids_of(req) -> list[str]:
    return [i.strip() for i in req.task.splitlines()[2].split(",")]


def scripted(labels=LABELS, statements=STATEMENTS, check="Q|Due 2027-03-03 vs 2027-03-05|p1.3,p3.2|\nEND|1\n", xref="END|0\n"):
    """A model that labels from `labels` (or a function of the request), states from `statements`, and answers
    CHECK and XREF with the given text."""
    def handler(req):
        kind = task_name(req)
        if kind == "CHECK":
            return check
        if kind == "XREF":
            return xref
        ids = ids_of(req)
        if kind == "LABEL":
            per_call = labels(req) if callable(labels) else labels
            return "\n".join(f"{i}|{per_call.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"
        return "\n".join(f"{i}|{statements.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"

    return ScriptedClient(handler)


async def run(doc: Tagged, client, cfg: Config = FAST, *, pb=RFP, **job) -> Result:
    """One document through the pipeline (deal "d"); `job` are the other fields of `Job`."""
    return await extract(doc, pb, client, job=Job("d", cfg, **job))
