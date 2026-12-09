## Part A: Storage and concurrency

Items 3, 2, 4, 10, 8, 24 and their share of item 41, in the order recommended below. All line numbers are at e247145.

Reproduced offline (scratchpad, not in the repo; run with `OPENAI_API_KEY= PYTHONPATH=tests:tests/bid uv run pytest <file> -s`):

- `/tmp/claude-1000/s/143184727956/scratchpad/repro/test_index_race.py`: two `ResultStore.save` at once lose one index row
  (`found: [False, True]`); a failed save removes a sibling's result folder (`sibling folder exists ... False`).
- `/tmp/claude-1000/s/143184727956/scratchpad/repro/test_cross_bid.py`: a second bid's RELATE rewrites the first bid's
  stored reading (bid A's addendum result is now `against: ['CONTRACT', 'RFP']`, `needs_relate(A) == [1, 2]`); a bid
  whose RFP has the same file name but other content reuses the addendum's relations unchanged (0 RELATE calls,
  `needs_relate == []`) and its fact "The vendor must hold insurance." comes out flagged `replaced` by the addendum's
  due-date change. The reused facts carry the first bid's `deal_id` (`{'deal-a'}`).
- Found while checking item 4 (not in the review): after a crash mid-line, the next `append_jsonl` is glued onto the cut
  line, and `read_jsonl(strict=False)` then drops both. Shown with a one-liner: the file becomes
  `'{"n": 1}\n{"n": 2{"op": "undo", "n": 3}\n'` and reads back as `[{'n': 1}]`: the undo is lost silently.

Shared facts every implementer needs:

- Offline only: prefix every command with `OPENAI_API_KEY=`.
- npm is not on PATH. It sits next to the real node binary: `PATH=/home/biswa/.local/node/bin:$PATH npm --prefix web ...`
  (this is what `start.sh:26-29` does).
- `web/openapi.json` and `web/src/api.gen.ts`: regenerate with
  `PATH=/home/biswa/.local/node/bin:$PATH npm --prefix web run gen:types`; pinned by `tests/api/test_api_openapi.py`.
  A route's docstring is its OpenAPI description, so changing a docstring needs a regenerate too.
- Ayar citations (`tests/test_ayar_citations.py`) are fixed by hand. There is no script for it. Each item below lists
  the citations its edit can move. The fix is to change the line number in the `.md` file, after re-reading the code.
- ruff is not a dev dependency. Run it with `uvx ruff check src tests`.
- mypy has 6 errors on main in `ledger/doc_changes.py` (item 9). "mypy clean" below means no new errors outside that
  file, or zero errors once item 9 has landed.
- Do not touch `web/e2e/{helpers.ts,outline-live.spec.ts,server.py}` or the four untracked specs (another session's work).
  None of these items needs e2e.

---

### Item 3: Matrix file lost update; matrix draft while a bid is being read   (size S · risk low)

- **Problem**: `answers/matrix.json` is read, changed and written whole by `MatrixService._save`, with no lock. The
  reading's job thread writes the same file (`roles.keep` keeps a buyer document's BLOCKS answer) while a draft on the
  server's event loop may be writing its steps, so one write can wipe out the other. `POST /matrix/draft` is also
  accepted while the bid is being read, so it can ask BLOCKS for a document the reading is asking about at that moment
  (paid twice).
