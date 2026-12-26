"""Produced-water chemistry near a tract — the `produced_water_chemistry` site line, read at render time.

    samples   the USGS National Produced Waters Geochemical Database v3.0 (data/water/produced_water_chem.json.gz,
              build_produced_water_chem.py): Texas samples of water produced with oil or gas within 10 mi of the
              centroid — how many, from which formations, each formation's median TDS and chloride as published, the
              sampled interval and the years sampled, and how many fall in the 1,000–9,999 mg/L band; then the nearest
              sample's formation, interval, TDS and how that TDS was obtained
    county    the county's samples USGS could place only at its centroid, counted and never measured from

WHERE A SAMPLE IS. Only a sample with its own coordinate that lies inside, or within a mile of, the county USGS gives it
is measured from. A centroid is not a well, and a point more than a mile outside its own county disagrees with the
record in a way that cannot be settled from it (the store's meta.county_check counts them).

WHAT A RECORD IS NOT. One sample of water produced from one well and formation on the date it was taken — most of
them decades ago: not this parcel's produced water, not what a well drilled here would make, and not a treatment or
disposal design. Nothing is stamped and nothing feeds a score.
"""
from __future__ import annotations

import functools
import os
import re
import statistics
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
from pointgrid import MILE_M, Points, grid, rows_within                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "produced_water_chem.json.gz")
RADIUS_M = 10 * MILE_M
CONFLICT_MI = 1.0
SHOW = 3
BAND = (1000, 10000)
OBTAINED = {"measured": "reported measured", "reported calculated": "reported calculated",
            "calculated": "calculated by USGS from the major ions"}


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, every sample as a dict, the measurable samples, their grid); ({}, [], [], {}) without the store."""
    if not os.path.exists(PATH):
        return {}, [], [], {}
    own: list[bool] = []                              # whether a sample has a place of its own, in its own county

    def each(block: list) -> None:
        own.extend(s.get("located") in ("exact", "approx") and s.get("off_county_mi") is not None
                   and s["off_county_mi"] <= CONFLICT_MI for s in block)

    d = packedrows.load(PATH, "samples", at=("lat", "lon"), each=each, plain=True, fields="meta/fields")
    rows = d.get("samples") or []
    placed = Points.of(rows, keep=own)
    return d.get("meta") or {}, rows, placed, grid(placed)


@functools.lru_cache(maxsize=1)
def _at_centroid() -> Counter:
    """How many samples USGS placed only at their county's centroid, by county."""
    return Counter(_ckey(s.get("county")) for s in _load()[1] if s.get("located") == "county")


def reload() -> None:
    _load.cache_clear()
    _at_centroid.cache_clear()


def meta() -> dict:
    return _load()[0]


def _ckey(c) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"(?i)\s+county$", "", str(c or "")).lower())


def _year(s) -> int | None:
    m = re.search(r"((18|19|20)\d\d)", str(s.get("sampled") or ""))
    return int(m.group(1)) if m else None


def _named(name) -> bool:
    return bool(name) and str(name).strip().lower() != "unknown"


def _form(name) -> str:
    return str(name) if _named(name) else "unnamed formation"


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """The measurable samples within the radius, by formation; None without the store."""
    m, _rows, placed, g = _load()
    if not m:
        return None
    hits = rows_within(placed, g, lat, lon, radius_m)
    out = {"n": len(hits), "formations": [], "nearest": None, "first_year": None, "last_year": None,
           "since_2010": 0, "in_band": 0}
    if not hits:
        return out
    near = [s for s, _d in hits]
    by = {}
    for s in near:
        by.setdefault(_form(s.get("formation")), []).append(s)
    for name, ss in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        tds = [s["tds"] for s in ss if s.get("tds") is not None]
        cl = [s["Cl"] for s in ss if s.get("Cl") is not None]
        # A sample taken at one depth has no base; its depth still bounds the formation's range at both ends, or a
        # single-depth sample deeper than every interval falls outside the range the line prints for it.
        spans = [(s.get("top_ft") if s.get("top_ft") is not None else s.get("base_ft"),
                  s.get("base_ft") if s.get("base_ft") is not None else s.get("top_ft")) for s in ss]
        spans = [(t, b) for t, b in spans if t is not None]
        out["formations"].append({"name": name, "n": len(ss),
                                  "median_tds": statistics.median(tds) if tds else None,
                                  "median_cl": statistics.median(cl) if cl else None,
                                  "top_ft": min(t for t, _b in spans) if spans else None,
                                  "base_ft": max(b for _t, b in spans) if spans else None})
    years = [y for y in map(_year, near) if y]
    if years:
        out["first_year"], out["last_year"] = min(years), max(years)
        out["since_2010"] = sum(1 for y in years if y >= 2010)
    out["in_band"] = sum(1 for s in near if s.get("tds") is not None and BAND[0] <= s["tds"] < BAND[1])
    out["nearest"] = {**near[0], "m": hits[0][1]}
    return out


