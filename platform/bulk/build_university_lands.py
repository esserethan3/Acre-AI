#!/usr/bin/env python3
"""University Lands' published charges for water on its land and for an operator's use of its surface, and its sections
→ data/water/university_lands_water.json, data/oil/university_lands_surface.json and data/overlays/university_lands.geojson
(+ .meta.json).

    python3 platform/bulk/build_university_lands.py [--no-download]

WHAT. University Lands (UL) manages the lands of the Permanent University Fund for The University of Texas System, some
2.1 million acres, nearly all of it in West Texas. Its Rate and Damage Schedule, which it publishes each year (the one
read on 2026-11-09 is "EFFECTIVE January 1, 2026", and every page's foot says so), sets what it charges on its land.
Three of its sections price water:
  XII.B  Water Sales for Oil & Gas Development on University Leases: "Water produced from University Lands for oil or gas
         well development including drilling & completions, construction, road maintenance, etc." — a fee a barrel;
  IX     Water Pipeline Import / Export Fee: water from an aquifer piped onto or off its land, and produced, blended or
         recycled water piped off it, under a pipeline term of five years at most — NEGOTIABLE, with a minimum for fresh
         water (FW) and one a barrel for produced water (PW);
  XIII.A Salt Water Disposal Contracts: a disposal well on a University lease taking produced water from University and
         other leases — NEGOTIABLE, at least a prepaid sum for a five-year term plus a fee a barrel injected, or a sum a
         month, the greater of the two.
Its municipal water sales (XII.A) are NEGOTIABLE and carry no figure, and are kept as such.
Five more sections price an operator's use of its surface, kept apart in data/oil/university_lands_surface.json
(2026-11-10):
  I.A    a new well location, by total measured depth with the horizontal section counted, and each more wellbore
         on the pad;
  I.B    a frac pit for fresh or produced water: NEGOTIABLE, a sum a square foot with a minimum, on a five-year
         contract;
  II     caliche or limestone used on its land or off it: NEGOTIABLE, a minimum a cubic yard;
  V.A    a road needing an easement: NEGOTIABLE, a minimum a rod (16.5 ft);
  VI.A and VII.A  a new pipeline easement: NEGOTIABLE, a minimum a rod by pipe size, for UL's own mineral lessees
         and for others.
Those tables run over page breaks, so each such section is cut from its heading to the next section's, with every
page's head and foot taken out first.

HOW IT IS READ. The PDF is kept as served under data/water/raw/university_lands/ (git-ignored), with its sha256 and the
date its server gives it. pdftotext -raw gives the schedule in reading order; each section is cut from its own heading
to the next page's heading, and each figure must be found there exactly once, in the schedule's own words, or nothing is
written. The effective date must be the same on the cover and at the foot of every page.

THE SECTIONS. UL's own GIS layer of its sections (services3.arcgis.com, UL_Section, layer 46), read whole and held to the
layer's count: 3,226 on 2026-11-09, with 2,112,338 acres measured here in EPSG:3083 against the 2.1 million acres UL
states, each kept with its block, its section and its county as the layer gives them (the county spelt as the platform
spells it; one the roster does not know stops the build). Two sections near Cisco carry neither a block nor a county,
and four Andrews County sections are each drawn in two parts; both are kept as drawn. UL's GIS page says its files are
"updated at the beginning of each month".

WHAT IT IS NOT. University Lands' charges for its own land: not a market price, not what water from a parcel near it would
fetch, and not what any other owner charges. Nor are its surface rates what an operator would pay a surface owner
near it. A section outline is UL's own drawing of its land, not a survey.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import email.utils
import hashlib
import json
import math
import os
import re
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402
from arcgis_pull import query                                      # noqa: E402
from build_facilities import _feature, _write, OVERLAYS            # noqa: E402
from counties import ROSTER                                        # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "university_lands")
OUT = os.path.join(ROOT, "data", "water", "university_lands_water.json")
OVERLAY = os.path.join(OVERLAYS, "university_lands.geojson")
VERSION = "university-lands-1"
SCHEDULE_URL = "https://universitylands.utsystem.edu/Content/Documents/Operations/Rate_Damage_Schedule.pdf?202601"
SCHEDULE_PAGE = "https://universitylands.utsystem.edu/Resources"
SCHEDULE_FILE = "Rate_Damage_Schedule.pdf"
LAYER = "https://services3.arcgis.com/8jYUORGmDUL39WkJ/arcgis/rest/services/UL_Section/FeatureServer/46"
GIS_PAGE = "https://universitylands.utsystem.edu/Resources/GIS"
PAGE = 2000
MIN_SECTIONS = 3000
ACRE_M2 = 4046.8564224
UA = "Mozilla/5.0 (ACRE AI; water layers)"
_CA = "/root/.ccr/ca-bundle.crt"
_ROSTER = {c.lower(): c for c in ROSTER}

# Each section's text runs from its heading to the next page's running head; each pattern must match there exactly once.
HEAD = "UNIVERSITY LANDS RATE AND DAMAGE SCHEDULE"
SECTIONS = {
    "IX": "IX. Water Pipeline Import / Export Fee",
    "XII": "XII. FRESH WATER AND SALES",
    "XIII": "XIII. SALT WATER DISPOSAL CONTRACTS (SWD)",
}
MONEY = r"\$(\d{1,3}(?:,\d{3})*(?:\.\d+)?)"
PATTERNS = {
    "pipeline": ("IX", r"maximum of (\d+)- ?years\)\. NEGOTIABLE FW [–-] Min\. " + MONEY + r" PW [–-] Min\. " + MONEY
                 + r"/bbl"),
    "sale": ("XII", r"1\. Water produced from University Lands for oil or gas well development including drilling & "
             r"completions, construction, road maintenance, etc\. " + MONEY + r"/bbl\."),
    "municipal": ("XII", r"A\. Water Sales Contracts \(Maximum (\d+)-year term\) Consideration 1\. Water for municipal use "
                  r"NEGOTIABLE"),
    "disposal": ("XIII", r"NEGOTIABLE Min\. Prepaid " + MONEY + r" for (\d+)-year term plus " + MONEY + r"/bbl\. for UL "
                 r"water and " + MONEY + r"/bbl\. for non UL water injected into the disposal well, or " + MONEY
                 + r" a month \(the greater of the two\)"),
}
EFFECTIVE = re.compile(r"Effective: ([A-Z][a-z]+ \d{1,2}, \d{4})")
COVER = re.compile(r"EFFECTIVE ([A-Z][a-z]+ \d{1,2}, \d{4})")


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str) -> tuple[bytes, str | None]:
    """(body, the server's Last-Modified as an ISO date) under the network rule: a 403 or 407 is refused at once."""
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=180, context=_ctx()) as r:
                body = r.read()
                n = r.headers.get("Content-Length")
                lm = r.headers.get("Last-Modified")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise netrule.Refused(f"{url}: refused ({e.code}), not retried") from e
            raise
        if n is not None and len(body) != int(n):
            raise ValueError(f"{len(body):,} bytes of the {int(n):,} stated")
        day = email.utils.parsedate_to_datetime(lm).date().isoformat() if lm else None
        return body, day
    return netrule.retry(once, url)


