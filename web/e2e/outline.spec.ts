import { readFileSync } from 'node:fs';
import { type Page, expect, test } from '@playwright/test';
import { askChat, resetChat } from './helpers';

type Json = Record<string, unknown>;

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

test('a reply with an outline line shows the stored outline: its parts in order, the counts, the open question with its options and a link to download it', async ({ page, request }) => {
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
  await expect(questions).toContainText('Should the social value plan be its own part?');
  await expect(questions).toContainText('Inside the cover letter');
  await expect(chat.getByText('[[outline:', { exact: false })).toHaveCount(0); // the marker is drawn, never shown
});

const OUTLINE_ID = 'o_0123456789';
const QUESTION = 'Should the social value plan be its own part?';
const OPTIONS = [{ key: '1', label: 'Its own part', changes: false, did: '' }, { key: '2', label: 'Inside the cover letter', changes: true, did: 'Merged social-value into cover-letter (Cover letter); 3 item(s) now placed at cover-letter' }];

/** An outline as the server sends it, with the fields `over` changes. */
const outlineBody = (over: Json = {}): Json => ({
  id: OUTLINE_ID, about: 'The response to the Durham payroll RFP', created: '2026-12-06T20:00:00Z', changes: 0, faults: 0,
  parts: [{ key: 'cover-letter', title: 'Cover letter', kind: 'section', proposed: false, returned_as: [], items: 3, mentioned: 0, criteria: 0 },
          { key: 'social-value', title: 'Social value plan', kind: 'section', proposed: true, returned_as: [], items: 3, mentioned: 1, criteria: 0 }],
  counts: { items: 6, left_out: 0, sending: 0, not_placed: 0 },
  questions: [{ finding: 'social-value-part', question: QUESTION, found: 'The social value items have no section of their own in the buyer\'s list.', buyer_words: ['Describe your social value commitments', 'The cover letter must not exceed two pages'], why_open: 'The buyer asks for the commitments but names no place for them.', options: OPTIONS }],
  answers: [], answerable: true, conflicts: [], ...over,
});

/** Durham's chat history with one reply that holds the outline; a send is answered with a finished reply (`reply`) and its body
 * is kept in `sent`. Each outline the page reads is served from `outlines` by its ID, and the ID kept in `read`. */
async function showOutlines(page: Page, outlines: () => Record<string, Json>, opts: { sent?: Json[]; reply?: string; read?: string[] } = {}): Promise<void> {
  const { sent = [], reply = 'Noted.', read = [] } = opts;
  await page.route('**/api/bids/durham/chat/outlines/*', (route) => {
    const id = new URL(route.request().url()).pathname.split('/').pop()!;
    read.push(id);
    const body = outlines()[id];
    return body ? route.fulfill({ json: body }) : route.fulfill({ status: 404, json: { detail: `no outline ${id}` } });
  });
  await page.route('**/api/bids/durham/chat', async (route) => {
    if (route.request().method() === 'POST') {
      sent.push(route.request().postDataJSON() as Json);
      const done = { type: 'done', message: { id: 'm_next', role: 'assistant', at: '2026-12-06T20:01:00Z', text: reply } };
      return route.fulfill({ contentType: 'text/event-stream', body: `data: ${JSON.stringify(done)}\n\n` });
    }
    const at = '2026-12-06T20:00:00Z';
    const history = [{ id: 'm_u', role: 'user', at, text: ASK }, { id: 'm_a', role: 'assistant', at, text: `Here is the outline.\n[[outline:${OUTLINE_ID}]]` }];
    const next = sent.length ? [{ id: 'm_u2', role: 'user', at, text: String(sent[0].message) }, { id: 'm_next', role: 'assistant', at, text: reply }] : [];
    return route.fulfill({ json: [...history, ...next] });
  });
}

/** One outline, `outline()`, behind Durham's chat history. */
const showOutline = (page: Page, outline: () => Json, sent: Json[] = []): Promise<void> => showOutlines(page, () => ({ [OUTLINE_ID]: outline() }), { sent });

async function openChat(page: Page) {
  await page.goto('/bids/durham/facts');
  await page.getByRole('button', { name: 'Ask in chat' }).click();
  return page.getByRole('complementary', { name: 'Chat' });
}

