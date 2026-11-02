'use strict';
// Captures the running portal (developer presentation mode) for the film: each shot is a real screen, signed in as the
// demonstration user, taken at twice the CSS pixel density so it stays sharp when the stage enlarges it.
//
//   node capture.js <portal url> <shots.json> <out dir> [--only name,name]
//
// Party names on recorded instruments are covered before a shot is taken, except public bodies (a city, a county, the
// State): the film shows what a record says without putting a landowner's or a lender's name on screen. Persons are
// covered by the records desk's own privacy mode as well.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const [BASE, SHOTS, OUT] = process.argv.slice(2, 5);
const only = (process.argv.find(a => a.startsWith('--only=')) || '').slice(7).split(',').filter(Boolean);
const PW = process.env.ACRE_DEMO_PASSWORD || fs.readFileSync(process.env.ACRE_DEMO_PASSWORD_FILE, 'utf8').trim();
const PUBLIC = /\b(STATE OF TEXAS|CITY OF|MIDLAND CITY|COUNTY OF|UNITED STATES|PUBLIC)\b/i;

// the covers docs.py placed on each recorded page (fractions of the page), keyed by the volume page they belong to
const DOCS = process.env.ACRE_DOCS_META ? JSON.parse(fs.readFileSync(process.env.ACRE_DOCS_META, 'utf8')) : {};
const PAGE_COVERS = {};
for (const m of Object.values(DOCS)) if (m.volume_page && m.covers_frac) PAGE_COVERS[m.volume_page] = m.covers_frac;

// a needs-a-look line read off a signature, notary or contact block is withheld: the block's own words, a person written
// with a middle initial however the machine spelled it, a phone or a box number. The names the reader's scans carry are
// kept beside the private document covers (the git-ignored local file), never in this script.
const LOOK_RX = /· page [36]\b|notary|\b(?:by|its|title|name)\s*[:_]|vice\s+pres|tel:|fax:|phone|e-?mail|\bP\.?\s?O\.?\s+Box|DUNAWAY|Big Spring/i;
const INITIAL_RX = /\b[A-Za-z]+\s[A-Z]\.\s?[A-Za-z]/;
const COVERS_FILE = process.env.ACRE_DD_COVERS || path.join(__dirname, '..', '..', '..', 'cad_local', 'devdemo_covers.json');
const LOOK_NAMES = (() => { try { return JSON.parse(fs.readFileSync(COVERS_FILE, 'utf8')).look_withhold || null; } catch (e) { return null; } })();

async function coverReader(page, firstPage) {
  if (!LOOK_NAMES) throw new Error(`${COVERS_FILE}: no look_withhold list; the reader's needs-a-look lines would show names`);
  const covers = PAGE_COVERS;
  // the records desk's reader: the page on screen is firstPage + the selected page's index; its covers go on as boxes over
  // the image, and needs-a-look lines read off a signature, notary or contact block are withheld
  await page.evaluate(([covers, first, lookRx, initialRx, names]) => {
    const sel = [...document.querySelectorAll('.rdPg')].findIndex(b => b.classList.contains('pri'));
    const box = document.getElementById('rdPage'); if (!box) return;
    box.style.position = 'relative';
    box.querySelectorAll('.dd-pcover').forEach(e => e.remove());
    for (const c of (covers[first + Math.max(sel, 0)] || [])) {
      const d = document.createElement('div'); d.className = 'dd-pcover';
      Object.assign(d.style, {position: 'absolute', left: c[0] * 100 + '%', top: c[1] * 100 + '%', width: (c[2] - c[0]) * 100 + '%', height: (c[3] - c[1]) * 100 + '%',
        background: '#2b3338', zIndex: 5}); box.appendChild(d);
    }
    const look = new RegExp(lookRx, 'i'), initial = new RegExp(initialRx);
    const named = names.length ? new RegExp('\\b(' + names.join('|') + ')\\b', 'i') : null;
    document.querySelectorAll('.rec-look').forEach(l => {
      const m = l.querySelector('.mono'); if (!m) return;
      const t = m.textContent;
      if (look.test(l.textContent) || initial.test(t) || (named && named.test(t))) m.textContent = 'text withheld in this film: a name, signature or contact line';
    });
  }, [covers, firstPage, LOOK_RX.source, INITIAL_RX.source, LOOK_NAMES]);
}

