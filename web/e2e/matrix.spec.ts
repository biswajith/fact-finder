import { expect, test } from '@playwright/test';

test('without an API key the matrix cannot be drafted', async ({ page }) => {
  await page.route('**/api/status', (route) => route.fulfill({ json: { has_key: false, model: 'gpt-6-luna', runs_folder: '/tmp/runs' } }));
  await page.goto('/bids/durham/matrix');
  await expect(page.getByRole('heading', { name: 'Compliance matrix', level: 1 })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Draft/ })).toBeDisabled();
});
