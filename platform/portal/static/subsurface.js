// Renovo Subsurface — the viewer. Every number shown is the scene's own (/api/v1/subsurface/scene), measured on the
// true geometry: the vertical exaggeration changes the drawing, never a measurement.
import * as THREE from '/vendor/three/three.module.min.js';
import { OrbitControls } from '/vendor/three/OrbitControls.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (v, d = 0, u = '') => (v === null || v === undefined || Number.isNaN(v)) ? 'not on file' : Number(v).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d }) + (u ? ' ' + u : '');
const API = '/api/v1/subsurface';
const params = new URLSearchParams(location.search);
const PID = params.get('pid') || 'tx:48317:a346:bB:s70';
const RADIUS = params.get('radius_mi') || '';
const CLASS_COLOR = { A: 0x39d07a, B: 0xffb648, C: 0x9aa6b4, D: 0xb48cff };
const SEL = 0x38c6d9;

const state = {
  sc: null, ve: 1, ug: 0.7, sf: 0.35, colorBy: 'class', selected: null, hover: null, measure: false, mpts: [],
  layers: { boundary: true, curtain: false, wellsA: true, wellsB: true, wellsC: true, wellsD: true, perfs: true, water: true, uic: false, prot: false, aquifers: false, gwdb: false, gcd: false, pipes: false, picks: false, contours: false, grid: true },
  formOn: {}, formOp: {}, time: null, timeAvail: false, tlFrom: null, playing: false, slice: 1, dwin: { from: null, to: null }, secAz: '', secW: 1000, secDeg: 45, secOff: 0, secLine: null, secDrawing: false, secPts: [], filters: {},
  compareIn: 'scene', useAlloc: false, area: null, prodCache: {},
};

// ------------------------------------------------------------------------------------------------ the renderer ---
const vp = $('#viewport');
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
renderer.localClippingEnabled = true;
vp.appendChild(renderer.domElement);
const scene3 = new THREE.Scene();
const persp = new THREE.PerspectiveCamera(45, 1, 10, 400000);
const ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, -400000, 400000);
let camera = persp;
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true; controls.dampingFactor = 0.12; controls.screenSpacePanning = true;
scene3.add(new THREE.AmbientLight(0xffffff, 0.55));
const sun = new THREE.DirectionalLight(0xffffff, 1.1); sun.position.set(6000, 12000, 4000); scene3.add(sun);
const groups = {};
for (const k of ['boundary', 'curtain', 'wellsA', 'wellsB', 'wellsC', 'wellsD', 'perfs', 'water', 'picks', 'contours', 'grid', 'forms', 'marks', 'measure', 'county', 'basin', 'inventory', 'area', 'secline', 'tracts', 'uic', 'prot', 'aquifers', 'gwdb', 'gcd', 'pipes']) {
  groups[k] = new THREE.Group(); scene3.add(groups[k]);
}
// The Layers panel's order is the draw order: the first is drawn last, over the others where they are see-through
// (formation surfaces, walls, contours); solid paths still hide what lies behind them by depth.
const ORDER0 = ['boundary', 'curtain', 'wellsB', 'wellsA', 'wellsC', 'wellsD', 'perfs', 'water', 'uic', 'prot', 'aquifers', 'gwdb', 'gcd', 'pipes', 'picks', 'contours', 'forms', 'grid'];
const clipSlice = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1e9);
const clipA = new THREE.Plane(new THREE.Vector3(1, 0, 0), 1e9), clipB = new THREE.Plane(new THREE.Vector3(-1, 0, 0), 1e9);
// the depth window: keep from a depth below the scene's ground (y at or below -from·ve) to a deeper one (at or above -to·ve)
const clipTop = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0), clipBot = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
const SHALLOW_FT = 3000, SHALLOW_VE = 4;   // the shallow preset: the surface to 3,000 ft, at 4x exaggeration or more
renderer.clippingPlanes = [];
const pickables = [];

function resize() {
  const w = vp.clientWidth || 800, h = vp.clientHeight || 600;
  renderer.setSize(w, h, false); renderer.domElement.style.width = w + 'px'; renderer.domElement.style.height = h + 'px';
  persp.aspect = w / h; persp.updateProjectionMatrix();
  const span = (state.extent || 12000);
  ortho.left = -span * w / h / 2; ortho.right = span * w / h / 2; ortho.top = span / 2; ortho.bottom = -span / 2; ortho.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(vp);

// local frame: x east, y north, z elevation (ft) -> three: (x, (z - ground) * ve, -y)
const W = (x, y, z) => new THREE.Vector3(x, (z - state.ground) * state.ve, -y);
const unW = v => ({ x: v.x, y: -v.z, z: v.y / state.ve + state.ground });

class Polyline3 extends THREE.Curve {
  constructor(pts) { super(); this.pts = pts; this.len = [0];
    for (let i = 1; i < pts.length; i++) this.len.push(this.len[i - 1] + pts[i].distanceTo(pts[i - 1])); }
  getPoint(t, out = new THREE.Vector3()) {
    const L = this.len[this.len.length - 1] * t; let i = 1;
    while (i < this.len.length - 1 && this.len[i] < L) i++;
    const a = this.pts[i - 1], b = this.pts[i], seg = (this.len[i] - this.len[i - 1]) || 1;
    return out.copy(a).lerp(b, Math.min(1, Math.max(0, (L - this.len[i - 1]) / seg)));
  }
}

// ---------------------------------------------------------------------------------------------- colour modes ---
const RAMP = ['#2b4a8c', '#2f7fb8', '#36b3a6', '#9bd35a', '#f2d23d', '#f28b30', '#e0473c'];
function rampColor(f) {
  if (f === null || Number.isNaN(f)) return new THREE.Color(0x56606c);
  f = Math.min(1, Math.max(0, f)); const i = f * (RAMP.length - 1), lo = Math.floor(i), hi = Math.min(RAMP.length - 1, lo + 1);
  return new THREE.Color(RAMP[lo]).lerp(new THREE.Color(RAMP[hi]), i - lo);
}
// each numeric colour mode: its unit, and what the figure is (said on the legend)
const RAMP_MODES = {
  cum_oil: ['bbl', 'a well\'s own oil to date; a lease of several wells is shared and not coloured'],
  first12_oil: ['bbl', 'a well\'s own first twelve months\' oil; a shared lease is not coloured'],
  per1000_first12: ['bbl / 1,000 ft', 'first twelve months\' oil and condensate a thousand completed feet, a well\'s own'],
  per1000_cum: ['bbl / 1,000 ft', 'oil and condensate to date a thousand completed feet, a well\'s own'],
  month_oil: ['bbl', 'oil and condensate reported for the timeline\'s month (the newest held without a date)'],
  cum_gas: ['mcf', 'a well\'s own gas to date, gas-well and casinghead gas together; a shared lease is not coloured'],
  first12_gas: ['mcf', 'a well\'s own first twelve months\' gas, gas-well and casinghead together; a shared lease is not coloured'],
  month_gas: ['mcf', 'gas reported for the timeline\'s month, gas-well and casinghead together (the newest held without a date)'],
  gor: ['scf/bbl', 'gas-oil ratio to date, a well\'s own'],
  decline: ['%', 'first-year decline of the fitted curve (modelled); a weak fit is left uncoloured'],
  eur: ['bbl', 'modelled recovery from the fitted curve: a research estimate, not reserves; weak fits left out'],
  water_cut: ['%', 'water cut of the latest well test filed, not a production volume'],
  tvd: ['ft', 'landing true vertical depth, as drawn'],
  lateral: ['ft', 'lateral length on file'], water: ['gal', 'completion water (FracFocus base water)'],
  intensity: ['gal/ft', 'completion water a lateral foot'], proppant: ['lb/ft', 'proppant a lateral foot (FracFocus)'],
  year: ['', 'completion year'],
};
const CAT = ['#ffb648', '#38c6d9', '#b48cff', '#39d07a', '#ff7a7a', '#e2d36b', '#7fa7ff', '#f29bd2', '#9aa6b4', '#62d6b4'];
function mon(w) { return ((w.production || {}).monthly) || {}; }
function own(w) { const mo = mon(w); return mo.held ? mo.basis === 'well' : (w.production || {}).basis === 'well'; }
function monthOil(w, col = 1) {    // the month's oil and condensate (col 1) or gas (col 2) at the timeline's date, a well's own months only
  const a = state.area; if (!a || !own(w)) return null;
  const e = a.wells[w.api]; if (!e || !e.months) return null;
  const t = state.time ? +state.time.slice(0, 7).replace('-', '') : (a.newest_month ? +a.newest_month.replace('-', '') : null);
  if (!t) return null;
  const row = e.months.find(r => r[0] === t);
  return row ? row[col] : (e.months.length && e.months[0][0] <= t ? 0 : null);
}
function gasOf(c) {   // gas-well gas and casinghead gas together; unknown when either part is
  const g = c.gas_mcf, h = c.casinghead_mcf;
  return typeof g === 'number' && typeof h === 'number' ? g + h : null;
}
function allocPer(w, k) {    // a shared-lease well's modelled figure, only where the viewer asks for allocations
  const a = mon(w).allocated; if (!state.useAlloc || !a || !a.methods || !a.methods.test) return null;
  return a.methods.test[k] ?? null;
}
function metric(w, m) {
  const p = w.production || {}, c = w.completion || {}, f = c.frac || {};
  const mm = mon(w).metrics || {}, dc = mon(w).decline || {}, per = mm.per_1000_ft || {};
  switch (m) {
    case 'cum_oil': return own(w) && p.cumulative ? p.cumulative.oil_bbl : null;
    case 'first12_oil': return own(w) && p.first_12_months ? p.first_12_months.oil_bbl : null;
    case 'per1000_first12': return per.first_12_liquids_bbl ?? allocPer(w, 'first_12_per_1000_ft');
    case 'per1000_cum': return per.cumulative_liquids_bbl ?? allocPer(w, 'cumulative_per_1000_ft');
    case 'gor': return own(w) ? (mm.gor_scf_per_bbl ?? null) : null;
    case 'decline': return (dc.first_year_decline ?? null) === null || dc.quality === 'weak' ? null : dc.first_year_decline * 100;
    case 'eur': return dc.quality === 'weak' ? null : (dc.modelled_recovery_bbl ?? null);
    case 'month_oil': return monthOil(w);
    case 'cum_gas': return own(w) && p.cumulative ? gasOf(p.cumulative) : null;
    case 'first12_gas': return own(w) && p.first_12_months ? gasOf(p.first_12_months) : null;
    case 'month_gas': return monthOil(w, 2);
    case 'water_cut': { const t = mm.water_cut_from_test; return t && t.value !== null && t.value !== undefined ? t.value * 100 : null; }
    case 'tvd': return (w.derived || {}).landing_tvd_ft ?? null;
    case 'proppant': return (f.proppant_lb && (w.depths || {}).lateral_ft) ? f.proppant_lb / w.depths.lateral_ft : null;
    case 'lateral': return (w.depths || {}).lateral_ft ?? null;
    case 'water': return f.base_water_gal ?? null;
    case 'intensity': return (f.base_water_gal && (w.depths || {}).lateral_ft) ? f.base_water_gal / w.depths.lateral_ft : null;
    case 'year': { const d = (w.dates || {}).completed || (w.dates || {}).permit_issued; return d ? +d.slice(0, 4) : null; }
  }
  return null;
}
const BANDS = [[0, 5000], [5000, 7500], [7500, 10000], [10000, 12500], [12500, 15000], [15000, 1e9]];
function groupOf(w, g) {   // the comparison group a percentile is read within
  if (g === 'landing') return (w.landing || {}).unit || null;
  if (g === 'vintage') { const d = (w.dates || {}).completed; return d ? d.slice(0, 4) : null; }
  if (g === 'lateral') { const l = (w.depths || {}).lateral_ft; const b = l ? BANDS.find(([a, z]) => l >= a && l < z) : null; return b ? b[0] : null; }
  return 'scene';
}
function rankOf(m) {   // percentile within the well's comparison group, among wells that have the value; the others grey
  const g = state.compareIn || 'scene', groups = {};
  for (const w of state.sc.wells) {
    const v = metric(w, m), k = groupOf(w, g);
    if (v === null || v === undefined || k === null) continue;
    (groups[k] = groups[k] || []).push(v);
  }
  Object.values(groups).forEach(a => a.sort((x, y) => x - y));
  state.groupSizes = Object.fromEntries(Object.entries(groups).map(([k, a]) => [k, a.length]));
  return (v, w) => {
    if (v === null || v === undefined) return null;
    const a = groups[w ? groupOf(w, g) : 'scene']; if (!a || !a.length) return null;
    return a.length === 1 ? 0.5 : a.findIndex(x => x >= v) / (a.length - 1);
  };
}
function catKey(w, m) {
  if (m === 'class') return w.class;
  if (m === 'status') return w.status.split(' (')[0].split(' since')[0];
  if (m === 'landing') return (w.landing || {}).unit || (w.horizontal ? 'not read' : 'vertical');
  if (m === 'period') return periodKey(w);
  if (m === 'operator') { const mo = mon(w); return mo.held ? (mo.operator_no ? 'P-5 ' + mo.operator_no : (mo.operators_now || []).length > 1 ? 'more than one' : 'none on file') : 'no months held'; }
  return null;
}
function wellColor(w) {
  const m = state.colorBy;
  if (m === 'class') return new THREE.Color(CLASS_COLOR[w.class]);
  if (m === 'status' || m === 'landing' || m === 'operator' || m === 'period') {
    const keys = state.catKeys || [];
    const k = catKey(w, m), i = keys.indexOf(k);
    return new THREE.Color(i < 0 ? '#9aa6b4' : CAT[i % CAT.length]);
  }
  return rampColor(state.rank ? state.rank(metric(w, m), w) : null);
}

// ------------------------------------------------------------------------------------------------ the scene ---
function clearGroup(g) { while (g.children.length) { const o = g.children.pop(); o.geometry && o.geometry.dispose(); o.material && (Array.isArray(o.material) ? o.material.forEach(m => m.dispose()) : o.material.dispose()); } }

function visibleByFilter(w) {
  const f = state.filters;
  if (f.profile === 'h' && !w.horizontal) return false;
  if (f.profile === 'v' && w.horizontal) return false;
  if (f.status && !w.status.toLowerCase().includes(f.status)) return false;
  if (f.landing && ((w.landing || {}).unit || '') !== f.landing) return false;
  if (f.operator && ((state.opOf || {})[w.api] || [])[0] !== f.operator) return false;
  if (f.only && !f.only.has(w.api)) return false;
  if (f.under && !((w.relation || {}).path_under_property_plan_ft > 0)) return false;
  if (f.since && !(((w.dates || {}).completed || '') >= String(f.since))) return false;
  if (f.extreme && RAMP_MODES[state.colorBy] && state.rank) {   // the top or bottom of the colouring, within its group
    const r = state.rank(metric(w, state.colorBy), w), q = EXTREMES[f.extreme];
    if (r === null || !q) return false;
    if (q[0] === 'top' ? r < 1 - q[1] : r > q[1]) return false;
  }
  return true;
}
const EXTREMES = { top25: ['top', 0.25, 'top quarter'], bottom25: ['bottom', 0.25, 'bottom quarter'], top10: ['top', 0.1, 'top tenth'], bottom10: ['bottom', 0.1, 'bottom tenth'] };
function extremeSaid() {   // what the 'By the colouring' filter keeps, said beside it and on the legend
  const x = EXTREMES[state.filters.extreme || ''];
  if (!x) return '';
  if (!RAMP_MODES[state.colorBy]) return `the ${x[2]} applies to a numeric colouring; every well is shown`;
  const g = state.compareIn || 'scene', shown = state.sc.wells.filter(w => visibleByFilter(w) && timeState(w) !== null).length;
  return `the ${x[2]} by the colouring's percentile ${g === 'scene' ? 'in the whole scene' : 'within each ' + { landing: 'landing unit', vintage: 'completion year', lateral: 'lateral band' }[g]}: ${shown} well${shown === 1 ? '' : 's'} shown; wells without a value are hidden`;
}
function eventDate(w, kinds) {
  const e = (w.events || []).filter(e => kinds.includes(e.kind)).map(e => state.timeAvail ? (e.available || e.date) : e.date).sort()[0];
  return e || null;
}
function timeState(w) {    // at the timeline's date: hidden (not yet), 'planned', 'drilled', 'plugged'
  if (state.time === null) return w.class === 'D' ? 'planned' : (w.status === 'plugged' ? 'plugged' : 'drilled');
  const t = state.time;
  const drilled = eventDate(w, ['spud', 'drilling_completed', 'completed', 'first_production', 'frac_job']);
  const permit = eventDate(w, ['permit_issued']);
  const plug = eventDate(w, ['plugged']);
  if (drilled && drilled <= t) return (plug && plug <= t) ? 'plugged' : 'drilled';
  if (permit && permit <= t) return 'planned';
  if (!drilled && !permit && w.class !== 'D') return 'undated';
  return null;
}

function buildWells() {
  for (const k of ['wellsA', 'wellsB', 'wellsC', 'wellsD', 'perfs', 'marks']) clearGroup(groups[k]);
  for (let k = pickables.length - 1; k >= 0; k--) if (!pickables[k].parent) pickables.splice(k, 1);
  const sc = state.sc;
  if (RAMP_MODES[state.colorBy]) state.rank = rankOf(state.colorBy);
  if (['status', 'landing', 'operator'].includes(state.colorBy)) {
    const cnt = {}; sc.wells.forEach(w => { const k = catKey(w, state.colorBy); cnt[k] = (cnt[k] || 0) + 1; });
    state.catKeys = Object.keys(cnt).sort((a, b) => cnt[b] - cnt[a]);
  }
  if (state.colorBy === 'period') state.catKeys = PERIOD_KEYS;
  const R = 16;
  sc.wells.forEach((w, idx) => {
    if (!visibleByFilter(w)) return;
    const ts = timeState(w);
    if (ts === null) return;
    const sel = state.selected === idx;
    let col = sel ? new THREE.Color(SEL) : wellColor(w);
    if (ts === 'plugged' && state.time !== null) col = new THREE.Color(0x707b88);
    const dim = state.selected !== null && !sel;
    const pts = (w.path || []).map(p => W(p[0], p[1], p[2]));
    const g = groups['wells' + w.class];
    if (w.surface) {
      const m = new THREE.Mesh(new THREE.ConeGeometry(R * 3.2, R * 7, 10), new THREE.MeshStandardMaterial({ color: col, transparent: dim, opacity: dim ? 0.35 : 1 }));
      m.position.copy(W(w.surface.x, w.surface.y, state.ground)); m.position.y += R * 3.5; m.rotation.x = Math.PI;
      m.userData = { well: idx }; groups.marks.add(m); pickables.push(m);
    }
    if (pts.length >= 2 && (w.class === 'A' || w.class === 'B')) {
      const curve = new Polyline3(pts);
      const op = (dim ? 0.18 : 1) * (w.class === 'B' ? state.ug : 1);
      const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, Math.max(24, pts.length * 6), sel ? R * 1.9 : R, 8, false),
        new THREE.MeshStandardMaterial({ color: col, roughness: 0.55, metalness: 0.1, transparent: op < 1, opacity: op, depthWrite: op >= 0.95 }));
      tube.userData = { well: idx }; g.add(tube); pickables.push(tube);
      if (w.class === 'B') {           // the dashed core says: constructed from records, not surveyed
        const lg = new THREE.BufferGeometry().setFromPoints(curve.getSpacedPoints(Math.max(32, pts.length * 12)));
        const line = new THREE.Line(lg, new THREE.LineDashedMaterial({ color: col.clone().offsetHSL(0, 0, 0.25), dashSize: 140, gapSize: 90, transparent: dim, opacity: dim ? 0.3 : 1 }));
        line.computeLineDistances(); g.add(line);
      }
      if (state.layers.perfs) for (const pf of w.perfs || w.perforations || []) {
        const pp = pf.path.map(p => W(p[0], p[1], p[2]));
        if (pp.length < 2 || pp[0].distanceTo(pp[1]) < 1) continue;
        const pm = new THREE.Mesh(new THREE.TubeGeometry(new Polyline3(pp), 48, (sel ? R * 2.8 : R * 2.1), 8, false),
          new THREE.MeshStandardMaterial({ color: sel ? 0xffd0d0 : 0xff4d5e, emissive: 0x3a0610, roughness: 0.4, transparent: dim, opacity: dim ? 0.25 : 1 }));
        pm.userData = { well: idx, perf: true }; groups.perfs.add(pm); pickables.push(pm);
      }
    } else if (pts.length >= 2 && w.class === 'D') {
      const lg = new THREE.BufferGeometry().setFromPoints(new Polyline3(pts).getSpacedPoints(64));
      const line = new THREE.Line(lg, new THREE.LineDashedMaterial({ color: sel ? SEL : CLASS_COLOR.D, dashSize: 60, gapSize: 120, transparent: true, opacity: dim ? 0.25 : 0.9 }));
      line.computeLineDistances(); line.userData = { well: idx }; g.add(line); pickables.push(line);
    } else if (w.class === 'C') {
      for (const s of [w.surface, w.bottom].filter(Boolean)) {
        const m = new THREE.Mesh(new THREE.SphereGeometry(R * (s === w.surface ? 3 : 2), 12, 10), new THREE.MeshStandardMaterial({ color: col, transparent: s !== w.surface, opacity: s === w.surface ? 1 : 0.6 }));
        m.position.copy(W(s.x, s.y, state.ground)); m.userData = { well: idx }; g.add(m); pickables.push(m);
      }
    }
    if (w.bottom && (w.class === 'A' || w.class === 'B') && pts.length) {
      const b = new THREE.Mesh(new THREE.SphereGeometry(R * 2.2, 10, 8), new THREE.MeshStandardMaterial({ color: col, transparent: dim, opacity: dim ? 0.3 : 1 }));
      b.position.copy(pts[pts.length - 1]); b.userData = { well: idx }; groups.marks.add(b); pickables.push(b);
    }
  });
  applyLayers(); legend();
}

function buildBoundary() {
  clearGroup(groups.boundary); clearGroup(groups.curtain);
  const deep = state.minZ;
  (state.sc.boundaries || []).forEach((b, i) => {
    const ring = b.rings[0];
    const col = b.kind === 'survey' ? 0x38c6d9 : 0xf2d23d;
    const pts = ring.map(p => W(p[0], p[1], state.ground + 2));
    groups.boundary.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: col })));
    const shape = new THREE.Shape(ring.map(p => new THREE.Vector2(p[0], p[1])));
    const fill = new THREE.Mesh(new THREE.ShapeGeometry(shape), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: state.sf * 0.6, side: THREE.DoubleSide, depthWrite: false }));
    fill.rotation.x = -Math.PI / 2; fill.position.y = 1 + i; fill.userData = { boundary: i }; groups.boundary.add(fill);
    const wall = [];
    for (let k = 1; k < ring.length; k++) {
      const a = ring[k - 1], c = ring[k];
      const A = W(a[0], a[1], state.ground), B = W(c[0], c[1], state.ground), A2 = W(a[0], a[1], deep), B2 = W(c[0], c[1], deep);
      wall.push(A, B, B2, A, B2, A2);
    }
    const wg = new THREE.BufferGeometry().setFromPoints(wall); wg.computeVertexNormals();
    groups.curtain.add(new THREE.Mesh(wg, new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.08, side: THREE.DoubleSide, depthWrite: false })));
  });
}

function buildGrid() {
  clearGroup(groups.grid);
  const e = state.half, step = e > 12000 ? 2640 : 1000, pts = [];
  for (let v = -Math.floor(e / step) * step; v <= e; v += step) {
    pts.push(W(v, -e, state.ground), W(v, e, state.ground), W(-e, v, state.ground), W(e, v, state.ground));
  }
  const g = new THREE.BufferGeometry().setFromPoints(pts);
  groups.grid.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x2a3a4c, transparent: true, opacity: 0.6 })));
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(2 * e, 2 * e), new THREE.MeshBasicMaterial({ color: 0x1c2a1f, transparent: true, opacity: state.sf * 0.5, side: THREE.DoubleSide, depthWrite: false }));
  plane.rotation.x = -Math.PI / 2; plane.position.y = -1; plane.userData = { ground: true }; groups.grid.add(plane);
  state.groundPlane = plane;
}

