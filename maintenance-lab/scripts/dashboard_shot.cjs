// LIFESPAN: permanent
// One short headless session on the hub: sign in, open a MainWP page, wait until both managed sites are listed, take one screenshot.
//   node scripts/dashboard_shot.cjs <out.png> [page]     page defaults to managesites
// Each wait is a short poll on a real element; when one ends without the sites, what is on screen is printed and saved.
// Playwright is loaded from the Windows user's global npm folder like the other scripts in this repo; PLAYWRIGHT_PATH overrides it.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'C:/Users/' + process.env.USERNAME + '/AppData/Roaming/npm/node_modules/playwright');
const [out, page = 'managesites'] = [process.argv[2], process.argv[3]];
const HUB = 'http://host.docker.internal:8093'; // the site's own address, so the login cookie matches

(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 820 } });
  const p = await ctx.newPage();
  try {
    await p.goto(HUB + '/wp-login.php', { waitUntil: 'domcontentloaded' });
    await p.fill('#user_login', 'admin');
    await p.fill('#user_pass', 'admin-local-only');
    await Promise.all([p.waitForURL(/wp-admin/, { timeout: 10000 }), p.click('#wp-submit')]);
    await p.goto(HUB + '/wp-admin/admin.php?page=' + page, { waitUntil: 'domcontentloaded' });
    await p.waitForFunction(() => document.body.innerText.includes('Lab Site A') && document.body.innerText.includes('Lab Site B'), null, { timeout: 10000, polling: 250 });
    await p.screenshot({ path: out });
    console.log('saved', out);
  } catch (e) {
    console.error('FAILED', e.message);
    console.error('on screen:', (await p.evaluate(() => document.body.innerText)).slice(0, 600));
    await p.screenshot({ path: out.replace(/\.png$/, '_failed.png') });
    process.exitCode = 1;
  }
  await browser.close();
})();
