"""The nearest observation well in a district's own water-level network, and
how its water table has moved — from data/water/district_water_levels.json
(build_district_water_levels.py), read at render time from a centroid.

Two districts publish their networks through public services: High Plains
UWCD (1,309 wells, winter readings 2016–2026) and South Plains UWCD (139
wells, 2014–2025). Where a parcel sits within 10 km of one of their wells the
line says which well, how far, what it read first and last, and the county ×
aquifer median over the District's own wells — so a parcel on the Ogallala
in Hale County can be told the water table there fell N feet over the
District's span, at a named public well, measured, not modelled.

A reading is one measured depth on one winter day; a change at a well is not
a change at the parcel; and nothing here is a yield, a pumping figure or a
permit.
"""
from __future__ import annotations

import functools
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_water_levels.json")
RADIUS_KM = 10.0


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    return packedrows.load(PATH, "wells", at=("lat", "lon"))


@functools.lru_cache(maxsize=1)
def _placed() -> frozenset:
    """The districts with a well the nearest-well path can render: a position, and two year rows."""
    return frozenset(w["district"] for w in _load().get("wells") or [] if w.get("lat") is not None
                     and sum(1 for x in w.get("series") or [] if x.get("depth_to_water_ft") is not None) >= 2)


def reload() -> None:
    _load.cache_clear()
    _placed.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _km(lat1, lon1, lat2, lon2) -> float:
    return pointgrid.distance_m(lat1, lon1, lat2, lon2) / 1000.0   # along the GRS80 ellipsoid (round 7, step 62)


def nearest(lat, lon, radius_km: float = RADIUS_KM) -> dict | None:
    """The nearest well with at least two readings within the radius."""
    d = _load()
    if not d or lat is None or lon is None:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    best = None
    wells = d.get("wells") or []
    for w in (wells[i] for i in packedrows.close(wells, lat, lon, 0.12, 0.12)):
        s = [x for x in w.get("series") or [] if x.get("depth_to_water_ft") is not None]
        if len(s) < 2:
            continue
        km = _km(lat, lon, w["lat"], w["lon"])
        if km <= radius_km and (best is None or km < best[0]):
            best = (km, w, s)
    if not best:
        return None
    km, w, s = best
    return {"km": round(km, 2), "well": w, "first": s[0], "last": s[-1], "readings": len(s)}


def nearest_single(lat, lon, radius_km: float = RADIUS_KM) -> dict | None:
    """The nearest positioned well with exactly ONE year row within the radius — read only where nearest() finds no well
    with two or more, so a district's single-visit wells (a network snapshot, a driller's reading at completion, a
    programme's first year) still say what was measured near a parcel, with no change claimed."""
    d = _load()
    if not d or lat is None or lon is None:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    best = None
    wells = d.get("wells") or []
    for w in (wells[i] for i in packedrows.close(wells, lat, lon, 0.12, 0.12)):
        s = [x for x in w.get("series") or [] if x.get("depth_to_water_ft") is not None]
        if len(s) != 1:
            continue
        km = _km(lat, lon, w["lat"], w["lon"])
        if km <= radius_km and (best is None or km < best[0]):
            best = (km, w, s)
    if not best:
        return None
    km, w, s = best
    return {"km": round(km, 2), "well": w, "only": s[0]}


def rollup(district: str, county, aquifer) -> dict | None:
    def _k(x):
        return "".join(ch for ch in str(x or "").lower() if ch.isalpha())
    for r in _load().get("rollup") or []:
        if r["district"] == district and _k(r.get("county")) == _k(county) and _k(r["aquifer"]) == _k(str(aquifer or "").split(" (")[0]):
            return r
    return None


def _norm_district(name) -> str:
    n = re.sub(r"\s+", " ", str(name or "")).strip().upper()
    n = n.replace("GROUNDWATER CONSERVATION DISTRICT", "GCD").replace("UNDERGROUND WATER CONSERVATION DISTRICT", "UWCD")
    return re.sub(r"[^A-Z0-9 ]", "", n)


