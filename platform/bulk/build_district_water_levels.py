#!/usr/bin/env python3
"""The water-level networks two districts publish through their own public
services — annual depth to water at every observation well, year by year
→ data/water/district_water_levels.json.

    python3 platform/bulk/build_district_water_levels.py            # pulls both networks
    python3 platform/bulk/build_district_water_levels.py --only hpwd

WHAT THIS IS. The locator filed six districts as DATABASE_APP_ONLY. Probing
the six (2026-09-22) found two that serve their own data through public
ArcGIS routes with no login, export button or fee:

  HIGH PLAINS UWCD No. 1 (16 counties, Ogallala / Edwards-Trinity / Dockum):
    gis.hpwd.org/arcgis/rest/services/HalffService/LiveOBSWellsV4_HAIHPWD —
    1,309 observation wells, each row carrying the District's last eleven
    annual measurements as wide columns (EY10…EY0 = the measurement year,
    tDTW = depth to water in feet, tSAT = saturated thickness in feet, the
    method, the well's water use and the field remark). The District measures
    in winter; the newest column is the current year's reading.
    …/LiveAllWellsV2_HAIHPWD — the District's whole well inventory (90,901
    points with permit status, aquifer, county). Only COUNTS by county,
    aquifer and status are kept from it.

  SOUTH PLAINS UWCD (Cochran, Hockley, Lubbock (part), Lynn (part)): its
    ArcGIS instant app is drawn over a CSV item the District published —
    139 wells, depth to water 2014–2025, with coordinates.

WHAT IS KEPT PER WELL. The state well number (TWDB's public identifier, the
key the rest of the estate uses), county, aquifer, coordinates, altitude,
base depth, measuring point, and the year series. WHAT IS NOT: the
District's internal well id, its permit number, owner or comment fields —
dropped at the row, listed in the store as dropped.

WHAT A READING IS. A measured depth from the measuring point to water on the
day the District measured it (method stated: electric line, steel tape…);
saturated thickness is the District's own arithmetic from its base-of-aquifer
depth. Neither is a yield, a pumping figure or a permit; a decline is a
change in the water table at that well, not at any parcel. Records are
pulled page by page with the service's own count checked against what
arrived, and a short pull is refused.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "district_water_levels.json")
UA = "acre-ai water research (urllib; district observation-well networks)"
HPWD = "https://gis.hpwd.org/arcgis/rest/services/HalffService"
HPWD_OBS = f"{HPWD}/LiveOBSWellsV4_HAIHPWD/MapServer/1"
HPWD_ALL = f"{HPWD}/LiveAllWellsV2_HAIHPWD/MapServer/0"
HPWD_HIST_WELLS = f"{HPWD}/WebMapWaterLevels/MapServer/0"      # 1,366 water-level wells the District's public map draws
HPWD_HIST_TABLE = f"{HPWD}/WebMapWaterLevels/MapServer/3"      # their measurements, one row per well-year, 1976 to date
SPUWCD_ITEM = "https://www.arcgis.com/sharing/rest/content/items/aeb461c276074fcba7d3af87dbeffd7c"
DROP = ("WellID", "PermitNumber", "DistrictNumber", "ESRI_OID", "GPSUnit", "ObservationStatusID", "AquiferID")
COMMENT = re.compile(r"^comments", re.I)


def _get(url: str, params: dict | None = None, tries: int = 4) -> bytes:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def _count(layer: str, where: str = "1=1") -> int:
    """The service's own count; an error answer (the server drops a query now
    and then) is retried with a pause rather than read as a number."""
    last = None
    for i in range(6):
        d = json.loads(_get(f"{layer}/query", {"where": where, "returnCountOnly": "true", "f": "json"}))
        if "count" in d:
            return d["count"]
        last = d
        time.sleep(1.5 * (i + 1))
    raise SystemExit(f"{layer} count for {where!r}: {last}")


def _pages(layer: str, out_fields: str, where: str = "1=1", page: int = 1000, pause: float = 0.5):
    """Every feature: by resultOffset where the service pages, otherwise by
    object-id ranges (the well inventory refuses resultOffset). The caller
    checks the total against the service's own count."""
    info = json.loads(_get(layer, {"f": "json"}))
    oid = info.get("objectIdField") or next((f["name"] for f in info.get("fields", []) if f["type"] == "esriFieldTypeOID"), "OBJECTID")
    paged = (info.get("advancedQueryCapabilities") or {}).get("supportsPagination", False)
    if paged:
        off, ok = 0, True
        while True:
            d = json.loads(_get(f"{layer}/query", {"where": where, "outFields": out_fields, "returnGeometry": "false",
                                                   "resultOffset": off, "resultRecordCount": page, "f": "json"}))
            if "error" in d:
                # The well inventory advertises pagination and answers 400 to
                # it; the id-range route below is what it actually serves.
                if off == 0:
                    ok = False
                    break
                raise SystemExit(f"{layer}: {d['error']}")
            feats = d.get("features") or []
            for f in feats:
                yield f["attributes"]
            if not d.get("exceededTransferLimit") and len(feats) < page:
                return
            off += len(feats)
            time.sleep(pause)
        if ok:
            return
    ids = json.loads(_get(f"{layer}/query", {"where": where, "returnIdsOnly": "true", "f": "json"})).get("objectIds") or []
    ids.sort()
    for i in range(0, len(ids), page):
        chunk = ids[i:i + page]
        d = json.loads(_get(f"{layer}/query", {"where": f"{oid} >= {chunk[0]} AND {oid} <= {chunk[-1]}", "outFields": out_fields,
                                               "returnGeometry": "false", "f": "json"}))
        if "error" in d:
            raise SystemExit(f"{layer}: {d['error']}")
        for f in d.get("features") or []:
            yield f["attributes"]
        time.sleep(pause)


