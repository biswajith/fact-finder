"""Moved to `fact_extractor.text` (normalize, words, months). This module keeps the old names for the
callers that have not moved yet; the phase that moves them deletes it."""

from __future__ import annotations

from .text.months import MONTHS as _MONTHS
from .text.normalize import DATE_PATTERNS as _DATE_PATTERNS
from .text.normalize import missing_values, unglue, values
from .text.words import STOP as _STOP
from .text.words import words

__all__ = ["_DATE_PATTERNS", "_MONTHS", "_STOP", "missing_values", "unglue", "values", "words"]
