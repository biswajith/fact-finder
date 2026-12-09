"""Row summaries per section: staleness, background rebuild, decisions, unverified rows, key dates. Offline."""

import asyncio

import pytest
from ledger_kit import FACTS, cite, fact
from sumkit import SUBMISSION_ROWS, SECTION, ledger_of, model, seed, settle

from fact_extractor import summaries as S
from fact_extractor.ledger import entries
from fact_extractor.store import write_json
from fact_extractor.summaries import stored


@pytest.fixture
def ledger(tmp_path):
    return ledger_of(tmp_path)


def sec(svc, ledger, key):
    return svc.section(ledger, key)


async def test_never_generated_section_has_no_rows(ledger):
    svc = S.SummaryService(model())
    d = sec(svc, ledger, "contract")
    assert d == {"key": "contract", "title": "Contract terms and risks", "codes": ["C"], "rows": [], "source": None,
                 "generated_at": None, "stale": False, "updating": False, "fact_count": 0, "uncovered": [], "error": None}
    assert [s["key"] for s in svc.sections(ledger)] == [s.key for s in S.SECTIONS]
    assert not ledger.bid.paths.summaries.exists()


async def test_stored_rows_and_shape(tmp_path):
    ledger = ledger_of(tmp_path)
    seed(ledger, {"submission": SUBMISSION_ROWS + [
        {"row": "Format", "text": "Max 90 pages", "fact_ids": ["f_d2"], "checked": False}]})
    svc = S.SummaryService(model())
    kept = ledger.bid.paths.summaries.read_bytes()
    d = sec(svc, ledger, "submission")
    assert ledger.bid.paths.summaries.read_bytes() == kept
    assert d["source"] == "app" and d["generated_at"] and d["stale"] is False
    assert d["rows"][0] == {"row": "Deadline", "text": "Bids due March 3", "page": "1", "fact_ids": ["f_d1"], "changes": [], "checked": True}
    assert d["rows"][2]["text"] == "Bids due March 5" and d["rows"][2]["checked"] is False  # the cited fact, not the wording
    assert d["uncovered"] == ["f_d3"]
    assert sec(svc, ledger, "gates")["source"] is None and sec(svc, ledger, "gates")["rows"] == []
    paths = ledger.bid.paths
    assert not paths.corrections.exists() and sorted(p.name for p in paths.ledger.iterdir()) == ["summaries.json"]  # reading wrote nothing


async def test_stored_section_is_stale_only_after_a_change_in_its_own_facts(tmp_path):
    ledger = ledger_of(tmp_path)
    seed(ledger, {"submission": SUBMISSION_ROWS, "buyer": [
        {"row": "Buyer", "text": "The County", "fact_ids": ["f_b1"], "checked": True}]})
    svc = S.SummaryService(model())
    ledger.edit_fact("f_r1", {"text": "Other category"})
    assert not sec(svc, ledger, "submission")["stale"] and not sec(svc, ledger, "buyer")["stale"]
    ledger.edit_fact("f_s1", {"text": "Submit by post"})
    assert sec(svc, ledger, "submission")["stale"] and not sec(svc, ledger, "buyer")["stale"]
    ledger.undo(ledger.log()[-1]["id"])
    assert not sec(svc, ledger, "submission")["stale"]
    ledger.delete("f_d3")
    assert sec(svc, ledger, "submission")["stale"]
    ledger.restore("f_d3")
    assert not sec(svc, ledger, "submission")["stale"]
    ledger.add({"category": "S", "text": "Also hand deliver"})
    assert sec(svc, ledger, "submission")["stale"]


async def test_change_rebuilds_a_stored_section_automatically(tmp_path):
    ledger = ledger_of(tmp_path)
    seed(ledger, {"submission": SUBMISSION_ROWS})
    m = model()
    svc = S.SummaryService(m)
    ledger.edit_fact("f_s1", {"text": "Submit by post"})
    svc.notify_change(ledger)
    assert sec(svc, ledger, "submission")["updating"] is True
    await settle(svc)
    d = sec(svc, ledger, "submission")
    assert d["source"] == "app" and not d["stale"] and not d["updating"] and d["rows"][0]["checked"]
    assert len(m.asked) == 1 and "Submit by post" in m.asked[0][1]
    assert [r["row"] for r in d["rows"]] == [n for n, _ in SECTION["submission"].rows]


