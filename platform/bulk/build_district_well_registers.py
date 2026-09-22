#!/usr/bin/env python3
"""Three districts' well registers and monitoring inventories published as
public ArcGIS layers, found by the catalogue probe and the Middle Pecos
dashboard's own map service → data/water/district_well_registers.json

    python3 platform/bulk/build_district_well_registers.py [--only mpgcd|prairielands|kinney]

WHAT EACH ONE IS — the layer's own meaning, not a reading of it:

  Middle Pecos GCD   the District's well register, served by its own
                     dashboard vendor (gisservices.halff.com, MPGCD_Wells_PROD,
                     "All Wells", 3,893 rows). Every well the District has on
                     file with its use, exempt status, status, aquifer, county,
                     depth, casing, pump, static level and the dates the
                     application and drilling were recorded. The codes on the
                     "All Wells" layer are decoded by the District's own
                     companion layers ("Wells by Exempt Status" carries the
                     use and exempt words for every row; "Monitor Wells"
                     carries the status, aquifer, county and pump-type words
                     for 141 rows, from which every code that occurs on a
                     monitor well is named; a code that occurs on no monitor
                     well stays a code). The county code is the alphabetical
                     index of the Texas county (186 Pecos, 195 Reeves, 53
                     Crockett), checked against the county list here.
  Prairielands GCD   105 well points published by the account CAI_Austin — a
                     consultant, not the District — carrying the District's
                     register fields (PGCD ids, use, status, exempt, aquifer,
                     depth, static level, the test as printed). The item does
                     not say how the 105 were chosen (a Distance field of 0,
                     50 or 55 suggests a buffer export). A CONSULTANT-PUBLISHED
                     SUBSET, labelled as such; not the District's register and
                     not a count of the District's wells.
  Kinney County GCD  111 points in a view titled DRAFT, published by the
                     account u06364ARC — not the District's own account — as
                     "StaticWellsRainGauges": the monitoring network, each
                     point typed Automated, Direct Read, Instrumented Only,
                     Historical, Reported by Others or Rain Gauge. A rain gauge
                     is not a well; a monitoring point is not a permit and
                     carries no reading here. An INVENTORY OF WHERE THE
                     DISTRICT (or its consultant) MONITORS.

WHAT IS KEPT AND WHAT IS NOT. Location, use, exempt status, status, aquifer,
county, depth, casing, pump depth and size, capacities, static level, dates
as years, TWDB state well numbers (public keys) and SDR report numbers. The
District's own well ids, well names, owner, land-owner, operator, driller,
installer and plugger identities, addresses, parcel ids, property areas,
comment and construction-note fields are dropped at the row. Middle Pecos
flags 547 rows Confidential: those rows are COUNTED and not carried. Units
are not stated by any of the three services; the field names imply feet for
depths and levels, inches for casing and gallons per minute for capacities,
and the store says so rather than asserting it.

WHAT IT IS NOT. A register says which wells and what for. It carries no
permitted volume and no pumping. A static level on a register row is a
figure filed at completion (or copied from a report), not a measurement
dated here. A count of registered wells is not an allocation, a capacity or
a yield, and nothing here is water under any parcel.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from statistics import median

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
OUT = os.path.join(ROOT, "data", "water", "district_well_registers.json")
UA = "acre-ai water research (urllib; district well registers)"

MP = "https://gisservices.halff.com/ags/rest/services/MiddlePecosGCD/MPGCD_Wells_PROD/MapServer"
PR = "https://services.arcgis.com/vrxQ2YTzI1s1ARvj/arcgis/rest/services/Prairielands_GCD/FeatureServer/0"
KC = "https://services3.arcgis.com/Cnw4LfslQ07yRXuZ/arcgis/rest/services/DRAFT_Kinney_County_Groundwater_Conservation_District_Monitoring_Wells_view/FeatureServer/0"

SOURCES = {
    "mpgcd": {"district": "Middle Pecos Groundwater Conservation District", "publisher": "the District's dashboard vendor (Halff) on the District's behalf: mpgcd.halff.com's Map/Public page loads this service",
              "layer": f"{MP}/0", "companions": {"words": f"{MP}/2", "monitor": f"{MP}/4"}, "item": None, "meaning": "the District's well register (\"All Wells\")"},
    "prairielands": {"district": "Prairielands Groundwater Conservation District", "publisher": "ArcGIS Online account CAI_Austin (a consultant; not the District's account)",
                     "layer": PR, "item": "fdd20d2bd46e4935974b850829578aed", "meaning": "a consultant-published SUBSET of the District's register: 105 points whose selection the item does not state"},
    "kinney": {"district": "Kinney County Groundwater Conservation District", "publisher": "ArcGIS Online account u06364ARC (a view titled DRAFT; not the District's account)",
               "layer": KC, "item": "3df99b639d0145fb976db1a1f1cfb81f", "meaning": "the monitoring network (static-level wells and rain gauges): an inventory of where readings are taken, not the readings"},
}

MP_DROP = ["DistrictId", "LegacyId", "WellName", "Address", "ParcelId", "PropertyAreaAc", "DistanceNearestPropLine", "OwnerId", "LandOwnerId", "OperatorId",
           "DrillerId", "PumpInstallerId", "PluggerId", "Comment", "ConstructionNotes", "MeterId", "ApplicationTypeId", "ElevationSourceId", "CoordinateSourceId", "Id", "Position"]
PR_DROP = ["FID", "Id", "District", "WellName", "Driller", "DrillerI", "Address", "ParcelId", "Owner", "OwnerId", "Operator", "Operator_1", "LegacyId", "LandOwne", "LandOwne_1",
           "Plugger", "PluggerI", "Property", "Distance", "XCoord", "YCoord"]
KC_DROP = ["OBJECTID", "EcoKai_ID", "Monitoring_ID", "Local_Well_Name", "Owner_Manager"]


def _get(url: str, params: dict | None = None, tries: int = 5) -> dict:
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


def _rows(layer: str, geometry: bool = True) -> tuple[list[dict], dict, int]:
    """Every feature of a layer, paged, checked against the service's own count."""
    info = _get(layer, {"f": "json"})
    expected = _get(f"{layer}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    page = min(int(info.get("maxRecordCount") or 1000), 2000)
    off, feats = 0, []
    while True:
        d = _get(f"{layer}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "true" if geometry else "false", "outSR": 4326,
                                    "resultOffset": off, "resultRecordCount": page, "f": "json"})
        if "error" in d:
            raise SystemExit(f"{layer}: {d['error']}")
        got = d.get("features") or []
        feats.extend(got)
        if len(got) < page and not d.get("exceededTransferLimit"):
            break
        off += len(got)
        time.sleep(0.4)
    if len(feats) != expected:
        raise SystemExit(f"{layer}: service counts {expected}, {len(feats)} rows read — refused")
    return feats, info, expected


