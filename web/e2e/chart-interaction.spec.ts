import { expect, test } from '@playwright/test';
import { askChat, resetChat } from './helpers';

// Charts the chat draws can be clicked, hovered and used from the keyboard (DECISIONS 1.19). Every mark is a button in the
// tab order; picking one opens a panel under the chart with the facts it came from.

test('a bar clicked shows its value and facts in a panel, opens the table at its row, and closes again', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Chart the employees by type');
  const chart = chat.getByRole('figure', { name: 'Chart: Employees by type' });
  const bars = chart.getByRole('group', { name: 'bar chart: Employees by type' });
  const panel = chart.getByRole('region', { name: 'Where this came from' });

  await expect(panel).toHaveCount(0);
  await bars.getByRole('button', { name: 'Part-time: 258 employees' }).click();
  await expect(panel).toContainText('Part-time: 258 employees');
  await expect(panel.getByRole('link', { name: /^Open fact f_[0-9a-f]{10}$/ })).toHaveCount(1);
  await expect(chart.getByRole('row', { name: /^Part-time/ })).toHaveAttribute('aria-current', 'true');
  await expect(chart.getByRole('row', { name: /^Full-time/ })).not.toHaveAttribute('aria-current');
  await expect(bars.getByRole('button', { name: 'Part-time: 258 employees' })).toHaveAttribute('aria-pressed', 'true');

  await bars.getByRole('button', { name: 'Seasonal: 186 employees' }).click(); // one at a time
  await expect(panel).toContainText('Seasonal: 186 employees');
  await expect(panel).not.toContainText('Part-time');
  await expect(chart.getByRole('row', { name: /^Part-time/ })).not.toHaveAttribute('aria-current');

  await bars.getByRole('button', { name: 'Seasonal: 186 employees' }).click(); // the same mark again closes it
  await expect(panel).toHaveCount(0);
  await bars.getByRole('button', { name: 'Seasonal: 186 employees' }).click();
  await panel.getByRole('button', { name: 'Close' }).click();
  await expect(panel).toHaveCount(0);
});

test('a mark is reached with Tab, picked with Enter, and Escape closes its panel', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Chart the employees by type');
  const chart = chat.getByRole('figure', { name: 'Chart: Employees by type' });
  const panel = chart.getByRole('region', { name: 'Where this came from' });
  const full = chart.getByRole('button', { name: 'Full-time: 2,459 employees' });
  await expect(full).toBeVisible();

  await full.focus();
  await page.keyboard.press('Tab');
  await expect(chart.getByRole('button', { name: 'Part-time: 258 employees' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(panel).toContainText('Part-time: 258 employees');
  await expect(chart.getByRole('row', { name: /^Part-time/ })).toHaveAttribute('aria-current', 'true');
  await page.keyboard.press('Space'); // on the focused mark: picks it again, which closes it
  await expect(panel).toHaveCount(0);
  await page.keyboard.press('Enter');
  await expect(panel).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
});

test('hovering or focusing a mark shows a card with its label and value at once', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Chart the employees by type');
  const chart = chat.getByRole('figure', { name: 'Chart: Employees by type' });
  const card = chart.getByRole('tooltip');

  await expect(card).toHaveCount(0);
  await chart.getByRole('button', { name: 'Seasonal: 186 employees' }).hover();
  await expect(card).toHaveText('Seasonal: 186 employees');
  const box = await card.boundingBox();
  const figure = await chart.boundingBox();
  expect(box!.x).toBeGreaterThanOrEqual(figure!.x);
  expect(box!.x + box!.width).toBeLessThanOrEqual(figure!.x + figure!.width);
  await page.mouse.move(0, 0);
  await expect(card).toHaveCount(0);
  await chart.getByRole('button', { name: 'Full-time: 2,459 employees' }).focus();
  await expect(card).toHaveText('Full-time: 2,459 employees');
});

test('a counted task, picked, says what it is counted from and marks those tasks; a given date marks none', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Show the procurement schedule as a Gantt chart');
  const chart = chat.getByRole('figure', { name: 'Chart: Procurement schedule' });
  const tasks = chart.getByRole('group', { name: 'Gantt chart: Procurement schedule' });
  const panel = chart.getByRole('region', { name: 'Where this came from' });
  const due = tasks.getByRole('button', { name: /^Proposals due: 10 Jun 2024/ });
  const shortlist = tasks.getByRole('button', { name: /^Short-list: about 10 Jul 2024/ });
  const talks = tasks.getByRole('button', { name: /^Presentations: about 8 Sep 2024/ });

  await shortlist.click();
  await expect(panel).toContainText('This date is counted from Proposals due.');
  await expect(panel.getByText('Estimated')).toBeVisible();
  await expect(due).toHaveAttribute('data-counted-from', 'true');
  await expect(talks).not.toHaveAttribute('data-counted-from');

  await talks.click();
  await expect(panel).toContainText('This date is counted from Short-list, which is counted from Proposals due.');
  await expect(shortlist).toHaveAttribute('data-counted-from', 'true');
  await expect(due).toHaveAttribute('data-counted-from', 'true');

  await due.click();
  await expect(panel).toContainText('Proposals due: 10 Jun 2024');
  await expect(panel.getByText('Disputed')).toBeVisible();
  await expect(panel).not.toContainText('counted from');
  await expect(shortlist).not.toHaveAttribute('data-counted-from');

  await talks.hover(); // hovering shows the chain too
  await expect(shortlist).toHaveAttribute('data-counted-from', 'true');
  await expect(chart.getByRole('tooltip')).toContainText('Presentations: about 8 Sep 2024');
});

