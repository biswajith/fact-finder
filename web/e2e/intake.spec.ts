import { expect, test } from '@playwright/test';
import { fileURLToPath } from 'node:url';

const file = (name: string) => fileURLToPath(new URL(`./files/${name}`, import.meta.url));

test('a bid goes from its details to a read fact list', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'New bid' }).click();
  await page.getByRole('textbox', { name: 'Bid name' }).fill('Smoke intake');
  await page.getByRole('button', { name: 'Create bid' }).click();

  // details: the next step opens only with a customer
  await expect(page.getByText('Add a bid name and a customer to continue.')).toBeVisible();
  await page.getByRole('textbox', { name: /Customer/ }).fill('Ulster County');
  await page.getByRole('button', { name: 'Next: documents' }).click();

  // documents: two files are read and proposed
  await page.locator('input[type="file"]').first().setInputFiles([file('RFP 2026-04.pdf'), file('Deal notes.md')]);
  const table = page.getByRole('grid', { name: 'Documents of this bid' });
  await expect(table.getByRole('row', { name: /RFP 2026-04\.pdf/ })).toContainText('Ready to confirm');
  await expect(table.getByRole('row', { name: /Deal notes\.md/ })).toContainText('Deal notes');
  await expect(page.getByText('Confirm at least one document to continue.')).toBeVisible();

  // the labels are the server's short names
  await expect(table.getByRole('row', { name: /RFP 2026-04\.pdf/ })).toContainText('RFP');

  // confirm both, then review
  await page.getByRole('button', { name: 'Accept 2 suggestions' }).click();
  await expect(table.getByRole('row', { name: /RFP 2026-04\.pdf/ })).toContainText('Confirmed');
  await page.getByRole('button', { name: 'Next: review' }).click();

  // review: the estimate comes from the server and follows the accuracy
  await expect(page.getByText('model calls')).toBeVisible();
  await expect(page.getByText('estimated cost')).toBeVisible();

  // start: the job runs and the page says the fact list is ready
  await page.getByRole('button', { name: 'Start reading' }).click();
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'The fact list is ready' })).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText('facts', { exact: true }).first()).toBeVisible();

  // the bid is read: the nav lists its results, and the bids list says Read
  await page.goto('/');
  await expect(page.getByRole('row', { name: /Smoke intake/ })).toContainText('Read');

  // a fact read from the PDF shows the cited page as an image
  await page.goto('/bids/smoke-intake/facts');
  await page.getByRole('link').filter({ hasText: /RFP, page \d/ }).first().click();
  await expect(page.getByRole('img', { name: /with the cited text marked/ })).toBeVisible();
});

test('the speakers of a call are placed on a side and confirmed', async ({ page, request }) => {
  await request.post('/api/bids', { data: { name: 'Call check', customer: 'Ulster County' } });
  await page.goto('/bids/call-check/intake');
  await page.locator('input[type="file"]').first().setInputFiles([file('Kickoff call.json')]);
  const table = page.getByRole('grid', { name: 'Documents of this bid' });
  await expect(table.getByRole('row', { name: /Kickoff call\.json/ })).toContainText('Call transcript');
  await page.getByRole('checkbox', { name: 'Select All' }).check();
  await page.getByRole('button', { name: 'Confirm', exact: true }).click();
  await page.getByRole('button', { name: 'Next: speakers' }).click();

  // the model's suggestions are offered; none is set until the person takes it
  await expect(page.getByText('2 people have no side yet.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Confirm speakers' })).toBeDisabled();
  await page.getByRole('button', { name: 'Use all suggestions' }).click();
  await expect(page.getByText('All sides are set.')).toBeVisible();
  await page.getByRole('button', { name: 'Confirm speakers' }).click();
  await expect(page.getByText('Speakers confirmed')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Next: review' })).toBeEnabled();
});
