"""Federal program geographies read at render time: HUD's 2026 LIHTC
Qualified Census Tracts and Difficult Development Areas
(data/incentives/hud_lihtc_2026_tx.json.gz, build_hud_lihtc.py), the CDFI
Fund's New Markets Tax Credit Low-Income Community tracts
(data/incentives/nmtc_lic_tx.json.gz, build_nmtc.py) and USDA Rural
Development's ineligible areas for its single- and multi-family housing
programs (data/incentives/usda_rd_housing_tx.json.gz, build_usda_rd.py).

Every answer is about the CENTROID: the QCT and NMTC reads take the parcel's own
2020 tract (parcel.tract_geoid, the tract under the centroid); the DDA read is a
point-in-polygon test at the centroid against HUD's published polygons, which
are generalised — a centroid within BOUNDARY_M of a DDA edge is reported as
near the boundary, to be confirmed on HUD's map, rather than as in or out. A
parcel across a boundary can be partly in and partly out.

A designation is eligible ground, never an award: no allocation, credit amount
or financing is implied, and a store that is not built, or a parcel with no
tract, reads as not evaluated — never as "not eligible".
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HUD_PATH = os.path.join(ROOT, "data", "incentives", "hud_lihtc_2026_tx.json.gz")
NMTC_PATH = os.path.join(ROOT, "data", "incentives", "nmtc_lic_tx.json.gz")
USDA_PATH = os.path.join(ROOT, "data", "incentives", "usda_rd_housing_tx.json.gz")
BOUNDARY_M = 250.0
EARTH_M = 6_371_008.8


@functools.lru_cache(maxsize=1)
def _hud() -> dict | None:
    if not os.path.exists(HUD_PATH):
        return None
    with gzip.open(HUD_PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    d["qct_set"] = set(d.get("qct") or [])
    return d


@functools.lru_cache(maxsize=1)
def _nmtc() -> dict | None:
    if not os.path.exists(NMTC_PATH):
        return None
    with gzip.open(NMTC_PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def _usda() -> dict | None:
    if not os.path.exists(USDA_PATH):
        return None
    with gzip.open(USDA_PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _hud.cache_clear()
    _nmtc.cache_clear()
    _usda.cache_clear()


def _inside(x: float, y: float, rings: list) -> bool:
    """Even-odd over every ring, so holes are holes."""
    c = False
    for ring in rings:
        n = len(ring)
        j = n - 1
        for i in range(n):
            xi, yi = ring[i][0], ring[i][1]
            xj, yj = ring[j][0], ring[j][1]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-300) + xi:
                c = not c
            j = i
    return c


def _edge_m(lon: float, lat: float, rings: list) -> float:
    """Metres from the point to the nearest polygon edge (local equirectangular plane)."""
    kx = math.radians(1) * EARTH_M * math.cos(math.radians(lat))
    ky = math.radians(1) * EARTH_M
    best = float("inf")
    for ring in rings:
        for i in range(len(ring) - 1):
            ax, ay = (ring[i][0] - lon) * kx, (ring[i][1] - lat) * ky
            bx, by = (ring[i + 1][0] - lon) * kx, (ring[i + 1][1] - lat) * ky
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / L2))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def dda_at(lat, lon) -> dict | None:
    """{"in": DDA dict or None, "near": [DDA dicts whose edge is within BOUNDARY_M]} — None when not evaluated."""
    d = _hud()
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if d is None or not (math.isfinite(la) and math.isfinite(lo)):
        return None
    pad = BOUNDARY_M / 111_000.0 * 2
    hit, near = None, []
    for z in d.get("dda") or []:
        b = z["bbox"]
        if lo < b[0] - pad or lo > b[2] + pad or la < b[1] - pad or la > b[3] + pad:
            continue
        if _inside(lo, la, z["rings"]) and hit is None:
            hit = z
        if _edge_m(lo, la, z["rings"]) <= BOUNDARY_M:
            near.append(z)
    return {"in": hit, "near": near}


def _dda_name(z: dict) -> str:
    return (f"ZIP Code Tabulation Area {z['zcta']} ({z.get('name')})" if z.get("type") == "SA" and z.get("zcta")
            else f"{z.get('name')} (non-metro county DDA)")


def lihtc_clause(tract, lat, lon) -> str | None:
    d = _hud()
    if d is None:
        return None
    t = str(tract).strip().zfill(11) if tract else ""
    bits = []
    if t:
        bits.append(f"tract {t} is a 2026 LIHTC Qualified Census Tract" if t in d["qct_set"]
                    else f"tract {t} is not on HUD's 2026 Qualified Census Tract list")
    else:
        bits.append("Qualified Census Tract not evaluated (the parcel carries no census tract)")
    dd = dda_at(lat, lon)
    if dd is None:
        bits.append("Difficult Development Area not evaluated (no centroid)")
    else:
        if dd["near"]:
            names = "; ".join(_dda_name(z) for z in dd["near"][:2])
            bits.append(f"the centroid is within {BOUNDARY_M:.0f} m of a 2026 Difficult Development Area boundary ({names}) — "
                        f"{'inside by HUD’s generalised polygon' if dd['in'] else 'outside by HUD’s generalised polygon'}; confirm on HUD’s map")
        elif dd["in"]:
            bits.append(f"the centroid lies in a 2026 Difficult Development Area: {_dda_name(dd['in'])}")
        else:
            bits.append("the centroid is outside every 2026 Difficult Development Area")
    return ("LIHTC geography (HUD, 2026 lists): " + " · ".join(bits)
            + " — a QCT or DDA lets a LIHTC building take the basis boost of up to 130% (IRC §42(d)(5)(B)); it is not an allocation, "
              "a credit amount or a sign a project would score in the state's plan; a parcel across a boundary may lie partly outside")


def nmtc_clause(tract) -> str | None:
    d = _nmtc()
    if d is None:
        return None
    t = str(tract).strip().zfill(11) if tract else ""
    if not t:
        return "NMTC Low-Income Community not evaluated (the parcel carries no census tract)"
    row = (d.get("tracts") or {}).get(t)
    if row is None:
        return f"NMTC Low-Income Community not evaluated (tract {t} is not in the CDFI Fund's file)"
    lic, metro, pov, mfi, unemp, severe, deep, hmr = (list(row) + [None] * 8)[:8]
    fig = []
    fig.append(f"poverty {pov:g}%" if pov is not None else "poverty rate not published (NA)")
    fig.append(f"median family income {mfi:g}% of the benchmark" if mfi is not None else "median family income ratio not published (NA)")
    tier = "deep distress" if deep == 1 else "severe distress" if severe == 1 else None
    if lic == 1:
        head = f"tract {t} is an NMTC Low-Income Community" + (f" ({tier})" if tier else "") + (" — a high-migration rural county tract" if hmr == 1 else "")
    elif lic == 0:
        head = f"tract {t} is not an NMTC Low-Income Community on the CDFI Fund's tract data"
    else:
        head = f"tract {t}: the CDFI Fund's file gives no LIC answer"
    return (f"New Markets Tax Credit ({head}; {', '.join(fig)}; {metro or 'metro status not stated'}) — CDFI Fund, 2016–2020 ACS, file of "
            f"{(d.get('meta') or {}).get('published', 'undated').split(' ')[0]}; eligible ground for a qualified low-income community investment, "
            "not an allocation or a CDE's commitment" + ("; the targeted-populations route is a separate question" if lic == 0 else ""))


def usda_at(lat, lon) -> dict | None:
    """{"in": bool, "near": bool, "effective": date} for USDA's housing-ineligible areas; None when not evaluated."""
    d = _usda()
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if d is None or not (math.isfinite(la) and math.isfinite(lo)):
        return None
    box = (-106.65, 25.84, -93.51, 36.5)
    if not (box[0] <= lo <= box[2] and box[1] <= la <= box[3]):
        return None
    pad = BOUNDARY_M / 111_000.0 * 2
    inside, near, eff = False, False, None
    for a in d.get("areas") or []:
        b = a["bbox"]
        if lo < b[0] - pad or lo > b[2] + pad or la < b[1] - pad or la > b[3] + pad:
            continue
        if not inside and _inside(lo, la, a["rings"]):
            inside, eff = True, a.get("effective")
        if not near and _edge_m(lo, la, a["rings"]) <= BOUNDARY_M:
            near = True
    return {"in": inside, "near": near, "effective": eff or ", ".join((d.get("meta") or {}).get("effective_dates") or [])}


