"""The feedback judge: how does the customer's reply answer the plan that was shown? One Choice question to the Decisions API.

Anything short of a confident approve is revise (a failed call, an answer below `min_confidence`), so no plan runs without a
clear yes. A missing API key raises ModelUnavailable, as the chat model does.
"""

from __future__ import annotations

import time

from ..domain.records import Rec
from ..llm import DecisionCall, DecisionsClient, ModelUnavailable, OpenAIDecisionsClient
from ..settings import Settings
from .plan import Feedback, Planning
from .planprompts import FEEDBACK_CHOICES, FEEDBACK_INSTRUCTIONS

MIN_CONFIDENCE = 0.6  # below this a Decisions answer is not trusted: the judge says revise


def call_record(call: DecisionCall, error: str = "") -> Rec:
    """What the session log keeps about one Decisions call, including the whole response (every label's probability, the
    confidence, the request id) so a decision can be reviewed later."""
    out: Rec = {"model": call.model, "seconds": call.seconds}
    if call.input_tokens is not None:
        out["input_tokens"] = call.input_tokens
    if call.output_tokens is not None:
        out["output_tokens"] = call.output_tokens
    if call.response is not None:
        out["response"] = dict(call.response)
    if error:
        out["error"] = error[:300]
    return out


class Judge:
    """Judges replies to a plan with a Choice question to the OpenAI Decisions API."""

    def __init__(self, client: DecisionsClient, *, min_confidence: float = MIN_CONFIDENCE) -> None:
        self.client: DecisionsClient = client
        self.min_confidence = min_confidence

    async def judge(self, context: str, plan: str, reply: str) -> Feedback:
        started = time.monotonic()
        try:
            chosen = await self.client.choice([context, f"PLAN\n{plan}", f"CUSTOMER REPLY\n{reply}"], FEEDBACK_INSTRUCTIONS,
                                              FEEDBACK_CHOICES)
        except ModelUnavailable:
            raise
        except Exception as e:  # a failure never approves
            note = f"judge failed: {type(e).__name__}: {e}"[:300]
            failed: Rec = {"model": str(getattr(self.client, "model", "")), "seconds": round(time.monotonic() - started, 3),
                           "error": note}
            return Feedback("revise", "fallback", note=note, call=failed)
        call = call_record(chosen.call)
        probs = dict(chosen.probabilities)
        if chosen.confidence < self.min_confidence:
            note = f"judge unsure (picked {chosen.choice} at confidence {chosen.confidence:.2f})"
            return Feedback("revise", "fallback", chosen.confidence, note=note, call=call, probabilities=probs)
        return Feedback(chosen.choice, "judge", chosen.confidence, call=call, probabilities=probs)


def planning_from(settings: Settings, client: DecisionsClient | None = None) -> Planning:
    """The planning the server uses: every message gets a plan, and `settings.planning_approval` (risky, the default, always or
    never) says when a plan waits for a yes. The judge asks the Decisions API about the reply to a plan that waited."""
    return Planning(Judge(client or OpenAIDecisionsClient(settings.decisions_model)), settings.planning_approval)