def _num(v):
    if v in (None, "", " ", "-"):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pos(v):
    """A depth, level, size or capacity: a printed 0 is the register's blank."""
    n = _num(v)
    return n if n is not None and n > 0 else None


def _year(v):
    if v in (None, "", 0):
        return None
    if isinstance(v, (int, float)) and v > 10_000:
        y = _dt.datetime.fromtimestamp(v / 1000, _dt.timezone.utc).year
        return y if 1800 <= y <= 2100 else None
    return None


def _swn(v) -> tuple[str | None, str | None]:
    """TWDB's state well number is seven digits; anything else is kept as a note, not a key."""
    s = str(v or "").strip()
    if not s or s == "0" or s == "-":
        return None, None
    s = s.lstrip("0") if len(s) > 7 else s
    if re.fullmatch(r"\d{7}", s):
        return s, None
    if re.fullmatch(r"\d{6}", s):
        return "0" + s, None
    return None, f"the layer prints '{s}', which is not a seven-digit state well number"


def _edit(info: dict):
    e = (info.get("editingInfo") or {}).get("dataLastEditDate")
    return _dt.datetime.fromtimestamp(e / 1000, _dt.timezone.utc).date().isoformat() if e else None


def _county_index() -> dict[int, str]:
    import county_shapes  # noqa: E402  (platform/bulk)
    names = sorted(county_shapes.shapes().keys())
    if len(names) != 254 or names[185] != "Pecos" or names[194] != "Reeves":
        raise SystemExit("the county list is not the 254-name alphabetical list the Middle Pecos county code indexes")
    return {i + 1: n for i, n in enumerate(names)}


