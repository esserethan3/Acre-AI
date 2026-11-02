#!/usr/bin/env python3
"""
roll_page — the "Where the Roll Is Moving" page from cad_local/.roll_map.json:
    python3 platform/bulk/roll_page.py OUT.html
A county choropleth (new accounts per 1,000 parcels, or the share of
continuing accounts that changed hands) over a heat layer of two-kilometre
cells, a county card on hover, and two tables: counties ranked, and the
hundred cells where the most accounts appeared since the earlier roll. Counts
only — no account, owner or acreage leaves the county files.
"""
from __future__ import annotations
import json, math, os, sys, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "cad_local", ".roll_map.json")
COUNTIES = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
CITIES = os.path.join(ROOT, "data", "overlays", "cities.geojson")
W, H = 916, 876
LAT0 = 31.0


def load_cities() -> list:
    out = []
    if not os.path.exists(CITIES):
        return out
    with open(CITIES, encoding="utf-8") as fh:
        for f in json.load(fh)["features"]:
            p = f.get("properties") or {}
            try:
                pop = float(p.get("POP2022") or 0)
            except (TypeError, ValueError):
                pop = 0
            if pop < 5000:
                continue
            g = f["geometry"]; rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            pts = [q for poly in rings for q in poly[0]]
            out.append((sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts), p.get("CITY_NM") or p.get("NAME") or p.get("name") or "", pop))
    return out


