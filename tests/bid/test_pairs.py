"""The pair listing, the pair check and what its answers do (bid/pairs.py), and a bid settled with them."""

import json

from bidkit import fact, new_bid
from conftest import ScriptedClient

from fact_extractor.bid import keys as K
from fact_extractor.bid import pairs as P
from fact_extractor.bid import process
from fact_extractor.bid.build import build
from fact_extractor.bid.conflicts import conflict_json
from fact_extractor.bid.manifest import BidDocument
from fact_extractor.domain.ids import conflict_id, pair_id
from fact_extractor.ledger import Ledger
from fact_extractor.llm import DecisionCall, Predicted
from fact_extractor.store import write_json


class FakeChecker:
    """Stands in for the Decisions client: the probability is the first of `by_text` whose key is in the existing fact's
    text (0.05 otherwise); it records every request as (the new text, the existing facts' IDs, whether it asked the
    second question)."""

    def __init__(self, by_text=None, fail=None, facts=()):
        self.by_text, self.fail, self.calls = by_text or {}, fail, []
        self.ids = {f["text"]: f["fact_id"] for f in facts}

    async def predicates(self, inputs, questions):
        existing = [q.split("EXISTING: ", 1)[1].split("\n", 1)[0] for q in questions.values()]
        self.calls.append((inputs[0].removeprefix("NEW: "), [self.ids.get(e, e) for e in existing],
                           all(q.startswith(P.DEPENDS.split("{existing}")[0]) for q in questions.values())))
        if self.fail:
            raise self.fail
        probs = {k: next((p for key, p in self.by_text.items() if key in e), 0.05) for (k, _), e in zip(questions.items(), existing)}
        return Predicted(probs, DecisionCall("fake", 0.0))


def listed(facts):
    return [p.to_json() for p in P.pairs(facts)]


def standing(facts, order=("RFP", "ADD2"), precedence=None):
    return P.Standing(facts, order, precedence)


def due_date_facts():
    """Addendum 2 moves the due date from June 10 to June 24."""
    return [
        fact(1, "RFP", "p1.1", "Proposals due: June 10, 2:00 pm", flags=["replaced"], replaced_by="f_ADD2_p1.4"),
        fact(1, "RFP", "p1.2", "Proposals received after June 10 will not be opened", "X"),
        fact(1, "RFP", "p1.3", "Deliver one signed original by June 10", "S"),
        fact(1, "RFP", "p1.4", "Questions are due ten days before the proposal due date"),
        fact(1, "RFP", "p1.5", "Optional site visit: June 10, 10:00 am"),
        fact(1, "RFP", "p1.6", "Insurance of 1 million is required", "R"),
        fact(2, "ADD2", "p1.4", "Proposals due: June 24, 2:00 pm"),
    ]


def test_pairs_list_the_facts_that_hold_the_old_value_and_the_ones_that_may_depend_on_it():
    facts = due_date_facts()
    got = listed(facts)
    assert {(p["reason"], p["old"]) for p in got} == {
        ("old value", "f_RFP_p1.2"), ("old value", "f_RFP_p1.3"), ("old value", "f_RFP_p1.5"), ("depends", "f_RFP_p1.4"),
    }
    assert all(p["new"] == "f_ADD2_p1.4" and p["replaced"] == "f_RFP_p1.1" for p in got)
    assert len({p["id"] for p in got}) == 4 and listed(facts) == got  # stable, each once


def keyed(facts, by_id):
    """`facts` with a key and a value given to some of them: `by_id` maps a fact ID to (key, value)."""
    for f in facts:
        if f["fact_id"] in by_id:
            f["key"], f["value"] = by_id[f["fact_id"]]
    return facts


def keyed_due_date_facts():
    """The due-date facts as the model's label would key them: the due dates and the sentence that restates one carry
    one key; the site visit has its own."""
    due = "proposal.due"
    return keyed(due_date_facts(), {"f_RFP_p1.1": (due, "June 10"), "f_RFP_p1.2": (due, "June 10"),
                                    "f_ADD2_p1.4": (due, "June 24"), "f_RFP_p1.5": ("site.visit", "June 10")})


