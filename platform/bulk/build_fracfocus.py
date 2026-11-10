#!/usr/bin/env python3
"""FracFocus's registry of hydraulic fracturing disclosures → data/water/fracfocus_tx.json.gz: Texas frac jobs, one row a
job, with the base water each used as disclosed.

    python3 platform/bulk/build_fracfocus.py [--zip data/water/raw/fracfocus/FracFocusCSV.zip] [--downloaded YYYY-MM-DD]

WHAT. FracFocus (the Ground Water Protection Council and the Interstate Oil and Gas Compact Commission) publishes every
hydraulic fracturing disclosure as a CSV download, FracFocusCSV.zip. Its readme ("FRACFOCUS DATA DICTIONARY - Last
updated: November 2023") names three tables, and the download of 2026-10-29 holds them:

    DisclosureList_#.csv     one row per disclosure: the well's API number, the job's start and end dates, its
                             coordinates and their projection, the state and county, the total base water and base
                             non-water volumes in gallons, and the FracFocus form version (FFVersion) — read
    WaterSource_#.csv        one row per water source a disclosure states (FracFocus 4.0, December 1, 2023): FracFocus's
                             category ("Produced Water", "Groundwater, < 1000TDS" ...) and its percent of the job's
                             water — read
    FracFocusRegistry_#.csv  one row per ingredient, each repeating its disclosure's header — never read

Statewide Rule 29 is why the volume is there: an operator must post "the total volume of water used in the hydraulic
fracturing treatment(s) of the well" (16 TAC §3.29(c)(2)(A)(viii)).

TERMS. Ethan accepted FracFocus's terms of use on 2026-10-29 (platform/docs/data-rights.md): "Downloaded data may be
aggregated or combined with other datasets, but the FracFocus data may not be altered in any way". So the download is the
source of record, kept byte for byte under data/water/raw/fracfocus/ (never in git) with its sha256 in this store's meta,
and what is built here is a separate, labelled dataset — Texas only, one row a job — credited to FracFocus and never
presented as FracFocus's own rows. This script only reads the zip. Nothing here fetches: the file host closes every plain
request from this environment, so a person downloads the zip in a browser, where clicking the link is the acceptance, and
places it under data/water/raw/fracfocus/ (since round 3, 2026-10-30, Ethan downloads it each month on his own computer and
Claude Code builds it there; the zip he keeps is the source of record, by its sha256, and nothing goes through Google). The
date it was downloaded is the file's modification date unless --downloaded states it; the date FracFocus wrote the export
is the disclosure table's own timestamp in the zip.

WHAT IS KEPT, per Texas job: the API number (the 10-digit well key and the 14-digit number as filed), the job's start and
end dates, the latitude and longitude as filed and reprojected to NAD83 where the disclosure says NAD27, the county as
filed, the total base water and base non-water volumes in gallons (a zero or missing volume is None, never 0), the
FracFocus version of the form, how many disclosures the job has, and the water sources it states. No operator, well name,
supplier or ingredient is read.

CHECKS, from oilfield-water-new-sources.md §6. A job disclosed more than once — amended or uploaded again — carries the
same API number and job dates, and is one row; its other disclosures are counted, never summed. The download carries no
modification time (DisclosureId is a random key), so "the copy modified last" cannot be read from it; the copies are
settled instead: a volume that only one copy states, or that every copy states alike, stands; where they differ, the copies
filed on the latest form version decide; where those disagree too, the job is kept with no volume and counted as a
conflict, never guessed (in the download of 2026-10-29, 1,578 Texas jobs have more than one disclosure and 254 end that
way). A job dated after FracFocus wrote the export (one Texas disclosure says 3012) is counted and left out. A job names
its county twice: the county filed with the disclosure (CountyName, typed by the operator) and the county its API number
codes (the Railroad Commission's, digits 3-5). A job whose point lies more than a mile outside both is kept and flagged
and is not measured from (1,067 Texas jobs in the download of 2026-10-29); a point within a mile of either agrees with a
record of the well's county and is measured from. Testing the filed county alone flagged 1,333: 266 of them typed a
neighbouring county (a median 5.4 mi out) while the point sits in the county the API number codes, and testing the API
county alone would flag 42 whose API number codes a county far off (a median 32 mi) while the point sits in the county
filed. A job whose copies place it more than a mile apart is also kept, flagged and not measured from (95 Texas jobs, 40
of them 5 mi or more): which copy is right cannot be told. Since round 4 (2026-10-30) either kind is measured from the
Railroad Commission's location for its API number where that lies inside, or within a mile of, a county the job names
(surface_casing.json.gz: the surface hole of a horizontal or directional well from RRC's GIS viewer, a vertical well's
bottom spot), marked placed_by "rrc_api" with FracFocus's own point kept beside it; the rest stay unmeasured. Positions are read in NAD83: a NAD27 point (89,446 Texas
disclosures, 5 spelled "Nad27") is moved by pyproj's EPSG:4267 to 4269 transform; NAD83 (32,205) and WGS84 (2,144) are
taken as filed, WGS84 standing within about 1-1.5 m of NAD83 in Texas, the size of the five-decimal rounding. A disclosure table
must carry every column read here, or the build is refused with the names rather than misread; the ingredient registry
and any other table are listed in the meta by their column names and not read.

WHAT IT IS NOT. A disclosure says what the operator reported pumping into one well on those dates: not water available to
anyone and not water a parcel holds. A water source is the category the operator chose on FracFocus's form, with its
share: not a measured quality, and not the well or pond the water came from.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import glob
import gzip
import hashlib
import io
import json
import math
import os
import re
import sys
import zipfile
from collections import Counter
from typing import Any, cast

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "fracfocus")
PLACES = 8                 # decimals kept of a position (round 8, step 73; five before)
OUT = os.path.join(ROOT, "data", "water", "fracfocus_tx.json.gz")
SOURCE_URL = "https://www.fracfocus.org/data-download"
CREDIT = ("FracFocus Chemical Disclosure Registry (Ground Water Protection Council and Interstate Oil and Gas Compact "
          "Commission)")
CONFLICT_MI = 1.0
MILE_M = 1609.344
# The columns read, by FracFocus's own names, matched without regard to case or punctuation. A table that carries the
# identity columns and no ingredient column is a disclosure table and must carry the rest; one that carries an ingredient
# column too is the ingredient registry, which repeats every disclosure's header once per ingredient and is never read.
IDENTITY = ("DisclosureId", "APINumber", "JobEndDate")
INGREDIENT = ("IngredientName", "CASNumber", "PurposeId")
NEED = ("DisclosureId", "APINumber", "JobStartDate", "JobEndDate", "StateName", "CountyName", "Latitude", "Longitude",
        "Projection", "TotalBaseWaterVolume")
OPTIONAL = ("TotalBaseNonWaterVolume", "FFVersion")
SOURCES = ("DisclosureId", "Description", "Percent")
FIELDS = ["api10", "api14", "job_start", "job_end", "lat", "lon", "county", "water_gal", "nonwater_gal", "ff_version",
          "off_county_mi", "copies", "volume_conflict", "place_conflict", "sources", "ff_lat", "ff_lon", "placed_by"]
# The Railroad Commission's location for a well's API number (build_surface_casing.py): the surface hole of a horizontal
# or directional well from RRC's GIS viewer, a vertical well's bottom spot. It places a job FracFocus's own point cannot.
RRC_POINTS = os.path.join(ROOT, "data", "water", "surface_casing.json.gz")
# For the wells that store does not hold, RRC's GIS viewer by API number (build_rrc_api_locations.py, round 5, step 44).
RRC_LOCATIONS = os.path.join(ROOT, "data", "water", "rrc_api_locations.json")


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _held_download(zip_path: str, out: str = OUT) -> tuple[str, str] | None:
    """(the download date, where it came from) as the store of record gives them, when that store was built from these
    very bytes (its source_of_record sha256); else None."""
    try:
        with gzip.open(out, "rt", encoding="utf-8") as fh:
            meta = json.load(fh).get("meta") or {}
    except (OSError, ValueError):
        return None
    rec = meta.get("source_of_record") or {}
    if meta.get("retrieved") and rec.get("sha256") == _sha(zip_path):
        return meta["retrieved"], meta.get("retrieved_from") or "the store this one replaced"
    return None


_FORMATS = ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d")


def _when(v) -> _dt.datetime | None:
    s = str(v or "").strip().split(".")[0]
    for fmt in _FORMATS:
        try:
            return _dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _date(v) -> str | None:
    w = _when(v)
    return w.date().isoformat() if w else None


def _num(v) -> float | None:
    """A volume as filed: a zero, blank or unreadable value is None — no volume disclosed is not none used."""
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def _api(v) -> tuple[str | None, str | None]:
    """(10-digit well key, 14-digit number) for a Texas API number (state code 42); (None, None) otherwise."""
    d = re.sub(r"\D", "", str(v or ""))
    if len(d) < 10 or not d.startswith("42"):
        return None, None
    return d[:10], d.ljust(14, "0")[:14]


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def classify(header: list[str]) -> tuple[str, dict | None]:
    """('disclosures', {column: index}) for a disclosure table, ('sources', {column: index}) for the water-source table,
    ('ingredients', None) for the ingredient registry, ('other', None) for anything else. SystemExit, naming what is
    missing, for a disclosure table that lacks a column read here."""
    ix = {_key(h): i for i, h in enumerate(header)}
    if all(_key(c) in ix for c in IDENTITY):
        if any(_key(c) in ix for c in INGREDIENT):
            return "ingredients", None
        missing = [c for c in NEED if _key(c) not in ix]
        if missing:
            raise SystemExit(f"a disclosure table's header lacks {missing}: its layout differs from the one this builder "
                             "reads, so nothing is written — read the readme in the zip and map the names before building")
        return "disclosures", {c: ix[_key(c)] for c in (*NEED, *OPTIONAL) if _key(c) in ix}
    if all(_key(c) in ix for c in SOURCES):
        return "sources", {c: ix[_key(c)] for c in SOURCES}
    return "other", None


_TO83: dict = {}


def _nad83(lon: float, lat: float, projection) -> tuple[float, float]:
    """A NAD27 point moved to NAD83 (EPSG:4267 → 4269); NAD83 and WGS84 points as filed."""
    if "27" not in str(projection or ""):
        return lon, lat
    if "t" not in _TO83:
        from pyproj import Transformer
        _TO83["t"] = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)
    return _TO83["t"].transform(lon, lat)


def _rows(z: zipfile.ZipFile, name: str):
    with z.open(name) as raw:
        rd = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))
        yield next(rd, None) or []
        yield from rd


def _ver(v) -> int:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return 0


def _apart_mi(a: dict, b: dict) -> float:
    """Miles between two copies' points; 0.0 where either has none."""
    if None in (a["lat"], a["lon"], b["lat"], b["lon"]):
        return 0.0
    from pyproj import Geod                       # along the GRS80 ellipsoid, as the rows measure (round 7, step 62)
    return Geod(ellps="GRS80").inv(a["lon"], a["lat"], b["lon"], b["lat"])[2] / MILE_M


