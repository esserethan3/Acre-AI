// The property workspace's workflows in a real browser: search, open, the tabs, a review decision, saving to a
// project, the four exports and a phone-width look. Every host but the portal's is blocked (basemap tiles too).
// Run against a portal started with ACRE_INTEGRATION=on:
//   ACRE_DEMO_PASSWORD=... node platform/integration/browser_check.js [http://127.0.0.1:8311]
// INTEG_EMAIL picks the account (the demo admin by default); INTEG_SHOTS, a folder, keeps screenshots.
const { chromium } = require('playwright');
const fs = require('fs');
const BASE = process.argv[2] || process.env.INTEG_BASE || 'http://127.0.0.1:8311';
const API = BASE + '/api/v1/integration';
const EMAIL = process.env.INTEG_EMAIL || 'demo@acreai.com';
const PASSWORD = process.env.ACRE_DEMO_PASSWORD || '';
const OUT = process.env.INTEG_SHOTS || '';
const HOST = new URL(BASE).hostname;
const UID = 'tx:48317:a346:bB:s70';
const PQ = 'min_acres=630&demand=1&unit=mgd&days=90&yield_gpm=250';
const shot = async (pg, name, full) => { if (OUT) await pg.screenshot({ path: `${OUT}/${name}`, fullPage: !!full }); };
let fails = 0;
const check = (ok, what) => { console.log(`${ok ? 'PASS' : 'FAIL'} ${what}`); if (!ok) fails++; };
async function context(browser, opts) {
  const ctx = await browser.newContext(opts);
  await ctx.route('**/*', (route) => {
    const u = new URL(route.request().url());
    return (u.hostname === HOST) ? route.continue() : route.abort();
  });
  const r = await ctx.request.post(BASE + '/api/login', { data: { email: EMAIL, password: PASSWORD } });
  check(r.status() === 200, 'sign in as the demo admin');
  return ctx;
}
(async () => {
  const browser = await chromium.launch();
  const ctx = await context(browser, { viewport: { width: 1400, height: 1000 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', (e) => errs.push(e.message));
  // 1. search by survey
  await page.goto(BASE + '/property');
  await page.fill('#pw-form input[name=abstract]', 'A-346');
  await page.fill('#pw-form input[name=block]', 'B');
  await page.fill('#pw-form input[name=section]', '70');
  await page.click('#pw-form button[type=submit]');
  await page.waitForSelector('#pw-results .pw-hit', { timeout: 30000 });
  const hits = await page.$$eval('#pw-results .pw-hit', (h) => h.map((x) => x.textContent.replace(/\s+/g, ' ').trim()));
  console.log('search hits:', JSON.stringify(hits));
  check(hits.length === 1 && /Abstract 346/.test(hits[0]) && /high confidence/.test(hits[0]), 'search A-346 Blk B Sec 70 finds the tract');
  // 2. a search for an account
  await page.fill('#pw-form input[name=abstract]', ''); await page.fill('#pw-form input[name=block]', '');
  await page.fill('#pw-form input[name=section]', '');
  await page.fill('#pw-form input[name=account]', '00600-00070-00100-000006');
  await page.click('#pw-form button[type=submit]');
  await page.waitForTimeout(1500);
  const hits2 = await page.$$eval('#pw-results .pw-hit', (h) => h.map((x) => x.textContent.replace(/\s+/g, ' ').trim()));
  console.log('account hits:', JSON.stringify(hits2));
  check(hits2.length === 1 && /spatial_overlap · low confidence/.test(hits2[0]),
    'the fourth account finds the tract by overlap at the crosswalk\'s own low confidence');
  // 3. open with the pilot's requirement and demand
  await page.goto(`${BASE}/property?uid=${UID}&${PQ}`);
  await page.waitForSelector('#pw-tabs button', { timeout: 60000 });
  await shot(page, 'show-01-overview.png');
  const ov = (await page.textContent('#pw-panel')).replace(/\s+/g, ' ');
  check(/unresolved/i.test(ov) && !/630[- ]acre match/i.test(ov), 'overview: the 630-acre requirement is unresolved, never a match');
  // 4. water tab
  await page.click('#pw-tabs button:nth-of-type(3)');
  await shot(page, 'show-03-water.png', true);
  const wt = (await page.textContent('#pw-panel')).replace(/\s+/g, ' ');
  await page.waitForSelector('#pw-lens .lens-part', { timeout: 120000 }).catch(() => {});
  const lt = (await page.textContent('#pw-lens')).replace(/\s+/g, ' ');
  check(/Supply/.test(lt) && /Demand/.test(lt) && /Disposal/.test(lt) && /no part of the Readiness Water score/.test(lt),
    'water: the oilfield lens opens in its three parts, apart from the Readiness Water score');
  await shot(page, 'show-03-water.png', true);
  check(/Nothing here says water is available/.test(wt) && /Oilfield water intelligence/.test(wt), 'water: the oilfield lens is separate and the never-guarantee line is there');
  // 4a'. the supply search around the property, from the Water tab's form, sized to the page's demand
  await page.fill('#pw-near input[name=within_mi]', '10');
  await page.click('#pw-near button[type=submit]');
  await page.waitForSelector('#pw-near-table tr:nth-of-type(2)', { timeout: 180000 }).catch(() => {});
  const nearRows = await page.$$eval('#pw-near-table tr', (t) => t.length).catch(() => 0);
  const nt = (await page.textContent('#pw-near-out')).replace(/\s+/g, ' ');
  check(nearRows > 2 && /Nothing here says water is available/.test(nt) && /For the district/.test(nt) && /acre-feet a year/.test(nt),
    'water: the supply search around the property lists tracts to investigate, sized to the demand, with questions');
  await shot(page, 'show-03b-near.png', true);
  // 4b. minerals tab: no disputed well is said to be on the tract
  await page.click('#pw-tabs button:nth-of-type(4)');
  await shot(page, 'show-04-minerals.png', true);
  const mt = await page.$$eval('#pw-panel table tr', (rs) => rs.map((r) => r.textContent.replace(/\s+/g, ' ')));
  const disp = mt.filter((r) => /map shows/.test(r));
  console.log('disputed rows:', disp.length);
  check(disp.length === 5 && !disp.some((r) => /on the tract/.test(r)), 'minerals: five wells shown as disputed, none as on the tract');
  // 5. title tab
  await page.click('#pw-tabs button:nth-of-type(6)');
  await shot(page, 'show-06-title.png', true);
  const tt = (await page.textContent('#pw-panel')).replace(/\s+/g, ' ');
  check(/1948-10-19/.test(tt) && /1958-10-18/.test(tt), 'title: the 1948 lease and the 1958 release are both there');
  // 6. review a match
  await page.click('#pw-tabs button:nth-of-type(10)');
  const confirmed = async () => ((await (await ctx.request.get(`${API}/reviews`)).json()).matches || [])
    .filter((m) => m.verification === 'confirmed');
  const had = (await confirmed()).length;
  const before = await page.$$eval('#pw-panel button[data-d=confirm]', (b) => b.length);
  const rowText = await page.$eval('#pw-panel button[data-d=confirm]', (b) => b.closest('tr').textContent.replace(/\s+/g, ' '));
  await page.click('#pw-panel button[data-d=confirm] >> nth=0');
  await page.waitForFunction((n) => document.querySelectorAll('#pw-panel button[data-d=confirm]').length === n - 1, before,
    { timeout: 30000 }).catch(() => {});
  const after = await page.$$eval('#pw-panel button[data-d=confirm]', (b) => b.length);
  const toast = await page.textContent('#toast');
  console.log('review row:', rowText.slice(0, 160), '| buttons', before, '->', after, '| toast', toast);
  check(after === before - 1, 'confirming a match takes it out of the review queue');
  const dec = await confirmed();
  console.log('decided:', JSON.stringify(dec.map((m) => [m.identifier.value, m.decided_by, m.decided_at])));
  check(dec.length === had + 1 && dec.every((m) => m.decided_by && m.decided_at),
    'the decision is stored with its reviewer and time');
  await shot(page, 'show-10-risks.png', true);
  // 6b. track a checklist item and move it to requested (the risks tab is open)
  await page.click('#pw-tabs button:nth-of-type(10)');
  await page.waitForSelector('#pw-checks button[data-track]', { timeout: 60000 });
  await page.click('#pw-checks tr:nth-of-type(2) button[data-track]');
  await page.waitForSelector('#pw-checks tr:nth-of-type(2) button[data-move="requested"]', { timeout: 30000 });
  await page.click('#pw-checks tr:nth-of-type(2) button[data-move="requested"]');
  await page.waitForFunction(() => /requested/.test((document.querySelector('#pw-checks tr:nth-of-type(2) td:nth-of-type(3)') || {}).textContent || ''),
    null, { timeout: 30000 }).catch(() => {});
  const tracked = (await (await ctx.request.get(`${API}/property/${encodeURIComponent(UID)}/requests`)).json()).requests || [];
  check(tracked.length === 1 && tracked[0].status === 'requested',
    'a checklist item is tracked from the page and marked requested, and nothing is sent');
  // 7. save to the first project
  const opts = await page.$$eval('#pw-project option', (o) => o.map((x) => x.value));
  await page.selectOption('#pw-project', opts[1]);
  await page.click('#pw-save');
  await page.waitForFunction(() => /Saved/.test(document.querySelector('#toast').textContent), null, { timeout: 15000 }).catch(() => {});
  const sv = await (await ctx.request.get(`${API}/saved`)).json();
  console.log('saved:', JSON.stringify(sv).slice(0, 300));
  check((sv.saved || []).some((s) => s.uid === UID && String(s.project_id) === opts[1]), 'the property is saved to the project with its requirement');
  // 7b. the saved property is watched: its Activity tab reports no change since the snapshot
  await page.click('#pw-tabs button:nth-of-type(11)');
  await page.waitForFunction(() => /No change observed|What changed/.test(document.querySelector('#pw-watch').textContent),
    null, { timeout: 60000 }).catch(() => {});
  const watch = (await page.textContent('#pw-watch')).replace(/\s+/g, ' ');
  check(/No change observed in the records since the snapshot/.test(watch) && /nothing is sent/.test(watch),
    'the saved property is watched: no change observed since its snapshot, and nothing is sent');
  // 7b'. the saved property moves along the pipeline, and its history keeps the move as the user's own
  await page.selectOption('#pw-stage select[name=stage]', 'viewed').catch(() => {});
  await page.fill('#pw-stage input[name=reason]', 'first look at the records').catch(() => {});
  await page.click('#pw-stage button[type=submit]').catch(() => {});
  await page.waitForFunction(() => /identified → viewed/.test((document.querySelector('#pw-hist') || {}).textContent || ''),
    null, { timeout: 30000 }).catch(() => {});
  const hist = (await page.textContent('#pw-watch')).replace(/\s+/g, ' ');
  check(/Stage: viewed since/.test(hist) && /identified → viewed: first look at the records \(you\)/.test(hist)
    && /Saved \(identified\)/.test(hist), 'the saved property moves to viewed with its reason, and its history keeps the move as yours');
  await shot(page, 'show-11-activity.png', true);
  // 7b''. the saved properties by stage
  await page.click('#pw-sp-open');
  await page.waitForFunction(() => /Saved properties, by stage/.test(document.querySelector('#pw-results').textContent), null,
    { timeout: 30000 }).catch(() => {});
  const spText = (await page.textContent('#pw-results')).replace(/\s+/g, ' ');
  check(/viewed \(1\)/.test(spText) && spText.includes(UID), 'the saved properties are listed by stage, the tract under viewed');
  // 7c. the coverage explorer: every county, kind by kind, and one county's parts
  await page.click('#pw-cov-open');
  await page.waitForSelector('#pw-cov tr[data-c]', { timeout: 30000 });
  const covRows = await page.$$eval('#pw-cov tr[data-c]', (r) => r.length);
  await page.fill('#pw-cov-q', 'mart');
  const shown = await page.$$eval('#pw-cov tr[data-c]', (r) => r.filter((x) => !x.hidden).map((x) => x.dataset.c));
  await page.click('#pw-cov button[data-county="Martin"]');
  await page.waitForFunction(() => /Martin County/.test((document.querySelector('#pw-cov-one') || {}).textContent || ''),
    null, { timeout: 30000 }).catch(() => {});
  const one = (await page.textContent('#pw-cov-one')).replace(/\s+/g, ' ');
  check(covRows === 254 && shown.length === 1 && shown[0] === 'martin' && /Clerk indexes held/.test(one)
    && /Document images team only/.test(one) && /Renovo is not connected/.test(one),
    'the coverage explorer lists 254 counties, finds Martin, and tells its kinds apart in words');
  await shot(page, 'show-coverage.png', true);
  // 7c'. infrastructure near the tract, from the held layers
  await page.click('#pw-tabs button:nth-of-type(7)');
  await page.waitForSelector('#pw-infra', { timeout: 60000 });
  const infra = (await page.textContent('#pw-panel')).replace(/\s+/g, ' ');
  check(/SH0137/.test(infra) && /Stanton Municipal/.test(infra) && /Electric utility territory/.test(infra)
    && /Not held: transmission lines and substations/.test(infra),
    'infrastructure: the nearest highway, airport and rail from the held layers, the territories, and what is not held');
  // 7d. feasibility: a base scenario worked through on both acreage measures, with the formulas
  await page.click('#pw-tabs button:nth-of-type(9)');
  await page.waitForSelector('#pw-feas-form', { timeout: 60000 });
  for (const [k, v] of [['price_per_acre', '1000'], ['well_drilling', '100000'], ['revenue_per_year', '150000'],
    ['hold_years', '10'], ['discount_rate_pct', '8']]) await page.fill(`#pw-feas-form input[name="base.${k}"]`, v);
  await page.click('#pw-feas-form button[type=submit]');
  await page.waitForSelector('#pw-feas-res', { timeout: 60000 });
  const feas = (await page.textContent('#pw-feas-out')).replace(/\s+/g, ' ');
  check(/\$638,100/.test(feas) && /\$625,000/.test(feas) && /Net present value/.test(feas) && /net present value = /.test(feas)
    && /The report with these scenarios/.test(feas),
    'feasibility: a base scenario on both acreage measures ($638,100 and $625,000 of land), with its formulas and report');
  await shot(page, 'show-09-financial.png', true);
  // 8. the seven exports (the workbook and the PDF are read as bytes: they begin PK and %PDF)
  for (const [f, type, must] of [['report.md', 'text/markdown', /Requirement of 630 acres: unresolved/],
    ['report.html', 'text/html', /unresolved/], ['instruments.csv', 'text/csv', /filed/],
    ['places.geojson', 'json', /FeatureCollection/], ['places.kml', 'kml', /<kml xmlns/],
    ['workbook.xlsx', 'spreadsheetml', /^PK/], ['report.pdf', 'application/pdf', /^%PDF/]]) {
    const r = await ctx.request.get(`${API}/property/${UID}/${f}?${PQ}`);
    const body = await r.text();
    console.log(f, r.status(), r.headers()['content-type'], body.length, 'bytes');
    check(r.status() === 200 && (r.headers()['content-type'] || '').includes(type) && must.test(body), `export ${f}`);
    if (OUT) fs.writeFileSync(`${OUT}/export-${f}`, await r.body());
  }
  // 9. the printable report rendered
  const rp = await ctx.newPage();
  await rp.goto(`${API}/property/${UID}/report.html?${PQ}`);
  await shot(rp, 'show-report.png');
  // 9a. a project in a sentence, and the water evidence search
  await page.goto(`${BASE}/property`);
  await page.fill('#pw-find input[name=q]', '600 to 700 acres in Martin County for a 1 MGD project');
  await page.click('#pw-find button[type=submit]');
  await page.waitForSelector('#pw-results .pw-why', { timeout: 120000 }).catch(() => {});
  const proj = await page.$$eval('#pw-results .pw-hit', (h) => h.map((x) => x.textContent.replace(/\s+/g, ' ')));
  check(proj.length > 0 && /tx:48317:a346:bB:s70/.test(proj[0]) && /met/.test(proj[0]),
    'a project in a sentence lists the tracts that meet it, the researched one first, each with why');
  await shot(page, 'show-project.png', true);
  await page.fill('#pw-water input[name=aquifer]', 'edwards');
  await page.click('#pw-water button[type=submit]');
  await page.waitForFunction(() => /outlines match/.test(document.querySelector('#pw-results').textContent), null,
    { timeout: 120000 }).catch(() => {});
  const wtext = (await page.textContent('#pw-results')).replace(/\s+/g, ' ');
  check(/outlines match/.test(wtext) && /EDWARDS/i.test(wtext) && /Nothing here says water is available/.test(wtext),
    'the water evidence search lists tracts over the Edwards-Trinity and says what it is not');
  // 9a'. keep the water evidence search, check it again from the saved searches, then remove it
  await page.fill('#pw-results form.pw-ss-save input[name=name]', 'Edwards-Trinity tracts, Martin County');
  await page.click('#pw-results form.pw-ss-save button[type=submit]');
  await page.waitForFunction(() => /Saved:/.test(document.querySelector('#pw-results').textContent), null,
    { timeout: 120000 }).catch(() => {});
  await page.click('#pw-ss-open');
  await page.waitForSelector('#pw-ss-table', { timeout: 60000 }).catch(() => {});
  const ssRows = await page.$$eval('#pw-ss-table tr:not([hidden])', (t) => t.length).catch(() => 0);
  await page.click('#pw-ss-table button[data-ss-check]').catch(() => {});
  await page.waitForFunction(() => / entered, /.test((document.querySelector('#pw-ss-table') || {}).textContent || ''),
    null, { timeout: 120000 }).catch(() => {});
  const ssText = (await page.textContent('#pw-results')).replace(/\s+/g, ' ');
  check(ssRows === 2 && /Edwards-Trinity tracts, Martin County/.test(ssText) && /0 tracts entered, 0 tracts left/.test(ssText)
    && /nothing is sent/.test(ssText), 'the water evidence search is kept, and checked again no tract entered or left');
  await shot(page, 'show-searches.png', true);
  await page.click('#pw-ss-table button[data-ss-del]').catch(() => {});
  await page.waitForFunction(() => /No saved search yet/.test(document.querySelector('#pw-results').textContent), null,
    { timeout: 60000 }).catch(() => {});
  check(/No saved search yet/.test(await page.textContent('#pw-results')), 'a kept search can be removed');
  // 9a''. notices: a check of the saved items makes a notice only from an observed change
  await page.click('#pw-nt-open');
  await page.waitForSelector('#pw-nt-sweep', { timeout: 30000 }).catch(() => {});
  await page.click('#pw-nt-sweep').catch(() => {});
  await page.waitForFunction(() => /new notice/.test((document.querySelector('#pw-nt-out') || {}).textContent || ''), null,
    { timeout: 120000 }).catch(() => {});
  const ntText = (await page.textContent('#pw-results')).replace(/\s+/g, ' ');
  check(/Provider: outbox/.test(ntText) && /Checked 1 saved property and 0 kept searches: 0 new notices/.test(ntText)
    && /No notice yet/.test(ntText), 'a check of the saved items with nothing changed makes no notice; the provider is the outbox');
  // 9b. the pilot list and an account property without a dossier
  await page.goto(`${BASE}/property`);
  await page.click('#pw-pilot');
  await page.waitForSelector('#pw-results .pw-hit', { timeout: 120000 }).catch(() => {});
  const pilotHits = await page.$$eval('#pw-results .pw-hit', (h) => h.length);
  check(pilotHits === 25, 'the pilot lists 25 Martin County tracts chosen by rule');
  await shot(page, 'show-pilot.png', true);
  // 9b'. two pilot tracts side by side
  const pickBoxes = await page.$$('#pw-results .pw-cmp-pick');
  await pickBoxes[0].check(); await pickBoxes[1].check();
  await page.click('#pw-cmp-go');
  await page.waitForSelector('#pw-cmp-table', { timeout: 120000 }).catch(() => {});
  const cmpRows = await page.$$eval('#pw-cmp-table tr', (t) => t.map((r) => r.children.length));
  const cmpText = (await page.textContent('#pw-cmp').catch(() => '')).replace(/\s+/g, ' ');
  check(cmpRows.length >= 17 && cmpRows.every((n) => n === 3) && /no combined score/.test(cmpText) && /638\.1/.test(cmpText),
    'two pilot tracts side by side, read from their own workspaces, with no combined score');
  await shot(page, 'show-compare.png', true);
  await page.goto(`${BASE}/property?uid=tx:48317:cad:00600-00069-00100-000000&min_acres=645`);
  await page.waitForSelector('#pw-tabs button', { timeout: 120000 });
  const ov69 = (await page.textContent('#pw-panel')).replace(/\s+/g, ' ');
  await page.click('#pw-tabs button:nth-of-type(6)');
  const t69 = (await page.textContent('#pw-panel')).replace(/\s+/g, ' ');
  const docRows = await page.$$eval('#pw-panel table tr', (r) => r.length - 1);
  check(/not established/.test(ov69) && /unresolved/i.test(ov69) && /No research dossier/.test(t69) && docRows === 171,
    'an account without a dossier opens: no survey unit claimed, the 645-acre requirement unresolved, 171 linked documents');
  await shot(page, 'show-account-title.png', true);
  // 10. phone width
  const ph = await browser.newContext({ viewport: { width: 400, height: 860 }, deviceScaleFactor: 1 });
  await ph.route('**/*', (route) => (new URL(route.request().url()).hostname === HOST) ? route.continue() : route.abort());
  await ph.request.post(BASE + '/api/login', { data: { email: EMAIL, password: PASSWORD } });
  const pp = await ph.newPage();
  await pp.goto(`${BASE}/property?uid=${UID}&${PQ}`);
  await pp.waitForSelector('#pw-tabs button', { timeout: 60000 });
  const sw = await pp.evaluate(() => [document.scrollingElement.scrollWidth, window.innerWidth]);
  console.log('phone scrollWidth/innerWidth', sw);
  check(sw[0] <= sw[1] + 1, 'no sideways scroll at 400 px');
  await shot(pp, 'phone.png');
  console.log('page errors:', JSON.stringify(errs));
  check(errs.length === 0, 'no script errors on the page');
  await browser.close();
  console.log(fails ? `${fails} FAILED` : 'ALL PASSED');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error('FAILED', e); process.exit(1); });
