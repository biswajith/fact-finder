"""Split mode (Config.layers == "split"): the label, the key and the names are asked in calls of their own, in the one
round, and the vote has the shape of the joined one. The default (joined) sends what it always sent."""

import argparse
import dataclasses
from collections import Counter

from conftest import ScriptedClient, task_name
from kit import FAST, LABELS, RFP, STATEMENTS, ids_of, run

from fact_extractor.extract import VERSION, Config, version_for
from fact_extractor.extract import label as label_mod
from fact_extractor.extract.label import KEY_LAYER, LABEL_LAYER, MENTIONS_LAYER

SPLIT = dataclasses.replace(FAST, layers="split")
KEYS = {"p1.3": ("proposal.due", "2027-03-03"), "p2.1": ("support.users", "900 users"), "p1.1": ("x.y", "no"),
        "p2.t1r1": ("never.kept", "continues"), "p3.1": ("also.dropped", "nothing")}
NAMES = {"p1.2": "Acme; Jane Roe", "p2.2": "Zed Ltd", "p2.t1r1": "Acme Support", "p3.1": "Ghost"}
CODES = dict(LABELS, **{"p3.1": "-"})  # p3.1 states no point; p2.t1r1 continues


def joined_line(i: str) -> str:
    key, value = KEYS.get(i, ("", ""))
    code, _, flags = CODES.get(i, "-").partition("|")
    return f"{i}|{code}|{flags}|{key + '=' + value if key else ''}|{NAMES.get(i, '')}"


