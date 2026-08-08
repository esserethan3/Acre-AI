#!/usr/bin/env python3
"""
kingsland_scan — the engine, put to work on a real market.

Ranks waterfront parcels on Lake LBJ at Kingsland (Llano County). Pipeline:
  1. candidates  — parcels touching the USGS Lake LBJ polygon, from the Llano CAD
                   public FeatureServer (the county's own viewer backend).
  2. geometry    — acreage + centroid + approximate shoreline frontage, computed
                   from each parcel polygon.
  3. shortlist   — cheap pre-rank on land value + size, to hold network calls down.
  4. score       — the shortlist through the live engine (flood, slope, water CCN,
                   drive-time, waterfront premium) under the recreational_hold profile.
  5. rank        — the top 25, each with its 0-100, band, and drivers.

Inputs king_wf.json (pulled candidates) + lake_simple.json (shoreline). Honest
limits: Llano's ordinance spec is provisional (statutory floors only, unverified),
so bands are wide; "waterfront" = adjacent to the lake polygon, not "for sale".
"""

from __future__ import annotations
import json, math
from landspec import load, Parcel
from landscore import score, STRATEGIES
from landingest import (ParcelRef, FemaNfhlConnector, UsgsSlopeConnector,
                        TceqCcnConnector, OsrmDriveTimeConnector)

STRAT = "recreational_hold"
SHORTLIST = 34
TOPN = 25


# ---- geometry helpers (planar, local meters) --------------------------------

def _proj(lon, lat, lat0):
    return lon * 111320.0 * math.cos(math.radians(lat0)), lat * 110540.0


def poly_acres_centroid(rings):
    outer = max(rings, key=len)
    lat0 = sum(p[1] for p in outer) / len(outer)
    pts = [_proj(p[0], p[1], lat0) for p in outer]
    area2 = cx = cy = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
        cross = x1 * y2 - x2 * y1
        area2 += cross; cx += (x1 + x2) * cross; cy += (y1 + y2) * cross
    area = abs(area2) / 2.0
    clon = sum(p[0] for p in outer) / len(outer)
    clat = sum(p[1] for p in outer) / len(outer)
    return area / 4046.86, clon, clat


def frontage_ft(rings, lake_pts, lat0, thresh_m=55.0):
    """Approx shoreline frontage: length of parcel edges whose endpoints sit near
    the lake boundary. A proxy, labelled as such."""
    lp = [_proj(x, y, lat0) for x, y in lake_pts]
    def near(px, py):
        return any((px - lx) ** 2 + (py - ly) ** 2 < thresh_m ** 2 for lx, ly in lp)
    outer = max(rings, key=len)
    pts = [_proj(p[0], p[1], lat0) for p in outer]
    total = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
        if near(x1, y1) and near(x2, y2):
            total += math.hypot(x2 - x1, y2 - y1)
    return total * 3.28084  # m -> ft


# ---- provisional Llano county (statutory floors only, unverified) -----------

def llano_county():
    return {"name": "Llano", "fips": "48299", "groundwater_districts": [],
            "platting": {}, "fiscal_surety": {}, "fee_incentive_structure": {},
            "public_process": {}, "lot_size_rules": [], "etj_cities": []}


def enrich(ref: ParcelRef):
    """Live connectors for one parcel: flood, slope, water CCN, drive-time."""
    out = {}
    for conn in (FemaNfhlConnector(), UsgsSlopeConnector(),
                 TceqCcnConnector(), OsrmDriveTimeConnector()):
        try:
            for k, fv in conn.fetch(ref).items():
                out[k] = fv.value
        except Exception:
            pass
    return out


