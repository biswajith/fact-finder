"""Step 1: the items with their labels, hints and headings, the buyer's documents, and the fingerprint."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from ledger_kit import cite
from outlinekit import CRIT_PRICE, CRIT_TECH, FACTS, bid_view, f, make_bid, part
from stepkit import durham, small

from fact_extractor.bid.manifest import BidDocument
from fact_extractor.ledger import State
from fact_extractor.ledger.values import current_values
from fact_extractor.matrix.model import Part
from fact_extractor.outline.gather import Entry, changed_since, due_of, fingerprint, gather, internal_fact_ids, internal_guard, one_line
from fact_extractor.outline.model import Item


def with_facts(*facts):
    """The bid's facts, those with the same ID replaced and the others added."""
    by_id = {x["fact_id"]: x for x in FACTS}
    by_id.update({x["fact_id"]: x for x in facts})
    return list(by_id.values())


def buyer_cite(section: str, cid: str = "p1.1") -> dict:
    """A citation of a buyer's document (level 1) under `section`; the ledger gives a bare citation level 0."""
    return {**cite(cid, 1, "text", section=section), "level": 1}


def made_up(tmp_path, facts=None, view=None):
    ledger, v = make_bid(tmp_path, facts)
    view = view or v
    return ledger, view, gather(ledger.bid, ledger, view)


def test_one_line_joins_white_space_and_cuts_to_a_length():
    assert one_line("  a \n\t b   c ") == "a b c"
    assert one_line("abc def ghi", 5) == "abc d"
    assert one_line("abc", 0) == "abc"


def test_items_are_labelled_by_list_in_the_order_of_the_lists(tmp_path):
    _, _, g = made_up(tmp_path)
    assert [e.label for e in g.items] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "C1", "C2", "G1", "G2", "G3"]
    assert [e.item.key for e in g.items][-5:] == [f"criterion:{CRIT_TECH}", f"criterion:{CRIT_PRICE}", "gate:f_g1", "gate:f_g2", "gate:f_x1"]


def test_a_hint_says_where_the_matrix_places_an_item_in_words(tmp_path):
    _, _, g = made_up(tmp_path)
    hints = {e.label: e.hint for e in g.items}
    assert hints["R1"] == "3: Technical; 4: Management"  # two parts: label and title
    assert hints["R3"] == "all of Volume 2" and hints["R4"] == "the whole proposal" and hints["R5"] == "not in the proposal"
    assert hints["R6"] == "" and hints["R7"] == ""  # not placed yet
    assert hints["G1"] == "3: Technical"  # a gate takes the place of the row that holds it
    assert hints["C1"] == "" and hints["C2"] == ""  # the matrix's pairing of a criterion with parts is not passed on


def test_a_place_that_is_not_a_part_is_shown_as_it_is(tmp_path):
    entry = gather_one(tmp_path, ("Volume 9 / 1",))
    assert entry.hint == "Volume 9 / 1"


def gather_one(tmp_path, places):
    ledger, view = make_bid(tmp_path)
    row = view.rows[0]
    view = replace(view, rows=[replace(row, place=replace(row.place, targets=places))])
    return gather(ledger.bid, ledger, view).items[0]


def test_the_heading_of_an_item_comes_from_the_citations_of_its_facts(tmp_path):
    facts = with_facts({**f("f_r1", "R", "Report positions"), "citations": [buyer_cite("3. Requirements"),
                                                                              {**cite("p9.1", 9, "y", section="Call"), "level": 2}]},
                       {**f("f_r2", "R", "Keep data"), "citations": [{**cite("p9.1", 9, "y", section="Call"), "level": 2}]})
    _, _, g = made_up(tmp_path, facts)
    headings = {e.item.ref: e.heading for e in g.items if e.item.list == "requirement"}
    assert headings["f_r2"] == "" and headings["R-1"] == "3. Requirements"  # a call is never a heading of the buyer  # a call is never a heading of the buyer


def test_a_facts_headings_are_at_most_two_each_once(tmp_path):
    facts = with_facts({**f("f_r2", "R", "Keep data"), "citations": [buyer_cite(s) for s in ("A", "B", "A", "C")]})
    _, _, g = made_up(tmp_path, facts)
    assert {e.item.ref: e.heading for e in g.items}["f_r2"] == "A; B"


