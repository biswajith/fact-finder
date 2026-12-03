"""The unit-ID grammar (`domain/units.py`): which strings are unit IDs, what each is, and where it sorts."""

import pytest

from fact_extractor.domain.units import UNIT_ID, id_position, kind_of_id, picture_of

GOOD = {
    "p1.1": "sentence", "p12.34": "sentence", "p4.h1": "heading", "p4.t1r3": "table_row", "p4.f1": "picture",
    "p4.f1.12": "reading",
}
BAD = ["", "p.1", "p1", "1.1", "p1.", "p1.h", "p1.t1", "p1.t1r", "p1.f", "p1.f1.", "p1.f1.2.3", "p1.x2", "P1.1", "d1:p1.1", " p1.1",
       "p1.1 ", "p1.h1.2", "p1.1.2"]


@pytest.mark.parametrize("uid,kind", GOOD.items())
def test_an_id_of_a_known_shape_matches_and_says_what_it_is(uid, kind):
    assert UNIT_ID.match(uid) and kind_of_id(uid) == kind


@pytest.mark.parametrize("uid", BAD)
def test_anything_else_is_not_a_unit_id(uid):
    assert UNIT_ID.match(uid) is None and kind_of_id(uid) == "" and picture_of(uid) == ""


def test_a_picture_and_its_reading_lines_belong_to_one_picture():
    assert [picture_of(u) for u in ("p4.f1", "p4.f1.3", "p4.2", "p4.h1")] == ["p4.f1", "p4.f1", "", ""]


def test_ids_sort_by_page_then_number_with_sentences_before_the_other_kinds_of_the_same_number():
    ids = ["p4.f1.2", "p4.2", "p4.f1", "p4.1", "p4.f1.1", "p3.f2", "p4.h1", "p4.t1r1", "p10.1", "p4.10", "zzz"]
    assert sorted(ids, key=id_position) == [
        "p3.f2", "p4.1", "p4.h1", "p4.t1r1", "p4.f1", "p4.f1.1", "p4.f1.2", "p4.2", "p4.10", "p10.1", "zzz"]
