"""Re-read the produced-water chemistry row at each golden parcel from USGS's own workbook, apart from the builder
(round 6, step 54).

The USGS National Produced Waters Geochemical Database v3.0 workbook (USGS_NPWGDv3_excel.xlsx, ScienceBase item
64fa1e71d34ed30c2054ea11, downloaded whole) is read for its Texas samples: USGS's id, coordinates and how USGS placed them
(COORDAPX), the county USGS gives, the standardised formation (FORMSIMPLE), the sampled interval, the date as printed,
TDS with how it was obtained (TDSDESC) and chloride. A sample USGS placed only at a county, field or basin centroid is
never measured from; one with its own coordinate more than a mile outside its own county (the county polygons, EPSG:3083)
is a conflict and is not measured from either. Within 10 mi of the centroid: the count, the formations (the three with
the most samples, each with its median TDS and chloride and its sampled interval), the years sampled, the samples since
2010, those in the 1,000–9,999 mg/L band, the nearest sample; then the county's centroid-placed samples. No well name,
operator, permit holder, field or laboratory is read.

    python3 platform/qa/pw_chemistry_check.py platform/etl/golden/oilfield_parcels.json data/water/raw/pwgd/USGS_NPWGDv3_excel.xlsx data/boundaries/tx_counties.geojson OUT.json
"""
import json
import re
import statistics
import sys
from typing import Any, Iterator, cast

import openpyxl
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform
from shapely.prepared import prep

import qa_common as qa

COLS = ("IDUSGS", "STATE", "LATITUDE", "LONGITUDE", "COORDAPX", "COUNTY", "FORMSIMPLE", "DEPTHUPPER", "DEPTHLOWER", "DATESAMPLE", "TDS", "TDSDESC", "Cl")
OBTAINED = {"reported measured": "reported measured", "reported calculated": "reported calculated", "calculated": "calculated by USGS from the major ions"}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def date(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    m = re.match(r"^ca\.\s*((18|19|20)\d\d)$", s)
    return f"ca. {m.group(1)}" if m else (None if s in ("-9999", "") else s)


def key(c) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"(?i)\s+county$", "", str(c or "")).lower())


def samples(xlsx: str, counties: str) -> tuple[list[dict], list[dict]]:
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    with open(counties, encoding="utf-8") as fh:
        shapes = {key(f["properties"]["name"]): (lambda g: (g, prep(g)))(transform(to_m, shape(f["geometry"]))) for f in json.load(fh)["features"]}
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    rows = cast(Iterator[tuple[Any, ...]], wb[wb.sheetnames[0]].iter_rows(values_only=True))   # a cell's value, whatever it holds
    head = next(rows)
    ix = {h: i for i, h in enumerate(head) if h in COLS}
    placed, centroid = [], []
    for r in rows:
        if r[ix["STATE"]] != "Texas":
            continue
        apx = str(r[ix["COORDAPX"]] or "").strip()
        s = {"id": r[ix["IDUSGS"]], "lat": num(r[ix["LATITUDE"]]), "lon": num(r[ix["LONGITUDE"]]), "county": (r[ix["COUNTY"]] or "").strip(),
             "formation": r[ix["FORMSIMPLE"]], "top": num(r[ix["DEPTHUPPER"]]), "base": num(r[ix["DEPTHLOWER"]]), "sampled": date(r[ix["DATESAMPLE"]]),
             "tds": num(r[ix["TDS"]]), "how": str(r[ix["TDSDESC"]] or "").strip().lower(), "cl": num(r[ix["Cl"]])}
        if apx and apx != "Approximate location":            # placed at a county, field or basin centroid
            if apx == "Approximate location from county centroid":
                centroid.append(s)
            continue
        if s["lat"] is None or s["lon"] is None:
            continue
        hit = shapes.get(key(s["county"]))
        if hit is not None:
            pt = Point(to_m(s["lon"], s["lat"]))
            if not hit[1].contains(pt) and round(hit[0].distance(pt) / qa.MILE, 1) > 1.0:
                continue                                     # more than a mile outside its own county: a conflict
        placed.append(s)
    return placed, centroid


def n(v) -> str:
    return f"{round(v):,}"


