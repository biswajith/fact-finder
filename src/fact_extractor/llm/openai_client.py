"""The OpenAI Chat Completions client for the extraction calls: one request, streamed, with usage."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, TypedDict

from ..domain.usage import Usage
from ..settings import Settings
from .errors import CallFailed, RateLimited
from .types import Request, Response

if TYPE_CHECKING:  # the SDK is imported when a client is built, so importing fact_extractor.llm stays light
    from openai.types.shared import ReasoningEffort
    from openai.types.shared_params import ResponseFormatJSONSchema

EFFORTS: dict[str, ReasoningEffort] = {
    "none": "none", "minimal": "minimal", "low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "max",
}


def effort_param(effort: str) -> ReasoningEffort:
    """The SDK's value for a reasoning effort given as text; an unknown one is refused here, not by the API."""
    try:
        return EFFORTS[effort]
    except KeyError:
        raise ValueError(f"unknown reasoning effort {effort!r}; known: {', '.join(EFFORTS)}") from None


class _Structured(TypedDict, total=False):
    response_format: ResponseFormatJSONSchema


def _structured(request: Request) -> _Structured:
    """Chat Completions' structured output when the request has a schema (the answer follows it exactly, strict mode,
    streamed like any other); no field at all otherwise, so a request without a schema is sent as it always was."""
    if request.schema is None:
        return {}
    return {"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": request.schema, "strict": True}}}


class OpenAIClient:
    """Streams from the OpenAI Chat Completions API. The SDK does not retry (`max_retries=0`): `llm.retry` does."""

    def __init__(self, model: str | None = None, timeout: float = 90.0, *,
                 api_key: str | None = None, base_url: str | None = None) -> None:
        import openai

        self.model = model or Settings.load().model
        self.client = openai.AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=0)

    async def complete(self, request: Request, on_text: Callable[[str], None]) -> Response:
        import openai

        parts: list[str] = []
        usage = Usage()
        finish: str | None = None
        try:
            stream = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": request.system},
                    {"role": "user", "content": request.document},
                    {"role": "user", "content": request.task},
                ],
                reasoning_effort=effort_param(request.effort),
                max_completion_tokens=request.max_output_tokens,
                stream=True,
                stream_options={"include_usage": True},
                prompt_cache_key=request.cache_key or openai.omit,
                **_structured(request),
            )
            async for chunk in stream:
                if chunk.usage:
                    details = chunk.usage.prompt_tokens_details
                    usage = Usage(
                        input_tokens=chunk.usage.prompt_tokens,
                        cached_tokens=(details.cached_tokens or 0) if details else 0,
                        output_tokens=chunk.usage.completion_tokens,
                    )
                for choice in chunk.choices:
                    if choice.delta and choice.delta.content:
                        parts.append(choice.delta.content)
                        on_text(choice.delta.content)
                    if choice.finish_reason:
                        finish = choice.finish_reason
        except openai.RateLimitError as e:
            raise RateLimited(str(e)) from e
        except (openai.APIError, TimeoutError) as e:
            raise CallFailed(str(e)) from e
        return Response("".join(parts), finish == "length", usage)