def _num(v):
    try:
        return float(str(v).replace(",", "")) if v not in (None, "", "N/A") else None
    except ValueError:
        return None


def hpwd_obs() -> tuple[list[dict], dict]:
    expected = _count(HPWD_OBS)
    rows = list(_pages(HPWD_OBS, "*"))
    if len(rows) != expected:
        raise SystemExit(f"HPWD observation wells: service counts {expected}, pull returned {len(rows)} — refused")
    wells, dropped_fields = [], set()
    years_seen: set[int] = set()
    for a in rows:
        series = []
        for k, v in a.items():
            m = re.fullmatch(r"EY(\d+)", k)
            if not m or v in (None, ""):
                continue
            i = m.group(1)
            year = int(str(v))
            dtw = _num(a.get(f"tDTW{i}") if a.get(f"tDTW{i}") not in (None, "") else a.get(f"tDWT{i}"))
            sat = _num(a.get(f"tSAT{i}"))
            series.append({"year": year, "depth_to_water_ft": dtw, "saturated_thickness_ft": sat,
                           "method": a.get(f"methodYear{i}") or None, "water_use": a.get(f"wateruseYear{i}") or None,
                           "remark": a.get(f"remarkYear{i}") or None})
            years_seen.add(year)
        series.sort(key=lambda s: s["year"])
        for k in a:
            if k in DROP or COMMENT.match(k):
                dropped_fields.add(k)
        wells.append({"district": "High Plains Underground Water Conservation District No. 1",
                      "state_well_number": a.get("tStateWellNumber") or a.get("StateWellNumber"),
                      "county": a.get("County"), "aquifer": a.get("Aquifer"), "lat": a.get("Latitude"), "lon": a.get("Longitude"),
                      "altitude_ft": a.get("Altitude"), "base_of_aquifer_depth_ft": _num(a.get("BaseDepth") if a.get("BaseDepth") is not None else a.get("tBase")),
                      "measuring_point_ft": a.get("MeasuringPoint"), "series": series})
    meta = {"service": HPWD_OBS, "wells": len(wells), "service_count": expected, "years": sorted(years_seen),
            "dropped_fields": sorted(dropped_fields) + ["commentsYear*"],
            "measurement": "depth to water below the measuring point, feet; saturated thickness = base-of-aquifer depth − depth to water, the District's arithmetic",
            "method_field": "as the District recorded it per reading (electric line, steel tape, …)"}
    return wells, meta


def _swn_dashed(v) -> str | None:
    s = str(v or "").strip()
    if len(s) == 6:
        s = "0" + s
    return f"{s[:2]}-{s[2:4]}-{s[4:]}" if len(s) == 7 and s.isdigit() else (s or None)