test('a Gantt chart draws a Today line when today is inside its dates, and not when it is not', async ({ page, request }) => {
  await resetChat(request, 'durham');
  await page.clock.setFixedTime(new Date('2024-06-01T12:00:00'));
  const chat = await askChat(page, 'Show the procurement schedule as a Gantt chart');
  const chart = chat.getByRole('figure', { name: 'Chart: Procurement schedule' });
  await expect(chart.getByRole('group', { name: 'Gantt chart: Procurement schedule' })).toBeVisible();
  await expect(chart.getByText('Today', { exact: true })).toBeVisible();

  await page.clock.setFixedTime(new Date('2026-12-04T12:00:00'));
  await page.reload();
  const again = page.getByRole('complementary', { name: 'Chat' }).getByRole('figure', { name: 'Chart: Procurement schedule' });
  await expect(again.getByRole('group', { name: 'Gantt chart: Procurement schedule' })).toBeVisible();
  await expect(again.getByText('Today', { exact: true })).toHaveCount(0);
});

test('a chart with several series has a legend that hides and shows each, keeps one, and a single-series chart has none', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Chart the staff by group');
  const chart = chat.getByRole('figure', { name: 'Chart: Staff by group' });
  const bars = chart.getByRole('group', { name: 'bar chart: Staff by group' });
  const legend = chart.getByRole('list', { name: 'Series' });
  const part = legend.getByRole('button', { name: 'Part-time' });
  await expect(bars.getByRole('button')).toHaveCount(3);

  await part.click();
  await expect(part).toHaveAttribute('aria-pressed', 'false');
  await expect(bars.getByRole('button')).toHaveCount(2);
  await expect(bars.getByRole('button', { name: /^Part-time/ })).toHaveCount(0);
  await part.click();
  await expect(part).toHaveAttribute('aria-pressed', 'true');
  await expect(bars.getByRole('button', { name: 'Part-time, Now: 258 employees' })).toBeVisible();

  await bars.getByRole('button', { name: 'Part-time, Now: 258 employees' }).click(); // hiding the picked series closes its panel
  await expect(chart.getByRole('region', { name: 'Where this came from' })).toBeVisible();
  await part.click();
  await expect(chart.getByRole('region', { name: 'Where this came from' })).toHaveCount(0);
  await part.click();

  await legend.getByRole('button', { name: 'Full-time' }).click();
  await legend.getByRole('button', { name: 'Seasonal' }).click();
  await legend.getByRole('button', { name: 'Part-time' }).click(); // the last one stays
  await expect(legend.getByRole('button', { name: 'Part-time' })).toHaveAttribute('aria-pressed', 'true');
  await expect(bars.getByRole('button')).toHaveCount(1);
});

test('a single-series chart has no legend', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Chart the employees by type');
  const chart = chat.getByRole('figure', { name: 'Chart: Employees by type' });
  await expect(chart.getByRole('button', { name: 'Full-time: 2,459 employees' })).toBeVisible();
  await expect(chart.getByRole('list', { name: 'Series' })).toHaveCount(0);
});
