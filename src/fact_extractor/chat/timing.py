"""Where a chat conversation's seconds and dollars went, read from its session log (`chat/log.py`). No model call.

The app's Developer page (`GET /api/bids/{bid}/chat/timing`) and the chat eval's report (`eval/chat_eval.py`) use this one
grouping, so a change to one stage shows where it moved the time in both.

Every call of the chat model is an `llm_call` event with a purpose; the judge's call is the `call` of a `feedback` event; the
write-up tool's own two calls are `llm_call`s too (`writeup_plan`, `writeup_write`), and the table tool's (`widget_table`); a tool's seconds are its `tool` event.
They are grouped by what the call was for, so a change to one stage shows where it moved the time:

    breakdown            the question split into parts, before the plan
    winners              what a replacing fact points to, searched before the plan (`winners.py`)
    explore: lookups     a planner round that calls read tools
    explore: propose     a planner round that calls propose_plan (a refused one included)
    plan_heavy           the plan written as text with the tools off, when the rounds ran out (`explore._json_plan`)
    loop: tools          a round of the plan being carried out that calls tools other than update_plan
    loop: tick only      a round whose only calls are update_plan: it ticks steps and nothing else
    loop: draft          a round that ended in text, with no tool call (compose replaces it)
    compose              the reply written with reasoning, from what the plan found
    judge                the Decisions call that sorts the customer's reply to a waiting plan
    writeup plan / write the `summarise` tool's two model calls
    table write         the `table` tool's model calls
    tools                every tool's seconds (the write-up's calls are counted under their own names, not twice)
    not in a call or tool   the turn's seconds that no call or tool accounts for

Also counted: turns answered from the lookups, drafts, tick-only rounds, and plan-tool calls the guards refused, by reason.
The counts and groups are those of docs/chat-speed-review.md (sections 3 and 3a).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec, flag, number, recs, sub, text

# Every group, in the order it is shown: its plain label and one line on what it is. The only place these words live.
GROUPS: dict[str, tuple[str, str]] = {
    "breakdown": ("Splitting the question",
                  "Works out what the answer is made of before anything is looked up; its parts are searched first."),
    "winners": ("Following a replaced fact",
                "When a lookup finds a fact that another fact replaced, one call writes what the newer fact points to; that is searched before the plan."),
    "explore: lookups": ("Looking things up", "Planner rounds that read facts before the plan."),
    "explore: propose": ("Writing the plan", "The planner proposes the steps, and any changes to approve."),
    "plan_heavy": ("Writing the plan without tools",
                   "When the planner ran out of rounds or answered without a plan: one call writes the plan as text, with the tools switched off."),
    "loop: tools": ("Carrying out the plan", "Rounds that run the plan's steps with tools."),
    "loop: tick only": ("Only ticking steps off", "Rounds that only mark steps done."),
    "loop: draft": ("A draft answer",
                    "A round that answered in text instead of calling tools. Usually Writing the answer writes it again; when the plan lists no change and this is its first round, or when that writer fails, this text is the answer shown."),
    "compose": ("Writing the answer", "The reply, from what was found; the customer sees it as it is written."),
    "judge": ("Reading the reply to a plan", "Sorts a yes, no or change to a plan that waits."),
    "writeup plan": ("Planning a summary", "The summary tool's first model call: it decides the sections and which facts each rests on."),
    "writeup write": ("Writing a summary", "The summary tool's second model call: it writes the summary's text from that plan."),
    "table write": ("Writing a table", "The table tool's model call (one for each 60 facts): it writes one row for each item, citing the facts."),
    "tools": ("Tools", "The tools' own time, mostly the search, which embeds the query."),
    "not in a call or tool": ("Between steps", "Seconds of the turn that no model call or tool accounts for: the app's own work and waiting."),
}
ORDER = tuple(GROUPS)
ROUNDED = ("explore: lookups", "explore: propose", "loop: tools")  # groups whose steps say which round they were
WRITEUP = {"writeup_plan": "writeup plan", "writeup_write": "writeup write", "widget_table": "table write"}
PLAN_TOOLS = ("propose_plan", "update_plan")
# The calls the turn makes itself, one after another. Any other call (the outline's, in dozens at once) is made inside a tool, often in
# parallel: its seconds are already inside that tool's, so they are shown (calls, seconds, dollars) but never counted twice in the turn's time.
TURN_CALLS = ("breakdown", "winners", "plan_explore", "plan_heavy", "loop", "final", "compose", "home_compose", "home_portfolio")
INSIDE_TOOL = "calls made inside a tool, often at the same time: their seconds add up to more than the tool's, and are in its time"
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
        """The turn's seconds that a call or tool accounts for: not the last group, and not the calls made inside a tool (`in_tool`)."""
        return sum(s.seconds for g, s in self.spend.items() if g != ORDER[-1] and not in_tool(g))


