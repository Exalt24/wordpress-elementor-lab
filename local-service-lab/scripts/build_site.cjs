// Builds the pages INSIDE the real Elementor editor (headless Chromium, lab admin) with the editor's own command API
// ($e.run('document/elements/create')), so Elementor produces and saves the page data, then publishes with the editor's save command.
// Same method as funnel-lab/scripts/build_funnel.cjs. Run scripts/setup.py first.
// Usage: node local-service-lab/scripts/build_site.cjs <screenshot_dir> [slug ...]
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const { PAGES, C } = require('./pages.cjs');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

const BASE = 'http://localhost:8087';
const LAB = path.resolve(__dirname, '..');
const state = JSON.parse(fs.readFileSync(path.join(LAB, '.pages.json'), 'utf8'));
const form = fs.readFileSync(path.join(LAB, 'quote-form.html'), 'utf8');
const [out, ...only] = process.argv.slice(2);
if (!out) { console.error('usage: node build_site.cjs <screenshot_dir> [slug ...]'); process.exit(2); }

// Poll every 300 ms and say what was being waited for if it never appears.
async function until(what, check, tries = 200) {
  for (let i = 0; i < tries; i++) {
    if (await Promise.resolve().then(check).catch(() => false)) return;
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error('gave up waiting for ' + what);
}

// Runs inside the editor page.
function build({ sections, C, images }) {
  const px = (n) => ({ unit: 'px', size: n });
  const box = (t, r, b, l) => ({ unit: 'px', top: `${t}`, right: `${r}`, bottom: `${b}`, left: `${l}`, isLinked: false });
  const gap = (n) => ({ unit: 'px', size: n, column: `${n}`, row: `${n}` });
  const add = (container, model) => $e.run('document/elements/create', { container, model });
  const widget = (parent, widgetType, settings) => add(parent, { elType: 'widget', widgetType, settings });
  const type = (size, weight, mobile) => ({ typography_typography: 'custom', ...(size ? { typography_font_size: px(size) } : {}),
    ...(mobile ? { typography_font_size_mobile: px(mobile) } : {}), ...(weight ? { typography_font_weight: weight } : {}) });
  const node = (parent, n) => {
    if (n.row) {
      const r = add(parent, { elType: 'container', settings: { content_width: 'full', flex_direction: 'row', flex_direction_mobile: 'column', flex_wrap: 'wrap', flex_justify_content: 'space-between', flex_align_items: 'stretch', flex_gap: gap(20), padding: box(0, 0, 0, 0) } });
      for (const c of n.row) {
        const s = { content_width: 'full', width: { unit: '%', size: c.width }, width_mobile: { unit: '%', size: 100 }, flex_direction: 'column', flex_justify_content: c.card ? 'flex-start' : 'center', flex_gap: gap(12), padding: c.card ? box(22, 22, 22, 22) : box(0, 0, 0, 0) };
        if (c.card) Object.assign(s, { background_background: 'classic', background_color: c.bg, border_border: 'solid', border_width: box(1, 1, 1, 1), border_color: '#dfe5ec', border_radius: box(12, 12, 12, 12) });
        const inner = add(r, { elType: 'container', settings: s });
        c.nodes.forEach((x) => node(inner, x));
      }
      return;
    }
    if (n.w === 'heading') widget(parent, 'heading', { title: n.title, header_size: n.tag, align: n.align || 'center', title_color: n.color, ...type(n.size, '800', n.mobile), typography_line_height: { unit: 'em', size: 1.2 } });
    if (n.w === 'text') widget(parent, 'text-editor', { editor: n.html, text_color: n.color, ...type(n.size) });
    if (n.w === 'button') widget(parent, 'button', { text: n.text, link: { url: n.url }, align: n.align || 'center', align_mobile: 'justify',
      background_color: n.quiet ? '#ffffff' : C.accent, button_text_color: n.quiet ? C.ink : '#ffffff', ...type(17, '700'), border_radius: box(8, 8, 8, 8), text_padding: box(15, 28, 15, 28),
      ...(n.quiet ? { border_border: 'solid', border_width: box(2, 2, 2, 2), border_color: C.ink } : {}) });
    if (n.w === 'image') {
      const image = images[n.name];
      if (!image) throw new Error('no media library image called ' + n.name);
      widget(parent, 'image', { image, image_size: 'large', width: { unit: '%', size: 100 }, image_border_radius: box(12, 12, 12, 12),
        ...(n.height ? { height: px(n.height), height_mobile: px(Math.min(n.height, 300)), 'object-fit': 'cover' } : {}) });
    }
    if (n.w === 'html') widget(parent, 'html', { html: n.html });
  };
  const root = elementor.getPreviewContainer();
  // start clean so a second run replaces the page instead of appending to it
  [...root.children].forEach((child) => $e.run('document/elements/delete', { container: child }));
  for (const s of sections) {
    const pad = s.pad || 60;
    const outer = add(root, { elType: 'container', settings: { content_width: 'boxed', boxed_width: px(1140), flex_direction: 'column', flex_align_items: 'stretch', flex_gap: gap(18), background_background: 'classic', background_color: s.bg, padding: box(pad, 24, pad, 24), padding_mobile: box(Math.min(pad, 36), 18, Math.min(pad, 36), 18), ...(s.tag ? { html_tag: s.tag } : {}) } });
    s.nodes.forEach((x) => node(outer, x));
  }
  return root.children.length;
}

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await loadPlaywright().chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await page.goto(BASE + '/wp-login.php');
  await page.fill('#user_login', 'admin');
  await page.fill('#user_pass', 'admin-local-only');
  await page.click('#wp-submit', { noWaitAfter: true });
  await until('the admin after sign-in', () => /wp-admin/.test(page.url()));
  console.log('signed in');
  for (const [slug, sections] of Object.entries(PAGES)) {
    if (only.length && !only.includes(slug)) continue;
    const filled = JSON.parse(JSON.stringify(sections).replace('"__FORM__"', () => JSON.stringify(form)));
    await page.goto(`${BASE}/wp-admin/post.php?post=${state.pages[slug]}&action=elementor`, { waitUntil: 'commit' });
    await until(`the editor for ${slug}`, () => page.evaluate(() => !!(window.elementor && window.$e && elementor.documents && elementor.documents.getCurrent() && elementor.getPreviewContainer && document.querySelector('#elementor-preview-iframe')?.contentDocument?.querySelector('.elementor'))));
    await page.waitForTimeout(2500); // fixed-wait-ok: the editor finishes wiring its command handlers after the preview appears
    const count = await page.evaluate(build, { sections: filled, C, images: state.images });
    const saved = await page.evaluate(async () => { await $e.run('document/save/publish'); return elementor.documents.getCurrent().config.status.value; });
    if (saved !== 'publish') throw new Error(`${slug} saved with status ${saved}`);
    await page.waitForTimeout(1500); // fixed-wait-ok: the preview repaints after the save
    await page.screenshot({ path: path.join(out, `editor-${slug}.png`) });
    console.log(`${slug}: ${count} sections published from the editor`);
  }
  await browser.close();
})().catch((e) => { console.error('BUILD FAILED', e); process.exit(1); });
