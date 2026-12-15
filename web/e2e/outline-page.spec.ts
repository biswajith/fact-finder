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

test('the nav lists the entries and every part in the outline order, numbered, with ✦ for a proposed part and a dot for an open conflict; Download links to the outline file', async ({ page, request }) => {
  const id = await makeOutline(request);
  await page.goto(`/bids/${BID}/values`);
  await page.getByRole('navigation', { name: 'This bid' }).getByRole('link', { name: 'Proposal outline' }).click();

  await expect(page).toHaveURL(/\/outline\?view=needs$/);
  await expect(pane(page).getByRole('link', { name: 'Download' })).toHaveAttribute('href', `/api/bids/${BID}/chat/outlines/${id}/outline.md`);
  await expect(nav(page).getByRole('heading', { name: 'Proposal outline', level: 1 })).toBeVisible();
  await expect(nav(page)).toContainText('Made 3 Mar 2027 · the whole response · 10 items');
  await expect(nav(page).getByRole('button', { name: 'Needs you, 4' })).toHaveAttribute('aria-current', 'true');
  await expect(nav(page).getByRole('button', { name: 'Your instructions, 3' })).toBeVisible();
  const parts = nav(page).getByRole('region', { name: 'Sections' }).getByRole('button');
  await expect(parts).toHaveText([/1 Technical approach/, /Form B Pricing/, /Case studies/]);
  await expect(parts.filter({ hasText: 'Technical approach' })).toHaveAccessibleName('1. 1 Technical approach, 2 items, has an open conflict');
  await expect(parts.filter({ hasText: 'Form B Pricing' })).toHaveAccessibleName('2. Form B Pricing, 1 item');
  await expect(parts.filter({ hasText: 'Case studies' })).toHaveAccessibleName('3. Case studies, 1 item, added');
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
  await expect(nav(page).getByRole('button', { name: /^Plan, / })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(pane(page).getByRole('heading', { name: 'Plan', level: 2 })).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await expect(nav(page).getByRole('button', { name: 'Summary' })).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 2 items, has an open conflict' })).toBeFocused();
  await page.keyboard.press('ArrowUp');
  await expect(nav(page).getByRole('button', { name: 'Your instructions, 3' })).toBeFocused();
});

test('a section shows its header and planning fields, the buyer\'s words, what scores it, the requirements under the buyer\'s headings, the mentions and what was checked, and no plan text', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  const section = pane(page).getByRole('article', { name: 'S1: 1 Technical approach' });
  await expect(section.getByRole('heading', { name: '1 Technical approach', level: 2 })).toBeVisible();
  await expect(section).toContainText('Section 1 · Volume 1 Technical');
  await expect(section).toContainText('Page limit 20 pages');
  await expect(section.getByRole('textbox', { name: 'Owner of section 1' })).toHaveValue('');
  await expect(section.getByRole('combobox', { name: 'Status of section 1' })).toHaveValue('Not started');

  await expect(section.getByRole('region', { name: 'Scored by' }).getByRole('button', { name: 'Show the full text of C1' })).toBeVisible();
  const asked = section.getByRole('region', { name: 'Requirements answered here' });
  await expect(asked).toContainText("These are the buyer's headings, not headings for the response.");
  await expect(asked.getByRole('heading', { level: 4 })).toHaveText(["Buyer's 4.1 Contract term 1", "Buyer's 4.2 Security 1"]);
  await expect(asked.getByRole('list', { name: 'Requirements under 4.2 Security' }).getByRole('listitem')).toContainText(['Pass/fail']);
  await expect(section.getByRole('region', { name: 'Also mentioned here' }).getByRole('button', { name: 'Go to Form B Pricing' })).toBeVisible();
  await expect(section.getByRole('region', { name: 'Applies to all of Volume 1 Technical' }).getByRole('button', { name: 'Show the full text of R6' })).toHaveText('Number every page');
  const checked = section.getByRole('region', { name: 'Checked' });
  await expect(checked.getByRole('listitem')).toHaveText([/An open conflict touches its requirements/]);
  await expect(checked.getByRole('link', { name: 'Open in Conflicts' })).toBeVisible();

  for (const gone of ['Must show', 'Risks', 'Your instructions for it', 'Checks failed']) await expect(section.getByRole('region', { name: gone })).toHaveCount(0);
  await expect(section).not.toContainText('What to say');
  await expect(section).not.toContainText('Split');
});

