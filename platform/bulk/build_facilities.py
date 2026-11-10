#!/usr/bin/env python3
"""
build_facilities — rail, airports and military land as local layers.

    python3 platform/bulk/build_facilities.py

Four small public layers, pulled once and kept beside the other overlays:

    data/facilities/rail.geojson              NTAD North American Rail Network,
                                              Texas lines (16,522), with owner,
                                              trackage rights, subdivision, NET
                                              class, tracks, passenger flag
    data/facilities/airports.geojson          TxDOT Texas Airports (365 points,
                                              FAA code, customs flag)
    data/overlays/airport_boundaries.geojson  TxDOT airport property (192 polygons)
    data/overlays/military.geojson            TxDOT military boundaries (43 polygons)

Lines and points live under data/facilities because landoverlay's point-in-
polygon index has nothing to do with them; the two polygon sets go under
data/overlays so Overlays.hits() answers "is this parcel on an airport or a
base" the same way it answers a CCN or a city.

WHY RAIL. It was the first item on the industrial engine's "not measured"
list: spur access decides heavy industrial, and a plant that cannot get a
railcar is a different asset from one that can. What this layer gives is the
distance to the nearest ACTIVE line and whose it is. It does not give a spur,
a switch agreement, or the railroad's willingness — those are conversations
with the Class I's industrial development office, and the popup says so.

NET codes, per the FRA NARN dictionary: M main line, O other/branch, I
industrial lead, Y yard, S siding, X out of service, A abandoned, R removed.
The pass measures against M, O, I, S and Y; the last three are not track a
tenant can use and are kept in the file only so the answer "nearest rail is
abandoned" can be given rather than silently skipped.
"""
from __future__ import annotations
import json, os, ssl, sys, urllib.parse, urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OVERLAYS = os.path.join(ROOT, "data", "overlays")
FACILITIES = os.path.join(ROOT, "data", "facilities")
_CA = "/root/.ccr/ca-bundle.crt"

TXDOT = "https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/"
RAIL_URL = ("https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/"
            "NTAD_North_American_Rail_Network_Lines/FeatureServer/0/query")
AIRPORTS_URL = TXDOT + "Texas_Airports/FeatureServer/0/query"
AIRPORT_BOUNDS_URL = TXDOT + "Texas_Airport_Boundaries/FeatureServer/0/query"
MILITARY_URL = TXDOT + "Texas_Military_Boundaries/FeatureServer/0/query"

NET_LABEL = {"M": "main line", "O": "branch line", "I": "industrial lead", "Y": "yard",
             "S": "siding", "X": "out of service", "A": "abandoned", "R": "removed"}
ACTIVE_NET = ("M", "O", "I", "S", "Y")


def _get(url: str, params: dict, timeout: int = 180, retries: int = 4) -> dict:
    """GET JSON, retrying a dropped request with backoff (2, 4, 8, 16 s). The
    per-county pulls that build on this (geology, traffic, PAD-US, HIFLD) used
    to fail a county on one hiccup of an ArcGIS host. A 403 or 407 is a
    refusal: raised at once and never retried (round 6's network rule)."""
    import time
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-facilities)"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            if getattr(e, "code", None) in (403, 407):     # a refusal is never retried (round 6's network rule)
                raise
            if attempt >= retries:
                raise
            time.sleep(min(30.0, 2.0 * (2 ** attempt)))
    raise RuntimeError(f"{url}: no attempt made (retries={retries})")   # each attempt above returns or raises


