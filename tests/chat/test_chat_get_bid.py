"""`get_bid`: the bid's own record in the bid chat (DECISIONS 9.53). The golden Durham bid; no model is called."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402
from chatkit import ctx_of, use  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.chat.bidrecord import bid_record  # noqa: E402
from fact_extractor.chat.tools import BY_NAME, READ_TOOLS, TOOLS, run_tool  # noqa: E402
from fact_extractor.ledger import Ledger  # noqa: E402
from fact_extractor.llm import Scripted, ToolCall  # noqa: E402
from fact_extractor.matrix import MatrixService  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402
from fact_extractor.chat.holder import ModelHolder  # noqa: E402


@pytest.fixture(scope="module")
def durham(tmp_path_factory):
    bid = Bid(Layout(load.new_runs_copy(tmp_path_factory.mktemp("durham"))), "durham")
    build(bid)
    return Ledger(bid)


async def test_get_bid_returns_the_record_of_the_golden_durham_bid(durham):
    ctx = ctx_of(durham, ModelHolder(Scripted()))
    got = await use(ctx, "get_bid")
    want = bid_record(durham, MatrixService(Scripted()))
    assert got == json.loads(json.dumps(want))
    assert (got["id"], got["status"], got["due"]["source"], got["due"]["value"]) == ("durham", "ready", "documents", "2024-06-10 14:00 ET")
    assert [d["type"] for d in got["documents"]] == ["call-transcript", "deal-notes", "rfp"]


async def test_get_bid_says_when_the_documents_are_being_read(durham):
    ctx = ctx_of(durham, ModelHolder(Scripted()))
    ctx.reading = True
    assert (await use(ctx, "get_bid"))["status"] == "reading"


async def test_get_bid_refuses_arguments_by_name(durham):
    ctx = ctx_of(durham, ModelHolder(Scripted()))
    run = await run_tool(ctx, ToolCall("c1", "get_bid", json.dumps({"bid": "durham", "details": True})))
    assert run.event["ok"] is False
    assert run.result["error"] == ("bad arguments: unknown argument bid; it takes no arguments: send {} | "
                                   "unknown argument details; it takes no arguments: send {}")


def test_get_bid_is_a_read_tool_that_changes_nothing_and_plan_outline_comes_after_it():
    assert [t.name for t in TOOLS][-5:] == ["get_bid", "plan_outline", "get_company_rules", "use_skill", "check_company_rules"] and "get_bid" in READ_TOOLS
    assert BY_NAME["get_bid"].changes == ()