def fetch(raw: str = RAW) -> dict:
    """The schedule, written as served beside a note of its URL, sha256, server date and read date."""
    os.makedirs(raw, exist_ok=True)
    body, day = _get(SCHEDULE_URL)
    if not body.startswith(b"%PDF"):
        raise SystemExit(f"{SCHEDULE_URL} did not answer a PDF; nothing is written")
    with open(os.path.join(raw, SCHEDULE_FILE + ".part"), "wb") as fh:
        fh.write(body)
    os.replace(os.path.join(raw, SCHEDULE_FILE + ".part"), os.path.join(raw, SCHEDULE_FILE))
    note = {"url": SCHEDULE_URL, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body), "last_modified": day,
            "retrieved": _dt.date.today().isoformat()}
    with open(os.path.join(raw, SCHEDULE_FILE + ".json"), "w", encoding="utf-8") as fh:
        json.dump(note, fh, indent=1)
    return note


def _held(raw: str) -> tuple[bytes, dict]:
    p = os.path.join(raw, SCHEDULE_FILE)
    if not os.path.exists(p) or not os.path.exists(p + ".json"):
        raise SystemExit(f"{SCHEDULE_FILE} is not held under {os.path.relpath(raw, ROOT)}; run without --no-download")
    with open(p, "rb") as fh:
        body = fh.read()
    with open(p + ".json", encoding="utf-8") as fh:
        note = json.load(fh)
    if hashlib.sha256(body).hexdigest() != note.get("sha256"):
        raise SystemExit(f"{SCHEDULE_FILE} is not the file its note records; nothing is written")
    return body, note