async def test_the_due_date_example():
    facts = due_date_facts()
    got = P.pairs(facts)
    checker = FakeChecker({"after June 10": 0.95, "signed original": 0.9, "site visit": 0.1, "Questions are due": 0.92}, facts=facts)
    answers = await P.check_pairs(got, facts, checker, stored={})
    asked = {(tuple(ids), depends) for _, ids, depends in checker.calls}
    assert asked == {(("f_RFP_p1.2", "f_RFP_p1.3", "f_RFP_p1.5"), False), (("f_RFP_p1.4",), True)}  # batched by new fact
    depends_new = next(n for n, _, depends in checker.calls if depends)
    assert "June 24" in depends_new and "this replaces: Proposals due: June 10" in depends_new
    assert all(a["skipped"] == "" and a["at"] for a in answers.values())
    conflicts = [conflict_json(c) for c in P.settle(got, answers, standing(facts))]
    by_fact = {c["fact_ids"][0]: c for c in conflicts}
    assert set(by_fact) == {"f_RFP_p1.2", "f_RFP_p1.3", "f_RFP_p1.4"}  # the site visit, answered 0.1, is untouched
    x = by_fact["f_RFP_p1.2"]
    assert (x["reason"], x["kind"], x["status"], x["doc_id"], x["closed_by"]) == ("old value elsewhere", "document", "open", "ADD2", "")
    assert x["id"] == conflict_id(x["fact_ids"], "old value elsewhere")
    assert x["options"][0]["label"] == "Update to June 24"
    assert x["options"][0]["changes"] == [{"op": "edit", "fact_id": "f_RFP_p1.2", "fields": {"text": "Proposals received after June 24 will not be opened"}}]
    assert x["options"][1]["changes"][0]["add_flag"] == "replaced"
    assert by_fact["f_RFP_p1.3"]["options"][0]["changes"][0]["fields"]["text"] == "Deliver one signed original by June 24"
    d = by_fact["f_RFP_p1.4"]
    assert d["reason"] == "depends on changed value" and [o["label"] for o in d["options"]] == ["Still correct", "Mark for review"]
    assert d["options"][1]["changes"][0]["add_flag"] == "unclear" and d["options"][0]["changes"] == []
    assert all(f["text"] == o["text"] for f, o in zip(due_date_facts(), facts))  # no fact's text was changed


def test_when_the_changed_value_is_not_a_single_value_the_option_marks_it_replaced():
    facts = [
        fact(1, "RFP", "p1.1", "Proposals due June 10, 2:00 pm", flags=["replaced"], replaced_by="f_ADD2_p1.4"),
        fact(1, "RFP", "p1.2", "Deliver the proposal by June 10"),
        fact(2, "ADD2", "p1.4", "Proposals due June 24, 4:00 pm"),
    ]
    got = P.pairs(facts)
    c = conflict_json(P.settle(got, {p.id: {"probability": 0.9, "skipped": ""} for p in got}, standing(facts))[0])
    assert [o["label"] for o in c["options"]] == ["Mark it replaced", "Keep it as it is"]


def test_the_review_band_only_marks_the_fact_that_may_be_out_of_date():
    facts = due_date_facts()
    got = P.pairs(facts)
    answers = {p.id: {"probability": 0.6 if p.old == "f_RFP_p1.5" else 0.3, "at": "x", "skipped": ""} for p in got}
    assert P.settle(got, answers, standing(facts)) == []
    stale = {f["fact_id"]: f["stale"] for f in facts if f["stale"]}
    assert stale == {"f_RFP_p1.5": "may conflict with f_ADD2_p1.4"} and P.REVIEW_BAND == 0.5
    edge = {p.id: {"probability": 0.7, "skipped": ""} for p in got}
    assert len(P.settle(got, edge, standing(due_date_facts()))) == 4  # at the threshold the ladder decides


async def test_a_skipped_check_is_recorded_and_asked_again():
    facts = due_date_facts()
    got = P.pairs(facts)
    none = await P.check_pairs(got, facts, None, stored={})
    assert {a["skipped"] for a in none.values()} == {"no checker"} and set(none) == {p.id for p in got}
    assert P.settle(got, none, standing(facts)) == []
    down = await P.check_pairs(got, facts, FakeChecker(fail=RuntimeError("down")), stored=none)
    assert all("RuntimeError: down" in a["skipped"] for a in down.values())
    ok = FakeChecker({"after June 10": 0.95})
    answered = await P.check_pairs(got, facts, ok, stored=down)
    assert all(a["skipped"] == "" for a in answered.values()) and ok.calls
    again = FakeChecker()
    assert await P.check_pairs(got, facts, again, stored=answered) == answered and again.calls == []  # never asked twice


