## Part G: which cards a newly added fact should update

Added 2026-12-09 at the owner's request, to land with stage 2 (after step 2.13). Written by the main session against
commit `920164c`; find code by the quoted text or name, not by line number.

### Item G1: a decision call picks the cards to write again after the team adds a fact   (size M · risk med)

- **Problem**: a card is written again only when a fact it cites changed (`summaries/answer_hash.py`, `chat/card_state.freshness`).
  A fact the team adds (the page's "Add a fact", or the chat's add tool) is cited by no card, so no card goes stale: the
  Overview keeps an answer that the new fact should have changed, with nothing to say so. (A newly read document is the
  other case: it changes `document_marks`, every card goes stale, and that is not touched here.)
- **Verified** (main session, 2026-12-09):
  - `CardRunner.notify_change` (`chat/card_runner.py`) starts a timer; `_quiet` calls `stale_cards` and queues what is stale,
    grouped by `Freshness.reason`. Nothing else is looked at.
  - `Ledger.add` (`ledger/service.py`) writes one `add` entry (`entries.make("add", source, fact_id="u_…", …)`, with `"at"`);
    the fact has `"origin": "user"` in the state (`ledger/replay.py`).
  - The Decisions client already answers one request with several yes/no questions: `DecisionsClient.predicates(inputs,
    questions) -> Predicted` (`llm/decisions.py`); `bid/pairs.py` `ask` is the pattern to copy (instructions loaded from a
    prompt file with `text.templates.load`, one predicate per item, the `DecisionCall` kept).
  - `card_results.REASONS` lists the reasons a card is written for; `CardResult.__post_init__` and `from_json` refuse any other.
- **Decision check**: DECISIONS 10.13 (the card runner; debounced rewrite once the bid is quiet), 10.15 (no card is written by
  a read itself), 9.54 (`notify_change` never queues a card twice), 15.6 (a failed check never breaks the run). None forbids
  this. It is new behaviour: add a dated entry in section 10 (next free number), saying what is asked, the threshold, that the
  threshold is unmeasured, and where the answers are kept.
