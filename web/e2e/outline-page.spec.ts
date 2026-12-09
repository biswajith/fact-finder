import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { resetChat } from './helpers';

type Json = Record<string, unknown>;

// The outline page: the bid's latest response outline in full. Its outlines live in a bid of their own, `outlined` (a copy of the
// made-up Harbor bid), which the e2e server makes anew with a stored outline on request (e2e/server.py), so Durham is never touched.
// Every change the page asks for is a chat message, shown in the docked chat. The page is two panes: the outline's nav (`Outline`)
// and the selected view (`Content`), which the URL names (`?view=`).

const BID = 'outlined';
const PAGE = `/bids/${BID}/outline`;
const AT = '2027-03-03T12:00:00Z';

/** Makes the bid anew with its full outline stored `fresh` (not stale), `stale`, or `none`; returns the outline's ID. */
async function makeOutline(request: APIRequestContext, made: 'fresh' | 'stale' | 'none' = 'fresh'): Promise<string> {
  const res = await request.post(`/api/test/outline-page?made=${made}`);
  expect(res.ok(), `making the bid ${BID} with a ${made} outline`).toBeTruthy();
  await resetChat(request, BID);
  return ((await res.json()) as { id: string }).id;
}

/** The bid's chat: each message sent is kept in `sent` and answered "Noted."; the history holds what was sent, each with its answer. */
async function fakeChat(page: Page, sent: Json[]): Promise<void> {
  await page.route(`**/api/bids/${BID}/chat`, (route) => {
    if (route.request().method() === 'POST') {
      sent.push(route.request().postDataJSON() as Json);
      const done = { type: 'done', message: { id: `m_a${sent.length}`, role: 'assistant', at: AT, text: 'Noted.' } };
      return route.fulfill({ contentType: 'text/event-stream', body: `data: ${JSON.stringify(done)}\n\n` });
    }
    return route.fulfill({ json: sent.flatMap((s, i) => [{ id: `m_u${i + 1}`, role: 'user', at: AT, text: String(s.message) }, { id: `m_a${i + 1}`, role: 'assistant', at: AT, text: 'Noted.' }]) });
  });
}

const nav = (page: Page) => page.getByRole('navigation', { name: 'Outline' });
const pane = (page: Page) => page.getByRole('region', { name: 'Content' });
const chatLog = (page: Page) => page.getByRole('complementary', { name: 'Chat' }).getByRole('log');

/** The outline page of the bid with the point of the first part given a headline and a long text, as the plan step writes them. */
async function withHeadline(page: Page): Promise<void> {
  await page.route(`**/api/bids/${BID}/outline`, async (route) => {
    const res = await route.fetch();
    const body = (await res.json()) as { parts: { key: string; plan: { must_show: Json[] } | null }[] };
    const plan = body.parts.find((p) => p.key === 'S1')?.plan;
    if (plan) plan.must_show = [{ text: 'The berth booking screen shows the quay first, then the date and the vessel (R1)', labels: ['R1'], headline: 'Show the booking screen' }];
    return route.fulfill({ response: res, json: body });
  });
}

test('the nav lists the entries and every part in the outline order, numbered, with ✦ for a proposed part and a dot for an open conflict', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`/bids/${BID}/values`);
  await page.getByRole('navigation', { name: 'This bid' }).getByRole('link', { name: 'Response outline' }).click();

  await expect(page).toHaveURL(/\/outline\?view=needs$/);
  await expect(nav(page).getByRole('heading', { name: 'Response outline', level: 1 })).toBeVisible();
  await expect(nav(page)).toContainText('Made 3 Mar 2027 · the whole response · 10 items');
  await expect(nav(page).getByRole('button', { name: 'Needs you, 4' })).toHaveAttribute('aria-current', 'true');
  await expect(nav(page).getByRole('button', { name: 'Your instructions, 3' })).toBeVisible();
  const parts = nav(page).getByRole('region', { name: 'The response' }).getByRole('button');
  await expect(parts).toHaveText([/1 Technical approach/, /Form B Pricing/, /Case studies/]);
  await expect(parts.filter({ hasText: 'Technical approach' })).toHaveAccessibleName('1. 1 Technical approach, 2 items, has an open conflict');
  await expect(parts.filter({ hasText: 'Form B Pricing' })).toHaveAccessibleName('2. Form B Pricing, 1 item');
  await expect(parts.filter({ hasText: 'Case studies' })).toHaveAccessibleName('3. Case studies, 1 item, proposed by the assistant');
  await expect(nav(page).getByRole('region', { name: 'Volume 1 Technical' })).toHaveCount(0);
  await expect(nav(page).getByRole('button', { name: 'Whole response' })).toContainText('2');
  await expect(nav(page).getByRole('button', { name: 'Packaging and sending' })).toContainText('1');
  await expect(nav(page).getByRole('button', { name: 'Left out and not criteria' })).toContainText('4');
});

