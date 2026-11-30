"""The facts routes of a bid: the paged list and its filters, one fact, adding, editing, deleting and restoring (and the
consistency check on them), and the CSV for the team and for an outside reader. Offline: models are scripted."""

import csv
import io

import pytest
from apikit import bid_with_pdf, client, create_app, make_services, settings_for
from apikit_facts import ALL_NO_BID, FakeDecisions, facts_with_internal, post_award_fact
from ledger_kit import FACTS, MORE, cite, cite_all, fact

from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Checker
from fact_extractor.llm import Scripted
from fact_extractor.store import Layout, write_json
from fact_extractor.summaries import SummaryService

BID = "/api/bids/b1"


@pytest.fixture
async def c(app):
    """The client of the shared app; a write starts the summaries' rebuild in the background: let it end with the test."""
    async with client(app) as c:
        yield c
    await app.state.services.summaries.wait_idle()


def ids(listing: dict) -> list[str]:
    """The fact IDs of a list answer, in order."""
    return [f["fact_id"] for it in listing["items"] for f in it["facts"]]


def rows_of(r) -> list[dict]:
    assert r.status_code == 200, r.text
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


# --- the list ----------------------------------------------------------------------------------------------------


async def test_list_shape(c):
    r = (await c.get(f"{BID}/facts")).json()
    assert set(r) == {"total", "offset", "limit", "by_category", "items", "documents", "pages"}
    assert r["total"] == len(MORE) == len(ids(r)) and (r["offset"], r["limit"]) == (0, 60)
    assert r["by_category"] == {"B": 1, "D": 3, "Q": 1, "R": 1, "S": 1} and r["pages"] >= 5
    assert r["items"][0]["kind"] == "fact" and r["items"][0]["title"] == "Buyer is the County"
    first = r["items"][0]["facts"][0]
    assert {"origin", "edited", "deleted", "original", "resolution", "corrections", "post_award", "affects_bid", "split"} <= set(first)
    assert first["citations"][0]["bbox"] == [1, 2, 30, 40] and first["citations"][0]["visibility"] == "external"
    assert sorted(ids(r)) == sorted(f["fact_id"] for f in MORE)


async def test_list_is_in_document_order_and_names_the_documents(c):
    r = (await c.get(f"{BID}/facts")).json()
    pages = [it["facts"][0]["citations"][0]["page"] for it in r["items"]]
    assert pages == sorted(pages)
    assert [(d["no"], d["doc_id"], d["file_name"], d["playbook"], d["has_pdf"]) for d in r["documents"]] == [(1, "doc", "doc.pdf", "rfp", True)]
    assert {"level", "visibility", "issue_date", "issue_number"} <= set(r["documents"][0])


async def test_list_filters_and_by_category(tmp_path):
    bid_with_pdf(tmp_path, [*MORE, post_award_fact()])
    app = create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs"))
    async with client(app) as c:
        get = lambda **q: c.get(f"{BID}/facts", params=q)
        r = (await get()).json()
        assert r["total"] == 8 == len(ids(r)) and set(r["by_category"]) == {"B", "D", "Q", "R", "S", "O"}
        d = (await get(categories="D")).json()
        assert d["total"] == 3 == len(d["items"]) and d["by_category"] == r["by_category"]  # chips ignore the category filter
        d = (await get(categories="D,S", statuses="conflict")).json()
        assert ids(d) == ["f_d1"] and d["by_category"] == {"D": 1}
        assert ids((await get(q="email")).json()) == ["f_s1"]
        assert ids((await get(q="SHALL GIVE support")).json()) == ["f_r1"]  # search reaches the cited text
        assert set(ids((await get(page_from=4, page_to=5)).json())) == {"f_d2", "f_q1", "f_s1", "f_p1"}
        assert set(ids((await get(page_from=5)).json())) == {"f_d2", "f_q1"}
        assert set(ids((await get(page_to=1)).json())) == {"f_b1", "f_d1", "f_q1"}
        assert (await get(flags="mandatory,risk")).json()["total"] == 2
        assert ids((await get(flags=" risk , ")).json()) == ["f_p1"]  # blanks between commas are ignored
        assert (await get(categories="")).json()["total"] == 8  # an empty value does not filter
        assert (await get(view="After award")).json()["total"] == 1
        assert (await get(view="Bid")).json()["total"] == 8  # the after-award obligation is a risk and states an amount: kept
        assert (await get(view="All")).json()["total"] == 8
        assert (await get(split_only=1)).json()["total"] == 0
        assert (await get(docs="1")).json()["total"] == 0 and (await get(levels="2")).json()["total"] == 0
        none = (await get(q="no such words")).json()
        assert (none["total"], none["items"], none["by_category"]) == (0, [], {})
    await app.state.services.summaries.wait_idle()


