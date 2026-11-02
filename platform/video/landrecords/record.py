"""Record the Acre AI walkthrough with the land records desk: the statewide screen and the three Hill Country
tracts (the statewide film, kept), then twelve numbered sections in the style of the land-desk design mockup —
the abstract, advanced search, the matched tract, its documents, machine reading, analysis, pay zones and wells,
and the runsheet.

    python3 record.py <outdir> [--dry]

Drives the running portal (http://127.0.0.1:8320) in headless Chromium at 1440x810 CSS px x 4/3 (1920x1080
device px), captures frames through the CDP screencast, and writes:
  <outdir>/frames/NNNNN.jpg + frames.json   (timestamped frames)
  <outdir>/timeline.json                     (when each narration line plays, relative to the first frame)
Actions are cued to the narration: each scene's lines are laid out from the measured TTS durations, and the
scene's choreography awaits the start of the line it illustrates. --dry takes a screenshot at every cue instead.
"""
import asyncio, base64, json, math, os, sys, time
import requests
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.environ.get("ACRE_VIDEO_AUDIO", os.path.join(HERE, "audio"))
OUT = sys.argv[1]; DRY = "--dry" in sys.argv
FROM = os.environ.get("ACRE_FROM")      # dry runs only: start at this scene
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8320")
QUERY = "Texas, 500 acres or larger, develop and sell lots, score at least 65"
QUERY2 = "Hill Country, 500 acres or larger, develop and sell lots, score at least 60"
STRAT_QS = "use=residential&load_mw=10&water_afy=800&acres_min=500&acres_max=3000&strategy=develop_and_sell_lots"
LEAD, GAP, TAIL = 0.55, 0.38, 0.45
SLOW = 2.0          # everything timed runs at half speed while recording; the frames play back at double speed
DUR = {(d["scene"], d["i"]): d["dur"] for d in json.load(open(os.path.join(AUDIO, "durations.json")))}
NARR = json.load(open(os.path.join(HERE, "narration.json")))

INIT = r"""
(() => {
  if (window.__acreRec) return; window.__acreRec = true; const SL = window.__SLOW || 1;
  const css = document.createElement('style');
  css.textContent = `::-webkit-scrollbar{width:0;height:0} html{scrollbar-width:none} #view:focus,#view:focus-visible{outline:none!important}
  #__cur{position:fixed;left:0;top:0;width:30px;height:30px;z-index:2147483647;pointer-events:none;transform:translate(-200px,-200px);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
  .__rip{position:fixed;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;border:3px solid #e3a21a;z-index:2147483646;pointer-events:none;animation:__rip ${.55 * SL}s ease-out forwards}
  @keyframes __rip{from{transform:scale(.3);opacity:1}to{transform:scale(1.25);opacity:0}}
  #__hl{position:fixed;z-index:2147483640;pointer-events:none;border:3px solid #e3a21a;border-radius:10px;background:rgba(227,162,26,.07);box-shadow:0 0 0 4px rgba(227,162,26,.18);opacity:0;transition:opacity ${.35 * SL}s ease, left ${.45 * SL}s ease, top ${.45 * SL}s ease, width ${.45 * SL}s ease, height ${.45 * SL}s ease}
  #__fade{position:fixed;inset:0;background:#0f1b23;z-index:2147483645;pointer-events:none;opacity:0;transition:opacity ${.45 * SL}s ease}
  #__card{position:fixed;inset:0;z-index:2147483644;pointer-events:none;opacity:0;transition:opacity ${.7 * SL}s ease;background:radial-gradient(120% 120% at 20% 10%,#1c3b45 0%,#0f1b23 55%,#0b141a 100%);color:#e9f1f3;display:flex;flex-direction:column;justify-content:center;padding:0 140px;font-family:"IBM Plex Sans",sans-serif}
  #__card .k{letter-spacing:.32em;font-weight:700;font-size:22px;color:#fff}#__card .k span{color:#6fb3bf}
  #__card h1{font-size:58px;line-height:1.08;margin:26px 0 18px;font-weight:600;letter-spacing:-.01em;color:#fff;max-width:1000px;text-wrap:balance}
  #__card p{font-size:23px;color:#b9c9d0;margin:0 0 10px;max-width:980px}
  #__card .rule{width:120px;height:4px;background:#e3a21a;margin:8px 0 22px;border-radius:2px}
  #__card .fine{font-size:16px;color:#8fa4ad;margin-top:30px;letter-spacing:.02em}
  #__sec{position:fixed;left:0;right:0;bottom:0;height:330px;z-index:2147483643;pointer-events:none;opacity:0;transition:opacity ${.6 * SL}s ease;
    background:linear-gradient(to top,rgba(5,9,12,.96) 0%,rgba(5,9,12,.86) 42%,rgba(5,9,12,0) 100%);display:flex;flex-direction:column;justify-content:flex-end;padding:0 0 70px 88px;font-family:"IBM Plex Sans",sans-serif;color:#fff}
  #__sec .n{font:600 19px/1 "IBM Plex Mono",monospace;letter-spacing:.24em;color:#ff5a4e}
  #__sec h2{font-size:48px;line-height:1.05;margin:14px 0 14px;font-weight:600;letter-spacing:-.01em}
  #__sec .rule{width:110px;height:4px;background:#e0574c;border-radius:2px;margin-bottom:16px}
  #__sec p{font-size:22px;color:#c7d3d9;margin:0;max-width:1100px}
  #__tag{position:fixed;top:12px;right:14px;z-index:2147483642;pointer-events:none;opacity:0;transition:opacity ${.5 * SL}s ease;font:600 11px/1 "IBM Plex Mono",monospace;letter-spacing:.1em;padding:8px 10px;border-radius:3px;background:#0b1218;border:1.5px solid #e0574c;color:#ff8a80}
  #__tag.live{border-color:#3fb37f;color:#7fe0b0}`;
  const add = () => { if (!document.documentElement) return setTimeout(add, 20); document.documentElement.appendChild(css);
    for (const id of ['__cur', '__hl', '__fade', '__card', '__sec', '__tag']) { if (!document.getElementById(id)) { const d = document.createElement('div'); d.id = id; document.documentElement.appendChild(d); } }
    document.getElementById('__cur').innerHTML = '<svg width="30" height="30" viewBox="0 0 30 30"><path d="M4 2.5 L4 23.5 L9.6 18.4 L13.4 26.6 L17.2 25 L13.5 16.9 L21 16.9 Z" fill="#101820" stroke="#ffffff" stroke-width="1.8" stroke-linejoin="round"/></svg>';
    if (window.__cx != null) document.getElementById('__cur').style.transform = `translate(${window.__cx - 4}px,${window.__cy - 2}px)`;
    try { if (sessionStorage.getItem('__fade') === '1') { const f = document.getElementById('__fade'); f.style.transition = 'none'; f.style.opacity = 1; sessionStorage.removeItem('__fade');
      setTimeout(() => { f.style.transition = ''; }, 50); } } catch (e) {} };
  add();
  document.addEventListener('mousemove', e => { window.__cx = e.clientX; window.__cy = e.clientY; const c = document.getElementById('__cur'); if (c) c.style.transform = `translate(${e.clientX - 4}px,${e.clientY - 2}px)`; }, true);
  document.addEventListener('mousedown', e => { const r = document.createElement('div'); r.className = '__rip'; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; document.documentElement.appendChild(r); setTimeout(() => r.remove(), 700 * SL); }, true);
  window.open = (u) => { location.href = u; return null; };
  let hlEl = null, hlPad = 6;
  const place = () => { const h = document.getElementById('__hl'); if (!h) return; if (hlEl && document.contains(hlEl)) { const b = hlEl.getBoundingClientRect(); h.style.left = (b.left - hlPad) + 'px'; h.style.top = (b.top - hlPad) + 'px'; h.style.width = (b.width + 2 * hlPad) + 'px'; h.style.height = (b.height + 2 * hlPad) + 'px'; } requestAnimationFrame(place); };
  requestAnimationFrame(place);
  window.__rec = {
    hl(el, pad = 6) { hlEl = el; hlPad = pad; const h = document.getElementById('__hl'); if (h) h.style.opacity = el ? 1 : 0; },
    fade(on) { const f = document.getElementById('__fade'); if (f) f.style.opacity = on ? 1 : 0; },
    sec(html) { const c = document.getElementById('__sec'); if (!c) return; if (html) { c.innerHTML = html; c.style.opacity = 1; } else c.style.opacity = 0; },
    tag(text, live) { const t = document.getElementById('__tag'); if (!t) return; if (text) { t.textContent = text; t.className = live ? 'live' : ''; t.style.opacity = 1; } else t.style.opacity = 0; },
    card(html) { const c = document.getElementById('__card'); if (!c) return; const u = document.getElementById('__cur');
      if (u) u.style.transition = 'opacity ' + (0.5 * window.__SLOW) + 's ease';   // the pointer leaves with the page and returns with it
      if (html) { c.innerHTML = html; c.style.opacity = 1; if (u) u.style.opacity = 0; } else { c.style.opacity = 0; if (u) u.style.opacity = 1; } },
    scroller() { const v = document.getElementById('view'); return v && v.scrollHeight > v.clientHeight + 5 ? v : document.scrollingElement; },
    scrollTo(y, ms) { ms = ms * SL; const s = this.scroller(); const y0 = s.scrollTop; const y1 = Math.max(0, Math.min(y, s.scrollHeight - s.clientHeight)); const t0 = performance.now();
      return new Promise(res => { const step = t => { const k = Math.min(1, (t - t0) / ms); const e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; s.scrollTop = y0 + (y1 - y0) * e; if (k < 1) requestAnimationFrame(step); else res(); }; requestAnimationFrame(step); }); },
    scrollToEl(el, offset, ms) { const s = this.scroller(); const top = el.getBoundingClientRect().top - (s === document.scrollingElement ? 0 : s.getBoundingClientRect().top) + s.scrollTop - offset; return this.scrollTo(top, ms); },
  };
})();
"""

