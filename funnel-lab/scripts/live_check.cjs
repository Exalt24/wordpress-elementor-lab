// A scripted run against the deployed funnel. Every visit and lead it creates is tagged utm_source=scripted_test, so the report can leave
// them out (scripts/report.py --exclude scripted_test). The traffic is the script's own and says nothing about which page converts better.
//   node funnel-lab/scripts/live_check.cjs <screenshot_dir> [base_url]
// Exit 0: every check passed. The rows it reports as stored are read back separately from D1.
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

const [out, BASE = 'https://tidewell-funnel.pages.dev'] = process.argv.slice(2);
if (!out) { console.error('usage: node live_check.cjs <screenshot_dir> [base_url]'); process.exit(2); }
const TAG = 'utm_source=scripted_test';
const SPLIT_VISITS = 200;
let failed = 0;
const check = (ok, what) => { if (!ok) failed++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${what}`); };

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const { chromium } = loadPlaywright();
  const browser = await chromium.launch({ headless: true });

  const views = [['desktop', { width: 1280, height: 900 }], ['phone', { width: 390, height: 844 }]];
  const pages = [['home', '/'], ['bathrooms', '/bathrooms/'], ['lp-a', '/free-design', 'a'], ['lp-b', '/free-design', 'b'], ['thank-you', '/thank-you/']];
  for (const [device, viewport] of views) {
    for (const [name, url, variant] of pages) {
      const context = await browser.newContext({ viewport });
      if (variant) await context.addCookies([{ name: 'tw_v', value: variant, url: BASE }]);
      const page = await context.newPage();
      const problems = [];
      page.on('pageerror', (e) => problems.push(e.message));
      page.on('response', (r) => { if (r.status() >= 400) problems.push(`${r.status()} ${r.url()}`); });
      // GA4 and Clarity beacons are cut off when the page closes, so only this site's own files count.
      page.on('requestfailed', (r) => r.url().startsWith(BASE) && problems.push(`failed ${r.url()} ${r.failure()?.errorText}`));
      const response = await page.goto(`${BASE}${url}?${TAG}`);
      await page.evaluate(() => Promise.all([...document.images].map((i) => i.decode().catch(() => {}))));
      const seen = await page.evaluate(() => ({ over: document.documentElement.scrollWidth - innerWidth, broken: [...document.images].filter((i) => !i.naturalWidth).length, h1: document.querySelector('h1')?.textContent.trim() }));
      await page.screenshot({ path: path.join(out, `${name}-${device}.png`), fullPage: true });
      check(response.status() === 200 && !problems.length && seen.over <= 0 && !seen.broken, `${name} on ${device}: "${seen.h1}", ${response.status()}, overflow ${seen.over}px, broken images ${seen.broken}${problems.length ? ', ' + [...new Set(problems.map((p) => p.replace(BASE, '')))].slice(0, 4).join('; ') : ''}`);
      await context.close();
    }
  }

  const counts = { a: 0, b: 0 };
  for (let i = 0; i < SPLIT_VISITS; i += 10) {
    await Promise.all(Array.from({ length: 10 }, async () => {
      const r = await fetch(`${BASE}/free-design?${TAG}`);
      counts[r.headers.get('x-page-variant')]++;
      await r.arrayBuffer();
    }));
  }
  check(counts.a + counts.b === SPLIT_VISITS && counts.a >= 70 && counts.b >= 70, `${SPLIT_VISITS} new visitors split a=${counts.a} b=${counts.b}`);

  const held = [];
  for (let i = 0; i < 20; i++) {
    const r = await fetch(`${BASE}/free-design`, { headers: { Cookie: 'tw_v=b' } });
    held.push(r.headers.get('x-page-variant'));
    await r.arrayBuffer();
  }
  check(held.every((v) => v === 'b'), '20 returns with the b cookie all got b');

  // Two real form submissions per version: straight from a tagged link, and from the home page first (the tag travels in the cookie).
  let n = 0;
  for (const variant of ['a', 'b']) {
    for (const route of ['direct', 'via-home']) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
      await context.addCookies([{ name: 'tw_v', value: variant, url: BASE }]);
      const page = await context.newPage();
      if (route === 'direct') await page.goto(`${BASE}/free-design?${TAG}&utm_medium=check&utm_campaign=direct`);
      else {
        await page.goto(`${BASE}/?${TAG}&utm_medium=check&utm_campaign=via-home`);
        await page.click('a.elementor-button[href="/free-design"]');
        await page.waitForURL(/free-design/);
      }
      await page.fill('input[name="name"]', `Scripted Test ${++n}`);
      await page.fill('input[name="email"]', `scripted-test-${n}@example.com`);
      await page.fill('input[name="postcode"]', '0000 AA');
      await page.selectOption('select[name="room"]', variant === 'a' ? 'kitchen' : 'bathroom');
      await page.click('.tw-form button[type="submit"]');
      await page.waitForURL(/thank-you/);
      const reached = new URL(page.url());
      check(reached.searchParams.get('v') === variant, `lead ${n}: version ${variant}, ${route}, reached ${reached.pathname}${reached.search}`);
      await context.close();
    }
  }

  const post = (fields) => fetch(`${BASE}/api/lead`, { method: 'POST', redirect: 'manual', body: new URLSearchParams({ name: 'Scripted Test', email: 'scripted-test@example.com', postcode: '0000 AA', room: 'both', variant: 'a', utm_source: 'scripted_test', ...fields }) });
  check((await post({ email: 'not-an-address' })).status === 422, 'a bad email is refused with 422');
  check((await post({ variant: 'z' })).status === 422, 'an unknown version is refused with 422');
  check((await post({ website: 'http://spam.example' })).status === 303, 'a filled honeypot gets the usual redirect (and must not be stored)');

  await browser.close();
  console.log(failed ? `${failed} check(s) failed` : 'all checks passed');
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error('RUN FAILED', e.message); process.exit(1); });
