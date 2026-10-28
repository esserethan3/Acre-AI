'use strict';
// The developer demonstration's stage: every scene drawn at an exact time. The recorder calls seek(scene, t, cues, T, durs)
// and captures the frame; nothing moves on its own clock, so a frame is the same however long it takes to render.
//
// Four kinds of scene:
//   card  a full-screen card of text (the title, a chapter's question, the plan, a list), its parts revealed line by line;
//   img   real pictures in panes: portal screens captured from the running product, and documents (a recorded scan, a
//         published rule, the state's well report), each with a camera that moves between rectangles and highlights that
//         draw over the passage the narration reads;
//   svg   maps and charts drawn from Acre AI's own data (labelled as drawn), their layers revealed line by line;
//   fly   the tract's terrain in 3D (the earlier Hill Country film's code), NAIP draped on USGS 3DEP.
const W = 1600, H = 810, DPR = 1.2, EX = 1.6;
const $ = (s) => document.querySelector(s);
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const smooth = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
const ease = (x) => { x = clamp(x, 0, 1); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const lerp = (a, b, f) => a + (b - a) * f;
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

let FILM = null;
const IMG = {}, P = {}, KEEP = [];
let PENDING = null;           // a scene just built whose pictures are still arriving: seek() waits for it before it returns
let busy = [];
const live = (a, d) => { busy.push([a, a + d]); };
let CUES = [], DURS = [];
const at = (k, f = 0) => k == null ? 0 : (k < CUES.length ? CUES[k] + (f || 0) * (DURS[k] || 0) : 1e9);
const atS = (s) => s == null ? null : (typeof s === 'number' ? s : at(s.k, s.f));
function fadeIn(t, start, dur = .5) { live(start, dur); return smooth((t - start) / dur); }
function fadeWin(t, a, b, d = .5) { let o = fadeIn(t, a, d); if (b != null) { live(b, d); o = Math.min(o, 1 - smooth((t - b) / d)); } return o; }

function img(src) { return new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error(src)); i.src = src; }); }
// every <image> under root loaded (or failed, or 3 s gone), then two frames painted: a drawn map is never captured before its raster
function settle(root) {
  const ims = [...root.querySelectorAll('image')];
  const one = (im) => new Promise((ok) => { im.addEventListener('load', ok, { once: true }); im.addEventListener('error', ok, { once: true }); setTimeout(ok, 3000); });
  return Promise.all(ims.map(one)).then(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok))));
}

async function load() {
  FILM = await (await fetch('film.json')).json();
  await Promise.all(Object.entries(FILM.images).map(async ([k, v]) => { IMG[k] = await img(v.src); }));
  // the rasters the drawn maps lay under their layers (aerial, hillshade), loaded and decoded before the first frame
  const hrefs = new Set();
  for (const svg of Object.values(FILM.svgs || {})) for (const m of svg.matchAll(/<image[^>]*?href="([^"]+)"/g)) hrefs.add(m[1]);
  await Promise.all([...hrefs].map(async (h) => { const i = await img(h); try { await i.decode(); } catch (e) { /* drawn anyway */ } KEEP.push(i); }));
  for (const p of FILM.props || []) {
    const base = `data/${p.key}/`;
    const d = await (await fetch(base + 'data.json')).json();
    const dem = new Float32Array(await (await fetch(base + 'dem.bin')).arrayBuffer());
    const naip = await img(base + 'naip.jpg');
    P[p.key] = { meta: p, d, dem, naip };
  }
  for (const f of ['400 20px "IBM Plex Sans"', '500 20px "IBM Plex Sans"', '600 20px "IBM Plex Sans"', '700 20px "IBM Plex Sans"',
                   '400 20px "IBM Plex Mono"', '500 20px "IBM Plex Mono"']) await document.fonts.load(f);
  await document.fonts.ready;
  initGL();
  for (const k in P) buildTerrain(P[k]);
  window.__ready = true;
}

