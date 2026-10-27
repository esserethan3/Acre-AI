'use strict';
// The film stage: every scene drawn at an exact time. The recorder calls seek(scene, t, cues, T) and captures the
// frame; nothing moves on its own clock, so a frame is the same however long it takes to render.
const W = 1600, H = 810, DPR = 1.2, EX = 1.6;
const $ = (s) => document.querySelector(s);
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const smooth = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
const ease = (x) => { x = clamp(x, 0, 1); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const lerp = (a, b, f) => a + (b - a) * f;
const fmt = (n, d = 0) => n == null ? '—' : Number(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

let FILM = null;
const P = {};
let busy = [];                      // animation windows touched by this frame: the frame differs from its neighbours
const live = (a, d) => { busy.push([a, a + d]); };

function img(src) { return new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error(src)); i.src = src; }); }

async function load() {
  FILM = await (await fetch('film.json')).json();
  for (const p of FILM.props) {
    const base = `data/${p.key}/`;
    const d = await (await fetch(base + 'data.json')).json();
    const dem = new Float32Array(await (await fetch(base + 'dem.bin')).arrayBuffer());
    const [naip, build, hill] = await Promise.all([img(base + 'naip.jpg'), img(base + 'build.png'), img(base + 'hill.jpg')]);
    P[p.key] = { meta: p, d, dem, naip, build, hill };
  }
  if (FILM.search && FILM.search.hill) FILM.search.hillImg = await img(FILM.search.hill);
  for (const f of ['400 20px "IBM Plex Sans"', '500 20px "IBM Plex Sans"', '600 20px "IBM Plex Sans"', '700 20px "IBM Plex Sans"',
                   '400 20px "IBM Plex Mono"', '500 20px "IBM Plex Mono"']) await document.fonts.load(f);
  await document.fonts.ready;
  initGL();
  for (const k in P) buildTerrain(P[k]);
  window.__ready = true;
}

// ------------------------------------------------------------------------------------------------ 3D
let R, S3, CAM;
function initGL() {
  R = new THREE.WebGLRenderer({ canvas: $('#gl'), antialias: true, alpha: true, preserveDrawingBuffer: true });
  R.setPixelRatio(DPR); R.setSize(W, H, false); R.outputEncoding = THREE.sRGBEncoding; R.setClearColor(0x000000, 0);
  S3 = new THREE.Scene();
  CAM = new THREE.PerspectiveCamera(34, W / H, 20, 120000);
  S3.add(new THREE.HemisphereLight(0xe8f0f6, 0x40372a, 0.74));
  const sun = new THREE.DirectionalLight(0xfff1dc, 0.8); sun.position.set(-0.8, 1.05, -0.6); S3.add(sun);   // from the north-west
}

function buildTerrain(Q) {
  const t = Q.d.tract, dm = t.dem, [x0, y0, x1, y1] = t.bbox, res = dm.res;
  Q.cx = (x0 + x1) / 2; Q.cy = (y0 + y1) / 2; Q.zb = dm.zmin; Q.span = Math.max(x1 - x0, y1 - y0);
  const step = Math.max(1, Math.ceil(Math.max(dm.w, dm.h) / 360));
  const nx = Math.floor((dm.w - 1) / step) + 1, nz = Math.floor((dm.h - 1) / step) + 1;
  Q.grid = { step, nx, nz, h: new Float32Array(nx * nz) };
  const pos = new Float32Array(nx * nz * 3), uv = new Float32Array(nx * nz * 2);
  for (let r = 0; r < nz; r++) for (let c = 0; c < nx; c++) {
    const col = c * step, row = r * step, i = r * nx + c;
    const X = x0 + (col + .5) * res, Y = y1 - (row + .5) * res, z = Q.dem[row * dm.w + col];
    Q.grid.h[i] = z;
    pos[3 * i] = X - Q.cx; pos[3 * i + 1] = (z - Q.zb) * EX; pos[3 * i + 2] = -(Y - Q.cy);
    uv[2 * i] = (col + .5) / dm.w; uv[2 * i + 1] = 1 - (row + .5) / dm.h;
  }
  const idx = new Uint32Array((nx - 1) * (nz - 1) * 6); let j = 0;
  for (let r = 0; r < nz - 1; r++) for (let c = 0; c < nx - 1; c++) { const i = r * nx + c; idx.set([i, i + nx, i + 1, i + 1, i + nx, i + nx + 1], j); j += 6; }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  g.setIndex(new THREE.BufferAttribute(idx, 1)); g.computeVertexNormals();
  const tex = new THREE.Texture(Q.naip); tex.needsUpdate = true; tex.encoding = THREE.sRGBEncoding;
  tex.anisotropy = R.capabilities.getMaxAnisotropy(); tex.minFilter = THREE.LinearMipmapLinearFilter;
  Q.mat = new THREE.MeshLambertMaterial({ map: tex });
  Q.mesh = new THREE.Mesh(g, Q.mat);
  Q.grp = new THREE.Group(); Q.grp.add(Q.mesh);
  // the outline and the creeks, draped on the surface the mesh actually draws
  const ow = Math.max(14, Q.span / 300);
  Q.outlineEdge = t.outline.map((poly) => ribbon(Q, poly[0], ow * 2.1, 0x03161c, 0.55, 4, true));
  Q.outline = t.outline.map((poly) => ribbon(Q, poly[0], ow, 0xa8f6ff, 1.0, 5, true));
  const box = [x0 + 30, y0 + 30, x1 - 30, y1 - 30];
  Q.creeks = [];
  for (const c of t.creeks) {
    for (const piece of clipPath(c.path, box)) {
      if (piece.length < 2) continue;
      const named = !!c.name;
      Q.creeks.push({ name: c.name, rib: ribbon(Q, piece, named ? Math.max(10, Q.span / 650) : Math.max(6, Q.span / 1300), named ? 0x2f9dff : 0x2a7fc4, named ? 1 : 0.8, 4, false) });
    }
  }
  for (const o of Q.outlineEdge) Q.grp.add(o.mesh);
  for (const o of Q.outline) Q.grp.add(o.mesh);
  for (const c of Q.creeks) Q.grp.add(c.rib.mesh);
  Q.grp.visible = false;
  S3.add(Q.grp);
}

