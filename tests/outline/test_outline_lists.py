"""The three lists: what is an item, what is not, and where each is placed."""

from __future__ import annotations

from outlinekit import CRIT_PRICE, CRIT_TECH, MGMT, PRICE, TECH, make_bid

from fact_extractor.outline import build_lists
from fact_extractor.outline.lists import criteria, current_facts


def listed(tmp_path):
    ledger, view = make_bid(tmp_path)
    return {i.key: i for i in build_lists(ledger, view)}


def test_requirements_are_every_row_not_excluded_and_the_facts_no_row_holds(tmp_path):
    items = listed(tmp_path)
    reqs = {k: i for k, i in items.items() if i.list == "requirement"}
    # rows in the matrix, outside it, not placed; then the one buyer fact no row holds
    assert list(reqs) == ["row:r1", "row:r2", "row:r3", "row:r4", "row:r5", "row:r6", "fact:f_r2"]
    assert reqs["row:r1"].places == (TECH, MGMT) and reqs["row:r1"].priority == "mandatory"
    assert reqs["row:r1"].fact_ids == ("f_r1",) and reqs["row:r1"].units == ("d1:p1.1",) and reqs["row:r1"].source == "matrix"
    assert reqs["row:r5"].places == ("none",)  # answered outside the proposal
    assert reqs["row:r6"].places == ()
    loose = reqs["fact:f_r2"]
    assert (loose.source, loose.places, loose.fact_ids, loose.ref) == ("fact", (), ("f_r2",), "f_r2")


def test_a_requirement_fact_that_is_deleted_replaced_said_on_a_call_or_held_by_an_excluded_row_is_not_an_item(tmp_path):
    ledger, view = make_bid(tmp_path)
    ids = {f["fact_id"] for f in current_facts(ledger)}
    assert "f_r1" in ids and not ids & {"f_r3", "f_g3", "f_r4", "f_r5"}  # deleted, replaced, from a call
    keys = {i.key for i in build_lists(ledger, view)}
    assert not keys & {"fact:f_r3", "fact:f_r4", "fact:f_r5", "fact:f_r6", "row:r7"}
    assert len(view.excluded) == 1  # counted elsewhere, never an item


def test_every_evaluation_fact_in_force_is_a_criterion_in_the_bids_order_and_the_matrix_criteria_are_not_used(tmp_path):
    from outlinekit import FACTS, f

    facts = [*FACTS, f("f_e2", "E", "Delivery plan scored out of 30"), f("f_e1", "E", "Price scored out of 40"),
             f("f_e3", "E", "A scoring note said on a call", level=2), f("f_e4", "E", "Old weights", flags=("replaced",))]
    ledger, view = make_bid(tmp_path, facts)
    found = [i for i in build_lists(ledger, view) if i.list == "criterion"]
    assert [(i.key, i.ref, i.text, i.fact_ids, i.source, i.places) for i in found] == [
        ("criterion:f_e2", "f_e2", "Delivery plan scored out of 30", ("f_e2",), "fact", ()),
        ("criterion:f_e1", "f_e1", "Price scored out of 40", ("f_e1",), "fact", ())]
    assert not {CRIT_TECH, CRIT_PRICE} & {i.text for i in found}  # the matrix's criteria give way to the facts


def test_with_no_evaluation_fact_the_matrix_criteria_are_used_once_each_with_no_place(tmp_path):
    ledger, view = make_bid(tmp_path)
    found = criteria(current_facts(ledger), view)
    assert [(i.key, i.text, i.places, i.fact_ids, i.source) for i in found] == [
        (f"criterion:{CRIT_TECH}", CRIT_TECH, (), (), "matrix"), (f"criterion:{CRIT_PRICE}", CRIT_PRICE, (), (), "matrix")]


def test_a_gate_takes_the_places_of_the_row_that_holds_it_else_none(tmp_path):
    items = listed(tmp_path)
    gates = {k: i for k, i in items.items() if i.list == "gate"}
    assert list(gates) == ["gate:f_g1", "gate:f_g2", "gate:f_x1"]  # the deleted gate is not one
    assert gates["gate:f_g1"].places == (TECH,)
    assert gates["gate:f_g2"].places == () and gates["gate:f_g2"].source == "fact"


def test_a_gate_in_two_rows_has_the_union_of_their_places(tmp_path):
    ledger, view = make_bid(tmp_path)
    from outlinekit import row
    view.rows.append(row("r8", "R-8", "ISO again", (TECH, PRICE), ("f_g1",)))
    gate = next(i for i in build_lists(ledger, view) if i.key == "gate:f_g1")
    assert gate.places == (TECH, PRICE)


def test_a_gate_inside_a_requirement_row_is_an_item_of_both_lists(tmp_path):
    items = listed(tmp_path)
    assert items["row:r2"].fact_ids == ("f_g1",) and items["gate:f_g1"].fact_ids == ("f_g1",)
    assert items["row:r2"].key != items["gate:f_g1"].key


def test_keys_are_unique(tmp_path):
    ledger, view = make_bid(tmp_path)
    keys = [i.key for i in build_lists(ledger, view)]
    assert len(keys) == len(set(keys))


def test_a_layout_fact_no_row_holds_is_an_item_and_one_a_row_holds_is_not_doubled(tmp_path):
    from outlinekit import FACTS, f, row

    facts = [*FACTS, f("f_s1", "S", "Proposers must name each file by the part it holds"), f("f_s2", "S", "Pages are numbered", flags=("mandatory",)),
             f("f_s3", "S", "A layout rule a call stated", level=2), f("f_s4", "S", "A layout rule of an excluded row"),
             f("f_s5", "S", "A deleted layout rule"), f("f_e9", "E", "An evaluation fact is a criterion, not a requirement")]
    ledger, view = make_bid(tmp_path, facts)
    ledger.delete("f_s5")
    view.rows.append(row("r9", "R-9", "Number the pages", (TECH,), ("f_s2",)))
    view.excluded.append(row("r10", "R-10", "Not ours", (TECH,), ("f_s4",)))
    got = {i.key: i for i in build_lists(ledger, view)}
    assert [k for k in got if k.startswith("fact:")] == ["fact:f_r2", "fact:f_s1"]  # f_s2 is in a row, f_s3 is a call, f_s4 is excluded, f_s5 is deleted
    s1 = got["fact:f_s1"]
    assert (s1.list, s1.source, s1.places, s1.fact_ids, s1.text) == ("requirement", "fact", (), ("f_s1",), "Proposers must name each file by the part it holds")
    assert [i.key for i in got.values() if "f_s2" in i.fact_ids] == ["row:r9"]


def test_an_example_is_not_in_force_so_it_is_never_a_requirement_or_a_gate(tmp_path):
    from outlinekit import FACTS, f

    facts = [*FACTS, f("f_s7", "S", "A file named like Part-2-Pricing.pdf", flags=("example",)),
             f("f_g7", "G", "A sample certificate dated last year", flags=("example",))]
    ledger, view = make_bid(tmp_path, facts)
    assert not {x["fact_id"] for x in current_facts(ledger)} & {"f_s7", "f_g7"}
    assert not {i.key for i in build_lists(ledger, view)} & {"fact:f_s7", "gate:f_g7"}
