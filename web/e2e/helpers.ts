import { type APIRequestContext, expect } from '@playwright/test';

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