def in_tool(group: str) -> bool:
    """Whether a group is calls made inside a tool: any group that is not one of the shown stages (they are named by their purpose)."""
    return group not in ORDER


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
    # the `summarise` and `table` tools' seconds hold their model calls, which are counted under their own names
    t.put("tools", seconds=sum(max(0.0, s - writeup_seconds.get(k, 0.0)) for k, s in tool_seconds.items()), calls=0)
    t.put(ORDER[-1], seconds=max(0.0, t.wall - t.accounted()), calls=0)
    return t


def of_turn(events: Iterable[Rec], turn_id: str) -> Timing:
    """The same timing for one turn: the events of the session with that `turn_id`."""
    return of_events(e for e in events if text(e, "turn_id") == turn_id)


def _before_compose(e: Rec) -> float:
    """The seconds an event adds to the wait for the first words: a call (not the summary tool's own, which its tool event holds),
    a tool, or the judge's call."""
    kind = text(e, "event")
    if kind == "feedback" and e.get("call"):
        return _num(sub(e, "call"), "seconds")
    if kind == "tool" or (kind == "llm_call" and text(e, "purpose") in TURN_CALLS):
        return _num(e, "seconds")
    return 0.0


def first_words_at(events: Iterable[Rec], turn_id: str) -> float | None:
    """Seconds from the turn's start until the answer's first words showed: the seconds of every call and tool before the
    compose call, plus compose's own `first_token_seconds`. None when the turn has no compose call (or none that streamed)."""
    before = 0.0
    for e in (e for e in events if text(e, "turn_id") == turn_id):
        if text(e, "event") == "llm_call" and text(e, "purpose") == "compose":
            first = e.get("first_token_seconds")
            return before + float(first) if isinstance(first, (int, float)) and not isinstance(first, bool) else None
        before += _before_compose(e)
    return None


def step_label(e: Rec) -> str:
    """The plain name of a model call, from the same table: "Looking things up, round 1", "Splitting the question"."""
    group = _group(e)
    label = GROUPS[group][0] if group in GROUPS else text(e, "purpose")
    round_no = e.get("round")
    return f"{label}, round {round_no}" if group in ROUNDED and isinstance(round_no, int) and not isinstance(round_no, bool) else label


def total_seconds(t: Timing) -> float:
    """What the shares are of: the turns' own seconds, or the calls' and tools' when no turn ended (an unfinished turn)."""
    return t.wall or t.accounted()


def combine(timings: Iterable[Timing]) -> Timing:
    total = Timing()
    for t in timings:
        total.add(t)
    return total


# --- the groups as the API gives them ----------------------------------------------------------------


def group_rows(t: Timing) -> list[Rec]:
    """The stages that took any call or time, in the order they are shown (others by their own name last): label, what it is,
    calls, seconds, share of the turns' seconds, dollars."""
    whole = total_seconds(t)
    rows: list[Rec] = []
    for group in [*(g for g in ORDER if g in t.spend), *(g for g in t.spend if g not in ORDER)]:
        s = t.spend[group]
        if not s.calls and not s.seconds and not s.usd:
            continue
        label, about = GROUPS.get(group, (group, INSIDE_TOOL))
        parallel = in_tool(group)
        rows.append({"group": group, "label": label, "about": about, "calls": s.calls, "seconds": round(s.seconds, 3),
                     "share": s.seconds / whole if whole and not parallel else None, "usd": round(s.usd, 8), "parallel": parallel})
    return rows


def refused_rows(t: Timing) -> list[Rec]:
    return [{"reason": r, "count": n} for r, n in sorted(t.refused.items(), key=lambda kv: -kv[1])]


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
        share = "in tool" if in_tool(group) else _share(s.seconds, t.wall)
        rows.append(f"{group:24}{calls:>6}{s.seconds:>9.1f}{share:>8}{s.usd:>10.4f}{_share(s.usd, usd):>11}")
    return rows


def report(t: Timing) -> str:
    """Where the seconds and dollars went, by kind of call, and the counts of drafts, tick-only rounds and refused plan calls."""
    if not t.turns:
        return "WHERE THE TIME WENT\n  no turn was logged"
    usd = sum(s.usd for s in t.spend.values())
    lines = ["WHERE THE TIME WENT",
             f"  {t.conversations} conversations, {t.turns} turns, {t.wall:.0f} s of turns, ${usd:.4f} in model calls "
             "(shares are of the turns' seconds; calls made inside a tool run in parallel and are in its time)",
             *(f"  {row}" for row in _rows(t)),
             f"  answered from the lookups: {t.from_lookups} of {t.turns} turns",
             f"  drafts (a loop round that ended in text): {t.drafts}; tick-only rounds: {t.tick_only}",
             f"  refused plan-tool calls: {sum(t.refused.values())}"]
    lines += [f"    {n:>3}  {reason}" for reason, n in sorted(t.refused.items(), key=lambda kv: -kv[1])]
    return "\n".join(lines)


def of_results(timings: Sequence[Timing]) -> str:
    """The report over the conversations of a run."""
    return report(combine(timings))
