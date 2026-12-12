"""The response outline of a bid: its parts in the buyer's order, where each requirement and pass/fail condition is answered in full
and where it is only mentioned, which parts each evaluation statement scores, and what to write in each part.

Code gathers the lists from the bid's stored facts and checks every answer strictly; a model (asked through `asking.Asker`, buyer's
documents only) finds the structure, places the items, takes part in the check and repair of the draft, and plans each part.
`make_outline` runs all of it and returns the record (the customer's instructions of the outline it is made again from are applied
again); `store_outline` keeps it with the bid; `answer_question` applies the customer's answer to one of its questions, and
`close_question` closes a question whose answer changed nothing; `edit_outline` changes it in the customer's words and
`withdraw_instruction` withdraws one of their instructions; `page_record` is the whole outline as the page shows it. Each run tells
its `Watch` what it is doing in plain words and shows the outline as it is built (`building.py`). How it works:
docs/outline-how-it-works.md.
"""

from .answer import Answer, Answered, answer_question, answerable, check_answer, closed_answers, open_questions, shown_question
from .asking import Watch
from .building import plan_shown
from .conflicts import conflict_links, conflict_section
from .edit import Edited, check_edit, edit_outline, editable, withdraw_instruction
from .errors import OutlineError
from .gather import changed_since, fingerprint, gather, internal_fact_ids, made_from
from .instructions import shown_instructions
from .lists import build_lists
from .model import Item
from .render import planning_section
from .run import make_outline
from .shown import answers_of, counts_of, page_record
from .stored import close_question, closed_questions, latest_outline, outline_id, store_outline, stored_outline, stored_outlines

__all__ = ["Answer", "Answered", "Edited", "Item", "OutlineError", "Watch", "answer_question", "answerable", "answers_of", "build_lists", "changed_since",
           "check_answer", "check_edit", "close_question", "closed_answers", "closed_questions", "conflict_links", "conflict_section", "counts_of",
           "edit_outline", "editable", "fingerprint", "gather", "internal_fact_ids", "latest_outline", "made_from", "make_outline", "open_questions",
           "outline_id", "page_record", "plan_shown", "planning_section", "shown_instructions", "shown_question", "store_outline", "stored_outline",
           "stored_outlines", "withdraw_instruction"]
