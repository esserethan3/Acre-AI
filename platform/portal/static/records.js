'use strict';
/* app.js is the one script whose address does not change with it (app.py, _versioned). A browser that was here before 2026-12-27, when
   nothing had it ask for a newer one, may draw the page with an app.js of that time, which lacks what this file uses: it is fetched
   anew and the page opened again, once. */
if (typeof failed === 'undefined') { let once = false;
  try { once = !sessionStorage.getItem('acre.anew'); sessionStorage.setItem('acre.anew', '1'); } catch (e) {}
  if (once) fetch('/static/app.js', {cache: 'reload'}).then(() => location.reload()); }
/* Land records desk: find the abstract, the tract it holds, the instruments recorded against it and the wells on it.
   Routes: #/records[/advanced] · #/records/tract/{county}/{apn}[/documents|analysis|zones|runsheet] · #/records/doc/{county}/{apn}/{id}
   Server: landrecords.py (RRC surveys, wells, W-1 permits), instruments.py (clerk rows or the labelled sample set, OCR reading, runsheet). */
const REC = {sample: store.get('rec.sample', {}), last: store.get('rec.last', {})};
const recKey = (c, a) => `${c}|${a}`;
const recSample = (c, a) => !!REC.sample[recKey(c, a)];
const recQS = (c, a) => recSample(c, a) ? '?sample=1' : '';
const recPath = (c, a) => `/api/records/tract/${encodeURIComponent(c)}/${encodeURIComponent(a)}`;
const recHash = (c, a, tab) => `#/records/tract/${encodeURIComponent(c)}/${encodeURIComponent(a)}${tab ? '/' + tab : ''}`;
// The presentation for land developers leaves instruments on oil, gas and mineral subjects out (present.py, "Recorded instruments"):
// an answer counts them by the list they left (not_shown), and the page says so where that list stands.
const recDev = () => !!(ME && ME.presentation === 'developer');
const recHid = (r, k) => ((r || {}).not_shown || {})[k] || 0;
// `cut`: a list cut to its length, whose answer counts what was passed over on the way to its last row, and no further.
const recLeft = (n, one = 'instrument', many = one + 's', cut = false) => n ? `<p class="small mute recHid" style="margin:8px 0">${fmt(n)} more ${n === 1 ? one + ' is' : many + ' are'} on file and ${NOT_SHOWN}${cut ? `, counted to the last one listed` : ''}.</p>` : '';
const IMAGERY = ['https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryTopo/MapServer/tile/{z}/{y}/{x}'];
const KIND_LABEL = {conveyance: 'Conveyance', lease: 'Lease', release: 'Release', assignment: 'Assignment', pooling: 'Pooling', easement: 'Easement', lien: 'Lien', plat: 'Plat', other: 'Other'};
const STATE_COL = {active: '#2fbf71', permitted: '#f2b33d', 'plugged or dry': '#9aa3ab', other: '#c9ced3'};
const mlab = m => m ? `<span class="mlab ${esc(m.split(' ')[0])}">${esc(m)}</span>` : '';
const src = (k, t) => `<span class="rec-src ${k}">${esc(t || k)}</span>`;
const nameCase = s => String(s || '').split(' ').map(w => /^(LLC|LP|T&P|RR|II|III)[,.]?$/.test(w) || !/[AEIOUY]/i.test(w) ? w : /^(OF|AND|THE)$/.test(w) ? w.toLowerCase() : w.charAt(0) + w.slice(1).toLowerCase()).join(' ');   // a word with no vowel is an acronym: SJWTX, WSC
/* Privacy for recordings: ?privacy=1 (or localStorage acre.privacy = "persons") blurs the names of individual people
   wherever the desk prints a party (the register, the index entries, the transcription, and the scan's lines that carry
   one), and leaves companies, the land and the instruments' terms readable. Off in normal use. */
