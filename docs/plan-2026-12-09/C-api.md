## Part C: API and server

Planner: Part C (items 36-API, 15, 16, 41-API, 5, 21b, 21c, 19, 18-server, 14-server, 17, 20). Read-only; nothing in the repo was
changed. Line numbers checked at e247145 on 2026-12-09.

Common commands (every item):

- Python tests: `OPENAI_API_KEY= uv run pytest <paths> -q` (never call a model; `env -u` is not enough).
- Types: `OPENAI_API_KEY= uv run mypy` (config in pyproject: strict, disallow_any_explicit, disallow_any_decorated; item 9
  must have landed for "clean" to mean 0 errors; until then "no new errors": compare with `git stash`-free baseline
  `uv run mypy 2>&1 | tail -1` taken before the change).
- Architecture: `OPENAI_API_KEY= uv run pytest tests/architecture -q`.
- Ruff is not installed (`uv run ruff` fails; item 27 adds it). Check unused imports by eye or with
  `uv run python -m pyflakes` only if it is already installed; do not download tools.
- Node is not on PATH as `npm`: prefix web commands with `PATH=/home/biswa/.local/node/bin:$PATH` (start.sh does the same
  lookup). Schema + types: `PATH=/home/biswa/.local/node/bin:$PATH npm --prefix web run gen:types` (runs
  `scripts/openapi.py openapi.json` then `web/scripts/gen-types.mjs`; the latter fetches openapi-typescript@7.13.0 with
  `npm exec --yes` into a temp folder). Then `npm --prefix web run typecheck`, `npm --prefix web test`, `npm --prefix web run build`.
- Ayar citations: `OPENAI_API_KEY= uv run pytest tests/test_ayar_citations.py -q`. There is no generator: when it fails, open the
  cited file, find the quoted text and edit the line numbers in `.claude/skills/ayar/{SKILL,TICKETS,EXPECTED}.md` by hand
  (read the code again first: the behaviour may have moved with it).
- Do not touch `web/e2e/{helpers.ts,outline-live.spec.ts,server.py}` or the four untracked specs: another session's work.

---

### Item 36 (API part): unused imports, the run-record route, wire fields the web never reads   (S · low)

