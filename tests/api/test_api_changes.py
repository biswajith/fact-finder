"""The changes feed (what the team and the chat changed on top of the built bid) and undo."""

import threading

import pytest
from apikit import client

from fact_extractor.ledger import Ledger

BID = "/api/bids/b1"


@pytest.fixture
async def c(app):
    """The client of the shared app."""
    async with client(app) as c:
        yield c


async def fact_text(c, fid):
    return (await c.get(f"{BID}/facts/{fid}")).json()["text"]


async def test_the_feed_is_empty_for_a_bid_nobody_changed(c):
    r = await c.get(f"{BID}/changes")
    assert r.status_code == 200 and r.json() == []


async def test_corrections_and_undo(c):
    await c.patch(f"{BID}/facts/f_b1", json={"text": "one"})
    [entry] = (await c.get(f"{BID}/changes")).json()
    assert entry["undone"] is False and entry["fact_text"] == "one" and entry["fact_id"] == "f_b1"
    assert entry["undoable"] is True
    assert (entry["op"], entry["source"], entry["fields"]) == ("edit", "ui", {"text": "one"})
    assert entry["id"].startswith("c_") and entry["at"] and entry["reason"] == ""
    assert (await c.post(f"{BID}/changes/{entry['id']}/undo")).json() == {"ok": True}
    assert (await c.post(f"{BID}/changes/{entry['id']}/undo")).status_code == 409
    [entry] = (await c.get(f"{BID}/changes")).json()
    assert entry["undone"] is True and entry["undoable"] is False and entry["fact_text"] == "Buyer is the County"
    assert await fact_text(c, "f_b1") == "Buyer is the County"
    assert (await c.get(f"{BID}/facts/f_b1")).json()["edited"] is False


async def test_the_second_undo_says_why(c):
    await c.patch(f"{BID}/facts/f_b1", json={"text": "one"})
    cid = (await c.get(f"{BID}/changes")).json()[0]["id"]
    await c.post(f"{BID}/changes/{cid}/undo")
    r = await c.post(f"{BID}/changes/{cid}/undo")
    assert r.status_code == 409 and r.json() == {"detail": "that correction is already undone"}


async def test_the_feed_is_newest_first_and_names_every_kind_of_change(c):
    await c.patch(f"{BID}/facts/f_b1", json={"text": "County buys", "reason": "customer said so"})
    await c.request("DELETE", f"{BID}/facts/f_r1", json={"reason": "dup"})
    added = (await c.post(f"{BID}/facts", json={"category": "R", "text": "New"})).json()
    await c.post(f"{BID}/conflicts/q:f_q1/answer", json={"options": [1]})
    log = (await c.get(f"{BID}/changes")).json()
    assert [e["op"] for e in log] == ["resolve", "add", "delete", "edit"]
    assert [e["fact_id"] for e in log[1:]] == [added["fact_id"], "f_r1", "f_b1"] and log[0]["fact_id"] is None
    assert [e["reason"] for e in log] == ["", "", "dup", "customer said so"]
    assert len({e["id"] for e in log}) == 4


async def test_undo_a_delete_an_add_and_a_resolve(c):
    await c.delete(f"{BID}/facts/f_r1")
    added = (await c.post(f"{BID}/facts", json={"category": "R", "text": "New"})).json()["fact_id"]
    await c.post(f"{BID}/conflicts/q:f_q1/answer", json={"options": [1]})
    resolve, add, delete = (await c.get(f"{BID}/changes")).json()
    for entry in (delete, add, resolve):
        assert (await c.post(f"{BID}/changes/{entry['id']}/undo")).json() == {"ok": True}
    assert (await c.get(f"{BID}/facts/f_r1")).json()["deleted"] is False
    assert (await c.get(f"{BID}/facts/{added}")).status_code == 404  # an added fact that is taken back is gone
    assert (await c.get(f"{BID}/conflicts")).json()[0]["status"] == "open"
    assert all(e["undone"] for e in (await c.get(f"{BID}/changes")).json())


async def test_undo_errors(c):
    r = await c.post(f"{BID}/changes/c_nope/undo")
    assert r.status_code == 404 and r.json() == {"detail": "no correction c_nope"}
    assert (await c.post(f"{BID}/changes/undo/undo")).status_code == 404
    assert (await c.get(f"{BID}/changes")).json() == []


