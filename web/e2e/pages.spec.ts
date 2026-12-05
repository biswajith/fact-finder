import { type Page, expect, test } from '@playwright/test';
import { cardAction, undoValue } from './helpers';

test('every overview card is drawn the same way: rows, a menu, one footer link, and nothing folded', async ({ page, request }) => {
  await request.delete('/api/bids/durham/overview/layout');
  await page.goto('/bids/durham/overview');
  await expect(page.getByRole('heading', { name: 'Overview', level: 1 })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Counts' }).getByRole('link', { name: /Open conflicts/ })).toBeVisible();

  const sections: { key: string; title: string; rows: { row: string }[] }[] = (await (await request.get('/api/bids/durham/summaries')).json()).sections;
  for (const s of sections) {
    const card = page.getByRole('region', { name: s.title });
    await expect(card.getByRole('heading', { name: s.title, level: 2 })).toBeVisible();
    await expect(card.getByRole('button', { name: `Actions for ${s.title}` })).toBeVisible();
    await expect(card.getByRole('link', { name: 'Show the facts' })).toBeVisible();
    await expect(card.getByRole('button', { expanded: false, name: s.title, exact: true })).toHaveCount(0); // no card is folded away
  }

  // Key dates is a timeline, one stop for each row with a day
  const dates = page.getByRole('region', { name: 'Key dates' });
  const rows = sections.find((x) => x.key === 'dates')!.rows;
  await expect(dates.getByRole('listitem')).toHaveCount(rows.filter((r) => /^\d{4}-\d{2}-\d{2}$/.test(r.row)).length);

  // a long card shows four rows, then the rest on request
  const contract = page.getByRole('region', { name: 'Contract terms and risks' });
  const contractRows = sections.find((x) => x.key === 'contract')!.rows.length;
  await expect(contract.getByRole('term')).toHaveCount(4);
  await contract.getByRole('button', { name: `Show ${contractRows - 4} more rows` }).click();
  await expect(contract.getByRole('term')).toHaveCount(contractRows);
  await expect(contract.getByRole('button', { name: 'Show fewer' })).toHaveAttribute('aria-expanded', 'true');

  // a table the rows cite is a link under the card that opens it whole
  const scoring = page.getByRole('region', { name: 'Scoring criteria' });
  await scoring.getByRole('group', { name: 'From the documents' }).getByRole('button', { name: 'RFP p. 15 table' }).click();
  const shown = page.getByRole('dialog', { name: 'RFP p. 15 table' });
  await expect(shown.getByRole('table')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(shown).toHaveCount(0);

  // the card's one link goes to the facts of its categories
  await page.getByRole('region', { name: 'Submission instructions' }).getByRole('link', { name: 'Show the facts' }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/facts\?cats=/);
  await expect(page.getByRole('button', { name: 'Submission delivery' })).toHaveAttribute('aria-pressed', 'true');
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

test('the overview filter changes the view in the URL and the counts', async ({ page }) => {
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: /Which facts/ }).click();
  await page.getByRole('option', { name: 'Bid facts' }).click();
  await expect(page).toHaveURL(/view=Bid/);
  await expect(page.getByRole('link', { name: /Risks/ })).toHaveAttribute('href', /flag=risk&view=Bid/);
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

test('a conflict is resolved with an option, shown as resolved, and reopened', async ({ page, request }) => {
  type Conflict = { id: string; title: string; status: string; options: { effect: string; question: boolean; changes: unknown[] }[] };
  const conflicts = (await (await request.get('/api/bids/durham/conflicts')).json()) as Conflict[];
  // an open conflict with one plain option that changes no fact, so choosing it leaves the facts alone
  const c = conflicts.find((x) => x.status === 'open' && x.options.length === 1 && !x.options[0].question && x.options[0].changes.length === 0)!;
  const title = c.title;
  await page.goto('/bids/durham/conflicts');
  await expect(page.getByRole('heading', { name: 'Conflicts', level: 1 })).toBeVisible();
  const card = page.getByRole('article', { name: title });
  // the server's words for what the option changes
  await expect(card.getByText(c.options[0].effect)).toBeVisible();
  await card.getByRole('button', { name: 'Choose' }).click();
  await expect(page.getByRole('heading', { name: title })).toHaveCount(0); // it left the open list

  await page.getByRole('button', { name: /Status/ }).click();
  await page.getByRole('option', { name: 'Resolved' }).click();
  const resolved = page.getByRole('article').filter({ has: page.getByRole('heading', { name: title }) });
  await expect(resolved).toContainText('Resolved:');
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
  await item.getByRole('button', { name: /Undo change/ }).click();
  await expect(item).toContainText('Undone');
  await expect(item.getByRole('button', { name: /Undo change/ })).toHaveCount(0);
});

test('an undone change says who undid it and when', async ({ page, request }) => {
  const facts = await (await request.get('/api/bids/durham/facts?limit=1')).json();
  const first = facts.items[0].facts[0];
  const note = `undone in the smoke test at ${Date.now()}`;  // its own note: a run before this one may have edited the same fact
  expect((await request.patch(`/api/bids/durham/facts/${first.fact_id}`, { data: { note, reason: 'undo who' } })).ok()).toBeTruthy();
  await page.goto('/bids/durham/changes');
  const item = page.getByRole('listitem', { name: new RegExp(`Edited a fact ${first.fact_id}`) }).filter({ hasText: note });
  await expect(item).not.toContainText('Undone by');
  await item.getByRole('button', { name: /Undo change/ }).click();
  await expect(item).toContainText(/Undone by you · \d+ \w+, \d\d:\d\d/);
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
  expect((await request.post(`/api/bids/durham/conflicts/${encodeURIComponent(c.id)}/resolve`, { data: { option } })).ok()).toBeTruthy();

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
  await expect(page.getByText('writing the summaries')).toBeVisible();
  await page.getByRole('tab', { name: 'Chat log' }).click();
  await expect(page.getByText('The chat has not been used yet.')).toBeVisible();
});

test('the nav counts the open conflicts, the values and the changes', async ({ page }) => {
  await page.goto('/bids/durham/overview');
  const nav = page.getByRole('navigation', { name: 'This bid' });
  for (const name of ['Conflicts', 'Values', 'Changes']) await expect(nav.getByRole('link', { name: new RegExp(`^${name}`) })).toContainText(/\d+/);
});

test('a summary row shows the bid team changes it rests on as links to the value and the conflict', async ({ page }) => {
  await page.route('**/api/bids/durham/summaries', async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    const dates = body.sections.find((x: { key: string }) => x.key === 'dates');
    const contract = body.sections.find((x: { key: string }) => x.key === 'contract');
    const row = { text: 'x', page: '1', fact_ids: [], checked: true };
    dates.rows = [{ ...row, row: '2027-01-02', text: 'Award', changes: [{ kind: 'value', ref: 'award.date', label: 'Award date: 2027-01-08 → 2027-01-02' }] }];
    contract.rows = [{ ...row, row: 'Go live', text: 'March', changes: [{ kind: 'conflict', ref: 'd:ca280fab8e', label: 'Go live date: chose 2027-03-31' }] }];
    await route.fulfill({ response: res, json: body });
  });
  await page.goto('/bids/durham/overview');
  const value = page.getByRole('region', { name: 'Key dates' }).getByRole('link', { name: 'Changed by the bid team: Award date: 2027-01-08 → 2027-01-02' });
  await expect(value).toHaveAttribute('href', '/bids/durham/values?q=award.date');
  const conflict = page.getByRole('region', { name: 'Contract terms and risks' }).getByRole('link', { name: 'Changed by the bid team: Go live date: chose 2027-03-31' });
  await expect(conflict).toHaveAttribute('href', '/bids/durham/conflicts?id=d%3Aca280fab8e');
  await conflict.click();
  await expect(page).toHaveURL(/\/bids\/durham\/conflicts\?id=d%3Aca280fab8e/);
});