test('the selected view is in the URL: choosing one changes it, Back returns to the one before, and a link opens it', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await expect(nav(page).getByRole('button', { name: 'Needs you, 4' })).toHaveAttribute('aria-current', 'true');
  await nav(page).getByRole('button', { name: 'Summary' }).click();
  await expect(page).toHaveURL(/view=summary/);
  await expect(pane(page).getByRole('heading', { name: 'Summary', level: 2 })).toBeVisible();
  await nav(page).getByRole('button', { name: '2. Form B Pricing, 1 item' }).click();
  await expect(page).toHaveURL(/view=part%3AS2/);
  await expect(pane(page).getByRole('heading', { name: 'Form B Pricing', level: 2 })).toBeVisible();

  await page.goBack();
  await expect(page).toHaveURL(/view=summary/);
  await expect(pane(page).getByRole('heading', { name: 'Summary', level: 2 })).toBeVisible();
  await page.goto(`${PAGE}?view=sending`);
  await expect(pane(page).getByRole('heading', { name: 'Packaging and sending', level: 2 })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: 'Packaging and sending' })).toHaveAttribute('aria-current', 'true');
  await page.goto(`${PAGE}?view=part:S9`); // a part the outline does not have: the page opens what needs the user
  await expect(pane(page).getByRole('heading', { name: 'Needs you', level: 2 })).toBeVisible();
});