async def test_sections_without_rows_build_only_on_explicit_generate(ledger):
    m = model()
    svc = S.SummaryService(m)
    ledger.edit_fact("f_r1", {"text": "Vendor must keep 24/7 support and a hotline"})
    svc.notify_change(ledger)
    await settle(svc)
    assert m.asked == [] and sec(svc, ledger, "requirements")["rows"] == []
    assert svc.generate(ledger, ["requirements"]) == ["requirements"]
    await settle(svc)
    d = sec(svc, ledger, "requirements")
    assert d["source"] == "app" and d["generated_at"] and not d["stale"] and d["fact_count"] == 1
    assert [r["row"] for r in d["rows"]][:2] == ["Scope of work", "Mandatory requirements"]
    assert d["rows"][0]["fact_ids"] == ["f_r1"] and d["rows"][0]["page"] == "3"
    assert len(m.asked) == 1 and m.asked[0][0] == S.system_for(S.REQUIREMENTS)
    ledger.edit_fact("f_r1", {"text": "Changed again"})  # now it has rows: a change rebuilds it
    svc.notify_change(ledger)
    await settle(svc)
    assert len(m.asked) == 2 and "Changed again" in m.asked[1][1]


async def test_parse_into_rows_shows_text_only_when_checked(ledger):
    def answer(s, u):
        return ("Deadline|Due on 9 March|1\n"          # 9 is in no fact: unchecked
                "How to submit|Send it by email|3\n"    # checked
                "Format|not stated|\n")
    svc = S.SummaryService(model(answer))
    svc.generate(ledger, ["submission"])
    await settle(svc)
    rows = {r["row"]: r for r in sec(svc, ledger, "submission")["rows"]}
    ids = [f["fact_id"] for f in S.section_facts(S.BY_KEY["submission"], ledger.state().facts)]
    assert rows["Deadline"]["checked"] is False and rows["Deadline"]["text"] == "Bids due March 3"
    assert rows["Deadline"]["fact_ids"] == [ids[0]] and rows["Deadline"]["page"] == "1"
    assert rows["How to submit"] == {"row": "How to submit", "text": "Send it by email", "page": "4",
                                     "fact_ids": [ids[2]], "changes": [], "checked": True}
    assert rows["Format"] == {"row": "Format", "text": "", "page": "", "fact_ids": [], "changes": [], "checked": False}
    assert len(rows) == len(SECTION["submission"].rows)


async def test_uncovered_only_when_the_section_has_rows(ledger):
    svc = S.SummaryService(model(lambda s, u: "Deadline|Due|2"))
    assert sec(svc, ledger, "submission")["uncovered"] == []
    svc.generate(ledger, ["submission"])
    await settle(svc)
    assert sec(svc, ledger, "submission")["uncovered"] == ["f_d1", "f_s1", "f_d2"]


async def test_resolved_decision_goes_to_the_section_and_makes_it_stale(ledger):
    m = model()
    svc = S.SummaryService(m)
    svc.generate(ledger, ["submission"])
    await settle(svc)
    ledger.resolve("q:f_q1", answer="March 4 by phone")
    assert sec(svc, ledger, "submission")["stale"]
    svc.notify_change(ledger)
    await settle(svc)
    assert "C1|Due date is given twice: chose March 4 by phone (facts 1)|decided by the bid team" in m.asked[-1][1]
    assert not sec(svc, ledger, "submission")["stale"]


async def test_failed_call_sets_error_and_keeps_old_rows(ledger):
    state = {"fail": False}

    def answer(s, u):
        if state["fail"]:
            raise RuntimeError("boom")
        return "Deadline|Keep me|1"

    svc = S.SummaryService(model(answer))
    svc.generate(ledger, ["submission"])
    await settle(svc)
    first = sec(svc, ledger, "submission")
    wording = S.summary_prompt(S.BY_KEY["submission"])
    assert stored.read(ledger.bid)["sections"]["submission"]["prompt"] == wording
    state["fail"] = True
    ledger.edit_fact("f_d1", {"text": "changed"})
    svc.notify_change(ledger)
    await settle(svc)
    d = sec(svc, ledger, "submission")
    assert d["error"] == "RuntimeError: boom" and d["rows"][0]["fact_ids"] == first["rows"][0]["fact_ids"] and d["stale"]
    assert d["generated_at"] == first["generated_at"] and not d["updating"]
    assert stored.read(ledger.bid)["sections"]["submission"]["prompt"] == wording  # the failed call leaves the old one
    state["fail"] = False
    svc.generate(ledger, ["submission"])
    await settle(svc)
    assert sec(svc, ledger, "submission")["error"] is None and not sec(svc, ledger, "submission")["stale"]