function hGrid(Q, X, Y) {                // elevation (m) on the decimated grid the mesh draws, bilinear
  const t = Q.d.tract, dm = t.dem, G = Q.grid, res = dm.res * G.step;
  const x0 = t.bbox[0] + .5 * dm.res, y1 = t.bbox[3] - .5 * dm.res;
  let fc = (X - x0) / res, fr = (y1 - Y) / res;
  fc = clamp(fc, 0, G.nx - 1.001); fr = clamp(fr, 0, G.nz - 1.001);
  const c0 = Math.floor(fc), r0 = Math.floor(fr), tx = fc - c0, ty = fr - r0, n = G.nx, h = G.h;
  return (h[r0 * n + c0] * (1 - tx) + h[r0 * n + c0 + 1] * tx) * (1 - ty) + (h[(r0 + 1) * n + c0] * (1 - tx) + h[(r0 + 1) * n + c0 + 1] * tx) * ty;
}

function densify(path, step) {
  const out = [path[0]];
  for (let i = 1; i < path.length; i++) {
    const [ax, ay] = path[i - 1], [bx, by] = path[i], d = Math.hypot(bx - ax, by - ay), n = Math.max(1, Math.ceil(d / step));
    for (let k = 1; k <= n; k++) out.push([ax + (bx - ax) * k / n, ay + (by - ay) * k / n]);
  }
  return out;
}

function clipPath(path, b) {             // the pieces of a path inside a box (vertex test; the box is padded)
  const out = []; let cur = [];
  for (const p of path) {
    if (p[0] >= b[0] && p[0] <= b[2] && p[1] >= b[1] && p[1] <= b[3]) cur.push(p);
    else { if (cur.length > 1) out.push(cur); cur = []; }
  }
  if (cur.length > 1) out.push(cur);
  return out;
}

function ribbon(Q, path, width, color, opacity, lift, closed) {
  const pts = densify(closed && (path[0][0] !== path[path.length - 1][0] || path[0][1] !== path[path.length - 1][1]) ? [...path, path[0]] : path, 9);
  const n = pts.length, pos = new Float32Array(n * 6), len = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
    let dx = b[0] - a[0], dy = b[1] - a[1]; const m = Math.hypot(dx, dy) || 1; dx /= m; dy /= m;
    const nxv = -dy * width / 2, nyv = dx * width / 2;
    const y = (hGrid(Q, pts[i][0], pts[i][1]) - Q.zb) * EX + lift;
    pos.set([pts[i][0] + nxv - Q.cx, y, -(pts[i][1] + nyv - Q.cy), pts[i][0] - nxv - Q.cx, y, -(pts[i][1] - nyv - Q.cy)], i * 6);
    len[i] = i ? len[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]) : 0;
  }
  const idx = [];
  for (let i = 0; i < n - 1; i++) idx.push(2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 1, 2 * i + 3, 2 * i + 2);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setIndex(idx);
  const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, side: THREE.DoubleSide,
                                           polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3 });
  const mesh = new THREE.Mesh(g, mat); mesh.renderOrder = 3;
  return { mesh, mat, n, len, total: len[n - 1], base: opacity, segs: n - 1 };
}

function reveal(rib, f) {               // draw the first fraction f of a ribbon
  if (f >= 1) { rib.mesh.geometry.setDrawRange(0, Infinity); return; }
  const want = rib.total * clamp(f, 0, 1);
  let k = 0; while (k < rib.n - 1 && rib.len[k + 1] <= want) k++;
  rib.mesh.geometry.setDrawRange(0, k * 6);
}

function camOrbit(Q, az, el, distF) {
  const tY = (hGrid(Q, Q.cx, Q.cy) - Q.zb) * EX * 0.6;
  const Rr = Q.span * distF, a = az * Math.PI / 180, e = el * Math.PI / 180;
  CAM.position.set(Math.sin(a) * Math.cos(e) * Rr, tY + Math.sin(e) * Rr, Math.cos(a) * Math.cos(e) * Rr);
  CAM.near = Math.max(10, Rr * 0.02); CAM.far = Rr * 6; CAM.setViewOffset(W, H, 250, 0, W, H); CAM.updateProjectionMatrix();
  CAM.lookAt(0, tY, 0);
}

function project(Q, X, Y, up = 0) {
  const v = new THREE.Vector3(X - Q.cx, (hGrid(Q, X, Y) - Q.zb) * EX + up, -(Y - Q.cy));
  v.project(CAM);
  return { x: (v.x + 1) / 2 * W, y: (1 - v.y) / 2 * H, ok: v.z < 1 && v.z > -1 };
}

function show3D(Q) {
  for (const k in P) P[k].grp.visible = P[k] === Q;
  $('#gl').style.opacity = Q ? 1 : 0;
}

