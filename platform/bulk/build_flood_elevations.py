#!/usr/bin/env python3
"""
build_flood_elevations — FEMA's base flood elevations for Texas maps: the base flood elevation lines and the lettered and
unlettered cross-sections of the National Flood Hazard Layer, each with its elevation, unit and vertical datum:

    python3 platform/bulk/build_flood_elevations.py

    data/water/flood_elevations.json.gz   {"meta": …, "bfe_columns": […], "bfes": [{"p": […], "lines": […]}, …],
                                           "xs_columns": […], "xss": [{"p": […], "lines": […]}, …]}

WHAT IS READ, filtered to Texas maps (DFIRM ids 48…):
- the NFHL's Base Flood Elevations (public/NFHL layer 16): each line FEMA draws across a floodplain where a detailed
  study set the 1%-annual-chance flood's water surface, with that elevation, its unit and its vertical datum;
- the NFHL's Cross-Sections (public/NFHL layer 14): each cross-section of the flood study, with its stream, its letter
  where the map prints one, its station along the stream, and the regulatory water surface elevation FEMA gives there.

WHAT IT IS NOT. A base flood elevation is the flood's water surface where FEMA draws the line; between lines a surveyor
reads it along the stream. It is not the ground's height, and the store makes no comparison with any ground: only an
elevation certificate puts a structure's floor beside it. Zones FEMA maps with one elevation for the whole zone (lakes,
much of the coast, AH and AO zones) carry it on the flood zone, not as a line, and are not in this store.

UNITS AND DATUMS ARE KEPT AS FEMA GIVES THEM. Every base flood elevation is in feet on NAVD 88 (six in U.S. survey feet,
kept so). 26 cross-sections on the City of El Paso's 2006 map are on NGVD 29, and are said so: the two datums differ by
a foot or more in places, and no conversion is made here.

VALUES THAT CANNOT BE FEMA'S MEANING. FEMA's -8888 and -9999 placeholders, and 0 (no Texas flood surface is at sea level's
zero; 84 lettered cross-sections on Hunt County's map carry it), mean no value. Set aside and listed in meta, with the
reason: an elevation where a cross-section's length unit is miles (its station is in miles and its elevation's unit is
unstated); an elevation above Texas's highest ground (one Collin County cross-section on Sloan Creek gives 52,518 ft); and
both elevation and station where they are equal, one field copied into the other.

ONE FEMA LAYER AGAINST THE OTHER. A cross-section's water surface is checked against its own map's base flood elevation
lines within 300 m of its middle vertex, where the stream runs. Where every one of them lies more than 100 ft away, the
two layers disagree by more than any 300 m of Texas stream falls, and the cross-section's elevation is set aside and
listed with those lines' elevations (14 on 2026-11-07, among them Leon Creek's 2.0 ft beside lines at 950 ft and Kerr
County's Elm Creek at 156.8 ft beside lines at 1,653 ft). A cross-section with no line of its map so near is not
checked. A check of each cross-section against its neighbours on the same stream was tried and refused: on Escondido
Creek's tributary four wrong values agree with one another and outvote the right one, and a creek such as Leon Creek
rises some 500 ft within one map. Nothing subtler is judged: a value FEMA publishes otherwise is kept as FEMA's, and its
Flood Insurance Study profile is what a surveyor reads.

SET ASIDE OUTSIDE TEXAS. A line with no vertex in a Texas county or within 1 km of one is another state's, whatever map
id it carries, and is set aside and listed in meta. On 2026-11-07 that was 333 base flood elevation lines and 76
cross-sections filed under Henderson County's map (48213C) that lie on the Ohio River and Harmon Creek, by East
Liverpool, Ohio. A cross-section across the Red River or the Sabine reaches the far bank, has vertices in Texas, and is
kept.

Positions are the service's own, in WGS84, eight decimals (positions.keep). Counts must meet the service's own, or
nothing is written; an unknown unit, datum or cross-section type, an elevation out of Texas's range or a line with no
vertices stops the build. Queries follow the network rule (arcgis_pull.query).
"""
from __future__ import annotations

