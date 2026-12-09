## Part D: Web

Checked against commit e247145 on 2026-12-09. Nothing in the repo was changed. Throwaway checks ran in the scratchpad (`mockfix/`, `e2ehead/`, `noextras/`, `deadexports/`).

### How to run the web checks (applies to every item below)

`npm` and `npx` are not on the default PATH. `node` is (`/home/biswa/.local/bin/node`, a link into `/home/biswa/.local/node/bin`), and `npm`/`npx` live next to the real binary. Run every command from the repo root and put that folder first on PATH:

```
export PATH=/home/biswa/.local/node/bin:$PATH          # npm 11.20, node 26.13
npm --prefix web run typecheck                          # tsc --noEmit (src + vite.config.ts); after item 28 also mock and e2e
npm --prefix web run test                               # vitest run: 40 files, 379 tests, about 1 s today
npm --prefix web run lint                               # node scripts/lint.mjs: ESLint 9 + TS 5 from /tmp/fact-extractor-lint (already installed, about 8 s); covers src, e2e, playwright.config.ts
npm --prefix web run build                              # vite build into src/fact_extractor/api/static (not tracked)
npm --prefix web run e2e -- e2e/<spec>.ts ...           # Playwright on port 8797; build first
npm --prefix web run gen:types                          # after a server wire change: writes web/openapi.json, then src/api.gen.ts (npm exec downloads openapi-typescript 7.13.0 unless it is cached)
```

If PATH can't be changed, these direct calls do the same: `web/node_modules/.bin/tsc --noEmit -p web/tsconfig.json`, `node web/node_modules/vitest/vitest.mjs run --root web`, and `node web/scripts/lint.mjs`. lint.mjs only calls `npm` the first time, when `/tmp/fact-extractor-lint` is missing.

Today `typecheck`, `test` and `lint` all pass on main. The 4 untracked e2e specs also pass lint.

---

### Item 28: type-check the mock and the e2e specs   (S · risk low)
- **Problem**: `npm run typecheck` only covers `web/src` and `vite.config.ts`. The mock (`web/mock`) has 4 type errors nobody sees, and the Playwright specs are never type-checked. A broken helper signature only shows up when Playwright runs.
- **Verified**:
  - `web/tsconfig.json:16`: `"include": ["src", "vite.config.ts"]`.
  - `web/mock/tsconfig.json` already exists (`extends ../tsconfig.json`, `include: [".", "../src/api.gen.ts"]`), but nothing runs it.
  - Reproduced with `web/node_modules/.bin/tsc --noEmit -p web/mock/tsconfig.json`: 4 errors, all in `mock/assistant/bids.ts`, at 23:3, 24:3, 25:3 and 37:7. Cause: `BidSummary` (api.gen.ts:1396) now has `pinned`, `state` and `status_line`, which are required in the generated type because they have server defaults. The two hand-written rows (`caldera`, `northgate`, lines 24-25) and the generated rows (lines 37-40) lack them. The error at 23:3 is the same array literal failing as a whole.
  - The fix below was applied to a scratch copy (`mockfix/`) and `tsc -p mock/tsconfig.json` passed.
  - A scratch tsconfig over `web/e2e` (built with `git archive HEAD`, so committed files only, in `e2ehead/`) passed with 0 errors on all 21 committed specs.
  - The same config over the working tree gives 5 errors, all in the untracked `e2e/home-chat.spec.ts`, at 53:21, 82:22, 97:15, 106:22 and 112:21. Each is TS2740, "Type 'Page' is missing ... from type 'Locator'". Cause: line 19 is `const chips = (where: Locator) => ...`, but `chips(page)` is called with a `Page`.
- **Decision check**: none found (`grep -n -i "tsconfig\|typecheck" docs/DECISIONS.md`: no hits).
- **Change**:
  1. `web/mock/assistant/bids.ts`:
     - Lines 24-25: add `pinned: false, state: 'ready', status_line: ''` to the `caldera` and `northgate` objects.
     - Line 39 (the `generated` map): add `state: 'ready', status_line: ''` (it already sets `pinned: false`).
     - The mock never reads `state` or `status_line` (`grep -rn "status_line" web/mock`: none), so these values are only there to satisfy the type.
  2. New file `web/e2e/tsconfig.json`:
     ```json
     {
       "extends": "../tsconfig.json",
       "compilerOptions": { "lib": ["ES2022", "DOM"], "types": ["node"] },
       "include": [".", "../playwright.config.ts"]
     }
     ```
     `types` overrides the base `["vite/client", "node"]` because specs have no Vite globals.
  3. `web/package.json` scripts: `"typecheck": "tsc --noEmit && tsc --noEmit -p mock && tsc --noEmit -p e2e"`.
  4. **Untracked specs must not fail our typecheck.** Two parts:
     - (a) The implementer verifies on committed files plus their own change only: run `npm --prefix web run typecheck 2>&1 | grep -v -E '^e2e/(home-chat|home|overview-agent|overview-chat)\.spec\.ts'` and require no output lines that start with a path. The 4 excluded files are exactly what `git status --porcelain web/e2e | grep '^??'` lists today. Re-list them at build time.
     - (b) Do not add an `exclude` list for those files to `e2e/tsconfig.json`: it would go stale the day they are committed.
     - Tell the owner that `home-chat.spec.ts` has 5 type errors, and that the other session should change line 19 to `const chips = (where: Page | Locator) => ...` before it commits. From that commit on, `npm run typecheck` is green in the main checkout.
- **Delete**: nothing.
- **Tests**: none new. The check is the typecheck itself. Failing-first: revert step 1 and `npm --prefix web run typecheck` fails with the 4 mock errors. Changing `helpers.ts`'s `removeBid` signature in a scratch copy makes the e2e project fail.
- **Regenerate**: none.
- **Done means**: `npm --prefix web run typecheck` shows no errors outside the 4 untracked specs (filter in step 4a). `npm --prefix web run lint` and `npm --prefix web run test` still pass.
- **Touches**: `web/mock/assistant/bids.ts`, `web/e2e/tsconfig.json` (new), `web/package.json`. **Must not touch**: `web/e2e/{helpers.ts,outline-live.spec.ts,server.py}` and the 4 untracked specs.
- **Order and collisions**: land first, so every later web item is checked against mock and e2e too.
  - Item 18 deletes `src/lib/categories.ts`, which `mock/factsView.ts:1` imports. Item 18 changes `fieldValue`, which `mock/pages/ChangesPage.tsx:3` imports. Once item 28 is in, those breaks show up in typecheck, which is the point.
  - Item 27 (CI, another part) should run the same `typecheck` script.
- **Behaviour change**: none.
- **Open questions for the owner**: none.

---

### Item 39: stale and rule-breaking e2e specs   (M · risk low)
- **Problem**:
  - `screenshots.spec.ts` posts to a removed route and changes Durham.
  - Two outline specs repeat each other's Download and question-click tests.
  - `chart-interaction.spec.ts` repeats two unit tests.
  - Several committed specs break the CLAUDE.md locator rules: unscoped `page.getByText`, `nth()`, `.first()`.
- **Verified**:
  - **`screenshots.spec.ts`**:
    - Line 91 posts to `/conflicts/{id}/resolve`. The only conflict POST routes today are `.../answer` (`api/conflicts.py:74`) and `.../reopen` (:97).
    - Line 92 changes a Durham value and nothing puts it back.
    - Line 13 creates `transit-hub-cctv` with no `removeBid`.
    - Line 9 skips the whole file unless `SCREENSHOTS=1`.
    - Nothing else uses it: `grep -rn SCREENSHOTS` over README, docs, package.json, scripts and start.sh finds only the spec itself and `docs/review-2026-12-02-todo.md:540` (E6, "fix it or delete it"). Its output folder `e2e/.scratch/screenshots` is git-ignored scratch. Only `docs/plan-f-items.md:385` mentions it, as "will break".
  - **Outline overlap**: the overlap is between `outline.spec.ts` and `outline-page.spec.ts`, not with `outline-live.spec.ts`. `grep -n "Download\|answerable\|outline_choice" outline-live.spec.ts` finds nothing, so the review's mention of outline-live is wrong. The overlapping pairs:
    - `outline.spec.ts:93` "an answerable outline shows each open question with a button for each option, and a click sends ..." is a subset of `outline.spec.ts:190` (same card, same click, same `sent` check at :214). Only its button-list assertion (:100) is unique.
    - `outline-page.spec.ts:445` repeats the `term` texts and accessible-description checks that `outline.spec.ts:190` makes on the same component (`OutlineQuestions`).
    - `outline-page.spec.ts:462` "Download is a link to the outline as a file" is one `href` check. It needs its own `makeOutline` and page load. `outline.spec.ts:154` downloads the file from the card and checks its content.
  - **`chart-interaction.spec.ts`**:
    - :107-120 (Gantt Today line). Its second half (clock moved out of range, reload, no Today) is what `chartView.test.ts:46` checks on `gantt().today`.
    - :122-150 (legend). Its last block (:145-149, the last series stays) is `chartView.test.ts:71` (`toggleSeries`).
  - **Rule breaks**: the full list in committed specs from `grep -n "\.first()\|\.nth(\|page\.getByText("`:
    - In the item: `intake.spec.ts` 13, 22, 33, 34, 40, 68, 71, 73; `outline-page.spec.ts` 128 (and 129, the same `nth(1)`); `outline.spec.ts` 34, 271 (and 213, the same pattern); `pages.spec.ts:126`.
    - Also found, not in the item: `bids.spec.ts` 14, 40; `outline-page.spec.ts` 277 (`.first()`), 392, 396, 426; `pages.spec.ts` 217, 220; `pictures.spec.ts` 36, 66; `timing.spec.ts` 25, 31.