def settle(copies: list[dict]) -> dict:
    """One job from its disclosures. The record is the copy filed on the latest form version, then the one stating a
    volume, then the first by its key. The volume: one that only one copy states, or that every copy states alike;
    else the one the latest version's copies state alike; else none, and the job is a conflict."""
    top = max(c["ver"] for c in copies)
    order = sorted(copies, key=lambda c: (-c["ver"], c["water"] is None, c["id"]))
    stated = {c["water"] for c in copies if c["water"]}
    latest = {c["water"] for c in copies if c["ver"] == top and c["water"]}
    vol = next(iter(stated)) if len(stated) == 1 else (next(iter(latest)) if len(latest) == 1 else None)
    basis = next((c for c in order if vol is not None and c["water"] == vol), order[0])
    srcs = basis["sources"] or next((c["sources"] for c in order if c["sources"]), None)
    apart = max((_apart_mi(a, b) for a in copies for b in copies), default=0.0)
    return {**{k: basis[k] for k in ("api10", "api14", "job_start", "job_end", "lat", "lon", "county", "ff_version")},
            "water_gal": vol, "nonwater_gal": basis["nonwater"], "copies": len(copies),
            "volume_conflict": True if len(stated) > 1 and vol is None else None,
            "place_conflict": True if apart > CONFLICT_MI else None, "sources": srcs}


