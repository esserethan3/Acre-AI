"""A reader for the drilling-permit and frac-water-ahead rows, apart from build_drilling_permits.py, build_fracfocus.py,
build_oil_wells.py, drillingpermits.py and fracahead.py: RRC's Drilling Permit Master, its Full Wellbore file and
FracFocus's disclosure table as held, and the positions RRC publishes, read live.

    python3 platform/qa/drilling_permits_check.py platform/etl/golden/oilfield_parcels.json OUT.json

WHAT IT READS.
    daf804      data/water/raw/rrc_permits/daf804.txt.gz, held to the size its download note gives: each 510-byte
                permit master record (02) sliced at the positions the Drilling Permit Master Tapes manual (OGA049)
                gives for the permit number, sequence, type of application, the issued, spud and expired dates, the
                directional and horizontal flags and the API number, and nowhere else (no lease name, operator,
                survey, free text or cancellation field)
    dbf900      data/water/raw/rrc_wellbore/dbf900.txt.gz: the segment code, the root's API number (segment 01,
                columns 3-10) and each filing's completion date (segment 03, columns 40-47), and nothing else
    FracFocus   DisclosureList_1.csv in data/water/raw/fracfocus/FracFocusCSV.zip: the disclosure id, API number, job
                dates, state, county, coordinates and their projection, base water and form version, by column index
                (no operator, well name, supplier or ingredient)
    counties    data/boundaries/tx_counties.geojson, for the mile a FracFocus job may lie outside a county it names
    positions   RRC's GIS viewer, read live: layer 9's surface holes and layer 1's permitted locations (SYMNUM 2), the
                API number and NAD83 position only, by envelope around each parcel and then each API number's first
                feature by OBJECTID; RRC's bottom locations on the Texas Open Data Portal (uumf-5r4y), the first in API
                order, for a well neither layer places

THE RULES IT READS BY. A permit's original filing (sequence 99, or the highest on file; of two such, the earlier
issued) gives its issue date, type and API number, else the earliest issue date any filing gives; the latest spud date
any filing gives is its spud date; its latest filing (the lowest sequence) gives its expiry and flags. A date is read
from 1900 to the file's download date (an expiry to five years after it). A permit counts in the ten years to the
file's own date (its listed date, where that is not after the download) where it was issued, or a well spudded under
it, in them. A well sits at its surface hole on layer 9; a horizontal or directional one nowhere else; any other at its
permitted location on layer 1, else its bottom spot. A FracFocus job is a Texas API number to ten digits and its start
and end dates, one ending after the export's own date left out, NAD27 moved to NAD83; its volume one copy states or
all state alike, else the one its copies on the latest form version state alike, else none; it is measured from its
own point where that lies within a mile of the county filed or the county its API number codes and its copies lie
within a mile of each other. A play's median job is over the measured jobs with a volume that ended in the 24 months
to FracFocus's file, on a well any horizontal new-hole permit of the ten years names (placed or not), each in the play
the design read's place rule names. A well permitted horizontally in the 24 months, not expired, is reached where a
FracFocus job on it ended, or a completion filed for it is dated, on or after its latest permit's issue date.

The rows' phrases are written as the rows give them and held to the row text the golden file keeps (qa_common). No
operator, lease, well or field name is read or printed.
"""
from __future__ import annotations

import calendar
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import statistics
import sys
import urllib.parse
import zipfile
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qc                                                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PERMITS = os.path.join(ROOT, "data", "water", "raw", "rrc_permits", "daf804.txt.gz")
WELLBORE = os.path.join(ROOT, "data", "water", "raw", "rrc_wellbore", "dbf900.txt.gz")
FRACFOCUS = os.path.join(ROOT, "data", "water", "raw", "fracfocus", "FracFocusCSV.zip")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
VIEWER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{}/query"
YEARS, MONTHS, MIN_PLAY_JOBS, REACH_MI = 10, 24, 50, 10.0
GAL_PER_ACRE_FOOT = 325_851.43
NEW_HOLE, RECOMPLETE = ("01", "07"), "14"
FF_COLS = ("DisclosureId", "APINumber", "JobStartDate", "JobEndDate", "StateName", "CountyName", "Latitude",
           "Longitude", "Projection", "TotalBaseWaterVolume", "FFVersion")


