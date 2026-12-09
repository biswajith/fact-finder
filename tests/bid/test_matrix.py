"""The compliance matrix: BLOCKS, CROSSWALK and PLACE parsed and checked, rows made in code, the team's decisions on
top, and the buyer's workbook. A scripted model; nothing calls a real one."""

from __future__ import annotations

import io
import json
import threading
from typing import get_args

import pytest
from bidkit import fact, new_bid, put, read
from conftest import ScriptedClient
from openpyxl import load_workbook

from fact_extractor.api.wire import MatrixDecisionIn
from fact_extractor.domain.ids import prompt_hash
from fact_extractor.domain.units import Unit
from fact_extractor.ledger import BadRequest, Ledger
from fact_extractor.llm import Scripted
from fact_extractor.matrix import ANSWERS, MatrixService, NONE, WHOLE, blocks, crosswalk, places
from fact_extractor.matrix.decide import decide
from fact_extractor.matrix.export import workbook
from fact_extractor.matrix.model import Block, Part, Row
from fact_extractor.matrix.rows import build, form_id

RFP = b"""# 1. Introduction

The city seeks a fleet tracking service for its vehicles.

# 2. Proposal Format

Proposals must contain the sections below.

| Section | Title | Page limit |
| --- | --- | --- |
| 1 | Technical Approach | 10 pages |
| 2 | Pricing | 2 pages |

Use 11-point type throughout.

Section 1 must answer every requirement in Section 3.

# 3. Requirements

The system must report each vehicle's position every 30 seconds.

T-1: GPS tracking of every vehicle.

# 4. Requirement Form

| ID | Requirement | Priority |
| --- | --- | --- |
| T-1 | Provide GPS tracking | Mandatory |
| T-2 | Provide driver scoring | Desirable |

# 5. Terms

The contractor shall carry liability insurance of one million dollars.

# 6. Questions

Send questions to the buyer by May 1.
"""


def unit(i: str, text: str, kind: str = "sentence") -> Unit:
    return Unit(i, kind, text, 1, "1", "")  # type: ignore[arg-type]


# --- BLOCKS: the checks ---------------------------------------------------------------------------


def test_a_label_glued_to_its_text_is_still_found_and_a_wrong_one_is_not():
    assert blocks.label_in("SECTION IV", "SECTIONIV TECHNICAL PROPOSAL The proposer shall")
    assert blocks.label_in("4.2 Mandatory Requirements", "4.2 Mandatory Requirements")
    assert blocks.label_in("Attachment A. Requirements", "Attachment A Requirements Matrix")
    assert not blocks.label_in("4.3 Pricing", "5.1 Organization of the proposal")


def test_blocks_must_start_in_order_on_real_units_and_cover_the_document():
    anchors = {u.id: u for u in [unit("p1.1", "Cover page"), unit("p1.2", "1. Scope", "heading"), unit("p1.3", "Do X."),
                                 unit("p1.4", "2. Terms", "heading"), unit("p1.5", "Pay in 30 days.")]}
    raw = "BLOCK | p1.2 | 1. Scope | scope\nBLOCK | p9.9 | 9. Nothing | rules\nBLOCK | p1.2 | 1. Again | scope\n" \
          "BLOCK | p1.4 | 2. Terms | agreement\n"
    got = blocks.parse(raw, anchors, doc_no=2, lineage="rfp")
    assert [(b.label, b.kind, b.units) for b in got.blocks] == [
        ("Front matter", "background", ("p1.1",)), ("1. Scope", "scope", ("p1.2", "p1.3")),
        ("2. Terms", "background", ("p1.4", "p1.5"))]
    assert got.blocks[1].key == "rfp|1. Scope"
    assert "not a kind" in got.blocks[2].problems[0]
    assert any("no unit p9.9" in p for p in got.problems) and any("out of order" in p for p in got.problems)


