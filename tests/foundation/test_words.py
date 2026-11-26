"""The plain words of a conflict (domain/words.py)."""

from fact_extractor.domain import words


def test_every_origin_has_a_meaning():
    from fact_extractor.bid.conflicts import ORIGINS

    assert all(words.origin_meaning(o) for o in ORIGINS) and words.origin_meaning("nope") == ""


def test_an_option_says_what_it_changes():
    assert words.option_effect({"question": True, "changes": []}) == words.ASK_EFFECT
    assert words.option_effect({"changes": []}) == words.KEEP_EFFECT
    assert words.option_effect({"changes": [{"op": "set_value", "key": "a.b", "value": "5"}]}) == 'Sets "a.b" to "5".'
    mark = words.option_effect({"changes": [{"op": "edit", "add_flag": "replaced"}]})
    assert mark.startswith("Marks the other fact as replaced.")
    assert words.option_effect({"changes": [{"op": "edit"}, {"op": "delete"}]}) == "Edits the fact. Deletes the fact."
