#!/usr/bin/env python3
"""The Railroad Commission's position for the wells the platform could not place by their own points →
data/water/rrc_api_locations.json.

    python3 platform/bulk/build_rrc_api_locations.py [--no-download]

WHICH WELLS (oilfield-water round 5, step 44). Two sets, by API number:
  - FracFocus's unmeasured jobs whose wells the casing store (surface_casing.json.gz) does not hold: jobs whose own
    point lies more than a mile outside both counties they name, or whose copies lie more than a mile apart (730 jobs,
    709 wells, in the store of 2026-10-30), read from fracfocus_tx.json.gz;
  - the orphaned wells RRC's list gives no position (509 on the list of 2026-09-26), read from the list itself.

WHERE EACH IS LOOKED UP, in order, the first that answers kept:
  1. RRC's GIS viewer, Horiz/Dir Surface Locations (layer 9): a horizontal or directional well's surface hole;
  2. the viewer's Well Locations (layer 1): a well's surface location;
  3. the Commission's bottom spots held in rrc_wellbores.json.gz: a well neither layer answers for is taken as vertical,
     its bottom under its surface hole (round 4's rule for a vertical well).
Only the API number, the NAD83 position (GIS_LAT83, GIS_LONG83) and the layer's location-source code are read: the
layers' well numbers and symbols are never requested. Whether a position is used is the reader's call: FracFocus's
builder and the orphan builder each keep one only inside, or within a mile of, a county the job or well names.

WHAT IT IS NOT. A position on RRC's map for an API number: not a survey, and not the well's status.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import SCALE, Tally, keep  # noqa: E402  (round 9, step 80: the source's published precision)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "rrc_api_locations.json")
FRACFOCUS = os.path.join(ROOT, "data", "water", "fracfocus_tx.json.gz")
CASING = os.path.join(ROOT, "data", "water", "surface_casing.json.gz")
BOTTOM_SPOTS = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")
VIEWER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{layer}/query"
LAYERS = ((9, "layer9", "Horiz/Dir Surface Locations"), (1, "layer1", "Well Locations"))
FIELDS = "API,GIS_LAT83,GIS_LONG83,GIS_LOCATION_SOURCE"           # nothing else of a layer is asked for
UA = "ACRE AI (oilfield water: RRC locations by API number)"
BATCH = 100
MILE = 1.0                                                      # the readers' county rule, in miles (FracFocus's CONFLICT_MI)


def _get(url: str, tries: int = 3) -> dict:
    """A query's JSON. A 403 or 407 is a refusal, raised at once and never retried."""
    last: Exception | None = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                d = json.loads(r.read().decode("utf-8"))
            if "error" in d:
                raise RuntimeError(f"the viewer answered an error: {d['error']}")
            return d
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise SystemExit(f"{url.split('?')[0]} refused ({e.code}); nothing is written")
            last = e
        except (OSError, ValueError, RuntimeError) as e:
            last = e
        time.sleep(5 * (i + 1))
    raise SystemExit(f"{url.split('?')[0]}: {last}; nothing is written")


def viewer(layer: int, apis: list[str]) -> dict[str, tuple[float, float, str]]:
    """{api: (lat, lon, location source)} from one layer, the lowest OBJECTID kept where a well has several points."""
    out: dict[str, tuple[float, float, str]] = {}
    for i in range(0, len(apis), BATCH):
        part = apis[i:i + BATCH]
        q = urllib.parse.urlencode({"where": "API IN (" + ",".join(f"'{a}'" for a in part) + ")", "outFields": FIELDS,
                                    "orderByFields": "OBJECTID", "returnGeometry": "false", "f": "json"})
        d = _get(VIEWER.format(layer=layer) + "?" + q)
        if d.get("exceededTransferLimit"):
            raise SystemExit(f"layer {layer} capped a batch of {len(part)} API numbers; nothing is written")
        for f in d.get("features") or []:
            a = f.get("attributes") or {}
            api, lat, lon = str(a.get("API") or "").strip(), a.get("GIS_LAT83"), a.get("GIS_LONG83")
            if api in part and api not in out and lat not in (None, 0) and lon not in (None, 0):
                out[api] = (float(lat), float(lon), str(a.get("GIS_LOCATION_SOURCE") or "").strip())
        time.sleep(0.5)
    return out


def bottom_spots(apis: set[str], path: str | None = None) -> dict[str, tuple[float, float]]:
    path = path or BOTTOM_SPOTS
    if not os.path.exists(path):
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)        # 10^8 since round 8, step 73; 10^5 before
    return {f"{a:08d}": (y / s, x / s) for a, y, x in zip(d["api"], d["lat"], d["lon"])
            if a and a > 0 and y is not None and x is not None and f"{a:08d}" in apis}


