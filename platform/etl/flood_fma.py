"""The FEMA Flood Mitigation Assistance projects TWDB maps in a county (its 2015-2022 applications), read at render time
from data/water/flood_fma.json (build_flood_fma.py), for the flood plan line.

FMA is FEMA's grant for reducing flood damage to repetitive-loss and severe repetitive-loss structures insured under the
NFIP; TWDB administers it for Texas, and a city, county or district applies on owners' behalf. The county's list is
TWDB's map of applications and grants, some still under review, never a finding about the parcel.
"""
from __future__ import annotations

import functools
import json
import os
import re

from flood_plan import money

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_fma.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
KINDS = (("Elevation", "elevation", "elevations"), ("Acquisition", "acquisition", "acquisitions"),
         ("Drainage", "drainage project", "drainage projects"), ("Planning", "planning grant", "planning grants"))
STATES = (("Complete", "complete"), ("In Progress", "in progress"), ("Application Under Review", "under review"))


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, county key -> [project dicts, largest first]); empty without the file."""
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    cols = d.get("columns") or []
    return d.get("meta") or {}, {county_key(names[f]): [dict(zip(cols, r)) for r in v or []]
                                 for f, v in (d.get("counties") or {}).items() if f in names}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def projects(name) -> list[dict]:
    return _load()[1].get(county_key(name)) or [] if name else []


def _count(rows: list[dict], key: str, table) -> str:
    bits = []
    for item in table:
        n = sum(1 for r in rows if r.get(key) == item[0])
        if n:
            bits.append(f"{n} {item[1] if len(item) == 2 else (item[1] if n == 1 else item[2])}")
    return ", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else (bits[0] if bits else "")


def clause(county_name) -> str:
    """'FEMA's Flood Mitigation Assistance, which TWDB administers for Texas (TWDB's map of the 2015–2022 applications,
    read …), lists N projects in Y County: … — …', or '' where it lists none, without the store or a county."""
    m = meta()
    ps = projects(county_name) if m else []
    if not ps:
        return ""
    cty = re.sub(r"\s+county$", "", str(county_name).strip(), flags=re.I)
    fed, tot = sum(p.get("federal") or 0 for p in ps), sum(p.get("total") or 0 for p in ps)
    # TWDB's Structures_Mitigated counts the homes an elevation or acquisition treats; on a drainage project or a planning
    # grant it counts the structures in the project's area, which the clause does not repeat as if they were treated.
    st = sum(int(p.get("structures") or 0) for p in ps if p.get("type") in ("Elevation", "Acquisition"))
    parts = [_count(ps, "type", KINDS)] + ([f"{st:,} structure{'s' if st != 1 else ''} to elevate or acquire"] if st else [])
    parts += [f"{money(fed)} federal of {money(tot)}", _count(ps, "status", STATES)]
    big = ps[0]
    n = len(ps)
    lead = (f", the largest {big.get('project')} for {big.get('applicant')} ({money(big.get('total'))}, FY{big.get('fy')}, "
            f"{dict(STATES).get(str(big.get('status')), big.get('status'))})" if n > 1 else
            f": {big.get('project')} for {big.get('applicant')} (FY{big.get('fy')})")
    return (f"FEMA's Flood Mitigation Assistance, which TWDB administers for Texas (TWDB's map of the 2015–2022 "
            f"applications, read {(m.get('read_at') or 'undated')[:10]}), lists {n} project{'s' if n != 1 else ''} in "
            f"{cty} County ({'; '.join(parts)}){lead} — FEMA grants a city, county or district applies for (an owner cannot "
            f"apply directly) to reduce flood damage to NFIP-insured repetitive-loss structures; an application under "
            f"review is not a grant")
