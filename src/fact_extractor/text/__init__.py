"""Text helpers: figure normalisation, tokenisers, clipping, modal flags. Pure functions on strings."""

from __future__ import annotations

from .clip import clip, clip_json, clip_words
from .first import first_words
from .modal import modal_flags
from .months import MONTHS
from .normalize import Span, dates, missing_values, spans, values, when
from .words import GENERIC, STOP, content_terms, fold, search_terms, stems, words

__all__ = [
    "GENERIC", "MONTHS", "STOP", "Span", "clip", "clip_json", "clip_words", "content_terms", "dates", "first_words", "fold", "missing_values",
    "modal_flags", "search_terms", "spans", "stems", "values", "when", "words",
]