def _ymd(s: str, latest: dt.date) -> int:
    """CCYYMMDD as an int where it is a calendar date from 1900 to `latest`, else 0."""
    if not s.isdigit() or s == "00000000":
        return 0
    try:
        d = dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return 0
    return int(s) if dt.date(1900, 1, 1) <= d <= latest else 0


def _iso(v: int) -> str:
    s = f"{int(v):08d}"
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def months_before(asof: str, months: int) -> int:
    """The date `months` before asof (YYYY-MM-DD) as YYYYMMDD, the day held where the month has it, else its last."""
    y, m, d = int(asof[:4]), int(asof[5:7]), int(asof[8:10])
    y2, m2 = divmod(y * 12 + (m - 1) - months, 12)
    return y2 * 10000 + (m2 + 1) * 100 + min(d, calendar.monthrange(y2, m2 + 1)[1])


# ---------------------------------------------------------------- the Drilling Permit Master
def file_dates(path: str) -> tuple[str, str]:
    """(the file's own date, the day it was downloaded) from its download note, the file held to the size it gives."""
    note = json.load(open(path + ".json", encoding="utf-8"))
    if int(note.get("bytes") or -1) != os.path.getsize(path):
        raise SystemExit(f"{path}: {os.path.getsize(path):,} bytes, not the {note.get('bytes')} its note records")
    got = str(note.get("downloaded") or "")[:10]
    listed = str(note.get("listed_modified") or "")[:10]
    return (listed if listed and listed <= got else got), got


def permits(path: str, got: str) -> dict[str, dict[str, Any]]:
    """{permit number: {api, issued, type, spud, expired, hz, dr}} from every filing in the file."""
    g = dt.date.fromisoformat(got)
    latest, exp_latest = g, dt.date(g.year + 5, g.month, min(g.day, 28 if g.month == 2 else g.day))
    filings: dict[str, list[tuple]] = {}
    with gzip.open(path, "rb") as fh:
        for raw in fh:
            r = raw.rstrip(b"\r\n").decode("latin-1")
            if len(r) != 510 or r[:2] != "02":
                raise SystemExit(f"a record that is not a 510-byte permit master segment: {len(r)} bytes, "
                                 f"type {r[:2]!r}")
            filings.setdefault(r[2:9], []).append((int(r[9:11]), _ymd(r[129:137], latest), r[65:67],
                                                   _ymd(r[153:161], latest), _ymd(r[178:186], exp_latest),
                                                   r[493] == "Y", r[481] == "Y", r[502:510]))
    out: dict[str, dict[str, Any]] = {}
    for num, fs in filings.items():
        top = max(f[0] for f in fs)
        orig = min((f for f in fs if f[0] == top), key=lambda f: f[1] or 99999999)
        last = min(fs, key=lambda f: f[0])
        out[num] = {"api": orig[7], "issued": orig[1] or min((f[1] for f in fs if f[1]), default=0), "type": orig[2],
                    "spud": max(f[3] for f in fs), "expired": last[4], "hz": last[5], "dr": last[6]}
    return out


# ---------------------------------------------------------------- the Full Wellbore file
def completions(path: str, apis: set[str]) -> dict[str, str]:
    """{API: the latest completion date any filing of the bore gives, YYYY-MM-DD} for the API numbers asked."""
    out: dict[str, str] = {}
    cur = None
    with gzip.open(path, "rb") as fh:
        for raw in fh:
            t = raw[:2]
            if t == b"01":
                a = raw[2:10].decode("ascii", "replace")
                cur = a if a in apis else None
            elif t == b"03" and cur is not None:
                d = raw[39:47].decode("ascii", "replace")
                if d.isdigit() and d != "00000000" and f"{d[:4]}-{d[4:6]}-{d[6:]}" > out.get(cur, ""):
                    out[cur] = f"{d[:4]}-{d[4:6]}-{d[6:]}"
    return out


# ---------------------------------------------------------------- FracFocus
def _ffday(s: str) -> str | None:
    for f in ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(s.strip(), f).date().isoformat()
        except ValueError:
            continue
    return None


def _gal(s: str) -> float | None:
    try:
        v = float(s.replace(",", "").strip())
    except ValueError:
        return None
    return v if v > 0 else None