test('an answerable outline shows each open question with a button for each option, and a click sends the option as the message with its outline choice', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const sent: Json[] = [];
  await showOutline(page, () => outlineBody(), sent);
  const chat = await openChat(page);

  const question = chat.getByRole('region', { name: 'Open questions' }).getByRole('group', { name: QUESTION });
  await expect(question.getByRole('button')).toHaveText(['Its own part', 'Inside the cover letter', 'None of these']);
  await question.getByRole('button', { name: 'Inside the cover letter' }).click();

  await expect(chat.getByRole('log').getByText('Noted.')).toBeVisible();
  expect(sent).toEqual([{ message: 'Inside the cover letter', outline_choice: { outline_id: OUTLINE_ID, finding: 'social-value-part', option: '2' } }]);
});

test('an outline that cannot be answered lists its questions with the options as words and no buttons', async ({ page, request }) => {
  await resetChat(request, 'durham');
  await showOutline(page, () => outlineBody({ answerable: false }));
  const chat = await openChat(page);

  const questions = chat.getByRole('region', { name: 'Open questions' });
  await expect(questions.getByRole('listitem')).toHaveText(`${QUESTION} (Its own part / Inside the cover letter)`);
  await expect(questions.getByRole('button')).toHaveCount(0);
});

test('answered questions are listed with their answers', async ({ page, request }) => {
  await resetChat(request, 'durham');
  await showOutline(page, () => outlineBody({ questions: [], answers: [{ question: QUESTION, answer: 'Its own part', changed: true }] }));
  const chat = await openChat(page);

  const answered = chat.getByRole('region', { name: 'Answered questions' });
  await expect(answered.getByRole('listitem')).toHaveText(`${QUESTION} Its own part`);
  await expect(chat.getByRole('region', { name: 'Open questions' })).toHaveCount(0);
});

test('None of these puts the cursor in the message box and sends nothing', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const sent: Json[] = [];
  await showOutline(page, () => outlineBody(), sent);
  const chat = await openChat(page);

  await chat.getByRole('group', { name: QUESTION }).getByRole('button', { name: 'None of these' }).click();
  await expect(chat.getByRole('textbox', { name: 'Message' })).toBeFocused();
  expect(sent).toEqual([]);
});

