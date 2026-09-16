"""Total estimated recoverable storage (TERS) for a parcel's county and
aquifers, looked up at render time from data/water/ters.json
(build_ters.py: TWDB's per-GMA reports, 2013–2016).

TERS is a volume in storage at a point in time from aquifer geometry and
specific yield, tabled by county and district with the 25–75 percent
recoverable range the rule defines: not an annual supply, not a well
yield, not water available to any parcel, and — TWDB's own caveat — a
figure that ignores water levels dropping below wells, water quality,
subsidence and stream effects. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "ters.json")
# the reports' aquifer spellings that mag.keys would not fold onto the parcel's
ALIASES = {"capitan": "capitan_reef_complex", "trinty_river_alluvium": "trinity_river_alluvium", "gulf_coast_aquifer_system": "gulf_coast",
           "carrizo": "carrizo_wilcox", "saline_edwards": "edwards_bfz", "calvert_bluff": "carrizo_wilcox", "simsboro": "carrizo_wilcox", "hooper": "carrizo_wilcox"}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "records": [], "by_county": {}, "by_district": {}}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    bc, bd = {}, {}
    for r in d.get("records", []):
        if r["kind"] == "county":
            bc.setdefault(r.get("county_key") or "", []).append(r)
        else:
            bd.setdefault(norm_gcd(r["name"]), []).append(r)
    d["by_county"], d["by_district"] = bc, bd
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def norm_county(c) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"\s+county$", "", str(c or "").strip().lower()))


def norm_gcd(g) -> str:
    s = str(g or "").strip().lower()
    s = s.replace("groundwater conservation district", "gcd").replace("underground water conservation district", "uwcd")
    s = s.replace("water conservation district", "wcd").replace("conservation district", "cd").replace(" co. ", " county ")
    return re.sub(r"[^a-z0-9]", "", s)


def aquifer_keys(name) -> set:
    from mag import keys                                       # platform/etl is on sys.path where this module is imported
    out = set()
    for k in keys(re.sub(r"\s+aquifer( system)?$", "", str(name or ""), flags=re.I)):
        out.add(k)
        if k in ALIASES:
            out.add(ALIASES[k])
    return out


def for_county(county, gma=None) -> list[dict]:
    """The county's rows (every aquifer TWDB tabled for it), in the parcel's GMA(s) first."""
    rows = list(_load()["by_county"].get(norm_county(county), []))
    gmas = [p.strip() for p in re.split(r"[/,]", str(gma or "")) if p.strip() and p.strip().upper() != "NONE"]
    if gmas:
        rows.sort(key=lambda r: (0 if str(r.get("gma")) in gmas else 1, -r["total_af"]))
    else:
        rows.sort(key=lambda r: -r["total_af"])
    return rows


def for_district(gcd) -> list[dict]:
    out = []
    for name in re.split(r"\s+/\s+", str(gcd or "")):
        if name.strip() and name.strip().upper() != "NONE":
            out.extend(_load()["by_district"].get(norm_gcd(name), []))
    return out


def fmt_af(v) -> str:
    """1,175,000 → '1.2 million', 58,000 → '58,000' (acre-feet, as the reports round them)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "?"
    if v >= 1e9:
        return f"{v / 1e9:.2f} billion".replace(".00 ", " ")
    if v >= 1e6:
        return f"{v / 1e6:.1f} million".replace(".0 ", " ")
    return f"{v:,.0f}"
