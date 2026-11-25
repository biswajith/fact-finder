# Step 6: frontend, mock first

Goal: rebuild `web/src` against the new API, one page at a time. Each page starts as a
mock in `web/mock` that you approve. The mock uses the real generated types and
fixtures captured from the API, so it shows only what the server can give
(DECISIONS §14.2).

## Foundation (before any page)

- **Stack.** React, Vite, TypeScript, React Spectrum, light theme only.
- **Routing.** React Router with one URL scheme:
  - `/` lists the bids
  - `/bids/:bid/(intake|overview|facts|conflicts|values|changes|dev)`
  - `?fact=f_…` opens a fact, so a fact can be linked
  - This replaces `?run=`, `?bid=`, `#/page`, and the open fact being kept only
    in state.
- **Server state.** TanStack Query (decided: the one new dependency).
  - A write invalidates the queries it touches, so an edit costs one request plus
    the refetches of what changed, not six.
  - Summary polling becomes a query with `refetchInterval` while a section is
    stale.
  - Job progress becomes a query while the job runs.
- **Local state.** Hooks per page; a reducer for the intake wizard. No global
  context with 26 members.
- **Types.** Generated from OpenAPI (step 5).
- **Errors.** One error style: an inline alert inside the region that failed, and
  a toast only for background jobs.
- **CSS.**
  - One token file (`tokens.css`) mapped onto Spectrum variables.
  - One CSS module per component.
  - No inline styles, and no raw `<button>` where Spectrum has one.
- **Helpers ported with their vitest files.** `chatBlocks`, `factTokens`,
  `changesView`, `sse`, the parts of `bidView` and `factsQuery` still used, and
  `chatWidth`.

## Mocks, in order

Each mock is a page in `web/mock`, opened with `npm --prefix web run mock`. I send
you a screenshot and the open questions; you approve it or ask for changes.

1. **Shell + bids list + bid home.**
   - One left nav inside a bid: Overview, Facts, Conflicts, Values, Changes.
     Developer is folded.
   - One bid switcher in the header.
   - The bid home shows intake steps until the first build, then the results.
   - The open question for this mock is answered here: "Documents" vs "Bids"
     naming. Proposal: "Bids" for the list, "Documents" for the intake step.
2. **Intake.** The current five-step wizard, kept, with the cuts already made.
   The confirm step shows the cost estimate from `/plan`.
3. **Facts + fact detail.**
   - Fact detail and chat both dock on the right today.
   - Proposal: the fact detail opens as a wide right panel, the chat is a drawer
     over it, and opening one closes neither.
   - The mock shows two variants for you to pick from.
4. **Overview.**
   - Summary cards with fixed rows, and Key dates as a timeline.
   - Each card has one "Show the facts" link into Facts, filtered. That replaces
     the three expanders.
   - The All/Bid/After-award switch stays, as a filter.
5. **Values (new).**
   - One row per key: the current value, where it comes from (document, level),
     other stated values, and a conflict badge.
   - Setting a value goes through `PUT /values/{key}`.
6. **Conflicts inbox.**
   - Every origin in one list, filterable by origin and status.
   - Each card shows the reason in words and what each option changes.
   - The Overview tile and the chat's inline cards link here.
7. **Changes and Developer.** The current activity feed, and one Developer page
   with the run report, costs and the chat log.

## Build per page

After a mock is approved:

- the page, with its CSS module
- vitest for its view helpers
- one Playwright smoke test against a server started on a fixture bid (a scripted
  model, no API key): load, do the page's main action, check the result

## Gate

- every page built from an approved mock
- vitest + Playwright + `tsc` green
- the bundle has no unused dependencies (`depcheck`)
- `web/mock` keeps only the approved mocks, as design references
