"""The ledger's one write API: edit, delete, add, restore, undo, raise, resolve, reopen, set_value, reject, ungroup.
Offline, no model."""

import json
import os
import re

import pytest
from ledger_kit import FACTS, cite, fact, make_bid, make_ledger

from fact_extractor.bid import keys
from fact_extractor.domain.ledger import live_entries
from fact_extractor.ledger import BadRequest, Conflict, Ledger, NotFound, entries

@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path, FACTS)


def test_edit_keeps_original_and_later_edit_wins(ws):
    ws.edit_fact("f_d1", {"text": "Bids due March 4"}, "customer said so")
    f = ws.edit_fact("f_d1", {"text": "Bids due March 5", "flags": []})
    assert f["text"] == "Bids due March 5" and f["flags"] == []
    assert f["edited"] and f["original"] == {"text": "Bids due March 3", "flags": ["mandatory"]}
    assert len(f["corrections"]) == 2
    entry = ws.log()[0]
    assert entry["op"] == "edit" and entry["source"] == "ui" and entry["reason"] == "customer said so"
    assert entry["id"].startswith("c_") and entry["at"].endswith("Z")


def test_undo_removes_one_entry_and_undo_of_undo_brings_it_back(ws):
    ws.edit_fact("f_b1", {"text": "one"})
    first = ws.log()[0]["id"]
    ws.edit_fact("f_b1", {"note": "n"})
    ws.undo(first)
    f = ws.state().get("f_b1")
    assert f["text"] == "Buyer is the County" and f["note"] == "n"
    with pytest.raises(Conflict):
        ws.undo(first)
    undo_id = ws.log()[-1]["id"]
    assert [e["id"] for e in live_entries(ws.log())] == [ws.log()[1]["id"]]
    assert undo_id not in {c["id"] for c in ws.corrections()}  # an undo entry is not listed
    # an undo that is itself undone no longer cancels anything
    log = ws.log() + [{"id": "c_x", "op": "undo", "target": undo_id}]
    assert [e["id"] for e in live_entries(log)] == [first, ws.log()[1]["id"]]


def test_corrections_listing(ws):
    ws.edit_fact("f_b1", {"text": "one"})
    ws.delete("f_r1")
    ws.undo(ws.log()[0]["id"])
    rows = ws.corrections()
    assert [r["op"] for r in rows] == ["delete", "edit"]  # newest first
    assert [r["undone"] for r in rows] == [False, True]
    assert rows[0]["fact_text"] == "Vendor must keep 24/7 support"


def test_corrections_before_is_the_value_just_before_each_edit(ws):
    ws.edit_fact("f_d1", {"text": "Bids due March 4"})
    ws.edit_fact("f_d1", {"text": "Bids due March 6", "note": "moved"})
    rows = ws.corrections()
    assert rows[0]["before"] == {"text": "Bids due March 4", "note": ""}  # not the first-extracted text
    assert rows[1]["before"] == {"text": "Bids due March 3"}
    ws.undo(ws.log()[0]["id"])  # with the first edit undone, the second replaced the extracted text
    rows = [r for r in ws.corrections() if r["op"] == "edit"]
    assert rows[0]["before"]["text"] == "Bids due March 3"
    assert rows[1]["undone"] and rows[1]["before"] == {"text": "Bids due March 3"}


def test_corrections_before_on_an_added_fact(ws):
    f = ws.add({"category": "R", "text": "Bring two copies"})
    ws.edit_fact(f["fact_id"], {"text": "Bring three copies"})
    assert ws.corrections()[0]["before"] == {"text": "Bring two copies"}


def test_corrections_name_the_conflict_and_the_choice(ws):
    ws.resolve("q:f_q1", option=1)
    row = ws.corrections()[0]
    assert row["conflict_title"] == "Due date is given twice" and row["choice"] == "Page 5: Term"
    ws.reopen("q:f_q1")
    ws.resolve("q:f_q1", answer="March 4")
    assert ws.corrections()[0]["choice"] == "Your own answer: March 4"
    c = raise_it(ws)
    row = ws.corrections()[0]
    assert row["op"] == "raise" and row["conflict_title"] == "Which deadline moves" and "choice" not in row
    assert ws.state().conflict("q:f_q1")["description"]  # kept for the chat agent; the card hides it
    assert c["description"]