// ------------------------------------------------------------------------------------------------ 3D (the earlier film's)
let R, S3, CAM;
function initGL() {
  R = new THREE.WebGLRenderer({ canvas: $('#gl'), antialias: true, alpha: true, preserveDrawingBuffer: true });
  R.setPixelRatio(DPR); R.setSize(W, H, false); R.outputEncoding = THREE.sRGBEncoding; R.setClearColor(0x000000, 0);
  S3 = new THREE.Scene();
  CAM = new THREE.PerspectiveCamera(34, W / H, 20, 120000);
  S3.add(new THREE.HemisphereLight(0xe8f0f6, 0x40372a, 0.74));
  const sun = new THREE.DirectionalLight(0xfff1dc, 0.8); sun.position.set(-0.8, 1.05, -0.6); S3.add(sun);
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
  Q.mesh = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ map: tex }));
  Q.grp = new THREE.Group(); Q.grp.add(Q.mesh);
  const ow = Math.max(14, Q.span / 300);
  Q.outlineEdge = t.outline.map((poly) => ribbon(Q, poly[0], ow * 2.1, 0x03161c, 0.55, 4, true));
  Q.outline = t.outline.map((poly) => ribbon(Q, poly[0], ow, 0xa8f6ff, 1.0, 5, true));
  const box = [x0 + 30, y0 + 30, x1 - 30, y1 - 30];
  Q.creeks = [];
  for (const c of t.creeks) for (const piece of clipPath(c.path, box)) {
    if (piece.length < 2) continue;
    const named = !!c.name;
    Q.creeks.push(ribbon(Q, piece, named ? Math.max(10, Q.span / 650) : Math.max(6, Q.span / 1300), named ? 0x2f9dff : 0x2a7fc4, named ? 1 : 0.8, 4, false));
  }
  for (const o of [...Q.outlineEdge, ...Q.outline, ...Q.creeks]) Q.grp.add(o.mesh);
  Q.grp.visible = false;
  S3.add(Q.grp);
}
function hGrid(Q, X, Y) {
  const t = Q.d.tract, [x0, , , y1] = t.bbox, res = t.dem.res, g = Q.grid;
  const fc = ((X - x0) / res - .5) / g.step, fr = ((y1 - Y) / res - .5) / g.step;
  const c0 = clamp(Math.floor(fc), 0, g.nx - 2), r0 = clamp(Math.floor(fr), 0, g.nz - 2);
  const u = clamp(fc - c0, 0, 1), v = clamp(fr - r0, 0, 1), i = r0 * g.nx + c0;
  return (g.h[i] * (1 - u) + g.h[i + 1] * u) * (1 - v) + (g.h[i + g.nx] * (1 - u) + g.h[i + g.nx + 1] * u) * v;
}
function densify(path, step) {
  const out = [path[0]];
  for (let i = 1; i < path.length; i++) {
    const [ax, ay] = path[i - 1], [bx, by] = path[i], n = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / step));
    for (let k = 1; k <= n; k++) out.push([ax + (bx - ax) * k / n, ay + (by - ay) * k / n]);
  }
  return out;
}
function clipPath(path, b) {
  const pieces = []; let cur = [];
  for (const p of path) { const inb = p[0] >= b[0] && p[0] <= b[2] && p[1] >= b[1] && p[1] <= b[3]; if (inb) cur.push(p); else { if (cur.length > 1) pieces.push(cur); cur = []; } }
  if (cur.length > 1) pieces.push(cur);
  return pieces;
}
function ribbon(Q, path, width, color, opacity, lift, closed) {
  const pts = densify(closed ? [...path, path[0]] : path, Q.span / 600);
  const n = pts.length, pos = new Float32Array(n * 2 * 3), len = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const [x, y] = pts[i], [px, py] = pts[Math.max(0, i - 1)], [qx, qy] = pts[Math.min(n - 1, i + 1)];
    let dx = qx - px, dy = qy - py; const L = Math.hypot(dx, dy) || 1; dx /= L; dy /= L;
    const nxv = -dy * width / 2, nyv = dx * width / 2, z = (hGrid(Q, x, y) - Q.zb) * EX + lift;
    pos.set([x + nxv - Q.cx, z, -(y + nyv - Q.cy), x - nxv - Q.cx, z, -(y - nyv - Q.cy)], 6 * i);
    len[i] = i ? len[i - 1] + Math.hypot(x - pts[i - 1][0], y - pts[i - 1][1]) : 0;
  }
  const idx = new Uint32Array((n - 1) * 6);
  for (let i = 0; i < n - 1; i++) idx.set([2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 2, 2 * i + 1, 2 * i + 3], 6 * i);
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setIndex(new THREE.BufferAttribute(idx, 1));
  const mat = new THREE.MeshBasicMaterial({ color, transparent: opacity < 1, opacity, depthTest: true, side: THREE.DoubleSide });
  return { mesh: new THREE.Mesh(g, mat), mat, len, n, total: len[n - 1] };
}
function reveal(rib, f) {
  if (f >= 1) { rib.mesh.geometry.setDrawRange(0, Infinity); return; }
  const want = rib.total * clamp(f, 0, 1);
  let k = 0; while (k < rib.n - 1 && rib.len[k + 1] <= want) k++;
  rib.mesh.geometry.setDrawRange(0, k * 6);
}
function camOrbit(Q, az, el, distF, shift = 0) {
  const tY = (hGrid(Q, Q.cx, Q.cy) - Q.zb) * EX * 0.6;
  const Rr = Q.span * distF, a = az * Math.PI / 180, e = el * Math.PI / 180;
  CAM.position.set(Math.sin(a) * Math.cos(e) * Rr, tY + Math.sin(e) * Rr, Math.cos(a) * Math.cos(e) * Rr);
  CAM.near = Math.max(10, Rr * 0.02); CAM.far = Rr * 6; CAM.setViewOffset(W, H, shift, 0, W, H); CAM.updateProjectionMatrix();
  CAM.lookAt(0, tY, 0);
}
function show3D(Q) { for (const k in P) P[k].grp.visible = P[k] === Q; $('#gl').style.opacity = Q ? 1 : 0; }