def ff_jobs(path: str) -> tuple[str, dict[tuple, list]]:
    """(the export's own date, {(api10, start, end): [(id, version, lat, lon, county, gallons), ...]})."""
    from pyproj import Transformer
    t27 = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)
    z = zipfile.ZipFile(path)
    export = dt.date(*z.getinfo("DisclosureList_1.csv").date_time[:3]).isoformat()
    out: dict[tuple, list] = {}
    with z.open("DisclosureList_1.csv") as raw:
        rd = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))
        head = [h.strip() for h in next(rd)]
        if any(c not in head for c in FF_COLS):
            raise SystemExit(f"DisclosureList_1.csv lacks {[c for c in FF_COLS if c not in head]}")
        ix = {c: head.index(c) for c in FF_COLS}
        for r in rd:
            if len(r) <= max(ix.values()) or r[ix["StateName"]].strip().lower() != "texas":
                continue
            d, e = re.sub(r"\D", "", r[ix["APINumber"]]), _ffday(r[ix["JobEndDate"]])
            if len(d) < 10 or not d.startswith("42") or not e or e > export:
                continue
            try:
                lon, lat = float(r[ix["Longitude"]]), float(r[ix["Latitude"]])
                if "27" in r[ix["Projection"]]:
                    lon, lat = t27.transform(lon, lat)
            except ValueError:
                lat = lon = None
            v = r[ix["FFVersion"]].strip()
            out.setdefault((d[:10], _ffday(r[ix["JobStartDate"]]), e), []).append(
                (r[ix["DisclosureId"]].strip(), int(v) if v.isdigit() else 0, lat, lon, r[ix["CountyName"]].strip(),
                 _gal(r[ix["TotalBaseWaterVolume"]])))
    return export, out


def settle(copies: list) -> tuple[float | None, tuple]:
    """(the job's volume or None, the record copy: the latest form version's, then one stating the volume kept)."""
    top = max(c[1] for c in copies)
    stated = {c[5] for c in copies if c[5]}
    latest = {c[5] for c in copies if c[1] == top and c[5]}
    vol = next(iter(stated)) if len(stated) == 1 else next(iter(latest)) if len(latest) == 1 else None
    order = sorted(copies, key=lambda c: (-c[1], c[5] is None, c[0]))
    return vol, next((c for c in order if vol is not None and c[5] == vol), order[0])


class Counties:
    """Texas's counties in Albers (EPSG:3083) metres, by name and by the FIPS code an API number carries."""

    def __init__(self, path: str):
        from pyproj import Transformer
        from shapely.geometry import shape
        from shapely.ops import transform
        alb = Transformer.from_crs(4269, 3083, always_xy=True)
        self.to_m = lambda x, y, z=None: alb.transform(x, y)
        self.by_name: dict[str, Any] = {}
        self.by_code: dict[str, Any] = {}
        for f in json.load(open(path, encoding="utf-8"))["features"]:
            g = transform(self.to_m, shape(f["geometry"]))
            self.by_name[re.sub(r"[^a-z0-9]", "", str(f["properties"]["name"]).lower())] = g
            self.by_code[str(f["properties"]["fips"])[-3:]] = g

    def outside_mi(self, county: str, api10: str, lat: float, lon: float) -> float | None:
        from shapely.geometry import Point
        key = re.sub(r"[^a-z0-9]", "", re.sub(r"(?i)\s+county$", "", county).lower())
        named = [g for g in (self.by_name.get(key), self.by_code.get(api10[2:5])) if g is not None]
        if not named:
            return None
        p = Point(*self.to_m(lon, lat))
        return min(g.distance(p) for g in named) / qc.MILE


def play_of(lat: float, lon: float) -> str:
    """The play by place, as the design read's rule gives it where no field name is read."""
    if lon > -95.2 and lat > 31.0:
        return "Haynesville"
    if 27.5 <= lat <= 30.2 and -100.6 <= lon <= -96.0:
        return "Eagle Ford"
    if lon < -100.4 and lat > 30.6:
        return "Permian (Delaware)" if lon < -102.75 else "Permian (Midland)"
    return "other"


