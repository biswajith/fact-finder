"""The widget routes of a bid (docs/overview-widgets-proposal.md): propose, refine, preview, create, write, edit, pin from
the chat, the library, and the Overview layout with widgets among its cards. The model is scripted."""

import pytest
from apikit import client, create_app, make_services, settings_for
from ledger_kit import MORE, make_bid
from widgetkit import DEFINED, REFINED, widget_model

from fact_extractor.store import write_json
from fact_extractor.summaries import SummaryService

BID = "/api/bids/b1"
SCOPE = {"codes": ["D"], "words": ["due"]}
NEW = {"title": "Deadlines", "about": "Every deadline, with its date", "scope": SCOPE}


@pytest.fixture
def app(root):
    make_bid(root.parent, MORE, name="b2", runs=root)
    return create_app(settings_for(root), make_services(root, summaries=SummaryService(widget_model())))


@pytest.fixture
async def c(app):
    async with client(app) as c:
        yield c
    await app.state.services.widgets.wait_idle()


async def settled(app, c, wid, bid=BID):
    await app.state.services.widgets.wait_idle()
    return next(x for x in (await c.get(f"{bid}/widgets")).json()["widgets"] if x["id"] == wid)


async def test_a_bid_starts_with_no_widget_and_its_layout_as_before(c):
    assert (await c.get(f"{BID}/widgets")).json() == {"widgets": []}
    assert (await c.get(f"{BID}/overview/layout")).json()["columns"][1][-1] == "questions"


async def test_a_description_becomes_a_proposal_with_the_facts_it_would_use(c):
    r = await c.post(f"{BID}/widgets/propose", json={"description": "the deadlines"})
    assert r.status_code == 200
    p = r.json()
    assert p["title"] == DEFINED["title"] and p["scope"]["codes"] == ["D"] and p["preview"]["count"] == 3
    assert p["preview"]["sources"] == [{"level": 1, "label": "the RFP and addenda", "count": 3}]
    assert (await c.post(f"{BID}/widgets/propose", json={"description": " "})).status_code == 400


async def test_a_correction_in_words_changes_the_facts(c):
    r = (await c.post(f"{BID}/widgets/refine", json={"about": "Deadlines", "scope": SCOPE, "said": "not the questions one"})).json()
    assert r["did"] == REFINED["did"] and r["scope"]["without"] == ["questions"] and r["preview"]["count"] == 2
    assert r["shape"] == "writeup" and r["columns"] == []  # how it is drawn, as it was
    assert [f["text"] for f in r["change"]["dropped"]] == ["Questions due March 1"] and r["change"]["added"] == []  # what it cost
    assert (await c.post(f"{BID}/widgets/preview", json={"scope": {"codes": ["S"]}})).json()["count"] == 1


async def test_a_new_widget_is_written_in_the_background_and_is_a_card(app, c):
    r = await c.post(f"{BID}/widgets", json=NEW)
    assert r.status_code == 200
    v = r.json()
    assert v["origin"] == "bid" and v["shape"] == "writeup" and v["writing"] is True and v["fact_count"] == 3
    done = await settled(app, c, v["id"])
    assert done["writeup_id"].startswith("w_") and not done["writing"] and not done["stale"] and done["error"] is None
    writeup = (await c.get(f"{BID}/chat/writeups/{done['writeup_id']}")).json()
    assert writeup["about"] == NEW["about"] and writeup["sections"][0]["fact_ids"] == ["f_d1", "f_d3"]  # facts it selected
    layout = (await c.get(f"{BID}/overview/layout")).json()
    assert layout["columns"][0][-1] == v["id"]  # the columns tie: it goes to the left one
    put = await c.put(f"{BID}/overview/layout", json={"columns": [[], [v["id"]]], "hidden": []})
    assert put.json()["columns"][1][0] == v["id"]


