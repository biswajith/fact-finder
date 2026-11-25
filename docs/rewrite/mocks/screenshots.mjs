// Takes the mock screenshots at 1440x900. Start the mock first:  npm --prefix web run mock -- --port 5181
// Needs Playwright with a Chromium; point PLAYWRIGHT_DIR at an installed `playwright` package if it is not resolvable.
//   PLAYWRIGHT_DIR=/path/to/node_modules/playwright node docs/rewrite/mocks/screenshots.mjs [name-filter]
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_DIR ?? 'playwright');
const base = process.env.MOCK_URL ?? 'http://localhost:5181';
const out = dirname(fileURLToPath(import.meta.url));
const only = process.argv[2] ?? '';

/** Each shot: a file name, a path, and what to do on the page before the picture. */
const shots = [
  ['01-bids-list', '/'],
  ['01-bid-home-intake', '/bids/transit-hub-cctv'],
  ['02-intake-documents', '/bids/transit-hub-cctv/intake', async (p) => { await p.waitForTimeout(9000); }],
  ['02-intake-speakers', '/bids/transit-hub-cctv/intake', async (p) => { await toSpeakers(p); }],
  ['02-intake-review', '/bids/transit-hub-cctv/intake', async (p) => { await toSpeakers(p); await toReview(p); }],
  ['03-facts-a-list', '/bids/durham/facts?v=a'],
  ['03-facts-a-detail', '/bids/durham/facts?v=a&fact=f_00301ff043'],
  ['03-facts-a-detail-chat', '/bids/durham/facts?v=a&fact=f_00301ff043&chat=1'],
  ['03-facts-b-detail', '/bids/durham/facts?v=b&fact=f_00301ff043'],
  ['03-facts-b-list-chat', '/bids/durham/facts?v=b&chat=1'],
  ['04-overview', '/bids/durham/overview'],
  ['05-values', '/bids/durham/values?show=other'],
  ['06-conflicts', '/bids/durham/conflicts?origin=ladder'],
  ['06-conflicts-key', '/bids/durham/conflicts?origin=key'],
  ['07-changes', '/bids/durham/changes'],
  ['07-developer', '/bids/durham/dev?tab=report'],
];

async function toSpeakers(p) {
  await p.waitForTimeout(9000);
  const accept = p.getByRole('button', { name: /Accept \d+ suggestions/ });
  if (await accept.count()) await accept.click();
  await p.waitForTimeout(600);
  await p.getByRole('button', { name: /Next: speakers/ }).click();
  await p.waitForTimeout(600);
}

async function toReview(p) {
  // Place every speaker on the side the model proposed, confirm each call, then go on.
  for (const tab of await p.getByRole('tab').all()) {
    await tab.click();
    const use = p.getByRole('button', { name: /Use all suggestions/ });
    if (await use.count() && (await use.isEnabled())) await use.click();
    for (const group of await p.getByRole('radiogroup').all()) {
      if ((await group.getByRole('radio', { checked: true }).count()) === 0) await group.getByRole('radio', { name: 'Buyer' }).click();
    }
    const confirm = p.getByRole('button', { name: /Confirm speakers/ });
    if (await confirm.count()) await confirm.click();
    await p.waitForTimeout(300);
  }
  await p.getByRole('button', { name: /Next: review/ }).click();
  await p.waitForTimeout(4500); // let the toasts go
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
for (const [name, path, prep] of shots) {
  if (only && !name.includes(only)) continue;
  await page.goto(base + path);
  await page.waitForTimeout(800);
  if (prep) await prep(page);
  await page.screenshot({ path: join(out, `${name}.png`) });
  console.log('saved', name);
}
await browser.close();
