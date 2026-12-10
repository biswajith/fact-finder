import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { inDays, makeBid, removeBid } from './helpers';

// The home page and the Bids list. The bids they list are Durham and Harbor (built by e2e/server.py) and, for each test, the few it makes
// itself; a test that makes bids removes them again, so the bid count and the lists of the other specs are as they were.

const MADE = ['pin-first', 'star-me', 'due-soon', 'limit-1', 'limit-2', 'limit-3', 'limit-4', 'limit-5', 'limit-6'];

test.afterEach(async ({ request }) => {
  for (const slug of MADE) await removeBid(request, slug);
});

const bidRow = (page: Page, name: string) => page.getByRole('row', { name, exact: true });

test('each row of Since your last visit has one action that goes to its page', async ({ page }) => {
  await page.goto('/');
  const since = page.getByRole('region', { name: 'Since your last visit' });
  const read = since.getByRole('link', { name: /^Review Harbor: \d+ documents read$/ });
  await expect(read).toHaveAttribute('href', '/bids/harbor/changes');
  await expect(since.getByRole('link', { name: /^Open Harbor: \d+ conflicts? opened$/ })).toHaveAttribute('href', '/bids/harbor/conflicts');
  await expect(since.getByRole('link', { name: /^Review Harbor: Addendum 1 moved \d+ dates?$/ })).toHaveAttribute('href', '/bids/harbor/changes');
  await read.click();
  await expect(page).toHaveURL(/\/bids\/harbor\/changes$/);
});

test('Needs you puts a pinned bid first, with at most six bids and a link to all of them', async ({ page, request }) => {
  await makeBid(request, 'Pin first', { pinned: true });
  await page.goto('/');
  const needs = page.getByRole('region', { name: 'Needs you' });
  const card = needs.getByRole('article', { name: 'Pin first' });
  await expect(card).toContainText('Pinned');
  await expect(card.getByRole('link', { name: 'Open Pin first' })).toHaveAttribute('href', '/bids/pin-first');
  await expect(card.getByRole('button', { name: 'Ask about Pin first' })).toBeEnabled();
  await expect.poll(async () => (await needs.getByRole('heading', { level: 3 }).allTextContents())[0]).toBe('Pin first');
  await expect.poll(() => needs.getByRole('article').count()).toBeLessThanOrEqual(6);

  const all = ((await (await request.get('/api/bids')).json()) as unknown[]).length;
  await needs.getByRole('link', { name: `All ${all} bids` }).click();
  await expect(page).toHaveURL(/\/bids$/);
  await expect(page.getByRole('heading', { name: 'Bids', level: 1 })).toContainText(String(all));
});

test('pinning a bid in the list puts it first in Needs you, and unpinning takes it off the pin', async ({ page, request }) => {
  await makeBid(request, 'Star me');
  await page.goto('/bids');
  await bidRow(page, 'Star me').getByRole('button', { name: 'Pin Star me' }).click();
  await expect(bidRow(page, 'Star me').getByRole('button', { name: 'Unpin Star me' })).toHaveAttribute('aria-pressed', 'true');
  expect(((await (await request.get('/api/bids')).json()) as { bid_id: string; pinned: boolean }[]).find((b) => b.bid_id === 'star-me')?.pinned).toBe(true);

  await page.getByRole('navigation', { name: 'Sections' }).getByRole('link', { name: 'Home' }).click();
  const needs = page.getByRole('region', { name: 'Needs you' });
  await expect(needs.getByRole('article', { name: 'Star me' })).toContainText('Pinned');
  await expect.poll(async () => (await needs.getByRole('heading', { level: 3 }).allTextContents())[0]).toBe('Star me');

  await page.getByRole('navigation', { name: 'Sections' }).getByRole('link', { name: /^Bids/ }).click();
  await bidRow(page, 'Star me').getByRole('button', { name: 'Unpin Star me' }).click();
  await expect(bidRow(page, 'Star me').getByRole('button', { name: 'Pin Star me' })).toHaveAttribute('aria-pressed', 'false');
});

