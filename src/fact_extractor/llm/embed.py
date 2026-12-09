"""The embedding model: texts to vectors, for the chat's search by meaning (chat/vectors.py, DECISIONS 9.24).

OpenAI's embeddings API, at a reduced size (`dimensions`): a bid's few hundred facts fit in memory and are compared there;
nothing is stored at OpenAI. The SDK is imported when a client is built, and it does not retry: a failed call leaves the
search to words alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from .chat import require_key
from .openai_common import failure

if TYPE_CHECKING:
    import openai

EMBED_DIMENSIONS = 512
EMBED_BATCH = 512  # texts per request: well under the API's 2,048


class Embedder(Protocol):
    model: str
    dimensions: int

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in order."""
        ...


class OpenAIEmbedder:
    """OpenAI embeddings, built on first use."""

    def __init__(self, model: str, *, dimensions: int = EMBED_DIMENSIONS, timeout: float = 30.0,
                 api_key: str | None = None) -> None:
        self.model = model
        self.dimensions = dimensions
        self.timeout = timeout
        self._api_key = api_key
        self._client: openai.AsyncOpenAI | None = None

    def _sdk(self) -> openai.AsyncOpenAI:
        if self._client is None:
            import openai

            require_key(self._api_key)
            self._client = openai.AsyncOpenAI(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        return self._client

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        import openai

        out: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH):
            batch = [t or " " for t in texts[start:start + EMBED_BATCH]]  # the API refuses an empty string
            try:
                res = await self._sdk().embeddings.create(model=self.model, input=batch, dimensions=self.dimensions)
            except (openai.APIError, TimeoutError) as e:
                raise failure(e) from e
            out += [list(d.embedding) for d in sorted(res.data, key=lambda d: d.index)]
        return out
