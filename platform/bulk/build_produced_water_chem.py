#!/usr/bin/env python3
"""Produced-water chemistry for Texas, from the USGS National Produced Waters Geochemical Database v3.0
→ data/water/produced_water_chem.json.gz.

    python3 platform/bulk/build_produced_water_chem.py

WHAT THE SOURCE IS. A USGS compilation of the chemistry of water produced with oil and gas — formation water sampled at
the well — from 1879 to 2022, 113,135 samples nationally in v3.0 (December 27, 2023), 18,844 of them in Texas. It is a
data release on ScienceBase (item 64fa1e71d34ed30c2054ea11, DOI 10.5066/P9DSRCZJ) with no query service: the workbook
is downloaded whole into data/water/raw/pwgd/ (gitignored) and read here. Most Texas samples are old — the large
USGSBREIT compilation runs through the mid-century — and the store keeps each sample's own date so the line can say so.

WHAT IS KEPT, per Texas sample: USGS's sample id (IDUSGS, which USGS says changes between versions), the coordinates
and how USGS placed them, the county USGS assigns, the 14-digit API number where the source gave one, the basin, the
standardised formation (FORMSIMPLE) and the formation as reported, the perforated interval, the sample date as printed,
TDS with how it was obtained (reported measured, reported calculated, or calculated by USGS from the major ions), the
major ions (Na, K, Ca, Mg, Cl, SO4, HCO3), Br, Li, Ba, Sr, B and total iron, the well type, the play type and the input
dataset. Every value is in mg/L as USGS converted it; a blank is not measured, never zero. The release carries no
censoring flag in these columns, so a value is the concentration as published.

WHAT IS NOT READ. The well name, operator and permit holder (no operator is carried, as everywhere else), the field,
the laboratory, the township-range text and the remarks.

WHERE A SAMPLE IS. USGS placed 2,797 Texas samples only at a county, field or basin centroid where the source gave no
location. Those carry their kind and are never measured from: a centroid is not a well. "Approximate location" is the
source's own coordinate, approximate as USGS says; it is kept and named. Every sample with its own coordinate is then
tested against the county USGS gives it, and how far outside that county it falls is kept: as read, 2,102 of 16,047
fall outside, half of them by more than 18 miles — mostly approximate ones. Which is wrong, the point or the county,
cannot be told from the record, so a sample more than a mile outside its own county is a conflict: kept, counted, and
never measured from. Within a mile is boundary rounding at the source's precision.

WHAT A RECORD IS NOT. The chemistry of one sample from one well and formation on one date: not this parcel's produced
water, not what a well drilled nearby would make, and not a treatment or disposal design.

Source: Blondes, M.S., and others, 2019, U.S. Geological Survey National Produced Waters Geochemical Database (ver. 3.0,
December 2023): U.S. Geological Survey data release, https://doi.org/10.5066/P9DSRCZJ (public domain).
"""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import os
import re
import statistics
import sys
import urllib.request
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "produced_water_chem.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "pwgd")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
ITEM = "64fa1e71d34ed30c2054ea11"
ITEM_URL = f"https://www.sciencebase.gov/catalog/item/{ITEM}?format=json"
WORKBOOK = "USGS_NPWGDv3_excel.xlsx"
DOI = "https://doi.org/10.5066/P9DSRCZJ"
UA = "ACRE AI (reading the USGS produced-water geochemistry release)"
LOC = {None: "exact", "Approximate location": "approx", "Approximate location from county centroid": "county",
       "Approximate location from field centroid": "field",
       "Approximate location from the centroid of the relevant basin within the State boundary": "basin"}
PLACED = ("exact", "approx")
CONFLICT_MI = 1.0                 # a point this far outside its own county disagrees with it; nearer is boundary rounding
TDS_KIND = {"reported measured": "measured", "reported calculated": "reported calculated", "calculated": "calculated"}
IONS = ("Na", "K", "Ca", "Mg", "Cl", "SO4", "HCO3", "Br", "Li", "Ba", "Sr", "B", "FeTot")
NOT_READ = ["WELLNAME", "OPERATOR", "PERMIT", "FIELD", "FIELDCODE", "LAB", "TOWNRANGE", "LOC", "REMARKS"]
FIELDS = ["id", "lat", "lon", "located", "county", "api", "basin", "formation", "formation_reported", "top_ft", "base_ft",
          "sampled", "tds", "tds_obtained", *IONS, "well_type", "play_type", "input_dataset", "off_county_mi"]
F = {n: i for i, n in enumerate(FIELDS)}


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=900) as r:
        return r.read()


