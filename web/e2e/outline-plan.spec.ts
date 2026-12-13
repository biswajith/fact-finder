import { readFileSync } from 'node:fs';
import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { resetChat } from './helpers';

// The Plan view of the outline page: the whole proposal outline in one table, the planning fields edited in the rows or on ticked sections
// together, folding, and the CSV. The bid is `outlined`, which the e2e server makes anew with a stored outline (never Durham).

const BID = 'outlined';
const PAGE = `/bids/${BID}/outline?view=plan`;

async function makeOutline(request: APIRequestContext): Promise<void> {
  const res = await request.post('/api/test/outline-page?made=fresh');
  expect(res.ok(), `making the bid ${BID} with an outline`).toBeTruthy();
  await resetChat(request, BID);
}

/** Sets planning fields through the API, as a person would on the page. */
async function setPlanning(request: APIRequestContext, parts: string[], set: Record<string, string>): Promise<void> {
  const res = await request.post(`/api/bids/${BID}/outline/planning`, { data: { parts, set } });
  expect(res.ok(), `setting ${JSON.stringify(set)} on ${parts.join(', ')}`).toBeTruthy();
}

const plan = (page: Page) => page.getByRole('region', { name: 'Content' }).getByLabel('Plan', { exact: true });
const table = (page: Page) => page.getByRole('table', { name: 'Proposal outline plan' });
const summary = (page: Page) => page.getByLabel('Plan summary');

test('the Plan is the page that opens when nothing is open, and one table lists every section with its requirements and then the groups outside them', async ({ page, request }) => {
  await makeOutline(request);
  await setPlanning(request, ['S1'], { owner: 'Priya Shah' });
  await page.goto(`/bids/${BID}/outline?view=part:S9`);
  await expect(page.getByRole('region', { name: 'Content' }).getByRole('heading', { name: 'Needs you', level: 2 })).toBeVisible(); // questions are open
  await page.goto(PAGE);
  await expect(plan(page).getByRole('heading', { name: 'Plan', level: 2 })).toBeVisible();
  await expect(summary(page)).toContainText('1/3 owned');
  await expect(summary(page)).toContainText('0/3 have a reviewer');
  await expect(summary(page)).toContainText('Not started 3');

  const sections = table(page).getByRole('row').filter({ has: page.getByRole('checkbox', { name: /^Select section / }) });
  await expect(sections).toHaveCount(3);
  const first = sections.filter({ has: page.getByRole('checkbox', { name: 'Select section 1' }) });
  await expect(first.getByRole('button', { name: '1 Technical approach' })).toBeVisible();
  await expect(first.getByRole('button', { name: 'Open item C1' })).toBeVisible(); // scored by
  await expect(first).toContainText('20 pages');
  await expect(first.getByRole('textbox', { name: 'Owner of section 1' })).toHaveValue('Priya Shah');
  const third = sections.filter({ has: page.getByRole('checkbox', { name: 'Select section 3' }) });
  await expect(third).toContainText('added');

  await plan(page).getByRole('button', { name: 'Expand all' }).click();
  const r1 = table(page).getByRole('row').filter({ has: page.getByRole('button', { name: 'Open item R1' }) });
  await expect(r1).toContainText("buyer's 4.1 Contract term");
  await expect(r1).toContainText('Offer a three-year initial term');
  await expect(table(page).getByRole('row').filter({ has: page.getByRole('button', { name: 'Open item G1' }) })).toContainText('pass/fail');
  await expect(table(page).getByRole('row', { name: /Also mention in one line/ })).toContainText('R2');
  for (const group of ['Whole response', 'Packaging and sending', 'Left out']) await expect(table(page).getByRole('button', { name: group, exact: true })).toBeVisible();
  await expect(table(page).getByRole('row').filter({ has: page.getByRole('button', { name: 'Open item R9' }) })).toContainText('a right of the buyer');
  await expect(plan(page).getByText('All sections: 0 pages')).toBeVisible();

  await page.getByRole('region', { name: 'Content' }).getByRole('button', { name: 'Open item R1' }).click();
  await expect(page.getByRole('dialog', { name: 'Item R1' })).toContainText('Where the buyer asks for it4.1 Contract term');
});