function gridMesh(s, op) {   // an interpolated surface's grid as a see-through mesh, drawn over the scene only
  const g = s.grid, pos = [], idx = [];
  const id = (i, j) => j * g.nx + i;
  for (let j = 0; j < g.ny; j++) for (let i = 0; i < g.nx; i++) {
    const z = g.z[j][i]; const v = W(g.x0 + i * g.dx, g.y0 + j * g.dy, z === null ? state.ground : z); pos.push(v.x, v.y, v.z);
  }
  for (let j = 0; j < g.ny - 1; j++) for (let i = 0; i < g.nx - 1; i++) {
    const c = [g.z[j][i], g.z[j][i + 1], g.z[j + 1][i], g.z[j + 1][i + 1]];
    if (c.some(v => v === null)) continue;
    const cx = g.x0 + (i + 0.5) * g.dx, cy = g.y0 + (j + 0.5) * g.dy;      // drawn over the scene only; picks beyond inform it
    if (Math.abs(cx) > state.half || Math.abs(cy) > state.half) continue;
    idx.push(id(i, j), id(i + 1, j), id(i, j + 1), id(i + 1, j), id(i + 1, j + 1), id(i, j + 1));
  }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setIndex(idx); geo.computeVertexNormals();
  return new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: new THREE.Color(s.color), transparent: true, opacity: op, side: THREE.DoubleSide, depthWrite: false, roughness: 0.9 }));
}
// ------------------------------------------------------------------------------ aquifer tops (TWDB BRACS) ---
// Surfaces interpolated from TWDB's BRACS picks at wells miles apart, each with its cross-validated error: not the
// base of usable-quality water, which the protection letters set (shown beside them in the Water tab).
function loadAquifers() {
  if (!state.aqLoading) state.aqLoading = (async () => {
    try { const r = await fetch(`${API}/aquifers?${OPQ()}`); state.aq = r.ok ? await r.json() : { surfaces: {}, summary: [], wells: [] }; }
    catch (e) { state.aq = { surfaces: {}, summary: [], wells: [] }; }
    buildAquifers(); applyLayers();
  })();
  return state.aqLoading;
}
function buildAquifers() {
  clearGroup(groups.aquifers);
  for (const [unit, s] of Object.entries(((state.aq || {}).surfaces) || {})) {
    if (outsideWindow(s)) continue;
    const m = gridMesh(s, 0.36); m.userData = { aquifer: unit }; groups.aquifers.add(m);
  }
}
function aqFlash() {
  const a = state.aq || {}, e = (a.summary || []).map(r => r.cross_validation_mae_ft).filter(v => v !== null && v !== undefined);
  if (state.layers.aquifers) flash(a.summary && a.summary.length ? `Aquifer tops interpolated from TWDB's BRACS picks at ${(a.wells || []).length} wells, the nearest ${fmt(a.nearest_mi, 1)} mi away, each surface within about ${fmt(Math.max(...e))} ft (cross-validated). Not the base of usable-quality water; the shallow view shows them best.` : 'No aquifer tops can be drawn here: too few BRACS picks round the property.');
}
function aqWaterHtml() {
  const a = state.aq || {}, rows = a.summary || [], d = ((state.prot || {}).summary || {}).depth_ft;
  if (!rows.length) return `<h2 style="margin-top:18px">Aquifer tops round the property</h2><p class="muted">${esc(a.why || 'Too few TWDB BRACS picks round the property to draw a surface.')}</p>`;
  const base = rows.find(r => /Dockum's base/.test(r.said));
  return `<h2 style="margin-top:18px">Aquifer tops round the property, from TWDB BRACS picks</h2><p>${(a.wells || []).length} BRACS wells within ${fmt(a.radius_mi)} mi carry ${fmt(a.picks)} picks; the nearest is ${fmt(a.nearest_mi, 1)} mi from the property's centre. Each surface is interpolated between them, with the error found by leaving each pick out in turn. Turn on the layer to draw them in 3D.</p>` +
    table(rows, [['Surface', r => esc(r.said)], ['Picks', r => r.picks], ['Cross-validated error, ± ft', r => r.cross_validation_mae_ft === null ? '—' : Math.round(r.cross_validation_mae_ft)], ['Below the scene\'s ground at its centre, ft', r => r.at_origin_below_ground_ft], ['Elevation over the box, ft', r => r.elevation_range_ft ? `${fmt(r.elevation_range_ft[0])} to ${fmt(r.elevation_range_ft[1])}` : '—']]) +
    (base && d ? `<p>Beside it: the Groundwater Advisory Unit's protection depths at the scene's wells, median ${fmt(d.median)} ft (${fmt(d.shallowest)} to ${fmt(d.deepest)}), and the Dockum's base interpolated ${fmt(base.at_origin_below_ground_ft)} ft below the scene's ground at its centre. Filed figures and an interpolation side by side, never a finding.</p>` : '') +
    `<p class="muted">${esc(a.source || '')}. ${esc(a.is_not || '')}.</p>`;
}
// ----------------------------------------------------------------------- groundwater observations (TWDB GWDB) ---
// The water wells TWDB's Groundwater Database holds round the property: the water levels measured over the years and
// the quality samples taken, each at its own well and on its own date. Not the property's water, not proof of a
// supply, and not a sign of any connection with an oil or gas well.
const GW_MI = 10;
const TDS_COL = { 'Fresh': 0x4fc3f7, 'Slightly Saline': 0xffd54f, 'Moderately Saline': 0xff8a65, 'Very Saline': 0xe57373, 'Brine': 0xba68c8 };
const GW_LBL = { tds: 'TDS', chloride: 'chloride', sulfate: 'sulfate', nitrate_n: 'nitrate as N', fluoride: 'fluoride', arsenic: 'arsenic' };
function loadGroundwater() {
  if (!state.gwLoading) state.gwLoading = (async () => {
    try { const r = await fetch(`${API}/groundwater?${OPQ()}&within_mi=${GW_MI}`); state.gw = r.ok ? await r.json() : { wells: [], summary: {} }; }
    catch (e) { state.gw = { wells: [], summary: {} }; }
    buildGroundwater(); applyLayers();
  })();
  return state.gwLoading;
}
function gwColor(w) { return TDS_COL[(w.quality || {}).tds_class] ?? 0x9aa7b4; }
function buildGroundwater() {
  clearGroup(groups.gwdb);
  ((state.gw || {}).wells || []).forEach((w, i) => {
    if (Math.abs(w.x) > state.half || Math.abs(w.y) > state.half) return;
    const z = w.land_surface_ft ?? state.ground, col = gwColor(w), top = W(w.x, w.y, z);
    if (w.depth_ft) groups.gwdb.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([top, W(w.x, w.y, z - w.depth_ft)]), new THREE.LineBasicMaterial({ color: col })));
    const last = (w.levels || {}).last;
    if (last && last.elevation_ft !== null && last.elevation_ft !== undefined) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(90, 3, 90), new THREE.MeshBasicMaterial({ color: 0x1e90ff }));
      m.position.copy(W(w.x, w.y, last.elevation_ft)); m.userData = { gwdb: i }; groups.gwdb.add(m); pickables.push(m);
    }
    const cap = new THREE.Mesh(new THREE.OctahedronGeometry(34), new THREE.MeshStandardMaterial({ color: col }));
    cap.position.copy(top); cap.userData = { gwdb: i }; groups.gwdb.add(cap); pickables.push(cap);
  });
}
function chSaid(c) { return c === null || c === undefined ? '—' : c === 0 ? 'unchanged' : `${fmt(Math.abs(c), 1)} ft ${c > 0 ? 'deeper' : 'shallower'}`; }
function resSaid(r) {   // a result as TWDB holds it: a value, less than a limit, more than a value, or not detected
  if (!r) return '—';
  if (r.lt) return r.limit !== undefined && r.limit !== null ? `< ${fmt(r.limit, r.limit < 10 ? 2 : 0)}` : '< a limit';
  if (r.nd) return 'not detected';
  if (r.present) return 'present';
  if (r.v === null || r.v === undefined) return '—';
  return `${r.gt ? '> ' : ''}${fmt(r.v, r.v < 10 ? 2 : 0)}`;
}
function gwTip(w) {
  if (!w) return '';
  const L = w.levels || {}, q = w.quality || {}, t = (q.latest || {}).tds;
  return `<b>TWDB well ${esc(w.well)}</b> (${esc(w.aquifer || 'aquifer not stated')}${w.use ? ', ' + esc(w.use.toLowerCase()) : ''})<br>${w.depth_ft ? 'depth ' + fmt(w.depth_ft) + ' ft · ' : ''}${fmt(w.distance_mi, 2)} mi from the centre` +
    (L.last ? `<br>water ${fmt(L.last.depth_ft, 1)} ft below its surface on ${esc(L.last.date)}${L.change_ft !== undefined ? ` · ${L.change_ft === 0 ? 'unchanged since' : chSaid(L.change_ft) + ' than in'} ${esc(L.first.date.slice(0, 4))}` : ''}` : L.readings ? `<br>${L.readings} reading${L.readings === 1 ? '' : 's'}, none usable for a change` : '<br>no water levels held') +
    (t ? `<br>TDS ${resSaid(t)} mg/L on ${esc(t.d)}${q.tds_class ? ' (' + esc(q.tds_class.toLowerCase()) + ')' : ''}` : q.samples ? `<br>${q.samples} sample${q.samples === 1 ? '' : 's'}, no TDS` : '');
}
function gwFlash() {
  const g = state.gw || {}, s = g.summary || {}, n = groups.gwdb.children.filter(o => o.geometry && o.geometry.type === 'OctahedronGeometry').length;
  if (state.layers.gwdb) flash(g.held ? `TWDB's database holds ${s.wells} water wells within ${GW_MI} mi; the ${n} inside the scene are drawn from their land surface to their depth, coloured by their latest total dissolved solids, with the last usable water level as a blue square. Measurements at those wells, not the property's water.` : (g.why || 'No groundwater observations are held for this place.'));
}
const GAP_YR = 3;
function hydroSvg(ws) {   // depth to water at the nearest wells with five or more usable readings; down is deeper
  const pal = ['#4fc3f7', '#ffd54f', '#81c784', '#ff8a65', '#ba68c8', '#4db6ac', '#f06292', '#a1887f'];
  const yr = d => 1970 + Date.parse(d) / 31557600000;
  const sel = ws.map(w => ({ w, pts: (w.series || []).filter(p => p[2] === 'P').map(p => [yr(p[0]), p[1]]) })).filter(o => o.pts.length >= 5).slice(0, 8);
  if (!sel.length) return '';
  const all = sel.flatMap(o => o.pts), x0 = Math.floor(Math.min(...all.map(p => p[0]))), x1 = Math.ceil(Math.max(...all.map(p => p[0])));
  const d0 = Math.floor(Math.min(...all.map(p => p[1])) / 10) * 10, d1 = Math.ceil(Math.max(...all.map(p => p[1])) / 10) * 10;
  const VW = 680, VH = 260, L = 52, R = 14, T = 14, B = 30;
  const sx = x => (L + (x - x0) / Math.max(1, x1 - x0) * (VW - L - R)).toFixed(1), sy = d => (T + (d - d0) / Math.max(1, d1 - d0) * (VH - T - B)).toFixed(1);
  let g = '';
  const step = x1 - x0 > 40 ? 10 : 5;
  for (let y = Math.ceil(x0 / step) * step; y <= x1; y += step) g += `<line x1="${sx(y)}" x2="${sx(y)}" y1="${T}" y2="${VH - B}" stroke="#2a3a4c"/><text x="${sx(y)}" y="${VH - 10}" fill="#8b98a5" font-size="11" text-anchor="middle">${y}</text>`;
  const dstep = Math.max(5, Math.ceil((d1 - d0) / 5 / 5) * 5);
  for (let d = d0; d <= d1; d += dstep) g += `<line x1="${L}" x2="${VW - R}" y1="${sy(d)}" y2="${sy(d)}" stroke="#2a3a4c"/><text x="${L - 6}" y="${Number(sy(d)) + 4}" fill="#8b98a5" font-size="11" text-anchor="end">${d}</text>`;
  sel.forEach((o, k) => {   // a line only between readings at most GAP_YR apart: a longer gap is left open, not drawn as a trend
    const segs = [];
    o.pts.forEach((p, i) => { if (!i || p[0] - o.pts[i - 1][0] > GAP_YR) segs.push([]); segs[segs.length - 1].push(p); });
    for (const sg of segs) g += sg.length > 1 ? `<polyline fill="none" stroke="${pal[k]}" stroke-width="1.6" points="${sg.map(p => sx(p[0]) + ',' + sy(p[1])).join(' ')}"><title>TWDB well ${esc(o.w.well)}</title></polyline>` : `<circle cx="${sx(sg[0][0])}" cy="${sy(sg[0][1])}" r="2.6" fill="${pal[k]}"><title>TWDB well ${esc(o.w.well)}</title></circle>`;
  });
  const key = sel.map((o, k) => `<span style="color:${pal[k]}">■</span> ${esc(o.w.well)} (${fmt(o.w.distance_mi, 1)} mi, ${o.pts.length})`).join(' · ');
  return `<h3>Depth to water at the nearest wells with five or more usable readings</h3><svg id="gwHydro" viewBox="0 0 ${VW} ${VH}" role="img" aria-label="Depth to water below land surface by year at ${sel.length} wells" style="max-width:100%;height:auto;background:#0d1117">${g}<text x="12" y="${T + 4}" fill="#8b98a5" font-size="11" transform="rotate(-90 12 ${T + 4})" text-anchor="end">ft below land surface</text></svg><p class="muted">${key}. Publishable readings without a remark, by date; lower on the chart is deeper water. Readings more than ${GAP_YR} years apart are not joined: a dot is a reading alone.</p>`;
}
function gwWaterHtml() {
  const g = state.gw || {}, s = g.summary || {}, ws = g.wells || [];
  if (!g.held) return `<h2 style="margin-top:18px">Groundwater observations round the property</h2><p class="muted">${esc(g.why || 'No groundwater observations are held for this place.')}</p>`;
  const win = s.windows || [], SHOW = 40;
  const cls = Object.entries(s.tds_class_of_latest || {}).map(([c, n]) => `${n} ${c.toLowerCase()}`).join(', ');
  const bands = (s.tds_classes || []).filter((c, i, a) => a.findIndex(x => x.term === c.term) === i).map(c => `${c.term.toLowerCase()} from ${fmt(c.low)} mg/L`).join(', ');
  const ab = Object.entries(s.latest_above_a_standard || {}).map(([a, n]) => `${GW_LBL[a] || a} at ${n}`).join(', ');
  const q = (an, unit) => r => { const x = ((r.quality || {}).latest || {})[an]; return x ? `${resSaid(x)} (${esc(x.d.slice(0, 4))})` : '—'; };
  return `<h2 style="margin-top:18px">Groundwater observations round the property, from TWDB's Groundwater Database</h2>` +
    `<p>TWDB's database holds ${s.wells} water wells within ${fmt(g.within_mi)} mi of the property's centre (${esc((s.aquifers || []).join(', '))}); the nearest is ${fmt(s.nearest_mi, 2)} mi away. Water levels were measured at ${s.with_levels} of them (${s.measured_now} are still measured), and the water was sampled at ${s.with_samples}. Turn on the layer to draw them in 3D.</p>` +
    (win.length ? '<h3>How the water level moved at the wells read in both years</h3>' + table(win, [['From', r => String(r.from)], ['To', r => String(r.to)], ['Wells read both years', r => r.wells], ['Median change', r => chSaid(r.median_ft)], ['Range, ft (+ deeper)', r => `${fmt(r.least_ft, 1)} to ${fmt(r.most_ft, 1)}`], ['Deeper at / shallower at', r => `${r.deeper_at} / ${r.shallower_at}`]]) + '<p class="muted">Each well\'s first usable reading of each year: publishable, with no remark against it. A change at a well is not a change at the property.</p>' : '<p class="muted">Too few wells were read in the same years to compare.</p>') +
    hydroSvg(ws.filter(w => (w.levels || {}).usable)) +
    '<h3>The wells, nearest first</h3>' + table(ws.slice(0, SHOW), [
      ['State well no.', r => esc(r.well)], ['Miles', r => fmt(r.distance_mi, 2)], ['Aquifer', r => esc(r.aquifer || '—')], ['Use', r => esc(r.use || '—')], ['Depth, ft', r => r.depth_ft ?? '—'],
      ['Readings (usable)', r => r.levels.readings ? `${r.levels.readings} (${r.levels.usable})` : '—'],
      ['First → last usable, ft below surface', r => !r.levels.first ? '—' : r.levels.usable === 1 ? `${fmt(r.levels.first.depth_ft, 1)} (${esc(r.levels.first.date.slice(0, 4))}), one usable reading` : `${fmt(r.levels.first.depth_ft, 1)} (${esc(r.levels.first.date.slice(0, 4))}) → ${fmt(r.levels.last.depth_ft, 1)} (${esc(r.levels.last.date.slice(0, 4))})`],
      ['Change', r => r.levels.change_ft !== undefined ? chSaid(r.levels.change_ft) + (r.levels.ft_per_year !== null ? ` (${fmt(r.levels.ft_per_year, 2)} ft/yr)` : '') : '—'],
      ['TDS, mg/L', r => { const x = (r.quality.latest || {}).tds; return x ? `${resSaid(x)} (${esc(x.d.slice(0, 4))})${r.quality.tds_class ? ', ' + esc(r.quality.tds_class.toLowerCase()) : ''}` : '—'; }],
      ['Chloride, mg/L', q('chloride')], ['Nitrate as N, mg/L', q('nitrate_n')], ['Fluoride, mg/L', q('fluoride')], ['Arsenic, µg/L', q('arsenic')],
      ['Above a standard in its latest sample', r => (r.quality.above || []).map(a => `<span title="${esc(a.said)}: ${esc(String(a.standard))} ${esc(a.unit)}">${esc(GW_LBL[a.analyte] || a.analyte)}</span>`).join(', ') || '—']]) +
    (ws.length > SHOW ? `<p class="muted">${ws.length - SHOW} more wells in the CSV and JSON.</p>` : '') +
    `<p><a id="gwCsv" href="${API}/groundwater?${OPQ()}&within_mi=${GW_MI}&fmt=csv">Every reading (CSV)</a> · <a id="gwJson" href="${API}/groundwater?${OPQ()}&within_mi=${GW_MI}">The wells (JSON)</a></p>` +
    `<p class="muted">Salinity classes are TWDB's (${esc(bands)}); the latest total dissolved solids at the sampled wells: ${esc(cls || 'none held')}, sampled ${esc((s.oldest_latest_sample || '').slice(0, 4))} to ${esc((s.newest_sample || '').slice(0, 4))}. A standard is named only where a measured value is above it (the latest samples: ${esc(ab || 'none')}); EPA's primary MCL is health-based, its secondary standard is not; a less-than result is a limit, never compared. ${esc(g.source || '')}. ${esc(g.disclaimer || '')} Not kept: the owner, the driller and the remarks. ${esc(g.is_not || '')}.</p>`;
}
// ------------------------------------------------------------------ groundwater districts (TCEQ's layer) ---
// The districts whose polygons reach 20 miles round the property, each boundary drawn on the ground in the scene's own
// frame, so the county and basin overviews sit over them. TCEQ's drawing, not a survey.
const GCD_MI = 20;
const GCD_COL = [0x2bd4a0, 0xffb74d, 0xba68c8, 0x4fc3f7, 0xf06292, 0xa1887f, 0xdce775, 0x90a4ae];
function loadDistricts() {
  if (!state.gcdLoading) state.gcdLoading = (async () => {
    try { const r = await fetch(`${API}/districts?${OPQ()}&within_mi=${GCD_MI}`); state.gcd = r.ok ? await r.json() : { districts: [] }; }
    catch (e) { state.gcd = { districts: [] }; }
    buildDistricts(); applyLayers();
  })();
  return state.gcdLoading;
}
function buildDistricts() {
  clearGroup(groups.gcd);
  ((state.gcd || {}).districts || []).forEach((d, i) => {
    const col = d.holds_centre ? GCD_COL[0] : GCD_COL[1 + (i % (GCD_COL.length - 1))];
    for (const ln of d.lines || []) {
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(ln.map(p => W(p[0], p[1], state.ground + 6))), new THREE.LineDashedMaterial({ color: col, dashSize: 400, gapSize: 220 }));
      line.computeLineDistances(); line.userData = { gcd: i }; groups.gcd.add(line);
    }
  });
}
function gcdFlash() {
  const g = state.gcd || {}, ds = g.districts || [];
  if (state.layers.gcd) flash(g.held ? `${g.lies_in && g.lies_in.length ? 'The property lies in ' + g.lies_in.join(' and ') : 'The property lies outside every district on TCEQ\'s layer'}; ${ds.length} district${ds.length === 1 ? '' : 's'} within ${GCD_MI} mi, their boundaries drawn on the ground (zoom out, or open the county). TCEQ's drawing, not a survey.` : (g.why || 'The district layer is not held here.'));
}
function gcdWaterHtml() {
  const g = state.gcd || {}, ds = g.districts || [];
  if (!g.held) return `<h2 style="margin-top:18px">Groundwater districts round the property</h2><p class="muted">${esc(g.why || 'The district layer is not held here.')}</p>`;
  const prop = (g.property || []).map(p => `${esc(p.name)}${p.share < 1 ? ` (${fmt(p.share * 100, 0)}% of the property's drawing)` : ''}`).join(' and ');
  return `<h2 style="margin-top:18px">Groundwater districts round the property, on TCEQ's layer</h2>` +
    `<p>${g.lies_in && g.lies_in.length ? `The property's centre lies in ${esc(g.lies_in.join(' and '))}` : 'The property\'s centre lies outside every district on the layer'}${prop ? `; its drawing lies in ${prop}` : ''}. ${ds.length} district${ds.length === 1 ? '' : 's'} reach within ${GCD_MI} mi; turn on the layer to draw their boundaries on the ground (they show when zoomed out, and under the county overview).</p>` +
    table(ds, [['District', r => esc(r.name)], ['Number', r => esc(r.number || '—')], ['Holds the centre', r => r.holds_centre ? 'yes' : 'no'],
      ['Nearest edge from the centre', r => `${fmt(r.edge_ft / 5280, 1)} mi ${esc(r.edge_bearing)}`], ['Established', r => esc(r.established || '—')], ['Square miles', r => r.square_miles === null || r.square_miles === undefined ? '—' : fmt(r.square_miles)],
      ['Boundary', r => esc(r.boundary_type || '—')], ['Its site', r => r.home_page ? `<a href="${esc(r.home_page)}" target="_blank" rel="noopener">${esc(r.home_page.replace(/^https?:\/\//, '').replace(/\/$/, ''))}</a>` : '—']]) +
    `<p class="muted">${esc(g.source || '')}; ${esc(g.vintage || '')}. ${esc(g.is_not || '')}. What a district's rules say about oilfield water is in the property workspace's water read.</p>`;
}
// ------------------------------------------------------------------------ pipelines (the Commission's layer) ---
// The lines the Railroad Commission permits, from the area's read (pipelines.py): drawn on the ground in the scene's
// frame and coloured by commodity, an abandoned line dashed. Approximate courses, not a locate; water lines are not on
// the layer; a line near the property is not capacity or a right to connect.
const PIPE_COL = { 'NATURAL GAS': 0xffca28, 'CRUDE OIL': 0xa1887f, 'HIGHLY VOLATILE LIQUID': 0xef5350 };
const pipeWord = c => c ? c.charAt(0) + c.slice(1).toLowerCase() : 'Not shown or not stated';
function loadPipelines() {
  if (!state.pipeLoading) state.pipeLoading = (async () => {
    try { const r = await fetch(`${API}/pipelines?${OPQ()}`); state.pipe = r.ok ? await r.json() : { lines: [] }; }
    catch (e) { state.pipe = { lines: [] }; }
    buildPipelines(); applyLayers();
  })();
  return state.pipeLoading;
}
function buildPipelines() {
  clearGroup(groups.pipes);
  ((state.pipe || {}).lines || []).forEach((p, i) => {
    const col = PIPE_COL[p.commodity] ?? 0xb0bec5, live = p.status_class === 'in service';
    for (const ln of p.draw || []) {
      const geo = new THREE.BufferGeometry().setFromPoints(ln.map(q => W(q[0], q[1], state.ground + 4)));
      const line = new THREE.Line(geo, live ? new THREE.LineBasicMaterial({ color: col }) : new THREE.LineDashedMaterial({ color: col, dashSize: 120, gapSize: 90, transparent: true, opacity: 0.7 }));
      if (!live) line.computeLineDistances();
      line.userData = { pipe: i }; groups.pipes.add(line); pickables.push(line);
    }
  });
}
function pipeTip(p) {
  if (!p) return '';
  const where = p.crosses_property ? `crosses the property (${fmt(p.on_property_ft)} ft on its drawing)` : `${fmt(p.to_property_ft)} ft from the property`;
  return `<b>${esc(p.system_type || pipeWord(p.commodity))}</b><br>${esc(p.status || 'status not stated')}${p.diameter_in ? ' · ' + fmt(p.diameter_in, 2) + ' in' : ''}${p.interstate ? ' · interstate' : ''}<br>T-4 ${esc(p.t4 || '—')} · operator (P-5) ${esc(p.p5 || '—')}<br>${where}<br><span class="muted">the Commission's layer: an approximate course, not a locate</span>`;
}
function pipeFlash() {
  const g = state.pipe || {}, s = g.summary || {}, n = (s.crossing || []).length;
  if (state.layers.pipes) flash(g.held ? `${fmt(s.lines)} line${s.lines === 1 ? '' : 's'} on the Commission's pipeline layer in the square ${fmt(g.within_mi, 1)} mi each way from the centre, ${fmt(s.miles, 1)} mi of line (${fmt(s.in_service)} in service): gas yellow, crude brown, highly volatile liquid red, abandoned dashed; ${n} cross${n === 1 ? 'es' : ''} the property. Approximate courses, not a locate; water lines are not on the layer.` : (g.why || 'No pipeline read is held here.'));
}
function pipeWaterHtml() {
  const g = state.pipe || {}, s = g.summary || {};
  const H = '<h2 style="margin-top:18px">Pipelines round the property, on the Commission\'s layer</h2>';
  if (!g.held) return H + `<p class="muted">${esc(g.why || 'No pipeline read is held here.')}</p>`;
  const near = Object.entries(s.nearest_in_service || {}), cr = s.crossing || [];
  const idx = {}; (s.operators || []).forEach(o => { idx[o.p5] = o.in_index; });
  const p5 = n => !n ? '—' : idx[n] ? `<a href="#" data-pop="${esc(n)}"><code>${esc(n)}</code></a>` : `<code>${esc(n)}</code>`;
  const yn = v => v === null || v === undefined ? '—' : v ? 'yes' : 'no';
  const dia = v => v === null || v === undefined ? null : fmt(v, 2);
  return H + `<p>In the square ${fmt(g.within_mi, 1)} mi each way from the property's centre: <b>${fmt(s.lines)}</b> line${s.lines === 1 ? '' : 's'}, ${fmt(s.miles, 1)} mi of line, ${fmt(s.in_service)} in service; <b>${cr.length}</b> cross${cr.length === 1 ? 'es' : ''} the property. Distances are from ${esc(s.measured_from)}. Turn on the layer to draw them on the ground: natural gas yellow, crude oil brown, highly volatile liquid red, any other grey; an abandoned line dashed.</p>` +
    table(Object.entries(s.by_commodity || {}), [['Commodity', r => esc(pipeWord(r[0]))], ['Lines', r => r[1].lines], ['Miles', r => fmt(r[1].miles, 1)], ['In service', r => r[1].in_service], ['Abandoned', r => r[1].abandoned], ['Other or not stated', r => r[1].other + r[1].not_stated]]) +
    '<h3 id="pipeNear">The nearest line in service of each commodity</h3>' +
    (near.length ? table(near, [['Commodity', r => esc(pipeWord(r[0]))], ['From the property', r => r[1].to_property_ft === 0 ? 'crosses it' : `${fmt(r[1].to_property_ft)} ft (${fmt(r[1].to_property_ft / 5280, 2)} mi) ${esc(r[1].nearest_bearing)}`], ['Diameter, in', r => dia(r[1].diameter_in)], ['System', r => esc(r[1].system_type || '—')], ['Interstate', r => yn(r[1].interstate)], ['T-4 permit', r => esc(r[1].t4 || '—')], ['Operator (P-5)', r => p5(r[1].p5)]]) : '<p class="muted">No line in service on the layer within the distance.</p>') +
    (cr.length ? `<h3 id="pipeCross">Lines that cross the property (${cr.length})</h3>` + table(cr, [['Commodity', r => esc(pipeWord(r.commodity))], ['Status', r => esc(r.status || 'not stated')], ['On the property, ft', r => r.on_property_ft], ['Diameter, in', r => dia(r.diameter_in)], ['System', r => esc(r.system_type || '—')], ['T-4 permit', r => esc(r.t4 || '—')], ['Operator (P-5)', r => p5(r.p5)]]) : '') +
    '<h3 id="pipeOps">By operator number (P-5)</h3>' + table(s.operators || [], [['Operator (P-5)', r => p5(r.p5)], ['Lines', r => r.lines], ['Miles', r => fmt(r.miles, 1)], ['Wells or leases in the operator index', r => yn(r.in_index)]]) +
    `<p><a id="pipeCsv" href="${API}/pipelines?${OPQ()}&fmt=csv">Every line (CSV)</a> · <a id="pipeJson" href="${API}/pipelines?${OPQ()}">The lines (JSON)</a></p>` +
    `<p class="muted">${esc(g.source || '')}. Asked for: commodity, diameter, system type, status, interstate, the T-4 permit and its miles, and the operator's P-5 number; never the operator's name, its telephone or a system's name. A crossing is the layer's drawing over the survey's drawing, not a finding of an easement. Existing lines are listed beside an alert, not scored in its priority. ${esc(g.is_not || '')}.</p>`;
}
// ------------------------------------------------------------------ supply leads near planned activity ---
// The tracts round the property on the survey drawing, by number, each with the planned activity near it and the
// water evidence held for it (supply.py). Research leads, never a supply, a seller or a price; nothing is scored.
function loadSupply() {
  if (!state.supLoading) state.supLoading = (async () => {
    try { const r = await fetch(`${API}/supply?${OPQ()}`); state.sup = r.ok ? await r.json() : { tracts: [] }; }
    catch (e) { state.sup = { tracts: [] }; }
  })();
  return state.supLoading;
}
function supWaterHtml() {
  const d = state.sup || {}, ts = d.tracts || [], SHOW = 15;
  const H = '<h2 style="margin-top:18px">Supply leads near planned activity: the tracts round the property</h2>';
  if (!d.held) return H + `<p class="muted">${esc(d.why || 'No tract outlines are held round this property.')}</p>`;
  const s = d.summary || {}, show = ts.slice(0, SHOW), pr = ts.find(r => r.is_property);
  if (pr && !show.includes(pr)) show.push(pr);
  const dem = r => { const m = r.planned.demand_bbl; return m ? `${fmt(m.median)} <span class="muted">(${fmt(m.low)}–${fmt(m.high)})</span>` : '—'; };
  const list = o => Object.entries(o || {}).map(([k, v]) => `${esc(k)} ${fmt(v)}`).join(', ') || '—';
  return H + `<p>${fmt(s.tracts)} tracts of the Commission's survey drawing, by number: ${fmt(s.with_planned)} have horizontal permits with no completion on file within ${fmt(d.planned_mi)} mi of their centres, issued since ${esc(d.since || '')}; ${fmt(s.with_groundwater_wells)} have a TWDB well within ${fmt(d.evidence_mi)} mi. Sorted by the planned demand near each, then the permits; nothing is scored.</p>` +
    table(show, [
      ['Tract', r => `Sec ${esc(r.section)}, Blk ${esc(r.block)}, Abs ${esc(r.abstract)}${r.is_property ? ' <b>(the property)</b>' : ''}`],
      ['Acres', r => r.acres], ['From the property', r => r.is_property ? 'is the property' : r.from_property_mi === 0 ? 'touches it' : `${fmt(r.from_property_mi, 2)} mi ${esc(r.bearing)}`],
      ['Permits nearby', r => r.planned.permits], ['Nearest permit, mi', r => r.planned.nearest_mi === null ? null : fmt(r.planned.nearest_mi, 2)],
      ['Planned demand, bbl (low–high)', r => dem(r)],
      ['TWDB wells (with levels)', r => `${fmt(r.groundwater.wells)} (${fmt(r.groundwater.with_levels)})`],
      ['Latest depth to water, ft (median)', r => r.groundwater.latest_depth_ft], ['Aquifers of those wells', r => list(r.groundwater.aquifers)],
      ['Latest salinity', r => list(r.groundwater.tds_classes)], ["Drillers' reports within 1 mi", r => r.drillers_reports.wells],
      ['District', r => esc((r.district || []).join(' and ') || 'outside every district on the layer')], ['Nearest pipeline in service, ft', r => r.pipeline_ft]]) +
    (ts.length > show.length ? `<p class="muted">${ts.length - show.length} more tracts in the CSV and JSON.</p>` : '') +
    `<p><a id="supCsv" href="${API}/supply?${OPQ()}&fmt=csv">Every tract (CSV)</a> · <a id="supJson" href="${API}/supply?${OPQ()}">The leads (JSON)</a></p>` +
    `<h3>What each lead still needs</h3><ul>${(d.questions || []).map(q => `<li>${esc(q)}</li>`).join('')}</ul><p>To verify: ${esc((d.verification || []).join('; '))}.</p>` +
    `<p class="muted">${esc(d.basis || '')}. ${esc(d.is_not || '')}.</p>`;
}
// ------------------------------------------------------------------ where the completion water comes from ---
// What FracFocus 4.0 water-source tables file, the planned demand set out in that mix as an estimate, and the water
// sources held round the property, each kind apart (sources.py). Never a supply, a price or water available.
function loadSources() {
  if (!state.srcLoading) state.srcLoading = (async () => {
    try { const r = await fetch(`${API}/sources?${OPQ()}`); state.src = r.ok ? await r.json() : {}; }
    catch (e) { state.src = {}; }
  })();
  return state.srcLoading;
}
function srcWaterHtml() {
  const d = state.src || {}, f = d.filed, p = d.planned || {}, rd = d.round || {};
  const H = '<h2 style="margin-top:18px">Where the completion water comes from</h2>';
  if (!f) return H + '<p class="muted">The disclosures\' water-source tables could not be read.</p>';
  const rowsF = [...f.county_by_year.map(r => ({ ...r, scope: `${esc(f.county || 'the county')} County, ${r.year}${r.full ? '' : ' (part year, to ' + esc(f.as_of) + ')'}` })),
    { ...f.near_all, scope: `Within ${fmt(f.near_mi)} mi of the property${f.first_table_year ? ', ' + f.first_table_year + ' on' : ''}` }];
  const cats = []; for (const r of rowsF) for (const s of r.shares) if (!cats.includes(s.category)) cats.push(s.category);
  const pc = (r, c) => { if (!r.with_table) return 'no table'; const s = r.shares.find(x => x.category === c); return s ? fmt(s.pct, 1) + '%' : 'none'; };
  let h = H + `<p>FracFocus 4.0 lets a disclosure file where the job's water came from, each category in FracFocus's own words with its percent of the job's water. The shares below weigh each filed table by its job's base water. A job that files no table is counted apart: its source is unknown, never taken as fresh water. The table has no category for recycled water.</p>` +
    '<h3>Filed: the share of the tabled water in each category</h3>' +
    table(rowsF, [['Jobs in', r => r.scope], ['With base water', r => r.jobs], ['Filing a table', r => r.with_table], ...cats.map(c => [c, r => pc(r, c)])]);
  if (p.rows && p.rows.length) {
    h += `<h3>Estimated: the planned demand within ${fmt(f.near_mi)} mi in the county's ${p.year} filed mix</h3>` +
      `<p>${fmt(p.permits)} horizontal permits with no completion on file within ${fmt(f.near_mi)} mi, issued since ${esc(p.since || '')}, would take ${fmt(p.demand_bbl.median)} bbl at the area's median water a perforated foot (${fmt(p.demand_bbl.low)} to ${fmt(p.demand_bbl.high)}). Set out in the shares ${p.year}'s filed tables report:</p>` +
      table(p.rows, [['Category, as filed', r => esc(r.category)], ['Share', r => fmt(r.pct, 1) + '%'], ['Low, bbl', r => r.low], ['Median, bbl', r => r.median], ['High, bbl', r => r.high]]) +
      `<p>Under 1,000 mg/L TDS as the tables class it: ${fmt(p.fresh_pct, 1)}%, ${fmt(p.fresh_bbl.median)} bbl at the median (${fmt(p.fresh_bbl.low)} to ${fmt(p.fresh_bbl.high)}). Of ${p.year}'s ${fmt(p.year_jobs)} jobs with base water in the county, ${fmt(p.year_with_table)} filed a table; the other ${fmt(p.unknown_jobs_pct, 1)}% are unknown, and the split stands for jobs like those that file one. ${esc(p.said_as || '')}.</p>`;
  } else h += `<p class="muted">No estimate: ${esc(p.why || 'nothing to set out')}.</p>`;
  const op = d.operators || {};
  if (op.held && (op.rows || []).length) {
    const p5 = r => r.in_index ? `<a href="#" data-pop="${esc(r.operator)}"><code>${esc(r.operator)}</code></a>` : `<code>${esc(r.operator)}</code>`;
    const pc = v => v === null || v === undefined ? 'no table' : fmt(v, 1) + '%';
    h += `<h3>Operator numbers on ${esc(op.county)} County's bores, by what their jobs filed (${op.since} on)</h3>` +
      `<p>${fmt(op.operators)} numbers have FracFocus jobs with base water on the county's bores; ${fmt(op.with_table)} filed at least one table. The ${fmt(op.rows.length)} with the most tabled water:</p>` +
      table(op.rows, [['Operator (P-5)', p5], ['Jobs with base water', r => r.jobs], ['Filing a table', r => r.with_table], ['Tabled water, bbl', r => Math.round(r.table_gal / 42)],
        ['Produced Water', r => pc(r.produced_pct)], ['Under 1,000 TDS', r => pc(r.fresh_pct)], ['Active bores in the county', r => r.active_bores_in_county]]) +
      `<p class="muted">${esc(op.basis)}; ${fmt(op.jobs_unmatched)} jobs are on bores the operator store does not place. ${esc(op.is_not)}.</p>`;
  }
  h += '<h3>Water sources round the property, each kind apart</h3>';
  const sw = rd.supply_wells;
  h += sw ? `<p><b>Wells drilled for oilfield water.</b> ${fmt(sw.reports)} TWDB drillers' reports filed for oilfield water within ${fmt(sw.within_mi)} mi (rig supply ${fmt(sw.rig_supply)}, fracking supply ${fmt(sw.fracking_supply)}; ${fmt(sw.within_1mi)} within 1 mi, ${fmt(sw.within_2mi)} within 2 mi; the nearest ${fmt(sw.nearest_mi, 2)} mi away), completed ${sw.first_year}–${sw.last_year}; median borehole ${fmt(sw.median_depth_ft)} ft; ${fmt(sw.plugged)} carry a plugging report; a depth to water recorded while drilling on ${fmt(sw.levels)} (median ${fmt(sw.median_level_ft)} ft); ${fmt(sw.tests)} test yields, median ${fmt(sw.median_gpm)} gpm. <span class="muted">${esc(sw.is_not)}. ${esc(sw.source)}.</span></p>` : '<p class="muted">No drillers\' report for oilfield water is held within 5 mi.</p>';
  const pw = rd.produced_water;
  h += pw ? `<p><b>Produced water disposed of nearby.</b> ${fmt(pw.wells)} disposal wells within ${fmt(pw.within_mi)} mi report daily injection to the Railroad Commission through TexNet: from ${esc((pw.window || [])[0] || '')} to ${esc((pw.window || [])[1] || '')}, ${fmt(pw.reported)} reported and ${fmt(pw.with_volume)} with a volume, ${fmt(pw.bbl)} bbl in all, about ${fmt(pw.bbl / 365)} bbl a day.${(pw.months_since || []).length ? ' Since, not complete: ' + pw.months_since.map(m => `${esc(m.month)} ${fmt(m.bbl)} bbl (${m.wells_in_pct}% of TexNet's wells in)`).join(', ') + '.' : ''} <span class="muted">${esc(pw.is_not)}. ${esc(pw.source)}.</span></p>` : '<p class="muted">No disposal well within 5 mi reports through TexNet.</p>';
  const rw = rd.reclaimed_water || {}, ofs = rw.outfalls || [], OFN = 10;
  h += `<p><b>Treated wastewater discharged.</b> ${ofs.length ? `${ofs.length} TCEQ-mapped permitted outfall${ofs.length === 1 ? '' : 's'} within ${fmt(rw.within_mi)} mi, ${fmt(rw.with_reported_flow)} with a reported discharge:` : `No TCEQ-mapped permitted outfall within ${fmt(rw.within_mi)} mi.`}</p>` +
    (ofs.length ? table(ofs.slice(0, OFN), [['Permit', r => esc(r.permit || '')], ['Outfall', r => esc(r.outfall || '')], ['NPDES', r => esc(r.npdes || '')], ['Distance', r => `${fmt(r.distance_mi, 1)} mi ${esc(r.bearing)}`],
      ['Fiscal year', r => r.fiscal_year === null ? null : String(r.fiscal_year)], ['Mean reported discharge, MGD', r => r.mean_mgd === null ? null : fmt(r.mean_mgd, 3)], ['About, bbl a day', r => r.mean_bbl_per_day],
      ['Monthly range, MGD', r => r.low_mgd === null ? null : `${fmt(r.low_mgd, 3)}–${fmt(r.high_mgd, 3)}`], ['Highest maximum, MGD', r => r.highest_max_mgd === null ? null : fmt(r.highest_max_mgd, 3)]]) + (ofs.length > OFN ? `<p class="muted">The nearest ${OFN} shown; ${ofs.length - OFN} more in the JSON.</p>` : '') : '') +
    `<p class="muted">${esc(rw.is_not || '')}. ${esc(rw.source || '')}.</p>`;
  const ap = rd.discharge_applications || {}, apps = ap.applications || [];
  h += `<p><b>Applications to discharge treated produced water.</b> Within ${fmt(ap.within_mi)} mi: ${apps.length ? apps.map(a => `${esc(a.authorization)} in ${esc(a.county || 'an unstated')} County, ${fmt(a.distance_mi, 1)} mi away, first notice ${esc(a.first_notice || 'not on file')}${a.second_notice ? ', second notice ' + esc(a.second_notice) : ''}`).join('; ') : 'none pending'}. <span class="muted">${esc(ap.is_not || '')}.</span></p>`;
  const uc = rd.published_charge;
  if (uc) h += `<p><b>A published charge.</b> University Lands' ${uc.inside ? 'section holding the property' : 'nearest section'}, Block ${esc(uc.block)}, Section ${esc(uc.section)}${uc.county ? ', ' + esc(uc.county) + ' County' : ''}${uc.inside ? '' : `, lies ${fmt(uc.distance_mi, 1)} mi away`}, one of ${fmt(uc.sections_within_25mi)} within 25 mi. ${esc(uc.charges)}. <span class="muted">${esc(uc.is_not)}.</span></p>`;
  return h + `<p><a id="srcCsv" href="${API}/sources?${OPQ()}&fmt=csv">The filed mix (CSV)</a> · <a id="srcJson" href="${API}/sources?${OPQ()}">Everything here (JSON)</a></p><p class="muted">${esc(d.is_not || '')}.</p>`;
}
function buildFormations() {
  clearGroup(groups.forms); clearGroup(groups.picks); clearGroup(groups.contours);
  const fs = ((state.sc.formations || {}).surfaces) || {};
  for (const [unit, s] of Object.entries(fs)) {
    if (state.formOn[unit] === false || outsideWindow(s)) continue;
    const mesh = gridMesh(s, state.formOp[unit] ?? 0.32);
    mesh.userData = { formation: unit }; groups.forms.add(mesh);
  }
  const picks = ((state.sc.formations || {}).picks) || [];
  const pp = [], pc = [];
  for (const p of picks) {
    if (p.subsea_ft === null || state.formOn[p.unit] === false) continue;
    const v = W(p.x, p.y, p.subsea_ft); pp.push(v.x, v.y, v.z);
    const c = new THREE.Color((fs[p.unit] || {}).color || '#ffffff'); pc.push(c.r, c.g, c.b);
  }
  const pg = new THREE.BufferGeometry(); pg.setAttribute('position', new THREE.Float32BufferAttribute(pp, 3)); pg.setAttribute('color', new THREE.Float32BufferAttribute(pc, 3));
  groups.picks.add(new THREE.Points(pg, new THREE.PointsMaterial({ size: 5, sizeAttenuation: false, vertexColors: true })));
  for (const [unit, s] of Object.entries(fs)) {     // structure contours: each level drawn where the surface crosses it
    if (state.formOn[unit] === false || !s.contours || outsideWindow(s)) continue;
    const seg = [], H = state.half;
    for (const ln of s.contours.lines) for (const path of ln.paths) for (let k = 1; k < path.length; k++) {
      const a = path[k - 1], b = path[k];
      if (Math.max(Math.abs(a[0]), Math.abs(a[1]), Math.abs(b[0]), Math.abs(b[1])) > H) continue;
      const va = W(a[0], a[1], ln.z), vb = W(b[0], b[1], ln.z); seg.push(va.x, va.y, va.z, vb.x, vb.y, vb.z);
    }
    const lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.Float32BufferAttribute(seg, 3));
    const col = new THREE.Color(s.color).lerp(new THREE.Color(0xffffff), 0.35);
    const ls = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ color: col, transparent: true, opacity: 0.85 }));
    ls.userData = { formation: unit, contours: s.contours.interval_ft }; groups.contours.add(ls);
  }
}

function buildWater() {
  clearGroup(groups.water);
  for (const ww of ((state.sc.water || {}).wells) || []) {
    if (!ww.depth_ft) continue;
    const top = W(ww.x, ww.y, ww.z), bot = W(ww.x, ww.y, ww.z - ww.depth_ft);
    groups.water.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([top, bot]), new THREE.LineBasicMaterial({ color: 0x5ec8f2 })));
    for (const s of ww.screens || []) {
      if (s.top_ft === null || s.bottom_ft === null) continue;
      const a = W(ww.x, ww.y, ww.z - s.top_ft), b = W(ww.x, ww.y, ww.z - s.bottom_ft);
      const m = new THREE.Mesh(new THREE.CylinderGeometry(14, 14, Math.max(4, a.distanceTo(b)), 8), new THREE.MeshStandardMaterial({ color: 0x9fe6ff, emissive: 0x0a3344 }));
      m.position.copy(a).lerp(b, 0.5); m.userData = { water: ww.id }; groups.water.add(m); pickables.push(m);
    }
    for (const l of ww.levels || []) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(60, 2, 60), new THREE.MeshBasicMaterial({ color: 0x1e90ff }));
      m.position.copy(W(ww.x, ww.y, ww.z - l.ft_below_surface)); groups.water.add(m);
    }
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(22, 22, 12, 10), new THREE.MeshStandardMaterial({ color: 0x5ec8f2 }));
    cap.position.copy(top); cap.userData = { water: ww.id }; groups.water.add(cap); pickables.push(cap);
  }
}

function applyOrder() {
  const o = state.order || ORDER0, n = o.length;
  o.forEach((k, i) => { if (groups[k]) groups[k].renderOrder = n - i; });
  const box = $('#layerList'); if (!box) return;
  o.forEach(k => { const el = box.querySelector(`[data-ord="${k}"]`); if (el) box.appendChild(el); });
}
function moveLayer(k, d) {
  const o = [...(state.order || ORDER0)], i = o.indexOf(k), j = i + d;
  if (i < 0 || j < 0 || j >= o.length) return;
  [o[i], o[j]] = [o[j], o[i]];
  state.order = o; applyOrder(); writeHash();
}
function layerOrderControls() {
  const box = $('#layerList'); if (!box) return;
  $$('[data-ord]', box).forEach(el => {
    const k = el.dataset.ord, span = document.createElement('span');
    span.className = 'ord';
    span.innerHTML = `<button type="button" data-up="${k}" title="Draw over the layer above" aria-label="Move up">▲</button><button type="button" data-down="${k}" title="Draw under the layer below" aria-label="Move down">▼</button>`;
    span.querySelector('[data-up]').onclick = e => { e.preventDefault(); moveLayer(k, -1); };
    span.querySelector('[data-down]').onclick = e => { e.preventDefault(); moveLayer(k, 1); };
    el.appendChild(span);
  });
  $('#layerReset').onclick = () => { state.order = null; applyOrder(); writeHash(); };
  applyOrder();
}
function applyLayers() {
  for (const [k, on] of Object.entries(state.layers)) if (groups[k]) groups[k].visible = on;
  groups.marks.visible = true;
}

function rebuild() {
  buildGrid(); buildBoundary(); buildFormations(); buildWater(); buildWells(); buildCounty(); updateClip(); drawMeasure();
  if (state.uic) buildUic();
  if (state.prot) buildProt();
  if (state.aq) buildAquifers();
  if (state.gw) buildGroundwater();
  if (state.gcd) buildDistricts();
  if (state.pipe) buildPipelines();
}

// --------------------------------------------------------------------------------------------- the camera ---
function bounds() {
  const b = new THREE.Box3();
  for (const k of ['wellsA', 'wellsB', 'wellsD', 'boundary', 'marks']) b.expandByObject(groups[k]);
  if (b.isEmpty()) b.setFromCenterAndSize(new THREE.Vector3(), new THREE.Vector3(10000, 5000, 10000));
  return b;
}
function setView(kind, animate = true) {
  const b = bounds(), c = b.getCenter(new THREE.Vector3()), s = b.getSize(new THREE.Vector3());
  const r = Math.max(s.x, s.z, s.y) * 0.9;
  let pos;
  const tgt = c.clone();
  switch (kind) {
    case 'top': pos = new THREE.Vector3(c.x, c.y + r * 1.6, c.z + 0.01); break;
    case 'north': pos = new THREE.Vector3(c.x, c.y, c.z + r * 1.6); break;           // from the south, looking north
    case 'east': pos = new THREE.Vector3(c.x - r * 1.6, c.y, c.z); break;            // from the west, looking east
    case 'side': pos = new THREE.Vector3(c.x + r * 1.6, c.y, c.z); break;
    case 'shallow': tgt.y = W(0, 0, state.ground - 600).y; pos = new THREE.Vector3(c.x + r * 0.5, tgt.y + r * 0.25, c.z + r * 0.7); break;
    default: pos = new THREE.Vector3(c.x + r * 0.9, c.y + r * 0.8, c.z + r * 1.1);
  }
  flyTo(pos, tgt, animate ? 700 : 0);
}
let tween = null;
function flyTo(pos, tgt, ms) {
  if (!ms) { camera.position.copy(pos); controls.target.copy(tgt); controls.update(); return; }
  const p0 = camera.position.clone(), t0 = controls.target.clone(), start = performance.now();
  tween = now => { const f = Math.min(1, (now - start) / ms), e = f < .5 ? 2 * f * f : 1 - Math.pow(-2 * f + 2, 2) / 2;
    camera.position.lerpVectors(p0, pos, e); controls.target.lerpVectors(t0, tgt, e); if (f >= 1) tween = null; };
}
function useCamera(kind) {
  const old = camera;
  camera = kind === 'ortho' ? ortho : persp;
  camera.position.copy(old.position); controls.object = camera;
  if (camera === ortho) { const d = old.position.distanceTo(controls.target); state.extent = d * 0.9; resize(); }
  controls.update();
}

function faceSection() {     // look along the section's normal at its middle, so the slab reads as a cross-section
  const g = secGeom(); if (!g) return;
  const w = state.selected !== null ? state.sc.wells[state.selected] : null;
  const cz = state.secAz === 'lat' && w && w.heel ? w.heel.z : state.ground - 4000;
  const a = g.az * Math.PI / 180, n = new THREE.Vector3(Math.cos(a), 0, Math.sin(a));
  const tgt = W(g.cx, g.cy, cz), b = bounds(), r = Math.max(...b.getSize(new THREE.Vector3()).toArray()) * 0.9;
  flyTo(tgt.clone().add(n.multiplyScalar(r * 1.3)), tgt, 700);
}

// --------------------------------------------------------------------------------------------- clipping ---
function updateClip() {
  const planes = [];
  if (state.slice < 1) {
    const z = state.ground + (state.minZ - state.ground) * (1 - state.slice);
    clipSlice.constant = (z - state.ground) * state.ve; planes.push(clipSlice);
    $('#sliceOut').textContent = 'above ' + fmt(z, 0) + ' ft';
  } else $('#sliceOut').textContent = 'off';
  const sg = secGeom();
  if (sg) {
    // a section line at azimuth az runs (sin az, -cos az) in three's x/z; its plane's normal, across it, is (cos az, sin az)
    const a = sg.az * Math.PI / 180, n = new THREE.Vector3(Math.cos(a), 0, Math.sin(a));
    const c = W(sg.cx, sg.cy, state.ground);
    clipA.normal.copy(n); clipA.constant = -n.dot(c) + state.secW / 2;
    clipB.normal.copy(n).negate(); clipB.constant = n.dot(c) + state.secW / 2;
    planes.push(clipA, clipB);
  }
  const d = state.dwin;
  if (d.from !== null) { clipTop.constant = -d.from * state.ve; planes.push(clipTop); }
  if (d.to !== null) { clipBot.constant = d.to * state.ve; planes.push(clipBot); }
  const out = Object.values(((state.sc || {}).formations || {}).surfaces || {}).filter(outsideWindow).length;
  $('#dwOut').textContent = dwOn() ? `${fmt(d.from || 0)} to ${d.to === null ? 'the deepest' : fmt(d.to)} ft below the scene's ground${out ? `; ${out} formation surface${out === 1 ? '' : 's'} wholly outside it, not drawn` : ''}` : 'all depths';
  renderer.clippingPlanes = planes;
  secLinks();
}

