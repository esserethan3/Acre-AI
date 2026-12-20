// The subsurface viewer in a real browser: the scene loads with real wells, the layers and the classes draw, a well
// is selected and inspected, the timeline replays, a measurement is taken, the views and exports answer, and a phone
// width works. Production: a well's months and fitted curves, a shared lease's modelled allocation, the groups, the type
// curve and the operators by number. Every host but the portal's is blocked. Run against a portal started with ACRE_SUBSURFACE=on:
//   ACRE_DEMO_PASSWORD=... node platform/subsurface/browser_check.js [http://127.0.0.1:8411]
// SUBSURFACE_SHOTS, a folder, keeps screenshots.
const { chromium } = require('playwright');
const BASE = process.argv[2] || process.env.SUBSURFACE_BASE || 'http://127.0.0.1:8411';
const EMAIL = process.env.SUBSURFACE_EMAIL || 'demo@acreai.com';
const PASSWORD = process.env.ACRE_DEMO_PASSWORD || '';
const OUT = process.env.SUBSURFACE_SHOTS || '';
const HOST = new URL(BASE).hostname;
const PID = 'tx:48317:a346:bB:s70';
let fails = 0;
const check = (ok, what) => { console.log(`${ok ? 'PASS' : 'FAIL'} ${what}`); if (!ok) fails++; };
const shot = async (pg, name) => { if (OUT) await pg.screenshot({ path: `${OUT}/${name}` }); };
(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
  await ctx.route('**/*', (route) => (new URL(route.request().url()).hostname === HOST ? route.continue() : route.abort()));
  const lr = await ctx.request.post(BASE + '/api/login', { data: { email: EMAIL, password: PASSWORD } });
  check(lr.status() === 200, 'sign in');
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', (e) => errs.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
  const t0 = Date.now();
  await page.goto(`${BASE}/subsurface?pid=${encodeURIComponent(PID)}`);
  await page.waitForFunction(() => window.__subsurface && window.__subsurface.ready, null, { timeout: 90000 });
  const loadMs = Date.now() - t0;
  console.log(`scene ready in ${loadMs} ms`);
  await page.waitForTimeout(1500);
  await shot(page, 'sub-01-iso.png');
  const info = await page.evaluate(() => {
    const s = window.__subsurface.state;
    return { wells: s.sc.wells.length, byClass: s.sc.counts.by_class, under: s.sc.counts.under_property,
             surfaces: Object.keys((s.sc.formations || {}).surfaces || {}), water: ((s.sc.water || {}).wells || []).length,
             title: document.querySelector('#propTitle').textContent };
  });
  console.log(JSON.stringify(info));
  check(info.wells > 50 && info.byClass.B > 50, 'real wells load: more than fifty, most of them class B');
  check(!info.byClass.A, 'no well is drawn as surveyed (class A): none has survey stations here');
  check(info.under >= 10, 'paths pass under the property');
  check(info.surfaces.includes('Wolfcamp') && info.surfaces.includes('Dean'), 'formation surfaces from filed tops');
  check(/Section 70/.test(info.title), 'the property is Section 70');
  // frame rate over two seconds
  const fps = await page.evaluate(() => new Promise((res) => { let n = 0; const t = performance.now();
    const f = () => { n++; if (performance.now() - t < 2000) requestAnimationFrame(f); else res(n / ((performance.now() - t) / 1000)); };
    requestAnimationFrame(f); }));
  console.log(`frames a second (software rendering): ${fps.toFixed(1)}`);
  // select the well with the most footage under the property
  const sel = await page.evaluate(() => {
    const s = window.__subsurface.state;
    let best = -1, ft = -1;
    s.sc.wells.forEach((w, i) => { const v = (w.relation || {}).path_under_property_plan_ft || 0; if (w.class === 'B' && w.horizontal && v > ft) { ft = v; best = i; } });
    window.__subsurface.select(best); return s.sc.wells[best].api;
  });
  await page.waitForTimeout(800);
  const insp = (await page.textContent('#inspector')).replace(/\s+/g, ' ');
  check(insp.includes(sel) && /Approximate/.test(insp) && /estimated/.test(insp), `inspector for ${sel}: class B with its estimated parts`);
  check(/not shown \(data rules\)/.test(insp), 'operator and lease names are not shown');
  check(/Operator \(P-5\)/.test(insp) && /Surface tract/.test(insp) && /Section \d+, Block \w+/.test(insp), 'the inspector gives the operator, lease and field by number and the surface tract by number');
  const wrh = await page.getAttribute('#inspector [data-wrep="html"]', 'href');
  const wr = wrh ? await ctx.request.get(new URL(wrh, BASE).toString()) : null;
  const wrt = wr ? await wr.text() : '';
  check(!!wr && wr.status() === 200 && wrt.includes(`Well ${sel}`) && /Open questions/.test(wrt) && /the numbers stand for them/.test(wrt), `the inspector links ${sel}'s own report, with its open questions and no name`);
  check(/Production/.test(insp) && /(own production|the lease's production|Basis)/.test(insp), 'production is shown with its basis');
  check(/Documents/.test(insp) && /robots/.test(insp), 'documents link out, and say why the completion records are not read');
  await shot(page, 'sub-02-selected.png');
  await page.click('[data-cam="east"]'); await page.waitForTimeout(1200);
  await shot(page, 'sub-03-east.png');
  // colour by landing, then the section along the lateral
  await page.selectOption('#colorBy', 'landing'); await page.waitForTimeout(400);
  const leg = await page.textContent('#legend');
  check(/inference/.test(leg), 'the landing legend says it is an inference');
  await page.click('#btnSecLat'); await page.waitForTimeout(1200);
  await shot(page, 'sub-04-section.png');
  // timeline back to 2015: no horizontal drawn completed after it
  await page.evaluate(() => { const s = window.__subsurface.state; const r = s.dateRange; const a = Date.parse(r[0]), b = Date.parse(r[1]);
    window.__subsurface.setTime(Math.round(1000 * (Date.parse('2015-01-01') - a) / (b - a))); });
  await page.waitForTimeout(600);
  const t2015 = await page.evaluate(() => window.__subsurface.state.time);
  check(t2015 && t2015.slice(0, 4) === '2014' || t2015.slice(0, 4) === '2015', `the timeline reads ${t2015}`);
  await page.click('[data-cam="iso"]'); await page.waitForTimeout(1000);
  await shot(page, 'sub-05-2015.png');
  await page.evaluate(() => window.__subsurface.setTime(1000));
  // measurement between two laterals through the API
  const m = await page.evaluate(async (pid) => {
    const s = window.__subsurface.state; const hz = s.sc.wells.filter((w) => w.horizontal && w.class === 'B' && (w.relation.path_under_property_plan_ft || 0) > 0);
    const r = await fetch(`/api/v1/subsurface/measure?pid=${encodeURIComponent(pid)}&a=${hz[0].api8}&b=${hz[1].api8}`); return r.json();
  }, PID);
  check(m.separation && m.separation.distance_ft > 0 && /indicative/.test(m.qualifier), 'well-to-well separation answers, as indicative');
  // where a picked point lies: its depth, the property's edge, the tract, the unit and the unit's thickness there
  const hz0 = await page.evaluate(() => { const s = window.__subsurface.state; const w = s.sc.wells.find(x => x.horizontal && x.class === 'B' && x.heel && x.landing && x.landing.unit && (x.relation.path_under_property_plan_ft || 0) > 0); return { x: (w.heel.x + w.toe.x) / 2, y: (w.heel.y + w.toe.y) / 2, z: w.heel.z, well: s.sc.wells.indexOf(w), api: w.api, unit: w.landing.unit }; });
  await page.evaluate(p => window.__subsurface.measureAt([{ x: p.x, y: p.y, z: p.z, well: p.well }]), hz0);
  await page.waitForFunction(() => /Point 1/.test(document.querySelector('#measureOut').textContent), null, { timeout: 30000 }).catch(() => null);
  const mtx = await page.evaluate(() => document.querySelector('#measureOut').textContent.replace(/\s+/g, ' '));
  check(mtx.includes(`in the ${hz0.unit} by the interpolated tops`) && /ft below the scene's ground/.test(mtx) && /from its edge in plan/.test(mtx) && /Section \d+, Block/.test(mtx) && /thick here/.test(mtx) && /never a log pick/.test(mtx),
    `where a picked point lies: the middle of ${hz0.api}'s lateral in the ${hz0.unit}, its depth, the property's edge, the tract and the unit's thickness there`);
  await page.evaluate(() => window.__subsurface.measureAt(null));
  // the table views
  for (const v of ['wells', 'formations', 'production', 'water', 'stories', 'report']) {
    await page.click(`.tabs button[data-view="${v}"]`); await page.waitForTimeout(v === 'water' ? 2500 : 500);
    const txt = (await page.textContent('#tableView')).replace(/\s+/g, ' ');
    check(txt.length > 80, `the ${v} view answers`);
    if (v === 'water') { check(/By landing unit, reported/.test(txt) && /By operator number, reported/.test(txt) && /Pads: \d+, holding \d+ of the \d+ horizontals/.test(txt) && /not a pad record/.test(txt), 'water: reported intensity by landing unit and operator number, and pads read from surface locations with their water'); check(/gal per perforated foot/.test(txt), 'water: reported intensity per perforated foot'); check(/Injection and disposal wells round the property \(\d+\)/.test(txt) && /not what was injected/.test(txt), 'water: the injection and disposal wells round the property, a permit and not what was injected'); await shot(page, 'sub-06-water.png'); }
    if (v === 'production') check(/never split/.test(txt), 'production: a lease\'s oil is never split');
  }
  await page.click('.tabs button[data-view="viewer"]');
  // a story step
  await page.click('.tabs button[data-view="stories"]'); await page.click('[data-story="0"]'); await page.waitForTimeout(1500);
  check(!(await page.isHidden('#banner')), 'a story plays its first step');
  await shot(page, 'sub-07-story.png');
  // the report and the exports
  for (const [q, re] of [['report?fmt=html', /Open questions/], ['report?fmt=md', /## The wells/], ['export?fmt=csv', /^api,/],
                         ['export?fmt=geojson', /FeatureCollection/], ['export?fmt=kml', /<kml/], ['export?fmt=points', /not a survey station/]]) {
    const [p, qs] = q.split('?');
    const r = await ctx.request.get(`${BASE}/api/v1/subsurface/${p}?pid=${encodeURIComponent(PID)}&${qs}`);
    const body = await r.text();
    check(r.status() === 200 && re.test(body), `${q} answers`);
  }
  // the land research: counts and the property workspace, never the research's own prose
  await page.evaluate(() => window.__subsurface.select(null));
  const land = await page.evaluate(() => ({ text: document.querySelector('#inspector').innerText, href: (document.querySelector('#inspector a.btnlink') || {}).getAttribute ? document.querySelector('#inspector a.btnlink').getAttribute('href') : '' }));
  check(/land, minerals and title research/i.test(land.text) && /^\/property\?uid=/.test(land.href), 'the property card links the county research and the property workspace');
  // production: a well's own months with fitted curves, a shared lease with its modelled allocation, the tab
  const picks = await page.evaluate(() => {
    const ws = window.__subsurface.state.sc.wells, mo = w => ((w.production || {}).monthly || {});
    return [ws.findIndex(w => mo(w).decline && w.horizontal), ws.findIndex(w => mo(w).allocated)];
  });
  check(picks[0] >= 0 && picks[1] >= 0, 'the scene holds a fitted well of its own lease and a shared-lease allocation');
  await page.evaluate((i) => window.__subsurface.select(i), picks[0]);
  await page.waitForFunction(() => { const c = document.querySelector('#prodChart'); return c && c.__chart; }, null, { timeout: 20000 }).catch(() => null);
  const own = await page.evaluate(() => ({ chart: !!(document.querySelector('#prodChart') || {}).__chart,
    key: (document.querySelector('#prodKey') || {}).innerText || '', fit: (document.querySelector('#prodFit') || {}).innerText || '' }));
  check(own.chart && /modified hyperbolic \(modelled\)/.test(own.key) && /Best by AIC/.test(own.fit), 'a well of its own lease: its months drawn, four curves fitted and said to be modelled');
  if (OUT) await page.locator('#inspector').screenshot({ path: `${OUT}/sub-09-production.png` });
  await page.evaluate((i) => window.__subsurface.select(i), picks[1]);
  await page.waitForFunction(() => { const c = document.querySelector('#prodChart'); return c && c.__chart; }, null, { timeout: 20000 }).catch(() => null);
  const sh = await page.evaluate(() => (document.querySelector('#prodKey') || {}).innerText || '');
  check(/the lease's/.test(sh) && /allocated by well test \(modelled\)/.test(sh), "a shared lease: the lease's months, and this well's share drawn as a model");
  await page.selectOption('#colorBy', 'per1000_first12');
  await page.waitForTimeout(400);
  const lg = await page.evaluate(() => document.querySelector('#legend').innerText);
  check(/a well's own/.test(lg), 'per-foot colour is a well\'s own production, said on the legend');
  await page.selectOption('#colorBy', 'eur');
  await page.waitForTimeout(400);
  check(/not reserves/.test(await page.evaluate(() => document.querySelector('#legend').innerText)), 'modelled recovery is said not to be reserves');
  await page.selectOption('#colorBy', 'class');
  await page.evaluate(() => window.__subsurface.select(null));
  await page.click('.tabs button[data-view=production]');
  await page.waitForFunction(() => document.querySelectorAll('#cmpOut tr').length > 1 && document.querySelectorAll('#opOut tr').length > 1 && (document.querySelector('#tcChart') || {}).__chart, null, { timeout: 30000 }).catch(() => null);
  const tab = await page.evaluate(() => ({ groups: document.querySelectorAll('#cmpOut tr').length - 1, ops: document.querySelectorAll('#opOut tr').length - 1,
    tc: !!(document.querySelector('#tcChart') || {}).__chart, codes: [...document.querySelectorAll('#opOut code')].map(c => c.textContent) }));
  check(tab.groups > 0 && tab.ops > 0 && tab.tc, `the production tab: ${tab.groups} groups, ${tab.ops} operators, a type curve`);
  check(tab.codes.length > 0 && tab.codes.every(c => /^\d+$/.test(c)), 'operators are numbers, never names');
  await shot(page, 'sub-10-production-tab.png');
  // operators by number, statewide: a profile, isolated in 3D, followed, marked seen and compared; numbers only
  const opNo = tab.codes[0], opNo2 = tab.codes.find(c => c !== tab.codes[0]);
  const old = await page.$(`#opWatch [data-op="${opNo}"]`);
  if (old) { await page.click(`#opWatch tr:has([data-op="${opNo}"]) [data-wrm]`); await page.waitForFunction((no) => !document.querySelector(`#opWatch [data-op="${no}"]`), opNo, { timeout: 30000 }); }
  await page.click(`#opOut [data-op="${opNo}"]`);
  await page.waitForFunction(() => document.querySelector('#opCard') && (document.querySelector('#opProd') || {}).__chart !== undefined, null, { timeout: 60000 }).catch(() => null);
  const opt = await page.textContent('#opProfile');
  check(/(current|historical)/.test(opt) && /Numbers only/.test(opt) && /P-5 status code/.test(opt) && /credited to the number that filed it/.test(opt), `operators: the profile of ${opNo}, its standing and P-5 code, numbers only`);
  const ins = await (await ctx.request.get(`${BASE}/api/v1/subsurface/operators/${opNo}?pid=${encodeURIComponent(PID)}`)).json();
  await page.evaluate(() => document.querySelector('#opCard').scrollIntoView());
  await shot(page, 'sub-16-operator.png');
  if (opNo2) {
    await page.fill('#opCmpNo', opNo2);
    await page.click('#opCmpGo');
    await page.waitForFunction(() => document.querySelectorAll('#opCmpOut tr').length > 10, null, { timeout: 60000 }).catch(() => null);
    const ct = await page.textContent('#opCmpOut');
    check(ct.includes(opNo) && ct.includes(opNo2) && /latest full year/.test(ct), `operators: ${opNo} and ${opNo2} compared row by row`);
  }
  await page.click('#opFollow');
  await page.waitForFunction((no) => document.querySelector(`#opWatch [data-op="${no}"]`), opNo, { timeout: 30000 }).catch(() => null);
  const wt = await page.textContent('#opWatch');
  check(wt.includes(opNo) && /Nothing is sent/.test(wt), `operators: ${opNo} followed in the workspace; nothing is sent`);
  await page.click(`#opWatch tr:has([data-op="${opNo}"]) [data-wseen]`);
  await page.waitForFunction((no) => /^0 of/.test((document.querySelector(`#opWatch tr:has([data-op="${no}"]) td:nth-child(4)`) || {}).textContent || ''), opNo, { timeout: 30000 }).catch(() => null);
  check(/^0 of/.test(await page.textContent(`#opWatch tr:has([data-op="${opNo}"]) td:nth-child(4)`)), 'operators: marked seen, nothing new until a refresh adds something');
  await page.click(`#opWatch tr:has([data-op="${opNo}"]) [data-wrm]`);
  await page.click('#opIso');
  await page.waitForFunction(() => document.querySelector('#tableView').hidden, null, { timeout: 30000 });
  const opIso = await page.evaluate(() => ({ n: window.__subsurface.visible(), sel: document.querySelector('#fOperator').value }));
  check(opIso.sel === opNo && opIso.n === ins.in_scene.now + ins.in_scene.last && opIso.n > 0, `operators: only ${opNo}'s ${opIso.n} bores shown in 3D`);
  await page.evaluate(() => window.__subsurface.isolateOperator(''));
  check(await page.evaluate(() => window.__subsurface.visible()) > opIso.n, 'operators: every well back when the filter is cleared');
  await page.click('.tabs button[data-view=production]');
  // the survey queue: an analyst's upload of a short SYNTHETIC survey waits; an administrator rejects it here, so the
  // scene is left as it was (an accepted survey would make the well class A in this throwaway database)
  const an = await browser.newContext();
  const al = await an.request.post(BASE + '/api/login', { data: { email: 'analyst@acreai.com', password: PASSWORD } });
  const up = al.status() === 200 ? await an.request.post(`${BASE}/api/v1/subsurface/surveys`, { data: { api: '42-317-44895', azimuth_reference: 'true', source_note: 'synthetic, the browser check', text: 'MD,INC,AZI\n0,0,0\n1000,0.5,10\n2000,1.0,20\n' } }) : null;
  const uj = up ? await up.json() : {};
  check(!!up && up.status() === 200 && uj.status === 'pending', 'an analyst uploads a survey and it waits for review');
  await an.close();
  await page.click('.tabs button[data-view=surveys]');
  await page.waitForFunction((id) => !!document.querySelector(`#svQueue [data-id="${id}"][data-dec="reject"]`), uj.id, { timeout: 20000 }).catch(() => null);
  const queued = await page.evaluate(() => ({ form: !!document.querySelector('#svForm textarea'), rows: document.querySelectorAll('#svQueue tr').length - 1 }));
  check(queued.form && queued.rows >= 1, `the Surveys tab: the upload form and the queue (${queued.rows} in it)`);
  if (uj.id) {
    await page.click(`#svQueue [data-id="${uj.id}"][data-dec="reject"]`);
    await page.waitForFunction((id) => !document.querySelector(`#svQueue [data-id="${id}"]`), uj.id, { timeout: 20000 }).catch(() => null);
    const st = await (await ctx.request.get(`${BASE}/api/v1/subsurface/surveys/${uj.id}`)).json();
    check(st.status === 'rejected', 'an administrator rejects it from the queue; the well stays as its records draw it');
  }
  await shot(page, 'sub-11-surveys.png');
  // the maps drawn from the formation surfaces, and the contours in 3D
  await page.click('.tabs button[data-view=formations]');
  await page.waitForFunction(() => /Picks used/.test((document.querySelector('#fmStats') || {}).textContent || ''), null, { timeout: 30000 });
  const fm = await page.evaluate(() => ({ drawn: !!document.querySelector('#fmMap').__map, note: document.querySelector('#fmNote').textContent }));
  check(fm.drawn && /It is not a geological model/.test(fm.note), 'a structure map from the filed tops, said not to be a geological model');
  await page.selectOption('#fmKind', 'isopach');
  await page.waitForFunction(() => /Thickness/.test(document.querySelector('#fmStats').textContent), null, { timeout: 30000 });
  const iso = (await page.textContent('#fmStats')).replace(/\s+/g, ' ');
  check(/Nodes where the surfaces cross/.test(iso) && /an indication/.test(iso), 'a thickness map, its crossings counted and its error an indication');
  await page.evaluate(() => { const m = document.querySelector('#fmMap'); document.querySelector('#tableView').scrollTop = m.offsetTop - 60; });
  await shot(page, 'sub-13-isopach.png');
  await page.click('.tabs button[data-view=viewer]');
  await page.check('[data-layer=contours]');
  await page.waitForTimeout(500);
  const cl = await page.evaluate(() => { const g = window.__subsurface.groups.contours; let n = 0; g.children.forEach(o => { n += o.geometry.getAttribute('position').count / 2; }); return { on: g.visible, n }; });
  check(cl.on && cl.n > 100, `structure contours drawn on the surfaces in 3D (${cl.n} segments)`);
  await page.uncheck('[data-layer=contours]');
  // economics: a new well on the type curve with a stated cost, then a water scenario; every input says its source
  await page.click('.tabs button[data-view=economics]');
  await page.waitForSelector('#ecForm button[type=submit]', { timeout: 30000 });
  await page.check('input[name=emode][value=typecurve]');
  await page.fill('#ew_capex_usd', '7500000');
  await page.click('#ecForm button[type=submit]');
  await page.waitForSelector('#ecChart', { timeout: 60000 });
  const ec = (await page.textContent('#ecOut')).replace(/\s+/g, ' ');
  check(/Present value at 10/.test(ec) && /Low.*Base.*High/.test(ec) && /stated/.test(ec) && /example/.test(ec) && /statute/.test(ec),
    'economics: three cases on a new well, each input said as stated, an example or statute');
  check(/not a valuation/.test(ec) && /not reserves|not a forecast of any permit/.test(ec), 'economics: said to be a research scenario, never a valuation');
  await page.evaluate(() => { const o = document.querySelector('#ecOut'); document.querySelector('#tableView').scrollTop = o.offsetTop - 10; });
  await shot(page, 'sub-12-economics.png');
  await page.check('input[name=emode][value=water]');
  await page.waitForSelector('#ecDem');
  await page.fill('#ex_supply_bpd', '5000');
  await page.click('#ecForm button[type=submit]');
  await page.waitForFunction(() => /three demand cases/.test(document.querySelector('#ecOut').textContent), null, { timeout: 60000 });
  const ew = (await page.textContent('#ecOut')).replace(/\s+/g, ' ');
  check(/Break-even price a barrel/.test(ew) && /records/.test(ew), 'economics: a water scenario, its lift from the drillers\' reports said as records');
  // county scale: every bore of the county as overview sticks, two levels of detail
  await page.click('.tabs button[data-view=viewer]');
  await page.click('#btnCounty');
  await page.waitForFunction(() => window.__subsurface.state.countyOn && window.__subsurface.groups.county.children.length === 3, null, { timeout: 60000 });
  await page.waitForTimeout(1200);
  const cfps = await page.evaluate(() => new Promise((res) => { let n = 0; const t = performance.now();
    const f = () => { n++; if (performance.now() - t < 2000) requestAnimationFrame(f); else res(n / ((performance.now() - t) / 1000)); };
    requestAnimationFrame(f); }));
  const cs = await page.evaluate(() => ({ segs: window.__subsurface.state.countySegs, far: window.__subsurface.state.countyFar }));
  check(cs.segs > 10000 && cs.far && /not their paths/.test(await page.textContent('#legend')), `the county at once: ${cs.segs} stick segments, zoomed out (${cfps.toFixed(1)} frames a second, software)`);
  await shot(page, 'sub-15-county.png');
  await page.evaluate(() => window.__subsurface.setTimeDate('2010-12-31')); await page.waitForTimeout(400);
  const cy = await page.evaluate(() => [window.__subsurface.ovDrawn('county'), document.querySelector('#legend').textContent]);
  await page.evaluate(() => window.__subsurface.setTime(1000)); await page.waitForTimeout(400);
  const ca = await page.evaluate(() => window.__subsurface.ovDrawn('county'));
  check(cy[0] > 0 && cy[0] < ca && ca === cs.segs && /on record by 2010/.test(cy[1]), `the county overview follows the timeline: ${cy[0]} of ${ca} segments on record by 2010`);
  await page.click('#btnCounty');
  check(!(await page.evaluate(() => window.__subsurface.state.countyOn)), 'back from the county to the property scene');
  // development corridors: hypothetical room in a unit, drawn dashed in 3D, never a drilling design
  await page.click('.tabs button[data-view=inventory]');
  await page.waitForFunction(() => /Corridors kept/.test((document.querySelector('#invOut') || {}).textContent || ''), null, { timeout: 60000 }).catch(() => null);
  await page.selectOption('#invUnit', 'Strawn'); await page.fill('#invSp', '880');
  await page.click('#invForm button[type=submit]');
  await page.waitForFunction(() => /Corridors kept: [1-9]/.test(document.querySelector('#invOut').textContent), null, { timeout: 60000 }).catch(() => null);
  const ivt = await page.textContent('#invOut');
  check(/Corridors kept: [1-9]/.test(ivt) && /not evidence of reserves/.test(ivt) && /What the records cannot settle/.test(ivt), 'corridors: room in the Strawn at a stated 880 ft, said not to be reserves, with what is unsettled');
  await shot(page, 'sub-18-corridors.png');
  await page.click('#invShow');
  await page.waitForFunction(() => document.querySelector('#tableView').hidden, null, { timeout: 30000 });
  check((await page.evaluate(() => window.__subsurface.corridors())) > 0 && /hypothetical corridor/.test(await page.textContent('#legend')), 'corridors: drawn dashed in 3D and named hypothetical in the legend');
  // basin scale: the counties round the property, a tile each, nearest first, within the drawing budget
  await page.click('#btnBasin');
  await page.waitForFunction(() => window.__subsurface.state.basinOn && !window.__subsurface.state.basinBusy, null, { timeout: 300000 });
  await page.waitForTimeout(1500);
  const bfps = await page.evaluate(() => new Promise((res) => { let n = 0; const t = performance.now(); const f = () => { n++; if (performance.now() - t < 3000) requestAnimationFrame(f); else res(n / ((performance.now() - t) / 1000)); }; requestAnimationFrame(f); }));
  const bsc = await page.evaluate(() => { const b = window.__subsurface.state.basin; return { n: b.read.length, segs: b.segs, left: b.left.length, ms: b.ms, far: window.__subsurface.state.basinFar, inView: window.__subsurface.basinInView() }; });
  console.log(`basin: ${bsc.n} counties, ${bsc.segs} segments, read in ${bsc.ms} ms, ${bfps.toFixed(1)} fps (software), ${bsc.far} tiles far`);
  check(bsc.n >= 5 && bsc.inView === bsc.n && bsc.segs > 50000 && /Basin, \d+ counties/.test(await page.textContent('#legend')), `basin: ${bsc.n} counties, ${bsc.segs} stick segments, read in ${bsc.ms} ms (${bfps.toFixed(1)} frames a second, software)`);
  await shot(page, 'sub-17-basin.png');
  await page.evaluate(() => window.__subsurface.setTimeDate('2010-12-31')); await page.waitForTimeout(600);
  const by = await page.evaluate(() => [window.__subsurface.ovDrawn('basin'), document.querySelector('#legend').textContent]);
  await page.evaluate(() => window.__subsurface.setTime(1000)); await page.waitForTimeout(600);
  const ba = await page.evaluate(() => window.__subsurface.ovDrawn('basin'));
  check(by[0] > 0 && by[0] < ba && /on record by 2010/.test(by[1]), `the basin follows the timeline: ${by[0]} of ${ba} segments on record by 2010`);
  await page.click('#btnBasin');
  check(!(await page.evaluate(() => window.__subsurface.state.basinOn)) && (await page.evaluate(() => window.__subsurface.groups.basin.children.length)) === 0, 'back from the basin to the property scene');
  // water opportunity alerts: a supply saved, the permits near it read from the records, nothing sent
  await page.click('.tabs button[data-view=water]');
  await page.waitForSelector('#alForm button[type=submit]', { timeout: 60000 });
  await page.fill('#alLabel', 'browser check supply'); await page.fill('#alSup', '20000');
  await page.click('#alForm button[type=submit]');
  await page.waitForFunction(() => /Saved\./.test(document.querySelector('#alOut').textContent), null, { timeout: 60000 });
  const alo = (await page.textContent('#alOut')).replace(/\s+/g, ' ');
  check(/horizontal permits? (has|have) been filed within 6 miles/.test(alo) && /remain unverified/.test(alo), 'water alerts: the permits near a saved supply, their demand range, timing said unverified');
  await page.click('.alOpen');
  await page.waitForFunction(() => /Research priority/.test(document.querySelector('.arBody').textContent), null, { timeout: 60000 });
  const alb = (await page.textContent('.arBody')).replace(/\s+/g, ' ');
  check(/not a valuation/.test(alb) && /Not scored: existing infrastructure/.test(alb), 'water alerts: a research priority with its weights, and what is not scored');
  // activity: drafts from the records, their facts worked out again, an administrator's approval kept in the workspace
  await page.click('.tabs button[data-view=activity]');
  await page.waitForSelector('#arGen button[type=submit]', { timeout: 30000 });
  await page.click('#arGen button[type=submit]');
  await page.waitForFunction(() => /new, .* revised, .* unchanged/.test(document.querySelector('#arMsg').textContent), null, { timeout: 60000 });
  check(/nothing is published or sent/.test(await page.textContent('#arMsg')), 'activity: drafts generated from the records; nothing published or sent');
  await page.click('.arOpen');
  await page.waitForFunction(() => /facts hold|no longer holds/.test(document.querySelector('.arBody').textContent), null, { timeout: 60000 });
  const ab = (await page.textContent('.arBody')).replace(/\s+/g, ' ');
  check(/facts hold against the current records/.test(ab) && /Worked out as/.test(ab), "activity: an article's facts, each with how it was worked out, hold against the records");
  await shot(page, 'sub-14-activity.png');
  const dec = await page.$('.arBody [data-dec=approve]');
  if (dec) { await dec.click(); await page.waitForFunction(() => /approved/.test(document.querySelector('#arList').textContent), null, { timeout: 60000 }); }
  check(/approved/.test(await page.textContent('#arList')), 'activity: an administrator approves a draft; it stays in the workspace');
  // notices: one sweep over what the workspace follows; each change kept once in the workspace, nothing sent
  await page.click('#ntSweep');
  await page.waitForFunction(() => /new notice/.test(document.querySelector('#arMsg').textContent), null, { timeout: 120000 }).catch(() => null);
  const ntm = (await page.textContent('#arMsg')).trim(), ntb = await page.textContent('#ntBox');
  check(/^Checked .*new notices?\.$/.test(ntm) && /Provider: outbox/.test(ntb) && /Nothing is sent/.test(ntb), `notices: a sweep of what the workspace follows (${ntm})`);
  await page.click('.tabs button[data-view=viewer]');
  // layer order: the first in the panel is drawn over the rest where they are see-through; kept in the address
  for (let i = 0; i < 16; i++) await page.click('#layerList [data-up="forms"]');
  const lo = await page.evaluate(() => ({ first: document.querySelector('#layerList [data-ord]').dataset.ord, ro: window.__subsurface.groups.forms.renderOrder,
    max: Math.max(...Object.values(window.__subsurface.groups).map(g => g.renderOrder || 0)), hash: location.hash }));
  check(lo.first === 'forms' && lo.ro === lo.max && lo.ro > 0 && lo.hash.length > 4, 'layer order: the formation surfaces moved to the top are drawn over the rest');
  await page.goto(page.url());
  await page.waitForFunction(() => window.__subsurface && window.__subsurface.ready, null, { timeout: 90000 });
  check((await page.evaluate(() => document.querySelector('#layerList [data-ord]').dataset.ord)) === 'forms', 'layer order: kept in the address and restored with the view');
  await page.click('#layerReset');
  check((await page.evaluate(() => [document.querySelector('#layerList [data-ord]').dataset.ord, window.__subsurface.groups.boundary.renderOrder])).join() === 'boundary,18', 'layer order: back to the default');
  // the screener: an area drawn on the ground in 3D, the wells it holds screened, shown alone, saved, given as CSV
  await page.selectOption('#secAz', ''); await page.evaluate(() => window.__subsurface.setView('top', false)); await page.waitForTimeout(600);
  await page.click('#btnArea');
  for (const [x, y] of [[-3000, -3000], [3000, -3000], [3000, 3000], [-3000, 3000]]) {
    const pt = await page.evaluate(([a, b]) => window.__subsurface.toScreen(a, b), [x, y]);
    await page.mouse.click(pt.left, pt.top); await page.waitForTimeout(150);
  }
  await page.click('#btnArea');
  const area = await page.evaluate(() => window.__subsurface.area());
  let a2 = 0; area.forEach((p, i) => { const q = area[(i + 1) % area.length]; a2 += p[0] * q[1] - q[0] * p[1]; });
  const acres = Math.abs(a2) / 2 / 43560;
  check(area.length === 4 && Math.abs(acres - 826.4) / 826.4 < 0.1 && /Area drawn: 4 corners/.test(await page.textContent('#banner')), `an area drawn on the ground in 3D: 4 corners, ${acres.toFixed(0)} acres`);
  await page.click('.tabs button[data-view=wells]');
  await page.waitForFunction(() => /well/.test((document.querySelector('#scrOut') || {}).textContent || ''), null, { timeout: 60000 });
  await page.check('#scrForm [name=in_area]'); await page.click('#scrForm button[type=submit]');
  await page.waitForFunction(() => /drawn area/.test(document.querySelector('#scrOut').textContent), null, { timeout: 60000 }).catch(() => null);
  const st = (await page.textContent('#scrOut')).replace(/\s+/g, ' ').trim();
  const shown = +((st.match(/^([\d,]+) wells?/) || [])[1] || '-1').replace(/,/g, '');
  const want = await page.evaluate(async (pid) => { const r = await fetch('/api/v1/subsurface/screen', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ pid, filters: {}, polygon: window.__subsurface.area() }) }); return (await r.json()).count; }, PID);
  check(shown === want && want > 0 && /drawn area \([\d,]+ acres\)/.test(st), `the screen by the drawn area: ${shown} wells, as the route counts them`);
  await shot(page, 'sub-19-screen.png');
  const before = await page.textContent('#scrOut');
  await page.selectOption('#scrForm [name=status]', 'plugged'); await page.click('#scrForm button[type=submit]');
  await page.waitForFunction((b) => document.querySelector('#scrOut').textContent !== b, before, { timeout: 30000 }).catch(() => null);
  const n2 = +(((await page.textContent('#scrOut')).replace(/\s+/g, ' ').trim().match(/^([\d,]+) wells?/) || [])[1] || '-1').replace(/,/g, '');
  const want2 = await page.evaluate(async (pid) => { const r = await fetch('/api/v1/subsurface/screen', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ pid, filters: { status: 'plugged' }, polygon: window.__subsurface.area() }) }); return (await r.json()).count; }, PID);
  check(n2 === want2 && n2 < shown, `filters combined: the plugged wells in the drawn area, ${n2} of ${shown}, as the route counts them`);
  await page.selectOption('#scrForm [name=status]', ''); await page.click('#scrForm button[type=submit]');
  await page.waitForFunction((b) => document.querySelector('#scrOut').textContent === b, before, { timeout: 30000 }).catch(() => null);
  const lid = await page.evaluate(async (pid) => { const r = await fetch('/api/v1/subsurface/screen', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ pid, filters: {}, polygon: window.__subsurface.area() }) }); const w = (await r.json()).wells.find(x => (x.lease_ids || []).length); return w ? w.lease_ids[0] : null; }, PID);
  await page.fill('#scrForm [name=lease]', lid || ''); await page.click('#scrForm button[type=submit]');
  await page.waitForFunction((b) => document.querySelector('#scrOut').textContent !== b, before, { timeout: 30000 }).catch(() => null);
  const st3 = (await page.textContent('#scrOut')).replace(/\s+/g, ' ').trim();
  const n3 = +((st3.match(/^([\d,]+) wells?/) || [])[1] || '-1').replace(/,/g, '');
  const want3 = await page.evaluate(async ([pid, l]) => { const r = await fetch('/api/v1/subsurface/screen', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ pid, filters: { lease: l }, polygon: window.__subsurface.area() }) }); return (await r.json()).count; }, [PID, lid]);
  check(!!lid && n3 === want3 && n3 > 0 && /Commission's lease or gas well id/.test(st3), `by a lease id within the drawn area: ${n3}, as the route counts them`);
  await page.fill('#scrForm [name=lease]', ''); await page.click('#scrForm button[type=submit]');
  await page.waitForFunction((b) => document.querySelector('#scrOut').textContent === b, before, { timeout: 30000 }).catch(() => null);
  await page.fill('#scrForm [name=max_from_pipeline_ft]', '500'); await page.click('#scrForm button[type=submit]');
  await page.waitForFunction((b) => document.querySelector('#scrOut').textContent !== b, before, { timeout: 30000 }).catch(() => null);
  const stP = (await page.textContent('#scrOut')).replace(/\s+/g, ' ').trim();
  const nP = +((stP.match(/^([\d,]+) wells?/) || [])[1] || '-1').replace(/,/g, '');
  const wantP = await page.evaluate(async (pid) => { const r = await fetch('/api/v1/subsurface/screen', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ pid, filters: { max_from_pipeline_ft: 500 }, polygon: window.__subsurface.area() }) }); return (await r.json()).count; }, PID);
  check(nP === wantP && nP >= 0 && /Commission's layer/.test(stP), `within 500 ft of a pipeline in service, in the drawn area: ${nP}, as the route counts them`);
  await page.fill('#scrForm [name=max_from_pipeline_ft]', ''); await page.click('#scrForm button[type=submit]');
  await page.waitForFunction((b) => document.querySelector('#scrOut').textContent === b, before, { timeout: 30000 }).catch(() => null);
  await page.click('#scrShow');
  await page.waitForFunction(() => document.querySelector('#tableView').hidden, null, { timeout: 30000 });
  check((await page.evaluate(() => window.__subsurface.visible())) === shown, 'the screened wells shown alone in 3D');
  await page.evaluate(() => window.__subsurface.setView('iso', false)); await page.waitForTimeout(800);
  await shot(page, 'sub-20-screen-3d.png');
  await page.click('.tabs button[data-view=wells]');
  await page.waitForSelector('#scrSave');
  await page.check('#scrForm [name=in_area]'); await page.fill('#scrName', 'browser check area');
  await page.click('#scrSave');
  await page.waitForFunction(() => /Saved: /.test(document.querySelector('#scrMsg').textContent), null, { timeout: 60000 }).catch(() => null);
  await page.waitForFunction(() => /browser check area/.test(document.querySelector('#scrSaved').textContent), null, { timeout: 60000 }).catch(() => null);
  const svd = await page.evaluate(async () => (await (await fetch('/api/v1/subsurface/screens')).json()).screens.find(s => s.name === 'browser check area'));
  check(!!svd && svd.count === shown && svd.entered.length === 0 && svd.left.length === 0 && /browser check area/.test(await page.textContent('#scrSaved')), 'a screen saved: listed with what entered and left since, nought of each');
  const dl2 = page.waitForEvent('download', { timeout: 15000 }).catch(() => null);
  await page.click('#scrCsv');
  const d2 = await dl2;
  const csvHead = d2 ? require('fs').readFileSync(await d2.path(), 'utf8').split('\n')[0] : '';
  check(/^api,class,/.test(csvHead) && !/name/.test(csvHead), 'the screen as CSV: numbers and codes, no name');
  await page.click('#scrAll');
  check((await page.evaluate(() => window.__subsurface.visible())) === (await page.evaluate(() => window.__subsurface.wells)), 'every well shown again');
  if (svd) await page.evaluate(async (id) => fetch(`/api/v1/subsurface/screens/${id}/remove`, { method: 'POST' }), svd.id);
  // the tracts round the property by number: a neighbour screened by section and block, drawn, read under the cursor
  await page.click('.tabs button[data-view=wells]'); await page.waitForSelector('#scrForm [name=section]');
  const before4 = await page.textContent('#scrOut');
  await page.fill('#scrForm [name=section]', '73'); await page.fill('#scrForm [name=block]', 'B');
  await page.click('#scrForm button[type=submit]');
  await page.waitForFunction((b) => document.querySelector('#scrOut').textContent !== b, before4, { timeout: 30000 }).catch(() => null);
  const st4 = (await page.textContent('#scrOut')).replace(/\s+/g, ' ').trim();
  const n4 = +((st4.match(/^([\d,]+) wells?/) || [])[1] || '-1').replace(/,/g, '');
  const want4 = await page.evaluate(async (pid) => { const r = await fetch('/api/v1/subsurface/screen', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ pid, filters: { section: '73', block: 'B' } }) }); return (await r.json()).count; }, PID);
  check(n4 === want4 && n4 > 0 && /Section 73, Block B, Abstract \d+/.test(st4) && /survey names are not kept/.test(st4), `a neighbouring tract, Section 73, Block B: ${n4} wells, as the route counts them`);
  await page.click('.tabs button[data-view=viewer]');
  await page.evaluate(() => window.__subsurface.setView('top', false)); await page.waitForTimeout(500);
  await page.click('#btnTracts');
  const nt = await page.evaluate(() => window.__subsurface.tracts());
  const c73 = await page.evaluate(() => { const t = window.__subsurface.state.tracts.find(x => x.section === '73' && x.block === 'B'); const n = t.ring.length;
    return window.__subsurface.toScreen(t.ring.reduce((a, p) => a + p[0], 0) / n, t.ring.reduce((a, p) => a + p[1], 0) / n); });
  await page.mouse.move(c73.left, c73.top); await page.waitForTimeout(400);
  const trTxt = await page.textContent('#tractOut');
  check(nt >= 50 && /Section 73, Block B/.test(trTxt), `the tracts round the property drawn (${nt}), and the one under the cursor read by number`);
  await shot(page, 'sub-21-tracts.png');
  await page.click('#btnTracts');
  // injection and disposal wells (UIC): each permitted interval drawn below the ground, inspected by number
  await page.check('[data-layer="uic"]');
  await page.waitForFunction(() => window.__subsurface.uic() > 0, null, { timeout: 60000 }).catch(() => null);
  const nu = await page.evaluate(() => window.__subsurface.uic());
  const ur = await page.evaluate(async (pid) => (await (await fetch(`/api/v1/subsurface/uic?pid=${encodeURIComponent(pid)}`)).json()).wells.length, PID);
  for (const k of ['wellsB', 'wellsC', 'wellsD', 'water']) await page.uncheck(`[data-layer="${k}"]`);
  await page.evaluate(() => window.__subsurface.setView('east', false)); await page.waitForTimeout(700);
  await page.evaluate(() => window.__subsurface.showUic(0)); await page.waitForTimeout(200);
  const uin = (await page.textContent('#inspector')).replace(/\s+/g, ' ');
  check(nu > 0 && ur > 0 && /Permitted interval/.test(uin) && /not what was injected/.test(uin), `injection and disposal wells: ${ur} round the property, drawn with their permitted intervals and inspected`);
  await shot(page, 'sub-22-uic.png');
  for (const k of ['wellsB', 'wellsC', 'wellsD', 'water']) await page.check(`[data-layer="${k}"]`);
  await page.uncheck('[data-layer="uic"]');
  // groundwater protection as filed: each well's protection depth and surface shoe as rings on its own path
  await page.check('[data-layer="prot"]');
  await page.waitForFunction(() => window.__subsurface.prot() > 0, null, { timeout: 90000 }).catch(() => null);
  const npr = await page.evaluate(() => window.__subsurface.prot());
  const psm = await page.evaluate(async (pid) => (await (await fetch(`/api/v1/subsurface/protection?pid=${encodeURIComponent(pid)}`)).json()).summary, PID);
  await page.evaluate(() => { const s = window.__subsurface; s.select(s.state.sc.wells.findIndex(w => w.api8 === '31743576')); s.setView('shallow', false); });
  await page.waitForFunction(() => /Against the shoe/.test(document.querySelector('#inspector').textContent), null, { timeout: 30000 }).catch(() => null);
  await page.waitForFunction(() => /Section \d+, Block/.test((document.querySelector('#tractFoot') || {}).textContent || ''), null, { timeout: 30000 }).catch(() => null);
  const tfo = await page.evaluate(() => (document.querySelector('#tractFoot') || {}).textContent || '');
  check(/Section \d+, Block [^,]+, Abstract \d+: [\d,]+ ft/.test(tfo) && /not an allocation/.test(tfo) && /(approximate|planned|surveyed)/.test(tfo), 'the inspector gives the path by tract in plan, by number, said by its class and as a research figure');
  const pin = (await page.textContent('#inspector')).replace(/\s+/g, ' ');
  check(npr > 0 && psm && npr <= psm.with_letter + psm.with_shoe && /Groundwater protection, as filed/.test(pin) && /within the 200 ft above the shoe/.test(pin) && /never a finding/.test(pin),
    `groundwater protection: ${npr} rings (letters and shoes) on the wells' own paths, the well's figures in the inspector, never a finding`);
  const pk = await page.evaluate(() => [window.__subsurface.pickable('prot'), window.__subsurface.pickable('water'), window.__subsurface.pickable('well')]);
  check(pk[0] > 0 && pk[1] > 0 && pk[2] > 0, `a redraw of the wells keeps the rest pickable: ${pk[0]} rings, ${pk[1]} water-well parts, ${pk[2]} well parts`);
  await shot(page, 'sub-24-protection.png');
  await page.click('.tabs button[data-view=water]');
  await page.waitForFunction(() => document.querySelector('[data-psel]'), null, { timeout: 90000 }).catch(() => null);
  const pwt = await page.evaluate(() => [document.querySelectorAll('[data-psel]').length, (document.querySelector('#protWater') || {}).textContent || '']);
  check(psm && pwt[0] === psm.with_both && /below it at/.test(pwt[1]) && /never a finding/.test(pwt[1]), `the Water tab: the ${pwt[0]} wells with both figures listed, with what they are not`);
  const bwm = (pwt[1].match(/(\d+) of the (\d+) wells with a shoe on file have one/) || []).slice(1).map(Number);
  check(bwm.length === 2 && bwm[0] > 0 && bwm[0] <= bwm[1] && /Deepest water well within a mile/.test(pwt[1]) && /integrity/.test(pwt[1]),
    `the Water tab: each shoe beside the deepest water well within a mile (${bwm[0]} of ${bwm[1]}), reported depths side by side, never a finding about integrity`);
  await page.waitForFunction(() => document.querySelector('#aqWater table'), null, { timeout: 90000 }).catch(() => null);
  const aqt = await page.evaluate(() => (document.querySelector('#aqWater') || {}).textContent || '');
  check(/from TWDB BRACS picks/.test(aqt) && /Dockum's base/.test(aqt) && /Cross-validated error/.test(aqt) && /never a finding/.test(aqt) && /the base of usable-quality water/.test(aqt),
    'the Water tab: aquifer tops from TWDB BRACS picks with their error, the Dockum\'s base beside the protection depths');
  // groundwater observations: TWDB's water-level and quality wells round the property, each at its own well and date
  await page.waitForFunction(() => document.querySelector('#gwWater table'), null, { timeout: 90000 }).catch(() => null);
  const gwt = await page.evaluate(async () => {
    const el = document.querySelector('#gwWater'), a = document.querySelector('#gwCsv');
    let csv = '';
    try { csv = a ? await (await fetch(a.href)).text() : ''; } catch (e) { csv = ''; }
    return { text: el ? el.textContent : '', poly: new Set([...document.querySelectorAll('#gwHydro polyline title, #gwHydro circle title')].map(t => t.textContent)).size, alone: document.querySelectorAll('#gwHydro circle').length, head: csv.split('\n')[0], rows: csv.split('\n').length };
  });
  check(/TWDB's database holds \d+ water wells within 10 mi/.test(gwt.text) && /How the water level moved/.test(gwt.text) && /not the property's own water/.test(gwt.text) && /not verified by state staff/.test(gwt.text) && gwt.poly >= 3 && gwt.alone >= 1 && gwt.head.startsWith('state_well_number,') && gwt.rows > 100,
    `the Water tab: TWDB's water-level and quality wells, the change at wells read in both years, ${gwt.poly} hydrographs (${gwt.alone} readings too far from the next to be joined), every reading as CSV (${gwt.rows - 2} rows)`);
  await page.waitForFunction(() => document.querySelector('#gcdWater table'), null, { timeout: 90000 }).catch(() => null);
  const gct = await page.evaluate(() => (document.querySelector('#gcdWater') || {}).textContent || '');
  check(/lies in Permian Basin UWCD/.test(gct) && /Mesa UWCD/.test(gct) && /TCEQ/.test(gct) && /not a survey/.test(gct) && /still under/.test(gct),
    'the Water tab: the property in Permian Basin UWCD on TCEQ\'s layer, the districts round it with their nearest edges, a drawing not a survey');
  // pipelines: the Commission's layer round the property, the nearest in service of each commodity, every line as CSV
  await page.waitForFunction(() => document.querySelector('#pipeWater table'), null, { timeout: 90000 }).catch(() => null);
  const pipeT = await page.evaluate(async () => {
    const el = document.querySelector('#pipeWater'), a = document.querySelector('#pipeCsv');
    let csv = '';
    try { csv = a ? await (await fetch(a.href)).text() : ''; } catch (e) { csv = ''; }
    return { text: el ? el.textContent : '', links: document.querySelectorAll('#pipeWater [data-pop]').length, head: csv.split('\n')[0], rows: csv.trim().split('\n').length };
  });
  check(/on the Commission's layer/.test(pipeT.text) && /cross(es)? the property/.test(pipeT.text) && /crosses it/.test(pipeT.text) && /not a survey/.test(pipeT.text) && /are not on the layer/.test(pipeT.text) && /never the operator's name/.test(pipeT.text) && pipeT.links >= 1 && pipeT.head.startsWith('objectid,commodity,') && pipeT.rows > 100,
    `the Water tab: the Commission's pipelines round the property by commodity, the nearest in service of each, those crossing it, by P-5 number (${pipeT.links} linked to a profile), every line as CSV (${pipeT.rows - 1} rows)`);
  await page.waitForFunction(() => document.querySelector('#supWater table'), null, { timeout: 120000 }).catch(() => null);
  const supT = await page.evaluate(async () => {
    const el = document.querySelector('#supWater'), a = document.querySelector('#supCsv');
    let csv = '';
    try { csv = a ? await (await fetch(a.href)).text() : ''; } catch (e) { csv = ''; }
    return { text: el ? el.textContent : '', rows: document.querySelectorAll('#supWater table tr').length - 1, head: csv.split('\n')[0], csvRows: csv.trim().split('\n').length - 1, n: window.__subsurface.sup() };
  });
  check(/Supply leads near planned activity/.test(supT.text) && /\(the property\)/.test(supT.text) && /What each lead still needs/.test(supT.text) && /not a supply, a seller, a price/.test(supT.text) && supT.rows >= 10 && supT.head.startsWith('section,block,abstract,') && supT.csvRows === supT.n && supT.n >= 50,
    `the Water tab: supply leads near planned activity, ${supT.n} tracts by number with the permits and demand near each, the water evidence, district and pipeline, the property's own row, and what each lead still needs`);
  await page.waitForFunction(() => document.querySelector('#srcWater table'), null, { timeout: 120000 }).catch(() => null);
  const srcT = await page.evaluate(async () => {
    const el = document.querySelector('#srcWater'), a = document.querySelector('#srcCsv');
    let csv = '';
    try { csv = a ? await (await fetch(a.href)).text() : ''; } catch (e) { csv = ''; }
    return { text: el ? el.textContent : '', tables: document.querySelectorAll('#srcWater table').length, head: csv.split('\n')[0], csvRows: csv.trim().split('\n').length - 1, years: window.__subsurface.src() };
  });
  check(/Where the completion water comes from/.test(srcT.text) && /Filed: the share of the tabled water/.test(srcT.text) && /Produced Water/.test(srcT.text) && /Estimated: the planned demand/.test(srcT.text) && /never taken as fresh water/.test(srcT.text) && /Wells drilled for oilfield water/.test(srcT.text) && /Produced water disposed of nearby/.test(srcT.text) && /Treated wastewater discharged/.test(srcT.text) && /not a supply|none is a supply/.test(srcT.text) && srcT.tables >= 3 && srcT.head === 'scope,year,jobs_with_water,with_table,base_water_gal,table_gal,category,pct,gal' && srcT.csvRows >= srcT.years && srcT.years >= 5,
    `the Water tab: where the completion water comes from, the filed mix over ${srcT.years} years of the county and near the property, the planned demand set out in it as an estimate, and the sources round the property kept apart`);
  const srcOp = await page.evaluate(() => { const el = document.querySelector('#srcWater'); return { text: el ? el.textContent : '', links: el ? el.querySelectorAll('[data-pop]').length : 0 }; });
  check(/Operator numbers on .* bores, by what their jobs filed/.test(srcOp.text) && /a number may not have completed a bore it operates now/i.test(srcOp.text) && srcOp.links >= 5,
    `the Water tab: the operator numbers on the county's bores by what their jobs filed, ${srcOp.links} linked to their profiles, numbers only`);
  await page.click('#pipeWater [data-pop]');
  await page.waitForFunction(() => document.querySelector('#opCard'), null, { timeout: 60000 }).catch(() => null);
  const pipeOp = await page.evaluate(() => { const c = document.querySelector('#opCard'); return c ? c.dataset.no : ''; });
  const opWs = await page.evaluate(() => { const c = document.querySelector('#opCard'); return c ? c.textContent : ''; });
  check(/Water sources, as filed/.test(opWs) && /(FracFocus jobs on its bores filed a water-source table|no FracFocus job with base water)/.test(opWs),
    'the operator card says the water sources its bores\' FracFocus jobs filed, a job with no table said as unknown');
  check(/^\d{6}$/.test(pipeOp), `a pipeline operator's P-5 number opens that number's profile (${pipeOp})`);
  await page.click('.tabs button[data-view=viewer]');
  await page.check('[data-layer="aquifers"]');
  await page.waitForFunction(() => window.__subsurface.aq() > 0, null, { timeout: 60000 }).catch(() => null);
  const aqn = await page.evaluate(() => window.__subsurface.aq());
  check(aqn === 3, `the aquifer tops drawn in 3D: ${aqn} surfaces`);
  await page.check('[data-layer="gwdb"]');
  await page.waitForFunction(() => window.__subsurface.gw()[0] > 0, null, { timeout: 60000 }).catch(() => null);
  const gwn = await page.evaluate(() => window.__subsurface.gw());
  check(gwn[0] >= 1 && gwn[0] === gwn[1], `TWDB's water-level and quality wells inside the scene drawn in 3D: ${gwn[0]} of the ${gwn[1]} there`);
  await page.uncheck('[data-layer="gwdb"]');
  await page.check('[data-layer="gcd"]');
  await page.waitForFunction(() => window.__subsurface.gcd() > 0, null, { timeout: 60000 }).catch(() => null);
  const gcn = await page.evaluate(() => window.__subsurface.gcd());
  check(gcn >= 3, `the groundwater district boundaries within 20 mi drawn on the ground: ${gcn} lines`);
  await page.uncheck('[data-layer="gcd"]');
  await page.check('[data-layer="pipes"]');
  await page.waitForFunction(() => window.__subsurface.pipes()[0] > 0, null, { timeout: 60000 }).catch(() => null);
  const pipeN = await page.evaluate(() => window.__subsurface.pipes());
  check(pipeN[0] >= 100 && pipeN[0] === pipeN[1], `the Commission's pipelines drawn on the ground, coloured by commodity: ${pipeN[0]} pieces of the ${pipeN[1]} the read gives`);
  await page.uncheck('[data-layer="pipes"]');
  // the depth window: the surface to 3,000 ft, the formation surfaces wholly below it not drawn, kept in the address
  const f0 = await page.evaluate(() => window.__subsurface.depthWindow().forms);
  await page.click('#dwShallow'); await page.waitForTimeout(1600);
  const dwv = await page.evaluate(() => { let h = null; try { h = JSON.parse(atob(decodeURIComponent(location.hash.slice(3)))).dw; } catch (e) { h = null; } return [window.__subsurface.depthWindow(), h, document.querySelector('#dwOut').textContent]; });
  check(dwv[0].from === null && dwv[0].to === 3000 && dwv[0].ve >= 4 && dwv[0].forms < f0 && dwv[0].planes >= 1 && JSON.stringify(dwv[1]) === '[null,3000]' && /not drawn/.test(dwv[2]),
    `the shallow view: the surface to 3,000 ft at ${dwv[0].ve}x, ${f0 - dwv[0].forms} formation surfaces wholly below it not drawn, kept in the address`);
  await shot(page, 'sub-25-shallow.png');
  await page.uncheck('[data-layer="aquifers"]');
  await page.evaluate(() => { const a = document.querySelector('#dwFrom'), b = document.querySelector('#dwTo'); a.value = '4000'; b.value = '1000'; b.dispatchEvent(new Event('change')); });
  await page.waitForTimeout(300);
  const dwr = await page.evaluate(() => [window.__subsurface.depthWindow(), document.querySelector('#banner').textContent, document.querySelector('#dwFrom').value + '/' + document.querySelector('#dwTo').value]);
  await page.click('#dwAll'); await page.waitForTimeout(500);
  const dwa = await page.evaluate(() => window.__subsurface.depthWindow());
  await page.evaluate(() => { const v = document.querySelector('#ve'); v.value = 1; v.dispatchEvent(new Event('input')); }); await page.waitForTimeout(600);
  check(dwr[0].to === 3000 && /must lie above its bottom/.test(dwr[1]) && dwr[2] === '/3000' && dwa.from === null && dwa.to === null && dwa.forms === f0,
    'the depth window: a top below its bottom refused, said so; all depths again draws every surface');
  await page.uncheck('[data-layer="prot"]');
  await page.evaluate(() => window.__subsurface.select(null));
  // gas to date, then the top quarter and the bottom tenth by it, kept in the address; then every well again
  const nAll = await page.evaluate(() => window.__subsurface.visible());
  await page.selectOption('#colorBy', 'cum_gas'); await page.waitForTimeout(600);
  const gl = await page.evaluate(() => document.querySelector('#legend').textContent.replace(/\s+/g, ' '));
  await page.selectOption('#fExtreme', 'top25'); await page.waitForTimeout(600);
  const gt = await page.evaluate(() => { let h = null; try { h = JSON.parse(atob(decodeURIComponent(location.hash.slice(3)))).x; } catch (e) { h = null; } return [window.__subsurface.visible(), document.querySelector('#fExtremeOut').textContent, h]; });
  await page.selectOption('#fExtreme', 'bottom10'); await page.waitForTimeout(600);
  const gb = await page.evaluate(() => window.__subsurface.visible());
  await page.selectOption('#fExtreme', ''); await page.selectOption('#colorBy', 'class'); await page.waitForTimeout(600);
  const g0 = await page.evaluate(() => window.__subsurface.visible());
  check(/mcf/.test(gl) && /gas-well and casinghead gas together/.test(gl) && gt[0] > 0 && gt[0] < nAll && gb > 0 && gb < gt[0] && /top quarter/.test(gt[1]) && /without a value are hidden/.test(gt[1]) && gt[2] === 'top25' && g0 === nAll,
    `gas to date coloured; its top quarter (${gt[0]} wells) and bottom tenth (${gb}) kept alone, by the percentile, in the address; every well again (${g0})`);
  // a cross-section: a line drawn on the ground with two clicks, its drawing from the server, the plane moved across
  // and kept in the address, then an azimuth, then off
  await page.selectOption('#secAz', 'line'); await page.waitForTimeout(300);
  const sd0 = await page.evaluate(() => window.__subsurface.section());
  await page.evaluate(() => window.__subsurface.setView('top', false)); await page.waitForTimeout(500);
  for (const y of [-6000, 6000]) { const p = await page.evaluate(yy => window.__subsurface.toScreen(0, yy), y); await page.mouse.click(p.left, p.top); await page.waitForTimeout(250); }
  await page.waitForTimeout(1200);
  const sd1 = await page.evaluate(() => window.__subsurface.section());
  const sx = sd1.svg ? await ctx.request.get(new URL(sd1.svg, BASE).toString()) : null;
  const sxt = sx ? await sx.text() : '';
  check(sd0.mode === 'line' && sd0.drawing && sd0.svg === null && Array.isArray(sd1.line) && Math.abs(sd1.line[0]) < 300 && Math.abs(sd1.line[1] + 6000) < 300
    && Math.abs(sd1.line[3] - 6000) < 300 && sd1.planes >= 2 && sd1.marks === 3 && sx && sx.status() === 200 && /projected onto the plane/.test(sxt) && /ft off/.test(sxt),
  `a section line drawn on the ground with two clicks (${Math.round(sd1.len || 0)} ft): the corridor clipped in 3D, its drawing from the server with each well's distance off the plane`);
  await shot(page, 'sub-27-section.png');
  await page.evaluate(() => { const o = document.querySelector('#secOff'); o.value = 500; o.dispatchEvent(new Event('input')); o.dispatchEvent(new Event('change')); });
  await page.waitForTimeout(300);
  const sd2 = await page.evaluate(() => { let h = null; try { h = JSON.parse(atob(decodeURIComponent(location.hash.slice(3)))).xs; } catch (e) { h = null; } return [window.__subsurface.section(), h]; });
  await page.selectOption('#secAz', 'az'); await page.fill('#secDeg', '45'); await page.dispatchEvent('#secDeg', 'change'); await page.waitForTimeout(900);
  const sd3 = await page.evaluate(() => window.__subsurface.section());
  await page.selectOption('#secAz', ''); await page.waitForTimeout(300);
  const sd4 = await page.evaluate(() => { let h = {}; try { h = JSON.parse(atob(decodeURIComponent(location.hash.slice(3)))); } catch (e) { h = {}; } return [window.__subsurface.section(), 'xs' in h, document.querySelector('#secMore').hidden]; });
  check(Math.abs(sd2[0].a[0] - (sd1.line[0] + 500)) < 30 && sd2[1] && sd2[1].m === 'line' && sd2[1].o === 500 && /ax=/.test(sd2[0].svg) && sd2[0].svg !== sd1.svg
    && sd3.mode === 'az' && Math.round(sd3.az) === 45 && Math.abs(sd3.cx - 500 * Math.SQRT1_2) < 2 && sd3.planes >= 2
    && sd4[0].mode === '' && sd4[0].planes === 0 && !sd4[1] && sd4[2],
  'the plane moved 500 ft across, its export following, kept in the address; at an azimuth of 45°; off again, nothing clipped and nothing kept');
  // the timeline: a month chosen, a year a step, and what happened between two dates
  await page.fill('#tlMonth', '2019-06'); await page.dispatchEvent('#tlMonth', 'change'); await page.waitForTimeout(300);
  const tm = await page.evaluate(() => [window.__subsurface.state.time, document.querySelector('#tlDate').textContent]);
  await page.click('#stepF'); await page.waitForTimeout(300);
  const ty = await page.evaluate(() => window.__subsurface.state.time);
  check(tm[0] === '2019-06-30' && tm[1] === '2019-06-30' && ty === '2020-06-30', 'the timeline: a month chosen goes to its last day, and a step goes one year');
  await page.evaluate(() => window.__subsurface.setTime(1000));
  const cb0 = await page.evaluate(() => window.__subsurface.state.colorBy);
  await page.fill('#tlFrom', '2022-01'); await page.dispatchEvent('#tlFrom', 'change'); await page.waitForTimeout(500);
  const pr1 = await page.evaluate(() => [window.__subsurface.period(), document.querySelector('#legend').textContent]);
  const prn = Object.values(pr1[0].cnt).reduce((a, b) => a + b, 0);
  await shot(page, 'sub-26-period.png');
  await page.click('#tlAvail'); await page.waitForTimeout(400);
  const pr2 = await page.evaluate(() => [window.__subsurface.period(), document.querySelector('#legend').textContent]);
  await page.click('#tlAvail');
  await page.fill('#tlFrom', ''); await page.dispatchEvent('#tlFrom', 'change'); await page.waitForTimeout(300);
  const pr3 = await page.evaluate(() => window.__subsurface.period());
  check(pr1[0].colorBy === 'period' && pr1[0].from === '2022-01-01' && (pr1[0].cnt['drilled in the period'] || 0) > 0 && (pr1[0].cnt['on record before it'] || 0) > 0
    && /by event date/.test(pr1[1]) && /by arrival/.test(pr2[1]) && pr3.colorBy === cb0 && pr3.from === null,
    `the period compared, 2022-01 to the latest record: ${pr1[0].cnt['drilled in the period'] || 0} drilled, ${pr1[0].cnt['permitted in the period'] || 0} permitted, ${pr1[0].cnt['plugged in the period'] || 0} plugged, ${pr1[0].cnt['operator changed in the period'] || 0} with a new operator number, of ${prn}; by arrival too; cleared, the colouring goes back`);
  // the demonstration stories from the scene's records: stacked pay, and water round the property
  await page.click('.tabs button[data-view=stories]'); await page.waitForSelector('[data-story="1"]');
  await page.click('[data-story="1"]'); await page.waitForTimeout(900);
  const sp1 = await page.textContent('#banner');
  await page.click('#sNext'); await page.waitForTimeout(1300);
  const sp2 = await page.textContent('#banner');
  await page.click('#sNext');
  await page.click('.tabs button[data-view=stories]'); await page.waitForSelector('[data-story="2"]');
  await page.click('[data-story="2"]'); await page.waitForTimeout(900);
  for (let k = 0; k < 2; k++) { await page.click('#sNext'); await page.waitForTimeout(1300); }
  await page.waitForFunction(() => window.__subsurface.uic() > 0, null, { timeout: 60000 }).catch(() => null);
  const ws3 = await page.evaluate(() => [document.querySelector('#banner').textContent, window.__subsurface.state.layers.uic]);
  await page.click('#sNext');
  await page.waitForFunction(() => window.__subsurface.prot() > 0, null, { timeout: 90000 }).catch(() => null);
  await page.waitForTimeout(800);
  const ws4 = await page.evaluate(() => [document.querySelector('#banner').textContent, window.__subsurface.state.layers.prot, window.__subsurface.state.layers.uic, window.__subsurface.prot()]);
  await page.click('#sNext');
  check(/1 of 2/.test(sp1) && /The benches/.test(sp1) && /2 of 2/.test(sp2) && /3 of 4/.test(ws3[0]) && ws3[1] === true && /4 of 4/.test(ws4[0]) && /never a finding/.test(ws4[0]) && ws4[1] === true && ws4[2] === false && ws4[3] > 0,
    'the demonstration stories: stacked pay in two steps; water round the property through its disposal and protection steps, each layer turned on in turn');
  await page.uncheck('[data-layer="prot"]');
  // stories: a person's own, kept in the workspace, opened by its link and played step by step with smooth moves
  await page.evaluate(() => window.__subsurface.setView('top', false)); await page.waitForTimeout(300);
  await page.click('.tabs button[data-view=stories]'); await page.waitForSelector('#stAdd');
  await page.fill('#stTitle', 'browser check story'); await page.fill('#stText', 'The land from above.'); await page.click('#stAdd');
  await page.click('.tabs button[data-view=viewer]');
  await page.evaluate(() => { window.__subsurface.setView('iso', false); window.__subsurface.select(0); }); await page.waitForTimeout(300);
  await page.click('.tabs button[data-view=stories]'); await page.waitForSelector('#stAdd');
  await page.fill('#stText', 'A well & its <words>.'); await page.click('#stAdd');
  await page.click('#stForm button[type=submit]');
  await page.waitForFunction(() => /Saved/.test(document.querySelector('#stMsg').textContent), null, { timeout: 30000 }).catch(() => null);
  const sid = await page.evaluate(async (pid) => { const d = await (await fetch(`/api/v1/subsurface/stories?pid=${encodeURIComponent(pid)}`)).json(); const s = d.stories.find(x => x.title === 'browser check story'); return s ? s.id : null; }, PID);
  check(!!sid, 'stories: a story of two steps kept in the workspace');
  await page.goto('about:blank'); await page.goto(`${BASE}/subsurface?pid=${encodeURIComponent(PID)}#story=${sid}`);
  await page.waitForFunction(() => window.__subsurface && window.__subsurface.ready, null, { timeout: 90000 });
  await page.waitForFunction(() => /browser check story/.test(document.querySelector('#banner').textContent), null, { timeout: 30000 }).catch(() => null);
  const sb1 = await page.textContent('#banner');
  await page.click('#sNext'); await page.waitForTimeout(1600);
  const sb2 = await page.innerHTML('#banner');
  const ssel = await page.evaluate(() => window.__subsurface.state.selected);
  check(/1 of 2/.test(sb1) && /The land from above/.test(sb1) && /2 of 2/.test(sb2) && /A well &amp; its &lt;words&gt;/.test(sb2) && ssel === 0,
    'stories: opened by its link and played step by step, the well selected again, the words shown as written and never as markup');
  await shot(page, 'sub-23-story.png');
  await page.click('#sNext');
  await page.evaluate(async (id) => fetch(`/api/v1/subsurface/stories/${id}/remove`, { method: 'POST' }), sid);
  await page.click('.tabs button[data-view=viewer]');
  // a sentence read into filters, never answered
  const pr = await ctx.request.post(`${BASE}/api/v1/subsurface/screen/parse`, { data: { q: 'Show me every lateral passing beneath this section completed in the last three years' } });
  const pj = await pr.json();
  check(pj.filters.under_property === true && pj.filters.horizontal === true && pj.filters.completed_since, 'a question becomes editable filters');
  // the screenshot button makes a PNG
  const dl = page.waitForEvent('download', { timeout: 10000 }).catch(() => null);
  await page.click('#btnShot');
  const d = await dl;
  check(!!d && /\.png$/.test(d.suggestedFilename()), 'PNG export');
  // phone width
  const phone = await browser.newContext({ viewport: { width: 400, height: 860 }, deviceScaleFactor: 1 });
  await phone.route('**/*', (route) => (new URL(route.request().url()).hostname === HOST ? route.continue() : route.abort()));
  await phone.request.post(BASE + '/api/login', { data: { email: EMAIL, password: PASSWORD } });
  const pp = await phone.newPage();
  await pp.goto(`${BASE}/subsurface?pid=${encodeURIComponent(PID)}`);
  await pp.waitForFunction(() => window.__subsurface && window.__subsurface.ready, null, { timeout: 90000 });
  const sw = await pp.evaluate(() => document.documentElement.scrollWidth);
  check(sw <= 420, `phone width: no sideways scroll (${sw}px)`);
  if (OUT) await pp.screenshot({ path: `${OUT}/sub-08-phone.png` });
  check(errs.length === 0, `no page errors${errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''}`);
  console.log(`load ${loadMs} ms, ${fps.toFixed(1)} fps`);
  await browser.close();
  console.log(fails ? `${fails} FAILED` : 'all passed');
  process.exit(fails ? 1 : 0);
})();
