// The property workspace page (integration layer). It reads /api/v1/integration under the portal's sign-in and
// renders one property in twelve tabs. Every value it shows comes from the API with its basis and source; a source
// that could not be read is shown as unavailable, with its reason. No party name is ever part of the payload.
'use strict';
const $ = s => document.querySelector(s);
const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + 's')}`;
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const num = (v, d = 1) => v === null || v === undefined ? 'unknown' : Number(v).toLocaleString('en-US', {maximumFractionDigits: d, minimumFractionDigits: d});
const API = '/api/v1/integration';
const TABS = [['overview', 'Overview'], ['surface', 'Surface & Development'], ['water', 'Water Intelligence'],
  ['minerals', 'Minerals & Production'], ['ownership', 'Ownership'], ['title', 'Title & Documents'],
  ['infrastructure', 'Infrastructure'], ['assembly', 'Parcel Assembly'], ['financial', 'Financial Analysis'],
  ['risks', 'Risks & Verification'], ['activity', 'Activity & Monitoring'], ['reports', 'Reports']];
let WS = null, TAB = 'overview', MAP = null, PARAMS = {};

function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); setTimeout(() => t.classList.remove('on'), 2600); }
async function api(path, opts = {}) {
  const r = await fetch(path, {method: opts.method || 'GET', credentials: 'same-origin',
    headers: opts.body ? {'Content-Type': 'application/json'} : {}, body: opts.body ? JSON.stringify(opts.body) : undefined});
  if (r.status === 401) { $('#pw-err').innerHTML = 'Sign in at <a href="/">the portal</a> first, then come back.'; throw new Error('sign in'); }
  if (r.status === 404 && path.startsWith(API)) { const j = await r.json().catch(() => ({})); throw new Error(j.detail || 'not found'); }
  if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.detail || r.statusText); }
  return r.json();
}
const chip = (label, av) => `<span class="chip ${esc((av || {}).status)}" title="${esc((av || {}).reason)}">${esc(label)}: ${esc((av || {}).status || 'unknown')}</span>`;
const basis = b => b ? `<span class="basis ${esc(b)}">${esc(b)}</span>` : '';
const list = xs => xs && xs.length ? '<ul>' + xs.map(x => `<li>${esc(x)}</li>`).join('') + '</ul>' : '<p class="mute">None.</p>';
const unavailable = av => `<p>${chip('source', av)}</p><p class="mute">${esc((av || {}).reason)}</p>`;
// Renovo's tracts for the survey unit, as Renovo reports them: a candidate is never merged into the property.
function renovoTracts(r) {
  const av = (r || {}).availability || {}, cs = (r || {}).candidates || [];
  if (av.status !== 'available') return unavailable(av);
  if (!cs.length) return `<p>${chip('source', av)}</p><p class="mute">Renovo holds no tract for this survey unit.</p>`;
  const unit = l => [l.abstract && 'A-' + l.abstract, l.block && 'Blk ' + l.block, l.section && 'Sec ' + l.section]
    .filter(Boolean).join(' · ');
  const how = c => c.conflict && c.conflict.length ? 'differs on ' + c.conflict.join(', ') : (c.method || 'compared').replace(/_/g, ' ');
  const open = c => c.mineral_desk ? `<div><a href="${esc(c.mineral_desk)}" target="_blank" rel="noopener">Open in Renovo</a></div>` : '';
  const rows = cs.map(c => `<tr><td><span class="mono">${esc(c.renovo_tract)}</span>${open(c)}</td><td>${esc(unit(c.labels || {}))}</td>
    <td>${esc(how(c))}</td><td class="n">${c.acres == null ? '' : num(c.acres, 1)}</td><td class="n">${esc(c.wells ?? '')}</td>
    <td>${esc(c.hbp ?? '')}</td><td class="n">${esc(c.opportunity ?? '')}</td></tr>`).join('');
  return `<p>${chip('source', av)}</p><div class="tbl"><table id="pw-renovo"><tr><th>Renovo tract</th><th>Survey unit</th><th>Compared</th>
    <th class="n">Acres</th><th class="n">Wells</th><th>Held by production</th><th class="n">Opportunity</th></tr>${rows}</table></div>
    <p class="small mute">As Renovo reports them, unverified here. A candidate is not this property until a person confirms it; owners are withheld.</p>`;
}
function qs(o) { return Object.entries(o).filter(([, v]) => v !== '' && v !== null && v !== undefined).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join('&'); }

$('#pw-form').addEventListener('submit', async e => {
  e.preventDefault(); $('#pw-err').textContent = '';
  const f = new FormData(e.target), q = qs(Object.fromEntries(f));
  try {
    const r = await api(`${API}/search?${q}`);
    $('#pw-results').innerHTML = r.results.length ? r.results.map(h => `<div class="pw-hit"><b>${esc(h.title)}</b>
      <span class="mute small">${esc(h.county)} · ${esc(h.method)} · ${esc(h.confidence)} confidence${h.kind === 'account' ? ' · no research dossier' : ''}</span>
      <button class="sm pri" data-uid="${esc(h.uid)}">Open</button></div>`).join('')
      : '<p class="mute">No property here matches. Searches reach the researched properties and, by account, the large-tract inventory.</p>';
    $('#pw-results').querySelectorAll('button[data-uid]').forEach(b => b.onclick = () => open(b.dataset.uid, {}));
  } catch (err) { if (err.message !== 'sign in') $('#pw-err').textContent = err.message; }
});

async function open(uid, params) {
  PARAMS = params; $('#pw-err').textContent = '';
  try { WS = await api(`${API}/property/${encodeURIComponent(uid)}?${qs(params)}`); }
  catch (err) { if (err.message !== 'sign in') $('#pw-err').textContent = err.message; return; }
  history.replaceState(null, '', `?${qs({uid, ...params})}`);
  $('#pw-prop').hidden = false; $('#pw-uid').textContent = WS.uid; $('#pw-title').textContent = WS.title;
  $('#pw-avail').innerHTML = Object.entries(WS.availability).map(([k, v]) => chip(k, v)).join(' ');
  const pf = $('#pw-params'); for (const [k, v] of Object.entries(params)) if (pf.elements[k]) pf.elements[k].value = v;
  renderTabs(); drawMap(); loadProjects(); underground(WS.uid);
}
// "Explore underground": the subsurface viewer for this property, shown only where the portal serves the module
async function underground(uid) {
  const a = $('#pw-under'); a.hidden = true;
  try {
    const r = await fetch('/api/v1/subsurface/health', { credentials: 'same-origin' });
    if (r.ok) { a.href = '/subsurface?pid=' + encodeURIComponent(uid); a.hidden = false; }
  } catch (e) { /* the module is not mounted: no action */ }
}
$('#pw-params').addEventListener('submit', e => {
  e.preventDefault(); const f = Object.fromEntries(new FormData(e.target));
  if (!f.demand) { delete f.unit; delete f.days; delete f.peak; delete f.yield_gpm; }
  open(WS.uid, Object.fromEntries(Object.entries(f).filter(([, v]) => v !== '')));
});

function renderTabs() {
  $('#pw-tabs').innerHTML = TABS.map(([k, label]) => `<button role="tab" aria-selected="${k === TAB}" data-tab="${k}">${esc(label)}</button>`).join('');
  $('#pw-tabs').querySelectorAll('button').forEach(b => b.onclick = () => { TAB = b.dataset.tab; renderTabs(); });
  $('#pw-panel').innerHTML = (RENDER[TAB] || (() => ''))(WS.tabs[TAB] || {});
  if (TAB === 'risks') { bindReviews(); loadChecks(WS.uid); }
  if (TAB === 'water' && WS.tabs.water.oilfield_water.route) loadLens(WS.uid);
  if (TAB === 'water') bindNear(WS.uid);
  if (TAB === 'activity') loadWatch(WS.uid);
  if (TAB === 'financial') loadFeas(WS.uid);
}

async function loadWatch(uid) {
  const box = () => $('#pw-watch');
  try {
    const all = await api(`${API}/saved`), s = (all.saved || []).filter(r => r.uid === uid);
    if (!box()) return;
    if (!s.length) { box().innerHTML = '<p class="mute">Not saved here. Save it to a project to watch its records.</p>'; return; }
    const c = await api(`${API}/saved/${s[0].id}/changes`);
    if (!box()) return;
    const saved = new Date(s[0].at * 1000).toISOString().slice(0, 10), note = c.note || '';
    // a property saved before monitoring existed has no snapshot: say so, never "no change"
    box().innerHTML = (!c.since ? `<p>Saved ${esc(saved)}.</p><button class="sm" id="pw-ack">Take a snapshot to watch it</button>`
      : `<p>Saved ${esc(saved)}; records as of the snapshot of ${esc(c.since)}, checked ${esc(c.checked || '')}.</p>`
      + (c.changes.length ? `<table><tr><th>What changed</th><th>Before</th><th>Now</th></tr>${c.changes.map(x => `<tr><td>${esc(x.what)}</td><td>${esc(x.before)}</td><td>${esc(x.after)}</td></tr>`).join('')}</table>
        <button class="sm" id="pw-ack">Acknowledge these changes</button>` : '<p class="mute">No change observed in the records since the snapshot.</p>'))
      + `<p class="small mute">${esc(note.charAt(0).toUpperCase() + note.slice(1))}.</p>`;
    const ack = $('#pw-ack');
    if (ack) ack.onclick = async () => { try { await api(`${API}/saved/${s[0].id}/snapshot`, {method: 'POST'}); loadWatch(uid); } catch (err) { toast(err.message); } };
    const h = await api(`${API}/saved/${s[0].id}/history`);
    if (!box()) return;
    box().insertAdjacentHTML('beforeend', pipeline(s[0], all.stages || [], h));
    bindStage(s[0].id, uid);
  } catch (err) { if (box()) box().innerHTML = `<p class="mute">${esc(err.message)}</p>`; }
}

// the pipeline: a saved property moved along the portal's own stages, each move kept; no one is named
const stageWord = (stages, id) => (stages.find(x => x.id === id) || {label: id}).label;
function pipeline(row, stages, h) {
  const w = id => esc(stageWord(stages, id));
  const line = e => e.kind === 'saved' ? `Saved (${w(e.to)})` : e.kind === 'snapshot' ? 'A snapshot of its records kept'
    : `${w(e.from)} → ${w(e.to)}${e.reason ? ': ' + esc(e.reason) : ''}`;
  return `<h3>Pipeline</h3><p>Stage: <b>${w(row.stage)}</b> since ${esc(ssWhen(row.stage_at))}${row.stage_reason ? ' (' + esc(row.stage_reason) + ')' : ''}.</p>
    <form id="pw-stage" class="row"><label>Move to <select name="stage">${stages.filter(x => x.id !== row.stage).map(x => `<option value="${esc(x.id)}">${esc(x.label)}</option>`).join('')}</select></label>
      <label class="grow">Why <input name="reason" maxlength="500" placeholder="needed to reject or close it"></label><button class="sm" type="submit">Move</button></form>
    <h3>History</h3><ul class="pw-hist" id="pw-hist">${h.events.map(e => `<li><span class="small mute">${esc(ssWhen(e.at))}</span> ${line(e)} <span class="small mute">(${e.by_you ? 'you' : 'another member'})</span></li>`).join('')}</ul>
    <p class="small mute">${esc(h.note.charAt(0).toUpperCase() + h.note.slice(1))}.</p>`;
}
function bindStage(sid, uid) {
  const f = $('#pw-stage'); if (!f) return;
  f.onsubmit = async e => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(f));
    try { await api(`${API}/saved/${sid}`, {method: 'PATCH', body: {stage: v.stage, reason: v.reason}}); toast('Moved'); loadWatch(uid); }
    catch (err) { toast(err.message); }
  };
}

// verification requests: each checklist item tracked from open to verified; nothing is sent from here
const MOVE_WORD = {requested: 'Mark requested', received: 'Mark received', verified: 'Mark verified', open: 'Back to open'};
async function loadChecks(uid) {
  let r;
  try { r = await api(`${API}/property/${encodeURIComponent(uid)}/requests`); } catch (err) { return; }
  if (WS.uid !== uid || TAB !== 'risks' || !$('#pw-checks')) return;
  const by = {};
  r.requests.forEach(q => { by[q.item] = q; });
  $('#pw-checks').querySelectorAll('td[data-i]').forEach(td => {
    const c = WS.checklist[Number(td.dataset.i)], q = by[c.item];
    td.innerHTML = !q ? `<button class="sm" data-track="1">Track</button>`
      : `<span class="chip ${q.status === 'verified' ? 'available' : 'incomplete'}">${esc(q.status)}</span>${q.source ? ` <span class="small mute">${esc(q.source)}</span>` : ''}
        ${(r.moves[q.status] || []).map(m => `<button class="sm" data-move="${esc(m)}">${esc(MOVE_WORD[m] || m)}</button>`).join(' ')}
        ${(r.moves[q.status] || []).includes('verified') ? `<input class="sm" data-src size="18" placeholder="source of the answer">` : ''}`;
    const tb = td.querySelector('button[data-track]');
    if (tb) tb.onclick = async () => {
      try { await api(`${API}/property/${encodeURIComponent(uid)}/requests?${qs(PARAMS)}`, {method: 'POST', body: {item: c.item}}); loadChecks(uid); }
      catch (err) { toast(err.message); }
    };
    td.querySelectorAll('button[data-move]').forEach(b => b.onclick = async () => {
      const src = td.querySelector('input[data-src]');
      const body = {status: b.dataset.move};
      if (b.dataset.move === 'verified') body.source = src ? src.value : '';
      try { await api(`${API}/requests/${q.id}`, {method: 'PATCH', body}); loadChecks(uid); }
      catch (err) { toast(err.message); }
    });
  });
}

// the feasibility scenarios: the user's inputs, kept while the page is open, worked through by the API's formulas
const FEAS_IN = {};
const FEAS_GROUPS = [['Land', ['purchase_price', 'price_per_acre', 'acquisition_expenses', 'survey_expenses', 'title_expenses', 'usable_acres']],
  ['Water', ['well_drilling', 'pumping_equipment', 'water_storage', 'pipeline']],
  ['Site', ['electrical', 'roads', 'site_preparation', 'clearing', 'grading', 'permitting', 'contingency_pct']],
  ['Money', ['financing_rate_pct', 'operating_per_year', 'revenue_per_year', 'hold_years', 'discount_rate_pct']]];
const FEAS_FIG = [['land_cost', 'Land cost', '$'], ['acquisition_total', 'Acquisition total', '$'], ['water_development', 'Water development', '$'],
  ['development_total', 'Development total', '$'], ['financing', 'Financing', '$'], ['total_project_cost', 'Total project cost', '$'],
  ['cost_per_gross_acre', 'Cost per gross acre', '$'], ['cost_per_usable_acre', 'Cost per usable acre', '$'],
  ['water_cost_per_acre_foot', 'Water cost per acre-foot', '$'], ['water_cost_per_thousand_gallons', 'Water cost per 1,000 gallons', '$'],
  ['operating_total', 'Operating total', '$'], ['net_cash_per_year', 'Net cash a year', '$'], ['break_even_revenue_per_year', 'Break-even revenue a year', '$'],
  ['years_to_recover', 'Years to recover', 'yr'], ['return_on_investment', 'Return on investment', '%'], ['net_present_value', 'Net present value', '$'],
  ['internal_rate_of_return', 'Internal rate of return', '%']];
const feasCell = (v, u) => v === null || v === undefined ? '<span class="mute small">needs an input</span>'
  : u === '$' ? (v < 0 ? '−$' : '$') + num(Math.abs(v), Math.abs(v) >= 100 ? 0 : 2) : u === '%' ? num(v * 100, 1) + '%' : num(v, 1);
async function loadFeas(uid, inputs) {
  const box = () => $('#pw-feas');
  try {
    const r = await api(`${API}/property/${encodeURIComponent(uid)}/feasibility?${qs(Object.assign({}, PARAMS, inputs || {}))}`);
    if (!box() || WS.uid !== uid || TAB !== 'financial') return;
    const meta = r.inputs;
    box().innerHTML = `<form id="pw-feas-form"><div class="tbl"><table><tr><th>Assumption</th><th>Low</th><th>Base</th><th>High</th></tr>${FEAS_GROUPS.map(([g, keys]) => `<tr><th colspan="4">${esc(g)}</th></tr>`
        + keys.map(k => `<tr><td>${esc(meta[k].label)} <span class="small mute">${esc(meta[k].unit)}</span></td>${['low', 'base', 'high'].map(s => `<td><input name="${s}.${k}" inputmode="decimal" size="10" value="${esc(FEAS_IN[s + '.' + k] || '')}"></td>`).join('')}</tr>`).join('')).join('')}</table></div>
      <button class="pri" type="submit">Work it through</button></form><div id="pw-feas-out">${feasOut(r, uid)}</div>`;
    $('#pw-feas-form').onsubmit = e => {
      e.preventDefault();
      Object.keys(FEAS_IN).forEach(k => delete FEAS_IN[k]);
      new FormData(e.target).forEach((v, k) => { if (String(v).trim() !== '') FEAS_IN[k] = String(v).trim(); });
      loadFeas(uid, FEAS_IN);
    };
  } catch (err) { if (box()) box().innerHTML = `<p class="bad">${esc(err.message)}</p>`; }
}
function feasOut(r, uid) {
  if (!r.scenarios.length) return '<p class="mute">Enter at least one assumption, then work it through.</p>';
  const cols = [];
  r.scenarios.forEach(s => Object.keys(s.by_measure).forEach(m => cols.push([s, m])));
  const needs = cols.map(([s, m]) => Object.entries(s.by_measure[m].needs).map(([f, n]) => `${f}: ${n}`)).flat();
  const sens = r.sensitivity && r.sensitivity.rows.length ? `<h3>Sensitivity <span class="small mute">${esc(r.sensitivity.scenario)} scenario, ${esc(r.sensitivity.measure)} acres; each input moved 10% either way</span></h3>
    <div class="tbl"><table><tr><th>Input</th><th class="n">Swing in the ${esc(r.sensitivity.rows[0].measure.replace(/_/g, ' '))}</th></tr>${r.sensitivity.rows.slice(0, 8).map(x => `<tr><td>${esc(x.input)}</td><td class="n">$${num(x.swing, 0)}</td></tr>`).join('')}</table></div>` : '';
  return `<div class="tbl"><table id="pw-feas-res"><tr><th>Figure</th>${cols.map(([s, m]) => `<th class="n">${esc(s.scenario)}<br><span class="small mute">${esc(m)} acres</span></th>`).join('')}</tr>
    ${FEAS_FIG.map(([k, l, u]) => `<tr><td>${esc(l)}</td>${cols.map(([s, m]) => `<td class="n">${feasCell(s.by_measure[m].figures[k], u)}</td>`).join('')}</tr>`).join('')}</table></div>
    ${needs.length ? `<p class="small mute">Not worked out: ${esc([...new Set(needs)].join('; '))}.</p>` : ''}${sens}
    <h3>Formulas</h3><ul class="small">${r.formulas.map(f => `<li>${esc(f)}</li>`).join('')}</ul>
    <p class="small mute">${esc(r.never.charAt(0).toUpperCase() + r.never.slice(1))}.</p>
    <p><a href="${API}/property/${encodeURIComponent(uid)}/report.html?${qs(Object.assign({}, PARAMS, FEAS_IN))}" target="_blank" rel="noopener">The report with these scenarios</a></p>`;
}

const LENS = {};
// The supply search around the property: the demand is the page's own; each tract opens as a property.
function bindNear(uid) {
  const f = $('#pw-near'); if (!f) return;
  f.addEventListener('submit', async e => {
    e.preventDefault();
    const box = $('#pw-near-out');
    box.innerHTML = '<p class="mute">Reading the tracts around it (the first read takes about half a minute)…</p>';
    const v = Object.fromEntries(new FormData(f)), p = {uid, within_mi: v.within_mi, aquifer: v.aquifer};
    for (const k of ['demand', 'unit', 'days', 'peak', 'yield_gpm']) if (PARAMS[k] !== undefined && PARAMS[k] !== '') p[k] = PARAMS[k];
    let r; try { r = await api(`${API}/water/near?${qs(p)}`); } catch (err) { box.innerHTML = `<p class="mute">${esc(err.message)}</p>`; return; }
    if (!$('#pw-near-out') || WS.uid !== uid) return;
    $('#pw-near-out').innerHTML = nearOut(r) + saveSearch('near', p, `Supply within ${p.within_mi} miles of ${uid}`);
    bindSave($('#pw-near-out'));
  });
}
function nearOut(r) {
  const c = r.counts, d = r.demand;
  const head = `<p>${esc(plural(r.results.length, 'tract'))} shown of ${esc(c.matched)} within ${esc(r.within_mi)} miles (${esc(plural(c.counties, 'county', 'counties'))} read). Order: ${esc(r.order)}.</p>`
    + (d ? `<p class="small">Sized for ${num(r.need_afy)} acre-feet a year (${num(d.average.gpm, 0)} gpm on average, ${num(d.peak.gpm, 0)} gpm at the peak)${d.period ? `, ${num(d.period.acre_feet)} acre-feet over ${esc(d.period.days)} days` : ''}.</p>`
      : '<p class="small mute">No demand entered above: the tracts are listed without sizing.</p>');
  const aq = x => [...x.facts.major_aquifers, ...x.facts.minor_aquifers].join(', ') || 'none mapped';
  const name = x => x.kind === 'dossier' ? x.uid : x.accounts[0];
  const row = x => `<tr><td class="n">${num(x.distance_mi, 1)}</td><td class="mono"><a href="?${qs({...PARAMS, uid: x.uid})}">${esc(name(x))}</a><div class="small mute">${esc(x.county)} County</div></td>
    <td class="n">${x.appraisal_acres == null ? '' : num(x.appraisal_acres, 1)}</td><td>${esc(x.facts.district)}</td><td>${esc(aq(x))}</td>
    <td class="n">${esc(x.readiness_water.score ?? '')}</td><td class="n">${x.infrastructure.wells_at_yield == null ? '' : esc(x.infrastructure.wells_at_yield)}</td></tr>`;
  return head + `<div class="tbl"><table id="pw-near-table"><tr><th class="n">Miles</th><th>Tract (account)</th><th class="n">Roll acres</th><th>District</th><th>Aquifers</th><th class="n">Readiness Water</th><th class="n">Wells</th></tr>${r.results.map(row).join('')}</table></div>`
    + `<h3>Evidence and questions, tract by tract</h3>${r.results.map(x => `<details><summary>${esc(name(x))}, ${num(x.distance_mi, 1)} miles</summary>${nearDetail(x)}</details>`).join('')}`
    + `<h3>Limits</h3><ul>${r.limitations.map(x => `<li>${esc(x)}</li>`).join('')}</ul><h3>Next steps</h3><ol>${r.next_steps.map(x => `<li>${esc(x)}</li>`).join('')}</ol><p><b>${esc(r.never)}</b></p>`;
}
function nearDetail(x) {
  const ev = x.supply_evidence, q = x.questions;
  const facts = ev.read ? `<ul class="lens">${ev.facts.map(f => `<li class="${f.said ? '' : 'silent'}">${esc(f.text)}</li>`).join('')}</ul>`
    : `<p class="small mute">${esc(ev.note || (ev.availability || {}).reason || '')}</p>`;
  const ask = (k, t) => `<h4>${t}</h4><ul>${q[k].map(s => `<li>${esc(s)}</li>`).join('')}</ul>`;
  return `<p class="small">${esc(x.tier)}; read at the tract's centroid; a line of at least ${num(x.infrastructure.line_mi_at_least, 1)} miles ${basis('estimated')}.</p>${facts}`
    + ask('district', 'For the district') + ask('driller', 'For a driller') + ask('engineer', 'For an engineer');
}
async function loadLens(uid) {
  try { LENS[uid] = LENS[uid] || await api(`${API}/property/${encodeURIComponent(uid)}/oilfield-lens`); }
  catch (err) { if ($('#pw-lens')) $('#pw-lens').innerHTML = `<p class="mute">${esc(err.message)}</p>`; return; }
  const box = $('#pw-lens'); if (!box || WS.uid !== uid || TAB !== 'water') return;
  const lz = LENS[uid], av = lz.availability || {};
  if (!lz.parts) { box.innerHTML = unavailable(av); return; }
  const when = f => !f.read ? '' : f.read === f.read_last ? `read ${f.read}` : `read ${f.read} to ${f.read_last}`;
  box.innerHTML = `<p class="small">${chip('lens', av)} District: ${esc(lz.district || 'none')} <span class="mute">(${esc(lz.district_from)})</span>${lz.basin && lz.basin.label ? `. Basin: ${esc(lz.basin.label)}` : ''}.</p>`
    + lz.parts.map(p => `<div class="lens-part"><h3>${esc(p.title)}</h3><p class="small mute">${esc(p.about)}</p><ul class="lens">${p.facts.map(f => `<li class="${f.text ? '' : 'silent'}"><span class="small mute">${esc(f.reach)}${when(f) ? ' · ' + esc(when(f)) : ''}</span><br>${f.text ? esc(f.text) : 'Nothing on record — ' + esc(f.silence)}</li>`).join('')}</ul></div>`).join('')
    + `<p class="small"><b>The lens is ${esc(lz.is_not)}.</b></p>`;
}