@pytest.mark.parametrize("query", [{"view": "zzz"}, {"docs": "a"}, {"docs": "1,x"}, {"levels": "high"}, {"offset": -1}, {"limit": 0},
                                   {"limit": 100001}, {"offset": "x"}, {"page_from": "x"}, {"split_only": "maybe"}])
async def test_list_refuses_a_bad_query(c, query):
    r = await c.get(f"{BID}/facts", params=query)
    assert r.status_code == 400 and list(r.json()) == ["detail"] and r.json()["detail"]


async def test_split_facts_are_found_by_split_only(tmp_path):
    split = fact("f_sp", "R", "Pay in 30 days", [cite("p1.1", 1, "x")])
    split["votes"] = ["R", "C"]
    bid_with_pdf(tmp_path, [*MORE, split])
    app = create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs"))
    async with client(app) as c:
        r = (await c.get(f"{BID}/facts", params={"split_only": 1})).json()
        assert ids(r) == ["f_sp"] and r["items"][0]["facts"][0]["split"] is True
        assert (await c.get(f"{BID}/facts/f_b1")).json()["split"] is False


async def test_list_paging_is_over_items_and_total_counts_facts(c):
    everything = ids((await c.get(f"{BID}/facts")).json())
    seen = []
    for offset in range(0, len(everything), 3):
        r = (await c.get(f"{BID}/facts", params={"offset": offset, "limit": 3})).json()
        assert (r["offset"], r["limit"], r["total"]) == (offset, 3, len(everything))
        assert len(r["items"]) <= 3 and r["by_category"] == {"B": 1, "D": 3, "Q": 1, "R": 1, "S": 1}  # the counts are not paged
        seen += ids(r)
    assert seen == everything
    past = (await c.get(f"{BID}/facts", params={"offset": 50})).json()
    assert past["items"] == [] and past["total"] == len(everything) and past["offset"] == 50
    one = (await c.get(f"{BID}/facts", params={"limit": 1})).json()
    assert len(one["items"]) == 1 and one["total"] == len(everything)


async def test_list_groups_are_one_item_and_paging_counts_items(tmp_path):
    grouped = [fact("f_g1", "R", "Item one", [cite("p1.1", 1, "a")]), fact("f_g2", "R", "Item two", [cite("p1.2", 1, "b")]),
               fact("f_o", "R", "Other", [cite("p2.1", 2, "c")])]
    for g in grouped[:2]:
        g.update(group_id="g1", group_kind="list", group_title="Items")
    bid_with_pdf(tmp_path, grouped, name="grp")
    app = create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs"))
    async with client(app) as c:
        r = (await c.get("/api/bids/grp/facts")).json()
        assert r["total"] == 3 and [(i["kind"], i["title"], [f["fact_id"] for f in i["facts"]]) for i in r["items"]] == [
            ("list", "Items", ["f_g1", "f_g2"]), ("fact", "Other", ["f_o"])]
        assert [i["title"] for i in (await c.get("/api/bids/grp/facts", params={"offset": 1, "limit": 1})).json()["items"]] == ["Other"]
        one = (await c.get("/api/bids/grp/facts", params={"q": "two"})).json()
        assert [(i["kind"], [f["fact_id"] for f in i["facts"]]) for i in one["items"]] == [("fact", ["f_g2"])]  # alone: a plain fact


