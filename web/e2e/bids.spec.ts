import { expect, test } from '@playwright/test';
import { removeBid } from './helpers';

test('the bids list shows the bids, finds one, and starts a new one', async ({ page, request }) => {
  await removeBid(request, 'transit-hub-cctv');
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Sections' }).getByRole('link', { name: /^Bids/ }).click();
  await expect(page).toHaveURL(/\/bids$/);
  await expect(page.getByRole('heading', { name: 'Bids', level: 1 })).toBeVisible();
  const durham = page.getByRole('row', { name: /Durham/ });
  await expect(durham).toContainText('Ready');

  await page.getByRole('searchbox', { name: 'Search bids' }).fill('nothing like this');
  await expect(page.getByRole('main').getByText(/No bids match/)).toBeVisible();
  await expect(page).toHaveURL(/q=nothing/);
  await page.getByRole('searchbox', { name: 'Search bids' }).fill('durham');
  await expect(durham).toBeVisible();

  await page.getByRole('button', { name: 'New bid' }).click();
  await page.getByRole('textbox', { name: 'Bid name' }).fill('Transit Hub CCTV');
  await page.getByRole('button', { name: 'Create bid' }).click();
  await expect(page).toHaveURL(/\/bids\/transit-hub-cctv\/intake$/);
  await expect(page.getByRole('heading', { name: 'Transit Hub CCTV', level: 1 })).toBeVisible();
});

test('a bid before its first read shows the intake steps, and a read bid opens on its overview', async ({ page, request }) => {
  await removeBid(request, 'home-check');
  await request.post('/api/bids', { data: { name: 'Home check' } });
  await page.goto('/bids/home-check');
  await expect(page.getByRole('heading', { name: 'Get this bid ready to read' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'This bid' }).getByText('Overview', { exact: true })).toHaveAttribute('aria-disabled', 'true');

  await page.goto('/bids/durham');
  await expect(page).toHaveURL(/\/bids\/durham\/overview$/);
  await expect(page.getByRole('navigation', { name: 'This bid' }).getByRole('link', { name: 'Documents' })).toBeVisible();
});

test('a bid that does not exist says so', async ({ page }) => {
  await page.goto('/bids/no-such-bid');
  await expect(page.getByRole('main').getByText('This bid could not be opened')).toBeVisible();
});
