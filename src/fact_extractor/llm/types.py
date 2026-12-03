"""One request, one response, and the client protocol every model client and fake implements."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ..domain.usage import Usage


@dataclass(frozen=True)
class Request:
    """System prompt, document message and task message of one extraction call."""

    system: str
    document: str
    task: str
    effort: str = "low"
    max_output_tokens: int = 3000
    cache_key: str | None = None  # same for every call on one document: routes them to one cache
    schema: dict[str, object] | None = None  # a strict JSON schema the answer must follow (structured output); None: free text


@dataclass
class Response:
    text: str
    truncated: bool  # hit max output tokens
    usage: Usage


class LLMClient(Protocol):
    async def complete(self, request: Request, on_text: Callable[[str], None]) -> Response:
        """Stream the answer. Call `on_text` with each piece as it arrives."""
        ...


def purpose_of(request: Request) -> str:
    """The call a request makes: the name on the first line of its task (`TASK LABEL3` gives LABEL3)."""
    return request.task.split("\n", 1)[0].removeprefix("TASK ").strip()