test('a form no criterion scores shows a checklist, and the pager goes to the next section', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S2`);
  const section = pane(page).getByRole('article', { name: 'S2: Form B Pricing' });
  await expect(section).toContainText('Section 2 · Form · Volume 2 Commercial · checklist');
  await expect(section.getByRole('region', { name: 'Scored by' })).toHaveCount(0);
  await expect(section.getByRole('region', { name: 'Fill in or attach' }).getByRole('button', { name: 'Show the full text of R2' })).toHaveText('Price the gate fees for each gate');
  await expect(section.getByRole('region', { name: 'Checked' })).not.toContainText('No criterion scores this section');
  await expect(pane(page).getByRole('button', { name: 'Previous section: 1 Technical approach' })).toBeVisible();
  await pane(page).getByRole('button', { name: 'Next section: Case studies' }).click();
  await expect(pane(page).getByRole('heading', { name: 'Case studies', level: 2 })).toBeVisible();
  await expect(pane(page)).toContainText('Section 3');
  await expect(pane(page).getByRole('region', { name: 'Checked' })).toContainText('The outline added this section');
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

const GATE_QUESTION = 'Should the gate fees be priced in the pricing form only?';
const steps = (page: Page) => pane(page).getByRole('list', { name: 'Questions' });
const composer = (page: Page) => pane(page).getByRole('region', { name: 'Change the outline' }).getByRole('textbox', { name: 'Tell the outline what to change' });

test('Needs you shows one card at a time, "1 of 4", and Skip, Back and the step markers move between them', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await expect(pane(page).getByText('1 of 4')).toBeVisible();
  await expect(pane(page).getByRole('group', { name: GATE_QUESTION })).toBeVisible();
  await expect(steps(page).getByRole('button')).toHaveCount(4);
  await expect(steps(page).getByRole('button', { name: 'Go to question 1: Question' })).toHaveAttribute('aria-current', 'step');

  await pane(page).getByRole('button', { name: 'Skip' }).click();
  await expect(pane(page).getByText('2 of 4')).toBeVisible();
  await expect(pane(page).getByRole('group', { name: GATE_QUESTION })).toHaveCount(0);
  await expect(pane(page).getByRole('button', { name: 'Open in Conflicts' })).toBeVisible();
  await pane(page).getByRole('button', { name: 'Skip' }).click();
  await expect(pane(page).getByText('3 of 4')).toBeVisible();
  await expect(pane(page).getByRole('group', { name: 'Should R9 stay out of the outline?' })).toContainText('The Authority may cancel the tender');
  await expect(pane(page).getByRole('group', { name: 'Should R9 stay out of the outline?' })).toContainText('a right of the buyer, not ours to answer');

  await pane(page).getByRole('button', { name: 'Back', exact: true }).click();
  await expect(pane(page).getByText('2 of 4')).toBeVisible();
  await steps(page).getByRole('button', { name: 'Go to question 4: Not placed' }).click();
  await expect(pane(page).getByText('4 of 4')).toBeVisible();
  await expect(pane(page).getByRole('group', { name: 'Where should R11 go?' })).toContainText('Hold insurance of 5 million');
  await expect(nav(page).getByRole('button', { name: 'Needs you, 4' })).toBeVisible(); // skipping answers nothing
});

test('an open conflict is a card whose option "Open in Conflicts" goes to the Conflicts page', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=needs`);
  await steps(page).getByRole('button', { name: 'Go to question 2: Conflict' }).click();
  const card = pane(page).getByRole('group').filter({ has: page.getByRole('button', { name: 'Open in Conflicts' }) });
  await expect(card).toContainText('R1 in 1 Technical approach: in an open conflict');
  await expect(card).toContainText('1. 1 Technical approach');
  await expect(card.getByRole('button', { name: 'Open in Conflicts' })).toHaveAccessibleDescription('See where each side is stated');
  await expect(card.getByRole('button', { name: 'Not a real conflict' })).toBeVisible(); // the same rows as its card on the Conflicts page
  await expect(card.getByRole('button', { name: 'Settle it in your words' })).toBeVisible();
  await card.getByRole('button', { name: 'Open in Conflicts' }).click();
  await expect(page).toHaveURL(/\/bids\/outlined\/conflicts\?id=/);
});

