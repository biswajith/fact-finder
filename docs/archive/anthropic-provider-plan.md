> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 13.8 and README.

# Anthropic provider: plan

Goal: one setting picks the provider of the app's model calls, OpenAI (the default, unchanged) or Anthropic (Claude
Haiku 5.5). Prompt caching on Anthropic is the first concern: it is what keeps the cost at OpenAI's level.

## Decided

- `FACT_EXTRACTOR_PROVIDER` = `openai` (default) | `anthropic`; the CLI commands that take `--model` also take `--provider`.
- Default model per provider: openai → `gpt-6-luna`, anthropic → `claude-haiku-5-5`. `FACT_EXTRACTOR_MODEL` still wins.
  A model that does not belong to the provider is refused at load (`claude-*` with openai, `gpt-*` with anthropic).
- Moves with the provider: extraction, chat (with tools), plain completions (summaries), picture reading.
- Stays on OpenAI whatever the provider: the Decisions API (plan judge, pair check, consistency check) and the embeddings
  (search by meaning). Anthropic has neither. They keep needing `OPENAI_API_KEY`; without it they are off, as today.
- Keys: the provider's key (`OPENAI_API_KEY` or `ANTHROPIC_API_KEY`) gates the provider's calls; `OPENAI_API_KEY` gates
  the Decisions and embedding calls.
- Prompts are not changed. The OpenAI path sends exactly what it sends today (the golden wire tests stay green).
- The Anthropic SDK does not retry (`max_retries=0`); `llm.retry` stays the one retry policy.

## Caching on Anthropic (the cost control)

OpenAI caches on its own; Anthropic caches only up to a `cache_control` marker. Render order is tools → system → messages.

- Extraction: system (block 1, marker) + document (user block, marker) + task (no marker). Every call of one document
  reads system + document from the cache. The existing warm-up (first call alone until its first token) writes it once.
- Completions and pictures: marker on the system prompt (it repeats across calls; under 512 tokens it silently does not cache).
- Chat: marker on the last leading system block (caches tools + system together), plus the top-level automatic marker
  for the growing conversation. `allow_tools=False` keeps sending the tools with `tool_choice: none`, so the prefix stays
  the same. `cache_key` has no Anthropic meaning (prefix match); it is accepted and not sent.
- TTL: the default 5 minutes. The calls that share a prefix start well under 5 minutes apart.
- Usage: Anthropic's `input_tokens` is only the uncached tail. The client reports `input_tokens` = tail + cache reads +
  cache writes (the OpenAI meaning the rest of the app uses), `cached_tokens` = cache reads, and a new
  `cache_write_tokens` = cache writes, priced at 1.25x input.

## Other differences the clients handle

- Effort: `none`/`minimal` → thinking disabled, effort `low`; `low`…`max` → adaptive thinking at that effort.
  The chat tool loop runs at `none` (as on OpenAI), so no thinking blocks need replaying with tool results.
- Thinking counts toward `max_tokens`: with thinking on, the cap gets headroom so answers are not cut.
- Structured answers: `output_config.format` with the same JSON schema.
- Chat messages stay OpenAI-shaped in the app; the Anthropic chat client converts them: leading system messages → top-level
  `system`; later system messages → mid-conversation `role: system` messages (Haiku 5.5 supports them); `role: tool` →
  `tool_result` blocks in one user message; assistant `tool_calls` → `tool_use` blocks.
- `stop_reason`: `max_tokens` → truncated; `refusal` → `CallFailed` (Haiku has no fallback model).
- No `temperature`/`top_p`/`top_k`, no assistant prefill (both 400 on Haiku 5.5).
- Prices (per 1M tokens): $0.10 in, $0.01 cache read, $0.125 cache write, $0.50 out; a prompt over 100K tokens costs 5x.

## Steps

1. Foundation: the setting and key checks, `Usage.cache_write_tokens`, the Haiku price, one factory that builds the
   provider's clients, and every call site moved onto it (still OpenAI only).
2. In parallel: (a) Anthropic extraction, completion and picture clients; (b) the Anthropic chat client.
3. Wire both into the factory; DECISIONS entry; AGENTS.md table; `anthropic` dependency.
4. Checks: tests (fakes only), mypy, the architecture tests. Then, with approval, one live run per side on a small case
   to compare cost and cache hits (`OPENAI_API_KEY=` for everything before that).