// ------------------------------------------------------------------------------------------------ 2D maps
const mc = $('#map'), mx = mc.getContext('2d');
function clearMap() { mx.setTransform(1, 0, 0, 1, 0, 0); mx.clearRect(0, 0, mc.width, mc.height); mx.setTransform(DPR, 0, 0, DPR, 0, 0); }
function viewAt(cx, cy, wM, rect = { x: 0, y: 0, w: W, h: H }) {
  const s = rect.w / wM, hM = rect.h / s;
  const b = [cx - wM / 2, cy - hM / 2, cx + wM / 2, cy + hM / 2];
  return { s, b, x: (X) => rect.x + (X - b[0]) * s, y: (Y) => rect.y + (b[3] - Y) * s, rect };
}
function fitView(bb, rect = { x: 0, y: 0, w: W, h: H }, pad = 1.0) {
  const wM = Math.max((bb[2] - bb[0]) * pad, (bb[3] - bb[1]) * pad * rect.w / rect.h);
  return [(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, wM];
}
function lerpView(a, b, f, rect) { return viewAt(lerp(a[0], b[0], f), lerp(a[1], b[1], f), Math.exp(lerp(Math.log(a[2]), Math.log(b[2]), f)), rect); }
function drawImg(V, im, bb, alpha = 1) {
  mx.globalAlpha = alpha;
  mx.drawImage(im, V.x(bb[0]), V.y(bb[3]), (bb[2] - bb[0]) * V.s, (bb[3] - bb[1]) * V.s);
  mx.globalAlpha = 1;
}
function pathOf(V, pts) { mx.beginPath(); pts.forEach((p, i) => (i ? mx.lineTo(V.x(p[0]), V.y(p[1])) : mx.moveTo(V.x(p[0]), V.y(p[1])))); }
function ringsPath(V, polys) {
  mx.beginPath();
  for (const poly of polys) for (const ring of poly) ring.forEach((p, i) => (i ? mx.lineTo(V.x(p[0]), V.y(p[1])) : mx.moveTo(V.x(p[0]), V.y(p[1]))));
}
function partialPath(V, pts, f) {        // a path drawn to a fraction of its length
  if (f >= 1) return pathOf(V, pts);
  let tot = 0; const seg = [];
  for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push(d); tot += d; }
  let want = tot * clamp(f, 0, 1);
  mx.beginPath(); mx.moveTo(V.x(pts[0][0]), V.y(pts[0][1]));
  for (let i = 1; i < pts.length && want > 0; i++) {
    if (seg[i - 1] <= want) { mx.lineTo(V.x(pts[i][0]), V.y(pts[i][1])); want -= seg[i - 1]; }
    else { const k = want / seg[i - 1]; mx.lineTo(V.x(lerp(pts[i - 1][0], pts[i][0], k)), V.y(lerp(pts[i - 1][1], pts[i][1], k))); want = 0; }
  }
}
function label(x, y, html, cls = '', op = 1) {
  const e = document.createElement('div'); e.className = 'lb ' + cls; e.innerHTML = html;
  e.style.left = x + 'px'; e.style.top = y + 'px'; e.style.opacity = op; $('#labels').appendChild(e); return e;
}
function pill(x, y, text, col = '#ffb648', op = 1, align = 'left') {
  mx.save(); mx.globalAlpha = op; mx.textAlign = 'left'; mx.textBaseline = 'middle';
  mx.font = '600 14px "IBM Plex Mono"'; const w = mx.measureText(text).width + 16;
  const x0 = align === 'left' ? x : align === 'right' ? x - w : x - w / 2;
  mx.fillStyle = 'rgba(8,14,18,.86)'; mx.strokeStyle = col; mx.lineWidth = 1.5;
  mx.beginPath(); mx.roundRect(x0, y - 13, w, 26, 4); mx.fill(); mx.stroke();
  mx.fillStyle = '#fff'; mx.textBaseline = 'middle'; mx.fillText(text, x0 + 8, y + 1);
  mx.restore();
}

function pillBox(x, y, text, align = 'left') {
  mx.save(); mx.font = '600 14px "IBM Plex Mono"'; const w = mx.measureText(text).width + 16; mx.restore();
  return { x0: align === 'left' ? x : align === 'right' ? x - w : x - w / 2, y0: y - 13, w, h: 26 };
}
const hit = (a, b) => !!(a && b) && a.x0 < b.x0 + b.w + 6 && b.x0 < a.x0 + a.w + 6 && a.y0 < b.y0 + b.h + 6 && b.y0 < a.y0 + a.h + 6;

function edge(x) {                      // the map's right edge fades into the stage behind the panel
  const g = mx.createLinearGradient(x - 90, 0, x + 30, 0);
  g.addColorStop(0, 'rgba(11,20,26,0)'); g.addColorStop(1, 'rgba(11,20,26,1)');
  mx.fillStyle = g; mx.fillRect(x - 90, 0, 120, H);
}
const KV_COL = (kv) => kv == null ? '#9aa7ad' : kv >= 300 ? '#ff5d8f' : kv >= 200 ? '#ff8f5d' : kv >= 100 ? '#ffd166' : '#7fc8f8';
const YIELD_COL = (g) => g == null ? null : g >= 100 ? '#ff7a45' : g >= 35 ? '#ffb648' : '#7d929b';

