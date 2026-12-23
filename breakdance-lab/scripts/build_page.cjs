// Builds breakdance-lab/page.json INSIDE the real Breakdance builder, by clicking it: Add, pick the element, type in its panel, Save.
// Usage, from the repository root:  node breakdance-lab/scripts/build_page.cjs <shot_dir>
// Playwright is loaded as a normal dependency, or from PLAYWRIGHT_PATH.
const fs = require('fs');
const path = require('path');
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const BASE = 'http://localhost:8087';
const lab = path.join(__dirname, '..');
const spec = JSON.parse(fs.readFileSync(path.join(lab, 'page.json'), 'utf8'));
const id = fs.readFileSync(path.join(lab, '.page_id'), 'utf8').trim();
const shots = process.argv[2] || path.join(lab, 'docs');

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await page.goto(BASE + '/wp-login.php');
  await page.fill('#user_login', 'admin');
  await page.fill('#user_pass', 'admin-local-only');
  await page.click('#wp-submit');
  await page.waitForURL(/wp-admin/);
  await page.goto(`${BASE}/?breakdance=builder&id=${id}`);
  const addButton = page.getByRole('button', { name: 'Add', exact: true }).first();
  await addButton.waitFor();
  const canvas = page.frameLocator('iframe').first();
  await canvas.locator('body').waitFor();
  await page.waitForLoadState('networkidle');
  if (await canvas.locator('.bde-section').count()) throw new Error('the page already has content; run setup.sh on a fresh project');

  const add = async (name) => {
    await addButton.click();
    await page.getByText(name, { exact: true }).first().click();
    await page.locator('textarea, input').first().waitFor();
  };
  for (const section of spec.sections) {
    await add('Section');
    await canvas.locator('.bde-section').last().waitFor();
    for (const item of section) {
      await add(item.element);
      const box = item.element === 'Button'
        ? page.locator('input[type=text], input:not([type]), textarea').first()
        : page.locator('textarea').first();
      await box.fill(item.text);
      if (item.tag === 'h1') {
        await page.locator('.v-field').filter({ has: page.locator('input[role=combobox]') }).first().click();
        await page.getByText('h1', { exact: true }).last().click();
      }
      if (item.link) await page.getByPlaceholder('Paste or type an URL').fill(item.link);
      await canvas.getByText(item.text, { exact: true }).waitFor();
    }
  }
  await page.screenshot({ path: path.join(shots, 'builder.png') });
  const saved = page.waitForResponse((r) => r.request().method() === 'POST' && /save/i.test(r.request().postData() || ''));
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  console.log('save answered', (await saved).status());
  await browser.close();
})().catch((e) => { console.error('BUILD FAILED', e.message); process.exit(1); });