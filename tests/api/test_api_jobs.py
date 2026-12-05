"""The job routes: the plan of reading a bid (with its cost estimate), starting the job, and watching it. Offline: the reading
and small models are scripted."""

import csv
import io
import json
import threading

import pytest
from apikit import client
from apikit_bids import (ADDENDUM, CALL, NOTES, handler, keyless_app, make_app, process_bid, ready_bid, upload,
                         wait_job)
from conftest import ScriptedClient, task_name

from fact_extractor.bid import process
from fact_extractor.bid.manifest import Bid
from fact_extractor.bid.stored import stored_of
from fact_extractor.store import Layout


@pytest.fixture
def root(tmp_path):
    return tmp_path / "runs"


@pytest.fixture
def model():
    return ScriptedClient(handler)


@pytest.fixture
async def c(root, model):
    async with client(make_app(root, reader=model)) as c:
        yield c


def facts_of(listing):
    """The facts of a paged list, in the order of its items."""
    return [f for item in listing["items"] for f in item["facts"]]


# --- the plan -------------------------------------------------------------------------------


async def test_plan_lists_the_calls_of_each_confirmed_document(c):
    nos = await ready_bid(c)
    await upload(c, "ulster", "later.md", b"# Later\n\nOne more point.\n")  # not confirmed
    r = await c.post("/api/bids/ulster/plan", json={"votes": 1})
    assert r.status_code == 200
    plan = r.json()
    assert set(plan) == {"documents", "skipped", "relate_again", "total_calls", "estimate"}
    assert [d["doc_id"] for d in plan["documents"]] == ["RFP", "call", "deal"]
    assert plan["skipped"] == [{"no": 4, "doc_id": "later", "why": "type not confirmed"}]
    by = {d["doc_id"]: d for d in plan["documents"]}
    assert [r["call"] for r in by["RFP"]["calls"]] == ["LABEL1", "STATE1", "CHECK", "XREF"] and by["RFP"]["calls"][0]["times"] == 1
    assert [r["call"] for r in by["deal"]["calls"]] == ["LABEL1", "STATE1", "RELATE1"]
    assert set(by["RFP"]) == {"no", "doc_id", "file_name", "playbook", "missing", "units", "calls", "total_calls", "stored", "error"}
    assert by["RFP"]["units"] == 2 and by["RFP"]["stored"] is None and by["RFP"]["no"] == nos["RFP"]
    assert plan["total_calls"] == sum(d["total_calls"] for d in plan["documents"]) and plan["relate_again"] == []
    assert (await c.post("/api/bids/ulster/plan", json={"votes": 2})).status_code == 400
    assert (await c.post("/api/bids/ulster/plan")).status_code == 200  # no body: each playbook's own votes


async def test_plan_votes_change_the_calls_and_must_be_one_of_the_allowed(c):
    await ready_bid(c)
    one = (await c.post("/api/bids/ulster/plan", json={"votes": 1})).json()
    five = (await c.post("/api/bids/ulster/plan", json={"votes": 5})).json()
    rfp = lambda p: next(d for d in p["documents"] if d["doc_id"] == "RFP")  # noqa: E731
    assert rfp(one)["calls"][0]["times"] == 1 and rfp(five)["calls"][0]["times"] == 5
    assert five["total_calls"] > one["total_calls"]
    for bad in (0, 2, 4, 7, -1):
        r = await c.post("/api/bids/ulster/plan", json={"votes": bad})
        assert r.status_code == 400 and r.json()["detail"] == "votes must be one of 1, 3, 5", bad
    assert (await c.post("/api/bids/ulster/plan", json={"votes": "x"})).status_code == 400
    assert (await c.post("/api/bids/ulster/plan", json={"colour": 1})).status_code == 400


