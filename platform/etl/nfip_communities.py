"""The NFIP standing of the community a parcel lies in, read at render time from data/water/nfip_communities.json
(build_nfip_communities.py, from FEMA's NFIP Community Status Book on OpenFEMA).

An NFIP community is the local government FEMA lists for an area: a city that is its own community for its limits, and a
county's community for the county outside the cities. The parcel's community is the city whose limits hold the centroid
(parcel.in_city, TxDOT's city limits), else the county's. Its standing says whether an NFIP policy can be bought there
and at what Community Rating System discount. It is never the parcel's flood zone, which is FEMA's map.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "nfip_communities.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
MAP_NOTES = {
    "M": "no elevation determined — all Zone A, C and X",
    "L": "original FIRM by letter — all Zone A, C and X",
    "NSFHA": "no Special Flood Hazard Area — all Zone C",
    ">": "dated after the book's report",
    "E": "entry in the Emergency Program",
    "N/A": "not applicable at this time",
    "S": "suspended community",
    "W": "withdrawn community",
}
NOT_IN_BOOK = ("has no entry in FEMA's NFIP Community Status Book, which lists every participating community and every "
               "one FEMA has sanctioned: not in the program, so no NFIP policy is sold there")


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, communities by CID, county key -> (CID, county name), TxDOT city name -> {cid, how}); empty without the
    file."""
    if not os.path.exists(PATH):
        return {}, {}, {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    cols = d.get("columns") or []
    communities = {cid: dict(zip(cols, row), cid=cid) for cid, row in (d.get("communities") or {}).items()}
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    counties = {county_key(names[f]): (cid, f"{names[f]} County") for f, cid in (d.get("counties") or {}).items()
                if f in names}
    pcols = d.get("plan_columns") or []
    for cid, row in (d.get("plans") or {}).items():
        if cid in communities:
            communities[cid]["plan"] = dict(zip(pcols, row))
    return d.get("meta") or {}, communities, counties, d.get("cities") or {}


@functools.lru_cache(maxsize=1)
def _takeup():
    """County key -> FEMA's residential take-up row as a dict; empty without the store or the table."""
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    cols = d.get("takeup_columns") or []
    return {county_key(names[f]): dict(zip(cols, row), name=f"{names[f]} County")
            for f, row in (d.get("takeup") or {}).items() if f in names}


def takeup_clause(county_name) -> str | None:
    """How many of the county's residential structures carry an NFIP policy, in its SFHA and county-wide (FEMA)."""
    t = _takeup().get(county_key(county_name))
    if not t or t.get("structures") is None:
        return None
    def share(n, d):
        return f"{n:,} of {d:,} ({100 * n / d:.1f}%)" if d else f"{n:,}"
    head = f"in {t['name']}, FEMA counts"
    if t.get("structures_sfha"):
        body = (f"{share(t.get('insured_sfha') or 0, t['structures_sfha'])} residential structures in the Special Flood "
                f"Hazard Area with an NFIP policy, and {share(t.get('insured') or 0, t['structures'])} county-wide")
    else:
        body = (f"no residential structure in a Special Flood Hazard Area, and {share(t.get('insured') or 0, t['structures'])} "
                "residential structures county-wide with an NFIP policy")
    return f"{head} {body}" + (f" (as of {t['as_of']})" if t.get("as_of") else "")


def reload() -> None:
    _load.cache_clear()
    _takeup.cache_clear()


def meta() -> dict:
    return _load()[0]


def community(cid) -> dict | None:
    return _load()[1].get(str(cid)) if cid else None


def county(name) -> tuple[str, str] | None:
    """(CID, 'Kerr County') for the county's own community; None for a county the store does not tie to one."""
    return _load()[2].get(county_key(name))


def city(name) -> dict | None:
    """{"cid", "how"} for a TxDOT city name; None for a name the store's city table does not hold."""
    return _load()[3].get(str(name or "").strip())


def standing(c: dict) -> str:
    """The community's standing in the program, from its status-book row."""
    if not c.get("participating"):
        bits = ["not in the NFIP"]
        if c.get("sanction"):
            when = f", effective {c['sanction_date']}" if c.get("sanction_date") else ""
            kind = f" ({c['sanction_kind']})" if c.get("sanction_kind") else ""
            bits.append(f"sanctioned{when}{kind} — in FEMA's words, a loss of eligibility to buy federally backed flood "
                        "insurance")
        if c.get("map_date"):
            bits.append(f"flood map {c['map_date']}")
        return "; ".join(bits)
    if c.get("program") == "emergency":
        bits = [f"in the NFIP's Emergency Program since {c.get('joined')}, with limited coverage"]
    else:
        bits = [f"in the NFIP's Regular Program since {c.get('joined')}"]
    if c.get("map_date"):
        note = MAP_NOTES.get(c.get("map_note") or "")
        bits.append(f"flood map {c['map_date']}" + (f" ({note})" if note else ""))
    if c.get("first_firm") and c.get("first_firm") != c.get("map_date"):
        bits.append(f"first rate map {c['first_firm']}")
    if c.get("crs_class") is not None:
        cls = f"Community Rating System class {c['crs_class']}" + (f" since {c['crs_since']}" if c.get("crs_since") else "")
        s, o = c.get("sfha_discount_pct"), c.get("non_sfha_discount_pct")
        if s is not None and o is not None and (s or o):
            cls += f": NFIP premiums {s}% lower inside the Special Flood Hazard Area, {o}% outside"
        elif s or o:                    # a side with no figure is said so, where it printed 0% (2026-12-19)
            side, other, pct = ("inside", "outside", s) if s else ("outside", "inside", o)
            cls += f": NFIP premiums {pct}% lower {side} the Special Flood Hazard Area; no figure is given {other} it"
        else:
            cls += ": no premium discount"
        bits.append(cls)
    return "; ".join(bits)


def plan_clause(c: dict) -> str:
    """The community's newest FEMA hazard mitigation plan, or that FEMA's list holds none for it."""
    p = c.get("plan")
    if not p:
        return "no hazard mitigation plan in FEMA's list for it"
    kind = f", {str(p['type']).lower()}" if p.get("type") else ""
    title = f"{p['title']}{kind}" if p.get("title") else (p.get("type") or "unnamed")
    st = str(p.get("status") or "status not given")
    if st == "Approved":
        bits = [f"approved {p['approved']}" if p.get("approved") else "approved"]
        if p.get("expires"):
            bits.append(f"expires {p['expires']}")
        return f"FEMA hazard mitigation plan {title}: " + ", ".join(bits)
    if st == "Expired":
        return f"FEMA hazard mitigation plan {title}: expired" + (f" {p['expires']}" if p.get("expires") else "")
    if st in ("APA", "Approvable Pending Adoption"):
        return f"FEMA hazard mitigation plan {title}: approvable pending adoption" + (f" since {p['apa']}" if p.get("apa") else "")
    return f"FEMA hazard mitigation plan {title}: {st.lower()}"


def parcel_parts(county_name, in_city) -> list[str]:
    """One clause per community that answers for the centroid: each city whose limits hold it, else the county's. A
    city the store cannot tie to a community adds the county's community, for reference."""
    parts: list[str] = []
    cities = [c.strip() for c in str(in_city or "").split("|") if c.strip() and c.strip().upper() != "NONE"]
    need_county = not cities
    for name in cities:
        hit = city(name)
        if hit is None:
            parts.append(f"{name}, whose limits hold the centroid, is not in this store's city table (rebuilt from "
                         "TxDOT's city layer)")
            need_county = True
            continue
        c = community(hit.get("cid"))
        if c is not None:
            parts.append(f"{name} (CID {c['cid']}), whose limits hold the centroid: {standing(c)}; {plan_clause(c)}")
        elif hit.get("cid"):
            parts.append(f"{name} (CID {hit['cid']}), whose limits hold the centroid, {NOT_IN_BOOK}")
        elif hit.get("how") == "census code, no community":
            parts.append(f"{name}, whose limits hold the centroid, is a census place FEMA's community layer ties to no "
                         "NFIP community, and the status book has no entry under its name, so its standing is not stated "
                         "here")
            need_county = True
        else:
            parts.append(f"{name}, whose limits hold the centroid, matches no community in FEMA's community layer or "
                         "status book by census code or name, so its standing is not stated here")
            need_county = True
    hit = county(county_name) if need_county else None
    if hit:
        cid, name = hit
        if cities:
            scope = "for reference, the county's community, which answers outside city limits"
        elif in_city is None:
            scope = "the county's community, which answers outside city limits (city limits not checked for this parcel)"
        else:
            scope = "the county's community, which answers outside city limits"
        c = community(cid)
        parts.append(f"{name} (CID {cid}), {scope}: {standing(c)}; {plan_clause(c)}" if c is not None else
                     f"{name} (CID {cid}), {scope}, {NOT_IN_BOOK}")
    return parts