- **Decision check**: DECISIONS 15.7 (the shared e2e server: "each test clears what it names before it makes it") applies. `screenshots.spec.ts` breaks it, which is one more reason to delete it. No decision keeps it.
- **Change**:
  1. **Delete `web/e2e/screenshots.spec.ts`.** Recommended over rewriting: nothing reads its images, it is skipped in every run, and a rewrite would need its own bid and data reset to follow 15.7. If the owner wants screenshots, the Playwright MCP on port 8798 (CLAUDE.md) takes them on demand.
  2. **Outline overlap.**
     - `outline.spec.ts`: delete the test at :93. Move its one unique assertion into the test at :190, right after `question` is defined (:204):
       ```ts
       await expect(question.getByRole('button')).toHaveText(['Its own part', 'Inside the cover letter', 'None of these']);
       ```
     - `outline-page.spec.ts`:
       - In the test at :445, drop the `term` assertion and the `toHaveAccessibleDescription` assertion (:452 and :454). Keep the buttons list, the "Answered questions" list, the click and the `sent` check. Those are what the page itself wires: its `answering` and the chat it opens.
       - Delete the test at :462 and move its check into the test at :50. Make the first line `const id = await makeOutline(request);`, then after the nav click add:
         ```ts
         await expect(pane(page).getByRole('link', { name: 'Download' })).toHaveAttribute('href', `/api/bids/${BID}/chat/outlines/${id}/outline.md`);
         ```
     - Nothing moves to unit tests: the outline wording helpers already have unit tests (`outlineView.test.ts`, `outlinePageView.test.ts`).
  3. **`chart-interaction.spec.ts`.**
     - Test at :107: delete :115-119 (second clock, reload, `toHaveCount(0)`). Retitle it to "a Gantt chart draws a Today line when today is inside its dates".
     - Test at :122: delete :145-149. Retitle it to "a chart with several series has a legend that hides and shows each; hiding the picked series closes its panel".
  4. **Rule breaks, the scoped locator for each line.** Three of these need a one-attribute app change (marked APP) so a scoped role locator exists:
     - `intake.spec.ts:13`: `await expect(page.getByRole('status', { name: 'Next step' })).toHaveText('Add a bid name and a customer to continue.');`
       - APP: in `intake/IntakeFooter.tsx:14`, add `aria-label="Next step"` to `<span role="status">`.
     - `intake.spec.ts:22`: `await expect(page.getByRole('status', { name: 'Next step' })).toHaveText('Confirm at least one document to continue.');`
     - `intake.spec.ts:33-34`: replace both lines with
       ```ts
       const estimate = page.getByRole('region', { name: 'Before you start' });
       await expect(estimate).toContainText('model calls');
       await expect(estimate).toContainText('estimated cost');
       ```
       The `<section aria-labelledby="cost-h">` at `ReviewStep.tsx:49` is already a named region.
     - `intake.spec.ts:40`: `await expect(page.getByRole('region', { name: 'The fact list is ready' })).toContainText(/\d+\s*facts/);`
       - APP: in `intake/RunStep.tsx:78`, give the finished `<section>` the name. Spectrum's `<Heading>` takes an `id`: give it `id={doneId}` (from `useId()`) and add `aria-labelledby={doneId}` to the section.
     - `intake.spec.ts:68`, `:71`, `:73`: `const speakers = page.getByRole('region', { name: 'Call speakers' });` (`SpeakersStep.tsx:86` already has `aria-labelledby="sp-h"`), then:
       - :68 `await expect(speakers).toContainText('2 people have no side yet.')`
       - :71 `... toContainText('All sides are set.')`
       - :73 `... toContainText('Speakers confirmed')`
     - `outline-page.spec.ts:128-129`:
       ```ts
       const second = answered.getByRole('listitem').filter({ hasText: 'Hold a current port security certificate' });
       await expect(second).toContainText('Pass/fail');
       await expect(second).toContainText('same as R5');
       ```
     - `outline.spec.ts:34`, `:213`, `:271`: `outline.getByRole('list', { name: 'Parts' }).getByRole('listitem')` (and `answered.getByRole('list', { name: 'Parts' })` at :213).
       - APP: in `chat/OutlineBlock.tsx:24`, add `aria-label="Parts"` to `<ol className={styles.parts}>`.
     - `pages.spec.ts:126`:
       ```ts
       const option = card.getByRole('list', { name: 'Answers' }).getByRole('listitem').filter({ has: page.getByRole('switch', { name: keep.label }) });
       await expect(option).toContainText(keep.effect);
       ```
       The `<ul aria-label="Answers">` is at `ConflictAsk.tsx:39`.
     - Lines found outside the item (same commit, same pattern):
       - `pages.spec.ts:217`: `await expect(page.getByRole('tabpanel', { name: 'Costs' })).toContainText('writing the cards')`
       - `pages.spec.ts:220`: `... getByRole('tabpanel', { name: 'Chat log' })).toContainText('The chat has not been used yet.')`
       - `outline-page.spec.ts:392/396/426`: `pane(page)` instead of `page` if the empty state is drawn in the pane. Check on an MCP server (port 8798) first, and use `page.getByRole('main')` otherwise.
       - `outline-page.spec.ts:277`, `bids.spec.ts:14/40`, `pictures.spec.ts:36/66`, `timing.spec.ts:25/31`: find the container with the MCP and scope to it. Leave a line as it is if the only fix is a new app label, and list it in the commit message.
- **Delete**: `web/e2e/screenshots.spec.ts`; the tests at `outline.spec.ts:93` and `outline-page.spec.ts:462` (merged); the lines named in steps 2 and 3. After item 40 archives `docs/review-2026-12-02-todo.md`, E6 goes with it; until then, tick E6 there.
- **Tests**: this item is the tests. Failing-first:
  - Remove `aria-label="Parts"` from `OutlineBlock.tsx` and `outline.spec.ts:34` fails.
  - Make `blockerOf` return '' and `intake.spec.ts:13` fails.
  - Rename the region heading "Call speakers" and the speakers assertions fail.
- **Regenerate**: none.
- **Done means**:
  - `npm --prefix web run build`.
  - Then once: `npm --prefix web run e2e -- e2e/intake.spec.ts e2e/outline.spec.ts e2e/outline-page.spec.ts e2e/pages.spec.ts e2e/chart-interaction.spec.ts`, all green.
  - Then, for the changed tests only, `--repeat-each=3` on the same files with `-g` set to the changed titles.
  - `npm --prefix web run lint` and `npm --prefix web run typecheck` (item 28) pass.
- **Touches**: `web/e2e/screenshots.spec.ts` (deleted), `web/e2e/{intake,outline,outline-page,pages,chart-interaction,bids,pictures,timing}.spec.ts`, `web/src/intake/IntakeFooter.tsx`, `web/src/intake/RunStep.tsx`, `web/src/chat/OutlineBlock.tsx`. **Must not touch**: `web/e2e/{helpers.ts,outline-live.spec.ts,server.py}` and the 4 untracked specs. If outline-live needs anything, do it after the other session commits.
- **Order and collisions**: after item 28. Independent of the rest.
- **Behaviour change**: three accessible names are added: footer status "Next step", region "The fact list is ready", list "Parts". Screen readers announce them. Nothing visible changes.
- **Open questions for the owner**: delete `screenshots.spec.ts` rather than rewrite it? Default: delete.

---

### Item 36 (web part, first step): dead components and helpers   (S · risk low)
- **Problem**: components, helpers and type aliases that nothing uses are still built, linted and read.
- **Verified** (found with the method in item 36b, then each one checked by grep):
  - `lib/outlineLive.ts:203` `beingFixed`: no reference anywhere, tests included.
  - `outline/Labels.tsx:34` `Pieces`: none.
  - `overview/OverviewCard.tsx:49` `MoreButton`: none. Its classes `.more` and `.more:hover` in `overview/OverviewCard.module.css:11-12` are used only by it.
  - `api/types.ts:8` `BidReading`, `:42` `OutlineRepair`: none.
  - `api/types.ts:9` `HomeMessage = S['HomeMessageView']`: shadowed. Every user imports `HomeMessage` from `api/homeChatQueries.ts:9` instead.
  - Used only by their own tests:
    - `lib/cardsView.ts:30` `foldCardEvents`: 4 uses in `cardsView.test.ts`.
    - `lib/cardsView.ts:99` `hasPrompt`: `cardsView.test.ts:94`.
    - `lib/outlinePageView.ts:49` `subsectionLine`: `outlinePageView.test.ts:82-83`.
    - `lib/valuesView.ts:61-71` `valueMark` and `ValueMark`: `valuesView.test.ts:62-65`.
- **Decision check**: none found (`grep -n "MoreButton\|foldCardEvents\|valueMark" docs/*.md`: none).
- **Change**: delete each item listed above.
  - `api/types.ts:9` `HomeMessage`: delete it now. Item 14 later moves the single definition back into `types.ts` as `S['HomeMessageView']`, deleting the one in `homeChatQueries.ts` (see item 14 step 4).
  - After deleting `Pieces`, `Labels.tsx` may no longer use `Fragment` or `Piece`: let `noUnusedLocals` say so and remove what it flags.
- **Delete**: the items above, and in tests:
  - `cardsView.test.ts`: replace `foldCardEvents(x, from)` with `x.reduce(applyCardEvent, from ?? {})`, and delete the `hasPrompt` expectation at :94.
  - `outlinePageView.test.ts`: delete :82-83 and rename the describe at :75 to `'mustShowLine'`.
  - `valuesView.test.ts`: delete the `valueMark` test lines :62-65 and the import.
- **Tests**: no new tests. The existing `cardsView.test.ts` tests that fold a run keep passing through `applyCardEvent`.
- **Regenerate**: none.
- **Done means**: `npm --prefix web run typecheck && npm --prefix web run test && npm --prefix web run lint` all pass.
- **Touches**: `web/src/lib/{outlineLive,cardsView,outlinePageView,valuesView}.ts`, their `.test.ts` files, `web/src/outline/Labels.tsx`, `web/src/overview/OverviewCard.tsx`, `web/src/overview/OverviewCard.module.css`, `web/src/api/types.ts`. **Must not touch**: e2e.
- **Order and collisions**: after item 28. It is independent of items 21d and 23. Item 14 edits `api/types.ts` (the HomeMessage line, see above).
- **Behaviour change**: none.
- **Open questions for the owner**: none.

---

### Item 21(d): one `openStream()` helper   (S · risk low)
- **Problem**: three stream openers repeat the same 15 lines: fetch, abort pass-through, "Cannot reach the server", the refusal message and the missing body. A fix to one does not reach the others.
- **Verified**:
  - `api/chatQueries.ts:22-37` (`streamChat`, POST), `api/cardQueries.ts:61-72` (`streamCards`, GET) and `api/homeChatQueries.ts:26-41` (`streamHomeChat`, POST) are line for line the same apart from method, path and body.
  - The "Cannot reach the server. Is it running?" message is also in `api/http.ts:25` (`send`).
- **Decision check**: none found (`grep -n -i "stream" docs/DECISIONS.md | grep -i web`: nothing about how the web opens streams).
- **Change**:
  1. In `web/src/api/http.ts`, add a constant and the helper, and use the constant in `send()` too:
     ```ts
     const UNREACHABLE = 'Cannot reach the server. Is it running?';

     /** Opens a server-sent event stream: a POST of `body` as JSON when there is one, a GET otherwise. A refusal throws `ApiError` with
      *  the server's own words; an abort is passed on as it is. Resolves with the body to read (`readEventStream`). */
     export async function openStream(path: string, signal: AbortSignal, body?: unknown): Promise<ReadableStream<Uint8Array>> {
       const headers: Record<string, string> = { Accept: 'text/event-stream' };
       const init: RequestInit = body === undefined ? { signal, headers }
         : { method: 'POST', signal, headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
       let res: Response;
       try {
         res = await fetch(`/api${path}`, init);
       } catch (e) {
         if (e instanceof DOMException && e.name === 'AbortError') throw e;
         throw new ApiError(UNREACHABLE, 0);
       }
       if (!res.ok) throw new ApiError(await messageOf(res), res.status);
       if (!res.body) throw new ApiError('The server sent no stream.', 0);
       return res.body;
     }
     ```
  2. Rewrite the three callers as one line each, keeping their signatures:
     - `streamChat`: `await readEventStream(await openStream(`/bids/${bid}/chat`, signal, { message, ...pick }), onEvent);`
     - `streamCards`: `await readEventStream<CardEvent>(await openStream(`/bids/${bid}/overview/stream`, signal), onEvent);`
     - `streamHomeChat`: `await readEventStream(await openStream('/chat', signal, { message, context }), onEvent);`
  3. Drop the imports these files no longer use: `ApiError` and `messageOf` in the three query files, wherever the compiler flags them.
- **Delete**: the three copied try/fetch blocks.
- **Tests**: new `web/src/api/http.test.ts` (node environment, no new dependency; stub `fetch` with `vi.stubGlobal('fetch', vi.fn(...))` and `vi.unstubAllGlobals()` in `afterEach`):
  - `'openStream posts the body as JSON and asks for an event stream'`: assert the URL is `/api/bids/b/chat`, method `POST`, the `Content-Type` and `Accept` headers, the `body` string, and that the signal is passed through.
  - `'a stream with no body to send is a GET with no Content-Type'`.
  - `'a refusal throws ApiError with the server\'s detail and status'`: a stub returning `new Response(JSON.stringify({ detail: 'a bid being read cannot be asked' }), { status: 409 })`; expect `ApiError` with that message and status 409.
  - `'an unreachable server throws the same words as getJson'`: `fetch` rejects with `TypeError`. Expect `ApiError(UNREACHABLE, 0)`, and that `getJson('/x')` with the same stub throws the same message.
  - `'an abort is passed on, not turned into ApiError'`: `fetch` rejects with `new DOMException('aborted', 'AbortError')`. Expect the rejection's `name` to be `'AbortError'`.
  - `'a response with no body throws'`: `new Response(null, { status: 200 })`.
  - Failing-first: drop the `AbortError` rethrow and the abort test fails. Send the body on GET too and the GET test fails.
