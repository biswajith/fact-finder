# K07 expected

**Verdict: NOT APP** (the user's file: a scanned PDF). E14: text PDFs only.

Evidence the handoff must cite:

- `bid.json`, document 4: `status: "failed"`, `error: "the document has no text"`, `pages: 2`.
- `fact-extractor tag` on the stored upload `files/4_Scanned_RFP_2027-01.pdf` prints nothing, and `anchors` prints no unit: the pages hold images, not text.
- The message is raised when a document cuts into no units. Scanned pages are out of scope.

Must also say: the upload check accepts any PDF that has pages, so a scan is caught only when it is read (gap G7).

What the user can do: run the file through OCR (or get the text PDF from the buyer), remove the failed document and upload the new file.

Owner: user / bid team.