async def test_plan_has_an_estimate_of_tokens_and_dollars_for_the_model(c, root):
    await ready_bid(c)
    est = (await c.post("/api/bids/ulster/plan", json={"votes": 1})).json()["estimate"]
    assert set(est) == {"model", "input_tokens", "cached_tokens", "output_tokens", "dollars"}
    assert est["model"] == "gpt-6-luna"  # the app's own model
    assert est["input_tokens"] > 0 and 0 < est["cached_tokens"] < est["input_tokens"] and est["output_tokens"] > 0
    # gpt-6-luna: $0.10 per million input, $0.01 cached, $0.50 output
    dollars = ((est["input_tokens"] - est["cached_tokens"]) * 0.10 + est["cached_tokens"] * 0.01 + est["output_tokens"] * 0.50) / 1e6
    assert est["dollars"] == pytest.approx(round(dollars, 2), abs=1e-9)
    more = (await c.post("/api/bids/ulster/plan", json={"votes": 5})).json()["estimate"]
    assert more["input_tokens"] > est["input_tokens"] and more["output_tokens"] >= est["output_tokens"]
    other = (await c.post("/api/bids/ulster/plan", json={"model": "some-other-model"})).json()["estimate"]
    assert other["model"] == "some-other-model" and other["dollars"] is None and other["input_tokens"] > 0  # no price known
    blank = (await c.post("/api/bids/ulster/plan", json={"model": ""})).json()["estimate"]
    assert blank["model"] == "gpt-6-luna"


