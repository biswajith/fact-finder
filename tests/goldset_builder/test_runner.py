"""A run builds a golden dataset from the example sources and writes what a person reviews."""

import json
import shutil
from pathlib import Path

from goldset.config import Config
from goldset.runner import run

from .fakes import ScriptedBrain

EX = Path(__file__).parent.parent.parent / "examples" / "goldset"


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


async def test_a_run_writes_the_records_the_coverage_and_the_report(tmp_path: Path) -> None:
    folder = tmp_path / "runs" / "2026-10-26_000000"
    await run(EX / "sources", EX / "prompts", folder, cfg=Config(), brain=ScriptedBrain(), log=lambda _: None)
    golden, human = _read_jsonl(folder / "golden.jsonl"), _read_jsonl(folder / "needs_human.jsonl")
    corrected = sum(1 for g in golden if g["provenance"]["attempts"] > 1 or g["provenance"]["adjudicated"])
    assert (len(golden), corrected, len(human)) == (4, 3, 1)
    coverage = json.loads((folder / "coverage.json").read_text())
    covered, total = sum(x["covered"] for x in coverage.values()), sum(x["total"] for x in coverage.values())
    assert total and 0 < covered / total <= 1
    assert (folder / "report.md").read_text().strip()
    shutil.rmtree(folder)
