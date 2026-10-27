// Record the film stage frame by frame: node record.js <stage url> <timeline.json> <take dir> [--only id,id] [--at id:t,id:t] [--fps 30]
// Each frame is drawn by the page's seek() at an exact time and captured; a frame identical to the last one (the page
// says so) is not captured again, and the assembler holds the last frame until the next. Writes <take>/frames/*.jpg and
// <take>/frames.json in the form the films' assembler reads (slow 1, t0 0: frame times are film times).
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');

(async () => {
  const [url, tlPath, take] = process.argv.slice(2, 5);
  const arg = (k) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null; };
  const only = arg('--only') ? new Set(arg('--only').split(',')) : null;
  const atList = arg('--at') ? arg('--at').split(',').map((s) => { const [id, t] = s.split(':'); return [id, parseFloat(t)]; }) : null;
  const FPS = parseFloat(arg('--fps') || '30');
  const PREFIX = arg('--prefix') || '', JSONNAME = arg('--json') || 'frames.json';
  const tl = JSON.parse(fs.readFileSync(tlPath, 'utf8'));
  fs.mkdirSync(path.join(take, 'frames'), { recursive: true });
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 810 }, deviceScaleFactor: 1.2 });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => console.error('pageerror', e.message));
  page.on('console', (m) => { if (m.type() === 'error') console.error('console', m.text()); });
  await page.goto(url);
  await page.waitForFunction(() => window.__ready || window.__error, null, { timeout: 180000 });
  const err = await page.evaluate(() => window.__error);
  if (err) { console.error('stage failed:', err); process.exit(1); }
  const cdp = await ctx.newCDPSession(page);
  const shot = async (file) => {
    const r = await cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: 92, fromSurface: true, captureBeyondViewport: false });
    fs.writeFileSync(file, Buffer.from(r.data, 'base64'));
  };
  const lines = {};
  for (const l of tl.lines) (lines[l.scene] = lines[l.scene] || []).push(l);
  const frames = [];
  let n = 0, last = null, t0 = Date.now();
  if (atList) {
    for (const [id, t] of atList) {
      const sc = tl.scenes.find((s) => s.scene === id);
      const ls = lines[id] || [];
      await page.evaluate(async ([id, t, c, T, d]) => (await window.seek(id, t, c, T, d)).sig, [id, t, ls.map((l) => l.rel - sc.start), sc.end - sc.start, ls.map((l) => l.dur)]);
      const f = path.join(take, 'frames', `${id}_${t.toFixed(1)}.jpg`);
      await shot(f); console.log('wrote', f);
    }
    await browser.close(); return;
  }
  for (const sc of tl.scenes) {
    if (only && !only.has(sc.scene)) continue;
    const ls = lines[sc.scene] || [];
    const cues = ls.map((l) => l.rel - sc.start), durs = ls.map((l) => l.dur), T = sc.end - sc.start;
    const steps = Math.ceil(T * FPS);
    let captured = 0, drawn = 0;
    for (let k = 0; k < steps;) {
      const t = k / FPS;
      const r = await page.evaluate(([id, t, c, T, d]) => window.seek(id, t, c, T, d), [sc.scene, t, cues, T, durs]);
      drawn++;
      if (r.sig !== last || k === 0) {
        const f = `${PREFIX}${String(n).padStart(6, '0')}.jpg`;
        await shot(path.join(take, 'frames', f));
        frames.push({ t: +(sc.start + t).toFixed(4), f }); n++; captured++; last = r.sig;
      }
      // a still picture holds until the next change begins: jump to the last step before it
      k = !r.moving && r.next != null ? Math.max(k + 1, Math.floor(r.next * FPS)) : !r.moving ? steps : k + 1;
    }
    console.log(`${sc.scene}: ${T.toFixed(1)} s, ${captured} frames captured, ${drawn} drawn of ${steps} steps (${((Date.now() - t0) / 1000).toFixed(0)} s so far)`);
    fs.writeFileSync(path.join(take, JSONNAME), JSON.stringify({ slow: 1, t0: 0, frames }));
  }
  fs.writeFileSync(path.join(take, JSONNAME), JSON.stringify({ slow: 1, t0: 0, frames }));
  await browser.close();
  console.log('done', n, 'frames in', ((Date.now() - t0) / 1000).toFixed(0), 's');
})();