- **Problem**: two unused imports in `api/conflicts.py`; one route and four wire fields have no web reader.
- **Verified**:
  - `src/fact_extractor/api/conflicts.py:13` `from ..domain.records import Rec, rec_list, sub, text` and `:15`
    `from ..ledger import BadRequest, Ledger, NotFound`: `rec_list` and `BadRequest` each appear once in the file (the import).
    Checked with `grep -c "\brec_list\b"` = 1, `grep -c "\bBadRequest\b"` = 1. (The review said "x2": correct, these two.)
  - `GET /api/bids/{bid}/conflicts/{id}/runs/{run_id}` (`api/conflicts.py:106-112`): no caller in `web/src` (the run comes
    embedded in `ConflictView.run`); tested in `tests/api/test_api_conflict_run.py`; recorded in DECISIONS 9.54 ("`GET
    .../conflicts/{id}/runs/{run_id}` gives the record") and `docs/WEB_UI.md:238`.
  - `FactView.group_kind/group_title` (`api/wire.py:729-730`): written by `bid/group.py:86`, read by `ledger/listing.py:145`
    (item titles), `bid/pairs.py:102`, `ledger/service.py:346` (ungroup). `FactView` is an `Open` model (extra="allow"): removing
    the two declarations would NOT stop them being sent, only drop them from the schema.
  - `SessionsDeleted.chat_cleared` (`api/wire.py:1097`): written by `chat/sessions.py:128,138`; web never reads it.
  - `ArrangementView.planned_by/planned_at` (`api/wire_overview.py:33-34`): `planned_by` is the server's own test
    (`summaries/arrangement.py:33,55`), `planned_at` is when the layout was made; web reads neither (only its test fixture).
- **Decision check**: DECISIONS 9.54 (the runs route); 14.14 ("routes the UI no longer calls" were removed, 2026-11-25).
- **Change**:
  1. `api/conflicts.py`: drop `rec_list` and `BadRequest` from the two imports. (After item 19 lands, `JSONResponse`,
     `checked_picks`, `clash_sentence` also go: see item 19.)
  2. Keep the runs route (recommended). Reasons: a recorded decision names it; it is the only way to read a run of an answer
     taken back (the conflict view drops those), which Ayar and a developer need; 7 lines. If the owner says drop: delete the
     route and `run_view`'s other caller stays; delete `tests/api/test_api_conflict_run.py` cases that call it, the WEB_UI row,
     and amend DECISIONS 9.54 with a dated line.
  3. Keep all four wire fields (recommended): `group_*` are part of the stored fact (dropping the declaration changes nothing
     on the wire); `chat_cleared` and `planned_at` are true facts a developer/Ayar reads; `planned_by` is the server's marker.
     None is obsolete.
- **Delete**: the two imports.
- **Tests**: none new (pure deletion). Failing-first: n/a.
- **Regenerate**: nothing.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api/test_api_conflicts.py tests/api/test_api_conflict_run.py -q` green;
  mypy no new errors.
- **Touches**: `src/fact_extractor/api/conflicts.py`. **Must not touch**: wire.py, wire_overview.py, chat/sessions.py.
- **Order and collisions**: item 19 rewrites the same import block of `api/conflicts.py`; do 36 first or fold into 19.
- **Behaviour change**: none.
- **Open questions**: keep the runs route and the four fields? Default: keep all.

---

### Item 15: openapi.json declares 422 on 76 operations; the app answers 400   (S · low)

- **Problem**: the schema (and so `api.gen.ts`) promises a 422 `HTTPValidationError` body that the app never sends; the real
  refusal is 400 `{"detail": "invalid request: ..."}` (and 404/409/413 `{"detail": ...}`), which is declared nowhere.
- **Verified**: `src/fact_extractor/api/errors.py:31-35` turns `RequestValidationError` into
  `JSONResponse({"detail": f"invalid request: {where} {msg}"}, status_code=400)`. Counted in the committed schema:
  responses `{'200': 79, '422': 76, '409': 1, '204': 1}`. FastAPI 0.165.0 adds 422 only when no `"422"`, `"4XX"` or `"default"`
  response is declared (`fastapi/openapi/utils.py:509-514`). **Reproduced** in the scratchpad (monkeypatching
  `FastAPI.__init__` to pass `responses={"4XX": {"model": Refusal}}`): result `{'200': 79, '4XX': 80, '409': 1, '204': 1}`,
  `HTTPValidationError` and `ValidationError` schemas gone, `Refusal` present, the answer route keeps its own `409:
  ClashRefusal`. The web reads only `body.detail` as a string (`web/src/api/http.ts:13`) and references neither 422 nor
  `HTTPValidationError` (grep of `web/src` outside `api.gen.ts`: no hits).
- **Decision check**: DECISIONS 14.13 (openapi-typescript types); 15.12 (facade names: not affected; `fact_extractor.api` package
  exports are unchanged). `grep -n "422\|openapi" docs/DECISIONS.md`: nothing else.
- **Change**:
  1. `api/wire.py`, after `class Ok` (section "responses"), add:
     ```python
     class Refusal(Wire):
         """Every refusal: 400 for what was sent, 403 for a request from elsewhere, 404, 409, 413; its words are in `detail`."""

         detail: str
     ```
  2. `api/app.py` `create_app`: `app = FastAPI(title="fact-extractor", docs_url=None, redoc_url=None,
     responses={"4XX": {"model": Refusal, "description": "Refused: the reason is in `detail`"}})` and import `Refusal` from
     `.wire`. One declaration covers every operation (the static catch-all is `include_in_schema=False`).
  3. `api/errors.py` docstring: say the shape is `wire.Refusal`, declared once as `4XX` in `create_app`.
- **Delete**: nothing in code; `HTTPValidationError`/`ValidationError` leave `web/openapi.json` and `api.gen.ts` by regeneration.
- **Tests** (`tests/api/test_api_openapi.py`, existing file):
  - `test_no_operation_declares_422_and_every_one_declares_the_refusal`: load `web/openapi.json`; for every operation assert
    `"422" not in responses` and `responses["4XX"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/Refusal"}`;
    assert `"HTTPValidationError" not in components.schemas`.
  - `test_a_malformed_body_is_a_400_in_the_declared_shape` (uses the shared `c` fixture from `tests/conftest.py:127`):
    `r = await c.post("/api/bids", json={"name": 5})` → `r.status_code == 400`, `Refusal.model_validate(r.json())` passes,
    `r.json()["detail"].startswith("invalid request: name")`; and `json={"name": "x", "bogus": 1}` → 400 (extra forbidden).
  - Tighten the two tests that accept either: `tests/api/test_api_bid_summary.py:70` and `tests/api/test_api_overview.py:147`
    `assert r.status_code in (400, 422)` → `== 400`.
  - Failing-first: remove the `responses=` argument → the first test fails (422 back); change `_invalid` to 422 → the second.
- **Regenerate**: `PATH=/home/biswa/.local/node/bin:$PATH npm --prefix web run gen:types` (rewrites `web/openapi.json` and
  `web/src/api.gen.ts`); `tests/api/test_api_openapi.py::test_the_committed_schema_is_the_apps_schema` pins it. Generated
  type for the web planner: `components["schemas"]["Refusal"]` = `{ detail: string }`; each operation gets
  `responses: { 200: ...; "4XX": { content: { "application/json": components["schemas"]["Refusal"] } } }`.
  `docs/WEB_UI.md:208-209`: "a refusal is `{"detail": "..."}` (`wire.Refusal`, declared once for every route as `4XX`)".
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api -q` green; `npm --prefix web run typecheck`, `npm --prefix web test`,
  `npm --prefix web run build` pass (the web does not use the 422 types, so nothing in web/src should need a change).
- **Touches**: `api/app.py`, `api/wire.py`, `api/errors.py` (docstring), `tests/api/test_api_openapi.py`,
  `tests/api/test_api_bid_summary.py`, `tests/api/test_api_overview.py`, `web/openapi.json`, `web/src/api.gen.ts`, `docs/WEB_UI.md`.
  **Must not touch**: any web source besides the generated file.
- **Order and collisions**: 14 and 18 also regenerate the schema; land 15 first so their diffs show only their own fields.
  16 edits `errors.py` (same file, different functions). 5 adds a 403 that the `4XX` already covers.
- **Behaviour change**: none at runtime; the schema now tells the truth.
- **Open questions**: none.

---

### Item 16: every ValueError becomes a 400 with its raw text   (M · med)

- **Problem**: `_bad_value` answers any `ValueError` with 400 and `str(e)`. A damaged `bid.json` reaches the page as
  "Expecting value: line 1 column 1 (char 0)"; a programming error (a pydantic `ValidationError` of a response model, a
  `JSONDecodeError`, `UnicodeDecodeError`, `os.lstat` "embedded null character") looks like the user's fault.
- **Verified**:
  - `src/fact_extractor/api/errors.py:20-23` (`_bad_value`) and `:37` `app.add_exception_handler(ValueError, _bad_value)`.
  - `store/fs.py:69-73` `read_json` lets `json.loads` raise; `bid/manifest.py:207-212` catches only `OSError`.
  - **Reproduced** with a pytest plugin in the scratchpad that wrapped `_bad_value` and recorded each exception's origin over
    `tests/api tests/test_api.py` (425 passed). ValueErrors that reached a route in the tests:
    `bid/details.py:20,42,50,54`; `bid/intake.py:42,65,194,208,236,253,255`; `bid/labels.py:80`; `bid/upload.py:59`;
    `read/check.py:15,17,34,46,50`; `<frozen posixpath>` "embedded null character" (3 cases from
    `tests/api/test_api_static.py:133-136`, which pins **400** for a NUL in the path).
  - Full list of `raise ValueError` sites a route can reach with a message written for the user (count: **31 raise lines +
    1 subclass**): `bid/details.py` 6 (lines 20, 31, 42, 50, 52, 54); `bid/intake.py` 16 (42, 65, 194, 196, 204, 206, 208, 218,
    228, 236, 244, 253, 255, 259, 277, 295); `bid/labels.py` 2 (80, 82); `bid/upload.py` 1 (59); `read/check.py` 5 (15, 17, 34,
    46, 50); plus `read/files.py:18` `class DocumentTooLarge(ValueError)` (raised at `:66`, Ayar TICKETS row "has N units").
    Not reachable from a route: `bid/process.py:305-368` (the job thread; failures become the job's message), `outline/*`
    `OutlineError` (only chat tools, which catch it), `playbooks/__init__.py:214` (guarded by `intake.py:194`),
    `summaries/card_defs.py` (fixed kinds), `store/fs.py:109` (a damaged log line: becomes `DamagedFile`, below).
  - Tests that pin 400 texts: the spy list above; all those raise sites are converted, so their texts and status stay.
- **Decision check**: DECISIONS 15.6 ("A failed log or check must not break the chat or the run": unaffected). 9 entries cite 400s
  for chat/home routes (9.54, 14.15): those are `BadRequest` (ledger), unaffected. `grep -n "ValueError\|400" docs/DECISIONS.md`:
  9.44 says "Every refusal is one `OutlineError` (a `ValueError`)": still true (OutlineError stays a ValueError).
- **Change**:
  1. New `src/fact_extractor/domain/errors.py` (lowest layer that needs it: `read` and `bid` raise it):
     ```python
     """A refusal written for the person: what they sent cannot be accepted, and the message says why and what to send. The API
     answers it with 400 and its words (`api/errors.py`); any other ValueError is the server's own fault."""

     from __future__ import annotations


     class Refused(ValueError):
         """What was sent cannot be accepted; `str(e)` is the sentence to show. A ValueError, so code that catches ValueError
         (a chat tool turning an error into its result) still catches it."""
     ```
     Export it from `domain/__init__.py` if that package re-exports (check; otherwise import the module directly).
  2. Change `raise ValueError(` to `raise Refused(` at the 30 lines listed for details.py, intake.py, labels.py, upload.py;
     add `from ..domain.errors import Refused` to each. `read/files.py:18`: `class DocumentTooLarge(Refused)`.
  3. `read/check.py` `check_upload`: every failure becomes `Refused`; the `except ValueError: raise` branch (`:47-48`) is
     replaced, so a library's own ValueError no longer leaks its text:
     ```python
     def check_upload(name: str, data: bytes) -> None:
         """Raise Refused (with a message for the user) unless `data` can be read as the kind of file `name` says."""
         ext = Path(name.replace("\\", "/")).suffix.lower()
         if ext == ".pdf":
             _check_pdf(data)
             return
         try:
             {".xlsx": _check_xlsx, ".docx": _check_docx}.get(ext, _check_text)(data)
         except Refused:
             raise
         except Exception as e:  # a library's own error for a damaged file, or text that is not UTF-8
             raise Refused(UNREADABLE) from e
     ```
     and `_check_pdf`/`_check_text` raise `Refused(...)` with the same words. Note: `mupdf.page_count` on garbage may raise a
     non-Refused error; today it propagates as whatever it is; wrap `_check_pdf`'s page count the same way
     (`except Exception as e: raise Refused("the file is not a readable PDF") from e`) only if a test shows it raising: check
     `tests/api/test_api_documents.py` for a garbage-PDF case first.
  4. `store/fs.py`: a damaged file names itself.
     ```python
     class DamagedFile(ValueError):
         """A stored JSON or JSON-lines file that cannot be read. The API answers 500 naming the file; `read_json_or` still
         treats it as missing."""

         def __init__(self, path: Path, why: str) -> None:
             super().__init__(f"{path.name} is damaged: {why}")
             self.path = path


     def read_json(path: Path) -> Json:
         """The JSON in the file. A missing file raises FileNotFoundError, a damaged one DamagedFile."""
         try:
             value: Json = json.loads(path.read_text(encoding="utf-8"))
         except ValueError as e:  # JSONDecodeError, UnicodeDecodeError
             raise DamagedFile(path, str(e)) from e
         return value
     ```
     `read_jsonl` strict branch (`:109`): `raise DamagedFile(path, f"line {n} is not JSON") from None` (message becomes
     "corrections.jsonl is damaged: line 3 is not JSON"; no test pins the old text: grep "is not JSON" in tests found only an
     unrelated outline fault). Export `DamagedFile` in `store/__init__.py`.
  5. `api/errors.py` (whole new body):
     ```python
     """How a refusal reaches the client: `{"detail": ...}` (`wire.Refusal`) and the status the error carries. A refusal written
     for the person (`Refused`, a ledger error, a model that is not available) keeps its words; a damaged stored file is a 500
     that names the file; any other ValueError is the server's own fault: a 500 with a fixed sentence, the error in the log."""

     log = logging.getLogger(__name__)
     SERVER_FAULT = "something went wrong on the server; the details are in its log"


     async def _ledger_error(_: Request, e: Exception) -> JSONResponse:
         return JSONResponse({"detail": str(e)}, status_code=e.status if isinstance(e, LedgerError) else 500)


     async def _unsafe_path(_: Request, e: Exception) -> JSONResponse:
         return JSONResponse({"detail": "not found"}, status_code=404)


     async def _refused(_: Request, e: Exception) -> JSONResponse:
         """What was sent cannot be accepted (`Refused`), or no model is available: 400 with the message."""
         return JSONResponse({"detail": str(e)}, status_code=400)


     async def _damaged(request: Request, e: Exception) -> JSONResponse:
         name = e.path.name if isinstance(e, DamagedFile) else "a file"
         log.error("%s %s: %s", request.method, request.url.path, e, exc_info=e)
         return JSONResponse({"detail": f"a stored file could not be read ({name}); the details are in the server log"},
                             status_code=500)


     async def _server_fault(request: Request, e: Exception) -> JSONResponse:
         log.error("%s %s failed", request.method, request.url.path, exc_info=e)
         return JSONResponse({"detail": SERVER_FAULT}, status_code=500)

     # _invalid unchanged

     def install(app: FastAPI) -> None:
         app.add_exception_handler(LedgerError, _ledger_error)
         app.add_exception_handler(Refused, _refused)
         app.add_exception_handler(ModelUnavailable, _refused)
         app.add_exception_handler(UnsafePath, _unsafe_path)
         app.add_exception_handler(DamagedFile, _damaged)
         app.add_exception_handler(ValueError, _server_fault)
         app.add_exception_handler(RequestValidationError, _invalid)
     ```
     Starlette picks the handler by the exception's MRO (most specific first), so `UnsafePath`/`Refused`/`DamagedFile` win over
     `ValueError`. `ModelUnavailable` is an `Exception` (`llm/errors.py:14`), unchanged at 400.
  6. `api/static.py` `frontend`: keep the pinned 400 for a NUL: first line
     `if "\x00" in path: raise BadRequest("a path cannot hold a NUL character")`.
  7. `.claude/skills/ayar/TICKETS.md:248`: "Every refusal reaches the user as `{"detail": "<message>"}`" citation
     `api/errors.py:22-24` `def _bad_value` → re-point to `def _refused`; add one line: a 500 "something went wrong on the
     server" or "a stored file could not be read (bid.json)" is **APP** (read the server log). Re-point the citations the new
     import lines shift: `read/check.py:14-17` `the file is not a PDF`, `read/files.py:65-66` `the limit is`, `bid/intake.py:41-42`,
     `:64-65`, `:195-196`, `:312-320`, `:323-337` (each +1 or +2: run the citation test and fix by hand).
- **Delete**: `_bad_value`; the `except ValueError: raise` branch of `check_upload`; the "400 for a non-LedgerError" branch of
  `_ledger_error` (unreachable; now 500).
- **Tests**:
  - New `tests/api/test_api_errors.py` (errors.py is not a router; the per-router check in `tests/api/test_api_routes.py:24-30`
    is unaffected):
    - `test_a_damaged_manifest_is_a_500_that_names_the_file`: shared `root`/`c` fixtures; `(root / "_bids" / "b1" / "bid.json")`
      (use `Bid(Layout(root), "b1").paths.manifest`) `.write_text("{")`; `r = await c.get("/api/bids/b1")` → 500,
      `"bid.json" in r.json()["detail"]`, `"Expecting" not in r.text`.
    - `test_an_unexpected_value_error_is_a_500_with_a_fixed_sentence`: `monkeypatch.setattr("fact_extractor.api.bids.bid_view",
      boom)` where `boom` raises `ValueError("internal detail")`; GET `/api/bids/b1` → 500, `r.json() == {"detail": SERVER_FAULT}`,
      and `caplog` holds "internal detail".
    - `test_a_mistake_in_what_was_sent_keeps_its_words`: `PATCH /api/bids/b1` `{"due": "tomorrow"}` → 400
      `{"detail": "the due date must be YYYY-MM-DD"}`.
  - `tests/foundation/test_store.py`: `test_a_damaged_json_file_names_itself` (`read_json` on `{` raises `DamagedFile` with
    `.path` and "x.json is damaged"); `test_read_json_or_still_gives_the_default_for_a_damaged_file`.
  - `tests/foundation/test_read.py` (or wherever `check_upload` is tested; grep): an `.xlsx` that makes openpyxl raise a
    ValueError gives `Refused("the file could not be read")`.
  - Failing-first: put back `app.add_exception_handler(ValueError, _bad_value)` → the two 500 tests go red; drop the
    `Refused` conversion in `details.py` → the 400 test goes red (it would be 500).
  - Run all of `tests/api` and `tests/bid`: any test that now sees 500 where it pinned 400 names a raise site missed in step 2.
- **Regenerate**: nothing (no schema change: 500 is not declared). Ayar citations (step 7).
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api tests/bid tests/foundation tests/test_api.py tests/test_ayar_citations.py tests/architecture -q`
  green; mypy no new errors.
- **Touches**: `domain/errors.py` (new), `bid/details.py`, `bid/intake.py`, `bid/labels.py`, `bid/upload.py`, `read/check.py`,
  `read/files.py`, `store/fs.py`, `store/__init__.py`, `api/errors.py`, `api/static.py`, `tests/api/test_api_errors.py` (new),
  `tests/foundation/test_store.py`, a read test, `.claude/skills/ayar/TICKETS.md`, `.claude/skills/ayar/EXPECTED.md` (if a
  shifted citation lives there), `docs/WEB_UI.md:208-209` ("a bad value is 400" → "a refusal of what was sent is 400; a
  damaged stored file or a server fault is 500").
  **Must not touch**: chat tools' `except ValueError` blocks (Refused still matches), `outline/errors.py`.
- **Order and collisions**: after 15 (same file `errors.py`, and the Refusal docstring). Item 19 adds one handler
  (`Clashing`) to `install`. Item 10 (correction log strict) will make a damaged log line raise `DamagedFile` from
  `Ledger.log()`: with this item it then becomes a 500 naming `corrections.jsonl`, which is what item 10 wants. Item 17 does not
  touch these files. Item 24 (event loop) may move calls into threads: unaffected.
- **Behaviour change**: a damaged stored file: 500 "a stored file could not be read (bid.json); ..." instead of 400 "Expecting
  value...". Any ValueError not written for the user: 500 fixed sentence instead of 400 raw text. A library error while checking
  an upload: "the file could not be read" instead of the library's own words. `GET /api/bids` with one damaged bid is a 500 for
  the whole list (it was a 400): unchanged in effect, noted for the owner. Every listed user refusal: unchanged.
- **Open questions**: (1) Name the file in the 500 (`bid.json`)? Default yes (local app, helps the ticket). (2) Should a damaged
  bid be skipped in `GET /api/bids` instead of failing the list? Default: not in this item (behaviour freeze); log a to-do.

---

### Item 41 (API tests): Host/Origin defence, 400 vs 422 parity, damaged-file mapping

These are written with their items: Host/Origin in item 5 (`tests/api/test_api_local_only.py`), 400 vs 422 parity in item 15
(`tests/api/test_api_openapi.py`), damaged-file mapping in item 16 (`tests/api/test_api_errors.py`,
`tests/foundation/test_store.py`). No separate commit.

---

### Item 5: no Host/Origin check   (M · med)

- **Problem**: any web page the user visits can POST to `http://127.0.0.1:8765` (form posts and `fetch(..., {mode:"no-cors"})`
  are sent without a preflight: body-less POSTs and the raw-body upload all work); a DNS-rebinding page can also read
  responses, because the server accepts any `Host`.
- **Verified**: `api/serve.py:10` binds 127.0.0.1 only; `api/app.py:20-27` adds no middleware (`grep -rn --include=*.py
  "middleware\|CORS" src/fact_extractor`: none). Body-less POSTs: `api/cards.py:158` (`cards/write`), `api/conflicts.py:97`
  (`reopen`), `api/facts.py:129` (`restore`), overview arrange, speakers suggest; raw-body upload `api/documents.py:46-54`.
  No CORS headers are sent, so a cross-site page cannot read responses unless it rebinds DNS. Keep it so (no CORSMiddleware).
  How the pages reach the API today:
  - Built app: same origin, `http://127.0.0.1:8765` (or `localhost:8765`): Host `127.0.0.1:8765`, Origin (POST) same.
  - Vite dev (`web/vite.config.ts`): page `http://localhost:5173`, proxy `/api` → `127.0.0.1:8765` with `changeOrigin: false`,
    so the backend sees Host `localhost:5173` and Origin `http://localhost:5173` (equal netlocs).
  - Playwright: `baseURL http://127.0.0.1:8797` (`web/playwright.config.ts`); the MCP server on 8798. Same origin. Playwright's
    `request` context sends no Origin.
  - Mock (`web/mock/vite.config.ts`, port 5199): "No backend": never calls the API.
  - Tests: `tests/apikit.py:91-92` `httpx.AsyncClient(..., base_url="http://test")` → Host `test` (would be refused);
    `scripts/capture_mock_data.py:95` `TestClient(app)` → Host `testserver` (would be refused). No test sets Host/Origin.
  - CLI: never uses HTTP. curl: sends Host, no Origin.
- **Decision check**: none found (`grep -n "Host\|Origin\|CORS" docs/DECISIONS.md`: no hits). Add a §15 entry (below).
- **Change**:
  1. New `src/fact_extractor/api/local_only.py` (pure ASGI, not `BaseHTTPMiddleware`, so the SSE streams of the chat and the
     cards pass through untouched):
     ```python
     """Only this machine's own pages and tools may use the server. A request whose Host is not this machine (a page of another
     site whose name was pointed here: DNS rebinding) or that a page of another site sent (its Origin is not the server's own)
     is refused with 403 before any route runs. A request with no Origin (a same-origin GET, curl, a test client) goes on: a
     browser always sends Origin with a request from another site that could change something."""

     from __future__ import annotations

     from urllib.parse import urlsplit

     from starlette.responses import JSONResponse
     from starlette.types import ASGIApp, Receive, Scope, Send

     LOCAL_NAMES = frozenset({"127.0.0.1", "localhost", "[::1]"})
     NOT_LOCAL = "this server answers only requests made to this machine (127.0.0.1 or localhost)"
     OTHER_SITE = "a page from another site may not use this server"


     def host_name(netloc: str) -> str:
         """`localhost:8765` -> `localhost`; `[::1]:8765` -> `[::1]`; lower case."""
         low = netloc.strip().lower()
         if low.startswith("["):
             return low.split("]", 1)[0] + "]"
         return low.rsplit(":", 1)[0]


     def refusal(host: str, origin: str | None) -> str:
         """Why a request is refused, or "" when it may go on. `origin` is None when the request has no Origin header."""
         if host_name(host) not in LOCAL_NAMES:
             return NOT_LOCAL
         if origin is not None and urlsplit(origin).netloc.lower() != host.strip().lower():
             return OTHER_SITE  # another site's page; "null" (a sandboxed frame, a local file) has no netloc
         return ""


     class LocalOnly:
         def __init__(self, app: ASGIApp) -> None:
             self.app = app

         async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
             if scope["type"] == "http":
                 headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
                 why = refusal(headers.get("host", ""), headers.get("origin"))
                 if why:
                     await JSONResponse({"detail": why}, status_code=403)(scope, receive, send)
                     return
             await self.app(scope, receive, send)
     ```
     Origin must equal Host exactly (scheme ignored): stricter than "any loopback port", and still right for the vite proxy
     (Host is kept). A page of another local app (e.g. `localhost:3000`) is refused.
  2. `api/app.py` `create_app`: `app.add_middleware(LocalOnly)` right after `FastAPI(...)` (before `errors.install`).
  3. `tests/apikit.py:92`: `base_url="http://127.0.0.1"`. `scripts/capture_mock_data.py:95`: `TestClient(app,
     base_url="http://127.0.0.1")`. (`web/e2e/server.py` needs nothing: uvicorn on 127.0.0.1 and the browser's own origin.)
  4. `docs/DECISIONS.md` §15, new last entry 13: "**The server answers only this machine's pages.** A request whose Host is not
     127.0.0.1, localhost or [::1], or whose Origin is not the server's own host and port, is refused with 403 before any route.
     No CORS headers are sent. Why: the server binds to this machine, but any page the user visits could still post to it, and a
     page that rebinds its name to 127.0.0.1 could read it. (2026-12-xx)". `docs/WEB_UI.md` §3 first paragraph: one sentence.
  5. Ayar `TICKETS.md` refusal table: add a row: "this server answers only requests made to this machine" / "a page from
     another site may not use this server" (403) → `src/fact_extractor/api/local_only.py:<lines>` → **BY DESIGN**: open the app
     at 127.0.0.1 or localhost (a proxy or another host name is refused).
- **Delete**: nothing.
- **Tests**: new `tests/api/test_api_local_only.py` (shared `c`/`app`/`root` fixtures):
  - `test_a_request_to_another_host_name_is_refused`: `c.get("/api/status", headers={"host": "evil.example:8765"})` → 403,
    `detail == NOT_LOCAL`.
  - `test_a_page_of_another_site_cannot_change_the_bid`: `before = len(Ledger(Bid(Layout(root), "b1")).log())`;
    `c.post("/api/bids/b1/facts/f_b1/restore", headers={"origin": "https://evil.example"})` → 403 `OTHER_SITE`; the log length
    is unchanged.
  - `test_a_null_origin_is_refused` (`origin: "null"`) → 403.
  - `test_an_upload_from_another_site_is_refused_before_it_is_read`: raw POST `/api/bids/b1/documents?name=a.txt` with
    `origin: http://localhost:9999` → 403; `GET /api/bids/b1` still lists one document.
  - `test_the_apps_own_pages_and_tools_get_through` (parametrized): no Origin (curl, the tests) → 200;
    host `127.0.0.1:8765` + origin `http://127.0.0.1:8765`; host `localhost:5173` + origin `http://localhost:5173` (the vite
    proxy); host `[::1]:8765` → 200 on `GET /api/status`, and one POST (`/api/bids` with a name) → 200.
  - Unit: `test_host_name_strips_the_port_and_keeps_ipv6_brackets` on `host_name`.
  - Failing-first: comment out `app.add_middleware(LocalOnly)` → the four refusal tests go red.
  - Optional manual check once (not a new spec): run the existing `npm --prefix web run e2e -- e2e/intake.spec.ts` after the
    other session's e2e work is committed (its `server.py` is mid-edit): it exercises upload and PATCH from the real browser.
- **Regenerate**: nothing (`4XX` from item 15 already covers 403). Ayar row (step 5) with correct line numbers.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api tests/test_api.py tests/test_e2e_server.py tests/test_ayar_citations.py tests/architecture -q`
  green; mypy no new errors; `uv run python scripts/capture_mock_data.py` is NOT run (it rewrites mock data); just make sure it
  imports (`uv run python -c "import importlib.util as u; ..."` is not needed: the one-line change is reviewed by eye).
- **Touches**: `api/local_only.py` (new), `api/app.py`, `tests/apikit.py`, `scripts/capture_mock_data.py`,
  `tests/api/test_api_local_only.py` (new), `docs/DECISIONS.md`, `docs/WEB_UI.md`, `.claude/skills/ayar/TICKETS.md`.
  **Must not touch**: `web/vite.config.ts` (already right), `web/e2e/*`.
- **Order and collisions**: after 15 (so the 403 is declared by `4XX`). `api/app.py` is also edited by 15 (constructor) and 20
  (lifespan): different lines.
- **Behaviour change**: a request with a non-local Host, or with an Origin other than the server's own, now gets 403. Opening
  the app through any other host name (a LAN name, a reverse proxy) stops working: by design, the server binds 127.0.0.1.
- **Open questions**: (1) Exact match of Origin and Host (recommended) or any loopback port? Default exact. (2) Wording of the two
  403 sentences: default as above.

---

### Item 21(b): the outline stale check is copied five times   (S · low)

- **Problem**: "has the bid changed since the outline was made" is written out in five places.
- **Verified** (`grep -rn "fingerprint(gather" src`): `api/outlines.py:99`, `api/cards.py:39`, `chat/tools_overview.py:54`,
  `chat/tools_outline.py:126` (`_stale`), and `outline/resume.py:59-62` (`fresh`, which also needs the gathered bid). Each is
  `fingerprint(gather(bid, ledger, view), view) != text(record, "built_from")`.
- **Decision check**: DECISIONS 9.48 (the outline's fingerprint covers items, places, parts and due date): unchanged.
- **Change**:
  1. `outline/gather.py`, after `fingerprint`:
     ```python
     def made_from(gathered: Gathered, view: View, record: Rec) -> bool:
         """Whether the outline `record` was made from the bid as `gathered` shows it now (its `built_from` fingerprint)."""
         return fingerprint(gathered, view) == text(record, "built_from")


     def changed_since(ledger: Ledger, view: View, record: Rec) -> bool:
         """Whether the bid's items, their places, its parts or its due date changed since the outline `record` was made."""
         return not made_from(gather(ledger.bid, ledger, view), view, record)
     ```
     Export both from `outline/__init__.py` (`__all__` too).
  2. Callers: `api/outlines.py:99` `stale = changed_since(ledger, view, found)`; `api/cards.py:39` same; `chat/tools_overview.py:54`
     `stale = changed_since(ctx.ledger, view, found)`; `chat/tools_outline.py`: delete `_stale` and call
     `changed_since(ctx.ledger, MatrixService(ctx.holder.model).view(ctx.ledger), record)` at its call sites (grep `_stale(`);
     `outline/resume.py` `fresh`: `if not made_from(g, view, record): raise OutlineError(...)`.
  3. Remove the now-unused `fingerprint`/`gather` imports from `api/outlines.py`, `api/cards.py`, `chat/tools_overview.py`,
     `chat/tools_outline.py` where nothing else uses them (check each file).
- **Delete**: `chat/tools_outline.py` `_stale`; unused imports.
- **Tests**: `tests/outline/test_outline_gather.py`: `test_changed_since_is_false_for_the_bid_the_outline_was_made_from_and_true_after_an_item_changes`
  (use `outlinekit.make_bid` + the existing pattern there: build a record `{"built_from": fingerprint(gather(...), view)}`, assert
  False; `ledger.edit_fact` on a requirement's text; assert True). Existing stale tests (`tests/outline/test_outline_edit.py:201`,
  `tests/api/test_api_outline_page.py`, `tests/api/test_api_cards.py`) must stay green. Failing-first: make `changed_since`
  return False → the new test and the API stale tests go red.
- **Regenerate**: nothing.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/outline tests/api/test_api_outlines.py tests/api/test_api_outline_page.py tests/api/test_api_cards.py tests/chat -q`
  green; mypy, architecture green.
- **Touches**: `outline/gather.py`, `outline/__init__.py`, `outline/resume.py`, `api/outlines.py`, `api/cards.py`,
  `chat/tools_overview.py`, `chat/tools_outline.py`, `tests/outline/test_outline_gather.py`.
- **Order and collisions**: none with Part C items except 14/18 (other lines of `api/cards.py`? no: 18 does not touch cards.py).
  Other parts: any item editing `chat/tools_outline.py` (item 21a is chat prefix, not this file).
- **Behaviour change**: none.
- **Open questions**: none.

---

### Item 21(c): JSON-object parsing copied three times   (S · low)

- **Problem**: three parsers of "the JSON object in a model's answer".
- **Verified**: `summaries/writeup.py:138-144` `_json` (regex `\{.*\}` with `re.S`; a decode error propagates as
  `JSONDecodeError`; non-dict → `ValueError("the answer is not a JSON object")`); `summaries/table.py:48-57` `json_object`
  (same regex; decode error → `ValueError("the model's answer is not JSON")`; non-dict → `"the model's answer is not a JSON
  object"`); `chat/plan.py:335-341` `_json_object` (`find("{")`/`rfind("}")`, any error → None). `outline/asking.py:17` imports
  `summaries.table.json_object`. The greedy regex and find/rfind pick the same span (first `{` to last `}`).
- **Decision check**: none found (`grep -n "JSON object" docs/DECISIONS.md`). The error words reach the model or the card's
  failure line: keep each caller's words byte for byte.
- **Change**:
  1. New `src/fact_extractor/domain/jsontext.py`:
     ```python
     """The JSON a model's answer holds, from its first `{` to its last `}` (a ```json fence or words around it are allowed)."""

     from __future__ import annotations

     import json

     from .types import Json


     def braced_json(raw: str) -> Json:
         """The JSON value between the first `{` and the last `}` of `raw`; None when there is no such span. Raises
         json.JSONDecodeError (a ValueError) when the span is not JSON."""
         start, end = raw.find("{"), raw.rfind("}")
         return json.loads(raw[start : end + 1]) if start != -1 and end > start else None
     ```
  2. `writeup._json`: `data = braced_json(raw)` then the same isinstance check and message. `table.json_object`:
     `try: data = braced_json(raw) except json.JSONDecodeError as e: raise ValueError("the model's answer is not JSON") from e`,
     then its check. `plan._json_object`: `try: return braced_json(raw) except ValueError: return None`.
  3. `outline/asking.py` keeps importing `summaries.table.json_object` (its messages are the table's). Optional (owner): move
     `json_object` with its words to `domain/jsontext.py` so the outline does not import the summaries table module; default:
     do it (it is a leaf helper; asking.py and table.py import it from domain).
  4. Drop `re` from writeup/table imports if unused after.
- **Delete**: the regex lines; `plan._json_object`'s body.
- **Tests**: new `tests/foundation/test_jsontext.py`: fenced object, words around it, no braces → None, broken JSON → raises
  `json.JSONDecodeError`, two objects `{"a":1} x {"b":2}` → raises (span is not one value: same as today). Existing
  `tests/summaries` table/writeup tests and `tests/chat` plan tests stay green. Failing-first: return None on a decode error in
  `braced_json` → the broken-JSON test goes red and the table "is not JSON" test (if present; grep `not JSON` in tests/summaries)
  changes.
- **Regenerate**: nothing (no prompt text changes).
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/foundation tests/summaries tests/chat tests/outline -q` green; mypy.
- **Touches**: `domain/jsontext.py` (new), `summaries/writeup.py`, `summaries/table.py`, `chat/plan.py`, `outline/asking.py`
  (if step 3), `tests/foundation/test_jsontext.py` (new).
- **Order and collisions**: item 13 (chat tool contract) may edit `chat/tools_plan.py`, not `plan.py`'s parser. No Part C collision.
- **Behaviour change**: none (same spans, same messages).
- **Open questions**: step 3 (move `json_object` to domain): default yes.

---

### Item 19: the due-date switch and the clash check live in route code   (M · med)

- **Problem**: the Changes undo route decides and writes the "newest due date wins" switch itself; the answer route repeats the
  ledger's pick and clash checks (outside the lock); `briefing.py` imports helpers from two other routers.
- **Verified** (read `git show 1137759`, "The latest wins by upload date", 2026-12-09):
  - `api/changes.py:34-51` `due_rows` (a derived feed row, worded), `:54-63` `switch_due` (reads `due_sides`, then under
    `bid.lock` sets `manifest.due_set_at = stamp()` or `sides["uploaded_at"]`), `:78-81` the undo route special-cases `DUE_ID`.
    `chat/bidrecord.py` `due_sides`/`bid_due` hold the rule. The rule is intentional and recorded: DECISIONS 9.53 bullet "The
    newest date wins" and WEB_UI.md:182 ("Keep the typed date" stamps it now; "Use the document's date" stamps it as of the
    upload, a tie going to the document). It is NOT a ledger entry by design (it changes the manifest's stamp, toggles, and
    "has no Undo and is not counted among the changes").
  - `api/conflicts.py:80-93` (now `:74-94`): `checked_picks` + `clash_sentence` before `ledger.resolve`, which repeats the
    checks in `ledger/service.py:411-427` `_picks` (range, twice, both-given, `clashes`) but raises `Conflict` with raw `why`
    codes (`"(same)"`) and does not check "Ask the buyer stands alone" (it surfaces as a clash `ask`). `ledger/clash.py:102-113`
    `checked_picks` is the fuller check (also used by `chat/ask.py:63` and `eval/conflict_eval.py:155`).
  - `api/briefing.py:16-17` imports `moved_count, reading_of` from `.bids` and `document_rows` from `.changes`. Also
    `api/exhibits.py:26` and `api/pages.py:16` import `find` from `.documents`; `api/home_chat.py:14` imports `sse` from `.chat`.
- **Decision check**: 9.53 (due switch: stays as designed), 7.38 / 9.54 (clash rules decided by code before anything is
  recorded; 409 with pairs and reasons): moving the check into the ledger keeps both. 14.8 (Changes feed). None forbids the moves.
- **Change** (what moves, what stays):
  1. **Stays**: the due rule (`due_sides`, `bid_due`), the derived row and its words, the `due:` ID on the undo route, the
     manifest stamp (no ledger entry). The route keeps dispatching `DUE_ID`.
  2. **Move the write to the bid layer**: `bid/details.py`:
     ```python
     def stamp_due(bid: Bid, at: str) -> None:
         """Stamp the typed due date as typed at `at` (UTC): the newest of it and a buyer document's upload wins (DECISIONS 9.53)."""
         with bid.lock:
             m = bid.manifest()
             m.due_set_at = at
             bid.save(m)
     ```
  3. **Move the switch rule next to the rule**: `chat/bidrecord.py`:
     ```python
     def switch_due(ledger: Ledger) -> None:
         """Take the other date: the typed date stamped now (newest again), or stamped as of the document's upload (a tie goes
         to the document). BadRequest when the two no longer compete."""
         sides = due_sides(ledger)
         if sides is None:
             raise BadRequest("the due date is not decided between a typed date and a document's any more")
         stamp_due(ledger.bid, stamp() if sides["winner"] == "document" else sides["uploaded_at"])
     ```
     (imports: `from ..bid.details import stamp_due`, `from ..bid.manifest import stamp`, `from ..ledger import BadRequest`).
  4. **Shared feed helpers out of the routers**: new `api/feed.py` (not a router) holding `document_rows`, `DOC_PREFIX`,
     `due_rows`, `DUE_ID`, `_day`, `_SHOWN` (moved from `changes.py`), and `reading_of`, `moved_count` (moved from `bids.py`).
     `changes.py`, `bids.py`, `briefing.py` import from `.feed`. Optional same commit: move `find` from `documents.py` to
     `deps.py` (it is a dependency-style lookup) and `sse` from `chat.py` to `feed.py`? Default: move `find` to `deps.py`; leave
     `sse` (one line; `cards.py` has its own `_sse` too: fold both into one `sse` in `api/views.py`? owner's call, default no).
  5. `api/changes.py` undo route becomes:
     ```python
     if change_id == DUE_ID:
         switch_due(ledger)
         svc.holder.notify_change(ledger)   # item 20 replaces this with ledger.changed() inside switch_due
         return Ok()
     ```
  6. **The clash check lives in the ledger only**. `ledger/clash.py`:
     ```python
     class Clashing(Conflict):
         """Picks that cannot be given together: a 409 whose body lists the pairs (the API's `ClashRefusal`); nothing is written."""

         def __init__(self, conflict: Mapping[str, Json], found: list[Clash]) -> None:
             super().__init__("these answers cannot be given together: " + clash_sentence(conflict, found))
             self.clashes = found
     ```
     (import `Conflict` from `.errors`; export `Clashing` from `ledger/__init__.py`). `ledger/service.py` `_picks`:
     ```python
     @staticmethod
     def _picks(c: Rec, option: int | None, options: Sequence[int] | None) -> list[int]:
         """The options to choose, checked (`clash.checked_picks`): each an index of the conflict's options, none twice, "Ask
         the buyer" alone, and no two that clash (`Clashing`, 409)."""
         if options is not None and option is not None:
             raise BadRequest("give option or options, not both")
         picked = list(options) if options is not None else ([option] if option is not None else [])
         if any(isinstance(i, bool) or not isinstance(i, int) for i in picked):
             raise BadRequest(f"option must be between 0 and {len(rec_list(c.get('options'))) - 1}")
         found = checked_picks(c, picked)
         if found:
             raise Clashing(c, found)
         return picked
     ```
     (import `Clashing, checked_picks` from `.clash`; `clashes` import goes if unused.)
  7. `api/views.py`: `def clash_view(c: Clash) -> ClashView: return ClashView(a=c.a, b=c.b, why=c.why, reason=words.clash_reason(c.why))`
     (moved from `conflicts._clash_view`). `api/errors.py`: handler
     ```python
     async def _clashing(_: Request, e: Exception) -> JSONResponse:
         found = e.clashes if isinstance(e, Clashing) else []
         return JSONResponse(ClashRefusal(detail=str(e), clashes=[clash_view(x) for x in found]).model_dump(), status_code=409)
     ```
     registered with `app.add_exception_handler(Clashing, _clashing)` (MRO picks it over `LedgerError`).
  8. `api/conflicts.py` `answer`: delete the pre-check block (`if c is not None and c["status"] != "resolved": found =
     checked_picks(...)...return JSONResponse(...)`); return type `ConflictView` (keep `response_model=ConflictView,
     responses={409: {"model": ClashRefusal}}` so the schema is unchanged); docstring: "409: ... (`ledger.clash.Clashing`,
     answered by `api/errors.py`)". Drop imports `JSONResponse`, `checked_picks`, `clash_sentence`, `Clash` if unused,
     `_clash_view` (use `views.clash_view`).
- **Delete**: `changes.switch_due`; `conflicts._clash_view`; the route pre-check; `_picks`' hand-written checks; moved helpers
  from `bids.py`/`changes.py`; unused imports.
- **Tests**:
  - `tests/ledger/test_answers.py:66-72`: the `[1, 4]` case ("Ask the buyer stands alone") now raises
    `BadRequest(match="stands alone")` instead of `Conflict`; the `[0, 1]` case raises `Clashing` (a `Conflict`), its message now
    worded (`clash_reason`): add `match="Keep"`-style check of the labels. New `test_a_clash_carries_its_pairs`:
    `pytest.raises(Clashing)` and `e.value.clashes == [Clash(0, 1, "keep")]` (adapt to the fixture's options).
  - `tests/api/test_api_conflicts.py:134` (409 body) and `tests/api/test_api_conflict_answer.py` stay green unchanged (same body).
  - New `tests/chat/test_bidrecord.py::test_switch_due_stamps_the_typed_date_now_or_as_of_the_upload` (move the existing due
    switch assertions if they are API-only; the API test in `tests/api/test_api_team_corrections.py` stays).
  - `tests/bid/test_details_due.py`: `test_stamp_due_keeps_the_time_given`.
  - Failing-first: drop `raise Clashing` from `_picks` → the API 409 test goes red (the pre-check is gone, so nothing else
    catches it).
- **Regenerate**: nothing (schema unchanged). Ayar: `EXPECTED.md:38` cites `api/changes.py:18` `DOC_PREFIX` → re-point to
  `api/feed.py:<line>` `DOC_PREFIX`.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api tests/ledger tests/chat/test_bidrecord.py tests/bid tests/test_ayar_citations.py tests/architecture -q`
  green; `OPENAI_API_KEY= uv run pytest tests/eval -q -k conflict` (conflict_eval uses `checked_picks`); mypy.
- **Touches**: `bid/details.py`, `chat/bidrecord.py`, `ledger/clash.py`, `ledger/service.py`, `ledger/__init__.py`, `api/feed.py`
  (new), `api/changes.py`, `api/bids.py`, `api/briefing.py`, `api/conflicts.py`, `api/views.py`, `api/errors.py`, `api/deps.py`
  + `api/documents.py`, `api/exhibits.py`, `api/pages.py` (if `find` moves), tests above, `.claude/skills/ayar/EXPECTED.md`.
  **Must not touch**: the due rule's words, `chat/prompts/*`.
- **Order and collisions**: after 36 (imports of `conflicts.py`) and 16 (`errors.py` install list). Before 18 (18 adds
  `undoable` to the rows built in `api/feed.py`) and 20 (20 removes `notify_change` from the undo route; `switch_due` then
  calls `ledger.changed()`). Item 4 (multi-line append) edits `_append`, not `_picks`. Item 7 (attribution) edits `tagging`.
- **Behaviour change**: the clash check now runs inside the ledger lock (a race between two answers can no longer write two
  clashing picks). A direct ledger caller (eval, tests) gets `BadRequest` for "Ask the buyer" with others instead of a
  `Conflict`; the chat's `resolve_conflict` passes one option (`chat/tools_write.py:244`): unaffected. API responses unchanged.
- **Open questions**: move `find` to `deps.py` and fold the two `sse` helpers? Default: `find` yes, `sse` no.

---

### Item 18 (server side): labels and `undoable` served by the server   (M · low)

- **Problem**: the web keeps copies of server rules: which changes can be undone, which file types are accepted, the category
  names (already drifted), the document-type names.
- **Verified**:
  - `web/src/lib/changesView.ts:85` `canUndo = !c.undone && c.op !== 'undo' && c.op !== 'document' && c.op !== 'due'`. Server:
    `Ledger.corrections()` (`ledger/service.py:486-498`) drops undo entries and owned entries; `Ledger.undo` (`:177-193`) refuses
    an undone entry (409); `api/changes.py:82-83` refuses `doc:` rows; `due:` rows have their own action.
  - `web/src/lib/intakeView.ts:14` `ACCEPTED` vs `store/results.py:27` `SOURCE_SUFFIXES = (".pdf", ".json", ".md", ".txt",
    ".csv", ".xlsx", ".docx")` (same set today; `api/documents.py:50` refuses others).
  - `web/src/lib/categories.ts` vs `domain/categories.py:10-26`: drifted for DECIDER ("Decision maker" vs "decider or
    influencer"), BUDGET ("Budget" vs "buyer budget"), COMPETITOR ("Competitor" vs "competitor intelligence"); the rest differ
    only by capital. `models.CATEGORIES` is the harness contract (DECISIONS 15.12): its values are not changed here.
  - `web/src/lib/intakeView.ts:29-32` `TYPE_LABEL` (7 playbooks); server has `bid/labels.py:21` `_PLAIN` (instance labels like
    "RFP reissue") and `chat/points.py:17-20` `PLAYBOOK_NAMES` (lower-case, model-visible): none is the web's list.
  - `LEVEL_WORDS` (`intakeView.ts:35`): "Buyer, binding", "Our view", "By speaker": UI wording for the playbook `level` header.
    No server rule behind it.
- **Decision check**: 14.2 ("What the server can't give is cut, not faked"); 15.12 (keep `models.CATEGORIES`). Playbook header
  keys: not in DECISIONS; prompt hashing uses `system()` only (`extract/pipeline.py:410`), and the prompt snapshots dump only
  `pb.system()` (`tests/prompt_snapshot/build.py:58-59`), so a new header key changes no prompt, hash or snapshot.
- **Change** (server only; the web planner swaps the copies for these):
  1. `undoable` on every feed row. `ledger/service.py` `_row`: `row["undoable"] = undo is None`. `api/feed.py` (after item 19;
     else `api/changes.py`) `document_rows` and `due_rows`: `"undoable": False`. `api/wire.py` `ChangeView`:
     `undoable: bool = False  # Undo is offered (the ledger would take it): a live entry; never a document's row or the due row`.
  2. Category names and accepted files: `GET /api/labels` in `api/bids.py` (beside `/api/status`, so no new router file):
     ```python
     @router.get("/api/labels")
     async def labels() -> LabelsView:
         """The words and lists the pages show that the server owns: each fact category's name, in order, and the file types
         an upload may have."""
         return LabelsView(categories=[CategoryLabel(code=c, name=name[:1].upper() + name[1:]) for c, name in CATEGORIES.items()],
                           accepted=[*SOURCE_SUFFIXES])
     ```
     `api/wire.py`: `class CategoryLabel(Wire): code: str; name: str` and `class LabelsView(Wire): categories:
     list[CategoryLabel]; accepted: list[str]  # file suffixes, lower case, with the dot`. Imports: `from ..domain.categories
     import CATEGORIES`, `from ..store import SOURCE_SUFFIXES`.
  3. Document-type names: a `label` header key in each playbook (one source, beside `description`):
     `playbooks/__init__.py` `_KEYS` gains `"label"`; `Playbook` gains `label: str = ""` (last field, default); `_build` /
     where `Playbook(...)` is made: `label=h.text.get("label", "") or name`. Add to each `.md` header (after `description:`):
     rfp `label: RFP`; reissued-rfp `label: Reissued RFP`; change-addendum `label: Change addendum`; qa-addendum
     `label: Q&A addendum`; fill-in-template `label: Fill-in template`; call-transcript `label: Call transcript`; deal-notes
     `label: Deal notes` (the web's current words, so nothing on screen changes). `api/views.py` `bid_view` adds
     `"label": pb.label` to each playbook dict; `api/wire.py` `PlaybookView.label: str`.
  4. `LEVEL_WORDS`: recommend **drop from scope** (UI words, no server rule; moving them adds a server copy of web wording).
- **Delete**: nothing server-side (the web planner deletes `canUndo`, `ACCEPTED`, `CATEGORY_NAMES`, `TYPE_LABEL`).
- **Tests**:
  - `tests/api/test_api_changes.py`: in `test_corrections_and_undo` assert `entry["undoable"] is True` before the undo and
    `False` after; new `test_a_documents_row_and_the_due_row_cannot_be_undone` (a document row: reuse the fixture of
    `tests/api/test_api_changes.py` that makes a `doc:` row if one exists, else `tests/api/test_api_team_corrections.py`'s due
    setup) asserting `undoable is False`. Any test comparing a whole row with `==` gains `"undoable"`.
  - `tests/api/test_api_bids.py::test_labels_name_every_category_and_accepted_file_type`: codes == `list(CATEGORIES)`, DECIDER's
    name == "Decider or influencer" (or the owner's choice), `accepted` == `list(SOURCE_SUFFIXES)`.
  - `tests/foundation/test_playbooks.py::test_every_playbook_has_a_label` (all seven non-empty, distinct) and
    `tests/api/test_api_bids.py`: `bid_view` playbooks carry `label`.
  - Failing-first: set `undoable` to `True` for document rows → the new test goes red.
- **Regenerate**: `npm --prefix web run gen:types`. New/changed generated types for the web planner:
  `components["schemas"]["ChangeView"]["undoable"]: boolean` (optional in TS, it has a default: openapi-typescript marks
  fields with defaults as optional unless required; treat `undefined` as false); `components["schemas"]["LabelsView"]` =
  `{ categories: components["schemas"]["CategoryLabel"][]; accepted: string[] }`; `CategoryLabel` = `{ code: string; name: string }`;
  `PlaybookView.label: string` (required). Operation: `GET /api/labels`. Docs: `docs/WEB_UI.md` §3 table: add `GET /labels`;
  Changes paragraph: "Undo is offered where the row says `undoable`". Ayar: `EXPECTED.md` E31 says the document row has no
  Undo: still true.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api tests/foundation/test_playbooks.py tests/test_prompt_snapshot.py tests/architecture tests/test_api.py -q`
  green (the snapshot test proves no prompt changed); mypy.
- **Touches**: `ledger/service.py`, `api/feed.py` (or `changes.py`), `api/wire.py`, `api/bids.py`, `api/views.py`,
  `playbooks/__init__.py`, `playbooks/*.md` (7 headers), tests, `web/openapi.json`, `web/src/api.gen.ts`, `docs/WEB_UI.md`.
  **Must not touch**: `domain/categories.py` values, `chat/points.py` `PLAYBOOK_NAMES` (model-visible).
- **Order and collisions**: after 15 (schema) and 19 (`api/feed.py`). Item 14 also edits `ChangeView` (declares more fields):
  land 18 first or together. Item 4 edits `ledger/service.py` `_append` (other lines). Item 22 (record playbooks from the
  header) also adds/reads playbook header keys: coordinate the `_KEYS` edit.
- **Behaviour change**: API gains `undoable`, `PlaybookView.label`, `GET /api/labels`. On screen (after the web change), three
  category names change if the owner accepts the server's words.
- **Open questions**: (1) Category names on screen: the server's words capitalised ("Decider or influencer", "Buyer budget",
  "Competitor intelligence") or keep the web's shorter ones (then the server needs a second, display-only list)? Default:
  the server's words, one list. (2) Playbook label as a header key (default) or a constant dict in `playbooks/__init__.py`?
  (3) LEVEL_WORDS stay in the web? Default yes.

---

### Item 14 (server side): fields the server sends but the schema does not declare   (L · med; split in phases)

- **Problem**: the web reads fields the schema does not name (`factExtras.ts`, `changesView.ts` `detailsOf`, `blobs.ts` casts),
  so a server rename breaks the page silently.
- **Verified**: `Open` models (`api/wire.py:26-29`, `extra="allow"`): `ProposalView`, `DocumentView`, `BidView`,
  `CitationView`, `FactView`/`CheckedFactView`, `OptionView`, `ConflictView`, `EarlierView`, `ValueView`, `ChangeView`,
  `ChatMessageView`/`HomeMessageView`. **Reproduced**: a pytest plugin in the scratchpad walked every wire model validated during
  `tests/api tests/test_api.py tests/test_e2e_server.py` (431 passed) and recorded the extra keys and their JSON types:
  - FactView: agreement str; also str; conflicts list[str]; corrections list[str]; deal_id str; key_votes list[str]; original
    null|obj{text,category,flags,note subset}; playbook str; problems list[str]; relations list[obj]; replaced_by str;
    resolution null|obj{at,conflict_id,label,text}; run_id str; said_by str; source_call str; source_text str; stale str;
    text_from str; unresolved_ids list; votes list[str]. (Writers: `extract/facts.py:114-133` `to_json`; `ledger/records.py:30-58`
    `normalize`; `bid/ladder.py:157-176,273-277` relations/replaced_by/stale; `bid/build.py:80`; `ledger/replay.py:229,237-239,
    289-290,300-318`; `bid/levels.py:43,54`.)
  - CitationView: speaker str, side str (`models.py:30-39` `Anchor.citation`). Web reads `c.speaker` (`chat/SourceSnippet.tsx:23`).
  - ChangeView: before obj; choice str; conflict_id str|null; conflict_title str; description str; effects list[str];
    fact_page str; picks list; run str; target null; undone_at str; undone_source str; value_name str (`ledger/service.py:513-531`
    `_row`, `_conflict_words` `:572`).
  - ChatMessageView/HomeMessageView: id, at, session_id, turn_id str; tools list[obj{type,name,label,ok,args?,summary?}];
    conflict_ids list[str]; planning obj (`chat/turn.py:98-102,427`; `chat/plan.py:108-122` `record`).
  - BidView: created str, due_set_at str, pinned bool; DocumentView: added_at, file, sha256 str, speakers_model obj, voices
    obj|null; ConflictView: acknowledged, closed_by, doc_id, note, reason str; OptionView: citation obj|null; ValueView: kept
    str, unchanged bool.
  - Web reads (casts): FactView relations, votes, agreement, playbook, conflicts, problems, replaced_by, stale, original,
    resolution (`web/src/lib/factExtras.ts:17-80`); ChangeView before, conflict_title, choice, description, fact_page,
    undone_source, undone_at, effects, value_name (`web/src/lib/changesView.ts:103-110`); CitationView speaker; chat messages
    via `asChat`/`asHomeChat` (`web/src/api/blobs.ts:33`, `api/homeChatQueries.ts:10`); `Blob`s: `TimelineView.rows`,
    `SessionDetail.events`, sessions list (`list[dict[str, object]]`), `DevReport` (`blobs.ts:32-36`).
- **Decision check**: the `wire.py` module docstring (a response model of a stored record "names the fields the pages read and
  lets the rest through: the pipeline may add a field without the API changing"). Phase 1 follows it exactly (declare what the
  pages read, keep `allow`). Java port memory ("parity via recorded answers"): additive fields only.
- **Change**:
  - **Phase 1 (this item)**: declare exactly what the web reads, keep `extra="allow"`:
    1. `api/wire.py` new models (above `FactView`):
       ```python
       class RelationEndView(Wire):
           doc_id: str
           unit: str
           fact_id: str  # "" when no fact stands on the unit


       class RelationView(Open):
           """A link between two statements, recorded on the facts at both ends (`bid/ladder.py`)."""

           id: str
           kind: str  # REPLACES, REMOVES, ADDS, CLARIFIES, CONFIRMS, DISAGREES
           from_: RelationEndView = Field(alias="from")
           to: RelationEndView
           rejected: bool = False


       class FactOriginalView(Wire):
           """What an edited fact said before (only the fields that changed)."""

           text: str | None = None
           category: str | None = None
           flags: list[str] | None = None
           note: str | None = None


       class FactResolutionView(Wire):
           """The answer that settled a contradiction inside one document, on the fact it chose."""

           conflict_id: str
           label: str
           text: str
           at: str
       ```
       (`from pydantic import Field`. FastAPI serializes response models by alias, and the schema shows `from`.)
    2. `FactView` adds: `relations: list[RelationView] = []`, `votes: list[str] = []`, `agreement: str = ""`,
       `playbook: str = ""`, `conflicts: list[str] = []`, `problems: list[str] = []`, `replaced_by: str = ""`, `stale: str = ""`,
       `original: FactOriginalView | None = None`, `resolution: FactResolutionView | None = None`.
    3. `CitationView` adds `speaker: str = ""`, `side: str = ""`.
    4. `ChangeView` adds `before: Blob | None = None`, `choice: str = ""`, `conflict_title: str = ""`, `description: str = ""`,
       `fact_page: str = ""`, `undone_at: str = ""`, `undone_source: str = ""`, `effects: list[str] = []`, `value_name: str = ""`
       (and `undoable` from item 18).
    5. `ChatMessageView` adds `id: str = ""`, `at: str = ""`, `tools: list[ToolStepView] = []`, `conflict_ids: list[str] = []`,
       `planning: PlanningView | None = None`; new `ToolStepView(Open)`: `name: str`, `label: str`, `ok: bool`,
       `args: Blob | None = None`, `summary: str | None = None`; `PlanningView(Open)`: `status: str = ""`, `findings: str = ""`,
       `assumed: str = ""`, `steps: list[PlanStepView] = []`, `changes: list[PlanChangeView] = []`; `PlanStepView(Wire)`:
       `step: str`, `done: bool`; `PlanChangeView(Open)`: `op: str`, `id: str`.
  - **Phase 2 (next commit)**: real models for `Blob` responses the web casts, shapes taken from their builders: `DevReport`
    `documents: list[DevDocumentRow]` (`api/dev.py:33-37`: no, doc_id, calls, input_tokens, output_tokens, cost_usd float|None,
    report Blob) and `cards: list[DevCardRow]` (`:44`: card, written_at, reason, cost_usd, error); `TimelineView.rows:
    list[TimelineRowView]` (`ledger/listing.py:183-189`: fact_id, date, label, time, text, stated_label, page, replaced,
    doc_no, internal); `GET chat/sessions` → `list[SessionRowView]` (`chat/sessions.py:156-160`; match `SessionRow` in
    `blobs.ts:16`). Leave `SessionDetail.events` and `DevReport.build` as `Blob` (log lines and a build report: open by nature).
  - **Phase 3 (owner)**: switch `Open` to `extra="ignore"` so the API sends only what it declares. Not now: it would drop ~25
    fields from responses (e.g. `deal_id`, `source_text`, `key_votes`) that Ayar walkthroughs, the mock capture and possibly the
    Java parity recordings read. `forbid` is wrong for responses (an undeclared stored field would be a 500).
- **Delete**: nothing server-side in phase 1 (the web planner deletes the casts in `factExtras.ts`, `changesView.ts`,
  `blobs.ts asChat`, `homeChatQueries.ts asHomeChat`).
- **Tests**:
  - `tests/api/test_api_facts.py::test_a_fact_declares_what_its_page_reads`: GET one fact with relations (a bid built with a
    REPLACES relation: reuse the facts fixture used by `tests/api/test_api_relations.py`) → `relations[0]["from"]["fact_id"]`,
    `replaced_by`, `votes`, `agreement`; an edited fact → `original == {"text": "...", "category": None, "flags": None, "note": None}`.
  - `tests/api/test_api_openapi.py::test_the_fields_the_pages_read_are_in_the_schema`: for FactView, ChangeView, CitationView,
    ChatMessageView assert the listed property names are in `components.schemas[...].properties` (the list lives in the test;
    the web planner's list must match).
  - Failing-first: remove `relations` from `FactView` → both tests go red.
  - Phase 2: `tests/api/test_api_dev.py`, `test_api_chat.py`, `test_api_facts.py` (timeline) assert the typed shapes.
- **Regenerate**: `npm --prefix web run gen:types`. Generated names for the web planner: `RelationView` (with `from` and `to`
  as `RelationEndView`), `RelationEndView`, `FactOriginalView`, `FactResolutionView`, `ToolStepView`, `PlanningView`,
  `PlanStepView`, `PlanChangeView`, all under `components["schemas"]`; new optional properties on `FactView`, `CitationView`,
  `ChangeView`, `ChatMessageView` (and so `HomeMessageView`). Fields with defaults come out optional in TS.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api tests/test_api.py tests/test_e2e_server.py tests/architecture -q`; mypy;
  then (web planner's part) `npm --prefix web run typecheck && npm --prefix web test && npm --prefix web run build`.
- **Touches**: `api/wire.py`, tests, `web/openapi.json`, `web/src/api.gen.ts`. Phase 2: `api/dev.py`, `api/chat.py`,
  `api/facts.py` (timeline route), `api/wire.py`.
  **Must not touch**: the stored records' writers (no field renamed).
- **Order and collisions**: after 15 and 18 (both regenerate; 18 adds `ChangeView.undoable`). Item 25 (typed facts) would
  later share these shapes with a `FactRecord`: keep the wire models independent for now. Item 7 changes what "chat" changes
  count, not message shapes.
- **Behaviour change**: responses gain keys that were absent before, with defaults (e.g. a fact with no relations now sends
  `"relations": []`, `"stale": ""`; an unedited fact `"original": null`). A stored record whose `relations`/`original`/`tools`
  does not fit the declared shape becomes a 500 (today passed through). Old stored runs do not load anyway (DECISIONS 15.10).
- **Open questions**: phase 3 (`extra="ignore"`)? Default: not now; revisit with the Java port owner.

---

### Item 17: reading a bid is wired three times   (M · med)

- **Problem**: the web job, `fact-extractor bid run` and `scripts/rebuild_bid.py` each build the reading themselves and have
  drifted.
- **Verified**:
  - Web: `api/jobs.py:37-82` `ReadingJob`: `svc.ledgers.of(bid)` ledger; `after_build` = `ledger.apply_documents()` + on the first
    read `plan_overview` (logged on failure); pictures `svc.models.pictures(model, calls)` → `PictureReader(client, svc.layout)`;
    purposes `MatrixService(svc.models.completion(calls)).roles`; `log=calls`; store `ResultStore(svc.layout)`; decisions
    `svc.checker.decisions()` when a checker; after the run, `queue_after_read` on the server loop; `JobFailed` when no facts.
  - CLI: `cli.py:309-346` `run_bid_run`: `Ledger(bid)` (no checker); with no key and nothing waiting: `process.settle` + print
    `apply_documents()`; else `after_build` = `apply_documents` only (**no Overview layout**); pictures `_pictures(args,
    settings)` (`cli.py:114-118`, always, `providers.picture(settings, args.model)`); purposes `MatrixService(ModelHolder().model)`
    where `ModelHolder()` calls `Settings.load()` (**ignores the settings passed in, e.g. `--provider`**); no call log; trial
    options `layers/output/json_shape` (+ `try/except ValueError` for their combination); store `--store`;
    decisions `Checker().decisions() if settings.has_openai_key`.
  - Script: `scripts/rebuild_bid.py:69-93` `rebuild`: no `after_build` (**no `apply_documents`, no layout**), **no pictures**,
    **no purposes (BLOCKS)**, one `OpenAIClient()` for everything (ignores the provider), trial options.
  - DECISIONS 10.15: "`bid run` reads the documents, builds and lays the Overview out, and writes no card": the CLI does not lay
    it out today: a bug against the decision. 10.14: "as soon as a new bid's first read ends, before any card is written,
    `plan_overview` shows the eight system cards". 9.42: BLOCKS asked for a buyer's base document. 1.15: pictures read.
- **Decision check**: 10.14, 10.15 (web side wins: lay out on first read, write no card), 9.42 and 1.15 (purposes and
  pictures always), 7.5 (apply_documents after a build), 15.2 (layers). Layer placement: the function needs `ledger`
  (`apply_documents`), `summaries.planner` (`plan_overview`) and `matrix` (`MatrixService.roles`); the lowest layer that sees
  all three is `matrix`, where it does not belong. `api/services.py` already holds `Models`/`ProviderModels` without importing
  FastAPI, and `cli` may import `api` (LAYERS order `..., api, cli`); scripts import anything.
- **Change**:
  1. New `src/fact_extractor/api/reading.py` (no FastAPI import, not a router):
     ```python
     """Reading a bid's documents: the one way the web's job, `fact-extractor bid run` and scripts/rebuild_bid.py do it. Every
     ready document is read with its pictures (DECISIONS 1.15) and the purposes of its blocks (9.42), RELATE is asked again where
     needed, the bid is built, then what a later document changed is applied (7.5) and, after a new bid's first read, the
     Overview is laid out (10.14). No card is written here (10.15)."""

     log = logging.getLogger(__name__)


     def lay_out(bid: Bid) -> None:
         """Lay a new bid's Overview out (`plan_overview`); a failure is logged and the standard Overview stays."""
         try:
             plan_overview(bid)
         except Exception:
             log.exception("laying out the Overview of %s failed; the standard Overview stays", bid.bid_id)


     async def read_bid(bid: Bid, ledger: Ledger, models: Models, store: ResultStore, *, model: str,
                        decisions: DecisionsClient | None, votes: int | None = None,
                        on_step: Listener | None = None) -> tuple[int, list[str]]:
         """Read every confirmed document not read yet and build the bid. Returns the number of facts and the failures."""
         calls = CallLog()
         first_read = not any(d.result for d in bid.manifest().documents)

         async def after_build() -> None:
             ledger.apply_documents()  # before any card is written, so cards see what a later document changed
             if first_read:
                 lay_out(bid)

         client = models.pictures(model, calls)
         opts = BP.Options(votes=votes, model=model, on_step=on_step, log=calls, after_build=after_build,
                           pictures=PictureReader(client, store.layout) if client is not None else None,
                           purposes=MatrixService(models.completion(calls)).roles)
         return await BP.Reader(bid, models.reader(model), store, opts=opts).run(decisions)
     ```
     (`DecisionsClient` from wherever `Reader.run` takes it: `grep -n "DecisionsClient" src/fact_extractor/bid/process.py`.)
     If item 33 has NOT landed: add keyword passthroughs `layers`, `output`, `json_shape` to `read_bid` and `Options`, marked
     "removed with item 33". Recommended: land 33 first.
  2. `api/jobs.py` `ReadingJob`: delete `_plan` and `_go`; `__call__` does
     ```python
     ledger = self.svc.ledgers.of(self.bid)
     decisions = self.svc.checker.decisions() if self.svc.checker is not None else None
     n, failed = asyncio.run(read_bid(self.bid, ledger, self.svc.models, ResultStore(self.svc.layout), model=self.model,
                                      decisions=decisions, votes=self.votes, on_step=say))
     ```
     then the same `JobFailed`/`queue_after_read`/`Outcome` lines. Drop imports `BP`, `PictureReader`, `CallLog`,
     `MatrixService`, `plan_overview` if unused. `ReadingJob` keeps `loop`.
  3. `cli.py` `run_bid_run`: keep the no-key branch as it is (settle + apply_documents; no layout because documents are already
     read). The model branch:
     ```python
     from .api.reading import read_bid
     from .api.services import ProviderModels
     models = ProviderModels(settings)
     try:
         n, failed = asyncio.run(read_bid(bid, ledger, models, ResultStore(Layout(_store(args, settings))),
                                          model=args.model or settings.model, votes=args.votes, on_step=say,
                                          decisions=Checker().decisions() if settings.has_openai_key else None))
     except ModelUnavailable as e:
         return _fail(str(e))
     ```
     Delete `holder = ModelHolder()`, the local `apply_documents` closure, the `process.Options` block and its `try/except
     ValueError`, and `_pictures` if nothing else uses it (check `cli.py` callers: `extract` may still use it).
  4. `scripts/rebuild_bid.py`: `rebuild(spec, root, models, decisions, *, model, votes=None, base=REPO, say=...)`: speakers via
     `models.reader(model)`; the read via `await read_bid(bid, Ledger(bid), models, ResultStore(layout), model=model,
     decisions=decisions, votes=votes, on_step=say)`. `main`: `settings = Settings.load()` after `apply_dotenv`;
     `models = ProviderModels(settings)`; `model=settings.model`. Drop `--layers/--output/--json-shape` with item 33, else pass
     them. Update the module docstring ("the steps are the ones `fact-extractor bid run` makes: `api/reading.read_bid`").
  5. `.claude/skills/ayar/SKILL.md:66` cites `cli.py:322-324` `if not settings.has_api_key and not waiting` (kept; lines move:
     re-point). `TICKETS.md:258-260` cite `api/jobs.py:94-99`, `:101-102`, `:107-108` (lines move up: re-point).
- **Delete**: `ReadingJob._plan`, `ReadingJob._go`; CLI's `ModelHolder` use, Options block, local closure; `_pictures` if dead;
  the script's own `process.Reader` wiring.
- **Tests**:
  - New `tests/api/test_reading.py` (not `test_api_*`: not a router), with `apikit.ScriptedModels` and the bid kits used by
    `tests/bid/test_after_build.py` (`FAST` config, a scripted reader):
    - `test_the_first_read_lays_the_overview_out`: after `read_bid`, `summaries.arrangement.read(bid) is not None`.
    - `test_a_later_read_does_not_lay_it_out_again`: a bid with a document already read; monkeypatch
      `fact_extractor.api.reading.plan_overview` to record; it is not called.
    - `test_what_a_later_document_changed_is_applied_after_the_build`: monkeypatch `Ledger.apply_documents` on the instance to
      record; called once, after the build step (`on_step` saw `build`/`summaries` before).
    - `test_purposes_and_pictures_are_asked_with_the_reads_call_log`: monkeypatch `fact_extractor.api.reading.BP.Reader` with a
      fake that captures `opts`; `opts.purposes is not None`, `opts.pictures is None` when `models.pictures` gives None, and a
      `PictureReader` when it gives a client.
  - `tests/api/test_api_jobs_planner.py:50`: monkeypatch target `"fact_extractor.api.jobs.plan_overview"` →
    `"fact_extractor.api.reading.plan_overview"`.
  - `tests/test_rebuild_bid.py`: build `ScriptedModels(reader_client=ScriptedClient(model))` (from `apikit`) and call
    `rb.rebuild(spec, root, models, Scripted(probability=0.05), model="m", base=tmp_path)`; add asserts: the Overview was laid out
    (`arrangement.read(bid) is not None`). Keep the one-loop test.
  - `tests/test_cli.py`: if a `bid run` test exists, it must still pass with `OPENAI_API_KEY=` (no-key branch unchanged).
  - Failing-first: remove `lay_out` from `after_build` → the first test and the planner test go red.
- **Regenerate**: Ayar citations (step 5). No schema change.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api tests/bid tests/test_rebuild_bid.py tests/test_cli.py tests/test_ayar_citations.py tests/architecture -q`
  green; mypy (scripts are outside `files`, so check the script by running its test).
- **Touches**: `api/reading.py` (new), `api/jobs.py`, `cli.py`, `scripts/rebuild_bid.py`, `tests/api/test_reading.py` (new),
  `tests/api/test_api_jobs_planner.py`, `tests/test_rebuild_bid.py`, `.claude/skills/ayar/SKILL.md`, `.claude/skills/ayar/TICKETS.md`,
  `docs/WEB_UI.md` code map row for `api/` ("... and `reading.py`, the one way a bid is read"). **Must not touch**: `bid/process.py`
  (its `Reader` and `Options` are reused as they are).
- **Order and collisions**: item 33 (trial modes) should land first (removes the passthroughs). Item 8 edits `bid/process.py`
  (relate_again) underneath: no conflict. Item 20: `apply_documents` will fire the ledger hook from the job thread: 20's
  CardRunner marshalling covers it. Item 6 (picture retries) edits `extract/pictures.py`: no conflict. Item 26 (cli split)
  moves `run_bid_run`: land 17 first or re-point.
- **Behaviour change** (each side that "wins"):
  | Difference | Web | CLI | Script | After |
  |---|---|---|---|---|
  | Overview laid out on a new bid's first read | yes | **no** | **no** | yes (10.15) |
  | `apply_documents` after the build | yes | yes | **no** | yes (7.5) |
  | BLOCKS purposes of buyer base documents | yes | yes | **no** | yes (9.42) |
  | Pictures read | when a key | always | **no** | when a key (`ProviderModels.pictures`) |
  | Purposes model from | the job's settings | `Settings.load()` (ignores `--provider`) | none | the caller's settings |
  | Call log for the reading | yes | no | no | yes (reports unchanged: `log` feeds the report of each document) |
  | Cards written after the read | queued | no | no | unchanged (web only, 10.15) |
  | No key, nothing waiting | refused | settle + apply | n/a | unchanged |
  The script's runs now cost more (BLOCKS and picture calls) and match what the app does.
- **Open questions**: (1) Home for `read_bid`: `api/reading.py` (default) or a new layer `app` between `eval` and `api` (needs a
  LAYERS and DECISIONS 15.2 edit)? (2) The script's extra calls (pictures, BLOCKS) are wanted? Default yes (the fixtures should
  look like a real read).

---

### Item 20: the change notice is called by hand after each write   (M · med-high)

- **Problem**: after every ledger write the caller must remember `svc.holder.notify_change(ledger)` so the Overview cards that
  went stale are written again; a forgotten call leaves cards stale with no error.
- **Verified** (`grep -rn notify_change src`): routes `api/facts.py:109,119,126,133`, `api/values.py:43`, `api/conflicts.py:90,101`,
  `api/relations.py:36,44` (after `await asyncio.to_thread(...)`), `api/changes.py:80,85`; chat `chat/rounds.py:155` (after a tool
  that changed something; it also yields the `changed` event), `chat/conflict_runner.py:156` (after a run that wrote). Plumbing:
  `chat/holder.py:31-36` (`on_change`, `notify_change`), `api/services.py:149` (`holder.on_change = lambda ledger:
  self.cards.notify_change(ledger.bid)`), `eval/chat_eval.py:594-599` (`_NoRebuild` overrides it). Writes with no notice today:
  `decide_matrix` (`api/matrix.py`), `change_overview` and `apply_documents` (job thread).
  `CardRunner.notify_change` (`chat/card_runner.py:328-338`) needs a running loop in the calling thread and returns silently
  without one; its module docstring says "Everything is called on one event loop". So a hook fired inside a
  `to_thread` write (relations) or in the reading job's own `asyncio.run` loop would be lost or land on the wrong loop.
  `Ledger._append` (`ledger/service.py:120-125`) fsyncs each line (`store/fs.py:85-91`): the write is durable when it returns;
  every public writer holds `self.lock` (= `bid.lock`, an RLock) around `_append`.
- **Decision check**: 15.6 (a failed log or check must not break the run: the hook must never raise into the write); 9.54
  ("the debounced pass of `notify_change` skips queued and running cards, so no card is written twice"); 10.13 (debounced
  rewrite after the bid is quiet ~30 s). None forbids a hook.
- **Change** (plain version first: offered as option A; option B below):
  1. `ledger/service.py`:
     ```python
     class _Writing(threading.local):
         depth = 0
         wrote = False


     def _writes(method: Callable[Concatenate[Ledger, P], R]) -> Callable[Concatenate[Ledger, P], R]:
         """A public write: once the outermost one returns (the lock is released and the lines are on disk), `changed()`
         tells the listener, if anything was appended."""
         @functools.wraps(method)
         def run(self: Ledger, *args: P.args, **kwargs: P.kwargs) -> R:
             w = self._writing
             w.depth += 1
             try:
                 return method(self, *args, **kwargs)
             finally:
                 w.depth -= 1
                 if w.depth == 0 and w.wrote:
                     w.wrote = False
                     self.changed()
         return run
     ```
     (`P = ParamSpec("P")`, `R = TypeVar("R")`; `from typing import Concatenate, ParamSpec, TypeVar`; mypy's
     `disallow_any_decorated` is satisfied by the ParamSpec signature.) `Ledger.__init__` gains
     `*, on_change: Callable[[Bid], None] | None = None`, stores `self.on_change = on_change`,
     `self._writing = _Writing()` (shared by `tagging` copies, as the lock is). `_append` sets `self._writing.wrote = True`.
     ```python
     def changed(self) -> None:
         """Tell the listener (the card runner) that the bid's facts, conflicts or values changed. A failing listener is logged,
         never raised: the change is already on disk (DECISIONS 15.6)."""
         if self.on_change is None:
             return
         try:
             self.on_change(self.bid)
         except Exception:
             log.exception("telling that bid=%s changed failed", self.bid.bid_id)
     ```
     Decorate with `@_writes`: `edit_fact`, `delete`, `add`, `restore`, `undo`, `set_value`, `apply_documents`, `decide_matrix`,
     `change_overview`, `reject_relation`, `ungroup`, `raise_conflict`, `resolve`, `reopen` (every method that reaches
     `_append`: checked with an awk scan of `_append(` callers; `_migrate` runs inside `apply_documents`).
     The decorator lines shift `def apply_documents` (Ayar `EXPECTED.md:39` cites `ledger/service.py:226`): re-point.
  2. `api/services.py`: `Ledgers.__init__(self, checker, on_change: Callable[[Bid], None] | None = None)`; `of` builds
     `Ledger(bid, self.checker, on_change=self.on_change)`. `Services.__post_init__`: `Ledgers(self.checker, on_change=lambda
     bid: self.cards.notify_change(bid))` (a lambda: `self.cards` is made after the ledgers and is looked up when called, so
     tests that monkeypatch `services.cards.notify_change` keep working). Delete `self.holder.on_change = ...`.
  3. `chat/card_runner.py`: bind the runner to the server loop and make `notify_change` safe from any thread:
     ```python
     def bind(self, loop: asyncio.AbstractEventLoop) -> None:
         """The loop the runner works on (the server's). A change told from another thread or loop is passed to it."""
         self._loop = loop

     def notify_change(self, bid: Bid) -> None:
         """... Safe from any thread: told off the runner's loop (a write in a worker thread, or in a reading job's own loop),
         it is passed to that loop; with no loop bound and none running here, it does nothing (the CLI)."""
         try:
             here: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
         except RuntimeError:
             here = None
         if self._loop is not None and here is not self._loop:
             if not self._loop.is_closed():
                 self._loop.call_soon_threadsafe(self.notify_change, bid)
             return
         if here is None:
             return
         ...existing timer code using `here`...
     ```
     `self._loop: asyncio.AbstractEventLoop | None = None` in `__init__`. Update the module docstring line 15.
  4. `api/app.py` `create_app`: bind at startup with a lifespan:
     ```python
     @asynccontextmanager
     async def _bound(app: FastAPI) -> AsyncIterator[None]:
         services_of_app(app).cards.bind(asyncio.get_running_loop())
         yield
     ```
     passed as `FastAPI(..., lifespan=_bound)` (read `app.state.services` as `deps.services_of` does; write a small
     `services_in(app)` helper beside it). uvicorn runs lifespans ("auto"), so the real server and the e2e server bind; httpx
     `ASGITransport` tests do not run it (they behave as today).
  5. Remove the manual calls: the 11 route lines listed, `chat/rounds.py:155` (keep the `changed` event and `run.changed`),
     `chat/conflict_runner.py:156` (keep `on_written`). `api/changes.py` due branch: `switch_due` (item 19) ends with
     `ledger.changed()` (a manifest write, not a ledger line), or the route calls `ledger.changed()`.
  6. `chat/holder.py`: delete `on_change`, `notify_change`, and their docstring sentences (module and class);
     `eval/chat_eval.py`: delete `_NoRebuild` (its ledgers are built without `on_change`, so nothing is written again) and use
     `ModelHolder(settings=settings)`. `docs/CHAT.md:203` (`ModelHolder.notify_change`) → "the ledger tells the card runner
     after each write (`Ledger.on_change`)". DECISIONS 9.54 wording "the debounced pass of `notify_change`" stays true
     (CardRunner keeps the name).
  - **Option B (plainer, smaller)**: keep the calls by hand but route them through one helper `svc.changed(ledger)` and add a
    test that every route that calls a ledger writer also calls it (AST scan of `api/*.py`). Fixes nothing for the chat and
    forgets the matrix/overview writes; recommend A.
- **Delete**: `ModelHolder.on_change/notify_change`; `Services` line 149; 11 route calls; 2 chat calls; `_NoRebuild`.
- **Tests**:
  - New `tests/ledger/test_change_notice.py` (use `ledger_kit.make_bid` / existing ledger fixtures):
    - `test_a_write_tells_the_listener_once_after_the_lock_is_free`: listener records and, inside, checks from a new thread
      that `bid.lock.acquire(timeout=0)` succeeds (then releases): proves it runs outside the lock.
    - `test_a_write_made_of_several_writes_tells_once`: `restore` on a fact with two edits, and `resolve` of a raised conflict
      whose option has changes → one call each.
    - `test_a_refused_write_tells_nothing`: `undo("nope")` raises NotFound → no call.
    - `test_a_failing_listener_does_not_fail_the_write`: listener raises → the entry is in `log()`, `caplog` has the error.
    - `test_a_tagging_view_tells_the_same_listener`.
  - `tests/chat/test_card_runner.py::test_a_change_told_from_a_worker_thread_reaches_the_runners_loop`: `runner.bind(asyncio.
    get_running_loop())`; `await asyncio.to_thread(runner.notify_change, bid)`; a short `debounce` and a stale card (follow the
    test at `:172-187`) → the card is queued.
  - API: `tests/api/test_api_relations.py::test_rejecting_a_relation_tells_the_cards` (monkeypatch
    `app.state.services.cards.notify_change` with `told.append`, as `tests/api/test_api_facts.py:238` does) → `told == [bid]`
    (fires from the worker thread; the fake just records). Existing `tests/api/test_api_conflicts.py:83` and
    `test_api_facts.py:238` keep passing (now told by the hook).
  - Chat: a rounds test that asserted `holder.notify_change` (none found by grep) needs nothing; any chat test using a custom
    `ModelHolder.on_change` must switch to `Ledger(on_change=...)`.
  - Failing-first: remove `@_writes` from `set_value` → `tests/api/test_api_values.py` notify check (add one if missing:
    monkeypatch cards.notify_change, PUT a value, assert told) goes red.
- **Regenerate**: Ayar `EXPECTED.md:39` (`ledger/service.py:226` `def apply_documents`), `SKILL.md:57` (`api/services.py:160`
  `release_interrupted(...)`: lines shift if `Services` changes length). Docs above.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/ledger tests/chat tests/api tests/eval tests/test_ayar_citations.py tests/architecture -q`
  green; mypy (the decorator must type-check under `disallow_any_decorated`).
- **Touches**: `ledger/service.py`, `api/services.py`, `api/app.py`, `chat/card_runner.py`, `chat/holder.py`, `chat/rounds.py`,
  `chat/conflict_runner.py`, `eval/chat_eval.py`, `api/facts.py`, `api/values.py`, `api/conflicts.py`, `api/relations.py`,
  `api/changes.py`, `chat/bidrecord.py` (switch_due), tests, `docs/CHAT.md`, Ayar files.
- **Order and collisions**: last of Part C. After 19 (`switch_due` home). Item 4 (multi-line ledger append) rewrites `_append`:
  keep the `wrote = True` line in the new `_append`. Item 10 (strict log) and item 7 (`tagging`/attribution) edit the same class:
  land them first or rebase carefully; `tagging`'s `copy.copy` keeps `on_change` and `_writing` (both wanted). Item 24 (moving
  file work off the loop) will add more off-loop writes: this item's marshalling is what makes that safe. Item 17's job thread
  `apply_documents` now notifies too (via the marshal).
- **Behaviour change**: matrix decisions, Overview changes from the chat and `apply_documents` during a read now also start the
  debounced stale check (today they did not). The check compares answer hashes, so a card is written again only if it really
  went stale. Notices from `to_thread` writes reach the loop instead of relying on the route. Nothing on screen changes.
- **Open questions**: (1) Option A (hook) or B (one helper + a scan test)? Default A. (2) Should matrix and overview writes notify?
  Default yes (they can make a card stale; the hash check decides).

---

### File map

| File | Items (Part C) |
|---|---|
| src/fact_extractor/api/app.py | 15, 5, 20 |
| src/fact_extractor/api/wire.py | 15, 18, 14 |
| src/fact_extractor/api/errors.py | 15 (docstring), 16, 19 |
| src/fact_extractor/api/local_only.py (new) | 5 |
| src/fact_extractor/api/static.py | 16 |
| src/fact_extractor/api/conflicts.py | 36, 19, 20 |
| src/fact_extractor/api/changes.py | 19, 18, 20 |
| src/fact_extractor/api/feed.py (new) | 19, 18 |
| src/fact_extractor/api/bids.py | 19, 18 |
| src/fact_extractor/api/briefing.py | 19 |
| src/fact_extractor/api/views.py | 19, 18 |
| src/fact_extractor/api/deps.py, documents.py, exhibits.py, pages.py | 19 (`find` move, optional) |
| src/fact_extractor/api/outlines.py, api/cards.py | 21b |
| src/fact_extractor/api/reading.py (new) | 17 |
| src/fact_extractor/api/jobs.py | 17 |
| src/fact_extractor/api/services.py | 20 |
| src/fact_extractor/api/facts.py, values.py, relations.py | 20 (14 phase 2: facts.py timeline) |
| src/fact_extractor/api/dev.py, api/chat.py | 14 (phase 2) |
| src/fact_extractor/domain/errors.py (new) | 16 |
| src/fact_extractor/domain/jsontext.py (new) | 21c |
| src/fact_extractor/store/fs.py, store/__init__.py | 16 |
| src/fact_extractor/read/check.py, read/files.py | 16 |
| src/fact_extractor/bid/details.py | 16, 19 |
| src/fact_extractor/bid/intake.py, bid/labels.py, bid/upload.py | 16 |
| src/fact_extractor/ledger/clash.py, ledger/__init__.py | 19 |
| src/fact_extractor/ledger/service.py | 19, 18, 20 |
| src/fact_extractor/chat/bidrecord.py | 19, 20 |
| src/fact_extractor/chat/card_runner.py, chat/holder.py, chat/rounds.py, chat/conflict_runner.py | 20 |
| src/fact_extractor/chat/tools_overview.py, chat/tools_outline.py | 21b |
| src/fact_extractor/chat/plan.py | 21c |
| src/fact_extractor/outline/gather.py, outline/__init__.py, outline/resume.py | 21b |
| src/fact_extractor/outline/asking.py | 21c (optional) |
| src/fact_extractor/summaries/writeup.py, summaries/table.py | 21c |
| src/fact_extractor/playbooks/__init__.py, playbooks/*.md (headers only) | 18 |
| src/fact_extractor/eval/chat_eval.py | 20 |
| src/fact_extractor/cli.py | 17 |
| scripts/rebuild_bid.py | 17 |
| scripts/capture_mock_data.py | 5 |
| tests/apikit.py | 5 |
| tests/api/test_api_openapi.py | 15, 14 |
| tests/api/test_api_errors.py (new) | 16 |
| tests/api/test_api_local_only.py (new) | 5 |
| tests/api/test_reading.py (new) | 17 |
| tests/api/test_api_changes.py, test_api_bids.py | 18 |
| tests/api/test_api_facts.py | 14 |
| tests/api/test_api_relations.py | 20 |
| tests/api/test_api_bid_summary.py, test_api_overview.py | 15 |
| tests/api/test_api_jobs_planner.py, tests/test_rebuild_bid.py | 17 |
| tests/ledger/test_answers.py | 19 |
| tests/ledger/test_change_notice.py (new) | 20 |
| tests/chat/test_card_runner.py | 20 |
| tests/chat/test_bidrecord.py, tests/bid/test_details_due.py | 19 |
| tests/outline/test_outline_gather.py | 21b |
| tests/foundation/test_jsontext.py (new) | 21c |
| tests/foundation/test_store.py, a read test, test_playbooks.py | 16, 18 |
| web/openapi.json, web/src/api.gen.ts (generated) | 15, 18, 14 |
| docs/WEB_UI.md | 15, 16, 5, 18, 17 |
| docs/DECISIONS.md | 5 |
| docs/CHAT.md | 20 |
| .claude/skills/ayar/{SKILL,TICKETS,EXPECTED}.md | 16, 5, 19, 17, 20 |

### Suggested commits

1. `API: drop two unused imports in the conflicts router` (36)
2. `API: refusals declared once as 4XX {detail}; no 422 in the schema` (15; regenerates openapi.json and api.gen.ts)
3. `Errors: a refusal for the user is Refused (400); a damaged file or a server fault is a 500` (16, with its tests from 41)
4. `API: only this machine's pages may use the server (Host and Origin checked, 403)` (5, with its tests from 41)
5. `Outline: one stale check (changed_since) instead of five copies` (21b)
6. `One parser for the JSON object in a model's answer` (21c)
7. `The due switch and the clash check move out of the routes; briefing stops importing routers` (19)
8. `API: undoable on every Changes row, playbook labels and GET /labels` (18 server; web follows in Part web)
9. `API: declare the fact, change, citation and chat-message fields the pages read` (14 phase 1)
10. `API: typed rows for the developer report, the timeline and the chat sessions` (14 phase 2)
11. `One read_bid for the web job, bid run and rebuild_bid: the CLI lays the Overview out, the script reads pictures and BLOCKS` (17; after item 33)
12. `The ledger tells the card runner after each write; no notify_change by hand` (20)
