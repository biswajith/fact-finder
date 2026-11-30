"""The Decisions API (typed questions answered with probabilities), through langchain-openai.

Used by the plan approval judge (`choice`) and the consistency checks (`predicates`). The langchain client is
built on first use and imported lazily; the SDK does not retry (`max_retries=0`), `llm.retry` does.
"""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from ..domain.types import Json
from ..settings import Settings
from .chat import require_key
from .errors import CallFailed, RateLimited
from .retry import RetryPolicy, call_with_retry

if TYPE_CHECKING:
    from langchain_openai import OpenAIDecisions
    from langchain_openai.decisions import DecisionRequest, DecisionResponse

DECISIONS_TIMEOUT = 30.0


@dataclass(frozen=True)
class DecisionCall:
    """What the session log keeps about one Decisions call, including the whole response (every label's
    probability, the confidence, the request id) so a decision can be reviewed later."""

    model: str
    seconds: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    response: Mapping[str, Json] | None = None


@dataclass(frozen=True)
class Chosen:
    choice: str
    confidence: float
    probabilities: Mapping[str, float]
    call: DecisionCall


@dataclass(frozen=True)
class Predicted:
    """The probability that each question's predicate holds; a question the API did not answer as a predicate is missing."""

    probabilities: Mapping[str, float]
    call: DecisionCall


class DecisionsClient(Protocol):
    async def choice(self, inputs: Sequence[str], instructions: str, choices: Mapping[str, str]) -> Chosen:
        """Pick one of `choices` (label -> description) for the text in `inputs`. Raises CallFailed on any failure
        or an answer that is not one of the choices."""
        ...

    async def predicates(self, inputs: Sequence[str], questions: Mapping[str, str]) -> Predicted:
        """For each question (key -> instructions), how likely it holds of the text in `inputs`."""
        ...


class Invoker(Protocol):
    """What the langchain client offers: anything with this method can stand in for it."""

    async def ainvoke(self, request: DecisionRequest) -> DecisionResponse: ...


class _Langchain:
    """The langchain-openai Decisions client, built on first use."""

    def __init__(self, model: str, timeout: float) -> None:
        self._model, self._timeout = model, timeout
        self._inner: OpenAIDecisions | None = None

    async def ainvoke(self, request: DecisionRequest) -> DecisionResponse:
        if self._inner is None:
            from langchain_openai import OpenAIDecisions

            self._inner = OpenAIDecisions(model=self._model, max_retries=0, timeout=self._timeout)
        return await self._inner.ainvoke(request)


class OpenAIDecisionsClient:
    def __init__(self, model: str | None = None, *, timeout: float = DECISIONS_TIMEOUT,
                 invoker: Invoker | None = None, policy: RetryPolicy | None = None) -> None:
        self.model = model or Settings.load().decisions_model
        self._timeout = timeout
        self._invoker = invoker
        self._policy = policy or RetryPolicy(timeout=timeout)

    def _client(self) -> Invoker:
        if self._invoker is None:
            require_key(None)
            self._invoker = _Langchain(self.model, self._timeout)
        return self._invoker

    async def _invoke(self, request: DecisionRequest) -> tuple[DecisionResponse, float]:
        started = time.monotonic()
        client = self._client()

        async def attempt() -> DecisionResponse:
            import openai

            try:
                return await client.ainvoke(request)
            except openai.RateLimitError as e:
                raise RateLimited(str(e)) from e
            except openai.APIError as e:
                raise CallFailed(str(e)) from e

        outcome = await call_with_retry(attempt, self._policy)
        return outcome.value, time.monotonic() - started

    def _call(self, response: DecisionResponse, seconds: float) -> DecisionCall:
        dump: dict[str, Json] = response.model_dump(mode="json")
        return DecisionCall(self.model, round(seconds, 3), response.usage.input_tokens, response.usage.output_tokens, dump)

    async def choice(self, inputs: Sequence[str], instructions: str, choices: Mapping[str, str]) -> Chosen:
        from langchain_core.messages import HumanMessage
        from langchain_openai.decisions import Choice, ChoiceAnswer, Question

        labelled: dict[str | bool, str | None] = {k: v for k, v in choices.items()}
        questions: dict[str, Question] = {"q": Choice(instructions=instructions, choices=labelled)}
        response, seconds = await self._invoke({"input": [HumanMessage(text) for text in inputs], "questions": questions})
        answer = response.answers.get("q")
        if not isinstance(answer, ChoiceAnswer) or answer.choice not in choices:
            raise CallFailed(f"no usable choice ({answer.type if answer is not None else 'missing'})")
        probabilities = {str(k): float(v) for k, v in (answer.probabilities or {}).items()}
        return Chosen(str(answer.choice), answer.confidence, probabilities, self._call(response, seconds))

    async def predicates(self, inputs: Sequence[str], questions: Mapping[str, str]) -> Predicted:
        from langchain_core.messages import HumanMessage
        from langchain_openai.decisions import Predicate, PredicateAnswer, Question

        asked: dict[str, Question] = {k: Predicate(instructions=text) for k, text in questions.items()}
        response, seconds = await self._invoke({"input": [HumanMessage(text) for text in inputs], "questions": asked})
        probs = {k: a.probability for k in questions if isinstance(a := response.answers.get(k), PredicateAnswer)}
        return Predicted(probs, self._call(response, seconds))
