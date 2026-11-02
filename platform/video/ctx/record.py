"""Record the Central Texas developer demonstration: python3 record.py <outdir> [main|short] [--dry]

Drives the running portal (ACRE_PORTAL, default http://127.0.0.1:8320) in its developer presentation mode, in headless
Chromium at 1600x810 CSS px x 1.2 (1920x972 device px; the assembler adds a 108 px caption band for a 1920x1080 frame).
Every action is a real interaction with the portal. The choreography is data: each narration line in narration.json (or
narration_short.json) carries the actions taken before it starts ("do") and while it plays ("then", with "at": seconds
into the line), so the script and what the screen does are kept in one place. The actions:

  go: "#/hash" + wait: selector      change route behind a fade and wait for the view
  goto: url + wait: selector         a full page load (the memo) behind a fade
  wait: selector | waitjs: js        wait for the page
  scroll: target [off: px]           bring a target into view;  top: 1  back to the top
  hl: target [pad] | hl2: target     highlight;  unhl: 1
  click: target | type: text, secs   point, click, type
  card: html | card: null            a title card over the page
  zz: seconds | js: code             a pause; a line of script

A target is a CSS selector, "selector|text" for the first match that contains the text, or "js:" and an expression.
Writes <outdir>/frames/*.jpg, frames.json and timeline.json; --dry takes a screenshot at every line instead.
"""
import asyncio, json, os, sys, time
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(sys.argv[1]); PART = next((a for a in sys.argv[2:] if a in ("main", "short")), "main"); DRY = "--dry" in sys.argv
NARR = json.load(open(os.environ.get("ACRE_VIDEO_NARRATION") or os.path.join(HERE, "narration.json" if PART == "main" else "narration_short.json")))
AUDIO = os.environ.get("ACRE_VIDEO_AUDIO", os.path.join(HERE, "audio"))
FROM = os.environ.get("ACRE_FROM"); ONLY = set(filter(None, (os.environ.get("ACRE_ONLY") or "").split(",")))
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8320")
SLOW = float(os.environ.get("ACRE_SLOW", "2.0"))
W_CSS, H_CSS, DPR = 1600, 810, 1.2
CHROME_PAD = int(os.environ.get("ACRE_CHROME_PAD", "87"))
DUR = {(d["scene"], d["i"]): d["dur"] for d in json.load(open(os.path.join(AUDIO, "durations.json")))} if not DRY or os.path.exists(os.path.join(AUDIO, "durations.json")) else {}
SCN = {s["id"]: s for s in NARR["scenes"]}
if DRY and not DUR:
    DUR = {(s["id"], i): max(1.5, len(l["say"].split()) / 2.55) for s in NARR["scenes"] for i, l in enumerate(s["lines"])}

sys.path.insert(0, os.path.dirname(HERE))
import rec                                                              # noqa: E402
from rec import INIT, zz, Rec                                           # noqa: E402
rec.configure(OUT=OUT, DRY=DRY, FROM=FROM, ONLY=ONLY, B=B, SLOW=SLOW, W_CSS=W_CSS, H_CSS=H_CSS, DPR=DPR, DUR=DUR, SCN=SCN,
              NCH=NARR.get("chapters", 10), LEAD=0.6, GAP=0.45, TAIL=0.6, LEAD_SEC=3.8)


def target(t):
    """A target as a JavaScript expression for an element."""
    if t.startswith("js:"):
        return t[3:]
    if "|" in t:
        sel, text = t.split("|", 1)
        return f"window.__rec.find({json.dumps(sel)}, {json.dumps(text)})"
    return f"document.querySelector({json.dumps(t)})"


MOVES = ("go", "goto", "scroll", "top", "click", "type", "key", "card")     # actions that change what is on screen


async def act(r, a):
    if "go" in a:
        await r.spa(a["go"], a.get("wait", "#view > *"), a.get("settle", 0.8))
    elif "goto" in a:
        await r.goto(a["goto"] if a["goto"].startswith("http") else B + a["goto"], a.get("wait", "body"), a.get("settle", 0.8))
    elif "wait" in a:
        await r.wait(a["wait"], a.get("t", 180))
    if "waitjs" in a:
        await r.wait_js(a["waitjs"], a.get("t", 180))
    if "card" in a:
        await r.ev(f"window.__rec.card({json.dumps(a['card'])})")
    if a.get("top"):
        await r.scroll_top(a.get("ms", 900))
    if "scroll" in a:
        await r.scroll_el(target(a["scroll"]), a.get("off", 120), a.get("ms", 1100))
    if "click" in a:
        await r.click(target(a["click"]), a.get("fx", 0.5), a.get("fy", 0.5), a.get("ms", 900))
    if "type" in a:
        await r.type(a["type"], a.get("secs", 2.0))
    if "key" in a:
        await r.page.keyboard.press(a["key"])
    if "js" in a:
        await r.ev(a["js"])
    if a.get("unhl"):
        await r.unhl()
    if "hl" in a:
        await r.hl(target(a["hl"]), a.get("pad", 6))
    if "hl2" in a:
        await r.hl2(target(a["hl2"]))
    if "point" in a:
        await r.point(target(a["point"]), a.get("fx", 0.5), a.get("fy", 0.5), a.get("ms", 900))
    if "zz" in a:
        await zz(a["zz"])