def test_the_evaluation_facts_are_the_criteria_even_when_the_matrix_parts_carry_criteria(tmp_path):
    _, view, g = made_up(tmp_path, with_facts(f("f_e1", "E", "Quality counts for 60 points"), f("f_e2", "E", "Price counts for 40")))
    assert view.parts[0].criteria  # the matrix has criteria of its own; they are not used
    assert [(e.label, e.item.key, e.item.text, e.item.source, e.hint) for e in g.place_criteria] == [
        ("C1", "criterion:f_e1", "Quality counts for 60 points", "fact", ""), ("C2", "criterion:f_e2", "Price counts for 40", "fact", "")]


def test_with_no_evaluation_fact_and_no_matrix_criteria_there_is_no_criterion(tmp_path):
    view = replace(bid_view(), parts=[part("V / 1", "V", "1", "One")])
    _, _, g = made_up(tmp_path, view=view)
    assert g.place_criteria == [] and [e.label for e in g.items][-3:] == ["G1", "G2", "G3"]


def test_layout_facts_are_the_submission_facts_in_force_only(tmp_path):
    facts = with_facts(f("f_s1", "S", "Send two copies"), f("f_e1", "E", "Scored out of 100"), f("f_s2", "S", "A call said so", level=2))
    _, _, g = made_up(tmp_path, facts)
    assert g.layout_facts == [{"fact_id": "f_s1", "category": "S", "text": "Send two copies"}]  # E is a criterion now
    assert [e.item.key for e in g.place_criteria] == ["criterion:f_e1"]
    assert "f_s2" not in {x["fact_id"] for x in g.facts} and "f_r1" in {x["fact_id"] for x in g.facts}


def test_the_helpers_split_the_items_by_kind_and_find_a_label(tmp_path):
    _, _, g = made_up(tmp_path)
    assert [e.label for e in g.place_criteria] == ["C1", "C2"] and "C1" not in [e.label for e in g.answer_items]
    assert [e.label for e in g.answer_items] == ["R1", "R3", "R4", "R5", "R6", "R7", "G1", "G2", "G3"]  # R2 is placed as G1
    assert g.twins == {"R2": "G1"}
    assert g.by_label["R2"].item.key == "row:r2" and list(g.by_label)[0] == "R1"


def test_a_requirement_and_a_gate_are_twins_only_with_exactly_the_same_facts_and_only_the_first_requirement_pairs(tmp_path):
    from outlinekit import TECH, row

    ledger, view = make_bid(tmp_path)
    view.rows.extend([row("r8", "R-8", "ISO again", (TECH,), ("f_g1",)),  # same facts as r2, but r2 comes first
                      row("r9", "R-9", "ISO and reporting", (TECH,), ("f_g1", "f_r1")),  # more facts: not a twin
                      row("r10", "R-10", "A bond, twice", (), ("f_g2", "f_g2"))])  # the same set as the bond gate
    g = gather(ledger.bid, ledger, view)
    twin = {e.item.key: e.twin for e in g.items}
    label = {e.item.key: e.label for e in g.items}
    assert twin["row:r2"] == label["gate:f_g1"] and twin["gate:f_g1"] == label["row:r2"]
    assert twin["row:r8"] == "" and twin["row:r9"] == "" and twin["gate:f_x1"] == ""
    assert twin["row:r10"] == label["gate:f_g2"] and twin["gate:f_g2"] == label["row:r10"]
    assert g.twins == {label["row:r2"]: label["gate:f_g1"], label["row:r10"]: label["gate:f_g2"]}
    placed = [e.item.key for e in g.answer_items]
    assert "row:r2" not in placed and "row:r10" not in placed and {"row:r8", "row:r9", "gate:f_g1", "gate:f_g2"} <= set(placed)


def test_the_buyers_documents_headings_and_tables_of_the_durham_bid(tmp_path):
    bid, ledger, view = durham(tmp_path)
    g = gather(bid, ledger, view)
    assert [d.no for d in g.buyer_docs] == [3] and [d.doc_id for d in g.internal_docs] == ["durham-call-2024-07-24", "durham-deal-notes"]
    assert list(g.units_by_doc) == [3]
    assert [h["ref"] for h in g.headings] == [f"H{n}" for n in range(1, len(g.headings) + 1)] and len(g.headings) == 45
    assert g.headings[0]["doc_no"] == 3 and set(g.headings[0]) == {"ref", "doc_no", "title", "page", "units"}
    assert [t["ref"] for t in g.tables] == [f"T{n}" for n in range(1, len(g.tables) + 1)] and len(g.tables) == 12
    t = g.tables[0]
    assert t["rows"] == len(t["all_rows"]) and t["start"] == one_line(t["all_rows"][0], 200) and t["table_id"]
    assert sum(h["units"] for h in g.headings) <= len(g.units_by_doc[3])  # a unit with no heading is not counted


