"""Search by meaning: every fact of a bid as a vector, held in memory, ranked against a query by cosine similarity
(DECISIONS 9.24).

The chat's search matches words, so a fact worded otherwise than the question ("The target ARR is $168,000." for "the
contract value") was never found, whatever the planner tried. Each visible fact is embedded once, from its text and its
key's words (`fact_line`), and its vector is kept under the hash of that line: an edit or a new fact is embedded at the next
search, nothing else is asked again. The vectors are saved beside the bid (`chat/vectors/<model>-<dimensions>.npz`) and
held in memory between searches; nothing is stored at OpenAI.

A search embeds its queries in one call and gives, for each query, the facts most like it (`near`): at most `TOP`, and only
those at least `MIN_SIMILARITY` alike. `search.ranked` merges that ranking with the word ranking. Any failure (no key, the
API down) gives None, and the search goes on by words alone.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import numpy.typing as npt

from ..domain.records import Rec, text
from ..llm import Embedder, OpenAIEmbedder
from ..settings import Settings
from ..store.layout import BidPaths

TOP = 8  # facts by meaning per query
MIN_SIMILARITY = 0.3  # cosine; below it a fact is not "like" the query (unmeasured: DECISIONS 9.24)

Vec = npt.NDArray[np.float32]
Near = dict[str, int]  # fact ID -> rank by meaning, 1 = most alike


def fact_line(f: Rec) -> str:
    """What a fact is embedded as: its text, and its key's words when it has one (opportunity.target-arr: "opportunity
    target arr")."""
    key = text(f, "key").replace(".", " ").replace("-", " ").replace("_", " ")
    return f"{text(f, 'text')} ({key})" if key else text(f, "text")


def _hash(line: str) -> str:
    return hashlib.sha1(line.encode()).hexdigest()


def _unit(m: Vec) -> Vec:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    return np.asarray(m / np.where(norms == 0, 1, norms), dtype=np.float32)


class _Store:
    """One bid's vectors: by line hash, saved in one file."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.stamp = -1.0
        self.vectors: dict[str, Vec] = {}

    def load(self) -> None:
        stamp = self.path.stat().st_mtime if self.path.exists() else 0.0
        if stamp == self.stamp:
            return
        self.vectors = {}
        if self.path.exists():
            with np.load(self.path) as z:
                self.vectors = dict(zip((str(k) for k in z["keys"]), z["vecs"]))
        self.stamp = stamp

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp.npz")
        keys = list(self.vectors)
        np.savez(tmp, keys=np.array(keys), vecs=np.stack([self.vectors[k] for k in keys]))
        os.replace(tmp, self.path)
        self.stamp = self.path.stat().st_mtime


class Vectors:
    """The search by meaning of every bid the app serves: one per process, holding each bid's vectors in memory."""

    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder
        self._stores: dict[Path, _Store] = {}
        self._lock = asyncio.Lock()

    def _store(self, paths: BidPaths) -> _Store:
        path = paths.vectors(self.embedder.model, self.embedder.dimensions)
        return self._stores.setdefault(path, _Store(path))

    async def _ensure(self, store: _Store, lines: Sequence[str]) -> None:
        store.load()
        missing = list(dict.fromkeys(line for line in lines if _hash(line) not in store.vectors))
        if not missing:
            return
        got = await self.embedder.embed(missing)
        for line, v in zip(missing, _unit(np.array(got, dtype=np.float32))):
            store.vectors[_hash(line)] = v
        store.save()

    async def near(self, paths: BidPaths, facts: Sequence[Rec], queries: Sequence[str]) -> list[Near] | None:
        """For each query, the facts most like it, by rank; None when the search by meaning cannot run."""
        asked = [q.strip() for q in queries]
        if not facts or not any(asked):
            return [{} for _ in asked]
        lines = [fact_line(f) for f in facts]
        try:
            async with self._lock:
                store = self._store(paths)
                await self._ensure(store, lines)
                qv = _unit(np.array(await self.embedder.embed([q or " " for q in asked]), dtype=np.float32))
            matrix = np.stack([store.vectors[_hash(line)] for line in lines])
        except Exception:  # no key, the API down, a broken file: the search goes on by words
            return None
        ids = [text(f, "fact_id") for f in facts]
        out: list[Near] = []
        for q, sims in zip(asked, qv @ matrix.T):
            order = [int(i) for i in np.argsort(-sims) if sims[i] >= MIN_SIMILARITY][:TOP] if q else []
            out.append({ids[i]: rank for rank, i in enumerate(order, start=1)})
        return out


def vectors_from(settings: Settings) -> Vectors | None:
    """The search by meaning the app and the chat eval use: OpenAI embeddings, when a key is set and the model is not off."""
    return Vectors(OpenAIEmbedder(settings.embed_model)) if settings.has_openai_key and settings.embed_model else None
