"""Step 5: what the planning step is shown for one part, and every refusal of its plan."""

from __future__ import annotations

import pytest
from stepkit import small

from fact_extractor.outline.gather import Entry
from fact_extractor.outline.planning import PLAN_AT_ONCE, check_plan, headings_block, plan_input

PART = {"key": "S1", "title": "Technical", "kind": "section", "limit": "10 pages", "buyer_words": "how it works"}
LABELS = ["R1", "R2", "C1", "G1"]


def plan(**changes):
    """A plan with nothing wrong in it for the part holding R1, R2, C1 and G1."""
    p = {"what_it_is": "w", "must_show": [{"text": "t", "labels": ["C1", "R1"]}],
         "items": [{"label": "R1", "say": "x"}, {"label": "R2", "say": "y"}, {"label": "G1", "say": "z"}], "risks": [],
         "split": {"decision": "no split", "reason": "short", "at_part_level": [], "subsections": []}}
    return {**p, **changes}


def split(sections, level, decision="split"):
    return plan(split={"decision": decision, "reason": "r", "at_part_level": level, "subsections": [{"title": "A", "labels": s} for s in sections]})


def entries(*labels):
    return [e for e in small().items if e.label in labels]


def test_plan_at_once_is_six():
    assert PLAN_AT_ONCE == 6


def test_the_headings_block_has_a_line_for_each_heading():
    assert headings_block(small().headings) == "H1 | d1 | p2 | 3. Requirements\nH2 | d1 | p3 | 4. Evaluation"
    assert headings_block([]) == ""


def test_plan_input_gives_the_part_what_scores_it_the_items_the_headings_and_the_rules_of_its_group():
    g = small()
    out = plan_input(PART, [*entries("R1", "G1"), g.by_label["C1"]], g.headings, group={"key": "V1", "title": "Volume 1"},
                     rules=entries("R2"), returned=["Form P", "Annex"])
    assert out.split("\n") == [
        "THE PART", "S1 | Technical | section", "limit: 10 pages", "RETURNED AS: Form P; Annex", "THE BUYER'S WORDS FOR IT: how it works",
        "", "SCORED UNDER (label | text)", "C1 | Technical approach (60 points)", "",
        "ITEMS PLACED IN IT (label | kind | the heading it comes from | text)",
        'R1 | requirement | under "3. Requirements" | The system must report positions every 30 seconds',
        'G1 | gate | under "3. Requirements" | Bidders must hold ISO 27001',
        'C1 | criterion | under "4. Evaluation" | Technical approach (60 points)',
        "", "THE BUYER'S HEADINGS (ref | document | page | title)", "H1 | d1 | p2 | 3. Requirements", "H2 | d1 | p3 | 4. Evaluation",
        "", "RULES FOR THE WHOLE OF Volume 1 (for context; do not list them as items)",
        "R2 | requirement | heading not known | Data must be kept for 7 years"]


def test_plan_input_for_a_part_with_nothing_placed_in_it_and_no_limit():
    out = plan_input({"key": "S2", "title": "Price", "kind": "form", "limit": ""}, [], [], group=None, rules=entries("R2"))
    assert out.split("\n") == ["THE PART", "S2 | Price | form", "limit: none", "", "SCORED UNDER (label | text)", "none", "",
                               "ITEMS PLACED IN IT (label | kind | the heading it comes from | text)", "(none)",
                               "", "THE BUYER'S HEADINGS (ref | document | page | title)", ""]


def test_plan_input_leaves_out_the_rules_when_the_group_has_none():
    assert "RULES FOR" not in plan_input(PART, entries("R1"), [], group={"key": "V1", "title": "V"}, rules=[])
    assert isinstance(entries("R1")[0], Entry)


def test_a_clean_plan_has_no_faults():
    assert check_plan(plan(), LABELS, "section") == []
    assert check_plan(split([["R1", "R2"], ["G1"]], ["C1"]), LABELS, "section") == []


def test_a_rule_label_may_be_cited_in_must_show_only():
    p = plan(must_show=[{"text": "t", "labels": ["C1", "R1", "R50"]}])
    assert check_plan(p, LABELS, "section", rule_labels=["R50"]) == []
    assert check_plan(p, LABELS, "section") == ["cites labels that are not this part's: R50"]
    p["items"].append({"label": "R50"})
    assert check_plan(p, LABELS, "section", rule_labels=["R50"]) == ["cites labels that are not this part's: R50"]


@pytest.mark.parametrize("p, faults", [
    (plan(must_show=[{"labels": ["R9", "R3"]}, "x", {"labels": "R1"}]), ["cites labels that are not this part's: R3, R9"]),
    (plan(items=[*plan()["items"], {"label": "R8"}, "x", {"label": 3}]), ["cites labels that are not this part's: R8"]),
    (plan(items=[*plan()["items"], {"label": "C1"}]), ["criterion given an entry in 'items': C1"]),
    (plan(items=[{"label": "R1"}]), ["items omitted from 'items': R2, G1"]),
    (plan(items=[]), ["items omitted from 'items': R1, R2, G1"]),
    (plan(split="x"), ["split decision None is neither split nor no split"]),
    (plan(split={"decision": "maybe"}), ["split decision 'maybe' is neither split nor no split"]),
    (split([["R1"]], ["C1"]), ["lost in split (in no subsection and not at part level): R2, G1"]),
    (split([["R1", "R2", "G1"], ["R1"]], ["C1"]), ["in more than one place of the split: R1"]),
    (split([["R1", "R2", "G1", "C1"]], []), ["criterion in a subsection: C1"]),
    (split([["R1", "R2", "G1", "C1"]], ["C1"]), ["in more than one place of the split: C1", "criterion in a subsection: C1"]),
    (split([["R1", "R2", "R7"], ["G1"]], ["C1"]), ["cites labels that are not this part's: R7"]),
    (split([["R1", "R2", "G1"], 5], ["C1"]), []),
])
def test_every_refusal_of_a_plan(p, faults):
    assert check_plan(p, LABELS, "section") == faults


@pytest.mark.parametrize("kind, faults", [("attachment", ["a attachment was split"]), ("table", ["a table was split"]), ("form", [])])
def test_an_attachment_or_a_table_is_never_split(kind, faults):
    assert check_plan(split([["R1", "R2"], ["G1"]], ["C1"]), LABELS, kind) == faults
    assert check_plan(plan(), LABELS, kind) == []


def test_the_faults_come_in_the_order_the_checks_run():
    p = plan(items=[{"label": "C1"}, {"label": "R9"}], split={"decision": "split", "at_part_level": ["C1"],
                                                               "subsections": [{"labels": ["C1", "R1"]}]})
    assert check_plan(p, LABELS, "table") == [
        "cites labels that are not this part's: R9", "criterion given an entry in 'items': C1", "items omitted from 'items': R1, R2, G1",
        "a table was split", "lost in split (in no subsection and not at part level): R2, G1",
        "in more than one place of the split: C1", "criterion in a subsection: C1"]
