import { type APIRequestContext, type Locator, type Page, expect, test } from '@playwright/test';

// A conflict is acted on through its card: its own answers that mean something (such as "Keep the RFP fact"), "Settle it in your
// words", "Not a real conflict" and "Ask the buyer", on the Conflicts page and in the Overview's "Needs your answer" deck. The tests
// that answer for real pick a conflict whose first answer changes nothing (it starts no agent run) and take the answer back
// afterwards, so Durham is left as it was. Own words would start the agent, so that test only reads what the page sends.

interface Option { label: string; text: string; effect: string; question: boolean; changes: unknown[]; citation: unknown }
interface Conflict { id: string; title: string; question?: string; status: string; options: Option[]; clashes: { a: number; b: number }[] }

const openConflicts = async (request: APIRequestContext): Promise<Conflict[]> =>
  ((await (await request.get('/api/bids/durham/conflicts')).json()) as Conflict[]).filter((x) => x.status === 'open');

/** The answers the card offers by name: not "Ask the buyer", and not one named only by where it is stated. */
const answersOf = (c: Conflict): Option[] => c.options.filter((o) => !o.question && !(o.citation && o.text && o.text !== o.label));

const questionOf = (c: Conflict): string => (answersOf(c).length > 0 && c.question) || 'What do you want to do?';

/** The conflict answered in a test; the afterEach takes the answer back, so Durham is left as it was. */
let answered = '';
test.afterEach(async ({ request }) => {
  if (!answered) return;
  const res = await request.post(`/api/bids/durham/conflicts/${encodeURIComponent(answered)}/reopen`);
  expect([200, 409], 'reopening the conflict').toContain(res.status());
  answered = '';
});

test('on the Conflicts page a conflict is answered by an answer on its card, and the conflict is then settled', async ({ page, request }) => {
  const c = (await openConflicts(request)).find((x) => !x.options[0].question && x.options[0].changes.length === 0 && !x.options[0].citation)!;
  const [side] = c.options;
  answered = c.id;
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
  const card = page.getByRole('article', { name: c.title }).getByRole('group', { name: questionOf(c) });
  const row = card.getByRole('button', { name: side.label });
  await expect(row).toHaveAccessibleDescription(side.effect);
  await row.click();
  await expect(page.getByRole('article', { name: c.title })).toHaveCount(0); // it left the open list
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=resolved`);
  await expect(page.getByRole('article', { name: c.title })).toContainText(`Settled: ${side.label}`);
});

test('an answer named only by where it is stated is not offered as an answer', async ({ page, request }) => {
  const c = (await openConflicts(request)).find((x) => x.options.some((o) => o.citation && o.text && o.text !== o.label))!;
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`);
  const card = page.getByRole('article', { name: c.title }).getByRole('group', { name: questionOf(c) });
  await expect(card.getByRole('button', { name: 'Settle it in your words' })).toBeVisible();
  const named = c.options.filter((o) => o.citation && o.text && o.text !== o.label);
  for (const o of named) await expect(card.getByRole('button', { name: o.label })).toHaveCount(0);
  await expect(card.getByRole('button')).toHaveText([/Settle it in your words/, /Not a real conflict/, /Ask the buyer/]);
});

test('"Settle it in your words" sends the typed words as the answer, with no side picked', async ({ page, request }) => {
  const c = (await openConflicts(request))[0];
  const words = 'Use whichever the buyer confirms in writing';
  let sent: unknown = null;
  await page.route(`**/api/bids/durham/conflicts/${encodeURIComponent(c.id)}/answer`, async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({ status: 500, json: { detail: 'not answered in this test' } });
  });
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`);
  const card = page.getByRole('article', { name: c.title }).getByRole('group', { name: questionOf(c) });
  await card.getByRole('button', { name: 'Settle it in your words' }).click();
  await expect(card.getByRole('button', { name: 'Settle', exact: true })).toBeDisabled();
  await card.getByRole('textbox', { name: 'What you decided' }).fill(words);
  await card.getByRole('button', { name: 'Settle', exact: true }).click();
  await expect(page.getByRole('article', { name: c.title }).getByText('The answer was not saved')).toBeVisible();
  expect(sent).toEqual({ options: [], text: words, dismissed: false });
});

test('answers that can stand together are given together from "Give several answers together"', async ({ page, request }) => {
  const all = await openConflicts(request);
  const together = all.find((x) => answersOf(x).length >= 2)!;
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
  const [one, two] = answersOf(together);
  await card.getByRole('switch', { name: one.label }).check();
  await card.getByRole('switch', { name: two.label }).check();
  await card.getByRole('button', { name: 'Answer', exact: true }).click();
  await expect(card.getByText('The answer was not saved')).toBeVisible();
  expect(sent).toMatchObject({ options: [together.options.indexOf(one), together.options.indexOf(two)] });
});

test('in "Give several answers together" a pair that clashes says why and cannot be sent', async ({ page, request }) => {
  const stands = (x: Conflict, i: number) => answersOf(x).includes(x.options[i]);
  const clashing = (await openConflicts(request)).find((x) => x.clashes.some((k) => stands(x, k.a) && stands(x, k.b)))!;
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(clashing.id)}`);
  const other = page.getByRole('article', { name: clashing.title });
  const { a, b } = clashing.clashes.find((k) => stands(clashing, k.a) && stands(clashing, k.b))!;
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

