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


LPGCD_REPLY = os.path.join(ROOT, "records_requests", "water", "replies", "frac24_23")
LPGCD_ZIP = os.path.join(LPGCD_REPLY, "LPGCD Data.zip")
LPGCD_MEMBER = "LPGCD Data/LPGCD_Water_Levels.csv"
LPGCD_ZIP_SHA256 = "3125ad54544c5bd561da9dbb22efdcce5f94a5f97eb1a69eb1e15bcec77d699b"   # reply_attachments.csv, frac24 n=23


class NotHeldHere(RuntimeError):
    """A source whose file is a records reply kept outside git: absent from this checkout, so its committed rows stand."""


def _lp_source(note: str) -> str:
    """The source a Lost Pines reading's note names, as a closed class; the note's own words are never kept (some carry
    a number, probably an elevation, and any could carry a name)."""
    t = re.sub(r"\(legacy well id:[^)]*\)", "", note or "").strip().lower()
    if "twdb" in t:
        return "TWDB's measurement"
    if "lpgcd" in t or "district" in t:
        return "the District's measurement"
    if "homeowner" in t:
        return "a well owner's measurement"
    if "wsc" in t or "water supply" in t:
        return "a water supply corporation's measurement"
    if "well intel" in t:
        return "a monitoring vendor's data"
    if "sdr" in t or "driller" in t:
        return "a driller's report"
    return "source not stated"


def lpgcd() -> tuple[list[dict], dict]:
    """Lost Pines GCD's water-level measurements, as the District sent them (round 10, step 88): its answer of 2026-11-02
    to the Public Information Act request of 2026-10-31 (frac24 n=23), a zip whose LPGCD_Water_Levels.csv carries one row
    per reading — the District's own well id, aquifer, well depth, position, final depth to water in feet, the date and a
    note. The zip is kept outside git (records_requests/water/replies/frac24_23/, its sha256 in reply_attachments.csv) and
    is read only when its hash is the one logged. Kept per reading: the date, the depth and the source the note names, as
    a class; the note's words and the legacy well id are dropped (only the legacy id's TWDB grid quadrangle is kept).
    Placeholder dates of 1900-01-01 are dropped and counted; two rows for one well and date keep the first."""
    import hashlib
    import zipfile
    if not os.path.exists(LPGCD_ZIP):
        raise NotHeldHere(f"{os.path.relpath(LPGCD_ZIP, ROOT)} is not in this checkout (a records reply, kept outside git)")
    with open(LPGCD_ZIP, "rb") as fh:
        raw = fh.read()
    if hashlib.sha256(raw).hexdigest() != LPGCD_ZIP_SHA256:
        raise SystemExit(f"{os.path.relpath(LPGCD_ZIP, ROOT)} is not the file the District sent (sha256 differs from reply_attachments.csv); nothing is written")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        data = z.read(LPGCD_MEMBER)
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    need = ("Well District Id", "Well Aquifer", "Well Depth", "Well Latitude", "Well Longitude",
            "Well Water Level Final Depth To Water (ft)", "Well Water Level Measurement Date", "Well Water Level Notes")
    if not rows or any(k not in rows[0] for k in need):
        raise SystemExit(f"{LPGCD_MEMBER}: the columns are not the ones the District sent ({list(rows[0]) if rows else 'no rows'})")
    per: dict[str, dict] = {}
    placeholder = conflicting = repeated = 0
    sources: dict[str, int] = {}
    for r in rows:
        wid = r["Well District Id"].strip()
        try:
            day = _dt.datetime.strptime(r["Well Water Level Measurement Date"].strip(), "%m/%d/%Y").date()
            depth = float(r["Well Water Level Final Depth To Water (ft)"])
        except ValueError as e:
            raise SystemExit(f"{LPGCD_MEMBER}: an unreadable row for {wid}: {e}") from e
        if day.year <= 1900:
            placeholder += 1
            continue
        w = per.setdefault(wid, {"aquifer": r["Well Aquifer"].strip(), "depth": r["Well Depth"].strip(),
                                 "lat": float(r["Well Latitude"]), "lon": float(r["Well Longitude"]),
                                 "grid": None, "readings": {}})
        g = re.search(r"legacy well id:\s*(\d{2}-\d{2}-\d)-", r["Well Water Level Notes"] or "")
        if g and not w["grid"]:
            w["grid"] = g.group(1)
        src = _lp_source(r["Well Water Level Notes"])
        k = day.isoformat()
        if k in w["readings"]:
            if w["readings"][k][0] != depth:
                conflicting += 1
            else:
                repeated += 1
                if w["readings"][k][1] == "source not stated" and src != "source not stated":
                    sources["source not stated"] -= 1          # the same reading, repeated with its source named: keep the name
                    sources[src] = sources.get(src, 0) + 1
                    w["readings"][k] = (depth, src)
            continue
        w["readings"][k] = (depth, src)
        sources[src] = sources.get(src, 0) + 1
    wells = []
    for wid, w in sorted(per.items()):
        if not w["readings"]:
            continue
        by_year: dict[int, list] = {}
        for k, (depth, src) in sorted(w["readings"].items()):
            by_year.setdefault(int(k[:4]), []).append((k, depth, src))
        series = []
        for y, rs in sorted(by_year.items()):
            ds = sorted(d for _k, d, _s in rs)
            mid = ds[len(ds) // 2] if len(ds) % 2 else (ds[len(ds) // 2 - 1] + ds[len(ds) // 2]) / 2
            named = sorted({s for _k, _d, s in rs}, key=lambda s: -sum(1 for _k, _d, x in rs if x == s))
            series.append({"year": y, "depth_to_water_ft": round(mid, 2), "readings": len(rs), "first": rs[0][0], "last": rs[-1][0],
                           "saturated_thickness_ft": None, "method": "; ".join(named), "water_use": None, "remark": None})
        aq = w["aquifer"] if w["aquifer"] and w["aquifer"].lower() != "not set" else None
        try:
            depth_ft = float(w["depth"]) if w["depth"] else None
        except ValueError:
            depth_ft = None
        wells.append({"district": "Lost Pines Groundwater Conservation District", "state_well_number": None,
                      "key": f"lpgcd-{wid}", "label": f"the District's own well id {wid}",
                      "county": _county_of_levels(w["lon"], w["lat"]), "county_from": "the county polygon the District's own position falls in",
                      "aquifer": aq, "aquifer_from": "the District's file (its Well Aquifer field)" if aq else "not stated in the District's file",
                      "lat": w["lat"], "lon": w["lon"], "coordinates": "the District's file (decimal degrees as sent)",
                      "altitude_ft": None, "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": depth_ft,
                      "twdb_grid": w["grid"], "received_on": "2026-11-02", "series_kind": "field readings", "series": series,
                      "measurements": [{"date": k, "depth_to_water_ft": d, "source": s} for k, (d, s) in sorted(w["readings"].items())]})
    years = sorted({x["year"] for w in wells for x in w["series"]})
    meta = {"document": {"received": "2026-11-02", "from": "the District, answering the Public Information Act request of 2026-10-31 (records_requests/water/frac24_reply_log.csv, n=23)",
                         "file": "LPGCD Data.zip, member " + LPGCD_MEMBER, "zip_sha256": LPGCD_ZIP_SHA256,
                         "csv_sha256": hashlib.sha256(data).hexdigest(), "csv_bytes": len(data),
                         "kept": "records_requests/water/replies/frac24_23/ (git-ignored); a checkout without it carries these rows as committed"},
            "readings_in_file": len(rows), "readings_kept": sum(len(w["measurements"]) for w in wells),
            "placeholder_1900_dates_dropped": placeholder, "same_date_repeats_dropped": repeated,
            "same_date_conflicting_first_kept": conflicting,
            "wells": len(wells), "wells_with_two_or_more_years": sum(1 for w in wells if len(w["series"]) >= 2),
            "years": [years[0], years[-1]] if years else [], "counties": sorted({w["county"] for w in wells if w["county"]}),
            "sources_named": dict(sorted(sources.items(), key=lambda t: -t[1])),
            "measurement": "final depth to water in feet as the District's file gives it; a year row is the median of the year's dated readings with the count, the first and last dates and the sources the notes name",
            "what_it_is": "the District's own record of measured water levels at the wells it tracks, from its own readings, TWDB's, well owners', a water supply corporation's, a monitoring vendor's and drillers' reports, each reading's source kept as a class",
            "dropped_fields": ["each note's own words (kept only as the source class it names)", "the District's legacy well ids (only their TWDB grid quadrangle is kept)"],
            "not_read_here": "the registered-wells list in the same reply (the District's public register layer is newer) and the producer workbooks (their own store, district_permit_registers/lost_pines_groundwater_conservation_district.json)"}
    return wells, meta


def _committed() -> dict:
    """The store as it stands on disk, for a source whose file this checkout lacks."""
    if not os.path.exists(OUT):
        return {}
    with open(OUT, encoding="utf-8") as fh:
        return json.load(fh)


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


# ---------------------------------------------------------------- Headwaters GCD (Kerr County): its monitor-well sheets, from its own Water Data page
HGCD = "Headwaters Groundwater Conservation District"
HGCD_PAGE = "https://www.hgcd.org/water-data"
HGCD_HISTORY = {"Edwards": "https://www.hgcd.org/_files/ugd/dadc16_314602fb3a1a4252a0593a5332ba744c.pdf",
                "Middle Trinity": "https://www.hgcd.org/_files/ugd/dadc16_cb16dca80de246dc8139ca0c04f5d8cb.pdf",
                "Lower Trinity": "https://www.hgcd.org/_files/ugd/dadc16_e407e1931c9640938b61d384f9eb386f.pdf"}
HGCD_MONTHLY = "https://www.hgcd.org/_files/ugd/dadc16_659cfe1672d34ff996cbfb18890670d4.pdf"
HGCD_AQUIFER_LETTERS = {"Ed": "Edwards", "Ell": "Ellenburger", "L": "Lower Trinity", "M": "Middle Trinity", "C": "commingled aquifers (as the District codes it)"}
HGCD_METHODS = {"Sat": "satellite-telemetered recorder (the District's 'Sat')", "E-Line": "electric line", "Sonic-Dp": "sonic (depth)", "Sonic-Nm": "sonic (the District's 'Sonic-Nm')"}
_MON = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def _pdf_text(url: str) -> str:
    """The text layer of a PDF at a URL, page by page (form-feed separated), through pdftotext -layout."""
    import subprocess
    import tempfile
    blob = _get(url)
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "doc.pdf")
        with open(p, "wb") as fh:
            fh.write(blob)
        return subprocess.run(["pdftotext", "-layout", p, "-"], check=True, capture_output=True, text=True, errors="replace").stdout


def _dms(d, m, sec) -> float:
    return float(d) + float(m) / 60.0 + float(sec) / 3600.0


def _hgcd_month(tok: str):
    """'Oct-12' → (2012, 10); '10/28/12' or '05/31/2011' → (2011, 5); anything else → None."""
    m = re.fullmatch(r"([A-Z][a-z]{2})-(\d{2})", tok)
    if m and m.group(1) in _MON:
        y = int(m.group(2))
        return (1900 + y if y >= 40 else 2000 + y, _MON[m.group(1)])
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", tok)
    if m and 1 <= int(m.group(1)) <= 12:
        y = int(m.group(3))
        return (y if y > 100 else (1900 + y if y >= 40 else 2000 + y), int(m.group(1)))
    return None


def hgcd_history_sheets() -> tuple[dict[str, dict], dict]:
    """The District's three monitor-well history sheets (Edwards; Middle Trinity; Lower Trinity), each a set of pages
    with the wells as columns — state well number, name (dropped), elevation, pump in well, aquifer code, total depth,
    GPS — and a row per month carrying (measure date, static level above sea level) per well. Returns {swn: well} with
    monthly readings.

    EVERY CELL IS ASSIGNED TO THE WELL WHOSE COLUMN IT SITS UNDER — the column being the position of the state well
    number that heads it — never by counting matched cells from the left. An attribute line matched by pattern and
    assigned by index shifts every later well on the page by one the moment a single cell fails the pattern (a GPS
    printed '99 056 45.6', a depth 'TD 410 FT' or 'TD 207.3 ft', seconds with two decimals), which is how the Middle
    Trinity sheet's coordinates came out one well to the left until this was found. A month row with every cell
    present (1 + 2n tokens) is read by index; one with blank cells (the Lower Trinity sheet has no other kind) is read
    by the position of each level against the level columns learnt from a complete row on the page, or the header's
    well columns where the page has none.

    A reading is keyed by the well's own MEASURE DATE (the column is headed 'Measure Date'; a row label can be
    mistyped — the sheet's 'Jun-31' row carries 'Jun-16' cells). Where two cells of one well claim the same measure
    date, the one whose row label agrees with it keeps the key and the other is placed under its own row label and
    counted; where neither or both agree the first is kept and the conflict counted. A cell whose date and row label
    are both after today is skipped and counted. A GPS with a three-digit minute is not read (99 05 or 99 56 cannot be
    told apart) and is counted; TWDB's GWDB fills the position by state well number downstream."""
    wells: dict[str, dict] = {}
    counts = {}
    today = (_dt.date.today().year, _dt.date.today().month)
    for sheet, url in HGCD_HISTORY.items():
        text = _pdf_text(url)
        c: dict[str, int] = {k: 0 for k in ("month_rows_complete", "month_rows_with_blank_cells_read_by_position", "month_rows_without_a_cell", "cells_not_under_a_column",
                                             "cell_dates_disagreeing_with_the_row_label", "cells_rekeyed_to_the_row_label_after_a_collision", "duplicate_cells_identical",
                                             "duplicate_cells_conflicting_first_kept", "cells_dated_after_today_skipped", "gps_with_a_three_digit_minute_not_read")}
        for page in text.split("\f"):
            lines = [l for l in page.split("\n") if l.strip()]
            head = next((l for l in lines if "State Well" in l), None)
            if not head:
                continue
            swn_m = list(re.finditer(r"\*?\d{5,7}", head))
            swns = [m.group(0).lstrip("*") for m in swn_m]
            col = [(m.start() + m.end()) / 2 for m in swn_m]
            n = len(swns)

            def nearest(x, ref=col):
                return min(range(n), key=lambda k: abs(ref[k] - x))

            def by_col(line, pat):
                out: dict[int, re.Match] = {}
                for m in re.finditer(pat, line):
                    out.setdefault(nearest((m.start() + m.end()) / 2), m)
                return out

            for swn in swns:
                w = wells.setdefault(swn, {"sheet": sheet, "sheets": [], "elevation_ft": None, "aquifer_code": None, "well_depth_ft": None, "lat": None, "lon": None, "monthly": {}})
                if sheet not in w["sheets"]:
                    w["sheets"].append(sheet)
            for k, m in by_col(next((l for l in lines if l.strip().startswith("Elevation")), ""), r"(\d{3,4}) ft").items():
                if wells[swns[k]]["elevation_ft"] is None:
                    wells[swns[k]]["elevation_ft"] = float(m.group(1))
            for k, m in by_col(next((l for l in lines if l.strip().startswith("AQ Code")), ""), r"(\d{3} [A-Z]{4,5})").items():
                if wells[swns[k]]["aquifer_code"] is None:
                    wells[swns[k]]["aquifer_code"] = m.group(1).replace(" ", "")
            for k, m in by_col(next((l for l in lines if l.strip().startswith("Total Depth")), ""), r"(\d{2,4}(?:\.\d)?) ?[Ff][Tt]\b").items():
                if wells[swns[k]]["well_depth_ft"] is None:
                    wells[swns[k]]["well_depth_ft"] = float(m.group(1))
            for m in re.finditer(r"(\d{2}) (\d{2,3}) (\d{2}\.\d{1,2}) +(\d{2,3}) (\d{2,3}) (\d{2}\.\d{1,2})", next((l for l in lines if l.strip().startswith("GPS")), "")):
                g = m.groups()
                if len(g[1]) == 3 or len(g[4]) == 3:
                    c["gps_with_a_three_digit_minute_not_read"] += 1
                    continue
                w = wells[swns[nearest((m.start() + m.end()) / 2)]]
                if w["lat"] is None:
                    w["lat"], w["lon"] = round(_dms(g[0], g[1], g[2]), 6), round(-_dms(g[3].lstrip("0") or "0", g[4], g[5]), 6)
            # the level columns, learnt from the first complete row on the page
            lvl_col = None
            for l in lines:
                toks = [(m.group(0), (m.start() + m.end()) / 2) for m in re.finditer(r"\S+", l)]
                if toks and _hgcd_month(toks[0][0]) and len(toks) == 1 + 2 * n:
                    lvl_col = [toks[2 + 2 * k][1] for k in range(n)]
                    break
            for l in lines:
                toks = [(m.group(0), (m.start() + m.end()) / 2) for m in re.finditer(r"\S+", l)]
                if not toks:
                    continue
                ym = _hgcd_month(toks[0][0])
                if not ym:
                    continue
                if len(toks) == 1 + 2 * n:
                    cells = [(_hgcd_month(toks[1 + 2 * k][0]), _num(toks[2 + 2 * k][0]), k) for k in range(n)]
                    c["month_rows_complete"] += 1
                else:
                    cells, k = [], 1
                    while k < len(toks):
                        d = _hgcd_month(toks[k][0])
                        v = _num(toks[k + 1][0]) if k + 1 < len(toks) else None
                        if d and v is not None:
                            ref = lvl_col or col
                            idx = nearest(toks[k + 1][1], ref)
                            if abs(ref[idx] - toks[k + 1][1]) > 14:
                                c["cells_not_under_a_column"] += 1
                            else:
                                cells.append((d, v, idx))
                            k += 2
                        else:
                            k += 1
                    if not cells:
                        c["month_rows_without_a_cell"] += 1
                        continue
                    c["month_rows_with_blank_cells_read_by_position"] += 1
                label = f"{ym[0]}-{ym[1]:02d}"
                for d, v, idx in cells:
                    if v is None or v <= 0:
                        continue
                    w = wells[swns[idx]]
                    when = d or ym
                    if d and d != ym:
                        c["cell_dates_disagreeing_with_the_row_label"] += 1
                    if when > today:
                        if ym <= today:
                            when = ym
                        else:
                            c["cells_dated_after_today_skipped"] += 1
                            continue
                    rec = {"year": when[0], "month": when[1], "level_ft_msl": v, "row_label": label}
                    held = w["monthly"].get(when)
                    if held is None:
                        w["monthly"][when] = rec
                        continue
                    if held["level_ft_msl"] == v:
                        c["duplicate_cells_identical"] += 1
                        continue
                    held_agrees = held["row_label"] == f"{when[0]}-{when[1]:02d}"
                    new_agrees = label == f"{when[0]}-{when[1]:02d}"
                    if held_agrees and not new_agrees and ym <= today and ym not in w["monthly"]:
                        w["monthly"][ym] = {"year": ym[0], "month": ym[1], "level_ft_msl": v, "row_label": label, "rekeyed": "the cell's measure date collided with another cell of the same date whose row label agreed with it; keyed by this cell's row label"}
                        c["cells_rekeyed_to_the_row_label_after_a_collision"] += 1
                    elif new_agrees and not held_agrees:
                        hl = (int(held["row_label"][:4]), int(held["row_label"][5:7]))
                        if hl not in w["monthly"]:
                            w["monthly"][hl] = dict(held, year=hl[0], month=hl[1], rekeyed="the cell's measure date collided with a later cell of the same date whose row label agreed with it; keyed by this cell's row label")
                            c["cells_rekeyed_to_the_row_label_after_a_collision"] += 1
                        else:
                            c["duplicate_cells_conflicting_first_kept"] += 1
                        w["monthly"][when] = rec
                    else:
                        c["duplicate_cells_conflicting_first_kept"] += 1
        counts[sheet] = {"url": url, "wells": sum(1 for w in wells.values() if sheet in w["sheets"]), "wells_first_listed_here": sum(1 for w in wells.values() if w["sheet"] == sheet),
                         "month_rows_read": c["month_rows_complete"] + c["month_rows_with_blank_cells_read_by_position"], **c}
    return wells, counts


def hgcd_monthly_table() -> tuple[list[dict], dict]:
    """The District's monthly observation table (the current month): state well number, its PIN (dropped), the
    well's name and location (dropped), precinct, aquifer letter, surface elevation, the current water level above sea
    level, depth to water, the change from the previous month, the measure date, the previous month's level and the
    method."""
    text = _pdf_text(HGCD_MONTHLY)
    month = re.search(r"([A-Z][a-z]{2})-(\d{2})\s+Headwaters Monthly", text)
    rows, skipped = [], 0
    pat = re.compile(r"^\s*(\d{5,7})\s+(\S+)\s+(.+?)\s+([1-4])\s+(Ed|Ell|L|M|C)\s+(\d{3,4})\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(-?\d+\.\d+)\s+(\d{1,2}/\d{1,2}/\d{2,4})\s+(\d+\.\d+)\s+(\S+)\s*$")
    for l in text.split("\n"):
        if not re.match(r"^\s*\d{5,7}\s", l):
            continue
        m = pat.match(l)
        if not m:
            skipped += 1
            continue
        swn, _pin, _name, precinct, aq, elev, level, depth, change, date, prev, method = m.groups()
        dm = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", date)
        if not dm:
            skipped += 1
            continue
        y = int(dm.group(3))
        year = y if y > 100 else 2000 + y
        rows.append({"swn": swn, "precinct": int(precinct), "aquifer": HGCD_AQUIFER_LETTERS.get(aq, aq), "elevation_ft": float(elev), "level_ft_msl": float(level),
                     "depth_to_water_ft": float(depth), "change_from_previous_month_ft": float(change), "date": f"{year}-{int(dm.group(1)):02d}-{int(dm.group(2)):02d}",
                     "previous_month_level_ft_msl": float(prev), "method": HGCD_METHODS.get(method, method)})
    meta = {"url": HGCD_MONTHLY, "month": f"{month.group(1)}-{month.group(2)}" if month else None, "wells": len(rows), "rows_not_parsed": skipped,
            "wells_the_sheet_counts": [int(x) for x in re.findall(r"Wells monitored monthly\s+(\d+)", text)]}
    return rows, meta


