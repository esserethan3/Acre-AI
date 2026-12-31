'use strict';
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (v, d = 0) => (v === null || v === undefined || isNaN(v)) ? '—' : Number(v).toLocaleString('en-US', {maximumFractionDigits: d, minimumFractionDigits: d});
const money = v => (v === null || v === undefined) ? '—' : '$' + fmt(v);
const mi = m => (m === null || m === undefined) ? '—' : (m / 1609.344).toFixed(1) + ' mi';
const when = t => t ? new Date(t * 1000).toLocaleString('en-US', {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'}) : '—';
const day = t => t ? new Date(t * 1000).toLocaleDateString('en-US', {year: 'numeric', month: 'short', day: 'numeric'}) : '—';
const dueDay = t => new Date(t * 1000).toLocaleDateString('en-US', {year: 'numeric', month: 'short', day: 'numeric', timeZone: 'America/Chicago'});   // a deadline is a day in Texas, wherever it is read
const texasDay = t => new Date(t * 1000).toLocaleDateString('sv-SE', {timeZone: 'America/Chicago'});          // the same as 2026-12-27
const pct = v => (v === null || v === undefined) ? '—' : (v >= 1 ? v.toFixed(1) : Number(v.toPrecision(2)).toString()) + '%';
const vcls = v => v === 'LIKELY GO' ? 'go' : v === 'LIKELY NO-GO' ? 'nogo' : 'inv';
const pill = v => `<span class="pill ${vcls(v)}">${esc(v || '—')}</span>`;
const sc = v => (v === null || v === undefined) ? '—' : Math.round(v);
// FOUR STANDINGS, NOT THREE. "floor" used to mean both "read and it adds
// nothing" and "nobody looked", and those are opposite facts about a number.
// Sutton sat in the second group at one acre on a well until its own rules
// turned out to require ten — a tenfold overstatement of lot yield, in the
// direction that sells. An assumed floor is now its own badge and its own
// colour, because a buyer choosing between two counties should see which one
// nobody has checked.
const RULES_BADGE = {own: ['ok', 'own order', "the county's own subdivision or septic order was read"],
  floor: ['ok', 'floor checked', "this county's instruments were read and set nothing above 30 TAC 285.4, so the state's figure is the county's"],
  assumed: ['warn', 'floor ASSUMED', 'nobody has read this county: 30 TAC 285.4 is standing in for a rule that may be far stricter, so any lot yield here is a ceiling and not an estimate'],
  none: ['bad', 'not encoded', 'no rule set for this county']};
const rulesChip = f => { const b = RULES_BADGE[f] || RULES_BADGE.none;
  return `<span class="${b[0]}" title="${esc(b[2])}">${esc(b[1])}</span>`; };
const DEAD_STAGES = ['rejected', 'closed'];          // a packet is built from the sites still being worked
const STAGE_LABEL = {identified: 'Identified', viewed: 'Viewed', contacted: 'Contacted', interested: 'Owner interested', loi: 'LOI', diligence: 'Diligence', rejected: 'Rejected', closed: 'Closed'};
const USE_LABEL = {data_center: 'Data center', industrial: 'Industrial', residential: 'Master-planned residential', land: 'Land investment'};
let ME = null, LAST = null, MAP = null, PROJECTS = null;
// A presentation is on (present.py, present.js): no page says a score, a rank or a verdict, and where one would, it asks this.
const pres = () => !!(ME && ME.presentation);
const NOT_SHOWN = 'not shown in this presentation';                    // what the server writes in the place of a line it leaves out (present.NOT_SHOWN)
// under a box whose text on file is not shown whole (a row's left_out): a save that leaves the box as it is keeps the text on file
const keptNote = (row, ...keys) => ((row && row.left_out) || []).some(k => keys.includes(k)) ? '<p class="small mute kept" style="margin:4px 0 0">The text on file says more than this presentation shows. Left as it is, it is kept whole; what you type here replaces it.</p>' : '';
// what a form sends of a text on file: nothing where the box was left as it was, so that what is on file by then stays, a colleague's newer text too
const ownEnds = v => String(v ?? '').replace(/\r\n?/g, '\n');          // (as a box writes its line ends)
const unlessLeft = (row, key, v) => v === ownEnds(row[key]) ? undefined : v;
const anySent = body => Object.values(body).some(x => x !== undefined);
const asFiled = (row, now, state = 'status') => {      // the first of two saves went through: the second, a second try, or the form opened again goes on from there
  if (!now) return;
  for (const k of ['answer', 'source', 'response', 'responded_by', 'result', 'updated']) if (k in now) row[k] = now[k];
  row.left_out = now.left_out; row[state] = now.status;
};
// a text a person typed, where a list prints it: as it stands, or the words that say it is on file and not shown
const onFile = (row, key) => !!(row && (row[key] || (row.left_out || []).includes(key)));
const ownText = (row, key) => row[key] ? esc(row[key]) : onFile(row, key) ? `<span class="mute">${NOT_SHOWN}</span>` : '';
// THE TARGET TRAVELS WITH THE PARCEL. A search is scored against the ask's own use, load, water and acreage; the site page,
// the memo and the comparison must be scored against the same target, or the same parcel shows two scores. The target the
// last search resolved is kept here and written into every site link as a hash query (#/site/County/APN?use=…&acres_min=…),
// so a reload, a shared link and the compare tray all carry it; the site page's own selector rewrites that query.
let TARGET = null;
const TARGET_KEYS = ['use', 'load_mw', 'water_afy', 'acres_min', 'acres_max', 'strategy'];
const targetOf = t => t ? {use: t.use, load_mw: t.load_mw, water_afy: t.water_afy, acres_min: t.acres ? t.acres[0] : t.acres_min, acres_max: t.acres ? t.acres[1] : t.acres_max, strategy: t.strategy || undefined} : null;
const targetQS = t => { if (!t || !t.use) return ''; const q = new URLSearchParams(); TARGET_KEYS.forEach(k => { if (t[k] !== null && t[k] !== undefined && t[k] !== '') q.set(k, t[k]); }); return q.toString(); };
const parseTargetQS = qs => { const q = new URLSearchParams(qs || ''); const t = {}; TARGET_KEYS.forEach(k => { if (q.has(k) && q.get(k) !== '') t[k] = (k === 'use' || k === 'strategy') ? q.get(k) : +q.get(k); }); return t.use ? t : null; };
const tq = t => { const q = targetQS(targetOf(t)); return q ? '?' + q : ''; };   // '?use=…&load_mw=…&acres_min=…' or '' — every per-site route scores against the page's own target
const siteHash = (county, apn, t) => { const qs = targetQS(t || TARGET); return `#/site/${encodeURIComponent(county)}/${encodeURIComponent(apn)}${qs ? '?' + qs : ''}`; };
// The six readiness components in the order THIS target weighs them (the engine's WEIGHTS,
// carried on the site payload): power leads a data-center read, development and the market lead a
// residential one. Ties keep the engine's own order. Tiles, section cards and the compare table all use it.
const COMP_KEYS = ['power', 'water', 'development', 'transportation', 'commercial', 'land'];
const SECTION_TITLE = {power: 'Power readiness', water: 'Water readiness', development: 'Development readiness', transportation: 'Transportation', commercial: 'Commercial signals', land: 'Land fit'};
const compOrder = s => { const w = (s && s.weights) || {}; return COMP_KEYS.slice().sort((a, b) => (w[b] || 0) - (w[a] || 0)); };
const DECISIVE_KIND = {'no-go': 'Sets the verdict', hard: 'Named blocker'};
// What decides this site: the verdict's own triggers and any named blocker, shown above the tiles whatever the weights.
const decisiveCard = s => { const d = (s && s.decisive) || [];
  return `<section class="card decisive" aria-labelledby="decH" style="margin:12px 0"><h2 id="decH" class="up" style="margin:0 0 6px;font-size:12px">What decides this</h2>${d.length
    ? `<ul style="margin:0;padding-left:18px">${d.map(r => `<li><b>${esc(DECISIVE_KIND[r.kind] || r.kind)}</b> · ${esc(SECTION_TITLE[r.component] || r.component)}: ${esc(r.finding)}</li>`).join('')}</ul>`
    : '<p class="small mute" style="margin:0">No finding on record disqualifies this site for the stated target; the verdict follows the weighted score.</p>'}</section>`; };
const decisiveText = s => { const d = (s && s.decisive) || []; return d.length ? d.map(r => `${esc(DECISIVE_KIND[r.kind] || r.kind)}: ${esc(r.finding)}`).join('<br>') : 'none on record'; };
const EV_STATUS = {reported: 'Reported record', estimate: 'Acre estimate', confirm: 'Needs confirmation', conflict: 'Records disagree', unavailable: 'Not held'};
const EV_DOMAIN = {water: 'Water', power: 'Power', access: 'Access', title: 'Title and acreage', valuation: 'Valuation', flood: 'Flood', incentives: 'Incentives', other: 'Other'};
// The evidence register: one record per finding, the decision domains first; conflicts and gaps are never folded away.
const claimShort = c => c.length > 170 ? c.slice(0, 170) + '…' : c;
const evidenceCard = s => { const fs = s.evidence || []; if (!fs.length) return '';
  const sm = s.evidence_summary || {}; const b = sm.by_status || {};
  const key = ['water', 'power', 'access', 'title', 'valuation'];
  const lead = fs.filter(f => key.includes(f.domain) || f.status === 'conflict' || f.status === 'unavailable');
  const row = f => `<details class="ev"><summary><span class="pill ${f.status === 'conflict' || f.status === 'unavailable' ? 'nogo' : f.status === 'confirm' ? 'inv' : 'stage'}">${esc(EV_STATUS[f.status] || f.status)}</span> <b>${esc(EV_DOMAIN[f.domain] || f.domain)}</b> · <span data-claim="${esc(f.key)}">${esc(claimShort(f.claim))}</span></summary>
    <dl class="small ev-dl"><dt>Finding id</dt><dd class="mono">${esc(f.id)}</dd>
    ${f.value != null ? `<dt>Value</dt><dd>${esc(fmt(f.value, Math.abs(f.value) < 100 ? 2 : 0))} ${esc(f.unit || '')}</dd>` : ''}
    <dt>Scope</dt><dd>${esc(f.scope || '—')}</dd>
    <dt>Source</dt><dd>${esc(f.publisher || '—')}${f.title ? ' — ' + esc(f.title) : ''}${f.url ? ` · <a class="ul" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">publisher's page</a>` : ''}</dd>
    <dt>Dates</dt><dd>${f.dates && f.dates.store_built ? `store built ${esc(f.dates.store_built)} (${esc(f.dates.basis || '')})` : 'no store date held for this line'}</dd>
    <dt>Located in</dt><dd class="mono">${esc(f.locator || '—')}</dd>
    ${f.excerpt ? `<dt>Record says</dt><dd>${esc(f.excerpt)}</dd>` : ''}
    <dt>What Acre did</dt><dd>${esc(f.transformations || 'restated')}</dd>
    ${(f.conflicts || []).length ? `<dt>Disagreeing records</dt><dd>${f.conflicts.map(c => `${esc(c.record)}: ${esc(c.says)}`).join('<br>')}</dd>` : ''}
    <dt>What it is not</dt><dd>${esc(f.limitation || '—')}</dd></dl></details>`;
  return `<details class="card" id="evidenceCard"><summary><h2 style="display:inline;margin:0">Evidence register</h2> <span class="small mute">— ${sm.n || fs.length} findings: ${b.reported || 0} reported records · ${b.estimate || 0} Acre estimates · ${b.confirm || 0} need confirmation · ${b.conflict || 0} where records disagree · ${b.unavailable || 0} not held · sources registered for ${sm.registered || 0}${sm.not_shown ? ` · ${sm.not_shown} more ${NOT_SHOWN}` : ''}</span></summary>
    <p class="small mute">Each finding keeps the same id on this page, in the comparison and in the memo. A finding whose source is not yet registered says so rather than borrowing a citation.</p>
    ${lead.map(row).join('')}
    <details><summary class="small">The other ${fs.length - lead.length} findings</summary>${fs.filter(f => !lead.includes(f)).map(row).join('')}</details></details>`; };
const weightsLine = s => { const w = (s && s.weights) || {}; return compOrder(s).map(k => `${k} ${Math.round((w[k] || 0) * 100)}%`).join(' · '); };
// THE BACKDROP. CARTO's light basemap began answering every keyless request with an "API KEY REQUIRED"
// tile, which left every map in the portal on a blank ground. The USGS National Map topographic service is
// public domain and keyless, and its roads, towns, streams and contours are what a land screen wants anyway.
const BASE_TILES = ['https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}'];
const BASE_ATTRIB = 'USGS The National Map (public domain)';
const BASE_SRC = {type: 'raster', tileSize: 256, maxzoom: 16, tiles: BASE_TILES, attribution: BASE_ATTRIB};
const store = {get(k, d) { try { return JSON.parse(localStorage.getItem('acre.' + k)) ?? d; } catch (e) { return d; } }, set(k, v) { try { localStorage.setItem('acre.' + k, JSON.stringify(v)); } catch (e) {} }};

window.addEventListener('unhandledrejection', e => { if (e.reason && (e.reason.toasted || e.reason.message === 'sign in')) e.preventDefault(); });
function toast(msg, ms = 2600) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove('on'), ms); }
let NAV = 0;                                                           // bumped on every route change; a read started under an older page never lands on the new one
const STALE = new Promise(() => {});                                   // a promise that never settles: the view that awaited it stops where it is
async function api(path, opts = {}) {
  const o = {method: opts.method || (opts.body ? 'POST' : 'GET'), headers: {}, credentials: 'same-origin'}; const write = o.method !== 'GET' && !opts.read;
  if (opts.body !== undefined) { o.headers['content-type'] = 'application/json'; o.body = JSON.stringify(opts.body); }
  if (ME) o.headers['x-acre-presentation'] = ME.presentation || 'none';   // the mode this page was drawn in: a portal started again in another one answers nothing of it, and saves nothing
  const nav = NAV;
  // the page moved on while this read was out, its head, its body or the failure of either: a slow site page must not paint over the Reports page, nor a search (`read`: it is asked by POST)
  const here = x => { if ((o.method === 'GET' || opts.read) && nav !== NAV && !opts.any) return STALE; return x; };
  const r = await fetch(path, o).then(here, async e => { await here(); if (!write && !opts.lost) throw e instanceof TypeError ? new Error('The portal did not answer. Try again in a moment.') : e;     // ("Failed to fetch", as a browser has it)
    const m = opts.lost || 'No answer came from the portal, so this may not have been saved. Open the page again to see what is on file.';   // (perhaps only the answer was lost)
    if (!opts.quiet) toast(m, 8000); const err = new Error(m); err.toasted = true; throw err; });
  if (r.status === 401 && !opts.quiet) { showLogin(write || !$('#drawer').hidden || typed($('#view')));
    if (!LEFT || !LEFT.back) { if (write) LEFT = {saving: true}; throw new Error('sign in'); }     // (a read of another page was refused first: it is told once they are back)
    if (write) LEFT.saving = true; await LEFT.back; return api(path, opts); }     // the same person is back where they stood: what they were saving is sent now
  if (opts.raw) return r;
  const j = await here(await r.json().catch(() => ({})));
  if (!r.ok) { const m = j.detail || r.statusText; if (!opts.quiet) toast(m, 4000); const err = new Error(m); err.toasted = true; throw err; }
  return j;
}
// and so does a link to a file of the portal's, which sends no header: its address says it
document.addEventListener('click', e => { const a = ME && e.target.closest && e.target.closest('a[href^="/api/"]'); if (a) { const u = new URL(a.href); u.searchParams.set('drawn', ME.presentation || 'none'); a.href = u.pathname + u.search; } }, true);
async function download(path, body, name) {
  const r = await api(path, {body, raw: true, any: true, lost: 'No answer came from the portal, so there is no file.'});   // (a file asked for comes, whatever page is open by then)
  if (!r.ok) { const j = await r.json().catch(() => ({})); toast(j.detail || 'export failed', 4000); return; }
  const cd = r.headers.get('content-disposition') || ''; const own = cd.match(/filename\*=UTF-8''([^;]+)/i), m = own ? ['', decodeURIComponent(own[1])] : cd.match(/filename="([^"]+)"/);
  const blob = await r.blob(); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = (m && m[1]) || name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/* ---------------------------------------------------------------- auth --- */
/* The login runs out under a person, in a form that is typed into or at the press that saves it. The page is only hidden then, its drawer too (on a phone
   it would cover the login form), and once the same person has signed in again it is shown as it stood. Anyone else gets a page of their own. */
let LEFT = null, WHO = null;                                           // where they stood; and whose page this is
function showLogin(keep = false) {
  if (ME) { LEFT = null; if (keep) { LEFT = {mode: ME.presentation, at: location.hash, form: !$('#drawer').hidden}; LEFT.back = new Promise(ok => { LEFT.again = ok; }); } }
  ME = null; $('#shell').hidden = true; $('#drawer').hidden = true; $('#login').hidden = false; $('#email').focus(); }
// What was searched, compared and opened is kept by the browser, whoever signs in next: it goes with the person. How people's names are shown (records.js) is the machine's own setting, and stays.
function forget() {
  try { Object.keys(localStorage).filter(k => k.startsWith('acre.') && k !== 'acre.privacy').forEach(k => localStorage.removeItem(k)); } catch (e) { /* it keeps nothing */ }
  location.replace(location.pathname + location.search); }
$('#loginForm').addEventListener('submit', async e => {
  e.preventDefault(); const b = e.target.querySelector('button[type=submit]'); if (b.disabled) return; b.disabled = true; $('#loginErr').textContent = '';
  const body = {email: $('#email').value, password: $('#pw').value}; if (!$('#codeRow').hidden) body.code = $('#code').value;
  try { await api('/api/login', {body, quiet: true, lost: 'The portal did not answer. Try again in a moment.'}); $('#codeRow').hidden = true; $('#code').value = $('#pw').value = ''; await boot(); }
  catch (err) { if (/^second factor/.test(err.message)) { $('#codeRow').hidden = false; $('#code').focus(); $('#loginErr').textContent = 'Enter the six-digit code from your authenticator app.'; } else $('#loginErr').textContent = err.message; }
  finally { b.disabled = false; }
});
$('.skip').addEventListener('click', e => { e.preventDefault(); $('#view').focus(); });   // its address, #view, is no page's: the router took the reader off the page they were on
$('#logout').addEventListener('click', async e => { e.preventDefault(); await api('/api/logout', {method: 'POST', lost: 'No answer came from the portal: you may still be signed in.'}); forget(); });
async function boot() {
  try { ME = await api('/api/me', {quiet: true}); } catch (e) { showLogin(); return; }
  const last = WHO || store.get('user', ME.user.id); WHO = ME.user.id; if (last !== WHO) { forget(); return; } store.set('user', WHO);
  $('#login').hidden = true; $('#shell').hidden = false;
  $('#wsName').textContent = ME.workspace.name; $('#whoami').textContent = `${ME.user.name || ME.user.email} · ${ME.user.role}`;
  const ext = ME.user.role === 'external';                       // a consultant sees their projects, not the workspace's search, team or keys
  document.querySelectorAll('#rail a[data-nav]').forEach(a => { if (['search', 'records', 'team', 'map', 'data', 'knowledge', 'tasks'].includes(a.dataset.nav)) a.hidden = ext; });
  $('#topSearch').hidden = ext;
  ['external', 'viewer'].forEach(r => document.body.classList.toggle('is-' + r, ME.user.role === r));      // app.css: what the server always refuses this role is not offered
  $('#indexLine').textContent = `${fmt(ME.index.parcels)} parcels · ${ME.index.counties} counties`;
  badge(ME.unread_alerts); const left = LEFT; LEFT = null;
  if (ME.user.must_change) { location.hash = '#/settings'; toast('Set a password of your own before you go on', 5000); }
  else if (ME.workspace.require_2fa && !ME.user.totp_enabled) { location.hash = '#/settings'; toast('Your workspace requires a second factor — set it up before you go on', 6000); }
  else if (left && left.mode === ME.presentation && left.at === location.hash) { $('#drawer').hidden = !left.form; left.again(); return; }
  else if (!location.hash || location.hash === '#/' || (ext && location.hash === '#/home')) location.hash = ext ? '#/projects' : '#/home';
  if (left && left.saving) toast('Signed in. What you were saving when the login ran out was not saved.', 6000);
  route();
}
function badge(n) { const b = $('#alertBadge'); b.hidden = !n; b.textContent = n || ''; }
// a pair of coordinates, or a line that starts with a house number and names Texas or a zip and asks for no acres, load or miles, is a place to find — not a screen to run
function looksLikePlace(q) { return /^\s*-?\d{1,3}(\.\d+)?\s*[,;\s]\s*-?\d{1,3}(\.\d+)?\s*$/.test(q) || (/^\d{1,6}\s+\S/.test(q) && /\b(TX|Texas|\d{5})\b/i.test(q) && !/\b(acres?|acre-feet|MW|kV|miles?|mi|sites?|parcels?|within)\b/i.test(q)); }
$('#topSearch').addEventListener('submit', e => { e.preventDefault(); const q = $('#topQ').value.trim(); if (q) goTo((looksLikePlace(q) ? '#/locate/' : '#/search/') + encodeURIComponent(q)); });
// the page that is open is asked for again by its own link and by the same search: the address stays, so the browser tells no one
const goTo = hash => { if (location.hash !== hash) location.hash = hash; else if (!typed($('#drawer'))) route(); };     // (not over a form that is typed into)
$('#rail').addEventListener('click', e => { const a = e.target.closest('a[data-nav]'); if (a && a.getAttribute('href') === location.hash && !e.ctrlKey && !e.metaKey && !e.shiftKey) goTo(location.hash); });

/* -------------------------------------------------------------- router --- */
const VIEWS = {home, map: mapView, assemble: assembleView, search: searchView, locate: locateView, projects, project, searches, sites, site, reports, alerts, data, team, settings, compare, knowledge: knowledgeView, tasks: tasksView, digest: digestView};
window.addEventListener('hashchange', route);
const failed = e => { $('#view').innerHTML = `<div class="card bad">${esc(e && e.message || e && e.detail || String(e))}</div>`; };   // never "[object Object]"
// a page drawn again by one of its own buttons, at the same address: its failure is told as the router tells one
const again = draw => { const own = ROUTED, back = KEPT = KEPT || standing($('#view'));
  draw().then(() => { if (own === ROUTED) { KEPT = null; back(); } }).catch(e => { if (own === ROUTED) failed(e); }); };
let KEPT = null;                                                       // what stood typed in a page that is still being drawn again
let ROUTED = 0;                                                        // which opening of a page this is; NAV moves on within one too, where a search draws its page again
function route() {
  if (!ME) return;
  NAV++; const own = ++ROUTED; DUE = null;
  const parts = location.hash.replace(/^#\//, '').split('/'); const name = parts[0] || 'home';
  document.querySelectorAll('#rail a[data-nav]').forEach(a => a.classList.toggle('on', a.dataset.nav === name || (name === 'project' && a.dataset.nav === 'projects') || (name === 'site' && a.dataset.nav === 'sites')));
  closeDrawer(); if (name !== 'map' && MAP) { MAP.remove(); MAP = null; }
  const fn = VIEWS[name] || VIEWS.home; const view = $('#view'); const back = KEPT = DRAWN === location.hash ? KEPT || standing(view) : () => {}; DRAWN = location.hash; view.innerHTML = '<p class="mute">Loading…</p>';
  const TITLES = {home: 'Home', map: 'Map', assemble: 'Parcel Assembly', search: 'AI Search', locate: 'Find a parcel', projects: 'Projects', project: 'Project', searches: 'Saved Searches', sites: 'Sites', reports: 'Reports', alerts: 'Alerts', tasks: 'Tasks', digest: 'Digest', knowledge: 'Knowledge network', data: 'Data / Exports', team: 'Team', settings: 'Settings', site: 'Site Intelligence', compare: 'Compare sites', records: 'Land records'};
  document.title = `${TITLES[name] || 'Home'} · Acre AI`;                         // 2.4.2: the tab names the view
  const plain = x => { try { return decodeURIComponent(x); } catch (e) { return x; } };   // (an address typed by hand may hold a bare %)
  Promise.resolve(fn(...parts.slice(1).map(plain)))
    .then(() => { if (own !== ROUTED) return; KEPT = null; labelControls(view); back(); if (!location.hash.includes('#view') && !view.contains(document.activeElement)) view.focus({preventScroll: true}); })   // 2.4.3: a route change lands keyboard and screen-reader users on the new view, not on nothing
    .catch(e => { if (own === ROUTED) failed(e); });
}
// 1.3.1 / 4.1.2: the views write "<label>Name</label><input id=…>" — tie each such label to the control that follows it, so the
// control has a programmatic name without touching every template; a label that already names one is left alone
// the passes write "NONE" where a layer found nothing; say it in words
// a stamped field has three states: never read (null — the pass has not reached this parcel), read and empty (NONE), a value.
// two of a layer's areas at one point are stamped "Edwards / Trinity", or "A WSC | CITY OF B" where two utilities'
// certificates overlap, and are shown as both (2026-12-20, 2026-12-25)
function bothSaid(v, by = ' / ') { return v == null ? v : eachOf(v, by).join(' and '); }
function eachOf(v, by = '|') {                              // the names in one stamp, one that is spelled two ways once
  const key = x => x.toUpperCase().replace(/[^A-Z0-9]+/g, ' ').trim();
  return String(v ?? '').split(by).map(x => x.trim()).filter((x, i, all) => all.findIndex(y => key(y) === key(x)) === i);
}
function noneWord(v, word) { return v == null || String(v).trim() === '' ? 'not evaluated' : /^(NONE|NULL)$/i.test(String(v).trim()) ? word : String(v); }
function labelControls(root) {
  root.querySelectorAll('.kv').forEach(kv => [...kv.children].forEach((el, i) => el.setAttribute('role', i % 2 ? 'definition' : 'term')));   // 1.3.1: label/value pairs read as term and definition
  root.querySelectorAll('label:not([for])').forEach(l => { if (l.querySelector('input,select,textarea')) return;
    const n = l.nextElementSibling; if (n && /^(INPUT|SELECT|TEXTAREA)$/.test(n.tagName) && n.id) l.htmlFor = n.id; });
}
function closeDrawer() { SHEETS++; $('#drawer').hidden = true; $('#drawer').innerHTML = ''; }
let SHEETS = 0;                                                        // counts what the drawer was opened for: an older press that is answered later opens nothing over it
const nextSheet = () => { const own = ++SHEETS, at = location.hash; return () => own === SHEETS && at === location.hash; };
function openDrawer(html, same = false) { const d = $('#drawer'); SHEETS++;
  html = `<div class="row" style="margin-bottom:10px"><button class="sm right" id="drawerClose">Close</button></div>` + html; if (same) rewrite(d, html); else d.innerHTML = html;
  d.hidden = false; labelControls(d); $('#drawerClose').onclick = () => { closeDrawer(); if (DUE === location.hash && !typed($('#view'))) route(); }; }

/* ------------------------------------------------- typed, and pressed --- */
// what a person changed since a control was drawn
const changed = i => /^(checkbox|radio)$/.test(i.type) ? i.checked !== i.defaultChecked : i.type === 'file' ? i.files.length > 0
  : i.tagName === 'SELECT' ? i.options.length > 0 && i.selectedIndex !== Math.max(0, [...i.options].findIndex(o => o.defaultSelected)) : i.value !== i.defaultValue;
const typed = box => [...box.querySelectorAll('input,textarea,select:not([aria-label$="export format" i])')].some(changed);     // (a file's format is picked, not typed)
// what stands typed in a card or a page that is about to be written anew: call the answer afterwards to have it given back, and the cursor
function standing(box) {
  const own = [...box.querySelectorAll('input[id],textarea[id],select[id]')], at = document.activeElement, cur = own.includes(at) ? [at.selectionStart, at.selectionEnd] : null;
  const told = [...box.querySelectorAll('.once[id]')];                    // and what was shown once
  return () => { told.forEach(was => { const i = was.isConnected ? null : box.querySelector('#' + CSS.escape(was.id)); if (i && !i.innerHTML) { i.innerHTML = was.innerHTML; i.classList.add('once'); } });
    own.forEach(was => { const i = was.isConnected ? null : box.querySelector('#' + CSS.escape(was.id)); if (!i || i.type !== was.type || i.oninput || i.onchange) return;     // (a filter, or a list that acts at once, is the page's own)
    if (changed(was)) { if (/^(checkbox|radio)$/.test(i.type)) i.checked = was.checked; else if (i.type === 'file') i.files = was.files; else if (i.tagName !== 'SELECT' || [...i.options].some(o => o.value === was.value)) i.value = was.value; }
    if (cur && was === at) { i.focus({preventScroll: true}); try { i.setSelectionRange(...cur); } catch (e) { /* a date, a list */ } } }); }; }
function rewrite(box, html) { const back = standing(box); box.innerHTML = html; back(); }
// of several reads for one card the last one asked for draws it
const turnOf = card => { const own = card.turn = (card.turn || 0) + 1; return () => card.turn === own; };
/* What comes of a press once the portal has answered belongs to where it was pressed. The form it stood in is closed, and no other that was opened since.
   The card or the page is drawn again while its address is the one open: a reader who went on is left alone. And a page is not drawn over another form that
   stands open, nor a tract's over what is typed in one of its cards (then the card alone is): it is drawn once that form is closed. */
let DUE = null, DRAWN = null;                                          // the address of a page that waits to be drawn again; the address of the one that is drawn
const pressed = el => {
  const at = location.hash, d = $('#drawer'), sheet = d.contains(el) ? d.firstElementChild : null, form = el.closest('form');
  const held = f => JSON.stringify([...f.elements].map(i => [i.value, i.checked])), sent = form && held(form);     // the form as it was sent
  return {
    here: () => location.hash === at && (!sheet || sheet.isConnected),
    shut() { if (sheet) { if (sheet.isConnected) closeDrawer(); return; }
      const f = form && (form.isConnected ? form : document.getElementById(form.id)); if (f && held(f) === sent) f.reset(); },     // what was typed into it since is not on file, and stays
    go(hash, said) { const here = this.here(); this.shut(); if (here) goTo(hash); else toast(said); },     // on to what was made, for one who waited; another is told
    done(card = null, page = !card) {
      this.shut(); if (location.hash !== at) return;
      if ((page || DUE === at) && d.hidden && !(card && typed($('#view')))) { route(); return; }
      if (page) DUE = at;
      if (card) card(); }}; };
// a list or a box shows what is on file: where the save failed it is put back
const settle = (i, ok) => { if (i.tagName === 'SELECT') [...i.options].forEach(o => { if (ok) o.defaultSelected = o.selected; else o.selected = o.defaultSelected; });
  else if (i.type === 'checkbox') { if (ok) i.defaultChecked = i.checked; else i.checked = i.defaultChecked; } };
// and the boxes of a card that only works something out: once that is asked, nothing in them waits to be filed
const worked = form => [...form.elements].forEach(i => { if (i.tagName === 'SELECT') settle(i, true); else i.defaultValue = i.value; });
// boxes that stand in no form of their own, once what was in them is on file
const clear = (...ids) => ids.map(id => $(id)).forEach(i => { if (i) { settle(i, false); if (i.tagName !== 'SELECT' && i.type !== 'checkbox') i.value = i.defaultValue; } });
// the handler of a button, a list, a box or a form that has the portal do something: one press at a time, and its failure is told
const press = fn => async function (e) {
  const el = this, b = el.tagName === 'FORM' ? el.querySelector('button:not([type=button])') || el : el; if (e && e.type === 'submit') e.preventDefault();
  if (b.disabled) return;
  const own = pressed(el), held = document.activeElement === b; b.disabled = true;
  try { await fn(own, el); settle(el, true); }
  catch (err) { settle(el, false); if (!err.toasted && err.message !== 'sign in') toast(err.message || String(err), 5000); }
  finally { b.disabled = !!own.over; if (held && b.isConnected && document.activeElement === document.body) b.focus({preventScroll: true}); }
};
// what is shown once (a password, a key, a secret) is shown where it was asked for, or beside the page that is open by then
const once = (place, html) => { const before = b => b && b.classList.contains('once') ? b.innerHTML : '';     // (what stands there was shown once too)
  if (place && place.isConnected) { place.innerHTML = html + before(place); place.classList.add('once'); return; } if (!typed($('#drawer'))) { openDrawer(`<div class="once">${html}${before($('#drawer .once'))}</div>`); return; }
  const d = document.createElement('div'); d.innerHTML = html; toast(d.textContent, 60000); };
const base64Of = f => new Promise((ok, no) => { const rd = new FileReader(); rd.onload = () => ok(String(rd.result).split(',')[1] || ''); rd.onerror = () => no(new Error('The file could not be read')); rd.readAsDataURL(f); });

/* ---------------------------------------------------------------- home --- */
async function home() {
  const ext = ME.user.role === 'external';
  const ex = ext ? [] : (await api('/api/search/examples')).examples; const recent = store.get('recent', []);
  const [pl, al, tk, kn, dg] = await Promise.all([api('/api/projects'), api('/api/alerts?unread=1&limit=5'), ext ? Promise.resolve({tasks: []}) : api('/api/tasks?scope=week').catch(() => ({tasks: []})), ext ? Promise.resolve(null) : api('/api/knowledge').catch(() => null), api('/api/digest?days=7').catch(() => null)]);
  const ms = ext ? {sites: []} : await api('/api/sites?mine=1').catch(() => ({sites: []}));
  const sl = ext ? {sites: []} : await api('/api/sites?stale=1').catch(() => ({sites: []})); sl.sites.sort((a, b) => (b.days_in_stage || 0) - (a.days_in_stage || 0));
  const counts = {}; pl.projects.forEach(p => Object.entries(p.counts || {}).forEach(([k, v]) => counts[k] = (counts[k] || 0) + v));
  const unread = al.alerts;
  $('#view').innerHTML = `
  <div style="max-width:900px;margin:30px auto 0">
    <h1 style="font-size:28px">${ext ? 'Your projects' : 'What are you trying to find?'}</h1>
    ${ext ? '' : `<p class="mute">Say it the way you would to an analyst. Acre reads the use, the size, the power and water it needs, the distances that matter and where — then screens every parcel in Texas.</p>
    <form id="homeForm" class="row" style="margin:14px 0"><input class="big" id="homeQ" placeholder="${esc(ex[0])}" aria-label="What are you trying to find"><button class="pri" style="padding:14px 22px">Search</button></form>
    <div>${ex.map(e => `<span class="chip" data-q="${esc(e)}">${esc(e)}</span>`).join('')}</div>
    ${recent.length ? `<h3>Recent</h3><div>${recent.map(e => `<span class="chip" data-q="${esc(e)}">${esc(e)}</span>`).join('')}</div>` : ''}`}
    <div class="grid g3" style="margin-top:28px">
      <div class="card"><div class="up">Pipeline</div>${Object.keys(counts).length ? Object.entries(counts).map(([k, v]) => `<div class="row"><span>${STAGE_LABEL[k] || k}</span><b class="n right">${v}</b></div>`).join('') : '<p class="mute small">No sites in a project yet — run a search and add its Tier 1 list.</p>'}
        <p><a href="#/projects">Projects →</a></p></div>
      <div class="card"><div class="up">Alerts</div>${unread.length ? unread.map(a => `<p class="small">${esc(a.text)}</p>`).join('') : '<p class="mute small">Nothing new. Saved searches with monitoring on will alert you here.</p>'}<p><a href="#/alerts">Alerts →</a></p></div>
      ${ext ? '' : `<div class="card"><div class="up">Deadlines this week</div>${tk.tasks.length ? tk.tasks.slice(0, 5).map(k => `<p class="small${k.overdue ? ' overdue' : ''}"><span class="mute">${k.due_at ? dueDay(k.due_at) : 'no date'}</span> ${esc(k.title)} — <a class="ul" href="#/site/${encodeURIComponent(k.county)}/${encodeURIComponent(k.apn)}">${esc(k.county)} ${esc(k.apn)}</a></p>`).join('') : '<p class="mute small">Nothing due this week. A sent letter, a counter and an investigation set their own.</p>'}<p><a href="#/tasks">Tasks →</a></p></div>
      ${ext ? '' : `<div class="card"><div class="up">Assigned to me</div>${ms.sites.length ? ms.sites.slice(0, 5).map(s => `<p class="small"><a class="ul" href="#/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}">${esc(s.county)} ${esc(s.apn)}</a> <span class="mute">· ${esc(STAGE_LABEL[s.stage] || s.stage)}</span></p>`).join('') : '<p class="mute small">Nothing is assigned to you. A site is assigned from its card on the board.</p>'}<p><a href="#/sites/all/mine">Sites assigned to me →</a></p></div>`}
      ${ext ? '' : `<div class="card"><div class="up">Waiting the longest</div>${sl.sites.length ? sl.sites.slice(0, 5).map(s => `<p class="small"><a class="ul" href="#/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}">${esc(s.county)} ${esc(s.apn)}</a> <span class="warn">${s.days_in_stage} d</span> <span class="mute">at ${esc(STAGE_LABEL[s.stage] || s.stage)}${s.project ? ' · ' + esc(s.project) : ''}</span></p>`).join('') : '<p class="mute small">No live site has sat at its stage for thirty days.</p>'}<p><a href="#/sites">Every site, with its days at its stage →</a></p></div>`}
      <div class="card"><div class="up">What the network knows</div>${kn && kn.n ? `<p class="small">${kn.n} entr${kn.n === 1 ? 'y' : 'ies'}: ${Object.entries(kn.own.kinds).slice(0, 4).map(([k, n]) => `${esc(kn.kinds[k] || k)} ${n}`).join(' · ')}${Object.keys(kn.own.by_authority).length ? ` · ${Object.keys(kn.own.by_authority).length} authorit${Object.keys(kn.own.by_authority).length === 1 ? 'y' : 'ies'} answered` : ''}</p>` : '<p class="mute small">Nothing yet. A verified answer, a decided offer, a closed or rejected site, a market fact or a document read becomes an entry.</p>'}<p><a href="#/knowledge">Knowledge network →</a></p></div>`}
      <div class="card"><div class="up">This week</div>${dg ? `<p class="small">${esc(dg.headline)}.</p>` : '<p class="mute small">The week\'s changes appear here.</p>'}<p><a href="#/digest">Digest →</a></p></div>
      <div class="card"><div class="up">Coverage</div><p class="small">${fmt(ME.index.parcels)} parcels in ${ME.index.counties} counties, ${ME.index.fields} engine fields each, indexed ${esc(ME.index.latest || '')}.</p><p><a href="#/data">Data / Exports →</a></p></div>
    </div>
  </div>`;
  if (ext) return;
  $('#homeForm').onsubmit = e => { e.preventDefault(); const q = $('#homeQ').value.trim() || ex[0]; location.hash = '#/search/' + encodeURIComponent(q); };
  document.querySelectorAll('.chip[data-q]').forEach(c => c.onclick = () => location.hash = '#/search/' + encodeURIComponent(c.dataset.q));
}

/* -------------------------------------------------------------- search --- */
function rowsTable(rows, opts = {}) {
  const dsl = rows.some(r => r.strategy_score != null);
  if (dsl || opts.strategy) return strategyRows(rows, opts);   // a strategy search with no result keeps its own columns
  return `<div class="tbl"><table><thead><tr>${opts.select ? '<th><span class="sr">Select</span></th>' : ''}<th class="n">#</th><th>County</th><th>Parcel</th><th class="n" title="Acquisition acreage: the district's legal acreage where recorded, else the mapped polygon">Acres</th>${dsl ? '<th class="n" title="Develop-and-sell-lots strategy score (strategyscore.py) with its heuristic uncertainty range (not a statistical interval) and model version; the list is ranked by it">Lots score</th><th>Financial evidence</th>' : ''}<th class="n">${dsl ? 'Acre score' : 'Score'}</th><th>Verdict</th><th class="n">Pwr</th><th class="n">Wtr</th><th class="n">Dev</th><th class="n">Trn</th><th class="n">Com</th><th class="n" title="mapped building footprints in a parcel-sized circle on the centroid (Overture), square feet">Built</th><th>Why</th>${opts.stage ? '<th>Stage</th>' : ''}</tr></thead><tbody>
  ${rows.map(r => `<tr class="click${r.stage ? ' inpipe' : ''}${r.new ? ' isnew' : ''}" data-c="${esc(r.county)}" data-a="${esc(r.apn)}">${opts.select ? `<td><input type="checkbox" class="rsel" data-c="${esc(r.county)}" data-a="${esc(r.apn)}" aria-label="Select ${esc(r.county)} ${esc(r.apn)}"></td>` : ''}<td class="n">${r.rank || ''}</td><td>${esc(r.county)}</td><td class="mono">${esc(r.apn)}${r.new ? ' <span class="pill new">new</span>' : ''}</td><td class="n">${fmt(r.acres)}${r.acres_discrepancy_pct >= 10 ? `<div class="small warn" title="district legal ${fmt(r.legal_acres, 1)} ac vs mapped polygon ${fmt(r.polygon_acres, 1)} ac">polygon ${fmt(r.polygon_acres)} (${fmt(r.acres_discrepancy_pct)}% apart)</div>` : ''}</td>${dsl ? `<td class="n"><b>${fmt(r.strategy_score, 1)}</b><div class="small mute">${fmt(r.strategy_band?.[0], 1)}–${fmt(r.strategy_band?.[1], 1)} · ${esc((r.strategy_version || '').split(' ')[0])}</div></td><td class="small">${esc(FIN_SHORT[r.strategy_financial] || r.strategy_financial || '—')}${r.strategy_gates_passed === false ? ' <span class="warn">blocked</span>' : ''}</td>` : ''}<td class="n">${dsl ? sc(r.readiness) : `<b>${sc(r.readiness)}</b>`}</td><td>${pill(r.verdict)}</td>
    ${['power', 'water', 'development', 'transportation', 'commercial'].map(k => `<td class="n">${sc(r.components?.[k]?.score)}</td>`).join('')}<td class="n small">${builtCell(r)}</td><td class="small">${esc((r.highlights || [])[0] || (r.reasons || [])[0] || '')}</td>${opts.stage ? `<td>${r.stage ? `<span class="pill stage">${esc(STAGE_LABEL[r.stage] || r.stage)}</span>${r.project ? `<div class="small mute">${esc(r.project)}</div>` : ''}` : ''}</td>` : ''}</tr>`).join('')}
  </tbody></table></div>`;
}
// The develop-and-sell-lots strategy score (strategyscore.py): the number the search ranks a
// strategy ask by and the memo prints, with its components, the lot products it tried, its
// deductions and every input marked measured / estimated / assumed / unknown. Kept apart from the
// Acre score above (readiness for the target use) and the industrial development score below.
const FIN_SHORT = {insufficient_evidence: 'insufficient — 25 imputed (not a finding)', supported: 'supported finding', heuristic: 'no pro forma — 25 placeholder (not a finding)'};
// acquisition acreage, mapped polygon, district legal and net developable, side by side and never substituted
function acreageBlock(a) {
  if (!a) return '';
  return `<p class="small"><b>Acreage:</b> acquisition ${fmt(a.acquisition_acres, 1)} ac <span class="mute">(${esc(a.acquisition_basis)})</span> · mapped polygon ${fmt(a.polygon_acres, 1)} ac${a.legal_acres != null ? ` · district legal ${fmt(a.legal_acres, 1)} ac` : ''}${a.material_discrepancy ? ` · <span class="warn">material discrepancy: ${fmt(a.discrepancy_pct)}% apart — a survey settles which acreage you are buying</span>` : ''}${a.net_developable_acres != null ? ` · net developable ${fmt(a.net_developable_acres)} ac <span class="tier est">estimated</span>` : ''}</p>`;
}
const STANDING = {measured: ['fact', 'Measured'], estimated: ['est', 'Estimated'], assumed: ['conf', 'Assumed'], unknown: ['pen', 'Unknown']};
function strategyCard(s) {
  const d = (s.strategy_scores || {}).develop_and_sell_lots; if (!d) return '';
  if (d.score == null) return `<section class="card" id="dslCard"><h2 style="margin:0 0 6px">Develop and sell lots</h2><p class="small mute">${esc(d.why_none || 'not scored')}</p></section>`;
  const L = d.lots || {}; const ix = d.index || {};
  const ev = Object.entries(d.components).flatMap(([k, c]) => (c.evidence || []).map(e => ({...e, k})));
  return `<section class="card" id="dslCard" aria-labelledby="dslH"><div class="row"><h2 id="dslH" style="margin:0">Develop and sell lots</h2><span class="right"></span>
    <b class="score" style="font-size:28px">${fmt(d.score, 1)}</b><span class="small mute">/100 · heuristic range ${fmt(d.band[0], 1)}–${fmt(d.band[1], 1)} · model ${esc(d.model_version)}</span></div>
    <p class="small mute">The land-developer strategy score, kept separate from the Acre readiness score and the industrial development score.${ix.score != null && !ix.agrees ? ' <b class="warn">The search list holds a different figure for this parcel; it was computed before this record changed.</b>' : ''}</p>
    ${d.gates_passed ? '' : `<p class="warn small">Blocked: ${esc(d.blocking.map(g => g.reason).join('; '))}</p>`}
    <div class="tbl"><table><thead><tr><th>Component</th><th class="n">Weight</th><th class="n">Value used</th><th class="n">Confidence</th><th>Drivers</th></tr></thead><tbody>
    ${Object.entries(d.components).map(([k, c]) => `<tr><td>${esc(k)}</td><td class="n">${fmt(c.weight * 100)}%</td><td class="n">${c.used == null ? '—' : fmt(c.used)}${c.imputed ? ' <span class="tier pen" title="a placeholder for missing evidence, not a finding">imputed placeholder — insufficient evidence</span>' : ''}</td><td class="n">${fmt(c.confidence, 2)}</td><td class="small">${esc((c.drivers || []).slice(0, 2).join('; '))}</td></tr>`).join('')}
    </tbody></table></div>
    ${acreageBlock(d.acreage)}
    ${L.financial_label ? `<p class="small"><b>Financial:</b> <span class="tier ${L.financial_status === 'supported' ? 'fact' : L.financial_status === 'insufficient_evidence' ? 'pen' : 'est'}">${esc(L.financial_label)}</span></p>` : ''}
    ${L.verdict ? `<h3>Lot test — ${esc(L.verdict)}</h3>${L.why ? `<p class="small">${esc(L.why)}</p>` : ''}<p class="small mute">Net developable ${fmt(L.net_acres)} of ${fmt(L.gross_acres)} mapped-polygon acres (estimated; not the acquisition acreage). Absorption ${esc(String(L.absorption_months_per_lot))} months a lot — ${esc(L.absorption_source || '')}. Supported only within ${esc(String(L.supported_sellout_months))} months.</p>
    <div class="tbl"><table><thead><tr><th>Product</th><th class="n">Lots</th><th class="n">Street ROW ac</th><th class="n">Sell-out, mo</th><th class="n">Required $/lot</th><th>Asking band</th><th>${L.supported ? 'Finding' : 'Indicative only (not a finding)'}</th></tr></thead><tbody>
    ${(L.products || []).map(p => p.lots != null ? `<tr><td>${fmt(p.lot_acres)} ac</td><td class="n">${fmt(p.lots)}</td><td class="n">${fmt(p.street_row_acres, 1)}</td><td class="n">~${fmt(p.sellout_months)} <span class="tier conf">assumed rate</span></td><td class="n">${money(p.required_price)}</td><td>${money(p.evidence_low)}–${money(p.evidence_high)}</td><td>${esc(p.verdict_label || p.verdict)}</td></tr>` : `<tr><td>${esc(p.product)}</td><td colspan="6" class="small mute">${esc(p.skipped || '')}</td></tr>`).join('')}
    </tbody></table></div>` : ''}
    ${(d.deductions || []).length ? `<h3>Deductions and caveats</h3><ul class="t small">${d.deductions.map(x => `<li><span class="mono">${esc(x.component)}</span> ${esc(x.text)}</li>`).join('')}</ul>` : ''}
    <details class="small"><summary>How the range is computed</summary><p class="mute">${esc(d.band_formula || '')}</p></details>
    <details><summary class="small"><b>Every input</b> — measured, estimated, assumed or unknown (${ev.filter(e => e.status === 'unknown').length} unknown)</summary><div class="tbl"><table><thead><tr><th>Input</th><th>Value</th><th>Standing</th><th>Source</th><th>Treatment</th></tr></thead><tbody>
    ${ev.map(e => `<tr><td>${esc(e.item)}</td><td class="small">${esc(e.value == null ? '—' : String(e.value).slice(0, 60))}</td><td><span class="tier ${(STANDING[e.status] || ['est'])[0]}">${esc((STANDING[e.status] || [0, e.status])[1])}</span></td><td class="small">${esc(e.source || '')}</td><td class="small">${esc(e.treatment || '')}</td></tr>`).join('')}
    </tbody></table></div></details></section>`;
}
// A strategy search's results: the score it ranked on, its range and model, the financial evidence status, the
// gates, and readiness as the second number — without the readiness component columns, which answer another question.
function strategyRows(rows, opts = {}) {
  return `<div class="tbl"><table><thead><tr>${opts.select ? '<th><span class="sr">Select</span></th>' : ''}<th class="n">#</th><th>County</th><th>Parcel</th><th class="n" title="Acquisition acreage: the district's legal acreage where recorded, else the mapped polygon">Acres</th><th class="n">Develop &amp; sell lots</th><th>Financial evidence</th><th>Gates</th><th class="n">Acre readiness</th>${opts.stage ? '<th>Stage</th>' : ''}</tr></thead><tbody>
  ${rows.map(r => `<tr class="click${r.stage ? ' inpipe' : ''}${r.new ? ' isnew' : ''}" data-c="${esc(r.county)}" data-a="${esc(r.apn)}">${opts.select ? `<td><input type="checkbox" class="rsel" data-c="${esc(r.county)}" data-a="${esc(r.apn)}" aria-label="Select ${esc(r.county)} ${esc(r.apn)}"></td>` : ''}<td class="n">${r.rank || ''}</td><td>${esc(r.county)}</td><td class="mono">${esc(r.apn)}${r.new ? ' <span class="pill new">new</span>' : ''}</td>
    <td class="n">${fmt(r.acres)}${r.acres_discrepancy_pct >= 10 ? `<div class="small warn" title="district legal ${fmt(r.legal_acres, 1)} ac vs mapped polygon ${fmt(r.polygon_acres, 1)} ac">mapped ${fmt(r.polygon_acres)} (${fmt(r.acres_discrepancy_pct)}% apart)</div>` : ''}</td>
    <td class="n"><b style="font-size:17px">${fmt(r.strategy_score, 1)}</b><div class="small mute">range ${fmt(r.strategy_band?.[0], 1)}–${fmt(r.strategy_band?.[1], 1)} · ${esc((r.strategy_version || '').split(' ')[0])}</div></td>
    <td class="small">${esc(FIN_SHORT[r.strategy_financial] || r.strategy_financial || '—')}</td>
    <td>${r.strategy_gates_passed === false ? '<span class="tier pen">blocked</span>' : '<span class="tier fact">passed</span>'}</td>
    <td class="n">${sc(r.readiness)}</td>${opts.stage ? `<td>${r.stage ? `<span class="pill stage">${esc(STAGE_LABEL[r.stage] || r.stage)}</span>` : ''}</td>` : ''}</tr>`).join('')}
  </tbody></table></div>`;
}
// what stands on the tract, for the results table: sq ft of mapped footprint in the parcel-sized circle, "none" when the pass measured zero, a dash when unstamped
function builtCell(r) { if (r.bldg_count === null || r.bldg_count === undefined) return '<span class="mute">—</span>'; if (!r.bldg_count) return 'none'; return `${fmt((r.bldg_footprint_m2 || 0) * 10.7639)} sq ft`; }
function bindRows(el) { el.querySelectorAll('tr.click').forEach(tr => tr.onclick = () => location.hash = siteHash(tr.dataset.c, tr.dataset.a)); }
let SCENARIO = null;                                   // the search-page scenario in force (profile overrides), or null
const areaOf = a => a ? (a.bbox ? {bbox: a.bbox} : {circle: a.circle}) : null;       // an area as the server takes it
// the search that a page shows, as the routes take it: its words, the map area it was asked inside, its what-if
const askOf = p => ({text: p.text, ...(p.area ? {area: areaOf(p.area)} : {}), ...(p.scenario ? {overrides: p.scenario} : {})});
let AREA = null;                                       // the map area the search is screened inside ({bbox|circle, label, for: the ask it was drawn for}), or null
async function searchView(q, overrides) {                // (an address that only sends the reader on is replaced: Back would only come to it again)
  if (!q) { location.replace('#/home'); return; }
  if (/\b(contiguous|assembl\w*|adjoining|combine)\b/i.test(q)) { location.replace('#/assemble/' + encodeURIComponent(q)); return; }
  if (looksLikePlace(q)) { location.replace('#/locate/' + encodeURIComponent(q)); return; }
  NAV++;                                               // drawn again (a scenario, an area cleared): what the page before still asks is not for this one
  $('#topQ').value = q; const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  if (overrides === undefined) SCENARIO = null; else SCENARIO = overrides;
  if (AREA && AREA.for !== q) AREA = null;             // an area belongs to the ask it was drawn for; a new ask starts statewide
  let areaBody = areaOf(AREA);
  const v = $('#view'); v.innerHTML = `<h1>Screening ${fmt(ME.index.parcels)} parcels…</h1><p class="mute">${esc(q)}</p>`;
  const reuse = !!(LAST && LAST.since && !SCENARIO && !AREA && LAST.profile && LAST.profile.text === q);   // a saved search just run from its page: show that run, with what entered and left since the last one
  const body_ = {text: q}; if (SCENARIO) body_.overrides = SCENARIO; if (areaBody) body_.area = areaBody;
  const f = reuse ? LAST : await api('/api/search', {body: body_, read: true}); LAST = f; TARGET = targetOf({...f.target, strategy: f.strategy});
  const since = reuse ? f.since : null; delete f.since;
  // the area of the result shown (a saved search's run brings its own) is the one its counts, its memo and its export are asked inside
  AREA = f.profile.area ? {...f.profile.area, for: q} : null; areaBody = areaOf(AREA);
  const recent = [q, ...store.get('recent', []).filter(x => x !== q)].slice(0, 6); store.set('recent', recent);
  const siteLinks = xs => xs.map(x => `<a class="ul" href="${siteHash(x.county, x.apn)}">${esc(x.county)} ${esc(x.apn)}</a>`).join(', ');
  const p = f.profile; const top = f.tier1[0];
  v.innerHTML = `
  <div class="row"><h1 style="margin:0">AI Search</h1><span class="mute small">${f.seconds == null ? '' : f.seconds + 's'}</span>
    <span class="right"></span><button id="saveSearch">Save search</button>${canEdit ? '<button id="listMemo">Shortlist memo</button>' : ''}<button id="addAll" class="pri">Add Tier 1 to a project</button>
    <select id="expFmt" aria-label="Export format"><option value="csv">CSV</option><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="xlsx">Excel</option></select><button id="exp">Export Tier 1</button><button id="expAll">Export all qualified</button><a href="#/map" class="chip">Show on map</a></div>
  <p style="margin:8px 0 4px"><b>${esc(q)}</b></p>
  <div>${p.understood.map(u => `<span class="chip static">${esc(u)}</span>`).join('')}${p.ignored.length ? `<span class="chip static bad">not read: ${esc(p.ignored.join(', '))}</span>` : ''}${p.area ? `<button class="chip" id="areaClear" title="Screen again without the map area">${esc(p.area.label)} ✕</button>` : ''}</div>
  <div class="funnel"><div class="step"><span class="up">${f.strategy ? 'Parcels analysed' : 'Texas parcels analysed'}</span><b>${fmt(f.analysed)}</b></div><div class="step"><span class="up">Meet the hard requirements</span><b>${fmt(f.matched)}</b></div><div class="step"><span class="up">${f.strategy ? `Ranked by the ${esc(f.strategy_label)}` : `Qualified (readiness ≥ ${p.min_readiness || 55}, no NO-GO)`}</span><b>${fmt(f.qualified)}</b></div><div class="step hi"><span class="up">Tier 1</span><b>${f.tier1.length}</b></div></div>
  ${f.note ? `<p class="small warn">${esc(f.note)}</p>` : ''}
  <details class="card" id="whereCard" style="margin:10px 0"><summary><b>Where they are</b> <span class="small mute">— the parcels that meet the hard requirements, county by county</span></summary><div id="whereOut"><p class="mute small">Counting…</p></div></details>
  <details class="card" id="whyCard" style="margin:10px 0"><summary><b>Why not this parcel?</b> <span class="small mute">— a broker names a tract; the screen says which requirement it fails</span></summary>
    <form class="row small" id="whyForm" style="margin-top:8px" aria-label="Ask about a parcel">
      <label>County <input id="whyCounty" list="whyCounties" placeholder="Bastrop" style="width:150px" required></label>
      <label>Account <input id="whyApn" placeholder="R71307" style="width:190px" required></label>
      <button class="sm pri" type="submit">Ask</button></form>
    <datalist id="whyCounties"></datalist><div id="whyOut"></div></details>
  <details class="card" id="edgeCard" style="margin:10px 0"><summary><b>The edge of the ask</b> <span class="small mute">— the parcels that meet everything but one requirement, and by how much they miss</span></summary><div id="edgeOut"><p class="mute small">Open to count them.</p></div></details>
  ${since ? `<p class="small" id="sinceLine"><b>${esc(since.name)}</b> run now${since.read_anew ? `. Its sentence is read differently than at its last run (${esc(since.read_anew)}), so the two are not compared; the next run says what entered and left` : since.first ? ' — its first run, so nothing is new yet; the next run says what entered and left' : `. Since the last run (${when(since.last_run)}): <b>${since.entered.length}</b> entered Tier 1${since.entered.length ? ' — ' + siteLinks(since.entered) : ''}; <b>${since.left.length}</b> left${since.left.length ? ' — ' + siteLinks(since.left) : ''}. New rows are marked.`}</p>` : ''}
  <details id="scenarioBox" class="card" style="margin:10px 0"${SCENARIO ? ' open' : ''}><summary><b>Scenario</b> <span class="small mute">— change the ask and see what moves: the load, the water, the acres, the miles; the parcels do not change, the question does</span></summary>
    <form id="scForm" class="row" style="margin-top:8px" aria-label="Scenario">${[['load_mw', 'MW'], ['water_afy', 'AF/yr'], ['acres_min', 'Acres min'], ['acres_max', 'Acres max'], ['transmission_max_mi', 'Transmission mi'], ['transmission_min_kv', 'kV'], ['exit_max_mi', 'Exit mi'], ['interstate_max_mi', 'Interstate mi'], ['flood_max_pct', 'Flood %'], ['floodway_max_pct', 'Floodway %'], ['min_readiness', 'Readiness ≥']].map(([k, l]) => `<label class="small">${l} <input class="sc" data-k="${k}" type="number" step="any" value="${(SCENARIO && SCENARIO[k] != null) ? SCENARIO[k] : (p[k] ?? '')}" style="width:74px"></label>`).join('')}
      <button class="pri sm" type="submit">Compare</button><button class="sm" type="button" id="scApply">Apply</button>${SCENARIO ? '<button class="sm" type="button" id="scClear">Back to the ask</button>' : ''}</form><div id="scOut"></div></details>
  ${f.strategy && !top ? '<p class="warn">Nothing qualified. Loosen the acreage or the score floor, or drop a requirement the chips show was read too strictly.</p>' : ''}
  ${top && f.strategy ? `<p class="small mute">${fmt(f.qualified)} parcel${f.qualified === 1 ? '' : 's'} met every requirement and passed the strategy's eligibility gates, ranked by the ${esc(f.strategy_label)} (model ${esc((f.strategy_versions || []).join(', '))}). These are screening results: a financial value of 25 is imputed for insufficient evidence, and lot-test results are indicative.</p>` : ''}
  ${f.strategy ? '' : top ? `<p class="small mute">Tier 1 is ${f.tier1.length} of ${fmt(f.analysed)} Texas parcels analysed (the top ${pct(100 * f.tier1.length / f.analysed)}) and ${f.tier1.length} of the ${fmt(f.qualified)} that qualified. Target: ${esc(USE_LABEL[f.target.use] || f.target.use)}, ${fmt(f.target.load_mw)} MW, ${fmt(f.target.water_afy)} acre-ft/yr, ${fmt(f.target.acres[0])}–${fmt(f.target.acres[1])} acres.</p>` : '<p class="warn">Nothing qualified. Loosen a distance or the acreage, or drop a requirement the chips show was read too strictly.</p>'}
  <h2 class="row">Tier 1${f.in_pipeline ? `<label class="small right" style="font-weight:400"><input type="checkbox" id="hidePipe"> hide the ${f.in_pipeline} already in a pipeline</label>` : ''}</h2>${rowsTable(f.tier1, {stage: !!f.in_pipeline, select: canEdit, strategy: !!f.strategy})}
  ${f.qualified > f.tier1.length ? `<h2>Qualified, next ${Math.min(75, f.qualified_rows.length - f.tier1.length)}</h2>${rowsTable(f.qualified_rows.filter(r => !f.tier1.some(t => t.apn === r.apn && t.county === r.county)).slice(0, 75), {stage: !!f.in_pipeline, select: canEdit})}` : ''}`;
  bindRows(v); if ($('#hidePipe')) $('#hidePipe').onchange = () => v.querySelectorAll('tr.inpipe').forEach(tr => { tr.hidden = $('#hidePipe').checked; });
  if (canEdit) {
    // tick results across both tables: the ticked go to a project of the reader's choice, or out as a file; nothing else on the page changes
    const bar = document.createElement('div'); bar.id = 'selBar'; bar.className = 'card row'; bar.hidden = true; bar.setAttribute('aria-live', 'polite');
    bar.style.cssText = 'position:sticky;bottom:8px;margin-top:10px;gap:8px;flex-wrap:wrap;align-items:center';
    bar.innerHTML = `<b id="selN">0 selected</b><button class="pri sm" id="selAdd">Add to a project</button><button class="sm" id="selExp">Export selected</button><button class="sm" id="selClear">Clear</button>`;
    v.appendChild(bar);
    const byKey = {}; [...f.tier1, ...(f.qualified_rows || [])].forEach(r => { const k = r.county + '|' + r.apn; if (!byKey[k]) byKey[k] = r; });
    const picked = () => [...v.querySelectorAll('.rsel:checked')].map(i => byKey[i.dataset.c + '|' + i.dataset.a]).filter(Boolean);
    const refresh = () => { const n = picked().length; bar.hidden = !n; $('#selN').textContent = `${n} selected`; };
    v.querySelectorAll('.rsel').forEach(i => { i.onclick = e => e.stopPropagation(); i.onchange = refresh; });
    $('#selClear').onclick = () => { v.querySelectorAll('.rsel:checked').forEach(i => { i.checked = false; }); refresh(); };
    $('#selAdd').onclick = () => { const rows = picked(); if (!rows.length) return;
      pickProject(async pid => { const r = await api(`/api/projects/${pid}/sites`, {body: {sites: rows.map(x => ({county: x.county, apn: x.apn, tier: f.tier1.includes(x) ? 1 : null, how: 'search'}))}}); toast(`${r.added} added, ${r.skipped} already there`); }, f); };
    $('#selExp').onclick = () => { const rows = picked(); if (rows.length) download('/api/export', {format: $('#expFmt').value, rows}, 'acre-selected'); };
  }
  const scRead = () => { const o = {}; document.querySelectorAll('#scForm .sc').forEach(i => { const base = p[i.dataset.k]; const val = i.value === '' ? null : +i.value; if (val !== (base ?? null)) o[i.dataset.k] = val; }); return o; };
  $('#scForm').onsubmit = async e => { e.preventDefault(); const ov = scRead(), out = $('#scOut'), own = turnOf(out); if (!Object.keys(ov).length) { out.innerHTML = '<p class="small mute">Nothing changed yet — move a number.</p>'; return; }
    out.innerHTML = '<p class="small mute">Re-running the funnel…</p>';
    try { const r = await api('/api/search/scenarios', {body: {text: q, base: SCENARIO || undefined, variants: [{overrides: ov}], ...(areaBody ? {area: areaBody} : {})}, read: true}); if (own()) renderScenario(out, r); } catch (err) { if (own()) out.innerHTML = `<p class="small warn">${esc(err.message)}</p>`; } };
  $('#scApply').onclick = () => { const ov = {...(SCENARIO || {}), ...scRead()}; again(() => searchView(q, Object.keys(ov).length ? ov : null)); };
  if ($('#scClear')) $('#scClear').onclick = () => again(() => searchView(q, null));
  // where to look: one group-by over the same screen, opened on demand so a search that is never asked costs nothing
  $('#whereCard').addEventListener('toggle', async () => { const box = $('#whereCard'); if (!box.open || box.dataset.done) return; box.dataset.done = '1';
    try { const body = {text: q}; if (SCENARIO) body.overrides = SCENARIO; if (areaBody) body.area = areaBody;
      const w = await api('/api/search/counties', {body, read: true});
      const pick = c => `#/search/${encodeURIComponent(q + ' in ' + c + ' County')}`;
      $('#whereOut').innerHTML = w.counties.length
        ? `<p class="small">${fmt(w.matched)} parcels meet the hard requirements, in <b>${w.counties_all}</b> counties${w.rest ? `; the ${w.counties.length} below hold ${fmt(w.matched - w.rest)} of them` : ''}. <span class="mute">${esc(w.note)}</span></p>
           <p class="small"><label><input type="checkbox" id="whereOwn"> Only counties whose lot rules were read from their own order</label> <span class="mute">${w.rules_own} of the ${w.counties.length} listed. A county at the state floor still scores; its minimums are the statewide ones and any lot yield from them is an upper bound.</span></p>
           <div class="tbl"><table><caption class="sr">Counties holding the parcels that meet the hard requirements</caption><thead><tr>${canEdit ? '<th><span class="sr">Compare</span></th>' : ''}<th>County</th><th class="n">Parcels</th><th class="n">Median acres</th><th class="n">Largest</th><th class="n">Median miles to HV</th><th>Rules</th><th><span class="sr">Search</span></th></tr></thead><tbody>`
          + w.counties.map(c => `<tr>${canEdit ? `<td><input type="checkbox" class="csel" value="${esc(c.county)}" aria-label="Compare ${esc(c.county)} County"></td>` : ''}<td>${esc(c.county)}</td><td class="n">${fmt(c.matched)}</td><td class="n">${fmt(c.acres_median, 1)}</td><td class="n">${fmt(c.acres_max, 1)}</td><td class="n">${c.transmission_median_mi == null ? '—' : fmt(c.transmission_median_mi, 1)}</td>`
              + `<td>${rulesChip(c.rules)}</td><td>${w.asked_counties.length ? '' : `<a class="chip" href="${pick(c.county)}">Only ${esc(c.county)}</a>`}</td></tr>`).join('')
          + '</tbody></table></div>'
          + (canEdit ? '<div class="row small" style="margin-top:8px"><button class="sm" id="cmpGo" disabled>Compare the ticked counties</button><span class="mute" id="cmpN">Tick two to four counties to put them side by side on one page.</span></div>' : '')
        : '<p class="mute small">No parcel meets the hard requirements anywhere in the state, so there is no county to name.</p>';
      // two to four counties, side by side, under the same share link as every other memo
      const ticked = () => [...document.querySelectorAll('#whereOut .csel:checked')].map(i => i.value);
      const cmpRefresh = () => { const t = ticked(); const b = $('#cmpGo'); if (!b) return;
        b.disabled = t.length < 2 || t.length > 4; $('#cmpN').textContent = t.length < 2 ? 'Tick two to four counties to put them side by side on one page.'
          : t.length > 4 ? 'Four at most: more than that is a table nobody reads.' : `${t.join(', ')} — one page, one row per fact.`; };
      document.querySelectorAll('#whereOut .csel').forEach(i => { i.onchange = cmpRefresh; });
      if ($('#whereOwn')) $('#whereOwn').onchange = () => { const on = $('#whereOwn').checked;
        w.counties.forEach((c, i) => { const tr = document.querySelectorAll('#whereOut tbody tr')[i]; if (tr) tr.hidden = on && c.rules !== 'own'; }); };
      if ($('#cmpGo')) $('#cmpGo').onclick = press(async (own, b) => { const t = ticked(); if (t.length < 2 || t.length > 4) return; b.textContent = 'Writing…';
        try { const r = await api('/api/reports/counties', {body: {counties: t, ...body}});
          toast(`${t.length} counties compared in ${r.seconds}s`); window.open(r.url, '_blank'); }
        finally { b.textContent = 'Compare the ticked counties'; } }); }
    catch (e) { box.dataset.done = ''; $('#whereOut').innerHTML = `<p class="bad small">${esc(e.message || e)}</p>`; } });         // (opened again, it is asked again)
  // why not this parcel: the same hard requirements, asked about one account
  $('#whyForm').onsubmit = async e => { e.preventDefault(); const out = $('#whyOut'), own = turnOf(out);
    out.innerHTML = '<p class="mute small">Asking the index…</p>';
    try { const b = {text: q, county: $('#whyCounty').value.trim().replace(/\s+County$/i, ''), apn: $('#whyApn').value.trim()};
      if (SCENARIO) b.overrides = SCENARIO; if (areaBody) b.area = areaBody;
      const w = await api('/api/search/explain', {body: b, read: true}); if (!own()) return;
      if (!w.found) { out.innerHTML = `<p class="warn small">${esc(w.note)}</p>`; return; }
      const site = `#/site/${encodeURIComponent(w.county)}/${encodeURIComponent(w.apn)}`;
      out.innerHTML = `<p class="small"><b>${esc(w.county)} County ${esc(w.apn)}</b>${w.acres != null ? ` — ${fmt(w.acres, 1)} acres` : ''} · <b class="${w.meets_all ? 'ok' : 'bad'}">${w.met} of ${w.requirements}</b> hard requirements met · <a class="ul" href="${site}">Site Intelligence →</a></p>
        <div class="tbl"><table><caption class="sr">Every hard requirement of the ask, against this parcel</caption><thead><tr><th><span class="sr">Met</span></th><th>The ask requires</th><th class="n">This parcel</th></tr></thead><tbody>`
        + w.terms.map(t => `<tr><td>${t.met ? '<span class="ok">met</span>' : '<span class="bad">not met</span>'}</td><td>${esc(t.requirement)}</td><td class="n">${t.value == null ? '<span class="mute">—</span>' : esc(String(t.value))}</td></tr>`).join('')
        + `</tbody></table></div><p class="small mute">${esc(w.note)}</p>`; }
    catch (err) { if (own()) out.innerHTML = `<p class="bad small">${esc(err.message || err)}</p>`; } };
  api('/api/coverage', {quiet: true}).then(cv => { const dl = $('#whyCounties'); if (dl) dl.innerHTML = cv.counties.map(c => `<option value="${esc(c.county)}">`).join(''); }).catch(() => {});
  // the edge of the ask: asked once, when the card is opened — it reads every requirement of every
  // parcel rather than screening on them, so it is not work to do before anyone has asked for it
  if ($('#edgeCard')) $('#edgeCard').ontoggle = async e => { const card = e.target, out = $('#edgeOut');
    if (!card.open || card.dataset.done) return; card.dataset.done = '1';
    out.innerHTML = '<p class="mute small">Reading every requirement against every parcel…</p>';
    try { const b = {text: q}; if (SCENARIO) b.overrides = SCENARIO; if (areaBody) b.area = areaBody;
      const r = await api('/api/search/edge', {body: b, read: true});
      if (!r.terms.length) { out.innerHTML = `<p class="small mute">${esc(r.note)}</p>`; return; }
      out.innerHTML = `<p class="small"><b>${fmt(r.one_short)}</b> parcels meet every hard requirement but one, <b class="${r.near ? 'ok' : 'mute'}">${fmt(r.near)}</b> of them within ${r.within_pct}% of the figure the ask named <span class="mute">· ${r.seconds}s</span></p>
        <div class="tbl"><table><caption class="sr">Each hard requirement with the parcels that fail only it</caption><thead><tr><th>The one requirement missed</th><th class="n">Parcels</th><th class="n">Within ${r.within_pct}%</th><th class="n">Median miss</th><th>The nearest</th></tr></thead><tbody>`
        + r.terms.map(t => `<tr><td>${esc(t.requirement)}</td><td class="n">${fmt(t.n)}</td><td class="n">${t.near == null ? '<span class="mute" title="This requirement has no distance in it — a parcel fails it by no measurable amount">—</span>' : (t.near ? `<b class="ok">${fmt(t.near)}</b>` : '0')}</td>`
            + `<td class="n">${t.short_by_median == null ? '<span class="mute">—</span>' : esc(fmt(t.short_by_median, 2) + ' ' + t.unit)}</td>`
            + `<td class="small">${t.parcels.slice(0, 3).map(x => `<a class="ul" href="#/site/${encodeURIComponent(x.county)}/${encodeURIComponent(x.apn)}">${esc(x.county)} ${esc(x.apn)}</a>${x.short_by == null ? '' : ` <span class="mute">(${esc(fmt(x.short_by, 2))} ${esc(t.unit)} short)</span>`}`).join('<br>')}</td></tr>`).join('')
        + `</tbody></table></div><p class="small mute">${esc(r.note)}</p>`; }
    catch (err) { card.dataset.done = ''; out.innerHTML = `<p class="bad small">${esc(err.message || err)}</p>`; } };
  if ($('#areaClear')) $('#areaClear').onclick = () => { AREA = null; again(() => searchView(q, SCENARIO)); };
  $('#saveSearch').onclick = () => saveSearchDialog(q, f);
  // the shortlist on one page for whoever asked: a share link, a PDF and a markdown twin, like every other memo
  if ($('#listMemo')) $('#listMemo').onclick = press(async (own, b) => { b.textContent = 'Writing…';
    try { const body = {text: q}; if (SCENARIO) body.overrides = SCENARIO; if (areaBody) body.area = areaBody;
      const r = await api('/api/reports/search', {body}); toast(`Shortlist memo ready in ${r.seconds}s — ${r.sites} sites, ${r.likely_go} likely go`); window.open(r.url, '_blank'); }
    finally { b.textContent = 'Shortlist memo'; } });
  $('#addAll').onclick = () => pickProject(async pid => { const r = await api(`/api/projects/${pid}/sites`, {body: {sites: f.tier1.map(x => ({county: x.county, apn: x.apn, tier: 1, how: 'search'}))}}); toast(`${r.added} added, ${r.skipped} already there`); }, f);
  $('#exp').onclick = () => download('/api/export', {format: $('#expFmt').value, rows: f.tier1}, 'acre-search');
  $('#expAll').onclick = () => download('/api/export', {format: $('#expFmt').value, text: q, all: true, ...(areaBody ? {area: areaBody} : {}), ...(SCENARIO ? {overrides: SCENARIO} : {})}, 'acre-search');
}
function saveSearchDialog(q, f) {
  openDrawer(`<h2 style="margin-top:0">Save this search</h2><label class="small mute">Name</label><input id="ssName" style="width:100%" value="${esc(q.slice(0, 60))}"><label class="small mute" style="display:block;margin-top:10px">Project (optional)</label><select id="ssProj" style="width:100%"><option value="">—</option></select>
    ${f.profile && f.profile.area ? `<p class="small mute" style="margin:10px 0 0">Saved with the area: <b>${esc(f.profile.area.label)}</b> — every re-run screens inside it.</p>` : ''}${f.profile && f.profile.scenario ? '<p class="small mute" style="margin:10px 0 0">The scenario is not saved with it: the search is kept as you asked it, and its first run says what it finds that way.</p>' : ''}<label class="row" style="margin-top:10px"><input type="checkbox" id="ssMon" checked> Monitor: re-run on a schedule and alert me when Tier 1 changes</label><div style="margin-top:14px"><button class="pri" id="ssGo">Save</button></div>`);
  const sel = $('#ssProj'); api('/api/projects').then(pl => { sel.innerHTML += pl.projects.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join(''); });
  $('#ssGo').onclick = press(async own => {
    const a_ = f.profile && f.profile.area;
    await api('/api/searches', {body: {text: q, name: $('#ssName').value, project_id: $('#ssProj').value ? +$('#ssProj').value : null, monitor: $('#ssMon').checked,
      area: areaOf(a_),
      ...(f.profile && f.profile.scenario ? {} : {counts: {analysed: f.analysed, matched: f.matched, qualified: f.qualified, tier1: f.tier1.length}, keys: f.tier1.map(r => `${r.county}|${r.apn}`)})}});
    toast('Saved'); own.shut();
  });
}
// into which project: `add` puts the tracts in and says so, and `after` is what is drawn then
function pickProject(add, f, after = own => own.shut()) {
  openDrawer(`<h2 style="margin-top:0">Which project?</h2><div id="pp"><p class="mute">Loading…</p></div><h3>Or a new one</h3><input id="npName" placeholder="Project name" style="width:100%"><div style="margin-top:8px"><button class="pri" id="npGo">Create and add</button></div>`);
  const pp = $('#pp'); api('/api/projects').then(pl => { pp.innerHTML = pl.projects.length ? pl.projects.map(p => `<button style="display:block;width:100%;text-align:left;margin-bottom:6px" data-id="${p.id}"><b>${esc(p.name)}</b> <span class="mute small">· ${p.sites} sites · ${esc(USE_LABEL[p.use] || p.use || '')}</span></button>`).join('') : '<p class="mute small">No projects yet.</p>';
    pp.querySelectorAll('button').forEach(b => b.onclick = press(async own => { await add(+b.dataset.id); after(own); })); })
    .catch(e => { pp.innerHTML = `<p class="small warn">${esc(e.message)}</p>`; });
  const made = {};                                                     // by name: where the tracts did not get in, the next press adds them to the same project and makes no second
  $('#npGo').onclick = press(async own => { const n = $('#npName').value.trim(); if (!n) return;
    made[n] = made[n] || (await api('/api/projects', {body: {name: n, criteria_text: f?.profile?.text || ''}})).id; await add(made[n]); after(own); });
}

/* ----------------------------------------------------------------- map --- */
async function mapView() {
  const v = $('#view');
  v.innerHTML = `<div class="row" style="margin-bottom:8px"><h1 style="margin:0">Map</h1><span class="mute small">${LAST ? esc(LAST.profile.text) : 'Run a search to plot its Tier 1 and qualified sites; project sites plot from the pipeline.'}</span>
    ${ME.index.tiles && ME.index.tiles.parcels ? `<label class="small" style="margin-left:auto"><input type="checkbox" id="mapParcels" checked> Every parcel of an acre or more (zoom in)</label>` : ''}
    <select id="mapProj" aria-label="Project sites to plot" ${ME.index.tiles && ME.index.tiles.parcels ? '' : 'class="right"'}><option value="">Project sites: none</option></select>
    <button id="mapSearch" title="Run the last search again, screened to the box you are looking at">Search this view</button></div>
    ${LAST && LAST.profile && LAST.profile.text ? `<div class="row small" style="margin-bottom:6px"><label><input type="checkbox" id="mapAsk"> Paint the ask by county</label>
      <label for="mapAskM" class="sr">What the shading shows</label><select id="mapAskM" disabled><option value="matched">Parcels meeting the ask</option><option value="per_1k">Per 1,000 parcels the county has</option></select>
      <span class="mute">${esc(LAST.profile.text)}</span></div>` : ''}<div id="map"></div><div id="mapLegend" hidden></div>
    <section id="mapText" aria-labelledby="mapTextH"><div class="row" style="margin-top:12px"><h2 id="mapTextH" style="margin:0">What the map shows</h2>
      <label class="small" for="mapGoto" style="margin-left:auto">Go to county</label><select id="mapGoto"><option value="">—</option></select></div>
      <p id="mapWhere" class="small mute" aria-live="polite">The map is loading.</p><div id="mapAskText"></div><div id="mapSites"></div><div id="mapInView"></div></section>`;
  // PMTiles: one file of every 1+ acre parcel (build_tiles.py), fetched by byte range from /tiles — no tile server
  if (window.pmtiles && !window.__pmtilesArmed) { maplibregl.addProtocol('pmtiles', new pmtiles.Protocol().tile); window.__pmtilesArmed = true; }
  const BASEMAP = {version: 8, glyphs: new URL('/vendor/glyphs/', location.href).href + '{fontstack}/{range}.pbf',
    sources: {carto: BASE_SRC},
    layers: [{id: 'bg', type: 'background', paint: {'background-color': '#EFF2F0'}}, {id: 'carto', type: 'raster', source: 'carto'}]};
  MAP = new maplibregl.Map({container: 'map', style: BASEMAP, center: [-98.9, 31.2], zoom: 5.4});
  MAP.addControl(new maplibregl.NavigationControl(), 'top-right'); MAP.addControl(new maplibregl.ScaleControl({unit: 'imperial'}), 'bottom-right');
  const fc = rows => ({type: 'FeatureCollection', features: rows.filter(r => r.lon != null).map(r => ({type: 'Feature', geometry: {type: 'Point', coordinates: [r.lon, r.lat]},
    properties: {county: r.county, apn: r.apn, acres: r.acres, readiness: r.readiness, verdict: r.verdict, tier1: !!r.rank, stage: r.stage || '',
      rank: r.rank || 0, dsl: r.strategy_score ?? null, dsl_txt: r.strategy_score != null ? fmt(r.strategy_score, 1) : '', fin: r.strategy_financial || '', ver: (r.strategy_version || '').split(' ')[0]}}))});
  // A strategy search paints its pins by the strategy score it ranked on (the same versioned number as the list,
  // the site page and the memo), not by the readiness verdict, which is a different score for a different question.
  const STRAT = !!(LAST && LAST.strategy);
  const color = STRAT ? ['interpolate', ['linear'], ['coalesce', ['get', 'dsl'], 0], 50, '#8fb3a3', 58, '#2f7a6a', 62, '#1f5560']
    : ['match', ['get', 'verdict'], 'LIKELY GO', '#1f7a4d', 'LIKELY NO-GO', '#b3261e', '#b7791f'];
  // style.load fires once the style JSON and its sources exist, before any tile arrives: a basemap that cannot reach its tiles costs the backdrop, not the sites
  let armed = false; const arm = () => { if (armed || !MAP) return; armed = true;
    fetch('/tx/counties.geojson').then(r => r.json()).then(g => { CG = g; MAP.addSource('counties', {type: 'geojson', data: g}); MAP.addLayer({id: 'county-line', type: 'line', source: 'counties', paint: {'line-color': '#7a8791', 'line-width': 0.6, 'line-opacity': 0.6}}, MAP.getLayer('sites') ? 'sites' : undefined);
      // the county picker: the keyboard's way of moving the map
      const names = g.features.map(f => f.properties.name).sort(); const sel = $('#mapGoto'); if (!sel) return;
      sel.innerHTML += names.map(n => `<option>${esc(n)}</option>`).join('');
      sel.onchange = () => { const f = g.features.find(x => x.properties.name === sel.value); if (!f || !MAP) return; const b = new maplibregl.LngLatBounds();
        const rings = f.geometry.type === 'Polygon' ? [f.geometry.coordinates[0]] : f.geometry.coordinates.map(p => p[0]); rings.forEach(r => r.forEach(c => b.extend(c))); MAP.fitBounds(b, {padding: 20}); }; }).catch(() => {});
    if (window.pmtiles && ME.index.tiles && ME.index.tiles.parcels) {
      MAP.addSource('parcels', {type: 'vector', url: 'pmtiles://' + new URL('/tiles/parcels.pmtiles', location.href).href});
      // acreage bands: the same four the submarket study uses
      MAP.addLayer({id: 'parcels', type: 'circle', source: 'parcels', 'source-layer': 'parcels', minzoom: 7,
        paint: {'circle-radius': ['interpolate', ['linear'], ['zoom'], 7, 1.2, 11, 3, 14, 6],
                'circle-color': ['step', ['coalesce', ['get', 'ac'], 0], '#c9d4cf', 10, '#8fb3a3', 50, '#4d8c72', 200, '#1f5560'],
                'circle-opacity': ['interpolate', ['linear'], ['zoom'], 7, 0.35, 12, 0.8], 'circle-stroke-width': 0}});
      MAP.on('click', 'parcels', e => { const p = e.features[0].properties; const site = `#/site/${encodeURIComponent(p.co)}/${encodeURIComponent(p.apn)}`;
        const bits = [`${fmt(p.ac)} ac`, p.city ? 'in ' + esc(p.city) : p.etj ? esc(p.etj) + ' ETJ' : 'unincorporated', p.hv != null ? `${p.kv || '?'} kV line ${fmt(p.hv)} mi` : null,
          p.ex != null ? `exit ${fmt(p.ex)} mi` : null, p.fl ? `${Math.round(p.fl)}% floodplain` : null, p.ten != null ? `held ${Math.floor(p.ten)}+ yr` : null, p.sa === 'open-space' ? 'open-space appraisal' : null].filter(Boolean);
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>${esc(p.co)} ${esc(p.apn)}</b><br>${bits.join(' · ')}<br><a href="${site}">Site Intelligence →</a>`).addTo(MAP); });
      MAP.on('mouseenter', 'parcels', () => MAP.getCanvas().style.cursor = 'pointer'); MAP.on('mouseleave', 'parcels', () => MAP.getCanvas().style.cursor = '');
      const cb = $('#mapParcels'); if (cb) cb.onchange = () => MAP.setLayoutProperty('parcels', 'visibility', cb.checked ? 'visible' : 'none');
    }
    const rows = LAST ? [...LAST.qualified_rows.filter(r => !LAST.tier1.some(t => t.apn === r.apn && t.county === r.county)), ...LAST.tier1] : [];
    MAP.addSource('sites', {type: 'geojson', data: fc(rows)}); listSites(rows, []);
    MAP.addLayer({id: 'sites', type: 'circle', source: 'sites', paint: {'circle-radius': ['case', ['get', 'tier1'], 7, 4], 'circle-color': color, 'circle-opacity': ['case', ['get', 'tier1'], 0.95, 0.5], 'circle-stroke-width': ['case', ['get', 'tier1'], 1.5, 0], 'circle-stroke-color': '#fff'}});
    if (STRAT) MAP.addLayer({id: 'sites-label', type: 'symbol', source: 'sites', layout: {'text-field': ['concat', '#', ['to-string', ['get', 'rank']], '  ', ['get', 'dsl_txt']], 'text-font': ['Open Sans Bold'], 'text-size': 13, 'text-offset': [0, -1.4], 'text-allow-overlap': false},
      paint: {'text-color': '#123c44', 'text-halo-color': '#ffffff', 'text-halo-width': 1.6}});
    MAP.addSource('psites', {type: 'geojson', data: fc([])});
    MAP.addLayer({id: 'psites', type: 'circle', source: 'psites', paint: {'circle-radius': 8, 'circle-color': '#1f5560', 'circle-stroke-width': 2, 'circle-stroke-color': '#fff'}});
    if (rows.length) { const b = new maplibregl.LngLatBounds(); rows.forEach(r => r.lon != null && b.extend([r.lon, r.lat])); MAP.fitBounds(b, {padding: 40, maxZoom: 10}); }
    for (const layer of ['sites', 'psites']) {
      MAP.on('click', layer, e => { const p = e.features[0].properties; new maplibregl.Popup().setLngLat(e.lngLat).setHTML(STRAT && p.dsl_txt
          ? `<b>${esc(p.county)} ${esc(p.apn)}</b><br>${fmt(p.acres)} acquisition acres<br>Develop &amp; sell lots <b>${esc(p.dsl_txt)}</b> <span class="mute">(${esc(p.ver)})</span><br><span class="small">${esc(FIN_SHORT[p.fin] || p.fin)}</span><br><a href="${siteHash(p.county, p.apn)}">Open site →</a>`
          : `<b>${esc(p.county)} ${esc(p.apn)}</b><br>${fmt(p.acres)} ac · readiness ${sc(p.readiness)} · ${esc(p.verdict)}${p.stage ? ' · ' + esc(STAGE_LABEL[p.stage] || p.stage) : ''}<br><a href="${siteHash(p.county, p.apn)}">Open site →</a>`).addTo(MAP); });
      MAP.on('mouseenter', layer, () => MAP.getCanvas().style.cursor = 'pointer'); MAP.on('mouseleave', layer, () => MAP.getCanvas().style.cursor = '');
    }
  };
  // the ask painted county by county: the same group-by the results page tables, on the map that already
  // holds the county lines. The classes are fixed, so two asks are comparable; a count is not a rate, and
  // the measure that is a rate is offered beside it. A county with none is its own neutral class, not the
  // pale end of the ramp, because nought here is a counted nought and not a gap in the data.
  const ASK_BREAKS = {matched: [10, 50, 200, 1000], per_1k: [1, 5, 15, 40]};
  const ASK_COLOURS = ['#c7e9b4', '#7fcdbb', '#41b6c4', '#2c7fb8', '#253494'];
  const ASK_NONE = '#e3e6e4';
  const askFmt = (m, x) => m === 'per_1k' ? fmt(x, x < 10 ? 1 : 0) : fmt(x);
  const askBands = m => { const b = ASK_BREAKS[m];
    return [`under ${askFmt(m, b[0])}`, `${askFmt(m, b[0])} to ${askFmt(m, b[1])}`, `${askFmt(m, b[1])} to ${askFmt(m, b[2])}`, `${askFmt(m, b[2])} to ${askFmt(m, b[3])}`, `${askFmt(m, b[3])} and over`]; };
  const askPaint = m => ['case', ['<=', ['coalesce', ['get', m], 0], 0], ASK_NONE,
    ['step', ['get', m], ASK_COLOURS[0], ASK_BREAKS[m][0], ASK_COLOURS[1], ASK_BREAKS[m][1], ASK_COLOURS[2], ASK_BREAKS[m][2], ASK_COLOURS[3], ASK_BREAKS[m][3], ASK_COLOURS[4]]];
  let CG = null, ASKC = null, askClickArmed = false;
  const drawAsk = async () => {
    const cb = $('#mapAsk'), sel = $('#mapAskM'), leg = $('#mapLegend'), txt = $('#mapAskText');
    if (!cb || !MAP || !MAP.getSource('counties')) return;
    if (!cb.checked) {
      if (MAP.getLayer('county-fill')) MAP.removeLayer('county-fill');
      sel.disabled = true; leg.hidden = true; leg.innerHTML = ''; txt.innerHTML = ''; return;
    }
    sel.disabled = false; leg.hidden = false;
    if (!ASKC) {
      leg.innerHTML = '<p class="small mute">Counting the ask county by county…</p>';
      try { ASKC = await api('/api/search/counties', {body: askOf(LAST.profile), read: true}); }
      catch (e) { leg.innerHTML = `<p class="bad small">${esc(e.message || e)}</p>`; cb.checked = false; sel.disabled = true; return; }
      if (CG) { const by = {}; ASKC.counties.forEach(c => { by[c.county] = c; });
        MAP.getSource('counties').setData({type: 'FeatureCollection', features: CG.features.map(f => ({...f,
          properties: {...f.properties, matched: (by[f.properties.name] || {}).matched || 0, per_1k: (by[f.properties.name] || {}).per_1k || 0}}))}); }
    }
    const m = sel.value;
    if (!MAP.getLayer('county-fill')) MAP.addLayer({id: 'county-fill', type: 'fill', source: 'counties', paint: {'fill-color': askPaint(m), 'fill-opacity': 0.55}}, MAP.getLayer('county-line') ? 'county-line' : undefined);
    else MAP.setPaintProperty('county-fill', 'fill-color', askPaint(m));
    if (!askClickArmed) { askClickArmed = true;
      MAP.on('click', 'county-fill', e => { const q = e.features[0].properties; const c = (ASKC.counties || []).find(x => x.county === q.name);
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(c
          ? `<b>${esc(q.name)} County</b><br>${fmt(c.matched)} parcels meet the hard requirements${c.parcels ? ` of ${fmt(c.parcels)} indexed (${fmt(c.per_1k, 1)} per 1,000)` : ''}<br>median ${fmt(c.acres_median, 1)} acres, largest ${fmt(c.acres_max, 1)}<br><a href="#/search/${encodeURIComponent(LAST.profile.text + ' in ' + c.county + ' County')}">Only ${esc(c.county)} →</a>`
          : `<b>${esc(q.name)} County</b><br>No parcel here meets the hard requirements.`).addTo(MAP); });
      MAP.on('mouseenter', 'county-fill', () => MAP.getCanvas().style.cursor = 'pointer'); MAP.on('mouseleave', 'county-fill', () => MAP.getCanvas().style.cursor = '');
    }
    const bands = askBands(m);
    leg.innerHTML = `<div class="row small" style="flex-wrap:wrap;gap:10px;margin-top:6px" role="group" aria-label="What the shading means">
      <b>${m === 'per_1k' ? 'Per 1,000 parcels the county has indexed' : 'Parcels meeting the ask'}</b>
      ${bands.map((b, i) => `<span><span aria-hidden="true" style="display:inline-block;width:14px;height:10px;background:${ASK_COLOURS[i]};border:1px solid var(--line2);vertical-align:middle"></span> ${esc(b)}</span>`).join('')}
      <span><span aria-hidden="true" style="display:inline-block;width:14px;height:10px;background:${ASK_NONE};border:1px solid var(--line2);vertical-align:middle"></span> none</span></div>
      <p class="small mute" style="margin:4px 0 0">${m === 'per_1k' ? 'A rate: how concentrated the ask is in what that county holds.' : 'A count, not a rate — a large county holds more of everything. The other measure divides by the parcels the county has.'} The classes are fixed, so one ask can be compared with another. No readiness is scored here.</p>`;
    const top = (ASKC.counties || []).slice(0, 15);
    txt.innerHTML = ASKC.counties.length
      ? `<p class="small">${fmt(ASKC.matched)} parcels meet the hard requirements, in <b>${ASKC.counties_all}</b> counties; the shading is ${m === 'per_1k' ? 'the rate per 1,000 parcels the county has indexed' : 'the count'}.</p>
         <div class="tbl"><table><caption class="sr">Counties holding the parcels that meet the ask</caption><thead><tr><th>County</th><th class="n">Parcels</th><th class="n">Per 1,000</th><th class="n">Median acres</th><th>Rules</th><th><span class="sr">Search</span></th></tr></thead><tbody>`
        + top.map(c => `<tr><td>${esc(c.county)}</td><td class="n">${fmt(c.matched)}</td><td class="n">${c.per_1k == null ? '—' : fmt(c.per_1k, 1)}</td><td class="n">${fmt(c.acres_median, 1)}</td><td>${rulesChip(c.rules)}</td>`
            + `<td><a class="chip" href="#/search/${encodeURIComponent(LAST.profile.text + ' in ' + c.county + ' County')}">Only ${esc(c.county)}</a></td></tr>`).join('')
        + `</tbody></table></div>${ASKC.counties.length > top.length ? `<p class="small mute">${ASKC.counties.length - top.length} more counties hold at least one; the map shades them all.</p>` : ''}`
      : '<p class="mute small">No parcel meets the hard requirements anywhere in the state, so there is nothing to shade.</p>';
  };
  if ($('#mapAsk')) { $('#mapAsk').onchange = drawAsk; $('#mapAskM').onchange = drawAsk; }
  MAP.once('style.load', arm); MAP.once('load', arm); setTimeout(arm, 4000);
  MAP.on('idle', describeView); MAP.on('moveend', describeView);
  // the map's own screen: run the last ask again, inside the box on the screen — the funnel takes it as a bbox and the chips say so
  $('#mapSearch').onclick = () => {
    if (!LAST || !LAST.profile || !LAST.profile.text) { toast('Run a search first — this screens that ask to the box you are looking at.', 6000); return; }
    const b = MAP.getBounds(); const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
    if (bbox[2] - bbox[0] > 6 || bbox[3] - bbox[1] > 6) { toast('Zoom in first — a box wider than six degrees is most of the state, and a county list says that better.', 6000); return; }
    AREA = {bbox, for: LAST.profile.text};
    location.hash = '#/search/' + encodeURIComponent(LAST.profile.text);
  };
  const pl = await api('/api/projects'); $('#mapProj').innerHTML += pl.projects.map(p => `<option value="${p.id}">${esc(p.name)} (${p.sites})</option>`).join('');
  $('#mapProj').onchange = async () => { const own = turnOf($('#mapProj')), id = $('#mapProj').value; if (!MAP || !MAP.getSource('psites')) return; if (!id) { MAP.getSource('psites').setData(fc([])); return; }
    const p = await api(`/api/projects/${id}`); if (!own()) return; MAP.getSource('psites').setData(fc(p.sites)); listSites(LAST ? [...LAST.qualified_rows, ...LAST.tier1] : [], p.sites); if (p.sites.length) { const b = new maplibregl.LngLatBounds(); p.sites.forEach(r => r.lon != null && b.extend([r.lon, r.lat])); MAP.fitBounds(b, {padding: 40, maxZoom: 10}); } };
}
/* The map's non-visual equivalent: what is plotted, and what the parcel tiles are drawing in the current view, as tables a screen reader can walk. */
function listSites(rows, psites) {
  const el = $('#mapSites'); if (!el) return;
  const seen = new Set(); const all = [];
  for (const r of [...psites.map(r => ({...r, from: 'project'})), ...rows.map(r => ({...r, from: r.rank ? 'Tier 1' : 'qualified'}))]) { const k = r.county + '|' + r.apn; if (seen.has(k) || r.lon == null) continue; seen.add(k); all.push(r); }
  if (!all.length) { el.innerHTML = `<p class="small mute">No sites are plotted. Run a search to plot its Tier 1 and qualified sites, or choose a project above.</p>`; return; }
  const strat = all.some(r => r.strategy_score != null);
  el.innerHTML = `<h3 style="margin:10px 0 4px">Plotted sites <span class="mute small">(${all.length})</span></h3><div class="tbl"><table><thead><tr><th>County</th><th>Parcel</th><th class="n">Acres</th><th class="n">${strat ? 'Lots score' : 'Score'}</th><th>${strat ? 'Financial evidence' : 'Verdict'}</th><th>Plotted as</th></tr></thead><tbody>${all.map(r =>
    `<tr><td>${esc(r.county)}</td><td><a href="${siteHash(r.county, r.apn)}">${esc(r.apn)}</a></td><td class="n">${fmt(r.acres)}</td><td class="n">${strat ? `<b>${fmt(r.strategy_score, 1)}</b>` : sc(r.readiness)}</td><td>${strat ? `<span class="small">${esc(FIN_SHORT[r.strategy_financial] || r.strategy_financial || '—')}</span>` : pill(r.verdict)}</td><td class="small">${esc(r.from)}${r.stage ? ' · ' + esc(STAGE_LABEL[r.stage] || r.stage) : ''}</td></tr>`).join('')}</tbody></table></div>`;
}
let VIEW_KEY = '';
function describeView() {
  const where = $('#mapWhere'), inv = $('#mapInView'); if (!MAP || !where || !inv) return;
  const c = MAP.getCenter(), z = MAP.getZoom(), b = MAP.getBounds();
  const across = (b.getEast() - b.getWest()) * Math.cos(c.lat * Math.PI / 180) * 69.17;
  const layer = MAP.getLayer('parcels'), on = layer && MAP.getLayoutProperty('parcels', 'visibility') !== 'none';
  const feats = on && z >= 7 ? MAP.queryRenderedFeatures({layers: ['parcels']}) : [];
  const key = [c.lng.toFixed(4), c.lat.toFixed(4), z.toFixed(2), on ? 1 : 0, feats.length].join('|'); if (key === VIEW_KEY) return; VIEW_KEY = key;
  const seen = new Set(); const parcels = [];
  for (const f of feats) { const p = f.properties; const k = p.co + '|' + p.apn; if (seen.has(k)) continue; seen.add(k); parcels.push(p); }
  parcels.sort((a, b) => (b.ac || 0) - (a.ac || 0)); const top = parcels.slice(0, 50);
  const place = `Centred on ${c.lat.toFixed(3)}, ${c.lng.toFixed(3)} at zoom ${z.toFixed(1)}: about ${fmt(across)} miles across.`;
  const what = !layer ? '' : !on ? ' The parcel layer is switched off.' : z < 7 ? ' Zoom in past level 7 (a county or so across) and the parcels of an acre or more in view are listed here.'
    : parcels.length ? ` ${fmt(parcels.length)} parcel${parcels.length === 1 ? '' : 's'} of an acre or more in view${z < 11 ? ' (at this zoom the tiles keep the largest ones)' : ''}; ${parcels.length > 50 ? 'the 50 largest are' : parcels.length === 1 ? 'it is' : 'they are'} listed below.` : ' No parcels of an acre or more are drawn in this view.';
  where.textContent = place + what;
  inv.innerHTML = top.length ? `<h3 style="margin:10px 0 4px">Parcels in view</h3><div class="tbl"><table><thead><tr><th>County</th><th>Parcel</th><th class="n">Acres</th><th>Where</th><th>Nearest line</th><th class="n">Exit mi</th><th class="n">Floodplain</th><th>Tenure</th><th>Appraisal</th></tr></thead><tbody>${top.map(p =>
    `<tr><td>${esc(p.co)}</td><td><a href="#/site/${encodeURIComponent(p.co)}/${encodeURIComponent(p.apn)}">${esc(p.apn)}</a></td><td class="n">${fmt(p.ac)}</td><td>${p.city ? 'in ' + esc(p.city) : p.etj ? esc(p.etj) + ' ETJ' : 'unincorporated'}</td><td>${p.hv != null ? `${esc(p.kv || '?')} kV, ${fmt(p.hv)} mi` : 'not measured'}</td><td class="n">${p.ex != null ? fmt(p.ex) : '—'}</td><td class="n">${p.fl ? Math.round(p.fl) + '%' : 'none'}</td><td>${p.ten != null ? 'held ' + Math.floor(p.ten) + '+ yr' : 'unknown'}</td><td>${p.sa === 'open-space' ? 'open-space' : p.sa ? esc(p.sa) : '—'}</td></tr>`).join('')}</tbody></table></div>` : '';
}

/* ------------------------------------------------------------ assemble --- */
// The Parcel Assembly Engine: a contiguous site of the asked acreage inside a radius of a substation, a parcel or a point.
async function assembleView(ask) {
  const v = $('#view');
  const qs = new URLSearchParams(ask ? {q: ask} : {});
  v.innerHTML = `<h1>Parcel Assembly</h1>
  <p class="mute">Ask for a contiguous site and the engine reads the parcel outlines around the centre from TxGIO's StratMap layer, joins the tracts that touch${pres() ? ' and grows' : ', grows'} assemblages into your acreage window${pres() ? ', listed by acreage, the largest first, with their tracts and owners, road frontage, flood, slope, what is built and the distance to power' : ' and ranks them on fit, tracts and owners, road frontage, flood, slope, what is built and power distance'}. The first search of an area takes about a minute; the outlines are kept after.</p>
  <form id="asmForm" class="card" style="margin-bottom:12px">
    <label class="small mute" for="asmText">The ask</label>
    <input id="asmText" style="width:100%" placeholder="Build me a contiguous 400–700 acre site within 5 miles of the Navo substation" value="${esc(qs.get('q') || '')}">
    <div class="row" style="margin-top:10px;flex-wrap:wrap;gap:10px">
      <label class="small mute">Substation <input id="asmSub" placeholder="name on the HIFLD layer" value="${esc(qs.get('substation') || '')}"></label>
      <label class="small mute">or parcel <input id="asmCounty" placeholder="County" style="width:110px" value="${esc(qs.get('county') || '')}"> <input id="asmApn" placeholder="Account" style="width:130px" value="${esc(qs.get('apn') || '')}"></label>
      <label class="small mute">or point <input id="asmLat" placeholder="lat" style="width:90px" value="${esc(qs.get('lat') || '')}"> <input id="asmLon" placeholder="lon" style="width:90px" value="${esc(qs.get('lon') || '')}"></label>
      <label class="small mute">Radius mi <input id="asmR" type="number" step="0.5" min="0.5" max="25" style="width:70px" value="${esc(qs.get('radius') || '')}"></label>
      <label class="small mute">Acres <input id="asmLo" type="number" min="1" style="width:80px" placeholder="min" value="${esc(qs.get('acres_min') || '')}"> – <input id="asmHi" type="number" min="1" style="width:80px" placeholder="max" value="${esc(qs.get('acres_max') || '')}"></label>
      <button class="pri" type="submit" id="asmGo">Assemble</button>
    </div></form>
  <div id="asmOut" aria-live="polite"></div>`;
  labelControls(v);
  const run = async () => {
    const out = $('#asmOut'), own = turnOf(out); out.innerHTML = '<p class="mute">Reading the parcel outlines around the centre and growing assemblages — about a minute the first time…</p>';
    const bodyReq = {text: $('#asmText').value, substation: $('#asmSub').value, county: $('#asmCounty').value, apn: $('#asmApn').value,
      lat: $('#asmLat').value, lon: $('#asmLon').value, radius_mi: $('#asmR').value, acres_min: $('#asmLo').value, acres_max: $('#asmHi').value};
    let r;
    try { r = await api('/api/assemble', {body: bodyReq, read: true}); } catch (e) { if (own()) out.innerHTML = `<p class="warn">${esc(e && e.message || e && e.detail || String(e))}</p>`; return; }
    if (own()) renderAssemblages(out, r);                              // of two asked for the last one is shown
  };
  $('#asmForm').onsubmit = e => { e.preventDefault(); run(); };
  if (qs.get('q') || qs.get('substation') || qs.get('apn') || qs.get('lat')) run();
}
function renderAssemblages(out, r) {
  const said = pres();                                     // a presentation numbers them by acreage and leaves out the score and the reading of it
  const A = (said ? [...(r.assemblages || [])].sort((a, b) => (b.acres || 0) - (a.acres || 0)) : r.assemblages || []).map((a, i) => said ? {...a, rank: i + 1} : a);
  const head = `<p class="small mute">${r.label ? esc(r.label) + ' · ' : ''}${fmt(r.radius_mi, 1)} mi radius · ${fmt(r.acres[0])}–${fmt(r.acres[1])} acres · ${fmt(r.candidates)} candidate parcels, ${fmt(r.polygons)} with the district's outline · ${fmt(r.grown || 0)} assemblages grown, ${A.length} kept · ${esc(r.note || '')}${r.understood && r.understood.length ? ' · read as: ' + esc(r.understood.join(', ')) : ''}</p>`;
  if (!A.length) { out.innerHTML = head + '<p class="warn">No assemblage lands in that window inside that radius. Widen the radius, loosen the acreage, or move the centre.</p>'; return; }
  out.innerHTML = head + `<div id="asmMap" style="height:420px;border:1px solid var(--line);border-radius:6px;margin-bottom:12px" role="region" aria-label="Map of the ${A.length} assemblages, drawn as outlines; the table below lists the same assemblages"></div>
  <div class="tbl"><table><thead><tr><th class="n">#</th>${said ? '' : '<th class="n">Score</th>'}<th class="n">Acres</th><th class="n">Tracts</th><th class="n">Owners</th><th>${said ? 'Outlines' : 'Complexity'}</th><th class="n">Frontage</th><th class="n">Flood</th><th class="n">Grade</th><th class="n">Built</th><th class="n">Substation</th><th>Issues</th></tr></thead><tbody>
  ${A.map(a => `<tr class="click asm" data-i="${a.rank}"><td class="n">${a.rank}</td>${said ? '' : `<td class="n"><b>${fmt(a.score)}</b></td>`}<td class="n">${fmt(a.acres)}</td><td class="n">${a.tracts}</td><td class="n">${a.owners}</td><td>${said ? '' : `<span class="pill ${a.complexity === 'low' ? 'go' : a.complexity === 'medium' ? 'inv' : 'nogo'}">${esc(a.complexity)}</span>`}${a.road_gaps ? ` <span class="small mute">${a.road_gaps} road gap${a.road_gaps > 1 ? 's' : ''}</span>` : ''}${a.approximate ? ' <span class="small mute">approx.</span>' : ''}</td><td class="n">${a.frontage_tracts}</td><td class="n">${fmt(a.flood_pct)}%</td><td class="n">${fmt(a.slope_pct, 1)}%</td><td class="n">${a.built_sqft ? fmt(a.built_sqft) + ' sq ft' : 'none'}</td><td class="n">${a.substation_mi != null ? fmt(a.substation_mi, 1) + ' mi' : '—'}</td><td class="small">${esc((a.issues || [])[0] || (a.facts || [])[0] || '')}</td></tr>
  <tr class="asmDetail" data-i="${a.rank}" hidden><td colspan="${said ? 11 : 12}"><ul class="t">${(a.facts || []).map(t => `<li><span class="tier fact">Verified fact<span class="sr">: </span></span>${esc(t)}</li>`).join('')}${(a.issues || []).map(t => `<li><span class="tier conf">Requires confirmation<span class="sr">: </span></span>${esc(t)}</li>`).join('')}</ul>
    <div class="tbl"><table><thead><tr><th>County</th><th>Parcel</th><th class="n">Acres</th><th class="n">Flood</th><th class="n">Road m</th><th class="n">Built</th><th>Outline</th></tr></thead><tbody>${a.parcels.map(p => `<tr><td>${esc(p.county)}</td><td><a href="#/site/${encodeURIComponent(p.county)}/${encodeURIComponent(p.apn)}">${esc(p.apn)}</a></td><td class="n">${fmt(p.acres, 1)}</td><td class="n">${p.flood_pct}%</td><td class="n">${p.road_m != null ? fmt(p.road_m) : '—'}</td><td class="n">${p.built_sqft ? fmt(p.built_sqft) + ' sq ft' : 'none'}</td><td class="small">${p.approximate ? 'circle of its acreage (no service polygon)' : "district's outline"}</td></tr>`).join('')}</tbody></table></div></td></tr>`).join('')}
  </tbody></table></div>`;
  out.querySelectorAll('tr.asm').forEach(tr => tr.onclick = () => { const d = out.querySelector(`tr.asmDetail[data-i="${tr.dataset.i}"]`); d.hidden = !d.hidden; if (window.__asmMap) { const a = A[+tr.dataset.i - 1]; window.__asmMap.flyTo({center: a.centroid, zoom: 13}); } });
  // the map: every assemblage's union outline, ranked colours, a popup with its line
  if (!window.maplibregl) return;
  const fc = {type: 'FeatureCollection', features: A.map(a => ({type: 'Feature', geometry: a.geometry, properties: {rank: a.rank, line: `#${a.rank} · ${fmt(a.acres)} ac · ${a.tracts} tracts · ${a.owners} owners${said ? '' : ` · ${a.complexity}`}`}}))};
  const m = new maplibregl.Map({container: 'asmMap', style: {version: 8, sources: {carto: BASE_SRC}, layers: [{id: 'bg', type: 'background', paint: {'background-color': '#EFF2F0'}}, {id: 'carto', type: 'raster', source: 'carto'}]}, center: r.centre, zoom: 11});
  window.__asmMap = m;
  m.addControl(new maplibregl.NavigationControl(), 'top-right');
  const arm = () => { if (m.getSource('asm')) return; m.addSource('asm', {type: 'geojson', data: fc});
    m.addLayer({id: 'asm-fill', type: 'fill', source: 'asm', paint: {'fill-color': said ? '#2f6f8f' : ['step', ['get', 'rank'], '#1f7a4d', 2, '#4d8c72', 4, '#b7791f', 7, '#8f5e14'], 'fill-opacity': 0.35}});
    m.addLayer({id: 'asm-line', type: 'line', source: 'asm', paint: {'line-color': '#1f5560', 'line-width': 2}});
    m.addSource('ctr', {type: 'geojson', data: {type: 'Feature', geometry: {type: 'Point', coordinates: r.centre}, properties: {}}});
    m.addLayer({id: 'ctr', type: 'circle', source: 'ctr', paint: {'circle-radius': 7, 'circle-color': '#b3261e', 'circle-stroke-width': 2, 'circle-stroke-color': '#fff'}});
    m.on('click', 'asm-fill', e => new maplibregl.Popup().setLngLat(e.lngLat).setHTML(esc(e.features[0].properties.line)).addTo(m));
    const b = new maplibregl.LngLatBounds(); A.forEach(a => { const g = a.geometry; const walk = c => Array.isArray(c[0]) ? c.forEach(walk) : b.extend(c); walk(g.coordinates); }); b.extend(r.centre); m.fitBounds(b, {padding: 30}); };
  m.once('style.load', arm); m.once('load', arm); setTimeout(arm, 3000);
}

/* ---------------------------------------------------------------- site --- */
function tiered(sec) {
  const items = [...(sec.facts || []).map(t => ['fact', 'Verified fact', t]), ...(sec.estimates || []).map(t => ['est', 'Acre estimate', t]), ...(sec.confirm || []).map(t => ['conf', 'Requires confirmation', t]), ...(sec.penalties || []).map(t => ['pen', 'Against it', t])];
  return items.length ? `<ul class="t">${items.map(([k, l, t]) => `<li><span class="tier ${k}">${l}<span class="sr">: </span></span>${esc(t)}</li>`).join('')}</ul>` : '<p class="mute small">Not measured here yet.</p>';
}
function linesTable(lines) { const e = Object.entries(lines || {}); return e.length ? `<div class="kv" style="margin-top:8px">${e.map(([k, v]) => `<div>${esc(k)}</div><div data-line="${esc(k)}">${esc(v)}</div>`).join('')}</div>` : ''; }
// The rows that measure from the tract's own line, read again from the outline that this page has just had fetched; and
// the evidence register's copy of each.
function linesAgain(o) {
  for (const [k, v] of Object.entries(o.lines || {})) if (v) document.querySelectorAll('[data-line], [data-claim]').forEach(at => {
    if (at.dataset.line === k) at.textContent = v; else if (at.dataset.claim === k) at.textContent = claimShort(v); });
}
function section(title, sec, n) { return `<div class="card" id="sec-${n}"><div class="row"><h2 style="margin:0">${title}</h2><b class="n right" style="font-size:22px">${sc(sec.score)}<span class="mute" style="font-size:12px">/100</span></b></div><div class="small mute">inputs measured ${sec.coverage != null ? Math.round(sec.coverage * 100) + '%' : '—'}</div>${tiered(sec)}${linesTable(sec.lines)}</div>`; }
async function site(county, apn) {
  const qi = apn.indexOf('?'); const hashQS = qi >= 0 ? apn.slice(qi + 1) : ''; if (qi >= 0) apn = apn.slice(0, qi);
  const asked = parseTargetQS(hashQS) || parseTargetQS(location.search) || TARGET || null;
  const tqs = targetQS(asked);
  // A parcel normally opens in one to three seconds. When it does not — the first parcel after the
  // server starts, a cold disk — the page says what it is doing and how long it has taken, instead of
  // a bare "Loading…"; leaving the page abandons the read (the NAV token), and a failure offers a retry.
  const nav0 = NAV, t0 = Date.now(), vw = $('#view');
  const tick = setInterval(() => {
    if (NAV !== nav0) { clearInterval(tick); return; }
    const sec = Math.round((Date.now() - t0) / 1000);
    if (sec >= 2) vw.innerHTML = `<div class="card" role="status" aria-live="polite"><p><b>Reading ${esc(county)} County, parcel ${esc(apn)}</b> — ${sec} s so far.</p><p class="small mute">A parcel normally opens in one to three seconds. The first one after the server starts can take longer while the water and evidence stores load; nothing is wrong. <a class="ul" href="#/search">Back to search</a></p></div>`;
  }, 1000);
  let s;
  try { s = await api(`/api/site/${encodeURIComponent(county)}/${encodeURIComponent(apn)}${tqs ? '?' + tqs : ''}`); }
  catch (e) {
    clearInterval(tick); if (NAV !== nav0) return;
    const msg = e && e.message || String(e);
    vw.innerHTML = `<div class="card bad" role="alert"><p>${esc(msg)}</p>${/no parcel/i.test(msg) ? `<p class="small">Check the county and the appraisal-district account number, or <a class="ul" href="#/locate/${encodeURIComponent(county)}">find the parcel by address or coordinates</a>.</p>` : `<p><button class="pri sm" id="siteRetry">Try again</button></p>`}</div>`;
    if ($('#siteRetry')) $('#siteRetry').onclick = () => route();
    return;
  }
  clearInterval(tick);
  s.apn = apn;
  const o = s.overview, t = s.target, c = s.components; const cmp = store.get('compare', []);
  // Opened from a develop-and-sell-lots search: that score leads the page, and readiness for the
  // target use stands beside it as the second number — the same parcel never shows one score as another.
  const dsl = (s.strategy_scores || {}).develop_and_sell_lots;
  const strat = !!(asked && asked.strategy === 'develop_and_sell_lots' && dsl && dsl.score != null);
  const inCompare = cmp.some(x => x.county === s.county && x.apn === s.apn);
  const sp = s.success_probability || {};
  const v = $('#view');
  v.innerHTML = `
  <div class="hero"><div>
    <div class="up">${esc(s.county)} County · Texas</div><h1>Parcel ${esc(s.apn)}</h1>
    <div class="mute">${fmt(o.acres, 1)} acres <span title="${esc(o.acres_basis || '')}">(${o.legal_acres != null ? 'district legal' : 'mapped polygon'})</span>${o.acres_discrepancy_pct >= 10 ? ` <span class="warn">· mapped polygon ${fmt(o.polygon_acres, 1)} ac, ${fmt(o.acres_discrepancy_pct)}% apart</span>` : ''} · ${strat ? '' : esc(o.site_class || '') + ' ·'} <span class="mono">${(o.lat || 0).toFixed(5)}, ${(o.lon || 0).toFixed(5)}</span> · ${esc(o.in_city && o.in_city !== 'NONE' ? 'in ' + o.in_city : o.etj_of && o.etj_of !== 'NONE' ? o.etj_of + ' ETJ' : 'unincorporated')}</div>
    ${strat ? `<div class="small mute" style="margin-top:6px">Screened for: develop and sell lots · ${fmt(asked.acres_min || 0)}+ acquisition acres (your search)</div>` : ''}
    <div class="small mute" style="margin-top:6px"${strat ? ' hidden' : ''}>Scored for: ${esc(t.label || USE_LABEL[t.use] || t.use)} · ${fmt(t.load_mw)} MW · ${fmt(t.water_afy)} acre-ft/yr · ${fmt(t.acres[0])}–${fmt(t.acres[1])} acres <span title="${asked ? 'the target the search asked for' : s.kept_back ? 'the usual target of this use: the client\'s own is not shown to you' : 'the workspace default — run a search to score this parcel against your own criteria'}">(${asked ? 'your search' : s.kept_back ? 'the usual target' : 'workspace default'})</span>
      <select id="useSel" aria-label="Target use" class="sm" style="margin-left:8px">${Object.entries(USE_LABEL).map(([k, l]) => `<option value="${k}" ${k === t.use ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
    <div class="row" style="margin-top:14px"><button class="pri" id="btnReport">Generate Report</button><button id="btnProperty" title="${PROPERTY_REPORT}">Property Report</button><button id="btnSave">Save Site</button><a id="btnRecords" class="ul" style="padding:6px 8px" href="#/records/tract/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}">Land records</a><button id="btnCompare">${inCompare ? 'In compare tray ✓' : 'Compare Sites'}</button><button id="btnProject">Add to Project</button>
      <select id="gisFmt" aria-label="GIS export format"><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="csv">CSV</option><option value="xlsx">Excel</option></select><button id="btnGis">Export GIS</button><button id="btnShare">Share</button></div>
    ${(s.pipeline || []).length ? `<div class="small" style="margin-top:10px">${s.pipeline.map(p => `<span class="pill stage">${esc(STAGE_LABEL[p.stage] || p.stage)}</span> in <a class="ul" href="#/project/${p.project_id}">${esc(p.project || 'saved sites')}</a>${p.archived ? ' <span class="mute">(archived)</span>' : ''}${p.stage_reason ? ' — ' + esc(p.stage_reason) : ''} `).join('<br>')}</div>` : ''}
  </div><div style="text-align:right;min-width:190px">${strat ? `<div class="score" id="heroDsl">${fmt(dsl.score, 1)}</div><div class="up">Develop &amp; sell lots</div>
    <div class="small mute">heuristic range ${fmt(dsl.band[0], 1)}–${fmt(dsl.band[1], 1)} · model ${esc((dsl.model_version || '').split(' ')[0])}</div>
    <div class="small" style="margin:6px 0">${dsl.gates_passed ? '<span class="tier fact">gates passed</span>' : '<span class="tier pen">blocked by a gate</span>'}</div>
    <div class="small mute">Acre readiness ${sc(s.readiness)} · ${esc(s.verdict)}</div>` : `<div class="score">${sc(s.readiness)}</div><div class="up">Acre score</div><div style="margin:8px 0">${pill(s.verdict)}</div>`}
    <div class="small mute"${strat ? ' hidden' : ''}>${Math.round((s.coverage || 0) * 100)}% of inputs measured</div><div class="small mute"${strat ? ' hidden' : ''} title="Success probability is the chance a site like this advances to serious diligence, from a logistic model fitted on the outcomes this workspace records (identified → … → diligence or rejected). It is not the Acre score and is not shown until 200 outcomes exist; until then the verdict and the decisive findings are the explanation.">success probability: ${sp.value != null ? Math.round(sp.value * 100) + '%' : 'withheld — ' + esc(sp.note || 'not yet calibrated')}</div></div></div>
  ${strat ? strategyCard(s) + decisiveCard(s) : decisiveCard(s) + strategyCard(s)}
  <div class="tiles">${compOrder(s).map(k => `<div class="tile" role="group" aria-label="${k} ${c[k].score == null ? 'not scored' : Math.round(c[k].score) + ' of 100'}, weight ${Math.round((s.weights[k] || 0) * 100)}%, ${Math.round((c[k].coverage || 0) * 100)}% of inputs measured"><span class="up" aria-hidden="true">${k}</span><b aria-hidden="true">${sc(c[k].score)}</b><div class="small mute" aria-hidden="true">weight ${Math.round((s.weights[k] || 0) * 100)}% · measured ${Math.round((c[k].coverage || 0) * 100)}%</div><div class="bar" aria-hidden="true"><i style="width:${c[k].score || 0}%"></i></div></div>`).join('')}</div>
  ${(s.pipeline || []).length ? `<details class="card" id="noteCard" style="margin:12px 0"><summary><b>Add a note</b> <span class="small mute">— what you learned about this tract: a call, a document, a number. @a colleague's first name or email tells them, and everyone following the site hears about it.</span></summary>
    <label class="small mute" for="sNote" style="display:block;margin-top:8px">Note</label><textarea id="sNote" style="width:100%" placeholder="Called the district: 1,200 AF/yr is permittable on this tract."></textarea>
    <div class="row" style="margin-top:6px"><button class="pri sm" id="sNoteGo">Add note</button><span class="small mute">It lands on this parcel's record in ${esc(s.pipeline[0].project || 'the pipeline')}.</span></div>
    <div id="sNoteList" class="small" style="margin-top:10px"></div></details>` : ''}
  <div class="grid" style="grid-template-columns:minmax(0,2fr) minmax(0,1fr)">   <!-- minmax, here and in each column: a wide table scrolls inside its card instead of squeezing the other column -->
    <div class="grid" style="grid-template-columns:minmax(0,1fr)">
      <figure class="card aerial" id="aerialCard" hidden><img id="aerialImg" alt="" loading="lazy"><figcaption id="aerialCap" class="small mute"></figcaption></figure>
      <section class="card" id="changeCard" aria-labelledby="changeH" hidden><h2 id="changeH" style="margin:0 0 6px">What changed</h2><p class="small mute" id="changeStatus">Comparing two NAIP years on this window — ten to twenty seconds on the first look…</p><div id="changeBody"></div></section>
      <section class="card" id="geomCard" aria-labelledby="geomH" hidden><h2 id="geomH" style="margin:0 0 6px">Parcel geometry</h2><p class="small mute" id="geomStatus">Measuring the tract on its outline — flood, wetlands, grade, corridors, frontage…</p><div id="geomBody"></div></section>
      <div class="card"><h2 style="margin:0 0 6px">Recommendation</h2><p><b>${esc(s.verdict)}</b> — ${esc((s.reasons || []).join('; '))}</p>
        <h3>AI analysis</h3><div class="para">${(s.analysis || []).map(p => `<p>${esc(p)}</p>`).join('')}</div><p class="small mute">${esc(s.engine_note)}</p></div>
      <div class="card"><h2 style="margin:0 0 8px">Overview</h2><div class="kv">
        <div>Assessed land value</div><div>${money(o.land_value)} · ${money(o.land_value_per_acre)}/acre</div>
        <div>Owner of record</div><div>${o.owner_is_entity == null ? 'not read' : o.owner_is_entity ? 'an entity' : 'an individual or family'}${o.owner_out_of_state ? ', out-of-state address' : ''}${o.tenure_min_years != null ? ` · held at least ${Math.floor(o.tenure_min_years)} yr (${esc(o.tenure_basis || '')})` : o.tenure_max_years != null ? ` · held under ${Math.ceil(o.tenure_max_years)} yr (${esc(o.tenure_basis || '')})` : o.tenure_years != null ? ` · ${fmt(o.tenure_years, 1)} yr on the roll` : ''}${o.roll_new ? ' · new account' : o.roll_owner_changed ? ' · owner changed since the prior roll' : ''}</div>
        <div>Zoning</div><div>${esc(o.zoning || 'none mapped')}${o.zoning_desc ? ' — ' + esc(o.zoning_desc) : ''}</div>
        <div>Electric utility</div><div>${esc(o.electric_service || o.electric_utility || '—')}${o.electric_map ? ` <a href="${esc(o.electric_map)}" target="_blank" rel="noopener">Open the State's map</a>` : ''}</div>
        <div>Transmission</div><div>${o.grid_hv_kv ? fmt(o.grid_hv_kv) + ' kV at ' + mi(o.grid_hv_m) : '—'} · substation ${mi(o.substation_m)}${o.grid_upgrade ? ` · planned: ${esc(o.grid_upgrade)} (${mi(o.grid_upgrade_m)})` : ''}</div>
        <div>Water / sewer CCN</div><div>${esc(noneWord(bothSaid(o.water_ccn, '|'), 'no water CCN'))} / ${esc(noneWord(bothSaid(o.sewer_ccn, '|'), 'no sewer CCN'))}</div>
        <div>Aquifer / district</div><div>${esc(noneWord(bothSaid(o.aquifer), 'outside every major aquifer'))} / ${esc(noneWord(bothSaid(o.gcd), 'no groundwater district at the centroid'))}</div>
        <div>Flood</div><div>SFHA ${o.sfha_fraction != null ? Math.round(o.sfha_fraction * 100) + '%' : '—'} · floodway ${o.floodway_fraction != null ? Math.round(o.floodway_fraction * 100) + '%' : o.flood_zones_checked ? 'none mapped' : 'not measured'}</div>
        <div>Terrain</div><div>elev ${fmt(o.elev_m)} m · mean slope ${o.slope_pct != null ? o.slope_pct.toFixed(1) + '%' : '—'}</div>
        <div>Access</div><div>interstate ${mi(o.interstate_m)} · highway ${mi(o.highway_m)} · exit ${o.exit_m != null ? mi(o.exit_m) : o.drive_exit_min != null ? fmt(o.drive_exit_min) + ' min drive' : '—'} · rail ${mi(o.rail_m)} · airport ${mi(o.airport_m)}</div>
        <div>Fiber</div><div>${mi(o.fiber_m)}</div>
        <div>Market</div><div>growth ${sc(o.growth_score)}/100 · 50k+ city ${mi(o.city_50k_m)} · town ${o.drive_town_min != null ? fmt(o.drive_town_min) + ' min' : mi(o.town_5k_m)} · hospital ${o.drive_hospital_min != null ? fmt(o.drive_hospital_min) + ' min' : '—'}</div>
      </div></div>
      ${compOrder(s).map(k => section(SECTION_TITLE[k], s.sections[k], k)).join('')}
      ${evidenceCard(s)}
    </div>
    <div class="grid" style="align-content:start;grid-template-columns:minmax(0,1fr)">
      <div class="card"><h2 style="margin:0 0 6px">Potential problems</h2><ul class="t">${(s.penalties.length ? s.penalties : ['none measured']).slice(0, 10).map(p => `<li class="small">${esc(p)}</li>`).join('')}</ul></div>
      <div class="card"><h2 style="margin:0 0 6px">Outstanding diligence</h2><ol class="small" style="padding-left:18px">${(s.diligence || []).map(p => `<li>${esc(p)}</li>`).join('')}</ol></div>
      <div class="card"><h2 style="margin:0 0 6px">Next actions</h2><ol class="small" style="padding-left:18px">${(s.next_actions || []).map(p => `<li>${esc(p)}</li>`).join('')}</ol></div>
      <section class="card" id="researchCard" aria-labelledby="researchH"><h2 id="researchH" style="margin:0 0 6px">Investigate</h2><p class="small mute">Reading every open question…</p></section>
      <section class="card" id="kbCard" aria-labelledby="kbH"><h2 id="kbH" style="margin:0 0 6px">What the network knows</h2>${s.knowledge && s.knowledge.n ? `${(s.knowledge.authorities || []).length ? `<div class="tbl"><table class="small"><caption class="sr">Authorities on file for this parcel</caption><thead><tr><th>Authority</th><th class="n">Answers</th><th class="n">Median days</th><th>What they said</th><th>Last</th></tr></thead><tbody>${knAuthRows(s.knowledge.authorities)}</tbody></table></div>` : ''}${(s.knowledge_facts || []).map(f => `<p class="small">${esc(f)}</p>`).join('')}<p class="small"><a href="#/knowledge">The whole network →</a></p>` : `<p class="small mute">Nothing on file yet for this parcel's utility, district or county. Verified answers, decided offers, outcomes and market facts become the network. <a href="#/knowledge">See the network →</a></p>`}</section>
      <section class="card" id="verifyCard" aria-labelledby="verifyH"><h2 id="verifyH" style="margin:0 0 6px">Verification</h2><p class="small mute">Loading the requests on file…</p></section>
      <section class="card" id="acqCard" aria-labelledby="acqH"><h2 id="acqH" style="margin:0 0 6px">Acquisition</h2><p class="small mute">Loading the offers on file…</p></section>
      <section class="card" id="roomCard" aria-labelledby="roomH"><h2 id="roomH" style="margin:0 0 6px">Data room</h2><p class="small mute">Loading the documents on file…</p></section>
      <div class="card"><h2 style="margin:0 0 6px">Buyer fits</h2>${(s.fits || []).map(f => `<p class="small">${esc(f.line || f.persona + ': not a fit')}</p>`).join('')}</div>
      <div class="card" id="budgetCard"><h2 style="margin:0 0 6px">Development budget</h2>${s.budget && s.budget.lines && s.budget.lines.length ? `<p><b>${esc(s.budget.label)}</b> <span class="small mute">— ${fmt(s.budget.developed_acres[0])}–${fmt(s.budget.developed_acres[1])} developed acres of ${fmt(s.budget.acres)}; ${money(s.budget.per_acre[0])}–${money(s.budget.per_acre[1])} an acre</span></p>
        <div class="tbl"><table><thead><tr><th>Line</th><th class="n">Low</th><th class="n">High</th><th>Basis</th></tr></thead><tbody>${s.budget.lines.map(x => `<tr><td>${esc(x.label)}</td><td class="n">${money(x.low)}</td><td class="n">${money(x.high)}</td><td class="small mute">${esc(x.basis)}</td></tr>`).join('')}
        <tr><td><b>Total</b></td><td class="n"><b>${money(s.budget.total[0])}</b></td><td class="n"><b>${money(s.budget.total[1])}</b></td><td class="small mute">land ${money(s.budget.land[0])}–${money(s.budget.land[1])} · hard ${money(s.budget.hard[0])}–${money(s.budget.hard[1])} · soft ${money(s.budget.soft[0])}–${money(s.budget.soft[1])}</td></tr></tbody></table></div>
        ${(s.budget.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}
        ${s.residual && s.residual.residual ? `<h3 style="margin:12px 0 4px">Residual land value</h3><p><b>${esc(s.residual.label)}</b></p><p class="small">${esc(s.residual.program)} · site work ${money(s.residual.site[0])}–${money(s.residual.site[1])} · required return ${Math.round(s.residual.margin_pct[0] * 100)}–${Math.round(s.residual.margin_pct[1] * 100)}% on cost</p><p class="small"><span class="tier est">Acre estimate<span class="sr">: </span></span>${esc(s.residual.verdict)}</p>` : s.residual && s.residual.why_none ? `<p class="small mute">Residual land value: ${esc(s.residual.why_none)}.</p>` : ''}
        <p class="small mute">Planning allowances (assumptions ${esc(s.budget.version || '')}, data/costs/assumptions.yaml), a range never a bid; ${esc(s.budget.basis || '')}</p>` : `<p class="mute small">${esc(s.budget?.why_none || 'No budget: no acreage on the roll.')}</p>`}</div>
      <section class="card" id="incCard" aria-labelledby="incH">${incentivesHtml(s)}</section>
      <section class="card" id="pecoCard" aria-labelledby="pecoH">${powerHtml(s)}</section>
      <section class="card" id="tlCard" aria-labelledby="tlH"><h2 id="tlH" style="margin:0 0 6px">Entitlement and permitting timeline</h2>${s.timeline && s.timeline.steps ? `<p class="small"><span class="tier est">Acre estimate<span class="sr">: </span></span><b>${esc(s.timeline.verdict)}</b></p>
        <div class="tbl"><table><thead><tr><th>Step</th><th>Authority</th><th class="n">Best / expected / difficult</th><th>Expected (months ${fmt(s.timeline.totals.expected)} in all)</th></tr></thead><tbody>${s.timeline.steps.map(x => `<tr${x.critical ? ' class="crit"' : ''}><td>${esc(x.label)}${x.critical ? ' <span class="small mute" title="on the critical path">★</span>' : ''}<div class="small mute">${esc(x.basis)}</div></td><td class="small">${esc(x.authority)}</td><td class="n">${x.months[0]} / ${x.months[1]} / ${x.months[2]}</td><td><div class="gantt" aria-label="months ${x.start} to ${x.finish}"><div class="bar${x.critical ? ' crit' : ''}" style="left:${(100 * x.start / s.timeline.totals.expected).toFixed(1)}%;width:${Math.max(1.5, 100 * (x.finish - x.start) / s.timeline.totals.expected).toFixed(1)}%"></div><span class="small mute">${x.start}–${x.finish}</span></div></td></tr>`).join('')}</tbody></table></div>
        ${(s.timeline.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}` : `<p class="small mute">${esc(s.timeline?.why_none || 'No timeline.')}</p>`}</section>
      <section class="card" id="scenCard" aria-labelledby="scenH"><h2 id="scenH" style="margin:0 0 6px">Scenario</h2><form id="scenForm" class="row" aria-label="Scenarios for this site"><label class="small">MW (comma list) <input id="scMw" value="${t.load_mw ? [t.load_mw, Math.round(t.load_mw * 2)].join(', ') : ''}" style="width:130px"></label><label class="small">AF/yr (comma list) <input id="scAf" value="${t.water_afy ? [t.water_afy, Math.round(t.water_afy / 3)].join(', ') : ''}" style="width:130px"></label><button class="pri sm" type="submit">Compare</button><span class="small mute">the engine, the budget and the residual re-run against each target</span></form><div id="scenOut"></div></section>
      <section class="card" id="feasCard" aria-labelledby="feasH"><h2 id="feasH" style="margin:0 0 6px">Financial feasibility</h2>
        <form id="feasForm" class="row" aria-label="Underwrite this site"><label class="small">Deal <select id="fDeal"><option value="land">Land play — buy, entitle, sell the served site</option><option value="develop">Develop and hold — build, lease, sell stabilised</option></select></label>
          <label class="small">Offer $ <input id="fOffer" type="number" min="1" step="any" placeholder="${esc(String(s.price?.estimated_acquisition?.value || ''))}" style="width:130px"></label>
          <label class="small">Hold (months) <input id="fHold" type="number" min="1" max="240" value="24" style="width:80px"></label>
          <label class="small">Loan-to-cost <input id="fLtc" type="number" min="0" max="0.9" step="any" value="0" style="width:70px"></label>
          <label class="small">Rate <input id="fRate" type="number" min="0" max="0.3" step="any" value="0.09" style="width:70px"></label>
          <button class="pri sm" type="submit">Run</button></form>
        <div id="feasBody">${s.feasibility ? `<p class="small"><span class="tier est">Saved model<span class="sr">: </span></span>${esc(s.feasibility.name)} — ${esc(s.feasibility.verdict || '')}</p>` : '<p class="small mute">Run the model: a low, base and high case with a sensitivity table, from the budget, the price card and the assumptions file — planning ranges, never a quote.</p>'}</div></section>
      <div class="card"><h2 style="margin:0 0 6px">Price</h2>${s.price?.tier ? `<div class="kv"><div>Evidence</div><div>${esc(s.price.tier)}</div><div>Acquisition</div><div>${money(s.price.estimated_acquisition?.value)} <span class="mute small">${esc(s.price.estimated_acquisition?.basis || '')}</span></div><div>Implied</div><div>${money(s.price.comparable_implied_value?.value)}</div>${s.price.spread != null ? `<div>Spread</div><div>${money(s.price.spread)} (${s.price.spread_pct > 0 ? '+' : ''}${fmt(s.price.spread_pct)}%)</div>` : ''}${s.price.acquisition_score != null ? `<div>Acquisition score</div><div>${sc(s.price.acquisition_score)}/100 — ${esc(s.price.label)}</div>` : ''}</div>${s.price.provenance ? `<p class="small mute">${esc(s.price.provenance)}</p>` : ''}${s.price.usda_floor ? `<p class="small mute">${esc(s.price.usda_floor)}</p>` : ''}` : `<p class="mute small">${esc(s.price?.why_none || (s.kept_back?.file ? 'This roll states no assessed value, and whether the client has a price on file is not shown to you.' : 'No price evidence on file: assessed value is absent from this roll and no licensed listing or comps feed has been imported.'))}</p>`}
        ${s.development_score?.score != null ? `<p class="small">Industrial development score ${sc(s.development_score.score)}/100 (band ${sc(s.development_score.band[0])}–${sc(s.development_score.band[1])}, confidence ${Math.round(s.development_score.confidence * 100)}%)</p>` : ''}${valuesHtml(s)}<div id="marketBox"></div></div>
      <div class="card"><h2 style="margin:0 0 6px">County gates</h2>${s.gates.n ? `<p class="small">${s.gates.n} cited rule nodes for ${esc(s.county)} County; ${s.gates.unverified} not yet verified.</p><ul class="t small">${s.gates.load_bearing.map(g => `<li><span class="mono">${esc(g.path)}</span>${g.place ? `, ${esc(g.place)}` : ''}${g.value == null ? '' : ` = ${esc(String(g.value).slice(0, 50))}`} <span class="mute">(${esc(g.status || '—')}, as of ${esc(g.as_of || '—')})</span></li>`).join('')}</ul>` : `<p class="small mute">${esc(s.gates.note || '')}</p>`}</div>
    </div>
  </div>`;
  api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/aerial.json`).then(a => { const card = $('#aerialCard'); if (!card || !a || !a.aerial) return;
    const img = $('#aerialImg'); img.alt = a.alt; img.src = a.url; $('#aerialCap').textContent = `NAIP ${a.aerial.date} at ${a.aerial.gsd_m} m, about ${fmt(a.aerial.side_m)} m across; the yellow circle is the parcel's own area on its centroid${a.aerial.outline ? ', the cyan line the parcel\'s outline from TxGIO\'s StratMap layer' : ''} — what the camera saw that day, not a survey. USDA, public domain, via the Planetary Computer.`; card.hidden = false; loadChanges(s);
    api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/outline.json?fetch=0`).then(o => { if (!o || !o.outline || !o.facts.length) return; linesAgain(o); const ul = document.createElement('ul'); ul.className = 't'; ul.id = 'outlineFacts';
      ul.innerHTML = o.facts.map(t => `<li><span class="tier fact">Verified fact<span class="sr">: </span></span>${esc(t)}</li>`).join(''); card.appendChild(ul); loadGeometry(s); }).catch(() => {}); }).catch(() => {});
  if (!keptBack(s)) {
    loadVerify(s, t);
    loadResearch(s, t);
    loadAcquisition(s, t);
    loadRoom(s);
    loadMarket(s);
  }
  $('#fDeal').onchange = () => { const dev = $('#fDeal').value === 'develop'; $('#fHold').value = dev ? 3 : 24; $('#fHold').previousSibling.textContent = dev ? 'Hold after stabilisation (years) ' : 'Hold (months) '; $('#fLtc').value = dev ? 0.55 : 0; $('#fRate').value = dev ? 0.085 : 0.09;
    for (const i of [$('#fHold'), $('#fLtc'), $('#fRate')]) i.defaultValue = i.value; };     // (nobody typed those)
  $('#feasForm').onsubmit = e => { e.preventDefault(); worked(e.target); runFeasibility(s, t); };
  $('#scenForm').onsubmit = e => { e.preventDefault(); worked(e.target); loadSiteScenarios(s, t); };
  $('#useSel').onchange = () => { location.hash = siteHash(s.county, s.apn, {use: $('#useSel').value}); };
  $('#btnReport').onclick = press(async (own, b) => { b.textContent = 'Writing the memo…';
    try { const r = await api('/api/reports', {body: {county: s.county, apn: s.apn, strategy: strat ? 'develop_and_sell_lots' : undefined, use: t.use, load_mw: t.load_mw, water_afy: t.water_afy, acres_min: t.acres ? t.acres[0] : undefined, acres_max: t.acres ? t.acres[1] : undefined, site_id: (s.pipeline || [])[0]?.id, project_id: (s.pipeline || [])[0]?.project_id,
      rank: LAST?.tier1.find(x => x.county === s.county && x.apn === s.apn)?.rank, top_pct: LAST?.tier1.find(x => x.county === s.county && x.apn === s.apn)?.top_pct, funnel: LAST ? {analysed: LAST.analysed} : null}});
      toast(`Memo ready in ${r.seconds}s`); window.open(r.url, '_blank'); } finally { b.textContent = 'Generate Report'; } });
  $('#btnProperty').onclick = press((own, b) => propertyReport(s, b));
  const add = () => pickProject(async pid => { const r = await api(`/api/projects/${pid}/sites`, {body: {sites: [{county: s.county, apn: s.apn, how: 'site page'}]}}); toast(r.added ? 'Added to the project' : 'Already in that project'); }, null, own => own.done(() => {}, true));
  $('#btnSave').onclick = add; $('#btnProject').onclick = add;
  // a note from the page people actually read, not only from the board's card drawer
  if ($('#noteCard')) {
    const sidNote = (s.pipeline || [])[0].id;
    const notes = async () => { try { const r = await api(`/api/sites/${sidNote}`, {quiet: true}); const ns = (r.events || []).filter(e => e.kind === 'note').slice(0, 5);
        $('#sNoteList').innerHTML = ns.length ? `<h3 style="margin:0 0 4px">Lately</h3>` + ns.map(e => `<p class="small" style="margin:2px 0"><span class="mute">${when(e.at)} ${esc(e.user || '')}</span> — ${esc(e.text)}</p>`).join('') : '<p class="mute small" style="margin:0">No note on this parcel yet.</p>'; } catch (e) { /* the card still takes a note */ } };
    $('#noteCard').addEventListener('toggle', () => { if ($('#noteCard').open && !$('#noteCard').dataset.loaded) { $('#noteCard').dataset.loaded = '1'; notes(); } });
    $('#sNoteGo').onclick = press(async () => { const box = $('#sNote'), n = box.value.trim(); if (!n) { toast('Say what you learned first.'); return; }
      await api(`/api/sites/${sidNote}`, {method: 'PATCH', body: {note: n}}); toast('Note added'); if (box.value.trim() === n) box.value = ''; if (box.isConnected) notes(); });
  }
  $('#btnCompare').onclick = () => { const l = store.get('compare', []); if (!l.some(x => x.county === s.county && x.apn === s.apn)) l.push({county: s.county, apn: s.apn, ...targetOf(t), strategy: strat ? 'develop_and_sell_lots' : undefined}); store.set('compare', l.slice(-6)); location.hash = '#/compare'; };
  $('#btnGis').onclick = () => download('/api/export', {format: $('#gisFmt').value, rows: [{county: s.county, apn: s.apn, lon: s.lon, lat: s.lat, acres: s.acres, readiness: s.readiness, verdict: s.verdict, components: s.components, reasons: s.reasons, highlights: s.facts.slice(0, 6), penalties: s.penalties}]}, `acre-${s.county}-${s.apn}`);
  $('#btnShare').onclick = async () => { const link = location.origin + location.pathname + siteHash(s.county, s.apn, t); try { await navigator.clipboard.writeText(link); toast('Link copied — it opens this parcel scored for the same target. Teammates in this workspace can open it; for someone outside, generate a report and share its link.'); } catch (e) { toast(link); } };
}

/* The property report. The first one after a start takes up to a minute, and a browser lets a page open a tab only right after the click:
   so the tab is opened first and led to the report once it is written. Where the browser opens none, a link beside the button does. */
const PROPERTY_REPORT = 'The tract in plain words, from public records: no score, no price and nothing you have on file, so you can hand it to a developer or a lender';
async function propertyReport(s, b) {
  const word = b.textContent, tab = window.open('', '_blank'), pl = (s.pipeline || [])[0] || {};
  if (tab) { tab.document.title = 'Property report'; tab.document.body.textContent = 'Writing the property report. The first one after a start can take a minute.'; }
  b.textContent = 'Writing the report…';
  try { const r = await api('/api/reports/property', {body: {county: s.county, apn: s.apn, site_id: pl.id}}); toast(`Property report ready in ${r.seconds}s`);
    if (tab && !tab.closed) tab.location = r.url;
    else if (!tab && b.isConnected) { $('#propertyLink')?.remove(); b.insertAdjacentHTML('afterend', `<a id="propertyLink" class="ul" style="padding:6px 8px" href="${esc(r.url)}" target="_blank">Open the property report</a>`); } }
  catch (e) { if (tab) tab.close(); throw e; } finally { b.textContent = word; }
}

// What an outside consultant is not told (guest.py): no card may say of it that there is nothing on file. Answers whether the tract is on none of their projects; one sentence then stands for all that the client has on file for it.
function keptBack(s) {
  const why = s.kept_back && s.kept_back.file;
  if (s.kept_back) ['#kbCard', ...(why ? ['#researchCard', '#acqCard', '#roomCard'] : [])].forEach(c => { if ($(c)) $(c).hidden = true; });
  if (why) $('#verifyCard').innerHTML = `<h2 id="verifyH" style="margin:0 0 6px">On file with the client</h2><p class="small mute">${sentence(why)}</p>`;
  return !!why;
}
const sentence = t => esc(t.charAt(0).toUpperCase() + t.slice(1)) + '.';
const keptMemos = k => k && k.memos ? `<p class="small mute">${k.memos} memo${k.memos === 1 ? ' is' : 's are'} not listed: ${k.memos === 1 ? 'it has' : 'they have'} no copy for outside consultants. Ask the client for ${k.memos === 1 ? 'a new one' : 'new ones'}.</p>` : '';

/* -------------------------------------------------------------- knowledge --- */
const knRng = (r, unit) => r ? (r[0] === r[1] ? `${fmt(r[0])} ${unit}` : `${fmt(r[0])}–${fmt(r[1])} ${unit}`) : '';
function knAuthRows(list) {
  return list.map(a => `<tr><td><b>${esc(a.authority)}</b><div class="mute">${esc(a.label)}${a.counties && a.counties.length ? ' · ' + esc(a.counties.join(', ')) : ''}${a.pooled ? ' · pooled' : ''}</div></td><td class="n">${a.n}</td><td class="n">${a.median_days != null ? fmt(a.median_days) : '—'}${a.days_range && a.days_range[0] !== a.days_range[1] ? `<div class="mute">${fmt(a.days_range[0])}–${fmt(a.days_range[1])}</div>` : ''}</td>
    <td>${[knRng(a.mw, 'MW'), knRng(a.afy, 'AF/yr'), knRng(a.gpd, 'gpd'), a.stations && a.stations.length ? 'at ' + esc(a.stations.join(', ')) : '', a.in_service && a.in_service.length ? 'in service ' + esc(a.in_service.join(', ')) : '', a.processes && a.processes.length ? esc(a.processes.join('; ')) : '', a.permits && a.permits.length ? esc(a.permits.join('; ')) : ''].filter(Boolean).join(' · ') || '—'}</td><td class="small">${esc(a.last || '')}</td></tr>`).join('');
}
function knCountyCard(c, pooled) {
  const pr = Object.entries(c.prices || {}); const du = Object.entries(c.durations || {});
  const few = n => n == null ? 'under 3' : n;                // (the pool tells no count under that many)
  const none = t => `<span class="mute">${pooled ? 'under 3 of each kind' : t}</span>`;
  return `<div class="card"><h3 style="margin:0 0 4px">${esc(c.county)} County ${pooled ? '<span class="pill stage">pooled</span>' : ''}</h3><p class="small mute">${c.n} entr${c.n === 1 ? 'y' : 'ies'}${c.parcels != null ? ` on ${c.parcels} parcel${c.parcels === 1 ? '' : 's'}` : ''} · ${few(c.responses)} answer${c.responses === 1 ? '' : 's'} from authorities · ${few(c.research)} verified lookup${c.research === 1 ? '' : 's'}</p>
    <div class="kv small">
      <div>Offers</div><div>${few(c.offers.accepted)} accepted${c.offers.median_accepted_per_acre ? ` at a median ${money(c.offers.median_accepted_per_acre)}/ac (${money(c.offers.accepted_range[0])}–${money(c.offers.accepted_range[1])})` : ''} · ${few(c.offers.refused)} refused${c.offers.median_days != null ? ` · median ${fmt(c.offers.median_days)} days to an answer` : ''}</div>
      <div>Prices</div><div>${pr.length ? pr.map(([k, p]) => `${esc(k)}: ${p.n} at a median ${money(p.median_per_acre)}/ac`).join(' · ') : none('no market fact on file')}</div>
      <div>Outcomes</div><div>${few(c.outcomes.closed)} closed · ${few(c.outcomes.rejected)} rejected${c.outcomes.median_days_to_decision != null ? ` · median ${fmt(c.outcomes.median_days_to_decision)} days to the decision` : ''}${c.outcomes.reasons && c.outcomes.reasons.length ? `<div class="mute">why: ${c.outcomes.reasons.map(([r, n]) => `${esc(r)} ×${n}`).join('; ')}</div>` : ''}</div>
      <div>Durations</div><div>${du.length ? du.map(([w, d]) => `${esc(w)}: median ${fmt(d.median_days)} d (n=${d.n})`).join(' · ') : none('nothing timed yet')}</div>
      <div>Documents</div><div>${c.findings && c.findings.length ? c.findings.map(([l, n]) => `${esc(l)} ×${n}`).join(' · ') : none('no finding on file')}</div>
    </div></div>`;
}
async function knowledgeView() {
  const k = await api('/api/knowledge' + (ME.workspace.share_knowledge ? '?pooled=1' : ''));
  const own = k.own; const auths = Object.values(own.by_authority); const ctys = Object.values(own.by_county); const P = k.pooled;
  $('#view').innerHTML = `<div class="row"><h1 style="margin:0">Knowledge network</h1><span class="mute small">${k.n} entr${k.n === 1 ? 'y' : 'ies'} this workspace has learned by working its sites</span>
    ${['admin', 'analyst'].includes(ME.user.role) ? `<span class="right"></span><a class="sm" href="/api/knowledge/export?format=csv">Export CSV</a> <a class="sm" href="/api/knowledge/export?format=json">JSON</a>` : ''}</div>
    <p class="small">${Object.entries(own.kinds).map(([kind, n]) => `<span class="chip static">${esc(k.kinds[kind] || kind)} ${n}</span>`).join(' ') || '<span class="mute">Nothing yet — a verified answer, a decided offer, a rejected or closed site, a market fact, a document read or a task done becomes an entry.</span>'}</p>
    <h2 style="margin:14px 0 6px">By authority</h2>
    ${auths.length ? `<div class="tbl"><table class="small"><caption class="sr">Answers by authority</caption><thead><tr><th>Authority</th><th class="n">Answers</th><th class="n">Median days</th><th>What they said</th><th>Last</th></tr></thead><tbody>${knAuthRows(auths)}</tbody></table></div>` : '<p class="small mute">No verified answer from an authority yet. The Verification card records them.</p>'}
    <h2 style="margin:14px 0 6px">By county</h2>
    <div class="grid g2">${ctys.map(c => knCountyCard(c, false)).join('') || '<p class="small mute">Nothing by county yet.</p>'}</div>
    <h2 style="margin:18px 0 6px">The pooled network</h2>
    ${P ? `<p class="small mute">${P.workspaces} workspace${P.workspaces === 1 ? '' : 's'} share into the pool. Aggregates only, at ${k.pool_min} entries or more — never a parcel, a workspace, a name, a reason's text or one deal's price.</p>
      ${Object.keys(P.by_authority).length ? `<div class="tbl"><table class="small"><caption class="sr">Pooled answers by authority</caption><thead><tr><th>Authority</th><th class="n">Answers</th><th class="n">Median days</th><th>What they said</th><th>Last</th></tr></thead><tbody>${knAuthRows(Object.values(P.by_authority).map(a => ({...a, pooled: true})))}</tbody></table></div>` : '<p class="small mute">No authority reaches the pool\'s threshold yet.</p>'}
      <div class="grid g2" style="margin-top:8px">${Object.values(P.by_county).map(c => knCountyCard(c, true)).join('') || '<p class="small mute">No county reaches the pool\'s threshold yet.</p>'}</div>`
       : `<p class="small mute">This workspace does not share into the pooled network. Sharing sends county and authority aggregates only — counts, medians and ranges at ${k.pool_min} entries or more, never a parcel, a name, a reason's text or one deal's price — and opens the pool's aggregates to this workspace in return. <a class="ul" href="#/settings">Turn it on in Settings</a>.</p>`}`;
}

/* -------------------------------------------------------------- research --- */
const RSTATE = {unknown: 'stage', requested: 'inv', received: 'inv', verified: 'go'};
const rpill = st => `<span class="pill ${RSTATE[st] || 'stage'}">${esc(st)}</span>`;
async function loadResearch(s, t) {
  const card = $('#researchCard'); if (!card) return; const own = turnOf(card);
  let r; try { r = await api(apath(s) + '/research' + tq(t)); } catch (e) { if (own()) card.innerHTML = `<h2 id="researchH" style="margin:0 0 6px">Investigate</h2><p class="small mute">${esc(e.message)}</p>`; return; }
  if (!own()) return;
  const canEdit = ['admin', 'analyst'].includes(ME.user.role); const p = r.progress; const showAll = !!card.dataset.all;
  const rows = r.plan.filter(q => showAll || q.status !== 'verified');
  const row = q => `<tr data-key="${esc(q.key)}"><td>${rpill(q.status)}${q.basis ? `<div class="mute">${esc(q.basis)}</div>` : ''}</td><td><span class="up mute">${esc(q.component)}</span><div>${esc(q.question)}</div>${onFile(q, 'answer') ? `<div class="mute">Answer: ${esc(String(q.answer || NOT_SHOWN).slice(0, 200))}${q.source ? ` — ${esc(q.source)}` : onFile(q, 'source') ? ` — its source ${NOT_SHOWN}` : ''}</div>` : ''}</td><td>${esc(q.authority)}</td><td><span class="chip static">${esc(r.methods[q.method] || q.method)}</span><div class="mute">${esc(q.how || '')}</div></td>
    <td class="small">${q.request_kind ? `<button class="sm rverify">Verification card</button>` : q.research_id ? (canEdit ? `${q.status === 'unknown' ? `<button class="sm rgo" data-id="${q.research_id}" data-st="requested">Mark asked</button>` : ''}${q.status !== 'verified' ? `<button class="sm pri rans" data-id="${q.research_id}">Record the answer</button>` : `<button class="sm rgo" data-id="${q.research_id}" data-st="received">Reopen</button>`}` : '') : '<span class="mute">investigate to set it</span>'}</td></tr>`;
  card.innerHTML = `<h2 id="researchH" style="margin:0 0 6px">Investigate</h2>
    <p class="small mute">Every question the reads left open, with who answers it and how. A letter's state is the Verification card's; a lookup's or an order's is recorded here, verified when its source is named.</p>
    <p class="small"><b>${p.verified} of ${p.n} verified</b> · ${p.received} answered · ${p.requested} requested · ${p.unknown} unknown${p.n ? ` · ${p.pct}%` : ''}${p.not_shown ? ` · ${p.not_shown} more ${NOT_SHOWN}` : ''}</p>
    <div class="row">${canEdit ? `<button class="sm pri" id="invGo">Investigate site</button>` : ''}<label class="small"><input type="checkbox" id="invAll" ${showAll ? 'checked' : ''}> show verified</label></div>
    ${rows.length ? `<div class="tbl"><table class="small"><caption class="sr">Research plan for this parcel</caption><thead><tr><th>Status</th><th>Question</th><th>Who answers</th><th>How</th><th>Actions</th></tr></thead><tbody>${rows.map(row).join('')}</tbody></table></div>` : `<p class="small mute">Nothing open — every question ${p.not_shown ? 'listed ' : ''}is verified.</p>`}`;
  labelControls(card);
  $('#invAll').onchange = () => { card.dataset.all = $('#invAll').checked ? '1' : ''; loadResearch(s, t); };
  card.querySelectorAll('.rverify').forEach(b => b.onclick = () => { const v = $('#verifyCard'); if (v) { v.scrollIntoView({behavior: 'smooth', block: 'start'}); v.querySelector('h2')?.focus?.(); } });
  if (!canEdit) return;
  const reload = () => loadResearch(s, t);
  $('#invGo').onclick = press(async (own, b) => { b.textContent = 'Investigating…'; try { const x = await api(apath(s) + '/investigate' + tq(t), {body: {use: t.use}});
    toast(`${x.questions} questions: ${x.letters_drafted.length} letter${x.letters_drafted.length === 1 ? '' : 's'} drafted, ${x.tasks_set} task${x.tasks_set === 1 ? '' : 's'} set${x.already ? `, ${x.already} already in hand` : ''}`, 6000); own.done(() => { reload(); loadVerify(s, t); loadAcquisition(s, t); }, true); } finally { b.textContent = 'Investigate site'; } });
  card.querySelectorAll('.rgo').forEach(b => b.onclick = press(async own => { await api(`/api/research/${b.dataset.id}`, {method: 'PATCH', body: {status: b.dataset.st, was: r.plan.find(x => x.research_id === +b.dataset.id)?.row_status}}); own.done(reload); }));
  card.querySelectorAll('.rans').forEach(b => b.onclick = () => {
    const q = r.plan.find(x => x.research_id === +b.dataset.id);
    openDrawer(`<h2 style="margin-top:0">Record the answer</h2><p class="small">${esc(q.question)}</p><p class="small mute">${esc(q.authority)} — ${esc(q.how || '')}</p>
      <label class="small mute">The answer</label><textarea id="ra" style="width:100%;min-height:120px">${esc(q.answer || '')}</textarea>${keptNote(q, 'answer')}
      <label class="small mute" style="display:block;margin-top:8px">The source (the document, the office, the person, the date) — needed to verify</label><input id="rsrc" value="${esc(q.source || '')}" style="width:100%">${keptNote(q, 'source')}
      <label class="small" style="display:block;margin-top:8px"><input type="checkbox" id="rver" ${q.status === 'received' && (q.source || (q.left_out || []).includes('source')) ? 'checked' : ''}> Verified — the source is on file</label>
      <div style="margin-top:10px"><button class="pri sm" id="rsave">Save</button></div>`);
    $('#rsave').onclick = press(async own => { const verify = $('#rver').checked, send = x => api(`/api/research/${q.research_id}`, {method: 'PATCH', body: {...x, ...(verify ? {seen: q.updated} : {})}});
      const body = {answer: unlessLeft(q, 'answer', $('#ra').value), source: unlessLeft(q, 'source', $('#rsrc').value)};
      if (q.row_status !== 'received' && q.row_status !== 'verified') { body.status = 'received'; }
      if (anySent(body)) asFiled(q, await send(body), 'row_status');                 // (the second save may be refused, for want of a source, and pressed again)
      if (verify) await send({status: 'verified'});
      toast(verify ? 'Verified' : 'Answer recorded'); own.done(reload, true); }); });
}

/* ----------------------------------------------------------- acquisition --- */
const OSTATE = {draft: 'stage', sent: 'inv', countered: 'inv', accepted: 'go', rejected: 'nogo', expired: 'stage', withdrawn: 'stage'};
const opill = st => `<span class="pill ${OSTATE[st] || 'stage'}">${esc(st)}</span>`;
const apath = s => `/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}`;
async function loadAcquisition(s, t) {
  const card = $('#acqCard'); if (!card) return; const own = turnOf(card);
  if (ME.user.role === 'external') { card.innerHTML = `<h2 id="acqH" style="margin:0 0 6px">Acquisition</h2><p class="small mute">The negotiation is the client's; the pipeline stage above is what a consultant sees.</p>`; return; }
  let a; try { a = await api(apath(s) + '/acquisition' + tq(t), {quiet: true}); } catch (e) { if (!own()) return; if (typed(card)) { toast(e.message, 5000); return; } card.innerHTML = `<h2 id="acqH" style="margin:0 0 6px">Acquisition</h2><p class="small mute">${esc(e.message)}${ME.user.role === 'external' ? ' — the negotiation is the client\'s; the pipeline stage above is what a consultant sees.' : ''}</p>`; return; }
  if (!own()) return;
  const canEdit = ['admin', 'analyst'].includes(ME.user.role); const h = a.history; const sg = a.suggested; const byId = {}; a.offers.forEach(o => byId[o.id] = o);
  const cname = id => { const c = a.contacts.find(x => x.id === id); return c ? c.name : ''; };
  const row = o => `<tr data-id="${o.id}"><td class="n">${h.rounds.find(r => r.id === o.id)?.round || ''}</td><td>${esc(a.kinds[o.kind] || o.kind)}<div class="mute small">${o.direction === 'out' ? 'ours' : 'theirs'}${o.contact_id ? ' · ' + esc(cname(o.contact_id)) : ''}${o.parent_id ? ` · answers #${byId[o.parent_id] ? h.rounds.find(r => r.id === o.parent_id)?.round : o.parent_id}` : ''}</div></td><td class="n"><b>${money(o.price)}</b>${o.per_acre ? `<div class="mute small">${money(o.per_acre)}/ac</div>` : ''}</td><td>${opill(o.status)}</td><td class="small">${o.sent_at ? day(o.sent_at) : day(o.created)}${o.expires_at && ['sent', 'countered'].includes(o.status) ? `<div class="mute">expires ${day(o.expires_at)}</div>` : ''}${o.responded_at ? `<div class="mute">answered ${day(o.responded_at)}</div>` : ''}</td>
    <td class="small">${o.has_letter ? `<a class="ul" href="/api/offers/${o.id}/letter">Letter</a> ` : ''}${canEdit ? ({
      draft: `<button class="sm oedit" data-id="${o.id}">Edit</button><button class="sm pri ogo" data-id="${o.id}" data-st="sent">Mark sent</button><button class="sm ogo" data-id="${o.id}" data-st="withdrawn">Withdraw</button>`,
      sent: o.direction === 'out' ? `<button class="sm pri ocounter" data-id="${o.id}">Record their counter</button><button class="sm ogo" data-id="${o.id}" data-st="accepted">Accepted</button><button class="sm ogo" data-id="${o.id}" data-st="rejected">Rejected</button><button class="sm ogo" data-id="${o.id}" data-st="expired">Expired</button><button class="sm ogo" data-id="${o.id}" data-st="withdrawn">Withdraw</button>`
                                  : `<button class="sm pri orespond" data-id="${o.id}">Respond</button><button class="sm ogo" data-id="${o.id}" data-st="accepted">Accept their figure</button><button class="sm ogo" data-id="${o.id}" data-st="rejected">Reject</button>`,
      countered: `<button class="sm ogo" data-id="${o.id}" data-st="withdrawn">Withdraw</button>`,
      accepted: `<button class="sm ogo" data-id="${o.id}" data-st="withdrawn">Withdraw</button>`,
      rejected: `<button class="sm ogo" data-id="${o.id}" data-st="draft">Reopen</button>`, expired: `<button class="sm ogo" data-id="${o.id}" data-st="draft">Reopen</button>`, withdrawn: `<button class="sm ogo" data-id="${o.id}" data-st="draft">Reopen</button>`}[o.status] || '') : ''}</td></tr>`;
  const live = a.offers.filter(o => o.status !== 'withdrawn'); const gone = a.offers.length - live.length;
  const tRow = k => `<li class="${k.overdue ? 'overdue' : ''}${k.done_at ? ' done' : ''}"><label class="row small"><input type="checkbox" class="tdone" data-id="${k.id}" ${k.done_at ? 'checked' : ''} ${canEdit ? '' : 'disabled'}> <span>${esc(k.title)}</span><span class="mute">${k.due_at ? (k.overdue ? 'overdue · ' : 'due ') + dueDay(k.due_at) : 'no date'}${k.assignee ? ' · ' + esc(k.assignee) : ''}</span>${canEdit ? `<button class="sm tdel right" data-id="${k.id}" aria-label="Remove task ${esc(k.title)}">×</button>` : ''}</label></li>`;
  const openT = a.tasks.filter(k => !k.done_at); const doneT = a.tasks.filter(k => k.done_at);
  rewrite(card, `<h2 id="acqH" style="margin:0 0 6px">Acquisition</h2>
    <p class="small mute">The deal on this parcel: the letters, the counters, the people, the calls and the deadlines. Names and addresses stay in this workspace — the memo and every export carry the figures and the dates only.</p>
    ${h.n ? `<p class="small">${h.our_last ? `<b>Ours:</b> ${money(h.our_last.price)}${h.our_last.per_acre ? ` (${money(h.our_last.per_acre)}/ac)` : ''} ${opill(h.our_last.status)} ${esc(h.our_last.date)}` : ''}${h.their_last ? ` · <b>Theirs:</b> ${money(h.their_last.price)} ${esc(h.their_last.date)}` : ''}${h.gap != null ? ` · <b>gap</b> ${money(h.gap)} (${h.gap_pct > 0 ? '+' : ''}${Math.round(h.gap_pct * 100)}%)` : ''} · ${h.n} round${h.n === 1 ? '' : 's'} over ${h.days || 0} day${h.days === 1 ? '' : 's'}${h.accepted ? ` · <span class="pill go">accepted at ${money(h.accepted.price)}</span>` : ''}</p>
    <div class="tbl"><table class="small"><caption class="sr">Offers and counters on this parcel</caption><thead><tr><th class="n">#</th><th>Letter</th><th class="n">Price</th><th>Status</th><th>Date</th><th>Actions</th></tr></thead><tbody>${live.map(row).join('')}</tbody></table></div>${gone ? `<p class="small mute">${gone} withdrawn</p>` : ''}` : '<p class="small mute">No offer on file for this parcel yet.</p>'}
    ${sg.price ? `<h3 style="margin:10px 0 4px">Opening the evidence supports</h3><p class="small"><span class="tier est">Acre estimate<span class="sr">: </span></span><b>${money(sg.price)}</b>${sg.per_acre ? ` (${money(sg.per_acre)}/ac)` : ''} · earnest ${money(sg.earnest)} · option ${money(sg.option_fee)} · ${sg.feasibility_days} days' feasibility · closing ${sg.closing_days} days after${sg.walk_away ? ` · walk-away ${money(sg.walk_away)}` : ''}</p>${sg.lines.map(l => `<p class="small mute" style="margin:2px 0">${esc(l)}</p>`).join('')}${sg.over_ceiling ? '<p class="small"><span class="pill inv">over the ceiling</span> the market\'s figure is above what the program can pay</p>' : ''}
      ${canEdit ? `<div class="row" style="margin-top:6px"><button class="sm pri odraft" data-kind="loi">Draft the LOI</button><button class="sm odraft" data-kind="offer">Draft an offer</button></div>` : ''}` : `<p class="small mute">${esc(sg.why_none || '')}</p>`}
    <h3 style="margin:10px 0 4px">Deadlines${openT.length ? ` <span class="mute small">${openT.length} open${h.overdue ? `, <span class="overdue">${h.overdue} overdue</span>` : ''}</span>` : ''}</h3>
    ${a.tasks.length ? `<ul class="t" id="taskList">${openT.map(tRow).join('')}${doneT.length ? `<li class="small mute">${doneT.length} done</li>` : ''}</ul>` : '<p class="small mute">No deadline yet — a sent letter sets its own.</p>'}
    ${canEdit ? `<form id="taskForm" class="row" aria-label="Add a task"><input id="tkTitle" placeholder="A task" style="flex:1;min-width:160px" required><input id="tkDue" type="date" aria-label="Due date"><select id="tkKind" aria-label="Kind">${Object.entries(a.task_kinds).map(([k, l]) => `<option value="${k}" ${k === 'custom' ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select><button class="sm" type="submit">Add</button></form>` : ''}
    <h3 style="margin:10px 0 4px">People <span class="mute small">workspace only — never in the memo or an export</span></h3>
    ${a.contacts.length ? `<ul class="t small" id="ctList">${a.contacts.map(c => `<li data-id="${c.id}"><span class="pill stage">${esc(a.roles[c.role] || c.role)}</span> <b>${esc(c.name)}</b>${c.org ? ' · ' + esc(c.org) : ''}${c.email ? ` · <a class="ul" href="mailto:${esc(c.email)}">${esc(c.email)}</a>` : ''}${c.phone ? ' · ' + esc(c.phone) : ''}${c.address ? `<div class="mute">${esc(c.address)}</div>` : ''}${c.notes ? `<div class="mute">${esc(c.notes)}</div>` : ''}${canEdit ? ` <button class="sm cdel" data-id="${c.id}" aria-label="Remove ${esc(c.name)}">×</button>` : ''}</li>`).join('')}</ul>` : '<p class="small mute">No contact on file. The owner of record\'s name is on the county\'s roll, not in Acre; add it here once you have it.</p>'}
    ${canEdit ? `<form id="ctForm" class="row" aria-label="Add a contact"><select id="ctRole" aria-label="Role">${Object.entries(a.roles).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join('')}</select><input id="ctName" placeholder="Name" required style="width:150px"><input id="ctOrg" placeholder="Organisation" style="width:140px"><input id="ctEmail" placeholder="Email" type="email" style="width:160px"><input id="ctPhone" placeholder="Phone" style="width:110px"><button class="sm" type="submit">Add</button></form>` : ''}
    <h3 style="margin:10px 0 4px">Communications${a.comms.length ? ` <span class="mute small">${a.comms.length}</span>` : ''}</h3>
    ${a.comms.length ? `<ul class="t small" id="cmList">${a.comms.slice(0, 12).map(c => `<li data-id="${c.id}"><span class="mute">${day(c.at)}</span> <b>${esc(c.kind)}${c.direction ? ' ' + c.direction : ''}</b>${c.contact_id ? ' · ' + esc(cname(c.contact_id)) : ''} — ${esc(c.summary)}${c.user ? ` <span class="mute">(${esc(c.user)})</span>` : ''}${canEdit ? ` <button class="sm cmdel" data-id="${c.id}" aria-label="Remove entry">×</button>` : ''}</li>`).join('')}</ul>` : '<p class="small mute">Nothing logged yet.</p>'}
    ${canEdit ? `<form id="cmForm" class="row" aria-label="Log a communication"><select id="cmKind" aria-label="Kind">${a.comm_kinds.map(k => `<option value="${k}">${k}</option>`).join('')}</select><select id="cmDir" aria-label="Direction"><option value="out">out</option><option value="in">in</option><option value="">—</option></select><select id="cmWho" aria-label="With whom"><option value="">anyone</option>${a.contacts.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select><input id="cmSum" placeholder="What was said, in a line" style="flex:1;min-width:180px" required><button class="sm" type="submit">Log</button></form>` : ''}`);
  labelControls(card);
  const reload = () => loadAcquisition(s, t);
  card.querySelectorAll('.tdone').forEach(b => b.onchange = press(async own => { await api(`/api/tasks/${b.dataset.id}`, {method: 'PATCH', body: {done: b.checked}}); own.done(reload); }));
  if (!canEdit) return;
  card.querySelectorAll('.ogo').forEach(b => b.onclick = press(async own => { const st = b.dataset.st; await api(`/api/offers/${b.dataset.id}`, {method: 'PATCH', body: {status: st}}); toast(`Now ${st}`); own.done(reload, ['sent', 'accepted'].includes(st)); }));
  const conOpts = (chosen) => sg.contingencies.map(c => `<label class="small" style="display:block"><input type="checkbox" class="ocon" value="${esc(c.key)}" ${chosen.includes(c.key) ? 'checked' : ''}> <b>${esc(c.label)}</b> — ${esc(c.why)}</label>`).join('');
  const whoOpts = (sel) => `<option value="">— no contact yet —</option>` + a.contacts.map(c => `<option value="${c.id}" ${c.id === sel ? 'selected' : ''}>${esc(c.name)} (${esc(a.roles[c.role] || c.role)})</option>`).join('');
  const drawerForm = (title, o, fields) => openDrawer(`<h2 style="margin-top:0">${esc(title)}</h2><form id="oForm" class="grid" style="gap:8px">${fields}<div class="row"><button class="pri sm" type="submit">Save</button></div></form>`);
  const numField = (id, label, v, step = 1000) => `<label class="small">${label}<input id="${id}" type="number" step="any" data-step="${step}" min="0" value="${v == null ? '' : Math.round(v * 100) / 100}" style="width:100%"></label>`;
  card.querySelectorAll('.odraft').forEach(b => b.onclick = () => {
    const kind = b.dataset.kind;
    drawerForm(kind === 'loi' ? 'Draft the letter of intent' : 'Draft the offer to purchase', null,
      `${numField('oPrice', 'Price $', sg.price)}${numField('oAcres', 'Acres (the price is per acre on the survey)', sg.acres, 0.1)}${numField('oEarnest', 'Earnest money $', sg.earnest)}${numField('oOption', 'Termination-option fee $', sg.option_fee, 500)}
       <div class="row">${numField('oFeas', 'Feasibility (days)', sg.feasibility_days, 1)}${numField('oClose', 'Closing after (days)', sg.closing_days, 1)}${numField('oExp', 'Open for (business days)', sg.expires_days, 1)}</div>
       <label class="small">To (the contact the letter addresses)<select id="oWho">${whoOpts(null)}</select></label><label class="small">Buyer, as signed<input id="oBuyer" value="${esc(a.buyer)}" style="width:100%"></label>
       <div class="small"><b>Conditions</b> — from the site's facts; untick what the contract will not carry</div>${conOpts(sg.contingencies.map(c => c.key))}<label class="small">Note (carried into the response letters)<input id="oNote" style="width:100%"></label>`);
    $('#oForm').onsubmit = press(async own => {
      const r = await api(apath(s) + '/offers' + tq(t), {body: {kind, direction: 'out', price: +$('#oPrice').value, acres: +$('#oAcres').value || null, earnest: +$('#oEarnest').value, option_fee: +$('#oOption').value, feasibility_days: +$('#oFeas').value, closing_days: +$('#oClose').value, expires_days: +$('#oExp').value,
        contact_id: $('#oWho').value ? +$('#oWho').value : null, buyer: $('#oBuyer').value, note: $('#oNote').value, contingencies: [...document.querySelectorAll('.ocon:checked')].map(x => x.value), use: t.use}});
      toast(`Draft saved at ${money(r.price)}`); own.done(reload); }); });
  card.querySelectorAll('.oedit').forEach(b => b.onclick = press(async () => {
    const o = byId[+b.dataset.id], mine = nextSheet(); let letter; try { const l = await api(`/api/offers/${o.id}/letter`, {raw: true}); if (!l.ok) throw l; letter = await l.text(); } catch (e) { toast('The letter could not be read: open the form again', 5000); return; }   // (the form saves the letter it holds: opened without it, it would save an empty one)
    if (!mine()) return;
    drawerForm(`Edit ${(a.kinds[o.kind] || o.kind).toLowerCase()} #${h.rounds.find(r => r.id === o.id)?.round || ''}`, o,
      `${numField('oPrice', 'Price $', o.price)}${numField('oAcres', 'Acres', o.acres, 0.1)}${numField('oEarnest', 'Earnest money $', o.earnest)}${numField('oOption', 'Termination-option fee $', o.option_fee, 500)}
       <div class="row">${numField('oFeas', 'Feasibility (days)', o.feasibility_days, 1)}${numField('oClose', 'Closing after (days)', o.closing_days, 1)}${numField('oExp', 'Open for (business days)', o.expires_days, 1)}</div>
       <label class="small">To<select id="oWho">${whoOpts(o.contact_id)}</select></label><label class="small">Note<input id="oNote" value="${esc(o.note || '')}" style="width:100%"></label>
       <label class="small">The letter (edit freely; the terms above are the record)<textarea id="oLetter" style="width:100%;min-height:260px;font-family:ui-monospace,monospace">${esc(letter)}</textarea></label>`);
    $('#oForm').onsubmit = press(async own => {
      await api(`/api/offers/${o.id}`, {method: 'PATCH', body: {price: +$('#oPrice').value, acres: +$('#oAcres').value || null, earnest: +$('#oEarnest').value, option_fee: +$('#oOption').value, feasibility_days: +$('#oFeas').value, closing_days: +$('#oClose').value, expires_days: +$('#oExp').value,
        contact_id: $('#oWho').value ? +$('#oWho').value : null, note: $('#oNote').value, letter: $('#oLetter').value}});
      toast('Draft saved'); own.done(reload); }); }));
  const counterDrawer = (parent, direction) => {
    drawerForm(direction === 'in' ? `Record their counter to ${money(parent.price)}` : `Respond to their ${money(parent.price)}`, parent,
      `${numField('oPrice', direction === 'in' ? 'Their price $' : 'Our price $', direction === 'in' ? '' : (h.our_last ? h.our_last.price : sg.price))}<label class="small">${direction === 'in' ? 'From' : 'To'}<select id="oWho">${whoOpts(parent.contact_id)}</select></label><label class="small">Note (${direction === 'in' ? 'their other terms' : 'what else changed'})<input id="oNote" style="width:100%"></label>`);
    $('#oForm').onsubmit = press(async own => {
      const r = await api(apath(s) + '/offers' + tq(t), {body: {kind: 'counter', direction, parent_id: parent.id, price: +$('#oPrice').value, contact_id: $('#oWho').value ? +$('#oWho').value : null, note: $('#oNote').value, buyer: a.buyer, use: t.use}});
      toast(direction === 'in' ? `Counter recorded at ${money(r.price)}` : `Response drafted at ${money(r.price)} — mark it sent when it goes`); own.done(reload); }); };
  card.querySelectorAll('.ocounter').forEach(b => b.onclick = () => counterDrawer(byId[+b.dataset.id], 'in'));
  card.querySelectorAll('.orespond').forEach(b => b.onclick = () => counterDrawer(byId[+b.dataset.id], 'out'));
  $('#taskForm').onsubmit = press(async own => { await api(apath(s) + '/tasks', {body: {title: $('#tkTitle').value, due_at: $('#tkDue').value || null, kind: $('#tkKind').value}}); own.done(reload); });
  card.querySelectorAll('.tdel').forEach(b => b.onclick = press(async own => { await api(`/api/tasks/${b.dataset.id}`, {method: 'DELETE'}); own.done(reload); }));
  $('#ctForm').onsubmit = press(async own => { await api(apath(s) + '/contacts', {body: {role: $('#ctRole').value, name: $('#ctName').value, org: $('#ctOrg').value, email: $('#ctEmail').value, phone: $('#ctPhone').value}}); own.done(reload); });
  card.querySelectorAll('.cdel').forEach(b => b.onclick = press(async own => { await api(`/api/contacts/${b.dataset.id}`, {method: 'DELETE'}); own.done(reload); }));
  $('#cmForm').onsubmit = press(async own => { const direction = $('#cmDir').value; await api(apath(s) + '/comms', {body: {kind: $('#cmKind').value, direction, contact_id: $('#cmWho').value ? +$('#cmWho').value : null, summary: $('#cmSum').value}}); toast('Logged'); own.done(reload, direction === 'out'); });
  card.querySelectorAll('.cmdel').forEach(b => b.onclick = press(async own => { await api(`/api/comms/${b.dataset.id}`, {method: 'DELETE'}); own.done(reload); }));
}

/* ------------------------------------------------------------ data room --- */
const SEV = {blocking: 'nogo', material: 'inv', minor: 'stage', good: 'go'};
// what a paper names and the reader did not count: each with its sentence, since a reader can take one the wrong way
const namedOnly = d => (d.passed || []).length ? `<details class="small passed"><summary>Named, and not counted as a finding (${d.passed.length})</summary><p class="mute" style="margin:4px 0">The reader takes it that the paper denies these, or only says what was looked for. Read each sentence before you rely on that.</p><ul class="t small">${d.passed.map(f => `<li>${esc(f.label)}${f.count > 1 ? ` <span class="mute">×${f.count}</span>` : ''}<div class="mute" style="margin-left:8px">“${esc(f.excerpt)}”</div></li>`).join('')}</ul></details>` : '';
async function loadRoom(s) {
  const card = $('#roomCard'); if (!card) return; const own = turnOf(card);
  let r; try { r = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/documents`); } catch (e) { if (!own()) return; if (typed(card)) { toast(e.message, 5000); return; } card.innerHTML = `<h2 id="roomH" style="margin:0 0 6px">Data room</h2><p class="small mute">${esc(e.message)}</p>`; return; }
  if (!own()) return;
  const canEdit = ['admin', 'analyst'].includes(ME.user.role); const K = r.kinds;
  rewrite(card, `<h2 id="roomH" style="margin:0 0 6px">Data room</h2>
    <p class="small mute">The papers a deal produces — the title commitment, the survey, the Phase I, the geotechnical, the letters — read for the easements, the reservations, the liens, the conditions and the refusals in them. ${pres() ? 'A finding alerts the team' : 'A finding moves the score and alerts the team'}; the excerpts stay in the room. ${r.summary ? '<b>' + esc(r.summary) + '</b>' : ''}</p>
    ${r.documents.length ? `<ul class="t" id="docList">${r.documents.map(d => `<li><div class="row"><b>${esc(K[d.kind] || d.kind)}</b><a class="small" href="/api/documents/${d.id}">${esc(d.name)}</a><span class="small mute">${fmt(d.size / 1024)} KB · ${when(d.uploaded)} · ${d.text_chars < 50 ? 'no text layer read' : fmt(d.text_chars) + ' characters read (' + esc(d.method) + ')'}</span></div>
      ${(d.findings || []).length ? `<ul class="t small">${d.findings.map(f => `<li><span class="pill ${SEV[f.severity] || 'stage'}">${esc(f.severity)}</span> ${esc(f.label)}${f.count > 1 ? ` <span class="mute">×${f.count}</span>` : ''}${f.excerpt ? `<div class="mute" style="margin-left:8px">${f.excerpt === NOT_SHOWN ? `its words ${NOT_SHOWN}` : `…${esc(f.excerpt)}…`}</div>` : ''}</li>`).join('')}</ul>` : d.not_shown ? '' : '<p class="small mute" style="margin:4px 0">nothing the reader flags</p>'}${d.not_shown ? `<p class="small mute" style="margin:4px 0">${d.not_shown} ${(d.findings || []).length ? 'more ' : ''}finding${d.not_shown === 1 ? '' : 's'} ${NOT_SHOWN}</p>` : ''}${namedOnly(d)}</li>`).join('')}</ul>` : '<p class="small mute">No document on file for this parcel yet.</p>'}
    ${canEdit ? `<form id="docForm" class="row" style="margin-top:8px" aria-label="Add a document"><label class="small">Kind <select id="docKind">${Object.entries(K).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label><label class="small"><span class="sr">File</span><input type="file" id="docFile" accept=".pdf,.txt,.docx,.md"></label><button class="pri sm" type="submit">Add to the room</button><span class="small mute">PDF, Word or text, up to 20 MB; read for its text, never rendered</span></form>` : ''}`);
  labelControls(card);
  if (!canEdit) return;
  $('#docForm').onsubmit = press(async own => { const f = $('#docFile').files[0], kind = $('#docKind').value; if (!f) { toast('Pick a file'); return; }
    if (f.size > 20 * 1024 * 1024) { toast('Files up to 20 MB', 4000); return; }
    const out = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/documents`, {body: {kind, name: f.name, content_b64: await base64Of(f)}});
    toast(out.findings.length || out.not_shown ? `Read: ${out.summary}` : 'Added — nothing the reader flags'); own.done(() => loadRoom(s), true); });
}

/* ------------------------------------------------------------ scenarios --- */
function renderScenario(out, r) {
  const b = r.base, v = r.variants[0]; const d = (a, c) => { const x = (c || 0) - (a || 0); return x === 0 ? '<span class="mute">±0</span>' : `<span class="${x > 0 ? 'ok' : 'warn'}">${x > 0 ? '+' : ''}${fmt(x)}</span>`; };
  const site = x => `<a href="#/site/${encodeURIComponent(x.county)}/${encodeURIComponent(x.apn)}">${esc(x.county)} ${esc(x.apn)}</a> <span class="small mute">${x.strategy_score != null ? `lots score ${fmt(x.strategy_score, 1)} · ${fmt(x.acres)} ac` : `${sc(x.readiness)} · ${esc(x.verdict || '')}`}</span>`;   // a strategy search names the score it ranks on
  out.innerHTML = `<p class="small"><b>${esc(v.label)}</b> against <b>${esc(b.label)}</b> · ${r.seconds}s</p>
    <div class="tbl"><table><thead><tr><th>Step</th><th class="n">As asked</th><th class="n">Scenario</th><th class="n">Change</th></tr></thead><tbody>
      ${[['Texas parcels analysed', 'analysed'], ['Meet the hard requirements', 'matched'], ['Qualified', 'qualified'], ['Tier 1', 'tier1']].map(([l, k]) => `<tr><td>${l}</td><td class="n">${fmt(b.counts[k])}</td><td class="n">${fmt(v.counts[k])}</td><td class="n">${d(b.counts[k], v.counts[k])}</td></tr>`).join('')}
      <tr><td>Target</td>${[b, v].map(x => `<td class="n small">${(b.top[0] || {}).strategy_score != null ? '' : `${fmt(x.target.load_mw)} MW · ${fmt(x.target.water_afy)} AF/yr · `}${fmt(x.target.acres[0])}–${fmt(x.target.acres[1])} ac${x.overrides && x.overrides.flood_max_pct != null ? ` · floodplain ≤ ${fmt(x.overrides.flood_max_pct)}%` : ''}</td>`).join('')}<td></td></tr></tbody></table></div>
    <div class="grid2" style="margin-top:8px"><div><h4 class="up">Enter Tier 1 (${v.entrants.length})</h4>${v.entrants.length ? `<ul class="t small">${v.entrants.slice(0, 10).map(x => `<li>${site(x)}</li>`).join('')}</ul>` : '<p class="small mute">none</p>'}</div>
      <div><h4 class="up">Leave Tier 1 (${v.leavers.length})</h4>${v.leavers.length ? `<ul class="t small">${v.leavers.slice(0, 10).map(x => `<li>${site(x)}</li>`).join('')}</ul>` : '<p class="small mute">none</p>'}</div></div>
    ${v.moved.length ? `<h4 class="up" style="margin-top:8px">Scores that moved (still Tier 1)</h4><ul class="t small">${v.moved.map(m => `<li><a href="#/site/${encodeURIComponent(m.county)}/${encodeURIComponent(m.apn)}">${esc(m.county)} ${esc(m.apn)}</a> ${sc(m.before)} → ${sc(m.after)} · ${esc(m.verdict || '')}</li>`).join('')}</ul>` : ''}
    <p class="small mute">${v.shared} of the base Tier 1 stay. ${v.note ? esc(v.note) : ''} Press Apply to work in this scenario: the tables, the memo and the exports then carry it, and a search saved from there is kept as you asked it.</p>`;
}
async function loadSiteScenarios(s, t) {
  const box = $('#scenOut'), own = turnOf(box); box.innerHTML = '<p class="small mute">Running the engine against each target…</p>';     // of two runs the last one asked for is shown
  const q = new URLSearchParams({use: t.use || ''}); if ($('#scMw').value.trim()) q.set('load_mw', $('#scMw').value); if ($('#scAf').value.trim()) q.set('water_afy', $('#scAf').value); if (t.acres) { q.set('acres_min', t.acres[0]); q.set('acres_max', t.acres[1]); }
  let r; try { r = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/scenarios.json?${q}`); } catch (e) { if (own()) box.innerHTML = `<p class="small warn">${esc(e.message)}</p>`; return; }
  if (!own()) return;
  const b = r.base_row || r.rows[0];
  box.innerHTML = `<div class="tbl"><table><thead><tr><th class="n">MW</th><th class="n">AF/yr</th><th class="n">Acre score</th><th>Verdict</th><th class="n">Power</th><th class="n">Water</th><th class="n">Dev.</th><th class="n">Budget</th><th class="n">Residual</th><th class="n">Open questions</th></tr></thead><tbody>
    ${r.rows.map(x => `<tr${x === b ? ' style="font-weight:600"' : ''}><td class="n">${fmt(x.load_mw)}</td><td class="n">${fmt(x.water_afy)}</td><td class="n">${sc(x.readiness)}${b && x !== b && x.readiness != null && b.readiness != null ? ` <span class="small ${x.readiness >= b.readiness ? 'ok' : 'warn'}">(${x.readiness - b.readiness >= 0 ? '+' : ''}${fmt(x.readiness - b.readiness, 1)})</span>` : ''}</td><td>${pill(x.verdict)}</td><td class="n">${sc(x.components.power)}</td><td class="n">${sc(x.components.water)}</td><td class="n">${sc(x.components.development)}</td><td class="n">${x.budget_total ? money(x.budget_total[0]) + '–' + money(x.budget_total[1]) : '—'}</td><td class="n">${x.residual ? money(x.residual[1]) : '—'}</td><td class="n">${x.confirm}${x.water_penalty ? ' <span class="small warn" title="' + esc(x.water_penalty) + '">water short</span>' : ''}</td></tr>`).join('')}</tbody></table></div>
    <p class="small mute">${esc(r.note)}</p>`;
}

/* --------------------------------------------------------- feasibility --- */
const pctf = v => (v === null || v === undefined) ? '—' : (v * 100).toFixed(1) + '%';
async function runFeasibility(s, t) {
  const body = $('#feasBody'), own = turnOf(body); body.innerHTML = '<p class="small mute">Running the cases…</p>';
  const deal = $('#fDeal').value; const q = new URLSearchParams({deal, use: t.use || ''}); if (t.load_mw) q.set('load_mw', t.load_mw); if (t.water_afy) q.set('water_afy', t.water_afy); if (t.acres) { q.set('acres_min', t.acres[0]); q.set('acres_max', t.acres[1]); }
  if ($('#fOffer').value) q.set('offer', $('#fOffer').value); if (deal === 'land') q.set('hold_months', $('#fHold').value); else q.set('hold_years', $('#fHold').value);
  q.set('ltc', $('#fLtc').value || 0); q.set('rate', $('#fRate').value || 0.09);
  let r; try { r = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/underwrite.json?${q}`); } catch (e) { if (own()) body.innerHTML = `<p class="small warn">${esc(e.message)}</p>`; return; }
  if (!own()) return;
  if (!r || !r.underwriting) { body.innerHTML = `<p class="small mute">${esc(r?.why || 'No model.')}</p>`; return; }
  const u = r.underwriting; const C = u.cases; const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  const row = (label, f) => `<tr><td>${label}</td>${['low', 'base', 'high'].map(k => `<td class="n">${f(C[k])}</td>`).join('')}</tr>`;
  body.innerHTML = `<p class="small"><span class="tier est">Acre estimate<span class="sr">: </span></span><b>${esc(u.verdict)}</b></p><p class="small mute">${esc(C.base.program)}</p>
    <div class="tbl"><table><thead><tr><th>Case</th><th class="n">Low</th><th class="n">Base</th><th class="n">High</th></tr></thead><tbody>
      ${row('Offer', c => money(c.offer))}${row('Closing and rollback', c => money(c.closing + c.rollback))}${row(deal === 'land' ? 'Entitlement soft costs' : 'Site work and build', c => money(c.build_cost))}
      ${row('Taxes over the hold', c => money(c.taxes))}${row('All-in cost', c => money(c.total_cost))}${row('Debt (' + Math.round(C.base.ltc * 100) + '% of cost)', c => money(c.debt))}${row('Exit value', c => money(c.exit_value))}${row('Net of selling costs', c => money(c.exit_net))}
      ${row('Profit', c => money(c.summary.profit))}${row('Unlevered IRR', c => pctf(c.summary.unlevered_irr))}${row('Levered IRR', c => pctf(c.summary.levered_irr))}${row('Equity multiple', c => c.summary.equity_multiple != null ? c.summary.equity_multiple + '×' : '—')}
      ${row('NPV at ' + Math.round(C.base.discount_rate * 100) + '%', c => money(c.summary.npv))}${row('Peak equity', c => money(c.summary.peak_equity))}${row('Months', c => c.summary.months)}</tbody></table></div>
    <h3 style="margin:12px 0 4px">Sensitivity (base case)</h3><div class="tbl"><table><thead><tr><th>Change</th><th class="n">Levered IRR</th><th class="n">Multiple</th><th class="n">NPV</th><th class="n">Profit</th></tr></thead><tbody>${(u.sensitivity || []).map(x => `<tr><td>${esc(x.case)}</td><td class="n">${pctf(x.levered_irr)}</td><td class="n">${x.equity_multiple != null ? x.equity_multiple + '×' : '—'}</td><td class="n">${money(x.npv)}</td><td class="n">${money(x.profit)}</td></tr>`).join('')}</tbody></table></div>
    ${(u.text || []).slice(1).map(x => `<p class="small">${esc(x)}</p>`).join('')}${(u.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}
    ${canEdit ? `<div class="row"><input id="fName" placeholder="Name this model" style="width:220px"><button class="sm" id="fSave">Save to the site</button><span class="small mute">the memo and the pipeline carry the saved model</span></div>` : ''}`;
  labelControls(body);
  if (canEdit) $('#fSave').onclick = press(async () => { const sv = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/models`, {body: {name: $('#fName').value, inputs: u.inputs, outputs: u}}); toast(`Saved: ${sv.name}`); clear('#fName'); });
}

/* ------------------------------------------------------------ geometry --- */
async function loadGeometry(s) {
  const card = $('#geomCard'); if (!card) return; card.hidden = false;
  let g; try { g = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/geometry.json`); } catch (e) { $('#geomStatus').textContent = e.message; return; }
  if (!g || !g.geometry) { $('#geomStatus').textContent = g?.why || 'Not measured.'; return; }
  if (!document.contains(card)) return;                       // the page moved on while the measurement ran
  const m = g.geometry; const st = $('#geomStatus'); if (!st) return; st.hidden = true;
  const cons = (m.constraints || []);
  $('#geomBody').innerHTML = `<p><span class="tier est">Estimate<span class="sr">: </span></span><b>${fmt(m.net_developable_acres, 1)} net developable of ${fmt(m.gross_acres, 1)} acres</b> <span class="small mute">(${Math.round((m.net_share || 0) * 100)}%) on the district's outline${m.net_pieces > 1 ? `, in ${m.net_pieces} pieces — the largest ${fmt(m.net_largest_piece_acres, 1)} acres` : ''}</span></p>
    <div class="tbl"><table><thead><tr><th>Constraint</th><th class="n">Acres inside</th><th class="n">Added</th><th>Basis</th></tr></thead><tbody>${cons.map(c => `<tr><td>${esc(c.label)}</td><td class="n">${fmt(c.acres, 1)}</td><td class="n">${c.added_acres == null ? '<span class="mute">—</span>' : fmt(c.added_acres, 1)}</td><td class="small mute">${esc(c.basis)}</td></tr>`).join('')}
    <tr><td><b>Net developable</b></td><td class="n"><b>${fmt(m.net_developable_acres, 1)}</b></td><td class="n">${fmt(m.excluded_acres, 1)} out</td><td class="small mute">${esc(m.basis || '')}</td></tr></tbody></table></div>
    <ul class="t">${(g.facts || []).filter(f => !f.startsWith('net developable')).map(f => `<li class="small">${esc(f)}</li>`).join('')}</ul>
    ${(m.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}
    <p class="small mute">Measured ${esc(m.measured || '')} · ${esc(g.source || '')}</p>
    <div id="padsBody"><p class="small mute">Placing the buildable pads…</p></div>
    <div id="encBody"></div>`;
  if (m.complete) { loadPads(s).then(() => loadEncumbrances(s)); } else $('#padsBody').innerHTML = '<p class="small mute">Pads are placed once every layer has answered.</p>';
}
function powerHtml(s) {
  const b = s.power_economics; const fs = s.power_facts || [];
  if (!b) return `<h2 id="pecoH" style="margin:0 0 6px">Power economics</h2><p class="small mute">${esc(fs[0] || 'No power economics read for this parcel.')}</p>`;
  const by = b.prices_by_year || {}; const yrs = Object.keys(by).sort(); const rng = v => v ? `${money(v[0])}–${money(v[1])}` : '—';
  const head = b.grid && b.grid !== 'ERCOT' ? `<p class="small">${esc(b.grid_note || b.grid)}</p>` : `<p class="small mute">${esc(b.zone_label || b.zone || '')} (${esc(b.zone || '')}, hub ${esc(b.hub || '')}) — ${esc(b.zone_basis || '')}${b.utility ? ` · meter: ${esc(b.utility)}` : ''}${b.load_mw ? ` · load ${fmt(b.load_mw)} MW (${esc(b.use)})` : ''}</p>`;
  return `<h2 id="pecoH" style="margin:0 0 6px">Power economics</h2>${head}
    ${fs.slice(0, 3).map(t => `<p><span class="tier est">Acre estimate<span class="sr">: </span></span>${esc(t)}</p>`).join('')}
    ${yrs.length ? `<div class="tbl"><table class="small"><caption class="sr">Real-time settlement point prices by year at the zone</caption><thead><tr><th>Year</th><th class="n">${esc(b.zone)} mean $/MWh</th><th class="n">95th pct</th><th class="n">Over $100</th><th class="n">Under $0</th><th class="n">Summer 3–7 pm</th><th class="n">North mean</th></tr></thead><tbody>${yrs.map(y => `<tr><th>${esc(y)}</th><td class="n">$${fmt(by[y].mean, 2)}</td><td class="n">$${fmt(by[y].p95)}</td><td class="n">${(by[y].share_gt100 * 100).toFixed(1)}%</td><td class="n">${(by[y].share_neg * 100).toFixed(1)}%</td><td class="n">${by[y].summer_peak_mean != null ? '$' + fmt(by[y].summer_peak_mean) : '—'}</td><td class="n">${by[y].north_mean != null ? '$' + fmt(by[y].north_mean, 2) : '—'}</td></tr>`).join('')}</tbody></table></div>` : ''}
    ${(b.scenarios || []).length ? `<div class="tbl"><table class="small"><caption class="sr">Annual power cost scenarios for the program's load</caption><thead><tr><th>Scenario</th><th>Basis</th><th class="n">Energy</th><th class="n">4CP transmission</th><th class="n">Delivery</th><th class="n">A year, all-in</th><th class="n">$/MWh</th></tr></thead><tbody>${b.scenarios.map(x => `<tr><th>${esc(x.name)}</th><td class="mute">${esc(x.basis)}</td><td class="n">${rng(x.energy)}</td><td class="n">${rng(x.transmission_4cp)}</td><td class="n">${rng(x.delivery)}</td><td class="n"><b>${rng(x.total)}</b></td><td class="n">$${fmt(x.per_mwh[0])}–${fmt(x.per_mwh[1])}</td></tr>`).join('')}</tbody></table></div>` : ''}
    ${fs.slice(3).map(t => `<p class="small">${esc(t)}</p>`).join('')}
    ${b.mix_nearby && (b.mix_nearby.nearest || []).length ? `<p class="small mute">Nearest plants: ${b.mix_nearby.nearest.map(p => `${esc(p.name)} (${esc(p.tech)}, ${fmt(p.mw)} MW, ${fmt(p.mi, 1)} mi${p.retire ? ', retiring ' + esc(String(p.retire)) : ''})`).join('; ')}.</p>` : ''}
    ${(b.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}<p class="small mute">Prices: ${esc(b.prices_meta || '')}${b.retrieved ? ` (retrieved ${esc(b.retrieved)})` : ''}; assumptions ${esc(String(b.assumptions_version || ''))}.</p>`;
}

const ISTATUS = {eligible: ['Eligible', 'ok'], likely: ['Likely eligible', 'ok'], uncertain: ['Uncertain', 'warn'], not_eligible: ['Not eligible', 'stage'], expired: ['Expired', 'stage'], discretionary: ['Ask', 'stage']};
const INC_STATE = {not_researched: 'not researched', none_found: 'none found in the sources checked', potential: 'potential', verified: 'verified on a published record', quantified: 'quantified (estimate)'};
function incentivesHtml(s) {
  const b = s.incentives;
  if (!b) return `<h2 id="incH" style="margin:0 0 6px">Incentives</h2><p class="small mute">${esc((s.incentive_facts || [])[0] || 'No incentives read for this parcel.')}</p>`;
  const j = b.jurisdiction || {}; const shown = (b.programs || []).filter(p => p.status !== 'not_eligible' && p.status !== 'expired'); const out = (b.programs || []).filter(p => p.status === 'not_eligible' || p.status === 'expired');
  const rng = v => v ? `${money(v[0])}–${money(v[1])}` : '—';
  return `<h2 id="incH" style="margin:0 0 6px">Incentives</h2>
    <p class="small mute">${esc(j.county || '')} County${j.city ? `, ${esc(j.city)}` : j.etj_of ? `, ${esc(j.etj_of)}'s ETJ` : ', unincorporated'}${j.school_district ? `, ${esc(j.school_district)}` : ''}${j.opportunity_zone ? ` · Opportunity Zone (${esc(j.opportunity_zone)})` : ''} · ${esc(j.tier.basis || '')} (JETI tier: ${money(j.tier.investment)} and ${fmt(j.tier.jobs)} jobs) · rates ${j.rates.county != null ? 'county ' + j.rates.county.toFixed(4) : 'county —'}${j.rates.city != null ? ' · city ' + j.rates.city.toFixed(4) : ''}${j.rates.isd != null ? ' · ISD ' + j.rates.isd.toFixed(4) : ' · ISD —'} per $100 (${esc(String(j.rates.year || ''))})</p>
    ${(s.incentive_facts || []).slice(0, 2).map(t => `<p><span class="tier est">Acre estimate<span class="sr">: </span></span>${esc(t)}</p>`).join('')}
    <div class="tbl"><table class="small"><caption class="sr">Incentive programmes for this parcel and program</caption><thead><tr><th>Programme</th><th>Status</th><th>Terms</th><th class="n">Value (PV)</th><th>Why, and whom to ask</th></tr></thead><tbody>${shown.map(p => `<tr><td><b>${esc(p.name)}</b><div class="mute">${esc(p.level)} · ${esc(p.decides || '')}</div></td><td><span class="pill ${(ISTATUS[p.status] || ['', 'stage'])[1]}">${esc((ISTATUS[p.status] || [p.status])[0])}</span></td><td>${esc(p.terms || '')}</td><td class="n">${rng(p.value)}${p.valued_how ? `<div class="mute">${esc(p.valued_how)}</div>` : ''}</td><td>${esc(p.why || '')}${p.ask && p.ask !== '—' ? `<div class="mute">Ask: ${esc(p.ask)}</div>` : ''}</td></tr>`).join('')}</tbody></table></div>
    ${b.research ? `<p class="small"><b>Research state:</b> ${esc(b.research.label)} · ${Object.entries(b.research.counts || {}).filter(([k, v]) => v).map(([k, v]) => `${v} ${esc(INC_STATE[k] || k)}`).join(' · ')}</p>
      <details class="small"><summary>${(b.research.not_modelled || []).length} kinds of program not researched here (not modelled)</summary><ul class="t">${(b.research.not_modelled || []).map(x => `<li>${esc(x.name)} — decided by ${esc(x.decides)}</li>`).join('')}</ul></details>` : ''}
    ${out.length ? `<details class="small"><summary>${out.length} programme${out.length === 1 ? '' : 's'} not in reach</summary><ul class="t">${out.map(p => `<li>${esc(p.name)} — ${esc(p.why || '')}</li>`).join('')}</ul></details>` : ''}
    ${(s.incentive_facts || []).slice(2).map(t => `<p class="small mute">${esc(t)}</p>`).join('')}
    <p class="small mute">Jobs assumed ${fmt(b.jobs[0])}–${fmt(b.jobs[1])} (${esc(b.jobs_basis)}); improvements ${rng(b.improvements)} (${esc(b.improvements_basis || '')}). ${esc((b.notes || [])[0] || '')} Programmes file ${esc(String(b.version || ''))}.</p>`;
}

function valuesHtml(s) {
  const v = s.values; if (!v || !(v.entries || []).length) return '';
  const KL = {assessed: 'Assessed', asking: 'Asking', transaction: 'Transaction', modeled: 'Modeled'};
  return `<h3 style="margin:12px 0 4px">Value ledger</h3><p class="small mute">${esc(v.summary.headline || '')}</p><div class="tbl"><table class="small"><caption class="sr">Values by kind of evidence</caption><thead><tr><th>Kind</th><th>Figure</th><th class="n">Value</th><th class="n">Per acre</th><th>Date</th><th>Source</th></tr></thead><tbody>${v.entries.map(e => `<tr><td><span class="pill stage">${esc(KL[e.kind] || e.kind)}</span></td><td>${esc(e.label)}<div class="mute">${esc(e.basis || '')}</div></td><td class="n">${e.value != null ? money(e.value) : '—'}</td><td class="n">${e.per_acre ? money(e.per_acre) + '/ac' : '—'}</td><td>${esc(e.date || '')}</td><td>${esc(e.source || '')}${e.licence ? `<div class="mute">${esc(e.licence)}</div>` : ''}${e.kind === 'transaction' ? `<div class="mute">${e.verified ? 'verified' : 'not verified'}</div>` : ''}</td></tr>`).join('')}</tbody></table></div>${v.summary.against_residual ? `<p class="small">${esc(v.summary.against_residual)}</p>` : ''}<p class="small mute">${esc(v.note || '')}</p>`;
}

async function loadMarket(s) {
  const box = $('#marketBox'); if (!box) return; const own = turnOf(box);
  let r; try { r = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/market`); } catch (e) { return; }
  if (!own()) return;
  const canEdit = ['admin', 'analyst'].includes(ME.user.role); const K = r.kinds || {};
  const feedBits = [r.feed && r.feed.asking ? 'an asking price' : '', r.feed && r.feed.last_sale ? 'a last sale' : '', r.feed && (r.feed.comps || []).length ? `${r.feed.comps.length} comps` : ''].filter(Boolean);
  rewrite(box, `${(r.facts || []).length ? `<h3 style="margin:12px 0 4px">Market facts on file</h3><ul class="t small" id="marketList">${r.facts.map(f => `<li>${esc(K[f.kind] || f.kind)}: ${money(f.price)}${f.per_acre ? ` (${money(f.per_acre)}/ac)` : ''}${f.date ? ` · ${esc(f.date)}` : ''} · ${f.source === NOT_SHOWN ? 'source ' : ''}${esc(f.source)}${f.licence ? ` · ${f.licence === NOT_SHOWN ? 'licence ' : ''}${esc(f.licence)}` : ''}${canEdit ? ` <button type="button" class="small" data-del="${f.id}" aria-label="Remove this market fact">remove</button>` : ''}</li>`).join('')}</ul>` : ''}
    ${feedBits.length ? `<p class="small mute">The operator's feed file also carries ${feedBits.join(', ')} for this parcel.</p>` : ''}
    ${canEdit ? `<form id="marketForm" class="small" style="display:flex;gap:8px;flex-wrap:wrap;align-items:end;margin-top:8px" aria-label="Add a market fact"><label>Kind <select id="mkKind">${Object.entries(K).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label><label>Price $ <input id="mkPrice" type="number" min="1" step="1" style="width:120px"></label><label>$ an acre <input id="mkPpa" type="number" min="1" step="1" style="width:100px"></label><label>Acres <input id="mkAcres" type="number" min="0.1" step="0.1" style="width:90px"></label><label>Date <input id="mkDate" type="date"></label><label>Miles away <input id="mkDist" type="number" min="0" step="0.1" style="width:80px"></label><label>Source <input id="mkSource" placeholder="e.g. title company closing statement" style="width:220px" required></label><label>Licence <input id="mkLicence" placeholder="e.g. licensed:brokerage-2026" style="width:180px"></label><button type="submit">Add the fact</button></form><p class="small mute">A fact needs its source; a sale needs its date. Facts stay in this workspace and reach ${pres() ? 'the value ledger and the memo' : "the price card, the ledger, the budget's land line and the residual"}.</p>` : ''}`);
  labelControls(box);
  if (!canEdit) return;
  box.querySelectorAll('[data-del]').forEach(b => b.onclick = press(async own => { await api(`/api/market/${b.dataset.del}`, {method: 'DELETE'}); toast('Removed'); own.done(() => loadMarket(s), true); }));
  box.querySelector('#marketForm').onsubmit = press(async own => { const out = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/market`, {body: {kind: $('#mkKind').value, price: $('#mkPrice').value, price_per_acre: $('#mkPpa').value, acres: $('#mkAcres').value, date: $('#mkDate').value, distance_mi: $('#mkDist').value, source: $('#mkSource').value, licence: $('#mkLicence').value}}); toast(pres() ? 'Added' : `Added — the card's evidence is now ${out.tier || 'unchanged'}`); own.done(() => loadMarket(s), true); });
}

async function loadChanges(s, years) {
  const card = $('#changeCard'), body = $('#changeBody'), st = $('#changeStatus'); if (!card || !body || !st) return;
  card.hidden = false;
  const q = years ? `?from_year=${encodeURIComponent(years[0])}&to_year=${encodeURIComponent(years[1])}` : '';
  let r;
  try { r = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/changes.json${q}`); } catch (e) { st.hidden = false; st.textContent = 'The comparison could not be made from this server.'; return; }
  if (!document.contains(body)) return;                       // the page moved on while the comparison ran
  if (!r || !r.changes) { st.hidden = false; st.textContent = r && r.why ? r.why : 'No comparison for this parcel.'; return; }
  const m = r.changes; st.hidden = true;
  const yrs = m.years || [];
  const opts = sel => yrs.map(y => `<option value="${esc(y)}"${y === sel ? ' selected' : ''}>${esc(y)}</option>`).join('');
  const on = (m.patches || []).filter(p => p.on_tract);
  body.innerHTML = `<figure class="aerial changes"><img alt="${esc(r.alt)}" src="${esc(r.url)}" loading="lazy"><figcaption class="small mute">NAIP ${esc(m.date_from)} and ${esc(m.date_to)} on one grid, about ${fmt(m.side_m)} m across; the cyan line is the parcel's outline. What the camera saw on two days, not a survey. USDA, public domain, via the Planetary Computer.</figcaption></figure>
    <form id="changeForm" class="small" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:8px 0"><label>From <select id="chFrom">${opts(m.from)}</select></label><label>To <select id="chTo">${opts(m.to)}</select></label><button type="submit">Compare these years</button></form>
    <ul class="t">${(r.facts || []).map(t => `<li><span class="tier est">Acre estimate<span class="sr">: </span></span>${esc(t)}</li>`).join('')}</ul>
    ${on.length ? `<table class="small"><caption class="sr">Patches of change on the tract</caption><tr><th>Patch on the tract</th><th>Acres</th><th>Centre (lat, lon)</th></tr>${on.slice(0, 12).map(p => `<tr><td><span class="swatch" style="background:${esc((r.kinds[p.kind] || {}).colour || '#888')}" aria-hidden="true"></span>${esc(p.label)}${p.linear ? ' (linear)' : ''}</td><td>${fmt(p.acres, 1)}</td><td class="mono">${Number(p.lat).toFixed(5)}, ${Number(p.lon).toFixed(5)}</td></tr>`).join('')}</table>${on.length > 12 ? `<p class="small mute">${on.length - 12} more patches on the tract.</p>` : ''}` : ''}
    <ul class="small mute">${Object.entries(r.kinds || {}).map(([k, v]) => `<li><span class="swatch" style="background:${esc(v.colour)}" aria-hidden="true"></span><b>${esc(v.label)}</b> — ${esc(v.means)}</li>`).join('')}</ul>
    ${(m.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}`;
  body.querySelector('#changeForm').onsubmit = e => { e.preventDefault(); const a = $('#chFrom').value, b = $('#chTo').value; if (!(a < b)) { toast('Pick an earlier year first.'); return; } st.hidden = false; st.textContent = 'Comparing ' + a + ' with ' + b + '…'; loadChanges(s, [a, b]); };
}

async function loadEncumbrances(s) {
  const body = $('#encBody'); if (!body) return; body.innerHTML = '<h3 style="margin:14px 0 4px">Title and easements</h3><p class="small mute">Drawing the encumbrance layer…</p>';
  let e; try { e = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/encumbrances.json`); } catch (err) { body.innerHTML = `<h3 style="margin:14px 0 4px">Title and easements</h3><p class="small mute">${esc(err.message)}</p>`; return; }
  if (!e || !e.encumbrances) { body.innerHTML = `<h3 style="margin:14px 0 4px">Title and easements</h3><p class="small mute">${esc(e?.why || 'No layer.')}</p>`; return; }
  const E = e.encumbrances; const K = e.kinds;
  body.innerHTML = `<h3 style="margin:14px 0 4px">Title and easements</h3><p class="small"><span class="tier fact">Verified fact<span class="sr">: </span></span><b>${esc((e.facts || [])[0] || '')}</b></p>
    ${E.items.length ? `<div class="tbl"><table><thead><tr><th>Encumbrance</th><th class="n">Acres</th><th>Detail</th><th>Source</th></tr></thead><tbody>${E.items.map(i => `<tr><td><span class="swatch" style="background:${K[i.kind]?.colour || '#999'}" aria-hidden="true"></span>${esc(i.label)}${i.excludes ? '' : ' <span class="small mute">(a rule, not a bar)</span>'}</td><td class="n">${fmt(i.acres, 1)}</td><td class="small">${esc(i.detail)}</td><td class="small mute">${esc(i.source)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small mute">No mapped corridor, floodway, wetland or drainage strip on the outline.</p>'}
    ${E.recorded.length || E.not_shown ? `<h4 class="up" style="margin:10px 0 4px">Of record — the commitment in the data room</h4>${E.recorded.length ? `<ul class="t small">${E.recorded.map(r => `<li><span class="pill ${SEV[r.severity] || 'stage'}">${esc(r.severity)}</span> ${esc(r.label)} — <span class="mute">${esc(r.status)}</span></li>`).join('')}</ul>` : ''}${E.not_shown ? `<p class="small mute">${E.not_shown} ${E.recorded.length ? 'more ' : ''}exception${E.not_shown === 1 ? '' : 's'} of record ${NOT_SHOWN}</p>` : ''}` : `<p class="small mute">${e.kept_back ? 'Whether a title commitment is on file is not shown to you.' : E.title_read ? 'The commitment in the room names no exception the reader maps.' : 'Add the title commitment to the data room and its Schedule B is matched against the mapped corridors.'}</p>`}
    ${(e.facts || []).slice(1).filter(f => !f.startsWith('title:')).map(f => `<p class="small">${esc(f)}</p>`).join('')}${(E.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}`;
  const m = window.__padMap; if (!m || !e.features.features.length) return;
  const draw = () => { if (m.getSource('enc')) { m.getSource('enc').setData(e.features); return; }
    m.addSource('enc', {type: 'geojson', data: e.features});
    m.addLayer({id: 'enc-fill', type: 'fill', source: 'enc', paint: {'fill-color': ['get', 'colour'], 'fill-opacity': 0.35}}, m.getLayer('pads-fill') ? 'pads-fill' : undefined);
    m.addLayer({id: 'enc-line', type: 'line', source: 'enc', paint: {'line-color': ['get', 'colour'], 'line-width': 1.2, 'line-dasharray': [2, 1]}}, m.getLayer('pads-fill') ? 'pads-fill' : undefined);
    m.on('click', 'enc-fill', ev => { const q = ev.features[0].properties; new maplibregl.Popup().setLngLat(ev.lngLat).setHTML(`<b>${esc(q.label)}</b> — ${fmt(q.acres, 1)} acres<br><span class="small">${esc(q.detail)}</span>`).addTo(m); }); };
  if (m.isStyleLoaded()) draw(); else m.once('load', draw);
}
async function loadPads(s) {
  const body = $('#padsBody'); if (!body) return;
  let p; try { p = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/pads.json`); } catch (e) { body.innerHTML = `<p class="small mute">${esc(e.message)}</p>`; return; }
  if (!p || !p.pads) { body.innerHTML = `<p class="small mute">${esc(p?.why || 'No pads.')}</p>`; return; }
  const P = p.pads.pads || [];
  body.innerHTML = `<h3 style="margin:14px 0 4px">Buildable pads</h3>
    ${P.length ? `<p class="small"><span class="tier fact">Verified fact<span class="sr">: </span></span>${esc((p.facts || [])[0] || '')}</p>
    <div id="padMap" style="height:360px;border:1px solid var(--line);border-radius:6px;margin:8px 0" role="region" aria-label="Map of the parcel outline, the ground taken out in red, the developable ground in green and the ${P.length} buildable pads in amber; the table below lists the same pads"></div>
    <div class="tbl"><table><thead><tr><th class="n">Pad</th><th class="n">Acres</th><th>Long × short</th><th>Long axis</th><th class="n">Piece</th></tr></thead><tbody>${P.map(x => `<tr><td class="n">${x.rank}</td><td class="n"><b>${fmt(x.acres, 1)}</b></td><td>${fmt(x.long_ft)} × ${fmt(x.short_ft)} ft</td><td>${fmt(x.heading_deg)}° from east</td><td class="n">${x.piece}</td></tr>`).join('')}</tbody></table></div>
    <p class="small mute">${esc(p.pads.basis || '')}${p.pads.seconds ? ` · ${p.pads.seconds}s` : ''}</p>` : `<p class="small">${esc((p.facts || [])[0] || 'No pad of two acres or more fits.')}</p>`}
    ${(p.pads.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}
    ${P.length ? `<div id="conceptBox"><h3 style="margin:14px 0 4px">Site concept</h3><form id="conceptForm" class="row" aria-label="Lay out a program on the developable ground"><label class="small">Program <select id="cProg"><option value="data_center">Data center (MW)</option><option value="distribution">Distribution building (sq ft)</option><option value="manufacturing">Manufacturing plant (sq ft)</option><option value="solar">Solar array (MWac, blank for the ground's capacity)</option></select></label><label class="small">Size <input id="cVal" type="number" min="1" step="any" value="${s.target?.load_mw || 150}" style="width:110px"></label><button class="pri sm" type="submit">Lay it out</button><span class="small mute">conceptual — not a site plan</span></form><div id="conceptBody"></div></div>` : ''}`;
  if (!P.length || !window.maplibregl) return;
  const c = P[0].centroid || null;
  if (!document.getElementById('padMap')) return;                       // the page moved on while the geometry loaded
  const m = new maplibregl.Map({container: 'padMap', style: {version: 8, sources: {carto: BASE_SRC}, layers: [{id: 'bg', type: 'background', paint: {'background-color': '#EFF2F0'}}, {id: 'carto', type: 'raster', source: 'carto'}]}, center: c || [s.lon, s.lat], zoom: 14, attributionControl: true});
  m.addControl(new maplibregl.NavigationControl(), 'top-right'); m.addControl(new maplibregl.ScaleControl({unit: 'imperial'}), 'bottom-right');
  const arm = () => { if (m.getSource('pads')) return;
    m.addSource('excluded', {type: 'geojson', data: {type: 'Feature', properties: {}, geometry: p.excluded}}); m.addLayer({id: 'excluded-fill', type: 'fill', source: 'excluded', paint: {'fill-color': '#b3261e', 'fill-opacity': 0.22}});
    m.addSource('net', {type: 'geojson', data: {type: 'Feature', properties: {}, geometry: p.net}}); m.addLayer({id: 'net-fill', type: 'fill', source: 'net', paint: {'fill-color': '#1f7a4d', 'fill-opacity': 0.12}});
    m.addSource('outline', {type: 'geojson', data: {type: 'Feature', properties: {}, geometry: p.outline}}); m.addLayer({id: 'outline-line', type: 'line', source: 'outline', paint: {'line-color': '#0aa', 'line-width': 2}});
    m.addSource('pads', {type: 'geojson', data: p.features}); m.addLayer({id: 'pads-fill', type: 'fill', source: 'pads', paint: {'fill-color': '#e0a020', 'fill-opacity': 0.4}}); m.addLayer({id: 'pads-line', type: 'line', source: 'pads', paint: {'line-color': '#8a5a12', 'line-width': 1.5}});
    P.forEach(x => { if (!x.centroid) return; const el = document.createElement('div'); el.className = 'padLabel'; el.setAttribute('aria-hidden', 'true'); el.textContent = `${x.rank} · ${fmt(x.acres, 1)} ac`; new maplibregl.Marker({element: el}).setLngLat(x.centroid).addTo(m); });
    const b = new maplibregl.LngLatBounds(); const walk = c => Array.isArray(c[0]) ? c.forEach(walk) : c.length && b.extend(c); walk(p.outline.coordinates); if (!b.isEmpty()) m.fitBounds(b, {padding: 30, maxZoom: 16});
    m.on('click', 'pads-fill', e => { const q = e.features[0].properties; new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>Pad ${q.rank}</b> — ${fmt(q.acres, 1)} acres, ${fmt(q.long_ft)} × ${fmt(q.short_ft)} ft`).addTo(m); }); };
  m.on('load', arm); m.on('style.load', arm);
  window.__padMap = m;
  const form = $('#conceptForm');
  if (form) { const defaults = {data_center: s.target?.load_mw || 150, distribution: 1200000, manufacturing: 500000, solar: ''};
    $('#cProg').onchange = () => { $('#cVal').value = defaults[$('#cProg').value]; };
    form.onsubmit = e => { e.preventDefault(); loadConcept(s, $('#cProg').value, $('#cVal').value); }; }
}
const CONCEPT_COLOURS = {building: '#3b5bdb', yard: '#8a8f98', parking: '#b8bec7', substation: '#b3261e', detention: '#1f8fd6', drive: '#4c5a66', buffer: '#9ccc9c', array: '#e0a020', expansion: '#c9b5e8'};
async function loadConcept(s, program, value) {
  const body = $('#conceptBody'); if (!body) return; body.innerHTML = '<p class="small mute">Laying it out…</p>';
  let c; try { c = await api(`/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/concept.json?program=${encodeURIComponent(program)}${value ? '&value=' + encodeURIComponent(value) : ''}`); } catch (e) { body.innerHTML = `<p class="small warn">${esc(e.message)}</p>`; return; }
  if (!c || !c.concept) { body.innerHTML = `<p class="small mute">${esc(c?.why || 'No concept.')}</p>`; return; }
  const k = c.concept, t = k.totals || {};
  body.innerHTML = `<p class="small"><span class="tier ${k.fits ? 'est' : 'pen'}">${k.fits ? 'Acre concept' : 'Does not fit'}<span class="sr">: </span></span><b>${esc(k.verdict)}</b></p>
    <div class="tbl"><table><thead><tr><th>Element</th><th class="n">Acres</th><th>Detail</th></tr></thead><tbody>${(c.elements || []).map(e => `<tr><td><span class="swatch" style="background:${CONCEPT_COLOURS[e.kind] || '#999'}" aria-hidden="true"></span>${esc(e.label)}</td><td class="n">${fmt(e.acres, 2)}</td><td class="small mute">${e.dims_ft ? `${fmt(e.dims_ft[0])} × ${fmt(e.dims_ft[1])} ft` : ''}${e.spaces ? `${fmt(e.spaces)} spaces` : ''}${e.mwac ? `about ${fmt(e.mwac, 1)} MWac` : ''}${e.length_ft ? `${fmt(e.length_ft)} ft` : ''}</td></tr>`).join('')}
    <tr><td><b>Left over</b></td><td class="n"><b>${fmt(t.remaining_acres, 1)}</b></td><td class="small mute">of ${fmt(t.net_acres, 1)} developable${t.impervious_acres != null ? ` · impervious ${fmt(t.impervious_acres, 1)} · internal roads ${fmt(t.internal_roads_acres, 1)}` : ''}${t.coverage != null ? ` · building coverage ${Math.round(t.coverage * 100)}%` : ''}</td></tr></tbody></table></div>
    ${(k.notes || []).map(n => `<p class="small mute">${esc(n)}</p>`).join('')}<p class="small mute">${k.seconds != null ? k.seconds + 's' : ''}</p>`;
  const m = window.__padMap; if (!m) return;
  const draw = () => { if (m.getSource('concept')) { m.getSource('concept').setData(c.features); return; }
    m.addSource('concept', {type: 'geojson', data: c.features});
    m.addLayer({id: 'concept-fill', type: 'fill', source: 'concept', paint: {'fill-color': ['match', ['get', 'kind'], ...Object.entries(CONCEPT_COLOURS).flat(), '#999'], 'fill-opacity': ['match', ['get', 'kind'], 'buffer', 0.18, 'array', 0.45, 0.6]}});
    m.addLayer({id: 'concept-line', type: 'line', source: 'concept', paint: {'line-color': '#16232e', 'line-width': 0.8}});
    m.on('click', 'concept-fill', e => { const q = e.features[0].properties; new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>${esc(q.label)}</b> — ${fmt(q.acres, 2)} acres${q.dims_ft ? ' · ' + esc(String(q.dims_ft)) : ''}<br><span class="small">conceptual</span>`).addTo(m); }); };
  if (m.isStyleLoaded()) draw(); else m.once('load', draw);
  toast(k.fits ? 'Concept drawn — conceptual, not a site plan' : 'The program does not fit at this layout');
}

/* -------------------------------------------------------- verification --- */
const VSTATE = {draft: 'stage', requested: 'inv', received: 'inv', verified: 'go', withdrawn: 'stage'};
const vpill = st => `<span class="pill ${VSTATE[st] || 'stage'}">${esc(st)}</span>`;
const vpath = s => `/api/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}/requests` + tq(s.target);
function verifyFields(kind, kinds, r) {
  return (kinds[kind]?.result_fields || []).map(([k, label, type]) => `<label class="small mute" style="display:block;margin-top:8px">${esc(label)}<input class="vres" data-k="${esc(k)}" type="${type === 'number' ? 'number' : 'text'}" ${type === 'number' ? 'step="any"' : ''} value="${esc(r?.result?.[k] ?? '')}" style="width:100%"></label>`).join('');
}
async function loadVerify(s, t) {
  const card = $('#verifyCard'); if (!card) return; const own = turnOf(card);
  let v; try { v = await api(vpath(s)); } catch (e) { if (own()) card.innerHTML = `<h2 id="verifyH" style="margin:0 0 6px">Verification</h2><p class="small mute">${esc(e.message)}</p>`; return; }
  if (!own()) return;
  const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  const kinds = v.kinds; const open = v.requests.filter(r => r.status !== 'withdrawn'); const gone = v.requests.filter(r => r.status === 'withdrawn');
  const row = r => `<li data-id="${r.id}"><div class="row">${vpill(r.status)}<b>${esc(kinds[r.kind]?.label || r.kind)}</b><span class="small mute">${esc(bothSaid(r.authority, '|') || 'authority not named')}${r.sent_at ? ' · sent ' + when(r.sent_at) : ''}${r.response_at ? ' · answered ' + when(r.response_at) : ''}</span></div>
    <p class="small" style="margin:4px 0">${ownText(r, 'question')}</p>
    ${r.status === 'verified' && r.summary ? `<p class="small" style="margin:4px 0"><span class="tier fact">Verified fact<span class="sr">: </span></span>${esc(r.summary.split(': verified — ').slice(1).join('') || r.summary)}</p>` : onFile(r, 'response') ? `<p class="small mute" style="margin:4px 0">Response: ${esc(String(r.response || NOT_SHOWN).slice(0, 240))}</p>` : ''}
    ${r.files?.length ? `<p class="small" style="margin:4px 0">Files: ${r.files.map(f => `<a href="/api/requests/${r.id}/files/${f.id}">${esc(f.name)}</a> <span class="mute">(${f.size < 1024 ? '<1' : fmt(f.size / 1024)} KB)</span>`).join(' · ')}</p>` : ''}
    <div class="row"><a class="small" href="/api/requests/${r.id}/letter">Letter</a>${canEdit ? {
      draft: `<button class="sm vedit" data-id="${r.id}">Edit the letter</button><button class="sm pri vgo" data-id="${r.id}" data-st="requested">Mark requested</button><button class="sm vgo" data-id="${r.id}" data-st="withdrawn">Withdraw</button>`,
      requested: `<button class="sm pri vresp" data-id="${r.id}">Record the response</button><button class="sm vgo" data-id="${r.id}" data-st="draft">Back to draft</button><button class="sm vgo" data-id="${r.id}" data-st="withdrawn">Withdraw</button>`,
      received: `<button class="sm pri vresp" data-id="${r.id}">Verify the response</button><button class="sm vgo" data-id="${r.id}" data-st="requested">Ask again</button><button class="sm vgo" data-id="${r.id}" data-st="withdrawn">Withdraw</button>`,
      verified: `<button class="sm vresp" data-id="${r.id}">Amend</button>`,
      withdrawn: `<button class="sm vgo" data-id="${r.id}" data-st="draft">Reopen</button>`}[r.status] || '' : ''}${canEdit && r.status !== 'draft' ? `<label class="small"><span class="sr">Attach a file to request ${r.id}</span><input type="file" class="vfile" data-id="${r.id}" style="max-width:220px"></label>` : ''}</div></li>`;
  card.innerHTML = `<h2 id="verifyH" style="margin:0 0 6px">Verification</h2>
    <p class="small mute">Requests to the people who can answer: the utility, the district, the CCN holder, the city, TxDOT. A verified answer becomes a fact on this page and in the memo, with who said it and when.</p>
    ${open.length ? `<ul class="t" id="vList">${open.map(row).join('')}</ul>` : v.not_shown ? '' : '<p class="small mute">No request on file for this parcel yet.</p>'}${v.not_shown ? `<p class="small mute">${v.not_shown} ${open.length ? 'more ' : ''}request${v.not_shown === 1 ? '' : 's'} on file, ${NOT_SHOWN}</p>` : ''}
    ${v.suggested.length ? `<h3 style="margin:10px 0 4px">Suggested by the facts</h3><ul class="t" id="vSugg">${v.suggested.map((p, i) => `<li><div class="row"><b>${esc(p.label)}</b><span class="small mute">${esc(p.authority)}</span>${canEdit ? `<button class="sm right vdraft" data-i="${i}">Draft the letter</button>` : ''}</div><p class="small mute" style="margin:4px 0">${ownText(p, 'question')}</p></li>`).join('')}</ul>` : ''}
    ${gone.length ? `<p class="small mute">${gone.length} withdrawn${canEdit ? ' — ' + gone.map(r => `<button class="sm vgo" data-id="${r.id}" data-st="draft">reopen ${esc(kinds[r.kind]?.label.toLowerCase() || r.kind)}${r.authority && gone.some(x => x.kind === r.kind && x.authority !== r.authority) ? ' to ' + esc(bothSaid(r.authority, '|')) : ''}</button>`).join(' ') : ''}</p>` : ''}`;
  labelControls(card);
  if (!canEdit) return;
  const reload = () => loadVerify(s, t);
  // a move says the state it was made from (`was`): one that a colleague has moved on meanwhile is not taken back
  const move = async (own, id, st, extra = {}) => { await api(`/api/requests/${id}`, {method: 'PATCH', body: {status: st, was: v.requests.find(x => x.id === +id)?.status, ...extra}}); toast(`Now ${st}`); own.done(reload, st === 'verified' || st === 'received'); };
  card.querySelectorAll('.vgo').forEach(b => b.onclick = press(own => move(own, b.dataset.id, b.dataset.st)));
  card.querySelectorAll('.vdraft').forEach(b => b.onclick = () => {
    const p = v.suggested[+b.dataset.i];
    openDrawer(`<h2 style="margin-top:0">${esc(p.label)}</h2><label class="small mute">To (the authority)</label><input id="va" value="${esc(p.authority)}" style="width:100%"><label class="small mute" style="display:block;margin-top:8px">Recipient (name, email or address — never in the memo)</label><input id="vr" style="width:100%"><label class="small mute" style="display:block;margin-top:8px">The question</label><input id="vq" value="${esc(p.question || '')}" style="width:100%">${(p.left_out || []).includes('question') ? '<p class="small mute kept" style="margin:4px 0 0">The question, as the letter asks it, says more than this presentation shows. Left as it is, it is filed whole; what you type here replaces it.</p>' : ''}<label class="small mute" style="display:block;margin-top:8px">The letter</label><textarea id="vb" style="width:100%;min-height:260px;font-family:ui-monospace,monospace;font-size:12px">${esc(p.body)}</textarea><div class="row" style="margin-top:12px"><button class="pri" id="vsave">Save the draft</button><span class="small mute">A draft; mark it requested once it has gone out.</span></div>`);
    $('#vsave').onclick = press(async own => { await api(vpath(s), {body: {kind: p.kind, authority: $('#va').value, recipient: $('#vr').value, question: $('#vq').value, body: $('#vb').value, use: t.use}}); toast('Draft saved'); own.done(reload); }); });
  card.querySelectorAll('.vedit').forEach(b => b.onclick = () => {
    const r = v.requests.find(x => x.id === +b.dataset.id);
    openDrawer(`<h2 style="margin-top:0">${esc(kinds[r.kind]?.label || r.kind)}</h2><label class="small mute">To (the authority)</label><input id="va" value="${esc(r.authority || '')}" style="width:100%">${keptNote(r, 'authority')}<label class="small mute" style="display:block;margin-top:8px">Recipient</label><input id="vr" value="${esc(r.recipient || '')}" style="width:100%">${keptNote(r, 'recipient')}<label class="small mute" style="display:block;margin-top:8px">The question</label><input id="vq" value="${esc(r.question || '')}" style="width:100%">${keptNote(r, 'question')}<label class="small mute" style="display:block;margin-top:8px">The letter</label><textarea id="vb" style="width:100%;min-height:260px;font-family:ui-monospace,monospace;font-size:12px">${esc(r.body || '')}</textarea><div class="row" style="margin-top:12px"><button class="pri" id="vsave">Save</button><button id="vsend">Save and mark requested</button></div>`);
    const save = st => press(async own => {
      const body = {authority: unlessLeft(r, 'authority', $('#va').value), recipient: unlessLeft(r, 'recipient', $('#vr').value), question: unlessLeft(r, 'question', $('#vq').value), body: unlessLeft(r, 'body', $('#vb').value), ...(st ? {status: st} : {})};
      if (anySent(body)) await api(`/api/requests/${r.id}`, {method: 'PATCH', body: {...body, was: r.status}});
      toast('Saved'); own.done(reload); });
    $('#vsave').onclick = save(null); $('#vsend').onclick = save('requested'); });
  card.querySelectorAll('.vresp').forEach(b => b.onclick = () => {
    const r = v.requests.find(x => x.id === +b.dataset.id);
    openDrawer(`<h2 style="margin-top:0">${esc(kinds[r.kind]?.label || r.kind)} — the response</h2><p class="small mute">${esc(bothSaid(r.authority, '|') || '')}</p><label class="small mute">What they said (paste the letter or the email)</label><textarea id="vt" style="width:100%;min-height:140px">${esc(r.response || '')}</textarea>${keptNote(r, 'response')}<label class="small mute" style="display:block;margin-top:8px">Who answered (name and title; kept in the workspace, not in the memo)</label><input id="vw" value="${esc(r.responded_by || '')}" style="width:100%">${keptNote(r, 'responded_by')}<h3 style="margin:14px 0 2px">The answer, structured</h3><p class="small mute">The engine reads these as a confirmed fact with provenance.</p>${verifyFields(r.kind, kinds, r)}${keptNote(r, 'result')}<div class="row" style="margin-top:12px"><button id="vrec">Save as received</button><button class="pri" id="vver">Save and verify</button></div>`);
    const boxes = [...document.querySelectorAll('#drawer .vres')]; const was = boxes.map(i => i.value);
    const result = () => { const o = {}; boxes.forEach(i => { if (i.value !== '') o[i.dataset.k] = i.type === 'number' ? +i.value : i.value; }); return o; };
    const base = () => ({response: unlessLeft(r, 'response', $('#vt').value), responded_by: unlessLeft(r, 'responded_by', $('#vw').value), result: result(), result_left: boxes.filter((i, n) => i.value === was[n]).map(i => i.dataset.k)});
    $('#vrec').onclick = press(own => move(own, r.id, 'received', base()));
    // what is verified is the answer that was read here (`seen`), not one that a colleague has put in its place since
    $('#vver').onclick = press(async own => { const said = base(), send = x => api(`/api/requests/${r.id}`, {method: 'PATCH', body: {...said, was: r.status, seen: r.updated, ...x}});
      if (r.status === 'requested') asFiled(r, await send({status: 'received'}));
      await send(r.status === 'verified' ? {} : {status: 'verified'});
      toast('Verified — the site page and the memo now carry it as a fact'); own.done(reload, true); }); });
  card.querySelectorAll('.vfile').forEach(inp => inp.onchange = press(async own => {
    const f = inp.files[0]; if (!f) return;
    if (f.size > 8 * 1024 * 1024) { toast('Files up to 8 MB', 4000); inp.value = ''; return; }
    try { await api(`/api/requests/${inp.dataset.id}/files`, {body: {name: f.name, content_b64: await base64Of(f)}}); toast(`Attached ${f.name}`); own.done(reload); }
    finally { inp.value = ''; } }));                                   // (the same file can be picked again where it did not get there)
}

/* ------------------------------------------------------------- compare --- */
async function compare() {
  const l = store.get('compare', []); const v = $('#view');
  if (!l.length) { v.innerHTML = '<h1>Compare sites</h1><p class="mute">Open a site and press Compare Sites to put it in the tray.</p>'; return; }
  const ct = targetOf(l.find(x => x.use) || TARGET) || null; const cqs = targetQS(ct);
  const ss = await Promise.all(l.map(x => api(`/api/site/${encodeURIComponent(x.county)}/${encodeURIComponent(x.apn)}${cqs ? '?' + cqs : ''}`).catch(() => null)));
  const t0 = ss.find(Boolean)?.target;
  const use = (ct && ct.use) || (t0 && t0.use) || (ME.workspace && ME.workspace.default_use) || 'data_center';
  const powerUse = use === 'data_center' || use === 'industrial';          // the per-MW economics rows only mean something for a load
  const s0 = ss.find(Boolean) || {};
  const juris = s => { const o = s.overview; return esc(o.in_city && o.in_city !== 'NONE' ? 'in ' + o.in_city : o.etj_of && o.etj_of !== 'NONE' ? o.etj_of + ' ETJ' : 'unincorporated'); };
  const groups = {
    power: [['Power', s => sc(s.components.power.score)], ['Transmission', s => s.overview.grid_hv_kv ? fmt(s.overview.grid_hv_kv) + ' kV · ' + mi(s.overview.grid_hv_m) : '—'], ['Substation', s => mi(s.overview.substation_m)],
      ['Utility', s => esc(s.overview.electric_utility || '—')],
      ...(powerUse ? [['Load zone', s => s.power_economics ? esc(s.power_economics.grid === 'ERCOT' ? (s.power_economics.zone || '—') : 'outside ERCOT (' + s.power_economics.grid + ')') : '—'],
        ['Power, latest year', s => { const b = s.power_economics; const y = b && b.latest_year; const v = y && b.prices_by_year[y]; return v ? `$${fmt(v.mean, 2)}/MWh (${esc(y)})` : '—'; }],
        ['Annual power cost', s => { const b = s.power_economics; const x = b && (b.scenarios || []).find(z => z.kind === 'market' && z.year === b.latest_year); return x ? `${money(x.total[0])}–${money(x.total[1])} ($${fmt(x.per_mwh[0])}–${fmt(x.per_mwh[1])}/MWh)` : '—'; }]] : [])],
    water: [['Water', s => sc(s.components.water.score)], ['Aquifer', s => esc(noneWord(bothSaid(s.overview.aquifer), 'outside every major aquifer'))], ['Groundwater district', s => esc(noneWord(bothSaid(s.overview.gcd), 'no district at the centroid — rule of capture'))],
      ['Water CCN', s => esc(noneWord(bothSaid(s.overview.water_ccn, '|'), 'none'))], ['Sewer CCN', s => esc(noneWord(bothSaid(s.overview.sewer_ccn, '|'), 'none'))]],
    development: [['Development', s => sc(s.components.development.score)], ['Jurisdiction', juris], ['SFHA', s => s.overview.sfha_fraction != null ? Math.round(s.overview.sfha_fraction * 100) + '%' : 'not measured'],
      ['Floodway', s => s.overview.floodway_fraction != null ? Math.round(s.overview.floodway_fraction * 100) + '%' : s.overview.flood_zones_checked ? 'none mapped' : 'not measured'], ['Slope', s => s.overview.slope_pct != null ? s.overview.slope_pct.toFixed(1) + '%' : 'not measured'],
      ['FEMA risk index (area)', s => { const n = s.hazards && s.hazards.nri; return n ? esc(`${n.risk || 'not rated'} · EAL ${money(n.eal)}/yr for the ${n.level}${n.top && n.top.length ? ' · ' + n.top.join(', ') : ''}`) : 'not evaluated'; }],
      ['Severe reports ≤10 mi', s => { const v = s.hazards && s.hazards.severe; return v ? esc(`hail 1"+ ${fmt(v.hail_1in)} · wind ${fmt(v.wind)} (${v.through ? v.since + '–' + v.through : 'since ' + v.since}) · tornado tracks ${fmt(v.tornado)} since ${v.tornado_from || 1950}, ${fmt(v.tornado_sig)} F2/EF2+`) : 'not evaluated'; }],
      ['Levee (USACE NLD)', s => { const l = s.flood_protection && s.flood_protection.levee; if (!l) return 'not evaluated'; return esc(l.in_leveed_area ? `in the leveed area of ${l.system}${l.near_edge ? ' (near its edge)' : ''} · ${l.fema || 'no FEMA rating'}` : l.near_edge ? `within 250 m of the leveed area of ${l.system}` : l.nearest_system_m != null ? `outside every leveed area · a levee system ${mi(l.nearest_system_m)}` : 'no NLD levee within 2 mi'); }],
      ['Sea-level rise (NOAA)', s => { const f = s.flood_protection || {}, v = f.sea_level; if (!v) return f.sea_level_outside_mapping ? "outside NOAA's coastal mapping" : 'not evaluated'; return esc((v.connected_ft === 0 ? "under water at today's high tide" : v.connected_ft != null ? `inundated at ${v.connected_ft} ft of rise` : v.low_lying_ft != null ? `low-lying, unconnected, from ${v.low_lying_ft} ft` : 'not inundated through 10 ft') + (v.within_30m ? ' · levels mixed within 30 m' : '')); }],
      ['Radon zone (EPA, county)', s => { const r = s.hazards && s.hazards.radon; return r ? esc(`zone ${r.zone} (${r.county} County; screening map)`) : 'not evaluated'; }],
      ['National Register / MRDS', s => { const g = s.registers; if (!g || (!g.nrhp && !g.mrds)) return 'not evaluated'; const n = g.nrhp, m = g.mrds; return esc([n ? (n.inside_boundary.length ? `inside ${n.inside_boundary[0]}` : n.nearest ? `${n.count} listed ≤1 mi, nearest ${mi(n.nearest_m)}` : 'none listed ≤1 mi (public layer)') : 'NRHP not evaluated', m ? (m.count ? `${m.count} mineral-site records ≤3 mi` : 'no mineral-site record ≤3 mi') : 'MRDS not evaluated'].join(' · ')); }]],
    transportation: [['Transportation', s => sc(s.components.transportation.score)], ['Interstate', s => mi(s.overview.interstate_m)], ['Freeway exit', s => s.overview.exit_m != null ? mi(s.overview.exit_m) : s.overview.drive_exit_min != null ? fmt(s.overview.drive_exit_min) + ' min drive' : '—'],
      ['Rail', s => mi(s.overview.rail_m)], ['Fiber', s => mi(s.overview.fiber_m)],
      ['Hurricane evacuation route', s => { const e = s.flood_protection && s.flood_protection.evacuation; if (!e) return 'not evaluated'; return e.route ? esc(`${e.route} ${mi(e.distance_m)}`) : 'none within 25 mi'; }]],
    commercial: [['Commercial', s => sc(s.components.commercial.score)], ['Market', s => `growth ${sc(s.overview.growth_score)}/100 · 50k+ city ${mi(s.overview.city_50k_m)}`], ['$/acre assessed', s => money(s.overview.land_value_per_acre)],
      ['Owner', s => s.overview.owner_is_entity == null ? '—' : s.overview.owner_is_entity ? 'entity' : 'individual'],
      ['Incentives in reach', s => s.incentives ? esc((s.incentives.programs || []).filter(p => p.status === 'eligible' || p.status === 'likely').map(p => p.name.replace(/ \(.*$/, '')).join('; ') || ((s.incentives.research ? s.incentives.research.label.toLowerCase() : 'none found in the sources checked') + '; district finance (MUD, PID, TIRZ) not researched')) : '—'],
      ['Incentive geography', s => { const g = s.incentive_geography; if (!g) return 'not evaluated'; const w = (v, yes) => v == null ? 'not evaluated' : v === false ? 'no' : v === true ? yes : String(v); return esc(`QCT ${w(g.qct, 'yes')} · DDA ${w(g.dda, 'yes')} · NMTC ${w(g.nmtc, 'LIC')} · USDA RD housing ${w(g.usda_rd, 'yes')}`); }],
      ['Housing (area, ACS/FHFA)', s => { const h = s.housing_market; if (!h || (!h.acs && !h.hpi)) return 'not evaluated'; const a = h.acs, x = h.hpi; return esc([a ? `${a.level} median value ${a.top_coded_value ? '$2M+' : a.median_value != null ? money(a.median_value) + (a.median_value_moe != null ? ' ±' + money(a.median_value_moe) : '') : 'not published'}` : null, x ? `FHFA ${x.level} ${x.chg_5y != null ? (x.chg_5y >= 0 ? '+' : '') + x.chg_5y.toFixed(0) + '% over 5 yrs to ' + x.year : 'index ' + x.year}` : null].filter(Boolean).join(' · ')); }],
      ['HUD rent standard, 2BR', s => { const f = s.housing_market && s.housing_market.fmr; if (!f) return 'not evaluated'; return esc(`${f.fy || 'FMR'} ${money(f.two_br)}${f.safmr_two_br != null ? ` · ZIP ${f.zcta} SAFMR ${money(f.safmr_two_br)}` : ''} (payment standard, not market rent)`); }],
      ['Farm land & buildings (county)', s => { const a = s.housing_market && s.housing_market.agriculture; if (!a) return 'not evaluated'; return esc(a.value_acre != null ? `${money(a.value_acre)}/ac reported · ${fmt(a.farms)} farms (${a.county}, 2022 census)` : `not published ${a.value_acre_code || ''} (${a.county})`); }],
      ['Incentives (PV)', s => s.incentives && s.incentives.pv ? money(s.incentives.pv[0]) + '–' + money(s.incentives.pv[1]) : '—'],
      ['Investment before', s => s.incentives && s.incentives.investment ? money(s.incentives.investment[0]) + '–' + money(s.incentives.investment[1]) : '—'],
      ['Net effective cost', s => s.incentives && s.incentives.net_effective ? money(s.incentives.net_effective[0]) + '–' + money(s.incentives.net_effective[1]) + (powerUse && s.incentives.net_per_mw ? ` (${money(s.incentives.net_per_mw[0])}–${money(s.incentives.net_per_mw[1])} a MW)` : '') : '—']],
    land: [['Land fit', s => sc(s.components.land.score)]]};
  const rows = [['Acres', s => fmt(s.acres)], ['Acre score', s => sc(s.readiness)], ['Verdict', s => pill(s.verdict)], ['What decides this', decisiveText], ['Evidence', s => { const b = (s.evidence_summary || {}).by_status || {}; return `${b.conflict || 0} disagree · ${b.unavailable || 0} not held · ${b.confirm || 0} to confirm`; }],
    ['Records that disagree', s => esc((s.evidence || []).filter(f => f.status === 'conflict').map(f => f.claim).join('; ') || 'none found')], ['Inputs measured', s => Math.round((s.coverage || 0) * 100) + '%'],
    ...compOrder(s0).flatMap(k => groups[k]),
    ...(s0.kept_back ? [] : [['Network knows', s => s.knowledge && s.knowledge.n ? `${s.knowledge.n} entr${s.knowledge.n === 1 ? 'y' : 'ies'} · ${(s.knowledge.authorities || []).length} authorit${(s.knowledge.authorities || []).length === 1 ? 'y' : 'ies'}` : '—']]),
    ['Research', s => s.kept_back && s.kept_back.file ? 'not shown to you' : s.research && s.research.n ? `${s.research.verified} of ${s.research.n} verified · ${s.research.unknown} unknown` : '—'],
    ...(s0.kept_back ? [] : [['Offer on the table', s => s.acquisition && s.acquisition.our_last ? `${money(s.acquisition.our_last.price)} (${esc(s.acquisition.our_last.status)}, ${esc(s.acquisition.our_last.date)})` : '—'],
    ['Their last / gap', s => s.acquisition && s.acquisition.their_last ? `${money(s.acquisition.their_last.price)}${s.acquisition.gap != null ? ` · gap ${Math.round(s.acquisition.gap_pct * 100)}%` : ''}` : '—'],
    ['Deadlines', s => s.acquisition && s.acquisition.open_tasks ? `${s.acquisition.open_tasks} open${s.acquisition.overdue ? `, ${s.acquisition.overdue} overdue` : ''}${s.acquisition.next_due ? ` · next ${esc(s.acquisition.next_due.date)}` : ''}` : '—']]),
    ['Problems', s => esc((s.penalties || []).slice(0, 3).join('; ') || 'none measured')]];
  const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  // The develop-and-sell-lots view of the same sites: the score the strategy search ranked on, its financial
  // evidence status, the acreage kept apart three ways, and the screening evidence a land team reads first.
  const D = s => (s && s.strategy_scores || {}).develop_and_sell_lots;
  const evOf = (s, item) => { const d = D(s); if (!d) return null; for (const c of Object.values(d.components || {})) { const e = (c.evidence || []).find(x => x.item === item); if (e) return e; } return null; };
  const evv = (s, item, f) => { const e = evOf(s, item); if (!e) return '<span class="mute">—</span>'; if (e.status === 'unknown' || e.value == null) return '<span class="tier pen">unknown</span>'; return f ? f(e.value) : esc(String(e.value)); };
  const OPENQ = {'confirmed service (will-serve letter)': 'will-serve letter', 'utility capacity for new connections': 'utility capacity', 'line-extension distance and cost': 'line-extension cost',
    'road frontage, ft': 'legal access and frontage', '1% floodplain share': 'floodplain mapping', 'active mineral lease': 'mineral lease', 'homestead exemption': 'homestead status'};
  const dslRows = [
    ['Develop &amp; sell lots', s => { const d = D(s); return d && d.score != null ? `<b style="font-size:20px">${fmt(d.score, 1)}</b> <span class="small mute">heuristic range ${fmt(d.band[0], 1)}–${fmt(d.band[1], 1)}</span>` : '—'; }],
    ['Gates', s => { const d = D(s); return !d ? '—' : d.gates_passed ? '<span class="tier fact">passed</span>' : `<span class="tier pen">blocked</span> ${esc(d.blocking.map(g => g.reason).join('; '))}`; }],
    ['Financial evidence', s => { const L = (D(s) || {}).lots || {}; return L.financial_status ? `<span class="tier ${L.financial_status === 'supported' ? 'fact' : 'pen'}">${esc(FIN_SHORT[L.financial_status] || L.financial_status)}</span>` : '—'; }],
    ['Acquisition acreage', s => { const a = (D(s) || {}).acreage; return a ? `${fmt(a.acquisition_acres, 1)} <span class="small mute">${a.legal_acres != null ? 'district legal' : 'mapped'}</span>` : fmt(s.acres); }],
    ['Mapped polygon', s => { const a = (D(s) || {}).acreage; return a ? `${fmt(a.polygon_acres, 1)}${a.material_discrepancy ? ` <span class="warn small">${fmt(a.discrepancy_pct)}% apart — survey</span>` : ''}` : '—'; }],
    ['Net developable (est.)', s => { const a = (D(s) || {}).acreage; return a && a.net_developable_acres != null ? `${fmt(a.net_developable_acres)} <span class="tier est">estimated</span>` : '—'; }],
    ['Water', s => { const e = evOf(s, 'water service area (CCN)'); return e && e.value ? `${esc(e.value)} CCN${e.holders > 1 ? 's' : ''} <span class="small mute">${esc(e.treatment || '')} — overlap, not confirmed service</span>` : 'wells (no CCN covering half the tract)'; }],
    ['Wastewater', s => { const sw = evOf(s, 'sewer service area (CCN)'); const sp = evOf(s, 'septic absorption-field rating'); return `${sw && sw.value ? esc(sw.value) + ' sewer CCN' + (sw.holders > 1 ? 's' : '') : 'no sewer CCN'} · septic ${sp && sp.value ? esc(sp.value) : 'not rated'} <span class="small mute">(soil survey)</span>`; }],
    ['1% floodplain', s => evv(s, '1% floodplain share', v => `${fmt(100 * v, 1)}% of the tract`)],
    ['Slope', s => { const m = evOf(s, 'mean slope inside the parcel, %'); const o = evOf(s, 'share of the parcel steeper than 15%'); return m && m.value != null ? `mean ${fmt(m.value, 1)}% · ${fmt(100 * ((o && o.value) || 0), 1)}% over 15%` : '<span class="tier pen">unknown</span>'; }],
    ['Road frontage', s => evv(s, 'road frontage, ft', v => `${fmt(v)} ft on a mapped road <span class="small mute">(not legal access)</span>`) + ` <span class="small mute">· highway ${mi(s.overview.highway_m)}</span>`],
    ['Jurisdiction', s => esc(s.overview.in_city && s.overview.in_city !== 'NONE' ? 'in ' + s.overview.in_city : s.overview.etj_of && s.overview.etj_of !== 'NONE' ? s.overview.etj_of + ' ETJ' : 'unincorporated')],
    ['Open questions', s => { const d = D(s); if (!d) return '—'; const qs = (d.missing_data || []).map(e => OPENQ[e.item]).filter(Boolean); const a = d.acreage || {}; if (a.material_discrepancy) qs.push('survey: legal vs mapped acreage'); if ((d.lots || {}).financial_status === 'insufficient_evidence') qs.push('absorption study'); return esc([...new Set(qs)].join(' · ')); }],
  ];
  const hasDsl = ss.some(s => D(s) && D(s).score != null);
  v.innerHTML = `<div class="row"><h1 style="margin:0">Compare sites</h1>${hasDsl ? '<span class="small mute">screened for develop and sell lots; readiness detail below</span>' : ''}${t0 && !hasDsl ? `<span class="small mute">scored for ${esc(t0.label || USE_LABEL[t0.use] || t0.use)} · ${fmt(t0.load_mw)} MW · ${fmt(t0.water_afy)} acre-ft/yr · ${fmt(t0.acres[0])}–${fmt(t0.acres[1])} acres</span>` : ''}${canEdit && ss.filter(Boolean).length >= 2 ? `<button class="right sm pri" id="cmpMemo">Comparison memo</button>` : '<span class="right"></span>'}<button class="sm" id="clearCmp">Clear tray</button></div>${s0.weights && !hasDsl ? `<p class="small mute" style="margin:6px 0 0">Every column is scored against the same target; the rows follow its weights — ${esc(weightsLine(s0))}. A dash is an input not measured, never a finding of none.</p>` : ''}${hasDsl ? `<h2 style="margin:14px 0 6px">Develop and sell lots — screening comparison</h2><div class="tbl" id="dslCompare"><table><thead><tr><th></th>${ss.map(s => `<th>${s ? esc(s.county) + ' ' + esc(s.apn) : '—'}</th>`).join('')}</tr></thead><tbody>${dslRows.map(([k, f]) => `<tr><th>${k}</th>${ss.map(s => `<td>${s ? f(s) : '—'}</td>`).join('')}</tr>`).join('')}</tbody></table></div><h2 style="margin:18px 0 6px">Readiness detail</h2>` : ''}<div class="tbl" style="margin-top:12px"><table><thead><tr><th><span class="sr">Actions</span></th>${ss.map((s, i) => `<th>${s ? `<a href="#/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}">${esc(s.county)} ${esc(s.apn)}</a>` : esc(l[i].county + ' ' + l[i].apn)}</th>`).join('')}</tr></thead><tbody>
    ${rows.map(([k, f]) => `<tr><th>${k}</th>${ss.map(s => `<td>${s ? f(s) : '—'}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  $('#clearCmp').onclick = () => { store.set('compare', []); route(); };
  if ($('#cmpMemo')) $('#cmpMemo').onclick = press(async (own, b) => { b.textContent = 'Writing…';
    try { const r = await api('/api/reports/compare', {body: {sites: l.map(x => ({county: x.county, apn: x.apn})), ...(ct || {})}}); toast(`Comparison memo ready in ${r.seconds}s — ${r.sites} sites, ${r.likely_go} likely go`); window.open(r.url, '_blank'); }
    finally { b.textContent = 'Comparison memo'; } });
}

/* ------------------------------------------------------------ projects --- */
async function projects(which = '') {
  const archived = which === 'archived' && ME.user.role !== 'external';
  const pl = await api(`/api/projects${archived ? '?archived=1' : ''}`); if (!archived) PROJECTS = pl.projects; const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  const fn = archived ? null : await api('/api/pipeline', {quiet: true}).catch(() => null);
  const funnel = fn && (fn.live || fn.closed || fn.rejected) ? `<div class="card" id="funnel" style="margin-top:14px"><div class="up">${pres() ? 'Across the projects' : 'Across the pipelines'}</div>
    <div class="row small" style="margin-top:6px;flex-wrap:wrap;gap:6px">${ME.stages.filter(st => fn.by_stage[st]).map(st => `<span class="pill stage">${esc(STAGE_LABEL[st])} ${fn.by_stage[st]}</span>`).join('')}</div>
    <p class="small" style="margin:8px 0 4px"><b>${fn.live}</b> live${fn.stale ? `, <a class="ul" href="#/sites">${fn.stale} stale</a> past ${fn.stale_days} days` : ''} · <b>${fn.closed}</b> closed · <b>${fn.rejected}</b> rejected${fn.win_rate != null ? ` · won ${Math.round(fn.win_rate * 100)}% of the decided` : ''} · ${fn.moves_30d} move${fn.moves_30d === 1 ? '' : 's'} and ${fn.added_30d} joined in thirty days</p>
    <div class="grid g2" style="margin-top:6px"><div>${Object.keys(fn.days_by_stage).length ? `<div class="tbl"><table class="small"><caption class="sr">Median days at each stage</caption><thead><tr><th>Stage</th><th class="n">Median days</th><th class="n">Stays</th></tr></thead><tbody>${ME.stages.filter(st => fn.days_by_stage[st]).map(st => `<tr><td>${esc(STAGE_LABEL[st])}</td><td class="n">${fn.days_by_stage[st].median_days}</td><td class="n">${fn.days_by_stage[st].n}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small mute">No site has moved on from a stage yet, so there are no days to measure.</p>'}</div>
    <div>${fn.reasons.length ? `<div class="up">Why sites were rejected</div><ul class="small" style="margin:4px 0;padding-left:18px">${fn.reasons.map(r => `<li>${esc(r.reason)} <span class="mute">· ${r.n}</span></li>`).join('')}</ul>` : '<p class="small mute">No site has been rejected with a reason yet.</p>'}</div></div></div>` : '';
  $('#view').innerHTML = `<div class="row"><h1 style="margin:0">${archived ? 'Archived projects' : 'Projects'}</h1>${ME.user.role !== 'external' ? `<a class="chip" href="${archived ? '#/projects' : '#/projects/archived'}" style="margin-left:10px">${archived ? '← Live projects' : 'Archived'}</a>` : ''}${canEdit && !archived ? '<button class="pri right" id="newProj">New project</button>' : ''}</div>
  ${archived ? `<p class="mute small">${pres() ? 'Set aside, with their tracts and memos kept.' : 'Set aside, with their pipelines and memos kept; open one and press Reopen to bring it back.'}</p>` : ''}${funnel}
  <div class="grid g2" style="margin-top:14px">${pl.projects.map(p => `<a class="card" href="#/project/${p.id}" style="color:inherit"><div class="row"><b>${esc(p.name)}</b><span class="mute small right">${esc(USE_LABEL[p.use] || p.use || '')}</span></div><p class="small mute">${ownText(p, 'description') || ownText(p, 'criteria_text')}</p>
    <div class="row small">${Object.entries(p.counts || {}).map(([k, v]) => `<span class="pill stage">${esc(STAGE_LABEL[k] || k)} ${v}</span>`).join('') || '<span class="mute">no sites yet</span>'}</div><div class="small mute" style="margin-top:6px">${p.members.length} member${p.members.length === 1 ? '' : 's'} · updated ${day(p.updated)}</div></a>`).join('') || '<p class="mute">No projects yet.</p>'}</div>`;
  if (canEdit && !archived) $('#newProj').onclick = () => { openDrawer(`<h2 style="margin-top:0">New project</h2><label class="small mute">Name</label><input id="pn" style="width:100%"><label class="small mute" style="display:block;margin-top:10px">Acquisition criteria, in plain language</label><textarea id="pc" placeholder="e.g. ${esc('Industrial site 50 to 300 acres within 10 miles of an interstate exit in the DFW region, rail within 2 miles')}"></textarea><label class="small mute" style="display:block;margin-top:10px">Description</label><input id="pd" style="width:100%"><div style="margin-top:12px"><button class="pri" id="pgo">Create</button></div>`);
    $('#pgo').onclick = press(async own => { const r = await api('/api/projects', {body: {name: $('#pn').value, criteria_text: $('#pc').value, description: $('#pd').value}}); own.go('#/project/' + r.id, 'Project created'); }); };
}
async function project(id) {
  const p = await api(`/api/projects/${id}`); const canEdit = ['admin', 'analyst'].includes(ME.user.role); const byStage = {}; p.sites.forEach(s => (byStage[s.stage] = byStage[s.stage] || []).push(s));
  const v = $('#view');
  v.innerHTML = `<div class="row"><div><div class="up"><a href="#/projects">Projects</a> / ${esc(USE_LABEL[p.use] || p.use || '')}${p.archived ? ' / <span class="warn">archived</span>' : ''}</div><h1>${esc(p.name)}${p.archived && canEdit ? ' <button class="sm" id="reopenProj">Reopen</button>' : ''}</h1><p class="mute" style="margin:0">${esc(p.description || '')}</p></div>
    <span class="right"></span>${canEdit ? `<button id="runCrit" ${p.criteria_text ? '' : 'disabled'}>Run the criteria</button><button id="impList">Import a list</button><button id="pipeMemo" ${p.sites.length ? '' : 'disabled'}>Pipeline memo</button><button id="pktGo" ${p.sites.length ? '' : 'disabled'} title="Every live site's own memo bound into one document to send">Packet</button><button id="rescoreNow" ${p.sites.length ? '' : 'disabled'} title="Re-score the live sites against the target now, with every verified answer and document read">Re-score now</button><button id="editProj">Edit</button><button id="copyProj">Copy</button>` : ''}<select id="pexp" aria-label="Export format"><option value="csv">CSV</option><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="xlsx">Excel</option></select><button id="pexpGo">Export pipeline</button></div>
  ${p.criteria_text ? `<div class="card" style="margin:12px 0"><div class="up">Criteria</div><p style="margin:4px 0">${esc(p.criteria_text)}</p><div>${(p.profile?.understood || []).map(u => `<span class="chip static">${esc(u)}</span>`).join('')}${(p.profile?.ignored || []).length ? `<span class="chip static bad">not read: ${esc(p.profile.ignored.join(', '))}</span>` : ''}</div></div>` : ''}
  <div id="pjWeek" class="card" style="margin:12px 0"><div class="up">This week</div><p class="mute small">Reading the week…</p></div>
  <h2>Pipeline · ${p.sites.length} sites</h2>
  <div class="board" tabindex="0" aria-label="Pipeline board, scrolls sideways">${ME.stages.map(st => `<div class="col"><h2 class="colh">${esc(STAGE_LABEL[st])} <span>${(byStage[st] || []).length}</span></h2>${(byStage[st] || []).map(s => `<div class="scard" data-id="${s.id}">${canEdit ? `<input type="checkbox" class="sel" data-id="${s.id}" aria-label="Select ${esc(s.county)} ${esc(s.apn)}" style="float:right;margin:0 0 0 6px">` : ''}<b>${esc(s.county)} ${esc(s.apn)}</b><br>${fmt(s.acres)} ac · <b>${sc(s.readiness)}</b> ${pill(s.verdict)}${s.days_in_stage != null ? ` <span class="small ${s.stale ? 'warn' : 'mute'}" title="Days at this stage">${s.days_in_stage} d${s.stale ? ' · stale' : ''}</span>` : ''}${s.assignee ? `<div class="small">→ ${esc(s.assignee)}</div>` : ''}${s.stage_reason ? `<div class="mute small">${esc(s.stage_reason)}</div>` : ''}</div>`).join('')}</div>`).join('')}</div>
  <div class="grid g3" style="margin-top:18px">
    <div class="card"><h2 style="margin:0 0 6px">Saved searches</h2>${p.searches.map(s => `<p class="small"><a class="ul" href="#/searches">${esc(s.name)}</a> · ${s.last_counts ? `${fmt(s.last_counts.qualified)} qualified, ${s.last_counts.tier1} Tier 1` : 'not run yet'} · ${s.monitor ? 'monitored' : 'not monitored'}</p>`).join('') || '<p class="mute small">None. Save a search into this project from AI Search.</p>'}</div>
    <div class="card"><h2 style="margin:0 0 6px">Deadlines</h2>${(p.tasks || []).length ? `<ul class="t small">${p.tasks.slice(0, 12).map(k => `<li class="${k.overdue ? 'overdue' : ''}"><span class="mute">${k.due_at ? (k.overdue ? 'overdue · ' : '') + dueDay(k.due_at) : 'no date'}</span> ${esc(k.title)} — <a class="ul" href="#/site/${encodeURIComponent(k.county)}/${encodeURIComponent(k.apn)}">${esc(k.county)} ${esc(k.apn)}</a>${k.assignee ? ` <span class="mute">${esc(k.assignee)}</span>` : ''}</li>`).join('')}</ul>` : `<p class="mute small">No open deadline${p.kept_back ? ' that is told to you' : ''} on this project's sites.</p>`}${p.kept_back ? `<p class="mute small">Not told here: ${esc(p.kept_back.deal)}.</p>` : ''}
      <h2 style="margin:12px 0 6px">Reports</h2>${p.reports.map(r => `<p class="small"><a class="ul" href="/r/${esc(r.token)}" target="_blank">${esc(r.title)}</a> <span class="mute">${day(r.created)}</span></p>`).join('') || (p.kept_back?.memos ? '' : '<p class="mute small">None yet.</p>')}${keptMemos(p.kept_back)}
      <h2 style="margin:12px 0 6px">People</h2>${p.members.map(m => `<p class="small">${esc(m.name || m.email)} · ${esc(m.role)}</p>`).join('') || '<p class="mute small">Everyone in the workspace (no external consultants assigned).</p>'}</div>
    <div class="card"><h2 style="margin:0 0 6px">Activity</h2>${p.activity.slice(0, 20).map(a => `<p class="small"><span class="mute">${when(a.at)}</span> ${esc(a.user || '')} · ${esc(a.kind)}: ${esc(a.text)}</p>`).join('') || '<p class="mute small">Nothing yet.</p>'}</div>
  </div>`;
  api(`/api/digest?days=7&project=${id}`).then(d => { const el = $('#pjWeek'); if (!el) return;
    el.innerHTML = `<div class="up">This week</div><p class="small">${esc(d.headline)}.</p><p class="small mute">${d.sites.added} joined · ${d.moves.n} stage move${d.moves.n === 1 ? '' : 's'} · ${d.kept_back ? '' : `${d.offers.n} offer${d.offers.n === 1 ? '' : 's'} · `}${d.documents.n} document${d.documents.n === 1 ? '' : 's'} read · ${d.answers.answered + d.answers.verified} question${d.answers.answered + d.answers.verified === 1 ? '' : 's'} answered · <span class="${d.tasks.overdue ? 'overdue' : ''}">${d.tasks.overdue} overdue</span>${d.kept_back && !d.reports.n ? '' : ` · ${d.reports.n} memo${d.reports.n === 1 ? '' : 's'}`}</p><p class="small"><a href="#/digest/7/${id}">Digest for this project →</a></p>`; }).catch(() => { const el = $('#pjWeek'); if (el) el.hidden = true; });
  v.querySelectorAll('.scard').forEach(c => c.onclick = e => { if (e.target.classList.contains('sel')) return; siteDrawer(+c.dataset.id, p); });
  if (p.archived && canEdit) $('#reopenProj').onclick = press(async own => { await api(`/api/projects/${p.id}`, {method: 'PATCH', body: {archived: false}}); toast('Reopened'); own.done(); });
  if (canEdit) {
    const bar = document.createElement('div'); bar.id = 'bulkBar'; bar.className = 'card row'; bar.hidden = true; bar.setAttribute('aria-live', 'polite');
    bar.style.cssText = 'position:sticky;bottom:8px;margin-top:10px;gap:8px;flex-wrap:wrap;align-items:center';
    bar.innerHTML = `<b id="bulkN">0 selected</b><label class="small mute" for="bulkStage">Move to</label><select id="bulkStage" aria-label="Stage for the selected sites">${ME.stages.map(st => `<option value="${st}">${STAGE_LABEL[st]}</option>`).join('')}</select><input id="bulkWhy" placeholder="Why? (required when rejecting or closing)" style="flex:1;min-width:220px" aria-label="Reason"><button class="pri sm" id="bulkGo">Move</button><button class="sm" id="bulkClear">Clear</button>`;
    v.querySelector('.board').after(bar);
    const picked = () => [...v.querySelectorAll('.sel:checked')].map(i => +i.dataset.id);
    const refresh = () => { const n = picked().length; bar.hidden = !n; $('#bulkN').textContent = `${n} selected`; };
    v.querySelectorAll('.sel').forEach(i => i.onchange = refresh);
    $('#bulkClear').onclick = () => { v.querySelectorAll('.sel:checked').forEach(i => { i.checked = false; }); refresh(); };
    $('#bulkGo').onclick = press(async own => { const ids = picked(); if (!ids.length) return;
      const r = await api(`/api/projects/${p.id}/move`, {body: {ids, stage: $('#bulkStage').value, reason: $('#bulkWhy').value}}); toast(`${r.moved} moved to ${STAGE_LABEL[r.stage]}${r.skipped ? `, ${r.skipped} already there` : ''}`); if (own.here()) clear('#bulkStage', '#bulkWhy'); own.done(); });
  }
  $('#pexpGo').onclick = () => download('/api/export', {format: $('#pexp').value, project_id: p.id}, 'acre-project');
  if (canEdit) {
    $('#runCrit').onclick = () => location.hash = '#/search/' + encodeURIComponent(p.criteria_text);
    $('#rescoreNow').onclick = press(async (own, b) => { b.textContent = 'Scoring…';
      try { const r = await api(`/api/projects/${p.id}/rescore`, {body: {}}); const gone = r.gone ? `; ${r.gone} saved under a number that no tract has any more, see Alerts` : '';
        toast((r.alerts ? `${r.sites} sites re-scored in ${r.seconds}s — ${r.alerts} moved: ${r.moved.map(m => `${m.county} ${m.apn} ${m.from == null ? '—' : Math.round(m.from)} → ${m.to == null ? '—' : Math.round(m.to)}`).join('; ')}` : `${r.sites} sites re-scored in ${r.seconds}s — nothing moved`) + gone, 6000); own.done(); }
      finally { b.textContent = 'Re-score now'; } });
    $('#pipeMemo').onclick = press(async (own, b) => { b.textContent = 'Writing…';
      try { const r = await api(`/api/projects/${p.id}/report`, {body: {}}); toast(`Pipeline memo ready in ${r.seconds}s — ${r.sites} sites, ${r.likely_go} likely go`); window.open(r.url, '_blank'); own.done(); }
      finally { b.textContent = 'Pipeline memo'; } });
    // the packet: what the client is sent — each live site's memo in full, bound behind one cover
    $('#pktGo').onclick = () => { const live = p.sites.filter(s_ => !DEAD_STAGES.includes(s_.stage));
      openDrawer(`<h2 style="margin-top:0">Send a packet</h2>
      <p class="small mute">One document, one link: a cover with the target and the funnel, a contents, then each site's own memo in full — the recommendation, every read with its tier, the county's rules, the price and the outstanding diligence. Twelve sites at most, because that is what a person reads in one sitting.</p>
      ${live.length ? `<fieldset style="border:1px solid var(--line2);border-radius:6px;padding:8px"><legend class="small mute">Sites</legend>
        ${live.map(s_ => `<label class="small" style="display:block"><input type="checkbox" class="pksel" value="${s_.id}" ${live.length <= 12 ? 'checked' : ''}> ${esc(s_.county)} ${esc(s_.apn)} — ${s_.readiness == null ? 'not scored' : Math.round(s_.readiness)}${s_.verdict ? ' · ' + esc(s_.verdict) : ''}</label>`).join('')}
      </fieldset>` : '<p class="warn small">No live site to send: a packet is built from the sites still being worked.</p>'}
      <label class="small mute" style="display:block;margin-top:8px">A line for the cover (optional)<textarea id="pkNote" rows="2" maxlength="600" style="width:100%"></textarea></label>
      <div class="row" style="margin-top:10px"><button class="pri" id="pkMake" ${live.length ? '' : 'disabled'}>Write the packet</button><span class="small mute" id="pkMsg"></span></div>`);
      const count = () => [...document.querySelectorAll('.pksel:checked')].map(i => +i.value);
      document.querySelectorAll('.pksel').forEach(i => { i.onchange = () => { const n = count().length;
        $('#pkMake').disabled = !n || n > 12; $('#pkMsg').textContent = n > 12 ? 'Twelve at most' : n ? `${n} site${n === 1 ? '' : 's'}` : 'Tick at least one'; }; });
      $('#pkMake').onclick = press(async (own, b) => { const ids = count(); b.textContent = 'Writing…';
        try { const r = await api(`/api/projects/${p.id}/packet`, {body: {sites: ids, note: $('#pkNote').value || null}});
          toast(`Packet ready in ${r.seconds}s — ${r.sites} site${r.sites === 1 ? '' : 's'}${r.left_out.length ? `, ${r.left_out.length} left out (no longer in the index)` : ''}`, 6000);
          window.open(r.url, '_blank'); own.done(); }
        finally { b.textContent = 'Write the packet'; } }); };
    $('#impList').onclick = () => { openDrawer(`<h2 style="margin-top:0">Import a parcel list</h2>
      <p class="small mute">A broker's sheet, a client's target list, a county's surplus list: a CSV with a county and an account per line (a header naming them is read; without one the columns are county, account, note). Every account the index holds joins this pipeline at <i>identified</i>, scored against the project's target; every other line is answered by name.</p>
      <label class="small mute">File <input type="file" id="ilFile" accept=".csv,text/csv,.txt"></label>
      <label class="small mute" style="display:block;margin-top:10px">Or paste the lines<textarea id="ilText" rows="6" style="width:100%" placeholder="County,Account,Note&#10;Bell,R71307,broker A&#10;Williamson,R641664"></textarea></label>
      <div class="row" style="margin-top:12px"><button class="pri" id="ilGo">Import</button></div><div id="ilOut" class="small" aria-live="polite" style="margin-top:10px"></div>`);
      const show = out => { const bad = out.results.filter(r => r.status !== 'added' || r.asked);
        $('#ilOut').innerHTML = `<p><b>${out.added}</b> added · ${out.already} already in the project · ${out.not_found} not in the index · ${out.missing} missing a county or an account (${out.rows} lines).</p>` +
          (bad.length ? `<div class="tbl"><table><thead><tr><th>Line</th><th>County</th><th>Account</th><th>Why</th></tr></thead><tbody>${bad.slice(0, 60).map(r => `<tr><td class="n">${r.line}</td><td>${esc(r.county)}</td><td>${esc(r.asked || r.apn)}</td><td>${r.status === 'added' ? 'added: ' : ''}${esc(r.why || r.status)}</td></tr>`).join('')}</tbody></table></div>` : '') +
          (out.added ? `<p><button class="sm" id="ilDone">Show the pipeline</button></p>` : '');
        if ($('#ilDone')) $('#ilDone').onclick = () => { closeDrawer(); route(); }; };
      $('#ilGo').onclick = press(async own => { const f = $('#ilFile').files[0], text = $('#ilText').value; if (!f && !text.trim()) { toast('Pick a CSV or paste the lines'); return; }
        const out = await api(`/api/projects/${p.id}/import`, {body: f ? {content_b64: await base64Of(f)} : {text}});
        if (!own.here()) { toast(`${out.added} added to ${p.name}`); return; } show(out); if (out.added) DUE = location.hash; }); };
    $('#copyProj').onclick = () => { openDrawer(`<h2 style="margin-top:0">Copy project</h2><p class="small mute">The criteria, the target, the description and the consultants on it come along, and each site with its score and holder; the tasks, offers, contacts, documents, questions, memos and saved searches stay with this one.</p><label class="small mute">Name</label><input id="cpName" style="width:100%" value="${esc(p.name)} (copy)" aria-label="Name of the copy"><label class="small" style="display:block;margin-top:10px"><input type="checkbox" id="cpSites" checked ${p.sites.length ? '' : 'disabled'}> Bring the ${p.sites.length} site${p.sites.length === 1 ? '' : 's'} along</label><label class="small" style="display:block;margin-top:6px"><input type="checkbox" id="cpKeep"> Keep each site where it stands (otherwise every site starts at Identified)</label><div style="margin-top:12px"><button class="pri" id="cpGo">Copy</button></div>`);
      $('#cpGo').onclick = press(async own => { const r = await api(`/api/projects/${p.id}/copy`, {body: {name: $('#cpName').value, sites: $('#cpSites').checked, stage: $('#cpKeep').checked ? 'keep' : 'reset'}}); toast(`Copied — ${r.sites} site${r.sites === 1 ? '' : 's'}`); own.go(`#/project/${r.id}`, `${r.name || 'The copy'} is on the Projects page`); }); };
    $('#editProj').onclick = press(async () => { const mine = nextSheet(), tm = await api('/api/team'); if (!mine()) return; openDrawer(`<h2 style="margin-top:0">Edit project</h2><label class="small mute">Name</label><input id="en" style="width:100%" value="${esc(p.name)}"><label class="small mute" style="display:block;margin-top:10px">Criteria</label><textarea id="ec">${esc(p.criteria_text || '')}</textarea><label class="small mute" style="display:block;margin-top:10px">Description</label><input id="ed" style="width:100%" value="${esc(p.description || '')}">
      <h3>External consultants on this project</h3>${tm.users.filter(u => u.role === 'external').map(u => `<label class="row small"><input type="checkbox" class="mem" value="${u.id}" ${p.members.some(m => m.id === u.id) ? 'checked' : ''}> ${esc(u.name || u.email)}</label>`).join('') || '<p class="mute small">Invite an external consultant from Team first.</p>'}
      <div class="row" style="margin-top:12px"><button class="pri" id="ego">Save</button><button id="earch" class="right">Archive project</button></div>`);
      $('#ego').onclick = press(async own => { await api(`/api/projects/${p.id}`, {method: 'PATCH', body: {name: $('#en').value, criteria_text: $('#ec').value, description: $('#ed').value, members: [...document.querySelectorAll('.mem:checked')].map(x => +x.value)}}); own.done(); });
      $('#earch').onclick = press(async own => { await api(`/api/projects/${p.id}`, {method: 'PATCH', body: {archived: true}}); own.go('#/projects', `${p.name} is archived`); }); });
  }
}
async function siteDrawer(id, p, same = false) {
  const mine = nextSheet(), s = await api(`/api/sites/${id}`); if (!mine()) return; const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  openDrawer(`<div class="up">${esc(p?.name || '')}</div><h2 style="margin:4px 0"><a href="#/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}">${esc(s.county)} ${esc(s.apn)} →</a></h2>
    <p>${fmt(s.acres)} acres · readiness <b>${sc(s.readiness)}</b> ${pill(s.verdict)} · added ${day(s.added)}</p>
    ${(s.snapshot?.highlights || []).slice(0, 4).map(h => `<p class="small">· ${esc(h)}</p>`).join('')}
    <h3>Stage</h3><div class="row"><select id="stSel" aria-label="Stage" ${canEdit ? '' : 'disabled'}>${ME.stages.map(st => `<option value="${st}" ${st === s.stage ? 'selected' : ''}>${STAGE_LABEL[st]}</option>`).join('')}</select></div>
    <input id="stWhy" placeholder="Why? (required when rejecting or closing — this is what Acre learns from)" style="width:100%;margin-top:8px" ${canEdit ? '' : 'disabled'}>
    ${canEdit ? '<div style="margin-top:8px"><button class="pri sm" id="stGo">Move</button></div>' : ''}
    <h3>Assigned to</h3><div class="row"><select id="asgSel" aria-label="Assigned to" ${canEdit ? '' : 'disabled'}><option value="">${esc(s.assignee || 'Nobody')}</option></select><span class="small mute">who is working this site</span></div>
    <div class="row" style="margin-top:8px">${ME.user.id ? `<button class="sm" id="watchBtn" aria-pressed="${s.watching ? 'true' : 'false'}">${s.watching ? 'Following ✓' : 'Follow'}</button>` : ''}<span class="small mute" id="watchN">${s.watchers ? `${s.watchers} following` : 'nobody following yet'} — a follower gets an alert of their own when the site moves, gets a note${ME.user.role === 'external' ? '' : ', an offer'} or a verified answer</span></div>
    <h3>Note</h3><textarea id="note" placeholder="What you learned — a call, a document, a number. @name or @email tells a colleague" aria-describedby="noteHint"></textarea><p class="mute small" id="noteHint" style="margin:4px 0 0">@ a colleague's first name or email to send them an alert.</p><div style="margin-top:6px"><button class="sm" id="noteGo">Add note</button> ${canEdit ? '<button class="sm" id="memoGo">Generate memo</button>' : ''}</div>
    <h3>History</h3>${s.events.map(e => `<p class="small"><span class="mute">${when(e.at)}</span> ${esc(e.user || '')} · <b>${esc(e.kind)}</b> ${esc(e.text)}</p>`).join('')}
    ${canEdit ? '<p style="margin-top:14px"><button class="sm" id="delSite">Remove from project</button></p>' : ''}`, same);
  // one thing of the drawer is on file: where another stands typed in it, a note perhaps, it stays open, and the board behind is drawn once it is closed
  const done = own => { if (own.here() && typed($('#drawer'))) { DUE = location.hash; return siteDrawer(id, p, true); } own.done(); };
  const sel = $('#asgSel'); api('/api/team', {quiet: true}).then(t => { sel.innerHTML = '<option value="">Nobody</option>' + t.users.map(u => `<option value="${u.id}" ${u.id === s.assigned_to ? 'selected' : ''}>${esc(u.name || u.email)}</option>`).join(''); }).catch(() => {});
  if ($('#watchBtn')) $('#watchBtn').onclick = press(async own => { const r = await api(`/api/sites/${id}/watch`, {method: s.watching ? 'DELETE' : 'POST'}); toast(r.watching ? `Following ${r.county} ${r.apn}` : `No longer following ${r.county} ${r.apn}`); if (own.here()) await siteDrawer(id, p, true); });
  if (canEdit) {
    sel.onchange = press(async own => { await api(`/api/sites/${id}`, {method: 'PATCH', body: {assigned_to: sel.value || null}}); toast(sel.value ? 'Assigned' : 'Unassigned'); settle(sel, true); await done(own); });
    $('#stGo').onclick = press(async own => { const st = $('#stSel'), why = $('#stWhy'), there = st.value === s.stage; if (there && !why.value.trim()) { toast(`It is at ${STAGE_LABEL[s.stage]} already`); return; }
      await api(`/api/sites/${id}`, {method: 'PATCH', body: {stage: st.value, reason: why.value}}); toast(there ? 'The reason is on file' : 'Moved'); settle(st, true); why.value = ''; await done(own); });
    $('#memoGo').onclick = press(async () => { const r = await api('/api/reports', {body: {county: s.county, apn: s.apn, site_id: s.id, project_id: s.project_id}}); toast(`Memo ready in ${r.seconds}s`); window.open(r.url, '_blank'); });
    $('#delSite').onclick = press(async own => { await api(`/api/sites/${id}`, {method: 'DELETE'}); own.done(); });
  }
  $('#noteGo').onclick = press(async own => { const box = $('#note'), n = box.value.trim(); if (!n) return; await api(`/api/sites/${id}`, {method: 'PATCH', body: {note: n}});
    if (box.value.trim() === n) box.value = ''; if (own.here()) await siteDrawer(id, p, true); else toast('Note added'); });
}

/* ------------------------------------------------------ saved searches --- */
async function searches() {
  const r = await api('/api/searches'); const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  $('#view').innerHTML = `<h1>Saved searches</h1>${r.monitor_note ? `<p class="small warn">${esc(r.monitor_note)}.</p>` : ''}<p class="mute small">Each one re-runs on the monitor's schedule; ${pres() ? 'a tract that comes onto its list, or leaves it, becomes an alert. Run opens the list.' : 'a parcel entering or leaving Tier 1 becomes an alert. Run opens the results with what entered and left since the last run, the new rows marked.'}</p>
  <div class="tbl"><table><thead><tr><th>Name</th><th>Criteria</th><th>Project</th><th class="n">${pres() ? 'Meet it' : 'Qualified'}</th><th class="n">${pres() ? 'Listed' : 'Tier 1'}</th><th>Last run</th><th>Monitor</th><th><span class="sr">Actions</span></th></tr></thead><tbody>
  ${r.searches.map(s => `<tr><td><b>${esc(s.name)}</b></td><td class="small">${pres() && !s.text ? `<span class="mute">${NOT_SHOWN}</span>` : esc(s.text)}${s.area ? ` <span class="pill stage" style="white-space:normal">${esc(s.area.label)}</span>` : ''}${pres() && s.last_counts && s.last_counts.cut_in ? `<div class="mute">The list is cut in ${esc(s.last_counts.cut_in)} County: no alert from there on.</div>` : ''}</td><td>${s.project ? `<a href="#/project/${s.project_id}">${esc(s.project)}</a>` : ''}</td><td class="n">${s.last_counts ? fmt(pres() ? s.last_counts.matched : s.last_counts.qualified) : '—'}</td><td class="n">${s.last_counts ? (pres() ? fmt(s.last_counts.listed) : s.last_counts.tier1) : '—'}</td><td class="small">${when(s.last_run)}</td>
    <td>${canEdit ? `<input type="checkbox" class="mon" aria-label="Monitor ${esc(s.name)}" data-id="${s.id}" ${s.monitor ? 'checked' : ''}>` : (s.monitor ? 'on' : 'off')}</td><td class="row"><button class="sm run" data-id="${s.id}">Run</button>${pres() && !s.text ? '' : `<a class="chip ssOpen" data-id="${s.id}" href="#/search/${encodeURIComponent(s.text)}">Open</a>`}${canEdit ? `<button class="sm del" data-id="${s.id}">Delete</button>` : ''}</td></tr>`).join('') || `<tr><td colspan="8" class="mute">None yet${pres() ? '.' : ' — save one from AI Search.'}</td></tr>`}</tbody></table></div>`;
  const inside = p => { AREA = p && p.area && p.text ? {...p.area, for: p.text} : null; };      // the map area the page that opens is to screen inside
  document.querySelectorAll('.ssOpen').forEach(a => a.onclick = () => inside(r.searches.find(s => s.id === +a.dataset.id)));
  document.querySelectorAll('.run').forEach(b => b.onclick = press(async own => { const last = turnOf($('#view')), f = await api(`/api/searches/${b.dataset.id}/run`, {method: 'POST'}); const since = `${f.since && f.since.read_anew ? ', its sentence read differently than at its last run' : f.since && !f.since.first ? `, ${f.since.entered.length} entered and ${f.since.left.length} left since the last run${f.since.cut_in ? ` in the counties before ${f.since.cut_in}: the list is cut there, and the rest was not compared` : ''}` : ''}${f.new_alerts ? `, ${f.new_alerts} new alert(s)` : ''}`;
    if (pres()) { toast(`${fmt(f.matched)} meet it, ${fmt((f.rows || []).length)} listed${since}`, f.since && f.since.cut_in ? 8000 : 2600); if (!own.here() || !last()) return; inside(f.profile); if (f.profile && f.profile.text && ME.user.role !== 'external') location.hash = '#/search/' + encodeURIComponent(f.profile.text); else route(); return; }
    toast(`${fmt(f.qualified)} qualified, ${f.tier1.length} Tier 1${since}`); if (!own.here() || !last()) return; LAST = f; AREA = null; location.hash = '#/search/' + encodeURIComponent(f.profile.text); }));
  document.querySelectorAll('.mon').forEach(c => c.onchange = press(() => api(`/api/searches/${c.dataset.id}`, {method: 'PATCH', body: {monitor: c.checked ? 1 : 0}})));
  document.querySelectorAll('.del').forEach(b => b.onclick = press(async own => { await api(`/api/searches/${b.dataset.id}`, {method: 'DELETE'}); own.done(); }));
}

/* --------------------------------------------------------------- sites --- */
async function sites(stage, who) {
  if (stage === 'all') stage = ''; const mine = who === 'mine'; const watching = who === 'watching'; const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  const r = await api('/api/sites?' + (stage ? 'stage=' + stage + '&' : '') + (mine ? 'mine=1' : watching ? 'watching=1' : ''));
  // the list as a working list: a word filters it, a sort orders it, the export takes what is shown, and a tick survives both
  const SORTS = {updated: ['Updated, newest first', (a, b) => (b.updated || 0) - (a.updated || 0)], ...(pres() ? {} : {score: ['Score, highest first', (a, b) => (b.readiness || 0) - (a.readiness || 0)]}),
                 acres: ['Acres, largest first', (a, b) => (b.acres || 0) - (a.acres || 0)], stage: ['Stage, furthest along first', (a, b) => ME.stages.indexOf(b.stage) - ME.stages.indexOf(a.stage)],
                 county: ['County, then account', (a, b) => (a.county + ' ' + a.apn).localeCompare(b.county + ' ' + b.apn)],
                 age: ['Longest at the stage first', (a, b) => (b.days_in_stage || 0) - (a.days_in_stage || 0)]};
  const scope = (stage ? ' at ' + STAGE_LABEL[stage] : '') + (mine ? ', assigned to you' : watching ? ', that you follow' : ''); const held = pres() ? ' on file' : ' in the pipeline';
  $('#view').innerHTML = `<div class="row"><h1 style="margin:0">Sites</h1><span class="mute small" id="stN" aria-live="polite">${r.sites.length}${held}${scope}</span><label class="small right"><input type="checkbox" id="stMine" ${mine ? 'checked' : ''}> Assigned to me</label><label class="small"><input type="checkbox" id="stWatch" ${watching ? 'checked' : ''}> Following</label><select id="stF" aria-label="Filter by stage"><option value="">All stages</option>${ME.stages.map(s => `<option value="${s}" ${s === stage ? 'selected' : ''}>${STAGE_LABEL[s]}</option>`).join('')}</select></div>
  <div class="row small" style="margin-top:8px;gap:10px;flex-wrap:wrap"><input id="stQ" placeholder="Filter by county, account, project, person, ${pres() ? 'stage' : 'verdict'} or reason" aria-label="Filter the list" style="flex:1;min-width:260px"><label>Sort <select id="stSort" aria-label="Sort by">${Object.entries(SORTS).map(([k, [l]]) => `<option value="${k}">${l}</option>`).join('')}</select></label><select id="sexp" aria-label="Export format"><option value="csv">CSV</option><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="xlsx">Excel</option></select><button id="sexpGo">Export the list</button></div>
  <div class="tbl" style="margin-top:12px"><table><caption class="sr">Sites</caption><thead><tr>${canEdit ? '<th><span class="sr">Select</span></th>' : ''}<th>County</th><th>Parcel</th><th class="n">Acres</th>${pres() ? '' : '<th class="n">Score</th><th>Verdict</th>'}<th>Stage</th><th class="n">At stage</th><th>Assigned to</th><th>Why</th><th>Project</th><th>Updated</th></tr></thead><tbody id="stBody"></tbody></table></div>`;
  const v = $('#view'); const picked = new Set(); let refresh = () => {};
  const shown = () => { const qq = $('#stQ').value.trim().toLowerCase(); const k = $('#stSort').value;
    return r.sites.filter(s => !qq || [s.county, s.apn, s.project, s.assignee, s.stage_reason, STAGE_LABEL[s.stage], s.verdict, s.stale ? 'stale' : ''].some(x => (x || '').toLowerCase().includes(qq))).sort(SORTS[k] ? SORTS[k][1] : SORTS.updated[1]); };
  const draw = () => {
    const rows = shown(); const ids = new Set(rows.map(s => s.id)); [...picked].forEach(id => { if (!ids.has(id)) picked.delete(id); });
    $('#stBody').innerHTML = rows.map(s => `<tr class="click" data-c="${esc(s.county)}" data-a="${esc(s.apn)}">${canEdit ? `<td><input type="checkbox" class="ssel" data-id="${s.id}" ${picked.has(s.id) ? 'checked' : ''} aria-label="Select ${esc(s.county)} ${esc(s.apn)}"></td>` : ''}<td>${esc(s.county)}</td><td class="mono">${esc(s.apn)}</td><td class="n">${fmt(s.acres)}</td>${pres() ? '' : `<td class="n"><b>${sc(s.readiness)}</b></td><td>${pill(s.verdict)}</td>`}<td><span class="pill stage">${esc(STAGE_LABEL[s.stage] || s.stage)}</span></td><td class="n small">${s.days_in_stage} d${s.stale ? ` <span class="warn" title="No move in ${s.days_in_stage} days">stale</span>` : ''}</td><td class="small">${s.assignee ? esc(s.assignee) : '<span class="mute">—</span>'}</td><td class="small">${esc(s.stage_reason || '')}</td><td>${s.project ? `<a href="#/project/${s.project_id}">${esc(s.project)}</a>` : ''}</td><td class="small">${day(s.updated)}</td></tr>`).join('')
      || `<tr><td colspan="${(canEdit ? 12 : 11) - (pres() ? 2 : 0)}" class="mute">${r.sites.length ? 'No site matches the filter.' : mine ? 'Nothing is assigned to you. Assign a site from its card on the board, or tick sites here and assign them to yourself.' : watching ? `You follow no site yet. Follow one from its card on the board, and its moves, notes${ME.user.role === 'external' ? '' : ', offers'} and verified answers become alerts of your own.` : 'No sites yet.'}</td></tr>`;
    const nStale = rows.filter(s => s.stale).length;
    $('#stN').textContent = (rows.length === r.sites.length ? `${r.sites.length}` : `${rows.length} of ${r.sites.length}`) + held + scope + (nStale ? `, ${nStale} stale` : '');
    bindRows(v); v.querySelectorAll('.ssel').forEach(i => { i.onclick = e => e.stopPropagation(); i.onchange = () => { if (i.checked) picked.add(+i.dataset.id); else picked.delete(+i.dataset.id); refresh(); }; });
    refresh();
  };
  const go = () => location.hash = '#/sites/' + ($('#stF').value || 'all') + ($('#stMine').checked ? '/mine' : $('#stWatch').checked ? '/watching' : '');
  $('#stWatch').onchange = () => { if ($('#stWatch').checked) $('#stMine').checked = false; go(); };
  $('#stF').onchange = go; $('#stMine').onchange = () => { if ($('#stMine').checked) $('#stWatch').checked = false; go(); }; $('#stQ').oninput = draw; $('#stSort').onchange = draw;
  $('#sexpGo').onclick = () => { const rows = shown(); if (!rows.length) { toast('Nothing to export'); return; }
    download('/api/export', {format: $('#sexp').value, rows: rows.map(s => ({county: s.county, apn: s.apn, lon: s.lon, lat: s.lat, acres: s.acres, readiness: s.readiness, verdict: s.verdict, stage: s.stage, stage_reason: s.stage_reason || '', assigned_to: s.assignee || '', project: s.project || '', updated: s.updated ? texasDay(s.updated) : ''}))}, 'acre-sites'); };
  if (canEdit) {
    // several sites to one person at once: tick the rows, pick the person, Assign — the same rules as the card's own choice
    const bar = document.createElement('div'); bar.id = 'asgBar'; bar.className = 'card row'; bar.hidden = true; bar.setAttribute('aria-live', 'polite');
    bar.style.cssText = 'position:sticky;bottom:8px;margin-top:10px;gap:8px;flex-wrap:wrap;align-items:center';
    bar.innerHTML = `<b id="asgN">0 selected</b><label class="small mute" for="asgWho">Assign to</label><select id="asgWho" aria-label="Person for the selected sites"><option value="">Nobody</option></select><button class="pri sm" id="asgGo">Assign</button><button class="sm" id="asgClear">Clear</button>`;
    v.querySelector('.tbl').after(bar);
    api('/api/team').then(t => { const sel = $('#asgWho'); if (!sel) return; sel.innerHTML = '<option value="">Nobody</option>' + t.users.map(u => `<option value="${u.id}" ${u.id === ME.user.id ? 'selected' : ''}>${esc(u.name || u.email)}</option>`).join(''); }).catch(() => {});
    refresh = () => { const n = picked.size; bar.hidden = !n; $('#asgN').textContent = `${n} selected`; };
    $('#asgClear').onclick = () => { picked.clear(); v.querySelectorAll('.ssel:checked').forEach(i => { i.checked = false; }); refresh(); };
    $('#asgGo').onclick = press(async own => { const ids = [...picked]; if (!ids.length) return;
      const r = await api('/api/sites/assign', {body: {ids, assigned_to: $('#asgWho').value || null}}); toast(r.assignee ? `${r.assigned} assigned to ${r.assignee}${r.skipped ? `, ${r.skipped} already theirs` : ''}` : `${r.assigned} unassigned`); if (own.here()) clear('#asgWho'); own.done(); });
  }
  draw();
}

/* ------------------------------------------------------------- reports --- */
async function reports() {
  const r = await api('/api/reports'); const canRevoke = ['admin', 'analyst'].includes(ME.user.role), ext = ME.user.role === 'external';
  const kindOf = x => x.kind || (x.apn ? 'site' : x.project_id ? 'pipeline' : 'comparison');
  const KIND = {site: 'Site memo', property: 'Property report', pipeline: 'Pipeline memo', comparison: 'Comparison memo', shortlist: 'Shortlist memo', county: 'County brief', counties: 'Counties compared', packet: 'Site packet', ...(pres() ? {site: 'Property fact memo', packet: 'Property fact packet'} : {})};
  const n = {site: 0, property: 0, pipeline: 0, comparison: 0, shortlist: 0, county: 0, counties: 0, packet: 0}; r.reports.forEach(x => { n[kindOf(x)] = (n[kindOf(x)] || 0) + 1; });
  $('#view').innerHTML = `<h1>Reports</h1><p class="mute small">Every memo keeps a share link${r.pdf ? ', a PDF' : ''} and a markdown twin. Each link opens either for <b>anyone with the link</b> (no login) or for <b>this workspace only</b> (members signed in); either can be set to lapse. Revoking a link takes all three away.${ext ? " What you read here is the copy for the project's outside consultants: the negotiation is the client's own and is not in it." : r.reports.some(x => x.guest_token) ? " A project's memos have a copy for its outside consultants, without the negotiation: it opens for whom the memo opens, and is revoked with it." : ''}</p>
  <div class="row small" style="margin:8px 0;gap:12px"><label>Kind <select id="rpKind" aria-label="Memo kind"><option value="">All (${r.reports.length})</option><option value="site">${pres() ? 'Property fact memos' : 'Site memos'} (${n.site})</option><option value="property">Property reports (${n.property})</option>${pres() ? '' : `<option value="pipeline">Pipeline memos (${n.pipeline})</option><option value="comparison">Comparison memos (${n.comparison})</option><option value="shortlist">Shortlist memos (${n.shortlist})</option>`}<option value="county">County briefs (${n.county})</option><option value="counties">Counties compared (${n.counties})</option><option value="packet">${pres() ? 'Property fact packets' : 'Site packets'} (${n.packet})</option></select></label><label>Title <input id="rpQ" placeholder="filter by title" aria-label="Filter by title" style="width:220px"></label><span class="mute" id="rpN" aria-live="polite"></span></div>
  <div class="tbl"><table><caption class="sr">Reports</caption><thead><tr><th>Title</th><th>Kind</th><th>Author</th><th>Created</th><th>Who can open</th><th><span class="sr">Actions</span></th></tr></thead><tbody id="rpBody"></tbody></table></div>
  ${r.not_shown ? `<p class="small mute">${r.not_shown} ${r.reports.length ? 'more ' : ''}memo${r.not_shown === 1 ? '' : 's'} on file, ${NOT_SHOWN}</p>` : ''}${keptMemos(r.kept_back)}`;
  const row = x => `<tr><td><a href="/r/${esc(x.token)}" target="_blank">${esc(x.title)}</a></td><td class="small">${KIND[kindOf(x)]}</td><td>${esc(x.author || '')}</td><td class="small">${when(x.created)}</td><td class="small">${canRevoke
      ? `<select class="sm acc" data-id="${x.id}" aria-label="Who can open ${esc(x.title)}"><option value="link" ${(x.access || 'link') === 'link' ? 'selected' : ''}>Anyone with the link</option><option value="workspace" ${x.access === 'workspace' ? 'selected' : ''}>This workspace only</option></select>
         <select class="sm exp" data-id="${x.id}" aria-label="When the link for ${esc(x.title)} lapses"><option value="">${x.expires ? 'lapses ' + texasDay(x.expires) : 'No expiry'}</option><option value="none">No expiry</option><option value="7">Lapse in 7 days</option><option value="30">Lapse in 30 days</option></select>`
      : `${x.access === 'workspace' ? 'This workspace only' : 'Anyone with the link'}${x.expires ? ' · lapses ' + texasDay(x.expires) : ''}`}</td><td class="row"><a class="chip" href="/r/${esc(x.token)}" target="_blank">Open</a>${r.pdf ? `<a class="chip" href="/r/${esc(x.token)}.pdf" target="_blank">PDF</a>` : ''}<a class="chip" href="/r/${esc(x.token)}.md" target="_blank">Markdown</a>${x.guest_token ? `<a class="chip" href="/r/${esc(x.guest_token)}" target="_blank" aria-label="The copy of ${esc(x.title)} for outside consultants">Consultants' copy</a>` : ''}${x.apn ? `<a class="chip" href="#/site/${encodeURIComponent(x.county)}/${encodeURIComponent(x.apn)}">Site</a>` : x.project_id ? `<a class="chip" href="#/project/${x.project_id}">Project</a>` : ''}<button class="sm cp" data-u="${esc(location.origin + '/r/' + x.token)}">Copy link</button>${canRevoke ? `<button class="sm rv" data-id="${x.id}" data-t="${esc(x.title || '')}">Revoke</button>` : ''}</td></tr>`;
  const draw = () => {
    const k = $('#rpKind').value, qq = $('#rpQ').value.trim().toLowerCase();
    const rows = r.reports.filter(x => (!k || kindOf(x) === k) && (!qq || (x.title || '').toLowerCase().includes(qq)));
    $('#rpN').textContent = rows.length === r.reports.length ? '' : `${rows.length} of ${r.reports.length}`;
    $('#rpBody').innerHTML = rows.map(row).join('') || `<tr><td colspan="6" class="mute">${r.reports.length ? 'No memo matches the filter.' : ext ? 'None yet.' : pres() ? 'No fact memo yet — open a tract and press Fact memo.' : 'None yet — open a site and press Generate Report.'}</td></tr>`;
    document.querySelectorAll('.cp').forEach(b => b.onclick = async () => { try { await navigator.clipboard.writeText(b.dataset.u); toast('Copied'); } catch (e) { toast(b.dataset.u); } });
    const share = async (own, id, body, msg) => { await api(`/api/reports/${id}`, {method: 'PATCH', body}); toast(msg); own.done(); };
    document.querySelectorAll('.acc').forEach(el => el.onchange = press(own => share(own, el.dataset.id, {access: el.value}, el.value === 'workspace' ? 'Only signed-in members of this workspace can open it now' : 'Anyone holding the link can open it now')));
    document.querySelectorAll('.exp').forEach(el => el.onchange = press(async own => { if (!el.value) return; const x = r.reports.find(y => String(y.id) === el.dataset.id) || {};
      await share(own, el.dataset.id, {access: x.access || 'link', expires_days: el.value === 'none' ? null : Number(el.value)}, el.value === 'none' ? 'The link no longer lapses' : `The link lapses in ${el.value} days`); }));
    document.querySelectorAll('.rv').forEach(b => b.onclick = press(async own => { if (!confirm(`Revoke the share link for “${b.dataset.t}”? Anyone holding the link loses it, and the PDF and markdown go with it.`)) return; await api(`/api/reports/${b.dataset.id}`, {method: 'DELETE'}); toast('Share link revoked'); own.done(); }));
  };
  $('#rpKind').onchange = draw; $('#rpQ').oninput = draw; draw();
}

/* -------------------------------------------------------------- alerts --- */
// a presentation's saved searches are not scored: a tract that came onto a search's list, or left it, is the alert in place of Tier 1's
const LISTED = {list_entered: 'now meets a search', list_left: 'no longer meets a search'};
async function alerts(kind = 'all', flag = '') {
  const KINDS = {...(pres() ? {} : {new_tier1: 'entered Tier 1', left_tier1: 'left Tier 1', site_changed: 'score moved'}), ...LISTED, search_read: 'read differently', number_gone: 'number no longer listed', deadline: 'deadline', diligence: 'data room', assigned: 'assigned to you', mention: 'mentioned you', watched: 'a site you follow', rules: "a county's rules"};
  if (!KINDS[kind]) kind = 'all';
  const unreadOnly = flag === 'unread'; const canMark = !!ME.user.id; const canEditT = ['admin', 'analyst'].includes(ME.user.role);
  const st = {q: '', offset: 0, rows: [], total: 0, kinds: {}, unread: 0};
  const PAGE = 50;
  const qs = () => `/api/alerts?limit=${PAGE}&offset=${st.offset}${kind !== 'all' ? '&kind=' + kind : ''}${unreadOnly ? '&unread=1' : ''}${st.q ? '&q=' + encodeURIComponent(st.q) : ''}`;
  const hash = (k, u) => `#/alerts/${k}${u ? '/unread' : ''}`;
  // (of a number that is gone: the tract that lists its land now; a county's rules file an object under that name)
  const siteOf = a => { const d = a.data || {}; return a.kind === 'number_gone' && d.now ? {county: d.county, apn: d.now}
    : a.site_county ? {county: a.site_county, apn: a.site_apn} : d.county && d.apn ? {county: d.county, apn: d.apn} : null; };
  const card = a => { const s = siteOf(a); return `<div class="card al ${a.read ? 'rd' : 'un'}" data-id="${a.id}" style="margin-bottom:8px"><div class="row"><span class="up">${esc(KINDS[a.kind] || a.kind.replace('_', ' '))}</span>${a.read ? '' : '<span class="pill new" aria-label="unread">new</span>'}<span class="mute small right">${when(a.at)}</span></div><p style="margin:4px 0">${esc(a.text)}</p><div class="row small">${s ? `<a class="ul" href="#/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}">Open site →</a>` : ''}${a.project_id ? `<a class="ul" href="#/project/${a.project_id}">${esc(a.project || 'Project')}</a>` : ''}${a.search ? `<span class="mute">search “${esc(a.search)}”</span>` : ''}${s && canEditT ? `<button class="sm alTask" data-id="${a.id}" data-c="${esc(s.county)}" data-a="${esc(s.apn)}" aria-label="Make a task of this alert on ${esc(s.county)} ${esc(s.apn)}">Make a task</button>` : ''}${!a.read && canMark ? `<button class="sm alRead right" data-id="${a.id}">Mark read</button>` : ''}</div></div>`; };
  const summary = () => `${st.total} alert${st.total === 1 ? '' : 's'}${kind !== 'all' ? ` · ${KINDS[kind]}` : ''}${unreadOnly ? ' · unread' : ''}${st.q ? ` · matching “${st.q}”` : ''}`;
  const empty = () => st.q ? `Nothing matches “${esc(st.q)}”.` : unreadOnly ? 'Nothing unread.' : kind !== 'all' ? `No “${KINDS[kind]}” alerts yet.` : pres() ? 'Nothing yet. An alert is a tract that comes onto a monitored search\'s list or leaves it, a deadline within two days, or a serious finding in a data room. An admin can have every alert posted to a webhook under Settings.'
    : 'Nothing yet. An alert is a parcel entering or leaving a monitored search\'s Tier 1, a live site whose score moved on a re-score, a deadline within two days, or a blocking or material finding in a data room. An admin can have every alert posted to a webhook under Settings.';
  const chips = () => { const all = Object.values(st.kinds).reduce((a, b) => a + b, 0);
    return [['all', 'All', all], ...Object.entries(KINDS).filter(([k]) => pres() || !LISTED[k] || st.kinds[k] || k === kind).map(([k, l]) => [k, l, st.kinds[k] || 0])].map(([k, l, n]) => `<a class="chip${k === kind ? ' on' : ''}" href="${hash(k, unreadOnly)}" ${k === kind ? 'aria-current="page"' : ''}>${l} <span class="mute">${n}</span></a>`).join(''); };
  const load = async (more = false) => {
    const own = turnOf($('#alList')), r = await api(qs()); if (!own()) return; st.rows = more ? st.rows.concat(r.alerts) : r.alerts; st.total = r.total; st.kinds = r.kinds || {}; st.unread = r.unread;
    $('#alChips').innerHTML = chips(); $('#alSum').textContent = summary();
    $('#alList').innerHTML = st.rows.length ? st.rows.map(card).join('') + (st.rows.length < st.total ? `<p><button class="sm" id="alMore">Show ${Math.min(PAGE, st.total - st.rows.length)} more</button> <span class="mute small">${st.rows.length} of ${st.total}</span></p>` : '') : `<p class="mute">${empty()}</p>`;
    const m = $('#alMore'); if (m) m.onclick = () => { st.offset = st.rows.length; load(true); };
    document.querySelectorAll('.alTask').forEach(b => b.onclick = () => { const a = st.rows.find(x => x.id === Number(b.dataset.id)); if (!a) return; const d = texasDay(Date.now() / 1000 + 7 * 86400);
      const KINDS_T = {follow_up: 'Follow up', send: 'Send', respond: 'Respond', earnest: 'Earnest money', feasibility: 'Feasibility', title: 'Title', survey: 'Survey', closing: 'Closing', custom: 'Other'};
      openDrawer(`<h2 style="margin-top:0">A task from this alert</h2><p class="small mute">${esc(b.dataset.c)} ${esc(b.dataset.a)} — the alert's words become the task's title; change them if you like.</p><label class="small mute">Title</label><input id="atTitle" style="width:100%" value="${esc(a.text === NOT_SHOWN ? '' : a.text.slice(0, 200))}">${(a.left_out || []).includes('text') ? '<p class="small mute kept" style="margin:4px 0 0">The alert says more than this presentation shows. The task takes the words in this box and no others.</p>' : ''}<div class="grid g2" style="margin-top:8px"><div><label class="small mute">Due</label><input id="atDue" type="date" value="${d}" style="width:100%"></div><div><label class="small mute">Kind</label><select id="atKind" style="width:100%">${Object.entries(KINDS_T).map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select></div></div><label class="small" style="display:block;margin-top:8px"><input type="checkbox" id="atMine" checked> Assign it to me</label><div style="margin-top:12px"><button class="pri" id="atGo">Set the task</button></div>`);
      $('#atGo').onclick = press(async own => { const r = await api(`/api/site/${encodeURIComponent(b.dataset.c)}/${encodeURIComponent(b.dataset.a)}/tasks`, {body: {title: $('#atTitle').value, due_at: $('#atDue').value || null, kind: $('#atKind').value, assigned_to: $('#atMine').checked ? ME.user.id : null}});
        own.shut(); toast(`Task set${r.due_at ? ' for ' + dueDay(r.due_at) : ''} — on the Tasks page`); if (!a.read && canMark) { const r2 = await api('/api/alerts/read', {body: {ids: [a.id]}}); badge(r2.unread); st.unread = r2.unread; a.read = 1; if (!b.isConnected) return; const c = b.closest('.al'); if (c) { c.classList.remove('un'); c.classList.add('rd'); const n = c.querySelector('.pill.new'); if (n) n.remove(); const mr = c.querySelector('.alRead'); if (mr) mr.remove(); } $('#alSum').textContent = summary(); } }); });
    document.querySelectorAll('.alRead').forEach(b => b.onclick = press(async () => { const r2 = await api('/api/alerts/read', {body: {ids: [Number(b.dataset.id)]}}); badge(r2.unread); st.unread = r2.unread;
      if (!b.isConnected) return; const id = Number(b.dataset.id); const c = b.closest('.al');
      if (unreadOnly) { const a0 = st.rows.find(a => a.id === id); c.remove(); st.total -= 1; st.rows = st.rows.filter(a => a.id !== id); if (a0 && st.kinds[a0.kind]) st.kinds[a0.kind] -= 1; $('#alChips').innerHTML = chips(); $('#alSum').textContent = summary(); if (!st.rows.length) $('#alList').innerHTML = `<p class="mute">${empty()}</p>`; }
      else { c.classList.remove('un'); c.classList.add('rd'); b.remove(); const p = c.querySelector('.pill.new'); if (p) p.remove(); } }));
    // opening the page reads what it shows — for the person, not the workspace; with "unread only" on, nothing is marked until asked, so the list stays what it says it is
    if (!more && !unreadOnly && canMark) { const ids = r.alerts.filter(a => !a.read).map(a => a.id); if (ids.length) await api('/api/alerts/read', {body: {ids}, quiet: true}).then(r3 => badge(r3.unread), () => {}); }
  };
  $('#view').innerHTML = `<div class="row"><h1 style="margin:0">Alerts</h1><span class="mute small" id="alSum"></span>${canMark ? '<button class="right sm" id="readAll">Mark all read</button>' : ''}</div>
  <p class="mute small">What the monitor found — ${pres() ? "a tract that came onto a saved search's list or left it," : "a parcel entering or leaving a saved search's Tier 1, a live site whose score moved,"} a deadline within two days, a serious finding in a data room — and what was addressed to you: a site assigned to you, a note that named you with @. Read marks are your own; an alert addressed to you is yours alone.</p>
  <nav class="row" aria-label="Alert kinds" id="alChips" style="margin:10px 0"></nav>
  <div class="row small" style="margin-bottom:10px"><label><input type="checkbox" id="alUnread" ${unreadOnly ? 'checked' : ''}> Unread only</label><label for="alQ" class="sr">Filter alerts</label><input id="alQ" type="search" placeholder="Filter by site, search or words" style="max-width:280px" value="${esc(st.q)}"></div>
  <div id="alList"><p class="mute">Loading…</p></div>`;
  $('#alUnread').onchange = () => location.hash = hash(kind, $('#alUnread').checked);
  let tm = 0; $('#alQ').oninput = () => { clearTimeout(tm); tm = setTimeout(() => { st.q = $('#alQ').value.trim(); st.offset = 0; load(); }, 250); };
  const ra = $('#readAll'); if (ra) ra.onclick = press(async () => { const r = await api('/api/alerts/read', {body: {}}); badge(r.unread); toast('All read'); if (!ra.isConnected) return; st.offset = 0; await load(); });
  await load();
}

/* -------------------------------------------------------------- locate --- */
async function locateView(q) {
  if (!q) { location.replace('#/home'); return; }
  $('#topQ').value = q;
  const v = $('#view'); v.innerHTML = `<h1>Finding the parcel…</h1><p class="mute">${esc(q)}</p>`;
  let r;
  try { r = await api('/api/locate?q=' + encodeURIComponent(q)); }
  catch (e) { v.innerHTML = `<h1>Find a parcel</h1><p class="mute">${esc(q)}</p><div class="card bad">${esc(e.message || String(e))}</div><p class="small">Type a street address with its city and state, a pair of coordinates (latitude, longitude), or <a class="ul" href="#/search/${encodeURIComponent(q)}">screen the index with these words instead</a>.</p>`; return; }
  const p = r.point; const ft = m => m < 1609 ? `${Math.round(m * 3.28084).toLocaleString()} ft` : `${(m / 1609.344).toFixed(2)} mi`;
  v.innerHTML = `<h1>Find a parcel</h1>
  <p>${p.kind === 'address' ? `<b>${esc(p.address)}</b> <span class="mute small">(${esc(p.source)})</span>` : '<b>The coordinates you typed</b>'} — ${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}. <a class="ul" href="#/map">Map</a></p>
  ${r.parcels.length ? `<div class="tbl"><table><caption class="sr">Parcels nearest the point</caption><thead><tr><th>County</th><th>Account</th><th class="n">Acres</th><th class="n">From the point</th></tr></thead><tbody>${r.parcels.map(s => `<tr class="click" data-c="${esc(s.county)}" data-a="${esc(s.apn)}"><td>${esc(s.county)}</td><td><a class="ul" href="#/site/${encodeURIComponent(s.county)}/${encodeURIComponent(s.apn)}">${esc(s.apn)}</a></td><td class="n">${s.acres == null ? '—' : s.acres.toLocaleString(undefined, {maximumFractionDigits: 1})}</td><td class="n">${s.on_it ? 'the point is on it' : ft(s.distance_m)}</td></tr>`).join('')}</tbody></table></div>
  <p class="mute small">${esc(r.note.charAt(0).toUpperCase() + r.note.slice(1))}. The centroids within ${ft(r.radius_m)} are listed${r.parcels[0].on_it ? '' : '; the first row is the closest, not always the parcel under the point'}.</p>`
  : `<p class="mute">No parcel centroid within ${ft(r.radius_m)} of the point — the index holds parcels of every size, so this is open water, a road, or land outside Texas.</p>`}
  <p class="small">Looking for sites instead? <a class="ul" href="#/search/${encodeURIComponent(q)}">Screen the index with these words</a>, or type a use, an acreage and a county.</p>`;
  bindRows(v);
}

/* --------------------------------------------------------------- tasks --- */
async function tasksView(scope = 'open', who = '') {
  if (!['open', 'overdue', 'week', 'done'].includes(scope)) scope = 'open';
  const mine = who === 'mine';
  const r = await api(`/api/tasks?scope=${scope}${mine ? '&mine=1' : ''}`); const canEdit = ['admin', 'analyst'].includes(ME.user.role);
  const tabs = [['open', 'Open'], ['overdue', 'Overdue'], ['week', 'This week'], ['done', 'Done']];
  const word = {open: 'open', overdue: 'overdue', week: 'due within a week', done: 'done'}[scope];
  $('#view').innerHTML = `<div class="row"><h1 style="margin:0">Tasks</h1><span class="mute small">${r.tasks.length} ${word}${mine ? ', assigned to you' : ''}</span><label class="small right"><input type="checkbox" id="tkMine" ${mine ? 'checked' : ''}> Assigned to me</label></div>
  <p class="mute small">Every deadline across the workspace's sites. A sent letter, a counter and an investigation set their own; a deadline within two days becomes an alert. Tick one off here${pres() ? '' : " or on its site's Acquisition card"}.</p>
  <nav class="row" aria-label="Task scopes" style="margin:10px 0">${tabs.map(([k, l]) => `<a class="chip${k === scope ? ' on' : ''}" href="#/tasks/${k}${mine ? '/mine' : ''}" ${k === scope ? 'aria-current="page"' : ''}>${l}</a>`).join('')}</nav>
  ${r.tasks.length ? `<div class="tbl"><table><caption class="sr">Tasks — ${word}</caption><thead><tr>${canEdit ? '<th><span class="sr">Select</span></th><th><span class="sr">Done</span></th>' : ''}<th>Due</th><th>Task</th><th>Site</th><th>Project</th><th>Stage</th><th>Assignee</th><th>Kind</th></tr></thead><tbody>${r.tasks.map(t => `<tr class="${t.overdue ? 'overdue' : ''}">${canEdit ? `<td><input type="checkbox" class="tsel" data-id="${t.id}" aria-label="Select: ${esc(t.title)}"></td><td><input type="checkbox" class="tdone" data-id="${t.id}" aria-label="Done: ${esc(t.title)}" ${t.done_at ? 'checked' : ''}></td>` : ''}<td class="small">${t.done_at ? `done ${day(t.done_at)}` : t.due_at ? dueDay(t.due_at) : '<span class="mute">no date</span>'}</td><td>${esc(t.title)}</td><td><a href="#/site/${encodeURIComponent(t.county)}/${encodeURIComponent(t.apn)}">${esc(t.county)} ${esc(t.apn)}</a></td><td class="small">${t.project_id ? `<a href="#/project/${t.project_id}">${esc(t.project || '')}</a>` : '<span class="mute">—</span>'}</td><td class="small">${t.stage ? esc(STAGE_LABEL[t.stage] || t.stage) : '<span class="mute">—</span>'}</td><td class="small">${t.assignee ? esc(t.assignee) : '<span class="mute">unassigned</span>'}</td><td class="small">${esc(t.kind || '')}</td></tr>`).join('')}</tbody></table></div>`
    : `<p class="mute">${scope === 'done' ? 'Nothing finished yet.' : scope === 'overdue' ? 'Nothing overdue.' : 'Nothing due. A sent letter, a counter and an investigation set their own deadlines.'}</p>`}`;
  $('#tkMine').onchange = () => location.hash = `#/tasks/${scope}${$('#tkMine').checked ? '/mine' : ''}`;
  document.querySelectorAll('.tdone').forEach(b => b.onchange = press(async own => { await api(`/api/tasks/${b.dataset.id}`, {method: 'PATCH', body: {done: b.checked}}); toast(b.checked ? 'Done' : 'Reopened'); own.done(); }));
  if (canEdit && r.tasks.length) {
    // several deadlines at once: tick them, then mark them done (or reopen them), hand them to a person, or clear the ticks
    const v = $('#view'); const bar = document.createElement('div'); bar.id = 'tkBar'; bar.className = 'card row'; bar.hidden = true; bar.setAttribute('aria-live', 'polite');
    bar.style.cssText = 'position:sticky;bottom:8px;margin-top:10px;gap:8px;flex-wrap:wrap;align-items:center';
    bar.innerHTML = `<b id="tkN">0 selected</b><button class="pri sm" id="tkDone">${scope === 'done' ? 'Reopen' : 'Mark done'}</button><label class="small mute" for="tkWho">Assign to</label><select id="tkWho" aria-label="Person for the selected tasks"><option value="">Nobody</option></select><button class="sm" id="tkAsg">Assign</button><label class="small mute" for="tkDue">Due</label><input id="tkDue" type="date" aria-label="Due date for the selected tasks"><button class="sm" id="tkDueGo" title="An empty date clears the deadline">Set date</button><button class="sm" id="tkClear">Clear</button>`;
    v.querySelector('.tbl').after(bar);
    api('/api/team').then(t => { const sel = $('#tkWho'); if (!sel) return; sel.innerHTML = '<option value="">Nobody</option>' + t.users.map(u => `<option value="${u.id}" ${u.id === ME.user.id ? 'selected' : ''}>${esc(u.name || u.email)}</option>`).join(''); }).catch(() => {});
    const picked = () => [...v.querySelectorAll('.tsel:checked')].map(i => +i.dataset.id);
    const refresh = () => { const n = picked().length; bar.hidden = !n; $('#tkN').textContent = `${n} selected`; };
    v.querySelectorAll('.tsel').forEach(i => i.onchange = refresh);
    const run = async (own, body, said) => { const ids = picked(); if (!ids.length) return; const x = await api('/api/tasks/bulk', {body: {ids, ...body}}); toast(said(x)); if (own.here()) clear('#tkDue', '#tkWho'); own.done(); };
    $('#tkClear').onclick = () => { v.querySelectorAll('.tsel:checked').forEach(i => { i.checked = false; }); refresh(); };
    $('#tkDone').onclick = press(own => run(own, {done: scope !== 'done'}, x => `${x.changed} ${scope === 'done' ? 'reopened' : 'done'}${x.skipped ? `, ${x.skipped} already` : ''}`));
    $('#tkDueGo').onclick = press(own => { const d = $('#tkDue').value; return run(own, {due_at: d || ''}, x => `${x.changed} ${d ? 'due ' + d : 'date cleared'}${x.skipped ? `, ${x.skipped} already` : ''}`); });
    $('#tkAsg').onclick = press(own => run(own, {assigned_to: $('#tkWho').value ? +$('#tkWho').value : null}, x => x.assignee ? `${x.changed} assigned to ${x.assignee}${x.skipped ? `, ${x.skipped} already theirs` : ''}` : `${x.changed} unassigned`));
  }
}

/* -------------------------------------------------------------- digest --- */
const OFFER_WORD = {loi: 'letter of intent', offer: 'offer to purchase', counter: 'counter'};       // offers.KINDS, in a line
async function digestView(days = '7', pid = '') {
  days = ['7', '14', '30'].includes(String(days)) ? String(days) : '7'; pid = /^\d+$/.test(String(pid || '')) ? String(pid) : '';
  const qs = `days=${days}${pid ? '&project=' + pid : ''}`;
  const d = await api(`/api/digest?${qs}`);
  const site = x => `<a class="ul" href="#/site/${encodeURIComponent(x.county)}/${encodeURIComponent(x.apn)}">${esc(x.county)} ${esc(x.apn)}</a>`;
  const sec = (title, n, body) => n ? `<div class="card"><h2 style="margin:0 0 8px">${title}</h2>${body}</div>` : '';
  const list = rows => `<ul class="small" style="margin:0;padding-left:18px">${rows.join('')}</ul>`;
  $('#view').innerHTML = `<div class="row"><h1 style="margin:0">Digest</h1><span class="mute small">${esc(d.from)} to ${esc(d.to)}${d.project ? ` · <a class="ul" href="#/project/${d.project.id}">${esc(d.project.name)}</a>` : d.scoped ? ' · your projects' : ''}</span>
    <nav class="row right" aria-label="Window">${['7', '14', '30'].map(k => `<a class="chip${k === days ? ' on' : ''}" href="#/digest/${k}${pid ? '/' + pid : ''}" ${k === days ? 'aria-current="page"' : ''}>${k} days</a>`).join('')}${pid ? `<a class="chip" href="#/digest/${days}">${ME.user.role === 'external' ? 'Your projects' : 'Whole workspace'}</a>` : ''}</nav></div>
  <p style="margin:10px 0">${esc(d.headline)}.</p>
  <div class="row small" style="margin-bottom:12px"><a class="chip" href="/api/digest.md?${qs}" download>Download as markdown</a><button class="sm" id="dgCopy">Copy as markdown</button><span class="mute">for the weekly email</span></div>
  <div class="grid g2">
    ${pres() ? sec(`Sites added to projects (${d.sites.added})`, d.sites.added, `<div class="tbl"><table class="small"><caption class="sr">Sites added</caption><thead><tr><th>Day</th><th>Site</th><th class="n">Acres</th><th>Project</th></tr></thead><tbody>${d.sites.list.map(x => `<tr><td>${esc(x.day)}</td><td>${site(x)}</td><td class="n">${fmt(x.acres, 1)}</td><td>${x.project_id ? `<a class="ul" href="#/project/${x.project_id}">${esc(x.project || '')}</a>` : '—'}</td></tr>`).join('')}</tbody></table></div>`)
    : sec(`Sites that joined a pipeline (${d.sites.added})`, d.sites.added, `<div class="tbl"><table class="small"><caption class="sr">Sites added</caption><thead><tr><th>Day</th><th>Site</th><th>Project</th><th class="n">Score</th><th>Verdict</th></tr></thead><tbody>${d.sites.list.map(x => `<tr><td>${esc(x.day)}</td><td>${site(x)}</td><td>${x.project_id ? `<a class="ul" href="#/project/${x.project_id}">${esc(x.project || '')}</a>` : '—'}</td><td class="n">${sc(x.readiness)}</td><td>${pill(x.verdict)}</td></tr>`).join('')}</tbody></table></div>`)}
    ${sec(`Stage moves (${d.moves.n})`, d.moves.n, list(d.moves.list.map(x => `<li>${esc(x.day)} — ${site(x)}: ${esc(x.text)}${x.who ? ` <span class="mute">(${esc(x.who)})</span>` : ''}</li>`)))}
    ${sec(`Offers (${d.offers.n})`, d.offers.n, `<p class="small mute">${Object.entries(d.offers.by_status).map(([k, v]) => `${v} ${esc(k)}`).join(' · ')}</p>` + list(d.offers.list.map(x => `<li>${esc(x.day)} — ${site(x)}: ${pres() ? `${esc(OFFER_WORD[x.kind] || x.kind)}${x.direction === 'in' ? ' from the other side' : ''}, ` : `${esc(x.kind)} ${x.direction === 'in' ? 'from the other side' : 'sent'}, ${money(x.price)}, `}${esc(x.status)}</li>`)))}
    ${sec(`Documents read (${d.documents.n})`, d.documents.n, (pres() ? '' : `<p class="small mute">${d.documents.blocking} blocking, ${d.documents.material} material findings</p>`) + list(d.documents.list.map(x => `<li>${esc(x.day)} — ${site(x)}: ${esc(x.kind)} “${esc(x.name)}”, ${x.findings} finding${x.findings === 1 ? '' : 's'}</li>`)))}
    ${sec('Questions and requests', d.answers.answered + d.answers.verified + d.answers.requests_sent + d.answers.requests_answered, `<p class="small">${d.answers.answered} question${d.answers.answered === 1 ? '' : 's'} answered, ${d.answers.verified} verified; ${d.answers.requests_sent} request${d.answers.requests_sent === 1 ? '' : 's'} sent, ${d.answers.requests_answered} answered</p>` + list(d.answers.list.map(x => `<li>${esc(x.day)} — ${site(x)}: ${esc(x.kind)} to ${esc(x.authority || 'the authority')}, ${esc(x.status)}</li>`)))}
    <div class="card"><h2 style="margin:0 0 8px">Deadlines</h2><p class="small">${d.tasks.done} done in the window, <span class="${d.tasks.overdue ? 'overdue' : ''}">${d.tasks.overdue} overdue</span>, ${d.tasks.due_week} due in the next seven days</p>${list(d.tasks.list.map(x => `<li class="${x.state === 'overdue' ? 'overdue' : ''}">${esc(x.day)} — ${site(x)}: ${esc(x.title)} (${x.state})</li>`))}<p class="small"><a href="#/tasks">Tasks →</a></p></div>
    ${sec(`Sitting still (${d.sitting ? d.sitting.n : 0})`, d.sitting && d.sitting.n, `<p class="small mute">At a live stage for ${d.sitting ? d.sitting.days : 30} days or more, the longest first.</p>` + list((d.sitting ? d.sitting.list : []).map(x => `<li>${site(x)}: <span class="warn">${x.days} d</span> at ${esc(STAGE_LABEL[x.stage] || x.stage)}${x.project ? ` <span class="mute">· ${esc(x.project)}</span>` : ''}</li>`)))}
    ${sec(`Memos written (${d.reports.n})`, d.reports.n, list(d.reports.list.map(x => `<li>${esc(x.day)} — <a class="ul" href="/r/${encodeURIComponent(x.token)}" target="_blank" rel="noopener">${esc(x.title || '')}</a></li>`)))}
    ${sec(`Alerts (${d.alerts.total})`, d.alerts.total, `<p class="small mute">${Object.entries(d.alerts.by_kind).map(([k, v]) => `${v} ${esc(pres() && LISTED[k] || k.replace('_', ' '))}`).join(' · ')}</p>` + list(d.alerts.latest.map(x => `<li>${esc(x.day)} — ${esc(x.text)}</li>`)))}
  </div>
  <p class="mute small" style="margin-top:12px">${d.searches.run} saved search${d.searches.run === 1 ? '' : 'es'} re-run in the window. ${pres() ? 'No owner and no licensed field is in it.' : 'Counties, accounts, scores and stages only — no owner and no licensed field.'}${d.kept_back ? ` Not told here: ${esc(d.kept_back.deal)}.` : ''} An admin can have the day's digest posted to a webhook under Settings.</p>`;
  $('#dgCopy').onclick = async () => { try { const md = await api(`/api/digest.md?${qs}`, {raw: true}); if (!md.ok) throw md; await navigator.clipboard.writeText(await md.text()); toast('Copied as markdown'); } catch (e) { toast('Could not copy — download it instead', 5000); } };
}

/* ---------------------------------------------------------------- data --- */
async function data() {
  const d = await api('/api/data'); const passes = Object.entries(d.passes || {});
  const raised = p => (p.search_alerts ?? 0) + (pres() ? 0 : p.site_alerts ?? 0) + (p.task_alerts ?? 0);     // (a presentation's Alerts page lists no re-score)
  $('#view').innerHTML = `<h1>Data / Exports</h1>
  <div class="funnel"><div class="step"><span class="up">Parcels indexed</span><b>${fmt(d.parcels)}</b></div><div class="step"><span class="up">Counties</span><b>${d.counties}</b></div><div class="step"><span class="up">${pres() ? 'Fields per parcel' : 'Engine fields per parcel'}</span><b>${d.fields}</b></div><div class="step"><span class="up">Counties with encoded rules</span><b>${d.rule_counties ?? '—'}</b></div></div>
  <div class="grid g2">
    <div class="card"><h2 style="margin:0 0 6px">Exports</h2><p class="small">${pres() ? "A search's list and a project's tracts export as CSV, GeoJSON, KML or Excel from their pages; a tract exports its own record from its page. Memos carry a share link, a PDF and markdown." : 'Any search result or project pipeline exports as CSV, GeoJSON, KML or Excel from its page; a site exports its own record from the Site page. Reports carry a share link, a PDF and markdown.'}</p>
      ${pres() ? '' : LAST ? `<div class="row"><select id="dx" aria-label="Export format"><option value="csv">CSV</option><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="xlsx">Excel</option></select><button id="dxGo">Export the last search's qualified list</button></div>` : '<p class="mute small">Run a search to export from here.</p>'}${ME.user.role === 'admin' && !pres() ? `<p class="small" style="margin-top:10px">The whole workspace — projects, sites and their history, saved searches, alerts, memos, requests, models, documents, market facts, offers, calls, deadlines, research, the team and the endpoints — as one CSV per table in a zip, or one JSON document. Contacts, letters, secrets and uploaded files stay here; the README inside says what was left out.</p><div class="row"><a class="chip" id="wsExport" href="/api/workspace/export" download>Export the workspace (zip)</a><a class="chip" href="/api/workspace/export?format=json" download>JSON</a></div>` : ''}</div>
    <div class="card"><h2 style="margin:0 0 6px">Licensed feed</h2><p class="small">Asking prices, closed sales and comparable sales come in through this door with their source and licence — a broker's export, a title company's closing statements — and reach ${pres() ? "the tract's value ledger and its memo" : "the price card, the value ledger, the budget's land line and the residual"}. Columns: <span class="mono">apn, asking[, date, acres]</span> · <span class="mono">apn, price, date[, acres]</span> · <span class="mono">apn, price_per_acre, date, acres[, distance_mi]</span>.</p>
      ${['admin', 'analyst'].includes(ME.user.role) ? `<form id="mkImport" class="small" style="display:flex;gap:8px;flex-wrap:wrap;align-items:end" aria-label="Import a licensed feed"><label>County <input id="miCounty" required style="width:120px"></label><label>Kind <select id="miKind"><option value="asking">Asking prices</option><option value="sales">Closed sales</option><option value="comps">Comparable sales</option></select></label><label>Source <input id="miSource" required style="width:200px"></label><label>Licence <input id="miLicence" required style="width:180px"></label><label><span class="sr">CSV file</span><input type="file" id="miFile" accept=".csv,text/csv"></label><button type="submit">Import</button></form><p class="small mute" id="miOut" aria-live="polite"></p>` : '<p class="small mute">An admin or analyst imports a feed.</p>'}</div>
    <div class="card"><h2 style="margin:0 0 6px">Monitoring</h2>${d.monitor && d.monitor.last ? `<p class="small">Last pass <b>${when(d.monitor.last)}</b>${d.monitor.stale ? ' <span class="warn">— stale: more than twelve hours ago</span>' : ''}${d.monitor.pass ? `: ${d.monitor.pass.search_searches ?? 0} saved search${(d.monitor.pass.search_searches ?? 0) === 1 ? '' : 'es'} re-run, ${pres() ? '' : `${d.monitor.pass.site_sites ?? 0} live site${(d.monitor.pass.site_sites ?? 0) === 1 ? '' : 's'} re-scored, `}${raised(d.monitor.pass)} alert${raised(d.monitor.pass) === 1 ? '' : 's'}, ${d.monitor.pass.digests ?? 0} digest${(d.monitor.pass.digests ?? 0) === 1 ? '' : 's'} posted, ${d.monitor.pass.webhooks_pending ?? 0} deliveries left queued, ${d.monitor.pass.seconds ?? '—'} s` : ''}</p>` : `<p class="small warn">${esc(d.monitor && d.monitor.note || 'The monitor has not run yet.')}</p>`}${d.monitor && d.monitor.last && d.monitor.note ? `<p class="small warn">${esc(d.monitor.note)}.</p>` : ''}<p class="small mute">Every six hours in the deployment: saved searches re-run, ${pres() ? '' : 'live sites re-scored, '}deadlines within two days alerted, the day's digest posted, every alert delivered to the webhooks.</p></div>
    <div class="card"><h2 style="margin:0 0 6px">API</h2><p class="small">Under a bearer key from Settings. <span class="mono">${esc(d.api.auth)}</span></p>${d.api.scopes ? `<p class="small">${esc(d.api.scopes)}</p>` : ''}${d.api.endpoints.map(e => `<p class="mono small">${esc(e)}</p>`).join('')}<p class="small" style="margin-top:8px">Under your signed-in session — every read the site page makes, for your own scripts:</p>${(d.api.session || []).map(e => `<p class="mono small" style="overflow-wrap:anywhere">${esc(e)}</p>`).join('')}<p class="small mute">${esc(d.api.rate)}. The routes, their bodies and their answers: ${esc(d.api.docs)}; ${esc(d.api.webhooks)}.</p><p class="small mute">Sources, licences and attribution: ${esc(d.sources)} in the platform repository.</p></div>
  </div>
  <section class="card" id="covCard" aria-labelledby="covH" style="margin-top:14px"><div class="row"><h2 id="covH" style="margin:0">What Acre knows about a county</h2>
    <label class="small mute" for="covSel" style="margin-left:auto">County</label><select id="covSel" style="min-width:200px"><option value="">Choose a county…</option></select></div>
    <p class="small mute">Every read's share of that county's parcels, from the index itself. A read at 0% is one the county is missing, not one that ran and found nothing — except where the row says a blank cannot tell the two apart.</p>
    <div id="covOut"></div><div class="row" style="margin-top:8px"><button class="sm" id="covFollow" disabled>Follow this county</button><span class="small mute" id="covFollowN">Following a county means hearing when its own rules are read at last, whether or not you hold a site there.</span></div>${['admin', 'analyst'].includes(ME.user.role) ? '<div class="row" style="margin-top:8px"><button class="sm" id="covBrief" disabled>County brief</button><span class="small mute">The county on one page under a share link: the land by size, the grid, the roll, its own rules and these reads.' + (pres() ? '' : ' Add the last search\'s ask and it counts what meets it here.') + '</span></div>' : ''}</section>
  <h2>Intake passes · counties complete</h2><div class="tbl"><table><thead><tr><th>Pass</th><th class="n">Counties</th><th>Coverage</th></tr></thead><tbody>${passes.map(([k, n]) => `<tr><td>${esc(k)}</td><td class="n">${n}</td><td><div class="bar" style="height:6px;background:var(--line2);border-radius:3px;width:200px"><i style="display:block;height:100%;width:${Math.round(100 * n / (d.county_files || 254))}%;background:var(--acc)"></i></div></td></tr>`).join('')}</tbody></table></div>`;
  api('/api/coverage', {quiet: true}).then(cv => { const sel = $('#covSel'); if (!sel) return;
    sel.innerHTML += cv.counties.map(c => `<option value="${esc(c.county)}">${esc(c.county)} (${fmt(c.parcels)})</option>`).join('');
    sel.onchange = async () => { const out = $('#covOut'), own = turnOf(out); if (!sel.value) { out.innerHTML = ''; return; }
      out.innerHTML = '<p class="mute small">Reading the index…</p>';
      try { const r = await api('/api/coverage?county=' + encodeURIComponent(sel.value)); if (!own()) return;     // (another county was picked meanwhile)
        const res = (r.terrain_res_m || []).map(x => `${x.metres} m on ${fmt(x.parcels)}`).join(', ');
        const st = r.rules || {};
        out.innerHTML = `<p class="small"><b>${esc(r.county)}</b> — ${fmt(r.parcels)} parcels indexed${r.indexed ? `, last ${esc(r.indexed)}` : ''}${res ? ` · terrain read at ${esc(res)}` : ''}</p>
          <p class="small" id="covRules">Lot rules: <b class="${st.encoded ? (st.floor_only ? 'warn' : 'ok') : 'bad'}">${esc(st.standing || 'not encoded')}</b>${(st.lot_rules || []).map(x => ` · ${esc((x.water || '').replace(/_/g, ' '))}${x.sewer === 'public_sewer' ? ' on public sewer' : ''} ${fmt(x.acres, 2)} ac${x.place ? ' ' + esc(x.place) : ''}`).join('')}${(st.well_minimums || []).map(x => ` · the groundwater district asks ${esc(x.said)}`).join('')}${st.cited_nodes ? ` · ${st.verified_nodes} of ${st.cited_nodes} cited nodes verified` : ''}<br><span class="mute">${esc(st.note || '')}</span></p>
          <div class="tbl"><table><caption class="sr">Reads stamped in ${esc(r.county)}</caption><thead><tr><th>Read</th><th>Source</th><th class="n">Parcels</th><th class="n">Share</th><th>A blank means</th></tr></thead><tbody>`
          + r.reads.map(x => `<tr><td>${esc(x.label)}</td><td class="small mute">${esc(x.source)}</td><td class="n">${fmt(x.stamped)}</td><td class="n"><b class="${x.share >= 0.99 ? '' : x.share >= 0.5 ? 'warn' : 'bad'}">${x.share == null ? '—' : pct(100 * x.share)}</b></td><td class="small mute">${esc(x.blank)}</td></tr>`).join('')
          + '</tbody></table></div>'; }
      catch (e) { if (!own()) return; out.innerHTML = `<p class="bad small">${esc(e.message || e)}</p>`; }
      const fb = $('#covFollow'); if (fb) { fb.disabled = !sel.value;
        const mark = on => { fb.textContent = on ? 'Following' : 'Follow this county'; fb.classList.toggle('pri', !!on); fb.dataset.on = on ? '1' : ''; };
        api('/api/counties/watching').then(w => mark((w.counties || []).some(x => x.county === sel.value))).catch(() => {});
        fb.onclick = press(async () => { const on = fb.dataset.on === '1', of = sel.value;
          const r = await api(`/api/counties/${encodeURIComponent(sel.value)}/watch`, {method: on ? 'DELETE' : 'POST'});
            if (sel.value === of) mark(r.watching); toast(r.watching ? `Following ${esc(r.county)} — its rules changing will reach you` : `No longer following ${esc(r.county)}`); }); }
      const b = $('#covBrief'); if (b) { b.disabled = !sel.value;
        b.onclick = press(async () => { b.textContent = 'Writing…';
          try { const r = await api('/api/reports/county', {body: {county: sel.value, ...(LAST && LAST.profile ? askOf(LAST.profile) : {})}});
            toast(`County brief ready in ${r.seconds}s — ${fmt(r.parcels)} parcels, ${r.gates} rules${r.matched == null ? '' : `, ${fmt(r.matched)} meet the ask`}`); window.open(r.url, '_blank'); }
          finally { b.textContent = 'County brief'; } }); } }; }).catch(() => {});
  if ($('#dxGo')) $('#dxGo').onclick = () => download('/api/export', {format: $('#dx').value, ...askOf(LAST.profile), all: true}, 'acre-search');
  if ($('#mkImport')) $('#mkImport').onsubmit = press(async own => { const f = $('#miFile').files[0], said = $('#miOut'); if (!f) { toast('Pick a CSV'); return; }
    const out = await api('/api/market/import', {body: {county: $('#miCounty').value, kind: $('#miKind').value, source: $('#miSource').value, licence: $('#miLicence').value, content_b64: await base64Of(f)}});
      own.shut(); if (!said.isConnected) toast(`${out.facts} market facts imported for ${out.county}`); said.textContent = `${out.parcels} parcels, ${out.facts} facts imported for ${out.county}; ${out.rejected.length} rows rejected${out.rejected.length ? ' (' + out.rejected.map(r => 'row ' + r[0] + ': ' + r[1]).join('; ') + ')' : ''}.`; });
}

/* ---------------------------------------------------------------- team --- */
// The keys and webhooks that an admin made are the workspace's and go on when that person is no longer one: which, and where to end them.
function goesOn(who, on) {
  once(null, `<h2 style="margin-top:0">What ${esc(who)} set up goes on</h2><p class="small">Whoever holds one of these keys still reads the whole workspace, and each webhook is still sent its alerts. End those that should not go on.</p>
    <ul class="small">${on.keys.map(k => `<li>API key <b>${esc(k.name || '')}</b> <span class="mono">${esc(k.prefix)}…</span>, ${k.scope === 'read' ? 'read only' : 'read and write'}</li>`).join('')}${on.webhooks.map(h => `<li>Webhook to <span class="mono">${esc(h.url)}</span></li>`).join('')}</ul>
    <p><a class="ul" href="#/settings">Settings →</a></p>`);
}
async function team() {
  const t = await api('/api/team'); const admin = ME.user.role === 'admin';
  const called = id => { const x = t.users.find(y => String(y.id) === id) || {}; return x.name || x.email || 'they'; };
  $('#view').innerHTML = `<div class="row"><h1 style="margin:0">Team</h1>${admin ? '<button class="pri right" id="inv">Invite</button>' : ''}</div>
  <p class="mute small">Admin manages the workspace; Analyst searches, ${pres() ? 'builds projects and writes memos' : 'scores, builds projects and writes reports'}; Viewer reads everything; External consultant reads and annotates only the projects they are on.</p>
  <div class="tbl"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Last sign-in</th><th>Signed in</th><th class="n">Sites</th><th class="n">Deadlines</th>${admin ? '<th><span class="sr">Actions</span></th>' : ''}</tr></thead><tbody>${t.users.map(u => `<tr><td>${esc(u.name || '')}</td><td>${esc(u.email)}</td><td>${admin ? `<select class="role" data-id="${u.id}" aria-label="Role of ${esc(u.name || u.email)}">${ME.roles.map(r => `<option ${r === u.role ? 'selected' : ''}>${r}</option>`).join('')}</select>` : esc(u.role)}${u.must_change ? ' <span class="small warn">temporary password</span>' : ''}</td><td class="small">${when(u.last_login)}</td><td class="small">${u.sessions ? `${u.sessions} device${u.sessions === 1 ? '' : 's'}` : '<span class="mute">nowhere</span>'}</td><td class="n">${u.sites ? `<a class="ul" href="#/sites">${u.sites}</a>` : '<span class="mute">0</span>'}</td><td class="n">${u.open_tasks ? `<a class="ul" href="#/tasks">${u.open_tasks}</a>${u.overdue_tasks ? ` <span class="warn small">${u.overdue_tasks} overdue</span>` : ''}` : '<span class="mute">0</span>'}</td>${admin ? `<td class="row"><button class="sm rp" data-id="${u.id}">Reset password</button>${u.totp_enabled ? `<button class="sm r2" data-id="${u.id}">Reset 2FA</button>` : ''}${u.id !== ME.user.id && u.sessions ? `<button class="sm so" data-id="${u.id}" aria-label="Sign ${esc(u.name || u.email)} out everywhere">Sign out</button>` : ''}${u.id !== ME.user.id ? `<button class="sm rm" data-id="${u.id}">Remove</button>` : ''}</td>` : ''}</tr>`).join('')}</tbody></table></div>
  <h2 id="acH">Activity</h2><p class="mute small">The audit log: every line the portal wrote about this workspace — sign-ins, invitations, stage moves, exports, endings — newest first.</p>
  <div class="row small" style="margin:8px 0" role="search" aria-labelledby="acH"><label for="acFrom" class="sr">From</label><input id="acFrom" type="date" aria-label="From" title="The log goes by days of universal time: one begins at 6 or 7 in the evening in Texas"><label for="acTo" class="sr">To</label><input id="acTo" type="date" aria-label="To" title="The log goes by days of universal time: one ends at 6 or 7 in the evening in Texas"><select id="acWho" aria-label="Person"><option value="">Anyone</option>${t.users.map(u => `<option value="${u.id}">${esc(u.name || u.email)}</option>`).join('')}</select><input id="acQ" type="search" placeholder="Filter by words or a person" aria-label="Filter the activity" style="max-width:260px"><span class="mute" id="acSum"></span>${admin ? '<a class="chip" id="acCsv" href="/api/activity?format=csv" download>Download CSV</a>' : ''}</div>
  <div id="acList"><p class="mute">Loading…</p></div>`;
  const ac = {offset: 0, rows: [], total: 0}; const PAGE = 100;
  const acParams = () => { const p = new URLSearchParams(); if ($('#acFrom').value) p.set('from', $('#acFrom').value); if ($('#acTo').value) p.set('to', $('#acTo').value); if ($('#acWho').value) p.set('user', $('#acWho').value); if ($('#acQ').value.trim()) p.set('q', $('#acQ').value.trim()); return p; };
  const acQs = () => { const p = acParams(); p.set('limit', PAGE); p.set('offset', ac.offset); return p.toString(); };
  const acLoad = async (more = false) => { const own = turnOf($('#acList')), r = await api('/api/activity?' + acQs()); if (!own()) return; ac.rows = more ? ac.rows.concat(r.activity) : r.activity; ac.total = r.total;
    $('#acSum').textContent = `${r.total} line${r.total === 1 ? '' : 's'}`; const csv = $('#acCsv'); if (csv) { const p = acParams(); p.set('format', 'csv'); csv.href = '/api/activity?' + p.toString(); }
    $('#acList').innerHTML = (ac.rows.map(a => `<p class="small"><span class="mute">${when(a.at)}</span> ${esc(a.user || '')} · ${esc(a.text)}</p>`).join('') || '<p class="mute">Nothing matches.</p>') + (ac.rows.length < ac.total ? `<p><button class="sm" id="acMore">Show ${Math.min(PAGE, ac.total - ac.rows.length)} more</button></p>` : '');
    const m = $('#acMore'); if (m) m.onclick = () => { ac.offset = ac.rows.length; acLoad(true); }; };
  let acT = 0; const acKick = () => { clearTimeout(acT); acT = setTimeout(() => { ac.offset = 0; acLoad(); }, 250); };
  ['#acFrom', '#acTo', '#acWho'].forEach(s => $(s).onchange = acKick); $('#acQ').oninput = acKick;
  await acLoad();
  if (!admin) return;
  $('#inv').onclick = () => { openDrawer(`<h2 style="margin-top:0">Invite someone</h2><label class="small mute">Email</label><input id="ie" type="email" style="width:100%"><label class="small mute" style="display:block;margin-top:8px">Name</label><input id="in" style="width:100%"><label class="small mute" style="display:block;margin-top:8px">Role</label><select id="ir" aria-label="Role" style="width:100%">${ME.roles.map(r => `<option value="${r}" ${r === 'analyst' ? 'selected' : ''}>${r}</option>`).join('')}</select><div style="margin-top:12px"><button class="pri" id="igo">Invite</button></div><div id="ires" style="margin-top:12px"></div>`);
    const res = $('#ires'); $('#igo').onclick = press(async () => { const email = $('#ie').value; const r = await api('/api/team', {body: {email, name: $('#in').value, role: $('#ir').value}});
      once(res, `<p>${esc(email)} is invited. Temporary password (shown once): <b class="mono">${esc(r.temporary_password)}</b></p>`); if (res.isConnected) DUE = location.hash; }); };
  document.querySelectorAll('.role').forEach(s => s.onchange = press(async () => { const r = await api(`/api/team/${s.dataset.id}`, {method: 'PATCH', body: {role: s.value}}); toast('Role updated'); if (r.go_on) goesOn(called(s.dataset.id), r.go_on); }));
  document.querySelectorAll('.rp').forEach(b => b.onclick = press(async () => { const r = await api(`/api/team/${b.dataset.id}`, {method: 'PATCH', body: {reset_password: true}}); once(null, `<h2 style="margin-top:0">Temporary password of ${esc(called(b.dataset.id))}</h2><p class="mono">${esc(r.temporary_password)}</p><p class="small mute">Shown once. They will be asked to set their own.</p>`); }));
  document.querySelectorAll('.r2').forEach(b => b.onclick = press(async own => { if (!confirm('Turn off this person\'s second factor? They sign in with their password alone until they set it up again.')) return; await api(`/api/team/${b.dataset.id}`, {method: 'PATCH', body: {reset_2fa: true}}); toast('Second factor reset'); own.done(); }));
  document.querySelectorAll('.so').forEach(b => b.onclick = press(async own => { if (!confirm('Sign this person out of every device? They sign in again with their password.')) return; const r = await api(`/api/team/${b.dataset.id}`, {method: 'PATCH', body: {sign_out: true}}); toast(`Signed out of ${r.signed_out} device${r.signed_out === 1 ? '' : 's'}`); own.done(); }));
  document.querySelectorAll('.rm').forEach(b => b.onclick = press(async own => { const r = await api(`/api/team/${b.dataset.id}`, {method: 'DELETE'}); own.done(); if (r.go_on) goesOn(called(b.dataset.id), r.go_on); }));
}

/* ------------------------------------------------------------ settings --- */
async function settings() {
  const w = await api('/api/workspace'); const admin = ME.user.role === 'admin', ext = ME.user.role === 'external'; const ws = w.workspace;
  const ss = await api('/api/sessions').catch(() => ({sessions: [], this: null}));
  const cal = await api('/api/calendar', {quiet: true}).catch(() => ({available: false, active: false}));
  $('#view').innerHTML = `<h1>Settings</h1><div class="grid g2">
    <div class="card"><h2 style="margin:0 0 8px">Workspace</h2><label class="small mute">Name</label><input id="wn" style="width:100%" value="${esc(ws.name)}" ${admin ? '' : 'disabled'}>
      <label class="small mute" style="display:block;margin-top:8px">Default use</label><select id="wu" style="width:100%" ${admin ? '' : 'disabled'}>${Object.entries(USE_LABEL).map(([k, l]) => `<option value="${k}" ${k === ws.default_use ? 'selected' : ''}>${l}</option>`).join('')}</select>
      ${ext ? '' : `<div class="grid g2" style="margin-top:8px"><div><label class="small mute">Default load (MW)</label><input id="wl" type="number" style="width:100%" value="${ws.default_load_mw ?? ''}" ${admin ? '' : 'disabled'}></div><div><label class="small mute">Default water (acre-ft/yr)</label><input id="ww" type="number" style="width:100%" value="${ws.default_water_afy ?? ''}" ${admin ? '' : 'disabled'}></div></div>
      <label class="small" style="display:block;margin-top:10px"><input type="checkbox" id="wshare" ${ws.share_knowledge ? 'checked' : ''} ${admin ? '' : 'disabled'}> Share into the pooled knowledge network — county and authority aggregates only (counts, medians and ranges at three entries or more), never a parcel, a name, a reason's text or one deal's price; opens the pool to this workspace in return</label>
      <label class="small" style="display:block;margin-top:8px"><input type="checkbox" id="wreq" ${ws.require_2fa ? 'checked' : ''} ${admin ? '' : 'disabled'}> Require a second factor of everyone in this workspace — each person is sent to set one up before anything else answers; turn your own on first</label>`}
      ${admin ? '<div style="margin-top:12px"><button class="pri" id="wgo">Save</button></div>' : ''}<p class="small mute" style="margin-top:10px">Plan: ${esc(ws.plan)}. A search that does not state a use is screened against the default${pres() ? '' : '; a site page scores against it unless you pick another use'}.</p></div>
    <div class="card" id="tfa"><h2 style="margin:0 0 8px">Two-factor sign-in</h2><p class="small mute">A six-digit code from an authenticator app (any TOTP app) after your password. ${ME.user.totp_enabled ? '<b>On</b> for your account.' : 'Off for your account.'}${ME.workspace.require_2fa ? ' Your workspace requires it.' : ''}</p>
      ${ME.user.totp_enabled ? '<div class="row"><input id="tfaPw" type="password" placeholder="Your password" autocomplete="current-password" aria-label="Your password"><button id="tfaOff">Turn off</button></div>' : '<button id="tfaOn">Set up</button><div id="tfaBox" aria-live="polite"></div>'}</div>
    <div class="card"><h2 style="margin:0 0 8px">Your password</h2><input id="pw1" type="password" placeholder="New password (10+ characters)" style="width:100%"><div style="margin-top:8px"><button id="pwgo">Change password</button></div>
      ${pres() ? '' : `<h2 style="margin:18px 0 8px">Readiness weights</h2><div class="tbl"><table><thead><tr><th>Use</th>${['power', 'water', 'development', 'transportation', 'land', 'commercial'].map(k => `<th class="n">${k.slice(0, 5)}</th>`).join('')}</tr></thead><tbody>${Object.entries(w.weights).map(([u, ww]) => `<tr><td>${esc(USE_LABEL[u] || u)}</td>${['power', 'water', 'development', 'transportation', 'land', 'commercial'].map(k => `<td class="n">${Math.round(ww[k] * 100)}%</td>`).join('')}</tr>`).join('')}</tbody></table></div>`}</div>
    <div class="card" id="sess"><h2 style="margin:0 0 8px">Where you're signed in</h2><p class="small mute">Every live session of yours — the device it was opened from, the address, when, and when it last asked for anything. A session lasts fourteen days; a password change ends the others.</p>
      <div class="tbl"><table class="small"><caption class="sr">Your sessions</caption><thead><tr><th>Device</th><th>Address</th><th>Signed in</th><th>Last seen</th><th><span class="sr">Action</span></th></tr></thead><tbody>${ss.sessions.map(s => `<tr><td>${esc(s.agent || 'unknown device')}${s.this ? ' <span class="pill new">this device</span>' : ''}</td><td class="mono">${esc(s.ip || '—')}</td><td>${when(s.created)}</td><td>${when(s.last_seen || s.created)}</td><td>${s.this ? '' : `<button class="sm sEnd" data-id="${s.id}" aria-label="End the session on ${esc(s.agent || 'unknown device')}">End</button>`}</td></tr>`).join('')}</tbody></table></div>
      ${ss.sessions.length > 1 ? '<div style="margin-top:8px"><button id="sessOthers">Sign out everywhere else</button></div>' : '<p class="small mute" style="margin-top:8px">Signed in here alone.</p>'}</div>
    <div class="card" id="cal"><h2 style="margin:0 0 8px">Calendar feed</h2><p class="small mute">Your open deadlines as a calendar that Outlook, Google Calendar or Apple Calendar subscribes to — an all-day entry per task with a date, named for the task and its parcel, with the project, the stage and who holds it. The link is yours alone and is shown once; a new one ends the old.</p>
      ${cal.available ? `<p class="small" id="calState">${cal.active ? `A link is issued (${when(cal.issued)}). Calendar apps re-read it about hourly.` : 'No link yet.'}</p><div class="row"><button id="calGo">${cal.active ? 'Issue a new link' : 'Issue a link'}</button>${cal.active ? '<button id="calOff">Remove the link</button>' : ''}</div><div id="calRes" aria-live="polite"></div>` : '<p class="small mute">A consultant reads the deadlines ' + (pres() ? '' : 'on the pages of their projects and ') + 'in the digest; the feed is for the workspace\'s own people.</p>'}</div>
    <div class="card"><h2 style="margin:0 0 8px">API keys</h2><p class="small mute">For Acre Data / API customers: the same search and site endpoints under a bearer key. A read-and-write key acts as an analyst; a read-only key as a viewer — the search, the sites and the lists, never a write.</p>${w.keys.map(k => `<p class="small mono">${esc(k.prefix)}… · ${esc(k.name)} · ${k.scope === 'read' ? 'read only' : 'read and write'} · ${k.revoked ? 'revoked' : 'active'} · last used ${when(k.last_used)} ${admin && !k.revoked ? `<button class="sm rk" data-id="${k.id}">Revoke</button>` : ''}</p>`).join('') || `<p class="mute small">${ext ? "The workspace's own are not listed for you." : 'None.'}</p>`}
      ${admin ? '<div class="row" style="margin-top:8px"><input id="kn" placeholder="Key name" aria-label="Key name"><select id="ks" aria-label="Key scope"><option value="write">Read and write</option><option value="read">Read only</option></select><button id="kgo">Create key</button></div><div id="kres"></div>' : ''}</div>
    <div class="card"><h2 style="margin:0 0 8px">Webhooks</h2><p class="small mute">An alert — ${pres() ? "a tract that comes onto a saved search's list or leaves it" : "a parcel entering or leaving a saved search's Tier 1, a live site whose score moved"}, a deadline, a document finding — is posted to each endpoint as JSON signed with its secret (<span class="mono">X-Acre-Signature</span>, HMAC-SHA256). Three attempts; ten failures in a row pause an endpoint.</p><div id="whList"><p class="small mute">${admin ? 'Loading…' : 'An admin manages the endpoints.'}</p></div>
      ${admin ? '<label class="small mute" style="display:block;margin-top:10px" for="whUrl">Endpoint URL</label><input id="whUrl" placeholder="https://hooks.example.com/acre" style="width:100%"><div id="whKinds" class="small" style="margin-top:6px"></div><div class="row" style="margin-top:8px"><button id="whGo">Add endpoint</button></div><div id="whRes" aria-live="polite"></div>' : ''}</div>
  </div>`;
  $('#pwgo').onclick = press(async () => { await api('/api/password', {body: {password: $('#pw1').value}}); toast('Password changed'); ME.user.must_change = 0; clear('#pw1'); });
  if ($('#tfaOn')) $('#tfaOn').onclick = press(async () => { const box = $('#tfaBox'), s = await api('/api/2fa/setup', {body: {}}); if (!box.isConnected) return; box.innerHTML = `<p class="small" style="margin-top:8px">Add this key to your authenticator app — type it in, or open the link on the phone that holds the app:</p><p class="mono" style="word-break:break-all">${esc(s.secret)}</p><p class="small"><a class="ul" href="${esc(s.uri)}">otpauth link</a> · ${s.digits} digits every ${s.period} seconds</p><div class="row"><input id="tfaCode" inputmode="numeric" maxlength="6" placeholder="Code from the app" aria-label="Code from the app"><button class="pri" id="tfaGo">Turn on</button></div>`;
    $('#tfaGo').onclick = press(async own => { await api('/api/2fa/enable', {body: {code: $('#tfaCode').value}}); ME.user.totp_enabled = 1; toast('Second factor on'); own.done(); }); });
  if ($('#tfaOff')) $('#tfaOff').onclick = press(async own => { await api('/api/2fa/disable', {body: {password: $('#tfaPw').value}}); ME.user.totp_enabled = 0; toast('Second factor off'); own.done(); });
  document.querySelectorAll('.sEnd').forEach(b => b.onclick = press(async own => { await api(`/api/sessions/${b.dataset.id}`, {method: 'DELETE'}); toast('Session ended'); own.done(); }));
  if ($('#calGo')) $('#calGo').onclick = press(async () => { const res = $('#calRes'), r = await api('/api/calendar', {body: {}}); const full = p => location.origin + p;
    res.innerHTML = ''; once(res, `<p class="small" style="margin-top:8px">${r.rotated ? 'New link — the old one no longer answers.' : 'Your link'} (shown once): add it to your calendar app as a subscription by URL.</p><p class="small">Every open deadline of the workspace:</p><p class="mono small" style="overflow-wrap:anywhere"><b>${esc(full(r.url))}</b></p><p class="small">Only the ones assigned to you:</p><p class="mono small" style="overflow-wrap:anywhere"><b>${esc(full(r.mine_url))}</b></p>`); if (!res.isConnected) return;
    $('#calState').textContent = 'A link is issued (just now). Calendar apps re-read it about hourly.'; $('#calGo').textContent = 'Issue a new link'; if (!$('#calOff')) { const b = document.createElement('button'); b.id = 'calOff'; b.textContent = 'Remove the link'; $('#calGo').after(b); b.onclick = calOff; } });
  const calOff = press(async own => { await api('/api/calendar', {method: 'DELETE'}); toast('Calendar link removed'); if ($('#calRes')) $('#calRes').innerHTML = ''; own.done(); });
  if ($('#calOff')) $('#calOff').onclick = calOff;
  if ($('#sessOthers')) $('#sessOthers').onclick = press(async own => { const r = await api('/api/sessions/end_others', {body: {}}); toast(`Signed out of ${r.ended} other device${r.ended === 1 ? '' : 's'}`); own.done(); });
  if (!admin) return;
  $('#wgo').onclick = press(async () => { await api('/api/workspace', {method: 'PATCH', body: {name: $('#wn').value, default_use: $('#wu').value, default_load_mw: +$('#wl').value || null, default_water_afy: +$('#ww').value || null, share_knowledge: $('#wshare').checked, require_2fa: $('#wreq').checked}}); toast('Saved'); ME = await api('/api/me', {any: true}); $('#wsName').textContent = ME.workspace.name; });
  $('#kgo').onclick = press(async () => { const res = $('#kres'), name = $('#kn').value, r = await api('/api/keys', {body: {name, scope: $('#ks').value}}); once(res, `<p class="small">Your ${r.scope === 'read' ? 'read-only' : 'read-and-write'} key ${name ? `“${esc(name)}” ` : ''}(shown once): <b class="mono">${esc(r.key)}</b></p>`); });
  document.querySelectorAll('.rk').forEach(b => b.onclick = press(async own => { await api(`/api/keys/${b.dataset.id}`, {method: 'DELETE'}); own.done(); }));
  loadWebhooks();
}

async function loadWebhooks() {
  const box = $('#whList'); if (!box) return; const own = turnOf(box), r = await api('/api/webhooks'); if (!own()) return;
  // a presentation says an event by what it is; one of the scoring's, chosen before, stays chosen and is only counted
  const word = k => !pres() ? k : r.events[k] || {ping: 'test', rules: "a county's rules were read again", watched: 'something moved on a site that a person follows'}[k] || NOT_SHOWN;
  const chosen = ks => { const told = ks.filter(k => !pres() || r.events[k]); const more = ks.length - told.length; return [...told.map(k => esc(word(k))), ...(more ? [`${more} ${NOT_SHOWN}`] : [])].join(pres() ? '; ' : ', '); };
  box.innerHTML = r.webhooks.length ? `<div class="tbl"><table class="small"><caption class="sr">Webhook endpoints</caption><thead><tr><th>Endpoint</th><th>Events</th><th>State</th><th>Deliveries</th><th><span class="sr">Actions</span></th></tr></thead><tbody>${r.webhooks.map(h => `<tr><td class="mono" style="word-break:break-all">${esc(h.url)}</td><td>${h.kinds.length ? chosen(h.kinds) : 'every event'}</td><td>${h.active ? 'active' : `<span class="warn">${h.failures ? `paused after ${h.failures} failures` : 'paused'}</span>`}</td><td>${h.delivered} delivered · ${h.failed} failed${h.last_status ? ` · last ${esc(h.last_status)} ${when(h.last_at)}` : ''}</td><td><div class="row" style="flex-wrap:wrap;gap:4px"><button class="sm wht" data-id="${h.id}">Test</button><button class="sm whp" data-id="${h.id}" data-active="${h.active ? 1 : 0}">${h.active ? 'Pause' : 'Resume'}</button><button class="sm whd" data-id="${h.id}">Log</button><button class="sm whr" data-id="${h.id}">Rotate secret</button><button class="sm whx" data-id="${h.id}">Remove</button></div></td></tr>`).join('')}</tbody></table></div>` : '<p class="small mute">No endpoints yet.</p>';
  rewrite($('#whKinds'), '<span class="mute">Events: </span>' + Object.entries(r.events).map(([k, l]) => `<label title="${esc(l)}" style="margin-right:10px"><input type="checkbox" class="whk" id="whk_${esc(k)}" value="${k}" checked> ${esc(word(k))}</label>`).join(''));
  const res = $('#whRes'); $('#whGo').onclick = press(async () => { const kinds = [...document.querySelectorAll('.whk:checked')].map(i => i.value); const all = kinds.length === Object.keys(r.events).length;
    if (!kinds.length) { toast('Tick the events that it is to be told.'); return; }                                  // (an endpoint on file without a kind is told of every one)
    const url = $('#whUrl').value, o = await api('/api/webhooks', {body: {url, kinds: all ? [] : kinds}}); once(res, `<p class="small">Endpoint added. Its secret (shown once): <b class="mono">${esc(o.secret)}</b></p>`); if (!res.isConnected) return; if ($('#whUrl').value === url) $('#whUrl').value = ''; loadWebhooks(); });
  const on = (cls, fn) => document.querySelectorAll(cls).forEach(b => b.onclick = press((own, b) => fn(b)));
  on('.wht', async b => { const o = await api(`/api/webhooks/${b.dataset.id}/test`, {body: {}}); toast(o.status === 'delivered' ? `Delivered — HTTP ${o.http} in ${o.ms} ms` : `Failed — ${o.error || 'no answer'}${o.paused ? '; the endpoint is paused' : ''}`, 6000); loadWebhooks(); });
  on('.whp', async b => { await api(`/api/webhooks/${b.dataset.id}`, {method: 'PATCH', body: {active: b.dataset.active !== '1'}}); loadWebhooks(); });
  on('.whr', async b => { const o = await api(`/api/webhooks/${b.dataset.id}/rotate`, {body: {}}); once(res, `<p class="small">New secret of <span class="mono">${esc((r.webhooks.find(h => String(h.id) === b.dataset.id) || {}).url || '')}</span> (shown once): <b class="mono">${esc(o.secret)}</b></p>`); });
  on('.whx', async b => { await api(`/api/webhooks/${b.dataset.id}`, {method: 'DELETE'}); loadWebhooks(); });
  on('.whd', async b => { const mine = nextSheet(), o = await api(`/api/webhooks/${b.dataset.id}/deliveries`); if (mine()) openDrawer(`<h2 style="margin-top:0">Deliveries</h2>${o.deliveries.length ? `<div class="tbl"><table class="small"><caption class="sr">Recent deliveries</caption><thead><tr><th>When</th><th>Event</th><th>Status</th><th class="n">Tries</th><th class="n">HTTP</th><th>Error</th></tr></thead><tbody>${o.deliveries.map(d => `<tr><td>${when(d.at)}</td><td>${esc(word(d.event))}</td><td>${esc(d.status)}</td><td class="n">${d.attempts}</td><td class="n">${d.http ?? '—'}</td><td class="small">${esc(d.error || '')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small mute">Nothing delivered yet — press Test.</p>'}`); });
}

boot();