def test_a_part_keeps_only_a_limit_and_a_criterion_its_unit_says():
    anchors = {u.id: u for u in [
        unit("t1", "Section: 1 | Title: Technical Approach | Page limit: 10 pages", "table_row"),
        unit("t2", "Section: 2 | Title: Pricing | Page limit: 2 pages", "table_row"),
        unit("e1", "Technical Approach is worth 60 points.")]}
    raw = ("PART | Volume 1 | Section 1 | Technical Approach | 10 pages | t1\n"
           "PART | Volume 1 | Section 2 | Pricing | 5 pages | t2\n"
           "SCORED | Section 1 | Technical approach (60 points) | e1\n"
           "SCORED | Section 2 | Price (40 points) | e1\n")
    got = blocks.parse(raw, anchors, doc_no=2, lineage="rfp")
    one, two = got.parts
    assert (one.key, one.limit, one.criteria) == ("Volume 1 / Section 1", "10 pages", ("Technical approach (60 points)",))
    assert two.limit == "" and "dropped" in two.problems[0] and two.criteria == ()
    assert any("criterion dropped" in p for p in got.problems)


# --- CROSSWALK --------------------------------------------------------------------------------------


def test_a_place_is_cited_when_it_points_to_a_unit_the_model_was_shown():
    parts = [Part("Volume 1 / Section 1", "Volume 1", "Section 1", "Technical Approach", "", 2, "t1"),
             Part("Volume 2 / Form B", "Volume 2", "Form B", "Price form", "", 2, "t2")]
    bl = [Block("rfp|3. Requirements", 2, "3. Requirements", "scope", "h3", ("h3",)),
          Block("rfp|Attachment B", 2, "Attachment B", "return form", "h9", ("h9",)),
          Block("rfp|6. Delivery", 2, "6. Delivery", "instructions", "h6", ("h6",))]
    ch = crosswalk.choices(parts, bl)
    assert ch.codes == {"P1": "Volume 1 / Section 1", "P2": "Volume 2 / Form B", "W1": "volume:Volume 1",
                        "W2": "volume:Volume 2", "ALL": WHOLE, "NONE": NONE}
    assert ch.words["W1"] == "All of Volume 1" and ch.words["NONE"] == "Not in the proposal"
    raw = "B1 | P1 | d2:p4.1\nB2 | P2 | d2:p9.9\nB3 | NONE; P1 | -\nB4 | P1 | -\nB1 | P9 | -\n"
    got, problems = crosswalk.parse(raw, ch, evidence={"d2:p4.1", "d2:p4.2"})
    assert (got["rfp|3. Requirements"].status, got["rfp|3. Requirements"].cite) == ("cited", "d2:p4.1")
    assert got["rfp|Attachment B"].status == "suggested"  # a unit it was not shown
    assert got["rfp|6. Delivery"].targets == (NONE,)
    assert len(problems) == 2  # B4 is no block, P9 no place; the line with no known place changes nothing


# --- rows ---------------------------------------------------------------------------------------------


def test_a_form_id_is_the_first_cell_of_a_table_row():
    assert form_id(unit("t", "ID: M-1 | Requirement: Host in the US", "table_row")) == "M-1"
    assert form_id(unit("t", "Req ID: R-07 | Requirement: x", "table_row")) == "R-07"
    assert form_id(unit("t", "Section: Technical | Pages: 4", "table_row")) == ""
    assert form_id(unit("t", "M-1 Hosting", "sentence")) == ""


