// Runs the QA-101 test cases against one environment and writes results.json plus evidence files.
//   node checks/run_checks.cjs <env name> <base url> <out dir>
// Each case in suite/QA-101-cases.json has a function here with the same id. A case is PASSED only when every
// part of it held; the detail line says which part did not, with the address and the value read.
'use strict';
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch (e) { /* not a local dependency */ }
  const root = execSync('npm root -g', { encoding: 'utf8', timeout: 20000 }).trim();
  return require(path.join(root, 'playwright'));
}
const { chromium, devices } = loadPlaywright();

const [envName, BASE, OUT] = process.argv.slice(2);
if (!envName || !BASE || !OUT) { console.error('usage: node run_checks.cjs <env> <base url> <out dir>'); process.exit(2); }
fs.mkdirSync(OUT, { recursive: true });

const approved = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'suite', 'approved_text.json'), 'utf8'));
const caseDefs = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'suite', 'QA-101-cases.json'), 'utf8')).cases;
const VIEWPORTS = {
  desktop: { name: 'desktop-1280', viewport: { width: 1280, height: 800 } },
  tablet: { name: 'tablet-768', ...devices['iPad Mini'] },
  phone: { name: 'phone-390', ...devices['iPhone 13'] },
};
const ALL_PAGES = approved.pages.flatMap(p => [{ key: p.key, lang: 'en', url: p.en }, { key: p.key, lang: 'pt', url: p.pt }]);
const norm = s => s.replace(/\s+/g, ' ').trim();

function save(name, content) { const f = path.join(OUT, name); fs.writeFileSync(f, content); return name; }

async function getText(request, url) {
  const r = await request.get(BASE + url, { maxRedirects: 5 });
  return { status: r.status(), body: await r.text(), url: r.url() };
}