async def test_deleted_and_edited_facts(c):
    base = (await c.get(f"{BID}/facts")).json()["total"]
    await c.patch(f"{BID}/facts/f_b1", json={"text": "County buys"})
    assert (await c.delete(f"{BID}/facts/f_r1")).json() == {"ok": True}
    assert (await c.get(f"{BID}/facts")).json()["total"] == base - 1
    both = (await c.get(f"{BID}/facts", params={"include_deleted": 1})).json()
    assert both["total"] == base
    assert [f for it in both["items"] for f in it["facts"] if f["fact_id"] == "f_r1"][0]["deleted"] is True
    assert ids((await c.get(f"{BID}/facts", params={"edited": 1})).json()) == ["f_b1"]
    added = (await c.post(f"{BID}/facts", json={"category": "R", "text": "New"})).json()["fact_id"]
    assert set(ids((await c.get(f"{BID}/facts", params={"edited": 1})).json())) == {"f_b1", added}  # a fact a person added counts
    assert (await c.get(f"{BID}/facts", params={"q": "County buys"})).json()["total"] == 1  # the list is of the effective facts
    assert (await c.get(f"{BID}/facts", params={"q": "Buyer is the County"})).json()["total"] == 0


async def test_list_pages_come_from_the_build_report_or_the_citations(c, root):
    assert (await c.get(f"{BID}/facts")).json()["pages"] == 5
    write_json(Bid(Layout(root), "b1").paths.report, {"pages": 40})
    assert (await c.get(f"{BID}/facts")).json()["pages"] == 40


# --- one fact ---------------------------------------------------------------------------------------------------


async def test_one_fact(c):
    f = (await c.get(f"{BID}/facts/f_d1")).json()
    assert (f["fact_id"], f["category"], f["status"], f["flags"], f["conflicts"]) == ("f_d1", "D", "conflict", ["mandatory"], ["f_q1"])
    assert f["citations"][0]["text"] == "Bids are due March 3." and f["edited"] is False and f["deleted"] is False
    await c.delete(f"{BID}/facts/f_d1")
    gone = (await c.get(f"{BID}/facts/f_d1")).json()
    assert gone["deleted"] is True  # a deleted fact can still be read, so it can be restored


async def test_one_fact_unknown_is_404(c):
    r = await c.get(f"{BID}/facts/nope")
    assert r.status_code == 404 and r.json() == {"detail": "no fact nope"}


# --- writes -----------------------------------------------------------------------------------------------------


async def test_fact_writes(c):
    f = (await c.patch(f"{BID}/facts/f_d1", json={"text": "Bids due March 5", "reason": "customer"})).json()
    assert f["text"] == "Bids due March 5" and f["edited"] and f["original"]["text"] == "Bids due March 3" and f["check"] is None
    assert (await c.get(f"{BID}/facts/f_d1")).json()["text"] == "Bids due March 5"
    added = await c.post(f"{BID}/facts", json={"category": "R", "text": "Needs a license", "flags": ["mandatory"]})
    assert added.status_code == 200 and added.json()["origin"] == "user" and added.json()["flags"] == ["mandatory"]
    assert added.json()["fact_id"] and (await c.get(f"{BID}/facts/{added.json()['fact_id']}")).json()["text"] == "Needs a license"
    restored = (await c.post(f"{BID}/facts/f_d1/restore")).json()
    assert restored["text"] == "Bids due March 3" and not restored["edited"] and "check" not in restored
    log = (await c.get(f"{BID}/changes")).json()
    assert [e["op"] for e in log] == ["add", "edit"] and [e["undone"] for e in log] == [False, True]
    assert all(e["source"] == "ui" for e in log)
    assert log[1]["reason"] == "customer"


async def test_patch_changes_only_the_fields_given(c):
    f = (await c.patch(f"{BID}/facts/f_d1", json={"note": "check with legal", "flags": ["risk"], "category": "S"})).json()
    assert (f["note"], f["flags"], f["category"], f["text"]) == ("check with legal", ["risk"], "S", "Bids due March 3")


async def test_add_with_a_note_and_with_a_citation_that_does_not_exist(c):
    r = (await c.post(f"{BID}/facts", json={"category": "D", "text": "Questions due Feb 2", "note": "from the call"})).json()
    assert r["note"] == "from the call" and r["category"] == "D" and r["citations"] == []
    bad = await c.post(f"{BID}/facts", json={"category": "D", "text": "x", "citation_ids": ["d1:p1.1"]})
    assert bad.status_code == 400 and "no source unit" in bad.json()["detail"]
    assert (await c.post(f"{BID}/facts", json={"category": "D", "text": "x", "citation_ids": "p1.1"})).status_code == 400


