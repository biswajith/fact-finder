"""LABEL (extract/label.py): the task, the parse of a label line, and the vote."""

from kit import FAST, LABELS, RFP, doc, run, scripted  # noqa: F401

from fact_extractor import playbooks
from fact_extractor.extract import label


def test_parse_labels_reads_codes_flags_and_drops_what_it_cannot_use():
    ids = ["p1.1", "p1.2", "p1.3", "p1.4"]
    got = label.parse_labels("[p1.1]|x+d|Risk, mandatory\np1.2|=|risk\np1.3|Z|\np9.9|R|\np1.4 | - |\nEND|4", ids, RFP)
    # mandatory is not a flag the model judges; `=` and `-` carry none
    assert got == {"p1.1": (("X", "D"), ("risk",)), "p1.2": (("=",), ()), "p1.4": (("-",), ())}


def test_a_code_the_playbook_does_not_have_is_no_answer():
    transcript = playbooks.load("call-transcript")
    assert label.parse_labels("p1.1|PRIORITY|tentative", ["p1.1"], transcript) == {"p1.1": (("PRIORITY",), ("tentative",))}
    assert label.parse_labels("p1.1|PRIORITY", ["p1.1"], RFP) == {}
    assert label.parse_labels("p1.1|R|tentative", ["p1.1"], RFP) == {"p1.1": (("R",), ())}  # a flag the playbook lacks
    assert label.parse_labels("p1.1|R+D+S", ["p1.1"], RFP) == {} and label.parse_labels("p1.1|=+R", ["p1.1"], RFP) == {}


def test_the_task_names_its_units_and_asks_for_keys_unless_told_not_to():
    task = label.label_task(["p1.1", "p1.2"], RFP)
    assert task.startswith("TASK LABEL\nWrite exactly one line for each of these 2 units") and "ID|LABEL|flags|key=value" in task
    assert "ID|LABEL|flags\n" in label.label_task(["p1.1"], RFP, keys=False) and "key=value is empty" not in label.label_task(["p1.1"], RFP, keys=False)
    known = label.label_task(["p1.1"], RFP, known={"proposal.due": "2024-06-10"})
    assert "already use the keys below" in known and "proposal.due=2024-06-10" in known


def test_label_line_gives_a_key_and_value():
    ids = ["p1.1", "p1.2", "p1.3", "p1.4"]
    text = "p1.1|D||Proposal.Due = 2024-06-10 14:00 ET\np1.2|R|mandatory|\np1.3|C||termination notice period=30 days\np1.4|B||buyer.contact=\nEND|4"
    assert label.parse_keys(text, ids) == {"p1.1": ("proposal.due", "2024-06-10 14:00 ET")}  # no dot, or no value: no key
    assert label.parse_labels(text, ids, RFP)["p1.1"] == (("D",), ())  # the label is read as before
    assert label.clean_key("Warehouse Module.Full users") == "warehouse-module.full-users"


def test_vote_without_majority_keeps_the_unit_under_the_first_code_in_the_precedence():
    passes = [{"u": (("R",), ())}, {"u": (("-",), ())}, {"u": (("S",), ())}]
    v = label.vote(passes, ["u", "gone"], RFP)
    assert v["u"].label == "S" and not v["u"].agreed  # S comes before R; a coded vote beats "nothing"
    assert v["gone"].label == label.NO_ANSWER and v["gone"].votes == ["?", "?", "?"]


def test_the_second_code_and_the_flags_need_most_of_the_passes_that_agree():
    passes = [{"u": (("X", "D"), ("risk",))}, {"u": (("X", "D"), ("risk", "unclear"))}, {"u": (("X",), ())}]
    v = label.vote(passes, ["u"], RFP)["u"]
    assert (v.label, v.also, v.flags) == ("X", "D", ["risk"])  # D by 2 of 3, risk by 2 of 3, unclear by 1 of 3
    passes = [{"u": (("X", "D"), ())}, {"u": (("X",), ())}, {"u": (("X",), ())}]
    assert label.vote(passes, ["u"], RFP)["u"].also is None


def test_a_flag_is_dropped_from_a_unit_that_is_not_coded():
    passes = [{"u": (("=",), ())}] * 3
    assert label.vote(passes, ["u"], RFP)["u"].flags == []


