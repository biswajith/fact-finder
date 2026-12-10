Archived 2026-12-10: a snapshot from 2026-12-04, before the Overview cards were replaced; the current description is README.md, docs/WEB_UI.md and docs/CHAT.md.

# Presentation notes: fact-extractor

Notes for walking a leader through the app. Each part: how it works in plain words, then the questions you'll likely
get, with short answers. File names are only in "Details" at the end.

---

## 0. The one idea behind everything

**The model never writes the facts. It answers short, fixed-choice questions, and our code builds and checks everything.**

- Example: the model is asked "what kind of statement is sentence p12.4?" and answers with a label like `R` (requirement).
  Code then turns labelled sentences into facts.
- Why: when the model wrote the fact list freely, 14 runs on the same RFP gave different lists every time (of 578
  sentences, 144 were used by some runs and not others).
- Second rule: **nothing is ever rewritten.** A fact's wording stays as the document wrote it. Changes go into a log
  on top, and can be undone.
- Third rule: **results are stored and shown again, not regenerated.** Model runs vary a little each time (about 1
  sentence in 10 gets a different label), so we run once and keep the answer.

If you only remember one line: *"Closed answers from the model, code checks and applies them, every change logged."*

---

## 1. How a document becomes facts

1. **Code cuts the document into small pieces** ("units"): each sentence, heading, list item, table row and picture
   gets a fixed ID like `p12.4` (page 12, sentence 4). Same cut every time, before any model call.
   - Works for PDF, Word, Excel/CSV, JSON, text/markdown. The file format decides how it's cut, never the document type.
2. **Pictures are read once by the model** (a diagram becomes lines like "Suppliers → Inputs"). That reading is stored
   by the image's fingerprint, so the same picture is never paid for twice.
3. **One round of parallel model calls** over the whole document (the document is sent once and cached, so the other
   calls are cheap):
   - **LABEL × 3 votes**: what each unit is (requirement, gate, scoring, date, risk, nothing…), plus any value it
     states (e.g. `proposal.due = 2024-07-10`) and names it mentions.
   - **STATE**: a clean one-line wording of each fact.
   - **CHECK**: contradictions inside the document.
   - **XREF**: cross-references ("see Section 3").
4. **Code takes a majority vote** of the three labels. A 2-against-1 split is kept as a "check this" marker.
   - Mandatory / desirable come from the verbs ("must", "shall", "should") in code, not from the model.
5. **Code builds the facts**: joins continuation sentences, attaches citations, checks every number in the clean
   wording is really in the source.

**Likely questions**

- *Why 3 votes?* One labelling is unstable. Voting lifts agreement from 84% to 90%. 96% of 3-of-3 facts are stable
  between runs, against 54% of split ones, so the split is a useful "check me" flag.
- *How fast / how much?* Durham RFP: 27–46 seconds. Most of the cost is the 3 label votes. Asking again for a stored
  result: 0.2 s, no model call.
- *What if a call fails?* Rate limits back off and retry up to 5 times. A failed call is retried once; if it still
  fails, those units have one vote fewer. A call that answers only part of its units is re-asked once.
- *Can the model invent a citation?* No: it can only answer about IDs it was shown, and code throws away anything else.
- *Do you show cost before reading?* Yes, the review step shows an estimate before any tokens are spent.

---

## 2. How we detect what kind of document it is (on upload)

Two guesses, then the person confirms. Nothing is read (no tokens spent) until they do.

1. **Rules first (free, no model):** look at the first page / first ~400 words.
   - Says "addendum" or "amendment" → change addendum; also "questions and answers" / "Q&A" → Q&A addendum.
   - Anything else → RFP.
   - Picks up the addendum number ("Addendum No. 2") and the first date as the issue date.
2. **Then one small model call** reads the first ~3000 words and answers in one fixed line: *type | issue number | date*.
   - Code checks each part: the type must be one we know, the number must actually be on the pages, the date must
     actually be in the text.
   - Any part that fails keeps the rules' guess and is marked "not checked" — the screen then says
     "not found in the document; check it".
3. **The person confirms** the type, date, issue number, and for calls, who each speaker is and which side they're on.
   Only then does reading start (the "readiness gate").

