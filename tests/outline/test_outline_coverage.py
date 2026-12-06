"""Counting, the guard that nothing is lost, and applying the model's placements."""

from __future__ import annotations

from dataclasses import replace

import pytest
from outlinekit import MGMT, PRICE, TECH, scoped

from fact_extractor.outline import Item, OutlineError, apply_placements, check, coverage, make


def it(key, lst="requirement", places=(), by=""):
    return Item(key, lst, key, f"text of {key}", (), (), "", "matrix", places, by if places else "")


def part_keys(tmp_path):
    return scoped(tmp_path).structure.parts


def test_coverage_counts_an_item_with_several_places_once_and_every_kind_of_place_as_placed(tmp_path):
    parts = part_keys(tmp_path)
    items = [it("a", places=(TECH, MGMT), by="matrix"), it("b", places=("whole",), by="matrix"),
             it("c", places=("volume:Volume 1",), by="matrix"), it("d", places=("none",), by="matrix"), it("e"),
             it("k", "criterion", (TECH,), "matrix"), it("g", "gate")]
    got = coverage(items, parts)
    assert got["requirement"] == {"total": 5, "placed": 4, "not_placed": 1}
    assert got["criterion"] == {"total": 1, "placed": 1, "not_placed": 0}
    assert got["gate"] == {"total": 1, "placed": 0, "not_placed": 1}
    assert got["forms"] == {"total": 1}  # the price form


def test_coverage_does_not_count_a_place_this_outline_does_not_have(tmp_path):
    assert coverage([it("a", places=("Volume 9 / 1",))], part_keys(tmp_path))["requirement"]["placed"] == 0


def test_a_fresh_outline_passes_the_check_once_its_unplaced_items_say_why(tmp_path):
    basis = scoped(tmp_path)
    open_ = {i.key for i in basis.items if not i.places}
    assert open_ == {"row:r6", "fact:f_r2", "gate:f_g2", "gate:f_x1"}
    with pytest.raises(OutlineError, match="neither placed nor listed as not placed"):
        check(make(basis, about="all", internal=False, created="t"), listed=basis.items)
    outline = make(basis, about="all", internal=False, created="t", not_placed={k: "no answer" for k in open_})
    check(outline, listed=basis.items)
    assert outline.coverage["requirement"] == {"total": 7, "placed": 5, "not_placed": 2}


def test_check_catches_an_item_lost_on_the_way(tmp_path):
    basis = scoped(tmp_path)
    reasons = {k.key: "no answer" for k in basis.items if not k.places}
    lost = [i for i in basis.items if i.key != "row:r1"]  # a placement step dropped the first row
    outline = make(basis, about="all", internal=False, created="t", items=lost, not_placed=reasons)
    with pytest.raises(OutlineError, match=r"1 item\(s\) of the bid's lists are not in the outline: row:r1"):
        check(outline, listed=basis.items)


def test_check_catches_an_item_added_that_the_bid_does_not_list(tmp_path):
    basis = scoped(tmp_path)
    reasons = {k.key: "no answer" for k in basis.items if not k.places}
    outline = make(basis, about="all", internal=False, created="t", items=[*basis.items, it("row:new", places=("whole",), by="model")],
                   not_placed=reasons)
    with pytest.raises(OutlineError, match="not in the bid's lists: row:new"):
        check(outline, listed=basis.items)


def test_check_catches_a_place_the_outline_does_not_have_and_a_repeated_key(tmp_path):
    basis = scoped(tmp_path)
    reasons = {k.key: "no answer" for k in basis.items if not k.places}
    items = [replace(i, places=("Volume 1 / 99",), placed_by="model") if i.key == "row:r1" else i for i in basis.items]
    with pytest.raises(OutlineError, match="row:r1' is placed at 'Volume 1 / 99'"):
        check(make(basis, about="all", internal=False, created="t", items=items, not_placed=reasons), listed=basis.items)
    twice = [*basis.items, basis.items[0]]
    with pytest.raises(OutlineError, match="'row:r1' is used twice"):
        check(make(basis, about="all", internal=False, created="t", items=twice, not_placed=reasons), listed=basis.items)


