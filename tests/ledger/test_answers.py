"""An answer to a conflict: several picks, the changes it owns, taking it back, and "Ask the buyer". Offline, no model."""

import pytest
from ledger_kit import FACTS, make_ledger

from fact_extractor.bid.team import choice_owners
from fact_extractor.domain.ledger import live_entries
from fact_extractor.ledger import BadRequest, Clashing, Conflict, entries
from fact_extractor.ledger.clash import Clash


def flag_change(fid, flag):
    return {"op": "edit", "fact_id": fid, "fields": {"flags": [flag]}, "add_flag": flag}


OPTIONS = [
    {"label": "Keep both", "text": "Both stand", "changes": []},
    {"label": "Flag the due date", "text": "", "changes": [flag_change("f_d1", "replaced")]},
    {"label": "Flag the buyer fact", "text": "", "changes": [flag_change("f_b1", "risk")]},
    {"label": "Delete the support fact", "text": "", "changes": [{"op": "delete", "fact_id": "f_r1"}]},
    {"label": "Ask the buyer", "text": "", "changes": [], "question": True},
]


CID = "d:abc1234567"
CONFLICT = {"id": CID, "kind": "document", "origin": "ladder", "title": "Which applies", "description": "d",
            "fact_ids": ["f_d1", "f_b1"], "reason": "levels disagree", "doc_id": "CALL", "closed_by": "", "status": "open",
            "options": [{**o, "citation": None} for o in OPTIONS]}  # a derived conflict: only these carry "Ask the buyer"


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path, FACTS, [CONFLICT])


@pytest.fixture
def cid():
    return CID


def resolve_entry(ws):
    return [e for e in ws.log() if e["op"] == "resolve"][-1]


def test_several_picks_write_each_picks_changes_tagged_with_the_answer(ws, cid):
    got = ws.resolve(cid, options=[1, 2, 3])
    head = resolve_entry(ws)
    assert head["fields"] == {"option": 1, "options": [1, 2, 3]}  # `option` is the first, for old readers
    changes = [e for e in ws.log() if e["op"] in ("edit", "delete")]
    assert [(e["fact_id"], e["choice"]) for e in changes] == [("f_d1", head["id"]), ("f_b1", head["id"]), ("f_r1", head["id"])]
    assert got["status"] == "resolved" and got["resolution"]["options"] == [1, 2, 3]
    assert got["resolution"]["label"] == "Flag the due date; Flag the buyer fact; Delete the support fact"
    assert "replaced" in ws.state().get("f_d1")["flags"] and "risk" in ws.state().get("f_b1")["flags"]
    assert ws.state().get("f_r1")["deleted"]


def test_one_pick_keeps_the_old_shape(ws, cid):
    ws.resolve(cid, option=1)
    assert resolve_entry(ws)["fields"] == {"option": 1}
    assert [e["choice"] for e in ws.log() if e["op"] == "edit"] == [resolve_entry(ws)["id"]]


def test_picks_can_come_with_the_customers_own_words(ws, cid):
    ws.resolve(cid, options=[1, 2], answer="  and tell the buyer  ")
    assert resolve_entry(ws)["fields"] == {"option": 1, "options": [1, 2], "text": "and tell the buyer"}
    assert ws.state().conflict(cid)["resolution"]["text"] == "and tell the buyer"


def test_picks_that_clash_are_refused_and_nothing_is_written(ws, cid):
    before = len(ws.log())
    with pytest.raises(Conflict, match="cannot be given together"):
        ws.resolve(cid, options=[0, 1])  # Keep both and a change
    with pytest.raises(BadRequest, match="stands alone"):
        ws.resolve(cid, options=[1, 4])  # Ask the buyer stands alone
    assert len(ws.log()) == before and ws.state().conflict(cid)["status"] == "open"


def test_a_clash_carries_its_pairs_and_words_the_reason(ws, cid):
    with pytest.raises(Clashing) as e:
        ws.resolve(cid, options=[0, 1])
    assert e.value.clashes == [Clash(0, 1, "keep")]
    assert e.value.status == 409 and isinstance(e.value, Conflict)
    assert str(e.value).startswith("these answers cannot be given together: Keep both and Flag the due date (")
    assert "(keep)" not in str(e.value)  # the reason is in words, not the rule's code


def test_a_source_conflict_takes_one_pick(ws):
    with pytest.raises(Conflict):
        ws.resolve("q:f_q1", options=[0, 1])
    assert ws.resolve("q:f_q1", options=[1])["status"] == "resolved"


def test_bad_picks_are_refused(ws, cid):
    for bad in ([9], [1, 1], [True]):
        with pytest.raises(BadRequest):
            ws.resolve(cid, options=bad)
    with pytest.raises(BadRequest):
        ws.resolve(cid, option=1, options=[1])
    with pytest.raises(BadRequest):
        ws.resolve(cid)


