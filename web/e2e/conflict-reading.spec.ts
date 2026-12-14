import { type APIRequestContext, type Page, expect, test } from '@playwright/test';

// A conflict helps the bid manager to read the places in the documents, to close it in plain terms, or to send it to the buyer as a
// question. The tests that close or ask answer for real (none starts an agent run) and take the answer back afterwards, so Durham is
// left as it was.

interface Source { doc_label: string; section: string; page: string; fact_id: string; text: string }
interface Option { label: string; question: boolean }
interface Conflict {
  id: string; kind: string; title: string; status: string; fact_ids: string[]; options: Option[]; sources: Source[]; asked?: { text: string } | null
}

/** The places a card shows: each fact once, without the one that only restates the title (the rule of lib/conflictsView readPlaces). */
const plainWords = (t: string): string => t.toLowerCase().replace(/\s+/g, '').replace(/[.,;:!?]+$/, '');
const shownPlaces = <S extends { fact_id: string; text?: string }>(c: { title: string; sources: S[] }): S[] =>
  c.sources.filter((s, i) => plainWords(s.text ?? '') !== plainWords(c.title) && c.sources.findIndex((x) => x.fact_id === s.fact_id) === i);

const hasPage = (s: Source): boolean => s.page !== '' && s.page !== '0';

const openConflicts = async (request: APIRequestContext): Promise<Conflict[]> =>
  ((await (await request.get('/api/bids/durham/conflicts')).json()) as Conflict[]).filter((x) => x.status === 'open');

/** The conflict a test works on; the afterEach takes back whatever the test did to it. */
let target = '';
test.afterEach(async ({ request }) => {
  if (!target) return;
  const res = await request.post(`/api/bids/durham/conflicts/${encodeURIComponent(target)}/reopen`);
  expect([200, 409], 'reopening the conflict').toContain(res.status());
  target = '';
});

/** The first open conflict that has a source with a page and a section, and one more place (so a question names several). */
async function withPlaces(request: APIRequestContext): Promise<Conflict> {
  const c = (await openConflicts(request)).find((x) => x.sources.filter((s) => hasPage(s) && s.section).length >= 3 && x.options.some((o) => o.question))!;
  target = c.id;
  return c;
}

