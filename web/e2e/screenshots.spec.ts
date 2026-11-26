// Writes the screenshots of the built pages to docs/rewrite/mocks/built (1440 x 900). Not part of the smoke run:
//   SCREENSHOTS=1 npx playwright test e2e/screenshots.spec.ts
import { expect, test } from '@playwright/test';
import { fileURLToPath } from 'node:url';

const OUT = fileURLToPath(new URL('../../docs/rewrite/mocks/built/', import.meta.url));
const file = (name: string) => fileURLToPath(new URL(`./files/${name}`, import.meta.url));

test.skip(!process.env.SCREENSHOTS, 'screenshots are written on request');
test.use({ viewport: { width: 1440, height: 900 } });

test('the pages of part 1', async ({ page, request }) => {
  await request.post('/api/bids', { data: { name: 'Transit Hub CCTV', customer: 'Albany Transit Authority', due: '2027-07-15' } });
  const shot = (name: string) => page.screenshot({ path: `${OUT}${name}.png` });

  await page.goto('/');
  await expect(page.getByRole('row', { name: /Durham/ })).toBeVisible();
  await shot('01-bids-list');

  await page.goto('/bids/transit-hub-cctv');
  await expect(page.getByRole('heading', { name: 'Get this bid ready to read' })).toBeVisible();
  await shot('01-bid-home-intake');

  await page.goto('/bids/transit-hub-cctv/intake');
  await page.getByRole('button', { name: 'Back' }).count();
  await page.getByRole('button', { name: /Step 1, Bid details/ }).click();
  await shot('02-intake-details');

  await page.getByRole('button', { name: /Step 2, Documents/ }).click();
  await page.locator('input[type="file"]').first().setInputFiles([file('RFP 2026-04.pdf'), file('Deal notes.md'), file('Kickoff call.json')]);
  const table = page.getByRole('grid', { name: 'Documents of this bid' });
  await expect(table.getByRole('row', { name: /Kickoff call\.json/ })).toContainText('Call transcript');
  await shot('02-intake-documents');
  await table.getByRole('row', { name: /RFP 2026-04\.pdf/ }).click();
  await expect(page.getByRole('complementary', { name: /Details of RFP/ })).toBeVisible();
  await page.waitForTimeout(400); // the panel slides in
  await shot('02-intake-documents-details');
  await page.getByRole('button', { name: 'Close details' }).click();

  await page.getByRole('button', { name: 'Accept 3 suggestions' }).click();
  await expect(table.getByRole('row', { name: /Kickoff call\.json/ })).toContainText('Confirmed');
  await page.getByRole('button', { name: 'Next: speakers' }).click();
  await expect(page.getByText('2 people have no side yet.')).toBeVisible();
  await shot('02-intake-speakers');
  await page.getByRole('button', { name: 'Use all suggestions' }).click();
  await page.getByRole('button', { name: 'Confirm speakers' }).click();
  await page.getByRole('button', { name: 'Next: review' }).click();
  await expect(page.getByText('estimated cost')).toBeVisible();
  await shot('02-intake-review');

  await page.getByRole('button', { name: 'Start reading' }).click();
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'The fact list is ready' })).toBeVisible({ timeout: 45_000 });
  await shot('02-intake-run-finished');
});
