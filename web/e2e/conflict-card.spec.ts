import { type APIRequestContext, type Locator, type Page, expect, test } from '@playwright/test';

// A conflict is answered through the question card, on the Conflicts page and in the Overview's "Needs your answer" deck. The
// tests that answer for real pick a conflict whose first answer changes nothing (it starts no agent run) and take the answer
// back afterwards, so Durham is left as it was. Own words would start the agent, so that test only reads what the page sends.

interface Option { label: string; text: string; effect: string; question: boolean; changes: unknown[]; citation: unknown }
interface Conflict { id: string; title: string; question?: string; status: string; options: Option[]; clashes: { a: number; b: number }[] }

const openConflicts = async (request: APIRequestContext): Promise<Conflict[]> =>
  ((await (await request.get('/api/bids/durham/conflicts')).json()) as Conflict[]).filter((x) => x.status === 'open');

/** Takes back whatever answer the test left on the conflict. */
async function reopen(request: APIRequestContext, id: string): Promise<void> {
  const res = await request.post(`/api/bids/durham/conflicts/${encodeURIComponent(id)}/reopen`);
  expect([200, 409], 'reopening the conflict').toContain(res.status());
}

const questionOf = (c: Conflict): string => c.question || c.title;

/** The name of an answer's row: an answer named only by where it is stated (page and heading) is named by its own words, cut when long. */
const rowName = (o: Option): string | RegExp => (o.citation && o.text && o.text !== o.label
  ? new RegExp(`^${o.text.replace(/\s+/g, ' ').trim().slice(0, 40).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`)
  : o.label);

test('on the Conflicts page a conflict is answered by choosing a side on its card, and the conflict is then resolved', async ({ page, request }) => {
  const c = (await openConflicts(request)).find((x) => !x.options[0].question && x.options[0].changes.length === 0)!;
  const [side] = c.options;
  try {
    await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
    const card = page.getByRole('article', { name: c.title }).getByRole('group', { name: questionOf(c) });
    await expect(card).toContainText('Conflict');
    const row = card.getByRole('button', { name: rowName(side) });
    await expect(row).toHaveAccessibleDescription(side.text && side.citation ? `${side.label} · ${side.effect}` : side.effect);
    await row.click();
    await expect(page.getByRole('article', { name: c.title })).toHaveCount(0); // it left the open list
    await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=resolved`);
    await expect(page.getByRole('article', { name: c.title })).toContainText(`Resolved: ${side.label}`);
  } finally {
    await reopen(request, c.id);
  }
});

test('"Something else" on a conflict card sends the typed words as the answer, with no side picked', async ({ page, request }) => {
  const c = (await openConflicts(request))[0];
  const words = 'Use whichever the buyer confirms in writing';
  let sent: unknown = null;
  await page.route(`**/api/bids/durham/conflicts/${encodeURIComponent(c.id)}/answer`, async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({ status: 500, json: { detail: 'not answered in this test' } });
  });
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`);
  const card = page.getByRole('article', { name: c.title }).getByRole('group', { name: questionOf(c) });
  await card.getByRole('button', { name: 'Something else' }).click();
  await card.getByRole('textbox', { name: 'Your own answer' }).fill(words);
  await card.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('article', { name: c.title }).getByText('The answer was not saved')).toBeVisible();
  expect(sent).toEqual({ options: [], text: words });
});

test('answers that can stand together are given together from "Give several answers together"', async ({ page, request }) => {
  const all = await openConflicts(request);
  const together = all.find((x) => x.options.length >= 2 && !x.options[0].question && !x.options[1].question)!;
  let sent: unknown = null;
  // the server's list, with this one's clashes taken away (Durham has no pair that stands together)
  await page.route('**/api/bids/durham/conflicts', async (route) => {
    const list = (await (await route.fetch()).json()) as Conflict[];
    await route.fulfill({ json: list.map((x) => (x.id === together.id ? { ...x, clashes: [] } : x)) });
  });
  await page.route(`**/api/bids/durham/conflicts/${encodeURIComponent(together.id)}/answer`, async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({ status: 500, json: { detail: 'not answered in this test' } });
  });
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(together.id)}`);
  const card = page.getByRole('article', { name: together.title });
  await card.getByRole('button', { name: 'Give several answers together' }).click();
  await card.getByRole('switch', { name: together.options[0].label }).check();
  await card.getByRole('switch', { name: together.options[1].label }).check();
  await card.getByRole('button', { name: 'Answer', exact: true }).click();
  await expect(card.getByText('The answer was not saved')).toBeVisible();
  expect(sent).toMatchObject({ options: [0, 1] });
});

test('in "Give several answers together" a pair that clashes says why and cannot be sent', async ({ page, request }) => {
  const clashing = (await openConflicts(request)).find((x) => x.clashes.some((k) => !x.options[k.a].question && !x.options[k.b].question))!;
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(clashing.id)}`);
  const other = page.getByRole('article', { name: clashing.title });
  const { a, b } = clashing.clashes.find((k) => !clashing.options[k.a].question && !clashing.options[k.b].question)!;
  await other.getByRole('button', { name: 'Give several answers together' }).click();
  await other.getByRole('switch', { name: clashing.options[a].label }).check();
  await expect(other.getByRole('switch', { name: clashing.options[b].label })).toBeVisible();
  await other.getByRole('switch', { name: clashing.options[b].label }).check();
  await expect(other.getByText('cannot be given together')).toBeVisible();
  await expect(other.getByRole('button', { name: 'Answer', exact: true })).toBeDisabled();
});

