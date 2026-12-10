import { type Page, expect, test } from '@playwright/test';
import { cardAction, undoValue } from './helpers';

test('every overview card is drawn the same way: a title, a menu, nothing folded; Edit opens the card as a prompt', async ({ page, request }) => {
  await request.delete('/api/bids/durham/overview/layout');
  await page.goto('/bids/durham/overview');
  await expect(page.getByRole('heading', { name: 'Overview', level: 1 })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Counts' }).getByRole('link', { name: /Open conflicts/ })).toBeVisible();

  // the cards of the default layout (the outline card is not among them), by the titles the cards API gives
  const { cards } = (await (await request.get('/api/bids/durham/cards')).json()) as { cards: { id: string; title: string }[] };
  const { columns } = (await (await request.get('/api/bids/durham/overview/layout')).json()) as { columns: string[][] };
  const drawn = columns.flat().map((id) => cards.find((c) => c.id === id)!);
  expect(drawn.map((c) => c.title)).toContain('Key dates');
  for (const c of drawn) {
    const card = page.getByRole('region', { name: c.title, exact: true });
    await expect(card.getByRole('heading', { name: c.title, level: 2 })).toBeVisible();
    await expect(card.getByRole('button', { name: `Actions for ${c.title}` })).toBeVisible();
    await expect(card.getByRole('button', { expanded: false, name: c.title, exact: true })).toHaveCount(0); // no card is folded away
  }

  // a system card's Edit shows its prompt, and its title cannot be changed
  await cardAction(page, 'Key dates', 'Edit');
  const dialog = page.getByRole('dialog', { name: /Edit/ });
  await expect(dialog.getByRole('textbox', { name: 'Title' })).toHaveValue('Key dates');
  await expect(dialog.getByRole('textbox', { name: 'Title' })).toHaveAttribute('readonly', '');
  await expect(dialog.getByRole('textbox', { name: 'Prompt' })).toHaveValue(/every dated event/);
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  await expect(dialog).toHaveCount(0);
});

/** The cards of one column of the editor, in order. */
const lane = (page: Page, name: string) => page.getByRole('list', { name }).getByRole('listitem');
/** Each card's text starts with its title. */
const titled = (titles: string[]) => titles.map((t) => new RegExp(`^${t}`));

test('the overview layout is two columns edited per bid: moved by keys, hidden and shown, cancelled, saved and reset', async ({ page, request }) => {
  await request.delete('/api/bids/durham/overview/layout');
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Customize' }).click();
  await expect(page.getByRole('heading', { name: 'Customize the Overview', level: 1 })).toBeVisible();
  const left = lane(page, 'Left column');
  const right = lane(page, 'Right column');
  await expect(left).toHaveText(titled(['Key dates', 'Go/no-go gates', 'Buyer information', 'Scoring criteria']));

  // the arrow keys move the focused card: down its column, then across to the other
  const gates = page.getByRole('listitem', { name: 'Go/no-go gates' });
  await gates.focus();
  await page.keyboard.press('ArrowUp');
  await expect(left).toHaveText(titled(['Go/no-go gates', 'Key dates', 'Buyer information', 'Scoring criteria']));
  await page.keyboard.press('ArrowRight');
  await expect(right).toHaveText(titled(['Go/no-go gates', 'Submission instructions', 'Requirements', 'Contract terms and risks', 'Clarifications']));
  await expect(left).toHaveText(titled(['Key dates', 'Buyer information', 'Scoring criteria']));
  await expect(gates).toBeFocused();

  // a card hidden here goes to the Hidden row; Cancel keeps nothing
  await page.getByRole('button', { name: 'Hide Contract terms and risks' }).click();
  await expect(page.getByRole('region', { name: 'Hidden cards' }).getByRole('button', { name: 'Show Contract terms and risks' })).toBeVisible();
  await page.getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByRole('region', { name: 'Contract terms and risks' })).toBeVisible();
  expect((await (await request.get('/api/bids/durham/overview/layout')).json()).saved).toBe(false);

  // the same changes with Done are saved for the bid
  await page.getByRole('button', { name: 'Customize' }).click();
  await page.getByRole('listitem', { name: 'Go/no-go gates' }).focus();
  await page.keyboard.press('ArrowRight');
  await page.getByRole('button', { name: 'Hide Contract terms and risks' }).click();
  await page.getByRole('button', { name: 'Done' }).click();
  await expect(page.getByRole('region', { name: 'Submission instructions' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Contract terms and risks' })).toHaveCount(0);
  // the page shows the layout at once and saves it behind: wait for the save
  await expect.poll(async () => (await (await request.get('/api/bids/durham/overview/layout')).json()).hidden).toEqual(['contract']);
  expect((await (await request.get('/api/bids/durham/overview/layout')).json()).columns[1]).toContain('gates');

  // after a reload it is still hidden; shown again, it goes to the foot of the shorter column
  await page.reload();
  await expect(page.getByRole('region', { name: 'Submission instructions' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Contract terms and risks' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Customize' }).click();
  await page.getByRole('button', { name: 'Show Contract terms and risks' }).click();
  await expect(left).toHaveText(titled(['Key dates', 'Buyer information', 'Scoring criteria', 'Contract terms and risks']));
  await page.getByRole('button', { name: 'Reset to default' }).click();
  await expect(page.getByRole('region', { name: 'Contract terms and risks' })).toBeVisible();
  await expect.poll(async () => (await (await request.get('/api/bids/durham/overview/layout')).json()).saved).toBe(false);
});

test('a card is hidden from its own menu, without opening Customize', async ({ page, request }) => {
  await request.delete('/api/bids/durham/overview/layout');
  await page.goto('/bids/durham/overview');
  await cardAction(page, 'Clarifications', 'Hide from the Overview');
  await expect(page.getByRole('region', { name: 'Submission instructions' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Clarifications' })).toHaveCount(0);
  await expect.poll(async () => (await (await request.get('/api/bids/durham/overview/layout')).json()).hidden).toEqual(['questions']);
  expect((await request.delete('/api/bids/durham/overview/layout')).ok()).toBeTruthy();
});

test('a value is set with a reason, and it shows as set by you', async ({ page, request }) => {
  await undoValue(request, 'durham', 'meter-to-cash-module.users');  // a run that stopped halfway may have left it set
  await page.goto('/bids/durham/values');
  await expect(page.getByRole('heading', { name: 'Values', level: 1 })).toBeVisible();
  await page.getByRole('searchbox', { name: 'Search the values' }).fill('meter-to-cash');
  const row = page.getByRole('row', { name: /Meter to cash module: Users/ });
  await row.getByRole('button', { name: /Set value of/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox', { name: 'Value' }).fill('55');
  await dialog.getByRole('textbox', { name: /Why/ }).fill('Confirmed by the buyer');
  await dialog.getByRole('button', { name: 'Set value' }).click();
  await expect(row).toContainText('55');
  await expect(row).toContainText('Set by you');
  await expect(row).toContainText('Confirmed by the buyer');

  await undoValue(request, 'durham', 'meter-to-cash-module.users');  // Durham keeps the value it had
});

test('a conflict is answered with an option, shown as resolved, and reopened', async ({ page, request }) => {
  type Conflict = { id: string; title: string; status: string; options: { label: string; effect: string; question: boolean; citation: unknown; changes: unknown[] }[] };
  const conflicts = (await (await request.get('/api/bids/durham/conflicts')).json()) as Conflict[];
  // an open conflict whose first option keeps both facts as they are, so answering it starts no run and leaves the facts alone
  const c = conflicts.find((x) => x.status === 'open' && !x.options[0].question && !x.options[0].citation && x.options[0].changes.length === 0)!;
  const { title } = c;
  const [keep] = c.options;
  await page.goto('/bids/durham/conflicts');
  await expect(page.getByRole('heading', { name: 'Conflicts', level: 1 })).toBeVisible();
  const card = page.getByRole('article', { name: title });
  // the server's words for what the option changes
  const option = card.getByRole('list', { name: 'Answers' }).getByRole('listitem').filter({ has: page.getByRole('switch', { name: keep.label }) });
  await expect(option).toContainText(keep.effect);
  await card.getByRole('switch', { name: keep.label }).check();
  await card.getByRole('button', { name: 'Answer' }).click();
  await expect(page.getByRole('heading', { name: title })).toHaveCount(0); // it left the open list

  await page.getByRole('button', { name: /Status/ }).click();
  await page.getByRole('option', { name: 'Resolved' }).click();
  const resolved = page.getByRole('article').filter({ has: page.getByRole('heading', { name: title }) });
  await expect(resolved).toContainText(`Resolved: ${keep.label}`);
  await resolved.getByRole('button', { name: 'Reopen' }).click();
  await expect(page.getByRole('heading', { name: title })).toHaveCount(0);
});

test('a change shows in the feed and is undone', async ({ page, request }) => {
  const facts = await (await request.get('/api/bids/durham/facts?limit=1')).json();
  const first = facts.items[0].facts[0];
  const note = `checked in the smoke test at ${Date.now()}`;  // its own note: a run before this one may have edited the same fact
  await request.patch(`/api/bids/durham/facts/${first.fact_id}`, { data: { note, reason: 'smoke' } });
  await page.goto('/bids/durham/changes');
  const item = page.getByRole('listitem', { name: new RegExp(`Edited a fact ${first.fact_id}`) }).filter({ hasText: note });
  await expect(item).toContainText(note);
  await expect(item).not.toContainText('Undone by');
  await item.getByRole('button', { name: /Undo change/ }).click();
  await expect(item).toContainText(/Undone by you · \d+ \w+, \d\d:\d\d/);
  await expect(item.getByRole('button', { name: /Undo change/ })).toHaveCount(0);
});

test('a value set by hand says which value it replaced', async ({ page, request }) => {
  const { values } = (await (await request.get('/api/bids/durham/values')).json()) as { values: { key: string; value: string; thing: string; attribute: string }[] };
  const v = values.find((x) => x.value)!;
  const now = `${Date.now()} users`;  // its own: an earlier run set and undid a value on the same key
  expect((await request.put(`/api/bids/durham/values/${encodeURIComponent(v.key)}`, { data: { value: now, reason: 'smoke' } })).ok()).toBeTruthy();
  await page.goto('/bids/durham/changes');
  const item = page.getByRole('listitem', { name: /^Set a value/ }).filter({ has: page.getByRole('insertion').filter({ hasText: now }) });
  await expect(item).toContainText(`${v.thing}: ${v.attribute}`);
  await expect(item.getByRole('deletion')).toHaveText(v.value);  // the value it replaced, struck out
  await expect(item.getByRole('insertion')).toHaveText(now);
  await item.getByRole('button', { name: /Undo change/ }).click();  // Durham keeps the value it had
  await expect(item).toContainText('Undone by you');
});

test('a choice on a conflict says what it changed', async ({ page, request }) => {
  type Conflict = { id: string; title: string; status: string; options: { changes: unknown[] }[] };
  type Row = { op: string; conflict_id: string | null; undone: boolean };
  const conflicts = (await (await request.get('/api/bids/durham/conflicts')).json()) as Conflict[];
  const c = conflicts.find((x) => x.status === 'open' && x.options.some((o) => o.changes.length))!;
  const option = c.options.findIndex((o) => o.changes.length);
  const undoneBefore = ((await (await request.get('/api/bids/durham/changes')).json()) as Row[])
    .filter((r) => r.op === 'resolve' && r.conflict_id === c.id && r.undone).length;  // earlier runs chose it too
  expect((await request.post(`/api/bids/durham/conflicts/${encodeURIComponent(c.id)}/answer`, { data: { options: [option] } })).ok()).toBeTruthy();

  await page.goto('/bids/durham/changes');
  const choices = page.getByRole('listitem', { name: /^Resolved a conflict/ }).filter({ hasText: c.title });
  const standing = choices.filter({ has: page.getByRole('button', { name: /Undo change/ }) });
  await expect(standing.getByRole('region', { name: 'What it changed' })).toContainText(/Marked “.+” as replaced|Deleted “.+”|Edited “.+”/);
  // the edit the choice made is listed under it, not as a row of its own (its reason is the conflict's title)
  await expect(page.getByRole('listitem', { name: /^Edited a fact|^Deleted a fact/ }).filter({ hasText: c.title })).toHaveCount(0);
  await standing.getByRole('button', { name: /Undo change/ }).click();  // the conflict is open again, its changes taken back
  await expect(choices.filter({ hasText: 'Undone by you' })).toHaveCount(undoneBefore + 1);
  await expect(standing).toHaveCount(0);
});

test('an added fact shows its category and the page it cites, and is undone', async ({ page, request }) => {
  const mark = 'Added in the smoke test at';
  const before = (await (await request.get('/api/bids/durham/changes')).json()) as { id: string; op: string; undone: boolean; fields: { text?: string } }[];
  for (const c of before.filter((x) => x.op === 'add' && !x.undone && x.fields.text?.startsWith(mark))) {  // a failed run's fact
    expect((await request.post(`/api/bids/durham/changes/${c.id}/undo`)).ok()).toBeTruthy();
  }
  const facts = await (await request.get('/api/bids/durham/facts?limit=1')).json();
  const cite = facts.items[0].facts[0].citations[0];
  const text = `${mark} ${Date.now()}`;
  const res = await request.post('/api/bids/durham/facts', { data: { category: 'D', text, citation_ids: [`d${cite.doc_no}:${cite.id}`] } });
  expect(res.ok(), await res.text()).toBeTruthy();
  const added = await res.json();

  await page.goto('/bids/durham/changes');
  const item = page.getByRole('listitem', { name: new RegExp(`Added a fact ${added.fact_id}`) });
  await expect(item).toContainText(text);
  await expect(item.getByText('Date', { exact: true })).toBeVisible();
  await expect(item.getByText(`Page ${cite.page_label || cite.page}`, { exact: true })).toBeVisible();
  await item.getByRole('button', { name: /Undo change/ }).click();  // Durham is left as it was
  await expect(item).toContainText('Undone by you');
});

test('the developer page has the run report, the costs and the chat log', async ({ page, request }) => {
  expect((await request.delete('/api/bids/durham/chat/sessions')).ok(), 'deleting the chat sessions').toBeTruthy();  // earlier tests used the chat
  await page.goto('/bids/durham/dev');
  await expect(page.getByRole('heading', { name: 'Developer', level: 1 })).toBeVisible();
  await expect(page.getByRole('grid', { name: 'Run report' })).toContainText('RFP');
  await page.getByRole('tab', { name: 'Costs' }).click();
  await expect(page).toHaveURL(/tab=costs/);
  await expect(page.getByRole('tabpanel', { name: 'Costs' })).toContainText('writing the cards');
  await expect(page.getByRole('grid', { name: 'Cards' })).toBeVisible();
  await page.getByRole('tab', { name: 'Chat log' }).click();
  await expect(page.getByRole('tabpanel', { name: 'Chat log' })).toContainText('The chat has not been used yet.');
});