async def test_a_draft_is_tried_and_the_try_is_kept_when_it_is_added_unchanged(app, c):
    asked = app.state.services.widgets.model.asked
    tried = (await c.post(f"{BID}/widgets/try", json={"about": NEW["about"], "scope": SCOPE})).json()["writeup_id"]
    writeup = (await c.get(f"{BID}/chat/writeups/{tried}")).json()
    assert writeup["about"] == NEW["about"] and writeup["sections"][0]["fact_ids"] == ["f_d1", "f_d3"]
    assert (await c.get(f"{BID}/widgets")).json() == {"widgets": []}  # a try adds nothing
    calls = len(asked)
    v = (await c.post(f"{BID}/widgets", json={**NEW, "about": f" {NEW['about']} ", "tried": tried})).json()
    assert v["writeup_id"] == tried and not v["writing"] and not v["stale"]
    assert (await settled(app, c, v["id"]))["writeup_id"] == tried and len(asked) == calls  # not written again


async def test_a_try_of_other_words_or_facts_is_not_kept(app, c):
    asked = app.state.services.widgets.model.asked
    tried = (await c.post(f"{BID}/widgets/try", json={"about": NEW["about"], "scope": SCOPE})).json()["writeup_id"]
    calls = len(asked)
    other = (await c.post(f"{BID}/widgets", json={**NEW, "scope": {"codes": ["D"]}, "tried": tried})).json()
    assert other["writing"] is True
    assert (await settled(app, c, other["id"]))["writeup_id"].startswith("w_") and len(asked) == calls + 2  # written again
    forged = (await c.post(f"{BID}/widgets", json={**NEW, "tried": "w_0000000000"})).json()
    assert forged["writing"] is True  # only a try this app made is kept
    r = await c.post(f"{BID}/widgets/try", json={"about": NEW["about"], "scope": {"words": ["nothing-says-this"]}})
    assert r.status_code == 400 and "no fact fits" in r.json()["detail"]


TABLE = {**NEW, "shape": "table", "columns": ["Deadline", "Detail"]}


async def test_a_table_widget_is_written_row_by_row_and_read_back(app, c):
    v = (await c.post(f"{BID}/widgets", json=TABLE)).json()
    assert v["shape"] == "table" and v["columns"] == ["Deadline", "Detail"] and v["writing"] is True
    done = await settled(app, c, v["id"])
    assert done["table_id"].startswith("t_") and done["writeup_id"] == "" and not done["stale"] and done["error"] is None
    t = (await c.get(f"{BID}/chat/tables/{done['table_id']}")).json()
    assert t["columns"] == ["Deadline", "Detail"] and [r["fact_ids"] for r in t["rows"]] == [["f_d1"], ["f_d3"], ["f_d2"]]  # document order
    assert t["checks"] == {"facts": 3, "rows": 3, "dropped": 0, "uncovered": 0} and "prompt" not in t
    assert (await c.get(f"{BID}/chat/tables/t_0000000000")).status_code == 404
    assert (await c.post(f"{BID}/widgets", json={**TABLE, "columns": ["Deadline"]})).status_code == 400


async def test_a_table_is_tried_and_kept_and_a_change_of_columns_is_written_again(app, c):
    asked = app.state.services.widgets.model.asked
    form = {"shape": "table", "columns": ["Deadline", "Detail"]}
    tried = (await c.post(f"{BID}/widgets/try", json={"about": NEW["about"], "scope": SCOPE, **form})).json()
    assert tried["table_id"].startswith("t_") and tried["writeup_id"] == ""
    calls = len(asked)
    v = (await c.post(f"{BID}/widgets", json={**TABLE, "tried": tried["table_id"]})).json()
    assert v["table_id"] == tried["table_id"] and not v["writing"] and len(asked) == calls  # kept, not written again
    other = (await c.put(f"{BID}/widgets/{v['id']}", json={**TABLE, "columns": ["Deadline", "Date"], "tried": tried["table_id"]})).json()
    assert other["version"] == 2 and other["columns"] == ["Deadline", "Date"] and other["writing"] is True  # drawn otherwise
    assert (await settled(app, c, v["id"]))["table_id"].startswith("t_") and len(asked) == calls + 1


