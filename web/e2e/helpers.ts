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

/** Takes every widget off a bid and empties the library, so a widget test starts from the built-in cards only. */
export async function resetWidgets(request: APIRequestContext, bid: string): Promise<void> {
  const shown = (await (await request.get(`/api/bids/${bid}/widgets`)).json()) as { widgets: { id: string }[] };
  for (const w of shown.widgets) {
    expect((await request.delete(`/api/bids/${bid}/widgets/${w.id}`)).ok(), `taking the widget ${w.id} off ${bid}`).toBeTruthy();
  }
  const library = (await (await request.get(`/api/bids/${bid}/widgets/library`)).json()) as { widgets: { id: string }[] };
  for (const w of library.widgets) {
    expect((await request.delete(`/api/widgets/library/${w.id}`)).ok(), `deleting the library widget ${w.id}`).toBeTruthy();
  }
}

/** Picks `action` from the menu of the Overview card titled `title`. */
export async function cardAction(page: Page, title: string, action: string): Promise<void> {
  await page.getByRole('region', { name: title }).getByRole('button', { name: `Actions for ${title}` }).click();
  await page.getByRole('menuitem', { name: action }).click();
}
