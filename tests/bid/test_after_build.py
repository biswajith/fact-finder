"""Reading a bid runs what follows the built facts (the `summaries` step: document changes applied, the Overview laid out) once
the build is done; a failure there never fails the reading."""

import pytest
from bidkit import FAST, NOTES, RULES, label_handler, new_bid, put
from conftest import ScriptedClient

from fact_extractor.bid import process
from fact_extractor.store import ResultStore


@pytest.fixture
def bid(tmp_path):
    bid = new_bid(tmp_path, "Ulster County actuarial")
    put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-08-14")
    return bid


def reader(bid, after_build, steps):
    opts = process.Options(cfg=FAST, on_step=steps.append, after_build=after_build)
    return process.Reader(bid, ScriptedClient(label_handler(RULES)), ResultStore(bid.layout), opts=opts)


async def test_the_step_runs_after_the_build(bid):
    steps, ran = [], []

    async def after_build():
        ran.append(bid.paths.facts.is_file())  # the facts are stored before it runs

    n, failed = await reader(bid, after_build, steps).run(None)
    assert n and not failed and ran == [True]
    assert [(e.step, e.status) for e in steps if e.step == "summaries"] == [("summaries", "running"), ("summaries", "done")]
    assert "summaries" not in bid.paths.report.read_text()  # the report does not carry it


async def test_a_failing_step_never_fails_the_reading(bid):
    async def boom():
        raise RuntimeError("no model")

    steps = []
    n, failed = await reader(bid, boom, steps).run(None)
    assert n and not failed and bid.paths.facts.is_file()
    assert [(e.step, e.status, e.detail) for e in steps if e.step == "summaries"] == [
        ("summaries", "running", ""), ("summaries", "failed", "no model")]
