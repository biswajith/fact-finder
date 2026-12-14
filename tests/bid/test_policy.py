"""POLICY (bid/policy.py): the buyer's terms and our plans against the company's rules."""

from bidkit import FAST, fact
from conftest import ScriptedClient, task_name

from fact_extractor.bid import policy as P
from fact_extractor.company.rules import Rule
from fact_extractor.llm import CallFailed


def rule(n: int, words: str = "Prices stay valid for at most a set period.", *, on: bool = True) -> Rule:
    return Rule(f"r{n}", f"Rule {n}", words, "VP", False, on, "")


TERM = fact(1, "RFP", "p1.1", "Prices must hold for a long period.", cat="C")
GATE = fact(1, "RFP", "p1.2", "Bidders must hold a licence.", cat="G")
ALSO = {**fact(1, "RFP", "p1.3", "Payment is made late.", cat="D"), "also": "C"}
DATE = fact(1, "RFP", "p1.4", "Proposals are due on a set day.", cat="D")
SAID = fact(2, "CALL", "t1", "We can wait for payment.", cat="C", level=2)
PLAN = fact(3, "N", "n1", "We will give a long warranty.", cat="ACTION", level=4)
OURS = fact(2, "CALL", "t2", "We will extend the price validity.", cat="S", level=3)
FACTS = [TERM, GATE, ALSO, DATE, SAID, PLAN, OURS]


def answering(lines: str, seen: list[str] | None = None, join: str | CallFailed = "END|0\n", joins: list[str] | None = None):
    def handler(req):
        if task_name(req) == "POLICY-JOIN":
            if joins is not None:
                joins.append(req.task)
            return join
        if not task_name(req).startswith("POLICY"):
            return "END|0\n"
        if seen is not None:
            seen.append(req.task)
        return lines
    return handler


def test_statements_are_the_buyers_terms_and_our_plans_and_nothing_else():
    q = fact(1, "RFP", "p1.5", "A term nobody found.", cat="Q")
    gone = {**fact(1, "RFP", "p1.6", "A term replaced.", cat="C"), "flags": ["replaced"]}
    sample = {**fact(1, "RFP", "p1.7", "For example, ninety days.", cat="C"), "flags": ["example"]}
    ours_d = fact(3, "N", "n2", "We will meet on a set day.", cat="D", level=3)
    got = [f["fact_id"] for f in P.statements([*FACTS, q, gone, sample, ours_d])]
    assert got == [f["fact_id"] for f in (TERM, GATE, ALSO, SAID, PLAN, OURS, ours_d)]


def test_the_task_names_rules_c_n_and_statements_s_n_with_their_side_and_source():
    task = P.policy_task([rule(1, "A | bar"), rule(2)], [TERM, PLAN])
    assert "C1|Rule 1|A / bar" in task and "C2|Rule 2|Prices stay" in task
    assert "S1|buyer|d1 p.1|Prices must hold" in task and "S2|ours|d3 p.1|We will give" in task


def test_the_answer_is_read_as_commitments_with_statement_and_rule_numbers_and_what_is_asked_and_offered():
    answer = ("S2,S1|C1|prices valid for 180 days|prices valid for 45 days\n"
              "S3|C2|a long warranty|a warranty of one year\n"
              "S3|C1|a long warranty|a warranty of one year\n"
              "something else\nEND|3")
    assert P.parse_breaks(answer, statement_count=3, rule_count=3) == [
        P.Line((1, 2), 1, "prices valid for 180 days", "prices valid for 45 days"),
        P.Line((3,), 2, "a long warranty", "a warranty of one year"), P.Line((3,), 1, "a long warranty", "a warranty of one year")]


def test_a_line_with_nothing_asked_or_offered_or_out_of_range_is_dropped_and_a_pair_is_kept_once():
    answer = ("S1|C1||45 days\nS1|C1|180 days|   \nS9|C1|a|b\nS1|C9|a|b\n"
              "S1,S9,S2|C1|  180   days |45 days\nS2,S3|C1|again|45 days\nS3|C2|x|y\nEND|6")
    got = P.parse_breaks(answer, statement_count=3, rule_count=2)
    assert got == [P.Line((1, 2), 1, "180 days", "45 days"), P.Line((3,), 1, "again", "45 days"), P.Line((3,), 2, "x", "y")]
    long = "word " * 40
    [clipped] = P.parse_breaks(f"S1|C1|{long}|{long}\nEND|1", 1, 1)
    assert len(clipped.asks) <= P.WORDS and len(clipped.within) <= P.WORDS and clipped.asks.endswith("…")


