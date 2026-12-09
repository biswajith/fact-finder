import { createServer, type Server, type ServerResponse } from 'node:http';
import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { resetChat } from './helpers';

type Json = Record<string, unknown>;

// The outline page while the outline is made or changed: the build events of the chat turn fold into the same two panes, the parts going
// from waiting to ready in the nav, and each fix told. The chat's reply is a stream the test holds open and writes to as it goes (a small
// server of the test's own, so Playwright's `route.fulfill`, which sends a body whole, is not enough): the page's chat POST is sent
// there, the history and every other request go to the app. The outlines live in the bid `outlined` (e2e/server.py).

const BID = 'outlined';
const PAGE = `/bids/${BID}/outline`;
const AT = '2027-03-03T12:00:00Z';

async function makeOutline(request: APIRequestContext, made: 'fresh' | 'none'): Promise<void> {
  const res = await request.post(`/api/test/outline-page?made=${made}`);
  expect(res.ok(), `making the bid ${BID} with a ${made} outline`).toBeTruthy();
  await resetChat(request, BID);
}

/** A chat reply held open: what is sent is written to the page's stream (kept until the page asks for it). */
interface Held { url: string; send: (event: Json) => void; end: () => void }

const servers: Server[] = [];
test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: 'ignoreErrors' });
  await Promise.all(servers.splice(0).map((s) => new Promise<void>((done) => { s.closeAllConnections(); s.close(() => done()); })));
});

