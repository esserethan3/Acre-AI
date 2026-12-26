"""Hazard context read at render time: NOAA Storm Prediction Center severe-
weather reports near a point (data/hazards/spc_severe.json.gz, from
platform/bulk/build_spc_severe.py) and FEMA's National Risk Index for the
parcel's census tract (data/hazards/nri_tx.json.gz, from
platform/bulk/build_nri.py). Nothing here calls an upstream service; a store
that is not built reads as "not evaluated" and never as a clean record.

Both are CONTEXT, not a forecast. An SPC report is a position where someone
saw hail or a damaging gust, or the straight line between a tornado's start
and end points; counts follow where people were to see the storm as much as
where storms were. NRI numbers are FEMA's modelled averages for the whole
tract, rated against all U.S. tracts, published for planning. Neither is
this parcel's loss, a premium or a probability of damage, and neither feeds
ACRE's scores: the flood and wildfire reads the scores use already carry
those hazards, and adding an area index on top would count them twice.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os

import packedrows
from pointgrid import Cells

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SPC_PATH = os.path.join(ROOT, "data", "hazards", "spc_severe.json.gz")
NRI_PATH = os.path.join(ROOT, "data", "hazards", "nri_tx.json.gz")
RADON_PATH = os.path.join(ROOT, "data", "hazards", "radon_zones_tx.json.gz")
MILE_M = 1609.344
RADIUS_M = 10 * MILE_M               # hail and wind reports, tornado tracks
NEAR_TRACK_M = 1 * MILE_M            # "a track passed within a mile"
SINCE = 1996                         # comparable reporting: SPC's hail/wind record is uneven before the mid-1990s
CELL = 0.1                           # grid cell, degrees
EARTH_M = 6_371_008.8


# ------------------------------------------------------------------ SPC reports

@functools.lru_cache(maxsize=1)
def _spc() -> dict | None:
    """Columnar arrays and a cell grid per report kind, and the tornadoes as filed with the box of each track; None
    without the store."""
    if not os.path.exists(SPC_PATH):
        return None
    import numpy as np
    doc = packedrows.load(SPC_PATH, {"hail": {"columns": 6}, "wind": {"columns": 7},
                                     "tornado": {"plain": True, "corners": lambda t: [e[::-1] for e in _ends(t) if e]}})
    out: dict = {"meta": doc.get("meta") or {}, "tornado": doc.get("tornado") or []}
    for kind in ("hail", "wind"):
        c = doc.get(kind) or [np.zeros(0)] * 7
        out[kind] = {"lat": c[0], "lon": c[1], "ymd": packedrows.whole(c[2] * 10000 + c[3] * 100 + c[4], np.int32),
                     "mag": c[5].astype(np.float32), "measured": kind == "wind" and c[6] == 1,      # nan where not said
                     "grid": Cells(np.floor(c[0] / CELL), np.floor(c[1] / CELL))}
    return out


def _ends(t: list) -> tuple:
    """A tornado's start and its end, None where SPC filed none: (lat, lon) each."""
    return (t[0], t[1]), (t[2], t[3]) if t[2] is not None and t[3] is not None else None


def reload() -> None:
    _spc.cache_clear()
    _nri.cache_clear()
    _radon.cache_clear()


def spc_meta() -> dict:
    d = _spc()
    return (d or {}).get("meta") or {}


def _xy(lat0: float, lat: float, lon: float, lon0: float) -> tuple[float, float]:
    """Metres east and north of (lat0, lon0) on a local equirectangular plane (good to a few metres at 10 mi)."""
    return (math.radians(lon - lon0) * EARTH_M * math.cos(math.radians(lat0)), math.radians(lat - lat0) * EARTH_M)


def _seg_m(lat0: float, lon0: float, s: tuple, e: tuple | None) -> float:
    """Distance from the point to a tornado's straight start-end line (or its start where no end is filed)."""
    sx, sy = _xy(lat0, s[0], s[1], lon0)
    if e is None:
        return math.hypot(sx, sy)
    ex, ey = _xy(lat0, e[0], e[1], lon0)
    dx, dy = ex - sx, ey - sy
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, -(sx * dx + sy * dy) / L2))
    return math.hypot(sx + t * dx, sy + t * dy)


def _fmt(ymd: int) -> str:
    return f"{ymd // 10000:04d}-{ymd // 100 % 100:02d}-{ymd % 100:02d}"


