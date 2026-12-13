"""The salinity_trend row re-read at each golden parcel from TWDB's own Groundwater Database download, apart from
build_gwdb.py, build_salinity_trends.py and salinitytrends.py (2026-11-16).

TWDB's "Full GWDB Database Download" (GWDBDownload.zip, from its Groundwater Data and Well Reports page), read whole and
by named columns: WellMain.txt for a state well number's position (LatitudeDD, LongitudeDD), its Aquifer, WellDepth and
WellType, and the four WaterQuality splits (Major, Minor, Combination, OtherUnassigned) for chloride (USGS 00940 total
or 00941 dissolved) and dissolved solids (70301 sum of constituents or 70300 residue at 180 C) in mg/L: the well, the
sample date (SampleDate, else SampleYear-SampleMonth-SampleDay where all three are given), SampleNumber, ParameterCode,
ParameterUnitOfMeasure, ParameterFlag and ParameterValue. One physical line is one record, split on the pipe and held
to its header's field count. The owner, the driller, the remarks, the other well numbers, the collecting entity, the
laboratory and the collection remarks are never read past the split.

The rule, as the store states it: on a date with two results for one parameter the later sample is kept (the higher
sample number, else the later line); a well's series needs two dates or more, the first and the latest at least three
years apart (365.25 days to a year); a rise is the latest result at least half again the first and at least 100 mg/L
above it, neither of them a less-than result. Within 3 mi of the centroid along the GRS80 ellipsoid (qa_common.hav):
how many wells and springs (WellType "Spring") have a series, how many of them rise, and the nearest that rises, with
its aquifer, depth and each rising parameter's first and latest results, written as the row writes them.

    python3 platform/qa/salinity_check.py GOLDEN ZIP OUT.json
        GOLDEN platform/etl/golden/oilfield_parcels.json; ZIP the download build_gwdb.py keeps,
        data/gwdb/raw/GWDBDownload.zip, or one downloaded the day the store was built
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import os
import sys
import zipfile
from collections import defaultdict
from typing import Iterator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

STORE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water",
                     "salinity_trends.json")
CODES = {"00940": "chloride", "00941": "chloride", "70301": "tds", "70300": "tds"}
LABEL = {"chloride": "chloride", "tds": "dissolved solids"}
SPLITS = ("WaterQualityMajor", "WaterQualityMinor", "WaterQualityCombination", "WaterQualityOtherUnassigned")
RADIUS_MI = 3.0
MIN_YEARS = 3.0
RISE_RATIO = 1.5
RISE_MGL = 100.0
WELL_COLS = ("StateWellNumber", "LatitudeDD", "LongitudeDD", "Aquifer", "WellDepth", "WellType")
QUALITY_COLS = ("StateWellNumber", "SampleDate", "SampleYear", "SampleMonth", "SampleDay", "SampleNumber",
                "ParameterCode", "ParameterUnitOfMeasure", "ParameterFlag", "ParameterValue")
MARKS = ("|00940|", "|00941|", "|70301|", "|70300|")     # a line holding none of the four codes is not split at all


def num(s: str) -> float | None:
    try:
        return float(s.strip()) if s.strip() else None
    except ValueError:
        return None


def lines(z: zipfile.ZipFile, table: str, cols: tuple[str, ...], marks: tuple[str, ...] = ()) -> Iterator[dict]:
    """Each record of a member as {column: value} for the columns named; a line of another width stops the read."""
    name = next((n for n in z.namelist() if n.endswith("/" + table + ".txt") and "ReadMe" not in n), None)
    if name is None:
        raise SystemExit(f"{table}.txt is not in the download")
    with z.open(name) as raw:
        fh = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
        head = fh.readline().rstrip("\r\n").split("|")
        missing = [c for c in cols if c not in head]
        if missing:
            raise SystemExit(f"{table}.txt has no column {missing}")
        ix = [(c, head.index(c)) for c in cols]
        for k, line in enumerate(fh, 2):
            if marks and not any(m in line for m in marks):
                continue
            f = line.rstrip("\r\n").split("|")
            if len(f) != len(head):
                raise SystemExit(f"{table}.txt line {k}: {len(f)} fields against its header's {len(head)}")
            yield {c: f[i] for c, i in ix}


def day(r: dict) -> str | None:
    s = r["SampleDate"].strip()[:10]
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        return s
    y, m, d = r["SampleYear"].strip(), r["SampleMonth"].strip(), r["SampleDay"].strip()
    if y.isdigit() and m.isdigit() and d.isdigit() and int(m) and int(d):
        return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
    return None


def years(a: str, b: str) -> float:
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days / 365.25


def near_wells(z: zipfile.ZipFile, points: dict) -> dict:
    """{parcel: [(metres, well, record)]} of the wells within the reach of each point, nearest first."""
    reach = RADIUS_MI * qa.MILE
    boxes = {k: qa.box(lat, lon, RADIUS_MI) for k, (lat, lon) in points.items()}
    out: dict = defaultdict(list)
    for r in lines(z, "WellMain", WELL_COLS):
        lat, lon = num(r["LatitudeDD"]), num(r["LongitudeDD"])
        if lat is None or lon is None:
            continue
        for k, (s, w, n, e) in boxes.items():
            if s <= lat <= n and w <= lon <= e:
                d = qa.hav(points[k][0], points[k][1], lat, lon)
                if d < reach:
                    rec = {"lat": lat, "lon": lon, "aquifer": r["Aquifer"].strip(), "depth": num(r["WellDepth"]),
                           "spring": r["WellType"].strip().lower() == "spring"}
                    out[k].append((d, r["StateWellNumber"].strip(), rec))
    for v in out.values():
        v.sort(key=lambda t: (t[0], t[1]))
    return out


def series(z: zipfile.ZipFile, wanted: set) -> dict:
    """{(well, parameter): {date: (sample number, line order, mg/L, less-than)}} for the wells wanted."""
    out: dict = defaultdict(dict)
    order = 0
    for table in SPLITS:
        for r in lines(z, table, QUALITY_COLS, MARKS):
            p = CODES.get(r["ParameterCode"].strip())
            well = r["StateWellNumber"].strip()
            if p is None or well not in wanted or not r["ParameterUnitOfMeasure"].strip().lower().startswith("mg/l"):
                continue
            v, d = num(r["ParameterValue"]), day(r)
            if v is None or d is None:
                continue
            order += 1
            sn = r["SampleNumber"].strip()
            rec = (int(sn) if sn.isdigit() else -1, order, v, "<" in r["ParameterFlag"])
            prev = out[(well, p)].get(d)
            if prev is None or rec[:2] > prev[:2]:
                out[(well, p)][d] = rec
    return out


def trend(byd: dict) -> dict | None:
    """A parameter's first and latest results, its sample dates and whether it rises; None without a series."""
    dates = sorted(byd)
    if len(dates) < 2 or years(dates[0], dates[-1]) < MIN_YEARS:
        return None
    (_n0, _o0, v0, lt0), (_n1, _o1, v1, lt1) = byd[dates[0]], byd[dates[-1]]
    return {"first": (dates[0], v0), "latest": (dates[-1], v1), "dates": len(dates),
            "rising": not lt0 and not lt1 and v1 >= RISE_RATIO * v0 and v1 - v0 >= RISE_MGL}


