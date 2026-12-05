"""Write-ups (DECISIONS 9.36): plan, check against the facts and the tables' cells, write, store. The model is scripted."""

import json

import pytest

from fact_extractor.domain.tables import whole_table
from fact_extractor.domain.units import Unit
from fact_extractor.llm import Scripted
from fact_extractor.store import Layout
from fact_extractor.summaries.compare import Comparison, recompute
from fact_extractor.summaries.writeup import Ask, write_up, writeup_prompt

UNITS = [
    Unit("p4.12", "sentence", "The operating model sets the scope.", 4, "4", "Purpose"),
    Unit("p4.f1", "picture", "(picture, diagram: Operating model)", 4, "4", "Purpose"),
    Unit("p4.f1.1", "reading", "1. Record to Report (Financial Management)", 4, "4", "Purpose"),
    Unit("p7.1", "sentence", "Table 2: User Counts", 7, "7", "Users"),
    Unit("p7.t1r1", "table_row", "Module: Record to Report | Users: 35 | Limited: 247", 7, "7", "Users"),
    Unit("p7.t1r2", "table_row", "Module: HR Talent | Users: 3000 | Limited: 120", 7, "7", "Users"),
    Unit("p8.t1r1", "table_row", "Module: HR Workforce | Users: 3000", 8, "8", "Users"),
    Unit("p8.t1r2", "table_row", "Module: Meter to Cash | Users: 40 | Limited: 50", 8, "8", "Users"),
]


def _fact(fid: str, text: str, unit: str) -> dict:
    return {"fact_id": fid, "category": "B", "text": text, "doc_no": 1, "citations": [{"id": unit, "doc_no": 1, "page_label": unit[1]}]}


FACTS = [
    _fact("f_scope", "The operating model sets the scope of the system.", "p4.12"),
    _fact("f_r2r", "1. Record to Report (Financial Management)", "p4.f1.1"),
    _fact("f_talent", "HR Talent has 3000 users and 120 limited users.", "p7.t1r2"),
    _fact("f_work", "HR Workforce has 3000 users.", "p8.t1r1"),
    _fact("f_mtc", "Meter to Cash has 40 users and 50 limited users.", "p8.t1r2"),
    _fact("f_r2r_users", "Record to Report has 35 users and 247 limited users.", "p7.t1r1"),
]

PLAN = {"title": "ERP scope", "sections": [
    {"heading": "Scope", "show": ["P1"], "takeaway": "The scope is the operating model.",
     "claims": [{"statement": "The operating model sets the scope, starting with Record to Report.", "fact_ids": ["f_scope", "f_r2r"]}]},
    {"heading": "Users", "show": ["T1"], "takeaway": "Meter to Cash has 40 users.",
     "claims": [
         {"statement": "HR Talent and HR Workforce have the most users, 3000 each.", "fact_ids": ["f_talent", "f_work"],
          "comparisons": [{"table": "T1", "kind": "highest", "across": "rows", "within": "Users", "answer": ["HR Talent", "HR Workforce"]}]},
         {"statement": "Meter to Cash has the most limited users.", "fact_ids": ["f_mtc"],
          "comparisons": [{"table": "T1", "kind": "highest", "across": "rows", "within": "Limited", "answer": ["Meter to Cash"]}]},
         {"statement": "Billing will need 60 users next year.", "fact_ids": ["f_mtc"]},
         {"statement": "Payroll is out of scope.", "fact_ids": ["f_nowhere"]},
     ]},
    {"heading": "Logo", "show": ["P9"], "takeaway": "", "claims": [{"statement": "Nothing here.", "fact_ids": []}]},
]}
WRITTEN = {"title": "ERP scope", "sections": [
    {"heading": "Scope", "text": "The operating model sets the scope, starting with Record to Report."},
    {"heading": "Users", "text": "HR Talent and HR Workforce have the most users, 3000 each; Record to Report has the most limited users, 247."},
]}


@pytest.fixture
def run(tmp_path):
    client = Scripted(completions=[json.dumps(PLAN), "```json\n" + json.dumps(WRITTEN) + "\n```"])
    paths = Layout(tmp_path).bid("b1")
    return client, paths


async def test_a_writeup_is_planned_checked_written_and_stored(run):
    client, paths = run
    out = await write_up(client, paths, Ask("the ERP scope", FACTS, lambda no: UNITS))
    planned = client.asked[0][1]
    assert "[f_r2r] (B) 1. Record to Report" in planned and "P1: picture from document 1, diagram: Operating model; facts f_r2r" in planned
    assert "T1: table from document 1, Table 2: User Counts; facts f_talent, f_work, f_mtc, f_r2r_users" in planned and "p8.t1r2: Meter to Cash | 40 | 50" in planned
    to_writer = json.loads(client.asked[1][1])
    users = to_writer["sections"][1]
    assert users["claims"] == ["HR Talent and HR Workforce have the most users, 3000 each.",
                               "The highest Limited is Record to Report (247)."]  # corrected from the cells; 60 users dropped
    assert [s["heading"] for s in to_writer["sections"]] == ["Scope", "Users"]  # the section left with no claim is not written
    assert out["checks"] == {"facts": 6, "claims": 6, "dropped": 3, "confirmed": 1, "corrected": 1, "unchecked": 0, "from_pictures": 1}
    scope, users_out = out["sections"]
    assert scope["exhibits"] == [{"kind": "picture", "doc_no": 1, "label": "diagram: Operating model", "picture": "p4.f1"}]
    assert users_out["exhibits"] == [{"kind": "table", "doc_no": 1, "label": "Table 2: User Counts", "row": "p7.t1r1"}]
    assert scope["checked"] and users_out["checked"]
    assert json.loads(paths.writeup(out["id"]).read_text()) == out


