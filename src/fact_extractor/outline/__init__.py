"""The outline of a proposal: the bid's requirements, criteria and pass/fail conditions, each placed in a part or listed as
not placed. Design: docs/outline-tool-plan.html. This package is code only; nothing here asks a model."""

from .build import Scoped, is_stale, make, scope
from .coverage import apply_placements, check, coverage
from .errors import OutlineError
from .keep import store, stored_outline, stored_outlines
from .lists import build_lists
from .model import Item, Outline, OutlinePart
from .structure import Structure, structure

__all__ = ["Item", "Outline", "OutlineError", "OutlinePart", "Scoped", "Structure", "apply_placements", "build_lists", "check",
           "coverage", "is_stale", "make", "scope", "store", "stored_outline", "stored_outlines", "structure"]
