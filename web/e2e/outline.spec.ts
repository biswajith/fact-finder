import { readFileSync } from 'node:fs';
import { type Page, expect, test } from '@playwright/test';
import { askChat, resetChat } from './helpers';

// The response outline the chat builds (a stored outline drawn from its [[outline:ID]] line) and the progress line a long tool
// says while the turn runs. The e2e server stores a small outline on request and holds a chat reply open (e2e/server.py).

const ASK = 'Make the outline of our response';
const REPLY = 'The outline is ready.';

/** The chat history of Durham as the page reads it: the question, then the reply (with `reply` as its words) once there is one. */
async function showHistory(page: Page, reply: () => string | null): Promise<void> {
  await page.route('**/api/bids/durham/chat', async (route) => {
    if (route.request().method() === 'POST') return route.continue({ url: new URL('/api/test/held-chat', route.request().url()).href });
    const text = reply();
    const at = '2026-12-06T20:00:00Z';
    const messages = text === null ? [] : [{ id: 'm_u', role: 'user', at, text: ASK }, { id: 'm_a', role: 'assistant', at, text }];
    return route.fulfill({ json: messages });
  });
}

test('a reply with an outline line shows the stored outline: its parts in order, the counts, the open question and a link to download it', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const { id } = (await (await request.post('/api/test/outline')).json()) as { id: string };
  await showHistory(page, () => `Here is the outline.\n[[outline:${id}]]`);
  await page.goto('/bids/durham/facts');
  await page.getByRole('button', { name: 'Ask in chat' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });

  const outline = chat.getByRole('figure', { name: 'Response outline' });
  await expect(outline.getByText('The response to the Durham payroll RFP')).toBeVisible();
  const parts = outline.getByRole('list').first().getByRole('listitem');
  await expect(parts).toHaveText([
    'Cover letter (3 items)',
    'Pricing schedule (attachment · returned as pricing.xlsx · 2 items)',
    'Social value plan (proposed · 3 items)',
  ]);
  await expect(outline.getByText('12 items · 3 left out · 1 not placed')).toBeVisible();
  const questions = outline.getByRole('region', { name: 'Open questions' });
  await expect(questions.getByRole('listitem')).toHaveText('Should the social value plan be its own part? (Its own part / Inside the cover letter)');
  await expect(questions.getByRole('button')).toHaveCount(0); // answering is a later feature
  await expect(chat.getByText('[[outline:', { exact: false })).toHaveCount(0); // the marker is drawn, never shown
});

test('the Download outline link downloads outline.md holding the outline as Markdown', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const { id } = (await (await request.post('/api/test/outline')).json()) as { id: string };
  await showHistory(page, () => `[[outline:${id}]]`);
  await page.goto('/bids/durham/facts');
  await page.getByRole('button', { name: 'Ask in chat' }).click();

  const link = page.getByRole('complementary', { name: 'Chat' }).getByRole('figure', { name: 'Response outline' }).getByRole('link', { name: 'Download outline' });
  await expect(link).toHaveAttribute('href', `/api/bids/durham/chat/outlines/${id}/outline.md`);
  const [download] = await Promise.all([page.waitForEvent('download'), link.click()]);
  expect(download.suggestedFilename()).toBe('outline.md');
  const markdown = readFileSync((await download.path())!, 'utf8');
  expect(markdown).toContain('2. Pricing schedule (returned as pricing.xlsx)');
});

test('while the outline tool runs the chat shows its latest progress line, and the line is gone once the reply is there', async ({ page, request }) => {
  await resetChat(request, 'durham');
  let released = false;
  await showHistory(page, () => (released ? REPLY : null));
  const chat = await askChat(page, ASK);

  const progress = chat.getByRole('status', { name: 'Progress' });
  await expect(progress).toHaveText('Making the outline: placing 142 items'); // the second line replaced the first
  await expect(chat.getByRole('status', { name: 'The chat is working' })).toBeVisible();

  expect((await request.post('/api/test/held-chat/release/tool')).ok()).toBeTruthy(); // the tool ends: its line goes while the turn goes on
  await expect(chat.getByRole('log').getByText('Made the outline')).toBeVisible();
  await expect(progress).toHaveCount(0);
  await expect(chat.getByRole('status', { name: 'The chat is working' })).toBeVisible();

  released = true;
  expect((await request.post('/api/test/held-chat/release/done')).ok()).toBeTruthy();
  await expect(chat.getByRole('log').getByText(REPLY)).toBeVisible();
  await expect(chat.getByRole('status', { name: 'The chat is working' })).toHaveCount(0);
});
