"""Replay: the effective facts, conflicts and values from a build and a log. Offline, no model."""

import json

import pytest
from ledger_kit import FACTS, cite, fact, make_ledger

from fact_extractor.ledger import BadRequest, Conflict, entries, replay

@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path, FACTS)


def doc_conflict(**kw):
    return {
        "id": "d:abc1234567", "origin": "ladder", "kind": "document", "title": "CALL disagrees with RFP", "description": "d",
        "fact_ids": ["f_d1", "f_d2"], "reason": "levels disagree", "doc_id": "CALL", "closed_by": "", "status": "open",
        "options": [
            {"label": "Keep the RFP fact", "text": "", "citation": None, "changes": []},
            {"label": "Rely on CALL", "text": "", "citation": None,
             "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"flags": ["mandatory", "replaced"]}, "add_flag": "replaced"}]},
            {"label": "Ask the buyer", "text": "", "citation": None, "changes": [], "question": True},
        ],
        **kw,
    }


def keyed(fid, key, value, level=1, doc="doc", **kw):
    return {**fact(fid, "D", f"{key} is {value}", [cite(fid, 1, value)], **kw), "key": key, "value": value,
            "level": level, "doc_id": doc}


def test_no_log_gives_base_facts_and_source_conflict(ws):
    s = ws.state()
    assert [f["fact_id"] for f in s.facts] == ["f_b1", "f_d1", "f_q1", "f_r1", "f_d2"]  # by page
    assert all(f["origin"] == "extracted" and not f["edited"] and f["original"] is None for f in s.facts)
    [c] = s.conflicts
    assert c["id"] == "q:f_q1" and c["kind"] == "source" and c["status"] == "open"
    assert c["title"] == "Due date is given twice"
    assert c["fact_ids"] == ["f_q1", "f_d1"]
    assert [o["label"] for o in c["options"]] == ["Page 1: Schedule", "Page 5: Term", "Ask the buyer"]
    assert c["options"][1]["citation"] == {"id": "p5.1", "page": 5, "page_label": "5", "section": "Term"}
    assert not ws.bid.paths.ledger.exists()  # reading creates nothing


def test_state_is_replayed_only_when_a_file_changes(ws):
    s = ws.state()
    assert ws.state() is s  # nothing changed: no replay
    ws.edit_fact("f_d1", {"text": "Bids due March 4"})
    after_edit = ws.state()
    assert after_edit is not s and after_edit.get("f_d1")["text"] == "Bids due March 4"
    assert ws.state() is after_edit
    # Another process appends to the log: the next read sees it.
    target = ws.log()[-1]["id"]
    with open(ws.bid.paths.corrections, "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": "c_x", "at": "t", "source": "ui", "op": "undo", "target": target}) + "\n")
    assert ws.state().get("f_d1")["text"] == "Bids due March 3"
    # The facts file is rewritten: the run is read again.
    rows = json.loads(ws.bid.paths.facts.read_text())
    rows[0]["text"] = "Buyer is the City of Durham"
    ws.bid.paths.facts.write_text(json.dumps(rows))
    assert ws.state().get("f_b1")["text"] == "Buyer is the City of Durham"


def test_an_edit_replaces_the_built_text_whole_the_recorded_speaker_included(ws):
    rows = json.loads(ws.bid.paths.facts.read_text())
    rows[0]["text"] = "Marcus Bell: Does Caldera run win-theme sessions today?"  # as the build shows a call fact
    ws.bid.paths.facts.write_text(json.dumps(rows))
    f = ws.edit_fact(rows[0]["fact_id"], {"text": "Caldera runs win-theme sessions."})
    assert f["text"] == "Caldera runs win-theme sessions." and f["edited"]
    assert ws.state().get(rows[0]["fact_id"])["text"] == "Caldera runs win-theme sessions."


def test_edit_back_to_extracted_value_is_not_changed(ws):
    ws.edit_fact("f_b1", {"text": "x"})
    f = ws.edit_fact("f_b1", {"text": "Buyer is the County"})
    assert f["original"] is None and not f["edited"]