test('the Overview asks the open conflicts one card at a time: "1 of N", Skip moves on, and closing one as not a real conflict takes it off the list', async ({ page, request }) => {
  const open = await openConflicts(request);
  const first = open[0];
  answered = first.id;
  const deck = await openDeck(page);
  await expect(deck.getByRole('heading', { name: `Needs your answer (${open.length})` })).toBeVisible();
  await expect(deck.getByText(`1 of ${open.length}`)).toBeVisible();
  await expect(deck.getByRole('article', { name: first.title })).toBeVisible();
  await deck.getByRole('button', { name: 'Skip' }).click();
  await expect(deck.getByText(`2 of ${open.length}`)).toBeVisible();
  await expect(deck.getByRole('article', { name: first.title })).toHaveCount(0);
  await deck.getByRole('button', { name: 'Back' }).click();
  await expect(deck.getByText(`1 of ${open.length}`)).toBeVisible();
  const card = deck.getByRole('article', { name: first.title });
  await card.getByRole('button', { name: 'Not a real conflict' }).click();
  await card.getByRole('button', { name: 'Close it' }).click();
  await expect(deck.getByRole('heading', { name: `Needs your answer (${open.length - 1})` })).toBeVisible();
  await expect(deck.getByText(`1 of ${open.length - 1}`)).toBeVisible();
  await expect(deck.getByRole('article', { name: first.title })).toHaveCount(0);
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
  await expect(card.getByText('Asked the buyer', { exact: true })).toBeVisible();
  await expect(card.getByText('Asked the buyer: Which date is right?')).toBeVisible();
  await expect(card.getByRole('group', { name: questionOf(first) }).getByRole('button', { name: 'Ask the buyer' })).toHaveCount(0);
});

interface Source { fact_id: string; text: string; doc_label: string; page: string | null }
interface WithSources extends Conflict { sources: Source[] }

/** The places a card shows: each fact once, without the one that only restates the title (the rule of lib/conflictsView readPlaces). */
const plainWords = (t: string): string => t.toLowerCase().replace(/\s+/g, '').replace(/[.,;:!?]+$/, '');
const shownPlaces = <S extends { fact_id: string; text?: string }>(c: { title: string; sources: S[] }): S[] =>
  c.sources.filter((s, i) => plainWords(s.text ?? '') !== plainWords(c.title) && c.sources.findIndex((x) => x.fact_id === s.fact_id) === i);

test('an open conflict shows its title as a heading and every place it is stated, open, above what to do', async ({ page, request }) => {
  const [c] = (await openConflicts(request)) as WithSources[];
  expect(c.sources.length, 'the conflict has sources').toBeGreaterThan(0);
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`);
  const article = page.getByRole('article', { name: c.title });
  await expect(article.getByRole('heading', { name: c.title })).toBeVisible();
  await expect(article.getByRole('group', { name: questionOf(c) })).toBeVisible();
  const places = article.getByRole('region', { name: 'Read it in the documents' });
  await expect(places.getByRole('listitem')).toHaveCount(shownPlaces(c).length);
  await expect(article.getByRole('button', { name: /^Where it is stated/ })).toHaveCount(0);
  const above = await places.boundingBox();
  const below = await article.getByRole('region', { name: 'What to do' }).boundingBox();
  expect(above!.y, 'the places come before what to do').toBeLessThan(below!.y);
});

test('a source whose quote is the fact\'s own words shows them once; a quote that says more is shown under the fact', async ({ page, request }) => {
  const c = ((await openConflicts(request)) as WithSources[]).find((x) => shownPlaces(x).length >= 2)!;
  const [same, more] = shownPlaces(c);
  const fact = async (s: Source): Promise<string> => ((await (await request.get(`/api/bids/durham/facts/${encodeURIComponent(s.fact_id)}`)).json()) as { text: string }).text;
  const sameText = await fact(same);
  const moreQuote = `${await fact(more)} The clause goes on to say more than the fact does.`;
  const edited = c.sources.map((s) => (s === same ? { ...s, text: sameText.toUpperCase() } : s === more ? { ...s, text: moreQuote } : s));
  await page.route('**/api/bids/durham/conflicts', async (route) => {
    const list = (await (await route.fetch()).json()) as WithSources[];
    await route.fulfill({ json: list.map((x) => (x.id === c.id ? { ...x, sources: edited } : x)) });
  });
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`);
  const list = page.getByRole('article', { name: c.title }).getByRole('region', { name: 'Read it in the documents' });
  const first = list.getByRole('listitem').filter({ has: page.getByRole('link', { name: sameText, exact: false }) }).first();
  await expect(first.getByRole('link')).toBeVisible(); // the fact has loaded
  await expect(first.locator('blockquote')).toHaveCount(0);
  const second = list.getByRole('listitem').filter({ hasText: 'The clause goes on to say more than the fact does.' });
  await expect(second.locator('blockquote')).toHaveText(moreQuote);
});