// ------------------------------------------------------------------------------------------------ overlays
const LAYERS = ['calls', 'legend', 'note', 'pat', 'src', 'tag', 'sec', 'card', 'svgwrap'];
function layer(id, op) { const e = $('#' + id); e.style.opacity = op; return e; }
let built = {};
function once(key, fn) { if (!built[key]) { fn(); built[key] = true; } }
// of items cued by line ({k, f}), the last whose cue has come (an item without k is there from the start), or null
function cued(items, t) {
  let cur = null;
  for (const it of items) if (it.k == null || t >= at(it.k, it.f)) cur = it;
  for (const it of items) { if (it.k != null) live(at(it.k, it.f), .5); if (it.until != null) live(atS(it.until), .5); }
  return cur;
}

function overlays(sc, t, T) {
  if (sc.tag) {
    const e = layer('tag', fadeIn(t, .15, .5));
    once('tag', () => { e.textContent = sc.tag; e.className = 'layer ' + (sc.tagCls || ''); });
  }
  if (sc.src) {
    const s = sc.src; const items = Array.isArray(s) ? s : [{ t: s }];
    // a scene can change its source line as its panes change: the last item whose cue has come
    const cur = cued(items, t) || items[0];
    const e = layer('src', fadeIn(t, .25, .5));
    if (e.dataset.t !== cur.t) { e.textContent = cur.t; e.dataset.t = cur.t; }
  }
  if (sc.note) {
    // a note shows from its cue (never before it) and, given one, leaves at its "until"
    const items = Array.isArray(sc.note) ? sc.note : [{ t: sc.note }];
    const cur = cued(items, t), first = items[0].k == null ? .2 : at(items[0].k, items[0].f);
    const end = cur && cur.until != null ? atS(cur.until) : null;
    const e = layer('note', cur ? fadeWin(t, Math.max(.2, first), end, .5) : 0);
    if (sc.notePos) once('notePos', () => Object.assign(e.style, sc.notePos));
    if (cur) {
      const html = cur.t + (cur.s ? `<small>${cur.s}</small>` : '');
      if (e.dataset.h !== html) { e.innerHTML = html; e.dataset.h = html; }
    }
  }
  if (sc.pattern) {
    // the records pattern for one instrument, over the picture: its rows arrive with the narration, and a glow can pass
    // down the six step names when the voice names the pattern itself
    const pt = sc.pattern;
    const e = layer('pat', fadeIn(t, at(pt.k, pt.f), .6));
    once('pat', () => {
      e.innerHTML = `<div class="box"><div class="eyebrow">${esc(pt.eyebrow || '')}</div><h3>${esc(pt.title)}</h3>` +
        pt.rows.map((r, i) => `<div class="r ${r.cls || ''}" data-i="${i}"><b>${esc(r.h)}<i></i></b><span>${r.t}</span></div>`).join('') + '</div>';
    });
    e.querySelectorAll('.r').forEach((el) => {
      const i = +el.dataset.i, r = pt.rows[i];
      el.style.opacity = fadeIn(t, at(r.k, r.f), .45);
      el.querySelector('i').style.opacity = pt.glow ? fadeIn(t, at(pt.glow.k, (pt.glow.f || 0) + (pt.glow.df || .1) * i), .35) : 0;
    });
  }
  if (sc.sec) {
    const a = sc.sec.from ?? .3, b = sc.sec.to ?? 5.4;
    const op = Math.min(fadeIn(t, a, .6), 1 - smooth((t - b) / .6)); live(b, .6);
    const e = layer('sec', op);
    once('sec', () => { e.innerHTML = `<div class="n">${esc(sc.sec.n)}</div><h2>${esc(sc.sec.h)}</h2><div class="rule"></div><p>${esc(sc.sec.p || '')}</p>`; });
  }
  if (sc.calls && sc.calls.length) {
    const e = layer('calls', 1);
    once('calls', () => { e.innerHTML = sc.calls.map((c, i) => `<div class="c ${c.cls || ''}" data-i="${i}" style="left:${c.at[0]}px;top:${c.at[1]}px${c.w ? `;width:${c.w}px` : ''}">${c.small ? `<small>${c.small}</small>` : ''}${c.text}</div>`).join(''); });
    e.querySelectorAll('.c').forEach((el) => { const c = sc.calls[+el.dataset.i]; el.style.opacity = fadeWin(t, at(c.k, c.f), c.until ? atS(c.until) : null, .45); });
  }
  if (sc.legend) {
    const first = Math.min(...sc.legend.map((r) => (r.k == null ? .3 : at(r.k, r.f))));   // the box arrives with its first row, never empty
    const e = layer('legend', fadeIn(t, first, .45));
    if (sc.legendPos) Object.assign(e.style, sc.legendPos);
    once('legend', () => { e.innerHTML = sc.legend.map((r, i) => `<div class="row" data-i="${i}"><i class="${r.cls || ''}" style="background:${r.col}${r.border ? ';border:2px solid ' + r.border : ''}"></i>${r.t}</div>`).join(''); });
    e.querySelectorAll('.row').forEach((el) => { const r = sc.legend[+el.dataset.i]; el.style.opacity = r.k == null ? 1 : fadeIn(t, at(r.k, r.f), .45); });
  }
}