async def test_an_edit_that_was_tried_keeps_the_try(app, c):
    v = (await c.post(f"{BID}/widgets", json=NEW)).json()
    await settled(app, c, v["id"])
    tried = (await c.post(f"{BID}/widgets/try", json={"about": NEW["about"], "scope": {"codes": ["S"]}})).json()["writeup_id"]
    edited = (await c.put(f"{BID}/widgets/{v['id']}", json={**NEW, "scope": {"codes": ["S"]}, "tried": tried})).json()
    assert edited["version"] == 2 and edited["writeup_id"] == tried and not edited["writing"] and not edited["stale"]


async def test_an_edit_raises_the_version_and_writes_it_again(app, c):
    v = (await c.post(f"{BID}/widgets", json=NEW)).json()
    first = await settled(app, c, v["id"])
    edited = (await c.put(f"{BID}/widgets/{v['id']}", json={**NEW, "title": "Due dates", "scope": {"codes": ["S"]}})).json()
    assert edited["version"] == 2 and edited["title"] == "Due dates" and edited["fact_count"] == 1
    again = await settled(app, c, v["id"])
    assert again["writeup_id"] != first["writeup_id"] and not again["stale"]


async def test_a_write_up_from_the_chat_is_pinned_as_it_was_written(app, c):
    v = (await c.post(f"{BID}/widgets", json=NEW)).json()
    writeup_id = (await settled(app, c, v["id"]))["writeup_id"]
    await c.delete(f"{BID}/widgets/{v['id']}")
    pinned = (await c.post(f"{BID}/widgets/pin", json={"writeup_id": writeup_id})).json()
    assert pinned["writeup_id"] == writeup_id and pinned["refresh"] == "by_hand" and pinned["made"] == "Pinned from the chat"
    assert pinned["pinned_from"] == writeup_id
    assert pinned["scope"]["fact_ids"] == ["f_d1", "f_d3"] and pinned["fact_count"] == 2 and not pinned["stale"] and not pinned["writing"]
    assert (await c.post(f"{BID}/widgets/pin", json={"writeup_id": "w_0000000000"})).status_code == 404
    assert (await c.post(f"{BID}/widgets/pin", json={})).status_code == 400


async def test_a_chart_from_the_chat_is_pinned_and_not_written_again(app, c, root):
    chart = {"id": "c_0123456789", "kind": "bar", "title": "Due dates", "unit": "", "created": "2026-12-03T00:00:00+00:00",
             "points": [{"label": "Bids", "value": 3, "series": "", "fact_ids": ["f_d1"]}], "tasks": [], "dropped": []}
    write_json(root / "_bids" / "b1" / "chat" / "charts" / "c_0123456789.json", chart)
    pinned = (await c.post(f"{BID}/widgets/pin", json={"chart_id": "c_0123456789"})).json()
    assert pinned["shape"] == "chart" and pinned["chart_id"] == "c_0123456789" and pinned["title"] == "Due dates"
    r = await c.post(f"{BID}/widgets/{pinned['id']}/write")
    assert r.status_code == 400 and "ask the chat" in r.json()["detail"]


def _chat_table(root, tid="t_0123456789"):
    """A table the chat stored: two rows (f_d1, f_d3) and one fact given that no row cites (f_d2)."""
    write_json(root / "_bids" / "b1" / "chat" / "tables" / f"{tid}.json", {
        "id": tid, "about": "Every deadline", "title": "Deadlines", "columns": ["Deadline", "Date"], "created": "2026-12-04T00:00:00+00:00",
        "rows": [{"cells": ["Bids", "March 3"], "fact_ids": ["f_d1"]}, {"cells": ["Questions", "March 1"], "fact_ids": ["f_d3"]}],
        "uncovered": [{"fact_id": "f_d2", "text": "Bids due March 5"}],
        "checks": {"facts": 3, "rows": 2, "dropped": 0, "uncovered": 1}})
    return tid


