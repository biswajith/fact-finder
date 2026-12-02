"""The per-document extraction pipeline (25f8f7c:docs/rewrite/steps/03-extract.md).

`pipeline.extract` reads one document through one playbook and returns its facts. The other modules are its
parts: `calls` (the executor), `label`, `state`, `check`, `xref`, `facts`, and the two small calls about a
document that is not yet read, `speakers` and `classify`.
"""

from __future__ import annotations

from .calls import CallRecord, CallResult, CallSpec, Executor
from .config import Config, JsonShape, Layers, Output
from .pipeline import VERSION, Carry, Job, Result, chunk_ids, chunks, extract, version_for

__all__ = ["CallRecord", "CallResult", "CallSpec", "Carry", "Config", "Executor", "Job", "JsonShape", "Layers", "Output", "Result", "VERSION",
           "chunk_ids", "chunks", "extract", "version_for"]