async def test_failed_build_of_a_stored_section_keeps_the_stored_rows(tmp_path):
    ledger = ledger_of(tmp_path)
    seed(ledger, {"submission": SUBMISSION_ROWS})

    def boom(s, u):
        raise RuntimeError("boom")

    svc = S.SummaryService(model(boom))
    svc.generate(ledger, ["submission"])
    await settle(svc)
    d = sec(svc, ledger, "submission")
    assert d["error"] == "RuntimeError: boom" and d["source"] == "app" and d["rows"][0]["text"] == "Bids due March 3"


async def test_updating_while_running_and_change_during_rebuild_triggers_another_pass(ledger):
    gate = asyncio.Event()
    started = asyncio.Event()
    calls = []

    class Gated:
        async def ask(self, system, user, purpose="", *, effort=None):
            calls.append(user)
            started.set()
            if len(calls) == 1:
                await gate.wait()
            return "Deadline|A row|1"

    svc = S.SummaryService(Gated())
    svc.generate(ledger, ["submission", "buyer"])
    await asyncio.wait_for(started.wait(), 5)
    assert svc.view(ledger)["updating"] is True
    assert {s["key"] for s in svc.sections(ledger) if s["updating"]} == {"submission", "buyer"}
    ledger.edit_fact("f_b1", {"text": "Buyer changed"})
    ledger.edit_fact("f_d1", {"text": "Date changed during the build"})
    gate.set()
    await settle(svc)
    assert not svc.view(ledger)["updating"]
    assert not sec(svc, ledger, "submission")["stale"]
    assert any("Date changed during the build" in c for c in calls)


async def test_empty_section_generates_without_a_call(tmp_path):
    ledger = ledger_of(tmp_path, [FACTS[0]])
    m = model()
    svc = S.SummaryService(m)
    svc.generate(ledger, ["submission"])
    await settle(svc)
    d = sec(svc, ledger, "submission")
    assert d["generated_at"] and d["fact_count"] == 0 and m.asked == [] and d["source"] == "app"
    assert all(r["text"] == "" for r in d["rows"]) and len(d["rows"]) == 6
    assert stored.read(ledger.bid)["sections"]["submission"]["prompt"] == ""  # no call, no wording


