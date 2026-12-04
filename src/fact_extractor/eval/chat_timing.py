"""Where a chat conversation's seconds and dollars went, read from its session log (`chat/log.py`). No model call.

Every call of the chat model is an `llm_call` event with a purpose; the judge's call is the `call` of a `feedback` event; the
write-up tool's own two calls are `llm_call`s too (`writeup_plan`, `writeup_write`); a tool's seconds are its `tool` event.
They are grouped by what the call was for, so a change to one stage shows where it moved the time:

    breakdown            the question split into parts, before the plan
    explore: lookups     a planner round that calls read tools
    explore: propose     a planner round that calls propose_plan (a refused one included)
    loop: tools          a round of the plan being carried out that calls tools other than update_plan
    loop: tick only      a round whose only calls are update_plan: it ticks steps and nothing else
    loop: draft          a round that ended in text, with no tool call (compose replaces it)
    compose              the reply written with reasoning, from what the plan found
    judge                the Decisions call that sorts the customer's reply to a waiting plan
    writeup plan / write the `summarise` tool's two model calls
    tools                every tool's seconds (the write-up's calls are counted under their own names, not twice)
    not in a call or tool   the turn's seconds that no call or tool accounts for

Also counted: turns answered from the lookups, drafts, tick-only rounds, and plan-tool calls the guards refused, by reason.
The counts and groups are those of docs/chat-speed-review.md (sections 3 and 3a).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec, flag, number, recs, sub, text

ORDER = ("breakdown", "explore: lookups", "explore: propose", "loop: tools", "loop: tick only", "loop: draft", "compose",
         "judge", "writeup plan", "writeup write", "tools", "not in a call or tool")
WRITEUP = {"writeup_plan": "writeup plan", "writeup_write": "writeup write"}
PLAN_TOOLS = ("propose_plan", "update_plan")
REASON_CHARS = 70
FROM_LOOKUPS = "answered from the lookups"


@dataclass
class Spend:
    calls: int = 0
    seconds: float = 0.0
    usd: float = 0.0

    def add(self, other: Spend) -> None:
        self.calls += other.calls
        self.seconds += other.seconds
        self.usd += other.usd


@dataclass
class Timing:
    """The spend of one or more conversations, by kind of call, and how often the habits of section 3 of the review showed."""

    wall: float = 0.0  # the turns' own seconds, from their `turn_end`
    conversations: int = 0
    turns: int = 0
    spend: dict[str, Spend] = field(default_factory=dict)
    from_lookups: int = 0  # turns whose reply the planner's lookups already held
    drafts: int = 0  # loop rounds that ended in text
    tick_only: int = 0  # loop rounds that only ticked steps
    refused: dict[str, int] = field(default_factory=dict)  # refused propose_plan / update_plan calls, by reason

    def put(self, group: str, *, seconds: float, usd: float = 0.0, calls: int = 1) -> None:
        self.spend.setdefault(group, Spend()).add(Spend(calls, seconds, usd))

    def add(self, other: Timing) -> None:
        for name in ("wall", "conversations", "turns", "from_lookups", "drafts", "tick_only"):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        for group, s in other.spend.items():
            self.spend.setdefault(group, Spend()).add(s)
        for reason, n in other.refused.items():
            self.refused[reason] = self.refused.get(reason, 0) + n

    def accounted(self) -> float:
        return sum(s.seconds for g, s in self.spend.items() if g != ORDER[-1])


def _names(e: Rec) -> list[str]:
    return [text(c, "name") for c in recs(e, "tool_calls")]


def _group(e: Rec) -> str:
    """The kind of call an `llm_call` event is."""
    purpose, names = text(e, "purpose"), _names(e)
    if purpose == "plan_explore":
        return "explore: propose" if "propose_plan" in names else "explore: lookups"
    if purpose in ("loop", "final"):
        return "loop: tick only" if names and all(n == "update_plan" for n in names) else "loop: draft" if not names else "loop: tools"
    return WRITEUP.get(purpose, purpose)


def _num(rec: Rec, key: str) -> float:
    value = rec.get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _count_call(t: Timing, e: Rec) -> None:
    group = _group(e)
    t.put(group, seconds=_num(e, "seconds"), usd=_num(e, "cost_usd"))
    t.drafts += group == "loop: draft" and number(e, "text_chars") > 0
    t.tick_only += group == "loop: tick only"


def _count_tool(t: Timing, e: Rec) -> None:
    if text(e, "name") in PLAN_TOOLS and not flag(e, "ok"):
        reason = f"{text(e, 'name')}: {text(e, 'summary')[:REASON_CHARS]}"
        t.refused[reason] = t.refused.get(reason, 0) + 1


def of_events(events: Iterable[Rec]) -> Timing:
    """The timing of one conversation: its session log's events, in order."""
    t = Timing(conversations=1)
    tool_seconds: dict[str, float] = {}
    writeup_seconds: dict[str, float] = {}
    for e in events:
        kind, turn = text(e, "event"), text(e, "turn_id")
        if kind == "llm_call":
            _count_call(t, e)
            if text(e, "purpose") in WRITEUP:
                writeup_seconds[turn] = writeup_seconds.get(turn, 0.0) + _num(e, "seconds")
        elif kind == "tool":
            tool_seconds[turn] = tool_seconds.get(turn, 0.0) + _num(e, "seconds")
            _count_tool(t, e)
        elif kind == "feedback" and e.get("call"):
            call = sub(e, "call")
            t.put("judge", seconds=_num(call, "seconds"), usd=_num(call, "cost_usd"))
        elif kind == "assistant_message" and FROM_LOOKUPS in str(sub(e, "planning").get("note")):
            t.from_lookups += 1
        elif kind == "turn_end":
            t.turns += 1
            t.wall += _num(sub(e, "totals"), "seconds")
    # the `summarise` tool's seconds hold its two model calls, which are counted under their own names
    t.put("tools", seconds=sum(max(0.0, s - writeup_seconds.get(k, 0.0)) for k, s in tool_seconds.items()), calls=0)
    t.put(ORDER[-1], seconds=max(0.0, t.wall - t.accounted()), calls=0)
    return t


