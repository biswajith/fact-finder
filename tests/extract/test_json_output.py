"""JSON output (Config.output == "json"): the LABEL answer is schema-constrained JSON, in two shapes, and the vote that
follows has the shape the line format gives. The default (lines) sends what it always sent."""

import dataclasses
import json

import pytest
from conftest import ScriptedClient, task_name
from kit import FAST, LABELS, RFP, STATEMENTS, ids_of, run

from fact_extractor.extract import VERSION, Config, label_json, version_for
from fact_extractor.extract import label as label_mod

KEYS = {"p1.3": ("proposal.due", "2027-03-03"), "p2.1": ("support.users", "900 users"), "p1.1": ("x.y", "no"),
        "p2.t1r1": ("never.kept", "continues"), "p3.1": ("also.dropped", "nothing")}
NAMES = {"p1.2": "Acme; Jane Roe", "p2.2": "Zed Ltd", "p2.t1r1": "Acme Support", "p3.1": "Ghost"}
CODES = dict(LABELS, **{"p3.1": "-"})  # p3.1 states no point; p2.t1r1 continues


def joined_line(i: str) -> str:
    key, value = KEYS.get(i, ("", ""))
    code, _, flags = CODES.get(i, "-").partition("|")
    return f"{i}|{code}|{flags}|{key + '=' + value if key else ''}|{NAMES.get(i, '')}"


ARRAY = dataclasses.replace(FAST, output="json", json_shape="array")
OBJECT = dataclasses.replace(FAST, output="json", json_shape="object")


def unit_json(i: str) -> dict:
    key, value = KEYS.get(i, ("", ""))
    code, _, flags = CODES.get(i, "-").partition("|")
    main, _, second = code.partition("+")
    return {"label": main, "also": second, "flags": [f for f in flags.split(",") if f],
            "key": key, "value": value, "mentions": [n for n in NAMES.get(i, "").split("; ") if n]}


def answer(ids: list[str], shape: str, *, skip: tuple[str, ...] = (), repeat: tuple[str, ...] = ()) -> str:
    if shape == "object":
        return json.dumps({i: unit_json(i) for i in ids})
    rows = [{"id": i, **unit_json(i)} for i in ids if i not in skip]
    return json.dumps({"units": rows + [{"id": i, **unit_json(i)} for i in repeat]})


