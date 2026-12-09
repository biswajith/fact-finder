"""Which picks of a conflict clash (`ledger.clash`): pure, no model."""

from fact_extractor.ledger.clash import ASK, KEEP, SAME, SOURCE, Clash, all_clashes, clashes, exclusive


def edit(fid, flag):
    return {"op": "edit", "fact_id": fid, "fields": {"flags": [flag]}, "add_flag": flag}


def opt(label, *changes, **kw):
    return {"label": label, "text": "", "citation": None, "changes": list(changes), **kw}


def conflict(*options, kind="raised"):
    return {"id": "k_1", "kind": kind, "options": list(options)}


ASKED = opt("Ask the buyer", question=True)


def test_ask_the_buyer_clashes_with_every_other_pick_and_is_exclusive():
    c = conflict(opt("A", edit("f1", "replaced")), opt("B", edit("f2", "replaced")), ASKED)
    assert exclusive(c) == [2]
    assert clashes(c, [0, 2]) == [Clash(0, 2, ASK)]
    assert clashes(c, [0, 1, 2]) == [Clash(0, 2, ASK), Clash(1, 2, ASK)]
    assert clashes(c, [2]) == []  # alone it is fine


def test_a_source_conflict_lets_only_one_citation_win():
    c = conflict(opt("Page 1"), opt("Page 5"), kind="source")
    assert clashes(c, [0, 1]) == [Clash(0, 1, SOURCE)]
    assert clashes(c, [1]) == []


def test_keep_clashes_with_a_pick_that_changes_something():
    c = conflict(opt("Keep both"), opt("Replace A", edit("f1", "replaced")), opt("Replace B", edit("f2", "replaced")))
    assert clashes(c, [0, 1]) == [Clash(0, 1, KEEP)]
    assert clashes(c, [1, 2]) == []  # two picks that change different facts go together
    assert clashes(c, [0]) == []


def test_two_picks_that_change_nothing_do_not_clash():
    assert clashes(conflict(opt("Keep one"), opt("Keep other")), [0, 1]) == []


def test_the_same_fact_with_different_results_clashes_and_with_the_same_result_does_not():
    gone = {"op": "delete", "fact_id": "f1"}
    c = conflict(opt("Flag it", edit("f1", "replaced")), opt("Delete it", gone), opt("Flag it too", edit("f1", "replaced")),
                 opt("Flag other", edit("f1", "risk")))
    assert clashes(c, [0, 1]) == [Clash(0, 1, SAME)]
    assert clashes(c, [0, 2]) == []
    assert clashes(c, [0, 3]) == [Clash(0, 3, SAME)]


def test_the_same_key_with_different_values_clashes():
    def setv(value):
        return {"op": "set_value", "key": "award.date", "value": value, "kind": "decision"}

    c = conflict(opt("Jan", setv("2027-01-02")), opt("Mar", setv("2027-03-01")), opt("Jan again", setv("2027-01-02")))
    assert clashes(c, [0, 1]) == [Clash(0, 1, SAME)]
    assert clashes(c, [0, 2]) == []


def test_all_clashes_lists_every_pair_in_order_and_ignores_indexes_outside():
    c = conflict(opt("Keep"), opt("Change", edit("f1", "replaced")), ASKED)
    assert all_clashes(c) == [Clash(0, 1, KEEP), Clash(0, 2, ASK), Clash(1, 2, ASK)]
    assert clashes(c, [1, 7, -1]) == []
