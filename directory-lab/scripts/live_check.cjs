// LIFESPAN: permanent
/**
 * Drives the running directory lab in a real Chromium and checks what a visitor and a shop owner actually see.
 *   node directory-lab/scripts/live_check.cjs        (the lab must be up on http://localhost:8120; run_lab.py does that)
 * Prints one PASS or FAIL line per check and exits 1 if any failed. WordPress and Directorist state is read back with WP-CLI.
 * Waits are short polls that read the page; when one ends it prints what was on screen.
 */
'use strict';
const path = require('path');
const { execFileSync } = require('child_process');
const { loadPlaywright } = require('../../../../../Operations/tools/playwright_path.cjs');
const { chromium } = loadPlaywright();

const LAB = path.resolve(__dirname, '..');
const BASE = 'http://localhost:8120';
const OWNER_TITLE = 'Lakeshore Home Services';
const SHOTS = path.join(LAB, 'docs');
let failed = 0;

function check(name, ok, detail) {
  console.log((ok ? 'PASS  ' : 'FAIL  ') + name + (ok ? '' : '   <- ' + detail));
  if (!ok) failed++;
}

function wp(...args) {
  return execFileSync('docker', ['compose', 'run', '--rm', '-T', 'cli', 'wp', ...args], { cwd: LAB, encoding: 'utf8', timeout: 180000 })
    .split('\n').filter((l) => !/^ ?Container |Image /.test(l)).join('\n').trim();
}
const listingId = (title) => wp('post', 'list', '--post_type=at_biz_dir', '--title=' + title, '--field=ID', '--post_status=publish').split('\n').pop();
const meta = (id, key) => wp('post', 'meta', 'get', id, key).split('\n').pop();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Polls every 250 ms until the test is true or the seconds run out; on failure throws with the first lines of the page. */
async function until(page, seconds, what, test) {
  const end = Date.now() + seconds * 1000;
  while (Date.now() < end) {
    if (await test()) return;
    await sleep(250);
  }
  const text = (await page.locator('body').innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 300);
  throw new Error(`waited ${seconds}s for ${what}; the page at ${page.url()} said: ${text}`);
}
const seen = (page, selector, seconds = 10) => until(page, seconds, selector, async () => (await page.locator(selector).count()) > 0);

async function titles(page) {
  return page.$$eval('.directorist-listing-single', (cards) => cards.map((c) => (c.querySelector('.directorist-listing-title') || {}).textContent.trim()));
}
async function openSearch(page, q) {
  await page.goto(`${BASE}/search-result/?q=${encodeURIComponent(q)}&directory_type=general`, { waitUntil: 'networkidle' });
  await seen(page, '.directorist-listing-single');
  return titles(page);
}
async function login(context, user) {
  const page = await context.newPage();
  await page.goto(`${BASE}/wp-login.php`, { waitUntil: 'domcontentloaded' });
  await page.fill('#user_login', user);
  await page.fill('#user_pass', user + '-local-only');
  await page.click('#wp-submit');
  await until(page, 10, 'the login to leave wp-login', async () => !page.url().includes('wp-login'));
  return page;
}

