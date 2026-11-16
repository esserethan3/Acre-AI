#!/usr/bin/env python3
"""
build_h8_spills — the Railroad Commission's Form H-8 loss reports (crude oil, gas well liquids, products and, since
2025, produced water), 2009 to date, one record per report, each placed only as closely as the report allows:

    python3 platform/bulk/build_h8_spills.py --fetch    # read RRC's H-8 page and download its yearly workbooks
    python3 platform/bulk/build_h8_spills.py            # build from the workbooks held

    data/water/h8_spills.json.gz   per report: its year and date of loss, county and RRC district, the liquid, the gross,
                                   recovered and net barrels, the facility and cause as reported, whether it reached
                                   water and what kind, and where it is placed and how

WHAT IS READ. The yearly workbooks RRC lists on its H-8 page (h8s-YYYY.xlsx, h8s_YYYY.xlsx), in three header layouts;
and to place a report by its lease, the wells on each lease (the PDQ dump's well table, data/water/raw/rrc_pdq/, read in
memory) and each well's position (data/oil/wells/, build_oil_wells.py).

PLACEMENT, in this order:
  gps     the report's own coordinates in its location text: a decimal pair (with or without N/W, LAT/LONG or "and"
          between), or degrees and decimal minutes, or degrees, minutes and seconds; inside Texas and within a mile of
          the county the report names (a point farther out disagrees with its own report and is not used)
  lease   the centre of the positioned wells RRC lists on the report's oil lease or gas well, with the farthest of them
          from that centre as the spread, so a reader knows how loose the point is. From 2025 a workbook gives one
          identifier and its kind: a lease id is tried as an oil lease, then a gas well, and a T-4 pipeline, T-1
          transporter, commingling permit or drilling permit number names no lease and places nothing (lease_keys;
          h8-spills-2, 2026-11-16: eight such reports, six T-4 pipeline numbers and two commingling permits, had been
          set at the centre of whatever lease carried the same number)
  county  no point: the report counts in its county only
WATER. "Reached water" is the report's own Water field (creek, river, lake, stock tank, bay, other); a numeric code the
workbook does not define is counted apart and never read as water reached.

NEVER KEPT. Operator names and numbers, lease names and numbers, gas well ids, the location text (survey and abstract
names among it), the remarks, the remedy, and the name of any water body reached.

STOPS THE BUILD. No workbooks held; a workbook whose header is none of the three; fewer reports than MIN_REPORTS; a 403
or 407 on the fetch, never retried.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import gzip
import hashlib
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from typing import cast

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import countyplace                                                   # noqa: E402
from netrule import agree, retry                                     # noqa: E402
from positions import keep                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_h8")
PDQ = os.path.join(ROOT, "data", "water", "raw", "rrc_pdq", "PDQ_DSV.zip")
WELLS = os.path.join(ROOT, "data", "oil", "wells")
OUT = os.path.join(ROOT, "data", "water", "h8_spills.json.gz")
PAGE = "https://www.rrc.texas.gov/oil-and-gas/compliance-enforcement/h-8/"
UA = "ACRE AI (reading the Railroad Commission's open data)"
VERSION = "h8-spills-2"
MIN_REPORTS = 12_000
DIST = {"01": "01", "1": "01", "02": "02", "2": "02", "03": "03", "3": "03", "04": "04", "4": "04", "05": "05", "5": "05",
        "06": "06", "6": "06", "6E": "07", "7B": "08", "7C": "09", "08": "10", "8": "10", "8A": "11", "09": "13", "9": "13",
        "10": "14"}
WATER = {"creek", "river", "lake", "stock tank", "bay", "other"}
NOT_WATER = {"", "none", "no", "0", "n"}
LAYOUTS = ({"MasterYear", "DateofLoss", "LeaseNumber", "Gasident", "Location", "Water"},
           {"MasterYear", "DateofLoss", "Report_Identifier", "Report_Identifier_Number", "Location", "Water"})
TX = (25.8, 36.6, -106.7, -93.5)
DEC = re.compile(r"-?\d{2,3}\.\d{3,}")
NUM = re.compile(r"\d{1,3}(?:\.\d+)?")


def write_gz(path: str, obj) -> None:
    """A store through a .part file, gzipped with no name or time in its header, so the same content writes the same bytes."""
    tmp = path + ".part"
    with open(tmp, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        gz.write(json.dumps(obj, separators=(",", ":")).encode("utf-8"))
    os.replace(tmp, path)


def _in_tx(lat: float, lon: float) -> bool:
    return TX[0] <= lat <= TX[1] and TX[2] <= lon <= TX[3]


def gps_point(text: str) -> tuple[float, float] | None:
    """(lat, lon) from a report's location text, or None. Read after the word GPS where there is one."""
    t = text.upper()
    i = t.find("GPS")
    seg = t[i:] if i >= 0 else t
    decs = [abs(float(x)) for x in DEC.findall(seg)]
    lat = next((v for v in decs if TX[0] <= v <= TX[1]), None)
    lon = next((v for v in decs if -TX[3] <= v <= -TX[2]), None)
    if lat and lon:
        return (lat, -lon) if _in_tx(lat, -lon) else None
    # degrees then minutes (and seconds): the latitude's degrees, then the longitude's
    toks = [float(x) for x in NUM.findall(seg)]
    for a in range(len(toks)):
        if not (25 <= toks[a] <= 36 and toks[a] == int(toks[a])):
            continue
        for b in range(a + 2, min(a + 4, len(toks))):
            if not (93 <= toks[b] <= 106 and toks[b] == int(toks[b])):
                continue
            la_parts, lo_parts = toks[a + 1:b], toks[b + 1:b + 1 + (b - a - 1)]
            if len(lo_parts) != len(la_parts) or not all(0 <= p < 60 for p in la_parts + lo_parts):
                continue
            la = toks[a] + sum(p / 60 ** (k + 1) for k, p in enumerate(la_parts))
            lo = -(toks[b] + sum(p / 60 ** (k + 1) for k, p in enumerate(lo_parts)))
            return (la, lo) if _in_tx(la, lo) else None
    return None