test('an owner typed in a row is saved when the box is left, and is there after a reload', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await page.getByRole('textbox', { name: 'Owner of section 2' }).fill('Sam Ortiz');
  await page.getByRole('textbox', { name: 'Reviewer of section 2' }).click(); // leaves the owner box
  await expect(summary(page)).toContainText('1/3 owned');
  await page.getByRole('combobox', { name: 'Status of section 2' }).selectOption('Writing');
  await expect(summary(page)).toContainText('Writing 1');
  await page.reload();
  await expect(page.getByRole('textbox', { name: 'Owner of section 2' })).toHaveValue('Sam Ortiz');
  await expect(page.getByRole('combobox', { name: 'Status of section 2' })).toHaveValue('Writing');
});

test('a value the route refuses is shown and the box shows the old value again', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await page.getByRole('textbox', { name: 'Pages for section 1' }).fill('lots');
  await page.getByRole('textbox', { name: 'Owner of section 1' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'not a number of pages' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Pages for section 1' })).toHaveValue('');
});

test('ticking sections sets one reviewer on them in one call, and Undo puts back what each had', async ({ page, request }) => {
  await makeOutline(request);
  await setPlanning(request, ['S3'], { reviewer: 'Old Reviewer' });
  await page.goto(PAGE);
  await page.getByRole('checkbox', { name: 'Select section 1' }).check();
  await page.getByRole('checkbox', { name: 'Select section 3' }).check();
  const bar = page.getByRole('group', { name: 'Change the ticked sections' });
  await expect(bar).toContainText('2 sections selected');
  await bar.getByRole('combobox', { name: 'Field to set' }).selectOption('reviewer');
  await bar.getByRole('combobox', { name: 'New value' }).fill('Morgan Reid');
  await bar.getByRole('button', { name: 'Apply to 2' }).click();

  const did = plan(page).getByRole('status');
  await expect(did).toContainText('Reviewer set to Morgan Reid on sections 1, 3.');
  await expect(page.getByRole('textbox', { name: 'Reviewer of section 1' })).toHaveValue('Morgan Reid');
  await expect(page.getByRole('textbox', { name: 'Reviewer of section 3' })).toHaveValue('Morgan Reid');
  await expect(bar).toHaveCount(0);

  await did.getByRole('button', { name: 'Undo' }).click();
  await expect(page.getByRole('textbox', { name: 'Reviewer of section 3' })).toHaveValue('Old Reviewer');
  await expect(page.getByRole('textbox', { name: 'Reviewer of section 1' })).toHaveValue('');
  await expect(did).toHaveCount(0);
});

test('a quick select ticks the sections with no owner', async ({ page, request }) => {
  await makeOutline(request);
  await setPlanning(request, ['S1'], { owner: 'Priya Shah' });
  await page.goto(PAGE);
  await page.getByRole('group', { name: 'Select sections' }).getByRole('button', { name: 'no owner' }).click();
  await expect(page.getByRole('group', { name: 'Change the ticked sections' })).toContainText('2 sections selected');
  await expect(page.getByRole('checkbox', { name: 'Select section 1' })).not.toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Select section 2' })).toBeChecked();
});

const label = (page: Page, l: string) => table(page).getByRole('button', { name: `Open item ${l}`, exact: true });

test('the table opens collapsed: every section row shows and its requirements do not', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await expect(table(page).getByRole('checkbox', { name: /^Select section / })).toHaveCount(3);
  await expect(table(page).getByRole('button', { name: 'Show the requirements of section 1' })).toHaveAttribute('aria-expanded', 'false');
  await expect(label(page, 'R1')).toHaveCount(0);
  await expect(label(page, 'R3')).toHaveCount(0);
  await expect(table(page).getByRole('button', { name: 'Whole response', exact: true })).toBeVisible();
  await expect(plan(page).getByRole('button', { name: 'Collapse all' })).toBeDisabled();
});

test('a fold arrow opens one section only and closes it again', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await table(page).getByRole('button', { name: 'Show the requirements of section 1' }).click();
  await expect(table(page).getByRole('button', { name: 'Hide the requirements of section 1' })).toHaveAttribute('aria-expanded', 'true');
  await expect(label(page, 'R1')).toBeVisible();
  await expect(label(page, 'R3')).toHaveCount(0);
  await table(page).getByRole('button', { name: 'Hide the requirements of section 1' }).click();
  await expect(label(page, 'R1')).toHaveCount(0);
});