const cases = {
  async 'TC-01'({ request }) {
    const bad = [];
    for (const [lang, url, h1] of [['en', approved.pages[1].en, approved.h1.treatment_en], ['pt', approved.pages[1].pt, approved.h1.treatment_pt]]) {
      const r = await getText(request, url);
      const h1s = [...r.body.matchAll(/<h1[^>]*>([\s\S]*?)<\/h1>/g)].map(m => norm(m[1].replace(/<[^>]+>/g, '')));
      if (r.status !== 200) bad.push(`${url} answered ${r.status}`);
      else if (h1s.length !== 1) bad.push(`${url} has ${h1s.length} h1 headings`);
      else if (h1s[0] !== h1) bad.push(`${url} h1 reads "${h1s[0]}", expected "${h1}"`);
    }
    return { pass: bad.length === 0, detail: bad.join('; ') || 'both pages 200 with the right single h1' };
  },
  async disclaimer(lang, { request }) {
    const url = approved.pages[1][lang];
    const r = await getText(request, url);
    const text = norm(r.body.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' '));
    const want = norm(approved.disclaimer[lang]);
    const count = text.split(want).length - 1;
    return { pass: count === 1, detail: count === 1 ? `approved ${lang} wording found once on ${url}` : `approved ${lang} wording found ${count} times on ${url} (expected 1)` };
  },
  async 'TC-02'(c) { return cases.disclaimer('en', c); },
  async 'TC-03'(c) { return cases.disclaimer('pt', c); },
  async 'TC-04'({ browser }) {
    const bad = []; const evidence = [];
    for (const vp of Object.values(VIEWPORTS)) {
      const ctx = await browser.newContext({ ...vp, viewport: vp.viewport });
      const page = await ctx.newPage();
      for (const lang of ['en', 'pt']) {
        const url = approved.pages[1][lang];
        await page.goto(BASE + url, { waitUntil: 'networkidle' });
        const want = norm(approved.disclaimer[lang]).slice(0, 40);
        const info = await page.evaluate((want) => {
          // the innermost element holding the wording, so a font size set on the paragraph is the one measured (the break check found the outer blockquote being measured first)
          const hits = [...document.querySelectorAll('blockquote, p')].filter(e => (e.textContent || '').replace(/\s+/g, ' ').includes(want));
          const bq = hits.find(e => !hits.some(o => o !== e && e.contains(o)));
          if (!bq) return { found: false };
          const cs = getComputedStyle(bq); const r = bq.getBoundingClientRect();
          if (!bq.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return { found: true, display: 'none', visibility: 'hidden', font: parseFloat(cs.fontSize), left: 0, right: 0, top: 0, ctaTop: null, width: innerWidth };
          const links = [...document.querySelectorAll('main a, article a, .content a, #body-wrapper a')].filter(a => /contact/i.test(a.getAttribute('href') || ''));
          const cta = links.length ? links[links.length - 1].getBoundingClientRect() : null;
          return { found: true, display: cs.display, visibility: cs.visibility, font: parseFloat(cs.fontSize), left: r.left, right: r.right, top: r.top + scrollY, ctaTop: cta ? cta.top + scrollY : null, width: innerWidth };
        }, want);
        const label = `${vp.name}/${lang}`;
        if (!info.found) bad.push(`${label}: disclaimer not on the page`);
        else {
          if (info.display === 'none' || info.visibility === 'hidden') bad.push(`${label}: hidden`);
          if (info.font < 14) bad.push(`${label}: font ${info.font}px under 14`);
          if (info.left < -1 || info.right > info.width + 1) bad.push(`${label}: outside the ${info.width}px width`);
          if (info.ctaTop !== null && info.top > info.ctaTop) bad.push(`${label}: after the contact link`);
        }
        const shot = `TC-04-${vp.name}-${lang}.png`;
        await page.screenshot({ path: path.join(OUT, shot), fullPage: true });
        evidence.push(shot);
      }
      await ctx.close();
    }
    return { pass: bad.length === 0, detail: bad.join('; ') || 'visible, 14 px or more, inside the width, before the contact link at all three widths in both languages', evidence };
  },
  async 'TC-05'({ request }) {
    const hits = [];
    for (const p of ALL_PAGES) {
      const r = await getText(request, p.url);
      const main = r.body.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<svg[\s\S]*?<\/svg>/g, ' ').replace(/<[^>]+>/g, ' ');
      for (const re of approved.forbidden[p.lang]) { const m = main.match(new RegExp(re, 'i')); if (m) hits.push(`${p.url} contains "${m[0]}"`); }
    }
    return { pass: hits.length === 0, detail: hits.join('; ') || 'no cure, guarantee, miracle or 100 percent wording on any of the six pages' };
  },
  async 'TC-06'({ browser, request }) {
    const ctx = await browser.newContext({ viewport: VIEWPORTS.desktop.viewport });
    const page = await ctx.newPage(); const bad = []; const evidence = [];
    for (const p of approved.pages) {
      for (const [from, to] of [['en', 'pt'], ['pt', 'en']]) {
        await page.goto(BASE + p[from], { waitUntil: 'networkidle' });
        const links = await page.$$eval('.langswitcher a', as => as.map(a => ({ href: a.getAttribute('href'), text: a.textContent.trim() })));
        if (!links.length) { bad.push(`${p[from]} has no language switcher`); continue; }
        const target = links.find(l => (l.href || '').startsWith('/' + to));
        if (!target) { bad.push(`${p[from]} switcher has no ${to} link (has: ${links.map(l => l.href).join(', ')})`); continue; }
        const r = await getText(request, target.href);
        if (r.status !== 200) bad.push(`${p[from]} -> ${target.href} answered ${r.status}`);
        else if (target.href !== p[to]) bad.push(`${p[from]} switcher lands on ${target.href}, expected ${p[to]}`);
        else if (!new RegExp(`<html lang="${to}"`).test(r.body)) bad.push(`${target.href} is not html lang ${to}`);
      }
    }
    await page.goto(BASE + approved.pages[1].en, { waitUntil: 'networkidle' });
    const shot = 'TC-06-treatment-en-header.png';
    await page.screenshot({ path: path.join(OUT, shot), clip: { x: 0, y: 0, width: 1280, height: 160 } });
    evidence.push(shot);
    await ctx.close();
    return { pass: bad.length === 0, detail: bad.join('; ') || 'switcher on all six pages, each lands on the translated page with the right html lang', evidence };
  },
  async 'TC-07'({ request }) {
    const bad = []; const titles = {}; const descs = {};
    for (const p of ALL_PAGES) {
      const r = await getText(request, p.url);
      const lang = (r.body.match(/<html lang="([^"]*)"/) || [])[1];
      const title = norm((r.body.match(/<title>([\s\S]*?)<\/title>/) || [])[1] || '');
      const desc = (r.body.match(/<meta name="description" content="([^"]*)"/) || [])[1] || '';
      if (lang !== p.lang) bad.push(`${p.url} html lang is "${lang}"`);
      if (!title) bad.push(`${p.url} has no title`);
      if (desc.length < 50) bad.push(`${p.url} description is ${desc.length} characters`);
      (titles[p.key] ||= {})[p.lang] = title; (descs[p.key] ||= {})[p.lang] = desc;
      const navText = [...r.body.matchAll(/<nav[\s\S]*?<\/nav>/g)].map(m => m[0].replace(/<[^>]+>/g, ' ')).join(' ');
      for (const label of approved.menu[p.lang]) if (!norm(navText).includes(label)) bad.push(`${p.url} menu is missing "${label}"`);
    }
    for (const key of Object.keys(titles)) {
      if (titles[key].en === titles[key].pt) bad.push(`${key}: same title in both languages`);
      if (descs[key].en === descs[key].pt) bad.push(`${key}: same description in both languages`);
    }
    return { pass: bad.length === 0, detail: bad.join('; ') || 'html lang, title, description and menu right on all six pages' };
  },
  async 'TC-08'({ request }) {
    const bad = []; const seen = new Map();
    for (const p of ALL_PAGES) {
      const r = await getText(request, p.url);
      for (const m of r.body.matchAll(/<a\b[^>]*\bhref="([^"#]+)"/g)) {
        const href = m[1];
        if (/^(mailto:|tel:|javascript:)/.test(href) || /^https?:\/\//.test(href) && !href.startsWith(BASE)) continue;
        const local = href.startsWith(BASE) ? href.slice(BASE.length) : href;
        if (!local.startsWith('/')) continue;
        if (!seen.has(local)) { const rr = await request.get(BASE + local, { maxRedirects: 5 }); seen.set(local, rr.status()); }
        if (seen.get(local) !== 200 && !bad.some(b => b.startsWith(`${p.url} -> ${local} `))) bad.push(`${p.url} -> ${local} answered ${seen.get(local)}`);
      }
    }
    const report = save('TC-08-links.txt', [...seen.entries()].map(([u, s]) => `${s} ${u}`).join('\n') + '\n');
    return { pass: bad.length === 0, detail: bad.join('; ') || `${seen.size} distinct internal links checked from six pages, all 200`, evidence: [report] };
  },
  async 'TC-09'({ request }) {
    const r = await getText(request, '/sitemap');
    save('TC-09-sitemap.xml', r.body);
    const bad = [];
    const urls = [...r.body.matchAll(/<url>([\s\S]*?)<\/url>/g)].map(m => m[1]);
    if (urls.length !== ALL_PAGES.length) bad.push(`${urls.length} sitemap entries, expected ${ALL_PAGES.length}`);
    for (const u of urls) {
      const loc = (u.match(/<loc>([^<]*)<\/loc>/) || [])[1];
      const alts = Object.fromEntries([...u.matchAll(/hreflang="([^"]+)" href="([^"]+)"/g)].map(m => [m[1], m[2]]));
      for (const k of ['en', 'pt', 'x-default']) if (!alts[k]) bad.push(`${loc} has no ${k} alternate`);
      for (const [k, href] of Object.entries(alts)) {
        if (!href.startsWith(BASE)) bad.push(`${loc} ${k} points off this environment: ${href}`);
        else { const rr = await request.get(href); if (rr.status() !== 200) bad.push(`${loc} ${k} answered ${rr.status()}`); }
      }
    }
    return { pass: bad.length === 0, detail: bad.join('; ') || `${urls.length} entries, each with en, pt and x-default, all answering 200`, evidence: ['TC-09-sitemap.xml'] };
  },
  async 'TC-10'({ request }) {
    const bad = [];
    for (const p of ALL_PAGES) {
      const r = await getText(request, p.url);
      const canon = (r.body.match(/<link rel="canonical" href="([^"]*)"/) || [])[1];
      if (canon !== BASE + p.url) bad.push(`${p.url} canonical is ${canon || 'missing'}`);
    }
    return { pass: bad.length === 0, detail: bad.join('; ') || 'canonical equals the page address on all six pages' };
  },
  async 'TC-11'({ browser }) {
    const bad = []; const evidence = [];
    for (const vp of Object.values(VIEWPORTS)) {
      const ctx = await browser.newContext({ ...vp, viewport: vp.viewport });
      const page = await ctx.newPage();
      const problems = [];
      page.on('console', m => { if (m.type() === 'error') problems.push('console: ' + m.text().slice(0, 120)); });
      page.on('requestfailed', r => problems.push('request failed: ' + r.url().replace(BASE, '')));
      page.on('response', r => { if (r.status() >= 400) problems.push(`${r.status()}: ` + r.url().replace(BASE, '')); });
      for (const p of ALL_PAGES) {
        problems.length = 0;
        await page.goto(BASE + p.url, { waitUntil: 'networkidle' });
        const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (over > 1) bad.push(`${vp.name} ${p.url}: sideways scroll of ${over}px`);
        for (const pr of [...new Set(problems)]) bad.push(`${vp.name} ${p.url}: ${pr}`);
      }
      const shot = `TC-11-${vp.name}-home-en.png`;
      await page.goto(BASE + '/en', { waitUntil: 'networkidle' });
      await page.screenshot({ path: path.join(OUT, shot) });
      evidence.push(shot);
      await ctx.close();
    }
    return { pass: bad.length === 0, detail: bad.join('; ') || 'six pages at three widths: no sideways scroll, no console error, no failed request', evidence };
  },
  async 'TC-12'({ request }) {
    const bad = [];
    for (const url of [approved.pages[2].en, approved.pages[2].pt]) {
      const r = await getText(request, url);
      const links = [...r.body.matchAll(/href="(mailto:[^"]*)"/g)].map(m => m[1]);
      if (links.length !== 1 || links[0] !== 'mailto:' + approved.email) bad.push(`${url} mailto links: ${links.join(', ') || 'none'}`);
    }
    return { pass: bad.length === 0, detail: bad.join('; ') || 'one mailto link with the approved address on both contact pages' };
  },
};

(async () => {
  const browser = await chromium.launch();
  const apiCtx = await browser.newContext();
  const request = apiCtx.request;
  const started = new Date().toISOString();
  const out = [];
  const only = process.env.ONLY ? process.env.ONLY.split(',') : null;  // ONLY=TC-02,TC-03 runs just those cases (the break check uses it)
  for (const def of caseDefs) {
    if (only && !only.includes(def.id)) continue;
    let res;
    try { res = await cases[def.id]({ browser, request }); }
    catch (e) { res = { pass: false, detail: 'check crashed: ' + e.message.slice(0, 200) }; }
    out.push({ id: def.id, title: def.title, status: res.pass ? 'PASSED' : 'FAILED', detail: res.detail, evidence: res.evidence || [] });
    console.log(`${def.id} ${res.pass ? 'PASSED' : 'FAILED'}  ${res.detail.slice(0, 160)}`);
  }
  await browser.close();
  fs.writeFileSync(path.join(OUT, 'results.json'), JSON.stringify({ env: envName, base: BASE, started, finished: new Date().toISOString(), cases: out }, null, 2));
  const failed = out.filter(c => c.status === 'FAILED').length;
  console.log(`\n${out.length - failed} passed, ${failed} failed on ${envName} (${BASE})`);
  if (process.env.ONLY) process.exit(0);  // a partial run reports through results.json, not the exit code
  process.exit(failed ? 1 : 0);
})();