def county_unplaced(county) -> int:
    """How many of the county's samples USGS placed only at its centroid."""
    k = _ckey(county)
    if not k:
        return 0
    return _at_centroid()[k]


def _n(v) -> str:
    return f"{round(v):,}" if v is not None else "—"


def _dist(m) -> str:
    mi = m / MILE_M
    return f"{mi:.1f} mi away" if mi >= 0.1 else "under 0.1 mi away"


def _interval(top, base) -> str:
    if top is None:
        return ""
    return f"{_n(top)} ft" if base is None or base == top else f"{_n(top)}–{_n(base)} ft"


def clause(lat, lon, county=None) -> str | None:
    if not meta():
        return None
    s = nearby(lat, lon) if lat is not None and lon is not None else None
    cty = re.sub(r"(?i)\s+county$", "", str(county or "").strip())
    u = county_unplaced(cty) if cty and cty.upper() != "NONE" else 0
    if not (s and s["n"]) and not u:
        return None
    bits = []
    if s and s["n"]:
        fs = s["formations"]
        parts = []
        for f in fs[:SHOW]:
            chem = []
            if f["median_tds"] is not None:
                chem.append(f"median TDS {_n(f['median_tds'])} mg/L")
            if f["median_cl"] is not None:
                chem.append(f"chloride {_n(f['median_cl'])}")
            iv = _interval(f["top_ft"], f["base_ft"])
            parts.append(f"{f['name']} {f['n']:,}" + (f" ({'; '.join(x for x in (', '.join(chem), iv) if x)})" if chem or iv else ""))
        more = f", and {len(fs) - SHOW:,} more formation{'s' if len(fs) - SHOW != 1 else ''}" if len(fs) > SHOW else ""
        b = (f"{s['n']:,} USGS-compiled sample{'s' if s['n'] != 1 else ''} of water produced with oil or gas within 10 mi of "
             f"the centroid, from {len(fs):,} formation{'s' if len(fs) != 1 else ''} — " + ", ".join(parts) + more)
        if s["first_year"]:
            b += (f"; sampled {s['first_year']}" if s["first_year"] == s["last_year"] else f"; sampled {s['first_year']}–{s['last_year']}")
            b += f", {s['since_2010']:,} since 2010" if s["since_2010"] else ", none since 2010"
        if s["in_band"]:
            b += f"; {s['in_band']:,} in the 1,000–9,999 mg/L band"
        bits.append(b)
        w = s["nearest"]
        nb = f"the nearest {_dist(w['m'])}, " + (str(w["formation"]) if _named(w.get("formation"))
                                                  else "in a formation the source does not name")
        iv = _interval(w.get("top_ft"), w.get("base_ft"))
        if iv:
            nb += f" at {iv}"
        if w.get("tds") is not None:
            nb += f", TDS {_n(w['tds'])} mg/L" + (f" ({OBTAINED[w['tds_obtained']]})" if w.get("tds_obtained") in OBTAINED else "")
        # The database prints no date for some samples; say so rather than leave the reader to assume one was dropped.
        nb += f", sampled {w['sampled']}" if w.get("sampled") else ", with no sample date in the database"
        bits.append(nb)
    elif s is not None:
        bits.append("none of USGS's compiled samples with its own location lies within 10 mi of the centroid")
    if u:
        bits.append(f"{u:,} more in {cty} County {'is' if u == 1 else 'are'} placed only at the county's centroid and "
                    "not measured from")
    rev = meta().get("release_revised") or "2023"
    return ("produced-water chemistry: " + "; ".join(bits)
            + f" (USGS National Produced Waters Geochemical Database v3.0, revised {rev}; values as published, mg/L) — "
            "each is one sample from one well and formation on the date taken: not this parcel's produced water, not what "
            "a well drilled here would make, and not a treatment or disposal design")
