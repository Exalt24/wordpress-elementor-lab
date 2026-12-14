// LIFESPAN: permanent
// Two screenshots for the README, taken in one short headless session, no sign in needed (both pages are public):
//   node scripts/shot.cjs docs
// docs/team-news.png is the Team news page on site 1 after the feed fix; docs/site-2-banner.png is a post on site 2 with the shared banner.
// Each page is read once its own content is on screen (a short poll on the text or the image), never after a fixed wait.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'C:/Users/' + process.env.USERNAME + '/AppData/Roaming/npm/node_modules/playwright');
const dir = process.argv[2] || 'docs';

(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1100, height: 700 } });
  const p = await ctx.newPage();
  try {
    // the artwork is changed once at the publisher, so both pages show the new image
    await fetch('http://localhost:8200/admin/banner', { method: 'POST', body: JSON.stringify({ version: 'v2' }) });
    await p.goto('http://localhost:8191/team-news/', { waitUntil: 'domcontentloaded' });
    await p.waitForFunction(() => document.body.innerText.includes('Aviation team'), null, { timeout: 10000, polling: 250 });
    await p.screenshot({ path: dir + '/team-news.png', fullPage: true });
    await p.goto('http://localhost:8192/?p=1', { waitUntil: 'domcontentloaded' });
    await p.waitForFunction(() => [...document.images].some((i) => i.src.includes('promo.png') && i.complete && i.naturalWidth > 0), null, { timeout: 10000, polling: 250 });
    await p.screenshot({ path: dir + '/site-2-banner.png' });
    console.log('saved both in', dir);
  } catch (e) {
    console.error('FAILED', e.message);
    console.error('on screen:', (await p.evaluate(() => document.body.innerText)).slice(0, 500));
    process.exitCode = 1;
  }
  await browser.close();
})();