(async () => {
  const browser = await chromium.launch();
  const visitor = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();

  // 1. the directory lists everything and the owner's company leads it
  await visitor.goto(`${BASE}/all-listings/`, { waitUntil: 'networkidle' });
  await seen(visitor, '.directorist-listing-single');
  const total = Number(wp('post', 'list', '--post_type=at_biz_dir', '--post_status=publish', '--format=count').split('\n').pop());
  const first = (await titles(visitor))[0];
  check('directory: the listings exist and the page loads them', total >= 30, 'total ' + total);
  check('directory: the owner company is first on the all listings page', first === OWNER_TITLE, 'first was ' + first);

  const oldest = wp('post', 'list', '--post_type=at_biz_dir', '--post_status=publish', '--orderby=date', '--order=ASC', '--posts_per_page=1', '--field=post_title').split('\n').pop();
  check('setup: the owner company is the oldest listing, so only the pin can put it first', oldest === OWNER_TITLE, 'oldest was ' + oldest);

  // 2. pinned above better matches, in every search it matches
  const results = {};
  for (const q of ['plumber', 'cleaning']) {
    results[q] = await openSearch(visitor, q);
  }
  check('search plumber: the owner company is first', results.plumber[0] === OWNER_TITLE, JSON.stringify(results.plumber));
  check('search plumber: the better matches follow it', results.plumber.length >= 5 && results.plumber.includes('Bobs Plumbing'), JSON.stringify(results.plumber));
  check('search cleaning: the owner company is first', results.cleaning[0] === OWNER_TITLE, JSON.stringify(results.cleaning));
  const bakery = await openSearch(visitor, 'sourdough');
  check('search sourdough: a search the owner does not match does not show it', !bakery.includes(OWNER_TITLE) && bakery.length >= 1, JSON.stringify(bakery));
  await openSearch(visitor, 'plumber');
  await visitor.screenshot({ path: path.join(SHOTS, 'search-pinned.png') });

  // 3. a category page keeps the owner on top where it belongs
  const catId = wp('term', 'get', 'at_biz_dir-category', 'plumbing', '--by=slug', '--field=term_id').split('\n').pop();
  await visitor.goto(`${BASE}/all-listings/?in_cat=${catId}&directory_type=general`, { waitUntil: 'networkidle' });
  await seen(visitor, '.directorist-listing-single');
  const plumbing = await titles(visitor);
  check('category Plumbing: five plumbing listings, the owner first', plumbing.length === 5 && plumbing[0] === OWNER_TITLE, JSON.stringify(plumbing));

  // 4. the paid featured slot, bought by Bob through WooCommerce
  const bobId = listingId('Bobs Plumbing');
  const productId = wp('option', 'get', 'dl_featured_product_id').split('\n').pop();
  check('before paying: Bobs Plumbing is not featured', meta(bobId, '_featured') === '0', meta(bobId, '_featured'));

  const bob = await login(await browser.newContext({ viewport: { width: 1280, height: 1000 } }), 'bobs');
  await bob.goto(`${BASE}/?add-to-cart=${productId}&listing_id=${bobId}`, { waitUntil: 'networkidle' });
  await bob.goto(`${BASE}/checkout/`, { waitUntil: 'networkidle' });
  await seen(bob, '.wc-block-checkout, form.checkout');
  await until(bob, 12, 'the order summary line naming the listing', async () => /Listing:\s*Bobs Plumbing/.test(await bob.locator('body').innerText()));
  const cartText = await bob.locator('body').innerText();
  check('checkout: the cart line names the listing', cartText.includes('Bobs Plumbing') && cartText.includes('Featured listing'), cartText.replace(/\s+/g, ' ').slice(0, 300));

  async function fillIf(sel, value) {
    const el = bob.locator(sel).first();
    if ((await el.count()) && (await el.isVisible()) && (await el.inputValue()) === '') { await el.fill(value); }
  }
  await fillIf('#email', 'bob@bobs-plumbing.example.test');
  await fillIf('#billing-first_name', 'Bob');
  await fillIf('#billing-last_name', 'Marsh');
  await fillIf('#billing-address_1', '12 Old Quarter');
  await fillIf('#billing-city', 'Lab City');
  await fillIf('#billing-postcode', '90001');
  await fillIf('#billing-phone', '5550100');
  const state = bob.locator('#billing-state').first();
  if ((await state.count()) && (await state.isVisible()) && (await state.inputValue()) === '') {
    try { await state.selectOption({ index: 1 }); } catch (e) { await state.fill('CA'); }
  }
  await bob.locator('label:has-text("Direct bank transfer")').first().click();
  await bob.screenshot({ path: path.join(SHOTS, 'checkout-featured.png') });
  await bob.locator('button.wc-block-components-checkout-place-order-button, button:has-text("Place Order")').first().click();
  // OBSERVE-OK: the server creates the order and redirects; each poll reads the page and the end of the wait prints it
  await until(bob, 40, 'the order received page', async () => /order-received/.test(bob.url()));
  const orderId = (bob.url().match(/order-received\/(\d+)/) || [])[1];
  const status1 = wp('wc', 'shop_order', 'get', orderId, '--field=status', '--user=labadmin').split('\n').pop();
  check('after ordering: a bank transfer order waits on hold', status1 === 'on-hold', status1);
  check('after ordering: the listing is not featured before payment', meta(bobId, '_featured') === '0', meta(bobId, '_featured'));
  const unpaid = await openSearch(visitor, 'plumber');
  check('after ordering: Bobs Plumbing is still last in the plumber search', unpaid[unpaid.length - 1] === 'Bobs Plumbing', JSON.stringify(unpaid));

  // 5. payment received: the shop admin marks the order paid, the slot starts
  wp('wc', 'shop_order', 'update', orderId, '--status=processing', '--user=labadmin');
  check('after payment: the listing is featured', meta(bobId, '_featured') === '1', meta(bobId, '_featured'));
  check('after payment: the slot ends about thirty days ahead', Math.abs(Number(meta(bobId, '_dl_featured_until')) - (Date.now() / 1000 + 30 * 86400)) < 3600, meta(bobId, '_dl_featured_until'));
  const paid = await openSearch(visitor, 'plumber');
  check('after payment: the owner company stays first and Bobs Plumbing is second', paid[0] === OWNER_TITLE && paid[1] === 'Bobs Plumbing', JSON.stringify(paid));
  await visitor.screenshot({ path: path.join(SHOTS, 'search-featured.png') });
  const badge = await visitor.locator('.directorist-listing-single', { hasText: 'Bobs Plumbing' }).first().innerText();
  check('after payment: the card shows the Featured badge', /featured/i.test(badge), badge.replace(/\s+/g, ' ').slice(0, 120));

  // 6. who may buy: another shop owner and a logged out visitor are refused
  const lake = await login(await browser.newContext(), 'lakeshore');
  await lake.goto(`${BASE}/?add-to-cart=${productId}&listing_id=${bobId}`, { waitUntil: 'networkidle' });
  await lake.goto(`${BASE}/cart/`, { waitUntil: 'networkidle' });
  const lakeCart = await lake.locator('body').innerText();
  check('hostile: another owner cannot put Bob\'s listing in a cart', !/Bobs Plumbing/.test(lakeCart), lakeCart.replace(/\s+/g, ' ').slice(0, 200));
  const anon = await (await browser.newContext()).newPage();
  await anon.goto(`${BASE}/?add-to-cart=${productId}&listing_id=${bobId}`, { waitUntil: 'networkidle' });
  await anon.goto(`${BASE}/cart/`, { waitUntil: 'networkidle' });
  const anonCart = await anon.locator('body').innerText();
  check('hostile: a logged out visitor cannot buy a slot', !/Bobs Plumbing/.test(anonCart), anonCart.replace(/\s+/g, ' ').slice(0, 200));
  await lake.goto(`${BASE}/?add-to-cart=${productId}&listing_id=999999`, { waitUntil: 'networkidle' });
  await lake.goto(`${BASE}/cart/`, { waitUntil: 'networkidle' });
  check('hostile: a listing id that does not exist is refused', !/Featured listing/.test(await lake.locator('body').innerText()), 'cart held the product');

  // 7. the slot ends: the daily job takes it back
  wp('post', 'meta', 'update', bobId, '_dl_featured_until', String(Math.floor(Date.now() / 1000) - 60));
  wp('eval', 'echo dl_expire_featured();');
  check('after the end time: the daily job removes the feature', meta(bobId, '_featured') === '0', meta(bobId, '_featured'));
  const after = await openSearch(visitor, 'plumber');
  check('after the end time: Bobs Plumbing is last again and the owner is still first', after[0] === OWNER_TITLE && after[after.length - 1] === 'Bobs Plumbing', JSON.stringify(after));

  // 8. a refund after payment takes the slot back
  wp('post', 'meta', 'update', bobId, '_featured', '1');
  wp('wc', 'shop_order', 'update', orderId, '--status=refunded', '--user=labadmin');
  check('refund: the listing is not featured', meta(bobId, '_featured') === '0', meta(bobId, '_featured'));

  await browser.close();
  console.log(failed ? `\n${failed} FAILED` : '\nALL PASS');
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.log('FAIL  the run stopped: ' + e.message); process.exit(1); });