def phrases(wells: list, ser: dict) -> list[str]:
    rows = []
    for d, k, w in wells:
        t = {p: trend(ser[(k, p)]) for p in ("chloride", "tds") if (k, p) in ser}
        t = {p: x for p, x in t.items() if x}
        if t:
            rows.append((d, k, w, t))
    if not rows:
        return []
    n = len(rows)
    rising = [x for x in rows if any(v["rising"] for v in x[3].values())]
    r = len(rising)
    sp = sum(1 for x in rows if x[2]["spring"])
    which = (("rising" if r else "not rising") if n == 1 else f"{r:,} of them rising" if r else "none of them rising")
    springs = " (one of them a spring)" if sp == 1 else f" ({sp:,} of them springs)"
    what = (("spring" if sp else "well") if n == 1 else "wells and springs" + springs if sp else "wells")
    out = [f"within {RADIUS_MI:g} mi (TWDB groundwater database): {n:,} {what} sampled for chloride or dissolved "
           f"solids on dates at least three years apart, {which}"]
    if rising:
        d, k, w, t = rising[0]
        where = ", ".join(x for x in (w["aquifer"], f"{w['depth']:,.0f} ft deep" if w["depth"] else "") if x)
        out.append(f"the nearest rising: state well {k}" + (", a spring," if w["spring"] else "") +
                   f" at {d / qa.MILE:.1f} mi" + (f" ({where})" if where else ""))
        for p in ("chloride", "tds"):
            if p in t and t[p]["rising"]:
                (d0, v0), (d1, v1) = t[p]["first"], t[p]["latest"]
                out.append(f"{LABEL[p]} {v0:,.0f} mg/L on {d0} to {v1:,.0f} on {d1} ({t[p]['dates']} sample dates)")
    return out


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The GWDB download the store says its tables came from, by its sha256, and the day: of the store, its meta
    alone. The store gives no size, so the download is held by its sha256."""
    g = (qa.store_meta(path) or {}).get("gwdb") or {}
    if not g.get("zip_sha256"):
        return [], None
    name = str(g.get("source_url") or "the download").rsplit("/", 1)[-1]
    return [{"name": name, "sha256": g["zip_sha256"], "bytes": None}], str(g.get("retrieved") or "")[:10] or None


def main() -> int:
    golden, zpath, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(zpath, "rb") as fh:
        sha = hashlib.file_digest(fh, "sha256").hexdigest()
    print(f"{os.path.basename(zpath)}: {os.path.getsize(zpath):,} bytes, sha256 {sha[:16]}")
    mine = [{"name": os.path.basename(zpath), "sha256": sha, "bytes": os.path.getsize(zpath)}]
    print("the download held is " + qa.same_documents(mine, *store_read())[1])
    ps = qa.parcels(golden)
    points = {k: (p["record"]["location.lat"], p["record"]["location.lon"]) for k, p in ps.items()}
    with zipfile.ZipFile(zpath) as z:
        near = near_wells(z, points)
        wanted = {k for v in near.values() for _d, k, _w in v}
        print(f"{len(wanted):,} wells within {RADIUS_MI:g} mi of the {len(points)} parcels")
        ser = series(z, wanted)
    results = []
    for name, p in ps.items():
        ph = phrases(near.get(name, []), ser)
        results.append(qa.compare(name, "salinity_trend", p["lines"].get("salinity_trend"), ph, silent=not ph))
    return qa.report(results, out_path)


if __name__ == "__main__":
    sys.exit(main())
