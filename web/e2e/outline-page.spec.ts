import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { resetChat } from './helpers';

type Json = Record<string, unknown>;

// The outline page: the bid's latest response outline in full. Its outlines live in a bid of their own, `outlined` (a copy of the
// made-up Harbor bid), which the e2e server makes anew with a stored outline on request (e2e/server.py), so Durham is never touched.
// Every change the page asks for is a chat message, shown in the docked chat.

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

test('the nav entry opens the page: the parts under their volume, with what is answered and mentioned in each, the plan, and the due date', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(`/bids/${BID}/values`);
  await page.getByRole('navigation', { name: 'This bid' }).getByRole('link', { name: 'Response outline' }).click();

  await expect(page).toHaveURL(PAGE);
  await expect(page.getByRole('heading', { name: 'Response outline', level: 1 })).toBeVisible();
  const volume = page.getByRole('region', { name: 'Volume 1 Technical' });
  await expect(volume.getByRole('heading', { name: 'Volume 1 Technical', level: 2 })).toBeVisible();
  await expect(volume).toContainText('Applies to all of Volume 1 Technical:R6: Number every page');
  const part = volume.getByRole('region', { name: '1 Technical approach' });
  await expect(part.getByRole('region', { name: 'Answered here in full' }).getByRole('listitem')).toHaveText([
    'R1: Offer a three-year initial term with two one-year renewal optionsWhat to say: Give the three-year term and the two renewal options',
    'G1 (pass/fail, same as R5): Hold a current port security certificateNothing to write',
  ]);
  await expect(part.getByRole('region', { name: 'Also mentioned here' }).getByRole('listitem')).toHaveText(['R2: Price the gate fees for each gate, answered in full at Form B Pricing']);
  await expect(part.getByRole('region', { name: 'Must show' }).getByRole('listitem')).toHaveText(['The berth booking screen (R1)']);
  await expect(part.getByRole('region', { name: 'Scored under' }).getByRole('listitem')).toHaveText(['C1: The approach is scored for realism (40 points)']);
  await expect(part.getByRole('region', { name: 'Your instructions for it' }).getByRole('listitem')).toHaveText(['I1: in the technical part, lead with the berth booking screen']);
  await expect(page.getByRole('region', { name: 'Volume 2 Commercial' }).getByRole('region', { name: 'Form B Pricing' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Parts', exact: true }).getByRole('region', { name: 'Case studies' })).toBeVisible();
  await expect(volume.getByRole('region', { name: 'Case studies' })).toHaveCount(0);

  const sending = page.getByRole('region', { name: 'Packaging and sending' });
  await expect(sending.getByText('Due: 19 March 2027 at 2pm (set by the team on 2 Mar 2027)')).toBeVisible();
  await expect(sending.getByRole('listitem')).toHaveText(["R8: Deliver two printed copies to the Authority's office (packaging and delivery)"]);
});

test('a stale outline says the bid changed and cannot be changed in words; a fresh one says neither', async ({ page, request }) => {
  const changed = page.getByRole('heading', { name: 'The bid has changed since this outline was made.' });
  const box = page.getByRole('region', { name: 'Change the outline' }).getByRole('textbox', { name: 'Tell the outline what to change' });
  await makeOutline(request, 'stale');
  await page.goto(PAGE);
  await expect(changed).toBeVisible();
  await expect(box).toBeDisabled();

  await makeOutline(request, 'fresh');
  await page.reload();
  await expect(page.getByRole('region', { name: 'Volume 1 Technical' })).toBeVisible();
  await expect(box).toBeEnabled();
  await expect(changed).toHaveCount(0);
});

test('Send posts "Change the outline: …" in the chat: the page shows the progress while the turn runs, and the chat opens with the message', async ({ page, request }) => {
  await makeOutline(request);
  const sent: Json[] = [];
  await page.route(`**/api/bids/${BID}/chat`, (route) => {
    if (route.request().method() !== 'POST') return route.fallback();
    sent.push(route.request().postDataJSON() as Json);
    return route.continue({ url: new URL('/api/test/held-chat?tool=edit_outline', route.request().url()).href }); // held open until released
  });
  await page.goto(PAGE);
  const box = page.getByRole('region', { name: 'Change the outline' });
  await box.getByRole('textbox', { name: 'Tell the outline what to change' }).fill('fold the case studies into the technical part');
  await box.getByRole('button', { name: 'Send' }).click();

  const live = page.getByRole('region', { name: 'Changing the outline' });
  await expect(live.getByRole('list', { name: 'Progress' }).getByRole('listitem')).toHaveText(['listing 142 items', 'placing 142 items']);
  await expect(live.getByRole('status', { name: 'Now' })).toHaveText('placing 142 items');
  await expect(box.getByRole('textbox', { name: 'Tell the outline what to change' })).toBeDisabled();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log')).toContainText('Change the outline: fold the case studies into the technical part');
  expect(sent).toEqual([{ message: 'Change the outline: fold the case studies into the technical part' }]);

  expect((await request.post('/api/test/held-chat/release/tool')).ok()).toBeTruthy();
  await expect(live.getByRole('list').getByText('Made the outline')).toBeVisible();
  expect((await request.post('/api/test/held-chat/release/done')).ok()).toBeTruthy();
  await expect(page.getByRole('region', { name: 'Volume 1 Technical' })).toBeVisible();
  await expect(live).toHaveCount(0);
});

test('Make the outline shows the outline taking shape: the counts, the parts beside the buyer\'s, items arriving and moving after a fix, a part written; then the outline', async ({ page, request }) => {
  await makeOutline(request, 'none');
  await page.route(`**/api/bids/${BID}/chat`, (route) => {
    if (route.request().method() !== 'POST') return route.fallback();
    return route.continue({ url: new URL('/api/test/held-chat?script=build', route.request().url()).href }); // held open until released
  });
  await page.goto(PAGE);
  await page.getByRole('button', { name: 'Make the outline' }).click();

  const live = page.getByRole('region', { name: 'Making the outline' });
  await expect(live.getByText('Make the outline of the whole response')).toBeVisible();
  await expect(live.getByRole('region', { name: 'What the buyer asks for' })).toHaveText(
    'What the buyer asks for198 requirements · 10 pass/fail conditions · 32 scoring criteria · 34 rules on submission and layout');

  const compared = live.getByRole('region', { name: 'Parts of the response' });
  await expect(compared.getByRole('list', { name: "The response's parts" }).getByRole('listitem')).toHaveText(
    ['1 Technical approach · from the buyer', 'Form B Pricing · from the buyer', 'Case studies · added']);
  await expect(compared.getByText('The buyer sets out 3 parts')).toBeVisible();
  await expect(compared.getByRole('list', { name: "The buyer's parts" }).getByRole('listitem')).toHaveText(['1 Technical approach', 'Form B Pricing', 'Form C Declarations']);
  await expect(compared.getByRole('list', { name: 'How they differ' }).getByRole('listitem')).toHaveText(
    ['No part has the buyer\'s title “Form C Declarations”.', '1 part added that the buyer does not set out.']);

  const outline = live.getByRole('region', { name: 'The outline' });
  const technical = outline.getByRole('region', { name: '1 Technical approach' });
  const pricing = outline.getByRole('region', { name: 'Form B Pricing' });
  await expect(technical.getByRole('list', { name: 'Answered here' }).getByRole('listitem')).toHaveText(
    ['R1: Offer a three-year initial term with two one-year renewal options', 'R2: Price the gate fees for each gate']);
  await expect(technical).toContainText('2 answered here');
  await expect(pricing).toContainText('Nothing placed yet');
  const outside = live.getByRole('region', { name: 'Outside the parts' });
  await expect(outside.getByRole('button')).toHaveText(['The whole response (1)', 'Left out (1)', 'Not placed yet (1)']);
  await outside.getByRole('button', { name: 'Left out (1)' }).click();
  await expect(outside.getByRole('listitem')).toHaveText(['R9: The Authority may cancel the tender']);
  const finding = live.getByRole('region', { name: 'Checks and fixes' }).getByRole('listitem', { name: 'R2 asks for prices but is answered in 1 Technical approach' });
  await expect(finding).toContainText('Open');
  const steps = live.getByRole('list', { name: 'Steps' });
  await expect(steps.getByRole('listitem', { name: 'Step 4 of 6: Checking and rebalancing', exact: true })).toHaveAttribute('aria-current', 'step');
  await expect(live.getByRole('status', { name: 'Now' })).toHaveText('Step 4 of 6: Checking and rebalancing');

  expect((await request.post('/api/test/held-chat/release/fix')).ok()).toBeTruthy();
  await expect(pricing.getByRole('list', { name: 'Answered here' }).getByRole('listitem')).toHaveText(['R2: Price the gate fees for each gate']);
  await expect(technical.getByRole('list', { name: 'Answered here' }).getByRole('listitem')).toHaveText(['R1: Offer a three-year initial term with two one-year renewal options']);
  await expect(technical).toContainText('1 answered here · 1 mentioned');
  await expect(technical).toContainText('Also mentioned: R2');
  await expect(finding).toContainText('Fixed');
  await expect(finding.getByRole('list', { name: 'What was done' }).getByRole('listitem')).toHaveText(['Moved R2 to Form B Pricing; 1 Technical approach still mentions it']);
  await expect(pricing).toContainText('Volume 2 Commercial · from the buyer · written');
  await expect(pricing).toContainText('What it is: The prices');
  await expect(pricing.getByRole('region', { name: 'Must show' }).getByRole('listitem')).toHaveText(['A fee for each gate (R2)']);
  await expect(pricing.getByRole('region', { name: 'Risks' }).getByRole('listitem')).toHaveText(['A gate left unpriced']);
  await expect(technical).not.toContainText('written');

  expect((await request.post('/api/test/outline-page/store')).ok()).toBeTruthy(); // the tool stores its outline as it ends
  expect((await request.post('/api/test/held-chat/release/tool')).ok()).toBeTruthy();
  await expect(live.getByRole('list').getByText('Made the outline')).toBeVisible();
  expect((await request.post('/api/test/held-chat/release/done')).ok()).toBeTruthy();
  await expect(page.getByRole('region', { name: 'Volume 1 Technical' }).getByRole('region', { name: '1 Technical approach' })).toBeVisible();
  await expect(live).toHaveCount(0);
  await expect(page.getByText('No outline has been made for this bid yet.')).toHaveCount(0);
});

test('a label in a must-show line is a link that opens its fact on the facts page', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  const mustShow = page.getByRole('region', { name: 'Volume 1 Technical' }).getByRole('region', { name: '1 Technical approach' }).getByRole('region', { name: 'Must show' });
  await expect(mustShow.getByRole('listitem')).toHaveText(['The berth booking screen (R1)']);
  await mustShow.getByRole('link', { name: 'R1: open the fact' }).click();

  await expect(page).toHaveURL(/\/bids\/outlined\/facts\?fact=f_/);
  await expect(page.getByRole('article', { name: 'Fact' })).toContainText('The initial contract term is three years, with two one-year renewal options.');
});

test('Clear the outline asks first: Cancel keeps the outline, Clear removes it and the page offers to make it again', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  const technical = page.getByRole('region', { name: 'Volume 1 Technical' });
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
  await page.goto(PAGE);

  const table = page.getByRole('region', { name: 'Your instructions', exact: true }).getByRole('table');
  const row = (id: string) => table.getByRole('row', { name: new RegExp(`^${id} `) });
  await expect(row('I1').getByRole('cell')).toHaveText(['I1', 'in the technical part, lead with the berth booking screen', 'Applied', 'Guidance for S1 (1 Technical approach)', 'Withdraw']);
  await expect(row('I2')).toContainText('Not applied: the outline has no pricing annex now');
  await expect(row('I3')).toContainText('Withdrawn on 3 Mar 2027');
  await expect(row('I3').getByRole('button', { name: 'Withdraw' })).toHaveCount(0);
  await row('I4').getByRole('button', { name: 'Withdraw' }).click();

  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log').getByText('Noted.')).toBeVisible();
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
  await expect(page).toHaveURL(PAGE);
  await expect(page.getByRole('heading', { name: 'Response outline', level: 1 })).toBeVisible();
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
