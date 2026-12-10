"""Shared by the API tests: a bid in a temporary runs folder, the services built over scripted models, and an HTTP client on
the app (through ASGI, no socket). No model is called."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

import httpx
import pymupdf
from chatkit import ScriptedChat, summary_model
from ledger_kit import MORE, make_bid

from fact_extractor.api.app import create_app  # noqa: F401  (re-exported for the tests)
from fact_extractor.api.services import PageCache, Services
from fact_extractor.bid.jobs import Jobs
from fact_extractor.bid.manifest import Bid
from fact_extractor.chat import Planning
from fact_extractor.domain.units import BBox
from fact_extractor.ledger import Checker
from fact_extractor.llm import CallLog, ChatClient, CompletionClient, LLMClient, PictureClient
from fact_extractor.settings import Settings
from fact_extractor.store import Layout
from fact_extractor.chat.holder import ModelHolder

PDF_DOCUMENT = {"no": 1, "doc_id": "doc", "file": "1_doc.pdf", "file_name": "doc.pdf", "result": "r1", "status": "extracted",
                "confirmed": True}
PNG = b"\x89PNG\r\n\x1a\nscripted"


def make_pdf(path: Path, pages: int = 3) -> None:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 100), f"Page {i + 1} text")
    doc.save(str(path))
    doc.close()


class FakeRenderer:
    """Draws no page: gives a fixed PNG and records what it was asked for."""

    def __init__(self) -> None:
        self.calls: list[tuple[Path, int, Sequence[BBox | None]]] = []

    def render(self, pdf: Path, page: int, boxes: Sequence[BBox | None]) -> bytes:
        if not 1 <= page <= 3:
            raise IndexError(page)
        self.calls.append((pdf, page, boxes))
        return PNG


class ScriptedModels:
    """The bid's own models, scripted: `reader_client` reads documents, `small_client` answers the short calls (None: no key)."""

    def __init__(self, reader_client: LLMClient | None = None, small_client: LLMClient | None = None,
                 holder: ModelHolder | None = None, picture_client: PictureClient | None = None) -> None:
        self.reader_client, self.small_client, self.picture_client = reader_client, small_client, picture_client
        self.holder = holder or ModelHolder(summary_model())

    def pictures(self, model: str | None, log: CallLog) -> PictureClient | None:
        return self.picture_client  # None: pictures stay unread (tests/extract/test_picture_reading.py reads them)

    def reader(self, model: str | None) -> LLMClient:
        from fact_extractor.llm import ModelUnavailable

        if self.reader_client is None:
            raise ModelUnavailable(f"{self.key_name} is not set")
        return self.reader_client

    def small(self) -> LLMClient | None:
        return self.small_client

    @property
    def key_name(self) -> str:
        return "OPENAI_API_KEY"

    def completion(self, log: CallLog) -> CompletionClient:
        return self.holder.model


def make_services(root: Path, *, chat: ChatClient | None = None, planning: Planning | None = None, checker: Checker | None = None,
                  models: ScriptedModels | None = None, renderer: FakeRenderer | None = None, static: Path | None = None,
                  holder: ModelHolder | None = None, settings: Settings | None = None) -> Services:
    wired = models or ScriptedModels()
    return Services(
        layout=Layout(root), holder=holder or wired.holder, chat=chat or ScriptedChat(["hi"]), planning=planning,
        checker=checker, jobs=Jobs(), models=wired, renderer=renderer or FakeRenderer(),
        static=static or root.parent / "no-static", pages=PageCache(2), settings=settings)


def client(app) -> httpx.AsyncClient:  # type: ignore[no-untyped-def]
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1")


def bid_with_pdf(tmp_path: Path, facts: list[dict] | None = None, name: str = "b1") -> Bid:  # type: ignore[type-arg]
    """A bid `name` built from `facts` (MORE) with one document that has a three-page PDF."""
    bid = make_bid(tmp_path, MORE if facts is None else facts, name=name, documents=[PDF_DOCUMENT])
    bid.paths.files.mkdir(parents=True, exist_ok=True)
    make_pdf(bid.paths.file("1_doc.pdf"))
    return bid


def settings_for(root: Path, **kw: object) -> Settings:
    return Settings(runs_dir=root, **kw)  # type: ignore[arg-type]


async def run_finished(c: httpx.AsyncClient, base: str, cid: str) -> dict:
    """The run of conflict `cid` once it is no longer queued or running; fails after 3 s."""
    for _ in range(300):
        run = next(x for x in (await c.get(f"{base}/conflicts")).json() if x["id"] == cid)["run"]
        if run and run["status"] not in ("queued", "running"):
            return run
        await asyncio.sleep(0.01)
    raise AssertionError("the run did not end")
