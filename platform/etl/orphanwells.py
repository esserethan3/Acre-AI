"""Wells on the Railroad Commission's orphan list around a tract — the `orphan_wells` site line, at render time.

    orphan wells   data/water/orphan_wells.json.gz (build_orphan_wells.py): every well on RRC's monthly list "Orphan Wells
                   with Delinquent P-5 Greater Than 12 Months", by API number, RRC district, county, the months RRC
                   counts, and its position, moved from the list's NAD27 to NAD83
    W-3 records    data/water/rrc_wellbores.json.gz (wellbores.py): the year of the latest W-3 plugging report the
                   Commission's tables hold for the same API number, if any

Counted within 1, 2 and 5 mi of the centroid, by API number (the list holds each once), with the nearest named, and the
county's own count from the list. Two miles is the ring the Commission's 2025 Permian disposal-well review searches for
orphaned wells (rrc_swd_rules.yaml).

WHAT THE LIST IS, in RRC's words: "Orphaned wells are inactive, non-compliant wells that have been inactive a minimum of 12
months and the responsible operator's Organizational Report (Form P-5) has been delinquent for greater than 12 months."

WHAT A COUNT IS NOT. A listed well is not a well found leaking, a hole known to be open, or a well scheduled for plugging:
the list gives no plugging date, and a W-3 on file for one is a plugging report filed, not plugs found sound. Nearness is
not a finding about the parcel's groundwater. The operator, lease, well and field names on the list are never read.
Nothing is stamped.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402
import wellbores                                                           # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "orphan_wells.json.gz")
RINGS_MI = (1, 2, 5)


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, [well], grid over the placed ones, {county: [listed, unplaced, placed by API number]}); ({}, [], {}, {})
    without the store. A well the list gives no position may carry RRC's map position for its API number instead
    (placed_by 'rrc_api', round 5, step 44)."""
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh) or {}
    wells, counties = [], {}
    by = d.get("placed_by") or [None] * len(d.get("api") or [])
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)        # degrees x 10^8 since round 9, step 80; 10^5 before
    for api, la, lo, mo, cty, dist, pb in zip(d.get("api") or [], d.get("lat") or [], d.get("lon") or [], d.get("months") or [],
                                              d.get("county") or [], d.get("district") or [], by):
        placed = la is not None and lo is not None
        wells.append({"api": api, "lat": la / s if placed else None, "lon": lo / s if placed else None,
                      "months": mo, "county": cty, "district": dist, "placed_by": pb if placed else None})
        c = counties.setdefault((cty or "").upper(), [0, 0, 0])
        c[0] += 1
        c[1] += 0 if placed else 1
        c[2] += 1 if placed and pb == "rrc_api" else 0
    placed = [w for w in wells if w["lat"] is not None]
    return d.get("meta") or {}, placed, pointgrid.grid(placed), counties


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def api_text(api: str) -> str:
    """'38930123' → '42-389-30123'."""
    s = str(api or "").strip()
    return f"42-{s[:3]}-{s[3:]}" if len(s) == 8 and s.isdigit() else (s or "not given")


def nearby(lat, lon, radius_mi: float = RINGS_MI[-1]) -> dict | None:
    """{"nearest": {"well", "m"} or None, "within": {1: n, 2: n, 5: n}, "wells": [(well, m)] nearest first} — or None
    without the store or a point."""
    m, wells, g, _c = _load()
    if not m or lat is None or lon is None:
        return None
    hits = pointgrid.within(wells, g, lat, lon, radius_mi * MILE_M)
    if hits is None:
        return None
    out = [(wells[i], d) for i, d in hits]
    return {"nearest": {"well": out[0][0], "m": out[0][1]} if out else None,
            "within": {r: sum(1 for _w, d in out if d < r * MILE_M) for r in RINGS_MI if r <= radius_mi},
            "wells": out}


def county_count(county) -> tuple[int, int] | None:
    """(listed, of them without a position) for a county named as the list names it; None without the store."""
    m, _w, _g, counties = _load()
    if not m:
        return None
    return tuple(counties.get(str(county or "").strip().upper(), (0, 0, 0))[:2])


