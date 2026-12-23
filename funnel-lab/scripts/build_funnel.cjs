// Builds the five pages INSIDE the real Elementor editor (headless Chromium, lab admin), with the editor's own command API
// ($e.run('document/elements/create')) so Elementor produces and saves the page data, then publishes with the editor's save command.
// Run scripts/setup.py first. Usage: node funnel-lab/scripts/build_funnel.cjs <screenshot_dir> [slug ...]
const fs = require('fs');
const path = require('path');
const { chromium } = require('C:/Users/' + process.env.USERNAME + '/AppData/Roaming/npm/node_modules/playwright');

const BASE = 'http://localhost:8087';
const LAB = path.resolve(__dirname, '..');
const state = JSON.parse(fs.readFileSync(path.join(LAB, '.pages.json'), 'utf8'));
const formHtml = fs.readFileSync(path.join(LAB, 'form.html'), 'utf8');
const [out, ...only] = process.argv.slice(2);
if (!out) { console.error('usage: node build_funnel.cjs <screenshot_dir> [slug ...]'); process.exit(2); }

const C = { ink: '#10323a', accent: '#c2410c', sand: '#f6f1ea', muted: '#4d6269', white: '#ffffff', deep: '#0a2229' };

// Each page is plain data: a list of sections, each a list of nodes. The builder below turns a node into one Elementor element.
const h = (title, tag, o = {}) => ({ w: 'heading', title, tag, ...o });
const p = (html, o = {}) => ({ w: 'text', html, ...o });
const btn = (text, url, o = {}) => ({ w: 'button', text, url, ...o });
const img = (name) => ({ w: 'image', name });
const list = (items, o = {}) => ({ w: 'list', items, ...o });
const row = (cols) => ({ row: cols });
const col = (width, nodes, o = {}) => ({ width, nodes, ...o });

const nav = { bg: C.deep, pad: 18, nodes: [row([
  col(40, [h('Tidewell Kitchens and Baths', 'div', { color: C.white, size: 18, align: 'left' })]),
  col(56, [p('<p style="text-align:right"><a href="/" style="color:#ffffff">Home</a> &nbsp;&nbsp; <a href="/bathrooms/" style="color:#ffffff">Bathrooms</a> &nbsp;&nbsp; <a href="/free-design" style="color:#ffd2b8">Free design</a></p>', { color: C.white })]),
])] };
const foot = { bg: C.deep, pad: 24, nodes: [p('<p style="text-align:center;font-size:13px">Tidewell is an invented brand and sells nothing. Photos from Unsplash.</p>', { color: '#9fb6bc' })] };

const card = (title, text) => col(31, [h(title, 'h3', { color: C.ink, size: 22, align: 'left' }), p(`<p>${text}</p>`, { color: C.muted })], { bg: C.white, card: true });

