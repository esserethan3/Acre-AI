#!/usr/bin/env python3
"""
film.py — the developer demonstration's scenes and narration, from one verified fact set.

    python3 film.py <build dir>

Reads the captured portal screens (capture.js: <shots>/*.png and shots.meta.json with each shot's marks), the document
crops (docs.py: <docs>/*.jpg and docs.meta.json), the portal's own payloads saved for the film (<api>/*.json), the
earlier Hill Country film's Burnet assets (<hc>/data.json, naip.jpg, hill.jpg, dem.bin) and the repository's data, and
writes into <build dir>:

  film.json        the stage's scene file: images, SVGs and every scene's panes, cameras, highlights and overlays
  narration.json   the script as captioned and as spoken, with chapters and the scene order
  facts.json       every figure the narration states, with where it comes from (the film's fact set)
  img/, data/, fonts/, vendor/, stage.html, stage.js   what the stage page loads

Paths come from the environment (ACRE_DD_SHOTS, ACRE_DD_DOCS, ACRE_DD_API, ACRE_DD_HC, ACRE_DD_MEMO); see README.md.
"""
from __future__ import annotations
import gzip, json, os, shutil, sys
from collections import Counter

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "ctx"))
sys.path.insert(0, os.path.join(ROOT, "platform", "portal"))
import visuals as V                                                           # noqa: E402
from speech import speak, spell_id                                            # noqa: E402

BUILD = os.path.abspath(sys.argv[1])
SHOTS = os.environ["ACRE_DD_SHOTS"]
DOCS = os.environ["ACRE_DD_DOCS"]
API = os.environ["ACRE_DD_API"]           # the portal payloads saved for the film (site, water desk, geometry, encumbrances)
HC = os.environ["ACRE_DD_HC"]             # the earlier film's Burnet data folder
MEMO = os.environ["ACRE_DD_MEMO"]         # the fact memo PDF exported from the portal
os.makedirs(os.path.join(BUILD, "img"), exist_ok=True)

APN = "B0713-0000-00103-000"
KEY = f"Burnet__{APN}"
SAY_APN = spell_id(APN)

# ------------------------------------------------------------------------------------------------ the fact set
shots_meta = json.load(open(os.path.join(SHOTS, "shots.meta.json")))
docs_meta = json.load(open(os.path.join(DOCS, "docs.meta.json")))
water = json.load(open(os.path.join(API, "burnet_water.json")))
site = json.load(open(os.path.join(API, "burnet_site.json")))
wells = water["wells"]
ws = water["summary"]
T = V.Tract(HC, API, ROOT)
pieces, gaps = T.piece_facts()

FACTS: dict = {}


def fact(key, value, source):
    FACTS[key] = {"value": value, "source": source}
    return value


lot = site["lot_scenarios"]
fact("roll_acres", 15452.0, "lot card walk: Recorded on the appraisal roll (StratMap LEGAL_AREA, 2026 roll)")
fact("outline_acres", 15461.5, "lot card walk: Mapped outline (StratMap), measured")
fact("screened_acres", 12895.1, "lot card walk / usable acreage card")
fact("taken_out_acres", round(15461.49 - 12895.11, 1), "outline minus screened, nothing in a floodway (lot card walk)")
fact("largest_piece_acres", 7604.0, "lot card walk: Largest connected piece, 1,279 pieces")
assert abs(lot["gross_acres"] - 15461.49) < 0.01 and abs(lot["net_acres"] - 12895.11) < 0.01
fact("pieces", [round(p["acres"]) for p in pieces], "the outline's three polygons (TxGIO StratMap 2026), measured in Texas Centric Albers")
fact("pieces_frontage_ft", [round(p["frontage_ft"]) for p in pieces], "boundary within 20 m of a TxDOT road centreline, per piece")
fact("gap_main_nw_m", round(gaps[0], 1), "shortest distance between the two largest pieces")
assert pieces[1]["frontage_ft"] == 0 and 4400 < pieces[1]["acres"] < 4600 and 150 < pieces[2]["acres"] < 175
fact("lcra_share", round(T.lcra_share, 3), "LCRA Water Quality Zone With Jurisdictions (LCRA service, retrieved 2026-08-26) on the outline, equal-area")
fact("lcra_acres", round(T.lcra_acres), "the same, in acres")
fact("dams", [(d["NAME"], d["HAZARD"], d["CONDITION"], d["YEAR"], d.get("STORAGE_AF")) for d in T.dams], "USACE National Inventory of Dams points inside the outline")
assert sum(1 for d in T.dams if d["HAZARD"] == "High" and d["CONDITION"] == "Poor" and str(d["YEAR"]) == "1951") == 3 and len(T.dams) == 4
# the water desk's own set (TWDB WellReports map service; SDR full download for tests and levels)
fact("supply_reports_2mi", ws["supply_wells"], "water desk: supply-well reports within 2 mi of the outline")
fact("supply_reports_on_tract", ws["on_tract"], "water desk")
fact("by_use", ws["by_use"], "water desk")
fact("median_yield_gpm", ws["median_yield_gpm"], "water desk: median of the first yield figure per report")
fact("with_yield", ws["with_yield"], "water desk")
assert ws["supply_wells"] == 533 and ws["on_tract"] == 9 and ws["by_use"]["Domestic"] == 507
det = [w for w in wells if w["detail"]]
tests = Counter(w["test"] for w in det)
fact("with_detail", len(det), "reports found in the SDR full download")
fact("tests", dict(tests), "SDR full download: the first test's kind per report")
assert len(det) == 505 and tests["Jetted"] == 244 and tests["Estimated"] == 176 and tests["Pump"] == 44
newer = Counter(w["completed"][:4] for w in wells if not w["detail"])
fact("without_detail_by_year", dict(newer), "reports on the map service but not yet in the full download")
assert set(newer) == {"2025", "2026"} and sum(newer.values()) == 28
hc_forms = {str(w["report"]): w.get("form") for w in T.d["wells"]}     # the earlier film's read of each report's yield form
on = sorted((w for w in wells if w["on_tract"]), key=lambda w: w["completed"] or "")
rep = next(w for w in wells if w["report"] == "650304")
assert rep["on_tract"] and rep["depth_ft"] == 495 and rep["level_ft"] == 162 and rep["yield_gpm"] == 50 and rep["test"] == "Jetted"
fact("report_650304", {k: rep[k] for k in ("use", "completed", "depth_ft", "level_ft", "yield_gpm", "test", "strata")}, "water desk row + TWDB report viewer")
injurious = [w for w in wells if w["injurious"]]
fact("injurious_reports", [(w["report"], w["completed"], w["dist_mi"]) for w in injurious], "water desk: InjuriousWaterQuality = Yes")
assert len(injurious) == 3

# the SDR technical records behind the pump tests and the water-bearing strata
sdr = {}
for c in ("Burnet", "Llano", "San_Saba", "Lampasas", "Williamson", "Travis", "Blanco"):
    p = os.path.join(ROOT, "data", "water", "sdr_tech", f"{c}.json.gz")
    if os.path.exists(p):
        sdr.update(json.load(gzip.open(p))["wells"])
pump = [next(t for t in sdr[w["report"]]["tests"] if t.get("type") == "Pump") for w in det if w["test"] == "Pump" and w["report"] in sdr]
hours = Counter(t.get("hours") for t in pump)
fact("pump_tests", {"n": len(pump), "hours": {str(k): v for k, v in hours.items()}, "zero_drawdown": sum(1 for t in pump if t.get("drawdown_ft") == 0)},
     "SDR full download: the pump test on each report")
assert len(pump) == 44 and max(h for h in hours if h) == 3.0 and min(h for h in hours if h) == 0.5 and FACTS["pump_tests"]["value"]["zero_drawdown"] == 35
PUMP_HOURS = ", ".join(f"{hours[h]} {w}" for h, w in ((1.0, "ran one hour"), (2.0, "two"), (0.5, "half an hour"), (3.0, "three"), (None, "no time given")) if hours[h])
assert sum(hours.values()) == len(pump) and PUMP_HOURS == "19 ran one hour, 14 two, 7 half an hour, 1 three, 3 no time given"
# the desk's "pumping tests" are the pump tests the driller wrote as one number; the yields chart shows how all 44 were written
assert sum(1 for w in wells if w["test"] == "Pump" and hc_forms.get(str(w["report"])) == "number") == ws["pump_tests"] == 39
strata = Counter()
for w in det:
    txt = " ".join((s.get("water") or "") for s in (sdr.get(w["report"]) or {}).get("strata") or []).lower()
    if "hickory" in txt:
        strata["Hickory"] += 1
    if any(x in txt for x in ("ellenburger", "ellenberger", "ellamburger")):
        strata["Ellenburger"] += 1
fact("strata_named", dict(strata), "SDR full download: reports whose water-bearing strata name the formation")
assert strata["Hickory"] == 115 and strata["Ellenburger"] == 92

# GWDB: levels and quality (the water evidence gathered for the film, from the portal's GWDB download)
wf = json.load(open(os.path.join(API, "water_Burnet.json")))          # dd/water_evidence.py's read of the GWDB download
lv = {l["well"]: l for l in wf["gwdb"]["levels"]}
q = wf["gwdb"]["quality"]
fact("levels", {k: {f: lv[k][f] for f in ("aquifer", "dist_mi", "first", "first_ft", "last", "last_ft")} for k in ("5705602", "5713311", "5706401", "5714604")},
     "TWDB Groundwater Database water levels (download of 2026-10-27)")
fact("tds_median_latest", q["tds"]["latest_per_well"]["median"], "GWDB within 5 mi: TDS, latest sample per well, 27 wells")
fact("hardness_median_latest", q["hardness"]["latest_per_well"]["median"], "GWDB within 5 mi")
assert q["tds"]["latest_per_well"]["n"] == 27 and round(q["tds"]["latest_per_well"]["median"]) == 399 and round(q["hardness"]["latest_per_well"]["median"]) == 369
fact("radium_5713310", {"ra226": 83.2, "ra228": 138.0, "tds": 3134.489, "chloride": 1800.0, "date": "2016-08-09", "dist_mi": 0.04},
     "GWDB well 5713310 (Hickory, public supply)")
fact("county_level_trend", "Ellenburger-San Saba: 18 wells with a fitted record, all falling, median 0.61 ft/yr", "site line aquifer_condition")
assert "18 falling and 0 rising" in site["sections"]["water"]["lines"]["aquifer_condition"]
assert "Ellenburger-San Saba 10,835 acre-ft/yr" in site["sections"]["water"]["lines"]["groundwater_planning"]
assert "in 48% of weeks" in site["sections"]["water"]["lines"]["drought"] and "53 weeks, 2011-03-22 to 2012-03-20" in site["sections"]["water"]["lines"]["drought"]

# the records campaign, as the product's own status module reads it
import recordstatus as rs                                                     # noqa: E402
sw = rs.statewide()
arch = rs.archive("Martin")
fact("tracker", sw, "records_requests/deeds/clerk_replies_tracker.csv (stages only), as of its last commit")
fact("martin_archive", arch, "data/records/martin summaries")
assert sw["counties"] == 254 and sw["by_stage"]["quoted"] == 157 and sw["delivered"] == ["Martin"]
mdocs = json.load(open(os.path.join(API, "martin_docs.json")))["instruments"]
fact("martin_matches", dict(Counter(r["match"] for r in mdocs)), "records desk documents list, Martin tract 00390-01001-00100-000000")
assert len(mdocs) == 132 and FACTS["martin_matches"]["value"] == {"NAME ONLY": 103, "EXACT": 28, "ABSTRACT": 1}

# ------------------------------------------------------------------------------------------------ images
IMAGES: dict = {}
CROP: dict = {}                 # an image cut on its left: the x it starts at in the capture (pane() shifts cameras and highlights)
SIDEBAR = 440                   # the portal's navigation column in a records-desk or compare capture (2× pixels): never content


def shot(name, h=None, src=None, x0=0):
    """A portal capture, cut to its top h pixels (the film never shows below) and from x0 on its left, as a JPEG beside the
    stage. Every rectangle in this file stays in the capture's own pixels; pane() moves them onto the cut picture."""
    im = Image.open(os.path.join(SHOTS, (src or name) + ".png")).convert("RGB")
    if (h and im.height > h) or x0:
        im = im.crop((x0, 0, im.width, min(im.height, h or im.height)))
    im.save(os.path.join(BUILD, "img", name + ".jpg"), quality=93)
    IMAGES[name] = {"src": f"img/{name}.jpg", "w": im.width, "h": im.height}
    if x0:
        CROP[name] = x0
    return name


def doc(name):
    im = Image.open(os.path.join(DOCS, name + ".jpg"))
    shutil.copy(os.path.join(DOCS, name + ".jpg"), os.path.join(BUILD, "img", name + ".jpg"))
    IMAGES[name] = {"src": f"img/{name}.jpg", "w": im.width, "h": im.height}
    return name


def memo_page(n, dpi=150):
    import pymupdf
    d = pymupdf.open(MEMO)
    pix = d[n - 1].get_pixmap(dpi=dpi)
    name = f"memo_p{n}"
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(os.path.join(BUILD, "img", name + ".jpg"), quality=92)
    IMAGES[name] = {"src": f"img/{name}.jpg", "w": pix.width, "h": pix.height}
    return name


def MK(name, k):
    r = (shots_meta[name].get("marks") or {}).get(k)
    if not r:
        raise SystemExit(f"{name}: no mark {k!r}")
    return r


def U(*rs):
    return [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)]


def pad(r, p=24):
    return [r[0] - p, r[1] - p, r[2] + p, r[3] + p]


def cam(r, k=None, f=0.0, p=30, d=None):
    """A camera keyframe on rectangle r ([x0, y0, x1, y1] in image pixels), padded; from the cue of line k."""
    x0, y0, x1, y1 = pad(r, p)
    c = {"r": [x0, y0, x1 - x0, y1 - y0]}
    if k is not None:
        c["k"], c["f"] = k, f
    if d:
        c["d"] = d
    return c


def full(name):
    x0 = CROP.get(name, 0)
    return [x0, 0, x0 + IMAGES[name]["w"], IMAGES[name]["h"]]


def hl(rects, k, f=0.0, kind="amber", spot=False, until=None):
    rects = rects if isinstance(rects[0], (list, tuple)) else [rects]
    h = {"k": k, "f": f, "rects": [list(map(round, r)) for r in rects], "kind": kind}
    if spot:
        h["spot"] = True
    if until is not None:
        h["until"] = until if isinstance(until, dict) else {"k": until}
    return h