def county_placed_by_api(county) -> int:
    """How many of a county's listed wells carry RRC's map position for their API number, the list giving none."""
    m, _w, _g, counties = _load()
    return counties.get(str(county or "").strip().upper(), (0, 0, 0))[2] if m else 0


def plugging_reports(apis) -> dict:
    """{api: year of the latest W-3 the Commission's tables hold} for those with one; {} without the wellbore store."""
    _m, cols = wellbores._load()
    if not cols or not apis:
        return {}
    import numpy as np
    want = np.asarray(sorted({int(a) for a in apis if str(a).isdigit()}), dtype=np.int32)
    hit = np.nonzero(np.isin(cols["api"], want) & (cols["w3"] > 0))[0]
    out: dict = {}
    for i in hit:
        k = f"{int(cols['api'][i]):08d}"
        out[k] = max(out.get(k, 0), int(cols["w3"][i]))
    return out


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _county(name) -> str:
    return " ".join(w.capitalize() for w in str(name or "").split())


def clause(lat, lon, county=None) -> str | None:
    """The site line's sentence, or None without the store or a point."""
    hit = nearby(lat, lon)
    if hit is None:
        return None
    m = meta()
    cty = str(county).strip() if county and str(county).strip() else None
    where = f" in {cty} County" if cty else ""
    src = (f"(RRC's list of orphaned wells, page updated {m.get('page_updated') or 'undated'}, read "
           f"{m.get('retrieved') or 'undated'})")
    tail = ("RRC counts a well orphaned once it has been inactive at least 12 months and its operator's Organization "
            "Report (Form P-5) has been delinquent more than 12 months; the list gives no plugging date, and nearness is "
            "not a finding about the parcel's groundwater")
    cc = county_count(cty) if cty else None
    in_cty = ""
    if cc is not None:
        n, unplaced = cc
        by_api = county_placed_by_api(cty)
        in_cty = (f"; the list places {n:,} in {cty} County"
                  + (f", {by_api:,} of them at RRC's map position for their API number, the list giving none" if by_api else "")
                  + (f", {unplaced:,} {'more ' if by_api else 'of them '}without a position" if unplaced else "")
                  if n else f"; the list places none in {cty} County")
    if not hit["nearest"]:
        return (f"orphan wells: none of the Railroad Commission's listed orphaned wells lies within {RINGS_MI[-1]} mi of "
                f"the centroid{where}{in_cty} {src} — {tail}")
    w, d = hit["nearest"]["well"], hit["nearest"]["m"]
    w3 = plugging_reports([x["api"] for x, _d in hit["wells"]])
    listed_in = _county(w["county"])
    own = f", listed in {listed_in} County" if listed_in and (not cty or listed_in.upper() != cty.upper()) else ""
    months = f", its operator's P-5 inactive {w['months']:,} months by RRC's count" if w.get("months") else ""
    if w.get("placed_by") == "rrc_api":
        months += ", placed at RRC's map position for its API number, the list giving none"
    plug = (f"; a W-3 plugging report of {w3[w['api']]} is on file for its API number" if w["api"] in w3 else "")
    n = hit["within"]
    counts = (f"{n[1]:,} within 1 mi, {n[2]:,} within 2 mi and {n[5]:,} within 5 mi" if n[1]
              else f"none within 1 mi, {n[2]:,} within 2 mi and {n[5]:,} within 5 mi" if n[2]
              else f"none within 2 mi, {n[5]:,} within 5 mi")
    k = sum(1 for x, _d in hit["wells"] if x["api"] in w3)
    if k:
        counts += f", {k:,} of the 5-mi ones with a W-3 plugging report on file"
    return (f"orphan wells: the nearest well on the Railroad Commission's orphan list lies {_dist(d)} from the "
            f"centroid{where} (API {api_text(w['api'])}{own}{months}{plug}); {counts}{in_cty} {src} — {tail}")