def hpwd_history() -> tuple[dict[str, dict], dict]:
    """The District's water-level HISTORY behind its public map: WebMapWaterLevels' well layer joined to its
    measurement table by the service's WellID (dropped once joined). One reading a year per well, 1976 to date,
    depth to water in feet; the method and status are codes the service publishes no table for, kept as codes."""
    exp_w, exp_m = _count(HPWD_HIST_WELLS), _count(HPWD_HIST_TABLE)
    wells = list(_pages(HPWD_HIST_WELLS, "*"))
    meas = list(_pages(HPWD_HIST_TABLE, "*"))
    if len(wells) != exp_w or len(meas) != exp_m:
        raise SystemExit(f"HPWD water-level history: service counts {exp_w} wells / {exp_m} measurements, pull returned {len(wells)} / {len(meas)} — refused")
    by_well: dict = {}
    codes = {"method": set(), "status": set()}
    on_layer = {a.get("WellID") for a in wells}
    not_positive, not_on_layer, same_year_again = 0, 0, 0
    for m in meas:
        y, d = m.get("EvaluationYear"), _num(m.get("DepthToWater"))
        if not y or d is None or d <= 0:
            not_positive += 1
            continue
        if m.get("WellID") not in on_layer:
            not_on_layer += 1
            continue
        if int(y) in by_well.get(m["WellID"], {}):  # a second row for the same well and year: the first is kept, the second counted
            same_year_again += 1
            continue
        by_well.setdefault(m["WellID"], {})[int(y)] = {"depth_to_water_ft": d, "method": f"code {m.get('MeasurementMethodID')} (the service publishes no code table)",
                                                       "status_code": m.get("ObservationStatusID")}
        codes["method"].add(m.get("MeasurementMethodID"))
        codes["status"].add(m.get("ObservationStatusID"))
    out: dict[str, dict] = {}
    unjoined = 0
    for a in wells:
        series = by_well.get(a.get("WellID"))
        if not series:
            unjoined += 1
            continue
        swn = _swn_dashed(a.get("StateWellNumber"))
        base = _num(a.get("BaseDepth"))
        rows = [{"year": y, "depth_to_water_ft": v["depth_to_water_ft"],
                 "saturated_thickness_ft": round(base - v["depth_to_water_ft"], 2) if base and base > v["depth_to_water_ft"] else None,
                 "method": v["method"], "source": "annual history table"} for y, v in sorted(series.items())]
        out[swn or f"well-{a.get('WellID')}"] = {"state_well_number": swn, "county": a.get("County"), "aquifer": a.get("Aquifer"), "lat": a.get("Latitude"),
                                                  "lon": a.get("Longitude"), "base_of_aquifer_depth_ft": base, "series": rows}
    years = sorted({r["year"] for w in out.values() for r in w["series"]})
    meta = {"service": f"{HPWD_HIST_WELLS}; {HPWD_HIST_TABLE}", "wells": len(out), "wells_without_a_measurement": unjoined, "service_count_wells": exp_w,
            "service_count_measurements": exp_m, "measurements_carried": sum(len(w["series"]) for w in out.values()),
            "measurements_dropped": {"no year or a non-positive depth": not_positive, "for a well the public well layer does not draw": not_on_layer,
                                     "a second row for the same well and year (the first kept)": same_year_again}, "years": [years[0], years[-1]] if years else None,
            "public_evidence": "the District's own public map (map.hpwd.org, linked from hpwd.org) loads this service from the District's own ArcGIS server, read without login",
            "joined_on": "the service's WellID, dropped once joined; wells keyed by state well number thereafter",
            "codes_left_as_codes": {"MeasurementMethodID": sorted(str(c) for c in codes["method"]), "ObservationStatusID": sorted(str(c) for c in codes["status"])},
            "dropped_fields": ["WellID", "ObservationStatusID (on the well layer)", "WaterLevelMeasurementID"],
            "measurement": "depth to water, feet, one reading a year; saturated thickness computed HERE as the well layer's base-of-aquifer depth minus the depth to water where the base is filed, "
                           "which is the District's own arithmetic on its observation layer, applied to the history",
            "merged": "a history year a well's observation row already carries is not added twice; history-only years are marked source = 'annual history table'"}
    return out, meta


def _merge_history(obs: list[dict], hist: dict[str, dict]) -> tuple[list[dict], dict]:
    """History years folded into the observation rows by state well number; history-only wells become rows of their own."""
    by_swn = {w["state_well_number"]: w for w in obs if w.get("state_well_number")}
    added, new_wells, new_rows = 0, 0, 0
    for key, h in hist.items():
        w = by_swn.get(h["state_well_number"]) if h["state_well_number"] else None
        if w is None:
            obs.append({"district": "High Plains Underground Water Conservation District No. 1", "state_well_number": h["state_well_number"], "county": h["county"],
                        "aquifer": h["aquifer"], "lat": h["lat"], "lon": h["lon"], "altitude_ft": None, "base_of_aquifer_depth_ft": h["base_of_aquifer_depth_ft"],
                        "measuring_point_ft": None, "series": h["series"], "series_kind": "annual history table"})
            new_wells += 1
            new_rows += len(h["series"])
            continue
        have = {s["year"] for s in w["series"]}
        for r in h["series"]:
            if r["year"] not in have:
                w["series"].append(r)
                added += 1
        w["series"].sort(key=lambda s: s["year"])
    return obs, {"history_years_added_to_observation_rows": added, "history_only_wells_added": new_wells, "history_only_readings_added": new_rows}


def _distinct(layer: str, field: str) -> list[str]:
    d = json.loads(_get(f"{layer}/query", {"where": "1=1", "outFields": field, "returnDistinctValues": "true",
                                           "returnGeometry": "false", "f": "json"}))
    return sorted({(f["attributes"].get(field) or "unstated") for f in d.get("features") or []})


def hpwd_inventory() -> dict:
    """Counts only, asked of the service as counts: the layer answers a count
    query instantly and a row pull with a server error, so the inventory is
    read as county × aquifer and county × permit-status counts, each checked
    against the county's own total."""
    expected = _count(HPWD_ALL)
    counties = _distinct(HPWD_ALL, "County")
    aquifers = _distinct(HPWD_ALL, "Aquifer")
    statuses = _distinct(HPWD_ALL, "PermitStatus")
    by: dict[str, dict] = {}
    total = 0
    for c in counties:
        cw = "County IS NULL" if c == "unstated" else f"County = '{c}'"
        n = _count(HPWD_ALL, cw)
        total += n
        d = {"wells": n, "by_aquifer": {}, "by_status": {}, "checks": {}}
        for aq in aquifers:
            w = f"{cw} AND " + ("Aquifer IS NULL" if aq == "unstated" else f"Aquifer = '{aq}'")
            k = _count(HPWD_ALL, w)
            if k:
                d["by_aquifer"][aq] = k
            time.sleep(0.2)
        for st in statuses:
            w = f"{cw} AND " + ("PermitStatus IS NULL" if st == "unstated" else f"PermitStatus = '{st}'")
            k = _count(HPWD_ALL, w)
            if k:
                d["by_status"][st] = k
            time.sleep(0.2)
        d["checks"] = {"aquifers_sum_to_county": sum(d["by_aquifer"].values()) - n, "statuses_sum_to_county": sum(d["by_status"].values()) - n}
        by[c] = d
    if total != expected:
        raise SystemExit(f"HPWD well inventory: service counts {expected}, county counts sum to {total} — refused")
    return {"service": HPWD_ALL, "wells": total, "service_count": expected, "by_county": by,
            "what_this_is": "the District's well inventory counted by county, aquifer and permit status, asked of the service as counts; "
                            "a count of permitted wells is not a volume and no permit number, well id or location is kept from it"}


