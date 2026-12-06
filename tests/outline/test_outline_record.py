"""The stored record: round trip, ID, where it is kept, and when it is out of date."""

from __future__ import annotations

import time
from dataclasses import replace

from ledger_kit import make_ledger
from outlinekit import bid_view, f, make_bid, row, scoped

from fact_extractor.outline import (Outline, apply_placements, check, is_stale, make, scope, store, stored_outline,
                                    stored_outlines)


def built(tmp_path, **kw):
    ledger, view = make_bid(tmp_path)
    basis = scope(ledger, view, **kw)
    return ledger, view, basis, make(basis, about="the technical volume", internal=False, created="2026-12-05T10:00:00+00:00")


def test_the_record_holds_what_the_plan_says_and_round_trips(tmp_path):
    _, _, basis, o = built(tmp_path, volume="Volume 1")
    raw = o.to_json()
    assert set(raw) == {"id", "about", "volume", "internal", "structure", "parts", "items", "not_placed", "excluded", "out_of_scope",
                        "coverage", "built_from", "created"}
    assert (o.volume, o.internal, o.structure, o.excluded) == ("Volume 1", False, "buyer", 1)
    assert set(raw["parts"][0]) == {"key", "volume", "label", "title", "kind", "limit", "cite", "criteria"}
    assert set(raw["items"][0]) == {"key", "list", "ref", "text", "fact_ids", "units", "priority", "source", "places", "placed_by"}
    assert Outline.from_json(raw) == o and Outline.from_json(raw).to_json() == raw


def test_the_id_is_a_hash_of_the_content_and_changes_with_it(tmp_path):
    _, _, basis, o = built(tmp_path)
    assert o.id.startswith("o_") and len(o.id) == 12
    again = make(basis, about="the technical volume", internal=False, created="2026-12-05T10:00:00+00:00")
    assert again.id == o.id  # same content, same ID
    assert make(basis, about="the whole response", internal=False, created="2026-12-05T10:00:00+00:00").id != o.id
    assert make(basis, about="the technical volume", internal=True, created="2026-12-05T10:00:00+00:00").id != o.id
    assert make(basis, about="the technical volume", internal=False, created="2026-12-06T10:00:00+00:00").id != o.id


def test_an_outline_is_stored_under_chat_outlines_and_read_back(tmp_path):
    ledger, _, _, o = built(tmp_path)
    paths = ledger.bid.paths
    assert stored_outlines(paths) == set() and stored_outline(paths, o.id) is None
    store(paths, o)
    assert paths.outline(o.id) == paths.chat / "outlines" / f"{o.id}.json"
    assert stored_outlines(paths) == {o.id} and stored_outline(paths, o.id) == o
    assert stored_outline(paths, "o_0000000000") is None and stored_outline(paths, "../x") is None


def test_the_fingerprint_is_the_same_for_the_same_bid_and_not_stale(tmp_path):
    ledger, view, _, o = built(tmp_path)
    assert not is_stale(o, ledger, view)
    assert not is_stale(replace(o, items=(), id="x"), ledger, view)  # what the model placed is not what it was built from


def test_an_outline_is_stale_after_a_fact_edit_a_delete_a_new_row_or_a_new_part(tmp_path):
    ledger, view, _, o = built(tmp_path)
    ledger.edit_fact("f_g2", {"text": "A bond of 10% must be returned with the bid"})
    assert is_stale(o, ledger, view)
    ledger2, view2, _, o2 = built(tmp_path / "b")
    ledger2.delete("f_r2")
    assert is_stale(o2, ledger2, view2)
    ledger3, view3, _, o3 = built(tmp_path / "c")
    view3.rows.append(row("r9", "R-9", "New row", ("whole",)))
    assert is_stale(o3, ledger3, view3)
    ledger4, view4, _, o4 = built(tmp_path / "d")
    view4.excluded.append(row("r10", "R-10", "Dropped", ()))
    assert is_stale(o4, ledger4, view4)  # the excluded count is part of what it was built from
    ledger5, view5, _, o5 = built(tmp_path / "e")
    view5.parts[0] = replace(view5.parts[0], limit="5 pages")
    assert is_stale(o5, ledger5, view5)


def test_a_customer_outline_is_checked_against_its_own_sections_and_one_whose_volume_is_gone_is_stale(tmp_path):
    ledger, view, _, o = built(tmp_path, sections=["Our approach"])
    assert o.structure == "customer" and not is_stale(o, ledger, view)
    ledger, view, _, v = built(tmp_path / "v", volume="Volume 1")
    view.parts[:] = [p for p in view.parts if p.volume != "Volume 1"]
    assert is_stale(v, ledger, view)
    view.blocks.clear()
    assert is_stale(o, ledger, view)  # the matrix is no longer drafted


def test_a_bid_with_no_structure_has_the_structure_none_and_keeps_the_whole_and_none_places(tmp_path):
    ledger, view = make_bid(tmp_path)
    view.parts.clear()
    view.rows[:] = [r for r in view.rows if not r.place.targets or r.place.targets[0] in ("whole", "none")]
    basis = scope(ledger, view)
    assert basis.structure.source == "none" and basis.structure.parts == ()
    assert make(basis, about="all", internal=False, created="t").coverage["forms"] == {"total": 0}


def test_a_bid_of_300_requirements_is_listed_stored_and_checked_quickly(tmp_path):
    facts = [f(f"f_q{n}", "R", f"Requirement number {n} must be met") for n in range(300)]
    ledger = make_ledger(tmp_path, facts)
    view = bid_view()
    view.rows[:] = [row(f"k{n}", f"R-{n}", f"Row {n}", ("whole",) if n % 3 else ("Volume 1 / 3", "Volume 1 / 4"), (f"f_q{n}",))
                    for n in range(150)]
    view.outside.clear()
    view.unplaced.clear()
    view.excluded.clear()
    started = time.perf_counter()
    basis = scope(ledger, view)
    assert sum(i.list == "requirement" for i in basis.items) == 300  # 150 rows, 150 facts no row holds
    open_ = {i.key: "no answer" for i in basis.items if not i.places}
    got, reasons = apply_placements(basis.items, {k: (["whole"], "") for k in list(open_)[:100]}, basis.structure.parts)
    rest = {k: "no answer" for k in open_ if k not in reasons and not next(i for i in got if i.key == k).places}
    o = make(basis, about="all", internal=False, created="t", items=got, not_placed=rest)
    check(o, listed=basis.items)
    store(ledger.bid.paths, o)
    assert not is_stale(o, ledger, view)
    assert o.coverage["requirement"] == {"total": 300, "placed": 250, "not_placed": 50}
    assert time.perf_counter() - started < 5