// ------------------------------------------------------------------------------------------------ layers and reveals
const LAYERS = ['labels', 'legend', 'panel', 'funnel', 'logs', 'cmp', 'tag', 'sec', 'card', 'fade'];
let built = null;
function layer(id, op) { const e = $('#' + id); e.style.opacity = op; return e; }
let DURS = [];
function at(cues, k, f = 0) { return k == null ? 0 : (k < cues.length ? cues[k] + (f || 0) * (DURS[k] || 0) : 1e9); }
function fadeIn(t, start, dur = .45) { live(start, dur); return smooth((t - start) / dur); }

function panelHTML(pn) {
  return `<div class="ph">${esc(pn.ph)}</div><div class="pt">${esc(pn.pt)}</div>` +
    pn.items.map((it, i) => `<div class="it" data-i="${i}"><div class="l">${esc(it.l)}</div><div class="v">${it.v}</div>${it.s ? `<div class="s">${it.s}</div>` : ''}</div>`).join('') +
    (pn.src ? `<div class="src">${esc(pn.src)}</div>` : '');
}
function showPanel(sc, t, cues, op = 1) {
  if (!sc.panel) return;
  const e = layer('panel', op);
  if (built !== sc.id + ':panel') { e.innerHTML = panelHTML(sc.panel); built = sc.id + ':panel'; }
  e.querySelectorAll('.it').forEach((el) => { const it = sc.panel.items[+el.dataset.i]; el.style.opacity = fadeIn(t, at(cues, it.k, it.f) - .1); });
}
function showSec(sc, t) {
  if (!sc.sec) return;
  const a = sc.sec.from ?? .25, b = sc.sec.to ?? 5.6;
  const op = Math.min(fadeIn(t, a, .6), 1 - smooth((t - b) / .6));
  live(b, .6);
  const e = layer('sec', op);
  if (e.dataset.id !== sc.id) { e.innerHTML = `<div class="n">${esc(sc.sec.n)}</div><h2>${esc(sc.sec.h)}</h2><div class="rule"></div><p>${esc(sc.sec.p)}</p>`; e.dataset.id = sc.id; }
}
function legend(rows, op = 1, pos = 'bl') {
  const e = layer('legend', op);
  e.style.top = pos === 'tl' ? '30px' : 'auto'; e.style.bottom = pos === 'tl' ? 'auto' : '30px';
  const html = rows.map((r) => `<div class="row"><i class="${r.cls || ''}" style="background:${r.col}"></i>${r.t}</div>`).join('');
  if (e.dataset.h !== html) { e.innerHTML = html; e.dataset.h = html; }
}