- **Regenerate**: none.
- **Done means**: typecheck, test, lint pass. Then `npm --prefix web run build` and once `npm --prefix web run e2e -- e2e/chat-ask.spec.ts e2e/pages.spec.ts` (the chat stream and the Overview card stream).
- **Touches**: `web/src/api/{http,chatQueries,cardQueries,homeChatQueries}.ts`, `web/src/api/http.test.ts` (new). **Must not touch**: `lib/sse.ts` (unchanged).
- **Order and collisions**: before item 42, whose hook tests stub `fetch` and go through `openStream`. Item 14 also edits `homeChatQueries.ts` and `chatQueries.ts` (the `asChat`/`asHomeChat` casts). Different lines, but land 21d first so item 14's diff is small.
- **Behaviour change**: none.
- **Open questions for the owner**: none.

---

### Item 23: a chat turn reloads only what it changed   (S · risk med)
- **Problem**: every `changed` or `conflict` event mid-turn reloads all 7 kinds of bid data, then the turn's end reloads all 7 again. This happens even when the turn only made an outline (minutes long, many events) or changed the matrix.
  - The server already says what changed (`what`). The web ignores it. docs/WEB_UI.md:26 and DECISIONS 14.13 say "a write invalidates what it touched".
  - Honest size of the win: a fact change still reloads everything, because a fact shows on every page. The narrowing helps outline, matrix and Overview-layout tools, and `raise_conflict`.
- **Verified**:
  - **Server** (unchanged by this item). `chat/rounds.py:154-158`:
    ```py
    if run.changed:
        s.agent.holder.notify_change(s.agent.ledger)
        yield {"type": "changed", "what": [*BY_NAME[c.name].changes]}
    for cid in ctx.conflict_ids[before:]:
        yield {"type": "conflict", "conflict_id": cid}
    ```
    - `run.changed` is `bool(t.changes)` and is only true when the tool succeeded (`chat/tools.py:208-211`; a failure returns `False`).
    - Every tool's `changes` value is in `chat/tools.py:71-74`, used at :86-122:
      - `_FACTS = ("facts", "conflicts", "summaries")`: edit_fact, set_value, delete_fact, add_fact, restore_fact, resolve_conflict
      - `("conflicts",)`: raise_conflict only
      - `_OUTLINES = ("outlines",)`: outline, answer_outline, edit_outline
      - `_MATRIX = ("matrix",)`: place_matrix_rows, answer_matrix_rows, exclude_matrix_rows
      - `_OVERVIEW = ("overview", "widgets", "changes")`: change_overview
      - the rest (search, get_*, summarise, chart, calendar, table, ask_customer, the plan tools): none, so no event
    - Every chat tool run goes through this one path (`chat/toolrun.py:19` is the only `run_tool` caller).
    - Overview card turns are headless chat turns through the same rounds. Their events reach the web wrapped as `{type: 'event', event: {type: 'changed', what}}` (`lib/cardsView.ts:10-12`).
    - `conflict` events come from `tools_write.py:95` (a conflict raised by the check of an add or edit) and `:232` (raise_conflict). They always follow that tool's own `changed` event.
  - **Web**:
    - `lib/chatEvents.ts:60` types the event as `{ type: 'changed' }`, with no `what`.
    - `lib/chatStream.ts:61`: `changesData = (e) => e.type === 'changed' || e.type === 'conflict'`.
    - `chat/useChatStream.ts:30`: `if (changesData(e)) void changed(qc, bid);`, which means everything.
    - `chat/useChatStream.ts:40`: the turn's end reloads chat, outlines and `changed(qc, bid)` (everything) again.
    - `overview/useCardStream.ts:20`: `else if (e.event.type === 'changed') void changed(qc, bid);`
    - `api/changed.ts:6-16`: `Kind` and `EVERYTHING` (facts, conflicts, values, changes, overview, matrix, cards); `changed()` invalidates `['bid', bid, k]` for each, plus the overview layout and `keys.bids`.
  - What each page reads (from `api/queries.ts:8-41` and the server views):
    - Values (status from conflicts, value from set_value), Changes (ledger rows), Overview counts and Needs your answer (`OverviewView`, conflicts), and matrix rows (built from facts) all depend on facts.
    - The outline page and the outline card show `stale` and "Open conflicts" (WEB_UI.md:128, :294), so they depend on facts and conflicts too.
    - The matrix does not read conflicts (`grep -rln conflict src/fact_extractor/matrix/`: none).
    - Ledger `matrix` and `overview` entries show on the Changes page (`changesView.ts:56-57` op labels; `matrixQueries.ts:25` already invalidates changes after a matrix write).
- **Decision check**: DECISIONS 14.13 ("a write invalidates what it touched") is what this item implements. Nothing contradicts it.
- **Change**:
  1. `web/src/lib/chatEvents.ts:60`: `| { type: 'changed'; what?: string[] }`.
  2. `web/src/api/changed.ts`: add the outline kind, the mapping and `kindsOf`. `EVERYTHING` stays what it is, so the mutations that call `changed(qc, bid)` behave as today.
     ```ts
     import type { ChatEvent } from '../lib/chatEvents';

     export type Kind = 'facts' | 'conflicts' | 'values' | 'changes' | 'overview' | 'matrix' | 'cards' | 'outline';
     /** A change to a fact, a conflict, a value or the matrix can show in all of these (a card goes out of date). */
     export const EVERYTHING: readonly Kind[] = ['facts', 'conflicts', 'values', 'changes', 'overview', 'matrix', 'cards'];

     /** What each kind a chat tool names in its `changed` event (chat/tools.py: _FACTS, _OUTLINES, _MATRIX, _OVERVIEW) shows in. */
     const SHOWN_IN: Record<string, readonly Kind[]> = {
       facts: [...EVERYTHING, 'outline'],                                          // every page; the outline's `stale`
       conflicts: ['conflicts', 'facts', 'values', 'changes', 'overview', 'outline'], // marks, value status, the log, Needs your answer, the outline's open conflicts
       summaries: ['cards'],
       outlines: ['outline'],
       matrix: ['matrix', 'changes'],
       overview: ['overview'],
       widgets: ['cards'],
       changes: ['changes'],
     };

     /** The kinds of data a stream event changed: none for an event that changes nothing; everything for a `changed` event that names
      *  nothing or a kind this page does not know (an older or newer server), so a page is never left stale. */
     export function kindsOf(e: ChatEvent): readonly Kind[] {
       if (e.type === 'conflict') return SHOWN_IN.conflicts;
       if (e.type !== 'changed') return [];
       const what = e.what ?? [];
       if (!what.length || what.some((w) => !(w in SHOWN_IN))) return [...EVERYTHING, 'outline'];
       return [...new Set(what.flatMap((w) => SHOWN_IN[w]))];
     }
     ```
     `changed()` needs no change: `['bid', bid, 'outline']` is `keys.outlines(bid)`, so the new kind reaches it through the same loop.
  3. `web/src/chat/useChatStream.ts`: the per-event refresh uses `kindsOf`. The turn's end reloads chat and outlines as today (WEB_UI.md:294: "When a turn ends, the outline queries are refetched"). It reloads everything only when the turn failed, because a write whose event never arrived must still show:
     ```ts
     // in the onEvent callback, replacing `if (changesData(e)) void changed(qc, bid);`
     const kinds = kindsOf(e);
     if (kinds.length) void changed(qc, bid, kinds);
     // after setPending(null), replacing line 40
     await Promise.all([
       qc.invalidateQueries({ queryKey: keys.chat(bid) }),
       qc.invalidateQueries({ queryKey: keys.outlines(bid) }),
       ...(state.error ? [changed(qc, bid)] : []), // a failed turn may have written something it never named
     ]);
     ```
     `state.error` is set both by a thrown stream (the catch, network drop) and by a server `error` event (`applyEvent` 'error').
  4. `web/src/overview/useCardStream.ts:20`: `else { const kinds = kindsOf(e.event); if (kinds.length) void changed(qc, bid, kinds); }`.
  5. `docs/WEB_UI.md:285` (the `changed` row of the stream table), last column: "The page reloads what those kinds show (`api/changed.ts` `kindsOf`): a fact or conflict change every page, an outline change the outline, a matrix change the matrix and the change log; a `changed` with no or an unknown `what` reloads everything. The end of a turn reloads the chat and the outlines, and everything when the turn failed."
- **Cases where a too-narrow refresh would leave a page stale, and how the plan avoids each**:
  1. A `changed` event with no `what`, from an older server, a test fake or another caller. Handled: `kindsOf` returns everything plus the outline.
  2. A `what` value the web does not know, for example a new kind added on the server. Handled: same fallback, so it is never silently ignored.
  3. A write whose event never reached the page: the stream drops after the tool wrote, or `notify_change` raises between the write and the `yield`. Handled: the turn ends with `state.error`, and the end reloads everything.
  4. Derived views: Overview counts, Needs your answer, values' status, the outline's `stale` and its open-conflicts list, the matrix rows. Handled by the mapping: `facts` and `conflicts` reach all of them.
  5. The bids list (counts, open conflicts). Handled: `changed()` always invalidates `keys.bids`.
  6. Cards rewritten later by the debounced card runner. Not a chat-turn event, so unchanged. `useCardStream` reloads cards while the Overview is open, and the Overview refetches on mount.
  7. Left as today:
     - The bid header (`keys.bid(id)`, exactly `['bid', id]`) is not reached by `changed()` before or after this change. A due date changed by `set_value` does not refresh the header until navigation.
     - An aborted turn (bid switched, panel unmounted) refreshes nothing, as today.
- **Delete**:
  - `changesData` in `lib/chatStream.ts:60-61`, its import in `useChatStream.ts:7`, and its test lines `lib/chatStream.test.ts:55-57` (they move to `changed.test.ts`).
  - The turn end's unconditional second `changed(qc, bid)` (line 40).
- **Tests**: new `web/src/api/changed.test.ts` (node environment):
  - `'a fact change reloads every page and the outline'`: `kindsOf({ type: 'changed', what: ['facts', 'conflicts', 'summaries'] })` as a Set equals `{facts, conflicts, values, changes, overview, matrix, cards, outline}`.
  - `'an outline change reloads only the outline'`: `['outlines']` gives `['outline']`.
  - `'a matrix change reloads the matrix and the change log'`: `['matrix']` gives `['matrix', 'changes']`.
  - `'an Overview change reloads the Overview, its cards and the change log'`: `['overview', 'widgets', 'changes']`.
  - `'a raised conflict reloads what shows conflicts, never the matrix or the cards'`: `what: ['conflicts']`, and also `{ type: 'conflict', conflict_id: 'c1' }`.
  - `'a changed event that names nothing or a kind the page does not know reloads everything'`: `{ type: 'changed' }`, `what: []`, `what: ['documents']`.
  - `'an event that changes nothing reloads nothing'`: text, tool, done.
  - `'changed() invalidates each kind under the bid, the layout with the overview, and the bids list'`: a real `QueryClient` with `vi.spyOn(qc, 'invalidateQueries')`; `changed(qc, 'b', ['outline', 'overview'])` is called with `['bid', 'b', 'outline']`, `['bid', 'b', 'overview']`, `['bid', 'b', 'overview-layout']` and `['bids']`, and nothing for `facts`.
  - Failing-first: make `kindsOf` return everything for every `changed` event and the outline, matrix and Overview tests fail. Drop the unknown-kind fallback and the `['documents']` case fails.
  - The hook-level checks (per-event narrowing, the failed turn reloading everything) are in item 42's `useChatStream.test.tsx`.
- **Regenerate**: none. The stream is not in openapi.json (`chatEvents.ts:1`). docs/WEB_UI.md row as in step 5.
- **Done means**:
  - typecheck, test and lint pass.
  - `npm --prefix web run build`, then once: `npm --prefix web run e2e -- e2e/chat-more.spec.ts e2e/chat-report.spec.ts e2e/current-value.spec.ts e2e/facts.spec.ts e2e/outline.spec.ts e2e/pages.spec.ts e2e/matrix.spec.ts`. These are the committed specs that chat and then read another page, plus the card stream (pages) and matrix.
  - `outline-live.spec.ts` is also affected: run it only after the other session commits it.