# ---------------------------------------------------------------- Middle Pecos
def mpgcd(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["layer"])
    words, _, _ = _rows(spec["companions"]["words"], geometry=False)   # Id, Exempt, WellType, WellUse as words
    mon, _, _ = _rows(spec["companions"]["monitor"], geometry=False)   # 141 monitor wells, every field as words
    by_id = {f["attributes"]["Id"]: f["attributes"] for f in feats}
    use_words = {f["attributes"]["Id"]: f["attributes"] for f in words}
    # Code → word maps, learned from the monitor-well layer's words beside the all-wells layer's codes for the same Id.
    learned: dict[str, dict] = {k: {} for k in ("WellStatus", "Aquifer", "County", "PumpType")}
    conflicts = []
    for f in mon:
        a, c = f["attributes"], by_id.get(f["attributes"]["Id"])
        if not c:
            continue
        for k in learned:
            code, word = c.get(k + "Id"), a.get(k)
            if code is None or word is None:
                continue
            if learned[k].get(code, word) != word:
                conflicts.append((k, code, learned[k][code], word))
            learned[k][code] = word
    if conflicts:
        raise SystemExit(f"a code names two words on the monitor-well layer: {conflicts[:3]}")
    counties = _county_index()
    for code, word in learned["County"].items():
        if counties.get(code) != word:
            raise SystemExit(f"county code {code} is {word} on the monitor layer and {counties.get(code)} by alphabetical index")
    use_map, exempt_map = {}, {}
    for i, a in by_id.items():
        w = use_words.get(i) or {}
        if a.get("WellUseId") is not None and w.get("WellUse") is not None:
            use_map.setdefault(a["WellUseId"], w["WellUse"])
        if a.get("Exempt") is not None and w.get("Exempt") is not None:
            exempt_map.setdefault(a["Exempt"], w["Exempt"])
    rows, confidential, undecoded = [], 0, Counter()
    swn_notes = Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        if a.get("Confidential") == 1:
            confidential += 1
            continue
        swn, note = _swn(a.get("TwdbSwn"))
        if note:
            swn_notes[note] += 1

        def _code(k: str, m: dict):
            code = a.get(k + "Id") if k != "Exempt" else a.get("Exempt")
            if code is None:
                return None
            if code in m:
                return m[code]
            undecoded[f"{k} code {code}"] += 1
            return f"code {code} (undecoded by any public layer)"

        r = {"district": spec["district"], "kind": "registered well",
             "state_well_number": swn, "state_grid_cell": a.get("StateGridCell") or None,
             "lat": round(g["y"], 6) if g.get("y") is not None else _num(a.get("Latitude")),
             "lon": round(g["x"], 6) if g.get("x") is not None else _num(a.get("Longitude")),
             "county": counties.get(a["CountyId"]) if a.get("CountyId") is not None else None,
             "aquifer": _code("Aquifer", learned["Aquifer"]), "use": _code("WellUse", use_map), "exempt": _code("Exempt", exempt_map),
             "status": _code("WellStatus", learned["WellStatus"]), "well_type": (use_words.get(a["Id"]) or {}).get("WellType"),
             "monitoring": {1: True, 2: False}.get(a.get("Monitoring")),
             "elevation_ft": _num(a.get("Elevation")), "depth_ft": _pos(a.get("Depth")), "casing_size_in": _pos(a.get("CasingSize")),
             "pump_depth_ft": _pos(a.get("PumpDepth")), "pump_size": _pos(a.get("PumpSize")), "pump_type": _code("PumpType", learned["PumpType"]),
             "max_capacity_gpm": _pos(a.get("MaxCapacity")), "pump_capacity_gpm": _pos(a.get("PumpCapacity")), "static_level_ft": _pos(a.get("StaticLevel")),
             "casing_height_ft": _pos(a.get("CasingHeight")), "sdr_report_number": int(a["StateWellReport"]) if a.get("StateWellReport") else None,
             "plugging_report_number": int(a["PluggingReport"]) if a.get("PluggingReport") else None,
             "application_year": _year(a.get("ApplicationDate")), "drilling_start_year": _year(a.get("DrillingStartDate")),
             "completion_year": _year(a.get("CompletionDate")), "plugging_year": _year(a.get("PluggingDate"))}
        rows.append(r)
    meta = {"layer": spec["layer"], "companion_layers": spec["companions"], "publisher": spec["publisher"], "meaning": spec["meaning"],
            "service_count": expected, "rows_read": len(feats), "wells_carried": len(rows),
            "confidential_rows_counted_not_carried": confidential,
            "codes_decoded_from": "the District's own companion layers: use and exempt words for every row from 'Wells by Exempt Status'; status, aquifer, county and pump-type words from the 141 rows of 'Monitor Wells', for every code that occurs on a monitor well; the county code checked against the alphabetical Texas county index",
            "code_words": {"use": {str(k): v for k, v in sorted(use_map.items())}, "exempt": {str(k): v for k, v in sorted(exempt_map.items())},
                           "status": {str(k): v for k, v in sorted(learned["WellStatus"].items())}, "aquifer": {str(k): v for k, v in sorted(learned["Aquifer"].items())},
                           "pump_type": {str(k): v for k, v in sorted(learned["PumpType"].items())}},
            "codes_left_undecoded": dict(undecoded.most_common()), "state_well_number_notes": dict(swn_notes),
            "data_last_edited": _edit(info), "document_title": ((_get(MP, {"f": "json"}).get("documentInfo") or {}).get("Title")),
            "dropped_fields": MP_DROP,
            "units": "not stated by the service; the field names imply feet (Depth, StaticLevel, PumpDepth, Elevation, CasingHeight), inches (CasingSize) and gallons per minute (MaxCapacity, PumpCapacity); PumpSize's unit is not implied and is kept as printed",
            "carries_no_volume": "no permitted-volume and no pumped-volume field; ProductionRate and ProductionRateEquipped are blank on every row"}
    return rows, meta