def test_add_user_fact_with_and_without_document(ws):
    units = {"p9.1": cite("p9.1", 9, "Source unit")}
    fields = {"category": "R", "text": "Needs ISO cert", "flags": ["mandatory"], "citation_ids": ["p9.1", "p9.99"]}
    log = [entries.make("add", "ui", fact_id="u_0123456789", fields=fields)]
    f = replay(ws.base(), log, cite=units.get).get("u_0123456789")
    assert f["origin"] == "user" and f["source_call"] == "user" and f["text"] == "Needs ISO cert" and f["flags"] == ["mandatory"]
    assert [c["id"] for c in f["citations"]] == ["p9.1"] and f["unresolved_ids"] == ["p9.99"]
    assert f["doc_id"] == "doc" and f["status"] == "valid" and f["corrections"] == [log[0]["id"]]
    bare = replay(ws.base(), log).get("u_0123456789")
    assert bare["citations"] == [] and bare["unresolved_ids"] == ["p9.1", "p9.99"]
    assert [x["fact_id"] for x in replay(ws.base(), log).facts if x["origin"] == "user"] == ["u_0123456789"]


def test_a_fact_added_citing_a_later_document_belongs_to_that_document():
    from fact_extractor.ledger import listing
    base = [{**fact("f1", "D", "Bids due March 3", [cite("d1:p1.1", 1, "Due March 3.")]), "doc_no": 1},
            {**fact("f2", "D", "Award in May", [cite("d2:p1.1", 1, "Award in May.")]), "doc_id": "ADD1", "run_id": "run2",
             "doc_no": 2}]
    units = {"d2:p1.2": {**cite("d2:p1.2", 1, "Addendum text"), "doc_id": "ADD1", "doc_no": 2, "level": 2}}
    log = [entries.make("add", "ui", fact_id="u_0123456789",
                        fields={"category": "R", "text": "Needs ISO cert", "citation_ids": ["d2:p1.2"]})]
    f = replay(base, log, cite=units.get).get("u_0123456789")
    assert (f["doc_id"], f["run_id"], f["doc_no"]) == ("ADD1", "run2", 2)
    assert listing.csv_row(f)["document"] == "ADD1"


def test_resolve_source_conflict_effects(ws):
    c = ws.resolve("q:f_q1", option=1)
    assert c["status"] == "resolved"
    assert c["resolution"]["option"] == 1 and c["resolution"]["label"] == "Page 5: Term"
    assert c["resolution"]["text"] == "Bids are due March 5."
    s = ws.state()
    assert s.get("f_d1")["status"] == "valid" and "replaced" in s.get("f_d1")["flags"]
    assert "replaced" not in s.get("f_d2")["flags"]
    q = s.get("f_q1")
    assert q["resolution"]["conflict_id"] == "q:f_q1" and q["resolution"]["text"] == "Bids are due March 5."
    assert not s.get("f_d1")["edited"]  # derived, not an edit
    assert s.conflicts[0]["status"] == "resolved"


def test_choosing_a_side_replaces_the_facts_of_the_other_side_only(tmp_path):
    q = {**fact("f_q1", "Q", "Due date is given twice", [cite("p1.2", 1, "Bids are due March 3."), cite("p5.1", 5, "Bids are due March 5.")]),
         "sides": [{"text": "Due March 3", "ids": ["p1.2"]}, {"text": "Due March 5", "ids": ["p5.1"]}]}
    ws = make_ledger(tmp_path, [fact("f_d1", "D", "Bids due March 3", [cite("p1.2", 1, "Bids are due March 3.")], status="conflict", conflicts=["f_q1"]),
                                fact("f_d2", "D", "Bids due March 5", [cite("p5.1", 5, "Bids are due March 5.")], status="conflict", conflicts=["f_q1"]), q])
    assert [o["label"] for o in ws.state().conflicts[0]["options"]] == ["Due March 3", "Due March 5", "Ask the buyer"]
    ws.resolve("q:f_q1", option=1)
    s = ws.state()
    assert "replaced" in s.get("f_d1")["flags"] and "replaced" not in s.get("f_d2")["flags"]
    assert s.get("f_d1")["status"] == s.get("f_d2")["status"] == "valid"


def test_resolve_source_choosing_the_cited_unit_does_not_replace(ws):
    ws.resolve("q:f_q1", option=0)
    f = ws.state().get("f_d1")
    assert f["status"] == "valid" and "replaced" not in f["flags"]


def test_resolve_source_custom_answer_adds_no_replaced_flag(ws):
    c = ws.resolve("q:f_q1", answer="March 4 by phone call")
    assert c["resolution"]["option"] is None and c["resolution"]["text"] == "March 4 by phone call"
    f = ws.state().get("f_d1")
    assert f["status"] == "valid" and "replaced" not in f["flags"]


