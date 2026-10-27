#!/usr/bin/env python3
"""Write the film's two scripts from the screen and the property assets: film/film.json (what the stage draws, scene by
scene) and film/narration.json (what the captions say and the voice reads). Both come from the same numbers, so a
figure on screen and the sentence that states it cannot disagree.

    python3 platform/video/hcranch/film.py
"""
from __future__ import annotations
import io, json, math, os, re, sys
import shapely
from shapely.geometry import shape, LineString, Point
from num2words import num2words

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screen as S                                                 # noqa: E402

FILM = os.path.join(S.BUILD, "film")
ORDER = ["Burnet__B0713-0000-00103-000", "Blanco__26870000001323001", "Gillespie__A0511-0023-000000-00",
         "Hays__10-0368-0003-00000-8", "Real__A0-53-11-00002"]          # north to south
SLUG = {"Burnet": "bur", "Blanco": "bla", "Gillespie": "gil", "Hays": "hay", "Real": "rea"}
ORD = ["one", "two", "three", "four", "five"]


# ------------------------------------------------------------------ words for the voice
def w(n, dec=None):
    """A number in words as the films read them: no 'and', no commas; decimals as 'point'."""
    if n is None:
        return ""
    if dec is not None:
        n = round(float(n), dec)
        if dec == 0:
            n = int(n)
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    s = num2words(n)
    return s.replace(" and ", " ").replace(",", "")


def year(y):
    y = int(y)
    return num2words(y, to="year").replace(" and ", " ").replace(",", "") if y >= 2010 or y < 2000 else w(y)


def digits(apn):
    """An account number read digit by digit: '10-0368-0003' -> 'one zero, zero three six eight, zero zero zero three'."""
    D = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"}
    parts = []
    for grp in re.split(r"[-\s]+", apn):
        parts.append(" ".join(D.get(ch, ch.upper()) for ch in grp))
    return ", ".join(parts)


def f0(n):
    return f"{n:,.0f}"


def f1(n):
    return f"{n:,.1f}"


def road(name, sys_=None, speak=False):
    """TxDOT's route names as a reader writes them, or as the voice says them."""
    m = re.match(r"^(RM|FM|US|SH|IH|SL|RR|PR)0*(\d+)\s*$", name or "")
    if m:
        kind, num = m[1], int(m[2])
        if not speak:
            return {"IH": "I-", "RR": "RR "}.get(kind, kind + " ") + str(num)
        spoken = {"RM": "Ranch to Market Road", "RR": "Ranch Road", "FM": "Farm to Market Road", "US": "U S", "SH": "State Highway",
                  "IH": "Interstate", "SL": "State Loop", "PR": "Park Road"}[kind]
        return f"{spoken} {pair_words(num)}"
    t = (name or "").title()
    t = re.sub(r"\bRd\b", "Road", t); t = re.sub(r"\bMtn\b", "Mountain", t); t = re.sub(r"\bDr\b", "Drive", t); t = re.sub(r"\bTrl\b", "Trail", t)
    if speak:
        t = re.sub(r"County Road (\d+)", lambda m_: "County Road " + pair_words(int(m_[1])), t)
    return t


def pair_words(num):
    """Route numbers the way Texans say them: 2341 -> twenty-three forty-one, 281 -> two eighty-one, 962 -> nine sixty-two."""
    if num < 100:
        return w(num)
    s = str(num)
    if len(s) == 3:
        a, b = s[0], int(s[1:])
        return f"{w(int(a))} {'oh ' + w(b) if 0 < b < 10 else w(b) if b else 'hundred'}"
    if len(s) == 4:
        a, b = int(s[:2]), int(s[2:])
        return f"{w(a)} {'oh ' + w(b) if 0 < b < 10 else w(b) if b else 'hundred'}"
    return w(num)


def coop(name):
    raw = (name or "").strip()
    n = re.sub(r",?\s*Inc\.?$", "", raw, flags=re.I).strip()
    n = re.sub(r"\bElec\b", "Electric", n, flags=re.I)
    n = re.sub(r"\bCoop\b", "Cooperative", n, flags=re.I)
    n = re.sub(r"\bAssn\b", "Association", n, flags=re.I)
    return n.title() if raw.isupper() else n


def art(word):
    return "an" if (word or " ")[0].lower() in "aeiou" else "a"


def cap1(s):
    return s[:1].upper() + s[1:]


def kv_say(kv):
    return f"{w(kv)}-kilovolt" if kv else "transmission"


def gpm_cap(lg):
    if lg["form"] == "range" and lg.get("gpm_low") is not None:
        return f"{f0(lg['gpm_low'])} to {f0(lg['gpm_high'])} gallons a minute"
    pre = {"at least": "at least ", "approximate": "about "}.get(lg["form"], "")
    return f"{pre}{f0(lg['gpm'])} gallons a minute"


def gpm_say(lg):
    if lg["form"] == "range" and lg.get("gpm_low") is not None:
        return f"{w(lg['gpm_low'])} to {w(lg['gpm_high'])} gallons a minute"
    pre = {"at least": "at least ", "approximate": "about "}.get(lg["form"], "")
    return f"{pre}{w(lg['gpm'], 0)} gallons a minute"


TEST = {"Pump": "on a pumping test", "Jetted": "jetted while drilling", "Bailer": "on a bailer test", "Estimated": "the driller's estimate",
        "Unknown": "test not recorded", "Other": "on a test the report describes in words"}


def miles_cap(d):
    return "on the tract" if d == 0 else f"{d:.1f} miles"


