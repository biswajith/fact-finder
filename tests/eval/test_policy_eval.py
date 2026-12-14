"""The POLICY eval (eval/policy_eval.py, `fact-extractor eval policy`): loading and its refusals, scoring on a scripted model, --list with no model."""

from pathlib import Path

import pytest
from conftest import ScriptedClient

from fact_extractor import cli
from fact_extractor.eval import policy_eval

GOOD = """
groups:
  - deal: a lease
    rules:
      - {id: r1, name: Validity, words: Prices are valid for 60 days., approver: VP}
      - {id: r2, name: Escrow, words: No source code escrow., no_exceptions: true}
    cases:
      - {id: c1, side: buyer, text: Prices stay firm for 180 days., breaks: [r1], why: too long}
      - {id: c2, side: buyer, text: Prices stay firm for 30 days., breaks: [], why: within}
      - {id: c3, side: ours, text: We will place the code in escrow., breaks: [r2], why: escrow}
      - {id: c4, side: buyer, text: The site has two floors., breaks: [], why: description}
"""


def write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "cases.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_the_shipped_cases_load_and_have_both_breaks_and_non_breaks():
    groups = policy_eval.load(Path(__file__).parents[2] / "evals" / "policy" / "cases.yaml")
    cases = [c for g in groups for c in g.cases]
    assert len(groups) >= 6 and 40 <= len(cases) <= 90
    assert sum(not c.breaks for c in cases) >= 0.4 * len(cases) and {c.side for c in cases} == {"buyer", "ours"}


@pytest.mark.parametrize(("old", "new", "message"), [
    ("breaks: [r1]", "breaks: [r9]", "r9"),
    ("{id: c2,", "{id: c1,", "used twice"),
    ("side: ours", "side: them", "not buyer or ours"),
    ("{id: r2,", "{id: r1,", "used twice in the group"),
    ("approver: VP}", "approver: VP, no_exceptions: true}", "not both"),
    ("why: escrow", "why: ''", "`why`"),
])
def test_a_cases_file_with_a_problem_is_refused_with_the_reason(tmp_path, old, new, message):
    with pytest.raises(policy_eval.CaseError, match=message):
        policy_eval.load(write(tmp_path, GOOD.replace(old, new, 1)))


def test_an_empty_file_is_refused(tmp_path):
    with pytest.raises(policy_eval.CaseError, match="groups"):
        policy_eval.load(write(tmp_path, "groups: []"))


async def test_a_hit_a_miss_and_a_false_card_are_scored_by_statement_and_rule(tmp_path):
    groups = policy_eval.load(write(tmp_path, GOOD))
    # c1 right; c3 missed (nothing said); c4 a false card on r2; c2 left alone
    client = ScriptedClient(lambda req: "S1|C1|a|b\nS4|C2|c|d\nEND|2\n")
    results = await policy_eval.run(groups, client)
    assert len(client.requests) == 1
    assert [(r.case.id, r.passed) for r in results] == [("c1", True), ("c2", True), ("c3", False), ("c4", False)]
    s = policy_eval.score(results)
    assert (s.found, s.missed, s.false_cards) == (1, 1, 1) and s.precision == 0.5 and s.recall == 0.5
    out = policy_eval.report(results)
    assert "PASS c1" in out and "FAIL c3 (a lease, ours): expected ['r2'], got []" in out and "FAIL c4" in out
    assert "firm cases: cases passed 2/4; true breaks found 1, missed 1, false cards 1; precision 50%, recall 50%" in out
    assert "Arguable" not in out and policy_eval.to_json(results)["cases"][2]["expected"] == ["r2"]  # type: ignore[index]


def test_arguable_cases_are_listed_apart_and_counted_apart_from_the_firm_ones():
    firm = policy_eval.Case("f", "buyer", "x", ("r1",), "why")
    soft = policy_eval.Case("a", "buyer", "y", (), "why", arguable=True)
    results = [policy_eval.Result(firm, "d", ("r1",)), policy_eval.Result(soft, "d", ("r1",))]
    out = policy_eval.report(results)
    assert out.index("PASS f") < out.index("Arguable cases") < out.index("FAIL a")
    assert "firm cases: cases passed 1/1; true breaks found 1, missed 0, false cards 0" in out
    assert "arguable cases: cases passed 0/1; true breaks found 0, missed 0, false cards 1" in out
    assert "all cases: cases passed 1/2; true breaks found 1, missed 0, false cards 1" in out
    data = policy_eval.to_json(results)
    assert data["firm"]["false_cards"] == 0 and data["arguable"]["false_cards"] == 1 and data["all"]["cases"] == 2  # type: ignore[index]


def test_arguable_must_be_true_or_false(tmp_path):
    with pytest.raises(policy_eval.CaseError, match="arguable"):
        policy_eval.load(write(tmp_path, GOOD.replace("why: too long", "why: too long, arguable: maybe", 1)))