# ---------------------------------------------------------------- Prairielands (consultant subset)
def prairielands(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["layer"])
    rows, swn_notes = [], Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        swn, note = _swn(a.get("TwdbSwn"))
        if note:
            swn_notes[note] += 1
        test = (a.get("Construc") or "").strip()
        rows.append({"district": spec["district"], "kind": "registered well (consultant-published subset)",
                     "state_well_number": swn, "state_grid_cell": a.get("StateGri") or None,
                     "lat": round(g["y"], 6) if g.get("y") is not None else _num(a.get("Latitude")),
                     "lon": round(g["x"], 6) if g.get("x") is not None else _num(a.get("Longitud")),
                     "county": a.get("County") or None, "aquifer": (a.get("Aquifer") or None) if a.get("Aquifer") not in ("0", "Unknown") else None,
                     "use": a.get("WellUse") or None, "exempt": a.get("Exempt") or None, "status": a.get("WellStat") or None, "approval": a.get("Approval") or None,
                     "elevation_ft": _num(a.get("Elevatio")), "depth_ft": _pos(a.get("Depth")), "casing_size_in": _pos(a.get("CasingSi")),
                     "pump_depth_ft": _pos(a.get("PumpDept")), "pump_size": _pos(a.get("PumpSize")), "pump_type": (a.get("PumpType") or None) if a.get("PumpType") != "0" else None,
                     "max_capacity_gpm": _pos(a.get("MaxCapac")), "top_of_screen_ft": _pos(a.get("TopDepth")), "static_level_ft": _pos(a.get("StaticLe")),
                     "test_as_printed": test if test and test not in ("0", "No Test Data Specified") else None,
                     "sdr_report_number": int(a["StateWel"]) if _pos(a.get("StateWel")) else None,
                     "application_year": _year(a.get("Applicat")), "drilling_start_year": _year(a.get("Drilling")), "completion_year": _year(a.get("Completi")),
                     "plugging_year": _year(a.get("Plugging"))})
    meta = {"layer": spec["layer"], "item": spec["item"], "publisher": spec["publisher"], "meaning": spec["meaning"],
            "service_count": expected, "rows_read": len(feats), "wells_carried": len(rows),
            "selection": "not stated by the item; every row's Distance field is 0, 50 or 55, which reads as a buffer export around chosen points. The 105 are NOT the District's register and NOT a count of its wells",
            "spatial_reference_as_served": "NAD 1983 StatePlane Texas North Central (EPSG 2276, US feet), re-projected to WGS84 by the service on request",
            "data_last_edited": _edit(info), "dropped_fields": PR_DROP, "state_well_number_notes": dict(swn_notes),
            "units": "not stated by the service; the field names imply feet, inches and gallons per minute as for Middle Pecos; the test is kept as printed",
            "carries_no_volume": "no permitted-volume and no pumped-volume field"}
    return rows, meta