def play_medians(export: str, jobs: dict, horizontal: set[str], counties: Counties) -> tuple[dict, dict]:
    """({play: (n, p25, median, p75)}, counts) over the measured horizontal jobs with a volume of the 24 months."""
    t0 = _iso(months_before(export, MONTHS))
    gal: dict[str, list[float]] = {}
    n = {"in_window": 0, "with_volume": 0, "horizontal": 0, "not_measured": 0}
    for (api, _s, e), copies in jobs.items():
        if not t0 < e <= export:
            continue
        n["in_window"] += 1
        vol, rec = settle(copies)
        if vol is None:
            continue
        n["with_volume"] += 1
        if api not in horizontal:
            continue
        n["horizontal"] += 1
        pts = [(c[2], c[3]) for c in copies if c[2] is not None and c[3] is not None]
        apart = max((qc.hav(a[0], a[1], b[0], b[1]) for a in pts for b in pts), default=0.0) / qc.MILE
        off = counties.outside_mi(rec[4], api, rec[2], rec[3]) if rec[2] is not None and rec[3] is not None else None
        if off is None or off > 1.0 or apart > 1.0:
            n["not_measured"] += 1
            continue
        gal.setdefault(play_of(rec[2], rec[3]), []).append(vol)
    out = {}
    for play, v in gal.items():
        if len(v) >= 2:
            q = statistics.quantiles(v, n=4)
            out[play] = (len(v), q[0], statistics.median(v), q[2])
    return out, n


# ---------------------------------------------------------------- positions, live
def _api8(v: Any) -> str | None:
    d = "".join(ch for ch in str(v or "") if ch.isdigit())
    return d[-8:] if len(d) >= 8 else None


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def viewer_box(layer: int, where: str, lat: float, lon: float, miles: float) -> set[str]:
    """The API numbers a viewer layer maps in the box around a point."""
    s, w, n, e = qc.box(lat, lon, miles)
    out: set[str] = set()
    off = 0
    while True:
        q = {"where": where, "geometry": f"{w},{s},{e},{n}", "geometryType": "esriGeometryEnvelope", "inSR": "4326",
             "spatialRel": "esriSpatialRelIntersects", "outFields": "OBJECTID,API", "returnGeometry": "false",
             "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000, "f": "json"}
        d = qc.get_json(VIEWER.format(layer) + "?" + urllib.parse.urlencode(q))
        if "error" in d:
            raise SystemExit(f"layer {layer}: {d['error']}")
        feats = d.get("features") or []
        out |= {a for a in (_api8((f.get("attributes") or {}).get("API")) for f in feats) if a}
        if not feats or not d.get("exceededTransferLimit"):
            return out
        off += len(feats)


def viewer_points(layer: int, where: str, apis: list[str]) -> dict[str, tuple[float, float]]:
    """{API: (lat, lon)}: each API number's first feature on the layer by OBJECTID, a hundred to a query."""
    out: dict[str, tuple[float, float]] = {}
    for i in range(0, len(apis), 100):
        part = apis[i:i + 100]
        q = {"where": f"{where} AND API IN (" + ",".join(f"'{a}'" for a in part) + ")",
             "outFields": "OBJECTID,API,GIS_LAT83,GIS_LONG83", "returnGeometry": "false", "orderByFields": "OBJECTID",
             "f": "json"}
        d = qc.get_json(VIEWER.format(layer) + "?" + urllib.parse.urlencode(q))
        if "error" in d or d.get("exceededTransferLimit"):
            raise SystemExit(f"layer {layer}: {d.get('error') or 'more features than one answer holds'}")
        for f in d.get("features") or []:
            a = f.get("attributes") or {}
            api, la, lo = _api8(a.get("API")), _num(a.get("GIS_LAT83")), _num(a.get("GIS_LONG83"))
            if api in part and la and lo:
                out.setdefault(api, (la, lo))
    return out


def spot_box(lat: float, lon: float, miles: float) -> set[str]:
    s, w, n, e = qc.box(lat, lon, miles)
    rows = qc.soda("uumf-5r4y", {"$select": "api", "$where": f"gis_lat83 between {s:.6f} and {n:.6f} and gis_long83 "
                                 f"between {w:.6f} and {e:.6f}"})
    return {a for a in (_api8(r.get("api")) for r in rows) if a}


def spot_points(apis: list[str]) -> dict[str, tuple[float, float]]:
    """{API: (lat, lon)}: each API number's first bottom location in API order, a hundred to a query."""
    out: dict[str, tuple[float, float]] = {}
    for i in range(0, len(apis), 100):
        inlist = ",".join(f"'{k}'" for k in apis[i:i + 100])
        for r in qc.soda("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83", "$where": f"api in ({inlist})",
                                       "$order": "api,:id"}):
            k, la, lo = _api8(r.get("api")), _num(r.get("gis_lat83")), _num(r.get("gis_long83"))
            if k and k not in out and la is not None and lo is not None:
                out[k] = (la, lo)
    return out


