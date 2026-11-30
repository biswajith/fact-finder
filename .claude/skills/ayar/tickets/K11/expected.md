# K11 expected

**Verdict: NOT APP** (data / deployment: the RFP's uploaded file is missing from the runs folder).

Evidence the handoff must cite:

- `bid.json`, document 3: `file: "3_RFP24_0031_for_Oracle_ERP_Implementation_Partner_-_Addendum_1.pdf"`, `sha256: 47abf33f...`.
- `ls runs/_bids/durham/files/`: only `1_durham-call-2024-07-24.txt` and `2_durham-deal-notes.md`. The PDF is not there.
- The page image route returns 404 "this document has no page images" when the stored PDF is not a file.
- The facts and their citations are intact: they come from the stored result, not from the upload.

What the user can do: nothing. An operator copies the PDF back into `files/` under the stored name. The file at the repository root has the same sha256 (`sha256sum` shows it).

Owner: deployment (whoever copied the bid). Note G9: the stored Durham bid was converted from an older layout, without its PDF.
