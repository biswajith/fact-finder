// Writes the screenshots of the built pages to e2e/.scratch/screenshots (1440 x 900, not kept in git). Not part of the smoke run:
//   SCREENSHOTS=1 npx playwright test e2e/screenshots.spec.ts
import { expect, test } from '@playwright/test';
import { fileURLToPath } from 'node:url';
import { addFiles, fixture } from './helpers';

const OUT = fileURLToPath(new URL('./.scratch/screenshots/', import.meta.url));

test.skip(!process.env.SCREENSHOTS, 'screenshots are written on request');
test.use({ viewport: { width: 1440, height: 900 } });

test('the intake pages', async ({ page, request }) => {
  await request.post('/api/bids', { data: { name: 'Transit Hub CCTV', customer: 'Albany Transit Authority', due: '2027-07-15' } });
  const shot = (name: string) => page.screenshot({ path: `${OUT}${name}.png` });

  await page.goto('/bids');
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
  await addFiles(page, [fixture('RFP 2026-04.pdf'), fixture('Deal notes.md'), fixture('Kickoff call.json')]);
  const table = page.getByRole('grid', { name: 'Documents of this bid' });
  await expect(table.getByRole('row', { name: /Kickoff call\.json/ })).toContainText('Call transcript');
  await shot('02-intake-documents');
  await table.getByRole('row', { name: /RFP 2026-04\.pdf/ }).click();
  const panel = page.getByRole('complementary', { name: /Details of RFP/ });
  await expect(panel).toBeVisible();
  await expect(panel).toHaveCSS('opacity', '1'); // the panel has finished sliding in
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

test('the results pages', async ({ page, request }) => {
  const shot = (name: string) => page.screenshot({ path: `${OUT}${name}.png` });
  const bid = '/api/bids/durham';

  // the overview is shown as read, before a change makes the scripted summary writer rewrite it
  await page.goto('/bids/durham/overview');
  await expect(page.getByRole('region', { name: 'Key dates' }).getByRole('listitem')).not.toHaveCount(0);
  await shot('04-overview');

  // the facts: the list, a fact, and the chat with a plan that waits for a yes
  await page.goto('/bids/durham/facts');
  await expect(page.getByRole('status')).toContainText(/\d+ facts\./);
  await shot('03-facts-list');
  const found = (await (await request.get(`${bid}/facts?q=solicitation`)).json()) as { items: { facts: { text: string }[] }[] };
  await page.getByRole('searchbox', { name: 'Search the facts' }).fill('solicitation');
  await page.getByRole('link', { name: found.items.flatMap((i) => i.facts)[0].text.slice(0, 50) }).click();
  await expect(page.getByRole('heading', { name: 'Where it comes from' })).toBeVisible();
  await shot('03-facts-detail');
  await page.getByRole('link', { name: 'Back to the facts' }).click();
  await page.getByRole('button', { name: 'Ask in chat' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  for (const message of ['When is go-live?', 'Write the solicitation number out in full']) {
    await chat.getByRole('textbox', { name: 'Message' }).fill(message);
    await chat.getByRole('button', { name: 'Send' }).click();
    await expect(chat.getByRole('button', { name: 'Send' })).toBeDisabled();
  }
  await expect(chat.getByRole('button', { name: 'Yes, proceed' })).toBeVisible();
  await shot('03-facts-chat');
  await chat.getByRole('button', { name: 'Yes, proceed' }).click();
  await expect(chat.getByText('Done: the solicitation number is written out in full.')).toBeVisible();

  // something to show on the Changes page: a value set, a conflict resolved, a fact edited
  const open = (await (await request.get(`${bid}/conflicts`)).json()).find((c: { status: string }) => c.status === 'open');
  await request.post(`${bid}/conflicts/${encodeURIComponent(open.id)}/resolve`, { data: { option: 0 } });
  await request.put(`${bid}/values/meter-to-cash-module.users`, { data: { value: '60', reason: "Confirmed by the buyer's project manager" } });

  await page.goto('/bids/durham/values');
  await expect(page.getByRole('row', { name: /Meter to cash module: Users/ })).toBeVisible();
  await shot('05-values');
  await page.goto('/bids/durham/conflicts');
  await expect(page.getByRole('article')).not.toHaveCount(0);
  await shot('06-conflicts');
  await page.goto('/bids/durham/changes');
  await expect(page.getByRole('listitem', { name: /Edited a fact/ })).not.toHaveCount(0);
  await shot('07-changes');
  await page.goto('/bids/durham/dev');
  await expect(page.getByRole('grid', { name: 'Run report' })).toBeVisible();
  await shot('07-developer');
});
