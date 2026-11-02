"""The adopted desired future conditions (DFCs) that name a parcel's county,
its groundwater conservation district or its whole groundwater management
area, looked up at render time from data/water/dfc_2021.json
(build_dfc.py: TWDB's 2021 joint-planning summaries, one per GMA).

A DFC is the districts' planning target for an aquifer across a county
or district — the state the modeled available groundwater is computed
to hold. It is not a measurement at any well, not a permit and not a
ceiling on a parcel's pumping; the site line says so every time.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "dfc_2021.json")
ADOPTED = ("relevant", "matrix", "gma_wide")
# the summaries' spellings that differ from the roll's county names
COUNTY_ALIASES = {"kleburg": "kleberg"}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "records": [], "by_gma": {}}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    by = {}
    for r in d.get("records", []):
        by.setdefault(str(r["gma"]), []).append(r)
    d["by_gma"] = by
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def norm_county(c) -> str:
    s = re.sub(r"\s+county$", "", str(c or "").strip().lower())
    s = re.sub(r"[^a-z]", "", s)
    return COUNTY_ALIASES.get(s, s)


def norm_gcd(g) -> str:
    s = str(g or "").strip().lower()
    s = s.replace("groundwater conservation district", "gcd").replace("underground water conservation district", "uwcd")
    s = s.replace("water conservation district", "wcd").replace("conservation district", "cd")
    return re.sub(r"[^a-z0-9]", "", s)


# formations and subdivisions the summaries plan by, under the aquifer the parcel is mapped to (the tables' own titles say which)
PARENTS = {"antlers": "trinity", "glen_rose": "trinity", "hensell": "trinity", "hosston": "trinity", "paluxy": "trinity", "travis_peak": "trinity",
           "twin_mountain": "trinity", "northern_trinity": "trinity",                            # GMA 8: Northern Trinity and Woodbine aquifer formations
           "calvert_bluff": "carrizo_wilcox", "simsboro": "carrizo_wilcox", "hooper": "carrizo_wilcox",   # GMA 12: Carrizo-Wilcox formations
           "chicot": "gulf_coast", "evangeline": "gulf_coast", "jasper": "gulf_coast", "burkeville": "gulf_coast",  # GMA 15: Gulf Coast Aquifer System units
           "freshwater_edwards": "edwards_bfz", "saline_edwards": "edwards_bfz",                    # GMA 10: Edwards (BFZ) subdivisions
           "salt_basin_portion_of_the_west_texas_bolsons": "west_texas_bolsons"}
DROP = {"northern_subdivision", "western_subdivision", "outcrop"}


def aquifer_key(name) -> set:
    """mag.keys over the summary's aquifer wording — 'Aquifer', 'Aquifer
    System' and 'aquifer formations' dropped, a formation carrying the
    aquifer it belongs to as well — so a parcel mapped to Trinity meets
    GMA 8's Antlers row and one mapped to Carrizo meets GMA 12's Simsboro."""
    from mag import keys                                       # platform/etl is on sys.path where this module is imported
    s = re.sub(r"\s+(?:aquifers?(?: system)?|aquifer formations)\b", "", str(name or ""), flags=re.I)
    if re.search(r"edwards group of the edwards-trinity", s, re.I):
        s = "Edwards-Trinity (Plateau)"
    out = set()
    for k in keys(s):
        if k in DROP:
            continue
        out.add(k)
        if k in PARENTS:
            out.add(PARENTS[k])
    return out


def gmas_for_county(county, gcd=None) -> list[str]:
    """The GMAs whose adopted conditions name this county (or, failing that,
    its district) — for a parcel the groundwater-setting pass has not yet
    stamped with parcel.gma."""
    d = _load()
    ck = norm_county(county)
    gk = {norm_gcd(x) for x in re.split(r"\s+/\s+", str(gcd or "")) if x.strip() and x.strip().upper() != "NONE"}
    by_county, by_gcd = [], []
    for g, recs in d["by_gma"].items():
        for r in recs:
            if r["table"] == "non_relevant":
                continue
            if ck and ck in [norm_county(k) for k in (r.get("county_keys") or [])] and g not in by_county:
                by_county.append(g)
            if r.get("gcd") and norm_gcd(r["gcd"]) in gk and g not in by_gcd:
                by_gcd.append(g)
    return sorted(by_county or by_gcd, key=int)


def gmas_of(gma) -> list[str]:
    """'12', '12 / 13' or 12 → ['12', '13']; NONE and blanks → []."""
    if gma in (None, "") or str(gma).strip().upper() == "NONE":
        return []
    return [p.strip() for p in re.split(r"[/,]", str(gma)) if p.strip() and p.strip().upper() != "NONE"]


def for_parcel(county, gma, gcd=None) -> dict | None:
    """The adopted conditions and non-relevant declarations that reach this
    county (in the parcel's GMA or GMAs): {"gmas": [...], "county": [...],
    "district": [...], "gma_wide": [...], "non_relevant": [...],
    "adopted": [dates], "revised": [dates], "info": {gma: meta}}, or None when
    the parcel's GMA is unknown or the store has nothing for it."""
    d = _load()
    gmas = gmas_of(gma)
    if not gmas:
        return None
    ck = norm_county(county)
    gk = {norm_gcd(x) for x in re.split(r"\s+/\s+", str(gcd or "")) if x.strip() and x.strip().upper() != "NONE"}
    out = {"gmas": gmas, "county": [], "district": [], "gma_wide": [], "non_relevant": [], "adopted": set(), "revised": set(), "info": {}}
    found = False
    for g in gmas:
        info = (d.get("meta") or {}).get("gmas", {}).get(g)
        if info:
            out["info"][g] = info
        for r in d["by_gma"].get(g, []):
            found = True
            if r["table"] == "non_relevant":
                out["non_relevant"].append(r)
                continue
            if r.get("adopted"):
                out["adopted"].add(r["adopted"])
            if r.get("revised"):
                out["revised"].add(r["revised"])
            keys = [norm_county(k) for k in (r.get("county_keys") or [])]
            if ck and ck in keys:
                out["county"].append(r)
            elif r.get("statement_counties"):
                continue                                       # names other counties in its own words: not this parcel's
            elif r.get("gcd") and not r.get("counties") and norm_gcd(r["gcd"]) in gk:
                out["district"].append(r)
            elif not r.get("counties") and not r.get("gcd"):
                out["gma_wide"].append(r)
    if not found:
        return None
    out["adopted"] = sorted(out["adopted"])
    out["revised"] = sorted(out["revised"])
    return out


def phrase(r: dict) -> str:
    """One record in words: the aquifer, then the statement as printed (a
    matrix cell as the builder wrote it out), then a differing period or
    footnote the summary attached."""
    p = r.get("parsed") or {}
    if r["table"] == "matrix":
        span = f" from {p['baseline_year']} through {p['target_year']}" if p.get("baseline_year") and p.get("target_year") else ""
        s = f"{r['aquifer']}: {p['feet']:g} ft of average drawdown{span} (a figure from the summary's table)"
    else:
        s = f"{r['aquifer'] + ': ' if r.get('aquifer') else ''}“{r['statement']}”"
        if r.get("period_note"):
            s += f" ({r['period_note'].rstrip(')').split('(', 1)[-1]})"
        elif p.get("period_source") == "table header" and p.get("baseline_year"):
            s += f" ({p['baseline_year']} through {p['target_year']} per the table heading)"
    if r.get("note"):
        s += f" — TWDB's footnote: {r['note'].rstrip('.')}"
    return s
