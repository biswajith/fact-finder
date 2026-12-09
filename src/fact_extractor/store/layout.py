"""Where everything lives under the runs folder.

    runs/
      _bids/<bid>/
        bid.json            the manifest: documents, speakers, order
        overview.json       the Overview card layout, once the team customised it
        widgets.json        the Overview widgets of this bid: its own, the library's it shows, what was written for each
        files/              the uploaded files
        build/              facts.json, conflicts.json, report.json: rebuilt from the documents, never edited
        answers/            groups.json, pairs.json, breaches.json, matrix.json: the model's answers about the whole bid
        ledger/             corrections.jsonl (the customer's changes)
        chat/               one <session>.jsonl a conversation, current.json, writeups/<id>.json (the chat's write-ups), tables/<id>.json (widget tables), charts/<id>.json,
                            calendars/<id>.json (the chat's calendars),
                            outlines/<id>.json (proposal outlines),
                            vectors/<model>-<dims>.npz (the facts by meaning)
      _docs/
        index.json          result key -> result folder
        index.lock          held while index.json is changed: two readings never drop each other's row
        <doc>/<result>/     meta.json, units.json, labels.json, facts.json, report.json, relations.json,
                            alignment.json, source.<ext>
      _pictures/
        <version>/<hash>.json   the model's reading of one picture, by the hash of its image: read once, reused
      _widgets/
        library.json        the Overview widgets every bid can add
      _chats/
        home/               the Bids-page chat: current.json, one <session>.jsonl a conversation

Every name that comes from outside is checked: one that would leave its folder raises `UnsafePath`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .fs import check_name, safe_join, safe_name

BIDS = "_bids"
DOCS = "_docs"
PICTURES = "_pictures"
WIDGETS = "_widgets"
CHATS = "_chats"


@dataclass(frozen=True)
class BidPaths:
    folder: Path

    @property
    def manifest(self) -> Path:
        return self.folder / "bid.json"

    @property
    def overview(self) -> Path:
        """How the bid's Overview is laid out: a view preference kept apart from the manifest."""
        return self.folder / "overview.json"

    @property
    def overview_plan(self) -> Path:
        """How the assistant laid out the bid's Overview: role, whether the reader arranged it, why each card is there."""
        return self.folder / "overview-plan.json"

    @property
    def widgets(self) -> Path:
        """The bid's Overview widgets: its own definitions, the library ones it shows, and what was written for each."""
        return self.folder / "widgets.json"

    @property
    def files(self) -> Path:
        return self.folder / "files"

    def file(self, name: str) -> Path:
        """An uploaded file of the bid, by its stored name."""
        return safe_join(self.files, check_name(name))

    @property
    def build(self) -> Path:
        return self.folder / "build"

    @property
    def facts(self) -> Path:
        return self.build / "facts.json"

    @property
    def conflicts(self) -> Path:
        return self.build / "conflicts.json"

    @property
    def report(self) -> Path:
        return self.build / "report.json"

    @property
    def answers(self) -> Path:
        return self.folder / "answers"

    @property
    def groups(self) -> Path:
        return self.answers / "groups.json"

    @property
    def pairs(self) -> Path:
        return self.answers / "pairs.json"

    @property
    def breaches(self) -> Path:
        """The RULES call's answer: which of our plans break which buyer rules (bid/breaches.py)."""
        return self.answers / "breaches.json"

    @property
    def matrix(self) -> Path:
        return self.answers / "matrix.json"

    @property
    def ledger(self) -> Path:
        return self.folder / "ledger"

    @property
    def conflict_runs(self) -> Path:
        """The runs that applied a customer's answer to a conflict (chat/conflict_runs.py): one record and one log each."""
        return self.ledger / "conflict-runs"

    def conflict_run(self, run_id: str) -> Path:
        """The record of one such run, by its ID."""
        return safe_join(self.conflict_runs, check_name(f"{run_id}.json"))

    def conflict_run_log(self, run_id: str) -> Path:
        """The conversation of one such run, by its ID."""
        return safe_join(self.conflict_runs, check_name(f"{run_id}.log.jsonl"))

    @property
    def corrections(self) -> Path:
        return self.ledger / "corrections.jsonl"

    @property
    def chat(self) -> Path:
        return self.folder / "chat"

    @property
    def writeups(self) -> Path:
        return self.chat / "writeups"

    def writeup(self, writeup_id: str) -> Path:
        """A summary the chat wrote (DECISIONS 9.36), by its ID."""
        return safe_join(self.writeups, check_name(f"{writeup_id}.json"))

    @property
    def tables(self) -> Path:
        return self.chat / "tables"

    def table(self, table_id: str) -> Path:
        """A table written for an Overview widget, by its ID."""
        return safe_join(self.tables, check_name(f"{table_id}.json"))

    @property
    def outlines(self) -> Path:
        return self.chat / "outlines"

    def outline(self, outline_id: str) -> Path:
        """An outline of the proposal, by its ID."""
        return safe_join(self.outlines, check_name(f"{outline_id}.json"))

    @property
    def charts(self) -> Path:
        return self.chat / "charts"

    def chart(self, chart_id: str) -> Path:
        """A chart the chat drew, by its ID."""
        return safe_join(self.charts, check_name(f"{chart_id}.json"))

    @property
    def calendars(self) -> Path:
        return self.chat / "calendars"

    def calendar(self, calendar_id: str) -> Path:
        """A calendar the chat made, by its ID."""
        return safe_join(self.calendars, check_name(f"{calendar_id}.json"))

    def vectors(self, model: str, dimensions: int) -> Path:
        """The vectors of the bid's facts for the chat's search by meaning (chat/vectors.py), per embedding model."""
        return safe_join(self.chat / "vectors", check_name(f"{model}-{dimensions}.npz"))

    def session(self, session_id: str) -> Path:
        """The log of one chat session."""
        return safe_join(self.chat, check_name(session_id) + ".jsonl")