// ------------------------------------------------------------------------------------------------ img: panes with a camera
const cv = $('#cv'), cx = cv.getContext('2d');
function clearCv() { cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, cv.width, cv.height); cx.setTransform(DPR, 0, 0, DPR, 0, 0); }
const MOVE = 1.7;

function camAt(cams, t, im) {
  // the camera rectangle at t: each keyframe starts a move from where the camera is to its rectangle
  const ks = cams.map((c) => ({ t: atS(c.at ?? (c.k == null ? 0 : { k: c.k, f: c.f })), r: c.r, d: c.d || MOVE })).sort((a, b) => a.t - b.t);
  let r = ks.length ? ks[0].r : [0, 0, im.width, im.height];
  for (let i = 1; i < ks.length; i++) {
    const k = ks[i]; live(k.t, k.d);
    if (t <= k.t) break;
    const f = ease((t - k.t) / k.d);
    r = r.map((v, j) => lerp(v, k.r[j], f));
  }
  return r;
}

function fitRect(r, box) {
  // widen or heighten the camera rectangle to the pane's proportions, about its centre
  const [x, y, w, h] = r, ar = box[2] / box[3];
  if (w / h > ar) { const nh = w / ar; return [x, y - (nh - h) / 2, w, nh]; }
  const nw = h * ar; return [x - (nw - w) / 2, y, nw, h];
}