test('up and down move through the nav, and Enter opens the entry', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await nav(page).getByRole('button', { name: 'Needs you, 4' }).focus();
  await page.keyboard.press('ArrowDown');
  await expect(nav(page).getByRole('button', { name: 'Summary' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(pane(page).getByRole('heading', { name: 'Summary', level: 2 })).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 2 items, has an open conflict' })).toBeFocused();
  await page.keyboard.press('ArrowUp');
  await expect(nav(page).getByRole('button', { name: 'Your instructions, 3' })).toBeFocused();
});

test('a part is a writer\'s brief: its facts, what it must show, the items answered and mentioned, the volume\'s rules, the plan and the instructions for it', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  const brief = pane(page).getByRole('article', { name: 'S1: 1 Technical approach' });
  await expect(brief.getByRole('heading', { name: '1 Technical approach', level: 2 })).toBeVisible();
  await expect(brief).toContainText('Part 1 · Section · Volume 1 Technical');
  await expect(brief).toContainText('Limit 20 pages');
  await expect(brief).toContainText('What it is for Shows how the berths and gates are run');
  await expect(brief).toContainText('What it is How berths are booked and gates run, day to day');
  await expect(brief).toContainText('Scored under C1');
  await expect(brief).toContainText('Open conflict An open conflict from our own records');

  const mustShow = brief.getByRole('region', { name: 'Must show' });
  await expect(mustShow.getByRole('button', { name: 'Show the full text of point 1: The berth booking screen' })).toBeVisible();
  await expect(mustShow).toContainText('1 item');
  await expect(mustShow).toContainText('Covers 1 of 2 items answered here.');
  await mustShow.getByRole('button', { name: 'Show the 1 not covered by any point' }).click();
  await expect(mustShow.getByRole('list', { name: 'Items no point covers' }).getByRole('button', { name: 'Show the full text of G1' })).toBeVisible();

  const answered = brief.getByRole('region', { name: 'Items answered here' });
  await expect(answered.getByRole('button', { name: /^Show the full text of / })).toHaveText(['Offer a three-year initial term with two one-year renewal options', 'Hold a current port security certificate']);
  await expect(answered.getByRole('listitem').nth(1)).toContainText('Pass/fail');
  await expect(answered.getByRole('listitem').nth(1)).toContainText('same as R5');
  await expect(brief.getByRole('region', { name: 'Also mentioned here' }).getByRole('button', { name: 'Go to Form B Pricing' })).toBeVisible();
  await expect(brief.getByRole('region', { name: 'Applies to all of Volume 1 Technical' }).getByRole('button', { name: 'Show the full text of R6' })).toHaveText('Number every page');
  await expect(brief.getByRole('region', { name: 'Risks' }).getByRole('listitem')).toHaveText(['The term may be read as two years after the call']);
  await expect(brief.getByRole('region', { name: 'Your instructions for it' }).getByRole('listitem')).toHaveText(['I1: in the technical part, lead with the berth booking screen']);
  await expect(brief).toContainText('No split. one topic');
});

test('a point shows its headline; a click shows its full words, and Expand all opens every point; without a headline the first words stand in', async ({ page, request }) => {
  await makeOutline(request);
  await withHeadline(page);
  await page.goto(`${PAGE}?view=part:S1`);
  const mustShow = pane(page).getByRole('region', { name: 'Must show' });
  const point = mustShow.getByRole('button', { name: /the full text of point 1: Show the booking screen/ });
  await expect(point).toBeVisible();
  await expect(mustShow.getByText('shows the quay first')).toHaveCount(0);
  await point.click();
  await expect(mustShow.getByText('The berth booking screen shows the quay first, then the date and the vessel', { exact: true })).toBeVisible();
  await point.click();
  await expect(mustShow.getByText('shows the quay first')).toHaveCount(0);

  await page.unroute(`**/api/bids/${BID}/outline`);
  await page.reload();
  await expect(pane(page).getByRole('region', { name: 'Must show' }).getByRole('button', { name: 'Show the full text of point 1: The berth booking screen' })).toBeVisible();
});

test('an item answered in a part is one line; a click shows what to say or that there is nothing to write', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  const answered = pane(page).getByRole('region', { name: 'Items answered here' });
  await expect(answered).not.toContainText('What to say');
  await answered.getByRole('button', { name: 'Show the full text of R1' }).click();
  await expect(answered).toContainText('What to say Give the three-year term and the two renewal options');
  await answered.getByRole('button', { name: 'Show the full text of G1' }).click();
  await expect(answered).toContainText('Nothing to write.');
  await answered.getByRole('button', { name: 'Hide the full text of R1' }).click();
  await expect(answered).not.toContainText('What to say');
});