def placed_near(lat: float, lon: float, by_api: dict[str, list[dict]]) -> list[tuple[float, int, dict]]:
    """[(metres, permit number, permit)] for the permits of the ten years within 10 mi, nearest first, then by
    number."""
    near = (viewer_box(9, "1=1", lat, lon, REACH_MI) | viewer_box(1, "SYMNUM=2", lat, lon, REACH_MI)
            | spot_box(lat, lon, REACH_MI))
    cand = sorted(a for a in near if a in by_api)
    l9 = viewer_points(9, "1=1", cand)
    rest = [a for a in cand if a not in l9 and any(not (p["hz"] or p["dr"]) for p in by_api[a])]
    l1 = viewer_points(1, "SYMNUM=2", rest)
    sp = spot_points([a for a in rest if a not in l1])
    out = []
    for a in cand:
        for p in by_api[a]:
            pt = l9.get(a) or (None if p["hz"] or p["dr"] else l1.get(a) or sp.get(a))
            if pt is not None:
                d = qc.hav(lat, lon, pt[0], pt[1])
                if d < REACH_MI * qc.MILE:
                    out.append((d, int(p["num"]), p))
    return sorted(out, key=lambda t: (t[0], t[1]))


# ---------------------------------------------------------------- the rows' phrases
def _n(k: int, one: str, many: str) -> str:
    return f"{k:,} {one if k == 1 else many}"


