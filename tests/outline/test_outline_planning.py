"""Step 5: what the planning step is shown for one part, and every refusal of its plan."""

from __future__ import annotations

from dataclasses import replace

import pytest
from stepkit import small

from fact_extractor.outline.gather import Entry
from fact_extractor.outline.planning import GUIDANCE_HEAD, PLAN_AT_ONCE, PlanView, check_plan, headings_block, plan_input, plan_line
from fact_extractor.outline.shaping import FormRows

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
    v = PlanView(PART, entries=entries("R1", "G1"), criteria=entries("C1"), group={"key": "V1", "title": "Volume 1"}, rules=entries("R2"),
                 returned=[{"name": "Form P", "purpose": "the prices"}, {"name": "Annex", "purpose": ""}])
    assert plan_input(v, g.headings).split("\n") == [
        "THE PART", "S1 | Technical | section", "limit: 10 pages", "RETURNED AS: Form P (for: the prices); Annex",
        "THE BUYER'S WORDS FOR IT: how it works",
        "", "SCORED UNDER (label | text)", "C1 | Technical approach (60 points)",
        "", "ITEMS ANSWERED HERE IN FULL (label | kind | the heading it comes from | text)",
        'R1 | requirement | under "3. Requirements" | The system must report positions every 30 seconds',
        'G1 | gate | under "3. Requirements" | Bidders must hold ISO 27001',
        "", "ALSO MENTIONED HERE (label | kind | the heading it comes from | text | answered in full at)", "(none)",
        "", "THE BUYER'S HEADINGS (ref | document | page | title)", "H1 | d1 | p2 | 3. Requirements", "H2 | d1 | p3 | 4. Evaluation",
        "", "RULES FOR THE WHOLE OF Volume 1 (for context; do not list them as items)",
        "R2 | requirement | heading not known | Data must be kept for 7 years"]


def test_plan_input_shows_what_the_part_is_for_the_rows_of_its_form_the_whole_response_statements_and_the_items_only_mentioned():
    rows = FormRows(("T1",), tuple(f"Line {n} | price" for n in range(1, 43)))
    v = PlanView({**PART, "kind": "form", "purpose": "the prices of every line"}, entries=entries("R2"), also=entries("R1"),
                 main_at={"R1": "S4 Technical response"}, whole=entries("C2"), rows=rows)
    out = plan_input(v, []).split("\n")
    assert out[:7] == ["THE PART", "S1 | Technical | form", "limit: 10 pages", "WHAT IT IS FOR: the prices of every line",
                       "THE BUYER'S WORDS FOR IT: how it works", "ROWS OF ITS FORM (T1, 42 rows):", "  Line 1 | price"]
    assert out[46:] == [
        "  ... and 2 more rows",
        "", "SCORED UNDER (label | text)", "none",
        "", "SCORED ACROSS THE WHOLE RESPONSE (label | text; for context, cite them in must_show only)", "C2 | Price (40 points)",
        "", "ITEMS ANSWERED HERE IN FULL (label | kind | the heading it comes from | text)", "R2 | requirement | heading not known | Data must be kept for 7 years",
        "", "ALSO MENTIONED HERE (label | kind | the heading it comes from | text | answered in full at)",
        'R1 | requirement | under "3. Requirements" | The system must report positions every 30 seconds | S4 Technical response',
        "", "THE BUYER'S HEADINGS (ref | document | page | title)", ""]


def test_a_pass_fail_condition_that_is_also_a_requirement_says_so_and_the_requirement_is_not_shown():
    g1 = replace(small().by_label["G1"], twin="R2")
    out = plan_input(PlanView(PART, entries=[g1]), [])
    assert 'G1 | pass/fail condition, also requirement R2 | under "3. Requirements" | Bidders must hold ISO 27001' in out.split("\n")
    assert not any(line.startswith("R2 |") for line in out.split("\n")) and plan_line(small().by_label["G1"]).startswith("G1 | gate | ")


def test_plan_input_for_a_part_with_nothing_placed_in_it_and_no_limit():
    out = plan_input(PlanView({"key": "S2", "title": "Price", "kind": "form", "limit": ""}, rules=entries("R2")), [])
    assert out.split("\n") == ["THE PART", "S2 | Price | form", "limit: none", "", "SCORED UNDER (label | text)", "none", "",
                               "ITEMS ANSWERED HERE IN FULL (label | kind | the heading it comes from | text)", "(none)", "",
                               "ALSO MENTIONED HERE (label | kind | the heading it comes from | text | answered in full at)", "(none)",
                               "", "THE BUYER'S HEADINGS (ref | document | page | title)", ""]


def test_plan_input_leaves_out_the_rules_when_the_group_has_none():
    assert "RULES FOR" not in plan_input(PlanView(PART, entries=entries("R1"), group={"key": "V1", "title": "V"}), [])
    assert isinstance(entries("R1")[0], Entry)


def test_a_clean_plan_has_no_faults():
    assert check_plan(plan(), LABELS, "section") == []
    assert check_plan(split([["R1", "R2"], ["G1"]], ["C1"]), LABELS, "section") == []


def test_an_item_only_mentioned_here_must_be_listed_like_one_answered_here_in_full():
    assert check_plan(plan(), [*LABELS, "R7"], "section") == ["items omitted from 'items': R7"]
    assert check_plan(plan(items=[*plan()["items"], {"label": "R7", "say": "mention it, answered in S4"}]), [*LABELS, "R7"], "section") == []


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


def test_the_customers_instructions_for_a_part_follow_the_buyers_words_and_a_part_with_none_reads_as_before():
    g = small()
    v = PlanView(PART, entries=entries("R1"), returned=[{"name": "Form P", "purpose": ""}])
    plain = plan_input(v, g.headings)
    guided = plan_input(replace(v, guidance=[("I2", "lead with the\n go-live date"), ("I5", "keep it short")]), g.headings)
    assert GUIDANCE_HEAD not in plain and plain == plan_input(PlanView(PART, entries=entries("R1"), returned=[{"name": "Form P", "purpose": ""}]),
                                                              g.headings)
    assert guided == plain.replace("THE BUYER'S WORDS FOR IT: how it works\n",
                                   "THE BUYER'S WORDS FOR IT: how it works\nTHE CUSTOMER'S INSTRUCTIONS FOR THIS PART (id | their words)\n"
                                   "I2 | lead with the go-live date\nI5 | keep it short\n")
