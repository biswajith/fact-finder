"""Units and votes become facts (extract/facts.py), seen through the whole pipeline on a small scripted document."""

from kit import LABELS, RFP, ids_of, run, scripted, tag_pages  # noqa: F401

from fact_extractor.eval import stability
from fact_extractor.extract import VERSION, facts
from fact_extractor.extract.label import Voted
from fact_extractor.llm import CallFailed
from fact_extractor.text import modal_flags

from conftest import ScriptedClient, task_name


async def test_facts_are_units(doc):
    client = scripted()
    res = await run(doc, client, run_id="r1")
    by_unit = {f["citations"][0]["id"]: f for f in res.facts if f["category"] != "Q"}
    assert set(by_unit) == set(LABELS) - {"p2.t1r1"}  # every coded unit is one fact; the continuation is not

    due = by_unit["p1.3"]
    assert due["text"] == "Proposals due: 2027-03-03 17:00 Eastern" and due["text_from"] == "model"
    assert due["source_text"] == "Proposals are due March 3, 2027 at 5:00 PM Eastern."
    assert due["status"] == "conflict" and due["conflicts"]  # shares a unit with the Q fact
    # A statement with a number the unit lacks is dropped: the fact shows the RFP's words.
    users = by_unit["p2.1"]
    assert users["text"] == "The system shall support 500 concurrent users." and users["text_from"] == "rfp"
    # A continuation joins the coded unit before it: one fact, both units cited.
    assert [c["id"] for c in by_unit["p2.3"]["citations"]] == ["p2.3", "p2.t1r1"]
    # mandatory comes from the unit's wording, the other flags from the votes.
    assert by_unit["p2.2"]["flags"] == ["mandatory", "risk"] and by_unit["p2.3"]["flags"] == ["mandatory", "post-award"]
    assert by_unit["p1.1"]["flags"] == []
    assert by_unit["p3.2"]["category"] == "X" and by_unit["p3.2"]["also"] == "D"
    assert all(f["agreement"] == "3/3" for f in by_unit.values())
    assert all(f["origin"] == "LABEL" and "source_call" not in f for f in by_unit.values())

    qs = [f for f in res.facts if f["category"] == "Q"]
    assert len(qs) == 1 and [c["id"] for c in qs[0]["citations"]] == ["p1.3", "p3.2"] and qs[0]["origin"] == "CHECK"

    r = res.report
    assert r["pipeline"] == VERSION == "x-10" and r["facts_votes_split"] == 0 and r["units_continuing"] == 1
    # The cache hit rate counts the calls after the first one, and every call sends the document.
    later = r["calls"][1:]
    hit = sum(c["usage"]["cached_tokens"] for c in later) / sum(c["usage"]["input_tokens"] for c in later)
    assert r["cache_hit_calls_2_to_n"] == round(hit, 3)
    assert len(res.labels) == len(doc.anchors)
    # One round on one cached prefix: three label votes, one statement pass, one check, one cross-reference call.
    assert {(q.system, q.document) for q in client.requests} == {(RFP.system(), doc.text)}
    assert sorted(task_name(q) for q in client.requests) == ["CHECK", "LABEL", "LABEL", "LABEL", "STATE", "XREF"]
    assert {c["kind"] for c in r["calls"]} == {"label", "state", "check", "xref"}  # no GROUP, no BRIEF
    assert "summaries" not in r and "groups" not in r


async def test_a_fact_carries_the_key_and_value_its_votes_settled_on(doc):
    def handler(req):
        if task_name(req) != "LABEL":
            return "END|0\n"
        return "\n".join(f"{i}|D||proposal.due=2027-03-03" if i == "p1.3" else f"{i}|-" for i in ids_of(req)) + "\nEND|1\n"

    client = ScriptedClient(handler)
    res = await run(doc, client)
    (f,) = [f for f in res.facts if f["category"] == "D"]
    assert (f["key"], f["value"], f["key_votes"]) == ("proposal.due", "2027-03-03", ["proposal.due"] * 3)
    assert f["playbook"] == "rfp" and f["deal_id"] == "d" and f["doc_id"] == "rfp-001"


async def test_a_fact_names_what_its_units_name(doc):
    def handler(req):
        if task_name(req) != "LABEL":
            return "END|0\n"
        lines = {"p2.t1r1": "p2.t1r1|=|||Acme Inc.", "p2.t1r2": "p2.t1r2|R|||Jane Roe; Help Desk; jane roe",
                 "p1.1": "p1.1|-|||Nobody"}
        return "\n".join(lines.get(i, f"{i}|-") for i in ids_of(req)) + "\nEND|1\n"

    res = await run(doc, ScriptedClient(handler))
    (f,) = [f for f in res.facts if f["category"] == "R"]
    assert f["mentions"] == ["Jane Roe", "Help Desk"]
    rows = {r["id"]: r for r in res.labels}
    assert rows["p2.t1r2"]["mentions"] == ["Jane Roe", "Help Desk"] and "mentions" not in rows["p1.1"]


