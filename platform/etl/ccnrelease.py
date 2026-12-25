"""CCN-release screening for one parcel, from data/water/ccn_release.json
(build_ccn_release.py: Water Code §13.254(a-1), (a-2) and §13.2541(b) as
amended through 2023, the 2020 census brackets, county adjacency).

What it reads: the water and sewer CCNs the ccn pass stamped, the roll's
acreage, the county, the city or ETJ the city pass stamped. What it cannot
read, and says: whether the tract is actually receiving water or sewer
service, whether it sits in a platted subdivision that is, and whether the
holder's compensation makes the path worth taking. A screening, never an
entitlement — the statute's own words are "may petition" and "is entitled
to that release" only once every element is shown to the PUC.
"""
from __future__ import annotations

import functools
import json
import os
import re

import ccnprovider

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "ccn_release.json")
# The retail utilities the six 500,000+ cities own, as their CCNs are named.
CITY_UTILITY_ALIASES = {
    "houston": ("city of houston",), "san antonio": ("san antonio water system", "saws", "city of san antonio"),
    "dallas": ("city of dallas", "dallas water utilities"), "austin": ("city of austin", "austin water"),
    "fort worth": ("city of fort worth", "fort worth water"), "el paso": ("el paso water", "city of el paso", "el paso water utilities"),
}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def table() -> dict:
    return _load()


def _named(v) -> bool:
    return bool(v) and str(v).upper() != "NONE"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _norm_county(c) -> str:
    return re.sub(r"\s+county$", "", str(c or "").strip(), flags=re.I)


def _city_holds(city: str, holders: list[str]) -> bool:
    c = str(city or "").strip().lower()
    if not c:
        return False
    names = [h.lower() for h in holders]
    for alias in CITY_UTILITY_ALIASES.get(c, (f"city of {c}",)):
        if any(alias in h for h in names):
            return True
    return any(re.search(rf"\b{re.escape(c)}\b", h) and ("city" in h or "water" in h) for h in names)


def screen(rec: dict) -> dict | None:
    """{"ccns": [...], "acres": float|None, "county": str, "paths": [...], "bars": [...], "unread": [...],
    "county_streamlined": bool|None, "county_why": str, "status": "no_ccn" | "screened" | "no_table",
    "open": [the holders no bar reaches]} or None when the CCN pass has not run on the parcel."""
    w, s = rec.get("parcel.water_ccn"), rec.get("parcel.sewer_ccn")
    if w is None and s is None:
        return None
    t = table()
    if not t:
        return {"status": "no_table"}
    holders = [*ccnprovider.parts(w), *ccnprovider.parts(s)]             # one for each certificate
    out = {"ccns": holders, "water": w if _named(w) else None, "sewer": s if _named(s) else None,
           "acres": _num(rec.get("parcel.gross_acres")), "county": _norm_county(rec.get("parcel.county")),
           "paths": [], "bars": [], "unread": [], "county_streamlined": None, "county_why": "", "status": "screened"}
    if not holders:
        out["status"] = "no_ccn"
        return out
    th = t.get("thresholds", {})
    a1, a25 = float(th.get("acres_13_254_a1", 50)), float(th.get("acres_13_2541", 25))
    ce = (t.get("counties") or {}).get(out["county"])
    if ce:
        out["county_streamlined"], out["county_why"] = bool(ce.get("streamlined")), str(ce.get("why") or "")
    else:
        out["county_why"] = "county not in the 2020 table" if out["county"] else "county unknown"
    # the big-city bar (a-2): inside a 500,000+ city or its ETJ, with that city or its utility holding the certificate
    city = rec.get("parcel.in_city")
    etj = rec.get("parcel.etj_of")
    big = t.get("big_cities") or {}
    barred: set[str] = set()
    for where, name in (("inside", city), ("in the ETJ of", etj)):
        if _named(name):
            for part in str(name).split("|"):
                part = part.strip()
                mine = [h for h in dict.fromkeys(holders) if part in big and _city_holds(part, [h])]
                if mine:
                    barred.update(mine)
                    # the statute's bar is on the certificate the city holds: another utility's over the same tract is
                    # another petition (2026-12-25)
                    several = sum(h in mine for h in holders) > 1
                    whose = ("the certificate" if set(mine) == set(holders) else
                             f"{' and '.join(mine)}'s certificate{'s' if several else ''}")
                    one = "a petition" + ("" if set(mine) == set(holders) else " for them" if several else " for it")
                    out["bars"].append(
                        f"{where} {part} (population {big[part]:,}) with {whose} held by the city or its utility — "
                        f"§13.254(a-2) bars {one} under (a-1) or §13.2541; the remedy is contesting involuntary "
                        "certification at the PUC")
    out["open"] = [h for h in dict.fromkeys(holders) if h not in barred]
    acres = out["acres"]
    if acres is None:
        out["unread"].append("the roll carries no acreage, so the 25- and 50-acre tests are unread")
    else:
        if acres >= a25 and out["county_streamlined"]:
            out["paths"].append(f"§13.2541 streamlined expedited release: {acres:,.1f} acres meets the {a25:,.0f}-acre test and {out['county']} County qualifies ({out['county_why']})")
        elif acres >= a25 and out["county_streamlined"] is False:
            out["paths"].append(f"§13.2541 does not reach {out['county']} County ({out['county_why']})")
        if acres >= a1:
            out["paths"].append(f"§13.254(a-1) expedited release: {acres:,.1f} acres meets the {a1:,.0f}-acre test; it needs a written service request the holder refuses, cannot meet or conditions improperly, after at least 90 days")
        if acres < a25:
            out["paths"].append(f"{acres:,.1f} acres is under both the {a25:,.0f}-acre (§13.2541) and {a1:,.0f}-acre (§13.254(a-1)) tests — release only with the holder's consent or by PUC decertification for failure to serve")
        elif acres < a1 and not (out["county_streamlined"] and acres >= a25):
            out["paths"].append(f"{acres:,.1f} acres is under the {a1:,.0f}-acre test of §13.254(a-1)")
    out["unread"].append("whether the tract is actually receiving water or sewer service, or lies in a platted subdivision that is")
    out["unread"].append("the compensation an appraisal would set for the holder")
    return out