// ------------------------------------------------------------------------------------------------ scenes
const SCENES = {
  card(sc, t) {
    const e = layer('card', fadeIn(t, 0, .7));
    if (e.dataset.id !== sc.id) { e.innerHTML = sc.html; e.dataset.id = sc.id; }
  },

  search(sc, t, cues) {
    const S = FILM.search;
    show3D(null); clearMap(); $('#map').style.opacity = 1;
    const rect = { x: 0, y: 0, w: W, h: H };
    const v0 = fitView(S.bbox, rect, 1.08), v1 = [v0[0] + v0[2] * 0.2, v0[1], v0[2] * 1.06];
    const zf = ease(t / 4); live(0, 4);
    const V = lerpView(v0, v1, zf, rect);
    mx.fillStyle = '#0b141a'; mx.fillRect(0, 0, W, H);
    if (S.hillImg) drawImg(V, S.hillImg, S.hill_bbox, .38);
    for (const c of S.counties) {
      ringsPath(V, c.rings);
      mx.fillStyle = c.hc ? 'rgba(111,179,191,.10)' : 'rgba(0,0,0,.25)'; mx.fill('evenodd');
      mx.strokeStyle = c.hc ? 'rgba(143,200,212,.55)' : 'rgba(80,100,108,.35)'; mx.lineWidth = c.hc ? 1.3 : .8; mx.stroke();
    }
    mx.font = '500 12.5px "IBM Plex Mono"'; mx.textAlign = 'center'; mx.fillStyle = 'rgba(185,201,208,.7)';
    for (const c of S.counties) if (c.hc) mx.fillText(c.name.toUpperCase(), V.x(c.lx), V.y(c.ly));
    mx.textAlign = 'left';
    // the funnel: step k drops the tracts that fail it, at its cue
    const stepAt = S.steps.map((s) => at(cues, s.k, s.f));
    S.tracts.forEach((tr, i) => {
      const appear = .6 + 1.6 * (i / S.tracts.length);
      const op = fadeIn(t, appear, .4);
      if (op <= 0) return;
      let out = 0;
      if (tr.fail != null) { out = smooth((t - stepAt[tr.fail]) / .6); live(stepAt[tr.fail], .6); }
      const keep = tr.n != null;
      const fin = keep ? smooth((t - stepAt[stepAt.length - 1]) / .6) : 0;
      if (keep) live(stepAt[stepAt.length - 1], .6);
      const r = lerp(5.5, 3, out) + fin * 3.5;
      mx.globalAlpha = op * lerp(1, .35, out);
      mx.beginPath(); mx.arc(V.x(tr.x), V.y(tr.y), r, 0, Math.PI * 2);
      mx.fillStyle = fin > 0 ? `rgba(255,182,72,${.6 + .4 * fin})` : out > .5 ? '#56656b' : '#e9f1f3';
      mx.fill();
      if (fin > 0) { mx.lineWidth = 2; mx.strokeStyle = `rgba(255,255,255,${fin})`; mx.stroke(); }
      mx.globalAlpha = 1;
      if (fin > .05) pill(V.x(tr.x) + 12, V.y(tr.y), String(tr.n), '#ffb648', fin);
    });
    const f = layer('funnel', fadeIn(t, .3, .6));
    if (f.dataset.id !== sc.id) {
      f.innerHTML = `<div class="big"><b>${esc(S.head)}</b>${esc(S.headSub)}</div>` +
        S.steps.map((s, i) => `<div class="st${i === S.steps.length - 1 ? ' last' : ''}" data-i="${i}"><div class="c">${fmt(s.count)}</div><div class="d">${esc(s.label)}${s.note ? `<small>${esc(s.note)}</small>` : ''}</div></div>`).join('');
      f.dataset.id = sc.id;
    }
    f.querySelectorAll('.st').forEach((el) => { el.style.opacity = fadeIn(t, stepAt[+el.dataset.i] - .1); });
  },

  fly(sc, t, cues, T) {
    const Q = P[sc.prop]; show3D(Q);
    const f = clamp(t / T, 0, 1); live(0, 1e9);
    camOrbit(Q, lerp(sc.cam.az0, sc.cam.az1, ease(f)), lerp(sc.cam.el0, sc.cam.el1, ease(f)), lerp(sc.cam.d0, sc.cam.d1, ease(f)));
    for (const o of Q.outline) { reveal(o, (t - 1.0) / 2.6); o.mat.opacity = 1; }
    for (const o of Q.outlineEdge) reveal(o, (t - 1.0) / 2.6);
    for (const c of Q.creeks) { c.rib.mat.opacity = c.rib.base * .55; reveal(c.rib, 1); }
    R.render(S3, CAM);
    showSec(sc, t);
    if (t > (sc.sec?.to ?? 5.6)) showPanel(sc, t, cues, 1);
  },

  land(sc, t, cues, T) {
    const Q = P[sc.prop];
    const sw = at(cues, sc.switch2d), x = smooth((t - sw) / .9);
    live(sw, .9);
    if (x < 1) {
      show3D(Q); live(0, sw + .9);
      const f = clamp(t / Math.max(sw + .9, 1), 0, 1);
      camOrbit(Q, lerp(sc.cam.az0, sc.cam.az1, f), lerp(sc.cam.el0, sc.cam.el1, f), lerp(sc.cam.d0, sc.cam.d1, f));
      for (const o of Q.outline) { reveal(o, 1); o.mat.opacity = .9; }
      for (const o of Q.outlineEdge) reveal(o, 1);
      const glow = fadeIn(t, at(cues, sc.creekAt), .8);
      for (const c of Q.creeks) { reveal(c.rib, 1); c.rib.mat.opacity = c.rib.base * (.55 + .45 * glow); }
      R.render(S3, CAM);
      $('#gl').style.opacity = 1 - x;
      $('#labels').innerHTML = ''; layer('labels', 1 - x);
      if (glow > 0) for (const L of sc.creekLabels) {
        const p = project(Q, L.x, L.y, 40); if (p.ok) label(p.x, p.y, esc(L.name), 'creek', glow);
      }
      const hl = fadeIn(t, at(cues, sc.reliefAt), .6);
      if (hl > 0) for (const L of sc.points) {
        const p = project(Q, L.x, L.y, 12); if (p.ok) label(p.x, p.y, `${esc(L.t)}<small>${esc(L.s)}</small>`, 'pt', hl);
      }
    } else { show3D(null); $('#labels').innerHTML = ''; }
    if (x > 0) {
      clearMap(); $('#map').style.opacity = x;
      const d = Q.d, tb = d.tract.bbox;
      const rect = { x: 0, y: 0, w: 1100, h: H };
      const V = viewAt(...fitView(tb, rect, 1.02), rect);
      mx.fillStyle = '#0b141a'; mx.fillRect(0, 0, W, H);
      drawImg(V, Q.naip, tb, .5);
      drawImg(V, Q.build, tb, .8);
      ringsPath(V, d.tract.outline); mx.strokeStyle = '#5fd3e6'; mx.lineWidth = 2.6; mx.stroke();
      for (const c of d.tract.creeks) if (c.name) { pathOf(V, c.path); mx.strokeStyle = 'rgba(92,200,255,.95)'; mx.lineWidth = 2.2; mx.stroke(); }
      legend([{ col: '#3fb37f', t: `Under 15% grade, outside the 1% floodplain: <b>${fmt(d.ground.buildable_ac)} acres</b>` },
              { col: '#e3a21a', t: `15% grade or steeper: <b>${fmt(d.ground.steep_ac)} acres</b>` },
              { col: '#4da3ff', t: `FEMA 1% annual-chance floodplain: <b>${fmt(d.ground.flood_ac)} acres</b>` },
              { col: '#5fd3e6', t: 'The appraisal district’s drawn outline', cls: 'ln' }], x);
    } else { $('#map').style.opacity = 0; }
    showPanel(sc, t, cues, 1);
  },

  water(sc, t, cues, T) {
    show3D(null);
    const Q = P[sc.prop], d = Q.d;
    clearMap(); $('#map').style.opacity = 1;
    const rect = { x: 0, y: 0, w: 1110, h: H };
    const v0 = fitView(d.tract.bbox, rect, 1.25), v1 = fitView(d.wide.bbox, rect, .98);
    const zf = ease((t - .2) / 3.2); live(0, 3.6);
    const V = lerpView(v0, v1, zf, rect);
    mx.fillStyle = '#0b141a'; mx.fillRect(0, 0, W, H);
    mx.save(); mx.beginPath(); mx.rect(0, 0, rect.w + 30, H); mx.clip();
    drawImg(V, Q.hill, d.wide.bbox, .3);
    if (zf < 1) drawImg(V, Q.naip, d.tract.bbox, .55 * (1 - zf));
    for (const r of d.wide.roads) { pathOf(V, r.path); mx.strokeStyle = 'rgba(201,214,219,.35)'; mx.lineWidth = 1.2; mx.stroke(); }
    const r2 = fadeIn(t, 1.4, .6), r5 = fadeIn(t, 2.2, .6);
    mx.setLineDash([7, 6]); mx.lineWidth = 1.6;
    if (r2 > 0) { mx.globalAlpha = r2; ringsPath(V, d.wide.rings['2']); mx.strokeStyle = '#c9d6db'; mx.stroke(); }
    if (r5 > 0) { mx.globalAlpha = r5; ringsPath(V, d.wide.rings['5']); mx.strokeStyle = '#8fa4ad'; mx.stroke(); }
    mx.setLineDash([]); mx.globalAlpha = 1;
    ringsPath(V, d.tract.outline); mx.fillStyle = 'rgba(95,211,230,.10)'; mx.fill('evenodd'); mx.strokeStyle = '#5fd3e6'; mx.lineWidth = 2.4; mx.stroke();
    const N = d.wells.length;
    const order = d.wells.map((w, i) => i).sort((a, b) => d.wells[a].dist_mi - d.wells[b].dist_mi);
    const logsK = at(cues, sc.logsAt), dim = smooth((t - logsK) / .7);
    live(logsK, .7);
    order.forEach((wi, rank) => {
      const w = d.wells[wi], a = 1.6 + 2.4 * (rank / Math.max(1, N));
      const op = fadeIn(t, a, .35); if (op <= 0) return;
      const col = YIELD_COL(w.gpm), rr = w.gpm == null ? 3 : 2.6 + Math.min(10, Math.sqrt(Math.max(0, w.gpm)) * .95);
      mx.globalAlpha = op;
      mx.beginPath(); mx.arc(V.x(w.x), V.y(w.y), rr * (.6 + .4 * op), 0, Math.PI * 2);
      if (col) { mx.fillStyle = col; mx.fill(); mx.lineWidth = .8; mx.strokeStyle = 'rgba(0,0,0,.55)'; mx.stroke(); }
      else { mx.lineWidth = 1.2; mx.strokeStyle = '#7d929b'; mx.stroke(); }
      mx.globalAlpha = 1;
    });
    if (r2 > .5) pill(V.x(d.wide.rings.lab2[0]), V.y(d.wide.rings.lab2[1]), '2 MILES', '#c9d6db', r2, 'center');
    if (r5 > .5) pill(V.x(d.wide.rings.lab5[0]), V.y(d.wide.rings.lab5[1]), '5 MILES', '#8fa4ad', r5, 'center');
    const hi = fadeIn(t, at(cues, sc.markAt), .5);
    if (hi > 0) d.logs.forEach((lg, i) => {
      const x = V.x(lg.x), y = V.y(lg.y);
      mx.globalAlpha = hi; mx.beginPath(); mx.arc(x, y, 15, 0, Math.PI * 2); mx.lineWidth = 2.5; mx.strokeStyle = '#fff'; mx.stroke(); mx.globalAlpha = 1;
      pill(x + 18, y - 16, `${i + 1} · ${fmt(lg.gpm)} gpm`, '#ffb648', hi);
    });
    mx.restore(); edge(rect.w);
    legend([{ col: '#ff7a45', t: '100 gpm or more reported', cls: 'dot' }, { col: '#ffb648', t: '35 to 99 gpm reported', cls: 'dot' },
            { col: '#7d929b', t: 'under 35 gpm', cls: 'dot' }, { col: '#5fd3e6', t: 'the tract’s drawn outline', cls: 'ln' }], 1 - dim);
    if (dim > 0) { mx.fillStyle = `rgba(7,12,16,${.72 * dim})`; mx.fillRect(0, 0, W, H); }
    showPanel(sc, t, cues, 1 - dim);
    const lg = layer('logs', dim > 0 ? 1 : 0);
    if (dim > 0) {
      if (lg.dataset.id !== sc.id) { lg.innerHTML = d.logs.map((l, i) => logCard(l, i)).join(''); lg.dataset.id = sc.id; }
      lg.querySelectorAll('.log').forEach((el, i) => { el.style.opacity = fadeIn(t, at(cues, sc.logCues[i]) - .15, .5); });
    }
  },

  power(sc, t, cues, T) {
    show3D(null);
    const Q = P[sc.prop], d = Q.d, pw = d.power;
    clearMap(); $('#map').style.opacity = 1;
    const rect = { x: 0, y: 0, w: 1110, h: H };
    const v1 = fitView(sc.view, rect, 1.0), v0 = [v1[0], v1[1], v1[2] * 1.12];
    const zf = ease(t / 3); live(0, 3);
    const V = lerpView(v0, v1, zf, rect);
    mx.fillStyle = '#0b141a'; mx.fillRect(0, 0, W, H);
    mx.save(); mx.beginPath(); mx.rect(0, 0, rect.w + 30, H); mx.clip();
    drawImg(V, Q.hill, d.wide.bbox, .3);
    for (const r of d.wide.roads) { pathOf(V, r.path); mx.strokeStyle = 'rgba(201,214,219,.3)'; mx.lineWidth = 1.1; mx.stroke(); }
    ringsPath(V, d.tract.outline); mx.fillStyle = 'rgba(95,211,230,.12)'; mx.fill('evenodd'); mx.strokeStyle = '#5fd3e6'; mx.lineWidth = 2.4; mx.stroke();
    const lf = (t - .8) / 1.8; live(.8, 1.8);
    for (const l of pw.lines) {
      partialPath(V, l.path, lf); mx.strokeStyle = 'rgba(0,0,0,.6)'; mx.lineWidth = 5; mx.stroke();
      partialPath(V, l.path, lf); mx.strokeStyle = KV_COL(l.kv); mx.lineWidth = 2.6; mx.stroke();
    }
    const so = fadeIn(t, 2.2, .5);
    if (so > 0) for (const s of pw.subs) {
      mx.globalAlpha = so; const x = V.x(s.x), y = V.y(s.y);
      mx.fillStyle = '#fff'; mx.strokeStyle = '#0b141a'; mx.lineWidth = 2; mx.beginPath(); mx.rect(x - 6, y - 6, 12, 12); mx.fill(); mx.stroke();
      mx.globalAlpha = 1;
    }
    let lineBox = null;
    const nl = fadeIn(t, at(cues, sc.lineAt), .5);
    if (nl > 0 && pw.nearest_line && pw.nearest_line.dist_mi > 0.02) {
      mx.globalAlpha = nl; mx.setLineDash([6, 5]); mx.lineWidth = 2;
      pathOf(V, [pw.nearest_line.from, pw.nearest_line.to]); mx.strokeStyle = '#fff'; mx.stroke(); mx.setLineDash([]); mx.globalAlpha = 1;
      const mxp = (pw.nearest_line.from[0] + pw.nearest_line.to[0]) / 2, myp = (pw.nearest_line.from[1] + pw.nearest_line.to[1]) / 2;
      const txt = `${fmt(pw.nearest_line.dist_mi, 1)} mi · ${pw.nearest_line.kv ? pw.nearest_line.kv + ' kV' : 'line'}`;
      lineBox = pillBox(V.x(mxp) + 10, V.y(myp), txt);
      pill(V.x(mxp) + 10, V.y(myp), txt, KV_COL(pw.nearest_line.kv), nl);
    }
    const ns = fadeIn(t, at(cues, sc.subAt), .5);
    if (ns > 0 && pw.nearest_sub) {
      const s = pw.nearest_sub;
      mx.globalAlpha = ns; mx.setLineDash([6, 5]); mx.lineWidth = 2;
      pathOf(V, [s.from, [s.x, s.y]]); mx.strokeStyle = '#fff'; mx.stroke(); mx.setLineDash([]); mx.globalAlpha = 1;
      mx.beginPath(); mx.arc(V.x(s.x), V.y(s.y), 13, 0, Math.PI * 2); mx.lineWidth = 2.5; mx.strokeStyle = `rgba(255,255,255,${ns})`; mx.stroke();
      // HIFLD writes -999999 where it has no voltage: no voltage is shown then, and the panel says it is not recorded
      const txt = `substation · ${fmt(s.dist_mi, 1)} mi${s.max_kv > 0 ? ' · ' + s.max_kv + (s.min_kv > 0 && s.min_kv !== s.max_kv ? '/' + s.min_kv : '') + ' kV' : ''}`;
      let px = V.x(s.x) + 16, py = V.y(s.y) - 16;
      if (hit(pillBox(px, py, txt), lineBox)) py = lineBox.y0 + lineBox.h + 21;     // under the line's label, not on it
      pill(px, py, txt, '#ffffff', ns);
    }
    mx.restore(); edge(rect.w);
    const kvs = [...new Set(pw.lines.map((l) => l.kv))].sort((a, b) => (b ?? 0) - (a ?? 0));
    legend([...kvs.map((kv) => ({ col: KV_COL(kv), t: kv ? `${kv} kV transmission line` : 'transmission line, voltage not recorded', cls: 'ln' })),
            { col: '#ffffff', t: 'substation (HIFLD)' }, { col: '#5fd3e6', t: 'the tract’s drawn outline', cls: 'ln' }], 1, 'tl');
    showPanel(sc, t, cues, 1);
  },

  compare(sc, t, cues) {
    show3D(null); $('#map').style.opacity = 0;
    const e = layer('cmp', fadeIn(t, 0, .6));
    if (e.dataset.id !== sc.id) { e.innerHTML = sc.html; e.dataset.id = sc.id; }
    e.querySelectorAll('[data-k]').forEach((el) => { el.style.opacity = fadeIn(t, at(cues, +el.dataset.k, +(el.dataset.f || 0)) - .1); });
    e.querySelectorAll('tr:not([data-k])').forEach((el) => { el.style.opacity = 1; });
  },
};