def fetch() -> tuple[dict, str]:
    """The release's item record and the local workbook path, downloading the workbook when the cached size differs."""
    item = json.loads(_get(ITEM_URL))
    f = next(x for x in item.get("files") or [] if x.get("name") == WORKBOOK)
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, WORKBOOK)
    if not (os.path.exists(path) and os.path.getsize(path) == int(f.get("size") or -1)):
        body = _get(f["downloadUri"])
        with open(path + ".tmp", "wb") as fh:
            fh.write(body)
        os.replace(path + ".tmp", path)
    return item, path


def _coord(v):
    """A coordinate as the workbook holds it, to eight decimals (round 9, step 80): _num's four decimals would move a
    point by up to about 11 m."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 8)
    f = _num(v)
    return None if f is None else round(float(f), 8)


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 4) if isinstance(v, float) else int(v)
    s = str(v).strip().replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _date(v) -> str | None:
    """The sample date as printed: ISO where the source gave a day, else what it gave ('ca. 2016')."""
    if v is None:
        return None
    s = str(v).strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    m = re.match(r"^ca\.\s*((18|19|20)\d\d)$", s)
    return f"ca. {m.group(1)}" if m else s


def _county_test():
    """off(county, lat, lon) → miles outside that county (0.0 inside), or None for a county the boundaries do not hold.
    Measured in EPSG:3083 (Texas Centric Albers Equal Area), so a mile is a mile anywhere in the state."""
    from pyproj import Transformer
    from shapely.geometry import Point, shape
    from shapely.ops import transform
    from shapely.prepared import prep
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    shapes = {}
    for f in feats:
        p = f.get("properties") or {}
        n = p.get("NAME") or p.get("name")
        if n:
            g = transform(to_m, shape(f["geometry"]))
            shapes[re.sub(r"[^a-z]", "", n.lower())] = (g, prep(g))

    def off(county, lat, lon):
        hit = shapes.get(re.sub(r"[^a-z]", "", str(county or "").lower()))
        if hit is None:
            return None
        pt = Point(to_m(lon, lat))
        return 0.0 if hit[1].contains(pt) else round(hit[0].distance(pt) / 1609.344, 1)
    return off


def build(out_path: str = OUT) -> dict:
    import openpyxl
    item, path = fetch()
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = wb[wb.sheetnames[0]].iter_rows(values_only=True)
    head = next(rows)
    ix = {h: i for i, h in enumerate(head)}
    missing = [c for c in ("IDUSGS", "STATE", "LATITUDE", "LONGITUDE", "COORDAPX", "COUNTY", "TDS", "TDSDESC", *IONS) if c not in ix]
    if missing:
        raise SystemExit(f"the workbook has no {missing} column; the release's layout changed. Nothing is written")
    off = _county_test()
    out, read, unknown_loc = [], 0, Counter()
    for r in rows:
        read += 1
        if r[ix["STATE"]] != "Texas":
            continue
        apx = r[ix["COORDAPX"]]
        if apx not in LOC:
            unknown_loc[apx] += 1
        loc = LOC.get(apx, "approx")
        lat, lon = _coord(r[ix["LATITUDE"]]), _coord(r[ix["LONGITUDE"]])
        county = (r[ix["COUNTY"]] or "").strip() or None
        miles = off(county, lat, lon) if loc in PLACED and lat is not None and lon is not None and county else None
        api = re.sub(r"\D", "", str(r[ix["API"]] or "")) or None
        desc = str(r[ix["TDSDESC"]] or "").strip().lower()
        out.append([
            r[ix["IDUSGS"]], lat, lon, loc, county, api if api and len(api) == 14 else None,
            r[ix["BASIN"]], r[ix["FORMSIMPLE"]], r[ix["FORMATION"]],
            _num(r[ix["DEPTHUPPER"]]), _num(r[ix["DEPTHLOWER"]]), _date(r[ix["DATESAMPLE"]]),
            _num(r[ix["TDS"]]), TDS_KIND.get(desc),
            *[_num(r[ix[c]]) for c in IONS],
            r[ix["WELLTYPE"]], r[ix["PLAYTYPE"]], r[ix["IDDB"]], miles,
        ])
    if unknown_loc:
        raise SystemExit(f"COORDAPX values this builder does not know: {dict(unknown_loc)}. Nothing is written")
    out.sort(key=lambda s: (s[F["county"]] or "", s[F["id"]] or 0))
    years = [int(m.group(1)) for s in out if s[F["sampled"]] for m in [re.search(r"((18|19|20)\d\d)", s[F["sampled"]])] if m]
    tds = [s[F["tds"]] for s in out if s[F["tds"]] is not None]
    mi = [s[F["off_county_mi"]] for s in out]
    rev = next((d.get("dateString") for d in item.get("dates") or [] if str(d.get("type")).lower() == "revision"), None)
    today = _dt.date.today().isoformat()
    meta = {
        "version": "produced-water-chem-1",
        "source": "USGS National Produced Waters Geochemical Database v3.0 (Blondes and others), ScienceBase data release",
        "doi": DOI,
        "item": ITEM_URL.replace("?format=json", ""),
        "release_revised": rev,
        "workbook": WORKBOOK,
        "workbook_sha256": sha,
        "retrieved": today,
        "read": read,
        "samples": len(out),
        "fields": FIELDS,
        "layout": ("samples: [IDUSGS, lat, lon, located (exact | approx | county | field | basin), county, API (14 digits or "
                   "null), basin, formation (FORMSIMPLE), formation as reported, top of sampled interval ft, base ft, "
                   "sampled (as printed), TDS mg/L, TDS obtained (measured | reported calculated | calculated), "
                   + ", ".join(f"{c} mg/L" for c in IONS) + ", well type, play type, input dataset, miles outside "
                   "the county USGS gives (0.0 inside; null where not tested)] — positions in fields"),
        "ions": list(IONS),
        "located": dict(Counter(s[F["located"]] for s in out).most_common()),
        "placed": sum(1 for m in mi if m is not None and m <= CONFLICT_MI),
        "placed_means": ("exact and approx carry the source's own coordinates (approx as USGS marks them) and are measured "
                         f"from only where the point lies inside, or within {CONFLICT_MI:g} mi of, the county USGS gives; county, "
                         "field and basin are a centroid USGS assigned where the source gave none, counted by county and "
                         "never measured from"),
        "county_check": {"tested": sum(1 for m in mi if m is not None),
                         "inside": sum(1 for m in mi if m == 0.0),
                         f"outside_by_{CONFLICT_MI:g}_mi_or_less": sum(1 for m in mi if m and m <= CONFLICT_MI),
                         "conflicts": sum(1 for m in mi if m and m > CONFLICT_MI),
                         "conflicts_by_kind": dict(Counter(s[F["located"]] for s, m in zip(out, mi) if m and m > CONFLICT_MI)),
                         "conflict_median_mi": statistics.median([m for m in mi if m and m > CONFLICT_MI] or [0]),
                         "county_not_in_texas": sorted({s[F["county"]] for s in out if s[F["located"]] in PLACED
                                                        and s[F["lat"]] is not None and s[F["off_county_mi"]] is None}),
                         "rule": (f"a point more than {CONFLICT_MI:g} mi outside its own county disagrees with the record: kept "
                                  "and counted, never measured from, because which is wrong cannot be told from it")},
        "tds_obtained": dict(Counter(s[F["tds_obtained"]] or "missing" for s in out).most_common()),
        "tds_mg_l": {"min": min(tds), "median": statistics.median(tds), "max": max(tds),
                     "brackish_band_1000_9999": sum(1 for t in tds if 1000 <= t < 10000)} if tds else {},
        "sampled_years": {"first": min(years), "median": statistics.median(years), "last": max(years),
                          "since_2010": sum(1 for y in years if y >= 2010), "with_a_date": len(years)} if years else {},
        "by_basin": dict(Counter(s[F["basin"]] for s in out).most_common()),
        "formations": len({s[F["formation"]] for s in out}),
        "by_input_dataset": dict(Counter(s[F["input_dataset"]] for s in out).most_common()),
        "not_read": NOT_READ,
        "values": ("mg/L as USGS converted them (the release converted ppm); a blank is not measured, never zero; the release "
                   "carries no censoring flag in these columns, so a value is the concentration as published"),
        "is_not": ("the chemistry of one sample from one well and formation on one date: not this parcel's produced water, "
                   "not what a well drilled nearby would make, and not a treatment or disposal design"),
    }
    store = {"meta": meta, "samples": out}
    raw = json.dumps(store, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    with gzip.open(out_path + ".tmp", "wb", compresslevel=9) as fh:
        fh.write(raw)
    os.replace(out_path + ".tmp", out_path)
    cc = meta["county_check"]
    print(f"{len(out):,} Texas samples of {read:,} read ({meta['placed']:,} placed by their own coordinates; "
          f"{cc['conflicts']:,} of {cc['tested']:,} tested lie more than {CONFLICT_MI:g} mi outside their county); median TDS {meta['tds_mg_l'].get('median')} mg/L; "
          f"sampled {meta['sampled_years'].get('first')}–{meta['sampled_years'].get('last')} → {os.path.relpath(out_path, ROOT)} "
          f"({os.path.getsize(out_path) / 1e6:.1f} MB)")
    return store


if __name__ == "__main__":
    sys.exit(0 if build() else 1)
