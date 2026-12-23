// Scripted visits that GA4 and Microsoft Clarity will count, tagged utm_source=scripted_test. Both tools drop browsers that announce
// themselves as headless, so these visits use an ordinary Chrome user agent. It records the hits each page sent to the two tools,
// and moves on as soon as the hit it expects has left the page.
//   node funnel-lab/scripts/analytics_run.cjs [visitors_per_version] [leads_per_version] [base_url]
const { execSync } = require('child_process');

function loadPlaywright() {
  try { return require('playwright'); } catch { return require(execSync('npm root -g', { encoding: 'utf8' }).trim() + '/playwright'); }
}

async function sentYet(page, test) {
  for (let i = 0; i < 25 && !test(); i++) await page.waitForTimeout(300);
}

const [VISITORS = 6, LEADS = 2, BASE = 'https://tidewell-funnel.pages.dev'] = process.argv.slice(2);

(async () => {
  const browser = await loadPlaywright().chromium.launch({ headless: true, args: ['--disable-blink-features=AutomationControlled'] });
  const userAgent = `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${browser.version()} Safari/537.36`;
  const sent = { a: { view: 0, lead: 0, clarity: 0 }, b: { view: 0, lead: 0, clarity: 0 } };

  for (const variant of ['a', 'b']) {
    for (let i = 0; i < Number(VISITORS); i++) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, userAgent });
      await context.addCookies([{ name: 'tw_v', value: variant, url: BASE }]);
      const page = await context.newPage();
      const before = { ...sent[variant] };
      page.on('request', (r) => {
        const url = r.url();
        if (url.includes('/g/collect')) {
          const hit = url + '&' + (r.postData() || '');
          if (hit.includes('en=variant_view') && hit.includes(`page_variant=${variant}`)) sent[variant].view++;
          if (hit.includes('en=generate_lead') && hit.includes(`page_variant=${variant}`)) sent[variant].lead++;
        } else if (/clarity\.ms\/collect/.test(url)) sent[variant].clarity++;
      });
      await page.goto(`${BASE}/free-design?utm_source=scripted_test&utm_medium=analytics`);
      await page.mouse.wheel(0, 900);
      await sentYet(page, () => sent[variant].view > before.view && sent[variant].clarity > before.clarity);
      if (i < Number(LEADS)) {
        await page.fill('input[name="name"]', 'Scripted Test');
        await page.fill('input[name="email"]', `scripted-analytics-${variant}${i}@example.com`);
        await page.fill('input[name="postcode"]', '0000 AA');
        await page.selectOption('select[name="room"]', 'kitchen');
        await page.click('.tw-form button[type="submit"]');
        await page.waitForURL(/thank-you/);
        await sentYet(page, () => sent[variant].lead > before.lead);
      }
      // Leaving the page is when both tools send what they still hold.
      await page.goto('about:blank');
      await page.waitForTimeout(800);
      await context.close();
    }
  }
  await browser.close();
  console.log(JSON.stringify(sent));
})().catch((e) => { console.error('RUN FAILED', e.message.split('\n')[0]); process.exit(1); });