@dataclass(frozen=True)
class ResultPaths:
    folder: Path

    @property
    def meta(self) -> Path:
        return self.folder / "meta.json"

    @property
    def units(self) -> Path:
        return self.folder / "units.json"

    @property
    def labels(self) -> Path:
        return self.folder / "labels.json"

    @property
    def facts(self) -> Path:
        return self.folder / "facts.json"

    @property
    def report(self) -> Path:
        return self.folder / "report.json"

    @property
    def relations(self) -> Path:
        return self.folder / "relations.json"

    @property
    def alignment(self) -> Path:
        return self.folder / "alignment.json"

    def source(self, file_name: str) -> Path:
        return safe_join(self.folder, check_name(file_name))


@dataclass(frozen=True)
class Layout:
    """The runs folder."""

    root: Path

    @property
    def bids(self) -> Path:
        return self.root / BIDS

    def bid(self, bid_id: str) -> BidPaths:
        return BidPaths(safe_join(self.bids, check_name(bid_id)))

    def bid_ids(self) -> list[str]:
        """The bids that have a manifest, by name."""
        if not self.bids.is_dir():
            return []
        return sorted(p.name for p in self.bids.iterdir() if (p / "bid.json").is_file())

    @property
    def home_chat(self) -> Path:
        """The Bids-page chat's conversation: the same files as a bid's `chat/`, kept apart from every bid."""
        return self.root / CHATS / "home"

    @property
    def docs(self) -> Path:
        return self.root / DOCS

    @property
    def index(self) -> Path:
        return self.docs / "index.json"

    @property
    def index_lock(self) -> Path:
        """Held while the results index is changed (`store.fs.locked`)."""
        return self.docs / "index.lock"

    @property
    def library(self) -> Path:
        """The Overview widgets every bid can add."""
        return self.root / WIDGETS / "library.json"

    def picture_reading(self, version: str, image_hash: str) -> Path:
        """Where the reading of one picture is kept, by the reading version and the hash of the image."""
        return safe_join(self.root / PICTURES, check_name(version), check_name(f"{image_hash}.json"))

    def doc_folder(self, doc_id: str) -> Path:
        """The folder of a document's results; the name is made safe, the index keeps the true document ID."""
        return safe_join(self.docs, safe_name(doc_id))

    def result(self, doc_id: str, result_id: str) -> ResultPaths:
        return ResultPaths(safe_join(self.doc_folder(doc_id), check_name(result_id)))
