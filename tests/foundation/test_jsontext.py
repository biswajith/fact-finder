"""The JSON a model's answer holds: from its first `{` to its last `}`, and the words a caller shows when it is not an object."""

from __future__ import annotations

import json

import pytest

from fact_extractor.domain.jsontext import braced_json, json_object


def test_the_object_is_found_inside_a_fence_or_words_around_it():
    assert braced_json('```json\n{"a": 1, "b": {"c": 2}}\n```') == {"a": 1, "b": {"c": 2}}
    assert braced_json('Here it is: {"a": 1} Hope that helps.') == {"a": 1}


def test_no_braces_gives_none_and_a_closing_brace_before_an_opening_one_is_no_span():
    assert braced_json("no object here") is None
    assert braced_json("} then {") is None


def test_a_span_that_is_not_json_raises_the_json_error():
    with pytest.raises(json.JSONDecodeError):
        braced_json('{"a": }')


def test_two_objects_are_one_span_that_is_not_json():
    with pytest.raises(json.JSONDecodeError):
        braced_json('{"a": 1} and {"b": 2}')


def test_json_object_says_the_answer_is_not_json_or_not_an_object_in_the_tables_words():
    assert json_object('x {"a": 1} y') == {"a": 1}
    with pytest.raises(ValueError, match="^the model's answer is not JSON$"):
        json_object('{"a": }')
    with pytest.raises(ValueError, match="^the model's answer is not a JSON object$"):
        json_object("no object here")