async def test_delete_with_and_without_a_reason_and_restore(c):
    assert (await c.request("DELETE", f"{BID}/facts/f_d2", json={"reason": "duplicate"})).json() == {"ok": True}
    assert (await c.delete(f"{BID}/facts/f_s1")).json() == {"ok": True}
    log = {e["fact_id"]: e for e in (await c.get(f"{BID}/changes")).json()}
    assert log["f_d2"]["op"] == "delete" and log["f_d2"]["reason"] == "duplicate" and log["f_s1"]["reason"] == ""
    back = (await c.post(f"{BID}/facts/f_d2/restore")).json()
    assert back["fact_id"] == "f_d2" and back["deleted"] is False
    assert (await c.get(f"{BID}/facts", params={"q": "email"})).json()["total"] == 0  # f_s1 is still deleted


async def test_write_errors(c):
    p = BID + "/facts"
    assert (await c.patch(f"{p}/nope", json={"text": "x"})).json() == {"detail": "no fact nope"}
    assert (await c.delete(f"{p}/nope")).status_code == 404
    assert (await c.post(f"{p}/nope/restore")).status_code == 404
    bad = await c.patch(f"{p}/f_d1", json={"category": "Z"})
    assert bad.status_code == 400 and "category" in bad.json()["detail"]
    assert (await c.patch(f"{p}/f_d1", json={"text": ""})).status_code == 400
    assert (await c.patch(f"{p}/f_d1", json={})).json() == {"detail": "nothing to change"}
    assert (await c.patch(f"{p}/f_d1", json={"flags": ["x"]})).status_code == 400
    r = await c.patch(f"{p}/f_d1", json={"zzz": 1})
    assert r.status_code == 400 and "zzz" in r.json()["detail"]  # a request refuses a field it does not know
    assert (await c.post(p, json={"category": "R"})).status_code == 400  # text missing
    assert (await c.post(p, json={"text": "x"})).status_code == 400  # category missing
    assert (await c.post(p, json={"category": "Z", "text": "x"})).status_code == 400
    r = await c.post(p, json={"category": "R", "text": " "})
    assert r.status_code == 400 and set(r.json()) == {"detail"}
    assert (await c.post(p, content=b"not json", headers={"content-type": "application/json"})).status_code == 400
    assert (await c.get(f"{BID}/changes")).json() == []  # a refused write leaves no trace


async def test_a_write_rebuilds_the_summaries_that_it_made_stale(tmp_path):
    asked = []

    def answer(system, user):
        asked.append(system)
        return cite_all(system, user)

    bid_with_pdf(tmp_path)
    root = tmp_path / "runs"
    svc = make_services(root, summaries=SummaryService(Scripted(completions=answer)))
    async with client(create_app(settings_for(root), svc)) as c:
        await c.post(f"{BID}/summaries/generate", json={"sections": ["submission"]})
        await svc.summaries.wait_idle()
        built = len(asked)
        assert built == 1
        await c.patch(f"{BID}/facts/f_s1", json={"text": "Submit by post"})
        await svc.summaries.wait_idle()
        assert len(asked) == built + 1  # the one section that was built is written again, and no other
        section = [s for s in (await c.get(f"{BID}/summaries")).json()["sections"] if s["key"] == "submission"][0]
        assert section["stale"] is False


# --- the consistency check --------------------------------------------------------------------------------------


def checked_app(root, **by_text):
    return create_app(settings_for(root), make_services(root, checker=Checker(client=FakeDecisions(by_text))))


async def test_added_fact_is_checked_when_a_checker_is_given(root):
    app = checked_app(root, **{"Bids due March 3": 0.9})
    async with client(app) as c:
        r = (await c.post(f"{BID}/facts", json={"category": "D", "text": "Bids now due March 20"})).json()
        assert r["check"]["conflicts_raised"]
        conflicts = (await c.get(f"{BID}/conflicts")).json()
        assert any(x["id"] == r["check"]["conflicts_raised"][0] and x["status"] == "open" for x in conflicts)
    await app.state.services.summaries.wait_idle()


