import { expect, test } from '@playwright/test';
import { askChat, makeReadBid, removeBid, resetChat } from './helpers';

// The bid's chat changes its Overview (docs/CHAT.md): "Hide the Scoring card" is scripted in e2e/server.py as a change_overview call. The
// bid is its own copy of Harbor, not Durham, so no layout of Durham is ever saved. Each change is a ledger entry the Changes page shows
// with a link back to the Overview and an Undo.

const BID = 'overview-chat';
const SCORING = 'Scoring criteria';

test.beforeEach(async ({ request }) => {
  await makeReadBid(request, BID, 'Overview chat');
  await resetChat(request, BID);
});

test.afterAll(async ({ request }) => {
  await removeBid(request, BID);
});

test('asking the chat to hide Scoring takes the card off the Overview, the Changes page says so, and Undo brings the card back', async ({ page, request }) => {
  await page.goto(`/bids/${BID}/overview`);
  await expect(page.getByRole('region', { name: SCORING })).toBeVisible();

  const chat = await askChat(page, 'Hide the Scoring card', BID);
  await expect(chat.getByText('The Scoring card is hidden.')).toBeVisible();

  await page.goto(`/bids/${BID}/overview`);
  await expect(page.getByRole('region', { name: 'Go/no-go gates' })).toBeVisible();
  await expect(page.getByRole('region', { name: SCORING })).toHaveCount(0);

  const entries = (await (await request.get(`/api/bids/${BID}/changes`)).json()) as { id: string; op: string; source: string; undone: boolean }[];
  const made = entries.filter((c) => c.op === 'overview');
  expect(made.map((c) => [c.source, c.undone])).toEqual([['chat', false]]);

  await page.goto(`/bids/${BID}/changes`);
  const item = page.getByRole('listitem').filter({ hasText: 'Overview: Scoring criteria hidden' });
  await expect(item.getByRole('link', { name: 'Open the Overview' })).toHaveAttribute('href', `/bids/${BID}/overview`);
  await item.getByRole('button', { name: `Undo change ${made[0].id}` }).click();
  await expect(item).toContainText('Undone by you');
  await expect(item.getByRole('button', { name: /^Undo change/ })).toHaveCount(0);

  await item.getByRole('link', { name: 'Open the Overview' }).click();
  await expect(page).toHaveURL(new RegExp(`/bids/${BID}/overview`));
  await expect(page.getByRole('region', { name: SCORING })).toBeVisible();
});
