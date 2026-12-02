# UI mocks for approval: pictures and tables shown in the app (picture support, phase 3)

Static pages in the app's look (`mock.css` copies `web/src/tokens.css`), built by `python3 make.py`; the screenshots are
1440 wide, full page, made with Playwright. Nothing here is wired to the app.

**The data is real** except where a screen says otherwise: Durham's scope diagram (`p4.f1`) and its pic-3 reading
(`runs/_pictures/pic-3/`), the page 4 sentences, Table 2 (User Counts) as the reader cuts it over pages 7 and 8, the
Meter to Cash fact and the Buyer information rows of the golden Durham bid. Made up: the fact read from the diagram
(Durham has not been extracted with pictures yet), the chat answers' wording, and the unit IDs of the chips for pages 12,
13 and 16 in screen 6.

| # | Screen | What it adds |
|---|---|---|
| 1 | [Fact read from a picture](1-fact-from-picture.png) | "read from a picture" on the citation; the picture beside the model's reading, the fact's lines marked |
| 2 | [Fact from a table row](2-fact-from-table.png) | the whole table the row belongs to, joined over a page break, the row marked |
| 3 | [Overview](3-overview.png) | a row citing a picture fact shows the picture; a row citing 2+ rows of one table shows that table |
| 4 | [Chat](4-chat.png) | an answer citing a picture shows it once; a cited table row links to the whole table |
| 5 | [A document's pictures](5-document-pictures.png) | every picture beside its reading; set-aside and unread pictures listed small |
| 6 | [Chat summary](6-chat-summary.png) | "Summarise …" gives sections with short lead-ins, the picture or table under the section it explains, and a check line |

## Approved (2026-12-02)

The user approved all six screens with the proposed answer to every question below. The build follows them: the API
first (the "Would need API" list), then the pages, then the chat summary.

## Open questions

| # | Question | Proposed |
|---|---|---|
| 1 | Fact detail: the picture beside its reading with the fact's lines marked, or the picture alone? | Beside its reading |
| 2 | The whole table on a fact: open or folded? | Open up to 12 rows, folded above |
| 3 | Overview: show a picture under a row automatically when the row cites a fact read from it? | Yes; code decides from the cited facts, no model call |
| 4 | Overview: several tables under one row? | The first open, the others as links |
| 5 | Chat: the picture inline, a table as a link? | Yes (the dock is narrow) |
| 6 | A document's page: a Pictures section, with no "Read again" button? | Yes; readings change by reading version, for all pictures at once |
| 7 | Chat summary: built from the bid's facts (figure check, comparisons recomputed), with pictures and tables shown in the dock? | Yes; "Open as a page" for full width |

## Would need API

- `GET /api/bids/{bid}/documents/{no}/pictures/{unit}.png`: a picture from the stored file (Word part or PDF box).
- On a citation: `kind` (`picture`, `reading`, `table_row`, ...) and, for a reading, its picture's ID.
- `GET /api/bids/{bid}/documents/{no}/tables/{unit}`: the rows of the table a row belongs to, joined over page
  breaks, as header and cells.
- `GET /api/bids/{bid}/documents/{no}/pictures`: a document's pictures with their kind, title, lines and state.
- On an Overview row: the pictures and tables of its cited facts (worked out in code).
- A chat tool that writes a summary from the bid's facts (all, one document's, or a topic's): sections with lead-ins
  and the picture or table each shows, then the same checks as the POC's split mode (the picture POC, since deleted): every figure in
  the cited facts, each recorded comparison recomputed from its table.