const LITHO = { limestone: '#8fb3c9', dolomite: '#9fc1a8', sand: '#e9c46a', gravel: '#d4a373', clay: '#a47551', shale: '#6c7a84', granite: '#e5989b', other: '#b8b8b8' };
function logCard(l, i) {
  const depth = Math.max(l.depth_ft || 0, ...l.lithology.map((r) => r.bottom_ft || 0), 50);
  const Hs = 300, top = 8, sx = 54, bw = 64, s = (Hs - top - 6) / depth, y = (ft) => top + ft * s;
  let svg = `<svg width="448" height="${Hs + 6}" viewBox="0 0 448 ${Hs + 6}">`;
  const tick = depth > 900 ? 200 : depth > 400 ? 100 : 50;
  for (let f = 0; f <= depth; f += tick) svg += `<line x1="${sx - 6}" x2="${sx}" y1="${y(f)}" y2="${y(f)}" stroke="#6f8790"/><text x="${sx - 10}" y="${y(f) + 4}" text-anchor="end" font-family="IBM Plex Mono" font-size="11" fill="#8fa4ad">${f}</text>`;
  let lastLab = -99;
  for (const r of l.lithology) {
    if (r.top_ft == null || r.bottom_ft == null || r.bottom_ft <= r.top_ft) continue;
    const y0 = y(r.top_ft), y1 = y(Math.min(r.bottom_ft, depth));
    svg += `<rect x="${sx}" y="${y0}" width="${bw}" height="${Math.max(.8, y1 - y0)}" fill="${LITHO[r.cls] || LITHO.other}" stroke="#0b141a" stroke-width=".6"/>`;
    const mid = (y0 + y1) / 2;
    if (mid - lastLab >= 13.5 && r.desc) {
      const d0 = r.desc === r.desc.toUpperCase() ? r.desc.toLowerCase() : r.desc;
      const txt = d0.length > 40 ? d0.slice(0, 39) + '…' : d0;
      svg += `<text x="${sx + bw + 10}" y="${mid + 4}" font-family="IBM Plex Sans" font-size="11.5" fill="#c9d6db">${esc(txt)}</text>`;
      lastLab = mid;
    }
  }
  for (const [a, b] of l.water_zones || []) {
    if (a == null || isNaN(a)) continue;
    const y0 = y(Math.min(a, depth)), y1 = y(Math.min(b ?? a, depth));
    svg += `<rect x="${sx - 4}" y="${y0 - 1}" width="4" height="${Math.max(3, y1 - y0 + 2)}" fill="#4dc3ff"/>`;
  }
  if (l.level_ft != null && l.level_ft <= depth) {
    const yy = y(l.level_ft);
    svg += `<path d="M${sx + bw + 2} ${yy} l9 -6 v12 z" fill="#4dc3ff"/><line x1="${sx}" x2="${sx + bw}" y1="${yy}" y2="${yy}" stroke="#4dc3ff" stroke-width="2"/>`;
  }
  svg += '</svg>';
  const yieldTxt = l.form === 'range' && l.gpm_low != null ? `${fmt(l.gpm_low)}–${fmt(l.gpm_high)}` : fmt(l.gpm);
  const formTxt = { number: 'as reported', 'at least': 'reported as at least', approximate: 'approximate', range: 'a range' }[l.form] || l.form;
  const testTxt = { Pump: 'pumping test', Jetted: 'jetted while drilling', Bailer: 'bailer test', Estimated: 'driller’s estimate', Unknown: 'test not recorded', Other: 'other test' }[l.test] || (l.test || '').toLowerCase();
  const where = l.on_tract ? 'ON THE TRACT' : `${fmt(l.dist_mi, 1)} MI ${(l.dir || '').toUpperCase()}`;
  const water = (l.strata || '').trim();
  return `<div class="log"><div class="h"><span>WELL ${i + 1} · REPORT ${esc(l.report)}</span><span>${esc(where)}</span></div>
    <div class="sub">${l.completed ? 'Completed ' + esc(l.completed.slice(0, 4)) + ' · ' : ''}${esc((l.use || 'use not stated').toLowerCase())} · drilled to ${fmt(depth)} ft${l.level_ft != null ? ` · water at ${fmt(l.level_ft)} ft while drilling` : ''}${water ? ` · the driller on the water: “${esc(water.toLowerCase())}”` : ''}</div>
    <div class="yl"><div class="g">${yieldTxt}<small> gpm</small></div><div class="t">${esc(testTxt)}<br>${esc(formTxt)}</div></div>
    ${svg}<div class="f">TWDB Submitted Drillers' Reports · the driller's log as filed · a test-day figure, not a sustained rate</div></div>`;
}

