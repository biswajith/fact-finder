"""`fact_extractor.api`: the typed library entry point (`facade.py`) the harness's `unit_facts` skill imports, and the HTTP
API (`app.create_app`, one router module per area).

Importing this package loads only the library facade: the web framework is imported by `app` and the routers, which nothing
imports by name here, so a harness that wants `label_units` does not load FastAPI.
"""

from __future__ import annotations

from .facade import LabelledFact, LabelResult, SourceUnit, document_from_units, label_units

__all__ = ["LabelResult", "LabelledFact", "SourceUnit", "document_from_units", "label_units"]