def text_of(pdf: bytes) -> str:
    r = subprocess.run(["pdftotext", "-raw", "-", "-"], input=pdf, capture_output=True, check=True)
    return r.stdout.decode("utf-8", errors="replace")


def _flat(s: str) -> str:
    return " ".join(s.split())


def _section(flat: str, key: str) -> str:
    """One section's text, from its heading to the next page's running head. The contents page names the heading too,
    followed by its page ("IX. Water Pipeline Import / Export Fee Page 9"); that entry is not the section."""
    head = SECTIONS[key]
    at = [m.start() for m in re.finditer(re.escape(head) + r"(?! Page \d)", flat)]
    if len(at) != 1:
        raise SystemExit(f"the schedule holds its heading {head!r} {len(at)} times outside its contents, not once; "
                         "nothing is written")
    i = at[0]
    j = flat.find(HEAD, i + len(head))
    return flat[i:] if j < 0 else flat[i:j]


def _money(s: str) -> float:
    return float(s.replace(",", ""))


def parse(text: str) -> dict:
    """The schedule's water charges, each figure found once in its own section, and the effective date every page gives."""
    flat = _flat(text)
    feet = set(EFFECTIVE.findall(flat))
    cover = COVER.findall(flat)
    pages = len(EFFECTIVE.findall(flat))
    if len(feet) != 1 or cover != list(feet) or pages < 10:
        raise SystemExit(f"the schedule's effective dates disagree or are missing (pages {sorted(feet)}, cover {cover}); "
                         "nothing is written")
    effective = _dt.datetime.strptime(next(iter(feet)), "%B %d, %Y").date().isoformat()
    got: dict[str, tuple] = {}
    for name, (key, pat) in PATTERNS.items():
        hits = re.findall(pat, _section(flat, key))
        if len(hits) != 1:
            raise SystemExit(f"section {key}: its {name} figure is found {len(hits)} times, not once; the schedule's words "
                             "changed, and nothing is written")
        got[name] = hits[0] if isinstance(hits[0], tuple) else (hits[0],)
    years, fw, pw = got["pipeline"]
    sale = got["sale"][0]
    prepaid, term, ul_bbl, other_bbl, month = got["disposal"]
    out = {
        "effective": effective,
        "pages": pages,
        "water_for_oil_gas": {
            "usd_per_bbl": _money(sale), "section": "XII.B.1",
            "words": "Water produced from University Lands for oil or gas well development including drilling & "
                     "completions, construction, road maintenance, etc.",
            "terms": "Water Sales for Oil & Gas Development on University Leases: operators report each water well's "
                     "monthly meter reading by the 20th of the next month"},
        "pipeline_import_export": {
            "basis": "NEGOTIABLE", "fresh_min_usd": _money(fw), "produced_min_usd_per_bbl": _money(pw),
            "max_term_years": int(years), "section": "IX.1",
            "words": "Water sourced from an aquifer which is Imported onto and/or Exported from University Lands by "
                     "temporary or permanent pipeline or produced/blended/recycled water Exported from University Lands "
                     "by temporary or term Easement pipeline",
            "note": "the schedule writes the fresh-water minimum as \"FW – Min. $0.10\" and the produced-water one as "
                    "\"PW - Min. $0.15/bbl\""},
        "disposal": {
            "basis": "NEGOTIABLE", "prepaid_min_usd": _money(prepaid), "term_years": int(term),
            "usd_per_bbl_ul_water": _money(ul_bbl), "usd_per_bbl_other_water": _money(other_bbl),
            "or_usd_per_month": _money(month), "section": "XIII.A.1",
            "words": "Operator of University Oil and Gas Lease - Operates Water Disposal Well Located on the Lease - "
                     "Pipeline Transport Only; disposal of produced water from both University leases and "
                     "non-University leases by single or multiple operators",
            "note": "the greater of the per-barrel fees and the monthly sum; a new disposal well also pays a location fee"},
        "municipal": {"basis": "NEGOTIABLE", "max_term_years": int(got["municipal"][0]), "section": "XII.A.1"},
    }
    if not (0 < out["water_for_oil_gas"]["usd_per_bbl"] < 10):
        raise SystemExit(f"a water price of ${out['water_for_oil_gas']['usd_per_bbl']} a barrel is outside any reading of "
                         "the schedule; nothing is written")
    return out