def test_rows_follow_the_kind_of_their_block_and_a_repeat_is_one_row():
    units = {2: {u.id: u for u in [
        unit("h1", "3. Requirements", "heading"), unit("s1", "The system must report positions every 30 seconds."),
        unit("s2", "T-1: GPS tracking of every vehicle."), unit("h2", "4. Requirement Form", "heading"),
        unit("r1", "ID: T-1 | Requirement: Provide GPS tracking | Priority: Mandatory", "table_row"),
        unit("r2", "ID: T-2 | Requirement: Provide driver scoring | Priority: Desirable", "table_row"),
        unit("h3", "5. Terms", "heading"), unit("s3", "The contractor shall carry insurance."),
        unit("h4", "6. Questions", "heading"), unit("s4", "Send questions by May 1."),
        unit("h5", "7. Background", "heading"), unit("s5", "Go-live must be July 1.")]}}
    bl = [Block("rfp|3", 2, "3. Requirements", "scope", "h1", ("h1", "s1", "s2")),
          Block("rfp|4", 2, "4. Requirement Form", "buyer form", "h2", ("h2", "r1", "r2")),
          Block("rfp|5", 2, "5. Terms", "contract", "h3", ("h3", "s3")),
          Block("rfp|6", 2, "6. Questions", "rules", "h4", ("h4", "s4")),
          Block("rfp|7", 2, "7. Background", "background", "h5", ("h5", "s5"))]
    facts = [fact(2, "rfp", "s1", "Positions every 30 seconds.", "R", flags=["mandatory"]),
             fact(2, "rfp", "s2", "GPS tracking of every vehicle.", "R"),
             fact(2, "rfp", "r1", "GPS tracking is mandatory.", "R"),
             fact(2, "rfp", "s3", "Insurance is required.", "C"),
             fact(2, "rfp", "s4", "Questions are due May 1.", "S"),
             fact(2, "rfp", "s5", "Go-live is July 1.", "R"),
             fact(2, "rfp", "h5", "The buyer runs 400 vehicles.", "B")]
    got = {r.ref + ":" + r.origin: r for r in build(bl, facts, units)}
    assert set(got) == {"T-1:form row", "T-2:form row", "5. Terms:contract", "3. Requirements:fact", "7. Background:fact"}
    t1 = got["T-1:form row"]
    assert t1.key == "rfp|T-1" and t1.text == "Provide GPS tracking" and t1.priority == "mandatory"
    assert t1.units == ("d2:r1", "d2:s2") and len(t1.fact_ids) == 2  # the repeat in 3. is folded in
    assert got["T-2:form row"].priority == "desirable"
    assert got["5. Terms:contract"].terms == ("Insurance is required.",)
    assert got["3. Requirements:fact"].priority == "mandatory"


# --- the service, end to end ----------------------------------------------------------------------------


def _answers(anchors: dict[str, Unit]):
    """A scripted model for the three steps, from the units of the read RFP."""
    by_text = {u.text: i for i, u in anchors.items()}

    def at(start: str) -> str:
        return next(i for t, i in by_text.items() if t.startswith(start))

    def answer(system: str, user: str) -> str:
        if system == blocks.SYSTEM:
            heads = ["1. Introduction|background", "2. Proposal Format|instructions", "3. Requirements|scope",
                     "4. Requirement Form|buyer form", "5. Terms|contract", "6. Questions|rules"]
            lines = [f"BLOCK | d1:{at(h.split('|')[0])} | {h.split('|')[0]} | {h.split('|')[1]}" for h in heads]
            lines += [f"PART | - | Section 1 | Technical Approach | 10 pages | {at('Section: 1')}",
                      f"PART | - | Section 2 | Pricing | 2 pages | {at('Section: 2')}"]
            return "\n".join(lines)
        if system == crosswalk.SYSTEM:
            codes = {ln.split(": ", 1)[1].split(" | ")[1].split(" (")[0]: ln.split(":")[0]
                     for ln in user.splitlines() if ln[:1] == "B" and ln[1:2].isdigit()}
            fmt = codes["2. Proposal Format"]
            return (f"{codes['3. Requirements']} | P1 | d1:{at('Section 1 must')}\n{codes['4. Requirement Form']} | P1 | -\n"
                    f"{codes['5. Terms']} | P1 | -\n{fmt} | ALL | d1:{at('Use 11-point')}\n")
        if system == places.SYSTEM:
            rows = [ln.split(":")[0] for ln in user.splitlines() if ln.startswith("R") and ":" in ln]
            return "\n".join(f"{r} | P2" for r in rows if r[1:].isdigit())
        raise AssertionError(system[:40])
    return answer


async def read_bid(tmp_path):
    """The test RFP read offline, with four buyer facts, and a scripted model for the matrix's three steps."""
    bid = new_bid(tmp_path)
    d = put(bid, RFP, "RFP.md", playbook="rfp", issue_date="2026-07-01")
    stored = await read(bid, d.no, ScriptedClient(lambda req: "END|0\n"))
    anchors = {str(k): u for k, u in stored.tagged().anchors.items()}
    facts = [fact(d.no, d.doc_id, next(i for i, u in anchors.items() if u.text.startswith(t)), t, c)
             for t, c in [("The system must report", "R"), ("Use 11-point", "S"), ("Send questions", "S"),
                          ("The contractor shall", "C")]]
    bid.paths.facts.parent.mkdir(parents=True, exist_ok=True)
    bid.paths.facts.write_text(json.dumps(facts))
    return bid, Scripted(completions=_answers(anchors))