def dochl(name, i, k, f=0.0, **kw):
    """The highlight docs.py located for phrase i of a document crop."""
    return hl(docs_meta[name]["highlights"][i]["rects"], k, f, **kw)


def pane(img, rect, cams=None, hls=None, show=None, hide=None, style=None, border=False):
    p = {"img": img, "rect": rect}
    dx = CROP.get(img, 0)
    if dx:                                          # capture pixels onto the picture cut on its left
        cams = [dict(c, r=[c["r"][0] - dx, *c["r"][1:]]) for c in cams or [{"r": [dx, 0, IMAGES[img]["w"], IMAGES[img]["h"]]}]]
        hls = [dict(h, rects=[[r[0] - dx, r[1], r[2] - dx, r[3]] for r in h["rects"]]) for h in hls or []]
    W, H = IMAGES[img]["w"], IMAGES[img]["h"]       # a camera or a highlight off the picture shows the wrong thing, or nothing
    for c in cams or []:
        x, y, w, h = c["r"]
        if x < -80 or y < -80 or x + w > W + 80 or y + h > H + 80:
            raise SystemExit(f"{img}: camera {c['r']} runs off the {W}x{H} picture")
    for h in hls or []:
        for r in h["rects"]:
            if r[0] < -4 or r[1] < -4 or r[2] > W + 4 or r[3] > H + 4:
                raise SystemExit(f"{img}: highlight {r} lies off the {W}x{H} picture")
    if cams:
        p["cams"] = cams
    if hls:
        p["hls"] = hls
    if show is not None:
        p["show"] = show if isinstance(show, dict) else {"k": show}
    if hide is not None:
        p["hide"] = hide if isinstance(hide, dict) else {"k": hide}
    if style:
        p["style"] = style
    if border:
        p["border"] = True
    return p


FULL = [40, 66, 1520, 684]                       # one picture, the stage's width
LEFT, RIGHT = [40, 66, 880, 684], [950, 66, 610, 684]


def src_doc(name):
    """A document's source line, on one line: a clerk's scan by its book and page, the state rule Burnet reprints by its section."""
    m = docs_meta[name]
    ref = m.get("page_ref") or ""
    if m.get("kind") == "scan":
        return f"Martin County Clerk · Official Public Records {ref} · the recorded scan, as the clerk's vendor delivered it"
    if "30 TAC" in m["source"]:
        return f"30 TAC ch. 230 (TCEQ), reprinted in Appendix G of the Burnet County Subdivision Regulations, read 2026-08-07 · {ref.replace('Appendix G: 30 TAC ', '')}"
    if name == "gi_amend":
        return "Gillespie County Subdivision Regulations, Exhibit 1 amendment effective December 23, 2024 (the county's posted copy, read October 27, 2026)"
    return f"{m['source']} · {ref}".strip(" ·")


# ------------------------------------------------------------------------------------------------ the scenes
SCENES: list = []
SVGS: dict = {}
PORTAL = "ACRE AI · PORTAL SCREEN, RECORDED 2026-10-27"


MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth", 10: "tenth", 11: "eleventh",
       12: "twelfth", 13: "thirteenth", 14: "fourteenth", 15: "fifteenth", 16: "sixteenth", 17: "seventeenth", 18: "eighteenth", 19: "nineteenth",
       20: "twentieth", 21: "twenty-first", 22: "twenty-second", 23: "twenty-third", 24: "twenty-fourth", 25: "twenty-fifth", 26: "twenty-sixth",
       27: "twenty-seventh", 28: "twenty-eighth", 29: "twenty-ninth", 30: "thirtieth", 31: "thirty-first"}
SPOKEN = [("State Highway 349", "State Highway three forty-nine"), ("TxDOT", "Tex dot"), ("10:34 in the morning", "ten thirty-four in the morning"), ("T&P", "T and P"),
          ("OPRs", "O P Rs"), ("LCRA", "L C R A"), ("CISD", "C I S D")]


def say_of(cap: str) -> str:
    """What the voice reads for a caption: dates as ordinals (July eighth), a few names spelled for the voice, then speech.speak."""
    import re
    s = re.sub(rf"\b({MONTHS}) (\d{{1,2}})\b", lambda m: f"{m.group(1)} {ORD[int(m.group(2))]}", cap)
    for a, b in SPOKEN:
        s = s.replace(a, b)
    return speak(s)


def L(cap, say=None, pre=0.0):
    d = {"cap": cap, "say": say or say_of(cap)}
    if pre:
        d["pre"] = pre
    return d


def scene(sid, kind, lines, chapter=None, band=None, btag=None, **spec):
    SCENES.append({"id": sid, "kind": kind, "lines": [x if isinstance(x, dict) else L(x) for x in lines], "chapter": chapter, "band": band,
                   "btag": btag, "spec": {"kind": kind, **spec}})


BURNET = ["BURNET COUNTY · PUBLIC RECORDS", True]
MARTIN = ["MARTIN COUNTY · A SEPARATE EXAMPLE", False]


def sec(n, h, p, to=6.5):
    return {"n": n, "h": h, "p": p, "from": 0.4, "to": to}


STEPS = ("Finding", "Document", "Passage", "Basis for the link", "What it means for a plan", "Still open")


def pattern(title, texts, cues, glow=None):
    """The records pattern for one instrument: finding, document, passage, basis for the link, implication, open question.
    A panel over the scene, summarising the instrument just shown; it is the film's summary, and its eyebrow says so. Texts
    are HTML (quotes in <q>, the kind of reading in <small>); cues are (line, fraction) per row."""
    rows = [{"h": h, "t": t, "k": k, "f": f, "cls": c} for h, t, (k, f), c in zip(STEPS, texts, cues, ("", "", "", "", "mean", "open"))]
    out = {"eyebrow": "The records pattern · a summary drawn for this film from the documents shown", "title": title, "k": cues[0][0], "f": cues[0][1], "rows": rows}
    if glow:
        out["glow"] = glow
    return out


PATTERN_SRC = "Summary drawn for this film from the instruments shown · Martin County clerk records, delivered October 2026"


# ---- open
scene("open", "card", [
    "This is Acre AI, for a developer weighing large Hill Country tracts for residential subdivision.",
    "One question runs through everything that follows: what could we develop here, what evidence supports it, what could constrain it, "
    "and what must we resolve before buying or committing to engineering?",
    "We take one Burnet County ranch through it in detail, then set it beside four others. Every figure carries its source; there are no scores, rankings or asking prices.",
], band="Acre AI · Residential land development", btag=["PUBLIC RECORDS · NO SCORES", True], fadeIn=True,
    html='<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:22px"></div>'
         '<h1 data-k="0">What could we develop here?</h1>'
         '<p class="q" data-k="1">What evidence supports it, what could constrain it, and what must we resolve before buying or committing to engineering?</p>'
         '<p data-k="2">One Burnet County ranch in detail, then four more side by side. Every figure with its source; no scores, rankings or asking prices.</p>'
         '<div class="fine" data-k="2">Product screens recorded from the running Acre AI portal on October 27, 2026. Public records and recorded documents are '
         'shown with their sources. Nothing here is a listing, an appraisal, a survey, a title opinion or legal advice.</div>')

# ---- 1 · the property
scene("c1_fly", "fly", [
    L(f"The ranch is Burnet County appraisal account {APN}, in the west of the county.",
      f"The ranch is Burnet County appraisal account {SAY_APN}, in the west of the county."),
    "This is the July 2022 federal aerial photograph over the national elevation model, with heights stretched 1.6 times so the hills read.",
    "Inside the outline the ground runs from 1,001 to 1,604 feet above sea level: 603 feet from lowest to highest.",
], chapter=[1, "The property", "Which tract, and what the record says"], btag=BURNET, fadeIn=True,
    prop=KEY, cam={"az0": -38, "az1": -4, "el0": 50, "el1": 35, "d0": 1.38, "d1": 1.04},
    sec=sec("01 · THE PROPERTY", "Which tract is this, and what does the record say?", f"Burnet County · appraisal account {APN}", 7.5),
    note=[{"t": "Aerial: USDA NAIP, flown 2022-07-18 (0.6 m)", "s": "terrain: USGS 3DEP 10 m · heights exaggerated 1.6× · drawn by Acre AI", "k": 0, "f": 0.3}],
    tag="DRAWN FROM PUBLIC DATA", tagCls="drawn", src="Outline: TxGIO StratMap land parcels (Burnet Appraisal District, 2026) · relief: lowest and highest 3DEP cell inside the outline")

shot("b_head")
shot("b_ident")
scene("c1_page", "img", [
    "The tract's page in Acre AI opens with the appraisal district's record: 15,452 acres on the 2026 roll, outside any city or its extraterritorial jurisdiction.",
    "The district's own mapped outline measures 15,461.5 acres, a tenth of a percent away; a survey settles the difference.",
    "The roll lists the owner as an entity. Acre AI keeps owner names off its screens, and the roll is a tax record, not a title search.",
    "In the parcel map's February 2024 edition this account measured 11,500.7 acres. How it grew is a question for the deeds and a survey.",
], btag=BURNET, tag=PORTAL,
    panes=[pane("b_head", [40, 70, 1520, 230], cams=[{"r": [0, 28, 1700, 258]}], hls=[hl(MK("b_head", "acres"), 0, .25)]),
           pane("b_ident", [40, 326, 1520, 246], hls=[hl(MK("b_ident", "acre"), 1, .1), hl(MK("b_ident", "owner"), 2, .1)])],
    calls=[{"at": [60, 598], "w": 720, "k": 1, "f": .3, "until": {"k": 3}, "small": "ACRE AI · THE DISTRICT'S OUTLINE, MEASURED",
            "text": "15,461.5 ac mapped against 15,452.0 ac on the roll: 0.1% apart — a survey settles it"},
           {"at": [60, 598], "w": 720, "k": 3, "f": .05, "small": "ACRE AI SITE LINE · STRATMAP PARCEL VINTAGES",
            "text": "since the 2024-02 roll: was 11,500.7 ac — StratMap vintages, not sales"},
           {"at": [820, 598], "w": 700, "k": 2, "f": .5, "cls": "q", "small": "SOURCE AND DATE",
            "text": "Burnet Appraisal District roll, tax year 2026, via TxGIO StratMap — a tax record, not a title search"}],
    src="Acre AI tract page · Burnet County B0713-0000-00103-000 · recorded 2026-10-27")

shot("b_rec")
shot("b_recover", h=1700, x0=SIDEBAR)
shot("b_recdesk", h=760, x0=SIDEBAR)
scene("c1_rec", "img", [
    "What was recorded against this land sits in the county clerk's real-property records. In Texas these are the Official Public Records, or OPRs: "
    "deeds, easements, restrictions, liens and releases. Older deed books and separate plat records can matter too.",
    "Burnet County's are not in Acre AI yet: the clerk has quoted a price, nothing has been bought, and the tract's records panel says so.",
    "The records desk already knows where they would land: the outline crosses 41 original land surveys, the abstracts older deeds describe land by.",
    "Once the county's index is loaded, each instrument naming one of them is matched here. Today the documents tab reads zero.",
    "So for this ranch, the deed, easements, plats, restrictions and liens stay open questions. "
    "Later, the same workflow runs on a Martin County tract whose records are in hand, kept clearly apart.",
], btag=BURNET, tag=PORTAL,
    panes=[pane("b_rec", [40, 120, 1520, 217], hls=[hl(MK("b_rec", "line"), 1, .15)], hide={"k": 2}),
           pane("b_recover", FULL, show={"k": 2}, hide={"k": 3, "f": .55},
                cams=[cam(full("b_recover")), cam([MK("b_recover", "title")[0], 456, MK("b_recover", "abstracts")[2], 1530], 2, 0, 10)],   # the map and the list's head: the list itself runs past the cut
                hls=[hl([1659, 468, 2508, 520], 2, .4)]),
           pane("b_recdesk", FULL, show={"k": 3, "f": .5}, cams=[cam([480, 120, 2520, 700])], hls=[hl(MK("b_recdesk", "msg"), 3, .7)])],
    src=[{"t": "Acre AI tract page · county clerk real-property records card"},
         {"t": "Acre AI records desk · surveys: Texas GLO original land surveys (via RRC) against the tract's outline", "k": 2},
         {"t": "Acre AI records desk · Documents tab · Burnet County: no clerk index loaded", "k": 3, "f": .5}])

# ---- 2 · the land
LAYERS_A = {"sfha": {"k": 0, "uk": 4}, "wet": {"k": 1, "uk": 4}, "steep": {"k": 2, "uk": 4}, "pipes": {"k": 3, "uk": 4},
            "excluded": 4, "net": 5, "largest": 6}
SVGS["map_screen"] = V.map_tract(T, f"data/{KEY}/naip.jpg", LAYERS_A, box=(520, 18, 1060, 772))
scene("c2_map", "svg", [
    "Acre AI measures the land on the outline itself. 292 acres lie in FEMA's 1% annual-chance floodplain, and none in a regulatory floodway, "
    "the zone that comes closest to a ban on building.",
    "62 acres are mapped wetland: an inventory from aerial imagery, not a field delineation.",
    "About 2,209 acres are steeper than a 15% grade, a screening line for costly cut and fill, not a rule.",
    "Four pipeline systems cross the tract for about 17 miles; at a typical 50-foot easement they take 87 acres. That width is an assumption: the recorded grants govern.",
    "Counting each acre once, the cautious screen takes out 2,566.4 acres, each a permit, cost or design question rather than a ban.",
    "That leaves 12,895.1 screened acres. Screened is not buildable: none of it is surveyed, engineered or approved.",
    "And it is not one piece: the screened ground falls into 1,279 pieces, the largest 7,604 acres.",
], chapter=[2, "The land", "What the ground allows, and what takes it away"], btag=BURNET,
    svg="map_screen", sec=sec("02 · THE LAND", "What does the ground allow?", "Measured on the tract's own outline"),
    tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    legend=[{"t": "<b>FEMA 1% floodplain</b> · 292 ac", "col": "rgba(77,195,255,.9)", "k": 0}, {"t": "<b>Mapped wetland</b> · 62 ac", "col": "rgba(72,230,140,.95)", "k": 1},
            {"t": "<b>Steeper than 15%</b> · 2,209 ac", "col": "rgba(255,182,72,.9)", "k": 2},
            {"t": "<b>Pipeline corridors</b> at a typical 50 ft · 87 ac", "col": "#ff5d6c", "k": 3},
            {"t": "<b>Taken out by the screen</b> · 2,566.4 ac", "col": "rgba(255,166,64,.5)", "border": "rgba(255,166,64,.95)", "k": 4},
            {"t": "<b>Screened acreage</b> · 12,895.1 ac", "col": "rgba(63,179,127,.75)", "k": 5},
            {"t": "<b>Largest connected piece</b> · 7,604 ac", "col": "rgba(140,255,200,.5)", "border": "#fff", "k": 6}],
    legendPos={"left": "22px", "bottom": "62px"},
    src="Drawn from the tract page's measures · outline TxGIO StratMap 2026 · FEMA NFHL · USFWS NWI · USGS 3DEP 10 m · RRC pipelines · NAIP 2022-07-18")