def interval(top, base) -> str:
    if top is None:
        return ""
    return f"{n(top)} ft" if base is None or base == top else f"{n(top)}–{n(base)} ft"


def named(f) -> bool:
    return bool(f) and str(f).strip().lower() != "unknown"


def phrases(lat: float, lon: float, county: str, placed: list, centroid: list) -> list[str]:
    hits = sorted((qa.hav(lat, lon, s["lat"], s["lon"]), i) for i, s in enumerate(placed) if abs(s["lat"] - lat) < 0.3 and abs(s["lon"] - lon) < 0.3)
    hits = [(d, placed[i]) for d, i in hits if d <= 10 * qa.MILE]
    u = sum(1 for s in centroid if key(s["county"]) == key(county))
    out = []
    if hits:
        by: dict = {}
        for _, s in hits:
            by.setdefault(str(s["formation"]) if named(s["formation"]) else "unnamed formation", []).append(s)
        fs = sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        parts = []
        for name, ss in fs[:3]:
            tds = [s["tds"] for s in ss if s["tds"] is not None]
            cl = [s["cl"] for s in ss if s["cl"] is not None]
            spans = [(s["top"] if s["top"] is not None else s["base"], s["base"] if s["base"] is not None else s["top"]) for s in ss]
            spans = [(t, b) for t, b in spans if t is not None]
            chem = ([f"median TDS {n(statistics.median(tds))} mg/L"] if tds else []) + ([f"chloride {n(statistics.median(cl))}"] if cl else [])
            iv = interval(min(t for t, _ in spans), max(b for _, b in spans)) if spans else ""
            parts.append(f"{name} {len(ss):,}" + (f" ({'; '.join(x for x in (', '.join(chem), iv) if x)})" if chem or iv else ""))
        more = f", and {len(fs) - 3:,} more formation{'s' if len(fs) - 3 != 1 else ''}" if len(fs) > 3 else ""
        out.append(f"{len(hits):,} USGS-compiled sample{'s' if len(hits) != 1 else ''} of water produced with oil or gas within 10 mi of the centroid, "
                   f"from {len(fs):,} formation{'s' if len(fs) != 1 else ''} — " + ", ".join(parts) + more)
        years = [int(m.group(1)) for m in (re.search(r"((18|19|20)\d\d)", s["sampled"] or "") for _, s in hits) if m]
        if years:
            k = sum(1 for y in years if y >= 2010)
            out.append((f"sampled {min(years)}" if min(years) == max(years) else f"sampled {min(years)}–{max(years)}") + (f", {k:,} since 2010" if k else ", none since 2010"))
        band = sum(1 for _, s in hits if s["tds"] is not None and 1000 <= s["tds"] < 10000)
        if band:
            out.append(f"{band:,} in the 1,000–9,999 mg/L band")
        d, w = hits[0]
        mi = d / qa.MILE
        nb = f"the nearest {mi:.1f} mi away, " if mi >= 0.1 else "the nearest under 0.1 mi away, "
        nb += str(w["formation"]) if named(w["formation"]) else "in a formation the source does not name"
        iv = interval(w["top"], w["base"])
        if iv:
            nb += f" at {iv}"
        if w["tds"] is not None:
            nb += f", TDS {n(w['tds'])} mg/L" + (f" ({OBTAINED[w['how']]})" if w["how"] in OBTAINED else "")
        nb += f", sampled {w['sampled']}" if w["sampled"] else ", with no sample date in the database"
        out.append(nb)
    elif u:
        out.append("none of USGS's compiled samples with its own location lies within 10 mi of the centroid")
    if u:
        out.append(f"{u:,} more in {county} County {'is' if u == 1 else 'are'} placed only at the county's centroid and not measured from")
    return out


def main() -> int:
    placed, centroid = samples(sys.argv[2], sys.argv[3])
    print(f"{len(placed):,} Texas samples measured from, {len(centroid):,} at a county centroid")
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon, cty = p["record"]["location.lat"], p["record"]["location.lon"], p["record"]["parcel.county"]
        ph = phrases(lat, lon, cty, placed, centroid)
        results.append(qa.compare(name, "produced_water_chemistry", p["lines"].get("produced_water_chemistry"), ph, silent=not ph))
    return qa.report(results, sys.argv[4])


if __name__ == "__main__":
    sys.exit(main())