import collections
import gzip
import json
import math
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import in_texas, query                            # noqa: E402
from build_flood_map_changes import InTexas                        # noqa: E402  (county polygons, 1 km of shore)
from positions import keep                                         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "flood_elevations.json.gz")
NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
BFE_LAYER = NFHL + "/16"
XS_LAYER = NFHL + "/14"
WHERE = "DFIRM_ID LIKE '48%'"
BFE_FIELDS = "OBJECTID,DFIRM_ID,BFE_LN_ID,ELEV,LEN_UNIT,V_DATUM"
XS_FIELDS = "OBJECTID,DFIRM_ID,XS_LN_ID,WTR_NM,STREAM_STN,XS_LTR,XS_LN_TYP,WSEL_REG,LEN_UNIT,V_DATUM"
BFE_COLUMNS = ["elev", "unit", "datum", "dfirm"]
XS_COLUMNS = ["stream", "letter", "station", "station_unit", "lettered", "wsel", "unit", "datum", "dfirm"]
UNITS = {"feet": "ft", "u.s. survey feet": "US survey ft"}
STATION_UNITS = {"feet": "ft", "miles": "mi"}
DATUMS = {"navd88": "NAVD 88", "ngvd29": "NGVD 29"}
XS_TYPES = {"LETTERED, MAPPED": True, "NOT LETTERED, MAPPED": False}
TOP_FT = 9000.0                            # feet: above Guadalupe Peak's 8,751 ft, Texas's highest ground
GAP_FT = 100.0                             # a cross-section this far from every nearby line of its map disagrees with it
CHECK_M = 300.0                            # the lines a cross-section is checked against: its map's, within this
CELL = 0.02                                # degrees: the check's index cell


def _clean(v) -> str | None:
    s = " ".join(str(v).split()) if v is not None else ""
    return s or None


def _value(v) -> float | None:
    """A number, or None for FEMA's -8888 and -9999 placeholders and blanks."""
    if not isinstance(v, (int, float)) or v <= -8888:
        return None
    return float(v)


def _surface(v) -> float | None:
    """A water surface or base flood elevation, or None for a placeholder: FEMA's -8888 and -9999, and 0, which no
    Texas flood reaches (84 lettered cross-sections on Hunt County's map carry it)."""
    e = _value(v)
    return e if e is not None and e > 0 else None