async def test_missing_api_key_sets_the_section_error(ledger, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    svc = S.SummaryService()
    svc.generate(ledger, ["submission"])
    await settle(svc)
    d = sec(svc, ledger, "submission")
    assert d["error"] == "OPENAI_API_KEY is not set" and d["generated_at"] is None and not d["updating"]


async def test_a_raised_conflict_choice_reaches_the_summary_even_without_fact_changes(ledger):
    m = model()
    svc = S.SummaryService(m)
    svc.generate(ledger, ["submission"])
    await settle(svc)
    c = ledger.raise_conflict("Deadline wording", "Which reading?", ["f_d1"], options=[
        {"label": "Keep the date", "text": "Keep March 3, and note extensions may be granted.", "changes": []},
        {"label": "Change it", "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"text": "Bids due March 9"}}]}])
    assert not sec(svc, ledger, "submission")["stale"]  # an open conflict is not a decision yet
    ledger.resolve(c["id"], option=0)
    state = ledger.state()
    assert state.get("f_d1")["text"] == "Bids due March 3"  # no fact changed
    made = S.changes(state, S.section_facts(S.BY_KEY["submission"], state.facts))
    assert [(c.id, c.kind, c.title, c.now, c.fact_ids) for c in made] == [
        ("C1", "conflict", "Deadline wording", "Keep March 3, and note extensions may be granted.", ("f_d1",))]
    assert sec(svc, ledger, "submission")["stale"]
    svc.notify_change(ledger)
    await settle(svc)
    assert "C1|Deadline wording: chose Keep March 3, and note extensions may be granted. (facts 1)|decided by the bid team" in m.asked[-1][1]
    assert S.changes(state, S.section_facts(S.BY_KEY["buyer"], state.facts)) == []  # other sections: no


async def test_rows_that_fail_the_figure_check_say_why(ledger):
    svc = S.SummaryService(model())
    svc.generate(ledger, ["submission"])
    await settle(svc)
    data = stored.read(ledger.bid)
    rows = data["sections"]["submission"]["rows"]
    rows[0] = {**rows[0], "text": "Bids due March 3 and a bond of $50,000", "fact_ids": ["f_d1"], "checked": False}
    rows[1] = {**rows[1], "text": "Something with no facts", "fact_ids": [], "checked": False}
    stored.write(ledger.bid, data)
    got = sec(svc, ledger, "submission")["rows"]
    assert got[0]["unverified"] == ["50,000"]
    assert got[0]["text"] == "Bids due March 3" and "$50,000" not in got[0]["text"]  # the cited fact is shown instead
    assert got[1]["unverified"] == ["it cites no facts"] and got[1]["text"] == ""
    assert all("unverified" not in r for r in got[2:] if r["checked"] or not r["text"])


async def test_key_dates_are_written_by_the_model_and_an_unchecked_row_shows_its_facts(tmp_path):
    facts = [fact("f_x", "D", "Questions due 2027-03-01 at 2 pm", [cite("p2.1", 2, "Questions by 2027-03-01, 2 pm.")]),
             fact("f_y", "D", "Proposals due 2027-03-20", [cite("p4.1", 4, "Proposals by 2027-03-20.")])]
    ledger = ledger_of(tmp_path, facts)
    m = model(lambda s, u: "2027-03-01|14:00|Questions due|1\n2027-03-25||Proposals due|2\nEND|2")
    svc = S.SummaryService(m)
    assert sec(svc, ledger, "dates")["rows"] == [] and svc.generate(ledger, ["dates"]) == ["dates"]
    await settle(svc)
    d = sec(svc, ledger, "dates")
    assert m.asked[0][0] == S.system_for(S.DATES) and not d["stale"]
    assert [(r["row"], r["time"], r["text"], r["checked"]) for r in d["rows"]] == [
        ("2027-03-01", "14:00", "Questions due", True),
        ("2027-03-20", "", "Proposals due 2027-03-20", False),  # 25 is in no fact: the fact and its own date
    ]
    assert d["rows"][1]["unverified"] == ["2027-03-25"]
    ledger.edit_fact("f_y", {"text": "Proposals due 2027-03-27"})  # a changed date rebuilds the section
    svc.notify_change(ledger)
    await settle(svc)
    assert len(m.asked) == 2 and "2027-03-27" in m.asked[1][1]


# --- build_missing (new) -------------------------------------------------------------------


async def test_build_missing_builds_only_named_sections_without_rows_or_stale(tmp_path):
    ledger = ledger_of(tmp_path)
    seed(ledger, {"submission": SUBMISSION_ROWS})
    m = model()
    svc = S.SummaryService(m)
    assert await svc.build_missing(ledger, ["submission", "buyer", "scoring"]) == ["buyer", "scoring"]  # submission is current
    assert len(m.asked) == 1 and sec(svc, ledger, "buyer")["source"] == "app"  # scoring has no facts: no call
    assert sec(svc, ledger, "contract")["rows"] == []  # not named
    ledger.edit_fact("f_s1", {"text": "Submit by post"})
    assert await svc.build_missing(ledger, ["submission", "buyer"]) == ["submission"]
    assert len(m.asked) == 2 and "Submit by post" in m.asked[1][1] and not sec(svc, ledger, "submission")["stale"]
    assert await svc.build_missing(ledger, ["submission", "buyer"]) == [] and len(m.asked) == 2


async def test_build_missing_defaults_to_every_section(ledger):
    svc = S.SummaryService(model())
    assert await svc.build_missing(ledger) == list(S.ON_READ)
    assert all(sec(svc, ledger, k)["generated_at"] for k in S.ON_READ)


async def test_build_missing_never_raises_and_keeps_the_error_on_the_section(ledger):
    def boom(s, u):
        raise RuntimeError("boom")

    m = model(boom)
    svc = S.SummaryService(m)
    assert await svc.build_missing(ledger, ["submission", "buyer"]) == ["submission", "buyer"]
    assert len(m.asked) == 2
    for key in ("submission", "buyer"):
        d = sec(svc, ledger, key)
        assert d["error"] == "RuntimeError: boom" and d["rows"] == [] and not d["updating"]


# --- a value the bid team set ---------------------------------------------------------------


def _award_ledger(tmp_path):
    f = {**fact("f_a", "D", "Selection: 2027-01-08.", [cite("p3.1", 3, "Selection: 2027-01-08.")]),
         "key": "award.date", "value": "2027-01-08", "level": 1}
    ledger = ledger_of(tmp_path, [f])
    ledger.set_value("award.date", "2027-01-02", "update", reason="Customer approved changing the award date to January 2, 2027.")
    return ledger


def _dates(ledger):
    state = ledger.state()
    facts = S.section_facts(S.DATES, state.facts)
    return facts, S.changes(state, facts)


def test_a_value_the_team_set_is_a_citable_change_and_the_fact_keeps_its_wording(tmp_path):
    facts, made = _dates(_award_ledger(tmp_path))
    assert len(made) == 1 and made[0].id == "C1" and made[0].kind == "value" and made[0].ref == "award.date"
    assert (made[0].now, made[0].was, made[0].fact_ids) == ("2027-01-02", "2027-01-08", ("f_a",))
    assert made[0].label == "Award date: 2027-01-08 → 2027-01-02"
    msg = S.user_message(facts, made).splitlines()
    assert msg[2] == "1|Selection: 2027-01-08."  # the fact's own words, no marker
    assert msg[-1].startswith("C1|Award date: now 2027-01-02, was 2027-01-08 (facts 1)|set by the bid team 20")
    assert msg[-1].endswith("|Customer approved changing the award date to January 2, 2027.")
    assert "the bid team's own decision" in S.system_for(S.DATES) and "the bid team's own decision" in S.system_for(S.REQUIREMENTS)
    assert "change ID" in S.system_for(S.DATES) and "change IDs" in S.system_for(S.REQUIREMENTS)


def test_a_team_value_a_document_retired_reads_as_set_by_that_document_and_changes_the_fingerprint(tmp_path):
    ledger = _award_ledger(tmp_path)
    facts, by_team = _dates(ledger)
    team_entry = ledger.log()[-1]["id"]
    ledger._append([entries.make("retire", "document", target=team_entry, reason="Issued after the bid team's change",
                                 fields={"key": "award.date", "doc_id": "ADD", "label": "Addendum 1"})])
    facts, made = _dates(ledger)
    assert (made[0].now, made[0].was, made[0].document) == ("2027-01-08", "2027-01-02", "Addendum 1")  # the documents' value again
    assert made[0].by.startswith("set by Addendum 1 20")
    assert S.user_message(facts, made).splitlines()[-1].startswith("C1|Award date: now 2027-01-08, was 2027-01-02 (facts 1)|set by Addendum 1 20")
    assert by_team[0].by.startswith("set by the bid team 20") and made[0].key() != by_team[0].key()


def test_a_team_value_under_review_reads_as_the_teams_and_says_against_which_document(tmp_path):
    ledger = _award_ledger(tmp_path)
    team_entry = ledger.log()[-1]["id"]
    retire = {"op": "retire", "target": team_entry, "key": "award.date", "doc_id": "ADD", "label": "Addendum 1"}
    write_json(ledger.bid.paths.conflicts, [{
        "id": "d:review", "origin": "team", "kind": "document", "title": "Addendum 1 gives award date as 2027-01-22",
        "description": "", "fact_ids": ["f_a"], "status": "open", "resolution": None, "reason": f"team {team_entry}",
        "doc_id": "ADD", "closed_by": "", "options": [{"label": "Use the document", "text": "2027-01-22", "changes": [retire]},
                                                       {"label": "Keep ours", "text": "2027-01-02", "changes": []}]}])
    assert ledger.state().value("award.date")["status"] == "under_review"
    facts, made = _dates(ledger)
    assert made[0].now == "2027-01-02" and made[0].reason.endswith("; under review against Addendum 1")


def test_a_row_citing_the_change_is_checked_and_one_giving_only_the_replaced_value_is_not(tmp_path):
    facts, made = _dates(_award_ledger(tmp_path))
    rows = S.parse_dates("2027-01-02||Award|1,C1\n2027-01-08||Selection|1\n2027-01-02||Award again|1\n"
                         "2027-01-02||Award, replacing 2027-01-08|1,C1\nEND|4", facts, made)
    got = {(r["row"], r["text"]): r for r in rows}
    assert got[("2027-01-02", "Award")]["checked"] and got[("2027-01-02", "Award")]["changes"] == [
        {"kind": "value", "ref": "award.date", "label": "Award date: 2027-01-08 → 2027-01-02"}]
    assert got[("2027-01-02", "Award")]["fact_ids"] == ["f_a"]  # facts only: C1 is not a fact
    assert not got[("2027-01-08", "Selection")]["checked"] and got[("2027-01-08", "Selection")]["changes"] == []
    assert not got[("2027-01-02", "Award again")]["checked"]  # the new value is in no cited fact and no change cited
    assert got[("2027-01-02", "Award, replacing 2027-01-08")]["checked"]  # states both: fine


async def test_a_row_that_gives_the_replaced_value_says_why_on_the_page(tmp_path):
    ledger = _award_ledger(tmp_path)
    svc = S.SummaryService(model(lambda s, u: "2027-01-08||Selection|1\nEND|1"))
    svc.generate(ledger, ["dates"])
    await settle(svc)
    row = sec(svc, ledger, "dates")["rows"][0]
    assert not row["checked"] and row["unverified"] == ["it states the replaced value 2027-01-08; the bid team set 2027-01-02"]
    assert row["changes"] == [] and row["text"] == "Selection: 2027-01-08."  # the cited fact is shown instead


def test_the_change_list_has_one_entry_for_a_conflict_that_set_a_value(tmp_path):
    f = {**fact("f_a", "D", "Selection: 2027-01-08.", [cite("p3.1", 3, "Selection: 2027-01-08.")]),
         "key": "award.date", "value": "2027-01-08", "level": 1}
    g = fact("f_g", "D", "Go live is 2027-03-01 or 2027-03-31.", [cite("p3.2", 3, "Go live 2027-03-01 or 2027-03-31.")])
    ledger = ledger_of(tmp_path, [f, g])
    c1 = ledger.raise_conflict("Two values for go live date", "d", ["f_g"], options=[
        {"label": "March 31", "text": "2027-03-31", "changes": []}, {"label": "March 1", "text": "2027-03-01", "changes": []}])
    c2 = ledger.raise_conflict("Which award date", "d", ["f_a"], options=[
        {"label": "Jan 2", "text": "2027-01-02", "changes": []}, {"label": "Keep", "text": "2027-01-08", "changes": []}])
    ledger.resolve(c1["id"], option=0)
    ledger.resolve(c2["id"], option=0)
    choice = next(e["id"] for e in ledger.log() if e["op"] == "resolve" and e["conflict_id"] == c2["id"])
    ledger._append([entries.tagged(entries.make("set_value", "ui", fields={"key": "award.date", "value": "2027-01-02", "kind": "decision"},
                                                reason="Which award date", conflict_id=c2["id"]), choice=choice)])  # what a key conflict's option writes
    state = ledger.state()
    facts = S.section_facts(S.DATES, state.facts)
    made = S.changes(state, facts)
    assert [(c.id, c.kind, c.ref) for c in made] == [("C1", "conflict", c1["id"]), ("C2", "value", "award.date")]  # time order
    assert made[1].conflict == "Which award date" and made[1].reason == ""  # the conflict's title is not repeated as a reason
    lines = S.user_message(facts, made).splitlines()
    assert lines[-2].startswith("C1|Two values for go live date: chose 2027-03-31 (facts 2)|decided by")
    assert "settled by the conflict Which award date" in lines[-1]
    ledger.reopen(c2["id"])  # takes the value it set back with it
    ledger.reopen(c1["id"])
    assert S.changes(ledger.state(), facts) == []


def test_an_undone_value_gives_no_change(tmp_path):
    ledger = _award_ledger(tmp_path)
    ledger.undo(next(c for c in ledger.corrections() if c["op"] == "set_value")["id"])
    assert _dates(ledger)[1] == []


def test_a_change_id_is_not_a_fact_number():
    assert S.fact_numbers("3, C1", 5) == [3] and S.fact_numbers("c2; 4", 5) == [4] and S.fact_numbers("C1", 5) == []
    assert S.change_ids("3, C1, c2 C1") == ["C1", "C2"] and S.change_ids("1, 2") == []


async def test_summaries_go_stale_when_only_the_value_the_team_set_changes(tmp_path):
    ledger = _award_ledger(tmp_path)
    ids = lambda: S.section_facts(S.DATES, ledger.state().facts)
    hashed = lambda: S.input_hash(ids(), S.changes(ledger.state(), ids()))
    before = hashed()
    ledger.set_value("award.date", "2027-01-03", "update")
    assert hashed() != before
    entry = next(c for c in ledger.corrections() if c["fields"].get("value") == "2027-01-03")
    ledger.undo(entry["id"])
    assert hashed() == before


def _award_conflict(tmp_path, keep: bool):
    """A real key conflict on the award date (two buyer sources disagree), resolved as the Conflicts page does it: the chosen
    option's set_value is written with the conflict's ID."""
    from fact_extractor.bid import keys as K
    from fact_extractor.bid.conflicts import conflict_json
    from fact_extractor.ledger import Ledger
    from ledger_kit import make_bid

    def keyed(fid, value, level):
        return {**fact(fid, "D", f"Selection: {value}.", [cite(fid, 3, f"Selection: {value}.")]),
                "key": "award.date", "value": value, "level": level, "doc_id": "doc"}

    facts = [keyed("f_a", "2027-01-08", 1), keyed("f_b", "2027-01-02", 2)]
    ledger = Ledger(make_bid(tmp_path, facts, [conflict_json(c) for c in K.key_conflicts(K.values(facts))]))
    c = next(c for c in ledger.state().conflicts if c["origin"] == "key")
    n = next(i for i, o in enumerate(c["options"]) if o["changes"] and o["changes"][0]["value"] == ("2027-01-08" if keep else "2027-01-02"))
    ledger.resolve(c["id"], option=n)
    ledger._append([entries.make("set_value", "ui", fields=c["options"][n]["changes"][0], reason=c["title"], conflict_id=c["id"])])
    return ledger, c


def test_the_last_change_in_the_log_wins(tmp_path):
    ledger, c = _award_conflict(tmp_path, keep=False)
    ledger.set_value("award.date", "2027-01-05", "update", reason="The buyer moved the award again.")  # later, in the chat
    made = _dates(ledger)[1]
    assert [(m.kind, m.ref, m.now, m.conflict) for m in made] == [("value", "award.date", "2027-01-05", "")]  # no stale choice
    assert made[0].now == "2027-01-05" and "2027-01-05" in made[0].label


def test_a_choice_reads_as_the_value_it_set(tmp_path):
    ledger, c = _award_conflict(tmp_path, keep=True)
    state = ledger.state()
    kept = [f for f in S.section_facts(S.DATES, state.facts) if f["fact_id"] == "f_a"]  # a section whose fact kept its value
    made = S.changes(state, kept)
    assert [(m.kind, m.ref, m.now) for m in made] == [("conflict", c["id"], "2027-01-08")]
    assert made[0].label.endswith("chose 2027-01-08")  # the value, not "The document's value stands: ..."


def test_a_choice_that_marks_a_statement_reads_as_what_it_did_not_as_the_statement(tmp_path):
    f = fact("f_n", "D", "Proposals are due 2026-11-20 at 2 PM MT.", [cite("p3.1", 3, "Proposals are due 2026-11-20.")])
    ledger = ledger_of(tmp_path, [f])
    quote = "Proposals are due 2026-11-20 at 2 PM MT."  # a conflict about one statement quotes it in every option
    c = ledger.raise_conflict("May depend on a changed value", "d", ["f_n"], options=[
        {"label": "Still correct", "text": quote, "changes": []},
        {"label": "Mark for review", "text": quote, "changes": [{"op": "edit", "fact_id": "f_n", "fields": {"flags": ["unclear"]}}]}])
    ledger.resolve(c["id"], option=1)
    [made] = _dates(ledger)[1]
    assert made.now.startswith("Mark for review: ") and "2026-11-20" not in made.now
    assert "2026-11-20" not in " ".join(made.sources())  # a row stating the date cannot pass on this choice
