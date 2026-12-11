// Take pictures of what Kiwi TCMS shows after the story has been replayed: the live run with its two failures, the bug, the plan.
//   node scripts/kiwi_screens.cjs docs
'use strict';
const path = require('path');
const fs = require('fs');
const { execSync } = require('child_process');
function loadPlaywright() {
  try { return require('playwright'); } catch (e) { /* not a local dependency */ }
  return require(path.join(execSync('npm root -g', { encoding: 'utf8', timeout: 20000 }).trim(), 'playwright'));
}
const { chromium } = loadPlaywright();
const out = process.argv[2] || 'docs';
fs.mkdirSync(out, { recursive: true });

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.goto('https://localhost:8443/accounts/login/', { waitUntil: 'networkidle' });
  await page.fill('input[name=username]', 'qa');
  await page.fill('input[name=password]', 'qa-lab-only');
  await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle' }), page.click('button[type=submit], input[type=submit]')]);
  const shots = [
    ['kiwi-run-r3-live.png', 'https://localhost:8443/runs/3/'],
    ['kiwi-bug-4.png', 'https://localhost:8443/bugs/4/'],
    ['kiwi-plan.png', 'https://localhost:8443/plan/1/'],
  ];
  for (const [name, url] of shots) {
    await page.goto(url, { waitUntil: 'networkidle' });
    await page.waitForTimeout(1500);
    await page.screenshot({ path: path.join(out, name), fullPage: false });
    console.log(name, page.url());
  }
  await browser.close();
})();