def fetch(layer: str, fields: str, page: int = 2000) -> list[dict]:
    n = int(query(layer, {"where": WHERE, "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(layer, {"where": WHERE, "outFields": fields, "returnGeometry": "true", "outSR": "4326",
                          "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": page, "f": "json"})
        got = d.get("features") or []
        if not got:
            raise RuntimeError(f"{layer}: stopped at {len(out):,} of the {n:,} it counts; nothing is written")
        out.extend(got)
    if len(out) != n:
        raise RuntimeError(f"{layer}: {len(out):,} read against the {n:,} it counts; nothing is written")
    return out


def lines(f: dict, what: str) -> list:
    ls = [[[keep(x), keep(y)] for x, y in path] for path in (f.get("geometry") or {}).get("paths") or []]
    ls = [p for p in ls if p]
    if not ls:
        raise RuntimeError(f"{what}: no line; nothing is written")
    return ls


def placed(ls: list, in_tx) -> bool:
    """Whether any vertex lies in a Texas county or within 1 km of one: a cross-section across the Red River or the
    Sabine reaches the far bank and is kept; a line with no vertex in Texas is another state's and is set aside."""
    pts = [q for p in ls for q in p]
    if not any(in_texas(q[1], q[0]) for q in pts):
        return False
    return any(in_tx(q[1], q[0]) for q in pts)


def _aside(a: dict, key: str, ls: list) -> dict:
    return {"id": _clean(a.get(key)), "dfirm": _clean(a.get("DFIRM_ID")), "lat": ls[0][0][1], "lon": ls[0][0][0]}


def _coded(table: dict, v, what: str) -> str:
    k = (_clean(v) or "").lower().replace(" ", "")
    for key, out in table.items():
        if key.replace(" ", "") == k:
            return out
    raise RuntimeError(f"{what}: {v!r} is not one of {sorted(table)}; nothing is written")


def bfes(feats: list[dict], in_tx=None):
    """(rows, set aside outside Texas, set aside for their elevation): a line with no elevation, or one above Texas's
    highest ground, says nothing it can be trusted for and is listed."""
    in_tx = in_tx or InTexas()
    out, outside, bad = [], [], []
    for f in feats:
        a = f.get("attributes") or {}
        what = f"base flood elevation {a.get('BFE_LN_ID')}"
        ls = lines(f, what)
        if not placed(ls, in_tx):
            outside.append(_aside(a, "BFE_LN_ID", ls))
            continue
        e = _surface(a.get("ELEV"))
        if e is None or e > TOP_FT:
            bad.append(_aside(a, "BFE_LN_ID", ls) | {"elev": a.get("ELEV")})
            continue
        out.append({"p": [e, _coded(UNITS, a.get("LEN_UNIT"), what), _coded(DATUMS, a.get("V_DATUM"), what),
                          _clean(a.get("DFIRM_ID"))], "lines": ls})
    return out, outside, bad


def xss(feats: list[dict], in_tx=None):
    """(rows, elevations set aside, set aside outside Texas). A cross-section keeps its line, stream and letter, and
    sets aside, listed: an elevation where its length unit is not feet (its station is in that unit and the elevation's
    unit is unstated); an elevation above Texas's highest ground; and both elevation and station where the two are equal,
    one copied into the other (twelve on 2026-11-07, on Escondido Creek and a tributary in Bexar County and two Tarrant
    County streams)."""
    in_tx = in_tx or InTexas()
    out, aside, outside = [], [], []
    for f in feats:
        a = f.get("attributes") or {}
        what = f"cross-section {a.get('XS_LN_ID')}"
        ls = lines(f, what)
        if not placed(ls, in_tx):
            outside.append(_aside(a, "XS_LN_ID", ls))
            continue
        typ = _clean(a.get("XS_LN_TYP"))
        if typ not in XS_TYPES:
            raise RuntimeError(f"{what}: type {typ!r} is not one of {sorted(XS_TYPES)}; nothing is written")
        su = _coded(STATION_UNITS, a.get("LEN_UNIT"), what)
        wsel, stn = _surface(a.get("WSEL_REG")), _value(a.get("STREAM_STN"))
        why = None
        if wsel is not None and su != "ft":
            why, wsel = f"length unit {_clean(a.get('LEN_UNIT'))}: the elevation's unit is unstated", None
        elif wsel is not None and wsel > TOP_FT:
            why, wsel = "above Texas's highest ground", None
        elif wsel is not None and stn is not None and wsel == stn:
            why, wsel, stn = "equal to its station, one copied into the other", None, None
        if why:
            aside.append({"xs": _clean(a.get("XS_LN_ID")), "dfirm": _clean(a.get("DFIRM_ID")),
                          "stream": _clean(a.get("WTR_NM")), "wsel": a.get("WSEL_REG"), "station": a.get("STREAM_STN"),
                          "why": why})
        out.append({"p": [_clean(a.get("WTR_NM")), _clean(a.get("XS_LTR")), stn, su if stn is not None else None,
                          XS_TYPES[typ], wsel, "ft" if wsel is not None else None,
                          _coded(DATUMS, a.get("V_DATUM"), what), _clean(a.get("DFIRM_ID"))], "lines": ls})
    return out, aside, outside


def _line_m(lat: float, lon: float, ls, kx: float, ky: float) -> float:
    best = math.inf
    for part in ls:
        for a, b in zip(part, part[1:] if len(part) > 1 else part):
            ax, ay = (a[0] - lon) * kx, (a[1] - lat) * ky
            dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
            ll = dx * dx + dy * dy
            t = 0.0 if ll == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / ll))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def disagree(x_rows: list[dict], b_rows: list[dict]) -> tuple[list[dict], int]:
    """Check each cross-section's water surface against its own map's base flood elevation lines within CHECK_M of the
    cross-section's middle vertex, where the stream runs: where every one of them lies more than GAP_FT away, the two
    FEMA layers disagree by more than any 300 m of Texas stream falls, so the cross-section's elevation is set aside
    (in place) and listed. A cross-section with no line of its map so near is not checked. Returns (the set aside, how
    many were checked)."""
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import pointgrid                                                   # noqa: E402  (platform/etl)
    grid: dict = {}
    for i, r in enumerate(b_rows):
        xs = [q[0] for p in r["lines"] for q in p]
        ys = [q[1] for p in r["lines"] for q in p]
        for cy in range(math.floor(min(ys) / CELL), math.floor(max(ys) / CELL) + 1):
            for cx in range(math.floor(min(xs) / CELL), math.floor(max(xs) / CELL) + 1):
                grid.setdefault((cy, cx), []).append(i)
    out, checked = [], 0
    for r in x_rows:
        wsel = r["p"][5]
        if wsel is None:
            continue
        path = r["lines"][0]
        lon, lat = path[len(path) // 2]
        kx, ky = pointgrid.local_m_per_deg(lat)
        dlat, dlon = CHECK_M / pointgrid.M_PER_DEG_LAT_MIN, CHECK_M / max(kx, 1.0)
        near, seen = [], set()
        for cy in range(math.floor((lat - dlat) / CELL), math.floor((lat + dlat) / CELL) + 1):
            for cx in range(math.floor((lon - dlon) / CELL), math.floor((lon + dlon) / CELL) + 1):
                for i in grid.get((cy, cx), ()):
                    if i in seen:
                        continue
                    seen.add(i)
                    b = b_rows[i]
                    if b["p"][3] == r["p"][8] and _line_m(lat, lon, b["lines"], kx, ky) <= CHECK_M:
                        near.append(b["p"][0])
        checked += bool(near)
        if near and min(abs(e - wsel) for e in near) > GAP_FT:
            out.append({"stream": r["p"][0], "dfirm": r["p"][8], "wsel": wsel, "station": r["p"][2],
                        "lines_within_300_m": sorted(near)[:5],
                        "why": f"more than {GAP_FT:.0f} ft from every base flood elevation line of its map within "
                               f"{CHECK_M:.0f} m"})
            r["p"][5] = r["p"][6] = None
    return out, checked


def build(out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    in_tx = InTexas()
    b, b_out, b_bad = bfes(fetch(BFE_LAYER, BFE_FIELDS), in_tx)
    x, aside, x_out = xss(fetch(XS_LAYER, XS_FIELDS), in_tx)
    against, checked = disagree(x, b)
    aside += against
    with_wsel = [r for r in x if r["p"][5] is not None]
    meta = {
        "source": "FEMA — the National Flood Hazard Layer's base flood elevation lines (layer 16) and cross-sections "
                  "(layer 14), Texas maps (DFIRM 48…)",
        "bfe_layer": BFE_LAYER, "xs_layer": XS_LAYER, "where": WHERE, "read_at": read_at, "retrieved": read_at[:10],
        "bfe_lines": len(b), "bfe_maps": len({r["p"][3] for r in b}),
        "bfe_by_unit": dict(collections.Counter(r["p"][1] for r in b).most_common()),
        "bfe_by_datum": dict(collections.Counter(r["p"][2] for r in b).most_common()),
        "bfe_range_ft": [min(r["p"][0] for r in b), max(r["p"][0] for r in b)] if b else None,
        "cross_sections": len(x), "cross_section_maps": len({r["p"][8] for r in x}),
        "cross_sections_lettered": sum(1 for r in x if r["p"][4]),
        "cross_sections_with_wsel": len(with_wsel),
        "cross_sections_by_datum": dict(collections.Counter(r["p"][7] for r in x).most_common()),
        "cross_sections_no_station": sum(1 for r in x if r["p"][2] is None),
        "wsel_set_aside": aside,
        "cross_sections_checked_against_lines": checked,
        "wsel_set_aside_by_reason": dict(collections.Counter(r["why"] for r in aside).most_common()),
        "bfe_set_aside_for_elevation": b_bad,
        "bfe_lines_read": len(b) + len(b_out) + len(b_bad), "cross_sections_read": len(x) + len(x_out),
        "set_aside_outside_texas": {"bfe_lines": b_out, "cross_sections": x_out,
                                    "by_map": dict(collections.Counter(r["dfirm"] for r in b_out + x_out).most_common())},
        "note": ("A base flood elevation is the 1%-annual-chance flood's water surface where FEMA draws the line or the "
                 "cross-section; between them a surveyor reads it along the stream. It is not the ground's height, and "
                 "zones FEMA maps with one elevation for the whole zone carry it on the zone, not here."),
    }
    doc = {"meta": meta, "bfe_columns": BFE_COLUMNS, "bfes": b, "xs_columns": XS_COLUMNS, "xss": x}
    tmp = out_path + ".part"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("FEMA NFHL base flood elevations and cross-sections, Texas →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['bfe_lines']:,} base flood elevation lines on {m['bfe_maps']} maps; {m['cross_sections']:,} cross-sections "
          f"({m['cross_sections_with_wsel']:,} with a regulatory water surface elevation) on {m['cross_section_maps']} maps")