def spuwcd() -> tuple[list[dict], dict]:
    item = json.loads(_get(f"{SPUWCD_ITEM}?f=json"))
    raw = _get(f"{SPUWCD_ITEM}/data").decode("utf-8-sig", "replace")
    rd = csv.DictReader(io.StringIO(raw))
    years = sorted(int(h) for h in (rd.fieldnames or []) if re.fullmatch(r"(19|20)\d{2}", h or ""))
    wells = []
    zeros = 0
    for r in rd:
        series = []
        for y in years:
            v = _num(r.get(str(y)))
            if v is None:
                continue
            if v <= 0:
                # A cell of 0.00 sits where the well was not yet measured (the runs of 0.00 precede the first real reading and
                # the next reading is 60–110 ft): the District's placeholder for "no reading", kept apart from a measurement.
                zeros += 1
                continue
            series.append({"year": y, "depth_to_water_ft": v, "saturated_thickness_ft": None, "method": None, "water_use": None, "remark": None})
        wells.append({"district": "South Plains Underground Water Conservation District",
                      "state_well_number": (r.get("Dist Well Number") or "").strip() or None,
                      "county": None, "aquifer": "Ogallala (the District's aquifer; the CSV states none per well)",
                      "lat": _num(r.get("Latitude")), "lon": _num(r.get("Longitude")), "altitude_ft": None,
                      "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "series": series})
    meta = {"item": SPUWCD_ITEM, "title": item.get("title"), "type": item.get("type"), "modified_ms": item.get("modified"),
            "wells": len(wells), "years": years,
            "cells_read_as_missing": {"zero": zeros, "rule": "a 0.00 cell is treated as no reading, not a depth of zero: every 0.00 in the file "
                                                             "precedes a well's first real reading and the next value is tens of feet"},
            "identifier_note": "'Dist Well Number' is in the state well-number form (24-37-7731) and is kept as such; the CSV carries no county, "
                               "aquifer or method column, so those are absent, not inferred",
            "measurement": "the column values are depth-to-water readings in feet by year, per the District's app title '2025 Water levels'; "
                           "the CSV itself states no unit, and the reading's method and date within the year are not stated"}
    return wells, meta


MPGCD_API = "https://mpgcd.halff.com/api/HydroVuWaterLevelAPI/Get"
MPGCD_WELLS = "https://gisservices.halff.com/ags/rest/services/MiddlePecosGCD/MPGCD_Wells_PROD/MapServer/0"
MPGCD_RAW = os.path.join(ROOT, "data", "water", "raw", "production_reports", "middle_pecos_groundwater_conservation_district", "dashboard_HydroVuWaterLevel.json")


def mpgcd() -> tuple[list[dict], dict]:
    """Middle Pecos GCD's telemetered monitor wells: the public dashboard's
    water-level route (mpgcd.halff.com, no login) serves every reading since
    2021 for the District's continuously monitored wells — near-daily depth to
    water. Each well is joined to the District's public well layer by its
    district id to take the TWDB state well number, coordinates and depth; the
    dashboard's well names (owners' names) and the district id are dropped.
    Readings are kept as one row per calendar year: the year's median depth to
    water, the count, the first and last dates — a daily series is summarised,
    never resampled to a winter reading it does not have."""
    import statistics
    if os.path.exists(MPGCD_RAW):
        with open(MPGCD_RAW, encoding="utf-8") as fh:
            data = json.load(fh)["data"]
    else:
        raw = _get(MPGCD_API)
        os.makedirs(os.path.dirname(MPGCD_RAW), exist_ok=True)
        with open(MPGCD_RAW, "wb") as fh:
            fh.write(raw)
        data = json.loads(raw)["data"]
    by: dict[str, list] = {}
    for x in data:
        if x.get("DepthToWater") is None:
            continue
        by.setdefault(str(x["DistrictID"]), []).append((x["MeasurementDate"][:10], float(x["DepthToWater"])))
    ids = sorted(by)
    where = "DistrictId IN (" + ",".join(f"'{i}'" for i in ids) + ")"
    reg = json.loads(_get(f"{MPGCD_WELLS}/query", {"where": where, "outFields": "DistrictId,TwdbSwn,Depth,Latitude,Longitude,Elevation,Monitoring",
                                                    "returnGeometry": "false", "f": "json"}))
    joined = {f["attributes"]["DistrictId"]: f["attributes"] for f in reg.get("features") or []}
    wells = []
    for did in ids:
        a = joined.get(did)
        if not a or a.get("Latitude") is None:
            continue
        rs = sorted(by[did])
        years: dict[int, list] = {}
        for d, v in rs:
            years.setdefault(int(d[:4]), []).append(v)
        series = [{"year": y, "depth_to_water_ft": round(statistics.median(vs), 2), "readings": len(vs), "first": min(d for d, _ in rs if int(d[:4]) == y),
                   "last": max(d for d, _ in rs if int(d[:4]) == y), "saturated_thickness_ft": None, "method": "telemetry (the District's continuous monitor)",
                   "water_use": None, "remark": None} for y, vs in sorted(years.items())]
        wells.append({"district": "Middle Pecos Groundwater Conservation District", "state_well_number": a.get("TwdbSwn") or None,
                      "county": "Pecos", "aquifer": None, "lat": a["Latitude"], "lon": a["Longitude"], "altitude_ft": _num(a.get("Elevation")),
                      "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": _num(a.get("Depth")), "series": series})
    meta = {"api": MPGCD_API, "well_layer": MPGCD_WELLS, "wells": len(wells), "wells_in_api": len(ids), "readings_in_api": len(data),
            "years": sorted({s["year"] for w in wells for s in w["series"]}),
            "measurement": "depth to water, feet, from the District's telemetered monitors (HydroVu), near-daily; the year row is the median of the "
                           "year's readings with the count and first/last dates — not a winter reading",
            "dropped_fields": ["WellId", "DistrictID", "ShortName", "LongName (owner names)", "WaterLevelID"],
            "aquifer_note": "the well layer keys the aquifer by an id it does not decode, so no aquifer is stated",
            "access": "the public dashboard's own data route and the District's public well layer, read without login"}
    return wells, meta


METGCD_SVC = "https://gisservices.halff.com/ags/rest/services/METGCD/METGCD_Wells_PROD/MapServer"
METGCD_WELLS = f"{METGCD_SVC}/0"
METGCD_WL = f"{METGCD_SVC}/2"


HICKORY_CURRENT = "https://services7.arcgis.com/UCWuMi7Oyffc7dIq/arcgis/rest/services/Water_Levels_2026/FeatureServer/0"
HICKORY_HISTORY = "https://services7.arcgis.com/UCWuMi7Oyffc7dIq/arcgis/rest/services/StaticWaterLevels/FeatureServer/0"


def hickory() -> tuple[list[dict], dict]:
    """Hickory UWCD's water-level layers on its own ArcGIS Online account, published as public: 'Water Levels 2026'
    (110 wells, the 2025 and 2026 readings, drawn by the District's public '2026 Water Level Map') and
    'StaticWaterLevels' (the same 110 wells, 2016–2023 and spring and fall 2024). Joined by the District's well number,
    which is TWDB's seven-digit state well number. A printed 0 is a missing reading, never a depth. The layers state
    no method and no month beyond 'spring' and 'fall' for 2024; the 2024 row carries the fall reading with the spring
    reading beside it. The per-well PDF links (the District's own historic-value sheets) are not followed."""
    exp_c, exp_h = _count(HICKORY_CURRENT), _count(HICKORY_HISTORY)
    cur = list(_pages(HICKORY_CURRENT, "*"))
    hist = list(_pages(HICKORY_HISTORY, "*"))
    if len(cur) != exp_c or len(hist) != exp_h:
        raise SystemExit(f"Hickory water levels: service counts {exp_c} / {exp_h}, pull returned {len(cur)} / {len(hist)} — refused")
    by_no: dict[str, dict] = {}
    zeros = 0
    for a in hist:
        no = str(a.get("Well_Number") or "").strip()
        if not no:
            continue
        w = by_no.setdefault(no, {"lat": a.get("Latitude"), "lon": a.get("Longitude"), "aquifer": a.get("Formation"), "series": {}})
        for y in range(2016, 2024):
            v = _num(a.get(f"F{y}"))
            if v is None:
                continue
            if v <= 0:
                zeros += 1
                continue
            w["series"][y] = {"year": y, "depth_to_water_ft": v}
        fall, spring = _num(a.get("F2024__Fall_")), _num(a.get("F2024__Spring_"))
        if fall is not None and fall <= 0:
            zeros += 1
            fall = None
        if spring is not None and spring <= 0:
            zeros += 1
            spring = None
        if fall is not None or spring is not None:
            w["series"][2024] = {"year": 2024, "depth_to_water_ft": fall if fall is not None else spring, "season": "fall" if fall is not None else "spring",
                                 **({"spring_depth_to_water_ft": spring} if fall is not None and spring is not None else {})}
    unjoined = 0
    for a in cur:
        no = str(a.get("F1_Well_Number") or "").strip()
        w = by_no.get(no)
        if not w:
            w = by_no.setdefault(no, {"lat": a.get("Latitude"), "lon": a.get("Longitude"), "aquifer": a.get("F11_Formation"), "series": {}})
            unjoined += 1
        for y in (2025, 2026):
            v = _num(a.get(f"F{y}_Level"))
            if v is None:
                continue
            if v <= 0:
                zeros += 1
                continue
            w["series"][y] = {"year": y, "depth_to_water_ft": v}
        if w.get("aquifer") is None:
            w["aquifer"] = a.get("F11_Formation")
    wells = []
    for no, w in sorted(by_no.items()):
        series = [dict(r, saturated_thickness_ft=None, method="not stated by the layer", water_use=None, remark=None) for _, r in sorted(w["series"].items())]
        if not series:
            continue
        lat, lon = _num(w["lat"]), _num(w["lon"])
        wells.append({"district": "Hickory Underground Water Conservation District No. 1", "state_well_number": no if re.fullmatch(r"\d{7}", no) else None,
                      "county": (_county_of_levels(lon, lat) if lat is not None and lon is not None else None), "aquifer": w["aquifer"], "lat": lat, "lon": lon,
                      "altitude_ft": None, "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "series": series,
                      "series_kind": "one reading a year from the District's water-level layers (spring or fall; the month is not stated before 2024)"})
    years = sorted({r["year"] for w in wells for r in w["series"]})
    meta = {"service": f"{HICKORY_CURRENT}; {HICKORY_HISTORY}", "wells": len(wells), "wells_without_a_reading": len(by_no) - len(wells), "service_count_current": exp_c, "service_count_history": exp_h,
            "wells_on_the_2026_layer_only": unjoined, "years": [years[0], years[-1]] if years else None, "readings": sum(len(w["series"]) for w in wells),
            "printed_zeros_read_as_missing": zeros,
            "public_evidence": "the District's own ArcGIS Online account (Hickoryuwcd) shares both layers as public; 'Water Levels 2026' is drawn by the District's public '2026 Water Level Map'",
            "joined_on": "the District's well number, which is TWDB's seven-digit state well number, across the two layers",
            "dropped_fields": ["Link", "Link_to (the District's per-well PDF sheets, not followed)", "Change", "Most_Recent_Change", "Latest_Date", "ObjectId"],
            "measurement": "depth to water, feet, one reading a year; the layer states no method; 2024 carries a spring and a fall reading and the row keeps the fall one with the spring beside it",
            "county": "by position (the layers carry no county field)"}
    return wells, meta


def _county_of_levels(lon, lat):
    try:
        import county_shapes  # noqa: E402  (platform/bulk)
        return county_shapes.county_of(lon, lat)
    except Exception:  # noqa: BLE001
        return None


def metgcd() -> tuple[list[dict], dict]:
    """Mid-East Texas GCD's water-level table, on the same public map service
    its dashboard (metgcd.halff.com/Map/Public) loads: 6,355 dated depth-to-
    water readings on 4,509 of the District's 5,467 registered wells, each
    reading noting who measured and how ("Measurement by driller, method
    unspecified", "TWDB measurement by steel tape", "Measurement by District
    via E-line"). MOST WELLS CARRY ONE READING, FILED AT DRILLING: this is a
    register's static levels with dates, not a monitoring network, and only
    the wells with readings in two or more years can say how the water table
    moved. Rows are one per well-year (the year's median where a year has
    several), with the count, the dates and the method words; a 1901 date is
    the vendor's placeholder and is dropped; a 0 ft depth is no reading. The
    well's state well number, position, aquifer, county and depth come from
    the District's well layer by the table's WellId; the well's owner fields
    are never read."""
    import datetime
    import statistics
    expected = _count(METGCD_WL)
    readings = list(_pages(METGCD_WL, "Id,CollectionDate,WaterDepth,Notes,WellId", page=2000))
    if len(readings) != expected:
        raise SystemExit(f"METGCD water levels: service counts {expected}, {len(readings)} read — refused")
    by: dict[int, list] = {}
    placeholder = zero = 0
    for r in readings:
        if not r.get("CollectionDate") or r.get("WaterDepth") in (None, 0, 0.0):
            zero += r.get("WaterDepth") in (0, 0.0)
            continue
        d = datetime.datetime.fromtimestamp(r["CollectionDate"] / 1000, datetime.timezone.utc).date()
        if d.year < 1930:
            placeholder += 1
            continue
        by.setdefault(int(r["WellId"]), []).append((d.isoformat(), float(r["WaterDepth"]), (r.get("Notes") or "").strip().rstrip(".") or None))
    wells_meta = {a["Id"]: a for a in _pages(METGCD_WELLS, "Id,TwdbSwn,StateGridCell,Aquifer,County,Latitude,Longitude,Elevation,Depth,Monitoring", page=2000)}
    wells, unjoined = [], 0
    for wid, rs in sorted(by.items()):
        a = wells_meta.get(wid)
        if not a or a.get("Latitude") is None:
            unjoined += 1
            continue
        rs.sort(key=lambda t: (t[0], t[1]))
        years: dict[int, list] = {}
        for d, v, note in rs:
            years.setdefault(int(d[:4]), []).append((d, v, note))
        series = []
        for y, vs in sorted(years.items()):
            methods = sorted({note for _, _, note in vs if note})
            series.append({"year": y, "depth_to_water_ft": round(statistics.median(v for _, v, _ in vs), 2), "readings": len(vs), "first": vs[0][0], "last": vs[-1][0],
                           "saturated_thickness_ft": None, "method": "; ".join(methods) if methods else None, "water_use": None, "remark": None})
        swn = str(a.get("TwdbSwn") or "").strip()
        wells.append({"district": "Mid-East Texas Groundwater Conservation District", "state_well_number": swn if re.fullmatch(r"\d{7}", swn) else None,
                      "county": (a.get("County") or None), "aquifer": (a.get("Aquifer") or None), "lat": a["Latitude"], "lon": a["Longitude"], "altitude_ft": _num(a.get("Elevation")),
                      "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": _num(a.get("Depth")) or None,
                      "series_kind": "field readings", "monitoring_as_filed": a.get("Monitoring"), "series": series})
    multi = sum(1 for w in wells if len(w["series"]) >= 2)
    meta = {"table": METGCD_WL, "well_layer": METGCD_WELLS, "public_evidence": "the District's public map page metgcd.halff.com/Map/Public loads this service; the District's website links the page",
            "readings_in_table": expected, "readings_kept": sum(s["readings"] for w in wells for s in w["series"]), "placeholder_1901_dates_dropped": placeholder,
            "zero_depths_dropped": zero, "readings_on_wells_not_in_the_well_layer": unjoined, "wells": len(wells), "wells_with_two_or_more_years": multi,
            "years": sorted({s["year"] for w in wells for s in w["series"]}),
            "measurement": "depth to water, feet, as the table's WaterDepth field (unit not stated by the service; the range 0–340 ft and the steel-tape and E-line notes are a depth-to-water record); "
                           "the year row is the median of the year's readings with the count, dates and the measurer/method words the table notes",
            "what_it_is": "a register's static levels with dates — most wells carry one reading filed by the driller at completion; the District's own E-line and TWDB's steel-tape readings are the minority and are named on the row",
            "dropped_fields": ["CollectedBy (an e-mail address)", "the well layer's owner, address and name fields, never requested"],
            "access": "a public map service read without login; the table checked against its own count"}
    return wells, meta


PGCD_SVC = "https://services6.arcgis.com/ChPzgnxamp2bOR3G/arcgis/rest/services/Panhandle_GCD_Public_Map_08_12_2026_v2_WFL1/FeatureServer"
PGCD_OBS = f"{PGCD_SVC}/76"
PGCD_ALL = f"{PGCD_SVC}/78"
PGCD_ITEM = "https://www.arcgis.com/sharing/rest/content/items/edb689842c6d44158f72a494d24bead0"


def pgcd() -> tuple[list[dict], dict]:
    """Panhandle GCD's observation-well network, from the public feature
    service behind its Public Map (ArcGIS Online, no login): 765 wells with
    one depth-to-water column a year, DTW_2015 … DTW_2026, served as negative
    numbers (depth below land surface) and kept here as positive depths, the
    sign convention recorded. Well_Number is TWDB's state well number with its
    leading zero dropped (the District's telemetry layer links the same
    numbers to waterdatafortexas.org), and is kept zero-padded. The 15,387-well
    "All District Wells" layer is counted by county × status × primary use and
    not carried: a count of wells is not a volume."""
    info = json.loads(_get(PGCD_OBS, {"f": "json"}))
    years = sorted(int(f["name"][4:]) for f in info.get("fields", []) if re.fullmatch(r"DTW_\d{4}", f["name"]))
    expected = _count(PGCD_OBS)
    wells = []
    for a in _pages(PGCD_OBS, "*", page=1000):
        series = []
        for y in years:
            v = _num(a.get(f"DTW_{y}"))
            if v is None or v == 0:
                continue  # a blank or 0 cell is no reading, not a depth of zero
            series.append({"year": y, "depth_to_water_ft": round(abs(v), 2), "saturated_thickness_ft": None, "method": None, "water_use": None, "remark": None})
        swn = a.get("Well_Number")
        swn = str(int(swn)).zfill(7) if swn not in (None, "") else None
        aq = (a.get("Aquifer") or "").replace(" Formation", "").strip() or None
        wells.append({"district": "Panhandle Groundwater Conservation District", "state_well_number": swn, "county": a.get("Well_County"),
                      "aquifer": aq, "lat": _num(a.get("Latitude")), "lon": _num(a.get("Longitude")), "altitude_ft": _num(a.get("Well_Elevation")),
                      "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "series": series})
    if len(wells) != expected:
        raise SystemExit(f"PGCD observation wells: service counts {expected}, {len(wells)} rows read — refused")
    # The register, counted.
    inv_expected = _count(PGCD_ALL)
    by: dict[str, dict] = {}
    n = 0
    for a in _pages(PGCD_ALL, "County,Well_Status,Primary_Use", page=2000):
        n += 1
        c = by.setdefault(a.get("County") or "unstated", {"wells": 0, "by_status": {}, "by_use": {}})
        c["wells"] += 1
        c["by_status"][a.get("Well_Status") or "unstated"] = c["by_status"].get(a.get("Well_Status") or "unstated", 0) + 1
        c["by_use"][a.get("Primary_Use") or "unstated"] = c["by_use"].get(a.get("Primary_Use") or "unstated", 0) + 1
    if n != inv_expected:
        raise SystemExit(f"PGCD all wells: service counts {inv_expected}, {n} rows read — refused")
    meta = {"service": PGCD_OBS, "item": PGCD_ITEM, "wells": len(wells), "service_count": expected, "years": years,
            "sign_as_served": "DTW_YYYY is served as a negative number; it is read as depth below land surface and stored positive",
            "identifier": "Well_Number is the TWDB state well number with its leading zero dropped (the District's telemetry layer links the same "
                          "numbers to waterdatafortexas.org); stored zero-padded to seven digits",
            "measurement": "depth to water, feet, one column a year; the service states neither the month nor the method",
            "dropped_fields": ["OBJECTID"],
            "inventory": {"service": PGCD_ALL, "wells": n, "service_count": inv_expected, "by_county": dict(sorted(by.items())),
                          "what_this_is": "the District's well register counted by county, status and primary use; no well number, depth or location is carried "
                                          "and a count of wells is not a volume"},
            "access": "a public ArcGIS Online feature service, read without login; rows checked against the service's own count"}
    return wells, meta


def build(only: str | None = None) -> dict:
    wells, parts = [], {}
    held = {}
    if only and os.path.exists(OUT):
        # Rebuilding one source: the other source's rows and its source record are kept from the store as they were.
        with open(OUT, encoding="utf-8") as fh:
            held = json.load(fh)
    if not only or only == "hpwd":
        w, m = hpwd_obs()
        h, hm = hpwd_history()
        w, merged = _merge_history(w, h)
        hm.update(merged)
        wells.extend(w)
        parts["hpwd_observation_wells"] = m
        parts["hpwd_water_level_history"] = hm
        parts["hpwd_well_inventory"] = hpwd_inventory()
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("High Plains"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("hpwd")})
    if not only or only == "spuwcd":
        w, m = spuwcd()
        wells.extend(w)
        parts["spuwcd_water_levels"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("South Plains"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("spuwcd")})
    if not only or only == "pgcd":
        w, m = pgcd()
        wells.extend(w)
        parts["pgcd_observation_wells"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Panhandle"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("pgcd")})
    if not only or only == "mpgcd":
        w, m = mpgcd()
        wells.extend(w)
        parts["mpgcd_monitor_wells"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Middle Pecos"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("mpgcd")})
    if not only or only == "metgcd":
        w, m = metgcd()
        wells.extend(w)
        parts["metgcd_water_levels"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Mid-East"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("metgcd")})
    if not only or only == "hickory":
        w, m = hickory()
        wells.extend(w)
        parts["hickory_water_levels"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Hickory"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("hickory")})
    # County × aquifer roll-up of the change over each well's own span.
    roll: dict[str, dict] = {}
    for w in wells:
        s = [x for x in w["series"] if x["depth_to_water_ft"] is not None]
        if len(s) < 2:
            continue
        key = f"{w['district'].split()[0]}|{w['county'] or '?'}|{(w['aquifer'] or '?').split(' (')[0]}"
        r = roll.setdefault(key, {"district": w["district"], "county": w["county"], "aquifer": (w["aquifer"] or "").split(" (")[0],
                                  "wells": 0, "changes_ft": [], "first_years": [], "last_years": []})
        r["wells"] += 1
        r["changes_ft"].append(round(s[-1]["depth_to_water_ft"] - s[0]["depth_to_water_ft"], 2))
        r["first_years"].append(s[0]["year"])
        r["last_years"].append(s[-1]["year"])
    rollup = []
    for r in roll.values():
        ch = sorted(r["changes_ft"])
        rollup.append({"district": r["district"], "county": r["county"], "aquifer": r["aquifer"], "wells": r["wells"],
                       "median_change_in_depth_to_water_ft": ch[len(ch) // 2], "wells_deeper": sum(1 for c in ch if c > 0),
                       "wells_shallower": sum(1 for c in ch if c < 0), "span": f"{min(r['first_years'])}–{max(r['last_years'])}",
                       "sign": "positive = the water table fell (depth to water grew) over each well's own span"})
    rollup.sort(key=lambda r: (r["district"], r["county"] or "", r["aquifer"]))
    meta = {"version": "district-water-levels-1", "built": _dt.date.today().isoformat(), "retrieved": _dt.date.today().isoformat(),
            "sources": parts, "wells": len(wells), "districts": sorted({w["district"] for w in wells}),
            "series_note": "HPWD, SPUWCD and PGCD rows are one reading a year (HPWD's in winter, its years before 2016 from the history table behind its public map, marked as such; PGCD states no month); Middle Pecos rows are a calendar year's median of near-daily telemetry, with the count and dates; Mid-East Texas rows are dated field readings (most wells one, filed by the driller at completion), a year's median where a year has several, with the measurer and method words; Hickory rows are one reading a year from the District's own layers (spring or fall, the method not stated)",
            "readings": sum(len(w["series"]) for w in wells),
            "is_not": "a measured water level at one well on one day a year — not a yield, not pumping, not a permit, and a change at a "
                      "well is not a change at any parcel; the county roll-up is a median over the District's own wells",
            "retention": "state well numbers are TWDB's public keys and are kept; district well ids, permit numbers, owners and comment "
                         "fields are dropped at the row",
            "access": "public ArcGIS REST services and a public item, read without login; counts checked against the service's own count"}
    return {"meta": meta, "rollup": rollup, "wells": wells}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["hpwd", "spuwcd", "mpgcd", "pgcd", "metgcd", "hickory"])
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    d = build(a.only)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    m = d["meta"]
    print(f"{m['wells']:,} wells, {m['readings']:,} readings, {len(d['rollup'])} county×aquifer roll-ups; "
          f"{m['sources'].get('hpwd_well_inventory', {}).get('wells', 0):,} HPWD inventory wells counted; wrote {a.out} "
          f"({os.path.getsize(a.out) / 1048576:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