def read_zip(path: str) -> tuple[dict, Counter, list, str | None]:
    """({(api10, start, end): job}, counts, [every table: its file, role and columns], the export date) — the Texas
    disclosures settled into one row a job, each with the water sources it states."""
    counts, tables = Counter(), []
    found: dict[tuple, list] = {}
    sources: dict[str, list] = {}
    stamps = []
    with zipfile.ZipFile(path) as z:
        for info in sorted((i for i in z.infolist() if i.filename.lower().endswith(".csv")), key=lambda i: i.filename):
            rows = _rows(z, info.filename)
            header = next(rows)
            role, m = classify(header)
            tables.append({"file": info.filename, "role": role, "columns": [h.strip() for h in header]})
            if role == "sources":
                assert m is not None                  # classify maps the columns of every table it names
                for r in rows:
                    if len(r) <= max(m.values()):
                        continue
                    pct = _num(r[m["Percent"]])
                    label = str(r[m["Description"]] or "").strip()
                    if label and pct is not None:
                        sources.setdefault(r[m["DisclosureId"]].strip(), []).append([label, round(pct, 2)])
                        counts["water_source_rows"] += 1
                continue
            if role != "disclosures":
                continue
            assert m is not None                      # classify maps the columns of every table it names
            counts["disclosure_files"] += 1
            stamps.append(_dt.datetime(*info.date_time).date().isoformat())
            for r in rows:
                counts["rows"] += 1

                def g(c, r=r, m=m) -> Any:
                    return r[m[c]] if c in m and m[c] < len(r) else None

                if str(g("StateName") or "").strip().lower() != "texas":
                    continue
                counts["texas_disclosures"] += 1
                api10, api14 = _api(g("APINumber"))
                start, end = _date(g("JobStartDate")), _date(g("JobEndDate"))
                if not api10 or not end:
                    counts["texas_disclosures_without_api_or_end_date"] += 1
                    continue
                try:
                    lon, lat = _nad83(float(g("Longitude")), float(g("Latitude")), g("Projection"))
                except (TypeError, ValueError):
                    lat = lon = None
                found.setdefault((api10, start, end), []).append({
                    "id": str(g("DisclosureId") or "").strip(), "ver": _ver(g("FFVersion")),
                    "api10": api10, "api14": api14, "job_start": start, "job_end": end,
                    "lat": round(lat, PLACES) if lat is not None else None, "lon": round(lon, PLACES) if lon is not None else None,
                    "county": re.sub(r"(?i)\s+county$", "", str(g("CountyName") or "").strip()).title() or None,
                    "water": _num(g("TotalBaseWaterVolume")), "nonwater": _num(g("TotalBaseNonWaterVolume")),
                    "ff_version": str(g("FFVersion") or "").strip() or None})
    if not counts["disclosure_files"]:
        raise SystemExit(f"{path} holds no CSV with FracFocus's disclosure header ({', '.join(IDENTITY)}, and no "
                         "ingredient column): nothing is written — read the readme in the zip and map the names before "
                         "building")
    export = max(stamps) if stamps else None
    jobs = {}
    for k, copies in found.items():
        if export and k[2] > export:
            counts["texas_disclosures_dated_after_the_export"] += len(copies)
            continue
        for c in copies:
            c["sources"] = sources.get(c["id"])
        jobs[k] = settle(copies)
        if k[1] and k[1] > k[2]:
            counts["jobs_starting_after_they_end"] += 1
    counts["jobs"] = len(jobs)
    counts["jobs_with_more_than_one_disclosure"] = sum(1 for j in jobs.values() if j["copies"] > 1)
    counts["duplicate_disclosures_not_kept"] = sum(j["copies"] - 1 for j in jobs.values())
    counts["volume_conflicts"] = sum(1 for j in jobs.values() if j["volume_conflict"])
    counts["place_conflicts"] = sum(1 for j in jobs.values() if j["place_conflict"])
    counts["jobs_with_water_sources"] = sum(1 for j in jobs.values() if j["sources"])
    counts["water_source_lists_not_totalling_100"] = sum(1 for j in jobs.values() if j["sources"]
                                                         and abs(sum(p for _l, p in j["sources"]) - 100) >= 0.5)
    return jobs, counts, tables, export


