import { fileURLToPath } from 'node:url';
import { type APIRequestContext, type Locator, type Page, expect } from '@playwright/test';

// The tests share one server for the whole run, so what a test leaves behind is there for the next one, and for the same
// test when it runs again (--repeat-each). A test that makes or changes something it names clears it out first.

/** Deletes a bid an earlier run of the test left behind, so the test that makes it again starts from nothing. */
export async function removeBid(request: APIRequestContext, slug: string): Promise<void> {
  const res = await request.delete(`/api/bids/${slug}`);
  expect([200, 404], `removing the bid ${slug}`).toContain(res.status());
}

/** Clears a bid's chat and undoes what the chat changed in it, so a chat test starts as if no one had chatted. */
export async function resetChat(request: APIRequestContext, bid: string): Promise<void> {
  expect((await request.delete(`/api/bids/${bid}/chat`)).ok(), 'clearing the chat').toBeTruthy();
  const changes = (await (await request.get(`/api/bids/${bid}/changes`)).json()) as { id: string; source: string; undone: boolean }[];
  for (const c of changes.filter((x) => x.source === 'chat' && !x.undone)) {
    expect((await request.post(`/api/bids/${bid}/changes/${c.id}/undo`)).ok(), `undoing the chat's change ${c.id}`).toBeTruthy();
  }
}

/** Undoes every change to the value of `key` that is still in force, so a test that sets a value leaves the bid as it found
 * it (a chat change is undone by `resetChat` too). */
export async function undoValue(request: APIRequestContext, bid: string, key: string): Promise<void> {
  const changes = (await (await request.get(`/api/bids/${bid}/changes`)).json()) as { id: string; undone: boolean; fields?: { key?: string } }[];
  for (const c of changes.filter((x) => !x.undone && x.fields?.key === key)) {
    expect((await request.post(`/api/bids/${bid}/changes/${c.id}/undo`)).ok(), `undoing the change ${c.id} to ${key}`).toBeTruthy();
  }
}

/** The path of a file of the tests in web/e2e/files. */
export const fixture = (name: string): string => fileURLToPath(new URL(`./files/${name}`, import.meta.url));

/** Opens the chat on the Facts page of `bid`, sends `message`, and returns the chat panel. The caller waits for the answer. */
export async function askChat(page: Page, message: string, bid = 'durham'): Promise<Locator> {
  await page.goto(`/bids/${bid}/facts`);
  await page.getByRole('button', { name: 'Ask in chat' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await chat.getByRole('textbox', { name: 'Message' }).fill(message);
  await chat.getByRole('button', { name: 'Send' }).click();
  return chat;
}

/** Adds files to a bid on the intake page's Documents step through its Browse button, as a person would. */
export async function addFiles(page: Page, files: string[]): Promise<void> {
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: /^Browse/ }).click();
  await (await chooser).setFiles(files);
}

/** Undoes every change still in force to one fact, newest first, so a test that edits, deletes or restores it leaves it as
 * it found it. */
export async function undoFact(request: APIRequestContext, bid: string, factId: string): Promise<void> {
  const changes = (await (await request.get(`/api/bids/${bid}/changes`)).json()) as { id: string; op: string; undone: boolean; fact_id: string | null }[];
  for (const c of changes.filter((x) => x.fact_id === factId && !x.undone && x.op !== 'undo')) {
    expect((await request.post(`/api/bids/${bid}/changes/${c.id}/undo`)).ok(), `undoing the change ${c.id} to ${factId}`).toBeTruthy();
  }
}

/** Picks `action` from the menu of the Overview card titled `title`. */
export async function cardAction(page: Page, title: string, action: string): Promise<void> {
  await page.getByRole('region', { name: title }).getByRole('button', { name: `Actions for ${title}` }).click();
  await page.getByRole('menuitem', { name: action }).click();
}

/** Clears the Bids-page chat, so a test of it starts as if no one had chatted. */
export async function resetHomeChat(request: APIRequestContext): Promise<void> {
  expect((await request.delete('/api/chat')).ok(), 'clearing the Bids-page chat').toBeTruthy();
}

/** Makes the bid `bid` anew as a copy of the small made-up Harbor bid, read and built, with no Overview laid out by the assistant. */
export async function makeReadBid(request: APIRequestContext, bid: string, name: string): Promise<void> {
  await removeBid(request, bid);
  const res = await request.post(`/api/test/read-bid?bid=${bid}&name=${encodeURIComponent(name)}`);
  expect(res.ok(), `making the read bid ${bid}`).toBeTruthy();
}

/** Has the assistant lay out the Overview of `bid` (the real endpoint, as the first read does; no model is called in the tests). */
export async function layOut(request: APIRequestContext, bid: string): Promise<void> {
  const res = await request.post(`/api/bids/${bid}/overview/arrange`);
  expect(res.ok(), `laying out the Overview of ${bid}`).toBeTruthy();
}

/** Makes a bid with no documents, which the list shows as "Documents" (not read yet); `patch` sets its pin or due date. */
export async function makeBid(request: APIRequestContext, name: string, patch: { pinned?: boolean; due?: string } = {}): Promise<string> {
  const slug = name.toLowerCase().replaceAll(' ', '-');
  await removeBid(request, slug);
  const made = await request.post('/api/bids', { data: { name } });
  expect(made.ok(), `making the bid ${name}`).toBeTruthy();
  if (Object.keys(patch).length) expect((await request.patch(`/api/bids/${slug}`, { data: patch })).ok(), `setting ${name}`).toBeTruthy();
  return slug;
}

/** The date `days` from today as the bid's due date is written (YYYY-MM-DD). */
export function inDays(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export interface RuleData { name: string; words: string; approver: string; no_exceptions?: boolean; on?: boolean }

/** Deletes every company rule, so a test of the rules starts from an empty list (the list is shared by every bid and every spec). */
export async function clearRules(request: APIRequestContext): Promise<void> {
  const rules = (await (await request.get('/api/company/rules')).json()) as { rules: { id: string }[] };
  for (const r of rules.rules) expect((await request.delete(`/api/company/rules/${r.id}`)).ok(), `deleting the rule ${r.id}`).toBeTruthy();
}

/** Adds a company rule through the API; resolves with its ID. */
export async function addRule(request: APIRequestContext, rule: RuleData): Promise<string> {
  const res = await request.post('/api/company/rules', { data: { no_exceptions: false, on: true, ...rule } });
  expect(res.ok(), `adding the rule ${rule.name}`).toBeTruthy();
  return ((await res.json()) as { id: string }).id;
}
