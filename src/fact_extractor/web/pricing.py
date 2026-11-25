"""Model prices moved to `fact_extractor.llm.cost`; this module keeps the old names and the chat log's `fill_costs`.

The notes on the price tables and their estimates are in llm/cost.py.
"""

from __future__ import annotations

from ..llm.cost import CHAT, DECISIONS, Price, estimate


def cost(prices: dict[str, Price], model: str, input_tokens: int | None, cached_tokens: int | None = 0,
         output_tokens: int | None = 0) -> float | None:
    """Estimated dollars for one call, or None for a model with no known price or no token counts."""
    return estimate(prices, model, input_tokens, cached_tokens=cached_tokens, output_tokens=output_tokens)


def fill_costs(events: list[dict]) -> list[dict]:
    """Price session log events written before costs were logged, from the model and token counts they
    kept, at today's prices. Events that already have a cost keep it. A turn_end whose cost is added
    here is marked `cost_added_later`."""
    llm: dict[str, float] = {}
    dec: dict[str, float] = {}
    priced: set[str] = set()
    out = []
    for e in events:
        e = dict(e)
        turn = e.get("turn_id", "")
        if e.get("event") == "llm_call":
            usd = e.get("cost_usd")
            if usd is None:
                usd = cost(CHAT, e.get("model") or "", e.get("input_tokens"), e.get("cached_tokens"), e.get("output_tokens"))
                if usd is not None:
                    e["cost_usd"] = round(usd, 8)
            if usd is not None:
                llm[turn] = llm.get(turn, 0) + usd
                priced.add(turn)
        call = e.get("call")
        if isinstance(call, dict):
            usd = call.get("cost_usd")
            if usd is None:
                usd = cost(DECISIONS, call.get("model") or "", call.get("input_tokens"))
                if usd is not None:
                    e["call"] = {**call, "cost_usd": round(usd, 8)}
            if usd is not None:
                dec[turn] = dec.get(turn, 0) + usd
                priced.add(turn)
        if e.get("event") == "turn_end" and isinstance(e.get("totals"), dict) and "cost_usd" not in e["totals"] and turn in priced:
            a, b = llm.get(turn, 0.0), dec.get(turn, 0.0)
            e["totals"] = {**e["totals"], "llm_cost_usd": round(a, 8), "decisions_cost_usd": round(b, 8),
                           "cost_usd": round(a + b, 8)}
            e["cost_added_later"] = True
        out.append(e)
    return out