def test_key_is_voted_like_the_label():
    a, b = ("proposal.due", "2024-06-10"), ("proposal.due", "2024-06-10 14:00 ET")
    assert label.vote_key([a, b, None]) == ("proposal.due", "2024-06-10 14:00 ET")  # tie on the value: the fuller one
    assert label.vote_key([a, None, None]) == ("", "")  # one pass of three is not enough
    assert label.vote_key([("x.users", "40"), ("x-module.users", "40"), ("x.users", "40")]) == ("x.users", "40")
    assert label.vote_key([("a.one", "1"), ("b.two", "2"), ("a.one", "1"), ("b.two", "2")]) == ("a.one", "1")  # a tie: the earlier pass
    passes = [{"p1.1": (("D",), ())}] * 3
    keys = [{"p1.1": a}, {"p1.1": a}, {}]
    v = label.vote(passes, ["p1.1"], RFP, keys=keys)["p1.1"]
    assert (v.label, v.key, v.value, v.key_votes) == ("D", "proposal.due", "2024-06-10", ["proposal.due", "proposal.due", ""])
    assert label.vote(passes, ["p1.1"], RFP)["p1.1"].key == ""
    cont = [{"p1.1": (("=",), ())}] * 3
    assert label.vote(cont, ["p1.1"], RFP, keys=keys)["p1.1"].key == ""  # only a coded unit keeps a key


async def test_majority_vote_and_split_marker(doc):
    calls = {"n": 0}

    def labels(req):
        calls["n"] += 1
        # Vote 1 says S for p1.2 and nothing for p2.1; votes 2 and 3 say R for both.
        return dict(LABELS, **{"p1.2": "S", "p2.1": "-"}) if calls["n"] == 1 else dict(LABELS, **{"p1.2": "R"})

    res = await run(doc, scripted(labels))
    by_unit = {f["citations"][0]["id"]: f for f in res.facts if f["category"] != "Q"}
    assert by_unit["p1.2"]["category"] == "R" and by_unit["p1.2"]["agreement"] == "2/3"
    assert sorted(by_unit["p1.2"]["votes"]) == ["R", "R", "S"]
    assert by_unit["p2.1"]["category"] == "R" and by_unit["p2.1"]["agreement"] == "2/3"
    assert res.report["facts_votes_split"] == 2


def test_label_line_gives_the_names_a_unit_mentions():
    ids = ["p1.1", "p1.2", "p1.3"]
    text = ("p1.1|D||proposal.due=2024-06-10|Purchasing Office; Jane Roe ; the Purchasing office\n"
            "p1.2|R|mandatory||\np1.3|C||\nEND|3")
    assert label.parse_mentions(text, ids) == {"p1.1": ("Purchasing Office", "Jane Roe")}  # one spelling per name
    assert label.parse_keys(text, ids) == {"p1.1": ("proposal.due", "2024-06-10")}  # the key field is read as before
    assert "ID|LABEL|flags|key=value|mentions" in label.label_task(["p1.1"], RFP)
    assert "mentions is empty" not in label.label_task(["p1.1"], RFP, keys=False)


def test_names_are_voted_like_the_label():
    got = [("Jane Roe", "Acme"), ("Jane Roe",), ("Jane Roe", "Acme Inc.")]
    assert label.vote_mentions(got) == ["Jane Roe"]  # "Acme" twice, but "Acme Inc." is another spelling
    assert label.vote_mentions([("Acme",), ("acme",), None]) == ["Acme"]
    passes = [{"p1.1": (("D",), ()), "p1.2": ((label.CONTINUES,), ()), "p1.3": ((label.NOTHING,), ())}] * 3
    names = [{"p1.1": ("Jane Roe",), "p1.2": ("Acme",), "p1.3": ("Zed",)}] * 3
    voted = label.vote(passes, ["p1.1", "p1.2", "p1.3"], RFP, keys=[{}] * 3, mentions=names)
    assert [voted[u].mentions for u in ("p1.1", "p1.2", "p1.3")] == [["Jane Roe"], ["Acme"], []]  # a `-` unit names nothing


def test_names_and_a_key_are_read_when_the_line_has_a_field_too_many():
    ids = ["p1.1", "p1.2", "p1.3", "p1.4", "p1.5"]
    text = ("p1.1|C|post-award|||Purchasing Office; Jane Roe\n"          # an empty key field written as two |
            "p1.2|D|||proposal.due=2024-06-10|Jane Roe\n"                # the key one field on, and the names after it
            "p1.3|D||contract.start=2027-01-01|contract.end=2029-12-31\n"  # a second value is not a name
            "p1.4|R|mandatory||Finance Office|Jane Roe; finance office\n"  # names cut in two by a |
            "p1.5|=|||END|5")                                            # the END line on the last unit's line
    assert label.parse_mentions(text, ids) == {"p1.1": ("Purchasing Office", "Jane Roe"), "p1.2": ("Jane Roe",),
                                               "p1.4": ("Finance Office", "Jane Roe")}
    assert label.parse_keys(text, ids) == {"p1.2": ("proposal.due", "2024-06-10"), "p1.3": ("contract.start", "2027-01-01")}
    assert label.parse_mentions("p1.1|Jane Roe||Finance Office", ids, at=1) == {"p1.1": ("Jane Roe", "Finance Office")}
    assert set(label.parse_labels(text, ids, RFP)) == set(ids)  # the labels are read as before