shot("b_geom", h=1760)
scene("c2_geom", "img", [
    "On the tract page the same measures sit in one table: each constraint with its source, its acres, and what it adds once overlaps are removed.",
    "Below it, each corridor subtracted is listed with its length and assumed width, for an engineer to check against its grant.",
], btag=BURNET, tag=PORTAL,
    panes=[pane("b_geom", FULL, cams=[cam(U(MK("b_geom", "head"), MK("b_geom", "tbl")), p=20), cam([0, 860, 2424, 1700], 1, .15)],
                hls=[hl(MK("b_geom", "r_screened"), 0, .5, until={"k": 1}), hl([38, 1080, 2386, 1560], 1, .4, kind="cyan")])],
    src="Acre AI tract page · Usable acreage card · measured 2026-10-27 on the district's outline")

SVGS["map_more"] = V.map_tract(T, f"data/{KEY}/naip.jpg", {"creeks": None, "dams": 0, "lcra": 2}, box=(520, 18, 1060, 772), dam_list_at=(40, 250))
scene("c2_more", "svg", [
    "Two more findings belong on any plan. Four dams in the national inventory sit inside the outline; three are rated high hazard and in poor condition, all built in 1951.",
    "High hazard describes what lies downstream if a dam fails, not how likely it is to fail. Who owns and maintains each dam goes to the engineer and the title review.",
    f"About {FACTS['lcra_acres']['value']:,} acres along the lake side, {FACTS['lcra_share']['value'] * 100:.1f}% of the outline, lie in the LCRA's water-quality zone. "
    "Acre AI holds that layer; the tract page does not show it yet.",
    "There, the LCRA's watershed ordinance requires its permit once development passes 10,000 square feet of impervious cover or disturbs an acre.",
], btag=BURNET, svg="map_more", tag="DRAWN BY ACRE AI FROM DATA IT HOLDS", tagCls="drawn",
    legend=[{"t": "<b>High-hazard dam</b> · NID", "col": "#ff6b5d", "k": 0}, {"t": "<b>Significant-hazard dam</b> · NID", "col": "#ffb648", "k": 0},
            {"t": "<b>LCRA water-quality zone</b> · held, not yet on the tract page", "col": "rgba(190,140,255,.45)", "border": "#cfa2ff", "k": 2}],
    legendPos={"left": "22px", "bottom": "62px"},
    src=[{"t": "USACE National Inventory of Dams (hazard: what lies downstream if a dam fails, not its odds) · USGS NHD creeks · aerial USDA NAIP 2022-07-18"},
         {"t": "LCRA Water Quality Zone With Jurisdictions (the LCRA's lookup service, retrieved 2026-08-26) · share measured equal-area on the outline", "k": 2}])

# ---- 3 · access
P0, P1, P2 = pieces
fr = T.frontage()
fx0, fy0, fx1, fy1 = fr.bounds
FA = V.Frame(T.bbox, (520, 18, 1060, 772))         # the access map's own frame: a label for the zoomed view sits beside the frontage
FMX, FMY = FA.x((fx0 + fx1) / 2), FA.y((fy0 + fy1) / 2)
ZOOM = [380, 380, 760, 385]
assert ZOOM[0] + 210 < FMX - 30 < ZOOM[0] + ZOOM[2] and ZOOM[1] + 20 < FMY - 60 < ZOOM[1] + ZOOM[3]
SVGS["map_access"] = V.map_tract(T, f"data/{KEY}/naip.jpg", {"front": 0, "pieces": 2}, box=(520, 18, 1060, 772),
                                 labels=[{"cue": {"k": 1, "f": .05, "uk": 2}, "x": FMX - 30, "y": FMY - 60, "text": "RM 2341 · 11,315 ft of boundary",
                                          "sub": "both sides of the road · centreline within 20 m", "to": ((fx0 + fx1) / 2, (fy0 + fy1) / 2), "anchor": "end",
                                          "border": "#ffe066", "size": 8.5},
                                         {"cue": {"k": 2}, "x": 400, "y": 560, "text": "RM 2341 · 11,315 ft of boundary", "sub": "both sides of the road · centreline within 20 m",
                                          "to": ((fx0 + fx1) / 2, (fy0 + fy1) / 2), "anchor": "end", "border": "#ffe066"},
                                         {"cue": {"k": 2}, "x": 1180, "y": 470, "text": f"about {round(P0['acres'], -1):,.0f} acres", "sub": "the main body",
                                          "to": T.pieces[0].representative_point().coords[0], "border": "#ffffff"},
                                         {"cue": {"k": 2, "f": .35}, "x": 300, "y": 190, "text": f"about {round(P1['acres'], -1):,.0f} acres", "sub": "meets no mapped road",
                                          "to": T.pieces[1].representative_point().coords[0], "anchor": "end", "border": "#ffe066"},
                                         {"cue": {"k": 2, "f": .2}, "x": 400, "y": 660, "text": f"{round(P2['acres']):,} acres", "sub": "by the lake, across RM 2341",
                                          "to": T.pieces[2].representative_point().coords[0], "anchor": "end", "border": "#ff9e8f"}])
scene("c3_access", "svg", [
    "Access next. The only mapped public road that meets the outline is RM 2341, at the south-west corner.",
    "It runs for about a mile between the main body and a separate 163-acre piece by the lake, so the outline meets it along 11,315 feet, counting both sides.",
    f"The appraisal outline is three pieces: about {round(P0['acres'], -1):,.0f} acres, {round(P1['acres'], -1):,.0f} and {round(P2['acres']):,}. "
    f"The two large pieces sit about 40 feet apart for almost four miles, and the {round(P1['acres'], -1):,.0f}-acre piece meets no mapped road at all.",
    "Whether that strip is a road, another parcel or a gap in the drawing is a question for the survey.",
    "A road on a map is not legal access. A state-road connection takes TxDOT's driveway permit, and reaching the inner pieces depends on rights only "
    "recorded documents show: easements, dedications, plats or road agreements.",
], chapter=[3, "Access", "Mapped roads, frontage, and what a map does not prove"], btag=BURNET,
    svg="map_access", cams=[{"r": [0, 0, 1600, 810]}, {"k": 0, "f": .2, "r": ZOOM, "d": 2.2}, {"k": 2, "r": [0, 0, 1600, 810], "d": 2.2}],
    sec=sec("03 · ACCESS", "How would you get in?", "Mapped roads, frontage, and what a map does not prove"),
    tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    src="Outline: TxGIO StratMap, Burnet AD 2026 (three polygons) · roads: TxDOT roadway inventory · frontage: boundary within 20 m of a centreline")

doc("bu_roads")
scene("c3_roads", "img", [
    "Streets inside a subdivision follow Burnet County's road standards: right-of-way from 50 feet for a local street to 100 feet for a minor arterial.",
    "The county counts ten one-way trips a day for a lot limited by plat note to one home. The five-acre scenario's 2,293 lots would make about 22,900, "
    "so the main roads would rise into the collector and arterial classes; a traffic study settles how.",
], btag=BURNET, tag="PUBLISHED RULE · BURNET COUNTY", tagCls="rule",
    panes=[pane("bu_roads", FULL, style="paper", cams=[cam(full("bu_roads"), p=10), cam([0, 125, 1323, 720], 0, .3, p=0), cam(full("bu_roads"), 1, .05, p=10)],
                hls=[dochl("bu_roads", 2, 0, .35, until={"k": 1}), dochl("bu_roads", 0, 1, .15), dochl("bu_roads", 1, 1, .2), hl([0, 125, 1323, 255], 1, .6, kind="cyan")])],
    src=src_doc("bu_roads"))

# ---- 4 · recorded documents: Martin County, apart
scene("c4_card", "card", [
    "To show how recorded documents change a decision, we switch to a different property in a different county, where the clerk's records are in hand.",
    "Nothing in this chapter applies to the Burnet ranch or any other Hill Country tract.",
], chapter=[4, "Recorded documents", "A separate example, where the clerk's records are in hand"], btag=MARTIN, fadeIn=True,
    html='<div class="eyebrow">04 · RECORDED DOCUMENTS · A SEPARATE EXAMPLE</div>'
         '<h2>Martin County: Section 1, Block 39, Township 1 South, T&amp;P RR Co. Survey, abstract 314</h2><div class="rule"></div>'
         '<p class="q" data-k="0">A different property in a different county, used only to show how recorded documents enter the decision.</p>'
         '<p data-k="1">Nothing in this chapter applies to the Burnet ranch or to any other Hill Country tract.</p>'
         '<div class="fine" data-k="1">Martin County\'s clerk records: delivered in October 2026 · index loaded · pages being machine-read · none checked by a person. '
         'Party names on recorded instruments are covered in this film; public bodies stay visible.</div>')

shot("m_over", h=1500, x0=SIDEBAR)
scene("c4_over", "img", [
    "This 640-acre tract is Section 1, Block 39, Township 1 South of the T&P Railroad survey, abstract 314.",
    "Its map shows State Highway 349 along the west side: a mapped road. The question is what was recorded about it.",
    "The records desk has 132 instruments indexed against the tract, sorted by kind.",
], btag=MARTIN, tag="SEPARATE EXAMPLE · MARTIN COUNTY · PORTAL SCREEN", tagCls="sep",
    panes=[pane("m_over", FULL, cams=[cam([480, 150, 2520, 1440]), cam([484, 460, 1560, 1360], 1, 0, 10), cam(U(MK("m_over", "title"), MK("m_over", "chips")), 2, 0, 20)],
                hls=[hl([570, 650, 690, 1440], 1, .35, kind="cyan"), hl(MK("m_over", "chips"), 2, .4)])],
    src="Acre AI records desk · Martin County 00390-01001-00100-000000 · basemap: USGS The National Map")

shot("m_docs", h=1300, x0=SIDEBAR)
shot("m_docs_ease", h=2140, x0=SIDEBAR)
scene("c4_docs", "img", [
    "Each is labeled by how it was matched: 28 name this exact section and block in their legal description, one names only the abstract, "
    "and 103 share only a party's name and could concern other land entirely.",
    "A name match is a lead, not a link, and an index row is not the document: the desk says which pages are in hand and read.",
    "Filter to easements and nine remain.",
    "Three are right-of-way deeds to the State of Texas, filed July 8, 1949, in Deed Records volume 56, naming this exact section.",
    "Another is a 2015 right-of-way dedication to the City of Midland, in Official Public Records volume 482.",
], btag=MARTIN, tag="SEPARATE EXAMPLE · MARTIN COUNTY · PORTAL SCREEN", tagCls="sep",
    panes=[pane("m_docs", FULL, hide={"k": 2}, cams=[cam([480, 420, 2520, 1290])],
                hls=[hl(MK("m_docs", "legend"), 0, .05), hl(MK("m_docs", "hide"), 0, .6, kind="cyan")]),
           pane("m_docs_ease", FULL, show={"k": 2}, cams=[cam([480, 420, 2520, 2120]), cam(U(MK("m_docs_ease", "r76"), MK("m_docs_ease", "r78")), 3, 0, 60),
                                                         cam(U(MK("m_docs_ease", "r170"), MK("m_docs_ease", "r192")), 4, 0, 40)],
                hls=[hl(MK("m_docs_ease", "chip"), 2, .3), hl(U(MK("m_docs_ease", "r76"), MK("m_docs_ease", "r78")), 3, .4, until={"k": 4}),
                     hl(MK("m_docs_ease", "r173"), 4, .3, kind="cyan")])],
    src=[{"t": "Acre AI records desk · Documents · Martin County clerk index, as delivered (party names covered for the film)"}])