// ------------------------------------------------------------------------------------------------ seek
let lastId = null;
window.seek = function (id, t, cues, T, durs) {
  const sc = { id, ...FILM.scenes[id] };
  busy = []; DURS = durs || [];
  if (id !== lastId) {
    for (const L of LAYERS) { const e = $('#' + L); e.style.opacity = 0; }
    $('#labels').innerHTML = ''; $('#map').style.opacity = 0; show3D(null); clearMap(); built = null; lastId = id;
  }
  for (const L of ['labels', 'legend', 'panel', 'funnel', 'logs', 'cmp', 'sec', 'card']) { if (L !== 'labels') $('#' + L).style.opacity = 0; }
  SCENES[sc.kind](sc, t, cues, T);
  const fd = sc.fadeIn ? 1 - smooth(t / .5) : 0;
  if (sc.fadeIn) live(0, .5);
  const fo = sc.fadeOut ? smooth((t - (T - .5)) / .5) : 0;
  if (sc.fadeOut) live(T - .5, .5);
  $('#fade').style.opacity = Math.max(fd, fo);
  const moving = busy.some(([a, b]) => t >= a - .02 && t <= b + .02);
  // the next time anything starts to change, so a recorder can skip a still stretch without drawing it
  const next = Math.min(1e9, ...busy.map(([a]) => a).filter((a) => a > t + .001));
  return { moving, next: next >= 1e9 ? null : next,
           sig: moving ? `${id}|${t.toFixed(4)}` : `${id}|still|${busy.filter(([a, b]) => b < t).length}` };
};
load().catch((e) => { window.__error = String(e && e.stack || e); });