def _year(v) -> int | None:
    """A year from a MasterYear cell (2014, '2014' or 2025.0), or None."""
    try:
        y = int(float(v))
    except (TypeError, ValueError):
        return None
    return y if 1900 < y < 2100 else None


def _date(v) -> str | None:
    """A date of loss as YYYY-MM-DD, or None: the workbooks give a date cell to 2024 and text, MM/DD/YYYY, from 2025."""
    if v is None or v == "":
        return None
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    t = str(v).strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s.*)?", t)
    ymd = (m.group(3), m.group(1), m.group(2)) if m else None
    if not ymd:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?", t)
        ymd = m.groups() if m else None
    try:
        return _dt.date(*(int(x) for x in ymd)).isoformat() if ymd else None
    except ValueError:
        return None


def _report_rows(path: str, counts: Counter):
    """(g, row) for each report in a workbook. Every sheet is read, and a row is kept where its year is the workbook's.

    h8s-2015.xlsx, as RRC posted it on 2026-06-02, opens on a sheet named 2021 that holds a partial copy of 2021's
    reports (forms 1 to 187, to 2021-10-15, every one of them in h8s-2021.xlsx as well) and keeps its own year's 1,594
    on its second sheet. Reading only the first sheet lost 2015 and counted those 187 twice."""
    import openpyxl                                                   # noqa: PLC0415
    fy = int(cast(re.Match, re.search(r"(\d{4})\.xlsx$", path)).group(1))   # every workbook RRC posts is h8s-YYYY.xlsx
    took = 0
    for ws in openpyxl.load_workbook(path, read_only=True).worksheets:
        rows = ws.iter_rows(values_only=True)
        first = next(rows, None)
        if first is None:
            continue
        hdr = [str(h).strip() if h is not None else "" for h in first]
        if not any(L <= set(hdr) for L in LAYOUTS):
            raise SystemExit(f"{os.path.basename(path)}, sheet {ws.title}: a header none of the layouts has: {hdr}")
        ix = {h: i for i, h in enumerate(hdr)}

        def g(r, *names, ix=ix):
            for n in names:
                if n in ix and ix[n] < len(r) and r[ix[n]] not in (None, ""):
                    return r[ix[n]]
            return None
        for r in rows:
            if not any(v is not None for v in r):
                continue
            y = _year(g(r, "MasterYear")) or _year((_date(g(r, "DateofLoss")) or "")[:4]) or fy
            if y != fy:
                counts["rows_of_another_year_in_a_workbook"] += 1
                continue
            took += 1
            yield g, r
    if not took:
        raise SystemExit(f"{os.path.basename(path)}: no report of {fy} on any of its sheets")


def _liquid(v) -> str | None:
    t = " ".join(str(v or "").lower().split())
    for k in ("produced water", "crude", "gas well liquid", "combined", "products", "condensate"):
        if k in t:
            return k
    return "other" if t else None


