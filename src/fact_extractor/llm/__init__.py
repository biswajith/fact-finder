"""The model layer: the one place that talks to a model SDK.

One request type and one retry policy; an OpenAI streaming client for the extraction calls, one for the chat, one
for plain completions, one that reads a picture, a Decisions client and an embedder; the price table and a call log; and a
`Scripted` fake for tests. Only the extraction, picture and Decisions calls are retried, by `call_with_retry`.
"""

from __future__ import annotations

from ..domain.usage import Usage
from .calllog import CallEntry, CallLog, Logged
from .chat import ChatClient, ChatEvent, ChatMessage, ChatUsage, OpenAIChat, ToolCall, ToolSpec
from .completion import CompletionClient, OpenAICompletion
from .cost import CHAT, DECISIONS, Price, cost, estimate
from .embed import Embedder, OpenAIEmbedder
from .decisions import Chosen, DecisionCall, DecisionsClient, OpenAIDecisionsClient, Predicted
from .errors import CallFailed, ModelUnavailable, RateLimited
from .openai_client import OpenAIClient
from . import providers
from .picture import OpenAIPicture, PictureCall, PictureClient
from .retry import Outcome, RetryPolicy, call_with_retry
from .scripted import Scripted
from .types import LLMClient, Request, Response, purpose_of

__all__ = [
    "CHAT", "CallEntry", "CallFailed", "CallLog", "ChatClient", "ChatEvent", "ChatMessage", "ChatUsage", "Chosen",
    "CompletionClient", "DECISIONS", "DecisionCall", "DecisionsClient", "Embedder", "LLMClient", "Logged", "ModelUnavailable",
    "OpenAIChat", "OpenAIClient", "OpenAICompletion", "OpenAIEmbedder", "OpenAIDecisionsClient", "OpenAIPicture", "Outcome",
    "PictureCall", "PictureClient", "Predicted", "Price", "providers",
    "RateLimited", "Request", "Response", "RetryPolicy", "Scripted", "ToolCall", "ToolSpec", "Usage", "call_with_retry",
    "cost", "estimate", "purpose_of",
]