test('"Put it back" on a left-out item opens the instructions with the box filled in; Change in words fills the box with the open part', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await steps(page).getByRole('button', { name: 'Go to question 3: Left out' }).click();
  const card = pane(page).getByRole('group', { name: 'Should R9 stay out of the outline?' });
  await expect(card.getByRole('button', { name: 'Leave it out' })).toHaveAccessibleDescription('a right of the buyer, not ours to answer');
  await card.getByRole('button', { name: 'Put it back' }).click();
  await expect(page).toHaveURL(/view=instructions/);
  await expect(composer(page)).toHaveValue('Put R9 back in the outline: ');

  await nav(page).getByRole('button', { name: '2. Form B Pricing, 1 item' }).click();
  await pane(page).getByRole('button', { name: 'Change in words' }).click();
  await expect(page).toHaveURL(/view=instructions/);
  await expect(composer(page)).toHaveValue('In Form B Pricing: ');
});

test('an item that is not placed offers a section to place it in, which fills the change box, and "Something else" starts a note about it', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await steps(page).getByRole('button', { name: 'Go to question 4: Not placed' }).click();
  const card = pane(page).getByRole('group', { name: 'Where should R11 go?' });
  await expect(card).toContainText('no part fits');
  await expect(card.getByRole('combobox', { name: 'Section for R11' })).toHaveCount(0);
  await card.getByRole('button', { name: 'Place it in a section' }).click();
  await card.getByRole('combobox', { name: 'Section for R11' }).selectOption({ label: '2. Form B Pricing' });
  await expect(page).toHaveURL(/view=instructions/);
  await expect(composer(page)).toHaveValue('Place R11 in section 2. Form B Pricing: ');

  await nav(page).getByRole('button', { name: 'Needs you, 4' }).click();
  await steps(page).getByRole('button', { name: 'Go to question 3: Left out' }).click();
  const left = pane(page).getByRole('group', { name: 'Should R9 stay out of the outline?' });
  await left.getByRole('button', { name: 'Something else' }).click();
  await left.getByRole('textbox', { name: 'Your own answer' }).fill('keep it for the annex');
  await left.getByRole('button', { name: 'Send' }).click();
  await expect(page).toHaveURL(/view=instructions/);
  await expect(composer(page)).toHaveValue('About R9: keep it for the annex');
});

