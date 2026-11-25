"""Storage: the layout of the runs folder, safe file writes, and the indexed lookup of stored results."""

from __future__ import annotations

from .fs import (
    UnsafePath, append_jsonl, atomic_write, check_name, read_json, read_json_or, read_jsonl, safe_join, safe_name,
    write_json,
)
from .layout import BidPaths, Layout, ResultPaths
from .results import (
    DOCUMENT_FILES, ResultId, ResultKey, ResultStore, StoredResult, content_hash, source_file_name, version_of,
)

__all__ = [
    "BidPaths", "DOCUMENT_FILES", "Layout", "ResultId", "ResultKey", "ResultPaths", "ResultStore", "StoredResult",
    "UnsafePath", "append_jsonl", "atomic_write", "check_name", "content_hash", "read_json", "read_json_or",
    "read_jsonl", "safe_join", "safe_name", "source_file_name", "version_of", "write_json",
]