def hgcd() -> tuple[list[dict], dict]:
    """Headwaters GCD (Kerr County) publishes, on its own Water Data page, two monitor-well history sheets (monthly
    static levels above sea level: Edwards wells since 2006, Middle Trinity wells since 1966) and the current month's
    observation table (55 wells). A year row is the year's median static level, carried as depth to water from the
    sheet's own surface elevation, with the count of months and the first and last month; the monthly table adds the
    current month's reading (the District's method stated) to every well, and wells only it lists get a one-reading
    series. Coordinates come from the sheets' own GPS where printed, else from TWDB's GWDB by state well number, and the
    row says which. Well names and locations (ranch and family names) and the District's PIN are dropped."""
    hist, hcounts = hgcd_history_sheets()
    monthly, mmeta = hgcd_monthly_table()
    from_gwdb = 0
    gwdb = {}
    try:
        import pyarrow.parquet as pq
        t = pq.read_table(os.path.join(ROOT, "data", "gwdb", "wells.parquet"), columns=["well", "lat", "lon", "land_elev_ft"])
        gwdb = {r["well"]: r for r in t.to_pylist()}
    except Exception:  # noqa: BLE001
        gwdb = {}
    wells_out = []
    at_surface = elevation_disagreements = 0
    all_swn = sorted(set(hist) | {r["swn"] for r in monthly})
    monthly_by = {r["swn"]: r for r in monthly}
    years_all = []
    for swn in all_swn:
        h = hist.get(swn) or {}
        mrow = monthly_by.get(swn)
        elev = h.get("elevation_ft") or (mrow["elevation_ft"] if mrow else None)
        series = {}
        by_year: dict[int, list[dict]] = {}
        for (y, mo), r in sorted((h.get("monthly") or {}).items()):
            if elev and r["level_ft_msl"] >= elev:
                at_surface += 1  # a level at or above the sheet's own surface elevation is a mistyped cell, not a reading
                continue
            by_year.setdefault(y, []).append(r)
        for y, rs in sorted(by_year.items()):
            lv = sorted(r["level_ft_msl"] for r in rs)
            med = lv[len(lv) // 2] if len(lv) % 2 else round((lv[len(lv) // 2 - 1] + lv[len(lv) // 2]) / 2, 2)
            series[y] = {"year": y, "depth_to_water_ft": round(elev - med, 2) if elev else None, "level_ft_msl": med, "readings": len(rs),
                         "first": f"{y}-{rs[0]['month']:02d}", "last": f"{y}-{rs[-1]['month']:02d}", "saturated_thickness_ft": None,
                         "method": "the District's monthly measurement (method not stated on the history sheet)", "water_use": None, "remark": None}
        if mrow:
            y = int(mrow["date"][:4])
            if y not in series:
                row = {"year": y, "depth_to_water_ft": mrow["depth_to_water_ft"], "level_ft_msl": mrow["level_ft_msl"], "readings": 1, "first": mrow["date"][:7], "last": mrow["date"][:7],
                       "saturated_thickness_ft": None, "method": mrow["method"], "water_use": None, "remark": None, "source": "the monthly observation table"}
                if elev and abs(mrow["elevation_ft"] - elev) >= 0.5:
                    # the monthly table's surface elevation differs from the history sheet's for this well; the row keeps the
                    # table's own depth and says which elevation it was printed against
                    row["elevation_ft"] = mrow["elevation_ft"]
                    elevation_disagreements += 1
                series[y] = row
        if not series:
            continue
        lat, lon, coords = h.get("lat"), h.get("lon"), "the District's history sheet (GPS as printed)"
        if lat is None and swn in gwdb and gwdb[swn].get("lat") is not None:
            lat, lon, coords = gwdb[swn]["lat"], gwdb[swn]["lon"], "TWDB GWDB, by state well number"
            from_gwdb += 1
        aq = h.get("sheet") or (mrow["aquifer"] if mrow else None)  # the sheet's aquifer (Edwards / Middle Trinity), else the monthly table's letter
        wells_out.append({"district": HGCD, "state_well_number": swn if re.fullmatch(r"\d{7}", swn) else None, "county": "Kerr", "aquifer": aq, "aquifer_code": h.get("aquifer_code"), "lat": lat, "lon": lon,
                          "history_sheets": h.get("sheets") or None,
                          "altitude_ft": elev, "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": h.get("well_depth_ft"),
                          "coordinates": coords if lat is not None else "none printed and none in the GWDB",
                          "precinct": mrow["precinct"] if mrow else None, "series": [series[y] for y in sorted(series)],
                          "series_kind": "median of the District's monthly static levels (history sheet), depth from the sheet's surface elevation; the current month from the monthly table"})
        years_all.extend(series)
    meta = {"service": f"{HGCD_PAGE} → the Edwards, Middle Trinity and Lower Trinity monitor-well history sheets and the monthly observation table (PDF)", "sheets": hcounts, "monthly_table": mmeta,
            "wells_on_two_history_sheets": sorted(k for k, h in hist.items() if len(h.get("sheets") or []) > 1),
            "cells_read_by_column": "every attribute and level cell is assigned to the well whose column it sits under (batch 20); an earlier index-based read shifted coordinates, aquifer codes and depths by one well wherever a single cell failed the pattern, and was corrected here",
            "wells": len(wells_out), "wells_with_a_history": sum(1 for w in wells_out if len(w["series"]) > 1 or w["series"][0].get("readings", 1) > 1),
            "wells_from_the_monthly_table_only": sum(1 for w in wells_out if w["state_well_number"] not in hist), "coordinates_from_gwdb": from_gwdb,
            "years": [min(years_all), max(years_all)] if years_all else None, "readings": sum(len(w["series"]) for w in wells_out),
            "monthly_readings_folded": sum(len(h["monthly"]) for h in hist.values()) - at_surface, "levels_at_or_above_the_surface_skipped": at_surface, "wells_whose_monthly_table_elevation_differs_from_the_sheet": elevation_disagreements,
            "public_evidence": "the District's own website (hgcd.org) links the four PDFs from its Water Data page",
            "dropped_fields": ["Well Name", "Monitor Well Name/Location", "HGCD PIN", "Pump in Well"],
            "measurement": "static level in feet above mean sea level as the District prints it; depth to water is the sheet's surface elevation minus the level; a year row is the median of the months read, with the count",
            "county": "Kerr (the District is Kerr County)"}
    return wells_out, meta


# ---------------------------------------------------------------- Brazos Valley GCD: its own water-level files, from its website's file browser
BVGCD = "Brazos Valley Groundwater Conservation District"
BVGCD_FILES = "https://brazosvalleygcd.org/files/"
BVGCD_RAW = os.path.join(ROOT, "data", "water", "raw", "bvgcd")
BVGCD_XLSX = {"id": "13252", "name": "Water-Level-Measurements-All-Aquifers-September-1-2020-November-5-2021.xlsx",
              "category": "199: Water Levels Measurements | All Aquifers | September 1, 2020 - November 4, 2021"}
# the file browser's per-aquifer zips of the District's dashboard screenshots, one screenshot per monitoring well
BVGCD_ZIPS = {
    "14861": (2022, "Brazos River Alluvium", "235: Static Water Level Measurements | 2022"), "14860": (2022, "Yegua-Jackson", "235"), "14859": (2022, "Sparta", "235"),
    "14858": (2022, "Queen City", "235"), "14857": (2022, "Carrizo", "235"), "14856": (2022, "Calvert Bluff", "235"), "14855": (2022, "Simsboro", "235"), "14854": (2022, "Hooper", "235"),
    "17326": (2023, "Yegua-Jackson", "302: 2023 Static Water Level Measurements"), "17325": (2023, "Sparta", "302"), "17324": (2023, "Queen City", "302"), "17323": (2023, "Carrizo", "302"),
    "17322": (2023, "Calvert Bluff", "302"), "17321": (2023, "Simsboro", "302"), "17320": (2023, "Hooper", "302"), "17319": (2023, "Brazos River Alluvium", "302"),
    "20728": (2024, "Simsboro", "352: 2024 Static Water Level Measurements"), "20714": (2024, "Sparta", "352"), "20659": (2024, "Carrizo", "352"), "20657": (2024, "Calvert Bluff", "352"),
    "20648": (2024, "Queen City", "352"), "20647": (2024, "Yegua-Jackson", "352"), "20646": (2024, "Brazos River Alluvium", "352"), "20645": (2024, "Hooper", "352"),
    "24898": (2025, "Brazos River Alluvium", "388: 2025 Monitoring Well Water Level Measurements by Aquifer"), "24897": (2025, "Hooper", "388"), "24896": (2025, "Simsboro", "388"),
    "24895": (2025, "Calvert Bluff", "388"), "24893": (2025, "Carrizo", "388"), "24892": (2025, "Queen City", "388"), "24891": (2025, "Sparta", "388"), "24890": (2025, "Yegua-Jackson", "388"),
}
BVGCD_METHODS = {"e-line": "electric line", "e line": "electric line", "steel tape": "steel tape", "air line": "air line", "airline": "air line", "sonic": "sonic",
                 "unknown": "unknown (as the District's dashboard prints it)", "pressure transducer": "pressure transducer", "transducer": "pressure transducer"}
_BV_WELL = re.compile(r"Water Levels for Well:?\s*([A-Z]{2,5}\s?-?\s?\d{1,5})")
_BV_STATUS = r"(Static(?:\s*<\s*24\s*hrs)?|Pumping[^\d\n]{0,20}?|Recently Pumped|Recovering|Unknown)"
_BV_R22 = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s+(.+?)\s+" + _BV_STATUS + r"\s+([\d.,]+)\s+(true|false)\b", re.I)
_BV_R24 = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s+([\d.,]+)\s+(Air ?Line|E[- ]Line|Steel Tape|Sonic|Pressure Transducer|Transducer|Unknown|Other\S*)\s+(.+?)\s+" + _BV_STATUS + r"\s*$", re.I)


def _bv_fetch(file_id: str, name: str) -> str:
    """The file browser's download route, cached under data/water/raw/bvgcd (gitignored)."""
    os.makedirs(BVGCD_RAW, exist_ok=True)
    p = os.path.join(BVGCD_RAW, f"{file_id}_{name}")
    if not os.path.exists(p):
        blob = _get(f"{BVGCD_FILES}?upf=dl&id={file_id}")
        with open(p + ".tmp", "wb") as fh:
            fh.write(blob)
        os.replace(p + ".tmp", p)
    return p


def _bv_method(word: str) -> str:
    w = (word or "").strip().lower()
    return BVGCD_METHODS.get(w, w or "not stated")


def _bv_source_class(text: str) -> str:
    """'BVGCD Staff - <name>' → the District's staff; anything else → as printed minus any name. Staff names are dropped."""
    t = (text or "").strip()
    if re.search(r"BVGCD", t, re.I):
        return "the District's staff"
    if re.search(r"Other", t, re.I):
        return "other (as the dashboard prints it)"
    return re.sub(r"\s*-\s*.*$", "", t) or "not stated"


def bvgcd_ocr_text(image_path: str) -> str:
    """The title band and the table band of one dashboard screenshot, through tesseract at twice the pixels; a PDF is
    rasterised first. Cached beside the image as .ocr.txt so a rebuild does not re-read 785 images."""
    import subprocess
    import tempfile
    cache = image_path + ".ocr.txt"
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as fh:
            return fh.read()
    from PIL import Image  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as td:
        src = image_path
        if image_path.lower().endswith(".pdf"):
            subprocess.run(["pdftoppm", "-r", "150", "-png", "-singlefile", image_path, os.path.join(td, "p")], check=True)
            src = os.path.join(td, "p.png")
        im = Image.open(src).convert("L")
        w, h = im.size
        out = []
        for i, (y0, y1) in enumerate(((0, int(h * 0.12)), (int(h * 0.42), h))):
            crop = im.crop((0, y0, w, y1))
            crop = crop.resize((crop.size[0] * 2, crop.size[1] * 2), getattr(Image, "LANCZOS", 1))
            p = os.path.join(td, f"c{i}.png")
            crop.save(p)
            out.append(subprocess.run(["tesseract", p, "-", "--psm", "6"], capture_output=True, text=True).stdout)
    text = out[0] + "\n----\n" + out[1]
    with open(cache, "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


def bvgcd_title_deeper(image_path: str) -> str | None:
    """A capture of the whole screen puts the dashboard's title below the browser's own chrome: the top 40% of the image
    is read for it, cached apart from the two-band text."""
    import subprocess
    import tempfile
    cache = image_path + ".ocr_head40.txt"
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as fh:
            text = fh.read()
    else:
        from PIL import Image  # noqa: PLC0415
        im = Image.open(image_path).convert("L")
        w, h = im.size
        crop = im.crop((0, 0, w, int(h * 0.4)))
        crop = crop.resize((crop.size[0] * 2, crop.size[1] * 2), getattr(Image, "LANCZOS", 1))
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "c.png")
            crop.save(p)
            text = subprocess.run(["tesseract", p, "-", "--psm", "6"], capture_output=True, text=True).stdout
        with open(cache, "w", encoding="utf-8") as fh:
            fh.write(text)
    m = _BV_WELL.search(text.replace("\n", " "))
    return re.sub(r"\s", "", m.group(1)) if m else None


def bvgcd_parse_screenshot(text: str) -> tuple[str | None, list[dict], str | None]:
    """(the District's well id from the title, the table rows, the pager line if the table is paginated). Two layouts:
    the 2022–2023 dashboard (date, method + source, pumping status, depth, half-mile flag) and the 2024–2025 one (date,
    depth, method, source, pumping status)."""
    head, _, body = text.partition("\n----\n")
    m = _BV_WELL.search(head.replace("\n", " ")) or _BV_WELL.search(body.replace("\n", " "))
    wid = re.sub(r"\s", "", m.group(1)) if m else None
    rows = []
    for l in body.splitlines():
        l = l.strip()
        m = _BV_R24.search(l)
        if m:
            d, depth, method, src, status = m.groups()
            rows.append({"date": d, "depth": depth, "method": _bv_method(method), "source": _bv_source_class(src), "status": re.sub(r"\s+", " ", status).strip(), "layout": "2024"})
            continue
        m = _BV_R22.search(l)
        if m:
            d, ms, status, depth, half = m.groups()
            mm = re.match(r"(Air ?Line|E[- ]Line|Steel Tape|Sonic|Pressure Transducer|Transducer|Unknown)\s*(.*)$", ms, re.I)
            rows.append({"date": d, "depth": depth, "method": _bv_method(mm.group(1)) if mm else "not stated", "source": _bv_source_class(mm.group(2) if mm else ms),
                         "status": re.sub(r"\s+", " ", status).strip(), "half_mile_wells_exist": half.lower() == "true", "layout": "2022"})
    pager = re.findall(r"(?m)^\s*((?:\d\s+){1,6}\d)\s*$", body)
    return wid, rows, (pager[-1] if pager else None)


def _bv_date(s: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s.strip())
    if not m or not (1 <= int(m.group(1)) <= 12 and 1 <= int(m.group(2)) <= 31 and 1990 <= int(m.group(3)) <= _dt.date.today().year):
        return None
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"


def bvgcd_workbook() -> tuple[list[dict], dict]:
    """The District's 2020–21 workbook: one row per measurement (measurer's name, the owner's name and the well's name
    dropped at the row; the District's permit id kept only to join the screenshots, never written)."""
    import openpyxl  # noqa: PLC0415
    p = _bv_fetch(BVGCD_XLSX["id"], BVGCD_XLSX["name"])
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(h).strip() if h is not None else "" for h in rows[0]]
    need = {"Mrmt Date", "Permit #", "Aquifer", "County", "Monitoring", "Water Level Depth"}
    if not need <= set(hdr):
        raise SystemExit(f"workbook columns changed: {hdr}")
    out, skipped = [], 0
    for r in rows[1:]:
        d = dict(zip(hdr, r))
        if not d.get("Permit #") or d.get("Water Level Depth") in (None, ""):
            skipped += 1
            continue
        raw_when = d["Mrmt Date"]
        when = raw_when.date().isoformat() if isinstance(raw_when, _dt.datetime) else raw_when.isoformat() if isinstance(raw_when, _dt.date) else _bv_date(str(raw_when)[:10].replace("-", "/"))
        try:
            depth = float(str(d["Water Level Depth"]))
        except (TypeError, ValueError):
            skipped += 1
            continue
        out.append({"wid": str(d["Permit #"]).strip(), "date": when, "depth": depth, "aquifer": str(d["Aquifer"]).strip(), "county": str(d["County"]).strip(),
                    "monitoring": str(d["Monitoring"]).strip()})
    import hashlib  # noqa: PLC0415
    with open(p, "rb") as fh:
        blob = fh.read()
    meta = {"file": BVGCD_XLSX["name"], "url": f"{BVGCD_FILES}?upf=dl&id={BVGCD_XLSX['id']}", "category": BVGCD_XLSX["category"], "bytes": len(blob),
            "sha256": hashlib.sha256(blob).hexdigest(), "rows": len(out), "rows_skipped": skipped, "columns_as_published": hdr,
            "dropped_at_the_row": ["Name (the measurer)", "Company (the owner)", "Well Name", "Permit # (kept only to join the screenshots; never written)"]}
    return out, meta


