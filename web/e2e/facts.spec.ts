import { expect, test } from '@playwright/test';
import { resetChat, undoFact } from './helpers';

test('the facts are filtered, one is opened, edited and deleted, and the CSV downloads', async ({ page, request }) => {
  const found = (await (await request.get('/api/bids/durham/facts?q=go-live')).json()) as { items: { facts: { fact_id: string; text: string }[] }[] };
  const target = found.items.flatMap((i) => i.facts)[0];  // the fact the test edits
  await undoFact(request, 'durham', target.fact_id);  // a run that stopped halfway may have left it changed
  await page.goto('/bids/durham/facts');
  await expect(page.getByRole('heading', { name: 'Facts', level: 1 })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'This bid' }).getByRole('link', { name: /Facts/ })).toContainText('481');

  // a filter narrows the list and lives in the URL
  await page.getByRole('searchbox', { name: 'Search the facts' }).fill('go-live');
  await expect(page).toHaveURL(/q=go-live/);
  const row = page.getByRole('link', { name: target.text.slice(0, 50) });
  await expect(row).toBeVisible();

  // a fact opens in the main column, with its citation shown by the document's label
  await row.click();
  await expect(page).toHaveURL(new RegExp(`fact=${target.fact_id}`));
  const fact = page.getByRole('article', { name: 'Fact' });
  await expect(fact.getByRole('heading', { name: 'Where it comes from' })).toBeVisible();
  await expect(fact.getByText(/^Read from /)).toBeVisible();

  // edit it: the text changes and the change shows as a word diff against the first reading
  await fact.getByRole('button', { name: 'Edit', exact: true }).click();
  await fact.getByRole('textbox', { name: 'Fact text' }).fill('Go-live is planned for the autumn of 2026.');
  await fact.getByRole('button', { name: 'Save change' }).click();
  await expect(fact.getByText('Changed from the first reading')).toBeVisible();

  // delete it, then restore it
  await fact.getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(fact.getByText('Deleted', { exact: true })).toBeVisible();
  await fact.getByRole('button', { name: 'Restore', exact: true }).click();
  await expect(fact.getByText('Deleted', { exact: true })).toHaveCount(0);

  // back to the list, and the export downloads a CSV of the filtered list
  await fact.getByRole('link', { name: 'Back to the facts' }).click();
  await expect(page).toHaveURL(/q=go-live/);
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  await page.getByRole('menuitem', { name: /For the team/ }).click();
  expect((await download).suggestedFilename()).toBe('durham_bid_facts.csv');

  await undoFact(request, 'durham', target.fact_id);  // Durham is left as it was
});

test('"Ask in chat" on an open fact opens the chat with the box started on that fact', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const found = (await (await request.get('/api/bids/durham/facts?q=go-live')).json()) as { items: { facts: { fact_id: string }[] }[] };
  const id = found.items.flatMap((i) => i.facts)[0].fact_id;
  await page.goto(`/bids/durham/facts?fact=${id}`);
  const fact = page.getByRole('article', { name: 'Fact' });
  await expect(fact.getByRole('heading', { name: 'Where it comes from' })).toBeVisible();
  await expect(page.getByRole('complementary', { name: 'Chat' })).toHaveCount(0);
  await fact.getByRole('button', { name: 'Ask in chat' }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('textbox', { name: 'Message' })).toHaveValue(`About [${id}]: `);
});

test('the chat answers, shows a plan that waits for a yes, and carries it out when told to', async ({ page, request }) => {
  await resetChat(request, 'durham');
  await page.goto('/bids/durham/facts');
  await page.getByRole('button', { name: 'Ask in chat' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await expect(chat).toBeVisible();

  // the chat is resized between 340 and 960 px, keeping 320 px for the page
  const handle = page.getByRole('separator', { name: 'Width of the chat' });
  await expect(handle).toHaveAttribute('aria-valuenow', '420');
  await handle.focus();
  await page.keyboard.press('End');
  await expect(handle).toHaveAttribute('aria-valuenow', '340');
  await page.keyboard.press('Home');
  await expect(handle).toHaveAttribute('aria-valuenow', '960');  // 1280 px wide: 960 is both the widest and 1280 less the 320 kept
  await page.keyboard.press('End');
  await expect(handle).toHaveAttribute('aria-valuenow', '340');
  await page.keyboard.press('Shift+ArrowLeft');
  await expect(handle).toHaveAttribute('aria-valuenow', '420');

  await chat.getByRole('textbox', { name: 'Message' }).fill('When is go-live?');
  await chat.getByRole('button', { name: 'Send' }).click();
  await expect(chat.getByText('The City expects go-live in 2026')).toBeVisible();
  // the plan is folded into one line above the answer, and opens to show its steps
  await chat.getByRole('button', { name: /Worked through 2 steps/ }).click();
  await expect(chat.getByText('Look up the go-live date')).toBeVisible();

  // a plan that changes a fact on a guess waits for a yes
  await chat.getByRole('textbox', { name: 'Message' }).fill('Write the solicitation number out in full');
  await chat.getByRole('button', { name: 'Send' }).click();
  const tray = chat.getByRole('region', { name: 'Plan waiting for your answer' });
  await expect(tray.getByText(/I am assuming: You meant the RFP/)).toBeVisible();
  await expect(chat.getByText('Shall I go ahead?')).toHaveCount(0);
  await expect(chat.getByRole('button', { name: 'No, change the plan' })).toBeVisible();
  await chat.getByRole('button', { name: 'Yes, proceed' }).click();
  await expect(chat.getByText('Done: the solicitation number is written out in full.')).toBeVisible();
  await expect(tray).toHaveCount(0);

  // the change is in the activity feed, with the chat as its source
  await page.goto('/bids/durham/changes');
  const edit = page.getByRole('listitem', { name: /Edited a fact/ }).filter({ hasText: 'The chat' }).filter({ hasNotText: 'Undone' });
  await expect(edit).toContainText('RFP 24-0031');
  await expect(edit).toContainText('The customer asked for it in full');

  await resetChat(request, 'durham'); // undo the chat's change: Durham is left as it was
});

test('the assistant opens on a page other than Facts and answers there', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Assistant' }).click();
  await expect(page).toHaveURL(/chat=1/);
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await chat.getByRole('textbox', { name: 'Message' }).fill('When is go-live?');
  await chat.getByRole('button', { name: 'Send' }).click();
  await expect(chat.getByText('The City expects go-live in 2026')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Overview', level: 1 })).toBeVisible();  // the page is still there
  expect(errors).toEqual([]);
  await chat.getByRole('button', { name: 'Close the chat' }).click();
  await expect(page).not.toHaveURL(/chat=1/);
  await resetChat(request, 'durham');
});
