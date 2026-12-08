"""The plan's must-show headline (optional, never invented) and the parts a finding names, as the page and the build events carry them."""

from fact_extractor.outline.building import finding_view, plan_shown
from fact_extractor.outline.planning import check_plan
from fact_extractor.outline.texts import PLAN

NAMES = {"S1": "Technical", "S2": "Pricing"}


def test_a_headline_comes_through_and_a_plan_without_one_shows_none():
    plan = {"what_it_is": "x", "must_show": [{"headline": "Show the staffing plan", "text": "Names and hours", "labels": ["R1"]},
                                             {"text": "Old point", "labels": ["R2"]}]}
    got = plan_shown(plan)
    assert got is not None
    assert [(m["headline"], m["text"]) for m in got["must_show"]] == [("Show the staffing plan", "Names and hours"), ("", "Old point")]


def test_a_headline_is_not_needed_for_a_plan_to_pass_its_checks():
    plan = {"must_show": [{"text": "Old point", "labels": ["R1"]}, {"headline": "Prove the certificate", "text": "x", "labels": ["R2"]}],
            "items": [{"label": "R1", "say": "a", "nothing_to_write": False}, {"label": "R2", "say": "b", "nothing_to_write": False}],
            "split": {"decision": "no split", "reason": "", "at_part_level": [], "subsections": []}}
    assert check_plan(plan, ["R1", "R2"], "section") == []


def test_the_plan_prompt_asks_for_the_headline_beside_text_and_labels():
    assert '{"headline": "...", "text": "...", "labels": ["C2", "R12"]}' in PLAN
    assert "Every \"must_show\" entry also has a \"headline\"" in PLAN


def test_a_finding_carries_the_part_keys_it_names_and_its_words_use_titles():
    f = {"id": "M1-a", "check": "M1", "parts": ["S1", "S2"], "what": "S1 and S2 say the same", "state": "asked"}
    changes = [{"finding": "M1-a", "did": "Merged S2 into S1"}, {"finding": "other", "did": "x"}]
    assert finding_view(f, changes, NAMES) == {"kind": "finding", "id": "M1-a", "text": "Technical and Pricing say the same", "state": "question",
                                              "parts": ["S1", "S2"], "did": ["Merged Pricing into Technical"]}
    assert finding_view({**f, "parts": []}, [], NAMES)["parts"] == []
