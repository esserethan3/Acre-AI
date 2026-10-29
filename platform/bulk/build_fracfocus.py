#!/usr/bin/env python3
"""FracFocus's registry of hydraulic fracturing disclosures → data/water/fracfocus_tx.json.gz: Texas frac jobs, one row a
job, with the base water each used as disclosed.

    python3 platform/bulk/build_fracfocus.py [--zip data/water/raw/fracfocus/FracFocusCSV.zip] [--downloaded YYYY-MM-DD]

WHAT. FracFocus (the Ground Water Protection Council and the Interstate Oil and Gas Compact Commission) publishes every
hydraulic fracturing disclosure as a CSV download, FracFocusCSV.zip: one row per ingredient, each repeating its
disclosure's header — the well's API number, the job's start and end dates, its coordinates and their projection, the
state and county, and the total base water volume in gallons. Water is a header field, so only the header columns are
read. Statewide Rule 29 is why the volume is there: an operator must post "the total volume of water used in the hydraulic
fracturing treatment(s) of the well" (16 TAC §3.29(c)(2)(A)(viii)).

TERMS. Ethan accepted FracFocus's terms of use on 2026-10-29 (platform/docs/data-rights.md): "Downloaded data may be
aggregated or combined with other datasets, but the FracFocus data may not be altered in any way". So the download is the
source of record, kept byte for byte under data/water/raw/fracfocus/ (never in git) with its sha256 in this store's meta,
and what is built here is a separate, labelled dataset — Texas only, one row a job — credited to FracFocus and never
presented as FracFocus's own rows. This script only reads the zip. Nothing here fetches: the file host closes every plain
request from this environment, so a person downloads the zip in a browser, where clicking the link is the acceptance, and
places it under data/water/raw/fracfocus/. The date it was downloaded is the file's modification date unless --downloaded
states it.

WHAT IS KEPT, per Texas job: the API number (the 10-digit well key and the 14-digit number as filed), the job's start and
end dates, the latitude and longitude as filed and reprojected to NAD83 where the disclosure says NAD27, the county as
filed, the total base water and base non-water volumes in gallons (a zero or missing volume is None, never 0), and the
FracFocus version of the form. No operator, well name, supplier or ingredient is read.

CHECKS, from oilfield-water-new-sources.md §6. A job disclosed more than once — amended or uploaded again — carries the
same API number and job dates: the copy FracFocus modified last is kept and the others are counted, never summed. A job
whose point lies more than a mile outside the county it names is kept and flagged and is not measured from. A CSV that
carries the disclosure header (an API number and a job end date) must carry every column read here, or the build is
refused with the names rather than misread; any other table in the zip is listed in the meta by its column names and not
read.

WHAT IT IS NOT. A disclosure says what the operator reported pumping into one well on those dates: not water available to
anyone, not where the water came from, and not water a parcel holds. FracFocus 4.0 (December 1, 2023) added optional
water-source fields; their layout is not known here, so they are not read until the download is in hand and they can be
read by name.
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
import os
import re
import sys
import zipfile
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "fracfocus")
OUT = os.path.join(ROOT, "data", "water", "fracfocus_tx.json.gz")
SOURCE_URL = "https://www.fracfocus.org/data-download"
CREDIT = ("FracFocus Chemical Disclosure Registry (Ground Water Protection Council and Interstate Oil and Gas Compact "
          "Commission)")
CONFLICT_MI = 1.0
MILE_M = 1609.344
# The disclosure-header columns read, by FracFocus's own names, matched without regard to case or punctuation. A table
# that carries the first two is a disclosure table and must carry the rest.
IDENTITY = ("APINumber", "JobEndDate")
NEED = ("APINumber", "JobStartDate", "JobEndDate", "StateName", "CountyName", "Latitude", "Longitude", "Projection",
        "TotalBaseWaterVolume")
OPTIONAL = ("TotalBaseNonWaterVolume", "FFVersion", "DisclosureKey", "UploadKey", "DTMOD")
FIELDS = ["api10", "api14", "job_start", "job_end", "lat", "lon", "county", "water_gal", "nonwater_gal", "ff_version",
          "off_county_mi"]


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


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


def _stamp(v) -> str:
    """FracFocus's modification time as a sortable ISO string; '' where it gives none."""
    w = _when(v)
    return w.isoformat() if w else ""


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


