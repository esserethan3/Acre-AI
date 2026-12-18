"""Acre's land side at a place: the statewide overlays and the water read, offline.

The overlays (data/overlays, read by landoverlay.Overlays) say which groundwater district, aquifers, management
area, utility territories, watersheds and plays cover a point. The water read is readiness.water_readiness, the
Readiness Water component as the portal scores it, fed with the stamps designations_bulk.groundwater makes from the
same overlays: the integration adds no second water engine.

Everything here is read at a point. Where a parcel's outline is not held, the point is the tract's centroid, and
each finding says it was read there and not across the parcel: a boundary that crosses a district line is not seen.
"""
from __future__ import annotations

import os
import sys
import threading

from .. import provenance as P

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SOURCE = "acre.overlays"
WATER_SOURCE = "acre.readiness.water"
LENS_SOURCE = "acre.oilfield_lens"
# overlay -> (what it says, the property that names it)
CONTEXT = {
    "gcd": ("groundwater conservation district", ("DISTNAME", "SHORTNAM", "NAME")),
    "aquifers": ("major aquifer", ("AQ_NAME",)),
    "minor_aquifers": ("minor aquifer", ("AQU_NAME", "AQ_NAME", "NAME")),
    "brackish_aquifers": ("brackish aquifer studied by TWDB", ("TWDB_AQ",)),
    "gma": ("groundwater management area", ("GMAnum",)),
    "pgma": ("priority groundwater management area", ("PGMA_NAME", "PGMA_SHORT")),
    "edwards_zones": ("Edwards Aquifer zone", ("TYPE",)),
    "ccn_water": ("water utility certificated service area", ("UTILITY", "NAME")),
    "ccn_sewer": ("sewer utility certificated service area", ("UTILITY", "NAME")),
    "pws_areas": ("public water system service area", ("NAME", "PWSName")),
    "rwpa": ("regional water planning area", ("REG_NAME", "LETTER")),
    "huc8": ("watershed (HUC 8)", ("SUBBASIN", "HUC_8")),
    "electric_territories": ("electric utility territory", ("NAME",)),
    "school_districts": ("school district", ("NAME",)),
    "critical_habitat": ("critical habitat", ("comname", "COMNAME", "NAME")),
    "cbrs": ("Coastal Barrier Resources System unit", ("NAME",)),
    "military": ("military installation", ("NAME", "SITE_NAME")),
    "npl_sites": ("Superfund site", ("NAME", "SITE_NAME")),
    "airport_boundaries": ("airport boundary", ("NAME",)),
    "collapse_structures": ("mapped collapse structure", ("NAME",)),
    "capture_zones": ("public water supply capture zone", ("NAME",)),
    "university_lands": ("University Lands", ("NAME", "Block")),
    "permian_aus": ("USGS assessment unit (oil and gas play)", ("au_name",)),
}
SURFACE_LAYERS = ("critical_habitat", "cbrs", "military", "npl_sites", "airport_boundaries", "collapse_structures",
                  "capture_zones", "university_lands")
_ov = None
_lock = threading.Lock()


def _overlays():
    global _ov
    with _lock:
        if _ov is None:
            if ROOT not in sys.path:
                sys.path.insert(0, ROOT)
            from landoverlay import Overlays
            _ov = Overlays()
        return _ov


def _name(props: dict, keys: tuple) -> str | None:
    for k in keys:
        v = props.get(k)
        if v not in (None, ""):
            return str(v).strip()
    return None


def at_point(lat: float, lon: float) -> dict:
    """What the statewide overlays say at a point: each layer's names there, or that the layer was read and holds
    nothing there. A layer not on the machine is listed as unavailable."""
    try:
        ov = _overlays()
    except Exception as exc:                                        # noqa: BLE001
        return {"availability": P.Availability("unavailable", SOURCE, f"overlays not readable: {exc}").to_dict()}
    have = set(ov.layer_names())
    layers, missing = {}, []
    for layer, (what, keys) in CONTEXT.items():
        if layer not in have:
            missing.append(layer)
            continue
        hits = ov.hits(lat, lon, layer)
        names = sorted({n for n in (_name(h, keys) for h in hits) if n})
        layers[layer] = {"what": what, "names": names, "inside": bool(hits)}
    status = "incomplete" if missing else "available"
    return {"point": {"lat": lat, "lon": lon}, "layers": layers, "missing_layers": missing,
            "availability": P.Availability(status, SOURCE, ("layers not on this machine: " + ", ".join(missing))
                                           if missing else "").to_dict()}