// -------------------------------------------------------------------------------------------- cross-section ---
// The section's plane: north-south or east-west through the scene's origin, along the selected lateral, at an
// azimuth, or along a line drawn on the ground; moved across by an offset, positive to the right looking from A to B.
// Its two ends in the scene's frame give the export: the server draws the wells within the corridor projected onto
// the plane, each with its distance off it, with the interpolated tops and the survey drawing's tract lines.
function reach() {   // how far from the scene's origin the drawn paths go, for a section across the whole scene
  if (!state.reachFt) {
    let r = 0;
    for (const w of state.sc.wells) for (const p of w.path || []) r = Math.max(r, Math.hypot(p[0], p[1]));
    state.reachFt = Math.min(39000, Math.max(3000, Math.ceil((r + 500) / 100) * 100));
  }
  return state.reachFt;
}
function secGeom() {
  const m = state.secAz; if (m === '' || (m === 'line' && !state.secLine)) return null;
  const w = state.selected !== null ? state.sc.wells[state.selected] : null;
  let az = m === 'az' ? state.secDeg : (m === 'lat' || m === 'line') ? 0 : +m, a = null, b = null;
  if (m === 'lat' && w && w.heel && w.toe) { a = [w.heel.x, w.heel.y]; b = [w.toe.x, w.toe.y]; }
  if (m === 'line') { const L = state.secLine; a = [L[0], L[1]]; b = [L[2], L[3]]; }
  if (a) az = Math.atan2(b[0] - a[0], b[1] - a[1]) * 180 / Math.PI;
  const r = az * Math.PI / 180, ux = Math.sin(r), uy = Math.cos(r), nx = Math.cos(r), ny = -Math.sin(r), o = state.secOff || 0;
  if (a && m === 'lat') { a = [a[0] - ux * 1000, a[1] - uy * 1000]; b = [b[0] + ux * 1000, b[1] + uy * 1000]; }
  if (!a) { const h = reach(); a = [-ux * h, -uy * h]; b = [ux * h, uy * h]; }
  a = [a[0] + nx * o, a[1] + ny * o]; b = [b[0] + nx * o, b[1] + ny * o];
  return { az, cx: (a[0] + b[0]) / 2, cy: (a[1] + b[1]) / 2, a, b, len: Math.hypot(b[0] - a[0], b[1] - a[1]) };
}
function offSaid() { return state.secOff ? `${fmt(Math.abs(state.secOff))} ft ${state.secOff > 0 ? 'right' : 'left'}` : '0 ft'; }
function secLinks() {
  const m = state.secAz, g = secGeom(), more = $('#secMore');
  drawSecPts();
  if (!more) return;
  more.hidden = m === ''; $('#secDegWrap').hidden = m !== 'az'; $('#btnSecLine').hidden = m !== 'line';
  const q = g && g.len >= 200 ? `${API}/xsection?${OPQ()}&ax=${Math.round(g.a[0])}&ay=${Math.round(g.a[1])}&bx=${Math.round(g.b[0])}&by=${Math.round(g.b[1])}&corridor_ft=${state.secW}` : null;
  const dw = dwOn() ? `&top_ft=${state.dwin.from || 0}${state.dwin.to !== null ? '&base_ft=' + state.dwin.to : ''}` : '';
  for (const [id, f] of [['#secSvg', 'svg'], ['#secCsv', 'csv'], ['#secJson', 'json']]) {
    const el = $(id);
    if (q) { el.href = `${q}&fmt=${f}${f === 'svg' ? dw : ''}`; el.removeAttribute('aria-disabled'); }
    else { el.removeAttribute('href'); el.setAttribute('aria-disabled', 'true'); }
  }
  $('#secSaid').textContent = m === '' ? '' : !g ? 'Draw line, then click two points on the ground.'
    : `A to B ${fmt(g.len)} ft, heading ${fmt(((g.az % 360) + 360) % 360)}°${state.secOff ? `, moved ${offSaid()} of it` : ''}${dwOn() ? '; the drawing keeps the depth window' : ''}`;
}
function drawSecPts() {
  clearGroup(groups.secline);
  const L = state.secDrawing ? state.secPts : (state.secAz === 'line' && state.secLine ? [state.secLine.slice(0, 2), state.secLine.slice(2)] : []);
  if (!L.length) return;
  const P = L.map(p => W(p[0], p[1], state.ground + 4)), rad = Math.max(40, (state.half || 6000) / 150);
  for (const v of P) { const s = new THREE.Mesh(new THREE.SphereGeometry(rad, 10, 8), new THREE.MeshBasicMaterial({ color: 0xffb020 })); s.position.copy(v); groups.secline.add(s); }
  if (P.length > 1) groups.secline.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(P), new THREE.LineBasicMaterial({ color: 0xffb020 })));
}
function toggleSecLine(on) {
  state.secDrawing = on === undefined ? !state.secDrawing : on; state.secPts = [];
  $('#btnSecLine').setAttribute('aria-pressed', state.secDrawing ? 'true' : 'false'); drawSecPts();
  if (state.secDrawing) flash('Click two points on the ground: the section runs from the first (A) to the second (B).');
}
function addSecPoint(p) {
  state.secPts.push([Math.round(p.x), Math.round(p.y)]); drawSecPts();
  if (state.secPts.length < 2) return;
  const [a, b] = state.secPts, len = Math.hypot(b[0] - a[0], b[1] - a[1]);
  state.secDrawing = false; state.secPts = []; $('#btnSecLine').setAttribute('aria-pressed', 'false');
  if (len < 200) { drawSecPts(); flash('A section line is at least 200 ft long: none kept.'); return; }
  setSection('line', { line: [...a, ...b], off: 0 });
  flash(`Section line drawn, ${fmt(len)} ft from A to B. Its drawing, CSV and JSON are under the section controls.`);
}
function setSection(m, o = {}) {   // a section's mode and settings, from the controls, a kept view or a story's step
  state.secAz = m;
  if (o.w !== undefined) state.secW = Math.max(200, Math.min(6000, Math.round(+o.w / 100) * 100 || 1000));
  if (o.deg !== undefined) state.secDeg = Math.max(0, Math.min(180, Math.round(+o.deg) || 0));
  if (o.off !== undefined) state.secOff = Math.max(-6000, Math.min(6000, Math.round(+o.off / 100) * 100 || 0));
  if (o.line !== undefined) state.secLine = o.line ? o.line.map(v => Math.round(+v)) : null;
  $('#secAz').value = m; $('#secW').value = state.secW; $('#secWOut').textContent = fmt(state.secW) + ' ft';
  $('#secDeg').value = state.secDeg; $('#secOff').value = state.secOff; $('#secOffOut').textContent = offSaid();
  if (o.apply === false) return;
  updateClip();
  if (o.fly !== false && secGeom()) faceSection();
  writeHash();
}
function secView() {   // the section kept in a view; none when it is off, or a line not yet drawn
  const m = state.secAz; if (m === '' || (m === 'line' && !state.secLine)) return undefined;
  const v = { m: { 0: 'ns', 90: 'ew' }[m] || m, w: state.secW, o: state.secOff };
  if (m === 'az') v.az = state.secDeg;
  if (m === 'line') v.a = state.secLine.slice();
  return v;
}
function applySecView(x) {   // a kept section, checked; anything else turns the section off
  const ok = x && typeof x === 'object' && ['ns', 'ew', 'lat', 'az', 'line'].includes(x.m)
    && (x.m !== 'line' || (Array.isArray(x.a) && x.a.length === 4 && x.a.every(v => isFinite(+v))));
  if (state.secDrawing) toggleSecLine(false);
  if (!ok) { setSection('', { apply: false }); return; }
  setSection({ ns: '0', ew: '90' }[x.m] || x.m, { w: x.w ?? 1000, off: x.o ?? 0, deg: x.m === 'az' ? x.az : undefined, line: x.m === 'line' ? x.a : undefined, apply: false });
}
function dwOn() { return state.dwin.from !== null || state.dwin.to !== null; }
function outsideWindow(s) {   // a formation surface lying wholly above or below the depth window
  const d = state.dwin; if (!dwOn() || !s.grid) return false;
  let lo = Infinity, hi = -Infinity;
  for (const row of s.grid.z) for (const z of row) if (z !== null) { if (z < lo) lo = z; if (z > hi) hi = z; }
  if (hi === -Infinity) return false;
  return (d.to !== null && hi < state.ground - d.to) || (d.from !== null && lo > state.ground - d.from);
}
function cleanWindow(from, to) {
  const n = v => (v === '' || v === null || v === undefined || !isFinite(+v)) ? null : Math.max(0, Math.min(40000, Math.round(+v)));
  const f = n(from) || null, t = n(to);
  return f !== null && t !== null && f >= t ? null : { from: f, to: t };
}
function setDepthWindow(from, to, fly = false) {
  const w = cleanWindow(from, to);
  if (!w) { flash('The depth window\'s top must lie above its bottom.'); $('#dwFrom').value = state.dwin.from ?? ''; $('#dwTo').value = state.dwin.to ?? ''; return; }
  state.dwin = w; $('#dwFrom').value = w.from ?? ''; $('#dwTo').value = w.to ?? '';
  buildFormations(); if (state.aq) buildAquifers(); updateClip(); writeHash();
  if (fly) {
    if (state.ve < SHALLOW_VE) { state.ve = SHALLOW_VE; $('#ve').value = SHALLOW_VE; $('#veOut').textContent = SHALLOW_VE + '×'; rebuild(); }
    setView('shallow');
  }
}

// ------------------------------------------------------------------------------------------------- HUD ---
function hud() {
  const az = Math.atan2(camera.position.x - controls.target.x, camera.position.z - controls.target.z);
  $('#compass .needle').style.transform = `rotate(${(az * 180 / Math.PI)}deg)`;
  // scale bar: feet per pixel at the target
  const h = vp.clientHeight || 600;
  let ftpp;
  if (camera === ortho) ftpp = (ortho.top - ortho.bottom) / ortho.zoom / h;
  else ftpp = 2 * Math.tan(persp.fov * Math.PI / 360) * camera.position.distanceTo(controls.target) / h;
  const nice = [100, 250, 500, 1000, 2000, 2640, 5280, 10560, 26400];
  const want = ftpp * 120, L = nice.find(v => v >= want) || nice[nice.length - 1];
  $('#scalebar').innerHTML = `<div class="bar" style="width:${Math.round(L / ftpp)}px"></div>${L >= 5280 ? fmt(L / 5280, 1) + ' mi' : fmt(L) + ' ft'} · VE ${state.ve}×`;
  // depth scale at the target's vertical, true depths
  const ds = $('#depthscale'); ds.innerHTML = '';
  const top = state.ground, bot = state.minZ, step = (top - bot) > 6000 ? 2000 : 1000;
  for (let z = Math.ceil(bot / step) * step; z <= top; z += step) {
    const v = W(0, 0, z); v.x = controls.target.x; v.z = controls.target.z; v.project(camera);
    const y = (1 - (v.y + 1) / 2) * h - 80; if (y < 0 || y > h - 140) continue;
    const t = document.createElement('div'); t.className = 'tick'; t.style.top = y + 'px';
    t.textContent = (z >= 0 ? '+' : '') + fmt(z) + ' ft'; ds.appendChild(t);
  }
}

// ------------------------------------------------------------------------------------------- picking ---
const ray = new THREE.Raycaster(); ray.params.Line.threshold = 40;
const mouse = new THREE.Vector2();
function pick(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  mouse.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(mouse, camera);
  const hits = ray.intersectObjects(pickables.filter(o => o.parent && o.parent.visible), false);
  return hits.find(h => !renderer.clippingPlanes.some(p => p.distanceToPoint(h.point) < 0)) || null;
}
function geoOf(x, y) {   // display only: the local frame's inverse near its origin, good to a metre over a few miles
  const f = state.sc.frame, lat = f.lat0 + y * 0.3048 / 110574, lon = f.lon0 + x * 0.3048 / (111320 * Math.cos(f.lat0 * Math.PI / 180));
  return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
}
renderer.domElement.addEventListener('pointermove', ev => {
  const h = pick(ev), tip = $('#tooltip');
  if (h) {
    const t = unW(h.point);
    $('#coords').textContent = `${geoOf(t.x, t.y)} · elevation ${fmt(t.z)} ft (${fmt(state.ground - t.z)} ft below ground)`;
    const u = h.object.userData;
    if (u.well !== undefined) {
      const w = state.sc.wells[u.well];
      tip.innerHTML = `<b>${esc(w.api)}</b> <span class="badge ${w.class}" style="color:#0d1117">${w.class}</span><br>${esc(w.status)}<br>${w.horizontal ? 'horizontal' : 'vertical'}${w.landing && w.landing.unit ? ' · landing ' + esc(w.landing.unit) : ''}${u.perf ? '<br>perforated interval' : ''}`;
    } else if (u.prot !== undefined) {
      tip.innerHTML = protTip(u.prot, u.kind);
    } else if (u.uic !== undefined) {
      tip.innerHTML = uicTip(state.uic.wells[u.uic]);
    } else if (u.gwdb !== undefined) {
      tip.innerHTML = gwTip((state.gw || { wells: [] }).wells[u.gwdb]);
    } else if (u.pipe !== undefined) {
      tip.innerHTML = pipeTip(((state.pipe || {}).lines || [])[u.pipe]);
    } else if (u.water) {
      const ww = state.sc.water.wells.find(x => x.id === u.water);
      tip.innerHTML = `<b>Water well</b> (driller's report)<br>depth ${fmt(ww.depth_ft)} ft${ww.levels.length ? '<br>water at ' + fmt(ww.levels[0].ft_below_surface) + ' ft below surface (' + esc(ww.levels[0].date || 'undated') + ')' : ''}${ww.tests.length ? '<br>test ' + fmt(ww.tests[0].gpm) + ' gpm (' + esc(ww.tests[0].type || '') + ')' : ''}`;
    } else tip.innerHTML = '';
    if (tip.innerHTML) { tip.hidden = false; const r = vp.getBoundingClientRect(); tip.style.left = (ev.clientX - r.left + 14) + 'px'; tip.style.top = (ev.clientY - r.top + 10) + 'px'; }
  } else { tip.hidden = true; }
  if (state.tractsOn) { const g = groundPoint(ev), t = g && tractAt(g.x, g.y); $('#tractOut').textContent = t ? `${tractText(t)} (survey drawing)` : ''; }
});
let downAt = null;
renderer.domElement.addEventListener('pointerdown', ev => { downAt = [ev.clientX, ev.clientY]; });
renderer.domElement.addEventListener('pointerup', ev => {
  if (!downAt || Math.hypot(ev.clientX - downAt[0], ev.clientY - downAt[1]) > 4) return;
  if (state.secDrawing) { const p = groundPoint(ev); if (p) addSecPoint(p); return; }
  if (state.drawing) { const p = groundPoint(ev); if (p) { state.area.push([Math.round(p.x), Math.round(p.y)]); drawArea(); } return; }
  const h = pick(ev);
  if (state.measure) { if (h) addMeasure(h); return; }
  if (h && h.object.userData.uic !== undefined) { showUic(h.object.userData.uic); return; }
  if (h && h.object.userData.prot !== undefined) { select(h.object.userData.prot); return; }
  if (h && h.object.userData.well !== undefined) select(h.object.userData.well); else if (!h) select(null);
});

// ---------------------------------------------------------------------------------------- a drawn area ---
// Clicks on the ground plane, in the scene's frame; the screen keeps the wells whose surface lies in the area or
// whose path crosses it in plan.
function groundPoint(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  mouse.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(mouse, camera);
  const hit = ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
  return hit ? unW(hit) : null;
}
function areaAcres(pts = state.area || []) {
  let s = 0;
  for (let i = 0; i < pts.length; i++) { const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % pts.length]; s += x1 * y2 - x2 * y1; }
  return Math.abs(s) / 2 / 43560;
}
function drawArea() {
  clearGroup(groups.area);
  const pts = state.area || []; if (!pts.length) return;
  const P = pts.map(p => W(p[0], p[1], state.ground + 4)), rad = Math.max(40, (state.half || 6000) / 150);
  for (const v of P) { const m = new THREE.Mesh(new THREE.SphereGeometry(rad, 10, 8), new THREE.MeshBasicMaterial({ color: 0x38c6d9 })); m.position.copy(v); groups.area.add(m); }
  if (P.length > 1) groups.area.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(P.length > 2 ? [...P, P[0]] : P), new THREE.LineBasicMaterial({ color: 0x38c6d9 })));
}
function toggleArea() {
  const btn = $('#btnArea');
  if (!state.drawing) {
    state.drawing = true; state.area = []; drawArea(); btn.setAttribute('aria-pressed', 'true');
    flash('Click the corners of an area on the ground; press Area again to finish.'); return;
  }
  state.drawing = false; btn.setAttribute('aria-pressed', 'false');
  if ((state.area || []).length < 3) { state.area = []; drawArea(); flash('An area needs three corners: none kept.'); return; }
  drawArea();
  flash(`Area drawn: ${state.area.length} corners, ${fmt(areaAcres(), 0)} acres. The Wells tab can screen by it.`);
}
function toScreen(x, y) {
  const v = W(x, y, state.ground).project(camera), r = renderer.domElement.getBoundingClientRect();
  return { left: r.left + (v.x + 1) / 2 * r.width, top: r.top + (1 - v.y) / 2 * r.height };
}

// ------------------------------------------------------------------- injection and disposal wells (UIC) ---
// The Commission's UIC records round the property: a permit's interval, rate and pressure, never what was injected,
// drawn below the scene's ground (the injection well's own ground is not held). Numbers only.
async function loadUic() {
  try { const r = await fetch(`${API}/uic?pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`); state.uic = r.ok ? await r.json() : { wells: [] }; }
  catch (e) { state.uic = { wells: [] }; }
  buildUic(); applyLayers(); uicFlash();
}
function uicFlash() {
  const n = ((state.uic || {}).wells || []).length;
  if (state.layers.uic) flash(n ? `${n} injection or disposal well${n === 1 ? '' : 's'} (UIC) round the property, each permitted interval drawn below the scene's ground: orange disposal, green recovery. A permit, not what was injected.` : 'No injection or disposal well (UIC) is held round this property.');
}
const UIC_COL = t => (t === '1' || t === '2') ? 0xff7a45 : t === '3' ? 0x45d483 : 0x9aa4b2;
function buildUic() {
  clearGroup(groups.uic);
  ((state.uic || {}).wells || []).forEach((q, i) => {
    const col = UIC_COL(q.type), top = W(q.x, q.y, state.ground);
    const cap = new THREE.Mesh(new THREE.ConeGeometry(45, 110, 8), new THREE.MeshStandardMaterial({ color: col }));
    cap.position.copy(top); cap.position.y += 55; cap.userData = { uic: i }; groups.uic.add(cap); pickables.push(cap);
    if (!q.interval) return;
    const a = W(q.x, q.y, state.ground - q.interval.top_ft), b = W(q.x, q.y, state.ground - q.interval.bottom_ft);
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([top, a]), new THREE.LineDashedMaterial({ color: col, dashSize: 120, gapSize: 80 }));
    line.computeLineDistances(); groups.uic.add(line);
    const m = new THREE.Mesh(new THREE.CylinderGeometry(32, 32, Math.max(6, a.distanceTo(b)), 10), new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.3 }));
    m.position.copy(a).lerp(b, 0.5); m.userData = { uic: i }; groups.uic.add(m); pickables.push(m);
  });
}
const uicLine = q => `UIC ${q.uic}${q.api ? ' · API ' + q.api : ''}`;
const unitOf = u => u ? (u.unit ? `${esc(u.unit)} <span class="muted">(inferred from the interpolated tops)</span>` : `<span class="muted">${esc(u.why || 'not read')}</span>`) : '—';
function uicTip(q) {
  const iv = q.interval, ut = iv && iv.unit_at_top && iv.unit_at_top.unit;
  return `<b>${esc(uicLine(q))}</b><br>${esc(q.type_label || 'type ' + q.type)}${q.active === false ? ' (permit not active)' : ''}<br>${iv ? `permitted ${fmt(iv.top_ft)}–${fmt(iv.bottom_ft)} ft${ut ? ' · its top in the ' + esc(ut) + ' (inferred)' : ''}` : esc(q.interval_set_aside || 'no permitted interval')}`;
}
function showUic(i) {
  const q = state.uic.wells[i], iv = q.interval, rp = q.reported || {}, pm = q.permitted || {};
  $('#inspector').innerHTML = `<h3>${esc(uicLine(q))}</h3><p class="muted">${esc(q.type_label || '')}. ${esc(state.uic.is_not || '')}.</p>` + dl([
    ['Permit', (q.active === null ? 'not stated' : q.active ? 'active, by the record\'s flag' : 'not active, by the record\'s flag') + ((q.dates || {}).canceled ? `; a cancellation dated ${esc(q.dates.canceled)} is on file` : '') + ((q.dates || {}).plugged ? `; plugged ${esc(q.dates.plugged)} on file` : '')],
    ['Commercial on an H-10', q.commercial === null ? '—' : q.commercial ? 'yes' : 'no'],
    ['Permitted interval', iv ? `${fmt(iv.top_ft)} to ${fmt(iv.bottom_ft)} ft below the ground` : esc(q.interval_set_aside || 'not on file')],
    ['Its top lies in', iv ? unitOf(iv.unit_at_top) : '—'], ['Its bottom lies in', iv ? unitOf(iv.unit_at_bottom) : '—'],
    ['Permitted rate', pm.max_bbl_day ? `${fmt(pm.max_bbl_day)} bbl/day <span class="muted">(a permit, not a volume injected)</span>` : '—'],
    ['Permitted pressure', pm.max_psi ? `${fmt(pm.max_psi)} psi` : '—'],
    ['H-10 reports', (() => { const wn = state.uic.window || {}, span = `${esc(wn.first || '')} to ${esc(wn.last || '')}`; return (rp.months ? `${fmt(rp.bbl)} bbl over ${rp.months} month${rp.months === 1 ? '' : 's'} of the window, ${span}; highest ${rp.max_psi === null || rp.max_psi === undefined ? 'pressure not reported' : fmt(rp.max_psi) + ' psi'}` : `no month reported in the window, ${span}`) + (rp.latest ? `; its latest report ${esc(rp.latest)}` : ''); })()],
    ['Dates', esc(Object.entries(q.dates || {}).filter(([, v]) => v).map(([k, v]) => `${k.toUpperCase()} ${v}`).join(' · ') || '—')],
    ['From the scene\'s centre', `${fmt(q.distance_ft)} ft`]]) + `<p class="muted small">${esc(state.uic.source || '')}. ${esc(state.uic.unit_basis || '')}.</p>`;
}

// ------------------------------------------------------------------------- groundwater protection, as filed ---
// Each well's protection depth (the Groundwater Advisory Unit's letters) and surface shoe (the casing store: wells
// completed since 2014) as rings on its own path; the rest in the inspector and the Water tab. Figures side by side,
// never a finding about a well.
function loadProtection() {
  if (!state.protLoading) state.protLoading = (async () => {
    try { const r = await fetch(`${API}/protection?${OPQ()}`); state.prot = r.ok ? await r.json() : { wells: {}, summary: null }; }
    catch (e) { state.prot = { wells: {}, summary: null }; }
    buildProt(); applyLayers();
    if (state.selected !== null) inspector();
  })();
  return state.protLoading;
}
function protFlash() {
  if (state.layers.prot) flash('Each well\'s protection depth from its letters (blue ring) and its surface shoe from the casing store (amber ring), on its own path. Figures side by side, never a finding about a well; the shallow view shows them best.');
}
const PROT_COL = { letter: 0x4aa3ff, shoe: 0xffb020 };
const PROT_CLS = { within: 'within the 200 ft above the shoe', above: 'more than 200 ft above the shoe', below: 'below the shoe' };
const yrs = y => !y ? 'no date' : y[0] === y[1] ? String(y[0]) : `${y[0]}–${y[1]}`;
function pathAtDepth(w, depth) {   // the point on a well's own path at a depth below its own ground
  const p = w.path || [], z0 = (w.surface || {}).z;
  if (!p.length || z0 === undefined || z0 === null) return null;
  const z = z0 - depth;
  for (let k = 1; k < p.length; k++) {
    const a = p[k - 1], b = p[k];
    if ((a[2] - z) * (b[2] - z) <= 0 && a[2] !== b[2]) { const f = (a[2] - z) / (a[2] - b[2]); return [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), z]; }
  }
  return null;
}
function buildProt() {
  clearGroup(groups.prot);
  for (let k = pickables.length - 1; k >= 0; k--) if (!pickables[k].parent) pickables.splice(k, 1);
  const P = (state.prot || {}).wells || {};
  state.sc.wells.forEach((w, i) => {
    const r = P[w.api8]; if (!r) return;
    for (const [kind, d] of [['letter', r.letter && r.letter.depth_ft], ['shoe', r.shoe && r.shoe.depth_ft]]) {
      const at = d ? pathAtDepth(w, d) : null; if (!at) continue;
      const m = new THREE.Mesh(new THREE.TorusGeometry(kind === 'shoe' ? 120 : 90, 14, 6, 28), new THREE.MeshStandardMaterial({ color: PROT_COL[kind], emissive: PROT_COL[kind], emissiveIntensity: 0.35 }));
      m.rotation.x = Math.PI / 2; m.position.copy(W(at[0], at[1], at[2])); m.userData = { prot: i, kind };
      groups.prot.add(m); pickables.push(m);
    }
  });
}
function protTip(i, kind) {
  const w = state.sc.wells[i], r = ((state.prot || {}).wells || {})[w.api8] || {}, L = r.letter, S = r.shoe;
  const what = kind === 'shoe' && S ? `surface shoe ${fmt(S.depth_ft)} ft (completed ${S.completion_year}; the casing store)` : L ? `protection depth ${fmt(L.depth_ft)} ft (letters of ${esc(yrs(L.years))})` : '';
  return `<b>${esc(w.api)}</b><br>${what}${r.against ? '<br>' + esc(r.against.said) : ''}<br><span class="muted">as filed, not a finding about the well</span>`;
}
const casingText = s => `${s.size_in ?? '?'} in to ${fmt(s.depth_ft)} ft${s.sacks !== null ? ', ' + fmt(s.sacks) + ' sacks' : ''}${s.hole_in !== null ? ', ' + s.hole_in + ' in hole' : ''}${s.cement_top_ft !== null ? ', top of cement ' + fmt(s.cement_top_ft) + ' ft' : ''}`;
function protHtml(w) {
  const head = '<h4>Groundwater protection, as filed</h4>';
  if (state.prot === undefined) { loadProtection(); return head + '<p class="muted">Reading the protection records…</p>'; }
  const r = (state.prot.wells || {})[w.api8];
  if (!r) return head + '<p class="muted">None of this well\'s protection records is held here.</p>';
  const L = r.letter, S = r.shoe, H = r.h15, P = r.w3, X = r.separation;
  return head + dl([
    ['Protection depth (its letters)', L ? `${fmt(L.depth_ft)} ft below the ground, letters of ${esc(yrs(L.years))}${L.field_rules ? '; field rules apply' : ''}` : 'no letter on file'],
    ['Surface shoe (the casing store)', S ? `${fmt(S.depth_ft)} ft, completed ${S.completion_year}` : '<span class="muted">not in the casing store, which holds wells completed since 2014</span>'],
    ['Against the shoe', r.against ? esc(r.against.said) : '<span class="muted">not read: it takes both figures</span>'],
    r.dates_note && ['Dates', esc(r.dates_note)],
    ['Casing strings, as filed', (r.strings || []).length ? esc(r.strings.map(casingText).join('; ')) : 'none on file'],
    ['H-15, the latest', H ? `base of usable water ${fmt(H.base_ft)} ft; ${esc(H.said)}` : 'none on file'],
    P && ['W-3, the latest', esc(`of ${P.date || 'no date'}; its usable-water depth ${P.usable_water_ft ? P.usable_water_ft.toLocaleString() + ' ft' : 'not given'}; against it: ${P.against_its_depth}`) + (P.letter_depth_ft ? esc(`; against the letters' ${P.letter_depth_ft.toLocaleString()} ft: ${P.against_the_letter}`) : '')],
    X && ['Down to the completed interval', `${fmt(X.distance_ft)} ft to ${esc(X.to)} at ${fmt(X.interval_top_tvd_ft)} ft TVD <span class="muted">(${esc(X.how)})</span>; tops between, interpolated: ${esc(X.tops_between.map(t => t.unit).join(', ') || 'none mapped')}`]]) +
    `<div class="note">${esc(state.prot.is_not || '')}.</div>`;
}
function protWaterHtml() {
  const ps = (state.prot || {}).summary;
  if (!ps) return '<h2 style="margin-top:18px">Groundwater protection at the wells</h2><p class="muted">The protection records are not held here.</p>';
  const ord = { below: 0, above: 1, within: 2 };
  const rows = Object.entries(state.prot.wells || {}).filter(([, r]) => r.against).map(([a, r]) => ({ a, r }))
    .sort((x, y) => ord[x.r.against.class] - ord[y.r.against.class] || x.r.against.shoe_below_depth_ft - y.r.against.shoe_below_depth_ft);
  const d = ps.depth_ft, sep = ps.separation_ft, inj = state.prot.injection || [];
  let h = `<h2 style="margin-top:18px">Groundwater protection at the wells, as filed</h2><p>Of ${ps.wells} wells, <b>${ps.with_letter}</b> carry a protection depth from the Groundwater Advisory Unit's letters${d ? ` (median ${fmt(d.median)} ft; ${fmt(d.shallowest)} to ${fmt(d.deepest)} ft)` : ''}${ps.letters ? `, letters of ${ps.letters[0]} to ${ps.letters[1]}` : ''}, and <b>${ps.with_shoe}</b> a surface shoe in the casing store (wells completed since 2014). Of the ${ps.with_both} with both, the protection depth lies within the 200 ft above the shoe at <b>${ps.against.within}</b>, more than 200 ft above it at <b>${ps.against.above}</b> and below it at <b>${ps.against.below}</b>. ${ps.h15} carry an H-15 and ${ps.w3} a W-3 plugging record.${sep ? ` From the protection depth down to the completed interval: ${fmt(sep.least)} ft at the least, median ${fmt(sep.median)} ft, over ${sep.wells} wells.` : ''}</p><p class="muted">${esc(state.prot.is_not || '')}.</p>`;
  h += table(rows, [['API', x => `<a href="#" data-psel="${esc(x.a)}">${esc(x.r.api)}</a>`], ['Protection depth ft', x => x.r.letter.depth_ft], ['Letters', x => esc(yrs(x.r.letter.years))],
    ['Shoe ft', x => x.r.shoe.depth_ft], ['Completed', x => esc(x.r.shoe.completion_year)], ['Shoe below the depth, ft', x => x.r.against.shoe_below_depth_ft], ['Where the depth lies', x => esc(PROT_CLS[x.r.against.class])],
    ['Deepest water well within a mile', x => { const v = (x.r.water_wells || {}).deepest; return v ? `${fmt(v.depth_ft)} ft, ${fmt(v.distance_ft / 5280, 1)} mi off (${esc(v.source)})` : x.r.water_wells ? 'none with a depth' : '—'; }],
    ['Shoe below it, ft', x => { const v = x.r.water_wells || {}; return v.deepest ? v.shoe_below_it_ft : '—'; }]]);
  const bw = state.prot.beside_water_wells;
  if (bw && bw.with_a_shoe) h += `<p>Beside each surface shoe, the deepest water well within a mile of the well's surface location, by its driller's report or TWDB's database: ${bw.with_a_water_well} of the ${bw.with_a_shoe} wells with a shoe on file have one${bw.shoe_below_it_ft ? `; the shoe lies a median ${fmt(bw.shoe_below_it_ft.median)} ft below it (from ${fmt(bw.shoe_below_it_ft.least)} to ${fmt(bw.shoe_below_it_ft.most)} ft)` : ''}${bw.water_well_reaches_below_the_shoe ? `, and at ${bw.water_well_reaches_below_the_shoe} the water well's reported depth reaches below the shoe` : ', and at none does a water well\'s reported depth reach below the shoe'}. ${esc(bw.is_not)}.</p>`;
  if (inj.length) h += '<p>Injection wells with a letter of their own: ' + inj.map(q => esc(`UIC ${q.uic}: protection depth ${q.depth_ft.toLocaleString()} ft; the permitted interval's top ${q.interval_top_ft === null ? 'not on file' : `${q.interval_top_ft.toLocaleString()} ft, ${q.distance_ft.toLocaleString()} ft below it`}`)).join('; ') + '.</p>';
  return h;
}

// ------------------------------------------------------------------------------- the tracts round the property ---
// The Commission's survey drawing round the property, by number only: a survey's name is a grantee's, never kept.
async function loadTracts() {
  try { const r = await fetch(`${API}/tracts?pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`); state.tracts = r.ok ? (await r.json()).tracts : []; }
  catch (e) { state.tracts = []; }
}
function tractAt(x, y) {
  for (const t of state.tracts || []) {
    const R = t.ring; let inside = false;
    for (let i = 0, j = R.length - 1; i < R.length; j = i++) {
      const [xi, yi] = R[i], [xj, yj] = R[j];
      if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) inside = !inside;
    }
    if (inside) return t;
  }
  return null;
}
const tractText = t => `Section ${t.section}, Block ${t.block}, Abstract ${t.abstract}`;
function toggleTracts() {
  state.tractsOn = !state.tractsOn; $('#btnTracts').setAttribute('aria-pressed', String(state.tractsOn));
  clearGroup(groups.tracts); $('#tractOut').textContent = '';
  if (!state.tractsOn) return;
  for (const t of state.tracts || []) {
    const P = t.ring.map(p => W(p[0], p[1], state.ground + 3));
    groups.tracts.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([...P, P[0]]), new THREE.LineBasicMaterial({ color: 0x8b98a5, transparent: true, opacity: 0.75 })));
  }
  const n = (state.tracts || []).length;
  flash(n ? `${n} tract${n === 1 ? '' : 's'} of the Commission's survey drawing round the property, by number; point at the ground to read one. Survey names are not kept.` : 'No tract outlines are held round this property.');
}

// -------------------------------------------------------------------------------------------- measure ---
function addMeasure(h) {
  const t = unW(h.point);
  state.mpts.push({ ...t, well: h.object.userData.well });
  if (state.mpts.length > 2) state.mpts = state.mpts.slice(-1);
  drawMeasure();
}
async function drawMeasure() {
  clearGroup(groups.measure);
  const out = $('#measureOut');
  if (!state.measure || !state.mpts.length) { out.hidden = true; return; }
  const P = state.mpts.map(p => W(p.x, p.y, p.z));
  for (const v of P) { const m = new THREE.Mesh(new THREE.SphereGeometry(40, 10, 8), new THREE.MeshBasicMaterial({ color: 0xffffff })); m.position.copy(v); groups.measure.add(m); }
  if (P.length === 2) groups.measure.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(P), new THREE.LineBasicMaterial({ color: 0xffffff })));
  out.hidden = false;
  const pts = state.mpts.slice();
  let html = 'Pick a second point.';
  const [a, b] = pts;
  if (b) {
  const dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z;
  html = `<b>Between the two points</b> (true geometry, no exaggeration)<br>3D ${fmt(Math.hypot(dx, dy, dz))} ft · horizontal ${fmt(Math.hypot(dx, dy))} ft · vertical ${fmt(Math.abs(dz))} ft`;
  const wa = state.sc.wells[a.well], wb = state.sc.wells[b.well];
  if (wa && wb && a.well !== b.well) {
    try {
      const r = await (await fetch(`${API}/measure?pid=${encodeURIComponent(PID)}&a=${wa.api8}&b=${wb.api8}${RADIUS ? '&radius_mi=' + RADIUS : ''}`)).json();
      if (r.separation) html += `<br><b>${esc(wa.api)} to ${esc(wb.api)}</b>: minimum separation ${fmt(r.separation.distance_ft)} ft (${fmt(r.separation.horizontal_ft)} across, ${fmt(r.separation.vertical_ft)} vertical)`;
      if (r.spacing && r.spacing.plan_spacing_ft !== undefined) html += `<br>lateral spacing ${fmt(r.spacing.plan_spacing_ft)} ft over ${fmt(r.spacing.overlap_ft)} ft of overlap · heel to heel ${fmt(r.spacing.heel_to_heel_ft)} ft · toe to toe ${fmt(r.spacing.toe_to_toe_ft)} ft`;
      html += `<br><span class="muted">${esc(r.qualifier || r.why || '')}. ${esc(r.is_not || '')}.</span>`;
    } catch (e) { html += '<br><span class="muted">the measurement service did not answer</span>'; }
  }
  }
  out.innerHTML = html + '<br><span class="muted">reading where the points lie…</span>';
  const pl = await Promise.all(pts.map(placeOf));
  if (!state.measure || state.mpts.length !== pts.length || state.mpts.some((p, i) => p !== pts[i])) return;
  const isnot = (pl.find(Boolean) || {}).is_not;
  out.innerHTML = html + pl.map((d, i) => placeSaid(d, i + 1)).join('') + (isnot ? `<br><span class="muted">${esc(isnot)}.</span>` : '');
}
async function placeOf(p) {   // where a picked point lies, read by the server; kept by its coordinates
  const c = (state.placeCache = state.placeCache || {}), k = [p.x, p.y, p.z].map(v => Math.round(v)).join() + ',' + (p.well ?? '');
  if (!(k in c)) {
    const w = p.well !== undefined && p.well !== null ? state.sc.wells[p.well] : null;
    try { const r = await fetch(`${API}/point?${OPQ()}&x=${p.x.toFixed(1)}&y=${p.y.toFixed(1)}&z=${p.z.toFixed(1)}${w ? '&api=' + encodeURIComponent(w.api) : ''}`); c[k] = r.ok ? await r.json() : null; }
    catch (e) { c[k] = null; }
  }
  return c[k];
}
function placeSaid(d, i) {
  if (!d) return `<br><span class="muted">Point ${i}: where it lies was not read</span>`;
  const u = d.unit || {}, pr = d.property, parts = [`${fmt(d.below_scene_ground_ft)} ft below the scene's ground (elevation ${fmt(d.point.elevation_ft)} ft)`];
  if (d.well) parts.push(`${fmt(d.well.below_its_ground_ft)} ft below ${esc(d.well.api)}'s filed ground`);
  if (pr) parts.push(`${pr.inside ? 'inside' : 'outside'} the property, ${fmt(pr.edge_ft)} ft from its edge in plan`);
  if (d.tract) parts.push(`${esc(tractText(d.tract))} (survey drawing)`);
  parts.push(u.unit ? `in the ${esc(u.unit)} by the interpolated tops, ${fmt(u.below_top_ft)} ft below its top${u.thickness_ft !== undefined ? `; the ${esc(u.unit)} is ${fmt(u.thickness_ft)} ft thick here` : ''}` : esc(u.why || 'no unit read'));
  return `<br><b>Point ${i}</b>: ${parts.join('; ')}`;
}