def model(log: list[str] | None = None, *, key_short_once: bool = False) -> ScriptedClient:
    """The same facts answered as one joined line, or as three layers, whichever the task asks for."""
    seen: Counter[str] = Counter()

    def handler(req):
        kind, ids = task_name(req), ids_of(req) if task_name(req) != "CHECK" and task_name(req) != "XREF" else []
        if log is not None:
            log.append(kind)
        if kind == "CHECK":
            return "END|0\n"
        if kind == "XREF":
            return "END|0\n"
        if kind == "STATE":
            return "\n".join(f"{i}|{STATEMENTS.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"
        if kind == "KEY":
            seen["KEY"] += 1
            if key_short_once and seen["KEY"] == 1:
                ids = ids[:-1]
            return "\n".join(f"{i}|{'='.join(KEYS[i]) if i in KEYS else ''}" for i in ids) + f"\nEND|{len(ids)}\n"
        if kind == "MENTIONS":
            return "\n".join(f"{i}|{NAMES.get(i, '')}" for i in ids) + f"\nEND|{len(ids)}\n"
        if "key=value" not in req.task.split("\n\n")[1]:
            return "\n".join(f"{i}|{CODES.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"
        return "\n".join(joined_line(i) for i in ids) + f"\nEND|{len(ids)}\n"

    return ScriptedClient(handler)


def test_each_layer_task_stands_alone_and_reuses_the_rules():
    ids = ["p1.1", "p1.2"]
    key, names = label_mod.key_task(ids, RFP), label_mod.mentions_task(ids)
    assert key.startswith("TASK KEY\n") and "Line format: ID|key=value\n" in key and "Units labelled" not in key
    assert names.startswith("TASK MENTIONS\n") and "Line format: ID|mentions\n" in names and "unit labelled" not in names
    own = "A unit that only continues the point of the unit before it, or states no point, gets none."
    assert label_mod.key_rules(RFP).replace("Units labelled = or - get none.", own) == label_mod.key_rules(RFP, alone=True)
    own = "A unit that states no point gets none; a unit that only continues the point of the unit before it gets the names it adds."
    assert label_mod.mention_rules().replace("A unit labelled - gets none; a unit labelled = gets the names it adds.", own) == label_mod.mention_rules(alone=True)
    # the label layer is the existing label task without the key and the names
    assert "Line format: ID|LABEL|flags\n" in label_mod.label_task(ids, RFP, keys=False)


def test_the_joined_prompt_is_the_one_it_was():
    task = label_mod.label_task(["p1.1"], RFP)
    assert "Units labelled = or - get none.\nkey names" in task and task.endswith("labelled = gets the names it adds.\nRead each unit with the units around it before you label it.\nAfter the last line write: END|number of lines")


def test_the_mode_is_part_of_the_stored_version_of_a_split_result_only():
    assert version_for(Config()) == VERSION == "x-4"
    assert version_for(SPLIT) == "x-4+split" != VERSION


async def test_the_default_sends_the_calls_it_always_sent(doc):
    log: list[str] = []
    res = await run(doc, model(log))
    assert set(log) == {"LABEL", "STATE", "CHECK", "XREF"} and log.count("LABEL") == 3
    assert [c["name"] for c in res.report["calls"]][:3] == ["LABEL1#1", "LABEL1#2", "LABEL1#3"]
    assert "mode" not in res.report and "by_layer" not in res.report and "layers" not in res.report


async def test_split_sends_one_round_of_label_key_and_names_calls(doc):
    log: list[str] = []
    res = await run(doc, model(log), dataclasses.replace(SPLIT, key_votes=2, mention_votes=1))
    assert log.count("LABEL") == 3 and log.count("KEY") == 2 and log.count("MENTIONS") == 1
    assert [c["name"] for c in res.report["calls"]][:6] == ["LABEL1#1", "LABEL1#2", "LABEL1#3", "KEY1#1", "KEY1#2", "MENTIONS1#1"]
    assert res.report["mode"] == "split" and (res.report["key_votes"], res.report["mention_votes"]) == (2, 1)
    assert res.report["layers"] == {"label": LABEL_LAYER, "key": KEY_LAYER, "mentions": MENTIONS_LAYER}
    by = res.report["by_layer"]
    assert {k: v["calls"] for k, v in by.items()} == {"label": 3, "key": 2, "mentions": 1}


async def test_every_call_of_the_round_shares_the_cached_prefix(doc):
    client = model()
    await run(doc, client, SPLIT)
    assert len({(r.system, r.document, r.cache_key) for r in client.requests}) == 1


async def test_split_gives_the_vote_the_joined_mode_gives(doc):
    joined, split = await run(doc, model()), await run(doc, model(), SPLIT)
    assert split.labels == joined.labels
    assert [f["votes"] for f in split.facts] == [f["votes"] for f in joined.facts]


async def test_a_key_is_dropped_from_a_unit_that_continues_or_states_no_point_and_names_from_a_dash(doc):
    rows = {r["id"]: r for r in (await run(doc, model(), SPLIT)).labels}
    assert (rows["p1.3"]["key"], rows["p1.3"]["value"]) == ("proposal.due", "2027-03-03")
    assert rows["p2.t1r1"]["label"] == "=" and rows["p2.t1r1"]["key"] == "" and rows["p2.t1r1"]["mentions"] == ["Acme Support"]
    assert rows["p3.1"]["label"] == "-" and rows["p3.1"]["key"] == "" and "mentions" not in rows["p3.1"]
    assert rows["p1.2"]["mentions"] == ["Acme", "Jane Roe"]


async def test_a_short_key_answer_is_asked_again_once_and_the_other_layers_are_not(doc):
    log: list[str] = []
    res = await run(doc, model(log, key_short_once=True), SPLIT)
    calls = {c["name"]: c for c in res.report["calls"]}
    assert log.count("KEY") == 4 and log.count("LABEL") == 3 and log.count("MENTIONS") == 3  # one extra KEY, nothing else
    assert calls["KEY1#1"]["retries"] == 1 and calls["KEY1#1"]["status"] == "retried"
    assert not any(c["retries"] for n, c in calls.items() if not n.startswith("KEY1#1"))
    assert res.report["incomplete_calls"] == []


async def test_without_keys_there_is_one_label_layer(doc):
    log: list[str] = []
    await run(doc, model(log), dataclasses.replace(SPLIT, keys=False))
    assert set(log) == {"LABEL", "STATE", "CHECK", "XREF"}


def test_the_cli_sets_the_mode():
    from fact_extractor import cli

    p = argparse.ArgumentParser()
    cli._extract_args(p)
    base = ["f.pdf", "--deal-id", "d"]
    assert cli._extract_config(p.parse_args(base)).layers == "joined"
    cfg = cli._extract_config(p.parse_args([*base, "--layers", "split", "--votes", "5", "--key-votes", "1"]))
    assert (cfg.layers, cfg.votes, cfg.key_votes, cfg.mention_votes) == ("split", 5, 1, 5)


async def test_the_report_prices_each_layer_when_it_knows_the_model(doc):
    by = (await run(doc, model(), SPLIT, model="gpt-6-luna")).report["by_layer"]
    assert all(isinstance(v["cost"], float) for v in by.values())
    assert all(v["cost"] is None for v in (await run(doc, model(), SPLIT)).report["by_layer"].values())  # no model named: no price
