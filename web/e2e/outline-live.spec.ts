import { createServer, type Server, type ServerResponse } from 'node:http';
import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { resetChat } from './helpers';

type Json = Record<string, unknown>;

// The outline page while the outline is made or changed: the Plan table is the run view. A strip above it tells the steps, and the table fills
// in from the build events of the chat turn (sections, then placed items, then a fix as a move), with the filters, ticks and bulk bar off until it is ready. The chat's reply is a stream the test holds open and writes to as it goes (a small
// server of the test's own, so Playwright's `route.fulfill`, which sends a body whole, is not enough): the page's chat POST is sent
// there, the history and every other request go to the app. The outlines live in the bid `outlined` (e2e/server.py).

const BID = 'outlined';
const PAGE = `/bids/${BID}/outline`;
const AT = '2027-03-03T12:00:00Z';

type Repair = 'none' | 'fixed' | 'both';

/** Makes the bid with its outline `made`, the stored record of the check's repair being `repair`. */
async function makeOutline(request: APIRequestContext, made: 'fresh' | 'none', repair: Repair = 'none'): Promise<void> {
  const res = await request.post(`/api/test/outline-page?made=${made}&repair=${repair}`);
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
const step = (k: number, name: string): Json => progress(`Step ${k} of 5: ${name}`);
const STEPS = ['Reading what the buyer asks for', 'Finding the parts of the response', 'Placing each requirement in a part', 'Checking the outline and putting it right', 'Putting the outline together'];
const PARTS = [
  { key: 'S1', title: '1 Technical approach', group: 'Volume 1 Technical', added: false, purpose: 'Shows how the berths and gates are run' },
  { key: 'S2', title: 'Form B Pricing', group: 'Volume 2 Commercial', added: false, purpose: 'Prices every line of the service' },
  { key: 'S3', title: 'Case studies', group: '', added: true, purpose: '' },
];
const READ = { kind: 'read', counts: { requirements: 198, gates: 10, criteria: 32, rules: 34 } };
const placed = (label: string, text: string, main: string, also: string[] = [], list = 'requirement', where = ''): Json => ({ label, text, list, main, also, where: where || (main ? 'part' : 'not_placed') });
const finding = (state: string, did: string[], parts = ['S1'], id = 'F1', text = 'R2 asks for prices but is answered in 1 Technical approach'): Json =>
  ({ kind: 'finding', id, text, state, did, parts });
const done = (text: string): Json => ({ type: 'done', message: { id: 'm_a1', role: 'assistant', at: AT, text } });

const nav = (page: Page) => page.getByRole('navigation', { name: 'Outline' });
const pane = (page: Page) => page.getByRole('region', { name: 'Content' });
const strip = (page: Page) => pane(page).getByRole('region', { name: 'Making the outline' });
const table = (page: Page) => pane(page).getByRole('table', { name: 'Proposal outline plan' });
/** A section's row (by its title) and its requirement rows (the rows of the same group). */
const row = (page: Page, title: string) => table(page).getByRole('row').filter({ has: page.getByRole('button', { name: title, exact: true }) });
const under = (page: Page, title: string) => table(page).getByRole('rowgroup').filter({ has: page.getByRole('button', { name: title, exact: true }) });
const step_ = (page: Page, name: string, state: 'done' | 'now' | 'next') => strip(page).getByRole('listitem', { name: `${name}, ${state}` });

// The words of the asked finding the server stores in the repair `both` (`REPAIRS` in server.py).
const ASKED_TEXT = 'The case studies could be their own part or part of the technical approach';

/** Starts the run of "Make the outline" on a bid with no outline and returns the held reply. */
async function startMake(page: Page, request: APIRequestContext, sent: Json[] = []): Promise<Held> {
  await makeOutline(request, 'none');
  const run = await held();
  await holdChat(page, run, sent);
  await page.goto(PAGE);
  await page.getByRole('button', { name: 'Make the outline' }).click();
  return run;
}

/** Ends the run the way the tool does: it stores its outline, says it is done and the reply ends. */
async function finish(request: APIRequestContext, run: Held, repair: Repair = 'none'): Promise<void> {
  expect((await request.post(`/api/test/outline-page/store?repair=${repair}`)).ok()).toBeTruthy();
  run.send({ type: 'tool', name: 'outline', label: 'Made the outline', ok: true });
  run.send(done('The outline is ready.'));
  run.end();
}


test('Make the outline fills the Plan table in step by step, with its filters, ticks and bulk bar off until it is ready', async ({ page, request }) => {
  const sent: Json[] = [];
  const run = await startMake(page, request, sent);
  expect(sent).toHaveLength(1);
  await expect(page).toHaveURL(/view=plan/);
  await expect(step_(page, 'Reading what the buyer prescribes', 'now')).toHaveAttribute('aria-current', 'step');
  await expect(pane(page).getByText("Sections appear here as the agent finds them in the buyer's format.")).toBeVisible();
  await expect(nav(page).getByRole('button', { name: 'Needs you, after the check' })).toBeVisible();
  await expect(nav(page).getByRole('region', { name: 'Sections' })).toHaveCount(0);
  await expect(page.getByRole('toolbar', { name: 'Plan tools' })).toHaveCount(0);
  await expect(page.getByLabel('Plan summary')).toHaveCount(0);

  run.send(step(1, STEPS[0]));
  run.send(build(READ));
  await expect(strip(page).getByRole('status', { name: 'Now' })).toContainText('274 requirements and criteria found so far.');

  run.send(step(2, STEPS[1]));
  run.send(build({ kind: 'prescribed', titles: ['1 Technical approach', 'Form B Pricing'] }));
  run.send(build({ kind: 'parts', parts: PARTS }));
  await expect(step_(page, 'Reading what the buyer prescribes', 'done')).toBeVisible();
  await expect(step_(page, "Finding the buyer's sections", 'now')).toBeVisible();
  await expect(strip(page).getByRole('status', { name: 'Now' })).toContainText('2 of 2 so far. A section can get its owner, reviewer, pages and date as soon as it appears.');
  await expect(row(page, '1 Technical approach')).toContainText('…');
  await expect(row(page, 'Form B Pricing').getByRole('cell', { name: '…' })).toHaveCount(2); // scored by, requirements
  await expect(row(page, 'Case studies')).toContainText('added');
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 0 items, waiting' })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: '3. Case studies, 0 items, waiting, added' })).toBeVisible();
  await expect(page.getByRole('checkbox')).toHaveCount(0);
  await expect(page.getByLabel('Pages', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Download CSV' })).toHaveCount(0);

  run.send(step(3, STEPS[2]));
  run.send(build({ kind: 'items', items: [placed('R1', 'Offer a three-year initial term', 'S1'), placed('R2', 'Price the gate fees', 'S1'), placed('R3', 'Give two case studies', 'S3'),
    placed('R9', 'Keep the right to cancel', '', [], 'requirement', 'left_out')] }));
  await expect(strip(page).getByRole('status', { name: 'Now' })).toContainText('4 of 274 placed. Counts and "scored by" grow as items land.');
  await expect(strip(page).getByRole('progressbar', { name: 'Progress' })).toHaveAttribute('aria-valuenow', '1');
  await expect(row(page, '1 Technical approach').getByRole('cell', { name: '2+' })).toBeVisible();
  await expect(row(page, 'Form B Pricing').getByRole('cell', { name: '0+' })).toBeVisible();
  await expect(under(page, '1 Technical approach').getByRole('button', { name: 'Open item R1' })).toBeVisible();
  await expect(under(page, 'Case studies').getByRole('button', { name: 'Open item R3' })).toBeVisible();
  await expect(table(page).getByRole('button', { name: 'Left out', exact: true })).toBeVisible();
  await expect(table(page).getByRole('button', { name: 'Whole response', exact: true })).toHaveCount(0);

  run.send(step(4, STEPS[3]));
  await expect(step_(page, 'Placing every item', 'done')).toBeVisible();
  await expect(row(page, '1 Technical approach').getByRole('cell', { name: '2', exact: true })).toBeVisible();
  await expect(table(page).getByRole('button', { name: 'Whole response', exact: true })).toBeVisible();
  await expect(page.getByRole('toolbar', { name: 'Plan tools' })).toHaveCount(0);

  run.send(step(5, STEPS[4]));
  await finish(request, run);
  await expect(strip(page)).toHaveCount(0);
  await expect(page.getByLabel('Plan summary')).toBeVisible();
  await expect(page.getByRole('toolbar', { name: 'Plan tools' })).toBeVisible();
  await expect(page.getByRole('checkbox', { name: 'Select section 1' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Download CSV' })).toBeEnabled();
  await expect(nav(page).getByRole('button', { name: /^Drafting now/ })).toHaveCount(0);
});

test('a fix is told in the strip and shows as the requirement moving to its new section', async ({ page, request }) => {
  const run = await startMake(page, request);
  run.send(step(2, STEPS[1]));
  run.send(build({ kind: 'parts', parts: PARTS }));
  run.send(step(3, STEPS[2]));
  run.send(build({ kind: 'items', items: [placed('R1', 'Offer a three-year initial term', 'S1'), placed('R2', 'Price the gate fees', 'S1'), placed('R3', 'Give two case studies', 'S3')] }));
  run.send(step(4, STEPS[3]));
  run.send(build(finding('open', [], ['S1', 'S2'])));
  const now = strip(page).getByRole('status', { name: 'Now' });
  await expect(step_(page, 'Checking and fixing', 'now')).toBeVisible();
  await expect(now).toContainText('R2 asks for prices but is answered in 1 Technical approach');
  await expect(under(page, '1 Technical approach').getByRole('button', { name: 'Open item R2' })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: '1. 1 Technical approach, 2 items, placing, being fixed' })).toBeVisible();

  run.send(build(finding('open', ['Moved R2 to Form B Pricing'], ['S1', 'S2'])));
  await expect(now).toHaveText("I'm fixing this: Moved R2 to Form B Pricing");

  run.send(build({ kind: 'items', items: [placed('R2', 'Price the gate fees', 'S2', ['S1'])] }));
  run.send(build(finding('fixed', ['Moved R2 to Form B Pricing'], ['S1', 'S2'])));
  await expect(under(page, 'Form B Pricing').getByRole('button', { name: 'Open item R2' })).toBeVisible();
  await expect(under(page, '1 Technical approach').getByRole('row', { name: /Also mention in one line/ })).toContainText('R2');
  await expect(row(page, 'Form B Pricing').getByRole('cell', { name: '1', exact: true })).toBeVisible();
  await expect(row(page, '1 Technical approach').getByRole('cell', { name: '1', exact: true })).toBeVisible();
  await expect(nav(page).getByRole('button', { name: /being fixed/ })).toHaveCount(0);

  await finish(request, run, 'fixed');
  await expect(strip(page)).toHaveCount(0);
  await expect(nav(page).getByRole('button', { name: 'What I fixed, 1 fixed' })).toBeVisible();
});

test('an owner typed on a section while the sections are found is kept, shown at once, and saved when the outline is stored', async ({ page, request }) => {
  const saves: string[] = [];
  await page.route('**/api/bids/*/outline/planning', (route) => { saves.push(route.request().postData() ?? ''); return route.continue(); });
  const run = await startMake(page, request);
  run.send(step(2, STEPS[1]));
  run.send(build({ kind: 'parts', parts: PARTS }));
  const owner = page.getByRole('textbox', { name: 'Owner of section 1' });
  await owner.fill('Ana Lopez');
  await page.getByRole('textbox', { name: 'Reviewer of section 1' }).fill('Sam Ortiz');
  await page.getByRole('textbox', { name: 'Owner of section 2' }).click(); // leaves the reviewer box
  await expect(nav(page).getByRole('button', { name: 'Plan, 1 of 3 owned' })).toBeVisible();
  await expect(owner).toHaveValue('Ana Lopez');
  expect(saves).toEqual([]); // nothing is stored yet, so nothing is sent

  run.send(step(3, STEPS[2]));
  run.send(build({ kind: 'items', items: [placed('R1', 'Offer a three-year initial term', 'S1')] }));
  await expect(row(page, '1 Technical approach').getByRole('cell', { name: '1+' })).toBeVisible();
  await expect(owner).toHaveValue('Ana Lopez');

  await finish(request, run);
  await expect(page.getByLabel('Plan summary')).toContainText('1/3 owned');
  await expect(owner).toHaveValue('Ana Lopez');
  await expect(page.getByRole('textbox', { name: 'Reviewer of section 1' })).toHaveValue('Sam Ortiz');
  await expect.poll(() => saves.length).toBeGreaterThan(0);
  await page.reload();
  await expect(page.getByRole('textbox', { name: 'Owner of section 1' })).toHaveValue('Ana Lopez');
  await expect(page.getByRole('textbox', { name: 'Reviewer of section 1' })).toHaveValue('Sam Ortiz');
});

test('after the run, What I fixed lists what was wrong and done and what is left for you, and each part the fix named has its note', async ({ page, request }) => {
  await makeOutline(request, 'fresh', 'both');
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

test('a finding that asks lands in Needs you with its own words while the Plan goes on', async ({ page, request }) => {
  const run = await startMake(page, request);
  run.send(step(3, STEPS[2]));
  run.send(build({ kind: 'parts', parts: PARTS }));
  run.send(step(4, STEPS[3]));
  run.send(build(finding('open', [], ['S3'], 'F2', ASKED_TEXT)));
  run.send(build(finding('question', [], ['S3'], 'F2', ASKED_TEXT)));

  await expect(strip(page).getByRole('status', { name: 'Now' })).toContainText('1 for you in "Needs you".');
  await expect(nav(page).getByRole('button', { name: 'Needs you, 1' })).toBeVisible();
  await nav(page).getByRole('button', { name: 'Needs you, 1' }).click();
  await expect(page).toHaveURL(/view=needs/);
  const asked = pane(page).getByRole('group', { name: ASKED_TEXT });
  await expect(asked).toContainText('I will ask you properly when the outline is made.');
  await expect(asked.getByRole('button', { name: 'Next' })).toBeVisible();
  await expect(pane(page).getByText('1 to look at.')).toBeVisible();

  await finish(request, run);
  await expect(asked).toHaveCount(0);
  await expect(nav(page).getByRole('button', { name: /^Needs you/ })).toBeVisible();
});

test('a change in words shows its progress in the strip, keeps the sections it does not touch counted, and has no writing step', async ({ page, request }) => {
  await makeOutline(request, 'fresh');
  const run = await held();
  const sent: Json[] = [];
  await holdChat(page, run, sent);
  await page.goto(`${PAGE}?view=instructions`);
  const box = page.getByRole('region', { name: 'Change the outline' });
  await box.getByRole('textbox', { name: 'Tell the outline what to change' }).fill('put the case studies in the technical part');
  await box.getByRole('button', { name: 'Send' }).click();
  expect(sent).toEqual([{ message: 'Change the outline: put the case studies in the technical part', acting_as: '' }]);

  const edit = (text: string): Json => ({ ...progress(text), name: 'edit_outline' });
  run.send(edit('listing 142 items'));
  await expect(page).toHaveURL(/view=plan/);
  await expect(strip(page).getByRole('status', { name: 'Now' })).toHaveText('listing 142 items');
  await expect(step_(page, 'Placing again', 'now')).toBeVisible();
  await expect(strip(page).getByRole('listitem', { name: /Writing/ })).toHaveCount(0);

  run.send(build({ kind: 'parts', parts: PARTS }));
  run.send(build({ kind: 'items', items: [placed('R1', 'Offer a three-year initial term', 'S1'), placed('G1', 'Hold a current port security certificate', 'S1', [], 'gate'),
    placed('R2', 'Price the gate fees', 'S2', ['S1']), placed('R3', 'Give two case studies', 'S3'), placed('C1', 'The approach is scored for realism', 'S1', [], 'criterion')] }));
  run.send(build({ kind: 'items', items: [placed('R3', 'Give two case studies', 'S1')] }));
  await expect(row(page, 'Form B Pricing').getByRole('cell', { name: '1', exact: true })).toBeVisible(); // untouched: its count is final
  await expect(row(page, '1 Technical approach').getByRole('cell', { name: /^\d+\+/ })).toBeVisible(); // being placed again
  await expect(under(page, '1 Technical approach').getByRole('button', { name: 'Open item R3' })).toBeVisible();
  await expect(page.getByRole('checkbox')).toHaveCount(0);

  run.send(edit('Putting the outline together.'));
  await expect(step_(page, 'Placing again', 'done')).toBeVisible();
  await expect(step_(page, 'Putting together', 'now')).toBeVisible();

  await finish(request, run);
  await expect(strip(page)).toHaveCount(0);
  await expect(page.getByLabel('Plan summary')).toBeVisible();
});