- **Change**:
  1. New prompt file `src/fact_extractor/chat/prompts/card-new-facts.md`, slots `title` and `prompt`. DRAFT WORDING, awaiting the
     owner's review (say so in the DECISIONS entry and in the commit message; do not polish it further):
     ```
     A card on a bid's overview answers the request below from the facts of the bid. The input lists facts that were
     added to the bid after the card's answer was written.

     This holds when at least one of the new facts belongs in the card's answer: it states something the request asks
     for, or it changes, limits or contradicts what an answer to the request would say. It does not hold when the new
     facts are about other matters than the request.

     Card: {title}
     Request: {prompt}
     ```
     No word from any test bid. Check how `load` treats the file's final newline and write the file to match its siblings.
  2. New module `src/fact_extractor/chat/card_new_facts.py` (no FastAPI import; chat layer). Contents:
     ```python
     """Which cards a fact the team added should be written again for.

     A card goes stale only when a fact it cites changes, so a fact added after its answer was written reaches no card.
     Once the bid is quiet the card runner asks the Decisions API one question per written card: does any of the new
     facts belong in this card's answer? A card at or above `REWRITE_AT` is queued for the reason `facts_added`. Every
     request is kept, one line each, in `cards/_new_facts.jsonl` under the bid's folder (the facts asked about, each
     card's probability, the cards queued, the call, or the error): a pair of card and fact that was answered is not
     asked again; a failed request records no answer, so it is asked again the next time the bid changes.

     `REWRITE_AT` is unmeasured. It is low on purpose: a card written again for nothing costs one card run, a card left
     out stays wrong with nothing on the page to say so.
     """
     REWRITE_AT: Final = 0.3
     LOG: Final = "cards/_new_facts.jsonl"   # a card ID starts with a letter (card_results.CARD_ID), so no card's log has this name
     INSTRUCTIONS = load("fact_extractor.chat", "prompts/card-new-facts.md", slots=("title", "prompt"))

     def added_facts(ledger: Ledger) -> dict[str, str]:
         """fact ID -> when it was added, for every fact the team added that is in force (not deleted, its `add` not undone)."""

     def waiting(card: CardDef, result: CardResult, added: Mapping[str, str], judged: Set[str]) -> list[str]:
         """The added facts this card's answer has not seen: added at or after the run started (`started_at`: a fact added
         during the run may have been missed), not cited by the answer, and not yet answered for this card."""

     def judged(bid: Bid) -> dict[str, set[str]]:
         """card ID -> the fact IDs already answered for it, from the log (lines with an error answer nothing)."""

     async def ask(client: DecisionsClient, facts: Sequence[Rec], cards: Sequence[CardDef]) -> Asked:
         """One Decisions request: the new facts as the input, one predicate per card."""

     def keep(bid: Bid, *, facts: Sequence[str], asked: Asked | None, queued: Sequence[str], error: str = "") -> None:
         """Append one line to the log."""
     ```
     Details the implementer settles by reading the code, keeping the stated behaviour:
     - `added_facts`: read the state's facts with `origin == "user"` that are not deleted, and take each one's time from its
       `add` entry in `ledger.log()` (`op == "add"`, `fact_id`). Check that the entry's `at` (`ledger.entries.now`) and
       `CardResult.started_at` (`bid.manifest.stamp`) are the same kind of string before comparing them as strings; if they
       are not, parse both with `datetime.fromisoformat` and compare times. Say in the report which it was.
     - `ask`: input is one string, one line per fact: `NEW FACT <fact_id> (<category name>): <text with whitespace collapsed>`
       (category name from `domain.categories.CATEGORIES`). Questions: `{card.id: fill(INSTRUCTIONS, title=card.title,
       prompt=card.prompt)}`. `Asked` holds `probabilities: dict[str, float]` (card ID -> probability) and `call: DecisionCall`,
       as in `bid/pairs.py`. A card the API did not answer is simply missing from `probabilities`.
     - Log line: `{"at": <now>, "facts": [...], "cards": {card_id: probability}, "queued": [...], "threshold": REWRITE_AT,
       "call": {"model", "seconds", "input_tokens", "output_tokens"}, "error": ""}`. Use `store.append_jsonl`; read with
       `store.read_jsonl(path, strict=False)`. Do not store the whole Decisions response (keep the line small); the four call
       fields are enough to cost it.
  3. `src/fact_extractor/summaries/card_results.py`: add `"facts_added"` to `REASONS`.
  4. `src/fact_extractor/chat/card_runner.py`:
     - `CardRunner.__init__` gains `decisions: DecisionsClient | None = None` (keyword), stored as `self.decisions`. None means
       the check is off and the runner behaves exactly as today.
     - `_BidState` gains `judging: asyncio.Task[None] | None = None`.
     - `_quiet`, after the stale cards are queued, calls `self._new_facts(st)`:
       ```python
       def _new_facts(self, st: _BidState) -> None:
           """Ask which written cards the team's new facts belong in; one request at a time for a bid."""
           if self.decisions is None or (st.judging is not None and not st.judging.done()):
               return
           todo = self.unseen_facts(st.bid)
           if todo:
               st.judging = asyncio.get_running_loop().create_task(self._judge(st, todo))
       ```
     - `unseen_facts(bid) -> dict[str, list[str]]`: card ID -> the fact IDs `card_new_facts.waiting` gives, for every card
       that runs, has a result whose `freshness(...)` state is `DONE`, and is neither queued nor running
       (`self.status(bid, id) is None`). A stale card is already being written again and will see the new facts: it is not
       asked about. Empty lists are left out.
     - `_judge(st, todo)`: group the cards by their set of unseen facts (usually one group); for each group one `ask`; queue
       the cards at or above `REWRITE_AT` with `self.queue(bid, ids, "facts_added")`; `keep(...)` the line. Any exception
       (a failed call, a bid deleted meanwhile) is caught, logged with `log.exception("card bid=%s: asking about new facts
       failed", ...)` and kept as an error line with no answers; nothing is queued. Never raises (DECISIONS 15.6).
     - Update the module docstring's paragraph on `notify_change` with one sentence on the new check.
     - Mind the function-shape limits (`tests/architecture/test_function_shape.py`: length, branches, parameters): split
       helpers into `card_new_facts.py` rather than growing the runner.
  5. `src/fact_extractor/api/services.py`: pass the Decisions client to the runner only when a key is set:
     `CardRunner(..., decisions=OpenAIDecisionsClient(settings.decisions_model) if settings.has_openai_key else None)`
     (read how `Services` builds the runner and the checker today and follow it; reuse the checker's client object if one
     is already built there). The CLI's runner (`cards run`) and `web/e2e/server.py` are not changed: with no client the
     check is off there.
  6. The web: grep `web/src` for `facts_changed` and `documents_changed`. Wherever a run's reason is put into words or
     typed as a union, add `facts_added` with wording in the same style (for example "new facts were added"). If the wire
     schema lists the reasons, regenerate `web/openapi.json` and `web/src/api.gen.ts`.