function roundRect(x, y, w, h, r) { cx.beginPath(); cx.moveTo(x + r, y); cx.arcTo(x + w, y, x + w, y + h, r); cx.arcTo(x + w, y + h, x, y + h, r); cx.arcTo(x, y + h, x, y, r); cx.arcTo(x, y, x + w, y, r); cx.closePath(); }

const HL = { amber: ['rgba(255,182,72,.28)', '#ffb648'], cyan: ['rgba(95,211,230,.22)', '#5fd3e6'], red: ['rgba(255,107,93,.22)', '#ff6b5d'], green: ['rgba(63,179,127,.24)', '#3fb37f'] };

function drawPane(p, t) {
  const im = IMG[p.img]; if (!im) return;
  const a0 = p.show ? atS(p.show) : 0, a1 = p.hide ? atS(p.hide) : null;
  const op = fadeWin(t, a0, a1, .55);
  if (op <= 0) return;
  const [bx, by, bw, bh] = p.rect;
  const cam = fitRect(camAt(p.cams || [{ r: [0, 0, im.width, im.height] }], t, im), p.rect);
  const s = bw / cam[2];
  const X = (u) => bx + (u - cam[0]) * s, Y = (v) => by + (v - cam[1]) * s;
  cx.save(); cx.globalAlpha = op;
  // the frame: a shadow, then the picture clipped to the pane
  cx.shadowColor = 'rgba(0,0,0,.55)'; cx.shadowBlur = 26; cx.shadowOffsetY = 10;
  cx.fillStyle = p.style === 'paper' ? '#fbfaf6' : '#f4f6f6';
  roundRect(bx, by, bw, bh, 6); cx.fill();
  cx.shadowColor = 'transparent';
  cx.save(); roundRect(bx, by, bw, bh, 6); cx.clip();
  cx.imageSmoothingEnabled = true; cx.imageSmoothingQuality = 'high';
  // only the part of the image inside the camera, so a huge screen is not drawn whole each frame
  const sx = clamp(cam[0], 0, im.width), sy = clamp(cam[1], 0, im.height);
  const ex = clamp(cam[0] + cam[2], 0, im.width), ey = clamp(cam[1] + cam[3], 0, im.height);
  if (ex > sx && ey > sy) cx.drawImage(im, sx, sy, ex - sx, ey - sy, X(sx), Y(sy), (ex - sx) * s, (ey - sy) * s);
  // highlights: a box drawn across the passage, left to right, at its cue; a spotlight dims the rest while it lasts
  const hs = (p.hls || []).map((h) => ({ ...h, a: atS(h.at ?? { k: h.k, f: h.f }), b: h.until ? atS(h.until) : null }));
  const spot = hs.filter((h) => h.spot && t >= h.a && (h.b == null || t < h.b + .5));
  if (spot.length) {
    const so = Math.min(...spot.map((h) => Math.min(smooth((t - h.a) / .6), h.b == null ? 1 : 1 - smooth((t - h.b) / .5))));
    cx.save(); cx.beginPath(); cx.rect(bx, by, bw, bh);
    for (const h of spot) for (const r of h.rects) cx.rect(X(r[0]) - 6, Y(r[1]) - 5, (r[2] - r[0]) * s + 12, (r[3] - r[1]) * s + 10);
    cx.fillStyle = `rgba(6,12,16,${.5 * so})`; cx.fill('evenodd'); cx.restore();
  }
  for (const h of hs) {
    const o = fadeWin(t, h.a, h.b, .5); if (o <= 0) continue;
    const g = smooth((t - h.a) / .7); live(h.a, .7);
    const [fill, line] = HL[h.kind || 'amber'];
    for (const r of h.rects) {
      const x = X(r[0]) - 5, y = Y(r[1]) - 4, w = (r[2] - r[0]) * s + 10, hh = (r[3] - r[1]) * s + 8;
      cx.globalAlpha = op * o;
      cx.fillStyle = fill; cx.fillRect(x, y, w * g, hh);
      cx.strokeStyle = line; cx.lineWidth = 2.2; cx.strokeRect(x, y, w * g, hh);
    }
    cx.globalAlpha = op;
  }
  cx.restore();
  if (p.style === 'paper' || p.border) { cx.strokeStyle = 'rgba(255,255,255,.18)'; cx.lineWidth = 1; roundRect(bx, by, bw, bh, 6); cx.stroke(); }
  cx.restore();
}