test('a form shows the checks its plan failed, closed until opened, and what it is returned as is on the sending view', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S2`);
  const faults = pane(page).getByRole('region', { name: 'Checks failed' });
  await expect(faults.getByRole('button', { name: '1 check failed ▸' })).toBeVisible();
  await expect(faults.getByText('must_show names R9')).toHaveCount(0);
  await faults.getByRole('button', { name: '1 check failed ▸' }).click();
  await expect(faults.getByRole('listitem')).toHaveText(['must_show names R9, which is not an item of the part']);
  await expect(pane(page)).toContainText('Part 2 · Form · Volume 2 Commercial');
  await expect(pane(page).getByRole('button', { name: 'Previous part: 1 Technical approach' })).toBeVisible();
  await pane(page).getByRole('button', { name: 'Next part: Case studies' }).click();
  await expect(pane(page).getByRole('heading', { name: 'Case studies', level: 2 })).toBeVisible();
  await expect(pane(page)).toContainText('Part 3 · Section');
});

test('Packaging and sending shows the due date and where it comes from, the sending items, and the forms to return with what each is for', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await nav(page).getByRole('button', { name: 'Packaging and sending' }).click();
  await expect(pane(page).getByRole('region', { name: 'Due' })).toHaveText('Due: 19 March 2027 at 2pm (set by the team on 2 Mar 2027)');
  await expect(pane(page).getByRole('region', { name: 'Sending' }).getByRole('button', { name: 'Show the full text of R8' })).toHaveText("Deliver two printed copies to the Authority's office");
  const returned = pane(page).getByRole('region', { name: 'Forms and attachments to return' });
  await expect(returned.getByRole('listitem')).toHaveText([/Form B Pricing/]);
  await expect(returned.getByRole('listitem')).toContainText('Prices every line of the service');
  await returned.getByRole('button', { name: 'Open Form B Pricing' }).click();
  await expect(pane(page).getByRole('heading', { name: 'Form B Pricing', level: 2 })).toBeVisible();
});

test('Whole response lists what applies to all of it and what is scored across it', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await nav(page).getByRole('button', { name: 'Whole response' }).click();
  await expect(pane(page).getByRole('region', { name: 'Applies to the whole response' }).getByRole('button', { name: 'Show the full text of R7' })).toHaveText('Write in plain English');
  await expect(pane(page).getByRole('region', { name: 'Scored across the whole response' }).getByRole('button', { name: 'Show the full text of C2' })).toHaveText('The whole response is scored for clarity (10 points)');
});

test('Left out and not criteria has a tab for each list, each item with its reason', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await nav(page).getByRole('button', { name: 'Left out and not criteria' }).click();
  const tabs = pane(page).getByRole('tablist', { name: 'Lists' });
  await expect(tabs.getByRole('tab', { name: /^Left out/ })).toHaveAttribute('aria-selected', 'true');
  await expect(pane(page).getByRole('list', { name: 'Left out' })).toContainText('a right of the buyer, not ours to answer');
  await tabs.getByRole('tab', { name: /^Needs no response/ }).click();
  await expect(page).toHaveURL(/tab=none/);
  await expect(pane(page).getByRole('list', { name: 'Needs no response' })).toContainText('tells us what the buyer does');
  await tabs.getByRole('tab', { name: /^Not criteria/ }).click();
  await expect(pane(page).getByRole('list', { name: 'Not criteria' })).toContainText('no score is given');
  await tabs.getByRole('tab', { name: /^Not placed/ }).click();
  await expect(pane(page).getByRole('list', { name: 'Not placed' })).toContainText('no part fits');
});

test('Needs you lists the questions, the open conflicts with a link to Conflicts, and the items left out or not placed', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await expect(pane(page).getByRole('region', { name: 'Open questions' })).toBeVisible();
  const conflicts = pane(page).getByRole('region', { name: 'Open conflicts' });
  await expect(conflicts).toContainText('R1 in 1 Technical approach: in an open conflict');
  await expect(pane(page).getByRole('region', { name: 'Left out' }).getByRole('button', { name: 'Show the full text of R9' })).toHaveText('The Authority may cancel the tender');
  await expect(pane(page).getByRole('region', { name: 'Not placed' }).getByRole('button', { name: 'Show the full text of R11' })).toHaveText('Hold insurance of 5 million');
  await conflicts.getByRole('link', { name: 'Open in Conflicts' }).click();
  await expect(page).toHaveURL(/\/bids\/outlined\/conflicts\?id=/);
});

test('Put back… on a left-out item opens the instructions with the box filled in; Change in words fills it with the open part', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await pane(page).getByRole('button', { name: 'Put R9 back, in words' }).click();
  await expect(page).toHaveURL(/view=instructions/);
  const box = pane(page).getByRole('region', { name: 'Change the outline' }).getByRole('textbox', { name: 'Tell the outline what to change' });
  await expect(box).toHaveValue('Put R9 back in the outline: ');

  await nav(page).getByRole('button', { name: '2. Form B Pricing, 1 item' }).click();
  await pane(page).getByRole('button', { name: 'Change in words' }).click();
  await expect(page).toHaveURL(/view=instructions/);
  await expect(box).toHaveValue('In Form B Pricing: ');
});

test('Summary shows where every item went, and a segment opens the view that holds those items', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=summary`);
  const items = pane(page).getByRole('group', { name: 'Items' });
  await expect(items.getByRole('button')).toHaveText(['4In parts', '1Whole response', '1Volume rules', '1Sending', '1Left out', '1No response', '1Not placed']);
  await expect(pane(page).getByRole('group', { name: 'Criteria' }).getByRole('button')).toHaveText(['1Scored in parts', '1Scored across the whole', '1Not a criterion']);
  await expect(pane(page)).toContainText('Due: 19 March 2027 at 2pm (set by the team on 2 Mar 2027)');
  await items.getByRole('button', { name: 'In parts: 4. Open' }).click();
  await pane(page).getByRole('list', { name: 'Parts that answer items' }).getByRole('button', { name: 'Form B Pricing' }).click();
  await expect(pane(page).getByRole('heading', { name: 'Form B Pricing', level: 2 })).toBeVisible();

  await page.goBack();
  await items.getByRole('button', { name: 'Left out: 1. Open' }).click();
  await expect(page).toHaveURL(/view=leftout/);
  await expect(pane(page).getByRole('tab', { name: /^Left out/ })).toHaveAttribute('aria-selected', 'true');
  await expect(pane(page).getByRole('list', { name: 'Left out' }).getByRole('button', { name: 'Show the full text of R9' })).toBeVisible();
});