async def test_a_table_from_the_chat_is_pinned_with_every_fact_it_was_given(app, c, root):
    tid = _chat_table(root)
    pinned = (await c.post(f"{BID}/widgets/pin", json={"table_id": tid})).json()
    assert pinned["shape"] == "table" and pinned["columns"] == ["Deadline", "Date"] and pinned["table_id"] == tid
    assert pinned["pinned_from"] == tid and pinned["writeup_id"] == "" and pinned["chart_id"] == ""
    assert pinned["title"] == "Deadlines" and pinned["about"] == "Every deadline" and pinned["refresh"] == "by_hand"
    assert pinned["scope"]["fact_ids"] == ["f_d1", "f_d3", "f_d2"] and pinned["fact_count"] == 3  # the fact in no row stays in scope
    assert not pinned["stale"] and not pinned["writing"] and pinned["made"] == "Pinned from the chat"


async def test_pinning_names_exactly_one_stored_write_up_chart_or_table(app, c, root):
    tid = _chat_table(root)
    assert (await c.post(f"{BID}/widgets/pin", json={})).status_code == 400
    both = await c.post(f"{BID}/widgets/pin", json={"table_id": tid, "chart_id": "c_0123456789"})
    assert both.status_code == 400 and both.json()["detail"] == "name one write-up, chart or table to pin"
    assert (await c.post(f"{BID}/widgets/pin", json={"table_id": tid, "writeup_id": "w_0123456789"})).status_code == 400
    missing = await c.post(f"{BID}/widgets/pin", json={"table_id": "t_0000000000"})
    assert missing.status_code == 404 and "no table t_0000000000" in missing.json()["detail"]
    assert (await c.get(f"{BID}/widgets")).json()["widgets"] == []


async def test_a_pinned_table_is_written_again_from_its_facts_with_its_columns(app, c, root):
    tid = _chat_table(root)
    pinned = (await c.post(f"{BID}/widgets/pin", json={"table_id": tid})).json()
    assert (await c.post(f"{BID}/widgets/{pinned['id']}/write")).status_code == 200
    again = await settled(app, c, pinned["id"])
    assert again["table_id"].startswith("t_") and again["table_id"] != tid and again["error"] is None and again["columns"] == ["Deadline", "Date"]
    t = (await c.get(f"{BID}/chat/tables/{again['table_id']}")).json()
    assert t["columns"] == ["Deadline", "Date"] and t["checks"]["facts"] == 3 and t["checks"]["uncovered"] == 0  # all three facts were given


async def test_a_pinned_table_goes_to_the_library_keeping_its_columns(app, c, root):
    pinned = (await c.post(f"{BID}/widgets/pin", json={"table_id": _chat_table(root)})).json()
    moved = (await c.post(f"{BID}/widgets/{pinned['id']}/library")).json()
    assert moved["origin"] == "library" and moved["shape"] == "table" and moved["columns"] == ["Deadline", "Date"]
    assert moved["scope"]["fact_ids"] == [] and moved["scope"]["codes"] == ["D"]  # DEFINE chose facts by kind
    done = await settled(app, c, pinned["id"])
    assert done["table_id"].startswith("t_") and done["writeup_id"] == "" and done["error"] is None
    library = (await c.get("/api/bids/b2/widgets/library")).json()["widgets"]
    assert [(x["id"], x["shape"], x["columns"]) for x in library] == [(pinned["id"], "table", ["Deadline", "Date"])]


async def test_a_pinned_widget_goes_to_the_library_with_its_facts_chosen_by_kind(app, c):
    v = (await c.post(f"{BID}/widgets", json=NEW)).json()
    pinned = (await c.post(f"{BID}/widgets/pin", json={"writeup_id": (await settled(app, c, v["id"]))["writeup_id"]})).json()
    moved = (await c.post(f"{BID}/widgets/{pinned['id']}/library")).json()
    assert moved["origin"] == "library" and moved["scope"]["fact_ids"] == [] and moved["scope"]["codes"] == ["D"]  # DEFINE
    assert (await c.post(f"{BID}/widgets/{pinned['id']}/library")).status_code == 400  # already there
    library = (await c.get("/api/bids/b2/widgets/library")).json()["widgets"]
    assert [(x["id"], x["shown"], x["preview"]["count"]) for x in library] == [(pinned["id"], False, 3)]