async function cover(page) {
  await page.evaluate((pub) => {
    const isPub = new RegExp(pub, 'i');
    document.querySelectorAll('.parties').forEach(el => {
      const text = el.textContent; const [a, b] = text.split('→');
      const side = s => (s || '').split(';').map(x => x.trim()).filter(Boolean)
        .map(n => isPub.test(n) ? n : '<span class="dd-cover">name covered</span>').join('; ') || '—';
      el.innerHTML = `${side(a)}<span class="arr">→</span>${side(b)}`;
    });
    // the scan's party highlights become covers: the box sits on the name itself
    document.querySelectorAll('.hl.party').forEach(h => h.classList.add('dd-scan-cover'));
    if (!document.getElementById('dd-cover-style')) {
      const st = document.createElement('style'); st.id = 'dd-cover-style';
      st.textContent = `.dd-cover{display:inline-block;background:#2b3338;color:#cfd8dc;border-radius:3px;padding:0 6px;font-size:11px;letter-spacing:.04em;text-transform:uppercase}
        .hl.party.dd-scan-cover{background:#2b3338 !important;opacity:1 !important;border-color:#2b3338 !important}`;
      document.head.appendChild(st);
    }
  }, PUBLIC.source);
}

// marks: where named things sit in a shot, in the shot's own pixels, so the film's highlights and camera moves land on the
// element itself. A mark finds the innermost element whose text holds m.text (m.ci: in any case; m.within: inside those
// elements; m.nth: the nth such), or m.sel; m.up climbs to the closest ancestor matching it (a table row, a card).
async function markBoxes(page, marks, origin) {
  if (!marks || !marks.length) return {};
  const raw = await page.evaluate((marks) => {
    const res = {};
    for (const m of marks) {
      let cands = [];
      if (m.sel) cands = [...document.querySelectorAll(m.sel)];
      else {
        const want = m.ci ? m.text.toLowerCase() : m.text;
        const has = e => (m.ci ? e.textContent.toLowerCase() : e.textContent).includes(want);
        // a card shot's marks are looked for inside the card unless they say otherwise
        const scoped = document.querySelector('[data-dd-scope]');
        const scopes = m.within ? [...document.querySelectorAll(m.within)] : [scoped || document.body];
        for (const sc of scopes) for (const e of sc.querySelectorAll('*')) if (has(e) && e.getClientRects().length && ![...e.children].some(has)) cands.push(e);
      }
      let e = cands[m.nth || 0];
      if (!e) { res[m.k] = null; continue; }
      if (m.up) e = e.closest(m.up) || e;
      const r = e.getBoundingClientRect();
      res[m.k] = [r.left, r.top, r.right, r.bottom];
    }
    return res;
  }, marks);
  const out = {};
  for (const [k, r] of Object.entries(raw)) out[k] = r ? [r[0] - origin.x, r[1] - origin.y, r[2] - origin.x, r[3] - origin.y].map(v => Math.round(v * 2)) : null;
  const missing = Object.entries(out).filter(([, v]) => !v).map(([k]) => k);
  if (missing.length) console.error('marks not found:', missing.join(', '));
  return out;
}