def test_levels_that_differ_are_a_levels_disagree_conflict():
    facts = [
        fact(1, "RFP", "p1.1", "Proposals due June 10, 2:00 pm", flags=["replaced"], replaced_by="f_ADD2_p1.4"),
        fact(3, "NOTES", "p1.1", "They told us proposals are due June 10", level=4),
        fact(2, "ADD2", "p1.4", "Proposals due June 24, 2:00 pm"),
    ]
    got = P.pairs(facts)
    [c] = [conflict_json(c) for c in P.settle(got, {p.id: {"probability": 0.9, "skipped": ""} for p in got}, standing(facts, ("RFP", "ADD2", "NOTES")))]
    assert c["reason"] == "levels disagree" and c["options"][-1]["question"] is True
    assert c["options"][1]["changes"][0]["fact_id"] == "f_ADD2_p1.4"  # relying on the note would mark the buyer's fact replaced


# --- the bid ----------------------------------------------------------------------------------------


def make_bid(tmp_path, keyed=False):
    """A bid of an RFP and Addendum 2 whose stored results hold the due-date facts, the addendum replacing the due date.
    With `keyed`, the due-date facts carry the key and value the model's label would give them."""
    bid = new_bid(tmp_path)
    rows = [(1, "RFP", "rfp", "2026-05-01", None), (2, "ADD2", "change-addendum", "2026-06-01", 2)]
    m = bid.manifest()
    m.documents = [BidDocument(no, doc, f"{no}_{doc}.pdf", f"{doc}.pdf", f"sha{no}", playbook=pb, issue_date=date, issue_number=n,
                               confirmed=True, result="res1", status="extracted") for no, doc, pb, date, n in rows]
    bid.save(m)
    for no, doc, *_ in rows:
        mine = [dict(f) for f in (keyed_due_date_facts() if keyed else due_date_facts()) if f["doc_id"] == doc]
        for f in mine:
            for k in ("doc_no", "level", "flags", "replaced_by", "stale", "relations"):
                f.pop(k)
        paths = bid.layout.result(doc, "res1")
        write_json(paths.facts, mine)
        write_json(paths.units, [{"id": c["id"], "kind": "sentence", "text": f["text"]} for f in mine for c in f["citations"]])
        if doc == "ADD2":
            write_json(paths.relations, {"units": [{"unit": "p1.4", "kind": "REPLACES", "targets": [{"doc_id": "RFP", "unit": "p1.1"}]}]})
    return bid


async def test_settle_stores_the_answers_and_build_applies_them_without_a_model(tmp_path):
    bid = make_bid(tmp_path)
    plain = build(bid)
    assert {f["fact_id"]: f["flags"] for f in plain}["f_RFP_p1.1"] == ["replaced"] and json.loads(bid.paths.conflicts.read_text()) == []
    client = ScriptedClient(lambda r: "END|0")
    checker = FakeChecker({"after June 10": 0.95, "Questions are due": 0.92, "site visit": 0.1, "signed original": 0.6})
    steps = []
    facts = await process.settle(bid, client, checker, say=lambda e: steps.append((e.step, e.status)))
    assert client.requests == [] and ("group", "done") in steps and ("pairs", "done") in steps
    stored = json.loads(bid.paths.pairs.read_text())
    assert len(stored) == 4 and all(set(a) == {"probability", "at", "skipped", "prompt"} for a in stored.values())
    assert {a["prompt"] for a in stored.values()} == {P.pair_prompt(False), P.pair_prompt(True)}
    assert json.loads(bid.paths.groups.read_text())["categories"] == {}
    conflicts = json.loads(bid.paths.conflicts.read_text())
    assert {(c["reason"], c["fact_ids"][0]) for c in conflicts} == {("old value elsewhere", "f_RFP_p1.2"), ("depends on changed value", "f_RFP_p1.4")}
    assert {f["fact_id"]: f["stale"] for f in facts}["f_RFP_p1.3"] == "may conflict with f_ADD2_p1.4"
    asked = len(checker.calls)
    assert build(bid) == facts  # deterministic, and no checker needed
    await process.settle(bid, client, checker)
    assert len(checker.calls) == asked  # nothing asked twice