// -------------------------------------------------------------------------------------------- inspector ---
function vol(v, unit) { return v === null || v === undefined ? 'not on file' : fmt(v) + ' ' + unit; }
function select(idx) {
  state.selected = idx; buildWells(); inspector(); updateClip(); writeHash();
}
function dl(pairs) { return '<dl>' + pairs.filter(p => p).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join('') + '</dl>'; }
const NAMES = '<span class="muted">names are not shown (data rules)</span>';
function opCell(w) {
  if (state.opOf === undefined) return '<span class="muted">reading the operator store…</span>';
  const o = state.opOf[w.api];
  return (o ? `<code>${esc(o[0])}</code> <span class="muted">${o[1] === 'now' ? 'the number of record now' : 'the last number of record'}</span>` : '<span class="muted">none on file</span>') + '; ' + NAMES;
}
const leasesOf = w => (((w.production || {}).monthly || {}).leases || []);
function leaseCell(w) {
  const ids = leasesOf(w).map(L => L.lease).filter(Boolean);
  return (ids.length ? `<code>${esc(ids.join(' '))}</code> <span class="muted">the Commission's id</span>` : '<span class="muted">none on file in the monthly extract</span>') + '; ' + NAMES;
}
function opHistCell(w) {     // a lease's operator numbers by month filed, where they changed
  const hs = leasesOf(w).filter(L => (L.operator_history || []).length > 1);
  return hs.length ? hs.map(L => `<code>${esc(L.lease)}</code> ` + L.operator_history.map(r => `${esc(r[2])} <span class="muted">from ${esc(r[0])}</span>`).join(', ')).join('<br>') : '<span class="muted">one number throughout, or no months held</span>';
}
function fieldCell(w) {
  const f = [...new Set(leasesOf(w).map(L => L.field_no).filter(Boolean))];
  return f.length ? `<code>${esc(f.join(' '))}</code>` : '<span class="muted">none on file</span>';
}
async function loadFootage(w) {   // the path by tract in plan, from the survey drawing: numbers only
  const c = (state.footCache = state.footCache || {});
  if (!c[w.api]) {
    try { const r = await fetch(`${API}/footage?${OPQ()}&api=${encodeURIComponent(w.api)}`); c[w.api] = r.ok ? await r.json() : { tracts: null, detail: (await r.json().catch(() => ({}))).detail }; }
    catch (e) { c[w.api] = { tracts: null }; }
  }
  const d = c[w.api], el = $('#tractFoot');
  if (!el || state.selected === null || state.sc.wells[state.selected].api !== w.api) return;
  el.className = '';
  el.innerHTML = d.tracts === null ? `<span class="muted">${esc(d.detail || 'not read here')}</span>` : d.tracts.length
    ? d.tracts.map(t => `${esc(tractText(t))}: ${fmt(t.plan_ft)} ft${t.perforated_plan_ft ? ` <span class="muted">(${fmt(t.perforated_plan_ft)} perforated)</span>` : ''}`).join('<br>') + `<div class="muted small">${esc(d.basis)}. ${esc(d.is_not)}.</div>`
    : `<span class="muted">${d.class === 'C' ? esc(d.basis) : 'none: no plan length of the path crosses a tract held here'}</span>`;
}
function tractCell(w) {
  const s = w.surface, t = s && s.x !== undefined && s.x !== null ? tractAt(s.x, s.y) : null;
  return t ? `${esc(tractText(t))} <span class="muted">(the surface location on the Commission's survey drawing; survey names are not kept)</span>` : '<span class="muted">not on a tract held here</span>';
}
function inspector() {
  const el = $('#inspector');
  if (state.selected === null) { el.innerHTML = propertyCard(); return; }
  const w = state.sc.wells[state.selected], d = w.derived || {}, dep = w.depths || {}, dt = w.dates || {}, rel = w.relation || {};
  const cls = state.sc.legend.find(c => c.class === w.class) || {};
  const p = w.production, c = w.completion || {}, f = c.frac || {};
  let h = `<h2>${esc(w.api)}</h2><div class="sub"><span class="badge ${w.class}">${w.class} · ${esc(w.class_name)}</span> ${esc(w.status)}</div>`;
  h += `<div class="note">${esc(cls.what || '')}. ${esc(w.construction)}.</div>`;
  if (w.survey) h += `<div class="note"><b>Survey ${w.survey.id}</b>: ${w.survey.stations} stations, accepted ${esc(new Date(w.survey.accepted_at * 1000).toISOString().slice(0, 10))} by a workspace administrator (user ${esc(w.survey.accepted_by)}), uploaded by user ${esc(w.survey.uploaded_by)}. ${esc(w.survey.source_note || '')}</div>`;
  else if (w.class !== 'A') h += `<div class="note"><a href="#" id="btnSurvey">Upload this well's directional survey</a> to have it reviewed and drawn as surveyed.</div>`;
  h += '<h4>Identification</h4>' + dl([['API', esc(w.api)], ['Well id', `<code>${esc(w.uid)}</code>`], ['Play', esc(w.play || '—')],
    ['Operator (P-5)', opCell(w)], ['Operators of record by month', opHistCell(w)], ['Lease', leaseCell(w)], ['Field number', fieldCell(w)], ['Surface tract', tractCell(w)],
    ['This well\'s report', ['html', 'md', 'pdf'].map(k => `<a href="${API}/report/well?pid=${encodeURIComponent(PID)}&api=${encodeURIComponent(w.api)}${RADIUS ? '&radius_mi=' + RADIUS : ''}&fmt=${k}" target="_blank" rel="noopener" data-wrep="${k}">${{ html: 'page', md: 'Markdown', pdf: 'PDF' }[k]}</a>`).join(' · ')]]);
  h += '<h4>Geometry</h4>' + dl([
    w.surface && ['Surface location', `${w.surface.lat.toFixed(6)}, ${w.surface.lon.toFixed(6)}`],
    w.bottom && ['Bottom-hole spot', `${w.bottom.lat.toFixed(6)}, ${w.bottom.lon.toFixed(6)}`],
    ['Total depth (Full Wellbore file)', fmt(dep.total_depth_ft, 0, 'ft')],
    w.horizontal && ['Landing TVD (drawn)', fmt(d.landing_tvd_ft, 0, 'ft')],
    w.horizontal && ['Kickoff (estimated)', fmt(d.kickoff_tvd_ft, 0, 'ft TVD')],
    w.horizontal && ['Build (estimated)', fmt(d.build_dls_deg_per_100ft, 1, '°/100 ft')],
    w.horizontal && ['Azimuth (true)', fmt(d.azimuth_true_deg, 1, '°')],
    ['Displacement, surface to bottom', fmt(dep.displacement_ft, 0, 'ft')],
    ['Perforated, measured depth', dep.perf_top_md_ft ? `${fmt(dep.perf_top_md_ft)}–${fmt(dep.perf_bottom_md_ft)} ft` : 'not on file'],
    ['Lateral (gross perforated)', fmt(dep.lateral_ft, 0, 'ft')],
    ['Depth reference', esc(((w.depth_reference || {}).point || '—') + ' at ' + fmt((w.depth_reference || {}).elevation_ft, 0, 'ft'))],
    ['Directional survey', w.survey_on_file.directional_survey ? 'on file at the Commission, not held here' : 'none on file'],
  ]);
  if (w.landing) h += `<div class="note">Landing: <b>${esc(w.landing.unit || 'not read')}</b>${w.landing.below_top_ft !== undefined ? ', ' + fmt(w.landing.below_top_ft) + ' ft below its interpolated top' : ''}. ${esc(w.landing.basis || w.landing.why || '')}${w.landing.near_boundary ? ' <b>' + esc(w.landing.near_boundary.why) + '.</b>' : ''}</div>`;
  if ((w.checks || []).length) h += '<h4>Checks against the records</h4><ul>' + w.checks.map(c => `<li>${esc(c.what)}: ` + Object.entries(c).filter(([k]) => k !== 'what').map(([k, v]) => `${esc(k.replace(/_/g, ' '))} ${typeof v === 'number' ? fmt(v, 1) : esc(v)}`).join(', ') + '</li>').join('') + '</ul>';
  h += '<h4>Drilling and completion</h4>' + dl([['Permit issued', esc(dt.permit_issued || '—')], ['Spud', esc(dt.spud || '—')],
    ['Drilling completed', esc(dt.drilling_completed || '—')], ['Completed', esc(dt.completed || '—')],
    ['Filing received', esc(dt.filing_received || '—')], ['First production', esc(dt.first_production || '—')],
    f.base_water_gal && ['Completion water (base)', `${fmt(f.base_water_gal)} gal · ${fmt(f.base_water_gal / 42)} bbl`],
    f.base_water_gal && dep.lateral_ft && ['Water per lateral foot', fmt(f.base_water_gal / dep.lateral_ft, 0, 'gal/ft')],
    f.proppant_lb && ['Proppant', `${fmt(f.proppant_lb)} lb (${esc(f.proppant_basis || '')})`],
    f.start && ['Frac job', `${esc(f.start)} to ${esc(f.end || '?')}`], f.tvd_ft && ['TVD on the disclosure', fmt(f.tvd_ft, 0, 'ft')]]);
  h += productionHtml(w);
  const tops = (w.formations || {}).tops || [];
  if (tops.length) h += '<h4>Formation tops filed</h4>' + dl(tops.map(t => [t.unit, t.depth_ft ? `${fmt(t.depth_ft)} ft${t.subsea_ft !== null ? ' (' + fmt(t.subsea_ft) + ' subsea)' : ''}` : 'no depth'])) + `<div class="note">${esc(w.formations.basis)}${w.formations.names_not_read ? '; ' + w.formations.names_not_read + ' name(s) not read' : ''}.</div>`;
  h += protHtml(w);
  h += '<h4>The property</h4>' + dl([['Surface location on it', rel.surface_on_property === undefined ? '—' : rel.surface_on_property ? 'yes' : 'no'],
    ['Path under it (plan)', fmt(rel.path_under_property_plan_ft, 0, 'ft')],
    ['Path by tract (plan)', '<span id="tractFoot" class="muted">reading the survey drawing…</span>'], ['Perforated under it', fmt(rel.perforated_under_property_ft, 0, 'ft')],
    ['In the county research', rel.in_dossier ? 'yes' : 'no'],
    rel.rrc_line && ['Commission drawing under it', fmt(rel.rrc_line.under_property_plan_ft, 0, 'ft')],
    rel.rrc_line && ['Drawing vs store ends', `${fmt(rel.rrc_line.start_vs_surface_ft, 1)} / ${fmt(rel.rrc_line.end_vs_bottom_ft, 1)} ft`]]);
  if (rel.p16_tracts) h += '<div class="note">P-16 acreage designation tracts: ' + rel.p16_tracts.map(t => `${esc(t.tract)} ${fmt(t.allocated_acres, 2)} of ${fmt(t.beginning_acres, 2)} ac`).join('; ') + '.</div>';
  h += `<div class="note">${esc(rel.basis || '')}</div>`;
  if ((w.assumptions || []).length || (w.limitations || []).length) h += '<h4>Assumptions and limitations</h4><ul>' + [...w.assumptions, ...w.limitations].map(a => `<li>${esc(a)}</li>`).join('') + '</ul>';
  h += '<h4>Segments</h4><ul>' + (w.segments || []).map(s => `<li>MD ${fmt(s.from_md)}–${fmt(s.to_md)} ft: ${esc(s.basis)}${s.estimated ? ' <span class="muted">(estimated)</span>' : ''}</li>`).join('') + '</ul>';
  h += '<h4>Documents</h4><ul>' + (w.documents || []).map(d => `<li><a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.label)}</a> <span class="muted">${esc(d.how || '')}</span></li>`).join('') + '</ul>';
  h += `<p><button id="btnSecLat">Section along this lateral</button> <button id="btnClear">Clear selection</button></p>`;
  el.innerHTML = h;
  loadProduction(w); loadFootage(w);
  const bs = $('#btnSurvey'); if (bs) bs.onclick = e => { e.preventDefault(); state.surveyApi = w.api; showView('surveys'); };
  $('#btnClear').onclick = () => select(null);
  $('#btnSecLat').onclick = () => setSection('lat');
}
const FIRST = { 1: 'about 30 days', 3: 'about 90 days', 6: 'about 180 days', 12: 'about 365 days' };
function productionHtml(w) {
  const p = w.production, mo = mon(w), dep = w.depths || {};
  if (!p && !mo.held) return '';
  let h = '<h4>Production</h4>';
  if (!mo.held) {
    if (!p) return h + '<div class="note">No production on file.</div>';
    return h + `<div class="note">${esc(p.note)}${p.shared ? ' — <b>shared</b>' : ''}. ${esc(p.source)}. ${esc((p.monthly || {}).why || '')}.</div>` + dl([
      ['Basis', esc(p.basis)], ['Months on file', fmt(p.months)], ['First month', esc(p.first_month || '—')], ['Last month', esc(p.last_month || '—')],
      ['Cumulative oil', vol((p.cumulative || {}).oil_bbl, 'bbl')], ['Cumulative gas', vol((p.cumulative || {}).gas_mcf, 'mcf')]]);
  }
  const mm = mo.metrics || {}, c = mm.cumulative || {}, fm = mm.first_months || {}, per = mm.per_1000_ft, L0 = (mo.leases || [])[0] || {};
  const basisSaid = mo.basis === 'well' ? "this well's own production, as reported" : `the lease's production, shared by its ${L0.bores_on_it} bores and never split here`;
  h += `<div class="note"><b>${esc(basisSaid)}</b>. Months from the Commission's production dump (extracted ${esc((mo.dump || {}).extract_date || '?')}, to ${esc(mo.newest_month || '?')}). A month with no filed report is unknown, not nought.</div>`;
  const wc = mm.water_cut_from_test;
  h += dl([
    ['Lease', (mo.leases || []).map(L => `<code>${esc(L.lease)}</code> ${esc(L.kind)}, ${L.bores_on_it} bore${L.bores_on_it === 1 ? '' : 's'}`).join('<br>') || '—'],
    ['P-5 operator', (mo.operators_now || []).length ? mo.operators_now.map(esc).join(', ') + ' <span class="muted">the lease\'s now; no names</span>' : 'none on file'],
    mm.state === 'reported' && ['Months', `${esc(mm.first_month)} to ${esc(mm.last_month)}, ${mm.producing_months} with production`],
    mm.state !== 'reported' && ['Months', esc(mm.note || 'none on file')],
    mm.state === 'reported' && ['To date', `${fmt(c.liquids_bbl)} bbl oil and condensate · ${fmt(c.gas_all_mcf)} mcf gas`],
    mm.state === 'reported' && ['First 3, 6, 12 months', mm.first_months_note ? 'not this lease\'s first months (below)' : [3, 6, 12].map(n => fm[n] ? fmt(fm[n].liquids_bbl) : 'not yet').join(' · ') + ' bbl <span class="muted">about 90, 180 and 365 days; the first month may be partial</span>'],
    mm.peak && ['Best early month', `${fmt(mm.peak.liquids_bbl)} bbl (${esc(mm.peak.month)}), about ${fmt(mm.peak.liquids_bpd)} bbl a day over the month`],
    mm.state === 'reported' && ['Gas-oil ratio', mm.gor_scf_per_bbl === null || mm.gor_scf_per_bbl === undefined ? 'no oil on file' : `${fmt(mm.gor_scf_per_bbl)} scf/bbl to date · ${fmt(mm.gor_last_12_scf_per_bbl)} the last 12 months`],
    ['Water cut', wc && wc.value !== null && wc.value !== undefined ? `${fmt(wc.value * 100)}% on the ${esc(wc.form)} test of ${esc(wc.date)} <span class="muted">a test, not a volume</span>` : 'no test on file; production reports carry no water'],
    mm.shut_in && (mm.shut_in.months_shut_in || mm.shut_in.months_without_a_report || mm.shut_in.nought_since) && ['Shut in', `${mm.shut_in.months_shut_in} month${mm.shut_in.months_shut_in === 1 ? '' : 's'} reported at nought${mm.shut_in.months_without_a_report ? '; ' + mm.shut_in.months_without_a_report + ' with no report' : ''}${mm.shut_in.nought_since ? '; nought since ' + esc(mm.shut_in.nought_since) : ''}`],
    per && ['A 1,000 completed ft', `${fmt(per.first_12_liquids_bbl)} bbl first 12 months · ${fmt(per.cumulative_liquids_bbl)} bbl to date <span class="muted">${esc(per.length_basis)}, ${fmt(per.length_ft)} ft</span>`],
  ]);
  if (mo.own_months_start_late) h += `<div class="note">${esc(mo.own_months_start_late.said_as)}.</div>`;
  if ((mo.also_on || []).length) h += `<div class="note">Also on ${mo.also_on.map(L => `lease <code>${esc(L.lease)}</code> (${L.bores_on_it} bores, ${fmt(L.liquids_bbl)} bbl)`).join(', ')}: that lease's months are its own and are not added here.</div>`;
  if (mo.decline) h += `<div class="note"><b>Fitted decline (modelled, ${esc(mo.decline.quality || '')} fit)</b>, modified hyperbolic over ${mo.decline.months_fitted} months: first-year decline ${fmt(mo.decline.first_year_decline * 100)}%, b ${fmt(mo.decline.b, 2)}, R² ${fmt(mo.decline.r2_log, 2)} on the logarithm; modelled recovery ${fmt(mo.decline.modelled_recovery_bbl)} bbl, a research estimate and not reserves.</div>`;
  if (mo.allocated) {
    const r = mo.allocated.range || {}, rg = k => r[k] ? `${fmt(r[k][0])}–${fmt(r[k][1])}` : 'not on file';
    h += `<div class="note"><b>Allocated (modelled)</b>: the lease's months given out among the ${mo.allocated.bores_sharing} bores that report on it${mo.allocated.bores_on_lease !== mo.allocated.bores_sharing ? ` (the completion table lists ${mo.allocated.bores_on_lease})` : ''} by three rules (well test, equal shares, completed length). First 12 months ${rg('first_12_liquids_bbl')} bbl; a 1,000 ft ${rg('first_12_per_1000_ft')} bbl; to date ${rg('cumulative_liquids_bbl')} bbl. The spread is the allocation's uncertainty; none of it is a reported figure.</div>`;
  }
  h += `<div class="chartbar"><label><input type="checkbox" id="pcLog" checked> log</label> <label><input type="checkbox" id="pcCum"> cumulative</label> <label><input type="checkbox" id="pcFit" ${mo.decline ? 'checked' : ''}> fitted curves</label> <label><input type="checkbox" id="pcAlloc" ${mo.allocated ? 'checked' : 'disabled'}> allocated</label> <button id="pcBoot" ${mo.decline ? '' : 'disabled'}>Spread of the fit</button></div>`;
  h += '<canvas id="prodChart" class="chart" role="img" aria-label="Monthly production"></canvas><div id="prodKey"></div><div id="prodHover" class="muted small">&nbsp;</div><div id="prodFit"></div>';
  return h;
}
const FIT_COLORS = { exponential: '#7fa7ff', harmonic: '#b48cff', hyperbolic: '#ff7a7a', modified_hyperbolic: '#f2d23d' };
const daysIn = ym => { const t = String(ym).replace('-', ''); return new Date(+t.slice(0, 4), +t.slice(4, 6), 0).getDate(); };
async function loadProduction(w) {
  const cv = $('#prodChart'); if (!cv) return;
  let d = state.prodCache[w.api8];
  if (!d) {
    try { d = await (await fetch(`${API}/production?pid=${encodeURIComponent(PID)}&api=${encodeURIComponent(w.api)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`)).json(); } catch (e) { d = null; }
    state.prodCache[w.api8] = d;
  }
  if (state.selected === null || state.sc.wells[state.selected] !== w || !$('#prodChart')) return;
  if (!d || d.state !== 'reported') { $('#prodChart').replaceWith(Object.assign(document.createElement('p'), { className: 'muted', textContent: 'No months to draw: ' + ((d || {}).why || ((d || {}).metrics || {}).note || 'none on file') + '.' })); return; }
  const draw = () => {
    const log = $('#pcLog').checked, cum = $('#pcCum').checked, fit = $('#pcFit').checked && !cum, al = $('#pcAlloc').checked;
    const seriesOf = (rows, f) => { let t = 0; return rows.map(r => { const v = f(r); return [mIndex(r[0]), cum ? (t += v) : v]; }); };
    const lines = [];
    const lname = d.series.basis === 'well' ? '' : " (the lease's)";
    lines.push({ name: 'oil + condensate, bbl' + lname, color: '#f2b33d', pts: seriesOf(d.series.months, r => r[1] + r[3]) });
    lines.push({ name: 'gas, mcf' + lname, color: '#36b3a6', pts: seriesOf(d.series.months, r => r[2] + r[4]), width: 1.2 });
    if (al && d.allocated) {
      const ms = d.allocated.methods, mid = ms.test.months, idx = {};
      for (const k of Object.keys(ms)) ms[k].months.forEach(r => { (idx[r[0]] = idx[r[0]] || []).push(r[1] + r[3]); });
      let tl = 0, th = 0; const lo = [], hi = [];
      Object.keys(idx).map(Number).sort((a, b) => a - b).forEach(ym => { const v = idx[ym]; const a = Math.min(...v), b = Math.max(...v); tl += a; th += b; lo.push([mIndex(ym), cum ? tl : a]); hi.push([mIndex(ym), cum ? th : b]); });
      lines.push({ color: '#ffb648', pts: lo, band: hi });
      lines.push({ name: 'this well, allocated by well test (modelled)', color: '#ffd27a', dash: true, pts: seriesOf(mid, r => r[1] + r[3]) });
    }
    if (fit && d.curves) for (const [k, pts] of Object.entries(d.curves)) if (pts.length) lines.push({ name: k.replace('_', ' ') + ' (modelled)', color: FIT_COLORS[k], dash: true, width: 1.2, pts: pts.map(p => [mIndex(p[0]), p[1] * daysIn(p[0])]) });
    const ev = (d.events || []).filter(e => ['completed', 'frac_job', 'first_production'].includes(e.kind)).map(e => [mIndex((e.month || e.date).slice(0, 7)), { completed: 'completed', frac_job: 'frac', first_production: 'first' }[e.kind]]);
    drawChart($('#prodChart'), lines, { log, events: ev, empty: 'no months to draw' });
    $('#prodKey').innerHTML = chartLegend(lines);
  };
  ['#pcLog', '#pcCum', '#pcFit', '#pcAlloc'].forEach(s => { const e = $(s); if (e) e.onchange = draw; });
  chartHover($('#prodChart'), $('#prodHover'));
  draw();
  const f = d.fit || {};
  if (f.state === 'fitted') {
    const rows = Object.entries(f.models).filter(([, m]) => m.state === 'fitted');
    $('#prodFit').innerHTML = `<div class="note"><b>Decline curves fitted</b> to ${f.months_fitted} months from ${esc(f.start_month)} (oil and condensate, a month's volume over its days). Best by AIC: <b>${esc((f.best_by_aic || '').replace('_', ' '))}</b>. ${esc(f.note)}. Assumptions: terminal decline ${fmt(f.assumptions.terminal_decline_a_year * 100)}% a year, stop at ${fmt(f.assumptions.stops_at_bpd)} bbl a day or ${f.assumptions.horizon_years_from_first_production} years. ${esc(f.is_not)}.</div>` + table(rows, [
      ['Model', r => esc(r[0].replace('_', ' '))], ['qi bbl/d', r => r[1].qi_bpd], ['Di a year', r => r[1].di_nominal_a_year], ['b', r => r[1].b],
      ['First-year decline', r => fmt(r[1].first_year_decline * 100) + '%'], ['R² (log)', r => r[1].r2_log], ['Typical miss', r => esc(r[1].typical_miss)],
      ['AIC', r => r[1].aic], ['Fit', r => esc(r[1].quality || '')], ['Modelled recovery bbl', r => r[1].forecast.modelled_recovery_bbl]]);
  } else if (f.reason) $('#prodFit').innerHTML = `<div class="note">No decline curve: ${esc(f.reason)}.</div>`;
  const bb = $('#pcBoot');
  if (bb) bb.onclick = async () => {
    bb.disabled = true; bb.textContent = 'Resampling…';
    try {
      const r = await (await fetch(`${API}/production?pid=${encodeURIComponent(PID)}&api=${encodeURIComponent(w.api)}&bootstrap=true${RADIUS ? '&radius_mi=' + RADIUS : ''}`)).json();
      const b = r.bootstrap; bb.textContent = b ? `P90 ${fmt(b.p90_bbl)} · P50 ${fmt(b.p50_bbl)} · P10 ${fmt(b.p10_bbl)} bbl` : 'No spread: too few months';
      if (b) $('#prodFit').insertAdjacentHTML('beforeend', `<div class="note">${esc(b.said_as)} (${b.draws} draws of the ${esc(b.model.replace('_', ' '))}).</div>`);
    } catch (e) { bb.textContent = 'The spread could not be read'; }
  };
}
function propertyCard() {
  const sc = state.sc, p = sc.property || {}, ac = p.acreage || {}, c = sc.counts;
  let h = `<h2 style="font-family:var(--font)">${esc((p.dossier || {}).title || 'Subsurface scene')}</h2>`;
  h += '<h4>The land</h4>' + dl([...(sc.boundaries || []).map(b => [`${b.kind} polygon`, fmt(b.acres, 1, 'ac')]),
    ac.roll_acres_total !== null && ac.roll_acres_total !== undefined && ['Appraisal roll', fmt(ac.roll_acres_total, 2, 'ac') + ` (${ac.roll_accounts} accounts)`],
    (ac.drawn_acres_distinct || []).length && ['Parcel layer drawing', ac.drawn_acres_distinct.map(v => fmt(v, 1)).join(', ') + ' ac'],
    ac.drawn_minus_roll && ['Drawing minus roll', fmt(ac.drawn_minus_roll, 1, 'ac')]]);
  h += '<h4>The wells</h4>' + dl([['Well bores in the scene', fmt(c.wells)], ['Horizontal', fmt(c.horizontal)], ['Paths under the property', fmt(c.under_property)],
    ['Surface locations on it', fmt(c.surface_on_property)], ...Object.entries(c.by_class).sort().map(([k, v]) => [`Class ${k}`, fmt(v)])]);
  h += `<div class="note">${esc(sc.store.store)}, production to ${esc(sc.store.production_latest_month)}; the scene built ${esc(sc.built)}.</div>`;
  const rs = (p.dossier || {}).research;
  if (rs) {
    const p16 = sc.wells.filter(w => (w.relation || {}).p16_tracts).length;
    h += '<h4>Land, minerals and title research</h4>' + dl([['Collections searched', fmt(rs.collections_searched)], ['Findings', fmt(rs.findings)],
      ['Documents checked', fmt(rs.documents_checked)], ['Wells with P-16 acreage tracts', fmt(p16)]]) +
      `<div class="note">${esc(rs.said_as)}</div><p><a class="btnlink" href="${esc(rs.workspace)}">Open the property workspace (minerals, ownership, title)</a></p>`;
  }
  h += '<h4>Limitations</h4><ul>' + (sc.limitations || []).map(l => `<li>${esc(l)}</li>`).join('') + '</ul>';
  return h;
}

// --------------------------------------------------------------------------------------------- legend ---
function legend() {
  const el = $('#legend'), m = state.colorBy, sc = state.sc;
  const shown = sc.wells.filter(w => visibleByFilter(w) && timeState(w) !== null);
  const xo = $('#fExtremeOut'); if (xo) xo.textContent = extremeSaid();
  if (m === 'class') {
    const cnt = {}; shown.forEach(w => cnt[w.class] = (cnt[w.class] || 0) + 1);
    el.innerHTML = sc.legend.map(c => `<span class="k"><i style="background:#${CLASS_COLOR[c.class].toString(16).padStart(6, '0')}"></i>${c.class} ${esc(c.name)} (${cnt[c.class] || 0})</span>`).join('') + '<span class="k"><i style="background:#ff4d5e"></i>perforated interval</span>';
  } else if (m === 'period') {
    const cnt = {}; shown.forEach(w => { const k = catKey(w, m); cnt[k] = (cnt[k] || 0) + 1; });
    el.innerHTML = state.tlFrom ? PERIOD_KEYS.map((k, i) => `<span class="k"><i style="background:${CAT[i % CAT.length]}"></i>${esc(k)} (${cnt[k] || 0})</span>`).join('') + `<span class="k muted" title="${esc(periodSaid())}">${esc(state.tlFrom)} to ${esc(state.time || (state.dateRange || ['', 'the latest'])[1])}, by ${state.timeAvail ? 'arrival' : 'event date'}</span>` : '<span class="k muted">Set a month to compare from, beside the timeline.</span>';
  } else if (m === 'status' || m === 'landing' || m === 'operator') {
    const cnt = {}; shown.forEach(w => { const k = catKey(w, m); cnt[k] = (cnt[k] || 0) + 1; });
    el.innerHTML = (state.catKeys || []).slice(0, 14).map((k, i) => `<span class="k"><i style="background:${CAT[i % CAT.length]}"></i>${esc(k)} (${cnt[k] || 0})</span>`).join('') + (m === 'landing' ? '<span class="k muted">landing read against filed tops: an inference</span>' : '') + (m === 'operator' ? '<span class="k muted">the number the lease reports under now (P-5); names are not shown</span>' : '');
  } else {
    const vals = sc.wells.map(w => metric(w, m)).filter(v => v !== null && v !== undefined).sort((a, b) => a - b);
    const miss = sc.wells.length - vals.length;
    const [unit, what] = RAMP_MODES[m] || ['', ''];
    const g = state.compareIn || 'scene', gs = state.groupSizes || {};
    const within = g === 'scene' ? `percentile among ${vals.length} wells` : `percentile within each ${{ landing: 'landing unit', vintage: 'completion year', lateral: 'lateral band' }[g]}: ${Object.keys(gs).length} groups of ${Object.values(gs).join(', ')}`;
    const xs = state.filters.extreme ? `<span class="k">${esc(extremeSaid())}</span>` : '';
    el.innerHTML = xs + (vals.length ? `<span class="k">${fmt(vals[0])} ${unit}</span><span class="ramp" style="background:linear-gradient(90deg,${RAMP.join(',')})"></span><span class="k">${fmt(vals[vals.length - 1])} ${unit}</span><span class="k">${esc(within)}</span><span class="k"><i style="background:#56606c"></i>no value (${miss})</span><span class="k muted">${esc(what)}</span>` : `<span class="k">no well has this value</span><span class="k muted">${esc(what)}</span>`);
  }
  if (state.inventory && state.inventory.corridors.length) {
    el.innerHTML += `<span class="k"><i style="background:repeating-linear-gradient(90deg,${INV_COLOR} 0 5px,transparent 5px 8px)"></i>hypothetical corridor, ${esc(state.inventory.inputs.unit)} (${state.inventory.corridors.length}; research only, not a drilling design)</span>`;
  }
  if (state.basinOn && state.basin) {
    const b = state.basin;
    el.innerHTML += `<span class="k muted">Basin, ${b.read.length} count${b.read.length === 1 ? 'y' : 'ies'} (${esc(b.read.map(t => t.name).join(', '))}):</span>` + KINDS_SHOWN.map(i => `<span class="k"><i style="background:${COUNTY_COLORS[i]}"></i>${esc(['horizontal', 'other', 'plugged', 'permitted'][i])}</span>`).join('') +
      `<span class="k muted">${esc(b.said)}${ovYear() !== null ? `; on record by ${ovYear()}, by completion or permit year; colours are each bore's kind today` : ''}</span>`;
  }
  if (state.countyOn && state.county) {
    const d = state.county;
    const y = ovYear(), c = d.columns, yr = c.year || [];
    let cnt = d.kinds, note = d.said_as;
    if (y !== null) {
      cnt = Object.fromEntries(d.kind_names.map(k => [k, 0])); let und = 0;
      for (let i = 0; i < c.api8.length; i++) { if (!yr[i]) und++; else if (yr[i] <= y) cnt[d.kind_names[c.kind[i]]]++; }
      note = `${d.said_as}; on record by ${y}, by completion or permit year; colours are each bore's kind today; ${und} without a year drawn only with every record`;
    }
    el.innerHTML += `<span class="k muted">County overview, ${esc(d.county)}:</span>` + d.kind_names.map((k, i) => `<span class="k"><i style="background:${COUNTY_COLORS[i]}"></i>${esc(k)} (${fmt(cnt[k])})</span>`).join('') +
      `<span class="k muted">${esc(note)}</span>`;
  }
}

// --------------------------------------------------------------------------------------------- timeline ---
function dateRange() {
  const ds = state.sc.wells.flatMap(w => (w.events || []).map(e => e.date)).filter(Boolean).sort();
  return ds.length ? [ds[0], ds[ds.length - 1]] : null;
}
function tlToDate(v) {
  const r = state.dateRange; if (!r || +v >= 1000) return null;
  const a = Date.parse(r[0]), b = Date.parse(r[1]);
  return new Date(a + (b - a) * v / 1000).toISOString().slice(0, 10);
}
function setTime(v) {
  $('#tl').value = v; state.time = tlToDate(v);
  $('#tlDate').textContent = state.time ? state.time : 'all records';
  buildWells(); applyOverviewTime();
}
function monthEnd(ym) { const [y, m] = ym.split('-').map(Number); return new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10); }
function setTimeDate(iso) {   // the timeline at a date; the slider set as near as its thousand steps allow
  const r = state.dateRange; if (!r || !iso || !isFinite(Date.parse(iso))) return;
  if (iso >= r[1]) { setTime(1000); return; }
  const t = iso < r[0] ? r[0] : iso, a = Date.parse(r[0]), b = Date.parse(r[1]);
  $('#tl').value = Math.max(0, Math.min(999, Math.round((Date.parse(t) - a) / (b - a) * 1000)));
  state.time = t; $('#tlDate').textContent = t; buildWells(); applyOverviewTime();
}
function stepYear(d) {      // a year back or forward from the timeline's date (the latest record's when it shows all)
  const r = state.dateRange; if (!r) return;
  const cur = state.time || r[1], md = cur.slice(5) === '02-29' ? '02-28' : cur.slice(5);
  setTimeDate(`${String(+cur.slice(0, 4) + d).padStart(4, '0')}-${md}`);
}
const PERIOD_KEYS = ['permitted in the period', 'drilled in the period', 'plugged in the period', 'operator changed in the period', 'on record before it'];
function periodKey(w) {     // what a well's records say happened between the month compared from and the timeline's date
  if (!state.tlFrom) return null;
  const from = state.tlFrom, to = state.time || '9999-12-31', inP = d => !!d && d >= from && d <= to;
  if (inP(eventDate(w, ['plugged']))) return PERIOD_KEYS[2];
  if (inP(eventDate(w, ['spud', 'drilling_completed', 'completed', 'first_production', 'frac_job']))) return PERIOD_KEYS[1];
  if (inP(eventDate(w, ['permit_issued']))) return PERIOD_KEYS[0];
  if ((w.events || []).some(e => e.kind === 'operator_change' && inP(e.date))) return PERIOD_KEYS[3];
  return PERIOD_KEYS[4];
}
function periodSaid() {
  const to = state.time || (state.dateRange || ['', 'the latest record'])[1];
  return `from ${state.tlFrom} to ${to}, by ${state.timeAvail ? 'the date each record reached the Commission' : 'the date each event occurred'}; a well counts once, by its latest kind of event in the period`;
}
function setPeriod(ym) {
  state.tlFrom = ym ? ym + '-01' : null; $('#tlFrom').value = ym || '';
  if (state.tlFrom && state.colorBy !== 'period') { state.prevColor = state.colorBy; state.colorBy = 'period'; $('#colorBy').value = 'period'; }
  if (!state.tlFrom && state.colorBy === 'period') { state.colorBy = state.prevColor || 'class'; $('#colorBy').value = state.colorBy; }
  buildWells(); writeHash();
}
let lastTick = 0;
function playStep(now) {
  if (!state.playing) return;
  if (now - lastTick > 60 / (+$('#speed').value)) {
    lastTick = now; let v = +$('#tl').value + 2; if (v > 1000) { v = 1000; state.playing = false; $('#play').textContent = '▶'; }
    setTime(v);
  }
}