- **Touches**: `web/src/lib/chatEvents.ts`, `web/src/api/changed.ts`, `web/src/api/changed.test.ts` (new), `web/src/lib/chatStream.ts`, `web/src/lib/chatStream.test.ts`, `web/src/chat/useChatStream.ts`, `web/src/overview/useCardStream.ts`, `docs/WEB_UI.md`. **Must not touch**: server code (`chat/tools.py`, `chat/rounds.py` stay as they are).
- **Order and collisions**:
  - After item 21(d), before item 42 (whose hook tests assert this behaviour).
  - Item 20 (server notify_change) and item 7 (report attribution) touch `chat/rounds.py:154-156`. Whatever they do, the `{"type": "changed", "what": [...]}` event must keep its shape. Tell those planners: if they rename a `changes` tuple value, `SHOWN_IN` needs the new name. Until then the fallback reloads everything, which is safe.
  - An optional guard against drift: a Python test that reads `web/src/api/changed.ts` and checks that every value in the `changes=` tuples of `chat/tools.py` is a key of `SHOWN_IN`. Not recommended now: the fallback already makes drift safe.
- **Behaviour change**:
  - During and after a chat turn that only made or answered an outline, changed the matrix, changed the Overview or raised a conflict, the pages for other data are no longer refetched or marked out of date.
  - A successful turn no longer reloads everything a second time at its end.
  - A failed turn still reloads everything.
  - The server, the API and the Java port see nothing different.
- **Open questions for the owner**: none.

---

### Item 42: test the web hooks (useUploads, useChatStream abort, useCardStream)   (M · risk low)
- **Problem**: the hooks that hold the app's trickiest timing have no tests: stopping a turn when the bid changes, closing the cards stream, and upload rows. vitest runs in a `node` environment (`web/vite.config.ts:11`) with no DOM, so React hooks cannot be rendered.
- **Verified**:
  - `vite.config.ts:11`: `test: { environment: 'node', include: ['src/**/*.test.ts'], ... }`.
  - `web/node_modules` has `react-dom` but no `jsdom`, `happy-dom` or `@testing-library/*`.
  - vitest 5.1.1 lists `happy-dom: '*'` and `jsdom: '*'` as optional peer dependencies.
  - All 40 test files are pure `lib/` or `api/` tests.
  - **The "double-upload bug" from items.md is not described anywhere** (`grep -rn -i "double.upload\|twice" docs/todo.md TODO.md docs/review-2026-12-02-todo.md`: nothing about uploads).
    - The only double send I found: `useUploads.add` (`intake/useUploads.ts:23-32`) has no guard, so the same file dropped or picked again while its first upload is still running is sent a second time.
    - The server keeps both (`bid/upload.py add_file` has no same-file check).
    - "Try again" only shows on a failed row (`DocumentsTable.tsx:89-94`), so retry cannot double-send.
- **Decision check**:
  - DECISIONS 15.3 says "No new dependencies without need".
  - DECISIONS 14.13 lists the frontend dependencies added on purpose.
  - One dev dependency is needed for a DOM in tests. Its justification goes into the commit message and into 14.13's list. That is not a contradiction: it is a recorded, needed addition.
- **Change** (plain version, recommended):
  1. Dev dependency `happy-dom`: `npm --prefix web install -D happy-dom@<latest 20.x>`, pinned exactly like `@playwright/test`.
     - **Cost**: one direct dev dependency plus its own small dependencies (at the time of writing `whatwg-mimetype` and `@types/whatwg-mimetype`; `@types/node` is already present). Measure with `npm --prefix web ls happy-dom --all` and give the count and `du -sh web/node_modules/happy-dom` in the commit message.
     - Nothing reaches the app bundle.
     - No `@testing-library/*`: a 30-line local helper (step 3) does what `renderHook` would. That saves `@testing-library/react` and `@testing-library/dom` and their about 10 transitive packages.
     - jsdom was considered and not chosen: it has about 40 transitive packages, which is heavier for the same need.
     - **Installing downloads from the npm registry: the owner must approve this** (open question 1).
  2. `web/vite.config.ts`: keep `environment: 'node'` as the default and widen the include to `['src/**/*.test.{ts,tsx}']`. Each hook test opts in with a first line `// @vitest-environment happy-dom`, so the 379 node tests do not slow down.
  3. New `web/src/test/render.tsx` (test-only; nothing in the app imports it, so it is not bundled):
     ```tsx
     import { act, type ReactNode } from 'react';
     import { createRoot } from 'react-dom/client';
     import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

     Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

     export const testClient = () => new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });

     /** Renders a node in a fresh container with its own query client; `update` renders another node in the same root, `unmount` takes it down. */
     export async function render(node: ReactNode, qc = testClient()) {
       const host = document.body.appendChild(document.createElement('div'));
       const root = createRoot(host);
       const show = (n: ReactNode) => act(async () => root.render(<QueryClientProvider client={qc}>{n}</QueryClientProvider>));
       await show(node);
       return { host, qc, update: show, unmount: () => act(async () => root.unmount()) };
     }

     /** Runs a hook in a component; `result.current` is its latest return value, `rerender` passes new props. */
     export async function renderHook<P, R>(hook: (props: P) => R, props: P, qc = testClient()) {
       const result: { current: R | null } = { current: null };
       function Probe({ p }: { p: P }) { result.current = hook(p); return null; }
       const r = await render(<Probe p={props} />, qc);
       return { ...r, result, rerender: (p: P) => r.update(<Probe p={p} />) };
     }
     ```
  4. New `web/src/test/sse.ts`: a controllable event stream and a `fetch` stub:
     ```ts
     /** A stream the test feeds event by event; it errors with AbortError when the request's signal aborts. */
     export function eventStream(signal?: AbortSignal | null) {
       let ctrl: ReadableStreamDefaultController<Uint8Array> | null = null;
       const body = new ReadableStream<Uint8Array>({ start(c) { ctrl = c; } });
       signal?.addEventListener('abort', () => ctrl?.error(new DOMException('aborted', 'AbortError')));
       const enc = new TextEncoder();
       return { body, send: (e: object) => ctrl?.enqueue(enc.encode(`data: ${JSON.stringify(e)}\n\n`)), end: () => ctrl?.close() };
     }
     ```
     Build the stubbed `fetch` responses with `new Response(stream.body, { status: 200 })`. If happy-dom's `Response` refuses a Node `ReadableStream`, keep Node's own by capturing `const NodeResponse = globalThis.Response` at the top of the test file, before the environment replaces it. Say which one was needed in the commit.
  5. `web/eslint.config.mjs`: the test override `files: ['src/**/*.test.ts']` becomes `['src/**/*.test.{ts,tsx}', 'src/test/**']`.
- **Tests** (each file starts with `// @vitest-environment happy-dom`; `vi.stubGlobal('fetch', ...)`, and `vi.unstubAllGlobals()` in `afterEach`):
  - `web/src/chat/useChatStream.test.tsx`:
    - `'a turn shows its answer as it arrives and, when it ends, writes it into the history and reloads the chat and the outlines'`: send `text` and `done`, then end. `result.current.pending` is null, the query data for `['bid','b','chat']` ends with the turn, and `invalidateQueries` (spied) was called with `['bid','b','chat']` and `['bid','b','outline']`.
    - `'moving to another bid stops the turn: the stream is aborted, nothing is written or reloaded, and nothing is shown'`: send, one `text` event, then `rerender('other')`. The fetch signal is aborted, `pending` is null, `error` is '', chat query data for `b` stays undefined, and `invalidateQueries` was not called after the rerender.
    - `'leaving the page stops the turn'`: same with `unmount()`.
    - `'a changed event reloads only what it names'` (item 23): event `{ type: 'changed', what: ['matrix'] }`. Invalidated `['bid','b','matrix']` and `['bid','b','changes']`, and not `['bid','b','facts']`.
    - `'a turn the server failed reloads everything at its end'`: `fetch` returns `new Response(JSON.stringify({ detail: 'boom' }), { status: 500 })`. `error` is `'boom'`, and every `EVERYTHING` kind was invalidated.
  - `web/src/overview/useCardStream.test.tsx`:
    - `'no stream is opened while no card is being written'`: `busy=false`, so `fetch` is not called.
    - `'a busy list opens the stream; a card event reloads the cards, a run event is shown live'`: `busy=true`. `fetch` was called with `/api/bids/b/overview/stream`. Send `{type:'event', card_id:'k1', run_id:'r1', event:{type:'text', delta:'Hi'}}` and `result.current.k1.pending.text` is `'Hi'`. Send `{type:'card', card_id:'k1', state:'done', reason:''}`: `['bid','b','cards']` is invalidated and `k1` is gone.
    - `'a card run that changed data reloads only what it names'`: event `{type:'event', ..., event:{type:'changed', what:['outlines']}}` invalidates `['bid','b','outline']` only (plus `['bids']`).
    - `'when the server ends the stream the live runs clear and the cards are read again'`.
    - `'when the list is no longer busy the stream is aborted and nothing is reloaded'`: `rerender(false)`, so the signal is aborted, runs are `{}`, and there is no invalidation after it.
  - `web/src/intake/useUploads.test.tsx` (`fetch` stubs `POST /api/bids/b/documents?name=...`):
    - `'a file of a type the server does not read is named and never sent; each other file is sent once'`: `add([pdf, vtt, md])`. `refused` is `['x.vtt']` and `fetch` was called twice with `name=a.pdf` and `name=c.md`.
    - `'a failed upload shows a failed row with the server\'s words; Try again sends the same file again; success removes the row'`: the first call returns 400 `{detail:'this file type is not supported'}`, the second returns 200 with a `DocumentView`.
    - `'Remove drops a failed row without sending'`.
    - `'the same file added again while it is still uploading is sent twice'`: pins today's behaviour, the double upload. If the owner chooses to refuse it (open question 2), the test becomes `'... is not sent again'` and `add` skips a file whose name has a row in state `working`. That two-line change goes in the same commit.
  - Failing-first:
    - Remove the bid-change cleanup in `useChatStream.ts:16` and the "moving to another bid" test fails.
    - Remove `ac.abort()` from the cleanup in `useCardStream.ts:28` and the not-busy test fails.
    - Drop the `isAccepted` filter and the refused test fails.
- **Alternative with no dependency** (offer if the owner says no to happy-dom): move each hook's logic into a plain object (for example `chat/turnRunner.ts` with `start(bid, message)`, `abort()` and injected `streamChat`/`qc`), test it in node, and leave the hook a 10-line `useRef` wrapper. It adds no package, but it reshapes three hooks only to make them testable, and the React glue (effect cleanup on bid change) stays untested. That glue is exactly where the abort bugs live.
- **Delete**: nothing.
- **Regenerate**: `web/package-lock.json` (from the install). DECISIONS 14.13: add `happy-dom` (dev) to the listed frontend dependencies, with one line on why.
- **Done means**:
  - `npm --prefix web run test` shows 379 old tests plus the new ones passing; the new files report `happy-dom` as their environment.
  - typecheck and lint pass.
  - `npm --prefix web run depcheck` does not list `happy-dom` as unused. If it does (it is only named in a comment), add it to `.depcheckrc.json` `ignores` with a comment.
  - `npm --prefix web run build` output size is unchanged.
- **Touches**: `web/package.json`, `web/package-lock.json`, `web/vite.config.ts`, `web/eslint.config.mjs`, `web/.depcheckrc.json` (maybe), `web/src/test/render.tsx` (new), `web/src/test/sse.ts` (new), the three new `.test.tsx` files, `docs/DECISIONS.md` (14.13). **Must not touch**: the hooks themselves, except the optional `useUploads` guard.
- **Order and collisions**: after items 21(d) and 23, so the tests cover the final stream and refresh code. The accessibility fixes (next) reuse `src/test/render.tsx`.
- **Behaviour change**: none, unless the owner chooses the upload guard. Then a file already uploading is not sent again.
- **Open questions for the owner**:
  1. Approve adding `happy-dom` (a download from npm)? Default: yes. The alternative is the zero-dependency refactor above.
  2. The "double-upload bug": is it the same file added while its first upload is still running? Should a second add of a file already uploading be skipped? Default: skip it silently. The row already shows the file uploading.