def _pull(url: str, where: str, fields: str, page: int = 1000) -> list:
    feats, offset = [], 0
    while True:
        d = _get(url, {"where": where, "outFields": fields, "outSR": "4326", "f": "geojson",
                       "orderByFields": "OBJECTID", "resultRecordCount": page,
                       "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"{url.split('/services/')[1].split('/')[0]}: no features at offset "
                             f"{offset} — {str(d)[:120]}")
        feats += got
        if len(got) < page:
            return feats
        offset += page


def _write(dest: str, feats: list, meta: dict) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    meta = {**meta, "retrieved": date.today().isoformat(), "features": len(feats)}
    with open(dest[:-len(".geojson")] + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  {os.path.basename(dest):<28} {len(feats):>6,} features  {os.path.getsize(dest)/1e6:.1f} MB")


def _feature(g: dict | None, props: dict, tol_m: float, nd: int = 5) -> dict | None:
    g = simplify_geometry(g, tol_m, nd=nd)
    if g is None:
        return None
    ff = {"type": "Feature", "properties": props, "geometry": g}
    bb = bbox(g)
    if bb:
        ff["bbox"] = [round(v, 5) for v in bb]
    return ff


def build_rail() -> None:
    raw = _pull(RAIL_URL, "STATEAB='TX'",
                "OBJECTID,RROWNER1,RROWNER2,TRKRGHTS1,TRKRGHTS2,SUBDIV,NET,TRACKS,PASSNGR,STRACNET,MILES",
                page=2000)
    feats = []
    for f in raw:
        p = f.get("properties") or {}
        rights = [p[k] for k in ("TRKRGHTS1", "TRKRGHTS2") if p.get(k)]
        props = {"OWNER": p.get("RROWNER1") or "", "OWNER2": p.get("RROWNER2") or None,
                 "RIGHTS": ", ".join(rights) or None, "SUBDIV": (p.get("SUBDIV") or "").strip() or None,
                 "NET": p.get("NET") or "", "CLASS": NET_LABEL.get(p.get("NET") or "", "unknown"),
                 "TRACKS": p.get("TRACKS"), "PASSNGR": p.get("PASSNGR"),
                 "STRACNET": p.get("STRACNET"), "MILES": round(p.get("MILES") or 0.0, 3)}
        ff = _feature(f.get("geometry"), {k: v for k, v in props.items() if v is not None}, 30.0)
        if ff:
            feats.append(ff)
    _write(os.path.join(FACILITIES, "rail.geojson"), feats, {
        "source": "North American Rail Network Lines (FRA / BTS National Transportation Atlas Database), Texas subset",
        "source_url": RAIL_URL.replace("/query", ""),
        "note": ("Line centrelines with owning railroad (RROWNER1/2), trackage rights, subdivision, NET "
                 "class (M main line, O branch, I industrial lead, Y yard, S siding, X out of service, "
                 "A abandoned, R removed), track count, passenger and STRACNET flags. facilities_bulk "
                 "measures parcels against M/O/I/S/Y only. Distance to a line is not a spur: a switch, "
                 "a siding agreement and the railroad's industrial-development office decide rail service."),
        "simplify_tolerance_m": 30.0,
    })


def build_airports() -> None:
    raw = _pull(AIRPORTS_URL, "1=1", "OBJECTID,ARPRT_NM,FAA_CD,CSTMS_FLAG,CNTY_NBR")
    feats = []
    for f in raw:
        p = f.get("properties") or {}
        props = {"NAME": (p.get("ARPRT_NM") or "").strip(), "FAA": (p.get("FAA_CD") or "").strip() or None,
                 "CUSTOMS": (p.get("CSTMS_FLAG") or "N").upper() == "Y", "COUNTY_NBR": p.get("CNTY_NBR")}
        ff = _feature(f.get("geometry"), {k: v for k, v in props.items() if v is not None}, 0.0)
        if ff:
            feats.append(ff)
    _write(os.path.join(FACILITIES, "airports.geojson"), feats, {
        "source": "TxDOT Texas Airports (Aviation Division), ArcGIS Online feature service",
        "source_url": AIRPORTS_URL.replace("/query", ""),
        "note": ("Public-use airports as points with FAA identifier and a customs (port of entry) flag. "
                 "No runway length or surface is carried on this layer, so 'airport 4 mi' says nothing "
                 "about whether a jet can land there; the FAA identifier is the key to look that up."),
    })
    raw = _pull(AIRPORT_BOUNDS_URL, "1=1", "OBJECTID,ARPRT_NM,FAA_CD,ARPT_TYP")
    feats = []
    for f in raw:
        p = f.get("properties") or {}
        props = {"NAME": (p.get("ARPRT_NM") or "").strip(), "FAA": (p.get("FAA_CD") or "").strip() or None,
                 "TYPE": p.get("ARPT_TYP")}
        ff = _feature(f.get("geometry"), {k: v for k, v in props.items() if v is not None}, 30.0)
        if ff:
            feats.append(ff)
    _write(os.path.join(OVERLAYS, "airport_boundaries.geojson"), feats, {
        "source": "TxDOT Texas Airport Boundaries (Aviation Division), ArcGIS Online feature service",
        "source_url": AIRPORT_BOUNDS_URL.replace("/query", ""),
        "note": "Airport property polygons for 192 airports. A parcel inside one is airport land, not a site.",
        "simplify_tolerance_m": 30.0,
    })


def build_military() -> None:
    raw = _pull(MILITARY_URL, "1=1", "OBJECTID,MILIT_NM,MILIT_TYP")
    feats = []
    for f in raw:
        p = f.get("properties") or {}
        props = {"NAME": (p.get("MILIT_NM") or "").strip(), "BRANCH": p.get("MILIT_TYP")}
        ff = _feature(f.get("geometry"), {k: v for k, v in props.items() if v is not None}, 30.0)
        if ff:
            feats.append(ff)
    _write(os.path.join(OVERLAYS, "military.geojson"), feats, {
        "source": "TxDOT Texas Military Boundaries, ArcGIS Online feature service",
        "source_url": MILITARY_URL.replace("/query", ""),
        "note": ("Installation boundaries for 43 bases, reservations and ranges. A parcel inside one is "
                 "federal or state land; the layer carries no accident-potential or noise zones, which "
                 "are per-installation JLUS documents."),
        "simplify_tolerance_m": 30.0,
    })


if __name__ == "__main__":
    build_rail()
    build_airports()
    build_military()