// --------------------------------------------------------------------------------------------- the hash ---
function viewState() {    // what a saved view, the address and a story's step keep: views only, never a record
  return { c: camera.position.toArray().map(v => Math.round(v)), t: controls.target.toArray().map(v => Math.round(v)), ve: state.ve,
    cb: state.colorBy, sel: state.selected !== null ? state.sc.wells[state.selected].api8 : null, o: camera === ortho ? 1 : 0,
    L: Object.entries(state.layers).filter(([, v]) => v).map(([k]) => k), tl: +$('#tl').value,
    lo: state.order && state.order.join() !== ORDER0.join() ? state.order : undefined,
    f: Object.keys(state.formOn).filter(k => state.formOn[k]), dw: dwOn() ? [state.dwin.from, state.dwin.to] : undefined,
    tf: state.tlFrom || undefined, xs: secView(), x: state.filters.extreme || undefined };
}
function writeHash() {
  history.replaceState(null, '', '#v=' + encodeURIComponent(btoa(JSON.stringify(viewState()))));
}
function readHash() {
  const m = location.hash.match(/#v=(.+)$/); if (!m) return null;
  try { return JSON.parse(atob(decodeURIComponent(m[1]))); } catch (e) { return null; }
}

// ---------------------------------------------------------------------------------------------- charts ---
// A small canvas chart: months or month numbers along x, volumes up y, linear or logarithmic. Every line says what it
// is in the legend; a modelled line is dashed. Hover reads the nearest month.
function mIndex(ym) { const t = String(ym).replace('-', ''); return (+t.slice(0, 4)) * 12 + (+t.slice(4, 6)) - 1; }
function mLabel(i) { return `${Math.floor(i / 12)}-${String(i % 12 + 1).padStart(2, '0')}`; }
function niceMax(v) { if (!(v > 0)) return 1; const e = Math.pow(10, Math.floor(Math.log10(v))), f = v / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * e; }
function tokens() { const c = getComputedStyle(document.body); const g = n => (c.getPropertyValue(n) || '').trim(); return { ink: g('--ink') || '#d6dee8', muted: g('--muted') || '#8796a8', line: g('--line') || '#243142' }; }
// ---------------------------------------------------------------------------------- operators by number ---
const OPQ = () => `pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`;
async function loadOperatorBores() {
  try {
    const d = await (await fetch(`${API}/operators/bores?${OPQ()}`)).json();
    state.opOf = d.bores || {};
  } catch (e) { state.opOf = {}; }
  const n = {};
  Object.values(state.opOf).forEach(([no, how]) => { if (how === 'now') n[no] = (n[no] || 0) + 1; });
  state.opNos = Object.entries(n).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
  if (state.selected !== null && state.selected !== undefined) inspector();
  const sel = $('#fOperator');
  if (sel) sel.innerHTML = '<option value="">All</option>' + state.opNos.map(([no, c]) => `<option value="${esc(no)}">${esc(no)} (${c})</option>`).join('');
}
function isolateOperator(no) {
  const sel = $('#fOperator');
  if (sel && no && ![...sel.options].some(o => o.value === no)) sel.insertAdjacentHTML('beforeend', `<option value="${esc(no)}">${esc(no)} (none here now)</option>`);
  if (sel) sel.value = no || '';
  state.filters = { ...state.filters, operator: no || '' };
  buildWells();
}
const opS = (s, d = 0) => s && s.n ? `${fmt(s.median, d)} <span class="muted">(mean ${fmt(s.mean, d)}; ${fmt(s.p10, d)} to ${fmt(s.p90, d)}; n ${fmt(s.n)})</span>` : '—';
const opList = (o, f = (k, v) => `${esc(k)} ${fmt(v)}`) => Object.entries(o || {}).map(([k, v]) => f(k, v)).join(', ') || '—';
async function openOperator(no) {
  const el = $('#opProfile'); if (!el) return;
  el.innerHTML = '<p class="muted">Reading…</p>';
  const r = await fetch(`${API}/operators/${encodeURIComponent(no)}?${OPQ()}`);
  const p = await r.json().catch(() => ({}));
  if (!r.ok) { el.innerHTML = `<p class="note">${esc(p.detail || r.statusText)}</p>`; return; }
  const cty = Object.entries(p.counties || {}).sort((a, b) => b[1].bores_active - a[1].bores_active || b[1].entities_now - a[1].entities_now);
  const nm = cc => esc(((p.counties || {})[cc] || {}).name || cc);
  const cs = p.completion || {}, b = p.bores || {}, e = p.entities || {}, c = p.concentration;
  const nl = p.landing_not_read || {};
  const rec = p.recent || {}, tr = rec.transfers || [], co = rec.completions || [], ao = p.as_of || {};
  el.innerHTML = `<div class="opcard" id="opCard" data-no="${esc(p.no)}">
    <h3>Operator <code>${esc(p.no)}</code> <span class="pill ${p.current ? 'ok' : ''}">${p.current ? 'current' : 'historical'}</span></h3>
    <p class="muted">${esc(p.standing)}. RRC's P-5 status code: <b>${esc((p.p5 || {}).status || 'none held')}</b>${(p.p5 || {}).means ? ', ' + esc(p.p5.means) : ''}${(p.p5 || {}).last_filed ? '; last P-5 filed ' + esc(p.p5.last_filed) : ''}. ${esc(p.said_as)} A person can find the name in <a href="${esc(p.lookup)}" target="_blank" rel="noopener">the Commission's organization lookup</a>.</p>
    <div class="row"><button id="opIso">Show only its wells in 3D</button><button id="opFollow">Follow this number</button>
      <label>Compare with <input id="opCmpNo" inputmode="numeric" maxlength="6" placeholder="six digits" list="opNos"></label>
      <datalist id="opNos">${(state.opNos || []).filter(([n]) => n !== p.no).map(([n]) => `<option value="${esc(n)}">`).join('')}</datalist>
      <button id="opCmpGo">Compare</button><span id="opMsg" class="muted"></span></div>
    ${p.in_scene ? `<p>In this scene: <b>${fmt(p.in_scene.now)}</b> bores on its leases and gas wells now and <b>${fmt(p.in_scene.last)}</b> whose lease's last month was under it; ${fmt(p.in_scene.horizontal)} horizontal, ${fmt(p.in_scene.under_property)} under the property.</p>` : ''}
    ${table([
      ['Months filed under it', p.months.first ? `${esc(p.months.first)} to ${esc(p.months.last)} (${fmt(p.months.filed)} lease and gas well months)` : '—'],
      ['Leases and gas wells now', `${fmt(e.now_oil_leases)} oil leases, ${fmt(e.now_gas_wells)} gas wells, in ${fmt(cty.filter(x => x[1].entities_now).length)} counties`],
      ['Ever filed under it', `${fmt(e.ever_filed)}; taken over ${fmt(e.transferred_in)} times, given up ${fmt(e.transferred_out)}`],
      ['Bores', `${fmt(b.active)} active, ${fmt(b.plugged_on_current)} plugged on its current leases, ${fmt(b.historical)} on leases last filed under it; ${fmt(b.horizontal)} horizontal`],
      ['Perforated length, ft', opS(p.lateral_ft)],
      ['FracFocus water a foot, bbl', opS(cs.fluid_bbl_per_ft, 1)], ['Proppant a foot, lb', opS(cs.proppant_lb_per_ft)],
      ['Fluid systems disclosed', `${opList(cs.fluid)}; acid in ${fmt(cs.acid)} of ${fmt(cs.disclosures)} disclosures`],
      ['Water sources, as filed', cs.water_sources ? `${fmt(cs.water_sources.with_table)} of ${fmt(cs.water_sources.jobs)} FracFocus jobs on its bores filed a water-source table${cs.water_sources.shares.length ? ': ' + cs.water_sources.shares.map(([k, v]) => `${esc(k)} ${fmt(v, 1)}%`).join(', ') : ''} <span class="muted">(each table weighed by its job's water; a job with no table is unknown, never fresh; a number may not have completed a bore it operates now)</span>` : 'no FracFocus job with base water on its bores'],
      ['First 12 months\' liquids a 1,000 ft, bbl (horizontals on a lease of their own)', opS(p.first12_liquids_per_1000_ft)],
      ['Plays', opList(p.plays)],
      ['Concentration', c ? `${fmt(c.share * 100, 1)}% of its active bores in ${nm(c.largest_county)} County; ${fmt(c.counties_for_90pct)} counties hold nine in ten` : '—'],
      ['First filed in the last 36 months', (p.expansion || []).map(cc => nm(cc) + ' County').join(', ') || 'no new county']],
      [['', x => `<span class="muted">${esc(x[0])}</span>`], ['', x => x[1]]])}
    <h4>Production filed under it, by year</h4><p class="small"><select id="opStream"><option value="0">liquids, bbl</option><option value="1">gas, mcf</option></select></p>
    <canvas id="opProd" class="chart wide" role="img" aria-label="Production by year"></canvas><div id="opProdHover" class="muted small">&nbsp;</div>
    <p class="muted small">Each month credited to the number that filed it${p.production_before ? `; before ${esc(ao.years_from)}: ${fmt(p.production_before[0])} bbl and ${fmt(p.production_before[1])} mcf` : ''}. Texas reports carry no water.</p>
    <h4>Completions by year on its leases and gas wells</h4><canvas id="opCompl" class="chart wide" role="img" aria-label="Completions by year"></canvas><div id="opComplKey"></div>
    <p class="muted small">The bores' own completion dates; a number may not have drilled a bore it operates now.</p>
    <h4>Landing by filed tops</h4><p>${opList(p.landing_by_tops)}</p><p class="muted small">An inference: the deepest top a bore's own filing gives at or above its FracFocus depth, where the filing gives a deeper top too. Not read: ${fmt(nl.unbracketed || 0)} with no deeper top filed, ${fmt(nl.unread || 0)} whose top's name the crosswalk does not read; outside the Permian none is read.</p>
    <h4>Counties</h4>${table(cty.slice(0, 15), [['County', x => `${nm(x[0])} <span class="muted">${esc(x[0])}</span>`], ['Leases and gas wells now', x => x[1].entities_now], ['Active bores', x => x[1].bores_active], ['First month filed', x => esc(x[1].first || '—')], ['Latest', x => esc(x[1].last || '—')]])}
    <h4>Recent activity</h4><p>${fmt(co.length)} completions on file on its leases and gas wells dated from ${esc(ao.completions_from || '—')}; ${fmt(tr.filter(t => t[2] === 'in').length)} leases or gas wells taken over and ${fmt(tr.filter(t => t[2] === 'out').length)} given up from ${esc(ao.recent_from || '—')} to ${esc(ao.latest_month || '—')}.</p>
    <p class="muted small">${esc(p.is_not || '')}</p>
    <div id="opCmpOut"></div></div>`;
  const years = Object.entries(p.production_by_year || {}).map(([y, v]) => [+y, v]);
  const prod = () => { const k = +$('#opStream').value; const lines = [{ name: k ? 'gas, mcf' : 'liquids, bbl', color: '#f2b33d', pts: years.map(([y, v]) => [y, v[k]]) }]; drawChart($('#opProd'), lines, { months: true, xlabel: 'year', empty: `no month filed under it since ${ao.years_from || ''}` }); chartHover($('#opProd'), $('#opProdHover')); };
  prod(); $('#opStream').onchange = prod;
  const cy = Object.entries(p.completions_by_year || {}).filter(([y]) => +y >= 1990), hy = p.horizontals_by_year || {};
  const cl = [{ name: 'completions', color: '#38c6d9', pts: cy.map(([y, n]) => [+y, n]) }, { name: 'of them horizontal', color: '#f2b33d', pts: cy.map(([y]) => [+y, hy[y] || 0]) }];
  drawChart($('#opCompl'), cl, { months: true, xlabel: 'year (from 1990)', empty: 'no completion date on file' }); $('#opComplKey').innerHTML = chartLegend(cl);
  $('#opIso').onclick = () => { isolateOperator(p.no); showView('viewer'); };
  $('#opFollow').onclick = async () => {
    const rr = await fetch(`${API}/operators/watch`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ operator_no: p.no }) });
    const dd = await rr.json().catch(() => ({}));
    $('#opMsg').textContent = rr.ok ? 'Followed: what the stores list for it is shown above, after each refresh.' : (dd.detail || rr.statusText);
    renderWatch();
  };
  $('#opCmpGo').onclick = () => compareOperators(p.no, ($('#opCmpNo').value || '').trim());
}
async function compareOperators(a, b) {
  const el = $('#opCmpOut');
  const r = await fetch(`${API}/operators/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) { el.innerHTML = `<p class="note">${esc(d.detail || r.statusText)}</p>`; return; }
  const v = (x, u) => x === null || x === undefined ? '—' : typeof x === 'number' ? fmt(x, u === '' && x < 1 && x > 0 ? 3 : u === 'bbl/ft' ? 1 : 0) : esc(x);
  el.innerHTML = `<h4>Compared: <code>${esc(d.a.no)}</code> and <code>${esc(d.b.no)}</code></h4><p class="muted small">${esc(d.said_as)}; the latest full year is ${esc(d.full_year)}.</p>` +
    table(d.rows, [['', x => `<span class="muted">${esc(x.what)}</span>`], [d.a.no, x => v(x.a, x.unit)], [d.b.no, x => v(x.b, x.unit)], ['Unit', x => esc(x.unit)]]) +
    `<canvas id="opCmpChart" class="chart wide" role="img" aria-label="Liquids by year, both numbers"></canvas><div id="opCmpKey"></div>`;
  const L = (p, color) => ({ name: p.no + ', liquids bbl', color, pts: Object.entries(p.production_by_year || {}).map(([y, x]) => [+y, x[0]]) });
  const lines = [L(d.a, '#f2b33d'), L(d.b, '#38c6d9')];
  drawChart($('#opCmpChart'), lines, { months: true, xlabel: 'year', empty: 'no month filed under either since 2005' });
  $('#opCmpKey').innerHTML = chartLegend(lines);
}
async function renderWatch() {
  const el = $('#opWatch'); if (!el) return;
  const r = await fetch(`${API}/operators/watch`);
  if (!r.ok) { el.innerHTML = ''; return; }
  const d = await r.json();
  if (!d.watching.length) { el.innerHTML = '<p class="muted small">No operator number is followed in this workspace. Open a number below to follow it.</p>'; return; }
  const n = (w, k, dir) => w.activity ? (w.activity[k] || []).filter(x => x.new && (!dir || x.direction === dir)).length : '—';
  el.innerHTML = `<h4>Followed numbers</h4><p class="muted small">${esc(d.said_as)}</p>` + table(d.watching, [
    ['Number', w => `<a href="#" data-op="${esc(w.operator_no)}"><code>${esc(w.operator_no)}</code></a>`],
    ['Standing', w => w.profile ? (w.profile.current ? 'current' : 'historical') : 'not in the stores'], ['Since', w => esc(w.since)],
    ['New', w => w.activity ? `<b>${fmt(w.activity.new)}</b> of ${fmt(w.activity.listed)}` : '—'],
    ['Completions', w => n(w, 'completions')], ['Taken over', w => n(w, 'transfers_in')], ['Given up', w => n(w, 'transfers_out')],
    ['Latest month filed', w => esc((w.activity || {}).latest_month_filed || '—')],
    ['', w => `<button data-wseen="${w.id}">Mark seen</button> <button data-wrm="${w.id}">Stop following</button>`]]);
  $$('[data-op]', el).forEach(a => a.onclick = e => { e.preventDefault(); openOperator(a.dataset.op); });
  $$('[data-wseen]', el).forEach(bt => bt.onclick = async () => { await fetch(`${API}/operators/watch/${bt.dataset.wseen}/seen`, { method: 'POST' }); renderWatch(); });
  $$('[data-wrm]', el).forEach(bt => bt.onclick = async () => { await fetch(`${API}/operators/watch/${bt.dataset.wrm}/remove`, { method: 'POST' }); renderWatch(); });
}

function drawChart(cv, lines, o = {}) {
  const dpr = window.devicePixelRatio || 1, Wd = cv.clientWidth || 320, Ht = cv.clientHeight || 190;
  cv.width = Math.round(Wd * dpr); cv.height = Math.round(Ht * dpr);
  const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, Wd, Ht);
  const tk = tokens(); g.font = '10.5px ' + (getComputedStyle(document.body).fontFamily || 'sans-serif');
  const L = 50, R = 8, T = 8, Bm = 30, log = !!o.log;
  const pts = lines.flatMap(l => l.pts.filter(p => p[1] !== null && p[1] !== undefined && Number.isFinite(p[1]) && (!log || p[1] > 0)));
  if (!pts.length) { g.fillStyle = tk.muted; g.fillText(o.empty || 'nothing to draw', L, T + 18); cv.__chart = null; return; }
  let x0 = Math.min(...pts.map(p => p[0])), x1 = Math.max(...pts.map(p => p[0])); if (x1 === x0) x1 = x0 + 1;
  let y0 = 0, y1 = niceMax(Math.max(...pts.map(p => p[1])));
  const yMin = Math.min(...pts.map(p => p[1])), yMax = Math.max(...pts.map(p => p[1]));
  let ticks = null;   // below nought (a cash flow after an outlay): round steps through nought; else as before
  if (!log && yMin < 0) { const st = niceMax((Math.max(yMax, 0) - yMin) / 4); y0 = -Math.ceil(-yMin / st) * st; y1 = Math.max(st, Math.ceil(Math.max(yMax, 0) / st) * st); ticks = []; for (let v = y0; v <= y1 + st / 2; v += st) ticks.push(v); }
  if (log) { y0 = Math.pow(10, Math.floor(Math.log10(Math.min(...pts.map(p => p[1]))))); y1 = Math.pow(10, Math.ceil(Math.log10(Math.max(...pts.map(p => p[1]))))); if (y1 <= y0) y1 = y0 * 10; }
  const X = x => L + (x - x0) / (x1 - x0) * (Wd - L - R);
  const Y = y => log ? T + (1 - (Math.log10(y) - Math.log10(y0)) / (Math.log10(y1) - Math.log10(y0))) * (Ht - T - Bm) : T + (1 - (y - y0) / ((y1 - y0) || 1)) * (Ht - T - Bm);
  g.strokeStyle = tk.line; g.fillStyle = tk.muted; g.lineWidth = 1;
  const yt = log ? (() => { const a = []; for (let v = y0; v <= y1 * 1.0001; v *= 10) a.push(v); return a; })() : ticks || [0, 0.25, 0.5, 0.75, 1].map(f => y0 + f * (y1 - y0));
  const short = v => { const a = Math.abs(v), s = v < 0 ? '−' : ''; return a >= 1e6 ? s + (a / 1e6).toFixed(a % 1e6 ? 1 : 0) + 'M' : a >= 1e3 ? s + (a / 1e3).toFixed(a % 1e3 ? 1 : 0) + 'k' : String(+v.toPrecision(3)); };
  yt.forEach(v => { const y = Y(v); g.beginPath(); g.moveTo(L, y); g.lineTo(Wd - R, y); g.stroke(); g.fillText(short(v), 4, y + 3); });
  const nx = Math.min(6, Math.max(2, Math.floor((Wd - L) / 70)));
  for (let k = 0; k <= nx; k++) { const xv = x0 + (x1 - x0) * k / nx, x = X(xv); g.fillText(o.months ? String(Math.round(xv)) : mLabel(Math.round(xv)), x - 16, Ht - Bm + 14); }
  if (o.xlabel) g.fillText(o.xlabel, L, Ht - 4);
  for (const l of lines) {
    if (l.band) {   // a range drawn as a filled band: pts are [x, lo], band [x, hi]
      g.fillStyle = l.color; g.globalAlpha = 0.18; g.beginPath();
      const lo = l.pts.filter(p => p[1] !== null && (!log || p[1] > 0)), hi = l.band.filter(p => p[1] !== null && (!log || p[1] > 0));
      lo.forEach((p, i) => i ? g.lineTo(X(p[0]), Y(p[1])) : g.moveTo(X(p[0]), Y(p[1]))); hi.slice().reverse().forEach(p => g.lineTo(X(p[0]), Y(p[1])));
      g.closePath(); g.fill(); g.globalAlpha = 1; continue;
    }
    g.strokeStyle = l.color; g.lineWidth = l.width || 1.6; g.setLineDash(l.dash ? [5, 4] : []); g.beginPath();
    let on = false;
    for (const p of l.pts) {
      if (p[1] === null || p[1] === undefined || (log && p[1] <= 0)) { on = false; continue; }
      const x = X(p[0]), y = Y(p[1]); if (on) g.lineTo(x, y); else { g.moveTo(x, y); on = true; }
    }
    g.stroke(); g.setLineDash([]);
  }
  (o.events || []).forEach((e, k) => { const x = X(e[0]); if (x < L || x > Wd - R) return; g.strokeStyle = tk.muted; g.setLineDash([2, 3]); g.beginPath(); g.moveTo(x, T); g.lineTo(x, Ht - Bm); g.stroke(); g.setLineDash([]); g.fillStyle = tk.muted; g.fillText(e[1], x + 3, Ht - Bm - 6 - 11 * (k % 3)); });
  cv.__chart = { X, Y, x0, x1, lines, L, R, months: o.months };
}
function chartLegend(lines) { return '<div class="chartkey">' + lines.filter(l => !l.band && l.name).map(l => `<span><i style="background:${l.color}${l.dash ? ';background:repeating-linear-gradient(90deg,' + l.color + ' 0 5px,transparent 5px 8px)' : ''}"></i>${esc(l.name)}</span>`).join('') + '</div>'; }
function chartHover(cv, out) {
  cv.onmousemove = ev => {
    const c = cv.__chart; if (!c) return; const r = cv.getBoundingClientRect(), px = ev.clientX - r.left;
    const xv = Math.round(c.x0 + (px - c.L) / (r.width - c.L - c.R) * (c.x1 - c.x0));
    const vals = c.lines.filter(l => !l.band && l.name).map(l => { const p = l.pts.find(q => q[0] === xv); return p && p[1] !== null ? `${l.name}: ${fmt(p[1])}` : null; }).filter(Boolean);
    out.textContent = vals.length ? `${c.months ? 'month ' + xv : mLabel(xv)} · ${vals.join(' · ')}` : '';
  };
  cv.onmouseleave = () => { out.textContent = ''; };
}

// --------------------------------------------------------------------------------------------- the views ---
function table(rows, cols) {
  return '<div class="tw"><table><tr>' + cols.map(c => `<th>${esc(c[0])}</th>`).join('') + '</tr>' + rows.map(r => '<tr>' + cols.map(c => { const v = c[1](r); return `<td class="${typeof v === 'number' ? 'n' : ''}">${typeof v === 'number' ? fmt(v) : (v ?? '—')}</td>`; }).join('') + '</tr>').join('') + '</table></div>';
}
async function showView(v) {
  $$('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.view === v));
  const el = $('#tableView'), sc = state.sc;
  if (v === 'viewer') { el.hidden = true; return; }
  el.hidden = false;
  if (v === 'wells') {
    await screenView(el);
  } else if (v === 'formations') {
    const fs = (sc.formations || {}).surfaces || {};
    el.innerHTML = '<h2>Formation surfaces</h2><p class="muted">' + esc((sc.formations || {}).method || '') + '. It is not ' + esc((sc.formations || {}).is_not || '') + '.</p>' + table(Object.entries(fs), [
      ['Unit', r => esc(r[0])], ['System', r => esc(r[1].system || '')], ['Picks used', r => r[1].picks], ['Set aside', r => (r[1].set_aside || []).length],
      ['Leave-one-out mean error ft', r => r[1].cross_validation.mae_ft ? Math.round(r[1].cross_validation.mae_ft) : null],
      ['RMS error ft', r => r[1].cross_validation.rmse_ft ? Math.round(r[1].cross_validation.rmse_ft) : null],
      ['Subsea range ft', r => `${fmt(r[1].subsea_range_ft[0])} to ${fmt(r[1].subsea_range_ft[1])}`], ['Contours every ft', r => (r[1].contours || {}).interval_ft ?? null]]) + `<p class="muted">Picks read: ${fmt(sc.formations.counts.read)}; names not read: ${fmt(sc.formations.counts.unread_names)}; tops without a depth: ${fmt(sc.formations.counts.read_without_depth)}; wells read: ${fmt(sc.formations.counts.wells_read)} in an ${sc.formations.counts.box_mi}-mile box.</p>` + mapsHtml(Object.keys(fs));
    wireMaps();
  } else if (v === 'production') {
    const q = `pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`;
    const sp = sc.production || {};
    const units = [...new Set(sc.wells.map(w => (w.landing || {}).unit).filter(Boolean))].sort();
    el.innerHTML = `<h2>Production</h2><p class="muted">Texas reports oil by lease. A well on a lease of its own reports its own months ("well"); a lease of several bores is the lease's, shown once and never split; an allocation among a lease's bores is a model and is said to be one. ${sp.wells_with_months || 0} wells here have their months held (${esc((sp.extracts || []).join(', '))}), ${sp.wells_fitted || 0} have a fitted decline, and ${sp.wells_allocated || 0} shared-lease horizontals have a modelled allocation.</p>
      <h3>Comparable groups</h3><p class="small">Group the drilled horizontals by <select id="cmpBy"><option value="landing">landing unit</option><option value="vintage">completion year</option><option value="lateral">lateral length</option><option value="operator">operator number</option></select></p><div id="cmpOut" class="muted">Reading…</div>
      <h3>Type curve</h3><p class="small">Landing unit <select id="tcUnit"><option value="">any</option>${units.map(u => `<option>${esc(u)}</option>`).join('')}</select> completed since <input id="tcSince" type="number" min="1990" max="2100" placeholder="year" style="width:6em"> <label><input type="checkbox" id="tcPer" checked> a 1,000 completed ft</label> <label><input type="checkbox" id="tcLog"> log</label></p>
      <canvas id="tcChart" class="chart wide" role="img" aria-label="Type curve"></canvas><div id="tcKey"></div><div id="tcHover" class="muted small">&nbsp;</div><div id="tcNote" class="note"></div>
      <h3>Operators</h3><div id="opWatch" class="opwatch"></div><div id="opOut" class="muted">Reading…</div><div id="opProfile"></div>
      <h3>Every well</h3><div id="pwOut"></div>`;
    const cmp = async () => {
      const d = await (await fetch(`${API}/production/compare?${q}&by=${$('#cmpBy').value}`)).json();
      const S = (o, k) => (o[k] || {}).n ? `${fmt(o[k].p50)} <span class="muted">(${fmt(o[k].p90)}–${fmt(o[k].p10)}, n ${o[k].n})</span>` : '—';
      $('#cmpOut').innerHTML = `<p class="muted small">${esc(d.said_as)}</p>` + table(Object.entries(d.groups), [
        ['Group', r => esc(r[0])], ['Bores', r => r[1].bores], ['Own lease', r => r[1].well_basis], ['Shared lease', r => r[1].lease_basis],
        ['First 12 mo a 1,000 ft, bbl P50 (P90–P10)', r => S(r[1], 'first_12_liquids_per_1000_ft')], ['To date a 1,000 ft', r => S(r[1], 'cumulative_liquids_per_1000_ft')],
        ['GOR scf/bbl', r => S(r[1], 'gor_scf_per_bbl')], ['First-year decline % (fitted)', r => S(r[1], 'first_year_decline_pct')],
        ['Modelled recovery bbl', r => S(r[1], 'modelled_recovery_bbl')], ['Lateral ft', r => S(r[1], 'lateral_ft')]]);
    };
    const tc = async () => {
      const per = $('#tcPer').checked;
      const d = await (await fetch(`${API}/production/typecurve?${q}&per_1000_ft=${per}${$('#tcUnit').value ? '&unit=' + encodeURIComponent($('#tcUnit').value) : ''}${$('#tcSince').value ? '&since=' + $('#tcSince').value : ''}`)).json();
      const c = d.curve || [], pts = k => c.map(r => [r.month, r[k]]);
      const lines = [{ color: '#f2b33d', pts: pts('p90'), band: pts('p10') }, { name: `P50, ${per ? 'bbl a 1,000 ft' : 'bbl'} a month`, color: '#f2b33d', pts: pts('p50') },
        { name: 'P90 (low case)', color: '#9aa6b4', dash: true, width: 1, pts: pts('p90') }, { name: 'P10 (high case)', color: '#9aa6b4', dash: true, width: 1, pts: pts('p10') },
        { name: 'bores reporting the month', color: 'transparent', pts: c.map(r => [r.month, null]) }];
      drawChart($('#tcChart'), lines, { log: $('#tcLog').checked, months: true, xlabel: 'months from first production', empty: 'no well-basis bore matches' });
      $('#tcKey').innerHTML = chartLegend(lines.slice(0, 4));
      $('#tcChart').__chart && (($('#tcChart').__chart.lines.find(l => l.name === 'bores reporting the month') || {}).pts = c.map(r => [r.month, r.n]));
      chartHover($('#tcChart'), $('#tcHover'));
      $('#tcNote').textContent = `${d.bores} bore${d.bores === 1 ? '' : 's'} with their own months. ${d.said_as}. A shared lease's months are not a well's and are left out; a first month is often partial.`;
    };
    const ops = async () => {
      const d = await (await fetch(`${API}/operators?${q}`)).json();
      $('#opOut').innerHTML = `<p class="muted small">Operator numbers only, never names. ${esc(d.said_as)} A person can find a number's name in <a href="${esc(d.lookup)}" target="_blank" rel="noopener">the Commission's organization lookup</a>.</p>` + table(d.operators, [
        ['Operator number', r => `<a href="#" data-op="${esc(r.operator_no)}"><code>${esc(r.operator_no)}</code></a>`], ['Wells', r => r.wells], ['Horizontal', r => r.horizontal], ['Under the property', r => r.under_property],
        ['Leases', r => r.leases], ['Leases\' oil + condensate bbl', r => r.leases_liquids_bbl], ['Completions by year', r => esc(Object.entries(r.completed_by_year).map(([y, n]) => `${y}: ${n}`).join(', '))],
        ['Landing units', r => esc(Object.entries(r.landing_units).map(([u, n]) => `${u} ${n}`).join(', '))],
        ['First 12 mo a 1,000 ft (own lease), P50', r => r.first_12_liquids_per_1000_ft.n ? `${fmt(r.first_12_liquids_per_1000_ft.p50)} <span class="muted">n ${r.first_12_liquids_per_1000_ft.n}</span>` : '—']]);
    };
    const rows = sc.wells.filter(w => mon(w).held || (w.production && w.production.cumulative)).map(w => ({ w, mo: mon(w), mm: mon(w).metrics || {} }))
      .sort((a, b) => ((b.mm.cumulative || {}).liquids_bbl || 0) - ((a.mm.cumulative || {}).liquids_bbl || 0));
    $('#pwOut').innerHTML = '<p class="muted small">Sorted by oil and condensate to date on each well\'s own basis. A shared lease\'s figures are the lease\'s (marked) and repeat across its bores: never add them up.</p>' + table(rows, [
      ['API', r => `<a href="#" data-sel="${sc.wells.indexOf(r.w)}">${esc(r.w.api)}</a>`], ['Basis', r => esc(r.mo.basis || (r.w.production || {}).basis || '')],
      ['Lease', r => esc(((r.mo.leases || [])[0] || {}).lease || '')], ['P-5', r => esc((r.mo.operators_now || []).join(', '))],
      ['To date bbl', r => r.mm.cumulative ? (r.mo.basis === 'well' ? fmt(r.mm.cumulative.liquids_bbl) : `<span class="muted">${fmt(r.mm.cumulative.liquids_bbl)} (lease)</span>`) : null],
      ['First 12 mo bbl', r => ((r.mm.first_months || {})[12] || {}).liquids_bbl ?? null],
      ['A 1,000 ft, first 12 mo', r => (r.mm.per_1000_ft || {}).first_12_liquids_bbl ?? (r.mo.allocated && r.mo.allocated.range.first_12_per_1000_ft ? `<span class="muted">${fmt(r.mo.allocated.range.first_12_per_1000_ft[0])}–${fmt(r.mo.allocated.range.first_12_per_1000_ft[1])} (modelled)</span>` : null)],
      ['GOR', r => r.mm.gor_scf_per_bbl ?? null], ['First-year decline (fitted)', r => r.mo.decline ? fmt(r.mo.decline.first_year_decline * 100) + '%' : null],
      ['Months', r => r.mm.producing_months ?? null], ['Last month', r => esc(r.mm.last_month || '')]]);
    $$('[data-sel]', $('#pwOut')).forEach(a => a.onclick = e => { e.preventDefault(); showView('viewer'); select(+a.dataset.sel); });
    $('#cmpBy').onchange = cmp; ['#tcUnit', '#tcSince', '#tcPer', '#tcLog'].forEach(s => $(s).onchange = tc);
    cmp().catch(() => { $('#cmpOut').textContent = 'The groups could not be read.'; });
    tc().catch(() => { $('#tcNote').textContent = 'The type curve could not be read.'; });
    ops().then(() => $$('[data-op]', $('#opOut')).forEach(a => a.onclick = e => { e.preventDefault(); openOperator(a.dataset.op); }))
      .catch(() => { $('#opOut').textContent = 'The operators could not be read.'; });
    renderWatch().catch(() => { $('#opWatch').textContent = 'The followed numbers could not be read.'; });
  } else if (v === 'water') {
    el.innerHTML = '<h2>Water</h2><p class="muted">Reading…</p>';
    let d = null;
    try { d = await (await fetch(`${API}/water/demand?pid=${encodeURIComponent(PID)}&lateral_ft=10000${RADIUS ? '&radius_mi=' + RADIUS : ''}`)).json(); } catch (e) { d = null; }
    const wws = (sc.water || {}).wells || [];
    let h = '<h2>Completion water and groundwater</h2>';
    if (d && d.intensity && d.intensity.n) {
      const i = d.intensity;
      h += `<p>Reported intensity across <b>${i.n}</b> completed horizontals with a FracFocus disclosure: median <b>${fmt(i.median_gal_per_ft)} gal</b> per perforated foot (${fmt(i.bbl_per_ft_median, 1)} bbl/ft); low ${fmt(i.low_gal_per_ft)}, high ${fmt(i.high_gal_per_ft)} (10th and 90th percentiles). <span class="muted">${esc(i.basis)}.</span></p>`;
      if (d.estimate && d.estimate.available) h += `<p>A 10,000 ft lateral at that intensity: <b>${fmt(d.estimate.median.bbl)} bbl</b> (${fmt(d.estimate.low.bbl)} to ${fmt(d.estimate.high.bbl)}), ${fmt(d.estimate.median.acre_ft, 1)} acre-ft. <span class="muted">${esc(d.estimate.basis)}.</span></p>`;
      if (d.planned && d.planned.available) h += `<p>Permits with no completion on file in the scene: <b>${d.planned.count}</b>; if each were completed at its constructed lateral, median total ${fmt(d.planned.total.median.bbl)} bbl. <span class="muted">${esc(d.planned.basis)}.</span></p>`;
      h += table(Object.entries(i.by_year), [['Completion year', r => r[0]], ['Wells', r => r[1].n], ['Median gal per ft', r => Math.round(r[1].median_gal_per_ft)]]);
      const bt = (o, label) => table(Object.entries(o || {}), [[label, r => esc(r[0])], ['Wells', r => r[1].n], ['Median gal per ft', r => Math.round(r[1].median_gal_per_ft)], ['10th–90th gal per ft', r => `${fmt(r[1].low_gal_per_ft)}–${fmt(r[1].high_gal_per_ft)}`], ['Base water reported, bbl', r => Math.round(r[1].base_water_gal / 42)]]);
      h += `<h3 id="wByUnit">By landing unit, reported</h3><p class="muted">${esc(i.unit_basis || '')}.</p>` + bt(i.by_unit, 'Landing unit') + `<h3 id="wByOp">By operator number, reported</h3><p class="muted">${esc(i.operator_basis || '')}.</p>` + bt(i.by_operator, 'Operator (P-5)');
      const pd = d.pads;
      if (pd && pd.pads.length) h += `<h3 id="wPads">Pads: ${pd.pads.length}, holding ${pd.wells_on_pads} of the ${pd.horizontals} horizontals</h3><p class="muted">${esc(pd.basis)}.</p>` + table(pd.pads, [['Wells', r => r.wells.length], ['Drilled', r => r.drilled], ['Permitted, not drilled', r => r.permitted], ['Locations only', r => r.locations_only], ['Reported base water, bbl', r => r.reported_base_water_bbl], ['Its permits, estimated bbl (low · median · high)', r => r.estimated ? `${fmt(r.estimated.low_bbl)} · ${fmt(r.estimated.median_bbl)} · ${fmt(r.estimated.high_bbl)}` : '—'], ['Across, ft', r => r.spread_ft], ['Miles from the centre', r => fmt(r.distance_ft / 5280, 2)], ['API numbers', r => esc(r.wells.join(', '))]]);
    } else h += '<p class="muted">No comparable completion with a disclosure in the scene.</p>';
    h += `<h2 style="margin-top:18px">Water wells within the scene (${wws.length})</h2><p class="muted">${esc((sc.water || {}).source || '')}. ${esc((sc.water || {}).is_not || '')}.</p>` + table(wws, [
      ['Report', r => esc(r.id)], ['Depth ft', r => r.depth_ft], ['Screens', r => esc(r.screens.map(s => `${fmt(s.top_ft)}–${fmt(s.bottom_ft)}`).join(', '))],
      ['Water level ft below surface', r => r.levels.length ? r.levels[0].ft_below_surface : null], ['Level date', r => esc(r.levels.length ? r.levels[0].date || '' : '')],
      ['Test gpm', r => r.tests.length ? r.tests[0].gpm : null]]);
    if (!state.uic) { try { const r = await fetch(`${API}/uic?pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`); state.uic = r.ok ? await r.json() : { wells: [] }; } catch (e) { state.uic = { wells: [] }; } }
    const uw = state.uic.wells || [];
    h += `<h2 style="margin-top:18px">Injection and disposal wells round the property (${uw.length})</h2><p class="muted">${esc(state.uic.source || '')}. ${esc(state.uic.is_not || '')}. Turn on the layer to draw each permitted interval in 3D.</p>` +
      (uw.length ? table(uw, [['UIC', r => esc(r.uic)], ['API', r => esc(r.api || '—')], ['Type', r => esc(r.type_label || r.type || '—')], ['Permit', r => r.active === null ? '—' : r.active ? 'active' : 'not active'],
        ['Permitted interval, ft', r => r.interval ? `${fmt(r.interval.top_ft)}–${fmt(r.interval.bottom_ft)}` : '—'], ['Its top in (inferred)', r => esc(((r.interval || {}).unit_at_top || {}).unit || '—')],
        ['Permitted bbl/day', r => (r.permitted || {}).max_bbl_day ?? null], ['Reported bbl in the window', r => (r.reported || {}).months ? r.reported.bbl : null], ['Miles from the centre', r => fmt(r.distance_ft / 5280, 2)]]) : '<p class="muted">None held round this property.</p>');
    // after the alerts: the protection records can arrive late, and nothing above should move when they do
    el.innerHTML = h + alertsHtml() + `<div id="protWater">${state.prot === undefined ? '<h2 style="margin-top:18px">Groundwater protection at the wells, as filed</h2><p class="muted">Reading the protection records…</p>' : ''}</div><div id="aqWater"><h2 style="margin-top:18px">Aquifer tops round the property</h2><p class="muted">Reading TWDB's BRACS picks…</p></div><div id="gwWater"><h2 style="margin-top:18px">Groundwater observations round the property</h2><p class="muted">Reading TWDB's Groundwater Database…</p></div><div id="gcdWater"><h2 style="margin-top:18px">Groundwater districts round the property</h2><p class="muted">Reading TCEQ's district layer…</p></div><div id="pipeWater"><h2 style="margin-top:18px">Pipelines round the property</h2><p class="muted">Reading the Commission's pipeline layer…</p></div><div id="supWater"><h2 style="margin-top:18px">Supply leads near planned activity</h2><p class="muted">Reading the tracts round the property…</p></div><div id="srcWater"><h2 style="margin-top:18px">Where the completion water comes from</h2><p class="muted">Reading the disclosures' water-source tables…</p></div>`;
    wireAlerts();
    const fillProt = () => {
      const pw = $('#protWater'); if (!pw) return;
      pw.innerHTML = protWaterHtml();
      $$('[data-psel]', pw).forEach(a => a.onclick = e => { e.preventDefault(); const i = state.sc.wells.findIndex(w => w.api8 === a.dataset.psel); if (i >= 0) { showView('viewer'); select(i); } });
    };
    const fillAq = () => { const aw = $('#aqWater'); if (aw) aw.innerHTML = aqWaterHtml(); };
    if (state.prot === undefined) loadProtection().then(() => { fillProt(); fillAq(); }); else fillProt();
    if (state.aq === undefined) loadAquifers().then(fillAq); else fillAq();
    const fillGw = () => { const gw = $('#gwWater'); if (gw) gw.innerHTML = gwWaterHtml(); };
    if (state.gw === undefined) loadGroundwater().then(fillGw); else fillGw();
    const fillGcd = () => { const gc = $('#gcdWater'); if (gc) gc.innerHTML = gcdWaterHtml(); };
    if (state.gcd === undefined) loadDistricts().then(fillGcd); else fillGcd();
    const fillPipe = () => {
      const pw = $('#pipeWater'); if (!pw) return;
      pw.innerHTML = pipeWaterHtml();
      $$('[data-pop]', pw).forEach(a => a.onclick = async e => { e.preventDefault(); const no = a.dataset.pop; await showView('production'); await openOperator(no); const op = $('#opProfile'); if (op) op.scrollIntoView(); });
    };
    if (state.pipe === undefined) loadPipelines().then(fillPipe); else fillPipe();
    const fillSup = () => { const sw = $('#supWater'); if (sw) sw.innerHTML = supWaterHtml(); };
    if (state.sup === undefined) loadSupply().then(fillSup); else fillSup();
    const fillSrc = () => {
      const sw = $('#srcWater'); if (!sw) return;
      sw.innerHTML = srcWaterHtml();
      $$('[data-pop]', sw).forEach(a => a.onclick = async e => { e.preventDefault(); const no = a.dataset.pop; await showView('production'); await openOperator(no); const op = $('#opProfile'); if (op) op.scrollIntoView(); });
    };
    if (state.src === undefined) loadSources().then(fillSrc); else fillSrc();
  } else if (v === 'surveys') {
    el.innerHTML = `<h2>Directional surveys</h2><p class="muted">The Commission's completion packets, where surveys are filed, bar automated retrieval: nothing here fetches one. A survey a person holds (from the operator, a licensed vendor, or a packet opened by hand) is read from its text, validated, computed by minimum curvature and held against the well's records. It waits here until an administrator other than the uploader accepts it; only then is the well drawn as surveyed (class A), in this workspace alone. No scanned page is read: key or paste the stations.</p>
      <h3>Upload</h3><form id="svForm" class="svform">
      <label>Well API <input id="svApi" required value="${esc(state.surveyApi || '')}" placeholder="42-317-44895"></label>
      <label>Azimuths are <select id="svRef"><option value="true">true north</option><option value="grid">grid north</option><option value="magnetic">magnetic north</option></select></label>
      <label>Declination, degrees east (magnetic) <input id="svDec" type="number" step="0.01"></label>
      <label>Grid system (grid), e.g. EPSG:32139 <input id="svCrs"></label>
      <label>Depths measured from, ft above sea level (blank: the filed elevation) <input id="svRefFt" type="number" step="0.1"></label>
      <label>Depth reference point <input id="svRefPt" placeholder="KB"></label>
      <label class="row"><input id="svM" type="checkbox"> depths in metres</label>
      <label>Where the survey came from <input id="svSrc" placeholder="operator's survey report, run date"></label>
      <label class="wide">Stations: a header naming MD, INC and AZI (TVD, N/S and E/W if the survey has them), then one row a station <textarea id="svText" rows="8" required></textarea></label>
      <button type="submit">Read and check</button></form><div id="svOut"></div>
      <h3>The queue</h3><div id="svQueue" class="muted">Reading…</div>`;
    const queue = async () => {
      const r = await fetch(`${API}/surveys`); const d = r.ok ? await r.json() : { surveys: [] };
      if (!r.ok) { $('#svQueue').textContent = (await r.json().catch(() => ({}))).detail || 'The queue is not available here.'; return; }
      $('#svQueue').innerHTML = d.surveys.length ? table(d.surveys, [
        ['#', s => s.id], ['Well', s => esc(s.api10)], ['Status', s => `<b>${esc(s.status)}</b>`], ['Stations', s => s.stations],
        ['Uploaded', s => esc(new Date(s.uploaded_at * 1000).toISOString().slice(0, 16).replace('T', ' '))],
        ['Questions', s => esc((s.questions || []).join('; ') || 'none')],
        ['', s => s.status === 'pending' ? `<button data-dec="accept" data-id="${s.id}">Accept</button> <button data-dec="reject" data-id="${s.id}">Reject</button>` : esc(s.decision_note || '')]]) : '<p class="muted">Nothing uploaded yet.</p>';
      $$('[data-dec]', $('#svQueue')).forEach(b => b.onclick = async () => {
        const note = b.dataset.dec === 'reject' ? 'rejected after review' : 'accepted after review';
        const r2 = await fetch(`${API}/surveys/${b.dataset.id}/decision`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision: b.dataset.dec, note }) });
        const j = await r2.json().catch(() => ({}));
        flash(r2.ok ? `Survey ${b.dataset.id} ${j.status}. Reload the scene to see it drawn.` : (j.detail || 'The decision was refused.'));
        queue();
      });
    };
    $('#svForm').onsubmit = async e => {
      e.preventDefault();
      const num = s => $(s).value === '' ? null : +$(s).value;
      const body = { api: $('#svApi').value, text: $('#svText').value, azimuth_reference: $('#svRef').value, declination_deg: num('#svDec'),
        grid_crs: $('#svCrs').value || null, depth_reference_ft: num('#svRefFt'), depth_reference_point: $('#svRefPt').value || null,
        metres: $('#svM').checked, source_note: $('#svSrc').value || null };
      const r = await fetch(`${API}/surveys`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) { $('#svOut').innerHTML = `<p class="note"><b>Not read:</b> ${esc(j.detail || r.statusText)}</p>`; return; }
      $('#svOut').innerHTML = `<p><b>Survey ${j.id}: ${esc(j.status)}</b>, ${j.stations} stations read${j.rows_left_out ? `, ${j.rows_left_out} rows left out` : ''}. ${esc(j.next)}.</p>` +
        table(j.checks, [['Check', c => esc(c.what)], ['Result', c => esc(Object.entries(c).filter(([k]) => k !== 'what').map(([k, v]) => `${k.replace(/_/g, ' ')} ${typeof v === 'number' ? fmt(v, 1) : Array.isArray(v) ? v.map(z => fmt(z)).join('–') : v}`).join(', '))]]) +
        ((j.issues || []).length ? '<ul>' + j.issues.map(i => `<li>${esc(i.level)}: ${esc(i.message)}</li>`).join('') + '</ul>' : '');
      queue();
    };
    queue();
  } else if (v === 'economics') {
    await economicsView(el);
  } else if (v === 'inventory') {
    await inventoryView(el);
  } else if (v === 'activity') {
    await activityView(el);
  } else if (v === 'stories') {
    el.innerHTML = storiesHtml();
    $$('[data-story]', el).forEach(b => b.onclick = () => { showView('viewer'); playStory(+b.dataset.story); });
    $$('[data-saved]', el).forEach(b => b.onclick = () => { showView('viewer'); restore(savedViews()[+b.dataset.saved].s); });
    wireStories();
  } else if (v === 'report') {
    const q = `pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`;
    el.innerHTML = `<h2>Reports and exports</h2><ul>
      <li><a href="${API}/report?${q}&fmt=html" target="_blank">Property subsurface report (HTML, printable)</a></li>
      <li><a href="${API}/report?${q}&fmt=md" target="_blank">The same, Markdown</a></li>
      <li><a href="${API}/export?${q}&fmt=csv">Wells table (CSV)</a></li>
      <li><a href="${API}/export?${q}&fmt=geojson">Wells and polygons in 3D (GeoJSON)</a></li>
      <li><a href="${API}/export?${q}&fmt=kml">Wells and polygons in 3D (KML, absolute altitude)</a></li>
      <li><a href="${API}/export?${q}&fmt=points">Each path's model points (CSV: construction points, not survey stations)</a></li>
      <li><a href="${API}/export?${q}&fmt=months">Production months on each well's basis (CSV; a shared lease once)</a></li>
      <li><a href="${API}/export?${q}&fmt=xlsx">Workbook: wells, months, fits, operators, groups, formations (Excel)</a></li>
      <li><a href="${API}/export?${q}&fmt=glb">The scene as a 3D model (binary glTF: metres, Y up; wells named by API number)</a></li>
      <li><a href="${API}/report?${q}&fmt=pdf" target="_blank">The report as a PDF (printed by the portal's browser)</a></li></ul>
      <p class="muted">A PNG of the current view: the PNG button on the viewer.</p>`;
  }
}