def test_delete_and_restore(ws):
    ws.delete("f_r1", "wrong")
    s = ws.state()
    assert s.get("f_r1")["deleted"] and "f_r1" not in [f["fact_id"] for f in s.visible()]
    f = ws.restore("f_r1")
    assert not f["deleted"] and f["corrections"] == []


def test_restore_undoes_every_live_entry_on_the_fact(ws):
    ws.edit_fact("f_b1", {"text": "a"})
    ws.edit_fact("f_b1", {"category": "C"})
    f = ws.restore("f_b1")
    assert f["text"] == "Buyer is the County" and f["category"] == "B" and not f["edited"]


def test_user_fact_can_be_edited_and_deleted(ws):
    f = ws.add({"category": "C", "text": "Cap at 1M"})
    g = ws.edit_fact(f["fact_id"], {"text": "Cap at 2M"})
    assert g["text"] == "Cap at 2M" and g["original"] is None and g["edited"]
    ws.delete(f["fact_id"])
    assert ws.state().get(f["fact_id"])["deleted"]


@pytest.mark.parametrize("fields", [
    {"text": "  "}, {"category": "Z"}, {"flags": ["nope"]}, {"flags": "mandatory"}, {"colour": "red"}, {"note": 3}, {},
])
def test_edit_validation(ws, fields):
    with pytest.raises(BadRequest):
        ws.edit_fact("f_b1", fields)
    assert ws.log() == []


def test_a_fact_whose_cited_units_are_all_unknown_is_refused(ws):
    with pytest.raises(BadRequest, match="d<no>:<unit ID>"):
        ws.add({"category": "R", "text": "Needs ISO cert", "citation_ids": ["d1:p9.1"]})
    assert ws.log() == []


def test_add_validation(ws):
    for bad in ({"category": "R", "text": ""}, {"category": "Q9", "text": "x"}, {"text": "x"},
                {"category": "R", "text": "x", "citation_ids": "p1.1"}):
        with pytest.raises(BadRequest):
            ws.add(bad)


def test_unknown_fact_is_not_found(ws):
    for call in (lambda: ws.edit_fact("nope", {"text": "x"}), lambda: ws.delete("nope"), lambda: ws.restore("nope"),
                 lambda: ws.undo("c_nope")):
        with pytest.raises(NotFound):
            call()


def test_resolve_errors_and_reopen(ws):
    with pytest.raises(NotFound):
        ws.resolve("q:nope", option=0)
    with pytest.raises(BadRequest):
        ws.resolve("q:f_q1", option=2)
    with pytest.raises(BadRequest):
        ws.resolve("q:f_q1", option=-1)
    with pytest.raises(BadRequest):
        ws.resolve("q:f_q1")
    with pytest.raises(Conflict):
        ws.reopen("q:f_q1")
    ws.resolve("q:f_q1", option=1)
    with pytest.raises(Conflict):
        ws.resolve("q:f_q1", option=0)
    c = ws.reopen("q:f_q1")
    assert c["status"] == "open" and c["resolution"] is None
    s = ws.state()
    assert s.get("f_d1")["status"] == "conflict" and "replaced" not in s.get("f_d1")["flags"]
    assert s.get("f_q1")["resolution"] is None
    ws.resolve("q:f_q1", option=0)  # can be resolved again after a reopen


def test_open_conflicts_listed_first(ws):
    ws.raise_conflict("Which date", "d", ["f_d1"], options=[{"label": "A", "text": "a"}, {"label": "B", "text": "b"}])
    ws.resolve("q:f_q1", option=0)
    assert [c["status"] for c in ws.state().conflicts] == ["open", "resolved"]


