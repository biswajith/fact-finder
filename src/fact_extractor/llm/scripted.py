"""The one fake model for every test: no network, every call recorded, replies chosen by what the call is for.

`Scripted` stands in for all five clients:

- extraction (`complete`): the reply is looked up by the call's purpose (`LABEL`, `STATE`, `CHECK`, ...), or
  comes from `default`; it streams to `on_text` in small pieces like the real client;
  a request with a JSON schema (`Request.schema`) is answered the same way: the reply is the JSON text, and the
  recorded request holds the schema, so a test can read it;
- plain completion (`ask`): replies are taken from a list in order, or from a function of the two messages;
- chat (`stream`): each call plays the next scripted turn (text pieces, tool calls, usage);
- decisions (`choice`, `predicates`): a fixed answer;
- pictures (`read`): replies are taken from a list in order, or from a function of the call; every call is recorded.

It does not fake the embedder.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from dataclasses import dataclass, field

from ..domain.usage import Usage
from .chat import ChatEvent, ChatMessage, ToolCall, ToolSpec
from .decisions import Chosen, DecisionCall, Predicted
from .picture import PictureCall
from .types import Request, Response, purpose_of

Reply = str | Exception | Callable[[Request], str | Exception]


@dataclass(frozen=True)
class ChatCall:
    """One call the chat model was given."""

    messages: tuple[ChatMessage, ...]
    tools: tuple[ToolSpec, ...]
    cache_key: str | None
    allow_tools: bool
    effort: str | None


def tools_on(tools: Sequence[ToolSpec], *, allow_tools: bool, effort: str | None) -> bool:
    """Whether a real chat client lets the model call a tool on this call: tools are sent (none with an effort: the compose call)
    and not switched off (`tool_choice` none). Mirrors `OpenAIChat._open` and `AnthropicChat._open`."""
    return bool(tools) and effort is None and allow_tools


def played(event: ChatEvent, on: bool) -> ChatEvent:
    """A scripted event as a real model could give it: a tool call on a call with tools off is a broken script."""
    if isinstance(event, ToolCall) and not on:
        raise AssertionError(f"the script calls {event.name} on a call with the tools off; a real model can only answer "
                             "there: script text for this call")
    return event


@dataclass(frozen=True)
class DecisionAsked:
    inputs: tuple[str, ...]
    instructions: Mapping[str, str]  # a choice's one instruction under "q"; each predicate's under its key
    choices: tuple[str, ...] = ()


@dataclass
class Scripted:
    replies: Mapping[str, Reply] = field(default_factory=dict)
    default: Reply | None = None
    chunk: int = 7  # characters per streamed piece
    truncate_at: int | None = None  # cut every reply here and report it truncated
    completions: Sequence[str] | Callable[[str, str], str] = ()
    readings: Sequence[str | Exception] | Callable[[PictureCall], str | Exception] = ()
    chat_turns: Sequence[Sequence[ChatEvent]] = ()
    chosen: str | None = None  # the label `choice` picks; the first label when None
    probability: float = 0.9  # what `predicates` answers for every question
    requests: list[Request] = field(default_factory=list)
    asked: list[tuple[str, str]] = field(default_factory=list)
    chat_calls: list[ChatCall] = field(default_factory=list)
    decisions: list[DecisionAsked] = field(default_factory=list)
    pictures: list[PictureCall] = field(default_factory=list)
    _seen_prefixes: set[tuple[str, str]] = field(default_factory=set)

    # --- extraction ---------------------------------------------------------------------

    def _reply_for(self, request: Request) -> str | Exception:
        purpose = purpose_of(request)
        reply = self.replies.get(purpose)
        if reply is None:
            reply = next((r for k, r in self.replies.items() if purpose.startswith(k)), self.default)
        if reply is None:
            raise AssertionError(f"no scripted reply for {purpose!r}")
        return reply(request) if callable(reply) else reply

    async def complete(self, request: Request, on_text: Callable[[str], None]) -> Response:
        self.requests.append(request)
        out = self._reply_for(request)
        if isinstance(out, Exception):
            raise out
        cached = (request.system, request.document) in self._seen_prefixes
        self._seen_prefixes.add((request.system, request.document))
        text = out if self.truncate_at is None else out[: self.truncate_at]
        for i in range(0, len(text), self.chunk):
            await asyncio.sleep(0)
            on_text(text[i : i + self.chunk])
        prefix = len(request.system + request.document) // 4
        usage = Usage(len(request.system + request.document + request.task) // 4, prefix if cached else 0, len(text) // 4)
        return Response(text, self.truncate_at is not None and len(out) > self.truncate_at, usage)

    # --- plain completion ---------------------------------------------------------------

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None,
                  max_tokens: int | None = None) -> str:
        self.asked.append((system, user))
        if callable(self.completions):
            return self.completions(system, user)
        if len(self.asked) > len(self.completions):
            raise AssertionError("no scripted completion left")
        return self.completions[len(self.asked) - 1]

    # --- pictures -----------------------------------------------------------------------

    async def read(self, call: PictureCall) -> tuple[str, Usage]:
        self.pictures.append(call)
        if callable(self.readings):
            reply = self.readings(call)
        elif len(self.pictures) > len(self.readings):
            raise AssertionError("no scripted picture reading left")
        else:
            reply = self.readings[len(self.pictures) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply, Usage(input_tokens=800, output_tokens=len(reply) // 4)

    # --- chat ---------------------------------------------------------------------------

    async def stream(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec], *,
        cache_key: str | None = None, allow_tools: bool = True, effort: str | None = None,
    ) -> AsyncIterator[ChatEvent]:
        self.chat_calls.append(ChatCall(tuple(messages), tuple(tools), cache_key, allow_tools, effort))
        n = len(self.chat_calls) - 1
        on = tools_on(tools, allow_tools=allow_tools, effort=effort)
        for event in self.chat_turns[n] if n < len(self.chat_turns) else ["(no more script)"]:
            await asyncio.sleep(0)
            yield played(event, on)

    # --- decisions ----------------------------------------------------------------------

    async def choice(self, inputs: Sequence[str], instructions: str, choices: Mapping[str, str]) -> Chosen:
        self.decisions.append(DecisionAsked(tuple(inputs), {"q": instructions}, tuple(choices)))
        pick = self.chosen if self.chosen is not None else next(iter(choices))
        rest = 0.1 / max(len(choices) - 1, 1)
        probabilities = {c: (0.9 if c == pick else rest) for c in choices}
        return Chosen(pick, 0.9, probabilities, DecisionCall("scripted", 0.0, 10))

    async def predicates(self, inputs: Sequence[str], questions: Mapping[str, str]) -> Predicted:
        self.decisions.append(DecisionAsked(tuple(inputs), dict(questions)))
        return Predicted({k: self.probability for k in questions}, DecisionCall("scripted", 0.0, 10))