def miles_say(d):
    if d == 0:
        return "on the tract"
    return f"{w(round(d, 1))} miles" if round(d, 1) != 1.0 else "one mile"


def L(cap, say, **kw):
    return {"cap": cap, "say": say, **kw}


# ------------------------------------------------------------------ geometry helpers
def creek_labels(d, poly):
    out = []
    for c in d["creeks_named"][:3]:
        pieces = []
        for ln in d["tract"]["creeks"]:
            if ln["name"] != c["name"]:
                continue
            g = LineString(ln["path"]).intersection(poly)
            pieces += [p for p in shapely.get_parts(g) if p.geom_type == "LineString"]
        if not pieces:
            continue
        best = max(pieces, key=lambda p: p.length)
        pt = best.interpolate(0.5, normalized=True)
        out.append({"name": c["name"], "x": round(pt.x), "y": round(pt.y)})
    return out


def poly_of(d):
    from shapely.geometry import Polygon
    return shapely.make_valid(shapely.union_all([Polygon(p[0], p[1:]) for p in d["tract"]["outline"]]))


def stage_assets():
    """The stage page beside the film's data: its HTML and script from here, IBM Plex from the portal, three.js r128."""
    import shutil
    os.makedirs(os.path.join(FILM, "fonts"), exist_ok=True)
    os.makedirs(os.path.join(FILM, "vendor"), exist_ok=True)
    for f in ("stage.html", "stage.js"):
        shutil.copy(os.path.join(HERE, f), os.path.join(FILM, f))
    fonts = os.path.join(S.REPO, "platform", "portal", "static", "fonts")
    for f in os.listdir(fonts):
        if f.endswith(".woff2"):
            shutil.copy(os.path.join(fonts, f), os.path.join(FILM, "fonts", f))
    three = os.path.join(FILM, "vendor", "three.min.js")
    if not os.path.exists(three):
        open(three, "wb").write(S.get("https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js", raw=True))


# ------------------------------------------------------------------ the search
def search_data(screen, featured):
    import csv, gzip
    rows = [r for r in screen if not r.get("error")]
    def pub(r):
        return sum(v["acres"] for k, v in (r.get("public_land") or {}).items() if k in ("Fee", "Easement", "Designation"))
    def creek(r):
        cr = (r.get("creeks") or {}).get("named") or []
        return cr[0]["mi"] if cr else 0
    tests = [lambda r: pub(r) <= 0.10 * r["outline"]["drawn_acres"],
             lambda r: creek(r) >= 0.5,
             lambda r: r["terrain"]["relief_ft"] >= 200,
             lambda r: r["terrain"]["buildable_ac"] >= 1000,
             lambda r: r["wells"]["within2"]["ge35"] >= 1 and r["wells"]["within5"]["ge35"] >= 10,
             lambda r: (r["power"].get("nearest_line") or {}).get("dist_mi", 99) <= 2]
    counts, alive = [], rows
    fail = {}
    for i, t in enumerate(tests):
        for r in alive:
            if not t(r):
                fail[(r["county"], r["apn"])] = i
        alive = [r for r in alive if t(r)]
        counts.append(len(alive))
    survivors = alive
    reports = set()
    for r in rows:
        reports |= {w_["report"] for w_ in r["wells"]["list"]}
    tracts = []
    for r in rows:
        x, y = S.TO_UTM.transform(*r["point"])
        key = f"{r['county']}__{r['apn']}"
        tracts.append({"x": round(x), "y": round(y), "fail": fail.get((r["county"], r["apn"])),
                       "n": (featured.index(key) + 1) if key in featured else None})
    # the funnel's last step: one per county, the five counties with the most 35 gpm reports within 2 miles
    for t in tracts:
        if t["fail"] is None and t["n"] is None:
            t["fail"] = len(tests)
    hc = set(S.HC)
    cg = json.load(open(os.path.join(S.REPO, "data", "boundaries", "tx_counties.geojson")))
    counties = []
    xs, ys = [t["x"] for t in tracts], [t["y"] for t in tracts]
    bb = [min(xs) - 30000, min(ys) - 30000, max(xs) + 30000, max(ys) + 30000]
    for f in cg["features"]:
        nm = (f["properties"].get("NAME") or f["properties"].get("name") or "").replace(" County", "")
        g = S.utm(shapely.make_valid(shape(f["geometry"]))).simplify(250)
        if not g.intersects(shapely.box(bb[0] - 60000, bb[1] - 60000, bb[2] + 60000, bb[3] + 60000)):
            continue
        rings = []
        for p in shapely.get_parts(g):
            if p.geom_type == "Polygon":
                rings.append([[[round(a), round(b)] for a, b in p.exterior.coords]])
        lp = g.representative_point()
        counties.append({"name": nm, "hc": nm in hc, "rings": rings, "lx": round(lp.x), "ly": round(lp.y)})
    hcb = shapely.union_all([S.utm(shapely.make_valid(shape(f["geometry"]))) for f in cg["features"]
                             if (f["properties"].get("NAME") or f["properties"].get("name") or "").replace(" County", "") in hc]).bounds
    sb = [hcb[0] - 70000, hcb[1] - 45000, hcb[2] + 70000, hcb[3] + 45000]
    hw = 2400; hh = int(hw * (sb[3] - sb[1]) / (sb[2] - sb[0]))
    from PIL import Image
    im = Image.open(io.BytesIO(S.get(S.DEM, {"bbox": f"{sb[0]},{sb[1]},{sb[2]},{sb[3]}", "bboxSR": 26914, "imageSR": 26914, "size": f"{hw},{hh}",
                                           "format": "jpg", "renderingRule": json.dumps({"rasterFunction": "Hillshade Multidirectional"}),
                                           "f": "image"}, raw=True, timeout=240))).convert("L")
    im.save(os.path.join(FILM, "data", "region_hill.jpg"), quality=86)
    return {"counts": counts, "reports": len(reports), "tracts": tracts, "counties": counties, "bbox": [round(v) for v in hcb],
            "hill": "data/region_hill.jpg", "hill_bbox": [round(v) for v in sb], "n_all": len(rows), "survivors": survivors}