shot("m_rowdeed", h=6300, x0=SIDEBAR)
shot("m_rowdeed2", h=3300, x0=SIDEBAR)
scene("c4_rowdeed", "img", [
    "The first 1949 deed, volume 56, page 343, came with the county's delivered archive and has been read by machine.",
    "Its page image is on the delivery's share drive, which this recording did not reach, so this is the machine transcription, labeled as such. The scan is the record.",
    "The landowners convey to the State of Texas, acting through the State Highway Commission, part of Section 1, Block 39, Township 1 South.",
    "Its first tract runs along the west line of Section 1, out to 60 feet from the centre line of the proposed highway: 5.41 acres, more or less, all in the present road.",
    "The basis for the link: the county's index names this section, block and survey, and so does the deed's own text.",
    "Acre AI still calls it a candidate: other appraisal accounts share the section, and the deed could fit any of them.",
    "The machine also makes mistakes a person must catch: it took December 5, 1929, the date of an earlier probate the deed cites, as the deed's own date.",
    "For the plan: a strip 41 to 48 feet wide along the west line, already in the road, went to the State in 1949. The frontage is a public highway, and the strip is the State's.",
    "Still open: whether today's outline already leaves the strip out, whether later deeds widened it, and where TxDOT will allow a driveway.",
], btag=MARTIN, tag="DELIVERED ARCHIVE · MACHINE TRANSCRIPTION · NOT REVIEWED", tagCls="sep",
    panes=[pane("m_rowdeed", FULL, hide={"k": 3}, cams=[cam([480, 150, 2520, 920]), cam(U(MK("m_rowdeed", "warn"), MK("m_rowdeed", "ph")), 1, 0, 20),
                                                      cam([1540, 2300, 2520, 3200], 2, 0, 20)],
                hls=[hl(MK("m_rowdeed", "head"), 0, .4, until={"k": 1}), hl(MK("m_rowdeed", "ph"), 1, .3, kind="cyan", until={"k": 2}),
                     hl(MK("m_rowdeed", "warn"), 1, .55, kind="red", until={"k": 2}),
                     hl(MK("m_rowdeed", "tx_title"), 2, .05), hl(MK("m_rowdeed", "tx_shc"), 2, .35), hl(MK("m_rowdeed", "tx_sec"), 2, .7)]),
           pane("m_rowdeed2", [441, 66, 718, 684], show={"k": 3}, hide={"k": 4}, cams=[cam([1540, 880, 2520, 1810])],   # the transcription column alone
                hls=[hl(MK("m_rowdeed2", "l_west"), 3, .15), hl(U(MK("m_rowdeed2", "l_par"), MK("m_rowdeed2", "l_proposed")), 3, .45),
                     hl(MK("m_rowdeed2", "l_541"), 3, .75)]),
           pane("m_rowdeed", FULL, show={"k": 4}, cams=[cam(U(MK("m_rowdeed", "index"), MK("m_rowdeed", "cand")), p=30),
                                                       cam([1560, 5560, 2520, 6160], 6, 0, 20)],
                hls=[hl(MK("m_rowdeed", "index"), 4, .15, until={"k": 6}), hl(MK("m_rowdeed", "cand"), 5, .1, kind="cyan", until={"k": 6}),
                     hl(MK("m_rowdeed", "f_date"), 6, .3, kind="red")])],
    pattern=pattern("1949 right-of-way deed to the State of Texas · Martin County Deed Records vol. 56, p. 343", [
        "State Highway 349 is mapped along the tract's west side.",
        "Right-of-way deed to the State of Texas, filed July 8, 1949 (the clerk's index)"
        "<small>in the county's delivered archive · read by machine · page image on the delivery's share drive, not opened here</small>",
        "<q>…along a line parallel to and 60 feet from the center line of proposed highway…</q> · <q>containing 5.41 acres, more or less, all in the present road.</q>"
        "<small>machine transcription of the scan, not reviewed</small>",
        "The index's legal description names Section 1, Block 39, T-1-S, T&amp;P (an exact match); the deed's text names the same section and block."
        "<small>still a candidate: other appraisal accounts share the section</small>",
        "A strip 41–48 ft wide along the west line, already in the road, went to the State in 1949: the frontage is a public highway, and the strip is the State's.",
        "Does today's appraisal outline already leave the strip out? Did later deeds widen it? Where will TxDOT allow a driveway?"],
        [(7, 0), (7, .08), (7, .16), (7, .24), (7, .4), (8, .05)]),
    src=[{"t": "Martin County Deed Records vol. 56, pp. 343–344 (index: filed 1949-07-08) · Acre AI delivered-archive view · machine reading, not reviewed"},
         {"t": PATTERN_SRC, "k": 7}])

shot("m_doc_p1", h=2260, x0=SIDEBAR)
doc("m_321")
doc("m_322")
doc("m_324")
doc("m_326")
scene("c4_dedication", "img", [
    "Now the 2015 dedication. Its scan is in hand, and the reader keeps the recorded scan, the machine's reading and Acre AI's summary apart.",
    "It dedicates right-of-way to the City of Midland for street, road, drainage and public utility purposes.",
    "It covers a 182.97-acre strip, the Preliminary Route, in this Section 1, Block 39 and in Section 6, Block 38 beside it.",
    "And it is conditional: within five years, the regional metropolitan planning organization was to study the route and fix the final one inside it.",
    "With no study in five years, the City must record a complete release when the landowner asks; once a final route is set, it must release the parts outside it.",
    "The exhibit ties the strip to earlier records, among them the 1949 deed in volume 56, page 343: the deed just read.",
    "The clerk's certificate gives the filing: December 30, 2015, Official Public Records volume 482, page 321.",
    "So up to 183 acres across this section and the next may be committed to a future road corridor, or released from it.",
    "Was a study, a final route or a release recorded since? Of the instruments the county's index places on this section through August 2026, none is indexed as either. "
    "A 2016 memorandum of agreement naming the section is still unread.",
], btag=MARTIN, tag="RECORDED SCAN · MARTIN COUNTY CLERK", tagCls="doc",
    panes=[pane("m_doc_p1", FULL, hide={"k": 1}, cams=[cam([480, 150, 2520, 1250])],
                hls=[hl(MK("m_doc_p1", "scan"), 0, .3, kind="cyan"), hl(MK("m_doc_p1", "needs"), 0, .55), hl(MK("m_doc_p1", "summary"), 0, .8, kind="green")]),
           pane("m_321", FULL, show={"k": 1}, hide={"k": 4}, style="paper",
                cams=[cam([200, 600, 2400, 2000]), cam([200, 2300, 2400, 2700], 2, 0, 0), cam([200, 2950, 2400, 3300], 3, 0, 0)],
                hls=[dochl("m_321", 0, 1, .1), dochl("m_321", 1, 1, .45), dochl("m_321", 2, 2, .15), dochl("m_321", 3, 2, .6), dochl("m_321", 4, 3, .3)]),
           pane("m_322", FULL, show={"k": 4}, hide={"k": 5}, style="paper", cams=[cam(full("m_322"), p=0)],
                hls=[dochl("m_322", 0, 4, .1), dochl("m_322", 1, 4, .55)]),
           pane("m_324", FULL, show={"k": 5}, hide={"k": 6}, style="paper", cams=[cam([150, 100, 2450, 1500])],
                hls=[dochl("m_324", 0, 5, .05), dochl("m_324", 2, 5, .45), dochl("m_324", 1, 5, .75, kind="cyan")]),
           pane("m_326", FULL, show={"k": 6}, style="paper", cams=[cam(full("m_326"), p=0)],
                hls=[dochl("m_326", 1, 6, .1), dochl("m_326", 4, 6, .2), dochl("m_326", 2, 6, .5), dochl("m_326", 5, 6, .6)])],
    pattern=pattern("2015 right-of-way dedication to the City of Midland · Martin County OPR vol. 482, p. 321", [
        "The records desk lists a 2015 right-of-way dedication against this section: an exact legal-description match.",
        "Right of Way Dedication, filed December 30, 2015, 10:34 a.m. (the clerk's certificate)"
        "<small>recorded scan in hand, as the clerk's vendor delivered it · party names covered</small>",
        "<q>for the use and benefit of the public for street, road, drainage and public utility purposes</q> · a 182.97-acre <q>Preliminary Route</q> · "
        "if no study within five years, <q>City shall, upon written request from Grantor, execute and record a complete release</q><small>the recorded scan</small>",
        "Its description names Section 1, Block 39, T-1-S, T&amp;P RR Co. Survey, and Section 6, Block 38; its exhibit cites the 1949 deed in vol. 56, p. 343.",
        "Up to 182.97 acres across two sections may be committed to a future road corridor, or released from it.",
        "Was a study, a final route or a release recorded? Of the instruments the delivered index places on this section (through August 2026), none is "
        "indexed as either; a 2016 memorandum of agreement naming it is unread. A title search confirms."],
        [(7, 0), (7, .08), (7, .16), (7, .24), (7, .45), (8, .05)]),
    src=[{"t": "Acre AI records desk · reader · Martin County OPR vol. 482, p. 321 (party names covered)"},
         {"t": src_doc("m_321"), "k": 1}, {"t": src_doc("m_322"), "k": 4}, {"t": src_doc("m_324"), "k": 5}, {"t": src_doc("m_326"), "k": 6},
         {"t": PATTERN_SRC, "k": 7}])

shot("m_docs_liens", h=1440, x0=SIDEBAR)
shot("m_rel_doc", h=2260, x0=SIDEBAR)
shot("m_docs_rel", x0=SIDEBAR)
doc("m_315")
scene("c4_liens", "img", [
    "Liens work the same way. The index lists five liens on this tract and sixteen releases.",
    "The one naming this exact section is a 2015 deed of trust, volume 437, page 241.",
    "One release is in hand: a partial release of lien, recorded the same day as the dedication, volume 482, page 315.",
    "The lender releases from that deed of trust only the land inside the Preliminary Route, and calls it a partial release.",
    "So this instrument released the route and nothing else. The index does list a later release of lien naming this section, filed in 2021, volume 822, page 378; "
    "that volume is in the delivery, but its pages have not been read.",
    "Until they are, whether the 2015 lien was released goes to the title company as a question, not a conclusion. Acre AI sharpens the question; it is not a title opinion.",
    "That is the pattern wherever records are held: a finding on the map, the document behind it, the passage that matters, the basis for the link, "
    "what it means for the plan, and the question still open.",
], btag=MARTIN, tag="SEPARATE EXAMPLE · MARTIN COUNTY", tagCls="sep",
    panes=[pane("m_docs_liens", FULL, hide={"k": 2}, cams=[cam([480, 420, 2520, 1430])],
                hls=[hl(MK("m_docs_liens", "chip"), 0, .3), hl(MK("m_docs_liens", "r171"), 1, .3)]),
           pane("m_rel_doc", FULL, show={"k": 2}, hide={"k": 3}, cams=[cam([480, 150, 2520, 1300])], hls=[hl(MK("m_rel_doc", "head"), 2, .4)]),
           pane("m_315", FULL, show={"k": 3}, hide={"k": 4}, style="paper", cams=[cam([150, 120, 2450, 760]), cam([150, 1100, 2450, 1340], 3, .45, 40)],
                hls=[dochl("m_315", 0, 3, .05), dochl("m_315", 1, 3, .3), dochl("m_315", 2, 3, .55), dochl("m_315", 3, 3, .8)]),
           pane("m_docs_rel", FULL, show={"k": 4}, cams=[cam([462, MK("m_docs_rel", "r188")[3] + 44 - 797, 2233, MK("m_docs_rel", "r188")[3] + 44], p=0)],   # the releases down to the list's end, above the copy-request bar
                hls=[hl(MK("m_docs_rel", "r172"), 4, .1), hl(MK("m_docs_rel", "r188"), 4, .35, kind="cyan")])],
    pattern=pattern("2015 deed of trust and its partial release · Martin County OPR vol. 437, p. 241 and vol. 482, p. 315", [
        "The index lists 5 liens and 16 releases against this tract; one deed of trust, filed in 2015, names this section.",
        "Partial Release of Lien, filed December 30, 2015<small>recorded scan in hand · names and amounts covered</small>",
        "<q>…hereby releases and discharges only the real property located within the Preliminary Route…</q> · <q>this is a PARTIAL RELEASE</q>"
        "<small>the recorded scan</small>",
        "It cites the lien <q>filed for record under Volume 437, Page 241</q>: the 2015 deed of trust, whose legal description names this section.",
        "By this instrument only the land inside the route left the deed of trust.",
        "A 2021 release of lien naming this section (vol. 822, p. 378) is in the delivery but not yet read: does it release this deed of trust? "
        "The title company confirms."],
        [(5, 0), (5, .08), (5, .16), (5, .24), (5, .4), (5, .6)], glow={"k": 6, "f": .2, "df": .12}),
    src=[{"t": "Acre AI records desk · Liens · Martin County clerk index"}, {"t": "Acre AI records desk · reader · OPR vol. 482, p. 315 (names and amounts covered)", "k": 2},
         {"t": src_doc("m_315"), "k": 3}, {"t": "Acre AI records desk · Releases · Martin County clerk index (party names covered for the film)", "k": 4},
         {"t": PATTERN_SRC, "k": 5}])

# ---- 5 · water
shot("b_waterdesk", h=1980, x0=SIDEBAR)
scene("c5_desk", "img", [
    "Back to the Burnet ranch, and the question that decides most Hill Country subdivisions: water.",
    "No water provider holds a certificated service area at the tract, so water would come from wells, or from a provider that would have to be found.",
    "Within two miles of the outline, the state's well-report map lists 533 drillers' reports for supply wells; nine are inside the outline.",
], chapter=[5, "Water", "Wells on record, the aquifers, the district's rules and the plat requirement"], btag=BURNET, tag=PORTAL,
    sec=sec("05 · WATER", "Is there water for homes, and on what terms?", "Wells on record, the aquifers, the district's rules and the plat requirement", 6.8),
    panes=[pane("b_waterdesk", FULL, cams=[cam([480, 150, 2520, 1720]), cam(U(MK("b_waterdesk", "t_water"), MK("b_waterdesk", "t_yield")), 1, 0, 40)],
                hls=[hl(U(MK("b_waterdesk", "t_water"), MK("b_waterdesk", "t_sewer")), 1, .2, until={"k": 2}), hl(MK("b_waterdesk", "t_wells"), 2, .3)])],
    src="Acre AI records desk · Water tab · PUC CCN layers · TWDB Submitted Drillers' Reports (WellReports map service)")

obs = [dict(lat=30.927222, lon=-98.406114, label="5705602 · Ellenburger", sub="state observation well · inside", layer="obs", off=(-70, -40)),
       dict(lat=30.870278, lon=-98.399722, label="5713311 · Hickory", sub="state test well · inside", layer="obs", off=(90, 60)),
       dict(lat=30.957500, lon=-98.336111, label="5706401 · Ellenburger", sub="0.65 mi out", layer="obs", off=(-60, -50)),
       dict(lat=30.862928, lon=-98.410533, label="5713310 · Hickory", sub="public supply · sampled 2016", layer="sample", flag="sample", off=(-90, 50))]
SVGS["map_wells"] = V.map_wells(T, f"data/{KEY}/hill.jpg", wells, obs, {"dots": 0, "on": 1, "report": 3})
scene("c5_map", "svg", [
    "Each dot is one report, placed by the driller's coordinates and counted inside or outside the outline by that point alone.",
    "507 are domestic wells, clustered in the subdivisions east and south of the ranch. The nine inside are ringed.",
    "505 reports carry the driller's test details in the state's full download; 28 filed in 2025 and 2026 are not in it yet.",
    "Open one of the nine: report 650304, a stock well finished in September 2023.",
], btag=BURNET, svg="map_wells", tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    legend=[{"t": "<b>Jetted</b> while drilling", "col": "#ffb648", "cls": "dot", "k": 0}, {"t": "<b>Driller's estimate</b>", "col": "#8fb3c9", "cls": "dot", "k": 0},
            {"t": "<b>Pump test</b>", "col": "#3fe08a", "cls": "dot", "k": 0}, {"t": "<b>Other or not stated</b>", "col": "#6f8790", "cls": "dot", "k": 0},
            {"t": "<b>Inside the outline</b> · ringed", "col": "transparent", "border": "#fff", "cls": "dot", "k": 1},
            {"t": "<b>Two miles</b> from the outline", "col": "transparent", "border": "#dfe8eb", "cls": "ln", "k": 0}],
    legendPos={"left": "22px", "bottom": "62px"},
    src="TWDB drillers' reports: 533 supply-well reports within 2 mi (WellReports map service; tests from the SDR download) · hillshade USGS 3DEP")

