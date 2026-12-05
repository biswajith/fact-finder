"""Model prices, for the cost of each call (the CallLog and the chat session log).

US dollars per 1M tokens, standard tier, read on 2026-11-21 from
https://developers.openai.com/api/docs/models/gpt-6-luna and https://openai.com/index/decisions-api/.
Change them here when the price pages change; logged costs keep the price they were logged at.

Estimates, not invoices: OpenAI reports no cache writes, so its uncached input is priced at the input rate (the API may bill
part of it as a cache write, 1.25x input); a price with `cache_write` (Anthropic) prices the reported writes at that rate. The
Decisions usage report gives no cached count, so all Decisions input is priced as uncached. Both make small differences at
chat sizes.
"""

from __future__ import annotations

from dataclasses import dataclass
from ..domain.usage import Usage


@dataclass(frozen=True)
class Price:
    input: float
    cached_input: float
    output: float
    long_context_over: int | None = None  # above this many input tokens the whole request costs more
    long_input_factor: float = 1.0
    long_output_factor: float = 1.0
    cache_write: float | None = None  # per 1M tokens written to the cache; None: priced as input


CHAT: dict[str, Price] = {
    # Prompts over 272K input tokens: 2x input and cache rates, 1.5x output, for the full request.
    "gpt-6-luna": Price(0.10, 0.01, 0.50, long_context_over=272_000, long_input_factor=2.0, long_output_factor=1.5),
    # Read on 2026-11-30 from https://developers.openai.com/api/docs/models/gpt-6.2-sol (standard tier). The page names no
    # long-context surcharge, so none is applied here.
    "gpt-6.2-sol": Price(2.00, 0.10, 10.00),
    # Read on 2026-12-04 from Anthropic's model docs. Prompts over 100K tokens are billed at $0.50 in / $2.50 out (5x) for the whole
    # request; cache reads cost 0.1x input, 5-minute cache writes 1.25x.
    "claude-haiku-5-5": Price(0.10, 0.01, 0.50, long_context_over=100_000, long_input_factor=5.0, long_output_factor=5.0,
                              cache_write=0.125),
}

# The Decisions API bills input tokens only; there are no output-token charges.
DECISIONS: dict[str, Price] = {
    "gpt-6-luna": Price(0.10, 0.01, 0.0),
}


def estimate(prices: dict[str, Price], model: str, input_tokens: int | None, *,
             cached_tokens: int | None = 0, output_tokens: int | None = 0,
             cache_write_tokens: int = 0) -> float | None:
    """Estimated dollars for one call, or None for a model with no known price or no token counts."""
    p = prices.get(model)
    if p is None or input_tokens is None:
        return None
    cached = min(cached_tokens or 0, input_tokens)
    writes = min(cache_write_tokens, input_tokens - cached)
    fi = fo = 1.0
    if p.long_context_over is not None and input_tokens > p.long_context_over:
        fi, fo = p.long_input_factor, p.long_output_factor
    write_rate = p.input if p.cache_write is None else p.cache_write
    return ((input_tokens - cached - writes) * p.input * fi + cached * p.cached_input * fi + writes * write_rate * fi
            + (output_tokens or 0) * p.output * fo) / 1_000_000


def cost(usage: Usage, model: str) -> float | None:
    """Estimated dollars of one call from its usage; None when the model has no known price."""
    return estimate(CHAT, model, usage.input_tokens,
                    cached_tokens=usage.cached_tokens, output_tokens=usage.output_tokens,
                    cache_write_tokens=usage.cache_write_tokens)