async def test_settle_without_a_checker_records_every_pair_as_skipped_and_builds(tmp_path):
    bid = make_bid(tmp_path)
    facts = await process.settle(bid, None, None)
    stored = json.loads(bid.paths.pairs.read_text())
    assert len(stored) == 4 and {a["skipped"] for a in stored.values()} == {"no checker"}
    assert json.loads(bid.paths.conflicts.read_text()) == [] and len(facts) == 7
    checker = FakeChecker({"after June 10": 0.95})
    await process.settle(bid, None, checker)  # the skipped pairs are asked again
    assert len(checker.calls) == 2


def test_the_bid_run_command_settles(tmp_path, monkeypatch):
    import fact_extractor.cli as cli

    bid = make_bid(tmp_path)
    monkeypatch.setattr(cli, "load_env", lambda: None)  # a developer's .env must not give the test a key
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert cli.main(["bid", "run", bid.bid_id, "--store", str(tmp_path)]) == 0
    assert len(json.loads(bid.paths.pairs.read_text())) == 4


async def test_rejecting_the_replaces_relation_drops_the_old_value_elsewhere_conflicts_and_undo_brings_them_back(tmp_path):
    bid = make_bid(tmp_path)
    checker = FakeChecker({"after June 10": 0.95, "Questions are due": 0.92, "site visit": 0.1, "signed original": 0.6})
    await process.settle(bid, ScriptedClient(lambda r: "END|0"), checker)
    ws = Ledger(bid)

    def open_elsewhere():
        return [c for c in ws.state().conflicts if c.get("reason") == "old value elsewhere" and c["status"] == "open"]

    old = ws.state().get("f_RFP_p1.1")
    assert "replaced" in old["flags"] and len(open_elsewhere()) == 1
    entry = ws.reject_relation(old["relations"][0]["id"])
    assert "replaced" not in ws.state().get("f_RFP_p1.1")["flags"]
    assert open_elsewhere() == []  # nothing changed the date any more
    assert ws.state().conflicts == []
    ws.undo(entry["id"])
    assert "replaced" in ws.state().get("f_RFP_p1.1")["flags"] and len(open_elsewhere()) == 1


# --- a pair the keys settle is not asked about ----------------------------------------------------------------


def old_value_pairs(facts):
    return {p.old for p in P.pairs(facts) if p.reason == "old value"}


def test_two_facts_with_the_same_key_and_a_value_are_settled_by_key():
    a, b = keyed([fact(1, "RFP", "a", "x"), fact(2, "ADD", "b", "y")], {"f_RFP_a": ("due", "June 10"), "f_ADD_b": ("due", "June 24")})
    assert P.settled_by_key(a, b)
    b["key"] = "visit"
    assert not P.settled_by_key(a, b)  # keys that differ: the model decides
    b["key"], b["value"] = "due", ""
    assert not P.settled_by_key(a, b)  # no value to compare
    b["value"] = "June 24"
    assert not P.settled_by_key(a, fact(2, "ADD", "c", "z"))  # one side without a key
    b["flags"] = ["replaced"]
    assert not P.settled_by_key(a, b)  # a replaced fact gives no claim in `keys.values`


def test_an_old_value_pair_between_facts_of_one_key_is_not_listed_and_the_others_are_kept():
    got = {(p.reason, p.old) for p in P.pairs(keyed_due_date_facts())}
    assert got == {("old value", "f_RFP_p1.3"), ("old value", "f_RFP_p1.5"), ("depends", "f_RFP_p1.4")}  # p1.2 shares the key


def test_a_fact_without_a_key_or_with_another_key_keeps_its_pair():
    plain = keyed(due_date_facts(), {"f_ADD2_p1.4": ("proposal.due", "June 24")})  # only the replacement carries a key
    assert len(P.pairs(plain)) == 4
    other = keyed(due_date_facts(), {"f_ADD2_p1.4": ("proposal.due", "June 24"), "f_RFP_p1.2": ("received.after", "June 10")})
    assert len(P.pairs(other)) == 4


def test_a_depends_pair_is_kept_even_when_both_facts_carry_the_same_key():
    facts = keyed(due_date_facts(), {"f_ADD2_p1.4": ("proposal.due", "June 24"), "f_RFP_p1.4": ("proposal.due", "ten days before")})
    assert ("depends", "f_RFP_p1.4") in {(p.reason, p.old) for p in P.pairs(facts)}


