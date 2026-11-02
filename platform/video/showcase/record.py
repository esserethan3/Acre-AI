"""Record the showcase: the best large tracts for development across Texas, one market at a time, with no scores on screen.

    python3 record.py <outdir> [--dry]

Drives the running portal (ACRE_PORTAL, default http://127.0.0.1:8320) in headless Chromium exactly as demo/record.py
does (1707x860 CSS px at 1.5x, CDP screencast, half speed) and writes the same take layout: frames/, frames.json and
timeline.json for demo/assemble.py (run it with ACRE_VIDEO_NARRATION pointing at this folder's narration.json).

Each tract is a chapter: its fact card, the land-records map with the district outline, the aerial, the parcel
geometry measured on the outline, and the water desk. The portal prints the develop-and-sell-lots score in the
site hero and the records header. The hero is kept out of view; the records header's score fragment is removed
from the rendered page before each records shot (NO_SCORE below), and the title card says so. Nothing else in the
portal is changed. --dry, ACRE_FROM, ACRE_ONLY, ACRE_SLOW and ACRE_WARM work as in demo/record.py.
"""
import asyncio, html, json, os, sys, time, urllib.parse
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import rec                                                              # noqa: E402
from rec import INIT, zz, fetch_tile, Rec                               # noqa: E402

AUDIO = os.environ.get("ACRE_VIDEO_AUDIO", os.path.join(HERE, "audio"))
OUT = os.path.abspath(sys.argv[1]); DRY = "--dry" in sys.argv
FROM = os.environ.get("ACRE_FROM")
ONLY = set(filter(None, (os.environ.get("ACRE_ONLY") or "").split(",")))
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8320")
SLOW = float(os.environ.get("ACRE_SLOW", "2.0"))
W_CSS, H_CSS, DPR = 1707, 860, 1.5
CHROME_PAD = int(os.environ.get("ACRE_CHROME_PAD", "87"))
STRAT_QS = "use=residential&load_mw=10&water_afy=800&acres_min=500&acres_max=3000&strategy=develop_and_sell_lots"
FILM = os.environ.get("ACRE_FILM_DIR", HERE)                          # the film's folder: narration.json, properties.json
NARR = json.load(open(os.path.join(FILM, "narration.json")))
SCN = {s["id"]: s for s in NARR["scenes"]}
PROPS = json.load(open(os.path.join(FILM, "properties.json")))["properties"]
DUR = {(d["scene"], d["i"]): d["dur"] for d in json.load(open(os.path.join(AUDIO, "durations.json")))}
rec.configure(OUT=OUT, DRY=DRY, FROM=FROM, ONLY=ONLY, B=B, SLOW=SLOW, W_CSS=W_CSS, H_CSS=H_CSS, DPR=DPR, DUR=DUR, SCN=SCN, NCH=len(PROPS),
              LEAD=0.6, GAP=0.42, TAIL=0.5, LEAD_SEC=3.8)

FINE = ("Recorded live in the Acre AI portal on 13 October 2026. Every tract passed Acre's eligibility screen for a develop-and-sell-lots program. "
        "No score or ranking is shown: the portal's score line was taken off the land-records header for the recording, and the site page's score block is kept out of view; nothing else was changed. "
        "Portal responses play at twice their real speed. Not an appraisal, a feasibility study, a title opinion or an approval.")
_TC = NARR.get("title_card") or {}
TITLE = (f"""<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:26px"></div>
<h1>{html.escape(_TC.get("h1", "The best large tracts for development in Texas, market by market"))}</h1>
<div class="flow">{"".join(f"<span>{html.escape(x)}</span>" for x in _TC.get("flow", ["Where it is", "How big", "Who serves it", "Flood and ground", "Access", "What to verify"]))}</div>
<div class="fine">{html.escape(_TC.get("fine", FINE))}</div>""")
M = ("Midland", "00004110.013.1000")                                  # the labelled sample instrument set lives on this real section
SCOPE = NARR.get("scope_card", "")
NO_SCORE = "document.querySelectorAll('.rec-head .sub').forEach(e => { e.innerHTML = e.innerHTML.replace(/ · develop-and-sell-lots score <b>[^<]*<\\/b>/, ''); })"
CARD_CSS = ("<style>#__card table.sx{border-collapse:collapse;margin:10px 0 6px;max-width:1560px;font-size:16.5px}#__card table.sx th{font:700 12.5px/1 'IBM Plex Mono',monospace;letter-spacing:.12em;color:#ffb648;text-align:left;padding:0 18px 10px 0;text-transform:uppercase}"
            "#__card table.sx td{padding:7px 18px 7px 0;border-top:1px solid #2b434b;color:#dfe9ec;vertical-align:top}#__card table.sx td.n{text-align:right;font-family:'IBM Plex Mono',monospace}#__card table.sx td b{color:#fff}"
            "#__card .facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px 26px;margin:10px 0 4px;max-width:1500px}#__card .facts div{border-left:3px solid #3fb37f;padding:2px 0 2px 14px}"
            "#__card .facts b{display:block;font:700 12.5px/1 'IBM Plex Mono',monospace;letter-spacing:.12em;color:#ffb648;text-transform:uppercase;margin-bottom:6px}#__card .facts span{font-size:18px;color:#e4edf0;line-height:1.35}</style>")


