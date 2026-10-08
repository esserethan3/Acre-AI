"""Record the Acre AI statewide walkthrough (Texas large tracts, Hill Country examples).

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
  #__card .fine{font-size:16px;color:#8fa4ad;margin-top:30px;letter-spacing:.02em}`;
  const add = () => { if (!document.documentElement) return setTimeout(add, 20); document.documentElement.appendChild(css);
    for (const id of ['__cur', '__hl', '__fade', '__card']) { if (!document.getElementById(id)) { const d = document.createElement('div'); d.id = id; document.documentElement.appendChild(d); } }
    document.getElementById('__cur').innerHTML = '<svg width="30" height="30" viewBox="0 0 30 30"><path d="M4 2.5 L4 23.5 L9.6 18.4 L13.4 26.6 L17.2 25 L13.5 16.9 L21 16.9 Z" fill="#101820" stroke="#ffffff" stroke-width="1.8" stroke-linejoin="round"/></svg>';
    if (window.__cx != null) document.getElementById('__cur').style.transform = `translate(${window.__cx - 4}px,${window.__cy - 2}px)`; };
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
<h1>Find land worth developing, anywhere in Texas</h1>
<p>Every 500+ acre tract in all 254 counties · screened for developing and selling lots</p>
<div class="fine">Screening results from the current scoring model (dsl-2). Not an appraisal, a feasibility study or an approval.</div>"""
END = """<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:28px"></div>
<h1>Every large tract in Texas, ranked and explained.</h1>
<p>Screening results: the financial value is a placeholder until lot economics are tested, and lot tests are indicative.</p>
<div class="fine">Texas · 254 counties · develop-and-sell-lots model dsl-2</div>
<div class="fine" style="margin-top:8px">Data: TxGIO StratMap parcels · parcel data © Loveland Technologies, regrid.com (Burnet) · FEMA NFHL · USGS 3DEP · PUC CCN · USDA SSURGO · TxDOT · Census LODES · basemap USGS The National Map</div>"""

P1, P2, P3 = ("Travis", "0456180304"), ("Comal", "780802000100"), ("Comal", "740151001800")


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
        lines = [s for s in NARR["scenes"] if s["id"] == sid][0]["lines"]
        start = time.time()
        offs, t = [], LEAD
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
        ctx = await br.new_context(no_viewport=True)
        await ctx.route("https://basemap.nationalmap.gov/**", fetch_tile)
        await ctx.add_init_script(f"window.__SLOW = {SLOW};" + INIT)
        page = await ctx.new_page()
        # sign in and warm every page the film visits, off camera
        await page.goto(B + "/"); await page.wait_for_selector("input[type=password]")
        await page.fill("input[type=email]", os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com")); await page.fill("input[type=password]", os.environ["ACRE_DEMO_PASSWORD"])
        await page.click("button:has-text('Sign in')"); await page.wait_for_timeout(2500)
        for c, a in (P1, P2, P3):
            await page.goto(f"{B}/#/site/{c}/{a}?{STRAT_QS}"); await page.wait_for_selector("#dslCard", timeout=300000); await page.wait_for_timeout(1500)
        for q in (QUERY, QUERY2):
            await page.goto(f"{B}/#/search/" + q.replace(" ", "%20")); await page.wait_for_selector(".funnel", timeout=120000); await page.wait_for_timeout(800)
        await page.goto(f"{B}/#/map"); await page.wait_for_timeout(4000)
        await page.evaluate("""localStorage.setItem('acre.compare', JSON.stringify([
          {county:'%s',apn:'%s',use:'residential',acres_min:500,acres_max:3000,strategy:'develop_and_sell_lots'},
          {county:'%s',apn:'%s',use:'residential',acres_min:500,acres_max:3000,strategy:'develop_and_sell_lots'}]));
          localStorage.setItem('acre.recent', JSON.stringify([]));""" % (P1[0], P1[1], P2[0], P2[1]))
        await page.goto(B + "/#/"); await page.wait_for_selector("#homeQ"); await page.wait_for_timeout(1200)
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

        # ------------------------------------------------------------------ close
        async def close(cue):
            await r.unhl()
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
