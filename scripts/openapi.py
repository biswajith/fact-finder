"""Write the app's OpenAPI schema to a file (or stdout): the source of the frontend's generated types (`npm --prefix web run
gen:types`). The app is built over fake services, so nothing is read and no model is called.

    uv run python scripts/openapi.py web/openapi.json
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from fact_extractor.api.app import create_app
from fact_extractor.api.services import PageCache, Services
from fact_extractor.bid.jobs import Jobs
from fact_extractor.domain.units import BBox
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.llm import CallLog, CompletionClient, LLMClient, Scripted
from fact_extractor.settings import Settings
from fact_extractor.store import Layout


class FakeModels:
    def reader(self, model: str | None) -> LLMClient:
        return Scripted()

    def small(self) -> LLMClient | None:
        return None

    def pictures(self, model: str | None, log: CallLog) -> None:
        return None

    def completion(self, log: CallLog) -> CompletionClient:
        return Scripted()


class FakeRenderer:
    def render(self, pdf: Path, page: int, boxes: Sequence[BBox | None]) -> bytes:
        return b""


def schema() -> dict[str, object]:
    root = Path(tempfile.gettempdir()) / "fact-extractor-openapi"
    services = Services(layout=Layout(root), holder=ModelHolder(Scripted()), chat=Scripted(), planning=None, checker=None,
                        jobs=Jobs(), models=FakeModels(), renderer=FakeRenderer(), pages=PageCache())
    return dict(create_app(Settings(runs_dir=root), services).openapi())


def main(argv: Sequence[str]) -> int:
    text = json.dumps(schema(), indent=2, sort_keys=True) + "\n"
    if argv:
        Path(argv[0]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
