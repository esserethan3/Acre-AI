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
Q1 = "Burnet County, 500 acres or larger, develop and sell lots, score above 85"
Q2 = "Hill Country, 500 acres or larger, develop and sell lots, score at least 60"
STRAT_QS = "use=residential&load_mw=10&water_afy=800&acres_min=500&acres_max=3000&strategy=develop_and_sell_lots"
A, C, X, M = ("Travis", "0456180304"), ("Comal", "780802000100"), ("Travis", "0456080104"), ("Midland", "00004110.013.1000")
A_LONLAT = (-97.797211, 30.102015)
PROJECT = "Hill Country lots — Q4 2026"
SEARCH_NAME = "Hill Country lots, score ≥ 60"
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

INIT = r"""
(() => {
  if (window.__acreRec) return; window.__acreRec = true; const SL = window.__SLOW || 1;
  const css = document.createElement('style');
  css.textContent = `::-webkit-scrollbar{width:0;height:0} html{scrollbar-width:none} #view:focus,#view:focus-visible{outline:none!important}
  #__cur{position:fixed;left:0;top:0;width:30px;height:30px;z-index:2147483647;pointer-events:none;transform:translate(-200px,-200px);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
  .__rip{position:fixed;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;border:3px solid #e3a21a;z-index:2147483646;pointer-events:none;animation:__rip ${.55 * SL}s ease-out forwards}
  @keyframes __rip{from{transform:scale(.3);opacity:1}to{transform:scale(1.25);opacity:0}}
  #__hl{position:fixed;z-index:2147483640;pointer-events:none;border:3px solid #e3a21a;border-radius:8px;background:rgba(227,162,26,.07);box-shadow:0 0 0 4px rgba(227,162,26,.18);opacity:0;transition:opacity ${.35 * SL}s ease, left ${.45 * SL}s ease, top ${.45 * SL}s ease, width ${.45 * SL}s ease, height ${.45 * SL}s ease}
  #__hl2{position:fixed;z-index:2147483640;pointer-events:none;border:3px solid #e3a21a;border-radius:8px;background:rgba(227,162,26,.07);box-shadow:0 0 0 4px rgba(227,162,26,.18);opacity:0;transition:opacity ${.35 * SL}s ease}
  #__fade{position:fixed;inset:0;background:#0f1b23;z-index:2147483645;pointer-events:none;opacity:0;transition:opacity ${.45 * SL}s ease}
  #__card{position:fixed;inset:0;z-index:2147483644;pointer-events:none;opacity:0;transition:opacity ${.7 * SL}s ease;background:radial-gradient(120% 120% at 20% 10%,#1c3b45 0%,#0f1b23 55%,#0b141a 100%);color:#e9f1f3;display:flex;flex-direction:column;justify-content:center;padding:0 120px;font-family:"IBM Plex Sans",sans-serif}
  #__card .k{letter-spacing:.32em;font-weight:700;font-size:20px;color:#fff}#__card .k span{color:#6fb3bf}
  #__card h1{font-size:50px;line-height:1.08;margin:22px 0 16px;font-weight:600;letter-spacing:-.01em;color:#fff;max-width:1180px;text-wrap:balance}
  #__card p{font-size:21px;color:#b9c9d0;margin:0 0 10px;max-width:1240px}
  #__card .rule{width:120px;height:4px;background:#e3a21a;margin:8px 0 20px;border-radius:2px}
  #__card .fine{font-size:15px;color:#8fa4ad;margin-top:24px;letter-spacing:.02em;max-width:1300px}
  #__card .flow{display:flex;gap:10px;flex-wrap:wrap;margin:6px 0 4px}#__card .flow span{font-size:17px;color:#dfe9ec;border:1px solid #35535d;border-radius:20px;padding:6px 14px;background:rgba(255,255,255,.03)}
  #__card .cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px;margin:8px 0 6px;max-width:1460px}
  #__card .col{border-top:3px solid #3fb37f;padding-top:12px}#__card .col.u{border-top-color:#e3a21a}#__card .col.n{border-top-color:#6fb3bf}
  #__card .col b{display:block;font-size:15px;letter-spacing:.14em;text-transform:uppercase;color:#fff;margin-bottom:8px}
  #__card .col li{font-size:17.5px;color:#c9d6db;margin:0 0 7px;line-height:1.38}#__card .col ul{margin:0;padding-left:20px}
  #__card.sample{background:radial-gradient(120% 120% at 20% 10%,#3a1916 0%,#1a0d0c 60%,#120908 100%)}#__card.sample .rule{background:#e0574c}#__card.sample .k span{color:#ff8a80}
  #__card .stamp{display:inline-block;font:700 18px/1 "IBM Plex Mono",monospace;letter-spacing:.16em;color:#ff8a80;border:2px solid #e0574c;padding:9px 14px;border-radius:4px;margin-bottom:6px}
  #__sec{position:fixed;left:0;right:0;bottom:0;height:300px;z-index:2147483643;pointer-events:none;opacity:0;transition:opacity ${.6 * SL}s ease;
    background:linear-gradient(to top,rgba(5,9,12,.96) 0%,rgba(5,9,12,.86) 45%,rgba(5,9,12,0) 100%);display:flex;flex-direction:column;justify-content:flex-end;padding:0 0 48px 80px;font-family:"IBM Plex Sans",sans-serif;color:#fff}
  #__sec .n{font:600 17px/1 "IBM Plex Mono",monospace;letter-spacing:.24em;color:#ffb648}
  #__sec h2{font-size:44px;line-height:1.05;margin:12px 0 12px;font-weight:600;letter-spacing:-.01em}
  #__sec .rule{width:110px;height:4px;background:#e3a21a;border-radius:2px;margin-bottom:14px}
  #__sec p{font-size:20px;color:#c7d3d9;margin:0;max-width:1200px}
  #__note{position:fixed;z-index:2147483641;pointer-events:none;opacity:0;transition:opacity ${.45 * SL}s ease;max-width:560px;background:#141c22;border:1.5px solid #e3a21a;border-left-width:6px;border-radius:6px;padding:12px 16px;color:#e8eef0;font:14.5px/1.45 "IBM Plex Sans",sans-serif;box-shadow:0 8px 28px rgba(0,0,0,.45)}
  #__note .h{font:700 11.5px/1 "IBM Plex Mono",monospace;letter-spacing:.14em;color:#ffb648;margin-bottom:8px}
  #__note b{color:#fff;font-family:"IBM Plex Mono",monospace}`;
  const add = () => { if (!document.documentElement) return setTimeout(add, 20); document.documentElement.appendChild(css);
    for (const id of ['__cur', '__hl', '__hl2', '__fade', '__card', '__sec', '__note']) { if (!document.getElementById(id)) { const d = document.createElement('div'); d.id = id; document.documentElement.appendChild(d); } }
    document.getElementById('__cur').innerHTML = '<svg width="30" height="30" viewBox="0 0 30 30"><path d="M4 2.5 L4 23.5 L9.6 18.4 L13.4 26.6 L17.2 25 L13.5 16.9 L21 16.9 Z" fill="#101820" stroke="#ffffff" stroke-width="1.8" stroke-linejoin="round"/></svg>';
    if (window.__cx != null) document.getElementById('__cur').style.transform = `translate(${window.__cx - 4}px,${window.__cy - 2}px)`;
    try { if (/[?&]fade=1/.test(location.search) || sessionStorage.getItem('__fade') === '1') { const f = document.getElementById('__fade'); f.style.transition = 'none'; f.style.opacity = 1; sessionStorage.removeItem('__fade'); setTimeout(() => { f.style.transition = ''; }, 50); }
          const cd = sessionStorage.getItem('__cardkeep'); if (cd) { const c = document.getElementById('__card'); c.style.transition = 'none'; c.className = sessionStorage.getItem('__cardcls') || ''; c.innerHTML = cd; c.style.opacity = 1; document.getElementById('__cur').style.opacity = 0; sessionStorage.removeItem('__cardkeep'); setTimeout(() => { c.style.transition = ''; }, 50); } } catch (e) {} };
  add();
  document.addEventListener('mousemove', e => { window.__cx = e.clientX; window.__cy = e.clientY; const c = document.getElementById('__cur'); if (c) c.style.transform = `translate(${e.clientX - 4}px,${e.clientY - 2}px)`; }, true);
  document.addEventListener('mousedown', e => { const r = document.createElement('div'); r.className = '__rip'; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; document.documentElement.appendChild(r); setTimeout(() => r.remove(), 700 * SL); }, true);
  window.open = (u) => { location.href = u; return null; };
  let hlEl = null, hlPad = 6, hl2El = null;
  const box = (h, el, pad) => { const b = el.getBoundingClientRect(); h.style.left = (b.left - pad) + 'px'; h.style.top = (b.top - pad) + 'px'; h.style.width = (b.width + 2 * pad) + 'px'; h.style.height = (b.height + 2 * pad) + 'px'; };
  const place = () => { const h = document.getElementById('__hl'), h2 = document.getElementById('__hl2');
    if (h && hlEl && document.contains(hlEl)) box(h, hlEl, hlPad); else if (h && hlEl) h.style.opacity = 0;
    if (h2 && hl2El && document.contains(hl2El)) box(h2, hl2El, 5); else if (h2 && hl2El) h2.style.opacity = 0;
    requestAnimationFrame(place); };
  requestAnimationFrame(place);
  window.__rec = {
    hl(el, pad = 6) { hlEl = el; hlPad = pad; const h = document.getElementById('__hl'); if (h) h.style.opacity = el ? 1 : 0; },
    hl2(el) { hl2El = el; const h = document.getElementById('__hl2'); if (h) h.style.opacity = el ? 1 : 0; },
    fade(on) { const f = document.getElementById('__fade'); if (f) f.style.opacity = on ? 1 : 0; },
    sec(html) { const c = document.getElementById('__sec'); if (!c) return; if (html) { c.innerHTML = html; c.style.opacity = 1; } else c.style.opacity = 0; },
    note(html, x, y) { const n = document.getElementById('__note'); if (!n) return; if (html) { n.innerHTML = html; n.style.left = x + 'px'; n.style.top = y + 'px'; n.style.opacity = 1; } else n.style.opacity = 0; },
    card(html, cls) { const c = document.getElementById('__card'); if (!c) return; const u = document.getElementById('__cur');
      if (u) u.style.transition = 'opacity ' + (0.5 * SL) + 's ease';   // the pointer leaves with the page and returns with it
      if (html) { c.className = cls || ''; c.innerHTML = html; c.style.opacity = 1; if (u) u.style.opacity = 0; } else { c.style.opacity = 0; if (u) u.style.opacity = 1; } },
    keepCard() { const c = document.getElementById('__card'); try { sessionStorage.setItem('__cardkeep', c.innerHTML); sessionStorage.setItem('__cardcls', c.className); } catch (e) {} },
    scroller() { const v = document.getElementById('view'); return v && v.scrollHeight > v.clientHeight + 5 ? v : document.scrollingElement; },
    scrollTo(y, ms, s) { ms = ms * SL; s = s || this.scroller(); const y0 = s.scrollTop; const y1 = Math.max(0, Math.min(y, s.scrollHeight - s.clientHeight)); const t0 = performance.now();
      return new Promise(res => { const step = t => { const k = Math.min(1, (t - t0) / ms); const e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; s.scrollTop = y0 + (y1 - y0) * e; if (k < 1) requestAnimationFrame(step); else res(); }; requestAnimationFrame(step); }); },
    scrollToEl(el, offset, ms) { const s = this.scroller(); const top = el.getBoundingClientRect().top - (s === document.scrollingElement ? 0 : s.getBoundingClientRect().top) + s.scrollTop - offset; return this.scrollTo(top, ms, s); },
    // find helpers: an element by selector and the text it contains
    find(sel, text) { return [...document.querySelectorAll(sel)].find(e => e.textContent.replace(/\s+/g, ' ').includes(text)) || null; },
    row(tableSel, label) { return [...document.querySelectorAll(tableSel + ' tr')].find(t => { const c = t.querySelector('th,td'); return c && c.textContent.replace(/\s+/g, ' ').trim().startsWith(label); }) || null; },
  };
})();
"""

