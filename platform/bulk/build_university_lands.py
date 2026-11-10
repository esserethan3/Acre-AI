#!/usr/bin/env python3
"""University Lands' published charges for water on its land, and its sections → data/water/university_lands_water.json
and data/overlays/university_lands.geojson (+ .meta.json).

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
fetch, and not what any other owner charges. A section outline is UL's own drawing of its land, not a survey.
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


def build(raw: str = RAW, do_download: bool = True, out: str = OUT, overlay: str = OVERLAY) -> dict:
    if do_download:
        fetch(raw)
    body, note = _held(raw)
    rates = parse(text_of(body))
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
    return {"meta": meta, "rates": rates, "overlay": ometa}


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
    return 0


if __name__ == "__main__":
    sys.exit(main())
