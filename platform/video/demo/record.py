"""Record the Acre AI product demonstration: one Texas land search followed from the question to the hand-off.

    python3 record.py <outdir> [--dry]

Drives the running portal (ACRE_PORTAL, default http://127.0.0.1:8320) in headless Chromium at 1707x860 CSS px
x 1.5 (2560x1290 device px; the assembler adds a 150 px caption band for a 2560x1440 frame), captures frames
through the CDP screencast, and writes:
  <outdir>/frames/NNNNN.jpg + frames.json   timestamped frames
  <outdir>/timeline.json                     when each narration line plays (relative to the first frame), and
                                             where each scene starts and ends, so the assembler can order them
  <outdir>/downloads/                        the files the film downloads (memo PDF, runsheet Excel)
  <outdir>/viewer/                           the pages that open those files on camera
Every action is a real interaction with the portal. Each scene's lines are laid out from the measured TTS
durations, and the choreography waits for the line it illustrates. Timed actions run at half speed while
recording and play back at double speed, so portal responses appear at twice their real speed (the film says so).

The preview scene is recorded last (it shows the finished compare tray, finding and task list) and the
assembler puts it first. The deep-dive scene is recorded after it and assembled as its own file.
--dry takes a screenshot at every cue instead of recording; ACRE_FROM=<scene> starts a dry run at that scene,
ACRE_ONLY=<scene,...> runs only those scenes, ACRE_SLOW overrides the half-speed factor.
"""
import asyncio, base64, datetime, html, json, math, os, sys, time, urllib.parse
import requests
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.environ.get("ACRE_VIDEO_AUDIO", os.path.join(HERE, "audio"))
OUT = os.path.abspath(sys.argv[1]); DRY = "--dry" in sys.argv
FROM = os.environ.get("ACRE_FROM")
ONLY = set(filter(None, (os.environ.get("ACRE_ONLY") or "").split(",")))
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8320")
SLOW = float(os.environ.get("ACRE_SLOW", "2.0"))
W_CSS, H_CSS, DPR = 1707, 860, 1.5
CHROME_PAD = int(os.environ.get("ACRE_CHROME_PAD", "87"))   # headless keeps this much of the window for its own frame
Q = "Hill Country, 500 acres or larger, develop and sell lots, show me the best"
STRAT_QS = "use=residential&load_mw=10&water_afy=800&acres_min=500&acres_max=3000&strategy=develop_and_sell_lots"
A, C, X, M = ("Travis", "0456180304"), ("Comal", "780802000100"), ("Travis", "0456080104"), ("Midland", "00004110.013.1000")
A_LONLAT = (-97.797211, 30.102015)
PROJECT = "Hill Country lots — Q4 2026"
SEARCH_NAME = "Hill Country lots, the best at 500+ acres"
NOTE = "Screening decision: advance to diligence. Will-serve drafts saved for Creedmoor-Maha WSC (water) and the City of Austin (sewer)."
TASK = "Send the will-serve requests: Creedmoor-Maha WSC (water) and City of Austin (sewer)"
TASK_DUE = "2026-10-15"
RS_NOTE = "1/2 of the minerals reserved in 1974: run the mineral estate forward before platting"
LEAD, GAP, TAIL = 0.6, 0.42, 0.5
LEAD_SEC = 3.8          # a chapter opens on its lower-third title before the first line
ORDER = ["ask", "hill", "whynot", "scenario", "anchor", "water", "score", "compare", "recreal", "recsample", "handoff", "close", "preview", "deep"]
DUR = {(d["scene"], d["i"]): d["dur"] for d in json.load(open(os.path.join(AUDIO, "durations.json")))}
NARR = json.load(open(os.path.join(HERE, "narration.json")))
SCN = {s["id"]: s for s in NARR["scenes"]}
NCH = NARR.get("chapters", 8)

sys.path.insert(0, os.path.dirname(HERE))
import rec                                                              # noqa: E402
from rec import INIT, SEC_HTML, zz, fetch_tile, pdf_viewer, xlsx_viewer, Rec   # noqa: E402,F401
rec.configure(OUT=OUT, DRY=DRY, FROM=FROM, ONLY=ONLY, B=B, SLOW=SLOW, W_CSS=W_CSS, H_CSS=H_CSS, DPR=DPR, DUR=DUR, SCN=SCN, NCH=NCH,
              LEAD=LEAD, GAP=GAP, TAIL=TAIL, LEAD_SEC=LEAD_SEC)

FINE = ("Recorded live in the Acre AI portal on 12 October 2026. Portal responses play at twice their real speed; the search times the portal "
        "prints are real. Screening results from model dsl-2 (2026-10-08), not an appraisal, a feasibility study, a title opinion or an approval.")
TITLE = f"""<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:26px"></div>
<h1>From a Texas land search to an acquisition hand-off</h1>
<div class="flow"><span>Find suitable land</span><span>Understand the constraints</span><span>Compare alternatives</span><span>Investigate the records</span><span>Decide what to verify</span><span>Hand it to the team</span></div>
<div class="fine">{FINE}</div>"""
SAMPLE_CARD = """<div class="k">ACRE <span>AI</span> · LAND RECORDS</div><div class="rule" style="margin-top:26px"></div>
<div><span class="stamp">SAMPLE INSTRUMENT SET</span></div>
<h1>Midland County · Section 13, Block 41 T1S · Abstract 334</h1>
<p><b style="color:#fff">Real:</b> the tract, its survey and abstract, and the Railroad Commission's wells and pipelines.</p>
<p><b style="color:#ff8a80">Sample:</b> all 14 instruments shown next. Every party is fictitious (Sample, Example, Demo, Specimen, Placeholder), every page is watermarked, and no Midland record was bought or read.</p>
<div class="fine">Shown because no county's clerk index is loaded yet (0 of 254). The sample demonstrates the desk; it is not this tract's record.</div>"""
END = """<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:22px"></div>
<h1 style="font-size:40px;margin:14px 0 18px">Hill Country, 500+ acres, Develop and sell lots, the best: the screening decision</h1>
<div class="cols">
 <div class="col"><b>What the team knows</b><ul>
  <li><b style="display:inline;letter-spacing:0;text-transform:none;font-size:17.5px">Advance</b> Travis 0456180304: 66.7, every gate passed; water and sewer service areas overlap; 8.7% in the 1% floodplain; about 916 net developable acres (estimate); Abstract 218, exact.</li>
  <li><b style="display:inline;letter-spacing:0;text-transform:none;font-size:17.5px">Hold</b> Comal 780802000100: 66.6; no sewer certificate, septic rated very limited.</li>
  <li><b style="display:inline;letter-spacing:0;text-transform:none;font-size:17.5px">Exclude</b> Travis 0456080104: 65.0, blocked by the holder gate.</li></ul></div>
 <div class="col u"><b>What remains unverified</b><ul>
  <li>Water and sewer capacity and connection: will-serve drafts saved, not sent.</li>
  <li>Legal access: frontage on a mapped road is not access.</li>
  <li>The mineral estate, and the pipeline grants that govern the easements.</li>
  <li>Lot economics: financial 25 is a placeholder for missing evidence.</li></ul></div>
 <div class="col n"><b>The next decision</b><ul>
  <li>Take the Travis tract into diligence when Creedmoor-Maha and Austin answer.</li>
  <li>Re-screen the Comal ranch when an engineer scopes its wastewater.</li>
  <li>Next for the product: county clerk indexes loaded and matched (0 of 254 today; the instruments shown were a labelled sample).</li></ul></div>
</div>
<div class="fine" style="margin-top:14px">Data: TxGIO StratMap Land Parcels 2026 · Railroad Commission of Texas (surveys, wells, pipelines, permits) · Texas GLO · TWDB drillers' reports, GAM/MAG, State Water Plan · PUC CCN · TCEQ · EPA NPDES · FEMA NFHL · USGS 3DEP and The National Map · USDA NAIP and SSURGO · TxDOT · Census LODES</div>"""