def test_check_refuses_a_missing_reason_a_stray_reason_and_stale_counts(tmp_path):
    basis = scoped(tmp_path)
    reasons = {k.key: "no answer" for k in basis.items if not k.places}
    good = make(basis, about="all", internal=False, created="t", not_placed=reasons)
    with pytest.raises(OutlineError, match="gives no reason"):
        check(replace(good, not_placed={**reasons, "row:r6": "  "}), listed=basis.items)
    with pytest.raises(OutlineError, match="both placed and listed"):
        check(replace(good, not_placed={**reasons, "row:r1": "why"}), listed=basis.items)
    with pytest.raises(OutlineError, match="no item of the outline"):
        check(replace(good, not_placed={**reasons, "row:zzz": "why"}), listed=basis.items)
    with pytest.raises(OutlineError, match="coverage counts are not those"):
        check(replace(good, coverage={}), listed=basis.items)


def test_a_volume_outline_refuses_another_volumes_place(tmp_path):
    basis = scoped(tmp_path, volume="Volume 1")
    reasons = {k.key: "no answer" for k in basis.items if not k.places}
    items = [replace(i, places=("volume:Volume 2",), placed_by="model") if i.key == "row:r6" else i for i in basis.items]
    with pytest.raises(OutlineError, match="row:r6' is placed at 'volume:Volume 2'"):
        check(make(basis, about="v1", internal=False, created="t", items=items, not_placed=reasons), listed=basis.items)


def test_placements_place_the_open_items_and_return_the_reasons(tmp_path):
    basis = scoped(tmp_path)
    got, reasons = apply_placements(basis.items, {"row:r6": ([TECH, "whole"], ""), "fact:f_r2": ([], "answered by the contract")},
                                    basis.structure.parts)
    by = {i.key: i for i in got}
    assert (by["row:r6"].places, by["row:r6"].placed_by) == ((TECH, "whole"), "model")
    assert (by["fact:f_r2"].places, by["fact:f_r2"].placed_by) == ((), "model") and reasons == {"fact:f_r2": "answered by the contract"}
    assert by["row:r1"] == next(i for i in basis.items if i.key == "row:r1")  # untouched
    assert [i.key for i in got] == [i.key for i in basis.items]
    rest = {k.key: "no answer" for k in got if not k.places and k.key not in reasons and not k.placed_by}
    outline = make(basis, about="all", internal=False, created="t", items=got, not_placed={**reasons, **rest})
    check(outline, listed=basis.items)
    assert outline.coverage["requirement"]["placed"] == 6


@pytest.mark.parametrize(("entry", "message"), [
    (("row:nope", ([TECH], "")), "no such item"),
    (("row:r1", ([TECH], "")), "already answered"),
    (("row:r6", ([], "  ")), "send places, or a reason"),
    (("row:r6", ([TECH], "why")), "places or a reason, not both"),
    (("row:r6", ([TECH, TECH], "")), "given twice"),
    (("row:r6", (["Volume 1 / 99"], "")), "not a place of this outline"),
])
def test_placements_are_refused_by_entry(tmp_path, entry, message):
    basis = scoped(tmp_path)
    with pytest.raises(OutlineError, match=message):
        apply_placements(basis.items, dict([entry]), basis.structure.parts)


def test_an_item_the_model_answered_with_a_reason_cannot_be_answered_again(tmp_path):
    basis = scoped(tmp_path)
    got, _ = apply_placements(basis.items, {"row:r6": ([], "outside the proposal")}, basis.structure.parts)
    with pytest.raises(OutlineError, match=r"already answered \(placed by model\)"):
        apply_placements(got, {"row:r6": ([PRICE], "")}, basis.structure.parts)
