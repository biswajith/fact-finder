"""The compliance matrix in the chat: reading it, placing, answering and excluding rows, and a plan that lists the rows
it changes. Offline: the bid is the one the matrix tests read and draft with a scripted model (tests/bid/test_matrix.py)."""

import sys
from pathlib import Path

import pytest
from chatkit import tool

from fact_extractor.chat.ctx import Ctx
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.guards import check_listed, unmade
from fact_extractor.chat.plan import Change, why_ask
from fact_extractor.chat.tools_matrix import rows_of
from fact_extractor.chat.tools_plan import plan_changes
from fact_extractor.ledger import BadRequest, Ledger
from fact_extractor.matrix import MatrixService
from fact_extractor.summaries import SummaryService

sys.path.insert(0, str(Path(__file__).parents[1] / "bid"))
from test_matrix import read_bid  # noqa: E402


@pytest.fixture
async def ctx(tmp_path):
    bid, model = await read_bid(tmp_path)
    ledger = Ledger(bid)
    c = Ctx(ledger, SummaryService(model))
    assert (await tool(c, "get_matrix"))["drafted"] is False  # nothing drafted: the chat sends the customer to the page
    await MatrixService(model).draft(ledger)
    return c


def row_of(got, ref):
    return next(r for r in got["rows"] if r["ref"] == ref)


async def test_get_matrix_gives_the_places_by_code_and_the_rows(ctx):
    got = await tool(ctx, "get_matrix")
    assert [p.split(" = ")[0] for p in got["places"]] == ["P1", "P2", "ALL", "NONE"]
    assert got["places"][0].startswith("P1 = Section 1: ")
    assert got["counts"]["matrix"] == len(got["rows"]) > 0
    row = row_of(got, "3. Requirements")
    assert row["id"] and row["text"] and row["places"] and row["status"] != "confirmed"
    assert (await tool(ctx, "get_matrix", {"query": "zzz-nowhere"}))["rows"] == []
    placed = row["places"][0]
    assert all(placed in r["places"] for r in (await tool(ctx, "get_matrix", {"place": placed}))["rows"])
    with pytest.raises(ToolError, match="no place P9"):
        await tool(ctx, "get_matrix", {"place": "P9"})


async def test_rows_are_placed_answered_and_excluded_as_the_page_does(ctx):
    row = row_of(await tool(ctx, "get_matrix"), "3. Requirements")
    done = await tool(ctx, "place_matrix_rows", {"row_ids": [row["id"]], "places": ["p2"], "reason": "the customer said"})
    assert done["changed"] == 1
    row = row_of(await tool(ctx, "get_matrix"), "3. Requirements")
    assert row["places"] == ["P2"] and row["status"] == "confirmed"
    entry = ctx.ledger.log()[-1]
    assert entry["source"] == "chat" and entry["fields"]["label"].startswith("3. Requirements")

    await tool(ctx, "answer_matrix_rows", {"row_ids": [row["id"]], "answer": "partial", "comment": "Phase 2"})
    await tool(ctx, "answer_matrix_rows", {"row_ids": [row["id"]], "answer": "comply"})
    row = row_of(await tool(ctx, "get_matrix"), "3. Requirements")
    assert (row["answer"], row["comment"]) == ("comply", "Phase 2")  # a comment left out is kept

    await tool(ctx, "exclude_matrix_rows", {"row_ids": [row["id"]]})
    assert [r["id"] for r in (await tool(ctx, "get_matrix", {"show": "excluded"}))["rows"]] == [row["id"]]
    await tool(ctx, "exclude_matrix_rows", {"row_ids": [row["id"]], "include": True})
    assert (await tool(ctx, "get_matrix", {"show": "excluded"}))["rows"] == []


async def test_a_wrong_row_or_place_writes_nothing(ctx):
    row = row_of(await tool(ctx, "get_matrix"), "3. Requirements")
    before = len(ctx.ledger.log())
    with pytest.raises(ToolError, match="no row nope"):
        await tool(ctx, "place_matrix_rows", {"row_ids": [row["id"], "nope"], "places": ["P1"]})
    with pytest.raises(ToolError, match="no place P7"):
        await tool(ctx, "place_matrix_rows", {"row_ids": [row["id"]], "places": ["P7"]})
    with pytest.raises(BadRequest, match="no other place"):
        await tool(ctx, "place_matrix_rows", {"row_ids": [row["id"]], "places": ["P1", "NONE"]})
    assert len(ctx.ledger.log()) == before


async def test_a_plan_lists_the_rows_it_changes_and_waits_for_several(ctx):
    rows = (await tool(ctx, "get_matrix"))["rows"]
    listed = plan_changes(ctx, [{"op": "matrix", "id": rows[0]["id"]}])
    assert listed == [Change("matrix", rows[0]["id"])]
    with pytest.raises(ToolError, match="no matrix row nope"):
        plan_changes(ctx, [{"op": "matrix", "id": "nope"}])
    ctx.plan, ctx.plan_changes = [], {rows[0]["id"]}
    check_listed(ctx, "place_matrix_rows", {"row_ids": [rows[0]["id"]]})
    with pytest.raises(ToolError, match="not in the changes the plan lists"):
        check_listed(ctx, "answer_matrix_rows", {"row_ids": [rows[0]["id"], rows[1]["id"]]})
    assert why_ask("risky", listed) == ""
    assert why_ask("risky", [Change("matrix", "a"), Change("matrix", "b")]) == "it changes 2 matrix rows"


def test_a_query_names_rows_by_the_buyers_ids_or_else_by_their_words():
    from fact_extractor.chat.tools_matrix import _found
    from fact_extractor.matrix import Row

    def row(ref, words):
        return Row(key=ref, block="b", doc_no=1, ref=ref, text=words, units=())

    rows = [row("M-1", "Hosted in the United States."), row("M-2", "A current SOC 2 report."),
            row("R-07", "Track status, deadlines, and workload across projects.")]
    assert [r.ref for r in _found(rows, "M-1 M-2", "")] == ["M-1", "M-2"]  # several IDs in one query
    assert [r.ref for r in _found(rows, "r-07 tracking deadlines", "")] == ["R-07"]  # the ID wins over the words
    assert [r.ref for r in _found(rows, "tracking deadlines", "")] == ["R-07"]  # every word, in some form
    assert _found(rows, "tracking invoices", "") == []


async def test_a_listed_row_no_tool_changed_is_unmade(ctx):
    """matrix-confirm (2026-12-02): the plan listed rows to confirm and the answer said they were, with no tool call. A row
    counts as changed only when an entry of this turn changes it; the reply names a row by the buyer's ID."""
    rows = (await tool(ctx, "get_matrix"))["rows"]
    first, second = rows[0]["id"], rows[1]["id"]
    ctx.log_start = len(ctx.ledger.log())
    ctx.plan, ctx.plan_changes = [], {first, second}
    assert unmade(ctx) == sorted([first, second])
    await tool(ctx, "place_matrix_rows", {"row_ids": [first], "places": ["P1"], "reason": "the customer confirmed"})
    assert unmade(ctx) == [second]
    assert rows_of(ctx)[second] == rows[1]["ref"]