// ------------------------------------------------------------------------------------------------ scenes
const SCENES = {
  card(sc, t) {
    const e = layer('card', fadeIn(t, 0, .6));
    once('card', () => { e.innerHTML = sc.html; });
    e.querySelectorAll('[data-k]').forEach((el) => {
      const k = el.dataset.k === '' ? null : +el.dataset.k, f = el.dataset.f ? +el.dataset.f : 0;
      el.style.opacity = k == null ? 1 : fadeIn(t, at(k, f), .5);
    });
  },
  img(sc, t) {
    clearCv(); $('#cv').style.opacity = 1;
    for (const p of sc.panes) drawPane(p, t);
  },
  svg(sc, t) {
    clearCv(); $('#cv').style.opacity = 0;
    const wrap = layer('svgwrap', fadeIn(t, 0, .5));
    once('svg', () => { wrap.innerHTML = FILM.svgs[sc.svg]; PENDING = settle(wrap); });
    const svg = wrap.querySelector('svg');
    svg.querySelectorAll('[data-k]').forEach((g) => {
      const k = g.dataset.k === '' ? null : +g.dataset.k, f = g.dataset.f ? +g.dataset.f : 0;
      const u = g.dataset.uk != null ? at(+g.dataset.uk, g.dataset.uf ? +g.dataset.uf : 0) : null;
      g.style.opacity = k == null ? 1 : fadeWin(t, at(k, f), u, .55);
    });
    if (sc.cams) {
      const r = camAt(sc.cams, t, { width: 1600, height: 810 });
      svg.setAttribute('viewBox', fitRect(r, [0, 0, W, H]).map((v) => v.toFixed(2)).join(' '));
    }
  },
  fly(sc, t, T) {
    clearCv(); $('#cv').style.opacity = 0;
    const Q = P[sc.prop]; show3D(Q);
    const f = clamp(t / T, 0, 1); live(0, 1e9);
    const c = sc.cam;
    camOrbit(Q, lerp(c.az0, c.az1, ease(f)), lerp(c.el0, c.el1, ease(f)), lerp(c.d0, c.d1, ease(f)), c.shift || 0);
    for (const o of Q.outline) reveal(o, (t - .8) / 2.4);
    for (const o of Q.outlineEdge) reveal(o, (t - .8) / 2.4);
    for (const r of Q.creeks) { r.mat.opacity = .8; reveal(r, 1); }
    R.render(S3, CAM);
  },
};

// ------------------------------------------------------------------------------------------------ seek
let lastId = null;
window.seek = function (id, t, cues, T, durs) {
  const sc = { id, ...FILM.scenes[id] };
  busy = []; CUES = cues || []; DURS = durs || [];
  if (id !== lastId) {
    for (const L of LAYERS) { const e = $('#' + L); e.style.opacity = 0; e.innerHTML = ''; delete e.dataset.t; delete e.dataset.h; e.removeAttribute('style'); }
    show3D(null); clearCv(); built = {}; lastId = id;
  }
  if (sc.kind !== 'svg') layer('svgwrap', 0);
  if (sc.kind !== 'card') layer('card', 0);
  SCENES[sc.kind](sc, t, T);
  overlays(sc, t, T);
  const fd = sc.fadeIn ? 1 - smooth(t / .5) : 0;
  if (sc.fadeIn) live(0, .5);
  const fo = sc.fadeOut ? smooth((t - (T - .6)) / .6) : 0;
  if (sc.fadeOut) live(T - .6, .6);
  $('#fade').style.opacity = Math.max(fd, fo);
  const moving = busy.some(([a, b]) => t >= a - .02 && t <= b + .02);
  const next = Math.min(1e9, ...busy.map(([a]) => a).filter((a) => a > t + .001));
  const res = { moving, next: next >= 1e9 ? null : next,
                sig: moving ? `${id}|${t.toFixed(4)}` : `${id}|still|${busy.filter(([a, b]) => b < t).length}` };
  if (PENDING) { const p = PENDING; PENDING = null; return p.then(() => res); }
  return res;
};
load().catch((e) => { window.__error = String(e && e.stack || e); });
