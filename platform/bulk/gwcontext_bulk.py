#!/usr/bin/env python3
"""
gwcontext_bulk — the groundwater setting a parcel sits in, from TWDB's own
boundaries: whether the major aquifer under it is at the surface or buried,
which minor aquifer is there too, which Groundwater Management Area plans
for it, and whether the BRACS program maps a brackish aquifer beneath it.

    python3 platform/bulk/gwcontext_bulk.py --county Comanche

Reads data/overlays/aquifers.geojson (the major aquifers the designations
pass already reads), minor_aquifers.geojson, gma.geojson and
brackish_aquifers.geojson (build_overlays.py) and writes, per parcel:

    parcel.aquifer_zone        for each mapped major aquifer under the centroid, whether the parcel is on its
                               OUTCROP (the aquifer at the surface, recharging where it rains) or its DOWNDIP
                               (buried under younger rock; confined, deeper to drill), e.g. "Trinity: downdip";
                               "unclassified" where TWDB's file leaves the polygon uncoded; NONE outside every
                               major aquifer
    parcel.minor_aquifer       the minor aquifer(s) mapped under the centroid, or NONE
    parcel.minor_aquifer_zone  outcrop / downdip for each, as above
    parcel.gma                 the Groundwater Management Area number (1–16) the parcel lies in, or NONE
    parcel.brackish_aquifer    the aquifer(s) TWDB's BRACS program maps as holding brackish water somewhere
                               beneath the centroid, or NONE — an extent, not a measured salinity
    parcel.gw_context_vintage  the dates of the four TWDB files every value above came from

WHAT THESE ARE. Boundaries drawn at state scale (the major-aquifer file is
simplified to 200 m here, the brackish extents to 300 m), so a parcel near
an aquifer's edge can fall either side of the line. Outcrop versus downdip
is the coding TWDB ships in its own layer files (AQUIFER 1 = outcrop,
2 = subcrop, read from the legend in NEW_major_aquifers.lyr and
Minor_Aquifers.lyr); 30 of the 139 major-aquifer polygons carry code 0,
which the legend does not name, and those are written "unclassified" rather
than guessed. A GMA is the planning area whose districts adopt desired
future conditions and receive modeled available groundwater: it says who
plans, not how much this parcel may pump. A brackish-aquifer polygon says
the program mapped brackish water in that aquifer somewhere within it; the
measured salinity nearest the parcel is gwdb_bulk's nearby TDS, kept
separate on purpose.
"""
from __future__ import annotations
import argparse, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402
from polytree import PolyTree                                      # noqa: E402

MAJOR, MINOR, GMA, BRACKISH = "aquifers", "minor_aquifers", "gma", "brackish_aquifers"
FIELDS = ("parcel.aquifer_zone", "parcel.minor_aquifer", "parcel.minor_aquifer_zone", "parcel.gma", "parcel.brackish_aquifer",
          "parcel.gw_context_vintage")
ZONE = {1: "outcrop", 2: "downdip", 0: "unclassified"}
VINTAGE = "TWDB major aquifers (2007 file), minor aquifers (2017-10-04), GMAs (2021-05-21), brackish aquifers (2024-08-20)"


def pretty(name) -> str:
    """TRINITY → Trinity, EDWARDS-TRINITY → Edwards-Trinity, HUECO_BOLSON → Hueco Bolson, the way designations_bulk writes them."""
    s = str(name or "").replace("_", " ").strip()
    return s.title() if s else ""


def zones(hits: list, name_key: str) -> tuple[str, str]:
    """(names joined, "Name: zone" joined) from a point's polygon hits, one entry per aquifer name,
    each aquifer's zone being the code(s) of the polygons that hold the point."""
    by: dict = {}
    for p in hits:
        n = pretty(p.get(name_key))
        if not n:
            continue
        try:
            code = int(p.get("AQUIFER"))
        except (TypeError, ValueError):
            code = 0
        by.setdefault(n, set()).add(ZONE.get(code, "unclassified"))
    if not by:
        return "NONE", "NONE"
    names = " / ".join(sorted(by))
    zone = " / ".join(f"{n}: {' and '.join(sorted(z))}" for n, z in sorted(by.items()))
    return names, zone


def run(path: str, ov: Overlays, idx: dict | None = None) -> dict:
    data, st = cadio.read_lite(path, ("location.lon", "location.lat") + FIELDS)
    layers = set(ov.layer_names())
    missing = [L for L in (MAJOR, MINOR, GMA, BRACKISH) if L not in layers]
    if missing:
        raise SystemExit(f"{os.path.basename(path)}: overlay missing — run build_overlays.py for {', '.join(missing)}")
    idx = idx if idx is not None else {}
    for L in (MAJOR, MINOR, GMA, BRACKISH):
        if L not in idx:
            idx[L] = PolyTree(ov._layer(L)["features"])
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None and r.get("location.lat") is not None]
    for r in data.values():
        if isinstance(r, dict):
            for f in FIELDS:
                r.pop(f, None)
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    major = idx[MAJOR].all_many(lons, lats); minor = idx[MINOR].all_many(lons, lats)
    gma = idx[GMA].all_many(lons, lats); brack = idx[BRACKISH].all_many(lons, lats)
    n_out = n_down = n_minor = n_brack = 0
    for r, mj, mn, g, b in zip(recs, major, minor, gma, brack):
        _, zone = zones(mj, "AQ_NAME")
        r["parcel.aquifer_zone"] = zone
        n_out += "outcrop" in zone; n_down += "downdip" in zone
        names, mzone = zones(mn, "AQU_NAME")
        r["parcel.minor_aquifer"] = names; r["parcel.minor_aquifer_zone"] = mzone
        n_minor += names != "NONE"
        nums = sorted({str(int(p["GMAnum"])) for p in g if p.get("GMAnum") is not None})
        r["parcel.gma"] = " / ".join(nums) if nums else "NONE"
        bn = sorted({pretty(p.get("TWDB_AQ")) for p in b if p.get("TWDB_AQ")})
        r["parcel.brackish_aquifer"] = " / ".join(bn) if bn else "NONE"
        n_brack += bool(bn)
        r["parcel.gw_context_vintage"] = VINTAGE
    cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": len(recs), "on_outcrop": n_out, "on_downdip": n_down, "minor_aquifer": n_minor, "brackish_extent": n_brack}


def main() -> None:
    ap = argparse.ArgumentParser(description="Aquifer zone, minor aquifer, GMA and brackish extent per parcel")
    ap.add_argument("--county", required=True)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    path = os.path.join(a.cad_dir, f"{a.county}.json")
    if not os.path.exists(path):
        raise SystemExit(f"{a.county}: no county file")
    t0 = time.time()
    res = run(path, Overlays())
    print(f"{a.county:<14} groundwater context  {res['parcels']:>9,} parcels  outcrop {res['on_outcrop']:>8,}  downdip {res['on_downdip']:>8,}  "
          f"minor aquifer {res['minor_aquifer']:>8,}  brackish extent {res['brackish_extent']:>8,}  ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