TITLE = """<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:28px"></div>
<h1>Find the land. Read the records. Know what you're buying.</h1>
<p>Every 500+ acre tract in all 254 Texas counties · original surveys and abstracts · wells and permits · recorded instruments</p>
<div class="fine">Screening results from the current scoring model (dsl-2), not an appraisal, a feasibility study or an approval. Software reading is not legal advice or a title opinion.</div>"""
END = """<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:28px"></div>
<h1>Next: each county's clerk records, loaded and matched.</h1>
<p>Live today: the statewide screen, original surveys, parcels, TWDB water wells and water availability, and Railroad Commission wells and permits. The Midland instruments shown are a labelled sample set until that county's records are loaded.</p>
<div class="fine">Screening results: the financial value is a placeholder until lot economics are tested, and lot tests are indicative. Software reading is not a title opinion.</div>
<div class="fine" style="margin-top:8px">Data: TxGIO StratMap parcels · parcel data © Loveland Technologies, regrid.com (Burnet) · Railroad Commission of Texas (surveys, wells, permits) · Texas GLO surveys · TWDB drillers' reports, GAM/MAG and State Water Plan · TCEQ · FEMA NFHL · USGS 3DEP · PUC CCN · USDA SSURGO · TxDOT · Census LODES · imagery and basemap USGS The National Map</div>"""

P1, P2, P3 = ("Travis", "0456180304"), ("Comal", "780802000100"), ("Comal", "740151001800")
M1 = ("Midland", "00004110.013.1000")
LEAD_SEC = 3.6      # a numbered section opens on its title, before the first line
SEC_HTML = '<div class="n">{n} / 13</div><h2>{t}</h2><div class="rule"></div><p>{p}</p>'
TAGS = {"land": ("LIVE PUBLIC DATA · GLO · RRC · TxGIO", True), "water": ("LIVE PUBLIC DATA · TWDB · PUC · TCEQ", True), "adv": ("LIVE PUBLIC DATA · SAMPLE INSTRUMENTS", False), "tract": ("LIVE PUBLIC DATA · RAILROAD COMMISSION", True),
        "docs": ("SAMPLE INSTRUMENTS · FICTITIOUS PARTIES", False), "preview": ("SAMPLE DOCUMENT · FICTITIOUS PARTIES", False), "analysis": ("SAMPLE INSTRUMENTS · LIVE RRC WELLS", False),
        "zones": ("LIVE · RAILROAD COMMISSION PERMITS", True), "runsheet": ("SAMPLE INSTRUMENTS · FICTITIOUS PARTIES", False)}


async def zz(secs):
    await asyncio.sleep(secs * SLOW)


async def fetch_tile(route):
    try:
        x = await asyncio.to_thread(requests.get, route.request.url, timeout=30)
        await route.fulfill(status=x.status_code, headers={"content-type": x.headers.get("content-type", "image/jpeg"), "access-control-allow-origin": "*", "cache-control": "max-age=86400"}, body=x.content)
    except Exception:
        await route.abort()