def combine(timings: Iterable[Timing]) -> Timing:
    total = Timing()
    for t in timings:
        total.add(t)
    return total


# --- the report ------------------------------------------------------------------------------------


def _share(part: float, whole: float) -> str:
    return f"{100 * part / whole:>5.0f}%" if whole else "     -"


def _rows(t: Timing) -> list[str]:
    usd = sum(s.usd for s in t.spend.values())
    rows = [f"{'':24}{'calls':>6}{'seconds':>9}{'of time':>8}{'dollars':>10}{'of dollars':>11}"]
    others = [g for g in t.spend if g not in ORDER]
    for group in [*(g for g in ORDER if g in t.spend), *others]:
        s = t.spend[group]
        calls = str(s.calls) if s.calls else "-"
        rows.append(f"{group:24}{calls:>6}{s.seconds:>9.1f}{_share(s.seconds, t.wall):>8}{s.usd:>10.4f}{_share(s.usd, usd):>11}")
    return rows


def report(t: Timing) -> str:
    """Where the seconds and dollars went, by kind of call, and the counts of drafts, tick-only rounds and refused plan calls."""
    if not t.turns:
        return "WHERE THE TIME WENT\n  no turn was logged"
    usd = sum(s.usd for s in t.spend.values())
    lines = ["WHERE THE TIME WENT",
             f"  {t.conversations} conversations, {t.turns} turns, {t.wall:.0f} s of turns, ${usd:.4f} in model calls "
             "(shares are of the turns' seconds; calls run in parallel can add up to more)",
             *(f"  {row}" for row in _rows(t)),
             f"  answered from the lookups: {t.from_lookups} of {t.turns} turns",
             f"  drafts (a loop round that ended in text): {t.drafts}; tick-only rounds: {t.tick_only}",
             f"  refused plan-tool calls: {sum(t.refused.values())}"]
    lines += [f"    {n:>3}  {reason}" for reason, n in sorted(t.refused.items(), key=lambda kv: -kv[1])]
    return "\n".join(lines)


def of_results(timings: Sequence[Timing]) -> str:
    """The report over the conversations of a run."""
    return report(combine(timings))
