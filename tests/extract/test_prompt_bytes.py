"""Every call the new extraction code makes sends the bytes the old code sent: the request bodies are pinned whole by
`tests/golden/test_old_matches.py::test_prompts_match` (the recording in `tests/fixtures/golden/prompts.json.gz`). Here
is the one property of them that matters for the cache: a round-one call has the system, the document and the cache key
of its prefix.
"""

import sys
from functools import lru_cache
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "golden"))

import test_old_matches as golden  # noqa: E402


@lru_cache(maxsize=1)
def built() -> dict:
    return golden.produce_prompts()


@pytest.mark.parametrize("kind", ("LABEL", "STATE", "CHECK", "XREF"))
def test_a_round_one_call_has_the_system_the_document_and_the_cache_key_of_its_prefix(kind: str) -> None:
    bodies = built()[kind]["requests"]
    assert bodies and len({(b["system"], b["document"], b["cache_key"]) for b in bodies}) == 1
    assert bodies[0]["cache_key"].startswith("fx-") and bodies[0]["task"].startswith(f"TASK {kind}")
