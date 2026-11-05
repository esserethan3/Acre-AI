"""What TWDB's Flood Infrastructure Fund has committed in a county, read at render time from data/water/flood_funding.json
(build_flood_funding.py, from the data behind TWDB's FIF Project Reporting Dashboard).

A commitment is money TWDB has committed to the responsible authority's project (a city, county or district), not a
finished work, and the county's list is TWDB's, never a finding about the parcel.
"""
from __future__ import annotations

import functools
import json
import os
import re

from flood_plan import money

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_funding.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, county key -> {"name", "projects": [dicts, largest first]}); empty without the file."""
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    cols = d.get("project_columns") or []
    out = {}
    for f, v in (d.get("counties") or {}).items():
        if f in names:
            out[county_key(names[f])] = {"name": f"{names[f]} County", "projects": [dict(zip(cols, p)) for p in v or []]}
    return d.get("meta") or {}, out


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def county(name) -> dict | None:
    return _load()[1].get(county_key(name)) if name else None


def clause(county_name) -> str:
    """'TWDB's Flood Infrastructure Fund (its project data of …) has committed $X to N projects in Y County since YYYY
    (… in grants and … in loans; K of its commitments not yet closed), the largest <name> for <authority> (…, <category>)
    — money committed to the authority's project, not a finished work', or that it has committed nothing there; '' without
    the store or a county."""
    m = meta()
    if not m or not county_name:
        return ""
    asof = m.get("data_as_of") or m.get("retrieved") or "undated"
    cty = re.sub(r"\s+county$", "", str(county_name).strip(), flags=re.I)
    c = county(county_name)
    ps = (c or {}).get("projects") or []
    if not ps:
        return f"TWDB's Flood Infrastructure Fund has committed nothing in {cty} County (its project data of {asof})"
    total = sum(p.get("total") or 0 for p in ps)
    grant = sum(p.get("grant") or 0 for p in ps)
    loan = sum(p.get("loan") or 0 for p in ps)
    firsts = sorted(str(p["first"]) for p in ps if p.get("first"))
    opened = sum(int(p.get("open") or 0) for p in ps)
    split = " and ".join(x for x in (f"{money(grant)} in grants" if grant else "",
                                     f"{money(loan)} in loans" if loan else "") if x)
    still = f"; {opened} of the commitments not yet closed" if opened else ""
    big = ps[0]
    cats = " then ".join(big.get("categories") or []) or "no category given"
    what = (f"{big.get('name') or 'an unnamed project'} for {big.get('authority') or 'an unnamed authority'} "
            f"({money(big.get('total'))}, {cats})")
    n = len(ps)
    since = f" since {firsts[0][:4]}" if firsts else ""
    lead = f", the largest {what}" if n > 1 else f": {what}"
    return (f"TWDB's Flood Infrastructure Fund (its project data of {asof}) has committed {money(total)} to {n} "
            f"project{'s' if n != 1 else ''} in {cty} County{since} ({split}{still}){lead} — money committed to the "
            f"authority's project, not a finished work")
