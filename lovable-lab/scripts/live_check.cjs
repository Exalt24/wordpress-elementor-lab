// A scripted run against the deployed bakery page: both widths render with nothing failing, and one tagged message reaches the database.
//   node lovable-lab/scripts/live_check.cjs <screenshot_dir> [base_url]
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

const [out, BASE = 'https://crumb-and-co-bakery.pages.dev'] = process.argv.slice(2);
if (!out) { console.error('usage: node live_check.cjs <screenshot_dir> [base_url]'); process.exit(2); }
let failed = 0;
const check = (ok, what) => { if (!ok) failed++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${what}`); };

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await loadPlaywright().chromium.launch({ headless: true });
  for (const [device, viewport] of [['desktop', { width: 1280, height: 900 }], ['phone', { width: 390, height: 844 }]]) {
    // Reduced motion, so the full page picture is not taken half way through the scroll animations.
    const context = await browser.newContext({ viewport, reducedMotion: 'reduce' });
    const page = await context.newPage();
    const problems = [];
    page.on('pageerror', (e) => problems.push(e.message));
    page.on('response', (r) => { if (r.status() >= 400) problems.push(`${r.status()} ${r.url()}`); });
    page.on('requestfailed', (r) => r.url().startsWith(BASE) && problems.push(`failed ${r.url()}`));
    const response = await page.goto(BASE);
    // Images below the fold load on scroll, so walk down the page before asking which are broken.
    for (let y = 0; y < (await page.evaluate(() => document.body.scrollHeight)); y += 600) await page.mouse.wheel(0, 600);
    await page.evaluate(() => Promise.all([...document.images].map((i) => { i.loading = 'eager'; return i.decode().catch(() => {}); })));
    const seen = await page.evaluate(() => ({ over: document.documentElement.scrollWidth - innerWidth, images: document.images.length, broken: [...document.images].filter((i) => !i.naturalWidth).length }));
    await page.screenshot({ path: path.join(out, `bakery-${device}.png`), fullPage: true });
    check(response.status() === 200 && !problems.length && seen.over <= 0 && seen.images && !seen.broken,
      `${device}: ${response.status()}, ${seen.images} images, ${seen.broken} broken, overflow ${seen.over}px ${problems.join('; ')}`);
    if (device === 'desktop') {
      await page.fill('input[name="your-name"]', 'Scripted Test');
      await page.fill('input[name="your-email"]', 'scripted-test@example.com');
      await page.fill('textarea[name="your-message"]', 'Scripted check of the contact form.');
      await page.click('.crumb-form input[type="submit"]');
      await page.waitForURL(/sent=1/);
      check(true, 'message sent, back at the form');
    }
    await context.close();
  }
  const bad = await fetch(`${BASE}/api/message`, { method: 'POST', body: new URLSearchParams({ 'your-name': 'x', 'your-email': 'nope', 'your-message': 'x' }) });
  check(bad.status === 422, 'a bad email is refused with 422');
  await browser.close();
  console.log(failed ? `${failed} check(s) failed` : 'all checks passed');
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error('RUN FAILED', e.message.split('\n')[0]); process.exit(1); });
