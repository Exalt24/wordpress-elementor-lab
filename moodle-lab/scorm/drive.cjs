// Imports the built package into the running lab, takes it as a student (read two pages, leave, come back, answer the quiz)
// and fails unless Moodle resumes on the same page and records the grade. Screenshots go to scorm/dist/.
// Usage: node scorm/drive.cjs      (the lab is up: bash scripts/setup.sh, and python scorm/build_package.py has run)
const path = require('path');
const { execFileSync, execSync } = require('child_process');
const assert = require('assert');
function loadPlaywright() {
  try { return require('playwright'); } catch (e) { return require(path.join(execSync('npm root -g').toString().trim(), 'playwright')); }
}
const { chromium } = loadPlaywright();
const BASE = process.env.MOODLE_LAB_URL || 'http://localhost:8093';
const CONTAINER = 'moodlelab-moodle-1';
const dist = path.join(__dirname, 'dist');
const course = require('./course.json');
const PW = 'Lab-Student-1!';
const stamp = Date.now().toString(36);
const user = 'sam' + stamp;

const docker = (...args) => execFileSync('docker', args, { encoding: 'utf8' });
const php = (...args) => JSON.parse(docker('exec', '-e', 'LAB_PW=' + PW, CONTAINER, 'php', '/tmp/import.php', ...args.map(String)).trim().split('\n').pop());

// Short polls; when the thing never shows, say what is on screen instead.
async function until(page, what, check) {
  for (let i = 0; i < 50; i++) {
    if (await check().catch(() => false)) return;
    await page.waitForTimeout(300);
  }
  await page.screenshot({ path: path.join(dist, 'stuck.png') });
  throw new Error(what + ' never showed at ' + page.url() + ': ' + (await page.innerText('body')).replace(/\s+/g, ' ').slice(0, 300));
}

(async () => {
  docker('cp', path.join(__dirname, 'import.php'), CONTAINER + ':/tmp/import.php');
  docker('cp', path.join(dist, course.id + '.zip'), CONTAINER + ':/tmp/' + course.id + '.zip');
  const { courseid } = php('setup', 'scorm-' + stamp, user);
  const created = php(courseid, '/tmp/' + course.id + '.zip');
  console.log('imported', JSON.stringify(created));
  assert.strictEqual(created.scos, 1);

  const browser = await chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  await page.goto(BASE + '/login/index.php', { waitUntil: 'networkidle' });
  await until(page, 'a password box that keeps its text', async () => {
    await page.fill('#username', user);
    await page.fill('#password', PW);
    return (await page.inputValue('#password')) === PW;
  });
  await page.click('#loginbtn');
  await until(page, 'the signed in page', async () => !page.url().includes('/login/index.php'));

  const open = async () => {
    await page.goto(BASE + '/mod/scorm/view.php?id=' + created.cmid, { waitUntil: 'networkidle' });
    const enter = page.locator('#scormviewform input[type=submit], #scormviewform button[type=submit]').first();
    await until(page, 'the Enter button', () => enter.isVisible());
    await enter.click();
    const sco = page.frameLocator('#scorm_object');
    await until(page, 'the player', async () => (await sco.locator('#count').textContent({ timeout: 300 })).includes('Page'));
    return sco;
  };

  let sco = await open();
  await sco.locator('#next').click();
  await sco.locator('#next').click();
  const left = await sco.locator('#count').textContent();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: path.join(dist, 'lesson.png') });

  sco = await open();
  const resumed = await sco.locator('#count').textContent();
  console.log('left on', left, '| resumed on', resumed);
  assert.strictEqual(resumed, left);

  while (await sco.locator('#next').isEnabled()) await sco.locator('#next').click();
  for (const [i, q] of course.quiz.entries()) await sco.locator(`input[name=q${i}][value="${q.answer}"]`).check();
  await sco.locator('button[type=submit]').click();
  const result = await sco.locator('#result').textContent();
  console.log('player says:', result);
  await page.waitForTimeout(2500);
  await page.screenshot({ path: path.join(dist, 'quiz.png') });
  const { grade } = php('grade', created.cmid, user);
  console.log('gradebook:', grade);
  assert.strictEqual(grade, 100);
  await browser.close();
  console.log('PASS');
})().catch((e) => { console.error(e.message); process.exit(1); });