@pytest.fixture
async def drafted(tmp_path):
    bid, model = await read_bid(tmp_path)
    svc = MatrixService(model)
    ledger = Ledger(bid)
    assert svc.view(ledger).calls == 3  # blocks, crosswalk, one batch of rows (an estimate before the blocks)
    await svc.draft(ledger)
    assert len(model.asked) == 3
    return svc, ledger, model


async def test_draft_asks_each_step_once_and_the_view_is_built_in_code(drafted):
    svc, ledger, model = drafted
    v = svc.view(ledger)
    assert [d.status for d in v.docs] == ["read"] and v.calls == 0 and v.redo_calls == 3
    assert [p.key for p in v.parts] == ["Section 1", "Section 2"] and v.parts[0].limit == "10 pages"
    places_of = {r.ref: (r.place.targets, r.place.status) for r in v.rows}
    assert places_of["T-1"] == (("Section 1", "Section 2"), "suggested")  # the form's block, then the row's suggestion
    assert places_of["2. Proposal Format"] == ((WHOLE,), "cited")  # a row follows its block
    assert places_of["3. Requirements"] == (("Section 1",), "cited")
    assert [r.ref for r in v.outside] == [] and "6. Questions" not in places_of  # rules make no rows
    await svc.draft(ledger)
    assert len(model.asked) == 3  # nothing is asked twice
    saved = svc.stored(ledger.bid)
    assert saved["docs"]["1"]["prompt"] == prompt_hash(blocks.SYSTEM) and saved["crosswalk"]["prompt"] == prompt_hash(crosswalk.SYSTEM)
    assert {r["prompt"] for r in saved["places"]["rows"].values()} == {prompt_hash(places.SYSTEM)}


async def test_team_decisions_win_and_one_whose_row_is_gone_is_listed(drafted):
    svc, ledger, _ = drafted
    v = svc.view(ledger)
    terms = next(b for b in v.blocks if b.block.label == "5. Terms")
    t2 = next(r for r in v.rows if r.ref == "T-2")
    ledger.decide_matrix({"what": "block", "key": terms.block.key, "targets": [NONE]})
    ledger.decide_matrix({"what": "row", "key": t2.key, "targets": ["Section 2"]})
    ledger.decide_matrix({"what": "answer", "key": t2.key, "answer": "partial", "comment": "In phase 2"})
    ledger.decide_matrix({"what": "exclude", "key": "rfp|gone"})
    reqs = next(b for b in v.blocks if b.block.label == "3. Requirements")
    form = next(b for b in v.blocks if b.block.label == "4. Requirement Form")
    ledger.decide_matrix({"what": "block", "key": reqs.block.key, "targets": ["Section 2"]})
    ledger.decide_matrix({"what": "block", "key": form.block.key, "targets": ["Section 1"]})
    v = svc.view(ledger)
    assert [r.ref for r in v.outside] == ["5. Terms"]
    got = {r.ref: (r.place.targets, r.place.status) for r in v.rows}
    assert got["3. Requirements"] == (("Section 2",), "confirmed")  # a row follows the block a person placed
    assert got["T-1"] == (("Section 1", "Section 2"), "suggested")  # a form row: the form's place and its own
    t2 = next(r for r in v.rows if r.ref == "T-2")
    assert (t2.place.targets, t2.place.status, t2.answer, t2.comment) == (("Section 2",), "confirmed", "partial", "In phase 2")
    assert [lost["key"] for lost in v.lost] == ["rfp|gone"]
    with pytest.raises(BadRequest):
        ledger.decide_matrix({"what": "promote", "key": "x"})


async def test_the_workbook_is_for_the_buyer(drafted):
    svc, ledger, _ = drafted
    v = svc.view(ledger)
    raw = workbook(v, {1: "RFP"}, "Fleet tracking: compliance matrix")
    ws = load_workbook(io.BytesIO(raw)).active
    header = [c.value for c in ws[3]]
    assert header == ["Ref", "RFP reference", "Requirement", "Priority", "Proposal section", "Compliance", "Comment"]
    refs = [ws.cell(row=i, column=1).value for i in range(4, ws.max_row + 1)]
    assert "T-1" in refs and len(refs) == len(v.rows)


