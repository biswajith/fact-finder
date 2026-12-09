"""The developer report of a bid: the build, what each document's reading used, and what each summary cost."""

import pytest
from apikit import PDF_DOCUMENT, client, create_app, make_services, settings_for
from ledger_kit import MORE, cite_all, make_bid

from fact_extractor.llm import Scripted
from fact_extractor.store import Layout, write_json
from fact_extractor.summaries import SummaryService, stored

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
        assert r.json() == {"build": None, "documents": [], "summaries": [], "summaries_cost_usd": 0.0, "cards": [], "cards_cost_usd": 0.0, "model": "gpt-6-luna"}


async def test_report_shape_and_the_build(tmp_path):
    bid, _, app = app_over(tmp_path)
    write_json(bid.paths.report, BUILD_REPORT)
    async with client(app) as c:
        r = (await c.get(f"{BID}/report")).json()
        assert set(r) == {"build", "documents", "summaries", "summaries_cost_usd", "cards", "cards_cost_usd", "model"}
        assert r["build"] == BUILD_REPORT and r["documents"] == [] and r["summaries"] == []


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


async def test_report_adds_up_what_the_summaries_cost(tmp_path):
    bid, _, app = app_over(tmp_path)
    stored.save_section(bid, "buyer", {"generated_at": "2026-01-01T00:00:00Z", "rows": [], "cost": {
        "input_tokens": 1200, "cached_tokens": 0, "output_tokens": 80, "seconds": 1.5, "cost_usd": 0.0123456789}})
    stored.save_section(bid, "dates", {"generated_at": "2026-01-02T00:00:00Z", "rows": [], "cost": {
        "input_tokens": 300, "cached_tokens": 100, "output_tokens": 20, "seconds": 0.5, "cost_usd": 0.01}})
    stored.save_section(bid, "gates", {"generated_at": "2026-01-03T00:00:00Z", "rows": [], "cost": None})  # no call was made
    stored.save_section(bid, "scoring", {"generated_at": "2026-01-03T00:00:00Z", "rows": [], "cost": {"input_tokens": 5, "cost_usd": None}})
    stored.save_section(bid, "contract", {"error": "boom"})
    async with client(app) as c:
        r = (await c.get(f"{BID}/report")).json()
        assert [s["key"] for s in r["summaries"]] == ["buyer", "dates", "scoring"]  # a section that cost nothing has no row
        buyer = r["summaries"][0]
        assert buyer == {"key": "buyer", "generated_at": "2026-01-01T00:00:00Z", "input_tokens": 1200, "cached_tokens": 0,
                         "output_tokens": 80, "seconds": 1.5, "cost_usd": 0.0123456789}
        assert r["summaries_cost_usd"] == 0.022346  # rounded to six places; a cost that is not a number counts as nothing


async def test_report_of_a_summary_the_app_wrote_with_a_model_that_logs_no_cost(tmp_path):
    make_bid(tmp_path, MORE)
    root = tmp_path / "runs"
    svc = make_services(root, summaries=SummaryService(Scripted(completions=cite_all)))
    async with client(create_app(settings_for(root), svc)) as c:
        await c.post(f"{BID}/summaries/generate", json={"sections": ["submission"]})
        await svc.summaries.wait_idle()
        r = (await c.get(f"{BID}/report")).json()
        assert r["summaries"] == [] and r["summaries_cost_usd"] == 0.0  # the scripted model logs no usage: no cost to show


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
