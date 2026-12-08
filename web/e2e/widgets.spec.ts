import { expect, test } from '@playwright/test';
import { askChat, cardAction, resetChat, resetWidgets } from './helpers';

// Overview widgets (docs/overview-widgets-proposal.md). The scripted model proposes insurance widgets from the contract's
// insurance facts and anything else from the dates, leaves out our notes or a word when asked, and writes every summary from the
// first facts it is given ("Summary of the bid").

const INSURANCE = 'Each insurance cover the contract asks for, with its minimum limit';

test.afterEach(async ({ request }) => resetWidgets(request, 'durham')); // Durham keeps only its built-in cards for the tests after

test('a widget described in words is proposed with the facts it would use, corrected in words, and written on the Overview', async ({ page, request }) => {
  await resetWidgets(request, 'durham');
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Add widget' }).click();
  const dialog = page.getByRole('dialog', { name: 'Add a widget' });
  await dialog.getByRole('textbox', { name: 'What should it show?' }).fill(INSURANCE);
  await dialog.getByRole('button', { name: 'Propose' }).click();

  await expect(dialog.getByRole('textbox', { name: 'Title' })).toHaveValue('Insurance requirements');
  const facts = dialog.getByRole('region', { name: 'The facts it uses' });
  await expect(facts.getByText(/^Uses \d+ facts: \d+ from the RFP and addenda/)).toBeVisible(); // facts by source, never by category
  await expect(facts.getByRole('listitem').filter({ hasText: /insurance/i })).not.toHaveCount(0);

  await facts.getByRole('textbox', { name: 'Not quite? Say what to add or leave out' }).fill('leave out umbrella');
  await facts.getByRole('button', { name: 'Apply' }).click();
  const corrections = facts.getByRole('list', { name: 'Corrections' });
  await expect(corrections.getByText(/^Left out facts about umbrella\. \(\d+ → \d+ facts\)$/)).toBeVisible();
  const left = corrections.getByRole('list', { name: 'Left out' }).getByRole('listitem');
  await expect(left).not.toHaveCount(0); // the facts the correction cost, so a cut too far is seen
  for (const item of await left.all()) await expect(item).toContainText(/umbrella/i);
  await expect(corrections.getByRole('list', { name: 'Taken in' })).toHaveCount(0);

  await dialog.getByRole('button', { name: 'Add and write it' }).click();
  await expect(dialog).toHaveCount(0);
  const card = page.getByRole('region', { name: 'Insurance requirements' });
  await expect(card.getByText('Widget', { exact: true })).toBeVisible();
  await expect(card.getByRole('article', { name: 'Summary: Summary of the bid' })).toBeVisible();
  await expect(card.getByText('✓ Checked', { exact: true })).toBeVisible(); // the card's footer says what was checked

  await cardAction(page, 'Insurance requirements', 'How this is made');
  const how = card.getByRole('definition').filter({ hasText: INSURANCE });
  await expect(how).toBeVisible();
  await expect(card.getByRole('term').filter({ hasText: 'Written' })).toBeVisible();
});

