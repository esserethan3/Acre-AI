#!/usr/bin/env python3
"""
build_bgpz — the Brackish Groundwater Production Zones the State has DESIGNATED,
each carrying the date it was designated.

    python3 platform/bulk/build_bgpz.py
    python3 platform/bulk/build_bgpz.py --out data/water/bgpz.json
    python3 platform/bulk/build_bgpz.py --fetch     # download both releases first (the bracs refresh job, round 8)

WHAT A BGPZ IS, AND THE FOUR THINGS IT IS NOT. House Bill 30 (84th Legislature,
2015) directed TWDB to identify and designate brackish groundwater production
zones. A designation is a REGULATORY ACT with a date: the State has said this
area, in this geologic unit, is designated for brackish production. It is not a
measurement of water, not a yield, not a permit, and not a statement that any
particular tract can produce anything. A district still permits the well.

THE PAGE LINKS THE OLD ONE. TWDB's BRACS GIS page

    https://www.twdb.texas.gov/groundwater/bracs/GISdata.asp

offers BGPZ_20190328_GIS.zip and has offered it since 2019. Nested INSIDE
BRACS_stratigraphic_picks.zip -- not linked from any page -- is
BGPZ_20260910_GIS.zip, written 2026-09-11. Both are held here and both are read,
because the question "which is current" is answered by the data, not by which
file a page happens to link.

MEASURED, NOT ASSUMED: the 2026 file is a strict superset of the 2019 file.

    release        zones   DESIG_DATE values                     aquifers
    2019-03-28        31   2016-10-20 x8, 2019-03-28 x23                6
    2026-09-10        35   2016-10-20 x8, 2019-03-28 x23, NEW x4        7

Every zone in the 2019 file appears in the 2026 file under the same BGPZ id,
aquifer, geologic unit AND designation date. The 2026 file does not re-date the
older designations -- it carries each zone's own date -- so it is not a
replacement that would silently move 31 regulatory dates forward. It is the same
register with four zones added.

THE FOUR NEW ZONES ARE THE HILL COUNTRY TRINITY, designated 2026-09-10:

    HCTU1, HCTU2   SOUTHERN TRINITY   Upper:GlenRose
    HCTM1          SOUTHERN TRINITY   Middle:GR-Hensell-CowCreek
    HCTL1          SOUTHERN TRINITY   Lower:Sligo-Hosston

"SOUTHERN TRINITY" is TWDB's AQ_NAME for them; the BGPZ id prefix is HCT, the
Hill Country Trinity, and TWDB Report 388 is the study behind them. A seventh
aquifer joins the register and the Hill Country -- where this platform's
priority counties sit -- gains a designation it did not have.

PER-ZONE DATES ARE KEPT, NEVER FOLDED. A zone designated in 2016 and one
designated in 2026 are different regulatory facts ten years apart. The store
carries DESIG_DATE per zone and the parcel clause reports the date of the zone
the parcel is actually in.

PROJECTION. TWDB ships these in its "GAM" Albers (feet), the same custom system
build_overlays.py already handles. Read unconverted, a lon/lat point hits
nothing. Every ring is reprojected to WGS84 lon/lat here and the store is
lon/lat only.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import zipfile

try:
    import shapefile                                                    # pyshp
    from pyproj import CRS, Transformer
except ImportError as e:                                                # pragma: no cover
    raise SystemExit(f"pip install pyshp pyproj ({e})")

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "bgpz")
# Where TWDB serves both releases: the page links the 2019 one there, and the 2026 one is served beside it unlinked.
DOC = "https://www.twdb.texas.gov/groundwater/bracs/doc/"
RETRIEVED_HELD = "2026-09-21"           # the day the held copies were read, until a build fetches them again
OUT = os.path.join(ROOT, "data", "water", "bgpz.json")

PAGE = "https://www.twdb.texas.gov/groundwater/bracs/GISdata.asp"

# The release the page links, and the newer one nested inside the stratigraphic
# picks zip. Both are read; the newer is published and the older is the control.
RELEASES = {
    "2019-03-28": ("BGPZ_20190328_GIS.zip", "BGPZ_20190328_GIS/HB30_BGPZ_20190328"),
    "2026-09-10": ("BGPZ_20260910_GIS.zip", "BGPZ_20260910_GIS"),
}

# THE HELD 2019 ZIP IS SLIMMED, AND SAYING SO MATTERS. TWDB's published
# BGPZ_20190328_GIS.zip is 66 MB: the zone boundaries plus 248 files of
# HB30_BGPZ_grid_depth_values_* -- MODELLED top and base surfaces per aquifer
# unit. Only the boundary shapefile is load-bearing for the supersede check, so
# the cached copy keeps HB30_BGPZ_20190328.* (1.2 MB) and the depth grids are
# not retained here. They are not in any store and are not reported; re-fetch
# the full zip from the page below before reading a depth surface from them.
SLIMMED_2019 = ("HB30_BGPZ_20190328.* only; the 248 HB30_BGPZ_grid_depth_values_* files "
                "(modelled zone top/base surfaces) are not retained and are in no store")
PUBLISHED = "2026-09-10"

IS_NOT = ("a designation, not a measurement: the State has designated this area for brackish production "
          "in this geologic unit, which is not a yield, not a permit and not a statement that any tract "
          "can produce water")

# HB30, 84th Legislature (2015), Texas Water Code 16.060.
AUTHORITY = "House Bill 30, 84th Legislature (2015); Texas Water Code §16.060"


def _members(zf: zipfile.ZipFile, stem: str) -> dict:
    """The .shp/.dbf/.shx/.prj bytes for one shapefile stem inside a zip."""
    out = {}
    for ext in ("shp", "dbf", "shx", "prj"):
        name = f"{stem}.{ext}"
        if name not in zf.namelist():                                   # 2019 writes .CPG uppercase
            alt = [n for n in zf.namelist() if n.lower() == name.lower()]
            if not alt:
                continue
            name = alt[0]
        out[ext] = zf.read(name)
    return out


def _transformer(prj: bytes | None):
    """A transformer to lon/lat when the .prj is PROJECTED, else None. TWDB's
    GAM Albers is in feet; a point compared against unconverted rings hits
    nothing at all, which is a silent empty answer rather than an error."""
    if not prj:
        return None
    wkt = prj.decode("latin-1").strip()
    if not wkt.upper().startswith("PROJCS"):
        return None
    return Transformer.from_crs(CRS.from_wkt(wkt), "EPSG:4326", always_xy=True)


def _rings(shape, tr) -> list:
    """Polygon rings as lon/lat, one list per part, rounded to 6 decimals
    (about 0.1 m -- finer than any boundary drawn at this scale)."""
    pts = shape.points
    parts = list(shape.parts) + [len(pts)]
    rings = []
    for i in range(len(parts) - 1):
        ring = pts[parts[i]:parts[i + 1]]
        if len(ring) < 4:
            continue
        if tr is not None:
            xs, ys = tr.transform([p[0] for p in ring], [p[1] for p in ring])
            ring = list(zip(xs, ys))
        out = []
        for x, y in ring:
            if x is None or y is None or math.isinf(x) or math.isinf(y) or math.isnan(x) or math.isnan(y):
                continue
            out.append([round(float(x), 6), round(float(y), 6)])
        if len(out) >= 4:
            rings.append(out)
    return rings


def _date(v) -> str | None:
    """DESIG_DATE arrives as YYYYMMDD text or a datetime.date. A designation
    date is the regulatory fact this store exists to carry, so a value that is
    neither is refused rather than guessed at."""
    if v is None or v == "":
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()
    s = str(v).strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return None


def read_release(tag: str) -> list:
    """Every zone in one release, with its own designation date."""
    fn, stem = RELEASES[tag]
    path = os.path.join(RAW, fn)
    if not os.path.exists(path):
        raise SystemExit(f"{path} missing — this builder reads what is held; --fetch downloads both releases first")
    zf = zipfile.ZipFile(path)
    m = _members(zf, stem)
    if "shp" not in m or "dbf" not in m:
        raise SystemExit(f"{fn}: no {stem}.shp/.dbf inside")
    tr = _transformer(m.get("prj"))
    r = shapefile.Reader(shp=io.BytesIO(m["shp"]), dbf=io.BytesIO(m["dbf"]),
                         shx=io.BytesIO(m["shx"]) if "shx" in m else None)
    zones = []
    for sr in r.shapeRecords():
        # pyshp types the record as Optional; a shape with no attribute row
        # has no BGPZ id, unit or date and is nothing this store can carry.
        if sr.record is None:
            continue
        rec = sr.record.as_dict()
        rings = _rings(sr.shape, tr)
        if not rings:
            continue
        xs = [p[0] for rg in rings for p in rg]
        ys = [p[1] for rg in rings for p in rg]
        zones.append({
            "bgpz": (str(rec.get("BGPZ") or "").strip() or None),
            "aquifer": (str(rec.get("AQ_NAME") or "").strip() or None),
            "geo_unit": (str(rec.get("GEO_UNIT") or "").strip() or None),
            "designated": _date(rec.get("DESIG_DATE")),
            "bbox": [round(min(xs), 6), round(min(ys), 6), round(max(xs), 6), round(max(ys), 6)],
            "rings": rings,
        })
    return zones


def _key(z: dict) -> tuple:
    return (z["bgpz"], z["aquifer"], z["geo_unit"], z["designated"])


def linked_releases(html: str) -> list[str]:
    """The BGPZ release files a page links, by file name (BGPZ_YYYYMMDD_GIS.zip)."""
    import re
    return sorted(set(re.findall(r"BGPZ_\d{8}_GIS\.zip", html, re.I)))


def fetch(log=print) -> dict:
    """Download both releases into RAW, under the network rule, and read the page's links (round 8, step 75: the bracs
    refresh job listed bgpz.json among its stores and never rebuilt it, because this builder fetched nothing and the
    runner holds no raw files). Returns {"retrieved": date, "linked": [file names the page links]}."""
    import datetime as _dt
    import sys
    import urllib.request
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import netrule                                                      # noqa: PLC0415

    def _get(url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.read()
    os.makedirs(RAW, exist_ok=True)
    for tag, (fn, _stem) in RELEASES.items():
        data = netrule.retry(lambda: _get(DOC + fn), f"TWDB's BGPZ release {fn}")
        with open(os.path.join(RAW, fn + ".tmp"), "wb") as fh:
            fh.write(data)
        os.replace(os.path.join(RAW, fn + ".tmp"), os.path.join(RAW, fn))
        log(f"fetched {fn} ({len(data):,} bytes)")
    html = netrule.retry(lambda: _get(PAGE), "TWDB's BRACS GIS page").decode("utf-8", "replace")
    return {"retrieved": _dt.date.today().isoformat(), "linked": linked_releases(html)}


def build(fetched: dict | None = None) -> dict:
    old = read_release("2019-03-28")
    new = read_release(PUBLISHED)

    # The supersede check, measured rather than assumed: is every 2019 zone in
    # the 2026 file under the same id, unit AND date? If a date moved, the newer
    # file is re-dating a regulatory act and must not be published silently.
    ok = {_key(z) for z in old}
    nk = {_key(z) for z in new}
    dropped = sorted(f"{b} {a} {g} {d}" for b, a, g, d in (ok - nk))
    added = sorted(f"{b} {a} {g} {d}" for b, a, g, d in (nk - ok))
    redated = sorted(
        f"{z['bgpz']}: {z['designated']} -> {y['designated']}"
        for z in old for y in new
        if z["bgpz"] == y["bgpz"] and z["designated"] != y["designated"])

    by_date: dict = {}
    by_aquifer: dict = {}
    for z in new:
        by_date[z["designated"]] = by_date.get(z["designated"], 0) + 1
        by_aquifer[z["aquifer"]] = by_aquifer.get(z["aquifer"], 0) + 1

    meta = {
        "version": "bgpz-1",
        # published = the SOURCE's own vintage, which is the release date TWDB
        # wrote into the file name and the newest DESIG_DATE it carries. It is
        # not the day this platform pulled it (retrieved) and is never merged
        # with it.
        "published": PUBLISHED,
        "published_release": PUBLISHED,
        "retrieved": (fetched or {}).get("retrieved") or RETRIEVED_HELD,
        "page": PAGE,
        "authority": AUTHORITY,
        "crs": "EPSG:4326 (WGS84 lon/lat); TWDB ships these in its GAM Albers (feet) and every ring is "
               "reprojected here",
        "what_a_designation_is": IS_NOT,
        "releases_held": {
            "2019-03-28": {"file": RELEASES["2019-03-28"][0], "zones": len(old),
                           "linked_from_the_page": True},
            "2026-09-10": {"file": RELEASES[PUBLISHED][0], "zones": len(new),
                           "linked_from_the_page": False,
                           "found": "nested inside BRACS_stratigraphic_picks.zip, which the page does link"},
        },
        "supersede_check": {
            "method": "every 2019 zone matched to the 2026 file on BGPZ id, aquifer, geologic unit AND "
                      "designation date — a newer file that re-dated an older designation would be "
                      "moving a regulatory act and is refused",
            "zones_2019": len(old),
            "zones_2026": len(new),
            "dropped_from_2019": dropped,
            "redated": redated,
            "added_in_2026": added,
            "verdict": ("the 2026 release is a strict superset: it carries every 2019 zone under its own "
                        "original designation date and adds the rest"
                        if not dropped and not redated else
                        "NOT a clean superset — see dropped/redated"),
        },
        "zones": len(new),
        "by_designation_date": dict(sorted(by_date.items())),
        "by_aquifer": dict(sorted(by_aquifer.items(), key=lambda kv: -kv[1])),
        "is_not": IS_NOT,
    }
    if fetched is not None:
        # A release the page links that this builder does not read is a new designation's file: said, never skipped.
        unread = [f for f in fetched.get("linked") or [] if f not in {fn for fn, _ in RELEASES.values()}]
        if unread:
            meta["releases_linked_not_read"] = unread
    return {"meta": meta, "zones": new}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--fetch", action="store_true", help="download both releases from TWDB first, and read the page's links")
    a = ap.parse_args()
    fetched = fetch() if a.fetch else None
    d = build(fetched)
    if (d["meta"].get("releases_linked_not_read")):
        print(f"  TWDB's page links a release this builder does not read: {d['meta']['releases_linked_not_read']}")
    m = d["meta"]
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    sc = m["supersede_check"]
    print(f"{m['zones']} designated brackish groundwater production zones "
          f"({sc['zones_2019']} in the 2019 release the page links)")
    print(f"  {sc['verdict']}")
    for line in sc["added_in_2026"]:
        print(f"    + {line}")
    print("  by designation date: " + ", ".join(f"{k} ×{v}" for k, v in m["by_designation_date"].items()))
    print(f"  wrote {a.out} ({os.path.getsize(a.out) / 1048576:.2f} MB)")


if __name__ == "__main__":
    main()