def test_a_related_pair_between_facts_of_one_key_is_not_listed():
    def group(f):
        return {**f, "group_id": "g1", "group_title": "Related statements"}

    a, b = (group(fact(1, "RFP", "a", "Proposals due June 10")), group(fact(2, "ADD", "b", "Proposals due June 24")))
    assert [p.reason for p in P.pairs([a, b])] == ["related"]
    keyed([a, b], {"f_RFP_a": ("proposal.due", "June 10"), "f_ADD_b": ("proposal.due", "June 24")})
    assert P.pairs([a, b]) == []


def test_an_example_is_never_paired():
    def group(f):
        return {**f, "group_id": "g1", "group_title": "Related statements"}

    facts = due_date_facts()
    facts[2]["flags"] = ["example"]  # "Deliver one signed original by June 10" as a worked example: holds the old value
    assert "f_RFP_p1.3" not in {i for p in listed(facts) for i in (p["old"], p["new"])}
    assert len(listed(facts)) == 3
    facts[-1]["flags"] = ["example"]  # the replacement itself is an example: no pair at all
    assert listed(facts) == []
    a, b = group(fact(1, "RFP", "a", "Proposals due June 10")), group(fact(2, "ADD", "b", "For example, due June 24", flags=["example"]))
    assert P.pairs([a, b]) == []  # nor a related pair


def test_the_old_value_a_key_path_still_shows_is_not_lost_when_its_pair_is_dropped():
    """The replaced fact gives no claim; the fact still stating its value and the replacement are two claims of one key,
    and `keys.values` shows the disagreement: a conflict between the buyer's documents, or an other value."""
    facts = keyed_due_date_facts()
    assert "f_RFP_p1.2" not in old_value_pairs(facts)
    [value] = [v for v in K.values(facts) if v["key"] == "proposal.due"]
    assert value["status"] == "needs_review" and set(value["fact_ids"]) | {i for o in value["other"] for i in o["fact_ids"]} == {
        "f_RFP_p1.2", "f_ADD2_p1.4"}  # the replaced p1.1 is no claim
    [c] = K.key_conflicts(K.values(facts))
    assert set(c.fact_ids) == {"f_RFP_p1.2", "f_ADD2_p1.4"}
    notes = [{**f, "level": 4} if f["fact_id"] == "f_RFP_p1.2" else f for f in facts]  # a weaker source still holding it
    [value] = [v for v in K.values(notes) if v["key"] == "proposal.due"]
    assert value["value"] == "June 24" and value["status"] == "auto_resolved"
    assert [(o["value"], o["fact_ids"], o["why"]) for o in value["other"]] == [("June 10", ["f_RFP_p1.2"], "outranked")]


async def test_a_stored_answer_for_a_pair_no_longer_listed_is_ignored():
    facts = keyed_due_date_facts()
    dropped = pair_id("f_RFP_p1.2", "f_ADD2_p1.4", "old value")
    found = P.pairs(facts)
    assert dropped not in {p.id for p in found}
    stored = {dropped: {"probability": 0.95, "at": "x", "skipped": ""}}
    checker = FakeChecker({"after June 10": 0.95}, facts=facts)
    answers = await P.check_pairs(found, facts, checker, stored=stored)
    assert answers[dropped] == stored[dropped] and "f_RFP_p1.2" not in {i for _, ids, _ in checker.calls for i in ids}
    assert all(c.reason != "old value elsewhere" or c.fact_ids[0] != "f_RFP_p1.2" for c in P.settle(found, answers, standing(facts)))


async def test_a_disagreement_of_one_key_gives_one_conflict_in_the_build(tmp_path):
    bid = make_bid(tmp_path, keyed=True)
    stale = pair_id("f_RFP_p1.2", "f_ADD2_p1.4", "old value")  # what an earlier build asked, now settled by key
    write_json(bid.paths.pairs, {stale: {"probability": 0.97, "at": "x", "skipped": ""}})
    facts = await process.settle(bid, ScriptedClient(lambda r: "END|0"), FakeChecker({"Questions are due": 0.92, "after June 10": 0.97}))
    conflicts = json.loads(bid.paths.conflicts.read_text())
    mine = [c for c in conflicts if set(c["fact_ids"]) == {"f_RFP_p1.2", "f_ADD2_p1.4"}]
    assert [(c["origin"], c["status"]) for c in mine] == [("key", "open")]
    assert sorted((c["origin"], c["reason"]) for c in conflicts) == [("key", "key proposal.due"), ("pair", "depends on changed value")]
    assert len(json.loads(bid.paths.pairs.read_text())) == 4  # the stale answer is kept, the three listed pairs are added
    assert len(facts) == 7 and build(bid) == facts
