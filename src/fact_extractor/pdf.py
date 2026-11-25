"""Moved to `fact_extractor.read.pdf`; the old name stays for the callers that have not moved yet."""

from __future__ import annotations

from .read.pdf import read_pdf

__all__ = ["read_pdf"]