- **Delete**: nothing becomes dead.
- **Tests**: new `tests/chat/test_card_new_facts.py`, offline. Use the card kit the runner's tests use (`tests/cardkit.py`,
  `tests/chat/test_card_runner.py`: copy how they build a bid with cards, a `CardRunner` with a short `debounce`, and how
  they wait for the queue), and a scripted Decisions client (see how `tests/ledger/test_consistency.py` and
  `llm/scripted.py` script `predicates`; count its calls).
  - `test_a_fact_added_after_a_card_was_written_queues_the_cards_it_belongs_in`: two written cards; add a fact through
    `ledger.add`; script probabilities A 0.9, B 0.1; `notify_change`, wait: A is queued with reason `facts_added`, B is
    not; the log has one line with both probabilities, `queued == ["a"]`, the call's model and tokens.
  - `test_a_card_answered_no_is_not_asked_about_the_same_fact_again`: after the case above, `notify_change` again: the
    Decisions client was called once in all.
  - `test_a_second_new_fact_is_asked_about_alone`: add another fact later: the second request's input names only it.
  - `test_a_fact_the_answer_cites_or_that_was_there_before_it_was_written_is_not_asked_about`: no request.
  - `test_a_stale_card_is_written_again_for_its_changed_fact_and_is_not_asked_about`: edit a cited fact and add a fact:
    the card is queued once, reason `facts_changed`; the request (if any) does not list it.
  - `test_without_a_decisions_client_nothing_is_asked_and_nothing_queued`: today's behaviour.
  - `test_a_failed_request_queues_nothing_keeps_the_error_and_is_asked_again`: the client raises `CallFailed`; no card
    queued; an error line; the next `notify_change` asks again.
  - `test_an_undone_or_deleted_added_fact_is_not_asked_about`.
  - `test_the_instructions_name_the_card_and_its_request`: `fill(INSTRUCTIONS, title=…, prompt=…)` holds both.
  - Prompt snapshot: add the assembled instructions (filled for one made-up card) to `tests/prompt_snapshot/build.py`
    under a `cards/` name and run the snapshot update command (Part F item 37 names it). The raw file itself is not
    stored (step 0.6).
  - Failing-first: (a) make `_new_facts` return at once: the first test is red (nothing queued); (b) make `judged`
    return `{}`: the "not asked again" test is red (two calls).
- **Regenerate**: prompt snapshot (one new entry); `openapi.json`/`api.gen.ts` only if the reasons are in the schema;
  Ayar citations if `card_runner.py`, `card_results.py` or `services.py` lines that are cited shift.
- **Docs**: `docs/DECISIONS.md` section 10, new dated entry (what is asked, `REWRITE_AT = 0.3` unmeasured, the log file, the
  wording awaiting review, not asked for a newly read document); `docs/CHAT.md` card section, two sentences;
  `docs/AGENTS.md` ("every model call"): the new call, its prompt file, when it runs; `.claude/skills/ayar/EVIDENCE.md`: the
  log file and what a line holds; `docs/WEB_UI.md` only if the web shows the new reason.
- **Done means**: `OPENAI_API_KEY= ANTHROPIC_API_KEY= uv run pytest -q` green; `uv run mypy`; `uv run ruff check src tests scripts evals`;
  `tests/test_ayar_citations.py`; web typecheck, test and lint if step 6 changed the web.
- **Touches**: `chat/prompts/card-new-facts.md` (new), `chat/card_new_facts.py` (new), `chat/card_runner.py`,
  `summaries/card_results.py`, `api/services.py`, `tests/chat/test_card_new_facts.py` (new), `tests/prompt_snapshot/build.py`,
  `tests/fixtures/prompts/**` (one new file), the docs above, and the web files step 6 finds. **Must not touch**:
  `summaries/answer_hash.py`, `chat/card_state.py` (staleness itself is unchanged), `web/e2e/**`, `docs/todo.md`.
- **Order and collisions**: after step 2.13 (which changes how routes and the chat call `notify_change`, not the runner's
  `_quiet`). Before step 2.14 (which moves writes into threads; the runner still runs on the loop).
- **Behaviour change**: with a key set, after the team adds a fact and the bid has been quiet for the debounce time, one
  Decisions request is made and the cards it names are written again (reason `facts_added`). Each such card run is a
  model call. With no key nothing changes. The Java port gains one Decisions call and one log file.
- **Not built here** (say so in the DECISIONS entry): a note on the card for new facts it was answered "no" for (the wrong
  "no" stays invisible on the page; the log holds it); narrowing the "newly read document" case; an eval. No model was run:
  the threshold and the wording are untested on a real bid.