test('when every card has been dealt with, the deck says so and offers the Plan', async ({ page, request }) => {
  await makeOutline(request);
  const sent: Json[] = [];
  await fakeChat(page, sent);
  await page.goto(PAGE);
  await pane(page).getByRole('group', { name: GATE_QUESTION }).getByRole('button', { name: 'Keep it in both' }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log').getByText('Noted.')).toBeVisible();
  await expect(steps(page).getByRole('button', { name: 'Go to question 1: Question' })).toContainText('✓');
  await pane(page).getByRole('button', { name: 'Skip' }).click(); // the conflict
  const left = pane(page).getByRole('group', { name: 'Should R9 stay out of the outline?' });
  await left.getByRole('button', { name: 'Leave it out' }).click();
  await expect(left).toHaveCount(0); // moved on
  await pane(page).getByRole('group', { name: 'Where should R11 go?' }).getByRole('button', { name: 'Leave it for now' }).click();
  await expect(pane(page).getByText('2 of 4')).toBeVisible(); // it comes back to the one that is left
  await pane(page).getByRole('button', { name: 'Skip' }).click();
  await expect(pane(page).getByText(/You've been through all/)).toBeVisible();
  await pane(page).getByRole('button', { name: 'Go to the Plan' }).click();
  await expect(page).toHaveURL(/view=plan/);
});

test('Summary shows where every item went, and a segment opens the view that holds those items', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=summary`);
  const items = pane(page).getByRole('group', { name: 'Items' });
  await expect(items.getByRole('button')).toHaveText(['4In sections', '1Whole response', '1Volume rules', '1Sending', '1Left out', '1No response', '1Not placed']);
  await expect(pane(page).getByRole('group', { name: 'Criteria' }).getByRole('button')).toHaveText(['1Scored in sections', '1Scored across the whole', '1Not a criterion']);
  await expect(pane(page)).toContainText('Due: 19 March 2027 at 2pm (set by the team on 2 Mar 2027)');
  await items.getByRole('button', { name: 'In sections: 4. Open' }).click();
  await pane(page).getByRole('list', { name: 'Sections that answer items' }).getByRole('button', { name: 'Form B Pricing' }).click();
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
  await expect(pane(page).getByRole('region', { name: 'Fill in or attach' }).getByRole('button', { name: 'Show the full text of R2' })).toBeVisible();
  await pane(page).getByRole('button', { name: 'Open item R2' }).click();
  await drawer.getByRole('button', { name: 'Close the item' }).click();
  await expect(drawer).toHaveCount(0);
});

test('the drawer of an item says where the buyer asks for it, shows its conflict, and links to the fact it comes from', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  await pane(page).getByRole('region', { name: 'Requirements answered here' }).getByRole('button', { name: 'Open item R1' }).click();
  const drawer = page.getByRole('dialog', { name: 'Item R1' });
  await expect(drawer).toContainText('Offer a three-year initial term with two one-year renewal options');
  await expect(drawer).toContainText(/Where the buyer asks for it\s*4\.1 Contract term/);
  await expect(drawer).not.toContainText('What to say');
  await expect(drawer.getByRole('link', { name: 'Open in Conflicts' })).toBeVisible();
  await drawer.getByRole('link', { name: 'R1: open the fact' }).click();
  await expect(page).toHaveURL(/\/bids\/outlined\/facts\?fact=f_/);
  await expect(page.getByRole('article', { name: 'Fact' })).toContainText('The initial contract term is three years, with two one-year renewal options.');
});

test('"Ask about this item" opens the chat with a question about the item in its box', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`${PAGE}?view=part:S1`);
  await pane(page).getByRole('region', { name: 'Requirements answered here' }).getByRole('button', { name: 'Open item R1' }).click();
  const drawer = page.getByRole('dialog', { name: 'Item R1' });
  await drawer.getByRole('button', { name: 'Ask about item R1' }).click();
  await expect(page).toHaveURL(/chat=1/);
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('textbox', { name: 'Message' })).toHaveValue('Where is R1 answered in the proposal outline?');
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

  await nav(page).getByRole('searchbox', { name: 'Find a section or an item' }).fill('gate fees');
  await expect(pane(page)).toContainText('Showing 1 of 13 items');
  await table.getByRole('button', { name: 'Show the full text of R2' }).click();
  await table.getByRole('button', { name: 'Open item R2' }).click();
  await expect(page.getByRole('dialog', { name: 'Item R2' })).toBeVisible();
});

test('the find box finds parts and items, and an item found opens where it sits with its drawer', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await nav(page).getByRole('searchbox', { name: 'Find a section or an item' }).fill('R11');
  const results = nav(page).getByRole('region', { name: 'Search results' });
  await expect(results).toContainText('0 sections · 1 item');
  await results.getByRole('button', { name: 'Open item R11' }).click();
  await expect(page).toHaveURL(/view=leftout&tab=placed/);
  await expect(pane(page).getByRole('list', { name: 'Not placed' }).getByRole('button', { name: 'Show the full text of R11' })).toBeVisible();
  await expect(page.getByRole('dialog', { name: 'Item R11' })).toBeVisible();

  await nav(page).getByRole('searchbox', { name: 'Find a section or an item' }).fill('pric');
  await expect(results).toContainText('1 section · 2 items');
  await results.getByRole('button', { name: '2. Form B Pricing, 1 item' }).click();
  await expect(pane(page).getByRole('heading', { name: 'Form B Pricing', level: 2 })).toBeVisible();
  await nav(page).getByRole('searchbox', { name: 'Find a section or an item' }).fill('zzz');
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
  await expect(nav(page).getByRole('region', { name: 'Sections' })).toBeVisible();
  await expect(box).toBeEnabled();
  await expect(changed).toHaveCount(0);
});

test('Clear the outline asks first: Cancel keeps the outline, Clear removes it and the page offers to make it again', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  const technical = nav(page).getByRole('region', { name: 'Sections' });
  await expect(technical).toBeVisible();

  await page.getByRole('button', { name: 'Clear the outline' }).click();
  const ask = page.getByRole('alertdialog', { name: 'Clear the outline?' });
  await expect(ask).toContainText('The outline, its answers and your instructions for it will be removed. The facts and the chat are not touched.');
  await ask.getByRole('button', { name: 'Cancel' }).click();
  await expect(ask).toHaveCount(0);
  await expect(technical).toBeVisible();

  await page.getByRole('button', { name: 'Clear the outline' }).click();
  await page.getByRole('alertdialog', { name: 'Clear the outline?' }).getByRole('button', { name: 'Clear' }).click();
  await expect(page.getByRole('main').getByText('No proposal outline has been made for this bid yet.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Make the outline' })).toBeEnabled();
  await expect(technical).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('main').getByText('No proposal outline has been made for this bid yet.')).toBeVisible();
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
  expect(sent).toEqual([{ message: 'Withdraw my instruction I4 ("put the case studies last").', acting_as: '' }]);
});

test('a bid with no outline says so, and Make the outline asks the chat for one', async ({ page, request }) => {
  await makeOutline(request, 'none');
  const sent: Json[] = [];
  await fakeChat(page, sent);
  await page.goto(PAGE);

  await expect(page.getByRole('main').getByText('No proposal outline has been made for this bid yet.')).toBeVisible();
  await page.getByRole('button', { name: 'Make the outline' }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log').getByText('Noted.')).toBeVisible();
  expect(sent).toEqual([{ message: 'Make an outline of the whole response.', acting_as: '' }]);
});

test('the outline card in the chat links to the outline page', async ({ page, request }) => {
  const id = await makeOutline(request);
  await page.route(`**/api/bids/${BID}/chat`, (route) => {
    if (route.request().method() !== 'GET') return route.fallback();
    return route.fulfill({ json: [{ id: 'm_u', role: 'user', at: AT, text: 'Make an outline' }, { id: 'm_a', role: 'assistant', at: AT, text: `Here it is.\n[[outline:${id}]]` }] });
  });
  await page.goto(`/bids/${BID}/values?chat=1`);

  await page.getByRole('complementary', { name: 'Chat' }).getByRole('figure', { name: 'Proposal outline' }).getByRole('link', { name: 'Open the plan' }).click();
  await expect(page).toHaveURL(/\/bids\/outlined\/outline/);
  await expect(nav(page).getByRole('heading', { name: 'Proposal outline', level: 1 })).toBeVisible();
});

test('an open question on the page is drawn as on the card, and a click sends the option with its outline choice and moves on', async ({ page, request }) => {
  const id = await makeOutline(request);
  const sent: Json[] = [];
  await fakeChat(page, sent);
  await page.goto(PAGE);

  const question = pane(page).getByRole('group', { name: GATE_QUESTION });
  await expect(question.getByRole('button')).toHaveText([/Only in the pricing form/, /Keep it in both/, /Something else/]);
  await expect(page.getByRole('region', { name: 'Answered questions' }).getByRole('listitem')).toHaveText(['Where do the case studies go? In their own part']);
  await question.getByRole('button', { name: 'Only in the pricing form' }).click();

  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log').getByText('Noted.')).toBeVisible();
  expect(sent).toEqual([{ message: 'Only in the pricing form', outline_choice: { outline_id: id, finding: 'M1-c0ffee', option: '1' }, acting_as: '' }]);
  await expect(pane(page).getByText('2 of 4')).toBeVisible();
});

test('"Something else" on an open question sends the typed words to the chat as the message', async ({ page, request }) => {
  await makeOutline(request);
  const sent: Json[] = [];
  await fakeChat(page, sent);
  await page.goto(PAGE);

  const question = pane(page).getByRole('group', { name: GATE_QUESTION });
  await question.getByRole('button', { name: 'Something else' }).click();
  await question.getByRole('textbox', { name: 'Your own answer' }).fill('Price them in the annex');
  await question.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log').getByText('Noted.')).toBeVisible();
  expect(sent).toEqual([{ message: 'Price them in the annex', acting_as: '' }]);
});
