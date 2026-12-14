"""The written shape of a stored fact (`domain/stored_fact.py`) against what extraction writes and what the fixtures hold."""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from conftest import ScriptedClient, task_name
from pydantic import TypeAdapter, ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "harbor"))
import harbor  # noqa: E402  (tests/fixtures/harbor/harbor.py)
import load  # noqa: E402  (tests/fixtures/golden/load.py)

from fact_extractor import playbooks  # noqa: E402
from fact_extractor.domain.stored_fact import ExtractedFact, OlderExtractedFact  # noqa: E402
from fact_extractor.domain.types import Json  # noqa: E402
from fact_extractor.extract import Config, Job, extract  # noqa: E402
from fact_extractor.llm import Request  # noqa: E402

LABELS = {  # id -> the rest of its LABEL line: label, flags, key=value, mentions
    "p1.1": "B", "p1.3": "D||proposal.due=2027-03-03", "p2.1": "R", "p2.2": "R|risk", "p2.t1r2": "R|||Jane Roe; Help Desk",
    "p3.1": "S", "p3.2": "X+D",
}
STATEMENTS = {"p1.3": "Proposals due: 2027-03-03 17:00 Eastern", "p2.2": "Provide 24/7 support|p2.1"}  # p2.2 names p2.1: a `uses`


def _client() -> ScriptedClient:
    def handler(req: Request) -> str:
        kind = task_name(req)
        if kind == "CHECK":
            return "Q|The due date differs|Due 2027-03-03|p1.3|Due 2027-03-05|p3.2|\nEND|1\n"
        if kind == "XREF":
            return "END|0\n"
        ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
        table = LABELS if kind == "LABEL" else STATEMENTS
        return "\n".join(f"{i}|{table.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"

    return ScriptedClient(handler)


def _problems(fact: Mapping[str, Json], shape: type[ExtractedFact]) -> list[str]:
    """What is wrong with one stored fact against `shape`: fields missing, fields nobody writes, a wrong type."""
    names = set(fact)
    required: frozenset[str] = shape.__required_keys__
    optional: frozenset[str] = shape.__optional_keys__
    out = [f"missing {n}" for n in sorted(required - names)]
    out += [f"unknown {n}" for n in sorted(names - required - optional)]
    if not out:
        try:
            TypeAdapter(shape).validate_python(fact, strict=True)
        except ValidationError as e:
            out.append(str(e))
    return out


async def test_every_fact_an_extraction_writes_has_exactly_the_written_fields(doc) -> None:
    result = await extract(doc, playbooks.load("rfp"), _client(), job=Job("d", Config(backoff_base=0, warmup_timeout=1)))
    facts = result.facts
    assert {"LABEL", "CHECK"} <= {str(f["origin"]) for f in facts}
    assert all(any(n in f for f in facts) for n in ("key", "value", "key_votes", "playbook", "mentions", "uses", "sides"))
    assert [(f["fact_id"], _problems(f, ExtractedFact)) for f in facts if _problems(f, ExtractedFact)] == []


@pytest.mark.parametrize("bid", ["durham", "harbor"])
def test_the_stored_fixture_facts_have_the_written_fields_or_older_ones(tmp_path: Path, bid: str) -> None:
    if bid == "durham":
        runs = load.new_runs_copy(tmp_path)
    else:
        runs = tmp_path / "runs"
        harbor.install(runs)
    stored = [(p.parent.name, f) for p in sorted((runs / "_docs").glob("*/*/facts.json"))
              for f in json.loads(p.read_text(encoding="utf-8"))]
    assert stored
    assert [(where, f["fact_id"], _problems(f, OlderExtractedFact)) for where, f in stored if _problems(f, OlderExtractedFact)] == []


def test_a_field_the_schema_does_not_name_is_reported() -> None:
    assert _problems({"x": 1}, ExtractedFact)[-1] == "unknown x"
