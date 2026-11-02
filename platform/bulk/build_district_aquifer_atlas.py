#!/usr/bin/env python3
"""A district's own AQUIFER ATLAS — contour lines it draws of the water table,
the saturated thickness and the base of the aquifer — and its own field
STUDY of a deeper aquifer (flow tests and grab samples), from the District's
own public ArcGIS server → data/water/district_aquifer_atlas.json

    python3 platform/bulk/build_district_aquifer_atlas.py [--only hpwd]

High Plains UWCD No. 1 (16 counties, Ogallala / Edwards-Trinity / Dockum)
serves, from its own ArcGIS server gis.hpwd.org (the server its public map
map.hpwd.org draws from, read without login):

  HPWD/AtlasContours     three 2026 contour layers — "Water Table 2026"
                         (217 lines, levels 2,720–4,140), "Saturated
                         Thickness 2026" (621 lines, 0–200 in steps of 20)
                         and "Base Of The Aquifer 2026" (393 lines,
                         2,640–4,180). The service states no unit or datum;
                         the field is ZLEVEL. The saturated-thickness levels
                         are feet of saturated aquifer (the District's
                         observation wells carry the same quantity in feet);
                         the water-table and base levels sit in the range of
                         the Southern High Plains' land-surface altitudes
                         and are read as ELEVATIONS in feet above sea level,
                         an inference this store records as such.

  HPWD/DockumStudyV2     the District's Dockum aquifer study: 275 flow tests
                         (a pumping rate in GPM at a well) and 262 grab
                         samples (total dissolved solids at a well, the unit
                         implied mg/L). Each is one measurement at one well
                         on a day the layer does not carry.

WHAT THESE ARE NOT. A contour is the District's own interpolation between
its measured wells at one date, drawn for its atlas; the value "between the
100 and 120 ft contours" is where the District's line sits, not a
measurement under any parcel, and not a yield. A flow test is the rate a
pump was run at during the District's test, not the well's capacity, not a
permit and not a supply; a grab sample is one sample's TDS, not a
drinking-water finding. The per-year "Contours 2011–2026" service on the
same server (Bore/Contours, "HPWD Depletion Contours") refuses every query
and is listed as not read.

RETENTION. The contour layers carry a Name, Phone and Technician field
inherited from a precinct polygon template; those are dropped at the row
and never read into the store. The study layers' WellID, DistrictNumber
and PermitNumber are dropped. Counts are checked against each layer's own;
the write is atomic; a refresh of one district keeps the others.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
from collections import Counter
from statistics import median

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import keep as keep_place  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)
from build_district_well_registers import _county_of, _edit, _get, _num  # noqa: E402

OUT = os.path.join(ROOT, "data", "water", "district_aquifer_atlas.json")
HPWD = "https://gis.hpwd.org/arcgis/rest/services"
SOURCES = {
    "hpwd": {
        "district": "High Plains Underground Water Conservation District No. 1",
        "evidence": "the District's own ArcGIS server gis.hpwd.org, the server its public map (map.hpwd.org, linked from hpwd.org) draws from, read without login",
        "contours": {"water table": (f"{HPWD}/HPWD/AtlasContours/MapServer/0", "elevation, feet above sea level (inferred from the range; the service states no unit or datum)"),
                     "saturated thickness": (f"{HPWD}/HPWD/AtlasContours/MapServer/1", "feet of saturated aquifer (the quantity the District's observation wells carry in feet)"),
                     "base of aquifer": (f"{HPWD}/HPWD/AtlasContours/MapServer/2", "elevation, feet above sea level (inferred from the range; the service states no unit or datum)")},
        "contour_year": 2026,
        "flow_tests": f"{HPWD}/HPWD/DockumStudyV2/MapServer/5", "grab_samples": f"{HPWD}/HPWD/DockumStudyV2/MapServer/6",
        "study": "the District's Dockum aquifer study (DockumStudyV2)",
        "not_read": {"Bore/Contours (HPWD Depletion Contours, layers 'Contours 2011' to 'Contours 2026')": "every query the service accepts elsewhere fails here ('Failed to execute query'); not read"},
        "contour_drop": ["FID", "OBJECTID", "Name", "Phone", "Technician", "Technici_1", "ACRES", "FIPS", "Pop_2021", "Precinct", "Rotation", "Shape_Area", "Shape_Le_1", "Shape_Leng", "BLN_Flag", "STD_ID1", "Shape"],
        "study_drop": ["WellID", "DistrictNumber", "PermitNumber", "Shape"],
    },
}


def _all(layer: str, geometry: bool) -> tuple[list[dict], dict, int]:
    """Every feature of a small layer in one query (these layers refuse pagination), checked against the count."""
    info = _get(layer, {"f": "json"})
    expected = _get(f"{layer}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    d = _get(f"{layer}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "true" if geometry else "false", "outSR": 4326, "f": "json"})
    if "error" in d:
        raise SystemExit(f"{layer}: {d['error']}")
    feats = d.get("features") or []
    if len(feats) != expected or d.get("exceededTransferLimit"):
        raise SystemExit(f"{layer}: service counts {expected}, {len(feats)} rows read — refused")
    return feats, info, expected


def read(spec: dict) -> tuple[list[dict], list[dict], list[dict], dict]:
    contours, meta_c = [], {}
    for kind, (url, unit) in spec["contours"].items():
        feats, info, expected = _all(url, geometry=True)
        names = [f["name"] for f in info.get("fields") or []]
        levels, zero_dropped = Counter(), 0
        for f in feats:
            z = _num(f["attributes"].get("ZLEVEL"))
            paths = [[[round(x, 4), round(y, 4)] for x, y in p] for p in (f.get("geometry") or {}).get("paths") or [] if len(p) >= 2]
            if z is None or not paths:
                continue
            if z == 0 and kind != "saturated thickness":  # an elevation contour at 0 ft is the layer's placeholder, not a level on the High Plains
                zero_dropped += 1
                continue
            xs = [pt[0] for p in paths for pt in p]
            ys = [pt[1] for p in paths for pt in p]
            contours.append({"district": spec["district"], "kind": kind, "year": spec["contour_year"], "level": z,
                             "bbox": [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)], "paths": paths})
            levels[z] += 1
        meta_c[kind] = {"layer": url, "name": info.get("name"), "service_count": expected, "lines_carried": sum(1 for c in contours if c["kind"] == kind),
                        "levels": sorted(levels), "zero_level_lines_dropped": zero_dropped, "unit": unit, "data_last_edited": _edit(info),
                        "dropped_fields": [n for n in names if n in spec["contour_drop"]], "fields_not_mapped": sorted(n for n in names if n not in spec["contour_drop"] and n != "ZLEVEL")}
    tests, samples = [], []
    feats, info_t, exp_t = _all(spec["flow_tests"], geometry=False)
    for f in feats:
        a = f["attributes"]
        lat, lon, gpm = _num(a.get("Latitude")), _num(a.get("Longitude")), _num(a.get("GPM"))
        if lat is None or lon is None or gpm is None:
            continue
        tests.append({"district": spec["district"], "lat": keep_place(lat), "lon": keep_place(lon), "rate_gpm": gpm, "county": _county_of(lon, lat), "aquifer": "Dockum"})
    feats, info_s, exp_s = _all(spec["grab_samples"], geometry=False)
    for f in feats:
        a = f["attributes"]
        lat, lon, tds = _num(a.get("Latitude")), _num(a.get("Longitude")), _num(a.get("TDS"))
        if lat is None or lon is None or tds is None:
            continue
        samples.append({"district": spec["district"], "lat": keep_place(lat), "lon": keep_place(lon), "tds_mg_l": tds, "aquifer": a.get("Aquifer"), "county": a.get("County") or _county_of(lon, lat)})
    tests.sort(key=lambda r: (r.get("county") or "~", r["lat"], r["lon"]))
    samples.sort(key=lambda r: (r.get("county") or "~", r["lat"], r["lon"]))
    meta = {"contours": meta_c, "public_evidence": spec["evidence"], "publisher": "the District itself, from its own ArcGIS server",
            "study": {"what": spec["study"], "flow_tests": {"layer": spec["flow_tests"], "service_count": exp_t, "rows_carried": len(tests), "unit": "gallons per minute as the layer prints it; the date of the test is not on the layer",
                                                            "median_gpm": median(t["rate_gpm"] for t in tests) if tests else None, "dropped_fields": spec["study_drop"], "data_last_edited": _edit(info_t)},
                      "grab_samples": {"layer": spec["grab_samples"], "service_count": exp_s, "rows_carried": len(samples), "unit": "IMPLIED mg/L — the layer states no unit; the values sit in the range TWDB reports TDS in milligrams per litre",
                                       "median_tds_mg_l": median(s["tds_mg_l"] for s in samples) if samples else None, "over_1000": sum(1 for s in samples if s["tds_mg_l"] > 1000), "dropped_fields": spec["study_drop"], "data_last_edited": _edit(info_s)}},
            "not_read": spec["not_read"], "retrieved": _dt.date.today().isoformat()}
    return contours, tests, samples, meta


def _load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh) or {}


def build(only: str | None = None) -> dict:
    keep = {SOURCES[k]["district"] for k in SOURCES if only and k != only}
    prev = _load(OUT) if keep else {}
    contours = [c for c in prev.get("contours") or [] if c["district"] in keep]
    tests = [t for t in prev.get("flow_tests") or [] if t["district"] in keep]
    samples = [s for s in prev.get("grab_samples") or [] if s["district"] in keep]
    sources = {k: v for k, v in (prev.get("meta") or {}).get("sources", {}).items() if SOURCES.get(k, {}).get("district") in keep}
    for key, spec in SOURCES.items():
        if only and key != only:
            continue
        c, t, s, m = read(spec)
        contours.extend(c)
        tests.extend(t)
        samples.extend(s)
        sources[key] = m
        kinds = ", ".join(f"{k} {v['lines_carried']}" for k, v in m["contours"].items())
        print(f"{spec['district']}: {len(c):,} contour lines ({kinds}); {len(t)} flow tests, {len(s)} grab samples", flush=True)
    today = _dt.date.today().isoformat()
    return {"meta": {"version": "district-aquifer-atlas-1", "built": today, "retrieved": today, "districts": sorted({c["district"] for c in contours} | {t["district"] for t in tests}),
                     "contour_lines": len(contours), "flow_tests": len(tests), "grab_samples": len(samples), "sources": sources,
                     "is_not": "a contour is the District's own interpolation between its measured wells at one date, drawn for its atlas — where its line sits, not a measurement under any parcel and not a yield; "
                               "a flow test is the rate a pump ran at during the District's test, not a capacity, a permit or a supply; a grab sample is one sample's TDS, not a drinking-water finding",
                     "retention": "the contour layers' template fields (a name, a telephone, a technician) are dropped at the row and never read into the store; the study layers' well id, district number and permit number are dropped",
                     "access": "public layers on the District's own ArcGIS server, read without login; rows checked against each layer's own count; a refresh of one district keeps the others"},
            "contours": contours, "flow_tests": tests, "grab_samples": samples}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(SOURCES))
    a = ap.parse_args(argv)
    doc = build(a.only)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, OUT)
    m = doc["meta"]
    print(f"wrote {OUT}: {m['contour_lines']:,} contour lines, {m['flow_tests']} flow tests, {m['grab_samples']} grab samples")
    return 0


if __name__ == "__main__":
    sys.exit(main())