const PRIV = (() => { try { if (/[?&]privacy=1/.test(location.search)) localStorage.setItem('acre.privacy', 'persons'); return localStorage.getItem('acre.privacy') === 'persons'; } catch (e) { return /[?&]privacy=1/.test(location.search); } })();
const ENTITY_RX = /\b(CO|COMPANY|CORP|CORPORATION|INC|INCORPORATED|LLC|L\.L\.C|LP|L\.P|LTD|LIMITED|BANK|TRUST|OIL|OILS|PETROLEUM|PET|ENERGY|MINERALS?|ROYALT\w*|PIPE ?LINE|GAS|RESOURCES|OPERATING|MIDSTREAM|EXPLORATION|HOLDINGS|FUND|PARTNERS|PRTS|PARTNERSHIP|STATE|CITY|COUNTY|UNIVERSITY|SCHOOL|ASSOC\w*|GROUP|VENTURES|PROPERTIES|CATTLE|RANCH|INVESTMENTS?|CAPITAL|SERVICES|PUBLIC|DEVELOPMENT|PRODUCTION|CRUDE|TRANSMISSION|ELECTRIC|DELIVERY|GATHERING|LOGISTICS|SOLUTIONS|DRILLING|SUPPLY|SOCIETY|CHURCH|FOUNDATION|FARMS?|DIRT|PAVING|CONTR\w*)\b/i;
const isPerson = n => !!n && !ENTITY_RX.test(n);
const pv = n => PRIV && isPerson(n) ? `<span class="pv">${esc(n)}</span>` : esc(n);
const PV_STOP = new Set(['ETAL', 'ETUX', 'ETVIR', 'TRUSTEE', 'TTEE', 'ESTATE', 'EXEC', 'EXECUTOR', 'EXECUTRIX', 'INDIV', 'WIFE', 'HUSBAND', 'JR', 'SR', 'MRS', 'MISS', 'DECD', 'THE', 'AND', 'OF', 'SUCC', 'HEIRS', 'GUARDIAN']);
function personTokens(names, least = 4) {     // the words of individuals' names that mark a line on the scan as carrying one
  const out = new Set();
  (names || []).filter(isPerson).forEach(n => String(n).toUpperCase().split(/[^A-Z]+/).forEach(t => { if (t.length >= least && !PV_STOP.has(t)) out.add(t); }));
  return out;
}
const PV_SHORT = new Set(['ET', 'AL', 'UX', 'VIR', 'AKA', 'DBA', 'FKA', 'NKA', 'IND', 'REP', 'EST', 'BY', 'TO', 'IN', 'AS', 'FOR']);
const pvWords = names => new Set([...personTokens(names, 2)].filter(t => !PV_SHORT.has(t)));     // the short ones too
function pvNames(names) {          // in a sentence or a text: the words of the names that are known to stand in it
  const words = PRIV ? [...pvWords(names)] : [];
  if (!words.length) return esc;
  const rx = new RegExp('\\b(' + words.join('|') + ')\\b', 'i');
  return t => String(t ?? '').split(new RegExp(rx, 'gi')).map((x, i) => i % 2 ? `<span class="pv">${esc(x)}</span>` : esc(x)).join('');
}
const pvText = t => PRIV && t ? `<span class="pv">${esc(t)}</span>` : esc(t);     // a passage whose parties are not told beside it: the whole of it
const pvBox = PRIV ? ' class="pv"' : '';     // a box that a name may stand in: its words can be read while it is typed in
const pvLease = t => /^[A-Z'-]+, [A-Z]/.test(t || '') ? pvText(t) : esc(t || '');       // the Commission's lease of a person: SURNAME, FIRST
// a machine title in a list, beside which no party is told: the words that instruments are called by can be read
const TITLE_WORDS = new RegExp("^(?:a|an|and|any|all|as|at|by|for|from|in|into|is|no|non|of|on|or|out|over|per|that|the|this|to|under|up|upon|which|with|without|your|"
  + "oil|gas|mineral|royalt(?:y|ies)|overriding|interest|working|net|production|payment|paid|lease|leasehold|sublease|term|wellbore|drilling|disposal|site|use|access|"
  + "warranty|deed|special|general|quit|quitclaim|claim|gift|grant|bargain|sale|bill|trust|release|partial|full|lien|vendor|mechanic|materialm[ae]n|tax|judge?ment|abstract|"
  + "assign|assignment|assumed|transfer|conveyance|mortgage|chattel|collateral|security|secures|note|loan|credit|extension|renewal|modification|amend(?:ed|ing|ment)|restated|"
  + "supplement(?:al)?|ratification|rental|rents|division|order|affidavit|fact|heirship|identity|marital|death|birth|marriage|divorce|decree|probate|will|testament(?:ary)?|"
  + "estate|last|letter|administration|agreement|contract|option|memorandum|notice|consent|waiver|disclaimer|stipulation|subordination|subrogation|easement|right|way|pipe|"
  + "line|pipeline|road|highway|electric|telephone|transmission|utility|facilit(?:y|ies)|surface|damage|water|well|power|attorney|statutory|durable|appointment|substitute|"
  + "substitution|trustee|sheriff|constable|commissioner|court|cause|civil|district|county|clerk|state|texas|united|america|internal|revenue|federal|bankruptcy|corporation|"
  + "company|llc|limited|resolution|certificate|certification|certified|application|authorization|cop(?:y|ies)|exhibit|schedule|plat|map|subdivision|addition|development|"
  + "construction|improvements|designation|declaration|pool(?:ed|ing)|unit|unitization|operating|plugging|location|section|block|survey|corrected|correction|corrective|"
  + "partition|exchange|purchase|money|foreclosure|homestead|home|possession|statement|financing|fixture|filing|termination|cancellation|surrender|reinstatement|revocation|"
  + "satisfaction|receipt|redemption|real|property|properties|land|title|ownership|personal|universal|blanket|permanent|final|exclusive|cross|distribution|sharing|"
  + "confidentiality|confidential|sensitive|lis|pendens|history|change|name|instrument|document|record(?:ed)?|return|please|description|described|below|concerning|against|"
  + "date|year|type|number|part|page|volume|form|filed|public|one|two|three|first|second|third)(?:s|'s|s')?$", 'i');
const pvTitle = t => !PRIV ? esc(t) : String(t ?? '').split(/([A-Za-z][A-Za-z'.]*)/).map((x, i) => i % 2 && x.length > 1 && !TITLE_WORDS.test(x) ? `<span class="pv">${esc(x)}</span>` : esc(x)).join('');
const partiesOf = rows => rows.flatMap(r => [...(r.grantors || []), ...(r.grantees || [])]);
const NOTARY_RX = /notary\s+public/i;
const TITLE_END = /\b(?:DEED|LEASE|ASSIGNMENT|RELEASE|AFFIDAVIT|TRUST|LIEN\(?S?\)?|AGREEMENT|RATIFICATION|EASEMENT|RIGHT[- ]OF[- ]WAY|ATTORNEY|AMENDMENT|SUBORDINATION OF LIEN\(S\))\b/gi;
function cleanTitle(t) {          // a machine title ends at its last instrument word: "- OIL, GAS AND MINERAL LEASE 2/>" is the lease
  t = String(t || '').replace(/^[^A-Za-z]+/, ''); let end = -1, m; TITLE_END.lastIndex = 0;
  while ((m = TITLE_END.exec(t))) end = m.index + m[0].length;
  return (end > 0 ? t.slice(0, end) : t).replace(/[\s\-–—:;,.|]+$/, '');
}
const INITIALS_RX = /\b(?![NSEW]\.\s?[NSEW]\.)[A-Z]\.\s?[A-Z]\.\s?[A-Z][a-z]{2,}\b(?!\s+(?:Survey|Sur\b|Abst))/;   // a person written as initials and a surname, named in the text but not the index ("conveyed by J. K. Name"); not a bearing, not an original survey's name
const pvLine = (lines, i, toks) => hasToken((lines[i] || [])[5], toks) || INITIALS_RX.test((lines[i] || [])[5] || '') || [0, 1, 2].some(k => NOTARY_RX.test((lines[i + k] || [])[5] || ''));   // a notary signs on the line of, or just above, "Notary Public"
const hasToken = (text, toks) => { if (!toks || !toks.size) return false; const T = String(text || '').toUpperCase(); for (const t of toks) if (new RegExp('\\b' + t + '\\b').test(T)) return true; return false; };
const parties = r => `<span class="parties">${(r.grantors || []).map(n => pv(nameCase(n))).join('; ') || '—'}<span class="arr">→</span>${(r.grantees || []).map(n => pv(nameCase(n))).join('; ') || '—'}</span>`;
let RECMAP = null;

function recRings(rings) { return {type: 'Polygon', coordinates: rings}; }
function recBounds(rings) {
  let x0 = 180, y0 = 90, x1 = -180, y1 = -90;
  (rings || []).forEach(r => r.forEach(([x, y]) => { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }));
  return [[x0, y0], [x1, y1]];
}
function recMap(el, bounds, imagery = true) {
  if (RECMAP) { try { RECMAP.remove(); } catch (e) {} RECMAP = null; }
  const m = new maplibregl.Map({container: el, style: {version: 8, glyphs: new URL('/vendor/glyphs/', location.href).href + '{fontstack}/{range}.pbf',
    sources: {base: {type: 'raster', tileSize: 256, maxzoom: 16, tiles: imagery ? IMAGERY : BASE_TILES, attribution: BASE_ATTRIB}},
    layers: [{id: 'bg', type: 'background', paint: {'background-color': '#1b2329'}}, {id: 'base', type: 'raster', source: 'base', paint: {'raster-opacity': imagery ? 0.92 : 1}}]},
    bounds, fitBoundsOptions: {padding: 40}, attributionControl: true});
  m.addControl(new maplibregl.NavigationControl({showCompass: false}), 'top-right');
  RECMAP = m;
  return new Promise(res => m.on('load', () => res(m)));
}
function recLine(m, id, data, color, width = 2, dash) {
  m.addSource(id, {type: 'geojson', data});
  m.addLayer({id, type: 'line', source: id, paint: {'line-color': color, 'line-width': width, ...(dash ? {'line-dasharray': dash} : {})}});
}
function recFill(m, id, data, color, opacity) {
  m.addSource(id, {type: 'geojson', data});
  m.addLayer({id: id + '-f', type: 'fill', source: id, paint: {'fill-color': color, 'fill-opacity': opacity}});
  m.addLayer({id: id + '-l', type: 'line', source: id, paint: {'line-color': color, 'line-width': 2}});
}
function recLabel(m, id, features, color = '#ffffff', size = 13) {
  m.addSource(id, {type: 'geojson', data: {type: 'FeatureCollection', features}});
  m.addLayer({id, type: 'symbol', source: id, layout: {'text-field': ['get', 't'], 'text-font': ['Open Sans Bold'], 'text-size': size, 'text-allow-overlap': true},
    paint: {'text-color': color, 'text-halo-color': '#111', 'text-halo-width': 1.6}});
}
const centroid = rings => { const r = rings[0]; let x = 0, y = 0; r.forEach(p => { x += p[0]; y += p[1]; }); return [x / r.length, y / r.length]; };

/* ------------------------------------------------------------- desk home --- */
async function recordsView(sub, ...rest) {
  if (RECMAP) { try { RECMAP.remove(); } catch (e) {} RECMAP = null; }
  if (sub === 'tract') return recTract(...rest);
  if (sub === 'doc') return recDoc(...rest);
  if (sub === 'advanced') return recAdvanced();
  if (sub === 'archive') return recArchive(...rest);
  return recHome(sub);
}

function recHeader(kicker, title, sub, right = '') {
  return `<div class="rec-head"><div><div class="rec-kicker">${esc(kicker)}</div><h1>${title}</h1><div class="sub">${sub}</div></div><div class="row">${right}</div></div>`;
}

async function recHome(tab) {
  tab = tab || REC.last.tab || 'abstract'; if (tab === 'wells' && recDev()) tab = 'abstract';
  const v = $('#view');
  const TABS = [['abstract', 'Abstract & survey'], ['parcel', 'Parcel or account'], ['party', 'Owner or party'], ['instrument', 'Instrument'], ['wells', 'Wells (API)']].filter(([k]) => k !== 'wells' || !recDev());
  const L = REC.last;
  const county = `<div><label for="rcCounty">County</label><input id="rcCounty" list="rcCounties" value="${esc(L.county || 'Travis')}"></div>`;
  const forms = {
    abstract: `${county}<div><label for="rcAbs">Abstract</label><input id="rcAbs" value="${esc(L.abstract || '')}" placeholder="number"></div><div><label for="rcSur">Survey</label><input id="rcSur" value="${esc(L.survey || '')}" placeholder="name"></div><div><label for="rcBlk">Block</label><input id="rcBlk" value="${esc(L.block || '')}" placeholder="block"></div><div><label for="rcSec">Section</label><input id="rcSec" value="${esc(L.section || '')}" placeholder="section"></div>`,
    parcel: `${county}<div style="grid-column:span 3"><label for="rcApn">Appraisal account or GEO ID</label><input id="rcApn" value="${esc(L.apn || '')}" placeholder="0456180304"></div>`,
    party: `${county}<div style="grid-column:span 3"><label for="rcParty">Grantor or grantee on a recorded instrument</label><input id="rcParty"${pvBox} value="${esc(L.party || '')}"></div>`,
    instrument: `${county}<div><label for="rcVol">Volume</label><input id="rcVol"></div><div><label for="rcPg">Page</label><input id="rcPg"></div><div><label for="rcInst">Instrument no.</label><input id="rcInst"></div>`,
    wells: `<div style="grid-column:span 2"><label for="rcApi">API number</label><input id="rcApi" value="${esc(L.api || '')}" placeholder="42-329-37813"></div>`,
  };
  v.innerHTML = recHeader('Land records', 'Find the abstract. Know what is recorded against it.',
      recDev() ? 'Every Texas tract sits in an original survey. Name the abstract, the survey, the block and section, an account or a party, and Acre finds the land and the instruments recorded against it.' :
      'Every Texas tract sits in an original survey. Name the abstract, the survey, the block and section, an account, a party or a well, and Acre finds the land, the instruments and the wells on it.',
      `<a class="ul" href="#/records/advanced">Advanced search →</a> <a class="ul" href="#/records/archive/Martin">Martin delivered archive →</a>`) +
    `<div class="rec-stats" id="rcStats">${'<div class="rec-stat"><b>…</b><span>&nbsp;</span></div>'.repeat(5)}</div>
     <div class="card"><div class="rec-tabs" role="tablist">${TABS.map(([k, t]) => `<a href="#/records/${k}" class="${k === tab ? 'on' : ''}" role="tab" aria-selected="${k === tab}">${t}</a>`).join('')}</div>
     <form id="rcForm" class="rec-search">${forms[tab] || forms.abstract}<div><button class="pri" type="submit" style="width:100%">Find</button></div></form>
     <datalist id="rcCounties"></datalist></div>
     <div id="rcOut" style="margin-top:14px"></div>`;
  api('/api/records/stats', {quiet: true}).then(s => {
    $('#rcStats').innerHTML = [[fmt(s.counties), 'counties covered'], [fmt(s.surveys_mapped), 'original surveys mapped ' + src('glo', 'GLO·RRC')],
      ...(recDev() ? [] : [[fmt(s.wells_located), 'wells located ' + src('rrc', 'RRC')]]), [fmt(s.parcels_mapped), 'parcels analysed ' + src('acre', 'Acre')],
      (s.clerk_counties || []).length ? [fmt(s.clerk_counties.length), `counties with clerk records loaded ${src('clerk', 'Clerk')}`] : ['0 <span style="font-size:15px" class="mute">of 254</span>', `county clerk indexes loaded ${src('clerk', 'Clerk')}<br><span class="small">a labelled sample set shows the desk meanwhile</span>`]]
      .map(([b, t]) => `<div class="rec-stat"><b>${b}</b><span>${t}</span></div>`).join('');
  }).catch(() => {});
  api('/api/records/counties', {quiet: true}).then(r => { $('#rcCounties').innerHTML = (r.counties || []).map(n => `<option value="${esc(n)}">`).join(''); }).catch(() => {});
  $('#rcForm').onsubmit = async e => {
    e.preventDefault();
    const val = id => ($('#' + id) ? $('#' + id).value.trim() : '');
    const c = val('rcCounty');
    REC.last = {...REC.last, tab, county: c || REC.last.county, abstract: val('rcAbs'), survey: val('rcSur'), block: val('rcBlk'), section: val('rcSec'), apn: val('rcApn'), party: val('rcParty'), api: val('rcApi')};
    store.set('rec.last', REC.last);
    const out = recOwn('#rcOut'); out.innerHTML = '<p class="mute">Searching…</p>';
    if (tab === 'parcel') { location.hash = recHash(c, val('rcApn')); return; }
    try {
      if (tab === 'wells') return await recApiLookup(val('rcApi'), out);
      if (tab === 'party' || tab === 'instrument') {
        const r = await api('/api/records/search', {body: {county: c, party: val('rcParty'), volume: val('rcVol'), page: val('rcPg'), inst: val('rcInst'), search_in: ['documents'], sample: Object.keys(REC.sample).some(k => k.startsWith(c + '|'))}, read: true});
        const hid = recHid(r, 'documents');
        out.innerHTML = `<div class="card">${r.documents.length ? recDocTable(r.documents, {compact: true}) + recLeft(hid) : hid ? `<p>${fmt(hid)} recorded instrument${hid === 1 ? ' answers' : 's answer'} that and ${hid === 1 ? 'is' : 'are'} ${NOT_SHOWN}.</p>` : `<p>No recorded instrument in the loaded clerk records names that. ${src('clerk', 'Clerk')}</p><p class="small mute">Party search reads the county clerk's index rows Acre holds — not the appraisal roll. No clerk records are loaded for ${esc(c)} County yet.</p>`}</div>`;
        return;
      }
      const qs = new URLSearchParams({county: c}); ['abstract', 'survey', 'block', 'section'].forEach(k => { if (REC.last[k]) qs.set(k, REC.last[k]); });
      const r = await api('/api/records/surveys?' + qs);
      if (out.isConnected) recSurveyResult(r, out, c);
    } catch (err) { out.innerHTML = recFailed(err); }
  };
}
/* A search draws into a place of its own, so that one that answers after the next was asked draws nowhere; and one that
   fails says why, where it would stand at "Searching…". */
function recOwn(at) { const d = document.createElement('div'); $(at).replaceChildren(d); return d; }
function recFailed(err) { return `<div class="card"><p class="warn small" style="margin:0">Not searched: ${esc(err.message)}</p></div>`; }

async function recApiLookup(apiNo, out) {
  out.innerHTML = '<p class="mute">Asking the Railroad Commission…</p>';
  const r = await api('/api/records/well?api=' + encodeURIComponent(apiNo)); if (!out.isConnected) return;
  if (!r.well) { out.innerHTML = `<div class="card">${esc(r.why || 'Nothing came back for that API number.')}</div>`; return; }
  const w = r.well, s = w.survey || {};
  out.innerHTML = `<div class="card"><h2 style="margin-top:0">${esc(r.api10)} ${src('rrc', 'RRC')}</h2><div class="kv">
    <div>Operator</div><div>${esc(w.operator || '—')}</div><div>Lease · well</div><div>${pvLease(w.lease || '—')} · ${esc(w.well_no || '')}</div>
    <div>Fields</div><div>${(w.fields || []).map(f => `${esc(f.field)}${f.depth_ft ? ` <span class="mute">at ${fmt(f.depth_ft)} ft</span>` : ''}`).join('<br>') || '—'}</div>
    <div>Spud · completed</div><div>${esc(w.spud || '—')} · ${esc(w.completed || '—')}</div><div>Survey</div><div>${esc([s.section && 'Section ' + s.section, s.block && 'Block ' + s.block, s.survey, s.abstract && 'A-' + s.abstract, s.county && s.county + ' County'].filter(Boolean).join(', ') || '—')}</div></div>
    ${s.county ? `<div class="row" style="margin-top:10px"><button class="pri sm" id="rcGoSurvey">Find this survey →</button></div>` : ''}</div>`;
  if ($('#rcGoSurvey')) $('#rcGoSurvey').onclick = () => { REC.last = {...REC.last, tab: 'abstract', county: s.county, abstract: s.abstract, block: s.block, section: s.section, survey: ''}; store.set('rec.last', REC.last); location.hash = '#/records/abstract'; setTimeout(() => $('#rcForm') && $('#rcForm').requestSubmit(), 400); };
}

async function recSurveyResult(r, out, county) {
  if (!r.surveys || !r.surveys.length) { out.innerHTML = `<div class="card">${esc(r.why || 'No survey answers that in ' + county + ' County.')}</div>`; return; }
  const s0 = r.surveys[0], ps = r.parcels || [];
  const inIdx = ps.filter(p => p.apn);
  out.innerHTML = `<div class="rec-split"><div><div id="rcMap" class="rec-map"></div><div class="small mute" style="margin-top:6px">Survey outline: the GLO's original surveys as the RRC maps them ${src('glo', 'GLO·RRC')} · parcels: TxGIO StratMap ${src('cad', 'CAD')}. A drawn outline is not a boundary survey.</div></div>
    <div class="grid" style="gap:12px">
      <div class="card" id="rcAbsCard"><div class="up">Abstract${r.surveys.length > 1 ? 's' : ''} (${r.surveys.length})</div>
        ${r.surveys.slice(0, 6).map((s, i) => `<div class="row" style="padding:8px 0;border-bottom:1px solid var(--line2)"><div><b style="font-size:16px">${esc(s.abstract)}</b> ${i === 0 ? mlab('EXACT') : ''}<div class="small">${esc(s.label)}</div></div><div class="right n">${fmt(s.acres)} ac</div></div>`).join('')}</div>
      <div class="card" id="rcParcels"><div class="row"><div class="up">Parcels drawn in ${esc(s0.abstract)}${r.parcels_error ? '' : ` (${ps.length})`}</div><span class="right small mute">${r.parcels_error ? '' : `${inIdx.length} in the Acre index`}</span></div>${r.parcels_error ? `<p class="small warn">Not read: ${esc(r.parcels_error)}</p>` : ''}
        <div class="tbl" style="max-height:300px;overflow:auto"><table><thead><tr><th>Account</th><th class="n">Acres in survey</th><th class="n">Share</th><th></th></tr></thead><tbody>
        ${ps.slice(0, 40).map(p => `<tr class="${p.apn ? 'click' : ''}" ${p.apn ? `data-c="${esc(county)}" data-a="${esc(p.apn)}"` : ''}><td class="mono">${esc(p.geo_id || p.prop_id)}</td><td class="n">${fmt(p.acres_in, 1)}</td><td class="n">${Math.round(p.share_in * 100)}%</td><td>${p.apn ? '<a>Open →</a>' : ''}</td></tr>`).join('')}
        </tbody></table></div></div></div></div>`;
  out.querySelectorAll('tr.click').forEach(tr => tr.onclick = () => location.hash = recHash(tr.dataset.c, tr.dataset.a));
  const m = await recMap('rcMap', recBounds(s0.rings));
  recFill(m, 'parc', {type: 'FeatureCollection', features: ps.filter(p => !p.apn).map(p => ({type: 'Feature', geometry: recRings(p.rings)}))}, '#e8eef2', 0.06);
  recFill(m, 'idx', {type: 'FeatureCollection', features: inIdx.map(p => ({type: 'Feature', geometry: recRings(p.rings), properties: {apn: p.apn}}))}, '#4fd1c5', 0.30);
  recLine(m, 'svy', {type: 'FeatureCollection', features: r.surveys.slice(0, 6).map(s => ({type: 'Feature', geometry: recRings(s.rings)}))}, '#ff4d3d', 3.2);
  recLabel(m, 'svyl', [{type: 'Feature', geometry: {type: 'Point', coordinates: centroid(s0.rings)}, properties: {t: s0.abstract}}], '#ffffff', 22);
  m.on('click', 'idx-f', e => { const a = e.features[0].properties.apn; location.hash = recHash(county, a); });
  m.on('mouseenter', 'idx-f', () => m.getCanvas().style.cursor = 'pointer'); m.on('mouseleave', 'idx-f', () => m.getCanvas().style.cursor = '');
}

/* -------------------------------------------------------- advanced search --- */
// what a search of the desk asks for, in words: the name it is saved under and the line it is listed by
const recAsked = p => [p.abstract && 'A-' + p.abstract, p.survey, p.block && 'Blk ' + p.block, p.section && 'Sec ' + p.section,
  (p.acres_min || p.acres_max) && `${p.acres_min || 0}${p.acres_max ? '–' + p.acres_max : '+'} acres`, p.apn && 'account ' + p.apn,
  p.grantor && 'from ' + p.grantor, p.grantee && 'to ' + p.grantee, p.party && 'party ' + p.party, p.term && `“${p.term}” in the index`, p.text && `“${p.text}” in the documents`,
  p.volume && 'vol. ' + p.volume, p.page && 'p. ' + p.page, p.inst && 'inst. ' + p.inst, p.film && 'film ' + p.film, (p.doc_types || []).join(' or '),
  (p.recorded_from || p.recorded_to) && `recorded ${p.recorded_from || '…'} to ${p.recorded_to || '…'}`, p.rrc_lease && 'lease ' + p.rrc_lease, p.api && 'API ' + p.api, p.operator, p.field,
  (p.completed_from || p.completed_to) && `completed ${p.completed_from || '…'} to ${p.completed_to || '…'}`].filter(Boolean).join(', ') || 'the whole county';

const pvAsked = p => pvNames([p.grantor, p.grantee, p.party, p.rrc_lease, p.operator,
  ...`${p.term || ''} ${p.text || ''}`.split(/[^A-Za-z'.]+/).filter(x => !TITLE_WORDS.test(x))].filter(Boolean))(recAsked(p));

async function recAdvanced() {
  const v = $('#view');
  const L = store.get('rec.adv', {county: 'Midland', block: '41 T1S', section: '13', operator: '', field: ''});
  const f = (id, label, tag, ph = '', wide = false) => `<div class="${wide ? 'wide' : ''}"><label for="ra_${id}">${label} ${tag}</label><input id="ra_${id}"${/^(grantor|grantee|party|term|text|rrc_lease|operator)$/.test(id) ? pvBox : ''} value="${esc(L[id] || '')}" placeholder="${esc(ph)}"></div>`;
  const G = src('glo', 'GLO·RRC'), C = src('cad', 'CAD'), K = src('clerk', 'Clerk'), R = src('rrc', 'RRC'), A = src('acre', 'Acre');
  const dev = recDev();
  const types = ['Deed', 'Release', 'Easement', 'Plat', ...(dev ? [] : ['Oil and gas lease', 'Pooling']), 'Lien', 'Probate', 'Assignment'];
  v.innerHTML = recHeader('Land records', 'Advanced search', 'Every field is optional except the county. The tag beside each field says where its answer comes from.',
      `<a class="ul" href="#/records">← Land records</a>`) +
    `<form id="raForm"><div class="card" style="margin-bottom:12px"><div class="row"><b>Search in</b>
      ${[['abstracts', 'Abstracts and surveys'], ['parcels', 'Parcels'], ['documents', 'Documents'], ...(dev ? [] : [['wells', 'Wells']])].map(([k, t]) => `<label class="chip on" style="cursor:pointer"><input type="checkbox" class="raIn" value="${k}" checked style="margin-right:5px">${t}</label>`).join('')}
      <span class="right"></span><button class="pri" type="submit">Search</button><button type="button" id="raSave">Save this search</button></div>
      <div class="row" style="margin-top:8px"><label class="small"><input type="checkbox" id="ra_sample" ${L.sample ? 'checked' : ''}> include the sample instrument set where no clerk records are loaded</label><span id="raCount" class="mono right" style="font-size:15px"></span></div></div>
    <div class="rec-adv">
      <div class="rec-group"><h3>Abstract &amp; survey</h3><div class="rec-fields">${f('county', 'County', '', 'Midland', true)}${f('abstract', 'Abstract number', G)}${f('survey', 'Survey or subdivision', G)}${f('block', 'Block', G)}${f('section', 'Section', G)}${f('acres_min', 'Acres from', C)}${f('acres_max', 'Acres to', C)}</div></div>
      <div class="rec-group"><h3>Parcel &amp; owner</h3><div class="rec-fields">${f('apn', 'Appraisal account or GEO ID', C, '', true)}<div class="wide small mute">Street address: use Find a parcel. The appraisal roll's owner and address stay with the district's file; owner search below reads recorded instruments.</div></div></div>
      <div class="rec-group"><h3>Names &amp; text</h3><div class="rec-fields">${f('grantor', 'Grantor', K)}${f('grantee', 'Grantee', K)}${f('party', 'Party, either side', K, '', true)}${f('term', 'Any term in the index', K, '', true)}${f('text', 'Words inside the documents', A, 'read by OCR', true)}</div></div>
      <div class="rec-group"><h3>Instrument &amp; recording</h3><div class="rec-fields">${f('volume', 'Volume', K)}${f('page', 'Page', K)}${f('inst', 'Instrument no.', K)}${f('film', 'Film code', K)}
        <div class="wide"><label>Document type ${K}</label><div>${types.map(t => `<label class="chip" style="cursor:pointer"><input type="checkbox" class="raType" value="${esc(t)}" ${(L.doc_types || []).includes(t) ? 'checked' : ''} style="margin-right:4px">${esc(t)}</label>`).join('')}</div></div>
        ${f('recorded_from', 'Recorded from', K, 'YYYY-MM-DD')}${f('recorded_to', 'Recorded to', K, 'YYYY-MM-DD')}</div></div>
      ${dev ? '' : `<div class="rec-group"><h3>Oil &amp; gas</h3><div class="rec-fields">${f('rrc_lease', 'RRC lease name', R)}${f('api', 'API number', R)}${f('operator', 'Operator', R)}${f('field', 'Field or reservoir', R)}${f('completed_from', 'Completed from', R, 'YYYY-MM-DD')}${f('completed_to', 'Completed to', R, 'YYYY-MM-DD')}</div></div>`}
    </div>
    </form>
    <div id="raOut" style="margin-top:14px"></div><div id="raList" style="margin-top:14px"></div>`;
  const read = () => { const o = {}; v.querySelectorAll('input[id^=ra_]').forEach(i => { o[i.id.slice(3)] = i.type === 'checkbox' ? i.checked : i.value.trim(); });
    o.search_in = [...v.querySelectorAll('.raIn:checked')].map(i => i.value); o.doc_types = [...v.querySelectorAll('.raType:checked')].map(i => i.value); return o; };
  v.querySelectorAll('.raIn').forEach(i => i.onchange = () => i.parentElement.classList.toggle('on', i.checked));
  const write = p => { v.querySelectorAll('input[id^=ra_]').forEach(i => { const x = p[i.id.slice(3)]; if (i.type === 'checkbox') i.checked = !!x; else i.value = x || ''; });
    v.querySelectorAll('.raIn').forEach(i => { i.checked = (p.search_in || [i.value]).includes(i.value); i.onchange(); }); v.querySelectorAll('.raType').forEach(i => { i.checked = (p.doc_types || []).includes(i.value); }); };
  const list = async () => { const out = recOwn('#raList'); let r;
    try { r = await api('/api/records/searches', {quiet: true}); } catch (err) { out.innerHTML = `<p class="small warn">The saved searches were not read: ${esc(err.message)}</p>`; return; }
    const rows = r.searches.filter(x => x.params && x.params.county), hid = recHid(r, 'searches'); if (!rows.length && !hid) return;
    out.innerHTML = `<div class="card"><div class="up">Saved searches</div>${rows.map((x, n) => { const p = x.params;
      return `<div class="row" style="padding:6px 0;border-bottom:1px solid var(--line2)"><span>${esc(p.county)} — ${pvAsked(p)}</span><span class="right small mute">${day(x.created)}</span><button type="button" class="sm raRun" data-n="${n}">Run</button></div>`; }).join('')}${recLeft(hid, 'search', 'searches')}</div>`;
    out.querySelectorAll('.raRun').forEach(b => b.onclick = () => { write(rows[+b.dataset.n].params); $('#raForm').requestSubmit(); $('#raForm').scrollIntoView(); }); };
  $('#raSave').onclick = press(async () => { const p = read(); const r = await api('/api/records/searches', {body: {name: `${p.county} — ${recAsked(p)}`, params: p}}); toast(PRIV ? 'Saved' : `Saved: ${r.name}`); if (v.contains($('#raList'))) list(); });
  $('#raForm').onsubmit = async e => {
    e.preventDefault(); const p = read(); store.set('rec.adv', p);
    const out = recOwn('#raOut'); $('#raCount').textContent = 'Searching…'; let r;
    try { r = await api('/api/records/search', {body: p, read: true}); }
    catch (err) { if (out.isConnected) { $('#raCount').textContent = ''; out.innerHTML = recFailed(err); } return; }
    if (!out.isConnected) return;
    const c = r.counts; const plural = (n, w) => `${fmt(n)} ${w}${n === 1 ? '' : 's'}`;
    $('#raCount').innerHTML = `${plural(c.abstracts, 'abstract')} · ${plural(c.parcels, 'parcel')} · ${plural(c.documents, 'document')}${dev ? '' : ` · ${plural(c.wells, 'well')}`} match`;
    const inIdx = (r.parcels || []).filter(x => x.apn);
    out.innerHTML = (r.notes || []).map(t => `<p class="small warn">${esc(t)}</p>`).join('') + (r.sample && c.documents ? `<div class="rec-sample"><b>SAMPLE INSTRUMENTS</b> — no clerk records are loaded for ${esc(p.county)} County; the documents below are a fictitious set that shows the desk. They are not this tract's record.</div>` : '') +
      `${inIdx.length ? `<div class="row" style="margin:0 0 12px"><a class="pri" style="padding:8px 14px;border-radius:4px;background:var(--rec);color:var(--rec-ink)" id="raOpen" href="${recHash(p.county, inIdx[0].apn)}">Open ${esc(inIdx[0].abstract || 'the tract')} and see its ${fmt(c.documents)} documents →</a></div>` : ''}
      <div class="grid g2">
      <div class="card"><div class="up">Abstracts (${c.abstracts})</div>${(r.abstracts || []).map(s => `<div class="row" style="padding:6px 0;border-bottom:1px solid var(--line2)"><b>${esc(s.abstract)}</b><span class="small">${esc(s.label)}</span><span class="right n">${fmt(s.acres)} ac</span></div>`).join('') || '<p class="mute small">none</p>'}
        <div class="up" style="margin-top:12px">Parcels (${c.parcels})</div>${(r.parcels || []).slice(0, 12).map(x => `<div class="row" style="padding:6px 0;border-bottom:1px solid var(--line2)"><span class="mono">${esc(x.geo_id || x.prop_id)}</span><span class="small mute">${fmt(x.acres_in, 1)} ac in ${esc(x.abstract || '')}</span>${x.apn ? `<a class="right" href="${recHash(p.county, x.apn)}">Open the tract →</a>` : ''}</div>`).join('') || '<p class="mute small">none</p>'}</div>
      <div class="card"><div class="up">Documents (${c.documents})</div>${c.documents ? recDocTable(r.documents.slice(0, 14), {compact: true}) : recHid(r, 'documents') ? '' : '<p class="mute small">none</p>'}${recLeft(recHid(r, 'documents'))}
        ${dev ? '' : `<div class="up" style="margin-top:12px">Wells (${c.wells})</div>${(r.wells || []).slice(0, 10).map(w => `<div class="row small" style="padding:5px 0;border-bottom:1px solid var(--line2)"><span class="mono">${esc(w.api10)}</span><span>${esc(w.operator || '')}</span><span class="right mute">${esc((w.fields || []).map(f => f.field).join(', '))}</span></div>`).join('') || '<p class="mute small">none</p>'}`}</div></div>
`;
    if (p.sample && inIdx.length) { REC.sample[recKey(p.county, inIdx[0].apn)] = true; store.set('rec.sample', REC.sample); }
  };
  list();
}

function recDocTable(rows, o = {}) {
  return `<div class="tbl"><table class="rec-doc"><thead><tr>${o.select ? '<th></th>' : ''}<th class="n">#</th><th>Instrument</th><th>Grantor → grantee</th><th>Filed</th><th>Vol/Pg or Inst.</th>${o.compact ? '' : '<th class="n">Pages</th>'}<th>Match</th>${o.compact ? '' : '<th class="n">Copy</th><th></th>'}</tr></thead><tbody>
    ${rows.map(r => `<tr data-id="${esc(r.id)}">${o.select ? `<td><input type="checkbox" class="rdSel" value="${esc(r.id)}" aria-label="select #${r.no}"></td>` : ''}<td class="n">${r.no}</td>
      <td><span class="dot k-${esc(r.class)}"></span>${esc(r.type)}${r.sample ? ' <span class="rec-src acre">sample</span>' : ''}</td><td>${parties(r)}</td><td class="mono small">${esc(r.filed || '')}</td><td class="mono small">${r.book && r.book !== 'OPR' && r.volume ? `${esc(r.book)} ` : ''}${esc(r.ref || '')}</td>
      ${o.compact ? '' : `<td class="n">${r.pages || '—'}</td>`}<td>${mlab(r.match)}</td>
      ${o.compact ? '' : `<td class="n small">$${fmt((r.pages || 1) * 1, 2)}</td><td>${(o.scans || {})[r.inst] ? `<a class="ul" href="#/records/archive/${encodeURIComponent(o.county_name || '')}/doc/${encodeURIComponent(o.scans[r.inst])}">Scan →</a>` : r.readable ? `<a class="rdOpen" href="#/records/doc/${encodeURIComponent(o.county_name || '')}/${encodeURIComponent(o.apn || '')}/${esc(r.id)}">Preview</a>` : '<span class="small mute">index only</span>'}</td>`}</tr>`).join('')}
    </tbody></table></div>`;
}

/* The clerk's probate index and district civil index, tied to the tract by a name in its chain or the roll owner. */
function recSideRecords(d) {
  const p = d.probate || [], c = d.court || [];
  if (!p.length && !c.length) return '';
  const why = r => `<span class="small mute">${pvNames([r.name, r.plaintiff, r.defendant].filter(Boolean))(r.match_why || '')}</span>`;
  const td = v => `<td class="mono small">${esc(v || '')}</td>`;
  return `<div class="card" id="rdSide" style="margin-top:14px"><div class="up">Probate and court records tied by name</div>
    <p class="small mute">From the county clerk's probate index and district civil index. A cause is listed when a name on it is a party in this tract's chain or the owner on the roll — by name only, so a person should confirm it concerns this land. Guardianships and family cases are never listed.</p>
    ${p.length ? `<h4 style="margin:12px 0 6px">Probate (${p.length})</h4><div class="tbl"><table><thead><tr><th>Cause</th><th>Estate of</th><th>Kind</th><th>Filed</th><th>Order</th><th>Minutes vol-page</th><th>Why it is here</th></tr></thead><tbody>
      ${p.map(r => `<tr>${td(r.cause)}<td>${pv(r.name)}</td><td>${esc(r.kind || '')}</td>${td(r.filed)}${td(r.order)}${td(r.minutes)}<td>${why(r)}</td></tr>`).join('')}</tbody></table></div>` : ''}
    ${c.length ? `<h4 style="margin:12px 0 6px">District court — land suits (${c.length})</h4><div class="tbl"><table><thead><tr><th>Cause</th><th>Plaintiff v. defendant</th><th>Suit</th><th>Filed</th><th>Disposition</th><th>Minutes vol-page</th><th>Why it is here</th></tr></thead><tbody>
      ${c.map(r => `<tr>${td(r.cause)}<td>${pv(r.plaintiff || '')}${r.defendant ? ` <span class="mute">v.</span> ${pv(r.defendant)}` : ''}</td><td>${esc(r.suit_type || '')}</td>${td(r.filed)}<td class="small">${esc(r.disposition || '')}</td>${td(r.minutes)}<td>${why(r)}</td></tr>`).join('')}</tbody></table></div>` : ''}
  </div>`;
}

/* ------------------------------------------------------------------ water --- */
const USE_COL = {'Domestic': '#5ec8f2', 'Irrigation': '#3f8cff', 'Public Supply': '#c58cff', 'Stock': '#7fe0b0', 'Industrial': '#f2b33d', 'Rig Supply': '#e0574c', 'Fracking Supply': '#ff8a80'};
async function recWater(h, county, apn, body) {
  body.innerHTML = '<p class="mute">Reading the drillers’ reports and the water records…</p>';
  const z = await api(`${recPath(county, apn)}/water?radius=2`);
  const s = z.summary || {}, a = z.availability || {groups: []}, pv = {...(a.provider || {})};
  ['water_ccn', 'sewer_ccn'].forEach(k => { if (/^(NONE|NULL)?$/i.test(String(pv[k] || '').trim())) pv[k] = null; else { pv[k + '_n'] = eachOf(pv[k]).length; pv[k] = bothSaid(pv[k], '|'); } });
  // where two certificated areas overlap the share is of both together
  const pct = (v, n) => v == null ? '' : ` · ${Math.round(v * 100)}% of the tract${n > 1 ? ' between them' : ''}`;
  const ft = v => v == null ? '—' : `${fmt(v)} ft`;
  const uses = Object.entries(s.by_use || {}).sort((x, y) => y[1] - x[1]);
  body.innerHTML = `<div class="tiles" id="wtTiles" style="grid-template-columns:repeat(6,1fr)">
      <div class="tile"><span class="small mute">Water provider ${src('cad', 'PUC CCN')}</span><b style="font-size:16px;line-height:1.3">${esc(pv.water_ccn ? nameCase(pv.water_ccn) : 'No water CCN')}</b><span class="small mute">${pv.water_ccn ? pct(pv.water_ccn_share, pv.water_ccn_n).slice(3) : 'a well, or a provider to ask'}</span></div>
      <div class="tile"><span class="small mute">Sewer provider ${src('cad', 'PUC CCN')}</span><b style="font-size:16px;line-height:1.3">${esc(pv.sewer_ccn ? nameCase(pv.sewer_ccn) : 'No sewer CCN')}</b><span class="small mute">${pv.sewer_ccn ? pct(pv.sewer_ccn_share, pv.sewer_ccn_n).slice(3) : 'septic or a package plant'}</span></div>
      <div class="tile"><span class="small mute">Supply wells within ${z.radius_mi == null ? 2 : z.radius_mi} mi ${src('glo', 'TWDB')}</span><b>${fmt(s.supply_wells)}</b><span class="small mute">${fmt(s.on_tract)} on the tract</span></div>
      <div class="tile"><span class="small mute">Water found at (median)</span><b>${ft(s.median_level_ft)}</b><span class="small mute">below surface, while drilling · ${fmt(s.with_level)} reports</span></div>
      <div class="tile"><span class="small mute">Well depth (median)</span><b>${ft(s.median_depth_ft)}</b><span class="small mute">${s.first_year ? `drilled ${s.first_year}–${s.last_year}` : ''}</span></div>
      <div class="tile"><span class="small mute">Yield reported (median)</span><b>${s.median_yield_gpm == null ? '—' : fmt(s.median_yield_gpm, s.median_yield_gpm < 10 ? 1 : 0) + ' gpm'}</b><span class="small mute">${fmt(s.with_yield)} tests · ${fmt(s.pump_tests)} pumping tests</span></div></div>
    <div class="rec-split"><div><div id="wtMap" class="rec-map short"></div>
      <div class="small mute" id="wtLegend" style="margin-top:6px">${uses.map(([u, n]) => `<span class="dot" style="background:${USE_COL[u] || '#c9ced3'}"></span>${esc(u)} ${n} `).join(' ')} <span class="dot" style="background:#4fd1c5;margin-left:8px"></span>tract · ${fmt(s.other_holes_n)} soil borings, monitor and test holes left out</div>
      <div class="card" id="wtChart" style="margin-top:12px"><div class="row"><h2 style="margin:0">What drillers found</h2><span class="right small mute">depth to water while drilling, by year · dot size is the yield reported</span></div>${wtChart(z.wells || [])}</div></div>
      <div class="grid" style="gap:12px" id="wtAvail"><div class="row"><h2 style="margin:0">Water availability</h2><span class="right small mute">${esc(a.note || '')}</span></div>
        ${a.groups.map(g => `<div class="card wt-group" data-g="${esc(g.key)}"><div class="row"><div class="up">${esc(g.title)}</div><span class="right">${src('glo', g.source)}</span></div>
          ${g.items.map(i => `<details class="wt-item"><summary>${esc(i.head.length > 200 ? i.head.slice(0, 196).replace(/\s+\S*$/, '') + ' …' : i.head)}</summary><div class="small" style="margin-top:6px">${esc(i.text)}</div></details>`).join('')}</div>`).join('') || '<div class="card mute">No water lines are written for this parcel yet.</div>'}</div></div>
    <div class="card" id="wtWells" style="margin-top:14px"><div class="row"><h2 style="margin:0">Water wells on and around the tract (${z.wells ? fmt(z.wells.length) : 'not read'})</h2><span class="right">${src('glo', 'TWDB SDR')}</span></div>
      <div class="tbl" style="max-height:440px;overflow:auto;margin-top:8px"><table><thead><tr><th>Report</th><th>Use</th><th>Completed</th><th class="n">Depth</th><th class="n">Water level</th><th class="n">Yield</th><th>Water-bearing strata</th><th class="n">Distance</th></tr></thead><tbody>
      ${(z.wells || []).slice(0, 120).map(w => `<tr><td class="mono small">${esc(w.report)}</td><td class="small"><span class="dot" style="background:${USE_COL[w.use] || '#c9ced3'}"></span>${esc(w.use)}${w.plugged ? ' <span class="mute">(plugged)</span>' : ''}</td><td class="mono small" style="white-space:nowrap">${esc(w.completed || '—')}</td>
        <td class="n">${ft(w.depth_ft)}</td><td class="n">${w.level_ft == null ? '—' : fmt(w.level_ft) + ' ft'}</td><td class="n small">${w.yield_gpm == null ? '—' : fmt(w.yield_gpm, w.yield_gpm < 10 ? 1 : 0) + ' gpm'}${w.test ? `<br><span class="mute">${esc(w.test.toLowerCase())}</span>` : ''}</td>
        <td class="small">${esc(w.strata || '—')}</td><td class="n small">${w.on_tract ? '<b>on the tract</b>' : fmt(w.dist_mi, 1) + ' mi'}</td></tr>`).join('')}</tbody></table></div>
      <p class="small mute" id="wtBasis" style="margin-bottom:0"><b>What backs this view.</b> ${esc(z.basis || z.why || '')} Source: ${esc(z.source || '')}.</p></div>`;
  const rings = z.tract_rings || ((h.surveys || [])[0] || {}).rings;
  if (!rings) return;
  const m = await recMap('wtMap', recBounds(rings));
  m.fitBounds(recBounds(rings), {padding: 90, duration: 0});
  recFill(m, 'tract', {type: 'Feature', geometry: recRings(rings)}, '#4fd1c5', 0.14);
  m.addSource('ww', {type: 'geojson', data: {type: 'FeatureCollection', features: (z.wells || []).map(w => ({type: 'Feature', geometry: {type: 'Point', coordinates: [w.lon, w.lat]}, properties: {c: USE_COL[w.use] || '#c9ced3', on: w.on_tract ? 1 : 0}}))}});
  m.addLayer({id: 'ww', type: 'circle', source: 'ww', paint: {'circle-radius': ['case', ['==', ['get', 'on'], 1], 6, 4], 'circle-color': ['get', 'c'], 'circle-stroke-color': '#0b1218', 'circle-stroke-width': 1.2}});
}

function wtChart(wells) {
  const pts = wells.filter(w => w.level_ft != null && w.completed);
  if (!pts.length) return '<p class="mute small">No report around the tract records a depth to water.</p>';
  const W = 640, H = 230, L = 52, R = 14, T = 12, B = 30;
  const ys = pts.map(w => +w.completed.slice(0, 4) + (+w.completed.slice(5, 7) - 1) / 12);
  const x0 = Math.floor(Math.min(...ys) / 5) * 5, x1 = Math.ceil((Math.max(...ys) + 0.01) / 5) * 5;
  const lv = pts.map(w => w.level_ft); const top = Math.max(50, Math.ceil(Math.max(...lv) / 100) * 100);
  const X = y => L + (y - x0) / (x1 - x0) * (W - L - R), Y = v => T + v / top * (H - T - B);
  const ticks = [0, top / 4, top / 2, 3 * top / 4, top];
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="depth to water by year">
    ${ticks.map(v => `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line2)"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end" font-size="10" fill="var(--mute)">${fmt(v)} ft</text>`).join('')}
    ${Array.from({length: (x1 - x0) / 5 + 1}, (_, i) => x0 + i * 5).map(y => `<text x="${X(y)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="var(--mute)">${y}</text>`).join('')}
    ${pts.map((w, i) => `<circle cx="${X(ys[i]).toFixed(1)}" cy="${Y(w.level_ft).toFixed(1)}" r="${(2.5 + Math.min(7, Math.sqrt(w.yield_gpm || 0) / 1.6)).toFixed(1)}" fill="${USE_COL[w.use] || '#c9ced3'}" fill-opacity=".75" stroke="var(--panel)" stroke-width=".8"><title>${esc(w.report)} · ${esc(w.use)} · ${fmt(w.level_ft)} ft · ${w.yield_gpm == null ? 'no yield' : fmt(w.yield_gpm) + ' gpm'}</title></circle>`).join('')}
  </svg>`;
}

/* ------------------------------------------------------------------ tract --- */
async function recTract(county, apn, tab = 'overview') {
  const v = $('#view');
  const h = await api(recPath(county, apn) + recQS(county, apn));
  const s0 = (h.surveys || [])[0];
  const w = h.wells || {};
  const TABS = [['overview', 'Overview'], ...(h.dossier ? [['research', 'Research package']] : []), ['water', 'Water'], ['documents', `Documents<span class="ct">${h.documents ?? ''}</span>`], ['analysis', 'Analysis'], ['zones', 'Pay zones &amp; wells'], ['runsheet', 'Runsheet']];
  v.innerHTML = recHeader(`Matched tract · ${h.county} County`, `${esc(h.survey_label || 'Account ' + apn)}`,
      `Account <span class="mono">${esc(apn)}</span> · ${fmt(h.acres, 1)} ${h.dossier ? 'legal acres on the appraisal roll' : 'acres'}${h.dsl_score != null && !h.dossier ? ` · develop-and-sell-lots score <b>${fmt(h.dsl_score, 1)}</b>` : ''} · ${fmt(w.on_tract)} well${w.on_tract === 1 ? '' : 's'} on the tract ${src('rrc', 'RRC')}`,
      `<a class="ul" href="${siteHash(h.county, apn)}">Site page →</a>`) +
    (h.source === 'sample' ? `<div class="rec-sample"><b>SAMPLE INSTRUMENTS</b> — no clerk records are loaded for ${esc(h.county)} County yet. The instruments on this tract are a fictitious set, watermarked and labelled, that shows how the desk works. They are not this tract's title. Surveys, parcels and wells are real. <a href="#" id="rcSampleOff">Hide the sample</a></div>` : '') +
    (h.surveys_error ? `<p class="small" id="rcSilent">The surveys that this tract lies in could not be read: ${esc(h.surveys_error)}. Open the page again in a few minutes.</p>` : '') +
    `<nav class="rec-tabs">${TABS.map(([k, t]) => `<a href="${recHash(county, apn, k)}" class="${k === tab ? 'on' : ''}">${t}</a>`).join('')}</nav><div id="rcBody"></div>`;
  if ($('#rcSampleOff')) $('#rcSampleOff').onclick = e => { e.preventDefault(); delete REC.sample[recKey(county, apn)]; store.set('rec.sample', REC.sample); route(); };
  const body = $('#rcBody');
  if (tab === 'water') return recWater(h, county, apn, body);
  if (tab === 'documents') return recDocuments(h, county, apn, body);
  if (tab === 'research' && h.dossier) return recResearch(h, county, apn, body);
  if (tab === 'analysis') return recAnalysis(h, county, apn, body);
  if (tab === 'zones') return recZones(h, county, apn, body);
  if (tab === 'runsheet') return recRunsheet(h, county, apn, body);
  return recOverview(h, county, apn, body);
}

function recNoDocs(h, county, apn) {
  if (h.documents === null) return `<p id="rcUnmatched">Clerk records are loaded for ${esc(h.county)} County. They are matched to a tract by its surveys, so this tract's are not told apart until the map of the surveys answers.</p>`;
  const hid = recHid(h, 'instruments');
  if (hid) return `<p>${fmt(hid)} instrument${hid === 1 ? ' is' : 's are'} on file for this tract and ${NOT_SHOWN}.</p>`;
  return `<p>No clerk records are loaded for ${esc(h.county)} County yet. ${src('clerk', 'Clerk')} When the county's index is loaded, every instrument whose legal description names ${esc(h.survey_label || 'this tract')} lands here, matched and labelled.</p>
    ${h.sample_available ? `<p><button class="pri" id="rcSampleOn">Show the sample instrument set</button> <span class="small mute">a fictitious, watermarked set that shows how the desk works</span></p>` : ''}`;
}
function recBindSample(county, apn) { if ($('#rcSampleOn')) $('#rcSampleOn').onclick = () => { REC.sample[recKey(county, apn)] = true; store.set('rec.sample', REC.sample); route(); }; }

async function recOverview(h, county, apn, body) {
  const w = h.wells || {};
  body.innerHTML = `<div class="rec-split"><div><div id="rcMap" class="rec-map"></div>
      <div class="small mute" id="ovLegend" style="margin-top:6px"><span class="dot" style="background:#ff4d3d"></span>survey ${src('glo', 'GLO·RRC')} <span class="dot" style="background:#4fd1c5;margin-left:10px"></span>tract ${src('cad', 'CAD')} <span class="dot" style="background:${STATE_COL.active};margin-left:10px"></span>active well <span class="dot" style="background:${STATE_COL.permitted}"></span>permitted <span class="dot" style="background:${STATE_COL['plugged or dry']}"></span>plugged or dry <span class="dot" style="background:#f2b33d;border-radius:0;height:3px;margin-left:10px"></span>lateral <span class="dot" style="background:#c58cff;border-radius:0;height:3px;margin-left:10px"></span>pipeline ${src('rrc', 'RRC')}</div></div>
    <div class="grid" style="gap:12px">
      <div class="card" id="ovAbs"><div class="up">Abstracts on this tract${h.surveys_error ? '' : ` (${(h.surveys || []).length})`}</div>
        ${(h.surveys || []).map(s => `<div style="padding:8px 0;border-bottom:1px solid var(--line2)"><div class="row"><b style="font-size:16px">${esc(s.abstract)}</b>${s.named_by_district ? mlab('EXACT') : mlab('ABSTRACT')}<span class="right n">${Math.round(s.share_of_tract * 100)}% of the tract</span></div><div class="small">${esc((s.section && s.block ? 'Section ' + s.section + ', Block ' + s.block + ', ' : s.section ? 'No. ' + s.section + ', ' : '') + s.survey + ' Survey')} · ${fmt(s.tract_acres_in, 1)} ac inside</div></div>`).join('')}
        <div class="small mute" style="margin-top:6px">EXACT: the appraisal district's own legal description names this abstract or section.</div></div>
      <div class="card" id="ovCounts"><div class="grid g3" style="gap:8px;text-align:center">
        <div><b class="n" style="font-size:24px">${fmt(h.documents)}</b><div class="small mute">documents</div></div>
        <div><b class="n" style="font-size:24px">${fmt(w.on_tract)}</b><div class="small mute">wells on the tract</div></div>
        <div><b class="n" style="font-size:24px">${fmt(w.within_radius)}</b><div class="small mute">wells within 2 mi</div></div></div>
        ${w.laterals_under ? `<p class="small" style="margin:10px 0 0">${fmt(w.laterals_under)} horizontal lateral${w.laterals_under === 1 ? ' runs' : 's run'} under the tract.</p>` : ''}${w.pipelines_crossing ? `<p class="small" style="margin:6px 0 0">${fmt(w.pipelines_crossing)} mapped pipeline segments cross it.</p>` : ''}</div>
      <div class="card" id="ovDocs">${h.documents ? `<div class="up">Recorded instruments</div><p>${Object.entries(h.chips || {}).map(([k, n]) => `<span class="chip static">${esc(k)} ${n}</span>`).join('')}</p><a class="ul" href="${recHash(county, apn, 'documents')}">Open the ${h.documents} documents →</a>${recLeft(recHid(h, 'instruments'))}` : recNoDocs(h, county, apn)}${h.probate || h.court ? `<p class="small" style="margin:8px 0 0">Also ${h.probate ? `${h.probate} probate cause${h.probate === 1 ? '' : 's'}` : ''}${h.probate && h.court ? ' and ' : ''}${h.court ? `${h.court} land suit${h.court === 1 ? '' : 's'}` : ''} tied by name — on the <a class="ul" href="${recHash(county, apn, 'documents')}">documents</a> tab.</p>` : ''}</div>
    </div></div>`;
  recBindSample(county, apn);
  const zw = await api(`${recPath(county, apn)}/wells?radius=2`, {quiet: true}).catch(() => null);
  const tr = (zw && zw.tract_rings) || null;
  const rings = tr || ((h.surveys || [])[0] || {}).rings;
  if (!rings) return;
  const m = await recMap('rcMap', recBounds(rings));
  (h.surveys || []).forEach((s, i) => { if (s.rings && s.rings.length) recLine(m, 'svy' + i, {type: 'Feature', geometry: recRings(s.rings)}, '#ff4d3d', 3); });
  if (tr) recFill(m, 'tract', {type: 'Feature', geometry: recRings(tr)}, '#4fd1c5', 0.16);
  if (zw) {
    recLine(m, 'lat', {type: 'FeatureCollection', features: (zw.laterals || []).map(l => ({type: 'Feature', geometry: {type: 'LineString', coordinates: l.path}}))}, '#f2b33d', 2, [2, 1]);
    recLine(m, 'pipe', {type: 'FeatureCollection', features: (zw.pipelines || []).map(l => ({type: 'Feature', geometry: {type: 'LineString', coordinates: l.path}}))}, '#c58cff', 1.6);
    m.addSource('wells', {type: 'geojson', data: {type: 'FeatureCollection', features: (zw.wells || []).map(x => ({type: 'Feature', geometry: {type: 'Point', coordinates: [x.lon, x.lat]}, properties: {st: x.state, on: x.on_tract ? 1 : 0}}))}});
    m.addLayer({id: 'wells', type: 'circle', source: 'wells', paint: {'circle-radius': ['case', ['==', ['get', 'on'], 1], 5, 3.2], 'circle-color': ['match', ['get', 'st'], 'active', STATE_COL.active, 'permitted', STATE_COL.permitted, 'plugged or dry', STATE_COL['plugged or dry'], STATE_COL.other], 'circle-stroke-color': '#111', 'circle-stroke-width': 1}});
  }
  if ((h.surveys || [])[0]) recLabel(m, 'svyl', [{type: 'Feature', geometry: {type: 'Point', coordinates: centroid(h.surveys[0].rings)}, properties: {t: h.surveys[0].abstract}}], '#ffffff', 20);
}

/* ------------------------------------------------------------- research package --- */
const STAGE_T = {indexed: 'Indexed', located: 'Pages located', read: 'Read', checked: 'Checked against the scan', tied: 'Tied by its own description'};
const LOC_T = {confirmed: 'pages located, a party named in the index found on the page', page_located: 'pages located by the volume\'s printed page numbers',
  page_not_found: 'the page was not found in the volume read', not_delivered: 'the volume is not in the delivery', pending: 'its volume is not read yet', no_reference: 'the index gives no volume and page'};
function stageOf(r) {
  const s = {indexed: true, located: ['confirmed', 'page_located'].includes(r.located.status), read: !!r.read, checked: !!r.checked,
             tied: /own legal description/.test((r.tied || {}).status || '')};
  return s;
}
async function recResearch(h, county, apn, body) {
  body.innerHTML = '<p class="mute">Building the research register…</p>';
  const R = await api(`/api/records/dossier/${encodeURIComponent(county)}/${encodeURIComponent(h.dossier.id)}`);
  const C = encodeURIComponent(county), sc = R.scope;
  const counts = {indexed: 0, located: 0, read: 0, checked: 0, tied: 0};
  R.rows.forEach(r => { const s = stageOf(r); Object.keys(counts).forEach(k => { if (s[k]) counts[k]++; }); });
  const lanes = [...new Set(R.rows.map(r => r.lane))], w = pvNames(partiesOf(R.rows));
  const parts = [...new Set(R.rows.map(r => r.portion))].sort((a, b) => (R.rows.filter(r => r.portion === b).length - R.rows.filter(r => r.portion === a).length));
  const F = {lane: null, part: null, stage: null};
  body.innerHTML = `<div class="grid" style="grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:16px;align-items:start">
    <div class="card"><div class="up">Research package · ${esc(sc.title)}</div>
      <p class="small" style="margin:6px 0 10px">${pvText(sc.research_start)}</p>
      <table class="tbl small"><thead><tr><th>Appraisal account</th><th class="n">Legal acres</th><th class="n">Market value</th><th>Category</th></tr></thead><tbody>
      ${sc.apns.map(a => `<tr><td><span class="mono">${esc(a.apn)}</span>${a.note ? `<div class="small mute">${esc(a.note)}</div>` : ''}</td><td class="n">${fmt(a.legal_acres, 2)}</td><td class="n">$${fmt(a.market_value)}</td><td>real property (surface), 2026 roll</td></tr>`).join('')}</tbody></table>
      <p class="small mute" style="margin-top:6px">${esc(sc.appraisal_source)}</p></div>
    <div class="card"><div class="up">Collections searched</div>${sc.collections.map(c => `<div class="small" style="margin:4px 0"><b>${esc(c.name)}</b> <span class="mute">· ${esc(c.coverage)}</span></div>`).join('')}
      <p class="small mute" style="margin-top:8px">${esc(R.note || '')}</p></div></div>
    <div class="card" style="margin-top:16px"><div class="up">${fmt(R.summary.instruments)} instruments from ${fmt(R.summary.index_entries)} index entries naming the section${recHid(R, 'rows') ? `, ${fmt(recHid(R, 'rows'))} of them ${NOT_SHOWN}` : ''}</div>
      <div class="rs-pipe">${Object.keys(counts).map(k => `<button class="rs-stage" data-s="${k}"><b>${fmt(counts[k])}</b><span>${esc(STAGE_T[k])}</span></button>`).join('<span class="rs-arrow">→</span>')}</div>
      <div class="row" style="flex-wrap:wrap;gap:6px;margin:10px 0"><span class="small mute">Kind of interest</span>${lanes.map(l => `<a class="chip rsLane" data-v="${esc(l)}">${esc(l)} ${R.rows.filter(r => r.lane === l).length}</a>`).join('')}</div>
      <div class="row" style="flex-wrap:wrap;gap:6px;margin:0 0 10px"><span class="small mute">Part of the section</span>${parts.slice(0, 8).map(l => `<a class="chip rsPart" data-v="${esc(l)}">${esc(l)} ${R.rows.filter(r => r.portion === l).length}</a>`).join('')}
        <span style="flex:1"></span>${recDev() ? '' : `<a class="ul small" href="/api/records/dossier/${C}/${encodeURIComponent(R.id)}/register.csv">Register (CSV) ↓</a> <a class="ul small" id="rsZip" href="/api/records/dossier/${C}/${encodeURIComponent(R.id)}/package.zip">Research package (ZIP) ↓</a>`}</div>
      <div class="tbl" style="max-height:640px;overflow:auto"><table><thead><tr><th>Filed</th><th>Instrument</th><th>Parties</th><th>Recorded at</th><th>Part (as indexed)</th><th>Stage</th><th>Source pages</th><th>Open</th></tr></thead><tbody id="rsRows"></tbody></table></div></div>
    ${R.rrc ? `<div class="card" style="margin-top:16px"><div class="up">Oil and gas context · Railroad Commission of Texas, retrieved ${esc(R.rrc.retrieved)}</div>
      <p class="small" style="margin:6px 0 8px">${fmt(R.rrc.wells_on_tract)} wells located on the section · ${fmt(R.rrc.laterals_under)} horizontal laterals under it. ${esc(R.rrc.note)}</p>
      <div class="tbl"><table><thead><tr><th>API</th><th>Where</th><th>Operator</th><th>Lease and well</th><th>Profile</th><th>Completed</th><th>Its acreage designation (P-16) carries</th></tr></thead><tbody>
      ${R.rrc.wells.map(w => { const sec = new Set(R.rrc.wells.filter(x => x.on_tract).map(x => x.api10.slice(3)));
        return `<tr><td class="mono small">${esc(w.api10)}</td><td class="small">${w.on_tract ? 'on the section' : 'lateral under it'}${w.on_tract && w.surface_survey && w.surface_survey.section && w.surface_survey.section !== sc.survey.section ? `<div class="mute">mapped on it; the permit gives the surface location as Sec ${esc(w.surface_survey.section)}, Blk ${esc(w.surface_survey.block || '')}</div>` : ''}</td><td class="small">${esc(w.operator || '—')}</td><td class="small">${pvLease(w.lease)} ${esc(w.well_no || '')}</td><td class="small">${esc(w.profile || '')}${w.horizontal ? ' · ' + esc(w.horizontal) : ''}</td><td class="mono small">${esc(w.completed || '')}</td>
        <td class="small">${((w.p16 || {}).wells_carried || []).map(c => `<span class="${sec.has(c.api) ? 'rs-sec' : ''}">${pvLease(c.lease)} #${esc(c.well_no)}</span>`).join(', ') || ''}${w.p16 && w.p16.url ? ` <a class="ul" href="${esc(w.p16.url)}" target="_blank" rel="noopener">P-16</a>` : ''}</td></tr>`; }).join('')}</tbody></table></div>
      <p class="small mute" style="margin-top:6px"><span class="rs-sec">Highlighted</span>: wells located on Section 70 whose acreage the allocation well carries.</p></div>` : ''}
    <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;margin-top:16px;align-items:start">
      <div class="card"><div class="up">Findings (${R.findings.length})</div>${recLeft(recHid(R, 'findings'), 'finding')}${R.findings.map(f => `<div class="rec-look"><b>${w(f.title)}</b><div class="small">“${w(f.quote)}”</div><div class="small mute">${w(f.why || '')}</div>
        <div class="small">${f.doc_id ? `<a class="ul" href="#/records/archive/${C}/doc/${encodeURIComponent(f.doc_id)}${f.page_id ? '/hl/' + encodeURIComponent(f.page_id) + '/' + (f.lines || []).join(',') : ''}">Open the page →</a>` : ''} <span class="mute">${esc(f.check || '')}</span></div></div>`).join('') || (recHid(R, 'findings') ? '' : '<p class="small mute">No findings are recorded for this property yet.</p>')}</div>
      <div class="card"><div class="up">Gaps (${R.gaps.length})</div>${Object.entries(R.gaps.reduce((a, g) => { (a[g.kind] = a[g.kind] || []).push(g); return a; }, {})).map(([k, gs]) => `<details class="rec-look rsGap" data-k="${esc(k)}" ${k === 'search limit' ? 'open' : ''}><summary><b>${esc(k)}</b> · ${gs.length}</summary>${gs.slice(0, 40).map(g => `<div class="small ${k === 'search limit' ? '' : 'mono'}" style="margin:3px 0">${w(g.detail || '')}</div>`).join('')}</details>`).join('') || '<p class="small mute">none</p>'}</div></div>`;
  const dot = on => `<span class="rs-dot ${on ? 'on' : ''}"></span>`;
  const draw = () => {
    const rows = R.rows.filter(r => (!F.lane || r.lane === F.lane) && (!F.part || r.portion === F.part) && (!F.stage || stageOf(r)[F.stage]));
    $('#rsRows').innerHTML = rows.map(r => { const s = stageOf(r); const src = r.source || {};
      return `<tr><td class="mono small">${esc(r.filed || '—')}</td><td>${pvTitle(cleanTitle(r.title) || r.type)}<div class="small mute">${esc(r.lane)}${r.title && r.title !== r.type ? ' · indexed as ' + esc(r.type) : ''}</div></td>
        <td class="small">${r.grantors.slice(0, 2).map(pv).join('; ')}${r.grantors.length > 2 ? ' …' : ''} → ${r.grantees.slice(0, 2).map(pv).join('; ')}${r.grantees.length > 2 ? ' …' : ''}</td>
        <td class="mono small">${r.volume ? esc(`${r.located.series || r.book} ${r.volume} p.${r.page}`) : esc('inst. ' + (r.inst_no || ''))}</td><td class="small">${esc(r.portion)}</td>
        <td title="${esc(LOC_T[r.located.status] || r.located.status)}">${['indexed', 'located', 'read', 'checked', 'tied'].map(k => dot(s[k])).join('')}<div class="small mute">${esc(STAGE_T[r.stage] || r.stage)}</div></td>
        <td class="small">${src.path ? esc(src.path.split('/').pop()) + ' p.' + esc((src.pdf_pages || []).length > 1 ? src.pdf_pages[0] + '–' + src.pdf_pages[src.pdf_pages.length - 1] : String(src.pdf_pages || '')) : `<span class="mute">${esc(LOC_T[r.located.status] || '')}</span>`}</td>
        <td class="small" style="white-space:nowrap">${r.located.doc_id ? `<a class="ul" href="#/records/archive/${C}/doc/${encodeURIComponent(r.located.doc_id)}">Open →</a><br>` : ''}${(r.index_pages || []).slice(0, 1).map(ip => `<a class="ul rsIdx" href="#/records/archive/${C}/page/${encodeURIComponent(ip.page_id)}/line/${ip.line}">Index p.${esc(String(ip.page))}, line ${esc(String(ip.line))}</a>`).join('')}</td></tr>`; }).join('') || '<tr><td colspan="8" class="mute">No instrument matches.</td></tr>';
  };
  const toggle = (sel, key) => body.querySelectorAll(sel).forEach(a => a.onclick = e => { e.preventDefault(); F[key] = F[key] === a.dataset.v ? null : a.dataset.v;
    body.querySelectorAll(sel).forEach(b => b.classList.toggle('on', b.dataset.v === F[key])); draw(); });
  toggle('.rsLane', 'lane'); toggle('.rsPart', 'part');
  body.querySelectorAll('.rs-stage').forEach(b => b.onclick = () => { F.stage = F.stage === b.dataset.s ? null : b.dataset.s; body.querySelectorAll('.rs-stage').forEach(x => x.classList.toggle('on', x.dataset.s === F.stage)); draw(); });
  draw();
}

async function recDocuments(h, county, apn, body) {
  const d = await api(`${recPath(county, apn)}/documents${recQS(county, apn)}`);
  if (!d.instruments.length) { body.innerHTML = `<div class="card">${recNoDocs(h, county, apn)}</div>${recSideRecords(d)}`; recBindSample(county, apn); return; }
  const chips = ['All'].concat([...new Set(d.instruments.map(r => r.chip))]);
  const nName = d.instruments.filter(r => r.match === 'NAME ONLY').length;
  let scans = {};                                                   // index entries already located in the delivered archive: their scans open here
  let on = 'All', match = nName > 200 && nName < d.instruments.length ? 'named' : 'all';   // a loaded county: thousands of name-only rows start folded
  const draw = () => {
    const rows = d.instruments.filter(r => (on === 'All' || r.chip === on) && (match === 'all' || r.match !== 'NAME ONLY'));
    const mb = $('#rdMatch'); if (mb) { mb.textContent = match === 'all' ? `Hide the ${nName} name-only rows` : `Show the ${nName} name-only rows too`; }
    $('#rdTable').innerHTML = recDocTable(rows, {select: true, county_name: county, apn, scans});
    $('#rdTable').querySelectorAll('.rdSel').forEach(i => { i.checked = ticked.has(i.value); i.onchange = () => { ticked[i.checked ? 'add' : 'delete'](i.value); sel(); }; });
    $('#rdChips').querySelectorAll('.chip').forEach(c => c.classList.toggle('on', c.dataset.k === on));
  };
  const ticked = new Set();                                         // kept while the table is drawn again: a scan found late, another kind picked
  const sel = () => {
    const ids = [...ticked];
    const pick = d.instruments.filter(r => ids.includes(r.id)); const pages = pick.reduce((a, r) => a + (r.pages || 1), 0);
    $('#rdSelN').innerHTML = ids.length ? `<b>Your copy request:</b> ${ids.length} instrument${ids.length === 1 ? '' : 's'} selected · ${pages} page${pages === 1 ? '' : 's'} · about <b>$${fmt(pages * d.copy_fee_per_page, 2)}</b> at the clerk's page rate` : '<span class="mute">Tick instruments to build a copy request.</span>';
    $('#rdBuild').disabled = !ids.length;
  };
  body.innerHTML = `<div class="row" id="rdChips" style="margin-bottom:10px">${chips.map(k => `<span class="chip ${k === on ? 'on' : ''}" data-k="${esc(k)}">${esc(k)}${k === 'All' ? ` ${d.instruments.length}` : ` ${d.instruments.filter(r => r.chip === k).length}`}</span>`).join('')}</div>${recLeft(recHid(d, 'instruments'))}
    <div class="grid" style="grid-template-columns:minmax(0,1fr) 270px;gap:14px;align-items:start"><div class="card" id="rdTable"></div>
    <div class="card" id="rdLegend"><div class="up">How these were matched</div><div class="rec-legend" style="margin-top:8px">
      <span>${mlab('EXACT')}</span><span>${esc(d.labels.EXACT)}</span><span>${mlab('ABSTRACT')}</span><span>${esc(d.labels.ABSTRACT)}</span><span>${mlab('NAME ONLY')}</span><span>${esc(d.labels['NAME ONLY'])}</span></div>
      <p class="small mute" style="margin-bottom:0">Copy: Texas clerks charge up to $1.00 a page for a non-certified copy. "Index only" rows have no copy in hand yet.</p>
      ${d.built ? `<p class="small mute" style="margin:8px 0 0">Property file built ${esc(d.built)}: every record above was gathered for this tract ahead of time.</p>` : ''}</div></div>
    <div id="rdArch"></div>
    ${recSideRecords(d)}
    <div class="rec-bar"><span id="rdSelN"></span><button class="pri right" id="rdBuild" disabled>Build copy request</button></div>`;
  $('#rdChips').querySelectorAll('.chip').forEach(c => c.onclick = () => { on = c.dataset.k; draw(); sel(); });
  if (nName) { const b = document.createElement('button'); b.id = 'rdMatch'; b.className = 'sec'; b.style.marginLeft = 'auto'; b.onclick = () => { match = match === 'all' ? 'named' : 'all'; draw(); sel(); }; $('#rdChips').appendChild(b); }
  draw(); sel();
  api(`/api/archive/${encodeURIComponent(county)}/by_index`, {body: {ids: d.instruments.map(r => r.inst).filter(Boolean)}, quiet: true, read: true}).then(m => {
    if (m && typeof m === 'object' && !m.detail) { scans = m; draw(); sel(); }
  }).catch(() => {});
  api(`/api/archive/${encodeURIComponent(county)}/tract/${encodeURIComponent(apn)}`, {quiet: true}).then(t => {
    if (!(t && t.docs && $('#rdArch'))) return;
    $('#rdArch').innerHTML = archTractCard(county, t);
    const hb = $('#rdHist'); if (hb) hb.onclick = async () => {
      const h = await api(`/api/archive/${encodeURIComponent(county)}/tract/${encodeURIComponent(apn)}/history`);
      $('#rdHistOut').innerHTML = archHistory(county, h); hb.remove();
    };
  }).catch(() => {});
  $('#rdBuild').onclick = press(async () => {
    const mine = nextSheet(), ids = [...ticked]; if (!ids.length) return;
    const r = await api(`${recPath(county, apn)}/copy-request`, {body: {ids, sample: recSample(county, apn), save: true}}); if (!mine()) { toast('The copy request is drafted'); return; }
    openDrawer(`<h2 style="margin-top:0">Copy request — draft</h2><p class="small">${esc(r.status)}</p><table><thead><tr><th>#</th><th>Instrument</th><th>Ref</th><th class="n">Pages</th></tr></thead><tbody>${r.instruments.map(i => `<tr><td>${i.no}</td><td>${esc(i.type)}</td><td class="mono small">${esc(i.ref)}</td><td class="n">${i.pages}</td></tr>`).join('')}</tbody></table>
      <p><b>${r.pages} pages · about $${fmt(r.fee_estimate, 2)}</b></p><p class="small mute">${esc(r.fee_basis)}</p>`);
  });
}

async function recDoc(county, apn, iid) {
  const v = $('#view');
  const r = await api(`${recPath(county, apn)}/doc/${encodeURIComponent(iid)}${recQS(county, apn)}`);
  const i = r.instrument, rd = r.read;
  const people = i ? [...partiesOf([i]), ...(rd ? rd.fields : []).filter(f => /^(lessor|lessee|grantor|grantee|decedent|devisee)$/.test(f.key)).map(f => f.value)] : [], w = pvNames(people);
  if (!i) {                                                              // an address kept from before the presentation was on
    v.innerHTML = recHeader('Preview', 'Recorded instrument', '', `<a class="ul" href="${recHash(county, apn, 'documents')}">← Documents</a>`) + `<div class="card">This instrument is ${esc(r.why)}.</div>`;
    return;
  }
  v.innerHTML = recHeader(`Preview · #${i.no} of the ${esc(county)} tract`, `${esc(i.type)}, ${esc(i.ref)}`, `${parties(i)} · filed ${esc(i.filed || '—')} · ${mlab(i.match)} <span class="small mute">${w(i.match_why)}</span>`,
      `<a class="ul" href="${recHash(county, apn, 'documents')}">← Documents</a>`) +
    (i.sample ? `<div class="rec-sample"><b>SAMPLE DOCUMENT</b> — fictitious parties, drawn for demonstration and read back by OCR like any scan. Not a recorded instrument.</div>` : '') +
    (rd ? `<div class="grid" style="grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:16px;align-items:start">
      <div><div class="row" style="margin-bottom:6px">${r.page_urls.map((u, n) => `<button class="sm rdPg ${n === 0 ? 'pri' : ''}" data-n="${n}">Page ${n + 1}</button>`).join('')}<span class="small mute right"><span class="hl party" style="position:static;display:inline-block;width:12px;height:10px"></span> parties <span class="hl term" style="position:static;display:inline-block;width:12px;height:10px;margin-left:6px"></span> terms <span class="hl legal" style="position:static;display:inline-block;width:12px;height:10px;margin-left:6px"></span> land <span style="display:inline-block;width:12px;height:10px;border:2px solid #b3261e;margin-left:6px"></span> look</span></div>
        <div class="rec-page" id="rdPage"><img id="rdImg" alt="page image" class="${PRIV && people.some(isPerson) ? 'pv' : ''}"></div></div>
      <div class="grid" style="gap:12px">
        <div class="card" id="rdSum"><div class="row"><div class="up">Machine-read summary</div><span class="right small mute">read quality ${fmt(rd.quality, 0)}% · ${esc(rd.engine)}</span></div>
          ${rd.fields.map(f => `<div class="rec-fieldrow"><span class="lab">${esc(f.label)}</span><span class="v">${w(f.value)}${f.row ? ` <span class="small mute">(#${f.row} in this set)</span>` : f.key === 'refers_to' ? ' <span class="small bad">not in this set</span>' : ''}</span><span><div class="conf ${f.low ? 'low' : ''}" title="${fmt(f.confidence)}%"><i style="width:${Math.max(4, f.confidence || 0)}%"></i></div><div class="small mute n" style="text-align:right">${fmt(f.confidence)}%</div></span></div>`).join('')}</div>
        <div class="card" id="rdLook"><div class="up">Needs a human look (${rd.needs_look.length})</div>${rd.needs_look.map(l => `<div class="rec-look"><b>${esc(l.what)}</b>${l.confidence != null ? ` — read at ${l.confidence}% confidence` : ''}<div class="mono small">“${w(l.text)}”${l.page ? ` · page ${l.page}` : ''}</div></div>`).join('') || '<p class="small mute">nothing flagged</p>'}</div>
        <details class="card" id="rdTextBox"><summary class="up" style="cursor:pointer">Read text (${fmt(rd.words)} words)</summary><div class="rec-text" style="margin-top:8px">${w(rd.text)}</div></details>
        <p class="small mute" id="rdDisc">${esc(rd.disclaimer)}</p></div></div>` : `<div class="card">${esc(r.why)}</div>`);
  if (!rd) return;
  const [W, H] = r.page_size;
  const show = n => {
    $('#rdImg').src = r.page_urls[n];
    $('#rdPage').querySelectorAll('.hl').forEach(e => e.remove());
    (rd.highlights[n] || []).forEach(b => { const d = document.createElement('div'); d.className = 'hl ' + b.kind;
      Object.assign(d.style, {left: (b.x - 3) / W * 100 + '%', top: (b.y - 3) / H * 100 + '%', width: (b.w + 6) / W * 100 + '%', height: (b.h + 6) / H * 100 + '%'}); $('#rdPage').appendChild(d); });
    v.querySelectorAll('.rdPg').forEach(b => b.classList.toggle('pri', +b.dataset.n === n));
  };
  v.querySelectorAll('.rdPg').forEach(b => b.onclick = () => show(+b.dataset.n));
  show(0);
}

async function recAnalysis(h, county, apn, body) {
  body.innerHTML = '<p class="mute">Reading the instruments…</p>';
  const a = await api(`${recPath(county, apn)}/analysis${recQS(county, apn)}`);
  if (!a.instruments.length) { body.innerHTML = `<div class="card">${recNoDocs(h, county, apn)}</div>`; recBindSample(county, apn); return; }
  const c = a.counts;
  const y0 = Math.floor(+c.first_year / 10) * 10, y1 = Math.ceil((+c.last_year + 1) / 10) * 10;
  const W = 1000, X = y => 100 + (y - y0) / (y1 - y0) * (W - 130);
  const lanes = ['conveyance', 'lease', 'assignment', 'pooling', 'release', 'easement', 'lien', 'plat'];
  const LY = k => 26 + lanes.indexOf(k) * 22;
  const yr = r => { const d = r.filed || r.dated || ''; return +d.slice(0, 4) + (+d.slice(5, 7) - 1) / 12; };
  const svg = `<svg viewBox="0 0 ${W} ${LY('plat') + 40}" width="100%" role="img" aria-label="chain of title timeline">
    ${Array.from({length: (y1 - y0) / 10 + 1}, (_, i) => y0 + i * 10).map(y => `<line x1="${X(y)}" x2="${X(y)}" y1="14" y2="${LY('plat') + 12}" stroke="var(--line)" /><text x="${X(y)}" y="${LY('plat') + 30}" text-anchor="middle" font-size="11" fill="var(--mute)">${y}</text>`).join('')}
    ${lanes.map(k => `<text x="4" y="${LY(k) + 4}" font-size="10.5" fill="var(--mute)">${KIND_LABEL[k]}</text><line x1="96" x2="${W - 20}" y1="${LY(k)}" y2="${LY(k)}" stroke="var(--line2)" stroke-dasharray="2 4" />`).join('')}
    ${a.chain.map((ch, i) => i ? `<line x1="${X(yr(a.instruments.find(r => r.no === a.chain[i - 1].no)))}" x2="${X(yr(a.instruments.find(r => r.no === ch.no)))}" y1="${LY('conveyance')}" y2="${LY('conveyance')}" stroke="var(--c-conveyance)" stroke-width="3" />` : '').join('')}
    ${a.instruments.map(r => `<g><circle cx="${X(yr(r))}" cy="${LY(lanes.includes(r.class) ? r.class : 'plat')}" r="${r.class === 'conveyance' ? 8 : 6}" fill="var(--c-${r.class})" stroke="var(--panel)" stroke-width="2"><title>#${r.no} ${esc(r.type)} ${esc(r.filed || '')}</title></circle><text x="${X(yr(r))}" y="${LY(lanes.includes(r.class) ? r.class : 'plat') - 11}" text-anchor="middle" font-size="10" fill="var(--ink2)">${r.no}</text></g>`).join('')}
  </svg>`;
  body.innerHTML = `<div class="tiles" id="anTiles" style="grid-template-columns:repeat(5,1fr)">
      <div class="tile"><span class="small mute">Documents read</span><b>${c.read} <span style="font-size:15px" class="mute">of ${c.documents}</span></b><div class="bar"><i style="width:${c.read / c.documents * 100}%"></i></div></div>
      <div class="tile"><span class="small mute">Leases found</span><b>${c.leases}</b></div>
      <div class="tile"><span class="small mute">Wells on the tract ${src('rrc', 'RRC')}</span><b>${fmt(c.wells_on_tract)}</b><span class="small mute">${fmt(c.wells_on_tract_active)} active</span></div>
      <div class="tile"><span class="small mute">Read quality</span><b>${fmt(c.quality, 0)}%</b><span class="small mute">${c.needs_look} items need a look</span></div>
      <div class="tile"><span class="small mute">Flags from the text</span><b>${a.flags.length}</b><span class="small mute">${a.flags.filter(f => f.severity === 'material').length} material</span></div></div>
    <div class="card" id="anChain"><div class="row"><h2 style="margin:0">Chain of title, ${c.first_year}–${c.last_year}</h2><span class="right small mute">${a.chain.length} conveyances · ${a.chain.every(x => x.connects !== false) ? '<span class="ok">each grantor is the grantee before it</span>' : '<span class="bad">a gap in the chain</span>'}</span></div>${svg}</div>
    <div class="grid g2" style="margin-top:14px">
      <div class="card" id="anFlags"><h2 style="margin-top:0">Flags from the text</h2>${a.flags.map(f => `<div class="rec-flag ${f.severity}"><b>${esc(f.title)}</b><span class="small">${pvNames(partiesOf(a.instruments))(f.detail)}</span></div>`).join('') || '<p class="mute">none</p>'}</div>
      <div class="card" id="anLeases"><h2 style="margin-top:0">Leases</h2><div class="tbl"><table><thead><tr><th>#</th><th>Lessor → lessee</th><th>Dated</th><th>Term</th><th>Royalty</th><th>Status</th></tr></thead><tbody>
        ${a.leases.map(L => `<tr><td>${L.no}</td><td class="small">${(L.lessor || []).map(n => pv(nameCase(n))).join('; ')} → ${(L.lessee || []).map(n => pv(nameCase(n))).join('; ')}</td><td class="mono small" style="white-space:nowrap">${esc(L.dated || '')}</td><td>${esc(L.term || '—')}</td><td>${esc(L.royalty || '—')}</td><td class="small">${esc(L.status)}${L.released_by.length ? ` (#${L.released_by.join(', #')})` : ''}${L.pooled_by.length ? `; pooled #${L.pooled_by.join(', #')}` : ''}</td></tr>`).join('')}</tbody></table></div>
        <p class="small mute">${esc(a.note)}</p></div></div>`;
}

async function recZones(h, county, apn, body) {
  body.innerHTML = '<p class="mute">Loading the wells…</p>';
  const z = await api(`${recPath(county, apn)}/wells?radius=2`);
  const on = (z.wells || []).filter(w => w.on_tract), off = (z.wells || []).filter(w => !w.on_tract);
  const years = (z.years || []).map(Number);
  const last = years.length ? years[years.length - 1] : 0, first = years.length ? years[0] : 0;
  const cut = last - first > 24 ? last - 19 : first;            // a long quiet past folds into one column, so the active years read
  const ys = years.length ? (cut > first ? ['early'] : []).concat(Array.from({length: last - cut + 1}, (_, i) => cut + i)) : [];
  const yv = (r, y) => y === 'early' ? Object.entries(r.years).filter(([k]) => +k < cut).reduce((a, [, n]) => a + n, 0) : r.years[y];
  const max = Math.max(1, ...z.zones.flatMap(r => ys.map(y => yv(r, y) || 0)));
  const cell = n => { if (!n) return '<td style="background:var(--line2)"></td>'; const t = 0.25 + 0.75 * n / max; return `<td class="${t > 0.55 ? 'hot' : ''}" style="background:color-mix(in srgb, var(--rec) ${Math.round(t * 100)}%, var(--panel))">${n}</td>`; };
  const yh = y => y === 'early' ? `<th title="before ${cut}">&lt;'${String(cut).slice(2)}</th>` : `<th>${y % 5 === 0 || y === cut ? "'" + String(y).slice(2) : ''}</th>`;
  const byZoneOn = {}; on.forEach(w => (w.fields || []).forEach(f => { const k = f.field; byZoneOn[k] = (byZoneOn[k] || 0) + 1; }));
  body.innerHTML = `<div class="tiles" id="pzTiles" style="grid-template-columns:repeat(5,1fr)">
      <div class="tile"><span class="small mute">Wells on the tract</span><b>${fmt((z.counts || {}).on_tract)}</b><span class="small mute">${fmt((z.counts || {}).on_tract_active)} active</span></div>
      <div class="tile"><span class="small mute">Offset wells within ${z.radius_mi} mi</span><b>${fmt((z.counts || {}).within_radius)}</b><span class="small mute">${fmt(off.length)} with RRC detail</span></div>
      <div class="tile"><span class="small mute">Reservoirs completed</span><b>${fmt(z.zones.length)}</b></div>
      <div class="tile"><span class="small mute">Laterals under the tract</span><b>${fmt((z.counts || {}).laterals_under)}</b></div>
      <div class="tile"><span class="small mute">RRC detail held</span><b>${fmt((z.wells || []).length)}<span class="mute" style="font-size:14px"> / ${fmt(z.located)}</span></b>${z.wells_without_permit_data ? `<button class="sm" id="pzFetch" ${z.fetching ? 'disabled' : ''}>${z.fetching ? 'fetching…' : 'Fetch the rest'}</button>` : z.wells_without_api ? `<span class="small mute">${z.wells_without_api} located with no API number</span>` : ''}</div></div>
    <div class="card" id="pzHeat"><div class="row"><h2 style="margin:0">Completions by reservoir and year — this tract and ${z.radius_mi} miles around it</h2><span class="right">${src('rrc', 'RRC W-1')}</span></div>
      ${z.zones.length ? `<div class="tbl" style="margin-top:10px"><table class="heat"><thead><tr><th></th>${ys.map(yh).join('')}<th class="n">On tract</th><th class="n">Offset</th></tr></thead><tbody>
        ${z.zones.map(r => `<tr><th class="z">${esc(r.zone)} <span class="mute small">${r.depth_min ? fmt(r.depth_min) + (r.depth_max !== r.depth_min ? '–' + fmt(r.depth_max) : '') + ' ft' : ''}</span></th>${ys.map(y => cell(yv(r, y))).join('')}<td class="n mono">${r.on_tract}</td><td class="n mono">${r.offset}</td></tr>`).join('')}
        </tbody></table></div>` : '<p class="mute">No completion detail held yet.</p>'}
      <p class="small mute" id="pzBasis" style="margin-bottom:0"><b>What backs this view.</b> ${esc(z.basis)} Source: ${esc(z.source)}.</p></div>
    <div class="grid g2" style="margin-top:14px">
      <div class="card" id="pzWells"><h2 style="margin-top:0">Wells on this tract (${on.length} with RRC detail)</h2><div class="tbl" style="max-height:420px;overflow:auto"><table><thead><tr><th>API</th><th>Operator · lease</th><th>Status</th><th>Completed</th><th>Reservoirs</th></tr></thead><tbody>
        ${on.map(w => `<tr><td class="mono small" style="white-space:nowrap">${esc(w.api10)}</td><td class="small">${esc(w.operator || '—')}<br><span class="mute">${pvLease(w.lease)} ${esc(w.well_no || '')}</span></td><td class="small"><span class="dot" style="background:${STATE_COL[w.state] || STATE_COL.other}"></span>${esc(w.status)}${w.profile ? `<br><span class="mute">${esc(w.profile)}</span>` : ''}</td><td class="mono small" style="white-space:nowrap">${esc(w.completed || '—')}</td><td class="small">${(w.fields || []).map(f => `${esc(f.field)}${f.depth_ft ? ` <span class="mute">${fmt(f.depth_ft)} ft</span>` : ''}`).join('<br>') || '—'}</td></tr>`).join('')}</tbody></table></div></div>
      <div class="card" id="pzBy"><h2 style="margin-top:0">By reservoir, on the tract</h2>${Object.entries(byZoneOn).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<div class="row" style="padding:5px 0;border-bottom:1px solid var(--line2)"><span>${esc(k)}</span><b class="right n">${n}</b></div>`).join('') || '<p class="mute">none</p>'}
        <p class="small mute">A well can be completed in more than one reservoir. Wells say nothing about who owns the minerals: that is in the instruments, and in a title examiner's opinion.</p></div></div>`;
  if ($('#pzFetch')) $('#pzFetch').onclick = press(async own => { await api(`${recPath(county, apn)}/wells/fetch?radius=2`, {method: 'POST'}); toast('Asking the RRC for each well, one at a time — this takes a few minutes'); own.over = true; });     // (asked once is enough)
}

async function recRunsheet(h, county, apn, body) {
  body.innerHTML = '<p class="mute">Building the runsheet…</p>';
  const [a, n] = await Promise.all([api(`${recPath(county, apn)}/runsheet${recQS(county, apn)}`), api(`${recPath(county, apn)}/notes`)]);
  if (!a.instruments.length) { body.innerHTML = `<div class="card">${recNoDocs(h, county, apn)}</div>`; recBindSample(county, apn); return; }
  const notes = n.notes || {}, mine = !n.kept_back;          // (kept_back: an outside consultant on none of the tract's projects)
  const more = id => (n.left_out || []).includes(id);        // a note on file that is not shown as it stands
  const reads = ME.user.role === 'viewer';                   // (whose boxes are read only)
  const w = pvNames(partiesOf(a.instruments));
  const held = id => more(id) ? ' title="The note on file says more than this presentation shows. What you type here replaces it." placeholder="A note on file is not shown in this presentation. What you type here replaces it."' : '';
  body.innerHTML = `<div class="card" id="rsCard"><div class="row" style="margin-bottom:10px"><div><b>${esc(h.survey_label || '')}</b><div class="small mute">${a.instruments.length} instrument${a.instruments.length === 1 ? '' : 's'}${a.counts.first_year ? `, ${a.counts.first_year}–${a.counts.last_year}` : ''} · ${esc(h.county)} County, account ${esc(apn)}</div>${a.not_whole ? `<div class="small recHid" style="margin-top:4px"><b>${esc(a.not_whole)}</b></div>` : ''}</div>
      <span class="right"></span><button class="sm" id="rsPdf">Export PDF</button><button class="sm" id="rsXlsx">Export to Excel</button><button class="sm" id="rsCsv">CSV</button></div>
    <div class="tbl"><table class="rec-rs"><thead><tr><th class="n">No.</th><th>Instrument</th><th>Dated</th><th>Filed</th><th>Vol/Pg</th><th>Parties</th><th>Effect on title</th><th>Match</th>${mine ? '<th style="min-width:180px">Your notes</th>' : ''}</tr></thead><tbody>
    ${a.instruments.map(r => `<tr><td class="n">${r.no}</td><td><span class="dot k-${esc(r.class)}"></span>${esc(r.type)}</td><td class="mono small">${esc(r.dated || '')}</td><td class="mono small">${esc(r.filed || '')}</td><td class="mono small">${esc(r.ref)}</td><td class="small">${parties(r)}</td><td class="small">${w(r.effect)}</td><td>${mlab(r.match)}</td>${mine ? `<td><textarea class="rec-note" data-id="${esc(r.id)}" aria-label="notes on #${r.no}"${reads ? ` readonly title="An analyst or an admin writes the notes."${more(r.id) ? ' placeholder="A note on file is not shown in this presentation."' : ''}` : held(r.id)}>${esc(notes[r.id] || '')}</textarea>${more(r.id) && notes[r.id] ? `<div class="small mute recHid">The note on file says more than this presentation shows.${reads ? '' : ' What you type here replaces it.'}</div>` : ''}</td>` : ''}</tr>`).join('')}
    </tbody></table></div><div class="rec-foot">${mine ? '' : sentence(n.kept_back.file) + ' '}A working list for a landman or attorney, not a title opinion. Effects are read from the instruments by software; check each against the copy.</div></div>`;
  // a note is saved as its box is left; one that is left twice in a moment is saved in that order, and the last words stand
  body.querySelectorAll('.rec-note').forEach(t => { let last = Promise.resolve(); t.onchange = () => { const note = t.value;
    last = last.then(() => api(`${recPath(county, apn)}/notes`, {body: {id: t.dataset.id, note}})).then(r => { toast(r.kept ? 'The note on file stays as it was' : 'Note saved');
      if (!r.kept) { t.defaultValue = note; t.title = t.placeholder = ''; t.nextElementSibling?.remove(); } })                                                    // (what was kept beside it is replaced now)
      .catch(e => { if (!e.toasted && e.message !== 'sign in') toast(e.message, 5000); }); }; });
  const ex = f => download(`${recPath(county, apn)}/runsheet.${f}${recQS(county, apn)}`, undefined, `runsheet.${f}`);
  $('#rsPdf').onclick = () => ex('pdf'); $('#rsXlsx').onclick = () => ex('xlsx'); $('#rsCsv').onclick = () => ex('csv');
}

VIEWS.records = recordsView;


// ---- a county's delivered archive: every supplied page, read, searchable; documents with no tract match included
const ARCH_STATUS = {transcribed: 'read (typed text, machine)', partial: 'partly read', handwriting_unreadable: 'handwriting — not read by the local reader',
  image_mostly: 'drawing or image — for visual review', blank: 'blank (image checked)', duplicate: 'same scan as another page', failed: 'failed — queued to retry',
  'awaiting processing': 'not read yet'};
const archPage = (county, pid) => `/api/archive/${encodeURIComponent(county)}/page/${encodeURIComponent(pid)}`;
function archCoverageLine(c) {
  const st = c.pages_by_status || {};
  const read = c.pages_read || 0;
  return `<div class="rec-sample" style="background:var(--panel2,#f4f6f8);color:inherit">Searched <b>${fmt(read)}</b> pages read so far of <b>${fmt(c.pages_counted)}</b> pages counted in the delivery` +
    (c.paged_files_unknown_count ? ` (plus ${fmt(c.paged_files_unknown_count)} files whose page count is not known yet)` : '') +
    `. Of the pages read: ${Object.entries(st).map(([k, n]) => `${fmt(n)} ${esc(ARCH_STATUS[k] || k)}`).join(' · ') || 'none yet'}. ` +
    `${c.complete ? '' : '<b>Not the whole archive yet:</b> unread pages are not searched.'} <a class="ul" href="#/records/archive/Martin/coverage">Coverage →</a> <a class="ul" href="#/records/archive/Martin/review">Review queue →</a></div>`;
}

async function recArchive(county = 'Martin', mode, id, ...more) {
  county = decodeURIComponent(county || 'Martin');
  if (mode === 'doc') return recArchiveDoc(county, decodeURIComponent(id), more[0] === 'hl' ? {page: decodeURIComponent(more[1] || ''), lines: (more[2] || '').split(',').filter(x => x !== '').map(Number)} : null);
  if (mode === 'page') return recArchivePage(county, decodeURIComponent(id), more[0] === 'line' ? +more[1] : null);
  if (mode === 'coverage') return recArchiveCoverage(county);
  if (mode === 'review') return recArchiveReview(county, id ? decodeURIComponent(id) : '');
  const v = $('#view');
  const L = store.get('arch.last', {});
  v.innerHTML = recHeader(`${esc(county)} County · delivered archive`, 'Every page the county delivered, read and searchable.',
      'Instruments assembled from the scanned volumes, found by name, words, type, date or field — whether or not they match a tract. Machine readings, not reviewed; each value links to the page it came from.',
      `<a class="ul" href="#/records">← Land records</a>`) +
    `<div id="arCov"></div><div class="card"><form id="arForm" class="rec-search">
      <div style="grid-column:span 2"><label for="arQ">Words, names or a phrase in quotes</label><input id="arQ"${pvBox} value="${esc(L.q || '')}" placeholder='"right of way" highway'></div>
      <div><label for="arSeries">Series</label><select id="arSeries"><option value="">All</option>${L.series ? `<option selected>${esc(L.series)}</option>` : ''}</select></div>
      <div><label for="arKind">Type (title words)</label><input id="arKind" value="${esc(L.kind || '')}" placeholder="RELEASE"></div>
      <div><label for="arFrom">Dated from</label><input id="arFrom" value="${esc(L.from || '')}" placeholder="1946-01-01"></div>
      <div><label for="arTo">to</label><input id="arTo" value="${esc(L.to || '')}" placeholder="1950-12-31"></div>
      <div><label for="arField">Field (key:value)</label><input id="arField"${pvBox} value="${esc(L.field || '')}" placeholder="reference:Volume 42"></div>
      <div><button class="pri" type="submit" style="width:100%">Search</button></div></form></div><div id="arOut" style="margin-top:14px"></div>`;
  api(`/api/archive/${encodeURIComponent(county)}/coverage`, {quiet: true}).then(c => {
    $('#arCov').innerHTML = archCoverageLine(c);
    const on = $('#arSeries').value;                                   // (the one kept from the last search stands there from the start)
    $('#arSeries').innerHTML = '<option value="">All</option>' + (c.by_series || []).map(r => `<option ${r.series === on ? 'selected' : ''} value="${esc(r.series)}">${esc(r.series)}</option>`).join('');
  }).catch(e => { $('#arCov').innerHTML = `<div class="card">${esc(e.message || 'The archive is not loaded.')}</div>`; });
  const run = async () => {
    const val = id => $('#' + id).value.trim();
    const q = {q: val('arQ'), series: val('arSeries'), kind: val('arKind'), date_from: val('arFrom'), date_to: val('arTo'), field: val('arField')};
    store.set('arch.last', {q: q.q, series: q.series, kind: q.kind, from: q.date_from, to: q.date_to, field: q.field});
    const qs = new URLSearchParams(Object.entries(q).filter(([, x]) => x));
    const out = recOwn('#arOut'); out.innerHTML = '<p class="mute">Searching…</p>'; let r;
    try { r = await api(`/api/archive/${encodeURIComponent(county)}/search?${qs}`); } catch (err) { out.innerHTML = recFailed(err); return; }
    if (!out.isConnected) return;                                      // another was asked since
    $('#arCov').innerHTML = archCoverageLine(r.coverage);
    out.innerHTML = `<div class="card"><div class="up">${fmt(r.docs.length)} instruments${r.docs.length >= 50 ? ' (first 50)' : ''}</div>${recLeft(recHid(r, 'docs'), undefined, undefined, r.docs.length >= 50)}` +
      (r.docs.map(d => `<div class="rec-look arDoc"><a class="ul" href="#/records/archive/${encodeURIComponent(county)}/doc/${encodeURIComponent(d.doc_id)}"><b>${pvTitle(d.title || (d.kind === 'unread' ? 'Pages not read' : 'Untitled instrument'))}</b></a>
         <span class="small mute">· ${esc(d.series)} · ${esc(d.path.split('/').pop())} · file pages ${esc(String(d.first_page || '').split('#p')[1] || '?')}–${esc(String(d.last_page || '').split('#p')[1] || '?')}${d.date_first ? ` · dates ${esc(d.date_first)}${d.date_last !== d.date_first ? '–' + esc(d.date_last) : ''}` : ''} · boundary ${esc(d.boundary_confidence || d.status || '')}</span>
         <div class="small">${pvText(d.snip || '').replace(/\[/g, '<mark>').replace(/\]/g, '</mark>')}</div></div>`).join('') || (recHid(r, 'docs') ? '' : '<p class="mute">No instrument read so far matches.</p>')) + '</div>' +
      (r.other_pages.length || recHid(r, 'other_pages') ? `<div class="card" style="margin-top:12px"><div class="up">Pages matched only in unreliable machine text (${r.other_pages.length})</div><p class="small mute">${esc(r.note)}</p>${recLeft(recHid(r, 'other_pages'), 'page', undefined, r.other_pages.length >= 25)}` +
        r.other_pages.map(p => `<div class="rec-look"><a class="ul" href="#/records/archive/${encodeURIComponent(county)}/page/${encodeURIComponent(p.page_id)}">${esc(p.path.split('/').pop())}, file page ${esc(p.page_id.split('#p')[1])}</a> <span class="small mute">${esc(ARCH_STATUS[p.status] || p.status)}</span><div class="small">${pvText(p.snip || '')}</div></div>`).join('') + '</div>' : '');
  };
  $('#arForm').onsubmit = e => { e.preventDefault(); run(); };
  if (L.q || L.kind || L.field) run();
}

// a page image that will not load (the delivery's share out of reach) is replaced by the note it carries: one listener for
// the document, in the capture phase (an image's error event does not bubble, and the page's policy allows no inline handlers)
document.addEventListener('error', e => { const t = e.target; if (t && t.tagName === 'IMG' && t.dataset && t.dataset.missing && t.parentNode) t.parentNode.innerHTML = t.dataset.missing; }, true);

const PV_WHOLE = '<div class="pvbox" style="left:0;top:0;width:100%;height:100%"></div>';
function archImage(county, pg, boxes, toks, covers = []) {
  // the page image comes from the delivery's share a page at a time: when the share is out of reach, say so in place of a
  // broken image (and drop the highlights, which would float over nothing)
  const missing = `<div class="small mute" style="border:1px dashed #b9c3c9;border-radius:6px;padding:28px 18px;text-align:center;background:#f7f9fa">The page image is on the county delivery's share drive, which this server could not reach just now. The transcription beside it was read from that scan; the scan, not the transcription, is the record.</div>`;
  const img = `<img src="${archPage(county, pg.page_id)}.png" alt="page image: ${esc(pg.path || '')}, file page ${esc(String(pg.pos))}" style="width:100%;display:block" data-missing="${esc(missing)}">`;
  const W = pg.ocr_w || 1, H = pg.ocr_h || 1;
  // the whole of it, where nothing says on which lines a name stands: no party is known, the page is not read, or read turned
  const unsure = pg.rotated || !toks || !(pg.lines || []).length && !covers.length;
  const blur = PRIV && unsure ? PV_WHOLE : PRIV ? (pg.lines || []).filter((l, i) => pvLine(pg.lines, i, toks)).concat(covers).map(l => `<div class="pvbox" style="left:${(l[0] - 6) / W * 100}%;top:${(l[1] - 6) / H * 100}%;width:${(l[2] + 12) / W * 100}%;height:${(l[3] + 12) / H * 100}%"></div>`).join('') : '';   // covers: names placed by hand, where the transcription has no line (a signature)
  const hl = blur + (pg.rotated ? '' : (boxes || []).map(b => `<div class="hl ${b.kind}" style="left:${(b.x - 4) / W * 100}%;top:${(b.y - 4) / H * 100}%;width:${(b.w + 8) / W * 100}%;height:${(b.h + 8) / H * 100}%"></div>`).join(''));
  return `<div class="rec-page" style="position:relative">${img}${hl}</div>` + (pg.rotated ? `<p class="small mute">This page was read turned ${pg.rotated}°; highlights are not drawn on it.</p>` : '');
}

function archCite(pg) {
  return `${esc((pg.path || '').split('/').pop())}, file page ${esc(String(pg.pos))}${pg.label ? ` (printed page ${esc(pg.label)}, read from the ${esc(pg.label_where || 'margin')})` : ' (no printed page number read)'}`;
}

async function recArchiveDoc(county, docId, focus = null) {
  const v = $('#view');
  const d = await api(`/api/archive/${encodeURIComponent(county)}/doc/${encodeURIComponent(docId)}`);
  if (!d.doc_id) {
    v.innerHTML = recHeader(`${esc(county)} archive`, 'Recorded instrument', '', `<a class="ul" href="#/records/archive/${encodeURIComponent(county)}">← Archive search</a>`) + `<div class="card">This instrument is ${esc(d.why)}.</div>`;
    return;
  }
  const pages = d.page_info || [];
  const people = [...partiesOf(d.index || []), ...(d.page_parties || []), ...(d.fields || []).filter(f => /^party_/.test(f.key)).map(f => f.value)];
  const toks = people.length ? pvWords(people) : null;                 // null: nobody is named beside it, so any line of it may hold a name
  const pvt = t => PRIV && (!toks || hasToken(t, toks)) ? `<span class="pv">${esc(t)}</span>` : esc(t);
  const pvw = t => !toks ? pvText(t) : PRIV && toks.size ? esc(t).replace(new RegExp('\\b(' + [...toks].join('|') + ')\\b', 'gi'), m => `<span class="pv">${m}</span>`) : esc(t);   // the name's words only, in a sentence
  const checkedType = ((((d.research || []).find(r => r.check) || {}).check || {}).items || []).find(x => x.what === 'Instrument');
  const title = cleanTitle(d.title) || (checkedType ? checkedType.as_on_scan : '') || (d.kind === 'unread' ? `Pages not read (${ARCH_STATUS[d.status] || d.status})` : 'Untitled instrument');
  v.innerHTML = recHeader(`${esc(county)} archive · ${esc(d.series)}`, pvTitle(title),
      `${esc(d.path)} · file pages ${esc(String(d.first_page || '').split('#p')[1] || '?')}–${esc(String(d.last_page || '').split('#p')[1] || '?')} · boundary: ${esc(d.boundary_confidence || '—')} (${esc(d.boundary_start || '')}${d.boundary_end ? '; ' + esc(d.boundary_end) : ''}) · read quality ${fmt(d.ocr_conf, 0)}%`,
      `<a class="ul" href="#/records/archive/${encodeURIComponent(county)}">← Archive search</a> <a class="ul" href="/api/archive/${encodeURIComponent(county)}/doc/${encodeURIComponent(docId)}.csv">Export fields (CSV) ↓</a>`) +
    (d.research || []).map(r => `<div class="rec-sample rs-banner">Part of the research package for <a class="ul" href="#/records/tract/${encodeURIComponent(county)}/${encodeURIComponent(r.apn)}/research">${esc(r.title)}</a>${r.check ? ` · <b>checked against the scan</b>: ${esc(r.check.by)}, ${esc(r.check.at)}` : ''}</div>`).join('') +
    `<div class="rec-sample" style="background:var(--tint);color:var(--ink)">Machine reading and machine extraction${(d.research || []).some(r => r.check) ? ', with the values listed under <b>Checked against the scan</b> compared with the page image' : ', <b>not reviewed</b>'}. Each value is what the instrument's text states, linked to the page lines it came from — not a finding of present ownership, status or balance.</div>` +
    `<div class="grid" style="grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px;align-items:start">
      <div><div class="row" style="margin-bottom:6px;flex-wrap:wrap">${pages.map((p, n) => `<button class="sm arPg ${n === 0 ? 'pri' : ''}" data-n="${n}">p${esc(String(p.pos))}${p.label ? ' (' + esc(p.label) + ')' : ''}</button>`).join('')}</div>
        <div id="arImg"></div><p class="small mute" id="arCite"></p></div>
      <div class="grid" style="gap:12px">${(d.research || []).filter(r => r.check || (r.findings || []).length).map(r => `<div class="card rs-checked"><div class="up">Checked against the scan</div>
          <p class="small mute" style="margin:4px 0 8px">${r.check ? esc(r.check.by + ', ' + r.check.at + '. ') + pvw(r.check.note || '') : ''}</p>
          ${((r.check || {}).items || []).map(x => `<div class="rec-fieldrow rsItem" data-p="${esc(x.page_id || '')}" data-l="${esc((x.lines || []).join(','))}" data-b="${esc((x.box || []).join(','))}" style="cursor:pointer"><span class="lab">${esc(x.what)}</span><span class="v">${pvw(x.as_on_scan)}${x.note ? `<br><span class="small mute">${pvw(x.note)}</span>` : ''}${x.placed ? `<br><span class="small mute">${esc(x.placed)}</span>` : ''}${x.status && x.status !== 'matches' ? `<br><span class="small"><b>${esc(x.status)}</b>${x.machine ? ': machine read “' + pvw(x.machine) + '”' : ''}</span>` : ''}</span><span class="small mute n" style="white-space:nowrap">${esc(x.status === 'matches' ? '✓ matches' : '')}</span></div>`).join('')}
          ${(r.findings || []).map(f => `<div class="rec-look rsItem" data-p="${esc(f.page_id || '')}" data-l="${esc((f.lines || []).join(','))}" style="cursor:pointer"><b>${pvw(f.title)}</b><div class="small">“${pvw(f.quote)}”</div><div class="small mute">${pvw(f.why || '')}</div></div>`).join('')}</div>`).join('')}
        <div class="card"><div class="up" id="arTxH">Machine transcription of this page</div><p class="small mute" style="margin:4px 0 6px">What the reader took from the scan, line by line: the scan is the record. Click a line to find it on the page.</p><div id="arTx" class="rs-tx"></div></div>
        ${archDocLinks(county, d)}
        <div class="card"><div class="up">Fields (${(d.fields || []).length})</div><p class="small mute" style="margin:4px 0 8px">Click a value to see it on the page. ✓ ✗ ? record your check of it — kept apart from the machine's reading, with every earlier check.</p>${(d.fields || []).map((f, i) => `<div class="rec-fieldrow arF" data-i="${i}" style="cursor:pointer"><span class="lab">${esc(f.key.replace(/_/g, ' '))}${f.detail && (f.detail.kind || f.detail.what || f.detail.acreage_kind || f.detail.shape) ? `<br><span class="small mute">${esc(f.detail.kind || f.detail.what || f.detail.acreage_kind || f.detail.shape)}</span>` : ''}${f.detail && f.detail.closure ? `<br><span class="small mute">closure ${esc(f.detail.closure)} over ${fmt(f.detail.perimeter_ft)} ft — ${esc(f.detail.reading || '')}</span>` : ''}</span><span class="v">${pvt(f.value)}${f.value_iso ? ` <span class="small mute">(${esc(f.value_iso)})</span>` : ''}${f.detail && f.detail.parsed ? `<br><span class="small mute">${esc(Object.entries(f.detail.parsed).map(([k, x]) => k + ' ' + x).join(', '))}</span>` : ''}<span class="small arRv" data-t="field:${i}"></span></span><span class="small mute n">${fmt(f.ocr_conf)}%${pres() && f.value === NOT_SHOWN ? '' : `<br><span class="arChk" data-t="field:${i}" data-v="${esc(f.value)}" style="white-space:nowrap"><a class="ul" data-k="correct" title="correct as read">✓</a> <a class="ul" data-k="wrong" title="wrong: give the right value">✗</a> <a class="ul" data-k="unsure" title="cannot tell from the page">?</a></span>`}</span></div>`).join('') || '<p class="small mute">none extracted</p>'}</div>
        <div class="card"><div class="up">Clauses (${(d.clauses || []).length})</div>${(d.clauses || []).map((c, i) => `<div class="rec-look arC" data-i="${i}" style="cursor:pointer"><b>${esc(c.type.replace(/_/g, ' '))}</b>${c.detail && c.detail.fractions_as_written ? ` <span class="small">fractions as written: ${esc(c.detail.fractions_as_written.join(', '))}</span>` : ''}<div class="small">“${pvt(c.text)}”</div></div>`).join('') || '<p class="small mute">none found</p>'}</div>
        <details class="card"><summary class="up" style="cursor:pointer">Read text (${fmt((d.text || '').length)} characters)</summary><div class="rec-text" style="margin-top:8px;white-space:pre-wrap">${PRIV ? (d.text || '').split('\n').map(pvt).join('\n') : esc(d.text || '')}</div></details>
        <div class="card small">${(d.neighbours || []).map(n => `<a class="ul" href="#/records/archive/${encodeURIComponent(county)}/doc/${encodeURIComponent(n.doc_id)}">${n.doc_id < docId ? '← ' : ''}${pvTitle(n.title || n.kind)}${n.doc_id > docId ? ' →' : ''}</a>`).join(' · ') || ''}${recLeft(recHid(d, 'neighbours'))}</div></div></div>`;
  const boxesFor = (pid, lines, kind = 'term') => {
    const pg = pages.find(p => p.page_id === pid); if (!pg) return [];
    const want = new Set((lines || []).filter(l => l[0] === pid).map(l => l[1]));
    return (pg.lines || []).map((l, i) => [l, i]).filter(([l, i]) => want.has(i)).map(([l, i]) => ({x: l[0], y: l[1], w: l[2], h: l[3], kind, i}));
  };
  const show = (n, boxes) => {
    const pg = pages[n]; if (!pg) return;
    $('#arImg').innerHTML = archImage(county, pg, boxes, toks, (d.privacy_boxes || {})[pg.page_id]); $('#arCite').innerHTML = 'Source: ' + archCite(pg) + ` · <a class="ul" href="#/records/archive/${encodeURIComponent(county)}/page/${encodeURIComponent(pg.page_id)}">page record</a>`;
    v.querySelectorAll('.arPg').forEach(b => b.classList.toggle('pri', +b.dataset.n === n));
    const on = new Set((boxes || []).map(b => b.i));
    $('#arTxH').textContent = `Machine transcription of file page ${pg.pos}${pg.label ? ' (printed page ' + pg.label + ')' : ''}`;
    $('#arTx').innerHTML = (pg.lines || []).map((l, i) => `<div class="rs-line ${on.has(i) ? 'on' : ''} ${PRIV && (!toks || pvLine(pg.lines, i, toks)) ? 'pv' : ''}" data-i="${i}">${esc(l[5] || '')}</div>`).join('') || `<p class="small mute">${esc(ARCH_STATUS[pg.status] || pg.status || 'no text read')}</p>`;
    $('#arTx').querySelectorAll('.rs-line').forEach(e => e.onclick = () => { const L = pg.lines[+e.dataset.i]; show(n, [{x: L[0], y: L[1], w: L[2], h: L[3], kind: 'term', i: +e.dataset.i}]); });
    const first = $('#arTx').querySelector('.rs-line.on'); if (first) first.scrollIntoView({block: 'nearest'});
    const hb = $('#arImg').querySelector('.hl'); if (hb && focus) hb.scrollIntoView({block: 'center'});
  };
  v.querySelectorAll('.arPg').forEach(b => b.onclick = () => show(+b.dataset.n, []));
  const jump = (item, kind) => { const n = pages.findIndex(p => p.page_id === item.page_id); if (n >= 0) show(n, boxesFor(item.page_id, item.lines, kind)); };
  v.querySelectorAll('.arF').forEach(e => e.onclick = ev => { if (!ev.target.closest('.arChk')) jump(d.fields[+e.dataset.i]); });
  const RV = `/api/archive/${encodeURIComponent(county)}/doc/${encodeURIComponent(docId)}/reviews`;
  const showReviews = async () => {
    const own = turnOf($('#arTx')), r = await api(RV, {quiet: true}).catch(() => null); if (!r || !r.reviews || !own()) return;
    const last = {}; r.reviews.forEach(x => { last[x.target] = x; });
    v.querySelectorAll('.arRv').forEach(e => { const x = last[e.dataset.t]; e.innerHTML = x ? `<br><b>${x.verdict === 'correct' ? '✓ checked' : x.verdict === 'wrong' ? '✗ corrected' : '? unsure'}</b> by ${esc(x.by_email || 'a reviewer')}${x.corrected ? `: “${pvTitle(x.corrected)}”` : ''}${r.reviews.filter(y => y.target === e.dataset.t).length > 1 ? ` <span class="mute">(${r.reviews.filter(y => y.target === e.dataset.t).length} checks)</span>` : ''}` : ''; });
  };
  const mark = press(async (own, a) => {
    const box = a.closest('.arChk'); const k = a.dataset.k;
    let corrected = null;
    if (k === 'wrong') { const v = box.dataset.v; corrected = window.prompt('The value as the page has it:', pvTitle(v) === esc(v) ? v : ''); if (corrected === null) return; }
    await api(RV, {body: {target: box.dataset.t, verdict: k, corrected, value_as_read: box.dataset.v}});
    if (own.here()) showReviews(); else toast('Your check is on file');
  });
  v.querySelectorAll('.arChk a').forEach(a => a.onclick = ev => { ev.stopPropagation(); mark.call(a, ev); });
  showReviews();
  v.querySelectorAll('.arC').forEach(e => e.onclick = () => jump(d.clauses[+e.dataset.i]));
  v.querySelectorAll('.rsItem').forEach(e => e.onclick = () => {
    if (!e.dataset.p) return;
    const b = (e.dataset.b || '').split(',').filter(x => x !== '').map(Number), n = pages.findIndex(p => p.page_id === e.dataset.p);
    if (b.length === 4 && n >= 0) return show(n, [{x: b[0], y: b[1], w: b[2], h: b[3], kind: 'chk', i: -1}]);   // a box placed by hand on the scan
    jump({page_id: e.dataset.p, lines: e.dataset.l.split(',').filter(x => x !== '').map(x => [e.dataset.p, +x])}, 'chk'); });
  if (focus && focus.page) jump({page_id: focus.page, lines: focus.lines.map(x => [focus.page, x])}, 'chk'); else show(0, []);
}

const ARCH_LINK = {corroborated: 'corroborated — the index entry and the instrument\'s own text both place it here', candidate: 'candidate — one source places it here, the other is silent',
  conflict: 'conflict — the index places it here, the text names other land: to review', names_only: 'names only — not a match', same_survey_only: 'same survey, part not named — not a tract link'};
const ARCH_XREF = {resolved: 'opens', page_not_found: 'page not found in the volume read', not_read_yet: 'volume not read yet', not_delivered: 'volume not in the delivery',
  other_county: 'another county\'s records', not_located: 'not located'};

function archDocLinks(county, d) {
  const C = encodeURIComponent(county);
  const idx = d.index || [];
  const notes = [];
  if ((d.unread_pages || []).length) notes.push(`${d.unread_pages.length} page${d.unread_pages.length === 1 ? '' : 's'} inside it could not be machine-read (${esc([...new Set(d.unread_pages.map(u => ARCH_STATUS[u.status] || u.status))].join(', '))}): see the scan`);
  if ((d.duplicate_pages || []).length) notes.push(`${d.duplicate_pages.length} page${d.duplicate_pages.length === 1 ? ' is' : 's are'} the same scan as a page read elsewhere`);
  if ((d.shares_text_with || []).length) notes.push(`shares its page with index entr${d.shares_text_with.length === 1 ? 'y' : 'ies'} ${esc(d.shares_text_with.join(', '))}; the division within the page was not found`);
  if ((d.possible_unindexed_starts || []).length) notes.push(`possible instrument${d.possible_unindexed_starts.length === 1 ? '' : 's'} with no index entry inside its range: ${d.possible_unindexed_starts.map(x => `“${pvText(x.text)}” (${esc(x.page_id.split('#')[1])})`).join('; ')}`);
  if (d.index_basis) notes.push(esc(d.index_basis));
  const tr = d.tracts || [];
  const shown = tr.filter(t => !['names_only', 'same_survey_only'].includes(t.status));
  const hidden = tr.length - shown.length;
  return (idx.length ? `<div class="card"><div class="up">County index (${idx.length} entr${idx.length === 1 ? 'y' : 'ies'})</div>${idx.map(e => `<div class="rec-fieldrow"><span class="lab">${esc(e.type || '—')}${e.inst_no ? `<br><span class="small mute">Inst. ${esc(e.inst_no)}</span>` : ''}</span><span class="v">${(e.grantors || []).map(pv).join('; ')} → ${(e.grantees || []).map(pv).join('; ')}<br><span class="small mute">filed ${esc(e.filed || '—')} · ${esc(e.series || '')} Vol ${esc(e.volume || '')} Pg ${esc(e.page || '')} · ${esc(e.status === 'confirmed' ? 'a party named in the index is on the page' : 'page found by its number only')}</span></span><span class="small mute n">${esc(e.index_id.startsWith('IB-') ? 'index book' : 'return log')}</span></div>`).join('')}</div>`
      : `<div class="card small"><div class="up">County index</div>No index entry located for this instrument${d.kind === 'instrument' ? ' — listed among the instruments scanned but not indexed' : ''}.</div>`) +
    (notes.length ? `<div class="card small"><div class="up">Notes on the pages</div>${notes.map(n => `<div>· ${n}</div>`).join('')}</div>` : '') +
    `<div class="card"><div class="up">Land</div>${shown.map(t => `<div class="rec-look"><a class="ul" href="#/records/tract/${C}/${encodeURIComponent(t.apn)}/documents">${esc(t.apn)}</a> <span class="small"><b>${esc((ARCH_LINK[t.status] || t.status).split(' — ')[0])}</b> — ${esc((ARCH_LINK[t.status] || '').split(' — ').slice(1).join(' — '))}</span>
        ${t.detail.index ? `<div class="small mute">Index: ${esc(t.detail.index.match)} — ${esc(t.detail.index.why || '')}</div>` : ''}${t.detail.text ? `<div class="small mute">Text (${esc(t.detail.text.page_id.split('#')[1])}): “${esc(t.detail.text.as_written)}” — ${esc(t.detail.text.why)}</div>` : ''}</div>`).join('') ||
      '<p class="small mute">No tract is placed by its index entry or its text.</p>'}${hidden ? `<p class="small mute">${hidden} more tie${hidden === 1 ? '' : 's'} by a party's name only, or by the survey without the part — not tract links.</p>` : ''}</div>` +
    `<div class="card"><div class="up">Cites (${(d.cites || []).length}) · cited by (${(d.cited_by || []).length})</div>${(d.cites || []).map(x => `<div class="small">${esc(x.as_written)} — ${x.to_doc ? `<a class="ul" href="#/records/archive/${C}/doc/${encodeURIComponent(x.to_doc)}">${pvTitle(cleanTitle(x.to_title) || 'the instrument at ' + String(x.to_page_id || '').replace('#p', ', file page '))}</a>` : esc(ARCH_XREF[x.status] || x.status)}${x.detail && x.detail.how && x.status === 'resolved' ? ` <span class="mute">(${esc(x.detail.how)})</span>` : ''}</div>`).join('')}
      ${(d.cited_by || []).map(x => `<div class="small">← <a class="ul" href="#/records/archive/${C}/doc/${encodeURIComponent(x.from_doc)}">${pvTitle(cleanTitle(x.from_title) || 'An instrument in ' + (x.series || 'the archive') + ', file page ' + String(x.page_id || '').split('#p')[1])}</a> cites it as “${esc(x.as_written)}”</div>`).join('') || ((d.cites || []).length ? '' : '<p class="small mute">none</p>')}</div>`;
}

function archTractCard(county, t) {
  const C = encodeURIComponent(county);
  const docs = (t.docs || []).filter(r => !['names_only', 'same_survey_only'].includes(r.link));
  const hid = recHid(t, 'docs');
  if (!docs.length) return hid ? `<div class="card" style="margin-top:14px"><div class="up">In the delivered archive</div>${recLeft(hid)}</div>` : '';
  return `<div class="card" style="margin-top:14px"><div class="up">In the delivered archive (${docs.length})</div>
    <p class="small mute">From the county's scanned volumes, by filing date. ${esc(t.note)}</p>${recLeft(hid)}
    <div class="tbl"><table><thead><tr><th>Filed</th><th>Dates in its text</th><th>Instrument</th><th>Series</th><th>Link</th><th></th></tr></thead><tbody>${docs.map(r => `<tr><td class="mono small">${esc(r.date_filed || '—')}</td><td class="mono small mute">${esc(r.date_first || '')}${r.date_last && r.date_last !== r.date_first ? ' – ' + esc(r.date_last) : ''}</td><td>${pvTitle(r.title || r.index_types || 'Untitled')}</td><td class="small">${esc(r.series || '')}</td><td class="small"><b>${esc((ARCH_LINK[r.link] || r.link).split(' — ')[0])}</b></td><td><a class="ul" href="#/records/archive/${C}/doc/${encodeURIComponent(r.doc_id)}">Scan →</a></td></tr>`).join('')}</tbody></table></div>
    <div style="margin-top:10px"><button class="sec" id="rdHist">History by kind of interest</button><div id="rdHistOut"></div></div></div>`;
}

function archHistory(county, h) {
  const C = encodeURIComponent(county);
  return `<div class="rec-sample" style="margin-top:10px">${esc(h.note)}</div>${recLeft(recHid(h, 'lanes'))}` + Object.entries(h.lanes).map(([lane, items]) => `<h4 style="margin:14px 0 6px">${esc(lane)} (${items.length})</h4>` +
    items.map(e => `<div class="rec-look"><span class="mono small">${esc(e.date_filed || e.date_first || '—')}</span>${e.date_filed_from ? ` <span class="small mute">filed, from ${esc(e.date_filed_from)}</span>` : ''} · <a class="ul" href="#/records/archive/${C}/doc/${encodeURIComponent(e.doc_id)}">${pvTitle(e.title || 'Untitled')}</a> <span class="small mute">${esc((ARCH_LINK[e.link] || e.link).split(' — ')[0])}</span>
      ${(e.states || []).map(st => `<div class="small" style="margin-left:12px"><b>${esc(st.type)}</b>${st.fractions_as_written ? ` (fractions as written: ${esc(st.fractions_as_written.join(', '))})` : ''} — it states: “${pvText(st.text)}” <a class="ul" href="#/records/archive/${C}/page/${encodeURIComponent(st.page_id)}">${esc(String(st.page_id || '').split('#')[1] || '')}</a></div>`).join('')}</div>`).join('')).join('');
}

async function recArchiveReview(county, kind) {
  const v = $('#view'); const C = encodeURIComponent(county);
  const r = await api(`/api/archive/${C}/review?limit=200${kind ? '&kind=' + encodeURIComponent(kind) : ''}`);
  v.innerHTML = recHeader(`${esc(county)} archive`, 'Review queue', 'What a person should look at: instruments whose boundary or land could not be settled by machine, citations that did not resolve in volumes already read, possible instruments the index does not list.',
      `<a class="ul" href="#/records/archive/${C}">← Archive search</a>`) +
    `<div class="row" style="margin-bottom:10px;flex-wrap:wrap"><a class="chip ${kind ? '' : 'on'}" href="#/records/archive/${C}/review">All ${fmt(Object.values(r.counts).reduce((a, n) => a + n, 0))}</a>${Object.entries(r.counts).map(([k, n]) => `<a class="chip ${k === kind ? 'on' : ''}" href="#/records/archive/${C}/review/${encodeURIComponent(k)}">${esc(k)} ${fmt(n)}</a>`).join('')}</div>${recDev() ? `<p class="small mute">The figures above count the whole queue, what is ${NOT_SHOWN} too.</p>` : ''}${recLeft(recHid(r, 'items'), 'item', undefined, r.items.length >= 200)}${r.items.length >= 200 ? '<p class="small mute">The first 200 are listed.</p>' : ''}` +
    `<div class="card"><table class="tbl"><thead><tr><th>Kind</th><th>Instrument</th><th>Page</th><th>Detail</th></tr></thead><tbody>${r.items.map(x => `<tr><td class="small">${esc(x.kind)}</td><td>${x.doc_id ? `<a class="ul" href="#/records/archive/${C}/doc/${encodeURIComponent(x.doc_id)}">${x.title ? pvTitle(x.title) : esc(x.doc_id)}</a>` : ''}${x.apn ? ` · tract <a class="ul" href="#/records/tract/${C}/${encodeURIComponent(x.apn)}/documents">${esc(x.apn)}</a>` : ''}</td><td class="mono small">${x.page_id ? `<a class="ul" href="#/records/archive/${C}/page/${encodeURIComponent(x.page_id)}">${esc(x.page_id.split('#')[1])}</a>` : ''}</td><td class="small">${pvText(x.detail || '')}</td></tr>`).join('') || '<tr><td colspan="4" class="mute">Nothing queued.</td></tr>'}</tbody></table></div>`;
}

async function recArchivePage(county, pageId, line = null) {
  const v = $('#view');
  const pg = await api(archPage(county, pageId));
  if (pg.why && !pg.page_id) {
    v.innerHTML = recHeader(`${esc(county)} archive`, 'Page', '', `<a class="ul" href="#/records/archive/${encodeURIComponent(county)}">← Archive search</a>`) + `<div class="card">This page is ${esc(pg.why)}.</div>`;
    return;
  }
  const ix = pg.index_entries || [];
  const ixLeft = recLeft(recHid(pg, 'index_entries'), 'index entry', 'index entries');
  const ixCard = `<div class="card"><div class="up">Index entries read from this page (${ix.length})</div>${ixLeft}
    <p class="small mute" style="margin:4px 0 8px">The reading of the clerk's handwriting, line by line: parties, the land as written, the kind of instrument, the dates and the book and page it points to. A machine reading, not checked line by line; a line compared with the scan says so.</p>
    <div class="tbl"><table><thead><tr><th class="n">Line</th><th>Grantor → grantee</th><th>Land as written</th><th>Kind</th><th>Filed</th><th>Book, page</th></tr></thead><tbody>
    ${ix.map(e => `<tr class="${e.line === line ? 'rs-on' : ''}" id="ixL${e.line}"><td class="n mono">${e.line}</td><td class="small">${(e.grantors || []).map(pv).join('; ')} → ${(e.grantees || []).map(pv).join('; ')}</td><td class="small">${esc(e.legal_raw || '')}</td><td class="small">${esc(e.type || '')}</td><td class="mono small">${esc(e.filed || '')}</td><td class="mono small">${esc(e.volume || '')}, ${esc(e.page || '')}</td></tr>` +
      (e.check ? `<tr class="${e.line === line ? 'rs-on' : ''}"><td></td><td colspan="5" class="small"><b>Checked against the scan</b> <span class="mute">(${esc(e.check.by)}, ${esc(e.check.at)})</span>${(e.check.items || []).map(x => `<div>${esc(x.what)}: ${pvText(x.as_on_scan)}${x.status && x.status !== 'matches' ? ` <b>${esc(x.status)}</b>${x.machine ? ' (machine read “' + pvText(x.machine) + '”)' : ''}` : ' ✓'}</div>`).join('')}${e.check.note ? `<div class="mute">${pvText(e.check.note)}</div>` : ''}</td></tr>` : '')).join('')}</tbody></table></div></div>`;
  v.innerHTML = recHeader(`${esc(county)} archive · ${esc(pg.series || '')}`, `${esc((pg.path || '').split('/').pop())}, file page ${esc(String(pg.pos))}`,
      `${ix.length ? `${ix.length} index entries read from the handwriting, listed beside the page; the page is not transcribed as running text` : esc(ARCH_STATUS[pg.status] || pg.status)}${pg.mean_conf != null ? ` · machine read quality ${fmt(pg.mean_conf, 0)}%` : ''}${pg.label ? ` · printed page ${esc(pg.label)}` : ''}${pg.duplicate_of ? ` · same scan as <a class="ul" href="#/records/archive/${encodeURIComponent(county)}/page/${encodeURIComponent(pg.duplicate_of)}">${esc(pg.duplicate_of)}</a>` : ''}`,
      `<a class="ul" href="#/records/archive/${encodeURIComponent(county)}">← Archive search</a>`) +
    (pg.reliability ? `<div class="rec-sample">${esc(pg.reliability)}</div>` : '') +
    `<div class="grid" style="grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px;align-items:start"><div>${pg.status === 'awaiting processing' ? `<div class="rec-page" style="position:relative"><img src="${archPage(county, pageId)}.png" style="width:100%;display:block" alt="page image">${!PRIV ? '' : /^Index Books\//.test(pg.path || '') ? '<div class="pvbox" style="left:13.5%;top:7%;width:37.5%;height:91%"></div>' : PV_WHOLE}</div>` : archImage(county, pg, [])}<p class="small mute">Source: ${archCite(pg)}</p></div>
     ${ix.length ? ixCard : `${ixLeft}<div class="card"><div class="up">Machine text</div><div class="rec-text" style="white-space:pre-wrap">${pg.text ? pvText(pg.text) : '(none)'}</div></div>`}</div>`;
  const on = line != null && $('#ixL' + line); if (on) on.scrollIntoView({block: 'nearest'});
}

async function recArchiveCoverage(county) {
  const v = $('#view');
  const c = await api(`/api/archive/${encodeURIComponent(county)}/coverage`);
  v.innerHTML = recHeader(`${esc(county)} archive`, 'Coverage', 'Every supplied file and page, and what has happened to it. Counts come from the manifest and the stored page results.',
      `<a class="ul" href="#/records/archive/${encodeURIComponent(county)}">← Archive search</a>`) +
    archCoverageLine(c) +
    `<div class="card"><table class="tbl"><thead><tr><th>Series</th><th class="n">Files</th><th class="n">Pages counted</th><th class="n">Files, count unknown</th><th class="n">Pages read</th></tr></thead><tbody>` +
    (c.by_series || []).map(r => `<tr><td>${esc(r.series)}</td><td class="n">${fmt(r.files)}</td><td class="n">${fmt(r.pages_supplied)}</td><td class="n">${fmt(r.files_unknown_count)}</td><td class="n">${fmt(r.pages_read)}</td></tr>`).join('') +
    `</tbody></table><p class="small mute">${esc(c.note)}. Built ${esc(c.built || '—')}. <a class="ul" href="/api/archive/${encodeURIComponent(county)}/report.json">Machine-readable report (JSON) ↓</a></p></div><div class="card" style="margin-top:14px"><div class="up">Instruments read, by decade</div><p class="small mute">Dated by the filing date the county's index gives, else by the first date the instrument's own text states.</p><table class="tbl"><thead><tr><th>Decade</th><th class="n">Instruments</th><th class="n">Dated by the index</th><th class="n">By their text</th></tr></thead><tbody>${Object.entries(c.instruments_by_decade || {}).map(([d, r]) => `<tr><td>${esc(d)}</td><td class="n">${fmt(r.instruments)}</td><td class="n">${fmt(r.dated_by_index)}</td><td class="n">${fmt(r.dated_by_text)}</td></tr>`).join('')}</tbody></table></div><div id="arVols" style="margin-top:14px"><p class="mute">Loading volumes…</p></div>`;
  const vv = await api(`/api/archive/${encodeURIComponent(county)}/volumes`);
  const vols = vv.volumes || [];
  const state = r => r.files_unknown_count && !r.pages_read ? 'count not known yet' : !r.pages_read ? 'not read yet' : r.pages_read < r.pages_counted ? 'reading' : 'read';
  $('#arVols').innerHTML = `<div class="card"><div class="up">By volume (${fmt(vols.length)})</div><p class="small mute">One row a volume file, or a folder of page images. Pages in text: read as typed text by machine; not machine-readable: handwriting, drawings and images, kept for review and viewable as scans. Dates are those the instruments read so far state.</p>
    <div class="tbl" style="max-height:640px;overflow:auto"><table class="tbl"><thead><tr><th>Series</th><th>Volume</th><th class="n">Pages counted</th><th class="n">Read</th><th class="n">In text</th><th class="n">Not machine-readable</th><th class="n">Instruments</th><th>Dates stated</th><th>State</th></tr></thead><tbody>${vols.map(r => `<tr><td class="small">${esc(r.series)}</td><td class="small">${esc(r.unit.split('/').filter(Boolean).pop())}${r.files > 1 ? ` <span class="mute">(${fmt(r.files)} files)</span>` : ''}</td><td class="n">${r.files_unknown_count ? (r.pages_counted ? fmt(r.pages_counted) + '+' : '?') : fmt(r.pages_counted)}</td><td class="n">${fmt(r.pages_read)}</td><td class="n">${fmt(r.pages_text)}</td><td class="n">${fmt(r.pages_not_machine_readable)}</td><td class="n">${fmt(r.instruments)}</td><td class="mono small">${esc(r.dates_stated_from || '')}${r.dates_stated_to ? ' – ' + esc(r.dates_stated_to) : ''}</td><td class="small">${state(r)}</td></tr>`).join('')}</tbody></table></div></div>`;
}
