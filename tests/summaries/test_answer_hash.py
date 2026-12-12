"""The staleness hash of a card's answer: facts cited, documents read, prompt."""

from __future__ import annotations

from fact_extractor.summaries.answer_hash import MISSING, OPEN_CONFLICTS, HashInputs, fact_digest, inputs_for, why_stale

F1 = {"fact_id": "f_1", "category": "D", "text": "Due March 3", "flags": ["mandatory", "risk"], "status": "valid"}
F2 = {"fact_id": "f_2", "category": "R", "text": "Support 24/7", "flags": []}
FACTS = {"f_1": F1, "f_2": F2}


def h(cited=("f_1",), facts=FACTS, docs=("d1:a",), prompt="p"):  # noqa: ANN001, ANN201
    return inputs_for(cited, facts, documents=docs, prompt=prompt).digest()


def test_the_same_inputs_give_the_same_hash_whatever_the_order() -> None:
    assert h() == h()
    assert h(("f_1", "f_2"), docs=("d1:a", "d2:b")) == h(("f_2", "f_1"), docs=("d2:b", "d1:a"))
    assert h(facts={"f_1": {**F1, "flags": ["risk", "mandatory"]}}) == h()


def test_a_cited_fact_that_changes_changes_the_hash_and_an_uncited_one_does_not() -> None:
    assert h(facts={**FACTS, "f_1": {**F1, "text": "Due March 5"}}) != h()
    assert h(facts={**FACTS, "f_1": {**F1, "flags": []}}) != h()
    assert h(facts={**FACTS, "f_1": {**F1, "resolution": {"chosen": "f_2"}}}) != h()
    assert h(facts={**FACTS, "f_2": {**F2, "text": "Support 9-5"}}) == h()


def test_a_deleted_fact_and_a_fact_that_is_gone_both_make_it_stale() -> None:
    assert h(facts={**FACTS, "f_1": {**F1, "deleted": True}}) != h()
    gone = inputs_for(["f_1"], {}, documents=["d1:a"], prompt="p")
    assert gone.facts == {"f_1": MISSING} and gone.digest() != h()


def test_the_documents_and_the_prompt_are_part_of_it() -> None:
    assert h(docs=("d1:b",)) != h()
    assert h(docs=("d1:a", "d2:b")) != h()
    assert h(prompt="q") != h()


def test_the_inputs_survive_a_round_trip_and_say_what_moved() -> None:
    then = inputs_for(["f_1", "f_2"], FACTS, documents=["d1:a"], prompt="p")
    assert HashInputs.from_json(then.to_json()) == then
    assert why_stale(then, then) == []
    now = inputs_for(["f_1", "f_2"], {"f_1": {**F1, "text": "x"}, "f_2": F2}, documents=["d1:a", "d2:b"], prompt="q")
    assert why_stale(then, now) == ["1 cited fact changed: f_1", "the documents read changed", "the card's prompt changed"]


def test_a_fact_with_no_note_and_no_open_conflict_hashes_as_it_did_before_they_were_counted() -> None:
    assert fact_digest(F1) == "222a8acbe016d82c"  # computed from the code before the note and the conflicts were added
    assert fact_digest({**F1, "note": ""}) == fact_digest({**F1, OPEN_CONFLICTS: []}) == "222a8acbe016d82c"


def test_a_cited_fact_s_note_is_part_of_the_hash_only_when_there_is_one() -> None:
    assert h(facts={**FACTS, "f_1": {**F1, "note": "Ask in week 2"}}) != h()
    assert h(facts={**FACTS, "f_1": {**F1, "note": "Ask in week 3"}}) != h(facts={**FACTS, "f_1": {**F1, "note": "Ask in week 2"}})
    assert h(facts={**FACTS, "f_2": {**F2, "note": "x"}}) == h()  # an uncited fact


def test_the_open_conflicts_a_cited_fact_is_in_are_part_of_the_hash_whatever_their_order() -> None:
    one, two = {**F1, OPEN_CONFLICTS: ["k_1"]}, {**F1, OPEN_CONFLICTS: ["k_1", "k_2"]}
    assert h(facts={**FACTS, "f_1": one}) != h() and h(facts={**FACTS, "f_1": two}) != h(facts={**FACTS, "f_1": one})
    assert h(facts={**FACTS, "f_1": {**F1, OPEN_CONFLICTS: ["k_2", "k_1"]}}) == h(facts={**FACTS, "f_1": two})
    assert h(facts={**FACTS, "f_2": {**F2, OPEN_CONFLICTS: ["k_1"]}}) == h()  # an uncited fact
    then, now = inputs_for(["f_1"], FACTS, documents=[], prompt="p"), inputs_for(["f_1"], {**FACTS, "f_1": one}, documents=[], prompt="p")
    assert why_stale(then, now) == ["1 cited fact changed: f_1"]