def wanted_fracfocus(path: str | None = None, casing: str | None = None) -> tuple[set[str], int]:
    """(the wells, the jobs): FracFocus's jobs its own point leaves unmeasured whose wells the casing store does not hold.
    Unmeasured is judged on FracFocus's point (off_county_mi, place_conflict), so a job placed from here stays wanted."""
    path, casing = path or FRACFOCUS, casing or CASING
    if not os.path.exists(path):
        return set(), 0
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    ix = {f: i for i, f in enumerate(d["meta"]["fields"])}
    held = set()
    if os.path.exists(casing):
        with gzip.open(casing, "rt", encoding="utf-8") as fh:
            c = json.load(fh)
        held = {f"{a:08d}" for a, y, x in zip(c.get("api") or [], c.get("lat") or [], c.get("lon") or [])
                if a and a > 0 and y is not None and x is not None}
    jobs = [j for j in d["jobs"] if (j[ix["ff_lat"]] if j[ix["placed_by"]] else j[ix["lat"]]) is not None
            and (j[ix["place_conflict"]] or (j[ix["off_county_mi"]] is not None and j[ix["off_county_mi"]] > MILE))
            and str(j[ix["api10"]] or "")[2:10] not in held]
    return {str(j[ix["api10"]])[2:10] for j in jobs}, len(jobs)


def wanted_orphans(download: bool) -> set[str]:
    """The orphaned wells the list itself gives no position, from the list the orphan builder last fetched (refresh.sh
    builds the orphans, then this, then the orphans again from the same list); fetched here only if none is held."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_orphan_wells as _ow                                      # noqa: E402
    try:
        src = _ow.held()
    except SystemExit:
        if not download:
            return set()
        src = _ow.fetch()
    cols, _sheet = _ow.read_list(src["zip"])
    return {r["api"] for r in _ow.records(cols) if r["lat"] is None}


def build(download: bool = True, out_path: str = OUT_PATH) -> dict:
    ff, ff_jobs = wanted_fracfocus()
    orphans = wanted_orphans(download)
    apis = sorted(ff | orphans)
    if not download:
        if not os.path.exists(out_path):
            raise SystemExit(f"{os.path.relpath(out_path, ROOT)} is not held; run without --no-download")
        with open(out_path, encoding="utf-8") as fh:
            return json.load(fh)["meta"]
    found: dict[str, tuple] = {}
    for layer, key, _name in LAYERS:
        for a, (lat, lon, src) in viewer(layer, [a for a in apis if a not in found]).items():
            found[a] = (lat, lon, key, src)
    for a, (lat, lon) in bottom_spots({a for a in apis if a not in found}).items():
        found[a] = (lat, lon, "bottom", None)
    rows = sorted(found.items())
    tally = Tally()
    for _a, v in rows:
        tally.add(v[0], v[1])
    by = {k: sum(1 for _a, v in rows if v[2] == k) for _l, k, _n in LAYERS}
    by["bottom"] = sum(1 for _a, v in rows if v[2] == "bottom")
    meta = {
        "version": "rrc-api-locations-2",
        "retrieved": _dt.date.today().isoformat(),
        "source": "Railroad Commission of Texas: the public GIS viewer's well layers, and its bottom spots held in rrc_wellbores.json.gz",
        "layers": {key: {"layer": layer, "name": name, "url": VIEWER.format(layer=layer).rsplit("/query", 1)[0]}
                   for layer, key, name in LAYERS},
        "wanted": {"fracfocus_jobs": ff_jobs, "fracfocus_wells": len(ff), "orphan_wells": len(orphans), "wells": len(apis)},
        "found": by, "not_found": len(apis) - len(rows),
        "order": ("layer 9's surface hole for a horizontal or directional well, else layer 1's surface location, else the "
                  "held bottom spot of a well neither layer answers for, taken as vertical"),
        "read": "the API number, the NAD83 position and the layer's location-source code; never a well number or symbol",
        "datum": "NAD83 (the layers' GIS_LAT83 and GIS_LONG83; the bottom spots are NAD83 too)",
        "position_scale": SCALE,
        "positions": "degrees x position_scale: every decimal the viewer and the bottom-spot store give, up to eight (round 9, step 80; five before)",
        "decimals_published": tally.meta(),
        "is_not": "a position on RRC's map for an API number: not a survey, and not the well's status",
    }
    out = {"meta": meta, "api": [a for a, _v in rows], "lat": [round(keep(v[0]) * SCALE) for _a, v in rows],
           "lon": [round(keep(v[1]) * SCALE) for _a, v in rows], "from": [v[2] for _a, v in rows],
           "location_source": [v[3] for _a, v in rows],
           "wanted_by": ["both" if a in ff and a in orphans else "fracfocus" if a in ff else "orphans" for a, _v in rows]}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def held_points(path: str | None = None) -> dict[str, tuple[float, float, str]]:
    """{api: (lat, lon, where from)} from the store; {} without it."""
    path = path or OUT_PATH
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)       # 10^8 since round 9, step 80; 10^5 before
    return {a: (y / s, x / s, f) for a, y, x, f in zip(d["api"], d["lat"], d["lon"], d["from"])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="report the store held; fetch nothing")
    a = ap.parse_args(argv)
    m = build(download=not a.no_download)
    print(f"{m['wanted']['wells']:,} wells wanted ({m['wanted']['fracfocus_wells']:,} for {m['wanted']['fracfocus_jobs']:,} "
          f"FracFocus jobs, {m['wanted']['orphan_wells']:,} orphaned): {m['found']} found, {m['not_found']:,} not → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