async def test_fact_ids_do_not_depend_on_code_or_wording(doc):
    a = await run(doc, scripted())
    other = dict(LABELS, **{"p1.2": "R", "p3.1": "R"})
    b = await run(doc, scripted(other, {}))
    assert {f["fact_id"] for f in a.facts} == {f["fact_id"] for f in b.facts}
    d = stability.diff(a.facts, b.facts)
    assert d["recoded"] == ["p1.2: S -> R", "p3.1: S -> R"] and d["added"] == d["removed"] == 0


async def test_a_failed_call_costs_one_vote_not_the_run(doc):
    state = {"n": 0}

    def handler(req):
        kind = task_name(req)
        if kind == "LABEL":
            state["n"] += 1
            if state["n"] <= 2:  # the first label call fails, and so does its one retry
                return CallFailed("boom")
            ids = ids_of(req)
            return "\n".join(f"{i}|{LABELS.get(i, '-')}" for i in ids) + "\nEND|1\n"
        return "END|0\n"

    res = await run(doc, ScriptedClient(handler))
    assert len(res.report["failed_calls"]) == 1
    labelled = [f for f in res.facts if f["category"] != "Q"]
    assert len(labelled) == len(LABELS) - 1 and all(f["agreement"] == "2/3" for f in labelled)


def voted(label):
    return Voted(label, None, [], [label] * 3)


def group_of(*labels, units=None):
    units = units or [f"u{n}" for n in range(len(labels))]
    got = facts.group({u: voted(label) for u, label in zip(units, labels)}, units, RFP)
    return [(g.main, g.ids) for g in got]


def test_a_continuation_attaches_to_the_coded_unit_at_most_three_units_back():
    assert group_of("R", "=", "=", "=") == [("u0", ["u0", "u1", "u2", "u3"])]
    assert group_of("R", "=", "=", "=", "=") == [("u0", ["u0", "u1", "u2", "u3", "u4"])]  # a run of continuations stays attached
    assert group_of("R", "-", "-", "=") == [("u0", ["u0", "u3"])]  # nothing in between is still within reach
    assert group_of("R", "-", "-", "-", "=") == [("u0", ["u0"])]
    assert group_of("=", "R", "=") == [("u1", ["u1", "u2"])]  # a continuation with nothing before it is no fact
    assert group_of("R", "=", "-", "-", "-", "=") == [("u0", ["u0", "u1"])]  # a continuation four units after the last attached one does not
    assert group_of("R", "-", "=", "-", "=") == [("u0", ["u0", "u2", "u4"])]  # each attached unit moves the reach on


def test_a_picture_unit_is_never_a_fact_and_nothing_after_it_continues_the_fact_before_it():
    units = ["p4.1", "p4.f1", "p4.f1.1", "p4.f1.2"]
    assert group_of("R", "R", "=", "R", units=units) == [("p4.1", ["p4.1"]), ("p4.f1.2", ["p4.f1.2"])]


def test_a_unit_nobody_answered_is_not_a_fact():
    assert group_of("?", "R") == [("u1", ["u1"])]


def test_modal_flags_come_from_the_wording():
    assert modal_flags("R", "The vendor shall provide support.") == ["mandatory"]
    assert modal_flags("R", "Vendors should describe their approach.") == ["desirable"]
    assert modal_flags("R", "Vendors should and must comply.") == ["mandatory"]
    assert modal_flags("R", "Describe the approach.") == []
    assert modal_flags("B", "The City must replace its system.") == []  # not about the bidder


async def test_modal_flags_are_read_from_the_main_unit_only():
    from fact_extractor.read import Page, Paragraph

    two = tag_pages("m", [Page(1, "1", [Paragraph.of("Describe the approach."), Paragraph.of("The vendor must also attach a plan."),
                                         Paragraph.of("Vendors must comply."), Paragraph.of("Vendors should add a plan.")])])
    ids = list(two.anchors)
    labels = {ids[0]: "R", ids[1]: "=", ids[2]: "R", ids[3]: "="}
    res = await run(two, scripted(labels, {}, check="END|0\n"))
    by_unit = {f["citations"][0]["id"]: f for f in res.facts}
    assert by_unit[ids[0]]["flags"] == []  # the continuation's "must" does not make the fact mandatory
    assert by_unit[ids[2]]["flags"] == ["mandatory"]  # nor does its "should" take it away


