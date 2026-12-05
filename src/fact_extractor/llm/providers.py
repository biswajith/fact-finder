"""The one place that picks a provider's clients (`Settings.provider`, `openai` or `anthropic`): extraction, chat, plain
completions, picture reading.

The Decisions API and the embeddings are not here: they stay on OpenAI whatever the provider (`OpenAIDecisionsClient`,
`OpenAIEmbedder`, gated by `Settings.has_openai_key`).
"""

from __future__ import annotations

from ..settings import Settings
from .anthropic_chat import AnthropicChat
from .anthropic_text import AnthropicClient, AnthropicCompletion, AnthropicPicture
from .calllog import CallLog
from .chat import ChatClient, OpenAIChat
from .completion import CompletionClient, OpenAICompletion
from .openai_client import OpenAIClient
from .picture import OpenAIPicture, PictureClient
from .types import LLMClient


def reader(settings: Settings, model: str | None = None) -> LLMClient:
    """The streaming client of the extraction calls."""
    if settings.provider == "openai":
        return OpenAIClient(model or settings.model)
    return AnthropicClient(model or settings.model)


def chat(settings: Settings, model: str | None = None) -> ChatClient:
    """The chat client (tools, streaming)."""
    if settings.provider == "openai":
        return OpenAIChat(model or settings.model)
    return AnthropicChat(model or settings.model)


def completion(settings: Settings, *, log: CallLog | None = None, model: str | None = None) -> CompletionClient:
    """The client of plain completions (the summaries)."""
    if settings.provider == "openai":
        return OpenAICompletion(model or settings.model, log=log)
    return AnthropicCompletion(model or settings.model, log=log)


def picture(settings: Settings, model: str | None = None, *, log: CallLog | None = None) -> PictureClient:
    """The client that reads a picture."""
    if settings.provider == "openai":
        return OpenAIPicture(model or settings.model, log=log)
    return AnthropicPicture(model or settings.model, log=log)
