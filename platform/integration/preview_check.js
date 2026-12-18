// The public preview in a real browser, signed out: check a tract, find land, the Martin demonstration, the coverage
// explorer and a demonstration request; then, signed in as the operator's admin, the analytics those made. Every
// host but the portal's is blocked. Run against a portal started with ACRE_INTEGRATION=on,
// ACRE_INTEGRATION_PREVIEW=on and ACRE_PREVIEW_WORKSPACE naming the demo workspace (acre-demo):
//   ACRE_DEMO_PASSWORD=... node platform/integration/preview_check.js [http://127.0.0.1:8311]
// INTEG_SHOTS, a folder, keeps screenshots.
const { chromium } = require('playwright');
const BASE = process.argv[2] || process.env.INTEG_BASE || 'http://127.0.0.1:8311';
const PASSWORD = process.env.ACRE_DEMO_PASSWORD || '';
const OUT = process.env.INTEG_SHOTS || '';
const HOST = new URL(BASE).hostname;
const shot = async (pg, name, full) => { if (OUT) await pg.screenshot({ path: `${OUT}/${name}`, fullPage: !!full }); };
let fails = 0;
const check = (ok, what) => { console.log(`${ok ? 'PASS' : 'FAIL'} ${what}`); if (!ok) fails++; };
const text = async (pg, sel) => ((await pg.textContent(sel)) || '').replace(/\s+/g, ' ');
const until = (pg, sel, re, ms) => pg.waitForFunction(([s, r]) => new RegExp(r).test((document.querySelector(s) || {}).textContent || ''),
  [sel, re.source], { timeout: ms || 60000 }).catch(() => {});

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 1000 }, deviceScaleFactor: 2 });
  await ctx.route('**/*', (route) => (new URL(route.request().url()).hostname === HOST) ? route.continue() : route.abort());
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', (e) => errs.push(e.message));
  const sent = [];
  page.on('request', (r) => { if (r.url().includes('/preview/')) sent.push(r.headers()['cookie'] || ''); });
  await page.goto(BASE + '/preview');
  check((await page.title()).includes('preview'), 'the preview page opens without a sign-in');
  // 1. check a tract that is held, then one that is not
  const chk = '[data-acre-preview="check"]';
  await page.fill(`${chk} input[name=abstract]`, '346');
  await page.fill(`${chk} input[name=block]`, 'B');
  await page.fill(`${chk} input[name=section]`, '70');
  await page.click(`${chk} button[type=submit]`);
  await until(page, `${chk} .acp-out`, /Held:|not held|is not/, 120000);
  const held = await text(page, `${chk} .acp-out`);
  check(/Held: Section 70, Block B/.test(held) && /125 recorded instruments/.test(held) && /Clerk indexes held/.test(held)
    && !/638\.1|625\.0|unresolved/.test(held), 'check a tract: the pilot tract is held, with counts and dates, and no reading');
  await page.fill(`${chk} input[name=section]`, '999');
  await page.click(`${chk} button[type=submit]`);
  await until(page, `${chk} .acp-out`, /No tract with those numbers/);
  check(/No tract with those numbers is held here/.test(await text(page, `${chk} .acp-out`)),
    'a tract that is not held is said to be not held, with what the county holds');
  // 2. find land for a project
  const fnd = '[data-acre-preview="find"]';
  await page.fill(`${fnd} input[name=q]`, '600 to 700 acres in Martin County for a 1 MGD project');
  await page.click(`${fnd} button[type=submit]`);
  await until(page, `${fnd} .acp-out`, /meet it/, 120000);
  const found = await text(page, `${fnd} .acp-out`);
  check(/216 tracts meet it/.test(found) && /of 375 outlines considered/.test(found) && !/tx:48317/.test(found),
    'find land: how many tracts meet the project, never which');
  // 3. the Martin demonstration
  const demo = '[data-acre-preview="demo"]';
  await until(page, demo, /requirement is unresolved/, 120000);
  const steps = await page.$$eval(`${demo} li`, (l) => l.length);
  const dt = await text(page, demo);
  check(steps === 6 && /638\.1 acres/.test(dt) && /625\.0 acres/.test(dt) && /630-acre requirement is unresolved/.test(dt),
    'the Martin demonstration shows its six steps, the two measures and the unresolved requirement');
  // 4. the coverage explorer
  const cov = '[data-acre-preview="coverage"]';
  await page.waitForSelector(`${cov} tr[data-c]`, { timeout: 30000 });
  const rows = await page.$$eval(`${cov} tr[data-c]`, (r) => r.length);
  await page.fill(`${cov} .acp-q`, 'martin');
  const shown = await page.$$eval(`${cov} tr[data-c]`, (r) => r.filter((x) => !x.hidden).length);
  check(rows === 254 && shown === 1, 'the coverage explorer lists 254 counties and finds Martin');
  await shot(page, 'preview.png', true);
  // 5. request a demonstration
  const rq = '[data-acre-preview="request"]';
  await page.fill(`${rq} input[name=email]`, 'someone@example.com');
  await page.selectOption(`${rq} select[name=role]`, 'developer');
  await page.fill(`${rq} input[name=counties]`, 'Martin');
  await page.fill(`${rq} textarea[name=use]`, 'a 1 MGD project');
  await page.click(`${rq} button[type=submit]`);
  await until(page, `${rq} .acp-out`, /Received|not|needed/);
  check(/Received\. Kept for the team; no message is sent from here/.test(await text(page, `${rq} .acp-out`)),
    'a demonstration request is received, kept for the team, and nothing is sent');
  check(sent.length > 0 && sent.every((c) => c === ''), 'the preview sends no cookie with its calls');
  // 6. the operator's admin reads the analytics those made
  const adm = await browser.newContext();
  const li = await adm.request.post(BASE + '/api/login', { data: { email: 'demo@acreai.com', password: PASSWORD } });
  const an = await (await adm.request.get(BASE + '/api/v1/integration/preview/analytics')).json();
  const rqs = await (await adm.request.get(BASE + '/api/v1/integration/preview/requests')).json();
  check(li.status() === 200 && an.searches === 3 && an.completed === 2 && an.demo_requests === 1 && an.qualified_requests === 1
    && (rqs.requests || [])[0].email === 'someone@example.com',
    'signed in, the operator\'s admin reads 3 searches, 2 completed, 1 qualified request, and the request itself');
  // 7. phone width
  const ph = await browser.newContext({ viewport: { width: 400, height: 860 }, deviceScaleFactor: 1 });
  await ph.route('**/*', (route) => (new URL(route.request().url()).hostname === HOST) ? route.continue() : route.abort());
  const pp = await ph.newPage();
  await pp.goto(BASE + '/preview');
  await pp.waitForSelector('[data-acre-preview="coverage"] tr[data-c]', { timeout: 30000 });
  const sw = await pp.evaluate(() => [document.scrollingElement.scrollWidth, window.innerWidth]);
  check(sw[0] <= sw[1] + 1, 'no sideways scroll at 400 px');
  await shot(pp, 'preview-phone.png');
  console.log('page errors:', JSON.stringify(errs));
  check(errs.length === 0, 'no script errors on the page');
  await browser.close();
  console.log(fails ? `${fails} FAILED` : 'ALL PASSED');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error('FAILED', e); process.exit(1); });