def test_a_part_the_buyer_gives_no_label_is_named_by_its_title():
    anchors = {u.id: u for u in [unit("a", "Volume 3 also holds a certificate of insurance."),
                                 unit("b", "Volume 3 also holds a redline of the agreement.")]}
    raw = ("PART | Volume 3 | - | Certificate of insurance | - | a\n"
           "PART | Volume 3 | - | Agreement redline | - | b\n")
    got = blocks.parse(raw, anchors, doc_no=2, lineage="rfp")
    assert [p.key for p in got.parts] == ["Volume 3 / Certificate of insurance", "Volume 3 / Agreement redline"]


# --- the to-do after the first model run -------------------------------------------------------------------------


def test_a_lead_in_or_a_field_label_is_not_a_row():
    units = {2: {u.id: u for u in [unit("h", "3. Format", "heading"), unit("a", "Volume 1 must:"),
                                   unit("b", "use 11-point type;", "list_item"), unit("c", "Proposer name:")]}}
    bl = [Block("rfp|3", 2, "3. Format", "instructions", "h", ("h", "a", "b", "c"))]
    facts = [fact(2, "rfp", "a", "Volume 1 must meet rules.", "S"), fact(2, "rfp", "b", "Use 11-point type.", "S"),
             fact(2, "rfp", "c", "Give the proposer name.", "S")]
    assert [r.text for r in build(bl, facts, units)] == ["Use 11-point type."]


def test_an_example_is_never_a_row():
    units = {2: {u.id: u for u in [unit("h", "3. Pricing", "heading"), unit("a", "Quote every price in euros."),
                                   unit("b", "For instance, write 1,250.00 EUR for one licence.")]}}
    bl = [Block("rfp|3", 2, "3. Pricing", "instructions", "h", ("h", "a", "b"))]
    facts = [fact(2, "rfp", "a", "Quote prices in euros.", "S"),
             fact(2, "rfp", "b", "A licence is written as 1,250.00 EUR.", "S", flags=["example"])]
    rows = build(bl, facts, units)
    assert [r.text for r in rows] == ["Quote prices in euros."]
    assert "f_rfp_b" not in {i for r in rows for i in r.fact_ids}


def test_an_agreement_the_contract_names_that_the_bid_lacks_is_a_row_of_its_own():
    units = {2: {u.id: u for u in [unit("h", "9. Terms", "heading"), unit("a", "The winner signs the agreement in Exhibit 4."),
                                   unit("b", "Insurance is set out in Attachment B."), unit("x", "Attachment B. Insurance", "heading")]}}
    bl = [Block("rfp|9", 2, "9. Terms", "contract", "h", ("h", "a", "b")),
          Block("rfp|B", 2, "Attachment B. Insurance", "return form", "x", ("x",))]
    got = [(r.text, r.units) for r in build(bl, [], units) if r.origin == "contract"]
    assert got == [("Accept 9. Terms, or list exceptions", ("d2:h", "d2:a", "d2:b")),
                   ("Contract on Exhibit 4, or redline it (Exhibit 4 is not in the bid)", ("d2:a",))]


def test_place_is_told_what_the_buyer_puts_out_of_scope():
    assert places.out_of_scope(["The work excludes e-signature.", "Host in the US.", "Sourcing is out of scope."]) == [
        "The work excludes e-signature.", "Sourcing is out of scope."]
    ch = crosswalk.choices([Part("Section 7", "", "Section 7", "Exceptions", "", 2, "t")], [])
    msg = places.user_message(ch, [], excluded=["Sourcing is out of scope."])
    assert "OUT OF SCOPE\n- Sourcing is out of scope." in msg and "exceptions" in places.SYSTEM


# --- the second review ---------------------------------------------------------------------------------------


async def test_a_form_block_placed_nowhere_takes_its_rows_out_and_a_lost_place_is_listed(drafted):
    svc, ledger, _ = drafted
    v = svc.view(ledger)
    form = next(b for b in v.blocks if b.block.label == "4. Requirement Form")
    reqs = next(b for b in v.blocks if b.block.label == "3. Requirements")
    ledger.decide_matrix({"what": "block", "key": form.block.key, "targets": [NONE]})
    ledger.decide_matrix({"what": "block", "key": reqs.block.key, "targets": ["Section 9"]})  # a part that is not there
    v = svc.view(ledger)
    assert {r.ref for r in v.outside} >= {"T-1", "T-2"}
    assert [r.ref for r in v.unplaced] == ["3. Requirements"]  # its only place is gone
    assert [x["targets"] for x in v.lost] == [["Section 9"]]


