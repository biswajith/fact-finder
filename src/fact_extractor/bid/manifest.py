"""The bid's manifest, `bid.json`: the documents, their type, number and date, who speaks, and the order of precedence.

A document is read once and its result stored under `_docs/`; the manifest names that result (`result`), so the bid
builds from the very result it was extracted with even after another one is stored beside it. Methods that change the
manifest hold the bid's lock, so two threads of one process do not overwrite each other's change.
"""

from __future__ import annotations

import re
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..domain.records import Rec, flag, items, number, rec_list, sub, text
from ..domain.types import Json
from ..store import BidPaths, Layout, atomic_write, check_name, read_json, write_json
from . import labels

SIDES = ("buyer", "ours", "other", "unknown")  # other: a named party that is neither the buyer nor us
_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def stamp(seconds: float | None = None) -> str:
    """A UTC time as the ledger writes it, `2026-12-05T09:29:34Z`; now when no time is given."""
    when = datetime.now(timezone.utc) if seconds is None else datetime.fromtimestamp(seconds, timezone.utc)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "bid"


def valid_date(value: str) -> bool:
    """Whether `value` is a real calendar date written YYYY-MM-DD."""
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        return False
    return bool(_ISO.match(value))


@dataclass
class Speaker:
    id: str
    name: str
    side: str = ""  # what the user confirmed; "" until then
    proposed: str = "unknown"
    why: str = "none"
    organisation: str = ""
    title: str = ""
    note: str = ""
    acts_for: str = ""

    def to_json(self) -> Rec:
        return {"id": self.id, "name": self.name, "side": self.side, "proposed": self.proposed, "why": self.why,
                "organisation": self.organisation, "title": self.title, "note": self.note, "acts_for": self.acts_for}

    @classmethod
    def from_json(cls, raw: Rec) -> Speaker:
        return cls(text(raw, "id"), text(raw, "name"), text(raw, "side"), text(raw, "proposed", "unknown"),
                   text(raw, "why", "none"), text(raw, "organisation"), text(raw, "title"), text(raw, "note"),
                   text(raw, "acts_for"))


def _opt_int(raw: Rec, key: str) -> int | None:
    value = raw.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _opt_text(raw: Rec, key: str) -> str | None:
    value = raw.get(key)
    return value if isinstance(value, str) and value != "" else None


@dataclass
class BidDocument:
    no: int  # the upload sequence; never changes
    doc_id: str
    file: str  # the stored name under the bid's files/
    file_name: str  # the name it was uploaded as
    sha256: str
    pages: int = 0
    proposed: Rec = field(default_factory=dict)
    playbook: str = "rfp"
    issue_number: int | None = None
    issue_date: str | None = None
    confirmed: bool = False
    previous: str | None = None
    speakers: list[Speaker] = field(default_factory=list)
    speakers_confirmed: bool = False
    voices: dict[str, str] | None = None  # who speaks each unit of a call; None until read
    speakers_model: Rec | None = None
    result: str = ""  # the stored result this document was extracted to; "" until it is
    status: str = "uploaded"  # uploaded, confirmed, extracting, extracted, failed
    error: str = ""
    label: str = ""  # the short name a person reads ("RFP", "Addendum 1"); see `labels`
    prompts: dict[str, str] = field(default_factory=dict)  # which wording gave each kept model answer: classify, who, speakers
    added_at: str = ""  # when the entry was added to the bid (UTC, `stamp`); "" for a bid made before this was kept

    @property
    def done(self) -> bool:
        return bool(self.result) or self.status in ("extracting", "extracted")

    def to_json(self) -> Rec:
        out: Rec = {
            "no": self.no, "doc_id": self.doc_id, "file": self.file, "file_name": self.file_name, "sha256": self.sha256,
            "pages": self.pages, "proposed": dict(self.proposed), "playbook": self.playbook,
            "issue_number": self.issue_number, "issue_date": self.issue_date, "confirmed": self.confirmed,
            "previous": self.previous, "speakers": [s.to_json() for s in self.speakers],
            "speakers_confirmed": self.speakers_confirmed, "voices": dict(self.voices) if self.voices is not None else None,
            "result": self.result, "status": self.status, "error": self.error,
            "label": self.label,
        }
        if self.speakers_model is not None:
            out["speakers_model"] = self.speakers_model
        if self.prompts:
            out["prompts"] = dict(self.prompts)
        if self.added_at:
            out["added_at"] = self.added_at
        return out

    @classmethod
    def from_json(cls, raw: Rec) -> BidDocument:
        voices = raw.get("voices")
        model = raw.get("speakers_model")
        return cls(
            number(raw, "no"), text(raw, "doc_id"), text(raw, "file"), text(raw, "file_name"), text(raw, "sha256"),
            number(raw, "pages"), sub(raw, "proposed"), text(raw, "playbook", "rfp"), _opt_int(raw, "issue_number"),
            _opt_text(raw, "issue_date"), flag(raw, "confirmed"), _opt_text(raw, "previous"),
            [Speaker.from_json(s) for s in rec_list(raw.get("speakers"))], flag(raw, "speakers_confirmed"),
            {k: v for k, v in voices.items() if isinstance(v, str)} if isinstance(voices, dict) else None,
            model if isinstance(model, dict) else None, text(raw, "result"), text(raw, "status", "uploaded"), text(raw, "error"),
            text(raw, "label"), {k: v for k, v in sub(raw, "prompts").items() if isinstance(v, str)},
            text(raw, "added_at"),
        )


