"""Record the Martin County document demonstration: one section, from the map to the original pages.

    python3 record.py <outdir> [--dry]

Drives the running portal (ACRE_PORTAL, default http://127.0.0.1:8399) in headless Chromium at 1707x860 CSS px x 1.5
(2560x1290 device px; the assembler adds a 150 px caption band for a 2560x1440 frame) with the privacy mode on, so the
names of individuals are blurred wherever the desk prints them and on the scans' lines that carry them. Every action
is a real interaction with the portal; the instruments are looked up in the property's research register at the
start, by the index entries that name them, so the film follows the archive as it stands when it is recorded.
Writes <outdir>/frames/*.jpg + frames.json, <outdir>/timeline.json, <outdir>/downloads/ (the research package and
what is opened from it). --dry takes a screenshot at every cue instead; ACRE_FROM / ACRE_ONLY as in the demo film.
"""
import asyncio, html, json, os, re, subprocess, sys, time, zipfile
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.environ.get("ACRE_VIDEO_AUDIO", os.path.join(HERE, "audio"))
OUT = os.path.abspath(sys.argv[1]); DRY = "--dry" in sys.argv
FROM = os.environ.get("ACRE_FROM")
ONLY = set(filter(None, (os.environ.get("ACRE_ONLY") or "").split(",")))
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8399")
SLOW = float(os.environ.get("ACRE_SLOW", "2.0"))
W_CSS, H_CSS, DPR = 1707, 860, 1.5
CHROME_PAD = int(os.environ.get("ACRE_CHROME_PAD", "87"))
LEAD, GAP, TAIL = 0.6, 0.45, 0.6
LEAD_SEC = 3.8
C, APN, DID = "Martin", "00600-00070-00100-000000", "sec70-blk-b"
DUR = {(d["scene"], d["i"]): d["dur"] for d in json.load(open(os.path.join(AUDIO, "durations.json")))}
NARR = json.load(open(os.path.join(HERE, "narration.json")))
SCN = {s["id"]: s for s in NARR["scenes"]}
NCH = NARR.get("chapters", 8)

sys.path.insert(0, os.path.dirname(HERE))
import rec                                                              # noqa: E402
from rec import INIT, zz, Rec                                           # noqa: E402
rec.configure(OUT=OUT, DRY=DRY, FROM=FROM, ONLY=ONLY, B=B, SLOW=SLOW, W_CSS=W_CSS, H_CSS=H_CSS, DPR=DPR, DUR=DUR, SCN=SCN, NCH=NCH,
              LEAD=LEAD, GAP=GAP, TAIL=TAIL, LEAD_SEC=LEAD_SEC)

FINE = ("Recorded live in the Acre AI portal on 16 October 2026 from the Martin County Clerk's delivered archive. Portal responses play at "
        "twice their real speed. Names of individuals are blurred. A research register of recorded instruments, not a title opinion.")
TITLE = f"""<div class="k">ACRE <span>AI</span> · MARTIN COUNTY, TEXAS</div><div class="rule" style="margin-top:26px"></div>
<h1>One section, from the map to the original pages</h1>
<div class="flow"><span>Find the land</span><span>Gather every recorded instrument</span><span>Open the pages</span><span>Check what they say</span><span>Connect the wells</span><span>Hand it off</span></div>
<div class="fine">{FINE}</div>"""
END = """<div class="k">ACRE <span>AI</span> · MARTIN COUNTY, TEXAS</div><div class="rule" style="margin-top:22px"></div>
<h1 style="font-size:40px;margin:14px 0 18px">Section 70, Block B, Bauer &amp; Cockrell Survey · Abstract 346</h1>
<div class="cols">
 <div class="col"><b>Obtained and checked</b><ul><li>Every index entry naming the section, 1883 to August 2026, each instrument at its stage.</li>
  <li>Four instruments compared with their scans: the 1948 mineral deed, the 1948 lease and its 1958 release, a 1966 lease to Pan American; and two lines of the 1948 index.</li></ul></div>
 <div class="col u"><b>Still open</b><ul><li>Volumes not read yet, pages not found, citations not resolved: listed one by one.</li>
  <li>Unindexed or undelivered records cannot be ruled out.</li></ul></div>
 <div class="col n"><b>Not claimed</b><ul><li>Who owns the minerals or the land today.</li><li>Whether any lease is in force; any production, value or price.</li></ul></div>
</div>"""