async function openDeck(page: Page): Promise<Locator> {
  await page.goto('/bids/durham');
  return page.getByRole('region', { name: 'Needs your answer' });
}

test('the Overview asks the open conflicts one card at a time: "1 of N", Skip moves on, and answering one takes it off the list', async ({ page, request }) => {
  const open = await openConflicts(request);
  const first = open[0];
  expect(first.options[0].question || first.options[0].changes.length, 'the first open conflict can be answered without a run').toBeFalsy();
  try {
    const deck = await openDeck(page);
    await expect(deck.getByRole('heading', { name: `Needs your answer (${open.length})` })).toBeVisible();
    await expect(deck.getByText(`1 of ${open.length}`)).toBeVisible();
    await expect(deck.getByRole('article', { name: first.title })).toBeVisible();
    await deck.getByRole('button', { name: 'Skip' }).click();
    await expect(deck.getByText(`2 of ${open.length}`)).toBeVisible();
    await expect(deck.getByRole('article', { name: first.title })).toHaveCount(0);
    await deck.getByRole('button', { name: 'Back' }).click();
    await expect(deck.getByText(`1 of ${open.length}`)).toBeVisible();
    await deck.getByRole('article', { name: first.title }).getByRole('button', { name: rowName(first.options[0]) }).click();
    await expect(deck.getByRole('heading', { name: `Needs your answer (${open.length - 1})` })).toBeVisible();
    await expect(deck.getByText(`1 of ${open.length - 1}`)).toBeVisible();
    await expect(deck.getByRole('article', { name: first.title })).toHaveCount(0);
  } finally {
    await reopen(request, first.id);
  }
});

test('a conflict asked of the buyer stays in the Overview deck with its tag', async ({ page, request }) => {
  const first = (await openConflicts(request))[0];
  await page.route('**/api/bids/durham/conflicts', async (route) => {
    const list = (await (await route.fetch()).json()) as (Conflict & { asked?: unknown })[];
    const asked = list.map((x) => (x.id === first.id ? { ...x, asked: { label: 'Ask the buyer', text: 'Which date is right?', at: '2026-12-01T10:00:00Z' } } : x));
    await route.fulfill({ json: asked });
  });
  const deck = await openDeck(page);
  const card = deck.getByRole('article', { name: first.title });
  await expect(card.getByText('Asked the buyer')).toBeVisible();
  await expect(card.getByRole('group', { name: questionOf(first) })).toBeVisible();
});

interface Source { fact_id: string; text: string; doc_label: string; page: string | null }
interface WithSources extends Conflict { sources: Source[] }

test('an open conflict shows its title as a heading, and where it is stated is folded until opened', async ({ page, request }) => {
  const [c] = (await openConflicts(request)) as WithSources[];
  expect(c.sources.length, 'the conflict has sources').toBeGreaterThan(0);
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`);
  const article = page.getByRole('article', { name: c.title });
  await expect(article.getByRole('heading', { name: c.title })).toBeVisible();
  await expect(article.getByRole('group', { name: questionOf(c) })).toBeVisible();

  const fold = article.getByRole('button', { name: `Where it is stated (${c.sources.length})` });
  await expect(fold).toHaveAttribute('aria-expanded', 'false');
  await expect(article.getByRole('list', { name: 'Where it is stated' })).toHaveCount(0);
  await fold.click();
  await expect(fold).toHaveAttribute('aria-expanded', 'true');
  await expect(article.getByRole('list', { name: 'Where it is stated' }).getByRole('listitem')).toHaveCount(c.sources.length);
  await fold.click();
  await expect(article.getByRole('list', { name: 'Where it is stated' })).toHaveCount(0);
});

test('a source whose quote is the fact\'s own words shows them once; a quote that says more is shown under the fact', async ({ page, request }) => {
  const [c] = (await openConflicts(request)) as WithSources[];
  const [same, more] = c.sources;
  const fact = async (s: Source): Promise<string> => ((await (await request.get(`/api/bids/durham/facts/${encodeURIComponent(s.fact_id)}`)).json()) as { text: string }).text;
  const sameText = await fact(same);
  const moreQuote = `${await fact(more)} The clause goes on to say more than the fact does.`;
  const edited = c.sources.map((s) => (s === same ? { ...s, text: sameText.toUpperCase() } : s === more ? { ...s, text: moreQuote } : s));
  await page.route('**/api/bids/durham/conflicts', async (route) => {
    const list = (await (await route.fetch()).json()) as WithSources[];
    await route.fulfill({ json: list.map((x) => (x.id === c.id ? { ...x, sources: edited } : x)) });
  });
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`);
  const article = page.getByRole('article', { name: c.title });
  await article.getByRole('button', { name: /^Where it is stated/ }).click();
  const list = article.getByRole('list', { name: 'Where it is stated' });
  const first = list.getByRole('listitem').filter({ has: page.getByRole('link', { name: sameText, exact: false }) }).first();
  await expect(first.getByRole('link')).toBeVisible(); // the fact has loaded
  await expect(first.locator('blockquote')).toHaveCount(0);
  const second = list.getByRole('listitem').filter({ hasText: 'The clause goes on to say more than the fact does.' });
  await expect(second.locator('blockquote')).toHaveText(moreQuote);
});