# ------------------------------------------------------------------ one property
# ------------------------------------------------------------------ one property
def property_scenes(n, d, first):
    """(scene specs for the stage, narration scenes, facts for the side-by-side) for property n (1-based)."""
    c = d["county"]; s = SLUG[c]
    poly = poly_of(d)
    g = d["ground"]; ws = d["wells_stats"]; pw = d["power"]
    basis, drawn = d["basis"], d["drawn_acres"]
    acres = d["acres"] if basis == "legal" else drawn
    town = d["town"]
    fr = sorted(d["frontage"].items(), key=lambda kv: -kv[1])
    named = d["creeks_named"]
    lead = named[0]
    lead_name = "the Blanco River" if c == "Hays" else lead["name"]
    others = [x for x in named[1:4] if x["mi"] >= 0.25]
    scenes, narr = {}, []
    where_cap = f"{f1(town['dist_mi'])} miles {town['dir']} of {town['name']}"
    where_say = f"{w(town['dist_mi'], 1)} miles {town['dir']} of {town['name']}"

    # ---------------- fly: where it is
    if c == "Hays":
        fr_cap = "Fulton Ranch Road runs along and through it for about six miles"
        fr_say = fr_cap
        fr_panel = "Fulton Ranch Road runs along and through it for about 6 miles"
    elif fr and fr[0][1] >= 100:
        k0, v0 = fr[0]
        rn = road(k0)
        rn_s = road(k0, speak=True)
        bare = not re.search(r"\b(Road|Drive|Trail|Lane|Highway|Loop)\b|^(RM|FM|US|SH|I-|RR|PR) ", rn)
        rv = round(v0, -2) if v0 >= 1000 else round(v0, -1)
        fr_cap = f"with {f0(rv)} feet of frontage on {rn}{', a county road' if bare else ''}"
        fr_say = f"with {w(rv)} feet of frontage on {rn_s}{', a county road' if bare else ''}"
        fr_panel = f"{f0(rv)} ft of frontage on {rn} · TxDOT inventory"
    else:
        fr_cap = fr_say = "with no mapped public road along the boundary"
        fr_panel = "no mapped public road along the boundary"
    acres_cap = f"{f0(acres)} acres {'on the appraisal roll' if basis == 'legal' else 'by its drawn outline'}"
    acres_say = f"{w(round(acres))} acres {'on the appraisal roll' if basis == 'legal' else 'by its drawn outline'}"
    if c == "Hays":
        fly = [L(f"Property {n}, in {c} County: {acres_cap}, {where_cap}. {fr_cap}.",
                 f"Property {ORD[n - 1]}, in {c} County: {acres_say}, {where_say}. {fr_say}.")]
    else:
        fly = [L(f"Property {n}, in {c} County: {acres_cap}, {where_cap}, {fr_cap}.",
                 f"Property {ORD[n - 1]}, in {c} County: {acres_say}, {where_say}, {fr_say}.")]
    if c == "Blanco":
        fly.append(L(f"The roll records {f0(d['acres'])} acres; the district's drawn outline measures {f0(drawn)}, and the ground here is measured on the outline.",
                     f"The roll records {w(round(d['acres']))} acres; the district's drawn outline measures {w(round(drawn))}, and the ground here is measured on the outline."))
    if first:
        fly.append(L("The ground is USGS 3D elevation, its height stretched 1.6 times, under USDA's aerial photography; the cyan line is the district's outline.",
                     "The ground is U S G S three D elevation, its height stretched one point six times, under U S D A's aerial photography; the cyan line is the district's outline."))
    scenes[f"{s}_fly"] = {"kind": "fly", "prop": d["key"], "fadeIn": True,
                          "sec": {"n": f"PROPERTY {n} OF 5", "h": f"{c} County: {f0(acres)} acres on {lead_name}",
                                  "p": f"{where_cap} · appraisal account {d['apn']}"},
                          "cam": {"az0": -38, "az1": -8, "el0": 50, "el1": 37, "d0": 1.38, "d1": 1.08},
                          "panel": {"ph": f"PROPERTY {n} OF 5 · {c.upper()} COUNTY", "pt": f"Account {d['apn']}",
                                    "items": [{"k": 0, "l": "Acres", "v": f"{f0(acres)} <small>{'on the ' + str(d['tax_year']) + ' roll' if basis == 'legal' else 'drawn outline'}</small>",
                                               "s": f"the district's drawn outline: {f1(drawn)} acres"},
                                              {"k": 0, "f": .45, "l": "Where", "v": where_cap, "s": fr_panel}],
                                    "src": "TxGIO StratMap land parcels (2026 rolls) · TxDOT Roadway Inventory"}}
    narr.append({"id": f"{s}_fly", "chapter": [n + 1, f"{c} County · {f0(acres)} acres",
                                               f"{cap1(lead_name)} · {f0(g['relief_ft'])} ft of relief · {f0(g['buildable_ac'])} acres to build on"],
                 "tag": ["LIVE PUBLIC DATA", True], "lines": fly})

    # ---------------- land: creeks, hills, ground to build on
    if others:
        names = [x["name"] for x in others]
        tail_cap = ", with " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0])
        tail_say = tail_cap
    else:
        tail_cap = tail_say = ""
    land = [L(f"{cap1(lead_name)} runs through it for {f1(lead['mi'])} miles{tail_cap}.",
              f"{cap1(lead_name)} runs through it for {w(round(lead['mi'], 1))} miles{tail_say}."),
            L(f"The ground rises {f0(g['relief_ft'])} feet, from {f0(g['elev_min_ft'])} at the low ground to {f0(g['elev_max_ft'])} on the high.",
              f"The ground rises {w(g['relief_ft'])} feet, from {w(g['elev_min_ft'])} at the low ground to {w(g['elev_max_ft'])} on the high."),
            L(f"{f0(g['buildable_ac'])} acres lie under 15% grade and outside FEMA's 1% floodplain.",
              f"{cap1(w(g['buildable_ac']))} acres lie under fifteen percent grade and outside FEMA's one percent floodplain.")]
    if first:
        land.append(L("Grade comes from 10-metre cells and the floodplain from FEMA's map: a first measure, not a survey or a flood study.",
                      "Grade comes from ten-metre cells and the floodplain from FEMA's map: a first measure, not a survey or a flood study."))
    scenes[f"{s}_land"] = {"kind": "land", "prop": d["key"], "creekAt": 0, "reliefAt": 1, "switch2d": 2,
                           "cam": {"az0": -8, "az1": 22, "el0": 37, "el1": 31, "d0": 1.08, "d1": 0.94},
                           "creekLabels": creek_labels(d, poly),
                           "points": [{"x": g["high"][0], "y": g["high"][1], "t": "High ground", "s": f"{f0(g['elev_max_ft'])} ft"},
                                      {"x": g["low"][0], "y": g["low"][1], "t": "Low ground", "s": f"{f0(g['elev_min_ft'])} ft"}],
                           "panel": {"ph": "THE LAND", "pt": "Creeks, hills and ground to build on",
                                     "items": [{"k": 0, "l": "Creeks through it", "v": f"{lead_name.replace('the ', '')} <small>{f1(lead['mi'])} mi</small>",
                                                "s": ("also " + ", ".join(f"{x['name']} {f1(x['mi'])} mi" for x in others) + " · " if others else "") + "USGS NHD"},
                                               {"k": 1, "l": "Relief", "v": f"{f0(g['relief_ft'])} ft",
                                                "s": f"{f0(g['elev_min_ft'])} to {f0(g['elev_max_ft'])} ft · USGS 3DEP, 10 m"},
                                               {"k": 2, "l": "To build on", "v": f"{f0(g['buildable_ac'])} acres",
                                                "s": f"under 15% grade, outside FEMA's 1% floodplain · {f0(g['steep_ac'])} acres steeper · {f0(g['flood_ac'])} in the floodplain"}],
                                     "src": "USGS NHD flowlines · USGS 3DEP · FEMA National Flood Hazard Layer"}}
    narr.append({"id": f"{s}_land", "tag": ["LIVE PUBLIC DATA", True], "lines": land})

    # ---------------- water: the drillers' reports and three logs
    w2, w5, wt = ws["within2"], ws["within5"], ws["on_tract"]
    ontr = sorted([x for x in d["wells"] if x["on_tract"] and x["gpm"] is not None], key=lambda x: -x["gpm"])
    hundred_cap = f"; {f0(w2['ge100'])} report{'s' if w2['ge100'] == 1 else ''} 100 or more" if w2["ge100"] else ""
    hundred_say = f"; {w(w2['ge100'])} report{'s' if w2['ge100'] == 1 else ''} a hundred or more" if w2["ge100"] else ""
    wl = [L(f"Water. The state holds {f0(w5['reports'])} drillers' reports for supply wells within five miles of the boundary, and {f0(w2['reports'])} within two.",
            f"Water. The state holds {w(w5['reports'])} drillers' reports for supply wells within five miles of the boundary, and {w(w2['reports'])} within two."),
          L(f"{f0(w2['ge35'])} of those within two miles report 35 gallons a minute or more{hundred_cap}.",
            f"{cap1(w(w2['ge35']))} of those within two miles report thirty-five gallons a minute or more{hundred_say}.")]
    items = [{"k": 0, "l": "Supply-well reports", "v": f"{f0(w5['reports'])} <small>within 5 mi</small> · {f0(w2['reports'])} <small>within 2</small>",
              "s": "TWDB Submitted Drillers' Reports: domestic, irrigation, stock, public supply and industrial wells"},
             {"k": 1, "l": "35 gpm or more", "v": f"{f0(w2['ge35'])} <small>within 2 mi</small> · {f0(w5['ge35'])} <small>within 5</small>",
              "s": (f"{f0(w2['ge100'])} within 2 miles report 100 gpm or more · " if w2["ge100"] else "") + "as each driller reported it"}]
    if c == "Hays" and len(ontr) >= 2:
        wl.append(L(f"On the tract itself, two irrigation wells were pump-tested at {f0(ontr[0]['gpm'])} and {f0(ontr[1]['gpm'])} gallons a minute.",
                    f"On the tract itself, two irrigation wells were pump-tested at {w(ontr[0]['gpm'], 0)} and {w(ontr[1]['gpm'], 0)} gallons a minute."))
        items.append({"k": 2, "l": "On the tract", "v": f"{f0(wt['reports'])} reports", "s": f"pumping tests of {f0(ontr[0]['gpm'])} and {f0(ontr[1]['gpm'])} gpm, irrigation wells"})
    elif wt["ge35"]:
        wl.append(L(f"{f0(wt['reports'])} were drilled on the tract itself, {f0(wt['ge35'])} of them reporting 35 or more.",
                    f"{cap1(w(wt['reports']))} were drilled on the tract itself, {w(wt['ge35'])} of them reporting thirty-five or more."))
        items.append({"k": 2, "l": "On the tract", "v": f"{f0(wt['reports'])} reports", "s": f"{f0(wt['ge35'])} report 35 gpm or more; the best {f0(wt['max_gpm'])} gpm"})
    mark_k = len(wl)
    wl.append(L("Here are three of the drillers' logs, as they were filed.", "Here are three of the drillers' logs, as they were filed."))
    log_cues = []
    for i, lg in enumerate(d["logs"]):
        where_c = "on the tract" if lg["on_tract"] else f"{f1(lg['dist_mi'])} miles {lg['dir']}"
        where_s = "on the tract" if lg["on_tract"] else f"{miles_say(lg['dist_mi'])} {lg['dir']}"
        use = (lg["use"] or "").lower()
        yr = lg["completed"][:4] if lg.get("completed") else None
        depth = max([lg["depth_ft"] or 0] + [r["bottom_ft"] or 0 for r in lg["lithology"]])
        well_c = f"{art(use)} {use} well" if use else "a well"
        cap = (f"Well {i + 1}, {where_c}: {well_c}" + (f" from {yr}" if yr else "") + f", {f0(depth)} feet deep: {gpm_cap(lg)}, {TEST.get(lg['test'], lg['test'])}.")
        say = (f"Well {ORD[i]}, {where_s}: {well_c}" + (f" from {year(yr)}" if yr else "") + f", {w(round(depth))} feet deep: {gpm_say(lg)}, {TEST.get(lg['test'], lg['test'])}.")
        log_cues.append(len(wl))
        wl.append(L(cap, say))
    if first:
        wl.append(L("A driller's yield is one well on its test day, most often while it was being drilled: not a sustained rate, and not a promise for a new well.",
                    "A driller's yield is one well on its test day, most often while it was being drilled: not a sustained rate, and not a promise for a new well."))
    scenes[f"{s}_water"] = {"kind": "water", "prop": d["key"], "fadeIn": True, "markAt": mark_k, "logsAt": log_cues[0] if log_cues else 99,
                            "logCues": log_cues,
                            "panel": {"ph": "WATER", "pt": "What the drillers found around it", "items": items,
                                      "src": "TWDB Submitted Drillers' Reports · owner fields are never read"}}
    narr.append({"id": f"{s}_water", "tag": ["LIVE PUBLIC DATA", True], "lines": wl})

    # ---------------- power
    nl, ns = pw["nearest_line"], pw["nearest_sub"]
    crossing = [x for x in pw["crossing"] if x.get("inside_mi", 0) > 0.05]
    if crossing:
        kv = max((x["kv"] or 0) for x in crossing) or None
        inside = max(x["inside_mi"] for x in crossing)
        ln_cap = f"Power. A {kv} kV transmission line crosses the ranch for {f1(inside)} miles."
        ln_say = f"Power. A {kv_say(kv)} transmission line crosses the ranch for {w(round(inside, 1))} miles."
        line_v = f"crosses it <small>{kv} kV</small>"
        owner = next((coop(x["owner"]) for x in crossing if x.get("owner") and "NOT AVAILABLE" not in x["owner"]), None)
        line_s = (f"{owner} on the federal map · " if owner else "") + f"{f1(inside)} mi inside the outline · an easement to plan around"
    else:
        ln_cap = f"Power. A {nl['kv']} kV transmission line runs {f1(nl['dist_mi'])} miles from the boundary."
        ln_say = f"Power. A {kv_say(nl['kv'])} transmission line runs {w(round(nl['dist_mi'], 1))} miles from the boundary."
        line_v = f"{f1(nl['dist_mi'])} mi <small>{nl['kv']} kV</small>"
        owner = coop(nl["owner"]) if nl.get("owner") and "NOT AVAILABLE" not in nl["owner"] else None
        line_s = (f"{owner} on the federal map · " if owner else "") + "HIFLD transmission lines"
    sub_kv = ns.get("max_kv") if ns and (ns.get("max_kv") or 0) > 0 else None
    sub_kv_txt = ((f"{sub_kv}/{ns['min_kv']} kV" if ns.get("min_kv") and ns["min_kv"] > 0 and ns["min_kv"] != sub_kv else f"{sub_kv} kV") if sub_kv else None)
    sub_city = (ns.get("city") or "").title()
    sb_cap = f"The nearest substation is {f1(ns['dist_mi'])} miles away" + (f", near {sub_city}" if sub_city else "") + (f", at {sub_kv_txt}." if sub_kv_txt else ".")
    sb_say = (f"The nearest substation is {w(round(ns['dist_mi'], 1))} miles away" + (f", near {sub_city}" if sub_city else "")
              + (f", at {' over '.join(w(int(v)) for v in sub_kv_txt.replace(' kV', '').split('/'))} kilovolts." if sub_kv_txt else "."))
    coops = [coop(t["name"]) for t in pw["territory"]]
    short = [x.replace(" Electric Cooperative", "").replace(" Electric Cooperative Association", "") for x in coops]
    if len(coops) == 1:
        ct_cap = f"It lies in {coops[0]}'s territory on the federal map; the cooperative confirms service."
        ct_v = coops[0]
    else:
        lst = ", ".join(short[:-1]) + " and " + short[-1]
        ct_cap = f"{['', '', 'Two', 'Three', 'Four', 'Five'][min(len(coops), 5)]} electric cooperatives report territory here, {lst}; the one holding the certificate confirms service."
        ct_v = " · ".join(short)
    pl = [L(ln_cap, ln_say), L(sb_cap, sb_say), L(ct_cap, ct_cap)]
    if first:
        pl.append(L("The distribution lines a subdivision would draw from are not on any public map.",
                    "The distribution lines a subdivision would draw from are not on any public map."))
    vb = list(poly.bounds)
    pts = [nl["to"]] if nl and nl.get("to") else []
    if ns:
        pts.append([ns["x"], ns["y"]])
    for p in pts:
        vb = [min(vb[0], p[0]), min(vb[1], p[1]), max(vb[2], p[0]), max(vb[3], p[1])]
    m = 2200
    vb = [vb[0] - m, vb[1] - m, vb[2] + m, vb[3] + m]
    scenes[f"{s}_power"] = {"kind": "power", "prop": d["key"], "fadeIn": True, "lineAt": 0, "subAt": 1, "view": [round(v) for v in vb],
                            "panel": {"ph": "POWER", "pt": "The grid around it",
                                      "items": [{"k": 0, "l": "Transmission line", "v": line_v, "s": line_s},
                                                {"k": 1, "l": "Nearest substation", "v": f"{f1(ns['dist_mi'])} mi" + (f" <small>{sub_kv_txt}</small>" if sub_kv_txt else ""),
                                                 "s": (f"near {sub_city} · " if sub_city else "") + "HIFLD substations" + ("" if sub_kv_txt else " · voltage not recorded")},
                                                {"k": 2, "l": "Electric cooperative territory", "v": ct_v,
                                                 "s": "EIA-861 service territories · the certificate holder confirms service"}],
                                      "src": "HIFLD transmission lines and substations · EIA-861 retail service territories"}}
    narr.append({"id": f"{s}_power", "tag": ["LIVE PUBLIC DATA", True], "lines": pl})
    best = d["logs"][0] if d["logs"] else None
    facts = {"county": c, "apn": d["apn"], "acres": acres, "drawn": drawn, "town": where_cap, "creek": lead_name.replace("the ", ""), "creek_mi": lead["mi"],
             "relief": g["relief_ft"], "build": g["buildable_ac"], "w2": w2, "w5": w5, "wt": wt, "best": best,
             "line": (f"crosses it · {max((x['kv'] or 0) for x in crossing)} kV" if crossing else f"{f1(nl['dist_mi'])} mi · {nl['kv']} kV"),
             "sub": f"{f1(ns['dist_mi'])} mi" + (f" · {sub_kv_txt}" if sub_kv_txt else ""),
             "front": ("Fulton Ranch Rd runs through it" if c == "Hays" else (f"{f0(round(fr[0][1], -2) if fr[0][1] >= 1000 else round(fr[0][1], -1))} ft · {road(fr[0][0])}" if fr and fr[0][1] >= 100 else "—"))}
    return scenes, narr, facts