async function held(): Promise<Held> {
  const queue: string[] = [];
  let out: ServerResponse | null = null;
  let ended = false;
  const cors = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*' };
  const server = createServer((req, res) => {
    if (req.method === 'OPTIONS') { res.writeHead(204, cors).end(); return; }
    res.writeHead(200, { ...cors, 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' });
    out = res;
    queue.splice(0).forEach((c) => res.write(c));
    if (ended) res.end();
  });
  servers.push(server);
  await new Promise<void>((ready) => server.listen(0, '127.0.0.1', ready));
  const address = server.address();
  const port = typeof address === 'object' && address ? address.port : 0;
  return {
    url: `http://127.0.0.1:${port}/chat`,
    send: (event) => { const chunk = `data: ${JSON.stringify(event)}\n\n`; if (out) out.write(chunk); else queue.push(chunk); },
    end: () => { ended = true; out?.end(); },
  };
}

/** The bid's chat: each message sent goes to the held stream; the history is empty. */
async function holdChat(page: Page, run: Held, sent: Json[] = []): Promise<void> {
  await page.route(`**/api/bids/${BID}/chat`, (route) => {
    if (route.request().method() !== 'POST') return route.fulfill({ json: [] });
    sent.push(route.request().postDataJSON() as Json);
    return route.continue({ url: run.url });
  });
}

const progress = (text: string): Json => ({ type: 'progress', name: 'outline', text });
const build = (event: Json): Json => ({ type: 'outline_build', name: 'outline', event });
const step = (k: number, name: string): Json => progress(`Step ${k} of 6: ${name}`);
const STEPS = ['Reading what the buyer asks for', 'Finding the parts of the response', 'Placing each requirement in a part', 'Checking the outline and putting it right',
  'Writing what goes in each part', 'Putting the outline together'];
const PARTS = [
  { key: 'S1', title: '1 Technical approach', group: 'Volume 1 Technical', added: false, purpose: 'Shows how the berths and gates are run' },
  { key: 'S2', title: 'Form B Pricing', group: 'Volume 2 Commercial', added: false, purpose: 'Prices every line of the service' },
  { key: 'S3', title: 'Case studies', group: '', added: true, purpose: '' },
];
const placed = (label: string, text: string, main: string, also: string[] = [], list = 'requirement'): Json => ({ label, text, list, main, also, where: main ? 'part' : 'not_placed' });
const finding = (state: string, did: string[], parts = ['S1'], id = 'F1', text = 'R2 asks for prices but is answered in 1 Technical approach'): Json =>
  ({ kind: 'finding', id, text, state, did, parts });
const written = (part: string, headline: string): Json => ({
  kind: 'written', part,
  plan: { what_it_is: 'What the part is', must_show: [{ headline, text: `${headline} in full`, labels: ['R1'] }], risks: [], split: { decision: 'no split', reason: 'one topic', at_part_level: [], subsections: [] } },
});
const done = (text: string): Json => ({ type: 'done', message: { id: 'm_a1', role: 'assistant', at: AT, text } });

const nav = (page: Page) => page.getByRole('navigation', { name: 'Outline' });
const pane = (page: Page) => page.getByRole('region', { name: 'Content' });

/** The stored outline's page with the record of the check's findings, as the outline tool stores them as it ends. */
async function withRepair(page: Page, findings: Json[]): Promise<void> {
  await page.route(`**/api/bids/${BID}/outline`, async (route) => {
    const res = await route.fetch();
    const body = (await res.json()) as Json;
    return route.fulfill({ response: res, json: { ...body, repair: { findings, moved_items: 1, parts_before: 3, parts_after: 3 } } });
  });
}

const FIXED = { id: 'F1', text: 'R2 asks for prices but is answered in 1 Technical approach', state: 'fixed', did: ['Moved R2 to Form B Pricing'], parts: ['S1', 'S2'] };
const ASKED = { id: 'F2', text: 'The case studies could be their own part or part of the technical approach', state: 'question', did: [], parts: ['S3'] };

test('Make the outline fills the page in as it is drafted: parts wait, are placed and written, a ready one opens while the rest goes on', async ({ page, request }) => {
  await makeOutline(request, 'none');
  const run = await held();
  const sent: Json[] = [];
  await holdChat(page, run, sent);
  await page.goto(PAGE);
  await page.getByRole('button', { name: 'Make the outline' }).click();
  expect(sent).toHaveLength(1);

  await expect(page).toHaveURL(/view=drafting/);
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toHaveAttribute('aria-current', 'true');

  run.send(step(1, STEPS[0]));
  run.send(build({ kind: 'read', counts: { requirements: 198, gates: 10, criteria: 32, rules: 34 } }));
  run.send(step(2, STEPS[1]));
  run.send(build({ kind: 'prescribed', titles: ['1 Technical approach', 'Form B Pricing'] }));
  run.send(build({ kind: 'parts', parts: PARTS }));
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toContainText('Step 2 of 6 · Finding the parts of the response');
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 0 items, waiting' })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: '2. Form B Pricing, 0 items, waiting' })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: '3. Case studies, 0 items, waiting, proposed by the assistant' })).toBeVisible();
  await expect(pane(page).getByRole('region', { name: 'Making the outline' })).toBeVisible();

  run.send(step(3, STEPS[2]));
  run.send(build({ kind: 'items', items: [placed('R1', 'Offer a three-year initial term', 'S1'), placed('R3', 'Give two case studies', 'S3')] }));
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 1 item, placing' })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: '2. Form B Pricing, 0 items, waiting' })).toBeVisible();
  const bar = pane(page).getByRole('progressbar', { name: 'Items placed' });
  await expect(bar).toHaveAttribute('aria-valuenow', '2');
  await expect(bar).toHaveAttribute('aria-valuemax', '274');

  run.send(step(5, STEPS[4]));
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 1 item, writing' })).toBeVisible();
  run.send(build(written('S1', 'Show the booking screen')));
  const ready = nav(page).getByRole('button', { name: '1. 1 Technical approach, 1 item' });
  await expect(ready).toBeVisible();
  await expect(nav(page).getByRole('button', { name: '2. Form B Pricing, 0 items, writing' })).toBeVisible();

  await ready.click();
  const brief = pane(page).getByRole('article', { name: 'S1: 1 Technical approach' });
  await expect(brief.getByRole('button', { name: 'Show the full text of point 1: Show the booking screen' })).toBeVisible();
  await expect(brief.getByRole('status', { name: 'Part state' })).toHaveCount(0);
  await nav(page).getByRole('button', { name: '2. Form B Pricing, 0 items, writing' }).click();
  await expect(pane(page).getByRole('article', { name: 'S2: Form B Pricing' }).getByRole('status', { name: 'Part state' })).toHaveText('Writing what this part must show.');

  run.send(step(6, STEPS[5]));
  await expect(nav(page).getByRole('button', { name: '2. Form B Pricing, 0 items' })).toBeVisible();
  expect((await request.post('/api/test/outline-page/store')).ok()).toBeTruthy(); // the tool stores its outline as it ends
  run.send({ type: 'tool', name: 'outline', label: 'Made the outline', ok: true });
  run.send({ type: 'text', delta: 'The outline is ready.' });
  run.send(done('The outline is ready.'));
  run.end();
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toHaveCount(0);
  await expect(nav(page).getByRole('region', { name: 'The response' })).toBeVisible();
  await expect(page.getByText('No outline has been made for this bid yet.')).toHaveCount(0);
});

test('a fix is told as it happens: found, fixing, fixed, with its words, the part it names marked and its banner in the part', async ({ page, request }) => {
  await makeOutline(request, 'none');
  const run = await held();
  await holdChat(page, run);
  await withRepair(page, [FIXED]);
  await page.goto(PAGE);
  await page.getByRole('button', { name: 'Make the outline' }).click();

  run.send(step(1, STEPS[0]));
  run.send(step(2, STEPS[1]));
  run.send(build({ kind: 'parts', parts: PARTS }));
  run.send(step(3, STEPS[2]));
  run.send(build({ kind: 'items', items: [placed('R1', 'Offer a three-year initial term', 'S1'), placed('R2', 'Price the gate fees', 'S1'), placed('R3', 'Give two case studies', 'S3')] }));
  run.send(step(4, STEPS[3]));
  run.send(build(finding('open', [], ['S1', 'S2'])));

  const checks = pane(page).getByRole('region', { name: 'Checks' });
  const line = checks.getByRole('listitem');
  await expect(line.getByText('Found', { exact: true })).toBeVisible();
  await expect(line).toContainText('R2 asks for prices but is answered in 1 Technical approach');
  await expect(pane(page).getByRole('status', { name: 'Now' })).toContainText('R2 asks for prices but is answered in 1 Technical approach');
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 2 items, placing, being fixed' })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toContainText('R2 asks for prices');

  await nav(page).getByRole('button', { name: /^1\. 1 Technical approach.*being fixed/ }).click();
  const banner = pane(page).getByRole('article', { name: 'S1: 1 Technical approach' }).getByRole('status', { name: 'Being fixed' });
  await expect(banner).toContainText('Being fixed:');
  await expect(banner).toContainText('R2 asks for prices but is answered in 1 Technical approach');
  await nav(page).getByRole('button', { name: /^Drafting now/ }).click();

  run.send(build(finding('open', ['Moved R2 to Form B Pricing'], ['S1', 'S2'])));
  await expect(line.getByText('Fixing', { exact: true })).toBeVisible();
  await expect(line).toContainText("I'm fixing this: Moved R2 to Form B Pricing");

  run.send(build({ kind: 'items', items: [placed('R2', 'Price the gate fees', 'S2', ['S1'])] }));
  run.send(build(finding('fixed', ['Moved R2 to Form B Pricing'], ['S1', 'S2'])));
  await expect(line.getByText('Fixed', { exact: true })).toBeVisible();
  await expect(line).toContainText('Fixed: Moved R2 to Form B Pricing');
  await expect(nav(page).getByRole('button', { name: /^1\. 1 Technical approach.*being fixed/ })).toHaveCount(0);

  await line.getByRole('button', { name: /Show the steps of this fix/ }).click();
  const beats = line.getByRole('list', { name: 'What happened' }).getByRole('listitem');
  await expect(beats).toHaveText([/^FoundR2 asks for prices but is answered in 1 Technical approach/, /^FixingI'm fixing this: Moved R2 to Form B Pricing/, /^FixedFixed: Moved R2 to Form B Pricing/]);
  await beats.filter({ hasText: 'Fixed: Moved' }).getByRole('button', { name: 'Open Form B Pricing' }).click();
  await expect(pane(page).getByRole('article', { name: 'S2: Form B Pricing' })).toBeVisible();
  await expect(pane(page).getByRole('article', { name: 'S2: Form B Pricing' }).getByRole('status', { name: 'Fixed' })).toContainText('Moved R2 to Form B Pricing');

  expect((await request.post('/api/test/outline-page/store')).ok()).toBeTruthy();
  run.send(done('The outline is ready.'));
  run.end();
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toHaveCount(0);
});

test('after the run, What I fixed lists what was wrong and done and what is left for you, and each part the fix named has its note', async ({ page, request }) => {
  await makeOutline(request, 'fresh');
  await withRepair(page, [FIXED, ASKED]);
  await page.goto(`${PAGE}?view=summary`);

  await expect(nav(page).getByRole('button', { name: 'What I fixed, 1 fixed, 1 for you' })).toBeVisible();
  await nav(page).getByRole('button', { name: /^2\. Form B Pricing/ }).click();
  await expect(pane(page).getByRole('article', { name: 'S2: Form B Pricing' })).toContainText('Fixed while drafting: Moved R2 to Form B Pricing');

  await nav(page).getByRole('button', { name: 'What I fixed, 1 fixed, 1 for you' }).click();
  await expect(page).toHaveURL(/view=fixed/);
  const fixed = pane(page).getByRole('region', { name: 'What I fixed' });
  await expect(fixed).toContainText('R2 asks for prices but is answered in 1 Technical approach');
  await expect(fixed).toContainText('Moved R2 to Form B Pricing');
  const left = pane(page).getByRole('region', { name: 'What I left for you' });
  await expect(left).toContainText('The case studies could be their own part or part of the technical approach');
  await left.getByRole('button', { name: 'Answer in Needs you' }).click();
  await expect(page).toHaveURL(/view=needs/);

  await nav(page).getByRole('button', { name: 'Dismiss what I fixed' }).click();
  await expect(nav(page).getByRole('button', { name: 'What I fixed, 1 fixed, 1 for you' })).toHaveCount(0);
});

test('a finding that asks lands in Needs you with its own words, and the check line says it is waiting for you', async ({ page, request }) => {
  await makeOutline(request, 'none');
  const run = await held();
  await holdChat(page, run);
  await page.goto(PAGE);
  await page.getByRole('button', { name: 'Make the outline' }).click();

  run.send(step(3, STEPS[2]));
  run.send(build({ kind: 'parts', parts: PARTS }));
  run.send(build(finding('open', [], ['S3'], 'F2', ASKED.text)));
  run.send(build(finding('question', [], ['S3'], 'F2', ASKED.text)));

  const line = pane(page).getByRole('region', { name: 'Checks' }).getByRole('listitem');
  await expect(line.getByText('Not sure — asking you')).toBeVisible();
  await expect(nav(page).getByRole('button', { name: 'Needs you, 1' })).toBeVisible();
  await line.getByRole('button', { name: 'Answer in Needs you' }).click();
  await expect(page).toHaveURL(/view=needs/);
  const asked = pane(page).getByRole('region', { name: 'Asked while drafting' });
  await expect(asked).toContainText(ASKED.text);
  await expect(pane(page).getByText('1 to look at.')).toBeVisible();

  expect((await request.post('/api/test/outline-page/store')).ok()).toBeTruthy();
  run.send(done('I have a question for you.'));
  run.end();
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toHaveCount(0);
  await expect(asked).toHaveCount(0);
});

test('Send posts "Change the outline: …" in the chat: the page tells the progress while the turn runs, and the chat opens with the message', async ({ page, request }) => {
  await makeOutline(request, 'fresh');
  const run = await held();
  const sent: Json[] = [];
  await holdChat(page, run, sent);
  await page.goto(`${PAGE}?view=instructions`);
  const box = page.getByRole('region', { name: 'Change the outline' });
  await box.getByRole('textbox', { name: 'Tell the outline what to change' }).fill('fold the case studies into the technical part');
  await box.getByRole('button', { name: 'Send' }).click();

  const edit = (text: string): Json => ({ ...progress(text), name: 'edit_outline' });
  run.send(edit('listing 142 items'));
  run.send(edit('placing 142 items'));
  const live = pane(page).getByRole('region', { name: 'Changing the outline' });
  await expect(live.getByRole('list', { name: 'Progress' }).getByRole('listitem')).toHaveText(['listing 142 items', 'placing 142 items']);
  await expect(live.getByRole('status', { name: 'Now' })).toHaveText('placing 142 items');
  await expect(nav(page).getByRole('button', { name: 'Drafting now: placing 142 items' })).toBeVisible();
  await expect(box.getByRole('textbox', { name: 'Tell the outline what to change' })).toHaveCount(0);
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByRole('log')).toContainText('Change the outline: fold the case studies into the technical part');
  expect(sent).toEqual([{ message: 'Change the outline: fold the case studies into the technical part' }]);

  run.send({ type: 'tool', name: 'edit_outline', label: 'Changed the outline', ok: true });
  await expect(live.getByRole('list').getByText('Changed the outline')).toBeVisible();
  run.send({ type: 'text', delta: 'Done: the case studies are in the technical part.' });
  await expect(live.getByText('Done: the case studies are in the technical part.')).toBeVisible();
  run.send(done('Done: the case studies are in the technical part.'));
  run.end();
  await expect(live).toHaveCount(0);
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toHaveCount(0);
});

test('a change in words keeps the parts it does not touch readable while the part it changes goes through the states', async ({ page, request }) => {
  await makeOutline(request, 'fresh');
  const run = await held();
  const sent: Json[] = [];
  await holdChat(page, run, sent);
  await page.goto(`${PAGE}?view=instructions`);
  const box = page.getByRole('region', { name: 'Change the outline' });
  await box.getByRole('textbox', { name: 'Tell the outline what to change' }).fill('put the case studies in the technical part');
  await box.getByRole('button', { name: 'Send' }).click();
  expect(sent).toEqual([{ message: 'Change the outline: put the case studies in the technical part' }]);

  run.send({ ...progress('listing 142 items'), name: 'edit_outline' });
  run.send(build({ kind: 'parts', parts: PARTS }));
  run.send(build({ kind: 'items', items: [placed('R1', 'Offer a three-year initial term', 'S1'), placed('G1', 'Hold a current port security certificate', 'S1', [], 'gate'),
    placed('R2', 'Price the gate fees', 'S2', ['S1']), placed('R3', 'Give two case studies', 'S3'), placed('C1', 'The approach is scored for realism', 'S1', [], 'criterion')] }));
  await expect(page).toHaveURL(/view=drafting/);
  await expect(pane(page).getByRole('region', { name: 'Changing the outline' }).getByRole('status', { name: 'Now' })).toHaveText('listing 142 items');
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: 'Form B Pricing, 1 item' })).toBeVisible();

  run.send(build({ kind: 'items', items: [placed('R3', 'Give two case studies', 'S1')] }));
  await expect(nav(page).getByRole('button', { name: /^1\. 1 Technical approach.*placing/ })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: /Case studies.*placing/ })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: 'Form B Pricing, 1 item' })).toBeVisible();

  await nav(page).getByRole('button', { name: 'Form B Pricing, 1 item' }).click();
  const pricing = pane(page).getByRole('article', { name: 'S2: Form B Pricing' });
  await expect(pricing).toContainText('The prices');
  await expect(pricing.getByRole('status', { name: 'Part state' })).toHaveCount(0);

  run.send(build(written('S1', 'Lead with the booking screen')));
  await expect(nav(page).getByRole('button', { name: /^1\. 1 Technical approach.*placing|^1\. 1 Technical approach.*writing/ })).toHaveCount(0);

  expect((await request.post('/api/test/outline-page/store')).ok()).toBeTruthy();
  run.send(done('Changed.'));
  run.end();
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toHaveCount(0);
  await expect(page).not.toHaveURL(/view=drafting/);
});