def test_deleting_the_q_fact_hides_its_conflict(ws):
    ws.delete("f_q1")
    assert ws.state().conflicts == []


def test_a_bid_without_derived_conflicts_has_only_source_ones(ws):
    assert {c["kind"] for c in ws.state().conflicts} == {"source"}
    assert {c["origin"] for c in ws.state().conflicts} == {"check"}
    with pytest.raises(BadRequest):
        entries.make("edit", "robot")


def test_a_conflict_a_later_document_settled_shows_as_settled(tmp_path):
    ws = make_ledger(tmp_path, FACTS, [doc_conflict(closed_by="ADD1")])
    c = ws.state().conflict("d:abc1234567")
    assert c["status"] == "resolved" and c["resolution"]["label"] == "Settled by ADD1"
    with pytest.raises(Conflict):
        ws.resolve("d:abc1234567", option=0)
    with pytest.raises(Conflict):
        ws.reopen("d:abc1234567")  # no choice of the user's to take back


def test_a_conflict_the_user_resolved_is_shown_again_when_a_later_document_changes_it(tmp_path):
    ws = make_ledger(tmp_path, FACTS, [doc_conflict()])
    ws.resolve("d:abc1234567", option=0)
    assert ws.state().conflict("d:abc1234567")["status"] == "resolved"
    ws.bid.paths.conflicts.write_text(json.dumps([doc_conflict(closed_by="ADD1")]))  # build ran again: the key sees the new stamp
    c = ws.state().conflict("d:abc1234567")
    assert c["status"] == "open" and c["note"] == "A later document changes this" and c["previous_resolution"]["label"] == "Keep the RFP fact"
    assert ws.resolve("d:abc1234567", option=1)["status"] == "resolved"


def test_a_choice_that_marks_a_fact_replaced_links_it_to_the_conflicts_other_fact(tmp_path):
    ws = make_ledger(tmp_path, FACTS, [doc_conflict()])
    ws.resolve("d:abc1234567", option=1)  # "Rely on CALL": f_d1 is replaced, by f_d2
    by = {f["fact_id"]: f for f in ws.state().facts}
    assert "replaced" in by["f_d1"]["flags"] and by["f_d1"]["replaced_by"] == "f_d2"
    ws.reopen("d:abc1234567")
    assert "replaced" not in ws.state().get("f_d1")["flags"] and not ws.state().get("f_d1").get("replaced_by")


def test_marking_a_fact_replaced_by_hand_names_no_replacement_and_unmarking_clears_it(tmp_path):
    ws = make_ledger(tmp_path, FACTS, [doc_conflict()])
    ws.edit_fact("f_d1", {"flags": ["replaced"]})
    assert not ws.state().get("f_d1").get("replaced_by")
    ws.resolve("d:abc1234567", option=1)  # already replaced: the choice adds nothing and links nothing
    assert not ws.state().get("f_d1").get("replaced_by")


def test_the_state_key_includes_the_stamp_of_conflicts_json(tmp_path):
    ws = make_ledger(tmp_path, FACTS, [])
    s = ws.state()
    assert ws.state() is s and ws.state().conflict("d:abc1234567") is None
    ws.bid.paths.conflicts.write_text(json.dumps([doc_conflict()]))
    assert ws.state().conflict("d:abc1234567") is not None
    ws.bid.paths.conflicts.write_text(json.dumps([doc_conflict(fact_ids=["f_nowhere"])]))  # about no fact here: not shown
    assert ws.state().conflict("d:abc1234567") is None


def test_a_fact_shows_the_current_value_of_its_key_only_when_it_states_another(tmp_path):
    facts = [keyed("f_1", "proposal.due", "2024-06-10"), keyed("f_2", "proposal.due", "2024-06-10 14:00 ET"),
             keyed("f_3", "proposal.due", "2024-06-10 17:00 ET", level=4)]  # our notes: outranked
    now = {f["fact_id"]: f["value_now"] for f in make_ledger(tmp_path, facts).state().facts}
    assert now["f_1"] is None and now["f_2"] is None
    assert now["f_3"] == {"key": "proposal.due", "value": "2024-06-10 14:00 ET", "status": "auto_resolved"}
