"""The server the Playwright tests run against: the real API and the built frontend, over a scratch copy of the golden Durham
bid, with scripted models and no API key. No model is called.

    uv run python web/e2e/server.py --port 8797 --root web/e2e/.scratch

The scratch folder is made new each time the server starts. Never use the port of a real server (8765).
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "tests"), str(REPO / "tests" / "fixtures" / "golden")]

import load  # noqa: E402  (tests/fixtures/golden/load.py: the Durham bid in the layout the API reads)
import uvicorn  # noqa: E402
from apikit import ScriptedModels, create_app, make_services, settings_for  # noqa: E402
from apikit_bids import fake_checker, handler, small_model  # noqa: E402
from conftest import ScriptedClient  # noqa: E402

from fact_extractor.api.services import STATIC, MupdfRenderer  # noqa: E402
from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

FORBIDDEN_PORT = 8765


def scratch_runs(root: Path) -> Path:
    """A new runs folder under `root` holding the Durham bid, built."""
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    runs = load.new_runs_copy(root)
    build(Bid(Layout(runs), "durham"))
    return runs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.port == FORBIDDEN_PORT:
        raise SystemExit("port 8765 is for a real server")
    runs = scratch_runs(args.root.resolve())
    models = ScriptedModels(ScriptedClient(handler), ScriptedClient(small_model))
    services = make_services(runs, models=models, checker=fake_checker(), static=STATIC, renderer=MupdfRenderer())
    uvicorn.run(create_app(settings_for(runs), services), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
