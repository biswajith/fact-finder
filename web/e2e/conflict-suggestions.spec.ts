import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { resetChat } from './helpers';

// A conflict whose card has suggested answers (written by the model): each suggestion is a row, "Tell the assistant" takes the user's own
// words, and both go to the chat as `conflict_talk` instead of being recorded. The conflicts list and the chat reply are fulfilled here, so the
// tests do not depend on the model; nothing is answered for real, and Durham is left as it was.

type Json = Record<string, unknown>;
interface Conflict extends Json { id: string; title: string; status: string; options: { question: boolean }[]; sides: unknown[] }
interface Suggestion { label: string; why: string }

const SUGGESTIONS: Suggestion[] = [
  { label: 'Keep the buyer wording', why: 'The tender form is the one the buyer scores against.' },
  { label: 'Keep our wording', why: 'It matches what we can deliver.' },
];
const AT = '2027-03-03T12:00:00Z';

const openConflicts = async (request: APIRequestContext, bid: string): Promise<Conflict[]> =>
  ((await (await request.get(`/api/bids/${bid}/conflicts`)).json()) as Conflict[]).filter((x) => x.status === 'open');

/** The bid's conflicts list as the server has it now, with `change` applied to the conflict `id`, answered to every request for it. */
async function changeConflict(page: Page, request: APIRequestContext, bid: string, id: string, change: (c: Conflict) => Json): Promise<void> {
  const list = (await (await request.get(`/api/bids/${bid}/conflicts`)).json()) as Conflict[];
  const changed = list.map((x) => (x.id === id ? change(x) : x));
  await page.route(`**/api/bids/${bid}/conflicts`, (route) => route.fulfill({ json: changed }));
}

/** The bid's chat: each message sent is kept in `sent` and answered "Noted."; the history holds what was sent, each with its answer. */
async function fakeChat(page: Page, bid: string, sent: Json[]): Promise<void> {
  await page.route(`**/api/bids/${bid}/chat`, (route) => {
    if (route.request().method() === 'POST') {
      sent.push(route.request().postDataJSON() as Json);
      const done = { type: 'done', message: { id: `m_a${sent.length}`, role: 'assistant', at: AT, text: 'Noted.' } };
      return route.fulfill({ contentType: 'text/event-stream', body: `data: ${JSON.stringify(done)}\n\n` });
    }
    return route.fulfill({ json: sent.flatMap((s, i) => [{ id: `m_u${i + 1}`, role: 'user', at: AT, text: String(s.message) }, { id: `m_a${i + 1}`, role: 'assistant', at: AT, text: 'Noted.' }]) });
  });
}

const cardOf = (page: Page, title: string) => page.getByRole('article', { name: title }).getByRole('group', { name: /./ });

test.beforeEach(async ({ request }) => { await resetChat(request, 'durham'); });

test('a conflict with suggestions shows each one with its reason, "Tell the assistant", and the two direct answers, and no "Settle it in your words"', async ({ page, request }) => {
  const c = (await openConflicts(request, 'durham'))[0];
  await changeConflict(page, request, 'durham', c.id, (x) => ({ ...x, suggestions: SUGGESTIONS }));
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
  const card = cardOf(page, c.title);
  await expect(card.getByRole('button')).toHaveText([/Keep the buyer wording/, /Keep our wording/, /Tell the assistant/, /Not a real conflict/, /Ask the buyer/]);
  for (const s of SUGGESTIONS) await expect(card.getByRole('button', { name: s.label })).toHaveAccessibleDescription(s.why);
  await expect(card.getByRole('button', { name: 'Tell the assistant' })).toHaveAccessibleDescription('Explain, disagree or decide in your words');
  await expect(card.getByRole('button', { name: 'Settle it in your words' })).toHaveCount(0);
  await expect(card.getByRole('button', { name: 'Give several answers together' })).toHaveCount(0);
});

