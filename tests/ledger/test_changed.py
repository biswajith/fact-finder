"""What changed after a time in what something was built from (ledger/changed.py). Offline, no model."""

from ledger_kit import FACTS, cite, fact, make_ledger

from fact_extractor.ledger import entries
from fact_extractor.ledger.changed import changed_since
from fact_extractor.summaries.fingerprint import since

BUILT = "2026-12-05T10:00:00Z"
TERM = {**fact("f_t", "D", "The term is 3 years", [cite("p2.1", 2, "Three years.")]), "key": "contract.term", "value": "3 years", "level": 1}


def ledger(tmp_path, monkeypatch):
    clock = ["2026-12-05T09:00:00Z"]
    monkeypatch.setattr(entries, "now", lambda: clock[0])
    return make_ledger(tmp_path, [*FACTS, TERM]), clock


def test_entries_after_the_time_that_touch_the_facts_or_keys_newest_first(tmp_path, monkeypatch):
    w, clock = ledger(tmp_path, monkeypatch)
    w.edit_fact("f_b1", {"text": "before it was built"})
    clock[0] = "2026-12-05T11:00:00Z"
    w.edit_fact("f_b1", {"text": "Buyer is the City"})
    w.edit_fact("f_r1", {"text": "not used"})
    w.delete("f_d2")
    w.undo(w.log()[-1]["id"])  # undone: not a change any more
    clock[0] = "2026-12-05T12:00:00Z"
    w.set_value("contract.term", "4 years")
    w.resolve("q:f_q1", option=0)
    got = changed_since(w.state(), w.log(), [], at=BUILT, fact_ids=["f_b1", "f_d1", "f_d2"], keys=["contract.term"])
    assert [(x["kind"], x["at"], x["fact_ids"], x["keys"]) for x in got] == [
        ("entry", "2026-12-05T12:00:00Z", [], ["contract.term"]),
        ("entry", "2026-12-05T12:00:00Z", ["f_d1"], []),
        ("entry", "2026-12-05T11:00:00Z", ["f_b1"], [])]
    assert {x["title"] for x in got} == {"Set contract.term to 4 years", "Chose on: Due date is given twice",
                                         "Edited “Buyer is the City”"}


def test_a_choice_and_the_changes_it_made_are_one_item(tmp_path, monkeypatch):
    w, clock = ledger(tmp_path, monkeypatch)
    clock[0] = "2026-12-05T11:00:00Z"
    c = w.raise_conflict("Which due date?", "", ["f_d1", "f_d2"], options=[
        {"label": "March 3", "changes": [{"op": "delete", "fact_id": "f_d2"}]}, {"label": "March 5"}])
    w.resolve(c["id"], option=0)
    got = changed_since(w.state(), w.log(), [], at=BUILT, fact_ids=["f_d2"])
    assert [(x["id"], x["fact_ids"]) for x in got] == [(w.log()[-2]["id"], ["f_d2"])]  # the resolve, not its delete


def test_documents_read_after_the_time_that_replaced_removed_or_retired_one(tmp_path, monkeypatch):
    w, _ = ledger(tmp_path, monkeypatch)
    docs = [
        {"doc_id": "OLD", "label": "RFP", "at": "2026-12-01T00:00:00+00:00", "replaced": [{"fact_id": "f_b1"}], "values": [],
         "removed": [], "corrections": []},
        {"doc_id": "ADD", "label": "Addendum 1", "at": "2026-12-06T00:00:00+00:00", "replaced": [{"fact_id": "f_b1"}],
         "removed": [{"fact_id": "f_x"}], "values": [], "corrections": [{"key": "contract.term", "status": "applied"}]},
        {"doc_id": "ADD2", "label": "Addendum 2", "at": "2026-12-07T00:00:00+00:00", "replaced": [], "removed": [],
         "values": [], "corrections": [{"key": "contract.term", "status": "asked"}]},  # asked: nothing changed yet
    ]
    got = changed_since(w.state(), w.log(), docs, at=BUILT, fact_ids=["f_b1"], keys=["contract.term"])
    assert [(x["kind"], x["id"], x["fact_ids"], x["keys"]) for x in got] == [("document", "ADD", ["f_b1"], ["contract.term"])]
    assert got[0]["title"] == "Addendum 1 changed what this was built from"


def test_a_section_asks_with_its_own_facts_and_keys(tmp_path, monkeypatch):
    w, clock = ledger(tmp_path, monkeypatch)
    clock[0] = "2026-12-05T11:00:00Z"
    w.set_value("contract.term", "4 years")
    w.edit_fact("f_r1", {"text": "Vendor must keep support"})
    state = w.state()
    assert [x["keys"] for x in since(state, w.log(), [], at=BUILT, facts=[state.get("f_t")])] == [["contract.term"]]
    assert since(state, w.log(), [], at="2026-12-05T11:00:00Z", facts=[state.get("f_t")]) == []