async def test_drafting_again_with_a_failing_model_keeps_the_draft(drafted):
    svc, ledger, _ = drafted
    before = svc.view(ledger)

    class Failing:
        async def ask(self, system, user, purpose=""):
            raise RuntimeError("down")

    await MatrixService(Failing()).draft(ledger, fresh=True)
    after = svc.view(ledger)
    assert [b.block.key for b in after.blocks] == [b.block.key for b in before.blocks]
    assert len(after.rows) == len(before.rows) and any("down" in d.error for d in after.docs)


def test_a_form_row_keeps_the_place_of_the_block_that_restates_it():
    from fact_extractor.matrix import Place
    from fact_extractor.matrix.service import _Placing, _Team, place_of

    row = Row("rfp|M-1", "rfp|form", 2, "M-1", "Host in the US", ("d2:r1", "d2:s1"), origin="form row")
    ctx = _Placing({}, {"rfp|form": Place(("Form A",), "cited", "d2:x"), "rfp|4.2": Place(("Tab 1",), "cited", "d2:y")},
                   {"rfp|M-1": {"targets": ["Section 4"]}}, _Team(), {}, {"d2:r1": "rfp|form", "d2:s1": "rfp|4.2"},
                   {t: t for t in ("Form A", "Tab 1", "Section 4", NONE)}, {})
    assert place_of(row, ctx) == Place(("Form A", "Tab 1", "Section 4"), "suggested", "d2:x")


def test_a_background_row_the_model_places_nowhere_is_outside():
    from fact_extractor.matrix import Place
    from fact_extractor.matrix.service import _Placing, _Team, place_of

    row = Row("rfp|bg|x", "rfp|bg", 2, "1. About", "Go live by May", ("d2:s1",))
    bg = Block("rfp|bg", 2, "1. About", "background", "s1", ("s1",))
    ctx = _Placing({"rfp|bg": bg}, {}, {"rfp|bg|x": {"targets": [NONE]}}, _Team(), {}, {}, {NONE: NONE}, {})
    assert place_of(row, ctx) == Place((NONE,), "suggested")


def test_rows_with_the_same_words_get_their_own_keys_and_ids_are_read_whole():
    units = {2: {u.id: u for u in [unit("h", "3. Scope", "heading"), unit("a", "Provide training."),
                                   unit("b", "Provide training."), unit("c", "R-1.2: Report weekly."),
                                   unit("f", "4. Form", "heading"),
                                   unit("r", "ID: R-1 | Requirement: Report", "table_row")]}}
    bl = [Block("rfp|3", 2, "3. Scope", "scope", "h", ("h", "a", "b", "c")), Block("rfp|4", 2, "4. Form", "buyer form", "f", ("f", "r"))]
    facts = [fact(2, "rfp", u, f"Fact {u}.", "R") for u in ("a", "b", "c")]
    got = build(bl, facts, units)
    keys = [r.key for r in got]
    assert len(keys) == len(set(keys)) == 4  # R-1, two trainings, R-1.2 a row of its own (not merged into R-1)
    assert next(r for r in got if r.ref == "R-1").units == ("d2:r",)


def test_an_attachment_counts_as_held_only_by_its_own_name():
    units = {2: {u.id: u for u in [unit("h", "9. Terms", "heading"), unit("a", "Sign Attachment 1."),
                                   unit("x", "Attachment 10. Prices", "heading")]}}
    bl = [Block("rfp|9", 2, "9. Terms", "contract", "h", ("h", "a")), Block("rfp|10", 2, "Attachment 10. Prices", "return form", "x", ("x",))]
    assert [r.text for r in build(bl, [], units) if "Contract on" in r.text] == [
        "Contract on Attachment 1, or redline it (Attachment 1 is not in the bid)"]


def test_the_same_part_named_by_two_documents_is_one_part():
    assert blocks.part_identity("Volume 3", "Attachment A, Requirements Compliance Matrix") == \
        blocks.part_identity("Volume 3", "Attachment A")
    assert blocks.part_identity("Volume 3", "Attachment A") != blocks.part_identity("Volume 2", "Attachment A")
    assert blocks.part_identity("Volume 2", "Pricing assumptions") != blocks.part_identity("Volume 2", "Price form")


