## Part B: Chat

Planner: read-only. Everything below was checked against the code at e247145 on 2026-12-09. Probes were run from the
scratchpad only (`probe/probe_allow.py`, `probe/probe_final.py` as pytest plugins; `probe/t7/*.py` as throwaway tests);
nothing in the repo was changed. Commands below use `OPENAI_API_KEY=` (empty) on every pytest/CLI call.

Build order recommended: 36 (chat pieces) -> 1 (+41 scripted test) -> 7 (+41 report test) -> 12 -> 13 -> 11 (+41 offer test)
-> 22 -> 21(a) -> 43 (eval runner, no model run). Items 12 and 13 can go in parallel with 1 and 7 only if the implementer keeps
them in separate commits (they touch different files except none overlap: 12 = args.py/tools_write.py, 13 = tools_read.py).
Memory says "one builder at a time": run them one after another.

---

### Item 36 (chat pieces): dead fields and imports in chat/   (size S · risk low)
- **Problem**: `HeadlessResult.written` and `.totals` are read by nobody in src; `card_state.STATES` is read by nobody; two
  unused imports in chat/; `Route.source "forced"` was listed as dead.
- **Verified**:
  - `src/fact_extractor/chat/headless.py:98,102`: `written: tuple[Rec, ...]  # the correction-log entries written during the turn`
    and `totals: Rec = field(default_factory=dict)`. Readers of `.written` are tests only: `tests/chat/test_headless.py:62,90,101`,
    `tests/chat/test_conflict_run.py:108-109`. `.totals` has no reader at all (grep `result.totals|\.totals\[` in src and tests:
    only `TurnLog.totals` and outline's own `run.totals`). `written` is also wrong in principle: `ledger.log()[log_start:]` holds
    every writer's entries (item 7); the conflict runner already uses `conflict_runs.written_by(log, run_id)` instead
    (`chat/conflict_runner.py:165,171`).
  - `src/fact_extractor/chat/card_state.py:19`: `STATES: Final = (NOT_WRITTEN, QUEUED, RUNNING, DONE, FAILED, STALE)`; no reader in
    src, tests or web (web has its own unrelated `STATES` in `web/src/lib/bidsView.ts`). `Final` is imported only for it.
  - `uvx ruff check --select F401,F811 src/fact_extractor/chat tests/chat` (ruff is not a dev dependency yet, item 27; `uvx`
    worked offline here) gives exactly: `chat/bidrecord.py:19` `Rec`, `chat/headless.py:28` `..ledger.entries`,
    `tests/chat/test_card_conflict.py:15` `ChatEvent`.
  - **`Route.source "forced"` is NOT dead.** `chat/turn.py:211` `route = Route("forced")` and `:408` write it; `Route.record()`
    (`chat/plan.py:111`) stores it on every reply's `planning`, the turn log's `route` event carries it, `eval/chat_eval.py:354`
    reads it into `routed`, and the Ayar skill tells developers how to read it (`.claude/skills/ayar/TICKETS.md:151`
    "`source: forced` is a new message, `source: plan` is a reply to a plan that waited"). Renaming the value would change stored
    messages and the Java port for no gain. What is dead is the *other* "forced": `Feedback.source` (`chat/plan.py:136`
    comment `"judge", "forced", "fallback"`): src only produces `"judge"` and `"fallback"` (`chat/judge.py:53,58,59`); only the
    test stubs `tests/chatkit.py:108` and `tests/eval/test_chat_eval.py:58` pass `"forced"`.
- **Decision check**: none found (`grep -n "STATES\|HeadlessResult\|totals" docs/DECISIONS.md` gives nothing relevant).
  `docs/CHAT.md` section "The card turn" does not mention `written`/`totals`.
- **Change**:
  1. `chat/headless.py`: delete `written` and `totals` from `HeadlessResult`; `_result` becomes
     ```python
     return HeadlessResult("" if s.error else stored, steps, cost, s.error or "",
                           shown_plan(s.route) if s.route is not None and s.route.steps else "")
     ```
     `field` is then unused in the `dataclasses` import (keep `dataclass, replace`). Delete `from ..ledger import entries`.
  2. `chat/card_state.py`: delete the `STATES` line and `from typing import Final`.
  3. `chat/bidrecord.py:19`: drop `Rec` from the import.
  4. `chat/plan.py:136`: comment becomes `# "judge", or "fallback" when the judge failed or was unsure`. `tests/chatkit.py:108`
     and `tests/eval/test_chat_eval.py:58`: `Feedback(self.verdict, "judge")`. Keep `Route.source` as it is.
  5. `tests/chat/test_card_conflict.py:15`: delete the `ChatEvent` import.
- **Delete**: the two fields, `STATES`, the imports above.
- **Tests**: rewrite the readers of `.written`:
  - `tests/chat/test_headless.py:62` `result.written == ()` -> `ledger.log() == []`; `:90` drop `and result.written == ()` (the
    line already asserts `ledger.log() == []`); `:101` -> `result.ok and [e["op"] for e in ledger.log()] == ["edit"]`.
  - `tests/chat/test_conflict_run.py:108-109` -> `assert [(e["op"], e["choice"], e["run"]) for e in ledger.log()] == [...]` and
    drop the second line (it compared the two).
  No new test: deleting a field is checked by mypy and the suite.
- **Regenerate**: nothing.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/chat tests/eval -q` green; `uv run mypy` clean (after item 9);
  `uvx ruff check --select F401,F811 src/fact_extractor/chat tests/chat` prints "All checks passed!".
- **Touches**: chat/headless.py, chat/card_state.py, chat/bidrecord.py, chat/plan.py, tests/chatkit.py, tests/eval/test_chat_eval.py,
  tests/chat/test_headless.py, tests/chat/test_conflict_run.py, tests/chat/test_card_conflict.py.
  **Must not touch**: `Route`, turn.py, the web.
- **Order and collisions**: item 36's other pieces (Part elsewhere: outline/draft.py, api/conflicts.py imports, card_results.read_result)
  are not in these files. Item 27 (ruff config) may auto-fix the same imports: whichever lands second finds them gone. Item 21(a)
  edits headless.py after this. Item 1 edits test_headless.py `test_the_round_limit_stops_the_turn` (different test).
- **Behaviour change**: none (the API never exposed `HeadlessResult`).
- **Open questions**: none.

---

### Item 1: running out of rounds is never reported   (size S · risk med)
- **Problem**: a chat turn, a card or a conflict run that uses every tool round ends as if it had answered normally. The chat shows
  no error; a card is saved `done`; a conflict run is judged only by its last line (`APPLIED` after being cut short counts as
  applied). The fake model hides it by returning tool calls on a call where real models cannot.
- **Verified**:
  - The last round sends the tools switched off: `chat/rounds.py:86`
    `plan = CallPlan("final" if r.last else "loop", r.number + 1, s.cache_key, allow_tools=not r.last)`.
  - Both real clients then forbid tool calls: `llm/chat.py:153` `tool_choice="none" if send_tools and not allow_tools else openai.omit`,
    `llm/anthropic_chat.py:256` `tool_choice={"type": "none"} if send_tools and not allow_tools else anthropic.omit`. So `r.calls`
    is empty on the last round in production.
  - Detection only looks at calls: `chat/rounds.py:260-264`
    ```python
    def _end(s: TurnState, r: Round, limit: int) -> list[Rec]:
        if r.calls:
            s.error = f"Stopped after {limit} rounds of tool calls."
    ```
    so `s.error` is never set in production.
  - The fake ignores the flag: `llm/scripted.py:121-129` records `allow_tools` and plays the scripted turn whatever it is;
    `tests/chatkit.py:32-38` (`ScriptedChat.stream`) does the same.
  - Where "ran out" really is: the loop runs `range(limit + 1)` and builds `Round(number, number == limit, ...)`
    (`rounds.py:270-271`). Round `limit` is reached only when every earlier round called tools (or one was sent back once by
    `_send_back`, `rounds.py:190-201`, which also consumes a round). So "reached `r.last`" is exactly "ran out".
  - What each caller does with `s.error`: the chat (`turn.py:416-425`) yields an `error` event and stores the reply with the
    model's wrap-up text (`answer or s.error`); the web shows the error while streaming (`web/src/lib/chatStream.ts:54`). A
    headless turn returns `text=""` when `s.error` (`headless.py:187`): a card goes to `CardRunner.failure` which keeps the
    earlier answer with the error (`card_runner.py:103-117`; state `FAILED` via `card_state.freshness`, `card_state.py:43-44`);
    a conflict run goes `failed` with the error (`conflict_runner.py:175-176`).
  - Docs: `docs/CHAT.md:195` says "Running out of rounds is reported as an error on the reply." DECISIONS 9.5 (doc line 336):
    "On the last round the tools are still sent but switched off ... and a wrap-up prompt says what couldn't be confirmed."
  - Probes (scratchpad plugins over the whole suite, 3,190 tests outside tests/architecture):
    - tests whose script returns a ToolCall on a call with tools off: exactly 3, all round-limit tests:
      `tests/chat/test_chat_loop.py::test_round_limit`, `tests/chat/test_chat_plan.py::test_a_plan_gets_more_rounds`,
      `tests/chat/test_headless.py::test_the_round_limit_stops_the_turn`.
    - tests that reach `r.last` at all: those 3 plus `test_chat_loop.py::test_the_last_round_has_no_tools_so_the_model_answers`
      (asserts `"error" not in types(events)`: it pins today's silent behaviour) and
      `test_chat_loop.py::test_the_last_round_run_again_is_not_wrapped_up_twice` (asserts text only; unaffected).
    - Direct `Scripted.stream` callers: `tests/foundation/test_llm.py:489` scripts a ToolCall with `tools=[]`.
  - Frequency: no local log reached a `final` call (`rg '"purpose": ?"final"'` over runs, runs-live, runs-live-b: 0; 53 `loop`
    calls). Rare, so the behaviour change is small.
  - Correction to the review: "Card that ran out is saved as done" is right; it also applies to conflict runs, which is the
    riskier case (a cut-short run can close `APPLIED`).
- **Decision check**: DECISIONS 9.5 (round limits, wrap-up prompt): kept; the wrap-up answer is still written and shown.
  CHAT.md section 6 already promises the error; this item makes the code do what the doc says. DECISIONS 10.13 (card runner) and
  9.54 (a failed run offers "Take back the answer" and "Continue in the chat", never "Try again"): a run that ran out becomes
  `failed`, which those rules already cover.
- **Change**:
  1. `src/fact_extractor/chat/rounds.py` `_end` (same signature):
     ```python
     def _end(s: TurnState, r: Round, limit: int) -> list[Rec]:
         """The loop ends: the model answered, or this was the last call, which runs only when every round before it called tools:
         the rounds ran out, and the error says so beside the answer written with the tools switched off (CHAT.md section 6). The
         listed changes still not made are said in the reply."""
         if r.last:
             s.error = f"Stopped after {limit} rounds of tool calls."
         return _not_made_note(s)
     ```
     Error text unchanged (it is already what tests and the doc expect). Update the module docstring line 3-5 ("after MAX_ROUNDS
     rounds ... and the model must answer with what it found") to add "; the turn then ends with the error `Stopped after N rounds
     of tool calls.`". `Round.ends` stays.
  2. `src/fact_extractor/llm/scripted.py`: make the fake behave like the real clients. Add below `ChatCall`:
     ```python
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
     ```
     `from .chat import ChatEvent, ChatMessage, ToolCall, ToolSpec`. In `Scripted.stream`: compute
     `on = tools_on(tools, allow_tools=allow_tools, effort=effort)` and `yield played(event, on)`.
     Raise, do not drop: a dropped call would let a wrong script pass silently; an AssertionError inside a turn becomes the turn's
     error (`turn.py:233-234`) and the test fails loudly on its own assertions.
  3. `tests/chatkit.py` `ScriptedChat.stream`: same two lines (`from fact_extractor.llm.scripted import ChatCall, played, tools_on`;
     `on = tools_on(tools, allow_tools=allow_tools, effort=effort)`; `yield played(item, on)`). The other test subclasses
     (`tests/cardkit.py` CardChat yields text only; `test_conflict_runner.Gated`, `test_card_conflict`, `test_headless.Writer` call
     `super().stream`) need nothing.
  4. Docs: `docs/CHAT.md` section 6 "Rounds" bullet: after "Running out of rounds is reported as an error on the reply." add "A card
     or a conflict-decision run that runs out fails with that error (the card keeps its earlier answer)." Section "The card turn"
     (CHAT.md:294-301): add the same half-sentence after "A round limit ... are parameters". DECISIONS 9.5: add a sub-bullet
     "Running out is an error: the chat shows it beside the wrap-up answer; a card or a conflict run that runs out fails
     (2026-12-xx). Before, the error was only set when the last call still asked for tools, which the real clients never allow."
  5. `chat/headless.py` docstring bullet "the round limit, ..." add "; running out fails the turn".
- **Delete**: nothing becomes dead (`Round.ends` still needs `self.last` for the loop end).
- **Tests** (all offline, `ScriptedChat` / `Scripted`):
  - `tests/foundation/test_llm.py`: new `test_scripted_refuses_a_tool_call_on_a_call_with_the_tools_off` (parametrize three
    ways: `allow_tools=False`, `effort="low"`, `tools=[]`): `Scripted(chat_turns=[[ToolCall("c1","search","{}")]]).stream(...)`
    raises `AssertionError` matching "tools off"; with tools on it yields the call. Fix
    `test_scripted_plays_chat_turns_completions_and_decisions:489` to pass `[SPEC]` (a one-tool list, e.g.
    `[{"type":"function","function":{"name":"search","parameters":{}}}]`) on the first call.
  - `tests/chat/test_chat_loop.py::test_round_limit`: script `MAX_ROUNDS` tool rounds then `["Here is what I found."]`; assert
    `types(events)[-2:] == ["error", "done"]`, `events[-2]["message"] == "Stopped after 8 rounds of tool calls."`,
    `events[-1]["message"]["text"] == "Here is what I found."`, tool events == MAX_ROUNDS, `model.chat_calls[-1].allow_tools is False`.
  - `test_chat_loop.py::test_the_last_round_has_no_tools_so_the_model_answers`: change `"error" not in types(events)` to the error
    assertion above (or fold it into `test_round_limit` and delete one of the two: they now test the same thing; prefer keeping
    the Greedy one, which also pins that the tool list is the same on every call, and delete `test_round_limit`).
  - `tests/chat/test_chat_plan.py::test_a_plan_gets_more_rounds`: `loop = [... for i in range(PLAN_ROUNDS)]` then `["Done."]`;
    keep the `after {PLAN_ROUNDS} rounds` assertion.
  - `tests/chat/test_headless.py::test_the_round_limit_stops_the_turn`: `ScriptedChat(*[[call(...)] for i in range(2)], ["Partial."])`;
    assert `result.error == "Stopped after 2 rounds of tool calls."`, `result.text == ""`, `len(result.steps) == 2`,
    `len(model.chat_calls) == 3`.
  - `tests/chat/test_conflict_runner.py`: new `test_a_run_that_runs_out_of_rounds_fails_even_when_it_says_applied`: model =
    `ScriptedChat(*[[call("get_fact", f"c{i}", fact_id="f_a")] for i in range(CONFLICT_ROUNDS)], ["APPLIED"])`; `runner_for`,
    `answered(..., "Fix it.", "run_r")`, `start`, `wait_idle`; record `status == "failed"`, `error == "Stopped after 10 rounds of
    tool calls."`. Import `CONFLICT_ROUNDS` from `chat.conflict_spec`.
  - Failing-first: with step 1 reverted, the conflict-runner test sees `applied` and the headless test sees `error == ""`; with
    step 2 reverted, the new test_llm test does not raise.
- **Regenerate**: nothing (no prompt bytes change).
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/chat tests/foundation/test_llm.py tests/eval -q` green, then the whole
  `OPENAI_API_KEY= uv run pytest -q`; `uv run mypy` clean.
- **Touches**: chat/rounds.py, chat/headless.py (docstring), llm/scripted.py, tests/chatkit.py, tests/foundation/test_llm.py,
  tests/chat/test_chat_loop.py, tests/chat/test_chat_plan.py, tests/chat/test_headless.py, tests/chat/test_conflict_runner.py,
  docs/CHAT.md, docs/DECISIONS.md. **Must not touch**: llm/chat.py, llm/anthropic_chat.py (real clients are right),
  chat/home/portfolio.py (see below).
- **Order and collisions**: item 20 (manual `notify_change`) edits `rounds._execute` in the same file: different function, no
  conflict. Item 36 edits test_headless.py lines 62/90/101 first. Item 41 "scripted client honouring allow_tools" is the
  test_llm test above. Item 38 (golden) uses `Scripted(chat_turns=...)`: the probe shows its script never calls a tool on a
  tools-off call, so it keeps passing.
- **Behaviour change**: (a) chat: a turn that uses every round now shows "Stopped after 8 rounds of tool calls." (16 with a plan)
  under the wrap-up answer; the stored text is the same; the turn log's `turn_end` carries the error; the safety card for an
  Ambiguous `set_value` is not built when this error is set (`turn.py:401`, existing rule for any error). (b) a card that runs out
  is `failed` (earlier answer kept) instead of `done`. (c) a conflict run that runs out is `failed` instead of following its last
  line. (d) `eval chat` counts such a case as failed (`chat_eval.py:332`). Java port: one more path that sets the error.
- **Open questions for the owner**:
  - Should a card that runs out keep the wrap-up answer as its answer (marked "partial") instead of failing? Default: fail, as for
    any other error; the wrap-up text is in the card's log. A partial-card state would be a new card state and a web change.
  - The Bids-page chat (`chat/home/portfolio.py:48-67`, 4 rounds then a tools-off answer) has the same shape and never reports
    running out. Default: leave it (its prompt is a listing tool with an answer call; DECISIONS says nothing); say if it should
    match.

---

### Item 7: "what changed" and `unmade` count other writers   (size S · risk low)
- **Problem**: the turn's own changes are found as "entries after `log_start` with source chat" (report) or "every entry after
  `log_start`" (`made_ids`). A conflict run, the page or a second turn writing at the same time is counted as this turn's.
- **Verified**:
  - `chat/report.py:16-23`: `for e in ctx.ledger.log()[ctx.log_start:]: if text(e, "source") == "chat": out.add(...)`.
  - `chat/guards.py:108-118` `made_ids`: no source filter at all: `for e in log[ctx.log_start:]: ...`.
  - Conflict-run writes are `source="chat"` (`chat/tools_write.py:60,74,90,207`) through `Ledger.tagging(choice, run)`
    (`ledger/service.py:66-72`), whose `_append` stamps `choice` and `run` on add/edit/delete/set_value/retire
    (`ledger/service.py:120-124`). The chat's own writes carry no `run` (its `resolve_conflict` calls `ledger.resolve(..., source="chat")`
    with `run=None`, `tools_write.py:244`; the picks' changes it writes carry `choice` only, `service.py:459-464`).
  - Reproduced offline (`scratchpad/probe/t7/test_item7_repro.py`): chat ctx, then a chat edit of f_d1, a tagged run edit of
    f_d3 and a page edit of f_d3, all after `log_start` -> `made_ids == {"f_d1", "f_d3"}` (f_d3 is not this turn's). The chat's
    report showed only f_d1, because `Ledger.corrections()` hides entries owned by a choice (`service.py:486-498`) and the page
    edit has source ui: **so the review's claim is wrong for the chat's report with a conflict run**, right for `made_ids`.
  - Second repro (`t7/test_item7_repro2.py`): a conflict run's own ctx (tagged view), then a plain chat edit of f_d1 -> the run's
    report lists f_d1. That report is stored on the run's reply in its log (`RunLog.append_message`, `headless.py:63-64`;
    `ledger/conflict-runs/<run>.log.jsonl`) and in the `assistant_message` log event (`turn.py:435-436`): what Ayar reads.
    Card turns (no write tool) get the same wrong report in `cards/<card>.jsonl`.
  - Two chat turns on one bid at once (two tabs) both write untagged `source="chat"`: nothing in an entry tells them apart
    (Ayar already says so: `TICKETS.md` G1 "The only link between a ledger entry and its turn is the time and the fact ID").
- **Decision check**: DECISIONS 9.31 (doc line 401-405): the report is "the Changes page's own rows for entries the chat wrote this
  turn", "built from the ledger, so it cannot claim a change that was not made". This item enforces it. 9.54: the run's writes are
  tagged with the run ID ("ownership is explicit"): the filter uses that tag.
- **Change** (plain version):
  1. `src/fact_extractor/ledger/service.py`, after `tagging`:
     ```python
     @property
     def run_tag(self) -> str:
         """The run ID this view stamps on what it writes (`tagging`); "" for the plain ledger."""
         return self._tag[1]
     ```
  2. `src/fact_extractor/chat/guards.py`, above `made_ids`:
     ```python
     def own_entries(ctx: Ctx) -> list[Rec]:
         """The entries this turn wrote: after the turn began, written by a tool (source chat), and carrying the run tag of the ledger
         the turn writes through (none for the chat, the run's ID for a conflict-decision run). The page, a conflict run beside a
         chat turn, or the chat beside a run, are not this turn's."""
         run = ctx.ledger.run_tag
         return [e for e in ctx.ledger.log()[ctx.log_start:] if text(e, "source") == "chat" and text(e, "run") == run]
     ```
     `made_ids`: keep `log`/`by_id` for undo targets, loop over `own_entries(ctx)` instead of `log[ctx.log_start:]`.
  3. `src/fact_extractor/chat/report.py` `_chat_ids`: loop over `own_entries(ctx)` (import from `.guards`, already imported for
     `unmade`); drop the source check; docstring: "an entry another writer made in the same seconds is not the chat's".
  4. `src/fact_extractor/chat/headless.py`: a turn that offers no tool that changes anything has nothing to report:
     ```python
     def _report(self, reply: Rec) -> None:
         """No report for a turn that can change nothing (a card): what it would list was written by someone else."""
         if any(BY_NAME[n].changes for n in self.agent.offered or ()):
             super()._report(reply)
     ```
     (`BY_NAME` is already imported there; the same test is in `_explore`, `headless.py:153`.)
- **Heavier option (not proposed)**: stamp every chat turn's writes with its turn ID (a new `turn` field on ledger entries) so two
  concurrent chat turns are told apart and Ayar gets a link from entry to turn. Changes the ledger format (Java port) and every
  write path; only worth it if two-tab chats are real.
- **Delete**: the source check in `_chat_ids`.
- **Tests** (offline):
  - `tests/chat/test_chat_report.py`: new `test_a_write_by_the_page_or_a_conflict_run_during_the_turn_is_not_the_chats`:
    `ctx = ctx_of(ws, svc)` (chatkit) with `log_start=len(ws.log())`; `ws.edit_fact("f_d1", {...}, source="chat")`;
    `ws.tagging("r_x","run_9").edit_fact("f_d3", {...}, source="chat")`; `ws.edit_fact("f_d3", {...}, source="ui")`;
    `ctx.plan, ctx.plan_changes = [Step("x")], {"f_d1","f_d3"}`; assert `made_ids(ctx) == {"f_d1"}` and `unmade(ctx) == ["f_d3"]`.
    Failing-first: today `made_ids == {"f_d1","f_d3"}` (reproduced).
  - same file: `test_a_conflict_runs_report_lists_only_what_the_run_wrote`: ctx over `ws.tagging("r_x","run_9")`; a tagged edit
    and a plain chat edit; `build(ctx, None)` has no row for the plain edit (today it does: reproduced). For a real owner use a
    real resolve: `raised(...)` + `ws.resolve(cid, None, "words", source="ui", run="run_9")` as in `test_conflict_runner.answered`,
    so the run's tagged entry is owned and the report is None.
  - `tests/chat/test_headless.py`: `test_a_card_turn_stores_no_report`: a card turn (default offer) while the test writes
    `ledger.edit_fact(..., source="chat")` from a `progress` callback on the first `tool` event; the stored reply in
    `cards/users.jsonl` has no `report`.
  - Existing to re-run: `tests/chat/test_chat_plan.py::test_a_restore_or_a_resolve_counts_as_the_change_it_makes` (chat writes,
    stays green), all of test_chat_report.py, test_conflict_run.py, test_conflict_runner.py.
- **Regenerate**: nothing.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/chat tests/ledger -q` green; `uv run mypy` clean.
- **Touches**: ledger/service.py (one property), chat/guards.py, chat/report.py, chat/headless.py, tests/chat/test_chat_report.py,
  tests/chat/test_headless.py, docs/DECISIONS.md (9.31 sub-bullet: "only entries the turn wrote: source chat with the run tag of
  the ledger it writes through; a turn that offers no change tool has no report"), docs/CHAT.md (report paragraph, if it says
  "entries after the turn began"). **Must not touch**: `Ledger._append`, `team.choice_owners`, the web.
- **Order and collisions**: item 4 and item 10 edit `ledger/service.py` (`_append`, `log`); this adds one property next to
  `tagging` only. Item 22 edits guards.py lines 30-37 (and shifts Ayar citations); land 7 first or second, but re-check
  `guards.py:97-99` citation after both. Item 36 removes `HeadlessResult.written` (which had the same all-writers flaw).
- **Behaviour change**: the chat's "not made" note and send-back now fire when only someone else changed a listed ID (before, a
  page edit of that fact during the turn hid the note). A conflict run's and a card's logged report no longer claim the chat's
  writes; card logs carry no report. API: none (the stored chat reply's report could only shrink in a two-writer race).
- **Open questions**: tag chat writes with a turn ID (heavier option above)? Default: no, until two concurrent chat turns on one bid
  are seen in a ticket.

---

### Item 12: `set_value.kind` required in the schema but silently "update"   (size S · risk low)
- **Problem**: the model is told `kind` is required, but a call without it runs as `update`. `kind` changes what happens
  (`decision` settles a conflict and adds the open-conflict note; `correction` writes nothing when the value is unchanged), so a
  silent default can do the wrong thing.
- **Verified**:
  - `chat/args.py:209-214`:
    ```python
    class SetValueArgs(Args):
        model_config = soft_required("kind", "reason")
        ...
        kind: Annotated[str, Field(json_schema_extra=choice(("correction", "update", "decision")))] = "update"
    ```
    `soft_required` (`args.py:28-35`) adds names to the schema's `required` list while the model accepts calls without them; the
    module docstring (`args.py:4-5`) calls `reason` and `kind` fields "the tool never needed".
  - `chat/tools_write.py:207` `ctx.ledger.set_value(a.key, a.value, a.kind or "update", ...)` and `:220` `a.kind == "decision"`.
  - A wrong value is already refused precisely: `ledger/service.py:286-287` `kind must be one of ...`.
  - The schema sent to the model does not change when the default goes: `chat/schema.py` drops defaults (`_KEPT = ("type", "enum",
    "description")`) and `required` today is `[key, value, kind, reason]`; with `kind` truly required pydantic gives
    `[key, value, kind]` and `soft_required("reason")` appends `reason`: same list, same order. So no prompt byte changes.
  - Logged live calls: the 5 `set_value` calls in local logs all sent `kind` (`grep` over runs*/).
  - Tests relying on the silent default: 18 calls without `kind` (`grep '"set_value"[^)]*key=' | grep -v kind=`):
    `tests/chat/test_chat_ask.py` 10, `tests/chat/test_chat_values.py` 5, `tests/chat/test_chat_refusals.py` 3. No eval YAML relies on
    it (evals are model-driven).
- **Decision check**: DECISIONS 9.38 (doc line 432): "Each tool states every requirement, code checks it strictly ... and never repair
  silently". The soft default contradicts it. No entry records `soft_required` as intended for `kind`.
- **Change**:
  1. `chat/args.py` `SetValueArgs`: `model_config = soft_required("reason")`;
     `kind: Annotated[str, Field(json_schema_extra=choice(VALUE_KINDS))]` with no default. Use the ledger's tuple
     (`from ..ledger import entries` -> `entries.VALUE_KINDS`; checked: `ledger/entries.py:35` is
     `("correction", "update", "decision")`, the same order, so the enum bytes sent to the model do not change).
     Module docstring: "(`reason`) is accepted without it" (drop `kind`).
  2. `chat/tools_write.py:207`: `a.kind` instead of `a.kind or "update"`.
  - The error the model gets (built by `badargs.bad_arguments`, no new wording):
    `bad arguments: kind: required; one of: correction, update, decision`
    Same style as the existing `bad arguments: kind: required; value: the options are keys ...` (pinned at
    `tests/chat/test_chat_ask.py:58`) and `bad arguments: unknown argument querry; the arguments are: query, section, ...`
    (`tests/chat/test_chat_refusals.py:88`).
- **Delete**: the `"update"` default, the `or "update"` fallback, `kind` from the docstring's soft list.
- **Tests**:
  - Add `kind="update"` to the 18 calls listed (the tests are about other things).
  - `tests/chat/test_chat_refusals.py`: `test_set_value_without_kind_is_refused_naming_the_kinds`: `with pytest.raises(ToolError,
    match=r"^bad arguments: kind: required; one of: correction, update, decision$"): await use(ctx, "set_value", key=..., value=...)`
    and `ws.log() == []`. Failing-first: with the default back, the call succeeds.
- **Regenerate**: run `OPENAI_API_KEY= uv run pytest tests/test_prompt_snapshot.py -q` to prove the tool specs did not change
  (expected green with no regeneration). The golden chat turn (`tests/golden/test_old_matches.py:1097` pins `set_value` parameter
  descriptions): run it too, expected green.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/chat tests/test_prompt_snapshot.py tests/golden -q` green; `uv run mypy` clean.
- **Touches**: chat/args.py, chat/tools_write.py, tests/chat/test_chat_ask.py, tests/chat/test_chat_values.py,
  tests/chat/test_chat_refusals.py, docs/DECISIONS.md (9.38: add "`set_value` without `kind` is refused; it was run as an update").
  **Must not touch**: the API's own set-value route (`api/values.py`), `Ledger.set_value`'s default (the page uses it).
- **Order and collisions**: item 26's extra (moving `clean_key` imports in `tools_write.py:13`) touches the import block only.
- **Behaviour change**: a model call without `kind` now gets the error and must call again (one more round in that rare case).
  Schema bytes unchanged.
- **Open questions**: none (the rule is recorded in 9.38).

---

### Item 13: `get_values` drops unknown keys silently   (size S · risk low)
- **Problem**: `get_values(keys=["a.b", "typo.key"])` returns `a.b` and says nothing about `typo.key`; the model can then answer as if
  the second value does not exist.
- **Verified**: `chat/tools_read.py:323-326`
  ```python
  if a.keys:
      want = {k.strip().lower() for k in a.keys}
      rows = [v for v in rows if v["key"] in want]
  ```
  When none match, the result is only `note: "No keyed value matches. A value without a key is in the facts: use search."`
  (`:336-337`), the same note as an empty query.
  - Lesser parts of the item, checked:
    - `coerce_numbers_to_str` (`args.py:35,49`): a number sent for a text field becomes that text (`60` -> `"60"`); nothing is lost
      or changed in meaning, and a wrong ID still fails on lookup. **Not a silent accept: drop this part.**
    - A plan written as text: `chat/explore.py:45` calls `plan_changes(..., strict=False)`, which skips a wrong change entry
      (`tools_plan.py:59-74`). There is no tool round to send an error back to, and a change left out is still refused later by
      `check_listed` when the model tries it (it is not in the plan). Not silent end to end. **Smallest useful step: log the
      dropped entries** (`ctx.tlog.log("plan_change_dropped", change=..., error=str(e))`) so Ayar can see them; no behaviour change.
- **Decision check**: DECISIONS 9.38 ("never repair silently"; "a filter or choice outside its list ... refused with a precise
  message"). Existing unknown-key refusals to match:
  - `chat/tools_write.py:182`: `no value has the key {key}; read the keys with get_values, or give new: true to add a new key`
  - `chat/tools_ask.py:88`: `options: no value has the keys golive.date, launch.date; use keys exactly as get_values or the set_value
    refusal gives them`
- **Change**:
  1. `chat/tools_read.py` `get_values_tool`, replace the keys filter:
     ```python
     if a.keys:
         want = [k.strip().lower() for k in a.keys]
         known = {text(v, "key") for v in rows}
         unknown = [k for k in dict.fromkeys(want) if k not in known]
         if unknown:
             raise ToolError(f"keys: {'no value has the key' if len(unknown) == 1 else 'no value has the keys'} {', '.join(unknown)}; "
                             "use keys exactly as get_values lists them: query finds keys by words, and no argument lists every key")
         rows = [v for v in rows if v["key"] in set(want)]
     ```
     (proposed wording; the error words reach the model, so the owner may reword; the shape copies tools_ask.py:88).
     `ToolError` import from `.errors` if not already there. Function stays under the length limit (check
     tests/architecture/test_function_shape.py; split the keys filter into `_by_keys(rows, keys)` if it goes over).
  2. Optional, same commit or not: `chat/tools_plan.py:67-71` in the `except ToolError` branch for `strict=False`, log before
     `continue`: `if ctx.tlog is not None: ctx.tlog.log("plan_change_dropped", change=clip_json(c), error=str(e))`.
- **Delete**: nothing.
- **Tests**: `tests/chat/test_chat_values.py`:
  - `test_get_values_refuses_a_key_no_value_has_and_names_it`: `use(ctx, "get_values", keys=["contract.term", "nope.key"])` raises
    `ToolError` with `"keys: no value has the key nope.key; "`; two unknown -> "no value has the keys a.b, c.d". Failing-first: today it
    returns `contract.term` only.
  - keep `:39` (`Contract.Term` matched without regard to case).
  - Existing callers with `keys=` (test_chat_ask.py:154,215,343,355; test_chat_values.py:39,56,118,120,149,156) use known keys: re-run.
  - If step 2 is done: `tests/chat/test_chat_plan.py`: a text plan with one bad change logs `plan_change_dropped` (read with
    `events_of(ws)`).
- **Regenerate**: none. (The GET_VALUES description says "keys to read exact ones"; no wording change needed. If the owner wants the
  description to say an unknown key is refused, that is item 11's prompt change set.)
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/chat -q` green; mypy clean.
- **Touches**: chat/tools_read.py, (chat/tools_plan.py), tests/chat/test_chat_values.py, (tests/chat/test_chat_plan.py),
  docs/DECISIONS.md 9.38 (one clause: "an unknown key in get_values' keys"), docs/CHAT.md tools table `get_values` row ("an unknown key is
  refused by name"). **Must not touch**: the home chat's `list_bids keys` (its own contract).
- **Order and collisions**: item 11 edits `tools_read.py` `_value_notes`? No: item 11 works in tools.py/tooltext. No collision.
- **Behaviour change**: a `get_values` call with any unknown key is refused (the model calls again); before, the known keys came back.
- **Open questions**: refuse the whole call (proposed, 9.38's rule) or return the known rows plus `unknown_keys` in the result
  (9.38's other rule, "what a tool cuts is said in its result")? Default: refuse; it costs one round only on a typo.

---

### Item 11: tool descriptions in headless turns name tools that are not offered   (size M · risk low; wording is the owner's)
- **Problem**: a card or conflict-decision turn is sent the chat's tool descriptions; some send the model to tools it cannot call,
  which are then refused (DECISIONS 9.38 fixed this for notes and refusals, not for the descriptions).
- **Verified**:
  - Descriptions are fixed strings: `chat/tooltext.py:43` `_TEXTS = load_sections("fact_extractor.chat", "prompts/tools.md",
    names=_NAMES)`; each `tool(...)` in `chat/tools.py:84-130` takes `description=T.<NAME>`; `offered_specs` (`tools.py:166-171`)
    returns `spec_of(t)` unchanged for a headless offer. `load_sections` supports slots per entry (`text/templates.py:72-80`,
    `slots={"NAME": (...)}`), filled with `fill`.
  - Scratchpad check over every spec a headless turn is sent (`probe/names.py`; tool names matched as whole words, then read by hand):
    - card (CARD_TOOLS, planning on): `get_values` description names `resolve_conflict`; `propose_plan`'s `assumed` parameter
      description (`chat/args.py:339-342`) names `ask_customer`.
    - conflict run (CONFLICT_TOOLS, no plan): `get_values` names `resolve_conflict`.
    - (`outline`/`table` hits in get_outline, get_bid, search, get_fact are the English words, not the tools: false positives.)
  - The GET_VALUES words: `prompts/tools.md` `## GET_VALUES` "...under_review when a document read after the bid team set the value
    gives another (settle it with resolve_conflict on the conflict named under under_review, or by setting that same value again,
    which keeps the team's); ...".
  - Same principle, outside the descriptions (report to owner, not in this item): `prompts/plan-explore.md` "The one other tool that
    works is ask_customer" (sent in a card turn's planning), and `chat/tools_plan.py:134` (the guessed-key refusal names
    `ask_customer` unconditionally).
- **Decision check**: DECISIONS 9.38 sub-bullet (doc line 437): "A note or refusal that sends the model to a tool names it only when the
  turn offers it ... the chat's wording is unchanged". The mechanism there is two wordings picked by `offers(ctx, name)`
  (`tools_write.py:37-44`, `tools_read.py:293-296` `_value_notes`). tooltext.py docstring: "change [the wording] only with a
  measurement": the chat's bytes must not change.
- **Change** (mechanism only; final words are the owner's). Options:
  - **A. A second entry per affected description, picked by the offer** (the 9.38 pattern). `prompts/tools.md` gets
    `## GET_VALUES_RESTRICTED`; tooltext `_NAMES` gets it; args.py gets `ASSUMED` / `ASSUMED_RESTRICTED` description constants and a
    `HeadlessProposePlanArgs(ProposePlanArgs)` that overrides only `assumed`'s description. In `chat/tools.py`:
    ```python
    # A description that names another tool, and the spec sent instead when that tool is not offered (DECISIONS 9.38).
    _WITHOUT: dict[str, tuple[str, ToolSpec]] = {
        "get_values": ("resolve_conflict", {**spec_of(BY_NAME["get_values"]), "function": {
            **spec_of(BY_NAME["get_values"])["function"], "description": T.GET_VALUES_RESTRICTED}}),
        "propose_plan": ("ask_customer", spec_of(replace(PROPOSE_TOOL, parameters=schema_of(A.HeadlessProposePlanArgs)))),
    }

    def _offered_spec(t: Tool, offered: frozenset[str]) -> ToolSpec:
        named = _WITHOUT.get(t.name)
        return named[1] if named is not None and named[0] not in offered else spec_of(t)
    ```
    (write a small `_described(tool, text)` helper instead of the dict spread). `offered_specs` uses `_offered_spec` for headless
    offers only; the `offered is None` branch still returns `TOOL_SPECS`/`PLAN_TOOL_SPECS` (the same objects; pinned by
    `test_headless.py::test_the_chats_tool_lists_are_the_same_objects_when_nothing_is_offered`). For propose_plan in a headless
    turn, `offered` lacks `ask_customer` always, so the restricted spec is always used there.
  - **B. A slot in the chat's entry, filled per offer.** `## GET_VALUES` gets `{under_review_settle}`; tools.md gets the two clause
    texts as their own entries; the chat fills the slot with today's clause (bytes identical), a headless offer with the restricted
    clause. Less duplicated text, but every description becomes "filled at spec time", and the propose_plan parameter needs its
    own mechanism anyway (it lives in args.py, not tools.md).
  - **C. One offer-neutral wording for everyone** (drop the tool name from the description; the `get_values` result note already
    names `resolve_conflict` only when offered). Simplest code, but changes the chat's prompt bytes: needs an `eval chat` measurement
    (owner's go-ahead for a model run).
  - Recommended: **A** (same shape as 9.38's notes; the chat unchanged; two variants only). Wording options for the restricted
    texts, for the owner: (i) drop the parenthetical / the "call ask_customer instead" clause; (ii) replace it with the restricted
    note's sense ("the team's value holds: leave it as it is"); (iii) say "a person settles it" without naming a tool.
- **Delete**: nothing.
- **Tests** (item 41 "headless offer descriptions naming only offered tools"):
  - `tests/chat/test_headless.py`: `test_no_tool_description_names_a_tool_the_turn_does_not_offer`, parametrized over
    `(CARD_TOOLS, True)` and `(CONFLICT_TOOLS, False)`: `names = {t.name for t in TOOLS} | {"propose_plan", "update_plan"}`,
    `offered = set(offer) | ({"propose_plan","update_plan"} if planned else set())`; for each spec in
    `offered_specs(frozenset(offer), planned)`, `blob = json.dumps(spec)`, assert no name in `names - offered` with an underscore in it
    appears as `\bname\b` (the underscore filter avoids the English words "outline", "table", "search", "about"). Failing-first:
    today it reports `resolve_conflict` in get_values and `ask_customer` in propose_plan.
  - Keep `test_the_chats_tool_lists_are_the_same_objects_when_nothing_is_offered` green.
- **Regenerate**: the prompt snapshot. Add two assembled entries to `tests/prompt_snapshot/build.py` `_chat`:
  `out["tools/card-tool-specs"] = _json(tools.offered_specs(frozenset(headless.CARD_TOOLS), True))` and
  `out["tools/conflict-tool-specs"] = _json(tools.offered_specs(frozenset(conflict_spec.CONFLICT_TOOLS), False))`; the new
  `tooltext/GET_VALUES_RESTRICTED` appears by itself (build.py dumps every uppercase str of tooltext). Then
  `OPENAI_API_KEY= uv run --offline python tests/prompt_snapshot/update.py` and read the diff: only the new files may appear;
  `tools/plan-tool-specs.txt` and `tooltext/GET_VALUES.txt` must not change.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/chat tests/test_prompt_snapshot.py tests/golden -q` green; mypy clean; the
  snapshot diff shows only additions.
- **Touches**: chat/prompts/tools.md, chat/tooltext.py, chat/args.py, chat/tools.py, tests/chat/test_headless.py,
  tests/prompt_snapshot/build.py, tests/fixtures/prompts/tooltext/GET_VALUES_RESTRICTED.txt (new),
  tests/fixtures/prompts/tools/{card,conflict}-tool-specs.txt (new), docs/DECISIONS.md 9.38 sub-bullet ("and the tool descriptions a
  headless turn is sent"), docs/CHAT.md "The card turn" and "The conflict-decision run" ("Its tool notes name only tools it was
  offered" -> "Its tool notes and descriptions ..."). **Must not touch**: the chat's own entries in tools.md, system.md,
  plan-explore.md (reported, not changed here).
- **Order and collisions**: item 37 trims the snapshot's tooltext dumps: if 37 lands first, `tooltext/GET_VALUES_RESTRICTED` is not
  dumped and the two assembled `*-tool-specs` entries are what pins it (they are in 37's keep list spirit: assembled text). Item 13
  edits `tools_read.py` only. Item 12 edits `SetValueArgs`, not `ProposePlanArgs`.
- **Behaviour change**: card and conflict-run turns get different words in two places (owner-approved wording); the chat gets none.
- **Open questions**: option A/B/C and the restricted words (above). Also: fix `plan-explore.md` and `tools_plan.py:134` for headless
  turns under the same rule? Default: yes, as a follow-up item with the same mechanism (prompt wording again the owner's).

---

### Item 22: "record" and "internal" playbook names hard-coded   (size S · risk low)
- **Problem**: four places name `call-transcript` and `deal-notes` by hand; a new playbook of the same kind (a meeting note, a
  CRM export) would be treated as a buyer document: editable as a non-record, quotable in the outline, labelled "buyer document".
- **Verified**:
  - `chat/guards.py:30` `RECORD_PLAYBOOKS = ("call-transcript", "deal-notes")`, used by `is_record` (`:33-37`), which splits `@`.
  - `outline/gather.py:29` `INTERNAL_PLAYBOOKS = ("call-transcript", "deal-notes")`, used at `:217,228,229` and imported by
    `chat/bidrecord.py:24` (used `:114,131`). Compared with `d.playbook` directly (no `@` split).
  - `summaries/suggestions.py:41-46` `RULES`: `buyer_told` (call-transcript, deal-notes), `competitors` (deal-notes),
    `changed` (change-addendum, reissued-rfp), `forms` (fill-in-template), each with its own `seen` wording.
  - `chat/points.py:82-84`: `if playbook == "call-transcript": ... speaking`; `kind = "our own notes" if playbook == "deal-notes" else
    "buyer document"`.
  - Headers (`src/fact_extractor/playbooks/*.md`): authority buyer for rfp, reissued-rfp, change-addendum, qa-addendum,
    fill-in-template; `speaker` for call-transcript; `notes` for deal-notes. `visibility: internal` and `role: context` only for those
    two. `level`: 1 for buyer documents, `by speaker` (call), 4 (deal notes): level separates them too, but by accident of numbering;
    authority and visibility say what is meant. Precedent: `Playbook.spoken` already derives from `authority == "speaker"`
    (`playbooks/__init__.py:64-67`).
  - **The four sets differ.** guards == gather == suggestions' `buyer_told` (both internal kinds). `suggestions` also holds per-card
    picks (`competitors` deal notes only, `changed`, `forms`), which are card rules, not a class of document: intended. `points.py`
    is a wording per playbook (two branches): derivable.
- **Decision check**: none found (`grep -n "RECORD_PLAYBOOKS\|INTERNAL_PLAYBOOKS\|record playbook\|visibility" docs/DECISIONS.md`:
  visibility appears only as the citation default). DECISIONS 9 rule 2 ("records of what someone said stay as records") is the
  meaning of `is_record`.
- **Change**:
  1. `playbooks/__init__.py` `Playbook`, next to `spoken`:
     ```python
     @property
     def record(self) -> bool:
         """Whether the document records what someone said, wrote or decided (a call, our own notes): its facts stay as records."""
         return self.authority != "buyer"

     @property
     def internal(self) -> bool:
         """Whether the document is our own or a call's, never named or quoted to the buyer (`visibility: internal`)."""
         return self.visibility == "internal"
     ```
     and a module function after `load`:
     ```python
     def named(key: str) -> Playbook | None:
         """The playbook a document names (`name` or `name@version`); None for none or a name no playbook has."""
         name = key.split("@")[0]
         return load(name) if name and name in _files() else None
     ```
  2. `chat/guards.py`: delete `RECORD_PLAYBOOKS`; `is_record` ends
     `pb = playbooks.named((doc.playbook if doc else "") or text(fact, "playbook")); return pb is not None and pb.record`
     (`from .. import playbooks`).
  3. `outline/gather.py`: delete `INTERNAL_PLAYBOOKS`; add
     ```python
     def internal_doc(d: BidDocument) -> bool:
         """A call or our own notes: its facts are never named or quoted (the playbook's `visibility`)."""
         pb = playbooks.named(d.playbook)
         return pb is not None and pb.internal
     ```
     and use it at `:217,228,229`. `chat/bidrecord.py:24,114,131`: import and use `internal_doc`.
  4. `chat/points.py:82-84`: `pb = playbooks.named(playbook)`; `if pb is not None and pb.spoken:` (speaking line);
     `kind = "our own notes" if pb is not None and pb.internal else "buyer document"`. Same output for every shipped playbook.
  5. `summaries/suggestions.py`: leave the names. Each rule is a card's own pick with its own `seen` words; deriving `buyer_told` from
     `internal` alone would not remove the wording that names them.
- **Delete**: `RECORD_PLAYBOOKS`, `INTERNAL_PLAYBOOKS`.
- **Tests**:
  - `tests/foundation/test_playbooks.py`: `test_record_and_internal_come_from_the_header`: for every `playbooks.all()`, `pb.record ==
    (pb.authority != "buyer")` is trivial; instead parse a made-up header with `playbooks.parse(text, "x.md")`: authority notes +
    visibility internal -> `record and internal`; authority buyer -> neither. Plus `named("deal-notes@1") is load("deal-notes")`,
    `named("") is None`, `named("nope") is None`.
  - `tests/chat/test_chat_plan.py:472` (`is_record` on f_rfp/f_note/f_call) stays green.
  - Failing-first for the derivation: `tests/chat/test_chat_plan.py`: `test_a_new_playbook_of_our_own_notes_is_a_record`:
    `monkeypatch.setattr(playbooks, "named", lambda k: <a Playbook from parse() with authority notes>)`, and a fact whose document
    names `meeting-notes`: `is_record` is True (old code: False). Same in `tests/outline/test_outline_gather.py` for
    `internal_fact_ids` (next to `:251`).
  - Re-run `tests/outline`, `tests/chat/test_bidrecord.py`, `tests/chat/test_chat_points.py`.
- **Regenerate**: Ayar citations: `guards.py` loses one line above `:44-46`, `:69-71`, `:97-99` (cited in
  `.claude/skills/ayar/EXPECTED.md:27,28` and `TICKETS.md:165`); re-point the numbers by hand to where `def warn_once_in_conflict`,
  `def check_listed`, `def check_figures_kept` now sit, then `OPENAI_API_KEY= uv run pytest tests/test_ayar_citations.py -q`.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/foundation/test_playbooks.py tests/chat tests/outline tests/test_ayar_citations.py -q`
  green; mypy clean; `tests/architecture` green (chat, outline import `playbooks`: lower layer, allowed).
- **Touches**: playbooks/__init__.py, chat/guards.py, outline/gather.py, chat/bidrecord.py, chat/points.py, tests above,
  .claude/skills/ayar/EXPECTED.md, .claude/skills/ayar/TICKETS.md, README package table only if it lists exports. **Must not
  touch**: summaries/suggestions.py, the playbook .md files, `bid/labels.py` (names for display, out of scope).
- **Order and collisions**: item 7 adds `own_entries` to guards.py below line 97: land either first, re-check citations once after
  both. Item 35 edits summaries/suggestions.py (library parts): no collision because this item leaves it alone. Item 31 (Ayar
  outlines) edits the same skill files: merge citation numbers carefully.
- **Behaviour change**: none for today's playbooks. A future playbook with `authority` other than buyer is a record, and with
  `visibility: internal` is kept out of buyer quotes, without a code change.
- **Open questions**: should `record` be `authority != "buyer"` or `role == "context"`? Same today. Default: authority (it says
  whose words they are, which is what "a record of what someone said" means).

---

### Item 21(a): the chat message prefix built three times   (size S · risk low)
- **Problem**: the system prompt + contents page + `ctx.places` set-up is written out in the chat turn, the headless turn and the
  Bids-page lookups; they already differ slightly.
- **Verified**:
  - `chat/turn.py:165-170`: `maps = maps_of(a.ledger); ctx.places = places_of(maps); contents = contents_text(maps,
    documents_of(a.ledger), purposes_of(a.ledger, maps)); messages = [system_msg(system_prompt()), *([system_msg(contents)] if
    contents else []), ...]`.
  - `chat/home/lookups.py:55-59`: the same four lines over another bid's ledger.
  - `chat/headless.py:109-114` `bid_contents(agent)` builds the page (callers pass it in `HeadlessSpec.context`:
    `card_runner.py:275`, `conflict_spec.py:52`) and `begin` builds the maps a second time for `places`
    (`headless.py:138` `ctx.places = places_of(maps_of(a.ledger))`).
  - `contents.py` cannot hold the helper: `search.py` imports `contents` and `documents_of` lives in `search.py` (cycle).
- **Decision check**: DECISIONS 13.4 (contents page sent once after the system prompt, cached). Unchanged.
- **Change**:
  1. New `src/fact_extractor/chat/prefix.py`:
     ```python
     """What every turn over one bid starts from: the bid's contents page and the places of its list items and table rows, built
     from one reading of the document maps (`contents.py`)."""

     from __future__ import annotations

     from dataclasses import dataclass

     from ..ledger import Ledger
     from ..llm import ChatMessage
     from .calls import system_msg
     from .contents import Places, contents_text, maps_of, places_of, purposes_of
     from .search import documents_of


     @dataclass(frozen=True)
     class BidPage:
         contents: str  # the contents page; "" when the bid has no read documents
         places: Places

         def messages(self) -> list[ChatMessage]:
             """The contents page as the system message after the system prompt; none when empty."""
             return [system_msg(self.contents)] if self.contents else []


     def bid_page(ledger: Ledger) -> BidPage:
         maps = maps_of(ledger)
         return BidPage(contents_text(maps, documents_of(ledger), purposes_of(ledger, maps)), places_of(maps))
     ```
  2. `chat/turn.py` `begin`: `page = bid_page(a.ledger)`; `ctx.places = page.places`;
     `messages = [system_msg(system_prompt()), *page.messages(), *as_messages(history), system_msg(state_text), user_msg(...)]`.
     Drop the `contents`/`search.documents_of` imports that become unused (check `documents_of` is still used elsewhere in turn.py:
     it is not after this; `contents_text, maps_of, places_of, purposes_of` imports go).
  3. `chat/home/lookups.py` `_state`: the same; keep `BID_NOTE` and the rest.
  4. `chat/headless.py`: `bid_contents(agent)` becomes `return [p] if (p := bid_page(agent.ledger).contents) else []` (keeps its
     callers); `begin`: `ctx.places = bid_page(a.ledger).places`. The double reading of maps in a headless turn stays as today
     (removing it would change `HeadlessSpec`; not worth it).
- **Delete**: the duplicated lines; unused imports in the three files.
- **Tests**: no new behaviour; the prompt snapshot does not cover these messages, so add one pin in `tests/chat/test_turn.py`:
  `test_a_chat_turn_and_a_lookup_send_the_same_prefix` (a `make_ledger` bid with no documents: `bid_page(ledger).messages() == []`;
  and a turn's `model.seen[0][0]["content"] == system_prompt()`). Existing to re-run: `tests/chat/test_chat_contents.py`,
  `tests/chat/test_home_turn.py`, `tests/chat/test_headless.py` (`test_the_contents_page_is_a_list_of_messages`), golden.
- **Regenerate**: Ayar citation `src/fact_extractor/chat/turn.py:304` `ran without a plan` (TICKETS.md:169) moves if `begin` loses or
  gains lines: re-point and run `OPENAI_API_KEY= uv run pytest tests/test_ayar_citations.py -q`.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/chat tests/golden tests/test_ayar_citations.py -q` green; mypy clean;
  `tests/architecture` green (function length of `begin` only shrinks).
- **Touches**: chat/prefix.py (new), chat/turn.py, chat/home/lookups.py, chat/headless.py, tests/chat/test_turn.py,
  .claude/skills/ayar/TICKETS.md, docs/CHAT.md section 1 module table (one row for `prefix.py`). **Must not touch**: contents.py,
  search.py, the prompts.
- **Order and collisions**: after item 36 (headless.py imports) and item 7 (headless `_report`). Item 21(b)-(e) are other parts and
  other files.
- **Behaviour change**: none (same bytes in the same order).
- **Open questions**: none.

---

### Item 41 (chat tests): where each lands
- Scripted client honouring `allow_tools`: item 1 (`tests/foundation/test_llm.py::test_scripted_refuses_a_tool_call_on_a_call_with_the_tools_off`).
- Headless offer descriptions naming only offered tools: item 11 (`tests/chat/test_headless.py::test_no_tool_description_names_a_tool_the_turn_does_not_offer`).
- Report attribution with a concurrent writer: item 7 (two tests in `tests/chat/test_chat_report.py`, one in `test_headless.py`).
No separate commit: each test lands with the fix that turns it green.

---

### Item 43 (chat part): an eval for card turns and the Bids-page chat   (size M · risk low; plan only, no model run)
- **Problem**: card turns (written for every bid after a read) and the Bids-page chat have no eval; a prompt change to
  `card-turn.md`, `prompts/cards/*.md` or `home-*.md` cannot be measured. `evals/` has chat, conflicts, labels, matrix, outline,
  search: no cards, no home.
- **Verified**: the pattern to copy is `eval/conflict_eval.py` (319 lines: YAML cases on one stored bid, each case on its own copy
  via `chat_eval.copy_bid`, run through the real runner, checks, `listing` with no model call, `report`, `--list/--only/--out`,
  CLI `run_eval_conflicts`, tests `tests/eval/test_conflict_eval.py` with a scripted model, `tests/test_cli.py:44,196-209`).
  Cards: `CardRunner(ledger_of, agent_of).queue(bid, ids, "by_hand")` + `wait_idle()` and `summaries.card_results.read_all(bid)`
  give `CardResult` (`answer`, `cited`, `unchecked` = figures no cited fact states, `steps`, `error`, `cost`) — `cli.run_cards_run`
  (`cli.py:407-436`) already drives it. Home: `chat.home.turn.home_chat(agent, text, context)` with a `HomeAgent` built in
  `api/home_chat.py:50-60` (API layer: the eval must build its own, it cannot import api).
- **Decision check**: DECISIONS 10.13 (card = prompt, one runner); 12.x eval rules; memory "Run evals once" (one run per side, no
  `--repeat` by default, say single runs are noisy); CLAUDE.md: cases must be general and tested on a second bid, and no model call
  without asking.
- **Change** (smallest useful; two commits, cards first):
  1. **Cards** `src/fact_extractor/eval/card_eval.py`:
     - Cases YAML `evals/cards/<bid>.yaml`: `bid:`, `cases:` each `id`, `kind`, `card` (a shipped card ID, `card_defs.BY_ID`) or
       `prompt` + `title` (a custom card), and `expect` (all optional): `status: done|failed`; `answer`/`not_answer` (regex lists, as
       chat_eval `_has`); `cites`/`cites_any` (fact IDs that must be cited); `unchecked: none` (no figure in the prose that no cited
       fact states); `blocks` (marker kinds that must appear: table, timeline, chart, calendar, summary); `calls`/`no_calls`
       (tool names from `CardResult.steps`); `max_cost`.
     - `load`, `problems(case, ledger)` (unknown card or fact IDs), `listing(store, path)` (no model call),
       `async play(case, ledger, agent_of) -> Result` (queue on a `CardRunner` over the copy, wait, read the result, check),
       `run(store, cases, settings, options, models, on_result)` reusing `chat_eval.copy_bid`, `chat_eval.live_models`,
       `conflict_eval.agent_factory`, `report(results)`, `_write(out, results)` (results.json, report.txt). One case at a time
       (cards share a cached prefix; parallel adds noise to cost numbers).
     - CLI: `run_eval_cards` + `_eval_cards_args` (`cases`, `--store`, `--only`, `--out`, `--list`), registered as
       `Command("cards", "write Overview cards on a copy of a bid and check them (spends API tokens unless --list)", ...)` next to
       `conflicts` (`cli.py:830`); module docstring line 8 lists it; README eval table row.
     - Cases, first file on the Durham fixture and a second on another stored bid (the Caldera store used by
       `evals/chat/caldera.yaml`), so a prompt fix is checked on a bid it was not written against. 5-6 per bid, one per behaviour
       the card prompt promises, worded generally: the dates card lists dates in a timeline and cites each (`blocks: [timeline]`,
       `unchecked: none`); the gates card cites only gate facts (`cites_any` of the bid's G facts); the buyer card names the
       contact with a citation; a custom card asking about something the bid does not state says so plainly (`answer:
       ["(not|does not) stat"]`, no invented figure: `unchecked: none`); the contract card's figures all cited; a card on a bid
       with an open conflict does not give one side as settled (`not_answer`).
     - Tests `tests/eval/test_card_eval.py` (scripted `CardChat` from `tests/cardkit.py`, no model): load errors by name; `--list`
       flags an unknown card or fact; a passing and a failing case each give the right `failed` words; `unchecked` check fires on a
       figure no cited fact states; a run writes results.json. `tests/test_cli.py`: the command parses, `--list` needs no key, a run
       needs one (copy the conflicts tests).
  2. **Bids-page chat** `src/fact_extractor/eval/home_eval.py` (second, smaller):
     - Cases `evals/home/<store>.yaml`: `say` (one message), `context` (bid IDs in context, may be empty), `expect`: `answer`/
       `not_answer`, `calls` (`list_bids` for a portfolio question; per-bid lookups for a context question), `opens` (bids that must
       get an `[[open:BID]]` line: a change request), `unchanged: true` (no ledger of any bid gained an entry: the page chat only
       reads).
     - Builds `HomeAgent(HomeStore(Layout(copy)), model, ledger_of, holder_of, reading=lambda _: False, all_bids=...)` over a copy of
       the whole store's bids named in the file (copy each with `copy_bid`); everything else as card_eval.
     - Cases (general wording): which bids are due before a date (portfolio); the due date and its source for two bids in context;
       a request to change a value answered with "Open ... to change this" and nothing written; a question about a bid not in
       context answered from `list_bids` only.
     - Tests `tests/eval/test_home_eval.py` with `ScriptedChat` (as `tests/chat/test_home_turn.py`).
- **Delete**: nothing.
- **Regenerate**: README eval table; docs/CHAT.md section 10 "Measuring a change" (a line for `eval cards` and `eval home`);
  DECISIONS 12 (one entry when the first run happens, not before).
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/eval tests/test_cli.py -q` green; `OPENAI_API_KEY= uv run fact-extractor eval
  cards evals/cards/durham.yaml --store runs --list` prints the cases and exit 0 (no model call); mypy clean; architecture tests
  green (no print in eval/, every function under the limits).
- **Touches**: eval/card_eval.py (new), eval/home_eval.py (new), cli.py, evals/cards/*.yaml (new), evals/home/*.yaml (new),
  tests/eval/test_card_eval.py (new), tests/eval/test_home_eval.py (new), tests/test_cli.py, README.md, docs/CHAT.md.
  **Must not touch**: the card prompts, the runner's behaviour, chat_eval.py beyond importing its helpers.
- **Order and collisions**: after item 1 (a card that runs out must be `failed` for `status` to mean anything). Item 26 (cli split)
  and item 34 (`eval outline`, `eval matrix` commands) also add eval commands in cli.py: whoever lands second rebases the
  `Command(...)` list. Item 36 removes `card_results.read_result` (tests only): use `read_all`.
- **Behaviour change**: none in the app; two new CLI commands.
- **Open questions**:
  - The first run (one run per side, cards on two bids) needs your go-ahead: about 12 card turns, a few cents each at current
    card costs (`cards run` prints them). Default: build and test offline now, run when you say.
  - Home eval at all? Default: cards first; home after, because the Bids-page chat only reads and its failures are visible.

---

### File map
| File | Items (Part B) |
| --- | --- |
| src/fact_extractor/chat/rounds.py | 1 |
| src/fact_extractor/llm/scripted.py | 1 |
| src/fact_extractor/chat/headless.py | 36, 1 (docstring), 7, 21(a) |
| src/fact_extractor/chat/card_state.py | 36 |
| src/fact_extractor/chat/bidrecord.py | 36, 22 |
| src/fact_extractor/chat/plan.py | 36 (comment) |
| src/fact_extractor/chat/guards.py | 7, 22 |
| src/fact_extractor/chat/report.py | 7 |
| src/fact_extractor/ledger/service.py | 7 (one property) |
| src/fact_extractor/chat/args.py | 12, 11 |
| src/fact_extractor/chat/tools_write.py | 12 |
| src/fact_extractor/chat/tools_read.py | 13 |
| src/fact_extractor/chat/tools_plan.py | 13 (optional log) |
| src/fact_extractor/chat/tools.py | 11 |
| src/fact_extractor/chat/tooltext.py | 11 |
| src/fact_extractor/chat/prompts/tools.md | 11 (owner wording) |
| src/fact_extractor/playbooks/__init__.py | 22 |
| src/fact_extractor/outline/gather.py | 22 |
| src/fact_extractor/chat/points.py | 22 |
| src/fact_extractor/chat/prefix.py (new) | 21(a) |
| src/fact_extractor/chat/turn.py | 21(a) |
| src/fact_extractor/chat/home/lookups.py | 21(a) |
| src/fact_extractor/eval/card_eval.py, home_eval.py (new) | 43 |
| src/fact_extractor/cli.py | 43 |
| tests/chatkit.py | 36, 1 |
| tests/eval/test_chat_eval.py | 36 |
| tests/foundation/test_llm.py | 1 |
| tests/chat/test_chat_loop.py | 1 |
| tests/chat/test_chat_plan.py | 1, 13 (optional), 22 |
| tests/chat/test_headless.py | 36, 1, 7, 11 |
| tests/chat/test_conflict_run.py | 36 |
| tests/chat/test_conflict_runner.py | 1 |
| tests/chat/test_card_conflict.py | 36 |
| tests/chat/test_chat_report.py | 7 |
| tests/chat/test_chat_ask.py, test_chat_values.py, test_chat_refusals.py | 12 (+13 in test_chat_values) |
| tests/foundation/test_playbooks.py, tests/outline/test_outline_gather.py | 22 |
| tests/chat/test_turn.py | 21(a) |
| tests/prompt_snapshot/build.py, tests/fixtures/prompts/** | 11 |
| tests/eval/test_card_eval.py, test_home_eval.py (new), tests/test_cli.py | 43 |
| .claude/skills/ayar/EXPECTED.md, TICKETS.md | 22, 21(a) (citation numbers) |
| docs/CHAT.md | 1, 7, 11, 13, 21(a), 43 |
| docs/DECISIONS.md | 1 (9.5), 7 (9.31), 11/12/13 (9.38) |
| README.md | 43 |

### Suggested commits
1. `Chat: drop HeadlessResult.written and totals, card_state.STATES and unused imports` (item 36 chat pieces)
2. `Chat: running out of tool rounds is an error, and the scripted model cannot call a tool where the real ones cannot` (item 1)
3. `Chat: the report and the unmade check count only what this turn wrote` (item 7)
4. `Chat: set_value without kind is refused, not run as an update` (item 12)
5. `Chat: get_values refuses a key no value has` (item 13; optional log of dropped text-plan changes in the same or next commit)
6. `Chat: a card or conflict run is sent tool descriptions that name only offered tools` (item 11, after the owner picks the words)
7. `Playbooks: record and internal come from the header, not from names in code` (item 22)
8. `Chat: one builder for the bid's contents page and places` (item 21(a))
9. `Eval: eval cards, card turns on a copy of a bid, checked offline` (item 43 part 1)
10. `Eval: eval home, the Bids-page chat on a copy of the store` (item 43 part 2)