def county_rollups(gcd, county) -> list[dict]:
    """The county × aquifer roll-ups of the district under the parcel, for a district whose published wells carry NO
    position the nearest-well path can render (Brazos Valley GCD's wells have none; Panola County GCD's one GWDB-positioned
    well holds a single year): matched by the district's name under any spelling and the parcel's county."""
    d = _load()
    if not d or not gcd or not county:
        return []
    key = _norm_district(gcd)
    cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I).lower()
    out = []
    for r in d.get("rollup") or []:
        if _norm_district(r["district"]) != key or (r.get("county") or "").lower() != cty:
            continue
        if r["district"] in _placed():
            continue  # a district with a located well the nearest-well path can render (two year rows) is rendered there, not here
        out.append(r)
    return out


def county_clause(gcd, county, aquifer=None) -> str:
    """For a district that publishes its measurements without positions: the county's roll-up for the aquifer mapped under
    the parcel first, then the county's other aquifers — the District's own wells somewhere in the county, never one near
    the parcel."""
    rs = county_rollups(gcd, county)
    if not rs:
        return ""
    d = _load()
    dist = rs[0]["district"]
    srcs = d.get("meta", {}).get("sources", {}) or {}
    if dist.startswith("Panola"):
        src, short = srcs.get("pcgcd_monitor_wells") or {}, "Panola County GCD"
        what = (f"the monthly monitor-well tables in its annual reports ({', '.join(str(y) for y in src.get('reports_read') or [])} read from the text layer; "
                f"{len(src.get('reports_refused') or [])} other years' tables printed as pictures, a scan or without well identifiers, not read)")
        no_position = ("The District's table prints no position for these wells (its one id the GWDB confirms carries a single year), so this is the county's roll-up over its own network, "
                       "not a reading at any well near this parcel; a year's figure is the median of the monthly depths the table prints")
    else:
        src, short = srcs.get("bvgcd_water_levels") or {}, ("Brazos Valley GCD" if dist.startswith("Brazos Valley") else dist)
        what = "its 2020–21 workbook and its 2022–2025 dashboard screenshots"
        no_position = ("The District publishes no position for these wells, so this is the county's roll-up over its own network, not a reading at any well near this parcel; "
                       "a year's figure is the median of the District's dated readings")
    cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    aq = (str(aquifer or "").split(" (")[0]).strip().lower()
    # the District files its wells by formation; a parcel is stamped with TWDB's aquifer name — the members of the system
    units = {"carrizo-wilcox": {"carrizo", "simsboro", "calvert bluff", "hooper"}, "carrizo wilcox": {"carrizo", "simsboro", "calvert bluff", "hooper"},
             "queen city": {"queen city"}, "sparta": {"sparta"}, "yegua-jackson": {"yegua-jackson"}, "yegua jackson": {"yegua-jackson"},
             "brazos river alluvium": {"brazos river alluvium"}}.get(aq, {aq} if aq else set())
    mine = [r for r in rs if r["aquifer"].lower() in units]
    others = [r for r in rs if r not in mine]

    def one(r, lead=""):
        ch = r["median_change_in_depth_to_water_ft"]
        aqw = "monitor wells (the table names no aquifer)" if r["aquifer"] in ("not stated", "") else f"{r['aquifer']} well{'s' if r['wells'] != 1 else ''}"
        return (f"{lead}{r['wells']} {aqw} measured {r['span']}, median change "
                f"{'+' if ch > 0 else ''}{ch:.1f} ft of depth to water ({r['wells_deeper']} deeper, {r['wells_shallower']} shallower)")
    bits = []
    if mine:
        bits.append("for the aquifer mapped here" + (f" ({aquifer}, whose formations the District files separately)" if len(mine) > 1 else "") + ": " + "; ".join(one(r) for r in mine))
    if others:
        bits.append(("other aquifers the District measures in the county: " if mine else "") + "; ".join(one(r) for r in others[:6]))
    if not bits:
        return ""
    yrs = src.get("years") or []
    period = f"{yrs[0]}–{yrs[1]}" if len(yrs) == 2 else "the years it publishes"
    return (f"; {short}'s own monitoring-well measurements — {what} ({src.get('measurements', 0):,} dated readings at "
            f"{src.get('wells', 0)} wells, {period}; read {meta().get('retrieved')}) — in {cty} County: " + " · ".join(bits)
            + f". {no_position}, and a change in depth to water is not the water table under this parcel, not a yield and not a pumping figure")


