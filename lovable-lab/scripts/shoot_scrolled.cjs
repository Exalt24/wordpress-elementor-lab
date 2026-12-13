// Full page screenshots at desktop and phone width with the scroll animations played first (a plain full page shot of a page whose sections fade in
// on scroll shows them empty), and one hover frame: the first card of the page with the pointer on it.
// Usage: node lovable-lab/scripts/shoot_scrolled.cjs <out_dir> <url> [prefix]
const { chromium } = require('C:/Users/' + process.env.USERNAME + '/AppData/Roaming/npm/node_modules/playwright');
const [out, url, prefix = 'live'] = process.argv.slice(2);
if (!out || !url) { console.error('usage: node shoot_scrolled.cjs <out_dir> <url> [prefix]'); process.exit(2); }
(async () => {
  const b = await chromium.launch({ headless: true });
  for (const [name, w, h, dsf] of [['desktop', 1280, 900, 1], ['phone', 390, 844, 2]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dsf });
    const p = await ctx.newPage();
    await p.goto(url, { waitUntil: 'load' });
    await p.waitForTimeout(1200);
    const total = await p.evaluate(() => document.documentElement.scrollHeight);
    for (let y = 0; y < total; y += 300) { await p.evaluate((yy) => window.scrollTo(0, yy), y); await p.waitForTimeout(120); }
    await p.evaluate(() => window.scrollTo(0, 0));
    await p.waitForTimeout(900);
    console.log(name, 'horizontal overflow:', await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth));
    const wide = await p.evaluate(() => [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 1).slice(0, 6)
      .map((e) => e.tagName.toLowerCase() + '.' + String(e.className).split(' ').slice(0, 3).join('.') + ' right=' + Math.round(e.getBoundingClientRect().right)));
    if (wide.length) console.log(name, 'wider than the screen:', wide.join(' | '));
    await p.screenshot({ path: `${out}/${prefix}_${name}.png`, fullPage: true });
    if (name === 'desktop') {
      const card = p.locator('.crumb-card').first();
      if (await card.count()) {
        await card.scrollIntoViewIfNeeded();
        const before = await card.evaluate((e) => getComputedStyle(e).transform);
        await card.hover();
        await p.waitForTimeout(900);
        const after = await card.evaluate((e) => getComputedStyle(e).transform);
        const imgScale = await card.locator('img').evaluate((e) => getComputedStyle(e).transform);
        console.log('card transform before:', before, 'after hover:', after, 'image after hover:', imgScale);
        await p.screenshot({ path: `${out}/${prefix}_hover.png` });
      }
    }
    await ctx.close();
  }
  await b.close();
})();
