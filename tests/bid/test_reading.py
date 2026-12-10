"""`read_bid`, the one way a bid is read (the web's job, `bid run`, scripts/rebuild_bid.py): the Overview is laid out after a
new bid's first read only, what a later document changed is applied after the build, and the pictures and the purposes of the
blocks are asked with the reading's own call log. Scripted models only."""

from __future__ import annotations

import pytest
from apikit import ScriptedModels
from bidkit import NOTES, RULES, label_handler, new_bid, put
from conftest import ScriptedClient

from fact_extractor.api import reading
from fact_extractor.bid import process
from fact_extractor.bid.steps import StepEvent
from fact_extractor.extract.pictures import PictureReader
from fact_extractor.ledger import Ledger
from fact_extractor.summaries import arrangement


@pytest.fixture
def bid(tmp_path):
    bid = new_bid(tmp_path, "Ulster County actuarial")
    put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-08-14")
    return bid


def models(**kw) -> ScriptedModels:
    return ScriptedModels(ScriptedClient(label_handler(RULES)), **kw)


async def read(bid, **kw):
    return await reading.read_bid(bid, Ledger(bid), kw.pop("models", None) or models(), opts=process.Options(model="m"), decisions=None)


async def test_the_first_read_lays_the_overview_out(bid):
    assert arrangement.read(bid) is None
    n, failed = await read(bid)
    assert n and not failed
    assert arrangement.read(bid) is not None


async def test_a_later_read_does_not_lay_it_out_again(bid, monkeypatch):
    await read(bid)
    put(bid, NOTES + b"\nAnother line about the budget.\n", "later.md", playbook="deal-notes", issue_date="2026-08-20")
    laid: list[object] = []
    monkeypatch.setattr("fact_extractor.api.reading.plan_overview", laid.append)
    n, failed = await read(bid)
    assert n and not failed and laid == []


async def test_what_a_later_document_changed_is_applied_after_the_build(bid, monkeypatch):
    ledger, seen = Ledger(bid), []
    steps: list[StepEvent] = []
    monkeypatch.setattr(ledger, "apply_documents", lambda: seen.append([e.step for e in steps]) or [])
    await reading.read_bid(bid, ledger, models(), opts=process.Options(model="m", on_step=steps.append), decisions=None)
    assert len(seen) == 1 and "build" in seen[0]


async def test_purposes_and_pictures_are_asked_with_the_reads_call_log(bid, monkeypatch):
    opts_seen: list[process.Options] = []

    class Fake:
        def __init__(self, bid, client, store, *, opts):
            opts_seen.append(opts)

        async def run(self, decisions):
            return 0, []

    monkeypatch.setattr("fact_extractor.api.reading.BP.Reader", Fake)
    await read(bid)
    no_pictures = opts_seen[-1]
    assert no_pictures.purposes is not None and no_pictures.pictures is None and no_pictures.log is not None

    class Pictures:
        async def read_picture(self, *a, **k):
            raise AssertionError("not called")

    await read(bid, models=models(picture_client=Pictures()))  # type: ignore[arg-type]
    assert isinstance(opts_seen[-1].pictures, PictureReader)