- **Verified**:
  - `src/fact_extractor/matrix/service.py:243-246`, no lock:
    ```python
    def _save(self, bid: Bid, fn: Callable[[Rec], object]) -> None:
        stored = self.stored(bid)
        fn(stored)
        write_json(bid.paths.matrix, stored)
    ```
  - `matrix/service.py:274-275`: the failure branch of `_keep_blocks` reads the stored entry *outside* `_save`:
    `got: Rec = {**sub(sub(self.stored(bid), "docs"), str(doc.no)), "error": asked.error}`. That is a second
    read-modify-write window.
  - The job thread's writer: `bid/process.py:262-269` `_keep_roles` → `roles.keep(result_id)` → the lambda at
    `matrix/service.py:299` → `_keep_blocks` → `_save`. Its BLOCKS reader is created at `api/jobs.py:70`
    (`purposes=MatrixService(model).roles`) and at `cli.py:338`.
  - `api/matrix.py:72-77`: `draft_matrix` has no reading guard.
  - `bid.lock`, at `bid/manifest.py:24-25,197-198`: one `threading.RLock` per bid folder for the whole process, shared by
    `Ledger` (`ledger/service.py:60`), the build (`bid/build.py:178`), `settle` (`bid/process.py:454,462,469`), the card
    results, the arrangement and the chat sessions. It is **re-entrant**.
  - **Deadlock check**: `_save` is called (a) on the event loop by `draft` → `_blocks`/`_crosswalk`/`_places`, (b) on
    the job thread by `roles.keep`. Neither caller holds `bid.lock` when it calls `_save`: `Reader._fresh` holds it only
    inside `bid.change` (`_mark`), and `_keep_roles` runs after `store.save`. A same-thread re-entry would be harmless
    anyway (RLock). Across threads, the event loop can *wait* while the job thread holds the lock during `build()`,
    but there is no cycle: the job thread never waits for the event loop while it holds the lock (`call_soon_threadsafe`
    in `api/jobs.py:79` does not block, and `settle` holds the lock only around `write_json`). Result: no deadlock,
    only a bounded wait (that is item 24's subject).
  - The existing refusal pattern: `api/deps.py:56-58` `being_read(svc, bid)`, used at `api/arrangement.py:93-94` and
    `api/home_chat.py:41-42` with the exact text `f"{bid.manifest().name} is still being read"` and `Conflict` (409).
    `api/bids.py:109-110` uses a different text for delete ("the bid is being read: wait for the job to finish"). Follow
    the arrangement wording.
  - No other writer of `matrix.json`: `grep -rn "paths.matrix"` finds only `matrix/service.py`. The chat never drafts:
    `.draft(` is called only from `api/matrix.py:76`.
- **Decision check**: D 9.42 (a buyer's base document is asked BLOCKS when it is read, and the answer is kept in
  `answers/matrix.json` for the result that reading made). This item keeps that and only makes the write safe. Nothing
  in DECISIONS covers locking (`grep -n "lock\|concurren" docs/DECISIONS.md` finds only "locked cells").
- **Change**:
  1. `src/fact_extractor/matrix/service.py`, `MatrixService._save`: hold the bid's lock around the read, the change and
     the write.
     ```python
     def _save(self, bid: Bid, fn: Callable[[Rec], object]) -> None:
         """Change the stored answers under the bid's lock: a reading keeps a document's BLOCKS answer from its own thread
         (`roles`) while a draft may be storing its steps."""
         with bid.lock:
             stored = self.stored(bid)
             fn(stored)
             write_json(bid.paths.matrix, stored)
     ```
  2. Same file, `_keep_blocks`: move the read in the failure branch into a saver, so it happens under the lock.
     ```python
     def _keep_blocks(self, bid: Bid, doc: BidDocument, asked: AskedBlocks, *, result: str) -> None:
         """(docstring unchanged)"""
         ans = asked.answer
         if ans is None:  # keep what the last good answer gave; the error shows on the page
             self._save(bid, _doc_error_saver(doc.no, asked.error))
             return
         got: Rec = {"doc_id": doc.doc_id, "at": ledger_entries.now(), "raw": asked.raw, "prompt": prompt_hash(blocks_step.SYSTEM),
                     "result": result, "blocks": [b.to_json() for b in ans.blocks], "parts": [p.to_json() for p in ans.parts],
                     "problems": [*ans.problems], "error": None}
         self._save(bid, _doc_saver(doc.no, got))
     ```
     and add this module function next to `_doc_saver`:
     ```python
     def _doc_error_saver(no: int, error: str) -> Callable[[Rec], None]:
         """The document's stored answer as it is, with the error of the call that failed."""
         def save(st: Rec) -> None:
             docs = st.setdefault("docs", {})
             assert isinstance(docs, dict)
             docs[str(no)] = {**sub(docs, str(no)), "error": error}
         return save
     ```
  3. `src/fact_extractor/api/matrix.py`, `draft_matrix`: refuse while the bid is being read, before any model call.
     Imports: `from ..ledger import Conflict`; change `from .deps import BidDep, LedgerDep, Svc` to
     `from .deps import BidDep, LedgerDep, Svc, being_read`.
     ```python
     @router.post("/api/bids/{bid}/matrix/draft")
     async def draft_matrix(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: MatrixDraftIn | None = None) -> MatrixView:
         """Ask the model for what is missing: the blocks of each buyer document, where each block is answered, where each
         form row is answered. `fresh` asks every step again. Spends tokens; `calls` and `redo_calls` in the view say at most
         how many. 409 while the bid is being read: the reading asks BLOCKS for its buyer documents itself."""
         if being_read(svc, bid):
             raise Conflict(f"{bid.manifest().name} is still being read")
         await _service(svc).draft(ledger, fresh=bool(body and body.fresh))
         return _wire(bid, _service(svc).view(ledger))
     ```
  4. Web: check that the Matrix page shows a 409 `detail` the way it shows other draft errors. Find the draft mutation
     with `grep -rn "matrix/draft" web/src`. Change nothing if it already shows `detail` (the app's `ApiError`
     carries it). If it swallows errors, say so in the report and do not fix it here.
- **Delete**: nothing becomes dead.
- **Tests**:
  - `tests/bid/test_matrix.py`, new `test_two_writers_of_the_matrix_file_keep_both_changes`. Set-up:
    `bid, model = await read_bid(tmp_path)`; `svc = MatrixService(model)`. Thread A calls
    `svc._save(bid, slow)`, where `slow(st)` sets `st["a"] = 1`, sets the event `inside`, then waits on the event `go`
    (timeout 2 s). The main thread waits for `inside`, then starts thread B: `svc._save(bid, lambda st: st.__setitem__("b", 1))`.
    It does `b.join(timeout=0.3)`, then `go.set()`, then joins both. Assert `MatrixService.stored(bid)` has both `"a"` and
    `"b"`. Failing first: drop the `with bid.lock:`. B then writes during A's wait, A writes its stale copy, and `"b"` is
    lost (red). This is deterministic either way: with the lock, B waits; without it, B finishes inside the 0.3 s join.
  - `tests/api/test_api_matrix.py`, new `test_draft_while_the_bid_is_being_read_is_409_and_asks_nothing` (item 41,
    "matrix draft during a read"). Copy the pattern of `tests/api/test_api_arrangement.py:131-140`:
    `app.state.services.jobs.submit(bid.bid_id, lambda say: (release.wait(5), None)[1])`, then
    `r = await c.post(f"{url}/draft")`. Assert `r.status_code == 409`,
    `r.json()["detail"] == f"{bid.manifest().name} is still being read"` and `model.asked == []`. Use `try/finally:
    release.set()`. Failing first: remove the guard, and the draft runs (200, `model.asked` not empty).
  - `tests/bid/test_manifest.py`, new `test_two_threads_changing_the_manifest_keep_both_changes` (item 41, "manifest
    writers"). Same event pattern as the matrix test: thread A runs `bid.change(1, fn)`, where `fn` sets
    `d.label = "A"` and waits on `go`. Thread B runs `bid.change(2, lambda m, d: setattr(d, "label", "B"))`. Assert both
    labels are on disk. This passes today: it is a regression guard. Failing first: remove `with self.lock:` from
    `Bid.change`. It covers threads of one process only. A CLI run beside the server is not covered by `bid.lock`. Say
    so in the commit message; no change for it here.
- **Regenerate**: `web/openapi.json` and `web/src/api.gen.ts` (the docstring of `draft_matrix` changed):
  `PATH=/home/biswa/.local/node/bin:$PATH npm --prefix web run gen:types`.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/bid/test_matrix.py tests/bid/test_manifest.py tests/bid/test_roles.py tests/api/test_api_matrix.py tests/api/test_api_openapi.py tests/architecture -q`
  all pass; `uv run mypy` adds no error; `uvx ruff check src/fact_extractor/matrix src/fact_extractor/api/matrix.py`
  is clean; each new test turns red under its stated break.
- **Touches**: `src/fact_extractor/matrix/service.py`, `src/fact_extractor/api/matrix.py`, `tests/bid/test_matrix.py`,
  `tests/api/test_api_matrix.py`, `tests/bid/test_manifest.py`, `web/openapi.json`, `web/src/api.gen.ts`.
  **Must not touch**: `bid/manifest.py`, the e2e files.
- **Order and collisions**: items 14, 15 and 16 change `api/wire*.py` and `openapi.json`. Regenerate after rebasing
  and never hand-merge `openapi.json`. Item 24 (later step) may turn matrix routes into thread handlers. After this
  item, `_save` is already safe there.
- **Behaviour change**: `POST /api/bids/{bid}/matrix/draft` answers 409 "<bid name> is still being read" while a
  reading job runs or a document is `extracting`. Before, it ran and could ask BLOCKS twice. Java port: same rule as the
  arrangement route.
- **Open questions for the owner**: none.

---

### Item 2: Shared readings index lost update; failure cleanup removes a sibling; INDEX_VERSION   (size S · risk low)

- **Problem**: two readings that save at the same moment (two bids reading at once, each on its own job thread, or the
  CLI beside the server) both read `_docs/index.json`, each adds its row and writes the whole file back. One row is
  lost, so that reading is not found again (it is paid for a second time). A save that fails can also delete the
  result another save just stored for the same document. A damaged index is read as empty, and the next save
  overwrites it with one row, which loses every other row.
- **Verified**:
  - `store/results.py:83-90`: `_entries` uses `read_json_or(self.layout.index, {})`, so a damaged index reads as empty.
    `_write_index` writes `{"version": INDEX_VERSION, "results": rows}`. `INDEX_VERSION` (line 29) is never read:
    `grep -rn INDEX_VERSION` finds only lines 29 and 90.
  - `store/results.py:129-135`:
    ```python
    doc_folder_existed = paths.folder.parent.exists()
    try:
        self._write_files(...)
        self._write_index([*self._entries(), self._row(key, result_id, created)])
    except BaseException:
        shutil.rmtree(paths.folder if doc_folder_existed else paths.folder.parent, ignore_errors=True)
    ```
    When two saves for one document start before its folder exists, both see `False`. The one that fails then removes
    the whole document folder, including the other's finished result (reproduced). A taken result ID (`mkdir(exist_ok=False)`
    raising `FileExistsError`) would also `rmtree` the existing folder.
  - `bid/jobs.py:62-73`: one thread per bid queue, so two bids read in parallel. `cli.py:341` builds its own
    `ResultStore` over the same runs folder.
  - Lookups (`find`, `latest`) read the index without a lock. That is safe because `write_json` replaces the file
    atomically (`store/fs.py:45-58`).
- **Decision check**: D 2.19 (playbook name and version in the key); the `results.py` docstring promises "one small
  file read, no scan of the folders" (pinned by `test_lookup_reads_the_index_and_does_not_scan_the_folders`). Both are
  kept. Nothing on locking (`grep -n "lock\|index.json" docs/DECISIONS.md`).
- **Plain version (recommended)**: an exclusive POSIX `flock` on a lock file beside the index, held only around the
  index read-modify-write. `flock` locks are per open file description, so two threads of one process that each open
  the file exclude each other too. Checked in the scratchpad (`mycheck/lockmod.py`: `['a in', 'a out', 'b in']`), so no
  separate `threading.Lock` is needed. The heavier alternative is an append-only `index.jsonl` (one line per save, no
  lock). It would change the on-disk format that Ayar (`EVIDENCE.md:32`, `TICKETS.md:193,314`, `SKILL.md:130`),
  `docs/WEB_UI.md:380`, the harbor and golden fixtures and the Java port read. It buys nothing the lock does not, so do
  not build it.
- **Change**:
  1. `src/fact_extractor/store/fs.py`: add a lock helper. Imports: `import fcntl`, `from collections.abc import Iterator`,
     `from contextlib import contextmanager`.
     ```python
     @contextmanager
     def locked(path: Path) -> Iterator[None]:
         """Hold an exclusive lock on `path` (created with its folder when missing) for the block: between the threads of
         this process and between processes (the server and a CLI run share a runs folder). POSIX `flock`."""
         path.parent.mkdir(parents=True, exist_ok=True)
         with path.open("a") as f:
             fcntl.flock(f.fileno(), fcntl.LOCK_EX)
             try:
                 yield
             finally:
                 fcntl.flock(f.fileno(), fcntl.LOCK_UN)
     ```
     Export it from `store/__init__.py` (import list and `__all__`). mypy strict accepts this shape (checked).
  2. `src/fact_extractor/store/layout.py`: add the property after `index` (line 251-252):
     ```python
     @property
     def index_lock(self) -> Path:
         """Held while the results index is changed (`store.fs.locked`)."""
         return self.docs / "index.lock"
     ```
     In the module docstring tree, under `_docs/`, add
     `index.lock           held while index.json is changed: two readings never drop each other's row`.
     Also fix the stale `widgets.json` line in the same docstring only if item 30 has not done it yet (item 30 owns it).
  3. `src/fact_extractor/store/results.py`, `_entries`: read the version, and refuse a damaged index instead of reading
     it as empty.
     ```python
     def _entries(self) -> list[dict[str, Json]]:
         """The rows of the index; none when there is no index yet. A damaged index, or one of another version, raises
         ValueError: a save over it would drop every row it holds."""
         path = self.layout.index
         try:
             data = read_json(path)
         except FileNotFoundError:
             return []
         except ValueError as e:
             raise ValueError(f"the results index {path} is damaged ({e}); restore it from a backup or rebuild it") from None
         version = data.get("version") if isinstance(data, dict) else None
         if not isinstance(data, dict) or version != INDEX_VERSION:
             raise ValueError(f"the results index {path} is version {version}; this app reads version {INDEX_VERSION}")
         rows = data.get("results")
         return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
     ```
     Change the import: `read_json_or` is then unused in this file (check with ruff) and must leave the import line.
  4. Same file, `save`: create the result folder first, write the files, take the lock only for the index, and clean up
     only what this save made.
     ```python
     def save(self, key: ResultKey, *, meta: Mapping[str, Json], documents: Mapping[str, Json],
              source: tuple[str, bytes] | None = None) -> StoredResult:
         """(first two sentences unchanged) Two saves at once each keep their row: the index is changed under a lock. A
         save that fails removes only its own folder."""
         unknown = [n for n in documents if n not in DOCUMENT_FILES]
         if unknown:
             raise ValueError(f"unknown result files {unknown}; known: {', '.join(DOCUMENT_FILES)}")
         result_id = ResultId(check_name(self._new_id()))
         created = self._now()
         paths = self.layout.result(key.doc_id, result_id)
         paths.folder.mkdir(parents=True, exist_ok=False)  # a taken ID raises here, before anything of this save exists
         try:
             self._write_files(paths, key, meta=meta, documents=documents, source=source, created=created)
             with locked(self.layout.index_lock):
                 self._write_index([*self._entries(), self._row(key, result_id, created)])
         except BaseException:
             shutil.rmtree(paths.folder, ignore_errors=True)
             with contextlib.suppress(OSError):
                 paths.folder.parent.rmdir()  # only when empty: another result of the document keeps it
             raise
         return StoredResult(key, result_id, paths, created)
     ```
     Remove `paths.folder.mkdir(parents=True, exist_ok=False)` from `_write_files` (line 143). Add `import contextlib`
     and import `locked` from `.fs`.
  5. Keep `INDEX_VERSION`: it is now read by `_entries`. The on-disk format is unchanged.
- **Delete**: the `doc_folder_existed` logic; the `mkdir` line in `_write_files`; the `read_json_or` import in
  `results.py` if nothing else in the file uses it.
- **Tests** (all in `tests/foundation/test_store.py`, using the existing `_store(tmp_path)` helper and `KEY`):
  - `test_two_saves_at_once_both_stay_in_the_index` (item 41, "two concurrent ResultStore.save"). Monkeypatch
    `ResultStore._entries` with a wrapper. The first caller sets `inside` and waits on `go` (timeout 2 s) after reading;
    later callers pass straight through. Start thread A `store.save(ResultKey("a","h1","v"), meta={}, documents={})`,
    wait for `inside`, start thread B with `ResultKey("b","h2","v")`, `b.join(timeout=0.3)`, `go.set()`, join both.
    Restore the real `_entries`, then assert both `find` calls return a result. Failing first: remove the
    `with locked(...)`. B then writes `[b]` during A's wait, A writes `[a]`, and `b` is lost (red, the same as the
    scratch repro).
  - `test_a_failed_save_never_removes_another_result_of_the_document`. Monkeypatch `ResultStore._write_files` so that,
    for key `k1`, it waits on `gate` and then raises `OSError("disk full")`. Thread A saves `k1`; after 0.2 s the main
    thread saves `k2` (same `doc_id`, other version) and it succeeds; `gate.set()`; A fails. Assert that `k2`'s folder
    exists and `store.find(k2) == saved`. Failing first: put back the `doc_folder_existed` cleanup (red, as in the scratch
    repro).
  - `test_a_damaged_index_is_refused_not_overwritten`: save one result, then write `"{broken"` to `layout.index`.
    Assert `store.save(...)` raises `ValueError` matching `"is damaged"` and the index file still reads `"{broken"`.
    Also assert `store.find(KEY)` raises the same. Failing first: today `_entries` reads `{}` and the save overwrites.
  - `test_an_index_of_another_version_is_refused`: write `{"version": 2, "results": []}` and assert that
    `store.find(KEY)` raises `ValueError` matching `"version 2"`.
  - The existing `test_a_failed_save_leaves_nothing_behind` must still pass as it is: the empty document folder is
    removed by `rmdir`, and `_docs` is left empty.
- **Regenerate**: none. Ayar: `store/results.py:3-4` `found by the document's ID` is cited (EXPECTED.md:9,
  TICKETS.md:190). Do not edit the module docstring's first four lines.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/foundation tests/bid/test_process.py tests/bid/test_plan.py tests/bid/test_build.py tests/test_ayar_citations.py tests/architecture -q`
  passes; mypy adds no error; ruff clean; the two concurrency tests turn red under their breaks.
- **Touches**: `src/fact_extractor/store/fs.py`, `src/fact_extractor/store/__init__.py`, `src/fact_extractor/store/layout.py`,
  `src/fact_extractor/store/results.py`, `tests/foundation/test_store.py`.
  **Must not touch**: `tests/fixtures/harbor/harbor.py`, `tests/fixtures/golden/load.py` (they write the index
  directly with version 1, which still reads).
- **Order and collisions**: item 4 also edits `store/fs.py` (`append_jsonl`). Different functions; land item 2 first.
  Item 30 edits the `store/layout.py` docstring. Item 16 changes how a `ValueError` reaches the user: the two new
  messages are written for a person either way. Item 8 (step 8a) calls `store.save` from `relate_again`, so it relies
  on this item's lock.
- **Behaviour change**: two readings saving at once both stay findable. A failed save never deletes another result. A
  damaged `_docs/index.json` (or one of another version) now stops reading and planning with a 400 that names the file.
  Before, it was silently treated as empty and then overwritten. On disk: a new empty file `_docs/index.lock`. Java port:
  same index format; the port needs an equivalent file lock.
- **Open questions for the owner**:
  - POSIX only (`fcntl`). The app runs on Linux and macOS. **Default: accept**; Windows is not a target today.
  - Should a damaged index stop the app? The alternative is to rebuild it by scanning `_docs/*/*/meta.json`.
    **Default: stop with the message**; a rebuild tool can come later if it ever happens.

---

### Item 4: One operation's ledger entries written as one append (plus: a cut line swallows the next entry)   (size S · risk low)

- **Problem**: an operation that writes several ledger lines (a resolve with its changes, a restore with one undo per
  change, "Use the document" with its retire) appends them one fsynced line at a time. A crash between two lines keeps
  half of the operation, for example a resolve without the changes it made. Separately, after a crash mid-line, the next
  entry is glued onto the cut line and both are dropped when read. If that entry is an undo, the change it undid comes
  back with no trace.
- **Verified**:
  - `ledger/service.py:117-122` (`_append`): `for e in new: ... append_jsonl(self.bid.paths.corrections, e)`. One
    `open`, `write`, `flush` and `fsync` per entry (`store/fs.py:83-89`).
  - Multi-entry callers, all through `_append`: `restore` (`:174`, one undo per target); `apply_documents` (`:249`, a
    resolve plus its change entries, one `_append` per conflict); `resolve` (`:465`, head plus changes); `_migrate`
    (`:266` and `:268`, two separate `_append` calls). No other code writes `corrections.jsonl`
    (`grep -rn "paths.corrections"`).
  - `matrix/decide.py:56-58` writes N `matrix` entries through N `ledger.decide_matrix` calls. By design each is its own
    change, undone on its own (module docstring). Leave it.
  - Chat logs do the same loop: `chat/sessions.py:99-102` (`append_events`, under `self.lock`) and
    `chat/headless.py:66-68`.
  - Undo and replay readers are unaffected: the file stays one JSON object per line, in the same order
    (`ledger/service.py:88-89` `log()`, `bid/build.py:184`, `domain/ledger.py` `live_entries`/`undone_ids`).
  - Cut line: `append_jsonl` opens with `"a"` and writes `json + "\n"`. A file that ends mid-line gets the new entry on
    the same line (reproduced above).
- **Decision check**: the ledger rules (module docstring; D 9.1 and 7.15 as cited there): every change is one line, and
  undo is exact. Both are kept: still one line per entry, now written together. D 15.6 (a failed log must not break the
  run) is unaffected.
- **Change**:
  1. `src/fact_extractor/store/fs.py`, `append_jsonl`: make it variadic. All values go in one write and one fsync, and
     the write starts on a fresh line when the file ends with a cut one.
     ```python
     def append_jsonl(path: Path, *values: Json) -> None:
         """Add lines to a JSON-lines file (created with its folder when missing): all of them in one write, flushed to
         disk once, so the lines of one operation land together. When the file ends with a line cut short (the process
         died while appending), the new lines start on a line of their own; the cut line stays damaged, and is skipped and
         reported by its readers, instead of taking the first new line with it."""
         if not values:
             return
         path.parent.mkdir(parents=True, exist_ok=True)
         data = "".join(json.dumps(v, ensure_ascii=False) + "\n" for v in values).encode("utf-8")
         with path.open("ab+") as f:
             f.seek(0, os.SEEK_END)
             if f.tell() > 0:
                 f.seek(-1, os.SEEK_END)
                 if f.read(1) != b"\n":
                     data = b"\n" + data
             f.write(data)
             f.flush()
             os.fsync(f.fileno())
     ```
     (In `"ab+"` mode, writes always go to the end. The `seek` only serves the one-byte read.)
  2. `src/fact_extractor/ledger/service.py`, `_append`: tag first, then write once. Keep the line count the same if you
     can (see Regenerate).
     ```python
     def _append(self, new: Sequence[Rec]) -> None:
         choice, run = self._tag
         for e in new:
             if (choice or run) and e.get("op") in team.CHOICE_OPS and not e.get("choice") and not e.get("run"):
                 entries.tagged(e, choice=choice, run=run)
         append_jsonl(self.bid.paths.corrections, *new)  # one operation, one write (a crash keeps all of it or none)
     ```
  3. `src/fact_extractor/chat/sessions.py:99-102`: `append_jsonl(self._file(sid), *events)` instead of the loop.
     `src/fact_extractor/chat/headless.py:66-68`: `append_jsonl(self.path, *events)`.
  4. Leave `_migrate` (two `_append` calls) alone. Each call is idempotent on the next run, and item 36 may delete
     `_migrate`.
  5. Remaining risk (say it in the commit message): a power cut in the middle of the one write can still keep the
     first lines of a batch. The heavier fix is a batch marker on each entry (`"batch": id, "of": n`), with replay
     ignoring an incomplete batch. That changes the log format the Java port reads, so it is not built.
- **Delete**: the per-entry loops in `_append`, `sessions.append_events` and `headless.append_events`.
- **Tests**:
  - `tests/foundation/test_store.py`, extend `test_jsonl_appends_and_reads_back_and_drops_a_torn_last_line`, or add
    `test_jsonl_appends_several_values_in_one_write_and_after_a_cut_line`. Monkeypatch `fact_extractor.store.fs.os.fsync`
    with a counter that calls the real one. `append_jsonl(p, {"n": 1}, {"n": 2})` gives one fsync and
    `read_jsonl(p) == [{"n":1},{"n":2}]`. Then write `'{"n": 3'` (cut), `append_jsonl(p, {"n": 4})`, and assert
    `read_jsonl(p, strict=False) == [{"n":1},{"n":2},{"n":4}]`. Failing first: today `{"n": 4}` is lost (red).
    `append_jsonl(p)` with no values creates no file.
  - `tests/ledger/test_ledger_service.py`, new `test_an_operation_of_several_entries_is_one_write` (item 41, "crash
    between multi-line appends"). On `ws`, make two edits to `f_b1`, then count `os.fsync` calls (monkeypatch
    `fact_extractor.store.fs.os.fsync` with a counting wrapper) around `ws.restore("f_b1")`. Assert exactly 1 fsync and
    that the log grew by 2 undo lines in order. Failing first: put back the per-entry loop in `_append` (2 fsyncs, red).
    Add the same check for `ws.resolve` on a raised conflict with two changes, via the file's existing `raise_it` helper
    (or one with `changes` in its options).
  - `tests/chat/` (the sessions test file; find it with `grep -rln "append_events" tests/chat`): one assertion that
    `append_events(sid, [e1, e2])` keeps both lines in order. This passes before and after, as a guard.
- **Regenerate**: Ayar `EXPECTED.md:39` cites `src/fact_extractor/ledger/service.py:226` `def apply_documents`. If
  `_append` changes length, re-point it. Run `uv run pytest tests/test_ayar_citations.py -q`. No openapi change.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/foundation tests/ledger tests/chat tests/bid/test_build.py tests/test_ayar_citations.py tests/architecture -q`
  passes; mypy adds no error; ruff clean.
- **Touches**: `src/fact_extractor/store/fs.py`, `src/fact_extractor/ledger/service.py`, `src/fact_extractor/chat/sessions.py`,
  `src/fact_extractor/chat/headless.py`, `tests/foundation/test_store.py`, `tests/ledger/test_ledger_service.py`,
  one chat sessions test file, and `.claude/skills/ayar/EXPECTED.md` (only if line 226 moved).
  **Must not touch**: `matrix/decide.py`, `_migrate`.
- **Order and collisions**: after item 2 (same file, `store/fs.py`). Item 20 (automatic change notice) will probably
  hook into `Ledger._append`. Land item 4 first; after item 20 there is one notify call after the `append_jsonl` line.
  Item 7 (attribution by source) reads the log and does not change `_append`. Item 19 edits `ledger/service.py` near
  `_picks` (`:411-427`). Whoever lands second re-checks the `:226` Ayar citation. Item 10 adds a method to
  `ledger/service.py` too; land 4 before 10.
- **Behaviour change**: none visible when nothing crashes. After a crash, an operation is kept whole far more often,
  and the first entry written after a cut line is no longer lost. Log format unchanged (Java port unaffected).
- **Open questions for the owner**: none (the batch marker is listed as not built).

---

### Item 10: A damaged line of the correction log is dropped silently   (size S · risk low)

- **Problem**: `ledger/corrections.jsonl` is read leniently. A damaged line in the middle is skipped with no trace, so
  if it held an undo, the change it undid is back in force, and nobody can tell why.
- **Verified**:
  - `ledger/service.py:88-89`: `log()` returns `read_jsonl(self.bid.paths.corrections, strict=False)` (the review said
    `:86`; it is `:89`). The build reads the same file the same way at `bid/build.py:184`. `store/fs.py:92-111`: with
    `strict` off, every damaged line is `continue`d; a cut last line is always dropped.
  - The existing place for this is the developer report. `GET /api/bids/{bid}/report` (`api/dev.py:46-54`) returns
    `DevReport` (`api/wire.py:1100-1105`), which is shown on the Developer page (`web/src/developer/Reports.tsx`
    `RunReport` and `Costs`). It has no problems list today. The Changes page has no place for it. The matrix
    `problems` list is matrix-only.
  - After item 4 a cut line is followed by intact lines, so it shows up as a damaged *middle* line. That is the case
    this item reports.
- **Decision check**: the `read_jsonl` docstring ("the correction log must stay readable, whatever happened to a line")
  and D 15.6 (a failed log must not break the run). Both are kept: reading stays lenient, and the damage is reported
  instead of refused.
- **Change**:
  1. `src/fact_extractor/store/fs.py`: split the scan out of `read_jsonl` so a reader can know which lines were skipped.
     ```python
     def scan_jsonl(path: Path) -> tuple[list[Json], list[int]]:
         """The values of a JSON-lines file and the numbers of its damaged lines, skipped. A last line cut short (the
         process died while appending) is dropped and not counted. A missing file has neither."""
         try:
             lines = path.read_text(encoding="utf-8").splitlines()
         except FileNotFoundError:
             return [], []
         out: list[Json] = []
         damaged: list[int] = []
         for n, line in enumerate(lines, start=1):
             if not line.strip():
                 continue
             try:
                 out.append(json.loads(line))
             except ValueError:
                 if n != len(lines):
                     damaged.append(n)
         return out, damaged


     def read_jsonl(path: Path, *, strict: bool = True) -> list[Json]:
         """(docstring as today)"""
         values, damaged = scan_jsonl(path)
         if strict and damaged:
             raise ValueError(f"{path.name}: line {damaged[0]} is not JSON")
         return values
     ```
     Export `scan_jsonl` from `store/__init__.py`. (`json.loads` returns `Any`; keep the `value: Json = json.loads(line)`
     annotation as today so mypy's no-Any rule holds.)
  2. `src/fact_extractor/ledger/service.py`: add, right after `log()`:
     ```python
     def damaged_lines(self) -> list[int]:
         """The numbers of the log's lines that are not JSON: skipped, so the change (or undo) each held is not in force."""
         return scan_jsonl(self.bid.paths.corrections)[1]
     ```
     Import `scan_jsonl` from `..store`.
  3. `src/fact_extractor/api/wire.py`, `DevReport`: add
     `problems: list[str]  # what is wrong on disk that a developer should look at: damaged lines of the change log`.
  4. `src/fact_extractor/api/dev.py`, `report`: add the list. Exact wording:
     ```python
     LOG_LINE = ("ledger/corrections.jsonl line {n} is damaged and is skipped: the change or undo written on it is not "
                 "in force. Repair the line by hand, or ask the person who made the change to make it again.")
     ...
     problems = [LOG_LINE.format(n=n) for n in ledger.damaged_lines()]
     return DevReport(..., problems=problems)
     ```
  5. Web: `web/src/api/blobs.ts` `Report` interface, add `problems: string[]`. In `web/src/developer/Reports.tsx`
     `RunReport`, when `r.problems.length > 0`, render them above the stats with the existing `InlineError` (title
     "Damaged files", the lines joined), or with a `<p className={styles.note}>` per line. Use an existing component or
     class; no inline styles (lint rule). This is optional: see open questions.
  6. Ayar: `.claude/skills/ayar/EVIDENCE.md`, in the ledger section (line 140 onward), add one sentence: the Developer
     page and `GET /api/bids/<bid>/report` `problems` name damaged log lines. Do not add a bash block, because those are
     executed by `tickets/check-evidence.sh`.
- **Delete**: the parsing loop inside `read_jsonl` (now in `scan_jsonl`).
- **Tests**:
  - `tests/foundation/test_store.py`, new `test_scan_jsonl_names_the_damaged_lines_and_not_a_cut_last_line`: write
    `'{"n":1}\nnot json\n{"n":3}\n{"n":'` and assert `scan_jsonl(p) == ([{"n":1},{"n":3}], [2])`. The existing
    `read_jsonl` test still passes (strict raises "line 2").
  - `tests/api/test_api_dev.py`, new `test_a_damaged_line_of_the_change_log_is_reported` (item 41, "damaged log line
    surfaced"): `bid, _, app = app_over(tmp_path)`; write `bid.paths.corrections` with a good line, `garbage`, and a
    good line; `GET {BID}/report`. Assert `r.json()["problems"] == [<LOG_LINE with n=2>]`. Failing first: return
    `problems=[]` (red).
  - Update `test_report_of_a_bid_with_no_documents` (`tests/api/test_api_dev.py:32-37`): the exact dict gains
    `"problems": []`.
  - Web (only if step 5 is built): a vitest test of the view helper if one is added (`web/src/lib/devView.ts`). The
    component itself is not tested (vitest runs in node).
- **Regenerate**: `PATH=/home/biswa/.local/node/bin:$PATH npm --prefix web run gen:types` (a new `DevReport` field).
  Ayar: adding `damaged_lines` after `log()` moves `ledger/service.py:226` `def apply_documents` (EXPECTED.md:39):
  re-point it.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/foundation tests/ledger tests/api/test_api_dev.py tests/api/test_api_openapi.py tests/test_ayar_citations.py tests/architecture -q`
  passes; mypy and ruff clean. Web, if touched: `PATH=/home/biswa/.local/node/bin:$PATH npm --prefix web run typecheck`,
  `... run lint`, `... test` all pass.
- **Touches**: `src/fact_extractor/store/fs.py`, `src/fact_extractor/store/__init__.py`, `src/fact_extractor/ledger/service.py`,
  `src/fact_extractor/api/wire.py`, `src/fact_extractor/api/dev.py`, `tests/foundation/test_store.py`,
  `tests/api/test_api_dev.py`, `web/openapi.json`, `web/src/api.gen.ts`, `.claude/skills/ayar/EXPECTED.md`,
  `.claude/skills/ayar/EVIDENCE.md`; optionally `web/src/api/blobs.ts` and `web/src/developer/Reports.tsx`.
  **Must not touch**: `bid/build.py` (it keeps reading leniently; the report is computed live, not at build time,
  because damage can happen after the build).
- **Order and collisions**: after items 2 and 4 (same `store/fs.py`, same `ledger/service.py`). Item 14 changes
  `web/src/api/blobs.ts`: if it lands first and `Report` becomes the generated type, skip the hand edit in step 5. Items
  14, 15 and 16 regenerate `openapi.json` too, so regenerate after each rebase.
- **Behaviour change**: the developer report gains `problems` (empty unless the log is damaged), and the Developer page
  shows them if step 5 is built. Replay is unchanged. Java port: one new field in the report.
- **Open questions for the owner**:
  - Show it on the Developer page, or only in the API and to Ayar? **Default: show it** (two lines in `RunReport`).
    The Developer page is where a developer looks first.
  - Should a damaged line also block writes until repaired? **Default: no** (D 15.6; the log must stay usable).

---

### Item 8: A stored reading reused by another bid carries and changes bid-specific data   (size L · risk med)

- **Problem**: a document's reading is stored once under (file name, file hash, pipeline version) and reused by *any*
  bid that holds the same file under the same name. That reading holds things that depend on the bid it was first read
  in. When a second bid has to run RELATE again, it rewrites the shared files in place, so the first bid's facts change
  without anything happening in it. When the second bid's earlier document has the same name but other content, RELATE
  is not run again and wrong relations are applied: in the repro, an unrelated fact is marked replaced.
- **Verified** (the bid-specific data in a stored result, and who writes it):

  | Stored in `_docs/<doc>/<result>/` | Depends on | Written by |
  | --- | --- | --- |
  | `relations.json` (`against`, `units` with targets `{doc_id, unit}`, `held_refs`, `ref_units`, `incomplete`) and the held-reference Q facts in `facts.json`, `report.json` `relate_calls` | the bid's earlier documents | `Reader._fresh` → `_save` (`bid/process.py:344-352`); **rewritten in place** by `relate_again` (`process.py:378-382`) |
  | `labels.json`, keys in `facts.json` | `known_keys(bid, no)`: the keys of the bid's *other* documents (`process.py:133-143`, passed at `:277`) | `_fresh` |
  | whether a section reference is held or made a Q fact | `holds_section_refs(manifest, d, pb)`: the bid's issue order (`process.py:116-130`, `:277`) | `_fresh` |
  | the `== block · kind` lines in the LABEL prompt (BLOCKS roles) | BLOCKS over the document, with `lineage` from the bid's manifest (`matrix/service.py:290-300`; `process.py:330-332`) | `_fresh`; the BLOCKS answer itself is per bid in `answers/matrix.json` |
  | `deal_id` on every fact, `meta.json`, `report.json` | the bid's manifest (`process.py:272`, `:288`) | `_fresh`; never rewritten by the build (`bid/build.py:65-80` `_stamp` leaves it), and shown through `ledger/replay.py:74` |

  - Reuse: `process.py:307-312` `found = None if fresh else self.store.find(key)` with
    `key = ResultKey(d.doc_id, d.sha256, version)`. `doc_id` is the file stem (`bid/intake.py:25-32`), so the same file
    name and bytes in two bids give the same key. It is intended and tested: `tests/bid/test_plan.py:232-247`
    ("the same file in another bid of the same runs folder" is "not charged"), and `bid/manifest.py:257-259` (results are
    kept on delete because "another bid may use them").
  - `needs_relate` (`process.py:146-159`) compares `set(relations["against"])` with the earlier documents' **IDs only**,
    so another bid's "RFP" with other content counts as the same document.
  - `relate_again` is the only code that writes into an existing result folder (`grep` for writes to `paths.facts`,
    `paths.relations` and similar: only `process.py:378-382`).
  - Both effects reproduced offline (scratch test above). Effect 1: bid B (CONTRACT + the same RFP + the same ADD1)
    rewrites A's addendum result, so `needs_relate(A)` goes from `[]` to `[1, 2]` and A's stored relations name a document
    A does not have. Effect 2: bid G (an RFP of other content named `RFP.pdf` + the same ADD1) makes 0 RELATE calls and
    flags its "The vendor must hold insurance." as `replaced` by the addendum.
  - The review's claim is right. One correction: relation targets are stored by `doc_id`, not by document number
    (`relate.py:351,389`), so a different numbering of the same documents in two bids does not by itself break them.
- **Decision check**:
  - D 0.6: store results and show them again rather than regenerate. This is the reason reuse exists.
  - D 2.19 and D 3.11: the key is document, content, pipeline and playbook version. It never included the bid.
  - D 7.28: every document is related against every earlier document in issue order; "a document whose earlier
    documents changed" is related again (`process.py:5-6`).
  - D 6.10: a held reference is decided by the manifest and settled when RELATE runs again.
  - D 2.23 and D 9.42: a buyer's base document is labelled with its BLOCKS roles.
  - D 1.15: picture readings are reused across bids on purpose. That is a separate store (`_pictures/`) and is not
    affected.
  - Migration: D 8.6 ("Stored bids are extracted again under the new pipeline instead of being re-keyed") and D 10.15
    ("Existing bids are deleted and read again ... no step carries them over"). The project does not migrate stored
    data; it deletes and reads again.
- **Change, step 8a (lands today, no owner decision needed; keeps reuse)**:
  1. **A shared reading is never rewritten.** New in `src/fact_extractor/bid/stored.py` (no Ayar citations there):
     ```python
     def used_elsewhere(bid: Bid, doc: BidDocument) -> bool:
         """Whether another bid names the stored result of `doc`: a reading is reused by every bid that holds the same file,
         so a change to it must not be written in place."""
         for other in bid.layout.bid_ids():
             if other == bid.bid_id:
                 continue
             try:
                 docs = Bid(bid.layout, other).manifest().documents
             except (OSError, ValueError):
                 continue
             if any(o.doc_id == doc.doc_id and o.result == doc.result for o in docs):
                 return True
         return False
     ```
     In `src/fact_extractor/bid/process.py`, `Reader.relate_again`: replace lines 378-382 with a call to a new method,
     so the function stays within the shape limits:
     ```python
     def _keep_related(self, d: BidDocument, found: Stored, *, facts: list[Rec], report: Rec, rel: Rec) -> None:
         """Store what RELATE answered again. A result another bid also names is left as it is: this bid gets its own copy
         with the new answers (a new result, which its manifest then names), so one bid's documents never change another's."""
         meta = read_json_or(found.paths.meta, {})
         head: Rec = meta if isinstance(meta, dict) else {}
         if not used_elsewhere(self.bid, d):
             write_json(found.paths.facts, as_list(facts))
             write_json(found.paths.report, report)
             write_json(found.paths.relations, rel)
             write_json(found.paths.meta, {**head, "facts": len(facts)})
             return
         documents: dict[str, Json] = {"units": as_list(found.unit_rows()), "labels": as_list(found.labels()),
                                       "facts": as_list(facts), "report": report, "relations": rel}
         if found.alignment():
             documents["alignment"] = found.alignment()
         key = ResultKey(d.doc_id, d.sha256, text(head, "version"))
         saved = self.store.save(key, meta={**head, "facts": len(facts), "copied_from": d.result}, documents=documents,
                                 source=(d.file_name, self.bid.data(d)))
         self._mark(d.no, result=saved.result_id)
     ```
     (`store.save` overwrites `doc_id`, `sha256`, `version`, `created`, `source_name` and `source_file` in the meta it
     is given. `Stored` and `used_elsewhere` are imported from `.stored`. `relate_again` passes `found` from its
     existing `stored_of` call.)
  2. **RELATE answers are stale when an earlier document's file differs, not only its ID.** In `bid/process.py`:
     ```python
     def earlier_files(bid: Bid, m: Manifest, doc: BidDocument) -> Rec:
         """The documents RELATE reads `doc` against now, each with the SHA-256 of its file: an answer made against other
         files (another bid's documents of the same names) is stale."""
         shas = {x.doc_id: x.sha256 for x in m.documents}
         return {e.doc.doc_id: shas.get(e.doc.doc_id, "") for e in earlier_documents(bid, m, doc)}


     def _stale(rel: Rec, want: Rec) -> bool:
         files = rel.get("against_sha256")
         if isinstance(files, dict):
             return files != want
         have = rel.get("against")  # stored before the files were kept: compared by document ID, as then
         return not isinstance(have, list) or set(strs({"v": have}, "v")) != set(want)
     ```
     `needs_relate` uses `if _stale(s.relations(), earlier_files(bid, m, d)): out.append(d.no)` in place of its two
     lines. Docstring: "...against other documents, or other files of the same names, than the documents now before
     them...". In `Reader._relate`, keep the answer's files:
     ```python
     out = await relate.relate(job, self.client, config_for(pb, self.opts))
     out["against_sha256"] = earlier_files(self.bid, m, d)
     return out
     ```
     (`relate_again` with `only_incomplete` goes through `_relate` too, so the field is refreshed there as well.)
     Add `earlier_files` to `__all__`.
  3. Docs: in `docs/DECISIONS.md` D 7.28, add a dated sub-bullet (an indented `- ` line, so no entry number moves): "A
     stored RELATE answer keeps the file hash of each document it was read against (`against_sha256`). It is asked again
     when an earlier document's file differs, not only its name. A reading another bid also uses is never rewritten:
     the bid that relates it again gets its own copy (`copied_from`) (2026-12-xx)." In `store/layout.py`'s docstring,
     nothing changes (same files).
- **Change, step 8b (later; needs the owner)**: the labelling-time inputs (`known_keys`, `holds_section_refs`, the
  BLOCKS roles, `deal_id`) cannot be fixed by relating again. Options:
  - **(recommended) Results belong to the bid that read them.** The index row and `meta.json` gain `bid_id`.
    `ResultStore.find` and `latest` take the bid and match it. Rows without `bid_id` (all of today's) are matched by no
    new bid. Existing bids keep working unchanged, because they open their results through the manifest's `result`
    (`stored_of`), not the index. Per D 8.6 and D 10.15 there is no migration code: an old bid that needs re-reading is
    deleted and read again. Same-bid reuse (the CLI's `extract FILE`, which finds its own one-document bid,
    `cli.py:98-111`) keeps working. What is lost is cross-bid reuse, so the same file in two bids is read and paid for
    twice. That reverses `tests/bid/test_plan.py:232-247` and the `delete_bid` docstring. `delete_bid` could then delete
    the bid's results, but leave that for later. Once nothing is shared, step 8a's `used_elsewhere` branch is dead
    except for legacy data. Remove it when the owner confirms old bids are re-read.
  - (heavier) Keep cross-bid reuse but record the labelling inputs in `meta.json`
    (`deal_id`, `hold_section_refs`, a hash of `known_keys`, a hash of the role lines) and reuse only on an exact match.
    The roles are a fresh model answer and `known_keys` changes whenever the bid reads another document, so a match
    would be rare. Much more code for little reuse. Not recommended.
- **Delete** (8a): the in-place block at `process.py:378-382` moves into `_keep_related`; nothing else goes dead.
- **Tests** (8a), in `tests/bid/test_relate.py` (it already has `handler`, `RFP_PDF`, `ADD_PDF` and `make_bid`; copy
  the two scratch tests into it, replacing their prints with assertions):
  - `test_a_second_bid_that_relates_a_shared_reading_again_gets_its_own_copy`. Bid A reads RFP + ADD1. Bid B (named
    "Beta", `deal_id` "deal-b") holds CONTRACT (dated before), the same RFP and the same ADD1, and runs
    `reader(b, ScriptedClient(handler)).run(None)` with `failed == []`. Assert: A's addendum result folder is unchanged
    (`relations()["against"] == ["RFP"]`, `process.needs_relate(a) == []`); B's addendum `result` differs from A's; B's
    relations have `against == ["CONTRACT", "RFP"]`; B's meta `copied_from` is A's result ID; and B's units equal A's.
    Failing first: make `used_elsewhere` return `False`. A's relations then become `["CONTRACT", "RFP"]` (red; this is
    the scratch repro).
  - `test_an_earlier_document_of_the_same_name_but_other_content_is_related_again`. Bid A as above. Bid G holds
    `pdf("The vendor must hold insurance.", "Proposals are due July 1, 2026.", step=60)` as `RFP.pdf` and the same
    ADD1. After `run`, assert: G's addendum relations have
    `against_sha256 == {"RFP": <G's RFP sha256>}`; no fact of G's build has `"replaced"` in its flags; A's result is
    untouched. Failing first: make `_stale` compare IDs only. Then G's "The vendor must hold insurance." is replaced (red).
  - `test_an_answer_stored_before_files_were_kept_is_compared_by_id`: take a stored result and delete `against_sha256`
    from its `relations.json`. Assert `needs_relate(bid) == []` when the IDs match.
  - Existing tests that must still pass unchanged: `test_a_document_added_before_an_extracted_addendum_makes_its_relations_stale`
    (`test_relate.py:250`), `test_plan.py:232` (cross-bid reuse is unchanged in 8a),
    `tests/api/test_api_jobs.py::test_an_earlier_document_added_later_makes_the_others_relate_again`.
- **Regenerate**: no openapi or prompt change (the RELATE prompt is untouched; `against_sha256` is not sent to the
  model). Ayar: `bid/process.py` is cited at `:315-316` (`status="failed"`, TICKETS.md:209), `:322`
  (`status="extracting"`, TICKETS.md:220) and `:325-326` (`the document has no text`, TICKETS.md:18, EXPECTED.md:21).
  Step 8a adds lines above them (`earlier_files`, `_stale`), so re-point all four, then run
  `uv run pytest tests/test_ayar_citations.py -q`. Ayar's `EVIDENCE.md:80` jq (`{playbook, against, incomplete,
  held_refs}`) still works; optionally add `against_sha256`.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/bid tests/api/test_api_jobs.py tests/api/test_api_jobs_planner.py tests/foundation tests/test_ayar_citations.py tests/architecture -q`
  passes (the golden suite too: `uv run pytest tests/golden -q`); mypy and ruff clean; both new tests turn red under
  their breaks.
- **Touches** (8a): `src/fact_extractor/bid/process.py`, `src/fact_extractor/bid/stored.py`, `tests/bid/test_relate.py`,
  `docs/DECISIONS.md`, `.claude/skills/ayar/TICKETS.md`, `.claude/skills/ayar/EXPECTED.md`.
  **Must not touch**: `bid/relate.py` (the record shape is set in `process._relate`), `store/results.py` (item 2's),
  `bid/manifest.py` (several Ayar citations).
- **Order and collisions**: after item 2 (the copy goes through `store.save` and needs its lock and cleanup). Item 33
  (drop the trial modes) edits `process.Options`, `config_for` and the key at `process.py:294,307`: different functions,
  but the same Ayar citations move, so whoever lands second re-points them. Item 17 (reading wired three times) changes
  how `Reader` is built in `api/jobs.py`, `cli.py` and `scripts/rebuild_bid.py`, not `relate_again` or
  `needs_relate`. Step 8b changes `ResultStore.find` and `latest` (item 2's file) and `cli.py:run_extract`; it collides
  with items 33 and 38 (the golden recordings use the index). Do 8b after both have been decided.
- **Behaviour change** (8a):
  - A bid no longer changes when another bid relates a shared reading again. The bid that relates gets its own copy:
    its document's `run` (result ID) changes. Its matrix's BLOCKS answer for that document then reads as stale and is
    asked again on the next draft, but only for a buyer document. Its cards' answer hash ("documents read") changes, so
    cards are written again.
  - A reused reading whose earlier documents share names but not content is related again (RELATE calls). The plan's
    `relate_again` list shows it before the run, so the estimate includes it.
  - `relations.json` gains `against_sha256`, and a copied result's `meta.json` gains `copied_from`. Java port: two new
    fields and the file-hash rule.
  - Nothing changes for a bid whose readings no other bid uses.
- **Open questions for the owner**:
  - Step 8b: give up cross-bid reuse (results belong to one bid)? **Default: yes**, because a reading depends on its
    bid (keys, held references, roles, deal). The cost is a second read of a file that sits in two bids, which is rare.
  - Answers stored before `against_sha256` existed: compare by ID (as now), or treat them as stale (RELATE runs again
    for every extracted document of every bid on its next read, which costs tokens)? **Default: compare by ID**; bids
    with doubtful readings are deleted and read again (D 10.15).

---

### Item 24: The event loop blocks on file reads and on the bid lock (first safe step)   (size S now, M later · risk low now)

- **Problem**: most route handlers are `async def` and do their file reads, ledger replays and lock waits directly on
  the event loop. While one runs, every other request waits. `GET /api/bids` replays every bid's ledger, and a ledger
  read waits on `bid.lock`, which a reading job holds for the whole `build()`. So the Bids page (and every other
  request) can stall while any bid is being built. Finished jobs are also kept in memory forever.
- **Verified**:
  - `api/bids.py:80-82`: `list_all` calls `summary_of` for every bid; `summary_of` (`:68-77`) calls
    `svc.ledgers.of(bid).state()` (replay under `bid.lock`, `ledger/service.py:101-110`) and `_moved_line` →
    `document_changes()` (under the lock).
  - `api/briefing.py:103-110`: `briefing_route` → `briefing()` → `_bid_rows` → `document_rows(ledger)` for every bid,
    on the loop.
  - `api/changes.py:76-86`: `undo` calls `ledger.undo`, which for a `reject_relation` entry calls `_rebuild()`, a full
    `build(bid)` under the lock (`ledger/service.py:190-191`), on the loop. The due switch (`switch_due`) takes
    `bid.lock` on the loop.
  - `bid/build.py:174-193`: `build()` holds `bid.lock` throughout. It is called from the job thread by `settle`
    (`bid/process.py:448,457,473`).
  - Existing pattern: `api/relations.py:35,43` `await asyncio.to_thread(ledger.reject_relation, ...)`;
    `api/bids.py:103` `await asyncio.to_thread(build, bid)`.
  - `bid/jobs.py:58,64-66`: `self._jobs[job.id] = job`, never removed. `running()` and `running_job()` (`:108-115`)
    scan all of them. The web already treats an unknown job as gone (`web/src/api/queries.ts:63-73`, `isGone` on 404).
  - Full list of `async def` route handlers with no `await` (they run wholly on the loop), from an AST scan
    (`/tmp/claude-1000/s/143184727956/scratchpad/handlers.txt`, 81 handlers): arrangement.py:39,44,57,65,87;
    bids.py:23,81,86,94; briefing.py:104; cards.py:101,108,116,137,159,166,182; changes.py:71,77; chat.py:33,38,44,50,75,87,
    93,103,112,121,131,140,149,182; conflicts.py:69,76,107; dev.py:47; documents.py:72; exhibits.py:97,123;
    facts.py:67,82,94,124,131; home_chat.py:64,69,80; jobs.py:105,116; matrix.py:68,81,89; outlines.py:77,83,92,107;
    overview.py:37,50,63,68,80; static.py:23; values.py:33,39. Those with `LedgerDep` replay the ledger.
- **Decision check**: none found (`grep -n "to_thread\|event loop\|threadpool" docs/DECISIONS.md`: no entry;
  `docs/review-2026-12-02-todo.md:108-110` B5 used `to_thread` for the picture reader the same way).
- **Change (first safe step)**: only the cross-bid reads, the route that can rebuild, and job pruning. Nothing whose
  writes are not already under a lock moves off the loop.
  1. `src/fact_extractor/api/bids.py`:
     ```python
     def summaries(svc: Services) -> list[BidSummary]:
         """Every bid's line on the Bids list. Reads every ledger, each under its bid's lock: run it off the event loop."""
         return [summary_of(svc, row) for row in list_bids(svc.layout)]


     @router.get("/api/bids")
     async def list_all(svc: Svc) -> list[BidSummary]:
         return await asyncio.to_thread(summaries, svc)
     ```
  2. `src/fact_extractor/api/briefing.py`, `briefing_route`: `return await asyncio.to_thread(briefing, svc, start, now)`;
     add `import asyncio`.
  3. `src/fact_extractor/api/changes.py`, `undo`: run the ledger and manifest work in a thread, and keep the change
     notice on the loop (`notify_change` reaches the card runner, which is not thread-safe).
     ```python
     if change_id == DUE_ID:
         await asyncio.to_thread(switch_due, bid, ledger)
         svc.holder.notify_change(ledger)
         return Ok()
     ...
     await asyncio.to_thread(ledger.undo, change_id, source="ui", on_overview=lambda record: arrange_ops.undo(bid, record))
     svc.holder.notify_change(ledger)
     ```
     Add `import asyncio`. `arrange_ops.undo` takes `bid.lock` itself (`summaries/arrange_ops.py:93-213`), so it is safe
     in a thread.
  4. `src/fact_extractor/bid/jobs.py`: forget finished jobs after an hour.
     ```python
     KEEP_FINISHED = 3600.0  # seconds a finished job is still answered (the page asks every second until it ends)
     ...
     def __init__(self, *, keep: float = KEEP_FINISHED) -> None:
         self._jobs: dict[str, Job] = {}
         self._queues: dict[str, queue.Queue[tuple[Job, Work]]] = {}
         self._lock = threading.Lock()
         self._keep = keep

     def _forget_old(self) -> None:
         """Drop the jobs that ended more than `keep` seconds ago; called under the lock. A running job is never dropped."""
         cut = time.monotonic() - self._keep
         for job_id in [j.id for j in self._jobs.values() if j.ended is not None and j.ended < cut]:
             del self._jobs[job_id]
     ```
     Call `self._forget_old()` as the first line inside `with self._lock:` in `submit`. Put the constant *below* the
     class docstring area, or accept that lines move and re-point the Ayar citation (see Regenerate).
- **Change (later step, not now)**: turn the remaining no-await handlers in the list above into plain `def` handlers
  (FastAPI runs them in its thread pool), or wrap them in `to_thread`. Today the event loop serialises every handler,
  and some writers rely on that without a lock. Before moving them, audit each writer that does not take `bid.lock`: the
  overview layout (`summaries/layout.py` `save` via `api/overview.py:68-80`), card definitions (`api/cards.py:108-137`),
  chat outputs (`api/chat.py:38,87,93`), outline clear (`api/outlines.py:107`) and the home chat store. Do this after
  item 20 (change notice) and item 19 (due switch), which rewrite several of those handlers.
- **Delete**: nothing.
- **Tests**:
  - `tests/api/test_api_bids.py`, new `test_the_bids_list_does_not_hold_up_other_requests_while_a_bid_is_locked`. Make
    a built bid with `ledger_kit.make_bid(tmp_path, FACTS, runs=root)` and an app over `root` (the `apikit` helpers the
    file already uses). Start a thread that does `with bid.lock:` → `held.set()`, waits on `release` (timeout 1.0 s), sets
    `state["released"] = True`, then leaves. In the test: `await asyncio.to_thread(held.wait, 2)`;
    `listing = asyncio.create_task(c.get("/api/bids"))`; `await asyncio.sleep(0)`; `r = await c.get("/api/status")`;
    assert `r.status_code == 200 and not state["released"]` (status answered while the lock was still held). Then
    `release.set()` and assert `(await listing).status_code == 200`. Failing first: put back the synchronous `list_all`.
    The loop then blocks in `state()` until the thread gives up after 1 s, so `released` is already `True` when status
    answers (red). It is deterministic, with no `sleep`-based race on the assertion.
  - `tests/bid/test_jobs.py` (new file; `Jobs` has no unit test file of its own today):
    `test_a_finished_job_is_forgotten_after_the_keep_time_and_a_running_one_never`. Use `Jobs(keep=60)`. Submit a job
    that returns `Outcome("ok", "")` and wait until `get(id).status == "done"`. Set `job.ended = time.monotonic() - 61`
    and submit a blocking job (an `Event`). Assert `get(old) is None` and `get(new)` is running. Release, then assert
    that a job finished 10 s ago is still answered. Failing first: remove the `_forget_old()` call (red).
  - Existing: `tests/api/test_api_jobs.py` (queueing, 404 for an unknown job), `tests/api/test_api_changes.py`,
    `tests/api/test_api_briefing.py`, `tests/api/test_api_bid_summary.py` must pass unchanged.
- **Regenerate**: no openapi change (no docstring or model change; check with `tests/api/test_api_openapi.py`). Ayar:
  `bid/jobs.py:70-71` `an earlier job of this bid is running` (TICKETS.md:225) moves when lines are added above it:
  re-point it. `api/changes.py:18` `DOC_PREFIX` (EXPECTED.md:38) moves by one with `import asyncio`: re-point it. Run
  `uv run pytest tests/test_ayar_citations.py -q`.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api/test_api_bids.py tests/api/test_api_bid_summary.py tests/api/test_api_briefing.py tests/api/test_api_changes.py tests/api/test_api_changes_overview.py tests/api/test_api_jobs.py tests/bid/test_jobs.py tests/api/test_api_openapi.py tests/test_ayar_citations.py tests/architecture -q`
  passes; mypy and ruff clean; the two new tests turn red under their breaks.
- **Touches**: `src/fact_extractor/api/bids.py`, `src/fact_extractor/api/briefing.py`, `src/fact_extractor/api/changes.py`,
  `src/fact_extractor/bid/jobs.py`, `tests/api/test_api_bids.py`, `tests/bid/test_jobs.py` (new),
  `.claude/skills/ayar/TICKETS.md`, `.claude/skills/ayar/EXPECTED.md`.
  **Must not touch**: the other routers (the later step); `api/services.py`.
- **Order and collisions**: item 19 moves the due switch out of `api/changes.py` and may move the helpers
  `briefing.py` imports from `bids.py` and `changes.py`. Item 20 replaces the manual `notify_change` calls. If 19 and
  20 land first, step 3 is just the `to_thread` around whatever `undo` calls then, and the notice may already be
  automatic. In that case make sure item 20's notice is delivered on the loop (`loop.call_soon_threadsafe`), because
  `ledger.undo` will now run in a thread. Steps 1, 2 and 4 do not collide.
- **Behaviour change**: none in what the API returns. Requests no longer wait for a bid being built while the Bids list
  or the briefing loads. A finished job is answered for one hour, then `GET /api/jobs/{id}` is 404 "no such job" (the
  web already treats that as gone). Java port: the job retention time.
- **Open questions for the owner**: one hour of retention for finished jobs? **Default: one hour** (the page polls
  every second and stops at `done` or `failed`).

---

### Item 41 (Part A's share): where each test lives

| Test asked for | Where | Item |
| --- | --- | --- |
| two concurrent `ResultStore.save` | `tests/foundation/test_store.py::test_two_saves_at_once_both_stay_in_the_index` (+ `..._never_removes_another_result_...`) | 2 |
| matrix draft during a read | `tests/api/test_api_matrix.py::test_draft_while_the_bid_is_being_read_is_409_and_asks_nothing` (+ `tests/bid/test_matrix.py::test_two_writers_of_the_matrix_file_keep_both_changes`) | 3 |
| manifest writers | `tests/bid/test_manifest.py::test_two_threads_changing_the_manifest_keep_both_changes` (guard; same-process only) | 3 |
| crash between multi-line appends | `tests/ledger/test_ledger_service.py::test_an_operation_of_several_entries_is_one_write`, `tests/foundation/test_store.py::test_jsonl_appends_several_values_in_one_write_and_after_a_cut_line` | 4 |
| damaged log line surfaced | `tests/api/test_api_dev.py::test_a_damaged_line_of_the_change_log_is_reported`, `tests/foundation/test_store.py::test_scan_jsonl_names_the_damaged_lines_and_not_a_cut_last_line` | 10 |

Every concurrency test uses an `Event` with a short `join(timeout=...)`, not a `Barrier`. A barrier deadlocks once the
lock is in place.

### File map

| File | Items |
| --- | --- |
| src/fact_extractor/store/fs.py | 2, 4, 10 |
| src/fact_extractor/store/__init__.py | 2, 10 |
| src/fact_extractor/store/layout.py | 2 |
| src/fact_extractor/store/results.py | 2 |
| src/fact_extractor/matrix/service.py | 3 |
| src/fact_extractor/api/matrix.py | 3 |
| src/fact_extractor/ledger/service.py | 4, 10 |
| src/fact_extractor/chat/sessions.py | 4 |
| src/fact_extractor/chat/headless.py | 4 |
| src/fact_extractor/api/wire.py | 10 |
| src/fact_extractor/api/dev.py | 10 |
| src/fact_extractor/bid/process.py | 8 |
| src/fact_extractor/bid/stored.py | 8 |
| src/fact_extractor/api/bids.py | 24 |
| src/fact_extractor/api/briefing.py | 24 |
| src/fact_extractor/api/changes.py | 24 |
| src/fact_extractor/bid/jobs.py | 24 |
| web/openapi.json, web/src/api.gen.ts (regenerated) | 3, 10 |
| web/src/api/blobs.ts, web/src/developer/Reports.tsx (optional) | 10 |
| docs/DECISIONS.md | 8 |
| .claude/skills/ayar/EXPECTED.md | 4, 8, 10, 24 |
| .claude/skills/ayar/TICKETS.md | 8, 24 |
| .claude/skills/ayar/EVIDENCE.md | 10 |
| tests/foundation/test_store.py | 2, 4, 10 |
| tests/bid/test_matrix.py | 3 |
| tests/bid/test_manifest.py | 3 |
| tests/api/test_api_matrix.py | 3 |
| tests/ledger/test_ledger_service.py | 4 |
| tests/chat/(sessions test file) | 4 |
| tests/api/test_api_dev.py | 10 |
| tests/bid/test_relate.py | 8 |
| tests/api/test_api_bids.py | 24 |
| tests/bid/test_jobs.py (new) | 24 |

### Suggested commits

One subagent at a time, each committed before the next (memory: one builder at a time). The repo's style is a plain
sentence that says what is now true.

1. `The matrix file is written under the bid's lock; drafting waits until the bid is read (409)`: item 3, with the
   matrix, manifest and API tests.
2. `Two readings saved at once both stay in the results index; a failed save removes only its own folder`: item 2.
3. `One operation's ledger entries are written in one append; a line cut by a crash no longer swallows the next`: item 4.
4. `The developer report names damaged lines of the change log`: item 10 (the API, then the optional web lines in the
   same commit).
5. `A reading another bid uses is copied, not rewritten, when RELATE runs again; RELATE answers compare file hashes`:
   item 8 step 8a, with the DECISIONS 7.28 sub-bullet and the Ayar re-points.
6. `The Bids list, the briefing and Undo run off the event loop; finished jobs are forgotten after an hour`: item 24
   first step (after items 19 and 20 if they are close to landing; otherwise land it and let them rebase).
7. (later, after the owner's answer) `Stored readings belong to the bid that read them`: item 8 step 8b.