def test_every_part_of_a_volume_is_the_volume_and_every_volume_the_whole():
    from fact_extractor.matrix import Place
    from fact_extractor.matrix.service import _Placing, _Team

    places = ["V1 / A", "V1 / B", "V2 / C", "volume:V1", "volume:V2", WHOLE, NONE]
    ctx = _Placing({}, {}, {}, _Team(), {}, {}, {t: t for t in places},
                   {"volume:V1": frozenset({"V1 / A", "V1 / B"}), "volume:V2": frozenset({"V2 / C"})})
    assert ctx.tidy(Place(("V1 / A", "V1 / B"), "cited")).targets == ("volume:V1",)
    assert ctx.tidy(Place(("V1 / A", "V1 / B", "V2 / C"), "cited")).targets == (WHOLE,)
    assert ctx.tidy(Place(("V1 / A", "gone"), "cited")).targets == ("V1 / A",)


async def test_a_chat_decision_with_an_answer_outside_the_four_is_refused_and_writes_nothing(drafted):
    svc, ledger, _ = drafted
    key = svc.view(ledger).rows[0].key
    before = len(ledger.log())
    with pytest.raises(BadRequest, match="answer must be one of"):
        decide(svc, ledger, [{"what": "answer", "key": key, "answer": "yes"}], source="chat")
    assert len(ledger.log()) == before


def test_the_page_and_the_chat_accept_the_same_answers():
    ann = MatrixDecisionIn.model_fields["answer"].annotation
    literal = next(a for a in get_args(ann) if a is not type(None))
    assert get_args(literal) == (*ANSWERS, "")


# --- the reading step asks again when its lines are bad ---------------------------------------------------


async def _blocks_asked(tmp_path, bad_first: bool, second_worse: bool = False):
    """Draft with a BLOCKS answer whose first PART line has 7 fields (`|` in the title); what the second answer is
    depends on the case. Returns the model, the stored document answer."""
    bid, model = await read_bid(tmp_path)
    good = model.completions
    calls: list[str] = []

    def answer(system: str, user: str) -> str:
        ok = good(system, user)
        if system != blocks.SYSTEM:
            return ok
        calls.append(user)
        if not bad_first:
            return ok
        broken = ok.replace("Technical Approach", "Technical | Approach")
        if len(calls) == 1:
            return broken
        return broken.replace("Pricing", "Pri | cing") if second_worse else ok

    model.completions = answer
    ledger = Ledger(bid)
    await MatrixService(model).draft(ledger)
    return calls, MatrixService.stored(bid)["docs"]["1"]


async def test_a_bad_first_answer_is_asked_again_and_the_better_one_kept(tmp_path):
    calls, got = await _blocks_asked(tmp_path, bad_first=True)
    assert len(calls) == 2
    assert "Technical | Approach" in calls[1] and "could not be used" in calls[1] and calls[1].startswith(calls[0])
    assert got["problems"] == [] and [p["title"] for p in got["parts"]] == ["Technical Approach", "Pricing"]


async def test_a_worse_second_answer_is_dropped(tmp_path):
    calls, got = await _blocks_asked(tmp_path, bad_first=True, second_worse=True)
    assert len(calls) == 2
    assert len(got["problems"]) == 1 and "Technical | Approach" in got["raw"] and "Pri | cing" not in got["raw"]


async def test_a_clean_first_answer_is_not_asked_again(tmp_path):
    calls, got = await _blocks_asked(tmp_path, bad_first=False)
    assert len(calls) == 1 and got["problems"] == []


async def test_two_writers_of_the_matrix_file_keep_both_changes(tmp_path):
    bid, model = await read_bid(tmp_path)
    svc = MatrixService(model)
    inside, go = threading.Event(), threading.Event()

    def slow(st):
        st["a"] = 1
        inside.set()
        go.wait(2)

    a = threading.Thread(target=svc._save, args=(bid, slow))
    b = threading.Thread(target=svc._save, args=(bid, lambda st: st.__setitem__("b", 1)))
    a.start()
    assert inside.wait(2)
    b.start()
    b.join(timeout=0.3)
    go.set()
    a.join()
    b.join()
    assert {"a", "b"} <= set(MatrixService.stored(bid))