def scan_viewer(png_paths, blur_boxes, name):
    """A plain page that shows a downloaded instrument's pages (rendered from the PDF in the package), with the lines that
    carry an individual's name blurred, as the portal does in the privacy mode."""
    os.makedirs(os.path.join(OUT, "viewer"), exist_ok=True)
    pages = "".join(f'<div class="pg"><img src="{html.escape(p)}">' + "".join(
        f'<div class="bl" style="left:{x:.2f}%;top:{y:.2f}%;width:{w:.2f}%;height:{h:.2f}%"></div>' for x, y, w, h in blur_boxes[i]) + "</div>"
        for i, p in enumerate(png_paths))
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(name)}</title><style>
body{{margin:0;background:#2a2f33;font-family:"IBM Plex Sans",system-ui,sans-serif}}#bar{{position:fixed;top:0;left:0;right:0;height:44px;background:#1b1f22;color:#e8eef0;display:flex;align-items:center;padding:0 18px;font-size:15px;z-index:5}}
#wrap{{position:absolute;top:44px;bottom:0;left:0;right:0;overflow:auto}}.pg{{position:relative;width:820px;margin:18px auto;box-shadow:0 4px 16px rgba(0,0,0,.5)}}.pg img{{width:100%;display:block}}
.bl{{position:absolute;backdrop-filter:blur(12px);background:#dcd9cf}}</style></head><body><div id="bar">{html.escape(name)}</div><div id="wrap">{pages}</div></body></html>"""
    fn = os.path.join(OUT, "viewer", re.sub(r"[^A-Za-z0-9]+", "_", name) + ".html")
    open(fn, "w").write(doc)
    return fn


async def main():
    os.makedirs(OUT, exist_ok=True); os.makedirs(os.path.join(OUT, "downloads"), exist_ok=True)
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium-1194/chrome-linux/chrome"),
                                      args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars", "--no-proxy-server",
                                            f"--force-device-scale-factor={DPR}", f"--window-size={W_CSS},{H_CSS + CHROME_PAD}", "--allow-file-access-from-files"])
        ctx = await br.new_context(no_viewport=True, color_scheme="dark", accept_downloads=True)
        await ctx.add_init_script(f"window.__SLOW = {SLOW};" + INIT)
        # the film is about one Martin County section: the portal's statewide counters (the header's parcel count, the
        # land records page's coverage tiles) are hidden in the recording; nothing else on the screen is changed
        await ctx.add_init_script("document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); "
                                  "s.textContent = '#indexLine, #rcStats { display: none !important }'; document.head.appendChild(s); });")
        page = await ctx.new_page()
        page.on("pageerror", lambda e: print("pageerror:", str(e)[:200], flush=True))
        r = Rec(page, None)
        print("viewport", await page.evaluate("[innerWidth, innerHeight, devicePixelRatio]"), flush=True)

        # ------------------------------------------------------------ sign in, privacy on, find the instruments, warm the pages
        await page.goto(B + "/"); await page.wait_for_selector("input[type=password]")
        await page.fill("#email", os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com")); await page.fill("#pw", os.environ["ACRE_DEMO_PASSWORD"])
        await page.click("#loginForm button"); await page.wait_for_selector("#shell:not([hidden])"); await page.wait_for_timeout(1500)
        await page.evaluate("localStorage.setItem('acre.privacy', 'persons'); localStorage.setItem('acre.rec.last', JSON.stringify({tab: 'abstract', county: 'Martin'}))")
        await page.reload(); await page.wait_for_selector("#shell:not([hidden])"); await page.wait_for_timeout(1000)
        reg = await page.evaluate(f"fetch('/api/records/dossier/{C}/{DID}').then(r => r.json())")

        def row(book, vol, pg):
            return next((x for x in reg["rows"] if x["volume"] == str(vol) and x["page"] == str(pg) and (x["book"] == book or (x["located"].get("series") == book))), None)
        deed = row("DR", 55, 247); lease = row("DR", 42, 162)            # the index books file the 1966 leases as book 42 of the lease records
        L48, R58 = row("DR", 15, 154)["located"]["doc_id"], row("DR", 30, 23)["located"]["doc_id"]   # the 1948 lease of the SW/4 and its 1958 release
        DEED, LEASE = deed["located"]["doc_id"], lease["located"]["doc_id"]
        if not LEASE:                                                    # its volume not read yet: a dry run stands the deed in for it
            assert DRY, "the 1966 lease (OGL 42 p.162) is not located in the archive yet"
            LEASE = DEED; VIEW_BOXES["pdf_key"] = "-55-247"
        IDX = deed["index_pages"][0]["page_id"]
        fnd = {f["title"][:20]: f for f in reg["findings"]}
        fnd_of = lambda head: next((f for f in reg["findings"] if f["title"].startswith(head)), None)
        print("deed", DEED, "lease", LEASE, "index page", IDX, flush=True)
        # the lines of the lease's pages that carry an individual's name, as the portal blurs them in the privacy mode,
        # for the view of the PDF opened from the package
        VIEW_BOXES["lease"] = await page.evaluate(f"""fetch('/api/archive/{C}/doc/{LEASE}').then(r => r.json()).then(d => {{
          const toks = personTokens([...(d.index || []).flatMap(e => [...(e.grantors || []), ...(e.grantees || [])]), ...(d.page_parties || [])]);
          return (d.page_info || []).map(pg => pg.rotated ? [[0, 0, 100, 100]] : (pg.lines || []).filter((l, i) => pvLine(pg.lines, i, toks)).concat((d.privacy_boxes || {{}})[pg.page_id] || []).map(l =>
            [(l[0] - 6) / pg.ocr_w * 100, (l[1] - 6) / pg.ocr_h * 100, (l[2] + 12) / pg.ocr_w * 100, (l[3] + 12) / pg.ocr_h * 100])); }})""")

        async def warm_hash(h, sel, ms=1200):
            await page.evaluate(f"location.hash = {json.dumps(h)}"); await page.wait_for_selector(sel, timeout=300000); await page.wait_for_timeout(ms)
        if os.environ.get("ACRE_WARM", "1") == "1":
            await warm_hash(f"#/records/tract/{C}/{APN}", "#ovAbs", 4000)
            await warm_hash(f"#/records/tract/{C}/{APN}/research", "#rsRows tr", 2000)
            await warm_hash(f"#/records/archive/{C}/page/{IDX.replace('#', '%23')}", ".rec-page img", 3000)
            for d in (DEED, LEASE):
                await warm_hash(f"#/records/archive/{C}/doc/{d}", "#arImg img", 3000)
                await page.evaluate(f"fetch('/api/archive/{C}/doc/{d}').then(r => r.json()).then(j => Promise.all(j.pages.map(p => fetch('/api/archive/{C}/page/' + encodeURIComponent(p) + '.png'))))")
            await warm_hash(f"#/records/tract/{C}/{APN}/zones", "#view .card", 6000)
            print("package", await page.evaluate(f"fetch('/api/records/dossier/{C}/{DID}/package.zip').then(r => r.arrayBuffer()).then(b => b.byteLength)"), flush=True)
            for d in (L48, R58):
                await warm_hash(f"#/records/archive/{C}/doc/{d}", "#arImg img", 2000)
        await page.evaluate("location.hash = '#/records'"); await page.wait_for_selector("#rcForm"); await page.wait_for_timeout(800)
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

        def check_item(what):                                             # a row of the "Checked against the scan" card
            return f"[...document.querySelectorAll('.rs-checked .rsItem')].find(e => e.querySelector('.lab') && e.querySelector('.lab').textContent.trim() === {json.dumps(what)})"

        # ================================================================== open: the lease page itself
        async def open_(cue):
            f = fnd_of("1966: the N/2 and SW/4")
            h = f"#/records/archive/{C}/doc/{LEASE}" + (f"/hl/{f['page_id'].replace('#', '%23')}/{','.join(map(str, f['lines']))}" if f else "")
            await E(f"location.hash = {json.dumps(h)}"); await r.wait("#arImg img"); await zz(1.6)
            await E("window.__rec.card(null)"); await zz(0.8)
            await cue(0, 0.0)
            await r.hl("document.querySelector('#arImg .rec-page')", 2)
            await r.shot("open_page")
            await cue(1, 0.0)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 1000)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("open_land")
            await cue(1, 5.5)
            await r.click(check_item("Royalty on oil"), 0.3, 0.5, 900); await zz(0.6)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("open_royalty")
            await cue(2, 0.0)
            await r.unhl()
        await r.scene("open", open_)

        # ================================================================== 1 the property
        async def property_(cue):
            await r.spa("#/records/abstract", "#rcForm", 0.4)
            await cue(0, 0.0)
            await r.click("document.getElementById('rcCounty')", 0.5, 0.5, 800)
            await E("document.getElementById('rcCounty').value = ''"); await r.type("Martin", 0.8)
            await r.click("document.getElementById('rcAbs')", 0.5, 0.5, 700); await r.type("346", 0.6)
            await r.click("document.getElementById('rcSur')", 0.5, 0.5, 600); await r.type("Bauer & Cockrell", 1.2)
            await r.click("document.getElementById('rcBlk')", 0.5, 0.5, 500); await r.type("B", 0.3)
            await r.click("document.getElementById('rcSec')", 0.5, 0.5, 500); await r.type("70", 0.4)
            await r.click("document.querySelector('#rcForm button[type=submit]')", 0.5, 0.5, 700)
            await r.wait("#rcParcels tr.click", 120); await zz(1.6)
            await r.hl("document.getElementById('rcAbsCard')", 4)
            await r.shot("search_result")
            await zz(1.2)
            await r.hl(f"document.querySelector('#rcParcels tr[data-a=\"{APN}\"]')", 3)
            await zz(0.8)
            await r.click(f"document.querySelector('#rcParcels tr[data-a=\"{APN}\"]')", 0.3, 0.5, 900)
            await r.wait("#ovAbs"); await zz(1.4)
            await cue(1, 0.0)
            await r.hl("document.getElementById('ovAbs')", 4)
            await r.shot("tract_abs")
            await cue(2, 0.0)
            await r.unhl()
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim() === 'Research package')", 0.5, 0.5, 900)
            await r.wait("#rsRows tr", 300); await zz(0.8)
            await r.hl("document.querySelector('#rcBody .card table')", 4)
            await r.shot("accounts")
            await cue(3, 0.0)
            await r.hl("document.querySelector('#rcBody .card p.small.mute')", 4)
            await cue(4, 0.0)
            await r.unhl()
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim() === 'Overview')", 0.5, 0.5, 900)
            await r.wait("#ovAbs"); await zz(1.6)
            await r.hl("document.getElementById('rcMap') || document.querySelector('.maplibregl-map')", 4)
            await r.shot("map")
            await cue(4, 3.0)
            await r.hl("document.getElementById('ovCounts')", 4)
        await r.scene("property", property_)

        # ================================================================== 2 what has been obtained
        async def package_(cue):
            await r.unhl()
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim() === 'Research package')", 0.5, 0.5, 900)
            await r.wait("#rsRows tr", 300); await zz(0.6)
            await cue(0, 0.0)
            await r.hl("document.querySelector('#rcBody .card p.small')", 4)
            await r.hl2("[...document.querySelectorAll('#rcBody .card')].find(c => /Collections searched/.test(c.textContent))")
            await r.shot("scope")
            await cue(1, 0.0)
            await E("window.__rec.hl2(null)")
            await r.scroll_el("document.querySelector('.rs-pipe')", 140, 1000)
            await r.hl("document.querySelector('.rs-pipe').parentElement.querySelector('.up')", 4)
            await cue(2, 0.0)
            await r.hl("document.querySelector('.rs-pipe')", 6)
            await r.shot("pipeline")
            await cue(3, 0.0)
            await r.hl("document.querySelector('.rsLane').parentElement", 4)
            await r.hl2("document.querySelector('.rsPart').parentElement")
            await cue(4, 0.0)
            await E("window.__rec.hl2(null)")
            await r.scroll_el("[...document.querySelectorAll('#rcBody .card .up')].find(e => /^Gaps/.test(e.textContent))", 200, 1200)
            await r.hl("[...document.querySelectorAll('#rcBody .card .up')].find(e => /^Gaps/.test(e.textContent)).parentElement", 4)
            await r.shot("gaps")
            await cue(5, 0.0)
            await r.hl("document.querySelector('.rsGap[data-k=\"search limit\"]')", 4)
            await r.shot("limits")
            await cue(6, 0.0)
            await r.hl("document.querySelector('.rsGap[data-k=\"search limit\"] div')", 3)
        await r.scene("package", package_)

        # ================================================================== 3 from the index to the deed
        async def index_(cue):
            await r.unhl()
            await r.scroll_el("document.getElementById('rsRows')", 160, 900)
            link = f"document.querySelector('#rsRows a.rsIdx[href*=\"{IDX.replace('#', '%23')}/line/\"]')"
            await r.hl(f"{link}.closest('tr')", 3)
            await zz(0.8)
            await r.click(link, 0.5, 0.5, 900)
            await r.wait(".rec-page img"); await zz(1.2)
            await E("""(() => { const p = document.querySelector('.rec-page'); const d = document.createElement('div'); d.id = '__row';
              d.style.cssText = 'position:absolute;left:12.6%;top:21.2%;width:80.6%;height:2.5%;pointer-events:none'; p.appendChild(d); })()""")
            await cue(0, 0.0)
            await r.shot("index_page")
            await cue(1, 0.0)
            await r.scroll_el("document.getElementById('__row')", 330, 1000)
            await r.hl("document.getElementById('__row')", 4)
            await r.shot("index_row")
            await cue(2, 0.0)
            await r.scroll_el("document.getElementById('ixL7')", 300, 1000)
            await r.hl("document.getElementById('ixL7')", 3)
            await r.hl2("document.getElementById('ixL7').nextElementSibling")
            await r.shot("index_checks")
            await cue(2, 4.5)
            await E("window.__rec.hl2(null)")
            await r.hl("document.getElementById('ixL8')", 3)
            await r.hl2("document.getElementById('ixL8').nextElementSibling")
            await cue(3, 0.0)
            await r.hl("document.getElementById('ixL8').nextElementSibling", 3)
            await E("window.__rec.hl2(null)")
            await r.shot("index_corrected")
        await r.scene("index", index_)

        async def deed_(cue):
            f = fnd_of("1948: a fractional mineral")
            h = f"#/records/archive/{C}/doc/{DEED}" + (f"/hl/{f['page_id'].replace('#', '%23')}/{','.join(map(str, f['lines']))}" if f else "")
            await r.spa(h, "#arImg img", 1.0, top=True)
            await cue(0, 0.0)
            await r.hl("document.querySelector('.rs-checked')", 4)
            await r.shot("deed")
            await cue(1, 0.0)
            await r.click(check_item("Interest conveyed"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("deed_fraction")
            await cue(2, 0.0)
            await r.click(check_item("Land"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await cue(3, 0.0)
            await r.scroll_el("document.getElementById('arTx')", 160, 1000)
            await r.hl("document.getElementById('arTx')", 4)
            await r.shot("deed_tx")
            await cue(3, 3.8)
            TXL = "[...document.querySelectorAll('#arTx .rs-line')].find(e => /Section Seventy/.test(e.textContent))"
            await r.click(TXL, 0.3, 0.5, 900); await zz(0.6)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 1000)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("deed_tx_found")
            await cue(4, 0.0)
            await r.click(check_item("Acreage as stated"), 0.3, 0.5, 800); await zz(0.5)
            await r.hl("document.querySelector('.rs-checked')", 4)
            await cue(5, 0.0)
            await r.click(check_item("Filed"), 0.3, 0.5, 800); await zz(0.6)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("deed_filed")
            await cue(5, 4.0)
            await r.click(check_item("Existing lease"), 0.3, 0.5, 800); await zz(0.6)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
        await r.scene("deed", deed_)

        # ================================================================== 4 the minerals, divided
        async def minerals_(cue):
            await r.spa(f"#/records/tract/{C}/{APN}/research", "#rsRows tr", 0.8)
            await r.scroll_el("document.querySelector('.rsLane')", 120, 900)
            await r.click("[...document.querySelectorAll('.rsLane')].find(a => a.dataset.v === 'Minerals and royalty')", 0.5, 0.5, 900); await zz(0.6)
            await cue(0, 0.0)
            await r.scroll_el("document.getElementById('rsRows')", 160, 1000)
            await r.hl("document.getElementById('rsRows')", 4)
            await r.shot("minerals")
            await cue(1, 0.0)
            await r.hl("[...document.querySelectorAll('#rsRows tr')].find(t => /Read|Checked/.test(t.textContent) && /55 p\\.247/.test(t.textContent))", 3)
            await cue(2, 0.0)
            await r.hl("[...document.querySelectorAll('#rsRows tr')].find(t => /55 p\\.247/.test(t.textContent)).querySelectorAll('td')[4]", 3)
        await r.scene("minerals", minerals_)

        # ================================================================== 5 a lease and its release
        async def release_(cue):
            await r.spa(f"#/records/tract/{C}/{APN}/research", "#rsRows tr", 0.8)
            await r.scroll_el("document.querySelector('.rsLane')", 120, 900)
            await r.click("[...document.querySelectorAll('.rsLane')].find(a => a.dataset.v === 'Oil and gas leases')", 0.5, 0.5, 900); await zz(0.5)
            R48 = "[...document.querySelectorAll('#rsRows tr')].find(t => /15 p\\.154/.test(t.textContent))"
            await r.scroll_el(R48, 260, 900)
            await r.hl(R48, 3)
            await cue(0, 0.0)
            await r.shot("rel_row")
            await r.click(f"{R48}.querySelector('a[href*=\"/doc/\"]')", 0.5, 0.5, 900)
            await r.wait("#arImg img"); await zz(1.0)
            await r.click(check_item("Land"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("rel_lease_land")
            await cue(1, 0.0)
            await r.click(check_item("Primary term"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await cue(1, 4.5)
            await r.click(check_item("Royalty on oil"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("rel_lease_royalty")
            await cue(2, 0.0)
            CITES = "[...document.querySelectorAll('#view .card .up')].find(e => /^Cites/.test(e.textContent)).parentElement"
            await r.scroll_el(CITES, 300, 1100)
            await r.hl(CITES, 4)
            await r.shot("rel_cited_by")
            await zz(1.0)
            await r.click(f"{CITES}.querySelector('a[href*=\"{R58.replace(':', '%3A')}\"]') || {CITES}.querySelector('a[href*=\"/doc/\"]')", 0.5, 0.5, 900)
            await r.wait_js(f"location.hash.includes({json.dumps(R58.replace(':', '%3A'))}) || location.hash.includes({json.dumps(R58)})", 60)
            await r.wait("#arImg img"); await zz(1.0)
            await r.jump_top(); await zz(0.4)
            await cue(3, 0.0)
            await r.click(check_item("Lease released"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("rel_release_cites")
            await cue(3, 6.0)
            await r.click(check_item("Land"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await cue(4, 0.0)
            await r.scroll_el(CITES, 300, 1100)
            await r.hl(CITES, 4)
            await r.shot("rel_release_resolved")
        await r.scene("release", release_)

        # ================================================================== 6 the 1966 leases
        async def leases_(cue):
            await r.spa(f"#/records/tract/{C}/{APN}/research", "#rsRows tr", 0.8)
            await r.scroll_el("document.querySelector('.rsLane')", 120, 800)
            await r.click("[...document.querySelectorAll('.rsLane')].find(a => a.dataset.v === 'Oil and gas leases')", 0.5, 0.5, 800); await zz(0.5)
            await r.scroll_el("[...document.querySelectorAll('#rsRows tr')].find(t => /1966-0/.test(t.textContent))", 220, 1000)
            await r.hl("[...document.querySelectorAll('#rsRows tr')].find(t => /1966-0/.test(t.textContent))", 3)
            await cue(0, 0.0)
            await r.shot("leases_1966")
            await r.click(f"document.querySelector('#rsRows a[href*=\"{LEASE.replace(':', '%3A')}\"]') || document.querySelector('#rsRows a[href*=\"{LEASE}\"]')", 0.5, 0.5, 900)
            await r.wait("#arImg img"); await zz(1.0)
            await cue(1, 0.0)
            await r.click(check_item("Made"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("lease_made")
            await cue(2, 0.0)
            await r.click(check_item("Land"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await cue(2, 4.5)
            await r.click(check_item("Primary term"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("lease_term")
            await cue(3, 0.0)
            await r.click(check_item("Royalty on oil"), 0.3, 0.5, 800); await zz(0.5)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await cue(4, 0.0)
            await r.click(check_item("Filed"), 0.3, 0.5, 800); await zz(0.6)
            await r.scroll_el("document.querySelector('#arImg .hl')", 380, 900)
            await r.hl("document.querySelector('#arImg .hl')", 6)
            await r.shot("lease_filed")
            await cue(5, 0.0)
            await r.unhl()
        await r.scene("leases", leases_)

        # ================================================================== 6 oil and gas context
        async def wells_(cue):
            await r.spa(f"#/records/tract/{C}/{APN}/research", "#rsRows tr", 0.8)
            await r.scroll_el("[...document.querySelectorAll('#rcBody .card .up')].find(e => /Oil and gas context/.test(e.textContent))", 90, 1200)
            card = "[...document.querySelectorAll('#rcBody .card .up')].find(e => /Oil and gas context/.test(e.textContent)).parentElement"
            await cue(0, 0.0)
            await r.hl(f"[...{card}.querySelectorAll('tbody tr')].find(t => /LUCY/.test(t.textContent))", 3)
            await r.shot("wells_lucy")
            await cue(0, 4.0)
            await r.hl(f"[...{card}.querySelectorAll('tbody tr')].find(t => /STONE/.test(t.textContent))", 3)
            await cue(1, 0.0)
            EUD = f"[...{card}.querySelectorAll('tbody tr')].find(t => /BALCONES E UNIT D/.test(t.textContent))"
            await r.scroll_el(EUD, 640, 1200)                              # the laterals and the allocation wells, down to the last row, on screen
            await r.hl(f"[...{card}.querySelectorAll('tbody tr')].find(t => /BALCONES W UNIT A/.test(t.textContent))", 3)
            await cue(2, 0.0)
            await r.hl(f"{EUD}.querySelectorAll('td')[6]", 3)
            await r.hl2(f"[...{card}.querySelectorAll('tbody tr')].find(t => /BALCONES W UNIT A/.test(t.textContent)).querySelectorAll('td')[6]")
            await r.shot("wells_p16")
            await cue(3, 0.0)
            await E("window.__rec.hl2(null)")
            await r.scroll_el(f"{card}.querySelector('p.small')", 120, 1000)
            await r.hl(f"{card}.querySelector('p.small')", 4)
        await r.scene("wells", wells_)

        # ================================================================== 7 the hand-off
        async def export_(cue):
            await r.unhl()
            await r.scroll_el("document.getElementById('rsZip')", 300, 900)
            await r.hl("document.getElementById('rsZip')", 4)
            await cue(0, 0.0)
            async with page.expect_download(timeout=600000) as dl:
                await r.click("document.getElementById('rsZip')", 0.5, 0.5, 900)
            d = await dl.value
            zp = os.path.join(OUT, "downloads", d.suggested_filename or "package.zip"); await d.save_as(zp)
            ex = os.path.join(OUT, "downloads", "package"); os.makedirs(ex, exist_ok=True)
            zipfile.ZipFile(zp).extractall(ex)
            await r.goto("file://" + os.path.join(ex, "index.html") + "?fade=1", "h1", 0.6)
            await E("""(() => { const s = document.createElement('style'); s.textContent = 'td.pt{filter:blur(6px)}'; document.head.appendChild(s); })()""")
            await cue(1, 0.0)
            await E("(async () => { const h = [...document.querySelectorAll('h2')].find(e => /Findings/.test(e.textContent)); await window.__rec.scrollToEl(h, 80, 1400); })()"); await zz(1.6)
            await r.hl("[...document.querySelectorAll('h2')].find(e => /Findings/.test(e.textContent)).nextElementSibling", 6)
            await r.shot("pkg_findings")
            await cue(2, 0.0)
            PDFA = "[...document.querySelectorAll('a')].find(a => /scans \\(PDF\\)/.test(a.textContent) && /" + VIEW_BOXES.get("pdf_key", "-42-162") + "\\.pdf$/.test(a.getAttribute('href')))"
            a = await E(f"(() => {{ const a = {PDFA}; return a ? a.getAttribute('href') : null; }})()")
            await E(f"(async () => {{ const a = {PDFA}; if (a) await window.__rec.scrollToEl(a.closest('tr'), 300, 1200); }})()"); await zz(1.4)
            await r.hl(f"{PDFA}.closest('tr')", 3)
            await r.point(PDFA, 0.5, 0.5, 900)
            if a:
                pdf = os.path.join(ex, a); tmp = os.path.join(OUT, "viewer", "pdfpng"); os.makedirs(tmp, exist_ok=True)
                subprocess.run(["pdftoppm", "-r", "110", "-gray", "-png", pdf, os.path.join(tmp, "p")], check=True)
                pngs = sorted(os.path.join(tmp, f) for f in os.listdir(tmp) if f.endswith(".png"))
                await zz(0.6)
                vw = scan_viewer(pngs, VIEW_BOXES.get("lease") or [[] for _ in pngs], os.path.basename(pdf) + " (from the package)")
                await r.goto("file://" + vw + "?fade=1", "#wrap", 0.6)
                await r.shot("pkg_pdf")
                await zz(2.0)
                await E("(async () => { const w = document.getElementById('wrap'); await window.__rec.scrollTo(900, 1800, w); })()")
        await r.scene("export", export_)

        async def close_(cue):
            await r.unhl()
            await E(f"window.__rec.card({json.dumps(END)})")
            await zz(1.0)
            await r.shot("end")
            await cue(1, 0.0)
        await r.scene("close", close_)

        await zz(0.6)
        if not DRY:
            await cdp.send("Page.stopScreencast")
        await asyncio.sleep(1.0)
        json.dump({"slow": SLOW, "t0": r.t0, "t_end": time.time(), "frames": r.frames, "size": [int(W_CSS * DPR + 0.5), int(H_CSS * DPR)]},
                  open(os.path.join(OUT, "frames.json"), "w"))
        json.dump({"lines": r.timeline, "scenes": r.scenes}, open(os.path.join(OUT, "timeline.json"), "w"), indent=1)
        print("frames", len(r.frames), "duration", round((time.time() - r.t0) / SLOW, 1), "s", flush=True)
        await br.close()


VIEW_BOXES: dict = {}
asyncio.run(main())