async def main():
    os.makedirs(OUT, exist_ok=True); os.makedirs(os.path.join(OUT, "downloads"), exist_ok=True)
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium-1194/chrome-linux/chrome"),
                                      args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars",
                                            f"--force-device-scale-factor={DPR}", f"--window-size={W_CSS},{H_CSS + CHROME_PAD}", "--allow-file-access-from-files"])
        ctx = await br.new_context(no_viewport=True, color_scheme="dark", accept_downloads=True)
        await ctx.route("https://basemap.nationalmap.gov/**", fetch_tile)
        await ctx.add_init_script(f"window.__SLOW = {SLOW};" + INIT)
        page = await ctx.new_page()
        page.on("pageerror", lambda e: print("pageerror:", str(e)[:200], flush=True))
        r = Rec(page, None)
        print("viewport", await page.evaluate("[innerWidth, innerHeight, devicePixelRatio]"), flush=True)

        # ------------------------------------------------------------ sign in and warm every page the film visits, off camera
        await page.goto(B + "/"); await page.wait_for_selector("input[type=password]")
        await page.fill("#email", os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com")); await page.fill("#pw", os.environ["ACRE_DEMO_PASSWORD"])
        await page.click("#loginForm button"); await page.wait_for_selector("#shell:not([hidden])"); await page.wait_for_timeout(2500)

        async def warm_hash(h, sel, ms=1500):
            await page.evaluate(f"location.hash = {json.dumps(h)}"); await page.wait_for_selector(sel, timeout=300000); await page.wait_for_timeout(ms)
        warm = os.environ.get("ACRE_WARM", "1") == "1"
        if warm:
            for q in (Q,):
                await warm_hash("#/search/" + urllib.parse.quote(q), ".funnel")
                await page.click("#edgeCard summary"); await page.wait_for_selector("#edgeOut table", timeout=300000); await page.wait_for_timeout(600)
            await page.evaluate("""(async () => { const q = %s; const post = (p, b) => fetch(p, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(b)});
              await post('/api/search/explain', {text: q, county: 'Travis', apn: '0456080104'});
              await post('/api/search/scenarios', {text: q, variants: [{overrides: {acres_min: 1000}}]});
              await post('/api/search/scenarios', {text: q, variants: [{overrides: {flood_max_pct: 5}}]}); })()""" % json.dumps(Q))
            for c, a in (A, C, X):
                await warm_hash(f"#/site/{c}/{a}?{STRAT_QS}", "#dslCard", 2500)
            await page.wait_for_selector("#geomBody table", timeout=300000); await page.wait_for_timeout(1500)
            await warm_hash("#/search/" + urllib.parse.quote(Q), ".funnel")
            await warm_hash("#/map", "#map", 6000)
            for c, a in (A, M):
                await warm_hash(f"#/records/tract/{c}/{a}", "#ovAbs", 5000)
            await warm_hash(f"#/records/tract/{A[0]}/{A[1]}/water", "#wtTiles", 5000)
            await page.evaluate("""(async () => { const m = '/api/records/tract/Midland/00004110.013.1000';
              await Promise.all([fetch(m + '/analysis?sample=1'), fetch(m + '/documents?sample=1'), fetch(m + '/doc/S01?sample=1'), fetch(m + '/doc/S08?sample=1'),
                fetch(m + '/doc/S13?sample=1'), fetch(m + '/wells?radius=2'), fetch(m + '/runsheet.xlsx?sample=1')]); })()""")
            await page.wait_for_timeout(1500)
        await page.evaluate("""(() => { const c = (x, y) => ({county: x, apn: y, use: 'residential', load_mw: 10, water_afy: 800, acres_min: 500, acres_max: 3000, strategy: 'develop_and_sell_lots'});
          localStorage.setItem('acre.compare', JSON.stringify([c('%s', '%s'), c('%s', '%s'), c('%s', '%s')]));
          localStorage.setItem('acre.recent', JSON.stringify([])); localStorage.removeItem('acre.rec.sample');
          localStorage.setItem('acre.rec.last', JSON.stringify({tab: 'abstract'})); })()""" % (A + C + X))
        await page.evaluate("location.hash = '#/home'"); await page.reload(); await page.wait_for_selector("#homeQ"); await page.wait_for_timeout(1200)
        await page.evaluate("document.getElementById('topQ').value = ''")
        await page.evaluate(f"window.__rec.card({json.dumps(TITLE)}); document.getElementById('__card').style.transition='none'; document.getElementById('__card').style.opacity=1; document.getElementById('__cur').style.transition='none'; document.getElementById('__cur').style.opacity=0;")
        await page.wait_for_timeout(600)
        cdp = await ctx.new_cdp_session(page)
        r.cdp = cdp
        if not DRY:
            cdp.on("Page.screencastFrame", lambda e: asyncio.ensure_future(r.on_frame(e)))
            await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 88, "maxWidth": int(W_CSS * DPR + 1), "maxHeight": int(H_CSS * DPR), "everyNthFrame": 1})
        await page.mouse.move(r.cx, r.cy)
        r.t0 = time.time()
        E = r.ev

        def tr_cell(table, label, col):
            return f"(() => {{ const t = window.__rec.row({json.dumps(table)}, {json.dumps(label)}); return t ? t.querySelectorAll('td')[{col}] : null; }})()"

        # ================================================================== 1 · the ask
        async def ask(cue):
            await E("document.getElementById('__card').style.transition='opacity ' + (0.9 * window.__SLOW) + 's ease'; window.__rec.card(null)")
            await zz(1.0)
            await r.shot("home")
            await cue(0, 0.2)
            await r.click("document.getElementById('homeQ')", 0.15, 0.5, 700)
            await r.type(Q, 5.0)
            await zz(0.4)
            await page.keyboard.press("Enter")
            await r.wait(".funnel"); await zz(0.6)
            await r.shot("funnel")
            await cue(1, 0.1)
            await r.hl("document.querySelector('#view .chip.static').parentElement", 6)
            await r.point("window.__rec.find('#view .chip.static', 'Hill Country')", 0.5, 0.5, 900)
            await cue(1, 5.0)
            await r.point("window.__rec.find('#view .chip.static', 'ranked by its score')", 0.75, 0.5, 900)
            await r.shot("chips")
            await cue(2, 0.1)
            await r.hl("document.querySelector('.funnel')", 6)
            await r.point("document.querySelectorAll('.funnel .step')[1]", 0.3, 0.6, 900)
            await cue(2, 6.0)
            await r.point("document.querySelectorAll('.funnel .step')[3]", 0.3, 0.6, 900)
            await r.shot("funnel_hl")
            await cue(3, 0.1)
            await r.hl("document.getElementById('indexLine')", 8)
            await r.point("document.getElementById('indexLine')", 0.5, 0.7, 1000)
            b = await r.bbox("document.getElementById('indexLine')")
            note = ("<div class='h'>COVERAGE · FROM THE DATA AUDIT</div><b>92,026</b> tracts of 500+ acres in <b>252</b> counties (TxGIO StratMap Land Parcels 2026): "
                    "one record per tract, duplicate accounts on one boundary folded in.<br>"
                    "Not covered: <b>Donley</b> (not in TxGIO's parcel collection) and <b>Burnet</b> (its roll is not loaded).<br><span style='color:#9fb3bb'>252 of Texas's 254 counties.</span>")
            await E(f"window.__rec.note({json.dumps(note)}, {max(20, (b or {'x': 1100})['x'] + (b or {'width': 200})['width'] - 560)}, {(b or {'y': 20})['y'] + 46})")
            await r.shot("coverage")
            await cue(3, 9.0)
            await r.unhl()
        await r.scene("ask", ask)

        async def hill(cue):
            await E("window.__rec.note(null)")
            await r.unhl()
            await r.scroll_el("document.querySelector('#view h2')", 90, 1100)
            await cue(0, 0.0)
            await r.hl("document.querySelector('#view .tbl table tbody tr')", 4)
            await r.point("document.querySelectorAll('#view .tbl table tbody tr')[0].querySelectorAll('td')[5]", 0.1, 0.3, 900)
            await cue(0, 6.5)
            await r.hl("document.querySelectorAll('#view .tbl table tbody tr')[1]", 4)
            await r.point("document.querySelectorAll('#view .tbl table tbody tr')[1].querySelectorAll('td')[5]", 0.1, 0.3, 900)
            await r.shot("rows")
            await cue(1, 0.0)
            await r.hl("document.querySelector('#view .tbl table tbody tr')", 4)
            await r.point("document.querySelectorAll('#view .tbl table tbody tr')[0].querySelectorAll('td')[7]", 0.5, 0.5, 900)
            await cue(1, 6.0)
            await r.scroll_el("window.__rec.find('#view h2', 'Qualified, next')", 90, 1400)
            await r.hl("window.__rec.find('#view h2', 'Qualified, next')", 6)
            await r.shot("next75")
        await r.scene("hill", hill)

        # ================================================================== 2 · why not, and what if
        async def whynot(cue):
            await r.unhl()
            await r.scroll_top(700)
            await cue(0, 0.0)
            await r.click("document.querySelector('#edgeCard summary')", 0.2, 0.5, 900)
            await r.wait("#edgeOut table"); await zz(0.4)
            await r.scroll_el("document.getElementById('edgeCard')", 90, 900)
            await r.hl("document.querySelector('#edgeOut tbody tr')", 4)
            await cue(0, 6.0)
            await r.hl2("document.querySelector('#edgeOut tbody tr td:last-child')")
            await r.point("document.querySelector('#edgeOut tbody tr td:last-child a')", 0.5, 0.5, 900)
            await r.shot("edge_hc")
            await cue(1, 0.0)
            await r.hl("window.__rec.row('#edgeOut', 'passes the develop')", 4)
            await E("window.__rec.hl2(null)")
            await zz(2.2)
            await r.click("document.querySelector('#whyCard summary')", 0.2, 0.5, 900)
            await zz(0.4)
            await r.click("document.getElementById('whyCounty')", 0.3, 0.5, 700)
            await r.type("Travis", 0.9)
            await r.click("document.getElementById('whyApn')", 0.3, 0.5, 600)
            await r.type(X[1], 1.4)
            await r.click("document.querySelector('#whyForm button')", 0.5, 0.5, 600)
            await r.wait("#whyOut table"); await zz(0.4)
            await r.scroll_el("document.getElementById('whyCard')", 90, 900)
            await r.hl("document.getElementById('whyOut')", 6)
            await r.hl2("window.__rec.row('#whyOut', 'not met')")
            await r.shot("whynot")
            await cue(2, 0.0)
            await r.click("document.querySelector('#whyOut a.ul')", 0.5, 0.5, 900)
            await r.wait("#heroDsl"); await r.jump_top(); await zz(0.6)
            await r.hl("document.getElementById('heroDsl').parentElement", 8)
            await r.point("window.__rec.find('.hero .tier', 'blocked')", 0.5, 0.5, 900)
            await cue(2, 4.0)
            await r.scroll_el("document.getElementById('dslCard')", 100, 900)
            await r.hl("window.__rec.find('#dslCard p.warn', 'Blocked')", 6)
            await r.point("window.__rec.find('#dslCard p.warn', 'Blocked')", 0.4, 0.5, 900)
            await r.shot("blocked")
            await cue(3, 0.0)
        await r.scene("whynot", whynot)

        async def scenario(cue):
            await r.spa("#/search/" + urllib.parse.quote(Q), ".funnel", 0.8)
            await r.click("document.querySelector('#scenarioBox summary')", 0.2, 0.5, 900)
            await r.scroll_el("document.getElementById('scenarioBox')", 90, 800)
            await cue(0, 0.0)
            await r.click("document.querySelector('#scForm .sc[data-k=acres_min]')", 0.5, 0.5, 800)
            await page.keyboard.press("Control+A"); await r.type("1000", 0.6)
            await r.click("document.querySelector('#scForm button[type=submit]')", 0.5, 0.5, 700)
            await r.wait("#scOut table"); await zz(0.3)
            await r.hl("window.__rec.row('#scOut', 'Meet the hard')", 4)
            await r.point("window.__rec.row('#scOut', 'Meet the hard').querySelectorAll('td')[2]", 0.8, 0.5, 900)
            await cue(0, 5.0)
            await r.hl2("window.__rec.find('#scOut .grid2 > div', 'Leave Tier 1')")
            await r.point("window.__rec.find('#scOut .grid2 > div', 'Leave Tier 1').querySelector('li')", 0.75, 0.5, 900)
            await r.shot("sc_acres")
            await cue(1, 0.0)
            await r.unhl()
            await r.click("document.querySelector('#scForm .sc[data-k=acres_min]')", 0.5, 0.5, 700)
            await page.keyboard.press("Control+A"); await r.type("500", 0.5)
            await r.click("document.querySelector('#scForm .sc[data-k=flood_max_pct]')", 0.5, 0.5, 800)
            await page.keyboard.press("Control+A"); await r.type("5", 0.3)
            await E("document.getElementById('scOut').innerHTML = ''")
            await r.click("document.querySelector('#scForm button[type=submit]')", 0.5, 0.5, 700)
            await r.wait("#scOut table"); await zz(0.3)
            await E("window.__rec.hl2(null)")
            await r.hl("window.__rec.row('#scOut', 'Meet the hard')", 4)
            await zz(1.6)
            await r.hl2("window.__rec.find('#scOut .grid2 > div', 'Leave Tier 1')")
            await r.point("window.__rec.find('#scOut .grid2 > div', 'Leave Tier 1').querySelector('li')", 0.75, 0.5, 900)
            await r.shot("sc_flood")
            await cue(2, 0.0)
        await r.scene("scenario", scenario)

        # ================================================================== 3 · one tract, on the map
        async def anchor(cue):
            await r.unhl()
            await r.scroll_top(700)
            await r.click("document.querySelector('#view a.chip[href=\"#/map\"]')", 0.5, 0.5, 900)
            await r.wait("#map"); await zz(2.5)
            await cue(0, 0.0)
            await E("""(() => { const rows = [...(LAST.tier1 || [])]; const b = new maplibregl.LngLatBounds();
              rows.forEach(x => x.lon != null && b.extend([x.lon, x.lat])); MAP.fitBounds(b, {padding: {top: 60, bottom: 60, left: 80, right: 80}, maxZoom: 10, duration: %d}); })()""" % int(900 * SLOW))
            await zz(3.2)
            await E("MAP.flyTo({center: [%f, %f], zoom: 12.6, duration: %d})" % (A_LONLAT[0], A_LONLAT[1], int(2600 * SLOW)))
            await zz(3.4)
            p = await E("(() => { const q = MAP.project([%f, %f]); const b = document.getElementById('map').getBoundingClientRect(); return [b.left + q.x, b.top + q.y]; })()" % A_LONLAT)
            await r.click_at(p[0], p[1], 1000)
            await zz(0.8)
            await r.point("document.querySelector('.maplibregl-popup a')", 0.5, 0.5, 800)
            await r.shot("map_popup")
            await cue(1, 0.0)
            await r.click("document.querySelector('.maplibregl-popup a')", 0.5, 0.5, 500)
            await r.wait("#heroDsl"); await zz(0.6)
            await r.hl("document.getElementById('heroDsl').parentElement", 8)
            await r.point("document.getElementById('heroDsl')", 0.6, 0.6, 900)
            await r.shot("anchor_hero")
            await cue(2, 0.0)
            await r.wait("#aerialCard:not([hidden])")
            await r.scroll_el("document.getElementById('aerialCard')", 70, 1100)
            await r.hl("document.getElementById('aerialImg')", 4)
            await r.point("document.getElementById('aerialImg')", 0.55, 0.45, 900)
            await r.shot("aerial")
            await cue(3, 0.0)
            await r.wait("#geomBody table")
            await r.scroll_el("document.getElementById('geomCard')", 40, 1100)
            await r.hl("window.__rec.row('#geomBody', 'Regulatory floodway')", 3)
            for i, lab in enumerate(["1% annual", "Ground over 15%", "Pipeline easements"]):
                await cue(3, 3.6 + 3.2 * i)
                await r.hl(f"window.__rec.row('#geomBody', {json.dumps(lab)})", 3)
            await r.shot("geom_rows")
            await cue(4, 0.0)
            await r.hl("window.__rec.find('#geomBody th', 'Added')", 4)
            await r.point("window.__rec.find('#geomBody th', 'Added')", 0.5, 0.5, 800)
            await cue(4, 3.6)
            await r.hl("window.__rec.row('#geomBody', 'Net developable')", 3)
            await cue(4, 8.6)
            await r.scroll_el("window.__rec.find('#geomBody li', 'wetlands')", 260, 900)
            await r.hl("window.__rec.find('#geomBody li', 'wetlands')", 4)
            await r.shot("geom_net")
            await cue(5, 0.0)
            await r.scroll_el("window.__rec.find('#geomBody li', 'road frontage')", 300, 900)
            await r.hl("window.__rec.find('#geomBody li', 'road frontage')", 4)
            await r.point("window.__rec.find('#geomBody li', 'road frontage')", 0.4, 0.4, 900)
            await r.shot("frontage")
            await cue(6, 0.0)
            await r.unhl()
            await r.scroll_top(900)
            await r.click("document.getElementById('btnRecords')", 0.5, 0.5, 900)
            await r.wait("#ovAbs"); await zz(2.6)
            await r.hl("document.getElementById('rcMap')", 4)
            await r.point("document.getElementById('rcMap')", 0.62, 0.45, 1000)
            await cue(6, 5.0)
            await r.hl("document.getElementById('ovLegend')", 4)
            await r.shot("rec_map")
        await r.scene("anchor", anchor)

        # ================================================================== 4 · water and wastewater
        async def water(cue):
            await r.unhl()
            await cue(0, 0.0)
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim().startsWith('Water'))", 0.5, 0.5, 900)
            await r.wait("#wtTiles"); await zz(2.5)
            await r.hl("document.getElementById('wtTiles')", 6)
            await zz(0.8)
            await r.hl("document.getElementById('wtTiles')", 6)
            await r.shot("water_tiles")
            await cue(1, 0.0)
            await r.hl("[...document.querySelectorAll('#wtTiles .tile')].slice(0, 2).reduce((a, b) => a)", 4)
            await r.hl2("document.querySelectorAll('#wtTiles .tile')[1]")
            await r.point("document.querySelectorAll('#wtTiles .tile')[0]", 0.5, 0.6, 900)
            await cue(1, 8.0)
            await E("window.__rec.hl2(null)")
            await r.hl("window.__rec.find('.wt-group[data-g=service] summary', 'water system')", 4)
            await r.point("window.__rec.find('.wt-group[data-g=service] summary', 'water system')", 0.85, 0.75, 900)
            await r.shot("water_system")
            await cue(2, 0.0)
            await r.hl("window.__rec.find('#wtAvail .row', 'None is a will-serve')", 4)
            await r.point("window.__rec.find('#wtAvail .row', 'None is a will-serve')", 0.75, 0.5, 900)
            await cue(3, 0.0)
            await r.hl("window.__rec.find('.wt-group[data-g=service] summary', 'wastewater capacity')", 4)
            await r.point("window.__rec.find('.wt-group[data-g=service] summary', 'wastewater capacity')", 0.9, 0.7, 900)
            await r.shot("ww_capacity")
            await cue(4, 0.0)
            await r.scroll_el("document.getElementById('wtWells')", 60, 1200)
            await r.hl("[...document.querySelectorAll('#wtWells tbody tr')].slice(0, 3).reduce((a, b) => a)", 3)
            await E("""(() => { const rs = [...document.querySelectorAll('#wtWells tbody tr')].slice(0, 3); const a = rs[0].getBoundingClientRect(), z = rs[2].getBoundingClientRect();
              const h = document.getElementById('__hl'); setTimeout(() => window.__rec.hl(null), 0); const d = document.createElement('div'); d.id = '__rows'; d.style.cssText =
              `position:fixed;left:${a.left - 4}px;top:${a.top - 4}px;width:${a.width + 8}px;height:${z.bottom - a.top + 8}px;border:3px solid #e3a21a;border-radius:8px;z-index:2147483640;pointer-events:none;box-shadow:0 0 0 4px rgba(227,162,26,.18)`;
              document.documentElement.appendChild(d); })()""")
            await r.point("document.querySelectorAll('#wtWells tbody tr')[1].querySelectorAll('td')[5]", 0.5, 0.5, 900)
            await r.shot("wells_rows")
            await cue(5, 0.0)
            await E("document.getElementById('__rows') && document.getElementById('__rows').remove()")
            await r.hl("document.getElementById('wtBasis')", 4)
            await cue(6, 0.0)
            await r.unhl()
            await r.scroll_top(800)
            await r.click("window.__rec.find('a.ul', 'Site page')", 0.5, 0.5, 900)
            await r.wait("#heroDsl"); await r.wait_js("!!document.querySelector('#vSugg .vdraft')")
            await zz(0.5)
            await r.scroll_el("document.getElementById('verifyCard')", 380, 1300)
            await r.hl("window.__rec.find('#vSugg li', 'Water will-serve')", 4)
            await r.click("window.__rec.find('#vSugg li', 'Water will-serve').querySelector('.vdraft')", 0.5, 0.5, 900)
            await r.wait("#drawer:not([hidden]) #vb"); await zz(0.5)
            await r.hl("document.getElementById('vb')", 4)
            await r.point("document.getElementById('vb')", 0.4, 0.35, 900)
            await r.shot("letter")
            await cue(6, 9.5)
            await r.click("document.getElementById('vsave')", 0.5, 0.5, 900)
            await r.wait_js("document.getElementById('drawer').hidden && !!document.querySelector('#vList')")
            await zz(0.4)
            await cue(7, 0.0)
            await r.hl("window.__rec.find('#vSugg li', 'Sewer will-serve')", 4)
            await r.click("window.__rec.find('#vSugg li', 'Sewer will-serve').querySelector('.vdraft')", 0.5, 0.5, 900)
            await r.wait("#drawer:not([hidden]) #vb"); await zz(0.6)
            await r.hl("document.getElementById('vb')", 4)
            await zz(1.0)
            await r.click("document.getElementById('vsave')", 0.5, 0.5, 900)
            await r.wait_js("document.getElementById('drawer').hidden && document.querySelectorAll('#vList > li').length >= 2")
            await zz(0.4)
            await r.scroll_el("document.getElementById('verifyCard')", 380, 700)
            await r.hl("document.getElementById('vList')", 6)
            await r.shot("drafts")
        await r.scene("water", water)

        # ================================================================== 5 · what the score is
        async def score(cue):
            await r.unhl()
            await r.scroll_el("document.getElementById('dslCard')", 16, 1200)
            await cue(0, 0.0)
            await r.hl("document.querySelector('#dslCard table')", 4)
            await r.point("document.querySelector('#dslCard table thead')", 0.4, 0.5, 900)
            await r.shot("components")
            await cue(1, 0.0)
            await r.hl("window.__rec.row('#dslCard', 'financial')", 3)
            await r.point("window.__rec.row('#dslCard', 'financial').querySelectorAll('td')[2]", 0.5, 0.5, 800)
            await cue(1, 3.0)
            await r.hl("window.__rec.find('#dslCard p.small', 'Financial:')", 4)
            await cue(1, 7.5)
            await r.hl("window.__rec.find('#dslCard li', 'county minimum')", 4)
            await r.shot("financial")
            await cue(2, 0.0)
            await r.click("window.__rec.find('#dslCard details summary', 'How the range')", 0.2, 0.5, 900)
            await zz(0.3)
            await r.hl("window.__rec.find('#dslCard details', 'How the range')", 4)
            await r.shot("range")
            await cue(3, 0.0)
            await r.click("window.__rec.find('#dslCard details summary', 'Every input')", 0.15, 0.5, 900)
            await zz(0.4)
            await r.scroll_el("window.__rec.find('#dslCard details', 'Every input')", 60, 1000)
            await r.hl("window.__rec.find('#dslCard details summary', 'Every input')", 4)
            await cue(3, 4.0)
            await r.scroll_el("window.__rec.find('#dslCard details tbody tr', 'confirmed service')", 300, 1000)
            await r.hl("window.__rec.find('#dslCard details tbody tr', 'confirmed service')", 3)
            await r.hl2("window.__rec.find('#dslCard details tbody tr', 'active mineral lease')")
            await r.shot("unknowns")
            await cue(4, 0.0)
            await r.unhl()
            await r.scroll_top(1000)
            await r.hl("window.__rec.find('.hero .small.mute', 'Acre readiness')", 4)
            await r.point("window.__rec.find('.hero .small.mute', 'Acre readiness')", 0.5, 0.5, 900)
            await r.shot("readiness")
            await cue(5, 0.0)
            await r.hl("document.querySelector('#dslCard h2')", 6)
        await r.scene("score", score)

        # ================================================================== 6 · three tracts, three decisions
        async def compare(cue):
            await r.unhl()
            await r.click("document.getElementById('btnCompare')", 0.5, 0.5, 900)
            await r.wait("#dslCompare table"); await zz(0.8)
            await cue(0, 0.0)
            await r.hl("window.__rec.row('#dslCompare', 'Develop')", 3)
            await r.point("window.__rec.row('#dslCompare', 'Develop').querySelectorAll('td')[1]", 0.4, 0.5, 900)
            await r.shot("cmp_scores")
            await cue(1, 0.0)
            await r.hl("window.__rec.row('#dslCompare', 'Water').querySelectorAll('td')[0]", 3)
            await r.point("window.__rec.row('#dslCompare', 'Water').querySelectorAll('td')[0]", 0.4, 0.5, 900)
            await cue(1, 3.6)
            await r.hl("window.__rec.row('#dslCompare', 'Wastewater').querySelectorAll('td')[0]", 3)
            await cue(1, 6.6)
            await r.hl("window.__rec.row('#dslCompare', '1% floodplain').querySelectorAll('td')[0]", 3)
            await cue(1, 9.4)
            await r.hl("window.__rec.row('#dslCompare', 'Open questions').querySelectorAll('td')[0]", 3)
            await r.shot("cmp_anchor")
            await cue(2, 0.0)
            await r.hl("window.__rec.row('#dslCompare', 'Wastewater').querySelectorAll('td')[1]", 3)
            await r.point("window.__rec.row('#dslCompare', 'Wastewater').querySelectorAll('td')[1]", 0.4, 0.5, 900)
            await r.shot("cmp_comal")
            await cue(3, 0.0)
            await r.hl("window.__rec.row('#dslCompare', 'Gates').querySelectorAll('td')[2]", 3)
            await r.point("window.__rec.row('#dslCompare', 'Gates').querySelectorAll('td')[2]", 0.4, 0.5, 900)
            await cue(3, 4.0)
            await r.hl2("window.__rec.row('#dslCompare', '1% floodplain').querySelectorAll('td')[2]")
            await r.shot("cmp_excluded")
            await cue(4, 0.0)
            await E("window.__rec.hl2(null)")
            await r.hl("window.__rec.row('#dslCompare', 'Open questions')", 3)
        await r.scene("compare", compare)

        # ================================================================== 7 · from a record to a next step
        async def recreal(cue):
            await r.spa(f"#/records/tract/{A[0]}/{A[1]}", "#ovAbs", 2.4)
            await cue(0, 0.0)
            await r.hl("document.querySelector('#ovAbs > div:nth-child(2)')", 4)
            await r.point("window.__rec.find('#ovAbs .mlab', 'EXACT')", 0.5, 0.5, 900)
            await cue(0, 7.0)
            await r.hl("window.__rec.find('#ovAbs .small.mute', 'EXACT:')", 4)
            await r.shot("abs_exact")
            await cue(1, 0.0)
            await r.hl("document.getElementById('rcMap')", 4)
            await cue(2, 0.0)
            await r.hl("document.getElementById('ovCounts')", 4)
            await r.point("window.__rec.find('#ovCounts p', 'pipeline')", 0.4, 0.5, 900)
            await cue(2, 5.5)
            await r.hl("document.getElementById('ovDocs')", 4)
            await r.point("document.getElementById('ovDocs')", 0.4, 0.4, 900)
            await r.shot("no_clerk")
        await r.scene("recreal", recreal)

        async def recsample(cue):
            await r.unhl()
            await E(f"window.__rec.card({json.dumps(SAMPLE_CARD)}, 'sample')")
            await zz(0.8)
            await E(f"location.hash = '#/records/tract/{M[0]}/{M[1]}/documents'")
            await r.wait("#rcSampleOn"); await zz(0.3)
            await r.shot("sample_card")
            await cue(0, 9.0)
            await E("window.__rec.card(null)"); await zz(0.8)
            await r.click("document.getElementById('rcSampleOn')", 0.5, 0.5, 900)
            await r.wait("#rdTable table"); await zz(0.6)
            await r.hl("document.querySelector('.rec-sample')", 5)
            await r.shot("sample_on")
            await cue(1, 0.0)
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim().startsWith('Analysis'))", 0.5, 0.5, 900)
            await r.wait("#anFlags"); await zz(0.6)
            await r.scroll_el("document.getElementById('anFlags')", 80, 1100)
            await r.hl("window.__rec.find('#anFlags .rec-flag', 'Minerals reserved')", 4)
            await r.point("window.__rec.find('#anFlags .rec-flag', 'Minerals reserved')", 0.3, 0.3, 900)
            await r.shot("flag")
            await cue(2, 0.0)
            await r.scroll_top(700)
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim().startsWith('Documents'))", 0.5, 0.5, 800)
            await r.wait("#rdTable table"); await zz(0.3)
            await r.click("document.querySelector('a.rdOpen[href$=\"/S01\"]')", 0.5, 0.5, 900)
            await r.wait("#rdSum"); await zz(0.8)
            await r.hl("window.__rec.find('#rdSum .rec-fieldrow', 'Mineral reservation')", 3)
            await r.point("window.__rec.find('#rdSum .rec-fieldrow', 'Mineral reservation')", 0.85, 0.5, 900)
            await r.hl2("document.getElementById('rdPage')")
            await r.shot("deed")
            await cue(3, 0.0)
            await E("window.__rec.hl2(null)")
            await r.click("window.__rec.find('#view a.ul', 'Documents')", 0.5, 0.5, 900)
            await r.wait("#rdTable table"); await zz(0.5)
            await r.hl("document.querySelector('#rdTable tr[data-id=S13]')", 3)
            await r.point("document.querySelector('#rdTable tr[data-id=S13] td:nth-child(3)')", 0.4, 0.5, 900)
            await r.shot("easement_row")
            await cue(4, 0.0)
            await r.click("document.querySelector('a.rdOpen[href$=\"/S08\"]')", 0.5, 0.5, 900)
            await r.wait("#rdLook"); await zz(0.8)
            await r.hl("document.getElementById('rdLook')", 5)
            await r.point("document.querySelector('#rdLook .rec-look')", 0.5, 0.5, 900)
            await r.shot("needs_look")
            await cue(5, 0.0)
            await r.click("window.__rec.find('#view a.ul', 'Documents')", 0.5, 0.5, 900)
            await r.wait("#rdTable table"); await zz(0.5)
            for iid in ("S01", "S08", "S13"):
                await r.click(f"document.querySelector('.rdSel[value={iid}]')", 0.5, 0.5, 600)
                await zz(0.25)
            await r.hl("document.getElementById('rdSelN')", 5)
            await zz(1.2)
            await r.click("document.getElementById('rdBuild')", 0.5, 0.5, 800)
            await r.wait("#drawer:not([hidden]) table"); await zz(0.6)
            await r.hl("document.getElementById('drawer')", 4)
            await r.shot("copy_request")
            await cue(5, DUR[("recsample", 5)])                     # the draft stays up until its line has ended
            await r.click("document.getElementById('drawerClose')", 0.5, 0.5, 800)
            await zz(0.3)
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim().startsWith('Runsheet'))", 0.5, 0.5, 900)
            await r.wait("#rsCard .rec-note"); await zz(0.5)
            await cue(6, 0.0)                                       # the runsheet line plays over the runsheet
            await r.click("document.querySelector('.rec-note[data-id=S01]')", 0.5, 0.5, 900)
            await r.type(RS_NOTE, 2.4)
            await r.click("document.querySelector('#rsCard b')", 0.5, 0.5, 600)        # blur: the note saves
            await zz(0.6)
            async with page.expect_download(timeout=120000) as dl:
                await r.click("document.getElementById('rsXlsx')", 0.5, 0.5, 900)
            d = await dl.value
            fn = os.path.join(OUT, "downloads", d.suggested_filename or "runsheet.xlsx"); await d.save_as(fn)
            await zz(0.8)
            vw = xlsx_viewer(fn, os.path.basename(fn))
            await r.goto("file://" + vw + "?fade=1", "#wrap", 0.6)
            await cue(7, 0.0)
            await r.hl("document.querySelector('#wrap tbody tr:nth-child(2)')", 2)
            await r.point("document.querySelector('#wrap tbody tr:nth-child(2) td')", 0.3, 0.5, 900)
            await cue(7, 4.2)
            await r.hl("document.querySelector('#wrap tbody tr:nth-child(8)')", 2)
            await r.hl2("document.querySelector('#wrap tbody tr:nth-child(8) td:last-child')")
            await r.shot("xlsx")
        await r.scene("recsample", recsample)

        # ================================================================== 8 · hand it to the acquisition team
        async def handoff(cue):
            await r.goto(B + "/#/search/" + urllib.parse.quote(Q), ".funnel", 1.0)
            await cue(0, 0.0)
            await r.scroll_el("document.querySelector('#view h2')", 90, 1000)
            for apn in (A[1], C[1]):
                await r.click(f"document.querySelector('.rsel[data-a=\"{apn}\"]')", 0.5, 0.5, 700)
                await zz(0.3)
            await r.hl("document.getElementById('selBar')", 4)
            await r.click("document.getElementById('selAdd')", 0.5, 0.5, 800)
            await r.wait("#drawer:not([hidden]) #npName"); await zz(0.4)
            await r.click("document.getElementById('npName')", 0.3, 0.5, 700)
            await r.type(PROJECT, 1.6)
            await r.click("document.getElementById('npGo')", 0.5, 0.5, 700)
            await r.wait_js("document.getElementById('drawer').hidden"); await zz(0.8)
            await r.shot("project_made")
            await cue(1, 0.0)
            await r.unhl()
            await r.scroll_top(700)
            await r.click("document.getElementById('saveSearch')", 0.5, 0.5, 900)
            await r.wait("#drawer:not([hidden]) #ssName")
            await r.wait_js("[...document.querySelectorAll('#ssProj option')].length > 1"); await zz(0.3)
            await r.click("document.getElementById('ssName')", 0.5, 0.5, 700)
            await page.keyboard.press("Control+A"); await r.type(SEARCH_NAME, 1.2)
            await E(f"(() => {{ const s = document.getElementById('ssProj'); const o = [...s.options].find(o => o.textContent === {json.dumps(PROJECT)}); if (o) s.value = o.value; }})()")
            await r.point("document.getElementById('ssProj')", 0.5, 0.5, 800)
            await r.hl("document.getElementById('ssMon').parentElement", 4)
            await r.point("document.getElementById('ssMon')", 0.5, 0.5, 800)
            await r.shot("save_search")
            await cue(1, 9.0)
            await r.click("document.getElementById('ssGo')", 0.5, 0.5, 800)
            await r.wait_js("document.getElementById('drawer').hidden"); await zz(0.5)
            await r.unhl()
            await cue(2, 0.0)
            await r.scroll_el("document.querySelector('#view h2')", 90, 900)
            await r.click(f"document.querySelector('tr.click[data-a=\"{A[1]}\"] td:nth-child(4)')", 0.5, 0.5, 900)
            await r.wait("#noteCard"); await r.jump_top(); await zz(0.6)
            await r.click("document.querySelector('#noteCard summary')", 0.2, 0.5, 900)
            await zz(0.3)
            await r.click("document.getElementById('sNote')", 0.3, 0.4, 700)
            await r.type(NOTE, 3.0)
            await r.click("document.getElementById('sNoteGo')", 0.5, 0.5, 700)
            await r.wait_js("!!window.__rec.find('#sNoteList p', 'Screening decision')"); await zz(0.3)
            await r.hl("document.getElementById('noteCard')", 4)
            await r.shot("note")
            await cue(3, 0.0)
            await r.unhl()
            await r.wait("#taskForm")
            await r.scroll_el("window.__rec.find('#acqCard h3', 'Deadlines')", 14, 1300)
            await r.click("document.getElementById('tkTitle')", 0.3, 0.5, 800)
            await r.type(TASK, 2.2)
            await E(f"document.getElementById('tkDue').value = {json.dumps(TASK_DUE)}")
            await r.point("document.getElementById('tkDue')", 0.5, 0.5, 600)
            await r.click("document.querySelector('#taskForm button[type=submit]')", 0.5, 0.5, 700)
            await r.wait_js(f"!!window.__rec.find('#acqCard li, #acqCard tr, #acqCard p', {json.dumps(TASK[:30])})"); await zz(0.4)
            await r.hl(f"window.__rec.find('#acqCard li, #acqCard tr', {json.dumps(TASK[:30])})", 4)
            await r.shot("task")
            await cue(4, 0.0)
            await r.unhl()
            await r.scroll_top(900)
            await r.click("document.getElementById('btnReport')", 0.5, 0.5, 900)
            await r.wait_js("location.pathname.startsWith('/r/') && document.readyState !== 'loading'", 120)
            await r.wait("h1"); await zz(1.2)
            await r.restore_cursor()
            await E("window.__rec.scrollTo(0, 1)")
            await r.hl("[...document.querySelectorAll('h2, h3')].find(h => /Develop and sell lots/.test(h.textContent)) || document.body.firstElementChild", 6)
            await r.shot("memo_html")
            await cue(4, 5.0)
            await r.scroll_el("[...document.querySelectorAll('h2, h3')].find(h => /Next steps/.test(h.textContent))", 80, 1300)
            await r.hl("[...document.querySelectorAll('h2, h3')].find(h => /Next steps/.test(h.textContent)).nextElementSibling", 6)
            await r.shot("memo_next")
            await cue(5, 0.0)
            pid = await E(f"fetch('/api/projects').then(r => r.json()).then(j => (j.projects.find(p => p.name === {json.dumps(PROJECT)}) || {{}}).id)")
            await r.goto(f"{B}/#/project/{pid}", ".board", 1.0)
            await r.hl("document.querySelector('.board')", 4)
            await cue(5, 2.0)
            await r.scroll_el("window.__rec.find('#view .card h2', 'Saved searches').parentElement", 90, 1000)
            await r.hl("window.__rec.find('#view .card h2', 'Saved searches').parentElement", 4)
            await r.hl2("window.__rec.find('#view .card h2', 'Deadlines').parentElement")
            await r.shot("project")
            await cue(6, 0.0)
            await r.unhl()
            await r.spa("#/reports", "#rpBody tr", 0.6)
            await r.hl("document.querySelector('#rpBody tr')", 3)
            await E("document.querySelectorAll('#rpBody a.chip[href$=\".pdf\"]').forEach(a => { a.removeAttribute('target'); a.setAttribute('download', ''); })")
            async with page.expect_download(timeout=120000) as dl:
                await r.click("document.querySelector('#rpBody tr a.chip[href$=\".pdf\"]')", 0.5, 0.5, 900)
            d = await dl.value
            fn = os.path.join(OUT, "downloads", d.suggested_filename or "memo.pdf"); await d.save_as(fn)
            await zz(1.0)
            vw = pdf_viewer(fn, os.path.basename(fn), pages=(0, 1))
            await r.goto("file://" + vw + "?fade=1", "#wrap", 0.6)
            await r.shot("pdf_p1")
            await cue(6, 7.0)
            await E("(async () => { const w = document.getElementById('wrap'); await window.__rec.scrollTo(560, 1600, w); })()")
            await zz(1.8)
            await r.shot("pdf_next")
        await r.scene("handoff", handoff)

        async def close(cue):
            await r.unhl()
            await E(f"window.__rec.card({json.dumps(END)})")
            await zz(1.0)
            await r.shot("end")
            await cue(2, 0.0)
        await r.scene("close", close)
        if not ONLY or "preview" in ONLY:                           # between scenes, so the cut never shows it: the end card becomes the title
            await E(f"(() => {{ const c = document.getElementById('__card'); c.style.transition = 'none'; window.__rec.card({json.dumps(TITLE)}); }})()")
            await zz(0.5)

        # ================================================================== the preview, recorded now and placed first
        async def preview(cue):
            await E("window.__rec.keepCard(); try { sessionStorage.removeItem('__fade'); } catch (e) {}")
            await page.goto(B + "/#/compare"); await r.wait("#dslCompare table"); await E("window.__rec.fade(false)"); await zz(0.8)
            await E(f"window.__rec.card({json.dumps(TITLE)})")
            await zz(0.4)
            await r.shot("pv_title")
            await cue(1, 0.0)
            await E("window.__rec.card(null)"); await zz(0.6)
            await r.hl("window.__rec.row('#dslCompare', 'Gates')", 3)
            await r.point("window.__rec.row('#dslCompare', 'Gates').querySelectorAll('td')[2]", 0.4, 0.5, 900)
            await cue(1, 3.5)
            await r.hl("window.__rec.row('#dslCompare', 'Wastewater').querySelectorAll('td')[1]", 3)
            await r.shot("pv_compare")
            await zz(1.2)
            await r.spa(f"#/site/{A[0]}/{A[1]}?{STRAT_QS}", "#dslCard", 0.6, top=False)
            await r.jump_top()
            await r.scroll_el("window.__rec.find('#dslCard li', 'service-area overlap')", 360, 700)
            await cue(2, 0.0)
            await r.hl("window.__rec.find('#dslCard li', 'service-area overlap')", 4)
            await r.point("window.__rec.find('#dslCard li', 'service-area overlap')", 0.5, 0.5, 900)
            await r.shot("pv_finding")
            await cue(2, 7.2)                                       # the finding stays up until its line has nearly ended
            await r.spa("#/tasks", "#view tbody tr", 0.6)                 # the list itself, so the line never runs ahead of it
            await cue(3, 0.0)
            await r.hl(f"window.__rec.find('#view tbody tr', {json.dumps(TASK[:30])})", 3)
            await r.point(f"window.__rec.find('#view tbody tr', {json.dumps(TASK[:30])})", 0.4, 0.5, 900)
            await r.shot("pv_task")
            await cue(3, 3.4)
            await r.unhl()
            await E(f"window.__rec.card({json.dumps(TITLE)})")          # end on the title, where the film's first scene begins
            await zz(1.4)
        await r.scene("preview", preview)

        # ================================================================== the optional deep dive, its own file
        async def deep(cue):
            await E("window.__rec.keepCard(); try { sessionStorage.removeItem('__fade'); } catch (e) {} REC.sample = {}; store.set('rec.sample', {})")   # the real section: the sample is off
            await page.goto(f"{B}/#/records/tract/{M[0]}/{M[1]}"); await r.wait("#ovAbs"); await E("window.__rec.fade(false)"); await zz(2.4)
            await E("document.getElementById('__card').style.transition = 'opacity ' + (0.9 * window.__SLOW) + 's ease'; window.__rec.card(null)")
            await zz(0.8)
            await cue(0, 0.0)
            await r.hl("document.getElementById('rcMap')", 4)
            await r.point("document.getElementById('rcMap')", 0.5, 0.45, 900)
            await cue(1, 0.0)
            await r.hl("document.getElementById('ovCounts')", 4)
            await r.point("document.getElementById('ovCounts')", 0.4, 0.4, 900)
            await r.shot("deep_overview")
            await cue(2, 0.0)
            await r.unhl()
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim().startsWith('Pay zones'))", 0.5, 0.5, 900)
            await r.wait("#pzHeat"); await zz(0.8)
            await r.scroll_el("document.getElementById('pzHeat')", 80, 1000)
            await r.hl("document.querySelector('#pzHeat table')", 4)
            await r.shot("deep_heat")
            await cue(3, 0.0)
            await r.hl("window.__rec.row('#pzHeat', 'Spraberry')", 3)
            await cue(3, 5.5)
            await r.hl("window.__rec.row('#pzHeat', 'Strawn')", 3)
            await cue(4, 0.0)
            await r.scroll_el("document.getElementById('pzWells')", 60, 1200)
            await r.hl("document.getElementById('pzWells')", 4)
            await r.shot("deep_wells")
            await cue(5, 0.0)
            await r.hl("document.querySelector('#pzBy p.small')", 4)
        await r.scene("deep", deep)

        await zz(0.6)
        if not DRY:
            await cdp.send("Page.stopScreencast")
        await asyncio.sleep(1.0)
        json.dump({"slow": SLOW, "t0": r.t0, "t_end": time.time(), "frames": r.frames, "size": [int(W_CSS * DPR + 0.5), int(H_CSS * DPR)]},
                  open(os.path.join(OUT, "frames.json"), "w"))
        json.dump({"lines": r.timeline, "scenes": r.scenes}, open(os.path.join(OUT, "timeline.json"), "w"), indent=1)
        print("frames", len(r.frames), "duration", round((time.time() - r.t0) / SLOW, 1), "s", flush=True)
        await br.close()


asyncio.run(main())
