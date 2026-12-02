"""The compliance matrix: BLOCKS, CROSSWALK and PLACE parsed and checked, rows made in code, the team's decisions on
top, and the buyer's workbook. A scripted model; nothing calls a real one."""

from __future__ import annotations

import io
import json

import pytest
from bidkit import fact, new_bid, put, read
from conftest import ScriptedClient
from openpyxl import load_workbook

from fact_extractor.domain.units import Unit
from fact_extractor.ledger import BadRequest, Ledger
from fact_extractor.llm import Scripted
from fact_extractor.matrix import MatrixService, NONE, WHOLE, blocks, crosswalk, places
from fact_extractor.matrix.export import workbook
from fact_extractor.matrix.model import Block, Part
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


def test_a_place_is_cited_only_when_its_unit_names_the_block_or_the_part():
    parts = [Part("Volume 1 / Section 1", "Volume 1", "Section 1", "Technical Approach", "", 2, "t1"),
             Part("Volume 2 / Form B", "Volume 2", "Form B", "Price form", "", 2, "t2")]
    bl = [Block("rfp|3. Requirements", 2, "3. Requirements", "scope", "h3", ("h3",)),
          Block("rfp|Attachment B", 2, "Attachment B", "return form", "h9", ("h9",)),
          Block("rfp|6. Delivery", 2, "6. Delivery", "instructions", "h6", ("h6",))]
    ch = crosswalk.choices(parts, bl)
    assert ch.codes == {"P1": "Volume 1 / Section 1", "P2": "Volume 2 / Form B", "W1": "volume:Volume 1",
                        "W2": "volume:Volume 2", "ALL": WHOLE, "NONE": NONE}
    evidence = {"d2:p4.1": unit("p4.1", "Section 1 must address every requirement in Section 3."),
                "d2:p4.2": unit("p4.2", "Proposals are due by noon.")}
    raw = "B1 | P1 | d2:p4.1\nB2 | P2 | d2:p4.2\nB3 | NONE; P1 | -\nB4 | P1 | -\nB1 | P9 | -\n"
    got, problems = crosswalk.parse(raw, ch, parts=parts, evidence=evidence)
    assert got["rfp|3. Requirements"].status == "cited"  # a line with no known place changes nothing
    assert got["rfp|Attachment B"].status == "suggested" and "does not say so" in got["rfp|Attachment B"].why
    assert got["rfp|6. Delivery"].targets == (NONE,)
    assert any("unknown code" in p for p in problems)


def test_a_unit_names_a_block_by_its_reference_not_by_a_bare_number():
    assert blocks.names_block("3. Requirements", "Section 1 must address every requirement in Section 3.")
    assert not blocks.names_block("3. Requirements", "Allow 3 weeks for review.")
    assert blocks.names_block("4.2 Mandatory Requirements", "Confirm each item in 4.2 in your cover letter.")
    assert not blocks.names_block("4.2 Mandatory Requirements", "See 4.21 and 14.2.")
    assert blocks.names_block("Attachment A. Matrix", "Attachment A goes in Volume 3.")
    assert blocks.names_block("C-4 Security", "Meet the controls of C-4.")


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
    assert svc.view(ledger).plan.calls == 3  # blocks, crosswalk, one batch of rows (an estimate before the blocks)
    await svc.draft(ledger)
    assert len(model.asked) == 3
    return svc, ledger, model


async def test_draft_asks_each_step_once_and_the_view_is_built_in_code(drafted):
    svc, ledger, model = drafted
    v = svc.view(ledger)
    assert [d.status for d in v.docs] == ["read"] and v.plan.calls == 0
    assert [p.key for p in v.parts] == ["Section 1", "Section 2"] and v.parts[0].limit == "10 pages"
    places_of = {r.ref: (r.place.targets, r.place.status) for r in v.rows}
    assert places_of["T-1"] == (("Section 1", "Section 2"), "suggested")  # the form's block, then the row's suggestion
    # its block is placed on the whole proposal, so each of its rows is asked where it goes
    assert places_of["2. Proposal Format"] == (("Section 2",), "suggested")
    fmt = next(b for b in v.blocks if b.block.label == "2. Proposal Format")
    assert fmt.place.targets == (WHOLE,) and fmt.place.status == "suggested"  # its unit does not name a place
    assert places_of["3. Requirements"] == (("Section 1",), "cited")
    assert [r.ref for r in v.outside] == [] and "6. Questions" not in places_of  # rules make no rows
    await svc.draft(ledger)
    assert len(model.asked) == 3  # nothing is asked twice


