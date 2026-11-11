#!/usr/bin/env python3
"""RRC's list of orphaned wells → data/water/orphan_wells.json.gz.

What. The Railroad Commission publishes, each month, "Orphan Wells with Delinquent P-5 Greater Than 12 Months": every
well it counts as orphaned, in its words "inactive, non-compliant wells that have been inactive a minimum of 12 months
and the responsible operator's Organizational Report (Form P-5) has been delinquent for greater than 12 months". The page
links one zip holding one Excel workbook (12,317 wells on 2026-10-30, the list named for August). This builder finds that
link on the page, keeps the zip as served under data/water/raw/rrc_orphan/ (gitignored), and writes one compact record
per well: its API number, RRC district, county, the months RRC counts (CALC_MONTHS_P5_INACT) and its position.

What it never reads. The list also names each well's operator, lease, operator and lease numbers, well number and
field. Those columns are located by their headers and stepped over: each kept column is read on its own, so no cell of
the others is read or kept. The store therefore says where a listed well is and how long it has been listed as
orphaned, nothing about whose it was.

Position. The list's latitude and longitude are NAD27, moved here to NAD83 (pyproj, EPSG:4267 to 4269). Checked on
2026-10-30 against the Commission's NAD83 bottom spots for the same API numbers (rrc_wellbores.json.gz, 11,676 wells
matched): a median 39.8 m apart as listed, 2.6 m once moved. Each build repeats that check where the bottom-spot store
is held and refuses to write if the moved positions sit no nearer than the listed ones, which would mean the list has
changed datum. 509 wells carry no position; they are kept and counted by county, never measured from.

What it is not. A well on the list is one the Commission's records show inactive with no operator in good standing,
not a well found leaking or a hole known to be open, and not one scheduled for plugging; the list gives no plugging
date. Nearness to one is not a finding about a parcel's groundwater. The site line (orphanwells.py) says so.

Usage:
  python3 platform/bulk/build_orphan_wells.py              # fetch the page and the current zip, then build
  python3 platform/bulk/build_orphan_wells.py --no-download # build from the newest zip already held
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import hashlib
import io
import json
import math
import os
import re
import statistics
import sys
import urllib.parse
import zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)
from positions import SCALE, Tally, keep  # noqa: E402  (round 9, step 80: the source's published precision)

VERSION = "orphan-2"
UA = "ACRE AI (oilfield water: the Railroad Commission's orphan well list)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "orphan_wells.json.gz")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "rrc_orphan")
BOTTOM_SPOTS = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")
# RRC's position for an API number, for a well the list gives none (build_rrc_api_locations.py, round 5, step 44).
RRC_LOCATIONS = os.path.join(ROOT, "data", "water", "rrc_api_locations.json")
MILE_M = 1609.344
PAGE_URL = "https://www.rrc.texas.gov/oil-and-gas/research-and-statistics/well-information/orphan-wells-12-months/"
DEFINITION = ("Orphaned wells are inactive, non-compliant wells that have been inactive a minimum of 12 months and the "
              "responsible operator's Organizational Report (Form P-5) has been delinquent for greater than 12 months.")
# The only columns read, by header. Every other column on the sheet is stepped over unread.
KEEP = {"API": "api", "DISTRICT_NAME": "district", "COUNTY_NAME": "county", "CALC_MONTHS_P5_INACT": "months",
        "latitude": "lat", "longitude": "lon"}
TEXAS = (25.0, 37.0, -107.0, -93.0)                      # lat min, lat max, lon min, lon max


def _get(url: str, timeout: int = 180) -> bytes:
    """The body under the network rule (netrule.get): a refused connection is tried again, a 403 never."""
    what = "RRC's orphan-well page" if url == PAGE_URL else "RRC's orphan-well list"
    return netrule.get(url, what, headers={"User-Agent": UA}, timeout=timeout)


def find_download(page: str) -> tuple[str, str | None]:
    """(the zip's absolute URL, the page's last-updated date as ISO or None). The page links exactly one zip."""
    links = sorted({urllib.parse.urljoin(PAGE_URL, h) for h in re.findall(r"""href=["']([^"']+\.zip)["']""", page, re.I)})
    if len(links) != 1:
        raise SystemExit(f"expected one zip linked from {PAGE_URL}, found {len(links)}: {links[:5]}")
    m = re.search(r"last updated on:\s*(?:<[^>]+>\s*)*\w+day,\s+(\w+ \d{1,2}, \d{4})", page, re.I)
    when = None
    if m:
        try:
            when = _dt.datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
        except ValueError:
            pass
    return links[0], when


def fetch(raw_dir: str = RAW_DIR) -> dict:
    """Fetch the page and its zip; the zip is written as served. {'zip': path, 'url', 'page_updated'}."""
    # The page comes chunked with no length (measured 2026-10-31). A cut one loses the zip's link, which fails below, or
    # only the "last updated" date, which would not; so it is fetched twice, and the two must give the same link and date
    # (round 6, step 54).
    url, when = netrule.agree(lambda: _get(PAGE_URL).decode("utf-8", "replace"), find_download, "RRC's orphan-well page")
    os.makedirs(raw_dir, exist_ok=True)
    path = os.path.join(raw_dir, os.path.basename(urllib.parse.urlparse(url).path))
    body = _get(url)
    if not body.startswith(b"PK"):
        raise SystemExit(f"{url} answered {len(body):,} bytes that do not open as a zip")
    with open(path + ".part", "wb") as fh:
        fh.write(body)
    os.replace(path + ".part", path)
    with open(os.path.join(raw_dir, "source.json"), "w", encoding="utf-8") as fh:
        json.dump({"zip": os.path.basename(path), "url": url, "page_updated": when,
                   "fetched": _dt.date.today().isoformat()}, fh, indent=1)
    return {"zip": path, "url": url, "page_updated": when, "fetched": _dt.date.today().isoformat()}


def held(raw_dir: str = RAW_DIR) -> dict:
    """The zip the last fetch recorded, for --no-download."""
    try:
        with open(os.path.join(raw_dir, "source.json"), encoding="utf-8") as fh:
            s = json.load(fh)
    except OSError:
        raise SystemExit(f"no list held under {raw_dir}; run without --no-download first")
    return {"zip": os.path.join(raw_dir, s["zip"]), "url": s.get("url"), "page_updated": s.get("page_updated"),
            "fetched": s.get("fetched")}


def read_list(zip_path: str) -> tuple[dict, dict]:
    """({kept column: [values]}, {'workbook', 'sheet', 'stepped_over'}) — each kept column read on its own."""
    import openpyxl
    with zipfile.ZipFile(zip_path) as z:
        books = [n for n in z.namelist() if n.lower().endswith(".xlsx")]
        if len(books) != 1:
            raise SystemExit(f"{zip_path}: expected one workbook, found {books}")
        wb = openpyxl.load_workbook(io.BytesIO(z.read(books[0])), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    pos = {str(h).strip(): i + 1 for i, h in enumerate(header) if h is not None}
    missing = [h for h in KEEP if h not in pos]
    if missing:
        raise SystemExit(f"{books[0]}: the list no longer has {missing}; its columns are {sorted(pos)}")
    cols = {KEEP[h]: [r[0] for r in ws.iter_rows(min_row=2, min_col=pos[h], max_col=pos[h], values_only=True)] for h in KEEP}
    n = {len(v) for v in cols.values()}
    if len(n) != 1:
        raise SystemExit(f"{books[0]}: kept columns differ in length {n}")
    wb.close()
    return cols, {"workbook": books[0], "sheet": ws.title, "stepped_over": sorted(h for h in pos if h not in KEEP)}


def _num(v) -> float | None:
    try:
        x = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and x != 0 else None


def records(cols: dict) -> list[dict]:
    """One record per listed well, NAD27 positions moved to NAD83; a well with no usable position kept unplaced."""
    from pyproj import Transformer
    to83 = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)
    out, seen = [], set()
    for api, dist, cty, months, lat, lon in zip(cols["api"], cols["district"], cols["county"], cols["months"],
                                                 cols["lat"], cols["lon"]):
        a = str(api or "").strip()
        if not (len(a) == 8 and a.isdigit()) or a in seen:
            raise SystemExit(f"an API number the list should not hold: {a!r} (8 digits, each once)")
        seen.add(a)
        la, lo = _num(lat), _num(lon)
        if la is not None and lo is not None and TEXAS[0] <= la <= TEXAS[1] and TEXAS[2] <= lo <= TEXAS[3]:
            lo, la = to83.transform(lo, la)
        else:
            la = lo = None
        out.append({"api": a, "district": str(dist or "").strip() or None, "county": str(cty or "").strip().upper() or None,
                    "months": int(months) if isinstance(months, (int, float)) else None, "lat": la, "lon": lo})
    return out


def datum_check(recs: list[dict], cols: dict, path: str | None = None) -> dict | None:
    """The moved positions against the Commission's NAD83 bottom spots for the same API numbers, and the listed ones
    against them too: {'matched', 'median_m_as_listed', 'median_m_moved'}, or None without the bottom-spot store."""
    path = path or BOTTOM_SPOTS
    if not os.path.exists(path):
        return None
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)        # 10^8 since round 8, step 73; 10^5 before
    listed = {str(a).strip(): (_num(y), _num(x)) for a, y, x in zip(cols["api"], cols["lat"], cols["lon"])}
    want = {r["api"]: r for r in recs if r["lat"] is not None}
    near_listed, near_moved = [], []
    for a, y, x in zip(d["api"], d["lat"], d["lon"]):
        k = f"{a:08d}" if a > 0 else None
        r = want.get(k)
        if r is None:
            continue
        by, bx = y / s, x / s
        ly, lx = listed[r["api"]]                # k itself: want is keyed by api
        near_listed.append(_metres(ly, lx, by, bx))
        near_moved.append(_metres(r["lat"], r["lon"], by, bx))
    if not near_moved:
        return {"matched": 0}
    return {"matched": len(near_moved), "median_m_as_listed": round(statistics.median(near_listed), 1),
            "median_m_moved": round(statistics.median(near_moved), 1)}


def place_by_api(recs: list[dict], path: str | None = None) -> dict:
    """Each well the list gives no position is placed at RRC's position for its API number (rrc_api_locations.json),
    where that lies inside, or within a mile of, the county the list names or the county its API number codes; it is
    marked placed_by 'rrc_api'. The rest stay unplaced. {'placed_by_api', 'outside_its_counties', 'not_found', ...}."""
    path = path or RRC_LOCATIONS
    want = [r for r in recs if r["lat"] is None]
    if not os.path.exists(path):
        return {"store": os.path.relpath(path, ROOT), "held": False, "placed_by_api": 0, "not_found": len(want)}
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)        # 10^8 since round 9, step 80; 10^5 before
    pts = {a: (y / s, x / s, f) for a, y, x, f in zip(d["api"], d["lat"], d["lon"], d["from"])}
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import county_shapes                                                   # noqa: E402  (platform/bulk)
    from build_tx_map import FIPS_NAME                                     # noqa: E402  (Texas API county codes are FIPS's)
    names = {re.sub(r"[^a-z0-9]", "", n.lower()): n for n in county_shapes.shapes()}
    by_code = {str(k)[-3:]: v for k, v in FIPS_NAME.items() if v in county_shapes.shapes()}
    out = {"store": os.path.relpath(path, ROOT), "held": True, "retrieved": (d.get("meta") or {}).get("retrieved"),
           "placed_by_api": 0, "outside_its_counties": 0, "no_county_to_test": 0, "not_found": 0, "from": {}}
    for r in want:
        p = pts.get(r["api"])
        if p is None:
            out["not_found"] += 1
            continue
        named = [k for k in (names.get(re.sub(r"[^a-z0-9]", "", (r["county"] or "").lower())), by_code.get(r["api"][:3]))
                 if k is not None]
        if not named:
            out["no_county_to_test"] += 1
            continue
        if min(county_shapes.shapes()[k].distance_m(p[1], p[0]) for k in named) / MILE_M > 1.0:   # named: held
            out["outside_its_counties"] += 1
            continue
        r["lat"], r["lon"], r["placed_by"] = p[0], p[1], "rrc_api"
        out["placed_by_api"] += 1
        out["from"][p[2]] = out["from"].get(p[2], 0) + 1
    return out


def _metres(lat1, lon1, lat2, lon2) -> float:
    from pyproj import Geod                       # along the GRS80 ellipsoid, as the rows measure (round 7, step 62)
    return Geod(ellps="GRS80").inv(lon1, lat1, lon2, lat2)[2]


def build(src: dict, out_path: str = OUT_PATH) -> dict:
    cols, sheet = read_list(src["zip"])
    recs = records(cols)
    check = datum_check(recs, cols)                       # over the listed positions only, before any is placed by API
    if check and check.get("matched") and check["median_m_moved"] >= check["median_m_as_listed"]:
        raise SystemExit(f"the list's positions no longer read as NAD27 against the Commission's NAD83 bottom spots "
                         f"({check}); settle the datum before building")
    as_listed = sum(1 for r in recs if r["lat"] is not None)
    by_api = place_by_api(recs)
    recs.sort(key=lambda r: r["api"])
    with open(src["zip"], "rb") as fh:
        body = fh.read()
    by_district: dict = {}
    for r in recs:
        by_district[r["district"] or "?"] = by_district.get(r["district"] or "?", 0) + 1
    placed = sum(1 for r in recs if r["lat"] is not None)
    months = sorted(r["months"] for r in recs if r["months"] is not None)
    meta = {
        "version": VERSION,
        "position_scale": SCALE,
        "retrieved": src.get("fetched") or _dt.date.today().isoformat(),   # the day the list was fetched, not rebuilt
        "source": "Railroad Commission of Texas: Orphan Wells with Delinquent P-5 Greater Than 12 Months",
        "page_url": PAGE_URL,
        "page_updated": src.get("page_updated"),
        "download_url": src.get("url"),
        "download_bytes": len(body),
        "download_sha256": hashlib.sha256(body).hexdigest(),
        "workbook": sheet["workbook"],
        "sheet": sheet["sheet"],
        "definition": DEFINITION,
        "columns_read": sorted(KEEP),
        "columns_stepped_over": sheet["stepped_over"],
        "wells": len(recs),
        "placed": placed,
        "placed_as_listed": as_listed,
        "placed_by_api": by_api,
        "unplaced": len(recs) - placed,
        "by_district": dict(sorted(by_district.items())),
        "months_listed": {"min": months[0], "median": months[len(months) // 2], "max": months[-1]} if months else None,
        "datum": ("NAD27 as listed, moved to NAD83 by pyproj's EPSG:4267 to 4269 transform; checked each build against "
                  "the Commission's NAD83 bottom spots for the same API numbers (rrc_wellbores.json.gz)"),
        "datum_check": check,
        "layout": ("columns, one position per well: api (8-digit, county code and well number), lat and lon (NAD83 "
                   "degrees x position_scale, 10^8 since round 9, step 80: every decimal kept, up to eight; null where neither the list nor RRC's map gives one), placed_by (null where the "
                   "list gives the position, 'rrc_api' where RRC's GIS viewer gives it for the API number), months "
                   "(CALC_MONTHS_P5_INACT, the months RRC counts, 12 or more), county and district (as listed)"),
        "note": ("a well the Commission lists as orphaned: inactive, with its operator's P-5 delinquent; not a well found "
                 "leaking or scheduled for plugging, and no plugging date is given. The operator, lease, well and field "
                 "names on the list are never read"),
    }
    cols_out = {"api": [r["api"] for r in recs],
                "lat": [None if r["lat"] is None else round(keep(r["lat"]) * SCALE) for r in recs],
                "lon": [None if r["lon"] is None else round(keep(r["lon"]) * SCALE) for r in recs],
                "placed_by": [r.get("placed_by") for r in recs],
                "months": [r["months"] for r in recs],
                "county": [r["county"] for r in recs],
                "district": [r["district"] for r in recs]}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with gzip.open(out_path + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump({"meta": meta, **cols_out}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the zip the last fetch kept")
    a = ap.parse_args(argv)
    src = held() if a.no_download else fetch()
    m = build(src)
    c = m.get("datum_check") or {}
    print(f"{m['wells']:,} orphaned wells listed ({m['placed']:,} placed, {m['placed_by_api']['placed_by_api']:,} of them "
          f"by API number, {m['unplaced']:,} without a position), "
          f"page updated {m['page_updated']}, {m['workbook']}; datum check: {c.get('matched', 0):,} matched, median "
          f"{c.get('median_m_as_listed')} m as listed, {c.get('median_m_moved')} m moved → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