async def test_added_fact_is_not_checked_without_a_checker(c):
    r = (await c.post(f"{BID}/facts", json={"category": "D", "text": "Bids due March 21"})).json()
    assert r["check"] is None  # was: no `check` key; the new response always has the field
    assert (await c.get(f"{BID}/conflicts")).json()[0]["id"] == "q:f_q1"  # no new conflict


async def test_a_check_that_finds_nothing_raises_no_conflict(root):
    app = checked_app(root)  # every probability is 0.05
    async with client(app) as c:
        r = (await c.post(f"{BID}/facts", json={"category": "D", "text": "Bids now due March 20"})).json()
        assert not r["check"]["conflicts_raised"]
        assert len((await c.get(f"{BID}/conflicts")).json()) == 1
    await app.state.services.summaries.wait_idle()


async def test_edit_is_checked_when_a_checker_is_given(root):
    app = checked_app(root, **{"Questions due March 1": 0.9})
    async with client(app) as c:
        r = (await c.patch(f"{BID}/facts/f_d1", json={"text": "Bids and questions due March 20"})).json()
        assert r["text"] == "Bids and questions due March 20" and r["check"]["conflicts_raised"]
        r = (await c.patch(f"{BID}/facts/f_d1", json={"note": "n"})).json()
        assert r["check"] is None  # only text edits are checked
        r = (await c.delete(f"{BID}/facts/f_d2")).json()
        assert r == {"ok": True}
    await app.state.services.summaries.wait_idle()


# --- the CSV ----------------------------------------------------------------------------------------------------


async def test_csv_bom_headers_filters_and_effective_facts(tmp_path):
    bid_with_pdf(tmp_path, [*MORE, post_award_fact()])
    app = create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs"))
    async with client(app) as c:
        await c.patch(f"{BID}/facts/f_s1", json={"text": 'Submit by post, "sealed"'})
        r = await c.get(f"{BID}/facts.csv", params={"categories": "S,D"})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        assert r.headers["content-disposition"] == 'attachment; filename="b1_bid_facts.csv"'
        assert r.content.startswith(b"\xef\xbb\xbf")
        rows = rows_of(r)
        assert list(rows[0]) == ["category", "category_name", "text", "flags", "status", "page_labels", "sections",
                                 "citation_ids", "source_text", "note", "problems", "fact_id", "document", "level", "visibility"]
        assert [x["fact_id"] for x in rows] == ["f_d1", "f_d3", "f_s1", "f_d2"]  # document order
        assert rows[2]["text"] == 'Submit by post, "sealed"' and rows[0]["category_name"] == "date"
        assert rows[0]["flags"] == "mandatory" and rows[0]["page_labels"] == "1" and rows[0]["sections"] == "Schedule"
        assert rows[0]["citation_ids"] == "p1.2" and rows[0]["source_text"] == "Bids are due March 3." and rows[0]["document"] == "doc"
        assert rows_of(await c.get(f"{BID}/facts.csv", params={"q": "nothing matches this"})) == []
        assert (await c.get(f"{BID}/facts.csv", params={"q": "nothing matches this"})).content.startswith(b"\xef\xbb\xbf")
        every = rows_of(await c.get(f"{BID}/facts.csv"))
        assert len(every) == 8 and len(rows_of(await c.get(f"{BID}/facts.csv", params={"view": "After award"}))) == 1
        assert (await c.get(f"{BID}/facts.csv", params={"view": "zzz"})).status_code == 400
        await c.delete(f"{BID}/facts/f_r1")
        assert len(rows_of(await c.get(f"{BID}/facts.csv"))) == 7
        assert len(rows_of(await c.get(f"{BID}/facts.csv", params={"include_deleted": 1}))) == 8
    await app.state.services.summaries.wait_idle()


async def test_csv_is_not_paged(c):
    r = await c.get(f"{BID}/facts.csv", params={"offset": 3, "limit": 1})
    assert r.status_code == 400 and "offset" in r.json()["detail"]  # the CSV is the whole filtered list: it takes no paging