async def test_plan_of_a_bid_with_nothing_to_read_is_empty_and_free(c):
    await c.post("/api/bids", json={"name": "Empty"})
    plan = (await c.post("/api/bids/empty/plan")).json()
    assert plan["documents"] == [] and plan["skipped"] == [] and plan["total_calls"] == 0
    assert plan["estimate"] == {"model": "gpt-6-luna", "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "dollars": 0.0}


async def test_plan_calls_no_model(c, model):
    await ready_bid(c)
    n = len(model.requests)
    assert (await c.post("/api/bids/ulster/plan")).status_code == 200
    assert len(model.requests) == n


async def test_plan_shows_a_document_that_cannot_be_read_and_goes_on(c, root):
    nos = await ready_bid(c)
    [rfp] = [p for p in (root / "_bids" / "ulster" / "files").glob(f"{nos['RFP']}_*")]
    rfp.write_bytes(b"gone bad")
    plan = (await c.post("/api/bids/ulster/plan")).json()
    by = {d["doc_id"]: d for d in plan["documents"]}
    assert by["RFP"]["error"].startswith("could not read this document") and by["RFP"]["calls"] == []
    assert by["deal"]["error"] == "" and by["deal"]["calls"]


async def test_plan_after_reading_lists_only_what_is_new(c):
    await ready_bid(c)
    assert (await process_bid(c, "ulster"))["status"] == "done"
    assert (await c.post("/api/bids/ulster/plan")).json()["documents"] == []
    assert (await upload(c, "ulster", "ADD1.pdf", ADDENDUM)).status_code == 200
    await c.patch("/api/bids/ulster/documents/4", json={"playbook": "change-addendum", "issue_number": 1, "issue_date": "2026-08-01",
                                                        "confirmed": True})
    plan = (await c.post("/api/bids/ulster/plan")).json()
    assert [d["doc_id"] for d in plan["documents"]] == ["ADD1"]
    assert plan["relate_again"] == []  # the addendum is not read yet: nothing was answered against it


# --- process: when it may run ---------------------------------------------------------------


async def test_process_is_refused_without_a_key(root):
    async with client(keyless_app(root)) as c:
        await c.post("/api/bids", json={"name": "Ulster"})
        r = await c.post("/api/bids/ulster/process", json={"confirm": True})
        assert r.status_code == 400 and r.json()["detail"] == "OPENAI_API_KEY is not set"
        r = await c.post("/api/bids/ulster/process", json={"confirm": True, "model": "other"})
        assert r.status_code == 400 and r.json()["detail"] == "OPENAI_API_KEY is not set"
        assert (await c.post("/api/bids/ulster/plan")).status_code == 200  # a plan needs no key


async def test_process_is_refused_until_it_may_run(c, model):
    await c.post("/api/bids", json={"name": "Ulster"})
    r = await c.post("/api/bids/ulster/process", json={})
    assert r.status_code == 400 and "confirm must be true" in r.json()["detail"]
    assert (await c.post("/api/bids/ulster/process", json={"confirm": False})).status_code == 400
    assert (await c.post("/api/bids/ulster/process")).status_code == 400  # a body is needed
    assert (await c.post("/api/bids/ulster/process", json={"confirm": True})).json()["detail"] == "the bid has no confirmed document"
    await upload(c, "ulster", "call.json", CALL)
    await upload(c, "ulster", "deal.md", NOTES)
    await c.patch("/api/bids/ulster/documents/1", json={"confirmed": True})
    await c.patch("/api/bids/ulster/documents/2", json={"confirmed": True, "issue_date": None})
    r = await c.post("/api/bids/ulster/process", json={"confirm": True})
    assert r.status_code == 400
    assert r.json()["detail"] == ("these documents are not ready: d1: speakers not confirmed, a speaker has no side; "
                                  "d2: issue date missing")
    await c.patch("/api/bids/ulster/documents/1", json={"confirmed": False})
    for votes in (4, 0, 2):
        r = await c.post("/api/bids/ulster/process", json={"confirm": True, "votes": votes})
        assert r.status_code == 400 and "votes" in r.json()["detail"]
    assert (await c.post("/api/bids/ulster/process", json={"confirm": True, "colour": 1})).status_code == 400
    assert model.requests == []  # nothing refused called the model


async def test_process_for_an_unknown_bid_is_404(c):
    r = await c.post("/api/bids/nope/process", json={"confirm": True})
    assert r.status_code == 404 and r.json()["detail"] == "no such bid"
    assert (await c.post("/api/bids/nope/process", json={})).status_code == 404  # the bid is looked up before the body is read


# --- jobs -----------------------------------------------------------------------------------


async def test_an_unknown_job_is_404(c):
    r = await c.get("/api/jobs/nope")
    assert r.status_code == 404 and r.json()["detail"] == "no such job"
    assert (await c.get("/api/jobs/0123456789abcdef")).status_code == 404


async def test_a_job_is_answered_while_it_runs_and_when_it_is_done(root):
    release = threading.Event()

    def slow(req):
        release.wait(5)
        return handler(req)

    async with client(make_app(root, reader=ScriptedClient(slow))) as c:
        await ready_bid(c)
        started = await c.post("/api/bids/ulster/process", json={"confirm": True})
        assert started.status_code == 200 and set(started.json()) == {"job_id"}
        job = started.json()["job_id"]
        running = (await c.get(f"/api/jobs/{job}")).json()
        assert set(running) == {"status", "seconds", "result", "run", "error", "steps"}
        assert running["status"] == "running" and running["result"] is None and running["error"] is None
        release.set()
        done = await wait_job(c, job)
        assert done["status"] == "done" and done["error"] is None and done["seconds"] >= 0
        assert (await c.get(f"/api/jobs/{job}")).json()["status"] == "done"  # asked again, the same


async def test_a_whole_bid_through_the_routes(c, root, model):
    nos = await ready_bid(c)
    unconfirmed = (await upload(c, "ulster", "extra.md", b"# Extra\n\nNot confirmed yet.\n")).json()
    job = await process_bid(c, "ulster")
    assert (job["status"], job["run"], job["error"]) == ("done", "_bids/ulster", None) and job["result"].endswith("from 3 documents")
    steps = job["steps"]
    assert set(steps[0]) == {"doc_no", "step", "status", "detail"} and steps[0]["step"] == "plan"
    assert f"skipped, not confirmed: d{unconfirmed['no']} extra.md" in steps[0]["detail"]
    assert {(s["doc_no"], s["step"]) for s in steps} >= {(nos["RFP"], "cut"), (nos["call"], "extract"), (nos["deal"], "relate"), (0, "group"),
                                                         (0, "pairs"), (0, "build")}
    done = [s for s in steps if s["step"] == "build"][-1]
    assert done["status"] == "done" and steps[-1] == {"doc_no": 0, "step": "summaries", "status": "done", "detail": ""}  # written last

    m = (await c.get("/api/bids/ulster")).json()
    assert m["run"] == "_bids/ulster" and [d["status"] for d in m["documents"]] == ["extracted", "extracted", "extracted", "uploaded"]
    assert m["order"] == ["extra", "RFP", "call", "deal"]  # the model called the unconfirmed note an RFP, with no date
    [row] = (await c.get("/api/bids")).json()
    assert row["bid_id"] == "ulster" and row["run"] == "_bids/ulster" and row["documents"] == 4 and row["facts"] > 0

    got = (await c.get("/api/bids/ulster/facts", params={"limit": 1000})).json()
    assert [d["doc_id"] for d in got["documents"]] == ["RFP", "call", "deal"]
    assert set(got["documents"][0]) == {"no", "doc_id", "label", "file_name", "playbook", "level", "visibility", "issue_date", "issue_number", "has_pdf"}
    assert [(d["has_pdf"], d["level"], d["visibility"]) for d in got["documents"]] == [
        (True, "1", "external"), (False, "by speaker", "internal"), (False, "4", "internal")]
    facts = facts_of(got)
    assert row["facts"] == len(facts)
    levels = {(f["doc_no"], f["level"]) for f in facts}
    assert (nos["RFP"], 1) in levels and (nos["deal"], 4) in levels and (nos["call"], 2) in levels
    listed = (await c.get("/api/bids/ulster/facts", params={"docs": str(nos["deal"])})).json()
    assert listed["total"] and {f["doc_no"] for f in facts_of(listed)} == {nos["deal"]}
    four = (await c.get("/api/bids/ulster/facts", params={"levels": "4,1"})).json()
    assert {f["level"] for f in facts_of(four)} == {1, 4}
    assert (await c.get("/api/bids/ulster/facts", params={"docs": "x"})).status_code == 400

    full = list(csv.DictReader(io.StringIO((await c.get("/api/bids/ulster/facts.csv")).content.decode("utf-8-sig"))))
    assert list(full[0])[-3:] == ["document", "level", "visibility"] and {r["document"] for r in full} == {"RFP", "call", "deal"}
    ext = await c.get("/api/bids/ulster/facts.csv", params={"audience": "external"})
    rows = list(csv.DictReader(io.StringIO(ext.content.decode("utf-8-sig"))))
    assert rows and {r["document"] for r in rows} == {"RFP"} and {r["visibility"] for r in rows} == {"external"}
    assert len(rows) < len(full) and "external" in ext.headers["content-disposition"]
    assert (await c.get("/api/bids/ulster/facts.csv", params={"audience": "x"})).status_code == 400

    # nothing new to read: settle and build still run
    n = len(model.requests)
    job = await process_bid(c, "ulster")
    assert job["status"] == "done" and "reading nothing new" in job["steps"][0]["detail"]
    assert {s["step"] for s in job["steps"]} == {"plan", "group", "pairs", "rules", "build", "summaries"}
    assert len(model.requests) >= n


async def test_a_finished_reading_lets_the_documents_follow_the_teams_changes_before_the_summaries_are_written(c, monkeypatch):
    from fact_extractor.ledger import Ledger
    from fact_extractor.summaries import SummaryService

    order = []
    follow, build = Ledger.follow_documents, SummaryService.build_missing

    def spy_follow(self):
        order.append("follow")
        return follow(self)

    async def spy_build(self, ledger, *a, **kw):
        order.append("summaries")
        return await build(self, ledger, *a, **kw)

    monkeypatch.setattr(Ledger, "follow_documents", spy_follow)
    monkeypatch.setattr(SummaryService, "build_missing", spy_build)
    await ready_bid(c)
    assert (await process_bid(c, "ulster"))["status"] == "done"
    assert order[:2] == ["follow", "summaries"]


async def test_a_job_with_a_model_of_its_own_and_votes(c, root):
    await ready_bid(c)
    job = await process_bid(c, "ulster", votes=1, model=" some-model ")
    assert job["status"] == "done"
    bid = Bid(Layout(root), "ulster")
    [doc] = [d for d in bid.manifest().documents if d.doc_id == "deal"]
    assert stored_of(bid.layout, doc).report()["model"] == "some-model"  # the reading records the model it was made with


async def test_process_asks_again_for_the_units_relate_left_unanswered(c, root):
    await ready_bid(c)
    assert (await process_bid(c, "ulster"))["status"] == "done"
    bid = Bid(Layout(root), "ulster")
    [doc] = [d for d in bid.manifest().documents if d.doc_id == "deal"]
    stored = stored_of(bid.layout, doc)
    rel = stored.relations()
    assert rel["units"], "the notes are related to the RFP"
    rel["units"][0].update(kind="", targets=[])
    rel["incomplete"] = [rel["units"][0]["unit"]]
    stored.paths.relations.write_text(json.dumps(rel))
    assert process.incomplete_relations(bid) == {doc.no: rel["incomplete"]}
    job = await process_bid(c, "ulster")
    assert job["status"] == "done", job
    assert {"doc_no": doc.no, "step": "relate", "status": "done", "detail": "1 units asked again"} in job["steps"]
    assert process.incomplete_relations(bid) == {}


async def test_an_earlier_document_added_later_makes_the_others_relate_again(c):
    nos = await ready_bid(c)
    assert (await process_bid(c, "ulster"))["status"] == "done"
    assert (await upload(c, "ulster", "ADD1.pdf", ADDENDUM)).status_code == 200
    no = 4
    await c.patch(f"/api/bids/ulster/documents/{no}", json={"playbook": "change-addendum", "issue_number": 1, "issue_date": "2026-08-01",
                                                          "confirmed": True})
    assert [d["doc_id"] for d in (await c.post("/api/bids/ulster/plan")).json()["documents"]] == ["ADD1"]
    job = await process_bid(c, "ulster")
    assert job["status"] == "done", job
    again = {s["doc_no"] for s in job["steps"] if s["step"] == "relate" and s["status"] == "done"}
    assert {nos["call"], nos["deal"], no} <= again
    assert (await c.post("/api/bids/ulster/plan")).json()["relate_again"] == []

    facts = facts_of((await c.get("/api/bids/ulster/facts", params={"limit": 1000})).json())  # the rebuilt facts, not the cached ones
    assert {f["doc_no"] for f in facts} == {nos["RFP"], nos["call"], nos["deal"], no}
    old = next(f for f in facts if f["doc_no"] == nos["RFP"] and "June 10" in f["text"])
    new = next(f for f in facts if f["doc_no"] == no)
    assert "replaced" in old["flags"] and old["replaced_by"] == new["fact_id"]


async def test_the_precedence_of_a_read_bid_derives_its_facts_again_only_when_it_changes(c, root):
    nos = await ready_bid(c, with_addendum=True)
    assert (await process_bid(c, "ulster"))["status"] == "done"
    built = root / "_bids" / "ulster" / "build" / "facts.json"
    before = facts_of((await c.get("/api/bids/ulster/facts", params={"limit": 1000})).json())
    old = next(f for f in before if "June 10" in f["text"])
    assert "replaced" in old["flags"]  # the addendum, issued later, replaces the RFP's date
    stamp = built.stat().st_mtime_ns
    assert (await c.patch("/api/bids/ulster", json={"precedence": ["ADD1", "RFP", "ADD1"]})).status_code == 400
    assert built.stat().st_mtime_ns == stamp  # a refused change derives nothing
    got = (await c.patch("/api/bids/ulster", json={"precedence": ["ADD1", "RFP"]})).json()
    assert got["precedence"] == ["ADD1", "RFP"] and nos["ADD1"] == 4
    assert built.stat().st_mtime_ns > stamp  # derived again
    stamp = built.stat().st_mtime_ns
    assert (await c.patch("/api/bids/ulster", json={"precedence": ["ADD1", "RFP"]})).status_code == 200
    assert (await c.patch("/api/bids/ulster", json={"name": "Renamed"})).status_code == 200
    assert built.stat().st_mtime_ns == stamp  # the same order, or another field: nothing to derive
    after = facts_of((await c.get("/api/bids/ulster/facts", params={"limit": 1000})).json())
    assert {f["fact_id"] for f in after} == {f["fact_id"] for f in before}
    assert (await c.patch("/api/bids/ulster", json={"precedence": []})).json()["precedence"] is None
    assert built.stat().st_mtime_ns > stamp


# --- a failing job and queued jobs ----------------------------------------------------------


async def test_a_failing_document_is_marked_failed_and_the_rest_go_on(root):
    def flaky(req):
        if task_name(req) in ("LABEL", "STATE") and "budget" in req.document:
            raise RuntimeError("boom")
        return handler(req)

    async with client(make_app(root, reader=ScriptedClient(flaky))) as c:
        nos = await ready_bid(c)
        job = await process_bid(c, "ulster")
        assert job["status"] == "done" and "failed:" in job["result"] and "boom" in job["result"]
        docs = {d["doc_id"]: d for d in (await c.get("/api/bids/ulster")).json()["documents"]}
        assert docs["call"]["status"] == "failed" and "boom" in docs["call"]["error"] and docs["RFP"]["status"] == "extracted"
        assert any(s["doc_no"] == nos["call"] and s["status"] == "failed" for s in job["steps"])


async def test_a_job_that_reads_no_document_is_failed_with_the_reasons(root):
    def broken(req):
        raise RuntimeError("model down")

    async with client(make_app(root, reader=ScriptedClient(broken))) as c:
        await ready_bid(c)
        job = await process_bid(c, "ulster")
        assert job["status"] == "failed" and job["result"] is None and job["run"] is None
        assert job["error"].startswith("no document was extracted: ") and "model down" in job["error"]
        docs = (await c.get("/api/bids/ulster")).json()["documents"]
        assert {d["status"] for d in docs} == {"failed"}
        assert (await c.delete("/api/bids/ulster")).json() == {"ok": True}  # a failed job no longer holds the bid


async def test_a_job_that_raises_is_failed_with_the_error_and_the_next_one_runs(root, monkeypatch):
    async with client(make_app(root)) as c:
        await ready_bid(c)
        calls = []
        real = process.Reader.run

        async def broken(self, *a, **kw):
            calls.append(1)
            if len(calls) == 1:
                raise KeyError("lost")
            return await real(self, *a, **kw)

        monkeypatch.setattr(process.Reader, "run", broken)
        first = await process_bid(c, "ulster")
        assert first["status"] == "failed" and first["error"] == "KeyError: 'lost'" and first["result"] is None
        second = await process_bid(c, "ulster")
        assert second["status"] == "done" and len(calls) == 2


async def test_a_job_submitted_while_another_of_the_bid_runs_queues_behind_it(root):
    release = threading.Event()

    def slow(req):
        release.wait(5)
        return handler(req)

    async with client(make_app(root, reader=ScriptedClient(slow))) as c:
        await ready_bid(c)
        first = (await c.post("/api/bids/ulster/process", json={"confirm": True})).json()["job_id"]
        second = await c.post("/api/bids/ulster/process", json={"confirm": True})
        assert second.status_code == 200  # queued, not refused
        queued = (await c.get(f"/api/jobs/{second.json()['job_id']}")).json()
        assert queued["status"] == "running" and queued["steps"][0]["step"] == "queue" and queued["steps"][0]["doc_no"] == 0
        running = (await c.get(f"/api/jobs/{first}")).json()
        assert running["status"] == "running" and isinstance(running["steps"], list)
        assert all(s["step"] != "queue" for s in running["steps"])
        assert (await c.delete("/api/bids/ulster")).status_code == 409  # a bid that is being read stays
        release.set()
        assert (await wait_job(c, first))["status"] == "done"
        last = await wait_job(c, second.json()["job_id"])
        assert last["status"] == "done" and "reading nothing new" in last["steps"][1]["detail"]  # the first job read everything
        assert (await c.get("/api/jobs/nope")).status_code == 404


async def test_the_jobs_of_two_bids_do_not_queue_behind_each_other(root):
    release = threading.Event()
    seen = []

    def slow(req):
        if task_name(req) == "LABEL" and "budget" in req.document:
            seen.append(1)
            release.wait(5)
        return handler(req)

    async with client(make_app(root, reader=ScriptedClient(slow))) as c:
        await ready_bid(c)
        first = (await c.post("/api/bids/ulster/process", json={"confirm": True})).json()["job_id"]
        await c.post("/api/bids", json={"name": "Other"})
        await upload(c, "other", "RFP2.pdf", pdf2())
        await c.patch("/api/bids/other/documents/1", json={"confirmed": True, "issue_date": "2026-07-01"})
        second = (await c.post("/api/bids/other/process", json={"confirm": True})).json()["job_id"]
        assert (await wait_job(c, second))["status"] == "done"  # while the first is still held
        assert (await c.get(f"/api/jobs/{first}")).json()["status"] == "running"
        release.set()
        assert (await wait_job(c, first))["status"] == "done"


def pdf2() -> bytes:
    from apikit_bids import pdf

    return pdf("Bids are due July 7, 2026.")

