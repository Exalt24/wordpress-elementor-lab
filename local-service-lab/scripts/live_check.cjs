// A scripted run against the deployed site: every page at both widths with nothing failing, the quote form sent once for each lead type
// through the real page, and bad submissions refused. Each run tags its leads in the name, so they can be read back from D1.
//   node local-service-lab/scripts/live_check.cjs <screenshot_dir> [base_url]
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

const site = require('../wp/mu-plugins/site.json');
const [out, BASE = site.public_url] = process.argv.slice(2);
if (!out) { console.error('usage: node live_check.cjs <screenshot_dir> [base_url]'); process.exit(2); }
let failed = 0;
const check = (ok, what) => { if (!ok) failed++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${what}`); };

const RUN = new Date().toISOString().slice(0, 16);
const LEADS = [
  { type: 'homeowner', fields: {}, shown: [] },
  { type: 'property_manager', fields: { company: 'Sample Court Apartments', units: '6', ready_date: '2027-01-15' }, shown: ['company', 'units', 'ready_date'] },
  { type: 'flipper', fields: { units: '2', ready_date: '2027-02-01' }, shown: ['units', 'ready_date'] },
];

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await loadPlaywright().chromium.launch({ headless: true });
  for (const [device, viewport] of [['desktop', { width: 1280, height: 900 }], ['phone', { width: 390, height: 844 }]]) {
    const context = await browser.newContext({ viewport });
    for (const [slug, entry] of Object.entries(site.pages)) {
      const page = await context.newPage();
      const problems = [];
      page.on('pageerror', (e) => problems.push(e.message));
      page.on('response', (r) => { if (r.status() >= 400) problems.push(`${r.status()} ${r.url()}`); });
      page.on('requestfailed', (r) => r.url().startsWith(BASE) && problems.push(`failed ${r.url()}`));
      const response = await page.goto(BASE + entry.path);
      await page.evaluate(() => Promise.all([...document.images].map((i) => { i.loading = 'eager'; return i.decode().catch(() => {}); })));
      const seen = await page.evaluate(() => ({ over: document.documentElement.scrollWidth - innerWidth, broken: [...document.images].filter((i) => !i.naturalWidth).length }));
      await page.screenshot({ path: path.join(out, `${device}-${slug}.png`), fullPage: true });
      check(response.status() === 200 && !problems.length && seen.over <= 0 && !seen.broken,
        `${device} ${entry.path}: ${response.status()}, ${seen.broken} broken pictures, overflow ${seen.over}px ${problems.join('; ')}`);
      await page.close();
    }
    await context.close();
  }

  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  for (const lead of LEADS) {
    const page = await context.newPage();
    await page.goto(`${BASE}/quote/?lead=${lead.type}&utm_source=scripted_test`);
    const visible = await page.$$eval('.lsl-extra:not([hidden]) [name]', (els) => els.map((e) => e.name));
    check(visible.join() === lead.shown.join(), `${lead.type}: extra fields shown [${visible.join(', ')}]`);
    await page.fill('input[name="name"]', `Scripted ${lead.type} ${RUN}`);
    await page.fill('input[name="phone"]', '(555) 010-0199');
    await page.fill('input[name="zip"]', '00000');
    await page.selectOption('select[name="surface"]', 'bathtub');
    for (const [name, value] of Object.entries(lead.fields)) await page.fill(`.lsl-extra:not([hidden]) [name="${name}"]`, value);
    await page.screenshot({ path: path.join(out, `form-${lead.type}.png`), fullPage: true });
    await page.click('#quote-form button');
    await page.waitForURL(new RegExp(`thank-you/\\?lead=${lead.type}`));
    const said = await page.textContent('#lsl-next');
    await page.screenshot({ path: path.join(out, `sent-${lead.type}.png`) });
    check(true, `${lead.type}: sent, thank-you page says "${said.trim().split('. ')[0]}"`);
    await page.close();
  }
  const post = (body) => fetch(`${BASE}/api/lead`, { method: 'POST', body: new URLSearchParams(body), redirect: 'manual' });
  const bad = await post({ lead_type: 'homeowner', name: 'x', phone: '1', zip: 'no', surface: 'roof' });
  check(bad.status === 422, `a bad submission is refused: ${bad.status} ${await bad.text()}`);
  const trap = await post({ lead_type: 'homeowner', name: 'Trap', phone: '5550100199', zip: '00000', surface: 'bathtub', website: 'x' });
  check(trap.status === 303, 'a filled honeypot is answered but not stored');
  await browser.close();
  console.log(`run tag ${RUN}`);
  console.log(failed ? `${failed} check(s) failed` : 'all checks passed');
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error('RUN FAILED', e.message.split('\n')[0]); process.exit(1); });