// ---------------------------------------------------------------------------------------- formation maps ---
const MAP_KIND = { structure: ['subsea ft', 'the top, feet against sea level'], isopach: ['ft', 'the interval between two tops'], coverage: ['ft', 'distance to the nearest pick'] };
function mapsHtml(units) {
  return `<h3>Maps from the surfaces</h3><p class="small">Map <select id="fmKind"><option value="structure">structure: a unit's top</option><option value="isopach">thickness: a top to a deeper one</option><option value="coverage">coverage: distance to the nearest pick</option></select>
    <select id="fmUnit" aria-label="Unit">${units.map(u => `<option${u === 'Wolfcamp' ? ' selected' : ''}>${esc(u)}</option>`).join('')}</select>
    <span id="fmLowerWrap" hidden>to <select id="fmLower" aria-label="The deeper unit"></select></span>
    contours every <input id="fmInt" type="number" min="1" max="5000" step="any" placeholder="auto" style="width:6em"> ft</p>
    <div class="mapwrap"><canvas id="fmMap" class="map" role="img" aria-label="Map drawn from the formation surfaces"></canvas><div class="mapside"><div id="fmKey"></div><div id="fmStats" class="small"></div><div id="fmHover" class="muted small">&nbsp;</div></div></div>
    <p id="fmNote" class="note small"></p>`;
}
function wireMaps() {
  const go = async () => {
    const kind = $('#fmKind').value, unit = $('#fmUnit').value, lo = $('#fmLower').value;
    $('#fmLowerWrap').hidden = kind !== 'isopach';
    const q = new URLSearchParams({ pid: PID, kind, unit }); if (RADIUS) q.set('radius_mi', RADIUS);
    if (kind === 'isopach' && lo) q.set('lower', lo); if ($('#fmInt').value) q.set('interval_ft', $('#fmInt').value);
    const r = await fetch(`${API}/formations/map?${q}`); const d = await r.json().catch(() => ({}));
    if (!r.ok) { if (kind === 'isopach' && lo) { $('#fmLower').value = ''; return go(); } $('#fmNote').textContent = d.detail || 'The map could not be drawn.'; return; }
    if (kind === 'isopach') { const below = d.units.slice(d.units.indexOf(unit) + 1); $('#fmLower').innerHTML = below.map(u => `<option${u === d.lower ? ' selected' : ''}>${esc(u)}</option>`).join(''); }
    state.fmap = d; drawMap($('#fmMap'), d);
    const st = d.stats || {}, cv = st.cross_validation || {};
    $('#fmStats').innerHTML = dl([
      d.kind === 'structure' && ['Picks used', `${fmt(st.picks)}${st.set_aside ? ` (${st.set_aside} set aside)` : ''}`],
      d.kind === 'structure' && cv.tested && ['Leave-one-out error', `${fmt(cv.mae_ft)} ft mean, ${fmt(cv.rmse_ft)} ft RMS, worst ${fmt(cv.max_ft)} ft (${cv.tested} picks tested)`],
      d.kind === 'isopach' && st.thickness_ft && ['Thickness', `${fmt(st.thickness_ft.min)} to ${fmt(st.thickness_ft.max)} ft, median ${fmt(st.thickness_ft.median)}`],
      d.kind === 'isopach' && ['Error, an indication', st.error_ft_indication === null ? 'not known' : `about ${fmt(st.error_ft_indication)} ft`],
      d.kind === 'isopach' && ['Nodes where the surfaces cross', `${fmt(st.crossed_nodes)} (left empty)`],
      d.kind === 'coverage' && st.distance_ft && ['Distance to a pick', `median ${fmt(st.distance_ft.median)} ft, farthest ${fmt(st.distance_ft.max)} ft`],
      ['Contours every', `${fmt(d.contours.interval_ft)} ft`]]);
    $('#fmNote').textContent = `${d.said_as}.${d.is_not ? ' It is not ' + d.is_not + '.' : ''} Filled dots are picks used; open dots, picks set aside; the dashed square is the scene.`;
  };
  ['#fmKind', '#fmLower', '#fmInt'].forEach(s => $(s).onchange = go);
  $('#fmUnit').onchange = () => { $('#fmLower').innerHTML = ''; go(); };   // a new top: the next unit below it, unless chosen
  go().catch(() => { $('#fmNote').textContent = 'The map could not be drawn.'; });
}
function drawMap(cv, d) {
  const dpr = window.devicePixelRatio || 1, Wd = cv.clientWidth || 520, Ht = cv.clientHeight || 520;
  cv.width = Math.round(Wd * dpr); cv.height = Math.round(Ht * dpr);
  const g2 = cv.getContext('2d'); g2.setTransform(dpr, 0, 0, dpr, 0, 0); g2.clearRect(0, 0, Wd, Ht);
  const tk = tokens(), g = d.grid, vals = g.z.flat().filter(v => v !== null);
  const xs1 = g.x0 + (g.nx - 1) * g.dx, ys1 = g.y0 + (g.ny - 1) * g.dy, pad = 12, bottom = 28;
  const s = Math.min((Wd - 2 * pad) / (xs1 - g.x0), (Ht - pad - bottom) / (ys1 - g.y0));
  const ox = pad + ((Wd - 2 * pad) - s * (xs1 - g.x0)) / 2;
  const X = x => ox + (x - g.x0) * s, Y = y => pad + (ys1 - y) * s;
  if (!vals.length) { g2.fillStyle = tk.muted; g2.fillText('nothing mapped', pad, pad + 14); cv.__map = null; return; }
  const lo = Math.min(...vals), hi = Math.max(...vals), span = (hi - lo) || 1;
  const f = v => d.kind === 'coverage' ? 1 - (v - lo) / span : (v - lo) / span;      // coverage: near a pick is the warm end
  for (let j = 0; j < g.ny; j++) for (let i = 0; i < g.nx; i++) {
    const v = g.z[j][i]; if (v === null) continue;
    g2.fillStyle = rampColor(f(v)).getStyle(); const x = g.x0 + i * g.dx, y = g.y0 + j * g.dy;
    g2.fillRect(X(x - g.dx / 2), Y(y + g.dy / 2), g.dx * s + 0.6, g.dy * s + 0.6);
  }
  g2.lineWidth = 1; g2.strokeStyle = 'rgba(10,14,20,0.6)'; g2.fillStyle = 'rgba(10,14,20,0.85)'; g2.font = '10px ' + (getComputedStyle(document.body).fontFamily || 'sans-serif');
  for (const ln of d.contours.lines) for (const p of ln.paths) {
    g2.beginPath(); p.forEach((q, k) => k ? g2.lineTo(X(q[0]), Y(q[1])) : g2.moveTo(X(q[0]), Y(q[1]))); g2.stroke();
    if (p.length > 8) { const m = p[Math.floor(p.length / 2)]; g2.fillText(fmt(ln.z), X(m[0]) + 2, Y(m[1]) - 2); }
  }
  const H = state.half; g2.setLineDash([5, 4]); g2.strokeStyle = tk.ink; g2.strokeRect(X(-H), Y(H), 2 * H * s, 2 * H * s); g2.setLineDash([]);
  g2.strokeStyle = getComputedStyle(document.body).getPropertyValue('--accent') || '#38c6d9'; g2.lineWidth = 2;
  for (const b of d.boundaries || []) for (const ring of b.rings || []) { g2.beginPath(); ring.forEach((q, k) => k ? g2.lineTo(X(q[0]), Y(q[1])) : g2.moveTo(X(q[0]), Y(q[1]))); g2.closePath(); g2.stroke(); }
  for (const p of d.picks) {
    g2.beginPath(); g2.arc(X(p.x), Y(p.y), 2.6, 0, Math.PI * 2);
    if (p.used) { g2.fillStyle = '#0d1117'; g2.fill(); g2.strokeStyle = '#ffffff'; g2.lineWidth = 0.8; g2.stroke(); } else { g2.strokeStyle = '#ff6b6b'; g2.lineWidth = 1.4; g2.stroke(); }
  }
  // north and a mile
  g2.fillStyle = tk.ink; g2.strokeStyle = tk.ink; g2.lineWidth = 1.5; const nx0 = Wd - pad - 14;
  g2.beginPath(); g2.moveTo(nx0, pad + 22); g2.lineTo(nx0, pad + 4); g2.stroke(); g2.beginPath(); g2.moveTo(nx0 - 4, pad + 10); g2.lineTo(nx0, pad + 3); g2.lineTo(nx0 + 4, pad + 10); g2.fill(); g2.fillText('N', nx0 - 3, pad + 34);
  const mi = 5280 * s, by = Ht - 10; g2.beginPath(); g2.moveTo(ox, by); g2.lineTo(ox + mi, by); g2.moveTo(ox, by - 4); g2.lineTo(ox, by); g2.moveTo(ox + mi, by - 4); g2.lineTo(ox + mi, by); g2.stroke(); g2.fillText('1 mile', ox + mi + 6, by + 3);
  const unit = MAP_KIND[d.kind][0];
  $('#fmKey').innerHTML = `<div class="small">${esc(MAP_KIND[d.kind][1])}${d.kind === 'isopach' ? `: ${esc(d.unit)} to ${esc(d.lower)}` : `: ${esc(d.unit)}`}</div><div class="rampkey"><span>${fmt(d.kind === 'coverage' ? hi : lo)}</span><i style="background:linear-gradient(90deg,${RAMP.join(',')})"></i><span>${fmt(d.kind === 'coverage' ? lo : hi)} ${esc(unit)}</span></div>`;
  cv.__map = { X, Y, s, ox, g, ys1, pad };
  cv.onmousemove = ev => {
    const m = cv.__map; if (!m) return; const r = cv.getBoundingClientRect();
    const x = m.g.x0 + (ev.clientX - r.left - m.ox) / m.s, y = m.ys1 - (ev.clientY - r.top - m.pad) / m.s;
    const i = Math.round((x - m.g.x0) / m.g.dx), j = Math.round((y - m.g.y0) / m.g.dy);
    const v = (m.g.z[j] || [])[i];
    $('#fmHover').textContent = v === undefined || v === null ? `${fmt(x)} ft east, ${fmt(y)} ft north: not mapped here` : `${fmt(x)} ft east, ${fmt(y)} ft north: ${fmt(v)} ${unit}`;
  };
}