def card(i, p):
    facts = "".join(f"<div><b>{html.escape(k)}</b><span>{html.escape(v)}</span></div>" for k, v in p["facts"])
    return (f'{CARD_CSS}<div class="k">ACRE <span>AI</span> · TRACT {i} OF {len(PROPS)} · {html.escape(p["market"].upper())}</div><div class="rule" style="margin-top:22px"></div>'
            f'<h1 style="font-size:44px;margin:14px 0 10px">{html.escape(p["h1"])}</h1><p style="font-size:20px;margin-bottom:14px">{html.escape(p["where"])}</p>'
            f'<div class="facts">{facts}</div><div class="fine" style="margin-top:18px">{html.escape(p["fine"])}</div>')


COLS = {"water": ("Water service area", "water_short", ""), "sewer": ("Sewer service area", "sewer_short", ""), "power": ("Electric provider", "power_short", ""),
        "wells": ("Supply wells on record", "wells_short", ""), "flood": ("1% floodplain", "flood_short", "n"), "net": ("Developable (est.)", "net_short", "n")}


def end_card():
    cols = [COLS[k] for k in (NARR.get("end_table") or ["water", "sewer", "flood", "net"])]
    rows = "".join(f'<tr><td><b>{i + 1}</b></td><td>{html.escape(p["county"])} County · {html.escape(p["apn"])}</td><td>{html.escape(p.get("table_label") or p["market"])}</td><td class="n">{p["acres"]:,.0f}</td>'
                   + "".join(f'<td class="{cls}">{html.escape(str(p.get(key, "")))}</td>' for _, key, cls in cols) + '</tr>' for i, p in enumerate(PROPS))
    return (f'{CARD_CSS}<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:22px"></div>'
            f'<h1 style="font-size:40px;margin:14px 0 14px">{len(PROPS)} tracts, side by side</h1>'
            f'<table class="sx"><tr><th></th><th>Tract</th><th>{html.escape(NARR.get("market_col", "Market"))}</th><th>Acres</th>' + "".join(f"<th>{html.escape(h)}</th>" for h, _, _ in cols) + f'</tr>{rows}</table>'
            f'<p style="margin-top:12px;font-size:18px"><b style="color:#fff">To verify on every tract:</b> {html.escape(NARR.get("verify_line", ""))}</p>'
            f'<div class="fine" style="margin-top:12px">{html.escape(NARR.get("credits", ""))}</div>')


def site_hash(p):
    return f"#/site/{urllib.parse.quote(p['county'])}/{urllib.parse.quote(p['apn'])}?{STRAT_QS}"