test('a draft is tried after a correction, and added as tried without being written again', async ({ page, request }) => {
  await resetWidgets(request, 'durham');
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Add widget' }).click();
  const dialog = page.getByRole('dialog', { name: 'Add a widget' });
  await dialog.getByRole('textbox', { name: 'What should it show?' }).fill(INSURANCE);
  await dialog.getByRole('button', { name: 'Propose' }).click();
  const trial = dialog.getByRole('region', { name: 'Try it' });
  await trial.getByRole('button', { name: 'Try it' }).click();
  const first = trial.getByRole('article', { name: 'Summary: Summary of the bid' });
  await expect(first.getByText('✓ Checked: every figure is in the facts cited')).toBeVisible();

  const facts = dialog.getByRole('region', { name: 'The facts it uses' });
  await facts.getByRole('textbox', { name: 'Not quite? Say what to add or leave out' }).fill('leave out our notes');
  await facts.getByRole('button', { name: 'Apply' }).click();
  await expect(trial.getByText('Changed since this try: try it again to see the change.')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Add and write it' })).toBeVisible(); // the old try is not kept
  await trial.getByRole('button', { name: 'Try it again' }).click();
  await expect(trial.getByText('Changed since this try: try it again to see the change.')).toHaveCount(0);
  const tried = await first.getByRole('link', { name: 'Open as a page' }).getAttribute('href');
  expect(tried).toMatch(/^\/bids\/durham\/summaries\/w_/);

  const created = page.waitForResponse((r) => r.url().endsWith('/api/bids/durham/widgets') && r.request().method() === 'POST');
  await dialog.getByRole('button', { name: 'Add it as tried' }).click();
  const made = (await (await created).json()) as { writing: boolean; writeup_id: string };
  expect(made).toMatchObject({ writing: false, writeup_id: tried?.split('/').pop() }); // kept, not written again
  const card = page.getByRole('region', { name: 'Insurance requirements' });
  await expect(card.getByRole('link', { name: 'Open as a page' })).toHaveAttribute('href', tried ?? '');
});

test('a table described in words is tried, given a column in words, and shown row by row with its sources', async ({ page, request }) => {
  await resetWidgets(request, 'durham');
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Add widget' }).click();
  const dialog = page.getByRole('dialog', { name: 'Add a widget' });
  await dialog.getByRole('textbox', { name: 'What should it show?' }).fill('A table of every deadline, with its date');
  await dialog.getByRole('button', { name: 'Propose' }).click();
  await expect(dialog.getByText('A table: Deadline · Date', { exact: true })).toBeVisible();

  const trial = dialog.getByRole('region', { name: 'Try it' });
  await trial.getByRole('button', { name: 'Try it' }).click();
  const tried = trial.getByRole('table', { name: 'Table of the bid' });
  await expect(tried.getByRole('columnheader')).toHaveText(['Deadline', 'Date', 'Source']);
  const uses = Number((await dialog.getByText(/^Uses \d+ facts/).textContent())?.match(/\d+/)?.[0]);
  await expect(tried.getByRole('row')).toHaveCount(uses + 1); // a row for each fact it uses, under the header
  await expect(tried.getByRole('row').filter({ has: page.getByRole('link', { name: /^Open fact / }) })).toHaveCount(uses); // each fact's row links to the fact
  await expect(trial.getByText(`✓ Checked: every figure is in the facts cited`)).toBeVisible();

  const facts = dialog.getByRole('region', { name: 'The facts it uses' });
  await facts.getByRole('textbox', { name: 'Not quite? Say what to add or leave out' }).fill('add a column for who');
  await facts.getByRole('button', { name: 'Apply' }).click();
  await expect(dialog.getByText('A table: Deadline · Date · Who', { exact: true })).toBeVisible();
  await expect(trial.getByText('Changed since this try: try it again to see the change.')).toBeVisible();
  await trial.getByRole('button', { name: 'Try it again' }).click();
  await expect(trial.getByRole('table').getByRole('columnheader')).toHaveText(['Deadline', 'Date', 'Who', 'Source']);

  await dialog.getByRole('button', { name: 'Add it as tried' }).click();
  await expect(dialog).toHaveCount(0);
  const card = page.getByRole('region', { name: 'Key deadlines' });
  await expect(card.getByRole('table').getByRole('columnheader')).toHaveText(['Deadline', 'Date', 'Who', 'Source']);
  await cardAction(page, 'Key deadlines', 'How this is made');
  await expect(card.getByRole('definition').filter({ hasText: 'A table: Deadline · Date · Who' })).toBeVisible();
});

test('a summary from the chat is pinned to the Overview and kept in the library', async ({ page, request }) => {
  await resetWidgets(request, 'durham');
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Summarise the bid');
  const summary = chat.getByRole('article', { name: 'Summary: Summary of the bid' });
  await expect(summary.getByText('✓ Checked: every figure is in the facts cited')).toBeVisible();

  await summary.getByRole('button', { name: 'Pin to Overview' }).click();
  await expect(summary.getByRole('link', { name: 'On the Overview' })).toBeVisible();
  await summary.getByRole('button', { name: 'Save to library' }).click();
  await expect(summary.getByRole('link', { name: 'On the Overview and in the library' })).toBeVisible();
  await expect(summary.getByRole('button', { name: 'Save to library' })).toHaveCount(0);

  await summary.getByRole('link', { name: 'On the Overview and in the library' }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/overview(\?.*)?$/);
  const card = page.getByRole('region', { name: 'Summary of the bid' });
  await expect(card.getByText('Library widget', { exact: true })).toBeVisible();
  await expect(card.getByRole('article', { name: /^Summary: / })).toBeVisible();
});

test('a table from the chat is pinned to the Overview and kept in the library', async ({ page, request }) => {
  await resetWidgets(request, 'durham');
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Put the procurement dates in a table');
  const table = chat.getByRole('article', { name: 'Table: Table of the bid' });
  await expect(table.getByRole('table').getByRole('columnheader')).toHaveText(['Event', 'Date', 'Source']);
  await expect(table.getByRole('row')).toHaveCount(4); // the header and a row for each of the three facts
  await expect(table.getByRole('cell', { name: 'Questions due: 2024-05-24 at 2 pm ET.' })).toBeVisible();
  await expect(table.getByText('✓ Checked: every figure is in the facts cited')).toBeVisible();
  await expect(table.getByText('3 rows from 3 facts')).toBeVisible();

  await table.getByRole('button', { name: 'Pin to Overview' }).click();
  await expect(table.getByRole('link', { name: 'On the Overview' })).toBeVisible();
  await table.getByRole('link', { name: 'On the Overview' }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/overview(\?.*)?$/);
  const card = page.getByRole('region', { name: 'Table of the bid' }); // pinned as it was written: the same three rows
  await expect(card.getByRole('table').getByRole('columnheader')).toHaveText(['Event', 'Date', 'Source']);
  await expect(card.getByRole('table').getByRole('row')).toHaveCount(4);
  await expect(card.getByRole('cell', { name: 'Questions due: 2024-05-24 at 2 pm ET.' })).toBeVisible();
  await card.getByRole('button', { name: 'Actions for Table of the bid' }).click();
  await expect(page.getByRole('menuitem')).toHaveText(['Write again', 'Edit…', 'Save to library', 'How this is made', 'Copy as CSV', 'Hide from the Overview', 'Remove from this bid']);
  await page.keyboard.press('Escape');

  // Kept in the library, its facts are chosen by kind, so what the card shows is written again from them.
  // The assistant stayed open when the link took the page to the Overview.
  const again = page.getByRole('complementary', { name: 'Chat' }).getByRole('article', { name: 'Table: Table of the bid' });
  await again.getByRole('button', { name: 'Save to library' }).click();
  await expect(again.getByRole('link', { name: 'On the Overview and in the library' })).toBeVisible();
  await expect(again.getByRole('button', { name: 'Save to library' })).toHaveCount(0);
  await expect(card.getByText('Library widget', { exact: true })).toBeVisible();
  await expect(card.getByRole('table').getByRole('columnheader')).toHaveText(['Event', 'Date', 'Source']);
});

test('a chart from the chat is pinned to the Overview as it was drawn', async ({ page, request }) => {
  await resetWidgets(request, 'durham');
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Chart the employees by type');
  const chart = chat.getByRole('figure', { name: 'Chart: Employees by type' });
  await chart.getByRole('button', { name: 'Pin to Overview' }).click();
  await expect(chart.getByRole('link', { name: 'On the Overview' })).toBeVisible();
  await expect(chart.getByRole('button', { name: 'Save to library' })).toHaveCount(0); // a chart is drawn by the chat, not written

  await page.goto('/bids/durham/overview');
  const card = page.getByRole('region', { name: 'Employees by type' });
  await expect(card.getByRole('figure', { name: 'Chart: Employees by type' }).getByRole('group', { name: 'bar chart: Employees by type' })).toBeVisible();
  await card.getByRole('button', { name: 'Seasonal: 186 employees' }).click(); // the same marks work on a card
  await expect(card.getByRole('region', { name: 'Where this came from' })).toContainText('Seasonal: 186 employees');
  await card.getByRole('button', { name: 'Actions for Employees by type' }).click();
  await expect(page.getByRole('menuitem')).toHaveText(['How this is made', 'Hide from the Overview', 'Remove from this bid']);
  await page.keyboard.press('Escape');
});

test('a library widget is added to the bid, edited, taken off it, and is still in the library', async ({ page, request }) => {
  await resetWidgets(request, 'durham');
  const made = await request.post('/api/bids/durham/widgets', {
    data: { title: 'Key deadlines', about: 'Every deadline, with its date', scope: { codes: ['D'], words: ['due'] }, library: true },
  });
  expect(made.ok()).toBeTruthy();
  const { id } = (await made.json()) as { id: string };
  expect((await request.delete(`/api/bids/durham/widgets/${id}`)).ok()).toBeTruthy(); // in the library, not on the bid

  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Add widget' }).click();
  const dialog = page.getByRole('dialog', { name: 'Add a widget' });
  await dialog.getByRole('tab', { name: 'From the library' }).click();
  const item = dialog.getByRole('listitem', { name: 'Key deadlines' });
  await expect(item.getByText(/^Uses \d+ facts: /)).toBeVisible();
  await item.getByRole('button', { name: 'Add' }).click();
  await expect(dialog).toHaveCount(0);

  const card = page.getByRole('region', { name: 'Key deadlines' });
  await expect(card.getByText('Library widget', { exact: true })).toBeVisible();
  await expect(card.getByRole('article', { name: 'Summary: Summary of the bid' })).toBeVisible();
  await cardAction(page, 'Key deadlines', 'Edit…');
  const edit = page.getByRole('dialog', { name: 'Edit “Key deadlines”' });
  await expect(edit.getByText('A library widget: a change shows on every bid that has it, and each is written again.')).toBeVisible();
  await edit.getByRole('textbox', { name: 'Title' }).fill('All deadlines');
  await edit.getByRole('button', { name: 'Save' }).click();
  const renamed = page.getByRole('region', { name: 'All deadlines' });
  await expect(renamed.getByRole('article', { name: 'Summary: Summary of the bid' })).toBeVisible();
  await cardAction(page, 'All deadlines', 'How this is made');
  await expect(renamed.getByRole('definition').filter({ hasText: 'version 2' })).toBeVisible();

  await cardAction(page, 'All deadlines', 'Remove from this bid');
  await expect(page.getByRole('region', { name: 'Submission instructions' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'All deadlines' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Add widget' }).click();
  await page.getByRole('dialog', { name: 'Add a widget' }).getByRole('tab', { name: 'From the library' }).click();
  await expect(page.getByRole('dialog', { name: 'Add a widget' }).getByRole('listitem', { name: 'All deadlines' })).toBeVisible();
});