class Rec:
    def __init__(self, page, cdp):
        self.page, self.cdp = page, cdp
        self.frames, self.timeline, self.cx, self.cy = [], [], 700.0, 500.0
        self.t0 = None; self.n = 0; self.shots = 0
        os.makedirs(os.path.join(OUT, "frames"), exist_ok=True)

    async def on_frame(self, ev):
        ts = ev["metadata"].get("timestamp") or time.time()
        try:                                    # ack first: the next frame is not throttled by the disk write
            await self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        except Exception:
            pass
        self.n += 1
        fn = f"{self.n:05d}.jpg"
        self.frames.append({"f": fn, "t": ts})
        data = ev["data"]
        await asyncio.to_thread(self._write, fn, data)

    def _write(self, fn, data):
        with open(os.path.join(OUT, "frames", fn), "wb") as fh:
            fh.write(base64.b64decode(data))

    async def ev(self, js, *a):
        return await self.page.evaluate(js, *a)

    async def move(self, x, y, ms=900):
        """An eased, deliberate cursor move that takes `ms` of wall time however slow each step is."""
        x0, y0 = self.cx, self.cy
        t0 = time.time(); dur = ms / 1000 * SLOW
        while True:
            k = min(1.0, (time.time() - t0) / dur)
            e = (1 - math.cos(math.pi * k)) / 2
            await self.page.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e)
            if k >= 1.0:
                break
            await asyncio.sleep(0.012)
        self.cx, self.cy = x, y

    async def type(self, text, secs):
        """Type `text` over `secs` of wall time."""
        t0 = time.time()
        for i, ch in enumerate(text):
            await self.page.keyboard.type(ch)
            w = t0 + secs * SLOW * (i + 1) / len(text) - time.time()
            if w > 0:
                await asyncio.sleep(w)

    async def box(self, sel_or_handle):
        h = await self.page.query_selector(sel_or_handle) if isinstance(sel_or_handle, str) else sel_or_handle
        return (await h.bounding_box()) if h else None

    async def point(self, target, fx=0.5, fy=0.5, ms=900):
        b = await self.box(target)
        if b:
            await self.move(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy, ms)
        return b

    async def point_js(self, js_el, fx=0.5, fy=0.5, ms=900):
        b = await self.page.evaluate(f"(() => {{ const el = {js_el}; if (!el) return null; const r = el.getBoundingClientRect(); return {{x: r.left, y: r.top, width: r.width, height: r.height}}; }})()")
        if b:
            await self.move(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy, ms)
        return b

    async def click(self, target, fx=0.5, fy=0.5, ms=900):
        await self.point(target, fx, fy, ms)
        await zz(0.15)
        await self.page.mouse.down(); await zz(0.07); await self.page.mouse.up()

    async def hl(self, js_el, pad=6):
        await self.page.evaluate(f"(() => {{ const el = {js_el}; window.__rec.hl(el || null, {pad}); }})()")

    async def unhl(self):
        await self.page.evaluate("window.__rec && window.__rec.hl(null)")

    async def scroll_el(self, js_el, offset=120, ms=1100):
        await self.page.evaluate(f"(async () => {{ const el = {js_el}; if (el) await window.__rec.scrollToEl(el, {offset}, {ms}); }})()")

    async def scroll_by(self, dy, ms=1000):
        await self.page.evaluate(f"(async () => {{ const s = window.__rec.scroller(); await window.__rec.scrollTo(s.scrollTop + {dy}, {ms}); }})()")

    async def shot(self, tag):
        if DRY:
            self.shots += 1
            await self.page.screenshot(path=os.path.join(OUT, f"dry_{self.shots:02d}_{tag}.png"))

    async def restore_cursor(self):
        await self.page.mouse.move(self.cx, self.cy)

    async def scene(self, sid, choreo):
        """Lay the scene's lines out on the clock and run its choreography against them."""
        if FROM and not getattr(self, "reached", False):      # a dry run of the later sections only
            if sid != FROM:
                return
            self.reached = True
            await self.page.evaluate("window.__rec.card(null)")
        sd = [s for s in NARR["scenes"] if s["id"] == sid][0]
        lines = sd["lines"]
        start = time.time()
        sec = sd.get("section")
        offs, t = [], (LEAD_SEC if sec else LEAD)
        tag = TAGS.get(sid)
        await self.page.evaluate(f"window.__rec.tag({json.dumps(tag[0]) if tag else 'null'}, {'true' if tag and tag[1] else 'false'})")
        if sec:
            await self.page.evaluate(f"window.__rec.sec({json.dumps(SEC_HTML.format(n=sec[0], t=sec[1], p=sec[2]))})")

            async def drop():
                await asyncio.sleep(max(0.0, (LEAD_SEC - 0.75) * SLOW - (time.time() - start)))
                await self.page.evaluate("window.__rec.sec(null)")
            asyncio.ensure_future(drop())
        for i, _ in enumerate(lines):
            offs.append(t); t += DUR[(sid, i)] + GAP
        end_at = start + (t - GAP + TAIL) * SLOW
        for i, ln in enumerate(lines):
            self.timeline.append({"scene": sid, "i": i, "rel": (start - self.t0) / SLOW + offs[i], "dur": DUR[(sid, i)], "cap": ln["cap"]})

        async def cue(i, plus=0.0):
            w = start + (offs[i] + plus) * SLOW - time.time()
            if w > 0:
                await asyncio.sleep(w)
        await choreo(cue)
        w = end_at - time.time()
        if w > 0:
            await asyncio.sleep(w)


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium-1194/chrome-linux/chrome"),
                                      args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars",
                                            "--force-device-scale-factor=1.3333333", "--window-size=1440,896"])
        # a real device scale (not emulation), so the screencast delivers 1920x1080 device pixels
        ctx = await br.new_context(no_viewport=True, color_scheme="dark")
        await ctx.route("https://basemap.nationalmap.gov/**", fetch_tile)
        await ctx.add_init_script(f"window.__SLOW = {SLOW};" + INIT)
        page = await ctx.new_page()
        # sign in and warm every page the film visits, off camera
        await page.goto(B + "/"); await page.wait_for_selector("input[type=password]")
        await page.fill("input[type=email]", os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com")); await page.fill("input[type=password]", os.environ["ACRE_DEMO_PASSWORD"])
        await page.click("button:has-text('Sign in')"); await page.wait_for_timeout(2500)
        for c, a in (() if FROM else (P1, P2, P3)):
            await page.goto(f"{B}/#/site/{c}/{a}?{STRAT_QS}"); await page.wait_for_selector("#dslCard", timeout=300000); await page.wait_for_timeout(1500)
        for q in (() if FROM else (QUERY, QUERY2)):
            await page.goto(f"{B}/#/search/" + q.replace(" ", "%20")); await page.wait_for_selector(".funnel", timeout=120000); await page.wait_for_timeout(800)
        await page.goto(f"{B}/#/map"); await page.wait_for_timeout(4000)
        await page.evaluate("""localStorage.setItem('acre.compare', JSON.stringify([
          {county:'%s',apn:'%s',use:'residential',acres_min:500,acres_max:3000,strategy:'develop_and_sell_lots'},
          {county:'%s',apn:'%s',use:'residential',acres_min:500,acres_max:3000,strategy:'develop_and_sell_lots'}]));
          localStorage.setItem('acre.recent', JSON.stringify([]));""" % (P1[0], P1[1], P2[0], P2[1]))
        # the land desk, off camera: the Travis abstract and its map, both tracts, the Midland search, every read
        await page.goto(B + "/#/records/abstract"); await page.wait_for_selector("#rcAbs"); await page.wait_for_timeout(800)
        await page.fill("#rcCounty", "Travis"); await page.fill("#rcAbs", "218"); await page.click("#rcForm button[type=submit]")
        await page.wait_for_selector("#rcParcels", timeout=180000); await page.wait_for_timeout(5000)
        for c, a in (P1, M1):
            await page.goto(f"{B}/#/records/tract/{c}/{a}"); await page.wait_for_selector("#ovAbs", timeout=180000); await page.wait_for_timeout(5000)
        await page.goto(f"{B}/#/records/tract/{P2[0]}/{P2[1]}/water"); await page.wait_for_selector("#wtTiles", timeout=300000); await page.wait_for_timeout(6000)
        await page.evaluate("""Promise.all([
          fetch('/api/records/tract/Midland/00004110.013.1000/analysis?sample=1'), fetch('/api/records/tract/Midland/00004110.013.1000/doc/S08?sample=1'),
          fetch('/api/records/tract/Midland/00004110.013.1000/documents?sample=1'), fetch('/api/records/tract/Midland/00004110.013.1000/wells?radius=2'),
          fetch('/api/records/search', {method: 'POST', headers: {'content-type': 'application/json'},
            body: JSON.stringify({county: 'Midland', block: '41 T1S', section: '13', sample: true, search_in: ['abstracts', 'parcels', 'documents', 'wells']})})])""")
        await page.wait_for_timeout(1500)
        await page.evaluate("""fetch('/api/records/tract/Midland/00004110.013.1000/notes', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({id: 'S08', note: ''})})""")
        await page.evaluate("""localStorage.setItem('acre.rec.last', JSON.stringify({tab: 'abstract', county: 'Travis'}));
          localStorage.setItem('acre.rec.adv', JSON.stringify({county: 'Midland'})); localStorage.removeItem('acre.rec.sample');""")
        await page.goto(B + "/#/"); await page.reload(); await page.wait_for_selector("#homeQ"); await page.wait_for_timeout(1200)   # the desk reads its memory at load
        await page.evaluate("document.getElementById('topQ').value = ''")      # the warm-up's last query stays off camera
        await page.evaluate(f"window.__rec.card({json.dumps(TITLE)}); document.getElementById('__card').style.transition='none'; document.getElementById('__card').style.opacity=1; document.getElementById('__cur').style.transition='none'; document.getElementById('__cur').style.opacity=0;")
        await page.wait_for_timeout(600)
        cdp = await ctx.new_cdp_session(page)
        r = Rec(page, cdp)
        if not DRY:
            cdp.on("Page.screencastFrame", lambda e: asyncio.ensure_future(r.on_frame(e)))
            await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "maxWidth": 1920, "maxHeight": 1080, "everyNthFrame": 1})
        await page.mouse.move(r.cx, r.cy)
        r.t0 = time.time()

        async def site(c, a):
            await r.unhl()
            await page.evaluate("window.__rec.fade(true)"); await zz(0.5)
            await page.evaluate(f"location.hash = '#/site/{c}/{a}?{STRAT_QS}'")
            await page.wait_for_selector("#heroDsl", timeout=120000); await zz(0.5)
            await page.evaluate("window.__rec.fade(false)"); await zz(0.4)
            await r.restore_cursor()

        async def frame_map():
            # the results' own extent, padded so no pin sits under the captions
            await page.evaluate("""(() => { const rows = [...(LAST.qualified_rows || []), ...(LAST.tier1 || [])]; const b = new maplibregl.LngLatBounds();
              rows.forEach(r => r.lon != null && b.extend([r.lon, r.lat]));
              MAP.fitBounds(b, {padding: {top: 70, bottom: 210, left: 90, right: 90}, maxZoom: 10, duration: %d}); })()""" % int(900 * SLOW))

        def dsl_row(name):
            return f"[...document.querySelectorAll('#dslCard table tbody tr')].find(t => t.querySelector('td') && t.querySelector('td').textContent.trim() === '{name}')"

        # ------------------------------------------------------------------ intro
        async def intro(cue):
            await page.evaluate("document.getElementById('__card').style.transition='opacity ' + (0.9 * window.__SLOW) + 's ease'")
            await r.shot("title")
            await cue(1, 0.3)
            await page.evaluate("window.__rec.card(null)")
            await zz(1.0)
            await r.point("#homeQ", 0.3, 0.5, 1400)
            await r.shot("home")
        await r.scene("intro", intro)

        # ------------------------------------------------------------------ statewide search
        async def statewide(cue):
            await cue(0, 0.1)
            await r.click("#homeQ", 0.2, 0.5, 500)
            await r.type(QUERY, 3.4)
            await zz(0.3)
            await page.keyboard.press("Enter")
            await page.wait_for_selector(".funnel", timeout=120000)
            await zz(0.5)
            await cue(1, 0.2)
            await r.hl("document.querySelector('.chip.static')?.parentElement", 8)
            await r.point(".chip.static:nth-child(3)", 0.5, 0.5, 1000)
            await r.shot("chips")
            await zz(1.6)
            await r.hl("document.querySelector('.funnel')", 8)
            await r.point(".funnel .step:nth-child(2)", 0.5, 0.6, 1000)
            await r.shot("funnel")
            await cue(2, -0.2)
            await r.unhl()
            await r.click("a:has-text('Show on map')", 0.5, 0.5, 900)
            await page.wait_for_selector("#map canvas", timeout=60000)
            await zz(0.8)
            await frame_map()
            await zz(1.8)
            await r.restore_cursor()
            await r.move(900, 520, 1200)
            await r.shot("texas_map")
        await r.scene("statewide", statewide)

        # ------------------------------------------------------------------ Hill Country search
        async def hill(cue):
            await cue(0, 0.0)
            await r.click("#topQ", 0.3, 0.5, 800)
            await page.keyboard.press("Control+A"); await zz(0.1)
            await r.type(QUERY2, 3.2)
            await zz(0.3)
            await page.keyboard.press("Enter")
            await page.wait_for_selector(".funnel", timeout=120000)
            await zz(0.5)
            await r.hl("document.querySelector('.chip.static')?.parentElement", 8)
            await r.point(".chip.static:nth-child(2)", 0.5, 0.5, 900)
            await r.shot("hill_chips")
            await cue(1, 0.0)
            await r.unhl()
            await r.scroll_el("document.querySelector('.tbl table')", 70, 1200)
            await r.hl("document.querySelector('.tbl table thead')", 4)
            await r.point(".tbl table thead th:nth-child(6)", 0.5, 0.5, 900)
            await r.shot("hill_ranked")
            await cue(2, 0.0)
            await r.hl("document.querySelector('.tbl table tbody tr td:nth-child(7)')", 6)
            await r.point(".tbl table tbody tr td:nth-child(7)", 0.3, 0.5, 900)
            await r.shot("hill_fin")
            await cue(3, -0.8)
            await r.unhl()
            await r.scroll_by(-3000, 700)
            await r.click("a:has-text('Show on map')", 0.5, 0.5, 900)
            await page.wait_for_selector("#map canvas", timeout=60000)
            await zz(0.8)
            await frame_map()
            await zz(1.8)
            await r.restore_cursor()
            await r.shot("hill_map")
            lon, lat = await page.evaluate("(() => { const r = (LAST.tier1 || []).find(x => x.apn === '%s'); return [r.lon, r.lat]; })()" % P1[1])
            pt = await page.evaluate("(() => { const p = MAP.project([%s, %s]); const b = document.getElementById('map').getBoundingClientRect(); return [b.left + p.x, b.top + p.y]; })()" % (lon, lat))
            await r.move(pt[0], pt[1], 1300)
            await page.mouse.down(); await zz(0.07); await page.mouse.up()
            await zz(0.7)
            await r.shot("hill_popup")
        await r.scene("hill", hill)

        # ------------------------------------------------------------------ example 1
        async def p1(cue):
            await r.click(".maplibregl-popup a", 0.5, 0.5, 800)
            await page.wait_for_selector("#heroDsl", timeout=120000)
            await zz(0.6)
            await r.restore_cursor()
            await r.hl("document.getElementById('heroDsl').parentElement", 10)
            await r.point("#heroDsl", 0.3, 0.6, 1000)
            await r.shot("p1_hero")
            await cue(1, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('dslCard')", 20, 1200)
            await r.hl(dsl_row("water"), 4)
            await r.point_js(dsl_row("water") + ".querySelector('td:last-child')", 0.3, 0.5, 900)
            await zz(2.2)
            await r.hl(dsl_row("physical"), 4)
            await r.point_js(dsl_row("physical") + ".querySelector('td:last-child')", 0.35, 0.5, 800)
            await r.shot("p1_rows")
            await cue(2, 0.0)
            await r.hl(dsl_row("location"), 4)
            await r.point_js(dsl_row("location") + ".querySelector('td:last-child')", 0.2, 0.5, 800)
            await zz(2.4)
            await r.hl("[...document.querySelectorAll('#dslCard p')].find(p => /Acreage:/.test(p.textContent))", 6)
            await r.point("#dslCard .tier.est", 0.5, 0.5, 900)
            await r.shot("p1_acreage")
        await r.scene("p1", p1)

        # ------------------------------------------------------------------ example 2
        async def p2(cue):
            await site(*P2)
            await r.hl("document.getElementById('heroDsl').parentElement", 10)
            await r.point("#heroDsl", 0.3, 0.6, 900)
            await r.shot("p2_hero")
            await cue(1, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('dslCard')", 20, 1200)
            await r.hl(dsl_row("water"), 4)
            await r.point_js(dsl_row("water") + ".querySelector('td:last-child')", 0.3, 0.5, 900)
            await zz(2.4)
            await r.hl(dsl_row("physical"), 4)
            await r.point_js(dsl_row("physical") + ".querySelector('td:last-child')", 0.35, 0.5, 800)
            await r.shot("p2_rows")
            await cue(2, 0.0)
            await r.hl("[...document.querySelectorAll('#dslCard p')].find(p => /Acreage:/.test(p.textContent))", 6)
            await r.point("#dslCard .tier.est", 0.5, 0.5, 900)
            await zz(2.6)
            await r.hl("[...document.querySelectorAll('#dslCard h3')].find(h => /Lot test/.test(h.textContent))", 6)
            await r.point_js("[...document.querySelectorAll('#dslCard h3')].find(h => /Lot test/.test(h.textContent))", 0.3, 0.5, 900)
            await r.shot("p2_lot")
        await r.scene("p2", p2)

        # ------------------------------------------------------------------ example 3
        async def p3(cue):
            await site(*P3)
            await r.hl("document.getElementById('heroDsl').parentElement", 10)
            await r.point("#heroDsl", 0.3, 0.6, 900)
            await zz(1.4)
            await r.hl("document.querySelector('.hero .mute') || document.getElementById('heroDsl').parentElement", 6)
            await r.shot("p3_hero")
            await cue(1, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('dslCard')", 20, 1200)
            await r.hl(dsl_row("physical"), 4)
            await r.point_js(dsl_row("physical") + ".querySelector('td:last-child')", 0.4, 0.5, 900)
            await zz(2.0)
            await r.hl("[...document.querySelectorAll('#dslCard p')].find(p => /Acreage:/.test(p.textContent))", 6)
            await r.point("#dslCard .tier.est", 0.5, 0.5, 900)
            await r.shot("p3_acreage")
        await r.scene("p3", p3)

        # ------------------------------------------------------------------ compare
        async def compare(cue):
            await r.unhl()
            await r.scroll_by(-3000, 800)
            await r.click("#btnCompare", 0.5, 0.5, 900)
            await page.wait_for_selector("#dslCompare", timeout=120000)
            await zz(0.5)
            await r.restore_cursor()
            await r.hl("document.querySelector('#dslCompare tbody tr:nth-child(1)')", 4)
            await r.shot("compare")
            await cue(1, 0.0)
            rows = "[...document.querySelectorAll('#dslCompare tbody tr')]"
            await r.hl(f"{rows}.find(t => /^Water/.test(t.querySelector('th').textContent))", 4)
            await r.point_js(f"{rows}.find(t => /^Water/.test(t.querySelector('th').textContent)).querySelector('td:nth-child(3)')", 0.4, 0.5, 900)
            await zz(1.6)
            await r.hl(f"{rows}.find(t => /Road frontage/.test(t.querySelector('th').textContent))", 4)
            await r.point_js(f"{rows}.find(t => /Road frontage/.test(t.querySelector('th').textContent)).querySelector('td:nth-child(2)')", 0.4, 0.5, 900)
            await zz(1.6)
            await r.hl(f"{rows}.find(t => /Wastewater/.test(t.querySelector('th').textContent))", 4)
            await r.point_js(f"{rows}.find(t => /Wastewater/.test(t.querySelector('th').textContent)).querySelector('td:nth-child(2)')", 0.4, 0.5, 800)
            await r.shot("compare_rows")
            await cue(2, 0.0)
            await r.hl(f"{rows}.find(t => /Open questions/.test(t.querySelector('th').textContent))", 4)
            await r.point("#dslCompare tbody tr:last-child td:nth-child(3)", 0.5, 0.5, 900)
            await r.shot("compare_q")
        await r.scene("compare", compare)

        # ------------------------------------------------------------------ memo
        async def memo(cue):
            await site(*P2)
            await r.click("#btnReport", 0.5, 0.5, 900)
            await page.wait_for_url("**/r/**", timeout=120000)
            await page.wait_for_load_state("load"); await zz(0.5)
            await r.restore_cursor()
            await r.hl("document.querySelector('.head')", 10)
            await r.shot("memo")
            await zz(1.6)
            await r.hl("document.querySelector('.rec')", 8)
            await cue(1, 0.0)
            await r.unhl()
            # the list sits low enough that the roll attributes further down the memo stay out of frame
            await r.scroll_el("[...document.querySelectorAll('h3')].find(h => /Next steps/.test(h.textContent))", 300, 1600)
            await r.hl("[...document.querySelectorAll('h3')].find(h => /Next steps/.test(h.textContent))?.nextElementSibling", 8)
            await r.shot("memo_next")
        await r.scene("memo", memo)

        # ================================================================== the land desk
        async def spa(h, wait_sel, timeout=180000):
            """Under the fade, to a view of the portal — from the memo (its own page) or from within the app."""
            await r.unhl()
            await page.evaluate("window.__rec.fade(true)"); await zz(0.55)
            if "/r/" in page.url:
                await page.evaluate("sessionStorage.setItem('__fade', '1')")
                await page.goto(B + "/" + h)
            else:
                await page.evaluate(f"location.hash = {json.dumps(h)}")
            await page.wait_for_selector(wait_sel, timeout=timeout)
            await page.evaluate("(() => { const v = document.getElementById('view'); if (v) v.scrollTop = 0; document.scrollingElement.scrollTop = 0; })()")   # a long page before must not leave the next one scrolled
            await zz(0.7)
            await page.evaluate("window.__rec.fade(false)"); await zz(0.45)
            await r.restore_cursor()

        async def tab(name, wait_sel):
            await r.unhl()
            await r.scroll_by(-4000, 600)
            await r.click(f".rec-tabs a:has-text('{name}')", 0.5, 0.5, 800)
            await page.wait_for_selector(wait_sel, timeout=180000); await zz(0.6)

        await spa("#/records/abstract", "#rcAbs")

        # ------------------------------------------------------------------ 05 land
        async def land(cue):
            await r.hl("document.querySelector('.rec-head')", 8)
            await r.point(".rec-head h1", 0.35, 0.5, 1100)
            await r.shot("land_head")
            await cue(1, 0.0)
            await r.hl("document.getElementById('rcStats')", 8)
            for i in (2, 3, 4):
                await r.point(f"#rcStats .rec-stat:nth-child({i}) b", 0.5, 0.5, 700); await zz(0.9)
            await r.shot("land_stats")
            await cue(2, 0.0)
            await r.unhl()
            await r.click("#rcCounty", 0.5, 0.5, 700)
            await page.keyboard.press("Control+A"); await r.type("Travis", 0.6)
            await r.click("#rcAbs", 0.4, 0.5, 600)
            await r.type("218", 0.5)
            await r.click("#rcForm button[type=submit]", 0.5, 0.5, 700)
            await page.wait_for_selector("#rcParcels", timeout=180000); await zz(1.6)
            await r.hl("document.getElementById('rcAbsCard')", 6)
            await r.point("#rcAbsCard b", 0.5, 0.5, 900)
            await zz(1.2)
            await r.move(520, 560, 1100)
            await r.shot("land_map")
            await cue(3, 0.0)
            await r.hl("document.querySelector('#rcParcels tr.click')", 4)
            await r.point("#rcParcels tr.click td:nth-child(2)", 0.5, 0.5, 900)
            await zz(1.4)
            await r.shot("land_parcels")
            await r.click("#rcParcels tr.click td:last-child", 0.4, 0.5, 900)
            await page.wait_for_selector("#ovAbs", timeout=180000); await zz(0.8)
            await r.hl("document.getElementById('ovAbs')", 6)
            await r.point("#ovAbs .mlab", 0.5, 0.5, 900)
            await cue(4, 0.0)
            await r.hl("document.getElementById('ovDocs')", 6)
            await r.point("#ovDocs p", 0.3, 0.5, 1000)
            await r.shot("land_travis")
        await r.scene("land", land)

        # ------------------------------------------------------------------ 06 water
        async def water(cue):
            await spa(f"#/records/tract/{P2[0]}/{P2[1]}/water", "#wtTiles")
            await r.hl("document.querySelector('.rec-head')", 8)
            await r.point(".rec-tabs a.on", 0.5, 0.5, 900)
            await zz(0.8)
            await r.hl("document.getElementById('wtMap')", 4)
            await r.move(560, 560, 1300)
            await r.shot("water_head")
            await cue(1, 0.0)
            await r.hl("document.querySelector('#wtTiles .tile:nth-child(3)')", 6)
            await r.point("#wtTiles .tile:nth-child(3) b", 0.5, 0.5, 900)
            await zz(1.4)
            await r.hl("document.getElementById('wtMap')", 4)
            await r.move(600, 560, 1200)
            await zz(0.6)
            await r.move(520, 600, 900)
            await r.shot("water_wells")
            await cue(2, 0.0)
            for i in (4, 5, 6):
                await r.hl(f"document.querySelector('#wtTiles .tile:nth-child({i})')", 6)
                await r.point(f"#wtTiles .tile:nth-child({i}) b", 0.5, 0.5, 750)
                await zz(1.5)
            await r.unhl()
            await r.scroll_el("document.getElementById('wtChart')", 120, 1100)
            await r.hl("document.getElementById('wtChart')", 6)
            await r.point("#wtChart svg", 0.45, 0.4, 1000)
            await r.shot("water_found")
            await cue(3, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('wtWells')", 80, 1300)
            await r.hl("document.getElementById('wtWells')", 6)
            await r.point("#wtWells tbody tr:nth-child(2) td:nth-child(5)", 0.5, 0.5, 900)
            await zz(1.2)
            await r.point("#wtWells tbody tr:nth-child(2) td:nth-child(6)", 0.5, 0.5, 700)
            await zz(1.0)
            await r.point("#wtWells tbody tr:nth-child(2) td:nth-child(7)", 0.4, 0.5, 700)
            await r.shot("water_table")
            await cue(4, 0.0)
            await r.unhl()
            await r.scroll_by(-6000, 1100)
            await r.hl("document.querySelector('#wtTiles .tile:nth-child(1)')", 6)
            await r.point("#wtTiles .tile:nth-child(1) b", 0.5, 0.5, 900)
            await zz(1.0)
            await r.hl("document.querySelector('.wt-group[data-g=\"groundwater\"]')", 6)
            await r.scroll_el("document.querySelector('.wt-group[data-g=\"groundwater\"]')", 90, 1100)
            await r.click(".wt-group[data-g='groundwater'] details:nth-of-type(1) summary", 0.3, 0.5, 900)
            await zz(1.6)
            await r.point(".wt-group[data-g='groundwater'] details:nth-of-type(3) summary", 0.3, 0.5, 900)
            await r.shot("water_avail")
            await cue(5, 0.0)
            await r.unhl()
            await r.scroll_el("document.querySelector('.wt-group[data-g=\"plan\"]')", 140, 1200)
            await r.hl("document.querySelector('.wt-group[data-g=\"plan\"]')", 6)
            await r.click(".wt-group[data-g='plan'] details:nth-of-type(1) summary", 0.3, 0.5, 900)
            await r.shot("water_plan")
        await r.scene("water", water)

        # ------------------------------------------------------------------ 07 advanced search
        async def adv(cue):
            await spa("#/records/advanced", "#raForm")
            await r.hl("document.querySelector('.rec-adv')", 8)
            await r.move(760, 330, 1200)
            await r.shot("adv_form")
            await cue(1, 0.0)
            for i in (1, 3, 4, 5):
                await r.hl(f"document.querySelector('.rec-adv .rec-group:nth-child({i})')", 6)
                await r.point(f".rec-adv .rec-group:nth-child({i}) .rec-src", 0.5, 0.5, 750)
                await zz(1.05)
            await r.shot("adv_groups")
            await cue(2, 0.0)
            await r.hl("document.querySelector('.rec-adv .rec-group:nth-child(1)')", 6)
            await r.click("#ra_block", 0.4, 0.5, 700); await r.type("41 T1S", 0.8)
            await r.click("#ra_section", 0.4, 0.5, 600); await r.type("13", 0.4)
            await r.unhl()
            await r.scroll_by(-4000, 700)
            await r.click("#ra_sample", 0.5, 0.5, 900)
            await r.click("#raForm button[type=submit]", 0.5, 0.5, 900)
            for _ in range(900):               # the portal's CSP refuses wait_for_function's eval; poll instead
                if await page.evaluate("/match/.test(document.getElementById('raCount').textContent)"):
                    break
                await asyncio.sleep(0.2)
            else:
                raise SystemExit("the advanced search never answered — the take is not usable")
            await zz(0.8)
            await r.hl("document.getElementById('raCount')", 8)
            await r.point("#raCount", 0.5, 0.5, 900)
            await r.shot("adv_count")
            await cue(3, 0.0)
            await r.click("#raSave", 0.5, 0.5, 900)
            await zz(1.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('raOut')", 150, 1100)
            await r.hl("document.getElementById('raOpen')", 6)
            await r.point("#raOpen", 0.5, 0.5, 900)
            await r.shot("adv_open")
        await r.scene("adv", adv)

        # ------------------------------------------------------------------ 07 matched tract
        async def tract(cue):
            await r.unhl()
            if await page.query_selector("#raOpen"):
                await r.click("#raOpen", 0.5, 0.5, 600)
            else:                                    # a dry run that starts here
                await page.evaluate("REC.sample['%s|%s'] = true" % M1)
                await spa(f"#/records/tract/{M1[0]}/{M1[1]}", "#ovAbs")
            await page.wait_for_selector("#ovAbs", timeout=180000); await zz(1.6)
            await r.restore_cursor()
            await r.hl("document.querySelector('.rec-head')", 8)
            await r.point(".rec-head h1", 0.5, 0.5, 900)
            await zz(1.6)
            await r.hl("document.getElementById('ovAbs')", 6)
            await r.point("#ovAbs .mlab", 0.5, 0.5, 900)
            await r.shot("tract_head")
            await cue(1, 0.0)
            await r.hl("document.getElementById('rcMap')", 4)
            await r.move(560, 560, 1300)
            await zz(1.0)
            await r.move(640, 470, 1100)
            await zz(0.6)
            await r.hl("document.getElementById('ovCounts')", 6)
            await r.point("#ovCounts .g3 > div:nth-child(2) b", 0.5, 0.5, 900)
            await zz(1.0)
            await r.point("#ovCounts .g3 > div:nth-child(3) b", 0.5, 0.5, 800)
            await r.shot("tract_wells")
            await cue(2, 0.0)
            await r.hl("document.getElementById('ovLegend')", 6)
            await r.point("#ovLegend", 0.8, 0.5, 900)
            await zz(1.2)
            await r.hl("document.getElementById('ovCounts')", 6)
            await r.point("#ovCounts p", 0.4, 0.5, 900)
            await r.shot("tract_lines")
        await r.scene("tract", tract)

        # ------------------------------------------------------------------ 08 parcel documents
        async def docs(cue):
            await tab("Documents", "#rdTable table")
            await r.restore_cursor()
            await r.hl("document.getElementById('rdTable')", 6)
            await r.point("#rdTable tbody tr:nth-child(1) td:nth-child(4)", 0.5, 0.5, 900)
            await zz(1.4)
            await r.point("#rdTable tbody tr:nth-child(1) td:nth-child(6)", 0.5, 0.5, 800)
            await r.shot("docs_table")
            await cue(1, 0.0)
            await r.hl("document.querySelector('.rec-sample')", 6)
            await r.point(".rec-sample b", 0.5, 0.5, 900)
            await r.shot("docs_sample")
            await cue(2, 0.0)
            await r.hl("document.getElementById('rdLegend')", 6)
            for i in (1, 3, 5):
                await r.point(f"#rdLegend .rec-legend > span:nth-child({i}) .mlab", 0.5, 0.5, 700); await zz(1.7)
            await r.shot("docs_legend")
            await cue(3, 0.0)
            await r.unhl()
            await r.scroll_el("document.querySelector(\"#rdTable tr[data-id='S08']\")", 330, 1000)
            await r.click("#rdTable tr[data-id='S08'] .rdSel", 0.5, 0.5, 900)
            await r.click("#rdTable tr[data-id='S11'] .rdSel", 0.5, 0.5, 700)
            await zz(0.4)
            await r.hl("document.querySelector('.rec-bar')", 6)
            await r.point("#rdSelN", 0.6, 0.5, 900)
            await zz(1.0)
            await r.click("#rdBuild", 0.5, 0.5, 800)
            await page.wait_for_selector("#drawer:not([hidden])", timeout=60000); await zz(0.6)
            await r.hl("document.getElementById('drawer')", 0)
            await r.point("#drawer p.small", 0.4, 0.5, 900)
            await r.shot("docs_copy")
        await r.scene("docs", docs)

        # ------------------------------------------------------------------ 09 preview and machine reading
        async def preview(cue):
            await r.unhl()
            await r.click("#drawerClose", 0.5, 0.5, 700)
            await zz(0.4)
            await r.scroll_el("document.querySelector(\"#rdTable tr[data-id='S08']\")", 300, 900)
            await r.click("#rdTable tr[data-id='S08'] a.rdOpen", 0.5, 0.5, 900)
            await page.wait_for_selector("#rdSum", timeout=180000); await zz(1.0)
            await r.restore_cursor()
            await r.hl("document.getElementById('rdPage')", 4)
            await r.point("#rdPage", 0.45, 0.35, 1100)
            await r.shot("prev_page")
            await cue(1, 0.0)
            await r.hl("document.getElementById('rdSum')", 6)
            for i in (1, 4, 5, 6):
                await r.point(f"#rdSum .rec-fieldrow:nth-of-type({i}) .v", 0.3, 0.5, 700); await zz(0.85)
            await r.point("#rdSum .rec-fieldrow:nth-of-type(6) .conf", 0.5, 0.5, 700)
            await r.shot("prev_sum")
            await cue(2, 0.0)
            await r.hl("document.getElementById('rdLook')", 6)
            await r.point("#rdLook .rec-look", 0.4, 0.5, 900)
            await zz(1.4)
            await r.point("#rdPage .hl.look", 0.5, 0.5, 1100)
            await r.shot("prev_look")
            await cue(3, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('rdTextBox')", 560, 1000)
            await r.click("#rdTextBox summary", 0.2, 0.5, 900)
            await zz(0.5)
            await r.scroll_el("document.getElementById('rdTextBox')", 300, 1000)
            await r.hl("document.getElementById('rdTextBox')", 6)
            await zz(1.6)
            await r.hl("document.getElementById('rdDisc')", 6)
            await r.point("#rdDisc", 0.3, 0.5, 900)
            await r.shot("prev_text")
        await r.scene("preview", preview)

        # ------------------------------------------------------------------ 10 analysis
        async def analysis(cue):
            await spa(f"#/records/tract/{M1[0]}/{M1[1]}/analysis", "#anChain svg")
            await r.hl("document.getElementById('anChain')", 6)
            await r.point("#anChain svg", 0.12, 0.12, 1000)
            await zz(0.8)
            await r.move(1150, 330, 1600)
            await r.shot("an_chain")
            await cue(1, 0.0)
            await r.hl("document.getElementById('anTiles')", 6)
            for i in (1, 2, 3):
                await r.point(f"#anTiles .tile:nth-child({i}) b", 0.4, 0.5, 700); await zz(1.0)
            await r.shot("an_tiles")
            await cue(2, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('anFlags')", 90, 1200)
            await r.hl("document.getElementById('anFlags')", 6)
            for i in (1, 2, 3):
                await r.point(f"#anFlags .rec-flag:nth-of-type({i}) b", 0.3, 0.5, 800); await zz(1.4)
            await r.shot("an_flags")
            await cue(3, 0.0)
            await r.hl("document.getElementById('anLeases')", 6)
            await r.point("#anLeases tbody tr:last-child td:last-child", 0.4, 0.5, 900)
            await r.shot("an_leases")
        await r.scene("analysis", analysis)

        # ------------------------------------------------------------------ 11 pay zones and wells
        async def zones(cue):
            await tab("Pay zones", "#pzHeat")
            await r.restore_cursor()
            await r.hl("document.getElementById('pzHeat')", 6)
            await r.point("#pzHeat .heat tbody tr:nth-child(2) th", 0.4, 0.5, 900)
            await r.shot("pz_heat")
            await cue(1, 0.0)
            await r.hl("document.querySelector('#pzHeat .heat tbody tr:nth-child(2)')", 3)
            await r.point_js("[...document.querySelectorAll('#pzHeat .heat tbody tr:nth-child(2) td.hot')].pop()", 0.5, 0.5, 1000)
            await zz(1.2)
            await r.hl("document.querySelector('#pzHeat .heat tbody tr:nth-child(3)')", 3)
            await r.point_js("[...document.querySelectorAll('#pzHeat .heat tbody tr:nth-child(3) td.hot')].pop()", 0.5, 0.5, 900)
            await zz(1.2)
            await r.hl("document.getElementById('pzTiles')", 6)
            await r.point("#pzTiles .tile:nth-child(2) b", 0.5, 0.5, 900)
            await r.shot("pz_rows")
            await cue(2, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('pzWells')", 90, 1300)
            await r.hl("document.getElementById('pzWells')", 6)
            await r.point("#pzWells tbody tr:nth-child(2) td:nth-child(5)", 0.4, 0.5, 900)
            await r.shot("pz_wells")
            await cue(3, 0.0)
            await r.unhl()
            await r.scroll_el("document.getElementById('pzBasis')", 380, 1100)
            await r.hl("document.getElementById('pzBasis')", 6)
            await r.point("#pzBasis b", 0.5, 0.5, 900)
            await r.shot("pz_basis")
        await r.scene("zones", zones)

        # ------------------------------------------------------------------ 12 runsheet
        async def runsheet(cue):
            await tab("Runsheet", "#rsCard table")
            await r.restore_cursor()
            await r.hl("document.querySelector('#rsCard table thead')", 4)
            await r.point("#rsCard table thead th:nth-child(7)", 0.5, 0.5, 900)
            await zz(0.8)
            await r.unhl()
            await r.scroll_el("document.querySelector(\".rec-note[data-id='S08']\")", 330, 1100)
            await r.hl("document.querySelector(\".rec-note[data-id='S08']\").closest('tr')", 4)
            await r.click(".rec-note[data-id='S08']", 0.3, 0.5, 900)
            await page.keyboard.press("Control+A"); await page.keyboard.press("Delete")
            await r.type("Pull Vol 2950 Pg 210; check margin note", 2.4)
            await r.shot("rs_note")
            await cue(1, 0.0)
            await r.unhl()
            await r.scroll_by(-4000, 900)
            await r.hl("document.getElementById('rsXlsx')", 6)
            await r.click("#rsXlsx", 0.5, 0.5, 900)
            await zz(1.2)
            await r.hl("document.getElementById('rsPdf')", 6)
            await r.point("#rsPdf", 0.5, 0.5, 800)
            await r.shot("rs_export")
        await r.scene("runsheet", runsheet)

        # ------------------------------------------------------------------ close
        async def close(cue):
            await r.unhl()
            await page.evaluate("window.__rec.tag(null)")
            await page.evaluate(f"document.getElementById('__card').style.transition='opacity ' + (0.9 * window.__SLOW) + 's ease'; window.__rec.card({json.dumps(END)})")
            await zz(1.0)
            await r.shot("end")
        await r.scene("close", close)
        await zz(1.2)
        if not DRY:
            await cdp.send("Page.stopScreencast")
            await asyncio.sleep(0.5)
        t_end = time.time()
        json.dump({"t0": r.t0, "t_end": t_end, "slow": SLOW, "frames": r.frames}, open(os.path.join(OUT, "frames.json"), "w"))
        json.dump(r.timeline, open(os.path.join(OUT, "timeline.json"), "w"), indent=1)
        print("frames", len(r.frames), "length", round(t_end - r.t0, 1), "s")
        await br.close()

asyncio.run(main())