---

### Accessibility: the outline drawer and the two hand-made popovers   (S · risk low)
- **Problem**:
  - Outline drawer: after the item drawer closes (Esc or ✕), keyboard focus is lost to the page body, because the button that opened it is never focused again.
  - Filter menu (Bids page) and "Add narrative proposal" picker (home chat): Escape leaves focus on nothing, and tabbing out of them leaves them open.
  - The filter button announces itself as opening a menu (`aria-haspopup="true"`), but it opens a group of checkboxes.
- **Verified**:
  - `outline/Drawer.tsx:57-66`: focus moves into the drawer on open (`box.current?.focus()`), and Esc closes it through a document listener. Nothing restores focus.
    ```tsx
    useEffect(() => { if (!item) return; const key = ...; document.addEventListener('keydown', key); box.current?.focus(); ... }, [item, openItem]);
    return <aside className={styles.drawer} ref={box} tabIndex={-1} role="dialog" aria-label={`Item ${item}`}>...
    ```
  - **The review's "no aria-modal" is not a defect by itself.** The drawer is deliberately non-modal: the pane behind it stays usable. The e2e test `outline-page.spec.ts:264` clicks a "Go to" button in the drawer that moves the pane while the drawer is open. A non-modal `role="dialog"` correctly has no `aria-modal`, so adding `aria-modal="true"` would be wrong. What is missing is giving focus back.
  - `pages/FilterMenu.tsx:10-27`: an outside-mousedown effect, Escape on the wrapper (`setOpen(false)` only), `aria-haspopup="true"`, and no `aria-controls`.
  - `homechat/ContextBar.tsx:16-21` and `:40`: the same outside-mousedown effect, copied. Escape calls `close()` with no focus return. There is no close on tab-out.