def model(shape: str, *, short_once: bool = False, cut_once: bool = False) -> ScriptedClient:
    """The same facts as the line model of the default, answered as JSON when the request has a schema."""
    sent = {"label": 0}

    def handler(req):
        kind = task_name(req)
        ids = ids_of(req) if kind not in ("CHECK", "XREF") else []
        if kind in ("CHECK", "XREF"):
            return "END|0\n"
        if kind == "STATE":
            return "\n".join(f"{i}|{STATEMENTS.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"
        if req.schema is None:
            return "\n".join(joined_line(i) for i in ids) + f"\nEND|{len(ids)}\n"
        sent["label"] += 1
        if short_once and sent["label"] == 1:
            return answer(ids, shape, skip=(ids[-1],), repeat=(ids[0],))
        if cut_once and sent["label"] == 1:
            return answer(ids, shape)[:-60]
        return answer(ids, shape)

    return ScriptedClient(handler)


def test_the_stored_version_names_the_mode_and_the_default_is_unchanged():
    assert version_for(Config()) == VERSION == "x-9"
    assert version_for(ARRAY) == "x-9+json-array" and version_for(OBJECT) == "x-9+json-object"


def test_the_task_reuses_the_rules_and_changes_only_the_answer_format():
    ids = ["p1.1", "p1.2"]
    text = label_json.label_task_json(ids, RFP, "array")
    assert text.startswith("TASK LABEL\n") and text.splitlines()[2] == "p1.1, p1.2"
    assert "END|" not in text and "Line format" not in text
    for rules in (label_mod.key_rules(RFP), label_mod.mention_rules()):
        assert rules in text
    assert label_json.label_task_json(ids, RFP, "object") != text


def _closed(node: dict) -> bool:
    """Strict mode: every object lists all its properties as required and allows no others."""
    if node.get("type") == "object":
        return node["additionalProperties"] is False and node["required"] == list(node["properties"]) and all(
            _closed(v) for v in node["properties"].values())
    return _closed(node["items"]) if node.get("type") == "array" else True


def test_the_schemas_are_strict_and_hold_exactly_this_calls_units():
    ids = ["p1.1", "p1.2", "p2.t1r1"]
    array = label_json.label_schema(ids, RFP, "array")
    assert _closed(array) and array["properties"]["units"]["items"]["properties"]["id"]["enum"] == ids
    obj = label_json.label_schema(ids, RFP, "object")
    assert _closed(obj) and obj["required"] == ids and _closed(obj["$defs"]["unit"])
    assert set(obj["$defs"]["unit"]["properties"]) == {"label", "also", "flags", "key", "value", "mentions"}
    assert set(label_json.label_schema(ids, RFP, "object", keys=False)["$defs"]["unit"]["properties"]) == {"label", "also", "flags"}


async def test_the_default_requests_have_no_schema_and_the_prompt_it_always_had(doc):
    client = model("array")
    await run(doc, client)
    labels = [r for r in client.requests if task_name(r) == "LABEL"]
    assert labels and all(r.schema is None for r in client.requests)
    assert labels[0].task.splitlines()[0] == "TASK LABEL" and "Line format: ID|LABEL|flags|key=value|mentions" in labels[0].task
    assert labels[0].task == label_mod.label_task(ids_of(labels[0]), RFP)


@pytest.mark.parametrize("cfg", [ARRAY, OBJECT], ids=["array", "object"])
async def test_both_shapes_give_the_vote_the_line_format_gives(doc, cfg):
    lines, js = await run(doc, model("array")), None
    client = model(cfg.json_shape)
    js = await run(doc, client, cfg)
    assert js.labels == lines.labels
    assert [f["votes"] for f in js.facts] == [f["votes"] for f in lines.facts]
    asked = [r for r in client.requests if task_name(r) == "LABEL"]
    assert len(asked) == 3 and all(r.schema is not None for r in asked)
    assert js.report["output"] == "json" and js.report["json_shape"] == cfg.json_shape
    assert js.report["incomplete_calls"] == [] and not any("END line" in n for c in js.report["calls"] for n in c["log"])


async def test_the_json_labels_are_the_same_values_the_line_parsers_give(doc):
    ids = list(doc.anchors)
    lines = "\n".join(joined_line(i) for i in ids)
    for shape in ("array", "object"):
        text = answer(ids, shape)
        assert label_json.parse_labels_json(text, ids, RFP, shape=shape) == label_mod.parse_labels(lines, ids, RFP)
        assert label_json.parse_keys_json(text, ids, shape=shape) == label_mod.parse_keys(lines, ids)
        assert label_json.parse_mentions_json(text, ids, shape=shape) == label_mod.parse_mentions(lines, ids)


async def test_a_skipped_unit_in_the_array_shape_is_asked_again_once(doc):
    client = model("array", short_once=True)
    res = await run(doc, client, ARRAY)
    calls = {c["name"]: c for c in res.report["calls"]}
    assert sum(task_name(r) == "LABEL" for r in client.requests) == 4
    assert calls["LABEL1#1"]["retries"] == 1 and calls["LABEL1#1"]["status"] == "retried"
    n = len(doc.anchors)
    assert any(f"answered {n - 1} of {n} units" in line for line in calls["LABEL1#1"]["log"])
    assert res.report["incomplete_calls"] == []
    assert res.labels == (await run(doc, model("array"))).labels


def test_the_object_shape_cannot_skip_so_nothing_is_missing_to_ask_for():
    ids = [f"p1.{n}" for n in range(1, 40)]
    schema = label_json.label_schema(ids, RFP, "object")
    assert len(schema["required"]) == len(ids) == len(schema["properties"])
    assert label_json.covered_json(answer(ids, "object"), ids, RFP, shape="object") == len(ids)


async def test_a_truncated_answer_keeps_the_units_it_finished(doc):
    for shape, cfg in (("array", ARRAY), ("object", OBJECT)):
        client = model(shape, cut_once=True)
        res = await run(doc, client, cfg)
        first = res.report["calls"][0]
        assert first["retries"] == 1 and "incomplete" in first["log"][0]
        assert res.labels == (await run(doc, model("array"))).labels


def test_invalid_or_cut_json_is_a_partial_answer_never_an_error():
    ids = ["p1.1", "p1.2", "p1.3"]
    full = answer(ids, "array")
    cut = full[: full.index('"p1.3"') + 10]
    assert label_json.covered_json(cut, ids, RFP, shape="array") == 2
    assert label_json.covered_json(answer(ids, "object")[:-5], ids, RFP, shape="object") == 2
    for junk in ("", "not json", "[]", '{"units": 3}', '{"units": [1, "x", {"id": 4}]}', '{"units": [{"id": "p1.1", "label": "ZZ"}]}'):
        assert label_json.covered_json(junk, ids, RFP, shape="array") == 0
    assert label_json.covered_json('{"p1.1": [], "p1.2": 4}', ids, RFP, shape="object") == 0


def test_repeated_and_unknown_ids_are_read_as_the_lines_are():
    ids = ["p1.1", "p1.2"]
    rows = [{"id": "p1.1", **unit_json("p1.1")}, {"id": "p9.9", **unit_json("p1.1")}, {"id": "p1.1", **unit_json("p1.4")}]
    text = json.dumps({"units": rows})
    assert [u for u, _ in label_json.read_entries(text, "array")] == ["p1.1", "p9.9", "p1.1"]
    assert label_json.parse_labels_json(text, ids, RFP, shape="array") == {"p1.1": (("D",), ())}  # the last one wins, p9.9 is not asked


def test_a_string_holding_brackets_does_not_confuse_the_cut():
    text = '{"units": [{"id": "p1.1", "label": "B", "also": "", "flags": [], "key": "", "value": "a } ] \\" {", "mentions": []}, {"id": "p1.2", "lab'
    assert [u for u, _ in label_json.read_entries(text, "array")] == ["p1.1"]


def test_the_cli_and_the_options_set_the_output():
    import argparse

    from fact_extractor import cli
    from fact_extractor.bid import process

    p = argparse.ArgumentParser()
    cli._extract_args(p)
    base = ["f.pdf", "--deal-id", "d"]
    assert cli._extract_config(p.parse_args(base)).output == "lines"
    cfg = cli._extract_config(p.parse_args([*base, "--output", "json", "--json-shape", "object"]))
    assert (cfg.output, cfg.json_shape) == ("json", "object")
    pb = RFP
    assert process.config_for(pb, process.Options(output="json", json_shape="object")).json_shape == "object"
    assert process.config_for(pb, process.Options()).output == "lines"


async def test_the_scripted_client_records_the_schema_it_was_asked_for(doc):
    client = model("object")
    await run(doc, client, OBJECT)
    req = next(r for r in client.requests if task_name(r) == "LABEL")
    assert req.schema is not None and req.schema["required"] == ids_of(req)