def test_a_within_of_a_dash_is_a_sign_off_break_kept_with_no_within():
    answer = "S1|C1|cloud deployment| - \nS2|C1|x|\nS3|C1||-\nEND|3"
    assert P.parse_breaks(answer, 3, 1) == [P.Line((1,), 1, "cloud deployment", "")]


async def test_a_breach_is_stored_by_fact_and_rule_ids_with_what_is_asked_and_asked_once():
    seen: list[str] = []
    rules = [rule(1), rule(2, "Nothing may be free.")]
    answer = "S1|C2|free work|paid work\nS5,S6|C1|a long warranty|a one year warranty\nEND|2\n"
    got = await P.check_policy(FACTS, rules, ScriptedClient(answering(answer, seen)), cfg=FAST)
    assert got["breaks"] == [{"facts": [TERM["fact_id"]], "rule": "r2", "asks": "free work", "within": "paid work"},
                             {"facts": [PLAN["fact_id"], OURS["fact_id"]], "rule": "r1", "asks": "a long warranty", "within": "a one year warranty"}]
    assert got["asked"] and len(seen) == 1 and got["prompt"] == P.policy_prompt()
    assert got["rules"] == [{"id": "r1", "words": rules[0].words}, {"id": "r2", "words": rules[1].words}]
    assert len(got["statements"]) == 6 and len(got["calls"]) == 1
    again = await P.check_policy(FACTS, rules, ScriptedClient(answering("END|0\n", seen)), stored=got, cfg=FAST)
    assert again["breaks"] == got["breaks"] and not again["asked"] and len(seen) == 1


async def test_statements_go_in_batches_of_batch_and_numbers_restart_in_each():
    many = [fact(1, "RFP", f"p1.{n}", f"Term {n}.", cat="C") for n in range(1, 321)]
    seen: list[str] = []
    got = await P.check_policy(many, [rule(1)], ScriptedClient(answering("S3|C1|a|b\nEND|1\n", seen)), cfg=FAST)
    assert len(seen) == 3 and [t.count("\nS") - 1 for t in seen] == [150, 150, 20] and all("C1|Rule 1|" in t for t in seen)
    assert [b["facts"] for b in got["breaks"]] == [[many[2]["fact_id"], many[152]["fact_id"], many[302]["fact_id"]]]  # one commitment: one break


async def test_batches_merge_only_the_same_rule_and_the_same_words_and_keep_the_first_ones_words():
    many = [fact(1, "RFP", f"p1.{n}", f"Term {n}.", cat="C") for n in range(1, 321)]
    said = {"Term 1.": "S1|C1|Prices  valid for 180 days|45 days\nS2|C2|other|x\nEND|2\n",
            "Term 151.": "S1|C1|prices valid for 180 DAYS|ninety days\nS2|C2|else|y\nEND|2\n", "Term 301.": "S1|C2|Other|z\nEND|1\n"}
    got = await P.check_policy(many, [rule(1), rule(2)], ScriptedClient(lambda r: "END|0\n" if task_name(r) == "POLICY-JOIN" else next(a for k, a in said.items() if f"|{k}" in r.task)), cfg=FAST)
    ids = [f["fact_id"] for f in many]
    assert got["breaks"] == [{"facts": [ids[0], ids[150]], "rule": "r1", "asks": "Prices valid for 180 days", "within": "45 days"},
                             {"facts": [ids[1], ids[300]], "rule": "r2", "asks": "other", "within": "x"},
                             {"facts": [ids[151]], "rule": "r2", "asks": "else", "within": "y"}]


async def test_two_lines_of_one_call_with_the_same_words_stay_two_breaks():
    got = await P.check_policy(FACTS, [rule(1)], ScriptedClient(answering("S1|C1|a|b\nS5|C1|a|b\nEND|2\n")), cfg=FAST)
    assert [b["facts"] for b in got["breaks"]] == [[TERM["fact_id"]], [PLAN["fact_id"]]]


async def test_a_change_of_rule_words_a_rule_switched_off_a_fact_or_the_prompt_asks_again(monkeypatch):
    seen: list[str] = []
    ask = ScriptedClient(answering("END|0\n", seen))
    base = await P.check_policy(FACTS, [rule(1), rule(2)], ask, cfg=FAST)
    assert len(seen) == 1
    for rules, facts in (([rule(1, "Other words."), rule(2)], FACTS), ([rule(1), rule(2, on=False)], FACTS),
                         ([rule(1), rule(2)], [*FACTS, fact(1, "RFP", "p9.1", "A new term.", cat="C")]),
                         ([rule(1), rule(2)], [fact(1, "RFP", "p1.9", "Prices must hold longer.", cat="C"), *FACTS[1:]])):
        before = len(seen)
        got = await P.check_policy(facts, rules, ask, stored=base, cfg=FAST)
        assert got["asked"] and len(seen) == before + 1
    monkeypatch.setattr(P, "POLICY_SYSTEM", P.POLICY_SYSTEM + " ")
    assert (await P.check_policy(FACTS, [rule(1), rule(2)], ask, stored=base, cfg=FAST))["asked"]
    assert (await P.check_policy(FACTS, [rule(1), rule(2)], ask, stored={k: v for k, v in base.items() if k != "prompt"}, cfg=FAST))["asked"]