test('a saved view and the search narrow the list, and Clear filters brings every bid back', async ({ page, request }) => {
  await makeBid(request, 'Due soon', { due: inDays(5) });
  await page.goto('/bids');
  await expect(bidRow(page, 'Durham')).toBeVisible();
  await expect(bidRow(page, 'Due soon')).toBeVisible();

  const views = page.getByRole('group', { name: 'Saved views' });
  await views.getByRole('button', { name: 'Due this month' }).click();
  await expect(views.getByRole('button', { name: 'Due this month' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page).toHaveURL(/due=Overdue%2CThis\+week%2CThis\+month/);
  await expect(bidRow(page, 'Due soon')).toBeVisible();
  await expect(bidRow(page, 'Durham')).toHaveCount(0); // it has no due date
  await expect(page.getByText(/\d+ bids? shown/)).toBeVisible();

  await views.getByRole('button', { name: 'Not read yet' }).click();
  await expect(bidRow(page, 'Due soon')).toBeVisible(); // no document was added, so it is not read yet
  await expect(bidRow(page, 'Durham')).toHaveCount(0);
  await expect(bidRow(page, 'Harbor')).toHaveCount(0);

  await page.getByRole('button', { name: 'Clear filters' }).click();
  await expect(bidRow(page, 'Durham')).toBeVisible();
  await expect(bidRow(page, 'Harbor')).toBeVisible();

  await page.getByRole('searchbox', { name: 'Search bids' }).fill('tidewater');
  await expect(bidRow(page, 'Harbor')).toBeVisible(); // by customer
  await expect(bidRow(page, 'Durham')).toHaveCount(0);
  await expect(page).toHaveURL(/q=tidewater/);
});

async function makeLimitBids(request: APIRequestContext): Promise<void> {
  for (let n = 1; n <= 6; n++) await makeBid(request, `Limit ${n}`);
}

test('Ask about these takes five bids, and says why it takes none when six are selected', async ({ page, request }) => {
  await makeLimitBids(request);
  await page.goto('/bids');
  await page.getByRole('searchbox', { name: 'Search bids' }).fill('Limit');
  await expect(page.getByText('6 bids shown')).toBeVisible();
  await page.getByRole('checkbox', { name: 'Select all shown bids' }).check();
  const bar = page.getByRole('region', { name: 'Selected bids' });
  await expect(bar).toContainText('6 selected');

  await bar.getByRole('button', { name: 'Ask about these' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'The chat takes up to 5' }))
    .toHaveText('The chat takes up to 5 narrative proposals at once, and 6 are selected. Unselect 1 to continue.');
  await expect(page.getByRole('complementary', { name: 'Chat' })).toHaveCount(0); // none was added

  await page.getByRole('checkbox', { name: 'Select Limit 6' }).uncheck();
  await expect(bar).toContainText('5 selected');
  await expect(page.getByRole('status').filter({ hasText: 'The chat takes up to 5' })).toHaveCount(0);
  await bar.getByRole('button', { name: 'Ask about these' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  const chips = chat.getByRole('group', { name: 'Narrative proposals in this chat' });
  for (let n = 1; n <= 5; n++) await expect(chips.getByLabel(`Limit ${n} in the chat`)).toBeVisible();
  await expect(chips.getByLabel('Limit 6 in the chat')).toHaveCount(0);
});

test('Delete still asks first: Keep leaves the bid, Delete removes it', async ({ page, request }) => {
  await makeBid(request, 'Limit 1');
  await page.goto('/bids');
  await bidRow(page, 'Limit 1').getByRole('button', { name: 'Delete Limit 1' }).click();
  const ask = page.getByRole('alertdialog', { name: 'Delete this bid?' });
  await expect(ask).toContainText('Limit 1, its 0 documents, facts, changes and chat will be deleted. This cannot be undone.');
  await ask.getByRole('button', { name: 'Keep' }).click();
  await expect(ask).toHaveCount(0);
  await expect(bidRow(page, 'Limit 1')).toBeVisible();
  expect((await request.get('/api/bids/limit-1')).status()).toBe(200);

  await bidRow(page, 'Limit 1').getByRole('button', { name: 'Delete Limit 1' }).click();
  await page.getByRole('alertdialog', { name: 'Delete this bid?' }).getByRole('button', { name: 'Delete' }).click();
  await expect(bidRow(page, 'Limit 1')).toHaveCount(0);
  expect((await request.get('/api/bids/limit-1')).status()).toBe(404);
});