const cardOf = (page: Page, c: Conflict) => page.getByRole('article', { name: c.title });
const openCard = async (page: Page, c: Conflict) => { await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`); return cardOf(page, c); };
const places = (page: Page, c: Conflict) => cardOf(page, c).getByRole('region', { name: 'Read it in the documents' });

test('every place the conflict is stated is open on the card, with its document, section and page', async ({ page, request }) => {
  const c = await withPlaces(request);
  await openCard(page, c);
  const rows = places(page, c).getByRole('listitem');
  await expect(rows).toHaveCount(shownPlaces(c).length);
  await expect(rows.filter({ hasText: c.title }), 'the title is not repeated as a place').toHaveCount(0);
  for (const s of shownPlaces(c).filter((x) => hasPage(x) && x.section).slice(0, 3)) {
    await expect(rows.filter({ hasText: `${s.doc_label} · ${s.section} · page ${s.page}` }).first()).toBeVisible();
  }
});

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64');

test('"Show page" shows the page image right under that place, and only a place with a page and a PDF has the button', async ({ page, request }) => {
  const c = (await openConflicts(request)).find((x) => x.sources.some(hasPage) && x.sources.some((s) => !hasPage(s)))!;
  // The test documents have no PDF: say they do, and answer the page images with a small picture.
  await page.route(/\/api\/bids\/durham\/facts\?limit=1$/, async (route) => {
    const list = (await (await route.fetch()).json()) as { documents: { has_pdf: boolean }[] };
    await route.fulfill({ json: { ...list, documents: list.documents.map((d) => ({ ...d, has_pdf: true })) } });
  });
  await page.route('**/api/bids/durham/documents/*/pages/*.png*', (route) => route.fulfill({ contentType: 'image/png', body: PNG }));
  await openCard(page, c);
  const buttons = places(page, c).getByRole('button', { name: 'Show page' });
  await expect(buttons).toHaveCount(c.sources.filter(hasPage).length); // a call has no page
  const row = places(page, c).getByRole('listitem').filter({ has: page.getByRole('button', { name: 'Show page' }) }).first();
  const toggle = row.getByRole('button', { name: 'Show page' });
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(row.getByRole('img', { name: /with the cited text marked/ })).toBeVisible();
  await toggle.click();
  await expect(row.getByRole('img')).toHaveCount(0);
});

test('"Not a real conflict" closes it with the reason, which the settled line shows, and Reopen brings it back', async ({ page, request }) => {
  const c = (await openConflicts(request))[0];
  target = c.id;
  const reason = 'Both pages name the same form';
  const card = await openCard(page, c);
  await card.getByRole('button', { name: 'Not a real conflict' }).click();
  await card.getByRole('textbox', { name: 'Why it is not a conflict (optional)' }).fill(reason);
  await card.getByRole('button', { name: 'Close it' }).click();
  await expect(cardOf(page, c)).toHaveCount(0); // it left the open list

  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=resolved`);
  const closed = cardOf(page, c);
  await expect(closed).toContainText(`Not a real conflict: ${reason}`);
  await expect(closed).not.toContainText('Settled');
  await closed.getByRole('button', { name: 'Reopen' }).click();
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}&status=open`);
  await expect(cardOf(page, c).getByRole('region', { name: 'What to do' })).toBeVisible();
  await expect(cardOf(page, c)).not.toContainText('Not a real conflict:');
});

const csvLink = (page: Page) => page.getByRole('link', { name: 'Download the buyer questions as CSV' });
const count = (n: number) => `Questions for the buyer (${n})`;

test('"Ask the buyer" drafts a question naming the pages; sending the edited one shows it, counts it and puts it in the export; "Take it back" removes it', async ({ page, request }) => {
  const c = await withPlaces(request);
  const before = (await openConflicts(request)).filter((x) => x.asked).length;
  const card = await openCard(page, c);
  await expect(page.getByText(count(before))).toBeVisible();

  await card.getByRole('button', { name: 'Ask the buyer' }).click();
  const draft = card.getByRole('textbox', { name: 'Question for the buyer' });
  await expect(draft).toHaveValue(/Please confirm which is correct\.$/);
  for (const s of c.sources.filter((x) => hasPage(x) && x.section).slice(0, 3)) await expect(draft).toHaveValue(new RegExp(`${s.section.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}, page ${s.page}`));
  const question = `Which of the pages is correct for this bid? ${Date.now()}`;
  await draft.fill(question);
  await card.getByRole('button', { name: 'Add to buyer questions' }).click();

  await expect(cardOf(page, c).getByText(`Asked the buyer: ${question}`)).toBeVisible();
  await expect(cardOf(page, c).getByText('Asked the buyer', { exact: true })).toBeVisible(); // the chip
  await expect(cardOf(page, c).getByRole('region', { name: 'What to do' }).getByRole('button', { name: 'Ask the buyer' })).toHaveCount(0);
  await expect(page.getByText(count(before + 1))).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Conflicts' }).getByRole('button', { name: c.title })).toContainText('asked the buyer');

  const href = (await csvLink(page).getAttribute('href'))!;
  const file = await request.get(href);
  expect(file.ok(), 'the CSV downloads').toBeTruthy();
  expect((await file.text()).split('\n').filter((l) => l.includes(question))).toHaveLength(1);
  const word = await request.get((await page.getByRole('link', { name: 'Download the buyer questions as Word' }).getAttribute('href'))!);
  expect(word.ok(), 'the Word file downloads').toBeTruthy();

  await cardOf(page, c).getByRole('button', { name: 'Take it back' }).click();
  await expect(cardOf(page, c).getByText('Asked the buyer:')).toHaveCount(0);
  await expect(cardOf(page, c).getByRole('region', { name: 'What to do' }).getByRole('button', { name: 'Ask the buyer' })).toBeVisible();
  await expect(page.getByText(count(before))).toBeVisible();
  expect(await (await request.get(href)).text()).not.toContain(question);
});

// A contradiction inside one document can carry its sides: each side's words and the places that state it. The stored Durham contradictions were
// read before sides existed, so the list is answered with sides added to one of them (its places are that contradiction's own).

const escaped = (t: string): string => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

interface Cite { id: string; doc_no: number; page: number; page_label: string; section: string; text: string }

/** The first open contradiction whose own fact cites three places that have a page (what the stubbed sides are made of). */
async function citingThreePages(request: APIRequestContext): Promise<{ real: Conflict; cites: Cite[] }> {
  for (const real of (await openConflicts(request)).filter((x) => x.kind === 'source' && x.options.some((o) => o.question))) {
    const fact = (await (await request.get(`/api/bids/durham/facts/${real.fact_ids[0]}`)).json()) as { citations: Cite[] };
    const cites = fact.citations.filter((x) => x.page);
    if (cites.length >= 3) return { real, cites };
  }
  throw new Error('no open contradiction cites three places with a page');
}

test('a contradiction with sides shows its places under the words of each side, offers the sides as answers and drafts the question from them', async ({ page, request }) => {
  const { real, cites } = await citingThreePages(request);
  const place = (x: Cite) => ({ doc_label: real.sources[0].doc_label, section: x.section, page: x.page_label, text: x.text, unit_id: x.id });
  const one = { text: 'The first position stated', places: [place(cites[0]), place(cites[1])] };
  const two = { text: 'The second position stated', places: [place(cites[2])] };
  const side = (text: string) => ({ label: text, text, changes: [], citation: null, question: false, effect: 'Closes the conflict. Both facts stay as they are.' });
  const asking = real.options.find((o) => o.question)!;
  const stubbed = { ...real, sides: [one, two], options: [side(one.text), side(two.text), asking], exclusive: [2], clashes: [
    { a: 0, b: 1, why: 'source', reason: 'Only one of these facts can be right.' }, { a: 0, b: 2, why: 'ask', reason: 'Asking the buyer stands alone.' },
    { a: 1, b: 2, why: 'ask', reason: 'Asking the buyer stands alone.' }] };
  await page.route(/\/api\/bids\/durham\/conflicts$/, async (route) => {
    const list = (await (await route.fetch()).json()) as Conflict[];
    await route.fulfill({ json: list.map((x) => (x.id === real.id ? stubbed : x)) });
  });
  await page.route(/\/api\/bids\/durham\/facts\?limit=1$/, async (route) => {
    const list = (await (await route.fetch()).json()) as { documents: { has_pdf: boolean }[] };
    await route.fulfill({ json: { ...list, documents: list.documents.map((d) => ({ ...d, has_pdf: true })) } });
  });
  await page.route('**/api/bids/durham/documents/*/pages/*.png*', (route) => route.fulfill({ contentType: 'image/png', body: PNG }));

  const card = await openCard(page, real);
  const first = places(page, real).getByRole('group', { name: one.text });
  const second = places(page, real).getByRole('group', { name: two.text });
  await expect(first.getByRole('listitem')).toHaveCount(2);
  await expect(second.getByRole('listitem')).toHaveCount(1);
  await expect(places(page, real).getByRole('listitem'), 'no place is listed outside a side').toHaveCount(3);
  for (const [group, s] of [[first, cites[0]], [first, cites[1]], [second, cites[2]]] as const) {
    await expect(group.getByRole('listitem').filter({ hasText: `${real.sources[0].doc_label} · ${s.section} · page ${s.page_label}` })).toContainText(s.text);
  }
  const row = second.getByRole('listitem');
  await row.getByRole('button', { name: 'Show page' }).click();
  await expect(row.getByRole('img', { name: /with the cited text marked/ })).toBeVisible();

  const todo = card.getByRole('region', { name: 'What to do' });
  await expect(todo.getByRole('button', { name: one.text })).toBeVisible();
  await expect(todo.getByRole('button', { name: two.text })).toBeVisible();
  await expect(todo.getByRole('button', { name: 'Ask the buyer' })).toBeVisible();

  await todo.getByRole('button', { name: 'Ask the buyer' }).click();
  const draft = todo.getByRole('textbox', { name: 'Question for the buyer' });
  await expect(draft).toHaveValue(new RegExp(` say ${one.text}; .* says ${two.text}\\. Please confirm which is correct\\.$`));
  await expect(draft).toHaveValue(new RegExp(`${escaped(cites[2].section)} \\(page ${cites[2].page_label}\\) says`));
});
