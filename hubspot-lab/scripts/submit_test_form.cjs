// LIFESPAN: permanent
// Fills the HubSpot form on a live page with a made up person, submits it, waits for the page to settle and saves a screenshot of the result.
//   node hubspot-lab/scripts/submit_test_form.cjs <page url> <email> <out dir>
// The form is rendered into the page by HubSpot's embed script, so the script polls for the real form element before it types.
const path = require('path');
const { execSync } = require('child_process');
function pw() {
  try { return require('playwright'); } catch (e) { /* not a local dependency */ }
  return require(path.join(execSync('npm root -g', { encoding: 'utf8' }).trim(), 'playwright'));
}
const [url, email, out] = process.argv.slice(2);
if (!url || !email || !out) { console.log('usage: submit_test_form.cjs <page url> <email> <out dir>'); process.exit(2); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const b = await pw().chromium.launch({ headless: true });
  const p = await (await b.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  // the embed posts to HubSpot's forms API; its status code is the proof the submission was accepted, so it is printed
  p.on('response', (r) => { if (/submit|submissions/i.test(r.url()) && r.request().method() === 'POST') console.log('SUBMIT POST', r.status(), r.url().replace(/[0-9]{6,}/g, '<id>')); });
  await p.goto(url, { waitUntil: 'networkidle' });
  let ready = false;
  for (let i = 0; i < 30 && !ready; i++) { ready = (await p.locator('.hsfc-Form input.hsfc-TextInput').count()) > 0; if (!ready) await sleep(250); }
  if (!ready) { console.log('FORM NOT FOUND. Page text:', (await p.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ').slice(0, 300)); await b.close(); process.exit(1); }
  await sleep(2500);
  const form = p.locator('.hsfc-Form').first();
  await form.scrollIntoViewIfNeeded();
  await form.locator('input[name$="/firstname"]').fill('Test');
  await form.locator('input[name$="/lastname"]').fill('Visitor');
  await form.locator('input[name$="/email"]').fill(email);
  await sleep(2500);
  await p.screenshot({ path: path.join(out, 'form_filled.png') });
  await form.locator('button[type="submit"], input[type="submit"]').first().click();
  // short polls on the real condition: the form is replaced by the thank you message
  let text = '';
  for (let i = 0; i < 40; i++) {
    await sleep(300);
    text = await p.evaluate(() => (document.querySelector('.hs-form-html') || document.body).innerText.replace(/\s+/g, ' ').trim());
    if (/thank you|thanks, we have your details/i.test(text)) break;
  }
  await sleep(2500);
  await p.screenshot({ path: path.join(out, 'form_submitted.png') });
  console.log('FORM TEXT AFTER SUBMIT:', text.slice(0, 200));
  await b.close();
})().catch((e) => { console.log('ERR', String(e).split('\n')[0]); process.exit(1); });