def main():
    raw = json.load(open("king_wf.json"))
    lake = json.load(open("lake_simple.json"))["rings"]
    lake_pts = [p for ring in lake for p in ring]

    cands = []
    for f in raw:
        g = f.get("geometry", {}); rings = g.get("rings")
        a = f["attributes"]
        if not rings:
            continue
        acres, clon, clat = poly_acres_centroid(rings)
        if acres < 0.03:
            continue
        cands.append({"prop_id": a["prop_id"], "owner": a.get("file_as_name"),
                      "land_val": a.get("land_val") or 0, "legal": a.get("legal_desc"),
                      "acres": round(acres, 3), "lon": clon, "lat": clat, "rings": rings})
    print(f"candidates with geometry: {len(cands)}")

    # cheap pre-rank: union of top land-value and top acreage
    by_val = sorted(cands, key=lambda c: -c["land_val"])[:25]
    by_size = sorted(cands, key=lambda c: -c["acres"])[:15]
    seen, short = set(), []
    for c in by_val + by_size:
        if c["prop_id"] not in seen:
            seen.add(c["prop_id"]); short.append(c)
    short = short[:SHORTLIST]
    print(f"shortlist to full-score: {len(short)}")

    spec = load("county_rules.yaml")
    spec["counties"].append(llano_county())
    county = llano_county()

    scored = []
    for i, c in enumerate(short, 1):
        lat0 = c["lat"]
        c["frontage_ft"] = round(frontage_ft(c["rings"], lake_pts, lat0), 0)
        # Pass the real boundary: flood and slope clip to the parcel instead of
        # a square box around its centroid. On these narrow lakefront lots the
        # box reached past the shoreline into open water and read 100% SFHA.
        ref = ParcelRef(county="Llano", apn=str(c["prop_id"]),
                        lat=c["lat"], lon=c["lon"], acres=c["acres"], rings=c["rings"])
        e = enrich(ref)
        from landlocation import LocationInputs
        loc = LocationInputs(isochrone_minutes=e.get("location.isochrone_minutes"),
                             lat=c["lat"], lon=c["lon"])
        p = Parcel(county="Llano", gross_acres=c["acres"],
                   water_strategy=e.get("parcel.water_strategy", "individual_well"),
                   sfha_fraction=e.get("parcel.sfha_fraction", 0.0),
                   avg_slope_pct=e.get("parcel.avg_slope_pct"),
                   water_frontage_ft=c["frontage_ft"],
                   road_frontage_ft=60.0, recorded_access_easement=True,  # platted lot
                   location=loc)
        r = score(spec, county, p, STRAT)
        c["score"] = r["score"]; c["band"] = r["band"]
        c["sfha"] = e.get("parcel.sfha_fraction"); c["slope"] = e.get("parcel.avg_slope_pct")
        c["water"] = e.get("parcel.water_strategy", "well")
        c["drivers"] = [d for k in ("physical", "water", "location")
                        for d in r["subscores"][k].drivers][:3]
        scored.append(c)
        print(f"  [{i}/{len(short)}] {str(c['owner'])[:28]:<28} {c['acres']:>6.2f}ac "
              f"fr~{c['frontage_ft']:>4.0f}ft  score {c['score']}")

    scored.sort(key=lambda c: -(c["score"] or 0))
    top = scored[:TOPN]
    json.dump(top, open("kingsland_top25.json", "w"), indent=2, default=str)

    print("\n" + "=" * 92)
    print(f"TOP {TOPN} WATERFRONT PARCELS — KINGSLAND / LAKE LBJ  (recreational_hold)")
    print("=" * 92)
    print(f"{'#':>2} {'SCORE':>11} {'AC':>6} {'FRONT':>6} {'LAND VAL':>11}  OWNER / LEGAL")
    for i, c in enumerate(top, 1):
        b = c["band"]
        print(f"{i:>2} {c['score']:>5}[{b[0]:>4.0f}-{b[1]:<4.0f}] {c['acres']:>6.2f} "
              f"{c['frontage_ft']:>5.0f}f ${c['land_val']:>10,}  {str(c['owner'])[:30]}")
        print(f"     {str(c['legal'])[:70]}")
        if c["drivers"]:
            print(f"     + {' · '.join(c['drivers'])}")
    print("\nProvisional: Llano ordinance spec is unverified (wide bands); waterfront = "
          "adjacent to lake polygon; frontage approximate; 'for sale' unknown (no MLS).")


if __name__ == "__main__":
    main()
