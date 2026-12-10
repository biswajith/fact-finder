import { type Page, expect, test } from '@playwright/test';
import { layOut, makeReadBid, removeBid } from './helpers';

// The Overview the assistant lays out (docs/DECISIONS.md 14.12). `arranged` is a copy of the made-up Harbor bid, read, and laid out through the
// real endpoint with no model called. The e2e server has no script for a card's prompt, so every card is written with an answer that cites no
// fact: Gates, Submission and Key dates stay (they are always shown), the other cards are left off, and "What changed" is suggested for the
// addendum. Durham is never laid out here, so the first test only looks at it.

const BID = 'arranged';
const OVERVIEW = `/bids/${BID}/overview`;
const BAR = 'How this Overview is laid out';
const STANDARD = 'Show the standard Overview';
const BACK = 'Back to the assistant’s layout';

test.beforeEach(async ({ request }) => {
  await makeReadBid(request, BID, 'Arranged');
  await layOut(request, BID);
});

test.afterAll(async ({ request }) => {
  await removeBid(request, BID);
});

const bar = (page: Page) => page.getByRole('region', { name: BAR });
const card = (page: Page, title: string) => page.getByRole('region', { name: title, exact: true });

test('the bar shows on a bid the assistant laid out, and a bid it did not lay out has none', async ({ page }) => {
  await page.goto(OVERVIEW);
  await expect(bar(page)).toContainText('Laid out for this bid by the assistant, for a bid manager');
  await expect(page.getByRole('button', { name: 'Lay out for this bid' })).toHaveCount(0);
  await expect(page.getByRole('group', { name: 'Suggestion: What changed' })).toBeVisible(); // suggested, not added
  await expect(card(page, 'What changed')).toHaveCount(0);
  await expect(card(page, 'Scoring criteria')).toHaveCount(0); // left off: nothing on it cites a fact

  await page.goto('/bids/durham/overview');
  await expect(card(page, 'Go/no-go gates')).toBeVisible();
  await expect(bar(page)).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Lay out for this bid' })).toBeVisible(); // offered, never pressed here: it would lay Durham out
  await expect(card(page, 'Go/no-go gates').getByText('Always shown')).toHaveCount(0);
});