@dataclass
class Manifest:
    bid_id: str
    name: str
    deal_id: str
    created: str = ""
    customer: str = ""
    due: str | None = None
    team: list[Rec] = field(default_factory=list)
    precedence: list[str] | None = None
    documents: list[BidDocument] = field(default_factory=list)
    pinned: bool = False  # starred on the Bids list; a manifest written before this was kept reads as false
    due_set_at: str = ""  # when `due` was typed (UTC, `stamp`); "" when it was not kept: the typed date then always wins

    def to_json(self) -> Rec:
        precedence: Json = [*self.precedence] if self.precedence is not None else None
        return {"bid_id": self.bid_id, "name": self.name, "deal_id": self.deal_id, "created": self.created,
                "customer": self.customer, "due": self.due, "team": [dict(t) for t in self.team],
                "precedence": precedence, "documents": [d.to_json() for d in self.documents], "pinned": self.pinned,
                "due_set_at": self.due_set_at}

    @classmethod
    def from_json(cls, raw: Rec) -> Manifest:
        order = raw.get("precedence")
        manifest = cls(text(raw, "bid_id"), text(raw, "name"), text(raw, "deal_id"), text(raw, "created"), text(raw, "customer"),
                   _opt_text(raw, "due"), rec_list(raw.get("team")),
                   [x for x in order if isinstance(x, str)] if isinstance(order, list) else None,
                   [BidDocument.from_json(d) for d in rec_list(raw.get("documents"))], flag(raw, "pinned"),
                   text(raw, "due_set_at"))
        labels.fill(manifest.documents)
        return manifest

    def find(self, no: int) -> BidDocument:
        for d in self.documents:
            if d.no == no:
                return d
        raise KeyError(f"the bid has no document {no}")

    def numbers(self) -> dict[str, int]:
        return {d.doc_id: d.no for d in self.documents}


class Bid:
    """The folder of one bid."""

    def __init__(self, layout: Layout, bid_id: str) -> None:
        self.layout = layout
        self.bid_id = check_name(bid_id)
        self.paths: BidPaths = layout.bid(bid_id)
        with _LOCKS_GUARD:
            self.lock = _LOCKS.setdefault(str(self.paths.folder.resolve()), threading.RLock())

    @property
    def folder(self) -> Path:
        return self.paths.folder

    def exists(self) -> bool:
        return self.paths.manifest.is_file()

    def manifest(self) -> Manifest:
        try:
            raw = read_json(self.paths.manifest)
        except OSError:
            raise FileNotFoundError(f"no bid named {self.bid_id!r}") from None
        return Manifest.from_json(raw if isinstance(raw, dict) else {})

    def save(self, manifest: Manifest) -> None:
        write_json(self.paths.manifest, manifest.to_json())

    def document(self, no: int) -> BidDocument:
        return self.manifest().find(no)

    def edit(self, fn: Callable[[Manifest], None]) -> Manifest:
        """Apply `fn` to the manifest and save it, under the lock."""
        with self.lock:
            m = self.manifest()
            fn(m)
            self.save(m)
            return m

    def change(self, no: int, fn: Callable[[Manifest, BidDocument], None]) -> BidDocument:
        """Apply `fn(manifest, document)` to one document and save; returns the document."""
        with self.lock:
            m = self.manifest()
            d = m.find(no)
            fn(m, d)
            self.save(m)
            return d

    def data(self, doc: BidDocument) -> bytes:
        return self.paths.file(doc.file).read_bytes()

    def put_file(self, name: str, data: bytes) -> None:
        atomic_write(self.paths.file(name), data)


