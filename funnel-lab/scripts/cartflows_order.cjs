// Places one scripted order through the CartFlows checkout step and screenshots the checkout and thank-you steps.
//   node funnel-lab/scripts/cartflows_order.cjs <screenshot_dir>
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

const out = process.argv[2];
if (!out) { console.error('usage: node cartflows_order.cjs <screenshot_dir>'); process.exit(2); }

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await loadPlaywright().chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1200, height: 900 } })).newPage();
  await page.goto('http://localhost:8087/step/book-your-design-visit/', { waitUntil: 'networkidle' });
  await page.fill('#billing_email', 'scripted-test@example.com');
  await page.fill('#billing_first_name', 'Scripted');
  await page.fill('#billing_last_name', 'Test');
  await page.selectOption('#billing_country', 'NL');
  await page.waitForLoadState('networkidle');
  await page.fill('#billing_address_1', 'Sample Street 1');
  await page.fill('#billing_city', 'Utrecht');
  await page.fill('#billing_postcode', '3511 AA');
  // The last field starts a reload of the order summary and payment box, shown as grey placeholders for a moment.
  await page.locator('#billing_city').blur();
  await page.waitForTimeout(3000);
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: path.join(out, 'cartflows-checkout.png'), fullPage: true });
  await page.click('#place_order');
  await page.waitForURL(/your-visit-is-booked/).catch(async () => {
    throw new Error('no thank-you step: ' + (await page.locator('.woocommerce-error, .woocommerce-NoticeGroup').allInnerTexts()).join(' ').replace(/\s+/g, ' '));
  });
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: path.join(out, 'cartflows-thank-you.png'), fullPage: true });
  console.log('thank-you step:', new URL(page.url()).pathname, '| order number on page:', new URL(page.url()).searchParams.get('wcf-order'));
  await browser.close();
})().catch((e) => { console.error('RUN FAILED', e.message.split('\n')[0]); process.exit(1); });
