"""The screen recorder the films share: the in-page overlay (cursor, highlights, cards, lower-thirds, notes), the
CDP screencast writer, eased cursor moves and typing, scrolling, page transitions behind a fade, and the scene runner
that lays each narration line out from the measured TTS durations and cues the choreography to it.

A film's recorder calls configure() with its own settings (output dir, speed, viewport, audio and narration) and
then drives a Rec on a Playwright page. See demo/record.py and showcase/record.py."""
import asyncio, base64, html, json, math, os, time
import requests

# ------------------------------------------------------------------ settings a film's recorder supplies
OUT = "."; DRY = False; FROM = None; ONLY = set(); B = "http://127.0.0.1:8320"; SLOW = 2.0
W_CSS, H_CSS, DPR = 1707, 860, 1.5
DUR = {}; SCN = {}; NCH = 8
LEAD, GAP, TAIL = 0.6, 0.42, 0.5
LEAD_SEC = 3.8


def configure(**kw):
    """Set the recorder's settings from the film: OUT, DRY, FROM, ONLY, B, SLOW, W_CSS, H_CSS, DPR, DUR, SCN, NCH, LEAD, GAP, TAIL, LEAD_SEC."""
    unknown = set(kw) - {"OUT", "DRY", "FROM", "ONLY", "B", "SLOW", "W_CSS", "H_CSS", "DPR", "DUR", "SCN", "NCH", "LEAD", "GAP", "TAIL", "LEAD_SEC"}
    if unknown:
        raise ValueError(f"unknown recorder settings: {sorted(unknown)}")
    globals().update(kw)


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
  #__card .col{border-top:3px solid #3fb37f;padding:12px 0 0;background:none;border-radius:0;min-height:0;font-family:"IBM Plex Sans",sans-serif}#__card .col.u{border-top-color:#e3a21a}#__card .col.n{border-top-color:#6fb3bf}#__card .col.t{border-top-color:#6fb3bf}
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