test('clicking a label opens the item\'s drawer with its text, status and mentions; its main place goes there; Esc closes it', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  const drawer = page.getByRole('dialog', { name: 'Item R2' });
  await pane(page).getByRole('region', { name: 'Also mentioned here' }).getByRole('button', { name: 'Open item R2' }).click();
  await expect(drawer).toBeVisible();
  await expect(drawer).toContainText('Price the gate fees for each gate');
  await expect(drawer).toContainText('Answered in Form B Pricing');
  await expect(drawer.getByRole('button', { name: 'Go to 1 Technical approach' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(drawer).toHaveCount(0);

  await pane(page).getByRole('region', { name: 'Also mentioned here' }).getByRole('button', { name: 'Open item R2' }).click();
  await drawer.getByRole('button', { name: 'Go to Form B Pricing' }).first().click();
  await expect(page).toHaveURL(/view=part%3AS2/);
  await expect(drawer).toHaveCount(0);
  await expect(pane(page).getByRole('region', { name: 'Items answered here' }).getByRole('button', { name: 'Show the full text of R2' })).toBeVisible();
  await pane(page).getByRole('button', { name: 'Open item R2' }).click();
  await drawer.getByRole('button', { name: 'Close the item' }).click();
  await expect(drawer).toHaveCount(0);
});

test('the drawer of an item says what to say and its conflict, and links to the fact it comes from', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  await pane(page).getByRole('region', { name: 'Items answered here' }).getByRole('button', { name: 'Open item R1' }).click();
  const drawer = page.getByRole('dialog', { name: 'Item R1' });
  await expect(drawer).toContainText('Offer a three-year initial term with two one-year renewal options');
  await expect(drawer).toContainText(/What to say\s*Give the three-year term and the two renewal options/);
  await expect(drawer.getByRole('link', { name: 'Open in Conflicts' })).toBeVisible();
  await drawer.getByRole('link', { name: 'R1: open the fact' }).click();
  await expect(page).toHaveURL(/\/bids\/outlined\/facts\?fact=f_/);
  await expect(page.getByRole('article', { name: 'Fact' })).toContainText('The initial contract term is three years, with two one-year renewal options.');
});

test('"Ask about this item" opens the chat with a question about the item in its box', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  await pane(page).getByRole('region', { name: 'Items answered here' }).getByRole('button', { name: 'Open item R1' }).click();
  const drawer = page.getByRole('dialog', { name: 'Item R1' });
  await drawer.getByRole('button', { name: 'Ask about item R1' }).click();
  await expect(page).toHaveURL(/chat=1/);
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('textbox', { name: 'Message' })).toHaveValue('Where is R1 answered in the response outline, and what should the response say?');
  await expect(drawer).toHaveCount(0);
});