# ---------------------------------------------------------------- Kinney (monitoring network inventory)
def kinney(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["layer"])
    rows, swn_notes = [], Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        swn, note = _swn(a.get("Well_No"))
        if note:
            swn_notes[note] += 1
        kind = (a.get("Attribute") or "").strip() or None
        aq = (a.get("Aquifer__Edwards_") or "").strip()
        rows.append({"district": spec["district"], "kind": "rain gauge" if kind == "Rain Gauge" else "monitoring point",
                     "monitoring_type": kind, "state_well_number": swn,
                     "lat": round(g["y"], 6) if g.get("y") is not None else _num(a.get("Lat__DD_")),
                     "lon": round(g["x"], 6) if g.get("x") is not None else _num(a.get("Long__DD_")),
                     "county": "Kinney", "aquifer": aq if aq and aq != "TBD" else None, "aquifer_as_printed": a.get("Aquifer__Edwards_"),
                     "permitted": {1: True, 0: False}.get(a.get("Permitted")),
                     "casing_size_in": _pos(a.get("NominalCasingDia_in")), "depth_ft": _pos(a.get("Well_Depth_ft")),
                     "deployed_year": _year(a.get("Date_Deployed"))})
    meta = {"layer": spec["layer"], "item": spec["item"], "publisher": spec["publisher"], "meaning": spec["meaning"],
            "service_count": expected, "rows_read": len(feats), "points_carried": len(rows),
            "by_monitoring_type": dict(Counter(r["monitoring_type"] for r in rows).most_common()),
            "rain_gauges": sum(1 for r in rows if r["kind"] == "rain gauge"),
            "carries_no_reading": "the layer places the network; it carries no water level, no rainfall total and no volume",
            "data_last_edited": _edit(info), "dropped_fields": KC_DROP, "state_well_number_notes": dict(swn_notes),
            "units": "the field names state feet (Well_Depth_ft) and inches (NominalCasingDia_in)"}
    return rows, meta


READERS = {"mpgcd": mpgcd, "prairielands": prairielands, "kinney": kinney}