def test_a_stored_break_with_extra_keys_shows_them_in_the_report():
    case = policy_eval.Case("c1", "buyer", "x", ("r1",), "why")
    shown = policy_eval.report([policy_eval.Result(case, "a lease", ("r1",), {"asks": "120 days", "within": "60"})])
    assert 'also stored: {"asks": "120 days", "within": "60"}' in shown


def test_a_run_with_no_flagged_statement_has_no_precision(tmp_path):
    case = policy_eval.Case("c1", "buyer", "x", (), "why")
    assert policy_eval.score([policy_eval.Result(case, "d", ())]).precision is None


def test_list_shows_the_task_text_and_calls_no_model(tmp_path, capsys):
    assert cli.main(["eval", "policy", str(write(tmp_path, GOOD)), "--list"]) == 0
    out = capsys.readouterr().out
    assert "1 groups, 4 cases, 2 expected breaks" in out and "C1|Validity|Prices are valid for 60 days." in out
    assert "S3|ours|d2 p.1|We will place the code in escrow." in out


def test_list_of_a_bad_file_fails_with_the_reason(tmp_path, capsys):
    assert cli.main(["eval", "policy", str(write(tmp_path, GOOD.replace("[r1]", "[r7]"))), "--list"]) == 1
    assert "r7" in capsys.readouterr().err


TOGETHER = """
groups:
  - deal: a lease
    rules:
      - {id: r1, name: Validity, words: Prices are valid for 60 days., approver: VP}
    cases:
      - {id: t1, side: buyer, text: Prices hold 180 days., breaks: [r1], why: long, together: v}
      - {id: t2, side: buyer, text: Form - firm for six months., breaks: [r1], why: long, together: v}
      - {id: t3, side: buyer, text: Pricing - 200 days., breaks: [r1], why: long, together: v}
      - {id: t4, side: buyer, text: The site has two floors., breaks: [], why: description}
"""


@pytest.mark.parametrize(("old", "new", "message"), [
    ("together: v}\n      - {id: t2, side: buyer, text: Form - firm for six months., breaks: [r1], why: long, together: v}\n      - {id: t3, side: buyer, text: Pricing - 200 days., breaks: [r1], why: long, together: v}",
     "together: v}\n      - {id: t2, side: buyer, text: Form - firm for six months., breaks: [r1], why: long}\n      - {id: t3, side: buyer, text: Pricing - 200 days., breaks: [r1], why: long}",
     "needs two or more"),
    ("breaks: [r1], why: long, together: v}\n      - {id: t3", "breaks: [], why: long, together: v}\n      - {id: t3", "break the same rules"),
])
def test_a_together_label_needs_two_cases_that_break_the_same_rules(tmp_path, old, new, message):
    with pytest.raises(policy_eval.CaseError, match=message):
        policy_eval.load(write(tmp_path, TOGETHER.replace(old, new, 1)))


async def test_one_break_with_facts_covers_the_whole_label_and_both_shapes_are_read(tmp_path):
    groups = policy_eval.load(write(tmp_path, TOGETHER))

    async def run_with(breaks):
        from fact_extractor.bid import policy

        async def fake(facts, rules, client, **kw):
            return {"breaks": breaks}

        original = policy.check_policy
        policy.check_policy = fake
        try:
            return await policy_eval.run(groups, None)  # type: ignore[arg-type]
        finally:
            policy.check_policy = original

    one = await run_with([{"facts": ["t1", "t2", "t3"], "rule": "r1", "asks": "x"}])
    assert [r.passed for r in one] == [True, True, True, True] and one[0].extra == {"asks": "x"}
    assert policy_eval.grouping(one)[0][1] is True and "Grouping: 1/1 labels came back as one break" in policy_eval.report(one)
    split = await run_with([{"facts": ["t1"], "rule": "r1"}, {"facts": ["t2", "t3"], "rule": "r1"}])
    assert all(r.passed for r in split) and policy_eval.score(split).false_cards == 0  # pairs are right, grouping is not
    label, ok, how = policy_eval.grouping(split)[0]
    assert not ok and "t1 -> one break of ['t1']" in how and "t2 -> one break of ['t2', 't3']" in how
    assert "FAIL a lease: v: t1 -> one break of ['t1']" in policy_eval.report(split)
    old = await run_with([{"fact": "t1", "rules": ["r1"]}])
    assert [r.passed for r in old] == [True, False, False, True]
    extra = await run_with([{"facts": ["t1", "t2", "t3", "t4"], "rule": "r1"}])
    assert not policy_eval.grouping(extra)[0][1] and not extra[3].passed
    missing = await run_with([{"facts": ["t1", "t2"], "rule": "r1"}])
    assert "t3 -> no break" in policy_eval.grouping(missing)[0][2]
