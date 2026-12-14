import { type APIRequestContext, type Page, expect, test } from '@playwright/test';

// The Conflicts page is a list of conflicts with the chosen one's card beside it. The test that answers for real picks a conflict
// whose first answer changes nothing (it starts no agent run) and takes the answer back afterwards, so Durham is left as it was.

interface Option { question: boolean; changes: unknown[]; citation: unknown; label: string }
interface Conflict { id: string; title: string; status: string; options: Option[] }

const openConflicts = async (request: APIRequestContext): Promise<Conflict[]> =>
  ((await (await request.get('/api/bids/durham/conflicts')).json()) as Conflict[]).filter((x) => x.status === 'open');

const list = (page: Page) => page.getByRole('navigation', { name: 'Conflicts' });
const rowOf = (page: Page, title: string) => list(page).getByRole('button', { name: title });
const shown = (page: Page) => page.getByRole('article');

/** The conflicts in the order the list shows them (the bid's own records may repeat a title, so a row is matched by its words). */
async function inListOrder(page: Page, open: Conflict[]): Promise<Conflict[]> {
  await expect(list(page).getByRole('button').first()).toBeVisible();
  const names = await list(page).getByRole('button').allTextContents();
  return names.map((n) => open.find((c) => n.startsWith(c.title))!);
}

/** The ones whose title no other open conflict has, so a row can be found by its title alone. */
const alone = (rows: Conflict[]): Conflict[] => rows.filter((c) => rows.filter((x) => x.title === c.title).length === 1);

test('the list names every open conflict, and the first one is shown beside it', async ({ page, request }) => {
  const open = await openConflicts(request);
  await page.goto('/bids/durham/conflicts');
  const rows = await inListOrder(page, open);
  await expect(list(page).getByRole('button')).toHaveCount(open.length);
  for (const c of alone(open)) await expect(rowOf(page, c.title)).toBeVisible();
  await expect(list(page).getByRole('button').first()).toHaveAttribute('aria-current', 'true');
  await expect(shown(page)).toHaveCount(1);
  await expect(shown(page)).toHaveAttribute('aria-label', rows[0].title);
});

test('clicking a row shows that conflict and marks it as the current one', async ({ page, request }) => {
  const open = await openConflicts(request);
  await page.goto('/bids/durham/conflicts');
  const rows = await inListOrder(page, open);
  const [chosen] = alone(rows).filter((c) => c.title !== rows[0].title);
  await rowOf(page, chosen.title).click();
  await expect(shown(page)).toHaveAttribute('aria-label', chosen.title);
  await expect(shown(page)).toHaveCount(1);
  await expect(rowOf(page, chosen.title)).toHaveAttribute('aria-current', 'true');
  await expect(list(page).getByRole('button').first()).not.toHaveAttribute('aria-current', 'true');
  await expect(page).toHaveURL(/status=open/);
  await expect(page).toHaveURL(new RegExp(`id=${encodeURIComponent(chosen.id).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`));
});

test('arriving with ?id= shows that conflict, whichever place it has in the list', async ({ page, request }) => {
  const open = await openConflicts(request);
  await page.goto('/bids/durham/conflicts');
  const rows = await inListOrder(page, open);
  const last = alone(rows).pop()!;
  await page.goto(`/bids/durham/conflicts?id=${encodeURIComponent(last.id)}`);
  await expect(shown(page)).toHaveAttribute('aria-label', last.title);
  await expect(rowOf(page, last.title)).toHaveAttribute('aria-current', 'true');
  await expect(shown(page)).toHaveCount(1);
});

test.describe('answering', () => {
  let answeredId = '';
  test.afterEach(async ({ request }) => {
    if (!answeredId) return;
    const res = await request.post(`/api/bids/durham/conflicts/${encodeURIComponent(answeredId)}/reopen`);
    expect([200, 409], 'reopening the conflict').toContain(res.status());
  });

test('answering an open conflict shows the one that took its place, not the first again', async ({ page, request }) => {
  const open = await openConflicts(request);
  await page.goto('/bids/durham/conflicts');
  const rows = await inListOrder(page, open);
  // one that changes nothing when answered, is not the first or the last row, and has a title of its own
  const at = rows.findIndex((c, i) => i > 0 && i < rows.length - 1 && alone(rows).includes(c) && !c.options[0].question && !c.options[0].citation && c.options[0].changes.length === 0);
  expect(at, 'a conflict in the middle of the list that is answered without a run').toBeGreaterThan(0);
  const answered = rows[at];
  const next = rows[at + 1];
  expect(next.title, 'the first and the next differ').not.toBe(rows[0].title);
  answeredId = answered.id;
  await rowOf(page, answered.title).click();
  await shown(page).getByRole('button', { name: answered.options[0].label }).click();
  await expect(rowOf(page, answered.title)).toHaveCount(0);
  await expect(shown(page)).toHaveAttribute('aria-label', next.title);
  await expect(list(page).getByRole('button')).toHaveCount(open.length - 1);
});
});

test('a filter that keeps nothing says so and shows no conflict', async ({ page }) => {
  await page.goto('/bids/durham/conflicts?origin=raised&status=resolved');
  await expect(list(page).getByText('No conflicts match.')).toBeVisible();
  await expect(shown(page)).toHaveCount(0);
});