async def test_team_decisions_win_and_one_whose_row_is_gone_is_listed(drafted):
    svc, ledger, _ = drafted
    v = svc.view(ledger)
    terms = next(b for b in v.blocks if b.block.label == "5. Terms")
    t2 = next(r for r in v.rows if r.ref == "T-2")
    ledger.decide_matrix({"what": "block", "key": terms.block.key, "targets": [NONE]})
    ledger.decide_matrix({"what": "row", "key": t2.key, "targets": ["Section 2"]})
    ledger.decide_matrix({"what": "answer", "key": t2.key, "answer": "partial", "comment": "In phase 2"})
    ledger.decide_matrix({"what": "exclude", "key": "rfp|gone"})
    v = svc.view(ledger)
    assert [r.ref for r in v.outside] == ["5. Terms"]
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


def test_an_agreement_the_contract_names_that_the_bid_lacks_is_a_row_of_its_own():
    units = {2: {u.id: u for u in [unit("h", "9. Terms", "heading"), unit("a", "The winner signs the agreement in Exhibit 4."),
                                   unit("b", "Insurance is set out in Attachment B."), unit("x", "Attachment B. Insurance", "heading")]}}
    bl = [Block("rfp|9", 2, "9. Terms", "contract", "h", ("h", "a", "b")),
          Block("rfp|B", 2, "Attachment B. Insurance", "return form", "x", ("x",))]
    got = [(r.text, r.units) for r in build(bl, [], units) if r.origin == "contract"]
    assert got == [("Accept 9. Terms, or list exceptions", ("d2:h", "d2:a", "d2:b")),
                   ("Contract on Exhibit 4, or redline it (Exhibit 4 is not in the bid)", ("d2:a",))]


def test_a_row_that_names_form_rows_adds_its_place_to_them():
    from fact_extractor.matrix import Place, Row
    from fact_extractor.matrix.service import named_ids, named_places

    assert named_ids("Confirm M-1 through M-5 and R-07.", {"M-1", "M-2", "M-3", "M-4", "M-5", "R-07"}) == [
        "M-1", "M-2", "M-3", "M-4", "M-5", "R-07"]
    assert named_ids("See R-01 to R-03.", {"R-01", "R-02", "R-03", "R-04"}) == ["R-01", "R-02", "R-03"]
    form = [Row(f"k{i}", "f", 2, f"M-{i}", "x", (), origin="form row", place=Place(("Form A",), "suggested")) for i in (1, 2)]
    letter = Row("c", "b", 2, "5.5", "Confirm M-1 and M-2 in the letter.", (), place=Place(("Tab 1",), "cited"))
    broad = Row("w", "b", 2, "5.2", "M-1 applies everywhere.", (), place=Place(("whole",), "suggested"))
    got = {r.key: r.place.targets for r in named_places([*form, letter, broad], confirmed={"k2"})}
    assert got["k1"] == ("Form A", "Tab 1") and got["k2"] == ("Form A",)  # a row a person placed is left alone


def test_place_is_told_what_the_buyer_puts_out_of_scope():
    assert places.out_of_scope(["The work excludes e-signature.", "Host in the US.", "Sourcing is out of scope."]) == [
        "The work excludes e-signature.", "Sourcing is out of scope."]
    ch = crosswalk.choices([Part("Section 7", "", "Section 7", "Exceptions", "", 2, "t")], [])
    msg = places.user_message(ch, {}, [], excluded=["Sourcing is out of scope."])
    assert "OUT OF SCOPE\n- Sourcing is out of scope." in msg and "exceptions" in places.SYSTEM
