"""Storage: the layout of the runs folder, safe file writes, and the indexed lookup of stored results."""

from __future__ import annotations

from .fs import (
    DamagedFile, UnsafePath, append_jsonl, atomic_write, check_name, locked, read_json, read_json_or, read_jsonl, safe_name,
    scan_jsonl, write_json,
)
from .documents import load_tagged, tagged_from_rows, unit_rows
from .layout import BidPaths, Layout, ResultPaths
from .results import SOURCE_SUFFIXES, ResultKey, ResultStore, StoredResult, content_hash, version_of

__all__ = [
    "BidPaths", "DamagedFile", "Layout", "ResultKey", "ResultPaths", "ResultStore", "SOURCE_SUFFIXES", "StoredResult",
    "UnsafePath", "append_jsonl", "atomic_write", "check_name", "content_hash", "locked", "read_json", "read_json_or",
    "load_tagged", "read_jsonl", "safe_name", "scan_jsonl", "tagged_from_rows", "unit_rows", "version_of", "write_json",
]
