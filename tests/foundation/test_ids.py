"""Every ID rule, pinned to the output of the code it replaced (stored IDs and correction logs depend on it)."""

from __future__ import annotations

from fact_extractor.domain import ids
from fact_extractor.domain.types import DocId, FactId


def test_fact_id_holds_only_the_document_and_the_unit() -> None:
    assert ids.fact_id("rfp", "p1.1") == "f_35186f19c2"
    assert ids.fact_id("add1", "p1.1") == "f_3505769ce1"
    assert ids.fact_id("D 1", "p10.t3r2") == "f_6de787db91"
    assert ids.fact_id("rfp", "p2.3") == "f_ee1f036cfc"
    assert ids.fact_id("add1", "p1.2") == "f_19c4d90848"


def test_contradiction_id_ignores_the_order_of_the_units() -> None:
    a = ids.contradiction_id(DocId("rfp"), ["p3.2", "p1.3"])
    assert a == ids.contradiction_id(DocId("rfp"), ["p1.3", "p3.2"])
    assert a.startswith("f_") and len(a) == 12
    assert a != ids.fact_id("rfp", "p1.3")


def test_relation_id_is_stable() -> None:
    assert ids.relation_id(("add1", "p1.1"), "REPLACES", ("rfp", "p1.1")) == "r_ce0cbc22fb"
    assert ids.relation_id(("notes", "p1.1"), "CONFIRMS", ("call", "p4.2")) == "r_0e7c4bcacf"
    assert ids.relation_id(("add1", "p1.2"), "REMOVES", ("rfp", "p2.3")) == "r_8f015c9782"


def test_conflict_id_is_the_set_of_facts_and_a_reason() -> None:
    a, b = FactId("f_3505769ce1"), FactId("f_35186f19c2")
    assert ids.conflict_id([a, b], "replaced") == "d:0f65bfe912"
    assert ids.conflict_id([b, a, a], "replaced") == "d:0f65bfe912"
    assert ids.conflict_id([FactId("f_ee1f036cfc"), FactId("f_19c4d90848")], "disagrees") == "d:52c7d706f6"
    assert ids.conflict_id([a, b], "disagrees") != ids.conflict_id([a, b], "replaced")


def test_group_id_depends_on_scope_kind_and_members_not_their_order() -> None:
    members = ["f_a", "f_b", "f_c"]
    gid = ids.group_id("durham", "list", members)
    assert gid == ids.group_id("durham", "list", reversed(members))
    assert gid.startswith("g_")
    assert gid != ids.group_id("durham", "same", members)
    assert gid != ids.group_id("other-bid", "list", members)


def test_group_id_is_the_recorded_one() -> None:
    assert ids.group_id("doc", "list", ["f_b", "f_a"]) == "g_e79d8069c0"
    assert ids.group_id("doc", "list", ["f_35186f19c2", "f_ee1f036cfc"]) == "g_51a1095fad"
    assert ids.group_id("doc", "list", ["f_3505769ce1", "f_35186f19c2"]) == "g_aa838e525d"


def test_pair_id_is_the_two_facts_in_any_order_and_the_reason() -> None:
    assert ids.pair_id("f_35186f19c2", "f_3505769ce1", "same-value") == "p_fbcc574f47"
    assert ids.pair_id("f_3505769ce1", "f_35186f19c2", "same-value") == "p_fbcc574f47"
    assert ids.pair_id("f_ee1f036cfc", "f_19c4d90848", "depends") == "p_7770c2905e"
    assert ids.pair_id("f_19c4d90848", "f_ee1f036cfc", "depends") == "p_7770c2905e"