test('when the turn ends the outline is read again, and a card that is no longer answerable loses its buttons', async ({ page, request }) => {
  await resetChat(request, 'durham');
  let answerable = true;
  await showOutline(page, () => outlineBody({ answerable }));
  const chat = await openChat(page);

  const question = chat.getByRole('group', { name: QUESTION });
  await expect(question.getByRole('button', { name: 'Its own part' })).toBeVisible();
  answerable = false; // a newer outline exists by the time the turn ends
  await question.getByRole('button', { name: 'Its own part' }).click();

  await expect(chat.getByRole('log').getByText('Noted.')).toBeVisible();
  await expect(chat.getByRole('region', { name: 'Open questions' }).getByRole('listitem')).toHaveText(`${QUESTION} (Its own part / Inside the cover letter)`);
  await expect(chat.getByRole('group', { name: QUESTION })).toHaveCount(0);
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

test('an open question shows what was found, the buyer\'s words and why it is open, and an option that changes the outline says what it will do; choosing it shows the new outline', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const NEW_ID = 'o_9876543210';
  const merged = outlineBody({
    id: NEW_ID, questions: [], answers: [{ question: QUESTION, answer: 'Inside the cover letter', changed: true }],
    parts: [{ key: 'cover-letter', title: 'Cover letter', kind: 'section', proposed: false, returned_as: [], items: 6, mentioned: 0, criteria: 0 }],
  });
  const sent: Json[] = [];
  await showOutlines(page, () => ({ [OUTLINE_ID]: outlineBody(), [NEW_ID]: merged }), { sent, reply: `The social value plan is now inside the cover letter.\n[[outline:${NEW_ID}]]` });
  const chat = await openChat(page);

  const question = chat.getByRole('region', { name: 'Open questions' }).getByRole('group', { name: QUESTION });
  await expect(question.getByRole('term')).toHaveText(['What was found', "The buyer's words", 'Why it is open']);
  await expect(question.getByRole('definition')).toHaveText([
    "The social value items have no section of their own in the buyer's list.",
    '"Describe your social value commitments"; "The cover letter must not exceed two pages"',
    'The buyer asks for the commitments but names no place for them.',
  ]);
  await expect(question.getByRole('button', { name: 'Inside the cover letter' })).toHaveAccessibleDescription(String(OPTIONS[1].did));
  await expect(question.getByRole('button', { name: 'Its own part' })).toHaveAccessibleDescription('');
  await question.getByRole('button', { name: 'Inside the cover letter' }).click();

  const answered = chat.getByRole('figure', { name: 'Response outline' }).filter({ has: page.getByRole('region', { name: 'Answered questions' }) });
  await expect(answered.getByRole('list').first().getByRole('listitem')).toHaveText(['Cover letter (6 items)']);
  await expect(answered.getByRole('region', { name: 'Answered questions' }).getByRole('listitem')).toHaveText(`${QUESTION} Inside the cover letter`);
  expect(sent).toEqual([{ message: 'Inside the cover letter', outline_choice: { outline_id: OUTLINE_ID, finding: 'social-value-part', option: '2' } }]);
});

test('an answer that leaves the outline as it is is listed as answered with "(left as it is)", and no new outline is shown', async ({ page, request }) => {
  await resetChat(request, 'durham');
  let answered = false;
  const read: string[] = [];
  const outline = () => outlineBody(answered ? { questions: [], answers: [{ question: QUESTION, answer: 'Its own part', changed: false }] } : {});
  await showOutlines(page, () => ({ [OUTLINE_ID]: outline() }), { read, reply: `Your answer leaves the outline as it is, so no new outline was stored.\n[[outline:${OUTLINE_ID}]]` });
  const chat = await openChat(page);

  const question = chat.getByRole('group', { name: QUESTION });
  await expect(question.getByRole('button', { name: 'Its own part' })).toBeVisible();
  answered = true; // the server closed the question with no new outline
  await question.getByRole('button', { name: 'Its own part' }).click();

  await expect(chat.getByRole('log').getByText('Your answer leaves the outline as it is')).toBeVisible();
  const outlines = chat.getByRole('figure', { name: 'Response outline' });
  await expect(outlines.getByRole('region', { name: 'Answered questions' }).getByRole('listitem')).toHaveText([`${QUESTION} Its own part (left as it is)`, `${QUESTION} Its own part (left as it is)`]);
  await expect(chat.getByRole('region', { name: 'Open questions' })).toHaveCount(0);
  expect([...new Set(read)]).toEqual([OUTLINE_ID]); // only the one outline was ever read
});

test('the open conflicts that hold an item of the outline are listed, each linking to the Conflicts page, and one from our own records shows no title', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const conflicts = (await (await request.get('/api/bids/durham/conflicts')).json()) as { id: string; title: string; status: string }[];
  const [open, other] = conflicts.filter((x) => x.status === 'open');
  const links = [
    { id: open.id, title: open.title, internal: false, labels: ['R1'], parts: ['cover-letter', 'social-value'] },
    { id: other.id, title: other.title, internal: true, labels: ['R4', 'R5'], parts: ['whole'] },
  ];
  await showOutline(page, () => outlineBody({ conflicts: links }));
  const chat = await openChat(page);

  const list = chat.getByRole('region', { name: 'Open conflicts' });
  await expect(list.getByRole('listitem')).toHaveText([
    `R1 in Cover letter, Social value plan: ${open.title} Open in Conflicts`,
    'R4, R5 in whole: in an open conflict Open in Conflicts',
  ]);
  await expect(list).not.toContainText(other.title);
  const internal = list.getByRole('listitem').filter({ hasText: 'R4, R5' }).getByRole('link', { name: 'Open in Conflicts' });
  await expect(internal).toHaveAttribute('href', `/bids/durham/conflicts?id=${encodeURIComponent(other.id)}`);

  await list.getByRole('listitem').filter({ hasText: 'R1 in' }).getByRole('link', { name: 'Open in Conflicts' }).click();
  await expect(page).toHaveURL(`/bids/durham/conflicts?id=${encodeURIComponent(open.id)}`);
  await expect(page.getByRole('article', { name: open.title })).toBeVisible();
});

test('an outline made before questions carried their changes still shows its parts and questions, with no buttons to answer them', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const { id } = (await (await request.post('/api/test/outline')).json()) as { id: string }; // stored in the old shape
  await showHistory(page, () => `Here is the outline.\n[[outline:${id}]]`);
  await page.goto('/bids/durham/facts');
  await page.getByRole('button', { name: 'Ask in chat' }).click();

  const outline = page.getByRole('complementary', { name: 'Chat' }).getByRole('figure', { name: 'Response outline' });
  await expect(outline.getByRole('list').first().getByRole('listitem')).toHaveText(['Cover letter (3 items)', 'Pricing schedule (attachment · returned as pricing.xlsx · 2 items)', 'Social value plan (proposed · 3 items)']);
  const questions = outline.getByRole('region', { name: 'Open questions' });
  await expect(questions.getByRole('listitem')).toHaveText('Should the social value plan be its own part? (Its own part / Inside the cover letter)');
  await expect(questions.getByRole('button')).toHaveCount(0);
});