async def test_csv_for_the_team_is_the_default_and_keeps_internal_citations(tmp_path):
    bid_with_pdf(tmp_path, facts_with_internal())
    app = create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs"))
    async with client(app) as c:
        default = await c.get(f"{BID}/facts.csv")
        team = await c.get(f"{BID}/facts.csv", params={"audience": "team"})
        assert default.content == team.content
        assert team.headers["content-disposition"] == 'attachment; filename="b1_bid_facts.csv"'
        rows = {x["fact_id"]: x for x in rows_of(team)}
        assert set(rows) == {"f_mix", "f_in", "f_out"}
        assert rows["f_mix"]["visibility"] == "internal" and rows["f_in"]["visibility"] == "internal"
        assert rows["f_out"]["visibility"] == "external"
        assert "Secret: the customer wants March 3." in rows["f_mix"]["source_text"] and rows["f_mix"]["citation_ids"] == "p1.1; p1.2"


async def test_csv_for_an_outside_reader_drops_internal_citations(tmp_path):
    bid_with_pdf(tmp_path, facts_with_internal())
    app = create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs"))
    async with client(app) as c:
        r = await c.get(f"{BID}/facts.csv", params={"audience": "external"})
        assert r.headers["content-disposition"] == 'attachment; filename="b1_bid_facts_external.csv"'
        assert r.headers["content-type"].startswith("text/csv") and r.content.startswith(b"\xef\xbb\xbf")
        rows = {x["fact_id"]: x for x in rows_of(r)}
        assert set(rows) == {"f_mix", "f_out"}  # the fact that cites only the internal document is left out
        assert rows["f_mix"]["source_text"] == "Public: bids are due March 3." and rows["f_mix"]["citation_ids"] == "p1.1"
        assert rows["f_mix"]["visibility"] == "external" and rows["f_mix"]["page_labels"] == "1"
        assert "Secret" not in r.text and "internal" not in r.text
        # the filters still apply, before the audience
        only = rows_of(await c.get(f"{BID}/facts.csv", params={"audience": "external", "categories": "B"}))
        assert only == []
        # the list the page shows is not the outside reader's: it still has every fact
        assert (await c.get(f"{BID}/facts")).json()["total"] == 3


async def test_csv_audience_old_name_internal_is_refused(c):
    r = await c.get(f"{BID}/facts.csv", params={"audience": "internal"})
    assert r.status_code == 400 and "audience" in r.json()["detail"]
    assert (await c.get(f"{BID}/facts.csv", params={"audience": "everyone"})).status_code == 400


async def test_csv_file_name_follows_the_bid_id(tmp_path):
    bid_with_pdf(tmp_path, FACTS, name="rfp-24-v2")
    app = create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs"))
    async with client(app) as c:
        r = await c.get("/api/bids/rfp-24-v2/facts.csv")
        assert r.headers["content-disposition"] == 'attachment; filename="rfp-24-v2_bid_facts.csv"'


# --- the bid in the path ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("bid", ALL_NO_BID)
async def test_every_route_of_a_bid_that_does_not_exist_is_404(c, tmp_path, bid):
    outside = tmp_path / "outside"
    outside.mkdir(exist_ok=True)
    p = f"/api/bids/{bid}"
    calls = [("GET", "/facts", {}), ("GET", "/facts.csv", {}), ("GET", "/facts/f_b1", {}),
             ("POST", "/facts", {"json": {"category": "R", "text": "x"}}), ("PATCH", "/facts/f_b1", {"json": {"text": "x"}}),
             ("DELETE", "/facts/f_b1", {}), ("POST", "/facts/f_b1/restore", {})]
    for method, path, kw in calls:
        r = await c.request(method, p + path, **kw)
        # An id with a slash in it is no route of the bid: a GET falls to the frontend's catch-all (404), and a write to its 405.
        ok = (404, 405) if "%2F" in bid.upper() and method != "GET" else (404,)
        assert r.status_code in ok and "detail" in r.json(), (method, path, bid, r.text)
    assert list(outside.iterdir()) == []


async def test_unknown_bid_message_and_no_build_leak(c, root):
    r = await c.get("/api/bids/nope/facts")
    assert r.json() == {"detail": "no such bid"}
    assert not (root / "nope").exists()  # asking for a bid does not make it
    assert (await c.get(f"{BID}/facts")).status_code == 200


async def test_an_old_run_query_is_refused_not_a_way_in(c):
    r = await c.get(f"{BID}/facts", params={"run": "../outside"})
    assert r.status_code == 400 and "run" in r.json()["detail"]  # a query refuses a parameter it does not know
