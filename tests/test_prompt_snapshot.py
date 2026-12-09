"""What the package sends to a model, pinned byte for byte (tests/fixtures/prompts/, written by
tests/prompt_snapshot/update.py). A changed prompt fails here: if the change is meant, run the update script and read the
diff. This pins the assembled text; a text sent exactly as its markdown file holds is pinned by the file."""

from __future__ import annotations

import pytest
from prompt_snapshot.build import build
from prompt_snapshot.update import stored

BUILT = build()
STORED = stored()


def test_the_snapshot_names_every_prompt_and_nothing_else() -> None:
    assert sorted(BUILT) == sorted(STORED), "run tests/prompt_snapshot/update.py if a prompt was added or removed on purpose"


@pytest.mark.parametrize("name", sorted(BUILT))
def test_a_prompt_is_sent_as_pinned(name: str) -> None:
    assert BUILT[name] == STORED.get(name), f"{name} changed; run tests/prompt_snapshot/update.py if that is meant"