doc("tw_p1")
doc("tw_p2")
scene("c5_report", "img", [
    "This is the report as the Texas Water Development Board's viewer serves it, owner and driller covered. Acre AI's well table summarises this filing; this is the filing.",
    "Drilled with an air hammer to 495 feet, through limestone all the way down.",
    "Plastic casing to 415 feet, then a screen from 415 to 495, where water enters the well.",
    "The driller measured water standing 162 feet down, with no date recorded, and reported the yield as jetted at 50-plus gallons a minute.",
    "Jetted means air blown down the hole while drilling: the well made water that day. It is not a pumping test, 50-plus is a floor rather than a rate the well can hold, "
    "and no chemical analysis was made.",
], btag=BURNET, tag="STATE WELL REPORT · AS FILED · TWDB VIEWER", tagCls="doc",
    panes=[pane("tw_p1", LEFT, style="paper", cams=[cam([0, 0, 1439, 1100]), cam([0, 1100, 1439, 2335], 3, 0, 0)],
                hls=[dochl("tw_p1", 0, 0, .5), dochl("tw_p1", 1, 0, .8), dochl("tw_p1", 2, 1, .2), hl([30, 912, 480, 962], 1, .45), dochl("tw_p1", 3, 3, .2),
                     dochl("tw_p1", 4, 3, .6), hl([700, 2058, 1100, 2110], 4, .8)]),
           pane("tw_p2", RIGHT, style="paper", cams=[cam([0, 500, 1440, 1100])], show={"k": 1},
                hls=[dochl("tw_p2", 0, 1, .4), dochl("tw_p2", 1, 2, .3)])],
    src="TWDB State of Texas Well Report no. 650304 (submitted 2023-10-06), as TWDB's report viewer serves it · owner, driller and licence covered")

SVGS["chart_yields"] = V.chart_yields(wells, hc_forms, {"Jetted": 0, "Estimated": 0, "Pump": 0, "other": 1, "note": 1})
scene("c5_yields", "svg", [
    "Across the area most yields are of that kind: 244 jetted, 176 the driller's estimate, and 44 from a pump test.",
    "The typical figure is 15 gallons a minute. Each is one well on one day, not a sustained rate, and nearby yields are never added together into a supply for the tract.",
    "Even the pump tests are short: half an hour to three hours, and 35 of the 44 record no drawdown at all.",
], btag=BURNET, svg="chart_yields", tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    calls=[{"at": [1195, 392], "w": 345, "k": 2, "f": .1, "cls": "q", "small": "SDR · THE 44 PUMP TESTS",
            "text": PUMP_HOURS + f"; {FACTS['pump_tests']['value']['zero_drawdown']} record a drawdown of zero"}],
    src="TWDB Submitted Drillers' Reports within 2 mi of the outline: the first yield figure on each report, by the test the driller named (SDR full download)")

svg_period, period_stats = V.chart_period(wells, {"depth_ft0": 0, "depth_ft1": 0, "depth_ft2": (0, .45), "level_ft0": 1, "level_ft1": 1, "level_ft2": (1, .4)})
SVGS["chart_period"] = svg_period
fact("period_stats", period_stats, "water desk rows: depth from the map service, level while drilling from the SDR download")
assert round(period_stats["depth_ft 2001–2009"]["median"]) in (197, 198) and period_stats["depth_ft 2020–2026"]["median"] == 300
assert period_stats["level_ft 2001–2009"]["median"] == 50.5 and period_stats["level_ft 2020–2026"]["median"] == 210
scene("c5_period", "svg", [
    "Newer reports go deeper. The median well finished from 2001 to 2009 was about 200 feet deep; since 2020 it is 300.",
    "Water was found deeper while drilling, too: a median of about 50 feet then, 210 since 2020.",
    "These are different wells in different places, not a measured decline at any one well; for that, Acre AI reads the state's observation wells.",
], btag=BURNET, svg="chart_period", tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    src="TWDB Submitted Drillers' Reports within 2 mi: borehole depth (map service, 533 reports) and depth to water while drilling (SDR download, 278 reports)")

shot("b_water")
scene("c5_aquifer", "img", [
    "The ranch sits outside every major aquifer. Its water comes from minor ones: the Ellenburger-San Saba limestone, and the Hickory sandstone, deeper here.",
    "Where drillers named the water-bearing formation, 115 reports name the Hickory and 92 the Ellenburger.",
    "The Central Texas Groundwater Conservation District permits wells here, and its rules cap an operating permit.",
], btag=BURNET, tag=PORTAL,
    panes=[pane("b_water", FULL, cams=[cam(full("b_water"), p=10)],
                hls=[hl(MK("b_water", "aq"), 0, .2), hl(MK("b_water", "gcd"), 2, .1), hl(MK("b_water", "cap"), 2, .45)])],
    calls=[{"at": [1010, 652], "w": 520, "k": 1, "f": .05, "small": "DRILLERS' WORDS · 505 SDR RECORDS", "text": "water-bearing strata naming the Hickory: 115 reports · the Ellenburger: 92"}],
    src="Acre AI tract page · Water card · TWDB aquifers and groundwater district boundaries · CTGCD rules as revised 2026-08-25")

lvs = [dict(key="a", series=lv["5705602"]["series"], col="#5fd3e6", label="5705602 · Ellenburger", sub="monitor well · inside the outline", ly=268),
       dict(key="b", series=lv["5713311"]["series"], col="#3fe08a", label="5713311 · Hickory", sub="test well, 450 ft · inside", ly=180),
       dict(key="c", series=lv["5706401"]["series"], col="#ffb648", label="5706401 · Ellenburger", sub="domestic · 0.65 mi out", ly=470),
       dict(key="d", series=lv["5714604"]["series"], col="#ff6b5d", label="5714604 · Hickory", sub="domestic, recorder · 4.25 mi", ly=640)]
SVGS["chart_levels"] = V.chart_levels(lvs, {"a": 0, "b": 1, "c": 2, "d": 2})
scene("c5_levels", "svg", [
    "Two of the state's observation wells are inside the outline. At the Ellenburger well, water stood about 22 feet down in 2014 and 30 feet at the last reading, in February 2026.",
    "At the Hickory test well it stands within about two feet of the surface.",
    "Nearby wells swing tens of feet between wet and dry years, so a change between two dates depends on the dates chosen.",
    "Across the county, all 18 Ellenburger wells with a fitted record are falling, by a median of about seven inches a year: what the wells measured, not a permit, a yield or a forecast.",
    "The regional planning figure for county-wide pumping, the modeled available groundwater, is 10,835 acre-feet a year from the Ellenburger-San Saba and 3,415 from the Hickory: "
    "county totals, not an allocation to this ranch.",
], btag=BURNET, svg="chart_levels", tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    calls=[{"at": [200, 262], "w": 530, "k": 3, "f": .05, "small": "ACRE AI · AQUIFER CONDITION, BURNET COUNTY", "text": "Ellenburger-San Saba: 18 wells, 18 falling, median 0.61 ft a year (TWDB levels, 1996–2026)"},
           {"at": [750, 262], "w": 530, "k": 4, "f": .05, "cls": "q", "small": "TWDB 2021 JOINT PLANNING · GMA 8", "text": "modeled available groundwater, Burnet County: 10,835 acre-ft/yr Ellenburger-San Saba · 3,415 Hickory"}],
    src="TWDB Groundwater Database levels (download 2026-10-27): wells 5705602, 5713311, 5706401, 5714604 · trend: the tract page's aquifer line")

QUAL = ('<div class="eyebrow">WATER QUALITY · TWDB GROUNDWATER DATABASE · WITHIN 5 MILES</div><h2>What the laboratory samples show</h2><div class="rule"></div>'
        '<table><thead><tr><th>Constituent</th><th>What the samples show</th><th>Drinking-water limit</th><th>Reading it</th></tr></thead><tbody>'
        '<tr data-k="0"><td>Dissolved solids</td><td class="n">about 400 mg/L <small>median of the latest sample at 27 wells</small></td><td class="n">500 mg/L <small>secondary, aesthetic</small></td><td>typical here</td></tr>'
        '<tr data-k="0" data-f=".5"><td>Hardness</td><td class="n">about 370 mg/L as CaCO₃ <small>27 wells</small></td><td class="n">— <small>no limit</small></td><td>hard water</td></tr>'
        '<tr data-k="1"><td>Combined radium</td><td class="n">221 pCi/L <small>Hickory public-supply well 0.04 mi out, 2016-08-09 · dissolved solids 3,134 mg/L</small></td><td class="n">5 pCi/L</td><td>one sample, one well, one day</td></tr>'
        '<tr data-k="2"><td>Radium · uranium</td><td class="n">Ra-226 below 1, Ra-228 1.49 pCi/L (2020) · uranium 14.2 µg/L (2024) <small>Hickory public-supply well 0.27 mi out</small></td><td class="n">5 pCi/L · 30 µg/L</td><td>under both limits</td></tr>'
        '<tr data-k="3"><td>Nitrate (as N)</td><td class="n">0.08–1.3 mg/L <small>3 samples, 1988–1989</small></td><td class="n">10 mg/L</td><td>too few, too old</td></tr>'
        '<tr data-k="3" data-f=".5"><td>Arsenic</td><td class="n">below 10 µg/L <small>1 sample, 1986, a non-detect</small></td><td class="n">10 µg/L</td><td>settles nothing</td></tr>'
        '<tr data-k="4"><td>Drillers\' flag</td><td class="n">3 reports, about 1.3 mi out <small>strata with injurious water (2001, 2012)</small></td><td class="n">—</td><td>a question for the test</td></tr>'
        '</tbody></table><div class="fine" data-k="3">Raw well-water samples from the state\'s database, units as published; a public system\'s treated water is a different thing. '
        'Limits: EPA drinking-water standards. A new laboratory test of the tract\'s own wells answers what these cannot.</div>')
scene("c5_quality", "card", [
    "The state's laboratory samples within five miles put the median well at about 400 milligrams per liter of dissolved solids, and the water is hard.",
    "The Hickory needs a closer look: a public-supply well 0.04 miles from the outline held 3,134 milligrams per liter of dissolved solids "
    "and 221 picocuries per liter of combined radium in 2016, against a federal limit of 5.",
    "A second Hickory public-supply well, about a quarter mile out, tested under the radium limit in 2020 and the uranium limit in 2024.",
    "Nitrate has three samples, from 1988 and 1989, and arsenic a single 1986 result below 10 micrograms per liter, today's limit, so it settles nothing. A new laboratory test answers these.",
    "And three drillers' reports about a mile and a quarter away record strata with injurious water.",
], btag=BURNET, html=QUAL)

for n in ("ct_cover", "ct_340", "ct_367a", "ct_367b", "ct_appA", "ct_502b"):
    doc(n)
scene("c5_rules", "img", [
    "Who decides how much can be pumped? The Central Texas Groundwater Conservation District, whose rules as revised August 25, 2026 are open beside the tract.",
    "On a tract over ten acres, a well is exempt from a permit if it cannot produce more than 25,000 gallons a day and meets spacing. Every well must be registered.",
    "On a lot of ten acres or less, a well needs a permit by rule; wells drilled after March 27, 2024 must be unable to produce more than 10,000 gallons a day, and drought cutbacks apply.",
    "Spacing for a small domestic well, 17.36 gallons a minute or less: a one-acre minimum tract, 100 feet from other wells and 50 feet from the property line.",
    "Larger permits are capped at the lesser of the board's determination and one acre-foot a year per contiguous acre from the Ellenburger-San Saba, half that from most other aquifers.",
], btag=BURNET, tag="PUBLISHED RULE · CENTRAL TEXAS GCD", tagCls="rule",
    panes=[pane("ct_cover", FULL, style="paper", hide={"k": 1}, cams=[cam(full("ct_cover"), p=10)], hls=[dochl("ct_cover", 0, 0, .55)]),
           pane("ct_340", FULL, style="paper", show={"k": 1}, hide={"k": 2}, cams=[cam(full("ct_340"), p=10)],
                hls=[dochl("ct_340", 0, 1, .05), dochl("ct_340", 1, 1, .2), dochl("ct_340", 2, 1, .4), dochl("ct_340", 3, 1, .6), dochl("ct_340", 4, 1, .85)]),
           pane("ct_367a", [40, 66, 1520, 330], style="paper", show={"k": 2}, hide={"k": 3}, cams=[cam(full("ct_367a"), p=6)],
                hls=[dochl("ct_367a", 0, 2, .05), dochl("ct_367a", 1, 2, .2)]),
           pane("ct_367b", [40, 410, 1520, 340], style="paper", show={"k": 2, "f": .3}, hide={"k": 3}, cams=[cam(full("ct_367b"), p=6)],
                hls=[dochl("ct_367b", 0, 2, .4), dochl("ct_367b", 1, 2, .55), dochl("ct_367b", 2, 2, .75), dochl("ct_367b", 3, 2, .85)]),
           pane("ct_appA", FULL, style="paper", show={"k": 3}, hide={"k": 4}, cams=[cam([0, 560, 1406, 1200], p=10)], hls=[dochl("ct_appA", 1, 3, .35)]),
           pane("ct_502b", FULL, style="paper", show={"k": 4}, cams=[cam(full("ct_502b"), p=10)],
                hls=[dochl("ct_502b", 0, 4, .35), dochl("ct_502b", 1, 4, .45), dochl("ct_502b", 2, 4, .7), dochl("ct_502b", 3, 4, .8)])],
    src=[{"t": src_doc("ct_cover")}, {"t": src_doc("ct_340"), "k": 1}, {"t": src_doc("ct_367b"), "k": 2}, {"t": src_doc("ct_appA"), "k": 3}, {"t": src_doc("ct_502b"), "k": 4}])

for n in ("bu_gw", "bu_apxg", "bu_230b", "bu_230c", "bu_230a"):
    doc(n)
