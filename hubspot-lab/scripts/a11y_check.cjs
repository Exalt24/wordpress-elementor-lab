// LIFESPAN: permanent
// Accessibility check of live pages with axe-core (WCAG 2 A and AA rules) plus a keyboard pass: Tab through the page, press Enter on the first
// accordion button, and report what had focus and whether the focused element drew a visible outline.
//   npm i axe-core            (anywhere; pass the path of its axe.min.js)
//   node hubspot-lab/scripts/a11y_check.cjs <path to axe.min.js> <url> [<url> ...]
// Exit code 1 when axe reports a violation or a focused element has no visible focus style.
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
function pw() {
  try { return require('playwright'); } catch (e) { /* not a local dependency */ }
  return require(path.join(execSync('npm root -g', { encoding: 'utf8' }).trim(), 'playwright'));
}
const [axePath, ...urls] = process.argv.slice(2);
if (!axePath || !urls.length) { console.log('usage: a11y_check.cjs <axe.min.js> <url> [<url> ...]'); process.exit(2); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const b = await pw().chromium.launch({ headless: true });
  let failed = false;
  for (const url of urls) {
    for (const [name, w, h] of [['1280', 1280, 900], ['390', 390, 844]]) {
      const p = await (await b.newContext({ viewport: { width: w, height: h } })).newPage();
      await p.goto(url, { waitUntil: 'networkidle' });
      await sleep(2500);
      await p.addScriptTag({ content: fs.readFileSync(axePath, 'utf8') });
      const res = await p.evaluate(() => axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] } }));
      console.log('%s at %s px: axe %d violations, %d rules passed, %d need review', url, name, res.violations.length, res.passes.length, res.incomplete.length);
      for (const v of res.violations) { failed = true; console.log('  VIOLATION', v.id, v.impact, v.help, v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join(' | ')); }
      for (const v of res.incomplete) console.log('  review', v.id, v.nodes.length, 'node(s)');
      if (name === '1280') {
        // keyboard pass: every stop must show an outline, and Enter on an accordion button must flip aria-expanded
        const stops = [];
        for (let i = 0; i < 40; i++) {
          await p.keyboard.press('Tab');
          await sleep(120);
          const s = await p.evaluate(() => {
            const e = document.activeElement; if (!e || e === document.body) return null;
            const cs = getComputedStyle(e);
            return { tag: e.tagName.toLowerCase(), text: (e.innerText || e.getAttribute('aria-label') || e.name || '').trim().slice(0, 28), outline: cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) >= 2, inView: e.getBoundingClientRect().width > 0 };
          });
          if (s) stops.push(s);
        }
        const noOutline = stops.filter((s) => !s.outline && s.inView);
        console.log('  keyboard: %d stops in 40 Tab presses, %d without a visible outline%s', stops.length, noOutline.length, noOutline.length ? ' -> ' + noOutline.slice(0, 4).map((s) => s.tag + ':' + s.text).join(', ') : '');
        if (noOutline.length) failed = true;
        const btn = p.locator('.faq__button').first();
        if (await btn.count()) {
          await btn.focus();
          const before = await btn.getAttribute('aria-expanded');
          await p.keyboard.press('Enter'); await sleep(300);
          const after = await btn.getAttribute('aria-expanded');
          console.log('  accordion: first button aria-expanded %s -> %s after Enter', before, after);
          if (before === after) failed = true;
        }
      }
      await p.context().close();
    }
  }
  await b.close();
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.log('ERR', String(e).split('\n')[0]); process.exit(1); });