def test_reopen_takes_back_the_answer_and_every_change_it_owns(ws, cid):
    ws.resolve(cid, options=[1, 2, 3])
    reopened = ws.reopen(cid)
    assert reopened["status"] == "open" and reopened["resolution"] is None
    s = ws.state()
    assert "replaced" not in s.get("f_d1")["flags"] and "risk" not in s.get("f_b1")["flags"] and not s.get("f_r1")["deleted"]
    assert ws.log()[-1]["op"] == "undo"  # one undo: the answer owns the rest


def test_taking_an_answer_back_removes_a_fact_it_added(ws, cid):
    ws.resolve(cid, option=0)
    head = resolve_entry(ws)
    added = entries.tagged(entries.make("add", "chat", fact_id="u_agent1", fields={"category": "R", "text": "Bring two copies",
                                                                                      "citation_ids": []},
                                        conflict_id=cid), choice=head["id"])
    ws._append([added])
    assert ws.state().get("u_agent1")["text"] == "Bring two copies"
    ws.reopen(cid)
    assert ws.state().get("u_agent1") is None


def test_a_late_entry_tagged_with_an_old_answer_is_not_adopted_by_a_newer_one(ws, cid):
    ws.resolve(cid, option=0)
    old = resolve_entry(ws)
    ws.reopen(cid)
    ws.resolve(cid, option=0)  # a newer answer to the same conflict
    new = resolve_entry(ws)
    late = entries.tagged(entries.make("edit", "chat", fact_id="f_r1", fields={"note": "late"}, conflict_id=cid), choice=old["id"])
    ws._append([late])
    owners = choice_owners(ws.log())
    assert owners[late["id"]] == old["id"] != new["id"]
    assert ws.state().get("f_r1")["note"] == ""  # the old answer is not live, so what it owns is out of force
    ws.reopen(cid)
    assert ws.state().get("f_r1")["note"] == ""


def test_an_entry_names_its_answer_by_its_run_too(ws, cid):
    ws.resolve(cid, answer="Use the later date", run="run_1")
    head = resolve_entry(ws)
    assert head["run"] == "run_1"
    edit = entries.tagged(entries.make("edit", "chat", fact_id="f_r1", fields={"note": "agent"}, conflict_id=cid), run="run_1")
    ws._append([edit])
    assert choice_owners(ws.log()) == {edit["id"]: head["id"]}
    assert ws.state().get("f_r1")["note"] == "agent"
    ws.reopen(cid)
    assert ws.state().get("f_r1")["note"] == ""


def test_an_entry_with_no_tag_belongs_to_no_answer(ws, cid):
    ws.resolve(cid, option=0)
    plain = entries.make("edit", "ui", fact_id="f_r1", fields={"note": "mine"}, conflict_id=cid)
    ws._append([plain])
    assert choice_owners(ws.log()) == {}
    ws.reopen(cid)
    assert ws.state().get("f_r1")["note"] == "mine"


def test_ask_the_buyer_keeps_the_conflict_open_and_says_so(ws, cid):
    got = ws.resolve(cid, option=4)
    assert (got["status"], got["resolution"]) == ("open", None)
    assert got["asked"]["label"] == "Ask the buyer" and got["asked"]["option"] == 4
    assert ws.state().conflict(cid)["status"] == "open"
    assert ws.state().get("f_d1")["flags"] == ["mandatory"]  # no fact changed
    again = ws.resolve(cid, option=1)  # the answer comes later: the conflict is chosen then
    assert again["status"] == "resolved" and "asked" not in again


def test_ask_the_buyer_in_the_feed_and_reopened(ws, cid):
    ws.resolve(cid, option=4)
    row = [r for r in ws.corrections() if r["op"] == "resolve"][0]
    assert row["choice"] == "Ask the buyer"
    assert row["effects"] == ["Changes nothing. The conflict stays open as a question for the buyer."]
    reopened = ws.reopen(cid)  # a question can be taken back too
    assert reopened["status"] == "open" and "asked" not in reopened
    assert [e["op"] for e in live_entries(ws.log())] == []


def test_the_feed_has_one_item_for_an_answer_listing_each_pick(ws, cid):
    ws.resolve(cid, options=[1, 3], answer="as agreed")
    rows = [r for r in ws.corrections() if r.get("conflict_id") == cid]
    assert [r["op"] for r in rows] == ["resolve"]  # the picks' changes are not rows of their own
    row = rows[0]
    assert row["choice"] == "Flag the due date; Delete the support fact; your words: as agreed"
    assert [p["label"] for p in row["picks"]] == ["Flag the due date", "Delete the support fact"]
    assert row["picks"][0]["effects"] == ["Marked “Bids due March 3” as replaced"]
    assert row["picks"][1]["effects"] == ["Deleted “Vendor must keep 24/7 support”"]
    assert row["effects"] == [*row["picks"][0]["effects"], *row["picks"][1]["effects"]]