async def test_an_undo_runs_off_the_loop_and_the_card_runner_is_told_on_the_loop(c, app, monkeypatch):
    ran_on_loop, told = [], []
    undo = Ledger.undo

    def watched(self, *args, **kw):
        ran_on_loop.append(threading.current_thread() is threading.main_thread())
        return undo(self, *args, **kw)

    await c.patch(f"{BID}/facts/f_b1", json={"text": "one"})
    cid = (await c.get(f"{BID}/changes")).json()[0]["id"]
    monkeypatch.setattr(Ledger, "undo", watched)
    monkeypatch.setattr(app.state.services.cards, "notify_change", lambda bid: told.append((bid.bid_id, threading.current_thread() is threading.main_thread())))
    assert (await c.post(f"{BID}/changes/{cid}/undo")).json() == {"ok": True}
    assert ran_on_loop == [False]  # the write ran in a worker thread
    assert told == [("b1", True)]  # and the card runner was told once, on the loop, after it


async def test_undo_takes_no_body_and_a_get_is_no_undo(c):
    await c.patch(f"{BID}/facts/f_b1", json={"text": "one"})
    cid = (await c.get(f"{BID}/changes")).json()[0]["id"]
    assert (await c.get(f"{BID}/changes/{cid}/undo")).status_code in (404, 405)  # an undo is a POST
    assert (await c.get(f"{BID}/changes")).json()[0]["undone"] is False


# --- what a document changed ------------------------------------------------------------------


@pytest.fixture
async def d(tmp_path):
    """A bid whose addendum replaces the RFP's due date; the addendum was read at 12:00 on the 4th."""
    from apikit import FakeRenderer, create_app, make_services, settings_for
    from ledger_kit import cite, fact, make_bid

    from fact_extractor.store import write_json

    rfp = {**fact("f_old", "D", "Due 2026-11-20", [cite("p1.1", 1, "Due Nov 20")], flags=["replaced"]), "doc_no": 1, "level": 1,
           "key": "proposal.due", "value": "2026-11-20", "doc_id": "RFP doc", "replaced_by": "f_new",
           "relations": [{"id": "r_1", "kind": "REPLACES", "rejected": False, "from": {"doc_id": "Addendum doc", "unit": "u", "fact_id": "f_new"},
                          "to": {"doc_id": "RFP doc", "unit": "u", "fact_id": "f_old"}}]}
    add = {**fact("f_new", "D", "Due 2026-12-04", [cite("p1.1", 1, "Due Dec 4")]), "doc_no": 2, "level": 1, "key": "proposal.due",
           "value": "2026-12-04", "doc_id": "Addendum doc"}
    docs = [{"no": 1, "doc_id": "RFP doc", "file": "1.txt", "file_name": "rfp.txt", "playbook": "rfp", "label": "RFP", "status": "extracted",
             "issue_date": "2026-10-01"},
            {"no": 2, "doc_id": "Addendum doc", "file": "2.txt", "file_name": "add.txt", "playbook": "change-addendum", "label": "Addendum 1",
             "issue_number": 1, "issue_date": "2026-10-10", "status": "extracted", "result": "res1"}]
    bid = make_bid(tmp_path, [rfp, add], documents=docs)
    write_json(bid.layout.result("Addendum doc", "res1").meta, {"created": "2026-12-04T12:00:00+00:00"})
    root = tmp_path / "runs"
    app = create_app(settings_for(root), make_services(root, renderer=FakeRenderer()))
    async with client(app) as c:
        yield c


async def test_the_feed_has_the_ledger_rows_and_one_row_for_a_document_that_changed_something(d):
    await d.patch(f"{BID}/facts/f_new", json={"text": "Due 2026-12-05"})
    before = (await d.get(f"{BID}/changes")).json()
    assert [e["op"] for e in before] == ["edit", "document"]  # no row for the RFP, which changed nothing
    [edit] = [e for e in before if e["op"] == "edit"]
    assert edit["id"].startswith("c_") and edit["undone"] is False and edit["fact_id"] == "f_new"
    doc = before[1]
    assert (doc["id"], doc["source"], doc["at"], doc["fact_id"], doc["undone"]) == ("doc:2", "document", "2026-12-04T12:00:00+00:00", None, False)
    assert doc["fields"]["label"] == "Addendum 1" and doc["fields"]["doc_id"] == "Addendum doc"
    assert doc["fields"]["values"] == [{"key": "proposal.due", "name": "Proposal due", "before": "2026-11-20", "after": "2026-12-04",
                                        "fact_id": "f_new"}]


async def test_a_documents_row_cannot_be_undone_and_says_so(d):
    [doc] = [e for e in (await d.get(f"{BID}/changes")).json() if e["op"] == "document"]
    assert doc["undoable"] is False


async def test_what_a_document_changed_cannot_be_undone(d):
    r = await d.post(f"{BID}/changes/doc:2/undo")
    assert r.status_code == 400 and "cannot be undone" in r.json()["detail"]