scene("c5_plat", "img", [
    "Burnet County adds its own test. The county is not responsible for the quantity or quality of the water, and a plat needs the groundwater district's signed approval before final platting.",
    "Subdivisions on wells must also meet Appendix G, the state's groundwater availability certification for platting.",
    "For lots on individual wells, that means an aquifer test inside the subdivision, with at least one pumping well and one observation well.",
    "The pump runs at a steady rate for at least 24 hours, and recovery is measured after it stops.",
    "Then a licensed professional engineer or geoscientist certifies whether adequate groundwater is available.",
], btag=BURNET, tag="PUBLISHED RULE · BURNET COUNTY", tagCls="rule",
    panes=[pane("bu_gw", FULL, style="paper", hide={"k": 1}, cams=[cam(full("bu_gw"), p=8)],
                hls=[dochl("bu_gw", 0, 0, .15), dochl("bu_gw", 3, 0, .6), dochl("bu_gw", 4, 0, .7)]),
           pane("bu_apxg", FULL, style="paper", show={"k": 1}, hide={"k": 2}, cams=[cam(full("bu_apxg"), p=8)], hls=[dochl("bu_apxg", 0, 1, .4), dochl("bu_apxg", 1, 1, .5)]),
           pane("bu_230b", FULL, style="paper", show={"k": 2}, hide={"k": 3}, cams=[cam([0, -45, 1314, 546], p=0), cam([0, 531, 1314, 1150], 2, .35, 0)],   # §230.8 to (b), then (c) to the crop's end: each edge between two lines
                hls=[dochl("bu_230b", 0, 2, .05), dochl("bu_230b", 1, 2, .15), dochl("bu_230b", 2, 2, .5), dochl("bu_230b", 3, 2, .6), dochl("bu_230b", 4, 2, .8), dochl("bu_230b", 5, 2, .85)]),
           pane("bu_230c", FULL, style="paper", show={"k": 3}, hide={"k": 4}, cams=[cam(full("bu_230c"), p=8)], hls=[dochl("bu_230c", 0, 3, .2), dochl("bu_230c", 1, 3, .6)]),
           pane("bu_230a", FULL, style="paper", show={"k": 4}, cams=[cam(full("bu_230a"), p=8)], hls=[dochl("bu_230a", 0, 4, .2), dochl("bu_230a", 1, 4, .45)])],
    src=[{"t": src_doc("bu_gw")}, {"t": src_doc("bu_apxg"), "k": 1}, {"t": src_doc("bu_230b"), "k": 2}, {"t": src_doc("bu_230c"), "k": 3}, {"t": src_doc("bu_230a"), "k": 4}])

FOUR = ('<div class="eyebrow">WATER · FOUR THINGS NOT TO CONFUSE</div><h2>A driller\'s figure is not a water supply</h2><div class="rule"></div><div class="grid4">'
        '<div class="cell" data-k="0"><b>1 · Reported production</b><span>What one well gave on its test day: 533 reports within 2 miles, typical 15 gpm. Held: TWDB drillers\' reports.</span></div>'
        '<div class="cell" data-k="0" data-f=".3"><b>2 · Legally authorized use</b><span>What the district\'s rules let a well produce: exempt to 25,000 gal/day on more than 10 acres; '
        'permit by rule and 10,000 gal/day on 10 acres or less. Held: CTGCD rules, 2026.</span></div>'
        '<div class="cell" data-k="0" data-f=".55"><b>3 · Sustainable supply</b><span>What the aquifer can give a whole subdivision over time: a 24-hour aquifer test inside it and a '
        'licensed professional\'s certification. Not on file.</span></div>'
        '<div class="cell" data-k="0" data-f=".8"><b>4 · A service commitment</b><span>A provider\'s will-serve letter and its terms. No provider is certificated at the tract. Not on file.</span></div></div>')
scene("c5_four", "card", [
    "So four things are easy to confuse: what a driller reported, what the district lets a well produce, what the aquifer can sustain for a whole subdivision, "
    "and a provider's commitment to serve.",
    "Acre AI holds evidence for the first two. The third needs the aquifer test and certification; the fourth needs a provider, and none is on record here.",
], btag=BURNET, html=FOUR)

