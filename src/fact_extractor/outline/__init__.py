"""The response outline of a bid: its parts in the buyer's order, where each requirement, scoring criterion and pass/fail condition is
answered, and what to write in each part.

Code gathers the lists from the bid's stored facts and checks every answer strictly; a model (asked through `asking.Asker`, buyer's
documents only) finds the structure, places the items, takes part in the check and repair of the draft, and plans each part.
`make_outline` runs all of it and returns the record; `store_outline` keeps it with the bid. How it works: docs/outline-how-it-works.md.
"""

from .answer import Answer, answer_question, answerable, check_answer
from .errors import OutlineError
from .gather import fingerprint, gather
from .lists import build_lists
from .model import Item
from .run import make_outline
from .stored import latest_outline, outline_id, store_outline, stored_outline, stored_outlines

__all__ = ["Answer", "Item", "OutlineError", "answer_question", "answerable", "build_lists", "check_answer", "fingerprint", "gather", "latest_outline",
           "make_outline", "outline_id", "store_outline", "stored_outline", "stored_outlines"]
