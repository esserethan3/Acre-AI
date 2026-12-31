'use strict';
/* present.js — the developer presentation (the server runs with ACRE_PRESENTATION=developer and /api/me says
   "presentation": "developer"). Fact-only views stand in for the scored ones: no score, rank, readiness,
   verdict, buyer fit or recommendation, and no oil, gas or mineral subject. The server has already taken those
   fields out of every response (present.py); these views are written for what is left, so a card never shows
   an empty score or a dash where one used to be. With the flag off this file changes nothing: every view below
   hands straight back to app.js. The oilfield counterpart ("presentation": "oilfield") shows the same fact-only
   views with the oil and gas subjects kept: the tract page opens on the oilfield lens (supply, demand and
   disposal, each fact with its reach and the date it was read), the records desk keeps its well views, and the lot
   arithmetic written for a lot developer is left out. */
(() => {
  const mode = () => (ME && ME.presentation) || '';
  const on = () => mode() === 'developer' || mode() === 'oilfield';
  const oil = () => mode() === 'oilfield';
  const ORIG = {home: VIEWS.home, search: VIEWS.search, site: VIEWS.site, compare: VIEWS.compare, map: VIEWS.map, project: VIEWS.project, records: VIEWS.records};
  const wrap = (name, fn) => (...a) => { const p = on(); document.body.classList.toggle('present', p); if (p && $('#topQ')) $('#topQ').placeholder = 'Describe the land: e.g. ' + asks()[oil() ? 0 : 1]; return p ? fn(...a) : ORIG[name](...a); };
  const REGION_ASK = 'residential subdivision of 2,500 acres or more in Erath, Comanche, Hamilton, Mills, San Saba, Brown, McCulloch, Mason, Menard, Kimble, Kerr, Kendall, Lampasas, Burnet, Blanco, Bell, Llano and Gillespie counties';
  const EXAMPLES = [REGION_ASK, 'residential subdivision of 2,500 acres or more in Gillespie, Burnet and Bell counties', 'residential subdivision of 3,000 acres or more in Kimble and Lampasas counties'];
  const OIL_EXAMPLES = ['640 acres or more in Reeves, Loving and Ward counties', '1,280 acres or more in Pecos and Reeves counties', '640 acres or more in Midland, Ector and Upton counties'];
  const asks = () => oil() ? OIL_EXAMPLES : EXAMPLES;
  // a layer read with nothing found (NONE) is a fact; a layer never read (null) is not, and says so
  // two of a layer's areas at one point are stamped "Edwards / Trinity", and are shown as both (2026-12-20)
  const bothSaid = v => v == null ? v : String(v).split(' / ').map(x => x.trim()).join(' and ');
  const spelled = x => x.toUpperCase().replace(/[^A-Z0-9]+/g, ' ').trim();
  const both = v => v == null ? v : String(v).split('|').map(x => x.trim())   // two utilities' areas that overlap
    .filter((x, i, all) => all.findIndex(y => spelled(y) === spelled(x)) === i).join(' and ');
  const none = (v, w, unread = 'not read for this tract') => (v == null || String(v).trim() === '') ? unread : v === 'NONE' ? w : v;
  // a distance measured as the crow flies, said so beside the figure (the drive-time pass has not routed these counties)
  const sl = v => v === '—' ? v : v + ' straight-line';
  const juris = o => (o.in_city && o.in_city !== 'NONE') ? `inside the City of ${o.in_city}` : (o.etj_of && o.etj_of !== 'NONE') ? `ETJ of ${o.etj_of}` : 'unincorporated';
  const enc = encodeURIComponent;
  const sitePath = (c, a) => `/api/site/${enc(c)}/${enc(a)}`;
  // the tiers as the presentation names them: a measured fact, an estimate, a question for an authority, a constraint
  const TIER = {fact: 'Verified fact', est: 'Estimate', conf: 'Needs confirmation', pen: 'Constraint noted'};
  const tiers = sec => {
    if (!sec) return '<p class="mute small">Not measured here yet.</p>';
    const items = [...(sec.facts || []).map(t => ['fact', t]), ...(sec.estimates || []).map(t => ['est', t]), ...(sec.confirm || []).map(t => ['conf', t]), ...(sec.penalties || []).map(t => ['pen', t])];
    return items.length ? `<ul class="t">${items.map(([k, t]) => `<li><span class="tier ${k}">${TIER[k]}<span class="sr">: </span></span>${esc(t)}</li>`).join('')}</ul>` : '<p class="mute small">Not measured here yet.</p>';
  };
  const lines = sec => { const e = Object.entries((sec || {}).lines || {}).filter(([, v]) => v); const n = (sec || {}).not_shown || 0;
    const left = n ? `<p class="small mute" style="margin:6px 0 0">${n} ${e.length ? 'more ' : ''}source line${n === 1 ? '' : 's'} ${NOT_SHOWN}</p>` : '';
    return e.length ? `<details class="small" style="margin-top:6px"><summary>Source lines</summary><div class="kv" style="margin-top:6px">${e.map(([k, v]) => `<div>${esc(k.replace(/_/g, ' '))}</div><div data-line="${esc(k)}">${esc(v)}</div>`).join('')}</div>${left}</details>` : left; };
  const CHECK = {documented: 'go', 'needs confirmation': 'inv', missing: 'nogo', 'not applicable': 'stage'};
  const checklistCard = s => {
    const c = s.checklist || [];
    return `<section class="card" id="checkCard" aria-labelledby="checkH"><h2 id="checkH" style="margin:0 0 4px">Evidence checklist</h2>
      <p class="small mute" style="margin:0 0 8px">What is documented, what still needs an answer and from whom, and what is missing. A status, never a grade.</p>
      ${c.length ? `<div class="tbl"><table class="small"><caption class="sr">Evidence checklist for this tract</caption><thead><tr><th>Item</th><th>Status</th><th>What the record shows</th><th>Who answers it</th><th>Next step</th></tr></thead><tbody>${c.map(i => `<tr><td><b>${esc(i.item)}</b></td><td><span class="pill ${CHECK[i.status] || 'stage'}">${esc(i.status)}</span></td><td>${esc(i.evidence)}</td><td>${esc(i.authority)}</td><td>${esc(i.next)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small mute">No checklist for this tract.</p>'}</section>`;
  };
  // the oilfield lens (oilfieldlens.py): supply, demand and disposal, each fact the row's own sentence with its reach and
  // the date its stores were read; an absence is said, and what is not held yet is named. No tier, score or promise.
  const LENS_ROW = {oilfield_supply_wells: 'Oilfield supply wells', brackish_band: 'Brackish band (1,000–9,999 mg/L)', groundwater_district: 'Groundwater district', district_enabling_law: 'District enabling law', district_water_records: 'District permits and use (its own records)',
    frac_activity: 'Frac jobs (FracFocus)', drilling_permits: 'Drilling permits and spuds (RRC)', frac_water_ahead: 'Frac water ahead (RRC permits, FracFocus)', oilfield_demand: 'Oilfield demand (TWDB mining water)', unit_water: 'Water and proppant to develop the unit (USGS)', disposal_wells: 'Disposal wells',
    daily_injection: 'Daily injection (TexNet)', enhanced_recovery: 'Enhanced recovery injection (RRC H-10)', carbon_storage: 'Carbon storage (RRC Class VI)', storage_brine: 'Storage and brine mining wells (RRC)',
    swd_screen: 'Disposal-site screen (RRC Permian)', seismic_response_area: 'Seismic response area (RRC)', seismicity: 'Earthquakes', shaking: 'Shaking (USGS ShakeMap)',
    oil_gas_wellbores: 'Oil and gas wellbores (RRC)', orphan_wells: 'Orphan wells (RRC list)', oilfield_violations: 'Inspection violations at wells (RRC)', h8_spills: 'H-8 loss reports (RRC)', usable_water_bound: 'Usable-water bound (RRC casing)', produced_water_chemistry: 'Produced-water chemistry (USGS)', produced_water_tests: 'Produced water on test (RRC W-10/G-10)',
    produced_water_permits: 'Produced-water discharge applications (TCEQ)', oilfield_water_quality: 'Oilfield water quality', salinity_trend: 'Salinity over time in water wells (TWDB)',
    desal_plant: 'Desalination plant (TWDB)', ul_water: 'University Lands water charges', commercial_waste_sites: 'Commercial waste sites (RRC)'};
  const lensRead = f => !f.read ? 'undated' : f.read === f.read_last ? `read ${f.read}` : `read ${f.read} to ${f.read_last}`;
  const lensCard = s => {
    const z = s.oilfield_lens; if (!z) return '';
    const part = p => `<div class="lens-part"><h3 style="margin:10px 0 2px;font-size:15px">${esc(p.title)} <span class="small mute">— ${esc(p.about)}</span></h3>
      <div class="tbl"><table class="small"><caption class="sr">${esc(p.title)}: facts on record with their reach and dates</caption><thead><tr><th>Row</th><th>Reach</th><th>On record</th><th>Read</th></tr></thead><tbody>
      ${p.facts.map(f => `<tr><td><b>${esc(LENS_ROW[f.row] || f.row.replace(/_/g, ' '))}</b></td><td>${esc(f.reach)}</td><td>${f.text ? esc(f.text) : `<span class="mute">Nothing on record — ${esc(f.silence || '')}</span>`}</td><td class="nowrap">${esc(lensRead(f))}</td></tr>`).join('')}
      </tbody></table></div>${(p.not_held || []).map(n => `<p class="small mute" style="margin:4px 0 0">${esc(n)}</p>`).join('')}</div>`;
    return `<section class="card" id="lensCard" aria-labelledby="lensH"><h2 id="lensH" style="margin:0 0 4px">Oilfield lens</h2>
      <p class="small mute" style="margin:0 0 6px">${esc(z.district ? `Groundwater district: ${z.district} (${z.district_from}).` : z.district_from === 'unknown' ? '' : `No groundwater conservation district (${z.district_from}).`)}${esc(z.basin && z.basin.label ? ` Basin: ${z.basin.label}.` : '')} Each fact is the row's own sentence, with the reach it measures over and when its sources were read. These are ${esc(z.is_not || '')}.</p>
      ${(z.parts || []).map(part).join('')}</section>`;
  };
  const css = document.createElement('style'); css.textContent = `
    .ctyLabel{font:600 12px/1.1 inherit;color:#123848;background:rgba(255,255,255,.82);padding:2px 5px;border-radius:3px;pointer-events:none;white-space:nowrap}
    .present-records{margin-top:18px;border-left:4px solid #2f6f8f}
    .present-records h2{font-size:16px}
    #homeForm{flex-wrap:nowrap} #homeForm .big{flex:1;min-width:0}`; document.head.appendChild(css);
  // County clerk real-property records: what is held today, county by county, and the plan — two blocks, never one claim
  const STAGE_ORDER = ['requested, no reply recorded', 'replied, a question or form open', 'acknowledged', 'quote pending', 'quoted', 'no bulk copy offered', 'ordered', 'purchased'];
  const recCounties = rc => { const e = Object.values(rc || {}); return e.length ? `<div class="tbl"><table class="small"><caption class="sr">Clerk records by county</caption><thead><tr><th>County</th><th>Request stage</th><th>Recorded documents in Acre AI</th></tr></thead><tbody>${e.map(c => `<tr><td>${esc(c.county)}</td><td>${esc(c.request_stage)}</td><td>${c.documents_held ? `<b>held</b> — ${fmt(c.archive.machine_read.pages)} pages machine-read, none checked by a person` : 'none yet'}</td></tr>`).join('')}</tbody></table></div><p class="small mute">Request stages as the request tracker records them${e[0] && e[0].tracker_as_of ? ' (' + esc(e[0].tracker_as_of) + ')' : ''}; a quote is not a purchase, and a purchase is not a record read.</p>` : ''; };
  const RECORDS = (plan, today, rc, note) => `<section class="card present-records" aria-labelledby="recH"><h2 id="recH" style="margin:0 0 6px">County clerk real-property records</h2>
    <div class="up" style="margin-top:6px">Today</div><p>${esc(today || '')}</p>${recCounties(rc)}
    <div class="up" style="margin-top:12px">The plan</div><p class="plan">${esc(plan || '')}</p>${note ? `<p class="small mute">${esc(note)}</p>` : ''}</section>`;

  // the demonstration project: the one named for the region, else one whose name says demonstration
  const projOf = (pl, reg) => { const ps = pl.projects || []; const lab = ((reg && reg.region_label) || 'Central Texas').toLowerCase();
    return ps.find(p => (p.name || '').toLowerCase().includes(lab)) || ps.find(p => /demonstration/i.test(p.name || '')); };

  /* ------------------------------------------------------------ home --- */
  async function homeP() {
    const reg = await api('/api/present/region').catch(() => null);
    const pl = await api('/api/projects').catch(() => ({projects: []}));
    const proj = projOf(pl, reg), ext = ME.user.role === 'external';
    $('#view').innerHTML = `
    <div style="max-width:980px;margin:24px auto 0">
      <div class="up">${esc((reg && reg.region_label) || 'Central Texas')} · ${reg ? reg.region.length : 18} counties · ${oil() ? 'oilfield water' : 'land development'}</div>
      <h1 style="font-size:28px;margin:4px 0 6px">${ext ? 'Your projects' : 'What land are you looking for?'}</h1>
      ${ext ? '' : `<p class="mute">Describe the ground the way you would to an analyst — the use, the acreage, the counties. Acre lists every tract in its index that meets what you state, with the public record behind each fact.${oil() ? ' Each tract\'s page opens on its oilfield lens: the water an oilfield draws near it, the water oilfield work takes, and where produced water goes, each fact with its reach and the date it was read.' : ''}</p>
      <form id="homeForm" class="row" style="margin:14px 0"><input class="big" id="homeQ" placeholder="${esc(asks()[0])}" aria-label="What land are you looking for"><button class="pri" style="padding:14px 22px">Search</button></form>
      <div>${asks().map(e => `<span class="chip" data-q="${esc(e)}">${esc(e)}</span>`).join('')}</div>`}
      <div class="grid g3" style="margin-top:24px">
        <div class="card"><div class="up">The region</div><p class="small">${reg ? `${reg.region.length} counties: ${esc(reg.region.join(', '))}.` : ''}</p><p><a href="#/map">Regional map →</a></p></div>
        <div class="card"><div class="up">Demonstration tracts</div><p class="small">${proj ? `${proj.n_sites ?? (proj.counts ? Object.values(proj.counts).reduce((a, b) => a + b, 0) : '')} tracts of ${fmt((reg && reg.min_acres) || 2500)} acres or more, one in each county that has one, saved in the project <b>${esc(proj.name)}</b>.` : ext ? 'None that you are on.' : 'No demonstration project yet.'}</p>${proj ? `<p><a href="#/project/${proj.id}">Open the project →</a></p>` : ''}</div>
        <div class="card"><div class="up">Coverage</div><p class="small">${fmt(ME.index.parcels)} large tracts in ${ME.index.counties} counties in this index, with the public layers measured against each.</p><p><a href="#/data">Data / Exports →</a></p></div>
      </div>
      ${RECORDS(reg && reg.records_note, reg && reg.records_today, reg && reg.records_counties, reg && reg.records_plan_note)}
    </div>`;
    if (ext) return;
    $('#homeForm').onsubmit = e => { e.preventDefault(); const q = $('#homeQ').value.trim() || asks()[0]; location.hash = '#/search/' + enc(q); };
    document.querySelectorAll('.chip[data-q]').forEach(c => c.onclick = () => location.hash = '#/search/' + enc(c.dataset.q));
  }

  /* ------------------------------------------------------------ search --- */
  const PAGE = 60;
  // the drawn outline where it is larger than the roll's acreage and counts (no more than half again the roll's: a larger one is more often a merged or a neighbour's polygon)
  const outlineAc = r => (r.polygon_acres && r.acres && r.polygon_acres > r.acres * 1.05 && r.polygon_acres <= r.acres * 1.5) ? r.polygon_acres : null;
  const factRow = r => `<tr class="click" data-c="${esc(r.county)}" data-a="${esc(r.apn)}" tabindex="0"><td>${esc(r.county)}</td><td class="mono">${esc(r.apn)}</td><td class="n">${fmt(r.acres, 1)}${outlineAc(r) ? `<div class="small mute">outline ${fmt(outlineAc(r), 1)}</div>` : ''}</td>
    <td class="small">${esc(none(both(r.water_ccn), 'none certificated', '—'))}</td><td class="small">${esc(none(both(r.sewer_ccn), 'none certificated', '—'))}</td><td class="small">${esc(juris(r))}</td>
    <td class="small">${esc(none(r.gcd, 'none', '—'))}</td><td class="n small">${r.sfha_fraction != null ? Math.round(r.sfha_fraction * 100) + '%' : '—'}</td>
    <td class="small">${r.nearest_road ? esc(r.nearest_road) + (r.nearest_road_m != null ? ` · ${fmt(r.nearest_road_m)} m` : '') : '—'}</td><td class="small">${r.town_5k ? esc(r.town_5k) + ' · ' + mi(r.town_5k_m) : '—'}</td></tr>`;
  const factTable = rows => `<div class="tbl"><table><caption class="sr">Tracts that meet the stated requirements, by county then acreage</caption><thead><tr><th>County</th><th>Account</th><th class="n">Acres</th><th>Water CCN</th><th>Sewer CCN</th><th>Jurisdiction</th><th>Groundwater district</th><th class="n">In 1% floodplain</th><th>Nearest mapped road</th><th>Nearest town (5k+)</th></tr></thead><tbody>${rows.map(factRow).join('')}</tbody></table></div>`;
  const bind = el => el.querySelectorAll('tr.click').forEach(tr => { const go = () => { location.hash = `#/site/${enc(tr.dataset.c)}/${enc(tr.dataset.a)}`; }; tr.onclick = go; tr.onkeydown = e => { if (e.key === 'Enter') go(); }; });
  async function searchP(q) {
    if (!q) { location.replace('#/home'); return; }
    if (looksLikePlace(q)) { location.replace('#/locate/' + enc(q)); return; }     // as the ordinary Home: a place is found, not screened for
    NAV++;                                               // as app.js's searchView: the page drawn again takes no answer of the one before
    $('#topQ').value = q;
    const v = $('#view'); v.innerHTML = `<h1>Reading ${fmt(ME.index.parcels)} tracts…</h1><p class="mute">${esc(q)}</p>`;
    if (AREA && AREA.for !== q) AREA = null;               // a map area belongs to the search it came with
    const inside = AREA ? {area: areaOf(AREA)} : {};
    const f = await api('/api/search', {body: {text: q, ...inside}, read: true}); LAST = null;
    const recent = [q, ...store.get('recent', []).filter(x => x !== q)].slice(0, 6); store.set('recent', recent);
    const rows = f.rows || []; const p = f.profile || {}; const un = p.not_shown || {};
    const unread = [...(p.ignored || []), ...(un.ignored ? [`${un.ignored} part${un.ignored === 1 ? '' : 's'} ${NOT_SHOWN}`] : [])];
    let shown = Math.min(PAGE, rows.length);
    v.innerHTML = `
    <div class="row"><h1 style="margin:0">AI Search</h1><span class="mute small">${f.seconds ?? ''}${f.seconds != null ? 's' : ''}</span><span class="right"></span>
      <select id="expFmt" aria-label="Export format"><option value="csv">CSV</option><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="xlsx">Excel</option></select><button id="exp">Export the list</button><a href="#/map" class="chip">Regional map</a></div>
    <p style="margin:8px 0 4px"><b>${esc(q)}</b></p>
    <div>${(p.understood || []).map(u => `<span class="chip static">${esc(u)}</span>`).join('')}${un.understood ? `<span class="chip static">${un.understood} condition${un.understood === 1 ? '' : 's'} ${NOT_SHOWN}</span>` : ''}${(f.defaults || []).map(d => `<span class="chip static">by default: ${esc(d)}</span>`).join('')}${unread.length ? `<span class="chip static bad">not read: ${esc(unread.join(', '))}</span>` : ''}${AREA ? '<button class="chip" id="areaClear">Without the map area ✕</button>' : ''}</div>
    <div class="funnel"><div class="step"><span class="up">Large tracts in the index</span><b>${fmt(f.analysed)}</b></div><div class="step"><span class="up">Meet the stated requirements</span><b>${fmt(f.matched)}</b></div><div class="step"><span class="up">Listed below</span><b>${fmt(rows.length)}</b></div></div>
    <p class="small mute">Listed by county, then by acreage, largest first — an inventory of what meets the stated requirements, not a judgment of it. Acres are the appraisal district's; where the tract's own drawn outline is larger, it is shown beneath, and the tract counts at the larger figure. Every figure is the public record's, with its source on the tract's page; a dash is a layer the index has not measured on that tract, which its page measures live.${f.note ? ' ' + esc(f.note) + '.' : ''}</p>
    <details class="card" id="whereCard" style="margin:10px 0" open><summary><b>Where they are</b> <span class="small mute">— the same tracts, county by county</span></summary><div id="whereOut"><p class="mute small">Counting…</p></div></details>
    <h2>The tracts</h2><div id="factRows">${factTable(rows.slice(0, shown))}</div>
    ${rows.length > shown ? `<p><button id="more">Show ${Math.min(PAGE, rows.length - shown)} more</button> <span class="small mute" id="moreN">${fmt(shown)} of ${fmt(rows.length)} shown</span></p>` : ''}`;
    bind(v);
    if ($('#more')) $('#more').onclick = () => { shown = Math.min(rows.length, shown + PAGE); $('#factRows').innerHTML = factTable(rows.slice(0, shown)); bind($('#factRows')); $('#moreN').textContent = `${fmt(shown)} of ${fmt(rows.length)} shown`; if (shown >= rows.length) $('#more').hidden = true; };
    $('#exp').onclick = () => download('/api/export', {format: $('#expFmt').value, text: q, all: true, ...inside}, 'acre-search');
    if ($('#areaClear')) $('#areaClear').onclick = () => { AREA = null; again(() => searchP(q)); };
    const where = async () => { const card = $('#whereCard'), box = $('#whereOut'), own = turnOf(card); try {
      const w = await api('/api/search/counties', {body: {text: q, ...inside}, read: true}); if (!own()) return; card.ontoggle = null;
      box.innerHTML = `<div class="tbl"><table class="small"><caption class="sr">Tracts meeting the requirements by county</caption><thead><tr><th>County</th><th class="n">Tracts</th><th class="n">Median acres</th><th class="n">Largest</th></tr></thead><tbody>${(w.counties || []).slice().sort((a, b) => a.county.localeCompare(b.county)).map(c => `<tr><td>${esc(c.county)}</td><td class="n">${fmt(c.matched)}</td><td class="n">${fmt(c.acres_median, 1)}</td><td class="n">${fmt(c.acres_max, 1)}</td></tr>`).join('')}</tbody></table></div><p class="small mute">${fmt(w.matched)} tracts in ${w.counties_all} counties.</p>`;
    } catch (e) { if (!own()) return; box.innerHTML = `<p class="small warn">${esc(e.message)}</p>`; card.ontoggle = () => { if (card.open) where(); }; } };          // (opened again, it is asked again)
    await where();
  }

  /* ------------------------------------------------------------ the region map --- */
  async function mapP() {
    const v = $('#view');
    const pl = await api('/api/projects').catch(() => ({projects: []}));
    const reg0 = await api('/api/present/region').catch(() => null);
    const proj = projOf(pl, reg0);
    const r = await api('/api/present/region' + (proj ? `?project=${proj.id}` : ''));
    const feats = r.counties.features; const sites = r.sites || [];
    v.innerHTML = `<div class="row"><h1 style="margin:0">${esc(r.region_label || 'Central Texas')} — ${feats.length} counties</h1><span class="right"></span>${proj ? `<a class="chip" href="#/project/${proj.id}">${esc(proj.name)}</a>` : ''}</div>
      <p class="small mute">County lines: ${esc(r.source)}. ${sites.length ? `Each demonstration tract is placed by its own outline and tested against those lines.` : ''}</p>
      <div id="regionMap" style="height:620px;border:1px solid var(--line);border-radius:6px;margin:10px 0" role="region" aria-label="Map of the ${feats.length} counties with their names and the demonstration tracts; the tables below list the same"></div>
      <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr)">
        <div class="card"><h2 style="margin:0 0 6px">Counties</h2><div class="tbl"><table class="small"><thead><tr><th>County</th><th class="n">${fmt(r.min_acres || 2500)}+ ac tracts</th><th class="n">In the demo</th></tr></thead><tbody>${feats.map(f => `<tr><td>${esc(f.properties.name)}</td><td class="n">${fmt(f.properties.tracts_min)}</td><td class="n">${sites.filter(s => s.county === f.properties.name).length}</td></tr>`).join('')}</tbody></table></div><p class="small mute">Tracts of ${fmt(r.min_acres || 2500)} acres or more in the index, on the appraisal district's legal acreage or the drawn outline, whichever is larger; each tract's page shows both. A 0 in the demo column is a county with no tract in the demonstration.</p></div>
        <div class="card"><h2 style="margin:0 0 6px">County check</h2>${sites.length ? `<div class="tbl"><table class="small"><thead><tr><th>Tract</th><th>District's county</th><th>Boundary holding its point</th><th class="n">From the line</th></tr></thead><tbody>${sites.map(s => `<tr><td><a class="ul" href="#/site/${enc(s.county)}/${enc(s.apn)}">${esc(s.apn)}</a></td><td>${esc(s.county)}</td><td>${s.matches ? '<span class="tier fact">' + esc(s.found_in) + '</span>' : `<span class="tier pen">${esc(s.found_in || 'none')}</span>`}</td><td class="n">${s.edge_m != null ? fmt(s.edge_m / 1609.344, 1) + ' mi' : '—'}</td></tr>`).join('')}</tbody></table></div><p class="small mute">${esc(r.note)}</p>` : '<p class="small mute">No demonstration project yet.</p>'}</div>
      </div>${RECORDS(r.records_note, r.records_today, r.records_counties, r.records_plan_note)}`;
    if (!window.maplibregl) return;
    const m = new maplibregl.Map({container: 'regionMap', style: {version: 8, sources: {base: BASE_SRC}, layers: [{id: 'bg', type: 'background', paint: {'background-color': '#EFF2F0'}}, {id: 'base', type: 'raster', source: 'base', paint: {'raster-opacity': 0.55}}]}, center: [-98.6, 31.0], zoom: 7, attributionControl: true});
    MAP = m;
    m.addControl(new maplibregl.NavigationControl(), 'top-right'); m.addControl(new maplibregl.ScaleControl({unit: 'imperial'}), 'bottom-right');
    m.on('load', () => {
      m.addSource('counties', {type: 'geojson', data: r.counties});
      m.addLayer({id: 'cty-fill', type: 'fill', source: 'counties', paint: {'fill-color': '#2f6f8f', 'fill-opacity': 0.08}});
      m.addLayer({id: 'cty-line', type: 'line', source: 'counties', paint: {'line-color': '#1d4e66', 'line-width': 1.6}});
      feats.forEach(f => { const el = document.createElement('div'); el.className = 'ctyLabel'; el.setAttribute('aria-hidden', 'true'); el.textContent = f.properties.name; new maplibregl.Marker({element: el}).setLngLat([f.properties.label_lon, f.properties.label_lat]).addTo(m); });
      const pts = {type: 'FeatureCollection', features: sites.filter(s => s.lon != null).map(s => ({type: 'Feature', geometry: {type: 'Point', coordinates: [s.lon, s.lat]}, properties: {county: s.county, apn: s.apn, acres: s.acres}}))};
      m.addSource('sites', {type: 'geojson', data: pts});
      m.addLayer({id: 'site-dot', type: 'circle', source: 'sites', paint: {'circle-radius': 6, 'circle-color': '#c4661f', 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.5}});
      m.on('click', 'site-dot', e => { const q = e.features[0].properties; new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>${esc(q.county)} County</b><br>${esc(q.apn)} · ${fmt(+q.acres, 1)} ac<br><a class="ul" href="#/site/${enc(q.county)}/${enc(q.apn)}">Open the tract</a>`).addTo(m); });
      m.on('mouseenter', 'site-dot', () => { m.getCanvas().style.cursor = 'pointer'; }); m.on('mouseleave', 'site-dot', () => { m.getCanvas().style.cursor = ''; });
      const b = new maplibregl.LngLatBounds(); feats.forEach(f => (f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates).forEach(poly => poly[0].forEach(c => b.extend(c)))); m.fitBounds(b, {padding: 24, duration: 0});
    });
  }


  // the tract's county clerk records: where its county stands, and what a recorded document would answer here
  const tractRecords = s => { const r = s.records; if (!r) return '';
    return `<section class="card" id="recCard" aria-labelledby="recCardH"><h2 id="recCardH" style="margin:0 0 6px">County clerk real-property records</h2>
      <p class="small">${esc(r.line || '')}</p>
      <p class="small mute">Official Public Records hold the deeds, easements, plats, restrictions, liens and releases recorded against land. ${r.documents_held ? 'Each instrument linked to a tract carries its page and the basis of the link — a lead for the title company, not a title opinion.' : 'Until this county is acquired and linked, the access, utility, restriction and lien questions on this page stay open for the title company.'}</p>
      <p class="small"><a class="ul" href="#/records/tract/${enc(s.county)}/${enc(s.apn)}/documents">Land records desk →</a></p></section>`; };
  const ac = v => v == null ? '—' : fmt(v, 1);
  // the Census medians as the store holds them: the census tract's where the parcel's tract is in the file and the
  // county's otherwise, where every one was labelled the county's; a median the Census codes at the top or bottom of
  // its table in the Census's words, never as dollars; one it does not publish said so (2026-12-19)
  const acsWhere = a => a.level === 'tract' ? 'Census tract' : 'County';
  const acsMoney = (v, coded, per) => coded ? coded + per : v == null ? 'not published' : money(v) + per;
  // FHFA's index as the store holds it, the census tract's series where it has one and the county's otherwise, its
  // years said, where the row read "House prices +67.8% over five years" of a tract's series (2026-12-19)
  const hpiText = h => [h.chg_5y != null ? `${h.chg_5y > 0 ? '+' : ''}${fmt(h.chg_5y, 1)}% over ${h.year - 5}–${h.year}` : null,
    h.chg_1y != null ? `${h.chg_1y > 0 ? '+' : ''}${fmt(h.chg_1y, 1)}% in ${h.year}` : null].filter(Boolean).join(', ')
    .replace(/^$/, `no change computed to ${h.year}`) + ' (FHFA)';
  // FEMA's rating as the store holds it, the census tract's or the county's, where every one read "county level"
  // (2026-12-19)
  const nriWhere = n => [n.level === 'tract' ? 'census tract level' : 'county level', n.version ? esc(n.version) : null]
    .filter(Boolean).join(', ');
  // NOAA's counts over their own years: the hail from the hail record's start, the tornadoes from the tornado
  // record's, 1950, with how many since the hail's start, where the row gave the whole tornado record under the
  // hail's years (2026-12-19); one said as one, and a record with no end year said from its start
  const severeText = v => {
    const n = v.tornado, ts = v.tornado_since, tf = v.tornado_from, from = tf ? `since ${tf}` : 'on record';
    const tor = !n ? `no tornado ${from}` : `${fmt(n)} ${n === 1 ? 'tornado' : 'tornadoes'} ${from}` + (ts == null || !tf ? ''
      : ts === n ? (n === 1 ? `, in ${v.since} or later` : `, all since ${v.since}`)
      : ts === 0 ? `, none since ${v.since}` : `, ${fmt(ts)} of them since ${v.since}`);
    return `${fmt(v.hail_1in)} hail ${v.hail_1in === 1 ? 'report' : 'reports'} of 1 in or more `
      + `(${v.through ? v.since + '–' + v.through : 'since ' + v.since}), ${tor} (NOAA)`;
  };
  // a fiber distance of nought is a provider in the census block at the tract's centre, where it read "0.0 mi away"
  const CENTRE_BLOCK = "in the census block at the tract's centre";
  // a lot's acres as the rule gives them: 1.5 and 4.5 read 2 and 5, and Comal's 5.01 read 5 (2026-12-29)
  const lotAc = a => a == null ? '—' : Number(a).toLocaleString('en-US', {maximumFractionDigits: 3});
  const lotCard = lot => {
    if (!lot) return '<p class="small mute">No lot arithmetic for this tract.</p>';
    const walk = (lot.walk || []).map(w => `<tr><td>${esc(w.step)}</td><td class="n">${w.pct != null ? fmt(w.pct, 1) + '%' : ac(w.acres)}${w.pieces ? `<div class="mute">${fmt(w.pieces)} pieces</div>` : ''}</td><td class="mute">${esc(w.basis || '')}</td></tr>`).join('');
    const paths = (lot.paths || []).map(p => `<div class="path" style="margin-top:10px"><div><b>${esc(p.path)}</b> <span class="mute">— minimum lot ${lotAc(p.min_lot_acres)} ac${p.measured ? ` ${esc(p.measured)}` : ''}${p.density_divisor ? `; lots no more than the acreage ÷ ${fmt(p.density_divisor)}` : ''}${p.reading_open ? '; the rule\'s reading is still open' : ''}</span></div>
        ${(p.says || []).map(x => `<div class="small" style="margin:2px 0">${esc(x)}</div>`).join('')}
        ${p.passage ? `<div class="small mute" style="margin:2px 0 4px">${esc(p.passage)}${p.as_of ? ` <span class="nowrap">(read ${esc(p.as_of)})</span>` : ''}</div>`
          : p.source ? `<div class="small mute" style="margin:2px 0 4px">The rule's wording is not quoted on file: read it at <a class="ul" href="${esc(p.source)}" target="_blank" rel="noopener">its source</a>${p.as_of ? ` <span class="nowrap">(read ${esc(p.as_of)})</span>` : ''}.</div>` : ''}
        ${p.computed && (p.products || []).length ? `<div class="tbl"><table class="small"><thead><tr><th>Lot</th><th class="n">Lots</th><th class="n">Street ROW ac</th><th class="n">Street ft</th></tr></thead><tbody>${p.products.map(x => `<tr><td>${lotAc(x.lot_acres)} ac</td><td class="n">${fmt(x.lots)}${x.cap_binds ? `<div class="mute">capped by the rule (${fmt(x.arithmetic_lots)} by area)</div>` : ''}</td><td class="n">${fmt(x.street_row_acres, 1)}</td><td class="n">${fmt(x.street_centreline_lf)}</td></tr>`).join('')}</tbody></table></div>${(p.below_minimum || []).map(b => `<div class="small mute">${esc(b)}.</div>`).join('')}<div class="small">Holds only if: ${esc(p.why || '')}.</div>`
          : `<div class="small"><span class="tier conf">Not computed<span class="sr">: </span></span>${esc(p.why || '')}.</div>`}</div>`).join('');
    const cond = (lot.conditions || []).map(c => `<li><b>${esc(c.item)}</b> <span class="pill ${CHECK[c.status] || 'stage'}">${esc(c.status)}</span> ${esc(c.evidence)}</li>`).join('');
    return `<p class="small"><span class="tier est">${esc(lot.label || 'Preliminary scenario yield')}<span class="sr">: </span></span>${esc(lot.caveat || '')}</p>
      <h3 style="margin:8px 0 4px;font-size:14px">The acreage, step by step</h3><div class="tbl"><table class="small"><tbody>${walk}</tbody></table></div>
      ${lot.held ? `<p class="small warn"><b>Lot counts held back:</b> ${esc(lot.held_why || '')}.</p>` : `<h3 style="margin:10px 0 0;font-size:14px">By the county's rule for each water and wastewater path</h3>${paths}`}
      <p class="small mute">${esc(lot.street_rule || '')}; a ${fmt(lot.row_width_ft)}-ft right-of-way.</p>
      ${cond ? `<h3 style="margin:10px 0 4px;font-size:14px">Conditions every count carries</h3><ul class="t small">${cond}</ul>` : ''}`;
  };

  /* ------------------------------------------------------------ the tract page --- */
  async function siteP(county, apn) {
    const qi = apn.indexOf('?'); if (qi >= 0) apn = apn.slice(0, qi);
    const v = $('#view'); const nav0 = NAV;
    let s; try { s = await api(sitePath(county, apn)); } catch (e) { v.innerHTML = `<div class="card bad" role="alert"><p>${esc(e.message || e)}</p></div>`; return; }
    if (NAV !== nav0) return;
    s.apn = apn; const o = s.overview || {}; const sec = s.sections || {};
    const cmp = store.get('compare', []); const inCompare = cmp.some(x => x.county === s.county && x.apn === s.apn);
    const hz = s.hazards || {}; const hm = s.housing_market || {};
    const lot = s.lot_scenarios; const su = s.surroundings || {};
    v.innerHTML = `
    <div class="hero"><div>
      <div class="up">${esc(s.county)} County · Texas</div><h1>Tract ${esc(s.apn)}</h1>
      <div class="mute">${fmt(o.acres, 1)} acres <span title="${esc(o.acres_basis || '')}">(${o.legal_acres != null ? 'appraisal district legal acreage' : 'mapped polygon'})</span>${o.acres_discrepancy_pct >= 10 ? ` <span class="warn">· mapped polygon ${fmt(o.polygon_acres, 1)} ac, ${fmt(o.acres_discrepancy_pct)}% apart</span>` : ''} · <span class="mono">${(o.lat || 0).toFixed(5)}, ${(o.lon || 0).toFixed(5)}</span> · ${esc(juris(o))}</div>
      <div class="row" style="margin-top:14px"><button class="pri" id="btnReport">Fact memo</button>${oil() ? '' : `<button id="btnProperty" title="${PROPERTY_REPORT}">Property report</button>`}<button id="btnProject">Add to project</button><a class="ul" style="padding:6px 8px" href="#/records/tract/${enc(s.county)}/${enc(s.apn)}">Land records</a><button id="btnCompare">${inCompare ? 'In compare tray ✓' : 'Compare'}</button>
        <select id="gisFmt" aria-label="GIS export format"><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="csv">CSV</option><option value="xlsx">Excel</option></select><button id="btnGis">Export</button></div>
      ${(s.pipeline || []).length ? `<div class="small" style="margin-top:10px">${s.pipeline.map(p => `In <a class="ul" href="#/project/${p.project_id}">${esc(p.project || 'saved sites')}</a>`).join('<br>')}</div>` : ''}
    </div></div>
    <div class="grid" style="grid-template-columns:minmax(0,2fr) minmax(0,1fr)">
      <div class="grid" style="grid-template-columns:minmax(0,1fr)">
        <figure class="card aerial" id="aerialCard" hidden><img id="aerialImg" alt="" loading="lazy"><figcaption id="aerialCap" class="small mute"></figcaption></figure>
        <section class="card" id="changeCard" aria-labelledby="changeH" hidden><h2 id="changeH" style="margin:0 0 6px">What changed</h2><p class="small mute" id="changeStatus">Comparing two NAIP years on this window…</p><div id="changeBody"></div></section>
        <section class="card" id="geomCard" aria-labelledby="geomH" hidden><h2 id="geomH" style="margin:0 0 6px">Usable acreage</h2><p class="small mute" id="geomStatus">Measuring the tract on its outline — flood, wetlands, grade, corridors, frontage…</p><div id="geomBody"></div></section>
        ${oil() ? lensCard(s) : ''}
        ${checklistCard(s)}
        ${tractRecords(s)}
        <section class="card" id="locCard"><h2 style="margin:0 0 8px">Location and identity</h2><div class="kv">
          <div>County and account</div><div>${esc(s.county)} County · appraisal account <span class="mono">${esc(s.apn)}</span></div>
          <div>Acreage</div><div>${fmt(o.acres, 1)} acres — ${esc(o.acres_basis || '')}</div>
          <div>Jurisdiction</div><div>${esc(juris(o))}</div>
          <div>Zoning</div><div>${esc(none(o.zoning, 'none mapped'))}${o.zoning_desc ? ' — ' + esc(o.zoning_desc) : ''}</div>
          <div>Owner of record</div><div>${o.owner_is_entity == null ? 'not read' : o.owner_is_entity ? 'an entity' : 'an individual or family'}${o.owner_out_of_state ? ', out-of-state address' : ''}</div>
          <div>Terrain</div><div>${(s.geometry_facts || []).find(f => /^grade on the tract/.test(f)) || (o.slope_pct != null ? `mean slope ${o.slope_pct.toFixed(1)}%` + (o.elev_m != null ? ` · elevation ${fmt(o.elev_m)} m` : '') : 'measured on the outline below')}</div></div></section>
        <section class="card" id="waterCard"><h2 style="margin:0 0 6px">Water: public supply, groundwater and the region</h2><div class="kv">
          <div>Water service area</div><div>${esc(none(both(o.water_ccn), 'no certificated water provider (PUC CCN)'))}</div>
          <div>Aquifer</div><div>${esc(none(bothSaid(o.aquifer), 'outside every major aquifer'))}</div>
          <div>Groundwater district</div><div>${esc(none(bothSaid(o.gcd), 'no groundwater conservation district at the tract'))}</div></div>${tiers(sec.water)}${lines(sec.water)}
          <p class="small"><a class="ul" href="#/records/tract/${enc(s.county)}/${enc(s.apn)}/water">Water desk: wells on record, district rules, the regional plan →</a></p></section>
        <section class="card" id="wwCard"><h2 style="margin:0 0 6px">Wastewater, flooding, soils and hazards</h2><div class="kv">
          <div>Sewer service area</div><div>${esc(none(both(o.sewer_ccn), 'no certificated sewer provider — on-site septic or a permitted plant'))}</div>
          <div>Flood</div><div>${o.sfha_fraction != null ? Math.round(o.sfha_fraction * 100) + '% in the 1% annual-chance floodplain' : 'not measured'} · floodway ${o.floodway_fraction != null ? Math.round(o.floodway_fraction * 100) + '%' : o.flood_zones_checked ? 'none mapped' : 'not measured'} (FEMA NFHL)</div>
          ${hz.nri ? `<div>FEMA National Risk Index</div><div>${esc(hz.nri.risk || 'not rated')} (${nriWhere(hz.nri)})</div>` : ''}
          ${hz.severe ? `<div>Severe weather within ${hz.severe.radius_mi} mi</div><div>${severeText(hz.severe)}</div>` : ''}
          ${hz.radon ? `<div>Radon zone</div><div>EPA zone ${esc(hz.radon.zone)} (county)</div>` : ''}</div>${tiers(sec.development)}${lines(sec.development)}</section>
        <section class="card" id="powerCard"><h2 style="margin:0 0 6px">Power, internet and access</h2><div class="kv">
          <div>Electric provider</div><div>${esc(none(o.electric_service || o.electric_utility, 'not read'))}${o.electric_map ? ` <a href="${esc(o.electric_map)}" target="_blank" rel="noopener">Open the State's map</a>` : ''}</div>
          <div>Transmission</div><div>${o.grid_hv_kv ? fmt(o.grid_hv_kv) + ' kV line ' + mi(o.grid_hv_m) + ' away' : '—'} · substation ${mi(o.substation_m)} — distribution to lots is the provider's question</div>
          <div>Internet</div><div>${su.fiber_provider ? `fiber offered by ${esc(su.fiber_provider)} ${su.fiber_m === 0 ? CENTRE_BLOCK : mi(su.fiber_m) + ' away'} (FCC)` : o.fiber_m === 0 ? 'fiber ' + CENTRE_BLOCK + ' (FCC)' : o.fiber_m != null ? mi(o.fiber_m) + ' to the nearest census block with fiber (FCC)' : 'not read for this tract — the FCC broadband layer is not on this host'}</div>
          <div>Roads</div><div>highway ${mi(o.highway_m)} · interstate ${mi(o.interstate_m)}${o.drive_exit_min != null ? ` · exit ${fmt(o.drive_exit_min)} min drive` : ''}</div>
          <div>Rail / airport</div><div>${mi(o.rail_m)} / ${mi(o.airport_m)}</div></div>
          ${(s.geometry_facts || []).filter(f => /frontage/.test(f)).map(f => `<p class="small"><span class="tier fact">Verified fact<span class="sr">: </span></span>${esc(f)}</p>`).join('')}${tiers(sec.transportation)}${tiers(sec.power)}</section>
        <section class="card" id="svcCard"><h2 style="margin:0 0 6px">Schools, services and surroundings</h2><div class="kv">
          <div>School district</div><div>${esc(none(su.school_district, 'none read'))}${su.school ? ` · nearest campus ${esc(su.school)}, ${mi(su.school_m)}` : ''}</div>
          <div>Nearest town of 5,000+</div><div>${su.town_5k ? esc(su.town_5k) + ', ' : ''}${o.drive_town_min != null ? fmt(o.drive_town_min) + ' min drive' : mi(su.town_5k_m ?? o.town_5k_m)}</div>
          <div>City of 50,000+</div><div>${su.city_50k ? esc(su.city_50k) + ', ' : ''}${mi(su.city_50k_m ?? o.city_50k_m)}</div>
          <div>Hospital (HIFLD layer)</div><div>${su.hospital ? esc(su.hospital) + ', ' + mi(su.hospital_m) : o.drive_hospital_min != null ? fmt(o.drive_hospital_min) + ' min drive' : 'not read for this tract'}</div>
          <div>Fire and EMS (HIFLD layer)</div><div>${su.fire_station ? esc(su.fire_station) + ', ' + mi(su.fire_station_m) : 'not read for this tract'}</div>
          ${su.county_pop_2024 ? `<div>County population</div><div>${fmt(su.county_pop_2024)} (2024)${su.county_growth_5yr_pct != null ? `, ${su.county_growth_5yr_pct > 0 ? '+' : ''}${fmt(su.county_growth_5yr_pct, 1)}% from 2020` : ''} (Census)</div>` : ''}</div>
          <p class="small mute">Distances are straight-line from the tract's centroid unless a drive time is shown.</p>
          ${(s.change_facts || []).length ? `<ul class="t small">${s.change_facts.map(f => `<li>${esc(f)}</li>`).join('')}</ul>` : ''}</section>
        <section class="card" id="marketCard"><h2 style="margin:0 0 6px">Market and values</h2>
          ${hm.acs ? `<div class="kv"><div>${acsWhere(hm.acs)} median home value</div><div>${acsMoney(hm.acs.median_value, hm.acs.value_coded, '')} (Census ACS)</div><div>${acsWhere(hm.acs)} median rent</div><div>${acsMoney(hm.acs.median_rent, hm.acs.rent_coded, ' a month')} (ACS)</div>${hm.hpi ? `<div>${acsWhere(hm.hpi)} house prices</div><div>${hpiText(hm.hpi)}</div>` : ''}${hm.agriculture ? `<div>Farmland</div><div>${money(hm.agriculture.value_acre)} an acre county average (USDA)</div>` : ''}</div>` : ''}
          ${tiers(sec.commercial)}${valuesHtml(s)}<div id="marketBox"></div></section>
        ${evidenceCard(s)}
      </div>
      <div class="grid" style="align-content:start;grid-template-columns:minmax(0,1fr)">
        ${oil() ? '' : `<section class="card" id="lotCard" aria-labelledby="lotH"><h2 id="lotH" style="margin:0 0 6px">Lot scenarios</h2>${lotCard(lot)}</section>`}
        <!-- the entitlement timeline is not drawn here: its steps are written for a large electrical load (an interconnection
             study, a substation), which a lot developer does not carry -->
        ${oil() ? '' : `<div class="card" id="rulesCard"><h2 style="margin:0 0 6px">County subdivision rules on file</h2>${s.gates && s.gates.n ? `<p class="small">${s.gates.n} cited rule ${s.gates.n === 1 ? 'item' : 'items'} for ${esc(s.county)} County; ${s.gates.unverified} not yet verified against the order.</p><ul class="t small">${(s.rule_rows || []).map(g => `<li><b>${esc(g.rule)}</b>: ${esc(g.value)} <span class="mute">(${esc(String(g.status || '—').toLowerCase().replace(/_/g, ' '))}, as of ${esc(g.as_of || '—')})</span></li>`).join('')}</ul>` : `<p class="small mute">${esc((s.gates && s.gates.note) || 'No county rule set on file.')}</p>`}</div>`}
        <div class="card" id="dilCard"><h2 style="margin:0 0 6px">Outstanding diligence</h2><ol class="small" style="padding-left:18px">${(s.diligence || []).map(p => `<li>${esc(p)}</li>`).join('')}</ol></div>
        <section class="card" id="verifyCard" aria-labelledby="verifyH"><h2 id="verifyH" style="margin:0 0 6px">Verification</h2><p class="small mute">Loading the requests on file…</p></section>
        <section class="card" id="researchCard" aria-labelledby="researchH"><h2 id="researchH" style="margin:0 0 6px">Investigate</h2><p class="small mute">Reading every open question…</p></section>
        <section class="card" id="roomCard" aria-labelledby="roomH"><h2 id="roomH" style="margin:0 0 6px">Data room</h2><p class="small mute">Loading the documents on file…</p></section>
      </div>
    </div>`;
    const t = s.target || {};
    api(`${sitePath(s.county, s.apn)}/aerial.json`).then(a => { const card = $('#aerialCard'); if (!card || !a || !a.aerial) return;
      const img = $('#aerialImg'); img.alt = a.alt; img.src = a.url; $('#aerialCap').textContent = `NAIP ${a.aerial.date} at ${a.aerial.gsd_m} m, about ${fmt(a.aerial.side_m)} m across${a.aerial.outline ? '; the cyan line is the tract\'s outline from TxGIO\'s StratMap layer' : ''} — what the camera saw that day, not a survey. USDA, public domain.`; card.hidden = false; loadChanges(s);
      api(`${sitePath(s.county, s.apn)}/outline.json?fetch=0`).then(ol => { if (!ol || !ol.outline || !(ol.facts || []).length) return; linesAgain(ol); const ul = document.createElement('ul'); ul.className = 't'; ul.id = 'outlineFacts';
        ul.innerHTML = ol.facts.map(x => `<li><span class="tier fact">Verified fact<span class="sr">: </span></span>${esc(x)}</li>`).join(''); card.appendChild(ul); loadGeometry(s); }).catch(() => {}); }).catch(() => {});
    if (!keptBack(s)) { loadVerify(s, t); loadResearch(s, t); loadRoom(s); loadMarket(s); }
    $('#btnReport').onclick = press(async (own, b) => { b.textContent = 'Writing the memo…';
      try { const r = await api('/api/reports', {body: {county: s.county, apn: s.apn, site_id: (s.pipeline || [])[0]?.id, project_id: (s.pipeline || [])[0]?.project_id}}); toast(`Memo ready in ${r.seconds}s`); window.open(r.url, '_blank'); } finally { b.textContent = 'Fact memo'; } });
    if ($('#btnProperty')) $('#btnProperty').onclick = press((own, b) => propertyReport(s, b));
    $('#btnProject').onclick = () => pickProject(async pid => { const r = await api(`/api/projects/${pid}/sites`, {body: {sites: [{county: s.county, apn: s.apn, how: 'site page'}]}}); toast(r.added ? 'Added to the project' : 'Already in that project'); }, null, own => own.done(() => {}, true));
    $('#btnCompare').onclick = () => { const l = store.get('compare', []); if (!l.some(x => x.county === s.county && x.apn === s.apn)) l.push({county: s.county, apn: s.apn}); store.set('compare', l.slice(-6)); location.hash = '#/compare'; };
    $('#btnGis').onclick = () => download('/api/export', {format: $('#gisFmt').value, rows: [{county: s.county, apn: s.apn, lon: s.lon, lat: s.lat, acres: s.acres, water_ccn: o.water_ccn, sewer_ccn: o.sewer_ccn, jurisdiction: juris(o), groundwater_district: o.gcd, aquifer: o.aquifer, electric_utility: o.electric_utility, highlights: (s.facts || []).slice(0, 8)}]}, `acre-${s.county}-${s.apn}`);
  }

  const ORIG_GEOM = loadGeometry;
  // the cautious screen's result is screened acreage, not ground declared developable: the card says so in the presentation
  const SCREENED = [[/\bNet developable\b/g, 'Screened'], [/\bnet developable\b/g, 'screened']];
  loadGeometry = async s => { await ORIG_GEOM(s); if (!on()) return; document.querySelectorAll('#geomBody li').forEach(li => { if (/^estimated usable acreage by project/.test(li.textContent)) li.remove(); });
    const g = $('#geomBody'); if (!g) return; const w = document.createTreeWalker(g, NodeFilter.SHOW_TEXT); let n;
    while ((n = w.nextNode())) SCREENED.forEach(([a, b]) => { if (a.test(n.nodeValue)) n.nodeValue = n.nodeValue.replace(a, b); a.lastIndex = 0; }); };
  // the pads table numbers pads by size; the presentation drops the field named "rank", so number them here
  const ORIG_PADS = loadPads;
  loadPads = async s => { if (!on()) return ORIG_PADS(s);
    const body = $('#padsBody'); if (!body) return;
    let p; try { p = await api(`${sitePath(s.county, s.apn)}/pads.json`); } catch (e) { body.innerHTML = `<p class="small mute">${esc(e.message)}</p>`; return; }
    if (!p || !p.pads) { body.innerHTML = `<p class="small mute">${esc((p && p.why) || 'No pads.')}</p>`; return; }
    const P = (p.pads.pads || []).map((x, i) => ({...x, n: i + 1}));
    body.innerHTML = `<h3 style="margin:14px 0 4px">Buildable ground</h3>${P.length ? `<p class="small"><span class="tier fact">Verified fact<span class="sr">: </span></span>${esc((p.facts || [])[0] || '')}</p>
      <div id="padMap" style="height:380px;border:1px solid var(--line);border-radius:6px;margin:8px 0" role="region" aria-label="Map of the tract outline, the ground taken out in red and the developable ground in green"></div>
      <p class="small mute">${esc(p.pads.basis || '')}</p>` : `<p class="small">${esc((p.facts || [])[0] || '')}</p>`}`;
    if (!P.length || !window.maplibregl || !document.getElementById('padMap')) return;
    const m = new maplibregl.Map({container: 'padMap', style: {version: 8, sources: {base: BASE_SRC}, layers: [{id: 'bg', type: 'background', paint: {'background-color': '#EFF2F0'}}, {id: 'base', type: 'raster', source: 'base'}]}, center: [s.lon, s.lat], zoom: 13, attributionControl: true});
    m.addControl(new maplibregl.NavigationControl(), 'top-right'); m.addControl(new maplibregl.ScaleControl({unit: 'imperial'}), 'bottom-right');
    m.on('load', () => {
      m.addSource('excluded', {type: 'geojson', data: {type: 'Feature', properties: {}, geometry: p.excluded}}); m.addLayer({id: 'excluded-fill', type: 'fill', source: 'excluded', paint: {'fill-color': '#b3261e', 'fill-opacity': 0.3}});
      m.addSource('net', {type: 'geojson', data: {type: 'Feature', properties: {}, geometry: p.net}}); m.addLayer({id: 'net-fill', type: 'fill', source: 'net', paint: {'fill-color': '#1f7a4d', 'fill-opacity': 0.18}});
      m.addSource('outline', {type: 'geojson', data: {type: 'Feature', properties: {}, geometry: p.outline}}); m.addLayer({id: 'outline-line', type: 'line', source: 'outline', paint: {'line-color': '#0aa', 'line-width': 2.2}});
      const b = new maplibregl.LngLatBounds(); const walk = c => Array.isArray(c[0]) ? c.forEach(walk) : c.length && b.extend(c); walk(p.outline.coordinates); if (!b.isEmpty()) m.fitBounds(b, {padding: 30, maxZoom: 16, duration: 0}); });
    window.__padMap = m;
  };

  /* ------------------------------------------------------------ compare --- */
  async function compareP() {
    const l = store.get('compare', []); const v = $('#view');
    if (!l.length) { v.innerHTML = '<h1>Compare</h1><p class="mute">Add tracts from their pages with Compare.</p>'; return; }
    v.innerHTML = '<h1>Compare</h1><p class="mute">Reading the tracts…</p>';
    const ss = await Promise.all(l.map(x => api(sitePath(x.county, x.apn)).then(s => ({...s, apn: x.apn})).catch(e => ({county: x.county, apn: x.apn, error: e.message}))));
    const geo = await Promise.all(ss.map(s => s.error ? null : api(`${sitePath(s.county, s.apn)}/geometry.json?fetch=0`).catch(() => null)));
    // the acreage walk's own figures (recorded, mapped, the gap between them), as the tract's scenario card states them
    const walk = (s, step) => ((s.lot_scenarios || {}).walk || []).find(w => w.step.startsWith(step)) || {};
    // the preliminary scenario on its first computed path, with the paths left uncomputed said as such
    const scen = s => { const l = s.lot_scenarios; if (!l) return 'no lot arithmetic';
      if (l.held) return 'held: the roll and the outline disagree on the acreage';
      const ps = l.paths || []; const c = ps.find(p => p.computed && (p.products || []).length);
      const out = c ? `${c.path}, ${lotAc(c.min_lot_acres)} ac minimum: ` + c.products.map(x => `${lotAc(x.lot_acres)} ac ${fmt(x.lots)}`).join(' · ') : 'no path computed';
      const nc = ps.filter(p => !p.computed).length; return out + (nc ? ` (${nc} path${nc > 1 ? 's' : ''} not computed: no provider on record)` : ''); };
    const R = [
      ['Acres', s => fmt((s.overview || {}).acres, 1)],
      ['Acreage basis', s => { const r = walk(s, 'Recorded'), m = walk(s, 'Mapped'), d = walk(s, 'Difference');
        return r.acres != null && m.acres != null ? `${fmt(r.acres, 1)} on the roll · ${fmt(m.acres, 1)} mapped · ${fmt(d.pct, 1)}% apart` : '—'; }],
      ['Screened acreage (measured)', (s, g) => g && g.geometry ? `${fmt(g.geometry.net_developable_acres, 1)} (${Math.round((g.geometry.net_share || 0) * 100)}%)` : 'not measured'],
      ['Largest connected piece', (s, g) => g && g.geometry ? `${fmt(g.geometry.net_largest_piece_acres, 1)} of ${fmt(g.geometry.net_pieces)} pieces` : 'not measured'],
      ['Jurisdiction', s => juris(s.overview || {})],
      ['Water service area', s => none(both((s.overview || {}).water_ccn), 'none certificated')],
      ['Groundwater district', s => none((s.overview || {}).gcd, 'none')],
      ['Aquifer', s => none((s.overview || {}).aquifer, 'outside every major aquifer')],
      ['Sewer service area', s => none(both((s.overview || {}).sewer_ccn), 'none certificated')],
      ['In the 1% floodplain', s => (s.overview || {}).sfha_fraction != null ? Math.round(s.overview.sfha_fraction * 100) + '%' : '—'],
      ['Electric provider', s => { const o = s.overview || {}, u = none(o.electric_service || o.electric_utility, ''); if (!u) return 'none read';
        // a paper that names one is not a confirmation: nothing on file says any utility has answered a service request
        return o.electric_map ? u : `${u}; not confirmed until it answers a request for service`; }],
      ['Road frontage', s => ((s.geometry_facts || []).find(f => /frontage/.test(f)) || 'not measured').replace(/^road frontage /, '')],
      ['Highway', s => sl(mi((s.overview || {}).highway_m))],
      ['Nearest town of 5,000+', s => (s.overview || {}).drive_town_min != null ? fmt(s.overview.drive_town_min) + ' min by road' : sl(mi((s.overview || {}).town_5k_m))],
      ['Assessed land value', s => { const e = ((s.values || {}).entries || []).find(x => x.kind === 'assessed'); return e ? `${money(e.value)} (${money(e.per_acre)}/ac)` : '—'; }],
      ['County clerk records', s => { const r = s.records || {}; return r.documents_held ? 'held and linked' : `${r.request_stage || 'not in the tracker'}; none in Acre AI yet`; }],
      ['Preliminary scenario yield', s => scen(s)],
      ['Checklist: missing', s => (s.checklist || []).filter(i => i.status === 'missing').map(i => i.item).join(', ') || 'none'],
      ['Checklist: needs confirmation', s => (s.checklist || []).filter(i => i.status === 'needs confirmation').map(i => i.item).join(', ') || 'none'],
    ];
    v.innerHTML = `<div class="row"><h1 style="margin:0">Compare</h1><span class="right"></span><button id="cmpClear">Clear the tray</button></div>
      <p class="small mute">The same facts side by side, in the order the tracts were added — no ranking.</p>
      <div class="tbl"><table><thead><tr><th></th>${ss.map(s => `<th><a class="ul" href="#/site/${enc(s.county)}/${enc(s.apn)}">${esc(s.county)}<br><span class="mono small">${esc(s.apn)}</span></a></th>`).join('')}</tr></thead>
      <tbody>${R.map(([label, f]) => `<tr><td><b>${esc(label)}</b></td>${ss.map((s, i) => `<td class="small">${s.error ? esc(s.error) : esc(f(s, geo[i]))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
    $('#cmpClear').onclick = () => { store.set('compare', []); route(); };
  }

  /* ------------------------------------------------------------ project --- */
  async function projectP(id) {
    // the board's cards carry the scores app.js reads; the presentation's project is its tracts, their facts and stage
    const p = await api(`/api/projects/${id}`); const v = $('#view');
    const sites = (p.sites || []).slice().sort((a, b) => a.county.localeCompare(b.county) || (b.acres || 0) - (a.acres || 0));
    const unlisted = (p.not_shown || {}).reports || 0;
    v.innerHTML = `<div class="row"><h1 style="margin:0">${esc(p.name)}</h1><span class="right"></span><a class="chip" href="#/map">Regional map</a>
      <select id="pxFmt" aria-label="Export format"><option value="csv">CSV</option><option value="geojson">GeoJSON</option><option value="kml">KML</option><option value="xlsx">Excel</option></select><button id="pxExp">Export the tracts</button></div>
      ${p.description || (p.left_out || []).includes('description') ? `<p class="mute">${esc(p.description || NOT_SHOWN)}</p>` : ''}
      <section class="card" id="presentSites"><h2 style="margin:0 0 6px">${sites.length} tract${sites.length === 1 ? '' : 's'}</h2><div class="tbl"><table class="small"><caption class="sr">Tracts in this project, by county</caption><thead><tr><th>County</th><th>Account</th><th class="n">Acres (index)</th><th>Stage</th><th>Added</th></tr></thead><tbody>${sites.map(x => `<tr class="click" data-c="${esc(x.county)}" data-a="${esc(x.apn)}" tabindex="0"><td>${esc(x.county)}</td><td class="mono">${esc(x.apn)}</td><td class="n">${fmt(x.acres, 1)}</td><td>${esc(STAGE_LABEL[x.stage] || x.stage)}</td><td class="small mute">${day(x.added)}</td></tr>`).join('')}</tbody></table></div>
      <p class="small mute">Listed by county, then acreage. Acres are the index's figure for the outline; each tract's page gives the district's legal acreage and the outline as measured there. Saved searches on this project re-run on their schedule and report the tracts that enter or leave the list.</p></section>
      ${(p.searches || []).length ? `<section class="card"><h2 style="margin:0 0 6px">Monitoring</h2><ul class="small">${p.searches.map(x => `<li><b>${esc(x.name)}</b> — ${esc(x.text || NOT_SHOWN)} · ${x.monitor ? 'monitored' : 'not monitored'} · last run ${x.last_run ? when(x.last_run) : 'never'}</li>`).join('')}</ul></section>` : ''}
      ${(p.reports || []).length || unlisted || (p.kept_back || {}).memos ? `<section class="card"><h2 style="margin:0 0 6px">Memos</h2>${(p.reports || []).length ? `<ul class="small">${p.reports.map(r => `<li><a class="ul" href="/r/${esc(r.token)}" target="_blank" rel="noopener">${esc(r.title)}</a> <span class="mute">${when(r.created)}</span></li>`).join('')}</ul>` : ''}${unlisted ? `<p class="small mute">${unlisted} ${(p.reports || []).length ? 'more ' : ''}memo${unlisted === 1 ? '' : 's'} on file, ${NOT_SHOWN}</p>` : ''}${keptMemos(p.kept_back)}</section>` : ''}`;
    bind(v);
    $('#pxExp').onclick = () => download('/api/export', {format: $('#pxFmt').value, project_id: p.id}, 'acre-project');
  }

  /* ------------------------------------------------------------ the records desk --- */
  // The desk's well, lateral, pipeline and pay-zone views are oil and gas subjects whole; the server sends none of their
  // data in the mode, and these lines take their tabs, counts and legend entries off the page.
  async function recordsP(sub, ...rest) {
    if (oil()) return ORIG.records(sub, ...rest);            // the oilfield presentation keeps the wells, laterals and pay zones
    if (sub === 'tract' && /^(analysis|zones)$/.test(rest[2] || '')) { location.replace(`#/records/tract/${enc(rest[0])}/${enc(rest[1])}`); return; }
    if (sub === 'wells') { location.replace('#/records/abstract'); return; }
    const tidy = () => {
      document.querySelectorAll('.rec-tabs a').forEach(a => { if (/\/(analysis|zones)$|#\/records\/wells$/.test(a.getAttribute('href') || '')) a.remove(); });
      const sb = $('.rec-head .sub'); if (sb && /wells? on the tract/.test(sb.textContent)) sb.innerHTML = sb.innerHTML.replace(/ · [^·]*wells? on the tract[\s\S]*$/, '');
      const oc = $('#ovCounts'); if (oc) oc.querySelectorAll('.g3 > div').forEach(d => { if (/wells/.test(d.textContent)) d.remove(); });
      const swap = (el, rx, to) => { if (!el) return; const h = el.innerHTML.replace(rx, to); if (h !== el.innerHTML) el.innerHTML = h; };   // a write only when it changes something, so the observer settles
      const lg = $('#ovLegend');                        // the survey and the tract stay in the legend; the well, lateral and pipeline keys go
      if (lg && /active well|lateral|pipeline/.test(lg.textContent)) { const kids = [...lg.childNodes]; const i = kids.findIndex(n => n.nodeType === 3 && /tract/.test(n.textContent)); if (i >= 0) kids.slice(i + 2).forEach(n => n.remove()); }
      swap($('.rec-sample'), / Surveys, parcels and wells are real\./, ' Surveys and parcels are real.');
    };
    const mo = new MutationObserver(() => { mo.disconnect(); tidy(); mo.observe($('#view'), {childList: true, subtree: true}); }); mo.observe($('#view'), {childList: true, subtree: true});
    try { await ORIG.records(sub, ...rest); } finally { tidy(); setTimeout(() => { tidy(); mo.disconnect(); }, 4000); }
  }

  VIEWS.home = wrap('home', homeP); VIEWS.search = wrap('search', searchP); VIEWS.site = wrap('site', siteP);
  VIEWS.compare = wrap('compare', compareP); VIEWS.map = wrap('map', mapP); VIEWS.project = wrap('project', projectP); VIEWS.records = wrap('records', recordsP);
  // the other pages are app.js's own, drawn with the search box's hint and the look of the presentation all the same
  for (const name of Object.keys(VIEWS)) if (!ORIG[name]) { ORIG[name] = VIEWS[name]; VIEWS[name] = wrap(name, ORIG[name]); }
})();