def creek_mid(name):
    """The middle of a named creek's longest stretch inside the outline (UTM), for a label's leader."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    parts = [LineString(c["path"]).intersection(T.outline) for c in T.creeks if c.get("name") == name and len(c["path"]) > 1]
    u = unary_union([q for q in parts if not q.is_empty])
    g = max(getattr(u, "geoms", [u]), key=lambda g_: g_.length)
    p_ = g.interpolate(.5, normalized=True)
    return (p_.x, p_.y)


SVGS["map_creeks"] = V.map_tract(T, f"data/{KEY}/naip.jpg", {"creeks": 0}, box=(520, 18, 1060, 772),
                                 labels=[{"cue": {"k": 0, "f": .2}, "x": 1330, "y": 214, "text": "Beaver Creek", "to": creek_mid("Beaver Creek"), "size": 16},
                                         {"cue": {"k": 0, "f": .28}, "x": 1250, "y": 446, "text": "Lacy Creek", "to": creek_mid("Lacy Creek"), "size": 16},
                                         {"cue": {"k": 0, "f": .36}, "x": 1000, "y": 74, "text": "Devils Hollow Creek", "to": creek_mid("Devils Hollow Creek"), "size": 16}])
scene("c5_surface", "svg", [
    "Surface water is no shortcut. Beaver, Lacy and Devils Hollow creeks cross the ranch, with stretches the federal hydrography maps as perennial, "
    "but a named creek is not a dependable supply or a right to divert.",
    "A 1983 state certificate for 780 acre-feet of storage, for domestic and livestock use, is mapped about four tenths of a mile from the ranch's centre; "
    "any tie to this land is a title question.",
    "Drought is the other limit. Since 2000, at least half the county has been in moderate drought or worse in 48% of weeks, "
    "and the longest severe spell ran 53 weeks, from March 2011.",
    "That record begins in 2000, so it leaves out the 1950s drought that Texas water planning is built on.",
], btag=BURNET, svg="map_creeks", tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    calls=[{"at": [40, 130], "w": 470, "k": 1, "f": .05, "small": "TCEQ WATER RIGHTS · C2608", "text": "certificate of adjudication, 1983 · 780 acre-ft storage · domestic and livestock · priority 1950"},
           {"at": [40, 340], "w": 470, "k": 2, "f": .05, "small": "US DROUGHT MONITOR · 2000–2026", "text": "half the county or more in moderate drought or worse: 48% of weeks · severe or worse: 28%"},
           {"at": [40, 530], "w": 470, "k": 3, "f": .05, "cls": "w", "small": "WHAT THE RECORD LEAVES OUT", "text": "it begins in 2000: the 1950s drought of record is not in it"}],
    src="USGS NHD creeks · TCEQ water rights (2026-09-14) · US Drought Monitor county statistics (read 2026-09-15) · aerial USDA NAIP 2022-07-18")

# ---- 6 · wastewater
shot("b_ww")
doc("bu_c2c")
doc("bu_lcra")
doc("bu_unrec")
scene("c6_ww", "img", [
    "No sewer provider holds a service area at the tract, and no permitted wastewater outfall is mapped within five miles of its centre. Sewer capacity here is unknown, not available.",
    "That leaves a septic system on each lot, or a package treatment plant with its own state permit and operator.",
    "The soil survey's main soil at the ranch's centre, Hensley gravelly loam, is rated very limited for septic absorption fields, with a restrictive layer about 18 inches down: "
    "a mapped soil at one point, not a site evaluation.",
    "Burnet's rules tie lot size to that path: at least an acre where each lot has its own well and septic system, with a 100-foot sanitary easement around each well, "
    "or half an acre where a public water system serves lots on septic.",
    "In the LCRA's septic water-quality zone its own septic regulations apply, and the county issues no septic or development permit in an unrecorded subdivision: the plat comes first.",
], chapter=[6, "Wastewater", "Sewer service, septic rules and soils"], btag=BURNET, tag=PORTAL,
    sec=sec("06 · WASTEWATER", "Where would the wastewater go?", "Sewer service, septic rules and soils"),
    panes=[pane("b_ww", FULL, hide={"k": 3}, cams=[cam(full("b_ww"), p=10)], hls=[hl(MK("b_ww", "sewer"), 0, .2)]),
           pane("bu_c2c", FULL, style="paper", show={"k": 3}, hide={"k": 4}, cams=[cam(full("bu_c2c"), p=8)],
                hls=[dochl("bu_c2c", 2, 3, .15), dochl("bu_c2c", 3, 3, .2), dochl("bu_c2c", 0, 3, .45), dochl("bu_c2c", 1, 3, .5)]),
           pane("bu_lcra", [40, 80, 1520, 240], style="paper", show={"k": 4}, cams=[cam(full("bu_lcra"), p=6)], hls=[dochl("bu_lcra", 0, 4, .1), dochl("bu_lcra", 1, 4, .2)]),
           pane("bu_unrec", [40, 356, 1520, 330], style="paper", show={"k": 4, "f": .45}, cams=[cam(full("bu_unrec"), p=6)],
                hls=[dochl("bu_unrec", 1, 4, .6), dochl("bu_unrec", 2, 4, .7)])],
    note=[{"t": "Soil at the centre: Hensley gravelly loam, 1–8% slopes · septic absorption field: very limited · restrictive layer at 46 cm",
           "s": "USDA SSURGO dominant component, as the tract page's source line gives it · not a site evaluation", "k": 2, "until": {"k": 3}}],
    notePos={"left": "auto", "right": "40px", "top": "auto", "bottom": "62px"},
    src=[{"t": "Acre AI tract page · Wastewater card · PUC CCN · TCEQ outfalls · USDA SSURGO"}, {"t": src_doc("bu_c2c"), "k": 3},
         {"t": "Burnet County Subdivision Regulations (order of January 11, 2011), read August 7, 2026 · Art. 3 § D, page 24 · § 7, page 6", "k": 4}])

# ---- 7 · power and services
shot("b_power")
shot("b_svc")
scene("c7_power", "img", [
    "For electricity, the ranch lies in Pedernales Electric Cooperative's mapped retail territory, the only one mapped here.",
    "A 138-kilovolt transmission line is 4.8 miles away and a substation 7.8, in straight lines. Transmission is not distribution to lots.",
    "No service response is on file, so nothing says what the cooperative would extend, at what cost or when. The next step is a line-extension and capacity request.",
    "Services, again in straight lines: fire and EMS 3.1 miles away, the hospital 14.6, and Burnet, the nearest town of 5,000 or more, 10.5.",
    "The tract is in Burnet CISD, rated C, 72 of 100, for 2024 to 2025. Broadband was not read: the federal broadband layer is not loaded on this server.",
    "Burnet County grew 12.6% from 2020 to 2024: growth context, not a forecast of lot sales.",
], chapter=[7, "Power and services", "A mapped territory is not a commitment to serve"], btag=BURNET, tag=PORTAL,
    sec=sec("07 · POWER AND SERVICES", "Who would supply power, and what is nearby?", "A mapped territory is not a commitment to serve"),
    panes=[pane("b_power", FULL, hide={"k": 3}, cams=[cam(full("b_power"), p=10)],
                hls=[hl(MK("b_power", "prov"), 0, .2), hl(MK("b_power", "terr"), 0, .6), hl(MK("b_power", "trans"), 1, .2), hl(MK("b_power", "sl"), 1, .7, kind="cyan")]),
           pane("b_svc", FULL, show={"k": 3}, cams=[cam(full("b_svc"), p=10)],
                hls=[hl(MK("b_svc", "fire"), 3, .2), hl(MK("b_svc", "hosp"), 3, .45), hl(MK("b_svc", "town"), 3, .7), hl(MK("b_svc", "sl"), 3, .85, kind="cyan"),
                     hl(MK("b_svc", "isd"), 4, .1)])],
    calls=[{"at": [1110, 266], "w": 410, "k": 2, "f": .1, "until": {"k": 3}, "cls": "q", "small": "EVIDENCE CHECKLIST · ELECTRIC SERVICE", "text": "needs confirmation · Pedernales Electric Coop · next: a line-extension and capacity request with cost and schedule"},
           {"at": [860, 640], "w": 660, "k": 5, "f": .05, "small": "ACRE AI SITE LINE · CENSUS PEP", "text": "county +12.6% 2020–24 — not a demand forecast"}],
    src=[{"t": "Acre AI tract page · Power, internet and access · HIFLD territories, lines and substations · straight-line miles"},
         {"t": "Acre AI tract page · Schools, services and surroundings · TEA 2024-25 · HIFLD · straight-line miles", "k": 3}])

# ---- 8 · lot scenarios
shot("b_lot")
WALKROWS = ["row_recorded", "row_mapped", "row_floodway", "row_taken", "row_screened", "row_largest"]
scene("c8_lot", "img", [
    "Now the scenarios. Acre AI's lot card starts from the acreage, step by step.",
    "15,452 acres on the roll, 15,461.5 mapped, nothing in a floodway, 2,566.4 taken out by the screen, 12,895.1 screened, and 7,604 in the largest piece.",
    "Then it applies the county's rule for each water and wastewater path.",
    "A public water system with septic would allow half-acre lots, but no provider is certificated at the tract, so that path is not computed: a provider is never assumed.",
    "Individual wells and septic need an acre a lot. On the screened acreage, after a 60-foot street right-of-way, that gives 5,317 lots of two acres, 2,293 of five, or 1,188 of ten.",
    "The streets come from a planning rule of thumb, not a layout: at two-acre lots, about 310 miles of street on 2,261 acres of right-of-way.",
    "These are preliminary scenario yields, not approved capacity, and each holds only if its conditions are met.",
    "Each lot's well under the district's rules, which on ten acres or less means a permit by rule and a 10,000-gallon daily cap; "
    "the plat's groundwater certification and its 24-hour test; and each lot's septic system sized to its soil.",
    "Every count also carries the open conditions: legal access, the water and wastewater paths, electric service, title and survey, the clerk's records, and plat approval.",
    "Unknown capacity is not unlimited capacity. If the aquifer test or the certification falls short, the well-based counts fall with it.",
], chapter=[8, "What could be built", "Preliminary scenario yield: arithmetic, not an approved plan"], btag=BURNET, tag=PORTAL,
    sec=sec("08 · LOT SCENARIOS", "What could be built here, and on what conditions?", "Preliminary scenario yield: arithmetic, not an approved plan", 7.0),
    panes=[pane("b_lot", [520, 66, 1040, 684],
                cams=[cam([0, 0, 1212, 1130], p=10), cam(U(MK("b_lot", "paths_head"), MK("b_lot", "holds")), 2, 0, 20),
                      cam([18, 1510, 1194, 2283], 5, 0, 0), cam(U(MK("b_lot", "label"), MK("b_lot", "row_largest")), 6, 0, 20), cam([18, 1510, 1194, 2283], 7, 0, 0),
                      cam(U(MK("b_lot", "cond_head"), MK("b_lot", "cond_plat")), 8, 0, 20)],
                hls=[hl(MK("b_lot", "walk_head"), 0, .4, until={"k": 1})]
                + [hl(MK("b_lot", r), 1, .1 + .13 * i, until={"k": 2}) for i, r in enumerate(WALKROWS)]
                + [hl(MK("b_lot", "path_pub_why"), 3, .45, kind="red", until={"k": 4}), hl(MK("b_lot", "tbl_2"), 4, .55, until={"k": 6}),
                   hl(MK("b_lot", "tbl_5"), 4, .7, until={"k": 6}), hl(MK("b_lot", "tbl_10"), 4, .85, until={"k": 6}), hl(MK("b_lot", "thumb"), 5, .3, kind="cyan", until={"k": 6}),
                   hl(MK("b_lot", "label"), 6, .2, until={"k": 7}), hl(MK("b_lot", "holds"), 7, .1, until={"k": 8})]
                + [hl(MK("b_lot", c), 8, .1 + .12 * i) for i, c in enumerate(["cond_access", "cond_water", "cond_ww", "cond_elec", "cond_title", "cond_rec", "cond_plat"])])],
    calls=[{"at": [40, 120], "w": 440, "k": 1, "f": .05, "small": "THE ACREAGE WALK", "text": "roll 15,452.0 → mapped 15,461.5 → floodway 0.0 → taken out 2,566.4 → screened 12,895.1 → largest piece 7,604.0"},
           {"at": [40, 380], "w": 440, "k": 4, "f": .4, "small": "PRELIMINARY SCENARIO YIELD", "text": "wells and septic, 1 acre minimum: 2 ac · 5,317 lots · 5 ac · 2,293 · 10 ac · 1,188"},
           {"at": [40, 560], "w": 440, "k": 9, "f": .05, "cls": "w", "small": "UNKNOWN IS NOT UNLIMITED", "text": "if the aquifer test or the certification falls short, the well-based counts fall with it"}],
    src="Acre AI tract page · Lot scenarios card · Burnet County Subdivision Regulations Art. 3 §C.2.b–c (read 2026-08-07)")

doc("bu_fees")
scene("c8_costs", "img", [
    "Costs, where sources support them. Burnet's fee schedule charges $500 plus $10 a lot for a preliminary plat with a designated floodplain, and $100 plus $5 a lot for a final plat.",
    "For the five-acre scenario's 2,293 lots, that is about $23,400 and $11,600, on a 2011 schedule that says it is subject to change.",
    "The groundwater district's fees are set by board resolution, which Acre AI does not hold, and there are no verified unit costs for streets, water, wastewater or power; "
    "the lot card gives an engineer quantities to price instead.",
], btag=BURNET, tag="PUBLISHED RULE · BURNET COUNTY", tagCls="rule",
    panes=[pane("bu_fees", [40, 66, 1000, 684], style="paper", cams=[cam(full("bu_fees"), p=8)],
                hls=[dochl("bu_fees", 1, 0, .3), dochl("bu_fees", 2, 0, .45), dochl("bu_fees", 3, 0, .7), dochl("bu_fees", 4, 0, .8), dochl("bu_fees", 0, 1, .7, kind="cyan")])],
    calls=[{"at": [1080, 150], "w": 470, "k": 1, "f": .05, "small": "THE SCHEDULE'S ARITHMETIC · 2,293 LOTS", "text": "preliminary plat: $500 + $10 × 2,293 = $23,430 · final plat: $100 + $5 × 2,293 = $11,565"},
           {"at": [1080, 390], "w": 470, "k": 2, "f": .05, "cls": "q", "small": "NOT HELD", "text": "the district's fees (board resolution) · unit costs for streets, water, wastewater and power"},
           {"at": [1080, 590], "w": 470, "k": 2, "f": .55, "small": "QUANTITIES FOR AN ENGINEER · 5-ACRE LOTS", "text": "about 197 miles of street centreline · 1,430 acres of 60-ft right-of-way"}],
    src=src_doc("bu_fees"))

# ---- 9 · comparison
cmp_tracts = [dict(key="bur", county="Burnet", lat=30.903172, lon=-98.385201, label="Burnet · 15,452 ac", sub="the ranch in detail", col="#ffb648", off=(60, -40)),
              dict(key="tra", county="Travis", lat=30.543005, lon=-98.065344, label="Travis · 2,208 ac", sub="replaces Hays", col="#5fd3e6", off=(70, 30)),
              dict(key="gil", county="Gillespie", lat=30.157143, lon=-99.260652, label="Gillespie · 3,113.5 ac", sub="", col="#5fd3e6", off=(-70, -50)),
              dict(key="rea", county="Real", lat=29.659588, lon=-99.705667, label="Real · 3,405.8 ac", sub="", col="#5fd3e6", off=(70, 40)),
              dict(key="bla", county="Blanco", lat=30.4159, lon=-98.369647, label="Blanco · 2,359.5 ac on the roll", sub="3,036.7 mapped: held", col="#ff6b5d", off=(60, 60))]
SVGS["map_region"] = V.map_region(ROOT, ["Burnet", "Travis", "Blanco", "Gillespie", "Real", "Llano", "Kendall", "Kerr", "Bandera", "Edwards", "Kimble", "Mason", "Hays",
                                         "Comal", "Williamson", "Lampasas", "San Saba", "Uvalde", "Medina", "Kendall", "Bexar", "Sutton", "Menard"],
                                  cmp_tracts, {"bur": None, "tra": 0, "gil": 0, "rea": 0, "bla": 0})
scene("c9_region", "svg", [
    "Four more Hill Country tracts, for contrast: in Travis, Gillespie, Real and Blanco counties.",
    "The earlier film's Hays County tract is replaced: its roll records no legal acreage, and its outline, about 4,670 acres in five pieces with a public road through it, "
    "is too uncertain to analyze. A 2,208-acre Travis County tract takes its place.",
], chapter=[9, "Comparison", "Four more tracts, the same facts side by side, no ranking"], btag=["FIVE COUNTIES · PUBLIC RECORDS", True],
    svg="map_region", sec=sec("09 · COMPARISON", "How does it compare?", "Four more tracts, the same facts side by side, no ranking"),
    tag="DRAWN BY ACRE AI FROM PUBLIC DATA", tagCls="drawn",
    calls=[{"at": [1110, 520], "w": 450, "k": 1, "f": .05, "cls": "w", "small": "SUBSTITUTION · HAYS 10-0368-0003-00000-8",
            "text": "no roll legal acreage · outline about 4,670 acres in five pieces · a public road through it"}],
    src="Tract centre points from the appraisal records (TxGIO StratMap) · counties: Census TIGER")

shot("compare", x0=SIDEBAR)
scene("c9_table", "img", [
    "Acre AI's compare view sets the same facts side by side, in the order the tracts were added, with no ranking.",
    "Acreage first. Four tracts agree with their maps within 1.4%. Blanco does not: 2,359.5 acres on the roll against 3,036.7 mapped, 22% apart, "
    "so Acre AI holds back its lot counts until a survey or the deeds settle it.",
    "Screened acreage and connectivity differ: Real's ground is steep, with a mean grade near 25%, so only 44% screens; Travis screens 64%, in 579 pieces.",
    "None of the five has a certificated water provider. Travis has no groundwater district at all: its wells fall under the rule of capture, "
    "with no district permit and no district limit on a neighbor's pumping.",
    "The county rules differ most, and Gillespie's are the strictest here. Open the source behind that cell.",
], btag=["FIVE COUNTIES · PUBLIC RECORDS", True], tag=PORTAL,
    panes=[pane("compare", FULL, cams=[cam(U(MK("compare", "head"), MK("compare", "r_basis")), p=20), cam(U(MK("compare", "r_head"), MK("compare", "r_basis")), 1, 0, 20),
                                      cam(U(MK("compare", "r_head"), MK("compare", "r_piece")), 2, 0, 20), cam(U(MK("compare", "r_head"), MK("compare", "r_aq")), 3, 0, 20),
                                      cam(U(MK("compare", "r_rec"), MK("compare", "r_yield")), 4, 0, 30)],
                hls=[hl(MK("compare", "r_basis"), 1, .15, until={"k": 2}), hl(MK("compare", "c_bla_basis"), 1, .45, kind="red", until={"k": 2}),
                     hl(MK("compare", "c_real_screen"), 2, .3, until={"k": 3}), hl(MK("compare", "c_tra_screen"), 2, .7, until={"k": 3}),
                     hl(MK("compare", "r_wsa"), 3, .1, until={"k": 4}), hl(MK("compare", "r_gcd"), 3, .4, kind="cyan", until={"k": 4}),
                     hl(MK("compare", "c_gil_yield"), 4, .55)])],
    src="Acre AI compare view · five tracts · each figure from its own tract page, recorded 2026-10-27")

doc("gi_amend")
scene("c9_gil", "img", [
    "Since December 23, 2024, Gillespie County requires six-acre lots where wells supply the water, and caps the lots at the subdivision's acreage divided by eight.",
    "On the screened acreage that gives 377 six-acre lots or 232 ten-acre lots; the cap of 389 does not bind.",
], btag=["FIVE COUNTIES · PUBLIC RECORDS", True], tag="PUBLISHED RULE · GILLESPIE COUNTY", tagCls="rule",
    panes=[pane("gi_amend", FULL, style="paper", cams=[cam(full("gi_amend"), p=8)],
                hls=[dochl("gi_amend", 2, 0, .1), dochl("gi_amend", 0, 0, .45), dochl("gi_amend", 1, 0, .6)])],
    calls=[{"at": [1046, 84], "w": 430, "k": 1, "f": .05, "small": "ACRE AI LOT CARD · A0511-0023-000000-00",
            "text": "6 ac: 377 lots · 10 ac: 232 · the acreage-÷-8 cap: 389, which does not bind"}],
    src=src_doc("gi_amend"))

scene("c9_rest", "img", [
    "Real County requires ten acres for a lot with its own well and septic system: 138 lots. Travis requires five acres where wells serve the lots: 252.",
    "Electric territories overlap at four of the five tracts, and no utility has confirmed service at any: a service request settles who serves.",
    "Frontage runs from 267 feet on Duderstadt Road in Gillespie to Burnet's 11,315 on RM 2341: map measurement, not legal access.",
    "Assessed land values run from about $2,500 an acre in Real to about $12,000 in Blanco: values for taxation, not asking prices or sales.",
    "County clerk records: Burnet's clerk has quoted, the Travis and Blanco quotes are pending, Real's clerk has acknowledged the request, and Gillespie's has not replied. "
    "None of the five has recorded documents in Acre AI yet.",
    "No winner is declared. The table shows where each tract's open questions are, so diligence starts where they matter.",
], btag=["FIVE COUNTIES · PUBLIC RECORDS", True], tag=PORTAL,
    panes=[pane("compare", FULL, cams=[cam(U(MK("compare", "r_rec"), MK("compare", "r_yield")), p=30), cam(U(MK("compare", "r_elec"), MK("compare", "r_front")), 1, 0, 20),
                                      cam(U(MK("compare", "r_hwy"), MK("compare", "r_rec")), 3, 0, 20), cam(U(MK("compare", "r_val"), MK("compare", "r_conf")), 5, 0, 20)],
                hls=[hl(MK("compare", "r_yield"), 0, .2, until={"k": 1}), hl(MK("compare", "r_elec"), 1, .2, until={"k": 2}), hl(MK("compare", "r_front"), 2, .2, until={"k": 3}),
                     hl(MK("compare", "r_val"), 3, .2, until={"k": 4}), hl(MK("compare", "r_rec"), 4, .2, until={"k": 5}),
                     hl(U(MK("compare", "r_miss"), MK("compare", "r_conf")), 5, .3, kind="cyan")])],
    src="Acre AI compare view · Real County rules Art. 8 §8.1.1 (2024-12-09) · Travis County Water Availability Regulation · clerk tracker 2026-10-17")

# ---- 10 · records coverage
stages = {c: v["stage"] for c, v in rs.tracker()["counties"].items()}
stages["Martin"] = "delivered"
by = sw["by_stage"]
SVGS["map_texas"] = V.map_texas(ROOT, stages, {"quoted": 2, "quote pending": (2, .25), "acknowledged": (2, .4), "replied, a question or form open": (2, .45),
                                               "requested, no reply recorded": None, "no bulk copy offered": (2, .85), "ordered": 1, "delivered": 1,
                                               "lab_Martin": 1, "lab_Bexar": (1, .5)})
scene("c10_texas", "svg", [
    "County clerk records are acquired one county at a time, and coverage varies. This map shows where each of Texas's 254 counties stood in Acre AI's request tracker on October 17.",
    "Martin County is the only county whose records Acre AI holds; Bexar has an order placed.",
    f"{by['quoted']} counties have quoted a price. The rest are at earlier stages, from pending quotes to requests with no reply recorded, "
    f"and {by['no bulk copy offered']} offer no bulk copy.",
    "A quote is not a purchase, and a purchase is not a record read.",
], chapter=[10, "Records coverage", "Coverage now, then the plan"], btag=["COVERAGE TODAY · NOT THE PLAN", True],
    svg="map_texas", sec=sec("10 · RECORDS COVERAGE", "What county records does Acre AI hold today?", "Coverage now, then the plan"),
    tag="CURRENT COVERAGE · REQUEST TRACKER 2026-10-17", tagCls="drawn",
    legend=[{"t": "<b>Delivered</b> · 1 (Martin)", "col": V.STAGE_COL["delivered"], "k": 1}, {"t": "<b>Ordered</b> · 1 (Bexar)", "col": V.STAGE_COL["ordered"], "k": 1},
            {"t": f"<b>Quoted</b> · {by['quoted']}", "col": V.STAGE_COL["quoted"], "k": 2}, {"t": f"<b>Quote pending</b> · {by['quote pending']}", "col": V.STAGE_COL["quote pending"], "k": 2},
            {"t": f"<b>Acknowledged</b> · {by['acknowledged']}", "col": V.STAGE_COL["acknowledged"], "k": 2},
            {"t": f"<b>Replied, a question or form open</b> · {by['replied, a question or form open']}", "col": V.STAGE_COL["replied, a question or form open"], "k": 2},
            {"t": f"<b>Requested, no reply recorded</b> · {by['requested, no reply recorded']}", "col": V.STAGE_COL["requested, no reply recorded"], "border": "#5d7680", "k": 2},
            {"t": f"<b>No bulk copy offered</b> · {by['no bulk copy offered']}", "col": V.STAGE_COL["no bulk copy offered"], "k": 2}],
    legendPos={"left": "40px", "bottom": "120px"},
    src="Acre AI's county clerk request tracker: each county's stage at its last change, 2026-10-17 · Martin County: the delivered archive")

a = arch
MLAD = ('<div class="eyebrow">MARTIN COUNTY · THE STAGES KEPT APART</div><h2>Delivered is not read, and read is not checked</h2><div class="rule"></div>'
        '<table><thead><tr><th>Stage</th><th>Where it stands</th></tr></thead><tbody>'
        f'<tr data-k="0"><td>Requested → quoted → purchased</td><td>purchased; the clerk\'s vendor delivered in October 2026</td></tr>'
        f'<tr data-k="0" data-f=".5"><td>Delivered</td><td class="n">{a["delivered"]["files"]:,} files <small>described by the county as every document and index from sovereignty through August 2026</small></td></tr>'
        f'<tr data-k="1"><td>Indexed</td><td class="n">{a["index"]["instruments"]:,} instruments <small>the latest filed in August 2026</small></td></tr>'
        f'<tr data-k="1" data-f=".4"><td>Page images held</td><td class="n">on the delivery\'s share drive <small>fetched a page at a time; a few volumes on the machine</small></td></tr>'
        f'<tr data-k="1" data-f=".55"><td>Pages counted</td><td class="n">{a["delivered"]["page_occurrences_counted"]:,} <small>{a["delivered"]["files_not_yet_counted"]:,} files not yet counted</small></td></tr>'
        f'<tr data-k="1" data-f=".75"><td>Machine-read</td><td class="n">{a["machine_read"]["pages"]:,} pages <small>{a["machine_read"]["share_of_counted"] * 100:.0f}% of those counted</small></td></tr>'
        f'<tr data-k="2"><td>Linked to tracts</td><td class="n">{a["linked"]["tracts_considered"]} tracts <small>leads with their evidence, not title findings</small></td></tr>'
        f'<tr data-k="2" data-f=".6"><td>Checked by a person</td><td class="n">0</td></tr>'
        '</tbody></table><div class="fine" data-k="3">An archive through August 2026: it does not update itself, and later filings need a further delivery.</div>')
scene("c10_martin", "card", [
    f"Even in Martin County the stages stay separate. The clerk's vendor delivered the records this October: {a['delivered']['files']:,} files, "
    "described by the county as every document and index from sovereignty through August 2026.",
    f"{a['index']['instruments']:,} instruments are indexed. About 1.5 million pages have been counted, with {a['delivered']['files_not_yet_counted']:,} files still to count, "
    f"and {a['machine_read']['pages']:,} pages have been read by machine.",
    f"Links to parcels have been built for {a['linked']['tracts_considered']} tracts, as leads with their evidence. None of it has yet been checked by a person.",
    "It is an archive through August 2026. It does not update itself; later filings need a further delivery.",
], btag=["COVERAGE TODAY · NOT THE PLAN", True], html=MLAD)

PLAN = rs.PLAN
s1, rest = PLAN.split(". ", 1)
PLANCARD = ('<div class="eyebrow">THE PLAN · NOT A COVERAGE CLAIM</div><h2>County clerk real-property records: the plan</h2><div class="rule"></div>'
            f'<blockquote data-k="1">{s1}.</blockquote><blockquote data-k="2">{rest}</blockquote>'
            f'<div class="fine" data-k="3">{rs.PLAN_NOTE}</div>')
scene("c10_plan", "card", [
    "Here is the plan, in Acre AI's own words.",
    s1 + ".",
    rest,
    "That is a plan, not a coverage claim, a purchase commitment or a completion date, and not a promise that every historic document can be had.",
    "Outside Texas, land records are kept by offices with other names, so the longer-term goal is county and local land-record coverage. "
    "And access to a county's search portal is not possession of its document images, or permission to redistribute them.",
], btag=["THE PLAN · NOT COVERAGE", False], html=PLANCARD)

GAIN = ('<div class="eyebrow">WHAT EACH COUNTY ADDS · WHEN ITS RECORDS ARE ACQUIRED AND LINKED</div><h2>From a mapped finding to the document behind it</h2><div class="rule"></div><div class="grid4">'
        '<div class="cell" data-k="0"><b>Ownership history</b><span>vesting deeds and the chain behind them, against the appraisal record</span></div>'
        '<div class="cell" data-k="0" data-f=".2"><b>Access</b><span>right-of-way deeds, dedications, access easements, plats and road agreements</span></div>'
        '<div class="cell" data-k="0" data-f=".4"><b>Restrictions</b><span>covenants, plat notes, conservation and subdivision restrictions, amendments and releases</span></div>'
        '<div class="cell" data-k="0" data-f=".6"><b>Utilities and acquisition</b><span>utility and pipeline easements; liens, deeds of trust and releases a title review starts from</span></div></div>'
        '<div class="fine" data-k="1">For the Burnet ranch: access to the inner pieces, the strip between them, the dams and any restrictions would become documents to read. '
        'Today they are open questions, and the tract page says so.</div>')
scene("c10_gain", "card", [
    "Each county added brings its evidence to every tract in it: the ownership chain, recorded access, restrictions and plat notes, utility and pipeline easements, "
    "and the liens and releases a title review starts from.",
    "For the Burnet ranch, the open questions about access, the strip between the pieces, the dams and any restrictions would become documents to read.",
], btag=["THE PLAN · NOT COVERAGE", False], html=GAIN)

# ---- 11 · the handoff
for n in (1, 4, 7, 8):
    memo_page(n)
MEMO_PANE = [120, 62, 1360, 640]
scene("c11_memo", "img", [
    "Everything shown for the Burnet ranch goes into one export, the property fact memo, as a web page, PDF or Markdown.",
    "It carries the identity, the evidence checklist, the clerk records status, the screened acreage, the scenarios with their conditions, "
    "and the water, wastewater, access and power findings, each with its source.",
], chapter=[11, "The handoff", "The memo, its sources and the follow-up list"], btag=BURNET, tag="ACRE AI · FACT MEMO EXPORT (PDF)",
    sec=sec("11 · THE HANDOFF", "What goes to the engineers, surveyors, utilities and title company?", "The memo, its sources and the follow-up list"),
    panes=[pane("memo_p1", MEMO_PANE, style="paper", hide={"k": 1}, cams=[{"r": [0, 0, 1275, 800]}]),
           pane("memo_p4", MEMO_PANE, style="paper", show={"k": 1}, hide={"k": 1, "f": .33}, cams=[{"r": [0, 0, 1275, 760]}]),
           pane("memo_p7", MEMO_PANE, style="paper", show={"k": 1, "f": .33}, hide={"k": 1, "f": .66}, cams=[{"r": [0, 500, 1275, 760]}]),
           pane("memo_p8", MEMO_PANE, style="paper", show={"k": 1, "f": .66}, cams=[{"r": [0, 120, 1275, 800]}])],
    src=[{"t": "Acre AI property fact memo, Burnet County B0713-0000-00103-000, exported 2026-10-27 (31 pages; also HTML and Markdown) · page 1"},
         {"t": "Acre AI property fact memo, exported 2026-10-27 · page 4: the evidence checklist", "k": 1},
         {"t": "Acre AI property fact memo, exported 2026-10-27 · page 7: the acreage walk behind the scenarios", "k": 1, "f": .33},
         {"t": "Acre AI property fact memo, exported 2026-10-27 · page 8: the lot counts and the conditions every count carries", "k": 1, "f": .66}])

shot("b_check")
scene("c11_check", "img", [
    "The evidence checklist is the follow-up list: what the record shows, who answers each item, and the next step. A status for each item, never a grade.",
], btag=BURNET, tag=PORTAL,
    panes=[pane("b_check", FULL, cams=[cam(full("b_check"), p=10), cam(U(MK("b_check", "r_juris"), MK("b_check", "r_ww")), 0, .12, 20),
                                       cam(U(MK("b_check", "r_flood"), MK("b_check", "r_plat")), 0, .5, 20)],
                hls=[hl(MK("b_check", "r_water"), 0, .25, kind="cyan"), hl(MK("b_check", "r_title"), 0, .6, kind="cyan"), hl(MK("b_check", "r_rec"), 0, .68, kind="cyan")])],
    src="Acre AI tract page · Evidence checklist, recorded 2026-10-27")

NEXT = ('<div class="eyebrow">THE BURNET RANCH · FOLLOW-UP IN ORDER</div><h2>What to resolve before buying or committing to engineering</h2><div class="rule"></div><ol>'
        '<li data-k="1"><b>Water.</b> Central Texas GCD on spacing, permits and limits; a hydrogeologist\'s opinion; scope the 24-hour aquifer test and the certification the plat needs.</li>'
        '<li data-k="2"><b>Title and survey.</b> Commitment and boundary survey; the account\'s growth from 11,500.7 to 15,452 acres; the strip between the pieces; '
        f'access to the {round(P1["acres"], -1):,.0f}-acre piece; who owns the dams.</li>'
        '<li data-k="3"><b>Access and wastewater.</b> TxDOT driveway permits on RM 2341; soils for septic lot by lot; the LCRA\'s zone.</li>'
        '<li data-k="4"><b>Power and engineering.</b> A line-extension request to Pedernales Electric Cooperative; a drainage and dam review; the pipeline corridors from their recorded grants.</li>'
        '<li data-k="5"><b>County clerk records.</b> When Burnet\'s are acquired: the deed, easements, plats, restrictions and liens, read against this tract.</li></ol>')
scene("c11_next", "card", [
    "For this ranch, in order.",
    "First, water: the groundwater district on spacing, permits and limits, a hydrogeologist's opinion, and the aquifer test the plat will need.",
    f"Second, title and survey: how the account grew to 15,452 acres, the strip between the pieces, access to the {round(P1['acres'], -1):,.0f}-acre piece, and who owns the dams.",
    "Third, access and wastewater: TxDOT driveway permits, septic soils lot by lot, and the LCRA's zone.",
    "Then power and engineering: a line-extension request, a drainage and dam review, and the pipeline corridors from their grants.",
    "And once Burnet's clerk records are acquired, the deed, easements, plats, restrictions and liens, read against this tract.",
], btag=BURNET, html=NEXT)

CLOSE = ('<div class="k">ACRE <span>AI</span></div><div class="rule" style="margin-top:22px"></div>'
         '<h2 data-k="0">Earlier screening, earlier discovery of constraints, a clearer evidence package</h2>'
         '<p data-k="1">For engineers, surveyors, utilities and title professionals: what is known, where it came from, and what each of them needs to answer.</p>'
         '<p data-k="2">It does not replace them, and it does not tell you what to buy.</p>'
         '<div class="fine" data-k="2">Screens and records as of October 27, 2026. Burnet, Travis, Gillespie, Real and Blanco tracts: public records and measurements; Martin County: '
         'a separate example of recorded documents. Not a listing, an appraisal, a survey, a title opinion or legal advice.</div>')
scene("c11_close", "card", [
    "What Acre AI demonstrates is earlier screening: floodplain, grades, corridors, dams, water rules and plat requirements surfaced before a contract, each with its source.",
    "It hands engineers, surveyors, utilities and title professionals a clearer starting package: what is known, where it came from, and what each needs to answer.",
    "It does not replace them, and it does not tell you what to buy. It shows what the evidence supports, and what still has to be resolved.",
], btag=BURNET, html=CLOSE, fadeOut=True)

# ------------------------------------------------------------------------------------------------ write
film = {"props": [{"key": KEY}], "images": {k: {"src": v["src"]} for k, v in IMAGES.items()}, "svgs": SVGS,
        "scenes": {s["id"]: s["spec"] for s in SCENES}}
json.dump(film, open(os.path.join(BUILD, "film.json"), "w"))
chapters = max(s["chapter"][0] for s in SCENES if s["chapter"])
narr = {"voice": "af_heart", "speed": 1.0, "title": "Acre AI: what could we develop here? A developer's walk through one Hill Country ranch",
        "chapters": chapters, "order": {"main": [s["id"] for s in SCENES]},
        "scenes": [{"id": s["id"], **({"chapter": s["chapter"]} if s["chapter"] else {}), **({"band": s["band"]} if s["band"] else {}),
                    **({"tag": s["btag"]} if s["btag"] else {}), "lines": s["lines"]} for s in SCENES]}
json.dump(narr, open(os.path.join(BUILD, "narration.json"), "w"), indent=1, ensure_ascii=False)
json.dump(FACTS, open(os.path.join(BUILD, "facts.json"), "w"), indent=1, ensure_ascii=False, default=str)
# the stage and what it loads: the page, the fonts and three.js from the earlier film, and the tract's terrain data
for f in ("stage.html", "stage.js"):
    shutil.copy(os.path.join(HERE, f), os.path.join(BUILD, f))
os.makedirs(os.path.join(BUILD, "data", KEY), exist_ok=True)
for f in ("data.json", "dem.bin", "naip.jpg", "hill.jpg"):
    shutil.copy(os.path.join(HC, f), os.path.join(BUILD, "data", KEY, f))
for d in ("fonts", "vendor"):
    if not os.path.isdir(os.path.join(BUILD, d)):
        shutil.copytree(os.path.join(os.environ["ACRE_DD_STAGE_ASSETS"], d), os.path.join(BUILD, d))
words = sum(len(l["say"].split()) for s in SCENES for l in s["lines"])
print(f"{len(SCENES)} scenes, {sum(len(s['lines']) for s in SCENES)} lines, {words:,} spoken words (about {words / 150:.0f} min at 150 a minute), "
      f"{len(IMAGES)} images, {len(SVGS)} drawings")