FINE = ("Recorded live in the Acre AI portal on 8 October 2026. Portal responses play at twice their real speed; the search times the portal "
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
<h1 style="font-size:40px;margin:14px 0 18px">Hill Country, 500+ acres, Develop and sell lots ≥ 60: the screening decision</h1>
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
<div class="fine" style="margin-top:14px">Data: TxGIO StratMap parcels · Burnet parcel data © Loveland Technologies, regrid.com · Railroad Commission of Texas (surveys, wells, pipelines, permits) · Texas GLO · TWDB drillers' reports, GAM/MAG, State Water Plan · PUC CCN · TCEQ · EPA NPDES · FEMA NFHL · USGS 3DEP and The National Map · USDA NAIP and SSURGO · TxDOT · Census LODES</div>"""
SEC_HTML = '<div class="n">{n}</div><h2>{t}</h2><div class="rule"></div><p>{p}</p>'


async def zz(secs):
    await asyncio.sleep(secs * SLOW)


async def fetch_tile(route):
    try:
        x = await asyncio.to_thread(requests.get, route.request.url, timeout=30)
        await route.fulfill(status=x.status_code, headers={"content-type": x.headers.get("content-type", "image/jpeg"), "access-control-allow-origin": "*", "cache-control": "max-age=86400"}, body=x.content)
    except Exception:
        await route.abort()


# ------------------------------------------------------------------ the files the film opens, as the viewer shows them
def pdf_viewer(path, name, pages=(0, 1), dpi=170):
    import pymupdf
    d = pymupdf.open(path); vdir = os.path.join(OUT, "viewer"); os.makedirs(vdir, exist_ok=True)
    imgs = []
    for i in pages:
        if i < d.page_count:
            fn = f"{os.path.splitext(name)[0]}_p{i + 1}.png"; d[i].get_pixmap(dpi=dpi).save(os.path.join(vdir, fn)); imgs.append(fn)
    size = os.path.getsize(path)
    body = "".join(f'<div class="pg" id="pg{i + 1}"><img src="{fn}"></div>' for i, fn in enumerate(imgs))
    doc = f"""<!doctype html><meta charset="utf-8"><title>{html.escape(name)}</title><style>
    html,body{{margin:0;background:#2b2f33;font-family:"IBM Plex Sans",system-ui,sans-serif}}
    .bar{{position:fixed;top:0;left:0;right:0;height:46px;background:#1d2024;color:#e6e9ec;display:flex;align-items:center;gap:16px;padding:0 20px;font-size:14px;z-index:5;box-shadow:0 1px 0 #000}}
    .bar b{{font-weight:600}} .bar .m{{color:#9aa3ab}} .bar .tag{{margin-left:auto;font:600 11px/1 "IBM Plex Mono",monospace;letter-spacing:.08em;color:#9fd7c9;border:1px solid #3d6b60;padding:6px 8px;border-radius:3px}}
    #wrap{{position:absolute;top:46px;left:0;right:0;bottom:0;overflow:auto}} .pg{{width:860px;margin:22px auto;background:#fff;box-shadow:0 4px 22px rgba(0,0,0,.5)}} .pg img{{width:100%;display:block}}
    </style><div class="bar"><b>{html.escape(name)}</b><span class="m">PDF · {d.page_count} pages · {size / 1e6:.1f} MB</span><span class="m">opened from the browser's downloads</span><span class="tag">THE FILE AS DOWNLOADED</span></div>
    <div id="wrap">{body}</div>"""
    out = os.path.join(vdir, os.path.splitext(name)[0] + ".html"); open(out, "w").write(doc)
    return out


def xlsx_viewer(path, name):
    import openpyxl
    from openpyxl.utils import get_column_letter
    wb = openpyxl.load_workbook(path); ws = wb.active; vdir = os.path.join(OUT, "viewer"); os.makedirs(vdir, exist_ok=True)
    ncol = ws.max_column
    widths = [max(4.0, (ws.column_dimensions[get_column_letter(c)].width or 10)) for c in range(1, ncol + 1)]
    px = [int(min(w, 44) * 6.2) + 10 for w in widths]
    frow = int((ws.freeze_panes or "A1")[1:]) if ws.freeze_panes else 1
    rows = []
    for r in range(1, ws.max_row + 1):
        cells = []
        for c in range(1, ncol + 1):
            cell = ws.cell(r, c); v = cell.value
            st = []
            if cell.font is not None and cell.font.bold: st.append("font-weight:700")
            if cell.fill is not None and cell.fill.fgColor is not None and cell.fill.fill_type == "solid" and isinstance(cell.fill.fgColor.rgb, str) and cell.fill.fgColor.rgb not in ("00000000", "FFFFFFFF"):
                st.append(f"background:#{cell.fill.fgColor.rgb[-6:]}")
            if cell.font is not None and cell.font.color is not None and isinstance(cell.font.color.rgb, str) and cell.font.color.rgb not in ("FF000000",):
                st.append(f"color:#{cell.font.color.rgb[-6:]}")
            cells.append(f'<td style="{";".join(st)}">{html.escape("" if v is None else str(v))}</td>')
        cls = ' class="hd"' if r == frow - 1 else ""
        rows.append(f'<tr{cls}><th class="rn">{r}</th>{"".join(cells)}</tr>')
    cols = "".join(f'<col style="width:{w}px">' for w in [44] + px)
    head = "".join(f"<th>{get_column_letter(c)}</th>" for c in range(1, ncol + 1))
    size = os.path.getsize(path)
    doc = f"""<!doctype html><meta charset="utf-8"><title>{html.escape(name)}</title><style>
    html,body{{margin:0;background:#f3f3f3;font-family:Calibri,"Liberation Sans",Arial,sans-serif;font-size:13px;color:#1b1b1b}}
    .bar{{position:fixed;top:0;left:0;right:0;height:46px;background:#1e6b43;color:#fff;display:flex;align-items:center;gap:16px;padding:0 20px;font-size:14px;z-index:5}}
    .bar .m{{opacity:.85}} .bar .tag{{margin-left:auto;font:600 11px/1 "IBM Plex Mono",monospace;letter-spacing:.08em;border:1px solid rgba(255,255,255,.6);padding:6px 8px;border-radius:3px}}
    .fx{{position:fixed;top:46px;left:0;right:0;height:30px;background:#fff;border-bottom:1px solid #d4d4d4;display:flex;align-items:center;padding:0 12px;gap:10px;color:#555;z-index:4}}
    #wrap{{position:absolute;top:77px;left:0;right:0;bottom:34px;overflow:auto;background:#fff}}
    table{{border-collapse:collapse;table-layout:fixed}} td,th{{border:1px solid #dadada;padding:3px 6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;height:21px}}
    thead th{{position:sticky;top:0;background:#efefef;color:#555;font-weight:400;z-index:2}} th.rn{{background:#efefef;color:#555;font-weight:400;text-align:center;position:sticky;left:0;z-index:1}}
    tr.hd td{{border-bottom:2px solid #888}}
    .tabs{{position:fixed;bottom:0;left:0;right:0;height:34px;background:#efefef;border-top:1px solid #ccc;display:flex;align-items:stretch;padding-left:48px}}
    .tabs span{{padding:8px 18px;background:#fff;border:1px solid #ccc;border-top:0;color:#1e6b43;font-weight:700}}
    </style><div class="bar"><b>{html.escape(name)}</b><span class="m">Excel workbook · {size / 1e3:.0f} KB · opened from the browser's downloads</span><span class="tag">THE FILE AS DOWNLOADED</span></div>
    <div class="fx"><b>fx</b><span>{html.escape(str(ws.cell(1, 1).value or ''))}</span></div>
    <div id="wrap"><table><colgroup>{cols}</colgroup><thead><tr><th></th>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
    <div class="tabs"><span>{html.escape(ws.title)}</span></div>"""
    out = os.path.join(vdir, os.path.splitext(name)[0] + ".html"); open(out, "w").write(doc)
    return out


class Rec:
    def __init__(self, page, cdp):
        self.page, self.cdp = page, cdp
        self.frames, self.timeline, self.scenes, self.cx, self.cy = [], [], [], 700.0, 500.0
        self.t0 = None; self.n = 0; self.shots = 0; self.reached = not FROM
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
        await asyncio.to_thread(self._write, fn, ev["data"])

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
        t0 = time.time()
        for i, ch in enumerate(text):
            await self.page.keyboard.type(ch)
            w = t0 + secs * SLOW * (i + 1) / len(text) - time.time()
            if w > 0:
                await asyncio.sleep(w)

    async def bbox(self, js_el):
        return await self.page.evaluate(f"(() => {{ const el = {js_el}; if (!el) return null; const r = el.getBoundingClientRect(); return {{x: r.left, y: r.top, width: r.width, height: r.height}}; }})()")

    async def point(self, js_el, fx=0.5, fy=0.5, ms=900):
        b = await self.bbox(js_el)
        if b and (b["y"] < 64 or b["y"] + min(b["height"], 300) > H_CSS - 12):      # off screen: scroll it into view first
            await self.scroll_el(js_el, int(H_CSS * 0.38), 800)
            b = await self.bbox(js_el)
        if b:
            await self.move(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy, ms)
        else:
            print("  point: no element for", js_el[:90], flush=True)
        return b

    async def click(self, js_el, fx=0.5, fy=0.5, ms=900):
        b = await self.point(js_el, fx, fy, ms)
        if not b:
            return None
        await zz(0.15)
        await self.page.mouse.down(); await zz(0.07); await self.page.mouse.up()
        return b

    async def click_at(self, x, y, ms=900):
        await self.move(x, y, ms); await zz(0.15)
        await self.page.mouse.down(); await zz(0.07); await self.page.mouse.up()

    async def hl(self, js_el, pad=6):
        await self.page.evaluate(f"(() => {{ const el = {js_el}; if (!el) console.warn('hl: none'); window.__rec.hl(el || null, {pad}); }})()")

    async def hl2(self, js_el):
        await self.page.evaluate(f"(() => {{ const el = {js_el}; window.__rec.hl2(el || null); }})()")

    async def unhl(self):
        await self.page.evaluate("window.__rec && (window.__rec.hl(null), window.__rec.hl2(null))")

    async def scroll_el(self, js_el, offset=120, ms=1100):
        await self.page.evaluate(f"(async () => {{ const el = {js_el}; if (el) await window.__rec.scrollToEl(el, {offset}, {ms}); }})()")

    async def jump_top(self):
        await self.page.evaluate("(() => { const v = document.getElementById('view'); if (v) v.scrollTop = 0; document.scrollingElement.scrollTop = 0; })()")

    async def scroll_top(self, ms=900):
        await self.page.evaluate(f"(async () => {{ await window.__rec.scrollTo(0, {ms}); }})()")

    async def wait(self, sel, timeout=180):
        await self.page.wait_for_selector(sel, timeout=timeout * 1000)

    async def wait_js(self, js, timeout=180):
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if await self.page.evaluate(js):
                    return True
            except Exception:
                pass
            await asyncio.sleep(0.25)
        print("  wait_js timed out:", js[:100], flush=True)
        return False

    async def shot(self, tag):
        if DRY:
            self.shots += 1
            await self.page.screenshot(path=os.path.join(OUT, f"dry_{self.shots:03d}_{tag}.png"))

    async def restore_cursor(self):
        await self.page.mouse.move(self.cx, self.cy)

    async def spa(self, hash_, sel, settle=0.5, top=True):
        """Fade out, change route, wait for the view, back to the top, fade in."""
        await self.unhl()
        await self.page.evaluate("window.__rec.fade(true)"); await zz(0.5)
        await self.page.evaluate(f"location.hash = {json.dumps(hash_)}")
        await self.wait(sel)
        if top:
            await self.page.evaluate("(() => { const s = window.__rec.scroller(); s.scrollTop = 0; document.scrollingElement.scrollTop = 0; })()")
        await zz(settle)
        await self.page.evaluate("window.__rec.fade(false)"); await zz(0.4)
        await self.restore_cursor()

    async def goto(self, url, sel, settle=0.6):
        """A full page load (a file, a memo, the portal again) behind the fade."""
        await self.unhl()
        same = url.startswith(B)                                   # a portal page reads the flag; a file page fades in from ?fade=1
        await self.page.evaluate(f"window.__rec.fade(true); try {{ if ({'true' if same else 'false'}) sessionStorage.setItem('__fade', '1'); }} catch (e) {{}}"); await zz(0.5)
        await self.page.goto(url)
        await self.wait(sel)
        await zz(settle)
        await self.page.evaluate("window.__rec.fade(false)"); await zz(0.4)
        await self.restore_cursor()

    async def scene(self, sid, choreo):
        """Run the scene's choreography; each narration line starts when the choreography reaches it (cue), never
        before the line ahead of it has finished, so a slow response becomes a pause rather than a voice describing
        a screen that has not arrived. A chapter opens on its lower-third title first."""
        if ONLY and sid not in ONLY:
            return
        if not self.reached:                                        # a dry run of the later scenes only
            if sid != FROM:
                return
            self.reached = True
            await self.page.evaluate("window.__rec.card(null)")
        if ONLY and not getattr(self, "cleared", False) and sid not in ("ask", "preview"):
            self.cleared = True
            await self.page.evaluate("window.__rec.card(null)")
        sd = SCN[sid]
        lines = sd["lines"]
        start = time.time()
        ch = sd.get("chapter")
        print(f"scene {sid} at {(start - self.t0) / SLOW:.1f}s", flush=True)
        if ch:
            n = f"{ch[0]:02d} / {NCH:02d}" if isinstance(ch[0], int) else f"DEEP DIVE {ch[0]}"
            await self.page.evaluate(f"window.__rec.sec({json.dumps(SEC_HTML.format(n=n, t=html.escape(ch[1]), p=html.escape(ch[2])))})")

            async def drop():
                await asyncio.sleep(max(0.0, (LEAD_SEC - 0.7) * SLOW - (time.time() - start)))
                await self.page.evaluate("window.__rec.sec(null)")
            asyncio.ensure_future(drop())
        began = {}                                                  # line -> wall time it started
        free = [start + ((LEAD_SEC if ch else LEAD) - GAP) * SLOW]   # when the voice is next free

        async def begin(i):
            for j in range(len(began), i + 1):
                at = max(time.time(), free[0] + (GAP + lines[j].get("pre", 0.0)) * SLOW)
                w = at - time.time()
                if w > 0:
                    await asyncio.sleep(w)
                began[j] = at
                free[0] = at + DUR[(sid, j)] * SLOW
                self.timeline.append({"scene": sid, "i": j, "rel": (at - self.t0) / SLOW, "dur": DUR[(sid, j)], "cap": lines[j]["cap"]})

        async def cue(i, plus=0.0):
            if i not in began:
                await begin(i)
            w = began[i] + plus * SLOW - time.time()
            if w > 0:
                await asyncio.sleep(w)
        await choreo(cue)
        if len(began) < len(lines):
            await begin(len(lines) - 1)
        w = free[0] + TAIL * SLOW - time.time()
        if w > 0:
            await asyncio.sleep(w)
        self.scenes.append({"scene": sid, "part": sd.get("part", "main"), "start": (start - self.t0) / SLOW, "end": (time.time() - self.t0) / SLOW,
                            "chapter": ch, "tag": sd.get("tag")})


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
            for q in (Q1, Q2):
                await warm_hash("#/search/" + urllib.parse.quote(q), ".funnel")
                await page.click("#edgeCard summary"); await page.wait_for_selector("#edgeOut table", timeout=300000); await page.wait_for_timeout(600)
            await page.evaluate("""(async () => { const q = %s; const post = (p, b) => fetch(p, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(b)});
              await post('/api/search/explain', {text: q, county: 'Travis', apn: '0456080104'});
              await post('/api/search/scenarios', {text: q, variants: [{overrides: {acres_min: 1000}}]});
              await post('/api/search/scenarios', {text: q, variants: [{overrides: {flood_max_pct: 5}}]}); })()""" % json.dumps(Q2))
            for c, a in (A, C, X):
                await warm_hash(f"#/site/{c}/{a}?{STRAT_QS}", "#dslCard", 2500)
            await page.wait_for_selector("#geomBody table", timeout=300000); await page.wait_for_timeout(1500)
            await warm_hash("#/search/" + urllib.parse.quote(Q2), ".funnel")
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
            await r.type(Q1, 5.0)
            await zz(0.4)
            await page.keyboard.press("Enter")
            await r.wait(".funnel"); await zz(0.6)
            await r.shot("burnet_funnel")
            await cue(1, 0.1)
            await r.hl("document.querySelector('#view .chip.static').parentElement", 6)
            await r.point("document.querySelector('#view .chip.static').parentElement", 0.55, 0.5, 900)
            await r.shot("chips")
            await cue(2, 0.1)
            await r.hl("document.querySelector('.funnel')", 6)
            await r.point("document.querySelectorAll('.funnel .step')[1]", 0.3, 0.6, 900)
            await r.shot("zero")
            await cue(3, 0.1)
            await r.hl("document.getElementById('indexLine')", 8)
            await r.point("document.getElementById('indexLine')", 0.5, 0.7, 1000)
            b = await r.bbox("document.getElementById('indexLine')")
            note = ("<div class='h'>COVERAGE · FROM THE DATA AUDIT</div><b>142,582</b> parcels = <b>50,556</b> Burnet County, its full appraisal roll<br>"
                    "+ <b>92,026</b> tracts of 500+ acres in 252 other counties (TxGIO StratMap 2026)<br>"
                    "Donley County: not in TxGIO's parcel collection, so not covered.<br><span style='color:#9fb3bb'>253 of Texas's 254 counties.</span>")
            await E(f"window.__rec.note({json.dumps(note)}, {max(20, (b or {'x': 1100})['x'] + (b or {'width': 200})['width'] - 560)}, {(b or {'y': 20})['y'] + 46})")
            await r.shot("coverage")
            await cue(4, 0.0)
            await E("window.__rec.note(null)")
            await r.click("document.querySelector('#edgeCard summary')", 0.2, 0.5, 900)
            await r.wait("#edgeOut table"); await zz(0.5)
            await r.scroll_el("document.getElementById('edgeCard')", 140, 900)
            await r.hl("document.querySelector('#edgeOut tbody tr')", 4)
            await cue(4, 6.5)
            await r.hl2("[...document.querySelectorAll('#edgeOut tbody tr td')].pop()")
            await r.point("[...document.querySelectorAll('#edgeOut tbody tr td')].pop().querySelector('a')", -0.15, 0.5, 900)
            await r.shot("edge")
            await cue(5, 0.1)
            await r.unhl()
            await r.hl("window.__rec.find('#view p.warn', 'Nothing qualified')", 6)
        await r.scene("ask", ask)

        async def hill(cue):
            await r.unhl()
            await cue(0, 0.0)
            await r.click("document.getElementById('topQ')", 0.5, 0.5, 900)
            await page.keyboard.press("Control+A")
            await r.type(Q2, 4.2)
            await zz(0.3); await page.keyboard.press("Enter")
            await r.wait_js(f"document.querySelector('#view p b') && document.querySelector('#view p b').textContent === {json.dumps(Q2)} && !!document.querySelector('.funnel')")
            await page.evaluate("(() => { const s = window.__rec.scroller(); s.scrollTop = 0; })()")
            await zz(0.5)
            await r.hl("document.querySelector('#view .chip.static').parentElement", 6)
            await r.point("window.__rec.find('#view .chip.static', 'Hill Country')", 0.5, 0.5, 900)
            await r.shot("hc_chips")
            await cue(1, 0.0)
            await r.hl("document.querySelector('.funnel')", 6)
            await zz(1.6)
            await r.scroll_el("document.querySelector('#view h2')", 90, 1100)
            await r.hl("document.querySelector('#view .tbl table tbody tr')", 4)
            await r.point("document.querySelectorAll('#view .tbl table tbody tr')[0].querySelectorAll('td')[5]", 0.1, 0.3, 900)
            await r.shot("hc_rows")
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
            await r.spa("#/search/" + urllib.parse.quote(Q2), ".funnel", 0.8)
            await r.click("document.querySelector('#scenarioBox summary')", 0.2, 0.5, 900)
            await r.scroll_el("document.getElementById('scenarioBox')", 90, 800)
            await cue(0, 0.0)
            await r.click("document.querySelector('#scForm .sc[data-k=acres_min]')", 0.5, 0.5, 800)
            await page.keyboard.press("Control+A"); await r.type("1000", 0.6)
            await r.click("document.querySelector('#scForm button[type=submit]')", 0.5, 0.5, 700)
            await r.wait("#scOut table"); await zz(0.3)
            await r.hl("window.__rec.row('#scOut', 'Tier 1')", 4)
            await r.point("window.__rec.row('#scOut', 'Tier 1').querySelectorAll('td')[2]", 0.8, 0.5, 900)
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
            await r.hl("window.__rec.row('#scOut', 'Tier 1')", 4)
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
            await E("""(() => { const rows = [...(LAST.qualified_rows || []), ...(LAST.tier1 || [])]; const b = new maplibregl.LngLatBounds();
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
            await r.goto(B + "/#/search/" + urllib.parse.quote(Q2), ".funnel", 1.0)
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
            await r.spa("#/tasks", "#view h1", 0.6)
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
