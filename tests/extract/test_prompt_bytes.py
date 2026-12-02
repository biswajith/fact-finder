"""Every call the new extraction code makes sends the bytes the old code sent
(25f8f7c:docs/rewrite/steps/03-extract.md, gate).

`tests/fixtures/golden/prompts.json.gz` holds the exact request bodies (system, document, task, effort, token cap and
cache key) of each call kind with the input that produced it, recorded from the code before the rewrite. The producer
in `tests/golden/test_old_matches.py` builds them again through the new code; they must be equal. The only kinds that
are no longer made are the per-document GROUP and BRIEF (grouping and summaries moved out of the extraction).
"""

import sys
from functools import lru_cache
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "golden"))
sys.path.insert(0, str(HERE.parent / "fixtures" / "golden"))

import load  # noqa: E402
import test_old_matches as golden  # noqa: E402

EXTRACTION = ("LABEL", "STATE", "CHECK", "XREF", "WHO", "SPEAKERS", "CLASSIFY")
GONE = ("GROUP", "BRIEF")
OTHERS = ("RELATE", "BID_GROUP", "BID_PAIRS", "CONSISTENCY", "FEEDBACK", "WIRE")


@lru_cache(maxsize=1)
def built() -> dict:
    return golden.produce_prompts()


@lru_cache(maxsize=1)
def recorded() -> dict:
    return load.read("prompts")


@pytest.mark.parametrize("kind", EXTRACTION + OTHERS)
def test_the_request_bodies_of_a_call_kind_are_the_recorded_ones(kind: str) -> None:
    assert built()[kind] == golden.as_prompted_now(recorded())[kind]  # with the intended differences since the recording


@pytest.mark.parametrize("kind", ("LABEL", "STATE", "CHECK", "XREF"))
def test_a_round_one_call_has_the_system_the_document_and_the_cache_key_of_its_prefix(kind: str) -> None:
    bodies = built()[kind]["requests"]
    assert bodies and len({(b["system"], b["document"], b["cache_key"]) for b in bodies}) == 1
    assert bodies[0]["cache_key"].startswith("fx-") and bodies[0]["task"].startswith(f"TASK {kind}")


def test_only_the_per_document_group_and_brief_are_gone() -> None:
    assert set(recorded()) - set(built()) == set(GONE)
    assert set(built()) - set(recorded()) == set()