async def run(r, sid):
    sd = SCN[sid]

    async def choreo(cue):
        for i, ln in enumerate(sd["lines"]):
            if i and any(k in a for a in ln.get("do", []) for k in MOVES):
                await cue(i - 1, DUR[(sid, i - 1)])     # the view moves on only once the voice has finished the line about what is on screen
            for a in ln.get("do", []):
                await act(r, a)
            await cue(i, 0.0)
            await r.shot(f"{sid}_{i}")
            for a in ln.get("then", []):
                if "at" in a:
                    await cue(i, a["at"])
                await act(r, a)
    await r.scene(sid, choreo)


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium-1194/chrome-linux/chrome"),
                                      args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars", "--no-proxy-server",
                                            f"--force-device-scale-factor={DPR}", f"--window-size={W_CSS},{H_CSS + CHROME_PAD}"])
        ctx = await br.new_context(no_viewport=True, color_scheme="light", accept_downloads=True)
        await ctx.add_init_script(f"window.__SLOW = {SLOW};" + INIT)
        page = await ctx.new_page()
        page.on("pageerror", lambda e: print("pageerror:", str(e)[:200], flush=True))
        r = Rec(page, None)
        print("viewport", await page.evaluate("[innerWidth, innerHeight, devicePixelRatio]"), flush=True)
        await page.goto(B + "/"); await page.wait_for_selector("input[type=password]")
        await page.fill("#email", os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com")); await page.fill("#pw", os.environ["ACRE_DEMO_PASSWORD"])
        await page.click("#loginForm button"); await page.wait_for_selector("#shell:not([hidden])"); await page.wait_for_timeout(1500)
        me = await page.evaluate("fetch('/api/me').then(r => r.json())")
        assert me.get("presentation") == "developer", "the portal is not in the presentation mode"
        await page.evaluate("localStorage.removeItem('acre.compare'); localStorage.removeItem('acre.recent')")
        # every page the film opens, read once before the camera runs, so the first look is not a cold one
        if os.environ.get("ACRE_WARM", "1") == "1":
            for t in NARR.get("warm", []):
                c, a = t.split("|")
                base = f"/api/site/{c}/{a}"
                for p in ("", "/aerial.json", "/outline.json", "/geometry.json", "/changes.json", "/pads.json", "/encumbrances.json", "/market"):
                    try:
                        await page.evaluate(f"fetch({json.dumps(base + p)}).then(r => r.status)")
                    except Exception as e:
                        print("warm", base + p, str(e)[:80], flush=True)
                for p in (f"/api/records/tract/{c}/{a}", f"/api/records/tract/{c}/{a}/water?radius=2"):
                    try:
                        await page.evaluate(f"fetch({json.dumps(p)}).then(r => r.status)")
                    except Exception as e:
                        print("warm", p, str(e)[:80], flush=True)
                print("warm", t, flush=True)
        first = SCN[NARR["order"][PART][0]]
        await page.evaluate(f"location.hash = {json.dumps(NARR.get('start', '#/home'))}"); await page.wait_for_selector("#view > *"); await page.wait_for_timeout(1500)
        if first["lines"] and first["lines"][0].get("do") and "card" in first["lines"][0]["do"][0]:
            await page.evaluate(f"window.__rec.card({json.dumps(first['lines'][0]['do'][0]['card'])}); document.getElementById('__card').style.transition='none'; "
                                "document.getElementById('__card').style.opacity=1; document.getElementById('__cur').style.transition='none'; document.getElementById('__cur').style.opacity=0;")
        await page.wait_for_timeout(600)
        cdp = await ctx.new_cdp_session(page)
        r.cdp = cdp
        if not DRY:
            cdp.on("Page.screencastFrame", lambda e: asyncio.ensure_future(r.on_frame(e)))
            await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": int(os.environ.get("ACRE_JPEG", "82")), "maxWidth": int(W_CSS * DPR + 1),
                                                      "maxHeight": int(H_CSS * DPR), "everyNthFrame": 1})
        await page.mouse.move(r.cx, r.cy)
        r.t0 = time.time()
        for sid in NARR["order"][PART]:
            await run(r, sid)
        if not DRY:
            await cdp.send("Page.stopScreencast")
            await asyncio.sleep(1.0)
        json.dump({"slow": SLOW, "t0": r.t0, "frames": r.frames}, open(os.path.join(OUT, "frames.json"), "w"))
        json.dump({"scenes": r.scenes, "lines": r.timeline}, open(os.path.join(OUT, "timeline.json"), "w"), indent=1)
        print("frames", len(r.frames), "scenes", len(r.scenes), "film", round(sum(s["end"] - s["start"] for s in r.scenes), 1), "s", flush=True)
        await br.close()

asyncio.run(main())
