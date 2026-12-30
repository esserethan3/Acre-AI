#!/usr/bin/env python3
"""TWDB public water system service areas → data/overlays/pws_areas.geojson,
and the systems' own SDWIS facts → data/pws/systems.json.

What. TWDB's Water Service Boundary Viewer publishes the service-area
boundaries public water systems submitted to it (4,621 polygons on
2026-09-16, each with the TCEQ PWS id, the system's name, whether it is
active, who drew it and when it was last updated) as a map service that
answers without a token. This builder pages the layer with geometry
simplified at the service (maxAllowableOffset 0.0005°, about 50 m),
re-reads any record that came back without rings at full precision, drops
the ones the service itself holds without a boundary (31 on 2026-09-16,
listed systems with placeholder dates and no drawing), and writes the rest
as an overlay for landoverlay's point-in-polygon lookup; it also reads EPA's
SDWIS WATER_SYSTEM table for Texas (through build_pws's projected pull,
which never reads the contact columns) into one record per PWS id: type,
activity, groundwater or surface water, population served, service
connections, wholesaler flag, primary source.

What it is not. A service-area polygon is where a utility reports serving
on the date it drew it — TWDB calls the layer provisional — not a
will-serve commitment, not an available-capacity figure and not a tap;
the CCN holds the right to serve, and the utility's own capacity statement
is a record to request. SDWIS counts are the system's most recent
inventory, not a measurement at the parcel. The site line (pwsarea.py)
says so.

Sources (read 2026-09-16):
  https://services.twdb.texas.gov/arcgis/rest/services/PWS/Public_Water_Service_Areas/MapServer/0
  https://data.epa.gov/efservice/SDWIS/WATER_SYSTEM/PRIMACY_AGENCY_CODE/TX  (via build_pws._pull)

Usage:
  python3 platform/bulk/build_pws_areas.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request

VERSION = "pws-areas-1"
UA = "Mozilla/5.0 (ACRE AI; water service areas)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "overlays", "pws_areas.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "pws_areas.meta.json")
SYSTEMS_PATH = os.path.join(ROOT, "data", "pws", "systems.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "twdb_pws")
LAYER = "https://services.twdb.texas.gov/arcgis/rest/services/PWS/Public_Water_Service_Areas/MapServer/0"
FIELDS = ("PWSId", "PWSName", "Source", "Active", "LUpDateTime", "SubmitDateTime")
PAGE = 1000
TOLERANCE_DEG = 0.0005

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pws  # noqa: E402  (its projected SDWIS pull; contact columns never read)


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def pull_areas(raw_dir: str, do_download: bool) -> list[dict]:
    feats: list[dict] = []
    offset = 0
    while True:
        path = os.path.join(raw_dir, f"areas_{offset}.json")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        elif do_download:
            q = {"where": "1=1", "outFields": ",".join(FIELDS), "returnGeometry": "true", "outSR": "4326", "orderByFields": "ObjectId",
                 "maxAllowableOffset": str(TOLERANCE_DEG), "geometryPrecision": "4", "resultOffset": str(offset), "resultRecordCount": str(PAGE), "f": "json"}
            d = None
            for attempt in range(5):
                try:
                    d = _get(LAYER + "/query?" + urllib.parse.urlencode(q))
                    break
                except (OSError, ValueError) as exc:
                    print(f"  offset {offset}: {exc}; retry {attempt + 1}", file=sys.stderr)
                    time.sleep(3.0 * (attempt + 1))
            if d is None or "error" in d:
                raise RuntimeError(f"offset {offset}: {d.get('error') if d else 'unreachable'}")
            os.makedirs(raw_dir, exist_ok=True)
            with open(path + ".part", "w", encoding="utf-8") as fh:
                json.dump(d, fh)
            os.replace(path + ".part", path)
        else:
            break
        page = d.get("features") or []
        feats.extend(page)
        if not d.get("exceededTransferLimit") or not page:
            break
        offset += len(page)
    return feats


def pull_fixes(feats: list[dict], raw_dir: str, do_download: bool) -> list[dict]:
    """The features the paged pull returned without rings, re-read by PWS id
    without simplification and cached. On 2026-09-16 all 31 such records
    carried no rings at full precision either: systems listed with no drawn
    boundary (placeholder dates of 1900), which the overlay cannot hold."""
    missing = sorted({str((f.get("attributes") or {}).get("PWSId") or "").strip() for f in feats
                      if not ((f.get("geometry") or {}).get("rings"))})
    missing = [m for m in missing if m]
    if not missing:
        return []
    path = os.path.join(raw_dir, "areas_fix.json")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("features") or []
    if not do_download:
        return []
    fixed: list[dict] = []
    for i in range(0, len(missing), 50):
        ids = ",".join("'" + m.replace("'", "") + "'" for m in missing[i:i + 50])
        q = {"where": f"PWSId IN ({ids})", "outFields": ",".join(FIELDS), "returnGeometry": "true", "outSR": "4326",
             "geometryPrecision": "5", "f": "json"}
        d = None
        for attempt in range(5):
            try:
                d = _get(LAYER + "/query?" + urllib.parse.urlencode(q))
                break
            except (OSError, ValueError) as exc:
                print(f"  fix batch {i}: {exc}; retry {attempt + 1}", file=sys.stderr)
                time.sleep(3.0 * (attempt + 1))
        if d is None or "error" in d:
            raise RuntimeError(f"fix batch {i}: {d.get('error') if d else 'unreachable'}")
        fixed.extend(d.get("features") or [])
    os.makedirs(raw_dir, exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump({"features": fixed, "ids": missing}, fh)
    os.replace(path + ".part", path)
    return fixed


def _signed_area(ring) -> float:
    a = 0.0
    for i in range(len(ring) - 1):
        a += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    return a / 2.0


def rings_to_geometry(rings) -> dict | None:
    """Esri rings (outer rings clockwise, holes counter-clockwise) → a GeoJSON
    Polygon or MultiPolygon, holes assigned to the outer ring containing
    their first vertex; degenerate rings dropped."""
    from shapely.geometry import Polygon, Point, mapping
    outers, holes = [], []
    for r in rings or []:
        pts = [(round(float(x), 4), round(float(y), 4)) for x, y in r if len(r) >= 4]
        if len(pts) < 4:
            continue
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        (holes if _signed_area(pts) > 0 else outers).append(pts)
    if not outers and holes:                    # a layer that drew everything counter-clockwise
        outers, holes = holes, []
    polys = []
    for o in outers:
        try:
            p = Polygon(o)
            if not p.is_valid:
                p = p.buffer(0)
            if not p.is_empty:
                polys.append([o, p])
        except (ValueError, TypeError):
            continue
    if not polys:
        return None
    assigned = [[] for _ in polys]
    for h in holes:
        pt = Point(h[0])
        for i, (_, p) in enumerate(polys):
            if p.contains(pt):
                assigned[i].append(h)
                break
    shapes = []
    for (o, _), hs in zip(polys, assigned):
        try:
            g = Polygon(o, hs)
            if not g.is_valid:
                g = g.buffer(0)
            if not g.is_empty:
                shapes.append(g)
        except (ValueError, TypeError):
            continue
    if not shapes:
        return None
    if len(shapes) == 1:
        return mapping(shapes[0])
    from shapely.geometry import MultiPolygon
    from shapely.ops import unary_union
    u = unary_union(shapes)
    return mapping(u if u.geom_type in ("Polygon", "MultiPolygon") else MultiPolygon([s for s in shapes if s.geom_type == "Polygon"]))


def _day(ms) -> str | None:
    """The service's milliseconds as a day. An empty date comes from its database as 1899-12-30 (the database's zero) or
    1900-01-01, and those are no day on which anyone drew a boundary: None (82 areas were told as "boundary updated
    1899-12-30" until 2026-12-30)."""
    try:
        day = _dt.datetime.fromtimestamp(int(ms) / 1000, _dt.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    return day if day >= "1901" else None


def normalize(feats: list[dict]) -> list[dict]:
    out = []
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        pwsid = str(a.get("PWSId") or "").strip().upper()
        geom = rings_to_geometry(g.get("rings"))
        if not pwsid or geom is None:
            continue
        coords = geom["coordinates"]
        xs = [p[0] for ring in (coords if geom["type"] == "Polygon" else [r for poly in coords for r in poly]) for p in ring]
        ys = [p[1] for ring in (coords if geom["type"] == "Polygon" else [r for poly in coords for r in poly]) for p in ring]
        props = {"PWSID": pwsid, "NAME": str(a.get("PWSName") or "").strip(), "ACTIVE": int(a.get("Active") or 0),
                 "SOURCE": str(a.get("Source") or "").strip(), "UPDATED": _day(a.get("LUpDateTime")), "SUBMITTED": _day(a.get("SubmitDateTime"))}
        out.append({"type": "Feature", "properties": props, "geometry": geom, "bbox": [min(xs), min(ys), max(xs), max(ys)]})
    out.sort(key=lambda f: (f["properties"]["PWSID"], f["bbox"]))
    return out


def systems(rows: list[dict]) -> dict:
    """SDWIS WATER_SYSTEM rows (already projected to build_pws.SYSTEM_COLS) → {pwsid: facts}."""
    out = {}
    for r in rows:
        pid = str(r.get("pwsid") or "").strip().upper()
        if not pid:
            continue
        def _int(v):
            try:
                return int(float(v)) if v not in (None, "") else None
            except (TypeError, ValueError):
                return None
        out[pid] = {"name": str(r.get("pws_name") or "").strip(), "type": str(r.get("pws_type_code") or "").strip(),
                    "activity": str(r.get("pws_activity_code") or "").strip(), "gw_sw": str(r.get("gw_sw_code") or "").strip(),
                    "owner_type": str(r.get("owner_type_code") or "").strip(), "population": _int(r.get("population_served_count")),
                    "connections": _int(r.get("service_connections_count")), "wholesaler": str(r.get("is_wholesaler_ind") or "").strip().upper() == "Y",
                    "primary_source": str(r.get("primary_source_code") or "").strip()}
    return out


def build(out_path: str = OUT_PATH, meta_path: str = META_PATH, systems_path: str = SYSTEMS_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    raw = pull_areas(raw_dir, do_download)
    fixes = {str((f.get("attributes") or {}).get("PWSId") or "").strip(): f for f in pull_fixes(raw, raw_dir, do_download)}
    raw = [fixes.get(str((f.get("attributes") or {}).get("PWSId") or "").strip(), f) if not ((f.get("geometry") or {}).get("rings")) else f for f in raw]
    feats = normalize(raw)
    # The systems the service lists without a drawn boundary, kept by id with
    # the reason, so the omission is auditable and nobody draws one for them.
    held = {f["properties"]["PWSID"] for f in feats}
    without = sorted(({"pwsid": str((f.get("attributes") or {}).get("PWSId") or "").strip(),
                       "name": str((f.get("attributes") or {}).get("Name") or "").strip(),
                       "why": "no rings at the service, at full precision too" if str((f.get("attributes") or {}).get("PWSId") or "").strip() in fixes
                              else "no rings at the service"}
                      for f in raw if str((f.get("attributes") or {}).get("PWSId") or "").strip() not in held),
                     key=lambda r: r["pwsid"])
    today = _dt.date.today().isoformat()
    meta = {"source": "Texas Water Development Board — Water Service Boundary Viewer, public water system service areas (provisional, as submitted by the systems)",
            "source_url": LAYER, "vintage": f"TWDB map service as read {today}", "retrieved": today, "features": len(feats),
            "active": sum(1 for f in feats if f["properties"]["ACTIVE"]), "simplify_tolerance_m": 50, "served": len(raw),
            "reread_at_full_precision": len(fixes), "dropped_without_geometry": len(raw) - len(feats),
            "without_geometry": without,
            "note": "PWSID is the TCEQ public water system id, NAME the system's name, ACTIVE TWDB's flag, SOURCE who "
                    "drew the boundary, UPDATED when (null where TWDB holds no date). Where a utility reports serving "
                    "— never a will-serve, a capacity figure or a tap. Read at render time by pwsarea.py for "
                    "the water-system line."}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(meta_path + ".tmp", meta_path)
    sys_meta = {"version": VERSION, "retrieved": today, "source": build_pws.API + "/WATER_SYSTEM/PRIMACY_AGENCY_CODE/TX",
                "columns": list(build_pws.SYSTEM_COLS), "withheld": list(build_pws.WITHHELD)}
    rows = build_pws._pull("WATER_SYSTEM", build_pws.SYSTEM_COLS) if do_download else []
    sysd = systems(rows)
    if sysd or not os.path.exists(systems_path):
        sys_meta["systems"] = len(sysd)
        os.makedirs(os.path.dirname(systems_path), exist_ok=True)
        with open(systems_path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"meta": sys_meta, "systems": sysd}, fh, separators=(",", ":"), sort_keys=True)
        os.replace(systems_path + ".tmp", systems_path)
    if not sysd and os.path.exists(systems_path):            # --no-download keeps the file already there
        with open(systems_path, encoding="utf-8") as fh:
            sysd = json.load(fh).get("systems") or {}
    meta["systems"] = len(sysd)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['features']:,} service areas ({m['active']:,} active) → {OUT_PATH}; {m['systems']:,} SDWIS systems → {SYSTEMS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
