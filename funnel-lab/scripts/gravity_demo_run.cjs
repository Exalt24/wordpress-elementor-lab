// Sends labelled test entries to the Gravity Forms lead form on a demo site and checks its conditional fields on the way.
// Import funnel-lab/gravity-form.json there first and put [gravityform id="N"] on a page.
//   node funnel-lab/scripts/gravity_demo_run.cjs <screenshot_dir> <form_page_url>
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

const [out, url] = process.argv.slice(2);
if (!url) { console.error('usage: node gravity_demo_run.cjs <screenshot_dir> <form_page_url>'); process.exit(2); }
const ENTRIES = [['a', 'kitchen'], ['a', 'bathroom'], ['b', 'both'], ['b', 'kitchen']];
const SHOWN = { kitchen: ['Kitchen layout'], bathroom: ['Bathroom change'], both: ['Kitchen layout', 'Bathroom change'] };

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await loadPlaywright().chromium.launch({ headless: true });
  let failed = 0;
  for (const [i, [variant, room]] of ENTRIES.entries()) {
    const context = await browser.newContext({ viewport: { width: 1000, height: 900 } });
    const page = await context.newPage();
    await page.goto(`${url}?v=${variant}&utm_source=scripted_test&utm_medium=demo&utm_campaign=gravity`, { waitUntil: 'networkidle' });
    const form = page.locator('.gform_wrapper');
    const sample = { Name: `Scripted Test ${i + 1}`, Email: `scripted-gravity-${i + 1}@example.org`, Postcode: '0000 AA' };
    for (const [label, value] of Object.entries(sample)) await form.getByLabel(label).fill(value);
    await form.getByLabel('Which room?').selectOption(room);
    const shown = [];
    for (const label of ['Kitchen layout', 'Bathroom change']) {
      const group = form.getByRole('group', { name: label });
      if (await group.isVisible()) {
        shown.push(label);
        await group.getByRole('radio').first().check();
      }
    }
    const ok = shown.join() === SHOWN[room].join();
    if (!ok) failed++;
    console.log(`${ok ? 'PASS' : 'FAIL'}  entry ${i + 1}: version ${variant}, room ${room}, extra questions shown: ${shown.join(' + ')}`);
    if (room === 'both') await form.screenshot({ path: path.join(out, 'gravity-form-filled.png') });
    await form.getByRole('button', { name: 'Request my free design' }).click();
    await page.getByText('Thank you, your request is in.').waitFor({ timeout: 10000 }).catch(async (e) => {
      await page.screenshot({ path: path.join(out, 'gravity-failed.png'), fullPage: true });
      throw e;
    });
    await context.close();
  }
  await browser.close();
  console.log(failed ? `${failed} check(s) failed` : `${ENTRIES.length} entries sent`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error('RUN FAILED', e.message.split('\n')[0]); process.exit(1); });