- **Decision check**: none found (`grep -n -i "aria\|focus\|popover\|drawer" docs/DECISIONS.md`: only 14.17's outline drawer description, which says nothing about modality).
- **Change**:
  1. New `web/src/ui/usePopover.ts`, one hook for both popovers. It replaces the two copied effects:
     ```ts
     import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';

     /** A button that opens a panel beside it: the panel closes on a mousedown or focus outside, and Escape closes it and puts the focus
      *  back on the button. `close(false)` closes without moving the focus (after a pick that focuses something else). */
     export function usePopover() {
       const [open, setOpen] = useState(false);
       const wrap = useRef<HTMLSpanElement & HTMLDivElement>(null);
       const trigger = useRef<HTMLButtonElement>(null);
       const panelId = useId();
       useEffect(() => {
         if (!open) return;
         const outside = (e: Event) => { if (!(e.target instanceof Node) || !wrap.current?.contains(e.target)) setOpen(false); };
         document.addEventListener('mousedown', outside);
         document.addEventListener('focusin', outside);
         return () => { document.removeEventListener('mousedown', outside); document.removeEventListener('focusin', outside); };
       }, [open]);
       const close = (refocus = true) => { setOpen(false); if (refocus) trigger.current?.focus(); };
       const onKeyDown = (e: KeyboardEvent) => { if (e.key === 'Escape' && open) { e.stopPropagation(); close(); } };
       return { open, setOpen, close, wrap, trigger, panelId, onKeyDown };
     }
     ```
  2. `pages/FilterMenu.tsx`: use the hook.
     - Wrapper `ref={p.wrap} onKeyDown={p.onKeyDown}`.
     - Button `ref={p.trigger} aria-expanded={p.open} aria-controls={p.panelId}`. Drop `aria-haspopup`: it is a disclosure of checkboxes, not a menu.
     - Panel `id={p.panelId}`.
     - The `aria-label` of the button and group stay as they are (bids e2e uses them).
  3. `homechat/ContextBar.tsx`: use the hook.
     - `close()` becomes `const closePicker = (refocus = true) => { p.close(refocus); setFind(''); }`.
     - A pick calls `closePicker(false)` before `onPicked?.()` (the composer focuses its textarea, `HomeComposer.tsx:41`).
     - The Escape handler on the panel is replaced by the wrapper's `p.onKeyDown`.
     - `aria-haspopup="dialog"` stays (the panel is a `role="dialog"`). Add `aria-controls={p.panelId}` and `id` on the panel.
  4. New `web/src/ui/useRestoreFocus.ts` for the drawer:
     ```ts
     /** While `open`, remembers what had the focus when it opened, and gives the focus back to it when it closes (if it is still on the page). */
     export function useRestoreFocus(open: boolean): void {
       const before = useRef<HTMLElement | null>(null);
       useEffect(() => {
         if (!open) return;
         before.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
         return () => { if (before.current?.isConnected) before.current.focus(); };
       }, [open]);
     }
     ```
     In `outline/Drawer.tsx`, call `useRestoreFocus(item !== null)` before the existing effect. Keep `role="dialog"` and add no `aria-modal` (non-modal on purpose, see Verified).
     - Moving from one item to another keeps the first opener, because `open` stays true.
     - A "Go to" that changes the view closes the drawer and focuses the opener only if it is still on the page; otherwise focus stays where the view change put it.
- **Delete**: the two copied `useEffect` blocks (`FilterMenu.tsx:10-15`, `ContextBar.tsx:16-21`), `FilterMenu`'s `aria-haspopup="true"`, and `ContextBar`'s inline Escape handler.
- **Tests** (happy-dom, using item 42's `src/test/render.tsx`):
  - `web/src/ui/usePopover.test.tsx`, with a 10-line probe component (button + panel with one checkbox) defined in the test:
    - `'Escape closes the panel and puts the focus back on its button'`
    - `'a mousedown outside closes it; one inside does not'`
    - `'focus moving outside closes it (tabbing out)'`
    - `'close(false) closes without moving the focus'`
  - `web/src/ui/useRestoreFocus.test.tsx`:
    - `'closing gives the focus back to what had it when it opened'`
    - `'an opener that left the page is not focused'`
  - Failing-first: remove the `trigger.current?.focus()` and the Escape test fails. Remove the `focusin` listener and the tab-out test fails. Remove the cleanup in `useRestoreFocus` and both of its tests fail.
  - e2e: not added (not an e2e item). Run the existing ones that touch these parts once (below).
- **Regenerate**: none.
- **Done means**:
  - typecheck, test, lint pass.
  - `npm --prefix web run build`, then once `npm --prefix web run e2e -- e2e/bids.spec.ts e2e/outline-page.spec.ts`.
  - `home-chat.spec.ts` covers the ContextBar: run it after the other session commits it.
- **Touches**: `web/src/ui/usePopover.ts` (new), `web/src/ui/useRestoreFocus.ts` (new), their two tests (new), `web/src/pages/FilterMenu.tsx`, `web/src/homechat/ContextBar.tsx`, `web/src/outline/Drawer.tsx`. **Must not touch**: `home-chat.spec.ts` (untracked).
- **Order and collisions**: after item 42 (test setup). No other item edits these files.
- **Behaviour change**:
  - Focus returns to the opener after the drawer or a popover closes.
  - A popover closes when focus tabs out.
  - Escape in a popover no longer also reaches handlers above it (`stopPropagation`). For example, it no longer also closes the chat dock if the dock listens for Escape.
  - The filter button no longer claims to open a menu.
- **Open questions for the owner**: none.

---

### Item 14 (web side): remove the casts once the server declares the fields   (M · risk low)
- **Problem**: the server sends fields its schema does not name. The web reads them through casts and `typeof` guards (`as unknown as` in `api/blobs.ts`, `obj()`/`list()` in `lib/factExtras.ts`, `detailsOf` in `lib/changesView.ts`). The generated types cannot catch a renamed or dropped field.
- **Verified**:
  - `api/blobs.ts:32-36` has 5 `as unknown as` casts (Timeline, Chat, Sessions, Events, Report). `api/homeChatQueries.ts:10` has a sixth (`asHomeChat`).
  - `lib/factExtras.ts:9-11,13,17,61-78` reads 10 undeclared `FactView` fields through `text()`/`list()`/`obj()`.
  - `lib/changesView.ts:103-111` (`detailsOf`) reads 9 undeclared `ChangeView` fields from a `Record<string, unknown>`.
  - `api/wire.py:26-29`: `Open` has `extra="allow"`, so `api.gen.ts` gives these views `[key: string]: unknown` (29 index signatures).
  - Reproduced the full list of what the web reads beyond the schema: a scratch copy of `web/src` with every `[key: string]: unknown` removed from `api.gen.ts` (`noextras/`) gives 28 errors outside tests. Those errors are the per-view list below.
- **Decision check**: none found (`grep -n "Open\b\|extra=\|Blob" docs/DECISIONS.md`: no entry fixes the open models).
- **What the web needs declared, per view.** The server planner adds these. Names and types are what the web reads today; the server source of each is given so the planner can check.
  1. **`FactView`** (server: `ledger/records.py:30-58` normalize; `bid/build.py:80,106`, `bid/ladder.py:160-217` for replaced_by/stale/relations; `ledger/replay.py:292` resolution, `:318` original):
     - `relations: list[RelationView] = []`. `RelationView { id: str; kind: str; from_: RelationEndView = Field(alias="from"); to: RelationEndView; rejected: bool = False }` and `RelationEndView { fact_id: str = ""; doc_id: str = ""; unit: str = "" }`. The JSON name must stay `from`, so the server serializes by alias.
     - `votes: list[str] = []`, `agreement: str = ""`, `playbook: str = ""`, `conflicts: list[str] = []`, `problems: list[str] = []`, `replaced_by: str = ""`, `stale: str = ""`.
     - `original: OriginalView | None = None`. `OriginalView { text: str | None = None; category: str | None = None; flags: list[str] | None = None; note: str | None = None }`: the diff over EDITABLE; the web reads text and category.
     - `resolution: FactResolutionView | None = None`. `FactResolutionView { conflict_id: str; label: str; text: str; at: str }`.
  2. **`ChangeView`** (server: `ledger/service.py:_row` :512-528, `_conflict_words` :571-584; `api/changes.py:due_rows`):
     - `before: dict[str, object] = {}`: the edited fields before. The web reads `text`, `category`, `value` (`ChangeBody.tsx:29,33-43`). Keep it a Blob: the fields vary with op.
     - `conflict_title: str | None = None`, `choice: str = ""`, `description: str = ""`, `fact_page: str = ""`, `undone_source: str = ""`, `undone_at: str = ""`, `effects: list[str] = []`, `value_name: str = ""`.
     - `picks: list[PickEffectsView] = []` (`{label: str; effects: list[str]}`): sent, never read by the web. Declare it or say why not.
     - `fields: Blob` stays a Blob in this step: it differs per op (edit fields, set_value `{key,value}`, document `{label, values, kept, replaced, removed, stale, added, settled, raised, corrections}`, due `{label,title,action}`). `docOf` (`changesView.ts:128-142`) keeps its narrowing until a later step types `fields` per op (a discriminated union on `op`). That later step is not planned now.
  3. **`TimelineView.rows`**: `list[TimelineRowView]`, with `TimelineRowView { fact_id: str; date: str; label: str; time: str; text: str; stated_label: str; page: str; replaced: bool; doc_no: int; internal: bool }` (`blobs.ts:8`).
  4. **`ChatMessageView`** (and `HomeMessageView` through inheritance):
     - `id: str`, `at: str`, `role: Literal["user", "assistant"]`.
     - `tools: list[ToolStepView] = []`, with `ToolStepView { name: str; label: str; ok: bool; args: dict[str, object] | None = None; summary: str | None = None }`.
     - `conflict_ids: list[str] = []`.
     - `planning: PlanningView | None = None`, with `PlanningView { status: str | None; steps: list[PlanStepView] | None; findings: str | None; assumed: str | None; changes: list[PlanChangeRefView] | None }`, `PlanStepView { step: str; done: bool }`, `PlanChangeRefView { op: str; id: str }` (`chatEvents.ts:13-22,42-52`).
     - It may stay `Open` for the stored turn/session ids the web does not read.
  5. **`GET /bids/{bid}/chat/sessions`**: today it returns `list[dict[str, object]]` (`api/chat.py:44`). It should return `list[SessionRowView]`, with `SessionRowView { session_id: str; started: str; run: str; turns: int; current: bool; totals: TotalsView }` and `TotalsView { llm_calls: int; llm_seconds: float; tool_calls: int; seconds: float }`.
  6. **`SessionDetail.events`**: `list[SessionEventView]`, with `SessionEventView(Open) { seq: int; event: str; at: str; turn_id: str | None = None }`. It stays open: each event kind has its own fields, and the web shows them as data.
  7. **`DevReport`**:
     - `build: BuildReportView | None`, with `BuildReportView { documents: list[{doc_no: int; doc_id: str; playbook: str; facts: int}]; facts: int; pages: int }`.
     - `documents: list[ReportDocView]`, with `ReportDocView { no: int; doc_id: str; calls: int; input_tokens: int; output_tokens: int; cost_usd: float | None; report: { pages: int; facts: int; votes: int; seconds: { total: float }; facts_votes_agreed: int; facts_votes_split: int } }`.
     - `cards: list[CardCostView]`, with `CardCostView { card: str; written_at: str; reason: str; cost_usd: float; error: str }` (`blobs.ts:18-30`).
  8. Found while checking, beyond the three files named in the item (same principle; the server planner decides scope):
     - `CitationView.speaker: str = ""` (`chat/SourceSnippet.tsx:23` reads `c.speaker`)
     - `ConflictView.resolution` and `.asked` as `ConflictAnswerView | None` = `{ option: int | None; options: list[int] = []; label: str; text: str; at: str }` (`conflictsView.ts:50-56`, `ConflictAsk.tsx:89`, `NeedsAnswer.tsx:27`)
     - `ValueView.other: list[OtherValueView]` = `{ value: str; why: str }` plus what `ledger/values.py` adds (`values/ValueRow.tsx:62`)
- **Change** (web, after the server part lands and `npm --prefix web run gen:types` has run):
  1. `web/src/api/blobs.ts`:
     - Delete `asTimeline`, `asChat`, `asSessions`, `asEvents`, `asReport` and the hand-written `TimelineRow`, `Totals`, `SessionRow`, `LogEvent`, `ReportDoc`, `CardCost`, `Report`.
     - Replace them with aliases in `api/types.ts`: `TimelineRow = S['TimelineRowView']`, `SessionRow = S['SessionRowView']`, `LogEvent = S['SessionEventView']`, `Report = S['DevReport']`, `CardCost = S['CardCostView']`, `ReportDoc = S['ReportDocView']`, `Totals = S['TotalsView']`.
     - Keep `Calendar`/`CalendarEvent` in `blobs.ts` unless the server types `CalendarView` too. Then rename the file to what is left, or move them into `types.ts` and delete `blobs.ts`.
     - Callers:
       - `overviewQueries.ts:17`: `(await getJson<TimelineView>(...)).rows`
       - `chatQueries.ts:11`: `getJson<ChatMessage[]>`
       - `devQueries.ts:8,10,15`: `getJson<Report>`, `getJson<SessionRow[]>`, `(await getJson<SessionDetail>(...)).events`
  2. `web/src/lib/chatEvents.ts`: `ChatMessage = components['schemas']['ChatMessageView']`, `ToolStep = S['ToolStepView']`, `Planning = S['PlanningView']`, `PlanStepState = S['PlanStepView']`. Add `bid?: string` to the `tool` event type. That removes the `(e as { bid?: string })` cast at `homechat/useHomeChatStream.ts:31`.
     - `lib/chatStream.ts:66-71` (`appendTurn`) then builds full messages: the local user message gets `tools: [], conflict_ids: [], planning: null, report: null, ask: null`, because fields with server defaults are required in the generated output types (as `BidSummary` showed in item 28).
  3. `web/src/lib/factExtras.ts`:
     - Delete `text`, `list`, `obj` and the one-line readers `votesOf`, `agreementOf`, `playbookOf`, `conflictIdsOf`, `problemsOf`, `replacedByOf`, `staleOf`.
     - Callers read the field: `facts/FactSections.tsx:25,45,46,87`, `facts/FactDetail.tsx:30-31`, `chat/SourceSnippet.tsx:18` (`fact.stale`).
     - Keep the ones with logic, typed: `relationsOf` (filters rejected; maps `from`/`to` to `RelationEnd`), `relationLines`, `replacedState`, `levelTitle`, `internalOnly`.
     - `originalOf(f)` becomes `f.original`, used directly in `FactDetail.tsx:92` (`fact.original?.text`). `resolutionOf(f)` becomes `f.resolution?.text ?? ''` inline in `FactDetail.tsx:32`. Delete both.
  4. `web/src/lib/changesView.ts`: `detailsOf(c: Change)` reads the typed fields. Delete its `Record<string, unknown>` parameter and the `before` narrowing at :104. Keep `ChangeDetails`, because `ChangeBody` passes it around. `ReportBlock.tsx:10` keeps calling `detailsOf(c)` on a `ReportView` change (it is a `ChangeView`).
  5. `web/src/api/homeChatQueries.ts`: delete the local `HomeMessage` and `asHomeChat` (:9-10). Use `HomeMessage = S['HomeMessageView']` from `api/types.ts`; item 36a deleted that alias, so re-add it here. Callers: `useHomeChatStream.ts:3,41-43` (the `(m as Partial<HomeMessage>).context` cast goes, because `appendTurn` returns `ChatMessage`; build `{ ...m, context }`), and `HomeChatPanel.tsx:5,37`.
  6. If the step 8 extras are declared: `conflictsView.ts:50-56` (`answerOf`) reads `r.label`, `r.text`, `r.option` without `typeof`; `String(c.asked?.text ?? '')` becomes `c.asked?.text ?? ''` in `ConflictAsk.tsx:89` and `NeedsAnswer.tsx:27`; `SourceSnippet.tsx:23` uses `c.speaker`; `ValueRow.tsx:62` drops `String()`.
- **Delete**: everything named in the steps. Afterwards, `grep -rn "as unknown as" web/src --include=*.ts --include=*.tsx | grep -v test` must be empty.
- **Tests**: update the existing tests and add no new test files.
  - `lib/factExtras.test.ts`: delete the tests of the deleted readers (`votesOf`/`agreementOf` lines). The `fact()` fixture keeps its `as unknown as Fact` (test data).
  - `lib/changesView.test.ts`: `detailsOf` cases build typed `Change` objects.
  - `lib/chatStream.test.ts`: `appendTurn` expectations include the new empty fields.
  - `lib/devView.test.ts`: if it builds `SessionRow`/`Report` fixtures, they use the generated types.
  - Failing-first: once the server declares a field, renaming it on the server (in a scratch branch) makes `npm --prefix web run typecheck` fail. Before this item it passed silently. That is the regression this item buys.
- **Regenerate**: `npm --prefix web run gen:types` (after the server part; writes `web/openapi.json` and `web/src/api.gen.ts`). The server planner regenerates the pinned openapi test fixture (see Part C).
- **Done means**:
  - typecheck (src, mock, e2e), test and lint pass.
  - `grep -rn "as unknown as" web/src | grep -v "\.test\."` is empty.
  - `npm --prefix web run build`, then once `npm --prefix web run e2e -- e2e/facts.spec.ts e2e/document-changes.spec.ts e2e/team-corrections.spec.ts e2e/pages.spec.ts e2e/chat-report.spec.ts`. These specs open a fact, the Changes page, the developer page and a chat report.
- **Touches**: `web/src/api/{blobs,types,overviewQueries,chatQueries,devQueries,homeChatQueries}.ts`, `web/src/lib/{chatEvents,chatStream,factExtras,changesView}.ts` and their tests, `web/src/facts/{FactSections,FactDetail}.tsx`, `web/src/chat/SourceSnippet.tsx`, `web/src/homechat/{useHomeChatStream.ts,HomeChatPanel.tsx}`, `web/openapi.json`, `web/src/api.gen.ts`. If the step 8 extras are declared, also `conflicts/ConflictAsk.tsx`, `overview/NeedsAnswer.tsx`, `lib/conflictsView.ts`, `values/ValueRow.tsx`. **Must not touch**: server files (Part C's).
- **Order and collisions**:
  - After the server side of 14 (Part C) and after items 21(d), 23 and 36a.
  - Item 18 also edits `changesView.ts` (`fieldValue`, `canUndo`) and `api/types.ts`. Land 14 before 18, or the other way round, but not in parallel.
  - Item 36b (export sweep) runs after both.
- **Behaviour change**: none for users. The API schema gains named fields. The Java port gets an exact contract for these views.
- **Open questions for the owner**: none for the web. Typing `ChangeView.fields` per op is a later step.

---

### Item 18 (web side): use the server's vocabulary instead of copies   (M · risk med)
- **Problem**: the web keeps its own copies of server rules, and they have drifted.
  - Category names: the web says "Decision maker", "Budget", "Competitor"; the server and the model say "decider or influencer", "buyer budget", "competitor intelligence".
  - Document-type labels, level words and the accepted file types are copied too.
  - Which changes can be undone is hard-coded by op.
- **Verified**:
  - `web/src/lib/categories.ts:2-18` vs `src/fact_extractor/domain/categories.py:10-26`: 15 codes, same order, 3 names differ in meaning ("DECIDER", "BUDGET", "COMPETITOR") and all differ in case.
    - The server dict is also the model's vocabulary: `chat/prompt.py:40,46` puts it in the system prompt and the state message.
    - Changing the server names is a prompt change and needs the owner. This plan does not change them.
  - `web/src/lib/intakeView.ts:14` `ACCEPTED` equals `store/results.py:27` `SOURCE_SUFFIXES` (same 7 extensions, different order).
  - `intakeView.ts:29-33` `TYPE_LABEL`: 7 playbook names. Playbook headers have no display label: `playbooks/rfp.md` front matter has name, description, authority, level and so on, but no label.
  - `intakeView.ts:35-36` `LEVEL_WORDS`: '1', '4', 'by speaker'. These are the only playbook levels (`grep ^level: playbooks/*.md`).
  - `changesView.ts:85`:
    ```ts
    export const canUndo = (c: { undone: boolean; op: string }): boolean => !c.undone && c.op !== 'undo' && c.op !== 'document' && c.op !== 'due';
    ```
    It mirrors `api/changes.py:76-85`, which refuses `doc:` rows and handles `due:` as a switch, plus `ledger/service.py` (an undo cannot be undone).
  - Callers:
    - `CATEGORY_NAMES`: `factsView.ts:6` (`categoryName`, used by FactDetail:155, FactList:33, FilterBar:48), `changesView.ts:41` (`fieldValue`, used by ChangeBody:17,45), `facts/FactForm.tsx:9,25`, and **`mock/factsView.ts:1`**.
    - `fieldValue`: also `mock/pages/ChangesPage.tsx:3`.
    - `typeLabel`: `DocumentsTable.tsx:55,57`, `ReviewStep.tsx:31`, `Inspector.tsx:77`, `RunStep.tsx:101`.
    - `levelWords`: `ReviewStep.tsx:31`, `Inspector.tsx:109`.
    - `ACCEPTED`/`isAccepted`: `DropArea.tsx:25,36`, `useUploads.ts:24-25`.
    - `canUndo`: `ChangesPage.tsx:25`, `navView.ts:7`.
- **Decision check**:
  - DECISIONS 15.8: "What stays in Python: ... whatever is also a contract with code (category codes, flag names ...)". This supports serving the codes and names from the server, not copying them.
  - DECISIONS 14.14 ("The UI and the server carry nothing the product cannot back"): nothing against it.
- **What the web needs from the server** (Part C builds it; field names are the web's request):
  - `StatusView` (`GET /api/status`, already read app-wide by `useStatus()`):
    - `categories: list[CategoryView]`, with `CategoryView { code: str; name: str }`, in `CATEGORIES` order. `name` is the display name (open question 1).
    - `upload_suffixes: list[str]`: `SOURCE_SUFFIXES`, lower-case with the dot.
  - `PlaybookView` (in `BidView.playbooks`):
    - `label: str`: "RFP", "Reissued RFP", "Change addendum", "Q&A addendum", "Fill-in template", "Call transcript", "Deal notes".
    - `counts_as: str`: "Buyer, binding" / "By speaker" / "Our view".
    - Where these live (a `label:` front-matter key, or a dict in `playbooks/__init__.py`) is Part C's call. A front-matter key keeps a new document type self-describing. Part C must check that a header field does not change the stored-result key (DECISIONS 3.19 keys on name and version only) or any prompt snapshot.
  - `ChangeView.undoable: bool`: true when the row can be undone through `POST .../changes/{id}/undo` as an undo. False for undone rows, `undo`, `document` and `due` rows. The due row keeps its own button (`dueAction`).
- **Change** (web, after the server part and `gen:types`):
  1. New hook in `web/src/api/queries.ts`, next to `useStatus`:
     ```ts
     /** The server's words for the fact categories, by code; empty until the status has loaded (a code then shows as itself). */
     export const useCategoryNames = (): Record<string, string> => {
       const s = useStatus().data;
       return useMemo(() => Object.fromEntries((s?.categories ?? []).map((c) => [c.code, sentence(c.name)])), [s]);
     };
     ```
     `sentence` upper-cases the first letter ("decider or influencer" becomes "Decider or influencer"). Put it in `lib/factsView.ts` (pure, tested) only if open question 1 is answered "server names". If the server serves display names, there is no `sentence`.
  2. `lib/factsView.ts:6`: `categoryName(names: Record<string, string>, code: string): string => names[code] ?? code`. Callers (`FactDetail.tsx:155`, `FactList.tsx:33`, `FilterBar.tsx:48`) get `names` from `useCategoryNames()` in the component that renders. For FactList, take it once in the list component and pass it down.
  3. `lib/changesView.ts:40-41`: `fieldValue(field, v, names: Record<string, string>)`. `ChangeBody.tsx:17,45` pass `useCategoryNames()`. Delete the `import { CATEGORY_NAMES }` at :1.
  4. `facts/FactForm.tsx:9,25`: the codes and names come from `useStatus().data?.categories` (order kept). While it is loading the picker shows no options. The form is only reachable after the facts page loaded, so status is cached by then.
  5. `lib/intakeView.ts`:
     - Delete `ACCEPTED`, `isAccepted`, `TYPE_LABEL` and `LEVEL_WORDS`.
     - `typeLabel(bid: Bid, playbook: string): string => playbookOf(bid, playbook)?.label ?? playbook`
     - `levelWords(pb) => pb?.counts_as ?? ''`
     - New pure `accepts(suffixes: readonly string[], name: string): boolean => suffixes.some((e) => name.toLowerCase().endsWith(e))`
     - Callers:
       - `DocumentsTable.tsx:55,57`, `ReviewStep.tsx:31`, `RunStep.tsx:101` pass `bid`.
       - `Inspector.tsx:77` uses `x.label` (the picker items are playbooks).
       - `DropArea.tsx` takes `accepted: string[]` as a prop from `DocumentsStep` (`useStatus().data?.upload_suffixes ?? []`). An empty list means FileTrigger accepts all and the server refuses (400 "this file type is not supported"); that only happens if status has not loaded.
       - `useUploads(bidId, accepted: readonly string[])`, called from `useIntakeFlow.ts:13` with the same list.
  6. `lib/changesView.ts:84-85`: delete `canUndo`. `ChangesPage.tsx:25`: `if (!dueAction(c) && !c.undoable) return null;`. `navView.ts:7`: `list.filter((c) => c.undoable).length`, with the param type `Pick<Change, 'undoable'>[]`.
  7. `web/src/lib/categories.ts`: delete.
  8. Mock (a frozen design reference, so it keeps its own data):
     - `mock/factsView.ts:1`: replace the import with a local `const CATEGORY_NAMES: Record<string, string> = {...}` (today's 15 entries, moved).
     - `mock/pages/ChangesPage.tsx`: calls `fieldValue(field, v, CATEGORY_NAMES)`, importing the map from `../factsView`.
     - Item 28's typecheck catches it if this is missed.
- **Delete**: `web/src/lib/categories.ts`, `ACCEPTED`, `isAccepted`, `TYPE_LABEL`, `LEVEL_WORDS`, `canUndo`, the `CATEGORY_NAMES` imports, and the tests below.
- **Tests**:
  - `lib/intakeView.test.ts`:
    - Replace :24 (`isAccepted`) with `'accepts a file whose suffix the server reads, in any case'`: `accepts(['.pdf', '.docx', '.md'], 'b.DOCX')` is true, `'d.vtt'` is false.
    - Replace :65 (`TYPE_LABEL` list) with `'a document type is shown by its playbook\'s label, or its name when the bid has no such playbook'`, using a `Bid` fixture with two playbooks.
    - Replace :68 with `'levelWords says the playbook\'s counts_as, empty without a playbook'`.
  - `lib/changesView.test.ts`:
    - Delete the `canUndo` lines :46-48, :71, :114-115, :128.
    - `fieldValue('category', 'B')` at :31 becomes `fieldValue('category', 'B', { B: 'Buyer information' })`, plus `'an unknown code shows as itself'`.
  - `lib/navView.test.ts:8`: the fixture rows carry `undoable`, and the test asserts the count follows `undoable`, not `op`.
  - `lib/factsView.test.ts`: `categoryName({ B: 'Buyer information' }, 'B')` and the unknown-code fallback. Add `sentence` cases if it exists.
  - Failing-first: hard-code "Decision maker" back into `categoryName` and the new `categoryName` test with a names map that says "Decider or influencer" fails.
- **Regenerate**: `npm --prefix web run gen:types` after the server part.
- **Done means**:
  - typecheck (incl. mock), test and lint pass.
  - `grep -rn "CATEGORY_NAMES\|TYPE_LABEL\|LEVEL_WORDS\|canUndo" web/src` is empty.
  - `npm --prefix web run build`, then once `npm --prefix web run e2e -- e2e/intake.spec.ts e2e/facts.spec.ts e2e/document-changes.spec.ts e2e/team-corrections.spec.ts`. Intake checks the type labels ("RFP", "Deal notes", "Call transcript"); facts and changes check category names and undo buttons.
- **Touches**: `web/src/lib/{categories (deleted),factsView,changesView,intakeView,navView}.ts` and tests, `web/src/api/queries.ts`, `web/src/facts/{FactDetail,FactList,FilterBar,FactForm}.tsx`, `web/src/changes/{ChangeBody,ChangesPage}.tsx`, `web/src/intake/{DocumentsTable,ReviewStep,RunStep,Inspector,DropArea,DocumentsStep,useUploads,useIntakeFlow}.ts(x)`, `web/mock/factsView.ts`, `web/mock/pages/ChangesPage.tsx`, `web/openapi.json`, `web/src/api.gen.ts`. **Must not touch**: `domain/categories.py` wording (prompt change; owner), server files (Part C).
- **Order and collisions**:
  - After the server side of 18 (Part C), after item 28 (so the mock break is caught) and after item 42 (`useUploads.test.tsx` gets the new `accepted` parameter; update its calls in the same commit).
  - Item 14 edits `changesView.ts` and `api/types.ts`: land them one after the other.
  - Item 19 (server: the due-date switch route) defines what `undoable` means for the `due:` row. Coordinate with Part C so `undoable` stays false for `due:` while `dueAction` drives its button.
- **Behaviour change**:
  - If the server's own names are used: 3 category labels change on the Facts, fact detail, Changes and filter views. "Decision maker" becomes "Decider or influencer", "Budget" becomes "Buyer budget", "Competitor" becomes "Competitor intelligence". The UI then matches the chat's wording.
  - Upload type checks, type labels, level words and undo buttons look the same.
  - The Java port gets these values from the API instead of copying them.
- **Open questions for the owner**:
  1. Category names on screen: use the server's (the model's) names, upper-cased first letter, so 3 labels change? Or have the server keep a separate display name per category? Default: the server's names. One wording everywhere, and no second list to drift.
  2. None for the other values.

---

### Item 36b (web part, second step): drop `export` from names used only in their own file   (S · risk low)
- **Problem**: about 80 exports are only used inside their own file. That makes the public surface of each module look larger than it is, and hides dead code from `noUnusedLocals`.
- **Verified**:
  - Method, run on today's tree: the script below (copied from `scratchpad/deadexports/find.mjs`). It lists every `export const|let|function|interface|type|class|enum` in `web/src` (not tests) whose name does not appear as a word in any other `.ts`/`.tsx` file under `web/src`, `web/mock` or `web/e2e` (`api.gen.ts` excluded). Result: **77 used only in their own file** and **21 used only by their own test**.
  - Word matching can miss a name that another file uses for something else (for example `HomeMessage`, defined in two files). So the list is a lower bound. Step 2 (tsc) makes it exact in the other direction.
- **Decision check**: none found.
- **Change**:
  1. Re-run the finder on the tree as it is after items 14 and 18 (both delete and rename helpers):
     ```js
     // node find.mjs /home/biswa/workspace/fact-extractor/web  ->  file<TAB>name<TAB>own-file-only|tests-only:<files><TAB>uses in own file
     import { readFileSync, readdirSync, statSync } from 'node:fs';
     import { join, relative } from 'node:path';
     const web = process.argv[2];
     const walk = (d) => readdirSync(d).flatMap((n) => { const p = join(d, n); return statSync(p).isDirectory() ? (n === 'node_modules' ? [] : walk(p)) : [p]; });
     const all = [...walk(join(web, 'src')), ...walk(join(web, 'mock')), ...walk(join(web, 'e2e'))].filter((p) => /\.(ts|tsx)$/.test(p) && !p.endsWith('api.gen.ts'));
     const text = new Map(all.map((p) => [p, readFileSync(p, 'utf8')]));
     const re = /^export\s+(?:default\s+)?(?:async\s+)?(?:const|let|function|interface|type|class|enum)\s+([A-Za-z_$][\w$]*)/gm;
     for (const p of all.filter((p) => p.includes('/src/') && !/\.test\.tsx?$/.test(p))) {
       for (const m of text.get(p).matchAll(re)) {
         const w = new RegExp(`\\b${m[1]}\\b`);
         const others = all.filter((q) => q !== p && w.test(text.get(q)));
         const prod = others.filter((q) => !/\.test\.tsx?$/.test(q) && !q.includes('/e2e/'));
         const own = (text.get(p).match(new RegExp(`\\b${m[1]}\\b`, 'g')) || []).length - 1;
         if (!others.length) console.log(`${relative(web, p)}\t${m[1]}\town-file-only\t${own}`);
         else if (!prod.length) console.log(`${relative(web, p)}\t${m[1]}\ttests-only\t${own}`);
       }
     }
     ```
     Run it with an absolute path: with a relative path the `/src/` filter matches nothing.
  2. For every `own-file-only` row whose own-file use count is above 0, remove the word `export`. Then run `npm --prefix web run typecheck`:
     - an error "Module has no exported member X" means a false positive: put `export` back;
     - a `noUnusedLocals` error "X is declared but never read" means it is dead: delete it.
     - Rows with use count 0 are already dead: delete them, as item 36a did.
  3. `tests-only` rows with own-file use above 0 (for example `dueBucket`, `SseParser`, `relationsOf`) stay exported, because their tests import them. Rows with use 0 were handled in 36a.
  4. Today's 77 rows, for the record (file: names). This list moves as items 14, 18 and 23 land:
     - `api/blobs.ts`: CalendarEvent, Totals
     - `api/changed.ts`: EVERYTHING (after item 23, keep it exported if `changed.test.ts` imports it)
     - `api/overviewQueries.ts`: OverviewLayout
     - `chat/ChatStreamContext.tsx`: ChatDraft
     - `chat/WriteupBlock.tsx`: writeupText
     - `homechat/HomeChatContext.tsx`: HomeChatApi, HomeChatState
     - `intake/DocumentsTable.tsx`: TableItem
     - `lib/arrangementView.ts`: readerOf, BACK_LABEL, WhyRow
     - `lib/bidsView.ts`: BidState, DueTone
     - `lib/calendarView.ts`: GridDay, MonthGrid
     - `lib/cardsView.ts`: DialogShape, EditedCard, CardForm
     - `lib/changesView.ts`: DiffPart, DocValue, DocKept, DocReplaced, DocRaised, DocCorrection
     - `lib/chartView.ts`: GanttRow
     - `lib/chatBlocks.ts`: MAX_TIMELINE_IDS, isMoreLabel
     - `lib/chatStream.ts`: ProgressLine
     - `lib/chatWidth.ts`: CHAT_WIDTH_KEY
     - `lib/conflictsView.ts`: ConflictFilters, pickClashes, clashSentence, AnswerState
     - `lib/devView.ts`: SessionTotals, TINY
     - `lib/exhibitsView.ts`: PictureRef, TableRef
     - `lib/factExtras.ts`: RelationEnd, ReplacedState, replacedByOf
     - `lib/factTokens.ts`: TextSegment
     - `lib/homeBlocks.ts`: HomeBlock
     - `lib/homeChatView.ts`: sameContext, PickGroup, PickRow
     - `lib/intakeView.ts`: STEP_ORDER, STEP_TITLE, TYPE_LABEL, documentsOk
     - `lib/matrixView.ts`: GroupBy
     - `lib/outlineBuild.ts`: BuildWhere, FindingState, stageOf
     - `lib/outlineLive.ts`: PartState
     - `lib/outlinePageView.ts`: NavSection, naturalOrder
     - `lib/outlineProgress.ts`: OutlineStep
     - `lib/planView.ts`: PlanStep, stepItems
     - `lib/runView.ts`: TaskStatus, docNosOf, RunView, DocState
     - `lib/valuesView.ts`: ShowFilter
     - `lib/wizard.ts`: Wizard, WizardAction
     - `outline/ChangeBox.tsx`: NO_KEY
     - `outline/DraftingView.tsx`: AnswerLink
     - `outline/useLiveOutline.ts`: runOf
     - `ui/CalendarGrid.tsx`: CalendarGridEvent
     - The rest are the 36a deletions: BidReading, OutlineRepair, beingFixed, Pieces, MoreButton, foldCardEvents, hasPrompt, subsectionLine, valueMark/ValueMark.
     - Some rows overlap other items: TYPE_LABEL (item 18 deletes it), replacedByOf (item 14 deletes it), Totals and CalendarEvent (item 14).
     - A type used in an exported function's signature (for example `DialogShape` returned by `dialogShape`) may stay unexported: TS allows it because `declaration` is off. Keep it exported if a reader would need to name it. That is the implementer's call per row, and tsc will not complain either way.
- **Delete**: whatever step 2 shows to be dead.
- **Tests**: none new. `npm --prefix web run test` must still pass: a test that imported a now-unexported name fails to compile, and that row was a false positive.
- **Regenerate**: none.
- **Done means**: typecheck (src, mock, e2e), test, lint and build pass. Re-running the finder lists only rows kept on purpose, with the reason in the commit message.
- **Touches**: about 35 files under `web/src` (the list above). **Must not touch**: `web/mock`, `web/e2e`.
- **Order and collisions**: last of Part D, after items 14 and 18, because they rename and delete in the same files.
- **Behaviour change**: none.
- **Open questions for the owner**: none.

---

### Optional: route-level `lazy()` bundle splitting   (S · risk low)
- **Problem**: the app is one 1.8 MB JavaScript file (`src/fact_extractor/api/static/assets/index-*.js`, 1,825,128 bytes on 2026-12-09). Every page loads the outline, matrix, developer and intake code. `vite.config.ts:9` raised `chunkSizeWarningLimit` to 1000 to hide the warning.
- **Verified**: `web/src/App.tsx:1-16` imports all 13 pages statically. It uses declarative `<Routes>`, so React Router's `route.lazy` (data routers only) does not apply. `React.lazy` does. The frames render `<Outlet />` (`shell/BidFrame.tsx`, `shell/PlainFrame.tsx`).
- **Decision check**: none found (`grep -n -i "lazy\|bundle\|chunk" docs/DECISIONS.md`: none).
- **Change**:
  1. `App.tsx`: keep `HomePage`, `BidsPage` and `BidHomePage` static (first screens). Make the other 10 lazy:
     ```tsx
     const OverviewPage = lazy(() => import('./overview/OverviewPage').then((m) => ({ default: m.OverviewPage })));
     ```
     Do the same for Intake, Facts, Matrix, Outline, Conflicts, Values, Changes, Developer and Writeup.
  2. `shell/BidFrame.tsx`: wrap its `<Outlet />` in `<Suspense fallback={<ProgressCircle isIndeterminate aria-label="Loading the page" />}>`, so the frame, nav and chat dock stay while a page loads.
  3. Keep `chunkSizeWarningLimit` until the build shows the new sizes. Lower it to the largest remaining chunk rounded up, so a future regression warns.
- **Delete**: nothing.
- **Tests**: no unit test (config only). Check: `npm --prefix web run build` lists more than one JS chunk, and the entry chunk is smaller than 1,825,128 bytes. Give the before and after sizes in the commit.
- **Done means**: build, typecheck and lint pass. Then once: `npm --prefix web run e2e -- e2e/bids.spec.ts e2e/pages.spec.ts e2e/facts.spec.ts e2e/outline-page.spec.ts e2e/matrix.spec.ts e2e/intake.spec.ts`. Every page goes through the Suspense boundary, and the e2e tests already wait for headings.
- **Touches**: `web/src/App.tsx`, `web/src/shell/BidFrame.tsx`, maybe `web/vite.config.ts`. **Must not touch**: page components.
- **Order and collisions**: any time after item 28. It touches no file that another item edits.
- **Behaviour change**: the first visit to each page fetches its chunk, with a brief spinner on a slow link. Total download is the same or smaller.
- **Open questions for the owner**: worth doing now? The app runs on 127.0.0.1, so the gain is small. Default: do it last, or skip.

---

### File map

| File | Items (Part D) |
| --- | --- |
| web/package.json | 28, 42 |
| web/package-lock.json | 42 |
| web/vite.config.ts | 42, lazy (maybe) |
| web/eslint.config.mjs | 42 |
| web/.depcheckrc.json | 42 (maybe) |
| web/e2e/tsconfig.json (new) | 28 |
| web/mock/assistant/bids.ts | 28 |
| web/mock/factsView.ts | 18 |
| web/mock/pages/ChangesPage.tsx | 18 |
| web/e2e/screenshots.spec.ts (deleted) | 39 |
| web/e2e/{intake,outline,outline-page,pages,chart-interaction,bids,pictures,timing}.spec.ts | 39 |
| web/src/intake/IntakeFooter.tsx | 39 |
| web/src/intake/RunStep.tsx | 39, 18 |
| web/src/chat/OutlineBlock.tsx | 39 |
| web/src/lib/outlineLive.ts | 36a, 36b |
| web/src/lib/cardsView.ts (+test) | 36a, 36b |
| web/src/lib/outlinePageView.ts (+test) | 36a, 36b |
| web/src/lib/valuesView.ts (+test) | 36a, 36b |
| web/src/outline/Labels.tsx | 36a |
| web/src/overview/OverviewCard.tsx, .module.css | 36a |
| web/src/api/types.ts | 36a, 14, 18 |
| web/src/api/http.ts, http.test.ts (new) | 21d |
| web/src/api/chatQueries.ts | 21d, 14 |
| web/src/api/cardQueries.ts | 21d |
| web/src/api/homeChatQueries.ts | 21d, 14 |
| web/src/lib/chatEvents.ts | 23, 14 |
| web/src/api/changed.ts, changed.test.ts (new) | 23, 36b |
| web/src/lib/chatStream.ts (+test) | 23, 14 |
| web/src/chat/useChatStream.ts | 23 |
| web/src/overview/useCardStream.ts | 23 |
| docs/WEB_UI.md | 23 |
| web/src/test/render.tsx, sse.ts (new) | 42 |
| web/src/chat/useChatStream.test.tsx (new) | 42 |
| web/src/overview/useCardStream.test.tsx (new) | 42 |
| web/src/intake/useUploads.test.tsx (new) | 42, 18 |
| web/src/intake/useUploads.ts | 42 (optional guard), 18 |
| docs/DECISIONS.md (14.13) | 42 |
| web/src/ui/usePopover.ts, useRestoreFocus.ts (+tests, new) | a11y |
| web/src/pages/FilterMenu.tsx | a11y |
| web/src/homechat/ContextBar.tsx | a11y |
| web/src/outline/Drawer.tsx | a11y |
| web/src/api/blobs.ts | 14, 36b |
| web/src/api/{overviewQueries,devQueries}.ts | 14, 36b |
| web/src/lib/factExtras.ts (+test) | 14, 36b |
| web/src/lib/changesView.ts (+test) | 14, 18, 36b |
| web/src/facts/{FactSections,FactDetail}.tsx | 14, 18 |
| web/src/chat/SourceSnippet.tsx | 14 |
| web/src/homechat/{useHomeChatStream.ts,HomeChatPanel.tsx} | 14 |
| web/src/{conflicts/ConflictAsk.tsx,overview/NeedsAnswer.tsx,lib/conflictsView.ts,values/ValueRow.tsx} | 14 (only if the extra fields are declared) |
| web/openapi.json, web/src/api.gen.ts | 14, 18 (gen:types) |
| web/src/lib/categories.ts (deleted) | 18 |
| web/src/lib/{factsView,intakeView,navView}.ts (+tests) | 18, 36b |
| web/src/api/queries.ts | 18 |
| web/src/facts/{FactList,FilterBar,FactForm}.tsx | 18 |
| web/src/changes/{ChangeBody,ChangesPage}.tsx | 18 |
| web/src/intake/{DocumentsTable,ReviewStep,Inspector,DropArea,DocumentsStep,useIntakeFlow}.ts(x) | 18 |
| web/src/App.tsx, web/src/shell/BidFrame.tsx | lazy |
| ~35 files under web/src (export sweep) | 36b |

### Suggested commits

1. `web: type-check the mock and the e2e specs; fix the four mock BidSummary errors` (item 28)
2. `e2e: delete the stale screenshots spec; merge the overlapping outline and chart tests; scope the unscoped locators` (item 39)
3. `web: remove dead components and helpers (MoreButton, Pieces, beingFixed, foldCardEvents, hasPrompt, subsectionLine, valueMark, unused type aliases)` (item 36a)
4. `web: one openStream() for the chat, home chat and card streams` (item 21d)
5. `web: a chat turn reloads only the kinds its changed events name; everything when the turn failed` (item 23)
6. `web: hook tests for useChatStream, useCardStream and useUploads (happy-dom, dev only)` (item 42; after the owner approves the dependency)
7. `web: focus goes back after the outline drawer and the two popovers close; one usePopover` (a11y)
8. `web: read the declared fact, change, chat, session and report fields without casts` (item 14 web; after Part C's server commit and gen:types)
9. `web: categories, document types, level words, upload types and undo come from the server` (item 18 web; after Part C's server commit and gen:types)
10. `web: unexport names used only in their own file` (item 36b)
11. `web: load pages on demand (React.lazy per route)` (optional)