# ---------------------------------------------------------------------------------------------------------- the surface rates
# What University Lands charges an operator on its land: a well location, a pipeline or road easement, caliche and a frac
# pit (2026-11-10). Each surface section runs from its heading to the next section's, read after every page's head and foot
# are taken out, since the pipeline tables run over a page break; each figure must be found there once.
SURFACE_OUT = os.path.join(ROOT, "data", "oil", "university_lands_surface.json")
SURFACE_VERSION = "university-lands-surface-1"
FURNITURE = re.compile(r"UNIVERSITY LANDS RATE AND DAMAGE SCHEDULE Rate & Damage Schedule \d+ Effective: [A-Z][a-z]+ "
                       r"\d{1,2}, \d{4} ?")
SURFACE_SECTIONS = {
    "I": ("I. WELL LOCATIONS AND OIL & GAS LEASE APPURTENANCES", "II. MATERIAL SALES"),
    "II": ("II. MATERIAL SALES", "III. GEOPHYSICAL PERMITS"),
    "V": ("V. ROADS", "VI. PIPELINE EASEMENT – UNIVERSITY LANDS MINERAL LESSEE"),
    "VI": ("VI. PIPELINE EASEMENT – UNIVERSITY LANDS MINERAL LESSEE",
           "VII. PIPELINE EASEMENTS - NON-UNIVERSITY LANDS MINERAL LESSEE"),
    "VII": ("VII. PIPELINE EASEMENTS - NON-UNIVERSITY LANDS MINERAL LESSEE", "VIII. MAINTENANCE OF ALL PIPELINE EASEMENTS"),
}
FT = r"([\d,]+)"
PIPE = (r"A\. New Pipeline Easement \(Maximum (\d+)-year term\) • All Pipe Sizes are Nominal • Ordinary Construction Damages "
        r"Included Consideration 1\. Less than (\d+) inches NEGOTIABLE Min\. " + MONEY + r"/rod 2\. (\d+) inches to Less than "
        r"(\d+) inches NEGOTIABLE Min\. " + MONEY + r"/rod 3\. (\d+) inches to Less than (\d+) inches NEGOTIABLE Min\. " + MONEY
        + r"/rod 4\. (\d+) inches or Greater NEGOTIABLE Min\. " + MONEY + r"/rod")
SURFACE_PATTERNS = {
    "locations": ("I", r"A\. New Location - Including Multiple Wellbores on Same Pad \(Same fees required for reentry of PA "
                  r"oil and gas wells\) Damages 1\. Less than " + FT + r" feet measured depth \(up to " + FT + r" sq\. ft\. "
                  r"damaged area\) " + MONEY + r" 2\. " + FT + r" feet to " + FT + r" feet measured depth \(up to " + FT
                  + r" sq\. ft\. damaged area\) " + MONEY + r" 3\. " + FT + r" feet to " + FT + r" feet measured depth \(up to "
                  + FT + r" sq\. ft\. damaged area\) " + MONEY + r" 4\. Greater than " + FT + r" feet measured depth \(up to "
                  + FT + r" sq\. ft\. damaged area\) " + MONEY + r" 5\. Each additional wellbore located on the same well pad "
                  + MONEY),
    "measured": ("I", r"LOCATION FEES ARE BASED ON TOTAL MEASURED DEPTH INCLUDING HORIZONTAL SECTION OF THE WELLBORE"),
    "frac_pits": ("I", r"B\. Frac Pit Sites • Requires a five \((\d+)\) year contract prior to construction\. .{0,400}? 1\. "
                  r"Fresh water frac pit NEGOTIABLE " + MONEY + r"/sq\. ft\. Min\. " + MONEY + r" 2\. Produced water frac pit "
                  r"NEGOTIABLE " + MONEY + r"/sq\. ft\. Min\. " + MONEY),
    "caliche": ("II", r"1\. Caliche or Limestone \(for use on University Lands\) NEGOTIABLE Min\. " + MONEY + r"/yd3 2\. "
                r"Caliche or Limestone \(for use off University Lands\) NEGOTIABLE Min\. " + MONEY + r"/yd3"),
    "roads": ("V", r"A\. Roads \(Maximum (\d+)-year term for roads requiring easements\) Consideration Damages 1\. Road "
              r"requiring an easement \(Not to exceed (\d+) ft\. width\) NEGOTIABLE Min\. " + MONEY + r"/rod"),
    "pipelines_ul": ("VI", PIPE),
    "pipelines_other": ("VII", PIPE),
}