def rollups(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, dict] = {}
    for r in rows:
        if r["kind"] == "rain gauge":
            continue
        for scope, key in (("county", r.get("county")), ("aquifer", r.get("aquifer"))):
            if not key:
                continue
            g = groups.setdefault((r["district"], scope, key), {"district": r["district"], "scope": scope, "name": key, "wells": 0,
                                                                "by_use": Counter(), "by_status": Counter(), "by_exempt": Counter(),
                                                                "depths": [], "static_levels": []})
            g["wells"] += 1
            g["by_use"][r.get("use") or r.get("monitoring_type") or "(not stated)"] += 1
            g["by_status"][r.get("status") or "(not stated)"] += 1
            g["by_exempt"][r.get("exempt") or "(not stated)"] += 1
            if r.get("depth_ft"):
                g["depths"].append(r["depth_ft"])
            if r.get("static_level_ft"):
                g["static_levels"].append(r["static_level_ft"])
    out = []
    for g in groups.values():
        out.append({"district": g["district"], "scope": g["scope"], "name": g["name"], "wells": g["wells"],
                    "by_use": dict(g["by_use"].most_common()), "by_status": dict(g["by_status"].most_common()), "by_exempt": dict(g["by_exempt"].most_common()),
                    "wells_with_depth": len(g["depths"]), "median_depth_ft": round(median(g["depths"]), 1) if g["depths"] else None,
                    "wells_with_static_level": len(g["static_levels"]), "median_static_level_ft": round(median(g["static_levels"]), 1) if g["static_levels"] else None})
    out.sort(key=lambda g: (g["district"], g["scope"], g["name"]))
    return out


def build(only: str | None = None) -> dict:
    held_rows, held_sources = [], {}
    if only and os.path.exists(OUT):
        # A refresh of one district keeps the others' rows and source records as they are.
        with open(OUT, encoding="utf-8") as fh:
            prev = json.load(fh)
        held_rows = [r for r in prev.get("wells") or [] if r["district"] != SOURCES[only]["district"]]
        held_sources = {k: v for k, v in (prev.get("meta") or {}).get("sources", {}).items() if k != only}
    rows, sources = list(held_rows), dict(held_sources)
    for key, spec in SOURCES.items():
        if only and key != only:
            continue
        got, m = READERS[key](spec)
        rows.extend(got)
        m["district"] = spec["district"]
        m["retrieved"] = _dt.date.today().isoformat()
        sources[key] = m
        print(f"{spec['district']}: {len(got):,} rows carried of {m['service_count']:,} served (edited {m.get('data_last_edited')})", flush=True)
    rows.sort(key=lambda r: (r["district"], r.get("county") or "", r.get("state_well_number") or "", r.get("lat") or 0, r.get("lon") or 0))
    roll = rollups(rows)
    doc = {"meta": {"version": "district-well-registers-1", "built": _dt.date.today().isoformat(), "retrieved": _dt.date.today().isoformat(),
                    "districts": sorted({r["district"] for r in rows}), "wells": sum(1 for r in rows if r["kind"] != "rain gauge"),
                    "rain_gauges": sum(1 for r in rows if r["kind"] == "rain gauge"), "rows": len(rows), "rollups": len(roll),
                    "kinds": dict(Counter(r["kind"] for r in rows).most_common()),
                    "sources": sources,
                    "is_not": "a register says WHICH wells and WHAT FOR: it carries no permitted volume and no pumping; a static level on a register row is a figure filed at completion or copied from a report, not a measurement dated here; a count of registered wells is not an allocation, a capacity or a yield; a consultant-published subset is not the District's register; a monitoring point is not a permit and carries no reading; nothing here is water under any parcel",
                    "retention": "the District's own well ids, well names, owner, land-owner, operator, driller, installer and plugger identities, addresses, parcel ids, property areas, comment and construction-note fields are dropped at the row; Middle Pecos rows the District flags Confidential are counted and not carried; TWDB state well numbers and SDR report numbers are public keys and are kept",
                    "access": "public ArcGIS services read without login; every layer's rows checked against its own count and a short read refused; a refresh of one district keeps the others"},
           "wells": rows, "rollups": roll}
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(SOURCES))
    a = ap.parse_args(argv)
    doc = build(a.only)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, OUT)
    m = doc["meta"]
    print(f"wrote {OUT}: {m['wells']:,} wells and {m['rain_gauges']} rain gauges across {len(m['districts'])} districts, {m['rollups']} roll-ups")
    return 0


if __name__ == "__main__":
    sys.exit(main())
