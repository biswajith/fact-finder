"""What the API is built from. `create_app` takes these, so a test hands in scripted models and a real run hands in the
provider's: no route reaches for a global."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..bid.jobs import Jobs
from ..bid.manifest import Bid, release_interrupted
from ..chat import Agent, Planning
from ..chat.card_runner import CardRunner
from ..chat.conflict_runner import ConflictRunner
from ..chat.conflict_runs import interrupt_all
from ..chat.holder import ModelHolder
from ..chat.judge import planning_from
from ..chat.vectors import Vectors, vectors_from
from ..domain.units import BBox
from ..ledger import Checker, Ledger
from ..llm import CallLog, ChatClient, CompletionClient, DecisionsClient, LLMClient, ModelUnavailable, OpenAIDecisionsClient, PictureClient, providers
from ..read import mupdf
from ..settings import DEFAULT_CARD_SLOTS, Settings
from ..store import Layout

STATIC = Path(__file__).parent / "static"


class Models(Protocol):
    """The clients the bid's own work asks for: the reading model of a job, and the small one for a short call (the type of a
    new file, who is on which side)."""

    def reader(self, model: str | None) -> LLMClient: ...

    def pictures(self, model: str | None, log: CallLog) -> PictureClient | None:
        """The client a job reads pictures with (DECISIONS 1.15); None leaves them unread."""
        ...

    def small(self) -> LLMClient | None: ...

    @property
    def key_name(self) -> str:
        """The environment variable of the model key, for the message when it is not set."""
        ...

    def completion(self, log: CallLog) -> CompletionClient:
        """The plain-completion model one job works with (the roles of the documents). A model client is tied to the event
        loop it first runs in, and a job's loop ends with the job, so the real one is made new for each job."""
        ...


class PageRenderer(Protocol):
    def render(self, pdf: Path, page: int, boxes: Sequence[BBox | None]) -> bytes: ...


class MupdfRenderer:
    def render(self, pdf: Path, page: int, boxes: Sequence[BBox | None]) -> bytes:
        return mupdf.render_page(pdf, page, boxes)


class ProviderModels:
    """The real clients. The small one exists only when a key is set."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def key_name(self) -> str:
        return self.settings.api_key_name

    def reader(self, model: str | None) -> LLMClient:
        if not self.settings.has_api_key:
            raise ModelUnavailable(f"{self.key_name} is not set")
        return providers.reader(self.settings, model)

    def pictures(self, model: str | None, log: CallLog) -> PictureClient | None:
        return providers.picture(self.settings, model, log=log) if self.settings.has_api_key else None

    def completion(self, log: CallLog) -> CompletionClient:
        return providers.completion(self.settings, log=log)

    def small(self) -> LLMClient | None:
        return providers.reader(self.settings) if self.settings.has_api_key else None


class PageCache:
    """The most recent page images, so scrolling back and forth does not draw a page twice."""

    def __init__(self, size: int = 32) -> None:
        self.size = size
        self._png: OrderedDict[tuple[str, int, int, str], bytes] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple[str, int, int, str]) -> bytes | None:
        with self._lock:
            found = self._png.get(key)
            if found is not None:
                self._png.move_to_end(key)
            return found

    def put(self, key: tuple[str, int, int, str], png: bytes) -> None:
        with self._lock:
            self._png[key] = png
            while len(self._png) > self.size:
                self._png.popitem(last=False)


class Ledgers:
    """One `Ledger` for each bid, kept so its replayed state is shared between requests."""

    def __init__(self, checker: Checker | None) -> None:
        self.checker = checker
        self._by_folder: dict[Path, Ledger] = {}
        self._lock = threading.Lock()

    def of(self, bid: Bid) -> Ledger:
        key = bid.folder.resolve()
        with self._lock:
            return self._by_folder.setdefault(key, Ledger(bid, self.checker))


@dataclass(frozen=True)
class Services:
    layout: Layout
    holder: ModelHolder  # the plain-completion model of the chat's tools, and the word that facts or conflicts changed
    chat: ChatClient
    planning: Planning | None
    checker: Checker | None
    jobs: Jobs
    models: Models
    renderer: PageRenderer
    static: Path = STATIC
    vectors: Vectors | None = None  # the chat's search by meaning; None: words only
    ledgers: Ledgers = field(init=False)
    pages: PageCache = field(default_factory=PageCache)
    settings: Settings | None = None  # what the card runner's turns read; None: from the environment
    decisions: DecisionsClient | None = None  # the card runner asks it which cards a fact the team added belongs in; None: not asked
    cards: CardRunner = field(init=False)  # writes the Overview's cards (chat/card_runner.py)
    conflict_runs: ConflictRunner = field(init=False)  # applies a customer's answer to a conflict (chat/conflict_runner.py)

    def __post_init__(self) -> None:
        object.__setattr__(self, "ledgers", Ledgers(self.checker))
        object.__setattr__(self, "cards", CardRunner(self.ledgers.of, self.card_agent,
                                                     slots=self.settings.card_slots if self.settings else DEFAULT_CARD_SLOTS,
                                                     decisions=self.decisions))
        object.__setattr__(self, "conflict_runs", ConflictRunner(self.ledgers.of, self.card_agent,
                                                                 on_written=self.cards.queue_after_conflict))
        self.holder.on_change = lambda ledger: self.cards.notify_change(ledger.bid)

    def changed(self, ledger: Ledger) -> None:
        """A route wrote to the ledger: tell the card runner, so the cards that went stale are written again. Called on the event
        loop, after the write (after the await when the write ran in a worker thread)."""
        self.holder.notify_change(ledger)

    def card_agent(self, ledger: Ledger) -> Agent:
        """The services a card's turn works with: the chat's own."""
        return Agent(ledger, self.holder, self.chat, self.planning, self.checker, self.settings, vectors=self.vectors,
                     reading=self.jobs.running(ledger.bid.bid_id))


def real_services(settings: Settings) -> Services:
    """The services of the running app: the provider's chat and models, the Decisions-based plan judge and consistency check.
    Documents a stopped server left half-read are marked failed first (`release_interrupted`), and so are conflict runs it left going."""
    release_interrupted(Layout(settings.runs_dir))
    interrupt_all(Layout(settings.runs_dir))
    decisions = OpenAIDecisionsClient(settings.decisions_model)
    return Services(
        layout=Layout(settings.runs_dir), holder=ModelHolder(settings=settings), chat=providers.chat(settings),
        planning=planning_from(settings), checker=Checker(decisions), jobs=Jobs(), models=ProviderModels(settings),
        renderer=MupdfRenderer(), vectors=vectors_from(settings), settings=settings,
        decisions=decisions if settings.has_openai_key else None,
    )


__all__ = ["Ledgers", "Models", "MupdfRenderer", "PageCache", "ProviderModels", "PageRenderer", "STATIC", "Services", "real_services"]
