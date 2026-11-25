"""The chat: a tool-using agent over a bid's facts, conflicts and summaries, where every message gets a plan.

It reads and changes facts only through its tools (`tools.py`), every change goes through `Ledger` (undoable), and the model
holds no facts: it looks them up (`search.py`). A turn (`turn.py`) is a state machine: judge a reply to a waiting plan, look
before planning, propose the plan with its changes listed, wait for a yes when the plan is risky, carry it out, write the reply.
No FastAPI import here.
"""

from __future__ import annotations

from .agent import Agent
from .check import check_fact
from .judge import Judge
from .plan import AWAITING, Planning
from .sessions import ChatStore
from .turn import Stage, Turn, chat

__all__ = ["AWAITING", "Agent", "ChatStore", "Judge", "Planning", "Stage", "Turn", "chat", "check_fact"]
