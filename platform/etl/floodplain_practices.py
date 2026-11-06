"""The floodplain management practices of the community a parcel lies in, as the regional flood planning groups recorded
them in the 2023 regional flood plans, read at render time from data/water/floodplain_practices.json
(build_floodplain_practices.py, from TWDB's State Flood Plan viewer), for the flood plan line.

The community is the city whose limits hold the centroid (parcel.in_city, TxDOT's city limits), else the county, as on
the NFIP community line. Each field is the planning group's answer to TWDB's question (Exhibit D, Table 20): floodplain
management regulations, minimum regulations under Water Code § 16.3145, NFIP participation, higher standards, the level
of enforcement, the level of floodplain management practices, and a stormwater or drainage fee. Unknown is the group's
own answer and is said as unknown.

The NFIP answer is set beside FEMA's NFIP Community Status Book (nfip_communities.py), the program's own record, and
where the two differ the clause says what FEMA's book holds. A county row that carries a county seat's NFIP number is
said to be possibly the city's entry. A planning group's entry, never a review of the ordinance, and never the parcel's
flood zone.
"""
from __future__ import annotations

import functools
import json
import os
import re

import nfip_communities

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "floodplain_practices.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
LABELS = (("regulations", "floodplain management regulations"),
          ("minimum_code", "minimum regulations under Water Code § 16.3145"),
          ("nfip", "NFIP participant"),
          ("higher", "higher standards"),
          ("enforcement", "enforcement"),
          ("practices", "floodplain management practices"),
          ("drainage_fee", "stormwater or drainage fee"))


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, county key -> row, ENTITY_ID -> row, TxDOT city name -> (ENTITY_ID, how), county key -> FEMA's name for the
    one other community's number the county row carries); empty without the file."""
    if not os.path.exists(PATH):
        return {}, {}, {}, {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    cols = d.get("columns") or []
    counties = {county_key(names[f]): dict(zip(cols, r)) for f, r in (d.get("counties") or {}).items() if f in names}
    munis = {k: dict(zip(cols, r)) for k, r in (d.get("municipalities") or {}).items()}
    cities = {n: tuple(v) for n, v in (d.get("cities") or {}).items()}
    meta = d.get("meta") or {}
    other = {county_key(n.get("county")): n["fema_name"] for n in meta.get("codes_not_the_entitys") or []
             if n.get("fema_name")}
    return meta, counties, munis, cities, other


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def county(name) -> dict | None:
    return _load()[1].get(county_key(name)) if name else None


def city(name) -> tuple[dict, str] | None:
    """(the city's row, how it was joined) for a TxDOT city name, or None where the plans' table has no entry for it."""
    hit = _load()[3].get(str(name or "").strip())
    if not hit:
        return None
    r = _load()[2].get(hit[0])
    return (r, hit[1]) if r else None


def _fema(c: dict | None) -> str:
    if c is None:
        return "has no entry for it"
    if not c.get("participating"):
        return "lists it as not in the program"
    prog = "Emergency" if c.get("program") == "emergency" else "Regular"
    return f"has it in the {prog} Program" + (f" since {c['joined']}" if c.get("joined") else "")


def nfip_note(plan: str, c: dict | None) -> str:
    """Where the plans' NFIP answer differs from FEMA's book for the same community, what FEMA's book holds; else ''."""
    fema = bool(c and c.get("participating"))
    if plan == "unknown" or (plan == "yes") == fema:
        return ""
    return f" (FEMA's NFIP Community Status Book, the program's own record, {_fema(c)})"


def describe(r: dict, fema: dict | None = None, *, fema_known: bool = True) -> str:
    """"floodplain management regulations yes, …, stormwater or drainage fee unknown" for one row, the NFIP answer set
    beside FEMA's book where fema_known."""
    bits = []
    for key, label in LABELS:
        v = str(r.get(key) or "unknown")
        bits.append(f"{label} {v}" + (nfip_note(v, fema) if key == "nfip" and fema_known else ""))
    return ", ".join(bits)


def parcel_parts(county_name, in_city) -> list[str]:
    """One clause for the city whose limits hold the centroid, else the county; a city the plans' table has no entry for
    adds the county's, which answers outside city limits."""
    parts: list[str] = []
    cities = [c.strip() for c in str(in_city or "").split("|") if c.strip() and c.strip().upper() != "NONE"]
    need_county = not cities
    for name in cities:
        hit = city(name)
        if hit is None:
            parts.append(f"{name}, whose limits hold the centroid, has no entry in the plans' table")
            need_county = True
            continue
        r, _how = hit
        cid = (nfip_communities.city(name) or {}).get("cid")
        parts.append(f"{name}: " + describe(r, nfip_communities.community(cid), fema_known=bool(cid)))
    if need_county:
        r = county(county_name)
        if r:
            cty = re.sub(r"\s+county$", "", str(county_name).strip(), flags=re.I) + " County"
            hit = nfip_communities.county(county_name)
            fema = nfip_communities.community(hit[0]) if hit else None
            scope = (", whose entry answers outside city limits" if cities else
                     " (city limits not checked for this parcel)" if in_city is None else "")
            other = _load()[4].get(county_key(county_name))
            note = (f" (the table's row for the county carries the NFIP community number FEMA's book gives \u201c{other}\u201d, "
                    "so it may be that community's entry)") if other else ""
            parts.append(f"{cty}{scope}: " + describe(r, fema, fema_known=hit is not None) + note)
    return parts


def clause(county_name, in_city=None) -> str:
    """'floodplain management as the regional flood planning groups recorded it in the 2023 plans (TWDB's State Flood
    Plan viewer, read …): Kerr County: floodplain management regulations yes, … — a planning group's entry, not a review
    of the ordinance', or '' without the store or a county."""
    m = meta()
    if not m or not county_name:
        return ""
    parts = parcel_parts(county_name, in_city)
    if not parts:
        return ""
    return ("floodplain management as the regional flood planning groups recorded it in the 2023 plans (TWDB's State "
            f"Flood Plan viewer, read {m.get('retrieved') or 'undated'}): " + "; ".join(parts)
            + " — a planning group's entry, not a review of the ordinance")
