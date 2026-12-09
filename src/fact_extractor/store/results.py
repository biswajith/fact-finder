"""Stored results: a document is extracted once, and found again by what went into the extraction.

A result lives in `runs/_docs/<doc>/<result>/` and is found by the document's ID, the SHA-256 of its file and the
pipeline version, in `runs/_docs/index.json`: one small file read, no scan of the folders. The version is the
extraction code's version and the playbook's own `name@version`, so changing one playbook does not orphan the results
of the others (DECISIONS 2.19). A new extraction happens only on request and is stored beside the old one; the newest
result for a key is the one found.
"""

from __future__ import annotations

import contextlib
import hashlib
import shutil
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import NewType

from ..domain.types import Json
from .fs import UnsafePath, atomic_write, check_name, locked, read_json, write_json
from .layout import Layout, ResultPaths

ResultId = NewType("ResultId", str)

SOURCE_SUFFIXES = (".pdf", ".json", ".md", ".txt", ".csv", ".xlsx", ".docx")
DOCUMENT_FILES = ("units", "labels", "facts", "report", "relations", "alignment")  # the JSON files of a result
INDEX_VERSION = 1


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def version_of(extract_version: str, playbook: str) -> str:
    """The version string of a result: the extraction code's version with the playbook's `name@version`."""
    return f"{extract_version}/{playbook}"


def source_file_name(source_name: str) -> str:
    """`source.<ext>` for the stored copy of the uploaded file: the extension of its name when it is a
    kind of source we read, else `.txt`."""
    suffix = Path(source_name).suffix.lower()
    return "source" + (suffix if suffix in SOURCE_SUFFIXES else ".txt")


@dataclass(frozen=True)
class ResultKey:
    doc_id: str
    sha256: str
    version: str


@dataclass(frozen=True)
class StoredResult:
    key: ResultKey
    result_id: ResultId
    paths: ResultPaths
    created: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_result_id() -> str:
    return f"res_{datetime.now(timezone.utc):%Y%m%d%H%M%S}_{uuid.uuid4().hex[:6]}"


def _text(value: Json) -> str:
    return value if isinstance(value, str) else ""


class ResultStore:
    def __init__(self, layout: Layout, *, now: Callable[[], str] = _now,
                 new_id: Callable[[], str] = _new_result_id) -> None:
        self.layout = layout
        self._now, self._new_id = now, new_id

    # --- the index ----------------------------------------------------------------------

    def _entries(self) -> list[dict[str, Json]]:
        """The rows of the index; none when there is no index yet. A damaged index, or one of another version, raises
        ValueError: a save over it would drop every row it holds."""
        path = self.layout.index
        try:
            data = read_json(path)
        except FileNotFoundError:
            return []
        except ValueError as e:
            raise ValueError(f"the results index {path} is damaged ({e}); restore it from a backup or rebuild it") from None
        version = data.get("version") if isinstance(data, dict) else None
        if not isinstance(data, dict) or version != INDEX_VERSION:
            raise ValueError(f"the results index {path} is version {version}; this app reads version {INDEX_VERSION}")
        rows = data.get("results")
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def _write_index(self, entries: list[dict[str, Json]]) -> None:
        rows: list[Json] = [dict(e) for e in entries]
        write_json(self.layout.index, {"version": INDEX_VERSION, "results": rows})

    def _stored(self, row: Mapping[str, Json]) -> StoredResult | None:
        key = ResultKey(_text(row.get("doc_id")), _text(row.get("sha256")), _text(row.get("version")))
        result_id = _text(row.get("result_id"))
        try:
            paths = self.layout.result(key.doc_id, result_id)
        except UnsafePath:
            return None
        if not paths.meta.is_file():  # the folder was deleted by hand: the entry is stale
            return None
        return StoredResult(key, ResultId(result_id), paths, _text(row.get("created")))

    def _stored_all(self) -> list[StoredResult]:
        found = [s for row in self._entries() if (s := self._stored(row)) is not None]
        return sorted(found, key=lambda s: s.created, reverse=True)  # newest first; a stable sort keeps index order

    # --- lookups ------------------------------------------------------------------------

    def find(self, key: ResultKey) -> StoredResult | None:
        """The newest result for exactly this document, content and version."""
        return next((s for s in self._stored_all() if s.key == key), None)

    def latest(self, doc_id: str, sha256: str) -> StoredResult | None:
        """The newest result for this file under any version."""
        return next((s for s in self._stored_all() if s.key.doc_id == doc_id and s.key.sha256 == sha256), None)

    # --- writing ------------------------------------------------------------------------

    def save(self, key: ResultKey, *, meta: Mapping[str, Json], documents: Mapping[str, Json],
             source: tuple[str, bytes] | None = None) -> StoredResult:
        """Write one result and index it. `documents` maps the names in DOCUMENT_FILES to their JSON; `source` is the
        uploaded file's name and bytes. Nothing is left behind when a file cannot be written. Two saves at once each keep
        their row: the index is changed under a lock. A save that fails removes only its own folder."""
        unknown = [n for n in documents if n not in DOCUMENT_FILES]
        if unknown:
            raise ValueError(f"unknown result files {unknown}; known: {', '.join(DOCUMENT_FILES)}")
        result_id = ResultId(check_name(self._new_id()))
        created = self._now()
        paths = self.layout.result(key.doc_id, result_id)
        paths.folder.mkdir(parents=True, exist_ok=False)  # a taken ID raises here, before anything of this save exists
        try:
            self._write_files(paths, key, meta=meta, documents=documents, source=source, created=created)
            with locked(self.layout.index_lock):
                self._write_index([*self._entries(), self._row(key, result_id, created)])
        except BaseException:
            shutil.rmtree(paths.folder, ignore_errors=True)
            with contextlib.suppress(OSError):
                paths.folder.parent.rmdir()  # only when empty: another result of the document keeps it
            raise
        return StoredResult(key, result_id, paths, created)

    def _row(self, key: ResultKey, result_id: ResultId, created: str) -> dict[str, Json]:
        return {"doc_id": key.doc_id, "sha256": key.sha256, "version": key.version, "result_id": result_id, "created": created}

    def _write_files(self, paths: ResultPaths, key: ResultKey, *, meta: Mapping[str, Json],
                     documents: Mapping[str, Json], source: tuple[str, bytes] | None, created: str) -> None:
        for name, value in documents.items():
            write_json(paths.folder / f"{name}.json", value)
        source_file = ""
        if source is not None:
            source_file = source_file_name(source[0])
            atomic_write(paths.source(source_file), source[1])
        head: dict[str, Json] = {**meta, "doc_id": key.doc_id, "sha256": key.sha256, "version": key.version,
                                 "created": created, "source_name": source[0] if source else "", "source_file": source_file}
        write_json(paths.meta, head)  # last: a folder without meta.json is not a result

    # --- reading a result ---------------------------------------------------------------

    def meta(self, stored: StoredResult) -> dict[str, Json]:
        value = read_json(stored.paths.meta)
        return value if isinstance(value, dict) else {}

    def document(self, stored: StoredResult, name: str) -> Json:
        """One of the result's JSON files, by its name in DOCUMENT_FILES."""
        if name not in DOCUMENT_FILES:
            raise ValueError(f"unknown result file {name!r}")
        return read_json(stored.paths.folder / f"{name}.json")