test('All items is one table of every item; the type and status filters narrow it, and the nav\'s find box filters it', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await nav(page).getByRole('button', { name: 'All items' }).click();
  await expect(page).toHaveURL(/view=all/);
  const table = pane(page).getByRole('table');
  const labels = table.getByRole('row').filter({ has: page.getByRole('button', { name: /^Open item / }) });
  await expect(pane(page)).toContainText('Showing 13 of 13 items');
  await expect(labels).toHaveCount(13);
  const r2 = labels.filter({ has: page.getByRole('button', { name: 'Open item R2', exact: true }) });
  await expect(r2.getByRole('button', { name: 'Go to Form B Pricing' })).toHaveCount(1);
  await expect(r2.getByRole('button', { name: 'Go to 1 Technical approach' })).toHaveCount(1);

  await pane(page).getByRole('group', { name: 'Filter by status' }).getByRole('button', { name: 'Left out' }).click();
  await expect(pane(page)).toContainText('Showing 1 of 13 items');
  await expect(labels.getByRole('button', { name: 'Open item R9' })).toBeVisible();
  await pane(page).getByRole('button', { name: 'Clear filters' }).click();
  await pane(page).getByRole('group', { name: 'Filter by type' }).getByRole('button', { name: 'Criteria' }).click();
  await expect(pane(page)).toContainText('Showing 3 of 13 items');
  await expect(labels.getByRole('button', { name: /^Open item C/ })).toHaveCount(3);
  await pane(page).getByRole('group', { name: 'Filter by type' }).getByRole('button', { name: 'With a conflict' }).click();
  await expect(pane(page)).toContainText('Showing 0 of 13 items');
  await expect(pane(page)).toContainText('No item matches these filters.');
  await pane(page).getByRole('button', { name: 'Clear filters' }).click();

  await nav(page).getByRole('searchbox', { name: 'Find a part or an item' }).fill('gate fees');
  await expect(pane(page)).toContainText('Showing 1 of 13 items');
  await table.getByRole('button', { name: 'Show the full text of R2' }).click();
  await table.getByRole('button', { name: 'Open item R2' }).click();
  await expect(page.getByRole('dialog', { name: 'Item R2' })).toBeVisible();
});

test('the find box finds parts and items, and an item found opens where it sits with its drawer', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await nav(page).getByRole('searchbox', { name: 'Find a part or an item' }).fill('R11');
  const results = nav(page).getByRole('region', { name: 'Search results' });
  await expect(results).toContainText('0 parts · 1 item');
  await results.getByRole('button', { name: 'Open item R11' }).click();
  await expect(page).toHaveURL(/view=leftout&tab=placed/);
  await expect(pane(page).getByRole('list', { name: 'Not placed' }).getByRole('button', { name: 'Show the full text of R11' })).toBeVisible();
  await expect(page.getByRole('dialog', { name: 'Item R11' })).toBeVisible();

  await nav(page).getByRole('searchbox', { name: 'Find a part or an item' }).fill('pric');
  await expect(results).toContainText('1 part · 2 items');
  await results.getByRole('button', { name: '2. Form B Pricing, 1 item' }).click();
  await expect(pane(page).getByRole('heading', { name: 'Form B Pricing', level: 2 })).toBeVisible();
  await nav(page).getByRole('searchbox', { name: 'Find a part or an item' }).fill('zzz');
  await expect(results).toContainText('Nothing found for "zzz".');
});

test('a stale outline says the bid changed and cannot be changed in words; a fresh one says neither', async ({ page, request }) => {
  const changed = page.getByRole('heading', { name: 'The bid has changed since this outline was made.' });
  const box = page.getByRole('region', { name: 'Change the outline' }).getByRole('textbox', { name: 'Tell the outline what to change' });
  await makeOutline(request, 'stale');
  await page.goto(`${PAGE}?view=instructions`);
  await expect(changed).toBeVisible();
  await expect(box).toBeDisabled();
  await expect(pane(page).getByRole('button', { name: 'Change in words' })).toBeDisabled();

  await makeOutline(request, 'fresh');
  await page.reload();
  await expect(nav(page).getByRole('region', { name: 'The response' })).toBeVisible();
  await expect(box).toBeEnabled();
  await expect(changed).toHaveCount(0);
});

test('Clear the outline asks first: Cancel keeps the outline, Clear removes it and the page offers to make it again', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  const technical = nav(page).getByRole('region', { name: 'The response' });
  await expect(technical).toBeVisible();

  await page.getByRole('button', { name: 'Clear the outline' }).click();
  const ask = page.getByRole('alertdialog', { name: 'Clear the outline?' });
  await expect(ask).toContainText('The outline, its answers and your instructions for it will be removed. The facts and the chat are not touched.');
  await ask.getByRole('button', { name: 'Cancel' }).click();
  await expect(ask).toHaveCount(0);
  await expect(technical).toBeVisible();

  await page.getByRole('button', { name: 'Clear the outline' }).click();
  await page.getByRole('alertdialog', { name: 'Clear the outline?' }).getByRole('button', { name: 'Clear' }).click();
  await expect(page.getByText('No outline has been made for this bid yet.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Make the outline' })).toBeEnabled();
  await expect(technical).toHaveCount(0);
  await page.reload();
  await expect(page.getByText('No outline has been made for this bid yet.')).toBeVisible();
  await makeOutline(request); // the bid as the other tests expect it
});

