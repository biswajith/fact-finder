import { type APIRequestContext, expect, test } from '@playwright/test';

// Where a chat answer spends its time (Developer page, Chat log tab). The server makes a session log with known seconds
// (server.py, `chatkit.timed_session`): "What are the key dates?" takes 14.2 s, "And the contract term?" 3.5 s.

async function seedSession(request: APIRequestContext): Promise<void> {
  const res = await request.post('/api/test/timed-session');
  expect(res.ok(), 'making the session log').toBeTruthy();
}

test.beforeEach(async ({ request }) => {
  expect((await request.delete('/api/bids/durham/chat/sessions')).ok(), 'deleting the chat sessions').toBeTruthy();
  await seedSession(request);
});

test.afterEach(async ({ request }) => {
  expect((await request.delete('/api/bids/durham/chat/sessions')).ok(), 'deleting the chat sessions').toBeTruthy();
});

test('a turn card shows a bar of its stages, the biggest one in a sentence, and when the first words showed', async ({ page }) => {
  await page.goto('/bids/durham/dev?tab=chat');
  const bar = page.getByRole('img', { name: /^Time by stage: Splitting the question 5\.2 s/ });
  await expect(bar).toHaveAccessibleName('Time by stage: Splitting the question 5.2 s, Looking things up 1.3 s, Writing the plan 2.5 s, '
    + 'Only ticking steps off 1.1 s, Writing the answer 2.7 s, Tools 1.3 s, Between steps 0.1 s');
  await expect(page.getByText('Most of the time: Splitting the question, 5.2 s (37%). The first words showed at 12.0 s.')).toBeVisible();
  const legend = page.getByRole('list', { name: 'Seconds by stage' }).filter({ hasText: 'Splitting the question 5.2 s' });
  await expect(legend.getByRole('listitem')).toHaveText(['Splitting the question 5.2 s', 'Looking things up 1.3 s', 'Writing the plan 2.5 s',
    'Only ticking steps off 1.1 s', 'Writing the answer 2.7 s', 'Tools 1.3 s', 'Between steps 0.1 s']);
  // the second turn is shorter: its own bar and sentence
  await expect(page.getByRole('img', { name: 'Time by stage: Splitting the question 1.0 s, Writing the answer 2.0 s, Between steps 0.5 s' })).toBeVisible();
  await expect(page.getByText('Most of the time: Writing the answer, 2.0 s (57%). The first words showed at 1.4 s.')).toBeVisible();
});

test('the steps of a turn are named in plain words, with their rounds, tokens and seconds', async ({ page }) => {
  await page.goto('/bids/durham/dev?tab=chat');
  await page.getByRole('button', { name: /What are the key dates/ }).click();
  const steps = page.getByRole('list', { name: 'Steps of this question' });
  await expect(steps.getByRole('listitem').filter({ hasText: 'Splitting the question: no tool asked · 2 messages sent' })).toContainText('5.2 s');
  await expect(steps.getByRole('listitem').filter({ hasText: 'Looking things up, round 1: asked for search' })).toBeVisible();
  await expect(steps.getByRole('listitem').filter({ hasText: 'Writing the plan, round 2: asked for propose_plan' })).toBeVisible();
  await expect(steps.getByRole('listitem').filter({ hasText: 'Only ticking steps off: asked for update_plan' })).toBeVisible();
  await expect(steps.getByRole('listitem').filter({ hasText: 'Writing the answer: no tool asked' })).toContainText('2.7 s');
});

test('the session has a table of where its time goes, the biggest stage first and highlighted, with the counts worth knowing', async ({ page }) => {
  await page.goto('/bids/durham/dev?tab=chat');
  const region = page.getByRole('region', { name: 'Where the chat spends its time, this session' });
  await expect(region.getByRole('row')).toHaveText([
    /^StageWhat it isTimesSecondsShareDollars$/, /^Splitting the question.*2\s*6\.2 s\s*35%\s*\$0\.0020$/, /^Writing the answer.*2\s*4\.7 s\s*27%/,
    /^Writing the plan/, /^Looking things up/, /^Tools/, /^Only ticking steps off/, /^Between steps/]);
  const biggest = region.getByRole('row', { name: /^Splitting the question/ });
  await expect(biggest).toHaveAttribute('aria-current', 'true');
  await expect(region.getByRole('row', { name: /^Writing the answer/ })).not.toHaveAttribute('aria-current', 'true');
  await expect(biggest.getByRole('cell', { name: /what the answer is made of/ })).toContainText('what the answer is made of before anything is looked up');
  await expect(region.getByText('Worth knowing')).toBeVisible();
  await expect(region.getByRole('listitem')).toHaveText(['1 of 2 questions were answered from the lookups alone.', '1 round only ticked steps off.']);
});

test('all the sessions of the bid have the same table, added up', async ({ page, request }) => {
  await seedSession(request); // a second session: the bid now has two
  await page.goto('/bids/durham/dev?tab=chat');
  await page.getByRole('button', { name: 'All sessions of this bid' }).click();
  const all = page.getByRole('region', { name: 'Where the chat spends its time, all sessions of this bid' });
  await expect(all.getByRole('row', { name: /^Splitting the question/ })).toHaveText(/4\s*12\.4 s\s*35%\s*\$0\.0040$/);
  await expect(all.getByRole('row', { name: /^Splitting the question/ })).toHaveAttribute('aria-current', 'true');
  await expect(all.getByRole('listitem')).toHaveText(['2 of 4 questions were answered from the lookups alone.', '2 rounds only ticked steps off.']);
  // the session's own table is still the one session's
  await expect(page.getByRole('region', { name: 'Where the chat spends its time, this session' }).getByRole('row', { name: /^Splitting the question/ })).toHaveText(/2\s*6\.2 s/);
});