const PAGES = {
  home: [
    nav,
    { bg: C.sand, nodes: [row([
      col(48, [h('A kitchen or bathroom drawn around the way you use it', 'h1', { color: C.ink, size: 44, align: 'left' }),
        p('<p>Measured at your home, drawn in 3D and priced line by line before anything is ordered.</p>', { color: C.muted, size: 19 }),
        btn('Get a free design', '/free-design', { align: 'left' })]),
      col(48, [img('kitchen')]),
    ])] },
    { bg: C.sand, pad: 40, nodes: [h('What we design', 'h2', { color: C.ink }), row([
      card('Kitchens', 'Layout, storage and appliances planned around your daily cooking.'),
      card('Bathrooms', 'Walk-in showers, vanity storage and ventilation that works.'),
      card('Small spaces', 'Utility rooms and second toilets that still have room to move.'),
    ])] },
    { bg: C.white, nodes: [h('How it works', 'h2', { color: C.ink }), list([
      'You send the room and what bothers you about it',
      'A designer measures the room at your home',
      'You get the 3D drawing and a written price to keep',
    ], { align: 'center' }), btn('Start your design', '/free-design')] },
    foot,
  ],
  bathrooms: [
    nav,
    { bg: C.white, nodes: [row([
      col(40, [img('bathroom')]),
      col(56, [h('Bathroom design', 'h1', { color: C.ink, size: 40, align: 'left' }),
        p('<p>A bathroom is the smallest room with the most pipes, so the drawing starts with where water comes in and goes out.</p>', { color: C.muted, size: 18 }),
        list(['Walk-in shower or bath, drawn to your measurements', 'Storage behind the mirror and under the basin', 'Extraction sized to the room', 'A written price for each part']),
        btn('Get a free bathroom design', '/free-design', { align: 'left' })]),
    ])] },
    foot,
  ],
  'lp-a': [
    { bg: C.sand, nodes: [row([
      col(52, [h('Get a free design for your kitchen or bathroom', 'h1', { color: C.ink, size: 42, align: 'left' }),
        p('<p>Tell us about the room. A designer draws it in 3D and puts a price next to every part.</p>', { color: C.muted, size: 19 }),
        img('kitchen'), list(['No payment and no obligation', 'A drawing you can keep', 'One designer from start to finish'])]),
      col(44, [{ w: 'html', html: formHtml.replaceAll('__VARIANT__', 'a').replaceAll('__BUTTON__', 'Request my free design') }]),
    ])] },
    foot,
  ],
  'lp-b': [
    { bg: C.ink, nodes: [h('Book a designer to measure your room', 'h1', { color: C.white, size: 46 }),
      p('<p style="text-align:center">Forty five minutes at your home. You leave the meeting knowing what fits and what it costs.</p>', { color: '#d5e4e8', size: 19 }),
      row([col(46, [{ w: 'html', html: formHtml.replaceAll('__VARIANT__', 'b').replaceAll('__BUTTON__', 'Book my design visit') }]),
        col(46, [img('bathroom')])])] },
    { bg: C.sand, pad: 40, nodes: [row([
      card('1. Measure', 'Walls, windows, pipes and power, taken in one visit.'),
      card('2. Draw', 'A 3D drawing of your own room within the week.'),
      card('3. Decide', 'A written price for each part, yours to compare.'),
    ])] },
    foot,
  ],
  'thank-you': [
    nav,
    { bg: C.sand, pad: 120, nodes: [h('Thank you, your request is in', 'h1', { color: C.ink, size: 40 }),
      p('<p style="text-align:center">Your details are saved. Tidewell is an invented brand, so no visit will be booked.</p>', { color: C.muted, size: 19 }),
      btn('Back to the home page', '/')] },
    foot,
  ],
};

