// Reads a rendered web page (a Lovable preview or any site) and writes what a rebuild needs: the section list with copy, fonts, colours,
// images and links, plus full page screenshots at desktop and phone width, with the scroll animations already played.
// Usage: node scripts/extract_design.cjs <url> <out_dir>
const fs = require('fs');
const path = require('path');
const { chromium } = require('C:/Users/' + process.env.USERNAME + '/AppData/Roaming/npm/node_modules/playwright');
// A preview that needs a login (a Lovable project preview does) is read through a browser that is already signed in: pass --cdp http://127.0.0.1:<port>
// and the script opens its own tab in that browser instead of starting one.
const args = process.argv.slice(2).filter((a, i, all) => a !== '--cdp' && all[i - 1] !== '--cdp');
const cdp = process.argv.includes('--cdp') ? process.argv[process.argv.indexOf('--cdp') + 1] : null;
const [url, out] = args;
if (!url || !out) { console.error('usage: node scripts/extract_design.cjs <url> <out_dir> [--cdp http://127.0.0.1:9222]'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });

async function settle(p) {
  // play the fade in on scroll animations: walk down the page in viewport steps, then back to the top
  const h = await p.evaluate(() => document.documentElement.scrollHeight);
  for (let y = 0; y < h; y += 300) { await p.evaluate((yy) => window.scrollTo(0, yy), y); await p.waitForTimeout(120); }
  await p.evaluate(() => window.scrollTo(0, 0));
  await p.waitForTimeout(800);
}

(async () => {
  const b = cdp ? await chromium.connectOverCDP(cdp) : await chromium.launch({ headless: true });
  for (const [name, w, hgt, dsf] of [['desktop', 1280, 900, 1], ['phone', 390, 844, 2]]) {
    const ctx = cdp ? b.contexts()[0] : await b.newContext({ viewport: { width: w, height: hgt }, deviceScaleFactor: dsf });
    const p = await ctx.newPage();
    if (cdp) await p.setViewportSize({ width: w, height: hgt });
    await p.goto(url, { waitUntil: 'load', timeout: 60000 });
    await p.waitForTimeout(1500);
    await settle(p);
    await p.screenshot({ path: path.join(out, `lovable_${name}.png`), fullPage: true });
    if (name === 'desktop') {
      const spec = await p.evaluate(() => {
        const cs = (e) => getComputedStyle(e);
        const px = (v) => Math.round(parseFloat(v));
        const text = (e) => (e.innerText || '').replace(/\s+/g, ' ').trim();
        const kids = (root) => {
          // the readable blocks of a section in document order: headings, paragraphs, links that look like buttons, images, form fields
          const items = [];
          const walk = (el) => {
            for (const c of el.children) {
              const t = c.tagName.toLowerCase();
              const s = cs(c);
              if (s.display === 'none' || s.visibility === 'hidden') continue;
              if (/^h[1-6]$/.test(t)) items.push({ kind: 'heading', level: t, text: text(c), size: px(s.fontSize), weight: s.fontWeight, family: s.fontFamily.split(',')[0].replace(/["']/g, ''), color: s.color, align: s.textAlign });
              else if (t === 'p') items.push({ kind: 'text', text: text(c), size: px(s.fontSize), color: s.color, align: s.textAlign });
              else if (t === 'img') items.push({ kind: 'image', src: c.currentSrc || c.src, alt: c.alt, w: c.naturalWidth, h: c.naturalHeight, radius: s.borderRadius });
              else if (t === 'a' || t === 'button') { if (text(c)) items.push({ kind: 'button', text: text(c), href: c.getAttribute('href') || '', bg: s.backgroundColor, color: s.color, radius: s.borderRadius, size: px(s.fontSize), weight: s.fontWeight, border: s.border }); }
              else if (t === 'input' || t === 'textarea' || t === 'select') items.push({ kind: 'field', tag: t, type: c.type, placeholder: c.placeholder || '', name: c.name || c.id || '' });
              else if (t === 'label') items.push({ kind: 'label', text: text(c) });
              else if (t === 'li') items.push({ kind: 'li', text: text(c) });
              else if (t === 'svg') { /* icons are skipped, they are not copy */ }
              else {
                const hasBlockKids = c.children.length > 0;
                const grid = s.display === 'grid' || (s.display === 'flex' && s.flexDirection === 'row');
                if (grid && c.children.length > 1) items.push({ kind: 'row', gap: s.gap, cols: [...c.children].map((col) => ({ bg: cs(col).backgroundColor, radius: cs(col).borderRadius, shadow: cs(col).boxShadow, padding: cs(col).padding, items: kids(col) })) });
                else if (hasBlockKids) walk(c);
                else if (text(c)) items.push({ kind: 'text', text: text(c), size: px(s.fontSize), color: s.color, align: s.textAlign, tag: t });
              }
            }
          };
          walk(root);
          return items;
        };
        const sections = [...document.querySelectorAll('header, nav, main > *, section, footer')]
          .filter((e, i, a) => !a.some((o) => o !== e && o.contains(e) && ['SECTION', 'MAIN', 'HEADER', 'FOOTER'].includes(o.tagName) && o.tagName !== 'MAIN'))
          .map((e) => {
            const s = cs(e), r = e.getBoundingClientRect();
            return { tag: e.tagName.toLowerCase(), id: e.id || '', bg: s.backgroundColor, bgImage: s.backgroundImage === 'none' ? '' : s.backgroundImage.slice(0, 200), padding: s.padding, height: Math.round(r.height), items: kids(e) };
          });
        const body = cs(document.body);
        const fonts = [...new Set([...document.querySelectorAll('h1,h2,h3,p,a,button,body')].map((e) => cs(e).fontFamily.split(',')[0].replace(/["']/g, '')))];
        const hover = [...document.styleSheets].flatMap((sh) => { try { return [...sh.cssRules]; } catch { return []; } }).map((r) => r.cssText).filter((t) => /:hover|@keyframes|animation|transition/.test(t)).slice(0, 40);
        return { title: document.title, bodyBg: body.backgroundColor, bodyColor: body.color, fonts, hoverAndMotionRules: hover, sections };
      });
      fs.writeFileSync(path.join(out, 'design_spec.json'), JSON.stringify(spec, null, 2));
      // the images the page uses, saved next to the spec
      const imgs = await p.evaluate(() => [...new Set([...document.images].map((i) => i.currentSrc || i.src).filter(Boolean))]);
      fs.mkdirSync(path.join(out, 'assets'), { recursive: true });
      for (const [i, src] of imgs.entries()) {
        try {
          const r = await ctx.request.get(src);
          const ext = (r.headers()['content-type'] || 'image/jpeg').split('/')[1].split(';')[0].replace('jpeg', 'jpg');
          fs.writeFileSync(path.join(out, 'assets', `img${i + 1}.${ext}`), await r.body());
          console.log('asset', i + 1, src.slice(0, 90), '->', `img${i + 1}.${ext}`);
        } catch (e) { console.log('asset failed', src.slice(0, 80), String(e).slice(0, 80)); }
      }
      console.log('sections', spec.sections.length, 'fonts', spec.fonts.join(' | '));
    }
    const over = await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
    console.log(name, 'horizontal overflow:', over);
    if (cdp) await p.close(); else await ctx.close();
  }
  if (cdp) process.exit(0); else await b.close();
})();
