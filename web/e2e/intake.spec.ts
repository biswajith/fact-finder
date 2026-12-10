import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { addFiles, fixture, removeBid } from './helpers';

test('a bid goes from its details to a read fact list', async ({ page, request }) => {
  await removeBid(request, 'smoke-intake');
  await page.goto('/');
  await page.getByRole('button', { name: 'New bid' }).click();
  await page.getByRole('textbox', { name: 'Bid name' }).fill('Smoke intake');
  await page.getByRole('button', { name: 'Create bid' }).click();

  // details: the next step opens only with a customer
  await expect(page.getByRole('status', { name: 'Next step' })).toHaveText('Add a bid name and a customer to continue.');
  await page.getByRole('textbox', { name: /Customer/ }).fill('Ulster County');
  await page.getByRole('button', { name: 'Next: documents' }).click();

  // documents: two files are read and proposed
  await addFiles(page, [fixture('RFP 2026-04.pdf'), fixture('Deal notes.md')]);
  const table = page.getByRole('grid', { name: 'Documents of this bid' });
  await expect(table.getByRole('row', { name: /RFP 2026-04\.pdf/ })).toContainText('Ready to confirm');
  await expect(table.getByRole('row', { name: /Deal notes\.md/ })).toContainText('Deal notes');
  await expect(page.getByRole('status', { name: 'Next step' })).toHaveText('Confirm at least one document to continue.');

  // the labels are the server's short names
  await expect(table.getByRole('row', { name: /RFP 2026-04\.pdf/ })).toContainText('RFP');

  // confirm both, then review
  await page.getByRole('button', { name: 'Accept 2 suggestions' }).click();
  await expect(table.getByRole('row', { name: /RFP 2026-04\.pdf/ })).toContainText('Confirmed');
  await page.getByRole('button', { name: 'Next: review' }).click();

  // review: the estimate comes from the server and follows the accuracy
  const estimate = page.getByRole('region', { name: 'Before you start' });
  await expect(estimate).toContainText('model calls');
  await expect(estimate).toContainText('estimated cost');

  // start: the job runs and the page says the fact list is ready
  await page.getByRole('button', { name: 'Start reading' }).click();
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'The fact list is ready' })).toBeVisible({ timeout: 45_000 });
  await expect(page.getByRole('region', { name: 'The fact list is ready' })).toContainText(/\d+\s*facts/);

  // the bid is read: the nav lists its results, and the bids list says Read
  await page.goto('/bids');
  await expect(page.getByRole('row', { name: /Smoke intake/ })).toContainText('Ready');

  // a fact read from the PDF shows the cited page as an image
  type Cited = { fact_id: string; citations: { doc_no: number; page?: number | null }[] };
  const { documents } = (await (await request.get('/api/bids/smoke-intake')).json()) as { documents: { no: number; file_name: string }[] };
  const pdf = documents.find((d) => d.file_name.endsWith('.pdf'))!;
  const listed = (await (await request.get('/api/bids/smoke-intake/facts?limit=100')).json()) as { items: { facts: Cited[] }[] };
  const fromPdf = listed.items.flatMap((i) => i.facts).find((f) => f.citations.some((c) => c.doc_no === pdf.no && c.page))!;
  await page.goto(`/bids/smoke-intake/facts?fact=${fromPdf.fact_id}`);
  await expect(page.getByRole('img', { name: /with the cited text marked/ })).toBeVisible();
});

test('the speakers of a call are placed on a side and confirmed', async ({ page, request }) => {
  await removeBid(request, 'call-check');
  await request.post('/api/bids', { data: { name: 'Call check', customer: 'Ulster County' } });
  await page.goto('/bids/call-check/intake');
  await addFiles(page, [fixture('Kickoff call.json')]);
  const table = page.getByRole('grid', { name: 'Documents of this bid' });
  await expect(table.getByRole('row', { name: /Kickoff call\.json/ })).toContainText('Call transcript');
  await page.getByRole('checkbox', { name: 'Select All' }).check();
  await page.getByRole('button', { name: 'Confirm', exact: true }).click();
  await page.getByRole('button', { name: 'Next: speakers' }).click();

  // the model's suggestions are offered; none is set until the person takes it
  const speakers = page.getByRole('region', { name: 'Call speakers' });
  await expect(speakers).toContainText('2 people have no side yet.');
  await expect(page.getByRole('button', { name: 'Confirm speakers' })).toBeDisabled();
  await page.getByRole('button', { name: 'Use all suggestions' }).click();
  await expect(speakers).toContainText('All sides are set.');
  await page.getByRole('button', { name: 'Confirm speakers' }).click();
  await expect(speakers).toContainText('Speakers confirmed');
  await expect(page.getByRole('button', { name: 'Next: review' })).toBeEnabled();
});

test('with two buyer documents the review step lets the user set which one wins, and clears it', async ({ page, request }) => {
  await removeBid(request, 'order-check');
  await request.post('/api/bids', { data: { name: 'Order check', customer: 'Ulster County' } });
  const upload = async (name: string, body: Buffer, patch: Record<string, unknown>) => {
    const made = await request.post(`/api/bids/order-check/documents?name=${encodeURIComponent(name)}`, { data: body, headers: { 'content-type': 'application/octet-stream' } });
    const { no } = (await made.json()) as { no: number };
    await request.patch(`/api/bids/order-check/documents/${no}`, { data: { confirmed: true, ...patch } });
  };
  await upload('RFP 2026-04.pdf', readFileSync(fixture('RFP 2026-04.pdf')), { playbook: 'rfp', issue_date: '2026-04-01' });
  await upload('Addendum 1.md', Buffer.from('# Addendum 1\n\nProposals are now due June 24.\n'), { playbook: 'change-addendum', issue_date: '2026-05-01', issue_number: 1 });

  await page.goto('/bids/order-check/intake');
  await page.getByRole('button', { name: /Review and start/ }).click();
  await page.getByRole('button', { name: /Which document wins/ }).click();
  const list = page.getByRole('list', { name: 'Documents, highest precedence first' });
  // without an order the later issue is first
  await expect(list.getByRole('listitem')).toHaveText([/Addendum 1/, /RFP/]);
  await page.getByRole('button', { name: /Move .*Addendum 1.* down/ }).click();
  await expect(list.getByRole('listitem')).toHaveText([/RFP/, /Addendum 1/]);
  await page.getByRole('button', { name: 'Confirm order' }).click();
  await expect(page.getByRole('button', { name: 'Which document wins: set' })).toBeVisible();
  expect(((await (await request.get('/api/bids/order-check')).json()) as { precedence: string[] }).precedence).toHaveLength(2);

  await page.getByRole('button', { name: /Clear \(later issue wins\)/ }).click();
  await expect(page.getByRole('button', { name: 'Which document wins', exact: true })).toBeVisible();
  expect(((await (await request.get('/api/bids/order-check')).json()) as { precedence: string[] | null }).precedence).toBeNull();
});