async def test_a_failed_batch_keeps_its_stored_answer_and_the_next_run_asks_again():
    many = [fact(1, "RFP", f"p1.{n}", f"Term {n}.", cat="C") for n in range(1, 201)]
    first = await P.check_policy(many[:150], [rule(1)], ScriptedClient(answering("S1|C1|a long term|a short term\nEND|1\n")), cfg=FAST)
    assert [b["facts"] for b in first["breaks"]] == [[many[0]["fact_id"]]]

    def handler(req):
        if req.task.count("\nS") > 101:
            return CallFailed("down")
        return "S2|C1|a long term|a short term\nEND|1\n"

    got = await P.check_policy(many, [rule(1)], ScriptedClient(handler), stored=first, cfg=FAST)
    assert got["breaks"] == [{"facts": [many[0]["fact_id"], many[151]["fact_id"]], "rule": "r1", "asks": "a long term", "within": "a short term"}]
    assert got["statements"] == first["statements"] and got["asked"]  # the stored list stays: asked again next time
    nothing = await P.check_policy(many, [rule(1)], ScriptedClient(lambda r: CallFailed("down")), cfg=FAST)
    assert nothing["breaks"] == [] and nothing["statements"] == [] and not nothing["asked"]


async def test_a_stored_answer_of_the_old_shape_reads_as_one_break_for_each_rule_and_is_asked_again():
    old = {"rules": [{"id": "r1", "words": rule(1).words}], "statements": [], "prompt": "old",
           "breaks": [{"fact": TERM["fact_id"], "rules": ["r1", "r2"]}, {"fact": PLAN["fact_id"], "rules": ["r1"]}]}
    assert P.entries(old) == [{"facts": [TERM["fact_id"]], "rule": "r1", "asks": "", "within": ""},
                              {"facts": [TERM["fact_id"]], "rule": "r2", "asks": "", "within": ""},
                              {"facts": [PLAN["fact_id"]], "rule": "r1", "asks": "", "within": ""}]
    got = await P.check_policy(FACTS, [rule(1)], ScriptedClient(answering("S1|C1|a|b\nEND|1\n")), stored=old, cfg=FAST)
    assert got["asked"] and got["breaks"] == [{"facts": [TERM["fact_id"]], "rule": "r1", "asks": "a", "within": "b"}]


async def test_no_client_keeps_the_stored_answer():
    got = await P.check_policy(FACTS, [rule(1)], ScriptedClient(answering("S1|C1|a|b\nEND|1\n")), cfg=FAST)
    kept = await P.check_policy(FACTS, [rule(1, "Changed.")], None, stored=got)
    assert kept["breaks"] == got["breaks"] and kept["rules"] == got["rules"] and not kept["asked"]
    assert (await P.check_policy(FACTS, [rule(1)], None))["breaks"] == []


async def test_with_no_rule_on_or_no_statement_nothing_is_asked_and_an_empty_answer_is_stored():
    seen: list[str] = []
    ask = ScriptedClient(answering("S1|C1|a|b\nEND|1\n", seen))
    got = await P.check_policy(FACTS, [rule(1, on=False)], ask, cfg=FAST)
    assert got["breaks"] == [] and got["rules"] == [] and not got["asked"] and not seen
    got = await P.check_policy([DATE], [rule(1)], ask, cfg=FAST)
    assert got["breaks"] == [] and got["statements"] == [] and got["rules"] == [{"id": "r1", "words": rule(1).words}] and not seen


def test_is_stale_when_the_rules_on_now_differ_from_the_ones_answered_for():
    stored = {"rules": [{"id": "r1", "words": "A."}, {"id": "r2", "words": "B."}]}
    same = [rule(1, "A."), rule(2, "B."), rule(3, "C.", on=False)]
    assert not P.is_stale(stored, same)
    assert P.is_stale(stored, [rule(1, "A."), rule(2, "B changed.")])
    assert P.is_stale(stored, [rule(1, "A."), rule(2, "B."), rule(3, "C.")])
    assert P.is_stale(stored, [rule(1, "A.")])
    assert P.is_stale(None, [rule(1)]) and not P.is_stale(None, [])