def _short(dist: str) -> str:
    return ("High Plains UWCD" if dist.startswith("High Plains") else "South Plains UWCD" if dist.startswith("South Plains")
            else "Middle Pecos GCD" if dist.startswith("Middle Pecos") else "Panhandle GCD" if dist.startswith("Panhandle")
            else "Mid-East Texas GCD" if dist.startswith("Mid-East") else "Hickory UWCD" if dist.startswith("Hickory")
            else "Headwaters GCD" if dist.startswith("Headwaters") else "Coastal Plains GCD" if dist.startswith("Coastal Plains")
            else "Clearwater UWCD" if dist.startswith("Clearwater") else "Panola County GCD" if dist.startswith("Panola")
            else "Southeast Texas GCD" if dist.startswith("Southeast Texas") else "Post Oak Savannah GCD" if dist.startswith("Post Oak Savannah") else "Sutton County UWCD" if dist.startswith("Sutton County") else "Sandy Land UWCD" if dist.startswith("Sandy Land") else "Evergreen UWCD" if dist.startswith("Evergreen") else "Lost Pines GCD" if dist.startswith("Lost Pines") else dist)


def _ident(w: dict) -> str:
    """The well's public identifier for the clause: TWDB's state well number where it has one, else the district's own
    id as the label names it ('the District's own well id PO-000020 …' → PO-000020), else the key's tail."""
    if w.get("state_well_number"):
        return str(w["state_well_number"])
    m = re.search(r"well id (\S+)", str(w.get("label") or ""))
    if m:
        return m.group(1)
    k = str(w.get("key") or "")
    return k.split("-", 1)[1] if "-" in k else (k or "(unnumbered)")


def single_clause(lat, lon) -> str:
    """'; <District>'s own network well <id> (<aquifer>), N mi away, read depth to water X ft on DATE (<method>) — its
    only reading in the District's table, so no change is read at that well' (or, for a well with one year of several
    readings, 'in YEAR (the median of its K readings that year) — one year only …') for the nearest positioned well
    holding ONE year row, where no well with two or more is within the radius. The county's roll-up follows only where
    the district is not already rendered through county_clause (sitelines appends that one after this)."""
    n = nearest_single(lat, lon)
    if not n:
        return ""
    w, o = n["well"], n["only"]
    dist = w["district"]
    short = _short(dist)
    mi = n["km"] * 0.621371
    aq = (w.get("aquifer") or "").split(" (")[0]
    ident = _ident(w)
    n_read = o.get("readings") or 1
    when = f"on {o['first']}" if n_read == 1 and o.get("first") and len(str(o["first"])) == 10 else f"in {o['year']}"
    what = f"the median of its {n_read} readings that year" if n_read > 1 else (o.get("method") or "one reading")
    depth = o["depth_to_water_ft"]
    out = (f"; {short}'s own {'network' if n_read == 1 else 'one-year'} well {ident}{' (' + aq + ')' if aq and aq != 'not stated' else ''}, {mi:.1f} mi away, "
           f"read depth to water {depth:.1f} ft {when} ({what}) — "
           + ("a well read above land surface (a flowing head, carried as a negative depth); " if depth < 0 else "")
           + ("its only reading in the District's table" if n_read == 1 else "one year only") + ", so no change is read at that well")
    r = rollup(dist, w.get("county"), aq) if w.get("county") else None
    if r and r["wells"] >= 3 and not county_rollups(dist, w.get("county")):
        out += (f"; across the District's {r['wells']} {(r['aquifer'] + ' ') if r['aquifer'] and r['aquifer'] != 'not stated' else 'monitor '}wells in {r['county']} County with two or more years the median change {r['span']} "
                f"is {'+' if r['median_change_in_depth_to_water_ft'] > 0 else ''}{r['median_change_in_depth_to_water_ft']:.1f} ft of depth to water ({r['wells_deeper']} deeper, {r['wells_shallower']} shallower)")
    sent = w.get("received_on")
    out += ((f" (the District's own file, received {sent}). " if sent else f" (district network read {meta().get('retrieved')}). ")
            + ("A reading is one measured depth on one day at that well" if n_read == 1 else "A year's median is the middle of that well's readings that year, not a measurement on a named day")
            + " — not the water table under this parcel, not a yield and not a pumping figure")
    return out


