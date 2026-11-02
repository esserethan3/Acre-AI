#!/usr/bin/env python3
"""The Harris-Galveston and Fort Bend Subsidence Districts' own well registers,
from the feature services behind their public Well Radius Report tools
→ data/water/subsidence_wells.json

    python3 platform/bulk/build_subsidence_wells.py

WHY. Both districts' websites answer HTTP 406 (Mod_Security) to an identified
fetcher, so the crawler that located the other districts' registers recorded
them as SITE_REFUSED. That is a crawler obstacle, not an absent dataset: the
districts publish their permit-well layers on ArcGIS Online, without login,
as the data behind their "Well Radius Report" applications. This reads those
two services — every well, with the intended use and status the District
files it under, the year drilled, depth, first screen and diameter — and
checks the rows against the service's own count.

WHAT IS KEPT AND WHAT IS NOT. Location, intended use, status (decoded by the
service's own domain), year drilled, total depth, depth to first screen,
diameter, elevation, and for Fort Bend the permit term's years. The
District's well number, the permittee, the physical address and the case
number are dropped at the row (holder names and permit identifiers are never
carried). Neither service carries a permitted volume or a pumped volume —
the registers say WHICH wells and WHAT FOR, never HOW MUCH; the area totals
the districts publish separately (subsidence.json) are the only volumes held.

ROLL-UPS. Per district × regulatory area (the districts' own regulatory
geography, from subsidence.json's polygons) and per district × county, by
intended use and by status — counts of wells, never volumes.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import keep as keep_place  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
OUT = os.path.join(ROOT, "data", "water", "subsidence_wells.json")
UA = "acre-ai water research (urllib; subsidence district well registers)"
BASE = "https://services8.arcgis.com/7yRcAUzp7kyx5Z0i/arcgis/rest/services"
SERVICES = {
    "Harris-Galveston Subsidence District": {
        "layer": f"{BASE}/HGWells_RR_gdb/FeatureServer/0", "item": "20267a8653864a12a482e329f9c4ba1e",
        "app": "HGSD Well Radius Report (ArcGIS Online item abe6acac88d544fb8ecf22668a5ebf7b)",
        "fields": {"IntendedUse": "intended_use", "WellStatus": "status", "Diameter": "diameter_in", "YearDrill": "year_drilled",
                   "TotalDepth": "total_depth_ft", "DepthFirstScreen": "depth_first_screen_ft", "Elevation": "elevation_ft",
                   "Latitude": "lat", "Longitude": "lon"},
        "dropped": ["OBJECTID", "WellNo", "Permittee", "PhysicalAddress"]},
    "Fort Bend Subsidence District": {
        "layer": f"{BASE}/FBWells_RR_GDB/FeatureServer/0", "item": "8b244a300eb645f787fb8beeac5f5886",
        "app": "FBSD Well Radius Report (ArcGIS Online item bf8c7ef63f89408fa28d7ce2587aab13)",
        "fields": {"intendeduse": "intended_use", "wellstatus": "status", "diameter": "diameter_in", "yeardrill": "year_drilled",
                   "totaldepth": "total_depth_ft", "depthfirstscreen": "depth_first_screen_ft", "elevation": "elevation_ft",
                   "latitude": "lat", "longitude": "lon", "permitstart": "permit_start", "permitend": "permit_end"},
        "dropped": ["objectid", "case_number", "status_desc", "ca_object_id", "wellno", "permittee", "physicaladdress", "point_x", "point_y"]},
}


def _get(url: str, params: dict | None = None, tries: int = 4) -> dict:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def _num(v):
    if v in (None, "", " "):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _year(v):
    """A year as printed ('1952'), a blank, or an epoch-millisecond date (Fort Bend's permit dates)."""
    if v in (None, "", " "):
        return None
    if isinstance(v, (int, float)) and v > 10_000:
        return _dt.datetime.fromtimestamp(v / 1000, _dt.timezone.utc).year
    try:
        y = int(str(v).strip()[:4])
    except ValueError:
        return None
    return y if 1800 <= y <= 2100 else None


def pull(name: str, spec: dict) -> tuple[list[dict], dict]:
    layer = spec["layer"]
    info = _get(layer, {"f": "json"})
    domains = {f["name"]: {cv["code"]: cv["name"] for cv in f["domain"]["codedValues"]}
               for f in info.get("fields", []) if (f.get("domain") or {}).get("type") == "codedValue"}
    expected = _get(f"{layer}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    page = min(int(info.get("maxRecordCount") or 1000), 2000)
    src_fields = list(spec["fields"])
    off, rows = 0, []
    while True:
        d = _get(f"{layer}/query", {"where": "1=1", "outFields": ",".join(src_fields), "returnGeometry": "true", "outSR": 4326,
                                    "resultOffset": off, "resultRecordCount": page, "f": "json"})
        if "error" in d:
            raise SystemExit(f"{layer}: {d['error']}")
        feats = d.get("features") or []
        for f in feats:
            a, g = f["attributes"], f.get("geometry") or {}
            r: dict = {"district": name}
            for src, dst in spec["fields"].items():
                v = a.get(src)
                if dst in ("permit_start", "permit_end", "year_drilled"):
                    r[dst] = _year(v)
                elif dst == "status":
                    code = (v or "").strip() or None
                    r["status_code"] = code
                    r["status"] = domains.get(src, {}).get(code) if code else None
                elif dst == "intended_use":
                    # The domain decodes the long code to its short name; where a row's spelling differs from the domain
                    # ("used to fill or maintain" beside the domain's "file or maintan") the short name is the text
                    # before the dash, which is the same label. The printed value is kept beside it.
                    r[dst] = (domains.get(src, {}).get(v) or str(v).split(" - ")[0].strip()) if v else None
                    r["intended_use_as_printed"] = v
                elif dst in ("lat", "lon"):
                    r[dst] = _num(v)
                else:
                    r[dst] = _num(v)
            # The feature's own geometry where the printed coordinates are blank.
            if r.get("lat") is None and g.get("y") is not None:
                r["lat"], r["lon"] = keep_place(g["y"]), keep_place(g["x"])
            for k in ("total_depth_ft", "depth_first_screen_ft", "diameter_in"):
                # A printed 0 is the register's blank (no well is 0 ft deep or 0 in across), kept apart from a value.
                if r.get(k) is not None and r[k] <= 0:
                    r[k] = None
            rows.append(r)
        if not d.get("exceededTransferLimit") and len(feats) < page:
            break
        off += len(feats)
        time.sleep(0.5)
    if len(rows) != expected:
        raise SystemExit(f"{name}: service counts {expected}, {len(rows)} rows read — refused")
    edit = (info.get("editingInfo") or {}).get("dataLastEditDate")
    meta = {"layer": layer, "item": spec["item"], "published_as": spec["app"], "wells": len(rows), "service_count": expected,
            "data_last_edited": _dt.datetime.fromtimestamp(edit / 1000, _dt.timezone.utc).date().isoformat() if edit else None,
            "status_codes": domains.get("WellStatus") or domains.get("wellstatus"),
            "dropped_fields": spec["dropped"],
            "permit_term_fields": ("printed blank on every row" if "permitstart" in spec["fields"] and not any(r.get("permit_start") or r.get("permit_end") for r in rows)
                                   else "kept as years" if "permitstart" in spec["fields"] else "the layer has none"),
            "carries_no_volume": "the layer has no permitted-volume and no pumped-volume field; it is a register of wells, uses and "
                                 "statuses, and nothing here is an allocation"}
    return rows, meta


def rollups(rows: list[dict]) -> list[dict]:
    import subsidence  # noqa: E402  (platform/etl)
    try:
        import county_shapes  # noqa: E402  (platform/bulk)
    except Exception:  # noqa: BLE001
        county_shapes = None
    groups: dict[tuple, dict] = {}
    for r in rows:
        if r.get("lat") is None:
            continue
        a = subsidence.area_at(r["lat"], r["lon"])
        area = a.get("area") if a else None
        county = county_shapes.county_of(r["lon"], r["lat"]) if county_shapes else None
        r["regulatory_area"] = area
        r["county"] = county
        for scope, key in (("regulatory area", area), ("county", county)):
            if not key:
                continue
            g = groups.setdefault((r["district"], scope, key), {"district": r["district"], "scope": scope, "name": key, "wells": 0,
                                                                "by_intended_use": Counter(), "by_status": Counter()})
            g["wells"] += 1
            g["by_intended_use"][r.get("intended_use") or "(not stated)"] += 1
            g["by_status"][r.get("status") or "(not stated)"] += 1
    out = []
    for g in groups.values():
        out.append({**g, "by_intended_use": dict(g["by_intended_use"].most_common()), "by_status": dict(g["by_status"].most_common())})
    out.sort(key=lambda g: (g["district"], g["scope"], g["name"]))
    return out


def build() -> dict:
    wells, sources = [], {}
    for name, spec in SERVICES.items():
        rows, m = pull(name, spec)
        wells.extend(rows)
        sources[name] = m
        print(f"{name}: {len(rows):,} wells (service count {m['service_count']:,}, data last edited {m['data_last_edited']})", flush=True)
    roll = rollups(wells)
    unlocated = sum(1 for w in wells if w.get("lat") is None)
    meta = {"version": "subsidence-wells-1", "built": _dt.date.today().isoformat(), "retrieved": _dt.date.today().isoformat(),
            "sources": sources, "wells": len(wells), "unlocated": unlocated, "districts": list(SERVICES),
            "rollups": len(roll),
            "why_this_route": "hgsubsidence.org and fbsubsidence.org answer HTTP 406 (Mod_Security) to an identified fetcher; the "
                              "districts' own ArcGIS Online services behind their Well Radius Report tools are public without login "
                              "and are read here instead — a crawler obstacle, not an absent dataset",
            "is_not": "a register of wells, their intended use and status, and the well's construction as filed — it carries no "
                      "permitted volume, no pumped volume and no allocation; the area totals in subsidence.json are the districts' "
                      "reported withdrawals and are not these wells' shares",
            "retention": "the District's well number, the permittee, the physical address and the case number are dropped at the row; "
                         "status codes are decoded by the service's own domain, never guessed",
            "access": "public ArcGIS Online feature services, read without login, rows checked against the service's own count"}
    return {"meta": meta, "rollups": roll, "wells": wells}


def main() -> int:
    d = build()
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(tmp, OUT)
    m = d["meta"]
    print(f"{m['wells']:,} wells, {m['unlocated']} unlocated, {m['rollups']} roll-ups; wrote {OUT} ({os.path.getsize(OUT) / 1048576:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