const RENDER = {
  overview(t) {
    const a = t.acreage, r = t.requirement;
    return `<h2>Location</h2><dl class="kv"><dt>County</dt><dd>${esc(t.location.county)} (${esc(t.location.county_fips)})</dd>
      <dt>Survey unit</dt><dd>${t.location.survey_unit.section ? `Abstract ${esc(t.location.survey_unit.abstract)}, Block ${esc(t.location.survey_unit.block)}, Section ${esc(t.location.survey_unit.section)}` : '<span class="mute">not established: no research dossier ties the accounts to a survey section</span>'}</dd>
      <dt>Point</dt><dd>${t.location.centroid ? esc(t.location.centroid.join(', ')) : 'not held'} <span class="mute small">${esc(t.location.centroid_basis)}</span></dd>
      <dt>Outline</dt><dd>${(t.location.outline.outlines || []).length ? t.location.outline.outlines.map(p => `${esc(plural(p.accounts.length, 'account'))} on one polygon, ${num(p.drawn_acres)} ac drawn ${basis('measured')} <span class="mute small">${esc(p.source)}${p.fetched ? ', fetched ' + esc(p.fetched) : ''}${p.synthetic ? ' — a synthetic test outline' : ''}</span>`).join('<br>') : `${chip('outline', t.location.outline.availability)} <span class="mute small">${esc(t.location.outline.availability.reason)}</span>`}</dd></dl>
      <h2>Acreage</h2><table><tr><th>Measure</th><th class="n">Acres</th><th>Basis</th></tr>
      <tr><td>Mapped outline</td><td class="n">${num(a.mapped_acres)}</td><td>${basis('measured')}</td></tr>
      <tr><td>Appraisal roll (accounts summed)</td><td class="n">${num(a.appraisal_acres)}</td><td>${basis('reported')}</td></tr>
      <tr><td>Difference</td><td class="n">${num(a.discrepancy_acres)} (${num(a.discrepancy_pct)}%)</td><td>${basis('measured')}</td></tr>
      <tr><td class="mute">If each account's drawn acres were added</td><td class="n mute">${num(a.drawn_acres_if_each_account_were_counted)}</td><td class="mute small">not used: one shared outline</td></tr></table>
      ${r ? `<p>Requirement of ${esc(r.requirement_acres)} acres: <span class="verdict ${esc(r.status)}">${esc(r.status.replace('_', ' '))}</span>. ${esc(r.reason.charAt(0).toUpperCase() + r.reason.slice(1))}.</p>` : '<p class="mute">Enter a minimum or maximum acreage above to test a requirement.</p>'}
      <h2>At a glance</h2><dl class="kv"><dt>Groundwater district</dt><dd>${esc(t.water.district || 'not read')}</dd>
      <dt>Major aquifer</dt><dd>${esc(t.water.aquifer || 'not read')}</dd><dt>Readiness Water score</dt><dd>${t.water.readiness_water_score ?? 'not scored'}</dd>
      <dt>Wells on the tract</dt><dd>${esc(t.minerals.wells_on_tract)} (laterals under it: ${esc(t.minerals.laterals_under)})</dd>
      <dt>Recorded instruments</dt><dd>${esc(t.title.instruments)} from ${esc(t.title.index_entries)} index entries; located then ${esc(t.title.located_then)}, now ${esc(t.title.located_now)}</dd>
      <dt>Confidence</dt><dd>${esc(t.confidence)}</dd></dl>
      <h2>Major risks</h2>${list(t.risks)}<h2>Missing information</h2>${list(t.missing)}<h2>Next actions</h2>${list(t.next_actions)}
      <p class="mute small">${esc(t.disclaimer)}</p>`;
  },
  surface(t) {
    const lay = (t.overlays || {}).layers || {};
    const rows = Object.entries(lay).map(([k, v]) => `<tr><td>${esc(v.what)}</td><td>${v.inside ? esc(v.names.join(' / ') || 'inside') : '<span class="mute">none at the point</span>'}</td></tr>`).join('');
    const groups = (t.acreage.outlines || []).map(g => `<li>${esc(plural(g.accounts.length, 'account'))} on one outline of ${num(g.acres)} ac (${esc(g.grouped_by)}; ${esc(g.basis)})</li>`).join('');
    return `<h2>Acreage reconciliation</h2><ul>${groups}</ul>${list(t.acreage.flags)}
      <h2>Overlays at the tract</h2><p class="small mute">Read at the ${esc(t.constraints_read_at || 'point')}: a line crossing the parcel is not seen.</p>
      <div class="tbl"><table><tr><th>Layer</th><th>At the point</th></tr>${rows}</table></div><h2>Not read here</h2>${list(t.not_read_here)}`;
  },
  water(t) {
    const w = t.readiness_water || {}, d = t.demand;
    const lines = k => (w[k] || []).map(x => `<li>${esc(x)}</li>`).join('');
    const dem = d ? `<h2>Demand</h2><table><tr><th></th><th class="n">gpm</th><th class="n">gpd</th><th class="n">bbl/day</th><th class="n">acre-ft/yr</th></tr>
      ${['average', 'peak'].map(k => `<tr><td>${k}</td><td class="n">${num(d[k].gpm)}</td><td class="n">${num(d[k].gpd, 0)}</td><td class="n">${num(d[k].bbl_per_day, 0)}</td><td class="n">${num(d[k].afy)}</td></tr>`).join('')}</table>
      ${d.period ? `<p>Over ${esc(d.period.days)} days: ${num(d.period.gallons, 0)} gallons, ${num(d.period.acre_feet)} acre-feet.</p>` : ''}
      ${d.wells_at_yield ? `<p>At ${esc(d.wells_at_yield.yield_gpm)} gpm a well: ${esc(plural(d.wells_at_yield.wells, 'well'))} ${basis('estimated')} <span class="small mute">${esc(d.wells_at_yield.note)}</span></p>` : ''}`
      : '<p class="mute">Enter a demand above to size it in every unit.</p>';
    return `<h2>Readiness Water component</h2>${w.stamps ? `<p>${esc(w.what)}. Score ${esc(w.score)}.</p>
      <h3>Facts</h3><ul>${lines('facts')}</ul><h3>Estimates</h3><ul>${lines('estimates')}</ul>
      <h3>To confirm</h3><ul>${lines('confirm')}</ul><h3>Penalties</h3><ul>${lines('penalties') || '<li class="mute">none</li>'}</ul>` : unavailable(w.availability)}
      ${dem}<h2>Oilfield water intelligence</h2><div id="pw-lens">${t.oilfield_water.route
        ? '<p class="mute">Reading the oilfield lens at the tract\'s point (about twenty seconds the first time)…</p>'
        : unavailable(t.oilfield_water.availability)}</div><p><b>${esc(t.never)}</b></p>
      <h2>Supply to investigate near this property</h2><form id="pw-near" class="row"><label>Within <input name="within_mi" type="number" min="1" max="25" step="1" value="10"> miles</label>
      <label>Aquifer <input name="aquifer" placeholder="any" size="12"></label><button type="submit">Find tracts to investigate</button></form>
      <div id="pw-near-out"><p class="small mute">The tracts around this property to investigate for the demand above: the evidence at each and the questions to ask. Never a supply finding.</p></div>`;
  },
  minerals(t) {
    if (t.availability) return unavailable(t.availability);
    const wl = (t.wells.wells || []).map(w => `<tr><td class="mono">${esc(w.api10)}</td><td>${esc((w.placement || {}).say || (w.on_tract ? 'on the tract' : 'a lateral under'))}</td><td>${w.horizontal ? 'yes' : 'no'}</td><td class="n">${esc(w.total_depth_ft ?? '')}</td><td>${esc((w.surface_survey || {}).section || '')}</td><td>${esc(w.completed || '')}</td></tr>`).join('');
    const lanes = Object.entries(t.lease_lanes).map(([k, v]) => `<li>${esc(k)}: ${esc(v)}</li>`).join('');
    return `<h2>Railroad Commission wells</h2><p class="small mute">${t.wells.retrieved ? 'Retrieved ' + esc(t.wells.retrieved) : 'Read within ' + num((t.wells.radius_m || 0) / 1609.344, 0) + ' mile of the point, from the county\'s well store'}. Operator, lease and well names are not shown.</p>
      <div class="tbl"><table><tr><th>API</th><th>Where (Commission map; permit)</th><th>Horizontal</th><th class="n">TD ft</th><th>Permit surface section</th><th>Completed</th></tr>${wl}</table></div>
      <h2>Renovo</h2>${renovoTracts(t.renovo)}<h2>Instruments by kind</h2><ul>${lanes}</ul>
      <p><b>Mineral ownership:</b> ${esc(t.mineral_ownership)}.</p><p class="mute">${esc(t.note)}</p>`;
  },
  ownership(t) {
    return `<h2>Surface accounts on the roll</h2><table><tr><th>Account</th><th class="n">Legal acres</th><th class="n">Market value</th><th>Owner</th></tr>
      ${t.surface_accounts.map(a => `<tr><td class="mono">${esc(a.account)}</td><td class="n">${num(a.legal_acres, 2)}</td><td class="n">${a.market_value == null ? '' : '$' + num(a.market_value, 0)}</td><td class="mute">${esc(a.owner)}</td></tr>`).join('')}</table>
      <p class="small mute">${esc(t.appraisal_source)}</p><p><b>Mineral ownership:</b> ${esc(t.mineral_ownership)}.</p><p class="mute">${esc(t.note)}</p>`;
  },
  title(t) {
    if (t.availability) return unavailable(t.availability);
    if (t.source === 'links') return linkedTitle(t);
    const lr = (t.lease_release || []).map(x => `<div class="timeline"><div>${esc(x.lease.filed)} · <b>${esc(x.lease.type)}</b> ${esc(x.lease.ref)} (${esc(x.series_of_the_cited_volume)} records)</div>
      <div class="link">↑ cited by</div><div>${esc(x.release.filed)} · <b>${esc(x.release.type)}</b> ${esc(x.release.ref)}</div>
      <div class="small mute">${esc(x.note)} ${basis(x.basis)}</div>
      <div class="small"><a href="/#/records/archive/${encodeURIComponent(WS.county)}/doc/${encodeURIComponent(x.lease.doc_id)}">Open the lease</a> ·
      <a href="/#/records/archive/${encodeURIComponent(WS.county)}/doc/${encodeURIComponent(x.release.doc_id)}">Open the release</a> <span class="mute">(in the portal's records desk, where your plan allows)</span></div></div>`).join('');
    const inst = t.instruments.map(i => `<tr><td>${esc(i.filed || '')}</td><td>${esc(i.type || '')}</td><td>${esc(i.lane || '')}</td><td class="mono">${esc(i.ref)}</td><td>${esc(i.part_of_section || '')}</td><td>${esc(i.located || '')}</td><td>${i.read ? 'read' : ''}${i.machine_checked ? ' · machine-checked' : ''}</td></tr>`).join('');
    const cm = Object.entries(t.citations_made || {}).map(([k, v]) => `${esc(v)} ${esc(k.replace(/_/g, ' '))}`).join(', ');
    return `<h2>Instruments</h2><p>${esc(t.instruments.length)} instruments from ${esc(t.index_entries)} index entries. As of ${esc(t.register_as_of)}: ${esc(t.then.located)} located and read,
      ${esc(t.then.machine_checked)} machine-checked (not human review). As of ${esc(t.reconcile_as_of)}: ${esc(t.now.located)} located; not located: ${esc(t.now.not_located.join(', ') || 'none')}.</p>
      <h2>Relationships</h2>${lr || '<p class="mute">No release is linked to a lease here.</p>'}
      <h2>Citations the read instruments make</h2><p>${cm}.</p>
      <h2>Index coverage limits</h2>${list((t.search_limits || []).map(s => `${s.years}: ${s.detail}`))}
      <h2>All instruments</h2><p class="small mute">Parties are withheld.</p><div class="tbl"><table><tr><th>Filed</th><th>Type</th><th>Kind</th><th>Reference</th><th>Part</th><th>Located</th><th>Read</th></tr>${inst}</table></div>
      <p class="small mute">${esc(t.not_a_title_opinion)}</p>`;
  },
  infrastructure(t) {
    if (!t.nearest) return unavailable(t.availability);
    const dist = n => n.distance_mi === null || n.distance_mi === undefined ? `none within ${esc(n.within_mi)} mi` : `${num(n.distance_mi, 2)} mi`;
    return `<h2>Nearest</h2><p class="small mute">${esc(sentence(t.note))}.</p>
      <div class="tbl"><table id="pw-infra"><tr><th>Kind</th><th>Name</th><th class="n">Distance</th><th>Layer retrieved</th></tr>${t.nearest.map(n => `<tr><td>${esc(n.what)}</td><td>${esc(n.name || '')}</td><td class="n">${dist(n)}</td><td>${esc(n.retrieved || 'unknown')}</td></tr>`).join('')}</table></div>
      <h2>Within a radius</h2><ul>${t.within.map(w => `<li>${esc(plural(w.count, w.what.replace(/s$/, ''), w.what))} within ${esc(w.radius_mi)} miles${w.mw_ac ? ` (${num(w.mw_ac, 1)} MW AC)` : ''}${w.high_hazard ? `, ${esc(w.high_hazard)} of high hazard` : ''} <span class="small mute">retrieved ${esc(w.retrieved || 'unknown')}</span></li>`).join('')}</ul>
      <h2>Service territories at the point</h2><ul>${t.territories.map(x => `<li>${esc(sentence(x.what))}: ${esc(x.names.join(', ') || 'none')}</li>`).join('')}</ul>
      <p>${chip('infrastructure', t.availability)}</p><p class="small mute">Not held: ${esc(t.not_held)}.</p>`;
  },
  assembly: t => unavailable(t.availability) + `<p class="mute">${esc(t.note)}</p>`,
  financial(t) {
    return `<h2>Reported</h2><p>Roll market value, all accounts: ${t.reported.roll_market_value_total == null ? 'not held' : '$' + num(t.reported.roll_market_value_total, 0)} <span class="small mute">${esc(t.reported.basis)}</span></p>
      <h2>Assumptions you supply</h2>${list(t.assumptions_needed)}<p class="mute">${esc(t.note)}</p>
      <h2>Scenarios</h2><p class="small mute">Low, base and high: enter what you know in any of them. Each figure is worked from your inputs and the tract's acreage by each measure; the formulas are listed under the results and in the report.</p>
      <div id="pw-feas"><p class="mute">Reading…</p></div>`;
  },
  risks(t) {
    const cw = WS.identity.crosswalk;
    const rows = cw.matches.filter(m => m.needs_review || m.verification === 'confirmed' || m.verification === 'rejected').map(m => `<tr>
      <td>${esc(m.identifier.kind)}</td><td class="mono">${esc(m.identifier.value)}</td><td>${esc(m.method)}</td><td>${esc(m.confidence)}</td>
      <td>${esc((m.conflicts || []).join('; '))}</td><td>${m.needs_review ? `<button class="sm" data-m="${esc(m.id)}" data-d="confirm">Confirm</button> <button class="sm" data-m="${esc(m.id)}" data-d="reject">Reject</button>` : esc(m.verification)}</td></tr>`).join('');
    return `<h2>Risks</h2><ul>${t.risks.map(r => `<li>${esc(r.risk)} ${basis(r.basis)}</li>`).join('')}</ul>
      <h2>Identity matches for review</h2><p class="small mute">An uncertain match is never merged on its own. Geographic overlap is evidence, not proof.</p>
      <div class="tbl"><table><tr><th>Kind</th><th>Value</th><th>Method</th><th>Confidence</th><th>Conflicts</th><th></th></tr>${rows}</table></div>
      <h2>Due diligence checklist</h2><p class="small mute">Track an item to follow it from open to verified. Nothing is sent from here; an item is verified only with the source of its answer.</p>
      <div class="tbl"><table id="pw-checks"><tr><th>Item</th><th>Why</th><th>State</th></tr>${WS.checklist.map((c, i) => `<tr><td>${esc(c.item)}</td><td class="small mute">${esc(c.why)}</td><td data-i="${i}"><span class="mute small">reading…</span></td></tr>`).join('')}</table></div>`;
  },
  activity(t) {
    return `<h2>Records and their dates</h2><dl class="kv">${Object.entries(t.snapshot).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v || 'unknown')}</dd>`).join('')}
      <dt>Built</dt><dd>${esc(t.built)}</dd></dl><p class="mute">Monitoring reports only changes observed in a later read of these records.</p>
      <h2>Saved in this workspace</h2><div id="pw-watch"><p class="mute">Reading…</p></div>`;
  },
  reports() {
    const q = qs(PARAMS), u = encodeURIComponent(WS.uid);
    return `<h2>Exports</h2><ul>${[['report.html', 'Printable report (HTML)'], ['report.pdf', 'Report (PDF)'], ['report.md', 'Report (Markdown)'], ['workbook.xlsx', 'Workbook (Excel: summary, instruments, wells, checklist)'], ['instruments.csv', 'Instruments (CSV, no parties)'], ['places.geojson', 'Places (GeoJSON)'], ['places.kml', 'Places (KML)']]
      .map(([f, l]) => `<li><a href="${API}/property/${u}/${f}?${q}" target="_blank" rel="noopener">${esc(l)}</a></li>`).join('')}</ul>`;
  },
};

function linkedTitle(t) {
  const tot = {};
  Object.values(t.counts || {}).forEach(c => Object.entries(c).forEach(([k, v]) => { tot[k] = (tot[k] || 0) + v; }));
  const lr = (t.lease_release || []).map(x => `<div class="timeline"><div>${esc(x.lease.filed)} · <b>${esc(x.lease.type)}</b> ${esc(x.lease.ref)}</div>
    <div class="link">↑ cited by</div><div>${esc(x.release.filed)} · <b>${esc(x.release.type)}</b> ${esc(x.release.ref)}</div>
    <div class="small mute">${esc(x.note)} ${basis(x.basis)}</div></div>`).join('');
  const rows = (t.documents || []).map(d => `<tr><td>${esc(d.filed || '')}</td><td>${esc(d.type || '')}</td><td class="mono">${esc(d.ref)}</td><td>${esc(d.link)}</td>
    <td><a href="/#/records/archive/${encodeURIComponent(WS.county)}/doc/${encodeURIComponent(d.doc_id)}">open</a></td></tr>`).join('');
  return `<h2>No research dossier</h2><p>The archive's links (as of ${esc(t.links_as_of || 'unknown')}) tie ${esc(plural((t.documents || []).length, 'document'))} to the accounts:
    ${esc(tot.corroborated || 0)} corroborated and ${esc(tot.candidate || 0)} candidate. Not used: ${esc(tot.same_survey_only || 0)} on the survey alone, ${esc(tot.names_only || 0)} on names alone, ${esc(tot.conflict || 0)} in conflict.</p>
    <p class="small mute">${esc((t.note || '').charAt(0).toUpperCase() + (t.note || '').slice(1))}. A dossier would add a register, located instruments, citations followed and a review.</p>
    <h2>Relationships</h2>${lr || '<p class="mute">No release among these documents cites a lease among them.</p>'}
    <h2>Documents</h2><p class="small mute">Parties are withheld. Documents open in the portal's records desk.</p>
    <div class="tbl"><table><tr><th>Filed</th><th>Type</th><th>Reference</th><th>Link</th><th></th></tr>${rows}</table></div>
    <p class="small mute">${esc(t.not_a_title_opinion)}</p>`;
}

async function showPilot() {
  $('#pw-err').textContent = '';
  try {
    const r = await api(`${API}/pilot?county=Martin`);
    $('#pw-results').innerHTML = `<p class="small mute">${esc(r.tracts.length)} Martin County tracts chosen by rule from the records (${esc(r.from)}); ${esc(r.note)}.</p>`
      + `<p><button type="button" class="sm" id="pw-cmp-go" disabled>Compare the ticked tracts</button> <span class="small mute">two to six, side by side; no combined score</span></p><div id="pw-cmp"></div>`
      + r.tracts.map((t, i) => `<div class="pw-hit"><input type="checkbox" class="pw-cmp-pick" value="${esc(t.uid)}" aria-label="compare ${esc(t.uid)}"><span class="mono small">${i + 1}</span><b>${esc(t.uid)}</b>
        <span class="small">${t.categories.map(c => `<span class="chip">${esc(c.replace(/_/g, ' '))}</span>`).join('')}</span>
        <span class="mute small">${num(t.roll_acres, 1)} roll ac · ${num(t.drawn_acres, 1)} drawn · ${esc(t.wells_within_a_mile)} wells within a mile</span>
        <button class="sm pri" data-uid="${esc(t.uid)}">Open</button></div>`).join('');
    $('#pw-results').querySelectorAll('button[data-uid]').forEach(b => b.onclick = () => open(b.dataset.uid, {}));
    const picks = () => [...$('#pw-results').querySelectorAll('.pw-cmp-pick:checked')].map(x => x.value);
    $('#pw-results').querySelectorAll('.pw-cmp-pick').forEach(x => x.onchange = () => {
      const n = picks().length; $('#pw-cmp-go').disabled = n < 2 || n > 6; });
    $('#pw-cmp-go').onclick = () => showCompare(picks());
  } catch (err) { if (err.message !== 'sign in') $('#pw-err').textContent = err.message; }
}
$('#pw-pilot').addEventListener('click', showPilot);

// Properties side by side, each from its own workspace; a column opens its property.
async function showCompare(uids) {
  const box = $('#pw-cmp'); box.innerHTML = '<p class="mute">Reading each property (the first read of a tract takes a few seconds)…</p>';
  let r; try { r = await api(`${API}/compare?${uids.map(u => 'uid=' + encodeURIComponent(u)).join('&')}`); }
  catch (err) { box.innerHTML = `<p class="mute">${esc(err.message)}</p>`; return; }
  const cell = v => typeof v === 'number' ? `<td class="n">${esc(Number.isInteger(v) ? v : num(v, 1))}</td>` : `<td>${esc(v)}</td>`;
  box.innerHTML = `<div class="tbl"><table id="pw-cmp-table"><tr><th></th>${r.columns.map(c => `<th><a href="?${qs({uid: c.uid})}">${esc(c.title)}</a></th>`).join('')}</tr>
    ${r.rows.map(x => `<tr><td><b>${esc(x.label)}</b>${x.basis ? ` <span class="small mute">(${esc(x.basis)})</span>` : ''}</td>${x.values.map(cell).join('')}</tr>`).join('')}</table></div>
    <p class="small mute">${esc(r.note.charAt(0).toUpperCase() + r.note.slice(1))}.</p>`;
}

// the coverage explorer: what this machine holds per county, kind by kind, said in words rather than statuses
const COV_WORD = {available: 'held', incomplete: 'part held', restricted: 'team only', unavailable: 'not here',
  not_configured: 'not connected'};
const covChip = s => `<span class="chip ${esc(s)}">${esc(COV_WORD[s] || s)}</span>`;
const sentence = t => { t = String(t || ''); return t.charAt(0).toUpperCase() + t.slice(1); };
let COV = null;
async function showCoverage() {
  $('#pw-err').textContent = '';
  try {
    COV = COV || await api(`${API}/coverage/statewide`);
    const kinds = COV.categories;
    const order = Object.keys(COV_WORD);                // held, part held, team only, not here, not connected
    const tot = kinds.map(k => `<li><b>${esc(sentence(k))}</b>: ${Object.entries(COV.totals[k]).sort(([a], [b]) => order.indexOf(a) - order.indexOf(b)).map(([s, n]) => `${esc(plural(n, 'county', 'counties'))} ${esc(COV_WORD[s] || s)}`).join(', ')}</li>`).join('');
    $('#pw-results').innerHTML = `<h2>Coverage by county</h2><p class="small mute">What this machine holds for each of the ${esc(COV.counties.length)} Texas counties, kind by kind. ${esc(sentence(COV.note))}.</p>
      <ul class="small">${tot}</ul>
      <label class="small">Find a county <input id="pw-cov-q" size="14" placeholder="Martin"></label>
      <div class="tbl"><table id="pw-cov"><tr><th>County</th>${kinds.map(k => `<th>${esc(sentence(k))}</th>`).join('')}</tr>
      ${COV.counties.map(c => `<tr data-c="${esc(c.county.toLowerCase())}"><td><button class="sm" data-county="${esc(c.county)}">${esc(c.county)}</button></td>${kinds.map(k => `<td>${covChip(c.status[k])}</td>`).join('')}</tr>`).join('')}
      </table></div><div id="pw-cov-one"></div>`;
    $('#pw-cov-q').oninput = e => { const q = e.target.value.trim().toLowerCase(); $('#pw-cov').querySelectorAll('tr[data-c]').forEach(r => { r.hidden = !!q && !r.dataset.c.includes(q); }); };
    $('#pw-cov').querySelectorAll('button[data-county]').forEach(b => b.onclick = () => showCounty(b.dataset.county));
  } catch (err) { if (err.message !== 'sign in') $('#pw-err').textContent = err.message; }
}
async function showCounty(name) {
  try {
    const c = await api(`${API}/coverage?county=${encodeURIComponent(name)}`);
    $('#pw-cov-one').innerHTML = `<h2>${esc(c.county)} County <span class="mute small">FIPS ${esc(c.fips)}</span></h2>`
      + Object.entries(c.families).map(([k, f]) => `<h3>${esc(sentence(k))} ${covChip(f.status)}</h3><ul>${(f.parts || []).map(p => `<li>${covChip(p.status)} <b>${esc(p.name)}</b>: ${esc(p.detail)}${p.as_of ? ` <span class="mute small">(as of ${esc(p.as_of)})</span>` : ''}</li>`).join('')}</ul>`).join('')
      + `<p class="small mute">${esc(sentence(c.note))}.</p>`;
    $('#pw-cov-one').scrollIntoView({block: 'start'});
  } catch (err) { $('#pw-err').textContent = err.message; }
}
$('#pw-cov-open').addEventListener('click', showCoverage);

const hits = (rows, line) => rows.map((t, i) => `<div class="pw-hit"><span class="mono small">${i + 1}</span><div style="flex:1;min-width:0"><b>${esc(t.uid)}</b>
  ${line(t)}</div><button class="sm pri" data-uid="${esc(t.uid)}">Open</button></div>`).join('');
function bindOpen() { $('#pw-results').querySelectorAll('button[data-uid]').forEach(b => b.onclick = () => open(b.dataset.uid, {})); }
// Keeping a search: the form under a search's results sends the parameters the search ran with.
const SS_KIND = {project: 'land for a project', water: 'water evidence', near: 'supply near a place'};
const ssWhen = t => t ? new Date(t * 1000).toISOString().slice(0, 16).replace('T', ' ') + ' UTC' : 'never';
const saveSearch = (kind, params, name) => `<form class="row pw-ss-save" data-kind="${esc(kind)}" data-params="${esc(JSON.stringify(params))}">
  <label class="grow">Keep this search as <input name="name" value="${esc(name)}" maxlength="120"></label>
  <button type="submit" class="sm">Save search</button></form>`;
function bindSave(box) {
  box.querySelectorAll('form.pw-ss-save').forEach(f => f.onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await api(`${API}/searches`, {method: 'POST', body: {kind: f.dataset.kind, name: new FormData(f).get('name'), params: JSON.parse(f.dataset.params)}});
      f.innerHTML = `<p class="small">Saved: <b>${esc(r.name)}</b>, ${esc(plural(r.matched, 'tract'))} matching now. Check it again from <b>Saved searches</b>.</p>`;
    } catch (err) { toast(err.message); }
  });
}
async function showSearches() {
  $('#pw-err').textContent = '';
  const box = $('#pw-results');
  box.innerHTML = '<p class="mute">Reading the saved searches…</p>';
  let r; try { r = await api(`${API}/searches`); } catch (err) { box.innerHTML = ''; if (err.message !== 'sign in') $('#pw-err').textContent = err.message; return; }
  const params = p => Object.entries(p).map(([k, v]) => `${k} ${v}`).join(' · ');
  box.innerHTML = '<h2>Saved searches</h2>' + (r.searches.length ? `<div class="tbl"><table id="pw-ss-table"><tr><th>Name</th><th>Search</th><th class="n">Matching</th><th>Acknowledged</th><th></th></tr>
    ${r.searches.map(s => `<tr><td>${esc(s.name)}</td><td class="small">${esc(SS_KIND[s.kind] || s.kind)}: ${esc(params(s.params))}</td><td class="n">${esc(s.matched)}</td><td class="small">${esc(ssWhen(s.checked_at))}</td>
      <td><button class="sm" data-ss-check="${s.id}">Check again</button> <button class="sm" data-ss-ack="${s.id}">Acknowledge</button> <button class="sm" data-ss-del="${s.id}">Remove</button></td></tr>
      <tr id="pw-ss-out-${s.id}" hidden><td colspan="5"></td></tr>`).join('')}</table></div>
    <p class="small mute">A check runs the search again over the records held here and lists the tracts that entered or left its matches since it was acknowledged. Nothing is sent.</p>`
    : '<p class="mute">No saved search yet: run a search, then keep it from under its results.</p>');
  box.querySelectorAll('button[data-ss-check]').forEach(b => b.onclick = async () => {
    const out = $(`#pw-ss-out-${b.dataset.ssCheck}`), cell = out.firstElementChild;
    out.hidden = false; cell.innerHTML = '<p class="mute small">Running it again…</p>';
    try {
      const c = await api(`${API}/searches/${b.dataset.ssCheck}/changes`);
      cell.innerHTML = `<p class="small">Since ${esc(ssWhen(c.since))}: ${esc(plural(c.entered.length, 'tract'))} entered, ${esc(plural(c.left.length, 'tract'))} left, ${esc(c.kept)} kept. <span class="mute">${esc(c.note.charAt(0).toUpperCase() + c.note.slice(1))}.</span></p>`
        + (c.entered.length ? `<p class="small"><b>Entered:</b> ${c.entered.map(u => `<button class="sm" data-uid="${esc(u)}">${esc(u)}</button>`).join(' ')}</p>` : '')
        + (c.left.length ? `<p class="small"><b>Left:</b> <span class="mono">${c.left.map(esc).join(', ')}</span></p>` : '');
      bindOpen();
    } catch (err) { cell.innerHTML = `<p class="small bad">${esc(err.message)}</p>`; }
  });
  box.querySelectorAll('button[data-ss-ack]').forEach(b => b.onclick = async () => {
    try { const a = await api(`${API}/searches/${b.dataset.ssAck}/snapshot`, {method: 'POST'}); toast(`Acknowledged: ${plural(a.matched, 'tract')} matching`); showSearches(); }
    catch (err) { toast(err.message); }
  });
  box.querySelectorAll('button[data-ss-del]').forEach(b => b.onclick = async () => {
    try { await api(`${API}/searches/${b.dataset.ssDel}`, {method: 'DELETE'}); toast('Search removed'); showSearches(); }
    catch (err) { toast(err.message); }
  });
}
$('#pw-ss-open').addEventListener('click', showSearches);
// the saved properties of the workspace, by stage: the pipeline at a glance
async function showSaved() {
  $('#pw-err').textContent = '';
  const box = $('#pw-results');
  box.innerHTML = '<p class="mute">Reading the saved properties…</p>';
  let r; try { r = await api(`${API}/saved`); } catch (err) { box.innerHTML = ''; if (err.message !== 'sign in') $('#pw-err').textContent = err.message; return; }
  const rows = r.saved || [], at = st => rows.filter(x => x.stage === st.id);
  box.innerHTML = '<h2>Saved properties, by stage</h2>' + (rows.length ? (r.stages || []).filter(st => at(st).length).map(st => `<h3>${esc(st.label)} (${at(st).length})</h3>`
    + at(st).map(x => `<div class="pw-hit"><div style="flex:1;min-width:0"><b class="mono">${esc(x.uid)}</b>
      <span class="mute small">${esc(x.county)} County · saved ${esc(ssWhen(x.at))} · ${esc(st.label)} since ${esc(ssWhen(x.stage_at))}${x.stage_reason ? ' · ' + esc(x.stage_reason) : ''}</span></div>
      <button class="sm pri" data-uid="${esc(x.uid)}">Open</button></div>`).join('')).join('')
    : '<p class="mute">Nothing saved here yet: open a property and save it to a project.</p>');
  bindOpen();
}
$('#pw-sp-open').addEventListener('click', showSaved);
// notices: made only from a change two reads observed, kept in the workspace's outbox; nothing is sent from here
async function showNotices(done) {
  $('#pw-err').textContent = '';
  const box = $('#pw-results');
  box.innerHTML = '<p class="mute">Reading the notices…</p>';
  let r; try { r = await api(`${API}/notices`); } catch (err) { box.innerHTML = ''; if (err.message !== 'sign in') $('#pw-err').textContent = err.message; return; }
  box.innerHTML = `<h2>Notices</h2><p class="small">Provider: <b>${esc(r.provider)}</b>; ${esc(plural(r.unread, 'notice'))} unread. A notice is made only when a check observes a change in a saved property's records or in the tracts a kept search matches, and each change once.</p>
    <p><button type="button" class="sm" id="pw-nt-sweep">Check the saved items now</button></p><div id="pw-nt-out">${done || ''}</div>`
    + (r.notices.length ? `<ul class="pw-notices">${r.notices.map(n => `<li${n.read_at ? ' class="mute"' : ''}><span class="small mute">${esc(ssWhen(n.at))}</span> ${esc(n.summary)}
      <span class="small mute">(${esc(n.status)})</span>${n.uid ? ` <button class="sm" data-uid="${esc(n.uid)}">Open</button>` : ''}${n.read_at ? '' : ` <button class="sm" data-nt-read="${n.id}">Mark read</button>`}</li>`).join('')}</ul>`
      : '<p class="mute">No notice yet.</p>');
  bindOpen();
  box.querySelectorAll('button[data-nt-read]').forEach(b => b.onclick = async () => {
    try { await api(`${API}/notices/${b.dataset.ntRead}/read`, {method: 'POST'}); showNotices(); } catch (err) { toast(err.message); }
  });
  $('#pw-nt-sweep').onclick = async () => {
    $('#pw-nt-out').innerHTML = '<p class="mute small">Checking each saved property and kept search…</p>';
    try {
      const s = await api(`${API}/notices/sweep`, {method: 'POST'});
      showNotices(`<p class="small">Checked ${esc(plural(s.checked.saved, 'saved property', 'saved properties'))} and ${esc(plural(s.checked.searches, 'kept search', 'kept searches'))}: ${esc(plural(s.new.length, 'new notice'))}${s.noticed_before ? `, ${esc(s.noticed_before)} noticed before` : ''}. <span class="mute">${esc(s.note.charAt(0).toUpperCase() + s.note.slice(1))}.</span></p>`);
    } catch (err) { $('#pw-nt-out').innerHTML = `<p class="small bad">${esc(err.message)}</p>`; }
  };
}
$('#pw-nt-open').addEventListener('click', () => showNotices());
$('#pw-find').addEventListener('submit', async e => {
  e.preventDefault(); $('#pw-err').textContent = '';
  const q = new FormData(e.target).get('q');
  $('#pw-results').innerHTML = '<p class="mute">Reading the county\'s outlines…</p>';
  try {
    const r = await api(`${API}/projects/search?${qs({q})}`);
    $('#pw-results').innerHTML = `<p class="small">Understood: ${esc(r.understood.join('; '))}. ${esc(r.counts.considered)} outlines considered:
      ${esc(r.counts.met)} meet the requirement by both measures, ${esc(r.counts.unresolved)} are unresolved, ${esc(r.counts.not_met)} do not meet it.</p>
      <p class="small mute">Order: ${esc(r.order)}. ${esc(r.note)}.</p>`
      + hits(r.results, t => `<span class="chip">${esc(t.requirement)}</span><span class="chip">${esc(t.kind)}</span>
        <span class="mute small">${num(t.mapped_acres)} drawn · ${num(t.appraisal_acres)} roll ac${t.water ? ` · Readiness Water ${esc(t.water.readiness_water_score)} (${esc(t.water.district)})` : ''}</span>
        <ul class="pw-why">${t.why.map(w => `<li>${esc(w)}</li>`).join('')}</ul>`)
      + saveSearch('project', {q}, q);
    bindOpen(); bindSave($('#pw-results'));
  } catch (err) { if (err.message !== 'sign in') { $('#pw-results').innerHTML = ''; $('#pw-err').textContent = err.message; } }
});
$('#pw-water').addEventListener('submit', async e => {
  e.preventDefault(); $('#pw-err').textContent = '';
  const f = Object.fromEntries(new FormData(e.target)), county = new FormData($('#pw-form')).get('county') || 'Martin';
  $('#pw-results').innerHTML = '<p class="mute">Reading the facts at each tract\'s point…</p>';
  try {
    const r = await api(`${API}/water/search?${qs({county, aquifer: f.aquifer, rule: f.rule, brackish: f.brackish})}`);
    $('#pw-results').innerHTML = `<p class="small">${esc(r.counts.matched)} of ${esc(r.counts.considered)} ${esc(r.county)} County outlines match. Order: ${esc(r.order)}.</p>
      <p class="small"><b>${esc(r.never)}</b></p>`
      + hits(r.results, t => `<span class="mute small">${num(t.appraisal_acres)} roll ac · ${esc(t.facts.district)}${t.facts.district_rules ? ` (rules: ${esc(t.facts.district_rules.status)}${t.facts.district_rules.as_of ? ', as of ' + esc(t.facts.district_rules.as_of) : ''})` : ''}
        · aquifers ${esc(t.facts.major_aquifers.join(', ') || 'none mapped')}${t.facts.minor_aquifers.length ? ' · minor ' + esc(t.facts.minor_aquifers.join(', ')) : ''}
        · brackish studied: ${esc(t.facts.brackish_studied.join(', ') || 'no')}</span>`)
      + saveSearch('water', {county, aquifer: f.aquifer, rule: f.rule, brackish: f.brackish}, `Water evidence, ${county} County${f.aquifer ? ', ' + f.aquifer : ''}`);
    bindOpen(); bindSave($('#pw-results'));
  } catch (err) { if (err.message !== 'sign in') { $('#pw-results').innerHTML = ''; $('#pw-err').textContent = err.message; } }
});

