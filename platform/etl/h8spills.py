"""The Railroad Commission's Form H-8 loss reports near a parcel and in its county — the `h8_spills` site line, read at
render time from data/water/h8_spills.json.gz (build_h8_spills.py), 2009 to date.

Near the parcel counts only a report whose point means something at that distance: one placed by its own GPS
coordinates, or by its lease's wells where those wells lie within a mile of their centre (LEASE_SPREAD_KM). The line
reports how many such reports lie within 2 mi, how many reached water and what kind, the barrels lost and recovered, and
the nearest with its date, liquid, facility and cause; then the county's whole count since 2009, every report however
placed, with how many reached water. A report placed by a lease that spreads farther, or by its county alone, is counted
in the county and never near the parcel.

WHAT IT IS NOT. A spill's footprint, its cleanup or a finding of contamination: a loss the operator reported, as
reported. A lease-placed point is the centre of the lease's wells, not where the loss happened. Produced water appears as
its own liquid only from 2025. No operator, lease or location text is held.

THE COUNTY is matched on its letters alone and named as the parcel's record names it (2026-11-16): the workbooks write
"DE WITT" and "MCMULLEN", which the store keeps as "De Witt" and "Mcmullen", and a parcel carries the county boundaries'
"DeWitt" and "McMullen". Matched by their title case, DeWitt's reports were never found and McMullen's were said to be
"Mcmullen County"'s.
"""
from __future__ import annotations

import functools
import math
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "h8_spills.json.gz")
MILE_M = 1609.344
RADIUS_MI = 2.0
LEASE_SPREAD_KM = 1.609


@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    """(meta, the reports, whether each may be measured from, the key of each one's county, the years they were filed
    in)."""
    if not os.path.exists(PATH):
        return {}, [], [], [], []
    seen: list = []
    d = packedrows.load(PATH, "reports", at=("lat", "lon"), each=lambda block: seen.extend(
        (placed_near(r), _key(r.get("county")), r.get("year")) for r in block))
    placed, county, years = zip(*seen) if seen else ((), (), ())
    return d.get("meta") or {}, d.get("reports") or [], placed, county, sorted({y for y in years if y})


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def placed_near(r: dict) -> bool:
    """A report whose point may be measured from: its own GPS, or a lease whose wells sit within a mile of their centre."""
    return r.get("lat") is not None and (r.get("placed") == "gps" or (
        r.get("placed") == "lease" and (r.get("lease_spread_km") or 0) <= LEASE_SPREAD_KM))


def near(lat, lon, radius_m: float = RADIUS_MI * MILE_M):
    """[(metres, report), ...] nearest first, of the reports placed closely enough; None without the store or a point."""
    m, reps, placed = _load()[:3]
    if not m:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    box = [i for i in packedrows.close(reps, la, lo, dlat, dlon) if placed[i]]
    if not box:
        return []
    d = pointgrid.distances_m(la, lo, reps.at["lat"][box], reps.at["lon"][box])
    out = [(di, reps[i]) for di, i in zip(d.tolist(), box) if di < radius_m]
    out.sort(key=lambda t: (t[0], t[1].get("date") or ""))
    return out


def _bbl(v) -> str:
    return f"{v:,.0f} bbl" if v is not None else "an unstated volume"


def _a(word: str) -> str:
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def _key(name) -> str:
    """A county on its letters alone, so "De Witt", "Dewitt" and "DeWitt" are one county."""
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def clause(lat, lon, county: str | None = None) -> str | None:
    """The h8_spills line, or None without the store or a point; silent where none lies near and the county has none."""
    rs = near(lat, lon)
    if rs is None:
        return None
    _m, reps, _placed, counties, years = _load()
    cty = None
    if county:
        cty = " ".join(str(county).split())
        cty = cty[:-7] if cty.lower().endswith(" county") else cty
        cty = cty.title() if cty in (cty.upper(), cty.lower()) else cty      # "DeWitt" and "McMullen" kept as named
    k = _key(cty)
    in_cty = [reps[i] for i, c in enumerate(counties) if k and c == k]
    if not rs and not in_cty:
        return None
    span = f"{years[0]}–{years[-1]}" if years else "2009 on"
    parts = []
    if rs:
        water = Counter(r["reached_water"] for _d, r in rs if r.get("reached_water"))
        gross = sum(r.get("gross_bbl") or 0 for _d, r in rs)
        rec = sum(r.get("recovered_bbl") or 0 for _d, r in rs)
        gps = sum(1 for _d, r in rs if r["placed"] == "gps")
        lease = len(rs) - gps
        how_placed = "; ".join(x for x in (
            gps and f"{gps:,} by {'its' if gps == 1 else 'their'} own GPS",
            lease and f"{lease:,} at the centre of the wells on {'its' if lease == 1 else 'their'} lease, all within a mile "
                      f"of that centre") if x)
        head = (f"oilfield loss reports within {RADIUS_MI:g} mi (RRC Form H-8, {span}): {len(rs):,} placed closely enough to "
                f"count here ({how_placed}), {gross:,.0f} bbl lost and {rec:,.0f} recovered as reported")
        if water:
            head += ", reaching water " + ", ".join(f"{n} {k}" for k, n in sorted(water.items(), key=lambda kv: -kv[1]))
        parts.append(head)
        d0, r0 = rs[0]
        nw = r0.get("lease_wells")
        how = ("its own GPS" if r0["placed"] == "gps" else
               "its lease's only well" if nw == 1 else f"the centre of its lease's {nw:,} wells" if nw else "its lease's wells")
        parts.append(f"nearest: {r0.get('date') or r0.get('year')}, {r0.get('liquid') or 'liquid unstated'}, "
                     f"{_bbl(r0.get('gross_bbl'))} lost and {_bbl(r0.get('recovered_bbl'))} recovered, at "
                     f"{_a(r0['facility']) if r0.get('facility') else 'a facility unstated'}, {r0.get('cause') or 'cause unstated'}, "
                     f"{d0 / MILE_M:.1f} mi away by {how}")
    elif in_cty:
        parts.append(f"oilfield loss reports (RRC Form H-8, {span}): none placed within {RADIUS_MI:g} mi")
    if in_cty:
        w = sum(1 for r in in_cty if r.get("reached_water"))
        pw = sum(1 for r in in_cty if r.get("liquid") == "produced water")
        if len(in_cty) == 1:
            parts.append(f"{cty} County holds 1 report however placed, {'reaching' if w else 'not reaching'} water"
                         + (", of produced water" if pw else ""))
        else:
            parts.append(f"{cty} County holds {len(in_cty):,} reports however placed, {w:,} of them reaching water"
                         + (f", {pw:,} of produced water" if pw else ""))
    return (" — ".join(parts) + " — a loss the operator reported, as reported: not a spill's footprint, its cleanup or a "
            "finding of contamination; a lease-placed point is the centre of the lease's wells, not where the loss was")