def main():
    screen = json.load(open(os.path.join(S.BUILD, "screen.json")))
    stage_assets()
    datas = [json.load(open(os.path.join(FILM, "data", k, "data.json"))) for k in ORDER]
    sd = search_data(screen, ORDER)
    counts = sd["counts"]
    n_all, reports = sd["n_all"], sd["reports"]
    # step reveals: (line, fraction of that line) — each step appears as the sentence reaches it
    steps = [{"label": "not public land or under a conservation easement", "note": "PAD-US 4.1: fee land and easements over a tenth of the tract", "count": counts[0], "k": 1, "f": 0.0},
             {"label": "a named creek or river through them", "note": "USGS NHD: half a mile or more inside the outline", "count": counts[1], "k": 1, "f": 0.22},
             {"label": "200 feet or more of relief", "note": "USGS 3DEP 10 m, inside the outline", "count": counts[2], "k": 1, "f": 0.48},
             {"label": "1,000 acres or more to build on", "note": "under 15% grade, outside FEMA's 1% floodplain", "count": counts[3], "k": 1, "f": 0.72},
             {"label": "strong wells nearby", "note": "a driller's report of 35 gpm or more within 2 miles, and ten within 5 (TWDB)", "count": counts[4], "k": 2, "f": 0.0},
             {"label": "a transmission line within 2 miles", "note": "HIFLD transmission lines", "count": counts[5], "k": 2, "f": 0.7},
             {"label": "in this film, one per county", "note": "the five counties whose best tract has the most 35 gpm reports within 2 miles", "count": 5, "k": 3, "f": 0.0}]
    s_lines = [L(f"The search takes every tract of 2,000 acres or more in sixteen Hill Country counties, {n_all} in all, and the {f0(reports)} drillers' reports for supply wells within five miles of them.",
                 f"The search takes every tract of two thousand acres or more in sixteen Hill Country counties, {w(n_all)} in all, and the {w(reports)} drillers' reports for supply wells within five miles of them."),
               L(f"{n_all - counts[0]} are public land or under an easement. {counts[1]} of the rest have a named creek through them; {counts[2]} of those rise 200 feet or more, and all {counts[3]} keep a thousand acres to build on.",
                 f"{cap1(w(n_all - counts[0]))} are public land or under an easement. {cap1(w(counts[1]))} of the rest have a named creek through them; {w(counts[2])} of those rise two hundred feet or more, and all {w(counts[3])} keep a thousand acres to build on."),
               L(f"{counts[4]} have strong wells nearby: a report of 35 gallons a minute or more within two miles, and ten within five. {counts[5]} have a transmission line within two miles.",
                 f"{cap1(w(counts[4]))} have strong wells nearby: a report of thirty-five gallons a minute or more within two miles, and ten within five. {cap1(w(counts[5]))} have a transmission line within two miles."),
               L("One per county, the five with the most strong wells within two miles are the ranches in this film. No score was read: the facts chose them.",
                 "One per county, the five with the most strong wells within two miles are the ranches in this film. No score was read: the facts chose them.")]
    film = {"props": [{"key": k, "n": i + 1} for i, k in enumerate(ORDER)],
            "search": {"bbox": sd["bbox"], "hill": sd["hill"], "hill_bbox": sd["hill_bbox"], "counties": sd["counties"], "tracts": sd["tracts"],
                       "steps": steps, "head": f"{n_all} tracts of 2,000 acres or more",
                       "headSub": f"in sixteen Hill Country counties · {reports:,} drillers' reports read within five miles"},
            "scenes": {}}
    narr = {"voice": "af_heart", "speed": 1.0, "title": "Acre AI: Hill Country ranches with creeks, hills, water and power", "chapters": 8,
            "order": {"main": []}, "scenes": []}
    film["scenes"]["open"] = {"kind": "card", "html": (
        "<div class='k'>ACRE <span>AI</span> · TEXAS HILL COUNTRY</div><h1>Five Hill Country ranches with creeks, hills, strong wells nearby and power close by</h1>"
        "<div class='rule'></div><p>Every tract of 2,000 acres or more in sixteen Hill Country counties, read against the drillers' logs, the creeks, the terrain "
        "and the grid.</p><div class='fine'>Public records and measurements, each with its source. No scores and no rankings. These ranches were found by facts; "
        "nothing here says any of them is for sale.</div>")}
    narr["scenes"].append({"id": "open", "band": "Acre AI · Texas Hill Country", "tag": ["PUBLIC RECORDS · NO SCORES", True], "lines": [
        L("This is Acre AI: five Hill Country ranches of two thousand acres or more, with creeks, real hills, ground to build on, strong water wells nearby and power close by.",
          "This is Acre A I: five Hill Country ranches of two thousand acres or more, with creeks, real hills, ground to build on, strong water wells nearby and power close by."),
        L("Every figure is a public record or a measurement, with its source. They were found by facts; nothing here says any of them is for sale.",
          "Every figure is a public record or a measurement, with its source. They were found by facts; nothing here says any of them is for sale.")]})
    film["scenes"]["search"] = {"kind": "search", "fadeIn": True}
    narr["scenes"].append({"id": "search", "chapter": [1, "The search", "Sixteen counties, 2,000 acres and up, read against the drillers' logs"],
                           "tag": ["LIVE PUBLIC DATA", True], "lines": s_lines})
    facts = []
    for i, d in enumerate(datas):
        sc, nr, fc = property_scenes(i + 1, d, first=(i == 0))
        film["scenes"].update(sc)
        narr["scenes"] += nr
        facts.append(fc)

    def cell(v, sub=None):
        return f"<td>{v}{f'<small>{sub}</small>' if sub else ''}</td>"
    rows = [("Acres", [cell(f0(f["acres"]), f"account {f['apn']}") for f in facts], 0, 0.0),
            ("Where", [cell(f["town"]) for f in facts], 0, 0.15),
            ("Creek through it", [cell(f["creek"], f"{f1(f['creek_mi'])} mi inside") for f in facts], 0, 0.3),
            ("Relief", [cell(f"{f0(f['relief'])} ft") for f in facts], 0, 0.42),
            ("To build on<small>under 15% grade, outside the 1% floodplain</small>", [cell(f"{f0(f['build'])} ac") for f in facts], 0, 0.54),
            ("35 gpm+ reports", [cell(f"{f0(f['w2']['ge35'])} within 2 mi", f"{f0(f['w5']['ge35'])} within 5 mi") for f in facts], 0, 0.66),
            ("Best log shown", [cell(gpm_cap(f["best"]).replace(" gallons a minute", " gpm"),
                                     f"{TEST.get(f['best']['test'], '')} · {'on the tract' if f['best']['on_tract'] else f1(f['best']['dist_mi']) + ' mi away'}") for f in facts], 0, 0.76),
            ("Transmission", [cell(f["line"]) for f in facts], 0, 0.86),
            ("Substation", [cell(f["sub"]) for f in facts], 0, 0.92),
            ("Road", [cell(f["front"]) for f in facts], 0, 0.97)]
    head = "<tr><th></th>" + "".join(f"<th>{i + 1}. {f['county']}</th>" for i, f in enumerate(facts)) + "</tr>"
    body = "".join(f"<tr data-k='{k}' data-f='{fr_}'><td>{lab}</td>{''.join(cs)}</tr>" for lab, cs, k, fr_ in rows)
    others = [r for r in sd["survivors"] if f"{r['county']}__{r['apn']}" not in ORDER]
    also = "; ".join(f"{r['county']} {r['apn']} ({f0(r['acres'])} ac, {r['creeks']['named'][0]['name']})" for r in others)
    film["scenes"]["compare"] = {"kind": "compare", "fadeIn": True, "html": (
        f"<h2>Side by side</h2><div class='rule'></div><table>{head}{body}</table>"
        f"<div class='fine' data-k='1'>Also through every step: {also}.</div>")}
    narr["scenes"].append({"id": "compare", "chapter": [7, "Side by side", "The same facts in the same order, and the tracts that also passed"],
                           "tag": ["LIVE PUBLIC DATA", True], "lines": [
        L("Side by side: the same facts, in the same order, for all five. There is no ranking.",
          "Side by side: the same facts, in the same order, for all five. There is no ranking."),
        L(f"Below them, the {len(others)} other tracts that passed every step of the search.",
          f"Below them, the {w(len(others))} other tracts that passed every step of the search.")]})
    film["scenes"]["limits"] = {"kind": "card", "html": (
        "<div class='k'>ACRE <span>AI</span> · WHAT THIS IS</div><h1>A first look at the ground, the water and the grid, with every source attached</h1><div class='rule'></div>"
        "<div class='cols'><div class='col'><b>What it shows</b><ul><li>Each tract's own outline, from the state's parcel layer and the 2026 rolls</li>"
        "<li>Creeks from USGS NHD; relief and grade from USGS 3DEP; the 1% floodplain from FEMA</li>"
        "<li>Drillers' reports from the Texas Water Development Board, each yield with its test</li>"
        "<li>Transmission lines and substations from HIFLD; cooperative territories from EIA-861; roads from TxDOT</li></ul></div>"
        "<div class='col u'><b>What it does not claim</b><ul><li>That any of these ranches is for sale, or at what price</li>"
        "<li>A survey, a title search, legal access or a flood study</li>"
        "<li>A sustained well yield: a driller's figure is one well on one test day</li>"
        "<li>Electric service: the cooperative confirms it with a will-serve letter</li></ul></div></div>")}
    narr["scenes"].append({"id": "limits", "chapter": [8, "What it is", "What the film shows, and what it does not claim"], "tag": ["SOURCES ON EVERY FIGURE", True], "lines": [
        L("This is the public record, measured, with its sources. It is not a listing, a price, a survey, a title search, or a promise about water or power.",
          "This is the public record, measured, with its sources. It is not a listing, a price, a survey, a title search, or a promise about water or power."),
        L("Before relying on any of it: title, survey and legal access, a test well with a hydrogeologist, and a will-serve letter from the cooperative.",
          "Before relying on any of it: title, survey and legal access, a test well with a hydrogeologist, and a will-serve letter from the cooperative.")]})
    film["scenes"]["close"] = {"kind": "card", "fadeOut": True, "html": (
        "<div class='k'>ACRE <span>AI</span></div><h1>Thank you for watching.</h1><div class='rule'></div>"
        f"<p>{n_all} tracts screened, {reports:,} drillers' reports read, five ranches shown, and every figure traced to its public source.</p>")}
    narr["scenes"].append({"id": "close", "band": "Acre AI", "tag": ["PUBLIC RECORDS · NO SCORES", True], "lines": [
        L("That is Acre AI: any Texas tract, read against the public record and measured on its own outline. Thank you for watching.",
          "That is Acre A I: any Texas tract, read against the public record and measured on its own outline. Thank you for watching.")]})
    narr["order"]["main"] = [s_["id"] for s_ in narr["scenes"]]
    json.dump(film, open(os.path.join(FILM, "film.json"), "w"))
    json.dump(narr, open(os.path.join(FILM, "narration.json"), "w"), indent=1)
    sel = {"rule": ("Facts only. Every tract of 2,000 acres or more (the roll's legal acreage, or the drawn outline where the roll has none) in the portal's "
                    "sixteen Hill Country counties, measured on its own outline: not public land or under a conservation easement over a tenth of it "
                    "(PAD-US 4.1); a named creek or river half a mile or more inside it (USGS NHD); 200 ft or more of relief (USGS 3DEP 10 m, the 0.5th to "
                    "99.5th percentile); 1,000 acres or more under 15% grade outside FEMA's 1% floodplain; a supply well within 2 miles whose driller "
                    "reported 35 gpm or more, and ten or more such reports within 5 miles (TWDB SDR); a transmission line within 2 miles (HIFLD). "
                    "One tract per county: in each county the tract with the most 35 gpm reports within 2 miles, and the five counties where that "
                    "count is highest. No score, rank or model output was read."),
           "counts": {"tracts": n_all, **{st["label"]: st["count"] for st in steps}}, "reports_read": reports,
           "featured": ORDER, "also_passed": [{"county": r["county"], "apn": r["apn"], "acres": r["acres"], "creek": r["creeks"]["named"][0]["name"]} for r in others]}
    json.dump(sel, open(os.path.join(FILM, "selection.json"), "w"), indent=1)
    json.dump(sel, open(os.path.join(HERE, "selection.json"), "w"), indent=1)
    json.dump(narr, open(os.path.join(HERE, "narration.json"), "w"), indent=1)
    n_lines = sum(len(s_["lines"]) for s_ in narr["scenes"])
    words = sum(len(l["say"].split()) for s_ in narr["scenes"] for l in s_["lines"])
    print(f"{len(narr['scenes'])} scenes, {n_lines} lines, {words} spoken words (~{words / 2.7 / 60:.1f} min of speech)")
    print("funnel", counts, "reports read", reports, "others passed", len(others))


if __name__ == "__main__":
    main()