(async () => {
  const shots = JSON.parse(fs.readFileSync(SHOTS, 'utf8')).filter(s => !only.length || only.includes(s.name));
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
  const login = await ctx.request.post(BASE + '/api/login', { data: { email: 'demo@acreai.com', password: PW } });
  if (login.status() !== 200) throw new Error('login ' + login.status());
  const p = await ctx.newPage();
  p.on('pageerror', e => console.error('pageerror', e.message));
  await p.goto(BASE + '/');
  await p.evaluate(s => { for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v); }, {
    'acre.privacy': 'persons',
    'acre.compare': JSON.stringify([{county: 'Burnet', apn: 'B0713-0000-00103-000'}, {county: 'Travis', apn: '0501060123'},
      {county: 'Gillespie', apn: 'A0511-0023-000000-00'}, {county: 'Real', apn: 'A0-53-11-00002'}, {county: 'Blanco', apn: '26870000001323001'}])});
  // a partial run (--only) keeps the other shots' entries
  const metaFile = path.join(OUT, 'shots.meta.json');
  const meta = fs.existsSync(metaFile) ? JSON.parse(fs.readFileSync(metaFile, 'utf8')) : {};
  for (const s of shots) {
    const t0 = Date.now();
    await p.setViewportSize({ width: s.width || 1280, height: s.height || 900 });
    if (s.route !== undefined && (s.reload !== false || p.url() !== BASE + '/#' + s.route)) { await p.goto(BASE + '/#' + s.route); await p.reload(); }
    // textContent, not innerText: innerText follows text-transform, and the headings are set in capitals
    if (s.wait) { try { await p.waitForFunction(w => document.body.textContent.includes(w), s.wait, { timeout: 180000 }); } catch (e) { console.error(s.name, 'wait text missing:', s.wait); } }
    await p.waitForTimeout(s.settle || 3000);
    for (const a of s.actions || []) {
      if (a.click) { await p.locator(a.click).first().click(); }
      if (a.clickText) { await p.getByText(a.clickText, { exact: !!a.exact }).first().click(); }
      if (a.wait) await p.waitForTimeout(a.wait);
      if (a.eval) await p.evaluate(a.eval);
    }
    await cover(p);
    if (s.reader) await coverReader(p, s.reader);
    await p.waitForTimeout(400);
    const file = path.join(OUT, s.name + '.png');
    let box = null, marks = {};
    if (s.card || s.selector) {         // the card (a section or .card) whose heading reads s.card, or the element s.selector
      const loc = s.card ? p.locator('section, .card').filter({ has: p.locator('h2, h3', { hasText: s.card }) }).last() : p.locator(s.selector).first();
      // a card taller than the window is painted only where the window is: grow the window to the card (or to the part
      // of it the film shows, s.clipHeight), put the card's top at the window's top, and take that rectangle
      let bb = await loc.boundingBox();
      const want = Math.min(bb.height, s.clipHeight || 1e9);
      await p.setViewportSize({ width: s.width || 1280, height: Math.max(s.height || 900, Math.min(Math.ceil(want) + 200, 9000)) });
      await p.waitForTimeout(s.settleAfterGrow || 1200);
      await loc.evaluate(e => e.scrollIntoView({ block: 'start' }));
      await p.waitForTimeout(500);
      await cover(p);
      if (s.reader) await coverReader(p, s.reader);
      bb = await loc.boundingBox();
      box = bb;
      await loc.evaluate(e => e.setAttribute('data-dd-scope', ''));
      marks = await markBoxes(p, s.marks, { x: bb.x, y: bb.y });
      await loc.evaluate(e => e.removeAttribute('data-dd-scope'));
      await p.screenshot({ path: file, clip: { x: bb.x, y: bb.y, width: bb.width, height: Math.min(bb.height, s.clipHeight || 1e9) } });
    } else {                            // the whole view, grown to its content
      const h = await p.evaluate(() => Math.max(document.body.scrollHeight, ...[...document.querySelectorAll('main, #view')].map(e => e.scrollHeight)));
      await p.setViewportSize({ width: s.width || 1280, height: Math.min(h + 20, s.maxHeight || 7000) });
      await p.waitForTimeout(s.settleAfterGrow || 1500);
      await cover(p);
      if (s.reader) await coverReader(p, s.reader);
      marks = await markBoxes(p, s.marks, { x: 0, y: 0 });
      await p.screenshot({ path: file, fullPage: false, clip: s.clip || undefined });
    }
    meta[s.name] = { route: s.route, card: s.card || null, selector: s.selector || null, box, marks, dpr: 2, taken: new Date().toISOString() };
    console.log(s.name, ((Date.now() - t0) / 1000).toFixed(1) + 's');
    fs.writeFileSync(metaFile, JSON.stringify(meta, null, 1));
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