// ------------------------------------------------------------------------------------------------ county scale ---
const COUNTY_COLORS = ['#ffb648', '#9aa6b4', '#c25555', '#b48cff', '#56606c'];
const KINDS_SHOWN = [0, 1, 2, 3];   // horizontal, other, plugged, permitted, location
const LOD_FT = 60000;     // farther than this from the target, only the horizontals and permits are drawn
// The county and basin overviews follow the timeline: each tile's sticks are drawn in order of the bore's year (its
// completion's, else its permit's), and the draw range stops at the timeline's year; a bore with no year is drawn only
// with every record. The colour is each bore's kind as the records stand today.
function ovYear() { return state.time ? +state.time.slice(0, 4) : null; }
function stick(c, i, col) {   // a bore's stick: [positions, colours], with its lateral where its bottom lies elsewhere
  const sx = c.sx[i], sy = c.sy[i], a = W(sx, sy, c.z0[i]), b = W(sx, sy, c.zd[i]);
  const p = [a.x, a.y, a.z, b.x, b.y, b.z], cl = [col.r, col.g, col.b, col.r, col.g, col.b];
  if (c.bx[i] !== sx || c.by[i] !== sy) { const e = W(c.bx[i], c.by[i], c.zd[i]); p.push(b.x, b.y, b.z, e.x, e.y, e.z); cl.push(col.r, col.g, col.b, col.r, col.g, col.b); }
  return [p, cl];
}
function yearGeo(items) {     // items [year, positions, colours], drawn oldest first; cum: [year, vertices through it]
  items.sort((a, b) => (a[0] || 1e9) - (b[0] || 1e9));
  const p = [], cl = [], cum = [];
  for (const [y, ps, cs] of items) {
    for (let j = 0; j < ps.length; j++) { p.push(ps[j]); cl.push(cs[j]); }
    const yy = y || 1e9, n = p.length / 3;
    if (cum.length && cum[cum.length - 1][0] === yy) cum[cum.length - 1][1] = n; else cum.push([yy, n]);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(cl, 3));
  g.userData.cum = cum; return g;
}
function applyOverviewTime() {
  const y = ovYear();
  for (const grp of [groups.county, groups.basin]) grp.traverse(o => {
    const cum = o.geometry && o.geometry.userData.cum; if (!cum) return;
    let n = 0;
    if (y === null) n = Infinity; else for (const [yy, k] of cum) { if (yy <= y) n = k; else break; }
    o.geometry.setDrawRange(0, n);
  });
}
function buildCounty() {
  clearGroup(groups.county);
  const d = state.county; if (!d || !state.countyOn) return;
  const c = d.columns, H = state.half, far = [], near = [], pts = [], yr = c.year || [];
  for (let i = 0; i < c.api8.length; i++) {
    const sx = c.sx[i], sy = c.sy[i];
    if (Math.abs(sx) <= H && Math.abs(sy) <= H) continue;      // the scene draws its own wells in detail
    const k = c.kind[i], col = new THREE.Color(COUNTY_COLORS[k]);
    if (k === 4) { const v = W(sx, sy, c.z0[i]); pts.push([yr[i], [v.x, v.y, v.z], [col.r, col.g, col.b]]); continue; }
    (k === 1 || k === 2 ? near : far).push([yr[i], ...stick(c, i, col)]);
  }
  const lf = new THREE.LineSegments(yearGeo(far), new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.85 }));
  const ln = new THREE.LineSegments(yearGeo(near), new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.45 }));
  const pt = new THREE.Points(yearGeo(pts), new THREE.PointsMaterial({ size: 2, sizeAttenuation: false, vertexColors: true }));
  ln.userData.lod = pt.userData.lod = 'near';
  groups.county.add(lf, ln, pt);
  state.countySegs = (lf.geometry.attributes.position.count + ln.geometry.attributes.position.count) / 2;
  applyOverviewTime();
}
function countyLod() {
  if (!state.countyOn) return;
  const far = camera.position.distanceTo(controls.target) > LOD_FT;
  groups.county.children.forEach(o => { if (o.userData.lod === 'near') o.visible = !far; });
  state.countyFar = far;
}
// The basin: the counties round the property, a tile each, read nearest first until the drawing budget. A tile far
// from the camera draws only its horizontals and permits.
function tileOf(d, skipScene) {
  const c = d.columns, H = state.half, far = [], near = [], yr = c.year || [];
  let sx0 = 0, sy0 = 0;
  for (let i = 0; i < c.api8.length; i++) {
    const sx = c.sx[i], sy = c.sy[i], k = c.kind[i];
    sx0 += sx; sy0 += sy;
    if ((skipScene && Math.abs(sx) <= H && Math.abs(sy) <= H) || k === 4) continue;
    (k === 1 || k === 2 ? near : far).push([yr[i], ...stick(c, i, new THREE.Color(COUNTY_COLORS[k]))]);
  }
  const grp = new THREE.Group();
  const lf = new THREE.LineSegments(yearGeo(far), new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.85 }));
  const ln = new THREE.LineSegments(yearGeo(near), new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.45 }));
  ln.userData.lod = 'near';
  grp.add(lf, ln);
  const n = c.api8.length || 1;
  grp.userData = { code: d.code, county: d.county, bores: d.bores, segs: (lf.geometry.attributes.position.count + ln.geometry.attributes.position.count) / 2, centre: W(sx0 / n, sy0 / n, state.ground) };
  return grp;
}
function basinFar(on) {   // a basin is wider than the property scene's far plane: lengthen it while the basin is shown
  const f = on ? 2000000 : 400000;
  persp.far = f; persp.updateProjectionMatrix(); ortho.near = -f; ortho.far = f; ortho.updateProjectionMatrix();
}
function basinInView() {   // the tiles inside the camera's view: a basin read but drawn out of sight is not shown
  camera.updateMatrixWorld();
  const fr = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
  return groups.basin.children.filter(g => { const b = new THREE.Box3().setFromObject(g); return !b.isEmpty() && fr.intersectsBox(b); }).length;
}
function basinLod() {
  if (!state.basinOn) return;
  let far = 0;
  groups.basin.children.forEach(g => { const f = camera.position.distanceTo(g.userData.centre) > LOD_FT * 1.5; far += f ? 1 : 0; g.children.forEach(o => { if (o.userData.lod === 'near') o.visible = !f; }); });
  state.basinFar = far;
}
async function toggleBasin() {
  const btn = $('#btnBasin');
  if (state.basinOn || state.basinBusy) { state.basinOn = false; state.basinStop = true; groups.basin.traverse(o => { o.geometry && o.geometry.dispose(); o.material && o.material.dispose(); }); groups.basin.clear(); basinFar(false); btn.setAttribute('aria-pressed', 'false'); legend(); setView('iso'); flash('Back to the property scene.'); return; }
  if (state.countyOn) await toggleCounty();
  btn.setAttribute('aria-pressed', 'true'); flash('Reading the counties round the property…');
  const q = `pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`;
  const r = await fetch(`${API}/basin?${q}`); const d = await r.json().catch(() => ({}));
  if (!r.ok) { btn.setAttribute('aria-pressed', 'false'); flash(d.detail || 'The basin could not be read.'); return; }
  state.basinOn = true; state.basinBusy = true; state.basinStop = false; basinFar(true);
  const b = state.basin = { tiles: d.tiles, read: [], left: [], segs: 0, budget: d.budget_segments, said: d.said_as, t0: performance.now() };
  const home = (state.sc.property || {}).fips ? String(state.sc.property.fips).slice(2) : '';
  for (const [i, t] of d.tiles.entries()) {
    if (state.basinStop) break;
    if (!t.bores || b.segs >= b.budget) { b.left.push(t); continue; }
    flash(`Reading ${t.name} County, ${i + 1} of ${d.tiles.length} (${fmt(t.distance_mi, 1)} mi)…`);
    const rr = await fetch(`${API}/county?${q}&code=${encodeURIComponent(t.code)}`); const dd = await rr.json().catch(() => ({}));
    if (!rr.ok || state.basinStop) { b.left.push(t); continue; }
    const g = tileOf(dd, dd.code === home);
    groups.basin.add(g); applyOverviewTime(); b.read.push({ ...t, segs: g.userData.segs, kinds: dd.kinds }); b.segs += g.userData.segs;
    if (b.read.length === 1) { const bx = new THREE.Box3().setFromObject(groups.basin), c = bx.getCenter(new THREE.Vector3()), s = bx.getSize(new THREE.Vector3()), rr2 = Math.max(s.x, s.z) * 0.9; flyTo(new THREE.Vector3(c.x + rr2 * 0.6, c.y + rr2 * 0.8, c.z + rr2 * 0.9), c, 600); }
  }
  state.basinBusy = false;
  if (!state.basinOn) return;
  b.ms = Math.round(performance.now() - b.t0);
  const bx = new THREE.Box3().setFromObject(groups.basin), c = bx.getCenter(new THREE.Vector3()), s = bx.getSize(new THREE.Vector3()), rr3 = Math.max(s.x, s.z) * 1.0;
  flyTo(new THREE.Vector3(c.x + rr3 * 0.6, c.y + rr3 * 0.7, c.z + rr3 * 0.9), c, 900);
  legend();
  const nc = n => `${n} count${n === 1 ? 'y' : 'ies'}`;
  flash(`${nc(b.read.length)} as overview sticks: ${b.read.map(t => t.name).join(', ')}; ${fmt(b.segs)} stick segments.` + (b.left.length ? ` Left out at the drawing budget or without bores: ${b.left.map(t => t.name).join(', ')}.` : ''));
}
async function toggleCounty() {
  const btn = $('#btnCounty');
  if (state.basinOn) await toggleBasin();
  if (state.countyOn) { state.countyOn = false; clearGroup(groups.county); btn.setAttribute('aria-pressed', 'false'); legend(); setView('iso'); flash('Back to the property scene.'); return; }
  btn.setAttribute('aria-pressed', 'true'); flash('Reading the county…');
  if (!state.county) {
    const r = await fetch(`${API}/county?pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { btn.setAttribute('aria-pressed', 'false'); flash(d.detail || 'The county could not be read.'); return; }
    state.county = d;
  }
  state.countyOn = true; buildCounty(); legend();
  const b = new THREE.Box3().setFromObject(groups.county), c = b.getCenter(new THREE.Vector3()), s = b.getSize(new THREE.Vector3()), r = Math.max(s.x, s.z) * 0.8;
  flyTo(new THREE.Vector3(c.x + r * 0.6, c.y + r * 0.7, c.z + r * 0.9), c, 900);
  const d = state.county, k = d.kinds;
  flash(`${d.county} County: ${fmt(d.bores)} bores as overview sticks (${fmt(k.horizontal)} horizontal, ${fmt(k.other)} other, ${fmt(k.plugged)} plugged, ${fmt(k.permitted)} permitted, ${fmt(k.location)} locations only). Zoomed out, only horizontals and permits are drawn.`);
}

// ------------------------------------------------------------------------------------- opportunity alerts ---
const AL_FACTOR = { permits: 'new permits, against eight', lateral: 'their planned lateral, against 80,000 ft', distance: 'how near the nearest is',
  demand_vs_supply: 'median demand against a year of the stated supply', intensity_evidence: 'disclosed completions behind the intensity, against twenty',
  recent: 'share issued in the records\' last 180 days', completeness: 'share with a lateral worked out' };
function alertsHtml() {
  const f = state.sc.frame || {};
  return `<h2 style="margin-top:18px">Opportunity alerts</h2>
    <p class="muted">Save a water supply to watch: the horizontal permits filed near it since a date, the completion water they would take as a range, and a research priority. Every figure about the supply is yours; nothing is sent: an alert is read here.</p>
    <form id="alForm" class="svform">
      <label>Label <input id="alLabel" required placeholder="what you call this supply"></label>
      <label>Latitude <input id="alLat" type="number" step="any" required value="${f.lat0 ?? ''}"></label>
      <label>Longitude <input id="alLon" type="number" step="any" required value="${f.lon0 ?? ''}"></label>
      <label>Farthest it would move water, miles <input id="alMi" type="number" min="0.5" max="25" step="any" value="6" required></label>
      <label>What it can deliver, bbl a day (the owner's figure) <input id="alSup" type="number" min="1" step="any"></label>
      <label>Least project demand worth a look, bbl <input id="alMin" type="number" min="0" step="any"></label>
      <label>Counties (API county codes, e.g. 317) <input id="alCo" placeholder="all"></label>
      <label>Operator numbers to watch (P-5) <input id="alOps" placeholder="none"></label>
      <label>New since <input id="alSince" type="date"></label>
      <button type="submit">Save and read the records</button></form>
    <p class="small muted">The latitude and longitude start at the property's centre; change them to the supply's.</p>
    <div id="alOut" class="small"></div><div id="alList" class="arlist">Reading…</div>`;
}
function wireAlerts() {
  const list = async () => {
    const r = await fetch(`${API}/alerts`); const d = await r.json().catch(() => ({}));
    if (!$('#alList')) return;   // the Water tab was left before the alerts came back
    if (!r.ok) { $('#alList').innerHTML = `<p class="note">${esc(d.detail || 'The alerts are not available here.')}</p>`; return; }
    $('#alList').innerHTML = d.alerts.length ? d.alerts.map(a => { const e = a.evaluation || {}; return `<article class="arcard">
      <div class="arhead"><span class="pill ${e.due ? 'st-approved' : 'st-superseded'}">${e.due ? 'due' : a.status === 'closed' ? 'closed' : 'not due'}</span>
        <span class="muted small">priority ${e.priority ?? '—'} of 100 · ${e.new ?? 0} new of ${e.count ?? 0} · since ${esc(e.since || '')}</span>
        <select class="alSt" data-id="${a.id}" aria-label="Follow-up">${['watching', 'researching', 'in discussion', 'closed'].map(s => `<option${s === a.status ? ' selected' : ''}>${s}</option>`).join('')}</select></div>
      <h3>${esc(a.label)}</h3><p>${esc(e.message || '')}</p>
      <button class="alOpen" data-id="${a.id}">Permits, priority and notes</button> <button class="alAck" data-id="${a.id}">Mark these permits seen</button>
      <div class="arBody" id="alBody${a.id}"></div></article>`; }).join('') : '<p class="muted">No supply saved yet.</p>';
    $$('.alSt').forEach(s => s.onchange = async () => { await fetch(`${API}/alerts/${s.dataset.id}/status`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: s.value }) }); list(); });
    $$('.alAck').forEach(b => b.onclick = async () => { const r2 = await fetch(`${API}/alerts/${b.dataset.id}/acknowledge`, { method: 'POST' }); const j = await r2.json().catch(() => ({})); flash(r2.ok ? `${j.acknowledged_now} permits marked seen: only later ones will be new.` : (j.detail || 'Refused.')); list(); });
    $$('.alOpen').forEach(b => b.onclick = () => openAlert(+b.dataset.id, list));
  };
  $('#alForm').onsubmit = async e => {
    e.preventDefault();
    const num = s => $(s).value === '' ? null : +$(s).value, csv = s => $(s).value.split(',').map(x => x.trim()).filter(Boolean);
    const body = { label: $('#alLabel').value, lat: num('#alLat'), lon: num('#alLon'), max_miles: num('#alMi'), supply_bpd: num('#alSup'),
      min_demand_bbl: num('#alMin'), counties: csv('#alCo'), operators: csv('#alOps'), since: $('#alSince').value || null };
    $('#alOut').textContent = 'Reading the records…';
    const r = await fetch(`${API}/alerts`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const d = await r.json().catch(() => ({}));
    $('#alOut').innerHTML = r.ok ? `<b>Saved.</b> ${esc(d.evaluation.message)}` : `<span class="note">${esc(d.detail || 'Not saved.')}</span>`;
    list();
  };
  list();
}
async function openAlert(id, relist) {
  const box = $('#alBody' + id);
  if (box.dataset.open) { box.innerHTML = ''; delete box.dataset.open; return; }
  box.dataset.open = '1'; box.innerHTML = '<p class="muted">Reading the records…</p>';
  const r = await fetch(`${API}/alerts/${id}`); const d = await r.json().catch(() => ({}));
  if (!r.ok) { box.innerHTML = `<p class="note">${esc(d.detail || 'Not available.')}</p>`; return; }
  const e = d.evaluation, p = e.priority;
  box.innerHTML = (e.notes || []).map(n => `<p class="note small">${esc(n)}</p>`).join('') +
    `<h4>Research priority ${p.score} of 100</h4><p class="small muted">${esc(p.said_as)}.</p>` +
    table(Object.entries(p.factors), [['Factor', f => esc(AL_FACTOR[f[0]] || f[0])], ['Value, 0 to 1', f => f[1] === null ? 'not scored' : fmt(f[1], 2)], ['Weight', f => fmt(p.weights[f[0]], 2)]]) +
    `<p class="small muted">Not scored: ${esc(Object.entries(p.not_scored).map(([k, v]) => `${k.replace(/_/g, ' ')} (${v})`).join('; '))}.</p>` +
    (e.intensity ? `<p class="small">Completion water a lateral foot across ${e.intensity.n} disclosed completions within the distance: ${fmt(e.intensity.low_gal_per_ft)} to ${fmt(e.intensity.high_gal_per_ft)} gallons (median ${fmt(e.intensity.median_gal_per_ft)}).</p>` : '') +
    '<h4>The permits</h4>' + table(e.permits, [['API', x => { const i = state.sc.wells.findIndex(w => w.api === x.api); return i >= 0 ? `<a href="#" data-sel="${i}">${esc(x.api)}</a>` : esc(x.api); }], ['New', x => x.new ? 'new' : 'seen'],
      ['Issued', x => esc(x.issued)], ['County', x => esc(x.county)], ['Miles from the supply', x => fmt(x.distance_mi, 2)], ['Planned lateral ft', x => x.lateral_ft], ['Permitted depth ft', x => x.permitted_td_ft]]) +
    `<h4>Notes</h4><ul class="small">${d.notes.map(n => `<li>${esc(new Date(n.at * 1000).toISOString().slice(0, 16).replace('T', ' '))}: ${esc(n.text)}</li>`).join('') || '<li class="muted">none yet</li>'}</ul>
     <div class="row"><input id="alNote${id}" placeholder="a note: a research task, a call made, a follow-up" style="flex:1"><button id="alNoteB${id}">Add</button></div>
     <p class="muted small">${esc(e.is_not)}. Records: ${esc((e.records || {}).store || '')}, retrieved ${esc((e.records || {}).retrieved || '')}.</p>`;
  $$('[data-sel]', box).forEach(a => a.onclick = ev => { ev.preventDefault(); showView('viewer'); select(+a.dataset.sel); });
  $('#alNoteB' + id).onclick = async () => {
    const t = $('#alNote' + id).value.trim(); if (!t) return;
    const r2 = await fetch(`${API}/alerts/${id}/note`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: t }) });
    if (r2.ok) { delete box.dataset.open; openAlert(id, relist); }
  };
}

// --------------------------------------------------------------------------------------------- activity ---
const ART_KIND = { permits: 'Permits', completions: 'Completions', water_demand: 'Water demand' };
const FACT_HOW = { count: 'counted', min: 'the least of', max: 'the most of', count_with: 'counted where on file:', count_positive: 'counted where above nought:',
  sum: 'summed:', distance_mi: 'the pad\'s centre to the property\'s, in miles', bearing: 'the compass point from the property', p5: 'operator numbers on the wells\' own reports',
  units: 'landing units inferred against the filed tops', own_count: 'wells reporting their own production', own_liquids: 'their own oil and condensate to date',
  water_bbl: 'FracFocus base water, summed, in barrels', water_estimate: 'the comparables\' intensity times each lateral', comparables: 'disclosed completions in the scene',
  own_first: 'the first month of their own production', older_permits: 'older open permits left out' };
// ---------------------------------------------------------------------------------- development corridors ---
const INV_COLOR = '#ff4fd8';
function buildInventory() {
  groups.inventory.traverse(o => { o.geometry && o.geometry.dispose(); o.material && o.material.dispose(); }); groups.inventory.clear();
  const r = state.inventory; if (!r) return;
  for (const c of r.corridors) {
    const z = c.unit_top_subsea_ft, z0 = z[0] ?? z[1] ?? z[2], z1 = z[2] ?? z[1] ?? z[0];
    if (z0 === null || z0 === undefined) continue;
    const g = new THREE.BufferGeometry().setFromPoints([W(c.ends[0][0], c.ends[0][1], z0), W(c.ends[1][0], c.ends[1][1], z1)]);
    const l = new THREE.Line(g, new THREE.LineDashedMaterial({ color: INV_COLOR, dashSize: 220, gapSize: 160, linewidth: 2 }));
    l.computeLineDistances(); l.userData.corridor = c.id; groups.inventory.add(l);
  }
}
async function inventoryView(el) {
  const sc = state.sc, units = Object.keys((sc.formations || {}).surfaces || {});
  const def = (state.invUnit && units.includes(state.invUnit)) ? state.invUnit : units.includes('Spraberry') ? 'Spraberry' : units[0];
  el.innerHTML = `<h2>Development corridors, research only</h2>
    <p class="note"><b>Hypothetical.</b> Room in plan for parallel laterals in one landing unit inside the property's survey polygon, at a spacing and orientation you state, kept your buffer from its edge and your clearance from the unit's existing laterals and permits. Room between wells is not evidence of reserves, of drillable inventory, of a right to drill or of a permit, and nothing here is a drilling design. Lease-line and between-well rules (a field's own rules, or the Commission's Statewide Rule 37) are not read here: the buffer and the spacing are yours. Leave a box empty to read it from the unit's existing laterals.</p>
    <form id="invForm" class="row artools">
      <label>Unit <select id="invUnit">${units.map(u => `<option ${u === def ? 'selected' : ''}>${esc(u)}</option>`).join('')}</select></label>
      <label>Lateral, ft <input id="invLat" type="number" min="2000" max="20000" step="100" value="10000"></label>
      <label>Least, ft <input id="invMin" type="number" min="1000" max="20000" step="100" value="5000"></label>
      <label>Azimuth, degrees <input id="invAz" type="number" min="0" max="180" step="1" placeholder="existing"></label>
      <label>Spacing, ft <input id="invSp" type="number" min="200" max="5000" step="10" placeholder="existing"></label>
      <label>Buffer, ft <input id="invBuf" type="number" min="0" max="3000" step="10" value="0"></label>
      <label>Clearance, ft <input id="invCl" type="number" min="0" max="5000" step="10" placeholder="the spacing"></label>
      <label><input id="invPerm" type="checkbox" checked> Count permits whose unit is not read</label>
      <button type="submit">Find room</button></form>
    <div id="invOut" class="muted">Reading…</div>`;
  const val = s => $(s).value === '' ? null : +$(s).value;
  const body = () => ({ pid: PID, radius_mi: RADIUS ? +RADIUS : null, unit: $('#invUnit').value, lateral_ft: val('#invLat'), min_lateral_ft: val('#invMin'),
    azimuth_deg: val('#invAz'), spacing_ft: val('#invSp'), buffer_ft: val('#invBuf'), clearance_ft: val('#invCl'), exclude_unread_permits: $('#invPerm').checked });
  const run = async () => {
    state.invUnit = $('#invUnit').value;
    const r = await fetch(`${API}/inventory`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body()) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { $('#invOut').innerHTML = `<p class="note">${esc(d.detail || r.statusText)}</p>`; state.inventory = null; buildInventory(); legend(); return; }
    state.inventory = d; buildInventory(); legend();
    const i = d.inputs, a = d.area, e = d.existing, why = {};
    d.set_aside.forEach(s => { const k = s.why.replace(/ \(.*\)$/, ''); why[k] = (why[k] || 0) + 1; });
    const depth = c => { const v = c.unit_top_depth_ft.filter(x => x !== null); return v.length ? `${fmt(Math.min(...v))} to ${fmt(Math.max(...v))}` : 'not interpolated here'; };
    $('#invOut').innerHTML = `<p class="note">${esc(d.is_not[0].toUpperCase() + d.is_not.slice(1))}.</p>` +
      table([
        ['Area', `${esc(a.what)}: ${fmt(a.acres, 1)} acres; ${fmt(a.acres_inside_the_buffer, 1)} inside the buffer; ${fmt(a.acres_beyond_half_a_spacing_of_existing, 1)} beyond half a spacing of the unit's laterals and permits. Not held: ${esc(a.not_held)}.`],
        ['Azimuth', `${fmt(i.azimuth_deg, 1)} degrees <span class="muted">${esc(i.sources.azimuth_deg)}</span>`],
        ['Spacing', `${fmt(i.spacing_ft)} ft <span class="muted">${esc(i.sources.spacing_ft)}</span>`],
        ['Clearance', `${fmt(i.clearance_ft)} ft <span class="muted">${esc(i.sources.clearance_ft)}</span>`],
        ['Buffer', `${fmt(i.buffer_ft)} ft <span class="muted">${esc(i.sources.buffer_ft)}</span>`],
        ['The unit now', `${fmt(e.unit_laterals_in_scene)} laterals in the scene, ${fmt(e.crossing_the_area)} crossing the area (${e.per_640_acres_crossing ?? '—'} a 640 acres); ${fmt(e.permits_in_unit)} permits in the unit, ${fmt(e.permits_unit_not_read)} whose unit is not read${e.permits_unit_not_read_counted ? ' (counted)' : ' (not counted)'}`],
        ['Completed by year', Object.entries(e.completed_by_year).map(([y, n]) => `${y}: ${n}`).join(', ') || '—'],
        ['First 12 months a 1,000 ft, own lease', e.first_12_liquids_per_1000_ft.n ? `${fmt(e.first_12_liquids_per_1000_ft.p50)} bbl <span class="muted">(${fmt(e.first_12_liquids_per_1000_ft.p90)} to ${fmt(e.first_12_liquids_per_1000_ft.p10)}, n ${e.first_12_liquids_per_1000_ft.n})</span>` : '—'],
        ['Parent and child classes', Object.entries(e.parent_child).map(([k, n]) => `${esc(k)} ${n}`).join(', ') || '—']],
        [['', x => `<span class="muted">${esc(x[0])}</span>`], ['', x => x[1]]]) +
      `<h3>Corridors kept: ${fmt(d.corridors.length)}</h3>` + (d.corridors.length ? table(d.corridors, [['Corridor', c => c.id], ['Length, ft', c => c.length_ft],
        ['Nearest existing, ft', c => c.nearest_existing_ft ?? 'none'], ['Unit top, ft deep', c => depth(c)]]) : '<p class="muted">No room at these settings.</p>') +
      `<p class="muted small">Set aside: ${Object.entries(why).map(([k, n]) => `${n} ${esc(k)}`).join('; ') || 'none'}.</p>
      <p class="row"><button type="button" id="invShow">Show the corridors in 3D</button><button type="button" id="invMd">The research report (Markdown)</button></p>
      <h3>What the records cannot settle</h3><ul>${d.uncertainties.map(x => `<li><b>${esc(x.what)}</b>: ${esc(x.here)}</li>`).join('')}</ul>
      <p class="muted small">${esc(d.said_as)}.</p>`;
    $('#invShow').onclick = () => showView('viewer');
    $('#invMd').onclick = async () => {
      const rr = await fetch(`${API}/inventory`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ ...body(), format: 'md' }) });
      const blob = new Blob([await rr.text()], { type: 'text/markdown' }), a2 = document.createElement('a');
      a2.href = URL.createObjectURL(blob); a2.download = `corridors-${$('#invUnit').value.replace(/\W+/g, '-').toLowerCase()}.md`; a2.click(); setTimeout(() => URL.revokeObjectURL(a2.href), 2000);
    };
  };
  $('#invForm').onsubmit = e => { e.preventDefault(); run(); };
  await run();
}
// ------------------------------------------------------------------------------------------- the screen ---
const SCR_NUM = ['min_lateral_ft', 'min_tvd_ft', 'max_tvd_ft', 'min_cum_oil_bbl', 'min_water_gal', 'max_from_property_ft', 'max_from_pipeline_ft'];
async function screenView(el) {
  const sc = state.sc, units = [...new Set(sc.wells.map(w => (w.landing || {}).unit).filter(Boolean))].sort();
  const plays = [...new Set(sc.wells.map(w => w.play).filter(Boolean))].sort(), hasArea = (state.area || []).length >= 3;
  el.innerHTML = `<h2>Screen the wells</h2>
    <p class="muted">Every filter is a field the records hold: a well without the figure a filter needs is left out, never counted as nought. Operators are their Commission (P-5) numbers, never names. Click an API number to select the well in 3D.</p>
    <form id="scrForm" class="row artools scrform">
      <label>Landing unit <select name="unit"><option value="">any</option>${units.map(u => `<option>${esc(u)}</option>`).join('')}</select></label>
      <label>Class <select name="class"><option value="">any</option><option>A</option><option>B</option><option>C</option><option>D</option></select></label>
      <label>Profile <select name="horizontal"><option value="">any</option><option value="true">horizontal</option><option value="false">vertical</option></select></label>
      <label>Status <select name="status"><option value="">any</option><option value="producing">producing</option><option value="shut in">shut in</option><option value="plugged">plugged</option><option value="permitted">permitted, no completion on file</option><option value="no production">no production on file</option></select></label>
      <label>Operator (P-5) <input name="operator" list="scrOps" inputmode="numeric" placeholder="six digits"></label><datalist id="scrOps">${(state.opNos || []).map(([n]) => `<option value="${esc(n)}">`).join('')}</datalist>
      <label>County code <input name="county" inputmode="numeric" placeholder="317"></label>
      <label>Play <select name="play"><option value="">any</option>${plays.map(p => `<option>${esc(p)}</option>`).join('')}</select></label>
      <label>API contains <input name="api" inputmode="numeric" placeholder="digits"></label>
      <label>Lease (Commission id) <input name="lease" placeholder="O-10-nnnnnn"></label>
      <label>Field number <input name="field" inputmode="numeric" placeholder="8 digits, or the first 5"></label>
      <label>Section <input name="section" size="4"></label><label>Block <input name="block" size="6"></label><label>Abstract <input name="abstract" size="6" placeholder="number"></label>
      <label>Permitted since <input name="permitted_since" type="date"></label>
      <label>Completed since <input name="completed_since" type="date"></label>
      <label>Least lateral, ft <input name="min_lateral_ft" type="number" min="0" step="100"></label>
      <label>Depth from, ft <input name="min_tvd_ft" type="number" min="0" step="100"></label>
      <label>to, ft <input name="max_tvd_ft" type="number" min="0" step="100"></label>
      <label>Least oil to date, bbl <input name="min_cum_oil_bbl" type="number" min="0" step="1000"></label>
      <label>Least water, gal <input name="min_water_gal" type="number" min="0" step="100000"></label>
      <label>Within ft of the property <input name="max_from_property_ft" type="number" min="0" step="100"></label>
      <label title="From the well's surface location to the nearest line in service on the Commission's pipeline layer, where the area's read reaches; a map-scale drawing">Within ft of a pipeline in service <input name="max_from_pipeline_ft" type="number" min="0" step="100"></label>
      <label>carrying <select name="pipeline_commodity"><option value="">any commodity</option><option value="natural gas">natural gas</option><option value="crude oil">crude oil</option><option value="highly volatile liquid">highly volatile liquid</option></select></label>
      <label><input name="in_area" type="checkbox" ${hasArea ? '' : 'disabled'}> Only in the drawn area ${hasArea ? `(${fmt(areaAcres(), 0)} acres)` : '(draw one with Area in 3D)'}</label>
      <label>Sort <select name="sort"><option value="">as listed</option><option value="-cum_oil">oil to date, most first</option><option value="-lateral">lateral, longest first</option><option value="-completed">completed, latest first</option><option value="-water">water, most first</option></select></label>
      <button type="submit">Screen</button></form>
    <p class="row"><button type="button" id="scrShow">Show only these in 3D</button><button type="button" id="scrAll">Show every well</button><button type="button" id="scrCsv">CSV</button>
      <label>Save as <input id="scrName" placeholder="a name"></label><button type="button" id="scrSave">Save this screen</button><span id="scrMsg" class="muted"></span></p>
    <div id="scrOut" class="muted">Reading…</div>
    <h3>Saved screens</h3><div id="scrSaved" class="muted">Reading…</div>`;
  const body = () => {
    const fd = new FormData($('#scrForm')), f = {};
    for (const [k, v] of fd.entries()) { if (v === '' || k === 'in_area') continue; f[k] = SCR_NUM.includes(k) ? +v : k === 'horizontal' ? v === 'true' : v; }
    const b = { pid: PID, radius_mi: RADIUS ? +RADIUS : null, filters: f };
    if (fd.get('in_area') && (state.area || []).length >= 3) b.polygon = state.area;
    return b;
  };
  const post = (url, b) => fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) });
  let last = null;
  const run = async () => {
    const r = await post(`${API}/screen`, body()); const d = await r.json().catch(() => ({}));
    if (!r.ok) { $('#scrOut').innerHTML = `<p class="note">${esc(d.detail || r.statusText)}</p>`; last = null; return; }
    last = d;
    const idx = new Map(sc.wells.map((w, i) => [w.api, i]));
    $('#scrOut').innerHTML = `<p><b>${fmt(d.count)}</b> well${d.count === 1 ? '' : 's'}${d.count > d.wells.length ? ` (the first ${fmt(d.wells.length)} listed)` : ''}.</p>` + (d.notes.length ? `<p class="muted small">${d.notes.map(esc).join(' · ')}</p>` : '') +
      table(d.wells, [['API', r2 => `<a href="#" data-sel="${idx.get(r2.api)}">${esc(r2.api)}</a>`], ['Class', r2 => r2.class], ['Status', r2 => esc(r2.status || '')], ['Landing', r2 => esc(r2.landing || '')],
        ['Operator (P-5)', r2 => r2.operator_no ? `<code>${esc(r2.operator_no)}</code>` : '—'], ['Lease', r2 => (r2.lease_ids || []).length ? `<code>${esc(r2.lease_ids.join(' '))}</code>` : '—'], ['Surface tract', r2 => r2.surface_tract ? esc(`Sec ${r2.surface_tract.section} · Blk ${r2.surface_tract.block} · A-${r2.surface_tract.abstract}`) : '—'], ['Permitted', r2 => esc(r2.permit_issued || '')], ['Completed', r2 => esc(r2.completed || '')],
        ['Lateral, ft', r2 => r2.lateral_ft], ['Under the property, ft', r2 => r2.under_property_ft], ['Depth, ft', r2 => r2.depth_ft], ['Nearest pipeline in service, ft', r2 => r2.nearest_pipeline_ft], ['Oil to date, bbl', r2 => r2.cum_oil_bbl === null || r2.cum_oil_bbl === undefined ? '—' : `${fmt(r2.cum_oil_bbl)} <span class="muted">${esc(r2.production_basis || '')}</span>`], ['Water, gal', r2 => r2.water_gal]]);
    $$('[data-sel]', $('#scrOut')).forEach(a => a.onclick = e => { e.preventDefault(); showView('viewer'); select(+a.dataset.sel); });
  };
  const saved = async () => {
    const r = await fetch(`${API}/screens`); if (!r.ok) { $('#scrSaved').textContent = 'Saved screens are not available here.'; return; }
    const d = await r.json();
    $('#scrSaved').innerHTML = d.screens.length ? `<p class="muted small">${esc(d.said_as)}.</p>` + table(d.screens, [['Name', s => esc(s.name)], ['Wells now', s => s.count],
      ['Entered since seen', s => s.entered.length ? `<b>${s.entered.length}</b> <span class="muted">${esc(s.entered.slice(0, 4).join(', '))}${s.entered.length > 4 ? '…' : ''}</span>` : '0'],
      ['Left since seen', s => s.left.length ? `<b>${s.left.length}</b>` : '0'],
      ['', s => `<button type="button" data-sshow="${s.id}">Show in 3D</button> <button type="button" data-sseen="${s.id}">Mark seen</button> <button type="button" data-srm="${s.id}">Remove</button>`]]) : '<p class="muted small">No screen saved in this workspace yet.</p>';
    const byId = new Map(d.screens.map(s => [String(s.id), s]));
    $$('[data-sshow]', $('#scrSaved')).forEach(bt => bt.onclick = async () => { const s = byId.get(bt.dataset.sshow); const rr = await post(`${API}/screen`, { pid: s.pid, ...s.body, limit: 1 }); const dd = await rr.json(); state.filters = { ...state.filters, only: new Set(dd.apis) }; buildWells(); showView('viewer'); flash(`${s.name}: ${fmt(dd.count)} well${dd.count === 1 ? '' : 's'} shown${state.secAz !== '' ? '; a section is on, so only its corridor is drawn' : ''}.`); });
    $$('[data-sseen]', $('#scrSaved')).forEach(bt => bt.onclick = async () => { await post(`${API}/screens/${bt.dataset.sseen}/seen`, {}); saved(); });
    $$('[data-srm]', $('#scrSaved')).forEach(bt => bt.onclick = async () => { await post(`${API}/screens/${bt.dataset.srm}/remove`, {}); saved(); });
  };
  $('#scrForm').onsubmit = e => { e.preventDefault(); run(); };
  $('#scrShow').onclick = () => { if (!last) return; state.filters = { ...state.filters, only: new Set(last.apis) }; buildWells(); showView('viewer'); flash(`${fmt(last.count)} screened well${last.count === 1 ? '' : 's'} shown${state.secAz !== '' ? '; a section is on, so only its corridor is drawn' : ''}; Show every well in the Wells tab brings the rest back.`); };
  $('#scrAll').onclick = () => { const f = { ...state.filters }; delete f.only; state.filters = f; buildWells(); $('#scrMsg').textContent = 'Every well shown.'; };
  $('#scrCsv').onclick = async () => {
    const rr = await post(`${API}/screen`, { ...body(), fmt: 'csv', limit: 5000 }); const blob = new Blob([await rr.text()], { type: 'text/csv' }), a2 = document.createElement('a');
    a2.href = URL.createObjectURL(blob); a2.download = 'screen.csv'; a2.click(); setTimeout(() => URL.revokeObjectURL(a2.href), 2000);
  };
  $('#scrSave').onclick = async () => {
    const name = $('#scrName').value.trim(); if (!name) { $('#scrMsg').textContent = 'Give the screen a name.'; return; }
    const rr = await post(`${API}/screens`, { ...body(), name }); const dd = await rr.json().catch(() => ({}));
    $('#scrMsg').textContent = rr.ok ? `Saved: ${fmt(dd.count)} wells.` : (dd.detail || rr.statusText); saved();
  };
  await run(); await saved();
}
async function renderNotices() {
  const el = $('#ntBox'); if (!el) return;
  const r = await fetch(`${API}/notices`); const d = await r.json().catch(() => ({}));
  if (!r.ok) { el.innerHTML = ''; return; }
  el.innerHTML = `<div class="arhead"><h3>Notices <span class="muted small">${fmt(d.unread)} unread</span></h3><button type="button" id="ntSweep">Check what this workspace follows now</button></div>
    <p class="muted small">${esc(d.said_as)} Provider: ${esc(d.provider)}.</p>` + (d.notices.length ? `<ul class="ntlist">${d.notices.slice(0, 30).map(n => `<li class="${n.read_at ? 'muted' : ''}" data-nid="${n.id}"><span class="pill">${esc(n.kind)}</span> ${esc(n.summary)} <span class="muted small">${esc(new Date(n.at * 1000).toISOString().slice(0, 16).replace('T', ' '))} UTC · ${esc(n.status)}</span>${n.read_at ? '' : ` <button type="button" data-nread="${n.id}">Mark read</button>`}</li>`).join('')}</ul>` : '<p class="muted small">No notice yet: follow an operator number or save a water supply, then check.</p>');
  $('#ntSweep').onclick = async () => {
    $('#ntSweep').disabled = true; $('#ntSweep').textContent = 'Checking…';
    const rr = await fetch(`${API}/sweep`, { method: 'POST' }); const dd = await rr.json().catch(() => ({}));
    await renderNotices();
    const pl = (n, one, many) => `${fmt(n)} ${n === 1 ? one : (many || one + 's')}`;
    const m = $('#arMsg'); if (m) m.textContent = rr.ok ? `Checked ${pl(dd.checked.operators, 'operator number')}, ${pl(dd.checked.alerts, 'supply', 'supplies')} and ${pl(dd.checked.properties, 'property', 'properties')}: ${pl(dd.new.length, 'new notice')}.` : (dd.detail || rr.statusText);
  };
  $$('[data-nread]', el).forEach(b => b.onclick = async () => { await fetch(`${API}/notices/${b.dataset.nread}/read`, { method: 'POST' }); renderNotices(); });
}
async function activityView(el) {
  el.innerHTML = `<h2>Activity</h2>
    <p class="note"><b>Drafts from the records, held for review.</b> Each article is set from fixed sentences; every figure in it is a fact worked out from the wells it names, and is worked out again before an administrator can approve it. Operators appear only as Commission numbers. Approval keeps an article in this workspace: nothing here is published, sent or posted.</p>
    <form id="arGen" class="row artools"><label>New since <input id="arSince" type="date"></label><button type="submit">Generate drafts from the records</button>
      <label>Show <select id="arStatus"><option value="">all but superseded</option><option value="draft">drafts</option><option value="approved">approved</option><option value="rejected">rejected</option><option value="superseded">superseded</option></select></label></form>
    <div id="arMsg" class="muted small">&nbsp;</div><div id="ntBox" class="ntbox"></div><div id="arList" class="arlist">Reading…</div>`;
  renderNotices();
  const list = async () => {
    const st = $('#arStatus').value;
    const r = await fetch(`${API}/articles${st ? '?status=' + st : ''}`); const d = await r.json().catch(() => ({}));
    if (!r.ok) { $('#arList').innerHTML = `<p class="note">${esc(d.detail || 'The articles are not available here.')}</p>`; return; }
    const rows = st ? d.articles : d.articles.filter(a => a.status !== 'superseded');
    $('#arList').innerHTML = rows.length ? rows.map(a => `<article class="arcard" data-id="${a.id}">
      <div class="arhead"><span class="pill st-${esc(a.status)}">${esc(a.status)}</span><span class="muted small">${esc(ART_KIND[a.kind] || a.kind)} · revision ${a.revision} · ${a.wells} well${a.wells === 1 ? '' : 's'}</span></div>
      <h3>${esc(a.headline)}</h3><p class="muted">${esc(a.standfirst || '')}</p>
      ${a.corrections ? `<p class="small">Corrected: ${esc(a.corrections.map(c => `${c.fact} was ${JSON.stringify(c.was)}, now ${JSON.stringify(c.now)}`).join('; '))}</p>` : ''}
      <button class="arOpen" data-id="${a.id}">Read it and its facts</button><div class="arBody" id="arBody${a.id}"></div></article>`).join('') : '<p class="muted">No article yet: generate drafts from the records.</p>';
    $$('.arOpen', el).forEach(b => b.onclick = () => openArticle(+b.dataset.id, list));
  };
  $('#arGen').onsubmit = async e => {
    e.preventDefault();
    $('#arMsg').textContent = 'Reading the records…';
    const body = { pid: PID }; if ($('#arSince').value) body.since = $('#arSince').value;
    const r = await fetch(`${API}/articles/generate`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const d = await r.json().catch(() => ({}));
    $('#arMsg').textContent = r.ok ? `Since ${d.since}: ${d.created.length} new, ${d.revised.length} revised, ${d.unchanged.length} unchanged. ${d.said_as}.` : (d.detail || 'Not generated.');
    list();
  };
  $('#arStatus').onchange = list;
  list();
}
async function openArticle(id, relist) {
  const box = $('#arBody' + id);
  if (box.dataset.open) { box.innerHTML = ''; delete box.dataset.open; return; }
  box.dataset.open = '1'; box.innerHTML = '<p class="muted">Working its facts out again…</p>';
  const r = await fetch(`${API}/articles/${id}`); const d = await r.json().catch(() => ({}));
  if (!r.ok) { box.innerHTML = `<p class="note">${esc(d.detail || 'Not available.')}</p>`; return; }
  const b = d.body, ck = d.check || {};
  const facts = Object.values(b.facts).map(f => ({ ...f, now: (ck.differs || []).find(x => x.fact === f.id) }));
  const val = f => typeof f.value === 'number' ? f.value : esc(Array.isArray(f.value) ? f.value.join(', ') : f.value && typeof f.value === 'object' ? Object.entries(f.value).map(([k, n]) => `${k} ${n}`).join(', ') : f.value ?? 'not on file');
  box.innerHTML = b.paragraphs.map(p => `<p>${esc(p)}</p>`).join('') +
    `<p class="${ck.ok ? 'ok' : 'note'} small"><b>${ck.ok ? `All ${ck.facts_checked} facts hold against the current records.` : 'A fact no longer holds:'}</b> ${ck.ok ? '' : esc((ck.differs || []).map(x => `${x.fact} was ${JSON.stringify(x.was)}, now ${JSON.stringify(x.now)}`).join('; ') || ck.why || 'its sentences differ')}</p>` +
    '<h4>Its facts</h4>' + table(facts, [['Fact', f => esc(f.id.replace(/_/g, ' '))], ['Value', val],
      ['Worked out as', f => esc(`${FACT_HOW[f.how] || f.how}${f.field ? ' ' + f.field : ''}${f.round ? `, to the nearest ${f.round}` : ''}`)], ['Now', f => f.now ? `<b>${esc(JSON.stringify(f.now.now))}</b>` : 'holds']]) +
    `<h4>The wells</h4><p class="small">${b.wells.map(a => { const i = state.sc.wells.findIndex(w => w.api === a); return i >= 0 ? `<a href="#" data-sel="${i}">${esc(a)}</a>` : esc(a); }).join(', ')}</p>` +
    `<h4>Where to check it</h4><ul class="small">${(b.sources || []).map(s => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)}</a> <span class="muted">${esc(s.how || '')}</span></li>`).join('')}</ul>` +
    `<h4>Limits</h4><ul class="small">${b.limitations.map(l => `<li>${esc(l)}</li>`).join('')}</ul><p class="muted small">${esc(b.is_not)}. From the store ${esc(b.store || '')}.</p>` +
    (d.status === 'draft' ? `<div class="row"><input id="arNote${id}" placeholder="a note for the decision" style="flex:1"><button data-dec="approve">Approve</button><button data-dec="reject">Reject</button></div><div id="arDec${id}" class="small"></div>` : `<p class="small muted">${esc(d.status)}${d.decision_note ? ': ' + esc(d.decision_note) : ''}</p>`);
  $$('[data-sel]', box).forEach(a => a.onclick = e => { e.preventDefault(); showView('viewer'); select(+a.dataset.sel); });
  $$('[data-dec]', box).forEach(btn => btn.onclick = async () => {
    const r2 = await fetch(`${API}/articles/${id}/decision`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision: btn.dataset.dec, note: $('#arNote' + id).value || null }) });
    const j = await r2.json().catch(() => ({}));
    if (!r2.ok) { $('#arDec' + id).textContent = j.detail || 'Refused.'; return; }
    flash(`Article ${id} ${j.status}. It stays in this workspace.`); relist();
  });
}

// -------------------------------------------------------------------------------------------- economics ---
const ECON_LABEL = { oil_price_usd_bbl: 'Oil price', oil_diff_usd_bbl: 'Oil differential', gas_price_usd_mcf: 'Gas price', gas_diff_usd_mcf: 'Gas differential',
  gor_scf_bbl: 'Gas-oil ratio', volume_multiplier: 'Volume multiplier', royalty: 'Royalty burden', override: 'Override burden', working_interest: 'Working interest',
  decimal: "Royalty owner's decimal", oil_tax: 'Oil production tax', gas_tax: 'Gas production tax', ad_valorem: 'Ad valorem', opex_usd_month: 'Operating cost a month',
  opex_usd_boe: 'Operating cost a boe', oil_transport_usd_bbl: 'Oil transport', gas_gathering_usd_mcf: 'Gas gathering', capex_usd: 'Development cost (8/8ths)',
  price_paid_usd: 'Price paid', plugging_usd: 'Plugging (8/8ths)', discount_rate: 'Discount rate', price_usd_bbl: 'Price a barrel', share_supplied: 'Share of the demand served',
  supply_bpd: "Source's deliverable rate", delivery_days: 'Delivery window', lift_ft: 'Pumping lift', pump_efficiency: 'Pump efficiency', electricity_usd_kwh: 'Power cost',
  transfer_usd_bbl: 'Transfer', trucking_usd_bbl: 'Trucking', pipeline_miles: 'Pipeline length', pipeline_usd_mile: 'Pipeline a mile', storage_usd: 'Storage built' };
function num4(v) { return v === null || v === undefined ? '—' : Number(v).toLocaleString('en-US', { maximumFractionDigits: 4 }); }
function money(v) { return v === null || v === undefined ? '—' : (v < 0 ? '−$' : '$') + fmt(Math.abs(v)); }
function srcTag(s) { return `<span class="src src-${esc(String(s).split(' ')[0])}">${esc(s)}</span>`; }
function econFields(rows, prefix) {
  return rows.map(r => `<label title="${esc(r.said_as)}">${esc(ECON_LABEL[r.input] || r.input)} <span class="muted">${esc(r.unit)}</span>
    <input id="${prefix}${r.input}" type="number" step="any" min="${r.lowest}" max="${r.highest}" placeholder="${r.default === null ? '' : r.default}" aria-describedby="${prefix}${r.input}_s">
    <span id="${prefix}${r.input}_s" class="small">${srcTag(r.default === null ? r.source : r.source + ': ' + r.default)}</span></label>`).join('');
}
function econRead(rows, prefix) { const o = {}; rows.forEach(r => { const e = $('#' + prefix + r.input); if (e && e.value !== '') o[r.input] = +e.value; }); return o; }
function econCases(lowP, highP) {
  const pick = (a, b) => { const o = {}; if ($(a).value !== '') o.oil_price_usd_bbl = +$(a).value; if ($(b).value !== '') o.gas_price_usd_mcf = +$(b).value; return Object.keys(o).length ? o : null; };
  return { low: pick(lowP[0], lowP[1]), high: pick(highP[0], highP[1]) };
}
function econWellHtml(d) {
  const S = d.scenarios, ks = ['low', 'base', 'high'];
  const row = (label, f) => `<tr><td class="rh">${label}</td>${ks.map(k => `<td class="n">${f(S[k])}</td>`).join('')}</tr>`;
  const vo = d.volumes;
  let h = `<h3>${d.kind === 'well' ? 'Well ' + esc(d.api) : `A new well of ${fmt(vo.lateral_ft)} ft on the type curve`}: ${d.interest === 'royalty' ? 'a royalty, cost-free' : 'the working interest'}</h3>`;
  h += `<p class="muted small">${esc(vo.said_as)}. ${fmt(vo.months)} months, ${fmt(vo.oil_bbl)} bbl of oil and condensate before the multiplier and the economic limit${vo.as_of ? ', from ' + esc(vo.as_of) : ''}; the curve's fit is ${esc(vo.fit_quality || 'not graded')}${vo.bores ? `, from ${vo.bores} bores` : ''}; the curve ends by its ${esc(vo.curve_ended_by)}.</p>`;
  h += `<p class="note small">Examples still in use (replace them with your own): ${esc(d.examples_in_use.map(k => ECON_LABEL[k] || k).join(', ') || 'none')}.</p>`;
  h += '<div class="tw"><table class="econ"><tr><th></th><th>Low</th><th>Base</th><th>High</th></tr>' +
    row('Oil, gas price', s => `$${fmt(s.deck.oil_price_usd_bbl, 2)} · $${fmt(s.deck.gas_price_usd_mcf, 2)}`) +
    row(`Present value at ${fmt(S.base.pv_rate * 100, 1)}%`, s => `<b>${money(s.pv)}</b>`) + row('Undiscounted', s => money(s.undiscounted)) +
    row('Rate of return (IRR)', s => s.irr === null ? '—' : fmt(s.irr * 100, 1) + '%') + row('Payout', s => s.payout_months ? s.payout_months + ' months' : '—') +
    row('Months to the limit', s => `${fmt(s.months)} <span class="muted">${esc(s.ended_by)}</span>`) +
    row('Net oil, bbl', s => fmt(s.totals.net_oil_bbl)) + row('Net gas, Mcf', s => fmt(s.totals.net_gas_mcf)) + row('Net revenue', s => money(s.totals.net_revenue)) +
    row('Taxes and ad valorem', s => money(s.totals.taxes + s.totals.ad_valorem)) + row('Operating costs', s => money(s.totals.operating_costs)) +
    row('Outlay at month 0', s => money(s.outlay)) +
    row('Oil price that repays the outlay', s => s.break_even.for_outlay_usd_bbl === undefined ? '—' : s.break_even.for_outlay_usd_bbl === null ? 'not reached' : '$' + fmt(s.break_even.for_outlay_usd_bbl, 2)) +
    row('Operating break-even, first month', s => s.break_even.operating_usd_bbl === undefined ? '—' : '$' + fmt(s.break_even.operating_usd_bbl, 2)) + '</table></div>';
  h += `<p class="small muted">Low: ${esc(S.low.deck.how)}. High: ${esc(S.high.deck.how)}.</p>`;
  h += '<canvas id="ecChart" class="chart wide" role="img" aria-label="Cumulative net cash flow by month, three cases"></canvas><div id="ecKey"></div><div id="ecHover" class="muted small">&nbsp;</div>';
  const sv = d.sensitivity, mx = Math.max(1, ...sv.rows.map(r => Math.max(Math.abs(r.pv_at_low - sv.base_pv), Math.abs(r.pv_at_high - sv.base_pv))));
  const bar = (v, cls) => `<i class="${cls}" style="left:${50 + Math.min(0, v)}%;width:${Math.abs(v)}%"></i>`;
  h += `<h3>What moves the base present value</h3><p class="muted small">${esc(sv.said_as)}. Base ${money(sv.base_pv)}.</p><div class="tornado">` + sv.rows.map(r =>
    `<div class="trow"><span class="tl">${esc(ECON_LABEL[r.input] || r.input)}</span><span class="tb">${bar((r.pv_at_low - sv.base_pv) / mx * 50, 'lo')}${bar((r.pv_at_high - sv.base_pv) / mx * 50, 'hi')}</span><span class="tv">${money(r.pv_at_low)} · ${money(r.pv_at_high)}</span></div>`).join('') +
    `</div><p class="small muted"><i class="key lo"></i>the input ${fmt(sv.swing * 100)}% lower <i class="key hi"></i>${fmt(sv.swing * 100)}% higher</p>`;
  h += '<h3>The base case by year</h3>' + table(S.base.annual || [], [['Year', r => esc(r.year)], ['Months', r => r.months], ['Oil bbl, 8/8ths', r => r.oil_bbl], ['Gas Mcf, 8/8ths', r => r.gas_mcf],
    ['Net revenue $', r => r.net_revenue], ['Taxes and ad valorem $', r => r.taxes + r.ad_valorem], ['Operating costs $', r => r.operating_costs], ['Net cash flow $', r => r.net_cash_flow], ['Cumulative $', r => r.cumulative_net_cash_flow]]);
  h += '<h3>The inputs</h3>' + table(d.inputs, [['Input', r => esc(ECON_LABEL[r.input] || r.input)], ['Value', r => num4(r.value)],
    ['Unit', r => esc(r.unit)], ['Source', r => srcTag(r.source)], ['What it is', r => esc(r.said_as)]]);
  h += '<h3>How it is worked</h3>' + dl(Object.entries(d.method).map(([k, v]) => [k.replace(/_/g, ' '), esc(v)])) + `<p class="note small">${esc(d.is_not)}.</p>`;
  return h;
}
function econWellChart(d) {
  const S = d.scenarios, cum = s => { let c = -s.outlay; const pts = [[0, c]]; (s.monthly || []).forEach(r => { c += r.net_cash_flow; pts.push([r.t, c]); }); if (s.plugging && pts.length > 1) pts[pts.length - 1][1] -= s.plugging; return pts; };
  const lines = [{ name: 'low', color: '#9aa6b4', dash: true, width: 1.2, pts: cum(S.low) }, { name: 'base', color: '#f2b33d', pts: cum(S.base) }, { name: 'high', color: '#38c6d9', dash: true, width: 1.2, pts: cum(S.high) }];
  drawChart($('#ecChart'), lines, { months: true, xlabel: 'months from month 0, cumulative net cash flow, undiscounted ($)', empty: 'no month covers its costs' });
  $('#ecKey').innerHTML = chartLegend(lines); chartHover($('#ecChart'), $('#ecHover'));
}
function econWaterHtml(d) {
  const C = d.cases, ks = ['low', 'base', 'high'];
  const row = (label, f) => `<tr><td class="rh">${label}</td>${ks.map(k => `<td class="n">${f(C[k])}</td>`).join('')}</tr>`;
  let h = `<h3>Water supply, three demand cases</h3><p class="muted small">Demand: ${esc(d.demand.basis)}${d.demand.permits ? ` (${d.demand.permits} permits, ${d.demand.comparables} comparable completions)` : ''}.</p>`;
  h += `<p class="note small">Examples still in use (replace them with your own): ${esc(d.examples_in_use.map(k => ECON_LABEL[k] || k).join(', ') || 'none')}.</p>`;
  h += '<div class="tw"><table class="econ"><tr><th></th><th>Low demand</th><th>Median</th><th>High demand</th></tr>' +
    row('Demand, bbl', c => fmt(c.demand_bbl)) + row('Served, bbl', c => `${fmt(c.served_bbl)} <span class="muted">${esc(c.limited_by)}</span>`) +
    row('Gross revenue', c => `<b>${money(c.gross_revenue)}</b>`) + row('Energy', c => `${money(c.energy_cost)} <span class="muted">${fmt(c.energy_kwh_per_bbl, 3)} kWh/bbl</span>`) +
    row('Transfer', c => money(c.transfer_cost)) + row('Trucking', c => money(c.trucking_cost)) + row('Operating expense', c => money(c.operating_expense)) +
    row('Capital', c => money(c.capital)) + row('Net cash flow, undiscounted', c => `<b>${money(c.net_cash_flow)}</b>`) +
    row('Break-even price a barrel', c => c.break_even_price_usd_bbl === null ? '—' : '$' + fmt(c.break_even_price_usd_bbl, 3)) +
    row('Break-even volume', c => c.break_even_volume_bbl === null ? esc(c.break_even_volume_said_as || '—') : fmt(c.break_even_volume_bbl) + ' bbl') + '</table></div>';
  if (C.base.capacity_said_as) h += `<p class="note small">${esc(C.base.capacity_said_as)}.</p>`;
  h += '<h3>The inputs</h3>' + table(d.inputs, [['Input', r => esc(ECON_LABEL[r.input] || r.input)], ['Value', r => num4(r.value)],
    ['Unit', r => esc(r.unit)], ['Source', r => srcTag(r.source)], ['What it is', r => esc(r.said_as)]]);
  h += '<h3>How it is worked</h3>' + dl(Object.entries(d.method).map(([k, v]) => [k.replace(/_/g, ' '), esc(v)])) + `<p class="note small">${esc(d.is_not)}.</p>`;
  return h;
}
async function economicsView(el) {
  const sc = state.sc;
  el.innerHTML = '<h2>Economics</h2><p class="muted">Reading the inputs…</p>';
  if (!state.econSpec) {
    const r = await fetch(`${API}/economics/inputs`);
    if (!r.ok) { el.innerHTML = '<h2>Economics</h2><p class="note">The economics are not available here.</p>'; return; }
    state.econSpec = await r.json();
  }
  const spec = state.econSpec;
  const fitted = sc.wells.filter(w => mon(w).basis === 'well' && mon(w).decline && mon(w).decline.quality !== 'weak' && mon(w).decline.months_forecast !== 0);
  const cur = state.selected !== null ? sc.wells[state.selected] : null;
  const units = [...new Set(sc.wells.map(w => (w.landing || {}).unit).filter(Boolean))].sort();
  const mode = state.econMode || (cur && fitted.includes(cur) ? 'well' : 'typecurve');
  el.innerHTML = `<h2>Economics</h2>
    <p class="note"><b>A research scenario on stated assumptions.</b> ${esc(spec.is_not)}. Each input says where it comes from: ${srcTag('stated')} by you, an ${srcTag('example')} placeholder to replace, ${srcTag('statute')} (cited), or this area's ${srcTag('records')}. A well's volumes are its fitted decline curve's, a research estimate and not reserves.</p>
    <div class="row econmode" role="radiogroup" aria-label="What to price">
      <label><input type="radio" name="emode" value="well"${mode === 'well' ? ' checked' : ''}> A well on production</label>
      <label><input type="radio" name="emode" value="typecurve"${mode === 'typecurve' ? ' checked' : ''}> A new well on the area's type curve</label>
      <label><input type="radio" name="emode" value="water"${mode === 'water' ? ' checked' : ''}> Water supply</label></div>
    <form id="ecForm" class="svform econform"></form><div id="ecOut"></div>`;
  const q = { pid: PID, radius_mi: RADIUS || null };
  const cases = `<fieldset class="wide cases"><legend>Low and high cases (unstated: the oil and gas prices a quarter below and above the base)</legend>
    <label>Low oil $/bbl <input id="ecLo" type="number" step="any" min="0"></label><label>Low gas $/Mcf <input id="ecLoG" type="number" step="any" min="0"></label>
    <label>High oil $/bbl <input id="ecHi" type="number" step="any" min="0"></label><label>High gas $/Mcf <input id="ecHiG" type="number" step="any" min="0"></label></fieldset>`;
  const interest = `<label>Interest <select id="ecInt"><option value="working">working interest</option><option value="royalty">royalty (cost-free; state the decimal)</option></select></label>`;
  const draw = m => {
    state.econMode = m;
    const f = $('#ecForm');
    if (m === 'well') {
      f.innerHTML = fitted.length ? `<label>Well <select id="ecApi">${fitted.map(w => `<option value="${esc(w.api)}"${w === cur ? ' selected' : ''}>${esc(w.api)} · ${esc((w.landing || {}).unit || 'unit not read')} · a ${esc(mon(w).decline.quality)} fit</option>`).join('')}</select></label>${interest}${econFields(spec.well, 'ew_')}${cases}<button type="submit">Price it</button>`
        : '<p class="note wide">No well here reports its own months with a fitted curve that is not weak and still above its rate limit: a shared lease is never fitted. Try a new well on the type curve.</p>';
    } else if (m === 'typecurve') {
      f.innerHTML = `<label>Landing unit <select id="ecUnit"><option value="">any</option>${units.map(u => `<option${u === 'Wolfcamp' ? ' selected' : ''}>${esc(u)}</option>`).join('')}</select></label>
        <label>Completed since <input id="ecSince" type="number" min="1990" max="2100" placeholder="year"></label>
        <label>Completed lateral, ft <input id="ecLat" type="number" min="1000" max="30000" step="any" value="10000" required></label>${interest}${econFields(spec.well, 'ew_')}${cases}<button type="submit">Price it</button>`;
    } else {
      f.innerHTML = `<label>Demand <select id="ecDem"><option value="permits">the permits here with no completion on file</option><option value="lateral">a lateral length and a number of wells</option><option value="stated">a figure I state</option></select></label>
        <label>Lateral ft (lateral) <input id="ecDLat" type="number" min="500" max="30000" step="any" value="10000"></label><label>Wells (lateral) <input id="ecDN" type="number" min="1" max="200" value="1"></label>
        <label>Demand bbl (stated) <input id="ecDBbl" type="number" min="1" step="any"></label>${econFields(spec.water, 'ex_')}
        <fieldset class="wide cases"><legend>Low and high cases: the demand's own low and high; state a price to change it too</legend><label>Low price $/bbl <input id="ecLo" type="number" step="any" min="0"></label><label>High price $/bbl <input id="ecHi" type="number" step="any" min="0"></label></fieldset><button type="submit">Work it out</button>`;
    }
    $('#ecOut').innerHTML = '';
    f.onsubmit = async e => {
      e.preventDefault();
      let url, body;
      if (m === 'water') {
        const dem = { from: $('#ecDem').value };
        if (dem.from === 'lateral') { dem.lateral_ft = +$('#ecDLat').value; dem.wells = +$('#ecDN').value; }
        if (dem.from === 'stated') dem.bbl = +$('#ecDBbl').value;
        const lo = $('#ecLo').value !== '' ? { price_usd_bbl: +$('#ecLo').value } : null, hi = $('#ecHi').value !== '' ? { price_usd_bbl: +$('#ecHi').value } : null;
        url = `${API}/economics/water`; body = { ...q, demand: dem, inputs: econRead(spec.water, 'ex_'), low: lo, high: hi };
      } else {
        const c = econCases(['#ecLo', '#ecLoG'], ['#ecHi', '#ecHiG']);
        body = { ...q, interest: $('#ecInt').value, inputs: econRead(spec.well, 'ew_'), low: c.low, high: c.high, monthly: true };
        if (m === 'well') { url = `${API}/economics/well`; body.api = $('#ecApi').value; }
        else { url = `${API}/economics/typecurve`; body.lateral_ft = +$('#ecLat').value; body.unit = $('#ecUnit').value || null; body.since = $('#ecSince').value || null; }
      }
      $('#ecOut').innerHTML = '<p class="muted">Working it out…</p>';
      const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { $('#ecOut').innerHTML = `<p class="note"><b>Not worked out:</b> ${esc(d.detail || r.statusText)}</p>`; return; }
      state.econLast = d;
      if (m === 'water') $('#ecOut').innerHTML = econWaterHtml(d);
      else { $('#ecOut').innerHTML = econWellHtml(d); econWellChart(d); }
    };
  };
  $$('input[name=emode]', el).forEach(i => i.onchange = () => draw(i.value));
  draw(mode);
}

