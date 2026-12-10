import { expect, test } from '@playwright/test';
import { askChat, resetChat } from './helpers';

// Charts the chat draws (DECISIONS 9.37). The scripted chat gives each chart one value no fact states; the server drops it,
// and the chart says so.

test('asked for a bar chart, the chat draws the values its facts state, with their sources, and says which it dropped', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Chart the employees by type');

  const chart = chat.getByRole('figure', { name: 'Chart: Employees by type' });
  await expect(chart.getByRole('group', { name: 'bar chart: Employees by type' })).toBeVisible();
  await chart.getByText('Values and sources').click();
  const rows = chart.getByRole('table').getByRole('row');
  // the header and the three values a fact states, in order, each with a link to its fact; never the dropped one
  await expect(rows).toHaveText([/^Label\s*Value\s*Source$/, /^Full-time\s*2,459 employees/, /^Part-time\s*258 employees/, /^Seasonal\s*186 employees/]);
  await expect(chart.getByRole('row', { name: /^Full-time/ }).getByRole('link', { name: /^Open fact f_[0-9a-f]{10}$/ })).toBeVisible();

  await chart.getByText('1 value not drawn: not found in the facts cited').click();
  await expect(chart.getByRole('listitem')).toHaveText(['Contractors = 40: 40 is not in the facts it cites']);
  await expect(chat.getByText('[[chart:', { exact: false })).toHaveCount(0); // the marker is drawn, never shown
});

test('asked for a Gantt chart, the chat draws dated tasks, counts the ones its facts give as days after another, and drops a date no fact gives', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Show the procurement schedule as a Gantt chart');

  const chart = chat.getByRole('figure', { name: 'Chart: Procurement schedule' });
  await expect(chart.getByRole('group', { name: 'Gantt chart: Procurement schedule' })).toBeVisible();
  await expect(chart.getByText('A dashed diamond is estimated: its date is counted from the time its fact gives after another task.')).toBeVisible();
  await chart.getByText('Values and sources').click();
  await expect(chart.getByRole('table').getByRole('row')).toHaveText([
    /^Task\s*When\s*Source$/,
    /^Questions\s*10 May 2024 to 24 May 2024\s*RFP p1\.3/,
    /^Proposals due\s*10 Jun 2024\s*Disputed\s*RFP p8\.t3r2/, // its fact is in an open conflict in this Durham
    /^Short-list\s*about 10 Jul 2024 \(30 days after Proposals due\)\s*Estimated/,
    /^Presentations\s*about 8 Sep 2024 \(60 days after Short-list\)\s*Estimated/,
  ]);
  await expect(chart.getByRole('row', { name: /^Questions/ }).getByRole('link', { name: /^Open fact f_/ })).toHaveCount(2);

  await chart.getByText('1 value not drawn: not found in the facts cited').click();
  await expect(chart.getByRole('listitem')).toHaveText(['Award 2024-12-01: 2024-12-01 is not in the facts it cites']);
});