def header_map(header: list[str]) -> dict[str, int] | None:
    """{FracFocus's column name: index} for a disclosure table; None for another table. SystemExit, naming what is
    missing, for a disclosure table that lacks a column read here."""
    ix = {_key(h): i for i, h in enumerate(header)}
    if not all(_key(c) in ix for c in IDENTITY):
        return None
    missing = [c for c in NEED if _key(c) not in ix]
    if missing:
        raise SystemExit(f"a disclosure table's header lacks {missing}: its layout differs from the one this builder "
                         "reads, so nothing is written — read the readme in the zip and map the names before building")
    return {c: ix[_key(c)] for c in (*NEED, *OPTIONAL) if _key(c) in ix}


_TO83: dict = {}


def _nad83(lon: float, lat: float, projection) -> tuple[float, float]:
    """A NAD27 point moved to NAD83 (EPSG:4267 → 4269); NAD83 and WGS84 points as filed."""
    if "27" not in str(projection or ""):
        return lon, lat
    if "t" not in _TO83:
        from pyproj import Transformer
        _TO83["t"] = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)
    return _TO83["t"].transform(lon, lat)


def read_zip(path: str) -> tuple[dict, Counter, list]:
    """({(api10, start, end): job}, counts, [the other tables by name and columns]) — the Texas disclosures, one per job,
    the copy modified last kept."""
    jobs: dict[tuple, dict] = {}
    seen: dict[tuple, set] = {}
    counts, other = Counter(), []
    with zipfile.ZipFile(path) as z:
        members = sorted(n for n in z.namelist() if n.lower().endswith(".csv"))
        for name in members:
            with z.open(name) as raw:
                rd = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))
                header = next(rd, None) or []
                m = header_map(header)
                if m is None:
                    other.append({"file": name, "columns": [h.strip() for h in header]})
                    continue
                counts["disclosure_files"] += 1
                if "DisclosureKey" not in m and "UploadKey" not in m:
                    counts["disclosure_files_without_a_disclosure_key"] += 1
                for r in rd:
                    counts["rows"] += 1

                    def g(c, r=r, m=m):
                        return r[m[c]] if c in m and m[c] < len(r) else None

                    if str(g("StateName") or "").strip().lower() != "texas":
                        continue
                    counts["texas_rows"] += 1
                    api10, api14 = _api(g("APINumber"))
                    start, end = _date(g("JobStartDate")), _date(g("JobEndDate"))
                    if not api10 or not end:
                        counts["texas_rows_without_api_or_end_date"] += 1
                        continue
                    k = (api10, start, end)
                    disclosure = str(g("DisclosureKey") or g("UploadKey") or "")
                    seen.setdefault(k, set()).add(disclosure)
                    mod = _stamp(g("DTMOD"))
                    have = jobs.get(k)
                    if have is not None and (have["_disclosure"] == disclosure or have["_mod"] >= mod):
                        continue                                       # the same disclosure's next ingredient, or an older copy
                    try:
                        lon, lat = _nad83(float(g("Longitude")), float(g("Latitude")), g("Projection"))
                    except (TypeError, ValueError):
                        lat = lon = None
                    jobs[k] = {"api10": api10, "api14": api14, "job_start": start, "job_end": end,
                               "lat": round(lat, 5) if lat is not None else None,
                               "lon": round(lon, 5) if lon is not None else None,
                               "county": re.sub(r"(?i)\s+county$", "", str(g("CountyName") or "").strip()).title() or None,
                               "water_gal": _num(g("TotalBaseWaterVolume")),
                               "nonwater_gal": _num(g("TotalBaseNonWaterVolume")),
                               "ff_version": str(g("FFVersion") or "").strip() or None,
                               "_disclosure": disclosure, "_mod": mod}
    if not counts["disclosure_files"]:
        raise SystemExit(f"{path} holds no CSV with FracFocus's disclosure header ({', '.join(IDENTITY)}): nothing is "
                         "written — read the readme in the zip and map the names before building")
    counts["texas_disclosures"] = sum(len(v) for v in seen.values())
    counts["jobs"] = len(jobs)
    counts["duplicate_disclosures_not_kept"] = counts["texas_disclosures"] - counts["jobs"]
    return jobs, counts, other


