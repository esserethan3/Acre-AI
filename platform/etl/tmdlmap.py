"""Whether a parcel lies in the watershed of one of TCEQ's total maximum daily loads (TMDLs), and in the area of its
implementation plan (I-Plan), read at render time from data/overlays/tmdl_watersheds.geojson (build_tmdl_watersheds.py:
TCEQ's TMDL map service, with the dates of TCEQ's summary of completed TMDLs) through landoverlay.

In TCEQ's words, "A TMDL is like a budget for pollution—determining how much is too much of a particular pollutant",
and "An I-Plan puts the TMDL into action by outlining the steps necessary to reduce pollutant loads through regulatory
and voluntary activities". Inside a watershed the line names each TMDL project holding the centroid, with TCEQ's TMDL
id, the pollutant, the fiscal year TCEQ adopted it and its I-Plan; each assessment unit watershed holding it, with the
segment and the dates TCEQ adopted and EPA approved its TMDL; and each I-Plan area. It says, in EPA's words, that the
TMDL allocates loads to the sources of the pollutant, a wasteload allocation to the point sources regulated under
NPDES. A watershed is TCEQ's drawing of the land that drains to the water body, not a finding about the parcel's water.
Silent outside every watershed and without the layer. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402
from coastalbarrier import M_PER_DEG  # noqa: E402

LAYER = "tmdl_watersheds"
BUDGET = ("in TCEQ's words, a TMDL \"is like a budget for pollution—determining how much is too much of a particular "
          "pollutant\", and an I-Plan \"puts the TMDL into action by outlining the steps necessary to reduce pollutant "
          "loads through regulatory and voluntary activities\"")
ALLOCATION = ("in EPA's words, a TMDL \"allocates load reductions necessary to the source(s) of the pollutant\", a "
              "wasteload allocation to the point sources regulated under NPDES, \"e.g. wastewater treatment facilities, "
              "some stormwater discharges and concentrated animal feeding operations (CAFOs)\"")
TAIL = "a watershed is TCEQ's drawing of the land that drains to the water body, not a finding about this parcel's water"


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def meta() -> dict:
    return _ov().meta(LAYER) if has_layer() else {}


def at(lat, lon) -> dict | None:
    """{"project": [props], "au": [props], "iplan": [props]} for the boundaries holding the point; None without the
    layer or coordinates."""
    if not has_layer():
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    out: dict[str, list] = {"project": [], "au": [], "iplan": []}
    for f in _ov().near(lat, lon, LAYER, 50 / M_PER_DEG, 50 / M_PER_DEG, whole=False):
        if landoverlay._in_geom(lon, lat, f["geometry"]):
            p = dict(f.get("properties") or {})
            if p.get("KIND") in out:
                out[p["KIND"]].append(p)
    for k, key in (("project", "TMDL_ID"), ("au", "AU_ID"), ("iplan", "IPLAN_ID")):
        # one project per TMDL id: the smallest boundary holding the point names it
        rows = sorted(out.get(k) or [], key=lambda p: (p.get(key) or "", p.get("ACRES") or 0))
        seen, keep = set(), []
        for p in rows:
            if p.get(key) not in seen:
                seen.add(p.get(key))
                keep.append(p)
        out[k] = keep
    return out


def _project(p: dict, iplans: list) -> str:
    """One TMDL project; its I-Plan with the plan's id where the plan's own area holds the point too."""
    s = f"TCEQ's TMDL project \"{p.get('NAME') or 'unnamed'}\" (TMDL {p.get('TMDL_ID') or 'id not given'}) for {p.get('POLLUTANT')}"
    if p.get("FY_ADOPTED"):
        s += f", adopted in fiscal {p['FY_ADOPTED']}"
    if not p.get("IPLAN"):
        return s + ", with no I-Plan named on TCEQ's map"
    q = next((q for q in iplans if (q.get("NAME") or "").lower() == p["IPLAN"].lower()), None)
    return s + (f", with the I-Plan \"{p['IPLAN']}\" ({q.get('IPLAN_ID')}), whose own area holds the centroid" if q
                else f", with the I-Plan \"{p['IPLAN']}\"")


def _au(p: dict) -> str:
    """One assessment unit. The summary table's dates outrank the layer's STATUS: the layer, stamped 2025-06-11 when
    read on 2026-11-08, marks 27 units in development whose TMDLs the table of 2026-09-18 dates as adopted and
    approved; "in development" is said only where the table gives no date."""
    s = f"assessment unit {p.get('AU_ID')}" + (f" ({p['SEGMENT']})" if p.get("SEGMENT") else "")
    s += f", its {p.get('POLLUTANT')} TMDL"
    if p.get("STATUS") == "Development" and not (p.get("ADOPTED") or p.get("EPA_APPROVED")):
        return s + " still in development on TCEQ's map"
    bits = []
    if p.get("ADOPTED"):
        bits.append(f"adopted by TCEQ {p['ADOPTED']}")
    if p.get("EPA_APPROVED"):
        bits.append(f"approved by EPA {p['EPA_APPROVED']}")
    s += (" " + " and ".join(bits)) if bits else " complete on TCEQ's map"
    if p.get("IPLAN_APPROVED"):
        s += f", its I-Plan approved {p['IPLAN_APPROVED']}"
    return s + (", an addendum to an earlier TMDL" if p.get("ADDENDUM") else "")


def describe(lat, lon) -> str | None:
    """The tmdl watershed line, or None outside every watershed, without the layer or without coordinates."""
    w = at(lat, lon)
    if not w or not any(w.values()):
        return None
    m = meta()
    parts = []
    named = {(p.get("IPLAN") or "").lower() for p in w["project"]}
    others = [q for q in w["iplan"] if (q.get("NAME") or "").lower() not in named]
    if w["project"]:
        parts.append("in the watershed of " + "; and of ".join(_project(p, w["iplan"]) for p in w["project"]))
    if w["au"]:
        parts.append("in the watershed of " + "; and of ".join(_au(p) for p in w["au"]))
    if others:
        ip = "; ".join(f"{p.get('IPLAN_ID')} (\"{p.get('NAME')}\", for {p.get('POLLUTANT')})" for p in others)
        parts.append(f"inside the area of the implementation plan{'s' if len(others) > 1 else ''} {ip}")
    return ("tmdl watershed: the centroid lies " + "; ".join(parts)
            + f" (TCEQ's TMDL map and its summary of completed TMDLs, read {m.get('retrieved') or 'undated'}) — "
            + BUDGET + "; " + ALLOCATION + "; " + TAIL)
