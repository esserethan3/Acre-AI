"""Modeled available groundwater (MAG) by county and aquifer, read at render
time from data/mag/mag_2021.csv (built by platform/bulk/build_mag.py from
TWDB's 2021 joint-planning summaries).

Why a lookup and not a parcel field. A MAG is the pumping, in acre-feet a
year by decade, that the districts of a Groundwater Management Area (GMA)
planned for a county-aquifer so the adopted desired future condition holds.
It belongs to the county-aquifer-GMA, not to any tract: stamping it onto
twelve million parcels would suggest a per-parcel quantity that does not
exist, and would cost a rewrite of every county file for a number that
changes only when TWDB publishes the next cycle. So the site line asks here,
with the parcel's county, its GMA (gwcontext_bulk) and the aquifers mapped
under it (designations_bulk, gwcontext_bulk), and says what the county's
table says — labelled as the planning quantity it is.

Nothing here allocates. `summary()` returns the county's rows aggregated by
aquifer; the caller words the caveat, and the tests check that it does.
"""
from __future__ import annotations

import csv
import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CSV_PATH = os.path.join(ROOT, "data", "mag", "mag_2021.csv")
META_PATH = os.path.join(ROOT, "data", "mag", "mag.meta.json")
DECADES = ("2020", "2030", "2040", "2050", "2060", "2070", "2080")
CYCLE = "2021 joint planning"


def keys(name) -> set:
    """Canonical aquifer keys for a name from any of the three vocabularies —
    TWDB's overlay names (TRINITY, EDWARDS, CARRIZO, GULF_COAST, minor
    aquifers as "Queen City" or "YEGUA JACKSON"), the GWDB's, and the MAG
    tables' ("Edwards (Balcones Fault Zone)", "Carrizo-Wilcox", "Ogallala and
    Edwards-Trinity (High Plains)"). Same rules as gwdb_bulk.aquifer_keys,
    with hyphens folded so "Yegua-Jackson" and "YEGUA JACKSON" meet."""
    out = set()
    for part in re.split(r"/|\band\b|,", str(name or "").replace("_", " ")):
        p = part.strip().lower()
        if not p or p == "none":
            continue
        if p.startswith("edwards-trinity (high"):
            out.add("edwards_trinity_hp")
        elif p.startswith("edwards-trinity"):
            out.add("edwards_trinity")
        elif p.startswith("edwards"):
            out.add("edwards_bfz")
        elif p.startswith("carrizo"):
            out.add("carrizo_wilcox")
        elif p.startswith("hueco"):
            out.add("hueco")
        elif p.startswith("gulf coast"):
            out.add("gulf_coast")
        elif p.startswith("pecos valley"):
            out.add("pecos_valley")
        elif p.startswith("ogallala"):
            out.add("ogallala")
        elif p.startswith("seymour"):
            out.add("seymour")
        elif p.startswith("trinity"):
            out.add("trinity")
        else:
            out.add(re.sub(r"[\s\-]+", "_", re.sub(r"\s*\(.*?\)\s*", " ", p)).strip("_"))
    return out


def _norm_county(c) -> str:
    return re.sub(r"\s+county$", "", str(c or "").strip().lower())


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    """({county → [rows]}, meta). Rows carry ints (or None) per decade."""
    by_county: dict[str, list] = {}
    if os.path.exists(CSV_PATH):
        with open(CSV_PATH, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                row = dict(r)
                for d in DECADES:
                    v = r.get("y" + d, "")
                    row["y" + d] = int(v) if v not in ("", None) else None
                by_county.setdefault(_norm_county(r["county"]), []).append(row)
    meta = {}
    if os.path.exists(META_PATH):
        with open(META_PATH, encoding="utf-8") as fh:
            meta = json.load(fh)
    return by_county, meta


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[1]


def county_rows(county, gma=None) -> list[dict]:
    rows = _load()[0].get(_norm_county(county), [])
    if gma not in (None, ""):
        rows = [r for r in rows if str(r["gma"]) == str(gma)]
    return list(rows)


def summary(county, gma=None) -> dict | None:
    """The county's MAG aggregated by aquifer group — every subunit, basin and
    planning area summed — for the parcel's GMA when it has rows there, else
    for every GMA the county has rows in (flagged `gma_fallback`). None when
    the tables hold nothing for the county."""
    gma = None if gma in (None, "") or str(gma).upper() == "NONE" else str(gma)
    rows = county_rows(county, gma)
    fallback = False
    if not rows and gma is not None:
        rows = county_rows(county)
        fallback = bool(rows)
    if not rows:
        return None
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["aquifer_group"], {"group": r["aquifer_group"], "keys": keys(r["aquifer_group"]),
                                                   "rows": 0, "notes": set(), "gmas": set(), "sums": {d: None for d in DECADES}})
        g["rows"] += 1
        g["gmas"].add(str(r["gma"]))
        if r.get("note"):
            g["notes"].add(str(r["gma"]))
        for d in DECADES:
            v = r["y" + d]
            if v is not None:
                g["sums"][d] = (g["sums"][d] or 0) + v
    out = []
    for g in groups.values():
        present = [d for d in DECADES if g["sums"][d] is not None]
        if not present:
            continue
        vals = [g["sums"][d] for d in present]
        out.append({"group": g["group"], "keys": g["keys"], "rows": g["rows"], "gmas": sorted(g["gmas"], key=int),
                    "first_year": present[0], "first_af": vals[0], "last_year": present[-1], "last_af": vals[-1],
                    "constant": len(set(vals)) == 1, "noted_gmas": sorted(g["notes"], key=int)})
    out.sort(key=lambda a: (-(a["first_af"] or 0), a["group"]))
    m = _load()[1]
    gmas = sorted({str(r["gma"]) for r in rows}, key=int)
    runs = sorted({r["gam_run"] for r in rows if r.get("gam_run")})
    adopted = sorted({d for n in gmas for d in (m.get("gmas", {}).get(n, {}).get("dfc_adopted") or [])})
    notes = [n for n in ((m.get("gmas", {}).get(x, {}).get("notes") or []) for x in gmas) for n in n]
    return {"county": str(county), "gma": gma, "gma_fallback": fallback, "gmas": gmas, "gam_runs": runs,
            "aquifers": out, "cycle": CYCLE, "dfc_adopted": adopted, "notes": notes,
            "missing_gmas": [str(x) for x in (m.get("missing") or [])]}
