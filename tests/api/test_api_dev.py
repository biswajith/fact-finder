"""The developer report of a bid: the build, what each document's reading used, and what each Overview card's last run cost."""

import json

import pytest
from apikit import PDF_DOCUMENT, client, create_app, make_services, settings_for
from ledger_kit import MORE, make_bid

from fact_extractor.api.dev import LOG_LINE
from fact_extractor.store import Layout, write_json

BID = "/api/bids/b1"
BUILD_REPORT = {"run_id": "bid", "pages": 5, "seconds": {"total": 3.5}, "failed_calls": []}
DOC_REPORT = {"run_id": "r1", "pages": 3, "output_tokens": 120, "cache_hit_calls_2_to_n": 0.5, "calls": [
    {"name": "LABEL1", "kind": "label", "status": "ok", "seconds": 1.2, "usage": {"input_tokens": 1000, "output_tokens": 10}},
    {"name": "EXTRACT1", "kind": "extract", "status": "ok", "seconds": 2.0, "usage": {"input_tokens": 2500, "output_tokens": 110}},
    {"name": "NOUSAGE", "kind": "extract", "status": "failed", "seconds": 0.1}]}


def add_result(root, doc_id: str, result: str, report: dict | None, *, facts: bool = True) -> None:
    paths = Layout(root).result(doc_id, result)
    paths.folder.mkdir(parents=True, exist_ok=True)
    if facts:
        write_json(paths.facts, [])
    if report is not None:
        write_json(paths.report, report)


def app_over(tmp_path, documents=None, facts=MORE):
    bid = make_bid(tmp_path, facts, documents=documents)
    root = tmp_path / "runs"
    return bid, root, create_app(settings_for(root), make_services(root))


async def test_report_of_a_bid_with_no_documents(tmp_path):
    _, _, app = app_over(tmp_path)
    async with client(app) as c:
        r = await c.get(f"{BID}/report")
        assert r.status_code == 200
        assert r.json() == {"build": None, "documents": [], "cards": [], "cards_cost_usd": 0.0, "model": "gpt-6-luna", "problems": []}


async def test_report_shape_and_the_build(tmp_path):
    bid, _, app = app_over(tmp_path)
    write_json(bid.paths.report, BUILD_REPORT)
    async with client(app) as c:
        r = (await c.get(f"{BID}/report")).json()
        assert set(r) == {"build", "documents", "cards", "cards_cost_usd", "model", "problems"}
        assert r["build"] == BUILD_REPORT and r["documents"] == []


async def test_a_damaged_line_of_the_change_log_is_reported(tmp_path):
    bid, _, app = app_over(tmp_path)
    good = json.dumps({"id": "c1", "op": "edit"})
    bid.paths.corrections.parent.mkdir(parents=True, exist_ok=True)
    bid.paths.corrections.write_text(f"{good}\ngarbage\n{good}\n", encoding="utf-8")
    async with client(app) as c:
        r = await c.get(f"{BID}/report")
        assert r.json()["problems"] == [LOG_LINE.format(n=2)]


async def test_report_has_a_row_for_each_extracted_document(tmp_path):
    second = {**PDF_DOCUMENT, "no": 2, "doc_id": "addendum", "file": "2_a.pdf", "file_name": "a.pdf", "result": "r2"}
    third = {**PDF_DOCUMENT, "no": 3, "doc_id": "pending", "file": "3_p.pdf", "file_name": "p.pdf", "result": "", "status": "uploaded"}
    fourth = {**PDF_DOCUMENT, "no": 4, "doc_id": "lost", "file": "4_l.pdf", "file_name": "l.pdf", "result": "r4"}  # its result is gone
    _, root, app = app_over(tmp_path, [PDF_DOCUMENT, second, third, fourth])
    add_result(root, "doc", "r1", DOC_REPORT)
    add_result(root, "addendum", "r2", {})  # a result with an empty report
    add_result(root, "lost", "r4", None, facts=False)
    async with client(app) as c:
        rows = (await c.get(f"{BID}/report")).json()["documents"]
        assert [(r["no"], r["doc_id"]) for r in rows] == [(1, "doc"), (2, "addendum")]  # only a document that was read has a row
        first, empty = rows
        assert set(first) == {"no", "doc_id", "calls", "input_tokens", "output_tokens", "cost_usd", "report"}
        assert first["calls"] == 3 and first["input_tokens"] == 3500 and first["output_tokens"] == 120  # the call without usage adds none
        assert first["cost_usd"] == pytest.approx((3500 * 0.10 + 120 * 0.50) / 1e6)  # gpt-6-luna prices
        assert first["report"] == DOC_REPORT  # the stored report as it is
        assert isinstance(first["calls"], int) and isinstance(first["cost_usd"], float) and isinstance(empty["cost_usd"], float)
        assert (empty["calls"], empty["input_tokens"], empty["output_tokens"], empty["cost_usd"], empty["report"]) == (0, 0, 0, 0.0, {})


async def test_report_prices_a_document_at_the_model_it_was_read_with(tmp_path):
    from fact_extractor.llm.cost import CHAT
    other = "gpt-6.2-sol"
    price = CHAT[other]
    _, root, app = app_over(tmp_path, [PDF_DOCUMENT])
    add_result(root, "doc", "r1", {**DOC_REPORT, "model": other})  # the server's own model is gpt-6-luna
    async with client(app) as c:
        [row] = (await c.get(f"{BID}/report")).json()["documents"]
        assert row["cost_usd"] == pytest.approx((3500 * price.input + 120 * price.output) / 1e6)


async def test_report_counts_and_prices_the_relate_calls_of_a_document(tmp_path):
    _, root, app = app_over(tmp_path, [PDF_DOCUMENT])
    relate = {"name": "RELATE1", "kind": "relate", "status": "ok",
              "usage": {"input_tokens": 10_000, "cached_tokens": 4_000, "output_tokens": 200}}
    add_result(root, "doc", "r1", {**DOC_REPORT, "relate_calls": [relate]})
    async with client(app) as c:
        [row] = (await c.get(f"{BID}/report")).json()["documents"]
        assert (row["calls"], row["input_tokens"], row["output_tokens"]) == (4, 13_500, 320)
        reading = 3500 * 0.10 + 120 * 0.50
        assert row["cost_usd"] == pytest.approx((reading + 6_000 * 0.10 + 4_000 * 0.01 + 200 * 0.50) / 1e6)


async def test_report_of_a_document_with_facts_but_no_report_file(tmp_path):
    _, root, app = app_over(tmp_path, [PDF_DOCUMENT])
    add_result(root, "doc", "r1", None)
    async with client(app) as c:
        [row] = (await c.get(f"{BID}/report")).json()["documents"]
        assert (row["calls"], row["input_tokens"], row["output_tokens"], row["report"]) == (0, 0, 0, {})


async def test_report_reflects_a_changed_report_file(tmp_path):
    bid, _, app = app_over(tmp_path)
    async with client(app) as c:
        assert (await c.get(f"{BID}/report")).json()["build"] is None
        write_json(bid.paths.report, BUILD_REPORT)
        assert (await c.get(f"{BID}/report")).json()["build"] == BUILD_REPORT
        bid.paths.report.write_text("[1, 2]")  # not an object: no build report
        assert (await c.get(f"{BID}/report")).json()["build"] is None


async def test_report_takes_no_other_method(c):
    assert (await c.post(f"{BID}/report")).status_code in (404, 405)
    assert (await c.delete(f"{BID}/report")).status_code in (404, 405)
