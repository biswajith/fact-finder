"""POC of docs/chat-speed-review.md: does /v1/responses take function tools together with a reasoning effort for the chat
model? Chat Completions refuses it (DECISIONS 9.4) and its error names /v1/responses. One small call; spends API tokens.

    uv run python poc/chatspeed/responses_check.py
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

from fact_extractor.settings import Settings, apply_dotenv

MAIN_ENV = Path("/home/biswa/workspace/fact-extractor/.env")
TOOL = {"type": "function", "name": "search", "description": "Search the facts of the bid.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}


async def main() -> int:
    import openai

    apply_dotenv(MAIN_ENV)
    client = openai.AsyncOpenAI(max_retries=0, timeout=60)
    started = time.monotonic()
    try:
        r = await client.responses.create(
            model=Settings.load().model, reasoning={"effort": "low"}, tools=[TOOL],  # type: ignore[list-item]
            input="A three-year contract: which two figures would you look up to work out its total value? Call search for each.")
    except Exception as e:
        print(f"ERROR after {time.monotonic() - started:.1f}s: {type(e).__name__}: {e}"[:500])
        return 1
    print(f"accepted in {time.monotonic() - started:.1f}s; usage {r.usage}")
    for item in r.output:
        print("  ", item.type, getattr(item, "name", ""), getattr(item, "arguments", "") or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