test('Expand all shows the requirements of every section and group, and Collapse all hides them again', async ({ page, request }) => {
  await makeOutline(request);
  await page.goto(PAGE);
  await plan(page).getByRole('button', { name: 'Expand all' }).click();
  await expect(label(page, 'R1')).toBeVisible();
  await expect(label(page, 'R3')).toBeVisible();
  await expect(label(page, 'R9')).toBeVisible();
  await expect(plan(page).getByRole('button', { name: 'Expand all' })).toBeDisabled();
  await plan(page).getByRole('button', { name: 'Collapse all' }).click();
  await expect(label(page, 'R1')).toHaveCount(0);
  await expect(label(page, 'R3')).toHaveCount(0);
  await expect(label(page, 'R9')).toHaveCount(0);
  await expect(plan(page).getByRole('button', { name: 'Collapse all' })).toBeDisabled();
  await expect(plan(page).getByRole('button', { name: 'Expand all' })).toBeEnabled();
});

test('a search or Pass/fail only shows the matches in a collapsed section, and the folds come back when it is cleared', async ({ page, request }) => {
  await makeOutline(request);
  await setPlanning(request, ['S1'], { owner: 'Priya Shah' });
  await page.goto(PAGE);
  await table(page).getByRole('button', { name: 'Show the requirements of section 1' }).click();
  await expect(label(page, 'R1')).toBeVisible();

  const find = plan(page).getByRole('searchbox', { name: 'Find a requirement' });
  await find.fill('case studies');
  await expect(label(page, 'R3')).toBeVisible(); // its section was never opened
  await expect(label(page, 'R1')).toHaveCount(0);
  await find.fill('');
  await expect(label(page, 'R3')).toHaveCount(0);
  await expect(label(page, 'R1')).toBeVisible(); // the fold the user had is back

  await plan(page).getByRole('checkbox', { name: 'Pass/fail only' }).check();
  await expect(label(page, 'G1')).toBeVisible();
  await expect(label(page, 'R1')).toHaveCount(0);
  await expect(table(page).getByRole('checkbox', { name: 'Select section 2' })).toHaveCount(0);
  await plan(page).getByRole('checkbox', { name: 'Pass/fail only' }).uncheck();

  await plan(page).getByRole('combobox', { name: 'Owner' }).selectOption('No owner');
  await expect(table(page).getByRole('checkbox', { name: /^Select section / })).toHaveCount(2);
  await expect(table(page).getByRole('checkbox', { name: 'Select section 1' })).toHaveCount(0);
});

test('Download CSV has a line for each requirement with its section\'s columns', async ({ page, request }) => {
  await makeOutline(request);
  await setPlanning(request, ['S1'], { owner: 'Priya Shah', budget: '14', due: '2027-05-29' });
  await page.goto(PAGE);
  const [download] = await Promise.all([page.waitForEvent('download'), plan(page).getByRole('button', { name: 'Download CSV' }).click()]);
  expect(download.suggestedFilename()).toBe('proposal-outline-plan.csv');
  const text = readFileSync((await download.path())!, 'utf8');
  expect(text.charCodeAt(0)).toBe(0xfeff); // the byte-order mark Excel reads UTF-8 by
  const lines = text.slice(1).trim().split('\r\n');
  expect(lines[0]).toBe('"Section no","Section","Kind","Scored by","Page limit","Pages","Owner","Reviewer","Draft due","Status","Requirement","Pass/fail","Buyer\'s words","Buyer\'s heading"');
  expect(lines).toHaveLength(1 + 8); // R1, G1, R2, R3, then R7 and C2, R8, R9
  expect(lines[1]).toBe('"1","1 Technical approach","Section","C1","20 pages","14","Priya Shah","","2027-05-29","Not started","R1","","Offer a three-year initial term with two one-year renewal options","4.1 Contract term"');
  expect(lines[2]).toContain('"G1","yes"');
  expect(lines.some((l) => l.startsWith('"","Left out"') && l.includes('"R9"'))).toBe(true);
});
