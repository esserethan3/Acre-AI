"""
landtax — what a parcel's known taxing units charge, from the Comptroller's
statewide rate report (platform/bulk/build_tax_rates.py).

    rates_for("Llano", in_city="Llano", school_district="Llano ISD")
    -> {"year": 2025, "county": 0.25953, "isd": 0.7843, "city": 0.5387, "total": 1.58253,
        "units": ["Llano County 0.2595", "Llano ISD 0.7843", "Llano (city) 0.5387"],
        "not_counted": "MUD, ESD, hospital, college and water districts"}

The total is the sum of the units this program can place a parcel in — the
county always, the school district where the schools pass ran, the city
where the city pass put the parcel inside one. Special districts are real
money (a MUD can add a dollar) and are NOT counted, because their boundaries
are not a layer here; every rendering says so. Rates are per $100 of taxable
value; `total` is the same unit (1.58 means 1.58%).
"""
from __future__ import annotations
import json, os, re

_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "facilities", "tax_rates.json")
_cache: dict = {}
NOT_COUNTED = "MUD, ESD, hospital, college and water districts"


def _norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", str(s).lower())
    s = re.sub(r"\b(independent school district|consolidated independent school district|cisd|isd|city of|town of|village of)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load(path: str = _TABLE) -> dict | None:
    if path in _cache:
        return _cache[path]
    if not os.path.exists(path):
        _cache[path] = None
        return None
    with open(path, encoding="utf-8") as fh:
        t = json.load(fh)
    by_type: dict = {}
    for uid, (name, rate) in t["units"].items():
        by_type.setdefault(uid[-2:], {}).setdefault(_norm(name), []).append((uid[:3], name, rate))
    t["_by_type"] = by_type
    _cache[path] = t
    return t


def _pick(cands: list, ccode: str | None):
    """Prefer the unit filed under the parcel's county; else the only one; else None (ambiguous)."""
    if not cands:
        return None
    same = [c for c in cands if ccode and c[0] == ccode]
    if len(same) == 1:
        return same[0]
    if len(cands) == 1:
        return cands[0]
    return None


def rates_for(county: str | None, in_city: str | None = None, school_district: str | None = None,
              path: str = _TABLE) -> dict | None:
    t = load(path)
    if not t or not county:
        return None
    ccode = t["county_code"].get(county) or t["county_code"].get(str(county).title())
    out = {"year": t["year"], "county": None, "isd": None, "city": None, "units": [], "missing": [],
           "not_counted": NOT_COUNTED}
    cu = t["units"].get(f"{ccode}-000-00") if ccode else None
    if cu:
        out["county"] = cu[1]; out["units"].append(f"{county} County {cu[1]:.4f}")
    else:
        out["missing"].append("county")
    if school_district:
        u = _pick(t["_by_type"].get("02", {}).get(_norm(school_district), []), ccode)
        if u:
            out["isd"] = u[2]; out["units"].append(f"{u[1]} {u[2]:.4f}")
        else:
            out["missing"].append("school district")
    if in_city and str(in_city).upper() != "NONE":
        u = _pick(t["_by_type"].get("03", {}).get(_norm(in_city), []), ccode)
        if u:
            out["city"] = u[2]; out["units"].append(f"{u[1]} (city) {u[2]:.4f}")
        else:
            out["missing"].append("city")
    if out["county"] is None and out["isd"] is None and out["city"] is None:
        return None
    out["total"] = round(sum(v for v in (out["county"], out["isd"], out["city"]) if v), 6)
    return out
