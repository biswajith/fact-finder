"""Step 1: the items with their labels, hints and headings, the buyer's documents, and the fingerprint."""

from __future__ import annotations

from dataclasses import replace

from ledger_kit import cite
from outlinekit import CRIT_PRICE, CRIT_TECH, FACTS, bid_view, f, make_bid, part
from stepkit import durham, small

from fact_extractor.bid.manifest import BidDocument
from fact_extractor.matrix.model import Part
from fact_extractor.outline.gather import Entry, due_of, fingerprint, gather, internal_guard, one_line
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


def test_with_no_criteria_in_the_matrix_every_evaluation_fact_is_a_criterion(tmp_path):
    view = replace(bid_view(), parts=[part("V / 1", "V", "1", "One")])
    _, _, g = made_up(tmp_path, with_facts(f("f_e1", "E", "Quality counts for 60 points"), f("f_e2", "E", "Price counts for 40")), view)
    crit = g.criteria
    assert [(e.label, e.item.key, e.item.text, e.item.source) for e in crit] == [
        ("C1", "criterion:f_e1", "Quality counts for 60 points", "fact"), ("C2", "criterion:f_e2", "Price counts for 40", "fact")]


def test_layout_facts_are_the_submission_and_evaluation_facts_in_force(tmp_path):
    facts = with_facts(f("f_s1", "S", "Send two copies"), f("f_e1", "E", "Scored out of 100"), f("f_s2", "S", "A call said so", level=2))
    _, _, g = made_up(tmp_path, facts)
    assert g.layout_facts == [{"fact_id": "f_s1", "category": "S", "text": "Send two copies"},
                              {"fact_id": "f_e1", "category": "E", "text": "Scored out of 100"}]
    assert "f_s2" not in {x["fact_id"] for x in g.facts} and "f_r1" in {x["fact_id"] for x in g.facts}


def test_the_helpers_split_the_items_by_kind_and_find_a_label(tmp_path):
    _, _, g = made_up(tmp_path)
    assert [e.label for e in g.criteria] == ["C1", "C2"] and "C1" not in [e.label for e in g.answer_items]
    assert [e.label for e in g.answer_items][-3:] == ["G1", "G2", "G3"] and len(g.answer_items) == 10
    assert g.by_label["R2"].item.key == "row:r2" and list(g.by_label)[0] == "R1"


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


def test_the_fingerprint_ignores_what_the_model_never_sees(tmp_path):
    ledger, view, g = made_up(tmp_path)
    moved = replace(g, items=tuple(replace(e, hint="elsewhere", heading="another") for e in g.items))
    assert fingerprint(moved, view) == fingerprint(g, view)
    assert isinstance(g.items[0], Entry) and isinstance(g.items[0].item, Item) and isinstance(view.parts[0], Part)


def test_a_small_hand_built_bid_has_the_shapes_the_later_steps_read():
    g = small()
    assert [e.label for e in g.answer_items] == ["R1", "R2", "G1"] and [e.label for e in g.criteria] == ["C1", "C2"]


def dated(fid: str, value: str, doc_id: str, *, level: int = 1, flags: tuple[str, ...] = ()) -> dict:
    """A date fact that states the key proposal.due."""
    return {**f(fid, "D", f"Proposals due: {value}", level=level, flags=flags), "key": "proposal.due", "value": value, "doc_id": doc_id}


def paper(no: int, doc_id: str, label: str, issued: str | None) -> BidDocument:
    return BidDocument(no, doc_id, f"{doc_id}.pdf", f"{doc_id}.pdf", "x", issue_date=issued, label=label)


DOCS = [paper(1, "rfp", "RFP", "2026-10-01"), paper(2, "add1", "Addendum 1", "2026-11-20")]


def test_the_due_date_is_the_value_of_proposal_due_from_the_latest_document():
    facts = [dated("f_a", "2026-11-20", "rfp"), dated("f_b", "2026-12-04 2:00 PM MT", "add1")]
    assert due_of(facts, DOCS) == {"value": "2026-12-04 2:00 PM MT", "fact_id": "f_b", "doc": "Addendum 1"}
    assert due_of(facts[:1], DOCS) == {"value": "2026-11-20", "fact_id": "f_a", "doc": "RFP"}


def test_the_due_date_ignores_other_keys_a_call_and_a_bid_that_states_none():
    other = {**dated("f_c", "2026-12-30", "add1"), "key": "questions.due"}
    call = dated("f_d", "2027-01-15", "rfp", level=2)
    assert due_of([dated("f_a", "2026-11-20", "rfp"), other, call], DOCS)["fact_id"] == "f_a"  # a call ranks below a buyer document
    assert due_of([other], DOCS) is None and due_of([], DOCS) is None
    assert due_of([{**dated("f_e", "", "rfp")}], DOCS) is None


def test_a_due_date_whose_document_is_not_known_has_no_name(tmp_path):
    assert due_of([dated("f_a", "2026-11-20", "gone")], DOCS) == {"value": "2026-11-20", "fact_id": "f_a", "doc": ""}


def test_gather_carries_the_due_date_of_the_buyers_facts_in_force(tmp_path):
    _, _, g = made_up(tmp_path, with_facts(dated("f_due", "March 3", "doc")))
    assert g.due == {"value": "March 3", "fact_id": "f_due", "doc": ""}  # the made-up bid lists no documents
    _, _, g = made_up(tmp_path, with_facts(dated("f_due", "March 3", "doc", flags=("replaced",))))
    assert g.due is None
    assert made_up(tmp_path / "other")[2].due is None
