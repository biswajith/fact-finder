"""Make a runs folder holding the golden Durham bid (call 1, deal notes 2, RFP 3), built, with no model call.

    uv run python scripts/golden_store.py runs-golden
    OPENAI_API_KEY= uv run fact-extractor eval chat evals/chat/durham.yaml --store runs-golden --list

`evals/chat/durham.yaml` names facts by those document numbers, which the bids of `runs/` and `runs-live/` do not have. The
folder is the one `web/e2e/server.py` serves its tests from (`tests/fixtures/golden`), so the cases measure the same bid
everywhere. The folder is made new each time, and only a folder this script made (it holds `.golden-store`) is replaced.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "tests" / "fixtures" / "golden")]

import load  # noqa: E402  (tests/fixtures/golden/load.py)

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

MARK = ".golden-store"


def make(dest: Path) -> Path:
    """The runs folder `dest` (made new), holding the built golden Durham bid; returns it."""
    if dest.exists():
        if not (dest / MARK).is_file():
            raise SystemExit(f"{dest} exists and was not made by this script: it is not replaced")
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    (dest / MARK).write_text("made by scripts/golden_store.py\n", encoding="utf-8")
    tmp = dest / "_tmp"
    runs = load.new_runs_copy(tmp)
    for item in runs.iterdir():
        shutil.move(str(item), dest / item.name)
    shutil.rmtree(tmp)
    build(Bid(Layout(dest), "durham"))
    return dest


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(make(Path(sys.argv[1])))