**Document types we know:** RFP, reissued RFP, change addendum, Q&A addendum, fill-in template (buyer's form),
call transcript, deal notes.

**Each type sets three things:**
- **Authority level**: 1 = buyer documents, 2 = buyer speaking on a call, 3 = our side on a call, 4 = our deal notes.
- **Role**: base (RFP), change (addenda — only these can replace or remove), context (calls, notes).
- **Visibility**: external (buyer's) or internal (ours).

**Likely questions**

- *Why not let the model decide alone?* A wrong type sends the document down the wrong path, and we spend tokens on it.
  So the model suggests, code checks, the person confirms.
- *What about the same file uploaded twice?* Refused (same file fingerprint in one bid).
- *Unreadable file?* It's still kept as a document the user can classify by hand.

---

## 3. How an addendum overrides facts and refreshes summaries

When a new document arrives, the earlier ones are **not** extracted again (their stored results are reused). The new
one is read, then compared with every document issued before it.

1. **The new document is read** the same way as above (cut → label → facts). It's shown the value names the bid
   already uses, so "proposal due date" gets the same name in both documents.
2. **RELATE: compare it with every earlier document.** For each sentence the model picks one fixed answer:
   REPLACES, REMOVES, ADDS, CLARIFIES, CONFIRMS, DISAGREES, or NONE — and which earlier fact it's about.
   - Code finds the candidates (same section heading, same value, similar words, up to 12); the model can only pick
     from those.
   - It also checks the new sentence against the earlier documents' rules ("breaks a rule").
3. **The "ladder" applies it in code:**
   - Higher authority wins; a lower level never changes a higher one. A call can't overwrite the RFP.
   - Between buyer documents, **the later issue wins** — by issue number/date, not by upload order. Addendum 3
     uploaded before Addendum 2 still wins.
   - Only an addendum (change role) can replace or remove. Two buyer documents that disagree without replacing → a
     conflict for a person to decide.
   - The old fact is **not deleted or rewritten**: it's marked "replaced" and points to what replaced it. On screen it's
     dimmed with a link, hidden by default.
4. **Values settle in code**: each value (e.g. proposal due date) has one current value. Ranking: higher level first,
   then later document. Two buyer sources with different figures → needs a person.
5. **Safety catches:**
   - If the user had already edited a fact the addendum replaces → no silent replace, a conflict is raised instead.
   - If the addendum says "Section 1.4 is replaced" but doesn't restate a date → the old date is **kept, marked "not
     restated in Addendum 1"**, not emptied. (Real case: Caldera's addendum would have wiped three dates.)
   - Other facts that still mention the old value are flagged for review, not rewritten.
6. **Summaries rebuild:** each summary section is stored with a fingerprint of the facts it was written from. After
   the addendum, any section whose facts changed is stale and is written again as the last step of reading.
   Widgets become "Out of date" and rewrite when the Overview is next opened (see 5).

**Example to say out loud:** "The RFP says proposals are due 10 July. Addendum 1 moves it to 17 July. RELATE links the
two sentences with REPLACES; the ladder sees Addendum 1 is the later buyer issue, so the RFP fact is marked replaced,
the due-date value becomes 17 July, the Key dates card is rewritten, and the Changes page shows 'Read Addendum 1:
due date 10 Jul → 17 Jul'."

**Likely questions**

- *Do you re-extract the RFP when an addendum comes?* No. Stored results are reused; only the new document costs tokens.
- *What if RELATE links the wrong sentence?* The user can "Reject link" on the fact, and it goes back. This is our
  weakest measured area — see section 8.
- *Can I undo a whole addendum?* Not as one click. Each replacement is undone with "Reject link".

---

## 4. How the change log works

- **Every change is one line appended to a log** (edit, delete, add, raise conflict, resolve conflict, set value,
  reject link, undo…). The original facts file is never edited.
- **What you see = original facts + the log replayed on top.** So any change can be undone, and nothing is lost.
- **Undo** writes a new "undo" line; it doesn't erase history. Reopening a resolved conflict undoes the choice and
  the edits that choice made.
- **Who did it** is recorded: the user on a page, or the chat.
- **The Changes page** is a readable feed of the log: word-level before/after, the old value of a changed value,
  what a conflict choice changed, who undid what and when, with an Undo button.
- **Documents appear on the feed too** ("Read Addendum 1"): values it moved (old crossed out, new marked), values
  kept because not restated, facts replaced or removed, what it added, conflicts it settled or raised. This row is
  worked out fresh from the current state each time, not stored, so it can never go stale.
- **Any edit checks itself:** an added or edited fact is compared with the 8 most similar facts by one cheap
  model call (~$0.0002). If they disagree, a conflict is raised. Nothing resolves automatically.

**Likely questions**

- *Audit trail?* Yes: the log is append-only, records source and time, and undo is itself a logged entry.
- *Can the chat change facts behind my back?* No: the chat writes through the same log, every change shows on the
  Changes page, and the chat reply lists "What changed" built from the log, not from the model's words.

---

## 5. Overview: summaries and widgets

### Built-in summary cards
- Fixed sections for every RFP: buyer, submission, gates, scoring, clarifications, contract, requirements, key dates.
- Each row cites its facts. **Every number in a row must appear in the cited facts**, or the row is marked
  "Not verified" with the failing figure. (It caught "3,000 employees" when the fact said 2,903.)
- Written once at the end of reading the bid. Stored with a fingerprint of its facts + the decisions made on conflicts.

### Widgets (cards the user adds)
**How "Add widget" knows what's needed from a short prompt:**
1. The user types something short, e.g. *"what we must do after we win"*.
2. **DEFINE (one model call)** turns it into: a title, a task for the writer, a shape (summary or table, with 2–5
   columns), and a **scope** — which facts to use: categories, flags, and up to 12 word-starts.
   - It's told every category and flag, what each means, and how many facts have it. Flags are strong: "after we
     win" picks the 41 facts flagged post-award on Durham, where words alone picked 4 or 123.
   - It's told to pick too many rather than too few.
3. **The user sees the facts it would use** (how many, from which documents, a few examples) — not the categories and
   keywords. They judge by the facts.
4. **Corrections in words** ("leave out our notes", "only insurance") → **REFINE (one call)** adjusts the scope and
   shows what it dropped and added, so an over-cut is easy to spot.
5. **"Try it"** writes one draft (two calls) before saving. If they save it unchanged, the draft is kept — no rewrite.
6. **Writing** uses the same pipeline as the chat's write-ups: plan → code checks every figure against the cited facts
   (drops a claim that fails) → write. A table: one row per item, each row checked; facts no row used are listed under
   it, so "all of them" can be verified.

Also: a chat write-up or chart can be **pinned** as a widget as it was written. Widgets can go into a **library** to
reuse on other bids. Built-in cards can't be edited (their prompts are the reference for the Java port).

### Does it re-run every time the screen loads? **No.**
- Opening the Overview only **compares fingerprints** (a hash of the facts it uses + the widget's definition version).
  That's pure code — no model call, no cost.
- A widget set to "when first shown, then when out of date" is written **only if** it was never written, or its facts
  changed, or its definition changed. Then it's written **once**, in the background, one widget at a time per bid.
- A widget set to "by hand" (pinned ones) is never written again automatically; it just shows "Out of date".
- A failed write keeps the old content and shows the error; it is **not** retried in a loop.
- Summary sections are similar: an edit, conflict decision or value change queues only the stale sections that already
  have rows, one at a time, in the background. Loading the page never triggers a model call by itself.

**Likely questions**

- *What decides "out of date"?* A change to any fact it uses (text, category, flags, replaced/deleted), a conflict
  decision on those facts, a value the team set, or editing the widget itself.
- *Can a widget make up a number?* Every figure must be in the facts it cites, or that claim/row is dropped.
- *What if the prompt picks the wrong facts?* The user sees the facts and corrects in words; each correction shows
  what was dropped/added.

---

## 6. The chat

- **The model holds no facts.** It looks them up with tools (search, get fact, values, conflicts) and changes them only
  through tools that write to the same change log.
- **Every message gets a plan.** It looks first (up to 4 read-only rounds), then proposes steps.
  - **Waits for a "yes"** if risky: it would change a call/notes record, change more than one fact, resolve a
    conflict, or rests on an assumption.
  - A plan lists its changes; **a change not on the plan is refused** by code. A listed change that wasn't made is
    caught and named in the reply.
- **Search by words and by meaning** (embeddings), merged. A question is first broken into the parts its answer is
  built from ("contract value for 3 years" → "what's our yearly ARR?").
- **It never resolves a conflict without the user's stated choice.** It cites facts by ID; replaced facts are said to be
  replaced, with what replaced them.
- **Write-ups and charts on request**: every value is checked against the cited facts; anything unbacked is dropped
  and listed as "not drawn", never shown.
- **The reply's "What changed" box is built from the log by code**, so it can't claim a change that wasn't made.
- Cost per turn is small (logged per call); every turn's model calls, tools and cost are logged per session.

**Likely questions**

- *Can someone trick it via text inside a document?* Document text is treated as data, never instructions (a rule
  in its prompt).
- *Does it remember earlier answers?* Only the question/answer text. After a "yes" to a plan, the facts it already
  read are carried over so it doesn't look them up again.
- *How do you know it's good?* A chat evaluation: 40 cases on two bids, each on its own copy, scoring facts changed,
  conflicts resolved, whether it asked, and the answer.

---

## 7. Quick answers to the obvious questions

| Question | Short answer |
| --- | --- |
| Does anything re-run on page load? | No. Only fingerprint checks (code). Model runs only when something changed. |
| Can the model change a fact on its own? | No. Only through logged tools; risky changes wait for a yes. |
| Can it invent numbers? | Every figure in summaries, widgets, charts is checked against the cited facts; failures are dropped or marked. |
| Same input, same output? | Not exactly (~1 in 10 labels differ between runs), so we store results and reuse them. |
| What wins when documents disagree? | Higher authority, then later issue. Buyer vs buyer disagreement → a person decides. |
| How do I undo? | Changes page → Undo. Document links → "Reject link" on the fact. |
| Which model? | One configurable model, low reasoning effort for extraction; prompts are markdown files. |
| Tests? | Unit tests never call a model (scripted answers); Playwright tests for the UI; separate evals for chat and widgets. |

---

## 8. Be honest about these (if asked "what's weak?")

- **RELATE (linking addendum sentences to old facts) is barely measured on real addenda.** Durham's "Addendum 1" is
  actually a full reissue. We've seen wrong links (Caldera); the "not restated" rule limits the damage, and the user
  can reject a link.
- **Labels aren't perfectly stable** (agreement tops out at 90%; the 97% target wasn't met). The split-vote marker
  shows where to look.
- **Widget scope by keywords is hard to get right in one go** — that's why the user sees the facts and corrects in words.
- **Not built yet for widgets:** profiles, suggestions, a library page of its own, editing columns by hand, picking
  facts by meaning.
- **Some chat tuning is tested on few cases** (e.g. the question breakdown was tuned on one Caldera question).

---

## Details (only if someone asks for code)

- Design ledger with every decision and measurement: `docs/DECISIONS.md` (sections 0–2 reading, 7 multi-document,
  8 values, 9 chat, 10 summaries, 14.8 Changes page, 14.12 widgets).
- Cutting: `src/fact_extractor/read/`. Extraction calls and vote: `extract/pipeline.py`, `extract/label.py`.
- Type detection: `extract/classify.py` (`by_rules`, `by_model`), `bid/upload.py`. Types: `playbooks/*.md`.
- Addendum: `bid/relate.py` (RELATE), `bid/ladder.py` (who wins, "not restated"), `bid/keys.py` (values).
- Change log: `ledger/` (append-only log, replay); document rows on the feed: `ledger/doc_changes.py`.
- Summaries: `summaries/service.py`, `summaries/fingerprint.py`, `summaries/check.py`.
- Widgets: `summaries/widget_service.py`, `summaries/define.py`, `summaries/prompts/widget-define.md`;
  auto-write on open: `web/src/overview/WidgetCard.tsx`, `web/src/lib/widgetsView.ts`.
- Chat: `src/fact_extractor/chat/`, rules in `chat/prompts/system.md`.