def bvgcd() -> tuple[list[dict], dict]:
    """The District's own water-level publications, from the file browser on its website: the 2020–21 measurements
    workbook (628 rows) and the 2022–2025 zips of dashboard screenshots, one per monitoring well, whose measurement table
    is read by OCR — every OCR'd row that the workbook also holds is checked against it, and the agreement rate is on the
    record. The District publishes NO POSITION for these wells: county from the workbook, aquifer from the workbook or
    the folder the District filed the screenshot under. A dashboard table shows one page (about ten rows); a paginated
    table's later pages are not in the screenshot, and the record says so."""
    wrows, wmeta = bvgcd_workbook()
    readings: dict[tuple[str, str], dict] = {}
    wells: dict[str, dict] = {}
    for r in wrows:
        w = wells.setdefault(r["wid"], {"county": None, "aquifer": None, "aquifer_from": None, "monitoring": None, "files": []})
        w["county"] = w["county"] or r["county"]
        w["aquifer"] = w["aquifer"] or r["aquifer"]
        w["aquifer_from"] = w["aquifer_from"] or "the District's workbook"
        w["monitoring"] = w["monitoring"] or r["monitoring"]
        readings.setdefault((r["wid"], r["date"]), {"depth": r["depth"], "origin": "workbook", "method": None, "status": None, "source": None})
    c: dict = {"screenshots": 0, "screenshots_without_a_well_id": 0, "screenshots_without_a_row": 0, "screenshots_paginated": 0, "ocr_rows": 0,
                            "ocr_rows_with_an_unreadable_date": 0, "ocr_rows_agreeing_with_the_workbook": 0, "ocr_rows_disagreeing_with_the_workbook": [],
                            "ocr_depths_without_a_decimal_point": 0, "resolved_by_the_workbook": 0, "resolved_by_the_well's_own_range": 0, "dropped_unresolved": 0,
                            "duplicate_ocr_rows_identical": 0, "duplicate_ocr_rows_conflicting": [], "zips": {}}
    import zipfile  # noqa: PLC0415
    import hashlib  # noqa: PLC0415
    for zid, (year, aquifer, cat) in BVGCD_ZIPS.items():
        zp = _bv_fetch(zid, f"{year}_{aquifer.replace(' ', '_')}.zip")
        xdir = os.path.join(BVGCD_RAW, f"x_{zid}")
        if not os.path.isdir(xdir):
            with zipfile.ZipFile(zp) as z:
                z.extractall(xdir)
        with open(zp, "rb") as fh:
            zb = fh.read()
        files = sorted(p for p in (os.path.join(dp, f) for dp, _, fs in os.walk(xdir) for f in fs) if p.lower().endswith((".png", ".jpg", ".jpeg", ".pdf")))
        zc = {"year": year, "aquifer": aquifer, "category": cat, "bytes": len(zb), "sha256": hashlib.sha256(zb).hexdigest(), "images": len(files), "wells": 0, "rows": 0}
        for f in files:
            c["screenshots"] += 1
            wid, rows, pager = bvgcd_parse_screenshot(bvgcd_ocr_text(f))
            if not wid and not f.lower().endswith(".pdf"):
                wid = bvgcd_title_deeper(f)
                if wid:
                    c["well_id_taken_from_a_deeper_title_band"] = c.get("well_id_taken_from_a_deeper_title_band", 0) + 1
            if not wid:
                fm = re.search(r"([A-Z]{2,5}-\d{1,5})", os.path.basename(f))
                if fm:
                    wid = fm.group(1)
                    c["well_id_taken_from_the_file_name"] = c.get("well_id_taken_from_the_file_name", 0) + 1
            if not wid:
                c["screenshots_without_a_well_id"] += 1
                continue
            w = wells.setdefault(wid, {"county": None, "aquifer": None, "aquifer_from": None, "monitoring": None, "files": []})
            if w["aquifer"] is None:
                w["aquifer"], w["aquifer_from"] = aquifer, "the folder the District filed the screenshot under"
            w["files"].append({"zip": zid, "year": year, "rows_visible": len(rows), "paginated": bool(pager)})
            zc["wells"] += 1
            if pager:
                c["screenshots_paginated"] += 1
            if not rows:
                c["screenshots_without_a_row"] += 1
            for r in rows:
                c["ocr_rows"] += 1
                when = _bv_date(r["date"])
                if not when:
                    c["ocr_rows_with_an_unreadable_date"] += 1
                    continue
                raw = r["depth"].replace(",", "")
                held = readings.get((wid, when))
                if "." in raw:
                    depth = _num(raw)
                    if depth is None:
                        continue
                else:
                    c["ocr_depths_without_a_decimal_point"] += 1
                    if held and held["origin"] == "workbook":
                        depth = held["depth"]
                        c["resolved_by_the_workbook"] += 1
                    else:
                        others = [v["depth"] for (k, _), v in readings.items() if k == wid and v.get("depth") is not None]
                        cands = [float(raw) / 100, float(raw) / 10, float(raw)] if raw.isdigit() else []
                        fit = [x for x in cands if others and min(others) * 0.5 <= x <= max(others) * 1.5] if others else []
                        if len(fit) == 1:
                            depth = fit[0]
                            c["resolved_by_the_well's_own_range"] += 1
                        else:
                            c["dropped_unresolved"] += 1
                            continue
                zc["rows"] += 1
                if held:
                    if held["origin"] == "workbook":
                        if abs(held["depth"] - depth) < 0.005:
                            c["ocr_rows_agreeing_with_the_workbook"] += 1
                        else:
                            c["ocr_rows_disagreeing_with_the_workbook"].append({"date": when, "workbook_ft": held["depth"], "ocr_ft": depth, "zip": zid})
                        for k in ("method", "status", "source"):
                            held[k] = held[k] or r.get(k)
                    elif abs(held["depth"] - depth) < 0.005:
                        c["duplicate_ocr_rows_identical"] += 1
                    else:
                        # two screenshots read the same well-date differently (an OCR slip in one of them): the value nearer the
                        # median of the well's OTHER readings is kept, the pair recorded
                        others = sorted(v["depth"] for (k, dd), v in readings.items() if k == wid and dd != when)
                        med = others[len(others) // 2] if others else None
                        keep = held["depth"] if med is None or abs(held["depth"] - med) <= abs(depth - med) else depth
                        c["duplicate_ocr_rows_conflicting"].append({"date": when, "first_ft": held["depth"], "later_ft": depth, "kept_ft": keep, "zip": zid})
                        held["depth"] = keep
                    continue
                readings[(wid, when)] = {"depth": depth, "origin": f"dashboard screenshot ({year} file)", "method": r.get("method"), "status": r.get("status"), "source": r.get("source")}
        c["zips"][zid] = zc
    # the wells, under opaque keys ordered by the District's id (the id itself is never written)
    wells_out = []
    years_all: list[int] = []
    for n, wid in enumerate(sorted(wells), 1):
        w = wells[wid]
        rs = sorted(((d, v) for (k, d), v in readings.items() if k == wid), key=lambda x: x[0])
        if not rs:
            continue
        by_year: dict[int, list] = {}
        for d, v in rs:
            by_year.setdefault(int(d[:4]), []).append((d, v))
        series = []
        for y, lst in sorted(by_year.items()):
            lv = sorted(v["depth"] for _, v in lst)
            med = lv[len(lv) // 2] if len(lv) % 2 else round((lv[len(lv) // 2 - 1] + lv[len(lv) // 2]) / 2, 2)
            methods = sorted({v["method"] for _, v in lst if v.get("method")})
            series.append({"year": y, "depth_to_water_ft": med, "level_ft_msl": None, "readings": len(lst), "first": lst[0][0], "last": lst[-1][0], "saturated_thickness_ft": None,
                           "method": ", ".join(methods) if methods else "not stated (the workbook prints no method)", "water_use": None, "remark": None})
        years_all.extend(by_year)
        wells_out.append({"district": BVGCD, "state_well_number": None, "key": f"bvgcd-{n:03d}", "id_class_as_the_district_prefixes_it": wid.split("-")[0] if "-" in wid else wid[:4],
                          "county": w["county"], "county_from": "the District's workbook" if w["county"] else None,
                          "aquifer": w["aquifer"], "aquifer_from": w["aquifer_from"], "lat": None, "lon": None,
                          "coordinates": "none published — the District's workbook and dashboard screenshots carry no position",
                          "altitude_ft": None, "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "monitoring_as_filed": {"Yes": "monitoring network", "DFC": "DFC monitoring well"}.get(w["monitoring"] or "", w["monitoring"]),
                          "series_kind": "field readings", "series": series,
                          "measurements": [{"date": d, "depth_to_water_ft": v["depth"], "method": v.get("method"), "pumping_status": v.get("status"), "measured_by": v.get("source"), "from": v["origin"]} for d, v in rs],
                          "screenshots": w["files"] or None})
    counties = sorted({w["county"] for w in wells_out if w["county"]})
    meta = {"service": f"{BVGCD_FILES} → the District's own file browser: the 2020–21 measurements workbook and the 2022–2025 per-aquifer zips of dashboard screenshots",
            "workbook": wmeta, "screenshots": {k: v for k, v in c.items()},
            "wells": len(wells_out), "wells_in_the_workbook": sum(1 for w in wells_out if w["county"]), "wells_only_in_screenshots": sum(1 for w in wells_out if not w["county"]),
            "wells_dfc_monitoring": sum(1 for w in wells_out if w["monitoring_as_filed"] == "DFC monitoring well"),
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out),
            "years": [min(years_all), max(years_all)] if years_all else None, "counties": counties,
            "by_aquifer": {a: sum(1 for w in wells_out if w["aquifer"] == a) for a in sorted({w["aquifer"] for w in wells_out if w["aquifer"]})},
            "positions": "none — the District publishes no coordinates for these wells; the rows reach a parcel only through the county roll-up",
            "public_evidence": "the District's own website (brazosvalleygcd.org) serves the files from its File Browser; read without login",
            "dropped_fields": ["Name (the measurer)", "Company (the owner)", "Well Name", "Permit # / the dashboard's well id (an opaque key stands in)", "staff names in Measurement Source (the class is kept)"],
            "measurement": "depth to water in feet as the District files it ('Water Level Depth' in the workbook; 'Final Depth to Water Feet' / 'Depth to Water (ft)' on the dashboard); a year row is the median of the year's dated readings with the count; every dated reading is kept under measurements",
            "ocr": "the dashboard tables are read by tesseract from the District's screenshots; every OCR'd row the workbook also holds is checked against it (see screenshots.ocr_rows_agreeing_with_the_workbook); a depth OCR'd without its decimal point is resolved by the workbook or by the well's own range, else dropped and counted; a paginated table's later pages are not in the screenshot"}
    return wells_out, meta


# ---------------------------------------------------------------- Coastal Plains GCD: its monitor-well report, from its own Well Data page
CPGCD = "Coastal Plains Groundwater Conservation District"
CPGCD_PAGE = "https://coastalplainsgcd.com/well-data/"
CPGCD_MW = "https://coastalplainsgcd.com/wp-content/uploads/2025/04/monitor-wells-02-2025.pdf"
CPGCD_LINK_TEXT = "View the Monitor Well Report"
_CP_DATE = re.compile(r"\d{1,2}/+\d{1,2}/+\d{2,4}")
_CP_HEAD = re.compile(r"^(?P<name>[A-Z][A-Za-z0-9#' .]{2,40}?)(?:\s{2,}(?P<casing>\d{1,2})(?:\s+(?P<depth>\d{2,4})(?:\s+(?P<slot>\d+-\d+))?)?)?(?=\s{2,}|\s*$)")


def cpgcd_parse_report(text: str) -> tuple[list[dict], dict]:
    """The District's 'Coastal Plains GCD Monitor Wells' report: a block per well — a report number line ('#1'), a name line
    carrying casing (in), depth (ft) and slotting, two (deg)(min)(sec) lines, a well-grid line, an SWN on one — and, under
    it, dates lines each followed by a values line, the value under its date matched BY COLUMN (a blank cell is a month
    with no reading). A page break does not end a well and a well can start mid-page. The well's name (an owner's, a
    company's or a place's) and any gate code are dropped at the block; the District's own report number is kept."""
    lines = text.replace("\f", "\n").split("\n")
    wells: list[dict] = []
    c = {"blocks": 0, "gate_codes_dropped": 0, "dates_without_a_value_under_them": 0, "dates_unreadable": 0, "values_read": 0, "duplicate_dates_conflicting_first_kept": 0}
    cur: dict | None = None

    def newwell(name):
        nonlocal cur
        cur = {"name": name, "report_number": None, "casing_in": None, "well_depth_ft": None, "slotting_ft": None, "lat": None, "lon": None, "grid": None, "swn": None, "readings": {}}
        wells.append(cur)
        c["blocks"] += 1

    for i, l in enumerate(lines):
        if re.match(r"^#\d+\b", l):
            newwell(None)
            assert cur is not None
            cur["report_number"] = int(re.match(r"^#(\d+)", l).group(1))  # type: ignore[union-attr]
        hm = _CP_HEAD.match(l)
        if l and not l.startswith((" ", "#")) and hm and "Coastal Plains" not in l and l.strip() != "Name" and not re.match(r"^\d", l):
            if cur is not None and cur["name"] is None:
                cur["name"] = hm.group("name").strip()
            else:
                newwell(hm.group("name").strip())
            assert cur is not None
            if hm.group("casing"):
                cur["casing_in"] = int(hm.group("casing"))
            if hm.group("depth"):
                cur["well_depth_ft"] = int(hm.group("depth"))
            cur["slotting_ft"] = hm.group("slot")
        if cur is None:
            continue
        cm = re.match(r"^\s*(\d+)\(deg\)\s+(\d+)\(min\)\s+([\d.]+)\(sec\)", l)
        if cm:
            v = round(_dms(cm.group(1), cm.group(2), cm.group(3)), 6)
            if cur["lat"] is None:
                cur["lat"] = v
            elif cur["lon"] is None:
                cur["lon"] = -v
        g = re.search(r"Well Grid:\s*([\d-]+)", l)
        if g:
            cur["grid"] = g.group(1)
        sw = re.search(r"SWN\s*-\s*(\d{7})", l)
        if sw:
            cur["swn"] = sw.group(1)
        if re.search(r"Gate Code", l, re.I):
            c["gate_codes_dropped"] += 1
        dates = [(m.group(0), (m.start() + m.end()) / 2) for m in _CP_DATE.finditer(l)]
        if not dates:
            continue
        j = i + 1
        while j < len(lines) and not re.search(r"\d", lines[j]):
            j += 1
        vals = [(m.group(0), (m.start() + m.end()) / 2) for m in re.finditer(r"(?<![\d/(])-?\d+(?:\.\d+)?(?![\d/(])", lines[j])] if j < len(lines) else []
        vals = [v for v in vals if not _CP_DATE.match(v[0])]
        for d, x in dates:
            near = [v for v in vals if abs(v[1] - x) <= 7]
            if len(near) != 1:
                c["dates_without_a_value_under_them"] += 1
                continue
            p = re.sub(r"/+", "/", d).split("/")
            try:
                mo, dy, y = int(p[0]), int(p[1]), int(p[2])
            except ValueError:
                c["dates_unreadable"] += 1
                continue
            y = y + 2000 if y < 100 else y
            if not (1 <= mo <= 12 and 1 <= dy <= 31 and 1990 <= y <= _dt.date.today().year):
                c["dates_unreadable"] += 1
                continue
            key = f"{y:04d}-{mo:02d}-{dy:02d}"
            v = float(near[0][0])
            if key in cur["readings"] and cur["readings"][key] != v:
                c["duplicate_dates_conflicting_first_kept"] += 1
                continue
            cur["readings"][key] = v
            c["values_read"] += 1
    wells = [w for w in wells if w["readings"]]
    return wells, c


def cpgcd() -> tuple[list[dict], dict]:
    """Coastal Plains GCD's own monitor-well report (February 2025), the PDF its Well Data page links: monthly depth to
    water at its monitor wells since 2005, with position, casing, depth and slotting as the report prints them. County by
    point in the county polygons; a well the report prints no position for has none."""
    import hashlib  # noqa: PLC0415
    blob = _get(CPGCD_MW)
    import subprocess  # noqa: PLC0415
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "doc.pdf")
        with open(p, "wb") as fh:
            fh.write(blob)
        text = subprocess.run(["pdftotext", "-layout", p, "-"], check=True, capture_output=True, text=True, errors="replace").stdout
        try:
            pages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", p], capture_output=True, text=True).stdout).group(1))  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001
            pages = None
    wells, counts = cpgcd_parse_report(text)
    cs = None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from build_water_county_coverage import Counties  # noqa: PLC0415
        cs = Counties()
    except Exception:  # noqa: BLE001
        cs = None
    wells_out = []
    years_all: list[int] = []
    for n, w in enumerate(wells, 1):
        by_year: dict[int, list] = {}
        for d, v in sorted(w["readings"].items()):
            by_year.setdefault(int(d[:4]), []).append((d, v))
        series = []
        for y, lst in sorted(by_year.items()):
            lv = sorted(v for _, v in lst)
            med = lv[len(lv) // 2] if len(lv) % 2 else round((lv[len(lv) // 2 - 1] + lv[len(lv) // 2]) / 2, 2)
            series.append({"year": y, "depth_to_water_ft": med, "level_ft_msl": None, "readings": len(lst), "first": lst[0][0], "last": lst[-1][0], "saturated_thickness_ft": None,
                           "method": "the District's monthly measurement (method not stated on the report)", "water_use": None, "remark": None})
        years_all.extend(by_year)
        county = cs.at(w["lat"], w["lon"]) if cs and w["lat"] is not None and w["lon"] is not None else None
        wells_out.append({"district": CPGCD, "state_well_number": w["swn"], "key": f"cpgcd-{n:02d}", "report_number": w["report_number"],
                          "label": f"#{w['report_number']} in the District's report" if w["report_number"] else "(a well the District's report lists without a number)",
                          "county": county, "county_from": "the county polygon the report's own position falls in" if county else None,
                          "aquifer": "Gulf Coast", "aquifer_from": "the District's whole area lies over the Gulf Coast Aquifer (the report names no formation)",
                          "lat": w["lat"], "lon": w["lon"], "coordinates": "the District's report (degrees, minutes, seconds as printed)" if w["lat"] is not None else "none printed",
                          "altitude_ft": None, "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": w["well_depth_ft"],
                          "casing_in": w["casing_in"], "slotting_ft": w["slotting_ft"], "twdb_grid": w["grid"],
                          "series_kind": "median of the District's monthly readings (its monitor-well report prints depth to water directly)", "series": series,
                          "measurements": [{"date": d, "depth_to_water_ft": v} for d, v in sorted(w["readings"].items())]})
    meta = {"service": f"{CPGCD_PAGE} → '{CPGCD_LINK_TEXT}' ({CPGCD_MW})",
            "document": {"url": CPGCD_MW, "link_text": CPGCD_LINK_TEXT, "linked_from": CPGCD_PAGE, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "pages": pages, "read_with": "pdftotext -layout"},
            "parse": counts, "wells": len(wells_out), "wells_with_a_position": sum(1 for w in wells_out if w["lat"] is not None),
            "wells_with_a_state_well_number": sum(1 for w in wells_out if w["state_well_number"]), "wells_numbered_by_the_report": sum(1 for w in wells_out if w["report_number"]),
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out),
            "years": [min(years_all), max(years_all)] if years_all else None, "counties": sorted({w["county"] for w in wells_out if w["county"]}),
            "public_evidence": f"the District's own website (coastalplainsgcd.com) links the report from its Well Data page as '{CPGCD_LINK_TEXT}'; read without login",
            "dropped_fields": ["the well's name (an owner's, a company's or a place's)", "Gate Code"],
            "measurement": "depth to water in feet as the report prints it, one value a month (a blank cell is a month with no reading); a year row is the median of the year's readings with the count; every dated reading is kept under measurements",
            "county": "by point in the county polygons from the report's own coordinates; the District is Matagorda County by its boundary"}
    return wells_out, meta


# ---------------------------------------------------------------- Clearwater UWCD (Bell County): the monitor-well tables in its own annual report
CUWCD = "Clearwater Underground Water Conservation District"
CUWCD_PAGE = "https://cuwcd.org/public-records/annual-reports/"
CUWCD_REPORT = {"label": "FY 2025 Annual Report", "url": "https://cuwcd.org/wp-content/uploads/2026/04/Annual-Report-website.pdf",
                "sha256_when_first_read": "45f7f817f453e6b9df77fe0769de587c87cf0bcc1fef5c4157c361dccf3f9df0", "pages_when_first_read": 184}