async def test_units_of_two_documents_with_the_same_ids_do_not_share_a_conflict(doc):
    res = await run(doc, scripted())
    plain = [r for r in res.facts if r["category"] != "Q"]
    q = {"category": "Q", "fact_id": "q1", "doc_id": "other", "citations": [{"doc_id": "other", "id": plain[0]["citations"][0]["id"]}]}
    records = [dict(r, conflicts=[]) for r in plain] + [q]
    for r in records:
        r["status"] = "valid"
    facts.mark_conflicts(records)
    assert all(r["conflicts"] == [] for r in records if r["category"] != "Q")
    q["citations"][0]["doc_id"] = doc.doc_id
    facts.mark_conflicts(records)
    assert records[0]["conflicts"] == ["q1"] and records[0]["status"] == "conflict"


async def test_a_fact_that_shares_a_unit_with_a_q_fact_is_in_conflict_unless_it_needs_review(doc):
    res = await run(doc, scripted(check="Q|Due 2027-03-03 vs 2027-03-05|p1.3,p3.2|\nEND|1\n"))
    (q,) = [f for f in res.facts if f["category"] == "Q"]
    sharing = [f for f in res.facts if f["category"] != "Q" and f["conflicts"]]
    assert {f["citations"][0]["id"] for f in sharing} == {"p1.3", "p3.2"}
    assert all(f["status"] == "conflict" and f["conflicts"] == [q["fact_id"]] for f in sharing)
    assert q["status"] == "valid"
    # a Q line whose figures are not in the units it cites is marked for review
    bad = await run(doc, scripted(check="Q|Due 2031-01-01 vs 2027-03-05|p1.3,p3.2|\nEND|1\n"))
    (q2,) = [f for f in bad.facts if f["category"] == "Q"]
    assert q2["status"] == "needs_review" and "2031-01-01" in q2["problems"][0]


async def test_a_contradiction_with_sides_stores_them_and_cites_every_unit_of_every_side(doc):
    res = await run(doc, scripted(check="Q|The due date differs|Due March 3, 2027|p1.3|Due March 5, 2027|p3.2,p3.1|\nEND|1\n"))
    (q,) = [f for f in res.facts if f["category"] == "Q"]
    assert q["sides"] == [{"text": "Due March 3, 2027", "ids": ["p1.3"]}, {"text": "Due March 5, 2027", "ids": ["p3.2", "p3.1"]}]
    assert [c["id"] for c in q["citations"]] == ["p1.3", "p3.2", "p3.1"] and q["status"] == "valid"
    (older,) = [f for f in (await run(doc, scripted())).facts if f["category"] == "Q"]
    assert "sides" not in older  # an answer in the older shape has none


def test_an_example_is_its_own_fact_with_no_key_value_or_modal_flags():
    from fact_extractor.extract.state import Parsed
    from fact_extractor.read import Page, Paragraph

    doc = tag_pages("ex", [Page(1, "1", [Paragraph.of("Bidders must quote prices in euros."),
                                         Paragraph.of("For instance, a bidder must write 1,250.00 EUR for one licence.")])])
    rule, sample = list(doc.anchors)
    voted = {rule: Voted("R", None, [], ["R"] * 3, key="pricing.currency", value="EUR"),
             sample: Voted("R", None, ["example"], ["R"] * 3, key="licence.price", value="1,250.00 EUR",
                           key_votes=["licence.price"] * 3)}
    groups = facts.group(voted, [rule, sample], RFP)
    assert [(g.main, g.ids) for g in groups] == [(rule, [rule]), (sample, [sample])]  # coded, so never a continuation
    got = {r.citations[0]["id"]: r.to_json() for r in facts.label_records(groups, doc, Parsed({}, {}), deal_id="d", run_id="r", pb=RFP)}
    assert got[rule]["flags"] == ["mandatory"] and got[rule]["value"] == "EUR"
    assert got[sample]["flags"] == ["example"]  # its "must" makes it no rule
    assert (got[sample]["key"], got[sample]["value"], got[sample]["key_votes"]) == ("", "", [])


def test_the_buyer_playbooks_offer_the_example_flag_and_the_call_and_notes_playbooks_do_not():
    from fact_extractor.playbooks import load as load_playbook

    offered = {name: "example" in load_playbook(name).flags for name in (
        "rfp", "reissued-rfp", "fill-in-template", "change-addendum", "qa-addendum", "call-transcript", "deal-notes")}
    assert [n for n, yes in offered.items() if yes] == ["rfp", "reissued-rfp", "fill-in-template", "change-addendum", "qa-addendum"]
    assert "example: the unit is a worked example" in load_playbook("rfp").system()