def place(jobs: dict) -> Counter:
    """Each job's distance outside the nearer of the two counties it names, in miles (0.0 inside either): the county filed
    with the disclosure and the county its API number codes, from the county boundaries county_shapes.py reads; None where
    the point is unknown or neither county is."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import county_shapes                                                   # noqa: E402  (platform/bulk)
    from build_tx_map import FIPS_NAME                                     # noqa: E402  (Texas API county codes are FIPS's)
    names = {_key(n): n for n in county_shapes.shapes()}
    by_code = {str(k)[-3:]: v for k, v in FIPS_NAME.items() if v in county_shapes.shapes()}
    c = Counter()
    for j in jobs.values():
        n = names.get(_key(j["county"] or ""))
        a = by_code.get(str(j["api10"] or "")[2:5])
        if n is not None:
            j["county"] = n
        if j["lat"] is None or (n is None and a is None):
            j["off_county_mi"] = None
            c["not_tested"] += 1
            continue
        # names and by_code hold only counties the shapes hold, so a distance is always measured
        off = {k: cast(float, county_shapes.distance_m(k, j["lon"], j["lat"])) / MILE_M for k in (n, a) if k is not None}
        j["off_county_mi"] = round(min(off.values()), 2)
        if n is not None and a is not None and n != a:
            c["filed_county_not_the_api_county"] += 1
        if n is not None and a is not None:
            out_n, out_a = off[n] > CONFLICT_MI, off[a] > CONFLICT_MI
            if out_n and not out_a:
                c["outside_the_filed_county_only"] += 1
            elif out_a and not out_n:
                c["outside_the_api_county_only"] += 1
        c["outside_by_more_than_a_mile" if j["off_county_mi"] > CONFLICT_MI else "placed"] += 1
    return c


def _unmeasured(j: dict) -> bool:
    """A job place() leaves unmeasured for a reason a location could settle: its point more than a mile outside both
    counties it names, or its copies more than a mile apart."""
    return j["lat"] is not None and (bool(j["place_conflict"])
                                     or (j["off_county_mi"] is not None and j["off_county_mi"] > CONFLICT_MI))


def place_by_api(jobs: dict, path: str | None = None, locations: str | None = None) -> tuple[Counter, Counter, dict]:
    """(how each unmeasured job fared, the jobs placed by county named, what was read): each job place() leaves
    unmeasured is placed instead at the Railroad Commission's location for its API number, where that location lies
    inside, or within a mile of, either county the job names: from the casing store, else from RRC's GIS viewer
    (rrc_api_locations.json). FracFocus's own point is kept beside it (ff_lat, ff_lon) and the job is marked placed_by
    "rrc_api"; off_county_mi stays the distance of FracFocus's point."""
    path = path or RRC_POINTS
    locations = locations or RRC_LOCATIONS
    c, by = Counter(), Counter()
    if not os.path.exists(path):
        c["rrc_locations_not_held"] = sum(1 for j in jobs.values() if _unmeasured(j))
        return c, by, {"store": os.path.relpath(path, ROOT), "held": False}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    sc = float((d.get("meta") or {}).get("position_scale") or 1e5)        # the RRC stores' own unit: 10^5 unless they say
    pts = {f"{a:08d}": (y / sc, x / sc) for a, y, x in zip(d.get("api") or [], d.get("lat") or [], d.get("lon") or [])
           if a and a > 0 and y is not None and x is not None}
    more, more_read = {}, {"store": os.path.relpath(locations, ROOT), "held": os.path.exists(locations)}
    if more_read["held"]:
        with open(locations, encoding="utf-8") as fh:
            lo = json.load(fh)
        sl = float((lo.get("meta") or {}).get("position_scale") or 1e5)
        more = {a: (y / sl, x / sl) for a, y, x in zip(lo.get("api") or [], lo.get("lat") or [], lo.get("lon") or [])
                if a not in pts and y is not None and x is not None}
        more_read.update({"sha256": _sha(locations)[:16], "wells": len(more), "retrieved": (lo.get("meta") or {}).get("retrieved")})
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import county_shapes                                                   # noqa: E402  (platform/bulk)
    from build_tx_map import FIPS_NAME                                     # noqa: E402
    names = {_key(n): n for n in county_shapes.shapes()}
    by_code = {str(k)[-3:]: v for k, v in FIPS_NAME.items() if v in county_shapes.shapes()}
    for j in jobs.values():
        if not _unmeasured(j):
            continue
        key = str(j["api10"] or "")[2:10]
        p, held_in = (pts[key], "casing_store") if key in pts else (more[key], "viewer") if key in more else (None, None)
        if p is None:
            c["no_rrc_location_held"] += 1
            continue
        named = [k for k in (names.get(_key(j["county"] or "")), by_code.get(str(j["api10"] or "")[2:5])) if k is not None]
        if not named:
            c["no_county_to_test"] += 1
            continue
        if min(cast(float, county_shapes.distance_m(k, p[1], p[0])) for k in named) / MILE_M > CONFLICT_MI:
            c["rrc_location_outside_too"] += 1
            continue
        j["ff_lat"], j["ff_lon"] = j["lat"], j["lon"]
        j["lat"], j["lon"] = round(p[0], PLACES), round(p[1], PLACES)
        j["placed_by"] = "rrc_api"
        c["placed_by_rrc_location"] += 1
        c[f"placed_from_{held_in}"] += 1
        by[named[0]] += 1
    return c, by, {"store": os.path.relpath(path, ROOT), "held": True, "sha256": _sha(path)[:16], "wells": len(pts),
                   "viewer_positions": more_read}