def usda_clause(lat, lon) -> str | None:
    u = usda_at(lat, lon)
    if u is None:
        return None
    m = (_usda() or {}).get("meta") or {}
    when = f"USDA's map effective {u['effective'] or 'undated'}, read {m.get('retrieved') or 'undated'}"
    if u["near"]:
        head = (f"the centroid is within {BOUNDARY_M:.0f} m of the edge of an area USDA Rural Development marks ineligible for its housing programs "
                f"({'inside' if u['in'] else 'outside'} by the published polygon) — confirm in USDA's eligibility lookup")
    elif u["in"]:
        head = "the centroid lies in an area USDA Rural Development marks INELIGIBLE for its single- and multi-family housing programs"
    else:
        head = "the centroid lies outside every area USDA Rural Development marks ineligible — a rural location for its single- and multi-family housing programs"
    return (f"USDA RD housing ({head}; {when}) — property location only: household income limits and USDA's own lookup at application decide, "
            "and USDA says the layer changes often")


def summary(tract, lat, lon) -> dict:
    """Compact figures for the comparison table; None where not evaluated."""
    out: dict = {"qct": None, "dda": None, "nmtc": None, "usda_rd": None}
    d = _hud()
    t = str(tract).strip().zfill(11) if tract else ""
    if d is not None and t:
        out["qct"] = t in d["qct_set"]
    dd = dda_at(lat, lon)
    if dd is not None:
        out["dda"] = "near boundary" if dd["near"] else (_dda_name(dd["in"]) if dd["in"] else False)
    n = _nmtc()
    if n is not None and t and t in (n.get("tracts") or {}):
        row = n["tracts"][t]
        out["nmtc"] = ("deep distress" if row[6] == 1 else "severe distress" if row[5] == 1 else "LIC") if row[0] == 1 else (False if row[0] == 0 else None)
    u = usda_at(lat, lon)
    if u is not None:
        out["usda_rd"] = "near boundary" if u["near"] else ("ineligible area" if u["in"] else "eligible location")
    return out