def permit_phrases(placed: list, asof: str, since: str, got: str) -> list[str]:
    if not placed:
        return []
    end = int(asof.replace("-", ""))
    t12, t24, t36 = months_before(asof, 12), months_before(asof, 24), months_before(asof, 36)
    out = [f"its Drilling Permit Master of {asof}, read {got}"]
    for r in (5.0, 10.0):
        inr = [p for d, _k, p in placed if d < r * qc.MILE]
        g = {}
        for k, t0 in (("12", t12), ("36", t36)):
            w = [p for p in inr if t0 < p["issued"] <= end]
            g[k] = {"permits": sum(p["type"] in NEW_HOLE for p in w),
                    "horizontal": sum(p["type"] in NEW_HOLE and p["hz"] for p in w),
                    "spuds": sum(p["type"] in NEW_HOLE and t0 < p["spud"] <= end for p in inr),
                    "recompletions": sum(p["type"] == RECOMPLETE for p in w)}
        a, b = g["12"], g["36"]
        if not (b["permits"] or b["spuds"] or b["recompletions"]):
            out.append(f"within {r:g} mi, no permit issued and no well spudded in the 36 months")
            continue
        if b["permits"]:
            h = (f"{a['horizontal']:,} and {b['horizontal']:,} horizontal" if a["permits"]
                 else f"{b['horizontal']:,} horizontal")
            issued = (f"{_n(a['permits'], 'permit', 'permits')} issued in the 12 months and {b['permits']:,} in the 36 "
                      f"({h})" if a["permits"]
                      else f"no permit issued in the 12 months and {b['permits']:,} in the 36 ({h})")
        else:
            issued = "no permit issued in the 36 months"
        if b["spuds"]:
            spuds = (f"{a['spuds']:,} and {_n(b['spuds'], 'well', 'wells')} spudded" if a["spuds"]
                     else f"no well spudded in the 12 months and {b['spuds']:,} in the 36")
        else:
            spuds = "no well spudded"
        rec = (f", and {_n(b['recompletions'], 'permit', 'permits')} to recomplete a well in the 36 months"
               if b["recompletions"] else "")
        out.append(f"within {r:g} mi, {issued}, {spuds}{rec}")
    t120 = int(since.replace("-", "")) - 1
    for t0, span in ((t12, "of the last 12 months"), (t36, "of the last 36 months"), (t120, "of the ten years")):
        hit = next(((d, p) for d, _k, p in placed if p["type"] in NEW_HOLE and t0 < p["issued"] <= end), None)
        if hit:
            d, p = hit
            done = f"a spud date {_iso(p['spud'])}" if p["spud"] else "no spud date yet"
            kind = ", horizontal" if p["hz"] else ", to re-enter a well" if p["type"] == "07" else ""
            out.append(f"the nearest {span}, API 42-{p['api'][:3]}-{p['api'][3:]} at {d / qc.MILE:.1f} mi, issued "
                       f"{_iso(p['issued'])}{kind}, {done}")
            break
    op = sum(p["type"] in NEW_HOLE and t24 < p["issued"] <= end and not p["spud"] and p["expired"] > end
             for _d, _k, p in placed)
    if op:
        out.append(f"{op:,} permit{'s' if op != 1 else ''} of the last 24 months within 10 mi "
                   f"carr{'y' if op != 1 else 'ies'} no spud date and {'have' if op != 1 else 'has'} not expired")
    y0, y1 = int(since[:4]) + (0 if since[5:] == "01-01" else 1), int(asof[:4]) - (0 if asof[5:] == "12-31" else 1)
    years: dict[int, int] = {}
    for _d, _k, p in placed:
        if p["type"] in NEW_HOLE and y0 <= p["issued"] // 10000 <= y1:
            years[p["issued"] // 10000] = years.get(p["issued"] // 10000, 0) + 1
    if y1 > y0 and years:
        top = max(years.values())
        first = min(y for y, k in years.items() if k == top)
        out.append(f"the busiest year of {y0}–{y1} within 10 mi was {first}, with {_n(top, 'permit', 'permits')}")
    return out


def _af(gal: float) -> str:
    """Acre-feet rounded as an estimate from a median: to the hundred from 1,000, the ten from 100, the unit from 10."""
    a = gal / GAL_PER_ACRE_FOOT
    if a >= 1000:
        return f"{round(a, -2):,.0f}"
    if a >= 100:
        return f"{round(a, -1):,.0f}"
    return f"{a:,.0f}" if a >= 10 else f"{a:,.1f}"


def _ring(r: float, g: dict) -> str:
    if not g["permitted"]:
        return f"within {r:g} mi, none permitted"
    if g["permitted"] == 1:
        return f"within {r:g} mi, the one permitted" + (" reached" if not g["ahead"] else ", spudded" if g["spudded"]
                                                        else ", not spudded")
    if not g["ahead"]:
        return f"within {r:g} mi, every one of the {g['permitted']:,} permitted reached"
    sp = f", {g['spudded']:,} of them spudded" if g["spudded"] else ", none of them spudded"
    return f"within {r:g} mi, {g['ahead']:,} of the {g['permitted']:,} permitted{sp}"


def ahead_phrases(placed: list, lat: float, lon: float, asof: str, export: str, last_end: dict, compl: dict,
                  medians: dict) -> tuple[list[str], dict]:
    end, t0 = int(asof.replace("-", "")), months_before(asof, MONTHS)
    latest: dict[str, tuple[int, int, float]] = {}
    for d, _k, p in placed:
        if p["type"] in NEW_HOLE and p["hz"] and t0 < p["issued"] <= end and p["expired"] > end:
            if p["api"] not in latest or p["issued"] > latest[p["api"]][0]:
                latest[p["api"]] = (p["issued"], p["spud"], d)
    if not latest:
        return [], {}
    rings = {r: {"permitted": 0, "ahead": 0, "spudded": 0} for r in (5.0, 10.0)}
    for a, (iss, spud, d) in latest.items():
        reached = last_end.get("42" + a, "") >= _iso(iss) or compl.get(a, "") >= _iso(iss)
        for r in (5.0, 10.0):
            if d < r * qc.MILE:
                rings[r]["permitted"] += 1
                rings[r]["ahead"] += not reached
                rings[r]["spudded"] += not reached and spud > 0
    out = [f"Drilling Permit Master of {asof}, not expired", f"(its file of {export})"]
    out += [_ring(r, rings[r]) for r in (5.0, 10.0)]
    play, left = play_of(lat, lon), [(r, rings[r]["ahead"]) for r in (5.0, 10.0) if rings[r]["ahead"]]
    j = medians.get(play) if play != "other" and (medians.get(play) or (0,))[0] >= MIN_PLAY_JOBS else None
    if left and j:
        n, p25, med, p75 = j
        out.append(f"at the {play} play's median job of {med / 1e6:,.1f} million gallons of base water (the {n:,} "
                   f"horizontal jobs disclosed with a volume that ended in the {MONTHS} months to FracFocus's file; "
                   f"the middle half {p25 / 1e6:,.1f} to {p75 / 1e6:,.1f} million)")
        out.append("roughly " + " and ".join(f"{_af(k * med)}{' acre-feet' if i == 0 else ''} within {r:g} mi"
                                             for i, (r, k) in enumerate(left)) + " if each is drilled and fracked")
    elif left and play != "other":
        out.append(f"the {play} play holds fewer than {MIN_PLAY_JOBS} disclosed horizontal jobs of the {MONTHS} months")
    elif left:
        out.append("the parcel lies outside the plays the design read names, so no median job is said")
    return out, rings


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        raise SystemExit((__doc__ or "").split("\n\n")[1])
    golden, out_path = argv[1], argv[2]
    asof, got = file_dates(PERMITS)
    since = f"{int(asof[:4]) - YEARS:04d}{asof[4:] if asof[5:] != '02-29' else '-02-28'}"
    allp = permits(PERMITS, got)
    win: list[dict[str, Any]] = [dict(p, num=n) for n, p in allp.items()
           if p["issued"] >= int(since.replace("-", "")) or p["spud"] >= int(since.replace("-", ""))]
    by_api: dict[str, list[dict]] = {}
    for p in win:
        by_api.setdefault(p["api"], []).append(p)
    horizontal = {"42" + p["api"] for p in win if p["type"] in NEW_HOLE and p["hz"]}
    with open(PERMITS, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    print(f"the Drilling Permit Master of {asof} (downloaded {got}, sha256 {sha[:16]}…): {len(allp):,} permits, "
          f"{len(win):,} of the ten years from {since}, {len(horizontal):,} wells permitted horizontally as a new hole")
    export, jobs = ff_jobs(FRACFOCUS)
    last_end: dict[str, str] = {}
    for (api, _s, e) in jobs:
        last_end[api] = max(last_end.get(api, ""), e)
    medians, mc = play_medians(export, jobs, horizontal, Counties(COUNTIES))
    print(f"FracFocus's file of {export}: {len(jobs):,} Texas jobs; of the {mc['in_window']:,} ended in the {MONTHS} "
          f"months, {mc['with_volume']:,} with a volume, {mc['horizontal']:,} on horizontal wells, "
          f"{mc['not_measured']} not measured")
    for play, (n, _a, m, _b) in sorted(medians.items()):
        print(f"  {play}: {n:,} jobs, the median {m / 1e6:,.1f} million gallons")
    end, t0 = int(asof.replace("-", "")), months_before(asof, MONTHS)
    recent = {p["api"] for p in win if p["type"] in NEW_HOLE and p["hz"] and t0 < p["issued"] <= end}
    compl = completions(WELLBORE, recent)
    print(f"the Full Wellbore file: a completion dated for {len(compl):,} of the {len(recent):,} wells permitted "
          "horizontally in the 24 months")
    results = []
    for name, g in qc.parcels(golden).items():
        la, lo = float(g["record"]["location.lat"]), float(g["record"]["location.lon"])
        placed = placed_near(la, lo, by_api)
        lines = g.get("lines") or {}
        dp = permit_phrases(placed, asof, since, got)
        results.append(qc.compare(name, "drilling_permits", lines.get("drilling_permits"), dp, silent=not dp))
        fa, rings = ahead_phrases(placed, la, lo, asof, export, last_end, compl, medians)
        results.append(qc.compare(name, "frac_water_ahead", lines.get("frac_water_ahead"), fa, silent=not fa))
        print(f"  {name}: {len(placed):,} permits of the ten years within 10 mi; frac water ahead "
              f"{ {r: (v['ahead'], v['permitted']) for r, v in rings.items()} or 'silent'}")
    return qc.report(results, out_path)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