def place(jobs: dict) -> Counter:
    """Each job's distance outside the county it names, in miles (0.0 inside), from the county boundaries
    county_shapes.py reads; None where the point or the county is unknown."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import county_shapes                                                   # noqa: E402  (platform/bulk)
    names = {_key(n): n for n in county_shapes.shapes()}
    c = Counter()
    for j in jobs.values():
        n = names.get(_key(j["county"] or ""))
        if n is None or j["lat"] is None:
            j["off_county_mi"] = None
            c["not_tested"] += 1
            continue
        j["county"] = n
        j["off_county_mi"] = round(county_shapes.distance_m(n, j["lon"], j["lat"]) / MILE_M, 2)
        c["outside_by_more_than_a_mile" if j["off_county_mi"] > CONFLICT_MI else "placed"] += 1
    return c


def build(zip_path: str, downloaded: str | None = None) -> dict:
    jobs, counts, other = read_zip(zip_path)
    placed = place(jobs)
    rows = sorted(jobs.values(), key=lambda j: (j["county"] or "", j["api10"], j["job_end"] or ""))
    mods = [j["_mod"][:10] for j in rows if j["_mod"]]
    ends = [j["job_end"] for j in rows if j["job_end"]]
    if downloaded:
        got, got_from = downloaded, "stated when the store was built (--downloaded)"
    else:
        got = _dt.datetime.fromtimestamp(os.path.getmtime(zip_path), _dt.timezone.utc).date().isoformat()
        got_from = "the download's file modification date"
    meta = {
        "version": "fracfocus-tx-1",
        "credit": CREDIT,
        "source_url": SOURCE_URL,
        "source_of_record": {"file": os.path.relpath(zip_path, ROOT), "bytes": os.path.getsize(zip_path),
                             "sha256": _sha(zip_path),
                             "kept": "byte for byte, unaltered, under data/water/raw/fracfocus/ (never in git)"},
        "terms": ("accepted by Ethan on 2026-10-29: 'the FracFocus data may not be altered in any way', so the download is "
                  "the source of record and this is a separate dataset built from it, Texas only, one row a job, "
                  "credited to FracFocus and never presented as FracFocus's own rows"),
        "retrieved": got, "retrieved_from": got_from,
        "as_of": max(mods) if mods else None,
        "job_end_range": [min(ends), max(ends)] if ends else None,
        "built": _dt.date.today().isoformat(),
        "counts": dict(counts), "placement": dict(placed),
        "jobs_with_water": sum(1 for j in rows if j["water_gal"]),
        "other_tables_not_read": other,
        "dedup_rule": ("one row per well (10-digit API) and job dates; where a job was disclosed more than once the copy "
                       "FracFocus modified last is kept and the rest are counted, never summed"),
        "volume_rule": "a zero, blank or unreadable volume is None: no volume disclosed is not none used",
        "placement_rule": (f"a job more than {CONFLICT_MI:g} mi outside the county it names is kept, flagged and not "
                           "measured from"),
        "not_read": ("operator, well name, supplier, ingredients and, until their layout is read from the download, "
                     "FracFocus 4.0's water-source fields"),
        "is_not": ("what an operator disclosed pumping into one well on those dates: not water available to anyone, not "
                   "where the water came from, and not water any parcel holds"),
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
          f"({c.get('duplicate_disclosures_not_kept', 0):,} duplicate disclosures not kept; "
          f"{p.get('outside_by_more_than_a_mile', 0):,} placed more than {CONFLICT_MI:g} mi outside their county) → "
          f"{os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