def build(zip_path: str, downloaded: str | None = None, rrc_points: str | None = None, rrc_locations: str | None = None) -> dict:
    jobs, counts, tables, export = read_zip(zip_path)
    placed = place(jobs)
    by_api, by_api_county, rrc_read = place_by_api(jobs, rrc_points, rrc_locations)
    rows = sorted(jobs.values(), key=lambda j: (j["county"] or "", j["api10"], j["job_end"] or ""))
    ends = [j["job_end"] for j in rows if j["job_end"]]
    held = _held_download(zip_path)
    if downloaded:
        got, got_from = downloaded, "stated when the store was built (--downloaded)"
    elif held:
        # Round 9, step 80: a rebuild from the same bytes keeps the date the store already gives the download. Without
        # this, the rebuild that took the eight-decimal positions read the zip's file time in UTC (02:43 on 10-30)
        # and moved every row's "as downloaded" date off the stated 2026-10-29.
        got, got_from = held
    else:
        got = _dt.datetime.fromtimestamp(os.path.getmtime(zip_path), _dt.timezone.utc).date().isoformat()
        got_from = "the download's file modification date"
    meta = {
        "version": "fracfocus-tx-5",
        "credit": CREDIT,
        "source_url": SOURCE_URL,
        "source_of_record": {"file": os.path.relpath(zip_path, ROOT), "bytes": os.path.getsize(zip_path),
                             "sha256": _sha(zip_path),
                             "kept": ("byte for byte, unaltered, by Ethan on his own computer, placed under "
                                      "data/water/raw/fracfocus/ to build (never in git)")},
        "terms": ("accepted by Ethan on 2026-10-29: 'the FracFocus data may not be altered in any way', so the download is "
                  "the source of record and this is a separate dataset built from it, Texas only, one row a job, "
                  "credited to FracFocus and never presented as FracFocus's own rows"),
        "retrieved": got, "retrieved_from": got_from,
        "as_of": export, "as_of_from": "the disclosure table's own timestamp in the zip: the day FracFocus wrote the export",
        "job_end_range": [min(ends), max(ends)] if ends else None,
        "built": _dt.date.today().isoformat(),
        "counts": dict(counts), "placement": dict(placed),
        "placed_by_api": dict(by_api), "placed_by_api_by_county": dict(sorted(by_api_county.items())),
        "rrc_locations": rrc_read,
        "jobs_with_water": sum(1 for j in rows if j["water_gal"]),
        "tables": tables,
        "dedup_rule": ("one row per well (10-digit API) and job dates, its other disclosures counted and never summed. The "
                       "download carries no modification time, so a job's copies are settled: a volume that only one copy "
                       "states, or every copy states alike, stands; where they differ, the copies filed on the latest form "
                       "version (FFVersion) decide; where those disagree too, the job is kept with no volume and counted as "
                       "a conflict. The record is the copy on the latest form version, then the one stating the volume kept"),
        "date_rule": "a job ending after the day FracFocus wrote the export is counted and left out: the date cannot be so",
        "volume_rule": "a zero, blank or unreadable volume is None: no volume disclosed is not none used",
        "placement_rule": (f"a job more than {CONFLICT_MI:g} mi outside both the county filed with it and the county its "
                           f"API number codes, or whose copies place it more than {CONFLICT_MI:g} mi apart, is kept and "
                           f"flagged; it is measured from the Railroad Commission's location for its API number "
                           f"(surface_casing.json.gz, else rrc_api_locations.json from RRC's GIS viewer) where that lies "
                           f"inside, or within {CONFLICT_MI:g} mi of, either "
                           f"county, marked placed_by 'rrc_api' with FracFocus's own point kept as ff_lat and ff_lon, and "
                           f"otherwise not measured from; off_county_mi is the distance of FracFocus's point outside the "
                           f"nearer of the two"),
        "datum_rule": ("positions in NAD83: NAD27 moved by pyproj's EPSG:4267 to 4269 transform; NAD83 and WGS84 taken as "
                       "filed (WGS84 within about 1-1.5 m of NAD83 in Texas)"),
        "precision_rule": (f"each job's own point kept to {PLACES} decimals, as FracFocus gives it (a NAD27 point after its "
                           f"move). Five, until round 8, step 73, put a Stanton job 0.03 m inside a 5-mile ring that its "
                           f"own point lies 0.31 m outside. A job placed by API number carries the RRC store's own "
                           f"precision: eight decimals in surface_casing.json.gz and rrc_api_locations.json since "
                           f"round 9, step 80 (five before)"),
        "sources_rule": ("FracFocus 4.0's WaterSource table: each category a disclosure names, in FracFocus's own words, "
                         "with its percent of the job's water, as filed; a list that does not total 100% is kept as filed"),
        "not_read": "operator, well name, the TVD, and the ingredient registry (suppliers, trade names and ingredients)",
        "is_not": ("what an operator disclosed pumping into one well on those dates, and the category it chose for where "
                   "the water came from: not water available to anyone, not a measured quality, and not water any parcel "
                   "holds"),
        "fields": FIELDS}
    return {"meta": meta, "jobs": [[j.get(f) for f in FIELDS] for j in rows]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", help="the FracFocus CSV download (default: the newest .zip under data/water/raw/fracfocus/)")
    ap.add_argument("--downloaded", help="the date the zip was downloaded, YYYY-MM-DD (default: its modification date)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    z = a.zip or max(glob.glob(os.path.join(RAW, "*.zip")), key=os.path.getmtime, default=None)
    if not z or not os.path.exists(z):
        print(f"no FracFocus download under {os.path.relpath(RAW, ROOT)}/: download FracFocusCSV.zip from {SOURCE_URL} "
              "in a browser (the click is the acceptance of its terms) and place it there")
        return 1
    if a.downloaded:
        _dt.date.fromisoformat(a.downloaded)
    doc = build(z, a.downloaded)
    tmp = a.out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, a.out)
    c, p = doc["meta"]["counts"], doc["meta"]["placement"]
    print(f"{c.get('rows', 0):,} rows read, {c.get('texas_disclosures', 0):,} Texas disclosures → {c.get('jobs', 0):,} jobs "
          f"({c.get('duplicate_disclosures_not_kept', 0):,} duplicate disclosures not kept, {c.get('volume_conflicts', 0):,} jobs whose "
          f"copies disagree on the volume; {c.get('jobs_with_water_sources', 0):,} state their water sources; "
          f"{p.get('outside_by_more_than_a_mile', 0):,} placed more than {CONFLICT_MI:g} mi outside both counties they name) → "
          f"{os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