def aquifers_at(lat: float, lon: float) -> tuple[list[str], list[str]]:
    """The major and minor aquifers mapped at a point, and nothing else: what a radius search sorts on."""
    ov = _overlays()
    have = set(ov.layer_names())
    out = []
    for layer in ("aquifers", "minor_aquifers"):
        keys = CONTEXT[layer][1]
        hits = ov.hits(lat, lon, layer) if layer in have else []
        out.append(sorted({n for n in (_name(h, keys) for h in hits) if n}))
    return out[0], out[1]


def stamps(lat: float, lon: float) -> dict:
    """The portal's groundwater stamps at a point (parcel.gcd, parcel.major_aquifer, and the Edwards zone and PGMA
    where they apply), made by the same function the statewide index uses."""
    ov = _overlays()
    bulk = os.path.join(ROOT, "platform", "bulk")
    if bulk not in sys.path:
        sys.path.insert(0, bulk)
    import designations_bulk as dz
    return dz.groundwater(ov.hits(lat, lon, "gcd"), ov.hits(lat, lon, "aquifers"), ov.hits(lat, lon, "edwards_zones"),
                          ov.hits(lat, lon, "pgma"), ov.hits(lat, lon, "lcra_wqz"))


def water_read(lat: float, lon: float, county: str, acres: float | None, need_afy: float | None) -> dict:
    """The Readiness Water component at a point, for a need in acre-feet a year (none: a land read with no need).
    It is Acre's scored read, kept apart from the oilfield water intelligence of the oilfield lens."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import readiness
    try:
        st = stamps(lat, lon)
    except Exception as exc:                                        # noqa: BLE001
        return {"availability": P.Availability("unavailable", WATER_SOURCE, f"stamps not made: {exc}").to_dict()}
    lay = at_point(lat, lon).get("layers", {})
    ccn = (lay.get("ccn_water") or {}).get("names") or []
    rec = {"parcel.county": county, "parcel.gross_acres": acres, "parcel.water_ccn": " / ".join(ccn) if ccn else None,
           **st}
    target = {"water_afy": float(need_afy or 0.0)}
    comp = readiness.water_readiness(rec, target)
    return {"what": "Readiness Water component, read at the tract's centroid", "stamps": st, "need_afy": need_afy,
            "facts": list(comp.get("facts") or []), "estimates": list(comp.get("estimates") or []),
            "confirm": list(comp.get("confirm") or []), "penalties": list(comp.get("penalties") or []),
            "score": comp.get("score"), "confidence": comp.get("confidence"),
            "basis": "estimated", "read_at": "centroid",
            "availability": P.Availability("available", WATER_SOURCE).to_dict()}


def oilfield_lens(lat: float | None, lon: float | None, county: str | None, gcd: str | None = None) -> dict:
    """The oilfield water lens at a point (platform/etl/oilfieldlens.py), the one the portal's oilfield presentation
    opens on: supply, demand and disposal, each fact a site line's own sentence with its reach and the dates its
    stores were read, and an absence said as an absence within its reach. The record handed to it is the one the
    statewide index would hold for the tract's point (its location, county and groundwater-district stamp), so the
    lens reads here exactly as it reads in the portal. It is no part of the Readiness Water score and says so."""
    if lat is None or lon is None:
        return {"availability": P.Availability("unavailable", LENS_SOURCE, "no point is held for the tract").to_dict()}
    etl = os.path.join(ROOT, "platform", "etl")
    if etl not in sys.path:
        sys.path.insert(0, etl)
    try:
        import oilfieldlens
        rec = {"location.lat": lat, "location.lon": lon, "parcel.county": county}
        if gcd:
            rec["parcel.gcd"] = gcd
        lz = oilfieldlens.lens(rec)
    except Exception as exc:                                        # noqa: BLE001
        return {"availability": P.Availability("unavailable", LENS_SOURCE,
                                               f"the lens could not be read: {type(exc).__name__}").to_dict()}
    facts = [f for p in lz["parts"] for f in p["facts"]]
    dates = sorted(d for f in facts for d in (f.get("read"), f.get("read_last")) if d)
    unbuilt = [f["row"] for f in facts if str(f.get("silence") or "").startswith("not yet held")]
    reason = ("stores not built here for: " + ", ".join(unbuilt)) if unbuilt else "read at the tract's point"
    av = P.Availability("incomplete" if unbuilt else "available", LENS_SOURCE, reason,
                        as_of=dates[-1] if dates else None)
    return {"what": "the oilfield water lens, read at the tract's centroid", "read_at": "centroid", "basis": "reported",
            "district": lz.get("district"), "district_from": lz.get("district_from"), "basin": lz.get("basin"),
            "parts": lz["parts"], "is_not": lz["is_not"], "facts": len(facts),
            "silent": sum(1 for f in facts if not f.get("text")),
            "read_from": dates[0] if dates else None, "read_to": dates[-1] if dates else None,
            "availability": av.to_dict()}