def raise_it(ws):
    return ws.raise_conflict(
        "Which deadline moves", "The customer said the deadline is 5 March.", ["f_d1", "f_d2"],
        options=[{"label": "Change the first", "text": "edit f_d1",
          "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"text": "Bids due March 5"}}]},
         {"label": "Drop the second", "text": "delete f_d2",
          "changes": [{"op": "delete", "fact_id": "f_d2"}]}])


def test_raised_conflict_applies_chosen_changes_and_reopen_takes_them_back(ws):
    c = raise_it(ws)
    assert c["id"].startswith("k_") and len(c["id"]) == 10 and c["kind"] == "raised" and c["status"] == "open"
    assert ws.state().get("f_d1")["text"] == "Bids due March 3"  # nothing applied before the choice
    r = ws.resolve(c["id"], option=0)
    assert r["status"] == "resolved" and r["resolution"]["label"] == "Change the first"
    f = ws.state().get("f_d1")
    assert f["text"] == "Bids due March 5" and f["edited"]
    edit = [e for e in ws.log() if e["op"] == "edit"][0]
    assert edit["conflict_id"] == c["id"] and edit["source"] == "ui"
    ws.reopen(c["id"])
    assert ws.state().get("f_d1")["text"] == "Bids due March 3"
    ws.resolve(c["id"], option=1)
    assert ws.state().get("f_d2")["deleted"] and ws.state().get("f_d1")["text"] == "Bids due March 3"


def test_raised_conflict_custom_answer_applies_nothing(ws):
    c = raise_it(ws)
    ws.resolve(c["id"], answer="Ask the buyer")
    s = ws.state()
    assert s.conflict(c["id"])["resolution"]["text"] == "Ask the buyer"
    assert not s.get("f_d2")["deleted"] and s.get("f_d1")["text"] == "Bids due March 3"


def test_undoing_the_raise_removes_the_conflict(ws):
    c = raise_it(ws)
    raise_entry = ws.log()[0]["id"]
    ws.undo(raise_entry)
    assert ws.state().conflict(c["id"]) is None


def test_raise_validation(ws):
    two = [{"label": "A"}, {"label": "B"}]
    for args in (("", "d", ["f_d1"], two), ("t", "d", [], two), ("t", "d", ["f_d1"], two[:1]),
                 ("t", "d", ["f_d1"], [{"label": ""}, {"label": "B"}]),
                 ("t", "d", ["f_d1"], [{"label": "A", "changes": [{"op": "add", "fact_id": "f_d1"}]}, {"label": "B"}]),
                 ("t", "d", ["f_d1"], [{"label": "A", "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"category": "Z"}}]}, {"label": "B"}])):
        with pytest.raises(BadRequest):
            ws.raise_conflict(*args[:3], options=args[3])
    with pytest.raises(NotFound):
        ws.raise_conflict("t", "d", ["f_none"], options=two)


def test_the_build_never_changes_and_the_ledger_folder_is_made_lazily(tmp_path):
    ws = make_ledger(tmp_path, FACTS)
    paths = ws.bid.paths
    before = (paths.facts.read_bytes(), paths.conflicts.read_bytes())
    ws.state(), ws.corrections()
    assert not paths.ledger.exists()
    ws.edit_fact("f_b1", {"text": "x"})
    ws.resolve("q:f_q1", option=0)
    assert (paths.facts.read_bytes(), paths.conflicts.read_bytes()) == before
    assert [p.name for p in paths.ledger.iterdir()] == ["corrections.jsonl"]
    lines = paths.corrections.read_text().splitlines()
    assert len(lines) == 2 and all(json.loads(x) for x in lines)


def test_damaged_log_lines_are_skipped(ws):
    ws.edit_fact("f_b1", {"text": "one"})
    with open(ws.bid.paths.corrections, "a") as f:
        f.write("not json\n\n[1]\n")
    assert ws.state().get("f_b1")["text"] == "one"


# --- a bid: conflicts derived for documents, ungrouping ----------------------------------------


def doc_conflict(**kw):
    return {
        "id": "d:abc1234567", "kind": "document", "title": "CALL disagrees with RFP", "description": "d",
        "fact_ids": ["f_d1", "f_d2"], "reason": "levels disagree", "doc_id": "CALL", "closed_by": "", "status": "open",
        "options": [
            {"label": "Keep the RFP fact", "text": "", "citation": None, "changes": []},
            {"label": "Rely on CALL", "text": "", "citation": None,
             "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"flags": ["mandatory", "replaced"]}, "add_flag": "replaced"}]},
            {"label": "Ask the buyer", "text": "", "citation": None, "changes": [], "question": True},
        ],
        **kw,
    }


def test_a_document_conflict_is_shown_and_resolved_like_a_raised_one(tmp_path):
    ws = make_ledger(tmp_path, FACTS, [doc_conflict()])
    c = ws.state().conflict("d:abc1234567")
    assert (c["kind"], c["status"], c["reason"], c["closed_by"]) == ("document", "open", "levels disagree", "")
    assert c["options"][2]["question"] is True
    ws.edit_fact("f_d1", {"flags": ["risk"]})  # the user changed the flags before choosing
    got = ws.resolve("d:abc1234567", option=1)
    assert got["status"] == "resolved" and got["resolution"]["label"] == "Rely on CALL"
    log = ws.log()
    assert [e["op"] for e in log[-2:]] == ["resolve", "edit"] and log[-1]["conflict_id"] == "d:abc1234567"
    assert ws.state().get("f_d1")["flags"] == ["risk", "replaced"]  # added to the flags it has now
    row = [r for r in ws.corrections() if r["op"] == "resolve"][0]
    assert row["choice"] == "Rely on CALL" and row["conflict_title"] == "CALL disagrees with RFP"
    ws.reopen("d:abc1234567")  # takes the change back with it
    assert ws.state().get("f_d1")["flags"] == ["risk"] and ws.state().conflict("d:abc1234567")["status"] == "open"
    ws.resolve("d:abc1234567", option=2)  # asking the buyer changes no fact
    assert ws.state().conflict("d:abc1234567")["resolution"]["label"] == "Ask the buyer" and ws.state().get("f_d1")["flags"] == ["risk"]


def grouped():
    rows = [dict(f) for f in FACTS]
    for r in rows[:2]:
        r.update(group_id="g_1", group_kind="same", group_title="Related statements")
    return rows


def test_ungroup_clears_the_group_and_undo_takes_it_back(tmp_path):
    ws = make_ledger(tmp_path, grouped())
    assert {f["fact_id"] for f in ws.state().facts if f["group_id"] == "g_1"} == {"f_b1", "f_d1"}
    entry = ws.ungroup("g_1")
    assert entry["op"] == "ungroup" and entry["fields"]["group_id"] == "g_1"
    assert all(not f["group_id"] and not f["group_title"] for f in ws.state().facts)
    row = ws.corrections()[0]
    assert row["description"] == "Ungrouped: Related statements" and not row["undone"]
    with pytest.raises(Conflict):
        ws.ungroup("g_1")
    ws.undo(ws.log()[-1]["id"])
    assert {f["fact_id"] for f in ws.state().facts if f["group_id"] == "g_1"} == {"f_b1", "f_d1"} and ws.corrections()[0]["undone"]
    with pytest.raises(NotFound):
        ws.ungroup("g_none")


# --- keyed values ---------------------------------------------------------------------------


def keyed(fid, key, value, level=1, doc="doc", **kw):
    return {**fact(fid, "D", f"{key} is {value}", [cite(fid, 1, value)], **kw), "key": key, "value": value,
            "level": level, "doc_id": doc}


def test_set_value_is_one_change_that_every_fact_shows_and_undo_takes_back(tmp_path):
    facts = [keyed("f_1", "contract.term", "3 years"), keyed("f_2", "contract.term", "three years", level=4)]
    w = make_ledger(tmp_path, facts)
    got = w.set_value("Contract.Term", "5 years", "correction", reason="the RFP says 5", source="chat")
    assert (got["value"], got["status"], got["earlier"][0]["value"]) == ("5 years", "decided", "3 years")
    st = w.state()
    assert [f["text"] for f in st.facts] == ["contract.term is 3 years", "contract.term is three years"]  # records stay
    assert all(f["value_now"] == {"key": "contract.term", "value": "5 years", "status": "decided"} for f in st.facts)
    assert w.set_value("contract.term", "5 years", "update").get("unchanged") and len(w.log()) == 1
    with pytest.raises(NotFound):
        w.set_value("contract.start", "2025-01-01")
    with pytest.raises(BadRequest):
        w.set_value("contract term", "5 years")
    assert w.set_value("contract.start", "2025-01-01", new=True)["fact_ids"] == []
    entry = next(c for c in w.corrections() if c["fields"].get("key") == "contract.term")
    assert entry["description"] == "Set Contract: Term from 3 years to 5 years"
    w.undo(entry["id"])
    assert w.state().value("contract.term")["value"] == "3 years" and w.state().facts[0]["value_now"] is None



def test_a_user_fact_gets_an_id_of_u_and_ten_hex_characters_that_replay_keeps(ws):
    ws.add({"category": "R", "text": "Needs ISO cert"})
    ws.add({"category": "R", "text": "Needs ISO cert"})
    ids = [e["fact_id"] for e in ws.log()]
    assert all(re.fullmatch(r"u_[0-9a-f]{10}", i) for i in ids) and ids[0] != ids[1]
    assert [f["fact_id"] for f in ws.state().facts if f["origin"] == "user"] == ids
    assert [f["fact_id"] for f in ws.state().facts if f["origin"] == "user"] == ids  # a second replay gives the same IDs


def test_corrections_say_who_undid_a_change_and_when_and_the_fact_page(ws):
    ws.edit_fact("f_b1", {"text": "one"})
    edit_id = ws.log()[0]["id"]
    ws.undo(edit_id, source="chat")
    undo = ws.log()[-1]
    ws.delete("f_r1")
    deleted, edited = ws.corrections()
    assert edited["undone_source"] == "chat" and edited["undone_at"] == undo["at"]
    assert "undone_at" not in deleted and "undone_source" not in deleted
    page = ws.state().get("f_b1")["citations"][0]
    assert edited["fact_page"] == (page.get("page_label") or str(page["page"]))


def test_a_choice_in_the_feed_names_what_it_changed(ws):
    c = raise_it(ws)
    gone = ws.state().get("f_d2")["text"]
    ws.resolve(c["id"], option=1)
    rows = ws.corrections()
    row = next(r for r in rows if r["op"] == "resolve")
    assert row["effects"] == [f"Deleted “{gone}”"]
    assert [r["op"] for r in rows] == ["resolve", "raise"]  # the delete the choice made is not a row of its own
    ws.reopen(c["id"])
    assert not ws.state().get("f_d2")["deleted"]  # taking the choice back takes its delete back
    ws.resolve(c["id"], answer="Ask again in March")
    assert ws.corrections()[0]["effects"] == ["No fact changed: the conflict is closed with your answer."]


def test_a_set_value_in_the_feed_names_the_value_it_replaced(tmp_path):
    w = make_ledger(tmp_path, [keyed("f_1", "contract.term", "3 years")])
    w.set_value("contract.term", "4 years")
    w.set_value("contract.term", "5 years")
    rows = w.corrections()
    assert [r["description"] for r in rows] == ["Set Contract: Term from 4 years to 5 years", "Set Contract: Term from 3 years to 4 years"]
    assert rows[0]["value_name"] == "Contract: Term" and rows[0]["before"] == {"value": "4 years"}
    w.undo(w.log()[-1]["id"])
    assert w.corrections()[0]["description"] == "Set Contract: Term to 5 years"  # undone: it replaced nothing now


def award_bid(tmp_path, monkeypatch, *, added_at="", file_mtime=None, extra=(), silent=False, add_value="2027-01-22"):
    """A bid whose Addendum 1 states the award as 22 Jan, replacing the RFP's 8 Jan (`extra` can state it again, unreplaced);
    the team set it to 2 Jan at 08:30:05 on 5 Dec."""
    facts = [keyed("f_rfp", "award.date", "2027-01-08", doc="RFP", flags=["replaced"]), keyed("f_add", "award.date", add_value, doc="ADD"), *extra]
    if silent:  # the addendum states another key; the RFP's statement stands, unreplaced
        facts = [keyed("f_rfp", "award.date", "2027-01-08", doc="RFP"), keyed("f_add", "award.notice", "2027-01-20", doc="ADD")]
    entry = {"no": 1, "doc_id": "ADD", "file": "1_a.pdf", "file_name": "a.pdf", "label": "Addendum 1", "issue_date": "2026-11-03"}
    documents = [{"no": 0, "doc_id": "RFP", "file": "0_r.pdf", "file_name": "r.pdf", "label": "RFP", "issue_date": "2026-10-01",
                  "added_at": "2026-11-01T00:00:00Z"}, {**entry, "added_at": added_at}]
    w = Ledger(make_bid(tmp_path, facts, documents=documents))
    if file_mtime is not None:
        w.bid.put_file("1_a.pdf", b"x")
        os.utime(w.bid.paths.file("1_a.pdf"), (file_mtime, file_mtime))
    monkeypatch.setattr(entries, "now", lambda: "2026-12-05T08:30:05Z")
    w.set_value("award.date", "2027-01-02", "decision", reason="the buyer said so on the phone")
    return w


def test_a_document_added_after_the_teams_change_writes_one_entry_that_takes_over_the_value(tmp_path, monkeypatch):
    w = award_bid(tmp_path, monkeypatch, added_at="2026-12-05T09:29:34Z")
    assert w.state().value("award.date")["value"] == "2027-01-02"  # nothing changes until the app follows the documents
    made = w.follow_documents()
    assert [(e["source"], e["op"], e["fields"], e["reason"]) for e in made] == [
        ("document", "set_value", {"key": "award.date", "value": "2027-01-22", "kind": "update", "doc_id": "ADD", "label": "Addendum 1"},
         "Replaced by Addendum 1, added after the bid team's change")]
    v = w.state().value("award.date")
    assert (v["value"], v["status"], v["entry_id"], v["earlier"][-1]["value"]) == ("2027-01-22", "decided", made[0]["id"], "2027-01-02")
    assert v["reason"] == "Replaced by Addendum 1, added after the bid team's change"
    assert w.state().get("f_rfp")["value_now"]["value"] == "2027-01-22"
    row = w.corrections()[0]  # in the change log, made by the document, with the value it replaced
    assert (row["source"], row["fields"]["label"], row["description"]) == ("document", "Addendum 1", "Set Award: Date from 2027-01-02 to 2027-01-22")


def test_following_the_documents_twice_writes_once(tmp_path, monkeypatch):
    w = award_bid(tmp_path, monkeypatch, added_at="2026-12-05T09:29:34Z")
    assert len(w.follow_documents()) == 1
    assert w.follow_documents() == [] and len(w.log()) == 2


def test_undoing_the_documents_entry_keeps_the_teams_value_and_it_is_not_written_again(tmp_path, monkeypatch):
    w = award_bid(tmp_path, monkeypatch, added_at="2026-12-05T09:29:34Z")
    w.undo(w.follow_documents()[0]["id"])  # "keep ours"
    assert w.follow_documents() == []
    v = w.state().value("award.date")
    assert (v["value"], v["status"], [e["value"] for e in v["earlier"]]) == ("2027-01-02", "decided", ["2027-01-22"])  # only the documents' own
    assert len(w.log()) == 3  # the team's change, the document's entry, the undo


def test_a_document_added_before_the_teams_change_writes_nothing(tmp_path, monkeypatch):
    w = award_bid(tmp_path, monkeypatch, added_at="2026-12-05T08:00:00Z")
    assert w.follow_documents() == [] and w.state().value("award.date")["value"] == "2027-01-02"


def test_a_document_silent_on_the_key_writes_nothing(tmp_path, monkeypatch):
    w = award_bid(tmp_path, monkeypatch, added_at="2026-12-05T09:29:34Z", silent=True)
    assert w.follow_documents() == [] and w.state().value("award.date")["value"] == "2027-01-02"


def test_a_document_stating_the_teams_value_writes_nothing(tmp_path, monkeypatch):
    w = award_bid(tmp_path, monkeypatch, added_at="2026-12-05T09:29:34Z", add_value="2027-01-02")
    assert w.follow_documents() == []


def test_documents_that_disagree_among_themselves_write_nothing_and_the_team_value_stands(tmp_path, monkeypatch):
    other = keyed("f_add2", "award.date", "2027-01-29", doc="ADD")  # a second statement of the same source level, unreplaced
    w = award_bid(tmp_path, monkeypatch, added_at="2026-12-05T09:29:34Z", extra=[other])
    assert keys.values(w.state().facts)[0]["status"] == "needs_review"
    assert w.state().value("award.date")["status"] == "decided"
    assert w.follow_documents() == []
    assert w.state().value("award.date")["value"] == "2027-01-02"


def test_documents_alone_write_nothing(tmp_path):
    facts = [keyed("f_rfp", "award.date", "2027-01-08", doc="RFP", flags=["replaced"]), keyed("f_add", "award.date", "2027-01-22", doc="ADD")]
    documents = [{"no": 0, "doc_id": "RFP", "file": "0_r.pdf", "file_name": "r.pdf", "label": "RFP", "issue_date": "2026-10-01",
                  "added_at": "2026-11-01T00:00:00Z"},
                 {"no": 1, "doc_id": "ADD", "file": "1_a.pdf", "file_name": "a.pdf", "label": "Addendum 1", "issue_date": "2026-11-03",
                  "added_at": "2026-12-05T09:29:34Z"}]
    w = Ledger(make_bid(tmp_path, facts, documents=documents))
    assert w.follow_documents() == [] and w.state().value("award.date")["value"] == "2027-01-22"  # the later issue wins, as before


def test_a_document_without_added_at_counts_from_its_files_time_and_without_a_file_never_follows(tmp_path, monkeypatch):
    later = 1796463000  # 2026-12-05T09:30:00Z
    for sub, mtime, expected in (("a", later, "2027-01-22"), ("b", later - 7200, "2027-01-02"), ("c", None, "2027-01-02")):
        w = award_bid(tmp_path / sub, monkeypatch, file_mtime=mtime)
        w.follow_documents()
        assert w.state().value("award.date")["value"] == expected
