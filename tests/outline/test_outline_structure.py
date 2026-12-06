"""The structure: the buyer's parts, one volume's, the customer's sections, and every refusal."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest
from outlinekit import CRIT_TECH, MGMT, PRICE, TECH, bid_view, block_view, make_bid

from fact_extractor.ledger import Ledger
from fact_extractor.matrix import MatrixService
from fact_extractor.outline import OutlineError, build_lists, scope, structure
from fact_extractor.outline.build import fit

sys.path.insert(0, str(Path(__file__).parents[1] / "bid"))
from test_matrix import read_bid  # noqa: E402


def test_the_buyers_parts_come_in_outline_order_with_their_kind():
    s = structure(bid_view())
    assert s.source == "buyer" and [(p.key, p.kind) for p in s.parts] == [(TECH, "section"), (MGMT, "section"), (PRICE, "form")]
    assert s.parts[0].criteria[0] == CRIT_TECH and s.parts[0].limit == "10 pages" and s.parts[0].volume == "Volume 1"


def test_a_buyer_form_block_also_makes_its_part_a_form():
    v = bid_view()
    v.blocks.append(block_view("buyer form", (MGMT,), "Attachment A"))
    assert {p.key: p.kind for p in structure(v).parts} == {TECH: "section", MGMT: "form", PRICE: "form"}


def test_a_form_block_placed_on_the_whole_proposal_or_a_volume_makes_no_part_a_form():
    v = bid_view()
    v.blocks[:] = [block_view("return form", ("whole",)), block_view("buyer form", ("volume:Volume 1",))]
    assert {p.kind for p in structure(v).parts} == {"section"}


def test_a_volume_keeps_only_its_parts_and_an_unknown_one_names_the_volumes_there_are():
    assert [p.key for p in structure(bid_view(), volume="Volume 1").parts] == [TECH, MGMT]
    with pytest.raises(OutlineError, match=r"no volume 'Volume 9'.*Volume 1; Volume 2"):
        structure(bid_view(), volume="Volume 9")
    with pytest.raises(OutlineError, match="volume is empty"):
        structure(bid_view(), volume=" ")


def test_a_volume_when_the_buyer_names_none_says_so():
    v = bid_view()
    v.parts[:] = [replace(p, volume="") for p in v.parts]
    with pytest.raises(OutlineError, match="name no volume"):
        structure(v, volume="Volume 1")


def test_the_customers_sections_replace_the_buyers_parts():
    s = structure(bid_view(), sections=["Our approach", "Our team"])
    assert s.source == "customer" and [(p.key, p.title, p.kind, p.volume) for p in s.parts] == [
        ("Our approach", "Our approach", "section", ""), ("Our team", "Our team", "section", "")]


def test_every_refusal_says_what_was_wrong():
    with pytest.raises(OutlineError, match="given twice"):
        structure(bid_view(), sections=["A", "B", "A"])
    with pytest.raises(OutlineError, match="title is empty"):
        structure(bid_view(), sections=["A", "  "])
    with pytest.raises(OutlineError, match="sections is empty"):
        structure(bid_view(), sections=[])
    with pytest.raises(OutlineError, match="cannot be sent together"):
        structure(bid_view(), volume="Volume 1", sections=["A"])


def test_no_parts_and_no_sections_is_none_and_an_undrafted_matrix_is_refused():
    v = bid_view()
    v.parts.clear()
    s = structure(v)
    assert (s.source, s.parts) == ("none", ())
    v.blocks.clear()
    with pytest.raises(OutlineError, match="the compliance matrix is not drafted: draft it first"):
        structure(v)


def test_a_volume_drops_the_items_of_the_other_volume_and_counts_them(tmp_path):
    ledger, view = make_bid(tmp_path)
    all_items = build_lists(ledger, view)
    got = scope(ledger, view, volume="Volume 1")
    keys = {i.key for i in got.items}
    # r3 is all of Volume 2: out. r1 is in Volume 1 only; whole and the volume itself stay in scope.
    assert "row:r3" not in keys and {"row:r1", "row:r4", "row:r5", "row:r6", "fact:f_r2"} <= keys
    assert got.out_of_scope == {"requirement": 1, "criterion": 0, "gate": 0}
    price = next(i for i in got.items if i.text.startswith("Price"))
    assert price.places == (TECH,)  # its Volume 2 place is another outline's
    assert len(all_items) == len(got.items) + 1
    two = scope(ledger, view, volume="Volume 2")
    assert {i.key for i in two.items if i.list == "requirement"} == {"row:r3", "row:r4", "row:r5", "row:r6", "fact:f_r2"}
    assert two.out_of_scope == {"requirement": 2, "criterion": 1, "gate": 1}  # rows r1 and r2, the technical criterion, gate f_g1


def test_a_part_of_another_volume_alone_is_out_but_with_the_whole_it_is_in(tmp_path):
    ledger, view = make_bid(tmp_path)
    two = scope(ledger, view, volume="Volume 2")
    out_keys = {i.key for i in build_lists(ledger, view)} - {i.key for i in two.items}
    assert out_keys == {"row:r1", "row:r2", "criterion:" + CRIT_TECH, "gate:f_g1"}
    got = fit(build_lists(ledger, view), structure(view, volume="Volume 2"), volume="Volume 2", view=view)[0]
    assert next(i for i in got if i.key == "criterion:Price (40 points)").places == (PRICE,)


def test_customer_sections_drop_the_buyers_part_places_and_leave_the_item_unplaced(tmp_path):
    ledger, view = make_bid(tmp_path)
    got = scope(ledger, view, sections=["Our approach"])
    by = {i.key: i for i in got.items}
    assert by["row:r1"].places == () and by["row:r1"].placed_by == ""
    assert by["row:r4"].places == ("whole",) and by["row:r5"].places == ("none",) and by["row:r3"].places == ("volume:Volume 2",)
    assert got.out_of_scope == {"requirement": 0, "criterion": 0, "gate": 0}


async def test_the_part_kind_on_a_drafted_bid(tmp_path):
    """The test RFP drafted with a scripted model. Its requirement form (a buyer form) is placed at Section 1, the narrative
    section that answers the requirements, so by the rule as stated Section 1 is a "form". Recorded, not fixed: the rule
    cannot tell a form that is returned in its own part from one that is answered in a section."""
    bid, model = await read_bid(tmp_path)
    ledger = Ledger(bid)
    svc = MatrixService(model)
    await svc.draft(ledger)
    s = structure(svc.view(ledger))
    assert [(p.key, p.kind) for p in s.parts] == [("Section 1", "form"), ("Section 2", "section")]  # the rule as stated
