// Drives the Split Test For Elementor plugin on the local WordPress with scripted visitors, then reads its own statistics screen.
// The test (the two landing pages at /free-design, 50/50, conversion = the thank-you page) is made in the plugin's admin if it is missing.
// Run setup.py --shop first.
//   node funnel-lab/scripts/split_plugin_run.cjs <screenshot_dir>
// Each visitor is a fresh browser context; every fourth one goes on to the thank-you page. The traffic is the script's own.
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

const BASE = 'http://localhost:8087';
const out = process.argv[2];
if (!out) { console.error('usage: node split_plugin_run.cjs <screenshot_dir>'); process.exit(2); }
const VISITORS = 40;
const NAME = 'Free design page test';
const { pages } = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '.pages.json'), 'utf8'));

async function signIn(page) {
  await page.goto(`${BASE}/wp-login.php`);
  await page.fill('#user_login', 'admin');
  await page.fill('#user_pass', 'admin-local-only');
  await page.click('#wp-submit');
  await page.waitForURL(/wp-admin/);
}

async function makeTest(page) {
  await page.goto(`${BASE}/wp-admin/admin.php?page=splittest-for-elementor`);
  if ((await page.locator('#wpbody-content').innerText()).includes(NAME)) return;
  await page.goto(`${BASE}/wp-admin/admin.php?page=splittest-for-elementor&scope=test&action=create`);
  await page.fill('input[name="test-name"]', NAME);
  await page.selectOption('select[name="test-type"]', 'pages');
  await page.fill('input[name="test-uri"]', 'free-design');
  for (const [i, slug, label] of [[0, 'lp-a', 'Version A'], [1, 'lp-b', 'Version B']]) {
    await page.fill(`input[name="test-variation[${i}][name]"]`, label);
    await page.selectOption(`select[name="test-variation[${i}][post-id]"]`, String(pages[slug]));
    await page.fill(`input[name="test-variation[${i}][percentage]"]`, '50');
  }
  await page.selectOption('select[name="test-conversion-page"]', String(pages['thank-you']));
  await page.click('input[type="submit"][value="Save"]');
  await page.waitForLoadState('networkidle');
  console.log('split test created');
}

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await loadPlaywright().chromium.launch({ headless: true });
  const admin = await (await browser.newContext({ viewport: { width: 1300, height: 900 } })).newPage();
  await signIn(admin);
  await makeTest(admin);
  const seen = {};
  const converted = {};
  for (let i = 0; i < VISITORS; i++) {
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.goto(`${BASE}/free-design/`, { waitUntil: 'networkidle' });
    const title = (await page.locator('h1').first().textContent()).trim();
    seen[title] = (seen[title] || 0) + 1;
    if (i % 4 === 0) {
      await page.goto(`${BASE}/thank-you/`, { waitUntil: 'networkidle' });
      converted[title] = (converted[title] || 0) + 1;
    }
    await context.close();
  }
  console.log('shown to the script:', JSON.stringify(seen));
  console.log('sent on to thank-you:', JSON.stringify(converted));
  const page = admin;
  await page.goto(`${BASE}/wp-admin/admin.php?page=splittest-for-elementor`);
  const link = await page.locator('a[href*="scope=statistics"]').first().getAttribute('href');
  await page.goto(new URL(link, `${BASE}/wp-admin/`).href);
  console.log('plugin statistics:', (await page.locator('#wpbody-content').innerText()).replace(/\s+/g, ' ').slice(0, 600));
  await page.screenshot({ path: path.join(out, 'split-test-statistics.png'), fullPage: true });
  await browser.close();
})().catch((e) => { console.error('RUN FAILED', e.message); process.exit(1); });
