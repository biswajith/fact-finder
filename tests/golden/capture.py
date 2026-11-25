"""Write the golden fixtures from the current code: `uv run python tests/golden/capture.py [kind ...]`.

Run it only on the untouched old code (phase 0 of the rewrite). Afterwards `pytest tests/golden` proves
that the code reproduces what was written. Never run it to make a failing golden test pass.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_old_matches as T  # noqa: E402

GZIP = {"tagging", "prompts", "prompts_summaries", "bid_build", "replay", "chat_turn"}


def main(kinds: list[str]) -> None:
    for kind in kinds or T.KINDS:
        data = getattr(T, f"produce_{kind}")()
        path = T.load.write(kind, data, gz=kind in GZIP)
        print(f"{path.name}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main(sys.argv[1:])
