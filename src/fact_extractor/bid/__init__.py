"""A bid: several documents about one opportunity, read one by one and listed together
(25f8f7c:docs/rewrite/steps/04-bid-ledger.md).

A single RFP is a bid with one document. `process` reads each confirmed document (extract, or reissue, then RELATE) and stores
its result; `build` derives the bid's facts and conflicts from the stored results with no model call; `group`, `pairs` and
`breaches` (RULES) are the bid-level model calls. The ledger (`fact_extractor.ledger`) sits on top and holds the user's changes.
"""

from __future__ import annotations