async def test_a_library_widget_is_added_to_another_bid_written_there_and_deleted_everywhere(app, c):
    v = (await c.post(f"{BID}/widgets", json={**NEW, "library": True})).json()
    assert v["origin"] == "library"
    added = (await c.post(f"/api/bids/b2/widgets/library/{v['id']}")).json()
    assert added["origin"] == "library" and added["writing"] is True
    assert (await settled(app, c, v["id"], "/api/bids/b2"))["writeup_id"].startswith("w_")
    assert (await c.delete(f"/api/bids/b2/widgets/{v['id']}")).json() == {"ok": True}  # off b2, still in the library
    assert [x["id"] for x in (await c.get(f"{BID}/widgets/library")).json()["widgets"]] == [v["id"]]
    assert (await c.delete(f"/api/widgets/library/{v['id']}")).json() == {"ok": True}
    assert (await c.get(f"{BID}/widgets")).json() == {"widgets": []}
    assert (await c.delete(f"/api/widgets/library/{v['id']}")).status_code == 404


async def test_an_unknown_widget_is_not_found(c):
    for r in (await c.post(f"{BID}/widgets/wg_0000000000/write"), await c.delete(f"{BID}/widgets/nope"),
              await c.post(f"{BID}/widgets/library/nope"), await c.put(f"{BID}/widgets/nope", json=NEW)):
        assert r.status_code == 404


async def test_an_old_widget_has_no_planned_kind_and_no_changes(c):
    v = (await c.post(f"{BID}/widgets", json=NEW)).json()
    assert v["planned"] == "" and v["changes"] is None and v["shape"] == "writeup"
    assert (await c.get(f"{BID}/widgets")).json()["widgets"][0]["planned"] == ""


async def test_the_cards_the_assistant_planned_name_their_kind_and_the_changes_card_its_counts(root, app, c):
    from overviewkit import ledger_of, sections

    from fact_extractor.llm import Scripted
    from fact_extractor.summaries import planner

    ledger = ledger_of(root.parent, name="b3")  # a bid of several kinds of document, in the app's folder
    await planner.plan_overview(Scripted(), ledger, sections())
    got = await c.get("/api/bids/b3/widgets")
    assert got.status_code == 200, got.text
    widgets = {x["planned"]: x for x in got.json()["widgets"]}
    assert set(widgets) == {"buyer_told", "competitors", "changed"}
    assert widgets["changed"]["shape"] == "changes" and set(widgets["changed"]["changes"]) == {"documents", "moved", "kept"}
    assert widgets["buyer_told"]["changes"] is None and widgets["buyer_told"]["scope"]["playbooks"] == ["call-transcript", "deal-notes"]
    assert widgets["buyer_told"]["fact_count"] == 2 and widgets["changed"]["fact_count"] == 1
    r = await c.post(f"/api/bids/b3/widgets/{widgets['changed']['id']}/write")  # counted from the ledger: nothing to write
    assert r.status_code == 400


async def test_a_chat_table_downloads_as_a_csv_file(app, c, root):
    tid = _chat_table(root)
    file = await c.get(f"{BID}/chat/tables/{tid}/file")
    assert file.status_code == 200 and file.headers["content-type"] == "text/csv; charset=utf-8"
    assert file.headers["content-disposition"] == 'attachment; filename="deadlines.csv"'
    assert file.content.decode("utf-8") == '\ufeff"Deadline","Date","Sources"\r\n"Bids","March 3","f_d1"\r\n"Questions","March 1","f_d3"\r\n'
    assert (await c.get(f"{BID}/chat/tables/t_0000000000/file")).status_code == 404
