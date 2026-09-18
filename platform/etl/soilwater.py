"""The seasonal water table and drainage class SSURGO maps under a parcel, read
at render time from data/water/soil_water.json (build_soil_water.py).

WHAT THIS IS FOR, AND THE ONE THING IT MUST NEVER BE READ AS. A seasonal high
water table near the surface is a DRAINAGE, FOUNDATION AND SEPTIC fact about the
mapped soil: it is why a slab needs engineering, why an absorption field may not
percolate, and why a pad may need fill. IT IS NOT A GROUNDWATER SUPPLY. Water
standing in a clay at 30 cm in spring is not an aquifer, is not a yield, and is
not evidence that a well here would produce anything. The clause says so in
words on every parcel it renders, because a reader who sees "water table 30 cm"
and thinks "shallow water, cheap well" has been misled by a true number. The
aquifer under the same tract is a different body of water at a different depth,
and the groundwater lines are what speak to it.

NULL IS NOT ZERO AND IT IS NOT UNKNOWN. SSURGO leaves the depth empty where no
water table occurs within the depth the survey describes — about 200 cm for most
Texas map units. The store keeps None, and the clause renders that as the survey
saying no seasonal water table was described in the profile, which is a finding.
It never becomes 0, and it never becomes "no data".

DOMINANT CONDITION AND WETTEST ARE BOTH CARRIED. NRCS reduces a map unit's
components two ways: the class of the largest share, and the wettest class
present at any share. A 15% very poorly drained inclusion is exactly what an
engineer needs and exactly what a dominant-condition figure hides, so where the
two disagree the clause reports both.

THE PARCEL IS A POINT. The soil pass locates each parcel by its centroid, so a
tract sits in exactly one map unit here however many its boundary crosses. The
clause states that rather than implying the whole tract was sampled.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "soil_water.json")

# Depth at or under which a seasonal water table is worth saying out loud: a
# septic absorption field in Texas needs separation from a saturated zone, and
# 60 cm is where 30 TAC 285's siting questions begin to bite. It is a reporting
# threshold, not a regulatory determination, and the clause does not pretend
# otherwise.
SHALLOW_CM = 60.0
WET = ("very poorly drained", "poorly drained", "somewhat poorly drained")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _county(name):
    cs = _load().get("counties") or {}
    n = re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I)
    return cs.get(n) or cs.get(str(name or "").strip())


def unit(county, muname, mukey=None) -> dict | None:
    """The map unit's water attributes.

    THE KEY COMES FIRST WHERE THERE IS ONE. soil_bulk now writes
    parcel.soil_mukey, so a parcel stamped by a current run joins on SSURGO's
    own identifier and the name is never consulted. Parcels stamped before that
    change carry only the map-unit NAME, and for those the name is used — safe
    because it was measured: across the 253 counties in the store, 14,548 map
    units carry 14,548 distinct names and no county repeats one. A test holds
    that invariant. Either way the match is EXACT; a name or key the store does
    not carry returns None rather than the nearest thing to it."""
    c = _county(county)
    if not c:
        return None
    units = c.get("map_units") or {}
    if mukey:
        k = str(mukey).strip()
        for u in units.values():
            if u.get("mukey") == k:
                return u
    if not muname:
        return None
    return units.get(str(muname).strip())


def _cm(v) -> str:
    return f"{v:,.0f} cm" + (f" ({v / 30.48:,.1f} ft)" if v >= 30 else "")


def clause(county, muname, mukey=None) -> str:
    """The seasonal water table and drainage for the mapped unit, or '' where the
    store does not carry it."""
    u = unit(county, muname, mukey)
    if not u:
        return ""
    bits = []
    wt, apr = u.get("wt_min_cm"), u.get("wt_aprjun_cm")
    if wt is None:
        bits.append("SSURGO describes NO seasonal water table within this map unit's profile — the survey "
                    "saying none was found to the depth it describes, which is not the same as no data")
    else:
        s = f"seasonal high water table at a minimum {_cm(wt)} below the surface"
        if apr is not None and abs(apr - wt) > 1:
            s += f", {_cm(apr)} in the April-June window"
        elif apr is not None:
            s += " and the same in the April-June window"
        if wt <= SHALLOW_CM:
            s += " — shallow enough to matter for a slab and an absorption field"
        bits.append(s)
    dr, wettest = u.get("drainage"), u.get("drainage_wettest")
    if dr:
        s = f"drainage class {str(dr).lower()} (dominant condition)"
        if wettest and str(wettest).lower() != str(dr).lower():
            s += (f", but the wettest component in the unit is {str(wettest).lower()} — an inclusion a "
                  f"dominant-condition figure hides")
        bits.append(s)
    fl = u.get("flooding")
    if fl and str(fl).lower() not in ("none", "no"):
        bits.append(f"flooding {str(fl).lower()}")
    pond = u.get("ponding_pct")
    if pond:
        bits.append(f"ponding recorded on {pond:,.0f}% of the map unit")
    if not bits:
        return ""
    pct = u.get("dominant_component_pct")
    prov = (f"SSURGO map unit {u.get('mukey')}"
            + (f", dominant component {pct:,.0f}% of the unit" if pct else "")
            + ", located by the parcel's CENTROID so one map unit stands for the tract")
    return ("; " + "; ".join(bits)
            + f" ({prov}) — MAPPED SOIL DRAINAGE, not a groundwater supply: a seasonal water table is why a "
              "slab or a septic field needs engineering, never evidence that a well here would produce")