def test_internal_guard_names_the_internal_documents_and_the_facts_said_on_calls(tmp_path):
    facts = with_facts(f("f_c1", "R", "The customer said on the call that they want weekly reports", level=2),
                       f("f_c2", "R", "Too short", level=2))
    ledger, view, g = made_up(tmp_path, facts)
    texts, names = internal_guard(ledger, g)
    assert "The customer said on the call that they want weekly reports" in texts and "Too short" not in texts
    assert "A requirement the buyer wrote in the RFP" not in texts and names == []
    bid, ledger, view = durham(tmp_path)
    texts, names = internal_guard(ledger, gather(bid, ledger, view))
    assert names == ["durham-call-2024-07-24", "durham-deal-notes", "durham-call-2024-07-24.txt", "durham-deal-notes.md"] and texts == []


def test_the_fingerprint_is_sixteen_hex_digits_that_follow_the_items_their_places_and_the_parts(tmp_path):
    ledger, view, g = made_up(tmp_path)
    same = fingerprint(g, view)
    assert len(same) == 16 and int(same, 16) >= 0 and fingerprint(g, view) == same
    changed_text = replace(g, items=(replace(g.items[0], item=replace(g.items[0].item, text="Another")), *g.items[1:]))
    changed_places = replace(g, items=(replace(g.items[0], item=replace(g.items[0].item, places=("none",))), *g.items[1:]))
    retitled = replace(view, parts=[replace(view.parts[0], title="Technical approach"), *view.parts[1:]])
    assert len({same, fingerprint(changed_text, view), fingerprint(changed_places, view), fingerprint(g, retitled)}) == 4


def test_changed_since_is_false_for_the_bid_the_outline_was_made_from_and_true_after_an_item_changes(tmp_path):
    ledger, view, g = made_up(tmp_path)
    record = {"built_from": fingerprint(g, view)}
    assert changed_since(ledger, view, record) is False
    ledger.edit_fact("f_r2", {"text": "Data must be kept for 9 years"})
    assert changed_since(ledger, view, record) is True


def test_the_fingerprint_ignores_what_the_model_never_sees(tmp_path):
    ledger, view, g = made_up(tmp_path)
    moved = replace(g, items=tuple(replace(e, hint="elsewhere", heading="another") for e in g.items))
    assert fingerprint(moved, view) == fingerprint(g, view)
    assert isinstance(g.items[0], Entry) and isinstance(g.items[0].item, Item) and isinstance(view.parts[0], Part)


def test_a_small_hand_built_bid_has_the_shapes_the_later_steps_read():
    g = small()
    assert [e.label for e in g.answer_items] == ["R1", "R2", "G1"] and [e.label for e in g.place_criteria] == ["C1", "C2"]


def dated(fid: str, value: str, doc_id: str, *, level: int = 1, flags: tuple[str, ...] = ()) -> dict:
    """A date fact that states the key proposal.due."""
    return {**f(fid, "D", f"Proposals due: {value}", level=level, flags=flags), "key": "proposal.due", "value": value, "doc_id": doc_id}


def paper(no: int, doc_id: str, label: str, issued: str | None) -> BidDocument:
    return BidDocument(no, doc_id, f"{doc_id}.pdf", f"{doc_id}.pdf", "x", issue_date=issued, label=label)


DOCS = [paper(1, "doc", "RFP", "2026-10-01"), paper(2, "add1", "Addendum 1", "2026-11-20")]


def test_the_due_date_from_a_buyer_fact_names_its_document_and_fact(tmp_path):
    ledger, _ = make_bid(tmp_path, with_facts(dated("f_due", "March 3", "doc"), dated("f_q", "May 1", "doc") | {"key": "questions.due"}))
    assert due_of(ledger.state(), DOCS, set()) == {"value": "March 3", "source": "document", "doc": "RFP", "fact_id": "f_due", "set_on": ""}
    assert due_of(ledger.state(), [], set())["doc"] == ""  # a document not among the buyer's is not named


def test_a_due_date_the_team_set_says_so_and_when_and_undoing_it_goes_back_to_the_document(tmp_path):
    ledger, _ = make_bid(tmp_path, with_facts(dated("f_due", "March 3", "doc")))
    entry = ledger.set_value("proposal.due", "March 10", source="chat", reason="the buyer moved it on a call")
    got = due_of(ledger.state(), DOCS, set())
    assert {k: got[k] for k in ("value", "source", "doc", "fact_id")} == {"value": "March 10", "source": "team", "doc": "", "fact_id": ""}
    assert got["set_on"] == ledger.log()[-1]["at"][:10] and len(got["set_on"]) == 10
    ledger.undo(entry["entry_id"])
    assert due_of(ledger.state(), DOCS, set()) == {"value": "March 3", "source": "document", "doc": "RFP", "fact_id": "f_due", "set_on": ""}