// Poll every 300 ms and say what was being waited for if it never appears.
async function until(what, check, tries = 200) {
  for (let i = 0; i < tries; i++) {
    if (await Promise.resolve().then(check).catch(() => false)) return;
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error('gave up waiting for ' + what);
}

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch({ headless: true });
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(BASE + '/wp-login.php');
  await page.fill('#user_login', 'admin');
  await page.fill('#user_pass', 'admin-local-only');
  await page.click('#wp-submit', { noWaitAfter: true });
  await until('the admin after sign-in', () => /wp-admin/.test(page.url()));
  console.log('signed in');
  for (const [slug, sections] of Object.entries(PAGES)) {
    if (only.length && !only.includes(slug)) continue;
    await page.goto(`${BASE}/wp-admin/post.php?post=${state.pages[slug]}&action=elementor`, { waitUntil: 'commit' });
    await until(`the editor for ${slug}`, () => page.evaluate(() => !!(window.elementor && window.$e && elementor.documents && elementor.documents.getCurrent() && elementor.getPreviewContainer && document.querySelector('#elementor-preview-iframe')?.contentDocument?.querySelector('.elementor'))));
    console.log(`editor open for ${slug}`);
    await page.waitForTimeout(3000); // fixed-wait-ok: the editor finishes wiring its command handlers after the preview appears
    const count = await page.evaluate(({ sections, C, images }) => {
      const px = (n) => ({ unit: 'px', size: n });
      const box = (t, r, b, l) => ({ unit: 'px', top: `${t}`, right: `${r}`, bottom: `${b}`, left: `${l}`, isLinked: false });
      const gap = (n) => ({ unit: 'px', size: n, column: `${n}`, row: `${n}` });
      const add = (container, model) => $e.run('document/elements/create', { container, model });
      const type = (size, weight) => ({ typography_typography: 'custom', ...(size ? { typography_font_size: px(size) } : {}), ...(weight ? { typography_font_weight: weight } : {}) });
      const widget = (parent, widgetType, settings) => add(parent, { elType: 'widget', widgetType, settings });
      const node = (parent, n) => {
        if (n.row) {
          const r = add(parent, { elType: 'container', settings: { content_width: 'full', flex_direction: 'row', flex_direction_mobile: 'column', flex_wrap: 'wrap', flex_justify_content: 'space-between', flex_align_items: 'stretch', flex_gap: gap(24), padding: box(0, 0, 0, 0) } });
          for (const c of n.row) {
            const s = { content_width: 'full', width: { unit: '%', size: c.width }, width_mobile: { unit: '%', size: 100 }, flex_direction: 'column', flex_justify_content: 'center', flex_gap: gap(16), padding: c.card ? box(26, 26, 26, 26) : box(0, 0, 0, 0) };
            if (c.bg) Object.assign(s, { background_background: 'classic', background_color: c.bg, border_radius: box(12, 12, 12, 12) });
            const inner = add(r, { elType: 'container', settings: s });
            c.nodes.forEach((x) => node(inner, x));
          }
          return;
        }
        if (n.w === 'heading') widget(parent, 'heading', { title: n.title, header_size: n.tag, align: n.align || 'center', title_color: n.color, ...type(n.size || 30, '800'), typography_line_height: { unit: 'em', size: 1.15 } });
        if (n.w === 'text') widget(parent, 'text-editor', { editor: n.html, text_color: n.color, ...type(n.size) });
        if (n.w === 'button') widget(parent, 'button', { text: n.text, link: { url: n.url }, align: n.align || 'center', background_color: C.accent, button_text_color: '#ffffff', ...type(17, '700'), border_radius: box(8, 8, 8, 8), text_padding: box(16, 30, 16, 30) });
        if (n.w === 'image') widget(parent, 'image', { image: images[n.name], image_size: 'large', width: { unit: '%', size: 100 }, height: px(n.name === 'bathroom' ? 460 : 360), 'object-fit': 'cover', image_border_radius: box(14, 14, 14, 14) });
        if (n.w === 'list') widget(parent, 'icon-list', { icon_list: n.items.map((text, i) => ({ text, selected_icon: { value: 'fas fa-check', library: 'fa-solid' }, _id: `li${i}a${text.length}` })), icon_color: C.accent, text_color: C.ink, text_indent: px(10), space_between: px(10), ...(n.align ? { icon_align: n.align } : {}) });
        if (n.w === 'html') widget(parent, 'html', { html: n.html });
      };
      const root = elementor.getPreviewContainer();
      // start clean so a second run replaces the page instead of appending to it
      [...root.children].forEach((child) => $e.run('document/elements/delete', { container: child }));
      for (const s of sections) {
        const pad = s.pad || 64;
        const outer = add(root, { elType: 'container', settings: { content_width: 'boxed', boxed_width: px(1140), flex_direction: 'column', flex_align_items: 'stretch', flex_gap: gap(20), background_background: 'classic', background_color: s.bg, padding: box(pad, 24, pad, 24) } });
        s.nodes.forEach((x) => node(outer, x));
      }
      return root.children.length;
    }, { sections, C, images: state.images });
    console.log(`${slug}: ${count} sections added, publishing`);
    // The command's own promise resolves when the save request has been answered; the editor's "changed" flag is not a reliable signal
    // here, so the proof that it saved is the published page read back by scripts/export_site.py.
    const saved = await page.evaluate(async () => { await $e.run('document/save/publish'); return elementor.documents.getCurrent().config.status.value; });
    if (saved !== 'publish') throw new Error(`${slug} saved with status ${saved}`);
    await page.waitForTimeout(1500); // fixed-wait-ok: the preview repaints after the save
    await page.screenshot({ path: path.join(out, `editor-${slug}.png`) });
    console.log(`${slug}: ${count} sections published from the editor`);
  }
  await b.close();
})().catch((e) => { console.error('BUILD FAILED', e); process.exit(1); });
