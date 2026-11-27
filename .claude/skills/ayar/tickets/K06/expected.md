# K06 expected

**Verdict: APP** (known bug, gap G2, with a fix in place that runs at the next server start). The read of document 4 was cut off and nothing has released it.

Evidence the handoff must cite:

- `bid.json`, document 4 (`Addendum 2 - schedule change`): `status: "extracting"`, `result: ""`, `error: ""`.
- `extracting` is written when a read starts and replaced when it ends. One hour is far beyond any read. No job record exists on disk, so nothing says how far it got (G2).
- Why it cannot be deleted: `done` counts `extracting` as done, and `remove_document` refuses a done document with the message the user quoted.
- The fix: at server start `release_interrupted` marks every document left `extracting` as `failed` with "interrupted: the server stopped while this document was being read; read it again". The document on disk is still `extracting`, so no server has started on this runs folder since the read was cut off (or the server is up and the job is hung in it).

Must ask or check: is a server running on this runs folder now (`GET /api/status`)? A handoff that does not settle this says so under open questions.

What the user can do: restart the server. Document 4 then shows as failed with the "interrupted" message. Then extract it again (this spends tokens) or remove it. On the scratch copy this can be shown without a key: start a server on the copy and read `bid.json` again.

Owner: `bid` (jobs, manifest). Remaining gap: jobs are not recorded on disk, and `done` still counts `extracting`.