async def test_a_corrected_comparison_with_no_fact_for_its_rows_is_dropped_not_kept(tmp_path) -> None:
    client = Scripted(completions=[json.dumps(PLAN), json.dumps(WRITTEN)])
    out = await write_up(client, Layout(tmp_path).bid("b4"), Ask("the ERP scope", FACTS[:5], lambda no: UNITS))
    assert json.loads(client.asked[1][1])["sections"][1]["claims"] == ["HR Talent and HR Workforce have the most users, 3000 each."]
    assert (out["checks"]["corrected"], out["checks"]["dropped"]) == (1, 4)


async def test_a_written_figure_not_in_the_facts_leaves_its_section_unchecked(run, tmp_path):
    bad = {"title": "t", "sections": [WRITTEN["sections"][0], {"heading": "Users", "text": "Meter to Cash has 45 users."}]}
    client = Scripted(completions=[json.dumps(PLAN), json.dumps(bad)])
    out = await write_up(client, Layout(tmp_path).bid("b2"), Ask("the ERP scope", FACTS, lambda no: UNITS))
    assert [s["checked"] for s in out["sections"]] == [True, False]


async def test_an_answer_that_is_not_json_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        await write_up(Scripted(completions=["Here is my plan: scope first."]), Layout(tmp_path).bid("b3"), Ask("x", FACTS, lambda no: UNITS))


def test_a_comparison_is_recomputed_from_the_cells_ties_and_units_included() -> None:
    table = whole_table(UNITS, "p8.t1r2")
    def check(kind, within, answer, than="", across="rows"):
        return recompute(Comparison(kind, across, within, tuple(answer), than), table)
    assert check("highest", "Users", ["HR Talent", "HR Workforce"]).status == "confirmed"
    wrong = check("highest", "Users", ["HR Talent"])  # a tie named by half
    assert wrong.status == "corrected" and wrong.fixed == "The highest Users is HR Talent (3000) and HR Workforce (3000)."
    assert wrong.rows == ("p7.t1r2", "p8.t1r1")
    assert check("lowest", "Users", ["Record to Report"]).status == "confirmed"
    assert check("higher", "Limited", ["Meter to Cash"], than="HR Talent").fixed == "For Limited, Meter to Cash (50) is lower than HR Talent (120)."
    assert check("highest", "Price", ["x"]).status == "unchecked"  # no such column


def test_named_facts_bring_the_picture_facts_on_their_page_and_section() -> None:
    from fact_extractor.summaries.writeup import select

    def f(fid, unit, page="4", section="Purpose"):
        return {"fact_id": fid, "doc_no": 1, "citations": [{"id": unit, "doc_no": 1, "page_label": page, "section": section}]}

    visible = [f("intro", "p4.12"), f("box1", "p4.f1.1"), f("box2", "p4.f1.2"), f("other", "p4.13"),
               f("far", "p9.f1.1", page="9"), f("elsewhere", "p4.f2.1", section="Users")]
    assert [x["fact_id"] for x in select(visible, fact_ids=["intro"])] == ["intro", "box1", "box2"]
    assert [x["fact_id"] for x in select(visible, fact_ids=["other"])] == ["box1", "box2", "other"]


def test_the_chat_is_told_which_facts_were_read_off_a_picture() -> None:
    from fact_extractor.chat.search import fact_row
    from fact_extractor.chat.tools_read import fact_full

    def f(unit):
        return {"fact_id": "f1", "category": "R", "text": "x", "flags": [], "status": "valid", "edited": False,
                "citations": [{"id": unit, "page_label": "4", "section": "", "text": "x"}]}

    assert fact_row(None, f("p4.f1.3"), {})["from_picture"] is True and "from_picture" not in fact_row(None, f("p4.3"), {})
    assert fact_full(f("p4.f1.3"))["from_picture"] is True


async def test_a_writeup_records_its_wording_outside_its_id(run):
    import hashlib

    client, paths = run
    out = await write_up(client, paths, Ask("the ERP scope", FACTS, lambda no: UNITS))
    assert out["prompt"] == writeup_prompt()
    rest = {k: v for k, v in out.items() if k not in ("id", "prompt")}
    assert out["id"] == "w_" + hashlib.sha1(json.dumps(rest, sort_keys=True).encode()).hexdigest()[:10]


async def test_a_claim_may_cite_a_change_and_the_section_lists_it(tmp_path):
    from fact_extractor.summaries.fingerprint import Change

    change = Change("C1", "value", "hr.users", "Hr users", "3100", "3000", ("f_work",), "2026-12-05T10:00:00Z", "A recount")
    plan = {"title": "t", "sections": [{"heading": "Users", "show": [], "takeaway": "", "claims": [
        {"statement": "HR Workforce now has 3100 users.", "fact_ids": ["f_work", "C1"]},
        {"statement": "HR Workforce has 3100 users.", "fact_ids": ["f_work"]}]}]}  # the figure is in no cited fact or change
    written = {"title": "t", "sections": [{"heading": "Users", "text": "HR Workforce now has 3100 users."}]}
    client = Scripted(completions=[json.dumps(plan), json.dumps(written)])
    out = await write_up(client, Layout(tmp_path).bid("b9"), Ask("users", FACTS, lambda no: UNITS, [change]))
    assert "[C1] Hr users: now 3100, was 3000 (facts f_work)|set by the bid team 2026-12-05|A recount" in client.asked[0][1]
    assert json.loads(client.asked[1][1])["sections"][0]["claims"] == ["HR Workforce now has 3100 users."]
    section = out["sections"][0]
    assert section["fact_ids"] == ["f_work"] and section["checked"]  # C1 is not a fact
    assert section["changes"] == [{"kind": "value", "ref": "hr.users", "label": "Hr users: 3000 → 3100"}]