function bindReviews() {
  $('#pw-panel').querySelectorAll('button[data-m]').forEach(b => b.onclick = async () => {
    try { await api(`${API}/reviews/${encodeURIComponent(b.dataset.m)}`, {method: 'POST', body: {uid: WS.uid, decision: b.dataset.d}}); toast(`Match ${b.dataset.d}ed`); open(WS.uid, PARAMS); }
    catch (err) { toast(err.message); }
  });
}

async function loadProjects() {
  try {
    const r = await api('/api/projects'); const ps = Array.isArray(r) ? r : (r.projects || []);
    $('#pw-project').innerHTML = '<option value="">No project</option>' + ps.map(p => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('');
  } catch (err) { $('#pw-project').innerHTML = '<option value="">No project</option>'; }
}
$('#pw-save').addEventListener('click', async () => {
  const pid = $('#pw-project').value;
  try {
    await api(`${API}/saved`, {method: 'POST', body: {uid: WS.uid, project_id: pid ? Number(pid) : null,
      min_acres: PARAMS.min_acres ? Number(PARAMS.min_acres) : null, max_acres: PARAMS.max_acres ? Number(PARAMS.max_acres) : null,
      demand: PARAMS.demand ? {value: Number(PARAMS.demand), unit: PARAMS.unit || 'gpd', days: PARAMS.days ? Number(PARAMS.days) : null} : null}});
    toast('Saved');
  } catch (err) { toast(err.message); }
});

async function drawMap() {
  const gj = await fetch(`${API}/property/${encodeURIComponent(WS.uid)}/places.geojson?${qs(PARAMS)}`, {credentials: 'same-origin'}).then(r => r.ok ? r.json() : null).catch(() => null);
  if (!window.maplibregl || !gj) return;
  if (MAP) MAP.remove();
  const css = getComputedStyle(document.documentElement), tok = (n, d) => css.getPropertyValue(n).trim() || d;
  const ACC = tok('--acc', '#1f5560'), ON = tok('--nogo', '#b3261e'), OFF = tok('--est', '#8a5a12'), BG = tok('--tint', '#eef2f4');
  const DISP = tok('--conf', '#6b3fa0'), NEAR = tok('--ink2', '#4c5a66');
  MAP = new maplibregl.Map({container: 'pw-map', attributionControl: true, style: {version: 8, sources: {
    base: {type: 'raster', tileSize: 256, maxzoom: 16, tiles: ['https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}'], attribution: 'USGS The National Map (public domain)'},
    places: {type: 'geojson', data: gj}},
    layers: [{id: 'bg', type: 'background', paint: {'background-color': BG}}, {id: 'base', type: 'raster', source: 'base'},
      {id: 'outline-fill', type: 'fill', source: 'places', filter: ['==', ['get', 'kind'], 'parcel outline'], paint: {'fill-color': ACC, 'fill-opacity': 0.08}},
      {id: 'outline-line', type: 'line', source: 'places', filter: ['==', ['get', 'kind'], 'parcel outline'], paint: {'line-color': ACC, 'line-width': 2}},
      {id: 'paths', type: 'line', source: 'places', filter: ['==', ['geometry-type'], 'LineString'], paint: {'line-color': OFF, 'line-width': 2}},
      {id: 'wells', type: 'circle', source: 'places', filter: ['==', ['get', 'kind'], 'well surface'], paint: {'circle-radius': 5, 'circle-color': ['match', ['get', 'placement'], 'on', ON, 'disputed', DISP, 'near', NEAR, OFF], 'circle-stroke-color': '#fff', 'circle-stroke-width': 1}},
      {id: 'centroid', type: 'circle', source: 'places', filter: ['==', ['get', 'kind'], 'property centroid'], paint: {'circle-radius': 8, 'circle-color': ACC, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2}}]}});
  const pts = gj.features.flatMap(f => f.geometry.type === 'Point' ? [f.geometry.coordinates]
    : f.geometry.type === 'Polygon' ? f.geometry.coordinates.flat() : f.geometry.coordinates);
  if (pts.length) { const b = pts.reduce((a, c) => [[Math.min(a[0][0], c[0]), Math.min(a[0][1], c[1])], [Math.max(a[1][0], c[0]), Math.max(a[1][1], c[1])]], [pts[0], pts[0]]);
    MAP.fitBounds(b, {padding: 40, maxZoom: 14, duration: 0}); }
  MAP.on('click', 'wells', e => { const p = e.features[0].properties; new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`API ${esc(p.api)}<br>${esc(p.placement_note || '')}`).addTo(MAP); });
}

const start = new URLSearchParams(location.search);
if (start.get('uid')) { const p = Object.fromEntries(start); delete p.uid; open(start.get('uid'), p); }
