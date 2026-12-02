import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { type APIRequestContext, expect, test } from '@playwright/test';
import { removeBid, resetChat } from './helpers';

// Pictures and tables shown in the app (docs/mocks/pictures, DECISIONS 1.17). The server's scripted picture model reads the
// Word file's picture as a diagram whose first line states a requirement (web/e2e/server.py SCOPE_READING), so the read bid
// has a fact read from a picture; the file's table gives facts from table rows.

const BID = 'picture-check';

interface Listed { items: { facts: { fact_id: string; text: string }[] }[] }

/** A bid holding the Word file, read through the API (no model is called: the server's models are scripted). */
async function readBid(request: APIRequestContext): Promise<void> {
  await removeBid(request, BID);
  expect((await request.post('/api/bids', { data: { name: 'Picture check', customer: 'Riverside' } })).ok()).toBeTruthy();
  const body = readFileSync(fileURLToPath(new URL('./files/Scope of work.docx', import.meta.url)));
  const made = await request.post(`/api/bids/${BID}/documents?name=${encodeURIComponent('Scope of work.docx')}`, { data: body, headers: { 'content-type': 'application/octet-stream' } });
  const { no } = (await made.json()) as { no: number };
  expect((await request.patch(`/api/bids/${BID}/documents/${no}`, { data: { confirmed: true, playbook: 'rfp', issue_date: '2026-04-01' } })).ok()).toBeTruthy();
  const { job_id } = (await (await request.post(`/api/bids/${BID}/process`, { data: { confirm: true } })).json()) as { job_id: string };
  await expect.poll(async () => ((await (await request.get(`/api/jobs/${job_id}`)).json()) as { status: string }).status, { timeout: 30_000 }).toBe('done');
}

async function factId(request: APIRequestContext, words: string): Promise<string> {
  const listed = (await (await request.get(`/api/bids/${BID}/facts?limit=50`)).json()) as Listed;
  const found = listed.items.flatMap((i) => i.facts).find((f) => f.text.includes(words));
  expect(found, `a fact saying "${words}"`).toBeDefined();
  return found?.fact_id ?? '';
}

test('a fact read from a picture shows the picture beside its reading, its line marked', async ({ page, request }) => {
  await readBid(request);
  await page.goto(`/bids/${BID}/facts?fact=${await factId(request, 'repairs desk must log')}`);

  await expect(page.getByText('read from a picture', { exact: true })).toBeVisible();
  const picture = page.getByRole('figure', { name: /^The picture:/ });
  await expect(picture.getByRole('img', { name: /diagram: Repairs service/ })).toBeVisible();
  await expect(picture.getByText('What the model read (2 lines). Marked: the lines this fact uses.')).toBeVisible();
  const lines = picture.getByRole('listitem');
  await expect(lines).toHaveCount(2);
  await expect(lines.filter({ hasText: 'The repairs desk must log every call' })).toHaveClass(/hit/);
  await expect(lines.filter({ hasText: 'Engineers attend from the depot' })).not.toHaveClass(/hit/);
  // the image is the picture of the file, served by the API
  const shown = await picture.getByRole('img').getAttribute('src');
  expect((await request.get(shown ?? '')).headers()['content-type']).toBe('image/png');
});

test('a fact from a table row shows the whole table with its row marked, and hides it', async ({ page, request }) => {
  await readBid(request);
  await page.goto(`/bids/${BID}/facts?fact=${await factId(request, 'within 24 hours')}`);

  const table = page.getByRole('figure', { name: 'Table: Table 1: Attendance times.' });
  await expect(table.getByRole('columnheader', { name: 'Attendance' })).toBeVisible();
  await expect(table.getByRole('row', { name: /P1 must attend within 2 hours/ })).not.toHaveAttribute('aria-current');
  await expect(table.getByRole('row', { name: /P2 must attend within 24 hours/ })).toHaveAttribute('aria-current', 'true');

  await table.getByRole('button', { name: 'Hide' }).click();
  await expect(table.getByRole('button', { name: 'Show the whole table' })).toBeVisible();
  await expect(table.getByRole('table')).toHaveCount(0);
});

test("a read document's details list its pictures with what the model read", async ({ page, request }) => {
  await readBid(request);
  await page.goto(`/bids/${BID}/intake`);
  await page.getByText('Scope of work.docx', { exact: true }).click();

  const details = page.getByRole('complementary', { name: 'Details of Scope of work.docx' });
  const pictures = details.getByRole('region', { name: 'Pictures' });
  await expect(pictures.getByText('Scope of work · diagram')).toBeVisible();
  await expect(pictures.getByText('read', { exact: true })).toBeVisible();
  await pictures.getByRole('button', { name: 'What the model read (2 lines)' }).click();
  const read = pictures.getByRole('list', { name: 'What the model read' });
  await expect(read.getByRole('listitem')).toHaveText(['The repairs desk must log every call', 'Engineers attend from the depot']);
});

test('asked for a summary, the chat shows the checked write-up with the table it explains, and opens it as a page', async ({ page, request }) => {
  await resetChat(request, 'durham');
  await page.goto('/bids/durham/facts');
  await page.getByRole('button', { name: 'Ask in chat' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await chat.getByRole('textbox', { name: 'Message' }).fill('Summarise the bid');
  await chat.getByRole('button', { name: 'Send' }).click();

  const summary = chat.getByRole('article', { name: 'Summary: Summary of the bid' });
  await expect(summary.getByRole('region', { name: 'What the documents say' })).toBeVisible();
  const fromTable = summary.getByRole('region', { name: 'From a table' });
  await expect(fromTable.getByRole('figure', { name: /^Table: / }).getByRole('table')).toBeVisible();
  await expect(summary.getByText('✓ Checked: every figure is in the facts cited')).toBeVisible();
  await expect(chat.getByText('[[summary:', { exact: false })).toHaveCount(0); // the marker is drawn, never shown

  await summary.getByRole('link', { name: 'Open as a page' }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/summaries\/w_[0-9a-f]{10}$/);
  const full = page.getByRole('main').getByRole('article', { name: 'Summary: Summary of the bid' });
  await expect(full.getByRole('region', { name: 'From a table' })).toBeVisible();
  await expect(full.getByRole('link', { name: 'Open as a page' })).toHaveCount(0);
});