test('reading the Overview as a bid writer or a bid manager is kept for the bid and changes what the order line says', async ({ page, request }) => {
  await page.goto(OVERVIEW);
  const read = bar(page).getByRole('radiogroup', { name: 'Read as' });
  const why = page.getByRole('list', { name: 'Why these cards' });
  await expect(read.getByRole('radio', { name: 'Bid manager' })).toBeChecked();
  await bar(page).getByRole('button', { name: 'Why these cards' }).click();
  await expect(why.getByRole('listitem').filter({ hasText: 'Gates, submission and key dates first.' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(why).toHaveCount(0);

  await read.getByRole('radio', { name: 'Bid writer' }).click(); // it is checked once the server has it, so not `check()`
  await expect(read.getByRole('radio', { name: 'Bid writer' })).toBeChecked();
  await expect(bar(page)).toContainText('for a bid writer');
  expect(((await (await request.get(`/api/bids/${BID}/overview/arrangement`)).json()) as { role: string }).role).toBe('bid_writer');
  await bar(page).getByRole('button', { name: 'Why these cards' }).click();
  await expect(why.getByRole('listitem').filter({ hasText: 'Requirements and the buyer first.' })).toBeVisible();
  await page.keyboard.press('Escape');

  await page.reload();
  await expect(bar(page).getByRole('radio', { name: 'Bid writer' })).toBeChecked();
  await bar(page).getByRole('radio', { name: 'Bid manager' }).click();
  await expect(bar(page)).toContainText('for a bid manager');
  expect(((await (await request.get(`/api/bids/${BID}/overview/arrangement`)).json()) as { role: string }).role).toBe('bid_manager');
});

test('Why these cards gives one line for each card, kept or left off', async ({ page }) => {
  await page.goto(OVERVIEW);
  await bar(page).getByRole('button', { name: 'Why these cards' }).click();
  const why = page.getByRole('list', { name: 'Why these cards' });
  const line = (kind: string, title: string) => why.getByRole('listitem').filter({ hasText: new RegExp(`^${kind}\\s*${title}`) });
  await expect(line('Kept', 'Key dates')).toContainText('it is always shown');
  await expect(line('Kept', 'Go/no-go gates')).toContainText('it is always shown');
  await expect(line('Kept', 'Submission instructions')).toContainText('it is always shown');
  await expect(line('Left off', 'Scoring criteria')).toContainText('its answer cites no fact');
  await expect(line('Left off', 'Requirements')).toContainText('its answer cites no fact');
  await expect(line('Left off', 'Contract terms and risks')).toContainText('its answer cites no fact');
  await expect(why.getByRole('listitem').filter({ hasText: 'Gates, submission and key dates first.' })).toBeVisible();
});

test('the standard Overview is shown on request and the assistant’s layout comes back', async ({ page, request }) => {
  await page.goto(OVERVIEW);
  await expect(card(page, 'Scoring criteria')).toHaveCount(0);
  await bar(page).getByRole('button', { name: STANDARD }).click();

  await expect(bar(page)).toContainText('Showing the standard Overview. The assistant’s layout is kept.');
  await expect(card(page, 'Scoring criteria')).toBeVisible();
  await expect(card(page, 'Contract terms and risks')).toBeVisible();
  await expect(page.getByRole('group', { name: 'Suggestion: What changed' })).toHaveCount(0); // the standard Overview has no suggestions
  await expect(card(page, 'Go/no-go gates').getByText('Always shown')).toHaveCount(0);
  await expect(bar(page).getByRole('radio', { name: 'Bid writer' })).toBeDisabled();
  await expect(bar(page)).toContainText('The standard Overview has no order for a role.');
  expect(((await (await request.get(`/api/bids/${BID}/overview/arrangement`)).json()) as { standard: boolean }).standard).toBe(true);

  await bar(page).getByRole('button', { name: BACK }).click();
  await expect(bar(page)).toContainText('Laid out for this bid by the assistant, for a bid manager');
  await expect(page.getByRole('group', { name: 'Suggestion: What changed' })).toBeVisible();
  await expect(card(page, 'Scoring criteria')).toHaveCount(0);
  await expect(bar(page).getByRole('radio', { name: 'Bid writer' })).toBeEnabled();
});

test('hiding a card by hand makes the Overview the reader’s: the banner shows and the role can no longer change', async ({ page, request }) => {
  await page.goto(OVERVIEW);
  await expect(page.getByRole('status').filter({ hasText: 'You arranged this Overview' })).toHaveCount(0);
  // every card the assistant kept is always shown, so the card to hide is one the reader adds from the suggestion
  await page.getByRole('group', { name: 'Suggestion: What changed' }).getByRole('button', { name: 'Add What changed' }).click();
  await card(page, 'What changed').getByRole('button', { name: 'Actions for What changed' }).click();
  await page.getByRole('menuitem', { name: 'Hide from the Overview' }).click();

  await expect(card(page, 'What changed')).toHaveCount(0);
  await expect(page.getByRole('status').filter({ hasText: 'You arranged this Overview' }))
    .toContainText('You arranged this Overview. The assistant will only suggest changes now.');
  await expect(bar(page).getByRole('radio', { name: 'Bid writer' })).toBeDisabled();
  await expect(bar(page)).toContainText('You arranged this Overview, so its order is yours.');
  expect(((await (await request.get(`/api/bids/${BID}/overview/arrangement`)).json()) as { arranged_by_reader: boolean }).arranged_by_reader).toBe(true);
  // the role is refused by the server too, not only by the page
  expect((await request.put(`/api/bids/${BID}/overview/arrangement/role`, { data: { role: 'bid_writer' } })).status()).toBe(409);
});

test('a card the assistant could add is suggested, never added: Add puts it on, and No thanks does not ask again', async ({ page, request }) => {
  await page.goto(OVERVIEW);
  const suggestion = page.getByRole('group', { name: 'Suggestion: What changed' });
  await expect(suggestion).toContainText('What changed: an addendum or a reissued RFP was read');
  await expect(card(page, 'What changed')).toHaveCount(0);

  await suggestion.getByRole('button', { name: 'No thanks, leave What changed off' }).click();
  await expect(suggestion).toHaveCount(0);
  const held = (await (await request.get(`/api/bids/${BID}/cards`)).json()) as { cards: { id: string }[] };
  expect(held.cards.map((c) => c.id)).not.toContain('changed'); // declined: the card was not made
  await expect(card(page, 'What changed')).toHaveCount(0);
  await page.reload();
  await expect(card(page, 'Go/no-go gates')).toBeVisible();
  await expect(suggestion).toHaveCount(0);

  await makeReadBid(request, BID, 'Arranged');
  await layOut(request, BID);
  await page.reload();
  await page.getByRole('group', { name: 'Suggestion: What changed' }).getByRole('button', { name: 'Add What changed' }).click();
  await expect(page.getByRole('group', { name: 'Suggestion: What changed' })).toHaveCount(0);
  await expect(card(page, 'What changed')).toBeVisible();
  const entries = (await (await request.get(`/api/bids/${BID}/changes`)).json()) as { op: string; source: string }[];
  expect(entries.filter((c) => c.op === 'overview').map((c) => c.source)).toEqual(['ui']);
});

test('the gates, the submission and the key dates are always shown: their Hide is off on the card and in Customize', async ({ page }) => {
  await page.goto(OVERVIEW);
  const gates = card(page, 'Go/no-go gates');
  await expect(gates.getByText('Always shown')).toBeVisible();
  await gates.getByRole('button', { name: 'Actions for Go/no-go gates' }).click();
  await expect(page.getByRole('menuitem', { name: 'Hide (always shown on this Overview)' })).toBeDisabled();
  await page.keyboard.press('Escape');

  await page.getByRole('button', { name: 'Customize' }).click();
  await expect(page.getByRole('button', { name: 'Hide Go/no-go gates (always shown)' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Hide Submission instructions (always shown)' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Hide Key dates (always shown)' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Show Requirements' })).toBeEnabled(); // left off, so it is in the Hidden row
});