def near_city(lon, lat, cities):
    best = None
    for cx, cy, name, pop in cities:
        dx = (lon - cx) * 111.32 * math.cos(math.radians(lat)); dy = (lat - cy) * 110.54
        d = math.hypot(dx, dy)
        if best is None or d < best[0]:
            best = (d, name, dx, dy)
    if best is None:
        return ""
    d, name, dx, dy = best
    if d < 2.5:
        return f"in {name}"
    ang = (math.degrees(math.atan2(dx, dy)) + 360) % 360
    comp = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((ang + 22.5) // 45) % 8]
    return f"{d / 1.609:.0f} mi {comp} of {name}"


def main() -> None:
    out_path = sys.argv[1]
    with open(DATA, encoding="utf-8") as fh:
        d = json.load(fh)
    with open(COUNTIES, encoding="utf-8") as fh:
        cj = json.load(fh)
    xs, ys = [], []
    for f in cj["features"]:
        g = f["geometry"]; rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in rings:
            for x, y in poly[0]:
                xs.append(x); ys.append(y)
    kx = math.cos(math.radians(LAT0))
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sx = (W - 16) / ((x1 - x0) * kx); sy = (H - 16) / (y1 - y0); s = min(sx, sy)
    def P(lon, lat):
        return round(8 + (lon - x0) * kx * s, 1), round(8 + (y1 - lat) * s, 1)
    paths = []
    for f in cj["features"]:
        name = f["properties"]["name"]; g = f["geometry"]
        rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        dd = []
        for poly in rings:
            pts = [P(x, y) for x, y in poly[0]]
            if len(pts) > 400:                                   # thin only the long coastal and river rings; a five-point Panhandle square must keep its corners
                pts = pts[::2]
            dd.append("M" + " L".join(f"{x},{y}" for x, y in pts) + "Z")
        paths.append((name, "".join(dd)))
    counties = d["counties"]; cell = d["cell_deg"]
    rows = []
    for name, e in counties.items():
        if e.get("status") != "ok" or not e.get("parcels"):
            continue
        cont = max(e["parcels"] - e["new"], 1)
        rows.append({"n": name, "p": e["parcels"], "new": e["new"], "gone": e["gone"], "chg": e["owner_changed"], "prev": e["prev"],
                     "newk": round(1000.0 * e["new"] / e["parcels"], 1), "turn": round(100.0 * e["owner_changed"] / cont, 1)})
    incomparable = [(n, e.get("why") or "") for n, e in counties.items() if e.get("status") == "incomparable"]
    cities = load_cities()
    cells = sorted(d["cells"], key=lambda c: -c[3])
    hot = []
    for c in cells[:100]:
        lon, lat, n, new, chg, county = c
        hot.append({"lon": round(lon + cell / 2, 4), "lat": round(lat + cell / 2, 4), "n": n, "new": new, "chg": chg, "county": county,
                    "where": near_city(lon + cell / 2, lat + cell / 2, cities)})
    # the canvas layer: projected cell squares with the counts, compact
    cc = []
    for lon, lat, n, new, chg, county in cells:
        px, py = P(lon, lat + cell)
        cc.append([px, py, n, new, chg])
    px_cell = round(cell * kx * s, 2)
    tot_p = sum(r["p"] for r in rows); tot_new = sum(r["new"] for r in rows); tot_chg = sum(r["chg"] for r in rows); tot_gone = sum(r["gone"] for r in rows)
    prevs = sorted({r["prev"] for r in rows})
    today = datetime.date.today().strftime("%-d %B %Y")
    html = f"""<title>Where the Roll Is Moving</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Source+Sans+3:wght@400;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
:root{{--paper:#F5F6F2;--paper2:#EBEEE7;--ink:#1E2622;--ink2:#4A544E;--plat:#6B746E;--rule:#D5DAD3;--accent:#2E6A4E;--county:#FFFFFF;--cstroke:#B9C2BB;--hot:#B4432B;--warm:#D9A441;--display:"Fraunces",Georgia,serif;--body:"Source Sans 3","Segoe UI",Helvetica,Arial,sans-serif;--mono:"IBM Plex Mono",ui-monospace,Menlo,monospace}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--paper:#151A17;--paper2:#1E2521;--ink:#E8ECE7;--ink2:#B7C0BA;--plat:#8A948D;--rule:#2E3733;--accent:#7FBF9C;--county:#1B211E;--cstroke:#3A443E;--hot:#E58B73;--warm:#E2B75C}}}}
:root[data-theme="dark"]{{--paper:#151A17;--paper2:#1E2521;--ink:#E8ECE7;--ink2:#B7C0BA;--plat:#8A948D;--rule:#2E3733;--accent:#7FBF9C;--county:#1B211E;--cstroke:#3A443E;--hot:#E58B73;--warm:#E2B75C}}
body{{background:var(--paper);color:var(--ink);font-family:var(--body);font-size:16px;line-height:1.5;margin:0}}
.page{{max-width:1120px;margin:0 auto;padding:36px 20px 80px}}
.eyebrow{{font-family:var(--mono);font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--plat)}}
h1{{font-family:var(--display);font-weight:600;font-size:34px;line-height:1.1;margin:8px 0 8px;text-wrap:balance}}
.lede{{color:var(--ink2);max-width:70ch;margin:0 0 20px}}
.figs{{display:flex;gap:28px;flex-wrap:wrap;margin:0 0 18px;font-family:var(--mono);font-size:13px;color:var(--ink2)}} .figs b{{display:block;font-family:var(--display);font-size:26px;color:var(--ink);font-weight:600;line-height:1.1}}
.wrap{{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:20px;align-items:start}} @media (max-width:860px){{.wrap{{grid-template-columns:1fr}}}}
.mapbox{{background:var(--paper2);border:1px solid var(--rule);position:relative}} .mapbox svg{{display:block;width:100%;height:auto}} .mapbox canvas{{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none}}
.c{{stroke:var(--cstroke);stroke-width:.6;cursor:pointer;transition:stroke .1s}} .c.on{{stroke:var(--ink);stroke-width:1.6}}
.toggle{{display:flex;gap:0;margin:0 0 10px;border:1px solid var(--rule);width:max-content}} .toggle button{{font:600 13px var(--body);padding:6px 12px;border:0;background:var(--paper2);color:var(--ink2);cursor:pointer}} .toggle button[aria-pressed="true"]{{background:var(--ink);color:var(--paper)}} .toggle button:focus-visible{{outline:2px solid var(--accent);outline-offset:-2px}}
.card{{background:var(--paper2);border:1px solid var(--rule);padding:14px 16px;font-size:14.5px;min-height:200px}} .card h3{{font-family:var(--display);font-size:18px;margin:0 0 4px}} .card .k{{color:var(--plat);font-family:var(--mono);font-size:12px;letter-spacing:.06em;text-transform:uppercase}} .card p{{margin:6px 0}}
.legend{{margin-top:12px;font-size:13px}} .ramp{{height:12px;border:1px solid var(--rule);background:linear-gradient(90deg,var(--county),var(--warm),var(--hot))}} .legend .ends{{display:flex;justify-content:space-between;font-family:var(--mono);font-size:11.5px;color:var(--ink2)}}
.note{{font-size:13px;color:var(--ink2);margin-top:10px}} .num{{font-family:var(--mono);font-variant-numeric:tabular-nums;text-align:right}} .mono{{font-family:var(--mono);font-size:13px}}
.tablewrap{{overflow-x:auto;margin-top:12px}} table{{border-collapse:collapse;width:100%;font-size:14px;min-width:700px}}
th{{text-align:left;font-family:var(--mono);font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--plat);border-bottom:1px solid var(--ink);padding:6px 10px 6px 0;font-weight:500}} th.num{{text-align:right}}
td{{border-bottom:1px solid var(--rule);padding:6px 10px 6px 0;vertical-align:top}} tr[data-c]{{cursor:pointer}} tr.on td{{background:var(--paper2)}}
h2{{font-family:var(--display);font-weight:600;font-size:22px;margin:32px 0 4px}} .sub{{color:var(--ink2);font-size:14px;margin:0 0 6px;max-width:80ch}}
footer{{margin-top:36px;border-top:1px solid var(--rule);padding-top:12px;font-size:13px;color:var(--plat)}}
@media (prefers-reduced-motion:reduce){{.c{{transition:none}}}}
</style>
<div class="page">
<div class="eyebrow">Acre-AI · the appraisal roll between two StratMap vintages · {today}</div>
<h1>Where the Roll Is Moving</h1>
<p class="lede">Texas discloses no sale price, so the strongest public signal of a land market is what the appraisal roll gives up between two filings: accounts that appeared (plats being filed) and accounts whose owner changed (deeds moving). Every parcel in {len(rows)} counties was compared with the county's earlier StratMap roll ({", ".join(prevs)}). The map is the roll's fact, not sales — a death, a deed into a trust or a corrected spelling moves it as much as a closing does.</p>
<div class="figs"><div><b>{tot_p:,}</b>parcels compared</div><div><b>{tot_new:,}</b>new accounts</div><div><b>{tot_chg:,}</b>changed hands on the roll</div><div><b>{tot_gone:,}</b>accounts gone</div><div><b>{len(cc):,}</b>two-kilometre cells</div></div>
<div class="toggle" role="group" aria-label="Metric"><button id="bnew" aria-pressed="true">New accounts per 1,000</button><button id="bturn" aria-pressed="false">Share that changed hands</button></div>
<div class="wrap">
  <div class="mapbox"><svg id="map" viewBox="0 0 {W} {H}" role="img" aria-label="Texas counties shaded by roll movement">{"".join(f'<path class="c" data-c="{n}" d="{p}"><title>{n} County</title></path>' for n, p in paths)}</svg><canvas id="cells"></canvas></div>
  <div>
    <div class="card" id="card"><span class="k">County</span><h3>Hover a county</h3><p>The figures for each county appear here: parcels compared, new accounts, the share of continuing accounts that changed hands, accounts gone, and the earlier vintage. Click a table row to hold it.</p></div>
    <div class="legend"><div class="ramp"></div><div class="ends"><span id="l0">0</span><span id="lmid"></span><span id="l1"></span></div><div class="note" id="lnote">County shade: new accounts per 1,000 parcels. Dots: two-kilometre cells, darker where more accounts appeared; cells with fewer than five parcels are not drawn.</div></div>
    <p class="note">Counties without a shade are not yet compared, or their earlier file could not be compared honestly (listed below).</p>
  </div>
</div>
<h2>The hundred cells where the most accounts appeared</h2>
<p class="sub">Two-kilometre squares, ranked by accounts new on the roll since the county's earlier vintage; "changed hands" counts continuing accounts in the same square. Place is the nearest city or town of 5,000 by straight line.</p>
<div class="tablewrap"><table id="hot"><thead><tr><th>#</th><th>Where</th><th>County</th><th class="num">Parcels</th><th class="num">New</th><th class="num">Changed hands</th><th class="num">New share</th></tr></thead><tbody>
{"".join(f'<tr data-c="{h["county"]}" data-x="{h["lon"]}" data-y="{h["lat"]}"><td class="num">{i + 1}</td><td>{h["where"]}</td><td>{h["county"]}</td><td class="num">{h["n"]:,}</td><td class="num">{h["new"]:,}</td><td class="num">{h["chg"]:,}</td><td class="num">{100.0 * h["new"] / h["n"]:.0f}%</td></tr>' for i, h in enumerate(hot))}
</tbody></table></div>
<h2>Counties, ranked</h2>
<p class="sub">New accounts per thousand parcels, then the share of continuing accounts whose owner changed. A county at zero filed the same roll twice, which is no filing, not a still market.</p>
<div class="tablewrap"><table id="ct"><thead><tr><th>#</th><th>County</th><th class="num">Parcels</th><th class="num">New</th><th class="num">New / 1,000</th><th class="num">Changed hands</th><th class="num">Share</th><th class="num">Gone</th><th>Earlier roll</th></tr></thead><tbody>
{"".join(f'<tr data-c="{r["n"]}"><td class="num">{i + 1}</td><td>{r["n"]}</td><td class="num">{r["p"]:,}</td><td class="num">{r["new"]:,}</td><td class="num">{r["newk"]:g}</td><td class="num">{r["chg"]:,}</td><td class="num">{r["turn"]:g}%</td><td class="num">{r["gone"]:,}</td><td class="mono">{r["prev"]}</td></tr>' for i, r in enumerate(sorted(rows, key=lambda r: -r["newk"])))}
</tbody></table></div>
{('<h2>Not compared</h2><p class="sub">' + ' '.join(f'<b>{n}</b>: {w}.' for n, w in incomparable) + '</p>') if incomparable else ''}
<footer>Source: TxGIO StratMap parcel vintages, compared account by account by the roll pass (owner names normalised, compared and discarded; none leave the county files). Counts per two-kilometre cell and per county only. Cities: TxDOT city boundaries, 2022 population. Generated {today}.</footer>
</div>
<script>
const R={json.dumps({r["n"]: r for r in rows}, separators=(",", ":"))};
const C={json.dumps(cc, separators=(",", ":"))};const CELL={px_cell};
const svg=document.getElementById('map'),cv=document.getElementById('cells'),card=document.getElementById('card');
let metric='new',held=null;
const vals=n=>Object.values(R).map(r=>r[n]);
function q(a,p){{const s=[...a].sort((x,y)=>x-y);return s[Math.min(s.length-1,Math.floor(p*s.length))]||0}}
function mix(t){{const c=getComputedStyle(document.documentElement);const A=hex(c.getPropertyValue('--county')),B=hex(c.getPropertyValue('--warm')),D=hex(c.getPropertyValue('--hot'));const u=t<.5?[A,B,t*2]:[B,D,(t-.5)*2];return 'rgb('+u[0].map((v,i)=>Math.round(v+(u[1][i]-v)*u[2])).join(',')+')'}}
function hex(h){{h=h.trim().replace('#','');return [0,2,4].map(i=>parseInt(h.substr(i,2),16))}}
function paint(){{const key=metric==='new'?'newk':'turn';const top=q(vals(key),.95)||1;document.getElementById('l0').textContent='0';document.getElementById('lmid').textContent=(top/2).toFixed(metric==='new'?0:1)+(metric==='new'?'':'%');document.getElementById('l1').textContent=(metric==='new'?top.toFixed(0)+' per 1,000':top.toFixed(1)+'%')+' +';
document.getElementById('lnote').textContent=metric==='new'?'County shade: new accounts per 1,000 parcels. Dots: two-kilometre cells, darker where more accounts appeared; cells with fewer than five parcels are not drawn.':'County shade: share of continuing accounts whose owner changed on the roll. Dots: two-kilometre cells, darker where more accounts changed hands.';
for(const p of svg.querySelectorAll('.c')){{const r=R[p.dataset.c];p.style.fill=r?mix(Math.min(1,r[key]/top)):'var(--paper2)'}}drawCells()}}
function drawCells(){{const rect=svg.getBoundingClientRect(),dpr=window.devicePixelRatio||1;cv.width=rect.width*dpr;cv.height=rect.height*dpr;const g=cv.getContext('2d');g.setTransform(dpr,0,0,dpr,0,0);g.clearRect(0,0,rect.width,rect.height);const k=rect.width/{W};const idx=metric==='new'?3:4;const top=q(C.map(c=>c[idx]),.98)||1;const hot=getComputedStyle(document.documentElement).getPropertyValue('--hot').trim();const ink=getComputedStyle(document.documentElement).getPropertyValue('--ink').trim();
for(const c of C){{const v=c[idx];if(!v)continue;g.globalAlpha=Math.min(1,.15+.85*Math.sqrt(v/top));g.fillStyle=hot;g.fillRect(c[0]*k,c[1]*k,Math.max(1.2,CELL*k),Math.max(1.2,CELL*k))}}
g.globalAlpha=1;if(held&&held.x!==undefined){{const [px,py]=proj(held.x,held.y);g.strokeStyle=ink;g.lineWidth=1.5;g.beginPath();g.arc(px*k,py*k,7,0,Math.PI*2);g.stroke()}}}}
const BB={json.dumps([x0, x1, y0, y1])},KX={kx},S={s};
function proj(lon,lat){{return [8+(lon-BB[0])*KX*S,8+(BB[3]-lat)*S]}}
function show(name){{const r=R[name];if(!r){{card.innerHTML='<span class="k">County</span><h3>'+name+'</h3><p>Not compared yet, or the earlier file could not be compared honestly.</p>';return}}
card.innerHTML='<span class="k">County · earlier roll '+r.prev+'</span><h3>'+name+'</h3><p><b>'+r.p.toLocaleString()+'</b> parcels compared</p><p><b>'+r.new.toLocaleString()+'</b> new accounts — '+r.newk+' per 1,000</p><p><b>'+r.chg.toLocaleString()+'</b> changed hands on the roll — '+r.turn+'% of continuing accounts</p><p><b>'+r.gone.toLocaleString()+'</b> accounts gone</p>'}}
svg.addEventListener('mouseover',e=>{{const p=e.target.closest('.c');if(!p||held)return;show(p.dataset.c)}});
svg.addEventListener('click',e=>{{const p=e.target.closest('.c');if(!p)return;hold({{c:p.dataset.c}})}});
function hold(h){{held=h;for(const p of svg.querySelectorAll('.c.on'))p.classList.remove('on');for(const t of document.querySelectorAll('tr.on'))t.classList.remove('on');const p=svg.querySelector('.c[data-c="'+h.c+'"]');if(p)p.classList.add('on');show(h.c);drawCells()}}
for(const tr of document.querySelectorAll('tr[data-c]'))tr.addEventListener('click',()=>{{tr.classList.add('on');hold({{c:tr.dataset.c,x:tr.dataset.x?+tr.dataset.x:undefined,y:tr.dataset.y?+tr.dataset.y:undefined}});svg.scrollIntoView({{behavior:'smooth',block:'nearest'}})}});
document.getElementById('bnew').onclick=()=>{{metric='new';document.getElementById('bnew').setAttribute('aria-pressed','true');document.getElementById('bturn').setAttribute('aria-pressed','false');paint()}};
document.getElementById('bturn').onclick=()=>{{metric='turn';document.getElementById('bturn').setAttribute('aria-pressed','true');document.getElementById('bnew').setAttribute('aria-pressed','false');paint()}};
window.addEventListener('resize',drawCells);matchMedia('(prefers-color-scheme: dark)').addEventListener('change',paint);paint();
</script>
"""
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"{len(rows)} counties, {len(cc):,} cells, {len(hot)} hot cells -> {out_path} ({os.path.getsize(out_path) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