def rec_hash(p, tab=""):
    return f"#/records/tract/{urllib.parse.quote(p['county'])}/{urllib.parse.quote(p['apn'])}" + (f"/{tab}" if tab else "")


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium-1194/chrome-linux/chrome"),
                                      args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars",
                                            f"--force-device-scale-factor={DPR}", f"--window-size={W_CSS},{H_CSS + CHROME_PAD}"])
        ctx = await br.new_context(no_viewport=True, color_scheme="dark")
        await ctx.route("https://basemap.nationalmap.gov/**", fetch_tile)
        await ctx.add_init_script(f"window.__SLOW = {SLOW};" + INIT)
        page = await ctx.new_page()
        page.on("pageerror", lambda e: print("pageerror:", str(e)[:200], flush=True))
        r = Rec(page, None)
        print("viewport", await page.evaluate("[innerWidth, innerHeight, devicePixelRatio]"), flush=True)

        await page.goto(B + "/"); await page.wait_for_selector("input[type=password]")
        await page.fill("#email", os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com")); await page.fill("#pw", os.environ["ACRE_DEMO_PASSWORD"])
        await page.click("#loginForm button"); await page.wait_for_selector("#shell:not([hidden])"); await page.wait_for_timeout(2500)

        async def warm_hash(h, sel, ms=1200):
            await page.evaluate(f"location.hash = {json.dumps(h)}"); await page.wait_for_selector(sel, timeout=900000); await page.wait_for_timeout(ms)
        if os.environ.get("ACRE_WARM", "1") == "1":                 # every page the film visits, off camera
            for p in PROPS:
                t0 = time.time()
                await warm_hash(site_hash(p), "#geomBody table", 800)
                await page.wait_for_function("document.getElementById('aerialImg') && document.getElementById('aerialImg').naturalWidth > 0", timeout=300000)
                await warm_hash(rec_hash(p), "#ovAbs", 2500)
                await warm_hash(rec_hash(p, "water"), "#wtTiles", 1500)
                print("warm", p["county"], p["apn"], round(time.time() - t0), "s", flush=True)
        await page.evaluate("location.hash = '#/home'"); await page.wait_for_selector("#homeQ"); await page.wait_for_timeout(800)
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

        async def show_card(h):
            await E("document.getElementById('__card').style.transition = ''")
            await E(f"window.__rec.card({json.dumps(h)})")

        async def hide_card():
            await E("document.getElementById('__card').style.transition = 'opacity ' + (0.9 * window.__SLOW) + 's ease'; window.__rec.card(null)")

        async def pin(js_el, offset=14):
            """Scroll so the element sits at the top of the view: what is above it (the page's header) stays off screen."""
            await E(f"(() => {{ const el = {js_el}; if (!el) return; const s = window.__rec.scroller(); s.scrollTop = el.getBoundingClientRect().top - (s === document.scrollingElement ? 0 : s.getBoundingClientRect().top) + s.scrollTop - {offset}; }})()")

        async def trans(hash_, waits, pin_el, settle=0.6, img=False):
            """Change route behind the fade, wait for the view (and the aerial image), pin an element, fade in."""
            await r.unhl()
            await E("window.__rec.fade(true)"); await zz(0.5)
            await E(f"location.hash = {json.dumps(hash_)}")
            for sel in waits:
                await r.wait(sel, 600)
            if img:
                await page.wait_for_function("document.getElementById('aerialImg') && document.getElementById('aerialImg').naturalWidth > 0", timeout=300000)
            await zz(0.3)
            await pin(pin_el)
            await zz(settle)
            await E("window.__rec.fade(false)"); await zz(0.4)
            await r.restore_cursor()

        # ================================================================== the screen
        async def intro(cue):
            await E("document.getElementById('__card').style.transition='opacity ' + (0.9 * window.__SLOW) + 's ease'")
            await zz(0.6)
            await r.shot("title")
            await cue(0, 0.0)
            await cue(1, 0.0)
            await cue(2, 0.0)
            await E(f"window.__rec.card({json.dumps(SCOPE)})")
            await zz(0.6)
            await r.shot("scope")
            await cue(3, 0.0)
        await r.scene("intro", intro)

        # ================================================================== one tract per chapter
        def tract(i, p):
            pid = f"p{i}"

            async def choreo(cue):
                await r.unhl()
                await show_card(card(i, p))
                await zz(0.9)
                await r.shot(f"{pid}_card")
                await cue(0, 0.0)
                await E(f"location.hash = {json.dumps(rec_hash(p))}")          # the land-records map loads under the card
                await r.wait("#ovAbs", 600); await E(NO_SCORE); await r.wait("#rcMap canvas", 600); await zz(3.0)
                await pin("document.getElementById('rcMap')")
                await zz(0.3)
                await cue(1, 0.0)
                await hide_card()
                await zz(1.0)
                await r.hl("document.getElementById('rcMap')", 4)
                await r.point("document.getElementById('rcMap')", 0.5, 0.48, 900)
                await r.shot(f"{pid}_map")
                await cue(1, 6.0)
                await r.hl("document.getElementById('ovCounts')", 4)
                await r.point("document.getElementById('ovCounts')", 0.5, 0.5, 900)
                await trans(site_hash(p), ["#aerialCard:not([hidden])", "#geomBody table"], "document.getElementById('aerialCard')", 0.6, img=True)
                await cue(2, 0.0)
                await r.hl("document.getElementById('aerialImg')", 4)
                await r.point("document.getElementById('aerialImg')", 0.55, 0.45, 900)
                await r.shot(f"{pid}_aerial")
                await cue(3, 0.0)
                await r.unhl()
                await r.scroll_el("document.getElementById('geomCard')", 14, 1100)
                await r.hl("window.__rec.row('#geomBody', '1% annual')", 3)
                await r.point("window.__rec.row('#geomBody', '1% annual')", 0.3, 0.5, 900)
                await cue(3, 4.5)
                await r.hl("window.__rec.row('#geomBody', 'Net developable')", 3)
                await cue(3, 8.5)
                await r.hl("window.__rec.find('#geomBody li', 'road frontage') || window.__rec.row('#geomBody', 'Net developable')", 4)
                await r.shot(f"{pid}_geom")
                await trans(rec_hash(p, "water"), ["#wtTiles"], "document.getElementById('wtTiles')", 0.6)
                await E(NO_SCORE)
                await cue(4, 0.0)
                await r.hl("document.getElementById('wtTiles')", 4)
                await r.point("document.getElementById('wtTiles')", 0.2, 0.5, 900)
                await r.shot(f"{pid}_water")
                await cue(4, 6.0)
                await r.hl("window.__rec.find('#rcBody h2, #rcBody h3, #rcBody summary', 'Who serves it') || document.getElementById('wtTiles')", 4)
            return choreo
        for i, p in enumerate(PROPS, 1):
            await r.scene(f"p{i}", tract(i, p))

        # ================================================================== what the clerk's records will add (the labelled sample shows the desk)
        async def records(cue):
            await r.unhl()
            await show_card(NARR.get("records_card", ""))
            await zz(0.9)
            await r.shot("records_card")
            await cue(0, 0.0)
            await E(f"location.hash = '#/records/tract/{M[0]}/{M[1]}/documents'")
            await r.wait("#rcSampleOn", 600); await E(NO_SCORE); await zz(0.5)
            await cue(1, 0.0)
            await E("window.__rec.card(null); document.getElementById('__card').className = ''"); await zz(0.8)
            await r.click("document.getElementById('rcSampleOn')", 0.5, 0.5, 900)
            await r.wait("#rdTable table", 600); await E(NO_SCORE); await zz(0.6)
            await pin("document.querySelector('.rec-sample')")
            await r.hl("document.querySelector('.rec-sample')", 5)
            await r.shot("sample_on")
            await cue(1, 7.0)
            await r.hl("document.getElementById('rdTable')", 4)
            await r.point("document.querySelector('#rdTable tbody tr td:nth-child(3)')", 0.4, 0.5, 900)
            await cue(2, 0.0)
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim().startsWith('Analysis'))", 0.5, 0.5, 900)
            await r.wait("#anFlags", 600); await E(NO_SCORE); await zz(0.6)
            await r.scroll_el("document.getElementById('anFlags')", 80, 1100)
            await r.hl("window.__rec.find('#anFlags .rec-flag', 'Minerals reserved')", 4)
            await r.point("window.__rec.find('#anFlags .rec-flag', 'Minerals reserved')", 0.3, 0.3, 900)
            await r.shot("flag")
            await cue(3, 0.0)
            await r.scroll_top(700)
            await r.click("[...document.querySelectorAll('.rec-tabs a')].find(a => a.textContent.trim().startsWith('Runsheet'))", 0.5, 0.5, 900)
            await r.wait("#rsCard .rec-note", 600); await E(NO_SCORE); await zz(0.6)
            await r.hl("document.getElementById('rsCard')", 4)
            await r.shot("runsheet")
            await cue(4, 0.0)
            await r.unhl()
            await show_card(NARR.get("records_status_card", ""))
            await zz(0.9)
            await r.shot("records_status")
            await cue(4, 2.0)
        if "records" in SCN:
            await r.scene("records", records)

        # ================================================================== side by side
        async def close(cue):
            await r.unhl()
            await show_card(end_card())
            await zz(1.0)
            await r.shot("end")
            await cue(0, 0.0)
            await cue(1, 0.0)
            await cue(2, 0.0)
        await r.scene("close", close)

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