test('each instruction shows its state, the reason one was not applied and what it changed; Withdraw posts the withdraw message', async ({ page, request }) => {
  await makeOutline(request);
  const sent: Json[] = [];
  await fakeChat(page, sent);
  await page.goto(`${PAGE}?view=instructions`);

  const list = pane(page).getByRole('region', { name: 'Instructions', exact: true });
  const row = (id: string) => list.getByRole('listitem', { name: id, exact: true });
  await expect(row('I1')).toContainText('“in the technical part, lead with the berth booking screen”');
  await expect(row('I1')).toContainText('Applied');
  await expect(row('I1').getByRole('list', { name: 'What it changed' }).getByRole('listitem')).toHaveText(['Guidance for S1 (1 Technical approach)']);
  await expect(row('I2')).toContainText('Not applied: the outline has no pricing annex now');
  await expect(row('I3')).toContainText('Withdrawn on 3 Mar 2027');
  await expect(row('I3').getByRole('button', { name: 'Withdraw I3' })).toHaveCount(0);
  await row('I4').getByRole('button', { name: 'Withdraw I4' }).click();

  await expect(chatLog(page).getByText('Noted.')).toBeVisible();
  expect(sent).toEqual([{ message: 'Withdraw my instruction I4 ("put the case studies last").' }]);
});

test('a bid with no outline says so, and Make the outline asks the chat for one', async ({ page, request }) => {
  await makeOutline(request, 'none');
  const sent: Json[] = [];
  await fakeChat(page, sent);
  await page.goto(PAGE);

  await expect(page.getByText('No outline has been made for this bid yet.')).toBeVisible();
  await page.getByRole('button', { name: 'Make the outline' }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log').getByText('Noted.')).toBeVisible();
  expect(sent).toEqual([{ message: 'Make an outline of the whole response.' }]);
});

test('the outline card in the chat links to the outline page', async ({ page, request }) => {
  const id = await makeOutline(request);
  await page.route(`**/api/bids/${BID}/chat`, (route) => {
    if (route.request().method() !== 'GET') return route.fallback();
    return route.fulfill({ json: [{ id: 'm_u', role: 'user', at: AT, text: 'Make an outline' }, { id: 'm_a', role: 'assistant', at: AT, text: `Here it is.\n[[outline:${id}]]` }] });
  });
  await page.goto(`/bids/${BID}/values?chat=1`);

  await page.getByRole('complementary', { name: 'Chat' }).getByRole('figure', { name: 'Response outline' }).getByRole('link', { name: 'Open the outline page' }).click();
  await expect(page).toHaveURL(/\/bids\/outlined\/outline/);
  await expect(nav(page).getByRole('heading', { name: 'Response outline', level: 1 })).toBeVisible();
});

test('an open question on the page is drawn as on the card, and a click sends the option with its outline choice', async ({ page, request }) => {
  const id = await makeOutline(request);
  const sent: Json[] = [];
  await fakeChat(page, sent);
  await page.goto(PAGE);

  const question = page.getByRole('region', { name: 'Open questions' }).getByRole('group', { name: 'Should the gate fees be priced in the pricing form only?' });
  await expect(question.getByRole('term')).toHaveText(['What was found', 'Why it is open']);
  await expect(question.getByRole('button')).toHaveText(['Only in the pricing form', 'Keep it in both', 'None of these']);
  await expect(question.getByRole('button', { name: 'Only in the pricing form' })).toHaveAccessibleDescription('Removed R2 from S1');
  await expect(page.getByRole('region', { name: 'Answered questions' }).getByRole('listitem')).toHaveText(['Where do the case studies go? In their own part']);
  await question.getByRole('button', { name: 'Only in the pricing form' }).click();

  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log').getByText('Noted.')).toBeVisible();
  expect(sent).toEqual([{ message: 'Only in the pricing form', outline_choice: { outline_id: id, finding: 'M1-c0ffee', option: '1' } }]);
});

test('Download is a link to the outline as a file', async ({ page, request }) => {
  const id = await makeOutline(request);
  await page.goto(PAGE);
  await expect(pane(page).getByRole('link', { name: 'Download' })).toHaveAttribute('href', `/api/bids/${BID}/chat/outlines/${id}/outline.md`);
});