def create_bid(layout: Layout, name: str, deal_id: str = "", *, customer: str = "", due: str | None = None) -> Bid:
    """A new empty bid. Its ID is a lower-case slug of `name`, made unique among the bids."""
    base = slug(name)
    bid_id, n = base, 1
    while layout.bid(bid_id).folder.exists():
        n += 1
        bid_id = f"{base}-{n}"
    bid = Bid(layout, bid_id)
    bid.save(Manifest(bid_id, name.strip() or bid_id, deal_id or bid_id, now(), customer.strip(), due or None,
                       due_set_at=stamp() if due else ""))
    return bid


def delete_bid(bid: Bid) -> None:
    """Remove the bid's folder: its manifest, files, build, ledger and chat. The stored results of its documents are kept
    (they belong to the document, and another bid may use them)."""
    with bid.lock:
        shutil.rmtree(bid.folder)


INTERRUPTED = "interrupted: the server stopped while this document was being read; read it again"


def release_interrupted(layout: Layout) -> list[tuple[str, int]]:
    """Mark every document left `extracting` as `failed`, and return `(bid_id, no)` for each. Reading jobs live in memory,
    so when the server starts none is running: a document still `extracting` was cut off by a stop, and as `extracting` it
    counts as done, so it could be neither read again, removed nor retyped. Called once at server start."""
    out: list[tuple[str, int]] = []
    for bid_id in layout.bid_ids():
        bid = Bid(layout, bid_id)
        if not bid.exists():
            continue
        with bid.lock:
            m = bid.manifest()
            stuck = [d for d in m.documents if d.status == "extracting"]
            for d in stuck:
                d.status, d.error = "failed", INTERRUPTED
                out.append((bid_id, d.no))
            if stuck:
                bid.save(m)
    return out


def _fact_count(path: Path) -> int:
    try:
        return len(items({"v": read_json(path)}, "v"))
    except (OSError, ValueError):
        return 0


def list_bids(layout: Layout) -> list[Rec]:
    """Every bid, newest first: `{bid_id, name, customer, due, pinned, run, documents, facts, modified}`. `run` is the path
    the web app opens, empty until the bid has a fact list."""
    rows: list[tuple[float, Rec]] = []
    for bid_id in layout.bid_ids():
        bid = Bid(layout, bid_id)
        try:
            m = bid.manifest()
        except (OSError, ValueError):
            continue
        facts = bid.paths.facts
        built = facts.is_file()
        mtime = max(bid.paths.manifest.stat().st_mtime, facts.stat().st_mtime if built else 0)
        rows.append((mtime, {
            "bid_id": m.bid_id, "name": m.name, "customer": m.customer, "due": m.due, "pinned": m.pinned,
            "run": f"_bids/{m.bid_id}" if built else "", "documents": len(m.documents), "facts": _fact_count(facts),
            "modified": datetime.fromtimestamp(mtime, timezone.utc).isoformat(timespec="seconds"),
        }))
    return [r for _t, r in sorted(rows, key=lambda x: -x[0])]


def added_times(bid: Bid, manifest: Manifest) -> dict[str, str]:
    """When each document was added to the bid, by doc_id: the time kept on its entry, else the modification time of its
    uploaded file. A document with neither is left out: it is never weighed against a change of the bid team."""
    out: dict[str, str] = {}
    for d in manifest.documents:
        path = bid.paths.file(d.file) if d.file else None
        when = d.added_at or (stamp(path.stat().st_mtime) if path is not None and path.is_file() else "")
        if when:
            out[d.doc_id] = when
    return out