def clause(lat, lon) -> str:
    n = nearest(lat, lon)
    if not n:
        return single_clause(lat, lon)
    w, f, l = n["well"], n["first"], n["last"]
    dist = w["district"]
    short = ("High Plains UWCD" if dist.startswith("High Plains") else "South Plains UWCD" if dist.startswith("South Plains")
             else "Middle Pecos GCD" if dist.startswith("Middle Pecos") else "Panhandle GCD" if dist.startswith("Panhandle")
             else "Mid-East Texas GCD" if dist.startswith("Mid-East") else "Hickory UWCD" if dist.startswith("Hickory")
             else "Headwaters GCD" if dist.startswith("Headwaters") else "Coastal Plains GCD" if dist.startswith("Coastal Plains")
             else "Clearwater UWCD" if dist.startswith("Clearwater") else "Panola County GCD" if dist.startswith("Panola")
             else "Southeast Texas GCD" if dist.startswith("Southeast Texas") else "Post Oak Savannah GCD" if dist.startswith("Post Oak Savannah") else "Sutton County UWCD" if dist.startswith("Sutton County") else "Sandy Land UWCD" if dist.startswith("Sandy Land") else "Evergreen UWCD" if dist.startswith("Evergreen") else "Lost Pines GCD" if dist.startswith("Lost Pines") else dist)
    change = l["depth_to_water_ft"] - f["depth_to_water_ft"]
    mi = n["km"] * 0.621371
    aq = (w.get("aquifer") or "").split(" (")[0]
    kind = str(w.get("series_kind") or "")
    quarterly = kind.startswith("median of the readings the District's annual report tabulates")   # Clearwater: a year row is the median of the report's tabulated readings
    seasonal = kind.startswith("median of the District's spring and fall static levels")          # Southeast Texas: a year row is the median of the report's spring and fall static levels
    monthly = kind.startswith("median of the District's monthly") or quarterly or seasonal  # Headwaters: a year row is the median of the sheet's monthly static levels
    table_monthly = kind.startswith("median of the District's monthly depths to water as the water-level table")  # Sutton County: the monthly table in its annual report, feet below ground level
    report_monthly = kind.startswith("median of the District's monthly depths to water as the monitor-well table")  # Evergreen: the monthly table in its annual report, depth below ground or the elevation less the printed surface
    cadence = "tabulated" if quarterly else "spring-and-fall" if seasonal else "monthly"
    telemetry = bool(f.get("readings")) and w.get("series_kind") != "field readings" and not monthly  # Middle Pecos: a year row is the median of near-daily telemetry
    field = bool(f.get("readings")) and w.get("series_kind") == "field readings"    # Mid-East Texas: dated field readings by driller, TWDB or the District
    if monthly:
        def _mo(x):
            n = x.get("readings") or 1
            many = ("the median of " + str(n) + " readings its report tabulates") if quarterly else ("the median of its " + str(n) + " static levels that year, spring and fall") if seasonal else ("the median of " + str(n) + " " + cadence + " readings")
            return f"{x['depth_to_water_ft']:.1f} ft in {x['year']} ({many if n > 1 else 'one reading, ' + str(x.get('first') or x['year'])}{', ' + x['method'] if x.get('source') else ''})"
        read = f"read depth to water {_mo(f)} and {_mo(l)}"
        span = "between those two years"
    elif telemetry:
        read = (f"a median depth to water of {f['depth_to_water_ft']:.1f} ft across {f['readings']} telemetered readings in {f['year']} "
                f"and {l['depth_to_water_ft']:.1f} ft across {l['readings']} in {l['year']}")
        span = f"between those two years' medians"
    elif field:
        read = (f"read depth to water {f['depth_to_water_ft']:.1f} ft in {f['year']} ({f.get('method') or 'method not stated'}) "
                f"and {l['depth_to_water_ft']:.1f} ft in {l['year']} ({l.get('method') or 'method not stated'})")
        span = f"over {sum(x.get('readings') or 1 for x in n['well']['series'])} dated readings"
    else:
        read = f"read depth to water {f['depth_to_water_ft']:.1f} ft in {f['year']} and {l['depth_to_water_ft']:.1f} ft in {l['year']}"
        span = f"over {n['readings']} {'winter ' if dist.startswith(('High Plains', 'South Plains', 'Sandy Land')) else 'yearly '}readings"
    _lm = re.search(r"well id (\S+)", str(w.get("label") or ""))
    ident = w.get("state_well_number") or (_lm.group(1) if _lm else (w.get("label") if w.get("label") else "(unnumbered)"))
    out = (f"; {short}'s own {'annual-report-tabulated monitor' if quarterly else 'spring-and-fall-read monitor' if seasonal else 'monthly-read monitor' if monthly else 'telemetered monitor' if telemetry else 'measured' if field else 'observation'} well {ident}"
           f"{' (' + aq + ')' if aq else ''}, {mi:.1f} mi away, {read} — the water table there "
           f"{'fell' if change > 0.5 else 'rose' if change < -0.5 else 'held'} {abs(change):.1f} ft {span}")
    if l.get("saturated_thickness_ft") is not None and f.get("saturated_thickness_ft") is not None:
        out += (f", saturated thickness {f['saturated_thickness_ft']:.0f} → {l['saturated_thickness_ft']:.0f} ft by the District's base-of-aquifer depth"
                f"{' of ' + format(w['base_of_aquifer_depth_ft'], '.0f') + ' ft' if w.get('base_of_aquifer_depth_ft') else ''}")
    if l.get("method") and not telemetry and not field and not monthly:
        out += f" ({l['method'].lower()}"
        if l.get("water_use"):
            out += f", a well the District files as {l['water_use'].lower()}"
        out += ")"
    r = rollup(dist, w.get("county"), aq) if w.get("county") else None
    if r and r["wells"] >= 3:
        out += (f"; across the District's {r['wells']} {(r['aquifer'] + ' ') if r['aquifer'] else 'monitor '}wells in {r['county']} County the median change {r['span']} "
                f"is {'+' if r['median_change_in_depth_to_water_ft'] > 0 else ''}{r['median_change_in_depth_to_water_ft']:.1f} ft of depth to water "
                f"({r['wells_deeper']} deeper, {r['wells_shallower']} shallower)")
    sent = w.get("received_on")      # a district's own file sent in answer to a records request (Lost Pines, round 10, step 88)
    out += ((f" (the District's own file, received {sent}). " if sent else f" (district network read {meta().get('retrieved')}). ")
            + ("A year's median is the middle of the depths to water the District's annual report tabulates for that well (its quarterly measurements and, at the wells it or TWDB monitors continuously, daily rows), not a measurement on a named day — " if quarterly
               else "A year's median is the middle of that well's spring and fall static levels as the District's annual report prints them (depth below land surface from the measuring point and its height), not a measurement on a named day — " if seasonal
               else "A year's median is the middle of that well's monthly depths to water as the table in the District's annual report prints them (feet below ground level, the months it could not read left blank or marked), not a measurement on a named day — " if table_monthly
               else "A year's median is the middle of that well's monthly depths to water as the monitor-well table in the District's annual report prints them (2023 as depth below ground; 2024 on as the water-surface elevation less the surface elevation the table prints), not a measurement on a named day — " if report_monthly
               else "A year's median is the middle of that well's monthly depths to water as the District's report prints them, not a measurement on a named day — " if monthly and w.get("altitude_ft") is None
               else "A year's median is the middle of that well's monthly static levels as the District's sheet prints them (depth from the sheet's surface elevation), not a measurement on a named day — " if monthly
               else "A year's median is the middle of that well's telemetered readings, not a measurement on a named day — " if telemetry
               else "A reading is one measured depth on one day at that well, from the District's own, TWDB's, well owners' and others' measurements where the District's file names its source — " if field and sent
               else "A reading is one measured depth on one day at that well, most of them filed by the driller at completion — " if field
               else "A reading is one measured depth on one day at that well — ")
            + "not the water table under this parcel, not a yield and not a pumping figure")
    return out