// ---------------------------------------------------------------------------------------------- stories ---
function stories() {
  const sc = state.sc, c = sc.counts, r = state.dateRange || ['', ''];
  const under = sc.wells.filter(w => (w.relation.path_under_property_plan_ft || 0) > 0 && w.class !== 'D');
  const firstH = sc.wells.filter(w => w.horizontal && w.dates.completed).map(w => w.dates.completed).sort()[0];
  const vert = sc.wells.filter(w => !w.horizontal && w.dates.completed).map(w => w.dates.completed).sort();
  const ac = (sc.property || {}).acreage || {};
  const units = {};
  sc.wells.filter(w => w.horizontal && w.class !== 'D' && (w.landing || {}).unit).forEach(w => { units[w.landing.unit] = (units[w.landing.unit] || 0) + 1; });
  const ranked = Object.entries(units).sort((a, b) => b[1] - a[1]), wws = (sc.water || {}).wells || [];
  return [{ title: (sc.property && sc.property.dossier && sc.property.dossier.title) || 'This place', steps: [
    { text: `The land. ${(sc.boundaries || []).map(b => `The ${b.kind} polygon holds ${fmt(b.acres, 1)} acres`).join('; ')}${ac.roll_acres_total ? `; the appraisal roll's accounts total ${fmt(ac.roll_acres_total, 2)} and the parcel layer draws ${fmt((ac.drawn_acres_distinct || [])[0], 1)}` : ''}.`, view: 'top', color: 'class', time: 1000 },
    { text: `The vertical era. ${vert.length} vertical holes in the scene were completed between ${esc((vert[0] || '').slice(0, 4))} and ${esc((vert[vert.length - 1] || '').slice(0, 4))}, each drawn straight down to its total depth.`, view: 'iso', color: 'year', time: firstH ? Math.round(1000 * (Date.parse(firstH) - Date.parse(r[0])) / (Date.parse(r[1]) - Date.parse(r[0]))) - 5 : 400 },
    { text: `Horizontal development. The first horizontal in the scene was completed ${esc(firstH || 'on no date held')}; ${c.horizontal} horizontals are in the scene now.`, view: 'iso', color: 'year', time: 1000 },
    { text: `Under the land. ${under.length} drilled paths pass under the property; their landings, read against the filed formation tops, are coloured here. A path under the land is not an interest in it.`, view: 'east', color: 'landing', time: 1000, layers: { curtain: true } },
    { text: `Completion water. Each horizontal's reported FracFocus water per perforated foot; and the water wells' depths and screens near the surface, from the drillers' reports.`, view: 'shallow', color: 'intensity', time: 1000 },
  ] }, { title: 'Stacked pay: the benches under the land', steps: [
    { text: `The benches. The drilled horizontals in the scene land in ${ranked.length} unit${ranked.length === 1 ? '' : 's'}: ${ranked.map(([u, n]) => `${esc(u)} ${n}`).join(', ') || 'none read'}. Each landing is read against the formation tops filed nearby: an inference, not a log pick.`, view: 'east', color: 'landing', time: 1000 },
    { text: `From the south, the laterals of each bench run side by side. The tops drawn are interpolated from filed picks; each one's cross-validated error is beside it in the layer list.`, view: 'north', color: 'landing', time: 1000 },
  ] }, { title: 'Water round the property', steps: [
    { text: `Completion water. Each horizontal's water per perforated foot as reported to FracFocus: reported figures, coloured, never estimates.`, view: 'iso', color: 'intensity', time: 1000 },
    { text: `Groundwater. ${wws.length} water well${wws.length === 1 ? '' : 's'} from the drillers' reports in the scene, drawn to their depths with their screens and levels. Nearness proves nothing about supply or connection.`, view: 'shallow', color: 'intensity', time: 1000, layers: { water: true } },
    { text: `Disposal. ${state.uic ? `${state.uic.wells.length} injection or disposal well${state.uic.wells.length === 1 ? '' : 's'}` : 'The injection and disposal wells'} held round the property (UIC), each permitted interval drawn below the ground: a permit, not what was injected.`, view: 'east', color: 'class', time: 1000, layers: { uic: true } },
    { text: `Protection. Each well's protection depth from the Groundwater Advisory Unit's letters (blue) and its surface shoe from the casing store (amber), on its own path. Figures side by side, never a finding about a well.`, view: 'shallow', color: 'class', time: 1000, layers: { uic: false, prot: true } },
  ] }];
}
function storiesHtml() {
  const s = stories(), saved = savedViews();
  return '<h2>Stories</h2><p class="muted">Guided views built from this scene\'s own records: every figure in a step is the scene\'s.</p>' +
    s.map((st, i) => `<p><button data-story="${i}">Play: ${esc(st.title)}</button> ${st.steps.length} steps</p>`).join('') + userStoriesHtml() +
    '<h2>Saved views (this browser)</h2>' + (saved.length ? saved.map((v, i) => `<p><button data-saved="${i}">${esc(v.name)}</button> <span class="muted">${esc(v.at)}</span></p>`).join('') : '<p class="muted">None yet: "Save view" on the viewer keeps one here.</p>');
}
let story = null;
function playStory(i) { story = { s: stories()[i], k: 0 }; storyStep(); }
function storyStep() {
  if (!story) return;
  const st = story.s.steps[story.k], b = $('#banner');
  if (st.user) restore(st.view, 1200);
  else {
    if (st.layers) for (const [k, v] of Object.entries(st.layers)) { state.layers[k] = v; const cb = $(`[data-layer="${k}"]`); if (cb) cb.checked = v; }
    if (st.layers && st.layers.uic) { if (!state.uic) loadUic(); else if (!groups.uic.children.length) buildUic(); }
    if (st.layers && st.layers.prot && state.prot === undefined) loadProtection();
    applyLayers(); state.colorBy = st.color; $('#colorBy').value = st.color; setTime(st.time); setView(st.view);
  }
  b.hidden = false;
  b.innerHTML = `<b>${esc(story.s.title)}</b> · ${story.k + 1} of ${story.s.steps.length}<br>${st.user ? esc(st.text) : st.text}<br><button id="sPrev">Back</button> <button id="sNext">${story.k + 1 < story.s.steps.length ? 'Next' : 'Close'}</button>`;
  $('#sPrev').onclick = () => { if (story.k > 0) { story.k--; storyStep(); } };
  $('#sNext').onclick = () => { if (story.k + 1 < story.s.steps.length) { story.k++; storyStep(); } else { story = null; b.hidden = true; } };
}
// ---------------------------------------------------------------------------------------- your stories ---
// A person's own: steps of views with words, kept in the workspace; a story's link opens for its members alone.
function draft() { return state.storyDraft || (state.storyDraft = { id: null, title: '', steps: [] }); }
function userStoriesHtml() {
  const d = draft();
  return `<h2>Your stories (this workspace)</h2><div id="stList" class="muted">Reading…</div>
    <h3>${d.id ? 'Change a story' : 'Make a story'}</h3>
    <p class="muted">Set the view in 3D (the camera, layers, formation tops, colouring, a selected well, the timeline), then add it here as a step with your words. A story keeps views and words only: playing it reads every record again under the player's own plan, and its link opens for members of this workspace alone.</p>
    <form id="stForm" class="artools"><label>Title <input id="stTitle" maxlength="120" value="${esc(d.title)}"></label>
      <label>Words for the next step <textarea id="stText" rows="3" maxlength="1200"></textarea></label>
      <p class="row"><button type="button" id="stAdd">Add the current view as a step</button><button type="submit">Save the story</button><button type="button" id="stNew">Start again</button><span id="stMsg" class="muted"></span></p></form>
    <div id="stSteps"></div>`;
}
function renderDraft() {
  const d = draft(), el = $('#stSteps'); if (!el) return;
  el.innerHTML = d.steps.length ? table(d.steps.map((s, i) => ({ s, i })), [['Step', r => r.i + 1], ['Words', r => esc(r.s.text.length > 90 ? r.s.text.slice(0, 90) + '…' : r.s.text) || '<span class="muted">none</span>'],
    ['', r => `<button type="button" data-sshow="${r.i}">Show</button> <button type="button" data-sup="${r.i}" aria-label="Earlier">▲</button> <button type="button" data-sdown="${r.i}" aria-label="Later">▼</button> <button type="button" data-sdel="${r.i}">Remove</button>`]]) : '<p class="muted small">No step yet.</p>';
  const mv = (i, j) => { if (j < 0 || j >= d.steps.length) return; [d.steps[i], d.steps[j]] = [d.steps[j], d.steps[i]]; renderDraft(); };
  $$('[data-sshow]', el).forEach(b => b.onclick = () => { showView('viewer'); restore(d.steps[+b.dataset.sshow].view, 900); });
  $$('[data-sup]', el).forEach(b => b.onclick = () => mv(+b.dataset.sup, +b.dataset.sup - 1));
  $$('[data-sdown]', el).forEach(b => b.onclick = () => mv(+b.dataset.sdown, +b.dataset.sdown + 1));
  $$('[data-sdel]', el).forEach(b => b.onclick = () => { d.steps.splice(+b.dataset.sdel, 1); renderDraft(); });
}
async function listStories() {
  const el = $('#stList'); if (!el) return;
  const r = await fetch(`${API}/stories?pid=${encodeURIComponent(PID)}`).catch(() => null);
  if (!r || !r.ok) { el.textContent = 'Stories are not kept here.'; return; }
  const d = await r.json();
  el.innerHTML = d.stories.length ? table(d.stories, [['Title', s => esc(s.title)], ['Steps', s => s.steps], ['Changed', s => esc(new Date(s.updated_at * 1000).toISOString().slice(0, 16).replace('T', ' ')) + ' UTC'],
    ['', s => `<button type="button" data-splay="${s.id}">Play</button> <button type="button" data-sedit="${s.id}">Change</button> <button type="button" data-slink="${s.id}">Copy its link</button> <button type="button" data-strm="${s.id}">Remove</button>`]]) : '<p class="muted small">No story kept in this workspace for this property yet.</p>';
  $$('[data-splay]', el).forEach(b => b.onclick = () => openStory(+b.dataset.splay));
  $$('[data-sedit]', el).forEach(b => b.onclick = async () => { const j = await (await fetch(`${API}/stories/${b.dataset.sedit}`)).json(); state.storyDraft = { id: j.id, title: j.title, steps: j.steps }; showView('stories'); });
  $$('[data-slink]', el).forEach(b => b.onclick = () => {
    const link = `${location.origin}${location.pathname}?pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}#story=${b.dataset.slink}`;
    const say = () => { $('#stMsg').textContent = link; };
    try { navigator.clipboard.writeText(link).then(() => { $('#stMsg').textContent = 'Link copied: it opens for members of this workspace.'; }, say); } catch (e) { say(); }
  });
  $$('[data-strm]', el).forEach(b => b.onclick = async () => { const rr = await fetch(`${API}/stories/${b.dataset.strm}/remove`, { method: 'POST' }); if (!rr.ok) $('#stMsg').textContent = (await rr.json().catch(() => ({}))).detail || rr.statusText; listStories(); });
}
function wireStories() {
  const d = draft();
  renderDraft(); listStories();
  $('#stTitle').oninput = e => { d.title = e.target.value; };
  $('#stAdd').onclick = () => {
    if (d.steps.length >= 40) { $('#stMsg').textContent = 'A story has at most 40 steps.'; return; }
    d.steps.push({ view: viewState(), text: $('#stText').value.trim() }); $('#stText').value = ''; renderDraft();
    $('#stMsg').textContent = `Step ${d.steps.length} taken from the current view.`;
  };
  $('#stNew').onclick = () => { state.storyDraft = { id: null, title: '', steps: [] }; showView('stories'); };
  $('#stForm').onsubmit = async e => {
    e.preventDefault();
    const r = await fetch(d.id ? `${API}/stories/${d.id}` : `${API}/stories`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ pid: PID, title: $('#stTitle').value, steps: d.steps }) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { $('#stMsg').textContent = j.detail || r.statusText; return; }
    d.id = j.id; d.title = j.title; $('#stMsg').textContent = `Saved: ${j.title}, ${j.steps.length} step${j.steps.length === 1 ? '' : 's'}.`; listStories();
  };
}
async function openStory(id) {
  const r = await fetch(`${API}/stories/${id}`).catch(() => null);
  if (!r || !r.ok) { flash(r && r.status === 404 ? 'That story is not kept in this workspace.' : 'The story could not be read.'); return; }
  const j = await r.json();
  showView('viewer');
  story = { s: { title: j.title, steps: j.steps.map(x => ({ user: true, view: x.view, text: x.text })) }, k: 0 }; storyStep();
}
function savedViews() { try { return JSON.parse(localStorage.getItem('subsurface.views.' + PID) || '[]'); } catch (e) { return []; } }

// ---------------------------------------------------------------------------------------------- restore ---
function restore(s, ms = 0) {
  if (!s) return;
  if (Array.isArray(s.f)) { for (const u of Object.keys(state.formOn)) state.formOn[u] = s.f.includes(u); $$('#formationLayers [data-form]').forEach(cb => { cb.checked = !!state.formOn[cb.dataset.form]; }); }
  if (s.ve) { state.ve = s.ve; $('#ve').value = s.ve; $('#veOut').textContent = s.ve + '×'; }
  if (s.cb) { state.colorBy = s.cb; $('#colorBy').value = s.cb; if (s.cb === 'month_oil' || s.cb === 'month_gas') loadArea().then(() => buildWells()); }
  state.filters = { ...state.filters, extreme: EXTREMES[s.x] ? s.x : '' }; $('#fExtreme').value = state.filters.extreme;
  if (s.L) for (const k of Object.keys(state.layers)) { state.layers[k] = s.L.includes(k); const cb = $(`[data-layer="${k}"]`); if (cb) cb.checked = state.layers[k]; }
  if (Array.isArray(s.lo)) { const o = s.lo.filter(k => ORDER0.includes(k)); ORDER0.forEach(k => { if (!o.includes(k)) o.push(k); }); state.order = o; applyOrder(); }
  state.dwin = (Array.isArray(s.dw) && cleanWindow(s.dw[0], s.dw[1])) || { from: null, to: null };
  state.tlFrom = typeof s.tf === 'string' && /^\d{4}-\d{2}-01$/.test(s.tf) ? s.tf : null; $('#tlFrom').value = state.tlFrom ? state.tlFrom.slice(0, 7) : '';
  $('#dwFrom').value = state.dwin.from ?? ''; $('#dwTo').value = state.dwin.to ?? '';
  applySecView(s.xs);
  if (s.o) { useCamera('ortho'); $('input[name=proj][value=ortho]').checked = true; }
  else if (ms && camera === ortho) { useCamera('persp'); $('input[name=proj][value=persp]').checked = true; }
  rebuild();
  if (s.L && s.L.includes('uic')) { if (!state.uic) loadUic(); else if (!groups.uic.children.length) buildUic(); }
  if (s.L && s.L.includes('prot')) { if (state.prot === undefined) loadProtection(); else if (!groups.prot.children.length) buildProt(); }
  if (s.L && s.L.includes('aquifers')) { if (state.aq === undefined) loadAquifers(); else if (!groups.aquifers.children.length) buildAquifers(); }
  if (s.L && s.L.includes('gwdb')) { if (state.gw === undefined) loadGroundwater(); else if (!groups.gwdb.children.length) buildGroundwater(); }
  if (s.L && s.L.includes('gcd')) { if (state.gcd === undefined) loadDistricts(); else if (!groups.gcd.children.length) buildDistricts(); }
  if (s.L && s.L.includes('pipes')) { if (state.pipe === undefined) loadPipelines(); else if (!groups.pipes.children.length) buildPipelines(); }
  if (s.sel) { const i = state.sc.wells.findIndex(w => w.api8 === s.sel); if (i >= 0) select(i); }
  else if (ms && state.selected !== null) select(null);
  if (s.tl !== undefined) setTime(s.tl);
  if (s.c && s.t) flyTo(new THREE.Vector3(...s.c), new THREE.Vector3(...s.t), ms);
}

// ------------------------------------------------------------------------------------------------ boot ---
function wire() {
  $$('[data-layer]').forEach(cb => cb.onchange = () => { state.layers[cb.dataset.layer] = cb.checked; if (cb.dataset.layer === 'perfs') buildWells(); if (cb.dataset.layer === 'uic' && cb.checked) { if (!state.uic) loadUic(); else { if (!groups.uic.children.length) buildUic(); uicFlash(); } } if (cb.dataset.layer === 'prot' && cb.checked) { if (state.prot === undefined) loadProtection().then(protFlash); else { if (!groups.prot.children.length) buildProt(); protFlash(); } } if (cb.dataset.layer === 'aquifers' && cb.checked) { if (state.aq === undefined) loadAquifers().then(aqFlash); else { if (!groups.aquifers.children.length) buildAquifers(); aqFlash(); } } if (cb.dataset.layer === 'gwdb' && cb.checked) { if (state.gw === undefined) loadGroundwater().then(gwFlash); else { if (!groups.gwdb.children.length) buildGroundwater(); gwFlash(); } } if (cb.dataset.layer === 'gcd' && cb.checked) { if (state.gcd === undefined) loadDistricts().then(gcdFlash); else { if (!groups.gcd.children.length) buildDistricts(); gcdFlash(); } } if (cb.dataset.layer === 'pipes' && cb.checked) { if (state.pipe === undefined) loadPipelines().then(pipeFlash); else { if (!groups.pipes.children.length) buildPipelines(); pipeFlash(); } } applyLayers(); writeHash(); });
  layerOrderControls();
  $('#ve').oninput = e => { state.ve = +e.target.value; $('#veOut').textContent = state.ve + '×'; clearTimeout(state.veT); state.veT = setTimeout(() => { const t = unW(controls.target); rebuild(); const nt = W(t.x, t.y, t.z); camera.position.add(nt.clone().sub(controls.target)); controls.target.copy(nt); }, 120); };
  $('#ug').oninput = e => { state.ug = +e.target.value / 100; $('#ugOut').textContent = e.target.value + '%'; buildWells(); };
  $('#sf').oninput = e => { state.sf = +e.target.value / 100; $('#sfOut').textContent = e.target.value + '%'; buildGrid(); buildBoundary(); applyLayers(); };
  $('#slice').oninput = e => { state.slice = +e.target.value / 100; updateClip(); };
  $('#dwFrom').onchange = $('#dwTo').onchange = () => setDepthWindow($('#dwFrom').value, $('#dwTo').value);
  $('#dwShallow').onclick = () => setDepthWindow(0, SHALLOW_FT, true);
  $('#dwAll').onclick = () => setDepthWindow(null, null);
  $('#secAz').onchange = e => { const m = e.target.value; if (state.secDrawing && m !== 'line') toggleSecLine(false); setSection(m); if (m === 'line' && !state.secLine) toggleSecLine(true); };
  $('#secW').oninput = e => { state.secW = +e.target.value; $('#secWOut').textContent = fmt(state.secW) + ' ft'; updateClip(); };
  $('#secW').onchange = () => writeHash();
  $('#secDeg').onchange = e => setSection('az', { deg: e.target.value });
  $('#secOff').oninput = e => { state.secOff = +e.target.value; $('#secOffOut').textContent = offSaid(); updateClip(); };
  $('#secOff').onchange = () => writeHash();
  $('#btnSecLine').onclick = () => toggleSecLine();
  $('#colorBy').onchange = async e => { state.colorBy = e.target.value; if (state.colorBy === 'month_oil' || state.colorBy === 'month_gas') await loadArea(); buildWells(); writeHash(); };
  $('#compareIn').onchange = e => { state.compareIn = e.target.value; buildWells(); };
  $('#useAlloc').onchange = e => { state.useAlloc = e.target.checked; buildWells(); };
  $$('input[name=proj]').forEach(r => r.onchange = () => useCamera(r.value));
  $$('input[name=bg]').forEach(r => r.onchange = () => { document.body.classList.toggle('light', r.value === 'light'); renderer.setClearColor(r.value === 'light' ? 0xeef1f4 : 0x0d1117); });
  const refilter = () => { state.filters = { only: state.filters.only, profile: $('#fProfile').value, status: $('#fStatus').value, landing: $('#fLanding').value, operator: $('#fOperator').value, under: $('#fUnder').checked, since: $('#fSince').value, extreme: $('#fExtreme').value }; buildWells(); writeHash(); };
  ['#fProfile', '#fStatus', '#fLanding', '#fOperator', '#fUnder', '#fSince', '#fExtreme'].forEach(s => $(s).onchange = refilter);
  $$('[data-cam]').forEach(b => b.onclick = () => b.dataset.cam === 'reset' ? (useCamera('persp'), $('input[name=proj][value=persp]').checked = true, setView('iso')) : setView(b.dataset.cam));
  $('#btnMeasure').onclick = () => { state.measure = !state.measure; state.mpts = []; $('#btnMeasure').setAttribute('aria-pressed', state.measure); drawMeasure(); };
  $('#btnShot').onclick = () => { renderer.render(scene3, camera); const a = document.createElement('a'); a.href = renderer.domElement.toDataURL('image/png'); a.download = `subsurface_${PID.replace(/:/g, '_')}.png`; a.click(); };
  $('#btnShare').onclick = async () => { writeHash(); try { await navigator.clipboard.writeText(location.href); flash('The link to this view is copied.'); } catch (e) { flash('Copy the address bar: it holds this view.'); } };
  $('#btnSave').onclick = () => { writeHash(); const v = savedViews(); v.unshift({ name: `View ${v.length + 1}${state.selected !== null ? ' · ' + state.sc.wells[state.selected].api : ''}`, at: new Date().toISOString().slice(0, 16).replace('T', ' '), s: readHash() }); try { localStorage.setItem('subsurface.views.' + PID, JSON.stringify(v.slice(0, 30))); flash('Saved in this browser (Stories tab).'); } catch (e) { flash('This browser would not keep it.'); } };
  $('#btnCounty').onclick = toggleCounty;
  $('#btnBasin').onclick = toggleBasin;
  $('#btnArea').onclick = toggleArea;
  $('#btnTracts').onclick = toggleTracts;
  $('#btnFull').onclick = () => { const el = document.querySelector('.center'); (document.fullscreenElement ? document.exitFullscreen() : el.requestFullscreen && el.requestFullscreen()); };
  $('#tl').oninput = e => setTime(+e.target.value);
  $('#play').onclick = () => { state.playing = !state.playing; $('#play').textContent = state.playing ? '❚❚' : '▶'; if (state.playing && +$('#tl').value >= 1000) setTime(0); };
  $('#stepB').onclick = () => stepYear(-1);
  $('#stepF').onclick = () => stepYear(1);
  $('#tlMonth').onchange = e => { if (e.target.value) { setTimeDate(monthEnd(e.target.value)); writeHash(); } };
  $('#tlFrom').onchange = e => setPeriod(e.target.value);
  $('#tlAvail').onchange = e => { state.timeAvail = e.target.checked; buildWells(); };
  $$('.tabs button').forEach(b => b.onclick = () => showView(b.dataset.view));
  $$('.collapse').forEach(b => b.onclick = () => { $('.shell').classList.toggle('no-' + b.dataset.target); setTimeout(resize, 10); });
  $('#search').onsubmit = async e => {
    e.preventDefault(); const q = $('#q').value.trim(); if (!q) return;
    if (/^tx:48\d{3}:/.test(q)) { location.href = '/subsurface?pid=' + encodeURIComponent(q); return; }
    const digits = q.replace(/[^0-9]/g, '');
    if (digits.length >= 8 && digits.length <= 14 && !/[a-z]{3,}/i.test(q)) {
      const a8 = (digits.length === 8 ? digits : digits.slice(2, 10)); const i = state.sc.wells.findIndex(w => w.api8 === a8);
      if (i >= 0) { showView('viewer'); select(i); } else flash('That well is not in this scene.'); return;
    }
    const r = await (await fetch(`${API}/screen/parse`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ q }) })).json();
    const f = r.filters || {};
    if (f.horizontal !== undefined) $('#fProfile').value = f.horizontal ? 'h' : 'v';
    if (f.unit && [...$('#fLanding').options].some(o => o.value === f.unit)) $('#fLanding').value = f.unit;
    if (f.under_property) $('#fUnder').checked = true;
    if (f.completed_since) $('#fSince').value = f.completed_since.slice(0, 4);
    if (f.status) $('#fStatus').value = f.status;
    if (f.class === 'D') $('#fStatus').value = 'permitted';
    refilter();
    flash(`Read as: ${(r.understood || []).join('; ') || 'nothing I can screen'}${(r.not_understood || []).length ? ' · not understood: ' + r.not_understood.join(', ') : ''}${(r.notes || []).length ? ' · ' + r.notes.join(' ') : ''}. The filters on the left are set; change them freely.`);
  };
  window.addEventListener('keydown', e => { if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return; if (e.key === 'm' || e.key === 'M') $('#btnMeasure').click(); if (e.key === 'Escape') select(null); if (e.key === 'r' || e.key === 'R') setView('iso'); });
  controls.addEventListener('end', writeHash);
}
async function loadArea() {   // every well's months, compactly, for colouring by the timeline's month
  if (state.area) return state.area;
  try { state.area = await (await fetch(`${API}/production/area?pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`)).json(); } catch (e) { state.area = null; }
  if (state.area) for (const e of Object.values(state.area.wells)) if (e.same_as && state.area.wells[e.same_as]) e.months = null;
  return state.area;
}
function flash(msg) { const b = $('#banner'); b.hidden = false; b.textContent = msg; clearTimeout(state.flashT); state.flashT = setTimeout(() => { if (!story) b.hidden = true; }, 6000); }

function formationControls() {
  const fs = (state.sc.formations || {}).surfaces || {}, el = $('#formationLayers');
  el.innerHTML = Object.keys(fs).length ? '<h3>Formation tops (filed, interpolated)</h3>' : '';
  for (const [u, s] of Object.entries(fs)) {
    state.formOn[u] = state.formOn[u] ?? ['Spraberry', 'Dean', 'Wolfcamp'].includes(u);
    const lab = document.createElement('label');
    lab.innerHTML = `<input type="checkbox" data-form="${esc(u)}" ${state.formOn[u] ? 'checked' : ''}> <span class="chip" style="background:${s.color}"></span> ${esc(u)} <span class="muted">±${Math.round((s.cross_validation || {}).mae_ft || 0)} ft</span><input type="range" min="5" max="90" value="32" aria-label="${esc(u)} opacity">`;
    lab.querySelector('input[type=checkbox]').onchange = e => { state.formOn[u] = e.target.checked; buildFormations(); };
    lab.querySelector('input[type=range]').oninput = e => { state.formOp[u] = +e.target.value / 100; buildFormations(); };
    el.appendChild(lab);
  }
  const units = [...new Set(state.sc.wells.map(w => (w.landing || {}).unit).filter(Boolean))].sort();
  $('#fLanding').innerHTML = '<option value="">All</option>' + units.map(u => `<option>${esc(u)}</option>`).join('');
}

async function boot() {
  const storyAt = (location.hash.match(/^#story=(\d+)$/) || [])[1];
  wire(); resize();
  try {
    const h = await (await fetch(`${API}/health`)).json();
    if (h.flags && h.flags.brand) { $('#brandName').textContent = h.flags.brand.name; $('#brandTag').textContent = h.flags.brand.tagline; document.title = h.flags.brand.name; }
  } catch (e) { /* the brand stays the default */ }
  const r = await fetch(`${API}/scene?pid=${encodeURIComponent(PID)}${RADIUS ? '&radius_mi=' + RADIUS : ''}`);
  if (!r.ok) { $('#propTitle').textContent = 'The scene could not be built'; $('#inspector').innerHTML = `<p>${esc((await r.json().catch(() => ({}))).detail || r.statusText)}</p>`; return; }
  const sc = await r.json();
  state.sc = sc; state.ground = sc.ground_ft || 0; state.half = sc.radius_mi * 5280 * 1.15;
  const zs = sc.wells.flatMap(w => (w.path || []).map(p => p[2]));
  state.minZ = Math.min(state.ground - 1000, ...(zs.length ? zs : [state.ground - 9000])) - 300;
  state.dateRange = dateRange();
  await loadTracts();
  const p = sc.property || {};
  $('#propTitle').textContent = (p.dossier || {}).title || 'Subsurface scene';
  $('#propFacts').innerHTML = `<b>${sc.counts.wells}</b> well bores within ${sc.radius_mi} mi · <b>${sc.counts.under_property}</b> paths under the property · class A <b>${sc.counts.class_a}</b> · ground ${fmt(sc.ground_ft)} ft`;
  formationControls(); rebuild(); inspector();
  loadOperatorBores();
  const saved = readHash();
  if (saved) restore(saved); else setView('iso', false);
  if (state.layers.uic) loadUic();
  if (storyAt) openStory(+storyAt);
  window.addEventListener('hashchange', () => { const m = location.hash.match(/^#story=(\d+)$/); if (m) openStory(+m[1]); });
  window.__subsurface = { ready: true, wells: sc.wells.length, select, state, setView, setTime, groups, toggleCounty,
    visible: () => state.sc.wells.filter(visibleByFilter).length, isolateOperator, moveLayer, toggleBasin, basinInView, toScreen,
    area: () => state.area || [], tracts: () => groups.tracts.children.length, tractAt, uic: () => groups.uic.children.length, showUic, openStory, viewState,
    prot: () => groups.prot.children.length, loadProtection, aq: () => groups.aquifers.children.length, loadAquifers, gw: () => [groups.gwdb.children.filter(o => o.geometry && o.geometry.type === 'OctahedronGeometry').length, ((state.gw || {}).wells || []).filter(w => Math.abs(w.x) <= state.half && Math.abs(w.y) <= state.half).length], loadGroundwater, gcd: () => groups.gcd.children.length, loadDistricts, pipes: () => [groups.pipes.children.length, ((state.pipe || {}).lines || []).reduce((n, p) => n + (p.draw || []).length, 0)], loadPipelines, sup: () => ((state.sup || {}).tracts || []).length, loadSupply, src: () => ((((state.src || {}).filed || {}).county_by_year) || []).length, loadSources, setDepthWindow, setTimeDate, setPeriod, stepYear,
    pickable: k => pickables.filter(o => o.parent && o.userData[k] !== undefined).length,
    ovDrawn: g => { let n = 0; groups[g].traverse(o => { if (o.isLineSegments) n += Math.min(o.geometry.drawRange.count, o.geometry.attributes.position.count); }); return n / 2; },
    period: () => { const cnt = {}; state.sc.wells.filter(w => visibleByFilter(w) && timeState(w) !== null).forEach(w => { const k = periodKey(w); cnt[k] = (cnt[k] || 0) + 1; }); return { from: state.tlFrom, to: state.time, colorBy: state.colorBy, cnt }; },
    depthWindow: () => ({ ...state.dwin, planes: renderer.clippingPlanes.length, forms: groups.forms.children.length, ve: state.ve }),
    corridors: () => groups.inventory.children.length, setSection,
    measureAt: pts => { state.measure = !!pts; state.mpts = pts || []; $('#btnMeasure').setAttribute('aria-pressed', state.measure); return drawMeasure(); },
    section: () => ({ ...(secGeom() || {}), mode: state.secAz, off: state.secOff, w: state.secW, deg: state.secDeg, line: state.secLine, drawing: state.secDrawing,
      planes: renderer.clippingPlanes.length, marks: groups.secline.children.length, svg: $('#secSvg').getAttribute('href'), csv: $('#secCsv').getAttribute('href') }) };
}

function frame(now) {
  requestAnimationFrame(frame);
  if (tween) tween(now);
  playStep(now);
  controls.update();
  countyLod(); basinLod();
  renderer.render(scene3, camera);
  if (state.sc) hud();
}
renderer.setClearColor(0x0d1117);
requestAnimationFrame(frame);
boot();