def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def fetch(dest: str = RAW) -> list:
    """The workbooks the H-8 page links, each held to its stated length and opened as a workbook before it is kept."""
    def page():
        with urllib.request.urlopen(urllib.request.Request(PAGE, headers={"User-Agent": UA}), timeout=60) as r:
            return r.read().decode("utf-8", "replace")
    links = agree(lambda: retry(page, "RRC's H-8 page"),
                  lambda html: tuple(sorted(set(re.findall(r'href="([^"]*h8s[-_]\d{4}\.xlsx)"', html, re.I)))),
                  "RRC's H-8 page's workbook links")
    if not links:
        raise SystemExit(f"{PAGE}: no h8s-YYYY.xlsx link on the page")
    os.makedirs(dest, exist_ok=True)
    got = []
    for href in links:
        url = urllib.parse.urljoin(PAGE, href)
        name = os.path.basename(urllib.parse.urlparse(url).path)

        def one(url=url):
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                b = r.read()
                want = r.headers.get("Content-Length")
                modified = r.headers.get("Last-Modified")
            if want is not None and len(b) != int(want):
                raise ValueError(f"{url}: {len(b):,} of {int(want):,} bytes")
            return b, modified
        b, modified = retry(one, f"RRC H-8 workbook {name}")
        if b[:2] != b"PK":
            raise SystemExit(f"{url}: not a workbook")
        path = os.path.join(dest, name)
        with open(path + ".tmp", "wb") as fh:
            fh.write(b)
        os.replace(path + ".tmp", path)
        got.append({"name": name, "url": url, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(),
                    "last_modified": _http_day(modified)})
    with open(os.path.join(dest, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"page": PAGE, "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "files": got}, fh, indent=1)
    return got


def _http_day(v) -> str | None:
    """An HTTP date (Wed, 23 Sep 2026 19:04:38 GMT) as YYYY-MM-DD, or None."""
    import email.utils                                                # noqa: PLC0415
    try:
        return email.utils.parsedate_to_datetime(v).date().isoformat() if v else None
    except (TypeError, ValueError):
        return None


def lease_keys(dist: str, lease: str, gas: str, rid: str, kind: str) -> list[str]:
    """The leases a report may be placed by, in order: its oil lease, then its gas well id; from 2025 its identifier,
    where the identifier's kind names a lease (an oil lease, then a gas well) or a gas well. A T-4 pipeline, T-1
    transporter, commingling permit or drilling permit number is no lease's, and places nothing."""
    keys = []
    if lease.isdigit() and int(lease):
        keys.append(f"O-{dist}-{int(lease):06d}")
    if gas.isdigit() and int(gas):
        keys.append(f"G-{dist}-{int(gas):06d}")
    if rid.isdigit() and int(rid):
        if "gas" in kind:
            keys.append(f"G-{dist}-{int(rid):06d}")
        elif "lease" in kind:
            keys += [f"O-{dist}-{int(rid):06d}", f"G-{dist}-{int(rid):06d}"]
    return keys


def _lease_points() -> tuple[dict, dict]:
    """({lease key: [(lat, lon), ...]}, counts): the positioned wells on each oil lease and gas well, in memory only."""
    import zipfile
    import oil_sources as src                                         # noqa: PLC0415
    if not (os.path.exists(PDQ) and os.path.isdir(WELLS)):
        # Without them some 9,000 reports would fall to their county alone and the store would say less than it did.
        raise SystemExit(f"the lease placement reads the PDQ dump ({os.path.relpath(PDQ, ROOT)}) and the wells store "
                         f"({os.path.relpath(WELLS, ROOT)}), and one of them is not here: build_oil_wells.py --fetch first")
    pos = {}
    for p in glob.glob(os.path.join(WELLS, "*.json.gz")):
        for w in json.load(gzip.open(p, "rt", encoding="utf-8"))["wells"]:
            if w.get("placed") != "bottom spot":
                pos[w["api"]] = (w["lat"], w["lon"])
    z = zipfile.ZipFile(PDQ)
    it = src._lines(z, src.WC)
    ix = {h: i for i, h in enumerate(next(it))}
    out = defaultdict(dict)
    for line in it:
        f = line.rstrip("\r\n").split("}")
        k = src.lease_key(f[ix["OIL_GAS_CODE"]], f[ix["DISTRICT_NO"]], f[ix["LEASE_NO"]])
        cc, un = f[ix["API_COUNTY_CODE"]].strip(), f[ix["API_UNIQUE_NO"]].strip()
        if k and cc.isdigit() and un.isdigit():
            a = f"{int(cc):03d}{int(un):05d}"
            if a in pos:
                out[k][a] = pos[a]                                   # a well bore once, however many completions
    return {k: list(v.values()) for k, v in out.items()}, {"leases_with_positioned_wells": len(out)}


def build(log=print) -> dict:
    files = sorted(glob.glob(os.path.join(RAW, "h8s*.xlsx")))
    if not files:
        raise SystemExit(f"{RAW}: no H-8 workbooks (python3 platform/bulk/build_h8_spills.py --fetch)")
    leases, lmeta = _lease_points()
    off = countyplace.miles_outside()
    counts, reports = Counter(), []
    for f in files:
        for g, r in _report_rows(f, counts):
            counts["reports"] += 1
            d = g(r, "DateofLoss")
            date = _date(d)
            if d is not None and date is None:
                counts["date_unread"] += 1
            dl = str(g(r, "District") or "").strip().upper()
            dist = DIST.get(dl)
            county = " ".join(str(g(r, "CountyName", "County") or "").split()).title() or None
            wv = " ".join(str(g(r, "Water") or "").split()).lower()
            rec = {"year": _year(g(r, "MasterYear")) or _year((date or "")[:4]), "date": date, "county": county,
                   "district": dl or None, "liquid": _liquid(g(r, "TypeLiquid")), "gross_bbl": _num(g(r, "GrossLoss")),
                   "recovered_bbl": _num(g(r, "Recovered")), "net_bbl": _num(g(r, "NetLoss")),
                   "facility": " ".join(str(g(r, "Facility") or "").split()).lower() or None,
                   "cause": " ".join(str(g(r, "CauseofLoss") or "").split()).lower() or None}
            if wv in WATER:
                rec["reached_water"] = wv
                counts["reached_water"] += 1
            elif wv not in NOT_WATER:
                counts["water_code_undefined"] += 1
            pt = gps_point(str(g(r, "Location") or ""))
            if pt and county:
                miles = off(county, pt[0], pt[1])
                if miles is not None and miles > countyplace.CONFLICT_MI:
                    counts["gps_outside_its_county"] += 1
                    pt = None
            if pt:
                rec.update(lat=keep(round(pt[0], 6)), lon=keep(round(pt[1], 6)), placed="gps")
            elif dist and leases:
                lease, gas = str(g(r, "LeaseNumber") or "").strip(), str(g(r, "Gasident") or "").strip()
                rid, kind = str(g(r, "Report_Identifier_Number") or "").strip(), str(g(r, "Report_Identifier") or "").lower()
                keys = lease_keys(dist, lease, gas, rid, kind)
                if rid.isdigit() and int(rid) and "gas" not in kind and "lease" not in kind:
                    counts["identifier_not_a_lease"] += 1
                for k in keys:
                    pts = leases.get(k)
                    if pts:
                        clat, clon = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
                        spread = max(math.hypot((p[0] - clat) * 111.0, (p[1] - clon) * 111.0 * math.cos(math.radians(clat)))
                                     for p in pts)
                        rec.update(lat=keep(round(clat, 6)), lon=keep(round(clon, 6)), placed="lease", lease_wells=len(pts),
                                   lease_spread_km=round(spread, 2))
                        break
            rec.setdefault("placed", "county")
            counts["placed_" + rec["placed"]] += 1
            counts["liquid_" + str(rec["liquid"])] += 1
            reports.append(rec)
    if counts["reports"] < MIN_REPORTS:
        raise SystemExit(f"{counts['reports']:,} reports, fewer than {MIN_REPORTS:,}: not the whole set")
    man = {}
    if os.path.exists(os.path.join(RAW, "manifest.json")):
        man = json.load(open(os.path.join(RAW, "manifest.json"), encoding="utf-8"))
    held = {os.path.basename(f): hashlib.sha256(open(f, "rb").read()).hexdigest() for f in files}
    listed = {x["name"]: x for x in man.get("files") or ()}
    if set(listed) != set(held) or any(listed[n].get("sha256") != h for n, h in held.items()):
        raise SystemExit(f"{RAW}: the workbooks held are not the ones manifest.json records "
                         "(python3 platform/bulk/build_h8_spills.py --fetch)")
    mods = sorted(x["last_modified"] for x in listed.values() if x.get("last_modified"))
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "source_page": PAGE,
            "fetched": man.get("fetched"), "retrieved": (man.get("fetched") or "")[:10] or None,
            "published": mods[-1] if mods else None,
            "published_note": "the newest Last-Modified among the workbooks, as RRC's server gave it at the fetch: the "
                              "current year's workbook is the one RRC adds to",
            "files": [{"name": n, "sha256": held[n], "last_modified": listed[n].get("last_modified")} for n in sorted(held)],
            "counts": dict(sorted(counts.items())), "lease_placement": lmeta,
            "placement": "gps: the report's own coordinates, inside Texas and within a mile of its county; lease: the "
                         "centre of the positioned wells on its lease, lease_spread_km the farthest of them from it; "
                         "county: no point",
            "is_not": "a spill's footprint or its cleanup: a loss the operator reported, as reported; most are crude oil, "
                      "and produced water appears as its own liquid only from 2025",
            "not_kept": "operator names and numbers, lease names and numbers, gas well ids, the location text, the "
                        "remarks, the remedy, the name of a water body reached"}
    write_gz(OUT, {"meta": meta, "reports": reports})
    log(json.dumps(meta["counts"]))
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch()
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