test('pressing a suggestion sends its words to the chat with the conflict and the suggestion\'s index, and the chat shows it', async ({ page, request }) => {
  const c = (await openConflicts(request, 'durham'))[0];
  const sent: Json[] = [];
  await fakeChat(page, 'durham', sent);
  await changeConflict(page, request, 'durham', c.id, (x) => ({ ...x, suggestions: SUGGESTIONS }));
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
  await cardOf(page, c.title).getByRole('button', { name: 'Keep our wording' }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log')).toContainText('Keep our wording');
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({ message: 'Keep our wording', conflict_talk: { conflict_id: c.id, suggestion: 1 } });
  expect(sent[0]).not.toHaveProperty('conflict_choice');
  await expect(page.getByRole('article', { name: c.title })).toBeVisible(); // nothing was recorded: the conflict is still open
});

test('"Tell the assistant" sends the typed words with no suggestion picked', async ({ page, request }) => {
  const c = (await openConflicts(request, 'durham'))[0];
  const words = 'The annex wins, and the other page is a typing mistake';
  const sent: Json[] = [];
  await fakeChat(page, 'durham', sent);
  await changeConflict(page, request, 'durham', c.id, (x) => ({ ...x, suggestions: SUGGESTIONS }));
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
  const card = cardOf(page, c.title);
  await card.getByRole('button', { name: 'Tell the assistant' }).click();
  await expect(card.getByRole('button', { name: 'Send', exact: true })).toBeDisabled();
  await card.getByRole('textbox', { name: 'Your words to the assistant' }).fill(words);
  await card.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log')).toContainText(words);
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({ message: words, conflict_talk: { conflict_id: c.id, suggestion: null } });
});

test('a conflict with no suggestions keeps its own rows', async ({ page, request }) => {
  const c = (await openConflicts(request, 'durham'))[0];
  await changeConflict(page, request, 'durham', c.id, (x) => ({ ...x, suggestions: [] }));
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
  const card = cardOf(page, c.title);
  await expect(card.getByRole('button', { name: 'Settle it in your words' })).toBeVisible();
  await expect(card.getByRole('button', { name: 'Tell the assistant' })).toHaveCount(0);
  await expect(card.getByRole('button', { name: 'Not a real conflict' })).toBeVisible();
});

test('a long title and a long source are shown in full, not cut', async ({ page, request }) => {
  const c = (await openConflicts(request, 'durham'))[0];
  const title = 'The tender asks for the pricing schedule to be priced per site per month over the whole term, and every figure in it must be exclusive of tax and shown in pounds sterling with the unit named beside it, while the form says otherwise in its note';
  const source = 'Prices must be given for each site for each month of the term, exclusive of tax, in pounds sterling, and the unit of each price must be named in the column beside it so that the evaluators can compare every bidder on the same basis without asking for a clarification.';
  await changeConflict(page, request, 'durham', c.id, (x) => ({
    ...x, title, suggestions: [],
    sides: [{ text: 'Priced per site per month', places: [{ doc_label: 'RFP', page: '', section: 'Pricing', text: source, unit_id: 'u-long' }] }],
  }));
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
  const article = page.getByRole('article', { name: title });
  await expect(article.getByRole('heading', { name: title })).toBeVisible();
  await expect(article.getByRole('heading', { name: title })).toHaveCSS('-webkit-line-clamp', 'none');
  await expect(page.getByRole('button', { name: new RegExp(title.slice(0, 40)) }).getByText(title, { exact: true })).toHaveCSS('-webkit-line-clamp', 'none');
  const quote = article.getByRole('region', { name: 'Read it in the documents' }).getByText(source, { exact: true });
  await expect(quote).toBeVisible();
  await expect(quote).not.toContainText('…');
});

test('on the outline\'s "Needs you" card the suggestions are the rows, a press goes to the chat, and the card stays', async ({ page, request }) => {
  const made = await request.post('/api/test/outline-page?made=fresh');
  expect(made.ok(), 'making the outlined bid').toBeTruthy();
  await resetChat(request, 'outlined');
  const list = await openConflicts(request, 'outlined');
  expect(list.length, 'the outlined bid has an open conflict').toBeGreaterThan(0);
  const c = list[0];
  const sent: Json[] = [];
  await fakeChat(page, 'outlined', sent);
  await changeConflict(page, request, 'outlined', c.id, (x) => ({ ...x, suggestions: SUGGESTIONS }));
  await page.goto('/bids/outlined/outline?view=needs');
  const pane = page.getByRole('region', { name: 'Content' });
  await pane.getByRole('list', { name: 'Questions' }).getByRole('button', { name: 'Go to question 2: Conflict' }).click();
  const card = pane.getByRole('group').filter({ has: page.getByRole('button', { name: 'Open in Conflicts' }) });
  await expect(card.getByRole('button', { name: 'Keep the buyer wording' })).toHaveAccessibleDescription(SUGGESTIONS[0].why);
  await expect(card.getByRole('button', { name: 'Settle it in your words' })).toHaveCount(0);
  await card.getByRole('button', { name: 'Keep the buyer wording' }).click();
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log')).toContainText('Keep the buyer wording');
  expect(sent[0]).toMatchObject({ message: 'Keep the buyer wording', conflict_talk: { conflict_id: c.id, suggestion: 0 } });
  await expect(pane.getByText('2 of 4')).toBeVisible(); // the deck did not move on: the conflict is still open
  await expect(card.getByRole('button', { name: 'Keep the buyer wording' })).toBeEnabled();
});