def _surface_section(clean: str, key: str) -> str:
    """One surface section, from its heading to the next section's heading, in the text with its page heads and feet
    taken out. The headings are matched in capitals as the sections print them; the contents page gives them otherwise."""
    head, nxt = SURFACE_SECTIONS[key]
    at = [m.start() for m in re.finditer(r"(?<![IVX])" + re.escape(head), clean)]
    to = [m.start() for m in re.finditer(r"(?<![IVX])" + re.escape(nxt), clean)]
    if len(at) != 1 or len(to) != 1 or to[0] < at[0]:
        raise SystemExit(f"the schedule holds its heading {head!r} {len(at)} times and {nxt!r} {len(to)} times, not once "
                         "each in order; nothing is written")
    return clean[at[0]:to[0]]


def _ft(s: str) -> int:
    return int(s.replace(",", ""))


def _pipes(g: tuple) -> dict:
    years, a, r1, b1, b2, r2, c1, c2, r3, d, r4 = g
    if not (a == b1 and b2 == c1 and c2 == d):
        raise SystemExit(f"the pipeline sizes do not join ({a}; {b1}-{b2}; {c1}-{c2}; {d}+); nothing is written")
    rods = [_money(x) for x in (r1, r2, r3, r4)]
    if rods != sorted(rods) or not all(1 <= x <= 10_000 for x in rods):
        raise SystemExit(f"pipeline easement minimums of {rods} a rod are outside any reading of the schedule; nothing is "
                         "written")
    return {"basis": "NEGOTIABLE", "max_term_years": int(years),
            "sizes": [{"under_in": int(a), "min_usd_per_rod": rods[0]},
                      {"from_in": int(b1), "under_in": int(b2), "min_usd_per_rod": rods[1]},
                      {"from_in": int(c1), "under_in": int(c2), "min_usd_per_rod": rods[2]},
                      {"from_in": int(d), "min_usd_per_rod": rods[3]}],
            "note": "a new easement; pipe sizes nominal; ordinary construction damages included"}


def parse_surface(text: str, effective: str) -> dict:
    """The schedule's surface rates, each found once in its own section: a new well location by measured depth, a frac pit,
    caliche, a road easement and a new pipeline easement for UL's own mineral lessees and for others."""
    clean = FURNITURE.sub("", _flat(text))
    got: dict[str, tuple] = {}
    for name, (key, pat) in SURFACE_PATTERNS.items():
        hits = re.findall(pat, _surface_section(clean, key))
        if len(hits) != 1:
            raise SystemExit(f"section {key}: its {name} figures are found {len(hits)} times, not once; the schedule's words "
                             "changed, and nothing is written")
        got[name] = hits[0] if isinstance(hits[0], tuple) else (hits[0],)
    (a, sa, ua, b1, b2, sb, ub, c1, c2, sc, uc, d, sd, ud, add) = got["locations"]
    if not (_ft(a) == _ft(b1) and _ft(b2) + 1 == _ft(c1) and _ft(c2) == _ft(d)):
        raise SystemExit(f"the measured-depth tiers do not join ({a}; {b1}-{b2}; {c1}-{c2}; {d}+); nothing is written")
    fees = [_money(x) for x in (ua, ub, uc, ud)]
    if fees != sorted(fees) or not all(1_000 <= x <= 1_000_000 for x in fees + [_money(add)]):
        raise SystemExit(f"location fees of {fees} are outside any reading of the schedule; nothing is written")
    years, fw_sq, fw_min, pw_sq, pw_min = got["frac_pits"]
    road_years, road_width, road_rod = got["roads"]
    return {
        "effective": effective,
        "locations": {
            "section": "I.A", "basis": "damages",
            "words": "New Location - Including Multiple Wellbores on Same Pad (Same fees required for reentry of PA oil "
                     "and gas wells)",
            "measured_depth": "LOCATION FEES ARE BASED ON TOTAL MEASURED DEPTH INCLUDING HORIZONTAL SECTION OF THE "
                              "WELLBORE",
            "tiers": [{"md_ft_under": _ft(a), "damaged_sqft_up_to": _ft(sa), "usd": fees[0]},
                      {"md_ft_from": _ft(b1), "md_ft_to": _ft(b2), "damaged_sqft_up_to": _ft(sb), "usd": fees[1]},
                      {"md_ft_from": _ft(c1), "md_ft_to": _ft(c2), "damaged_sqft_up_to": _ft(sc), "usd": fees[2]},
                      {"md_ft_over": _ft(d), "damaged_sqft_up_to": _ft(sd), "usd": fees[3]}],
            "each_added_wellbore_usd": _money(add)},
        "frac_pits": {
            "section": "I.B", "basis": "NEGOTIABLE", "contract_years": int(years),
            "fresh_water": {"usd_per_sqft": _money(fw_sq), "min_usd": _money(fw_min)},
            "produced_water": {"usd_per_sqft": _money(pw_sq), "min_usd": _money(pw_min)},
            "note": "pit area measured from the outside base of the berm"},
        "caliche": {"section": "II.1-2", "basis": "NEGOTIABLE", "on_ul_min_usd_per_yd3": _money(got["caliche"][0]),
                    "off_ul_min_usd_per_yd3": _money(got["caliche"][1]), "note": "caliche or limestone"},
        "roads": {"section": "V.A.1", "basis": "NEGOTIABLE", "max_term_years": int(road_years),
                  "max_width_ft": int(road_width), "easement_min_usd_per_rod": _money(road_rod),
                  "note": "a road requiring an easement"},
        "pipelines": {"ul_lessee": dict(_pipes(got["pipelines_ul"]), section="VI.A"),
                      "other": dict(_pipes(got["pipelines_other"]), section="VII.A")},
    }