def severe_near(lat, lon, radius_m: float = RADIUS_M, since: int = SINCE) -> dict | None:
    """What SPC's record holds near the point, or None when the store is not
    built or the point is outside the box the store was cut to (not evaluated)."""
    d = _spc()
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if d is None or not (math.isfinite(la) and math.isfinite(lo)):
        return None
    box = d["meta"].get("box") or (25.3, -107.2, 37.0, -93.0)
    if not (box[0] <= la <= box[2] and box[1] <= lo <= box[3]):
        return None
    import numpy as np
    out: dict = {"radius_m": radius_m, "since": since}
    span = int(math.ceil(radius_m / (111_320.0 * CELL))) + 1
    r0, c0 = math.floor(la / CELL), math.floor(lo / CELL)
    for kind in ("hail", "wind"):
        k = d[kind]
        i = np.array(k["grid"].box(r0 - span, r0 + span, c0 - span, c0 + span), dtype=int)
        i = i[k["ymd"][i] // 10000 >= since]
        x, y = (np.radians(k["lon"][i] - lo) * EARTH_M * math.cos(math.radians(la)),        # _xy, for all of them
                np.radians(k["lat"][i] - la) * EARTH_M)
        out[kind] = i[np.hypot(x, y) < radius_m]
    ha, idx = d["hail"], out["hail"]
    idx = idx[~np.isnan(ha["mag"][idx])]
    sizes = list(zip(ha["mag"][idx].tolist(), ha["ymd"][idx].tolist()))
    out["hail_1in"] = sum(1 for s, _ in sizes if s >= 1.0)            # the NWS severe criterion since 2010
    out["hail_2in"] = sum(1 for s, _ in sizes if s >= 2.0)
    out["hail_max"] = max(sizes) if sizes else None
    out["hail_n"] = len(out.pop("hail"))
    wi = d["wind"]
    idx = out.pop("wind")
    out["wind_n"] = len(idx)
    idx = idx[wi["measured"][idx] & ~np.isnan(wi["mag"][idx])]
    meas = list(zip(wi["mag"][idx].tolist(), wi["ymd"][idx].tolist()))
    out["wind_measured"] = len(meas)
    out["wind_max_measured"] = max(meas) if meas else None
    # tornado tracks: the whole record (1950 on), a box prefilter then the distance to the straight track
    pad_lat = radius_m / 111_320.0
    pad_lon = pad_lat / max(0.2, math.cos(math.radians(la)))
    tracks = []
    for i in packedrows.touching(d["tornado"], lo - pad_lon, la - pad_lat, lo + pad_lon, la + pad_lat):
        t = d["tornado"][i]
        start, end = _ends(t)
        m = _seg_m(la, lo, start, end)
        if m < radius_m:
            tracks.append((m, {"ymd": t[4] * 10000 + t[5] * 100 + t[6], "mag": t[7], "wid": t[9],
                               "no_end": end is None}))
    tracks.sort(key=lambda t: t[0])
    out["tornado_n"] = len(tracks)
    out["tornado_since"] = sum(1 for _, tr in tracks if tr["ymd"] // 10000 >= since)
    out["tornado_sig"] = sum(1 for _, tr in tracks if tr["mag"] is not None and tr["mag"] >= 2)
    out["tornado_within_1mi"] = sum(1 for m, _ in tracks if m < NEAR_TRACK_M)
    out["tornado_nearest"] = ({"m": tracks[0][0], "date": _fmt(tracks[0][1]["ymd"]), "mag": tracks[0][1]["mag"],
                               "wid_yd": tracks[0][1]["wid"], "no_end": tracks[0][1]["no_end"]} if tracks else None)
    periods = d["meta"].get("periods") or {}
    out["through"] = max((p[1] for p in periods.values() if p), default=None)
    out["tornado_from"] = (periods.get("tornado") or [None])[0]
    return out


def _rating(mag, ymd: int) -> str:
    if mag is None:
        return "unrated"
    return f"{'EF' if ymd >= 20070201 else 'F'}{mag}"                 # the Enhanced Fujita scale from 1 Feb 2007


def severe_clause(lat, lon) -> str | None:
    s = severe_near(lat, lon)
    if s is None:
        return None
    mi = s["radius_m"] / MILE_M
    per = f"{s['since']}–{s['through']}" if s.get("through") else f"since {s['since']}"
    bits = []
    if s["hail_n"]:
        mx = s["hail_max"]
        bits.append(f"hail reports {s['hail_n']:,} ({s['hail_1in']:,} at 1 in or larger, {s['hail_2in']:,} at 2 in or larger"
                    + (f"; largest {mx[0]:g} in on {_fmt(mx[1])}" if mx else "") + ")")
    else:
        bits.append("no hail report")
    if s["wind_n"]:
        mx = s["wind_max_measured"]
        bits.append(f"damaging-wind reports {s['wind_n']:,} ({s['wind_measured']:,} measured"
                    + (f", highest measured {mx[0]:g} kt on {_fmt(mx[1])}" if mx else "") + ")")
    else:
        bits.append("no damaging-wind report")
    tn = s["tornado_nearest"]
    if s["tornado_n"]:
        near = (f"; nearest {'under 0.1' if tn['m'] < 0.05 * MILE_M else format(tn['m'] / MILE_M, '.1f')} mi from the centroid, {_rating(tn['mag'], int(tn['date'].replace('-', '')))} on {tn['date']}"
                + (" (start point only; SPC filed no end)" if tn["no_end"] else "")) if tn else ""
        bits.append(f"tornado tracks {s['tornado_n']:,} since {s.get('tornado_from') or 1950} ({s['tornado_since']:,} since {s['since']}; "
                    f"{s['tornado_sig']:,} rated F2/EF2 or stronger; {s['tornado_within_1mi']:,} within 1 mi){near}")
    else:
        bits.append(f"no tornado track since {s.get('tornado_from') or 1950}")
    empty = not (s["hail_n"] or s["wind_n"] or s["tornado_n"])
    tail = (" — no report is not no storm: sparsely settled country goes under-reported" if empty else
            " — storm reports at their filed positions (about a kilometre; older ones coarser), not storm footprints; "
            "counts follow where people were to see the storm; tornado paths are straight lines between SPC's start and end points")
    return (f"NOAA SPC severe-weather record within {mi:.0f} mi of the centroid, hail and wind {per}: " + " · ".join(bits)
            + tail + " — history, not a damage forecast")


# ------------------------------------------------------------------ FEMA NRI

@functools.lru_cache(maxsize=1)
def _nri() -> dict | None:
    if not os.path.exists(NRI_PATH):
        return None
    d = packedrows.load(NRI_PATH, "tracts")
    d["by_name"] = {str(v.get("COUNTY") or "").lower(): k for k, v in (d.get("counties") or {}).items()}
    return d


def nri_meta() -> dict:
    d = _nri()
    return (d or {}).get("meta") or {}


RANK = {"Very High": 5, "Relatively High": 4, "Relatively Moderate": 3, "Relatively Low": 2, "Very Low": 1}


def nri_for(tract, county) -> dict | None:
    """{"level": "tract"|"county", "geoid", "row"} — the tract's row where the parcel
    carries a tract FEMA rated, else the county's, labelled as such; None unbuilt."""
    d = _nri()
    if d is None:
        return None
    t = str(tract).strip() if tract else ""
    if t:
        t = t.zfill(11)
        row = (d.get("tracts") or {}).get(t)
        if row:
            return {"level": "tract", "geoid": t, "row": row}
    c = d["by_name"].get(str(county or "").strip().lower())
    if c:
        return {"level": "county", "geoid": c, "row": d["counties"][c], "tract": t or None}
    return None


def _money(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "not published"
    if v >= 1e9:
        return f"${v / 1e9:,.2f}B"
    if v >= 1e6:
        return f"${v / 1e6:,.1f}M"
    if v >= 1e3:
        return f"${v / 1e3:,.0f}K"
    return f"${v:,.0f}"


def nri_hazards(row: dict, floor: int = 4) -> list[tuple[str, str, float | None]]:
    """[(hazard name, rating, EAL dollars/yr)] for the hazards rated at or above `floor`, worst first."""
    names = (nri_meta().get("hazards") or {})
    out = []
    for code, name in names.items():
        rt = row.get(f"{code}_RISKR")
        if RANK.get(rt or "", 0) >= floor:
            out.append((name, rt, row.get(f"{code}_EALT")))
    out.sort(key=lambda h: (-RANK.get(h[1], 0), -(h[2] or 0)))
    return out


def nri_clause(tract, county) -> str | None:
    hit = nri_for(tract, county)
    if hit is None:
        return None
    m = nri_meta()
    ver = ", ".join(m.get("version") or []) or "release unstated"
    row = hit["row"]
    if hit["level"] == "tract":
        where = f"census tract {hit['geoid']}"
    elif hit.get("tract"):
        where = f"{row.get('COUNTY') or 'the'} County (tract {hit['tract']} is not in the release; county figures, not the tract's)"
    else:
        where = f"{row.get('COUNTY') or 'the'} County (the parcel carries no census tract; county figures)"
    score = row.get("RISK_SCORE")
    bits = [f"composite risk {row.get('RISK_RATNG') or 'not rated'}" + (f" (score {float(score):.1f} of 100)" if score is not None else ""),
            f"expected annual loss {_money(row.get('EAL_VALT'))} a year across the whole {hit['level']} ({row.get('EAL_RATNG') or 'not rated'})"]
    sv, rs = row.get("SOVI_RATNG"), row.get("RESL_RATNG")
    if sv or rs:
        bits.append(f"social vulnerability {sv or 'not rated'}, community resilience {rs or 'not rated'}")
    hz = nri_hazards(row)
    if hz:
        bits.append("hazards rated Relatively High or above: " + ", ".join(
            f"{n} {r}" + (f" ({_money(e)}/yr)" if e else "") for n, r, e in hz))
    else:
        bits.append("no hazard rated Relatively High or above")
    return (f"FEMA National Risk Index ({ver}), {where}: " + " · ".join(bits)
            + " — FEMA's modelled average for the whole area, rated against all U.S. areas of that level, for planning; "
              "not this parcel's loss, a premium or a probability of damage, and not used in ACRE's scores")


# ------------------------------------------------------------------ EPA radon zones

def _ckey(name) -> str:
    return "".join(ch for ch in str(name or "").lower() if ch.isalpha())


@functools.lru_cache(maxsize=1)
def _radon() -> dict | None:
    if not os.path.exists(RADON_PATH):
        return None
    with gzip.open(RADON_PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    d["by_name"] = {_ckey(v["name"]): k for k, v in (d.get("counties") or {}).items()}
    return d


def radon_for(county) -> dict | None:
    """{"fips", "name", "zone", "legend"} for the parcel's county, or None (not evaluated)."""
    d = _radon()
    if d is None:
        return None
    f = d["by_name"].get(_ckey(county))
    if not f:
        return None
    row = d["counties"][f]
    return {"fips": f, "name": row["name"], "zone": row["zone"], "legend": (d.get("meta") or {}).get("legend", {}).get(str(row["zone"]))}


def radon_clause(county) -> str | None:
    r = radon_for(county)
    if r is None:
        return None
    return (f"EPA radon zone {r['zone']} for {r['name']} County ({r['legend'] or 'EPA legend not in the store'}) — EPA's 1993 county-level "
            "screening map, for targeting programs and radon-resistant building codes; EPA says it should not be used to decide whether a "
            "building needs testing (test every home in every zone), and it is no reading for any building on this parcel")


def summary(lat, lon, tract, county) -> dict:
    """The compact figures a comparison table needs, each None where not evaluated:
    {"nri": {level, geoid, risk, score, eal, eal_rating, top}, "severe": {…counts, period}}."""
    out: dict = {"nri": None, "severe": None, "radon": None}
    rz = radon_for(county)
    if rz:
        out["radon"] = {"zone": rz["zone"], "county": rz["name"]}
    hit = nri_for(tract, county)
    if hit:
        row = hit["row"]
        out["nri"] = {"level": hit["level"], "geoid": hit["geoid"], "risk": row.get("RISK_RATNG"), "score": row.get("RISK_SCORE"),
                      "eal": row.get("EAL_VALT"), "eal_rating": row.get("EAL_RATNG"),
                      "top": [n for n, _, _ in nri_hazards(row)[:3]], "version": ", ".join(nri_meta().get("version") or [])}
    s = severe_near(lat, lon)
    if s:
        out["severe"] = {"radius_mi": round(s["radius_m"] / MILE_M), "since": s["since"], "through": s.get("through"),
                         "hail_1in": s["hail_1in"], "hail_2in": s["hail_2in"], "wind": s["wind_n"],
                         "tornado": s["tornado_n"], "tornado_since": s["tornado_since"], "tornado_sig": s["tornado_sig"],
                         "tornado_from": s.get("tornado_from")}
    return out