def test_a_teams_due_date_a_later_document_retired_comes_from_that_document_and_its_fact():
    team = {"id": "c_1", "at": "2026-11-02T10:00:00", "source": "ui", "op": "set_value", "fields": {"key": "proposal.due", "value": "March 10"}}
    retire = {"id": "c_2", "at": "2026-11-21T09:00:00", "source": "ui", "op": "retire", "fact_id": None, "target": "c_1",
              "fields": {"key": "proposal.due", "doc_id": "add1", "label": "Addendum 1"}}
    facts = [dated("f_add", "March 17", "add1")]
    values = current_values(facts, [team, retire])  # the value record as the ledger builds it: the team's value kept in `earlier`
    assert [(e["value"], e["retired_by"]) for e in values[0]["earlier"]] == [("March 10", "Addendum 1")]
    state = State(facts=facts, conflicts=[], values=values, live=[team, retire])
    assert due_of(state, DOCS, set()) == {"value": "March 17", "source": "document", "doc": "Addendum 1", "fact_id": "f_add", "set_on": ""}
    assert due_of(state, DOCS[:1], set())["doc"] == ""  # only a buyer document is named


def test_a_due_date_only_our_own_records_give_names_no_document_or_fact(tmp_path):
    ledger, _ = make_bid(tmp_path, with_facts(dated("f_said", "March 9", "call-notes", level=2)))
    assert due_of(ledger.state(), DOCS, {"f_said"}) == {"value": "March 9", "source": "internal", "doc": "", "fact_id": "", "set_on": ""}


def test_no_due_date_gives_none(tmp_path):
    ledger, _ = make_bid(tmp_path)
    assert due_of(ledger.state(), DOCS, set()) is None
    empty = State(facts=[], conflicts=[], values=[{"key": "proposal.due", "value": "", "fact_ids": [], "entry_id": None}])
    assert due_of(empty, DOCS, set()) is None


def test_gather_carries_the_due_date_of_the_bid(tmp_path):
    _, _, g = made_up(tmp_path, with_facts(dated("f_due", "March 3", "doc")))
    assert g.due == {"value": "March 3", "source": "document", "doc": "", "fact_id": "f_due", "set_on": ""}  # the made-up bid lists no documents
    _, _, g = made_up(tmp_path / "said", with_facts(dated("f_due", "March 3", "doc", level=2)))
    assert g.due == {"value": "March 3", "source": "internal", "doc": "", "fact_id": "", "set_on": ""}
    assert made_up(tmp_path / "other")[2].due is None


def test_the_fingerprint_changes_when_the_due_date_its_source_or_the_day_it_was_set_changes(tmp_path):
    _, view, g = made_up(tmp_path)
    due = {"value": "March 3", "source": "document", "doc": "RFP", "fact_id": "f_due", "set_on": ""}
    prints = {fingerprint(replace(g, due=d), view) for d in (
        None, due, {**due, "value": "March 10"}, {**due, "source": "team", "doc": "", "fact_id": ""},
        {**due, "source": "team", "doc": "", "fact_id": "", "set_on": "2026-11-02"})}
    assert len(prints) == 5
    assert fingerprint(replace(g, due={**due, "doc": "Request for proposal"}), view) == fingerprint(replace(g, due=due), view)


def test_the_internal_fact_ids_are_those_not_of_a_buyer_document_and_those_of_an_internal_document(tmp_path, monkeypatch):
    notes = {**f("f_n1", "R", "Pricing must stay under the incumbent"), "doc_id": "deal-notes-1"}
    ledger, _ = make_bid(tmp_path, with_facts(f("f_c1", "R", "Weekly reports, said on the call", level=2), notes))
    documents = [*DOCS, BidDocument(3, "deal-notes-1", "notes.md", "notes.md", "x", playbook="deal-notes")]
    monkeypatch.setattr(ledger.bid, "manifest", lambda: SimpleNamespace(documents=documents))
    got = internal_fact_ids(ledger)
    assert {"f_c1", "f_n1", "f_r3"} - got == {"f_r3"} and not got & {"f_r1", "f_g1"}  # a deleted buyer fact is not internal
