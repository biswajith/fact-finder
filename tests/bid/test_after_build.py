"""Reading a bid runs what is written from its built facts (the first five summaries) once the build is done."""

import pytest
from bidkit import FAST, NOTES, RULES, label_handler, new_bid, put
from conftest import ScriptedClient
from ledger_kit import cite_all

from fact_extractor.bid import process
from fact_extractor.ledger import Ledger
from fact_extractor.llm import Scripted
from fact_extractor.store import ResultStore
from fact_extractor.summaries import FIRST_FIVE, SummaryService, stored


@pytest.fixture
def bid(tmp_path):
    bid = new_bid(tmp_path, "Ulster County actuarial")
    put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-08-14")
    return bid


def reader(bid, svc, steps):
    ledger = Ledger(bid)
    opts = process.Options(cfg=FAST, on_step=steps.append, after_build=lambda: svc.build_missing(ledger))
    return process.Reader(bid, ScriptedClient(label_handler(RULES)), ResultStore(bid.layout), opts=opts)


async def test_the_first_five_sections_are_written_after_the_build(bid):
    steps = []
    model = Scripted(completions=cite_all)
    n, failed = await reader(bid, SummaryService(model), steps).run(None)
    assert n and not failed
    saved = stored.read(bid)["sections"]
    assert [k for k in FIRST_FIVE if k in saved] and "contract" not in saved and "requirements" not in saved  # those are on request
    assert [(e.step, e.status) for e in steps if e.step == "summaries"] == [("summaries", "running"), ("summaries", "done")]
    assert "summaries" not in bid.paths.report.read_text()  # the report no longer carries them


async def test_a_failing_summary_never_fails_the_reading(bid):
    def boom(system, user):
        raise RuntimeError("no model")

    steps = []
    n, failed = await reader(bid, SummaryService(Scripted(completions=boom)), steps).run(None)
    assert n and not failed and bid.paths.facts.is_file()
    assert any(s.get("error") for s in stored.read(bid)["sections"].values())  # kept on each section, to ask again