CUWCD_RAW = os.path.join(ROOT, "data", "water", "raw", "cuwcd")
CUWCD_TABLES = {"Edwards BFZ Monitor Wells": "Edwards (BFZ)", "Upper Trinity Monitor Wells": "Upper Trinity", "Middle Trinity Monitor Wells": "Middle Trinity", "Lower Trinity Monitor Wells": "Lower Trinity"}
_CU_SWN = re.compile(r"\d{2}-\d{2}-\d{3}")
_CU_DATE = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+\d{1,2}:\d{2})?")
_CU_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def cuwcd_document() -> tuple[str, str, dict]:
    """The report's layout text and, for the Appendix O pages, pdftotext's word boxes (-bbox: every word with its x/y
    extent in PDF points), both cached under CUWCD_RAW beside the PDF with its size and hash. The word boxes are what the
    parser reads: in the layout text the wide tables' columns drift on some pages, in PDF points they do not."""
    import hashlib  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    os.makedirs(CUWCD_RAW, exist_ok=True)
    pdf = os.path.join(CUWCD_RAW, "annual_report_fy2025.pdf")
    txt, bbox = pdf[:-4] + ".txt", pdf[:-4] + ".appendix_o.bbox.html"
    if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
        blob = _get(CUWCD_REPORT["url"])
        with open(pdf + ".part", "wb") as fh:
            fh.write(blob)
        os.replace(pdf + ".part", pdf)
    with open(pdf, "rb") as fh:
        blob = fh.read()
    if not os.path.exists(txt):
        subprocess.run(["pdftotext", "-layout", pdf, txt], check=True, timeout=600)
    with open(txt, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    pages = text.split("\f")
    first = next((k + 1 for k, pg in enumerate(pages) if "Edwards BFZ Monitor Wells" in pg), None)
    last = next((k for k, pg in enumerate(pages) if re.search(r"^\s*Appendix P\s*$", pg, re.M)), None)
    if first is None or last is None or last < first:
        raise RuntimeError(f"Appendix O's pages not found in the report's text (first={first}, last={last})")
    if not os.path.exists(bbox):
        subprocess.run(["pdftotext", "-f", str(first), "-l", str(last), "-bbox", pdf, bbox], check=True, timeout=600)
    with open(bbox, encoding="utf-8") as fh:
        boxes = fh.read()
    doc = {**CUWCD_REPORT, "linked_from": CUWCD_PAGE, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "pages": len(pages) - (1 if not pages[-1].strip() else 0),
           "appendix_o_pages": [first, last], "read_with": "pdftotext -layout (to find the pages) and pdftotext -bbox over them (the words the parser reads)",
           "same_document_as_first_read": hashlib.sha256(blob).hexdigest() == CUWCD_REPORT["sha256_when_first_read"]}
    return text, boxes, doc


_CU_WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
_CU_PAGE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', re.S)
_CU_SWN_WORD = re.compile(r"^\d{2}-\d{2}-\d{3}$")
_CU_DNO_WORD = re.compile(r"^[A-Z]{1,2}\d?-\d{2}-\d{3}[A-Z]{0,2}$")
_CU_DATE_WORD = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_CU_NUM_WORD = re.compile(r"^-?\d+\.\d+$")
CUWCD_COLUMN_SHARE = 0.45             # a value stands on a column when the nearest header cell is within this share of the table's column pitch and the next cell is at least twice as far …
CUWCD_ON_CELL_PT = 6.0                # … or when it is within this many PDF points of the cell outright
CUWCD_PAGE_ACCEPT = 0.98              # a page is read only when at least this share of its values stand on a cell; every page read stands at 100%, and the pages refused stand at 70% or less


def _median(xs: list[float]) -> float:
    ys = sorted(xs)
    n = len(ys)
    return ys[n // 2] if n % 2 else (ys[n // 2 - 1] + ys[n // 2]) / 2


def _cu_stands(c: float, grid: list[dict], reach: float) -> dict | None:
    """The header cell a value at x=c stands on: the nearest cell when it is within CUWCD_ON_CELL_PT, or within reach with
    the next cell at least twice as far; None when the value stands between cells or off the grid."""
    ds = sorted((abs(g["c"] - c), i) for i, g in enumerate(grid))
    d0, i0 = ds[0]
    if d0 <= CUWCD_ON_CELL_PT:
        return grid[i0]
    if d0 <= reach and (len(ds) == 1 or ds[1][0] >= 2 * d0):
        return grid[i0]
    return None


def cuwcd_parse_appendix_o(boxes: str) -> tuple[dict[str, dict], dict]:
    """Appendix O of the District's annual report from pdftotext's word boxes: four tables (Edwards BFZ, Upper, Middle and
    Lower Trinity monitor wells), each a matrix of wells across and dated readings down over several pages, its header
    repeated on every page. Per table the column grid is the 'Highest' row's cells (the District's own summary, one per
    column); the 'State #' row stamps a state well number on the columns that carry one, and a column with none takes a
    state well number only from a District label of the form M-####### (the reader confirms it in the GWDB); any other
    column is keyed by its position. A value stands on a cell when the cell's centre is within 6 PDF points, or within 45%
    of the table's column pitch with the next cell at least twice as far. EACH PAGE IS JUDGED ON ITS OWN: a page is read
    only when at least 98% of its values stand on a cell (every page read stands at 100%), and a page whose values stand
    off the grid — the Lower Trinity table's first six pages, laid on a grid displaced from the header — is refused whole
    and listed with its dates and counts, so no value on it is assigned by guesswork; a table none of whose pages stands
    on its header is refused and named. Returns {column key: {"swn", "swn_from_label", "column", "aquifer", "readings":
    {date: depth to water ft}}} and the counts. The report prints a level as NEGATIVE feet (below land surface), so depth
    to water is its negation; a positive level is counted and kept as a negative depth. The 'Well Name' row (owners'
    surnames) is never read."""
    import html as _html  # noqa: PLC0415
    counts = {"pages": 0, "tables": {}, "header_pages": 0, "date_rows": 0, "date_rows_on_refused_pages": 0, "values_read": 0, "values_unassigned": 0, "values_on_refused_pages": 0,
              "duplicate_cells_same_value": 0, "duplicate_cells_conflicting": 0, "values_above_land_surface": 0, "dates_unreadable": 0, "columns_without_a_state_well_number": 0,
              "columns_numbered_from_a_district_label": 0, "name_rows_skipped": 0, "pages_refused": [], "tables_refused": []}
    wells: dict[str, dict] = {}
    per_table: dict[str, dict] = {}
    aquifer = None
    for _pw, _ph, body in _CU_PAGE.findall(boxes):
        counts["pages"] += 1
        words = [(float(a), float(b), float(c), float(d), _html.unescape(t)) for a, b, c, d, t in _CU_WORD.findall(body)]
        ptxt = " ".join(t for *_, t in words)
        for title, aq in CUWCD_TABLES.items():
            if title in ptxt:
                aquifer = aq
        if aquifer is None:
            continue
        tb = per_table.setdefault(aquifer, {"state": [], "labels": [], "summary": [], "pages": []})
        page = {"page": counts["pages"], "rows": []}
        tb["pages"].append(page)
        rows: dict[int, list] = {}
        for x0, y0, x1, y1, t in words:
            rows.setdefault(round((y0 + y1) / 2), []).append((x0, x1, t))
        for y in sorted(rows):
            ws = sorted(rows[y])
            if not ws:
                continue
            first = ws[0][2]
            if first == "State":
                cells = [((x0 + x1) / 2, t) for x0, x1, t in ws if _CU_SWN_WORD.match(t)]
                if len(cells) > len(tb["state"]):
                    tb["state"] = cells
                counts["header_pages"] += 1
            elif first == "CUWCD":
                cells = [((x0 + x1) / 2, t) for x0, x1, t in ws[1:] if t != "#"]
                if len(cells) > len(tb["labels"]):
                    tb["labels"] = cells
            elif first == "Well":
                counts["name_rows_skipped"] += 1
            elif first == "Highest":
                cells = [(x0 + x1) / 2 for x0, x1, t in ws[1:] if _CU_NUM_WORD.match(t)]
                if len(cells) > len(tb["summary"]):
                    tb["summary"] = cells
            elif first == "Lowest":
                continue
            else:
                m = _CU_DATE_WORD.match(first)
                if not m:
                    continue
                mo, dd, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
                try:
                    date = _dt.date(yy, mo, dd).isoformat()
                except ValueError:
                    counts["dates_unreadable"] += 1
                    continue
                page["rows"].append((date, [((x0 + x1) / 2, t) for x0, x1, t in ws[1:] if _CU_NUM_WORD.match(t)]))
    for aq, tb in per_table.items():
        cells = sorted(tb["summary"]) if tb["summary"] else sorted(c for c, _ in tb["state"])
        dated_pages = [p for p in tb["pages"] if p["rows"]]
        if len(cells) < 2 or not dated_pages:
            counts["tables_refused"].append({"table": aq, "why": "no column grid or no dated rows", "pages": len(tb["pages"])})
            continue
        grid = [{"c": c, "swn": None, "from_label": False} for c in cells]
        pitch = min(b["c"] - a["c"] for a, b in zip(grid, grid[1:]))
        reach = CUWCD_COLUMN_SHARE * pitch
        read_pages, refused = [], []
        for p in dated_pages:
            vals = [c for _, v in p["rows"] for c, _ in v]
            share = (sum(1 for c in vals if _cu_stands(c, grid, reach) is not None) / len(vals)) if vals else 1.0
            if share >= CUWCD_PAGE_ACCEPT:
                read_pages.append(p)
            else:
                dates = sorted(d for d, _ in p["rows"])
                refused.append({"table": aq, "appendix_page": p["page"], "rows": len(p["rows"]), "values": len(vals), "share_on_a_cell": round(share, 3), "dates": [dates[0], dates[-1]]})
                counts["date_rows_on_refused_pages"] += len(p["rows"])
                counts["values_on_refused_pages"] += len(vals)
        counts["pages_refused"].extend(refused)
        if not read_pages:
            counts["tables_refused"].append({"table": aq, "why": f"none of its {len(dated_pages)} pages with dated rows stands on its header grid (at most {max(r['share_on_a_cell'] for r in refused):.0%} of a page's values on a cell)", "pages": len(tb["pages"])})
            continue
        for c, t in tb["state"]:
            col = min(grid, key=lambda g: abs(g["c"] - c))
            if abs(col["c"] - c) <= 12 and col["swn"] is None:
                col["swn"] = t
        for c, t in tb["labels"]:
            lm = re.fullmatch(r"M-(\d{7})", t)
            if not lm:
                continue
            col = min(grid, key=lambda g: abs(g["c"] - c))
            if abs(col["c"] - c) <= 12 and col["swn"] is None:
                col["swn"], col["from_label"] = lm.group(1), True
        tcounts = {"pages": len(tb["pages"]), "pages_read": len(read_pages), "pages_refused": len(refused), "columns": len(grid), "wells": 0, "values": 0,
                   "alignment": f"each page judged on its own — a value assigned to the header cell it stands on (within {CUWCD_ON_CELL_PT:.0f} points, or within {CUWCD_COLUMN_SHARE:.0%} of the {pitch:.0f}-point pitch with the next cell twice as far); "
                                f"{len(read_pages)} of {len(dated_pages)} dated pages read" + (f", {len(refused)} refused whole ({refused[0]['dates'][0]} to {refused[-1]['dates'][1]})" if refused else ""),
                   "state_numbers_on_the_row": len(tb["state"])}
        counts["tables"][aq] = tcounts
        for n, col in enumerate(grid, 1):
            col["key"] = f"{col['swn'] or 'col' + str(n)}|{aq}"
            wells[col["key"]] = {"swn": col["swn"], "swn_from_label": col["from_label"], "column": n, "aquifer": aq, "readings": {}}
            if not col["swn"]:
                counts["columns_without_a_state_well_number"] += 1
            if col["from_label"]:
                counts["columns_numbered_from_a_district_label"] += 1
        for p in read_pages:
            for date, vals in p["rows"]:
                counts["date_rows"] += 1
                for c, t in vals:
                    col = _cu_stands(c, grid, reach)
                    if col is None:
                        counts["values_unassigned"] += 1
                        continue
                    level = float(t)
                    depth = round(-level, 2)
                    rd = wells[col["key"]]["readings"]
                    if date in rd:
                        if rd[date] == depth:
                            counts["duplicate_cells_same_value"] += 1
                        else:
                            counts["duplicate_cells_conflicting"] += 1
                        continue
                    if level > 0:
                        counts["values_above_land_surface"] += 1
                    rd[date] = depth
                    counts["values_read"] += 1
                    tcounts["values"] += 1
        tcounts["wells"] = sum(1 for w in wells.values() if w["aquifer"] == aq and w["readings"])
    return wells, counts


def cuwcd() -> tuple[list[dict], dict]:
    """Clearwater UWCD (Bell County) prints, in Appendix O of its annual report, its monitor-well measurements back to
    1966 in four aquifer tables — its own quarterly readings, monthly readings at some wells and, at the wells monitored
    continuously (the District's own telemetry devices on 17 Trinity wells, TWDB's recorders on 8), daily rows.
    Positions, county and land elevation come from TWDB's GWDB by state well number (the report prints none); a year
    row is the median of the year's readings with the count. A page whose rows the parser cannot lay on the table's
    header is refused whole and listed (the Lower Trinity table's first six pages, 1952 to March 2023)."""
    _text, boxes, doc = cuwcd_document()
    parsed, counts = cuwcd_parse_appendix_o(boxes)
    gwdb = {}
    try:
        import pyarrow.parquet as pq  # noqa: PLC0415
        t = pq.read_table(os.path.join(ROOT, "data", "gwdb", "wells.parquet"), columns=["well", "lat", "lon", "land_elev_ft", "county"])
        gwdb = {r["well"]: r for r in t.to_pylist()}
    except Exception:  # noqa: BLE001
        gwdb = {}
    wells_out = []
    years_all: list[int] = []
    from_gwdb = 0
    label_unconfirmed = 0
    for key in sorted(parsed, key=lambda k: (parsed[k]["aquifer"], parsed[k]["column"])):
        w = parsed[key]
        if not w["readings"]:
            continue
        swn = w["swn"].replace("-", "") if w["swn"] else None
        g = (gwdb.get(swn) or {}) if swn else {}
        if swn and w["swn_from_label"] and not g:
            # a number read from the District's own label with no GWDB row behind it is not taken as a state well number
            label_unconfirmed += 1
            swn = None
        by_year: dict[int, list] = {}
        for d, v in sorted(w["readings"].items()):
            by_year.setdefault(int(d[:4]), []).append((d, v))
        series = []
        for y, lst in sorted(by_year.items()):
            lv = sorted(v for _, v in lst)
            med = lv[len(lv) // 2] if len(lv) % 2 else round((lv[len(lv) // 2 - 1] + lv[len(lv) // 2]) / 2, 2)
            series.append({"year": y, "depth_to_water_ft": med, "level_ft_msl": round(g["land_elev_ft"] - med, 2) if g.get("land_elev_ft") is not None else None, "readings": len(lst),
                           "first": lst[0][0], "last": lst[-1][0], "saturated_thickness_ft": None,
                           "method": "as the District's annual report tabulates it — its own quarterly measurement (sonic meter or electric line, as the report describes its practice), a monthly reading, or a daily reading at a well the District's own devices or TWDB monitor continuously; the row does not say which", "water_use": None, "remark": None})
        years_all.extend(by_year)
        lat, lon = g.get("lat"), g.get("lon")
        if lat is not None:
            from_gwdb += 1
        slug = w["aquifer"].split(" (")[0].lower().replace(" ", "-")
        wells_out.append({"district": CUWCD, "state_well_number": swn, "key": swn or f"cuwcd-{slug}-col{w['column']}",
                          "state_well_number_from": ("the District's own label (M-#######), confirmed by a GWDB row" if w["swn_from_label"] else "the report's State # row") if swn else None,
                          "label": None if swn else f"column {w['column']} of the District's {w['aquifer']} table (no state well number printed; the District's label is not carried)",
                          "county": g.get("county") or ("Bell" if swn else None),
                          "county_from": "TWDB GWDB, by state well number" if g.get("county") else ("the District's county (the GWDB has no row for this number)" if swn else "not stated (no state well number to look up)"),
                          "aquifer": w["aquifer"], "aquifer_from": "the report's table the well is printed in",
                          "lat": lat, "lon": lon, "coordinates": "TWDB GWDB, by state well number" if lat is not None else "none printed and none in the GWDB",
                          "altitude_ft": g.get("land_elev_ft"), "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "series_kind": "median of the readings the District's annual report tabulates (its quarterly measurements, monthly readings at some wells and daily rows at the wells it or TWDB monitors continuously; Appendix O prints each level as negative feet below land surface)", "series": series,
                          "measurements": [{"date": d, "depth_to_water_ft": v} for d, v in sorted(w["readings"].items())]})
    excursions = [(w["key"], sum(1 for m in w["measurements"] if abs(m["depth_to_water_ft"] - _median([x["depth_to_water_ft"] for x in w["measurements"]])) > 100)) for w in wells_out]
    excursions = [(k, n) for k, n in excursions if n]
    meta = {"service": f"{CUWCD_PAGE} → '{CUWCD_REPORT['label']}' ({CUWCD_REPORT['url']}), Appendix O", "document": doc, "parse": counts,
            "readings_over_100_ft_from_the_well_median": {"wells": len(excursions), "readings": sum(n for _, n in excursions),
                                                          "note": "single-day excursions on the daily rows and odd readings on the quarterly ones, kept as the report prints them (its own Lowest row carries the same value) and never smoothed; a year row is a median, so one such reading does not move it"},
            "wells": len(wells_out), "wells_with_a_position": from_gwdb, "wells_with_a_state_well_number": sum(1 for w in wells_out if w["state_well_number"]),
            "wells_numbered_from_a_district_label": sum(1 for w in wells_out if (w.get("state_well_number_from") or "").startswith("the District's own label")),
            "label_numbers_without_a_gwdb_row": label_unconfirmed,
            "wells_under_a_column_key_only": sum(1 for w in wells_out if not w["state_well_number"]), "wells_by_table": {aq: t["wells"] for aq, t in counts["tables"].items()},
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out),
            "years": [min(years_all), max(years_all)] if years_all else None, "counties": sorted({w["county"] for w in wells_out if w["county"]}),
            "wells_outside_bell_by_gwdb": sorted(w["state_well_number"] for w in wells_out if w["county"] and w["county"] != "Bell"),
            "public_evidence": "the District's own website (cuwcd.org) links each fiscal year's annual report from its Annual Reports page; read without login",
            "dropped_fields": ["Well Name (owners' surnames) — never read", "CUWCD # (the District's own labels, some naming a neighbouring district's wells by their owners) — read only for an M-####### state well number, never carried"],
            "measurement": "depth to water in feet from the level the report prints as negative feet below land surface, one value per dated row (the District measures quarterly and, at some wells, monthly; the wells monitored continuously — its own telemetry devices on 17 Trinity wells, TWDB's recorders on 8, as the report counts them — carry daily rows; a blank cell is a date with no reading at that well); "
                           "a year row is the median of the year's readings with the count; every dated reading is kept under the well as printed — a few wells alternate between two levels on adjacent days as the report prints them; the report marks TWDB's own measurements in red, which the word boxes do not carry",
            "pages_refused": [{**r, "report_page": (doc.get("appendix_o_pages") or [0])[0] + r["appendix_page"] - 1} for r in counts.get("pages_refused") or []],
            "tables_refused": counts.get("tables_refused") or [],
            "county": "TWDB GWDB's county for the state well number (the District is Bell County; a monitor well the GWDB files across the line is listed)"}
    return wells_out, meta


# ---------------------------------------------------------------- Panola County GCD: the monthly monitor-well table each annual report prints
PCGCD = "Panola County Groundwater Conservation District"
PCGCD_PAGE = "https://www.pcgcd.org/documents/"        # the District's documents page; each year's annual report is a PDF under /pdfs/reports/
PCGCD_BASE = "https://www.pcgcd.org/pdfs/reports/"
PCGCD_REPORTS = {   # year: (file name under PCGCD_BASE, sha256 when first read, pages when first read)
    2017: ("2017-Annual-Report.pdf", "e75ef5b75a69caba6ec8fc1034663dc17f841c5f0cef19c4de186caa5eacca39", 71),
    2018: ("2018-Annual-Report1.pdf", "6dce67b7622c4b0f712ed7a65439c11756a967c2860ea74c28e7a80b8865d3a0", 100),
    2019: ("2019-Annual-Report.pdf", "6b9cb16d39533c22cb61e5bdf151b1a27b20eabe5da79add9222fa6a02d90230", 70),
    2020: ("2020-Annual-Report.pdf", "980ba354de8eaa559f875543a38c4fd0417e5a091031f3a2739f64da166c5301", 65),
    2021: ("2021-Annual-Report.pdf", "b178c82aee2d2146c3081f68c5b380d31748419b8a49de56584d66e996ed8d55", 46),
    2022: ("2022-Annual-Report-1.pdf", "3ec3a469190c893a58a2894c95e229856db70f589a3ade0e880ae054acd78989", 40),
    2023: ("2023-Annual-Report-1.pdf", "4ed8c7cdb64fd1253af41f63bb63528e3826cfd9df8d085fc2e3cb79ac422f29", 44),
    2024: ("2024-Annual-Report.pdf", "341516ce961fcc937e28023dd49541b3c017096ad465d52b39490d78962ed594", 42),
}
PCGCD_RAW = os.path.join(ROOT, "data", "water", "raw", "pcgcd")
PCGCD_TITLE = "Monitor Well Water Level Data"
PCGCD_MARKS = ("M", "N")     # the table's marks for a month without a reading; the report does not define them, so they are kept as printed and counted apart
_PC_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_PC_MONTH = re.compile(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-(\d{2})$")
_PC_ID = re.compile(r"^(PC\d{4}-\d{4}|\d{7})$")
_PC_ID_HEAD = re.compile(r"^PC\d{4}-$")
_PC_ID_TAIL = re.compile(r"^\d{4}$")
_PC_NUM = re.compile(r"^-?\d+(?:\.\d+)?$")


def pcgcd_document(year: int) -> tuple[dict, str | None]:
    """The year's annual report (fetched once into PCGCD_RAW, hashed), its layout text, and the page that carries the
    'Monitor Well Water Level Data' table, classified by what the text layer holds on that page: 'text' — a twelve-month
    header and well identifiers, so the table is read from the page's word boxes (pdftotext -bbox); 'image' — the title
    is in the text but no month header is, so the table is printed as a picture (an embedded raster of about 1,100
    pixels across, where OCR garbles identifiers and drops decimal points, so nothing is read from it); 'scan' — no text
    layer names the table at all; 'no_identifiers' — a month header and values but no well identifier on the page.
    Returns (document record, word boxes or None)."""
    import hashlib  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    os.makedirs(PCGCD_RAW, exist_ok=True)
    name, sha_first, pages_first = PCGCD_REPORTS[year]
    url = PCGCD_BASE + name
    pdf = os.path.join(PCGCD_RAW, f"annual_report_{year}.pdf")
    txt, side = pdf[:-4] + ".txt", pdf[:-4] + ".sha256.json"
    # The PDF is fetched once and hashed; its layout text is extracted beside it. Disk is the binding constraint on this
    # box, so a PDF whose text (and, where the table has one, whose table page's word boxes) is already extracted may be
    # released after the fetch — its hash and size stay in the sidecar, and the record says the file is not retained.
    if os.path.exists(side) and os.path.exists(txt) and not os.path.exists(pdf):
        with open(side, encoding="utf-8") as fh:
            sidecar = json.load(fh)
        sha, nbytes, retained = sidecar["sha256"], sidecar["bytes"], False
    else:
        if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
            blob = _get(url)
            with open(pdf + ".part", "wb") as fh:
                fh.write(blob)
            os.replace(pdf + ".part", pdf)
        with open(pdf, "rb") as fh:
            blob = fh.read()
        sha, nbytes, retained = hashlib.sha256(blob).hexdigest(), len(blob), True
        with open(side + ".part", "w", encoding="utf-8") as fh:
            json.dump({"sha256": sha, "bytes": nbytes, "url": url}, fh)
        os.replace(side + ".part", side)
        if not os.path.exists(txt):
            subprocess.run(["pdftotext", "-layout", pdf, txt], check=True, timeout=600)
    with open(txt, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    pages = text.split("\f")
    hit = [k + 1 for k, pg in enumerate(pages) if PCGCD_TITLE in pg]
    doc = {"year": year, "label": f"{year} Annual Report", "url": url, "linked_from": PCGCD_PAGE, "bytes": nbytes, "sha256": sha, "same_document_as_first_read": sha == sha_first,
           "pdf_retained": retained, "pages": len(pages) - (1 if not pages[-1].strip() else 0), "pages_when_first_read": pages_first, "table_page": hit[0] if hit else None,
           "read_with": "pdftotext -layout (to find the page) and pdftotext -bbox over it (the words the parser reads)"}
    if not hit:
        doc.update({"table": "scan", "why": "no text layer names the table — the report is a scan, and nothing is read from it"})
        return doc, None
    bbox = pdf[:-4] + f".p{hit[0]}.bbox.html"
    if not os.path.exists(bbox):
        if not os.path.exists(pdf):
            raise RuntimeError(f"the {year} report's table page has no cached word boxes and its PDF was released; delete {side} to refetch")
        subprocess.run(["pdftotext", "-f", str(hit[0]), "-l", str(hit[0]), "-bbox", pdf, bbox], check=True, timeout=600)
    with open(bbox, encoding="utf-8") as fh:
        boxes = fh.read()
    words = [t for *_, t in _CU_WORD.findall(boxes)]
    months = [t for t in words if _PC_MONTH.match(t)]
    ids = [t for t in words if _PC_ID.match(t) or _PC_ID_HEAD.match(t)]
    if len(months) < 12:
        doc.update({"table": "image", "why": "the title is in the text layer but no month header is — the table is printed as a picture (an embedded raster too coarse for OCR: identifiers and decimal points do not survive it), and nothing is read from it"})
        return doc, None
    if not ids:
        doc.update({"table": "no_identifiers", "why": "a month header and values are in the text layer but no well identifier is printed on the page, so no value can be put under a well and nothing is read from it"})
        return doc, None
    doc["table"] = "text"
    return doc, boxes


def pcgcd_parse_table(boxes: str, year: int) -> tuple[dict[str, dict[str, float | str]], dict]:
    """The year's table from its page's word boxes. The header row's twelve month cells (Mon-YY, YY the report's year)
    set the column grid; each later row whose first token is a well identifier — PC####-#### or a seven-digit number as
    the table prints it, or a four-digit tail under a 'PC####-' head printed on the line above — is a well, and each
    other token on the row stands on the month cell it is nearest (within 6 points, or within 45% of the pitch with the
    next cell twice as far). A numeric token is depth to water as printed; 'M' or 'N' is a month without a reading (the
    marks the report prints and does not define); any other token is counted and not read. A row of numbers with no
    identifier is counted and not read. Returns {identifier: {"YYYY-MM": value or mark}} and the counts."""
    import html as _html  # noqa: PLC0415
    counts = {"header_found": False, "rows_read": 0, "rows_without_an_identifier": 0, "values_read": 0, "marks": {m: 0 for m in PCGCD_MARKS}, "values_unassigned": 0,
              "tokens_unread": 0, "duplicate_cells": 0, "identifiers_joined_from_two_lines": 0}
    wells: dict[str, dict[str, float | str]] = {}
    pages = _CU_PAGE.findall(boxes)
    if not pages:
        return wells, counts
    words = [(float(a), float(b), float(c), float(d), _html.unescape(t)) for a, b, c, d, t in _CU_WORD.findall(pages[0][2])]
    rows: dict[int, list] = {}
    for x0, y0, x1, y1, t in words:
        rows.setdefault(round((y0 + y1) / 2), []).append(((x0 + x1) / 2, t))
    grid: list[dict] = []
    reach = 0.0
    pending_head: tuple[float, str] | None = None
    for y in sorted(rows):
        ws = sorted(rows[y])
        if not grid:
            cells = [(c, _PC_MONTH.match(t)) for c, t in ws if _PC_MONTH.match(t)]
            cells = [(c, m) for c, m in cells if m and int(m.group(2)) == year % 100]
            if len(cells) == 12 and [m.group(1) for _, m in cells] == list(_PC_MONTHS):
                grid = [{"c": c, "month": k + 1} for k, (c, _) in enumerate(cells)]
                reach = CUWCD_COLUMN_SHARE * min(b["c"] - a["c"] for a, b in zip(grid, grid[1:]))
                counts["header_found"] = True
            continue
        first_c, first = ws[0]
        ident = None
        rest = ws[1:]
        if _PC_ID.match(first):
            ident = first
        elif _PC_ID_TAIL.match(first) and pending_head is not None and abs(pending_head[0] - first_c) <= 30:
            ident = pending_head[1] + first
            counts["identifiers_joined_from_two_lines"] += 1
        elif len(ws) == 1 and _PC_ID_HEAD.match(first):
            pending_head = (first_c, first)
            continue
        pending_head = None
        if ident is None:
            if sum(1 for _, t in ws if _PC_NUM.match(t)) >= 6:
                counts["rows_without_an_identifier"] += 1
            continue
        counts["rows_read"] += 1
        cells_out = wells.setdefault(ident, {})
        for c, t in rest:
            col = _cu_stands(c, grid, reach)
            if col is None:
                counts["values_unassigned"] += 1
                continue
            key = f"{year}-{col['month']:02d}"
            if _PC_NUM.match(t):
                val: float | str = round(float(t), 2)
            elif t in PCGCD_MARKS:
                val = t
            else:
                counts["tokens_unread"] += 1
                continue
            if key in cells_out:
                counts["duplicate_cells"] += 1
                continue
            cells_out[key] = val
            if isinstance(val, str):
                counts["marks"][val] += 1
            else:
                counts["values_read"] += 1
    return wells, counts


def pcgcd() -> tuple[list[dict], dict]:
    """Panola County GCD prints, in each annual report, 'Tables 1 and 2 - Monitor Well Water Level Data': the wells it
    reads monthly (its own well ids, some in the state-grid form) across a year of months. The 2017, 2023 and 2024
    reports carry the table in their text layer and are read; 2018, 2020 and 2021 print it as a picture, 2019 is a
    scan and 2022 prints no well identifier — each refused with its reason. A seven-digit id is taken as a TWDB state
    well number only where the GWDB has a row for it (positions and county from that row); every other well stands
    under the District's own id. A year row is the median of the year's monthly readings with the count; every monthly
    reading is kept, dated to the month the table prints."""
    docs: dict[int, dict] = {}
    raw: dict[str, dict[str, float | str]] = {}
    parse_total = {"rows_read": 0, "rows_without_an_identifier": 0, "values_read": 0, "marks": {m: 0 for m in PCGCD_MARKS}, "values_unassigned": 0, "tokens_unread": 0,
                   "duplicate_cells": 0, "identifiers_joined_from_two_lines": 0}
    for year in sorted(PCGCD_REPORTS):
        doc, boxes = pcgcd_document(year)
        if boxes is not None:
            parsed, counts = pcgcd_parse_table(boxes, year)
            doc["parse"] = counts
            for k in parse_total:
                if k == "marks":
                    for m in PCGCD_MARKS:
                        parse_total["marks"][m] += counts["marks"][m]
                else:
                    parse_total[k] += counts[k]
            for ident, cells in parsed.items():
                raw.setdefault(ident, {}).update(cells)
        docs[year] = doc
    gwdb = {}
    try:
        import pyarrow.parquet as pq  # noqa: PLC0415
        t = pq.read_table(os.path.join(ROOT, "data", "gwdb", "wells.parquet"), columns=["well", "lat", "lon", "land_elev_ft", "county", "aquifer"])
        gwdb = {r["well"]: r for r in t.to_pylist()}
    except Exception:  # noqa: BLE001
        gwdb = {}
    wells_out = []
    years_all: list[int] = []
    for ident in sorted(raw, key=lambda k: (not k.startswith("PC"), k)):
        cells = raw[ident]
        readings = {d: v for d, v in cells.items() if not isinstance(v, str)}
        marks = {d: v for d, v in cells.items() if isinstance(v, str)}
        if not readings:
            continue
        g = gwdb.get(ident) if not ident.startswith("PC") else None
        swn = ident if g else None
        by_year: dict[int, list] = {}
        for d, v in sorted(readings.items()):
            by_year.setdefault(int(d[:4]), []).append((d, v))
        series = []
        for y, lst in sorted(by_year.items()):
            series.append({"year": y, "depth_to_water_ft": round(_median([v for _, v in lst]), 2), "level_ft_msl": None, "readings": len(lst), "first": lst[0][0], "last": lst[-1][0],
                           "saturated_thickness_ft": None, "method": "the District's monthly measurement as its annual report tabulates it (the method is not stated in the table)", "water_use": None, "remark": None})
        years_all.extend(by_year)
        wells_out.append({"district": PCGCD, "state_well_number": swn, "key": swn or f"pcgcd-{ident}",
                          "state_well_number_from": "the table's PCGCD Well ID in the state-grid form, confirmed by a GWDB row" if swn else None,
                          "label": None if swn else f"the District's own well id {ident} (the PCGCD Well ID as the table prints it" + (", in the state-grid form but with no GWDB row behind it)" if not ident.startswith("PC") else ")"),
                          "county": (g or {}).get("county") or "Panola",
                          "county_from": "TWDB GWDB, by state well number" if g and g.get("county") else "the District's county (the table prints none)",
                          "aquifer": "not stated", "aquifer_from": "the table names none; the District's report describes its programme as monitoring the Carrizo-Wilcox Aquifer",
                          "lat": (g or {}).get("lat"), "lon": (g or {}).get("lon"), "coordinates": "TWDB GWDB, by state well number" if g and g.get("lat") is not None else "none printed",
                          "altitude_ft": (g or {}).get("land_elev_ft"), "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "series_kind": "median of the monthly readings the District's annual report tabulates (depth to water in feet as printed; the table names no datum, and a negative value is printed as such)",
                          "series": series, "measurements": [{"date": d, "depth_to_water_ft": v} for d, v in sorted(readings.items())],
                          "months_without_a_reading": [{"date": d, "mark": m} for d, m in sorted(marks.items())]})
    read_years = sorted(y for y, d in docs.items() if d.get("table") == "text")
    refused = [{"year": y, "table": d["table"], "why": d["why"], "table_page": d.get("table_page"), "url": d["url"]} for y, d in sorted(docs.items()) if d.get("table") != "text"]
    meta = {"service": f"{PCGCD_PAGE} → each year's annual report under {PCGCD_BASE} — 'Tables 1 and 2 - Monitor Well Water Level Data'", "documents": [docs[y] for y in sorted(docs)],
            "reports_read": read_years, "reports_refused": refused, "parse": parse_total,
            "wells": len(wells_out), "wells_with_a_position": sum(1 for w in wells_out if w["lat"] is not None),
            "wells_with_a_state_well_number": sum(1 for w in wells_out if w["state_well_number"]),
            "wells_under_a_district_id": sum(1 for w in wells_out if not w["state_well_number"]),
            "district_ids_in_the_state_grid_form_without_a_gwdb_row": sorted(w["key"][6:] for w in wells_out if not w["state_well_number"] and not w["key"][6:].startswith("PC")),
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out),
            "months_without_a_reading": sum(len(w["months_without_a_reading"]) for w in wells_out),
            "years": [min(years_all), max(years_all)] if years_all else None, "counties": sorted({w["county"] for w in wells_out}),
            "public_evidence": "the District's own website (pcgcd.org) publishes each year's annual report as a PDF under /pdfs/reports/; read without login",
            "dropped_fields": ["nothing on the table is dropped — it prints a well id and twelve months; the water-quality table printed beside the 2023 and 2024 levels (a picture) is not read"],
            "measurement": "depth to water in feet as the table prints it for each month of the report's year (one value per well-month; 'M' or 'N' marks a month without a reading, undefined by the report and kept as printed); "
                           "the table names no datum, so no elevation is derived and a negative value is carried as printed; a year row is the median of the year's monthly readings with the count",
            "identifiers": "the table's 'PCGCD Well ID' — the District's own well id (PC####-####), or a seven-digit id in the state-grid form; a seven-digit id is taken as a TWDB state well number only where the GWDB has a row for it",
            "county": "Panola (the District's county; the table prints none) — the one GWDB-confirmed well is filed in Panola County by TWDB"}
    return wells_out, meta


# ---------------------------------------------------------------- Southeast Texas GCD: the spring and fall static levels each annual report tabulates
SETGCD = "Southeast Texas Groundwater Conservation District"
SETGCD_PAGE = "https://setgcd.org/reports/"
SETGCD_REGISTRY = os.path.join(ROOT, "data", "water", "production_report_docs.json")   # the production-report fetcher's registry (batch 7): each report's url, sha256, pages and cached text
SETGCD_RAW = os.path.join(ROOT, "data", "water", "raw", "setgcd")
_SET_SEASON = re.compile(r"\b(SPRING|FALL)\s+(20\d\d)\b")
_SET_ROW = re.compile(r"^\s*(?:(\d{1,3})\s+)?(\d{7})\s+([A-Za-z ]+?)\s+(\d{1,2}/\d{1,2}/\d{4})\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)[ \t]*(.*)$", re.M)
_SET_NAME = re.compile(r"^[A-Z][a-z]+(?: [A-Z]\.?)?(?: [A-Z][a-z]+)+$")     # a technician's name as the table prints it: two or more capitalised words
SETGCD_METHODS = {"E-Line": "E-Line", "Eline": "E-Line", "E-line": "E-Line", "Steel Tape": "Steel Tape", "Pressure Gauge": "Pressure Gauge",
                  "E-Line/Steel Tape": "E-Line/Steel Tape", "E-Line-Steel Tape": "E-Line/Steel Tape", "E-Line & Steel Tape": "E-Line/Steel Tape",
                  "TWDB Satellite": "TWDB satellite uplink", "TWDB Sat. Link": "TWDB satellite uplink", "TWDB Uplink": "TWDB satellite uplink", "TWDB Satelite uplink": "TWDB satellite uplink"}
_SET_GLUED_NAME = re.compile(r"(?<=[a-z0-9.)])([A-Z][a-z]+(?: [A-Z]\.?)? [A-Z][a-z]+)$")   # a technician's name printed hard against a remark's last word
SETGCD_ARITHMETIC_TOLERANCE_FT = 0.011


def setgcd_documents() -> list[tuple[dict, str]]:
    """The District's annual reports as the production-report fetcher registered them — see _registry_documents."""
    return _registry_documents("Southeast Texas", SETGCD_RAW)


def setgcd_parse(text: str) -> tuple[list[dict], dict]:
    """The static-level tables in one report's layout text: a 'SPRING YYYY' or 'FALL YYYY' heading opens a block, and
    each row under it is 'state well number, county, date, depth from the measuring point, the measuring point's height,
    depth from land surface, method, remarks, technician' (an optional row number before the state well number). Depth is
    printed negative below land surface, so depth to water is its negation; the row's arithmetic (land = depth from MP +
    MP height) is checked and counted; the method word is normalised where it is one of the table's spellings; the
    technician's name (the last cell, two or more capitalised words) is dropped and counted; a remark between them is
    kept. Returns the readings and the counts."""
    counts = {"season_blocks": 0, "rows": 0, "rows_outside_a_season_block": 0, "arithmetic_agrees": 0, "arithmetic_disagrees": 0, "technician_names_dropped": 0,
              "methods": {}, "methods_as_printed_unrecognised": 0, "remarks": 0, "printed_positive_above_land_surface": 0, "duplicate_well_dates": 0, "dates_printed_outside_the_season_year": 0}
    blocks = [(m.start(), m.group(1).title(), int(m.group(2))) for m in _SET_SEASON.finditer(text)]
    counts["season_blocks"] = len(blocks)
    seen: set[tuple[str, str]] = set()
    out: list[dict] = []
    for m in _SET_ROW.finditer(text):
        season = next(((s, y) for pos, s, y in reversed(blocks) if pos < m.start()), None)
        if season is None:
            counts["rows_outside_a_season_block"] += 1
            continue
        counts["rows"] += 1
        swn, county = m.group(2), m.group(3).strip()
        mo, dd, yy = (int(x) for x in m.group(4).split("/"))
        date = _dt.date(yy, mo, dd).isoformat()
        d_mp, mp_h, d_land = float(m.group(5)), float(m.group(6)), float(m.group(7))
        if abs((d_mp + mp_h) - d_land) <= SETGCD_ARITHMETIC_TOLERANCE_FT:
            counts["arithmetic_agrees"] += 1
        else:
            counts["arithmetic_disagrees"] += 1
        parts = [p.strip() for p in re.split(r"\s{2,}", m.group(8).strip()) if p.strip()]
        technician = None
        if parts and _SET_NAME.match(parts[-1]) and parts[-1] not in SETGCD_METHODS:
            technician = parts.pop()
            counts["technician_names_dropped"] += 1
        elif parts and _SET_GLUED_NAME.search(parts[-1]):
            technician = _SET_GLUED_NAME.search(parts[-1]).group(1)   # type: ignore[union-attr]
            parts[-1] = parts[-1][: -len(technician)].rstrip()
            counts["technician_names_dropped"] += 1
        season_year = season[1]
        if yy != season_year:
            counts["dates_printed_outside_the_season_year"] += 1
        method_printed = parts[0] if parts else ""
        method = SETGCD_METHODS.get(method_printed)
        if method is None:
            if method_printed:
                counts["methods_as_printed_unrecognised"] += 1
            method = method_printed or None
        counts["methods"][method or "(none)"] = counts["methods"].get(method or "(none)", 0) + 1
        remark = " ".join(parts[1:]) or None
        if remark:
            counts["remarks"] += 1
        if d_land > 0:
            counts["printed_positive_above_land_surface"] += 1
        if (swn, date) in seen:
            counts["duplicate_well_dates"] += 1
            continue
        seen.add((swn, date))
        out.append({"state_well_number": swn, "county_as_printed": county, "date": date, "season": f"{season[0]} {season[1]}", "year": season_year, "depth_to_water_ft": round(-d_land, 2),
                    "depth_below_measuring_point_ft": round(-d_mp, 2), "measuring_point_height_ft": round(mp_h, 2), "method": method, "remark": remark,
                    **({"date_as_printed_outside_the_season_year": True} if yy != season_year else {})})
    return out, counts


def setgcd() -> tuple[list[dict], dict]:
    """Southeast Texas GCD (Jasper, Newton, Tyler and Hardin counties) prints in each annual report the static water
    levels its staff read at its monitor wells each spring and fall — under TWDB state well numbers, with the county, the
    date, the depth from the measuring point, the point's height and the depth from land surface, the method and a
    remark. Every row of every report is read; positions, county, aquifer and land elevation come from the GWDB by state
    well number; a year row is the median of the year's readings with the count."""
    docs = setgcd_documents()
    readings: list[dict] = []
    per_doc = []
    total = {"rows": 0, "arithmetic_agrees": 0, "arithmetic_disagrees": 0, "technician_names_dropped": 0, "methods": {}, "methods_as_printed_unrecognised": 0, "remarks": 0,
             "printed_positive_above_land_surface": 0, "duplicate_well_dates": 0, "rows_outside_a_season_block": 0, "dates_printed_outside_the_season_year": 0}
    for rec, text in docs:
        rows, counts = setgcd_parse(text)
        rec = {**rec, "parse": counts, "seasons": sorted({r["season"] for r in rows}, key=lambda s: (int(s.split()[1]), s.split()[0] != "Spring")), "rows": counts["rows"], "readings": len(rows)}
        per_doc.append(rec)
        readings.extend(rows)
        for k in total:
            if k == "methods":
                for mth, n in counts["methods"].items():
                    total["methods"][mth] = total["methods"].get(mth, 0) + n
            else:
                total[k] += counts[k]
    gwdb = {}
    try:
        import pyarrow.parquet as pq  # noqa: PLC0415
        t = pq.read_table(os.path.join(ROOT, "data", "gwdb", "wells.parquet"), columns=["well", "lat", "lon", "land_elev_ft", "county", "aquifer"])
        gwdb = {r["well"]: r for r in t.to_pylist()}
    except Exception:  # noqa: BLE001
        gwdb = {}
    by_well: dict[str, list[dict]] = {}
    for r in readings:
        by_well.setdefault(r["state_well_number"], []).append(r)
    wells_out = []
    years_all: list[int] = []
    county_agree = county_disagree = 0
    for swn, rows in sorted(by_well.items()):
        rows.sort(key=lambda r: r["date"])
        g = gwdb.get(swn) or {}
        printed = {r["county_as_printed"] for r in rows}
        if g.get("county"):
            if printed == {g["county"]}:
                county_agree += 1
            else:
                county_disagree += 1
        by_year: dict[int, list[dict]] = {}
        for r in rows:
            by_year.setdefault(r["year"], []).append(r)   # the season block's year, not the printed date's (one 2019 row is printed 2009)
        series = []
        for y, lst in sorted(by_year.items()):
            med = round(_median([r["depth_to_water_ft"] for r in lst]), 2)
            methods = sorted({r["method"] for r in lst if r["method"]})
            series.append({"year": y, "depth_to_water_ft": med, "level_ft_msl": round(g["land_elev_ft"] - med, 2) if g.get("land_elev_ft") is not None else None, "readings": len(lst),
                           "first": lst[0]["date"], "last": lst[-1]["date"], "saturated_thickness_ft": None,
                           "method": "the District's " + " and ".join(r["season"].split()[0].lower() for r in lst) + " static level" + ("s" if len(lst) > 1 else "") + (" by " + " / ".join(methods) if methods else ""),
                           "water_use": None, "remark": "; ".join(r["remark"] for r in lst if r["remark"]) or None})
        years_all.extend(by_year)
        rows.sort(key=lambda r: (r["year"], r["date"]))
        wells_out.append({"district": SETGCD, "state_well_number": swn, "key": swn, "state_well_number_from": "the report's 'State Well ID No.' column", "label": None,
                          "county": g.get("county") or sorted(printed)[0], "county_from": "TWDB GWDB, by state well number (the report's county column agrees)" if g.get("county") and printed == {g["county"]} else ("TWDB GWDB, by state well number (the report prints " + "/".join(sorted(printed)) + ")" if g.get("county") else "the report's county column"),
                          "aquifer": g.get("aquifer") or "not stated", "aquifer_from": "TWDB GWDB, by state well number (the report names none)" if g.get("aquifer") else "the report names none and the GWDB has no row",
                          "lat": g.get("lat"), "lon": g.get("lon"), "coordinates": "TWDB GWDB, by state well number" if g.get("lat") is not None else "none printed and none in the GWDB",
                          "altitude_ft": g.get("land_elev_ft"), "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "series_kind": "median of the District's spring and fall static levels (depth below land surface from the report's depth-from-measuring-point and measuring-point-height columns, printed negative below land surface; a flowing well's head above land surface is printed positive and carried as a negative depth)",
                          "series": series,
                          "measurements": [{"date": r["date"], "depth_to_water_ft": r["depth_to_water_ft"], "season": r["season"], "depth_below_measuring_point_ft": r["depth_below_measuring_point_ft"],
                                            "measuring_point_height_ft": r["measuring_point_height_ft"], "method": r["method"], "remark": r["remark"],
                                            **({"date_as_printed_outside_the_season_year": True} if r.get("date_as_printed_outside_the_season_year") else {})} for r in rows]})
    meta = {"service": f"{SETGCD_PAGE} — each year's annual report (PDF), its 'SPRING YYYY' and 'FALL YYYY' static-level tables", "documents": per_doc, "reports_read": sorted(d["label"] for d in per_doc),
            "parse": total, "wells": len(wells_out), "wells_with_a_position": sum(1 for w in wells_out if w["lat"] is not None), "wells_in_the_gwdb": sum(1 for w in wells_out if gwdb.get(w["state_well_number"])),
            "county_agreement": {"report_and_gwdb_agree": county_agree, "disagree": county_disagree},
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out),
            "years": [min(years_all), max(years_all)] if years_all else None, "counties": sorted({w["county"] for w in wells_out}),
            "aquifers": sorted({w["aquifer"] for w in wells_out}),
            "public_evidence": "the District's own website (setgcd.org/reports/) links each year's annual report; the 2019 and 2024 reports are the files the same site served when the production-report fetcher read it; read without login",
            "dropped_fields": ["Technician (a staff member's name) — dropped at the row and counted"],
            "measurement": "depth to water in feet below land surface, from the report's 'Current Depth from Land Surface' column (printed negative below land surface, so negated; a flowing well read by pressure gauge prints a positive head — the gauge's psi converted to feet by the District, the psi kept in the remark — and is carried as a negative depth); "
                           "a reading whose printed date falls outside its season block's year (one, printed 2009 under Spring 2019) is kept as printed, flagged, and counted in the block's year; a method the District prints in several spellings for TWDB's satellite-uplink recorders is carried as one; "
                           "the depth from the measuring point and the point's height are kept per reading and their arithmetic checked on every row; the method as the table prints it (E-Line, Steel Tape, Pressure Gauge, a combination) and any remark are kept; "
                           "a year row is the median of the year's readings (spring and fall) with the count",
            "county": "TWDB GWDB's county for the state well number, checked against the report's county column"}
    return wells_out, meta


# ---------------------------------------------------------------- Post Oak Savannah GCD: the Well Monitoring Network Annual Summary in its 2023 annual report
POSGCD = "Post Oak Savannah Groundwater Conservation District"
POSGCD_PAGE = "https://www.posgcd.org/annual-reports"
POSGCD_REPORT = {"label": "2023 Annual Report", "url": "https://www.posgcd.org/files/68bd40992/2023-Annual-Report.pdf",
                 "sha256_when_first_read": "a7137200475f872e83e88a323fc6b07ca91f0163ae945a5b4fde2ccff6b0088d", "pages_when_first_read": 51}
POSGCD_RAW = os.path.join(ROOT, "data", "water", "raw", "posgcd")
POSGCD_TITLE = "Appendix G. Well Monitoring Network Annual Summary"
POSGCD_METHODS = ("Electrical Line", "Steel tape", "Steel Tape", "Loggin Sonde", "Logging Sonde", "Recording Sonde", "Air Line", "Transducer", "Sonic", "Unknown", "Other")
POSGCD_AQUIFERS = ("Brazos River Alluvium", "Colorado River Alluvium", "Little River Alluvium", "Calvert Bluff", "Yegua-Jackson", "Queen City", "Carrizo", "Simsboro", "Hooper", "Sparta", "Reklaw", "Yegua", "Jackson", "Navasota", "TBD")
_POS_ROW = re.compile(r"^\s*(PO-\d{6})\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(\d{2}/\d{2}/\d{4})\s+(?:(-?\d+\.\d+)\s+)?(.*)$")
_POS_ID = re.compile(r"^\s*PO-\d{6}\s")


def posgcd_document() -> tuple[dict, list[str]]:
    """The District's 2023 annual report (fetched once into POSGCD_RAW, hashed; its layout text extracted with pdftotext)
    and the lines of its Appendix G — the second occurrence of the title, the appendix itself, after the contents page."""
    import hashlib  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    os.makedirs(POSGCD_RAW, exist_ok=True)
    pdf = os.path.join(POSGCD_RAW, "annual_report_2023.pdf")
    txt = pdf[:-4] + ".txt"
    if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
        blob = _get(POSGCD_REPORT["url"])
        with open(pdf + ".part", "wb") as fh:
            fh.write(blob)
        os.replace(pdf + ".part", pdf)
    with open(pdf, "rb") as fh:
        blob = fh.read()
    if not os.path.exists(txt):
        subprocess.run(["pdftotext", "-layout", pdf, txt], check=True, timeout=600)
    with open(txt, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    pages = text.split("\f")
    hits = [k + 1 for k, pg in enumerate(pages) if POSGCD_TITLE in pg]
    if len(hits) < 2:
        raise RuntimeError(f"Appendix G not found twice (contents and appendix) in the report's text: pages {hits}")
    start = text.index(POSGCD_TITLE, text.index(POSGCD_TITLE) + len(POSGCD_TITLE))
    sha = hashlib.sha256(blob).hexdigest()
    doc = {**POSGCD_REPORT, "linked_from": POSGCD_PAGE, "bytes": len(blob), "sha256": sha, "same_document_as_first_read": sha == POSGCD_REPORT["sha256_when_first_read"],
           "pages": len(pages) - (1 if not pages[-1].strip() else 0), "appendix_g_page": hits[1], "read_with": "pdftotext -layout (the appendix's rows are one line each; an aquifer name that wraps sits on the lines beside its row)"}
    return doc, text[start:].split("\n")


def posgcd_parse(lines: list[str]) -> tuple[list[dict], dict]:
    """Appendix G's rows: 'District ID, Latitude, Longitude, Date, Depth to water (ft), Method, Aquifer'. The method is one
    of the table's own words; the aquifer follows it on the row — as the table prints it, 'TBD' where the District has
    not assigned one — or, where its name wraps (Brazos River Alluvium), sits on the line above and below the row and is
    joined from them. A row with a date but no depth is a visit without a reading, counted and not carried. Returns the
    readings and the counts."""
    counts = {"rows": 0, "readings": 0, "rows_without_a_reading": 0, "aquifer_joined_from_wrapped_lines": 0, "aquifer_unresolved": 0, "method_unrecognised": 0, "methods": {}, "aquifers": {}, "duplicate_ids": 0}
    out: list[dict] = []
    seen: set[str] = set()
    for i, ln in enumerate(lines):
        m = _POS_ROW.match(ln)
        if not m:
            continue
        counts["rows"] += 1
        rest = m.group(6).strip()
        method = next((x for x in POSGCD_METHODS if rest.startswith(x)), None)
        if method is None and rest:
            counts["method_unrecognised"] += 1
        tail = rest[len(method):].strip() if method else rest
        aquifer = next((x for x in POSGCD_AQUIFERS if tail.startswith(x)), None)
        if aquifer is None:
            near = " ".join(l.strip() for l in (lines[i - 1] if i else "", lines[i + 1] if i + 1 < len(lines) else "") if l.strip() and not _POS_ID.match(l) and len(l.strip()) < 40)
            aquifer = next((x for x in POSGCD_AQUIFERS if x.replace(" ", "") in near.replace(" ", "")), None)
            if aquifer is not None:
                counts["aquifer_joined_from_wrapped_lines"] += 1
            else:
                counts["aquifer_unresolved"] += 1
        method_norm = {"Steel tape": "Steel Tape", "Loggin Sonde": "Logging Sonde"}.get(method or "", method)
        if m.group(5) is None:
            counts["rows_without_a_reading"] += 1
            continue
        pid = m.group(1)
        if pid in seen:
            counts["duplicate_ids"] += 1
            continue
        seen.add(pid)
        mo, dd, yy = (int(x) for x in m.group(4).split("/"))
        out.append({"id": pid, "lat": float(m.group(2)), "lon": float(m.group(3)), "date": _dt.date(yy, mo, dd).isoformat(), "depth_to_water_ft": round(float(m.group(5)), 2), "method": method_norm, "aquifer": aquifer})
        counts["readings"] += 1
        counts["methods"][method_norm or "(none)"] = counts["methods"].get(method_norm or "(none)", 0) + 1
        counts["aquifers"][aquifer or "(unresolved)"] = counts["aquifers"].get(aquifer or "(unresolved)", 0) + 1
    return out, counts


def posgcd() -> tuple[list[dict], dict]:
    """Post Oak Savannah GCD (Milam and Burleson counties) prints, in Appendix G of its 2023 annual report, its Well
    Monitoring Network Annual Summary: every well in the network with the District's own id, its position, the date of the
    year's reading, the depth to water, the method and the aquifer. One reading per well for 2023 — a snapshot of the
    network, not a history; the county comes from the position by point in the county polygons."""
    doc, lines = posgcd_document()
    rows, counts = posgcd_parse(lines)
    wells_out = []
    for r in sorted(rows, key=lambda x: x["id"]):
        county = _county_of_levels(r["lon"], r["lat"])
        wells_out.append({"district": POSGCD, "state_well_number": None, "key": f"posgcd-{r['id']}", "state_well_number_from": None,
                          "label": f"the District's own well id {r['id']} (the District ID as Appendix G prints it)",
                          "county": county, "county_from": "by point in the county polygons from the report's own coordinates" if county else "no county polygon at the report's coordinates",
                          "aquifer": "not stated" if r["aquifer"] in (None, "TBD") else r["aquifer"],
                          "aquifer_from": "the report's Aquifer column prints TBD (the District has not assigned one)" if r["aquifer"] == "TBD" else "the report's Aquifer column" if r["aquifer"] else "the report's Aquifer column carries none the reader recognises",
                          "lat": r["lat"], "lon": r["lon"], "coordinates": "the report's own Latitude and Longitude columns", "altitude_ft": None, "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "series_kind": "one reading — the depth to water the District's 2023 Well Monitoring Network Annual Summary prints for the well, on the date it prints (depth to water in feet; the table names no datum)",
                          "series": [{"year": int(r["date"][:4]), "depth_to_water_ft": r["depth_to_water_ft"], "level_ft_msl": None, "readings": 1, "first": r["date"], "last": r["date"], "saturated_thickness_ft": None,
                                      "method": f"the District's reading by {r['method']}" if r["method"] else "the District's reading (method not printed)", "water_use": None, "remark": None}],
                          "measurements": [{"date": r["date"], "depth_to_water_ft": r["depth_to_water_ft"], "method": r["method"]}]})
    counties: dict[str, int] = {}
    for w in wells_out:
        counties[w["county"] or "(none)"] = counties.get(w["county"] or "(none)", 0) + 1
    meta = {"service": f"{POSGCD_PAGE} → '{POSGCD_REPORT['label']}' ({POSGCD_REPORT['url']}), Appendix G", "document": doc, "parse": counts,
            "wells": len(wells_out), "wells_with_a_position": sum(1 for w in wells_out if w["lat"] is not None), "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out),
            "years": [2023, 2023] if wells_out else None, "counties": sorted(k for k in counties if k != "(none)"), "wells_by_county": counties, "aquifers": counts["aquifers"], "methods": counts["methods"],
            "public_evidence": "the District's own website (posgcd.org) links each year's annual report from its Annual Reports page; read without login",
            "other_years": "the 2024 and 2025 reports print the network as an inventory (District ID, owner, position, well depth, aquifer, status) with no reading and are not read — an owner's name is on every row; the 2013 and 2014 reports print the wells then reported to TWDB with the owner's name and a single level, not read; the 2015–2022 reports print no per-well table",
            "dropped_fields": ["nothing on Appendix G is dropped — it prints no name; the 2024 and 2025 inventories, which print owners' names, are not read"],
            "measurement": "depth to water in feet as Appendix G prints it, on the date it prints, one reading per well for 2023 (a visit with no reading printed — thirteen — is counted and not carried); the method as printed (Electrical Line, Steel Tape, Logging Sonde, Recording Sonde, Air Line, Unknown, Other); the aquifer as printed (Brazos River Alluvium, Calvert Bluff, Carrizo, Hooper, Queen City, Reklaw, Simsboro, Sparta, Yegua-Jackson; 'TBD' on five rows, carried as not stated), joined from the lines beside a row where its name wraps",
            "county": "by point in the county polygons from the report's own coordinates (the District is Milam and Burleson counties; a well the polygons place across a line is listed under that county)"}
    return wells_out, meta


# ---------------------------------------------------------------- Sutton County UWCD: the monthly water-level table in its annual reports
SCUWCD = "Sutton County Underground Water Conservation District"
SCUWCD_PAGE = "https://www.suttoncountyuwcd.org/annual-reports"
SCUWCD_RAW = os.path.join(ROOT, "data", "water", "raw", "scuwcd")
SCUWCD_ON_COLUMN_CHARS = 1.5   # a token whose centre is within this many characters of a month header's centre stands on it
SCUWCD_COLUMN_SHARE = 0.45     # else within this share of the column pitch, with the next header at least twice as far
SCUWCD_MONTHS = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUNE": 6, "JULY": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
_SC_HEAD = re.compile(r"OWNER\s+WELL\s*#\s+(?:ASL|Elev\.)\s+JAN\s+FEB\s+MAR\s+APR\s+MAY\s+JUNE\s+JULY\s+AUG\s+SEP\s+OCT\s+NOV\s+DEC(?:\s+DIF)?")
_SC_COL = re.compile(r"JAN|FEB|MAR|APR|MAY|JUNE|JULY|AUG|SEP|OCT|NOV|DEC|DIF")
_SC_SWN = re.compile(r"(55-\d\d-\d{3})\s+(\d{4}\.\d)")
_SC_TOK = re.compile(r"[Nn]o data|—|_+|-(?!\d)|\d+\.\d+|\.\d+|\d+")


def _registry_documents(district_prefix: str, raw_dir: str, label_re: str = r"Annual Report") -> list[tuple[dict, str]]:
    """A district's annual reports as the production-report fetcher registered them (url, sha256, pages, the cached text
    extract), oldest first; a report whose text extract is absent is fetched from the same url into raw_dir, hashed and
    extracted with pdftotext -layout."""
    import hashlib  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    with open(SETGCD_REGISTRY, encoding="utf-8") as fh:
        reg = json.load(fh)
    docs = [d for d in reg.get("documents", []) if str(d.get("district", "")).startswith(district_prefix) and re.search(label_re, d.get("label") or "")]
    out = []
    for d in sorted(docs, key=lambda x: (x.get("label") or "", x.get("url") or "")):
        path = os.path.join(ROOT, d["text_path"]) if d.get("text_path") else None
        rec = {"label": d.get("label"), "url": d["url"], "sha256": d.get("sha256"), "pages": int(d["pages"]) if str(d.get("pages") or "").isdigit() else d.get("pages"),
               "bytes": d.get("bytes"), "doc_id": d.get("doc_id"), "registered": d.get("retrieved"), "text_from": "the production-report fetcher's cached extract (pdftotext -layout)"}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                out.append((rec, fh.read()))
            continue
        os.makedirs(raw_dir, exist_ok=True)
        pdf = os.path.join(raw_dir, f"{d.get('doc_id') or hashlib.sha256(d['url'].encode()).hexdigest()[:10]}.pdf")
        if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
            blob = _get(d["url"])
            with open(pdf + ".part", "wb") as fh:
                fh.write(blob)
            os.replace(pdf + ".part", pdf)
        with open(pdf, "rb") as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        txt = pdf[:-4] + ".txt"
        if not os.path.exists(txt):
            subprocess.run(["pdftotext", "-layout", pdf, txt], check=True, timeout=600)
        with open(txt, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        rec.update({"text_from": "fetched now (the registry's extract was absent) and extracted with pdftotext -layout", "sha256_now": sha, "same_document_as_registered": sha == d.get("sha256")})
        out.append((rec, text))
    return out


def scuwcd_parse(text: str) -> tuple[list[dict], dict]:
    """The 'OWNER / WELL # / ASL (or Elev.) / JAN … DEC (/ DIF)' table in a Sutton County UWCD annual report, read from
    its layout text by column position: the header's twelve month cells set the grid (their centres in characters); a
    token stands on the month whose centre is nearest — within 1.5 characters, or within 45% of the pitch with the next
    month at least twice as far — else it is unassigned and counted. A line carrying a state well number (55-XX-XXX) and
    the elevation beside it is a well's identity line; its month values are on the same line (the 2016 layout) or on the
    line above it (2017 on). A mark — '—', '_', '-', 'no data' — is a month without a reading, kept as printed; a
    blank cell is a month without a reading and without a mark. The DIF column (the report's own January-to-December
    difference) and every token left of the months (the owner column) are ignored and counted; the owner's name is never
    read. Returns the rows and the counts."""
    lines = text.split("\n")
    counts: dict = {"header_found": False, "rows": 0, "values_read": 0, "marks": 0, "months_blank": 0, "duplicate_cells": 0, "values_unassigned": 0,
                    "dif_tokens_ignored": 0, "tokens_left_of_the_months": 0, "values_lines_without_an_identity_line": 0, "rows_with_values_above_and_beside": 0, "duplicate_wells": 0}
    h = next((i for i, ln in enumerate(lines) if _SC_HEAD.search(ln)), None)
    if h is None:
        return [], counts
    counts["header_found"] = True
    cols = [(m.group(), (m.start() + m.end()) / 2.0) for m in _SC_COL.finditer(lines[h])]
    months = [(k, c) for k, c in cols if k != "DIF"]
    dif = next((c for k, c in cols if k == "DIF"), None)
    pitch = sum(months[i + 1][1] - months[i][1] for i in range(11)) / 11.0
    reach = SCUWCD_COLUMN_SHARE * pitch
    counts["column_pitch_chars"] = round(pitch, 1)

    def assign(tokens: list[tuple[str, float]]) -> dict:
        out: dict = {}
        for tok, c in tokens:
            ds = sorted((abs(c - mc), k) for k, mc in months)
            if ds[0][0] <= SCUWCD_ON_COLUMN_CHARS or (ds[0][0] <= reach and (len(ds) == 1 or ds[1][0] >= 2 * ds[0][0])):
                k = ds[0][1]
                if k in out:
                    counts["duplicate_cells"] += 1
                    continue
                out[k] = tok
            elif dif is not None and abs(c - dif) <= reach:
                counts["dif_tokens_ignored"] += 1
            elif c < months[0][1] - reach:
                counts["tokens_left_of_the_months"] += 1
            else:
                counts["values_unassigned"] += 1
        return out

    rows: list[dict] = []
    seen: set[str] = set()
    pending: dict | None = None
    for ln in lines[h + 1:]:
        if ln.strip().startswith("*"):
            break
        m = _SC_SWN.search(ln)
        toks = []
        for t in _SC_TOK.finditer(ln, m.end() if m else 0):
            tok = t.group().lower()
            tok = "_" if tok.startswith("_") else tok
            toks.append((tok, (t.start() + t.end()) / 2.0))
        if m:
            own = assign(toks) if toks else {}
            if pending and own and any(k in own for k in pending):
                counts["rows_with_values_above_and_beside"] += 1
            cells = {**(pending or {}), **own}
            pending = None
            swn = m.group(1).replace("-", "")
            if swn in seen:
                counts["duplicate_wells"] += 1
                continue
            seen.add(swn)
            counts["rows"] += 1
            depths: dict = {}
            marks: dict = {}
            for k, tok in cells.items():
                mo = SCUWCD_MONTHS[k]
                if tok in ("—", "-", "_", "no data"):
                    marks[mo] = tok
                    counts["marks"] += 1
                else:
                    depths[mo] = round(float(tok), 2)
                    counts["values_read"] += 1
            counts["months_blank"] += 12 - len(depths) - len(marks)
            rows.append({"state_well_number": swn, "printed_elevation_ft": float(m.group(2)), "depths": depths, "marks": marks})
        else:
            a = assign(toks) if toks else {}
            if a:
                if pending:
                    counts["values_lines_without_an_identity_line"] += 1
                pending = a
    if pending:
        counts["values_lines_without_an_identity_line"] += 1
    return rows, counts


def scuwcd() -> tuple[list[dict], dict]:
    """Sutton County UWCD (Edwards-Trinity Plateau) prints in its annual report the monthly depth to water at the wells of
    its water-level monitoring network — the owner, the state well number, the elevation and the twelve months — as the
    table under Management Objective 3.1. Read from the registry's cached extracts: 2016, 2017, 2018 and 2020 carry the
    table; the file the District's page links as its 2019 report is Kimble County GCD's; 2021 on print no table. Wells
    stand under their state well numbers, positioned by the GWDB; the owner column is never read."""
    gwdb = {}
    try:
        import pyarrow.parquet as pq  # noqa: PLC0415
        t = pq.read_table(os.path.join(ROOT, "data", "gwdb", "wells.parquet"), columns=["well", "lat", "lon", "land_elev_ft", "county", "aquifer"])
        gwdb = {r["well"]: r for r in t.to_pylist()}
    except Exception:
        gwdb = {}
    per_doc, refused = [], []
    by_well: dict[str, dict] = {}
    total: dict = {}
    for rec, text in _registry_documents("Sutton", SCUWCD_RAW):
        year = int(str(rec["label"])[:4])
        rows, counts = scuwcd_parse(text)
        if not counts["header_found"]:
            if re.search(r"KIMBLE GCD WATER LEVEL READINGS|Kimble County Water Level Monitoring", text):
                why = "the file the District's page links as this year's report is Kimble County GCD's (its text prints Kimble's water-level readings under Kimble's own title); it holds no Sutton County table"
            else:
                why = "the report prints no monthly water-level table (it lists the board meetings at which the water-level monitoring report was presented)"
            refused.append({**rec, "year": year, "why": why})
            continue
        for k, v in counts.items():
            if isinstance(v, int) and k != "column_pitch_chars" and not isinstance(v, bool):
                total[k] = total.get(k, 0) + v
        per_doc.append({**rec, "year": year, "rows": counts["rows"], "readings": counts["values_read"], "marks": counts["marks"], "months_blank": counts["months_blank"], "parse": counts})
        for r in rows:
            w = by_well.setdefault(r["state_well_number"], {"elevations": {}, "years": {}})
            w["elevations"][year] = r["printed_elevation_ft"]
            w["years"][year] = r
    wells_out = []
    elev_within_10, elev_max_diff, county_tally = 0, 0.0, {}
    for swn in sorted(by_well):
        w = by_well[swn]
        g = gwdb.get(swn) or {}
        elev = w["elevations"][max(w["elevations"])]
        if g.get("land_elev_ft") is not None:
            d = abs(elev - g["land_elev_ft"])
            elev_max_diff = max(elev_max_diff, d)
            elev_within_10 += 1 if d <= 10 else 0
        series, measurements = [], []
        for y in sorted(w["years"]):
            r = w["years"][y]
            lst = [r["depths"][mo] for mo in sorted(r["depths"])]
            for mo in sorted(set(r["depths"]) | set(r["marks"])):
                if mo in r["depths"]:
                    measurements.append({"date": f"{y}-{mo:02d}", "depth_to_water_ft": r["depths"][mo]})
                else:
                    measurements.append({"date": f"{y}-{mo:02d}", "depth_to_water_ft": None, "mark": r["marks"][mo]})
            if not lst:
                continue
            med = round(_median(lst), 2)
            series.append({"year": y, "depth_to_water_ft": med, "level_ft_msl": round(elev - med, 2), "readings": len(lst),
                           "first": f"{y}-{min(r['depths']):02d}", "last": f"{y}-{max(r['depths']):02d}", "saturated_thickness_ft": None,
                           "method": "the District's monthly reading (steel tape, E-line or an electronic sensor; the table does not say which per reading)", "water_use": None,
                           "remark": (f"{len(r['marks'])} month(s) marked without a reading" if r["marks"] else None)})
        county = g.get("county")
        county_tally[county or "(none)"] = county_tally.get(county or "(none)", 0) + 1
        wells_out.append({"district": SCUWCD, "state_well_number": swn, "key": swn, "state_well_number_from": "the report's 'WELL #' column (55-XX-XXX, TWDB's state well number with its hyphens)", "label": None,
                          "county": county, "county_from": "TWDB GWDB, by state well number" if county else "not in the GWDB",
                          "aquifer": g["aquifer"] if g.get("aquifer") and g["aquifer"] != "Unassigned" else "not stated",
                          "aquifer_from": "TWDB GWDB, by state well number" if g.get("aquifer") and g["aquifer"] != "Unassigned" else "the table names no aquifer and the GWDB row's is Unassigned" if g.get("aquifer") else "the table names no aquifer and the GWDB row carries none",
                          "lat": g.get("lat"), "lon": g.get("lon"), "coordinates": "TWDB GWDB, by state well number" if g.get("lat") is not None else "none printed and none in the GWDB",
                          "altitude_ft": elev, "altitude_from": "the report's ASL / Elev. column (the District's own figure; the GWDB's land elevation is compared in the store's meta)",
                          "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "series_kind": "median of the District's monthly depths to water as the water-level table in its annual report prints them for the year (feet below ground level, as the table's footnote says; a month printed as a mark or left blank has no reading)",
                          "series": series, "measurements": measurements})
    meta = {"service": f"{SCUWCD_PAGE} — each year's annual report (PDF), the monthly water-level table under Management Objective 3.1", "documents": per_doc, "reports_read": sorted(d["label"] for d in per_doc),
            "reports_refused": refused, "parse": total, "wells": len(wells_out), "wells_with_a_position": sum(1 for w in wells_out if w["lat"] is not None), "wells_in_the_gwdb": sum(1 for w in wells_out if gwdb.get(w["state_well_number"])),
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(1 for w in wells_out for m in w["measurements"] if m["depth_to_water_ft"] is not None),
            "months_marked_without_a_reading": sum(1 for w in wells_out for m in w["measurements"] if m["depth_to_water_ft"] is None),
            "years": [min(d["year"] for d in per_doc), max(d["year"] for d in per_doc)] if per_doc else None, "wells_by_county": county_tally,
            "elevation": {"printed_within_10_ft_of_the_gwdb": elev_within_10, "largest_difference_ft": round(elev_max_diff, 1), "carried": "the report's own elevation; a year row's level above sea level is that elevation less the year's median depth"},
            "public_evidence": "the District's own Annual Reports page (suttoncountyuwcd.org/annual-reports) links each year's PDF; read without login",
            "dropped_fields": ["OWNER — the table's first column (a person's, a ranch's, a company's or an agency's name), never read; the rows stand under state well numbers",
                               "DIF — the report's own January-to-December difference, a derived figure, ignored and counted"],
            "measurement": "depth to water in feet below ground level as the table prints it for each month (the table's footnote: measurements in feet below ground level; certain weather and well conditions inhibit collection and such months are blank or marked); a year row is the median of the year's monthly depths with the count; every month kept under measurements, dated to its month, a mark kept as printed"}
    return wells_out, meta


# ---------------------------------------------------------------- Sandy Land UWCD: the Well Depth Measurement Sheet in its annual reports
SLUWCD = "Sandy Land Underground Water Conservation District"
SLUWCD_PAGE = "https://www.sandylandwater.com/"
SLUWCD_RAW = os.path.join(ROOT, "data", "water", "raw", "sluwcd")
SLUWCD_REPORTS = {  # report year → (url on the District's own site, sha256 when first read, pages)
    2018: ("https://www.sandylandwater.com/wp-content/uploads/2019/06/Annual-Report-2018.pdf", "6f5fd38e7b46", 41),
    2019: ("https://www.sandylandwater.com/wp-content/uploads/2020/03/Annual-Report-2019.pdf", "fc2a7dfb79b4", 42),
    2020: ("https://www.sandylandwater.com/wp-content/uploads/2021/12/Annual-Report-2020.pdf", "23d677aed18c", 41),
    2021: ("https://www.sandylandwater.com/wp-content/uploads/2022/02/Annual-Report-2021.pdf", "f11cb353fd9f", 42),
    2022: ("https://www.sandylandwater.com/wp-content/uploads/2023/03/Annual-Report-2022.pdf", "2053c1adcfb7", 42),
    2023: ("https://www.sandylandwater.com/wp-content/uploads/2024/03/Annual-Report-2023.pdf", "4a3bc1abe60f", 42),
    2024: ("https://www.sandylandwater.com/wp-content/uploads/2025/02/Annual-Report-2024.pdf", "ea7846095828", 43),
    2025: ("https://www.sandylandwater.com/wp-content/uploads/2026/02/Annual-Report-2025.pdf", "0a57271d6979", 43),
}
SLUWCD_COLUMN_REACH_CHARS = 6.0  # a value stands on the year column whose header centre is nearest, within this many characters
_SL_TITLE = re.compile(r"Comparing\s+(\d{4})\s+and\s+(\d{4})\s*Measurements")
_SL_ROW = re.compile(r"^\s*(\d{2}-\d{2}-\d{3})\s+(.*?)\s*$")
_SL_NUM = re.compile(r"\d+\.\d+")


def sluwcd_document(year: int) -> tuple[dict, str]:
    """The District's annual report for a year — the PDF its own site serves, fetched once into SLUWCD_RAW, hashed, its
    layout text extracted with pdftotext (the 2025 report's extract is the production-report fetcher's where that
    registry already holds it)."""
    import hashlib  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    url, sha_first, pages_first = SLUWCD_REPORTS[year]
    os.makedirs(SLUWCD_RAW, exist_ok=True)
    pdf = os.path.join(SLUWCD_RAW, f"annual_report_{year}.pdf")
    txt = pdf[:-4] + ".txt"
    side = pdf + ".sha256.json"
    doc = {"year": year, "label": f"{year} Annual Report", "url": url, "linked_from": f"{SLUWCD_PAGE} (the site's media listing)", "sha256_when_first_read": sha_first, "pages_when_first_read": pages_first}
    if not os.path.exists(txt):
        reg_txt = None
        if os.path.exists(SETGCD_REGISTRY):
            with open(SETGCD_REGISTRY, encoding="utf-8") as fh:
                for d in json.load(fh).get("documents", []):
                    if d.get("url") == url and d.get("text_path") and os.path.exists(os.path.join(ROOT, d["text_path"])):
                        reg_txt = (os.path.join(ROOT, d["text_path"]), d)
        if reg_txt:
            with open(reg_txt[0], encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            with open(txt + ".part", "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(txt + ".part", txt)
            with open(side + ".part", "w", encoding="utf-8") as fh:
                json.dump({"sha256": reg_txt[1].get("sha256"), "bytes": reg_txt[1].get("bytes"), "pages": reg_txt[1].get("pages"), "from": "the production-report fetcher's registry"}, fh)
            os.replace(side + ".part", side)
        else:
            if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
                blob = _get(url)
                with open(pdf + ".part", "wb") as fh:
                    fh.write(blob)
                os.replace(pdf + ".part", pdf)
            subprocess.run(["pdftotext", "-layout", pdf, txt], check=True, timeout=600)
    if os.path.exists(pdf):
        with open(pdf, "rb") as fh:
            blob = fh.read()
        info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, timeout=120).stdout
        m = re.search(r"^Pages:\s+(\d+)", info, re.M)
        rec = {"sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob), "pages": int(m.group(1)) if m else None}
        with open(side + ".part", "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        os.replace(side + ".part", side)
    with open(side, encoding="utf-8") as fh:
        rec = json.load(fh)
    doc.update({"sha256": rec.get("sha256"), "bytes": rec.get("bytes"), "pages": rec.get("pages"), "pdf_retained": os.path.exists(pdf),
                "same_document_as_first_read": (None if not sha_first or not rec.get("sha256") else str(rec["sha256"]).startswith(sha_first))})
    with open(txt, encoding="utf-8", errors="replace") as fh:
        return doc, fh.read()


def sluwcd_parse(text: str) -> tuple[list[dict], dict]:
    """The 'Well Depth Measurement Sheet — Comparing YYYY and YYYY Measurements' in a Sandy Land UWCD annual report: a
    row is the state well number, the land-survey section (a number, or 'Block …, PSL') and up to two depths, one under
    each year's column; each page repeats a header naming the two years, whose centres in the layout text set the
    columns, and a depth stands on the year whose centre is nearest (within six characters) — else it is unassigned
    and counted. A well printed with no depth is in the network and unmeasured both years, counted. Returns the rows
    and the counts (with the two years the title names)."""
    counts: dict = {"title_found": False, "years": None, "rows": 0, "values_read": 0, "rows_without_a_value": 0, "values_unassigned": 0, "duplicate_wells": 0, "header_lines": 0}
    lines = text.split("\n")
    t = next((i for i, ln in enumerate(lines) if _SL_TITLE.search(ln)), None)
    if t is None:
        return [], counts
    m = _SL_TITLE.search(lines[t])
    assert m is not None
    y1, y2 = int(m.group(1)), int(m.group(2))
    counts["title_found"], counts["years"] = True, [y1, y2]
    cols: list[tuple[int, float]] = []
    rows: list[dict] = []
    seen: set[str] = set()
    started = False
    for ln in lines[t + 1:]:
        s = ln.strip()
        if not s or re.fullmatch(r"\d{1,3}", s) or s.startswith("\f") and not s.strip("\f"):
            continue
        hy = [(int(h.group()), (h.start() + h.end()) / 2.0) for h in re.finditer(r"\b(?:%d|%d)\b" % (y1, y2), ln)]
        r = _SL_ROW.match(ln)
        if not r and len(hy) == 2 and hy[0][0] == y1 and hy[1][0] == y2:
            cols = hy
            counts["header_lines"] += 1
            continue
        if not r:
            if re.search(r"Well\s+Depth\s+Measurement|Well\s+Number|Section|Measurement|Well\s+Section|Number\s+Number", ln):
                continue
            if started:
                break
            continue
        started = True
        swn = r.group(1).replace("-", "")
        if swn in seen:
            counts["duplicate_wells"] += 1
            continue
        seen.add(swn)
        counts["rows"] += 1
        vals = [(float(v.group()), (v.start() + v.end()) / 2.0) for v in _SL_NUM.finditer(ln)]
        section = _SL_NUM.sub("", r.group(2)).strip()
        depths: dict[int, float] = {}
        for v, c in vals:
            ds = sorted((abs(c - cc), yy) for yy, cc in cols) if cols else []
            if ds and ds[0][0] <= SLUWCD_COLUMN_REACH_CHARS and ds[0][1] not in depths:
                depths[ds[0][1]] = round(v, 2)
                counts["values_read"] += 1
            else:
                counts["values_unassigned"] += 1
        if not depths:
            counts["rows_without_a_value"] += 1
        rows.append({"state_well_number": swn, "section": section, "depths": depths})
    return rows, counts


def sluwcd() -> tuple[list[dict], dict]:
    """Sandy Land UWCD (Yoakum County; Ogallala) measures the wells of its water-level monitoring network each January
    and/or February and prints, in every annual report, a Well Depth Measurement Sheet comparing the year's depths with
    the year before's, well by state well number with its land-survey section. The 2018–2025 reports on the District's
    own site give 2017–2025; a year printed in two reports (this year's, and the next year's 'last year' column) is
    compared, the report of the measurement's own year kept where they differ, and the disagreement recorded. The 2023
    report is a scan without a text layer and is refused; its year is in the 2024 report's first column."""
    gwdb = {}
    try:
        import pyarrow.parquet as pq  # noqa: PLC0415
        t = pq.read_table(os.path.join(ROOT, "data", "gwdb", "wells.parquet"), columns=["well", "lat", "lon", "land_elev_ft", "county", "aquifer"])
        gwdb = {r["well"]: r for r in t.to_pylist()}
    except Exception:
        gwdb = {}
    docs, refused = [], []
    by_well: dict[str, dict] = {}
    printed: dict[tuple[str, int], list[tuple[int, float]]] = {}
    sections: dict[str, dict[int, str]] = {}
    for year in sorted(SLUWCD_REPORTS):
        doc, text = sluwcd_document(year)
        rows, counts = sluwcd_parse(text)
        if not counts["title_found"]:
            why = ("the report is a scan with no text layer (its pages are images), so its sheet is not read; the year's depths are the 2024 report's first column"
                   if len(text.strip()) < 200 else "the report prints no Well Depth Measurement Sheet the reader recognises")
            refused.append({**doc, "why": why})
            continue
        docs.append({**doc, "sheet_years": counts["years"], "rows": counts["rows"], "values_read": counts["values_read"], "rows_without_a_value": counts["rows_without_a_value"],
                     "values_unassigned": counts["values_unassigned"], "duplicate_wells": counts["duplicate_wells"], "header_lines": counts["header_lines"]})
        for r in rows:
            sections.setdefault(r["state_well_number"], {})[year] = r["section"]
            for y, v in r["depths"].items():
                printed.setdefault((r["state_well_number"], y), []).append((year, v))
    agree, disagree = 0, []
    for (swn, y), prints in printed.items():
        prints.sort()
        own = [v for ry, v in prints if ry == y]
        v = own[0] if own else prints[0][1]
        if len(prints) > 1:
            if all(abs(p[1] - prints[0][1]) < 0.005 for p in prints):
                agree += 1
            else:
                disagree.append({"state_well_number": swn, "year": y, "printed": [{"report": ry, "depth_to_water_ft": pv} for ry, pv in prints], "kept": v,
                                 "kept_from": f"the {y} report" if own else f"the {prints[0][0]} report (the earliest print)"})
        by_well.setdefault(swn, {})[y] = {"depth": v, "reports": [ry for ry, _ in prints]}
    wells_out = []
    county_tally: dict[str, int] = {}
    for swn in sorted(by_well):
        g = gwdb.get(swn) or {}
        elev = g.get("land_elev_ft")
        series = []
        measurements = []
        for y in sorted(by_well[swn]):
            v = by_well[swn][y]["depth"]
            series.append({"year": y, "depth_to_water_ft": v, "level_ft_msl": round(elev - v, 2) if elev is not None else None, "readings": None, "first": None, "last": None,
                           "saturated_thickness_ft": None, "method": None, "water_use": None, "remark": None,
                           "source": "the District's " + " and ".join(f"{ry} report" for ry in by_well[swn][y]["reports"])})
            measurements.append({"date": str(y), "depth_to_water_ft": v, "printed_in": by_well[swn][y]["reports"]})
        sec = sections.get(swn, {})
        latest_section = sec[max(sec)] if sec else None
        county = g.get("county")
        county_tally[county or "(none)"] = county_tally.get(county or "(none)", 0) + 1
        wells_out.append({"district": SLUWCD, "state_well_number": swn, "key": swn, "state_well_number_from": "the sheet's 'Well Number' column (TWDB's state well number with its hyphens)", "label": None,
                          "county": county, "county_from": "TWDB GWDB, by state well number" if county else "not in the GWDB",
                          "aquifer": g["aquifer"] if g.get("aquifer") and g["aquifer"] != "Unassigned" else "not stated",
                          "aquifer_from": "TWDB GWDB, by state well number" if g.get("aquifer") and g["aquifer"] != "Unassigned" else "the sheet names no aquifer and the GWDB row's is Unassigned" if g.get("aquifer") else "the sheet names no aquifer and the well is not in the GWDB",
                          "lat": g.get("lat"), "lon": g.get("lon"), "coordinates": "TWDB GWDB, by state well number" if g.get("lat") is not None else "none printed and none in the GWDB",
                          "altitude_ft": elev, "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "section": latest_section, "section_from": "the sheet's 'Section Number' column (the land-survey section the well is in; a block and survey where the sheet prints one)",
                          "series_kind": "one reading a year — the winter depth to water (feet) the District's Well Depth Measurement Sheet prints for the well (read each January and/or February, the sheet gives no date or method)",
                          "series": series, "measurements": measurements})
    years = sorted({y for w in by_well.values() for y in w})
    meta = {"service": f"{SLUWCD_PAGE} — each year's annual report (PDF, from the site's media listing), its 'Well Depth Measurement Sheet' comparing the year's winter depths with the year before's",
            "documents": docs, "reports_read": [d["label"] for d in docs], "reports_refused": refused,
            "wells": len(wells_out), "wells_with_a_position": sum(1 for w in wells_out if w["lat"] is not None), "wells_in_the_gwdb": sum(1 for w in wells_out if gwdb.get(w["state_well_number"])),
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out), "years": [years[0], years[-1]] if years else None,
            "years_printed_twice": {"agree": agree, "disagree": len(disagree)}, "reprint_disagreements": disagree,
            "wells_by_county": county_tally, "wells_by_years_held": {str(k): v for k, v in sorted(__import__("collections").Counter(len(w["series"]) for w in wells_out).items())},
            "public_evidence": "the District's own website (sandylandwater.com) serves each year's annual report as a PDF from its media library; read without login",
            "dropped_fields": ["nothing — the sheet prints the state well number, the land-survey section and the two years' depths, no name of any kind"],
            "measurement": "depth to water in feet as the sheet prints it, one reading a year (the District reads the network each January and/or February; the sheet gives no date, no method and no elevation); a well printed without a depth is in the network and unmeasured that year; a year printed in two reports is compared and the report of its own year kept",
            "county": "TWDB GWDB, by state well number (Yoakum County); a well not in the GWDB stands under its number with no position"}
    return wells_out, meta


# ---------------------------------------------------------------- Evergreen UWCD: the monthly monitor-well tables in its annual reports, under its District IDs
EUWCD = "Evergreen Underground Water Conservation District"
EUWCD_PAGE = "https://evergreenuwcd.org/"
EUWCD_RAW = os.path.join(ROOT, "data", "water", "raw", "euwcd")
EUWCD_MONTHS = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
                "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}
EUWCD_ON_CELL_CHARS = 2.0        # a value whose centre is within this many characters of a column's centre stands on it
EUWCD_COLUMN_SHARE = 0.45        # else within this share of the column pitch, with the next column at least twice as far
EUWCD_HEADER_GRID_SHARE = 0.9    # a table whose values stand on the header's cells less often than this is laid on its rows' own value columns instead
EUWCD_CLUSTER_GAP_CHARS = 4.0    # value centres closer than this belong to one column
EUWCD_REPRINT_TOLERANCE_FT = 0.15
EUWCD_EXCURSION_FT = 100.0
_EU_HEAD = re.compile(r"District ID\s+Well Name\s+County\s+Aquifer")
_EU_ROW = re.compile(r"^\s*(E[UI]WCD-\d{5})\s")
_EU_TOK = re.compile(r"\S+")
_EU_NUM = re.compile(r"-?\d+(?:\.\d+)?")
_EU_ZONE = re.compile(r"Outcrop|Subcrop")
_EU_COUNTY = re.compile(r"Wilson|Atascosa|Frio|Karnes", re.I)
_EU_AQ = re.compile(r"Gulf Coast-\S*|Queen City|Carrizo|Yegua|Sparta|Wilcox|Catahoula|Jasper")
_EU_AQ_TAIL = re.compile(r"Catahoula|Jasper|Burkeville|Wilcox")


def _eu_stands(c: float, grid: list, reach: float):
    ds = sorted((abs(c - gc), k) for k, gc in grid)
    if ds and (ds[0][0] <= EUWCD_ON_CELL_CHARS or (ds[0][0] <= reach and (len(ds) == 1 or ds[1][0] >= 2 * ds[0][0]))):
        return ds[0][1]
    return None


def euwcd_parse(text: str, table_year: int) -> tuple[list[dict], dict]:
    """The monitor-well table in an Evergreen UWCD annual report — 'District ID, Well Name, County, Aquifer, [Lattitude,
    Longitude, Surface Elevation (MSL), Outcrop/Subcrop,] Dec-YY, Jan … Dec, [year-to-year change]' — read from the layout
    text. The header's month cells set the column grid (a 'Dec-YY' cell is the year before's December); where fewer than
    90% of a table's values stand on those cells (the 2023 table, whose header sits off its columns), the rows' own value
    columns — clusters of the values' centres, each within one header pitch of its header cell, in the header's order —
    set it instead. A value stands on the column whose centre is nearest (within 2 characters, or within 45% of the
    pitch with the next column twice as far); a row any of whose values stands on no column, or two on one, is REFUSED
    whole and listed. The county, aquifer (joined from the line below where it wraps) and outcrop/subcrop word are read
    as printed; the Well Name column is never read. Returns the rows and the counts (with the table's unit: depth below
    ground, or water-surface elevation)."""
    lines = text.split("\n")
    counts: dict = {"header_found": False, "unit": None, "grid": None, "share_on_header_grid": None, "month_columns": 0, "rows": 0, "rows_refused": 0, "refused_ids": [],
                    "values_read": 0, "values_unassigned": 0, "duplicate_cells": 0, "trailing_columns_ignored": 0, "aquifer_joined_from_the_next_line": 0, "rows_without_a_surface_elevation": 0}
    h = next((i for i, ln in enumerate(lines) if _EU_HEAD.search(ln)), None)
    if h is None:
        return [], counts
    counts["header_found"] = True
    above = "\n".join(lines[max(0, h - 4):h])
    counts["unit"] = "depth below ground (ft BSG)" if "BSG" in above else "water-surface elevation (ft MSL)" if "MSL" in above else "not stated"
    hl = lines[h]
    cols: list[tuple[str, object, float]] = []
    for m in _EU_TOK.finditer(hl):
        t = m.group()
        c = (m.start() + m.end()) / 2.0
        tl = t.lower().rstrip(",")
        if re.fullmatch(r"(dec|nov)-\d\d", tl):
            cols.append(("month", (2000 + int(tl[-2:]), EUWCD_MONTHS[tl[:3]]), c))
        elif tl in EUWCD_MONTHS:
            cols.append(("month", (table_year, EUWCD_MONTHS[tl]), c))
        elif tl.startswith("latt"):
            cols.append(("lat", None, c))
        elif tl.startswith("longi"):
            cols.append(("lon", None, c))
        elif tl == "(msl)":
            cols.append(("elev", None, c))
        else:
            cols.append(("other", t, c))
    months = [(k, c) for kind, k, c in cols if kind == "month"]
    fixed = [(kind, c) for kind, k, c in cols if kind in ("lat", "lon", "elev")]
    counts["month_columns"] = len(months)
    if len(months) < 12:
        return [], counts
    raw: list[dict] = []
    i = h + 1
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("Figure") or (raw and "Appendix" in ln) or (raw and re.match(r"^\s*\d\w?\.\s", ln)):
            break
        m = _EU_ROW.match(ln)
        if m:
            cm = _EU_COUNTY.search(ln)
            am = _EU_AQ.search(ln)
            zm = _EU_ZONE.search(ln)
            start = am.end() if am else (cm.end() if cm else m.end())
            row: dict = {"id": m.group(1), "county": cm.group().title() if cm else None, "aquifer": am.group() if am else None, "zone": zm.group() if zm else None,
                         "lat": None, "lon": None, "surface_elevation_ft": None, "values": []}
            for t in _EU_NUM.finditer(ln, start):
                v, c = float(t.group()), (t.start() + t.end()) / 2.0
                fd = sorted((abs(c - fc), kind) for kind, fc in fixed) if fixed else []
                if fd and fd[0][0] <= 6:
                    row[{"lat": "lat", "lon": "lon", "elev": "surface_elevation_ft"}[fd[0][1]]] = v
                else:
                    row["values"].append((v, c))
            if row["aquifer"] and row["aquifer"].endswith("-") and i + 1 < len(lines) and not _EU_ROW.match(lines[i + 1]):
                nm = _EU_AQ_TAIL.search(lines[i + 1])
                if nm:
                    row["aquifer"] += nm.group()
                    counts["aquifer_joined_from_the_next_line"] += 1
            raw.append(row)
        i += 1
    hp = sorted(months[j + 1][1] - months[j][1] for j in range(len(months) - 1))[len(months) // 2]
    hreach = EUWCD_COLUMN_SHARE * hp
    allc = sorted(c for r in raw for v, c in r["values"])
    clusters: list[list[float]] = []
    for c in allc:
        if clusters and c - clusters[-1][-1] <= EUWCD_CLUSTER_GAP_CHARS:
            clusters[-1].append(c)
        else:
            clusters.append([c])
    cgrid = [sum(cl) / len(cl) for cl in clusters]
    total = sum(len(r["values"]) for r in raw)
    on_header = sum(1 for r in raw for v, c in r["values"] if _eu_stands(c, months, hreach) is not None)
    hs = on_header / total if total else 1.0
    counts["share_on_header_grid"] = round(hs, 3)
    grid: list = months
    reach = hreach
    counts["grid"] = "the header's cells"
    if hs < EUWCD_HEADER_GRID_SHARE and len(cgrid) >= len(months) and all(abs(cgrid[j] - months[j][1]) <= hp for j in range(len(months))):
        cp = sorted(cgrid[j + 1] - cgrid[j] for j in range(len(cgrid) - 1))[(len(cgrid) - 1) // 2]
        grid = [(months[j][0], cgrid[j]) for j in range(len(months))] + [(("trailing", j), cgrid[len(months) + j]) for j in range(len(cgrid) - len(months))]
        reach = EUWCD_COLUMN_SHARE * cp
        counts["grid"] = "the rows' own value columns (the header sits off them)"
    last_month_c = grid[len(months) - 1][1]
    rows: list[dict] = []
    for r in raw:
        cells: dict = {}
        bad = False
        for v, c in r["values"]:
            k = _eu_stands(c, grid, reach)
            if k is None:
                if c > last_month_c + reach:
                    counts["trailing_columns_ignored"] += 1
                    continue
                bad = True
                counts["values_unassigned"] += 1
                continue
            if isinstance(k, tuple) and k and k[0] == "trailing":
                counts["trailing_columns_ignored"] += 1
                continue
            if k in cells:
                bad = True
                counts["duplicate_cells"] += 1
                continue
            cells[k] = v
        counts["rows"] += 1
        if bad:
            counts["rows_refused"] += 1
            counts["refused_ids"].append(r["id"])
            r["refused"], r["cells"] = True, {}
        else:
            r["refused"], r["cells"] = False, cells
            counts["values_read"] += len(cells)
        if counts["unit"].startswith("water-surface") and r["surface_elevation_ft"] is None and cells:
            counts["rows_without_a_surface_elevation"] += 1
        rows.append(r)
    return rows, counts


def euwcd() -> tuple[list[dict], dict]:
    """Evergreen UWCD (Atascosa, Frio, Karnes and Wilson counties; Carrizo-Wilcox, Queen City, Gulf Coast, Yegua) prints
    in its annual report the monthly water levels at its monitoring wells under its own District IDs — 2023 as depth
    below ground, 2024 and 2025 as water-surface elevation with the well's position and surface elevation (depth is the
    surface elevation less the printed elevation). Wells stand under the District ID; the Well Name column (owners',
    companies' and places' names) is never read. A month printed in two tables (the year's December, and the next
    table's Dec-YY) is compared and the table of the reading's own year kept. A reading a hundred feet or more from
    its well's median is kept as printed and counted. The 2022 report's tables, keyed by owners' names with no District
    ID, are refused."""
    docs_out, refused_docs = [], []
    wells: dict[str, dict] = {}
    printed: dict[tuple[str, int, int], list[tuple[int, float, float, str]]] = {}
    ids_twice: list[dict] = []
    above_surface: list[dict] = []
    for rec, text in _registry_documents("Evergreen", EUWCD_RAW):
        year = int(str(rec["label"])[:4])
        rows, counts = euwcd_parse(text, year)
        if not counts["header_found"] or counts["month_columns"] < 12:
            refused_docs.append({**rec, "year": year, "why": "the report prints its monitor-well tables under owners' names with no District ID column (a row is 'WELL OWNER, AQUIFER, COUNTY, JAN … DEC'), so no well can stand under a nonpersonal identifier; not read"
                                 if "WELL OWNER" in text else "no monitor-well table with a District ID column found"})
            continue
        docs_out.append({**rec, "year": year, **{k: v for k, v in counts.items() if k != "header_found"}})
        seen_pos: dict[str, tuple] = {}
        for r in rows:
            key = r["id"]
            pos = (r["lat"], r["lon"])
            if key in seen_pos and pos != seen_pos[key] and None not in pos and None not in seen_pos[key]:
                key = f"{r['id']}-b"
                ids_twice.append({"id": r["id"], "table": year, "second_row_keyed": key, "positions": [seen_pos[r["id"]], pos]})
            seen_pos.setdefault(key, pos)
            w = wells.setdefault(key, {"id": r["id"], "county": {}, "aquifer": {}, "zone": {}, "pos": {}, "surface": {}, "refused_in": []})
            if r["county"]:
                w["county"][year] = r["county"]
            if r["aquifer"]:
                w["aquifer"][year] = r["aquifer"]
            if r["zone"]:
                w["zone"][year] = r["zone"]
            if r["lat"] is not None and r["lon"] is not None:
                w["pos"][year] = (r["lat"], r["lon"])
            if r["surface_elevation_ft"] is not None:
                w["surface"][year] = r["surface_elevation_ft"]
            if r["refused"]:
                w["refused_in"].append(year)
                continue
            if counts["unit"].startswith("water-surface") and r["surface_elevation_ft"] is not None and any(v > r["surface_elevation_ft"] for v in r["cells"].values()):
                above_surface.append({"key": key, "table": year, "surface_elevation_ft_msl": r["surface_elevation_ft"], "months_printed": len(r["cells"]),
                                      "months_above_the_surface": sum(1 for v in r["cells"].values() if v > r["surface_elevation_ft"]),
                                      "printed": {f"{yy}-{mo:02d}": v for (yy, mo), v in sorted(r["cells"].items())}})
                w["refused_in"].append(year)
                continue
            for (yy, mo), v in r["cells"].items():
                if counts["unit"].startswith("depth"):
                    depth, kind = v, "depth below ground (ft BSG)"
                else:
                    if r["surface_elevation_ft"] is None:
                        continue
                    depth, kind = round(r["surface_elevation_ft"] - v, 2), "water-surface elevation (ft MSL)"
                printed.setdefault((key, yy, mo), []).append((year, depth, v, kind))
    agree, disagree = 0, []
    readings: dict[str, dict[tuple[int, int], dict]] = {}
    for (key, yy, mo), prints in printed.items():
        prints.sort()
        own = [p for p in prints if p[0] == yy]
        keep = own[0] if own else prints[0]
        if len(prints) > 1:
            if all(abs(p[1] - prints[0][1]) <= EUWCD_REPRINT_TOLERANCE_FT for p in prints):
                agree += 1
            else:
                disagree.append({"key": key, "month": f"{yy}-{mo:02d}", "printed": [{"table": p[0], "depth_to_water_ft": p[1], "as_printed": p[2], "unit": p[3]} for p in prints],
                                 "kept": keep[1], "kept_from": f"the {keep[0]} table"})
        readings.setdefault(key, {})[(yy, mo)] = {"depth": keep[1], "printed": keep[2], "unit": keep[3], "table": keep[0]}
    wells_out = []
    exc_total, exc_wells, exc_by_month = 0, 0, {}
    county_tally: dict[str, int] = {}
    aq_tally: dict[str, int] = {}
    poly_agree, poly_disagree, poly_none = 0, 0, 0
    without = []
    for key in sorted(wells):
        w = wells[key]
        rd = readings.get(key, {})
        years = sorted({yy for yy, mo in rd})
        if not years:
            without.append({"id": key, "refused_in_tables": w["refused_in"], "why": "every row printed for this id was refused (its values stand on no column) or its every month is blank"})
            continue
        latest = max(w["pos"]) if w["pos"] else None
        lat, lon = w["pos"][latest] if latest else (None, None)
        surface = w["surface"][max(w["surface"])] if w["surface"] else None
        county = w["county"][max(w["county"])] if w["county"] else None
        aquifer = w["aquifer"][max(w["aquifer"])] if w["aquifer"] else None
        zone = w["zone"][max(w["zone"])] if w["zone"] else None
        if lat is not None:
            pc = _county_of_levels(lon, lat)
            if pc is None:
                poly_none += 1
            elif county and pc == county:
                poly_agree += 1
            else:
                poly_disagree += 1
        depths_all = [x["depth"] for x in rd.values()]
        med_all = _median(depths_all) if depths_all else None
        exc_here = 0
        series, measurements = [], []
        for yy in years:
            ms = sorted(mo for (y2, mo) in rd if y2 == yy)
            lst = [rd[(yy, mo)]["depth"] for mo in ms]
            n_exc = sum(1 for v in lst if med_all is not None and abs(v - med_all) > EUWCD_EXCURSION_FT)
            exc_here += n_exc
            for mo in ms:
                x = rd[(yy, mo)]
                measurements.append({"date": f"{yy}-{mo:02d}", "depth_to_water_ft": x["depth"], "as_printed": x["printed"], "printed_as": x["unit"], "table": x["table"]})
                if med_all is not None and abs(x["depth"] - med_all) > EUWCD_EXCURSION_FT:
                    exc_by_month[f"{yy}-{mo:02d}"] = exc_by_month.get(f"{yy}-{mo:02d}", 0) + 1
            med = round(_median(lst), 2)
            series.append({"year": yy, "depth_to_water_ft": med, "level_ft_msl": round(surface - med, 2) if surface is not None else None, "readings": len(lst),
                           "first": f"{yy}-{ms[0]:02d}", "last": f"{yy}-{ms[-1]:02d}", "saturated_thickness_ft": None,
                           "method": "the District's monthly reading (e-line, sonic meter or pressure transducer; the table does not say which per reading)", "water_use": None,
                           "remark": (f"{n_exc} reading(s) more than {EUWCD_EXCURSION_FT:.0f} ft from the well's median, kept as printed" if n_exc else None)})
        if exc_here:
            exc_wells += 1
            exc_total += exc_here
        county_tally[county or "(none)"] = county_tally.get(county or "(none)", 0) + 1
        aq_tally[aquifer or "(none)"] = aq_tally.get(aquifer or "(none)", 0) + 1
        wells_out.append({"district": EUWCD, "state_well_number": None, "key": f"euwcd-{key}", "state_well_number_from": None,
                          "label": f"the District's own well id {key} (its District ID column{'; printed EIWCD in the table' if key.startswith('EIWCD') else ''}{'; the second row the table prints under this id' if key.endswith('-b') else ''})",
                          "county": county, "county_from": "the table's County column" if county else "the table prints none",
                          "aquifer": aquifer or "not stated", "aquifer_from": "the table's Aquifer column" if aquifer else "the table prints none",
                          "zone": zone, "zone_from": "the table's Outcrop/Subcrop column (2025)" if zone else None,
                          "lat": lat, "lon": lon, "coordinates": f"the table's own Lattitude and Longitude columns ({latest})" if latest else "none printed (the 2023 table carries no position and no later table lists this id)",
                          "altitude_ft": surface, "altitude_from": "the table's Surface Elevation (MSL) column (the District's own figure)" if surface is not None else None,
                          "base_of_aquifer_depth_ft": None, "measuring_point_ft": None, "well_depth_ft": None,
                          "series_kind": "median of the District's monthly depths to water as the monitor-well table in its annual report prints them (2023 as depth below ground; 2024 on as the water-surface elevation less the surface elevation the table prints for the well; a month the table leaves blank has no reading)",
                          "series": series, "measurements": measurements, "refused_in_tables": sorted(set(w["refused_in"])) or None})
    meta = {"service": f"{EUWCD_PAGE} — each year's annual report (PDF), its monthly monitor-well table (Appendix B in 2023; Management Objective 1.d in 2024 and 2025)", "documents": docs_out,
            "reports_read": [d["label"] for d in docs_out], "reports_refused": refused_docs,
            "wells": len(wells_out), "wells_with_a_position": sum(1 for w in wells_out if w["lat"] is not None), "wells_with_a_surface_elevation": sum(1 for w in wells_out if w["altitude_ft"] is not None),
            "readings": sum(len(w["series"]) for w in wells_out), "measurements": sum(len(w["measurements"]) for w in wells_out),
            "years": [min(x["year"] for w in wells_out for x in w["series"]), max(x["year"] for w in wells_out for x in w["series"])] if wells_out else None,
            "months_printed_twice": {"agree": agree, "disagree": len(disagree)}, "reprint_disagreements": disagree,
            "readings_over_100_ft_from_the_well_median": {"readings": exc_total, "wells": exc_wells, "by_month": dict(sorted(exc_by_month.items())),
                                                          "note": "kept as printed and never corrected; a year row is a median, so one such reading does not move it"},
            "ids_printed_twice": ids_twice, "wells_not_listed_for_want_of_a_reading": without,
            "rows_with_an_elevation_printed_above_the_surface": {"count": len(above_surface), "rows": above_surface, "note": "a row any of whose water-surface elevations lies above the row's own printed surface elevation (a negative depth at a well the table does not call flowing) is refused whole and kept here as printed"},
            "wells_by_county": county_tally, "aquifers": aq_tally,
            "county_polygons": {"agree_with_the_printed_county": poly_agree, "disagree": poly_disagree, "no_polygon": poly_none},
            "public_evidence": "the District's own website (evergreenuwcd.org) publishes each year's annual report as a PDF; read without login",
            "dropped_fields": ["Well Name — the table's second column (an owner's, a company's or a place's name), never read; the rows stand under the District IDs",
                               "the year-to-year change and average columns — derived figures, ignored and counted"],
            "measurement": "2023: depth to water in feet below ground as the table prints it; 2024 and 2025: the water-surface elevation (ft MSL) as printed, carried as a depth by subtracting it from the surface elevation the same row prints; one value a month, a blank month no reading; a row any of whose values stands on no column is refused whole and listed",
            "county": "the table's County column (the District's own; the county polygons at the printed position agree at every positioned well or the disagreement is counted)"}
    return wells_out, meta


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
    if not only or only == "hgcd":
        w, m = hgcd()
        wells.extend(w)
        parts["hgcd_monitor_wells"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Headwaters"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("hgcd")})
    if not only or only == "bvgcd":
        w, m = bvgcd()
        wells.extend(w)
        parts["bvgcd_water_levels"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Brazos Valley"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("bvgcd")})
    if not only or only == "cpgcd":
        w, m = cpgcd()
        wells.extend(w)
        parts["cpgcd_monitor_wells"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Coastal Plains"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("cpgcd")})
    if not only or only == "cuwcd":
        w, m = cuwcd()
        wells.extend(w)
        parts["cuwcd_monitor_wells"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Clearwater"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("cuwcd")})
    if not only or only == "pcgcd":
        w, m = pcgcd()
        wells.extend(w)
        parts["pcgcd_monitor_wells"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Panola"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("pcgcd")})
    if not only or only == "setgcd":
        w, m = setgcd()
        wells.extend(w)
        parts["setgcd_static_levels"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Southeast Texas"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("setgcd")})
    if not only or only == "posgcd":
        w, m = posgcd()
        wells.extend(w)
        parts["posgcd_network_2023"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Post Oak Savannah"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("posgcd")})
    if not only or only == "scuwcd":
        w, m = scuwcd()
        wells.extend(w)
        parts["scuwcd_monthly_levels"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Sutton County"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("scuwcd")})
    if not only or only == "sluwcd":
        w, m = sluwcd()
        wells.extend(w)
        parts["sluwcd_well_depth_sheets"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Sandy Land"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("sluwcd")})
    if not only or only == "euwcd":
        w, m = euwcd()
        wells.extend(w)
        parts["euwcd_monthly_tables"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Evergreen"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("euwcd")})
    if not only or only == "lpgcd":
        try:
            w, m = lpgcd()
        except NotHeldHere as e:
            prior = held or _committed()
            w = [x for x in prior.get("wells", []) if x["district"].startswith("Lost Pines")]
            m = {**((prior.get("meta") or {}).get("sources") or {}).get("lpgcd_water_levels", {}), "carried_from_the_committed_store": str(e)} if w else None
        wells.extend(w)
        if m:
            parts["lpgcd_water_levels"] = m
    elif held:
        wells.extend(x for x in held["wells"] if x["district"].startswith("Lost Pines"))
        parts.update({k: v for k, v in held["meta"]["sources"].items() if k.startswith("lpgcd")})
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
    # A rebuild of one source re-reads that source only: the store's read date stays the other sources' (round 10, step 88).
    read = (held.get("meta") or {}).get("retrieved") if only and held else None
    meta = {"version": "district-water-levels-1", "built": _dt.date.today().isoformat(), "retrieved": read or _dt.date.today().isoformat(),
            **({"rebuilt_alone": {only: _dt.date.today().isoformat()}} if read else {}),
            "sources": parts, "wells": len(wells), "districts": sorted({w["district"] for w in wells}),
            "series_note": "HPWD, SPUWCD and PGCD rows are one reading a year (HPWD's in winter, its years before 2016 from the history table behind its public map, marked as such; PGCD states no month); Middle Pecos rows are a calendar year's median of near-daily telemetry, with the count and dates; Mid-East Texas rows are dated field readings (most wells one, filed by the driller at completion), a year's median where a year has several, with the measurer and method words; Hickory rows are one reading a year from the District's own layers (spring or fall, the method not stated); Headwaters rows are the year's median of the District's monthly static levels from its history sheets (readings counted, depth from the sheet's surface elevation) with the current month from its monthly table; Brazos Valley rows are a year's median of the District's dated field readings from its 2020–21 workbook and its 2022–2025 dashboard screenshots (OCR'd, checked against the workbook), every dated reading kept under measurements, no position published; Coastal Plains rows are a year's median of the monthly depths the District's own monitor-well report prints (2005 onward, with the report's positions, casing, depth and slotting), every dated reading kept under measurements — Clearwater UWCD's rows are year medians of the readings its annual report tabulates (quarterly, monthly at some wells, daily at the wells it or TWDB monitors continuously), every dated reading kept; Panola County GCD's rows are year medians of the monthly depths its annual reports' tables print (2017, 2023 and 2024 read from the text layer; the other years' tables printed as pictures, a scan or without identifiers and refused), every monthly reading kept and dated to its month; Southeast Texas GCD's rows are year medians of the spring and fall static levels its annual reports tabulate (2019–2025, depth below land surface from the measuring point and its height, the method kept), every dated reading kept; Post Oak Savannah GCD's rows are the one 2023 reading per well its Well Monitoring Network Annual Summary prints (the District's own id, position, date, depth, method and aquifer), a snapshot of the network and not a history; Sutton County UWCD's rows are year medians of the monthly depths the water-level table in its annual reports prints (2016–2018 and 2020; feet below ground level, the District's own elevations), every month kept and dated to its month, a month without a reading kept as the mark printed; Sandy Land UWCD's rows are one winter reading a year from the Well Depth Measurement Sheets in its 2018–2025 annual reports (2017–2025; a year printed in two reports compared, the report of its own year kept); Evergreen UWCD's rows are year medians of the monthly readings the monitor-well tables in its 2023–2025 annual reports print under the District's own IDs (2023 as depth below ground, 2024 on as the water-surface elevation less the printed surface elevation), every month kept with its printed value and unit; Lost Pines GCD's rows are year medians of the dated readings in the water-level file the District sent in answer to a records request (2026-11-02), from its own, TWDB's, well owners' and others' measurements, every dated reading kept with its source as a class",
            "readings": sum(len(w["series"]) for w in wells),
            "is_not": "a measured water level at one well on one day a year — not a yield, not pumping, not a permit, and a change at a "
                      "well is not a change at any parcel; the county roll-up is a median over the District's own wells",
            "retention": "state well numbers are TWDB's public keys and are kept; district well ids, permit numbers, owners, measurers' names and comment "
                         "fields are dropped at the row (Brazos Valley's wells stand under opaque keys; Clearwater's unnumbered columns under their table position, its report's owner names never read; Panola County's wells under the District's own well ids, which its table prints in place of any name; Southeast Texas's technician column dropped at the row; Post Oak Savannah's wells under the District's own ids, its summary printing no name — its 2024 and 2025 inventories, which print owners' names, are not read; Sutton County's wells under their state well numbers, the table's OWNER column never read; Sandy Land's sheets print no name — the state well number, the land-survey section and the depths; Evergreen's wells under the District's own IDs, the table's Well Name column never read; Lost Pines's wells under the District's own ids, each reading's note kept only as the source class it names)",
            "access": "public ArcGIS REST services, a public item, and the PDFs, workbook and screenshot zips a district's own website links, read without login; counts checked against the service's own count where one is served"}
    return {"meta": meta, "rollup": rollup, "wells": wells}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["hpwd", "spuwcd", "mpgcd", "pgcd", "metgcd", "hickory", "hgcd", "bvgcd", "cpgcd", "cuwcd", "pcgcd", "setgcd", "posgcd", "scuwcd", "sluwcd", "euwcd", "lpgcd"])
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