def sections() -> list[dict]:
    """Every section on UL's layer (GeoJSON in WGS84), held to the layer's own count."""
    n = int(query(LAYER, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(LAYER, {"where": "1=1", "outFields": "OBJECTID,blocknum,sectionnum,county", "returnGeometry": "true",
                          "outSR": "4326", "orderByFields": "OBJECTID", "resultOffset": len(out),
                          "resultRecordCount": PAGE, "f": "geojson"})
        got = d.get("features") or []
        if not got:
            raise SystemExit(f"UL's section layer stopped at {len(out):,} of the {n:,} it counts; nothing is written")
        out.extend(got)
    ids = {(f.get("properties") or {}).get("OBJECTID") for f in out}
    if n < MIN_SECTIONS or len(out) != n or len(ids) != n:
        raise SystemExit(f"{len(out):,} sections read against the {n:,} UL's layer counts (at least {MIN_SECTIONS:,} "
                         "expected); nothing is written")
    return out


def _county(v) -> str | None:
    if v is None or not str(v).strip():
        return None
    c = _ROSTER.get(str(v).strip().lower())
    if c is None:
        raise SystemExit(f"UL's layer names a county {v!r} the roster does not know; nothing is written")
    return c


def _clean(v) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s or None


_TO_M = None


def _acres(geom: dict) -> float:
    global _TO_M
    from shapely.geometry import shape
    from shapely.ops import transform
    if _TO_M is None:
        from pyproj import Transformer
        _TO_M = Transformer.from_crs(4326, 3083, always_xy=True).transform
    return transform(_TO_M, shape(geom)).area / ACRE_M2


def features(polys: list[dict]) -> list[dict]:
    feats = []
    for f in polys:
        p, g = f.get("properties") or {}, f.get("geometry")
        if not g:
            raise SystemExit(f"UL section {p.get('OBJECTID')} has no outline; nothing is written")
        ff = _feature(g, {"BLOCK": _clean(p.get("blocknum")), "SECTION": _clean(p.get("sectionnum")),
                          "COUNTY": _county(p.get("county")), "ACRES": round(_acres(g), 1)}, 0.5, nd=6)
        if ff is None:
            raise SystemExit(f"UL section {p.get('OBJECTID')}'s outline simplifies to nothing; nothing is written")
        feats.append(ff)
    return feats


def build(raw: str = RAW, do_download: bool = True, out: str = OUT, overlay: str = OVERLAY,
          surface_out: str | None = None) -> dict:
    surface_out = surface_out or SURFACE_OUT
    if do_download:
        fetch(raw)
    body, note = _held(raw)
    text = text_of(body)
    rates = parse(text)
    surface = parse_surface(text, rates["effective"])
    feats = features(sections())
    by: dict[str, int] = {}
    for f in feats:
        c = f["properties"]["COUNTY"] or "(none given)"
        by[c] = by.get(c, 0) + 1
    acres = sum(f["properties"]["ACRES"] for f in feats)
    if not math.isclose(acres, 2.1e6, rel_tol=0.1):
        raise SystemExit(f"UL's sections add to {acres:,.0f} acres, not about the 2.1 million it states; nothing is written")
    today = _dt.date.today().isoformat()
    ometa = {
        "source": "University Lands (The University of Texas System): its GIS layer of its sections (UL_Section)",
        "layer": LAYER, "page": GIS_PAGE,
        "cadence": "UL's GIS page: \"Files updated at the beginning of each month.\"",
        "simplified_m": 0.5,
        "fields": {"BLOCK": "the block, as the layer gives it", "SECTION": "the section, as the layer gives it",
                   "COUNTY": "the county, as the platform spells it (none for two sections near Cisco)",
                   "ACRES": "the outline's own area, measured in EPSG:3083"},
        "sections": len(feats), "acres": round(acres), "by_county": dict(sorted(by.items(), key=lambda kv: -kv[1])),
        "drawn_in_parts": len(_repeats(feats)),
        "is_not": "UL's own drawing of its land, not a survey; the Permanent University Fund's lands, which UL leases "
                  "and does not sell",
    }
    _write(overlay, feats, ometa)
    meta = {
        "version": VERSION,
        "source": "University Lands (The University of Texas System), Rate and Damage Schedule",
        "url": note["url"], "page": SCHEDULE_PAGE, "sha256": note["sha256"], "bytes": note["bytes"],
        "last_modified": note.get("last_modified"), "retrieved": note["retrieved"], "built": today,
        "published": rates["effective"],
        "overlay": "overlays/university_lands.geojson",
        "is_not": "University Lands' charges for its own land: not a market price, not what water from a parcel near it "
                  "would fetch, and not what any other owner charges",
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".part", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "rates": rates}, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(out + ".part", out)
    smeta = dict(meta, version=SURFACE_VERSION,
                 source="University Lands (The University of Texas System), Rate and Damage Schedule: its surface rates "
                        "(sections I.A, I.B, II, V.A, VI.A and VII.A)",
                 is_not="University Lands' charges for its own land: not a market rate, not what an operator would pay a "
                        "surface owner near it, and not what any other owner charges or is paid")
    os.makedirs(os.path.dirname(surface_out), exist_ok=True)
    with open(surface_out + ".part", "w", encoding="utf-8") as fh:
        json.dump({"meta": smeta, "rates": surface}, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(surface_out + ".part", surface_out)
    return {"meta": meta, "rates": rates, "overlay": ometa, "surface": surface}


def _repeats(feats: list[dict]) -> list[tuple]:
    seen: dict[tuple, int] = {}
    for f in feats:
        p = f["properties"]
        k = (p["BLOCK"], p["SECTION"], p["COUNTY"])
        seen[k] = seen.get(k, 0) + 1
    return [k for k, v in seen.items() if v > 1]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the schedule already held")
    a = ap.parse_args(argv)
    r = build(do_download=not a.no_download)
    w = r["rates"]
    print(f"Rate and Damage Schedule effective {w['effective']}: ${w['water_for_oil_gas']['usd_per_bbl']:.2f}/bbl for "
          f"water for oil and gas; pipeline minimums FW ${w['pipeline_import_export']['fresh_min_usd']:.2f}, PW "
          f"${w['pipeline_import_export']['produced_min_usd_per_bbl']:.2f}/bbl; disposal "
          f"${w['disposal']['usd_per_bbl_ul_water']:.2f}/bbl or ${w['disposal']['or_usd_per_month']:,.0f} a month")
    print(f"{r['overlay']['sections']:,} sections, {r['overlay']['acres']:,} acres → "
          f"{os.path.relpath(OVERLAY, ROOT)}")
    s = r["surface"]
    print(f"surface: a new well location ${s['locations']['tiers'][0]['usd']:,.0f} to "
          f"${s['locations']['tiers'][-1]['usd']:,.0f}; a new pipeline easement from "
          f"${s['pipelines']['ul_lessee']['sizes'][0]['min_usd_per_rod']:,.0f} a rod → {os.path.relpath(SURFACE_OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