async def test_a_sign_off_break_is_stored_with_an_empty_within():
    got = await P.check_policy(FACTS, [rule(1)], ScriptedClient(answering("S1|C1|cloud deployment|-\nEND|1\n")), cfg=FAST)
    assert got["breaks"] == [{"facts": [TERM["fact_id"]], "rule": "r1", "asks": "cloud deployment", "within": ""}]
    assert P.entries(got) == got["breaks"]


def test_a_join_answer_is_read_as_groups_of_one_rule_and_side_with_each_entry_in_one_group_only():
    rows = [("r1", "buyer"), ("r1", "buyer"), ("r2", "buyer"), ("r1", "ours"), ("r1", "buyer")]
    answer = "E2,E1\nE1,E3\nE3,E4\nE5,E9\nE5,E2,E5\nE2,E5\nEND|6"
    assert P.parse_groups(answer, rows) == [[0, 1]]  # E1,E3 and E3,E4 mix rules or sides; E5,E9 leaves one; E2 is taken
    assert P.parse_groups("E1,E5\nE2,E5\nEND|2", rows) == [[0, 4]]


def _two_batches():
    many = [fact(1, "RFP", f"p1.{n}", f"Term {n}.", cat="C") for n in range(1, 201)]
    said = {"Term 1.": "S1|C1|prices held for 180 days|45 days\nS2|C2|other|x\nEND|2\n", "Term 151.": "S1|C1|prices valid for 180 days|ninety days\nEND|1\n"}
    return many, lambda r: next(a for k, a in said.items() if f"|{k}" in r.task)


async def test_no_join_call_when_every_rule_has_one_entry():
    joins: list[str] = []
    await P.check_policy(FACTS, [rule(1)], ScriptedClient(answering("S1|C1|a|b\nEND|1\n", joins=joins)), cfg=FAST)
    assert not joins


async def test_a_join_of_entries_from_different_batches_keeps_facts_in_bid_order_the_first_words_and_the_first_id():
    many, batch = _two_batches()
    joins: list[str] = []

    def handler(req):
        return answering("", joins=joins, join="E2,E1\nEND|1\n")(req) if task_name(req) == "POLICY-JOIN" else batch(req)

    got = await P.check_policy(many, [rule(1), rule(2)], ScriptedClient(handler), cfg=FAST)
    ids = [f["fact_id"] for f in many]
    assert got["breaks"] == [{"facts": [ids[0], ids[150]], "rule": "r1", "asks": "prices held for 180 days", "within": "45 days"},
                             {"facts": [ids[1]], "rule": "r2", "asks": "other", "within": "x"}]
    assert len(joins) == 1 and joins[0].startswith("TASK POLICY-JOIN\n\nEXCEPTIONS:\nE1|r1 Rule 1|buyer|prices held for 180 days|d1 p.1: Term 1.")
    assert "other" not in joins[0] and len(got["calls"]) == 3
    [card] = [c for c in P.conflicts(many, got, [rule(1), rule(2)], names={}) if c.rule["id"] == "r1"]
    assert card.id == P.conflicts(many[:1], {"breaks": [{"facts": [ids[0]], "rule": "r1", "asks": "a", "within": "b"}]}, [rule(1)], names={})[0].id


async def test_the_code_refuses_a_group_of_two_rules_or_two_sides_and_a_failed_join_keeps_the_entries():
    many, batch = _two_batches()
    for join in (CallFailed("down"), "E1,E7\nE1,E1\nEND|2\n"):
        got = await P.check_policy(many, [rule(1), rule(2)], ScriptedClient(lambda r: answering("", join=join)(r) if task_name(r) == "POLICY-JOIN" else batch(r)), cfg=FAST)
        assert [b["asks"] for b in got["breaks"]] == ["prices held for 180 days", "other", "prices valid for 180 days"]
    both = [fact(1, "RFP", "p1.1", "A buyer term.", cat="C"), fact(3, "N", "n1", "Our plan.", cat="ACTION", level=4)]
    got = await P.check_policy(both, [rule(1)], ScriptedClient(answering("S1|C1|a|b\nS2|C1|c|d\nEND|2\n", join="E1,E2\nEND|1\n")), cfg=FAST)
    assert len(got["breaks"]) == 2


async def test_the_join_wording_is_part_of_the_prompt(monkeypatch):
    before = P.policy_prompt()
    monkeypatch.setattr(P, "JOIN_SYSTEM", P.JOIN_SYSTEM + " ")
    assert P.policy_prompt() != before
